"""💰 자금 관리 (v102) — 매입비 · 실제 순이익 · 정산/빠른정산 · 생활비로 꺼낼 수 있는 돈.

- 계산만 해요. 쿠팡·네이버 정산금을 자동으로 조회·인출하거나 차이나꾹에 자동 주문하지 않아요.
- 인출(빠른정산·셀러월렛)은 각 판매자센터에서 사장님이 직접 신청 → 여기 장부에 기록 → 입금 확인.
"""
import re

DEFAULTS = {'start_fund': 300000, 'max_fund': 1000000, 'target_profit': 5000, 'month_min': 500, 'month_max': 1000,
            'tax_pct': 10, 'return_pct': 5, 'reorder_pct': 100, 'ad_budget': 0}

CALC_DEFAULTS = {'unit_cost': 4000, 'qty': 500, 'agent_pct': 0, 'intl': 0, 'duty': 0, 'price': 19900, 'fee_pct': 12,
                 'rg_fee': 0, 'ad': 0, 'fast_pct': 0}

# 마켓별 정산 (확인한 자료 기준 · 바뀔 수 있어요 → 판매자센터에서 최신 확인)
SETTLE = [
    {'market': '쿠팡', 'normal': '구매확정 기준 주정산·월정산 (월정산은 말일 기준 15영업일 뒤 등 · 길게는 40~50일)',
     'fast': '셀러월렛: 전날 매출의 90%를 다음 날 (광고비·배송수수료 먼저 빼고) · 로켓그로스는 고객 결제 기준',
     'cost': '하나 쿠팡 셀러 체크카드로 쓰면 무료 · 계좌 현금 인출(팩토링)은 수수료 있음 (2024년 보도 기준 연 4.46%)',
     'where': 'WING 앱 → 셀러월렛', 'url': 'https://wing.coupang.com/'},
    {'market': '스마트스토어', 'normal': '구매확정(또는 반품·교환 완료) 다음 영업일 · 자동 구매확정은 배송완료 후 약 8일',
     'fast': '빠른정산: 택배 집화일 + 1영업일 (구매확정 안 기다림 · 평균 2~3일)',
     'cost': '무료', 'where': '스마트스토어센터 → 정산관리 → 빠른정산 (조건: 네이버페이 · 최근 3개월 연속 월 20건 이상 · 반품률 20% 미만)',
     'url': 'https://sell.smartstore.naver.com/'},
    {'market': 'G마켓 · 옥션', 'normal': '구매확정 다음 영업일',
     'fast': '스타배송 상품은 출고 다음 날 90% 빠른정산', 'cost': '판매자센터 확인', 'where': 'ESM PLUS → 정산관리', 'url': 'https://www.esmplus.com/'},
    {'market': '11번가', 'normal': '구매확정 후 2영업일',
     'fast': "'오늘발송' 판매자 대상 빠른정산 (배송완료 다음 날)", 'cost': '판매자센터 확인', 'where': '셀러오피스 → 정산관리', 'url': 'https://soffice.11st.co.kr/'},
]
KINDS = ['일반정산', '빠른정산', '셀러월렛(카드)', '셀러월렛(계좌 인출)']
STATES = ['💤 정산 예정', '📝 빠른정산 신청함', '✅ 입금 확인', '❌ 취소·보류']
MARKETS = ['쿠팡', '스마트스토어', 'G마켓', '옥션', '11번가', '기타']


def num(v, default=0, lo=0, hi=10**10, as_float=False):
    try:
        x = float(str(v).replace(',', '').strip())
    except (TypeError, ValueError):
        return default
    x = max(lo, min(hi, x))
    return x if as_float else int(round(x))


def calc(d):
    """매입·순이익 계산. 모든 금액은 원, %는 숫자(12 = 12%). 반환 dict."""
    c = {k: num(d.get(k), v, as_float=k.endswith('pct')) for k, v in CALC_DEFAULTS.items()}
    unit = c['unit_cost'] * (1 + c['agent_pct'] / 100) + c['intl'] + c['duty']          # 개당 들어간 돈 (도착까지)
    fee = c['price'] * c['fee_pct'] / 100
    fast = c['price'] * c['fast_pct'] / 100
    per = c['price'] - unit - fee - c['rg_fee'] - c['ad'] - fast                         # 개당 순이익
    buy = c['unit_cost'] * c['qty']
    landed = unit * c['qty']
    profit = per * c['qty']
    k = 1 - (c['fee_pct'] + c['fast_pct']) / 100
    be_price = (unit + c['rg_fee'] + c['ad']) / k if k > 0 else 0
    return {'in': c, '개당 원가(도착까지)': round(unit), '개당 수수료': round(fee), '개당 빠른정산 비용': round(fast),
            '개당 순이익': round(per), '마진율(%)': round(per / c['price'] * 100, 1) if c['price'] else 0,
            '총 매입비(물건값)': round(buy), '총 투입금(도착까지)': round(landed), '완판 시 순이익': round(profit),
            '완판 시 회수액': round(landed + profit), '투자 대비 이익(%)': round(profit / landed * 100, 1) if landed else 0,
            '손익분기 판매가': int(-(-be_price // 10) * 10) if be_price else 0,
            '원금 회수 판매량': _payback(landed, c['price'] - fee - fast - c['rg_fee'] - c['ad'], c['qty'])}


def _payback(landed, net, qty):
    """투입금을 되찾으려면 몇 개 팔아야 하나. 산 수량 안에서 못 되찾으면 None."""
    if net <= 0:
        return None
    n = int(-(-landed // net))
    return n if n <= qty else None


def fund_check(r, s):
    """자금 한도 확인: 총 투입금이 최대 동원 자금을 넘는지 · 지금 자금으로 살 수 있는 수량."""
    landed, per_unit = r['총 투입금(도착까지)'], r['개당 원가(도착까지)'] or 1
    return {'over_max': landed > s['max_fund'], 'over_start': landed > s['start_fund'],
            'qty_start': int(s['start_fund'] // per_unit), 'qty_max': int(s['max_fund'] // per_unit)}


def withdrawable(ledger, s, next_buy=0, ad_budget=None):
    """생활비로 꺼내도 되는 돈 = 입금 확인된 정산금 − 다음 매입비 − 세금 적립 − 반품 대비 − 광고 예산 − 이미 꺼낸 돈."""
    got = sum(int(x.get('amount') or 0) - int(x.get('fee') or 0) for x in ledger if x.get('state') == STATES[2])
    coming = sum(int(x.get('amount') or 0) - int(x.get('fee') or 0) for x in ledger if x.get('state') in STATES[:2])
    taken = sum(int(x.get('withdrawn') or 0) for x in ledger)
    tax = round(got * s['tax_pct'] / 100)
    ret = round(got * s['return_pct'] / 100)
    ad = s['ad_budget'] if ad_budget is None else ad_budget
    left = got - next_buy - tax - ret - ad - taken
    return {'입금 확인': got, '들어올 예정': coming, '다음 매입비 확보': next_buy, '세금 적립': tax, '반품 대비': ret,
            '광고 예산': ad, '이미 꺼낸 돈': taken, '꺼내도 되는 돈': max(0, left), '부족': min(0, left)}


def clean_entry(f):
    m = f.get('market') if f.get('market') in MARKETS else '기타'
    k = f.get('kind') if f.get('kind') in KINDS else KINDS[0]
    st = f.get('state') if f.get('state') in STATES else STATES[0]
    date = str(f.get('date') or '').strip()[:10]
    if date and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date):
        date = ''
    return {'market': m, 'kind': k, 'state': st, 'amount': num(f.get('amount')), 'fee': num(f.get('fee')), 'date': date,
            'withdrawn': num(f.get('withdrawn')), 'memo': str(f.get('memo') or '').strip()[:120]}
