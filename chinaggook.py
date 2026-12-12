"""차이나꾹(도매꾹 1688상품관) 공급가로 '오늘의 추천' 만들기.

차이나꾹 1688상품관은 공개 API가 없어서, 사장님 크롬의 '쇼핑몰 도우미' 확장이 검색 결과 화면을 뒤에서 열어
화면에 보이는 상품 이름·가격만 읽어 이 프로그램으로 보내 준다 (쿠팡 시세 확인과 같은 방식, 로그인·주문은 안 함).
여기서는 그 결과를 저장하고, 차이나꾹과 아이엠스피드 두 곳의 원가를 같이 계산해 더 싼 곳을 '추천 구매처'로 고른다.
판매가는 쿠팡 시세 기록만 쓰고, 없으면 지어내지 않고 '시세 확인 필요'로 표시한다."""
import json
from datetime import date, datetime
from pathlib import Path
import re
from urllib.parse import quote, quote_plus


AGENTS = {'chinaggook': '차이나꾹', 'imspeed': '아이엠스피드'}


def _norm(k):
    return (k or '').replace(' ', '').lower()


# ------------------------------------------------------------- 검색 주소

def template_from_example(url, example_kw):
    """사장님이 1688상품관에서 예시 검색어로 검색한 뒤 복사한 주소 → 검색어 자리를 {kw}로 바꾼 틀."""
    url, kw = (url or '').strip(), (example_kw or '').strip()
    if not url.startswith('http'):
        raise ValueError('주소창의 주소(https://로 시작)를 그대로 붙여 넣어 주세요.')
    if '{kw}' in url:
        return url.split('#')[0]
    if not kw:
        raise ValueError('검색할 때 넣은 검색어를 같이 적어 주세요.')
    for enc in (quote(kw), quote_plus(kw), quote(kw).lower(), kw):
        if enc and enc in url:
            return url.split('#')[0].replace(enc, '{kw}', 1)
    raise ValueError(f"주소 안에서 검색어 '{kw}'를 찾지 못했어요. 검색 결과 화면의 주소인지 확인해 주세요.")


_NOISE = re.compile(r'\[[^\]]*\]|\([^)]*\)|【[^】]*】|\d+\s*\+\s*\d+|\d+(?:\.\d+)?\s*(?:개입|개|매|장|팩|세트|set|ea|p|cm|mm|m|ml|l|g|kg|인치|구|단|종)\b|'
                    r'무료배송|로켓배송|당일발송|국내배송|특가|최저가|정품|대용량|신상|인기|베스트|추천|선물|증정|할인|사은품', re.I)


def keyword_from_title(title, max_words=4):
    """쿠팡 상품명 → 차이나꾹 검색어. 브랜드 괄호·수량·홍보 문구를 빼고 앞쪽 핵심 단어만 남긴다(사용자가 고칠 수 있음)."""
    t = _NOISE.sub(' ', str(title or ''))
    words = [w for w in re.split(r'[\s,/|·+_-]+', t) if len(w) >= 2 and not w.isdigit()]
    out = []
    for w in words:
        if w not in out:
            out.append(w)
    return ' '.join(out[:max_words])


def search_url(template, keyword):
    if not template or '{kw}' not in template:
        return ''
    return template.replace('{kw}', quote((keyword or '').strip())) + '#sd-supply=' + quote((keyword or '').strip())


# ------------------------------------------------------------- 확장이 보낸 검색 결과 저장

def _num(v):
    try:
        x = float(str(v).replace(',', '').strip())
        return x if x > 0 else None
    except (TypeError, ValueError):
        return None


def clean_items(items, limit=30):
    out, seen = [], set()
    for it in items or []:
        if not isinstance(it, dict):
            continue
        title, url = str(it.get('title') or '').strip()[:120], str(it.get('url') or '').strip()
        cny, krw = _num(it.get('cny')), _num(it.get('krw'))
        if not title or not url.startswith('http') or not (cny or krw) or url in seen:
            continue
        seen.add(url)
        out.append({'상품명': title, '위안': round(cny, 2) if cny else None, '원화': int(krw) if krw else None,
                    '주소': url, '원본': str(it.get('orig') or ''), '사진': str(it.get('img') or ''),
                    'MOQ': int(_num(it.get('moq')) or 0) or None})
        if len(out) >= limit:
            break
    return out


def load_supply(path):
    p = Path(path)
    if not p.exists():
        return {}
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (ValueError, OSError):
        return {}


def remember_supply(path, keyword, items):
    d = load_supply(path)
    got = clean_items(items)
    d[_norm(keyword)] = {'키워드': keyword, 'date': date.today().isoformat(), 'items': got}
    Path(path).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding='utf-8')
    return len(got)


def supply_for(supply, keyword, today_only=False):
    rec = supply.get(_norm(keyword))
    if not rec or (today_only and rec.get('date') != date.today().isoformat()):
        return None
    return rec


# ------------------------------------------------------------- 원가 (차이나꾹 vs 아이엠스피드)

def unit_cny(item, s):
    """1688 가격(위안). 상품관이 원화로만 보여 주면 차이나꾹 환율로 되돌려 계산 (근사)."""
    if item.get('위안'):
        return float(item['위안'])
    if item.get('원화'):
        return round(item['원화'] / float(s['cg_rate']), 2)
    return None


def duty_parts(cny, agent, s):
    """예상 관부가세(원/개): 과세가격 = 물품가 + 중국 내 배송 + 국제배송(1개분). 관세 = 과세가격 × 관세율, 수입부가세 = (과세가격+관세) × 10%.
    의류 기본 관세율 13%는 가정값(품목별 HS코드로 확인 필요). 일반과세자는 수입부가세를 나중에 공제받을 수 있다."""
    rate = float(s['cg_rate'] if agent == 'chinaggook' else s['im_rate'])
    if not s.get('apply_duty', True):
        base = cny * rate + float(s['cn_ship_cny']) * rate
        return 0, round(base * float(s.get('duty_pct', 0)) / 100)
    cif = cny * rate + float(s['cn_ship_cny']) * rate + float(s['intl_krw'])
    duty = cif * float(s.get('tariff_pct', 13)) / 100
    vat = (cif + duty) * float(s.get('import_vat_pct', 10)) / 100
    return round(duty), round(vat)


def agent_goods(cny, agent, s):
    """구매처별 상품 원가(원): 1688가 × 구매처 환율 × (1+대행 수수료) + 중국 내 배송 + 예상 관부가세 + 대행 고정비."""
    rate = float(s['cg_rate'] if agent == 'chinaggook' else s['im_rate'])
    fee = float(s['cg_fee_pct'] if agent == 'chinaggook' else s['im_fee_pct'])
    goods = cny * rate * (1 + fee / 100)
    cn = float(s['cn_ship_cny']) * rate
    duty, vat = duty_parts(cny, agent, s)
    return round(goods + cn + duty + vat + float(s['agent_krw']))


def match_rate(keyword, title):
    """키워드 낱말이 1688 상품명에 얼마나 들어 있나 (동일·유사 상품 판단 참고, %)."""
    words = [w for w in (keyword or '').split() if w] or [keyword or '']
    t = (title or '').replace(' ', '')
    hit = sum(1 for w in words if w and w.replace(' ', '') in t)
    if hit == 0 and kw_norm(keyword) and kw_norm(keyword) in t:
        hit = len(words)
    return round(hit / len(words) * 100) if words else 0


def kw_norm(k):
    return (k or '').replace(' ', '')


def agent_cost(cny, agent, s):
    """상품 1개를 로켓그로스 창고까지 넣어 파는 데 드는 고정 원가(원, 판매 수수료 제외)."""
    rg = float(s['rg_krw']) if s.get('use_rg') else float(s.get('domestic_krw', 0))
    return round(agent_goods(cny, agent, s) + float(s['intl_krw']) + float(s['extra_krw']) + rg
                 + float(s.get('return_krw', 0)) + float(s.get('ad_krw', 0)))


def build_rows(keywords, supply, prices, s):
    """keywords: [{'키워드','월 검색수','경쟁','출처'}]. 반환 (rows, 공급가 모르는 키워드, 시세 모르는 키워드).
    순이익은 profit.py(실전 순이익 계산기)와 같은 식, 점수는 scoring.py(100점 평가)."""
    import profit as pf
    import recommend as rc
    import scoring
    rules = {k: s[k] for k in ('p1_profit', 'p1_margin', 'p2_profit', 'hold_margin') if k in s}
    rows, no_supply, no_price = [], [], []
    for kw in keywords:
        k = kw['키워드']
        rec = supply_for(supply, k)
        mp = rc.price_for(prices, k)
        if not mp or not mp.get('판매가'):
            no_price.append(k)
        if not rec or not rec.get('items'):
            no_supply.append(k)
            continue
        today = rec.get('date') == date.today().isoformat()
        for it in rec['items']:
            cny = unit_cny(it, s)
            if not cny:
                continue
            enabled = [a for a in (s.get('agents_enabled') or list(AGENTS)) if a in AGENTS] or ['chinaggook']
            g = {a: agent_goods(cny, a, s) for a in enabled}
            best = min(enabled, key=lambda a: g[a])
            sell = mp['판매가'] if mp and mp.get('판매가') else None
            r = pf.from_settings(sell, g[best], s) if sell else None
            p, m = (r['순이익'], r['이익률(%)']) if r else (None, None)
            dom = float(s['rg_krw']) if s.get('use_rg') else float(s.get('domestic_krw', 0))
            be_price = pf.price_for_target(g[best], s['intl_krw'], dom, s['fee_pct'], s['extra_krw'], s.get('return_krw', 0),
                                           s.get('ad_krw', 0), int(s.get('vat_mode', 0)), target_profit=0)
            duty, ivat = duty_parts(cny, best, s)
            moq = it.get('MOQ')
            need_price = pf.price_for_target(g[best], s['intl_krw'], dom, s['fee_pct'], s['extra_krw'], s.get('return_krw', 0),
                                             s.get('ad_krw', 0), int(s.get('vat_mode', 0)), target_profit=s.get('target_profit', 5000))
            risks = scoring.risk_of(f"{k} {it['상품명']}")
            cls, why = pf.classify(p, m, rules, missing=not sell, risky=bool(risks))
            sc = scoring.score(k, it['상품명'], kw.get('월 검색수'), kw.get('증가율'), kw.get('경쟁'), mp, p, m,
                               s.get('target_profit', 5000), len(rec['items']), today)
            rows.append({'선택': False, '총점': sc['총점'], '분류': cls, '신뢰도': sc['신뢰도'], '키워드': k,
                         '키워드 출처': kw.get('출처', ''), '월 검색수': kw.get('월 검색수'), '경쟁': kw.get('경쟁'),
                         '상품명': it['상품명'], '1688가(¥)': cny,
                         '차이나꾹 원가': g.get('chinaggook'), **({'아이엠스피드 원가': g['imspeed']} if 'imspeed' in g else {}),
                         '추천 구매처': AGENTS[best],
                         '총원가': agent_cost(cny, best, s), '판매가': sell, '판매가 근거': f"{mp['출처']} {mp['date']}" if sell else '',
                         '손익분기 판매가': be_price, '목표이익 판매가': need_price,
                         'MOQ': moq or '미확인', '최소 주문액(원)': (moq * g[best]) if moq else None,
                         '국제배송(개당)': int(s['intl_krw']), '예상 관세': duty, '예상 수입부가세': ivat,
                         '매칭도(%)': match_rate(k, it['상품명']), '공급가 상태': '실데이터(확장)' if today else f"저장본 {rec.get('date', '')}",
                         '시세 상태': ('실데이터(확장)' if mp and mp.get('출처') == '쿠팡 분석' else '직접 입력' if sell else '미확인'),
                         '판매량': '미확인 (공식 자료 없음)',
                         '쿠팡 경쟁': (mp or {}).get('경쟁 강도'), '쿠팡 리뷰 중간값': (mp or {}).get('리뷰 중간값'), '1개당 순이익': p, '마진율(%)': m, '10벌 이익': p * 10 if p is not None else None,
                         '판정': cls, '분류 이유': why, '점수 근거': sc['근거'],
                         '수요 점수': sc['수요 점수'], '경쟁 점수': sc['경쟁 점수'], '순이익 점수': sc['순이익 점수'],
                         '차별화 점수': sc['차별화 점수'], '안정성 점수': sc['안정성 점수'],
                         '사진': it.get('사진', ''), '주소': it['주소'], '원본': it.get('원본', ''),
                         '공급가 확인일': rec.get('date', '')})
    order = {c: i for i, c in enumerate(pf.CLASSES)}
    rows.sort(key=lambda r: (-r['총점'], order.get(r['분류'], 9), -(r['1개당 순이익'] or 0)))
    return rows, no_supply, no_price


# ------------------------------------------------------------- 오늘의 키워드 자동 고르기

def auto_keywords(categories, ncreds, imported_rows, prices, per_cat=3, stats_fn=None, limit=10):
    """'직접 넣을 키워드'를 자동으로: ① 셀러라이프 등에서 가져온 키워드 상위 ② 네이버 틈새 키워드(없으면 기본 키워드)
    ③ 쿠팡 시세를 이미 아는 키워드. 겹치는 건 한 번만."""
    import kwimport as kwi
    import recommend as rc
    out, seen, errors = [], set(), []

    def add(k, n=None, c=None, src=''):
        k = (k or '').strip()
        if k and _norm(k) not in seen and len(out) < limit:
            seen.add(_norm(k))
            out.append({'키워드': k, '월 검색수': n, '경쟁': c, '출처': src})

    for r in kwi.sort_rows(list(imported_rows or []))[:5]:
        add(r.get('키워드'), r.get('검색량'), r.get('경쟁강도'), '가져온 키워드')
    for cat in categories:
        try:
            for r in rc.pick_keywords(cat, ncreds, per_cat, stats_fn):
                add(r['키워드'], r.get('월 검색수 합계'), r.get('경쟁정도'), '네이버 틈새' if ncreds else f'{cat} 기본')
        except Exception as e:  # noqa: BLE001
            errors.append(f'{cat}: 네이버 키워드 조회 실패 ({e})')
    for v in sorted(prices.values(), key=lambda v: str(v.get('date', '')), reverse=True)[:3]:
        add(v.get('키워드'), None, v.get('경쟁 강도'), '쿠팡 시세 기록')
    return out, errors


def save_plan(path, keywords, errors):
    Path(path).write_text(json.dumps({'made': datetime.now().strftime('%Y-%m-%d %H:%M'), 'source': 'chinaggook',
                                      'keywords': keywords, 'rows': [], 'errors': errors}, ensure_ascii=False), encoding='utf-8')
