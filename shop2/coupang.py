"""쿠팡 WING 공식 Open API (무료 · 구독료 없음) — 연결 테스트 · 상품 등록 · 가격 수정 · 재고 조회 · 주문 조회.
안전장치
  - 키(Access/Secret/업체코드)는 맥 키체인에만 저장 (기존 coupang_api 재사용). 로그에는 키를 가림.
  - 테스트 모드(기본): 쿠팡에 아무것도 보내지 않고, 등록 데이터를 만들어 검사만 한다. 키가 없으면 항상 테스트 모드.
  - 실제 모드: 등록은 임시저장(requested=false). 첫 등록 1개 성공 전에는 여러 개를 못 보냄 (기존 upload 규칙).
  - '판매중지' 스위치가 켜져 있거나, 쿠팡이 판매중지/정지 응답을 주면 일괄 등록을 즉시 멈춤. 연속 3번 실패해도 멈춤."""
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import coupang_api as cp  # noqa: E402
import coupang_upload as cu  # noqa: E402

from . import core  # noqa: E402

PRICE_PATH = '/v2/providers/seller_api/apis/api/v1/marketplace/vendor-items/{vid}/prices/{price}'
INVENTORY_PATH = '/v2/providers/seller_api/apis/api/v1/marketplace/vendor-items/{vid}/inventories'
PRODUCT_PATH = cp.SELLER_PRODUCTS_PATH + '/{spid}'
ORDERS_PATH = '/v2/providers/openapi/apis/api/v4/vendors/{vendor}/ordersheets'
STOP_WORDS = re.compile(r'판매\s*중지|판매정지|판매 정지|계정\s*정지|이용\s*정지|suspend|blocked', re.I)
CONSECUTIVE_FAIL_LIMIT = 3
ACCOUNT_FIELDS = ('brand', 'displayCategoryCode', 'vendorId', 'returnCenterCode', 'outboundShippingPlaceCode', 'vendorUserId')   # 키 연결 후 자동으로 채워지는 칸


def check(body, mode):
    """등록 데이터 검사. 테스트 모드에선 계정 정보 칸(카테고리·출고지 등)은 '연결 후 자동'으로 따로 알려 줌."""
    probs = cu.validate(body)
    if not str(body.get('brand') or '').strip():
        probs.append('brand (브랜드 — 쿠팡 연결 화면에 적기 · 2026-08-01부터 필수)')
    acct = [x for x in probs if x.split(' ')[0] in ACCOUNT_FIELDS]
    prod = [x for x in probs if x not in acct]
    return (prod, acct) if mode == 'test' else (probs, [])


def call(method, path, params, body, creds, session=None):
    """서명 붙여 호출 (GET/POST/PUT). 오류는 CoupangAPIError (키 가림)."""
    session = session or requests
    access, secret, _ = creds
    query = urlencode(params or {})
    headers = {'Authorization': cp.authorization(method, path, query, access, secret), 'Content-Type': 'application/json;charset=UTF-8'}
    url = cp.BASE + path + ('?' + query if query else '')
    data_b = json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
    try:
        r = session.request(method, url, headers=headers, data=data_b, timeout=30)
    except requests.RequestException as e:
        raise cp.CoupangAPIError(f'네트워크 오류 ({type(e).__name__})') from None
    try:
        d = r.json()
    except ValueError:
        d = {}
    if r.status_code != 200 or str(d.get('code', 'SUCCESS')).upper() not in ('SUCCESS', '200'):
        detail = json.dumps(d, ensure_ascii=False)[:600]
        for s in creds[:2]:
            detail = detail.replace(s, '***')
        hint = {401: '키가 틀렸거나 맥 시계가 맞지 않음', 403: 'API 권한 없음 또는 허용되지 않은 IP', 429: '호출이 너무 잦음'}.get(r.status_code, '')
        raise cp.CoupangAPIError(f'HTTP {r.status_code} {hint} {detail}'.strip())
    return d


def mode_of(settings, creds):
    if not creds:
        return 'test'
    return 'live' if (settings or {}).get('mode') == 'live' else 'test'


def test_connection(creds, session=None):
    """실제 응답 확인: 내 상품 목록 조회 (읽기 전용)."""
    if not creds:
        return {'ok': False, 'mode': 'test', 'message': '쿠팡 키가 없어요 → 테스트 모드로 동작 (쿠팡에 보내지 않음). [쿠팡 연결 설정]에서 키를 넣어 주세요.'}
    try:
        rows = cp.list_my_products(creds, 5, session)
        return {'ok': True, 'mode': 'live-ready', 'message': f'쿠팡 응답 받음 · 내 상품 {len(rows)}개 (최대 5개 조회)', 'rows': rows}
    except cp.CoupangAPIError as e:
        return {'ok': False, 'mode': 'error', 'message': str(e)}


def build(p, settings, creds, session=None):
    """등록 데이터(쿠팡 형식) 만들기. 테스트 모드면 카테고리·출고지 등은 설정값 또는 '미확인'으로 두고 검사만."""
    s = dict(settings or {})
    item = core.to_coupang_item(p)
    if mode_of(s, creds) == 'test':
        cat = s.get('category_code') or 0
        out = s.get('outbound') or {'code': 0}
        ret = s.get('return') or {'code': '', 'name': '', 'phone': '', 'zip': '', 'addr': '', 'addr2': ''}
        notices = [{'noticeCategoryName': '의류' if p.get('category') not in core.DOMESTIC_CATS else p.get('category'),
                    'noticeCategoryDetailName': '제조국(원산지)', 'content': p.get('origin') or '중국'}]
        body = cu.build_payload(item, s, (creds or ('', '', 'TEST'))[2] or 'TEST', s.get('wing_id') or 'TEST', out, ret, cat or 0, notices)
        return body, None
    # 의류용 고정 카테고리 코드를 과일·생활용품에 쓰면 안 됨 → 카테고리별 코드(cat_codes) 또는 쿠팡 자동 추천
    cat = (s.get('cat_codes') or {}).get(p.get('category')) or (s.get('category_code') if p.get('category') not in core.DOMESTIC_CATS else None)
    if not cat:
        pr = cu.predict_category(p['coupang_name'], creds, session)
        cat = pr.get('code')
        if not cat:
            raise cp.CoupangAPIError('카테고리를 찾지 못했어요 → [쿠팡 연결 설정]에 카테고리 코드를 적어 주세요.')
    if not s.get('outbound') or not s.get('return'):
        outs, rets = cu.outbound_places(creds, session), cu.return_centers(creds, session)
        if not outs or not rets:
            raise cp.CoupangAPIError('WING에 출고지·반품지가 없어요. WING에서 먼저 등록해 주세요.')
        s['outbound'], s['return'] = outs[0], rets[0]
    meta = cu.category_meta(cat, creds, session)
    body = cu.build_payload(item, s, creds[2], s.get('wing_id') or '', s['outbound'], s['return'], cat, cu.notices_from_meta(meta, s, p.get('origin') or ('국내산' if p.get('category') == '과일' else '중국')))
    for i, u in enumerate(item['추가이미지'][:9]):
        for it in body['items']:
            it['images'].append({'imageOrder': i + 1, 'imageType': 'DETAIL', 'vendorPath': u})
    return body, {'outbound': s['outbound'], 'return': s['return']}


def register_many(products, settings, creds, log, update, upload_log, session=None):
    """일괄 등록. log(level, action, msg, sku), update(pid, dict). 반환 요약.
    멈춤 조건: 판매중지 스위치 · 쿠팡 판매중지/정지 응답 · 연속 3번 실패."""
    s = dict(settings or {})
    mode = mode_of(s, creds)
    summary = {'모드': '테스트 (전송 안 함)' if mode == 'test' else '실제 (임시저장)', '성공': 0, '실패': 0, '건너뜀': 0, '멈춤': ''}
    if s.get('sales_stopped'):
        summary['멈춤'] = '판매중지 상태라 자동 등록을 하지 않아요 (설정에서 판매중지를 끄면 다시 가능).'
        log('WARN', 'register', summary['멈춤'])
        return summary
    fails = 0
    for p in products:
        miss = core.readiness(p)
        if miss:
            summary['건너뜀'] += 1
            update(p['id'], {'last_error': '준비 안 됨: ' + ', '.join(miss)})
            log('WARN', 'register', '준비 안 됨: ' + ', '.join(miss), p['sku'])
            continue
        if p.get('status') == '등록됨':
            summary['건너뜀'] += 1
            log('INFO', 'register', '이미 등록됨 (중복 방지)', p['sku'])
            continue
        try:
            body, learned = build(p, s, creds, session)
            if learned:
                s.update(learned)
            probs, later = check(body, mode)
            if probs:
                raise ValueError('등록 데이터 검사 실패: ' + ', '.join(probs))
            if mode == 'test':
                update(p['id'], {'status': '준비완료', 'last_error': ''})
                log('INFO', 'register', f"테스트 모드 검사 통과 (옵션 {len(body['items'])}개 · 전송 안 함)"
                    + (f" · 키 연결 후 자동으로 채울 칸: {len(later)}개" if later else ''), p['sku'])
                summary['성공'] += 1
            else:
                res = cu.upload([(p['sku'], body)], creds, upload_log, approved=True, session=session)[0]
                if res['결과'] == '성공':
                    update(p['id'], {'status': '등록됨', 'seller_product_id': str(res.get('쿠팡 상품ID') or ''), 'last_error': ''})
                    log('INFO', 'register', f"임시저장 성공 · 상품ID {res.get('쿠팡 상품ID')}", p['sku'])
                    summary['성공'] += 1
                elif res['결과'] == '건너뜀':
                    summary['건너뜀'] += 1
                    log('INFO', 'register', res.get('오류', ''), p['sku'])
                    continue
                else:
                    raise cp.CoupangAPIError(res.get('오류', '실패'))
            fails = 0
        except (cp.CoupangAPIError, ValueError, PermissionError, KeyError) as e:
            fails += 1
            summary['실패'] += 1
            update(p['id'], {'status': '실패', 'last_error': str(e)[:500]})
            log('ERROR', 'register', str(e), p['sku'])
            if STOP_WORDS.search(str(e)):
                summary['멈춤'] = '쿠팡이 판매중지/정지 상태라고 응답해서 자동 등록을 멈췄어요. WING에서 계정 상태를 확인하세요.'
                s['sales_stopped'] = True
                summary['sales_stopped'] = True
                log('ERROR', 'register', summary['멈춤'])
                break
            if isinstance(e, PermissionError):
                summary['멈춤'] = str(e)
                break
            if fails >= CONSECUTIVE_FAIL_LIMIT:
                summary['멈춤'] = f'연속 {fails}번 실패해서 멈췄어요 → 오류 원인을 먼저 고치세요.'
                log('ERROR', 'register', summary['멈춤'])
                break
    return summary


def update_price(vendor_item_id, price, creds, session=None):
    if not creds:
        raise cp.CoupangAPIError('쿠팡 키가 없어요 (테스트 모드에서는 가격을 바꾸지 않아요).')
    price = int(price)
    if price < 100 or price % 10:
        raise ValueError('판매가는 100원 이상, 10원 단위여야 해요.')
    return call('PUT', PRICE_PATH.format(vid=int(vendor_item_id), price=price), None, None, creds, session)


def inventory(vendor_item_id, creds, session=None):
    if not creds:
        raise cp.CoupangAPIError('쿠팡 키가 없어요.')
    d = call('GET', INVENTORY_PATH.format(vid=int(vendor_item_id)), None, None, creds, session).get('data') or {}
    return {'옵션ID': d.get('vendorItemId', vendor_item_id), '재고': d.get('amountInStock'), '판매가': d.get('salePrice'),
            '판매 상태': '판매중' if d.get('onSale') else ('판매중지' if d.get('onSale') is False else '확인 불가')}


def product_items(seller_product_id, creds, session=None):
    """등록 상품의 옵션ID(vendorItemId) — 쿠팡 승인 후에 생김."""
    d = call('GET', PRODUCT_PATH.format(spid=int(seller_product_id)), None, None, creds, session).get('data') or {}
    return {'상태': d.get('statusName', ''), '옵션': [{'옵션ID': it.get('vendorItemId'), '이름': it.get('itemName', '')} for it in d.get('items') or []]}


def orders(creds, days=7, status='ACCEPT', session=None, today=None):
    if not creds:
        raise cp.CoupangAPIError('쿠팡 키가 없어요.')
    today = today or date.today()
    params = {'createdAtFrom': (today - timedelta(days=int(days))).isoformat(), 'createdAtTo': today.isoformat(), 'status': status, 'maxPerPage': 50}
    d = call('GET', ORDERS_PATH.format(vendor=creds[2]), params, None, creds, session)
    out = []
    for o in d.get('data') or []:
        for it in o.get('orderItems') or [{}]:
            out.append({'주문번호': o.get('orderId'), '주문일': str(o.get('orderedAt', ''))[:16], '상품': it.get('vendorItemName', ''),
                        '수량': it.get('shippingCount'), '결제금액': it.get('orderPrice'), '상태': o.get('status', status)})
    return out


SELLER_PRODUCTS_PUT = cp.SELLER_PRODUCTS_PATH


def update_ship_days(seller_product_id, days, creds, session=None):
    """출고 소요일 바꾸기: 등록 상품 전체를 읽고(GET) 옵션마다 outboundShippingTimeDay만 바꿔 다시 보냄(PUT).
    ⚠️ 실키로 아직 검증 전 · 쿠팡이 다시 승인 심사를 할 수 있음."""
    if not creds:
        raise cp.CoupangAPIError('쿠팡 키가 없어요 (테스트 모드에서는 바꾸지 않아요).')
    days = int(days)
    if not 1 <= days <= 20:
        raise ValueError('출고 소요일은 1~20일 사이로 적어 주세요.')
    d = call('GET', PRODUCT_PATH.format(spid=int(seller_product_id)), None, None, creds, session).get('data') or {}
    if not d.get('items'):
        raise cp.CoupangAPIError('쿠팡에서 상품 정보를 받지 못했어요 (상품ID 확인).')
    for it in d['items']:
        it['outboundShippingTimeDay'] = days
    d['requested'] = False
    return call('PUT', SELLER_PRODUCTS_PUT, None, d, creds, session)


def rg_status(creds, session=None):
    """로켓그로스 현황 (공식 API 읽기 전용): 로켓창고 재고. 키 없으면 오류."""
    if not creds:
        raise cp.CoupangAPIError('쿠팡 키가 없어요.')
    import conn
    rows, res = conn.rg_inventory(creds, session)
    if '성공' not in str(res.get('결과')):
        raise cp.CoupangAPIError(f"HTTP {res.get('HTTP')} · {res.get('해결 방법') or res.get('응답(일부)') or '로켓그로스 조회 실패'}")
    return rows


# ───────────────────────── 🛒 쿠팡 운영실 (v50) — 내 쿠팡 상품 전체를 이 홈페이지에서 관리
# 목록 조회는 사장님 키로 실제 응답 확인됨 (2026-11-14 '내 상품 5개'). 나머지 수정 기능은 공식 Open API 형식대로 만들었고 실키 첫 사용 전.
VI_PATH = '/v2/providers/seller_api/apis/api/v1/marketplace/vendor-items/{vid}'
APPROVE_PATH = cp.SELLER_PRODUCTS_PATH + '/{spid}/approvals'


def _need(creds):
    if not creds:
        raise cp.CoupangAPIError('쿠팡 키가 없어요 → [쿠팡 연결]에서 키를 넣어 주세요.')


def my_products(creds, token='', per_page=50, name='', session=None):
    """내 쿠팡 상품 목록 (WING에 있는 것 전부 · 이 프로그램 밖에서 올린 것 포함). 반환 (행 목록, 다음 페이지 토큰)."""
    _need(creds)
    params = {'vendorId': creds[2], 'nextToken': token or 1, 'maxPerPage': int(per_page)}
    if name:
        params['sellerProductName'] = name
    d = call('GET', cp.SELLER_PRODUCTS_PATH, params, None, creds, session)
    rows = [{'상품ID': str(p.get('sellerProductId', '')), '상품명': p.get('sellerProductName', ''), '상태': p.get('statusName', ''),
             '등록일': str(p.get('createdAt', ''))[:10], '카테고리': p.get('displayCategoryCode', '')} for p in d.get('data') or []]
    return rows, str(d.get('nextToken') or '')


def product_detail(seller_product_id, creds, session=None, with_stock=True):
    """상품 한 개: 상태 · 출고 소요일 · 옵션별 옵션ID·가격·재고·판매 상태."""
    _need(creds)
    d = call('GET', PRODUCT_PATH.format(spid=int(seller_product_id)), None, None, creds, session).get('data') or {}
    items = []
    for it in d.get('items') or []:
        row = {'옵션ID': it.get('vendorItemId'), '옵션': it.get('itemName', ''), '판매가': it.get('salePrice'),
               '출고 소요일': it.get('outboundShippingTimeDay'), '재고': None, '판매 상태': '승인 전' if not it.get('vendorItemId') else '확인 불가'}
        if with_stock and it.get('vendorItemId'):
            try:
                inv = inventory(it['vendorItemId'], creds, session)
                row['재고'], row['판매 상태'] = inv['재고'], inv['판매 상태']
                row['판매가'] = inv['판매가'] or row['판매가']
            except cp.CoupangAPIError:
                pass
        items.append(row)
    days = sorted({i['출고 소요일'] for i in items if i['출고 소요일'] is not None})
    return {'상품ID': str(seller_product_id), '상품명': d.get('sellerProductName', ''), '상태': d.get('statusName', ''),
            '노출상품ID': str(d.get('productId') or ''),
            '브랜드': d.get('brand', ''), '출고 소요일': days[0] if len(days) == 1 else (', '.join(map(str, days)) or '-'), '옵션': items}


def update_stock(vendor_item_id, qty, creds, session=None):
    _need(creds)
    qty = int(qty)
    if not 0 <= qty <= 99999:
        raise ValueError('재고는 0~99,999 사이로 적어 주세요.')
    return call('PUT', VI_PATH.format(vid=int(vendor_item_id)) + f'/quantities/{qty}', None, None, creds, session)


def set_sale(vendor_item_id, on, creds, session=None):
    """옵션 판매 재개(on=True) / 판매 중지(on=False)."""
    _need(creds)
    return call('PUT', VI_PATH.format(vid=int(vendor_item_id)) + ('/sales/resume' if on else '/sales/stop'), None, None, creds, session)


def request_approval(seller_product_id, creds, session=None):
    """임시저장 상품 → 쿠팡에 판매 승인 요청 (사장님이 버튼을 눌렀을 때만)."""
    _need(creds)
    return call('PUT', APPROVE_PATH.format(spid=int(seller_product_id)), None, None, creds, session)


# ───────────────────────── 📦 주문 처리 (v55): 새 주문 → 발주확인 → 송장 입력(배송 시작) · 도매처 발주서
# 쿠팡 공식 Open API 형식. 사장님 키로는 아직 첫 사용 전 → 결과는 쿠팡 응답 그대로 보여 줌.
ACK_PATH = '/v2/providers/openapi/apis/api/v4/vendors/{vendor}/ordersheets/acknowledgement'
INVOICE_PATH = '/v2/providers/openapi/apis/api/v4/vendors/{vendor}/orders/invoices'
STATUS_NAMES = {'ACCEPT': '결제완료 (새 주문)', 'INSTRUCT': '상품준비중 (발주확인 함)', 'DEPARTURE': '배송지시', 'DELIVERING': '배송중',
                'FINAL_DELIVERY': '배송완료', 'NONE_TRACKING': '업체 직접 배송'}
# 쿠팡 택배사 코드 (틀리면 쿠팡이 오류로 알려 줌 → 화면에 그대로 표시)
COURIERS = [('CJGLS', 'CJ대한통운'), ('HANJIN', '한진택배'), ('HYUNDAI', '롯데택배'), ('EPOST', '우체국택배'), ('LOGEN', '로젠택배'),
            ('KDEXP', '경동택배'), ('CVSNET', 'GS편의점택배'), ('DIRECT', '업체직송')]


def order_sheets(creds, days=7, status='ACCEPT', session=None, today=None):
    """발주서 목록 (묶음배송번호 단위 · 받는 분 정보 포함 — 화면에만 보여 주고 저장하지 않음)."""
    if not creds:
        raise cp.CoupangAPIError('쿠팡 키가 없어요.')
    today = today or date.today()
    params = {'createdAtFrom': (today - timedelta(days=int(days))).isoformat(), 'createdAtTo': today.isoformat(), 'status': status, 'maxPerPage': 50}
    rows, token = [], ''
    for _ in range(10):   # 최대 500건
        if token:
            params['nextToken'] = token
        d = call('GET', ORDERS_PATH.format(vendor=creds[2]), params, None, creds, session)
        for o in d.get('data') or []:
            rc = o.get('receiver') or {}
            for it in o.get('orderItems') or [{}]:
                rows.append({'묶음배송번호': o.get('shipmentBoxId'), '주문번호': o.get('orderId'), '주문일': str(o.get('orderedAt', ''))[:16],
                             '상태': o.get('status', status), '옵션ID': it.get('vendorItemId'), '상품': it.get('vendorItemName') or it.get('sellerProductName', ''),
                             '수량': it.get('shippingCount'), '결제금액': it.get('orderPrice'), '쿠팡상품ID': it.get('sellerProductId'),
                             '판매자SKU': it.get('externalVendorSkuCode') or '',
                             '받는분': rc.get('name', ''), '연락처': rc.get('safeNumber') or rc.get('receiverNumber') or '',
                             '우편번호': rc.get('postCode', ''), '주소': ' '.join(x for x in (rc.get('addr1'), rc.get('addr2')) if x),
                             '배송메모': o.get('parcelPrintMessage') or ''})
        token = str(d.get('nextToken') or '')
        if not token:
            break
    return rows


def acknowledge(shipment_box_ids, creds, session=None):
    """발주확인 (여러 개 한 번에, 50개씩). 반환 [(묶음배송번호, 성공?, 메시지)]."""
    if not creds:
        raise cp.CoupangAPIError('쿠팡 키가 없어요.')
    ids = [int(x) for x in shipment_box_ids if str(x).strip().isdigit()]
    if not ids:
        raise ValueError('발주확인할 주문을 골라 주세요.')
    out = []
    for i in range(0, len(ids), 50):
        part = ids[i:i + 50]
        d = call('PUT', ACK_PATH.format(vendor=creds[2]), None, {'vendorId': creds[2], 'shipmentBoxIds': part}, creds, session)
        resp = ((d.get('data') or {}).get('responseList')) or []
        got = {int(r.get('shipmentBoxId', 0)): r for r in resp if str(r.get('shipmentBoxId', '')).isdigit()}
        for sid in part:
            r = got.get(sid)
            out.append((sid, bool(r.get('succeed', True)) if r else True, (r or {}).get('resultMessage') or ('성공' if not r or r.get('succeed', True) else '실패')))
    return out


def parse_invoices(text, default_courier='CJGLS'):
    """엑셀에서 복사한 줄 → [(묶음배송번호, 송장번호, 택배사코드)]. 칸: 묶음배송번호(또는 주문번호) · 송장번호 · (택배사)."""
    names = {n: c for c, n in COURIERS}
    names.update({c: c for c, _ in COURIERS})
    names.update({'CJ': 'CJGLS', '대한통운': 'CJGLS', '한진': 'HANJIN', '롯데': 'HYUNDAI', '우체국': 'EPOST', '로젠': 'LOGEN', '경동': 'KDEXP'})
    out = []
    for line in (text or '').replace('\r', '').split('\n'):
        cells = [c.strip() for c in re.split(r'\t|,|\s{2,}', line.strip()) if c.strip()]
        if len(cells) < 2 or not re.fullmatch(r'\d{4,}', cells[0]):
            continue
        inv = re.sub(r'[^0-9A-Za-z]', '', cells[1])
        if not inv:
            continue
        cc = default_courier
        if len(cells) >= 3:
            cc = names.get(cells[2]) or next((v for k, v in names.items() if k and k in cells[2]), default_courier)
        out.append((cells[0], inv, cc))
    return out


def upload_invoices(items, rows_by_box, creds, session=None):
    """송장 입력 → 배송 시작. items=[(묶음배송번호|주문번호, 송장번호, 택배사)], rows_by_box = 상품준비중 발주서 (묶음배송번호→[행]).
    반환 [(묶음배송번호, 성공?, 메시지)]."""
    if not creds:
        raise cp.CoupangAPIError('쿠팡 키가 없어요.')
    boxes = {str(b): rs for b, rs in rows_by_box.items()}
    by_order = {}
    for box, rs in boxes.items():
        for r in rs:
            by_order.setdefault(str(r['주문번호']), box)
    dtos, res = [], []
    for key, inv, cc in items:
        box = str(key) if str(key) in boxes else by_order.get(str(key))
        if not box:
            res.append((key, False, '상품준비중 주문에서 못 찾음 (먼저 발주확인)'))
            continue
        for r in boxes[box]:
            dtos.append({'shipmentBoxId': int(r['묶음배송번호']), 'orderId': int(r['주문번호']), 'vendorItemId': int(r['옵션ID']),
                         'deliveryCompanyCode': cc, 'invoiceNumber': inv, 'splitShipping': False, 'preSplitShipped': False, 'estimatedShippingDate': ''})
    sent = {}
    for i in range(0, len(dtos), 50):
        part = dtos[i:i + 50]
        d = call('POST', INVOICE_PATH.format(vendor=creds[2]), None, {'vendorId': creds[2], 'orderSheetInvoiceApplyDtos': part}, creds, session)
        resp = ((d.get('data') or {}).get('responseList')) or []
        got = {int(r.get('shipmentBoxId', 0)): r for r in resp if str(r.get('shipmentBoxId', '')).isdigit()}
        for dto in part:
            r = got.get(dto['shipmentBoxId'])
            sent[dto['shipmentBoxId']] = (bool(r.get('succeed', True)) if r else True, (r or {}).get('resultMessage') or '배송 시작')
    res += [(b, ok, m) for b, (ok, m) in sent.items()]
    return res


def supplier_po(rows, products):
    """도매처 발주서: 주문 행 + 내 상품(판매자SKU 'SKU-옵션번호' 또는 쿠팡상품ID로 찾음) → 도매처·도매 상품 링크·도매가."""
    by_sku = {p['sku']: p for p in products}
    by_spid = {str(p.get('seller_product_id')): p for p in products if p.get('seller_product_id')}
    out = []
    for r in rows:
        sku = str(r.get('판매자SKU') or '').rsplit('-', 1)[0]
        p = by_sku.get(sku) or by_spid.get(str(r.get('쿠팡상품ID'))) or {}
        cg = p.get('cg_info') or {}
        sup = p.get('supplier') or ('차이나꾹' if p.get('cg_code') else ('1688' if '1688' in str(p.get('source_url')) else ''))
        link = cg.get('url') or p.get('source_url') or ''
        cost = f"{int(p['cost_krw']):,}원" if p.get('cost_krw') else (f"{p.get('cost_cny')}위안" if p.get('cost_cny') else '')
        out.append(dict(r, 도매처=sup or '(내 상품에서 못 찾음)', 도매상품=link, 도매가=cost, 내SKU=p.get('sku', '')))
    return out
