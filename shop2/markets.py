"""🛍 여러 쇼핑몰 등록 (v59) — 쿠팡 말고도.

- 스마트스토어: 네이버 커머스API '내 스토어 애플리케이션' (판매자가 직접 무료 발급). 공식 API.
  인증 = client_id + client_secret을 bcrypt로 서명 → 토큰. 사진은 네이버 이미지 업로드 API로 먼저 올려야 함.
  안전장치: 등록할 때 '전시 중지'로 올림 → 스마트스토어센터에서 사장님이 전시를 켜야 고객에게 보임.
- 11번가: Open API 센터에서 받은 API 키 (openapikey 헤더 · XML). 공식 API.
- G마켓·옥션(ESM+), 올웨이즈 등: 개인 프로그램용 API가 없음 → 엑셀(공통 양식)로 내보내 판매자센터 대량등록에 옮겨 붙이기.

⚠️ 스마트스토어·11번가 상품 등록은 공개 문서·예제 기준으로 만들었고, 사장님 키로 아직 한 번도 보내 보지 않았어요.
   쿠팡처럼 '테스트 모드'(보내지 않고 검사만)가 기본이고, 실제 모드에서 나온 오류는 쇼핑몰 응답 그대로 보여 줘요.
"""
import base64
import io
import json
import time
import xml.etree.ElementTree as ET

import requests

from . import core

KEY_SERVICE = {'naver': 'shop-naver', 'st11': 'shop-11st'}
KEY_NAMES = {'naver': ('NAVER_CLIENT_ID', 'NAVER_CLIENT_SECRET'), 'st11': ('ST11_API_KEY',)}
NAVER = 'https://api.commerce.naver.com/external'
ST11 = 'https://api.11st.co.kr/rest'

MARKETS = {
    'naver': {'이름': '스마트스토어', '방식': 'API', '센터': 'https://sell.smartstore.naver.com/', '키발급': 'https://apicenter.commerce.naver.com/ko/member/home'},
    'st11': {'이름': '11번가', '방식': 'API', '센터': 'https://soffice.11st.co.kr/', '키발급': 'https://openapi.11st.co.kr/'},
    'esm': {'이름': 'G마켓·옥션 (ESM+)', '방식': '엑셀', '센터': 'https://www.esmplus.com/', '키발급': ''},
    'alwayz': {'이름': '올웨이즈', '방식': '엑셀', '센터': 'https://alwayz-seller.ilevit.com/', '키발급': ''},
}


class MarketError(Exception):
    pass


# ───────────────────────── 키 (macOS 키체인에만)
def creds(m, getter=None):
    import keystore
    g = getter or keystore.get
    vals = [g(KEY_SERVICE[m], n) for n in KEY_NAMES[m]]
    return tuple(vals) if all(vals) else None


def save_keys(m, values):
    import keystore
    keystore.save(KEY_SERVICE[m], {n: values.get(n, '') for n in KEY_NAMES[m]})


def mask(s):
    s = str(s or '')
    return s[:3] + '…' + s[-2:] if len(s) > 6 else '***'


# ───────────────────────── 스마트스토어 (네이버 커머스API)
def naver_sign(client_id, client_secret, ts, hasher=None):
    """client_secret_sign = base64( bcrypt(client_id + '_' + timestamp, salt=client_secret) )"""
    if hasher is None:
        try:
            import bcrypt
        except ImportError:
            raise MarketError('bcrypt가 설치되지 않았어요 → 설치 파일을 다시 실행하면 함께 설치돼요.')
        hasher = lambda pw, salt: bcrypt.hashpw(pw, salt)  # noqa: E731
    hashed = hasher(f'{client_id}_{ts}'.encode(), client_secret.encode())
    return base64.b64encode(hashed).decode()


def naver_token(cr, session=None, hasher=None, now=None):
    if not cr:
        raise MarketError('스마트스토어 키가 없어요.')
    cid, sec = cr
    ts = str(int((now or time.time()) * 1000))
    s = session or requests
    r = s.post(NAVER + '/v1/oauth2/token', data={'client_id': cid, 'timestamp': ts, 'grant_type': 'client_credentials', 'type': 'SELF',
                                                 'client_secret_sign': naver_sign(cid, sec, ts, hasher)}, timeout=15)
    try:
        d = r.json()
    except ValueError:
        d = {}
    if r.status_code != 200 or not d.get('access_token'):
        raise MarketError(f"토큰 발급 실패 HTTP {r.status_code} · {str(d.get('message') or d)[:160]} "
                          "(커머스API센터 → 내 스토어 애플리케이션 → API 호출 IP에 지금 인터넷 주소가 들어 있는지 확인)")
    return d['access_token']


def naver_call(method, path, token, body=None, session=None, files=None, params=None):
    s = session or requests
    h = {'Authorization': f'Bearer {token}'}
    if files is None:
        h['Content-Type'] = 'application/json'
    r = s.request(method, NAVER + path, headers=h, params=params, timeout=30,
                  data=None if files is not None or body is None else json.dumps(body, ensure_ascii=False).encode('utf-8'), files=files)
    try:
        d = r.json()
    except ValueError:
        d = {'raw': r.text[:300]}
    if r.status_code >= 300:
        bad = d.get('invalidInputs') or []
        detail = ' / '.join(f"{x.get('name')}: {x.get('message')}" for x in bad[:5]) if bad else ''
        raise MarketError(f"스마트스토어 HTTP {r.status_code} · {d.get('message') or d.get('raw') or ''} {detail}".strip())
    return d


def naver_test(cr, session=None, hasher=None):
    tok = naver_token(cr, session, hasher)
    cats = naver_call('GET', '/v1/categories', tok, params={'last': 'true'}, session=session)
    n = len(cats) if isinstance(cats, list) else len(cats.get('contents', []) if isinstance(cats, dict) else [])
    return f'연결 성공 · 카테고리 {n:,}개 받음'


def naver_categories(cr, word, session=None, hasher=None):
    tok = naver_token(cr, session, hasher)
    cats = naver_call('GET', '/v1/categories', tok, params={'last': 'true'}, session=session)
    cats = cats if isinstance(cats, list) else cats.get('contents', [])
    w = (word or '').strip()
    return [{'id': str(c.get('id')), 'name': c.get('wholeCategoryName') or c.get('name', '')} for c in cats
            if w and w in str(c.get('wholeCategoryName') or c.get('name', ''))][:40]


def naver_origin_codes(cr, word, session=None, hasher=None):
    tok = naver_token(cr, session, hasher)
    d = naver_call('GET', '/v1/product-origin-areas', tok, session=session)
    rows = d if isinstance(d, list) else (d.get('originAreaCodeNames') or d.get('contents') or [])
    return [{'code': str(x.get('code') or x.get('originAreaCode')), 'name': x.get('name') or x.get('originAreaName', '')} for x in rows
            if word in str(x.get('name') or x.get('originAreaName', ''))][:20]


def naver_upload_images(urls, token, session=None, fetch=None):
    """바깥 사진 주소 → 내려받기 → 네이버에 올리기 → 네이버 사진 주소 (네이버는 바깥 주소를 받지 않음)."""
    fetch = fetch or (lambda u: requests.get(u, timeout=20).content)
    files = []
    for i, u in enumerate(urls[:10]):
        try:
            files.append(('imageFiles', (f'img{i}.jpg', fetch(u), 'image/jpeg')))
        except (requests.RequestException, OSError) as e:
            raise MarketError(f'사진을 내려받지 못했어요: {u[:60]} ({e})')
    d = naver_call('POST', '/v1/product-images/upload', token, files=files, session=session)
    out = [x.get('url') for x in d.get('images', []) if x.get('url')]
    if not out:
        raise MarketError('네이버 사진 올리기 결과가 비었어요.')
    return out


def naver_payload(p, s, image_urls):
    """상품 → 네이버 상품 등록 요청문 (originProduct + smartstoreChannelProduct)."""
    groups = core.option_groups(p.get('options'))
    tags = [t.strip() for t in str(p.get('tags') or '').split(',') if t.strip()][:10]
    is_wear = p.get('category') not in core.DOMESTIC_CATS
    ship = int(s.get('ship_fee', 0) or 0)
    detail = {
        'naverShoppingSearchInfo': {'brandName': s.get('brand') or '', 'manufacturerName': s.get('maker') or '상세페이지 참조', 'modelName': p.get('sku', '')},
        'afterServiceInfo': {'afterServiceTelephoneNumber': s.get('as_phone') or '', 'afterServiceGuideContent': '상세페이지 참조'},
        'originAreaInfo': {'originAreaCode': s.get('origin_code') or '', 'content': p.get('origin') or ('국내산' if p.get('category') == '과일' else '중국'),
                           'importer': s.get('maker') or '상세페이지 참조'},
        'sellerCodeInfo': {'sellerManagementCode': p.get('sku', '')},
        'minorPurchasable': True,
        'productInfoProvidedNotice': (
            {'productInfoProvidedNoticeType': 'WEAR', 'wear': {'material': p.get('material') or '상세페이지 참조', 'color': '상세페이지 참조', 'size': '상세페이지 참조',
                                                             'manufacturer': s.get('maker') or '상세페이지 참조', 'caution': '상세페이지 참조', 'warrantyPolicy': '상세페이지 참조',
                                                             'afterServiceDirector': s.get('as_phone') or '상세페이지 참조'}}
            if is_wear else
            {'productInfoProvidedNoticeType': 'ETC', 'etc': {'itemName': p.get('keyword', ''), 'modelName': p.get('sku', ''), 'manufacturer': s.get('maker') or '상세페이지 참조',
                                                           'afterServiceDirector': s.get('as_phone') or '상세페이지 참조'}}),
        'seoInfo': {'sellerTags': [{'text': t} for t in tags]},
    }
    if groups:
        names = [g[0] for g in groups[:3]]
        detail['optionInfo'] = {
            'optionCombinationSortType': 'CREATE',
            'optionCombinationGroupNames': {f'optionGroupName{i + 1}': n for i, n in enumerate(names)},
            'optionCombinations': [dict({f'optionName{i + 1}': c[n] for i, n in enumerate(names)}, stockQuantity=int(s.get('stock', 99) or 99), price=0, usable=True)
                                   for c in core.option_combos(p.get('options'))[:100]]}
    return {
        'originProduct': {
            'statusType': 'SALE', 'saleType': 'NEW', 'leafCategoryId': str(s.get('cat_codes', {}).get(p.get('category')) or s.get('category_id') or ''),
            'name': (p.get('coupang_name') or p.get('keyword') or '')[:100],
            'detailContent': p.get('public_detail') or p.get('detail_html') or '',
            'images': {'representativeImage': {'url': image_urls[0] if image_urls else ''}, 'optionalImages': [{'url': u} for u in image_urls[1:10]]},
            'salePrice': int(p.get('sell_price') or 0), 'stockQuantity': int(s.get('stock', 99) or 99),
            'deliveryInfo': {'deliveryType': 'DELIVERY', 'deliveryAttributeType': 'NORMAL', 'deliveryCompany': s.get('courier') or 'CJGLS',
                             'deliveryFee': ({'deliveryFeeType': 'FREE'} if not ship else {'deliveryFeeType': 'PAID', 'baseFee': ship, 'deliveryFeePayType': 'PREPAID'}),
                             'claimDeliveryInfo': {'returnDeliveryFee': int(s.get('return_fee', 5000) or 5000), 'exchangeDeliveryFee': int(s.get('return_fee', 5000) or 5000) * 2}},
            'detailAttribute': detail},
        'smartstoreChannelProduct': {'naverShoppingRegistration': True, 'channelProductDisplayStatusType': 'SUSPENSION'},
    }


def naver_check(body):
    o = body['originProduct']
    miss = []
    if not o['leafCategoryId']:
        miss.append('카테고리 ID (아래 [카테고리 찾기])')
    if not o['name']:
        miss.append('상품명')
    if o['salePrice'] < 100:
        miss.append('판매가')
    if not o['detailContent']:
        miss.append('상세페이지 (🛠 자동 제작)')
    if not o['detailAttribute']['originAreaInfo']['originAreaCode']:
        miss.append('원산지 코드 (아래 [원산지 코드 찾기])')
    if not o['detailAttribute']['afterServiceInfo']['afterServiceTelephoneNumber']:
        miss.append('A/S 전화번호')
    return miss


def naver_register(p, s, cr, session=None, hasher=None, fetch=None):
    imgs = list(p.get('images') or [])
    if not imgs:
        raise MarketError('사진이 없어요.')
    body = naver_payload(p, s, ['(올린 뒤 네이버 주소)'] * len(imgs))
    miss = naver_check(body)
    if miss:
        raise MarketError('빠진 것: ' + ', '.join(miss))
    tok = naver_token(cr, session, hasher)
    nurls = naver_upload_images(imgs, tok, session, fetch)
    body = naver_payload(p, s, nurls)
    d = naver_call('POST', '/v2/products', tok, body, session)
    return {'번호': str(d.get('originProductNo') or d.get('smartstoreChannelProductNo') or ''), '응답': d}


# ───────────────────────── 11번가 (Open API · XML)
def _x(parent, tag, text):
    e = ET.SubElement(parent, tag)
    e.text = '' if text is None else str(text)
    return e


def st11_xml(p, s):
    root = ET.Element('Product')
    tax_free = p.get('category') == '과일'
    for tag, val in (('selMthdCd', '01'), ('dispCtgrNo', (s.get('cat_codes') or {}).get(p.get('category')) or s.get('category_id') or ''),
                     ('prdTypCd', '01'), ('prdNm', (p.get('coupang_name') or p.get('keyword') or '')[:100]), ('brand', s.get('brand') or '자체브랜드'),
                     ('rmaterialTypCd', '05'), ('orgnTypCd', '01' if p.get('category') == '과일' else '02'),
                     ('orgnNmVal', p.get('origin') or ('국내산' if p.get('category') == '과일' else '중국')),
                     ('sellerPrdCd', p.get('sku', '')), ('suplDtyfrPrdClfCd', '02' if tax_free else '01'), ('prdStatCd', '01'), ('minorSelCnYn', 'Y'),
                     ('prdImage01', (p.get('images') or [''])[0])):
        _x(root, tag, val)
    for i, u in enumerate((p.get('images') or [])[1:4], start=2):
        _x(root, f'prdImage0{i}', u)
    _x(root, 'htmlDetail', p.get('public_detail') or p.get('detail_html') or '')
    _x(root, 'selTermUseYn', 'N')
    _x(root, 'selPrc', int(p.get('sell_price') or 0))
    _x(root, 'prdSelQty', int(s.get('stock', 99) or 99))
    combos = core.option_combos(p.get('options'))
    if combos:
        _x(root, 'optSelectYn', 'Y')
        _x(root, 'txtColCnt', '1')
        _x(root, 'colTitle', '/'.join(g[0] for g in core.option_groups(p.get('options'))))
        for c in combos[:100]:
            po = ET.SubElement(root, 'ProductOption')
            _x(po, 'useYn', 'Y')
            _x(po, 'colOptPrice', 0)
            _x(po, 'colValue0', '/'.join(c.values()))
            _x(po, 'colCount', int(s.get('stock', 99) or 99))
    ship = int(s.get('ship_fee', 0) or 0)
    for tag, val in (('dlvCnAreaCd', '01'), ('dlvWyCd', '01'), ('dlvEtprsCd', s.get('courier_11st') or ''),
                     ('dlvCstInstBasiCd', '01' if not ship else '02'), ('dlvCst1', ship or ''), ('bndlDlvCnYn', 'Y'),
                     ('rtngdDlvCst', int(s.get('return_fee', 5000) or 5000)), ('exchDlvCst', int(s.get('return_fee', 5000) or 5000) * 2),
                     ('asDetail', f"상세페이지 참조 {s.get('as_phone') or ''}".strip()), ('rtngExchDetail', '상세페이지 참조'), ('dlvClf', '02')):
        _x(root, tag, val)
    pn = ET.SubElement(root, 'ProductNotification')
    _x(pn, 'type', s.get('notice_type_11st') or '891045')
    for code in ('23759100', '23756033', '11835', '21490'):
        it = ET.SubElement(pn, 'item')
        _x(it, 'code', code)
        _x(it, 'name', '상세페이지 참조')
    return root


def st11_check(root):
    miss = []
    if not root.findtext('dispCtgrNo'):
        miss.append('카테고리 번호 (11번가 셀러오피스에서 확인 → 설정)')
    if not root.findtext('prdNm'):
        miss.append('상품명')
    if int(root.findtext('selPrc') or 0) < 100:
        miss.append('판매가')
    if not root.findtext('htmlDetail'):
        miss.append('상세페이지 (🛠 자동 제작)')
    if not root.findtext('prdImage01', '').startswith('http'):
        miss.append('대표 사진 주소')
    return miss


def st11_call(method, path, key, xml_bytes=None, session=None):
    s = session or requests
    r = s.request(method, ST11 + path, headers={'openapikey': key, 'Content-Type': 'text/xml; charset=euc-kr'}, data=xml_bytes, timeout=30)
    try:
        text = r.content.decode('euc-kr')
    except UnicodeDecodeError:
        text = r.content.decode('utf-8', 'replace')
    if r.status_code >= 300:
        raise MarketError(f'11번가 HTTP {r.status_code} · {text[:200]}')
    return text


def st11_test(cr, session=None):
    t = st11_call('GET', '/cateservice/category', cr[0], session=session)
    if 'resultCode' in t and '<resultCode>200' not in t and '<resultCode>0' not in t and 'dispNo' not in t.lower():
        raise MarketError('11번가 응답: ' + t[:200])
    return '연결 성공 · 카테고리 응답 받음'


def st11_register(p, s, cr, session=None):
    root = st11_xml(p, s)
    miss = st11_check(root)
    if miss:
        raise MarketError('빠진 것: ' + ', '.join(miss))
    body = b'<?xml version="1.0" encoding="euc-kr"?>' + ET.tostring(root, encoding='unicode').encode('euc-kr', 'replace')
    t = st11_call('POST', '/prodservices/product', cr[0], body, session)
    try:
        x = ET.fromstring(t.encode('utf-8') if not t.startswith('<?xml') else t.split('?>', 1)[1].encode('utf-8'))
    except ET.ParseError:
        raise MarketError('11번가 응답을 읽지 못했어요: ' + t[:200])
    code, msg, no = x.findtext('resultCode') or '', x.findtext('message') or '', x.findtext('productNo') or ''
    if not no:
        raise MarketError(f'11번가 등록 실패 · {code} {msg}'.strip())
    return {'번호': no, '응답': {'resultCode': code, 'message': msg}}


# ───────────────────────── 엑셀 (G마켓·옥션·올웨이즈 등 API 없는 곳)
EXCEL_COLS = ['판매자상품코드', '상품명', '판매가', '재고', '옵션명', '옵션값', '대표이미지', '추가이미지', '상세설명(HTML)', '검색어', '원산지', '브랜드', '카테고리(내 분류)', '과세']


def market_xlsx(products, s=None):
    """마켓 공통 대량등록 엑셀: 상품×옵션 한 줄씩. 각 판매자센터의 대량등록 양식 칸에 맞춰 복사해 붙이기."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    s = s or {}
    wb = Workbook()
    ws = wb.active
    ws.title = '마켓 공통'
    ws.append(EXCEL_COLS)
    for i in range(1, len(EXCEL_COLS) + 1):
        ws.cell(1, i).font = Font(bold=True, color='FFFFFF')
        ws.cell(1, i).fill = PatternFill('solid', fgColor='16A34A')
    for p in products:
        groups = core.option_groups(p.get('options'))
        combos = core.option_combos(p.get('options')) or [{}]
        imgs = p.get('images') or []
        for c in combos:
            ws.append([p.get('sku', ''), (p.get('coupang_name') or p.get('keyword') or '')[:100], int(p.get('sell_price') or 0), int(s.get('stock', 99) or 99),
                       '/'.join(g[0] for g in groups), '/'.join(c.values()), imgs[0] if imgs else '', '\n'.join(imgs[1:10]),
                       p.get('public_detail') or p.get('detail_html') or '', p.get('tags', ''),
                       p.get('origin') or ('국내산' if p.get('category') == '과일' else '중국'), s.get('brand', ''), p.get('category', ''),
                       '면세' if p.get('category') == '과일' else '과세'])
    for col, w in zip('ABCDEFGHIJKLMN', (14, 40, 10, 6, 12, 14, 30, 30, 30, 30, 8, 12, 12, 6)):
        ws.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
