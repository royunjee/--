"""v120 ☁️ 클라우드 브라우저: 주소 안전 검사 · 실제 크롬 조종 · AI 승인 · 비밀 칸 보호."""
import http.server
import json
import threading

import pytest

from shop2 import cloudbrowser as cb
from test_shop2 import server  # noqa: F401

PAGE = b'''<html><head><title>test shop</title></head><body style="margin:0">
<input id="q" name="q" style="position:absolute;left:10px;top:10px;width:200px;height:30px">
<input id="pw" type="password" name="pw" style="position:absolute;left:10px;top:60px;width:200px;height:30px">
<button id="buy" onclick="document.title='bought'" style="position:absolute;left:10px;top:110px;width:120px;height:40px">\xea\xb2\xb0\xec\xa0\x9c\xed\x95\x98\xea\xb8\xb0</button>
<button id="ok" onclick="document.title='hello '+document.getElementById('q').value" style="position:absolute;left:150px;top:110px;width:120px;height:40px">\xeb\xb3\xb4\xea\xb8\xb0</button>
</body></html>'''


def test_safe_url():
    assert cb.safe_url('http://127.0.0.1:8600/')[1]
    assert cb.safe_url('http://169.254.169.254/latest')[1]
    assert cb.safe_url('http://10.0.0.5/')[1]
    assert cb.safe_url('file:///etc/passwd')[1]
    assert cb.safe_url('http://localhost/')[1]
    assert cb.safe_url('wing.coupang.com')[0] == 'https://wing.coupang.com'
    assert cb.safe_url('요가복')[0].startswith('https://search.naver.com/')


@pytest.fixture()
def browser(tmp_path, monkeypatch):
    if not cb.find_chrome():
        pytest.skip('크롬 없음')
    pytest.importorskip('websocket')
    monkeypatch.setenv('SHOP2_CLOUD_DIR', str(tmp_path))

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(PAGE)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    b = cb.CloudBrowser()
    monkeypatch.setattr(cb, 'B', b)
    # 테스트용 로컬 서버만 허용 (실제 서버에선 막힘)
    monkeypatch.setattr(cb, 'safe_url', lambda u: (u, ''))
    monkeypatch.setattr(cb, 'BLOCK_PATTERNS', [f'http://127.0.0.1:{srv.server_address[1]}/blocked*'])
    yield b, f'http://test.local:{srv.server_address[1]}/', srv.server_address[1]
    b.stop()
    srv.shutdown()


def test_real_chrome(browser, monkeypatch):
    b, _url, port = browser
    b.start()
    # 사설 주소 차단은 크롬 단계에서도 (Fetch 차단)
    b.navigate(f'http://127.0.0.1:{port}/blocked')
    assert 'test shop' not in (b.info()['title'] or '') and b.blocked
    b.navigate(f'http://127.0.0.1:{port}/')
    assert b.info()['title'] == 'test shop'
    assert b.screenshot()[:2] == b'\xff\xd8'
    r = b.read()
    assert any(i['text'] == '결제하기' for i in r['items'])
    # AI: 결제 버튼 → 승인 필요
    res = cb.agent_act('cloud_click', {'text': '결제하기'})
    assert res.get('needs_approval') and res['label'] == '결제하기'
    assert b.info()['title'] == 'test shop'
    res = cb.agent_act('cloud_click', {'text': '결제하기'}, approved=['결제하기'])
    assert res['ok'] and res['used_approval'] == '결제하기' and b.info()['title'] == 'bought'
    # AI: 비밀번호 칸 입력 거절
    cb.agent_act('cloud_click', {'x': 50, 'y': 75})
    assert cb.agent_act('cloud_type', {'text': 'secret'})['ok'] is False
    assert b._js("document.getElementById('pw').value") == ''
    # AI: 일반 칸 입력 + 보기
    cb.agent_act('cloud_click', {'x': 50, 'y': 25})
    assert cb.agent_act('cloud_type', {'text': '요가복'})['ok']
    cb.agent_act('cloud_click', {'text': '보기'})
    assert b.info()['title'] == 'hello 요가복'
    assert cb.agent_act('cloud_screenshot', {})['image']
    b.set_view('mobile')
    import io
    from PIL import Image
    assert Image.open(io.BytesIO(b.screenshot())).size == (390, 844)


def test_web_routes(server, monkeypatch):  # noqa: F811
    import requests
    url = server[0]
    monkeypatch.delenv('SHOP_SERVER', raising=False)
    monkeypatch.setenv('SHOP_CLOUD_BROWSER', '0')
    assert '원격 화면' in requests.get(url + '/cloud').text
    assert requests.post(url + '/cloud/api/act', json={'act': 'start'}).status_code == 400
    monkeypatch.setenv('SHOP_CLOUD_BROWSER', '1')
    r = requests.post(url + '/cloud/api/act', json={'act': 'open', 'url': 'http://127.0.0.1/'})
    assert r.status_code == 400 and '안쪽' in r.json()['error']
    assert json.loads(requests.get(url + '/cloud/api/info').text)['running'] in (True, False)


def test_agent_keeps_running_after_disconnect(server, monkeypatch, tmp_path):  # noqa: F811
    """휴대폰을 닫아도(연결 끊김) 서버에서 AI 작업이 끝까지 가고, 다시 붙으면 이어서 보임."""
    import time as _t
    import requests
    url, web = server
    ag = web.ag
    monkeypatch.setenv('SHOP2_AGENT_CHATS', str(tmp_path / 'chats.json'))
    monkeypatch.setattr(ag, '_key', lambda p: 'k')
    seen = {}

    def fake(key, model, system, msgs, tools):
        seen['tools'] = [t['name'] for t in tools]
        _t.sleep(1.0)
        return {'text': '끝났어요', 'calls': []}
    monkeypatch.setitem(ag.CALLERS, 'claude', fake)
    monkeypatch.setitem(ag.CALLERS, 'gemini', fake)
    monkeypatch.setitem(ag.CALLERS, 'openai', fake)
    cid = requests.post(url + '/api/agent/chats').json()['id']
    r = requests.post(url + '/api/agent/chat', json={'chat_id': cid, 'message': '안녕'}, stream=True)
    next(r.iter_content(64))
    r.close()   # 휴대폰 닫음
    assert requests.get(f'{url}/api/agent/chats/{cid}').json()['running'] is True
    assert requests.post(url + '/api/agent/chat', json={'chat_id': cid, 'message': '또'}).status_code == 409
    body = requests.get(f'{url}/api/agent/live/{cid}?after=0').text
    assert '끝났어요' in body and 'event: done' in body
    j = requests.get(f'{url}/api/agent/chats/{cid}').json()
    assert j['running'] is False and any('끝났어요' in (v.get('text') or '') for v in j['view'])
    assert any(n.startswith('cloud_') for n in seen['tools'])   # v120: 내 PC에서도 원격 화면 도구


def test_imspeed_tool_and_server_tools(server, monkeypatch):  # noqa: F811
    url, web = server
    c = web.conn()
    r = web.ag.run_program_tool(c, 'make_imspeed_xls', {'kind': 'buy'}, {})
    assert r.get('error') or r.get('file', '').endswith('.xls')
    names = [t['name'] for t in web.ag.TOOLS]
    assert 'make_imspeed_xls' in names and 'cloud_upload' in names
    assert '판매요청' in web.ag.CLOUD_RULES and '아이엠스피드' in web.ag.CLOUD_RULES
    monkeypatch.setenv('SHOP_CLOUD_BROWSER', '1')
    assert any('downloads' in str(d) for d in web.ag.downloads_dirs())


def test_edit_video_from_script(tmp_path):
    from shop2 import clipedit as ce, video as v
    ff = v.find_ffmpeg()
    if not ff or not v.find_font():
        pytest.skip('ffmpeg/글꼴 없음')
    import subprocess
    clip = tmp_path / 'a.mp4'
    subprocess.run([ff, '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc=size=640x360:rate=30', '-t', '5', '-pix_fmt', 'yuv420p', str(clip)], check=True)
    from PIL import Image
    Image.new('RGB', (800, 800), (200, 80, 80)).save(tmp_path / 'b.jpg')
    sc = ce.auto_scenes(['편안한 요가복', '늘어나는 원단', '지금 만나보세요'], [str(clip), str(tmp_path / 'b.jpg')], ff)
    assert len(sc) == 3 and sc[2]['start'] > 0   # 같은 영상은 이어지는 부분부터
    r = ce.make(sc, tmp_path / 'out.mp4', 'shorts')
    assert r['ok'], r
    w, h, secs = v.probe(ff, tmp_path / 'out.mp4')
    assert (w, h) == (1080, 1920) and abs(secs - r['seconds']) < 0.6


def test_quickkey(server, monkeypatch):  # noqa: F811
    import requests
    url, web = server
    saved = {}
    import keystore
    monkeypatch.setattr(keystore, 'save_checked', lambda svc, d: saved.update({svc: d}))
    monkeypatch.setattr(web.gd, 'list_models', lambda k: {'text': [{'name': 'gemini-9-flash'}, {'name': 'gemini-9-pro'}], 'image': [{'name': 'gemini-9-flash-image'}]})
    r = requests.post(url + '/agent/quickkey', data={'key': 'AQ.testtesttesttesttesttest'}, allow_redirects=False)
    assert r.status_code == 303 and 'shop-gemini' in saved
    c = web.conn()
    assert web.ag.settings(c)['provider'] == 'gemini' and web.ag.settings(c)['gemini_model'] == 'gemini-9-flash'
    assert web.gd.get_settings(c)['image_model'] == 'gemini-9-flash-image'


def test_update_button(server, monkeypatch, tmp_path):  # noqa: F811
    import io
    import subprocess
    import zipfile
    import requests
    url, web = server
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('--main/shop2/web.py', '# new')
        z.writestr('--main/requirements.txt', '')
        z.writestr('--main/requirements_windows.txt', '')
        z.writestr('--main/shop2.sqlite3', 'NO')
        z.writestr('--main/media/x.jpg', 'NO')

    class R:
        content = buf.getvalue()

        def raise_for_status(self):
            pass
    monkeypatch.setattr(requests, 'get', lambda *a, **k: R())
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: None)
    monkeypatch.setattr(web, 'BASE', tmp_path)
    monkeypatch.delenv('SHOP2_LOOP', raising=False)
    web._do_update()
    assert web.UPDATE['state'] == 'done', web.UPDATE
    assert (tmp_path / 'shop2' / 'web.py').read_text() == '# new'
    assert not (tmp_path / 'shop2.sqlite3').exists() and not (tmp_path / 'media').exists()
    monkeypatch.setenv('SHOP_SERVER', '1')


def test_leftover_chrome_is_reused_or_replaced(browser):
    """프로그램을 다시 켰을 때 예전 원격 크롬이 남아 있어도 켜져야 함 (사장님 PC에서 '크롬을 켜지 못했어요')."""
    b1, _u, _p = browser
    b1.start()
    old = b1.proc
    b1.cdp.close()            # 프로그램만 꺼지고 크롬은 남은 상황
    b2 = cb.CloudBrowser()
    b2.start()                # ① 남은 크롬에 다시 연결
    assert b2.running() and b2.proc is None
    b2.cdp.close()
    (cb.profile_dir() / 'profile' / 'DevToolsActivePort').unlink()   # ② 연결 정보까지 없어진 경우 → 남은 크롬 끄고 새로
    b3 = cb.CloudBrowser()
    b3.start()
    assert b3.running() and b3.proc is not None
    assert old.wait(10) is not None   # 예전 크롬은 꺼짐
    b3.stop()


def test_tunnel_and_phone_gate(server, monkeypatch, tmp_path):  # noqa: F811
    """🌍 휴대폰에서 쓰기: 터널 주소 만들기 + 터널로 온 요청은 '이 PC'로 보지 않고 열쇠가 있어야 통과."""
    import os
    import requests
    url, web = server
    monkeypatch.setenv('SHOP2_TUNNEL_DIR', str(tmp_path))
    monkeypatch.setenv('SHOP2_MOBILE_FLAG', str(tmp_path / 'mobile_on'))
    fake = web.tn.bin_path()
    fake.write_text('#!/bin/sh\necho "INF |  https://abc-def-1.trycloudflare.com  |" 1>&2\nsleep 30\n#' + 'x' * 1_100_000 + '\n')
    os.chmod(fake, 0o755)
    assert web.tn.start(8600) == 'https://abc-def-1.trycloudflare.com'
    assert web.tn.status()['running'] and web.tn.is_on()
    st = requests.get(url + '/api/tunnel').json()
    assert st['key_url'].startswith('https://abc-def-1.trycloudflare.com/m/')
    phone = {'cf-connecting-ip': '203.0.113.9'}
    r = requests.get(url + '/agent', headers=phone, allow_redirects=False)
    assert r.status_code == 403   # 열쇠 없으면 못 들어옴
    assert requests.post(url + '/api/tunnel', json={'on': False}, headers=phone).status_code in (403,)
    tok = st['key_url'].rsplit('/m/', 1)[1]
    s = requests.Session()
    r = s.get(url + '/m/' + tok, headers=phone, allow_redirects=False)
    assert r.status_code == 303
    r = s.get(url + '/agent', headers=phone)
    assert r.status_code == 200 and 'AI 작업' in r.text   # 열쇠로 들어온 휴대폰은 AI 작업도 됨
    assert s.post(url + '/api/tunnel', json={'on': False}, headers=phone).status_code == 403   # 켜고 끄기는 PC에서만
    web.tn.stop()
    assert not web.tn.is_on()
    r = s.get(url + '/agent', headers=phone)
    assert r.status_code == 403   # 끄면 휴대폰 접속 끊김
