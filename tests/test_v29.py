"""v29: 자동 연결 센터 (실제 API 호출 형식 · 응답 · 실패 해결) · 단계 기록 · 예전 작업 변환."""
import base64, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import conn, autopilot as ap


class R:
    def __init__(self, code, data):
        self.status_code, self._d = code, data
        self.text = json.dumps(data)

    def json(self):
        return self._d


class S:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def get(self, url, **k):
        self.calls.append(('GET', url, k)); return self.resp

    def post(self, url, **k):
        self.calls.append(('POST', url, k)); return self.resp


def test_openai_gemini_tests_call_official_endpoints_and_mask_keys():
    s = S(R(200, {'choices': [{'message': {'content': '연결 성공'}}]}))
    r = conn.test_openai('sk-secret-123', s, model='gpt-x')
    assert r['결과'] == '✅ 성공' and '연결 성공' in r['응답(일부)'] and s.calls[0][1] == 'https://api.openai.com/v1/chat/completions'
    body = json.loads(s.calls[0][2]['data'].decode('utf-8'))
    assert body['model'] == 'gpt-x' and body['max_completion_tokens'] == 20
    empty = conn.test_openai('sk-secret-123', S(R(200, {'choices': [{'message': {'content': ''}}]})))
    assert empty['결과'] == '⛔ 실패'                                          # 빈 답이면 성공이라 하지 않음
    nf = conn.test_openai('sk-secret-123', S(R(404, {'error': {'message': 'model not found'}})), model='bad')
    assert '모델 이름' in nf['해결 방법']
    bad = conn.test_openai('sk-secret-123', S(R(401, {'error': {'message': 'Incorrect API key sk-secret-123'}})))
    assert bad['결과'] == '⛔ 실패' and 'sk-secret-123' not in bad['응답(일부)'] and '키가 틀렸' in bad['해결 방법']
    g = S(R(200, {'candidates': [{'content': {'parts': [{'text': '연결 성공'}]}}]}))
    rg_ = conn.test_gemini('AIzaKEY', g, model='gemini-x')
    assert rg_['결과'] == '✅ 성공' and '연결 성공' in rg_['응답(일부)'] and g.calls[0][2]['headers']['x-goog-api-key'] == 'AIzaKEY'
    assert g.calls[0][1].endswith('/models/gemini-x:generateContent')
    assert '무료 사용 한도' in conn.test_gemini('k', S(R(429, {'error': {'message': 'quota'}})))['해결 방법']
    c = S(R(200, {'content': [{'type': 'text', 'text': '연결 성공'}]}))
    rc_ = conn.test_claude('sk-ant-x', c, model='claude-x')
    assert rc_['결과'] == '✅ 성공' and c.calls[0][1] == 'https://api.anthropic.com/v1/messages' and c.calls[0][2]['headers']['anthropic-version'] == '2023-06-01'


def test_rocketgrowth_inventory_and_orders_paths():
    s = S(R(200, {'data': [{'vendorItemId': 77, 'externalSkuId': 'SKU1', 'inventoryDetails': {'totalOrderableQuantity': 12}, 'salesCountMap': {'SALES_COUNT_LAST_THIRTY_DAYS': 3}}]}))
    rows, res = conn.rg_inventory(('AK', 'SK', 'A1'), s)
    assert res['결과'] == '✅ 성공' and rows[0]['주문 가능 수량'] == 12 and '/rg/inventory/summaries' in s.calls[0][1]
    assert s.calls[0][2]['headers']['Authorization'].startswith('CEA ') and 'SK' not in res['요청']
    s2 = S(R(200, {'data': [{'orderId': 1, 'paidAt': '2026-11-12T10:00', 'orderItems': [{'productName': 'p', 'vendorItemId': 77, 'salesQuantity': 2, 'salesPrice': 19900}]}]}))
    rows2, _ = conn.rg_orders(('AK', 'SK', 'A1'), '2026-11-06', '2026-11-12', s2)
    assert rows2[0]['수량'] == 2 and '/rg/orders' in s2.calls[0][1] and 'paidDateFrom=20261106' in s2.calls[0][1]
    t = conn.test_rocketgrowth(('AK', 'SK', 'A1'), S(R(403, {'message': 'no'})))
    assert t['결과'] == '⛔ 실패' and '허용 IP' in t['해결 방법']


def test_smartstore_token_sign_and_orders():
    s = S(R(200, {'access_token': 'TOK', 'expires_in': 10800}))
    tok, res = conn.smartstore_token('cid', 'secret', s, hasher=lambda pw, salt: (pw + '|' + salt).encode(), now_ms=1700000000000)
    sent = s.calls[0][2]['data']
    assert tok == 'TOK' and sent['grant_type'] == 'client_credentials' and sent['type'] == 'SELF'
    assert base64.b64decode(sent['client_secret_sign']).decode() == 'cid_1700000000000|secret'
    s2 = S(R(200, {'data': {'lastChangeStatuses': [{'productOrderId': '9', 'productOrderStatus': 'PAYED', 'lastChangedType': 'PAYED', 'lastChangedDate': '2026-11-13T01:00:00'}]}}))
    rows, res2 = conn.smartstore_orders('TOK', 24, s2)
    assert rows[0]['상태'] == 'PAYED' and 'last-changed-statuses' in s2.calls[0][1]


def test_state_and_record(tmp_path):
    assert conn.state('openai', False, None)[0] == '🔴 미연결'
    assert conn.state('openai', True, None)[0].startswith('🟡')
    p = tmp_path / 't.json'
    conn.record(p, 'openai', {'결과': '✅ 성공', '시각': 'x'})
    assert conn.state('openai', True, conn.load(p)['openai'])[0] == '🟢 연결됨' and len(conn.load(p)['_history']) == 1
    assert conn.state('openai', True, {'결과': '⛔ 실패', '해결 방법': 'h'}) == ('⛔ 테스트 실패', 'h')
    assert all('제한' in v and '발급' in v for v in conn.SERVICES.values())


def test_old_jobs_are_converted(tmp_path):
    p = tmp_path / 'j.json'
    p.write_text(json.dumps({'J1': {'id': 'J1', '만든 시각': 'x', '키워드': 'k', '주소': 'u', '목록 정보': {},
                                    'steps': {'collect': {'상태': '✅ 완료'}, 'upload': {'상태': '👆 확인 필요'}, 'perf': {'상태': '○ 대기'}}}}), encoding='utf-8')
    j = ap.load(p)['J1']
    assert j['steps']['collect']['상태'] == ap.DONE and j['steps']['upload']['상태'] == ap.NEED and j['steps']['status']['상태'] == ap.TODO
    assert 'perf' not in j['steps'] and j['steps']['margin']['상태'] == ap.TODO and j['기록'] == []
