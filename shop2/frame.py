"""사이트를 이 프로그램 화면 '안에서' 열 수 있는지 확인.
사이트가 X-Frame-Options(DENY/SAMEORIGIN)나 CSP frame-ancestors로 막아 두면 브라우저가 빈 화면을 보여 주므로,
미리 머리글(header)만 읽어 보고 → 열 수 있으면 프로그램 안 창(iframe), 막혀 있으면 작업 탭으로 연다."""
import ipaddress
import re
import socket
import time
import urllib.request
from urllib.parse import urlparse

_CACHE = {}
TTL = 6 * 3600
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36'


def safe_url(url):
    """http/https 바깥 주소만 (내 컴퓨터·사내망 주소 금지)."""
    u = urlparse(str(url or '').strip())
    if u.scheme not in ('http', 'https') or not u.hostname:
        return False
    h = u.hostname
    if h in ('localhost',) or h.endswith('.local'):
        return False
    try:
        ip = ipaddress.ip_address(h)
        return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved)
    except ValueError:
        return True


def verdict(headers):
    """머리글 → (열 수 있나, 이유)."""
    h = {k.lower(): v for k, v in (headers or {}).items()}
    xfo = (h.get('x-frame-options') or '').strip().lower()
    if xfo in ('deny', 'sameorigin') or xfo.startswith('allow-from'):
        return False, f'X-Frame-Options: {xfo}'
    csp = h.get('content-security-policy') or ''
    m = re.search(r'frame-ancestors\s+([^;]+)', csp, re.I)
    if m:
        v = m.group(1).strip()
        if v != '*' and not re.search(r'(^|\s)(\*|https?:|http://127\.0\.0\.1[^\s]*|http://localhost[^\s]*)(\s|$)', v):
            return False, f'frame-ancestors {v[:60]}'
    return True, ''


def check(url, opener=None):
    """반환 {'ok': 안에서 열림, 'why': 이유}. 확인 실패(인터넷 끊김 등)도 ok=False → 작업 탭."""
    if not safe_url(url):
        return {'ok': False, 'why': '열 수 없는 주소'}
    hit = _CACHE.get(url)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html'})
        with (opener or urllib.request.urlopen)(req, timeout=4) as r:
            ok, why = verdict(dict(r.headers))
            res = {'ok': ok, 'why': why}
    except (OSError, ValueError, socket.timeout) as e:
        res = {'ok': False, 'why': f'확인 실패: {str(e)[:60]}'}
    _CACHE[url] = (time.time(), res)
    return res
