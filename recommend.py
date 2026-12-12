"""오늘의 추천: 카테고리 → (네이버) 틈새 키워드 → (도매꾹) 공급가 → 마진 계산 → 많이 남는 순.
판매가는 '쿠팡 시세 기록'(사용자가 쿠팡 분석을 한 키워드)만 쓰고, 없으면 지어내지 않고 '시세 확인 필요'로 표시한다."""
import json
from datetime import date, datetime
from pathlib import Path

import domeggook as dg
import naver_ad as nad
from sourcing import PRESETS, profit_at, verdict


# ------------------------------------------------------------- 쿠팡 시세 기록 (키워드별)

def _norm(k):
    return (k or '').replace(' ', '').lower()


def load_prices(path):
    p = Path(path)
    if not p.exists():
        return {}
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (ValueError, OSError):
        return {}


def remember_price(path, keyword, summary=None, manual_price=None):
    """쿠팡 분석 결과(또는 직접 입력한 판매가)를 키워드별로 저장."""
    d = load_prices(path)
    rec = {'date': date.today().isoformat()}
    if summary:
        rec.update({'판매가': summary.get('추천 판매가'), '중간 가격': summary.get('중간 가격'), '경쟁 강도': summary.get('경쟁 강도'),
                    '출처': '쿠팡 분석'})
        for k in ('리뷰 중간값', '광고 비중(%)', '로켓 비중(%)', '최저가', '최고가', '상품 수'):
            if summary.get(k) is not None:
                rec[k] = summary[k]
    if manual_price:
        rec.update({'판매가': int(manual_price), '출처': '직접 입력'})
    if not rec.get('판매가'):
        return d
    d[_norm(keyword)] = dict(rec, 키워드=keyword)
    Path(path).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding='utf-8')
    return d


def price_for(prices, keyword):
    return prices.get(_norm(keyword))


# ------------------------------------------------------------- 추천 만들기

def pick_keywords(category, ncreds, per_cat=3, stats_fn=None):
    seeds = PRESETS.get(category) or [x.strip() for x in category.split(',') if x.strip()][:5]
    if not ncreds:
        return [{'키워드': k, '월 검색수 합계': None, '경쟁정도': '키 없음'} for k in seeds[:per_cat]]
    stats_fn = stats_fn or nad.keyword_stats
    rows = stats_fn(seeds[:5], ncreds)
    niche = nad.niche_rows(rows)
    if not niche:  # 기준에 맞는 틈새가 없으면 경쟁 낮은 순·검색 많은 순
        niche = sorted(rows, key=lambda r: (nad.COMP_SCORE.get(r['경쟁정도'], 9), -(r['월 검색수 합계'] or 0)))
    return niche[:per_cat]


def build_today(categories, ncreds, dg_key, settings, prices, per_cat=3, items_per_kw=20,
                stats_fn=None, search_fn=None, market='supply', direct=None):
    """direct: [{'키워드','월 검색수 합계','경쟁정도'}] 를 주면 키워드 고르기를 건너뛰고 그대로 쓴다 (셀러라이프 등에서 고른 키워드)."""
    if not dg_key:
        raise ValueError('도매꾹 API 키가 필요해요. (추천 보드 → 키워드 선택 → 🔐 도매꾹 키 저장)')
    search_fn = search_fn or dg.search
    rows, errors = [], []
    plan = [('직접 고른 키워드', direct)] if direct else []
    for cat in categories:
        try:
            plan.append((cat, pick_keywords(cat, ncreds, per_cat, stats_fn)))
        except Exception as e:  # noqa: BLE001
            errors.append(f'{cat}: 키워드 조회 실패 ({e})')
    for cat, kws in plan:
        for kw in kws:
            try:
                items, _ = search_fn(kw['키워드'], dg_key, market, items_per_kw, 'se')
            except Exception as e:  # noqa: BLE001
                errors.append(f"{kw['키워드']}: 도매꾹 조회 실패 ({e})")
                continue
            mp = price_for(prices, kw['키워드'])
            for it in items:
                cost = it['공급가'] + it['배송비'] + int(settings['extra_krw'])
                sell = mp['판매가'] if mp else None
                if sell:
                    p, m = profit_at(sell, cost, settings['fee_pct'])
                    label = verdict(m, settings['target_margin'])[0]
                else:
                    p, m, label = None, None, '🔎 시세 확인 필요'
                rows.append({'선택': False, '판정': label, '카테고리': cat, '키워드': kw['키워드'],
                             '월 검색수': kw.get('월 검색수 합계'), '경쟁': kw.get('경쟁정도'), '상품명': it['상품명'],
                             '공급가': it['공급가'], '배송비': it['배송비'], '총원가': cost,
                             '판매가': sell, '판매가 근거': f"{mp['출처']} {mp['date']}" if mp else '',
                             '1개당 순이익': p, '마진율(%)': m, '최소구매수량': it['최소구매수량'],
                             '사진': it['사진'], '주소': it['주소']})
    order = {'✅ 팔 만해요': 0, '⚠️ 마진 낮음': 2, '🔎 시세 확인 필요': 1, '❌ 손해': 3}
    rows.sort(key=lambda r: (order.get(r['판정'], 4), -(r['1개당 순이익'] or 0), r['총원가']))
    return rows, errors


def save_today(path, rows, errors):
    Path(path).write_text(json.dumps({'made': datetime.now().strftime('%Y-%m-%d %H:%M'), 'rows': rows, 'errors': errors},
                                     ensure_ascii=False), encoding='utf-8')


def load_today(path):
    p = Path(path)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (ValueError, OSError):
        return None


def apply_prices(rows, prices, settings):
    """시세 기록이 새로 생긴 키워드는 다시 계산."""
    out = []
    for r in rows:
        r = dict(r)
        mp = price_for(prices, r['키워드'])
        if mp and mp.get('판매가'):
            r['판매가'] = mp['판매가']
            r['판매가 근거'] = f"{mp['출처']} {mp['date']}"
            r['1개당 순이익'], r['마진율(%)'] = profit_at(r['판매가'], r['총원가'], settings['fee_pct'])
            r['판정'] = verdict(r['마진율(%)'], settings['target_margin'])[0]
        out.append(r)
    order = {'✅ 팔 만해요': 0, '⚠️ 마진 낮음': 2, '🔎 시세 확인 필요': 1, '❌ 손해': 3}
    out.sort(key=lambda r: (order.get(r['판정'], 4), -(r['1개당 순이익'] or 0), r['총원가']))
    return out


def needs_refresh(today, now_date=None):
    """오늘 만든 추천이 없으면 True (하루 한 번 자동 실행용)."""
    now_date = now_date or date.today().isoformat()
    return not today or not str(today.get('made', '')).startswith(now_date)


def helper_finds(basket_rows, target):
    """1688 도우미가 자동으로 담은 '팔 만한' 상품 (아직 주문 안 한 것), 이익 큰 순."""
    out = []
    for r in basket_rows:
        if '도우미' not in str(r.get('출처', '')) or r.get('상태') not in (None, '', '담김'):
            continue
        try:
            m = float(r.get('마진율(%)') or 0)
        except (TypeError, ValueError):
            m = 0
        if m >= target:
            out.append(r)
    return sorted(out, key=lambda r: -float(r.get('1개당 순이익') or 0))
