"""실전 순이익 계산기: 판매가에서 '통장에 실제로 남는 돈'까지.
모든 비용은 사용자가 고칠 수 있는 입력값(가정)이다. 수수료·로켓그로스 요금·관세는 판매 조건마다 다르니 꼭 확인해서 넣는다."""
import math

DEFAULT_RULES = {  # 자동 분류 기준 (설정에서 바꿀 수 있음)
    'p1_profit': 5000, 'p1_margin': 25.0,   # 우선 검토
    'p2_profit': 3000,                       # 추가 검토
    'hold_margin': 15.0,                     # 이 이익률 미만이면 보류
}
CLASSES = ['🟢 우선 검토', '🟡 추가 검토', '⚪ 보류', '🔴 제외']
VAT_MODES = ['계산 안 함 (간이·면세 또는 따로 관리)', '일반과세자: 부가세 납부액 빼기']


def calc(sell, goods, intl=0, domestic=0, fee_pct=11.0, etc=0, returns=0, ad=0, vat_mode=0):
    """sell: 판매가(소비자가, 부가세 포함), goods: 상품 원가(원, 중국 매입·대행수수료·관세 포함).
    vat_mode=1: 매출 부가세(판매가/11) − 매입 부가세(수수료·물류·기타·상품원가에 포함된 10% 가정)을 비용으로 뺀다 (추정)."""
    sell = float(sell or 0)
    fee = sell * float(fee_pct) / 100
    costs = float(goods or 0) + float(intl or 0) + float(domestic or 0) + float(etc or 0) + float(returns or 0) + float(ad or 0)
    vat = 0.0
    if vat_mode == 1 and sell:
        vat = max(0.0, sell / 11 - (fee + float(domestic or 0) + float(etc or 0) + float(goods or 0)) / 11)
    profit = sell - fee - costs - vat
    return {'판매 수수료': round(fee), '부가세 납부(추정)': round(vat), '총비용': round(fee + costs + vat),
            '순이익': round(profit), '이익률(%)': round(profit / sell * 100, 1) if sell else None}


def price_for_target(goods, intl=0, domestic=0, fee_pct=11.0, etc=0, returns=0, ad=0, vat_mode=0,
                     target_profit=None, target_margin=None, round_to=100):
    """목표 순이익(원) 또는 목표 이익률(%)을 남기는 최소 판매가 (100원 단위 올림). 둘 다 주면 더 높은 쪽."""
    fixed = float(goods or 0) + float(intl or 0) + float(domestic or 0) + float(etc or 0) + float(returns or 0) + float(ad or 0)
    f = float(fee_pct) / 100
    v = 1 / 11 if vat_mode == 1 else 0.0
    # 부가세 모드: profit = sell(1 - f - v + f·v) - fixed + (domestic+etc+goods)·v
    credit = (float(domestic or 0) + float(etc or 0) + float(goods or 0)) * v
    k = 1 - f - v + f * v
    cands = []
    if target_profit is not None:
        if k > 0:
            cands.append((float(target_profit) + fixed - credit) / k)
    if target_margin is not None:
        k2 = k - float(target_margin) / 100
        if k2 > 0:
            cands.append((fixed - credit) / k2)
    if not cands:
        return None
    return int(math.ceil(max(cands) / round_to) * round_to)


def classify(profit, margin, rules=None, missing=False, risky=False):
    r = dict(DEFAULT_RULES, **(rules or {}))
    if missing or profit is None or margin is None:
        return '⚪ 보류', '비용·판매가 정보 부족'
    if profit <= 0:
        return '🔴 제외', '적자'
    if risky:
        return '🔴 제외', '인증·위험 상품 확인 필요'
    if margin < r['hold_margin']:
        return '⚪ 보류', f"이익률 {margin}% < {r['hold_margin']}%"
    if profit >= r['p1_profit'] and margin >= r['p1_margin']:
        return '🟢 우선 검토', f"순이익 {r['p1_profit']:,}원↑ · 이익률 {r['p1_margin']}%↑"
    if profit >= r['p2_profit']:
        return '🟡 추가 검토', f"순이익 {r['p2_profit']:,}원↑"
    return '⚪ 보류', f"순이익 {r['p2_profit']:,}원 미만"


def from_settings(sell, goods, s, intl=None):
    """프로그램 설정값으로 계산 (TOP 20 등에서 사용)."""
    dom = float(s.get('rg_krw', 0)) if s.get('use_rg') else float(s.get('domestic_krw', 0))
    return calc(sell, goods, s['intl_krw'] if intl is None else intl, dom, s['fee_pct'], s['extra_krw'],
                s.get('return_krw', 0), s.get('ad_krw', 0), int(s.get('vat_mode', 0)))
