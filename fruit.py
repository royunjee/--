"""과일 마진 계산 + 공영도매시장 정산가격 API(aT, 공공데이터포털) 연결 확인.
API 응답 필드 이름이 공개 페이지에 없어서, 실제 응답 구조를 먼저 확인한 뒤 자동 채우기를 붙인다."""
import math

import requests

import keystore

SERVICE, KEY_NAME = 'shop-datagokr', 'DATA_GO_KR_KEY'
KAT_URL = 'https://apis.data.go.kr/B552845/katSale'
FRUITS = ['샤인머스캣', '감(단감)', '홍시', '사과', '배', '귤', '한라봉', '딸기', '복숭아', '포도', '자두', '체리', '블루베리', '키위']


class FruitAPIError(RuntimeError):
    pass


def data_key(env=None, getter=None):
    getter = getter or (lambda: keystore.get(SERVICE, KEY_NAME, env))
    return getter()


def fruit_cost(box_price, box_kg, sell_kg, loss_pct, pack_krw, ship_krw, extra_krw=0):
    """판매 1건(sell_kg) 원가. 선별·상처로 버리는 비율(loss_pct)만큼 원물이 더 필요하다고 보고 나눈다."""
    if box_kg <= 0 or sell_kg <= 0 or loss_pct >= 100:
        raise ValueError('박스 중량·판매 중량은 0보다 커야 하고, 손실률은 100% 미만이어야 해요.')
    fruit = box_price / box_kg * sell_kg / (1 - loss_pct / 100)
    total = fruit + pack_krw + ship_krw + extra_krw
    return {'과일 원가': round(fruit), '포장재': round(pack_krw), '택배비': round(ship_krw), '기타': round(extra_krw),
            '총원가': round(total)}


def fruit_price_plan(total_cost, fee_pct, target_pct, sell_price=0):
    denom = 1 - fee_pct / 100 - target_pct / 100
    rec = int(math.ceil(total_cost / denom / 100) * 100) if denom > 0 else None
    price = sell_price or rec or 0
    profit = price - total_cost - price * fee_pct / 100
    margin = round(profit / price * 100, 1) if price else None
    return {'추천 판매가': rec, '판매가': price, '1건당 순이익': round(profit), '마진율(%)': margin}


def probe_kat(key, date_str, market_code='110001', session=None):
    """연결 확인: 첫 몇 건의 '필드 이름과 값'만 돌려준다 (키는 포함하지 않음)."""
    session = session or requests
    params = {'serviceKey': key, 'pageNo': 1, 'numOfRows': 5, 'returnType': 'json',
              'cond[trd_clcln_ymd::EQ]': date_str, 'cond[whsl_mrkt_cd::EQ]': market_code}
    try:
        r = session.get(KAT_URL, params=params, timeout=20)
    except requests.RequestException as e:
        raise FruitAPIError(f'네트워크 오류 ({type(e).__name__})') from None
    text = r.text if hasattr(r, 'text') else ''
    if r.status_code != 200:
        raise FruitAPIError(f'HTTP {r.status_code} {text[:200].replace(key, "***")}')
    try:
        data = r.json()
    except ValueError:
        raise FruitAPIError('JSON이 아닌 응답: ' + text[:300].replace(key, '***')) from None
    return _first_records(data)


def _first_records(data, limit=3):
    """응답 어디에 있든 첫 번째 '목록 안의 딕셔너리'들을 찾아서 돌려준다."""
    stack = [data]
    while stack:
        cur = stack.pop(0)
        if isinstance(cur, list) and cur and isinstance(cur[0], dict):
            return cur[:limit]
        if isinstance(cur, dict):
            stack.extend(cur.values())
    return []


# ------------------------------------------------------------- 과일 위탁 공급처 (업체 홈페이지 소개 기준, 2026-11 확인)
SUPPLIERS = [
    {'공급처': '농민연합 산지도매유통', '주소': 'https://www.farmtc365.com/', '특징': '농가 직거래, 1건부터 주문, 카카오톡 승인'},
    {'공급처': '행운프레시', '주소': 'https://luckyfresh.co.kr/', '특징': '가입·자동발주 무료, 1건부터, 쿠팡·스마트스토어 셀러용'},
    {'공급처': '바롬농수산', '주소': 'http://barom.kr/', '특징': '경락가 기반 공급, 가입비·이용료 무료'},
    {'공급처': '캄므커머스', '주소': 'https://cammeinc.com/', '특징': '사과 당도 선별, 샤인머스캣·배·감귤 등'},
    {'공급처': '에코앤팜', '주소': 'https://econfarm.co.kr/', '특징': '상세페이지·CS 지원'},
    {'공급처': '도매로팜', '주소': 'https://sellernow.co.kr/post/501388', '특징': '예치금 10만원부터 (소개글)'},
    {'공급처': '비셀러', '주소': 'https://www.beseller.net/', '특징': '사업자 필요, 상세페이지 무료, 유료회원 할인'},
]

QUOTE_COLUMNS = ['공급처', '품목', '중량(kg)', '공급가(원)', '배송비 포함', '별도 배송비(원)', '판매가(원)']


def rank_quotes(quotes, fee_pct, target_pct, extra_krw=0):
    """공급처별 견적 → 1건 원가·판매가·순이익·판정. 판매가가 비어 있으면 목표 마진으로 추천가 계산.
    위탁(산지 직배송)은 보통 공급가에 포장이 포함되므로 포장비는 따로 더하지 않는다."""
    from sourcing import verdict
    rows = []
    for q in quotes:
        try:
            supply = float(q.get('공급가(원)') or 0)
        except (TypeError, ValueError):
            supply = 0
        if supply <= 0 or not str(q.get('공급처', '')).strip():
            continue
        included = str(q.get('배송비 포함', '')).strip().lower() in ('true', '1', 'o', '예', 'y', 'yes', '포함')
        ship = 0 if included else float(q.get('별도 배송비(원)') or 0)
        cost = round(supply + ship + extra_krw)
        try:
            sell = float(q.get('판매가(원)') or 0)
        except (TypeError, ValueError):
            sell = 0
        plan = fruit_price_plan(cost, fee_pct, target_pct, int(sell))
        kg = float(q.get('중량(kg)') or 0)
        label = verdict(plan['마진율(%)'], target_pct)[0] if plan['판매가'] else '계산 불가'
        rows.append({'판정': label, '공급처': q['공급처'], '품목': q.get('품목', ''), '중량(kg)': kg or None,
                     '1건 원가': cost, 'kg당 원가': round(cost / kg) if kg else None,
                     '판매가': plan['판매가'], '판매가 출처': '입력' if sell else '추천(목표 마진)',
                     '1건당 순이익': plan['1건당 순이익'], '마진율(%)': plan['마진율(%)']})
    order = {'✅ 팔 만해요': 0, '⚠️ 마진 낮음': 1, '❌ 손해': 2}
    rows.sort(key=lambda r: (order.get(r['판정'], 3), -(r['1건당 순이익'] or 0)))
    return rows
