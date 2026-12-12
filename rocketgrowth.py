"""로켓그로스 입고·재고 관리. 공개 문서로 확인된 로켓그로스 전용 API가 없어서(확인되면 연결):
입고 신청 번호·발송·입고 수량·판매 가능 재고는 WING에서 본 값을 적고 '마지막 확인 시각'을 남긴다. 숫자를 지어내지 않는다.
알림: 재고 부족 · 예정≠실제 입고 수량 · 진행 중인데 3일 넘게 확인 안 함 · 발송했는데 입고 번호 없음 · 입고 준비 체크리스트 미완."""
import json
from datetime import datetime
from pathlib import Path

STAGES = ['입고 준비', '입고 신청', '발송', '입고 처리 중', '판매 가능']
CHECKLIST = ['쿠팡 상품 승인 완료(판매 상품 ID 있음)', '로켓그로스 상품(SKU) 등록 완료', '상품 바코드 라벨 부착',
             '박스 라벨·입고 신청서 출력', '포장 기준 확인 (비닐·완충·박스 규격)', '수량 검수 (중국 출고 수량 = 신청 수량)',
             '물류센터 입고 예약일 확인']


def now():
    return datetime.now().strftime('%Y-%m-%d %H:%M')


def load(path):
    p = Path(path)
    try:
        d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else []
        return d if isinstance(d, list) else []
    except (ValueError, OSError):
        return []


def save(path, rows):
    Path(path).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')


def from_order(path, order, product_id=''):
    rows = load(path)
    if any(r['발주ID'] == order['발주ID'] for r in rows):
        return None
    r = {'발주ID': order['발주ID'], '상품명': order['상품명'], '쿠팡 상품 ID': product_id, 'SKU/옵션 ID': '', '입고 신청 번호': '',
         '물류센터': '', '예정 수량': order['수량'], '실제 입고 수량': None, '판매 가능 재고': None, '단계': '입고 준비',
         '체크': {c: False for c in CHECKLIST}, '마지막 확인': now(), '확인 방법': '차이나꾹 발주에서 생성', '메모': ''}
    rows.append(r)
    save(path, rows)
    return r


def update(path, order_id, **ch):
    rows = load(path)
    for r in rows:
        if r['발주ID'] == order_id:
            for k in ('쿠팡 상품 ID', 'SKU/옵션 ID', '입고 신청 번호', '물류센터', '실제 입고 수량', '판매 가능 재고', '메모', '예정 수량'):
                if k in ch:
                    r[k] = ch[k]
            if ch.get('단계') in STAGES:
                r['단계'] = ch['단계']
            if isinstance(ch.get('체크'), dict):
                r['체크'].update({k: bool(v) for k, v in ch['체크'].items() if k in CHECKLIST})
            r['마지막 확인'] = now()
            r['확인 방법'] = 'WING 확인 (사장님 입력)'
    save(path, rows)


def alerts(rows, low_stock=5, stale_days=3, now_dt=None):
    now_dt = now_dt or datetime.now()
    out = []
    for r in rows:
        n = r['상품명'][:30]
        if r['단계'] == '판매 가능' and r.get('판매 가능 재고') is not None and r['판매 가능 재고'] <= low_stock:
            out.append(('재고 부족', n, f"판매 가능 {r['판매 가능 재고']}개 (기준 {low_stock}개 이하) → 재발주 검토"))
        if r.get('실제 입고 수량') is not None and r['실제 입고 수량'] != r['예정 수량']:
            out.append(('입고 수량 불일치', n, f"예정 {r['예정 수량']} vs 실제 {r['실제 입고 수량']} → WING 입고 내역·차이나꾹 출고 확인"))
        if r['단계'] in ('발송', '입고 처리 중') and not r.get('입고 신청 번호'):
            out.append(('입고 번호 누락', n, '발송했는데 입고 신청 번호가 없어요'))
        if r['단계'] not in ('판매 가능',):
            try:
                age = (now_dt - datetime.strptime(r['마지막 확인'], '%Y-%m-%d %H:%M')).days
            except ValueError:
                age = 0
            if age >= stale_days:
                out.append(('확인 필요', n, f"{age}일째 상태 확인 안 함 ({r['단계']}) → WING에서 확인"))
        if r['단계'] in ('입고 신청', '발송') and not all(r['체크'].values()):
            miss = [c for c, v in r['체크'].items() if not v]
            out.append(('입고 준비 미완', n, '체크 안 됨: ' + ', '.join(miss[:3]) + ('…' if len(miss) > 3 else '')))
    return out


def summary(rows):
    return {s: sum(1 for r in rows if r['단계'] == s) for s in STAGES}
