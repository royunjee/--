"""키워드 없이 자동 발굴: 매일 카테고리를 돌아가며 고르고 → 네이버 검색광고(공식·무료)로 연관 키워드를 받아
→ '중년 여성·시니어·남성 러닝족·1인 가구'처럼 타깃이 분명한 롱테일을 먼저 고른다.
호출을 아끼려고 같은 카테고리 결과는 7일간 저장해 다시 쓰고, 키워드 툴 엑셀(이미 받은 자료)을 먼저 쓴다.
네이버 키가 없으면 엑셀 자료만 쓰고, 그것도 없으면 '타깃+품목' 조합을 만들되 '검색량 미확인'으로 표시한다(지어낸 숫자 없음)."""
import json
from datetime import date, timedelta
from pathlib import Path

import kwlab

# 발굴용 카테고리 (인증 위험이 큰 어린이·전기·화장품·식품은 기본에서 뺌)
POOL = {
    '요가·필라테스': ['요가복', '필라테스복', '요가 레깅스', '요가 상의', '요가 바지'],
    '러닝·운동': ['러닝복', '러닝 반바지', '러닝 양말', '운동 조끼', '스포츠 암슬리브'],
    '등산·아웃도어': ['등산 양말', '등산 장갑', '등산 모자', '쿨토시', '넥워머'],
    '홈웨어·수면': ['수면 양말', '수면 바지', '홈웨어 세트', '실내화', '수면 안대'],
    '자취·수납': ['원룸 수납', '냉장고 정리', '싱크대 정리', '옷장 정리', '신발 정리'],
    '주방·생활': ['주방 정리', '실리콘 주방', '행주', '밀폐용기', '설거지'],
    '욕실·청소': ['욕실 수납', '욕실 매트', '청소 솔', '배수구', '수건 걸이'],
    '시니어 생활': ['무릎 보호대', '지팡이', '돋보기', '미끄럼방지 양말', '보온 조끼'],
    '차량 용품': ['차량 수납', '차량 쿠션', '트렁크 정리', '차량 햇빛가리개', '목쿠션'],
    '반려동물': ['강아지 옷', '고양이 스크래쳐', '배변 패드', '산책 가방', '강아지 방석'],
}
TARGETS = {  # 타깃 → 검색어에 보이는 말
    '중년 여성': ['중년', '4050', '5060', '엄마', '중년여성', '여성'],
    '시니어': ['시니어', '노인', '어르신', '효도', '할머니', '할아버지', '실버'],
    '남성 러닝족': ['남성러닝', '남자러닝', '러닝', '마라톤', '남성', '남자'],
    '1인 가구': ['자취', '원룸', '1인', '혼자', '미니', '소형'],
    '빅사이즈': ['빅사이즈', '대형', '특대'],
}
STRONG = {'중년', '4050', '5060', '시니어', '노인', '어르신', '효도', '자취', '원룸', '1인', '빅사이즈', '마라톤', '실버'}


def target_of(keyword):
    k = kwlab.norm(keyword)
    hits = [t for t, words in TARGETS.items() if any(w in k for w in words)]
    strong = any(w in k for w in STRONG)
    return hits, strong


def todays_categories(pool=None, n=4, day=None):
    """날짜에 따라 카테고리를 돌아가며 (매일 다른 조합)."""
    names = list(pool or POOL)
    if not names:
        return []
    start = (day or date.today()).toordinal() * n % len(names)
    return [names[(start + i) % len(names)] for i in range(min(n, len(names)))]


def _lab(path):
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    except (ValueError, OSError):
        return {}


def naver_rows_for(category, seeds, ncreds, lab_path, stats_fn, quota_fn=None, max_age=7):
    """같은 카테고리를 7일 안에 조회했으면 저장본 사용(호출 0). 아니면 1회 호출."""
    rec = _lab(lab_path).get(kwlab.norm('발굴:' + category))
    if rec and rec.get('date') and date.fromisoformat(rec['date']) >= date.today() - timedelta(days=max_age):
        return rec['rows'], f"저장본 {rec['date']}"
    if not ncreds:
        return [], '미연결'
    if quota_fn:
        quota_fn()
    rows = stats_fn(seeds[:5], ncreds)
    kwlab.save(lab_path, '발굴:' + category, rows)
    return rows, '실데이터 (오늘 조회)'


def pick(rows, category, per_cat=5, min_s=300, max_s=50000):
    """타깃 롱테일 우선 → 검색수 범위 안 → 경쟁 낮은 순 → 검색수 많은 순."""
    comp = {'낮음': 0, '중간': 1, '높음': 2}
    cands = []
    for r in rows:
        n = r.get('월 검색수 합계') or 0
        if not (min_s <= n <= max_s):
            continue
        hits, strong = target_of(r['키워드'])
        cands.append((0 if strong else 1 if hits else 2, comp.get(r.get('경쟁정도'), 1), -n, r, hits))
    cands.sort(key=lambda x: x[:3])
    out = []
    for pr, _, _, r, hits in cands[:per_cat]:
        out.append({'키워드': r['키워드'], '월 검색수': r.get('월 검색수 합계'), '경쟁': r.get('경쟁정도'),
                    '카테고리': category, '타깃': ', '.join(hits) or '-', '출처': '자동 발굴(네이버 검색광고)',
                    '데이터 상태': '실데이터'})
    return out


def daily_keywords(ncreds, tool_rows, lab_path, stats_fn, quota_fn=None, n_cats=4, per_cat=5, limit=20, pool=None):
    """반환 (keywords, notes). notes: 카테고리별로 어디서 왔는지 (실데이터/저장본/미연결)."""
    pool = pool or POOL
    out, seen, notes = [], set(), []

    def add(k):
        if kwlab.norm(k['키워드']) not in seen and len(out) < limit:
            seen.add(kwlab.norm(k['키워드']))
            out.append(k)

    # ① 이미 받은 엑셀(키워드 툴) 자료 중 타깃 롱테일 먼저 — 호출 0
    tr = []
    for r in tool_rows or []:
        hits, strong = target_of(r.get('키워드'))
        if hits:
            tr.append((0 if strong else 1, -(r.get('검색량') or 0) if isinstance(r.get('검색량'), (int, float)) else 0, r, hits))
    tr.sort(key=lambda x: x[:2])
    for _, _, r, hits in tr[:max(3, limit // 4)]:
        add({'키워드': r['키워드'], '월 검색수': r.get('검색량') if isinstance(r.get('검색량'), (int, float)) else None,
             '경쟁': r.get('경쟁강도'), '증가율': r.get('증가율'), '카테고리': '엑셀 자료', '타깃': ', '.join(hits),
             '출처': f"{r.get('도구', '키워드 툴')} 엑셀", '데이터 상태': '실데이터(엑셀)'})
    if tr:
        notes.append(f'엑셀 자료에서 타깃 키워드 {min(len(tr), max(3, limit // 4))}개')
    # ② 오늘의 카테고리 → 네이버 연관 키워드(저장본 우선)
    for cat in todays_categories(pool, n_cats):
        try:
            rows, how = naver_rows_for(cat, pool[cat], ncreds, lab_path, stats_fn, quota_fn)
        except Exception as e:  # noqa: BLE001 (한도 초과·네트워크 등)
            rows, how = [], f'실패: {e}'
        notes.append(f'{cat}: {how}')
        if rows:
            for k in pick(rows, cat, per_cat):
                add(dict(k, 출처=k['출처'] + (' · ' + how if how.startswith('저장본') else '')))
        else:   # ③ 키가 없으면 조합만 (검색량 미확인)
            for seed in pool[cat][:2]:
                for t in ('중년 여성', '시니어', '1인 가구'):
                    if len(out) >= limit:
                        break
                    add({'키워드': f"{t.replace('1인 가구', '자취')} {seed}", '월 검색수': None, '경쟁': None, '카테고리': cat,
                         '타깃': t, '출처': '자동 조합 (검색량 미확인)', '데이터 상태': '미확인'})
    return out, notes


# ------------------------------------------------------------- 매일 기록 · 변화 비교

def save_snapshot(path, rows, day=None):
    d = _lab(path)
    day = day or date.today().isoformat()
    d[day] = [{'키': f"{kwlab.norm(r['키워드'])}|{r['주소']}", '키워드': r['키워드'], '상품명': r['상품명'], '총점': r['총점'],
               '순이익': r['1개당 순이익'], '판매가': r['판매가'], '분류': r['분류']} for r in rows[:20]]
    for k in sorted(d)[:-30]:
        d.pop(k, None)
    Path(path).write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')


def compare(path, rows, day=None):
    """오늘 TOP 20을 바로 전 기록과 비교: 신규 / 순위·점수·순이익 변화 / 빠진 상품."""
    d = _lab(path)
    day = day or date.today().isoformat()
    prev_days = sorted(k for k in d if k < day)
    if not prev_days:
        return None, []
    prev = {x['키']: (i, x) for i, x in enumerate(d[prev_days[-1]])}
    out, now_keys = [], set()
    for i, r in enumerate(rows[:20]):
        key = f"{kwlab.norm(r['키워드'])}|{r['주소']}"
        now_keys.add(key)
        if key not in prev:
            out.append({'변화': '🆕 신규', '순위': i + 1, '상품명': r['상품명'], '키워드': r['키워드'], '점수 변화': None, '순이익 변화': None})
            continue
        pi, px = prev[key]
        ds = round((r['총점'] or 0) - (px['총점'] or 0), 1)
        dp = (r['1개당 순이익'] - px['순이익']) if r['1개당 순이익'] is not None and px['순이익'] is not None else None
        mv = pi - i
        out.append({'변화': f'▲{mv}' if mv > 0 else f'▼{-mv}' if mv < 0 else '=', '순위': i + 1, '상품명': r['상품명'],
                    '키워드': r['키워드'], '점수 변화': ds, '순이익 변화': dp})
    for key, (pi, px) in prev.items():
        if key not in now_keys:
            out.append({'변화': '⬇️ 빠짐', '순위': None, '상품명': px['상품명'], '키워드': px['키워드'], '점수 변화': None, '순이익 변화': None})
    return prev_days[-1], out
