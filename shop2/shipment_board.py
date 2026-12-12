"""Optional bulk-purchase shipment tracking, isolated from existing product database."""
import sqlite3
from datetime import datetime

STAGES = ['발주 준비', '발주 완료', '판매자 출고', '중국 내 배송', '물류센터 입고', '국제배송', '통관 중', '국내배송', '배송 완료', '취소 완료']
CANCEL_STATES = ['미확인', '업체 확인 필요', '취소 문의 중', '일부 취소 승인', '취소 승인', '취소 불가', '취소 완료']
SUPPLIERS = ['차이나꾹', '아이엠스피드', '국내 도매', '알리', '기타']


def init(c):
    c.execute('''CREATE TABLE IF NOT EXISTS bulk_shipments (
      id INTEGER PRIMARY KEY AUTOINCREMENT, supplier TEXT NOT NULL, order_no TEXT NOT NULL,
      product_name TEXT NOT NULL, product_code TEXT NOT NULL DEFAULT '',
      ordered_qty INTEGER NOT NULL DEFAULT 1, shipped_qty INTEGER NOT NULL DEFAULT 0,
      received_qty INTEGER NOT NULL DEFAULT 0, boxes INTEGER NOT NULL DEFAULT 0,
      total_weight_kg REAL NOT NULL DEFAULT 0,
      stage TEXT NOT NULL DEFAULT '발주 준비', cancel_status TEXT NOT NULL DEFAULT '미확인',
      tracking_no TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
      checked_at TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL, UNIQUE(supplier, order_no, product_code))''')
    c.commit()


def now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def nonneg(raw, name, integer=True):
    try:
        val = int(raw) if integer else float(raw)
    except (ValueError, TypeError):
        raise ValueError(f'{name}에는 숫자를 입력해 주세요.')
    if val < 0 or val > 100000000:
        raise ValueError(f'{name}은 0 이상이어야 합니다.')
    return val


def clean(data):
    supplier = str(data.get('supplier') or '').strip()
    order_no = str(data.get('order_no') or '').strip()[:100]
    product_name = str(data.get('product_name') or '').strip()[:160]
    if supplier not in SUPPLIERS or not order_no or not product_name:
        raise ValueError('공급처·주문번호·상품명은 필수입니다.')
    qty = nonneg(data.get('ordered_qty'), '주문 수량')
    shipped = nonneg(data.get('shipped_qty') or 0, '발송 수량')
    received = nonneg(data.get('received_qty') or 0, '입고 수량')
    if qty == 0 or shipped > qty or received > shipped:
        raise ValueError('주문 수량은 1개 이상이고, 입고 수량 ≤ 발송 수량 ≤ 주문 수량이어야 합니다.')
    stage = str(data.get('stage') or '발주 준비')
    cancel = str(data.get('cancel_status') or '미확인')
    if stage not in STAGES or cancel not in CANCEL_STATES:
        raise ValueError('선택한 배송 또는 취소 상태가 올바르지 않습니다.')
    return {'supplier': supplier, 'order_no':order_no, 'product_name':product_name,
            'product_code':str(data.get('product_code') or '').strip()[:100],
            'ordered_qty': qty, 'shipped_qty':shipped, 'received_qty':received,
            'boxes':nonneg(data.get('boxes') or 0,'박스 수량'),
            'total_weight_kg':nonneg(data.get('total_weight_kg') or 0, '중량', False),
            'stage':stage, 'cancel_status':cancel,
            'tracking_no':str(data.get('tracking_no') or '').strip()[:180],
            'note':str(data.get('note') or '').strip()[:1000],
            'checked_at':str(data.get('checked_at') or '').strip()[:19]}


def upsert(c, data, row_id=None):
    item = clean(data)
    timestamp = now()
    if row_id is not None:
        cur = c.execute('SELECT id FROM bulk_shipments WHERE id=?', (row_id,)).fetchone()
        if not cur:
            raise ValueError('해당 주문을 찾을 수 없습니다.')
        c.execute('UPDATE bulk_shipments SET ' + ','.join(k+'=?' for k in item) + ',updated_at=? WHERE id=?', (*item.values(),timestamp,row_id))
    else:
        c.execute('INSERT INTO bulk_shipments (' + ','.join(item) + ',created_at,updated_at) VALUES (' + ','.join('?' for _ in item) + ',?,?)', (*item.values(),timestamp,timestamp))
    c.commit()


def all_rows(c):
    return [dict(r) for r in c.execute('SELECT * FROM bulk_shipments ORDER BY updated_at DESC, id DESC')]


def stats(rows):
    return {'orders':len(rows), 'ordered':sum(r['ordered_qty'] for r in rows),
            'shipped':sum(r['shipped_qty'] for r in rows), 'received':sum(r['received_qty'] for r in rows),
            'not_shipped':sum(r['ordered_qty']-r['shipped_qty'] for r in rows),
            'in_transit':sum(r['shipped_qty']-r['received_qty'] for r in rows),
            'boxes':sum(r['boxes'] for r in rows),
            'cancel_check':sum(r['cancel_status'] in ('미확인','업체 확인 필요','취소 문의 중') and r['stage'] != '배송 완료' for r in rows)}
