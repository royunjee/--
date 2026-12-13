"""✨ Gemini 상세페이지 엔진 시험 — 진짜 Gemini 대신 흉내(무료). 승인 없이는 유료 호출이 안 나가는지, 전체 흐름, 규격 출력."""
import base64
import io
import json
import shutil
import time
from types import SimpleNamespace

import pytest
import requests
from PIL import Image

from test_shop2 import server  # noqa: F401 — 같은 실제 서버 띄우기

PLAN = {'analysis': {'keyword': '요가복 세트', 'target': '편한 운동복을 찾는 40~50대 여성', 'selling_points': ['상하의 세트 구성', '최고의 신축성 1위'],
                     'tone': '깨끗한 화이트', 'colors': ['네이비'], 'product_name': '여성 요가복 상하의 세트', 'cautions': ['소재 혼용률 확인 필요']},
        'design': {'accent': '#335577', 'bg': '#ffffff', 'text': '#111111'},
        'sections': [{'type': 'hero', 'title': '편안한 하루의 시작', 'body': '상하의 세트로 바로 입어요', 'image': {'mode': 'generate', 'ref': 0, 'prompt': 'bright studio'}},
                     {'type': 'point', 'title': '최저가 신축성', 'body': '움직임이 편한 핏', 'image': {'mode': 'generate', 'ref': 0, 'prompt': 'yoga room'}},
                     {'type': 'detail', 'title': '디테일', 'body': '봉제선', 'image': {'mode': 'original', 'ref': 1}},
                     {'type': 'spec', 'title': '상품 정보', 'body': '', 'rows': [['구성', '상의+하의'], ['색상', '네이비']]},
                     {'type': 'notice', 'title': '안내', 'body': '모니터에 따라 색이 다를 수 있어요'}]}


def _jpg(color, size=(400, 400)):
    im = Image.new('RGB', size, (245, 245, 245))
    im.paste(Image.new('RGB', (size[0] // 2, size[1] // 2), color), (size[0] // 4, size[1] // 4))
    b = io.BytesIO()
    im.save(b, 'JPEG')
    return b.getvalue()


class FakeGemini:
    def __init__(self):
        self.calls = []
        self.img_color = (30, 40, 90)

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append(('get', url))
        return SimpleNamespace(status_code=200, json=lambda: {'models': [
            {'name': 'models/gemini-2.5-flash', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/gemini-3.1-pro', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/gemini-3.1-pro-image-preview', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/gemini-2.5-flash-image', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/text-embedding-004', 'supportedGenerationMethods': ['embedContent']},
            {'name': 'models/gemini-2.5-flash-preview-tts', 'supportedGenerationMethods': ['generateContent']}]}, text='')

    def post(self, url, json=None, headers=None, timeout=None):
        assert headers['x-goog-api-key'] == 'test-key'
        gen = (json or {}).get('generationConfig') or {}
        prompt = json['contents'][0]['parts'][0]['text']
        self.calls.append(('post', url, 'image' if 'IMAGE' in (gen.get('responseModalities') or []) else 'text'))
        if 'IMAGE' in (gen.get('responseModalities') or []):
            assert '원본 보존 규칙' in prompt and any('inlineData' in p for p in json['contents'][0]['parts'])
            parts = [{'text': 'ok'}, {'inlineData': {'mimeType': 'image/jpeg', 'data': base64.b64encode(_jpg(self.img_color)).decode()}}]
        elif '수정 도우미' in prompt:
            cur = __import__('json').loads(prompt.split('[현재 기획]\n', 1)[1].split('\n\n[사장님 요청]', 1)[0])
            cur['sections'][0]['title'] = '더 고급스러운 시작'
            parts = [{'text': __import__('json').dumps({'reply': '메인 문구를 바꿨어요', 'sections': cur['sections'], 'regen': [1]}, ensure_ascii=False)}]
        else:
            parts = [{'text': __import__('json').dumps(PLAN, ensure_ascii=False)}]
        return SimpleNamespace(status_code=200, json=lambda: {'candidates': [{'content': {'parts': parts}}]}, text='')


def _wait(url, pid):
    for _ in range(100):
        j = requests.get(f'{url}/gdetail/api/p/{pid}').json()
        if j['job'].get('state') != 'running':
            return j
        time.sleep(0.1)
    raise AssertionError('작업이 끝나지 않음')


def test_gdetail_flow(server, tmp_path, monkeypatch):  # noqa: F811
    url, web = server
    monkeypatch.setenv('SHOP2_GDETAIL_DIR', str(tmp_path / 'gd'))
    fake = FakeGemini()
    monkeypatch.setattr(web.gd, 'requests', fake)
    monkeypatch.setitem(web.GEMINI, 'key', lambda: 'test-key')

    assert requests.get(url + '/gdetail').status_code == 200
    # 모델 목록: 이름 고정 없이 → 최신 순, 이미지/글 나눔, 임베딩·TTS 빠짐
    m = requests.get(url + '/gdetail/api/models').json()
    assert [r['name'] for r in m['text']] == ['gemini-3.1-pro', 'gemini-2.5-flash']
    assert [r['name'] for r in m['image']] == ['gemini-3.1-pro-image-preview', 'gemini-2.5-flash-image']
    assert m['suggest'] == {'text_model': 'gemini-3.1-pro', 'image_model': 'gemini-2.5-flash-image'}
    assert requests.post(url + '/gdetail/api/settings', json={'text_model': 'gemini-3.1-pro', 'image_model': 'gemini-2.5-flash-image'}).json()['ok']
    assert requests.post(url + '/gdetail/api/settings', json={'text_model': 'bad name/../x'}).status_code == 400

    r = requests.post(url + '/gdetail/new', data={'name': '요가복', 'memo': '상의+하의'}, allow_redirects=False,
                      files=[('photos', ('a.jpg', _jpg((30, 40, 90)), 'image/jpeg')), ('photos', ('b.jpg', _jpg((30, 40, 90)), 'image/jpeg')),
                             ('photos', ('x.txt', b'not image', 'text/plain'))])
    assert r.status_code == 303
    pid = r.headers['location'].split('/gdetail/p/')[1].split('?')[0]
    assert requests.get(url + r.headers['location']).status_code == 200
    proj = requests.get(f'{url}/gdetail/api/p/{pid}').json()['proj']
    assert len(proj['photos']) == 2

    # 승인 없이는 유료 호출 0번 — 예상 횟수만
    before = len([c for c in fake.calls if c[0] == 'post'])
    e = requests.post(f'{url}/gdetail/api/p/{pid}/run', json={'what': 'all'}).json()
    assert e['need_approval'] and e['estimate']['text'] == 1
    assert requests.post(f'{url}/gdetail/api/p/{pid}/run', json={'what': 'all', 'approve': 'yes'}).json()['need_approval']
    assert len([c for c in fake.calls if c[0] == 'post']) == before

    # 승인 → 기획 1회 + '생성' 섹션 이미지 2장 (백그라운드)
    assert requests.post(f'{url}/gdetail/api/p/{pid}/run', json={'what': 'all', 'approve': True}).json()['ok']
    j = _wait(url, pid)
    assert j['job']['state'] == 'done', j['job']
    proj = j['proj']
    kinds = [c[2] for c in fake.calls if c[0] == 'post']
    assert kinds == ['text', 'image', 'image']
    a = proj['analysis']
    assert '1위' not in json.dumps(a, ensure_ascii=False) and '최고' not in json.dumps(a, ensure_ascii=False)   # 금지 표현 자동 삭제
    assert '최저가' not in proj['sections'][1]['title']
    assert proj['sections'][0]['image']['file'] and proj['sections'][0]['image']['match'] >= 60   # 원본과 같은 색 → 높은 점수
    assert proj['sections'][2]['image']['mode'] == 'original'
    assert requests.get(f"{url}/gdetail/f/{pid}/gen/{proj['sections'][0]['image']['file']}").status_code == 200
    assert requests.get(f'{url}/gdetail/f/{pid}/gen/..%2Fproject.json').status_code == 404

    # 미리보기 (휴대폰 맞춤 CSS)
    pv = requests.get(f'{url}/gdetail/preview/{pid}?platform=naver').text
    assert '--w:860px' in pv and 'max-width:var(--w)' in pv and '요가복 세트' in pv and 'POINT 01' in pv

    # 직접 고치기 (무료)
    s = requests.post(f'{url}/gdetail/api/p/{pid}/section', json={'i': 3, 'title': '정보 1위', 'body': 'x'}).json()
    assert s['proj']['sections'][3]['title'] == '정보'
    s = requests.post(f'{url}/gdetail/api/p/{pid}/section', json={'i': 4, 'move': -1}).json()
    assert s['proj']['sections'][3]['type'] == 'notice'

    # 한 장만 다시 (색이 크게 바뀐 결과 → 경고 점수)
    fake.img_color = (220, 30, 30)
    assert requests.post(f'{url}/gdetail/api/p/{pid}/run', json={'what': 'image', 'i': 1}).json()['need_approval']
    assert requests.post(f'{url}/gdetail/api/p/{pid}/run', json={'what': 'image', 'i': 1, 'approve': True}).json()['ok']
    j = _wait(url, pid)
    assert j['proj']['sections'][1]['image']['match'] < 60

    # 채팅으로 고치기: 승인 → 글 1회, 이미지 다시 만들 섹션 알려 줌
    assert requests.post(f'{url}/gdetail/api/p/{pid}/chat', json={'text': '메인 문구 고급스럽게'}).json()['need_approval']
    c = requests.post(f'{url}/gdetail/api/p/{pid}/chat', json={'text': '메인 문구 고급스럽게', 'approve': True}).json()
    assert c['ok'] and c['regen'] == [1] and c['reply'] == '메인 문구를 바꿨어요'
    proj = requests.get(f'{url}/gdetail/api/p/{pid}').json()['proj']
    assert proj['sections'][0]['title'] == '더 고급스러운 시작' and proj['sections'][0]['image']['file']   # 이미지는 이어받음
    assert proj['chat'][-1]['role'] == 'ai'

    # 쿠팡·네이버 규격 이미지
    chrome = web.gd.find_chrome() or shutil.which('google-chrome') or shutil.which('chromium')
    if not chrome:
        pytest.skip('크롬 없음 — 출력 시험 생략')
    monkeypatch.setenv('SHOP2_CHROME', chrome)
    for plat, w in (('coupang', 780), ('naver', 860)):
        x = requests.post(f'{url}/gdetail/api/p/{pid}/export', json={'platform': plat}).json()
        assert x.get('ok'), x
        assert all(ch['ok'] for ch in x['checks']) and x['checks'][0]['size'].startswith(f'{w}×')
        assert x['fonts']['ok'] and any('색이 달라졌을 수' in wn for wn in x['warnings'])
        assert Image.open(io.BytesIO(requests.get(url + x['urls'][0]).content)).width == w
        z = requests.get(url + x['zip'])
        assert z.status_code == 200 and z.content[:2] == b'PK'


def test_gdetail_budget_and_missing_key(server, tmp_path, monkeypatch):  # noqa: F811
    url, web = server
    monkeypatch.setenv('SHOP2_GDETAIL_DIR', str(tmp_path / 'gd'))
    monkeypatch.setattr(web.gd, 'requests', FakeGemini())
    monkeypatch.setitem(web.GEMINI, 'key', lambda: '')
    r = requests.post(url + '/gdetail/new', data={'name': 'x'}, files=[('photos', ('a.jpg', _jpg((1, 2, 3)), 'image/jpeg'))], allow_redirects=False)
    pid = r.headers['location'].split('/gdetail/p/')[1].split('?')[0]
    e = requests.post(f'{url}/gdetail/api/p/{pid}/run', json={'what': 'all', 'approve': True})
    assert e.status_code == 400 and 'API 키' in e.json()['error']
    monkeypatch.setitem(web.GEMINI, 'key', lambda: 'test-key')
    assert requests.post(url + '/gdetail/api/settings', json={'text_model': 'gemini-3.1-pro', 'image_model': 'gemini-2.5-flash-image', 'daily_max': 1}).json()['ok']
    requests.post(f'{url}/gdetail/api/p/{pid}/run', json={'what': 'all', 'approve': True})
    j = _wait(url, pid)
    assert '상한' in (j['job'].get('msg', '') + ' '.join(j['job'].get('errors') or []))   # 기획 1번 후 이미지는 상한에 막힘


def test_agent_tool_makes_project_only(server, tmp_path, monkeypatch):  # noqa: F811
    url, web = server
    monkeypatch.setenv('SHOP2_GDETAIL_DIR', str(tmp_path / 'gd'))
    fake = FakeGemini()
    monkeypatch.setattr(web.gd, 'requests', fake)
    from shop2 import db
    c = web.conn()
    src = tmp_path / 'm.jpg'
    src.write_bytes(_jpg((10, 20, 30)))
    monkeypatch.setattr(web, '_photo_paths', lambda urls: [src])
    pid = db.insert(c, {'sku': 'G-1', 'keyword': '요가복', 'images': ['/media/x.jpg']})
    r = web.ag.run_program_tool(c, 'gemini_detail', {'product_id': pid}, {})
    assert r['ok'] and r['url'].startswith('/gdetail/p/') and '승인' in r['note']
    assert not fake.calls   # 유료 호출 없음
