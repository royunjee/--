"""자동 연결 센터: 서비스마다 ① 연결 설정(키 → 맥 키체인) ② [연결 테스트] = 실제 공식 API 1회 호출 ③ 실제 응답(키 가림)
④ 실패 원인과 해결 방법 ⑤ 공식 API가 없는 기능의 제한사항. 테스트 결과는 시각·걸린 시간과 함께 기록한다.
테스트 호출은 모두 '조회'만 한다 (아무것도 바꾸지 않음)."""
import base64
import json
import time
from datetime import datetime
from pathlib import Path

import requests

import keystore

SERVICES = {
    'naver_ad': {'이름': '네이버 검색광고', '용도': '키워드 검색량·경쟁 (자동 발굴·키워드 분석)', 'service': 'shop-naverad',
                 'keys': ['NAVER_AD_API_KEY', 'NAVER_AD_SECRET_KEY', 'NAVER_AD_CUSTOMER_ID'],
                 'labels': ['API 라이선스 (액세스라이선스)', '비밀키', 'CUSTOMER_ID (숫자)'],
                 '발급': 'searchad.naver.com → 도구 → API 사용 관리', '비용': '무료',
                 '제한': ['네이버 검색량은 쿠팡 검색량이 아님']},
    'coupang': {'이름': '쿠팡 WING', '용도': '상품 조회·등록·수정, 주문, 고객 문의, 카테고리', 'service': 'shop-coupang',
                'keys': ['COUPANG_ACCESS_KEY', 'COUPANG_SECRET_KEY', 'COUPANG_VENDOR_ID'],
                'labels': ['Access Key', 'Secret Key', '업체코드 (A로 시작)'],
                '발급': 'WING → 판매자 정보 → 추가판매정보 → OPEN API 키 발급 (지금 맥의 공인 IP를 허용 IP에 추가)', '비용': '무료',
                '제한': ['쿠팡 검색량·판매량·클릭률은 API로 제공되지 않음 (클릭률은 비즈니스 인사이트 엑셀 가져오기로)',
                         '키는 6개월마다 재발급 필요할 수 있음']},
    'rocketgrowth': {'이름': '로켓그로스', '용도': '로켓창고 재고 · 로켓그로스 주문 · 로켓그로스 상품 생성/조회/수정', 'service': 'shop-coupang',
                     'keys': [], 'labels': [], '발급': '쿠팡 WING 키를 같이 씀. 상품 생성은 WING → 추가판매정보 → "로켓그로스 상품 생성 API 이용 및 검수 기준 동의" 필요',
                     '비용': '무료',
                     '제한': ['입고 신청·입고 예약은 공개 API 목록에 없음 → WING에서 직접 (프로그램은 체크리스트·기록)',
                              '로켓그로스 상품 수량 = 입고 수량 (API로 수량 변경 불가)']},
    'smartstore': {'이름': '스마트스토어 (네이버 커머스API)', '용도': '주문·배송·상품 조회', 'service': 'shop-smartstore',
                   'keys': ['NAVER_COMMERCE_CLIENT_ID', 'NAVER_COMMERCE_CLIENT_SECRET'],
                   'labels': ['애플리케이션 ID (client_id)', '애플리케이션 시크릿 (client_secret)'],
                   '발급': 'apicenter.commerce.naver.com → 애플리케이션 등록 (호출 IP에 이 맥의 공인 IP 등록)', '비용': '무료',
                   '제한': ['스마트스토어센터 "고객센터 문의 관리"·톡톡 문의는 API 미제공', '상품 등록 자동화는 이번 버전 미구현 (정보 작성까지)']},
    'openai': {'이름': 'GPT (OpenAI)', '용도': '상품명·검색 키워드·상세페이지 작성, 채팅 수정, CS 답변', 'service': 'shop-openai',
               'keys': ['OPENAI_API_KEY'], 'labels': ['API 키 (sk-로 시작)'],
               '발급': 'platform.openai.com → API keys (결제 수단 등록 필요)', '비용': '유료 — 월 예산 한도 안에서만',
               '제한': ['연결 테스트(모델 목록 조회)는 비용 없음']},
    'gemini': {'이름': 'Gemini (Google AI)', '용도': '상품명·검색 키워드·상세페이지 작성, 채팅 수정, CS 답변 (기본 AI)', 'service': 'shop-gemini',
               'keys': ['GEMINI_API_KEY'], 'labels': ['API 키'], '발급': 'aistudio.google.com → Get API key (카드 없이 무료 구간 사용 가능)',
               '비용': '무료 구간 있음 (한도 낮음) · 유료 전환 가능',
               '제한': ['무료 구간은 요청이 구글 제품 개선에 쓰일 수 있음 → CS 문의는 전화·이메일·주소·긴 번호를 지우고 보냄',
                        '무료 한도는 AI Studio에서 확인 (넘으면 429 오류 → 잠시 뒤 다시)', '이미지 생성은 아직 미구현']},
    'claude': {'이름': 'Claude (Anthropic)', '용도': '상품명·검색 키워드·상세페이지 작성, 채팅 수정, CS 답변 (선택)', 'service': 'shop-anthropic',
               'keys': ['ANTHROPIC_API_KEY'], 'labels': ['API 키 (sk-ant-로 시작)'], '발급': 'console.anthropic.com → API Keys (Billing에서 결제 등록 필요)',
               '비용': '유료 — 토큰 단위, 월 예산 한도 안에서만', '제한': ['claude.ai 구독과 별도 결제', '이미지 생성·수정은 못 함']},
    'chinaggook': {'이름': '차이나꾹 (도매꾹 1688상품관)', '용도': '1688 상품 검색·상세 수집·신청서 칸 채우기', 'service': '',
                   'keys': [], 'labels': [], '발급': '공개 API 없음 → 크롬 확장 "쇼핑몰 도우미" + 검색 주소 등록', '비용': '무료',
                   '제한': ['차이나꾹 주문·결제 상태 조회 API 없음 → 사장님 입력', '신청·결제는 사장님이 직접 (자동 제출 안 함)',
                            '배송지·통관부호·연락처 칸은 개인정보라 자동 입력 안 함']},
    'unipass': {'이름': '관세청 UNI-PASS (통관 조회)', '용도': '통관 번호(House B/L)로 통관 진행 상황 조회 (차이나꾹 통합 관리실)',
                'service': 'shop-unipass', 'keys': ['UNIPASS_CARGO_KEY'], 'labels': ['화물통관진행정보 인증키'],
                '발급': 'unipass.customs.go.kr → 서비스 안내 → OPEN API 사용 신청 → 화물통관진행정보', '비용': '무료',
                '제한': ['대행사가 알려 주는 House B/L 번호가 있어야 조회돼요', '처음 실제 조회 전까지는 "실사용 검증 필요"']},
    'domeggook': {'이름': '도매꾹 Open API', '용도': '도매꾹·도매매 상품 검색 (후보 분석)', 'service': 'shop-domeggook',
                  'keys': ['DOMEGGOOK_API_KEY'], 'labels': ['API 키 (aid)'], '발급': 'openapi.domeggook.com → API 키 발급', '비용': '무료',
                  '제한': ['상품 목록 API의 market은 도매꾹·도매매만 (1688상품관 검색은 이 API로 안 됨)']},
    'st11': {'이름': '11번가 Open API', '용도': '11번가 주문(결제완료) 조회 · 상품 등록', 'service': 'shop-11st',
             'keys': ['ST11_API_KEY'], 'labels': ['API KEY'], '발급': 'openapi.11st.co.kr → 셀러 로그인 → 서비스 등록/확인 → API KEY (호출 IP 등록)', '비용': '무료',
             '제한': ['주문 조회 주소는 사장님 키로 첫 확인 전', '상품 목록 API는 아직 연결 전']},
}

FIX = {  # 실패 원인 → 해결 방법
    401: '키가 틀렸거나 만료됐어요 → 키를 다시 복사해 저장하세요 (앞뒤 빈칸 주의).',
    403: '권한·허용 IP 문제예요 → 판매자센터에서 이 맥의 공인 IP를 허용 목록에 추가하세요.',
    404: '주소가 없어요 → 서비스 쪽 API가 바뀌었을 수 있어요. 기록을 캡처해 보내 주세요.',
    429: '호출이 너무 많거나 잔액 부족이에요 → 잠시 뒤 다시, 또는 결제·한도를 확인하세요.',
    'network': '인터넷 연결 또는 서비스 장애예요 → 잠시 뒤 다시 시도하세요.',
    'nokey': '키가 저장되지 않았어요 → 위 칸에 넣고 [키체인에 저장]을 누르세요.',
}


def mask(text, secrets):
    t = str(text)
    for s in secrets or []:
        if s and len(s) > 4:
            t = t.replace(s, s[:2] + '***')
    return t


def _result(ok, method, url, status, body, ms, secrets, fix=''):
    snippet = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
    return {'결과': '✅ 성공' if ok else '⛔ 실패', '요청': f'{method} {mask(url, secrets)}', 'HTTP': status,
            '응답(일부)': mask(snippet[:500], secrets), '걸린 시간(ms)': ms, '해결 방법': '' if ok else (fix or FIX.get(status, '')),
            '시각': datetime.now().strftime('%Y-%m-%d %H:%M:%S')}


def http(method, url, secrets, session=None, **kw):
    session = session or requests
    t0 = time.time()
    try:
        r = getattr(session, method.lower())(url, timeout=20, **kw)
    except requests.RequestException as e:
        return None, _result(False, method, url, 'network', type(e).__name__, int((time.time() - t0) * 1000), secrets, FIX['network'])
    ms = int((time.time() - t0) * 1000)
    try:
        body = r.json()
    except ValueError:
        body = (r.text or '')[:300] if hasattr(r, 'text') else ''
    return r, _result(r.status_code == 200, method, url, r.status_code, body, ms, secrets)


# ------------------------------------------------------------- 서비스별 테스트 (조회만)

def test_openai(key, session=None, model='gpt-5.4-mini'):
    """실제 GPT 응답 받기 (아주 짧은 질문 1번 — 비용 1원 미만)."""
    body = {'model': model, 'messages': [{'role': 'user', 'content': "연결 테스트예요. '연결 성공'이라고만 답해 주세요."}],
            'max_completion_tokens': 20}
    r, res = http('POST', 'https://api.openai.com/v1/chat/completions', [key], session,
                  headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'}, data=json.dumps(body, ensure_ascii=False).encode('utf-8'))
    if r is not None and r.status_code == 200:
        try:
            ans = (r.json()['choices'][0]['message']['content'] or '').strip()
        except (KeyError, IndexError, TypeError, ValueError):
            ans = ''
        res['응답(일부)'] = f'GPT 답변: "{ans[:60]}" (모델 {model})'
        if not ans:
            res.update({'결과': '⛔ 실패', '해결 방법': 'GPT가 빈 답을 줬어요 → 모델 이름을 확인하세요 (🔑 GPT 연결 · 예산).'})
    elif r is not None and r.status_code in (400, 404):
        res['해결 방법'] = f'모델 이름({model})을 OpenAI가 모르거나 요청 형식 문제예요 → [🔑 GPT 연결 · 예산]에서 문구 모델 이름을 바꿔 보세요.'
    return res


def test_gemini(key, session=None, model='gemini-2.5-flash', _retried=False):
    """실제 Gemini 답변 받기 (짧은 질문 1번 — 무료 구간이면 비용 없음). 모델이 단종(404)이면 새 모델을 찾아 1번 다시."""
    body = {'contents': [{'role': 'user', 'parts': [{'text': "연결 테스트예요. '연결 성공'이라고만 답해 주세요."}]}]}
    r, res = http('POST', f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent', [key], session,
                  headers={'x-goog-api-key': key, 'Content-Type': 'application/json'}, data=json.dumps(body, ensure_ascii=False).encode('utf-8'))
    if r is not None and r.status_code == 200:
        try:
            ans = ''.join(p.get('text', '') for p in r.json()['candidates'][0]['content']['parts']).strip()
        except (KeyError, IndexError, TypeError, ValueError):
            ans = ''
        res['응답(일부)'] = f'Gemini 답변: "{ans[:60]}" (모델 {model})'
        if not ans:
            res.update({'결과': '⛔ 실패', '해결 방법': 'Gemini가 빈 답을 줬어요 → 모델 이름을 확인하세요.'})
    elif r is not None and r.status_code in (400, 403):
        res['해결 방법'] = 'API 키가 올바르지 않거나 권한이 없어요 → aistudio.google.com에서 키를 다시 복사하세요.'
    elif r is not None and r.status_code == 404:
        import gpt
        try:
            hint = (r.json().get('error') or {}).get('message', '')
        except (ValueError, AttributeError):
            hint = ''
        new = '' if _retried else gpt.gemini_pick_model(key, session, hint)
        if new and new != model:
            res2 = test_gemini(key, session, new, _retried=True)
            if res2['결과'].startswith('✅'):
                res2['자동 모델'] = new
                res2['응답(일부)'] = res2.get('응답(일부)', '') + f' · {model}은 종료돼서 {new}로 자동 변경'
            return res2
        res['해결 방법'] = f'모델 이름({model})을 찾을 수 없어요 → [AI 글쓰기 연결]에서 Gemini 모델 이름을 바꿔 보세요.'
    elif r is not None and r.status_code == 429:
        res['해결 방법'] = '무료 사용 한도를 넘었어요 → 잠시 뒤(또는 내일) 다시, 한도는 aistudio.google.com에서 확인.'
    return res


def test_claude(key, session=None, model='claude-haiku-5-5'):
    """실제 Claude 답변 받기 (짧은 질문 1번 — 비용 아주 적음)."""
    body = {'model': model, 'max_tokens': 20, 'messages': [{'role': 'user', 'content': "연결 테스트예요. '연결 성공'이라고만 답해 주세요."}]}
    r, res = http('POST', 'https://api.anthropic.com/v1/messages', [key], session,
                  headers={'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'},
                  data=json.dumps(body, ensure_ascii=False).encode('utf-8'))
    if r is not None and r.status_code == 200:
        try:
            ans = ''.join(c.get('text', '') for c in r.json()['content'] if c.get('type') == 'text').strip()
        except (KeyError, TypeError, ValueError):
            ans = ''
        res['응답(일부)'] = f'Claude 답변: "{ans[:60]}" (모델 {model})'
        if not ans:
            res.update({'결과': '⛔ 실패', '해결 방법': 'Claude가 빈 답을 줬어요 → 모델 이름을 확인하세요.'})
    elif r is not None and r.status_code == 400:
        res['해결 방법'] = '요청 또는 결제 문제예요 → console.anthropic.com Billing에 크레딧이 있는지, 모델 이름이 맞는지 확인하세요.'
    elif r is not None and r.status_code == 404:
        res['해결 방법'] = f'모델 이름({model})을 찾을 수 없어요 → [AI 글쓰기 연결]에서 Claude 모델 이름을 바꿔 보세요.'
    return res


def test_coupang(creds, session=None):
    """실제 내 판매 상품 조회 (WING HMAC 인증)."""
    import coupang_api as cp
    t0 = time.time()
    url = cp.BASE + cp.SELLER_PRODUCTS_PATH + '?vendorId=' + creds[2] + '&maxPerPage=5'
    try:
        rows = cp.list_my_products(creds, 5, session)
        names = ', '.join(str(r.get('상품명', ''))[:20] for r in rows[:5]) or '등록된 상품 없음'
        res = _result(True, 'GET', url, 200, f'내 상품 {len(rows)}개 조회: {names}', int((time.time() - t0) * 1000), list(creds[:2]))
        res['상품'] = rows[:5]
        return res
    except cp.CoupangAPIError as e:
        msg = str(e)
        code = next((c for c in (401, 403, 404, 429) if str(c) in msg), 'network' if '네트워크' in msg else 'error')
        return _result(False, 'GET', url, code, msg, int((time.time() - t0) * 1000), list(creds[:2]),
                       FIX.get(code, '키 3개와 업체코드를 확인하고, WING 허용 IP에 이 맥의 공인 IP가 있는지 보세요.'))


RG_INVENTORY = '/v2/providers/rg_open_api/apis/api/v1/vendors/{vendor}/rg/inventory/summaries'
RG_ORDERS = '/v2/providers/rg_open_api/apis/api/v1/vendors/{vendor}/rg/orders'


def coupang_get(creds, path, params=None, session=None):
    import coupang_api as cp
    from urllib.parse import urlencode
    q = urlencode(params or {})
    hdr = {'Authorization': cp.authorization('GET', path, q, creds[0], creds[1]), 'Content-Type': 'application/json;charset=UTF-8'}
    return http('GET', cp.BASE + path + ('?' + q if q else ''), list(creds[:2]), session, headers=hdr)


def test_rocketgrowth(creds, session=None):
    r, res = coupang_get(creds, RG_INVENTORY.format(vendor=creds[2]), None, session)
    if r is not None and r.status_code == 200:
        d = r.json() or {}
        res['응답(일부)'] = f"로켓창고 재고 조회 성공 — SKU {len(d.get('data') or [])}개"
    elif r is not None and r.status_code in (401, 403):
        res['해결 방법'] = '쿠팡 키·허용 IP 확인. 로켓그로스를 쓰지 않는 계정이면 권한이 없을 수 있어요.'
    return res


def rg_inventory(creds, session=None):
    """로켓창고 재고 요약 (공식 API). 반환 [{'옵션ID','SKU','주문 가능 수량','판매 수량(최근)'}], 결과기록."""
    r, res = coupang_get(creds, RG_INVENTORY.format(vendor=creds[2]), None, session)
    out = []
    if r is not None and r.status_code == 200:
        for it in (r.json() or {}).get('data') or []:
            det = it.get('inventoryDetails') or {}
            sales = it.get('salesCountMap') or {}
            out.append({'옵션ID(vendorItemId)': str(it.get('vendorItemId') or ''), 'SKU': it.get('externalSkuId') or '',
                        '주문 가능 수량': det.get('totalOrderableQuantity') if isinstance(det, dict) else None,
                        '판매 수량(최근)': json.dumps(sales, ensure_ascii=False)[:80] if sales else ''})
    return out, res


def rg_orders(creds, date_from, date_to, session=None):
    """로켓그로스 주문 목록 (공식 API). 날짜 파라미터 형식은 첫 실사용에서 확인 필요."""
    r, res = coupang_get(creds, RG_ORDERS.format(vendor=creds[2]),
                         {'paidDateFrom': date_from.replace('-', ''), 'paidDateTo': date_to.replace('-', '')}, session)
    out = []
    if r is not None and r.status_code == 200:
        for o in (r.json() or {}).get('data') or []:
            for it in o.get('orderItems') or []:
                out.append({'주문번호': str(o.get('orderId') or ''), '결제일': str(o.get('paidAt') or '')[:16],
                            '상품명': it.get('productName', ''), '옵션ID': str(it.get('vendorItemId') or ''),
                            '수량': it.get('salesQuantity'), '금액': it.get('salesPrice') or it.get('unitSalesPrice')})
    return out, res


def test_naver_ad(creds, session=None):
    import naver_ad as nad
    t0 = time.time()
    try:
        rows = nad.keyword_stats(['요가복'], creds, session=session) if session else nad.keyword_stats(['요가복'], creds)
        return _result(True, 'GET', nad.BASE + nad.PATH + '?hintKeywords=요가복', 200, f'연관 키워드 {len(rows)}개', int((time.time() - t0) * 1000), list(creds))
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        code = 401 if '401' in msg else 403 if '403' in msg else 'network' if '네트워크' in msg else 'error'
        return _result(False, 'GET', nad.BASE + nad.PATH, code, msg, int((time.time() - t0) * 1000), list(creds),
                       FIX.get(code, '키 3개가 모두 맞는지, CUSTOMER_ID는 숫자인지 확인하세요.'))


def test_domeggook(key, session=None):
    r, res = http('GET', 'https://domeggook.com/ssl/api/', [key], session,
                  params={'ver': '4.1', 'mode': 'getItemList', 'aid': key, 'market': 'dome', 'om': 'json', 'kw': '요가복', 'sz': 1})
    if r is not None and r.status_code == 200:
        d = r.json() if isinstance(r.json(), dict) else {}
        if 'errors' in json.dumps(d) or 'error' in d:
            res.update({'결과': '⛔ 실패', '해결 방법': '도매꾹 API 키(aid)를 확인하세요.'})
        else:
            res['응답(일부)'] = '상품 목록 조회 성공'
    return res


def smartstore_token(cid, secret, session=None, hasher=None, now_ms=None):
    """네이버 커머스API 토큰: client_secret_sign = base64(bcrypt(client_id + '_' + timestamp, client_secret))."""
    ts = str(now_ms or int(time.time() * 1000))
    if hasher is None:
        try:
            import bcrypt
        except ImportError:
            return None, _result(False, 'POST', 'https://api.commerce.naver.com/external/v1/oauth2/token', 'nolib', 'bcrypt 모듈 없음', 0, [secret],
                                 '설치 스크립트를 다시 실행하세요 (bcrypt 자동 설치).')
        hasher = lambda pw, salt: bcrypt.hashpw(pw.encode('utf-8'), salt.encode('utf-8'))  # noqa: E731
    sign = base64.b64encode(hasher(f'{cid}_{ts}', secret)).decode('utf-8')
    r, res = http('POST', 'https://api.commerce.naver.com/external/v1/oauth2/token', [secret, sign, cid], session,
                  data={'client_id': cid, 'timestamp': ts, 'client_secret_sign': sign, 'grant_type': 'client_credentials', 'type': 'SELF'})
    tok = (r.json() or {}).get('access_token') if r is not None and r.status_code == 200 else None
    if r is not None and r.status_code == 200:
        res['응답(일부)'] = '토큰 발급 성공 (만료 ' + str((r.json() or {}).get('expires_in', '?')) + '초)'
    return tok, res


def smartstore_orders(token, hours=24, session=None):
    """최근 변경된 주문 (상품주문 상태 변경 목록)."""
    from datetime import timedelta
    frm = (datetime.now().astimezone() - timedelta(hours=min(hours, 24))).isoformat(timespec='milliseconds')
    r, res = http('GET', 'https://api.commerce.naver.com/external/v1/pay-order/seller/product-orders/last-changed-statuses', [token], session,
                  headers={'Authorization': f'Bearer {token}'}, params={'lastChangedFrom': frm})
    out = []
    if r is not None and r.status_code == 200:
        for x in ((r.json() or {}).get('data') or {}).get('lastChangeStatuses') or []:
            out.append({'상품주문번호': x.get('productOrderId'), '상태': x.get('productOrderStatus'), '변경': x.get('lastChangedType'),
                        '변경 시각': str(x.get('lastChangedDate', ''))[:16]})
    return out, res


# ------------------------------------------------------------- 기록

def load(path):
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    except (ValueError, OSError):
        return {}


def record(path, sid, res):
    d = load(path)
    d[sid] = res
    hist = d.setdefault('_history', [])
    hist.append(dict(res, 서비스=sid))
    d['_history'] = hist[-100:]
    Path(path).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')


def keys_saved(sid):
    s = SERVICES[sid]
    if not s['keys']:
        return None
    return all(keystore.get(s['service'], k) for k in s['keys'])


def state(sid, saved, last, extra_ok=None):
    """연결 상태 한 줄: 🔴 미연결 / 🟡 저장됨·테스트 전 / 🟢 연결됨 / ⛔ 테스트 실패 / ⚪ API 없음(대안 방식)."""
    if extra_ok is not None:
        return ('🟢 연결됨 (대안 방식)' if extra_ok else '🔴 준비 안 됨'), ''
    if not saved:
        return '🔴 미연결', '키를 저장하세요'
    if not last:
        return '🟡 저장됨 · 테스트 전', '[연결 테스트]를 누르세요'
    if last['결과'].startswith('✅'):
        return '🟢 연결됨', f"마지막 테스트 {last['시각']}"
    return '⛔ 테스트 실패', last.get('해결 방법', '')
