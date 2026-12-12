"""시험용 가짜 사이트 (HTTPS): 크롬이 1688·쿠팡·환율·아이엠스피드 주소로 접속하면 이 서버가 시험 화면을 돌려준다.
크롬 실행 옵션 --host-resolver-rules 로 해당 도메인을 이 서버로 돌린다."""
import json, os, ssl, subprocess, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures')
HOSTS = ['detail.1688.com', 'www.coupang.com', 'api.frankfurter.dev', 'api.frankfurter.app', 'imspeed.kr',
         'chinaggook.domeggook.com', '1688.domeggook.com']


class H(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        host = (self.headers.get('Host') or '').split(':')[0]
        if host.startswith('api.frankfurter'):
            body, ctype = json.dumps({'date': '2026-11-11', 'rates': {'KRW': 200}}).encode(), 'application/json'
        else:
            name = {'detail.1688.com': self.server.p1688, 'www.coupang.com': 'coupang.html', 'imspeed.kr': 'orderform.html',
                    'chinaggook.domeggook.com': 'chinaggook_form.html', '1688.domeggook.com': 'dome1688.html'}.get(host)
            if host == 'chinaggook.domeggook.com' and 'write2' in self.path:
                name = 'chinaggook_form2.html'
            elif host == 'www.coupang.com' and self.path.startswith('/vp/products/'):
                name = 'coupang_product.html'
            elif host == '1688.domeggook.com' and self.path.startswith('/search'):
                name = 'domesearch.html'
            if not name:
                self.send_response(404); self.end_headers(); return
            body, ctype = open(os.path.join(FIX, name), 'rb').read(), 'text/html; charset=utf-8'
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def start(tmpdir, port, p1688='p1688_ko.html'):
    cert, key = os.path.join(tmpdir, 'c.pem'), os.path.join(tmpdir, 'k.pem')
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', key, '-out', cert, '-days', '1',
                    '-subj', '/CN=mock'], check=True, capture_output=True)
    httpd = ThreadingHTTPServer(('127.0.0.1', port), H)
    httpd.p1688 = p1688
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def chrome_args(port):
    rules = ', '.join(f'MAP {h} 127.0.0.1:{port}' for h in HOSTS)
    return [f'--host-resolver-rules={rules}', '--ignore-certificate-errors', '--no-proxy-server']
