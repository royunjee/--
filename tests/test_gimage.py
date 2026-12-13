"""🖼 AI 실사 이미지 작업실 시험 — 흉내 Gemini (무료)."""
import io
import time

import requests
from PIL import Image

from test_gdetail import FakeGemini, _jpg
from test_shop2 import server  # noqa: F401


def _wait(url):
    for _ in range(100):
        j = requests.get(url + '/gimage/api/items').json()
        if j['job'].get('state') != 'running':
            return j
        time.sleep(0.1)
    raise AssertionError('작업이 끝나지 않음')


def _run(url, ids, op, params=None, approve=None):
    body = {'ids': ids, 'op': op, 'params': params or {}}
    if approve is not None:
        body['approve'] = approve
    return requests.post(url + '/gimage/api/run', json=body).json()


def test_gimage_flow(server, tmp_path, monkeypatch):  # noqa: F811
    url, web = server
    monkeypatch.setenv('SHOP2_GIMAGE_DIR', str(tmp_path / 'gi'))
    monkeypatch.setenv('SHOP2_GDETAIL_DIR', str(tmp_path / 'gd'))
    fake = FakeGemini()
    seen = []
    orig = fake.post

    def spy(url_, json=None, headers=None, timeout=None):
        seen.append(json['contents'][0]['parts'][0]['text'])
        return orig(url_, json=json, headers=headers, timeout=timeout)
    fake.post = spy
    monkeypatch.setattr(web.gd, 'requests', fake)
    monkeypatch.setitem(web.GEMINI, 'key', lambda: 'test-key')
    monkeypatch.setattr(web.ist, '_rembg', lambda: False)
    requests.post(url + '/gdetail/api/settings', json={'text_model': 'gemini-3.1-pro', 'image_model': 'gemini-2.5-flash-image'})

    assert requests.get(url + '/gimage').status_code == 200
    r = requests.post(url + '/gimage/upload', data={'group': '요가복'}, allow_redirects=False,
                      files=[('photos', ('a.jpg', _jpg((30, 40, 90), (300, 200)), 'image/jpeg')), ('photos', ('t.txt', b'x', 'text/plain'))])
    assert r.status_code == 303 and '1장' in requests.utils.unquote(r.headers['location'])
    it = requests.get(url + '/gimage/api/items').json()['items'][0]
    assert it['op'] == 'upload' and it['group'] == '요가복'

    # 무료: 해상도 2배 → 비율 → 문구 (승인 없이 바로, Gemini 호출 0번)
    assert _run(url, [it['id']], 'upscale')['ok']
    up = _wait(url)['items'][0]
    assert up['op'] == 'upscale' and up['size'] == '600×400' and up['src'] == it['id'] and up['root'] == it['id']
    assert _run(url, [up['id']], 'ratio', {'ratio': 'coupang'})['ok']
    rt = _wait(url)['items'][0]
    assert rt['size'] == '780×780'
    assert _run(url, [rt['id']], 'text', {'text': '최저가 하루 종일 편안한 핏', 'pos': 'bottom'})['ok']
    tx = _wait(url)['items'][0]
    assert '최저가' not in tx['note'] and '편안한 핏' in tx['note']
    assert not seen
    h = requests.get(url + '/gimage/api/history/' + tx['id']).json()
    assert [x['op'] for x in h][0] == '원본' and len(h) == 4

    # 유료: 승인 없으면 예상만, Gemini 0번
    e = _run(url, [it['id'], up['id']], 'bg_scene', {'scene': '따뜻한 거실'})
    assert e['need_approval'] and e['estimate']['image'] == 2
    assert _run(url, [it['id']], 'bg_scene', {'scene': '거실'}, approve='true')['need_approval']
    assert not seen
    assert _run(url, [it['id'], up['id']], 'bg_scene', {'scene': '따뜻한 거실'}, approve=True)['ok']
    j = _wait(url)
    made = [x for x in j['items'] if x['op'] == 'bg_scene']
    assert len(made) == 2 and all(x['match'] >= 60 for x in made) and len(seen) == 2
    assert '원본 보존 규칙' in seen[0] and '따뜻한 거실' in seen[0] and '색상' in seen[0]

    # 색 바꾸기: 색은 바꿔도 된다고 따로 지시 (보존 규칙에서 '색상' 빠짐)
    assert _run(url, [it['id']], 'color', {'color': '와인색'}, approve=True)['ok']
    _wait(url)
    assert '색상·' not in seen[-1] and '상품 색만 바꿔라' in seen[-1] and '와인색' in seen[-1]
    # 각도: AI 추정 경고
    assert '실물' in _run(url, [it['id']], 'angle', {'view': 'back'})['estimate']['note']
    assert _run(url, [it['id']], 'angle', {'view': 'back'}, approve=True)['ok']
    ang = _wait(url)['items'][0]
    assert '실물과 비교' in ang['note']
    # 필요한 칸이 비면 실패 기록
    assert _run(url, [it['id']], 'model', {'model': ''}, approve=True)['ok']
    assert any('칸을 채워' in x for x in _wait(url)['job']['errors'])

    # 파일 · 내려받기 · 경로 장난 막기 · 지우기
    f = requests.get(f"{url}/gimage/f/{ang['file']}?dl=1")
    assert f.status_code == 200 and 'attachment' in f.headers.get('content-disposition', '') and Image.open(io.BytesIO(f.content)).width > 0
    assert requests.get(url + '/gimage/f/..%2Findex.json').status_code == 404
    assert requests.post(url + '/gimage/api/delete', json={'id': ang['id']}).json()['ok']
    assert requests.get(f"{url}/gimage/f/{ang['file']}").status_code == 404


def test_gimage_needs_key_for_paid_only(server, tmp_path, monkeypatch):  # noqa: F811
    url, web = server
    monkeypatch.setenv('SHOP2_GIMAGE_DIR', str(tmp_path / 'gi'))
    monkeypatch.setattr(web.gd, 'requests', FakeGemini())
    monkeypatch.setitem(web.GEMINI, 'key', lambda: '')
    monkeypatch.setattr(web.ist, '_rembg', lambda: False)
    requests.post(url + '/gimage/upload', files=[('photos', ('a.jpg', _jpg((1, 2, 3)), 'image/jpeg'))])
    iid = requests.get(url + '/gimage/api/items').json()['items'][0]['id']
    r = requests.post(url + '/gimage/api/run', json={'ids': [iid], 'op': 'studio', 'approve': True})
    assert r.status_code == 400 and 'API 키' in r.json()['error']
    assert _run(url, [iid], 'upscale')['ok']   # 무료는 키 없이도
    assert requests.post(url + '/gimage/api/run', json={'ids': [], 'op': 'upscale'}).status_code == 400
    assert requests.post(url + '/gimage/api/run', json={'ids': [iid], 'op': 'nope'}).status_code == 400


def test_agent_image_studio_tool(server, tmp_path, monkeypatch):  # noqa: F811
    url, web = server
    monkeypatch.setenv('SHOP2_GIMAGE_DIR', str(tmp_path / 'gi'))
    from shop2 import db
    src = tmp_path / 'm.jpg'
    src.write_bytes(_jpg((10, 20, 30)))
    monkeypatch.setattr(web, '_photo_paths', lambda urls: [src])
    c = web.conn()
    pid = db.insert(c, {'sku': 'I-1', 'keyword': '요가복', 'images': ['/media/x.jpg']})
    r = web.ag.run_program_tool(c, 'image_studio', {'product_id': pid}, {})
    assert r['ok'] and r['photos'] == 1 and '승인' in r['note']
    assert requests.get(url + '/gimage/api/items').json()['items'][0]['group'] == '요가복'
