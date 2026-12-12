"""쿠팡 WING 공식 API 상품 등록 — 사장님이 [승인]을 눌렀을 때만 실행.
안전장치
  1. 등록은 항상 '임시저장'(requested=false)으로 보낸다 → 쿠팡에 바로 판매 시작되지 않음. WING에서 확인 후 직접 [승인 요청].
  2. 처음에는 1개만 시험 등록할 수 있고, 1개가 성공해야 여러 개를 보낼 수 있다.
  3. 키는 키체인에서만 읽고, 오류 메시지에서 키를 가린다.
요청 형식은 쿠팡 WING Open API 상품 생성 문서 기준. 카테고리·고시정보 항목은 쿠팡 '카테고리 메타' API에서 받아 채운다.
노브랜드 수입 상품은 바코드(GTIN) 대신 WING에서 '바코드 없음' 예외 승인이 필요할 수 있다."""
import itertools
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

import requests

import coupang_api as cp

CREATE_PATH = cp.SELLER_PRODUCTS_PATH
OUTBOUND_PATH = '/v2/providers/marketplace_openapi/apis/api/v1/vendor/shipping-place/outbound'
RETURN_PATH = '/v2/providers/openapi/apis/api/v4/vendors/{vendor}/returnShippingCenters'
PREDICT_PATH = '/v2/providers/openapi/apis/api/v1/categorization/predict'
META_PATH = '/v2/providers/seller_api/apis/api/v1/marketplace/meta/category-related-metas/display-category-codes/{code}'


def _send(method, path, params, body, creds, session=None):
    session = session or requests
    access, secret, _ = creds
    query = urlencode(params or {})
    headers = {'Authorization': cp.authorization(method, path, query, access, secret),
               'Content-Type': 'application/json;charset=UTF-8'}
    url = cp.BASE + path + ('?' + query if query else '')
    try:
        if method == 'GET':
            r = session.get(url, headers=headers, timeout=20)
        else:
            r = session.post(url, headers=headers, data=json.dumps(body, ensure_ascii=False).encode('utf-8'), timeout=30)
    except requests.RequestException as e:
        raise cp.CoupangAPIError(f'네트워크 오류 ({type(e).__name__})') from None
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code != 200 or str(data.get('code', 'SUCCESS')).upper() not in ('SUCCESS', '200'):
        detail = json.dumps(data, ensure_ascii=False)[:600]
        for s in creds[:2]:
            detail = detail.replace(s, '***')
        raise cp.CoupangAPIError(f'HTTP {r.status_code} {detail}')
    return data


# ------------------------------------------------------------- 등록에 필요한 정보 조회 (읽기)

def outbound_places(creds, session=None):
    d = _send('GET', OUTBOUND_PATH, {'pageNum': 1, 'pageSize': 50}, None, creds, session)
    out = []
    for p in d.get('content') or (d.get('data') or {}).get('content') or []:
        out.append({'code': p.get('outboundShippingPlaceCode'), 'name': p.get('shippingPlaceName', '')})
    return [p for p in out if p['code']]


def return_centers(creds, session=None):
    d = _send('GET', RETURN_PATH.format(vendor=creds[2]), {'pageNum': 1, 'pageSize': 50}, None, creds, session)
    out = []
    for c in (d.get('data') or {}).get('content') or d.get('content') or []:
        addr = (c.get('placeAddresses') or [{}])[0]
        out.append({'code': c.get('returnCenterCode'), 'name': c.get('shippingPlaceName', ''),
                    'zip': addr.get('returnZipCode', ''), 'addr': addr.get('returnAddress', ''),
                    'addr2': addr.get('returnAddressDetail', ''), 'phone': addr.get('companyContactNumber', '')})
    return [c for c in out if c['code']]


def predict_category(name, creds, session=None):
    d = _send('POST', PREDICT_PATH, None, {'productName': name}, creds, session)
    data = d.get('data') or {}
    return {'code': data.get('predictedCategoryId'), 'name': data.get('predictedCategoryName', '')}


def category_meta(code, creds, session=None):
    return (_send('GET', META_PATH.format(code=code), None, None, creds, session).get('data') or {})


# ------------------------------------------------------------- 요청 만들기 (미리보기용, 아무것도 보내지 않음)

def parse_options(text):
    """'색상=블랙,그레이; 사이즈=M,L' → [{'색상':'블랙','사이즈':'M'}, ...]. 형식이 아니면 옵션 없음."""
    groups = []
    for part in (text or '').replace('/', ';').split(';'):
        if '=' in part:
            k, v = part.split('=', 1)
            vals = [x.strip() for x in v.split(',') if x.strip()]
            if k.strip() and vals:
                groups.append((k.strip(), vals))
    if not groups:
        return []
    return [dict(zip([g[0] for g in groups], combo)) for combo in itertools.product(*[g[1] for g in groups])][:200]


def notices_from_meta(meta, s, origin='중국'):
    cats = meta.get('noticeCategories') or []
    if not cats:
        return []
    c = cats[0]
    out = []
    for d in c.get('noticeCategoryDetailNames') or []:
        name = d.get('noticeCategoryDetailName', '')
        if '제조국' in name or '원산지' in name or '생산지' in name:
            val = origin or '상세페이지 참조'
        elif '제조자' in name or '수입자' in name:
            val = s.get('cp_maker') or '상세페이지 참조'
        elif 'A/S' in name or '전화' in name:
            val = s.get('cp_as_phone') or '상세페이지 참조'
        else:
            val = '상세페이지 참조'
        out.append({'noticeCategoryName': c.get('noticeCategoryName', ''), 'noticeCategoryDetailName': name, 'content': val})
    return out


def build_payload(item, s, vendor_id, wing_id, outbound, ret, category_code, notices):
    """item: 등록 준비 목록 한 줄 (쿠팡상품명, 판매가, 검색어(태그), 옵션, 대표이미지, 상세HTML, id)."""
    name = str(item.get('쿠팡상품명') or '').strip()
    price = int(float(item.get('판매가') or 0))
    if not name or price < 100:
        raise ValueError(f"{item.get('id')}: 쿠팡상품명과 판매가가 필요해요.")
    if not str(item.get('대표이미지') or '').startswith('http'):
        raise ValueError(f"{item.get('id')}: 대표 이미지 주소(http…)가 필요해요.")
    tags = [t.strip() for t in str(item.get('검색어(태그)') or '').split(',') if t.strip()][:20]
    opts = parse_options(item.get('옵션')) or [{}]
    charge = int(s.get('cp_delivery_charge', 0))
    items = []
    for i, o in enumerate(opts):
        items.append({
            'itemName': (name + (' ' + ' '.join(o.values()) if o else ''))[:150],
            'originalPrice': price, 'salePrice': price, 'maximumBuyCount': 999, 'maximumBuyForPerson': 0,
            'maximumBuyForPersonPeriod': 1, 'outboundShippingTimeDay': int(s.get('cp_ship_days', 3)), 'unitCount': 1,
            'adultOnly': 'EVERYONE', 'taxType': 'TAX', 'parallelImported': 'NOT_PARALLEL_IMPORTED',
            'overseasPurchased': 'NOT_OVERSEAS_PURCHASED', 'pccNeeded': False,
            'externalVendorSku': f"{item.get('id')}-{i + 1}", 'modelNo': f"{s.get('cp_model_prefix', '')}{item.get('id')}-{i + 1}"[:50],
            'emptyBarcode': True, 'emptyBarcodeReason': '노브랜드 수입상품 바코드 없음',
            'certifications': [{'certificationType': 'NOT_REQUIRED', 'certificationCode': ''}],
            'searchTags': tags,
            'images': [{'imageOrder': 0, 'imageType': 'REPRESENTATION', 'vendorPath': item['대표이미지']}],
            'notices': notices,
            'attributes': [{'attributeTypeName': k, 'attributeValueName': v} for k, v in o.items()],
            'contents': [{'contentsType': 'HTML', 'contentDetails': [{'content': item.get('상세HTML') or name, 'detailType': 'TEXT'}]}],
        })
    return {
        'displayCategoryCode': int(category_code), 'sellerProductName': name[:100], 'vendorId': vendor_id,
        'saleStartedAt': datetime.now().strftime('%Y-%m-%dT00:00:00'), 'saleEndedAt': '2099-01-01T23:59:59',
        'displayProductName': name[:100], 'brand': s.get('cp_brand', ''), 'generalProductName': name[:100],
        'deliveryMethod': 'SEQUENCIAL', 'deliveryCompanyCode': s.get('cp_delivery_company', 'CJGLS'),
        'deliveryChargeType': 'FREE' if charge == 0 else 'NOT_FREE', 'deliveryCharge': charge,
        'freeShipOverAmount': 0, 'deliveryChargeOnReturn': int(s.get('cp_return_charge', 5000)),
        'remoteAreaDeliverable': 'N', 'unionDeliveryType': 'UNION_DELIVERY',
        'returnCenterCode': ret['code'], 'returnChargeName': ret['name'], 'companyContactNumber': ret['phone'],
        'returnZipCode': ret['zip'], 'returnAddress': ret['addr'], 'returnAddressDetail': ret['addr2'],
        'returnCharge': int(s.get('cp_return_charge', 5000)), 'outboundShippingPlaceCode': outbound['code'],
        'vendorUserId': wing_id, 'requested': False,   # ← 임시저장. 판매 시작은 WING에서 직접 승인 요청
        'items': items,
    }


# ------------------------------------------------------------- 실제 등록 (승인 후에만 호출)

def load_log(path):
    p = Path(path)
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except (ValueError, OSError):
        return []


def tested_ok(log):
    return any(r.get('결과') == '성공' for r in log)


def upload(payloads, creds, log_path, approved=False, session=None):
    """approved=True 일 때만 보낸다. 시험 등록 성공 기록이 없으면 1개만 보낸다."""
    if not approved:
        raise PermissionError('사장님 승인이 필요해요.')
    log = load_log(log_path)
    if not tested_ok(log) and len(payloads) > 1:
        raise PermissionError('처음에는 1개만 시험 등록할 수 있어요. 1개가 성공하면 여러 개를 보낼 수 있어요.')
    results = []
    done = {r['id'] for r in log if r.get('결과') == '성공'}
    for pid, body in payloads:
        if pid in done:   # 중복 등록 방지
            results.append({'id': pid, '결과': '건너뜀', '오류': '이미 등록 성공한 상품이에요 (중복 방지). 수정은 WING에서 하세요.',
                            '시각': datetime.now().strftime('%Y-%m-%d %H:%M')})
            continue
        try:
            d = _send('POST', CREATE_PATH, None, body, creds, session)
            rec = {'id': pid, '결과': '성공', '쿠팡 상품ID': d.get('data'), '상태': '임시저장 (WING에서 승인 요청 필요)'}
        except cp.CoupangAPIError as e:
            rec = {'id': pid, '결과': '실패', '오류': str(e)}
        rec['시각'] = datetime.now().strftime('%Y-%m-%d %H:%M')
        results.append(rec)
        log.append(rec)
    Path(log_path).write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding='utf-8')
    return results


def validate(body):
    """테스트 모드: 보내지 않고 필수 항목만 검사."""
    probs = []
    for k in ('displayCategoryCode', 'sellerProductName', 'vendorId', 'returnCenterCode', 'outboundShippingPlaceCode', 'vendorUserId', 'items'):
        if not body.get(k):
            probs.append(f'{k} 비어 있음')
    for i, it in enumerate(body.get('items') or []):
        if not it.get('salePrice'):
            probs.append(f'옵션 {i + 1} 판매가 없음')
        if not it.get('images'):
            probs.append(f'옵션 {i + 1} 이미지 없음')
        if not it.get('notices'):
            probs.append(f'옵션 {i + 1} 고시정보 없음')
    if body.get('requested') is not False:
        probs.append('임시저장(requested=false)이 아님')
    return probs
