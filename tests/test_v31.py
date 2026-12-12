"""v31: 글 쓰는 AI 고르기 (Gemini·GPT·Claude) · 실제 토큰 기록 · 무료 구간 개인정보 지우기 · 확장 대행신청 → 발주 장부."""
import json, os, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gpt, bridge, orders_cg

PLAN = {'쿠팡상품명': 'A', '컨셉': 'c', '타깃': 't', '검색키워드': ['k'], '핵심특징': ['f'], '헤드카피': 'h', '서브카피': 's',
        '특징설명': [], '사용추천': [], '확인필요': []}


class R:
    def __init__(self, code, data):
        self.status_code, self._d = code, data

    def json(self):
        return self._d


class S:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def post(self, url, **k):
        self.calls.append((url, k)); return self.resp


def test_gemini_request_shape_json_and_usage(tmp_path):
    s = S(R(200, {'candidates': [{'content': {'parts': [{'text': json.dumps(PLAN, ensure_ascii=False)}]}}],
                  'usageMetadata': {'promptTokenCount': 1200, 'candidatesTokenCount': 800}}))
    plan = gpt.make_plan({'상품명': 'x'}, {'키워드': 'k'}, 'AIza', 'gemini-x', session=s, provider='gemini')
    url, k = s.calls[0]
    body = json.loads(k['data'].decode('utf-8'))
    assert url.endswith('/models/gemini-x:generateContent') and k['headers']['x-goog-api-key'] == 'AIza'
    assert body['generationConfig']['responseMimeType'] == 'application/json' and '지어내지' in body['systemInstruction']['parts'][0]['text']
    assert plan['쿠팡상품명'] == 'A' and gpt.LAST_USAGE['입력 토큰'] == 1200
    gpt.record_usage(tmp_path / 'u.json', 0)
    gpt.record_usage(tmp_path / 'u.json', 0)
    u = gpt.usage_rows(tmp_path / 'u.json')[0]
    assert u['호출 수'] == 2 and u['입력 토큰'] == 2400 and u['예상 비용(원)'] == 0 and u['AI'].startswith('Gemini')


def test_claude_request_shape_and_fenced_json():
    txt = '```json\n' + json.dumps({'답변': '수정했어요', '기획': PLAN}, ensure_ascii=False) + '\n```'
    s = S(R(200, {'content': [{'type': 'text', 'text': txt}], 'usage': {'input_tokens': 900, 'output_tokens': 400}}))
    r = gpt.chat_edit(PLAN, {}, [{'role': 'assistant', 'content': '이전'}], '짧게', 'sk-ant', 'claude-x', session=s, provider='claude')
    url, k = s.calls[0]
    body = json.loads(k['data'].decode('utf-8'))
    assert url == 'https://api.anthropic.com/v1/messages' and k['headers']['x-api-key'] == 'sk-ant' and body['model'] == 'claude-x'
    assert all(m['role'] in ('user', 'assistant') for m in body['messages']) and 'JSON' in body['system']
    assert r['답변'] == '수정했어요' and gpt.LAST_USAGE['출력 토큰'] == 400


def test_errors_are_explained_and_keys_hidden():
    with pytest.raises(gpt.GPTError) as e:
        gpt.chat_json([{'role': 'user', 'content': 'x'}], 'AIzaSECRET', 'm', S(R(429, {'error': {'message': 'quota AIzaSECRET'}})), 'gemini')
    assert '무료 사용 한도' in str(e.value) and 'AIzaSECRET' not in str(e.value)
    with pytest.raises(gpt.GPTError):
        gpt.chat_json([{'role': 'user', 'content': 'x'}], 'k', 'm', S(R(200, {'candidates': []})), 'gemini')   # 빈 답(안전 필터)


def test_redact_personal_info():
    t = gpt.redact('010-1234-5678로 연락주세요 a@b.com 주문 20261113123456 서울시 강남구 테헤란로 123 XL 있나요')
    assert '010' not in t and '@' not in t and '2026111312' not in t and '테헤란로' not in t and 'XL 있나요' in t


def test_extension_order_goes_to_ledger_with_duplicate_warning(tmp_path):
    d = {'page': 'https://1688.domeggook.com/goods/view?no=1#x', 'url': 'https://detail.1688.com/offer/1.html', 'title': '요가복',
         'option': '블랙 XL', 'qty': 10, 'price': 30}
    code, r = bridge.handle('/order', d, tmp_path)
    assert code == 200 and r['ok'] and '발주 장부 기록' in r['message']
    o = orders_cg.load(tmp_path / 'chinaggook_orders.json')[0]
    assert o['상품 주소'] == 'https://1688.domeggook.com/goods/view?no=1' and o['1688 원본'].endswith('1.html') and o['수량'] == 10
    code, r2 = bridge.handle('/order', d, tmp_path)
    assert not r2['ok'] and '이미 진행 중' in r2['message'] and len(orders_cg.load(tmp_path / 'chinaggook_orders.json')) == 1
    assert bridge.handle('/order', {'title': 'x'}, tmp_path)[0] == 400
