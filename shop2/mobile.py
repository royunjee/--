"""📱 휴대폰으로 보기 (v67) — 같은 와이파이의 휴대폰에서 쇼핑몰 열기.

- 기본은 꺼짐: 서버가 127.0.0.1(이 맥)에서만 열림 → 바깥 접속 자체가 불가.
- 켜면: ~/ShopAuto/mobile_on 표시 파일 → serve.sh가 0.0.0.0(집 와이파이)로 다시 켬.
- 그래도 맥이 아닌 기기는 '열쇠 주소'(http://맥IP:8600/m/열쇠)로 한 번 들어와야 30일 동안 열림 (쿠키).
  열쇠를 모르면 403. 틀린 열쇠 20번이면 그 기기는 1시간 막힘. 열쇠는 [새 열쇠]로 언제든 바꿈 → 이전 휴대폰 접속 끊김.
"""
import os
import secrets
import socket
import time
from http.cookies import SimpleCookie

LOCAL = {'127.0.0.1', '::1', 'localhost'}
COOKIE = 'sd_m'
_fails = {}


def flag_path():
    return os.environ.get('SHOP2_MOBILE_FLAG') or os.path.expanduser('~/ShopAuto/mobile_on')


def is_on():
    return os.path.exists(flag_path())


def set_on(on):
    p = flag_path()
    if on:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w') as f:
            f.write(time.strftime('%F %T'))
    elif os.path.exists(p):
        os.remove(p)


def lan_ip():
    """집 와이파이에서 이 맥의 주소 (예: 192.168.0.12). 실제로 패킷을 보내지 않음."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        return s.getsockname()[0]
    except OSError:
        return ''
    finally:
        s.close()


def new_token():
    return secrets.token_urlsafe(9).replace('-', 'x').replace('_', 'y')[:10]


def real_host(scope):
    """실제로 접속한 기기 주소. 터널(Cloudflare)로 들어오면 127.0.0.1 로 보이니 터널이 붙여 준 진짜 주소를 씀."""
    h = dict((k.lower(), v) for k, v in (scope.get('headers') or []))
    for k in (b'cf-connecting-ip', b'x-forwarded-for'):
        if h.get(k):
            return h[k].decode('latin-1').split(',')[0].strip() or 'tunnel'
    return (scope.get('client') or ('', 0))[0]


def tunnel_on():
    from . import tunnel
    return tunnel.is_on()


class MobileGate:
    """맥 밖에서 온 요청은 열쇠 쿠키가 있을 때만 통과 (순수 ASGI)."""

    def __init__(self, app, token_fn):
        self.app, self.token_fn = app, token_fn

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or os.environ.get('SHOP_SERVER') == '1':   # v118 인터넷 서버: 비밀번호 로그인이 지킴
            return await self.app(scope, receive, send)
        host = real_host(scope)
        if host in LOCAL:
            return await self.app(scope, receive, send)
        if not is_on() and not tunnel_on():
            return await _page(send, 403, '📱 휴대폰으로 보기가 꺼져 있어요', 'PC의 쇼핑몰 → 📱 휴대폰에서 쓰기 화면에서 켜 주세요.')
        if _fails.get(host, (0, 0))[0] >= 20 and time.time() - _fails[host][1] < 3600:
            return await _page(send, 429, '⛔ 잠시 막혔어요', '틀린 열쇠를 너무 많이 넣었어요. 1시간 뒤 다시 해 주세요.')
        tok = self.token_fn() or ''
        path = scope.get('path', '')
        if path.startswith('/m/'):
            if tok and secrets.compare_digest(path[3:].strip('/'), tok):
                _fails.pop(host, None)
                return await _redirect(send, '/', f'{COOKIE}={tok}; Max-Age=2592000; Path=/; HttpOnly; SameSite=Lax')
            n, _ = _fails.get(host, (0, 0))
            _fails[host] = (n + 1, time.time())
            return await _page(send, 403, '🔑 열쇠가 맞지 않아요', 'PC의 📱 휴대폰에서 쓰기 화면에 나온 QR·주소를 그대로 열어 주세요.')
        ck = SimpleCookie()
        for k, v in scope.get('headers') or []:
            if k == b'cookie':
                try:
                    ck.load(v.decode('latin-1'))
                except Exception:  # noqa: BLE001
                    pass
        got = ck.get(COOKIE).value if ck.get(COOKIE) else ''
        if tok and got and secrets.compare_digest(got, tok):
            return await self.app(scope, receive, send)
        return await _page(send, 403, '🔑 열쇠 주소로 들어와 주세요', 'PC의 쇼핑몰 → 📱 휴대폰에서 쓰기 화면의 QR을 휴대폰으로 한 번 찍으면 30일 동안 그냥 열려요.')


async def _page(send, code, title, body):
    html = (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<body style="font-family:-apple-system,sans-serif;padding:30px;line-height:1.6"><h2>{title}</h2><p>{body}</p></body>').encode()
    await send({'type': 'http.response.start', 'status': code, 'headers': [(b'content-type', b'text/html; charset=utf-8')]})
    await send({'type': 'http.response.body', 'body': html})


async def _redirect(send, to, cookie):
    await send({'type': 'http.response.start', 'status': 303, 'headers': [(b'location', to.encode()), (b'set-cookie', cookie.encode())]})
    await send({'type': 'http.response.body', 'body': b''})
