"""🌐 인터넷 서버로 쓸 때 (v118) — 비밀번호 로그인 (SHOP_PASSWORD 가 있을 때만 켜져요).

서버는 인터넷에 공개되니까, 비밀번호를 아는 사람만 쓰게 막아요. 내 PC에서 쓸 때는(비밀번호 설정 없음) 아무 영향 없어요.
"""
import hashlib
import hmac
import os
import secrets
import time
from urllib.parse import parse_qs

COOKIE = 'shop_auth'
OPEN = ('/login', '/healthz', '/favicon.ico')
_fails = {}


def password():
    return os.environ.get('SHOP_PASSWORD', '')


def server_mode():
    return os.environ.get('SHOP_SERVER') == '1'


def _token(pw):
    return hmac.new(pw.encode(), b'shop-login-v1', hashlib.sha256).hexdigest()[:40]


def _page(msg=''):
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>쇼핑몰 관리 로그인</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0f172a;font-family:-apple-system,'Apple SD Gothic Neo','Malgun Gothic',sans-serif}}
form{{background:#fff;border-radius:16px;padding:28px;width:min(360px,90vw);box-shadow:0 10px 30px #0006}}h1{{font-size:22px;margin:0 0 6px}}p{{color:#64748b;font-size:14px;margin:0 0 16px}}
input{{width:100%;box-sizing:border-box;font-size:17px;padding:12px;border:1px solid #cbd5e1;border-radius:10px}}button{{margin-top:12px;width:100%;font-size:17px;font-weight:800;padding:12px;border:0;border-radius:10px;background:#f97316;color:#fff;cursor:pointer}}
.e{{color:#dc2626;font-weight:700}}</style></head><body><form method="post" action="/login"><h1>🛒 쇼핑몰 관리</h1><p>비밀번호를 넣어 주세요.</p>
{f'<p class="e">{msg}</p>' if msg else ''}<input type="password" name="pw" autofocus autocomplete="current-password"><button>들어가기</button></form></body></html>"""


async def _send(send, status, body, headers=()):
    b = body.encode('utf-8')
    await send({'type': 'http.response.start', 'status': status, 'headers': [(b'content-type', b'text/html; charset=utf-8'), (b'content-length', str(len(b)).encode())] + list(headers)})
    await send({'type': 'http.response.body', 'body': b})


class ServerGate:
    """비밀번호가 맞는 쿠키가 있어야 통과 (순수 ASGI)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        pw = password()
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        path = scope.get('path', '')
        if path == '/healthz' and (pw or server_mode()):
            return await _send(send, 200, 'ok')
        if not pw:
            if server_mode():   # 인터넷 서버인데 비밀번호가 없으면 아무나 들어오니까 막아요
                return await _send(send, 503, _page('서버 비밀번호(SHOP_PASSWORD)가 아직 없어요. Render → shop-ai → Environment 에서 SHOP_PASSWORD 를 넣고 저장해 주세요.').replace('<input type="password" name="pw" autofocus autocomplete="current-password"><button>들어가기</button>', ''))
            return await self.app(scope, receive, send)
        cookies = {}
        for k, v in scope.get('headers') or []:
            if k == b'cookie':
                for part in v.decode('latin-1').split(';'):
                    if '=' in part:
                        a, b = part.strip().split('=', 1)
                        cookies[a] = b
        if hmac.compare_digest(cookies.get(COOKIE, ''), _token(pw)):
            if path == '/logout':
                return await _send(send, 303, '', [(b'location', b'/login'), (b'set-cookie', f'{COOKIE}=; Max-Age=0; Path=/'.encode())])
            return await self.app(scope, receive, send)
        ip = (scope.get('client') or ('', 0))[0]
        if path == '/login' and scope.get('method') == 'POST':
            n, t = _fails.get(ip, (0, 0))
            if n >= 10 and time.time() - t < 900:
                return await _send(send, 429, _page('비밀번호를 너무 많이 틀렸어요. 15분 뒤 다시 해 주세요.'))
            body = b''
            while True:
                m = await receive()
                body += m.get('body', b'')
                if not m.get('more_body') or len(body) > 4096:
                    break
            got = (parse_qs(body.decode('utf-8', 'replace')).get('pw') or [''])[0]
            if hmac.compare_digest(got.encode(), pw.encode()):
                _fails.pop(ip, None)
                secure = '; Secure' if (dict(scope.get('headers') or []).get(b'x-forwarded-proto') == b'https') else ''
                return await _send(send, 303, '', [(b'location', b'/hub'), (b'set-cookie', f'{COOKIE}={_token(pw)}; Max-Age=2592000; Path=/; HttpOnly; SameSite=Lax{secure}'.encode())])
            _fails[ip] = (n + 1, time.time())
            return await _send(send, 401, _page('비밀번호가 맞지 않아요.'))
        if path.startswith('/api/') or path.startswith('/design/api/'):
            return await _send(send, 401, '로그인이 필요해요')
        if path == '/login':
            return await _send(send, 200, _page())
        return await _send(send, 303, '', [(b'location', b'/login')])


def new_password():
    return secrets.token_urlsafe(9)
