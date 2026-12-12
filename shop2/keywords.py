"""📊 키워드 (셀러라이프·아이템스카우트·블랙키위 등에서 복사한 표 → 붙여넣기).
이 사이트들은 공개 API가 없고 유료 회원 화면이라, 이 프로그램이 직접 로그인해서 가져오지 않아요.
사장님이 화면의 표를 드래그 → 복사 → 붙여넣기 하면 키워드·숫자를 읽어 목록으로 만들고, 쿠팡·차이나꾹 검색으로 바로 연결해요."""
import re
from urllib.parse import quote

NUM = re.compile(r'^[\d,]+(?:\.\d+)?%?$|^[\d.]+\s*(?:만|천|억)$')
SKIP = re.compile(r'^(순위|No\.?|#|키워드|검색어|연관\s*키워드)$', re.I)


def _cells(line):
    if '\t' in line:
        return [c.strip() for c in line.split('\t')]
    if line.count(',') >= 1 and not re.search(r'\d,\d{3}', line):
        return [c.strip() for c in line.split(',')]
    return [c.strip() for c in re.split(r'\s{2,}|\s(?=[\d,]+(?:\.\d+)?%?(?:\s|$))', line)]


def to_number(s):
    s = str(s or '').replace(',', '').strip()
    m = re.match(r'^([\d.]+)\s*(만|천|억)?%?$', s)
    if not m:
        return None
    v = float(m.group(1)) * {'만': 1e4, '천': 1e3, '억': 1e8}.get(m.group(2) or '', 1)
    return int(v) if v == int(v) else v


def parse(text):
    """표 글자 → (열 이름 목록, [{'키워드', '값': [...]}]). 첫 줄에 숫자가 없으면 머리글로 씀. 같은 키워드는 한 번만."""
    lines = [l for l in (text or '').replace('\r', '').split('\n') if l.strip()]
    cols, rows, seen, rank_first = [], [], set(), False
    for i, l in enumerate(lines):
        cells = [c for c in _cells(l) if c]
        if not cells:
            continue
        if rank_first and rows is not None and cols and NUM.match(cells[0]):
            cells = cells[1:]
        nums = [c for c in cells if NUM.match(c.replace(' ', ''))]
        if not nums and not rows and len(cells) >= 2:
            rank_first = bool(re.match(r'^(순위|No\.?|#)$', cells[0], re.I))
            cols = [c for c in cells if not SKIP.match(c)] or cols
            continue
        words = [c for c in cells if not NUM.match(c.replace(' ', '')) and not SKIP.match(c)]
        if not words:
            continue
        kw = re.sub(r'\s+', ' ', words[0]).strip()[:40]
        if len(kw) < 2 or kw in seen:
            continue
        seen.add(kw)
        rows.append({'키워드': kw, '값': [to_number(n.replace(' ', '')) for n in nums][:6]})
    if cols and cols[0] in ('키워드', '검색어'):
        cols = cols[1:]
    return cols[:6], rows[:500]


def coupang_search(kw):
    return 'https://www.coupang.com/np/search?q=' + quote(kw)


def _col(cols, *words):
    for i, c in enumerate(cols or []):
        if any(w in c for w in words):
            return i
    return None


def score(cols, rows):
    """상위 노출 노리기 좋은 키워드 고르기 (무료 · 계산만).
    경쟁도 = 상품수 ÷ 월 검색량. 검색은 꽤 되는데(300↑) 상품이 적은(경쟁도 5 이하) 꼬리 키워드가 신규 상품이 위로 올라가기 쉬움.
    검색량·상품수 열이 없으면 등급 없이 그대로."""
    vi, pi = _col(cols, '검색'), _col(cols, '상품수', '상품 수', '상품')
    out = []
    for r in rows:
        r = dict(r)
        vals = r.get('값') or []
        v = vals[vi] if vi is not None and vi < len(vals) else None
        n = vals[pi] if pi is not None and pi < len(vals) else None
        if isinstance(v, (int, float)) and isinstance(n, (int, float)) and v > 0:
            comp = round(n / v, 2)
            r['경쟁도'] = comp
            if v >= 300 and comp <= 5:
                r['등급'], r['순'] = '⭐ 추천', 0
            elif v >= 100 and comp <= 15:
                r['등급'], r['순'] = '괜찮음', 1
            elif v < 100:
                r['등급'], r['순'] = '검색 적음', 3
            else:
                r['등급'], r['순'] = '경쟁 심함', 2
        out.append(r)
    if any('순' in r for r in out):
        vix = vi or 0
        out.sort(key=lambda r: (r.get('순', 9), -((r.get('값') or [0])[vix] if len(r.get('값') or []) > vix and isinstance(r['값'][vix], (int, float)) else 0)))
    return out


def make_name(words, limit=50):
    """고른 키워드로 쿠팡 상품명 (겹치는 낱말 빼고 50자 이내)."""
    seen, parts = set(), []
    for w in words:
        for t in str(w).split():
            if t and t not in seen:
                seen.add(t)
                parts.append(t)
    name = ''
    for t in parts:
        if len(name) + len(t) + (1 if name else 0) > limit:
            break
        name = (name + ' ' + t).strip()
    return name


def related(p, rows, limit=40):
    """담은 키워드 중 이 상품과 관계있는 것 (상품 키워드·카테고리 낱말과 겹침) — ⭐추천·괜찮음 먼저."""
    from . import core
    cat = p.get('category') or ''
    base = set(core._words(p.get('keyword'))) | set(core._words(p.get('coupang_name'))) | set(core.CATEGORIES.get(cat, [])) | ({cat} if cat else set())
    base = {w for w in base if len(w) >= 2}
    out = []
    for r in score([], rows) if rows and '등급' not in rows[0] else rows:
        kw = r['키워드']
        if any(w in kw for w in base) and r.get('등급') not in ('경쟁 심함',):
            out.append(r)
    out.sort(key=lambda r: r.get('순', 1))
    return [r['키워드'] for r in out][:limit]


def smart_tags(p, kw_rows=None, limit=20):
    """쿠팡 검색어 20개: ① 담은 키워드 중 관련 ⭐추천 꼬리 키워드 ② 상품 키워드 ③ 카테고리·특징 낱말. 20자 이내 · 중복·금지어 빼고."""
    from . import core
    pool = related(p, kw_rows or []) + core.make_tags(p, 40)
    out = []
    for w in pool:
        w = str(w).strip()
        if w and len(w) <= 20 and w not in out and not any(b in w for b in core.BANNED):
            out.append(w)
        if len(out) >= limit:
            break
    return out


# ───────────── 📣 쿠팡 광고 보고서 분석 (붙여넣기 → 제외 키워드 · 키울 키워드)
def _find(head, *names):
    for i, h in enumerate(head):
        if any(n in h for n in names):
            return i
    return None


def ad_report(text, be_roas=350.0, min_spend=3000, min_clicks=10):
    """쿠팡 광고 보고서(엑셀에서 복사) → 키워드별 광고비·주문·매출·ROAS + 판정.
    제외: 주문 0인데 광고비 min_spend 이상 또는 클릭 min_clicks 이상 / 줄이기: ROAS < 손익분기 / 키우기: ROAS ≥ 손익분기 × 1.3 그리고 주문 1↑."""
    lines = [l for l in (text or '').replace('\r', '').split('\n') if l.strip()]
    if not lines:
        return {'rows': [], 'error': '붙여넣은 내용이 없어요.'}
    head = [c.strip() for c in lines[0].split('\t')]
    ki = _find(head, '키워드')
    ci = _find(head, '클릭')
    si = _find(head, '광고비', '집행 광고비', '비용')
    oi = _find(head, '주문수', '총 주문', '판매수량', '전환 주문', '주문')
    ri = _find(head, '전환매출', '총 매출', '매출액', '매출')
    if ki is None or si is None:
        return {'rows': [], 'error': "첫 줄(제목줄)에 '키워드'와 '광고비' 칸이 있어야 해요. 쿠팡 광고 보고서를 제목줄까지 복사해 주세요."}
    agg = {}
    for l in lines[1:]:
        cells = [c.strip() for c in l.split('\t')]
        if len(cells) <= max(x for x in (ki, si, ci or 0, oi or 0, ri or 0)):
            cells += [''] * 10
        kw = cells[ki]
        if not kw or kw in ('-', '합계', '전체'):
            continue
        a = agg.setdefault(kw, {'키워드': kw, '클릭': 0, '광고비': 0, '주문': 0, '매출': 0})
        for key, idx in (('클릭', ci), ('광고비', si), ('주문', oi), ('매출', ri)):
            if idx is not None and idx < len(cells):
                v = to_number(cells[idx].replace('원', '').replace(' ', ''))
                a[key] += v or 0
    rows = []
    for a in agg.values():
        a['ROAS(%)'] = round(a['매출'] / a['광고비'] * 100) if a['광고비'] else 0
        if a['주문'] == 0 and (a['광고비'] >= min_spend or a['클릭'] >= min_clicks):
            a['판정'], a['순'] = '⛔ 제외 키워드로', 0
        elif a['주문'] == 0:
            a['판정'], a['순'] = '지켜보기', 3          # 아직 자료가 적음
        elif a['광고비'] and a['ROAS(%)'] < be_roas:
            a['판정'], a['순'] = '⚠️ 손해 — 입찰 낮추기', 1
        elif a['주문'] >= 1 and a['ROAS(%)'] >= be_roas * 1.3:
            a['판정'], a['순'] = '⭐ 키우기 (수동 광고로)', 2
        else:
            a['판정'], a['순'] = '지켜보기', 3
        rows.append(a)
    rows.sort(key=lambda r: (r['순'], -r['광고비']))
    tot_s = sum(r['광고비'] for r in rows)
    tot_r = sum(r['매출'] for r in rows)
    waste = sum(r['광고비'] for r in rows if r['순'] == 0)
    return {'rows': rows, 'error': '', '합계': {'광고비': int(tot_s), '매출': int(tot_r), 'ROAS(%)': round(tot_r / tot_s * 100) if tot_s else 0,
                                              '버린 광고비': int(waste), '키워드 수': len(rows)}}
