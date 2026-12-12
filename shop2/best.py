"""🏆 플랫폼별 잘 팔리는 것 (v59) — 무료, 자동 긁어오기 없음.

각 쇼핑몰의 베스트/랭킹 화면을 열고 → 목록을 드래그해서 복사 → 붙여넣으면
가격·할인·배송 같은 줄은 버리고 '상품 이름'만 골라 → 여러 상품에 자주 나오는 낱말(=지금 잘 팔리는 키워드)을 세어 줘요.
같은 낱말이 여러 플랫폼에서 나오면 '⭐ 여러 곳에서 잘 팔림'.
"""
import re
from collections import Counter

PLATFORMS = [
    # key, 이름, 주소, 설명  (주소가 바뀌었으면 화면에서 [주소 고치기])
    ('coupang', '쿠팡', 'https://www.coupang.com/np/search?q={kw}&sorter=saleCountDesc', '키워드 넣고 열면 "판매량순" 검색 결과'),
    ('naver', '네이버쇼핑 베스트', 'https://snxbest.naver.com/home', '네이버 쇼핑 베스트 (분야별)'),
    ('datalab', '네이버 데이터랩 쇼핑인사이트', 'https://datalab.naver.com/shoppingInsight/sCategory.naver', '분야별 인기 검색어 TOP 500 (무료)'),
    ('st11', '11번가 베스트', 'https://www.11st.co.kr/browsing/BestSeller.tmall?method=getBestSellerMain', '11번가 베스트 500'),
    ('gmarket', 'G마켓 베스트', 'https://www.gmarket.co.kr/n/best', '최근 2시간 판매량 기준 실시간'),
    ('auction', '옥션 베스트', 'https://www.auction.co.kr/', '옥션 첫 화면 → 베스트'),
    ('alwayz', '올웨이즈', '', '웹 베스트 화면이 없어요 → 휴대폰 앱 → 랭킹 화면 글을 복사해서 붙여넣기'),
]
NAMES = {k: n for k, n, _, _ in PLATFORMS}

_NOISE = re.compile(r'(쿠폰|할인율|판매가|원가|적립|무료배송|배송비|도착|리뷰|평점|구매|별점|^\d[\d,]*원?$|^[\d.,\s()]+$|^\(?\d+\)?$|품절|광고|AD$)')
_PRICE = re.compile(r'\d[\d,]{2,}\s*원')
STOP = set('''무료배송 무료 배송 당일 당일발송 정품 국내 국내산 특가 한정 한정수량 할인 세일 추가 증정 사은품 신상 신상품 인기 베스트 BEST best 1위 단독 공식 최저가
가성비 대용량 선택 택1 골라담기 모음 모음전 총 개 개입 팩 입 세트 구성 외 및 용 the and for 신선집중 순차출고 순차발송 주문폭주 주문폭증 행사 파격 역대급 앵콜 긴급편성
블랙프라이데이 G마켓 G마켓단독 쿠팡 옥션 11번가 올웨이즈 네이버 랭킹 실시간 전체 카테고리 선정 기준 순위 더보기 장바구니 로켓배송 로켓와우 오늘출발 내일 지마켓 기획 기획전 균일가 런칭특가 타임특가 쿠폰 원 부터 할인특가 최대'''.split())


def is_title(line):
    s = line.strip()
    if len(s) < 6 or len(s) > 150:
        return False
    if _PRICE.search(s) or _NOISE.search(s):
        return False
    return sum(ch.isalpha() for ch in s) >= 4


def words_of(title):
    t = re.sub(r'[\(\[\{（【][^\)\]\}）】]{0,30}[\)\]\}）】]', ' ', title)   # (스파오) [브랜드] 같은 괄호 빼기
    out = []
    for w in re.split(r'[\s/+,·|_~!?:;"\'*&]+', t):
        w = w.strip('-.').strip()
        if len(w) < 2 or w in STOP or re.fullmatch(r'[\d.,xX×*]+[a-zA-Z가-힣]{0,3}', w):   # 500ml, 10kg, 20팩 같은 용량은 빼기
            continue
        out.append(w)
    return out


def parse(text):
    titles, seen = [], set()
    for line in (text or '').splitlines():
        s = re.sub(r'^\s*\d{1,3}[.)위]?\s+', '', line).strip()   # 앞 순위 숫자
        if is_title(s) and s not in seen:
            seen.add(s)
            titles.append(s)
    titles = [t for t in titles if len(words_of(t)) >= 2]       # 'G마켓 베스트' 같은 머리글 빼기
    cand = set()
    for t in titles:
        cand.update(words_of(t))
    flat = [re.sub(r'\s+', '', t) for t in titles]
    # '물티슈'는 '아기물티슈' 안에도 있으니 같이 셈 (붙여 쓴 낱말)
    cnt = Counter({w: sum(1 for t in flat if w in t) for w in cand})
    return titles, cnt


def parse_ranked_keywords(text):
    """데이터랩 '인기검색어'처럼 [순위 + 짧은 검색어] 목록 → [(순위, 검색어)]."""
    lines = [l.strip() for l in (text or '').splitlines() if l.strip()]
    out, seen = [], set()
    for i, l in enumerate(lines):
        m = re.match(r'^(\d{1,3})[.위]?\s*([^\d\s].{0,28})$', l)
        if m:
            r, kw = int(m.group(1)), m.group(2).strip()
        elif re.fullmatch(r'\d{1,3}', l) and i + 1 < len(lines) and 1 < len(lines[i + 1]) <= 28 and not re.match(r'^\d', lines[i + 1]):
            r, kw = int(l), lines[i + 1]
        else:
            continue
        if 1 <= r <= 500 and kw not in seen and kw not in STOP and len(kw) >= 2 and not _NOISE.search(kw):
            seen.add(kw)
            out.append((r, kw))
    return out


def platform_key(platform, url=''):
    """쿠팡은 키워드마다 따로 (요가복 판매량순 · 물티슈 판매량순 …)."""
    if platform == 'coupang':
        from urllib.parse import urlparse, parse_qs
        q = (parse_qs(urlparse(url or '').query).get('q') or [''])[0].strip()
        return 'coupang:' + q[:20] if q else 'coupang'
    return platform


def name_of(key):
    if key.startswith('coupang:'):
        return f"쿠팡 '{key[8:]}'"
    return NAMES.get(key, key)


def clean_items(items):
    out, seen = [], set()
    for x in (items or [])[:100]:
        if not isinstance(x, dict):
            continue
        tt = re.sub(r'\s+', ' ', str(x.get('t') or '')).strip()[:120]
        img = str(x.get('img') or '')[:600]
        href = str(x.get('href') or '')[:600]
        if len(tt) < 4 or tt in seen or not img.startswith(('https://', 'http://')):
            continue
        seen.add(tt)
        out.append({'t': tt, 'img': img, 'href': href if href.startswith(('https://', 'http://')) else ''})
    return out


def merge(saved, platform, text, at='', url='', items=None):
    """saved = {key: {'titles': [...], 'words': {w: n}, 'prev': {...}, 'at': ..}} → 새 결과로 바꿔 넣기 (직전 결과는 prev로 → 🆕 표시)."""
    key = platform_key(platform, url)
    if platform == 'datalab':
        ranked = parse_ranked_keywords(text)
        titles = [k for _, k in ranked]
        cnt = Counter({k: (3 if r <= 20 else 2 if r <= 100 else 1) for r, k in ranked})
    else:
        titles, cnt = parse(text)
    saved = dict(saved or {})
    if titles:
        old = saved.get(key) or {}
        saved[key] = {'titles': titles[:300], 'words': dict(cnt.most_common(200)), 'at': at,
                      'prev': old.get('words') or old.get('prev') or {}, 'url': url, 'items': clean_items(items)}
    return saved, len(titles)


def per_platform(saved, top=12):
    """쇼핑몰별 지금 TOP: 상품 이름 순서대로 + 많이 나온 낱말 (🆕 = 직전 새로고침 땐 없던 낱말)."""
    out = []
    for key, d in (saved or {}).items():
        prev = set(d.get('prev') or {})
        words = sorted((d.get('words') or {}).items(), key=lambda x: -x[1])[:top]
        out.append({'key': key, 'name': name_of(key), 'at': d.get('at', ''), 'titles': (d.get('titles') or [])[:top],
                    'words': [{'w': w, 'n': n, 'new': bool(prev) and w not in prev} for w, n in words], 'url': d.get('url', ''),
                    'items': (d.get('items') or [])[:top]})
    out.sort(key=lambda x: x['at'], reverse=True)
    return out


def ranking(saved, min_count=2, limit=80):
    tot, where, malls = Counter(), {}, {}
    for pf, d in (saved or {}).items():
        for w, n in (d.get('words') or {}).items():
            tot[w] += n
            where.setdefault(w, []).append(name_of(pf))
            malls.setdefault(w, set()).add(pf.split(':')[0].replace('datalab', 'naver'))
    rows = []
    for w, n in tot.most_common():
        multi = len(malls[w]) >= 2                      # 쇼핑몰이 2곳 이상 (쿠팡 키워드 여러 개는 1곳)
        if n < min_count and not multi:
            continue
        rows.append({'키워드': w, '등장 상품 수': n, '플랫폼': ', '.join(where[w]), '여러 곳': multi})
        if len(rows) >= limit:
            break
    rows.sort(key=lambda r: (-int(r['여러 곳']), -r['등장 상품 수']))
    return rows


def refresh_urls(b):
    """[🔄 지금 모두 새로고침] · 자동 새로고침 때 확장이 열 주소들."""
    urls = dict({k: u for k, _, u, _ in PLATFORMS}, **(b.get('urls') or {}))
    from urllib.parse import quote
    out = []
    for k, _, _, _ in PLATFORMS:
        u = urls.get(k, '')
        if not u or k == 'alwayz':
            continue
        if '{kw}' in u:
            for kw in [x.strip() for x in str(b.get('cp_kws') or '').split(',') if x.strip()][:5]:
                out.append(u.replace('{kw}', quote(kw)))
        elif k != 'auction' or 'best' in u.lower():       # 옥션은 베스트 주소를 넣어야 자동으로 읽음
            out.append(u)
    return out
