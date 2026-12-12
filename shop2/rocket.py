"""🚀 로켓그로스 입고 관리 (v99).

차이나꾹 물건 도착 → 검수 → 바코드 라벨 → 포장 → 입고 신청(쿠팡 WING) → 쿠팡 입고 완료 → 판매 중(재고·재주문).
- 입고 신청 자체는 쿠팡이 API를 열어 주지 않아 WING에서 해요. 여기서는 준비·기록·라벨 인쇄·재고 알림을 해요.
- 바코드 라벨: 쿠팡에서 만든 바코드(또는 제조사 바코드) 숫자를 넣으면 Code128로 그려서 3102 폼(A4 40칸)에 인쇄.
"""
import json
import re

STAGES = ['① 도착 대기', '② 검수', '③ 바코드 라벨', '④ 포장', '⑤ 입고 신청', '⑥ 쿠팡 입고 완료', '⑦ 판매 중']
STAGE_TIPS = {
    '① 도착 대기': '차이나꾹·배대지에서 출고됐는지 확인 (📦 대량발주·배송 화면과 같이 봐요)',
    '② 검수': '수량 세기 · 불량(오염·실밥·사이즈 오표기) 빼기 → 좋은 수량만 입고',
    '③ 바코드 라벨': '쿠팡 바코드(또는 제조사 바코드) 숫자를 넣고 [🏷 라벨 인쇄] · 다른 바코드가 보이면 가리기',
    '④ 포장': 'OPP·택배봉투로 개별 포장 · 지퍼백은 열릴 수 있어 비추천 · 1+1은 한 봉투에 · 완충재',
    '⑤ 입고 신청': 'WING → 로켓그로스 → 입고 생성 → 입고번호를 여기에 적기 · 박스 라벨 인쇄해서 박스에',
    '⑥ 쿠팡 입고 완료': '쿠팡 센터 입고 확정 수량 확인 (회송·불량 수량 기록)',
    '⑦ 판매 중': '로켓창고 재고 · 하루 판매량 → 남은 날이 차이나꾹 배송 기간보다 짧으면 🔔 재주문',
}
CHECKLIST = [
    '상품마다 바코드 1장 · 다른 바코드(중국 원래 바코드 등)는 가리거나 떼기',
    '쿠팡 바코드를 만들었으면 제조사 바코드와 같이 보이면 안 됨 (회송 사유)',
    '개별 포장: 투명 OPP 또는 택배봉투 · 지퍼백은 비추천',
    '묶음(1+1) 상품은 한 봉투에 같이 넣고 그 옵션 바코드 1장',
    '박스 안 빈 곳은 완충재 · 박스 라벨은 박스 옆면',
    '처음엔 소량 테스트 입고 → 잘 팔리면 늘리기',
]

# ───────────────────────── Code128 (B) 바코드
_PAT = [
    '212222', '222122', '222221', '121223', '121322', '131222', '122213', '122312', '132212', '221213', '221312', '231212', '112232', '122132',
    '122231', '113222', '123122', '123221', '223211', '221132', '221231', '213212', '223112', '312131', '311222', '321122', '321221', '312212',
    '322112', '322211', '212123', '212321', '232121', '111323', '131123', '131321', '112313', '132113', '132311', '211313', '231113', '231311',
    '112133', '112331', '132131', '113123', '113321', '133121', '313121', '211331', '231131', '213113', '213311', '213131', '311123', '311321',
    '331121', '312113', '312311', '332111', '314111', '221411', '431111', '111224', '111422', '121124', '121421', '141122', '141221', '112214',
    '112412', '122114', '122411', '142112', '142211', '241211', '221114', '413111', '241112', '134111', '111242', '121142', '121241', '114212',
    '124112', '124211', '411212', '421112', '421211', '212141', '214121', '412121', '111143', '111341', '131141', '114113', '114311', '411113',
    '411311', '113141', '114131', '311141', '411131', '211412', '211214', '211232', '2331112']
START_B, STOP = 104, 106


def code128_modules(text):
    """글자 → 막대 폭 목록 (막대·빈칸 번갈아). 출력 가능한 ASCII만."""
    text = str(text)
    if not text or any(not (32 <= ord(ch) <= 126) for ch in text):
        raise ValueError('바코드는 영어·숫자·기호만 넣을 수 있어요.')
    codes = [START_B] + [ord(ch) - 32 for ch in text]
    check = (START_B + sum((i + 1) * v for i, v in enumerate(codes[1:]))) % 103
    codes += [check, STOP]
    return [int(w) for c in codes for w in _PAT[c]]


def barcode_svg(text, width_mm=46.0, height_mm=12.0):
    mods = code128_modules(text)
    total = sum(mods) + 20                                   # 양쪽 여백(quiet zone) 10모듈씩
    x, bars = 10, []
    for i, w in enumerate(mods):
        if i % 2 == 0:
            bars.append(f'<rect x="{x}" y="0" width="{w}" height="50"/>')
        x += w
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} 50" width="{width_mm}mm" height="{height_mm}mm" '
            f'preserveAspectRatio="none" shape-rendering="crispEdges">{"".join(bars)}</svg>')


# ───────────────────────── 재고 · 재주문
def daily_sales(raw):
    """쿠팡 salesCountMap(문자열 JSON 또는 dict) → 하루 평균 판매량 (모르면 None)."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw) if raw.strip().startswith('{') else {}
        except ValueError:
            raw = {}
    if not isinstance(raw, dict):
        return None
    words = {'SEVEN': 7, 'FOURTEEN': 14, 'THIRTY': 30, 'SIXTY': 60, 'NINETY': 90}
    for k, v in raw.items():
        ku = str(k).upper()
        days = next((d for w, d in words.items() if w in ku), 0)
        if not days:
            m = re.search(r'(\d+)', ku)
            days = int(m.group(1)) if m else 0
        try:
            n = float(v)
        except (TypeError, ValueError):
            continue
        if days:
            return round(n / days, 2)
    return None


def reorder(stock, per_day, lead_days=14, safety_days=7):
    """남은 날 · 재주문 필요 여부 · 추천 주문 수량 (리드타임+안전재고 30일치 기준)."""
    if stock is None or not per_day:
        return {'남은 날': None, '재주문': False, '추천 수량': 0}
    left = int(stock // per_day) if per_day > 0 else None
    need = left is not None and left <= lead_days + safety_days
    rec = max(0, int(round(per_day * (lead_days + 30))) - int(stock)) if need else 0
    return {'남은 날': left, '재주문': need, '추천 수량': rec}


def clean_row(d):
    def num(k):
        try:
            return max(0, min(1_000_000, int(str(d.get(k) or 0).replace(',', ''))))
        except ValueError:
            return 0
    st = d.get('stage') if d.get('stage') in STAGES else STAGES[0]
    bc = re.sub(r'[^\x20-\x7e]', '', str(d.get('barcode') or '')).strip()[:40]
    return {'stage': st, 'barcode': bc, 'ordered': num('ordered'), 'arrived': num('arrived'), 'good': num('good'), 'bad': num('bad'),
            'inbound_no': str(d.get('inbound_no') or '').strip()[:40], 'vid': re.sub(r'\D', '', str(d.get('vid') or ''))[:20],
            'memo': str(d.get('memo') or '').strip()[:200]}
