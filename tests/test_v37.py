"""v37: 연결 통로(bridge)가 꺼져 있으면 프로그램이 다시 켬."""
import os, socket, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_bridge_starts_and_answers_ping(tmp_path):
    s = socket.socket(); busy = s.connect_ex(('127.0.0.1', 8502)) == 0; s.close()
    if busy:
        import pytest; pytest.skip('8502 사용 중')
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, 'bridge.py'), '8502', str(tmp_path)])
    try:
        import requests
        for _ in range(20):
            time.sleep(0.2)
            try:
                if requests.get('http://127.0.0.1:8502/ping', timeout=1).json().get('app') == 'shop':
                    break
            except requests.RequestException:
                pass
        else:
            raise AssertionError('bridge가 응답 안 함')
    finally:
        p.terminate()


def test_app_has_bridge_repair():
    src = open(os.path.join(ROOT, 'app.py'), encoding='utf-8').read()
    assert 'def ensure_bridge' in src and '🔧 연결 통로 다시 켜기' in src and "ensure_bridge()   # 꺼져 있으면" in src


def test_conn_test_uses_get_not_post():
    src = open(os.path.join(ROOT, 'app.py'), encoding='utf-8').read()
    assert "conn.http('POST', 'http://127.0.0.1:8502/ping'" not in src
    import bridge   # POST는 확장만 → 프로그램 점검은 GET
    assert 'do_GET' in open(os.path.join(ROOT, 'bridge.py'), encoding='utf-8').read()


def test_bridge_config_gives_form_url(tmp_path):
    import json, socket, requests
    s = socket.socket(); busy = s.connect_ex(('127.0.0.1', 8502)) == 0; s.close()
    if busy:
        import pytest; pytest.skip('8502 사용 중')
    (tmp_path / 'settings.json').write_text(json.dumps({'chinaggook_form_url': 'https://domeggook.com/x/write.php'}), encoding='utf-8')
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, 'bridge.py'), '8502', str(tmp_path)])
    try:
        for _ in range(25):
            time.sleep(0.2)
            try:
                c = requests.get('http://127.0.0.1:8502/config', timeout=1).json()
                break
            except requests.RequestException:
                pass
        assert c['chinaggook_form_url'] == 'https://domeggook.com/x/write.php'
    finally:
        p.terminate()


def test_extension_runs_on_real_domeggook_domain():
    import json
    m = json.load(open(os.path.join(ROOT, 'chrome_extension', 'manifest.json'), encoding='utf-8'))
    first = m['content_scripts'][0]['matches']
    assert 'https://domeggook.com/*' in first and 'https://*.domeggook.com/*' in first
    src = open(os.path.join(ROOT, 'app.py'), encoding='utf-8').read()
    assert '1688.domeggook.com/#sd-queue' not in src


class _R:
    def __init__(self, code, d):
        self.status_code, self._d = code, d
        self.text = str(d)
    def json(self):
        return self._d


def test_gemini_retired_model_switches_automatically():
    import gpt
    calls = []
    class S:
        def post(self, url, **k):
            calls.append(url)
            if 'gemini-2.5-flash:' in url:
                return _R(404, {'error': {'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.8-flash for the latest features.'}})
            return _R(200, {'candidates': [{'content': {'parts': [{'text': '{"ok": 1}'}]}}], 'usageMetadata': {}})
    gpt.PICKED.clear()
    assert gpt.chat_json([{'role': 'user', 'content': 'x'}], 'K', 'gemini-2.5-flash', S(), 'gemini') == {'ok': 1}
    assert 'gemini-3.8-flash:' in calls[-1] and gpt.PICKED['gemini'] == 'gemini-3.8-flash'


def test_gemini_pick_from_model_list():
    import gpt
    class S:
        def get(self, url, **k):
            return _R(200, {'models': [{'name': 'models/gemini-3.1-flash', 'supportedGenerationMethods': ['generateContent']},
                                       {'name': 'models/gemini-3.8-flash-lite', 'supportedGenerationMethods': ['generateContent']},
                                       {'name': 'models/gemini-3.5-flash', 'supportedGenerationMethods': ['generateContent']},
                                       {'name': 'models/gemini-4.0-flash-preview', 'supportedGenerationMethods': ['generateContent']},
                                       {'name': 'models/text-embedding-9', 'supportedGenerationMethods': ['embedContent']}]})
    assert gpt.gemini_pick_model('K', S(), 'no hint') == 'gemini-3.5-flash'


def test_conn_test_gemini_auto_model():
    import conn
    class S:
        def request(self, method, url, **k):
            if 'gemini-2.5-flash:' in url:
                return _R(404, {'error': {'message': 'use models/gemini-3.8-flash instead'}})
            return _R(200, {'candidates': [{'content': {'parts': [{'text': '연결 성공'}]}}]})
        post = lambda self, url, **k: self.request('POST', url, **k)
    res = conn.test_gemini('K', S())
    assert res['결과'].startswith('✅') and res['자동 모델'] == 'gemini-3.8-flash' and '연결 성공' in res['응답(일부)']
