"""🛍 마켓 상황판 (v101) — 스마트스토어 · 11번가 · G마켓 · 옥션 주문 · 상품을 한 화면에.

- 스마트스토어: 네이버 커머스API (공식·무료). 주문 = 변경된 주문 조회 → 상세 조회. 발주확인 · 발송처리(택배사·송장)는 사장님이 누를 때만.
  상품 = 상품 목록 조회 · 상세 조회.
- 11번가: Open API (API KEY · XML). 결제완료(새 주문) 목록만. 주소는 공개 예제 기준이고 사장님 키로 첫 확인 전 → 설정에서 바꿀 수 있음.
- G마켓·옥션(ESM+): 개인용 API 없음 → ESM+ 주문관리에서 받은 엑셀을 올리면 상황판에 반영.
- 고객 이름·주소·전화번호는 저장하지 않아요 (주문번호·상품·옵션·수량·금액·상태·날짜·송장만).
"""
import base64
import csv
import io
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

import requests

NAVER = 'https://api.commerce.naver.com/external'
ST11_ORDERS = 'https://api.11st.co.kr/rest/ordservices/complete/{start}/{end}'
GROUPS = ['🆕 신규 주문', '📦 발송 대기', '🚚 배송 중', '✅ 배송 완료', '↩ 취소·반품·교환', '기타']
MARKETS = {
    'naver': {'이름': '스마트스토어', '방식': 'API', '센터': 'https://sell.smartstore.naver.com/', 'color': '#03c75a'},
    'st11': {'이름': '11번가', '방식': 'API', '센터': 'https://soffice.11st.co.kr/', 'color': '#ef4444'},
    'gmarket': {'이름': 'G마켓', '방식': '엑셀', '센터': 'https://www.esmplus.com/', 'color': '#16a34a'},
    'auction': {'이름': '옥션', '방식': '엑셀', '센터': 'https://www.esmplus.com/', 'color': '#dc2626'},
}
COURIERS = [('CJGLS', 'CJ대한통운'), ('HANJIN', '한진택배'), ('LOTTE', '롯데택배'), ('EPOST', '우체국택배'), ('LOGEN', '로젠택배'), ('KDEXP', '경동택배')]
PII = re.compile(r'(수령|수취|구매자|주문자|받는|연락처|전화|휴대|핸드폰|주소|우편|이메일|메일|개인통관|통관부호|성명|이름)')


class MarketError(Exception):
    pass


# ───────────────────────── 공통
def group_of(status):
    s = str(status or '').upper()
    k = str(status or '')
    if any(x in s for x in ('CANCEL', 'RETURN', 'EXCHANGE')) or re.search(r'취소|반품|교환|환불', k):
        return GROUPS[4]
    if 'DELIVERED' in s or 'PURCHASE_DECIDED' in s or re.search(r'배송\s*완료|구매\s*확정|거래\s*완료', k):
        return GROUPS[3]
    if 'DELIVERING' in s or re.search(r'배송\s*중|발송\s*완료|배송\s*시작', k):
        return GROUPS[2]
    if 'PLACE_OK' in s or re.search(r'발주\s*확인|배송\s*준비|발송\s*대기|발송\s*예정', k):
        return GROUPS[1]
    if 'PAYED' in s or re.search(r'결제\s*완료|신규|입금\s*확인|주문\s*접수', k):
        return GROUPS[0]
    return GROUPS[5]


def summary(orders):
    cnt = {g: 0 for g in GROUPS}
    amt = 0
    for o in orders:
        cnt[o['group']] = cnt.get(o['group'], 0) + 1
        if o['group'] != GROUPS[4]:
            amt += int(o.get('amount') or 0)
    return {'cnt': cnt, 'n': len(orders), 'amount': amt}


def _int(v):
    try:
        return int(float(str(v).replace(',', '').strip() or 0))
    except (TypeError, ValueError):
        return 0


# ───────────────────────── 스마트스토어 (네이버 커머스API)
def naver_token(cr, session=None, hasher=None, now=None):
    if not cr:
        raise MarketError('스마트스토어 키가 없어요 → ⚙️ 설정')
    cid, sec = cr
    ts = str(int((now or time.time()) * 1000))
    if hasher is None:
        try:
            import bcrypt
        except ImportError:
            raise MarketError('bcrypt가 설치되지 않았어요 → 설치 파일을 다시 실행해 주세요.')
        hasher = lambda pw, salt: bcrypt.hashpw(pw, salt)  # noqa: E731
    sign = base64.b64encode(hasher(f'{cid}_{ts}'.encode(), sec.encode())).decode()
    s = session or requests
    r = s.post(NAVER + '/v1/oauth2/token', data={'client_id': cid, 'timestamp': ts, 'client_secret_sign': sign,
                                                 'grant_type': 'client_credentials', 'type': 'SELF'}, timeout=15)
    try:
        d = r.json()
    except ValueError:
        d = {}
    if r.status_code != 200 or not d.get('access_token'):
        raise MarketError(f"토큰 실패 HTTP {r.status_code} · {str(d.get('message') or d)[:140]} (커머스API센터 → API 호출 IP 확인)")
    return d['access_token']


def naver_call(method, path, tok, session=None, params=None, body=None):
    s = session or requests
    r = s.request(method, NAVER + path, headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'}, params=params,
                  data=json.dumps(body, ensure_ascii=False).encode() if body is not None else None, timeout=30)
    try:
        d = r.json()
    except ValueError:
        d = {'raw': r.text[:200]}
    if r.status_code >= 300:
        raise MarketError(f"스마트스토어 HTTP {r.status_code} · {d.get('message') or d.get('raw') or ''}"[:220])
    return d


def naver_orders(cr, hours=24, session=None, hasher=None, now=None):
    """최근 hours시간(최대 24) 안에 바뀐 주문 → 상세 → 정리. 고객 개인정보는 버림."""
    tok = naver_token(cr, session, hasher, now)
    frm = (datetime.fromtimestamp(now or time.time()).astimezone() - timedelta(hours=min(max(hours, 1), 24))).isoformat(timespec='milliseconds')
    d = naver_call('GET', '/v1/pay-order/seller/product-orders/last-changed-statuses', tok, session, params={'lastChangedFrom': frm})
    ids = [str(x.get('productOrderId')) for x in ((d.get('data') or {}).get('lastChangeStatuses') or []) if x.get('productOrderId')]
    ids = list(dict.fromkeys(ids))
    out = []
    for i in range(0, len(ids), 300):
        q = naver_call('POST', '/v1/pay-order/seller/product-orders/query', tok, session, body={'productOrderIds': ids[i:i + 300]})
        for x in q.get('data') or []:
            po, od, dv = x.get('productOrder') or {}, x.get('order') or {}, x.get('delivery') or {}
            st = po.get('productOrderStatus', '')
            if st == 'PAYED' and po.get('placeOrderStatus') == 'OK':
                st = 'PAYED/PLACE_OK'
            out.append({'market': 'naver', 'order_no': str(od.get('orderId') or ''), 'item_no': str(po.get('productOrderId') or ''),
                        'product': str(po.get('productName') or '')[:80], 'option': str(po.get('productOption') or '')[:60],
                        'qty': _int(po.get('quantity')), 'amount': _int(po.get('totalPaymentAmount')), 'status': st, 'group': group_of(st),
                        'ordered_at': str(od.get('orderDate') or '')[:16].replace('T', ' '), 'tracking': str(dv.get('trackingNumber') or ''),
                        'product_no': str(po.get('productId') or '')})
    return out


def naver_confirm(cr, item_nos, session=None, hasher=None):
    tok = naver_token(cr, session, hasher)
    return naver_call('POST', '/v1/pay-order/seller/product-orders/confirm', tok, session, body={'productOrderIds': list(item_nos)})


def naver_dispatch(cr, rows, session=None, hasher=None, now=None):
    """rows = [{'item_no','courier','tracking'}] → 발송처리."""
    tok = naver_token(cr, session, hasher, now)
    when = datetime.fromtimestamp(now or time.time()).astimezone().isoformat(timespec='milliseconds')
    body = {'dispatchProductOrders': [{'productOrderId': r['item_no'], 'deliveryMethod': 'DELIVERY', 'deliveryCompanyCode': r['courier'],
                                       'trackingNumber': r['tracking'], 'dispatchDate': when} for r in rows]}
    return naver_call('POST', '/v1/pay-order/seller/product-orders/dispatch', tok, session, body=body)


def naver_products(cr, page=1, size=50, session=None, hasher=None):
    tok = naver_token(cr, session, hasher)
    d = naver_call('POST', '/v1/products/search', tok, session, body={'page': page, 'size': size})
    out = []
    for c in d.get('contents') or []:
        for ch in c.get('channelProducts') or [c]:
            img = (ch.get('representativeImage') or {}).get('url') if isinstance(ch.get('representativeImage'), dict) else ''
            out.append({'no': str(ch.get('channelProductNo') or c.get('originProductNo') or ''), 'origin_no': str(c.get('originProductNo') or ''),
                        'name': str(ch.get('name') or '')[:80], 'price': _int(ch.get('discountedPrice') or ch.get('salePrice')),
                        'stock': _int(ch.get('stockQuantity')), 'status': str(ch.get('statusType') or ''),
                        'display': str(ch.get('channelProductDisplayStatusType') or ''), 'img': img or '',
                        'updated': str(ch.get('modifiedDate') or '')[:16].replace('T', ' ')})
    return out, _int(d.get('totalElements'))


def naver_product_detail(cr, channel_no, session=None, hasher=None):
    tok = naver_token(cr, session, hasher)
    d = naver_call('GET', f'/v2/products/channel-products/{re.sub(r"[^0-9]", "", str(channel_no))}', tok, session)
    o = d.get('originProduct') or {}
    imgs = o.get('images') or {}
    pics = [(imgs.get('representativeImage') or {}).get('url', '')] + [x.get('url', '') for x in imgs.get('optionalImages') or []]
    da = o.get('detailAttribute') or {}
    opts = ((da.get('optionInfo') or {}).get('optionCombinations') or [])
    return {'name': o.get('name', ''), 'price': _int(o.get('salePrice')), 'stock': _int(o.get('stockQuantity')), 'status': o.get('statusType', ''),
            'category': o.get('leafCategoryId', ''), 'images': [p for p in pics if p],
            'options': [{'name': '/'.join(str(x.get(k) or '') for k in ('optionName1', 'optionName2', 'optionName3') if x.get(k)),
                         'stock': _int(x.get('stockQuantity')), 'price': _int(x.get('price'))} for x in opts][:100],
            'tags': [t.get('text') for t in ((da.get('seoInfo') or {}).get('sellerTags') or []) if t.get('text')],
            'detail_len': len(o.get('detailContent') or '')}


# ───────────────────────── 11번가 (XML)
def st11_orders(key, hours=24, session=None, now=None, path=ST11_ORDERS):
    if not key:
        raise MarketError('11번가 API KEY가 없어요 → ⚙️ 설정')
    end = datetime.fromtimestamp(now or time.time())
    start = end - timedelta(hours=min(max(hours, 1), 168))
    url = path.format(start=start.strftime('%Y%m%d%H%M'), end=end.strftime('%Y%m%d%H%M'))
    s = session or requests
    r = s.request('GET', url, headers={'openapikey': key}, timeout=30)
    raw = r.content or b''
    try:
        text = raw.decode('euc-kr')
    except UnicodeDecodeError:
        text = raw.decode('utf-8', 'replace')
    if r.status_code >= 300:
        raise MarketError(f'11번가 HTTP {r.status_code} · {text[:160]}')
    try:
        root = ET.fromstring(re.sub(r'^<\?xml[^>]*\?>', '', text.strip()).encode('utf-8'))
    except ET.ParseError:
        raise MarketError('11번가 응답을 읽지 못했어요: ' + text[:160])
    out = []
    for el in root.iter():
        kids = {re.sub(r'^\{.*\}|^\w+:', '', c.tag): (c.text or '').strip() for c in el}
        if 'ordNo' not in kids:
            continue
        st = kids.get('ordPrdStat') or kids.get('ordStat') or '결제완료'
        out.append({'market': 'st11', 'order_no': kids.get('ordNo', ''), 'item_no': kids.get('ordPrdSeq', ''),
                    'product': kids.get('prdNm', '')[:80], 'option': kids.get('slctPrdOptNm', '')[:60], 'qty': _int(kids.get('ordQty')),
                    'amount': _int(kids.get('ordAmt') or kids.get('ordPayAmt')), 'status': st, 'group': group_of(st if not st.isdigit() else '결제완료'),
                    'ordered_at': kids.get('ordDt', '')[:16], 'tracking': kids.get('invcNo', ''), 'product_no': kids.get('prdNo', '')})
    msg = (root.findtext('.//result_text') or root.findtext('.//message') or '').strip()
    if not out and msg and not re.search(r'없|0건|no data', msg, re.I):
        raise MarketError('11번가 응답: ' + msg[:160])
    return out


# ───────────────────────── G마켓 · 옥션 (ESM+ 엑셀)
HEAD = {
    'order_no': r'^(주문\s*번호|장바구니\s*번호|결제\s*번호)$', 'item_no': r'(주문\s*상세|상품\s*주문\s*번호|주문\s*순번)',
    'product': r'^(상품명|상품\s*명|주문\s*상품명)', 'option': r'(옵션|선택\s*사항|주문\s*옵션)', 'qty': r'^(수량|주문\s*수량)',
    'amount': r'(결제\s*금액|판매\s*금액|주문\s*금액|정산\s*예정|판매가)', 'status': r'(주문\s*상태|진행\s*상태|배송\s*상태|처리\s*상태)',
    'ordered_at': r'(결제\s*일|주문\s*일|결제\s*완료\s*일)', 'tracking': r'(송장\s*번호|운송장)', 'site': r'^(사이트|마켓|판매\s*사이트|구분)$',
    'product_no': r'(상품\s*번호|상품\s*코드)'}


def _rows_from_file(name, data):
    name = (name or '').lower()
    if name.endswith(('.xlsx', '.xlsm')):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        return [[('' if v is None else str(v)) for v in r] for r in wb.active.iter_rows(values_only=True)]
    for enc in ('utf-8-sig', 'cp949', 'euc-kr'):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise MarketError('파일 글자를 읽지 못했어요 (엑셀 .xlsx 또는 CSV로 받아 주세요).')
    return list(csv.reader(io.StringIO(text)))


def esm_import(name, data, default_market='gmarket'):
    """ESM+ 주문 엑셀/CSV → 주문 목록. 제목줄을 찾아 칸 이름으로 맞춤 · 개인정보 칸은 읽지 않음."""
    if data[:4] == b'\xd0\xcf\x11\xe0':
        raise MarketError('예전 엑셀(.xls)이에요 → 엑셀에서 열어 [다른 이름으로 저장 → .xlsx]로 바꿔 올려 주세요.')
    rows = _rows_from_file(name, data)
    head_i, cols = None, {}
    for i, r in enumerate(rows[:15]):
        m = {}
        for j, h in enumerate(r):
            h = str(h).strip()
            if not h or PII.search(h):
                continue
            for k, pat in HEAD.items():
                if k not in m and re.search(pat, h):
                    m[k] = j
                    break
        if 'order_no' in m and 'product' in m:
            head_i, cols = i, m
            break
    if head_i is None:
        raise MarketError('주문번호·상품명 칸을 못 찾았어요. ESM+ 주문관리 화면에서 받은 엑셀을 그대로 올려 주세요.')
    out = []
    for r in rows[head_i + 1:]:
        g = lambda k: (str(r[cols[k]]).strip() if k in cols and cols[k] < len(r) and r[cols[k]] is not None else '')  # noqa: E731
        if not g('order_no'):
            continue
        site = g('site')
        mk = 'auction' if '옥션' in site or 'auction' in site.lower() else ('gmarket' if site else default_market)
        st = g('status') or '확인 필요'
        out.append({'market': mk, 'order_no': g('order_no'), 'item_no': g('item_no'), 'product': g('product')[:80], 'option': g('option')[:60],
                    'qty': _int(g('qty')) or 1, 'amount': _int(g('amount')), 'status': st, 'group': group_of(st),
                    'ordered_at': g('ordered_at')[:16], 'tracking': g('tracking'), 'product_no': g('product_no')})
    if not out:
        raise MarketError('주문 줄이 없어요.')
    return out
