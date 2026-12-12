"""🔎 로켓 없는 상품 찾기 (v100).

쿠팡 검색 결과(사장님 크롬이 연 화면)에서 상품마다 로켓 표시를 읽어
- 키워드별: 로켓배송 / 판매자로켓(=로켓그로스) / 로켓 없음 비율
- 로켓 없는데 리뷰가 많은 상품 = 수요는 있는데 빠른 배송이 없는 자리 → 로켓그로스로 들어갈 후보
쿠팡 공식 API에는 검색 결과·로켓 여부가 없어서 화면을 읽는 방식이에요 (사장님 크롬이 평소처럼 여는 것과 같음 · 자주 돌리지 않기).
"""
import re
from urllib.parse import quote, urlparse, parse_qs

KINDS = ('판매자로켓', '로켓배송', '로켓직구', '로켓프레시', '')
MAX_KWS = 20


def search_url(kw):
    return f'https://www.coupang.com/np/search?q={quote(kw)}&listSize=36#sd-rgscan'


def kw_of(url):
    return (parse_qs(urlparse(url or '').query).get('q') or [''])[0].strip()[:40]


def clean_items(items):
    out, seen = [], set()
    for x in (items or [])[:80]:
        if not isinstance(x, dict):
            continue
        t = re.sub(r'\s+', ' ', str(x.get('t') or '')).strip()[:120]
        href = str(x.get('href') or '')
        m = re.search(r'/vp/products/(\d+)', href)
        pid = m.group(1) if m else ''
        if len(t) < 4 or (pid and pid in seen):
            continue
        seen.add(pid or t)
        try:
            price = int(str(x.get('price') or 0).replace(',', '') or 0)
        except ValueError:
            price = 0
        try:
            rev = int(str(x.get('reviews') or 0).replace(',', '') or 0)
        except ValueError:
            rev = 0
        kind = str(x.get('rocket') or '')
        img = str(x.get('img') or '')
        out.append({'t': t, 'price': price, 'reviews': rev, 'rocket': kind if kind in KINDS else '로켓배송',
                    'ad': bool(x.get('ad')), 'pid': pid,
                    'href': href if href.startswith('https://www.coupang.com/') else (f'https://www.coupang.com/vp/products/{pid}' if pid else ''),
                    'img': img if img.startswith(('https://', 'http://')) else ''})
    return out


def summarize(items):
    n = len(items)
    cnt = {k or '로켓 없음': sum(1 for x in items if x['rocket'] == k) for k in KINDS}
    none = [x for x in items if not x['rocket'] and not x['ad']]
    none.sort(key=lambda x: -x['reviews'])
    rocket_share = round(100 * (n - cnt['로켓 없음']) / n) if n else 0
    top_rev = none[0]['reviews'] if none else 0
    # 기회 점수(0~100): 로켓이 적을수록 + 로켓 없는 상품의 리뷰(수요)가 많을수록. 참고용 — 판매량 아님.
    demand = min(1.0, (top_rev / 2000.0) ** 0.5) if top_rev else 0
    score = round((100 - rocket_share) * 0.6 + demand * 40) if n else 0
    return {'n': n, 'cnt': cnt, 'rocket_share': rocket_share, 'none': none[:12], 'score': score,
            'verdict': '⭐ 기회' if score >= 60 and none else ('보통' if score >= 35 else '로켓 많음')}
