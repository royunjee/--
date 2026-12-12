"""🍎 국내 도매 (과일·농산물 위탁판매) — 도매처 목록 + 국내 마진 계산 + 후보 상품.
도매처 가격은 사업자 로그인 뒤에만 보여서 자동으로 가져오지 않아요 (사장님이 복사·붙여넣기 또는 직접 입력)."""
import re
from urllib.parse import quote

NAVER = 'https://search.naver.com/search.naver?query='

# 2026-11-15 웹 검색으로 확인한 공개 정보. 주소를 확실히 모르면 네이버 검색으로 연결. 중간상: 직접(산지·공장) < 직수입 < 플랫폼(여러 공급사 모음).
def _s(group, name, url, direct, kind, consign, cond, memo, src):
    return {'group': group, 'name': name, 'url': url, 'direct': direct, 'kind': kind, 'consign': consign, 'cond': cond, 'memo': memo, 'src': src}


# 주소 확인: 행운프레시·오송유통·도매꾹 = 사이트/소개글에 나온 주소 · 도매로팜 = 사이트 조회 기록(domeropam.kr) ·
# 에코앤팜·대봉유통 = 회사 이메일 도메인(econfarm.co.kr, daebongcompany.com) → 안 열리면 사장님이 주소를 고쳐 넣기.
# 주소를 못 찾은 곳은 '' → 화면에서 사장님이 한 번 넣으면 저장 (네이버 검색으로 보내지 않음).
SUPPLIERS = [
    _s('🍎 과일·농산물', '농장 직거래', '', '① 산지 직접', '농장·농원과 직접 계약', '협의',
       '품목+지역으로 검색 (예: 경북 사과 농장 도매)', '중간상 없음 → 마진 가장 큼. 사이트가 없는 곳이 많아 농장에 직접 연락 ("경북 사과 농장 도매"처럼 품목+지역으로 찾기). 농장 홈페이지를 찾으면 주소를 넣어 두세요', '윈들리 블로그'),
    _s('🍎 과일·농산물', '에코앤팜', 'https://econfarm.co.kr/', '② 산지직송 B2B', '산지 과일 B2B (500종+)', '예', '확인 필요',
       '상세페이지·교육 지원 · 단순변심 반품 불가', '셀러나우'),
    _s('🍎 과일·농산물', '대봉유통', 'https://daebongcompany.com/', '② 산지 네트워크', '농산물 B2B (1,000종+)', '확인 필요', '대량은 사전 협의',
       '주요 산지와 직접 연계 · 단순변심 반품 불가', '셀러나우'),
    _s('🍎 과일·농산물', '행운프레시', 'https://luckyfresh.co.kr/', '③ 플랫폼', '과일·농산물 B2B', '예 (자동 발주·송장)', '사업자 · 가입비 없음 · 최소 1건 · 예치금 없음',
       '쿠팡·스마트스토어·11번가 연동 · 상세페이지 스튜디오(이 회사 상품 판매에만)', '사이트 첫 화면'),
    _s('🍎 과일·농산물', '셀러서밋', '', '③ 플랫폼', '과일 위탁 전문 (+농수산)', '예', '확인 필요', '과일 위탁 전문으로 소개됨', '윈들리·leedolife'),
    _s('🍎 과일·농산물', '도매로팜', 'https://domeropam.kr/', '③ 플랫폼', '농수산물·과일 B2B', '예 (포장·출고 대행)', '예치금 10만원부터',
       '사과·한라봉·귤·고구마 등 50종+ · 1~2일 출고', '셀러나우'),
    _s('🍎 과일·농산물', '팜코치 B2B', '', '③ 플랫폼', '농산물·식자재 (1,000종+)', '예 (전 상품)', '사업자 인증', '시즌 과일 업데이트', '셀러나우'),
    _s('🍎 과일·농산물', '단골마트', '', '③ 플랫폼', '식품·신선식품', '예', '사업자 전용', '신선·냉장·냉동 단순변심 반품 불가', '셀러나우'),
    _s('🧺 생활용품 (다이소형)', '차이나꾹 → 1688 공장', '/chinaggook', '① 공장 직접', '중국 공장 (다이소 상품 대부분과 같은 산지)', '구매대행', '이 프로그램에 연결됨',
       '중간상 가장 적음 · 원가 가장 쌈 · 배송 1~2주 · KC 인증 필요 품목 주의', '이 프로그램'),
    _s('🧺 생활용품 (다이소형)', '오송유통', 'https://www.osong.shop', '② 직수입', '리빙·생활잡화·소형가전', '예 (전 상품 무료배송)', '오전 11시 전 주문 당일 출고',
       '중간 유통 없는 직공급 · 쿠팡용 실속형 소량 상품 · 단순변심 반품 제한', '셀러나우'),
    _s('🧺 생활용품 (다이소형)', '셀러중심', '', '② 직수입', '생활·주방·차량·반려 (15개 분류)', '확인 필요', '사업자 인증 폐쇄몰',
       '중국 현지 공장 직거래 · 상세페이지 사용 가능', '셀러나우'),
    _s('🧺 생활용품 (다이소형)', '잡동산이', '', '③ 도매몰', '생활잡화·주방·욕실·청소 (약 2,900종)', '확인 필요', '회원 전용',
       '최저가 정책 · 세금계산서 발행', '셀러나우'),
    _s('🧺 생활용품 (다이소형)', '도매링크', '', '③ 도매몰', '생활·잡화·소형가전', '확인 필요', '사업자 · 예치금 10만원 단위', '일부 가전 배송비 별도', '셀러나우'),
    _s('🧺 생활용품 (다이소형)', '도매꾹 · 도매매', 'https://domeggook.com/', '③ 플랫폼', '종합 (제조사 판매자도 있음)', '도매매 = 위탁', '회원가입',
       '판매자 정보에서 \'제조\' 업체를 고르면 중간상 줄일 수 있음', '여러 블로그'),
    _s('🌏 해외 도매 (가장 쌈)', '1688 (차이나꾹 구매대행)', '/chinaggook', '① 공장 직접', '중국 공장 도매가 · 의류·생활용품 전부', '구매대행 (국내 도착 후 발송)', '이 프로그램에 연결됨',
       '해외 중 가장 쌈 · 원가 계산(관세·국제배송)은 상품 화면에서 위안으로', '이 프로그램'),
    _s('🌏 해외 도매 (가장 쌈)', '이우 도매시장 (义乌购)', 'https://www.yiwugo.com/', '① 시장 상인 직접', '세계 최대 잡화 도매시장 (다이소형 소품)', '아니요 (대량·사입)', '중국어 · 박스 단위',
       '다이소형 소품의 원산지 시장 · 묶음 세트용 대량 사입에 좋음', '공개 사이트'),
    _s('🌏 해외 도매 (가장 쌈)', '알리바바 (Alibaba.com)', 'https://www.alibaba.com/', '① 공장 직접', '해외 공장 B2B (OEM·자체 브랜드)', '아니요 (대량)', '최소 주문 수량(MOQ) 있음',
       '대량 생산·자체 브랜드에 강함 · 품질 검수는 직접', 'SaleHoo 비교'),
    _s('🌏 해외 도매 (가장 쌈)', 'DHgate', 'https://www.dhgate.com/', '③ 플랫폼', '중국 판매자 소량 도매', '예 (해외 직배송)', '최소 수량 없는 상품 많음',
       '1개부터 시험 구매하기 좋음 · 배송 1~3주', 'SaleHoo 비교'),
    _s('🌏 해외 도매 (가장 쌈)', '알리익스프레스', 'https://www.aliexpress.com/', '③ 플랫폼', '중국 판매자 소매·소량', '예 (해외 직배송)', '회원가입',
       '샘플 1개 사보기용 · 쿠팡 출고기한 안에 못 보내 위탁엔 안 맞음', '일반 정보'),
    _s('🧺 생활용품 (다이소형)', '오너클랜', 'https://www.ownerclan.com/', '③ 플랫폼', '종합 도매', '예', '회원가입', '상품 DB·품절 관리 편함', 'leedolife'),
]


def with_urls(saved):
    """사장님이 넣은 주소(설정 'supplier_urls')로 덮어쓰기."""
    saved = saved or {}
    return [dict(x, url=saved.get(x['name']) or x['url'], user_url=bool(saved.get(x['name']))) for x in SUPPLIERS]
DEFAULTS = {'fee_pct': 10.8, 'ship_fee_pct': 3.3, 'loss_pct': 3.0, 'target_profit': 3000, 'ship_charge': 0, 'ship_cost': 0}


def margin(supply, price, s=None, ship_cost=None, taxable=False):
    """국내 위탁 1건 순이익. supply=도매가(택배비 포함이면 ship_cost 0), price=쿠팡 판매가, ship_charge=고객이 내는 배송비.
    수수료 = (판매가+고객 배송비)… 판매가 × fee_pct + 고객 배송비 × 3.3% · 파손·클레임 손실 = 판매가 × loss_pct.
    과일 같은 가공 안 한 농산물은 부가세 면세라 부가세는 빼지 않아요."""
    s = dict(DEFAULTS, **(s or {}))
    ship_cost = s['ship_cost'] if ship_cost is None else ship_cost
    price, supply = float(price or 0), float(supply or 0)
    fee = price * s['fee_pct'] / 100 + s['ship_charge'] * s['ship_fee_pct'] / 100
    loss = price * s['loss_pct'] / 100
    vat = max(0.0, (price + s['ship_charge'] - supply - ship_cost) / 11) if taxable else 0.0   # 생활용품 = 과세 (매출세액−매입세액 대략)
    profit = price + s['ship_charge'] - supply - ship_cost - fee - loss - vat
    return {'부가세': int(round(vat)), '판매가': int(price), '도매가': int(supply), '택배비': int(ship_cost), '수수료': int(round(fee)), '손실 대비': int(round(loss)),
            '순이익': int(round(profit)), '이익률(%)': round(profit / price * 100, 1) if price else 0.0}


def price_for(supply, profit, s=None, ship_cost=None, taxable=False):
    s = dict(DEFAULTS, **(s or {}))
    ship_cost = s['ship_cost'] if ship_cost is None else ship_cost
    if taxable:   # 부가세가 끼면 공식이 꺾여서 10원씩 올려 찾기
        p = price_for(supply, profit, s, ship_cost)
        while margin(supply, p, s, ship_cost, True)['순이익'] < profit and p < 10_000_000:
            p += 10
        return p
    k = 1 - (s['fee_pct'] + s['loss_pct']) / 100
    p = (float(supply) + ship_cost + profit + s['ship_charge'] * s['ship_fee_pct'] / 100 - s['ship_charge']) / k
    return int(-(-p // 10) * 10)


def proposals(item, s=None):
    s = dict(DEFAULTS, **(s or {}))
    sup, sc = item.get('supply') or 0, item.get('ship_cost')
    sc = s['ship_cost'] if sc in (None, '') else float(sc)
    tx = bool(item.get('taxable'))
    out = [('손익분기', price_for(sup, 0, s, sc, tx)), (f"목표 이익 {int(s['target_profit']):,}원", price_for(sup, s['target_profit'], s, sc, tx))]
    comp = item.get('comp') or 0
    if comp:
        out.append(('경쟁가 −100원', max(100, int(comp) - 100)))
    rows = []
    for name, p in out:
        r = margin(sup, p, s, sc, tx)
        rows.append(dict(r, 이름=name, 판정='추천' if r['순이익'] >= s['target_profit'] else ('손해' if r['순이익'] < 0 else '이익 적음')))
    return rows


PRICE = re.compile(r'(\d{1,3}(?:,\d{3})+|\d{4,7})\s*원')


LABEL = re.compile(r'^(정상가|판매가|공급가|도매가|할인가|소비자가|권장가|가격|최저가|위탁가)\s*[:：]?\s*$')


def parse_list(text):
    """도매처 상품 목록 글자 → [{'name','supply'}].
    한 줄에 '상품명 … 12,900원'이면 그대로, 상품명 줄 다음에 가격 줄들이 오면 마지막 가격(보통 할인·공급가)을 도매가로."""
    out, cur = [], None
    for line in (text or '').replace('\r', '').split('\n'):
        l = line.strip()
        if not l:
            continue
        ps = PRICE.findall(l)
        head = PRICE.split(l)[0].strip(' -·|:') if ps else l
        if ps and head and not LABEL.match(head) and len(head) >= 4:
            cur = {'name': re.sub(r'\s+', ' ', head)[:80], 'supply': int(ps[-1].replace(',', ''))}
            out.append(cur)
            cur = None
        elif ps:
            if cur is not None:
                cur['supply'] = int(ps[-1].replace(',', ''))
        elif len(l) >= 4 and not LABEL.match(l) and not re.match(r'^(장바구니|구매|품절|위탁|배송|무료|리뷰|찜|\d+%|\d)', l):
            cur = {'name': re.sub(r'\s+', ' ', l)[:80], 'supply': 0}
            out.append(cur)
    seen, res = set(), []
    for o in out:
        if o['supply'] >= 500 and o['name'] not in seen:
            seen.add(o['name'])
            res.append(o)
    return res[:300]


def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS dom_items (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, supplier TEXT DEFAULT '',
                 url TEXT DEFAULT '', supply INTEGER DEFAULT 0, ship_cost TEXT DEFAULT '', comp INTEGER DEFAULT 0,
                 sell_price INTEGER DEFAULT 0, memo TEXT DEFAULT '', created TEXT DEFAULT '')""")
    c.commit()


def items(c):
    init(c)
    return [dict(r) for r in c.execute('SELECT * FROM dom_items ORDER BY id DESC')]


def add(c, name, supply, supplier='', url='', comp=0, ship_cost='', memo=''):
    from . import db
    init(c)
    old = c.execute('SELECT id FROM dom_items WHERE name=? AND supplier=?', (name, supplier)).fetchone()
    if old:
        c.execute('UPDATE dom_items SET supply=?, url=COALESCE(NULLIF(?, ""), url) WHERE id=?', (int(supply), url, old[0]))
        c.commit()
        return old[0], False
    cur = c.execute('INSERT INTO dom_items (name, supplier, url, supply, ship_cost, comp, memo, created) VALUES (?,?,?,?,?,?,?,?)',
                    (name, supplier, url, int(supply), str(ship_cost or ''), int(comp or 0), memo, db.now()))
    c.commit()
    return cur.lastrowid, True


def update(c, iid, **kw):
    init(c)
    keys = [k for k in kw if k in ('name', 'supplier', 'url', 'supply', 'ship_cost', 'comp', 'sell_price', 'memo')]
    if keys:
        c.execute('UPDATE dom_items SET ' + ', '.join(f'{k}=?' for k in keys) + ' WHERE id=?', [kw[k] for k in keys] + [int(iid)])
        c.commit()


def delete(c, iid):
    init(c)
    c.execute('DELETE FROM dom_items WHERE id=?', (int(iid),))
    c.commit()


FRUIT = {x['name'] for x in SUPPLIERS if x['group'].startswith('🍎')}
OVERSEAS = {x['name'] for x in SUPPLIERS if x['group'].startswith('🌏')}


def taxable(supplier):
    """과일·농산물 도매처 상품은 면세, 나머지(생활용품 등)는 과세로 봄."""
    return supplier not in FRUIT
