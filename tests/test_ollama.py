"""v121 내 PC 무료 AI(Ollama) 연결 시험 — 실제 Ollama 없이 가짜 응답으로 확인."""
import json

import pytest

from shop2 import agent as ag
from shop2 import db


class R:
    def __init__(self, j, code=200):
        self._j, self.status_code, self.text = j, code, json.dumps(j, ensure_ascii=False)

    def json(self):
        return self._j


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setitem(ag.STORE, 'path', str(tmp_path / 'chats.json'))
    monkeypatch.setitem(ag.OLLAMA, '_seen', (0.0, None))
    c = db.connect(tmp_path / 't.sqlite3')
    db.set_setting(c, 'agent', {'provider': 'ollama', 'ollama_model': 'qwen3:8b'})
    sent = []
    monkeypatch.setitem(ag.GET, 'fn', lambda url, **k: R({'models': [{'name': 'qwen3:8b'}]}))
    return c, sent, monkeypatch


def test_provider_listed_and_key_follows_server(env, monkeypatch):
    assert 'ollama' in ag.PROVIDERS and 'ollama' in ag.CALLERS
    assert ag._key('ollama') == 'ollama'
    monkeypatch.setitem(ag.OLLAMA, '_seen', (0.0, None))

    def down(url, **k):
        raise ConnectionError('꺼짐')
    monkeypatch.setitem(ag.GET, 'fn', down)
    assert ag._key('ollama') == ''


def test_call_ollama_body_and_tool_parsing(env):
    c, sent, mp = env

    def post(url, json=None, headers=None, timeout=None):
        sent.append((url, json))
        return R({'message': {'role': 'assistant', 'content': '<think>생각</think>확인할게요',
                              'tool_calls': [{'function': {'name': 'list_candidates', 'arguments': {'limit': 3}}},
                                             {'function': {'name': 'get_product', 'arguments': '{"product_id": 7}'}}]}})
    mp.setitem(ag.POST, 'fn', post)
    msgs = [{'role': 'user', 'content': '후보 보여줘'},
            {'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'a1', 'name': 'list_candidates', 'args': {}}]},
            {'role': 'tool', 'tool_call_id': 'a1', 'name': 'list_candidates', 'content': '{"ok": true}', 'image': 'QUJD'}]
    out = ag.call_ollama('ollama', 'qwen3:8b', '시스템', msgs, [{'name': 'list_candidates', 'description': 'd', 'parameters': {'type': 'object'}}])
    url, body = sent[-1]
    assert url.endswith('/api/chat') and body['stream'] is False and body['options']['num_ctx'] >= 4096
    assert body['think'] is False                                     # qwen3 는 긴 생각 끄기
    assert not any('images' in m for m in body['messages'])           # 글자 전용 모델엔 사진을 안 보냄
    assert body['messages'][2]['tool_calls'][0]['function']['arguments'] == {}
    assert body['messages'][3] == {'role': 'tool', 'tool_name': 'list_candidates', 'content': '{"ok": true}'}
    assert out['text'] == '확인할게요'                                   # <think> 지움
    assert [x['name'] for x in out['calls']] == ['list_candidates', 'get_product']
    assert out['calls'][1]['args'] == {'product_id': 7} and all(x['id'] for x in out['calls'])


def test_vision_model_gets_images(env):
    c, sent, mp = env
    mp.setitem(ag.POST, 'fn', lambda url, json=None, **k: sent.append(json) or R({'message': {'content': 'ok'}}))
    msgs = [{'role': 'user', 'content': '봐'}, {'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'a', 'name': 'x', 'args': {}}]},
            {'role': 'tool', 'tool_call_id': 'a', 'name': 'x', 'content': '{}', 'image': 'QUJD'}]
    ag.call_ollama('ollama', 'qwen2.5vl:7b', 's', msgs, [])
    assert sent[-1]['messages'][-1]['images'] == ['QUJD'] and 'think' not in sent[-1]


def test_run_uses_only_program_tools_by_default(env):
    c, sent, mp = env
    mp.setitem(ag.POST, 'fn', lambda url, json=None, **k: sent.append(json) or R({'message': {'content': '안녕하세요, 무엇을 할까요?'}}))
    ch = ag.new_chat()
    ev = list(ag.run(c, ch['id'], '안녕'))
    assert ('text', {'text': '안녕하세요, 무엇을 할까요?'}) in ev
    names = [t['function']['name'] for t in sent[-1]['tools']]
    assert names and not any(n.startswith(('browser_', 'pc_', 'cloud_')) for n in names)
    assert '무료 AI 모드' in sent[-1]['messages'][0]['content']
    s = db.get_setting(c, 'agent', {})
    db.set_setting(c, 'agent', dict(s, ollama_screen=True))
    list(ag.run(c, ch['id'], '크롬도'))
    assert any(t['function']['name'].startswith('browser_') for t in sent[-1]['tools'])


def test_run_explains_missing_model_and_server(env):
    c, sent, mp = env
    db.set_setting(c, 'agent', {'provider': 'ollama', 'ollama_model': 'qwen3:14b'})
    ch = ag.new_chat()
    err = [d for k, d in ag.run(c, ch['id'], '안녕') if k == 'error']
    assert err and 'ollama pull qwen3:14b' in err[0]['error'] and 'qwen3:8b' in err[0]['error']

    def down(url, **k):
        raise ConnectionError('꺼짐')
    mp.setitem(ag.GET, 'fn', down)
    mp.setitem(ag.OLLAMA, '_seen', (0.0, None))
    err = [d for k, d in ag.run(c, ch['id'], '안녕') if k == 'error']
    assert err and '무료AI_설치.bat' in err[0]['error']
