"""🏆 쿠팡 아이템위너 가격 맞추기 (v68).

쿠팡은 같은 상품을 여러 판매자가 팔면 한 화면(상품 페이지)에 '위너' 한 명만 보여 줘요. 보통 가격이 가장 싸고 배송이 빠른 판매자.
- 확인: 사장님 크롬(쇼핑몰 도우미)이 내 상품의 쿠팡 화면을 최소화된 창에서 열어 → 지금 보이는 가격·판매자를 읽어 옴.
  쿠팡 공식 API에는 위너 정보가 없어서 화면을 읽는 방식이에요 (사장님 크롬이 평소처럼 여는 것과 같음).
- 제안: 위너가 아니면 위너 가격 − 내림 단위(기본 10원). 단, '바닥가'(이보다 싸면 개당 이익이 최소이익보다 적음) 밑으로는 절대 안 내림.
- 적용: 사장님이 [적용]을 누르거나, '자동 맞추기'를 켰을 때만. 자동은 옵션마다 3시간에 1번 · 하루 5번까지.
"""
import time

STEP = 10
MIN_PROFIT = 1000
AUTO_GAP = 3 * 3600
AUTO_DAY_MAX = 5


def floor_price(p, s, min_profit=MIN_PROFIT):
    """개당 순이익이 min_profit 이상 되는 가장 싼 판매가 (10원 단위). 우리 프로그램에 원가가 있는 상품만."""
    from . import core
    lo, hi = 100, 3_000_000
    if core.margin(p, s, hi)['순이익'] < min_profit:
        return None
    while hi - lo > 10:
        mid = (lo + hi) // 2
        if core.margin(p, s, mid)['순이익'] >= min_profit:
            hi = mid
        else:
            lo = mid
    return int((hi + 9) // 10 * 10)


def judge(item, cap, vendor=''):
    """item = {'price': 내 가격}, cap = {'price': 화면 가격, 'seller': 화면 판매자, 'others': 다른 판매자 수}."""
    if not cap or not cap.get('price'):
        return '확인 전'
    seller = str(cap.get('seller') or '')
    if vendor and seller:
        return '🏆 위너' if vendor.replace(' ', '') in seller.replace(' ', '') else '❌ 위너 아님'
    mine = int(item.get('price') or 0)
    if not mine:
        return '확인 전'
    if int(cap['price']) < mine:
        return '❌ 위너 아님'
    return '🏆 위너 (가격 기준)' if int(cap['price']) == mine else '확인 필요'


def propose(item, cap, floor, step=STEP, vendor=''):
    """반환 {'새 가격', '이유', 'ok'}. ok=True일 때만 적용할 수 있음."""
    st = judge(item, cap, vendor)
    mine = int(item.get('price') or 0)
    if st.startswith('🏆'):
        return {'새 가격': mine, '이유': '이미 위너예요', 'ok': False}
    if st != '❌ 위너 아님':
        return {'새 가격': mine, '이유': '먼저 [위너 확인]을 눌러 주세요' if st == '확인 전' else '판매자 이름을 설정에 넣으면 정확해져요', 'ok': False}
    target = int(cap['price']) - int(step or STEP)
    target = int(target // 10 * 10)
    if not floor:
        return {'새 가격': target, '이유': '바닥가가 없어요 → 바닥가를 넣어야 적용돼요', 'ok': False}
    if target < floor:
        return {'새 가격': floor, '이유': f'위너 {int(cap["price"]):,}원 − {step}원은 바닥가 {floor:,}원보다 낮아서 안 내려요', 'ok': False}
    if target >= mine:
        return {'새 가격': mine, '이유': '내 가격이 이미 더 싸요 (배송일·품절·평점 때문일 수 있어요)', 'ok': False}
    return {'새 가격': target, '이유': f'위너 {int(cap["price"]):,}원보다 {step}원 싸게', 'ok': True}


def auto_allowed(history, now=None):
    """자동 맞추기 한도: 3시간에 1번 · 하루(24시간) 5번."""
    now = now or time.time()
    h = [t for t in (history or []) if now - t < 86400]
    if h and now - max(h) < AUTO_GAP:
        return False, '3시간 안에 이미 바꿨어요'
    if len(h) >= AUTO_DAY_MAX:
        return False, '오늘 5번 바꿨어요'
    return True, ''
