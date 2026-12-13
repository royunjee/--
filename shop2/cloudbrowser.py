"""☁️ 클라우드 브라우저 (v120) — 서버 안에서 도는 크롬을 휴대폰으로 보면서 조종하고, AI도 같은 크롬을 조작해요.

- 사장님 PC가 꺼져 있어도 서버에서 돌아가요. 로그인은 사장님이 원격 화면에서 직접 (AI는 비밀번호·카드·통관부호 칸에 입력 안 함).
- AI가 결제·구매·주문·등록 요청·삭제 같은 버튼을 누르려 하면 사장님 승인을 먼저 받아요.
- 크롬 원격 조종 규약(CDP)으로 직접 조종 — Playwright 같은 큰 프로그램 없이 크롬만 있으면 돼요.
- 서버 안쪽 주소(127.0.0.1·사설망·클라우드 메타데이터)와 file:// 은 열지 않아요.
- 15분 동안 아무도 안 쓰면 크롬을 꺼서 메모리를 아껴요 (로그인 정보는 프로필 폴더에 남음).
"""
import base64
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

RISKY = re.compile(r'결제|구매|바로\s*구매|주문|신청|제출|판매\s*요청|승인\s*요청|등록\s*요청|상품\s*등록|등록하기|삭제|탈퇴|송금|이체|발송|보내기|전송|'
                   r'checkout|pay|buy|submit|delete|send|order|purchase', re.I)
SECRET_FIELD = re.compile(r'password|passwd|pwd|비밀번호|암호|card|cc-|cvc|cvv|카드|통관|pccc|customs|주민|ssn|otp|인증번호', re.I)
VIEWS = {'pc': (1280, 800, False), 'mobile': (390, 844, True)}
MOBILE_UA = ('Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36')
BLOCK_PATTERNS = [f'{s}://{h}*' for s in ('http', 'https', 'ws', 'wss') for h in
                  ('127.', 'localhost', '0.', '10.', '192.168.', '169.254.', '[::1]', '[fc', '[fd', '[fe80', 'metadata.google', 'metadata.internal')
                  ] + [f'{s}://172.{n}.*' for s in ('http', 'https') for n in range(16, 32)] + ['file:*', 'chrome://*', 'devtools://*', 'view-source:*']
SITES = [('쿠팡 WING', 'https://wing.coupang.com/'), ('네이버 스마트스토어', 'https://sell.smartstore.naver.com/'),
         ('ESM PLUS', 'https://www.esmplus.com/'), ('11번가 셀러', 'https://soffice.11st.co.kr/'), ('캔바', 'https://www.canva.com/'),
         ('1688', 'https://www.1688.com/'), ('Gemini', 'https://gemini.google.com/'), ('네이버', 'https://www.naver.com/'), ('구글', 'https://www.google.com/')]
KEYS = {'Enter': (13, 'Enter', '\r'), 'Tab': (9, 'Tab', ''), 'Backspace': (8, 'Backspace', ''), 'Escape': (27, 'Escape', ''),
        'ArrowUp': (38, 'ArrowUp', ''), 'ArrowDown': (40, 'ArrowDown', ''), 'ArrowLeft': (37, 'ArrowLeft', ''), 'ArrowRight': (39, 'ArrowRight', ''),
        'PageUp': (33, 'PageUp', ''), 'PageDown': (34, 'PageDown', ''), 'Home': (36, 'Home', ''), 'End': (35, 'End', ''), 'Delete': (46, 'Delete', '')}
IDLE_SEC = 15 * 60


def enabled():
    """v120: 인터넷 서버·내 PC 모두 기본으로 켜짐 (끄려면 SHOP_CLOUD_BROWSER=0)."""
    return os.environ.get('SHOP_CLOUD_BROWSER', '1') != '0'


def profile_dir():
    d = Path(os.environ.get('SHOP2_CLOUD_DIR') or (Path(os.environ.get('SHOP2_MEDIA') or (Path(__file__).resolve().parent.parent / 'media')).parent / 'cloudbrowser'))
    d.mkdir(parents=True, exist_ok=True)
    return d


def downloads_dir():
    d = profile_dir() / 'downloads'
    d.mkdir(parents=True, exist_ok=True)
    return d


SELLER_SITES = re.compile(r'wing\.coupang|smartstore|esmplus|11st\.co\.kr|imspeed|ohou', re.I)
SELLER_RISKY = re.compile(r'저장|등록|판매|승인|신청|완료|확정|수정\s*완료|반영', re.I)


def find_chrome():
    from .detail import find_chrome as f
    return f() or shutil.which('google-chrome') or shutil.which('chromium')


def safe_url(u):
    """열어도 되는 주소인지. 반환 (정리된 주소, 오류)."""
    u = str(u or '').strip()
    if not u:
        return '', '주소가 비었어요'
    if not re.match(r'^[a-z][a-z0-9+.-]*:', u, re.I):
        u = ('https://' + u) if re.match(r'^[\w.-]+\.[a-z]{2,}(/|$)', u, re.I) else 'https://search.naver.com/search.naver?query=' + __import__('urllib.parse').parse.quote(u)
    p = urlparse(u)
    if p.scheme not in ('http', 'https'):
        return '', 'http·https 주소만 열 수 있어요'
    host = (p.hostname or '').lower()
    if not host or host == 'localhost' or host.endswith(('.local', '.internal')) or 'metadata' in host:
        return '', '서버 안쪽 주소는 열 수 없어요'
    try:
        ips = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            ips = [ipaddress.ip_address(a[4][0]) for a in socket.getaddrinfo(host, None)][:8]
        except OSError:
            ips = []   # 주소를 못 찾아도 크롬에게 맡김 (크롬이 오류 화면 표시)
    if any(ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast for ip in ips):
        return '', '서버 안쪽(사설망) 주소는 열 수 없어요'
    return u, ''


class CDP:
    """크롬 원격 조종 연결 하나 (응답은 id로, 사건은 콜백으로)."""

    def __init__(self, ws_url, on_event):
        try:
            import websocket
        except ImportError:
            raise RuntimeError('부품(websocket-client)이 없어요 → 설치 파일(쇼핑몰_윈도우_실행 / 쇼핑몰_통합실행)을 한 번 다시 실행해 주세요') from None
        self.ws = websocket.create_connection(ws_url, timeout=30, suppress_origin=True, enable_multithread=True)
        self.n = 0
        self.wait = {}
        self.on_event = on_event
        self.lock = threading.Lock()
        self.alive = True
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        while self.alive:
            try:
                self.ws.settimeout(None)
                m = json.loads(self.ws.recv())
            except Exception:  # noqa: BLE001 — 연결이 끊기면 끝
                self.alive = False
                for w in list(self.wait.values()):
                    w['ev'].set()
                return
            if 'id' in m and m['id'] in self.wait:
                w = self.wait[m['id']]
                w['res'] = m
                w['ev'].set()
            elif 'method' in m:
                try:
                    self.on_event(m)
                except Exception:  # noqa: BLE001
                    pass

    def send(self, method, params=None, session=None, timeout=30, wait=True):
        with self.lock:
            self.n += 1
            mid = self.n
        msg = {'id': mid, 'method': method, 'params': params or {}}
        if session:
            msg['sessionId'] = session
        w = {'ev': threading.Event(), 'res': None}
        if wait:
            self.wait[mid] = w
        self.ws.send(json.dumps(msg))
        if not wait:
            return {}
        ok = w['ev'].wait(timeout)
        self.wait.pop(mid, None)
        if not ok or not w['res']:
            raise RuntimeError(f'크롬이 응답하지 않아요 ({method})')
        if 'error' in w['res']:
            raise RuntimeError(f"크롬 오류 ({method}): {w['res']['error'].get('message', '')[:200]}")
        return w['res'].get('result') or {}

    def close(self):
        self.alive = False
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001
            pass


class CloudBrowser:
    def __init__(self):
        self.proc = None
        self.cdp = None
        self.session = None
        self.target = None
        self.view = 'pc'
        self.dialog = None
        self.last = 0
        self.lock = threading.RLock()
        self.blocked = []
        self.tmp = None
        self.loads = 0

    # ── 켜기 · 끄기
    def running(self):
        return bool(self.cdp and self.cdp.alive and (self.proc is None or self.proc.poll() is None))

    def _connect(self, port_file):
        port, path = port_file.read_text().splitlines()[:2]
        return CDP(f'ws://127.0.0.1:{port.strip()}{path.strip()}', self._event)

    @staticmethod
    def _kill_stale(prof):
        """프로그램을 다시 켜는 사이 남아 있던 예전 원격 크롬 끄기 (이 프로그램 전용 프로필을 쓰는 크롬만)."""
        try:
            if os.name == 'nt':
                ps = ("Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -like '*" + str(prof).replace("'", "''")
                      + "*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }")
                subprocess.run(['powershell', '-NoProfile', '-Command', ps], timeout=30, capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            else:
                subprocess.run(['pkill', '-f', '--', f'--user-data-dir={prof}'], timeout=10, capture_output=True)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1.5)
        for n in ('SingletonLock', 'SingletonSocket', 'SingletonCookie', 'lockfile', 'DevToolsActivePort'):
            try:
                (prof / n).unlink()
            except OSError:
                pass

    def start(self):
        with self.lock:
            if self.running():
                return
            self.stop()
            chrome = find_chrome()
            if not chrome:
                raise RuntimeError('크롬을 찾지 못했어요 → 구글 크롬을 설치해 주세요')
            prof = profile_dir() / 'profile'
            prof.mkdir(parents=True, exist_ok=True)
            port_file = prof / 'DevToolsActivePort'
            if port_file.exists():   # 예전에 띄운 원격 크롬이 아직 살아 있으면 그대로 다시 연결
                try:
                    self.cdp = self._connect(port_file)
                except Exception:  # noqa: BLE001
                    self.cdp = None
                    port_file.unlink(missing_ok=True)
            if not self.cdp:
                for attempt in range(2):
                    self._launch(chrome, prof)
                    err = self._wait_port(port_file)
                    if not err:
                        break
                    if attempt == 0:   # 남아 있던 예전 크롬이 프로필을 잡고 있으면 끄고 한 번 더
                        self.proc = None
                        self._kill_stale(prof)
                        continue
                    self.stop()
                    raise RuntimeError(err)
                self.cdp = self._connect(port_file)
            self.cdp.send('Target.setDiscoverTargets', {'discover': True})
            try:   # 사이트에서 내려받은 파일(Gemini 이미지 등)은 서버 폴더로
                self.cdp.send('Browser.setDownloadBehavior', {'behavior': 'allow', 'downloadPath': str(downloads_dir()), 'eventsEnabled': True})
            except RuntimeError:
                pass
            pages = [t for t in self.cdp.send('Target.getTargets')['targetInfos'] if t['type'] == 'page']
            tid = pages[0]['targetId'] if pages else self.cdp.send('Target.createTarget', {'url': 'about:blank'})['targetId']
            self._attach(tid)
            self.last = time.time()

    def _launch(self, chrome, prof):
        w, h, _m = VIEWS[self.view]
        args = [chrome, '--headless=new', '--remote-debugging-port=0', f'--user-data-dir={prof}', '--no-first-run', '--no-default-browser-check',
                '--disable-dev-shm-usage', '--disable-gpu', '--disable-extensions', '--disable-background-networking', '--disable-sync',
                '--renderer-process-limit=2', '--disable-features=Translate,MediaRouter', '--lang=ko-KR', '--hide-scrollbars',
                '--js-flags=--max-old-space-size=256', f'--window-size={w},{h}', 'about:blank']
        if sys.platform.startswith('linux') and hasattr(os, 'geteuid') and os.geteuid() == 0:
            args.insert(1, '--no-sandbox')
        self._log = open(profile_dir() / 'chrome.log', 'w', encoding='utf-8', errors='replace')
        self.proc = subprocess.Popen(args, stdout=self._log, stderr=self._log, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def _wait_port(self, port_file):
        for _ in range(200):
            if port_file.exists() and len(port_file.read_text().splitlines()) >= 2:
                return ''
            if self.proc.poll() is not None:
                time.sleep(0.3)
                if port_file.exists() and len(port_file.read_text().splitlines()) >= 2:
                    return ''
                try:
                    tail = [ln for ln in (profile_dir() / 'chrome.log').read_text(encoding='utf-8', errors='replace').splitlines() if ln.strip()][-1:]
                except OSError:
                    tail = []
                return '크롬을 켜지 못했어요' + (f" ({tail[0][:160]})" if tail else '')
            time.sleep(0.1)
        return '크롬이 시간 안에 켜지지 않았어요'

    def stop(self):
        with self.lock:
            if self.cdp and self.proc is None:   # 다시 연결한 예전 크롬
                try:
                    self.cdp.send('Browser.close', timeout=5)
                except Exception:  # noqa: BLE001
                    pass
            if self.cdp:
                self.cdp.close()
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            self.proc = self.cdp = self.session = self.target = None
            self.dialog = None

    def _attach(self, tid):
        s = self.cdp.send('Target.attachToTarget', {'targetId': tid, 'flatten': True})['sessionId']
        self.session, self.target = s, tid
        for m in ('Page.enable', 'Runtime.enable'):
            self.cdp.send(m, session=s)
        self.cdp.send('Fetch.enable', {'patterns': [{'urlPattern': p} for p in BLOCK_PATTERNS]}, session=s)
        self._apply_view()

    def _apply_view(self):
        w, h, mob = VIEWS[self.view]
        self.cdp.send('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': mob}, session=self.session)
        self.cdp.send('Emulation.setUserAgentOverride', {'userAgent': MOBILE_UA if mob else self._desktop_ua(), 'acceptLanguage': 'ko-KR,ko'}, session=self.session)

    def _desktop_ua(self):
        try:
            v = self.cdp.send('Browser.getVersion')['userAgent']
            return v.replace('HeadlessChrome', 'Chrome')
        except Exception:  # noqa: BLE001
            return 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36'

    def _event(self, m):
        meth, p, sess = m.get('method'), m.get('params') or {}, m.get('sessionId')
        if meth in ('Page.loadEventFired', 'Page.frameStoppedLoading'):
            self.loads += 1
        if meth == 'Fetch.requestPaused':   # 막은 주소 → 실패 처리 (응답 기다리지 않음)
            self.blocked = (self.blocked + [p.get('request', {}).get('url', '')[:120]])[-10:]
            self.cdp.send('Fetch.failRequest', {'requestId': p['requestId'], 'errorReason': 'BlockedByClient'}, session=sess, wait=False)
        elif meth == 'Page.javascriptDialogOpening':
            if p.get('type') == 'alert':
                self.cdp.send('Page.handleJavaScriptDialog', {'accept': True}, session=sess, wait=False)
                self.dialog = {'type': 'alert', 'message': p.get('message', '')[:300], 'closed': True}
            else:
                self.dialog = {'type': p.get('type'), 'message': p.get('message', '')[:300]}
        elif meth == 'Page.javascriptDialogClosed':
            if self.dialog and not self.dialog.get('closed'):
                self.dialog = None
        elif meth == 'Target.targetCreated' and (p.get('targetInfo') or {}).get('type') == 'page':
            info = p['targetInfo']
            if info.get('openerId') == self.target:   # 새 창(팝업)이면 그쪽으로 따라감
                threading.Timer(0.3, self._follow, args=(info['targetId'],)).start()

    def _follow(self, tid):
        with self.lock:
            try:
                self._attach(tid)
            except Exception:  # noqa: BLE001
                pass

    def touch(self):
        self.last = time.time()

    def idle_check(self):
        if self.running() and time.time() - self.last > IDLE_SEC:
            self.stop()

    def _s(self, method, params=None, timeout=30):
        self.start()
        self.touch()
        return self.cdp.send(method, params, session=self.session, timeout=timeout)

    def _js(self, expr, timeout=15):
        r = self._s('Runtime.evaluate', {'expression': expr, 'returnByValue': True, 'awaitPromise': True}, timeout)
        if r.get('exceptionDetails'):
            raise RuntimeError('페이지 스크립트 오류')
        return (r.get('result') or {}).get('value')

    # ── 보기
    def info(self):
        try:
            v = self._js('({url: location.href, title: document.title})', 5) or {}
        except Exception:  # noqa: BLE001
            v = {}
        return {'running': self.running(), 'url': v.get('url', ''), 'title': v.get('title', ''), 'view': self.view, 'size': VIEWS[self.view][:2],
                'dialog': self.dialog if self.dialog and not self.dialog.get('closed') else None, 'blocked': self.blocked[-3:]}

    def screenshot(self, quality=60):
        for k in range(4):   # 페이지가 바뀌는 순간엔 잠깐 실패할 수 있음 → 다시
            try:
                with self.lock:
                    d = self._s('Page.captureScreenshot', {'format': 'jpeg', 'quality': int(quality)}, 20)['data']
                return base64.b64decode(d)
            except RuntimeError:
                if k == 3:
                    raise
                time.sleep(0.5)

    def wait_load(self, sec=8):
        end = time.time() + sec
        while time.time() < end:
            try:
                if self._js('document.readyState', 3) == 'complete':
                    return True
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.3)
        return False

    def read(self, max_chars=6000):
        """페이지 글자 + 누를 수 있는 것들(화면 좌표) — AI가 어디를 누를지 고르는 용도."""
        js = r"""(() => {
          const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
            return r.width > 2 && r.height > 2 && r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth && s.visibility !== 'hidden' && s.display !== 'none'; };
          const out = []; let i = 0;
          for (const e of document.querySelectorAll('a,button,input,select,textarea,[role=button],[role=link],[role=tab],[onclick],label')) {
            if (!vis(e)) continue; const r = e.getBoundingClientRect();
            const t = (e.innerText || e.value || e.getAttribute('aria-label') || e.placeholder || e.title || e.name || '').trim().replace(/\s+/g, ' ').slice(0, 60);
            if (!t && !['INPUT','TEXTAREA','SELECT'].includes(e.tagName)) continue;
            out.push({i: i++, tag: e.tagName.toLowerCase(), type: e.type || '', text: t, x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2)});
            if (out.length >= 80) break; }
          return {url: location.href, title: document.title, text: (document.body ? document.body.innerText : '').replace(/\n{3,}/g, '\n\n'), items: out,
                  scroll: [Math.round(scrollY), Math.round(document.documentElement.scrollHeight)]};
        })()"""
        v = self._js(js) or {}
        v['text'] = (v.get('text') or '')[:max_chars]
        v['dialog'] = self.info()['dialog']
        return v

    def element_at(self, x, y):
        return self._js(f"""(() => {{ const e0 = document.elementFromPoint({int(x)}, {int(y)}); if (!e0) return null;
          const e = e0.closest('a,button,input,select,textarea,[role=button],[role=link],label') || e0;
          return {{tag: e.tagName.toLowerCase(), type: e.type || '', name: e.name || '', id: e.id || '', ac: e.autocomplete || '',
                  text: (e.innerText || e.value || e.getAttribute('aria-label') || e.title || '').trim().replace(/\\s+/g, ' ').slice(0, 80)}}; }})()""", 5)

    def focused(self):
        return self._js("""(() => { const e = document.activeElement; if (!e || e === document.body) return null;
          return {tag: e.tagName.toLowerCase(), type: e.type || '', name: e.name || '', id: e.id || '', ac: e.autocomplete || '', ph: e.placeholder || '',
                  label: (e.labels && e.labels[0] ? e.labels[0].innerText : '') || e.getAttribute('aria-label') || ''}; })()""", 5)

    # ── 조작
    def navigate(self, url):
        u, err = safe_url(url)
        if err:
            raise ValueError(err)
        n0 = self.loads
        with self.lock:
            r = self._s('Page.navigate', {'url': u}, 40)
        end = time.time() + 15
        while r.get('loaderId') and self.loads == n0 and time.time() < end:   # 새 페이지가 다 뜰 때까지
            time.sleep(0.1)
        self.wait_load(5)
        return u

    def history(self, step):
        with self.lock:
            h = self._s('Page.getNavigationHistory')
            k = h['currentIndex'] + step
            if 0 <= k < len(h['entries']):
                self._s('Page.navigateToHistoryEntry', {'entryId': h['entries'][k]['id']})
        self.wait_load(6)

    def reload(self):
        self._s('Page.reload')
        self.wait_load(8)

    def click(self, x, y, clicks=1):
        w, h, _ = VIEWS[self.view]
        x, y = max(0, min(int(x), w - 1)), max(0, min(int(y), h - 1))
        with self.lock:
            self._s('Input.dispatchMouseEvent', {'type': 'mouseMoved', 'x': x, 'y': y})
            for t in ('mousePressed', 'mouseReleased'):
                self._s('Input.dispatchMouseEvent', {'type': t, 'x': x, 'y': y, 'button': 'left', 'clickCount': clicks})
        time.sleep(0.5)
        self.wait_load(5)

    def type_text(self, text):
        self._s('Input.insertText', {'text': str(text)[:5000]})

    def key(self, name):
        if name not in KEYS:
            raise ValueError('알 수 없는 키: ' + str(name))
        code, k, txt = KEYS[name]
        with self.lock:
            self._s('Input.dispatchKeyEvent', dict({'type': 'keyDown' if txt else 'rawKeyDown', 'key': k, 'code': k, 'windowsVirtualKeyCode': code},
                                                   **({'text': txt} if txt else {})))
            self._s('Input.dispatchKeyEvent', {'type': 'keyUp', 'key': k, 'code': k, 'windowsVirtualKeyCode': code})
        if name == 'Enter':
            time.sleep(0.6)
            self.wait_load(6)

    def scroll(self, dy, x=None, y=None):
        w, h, _ = VIEWS[self.view]
        self._s('Input.dispatchMouseEvent', {'type': 'mouseWheel', 'x': int(x if x is not None else w // 2), 'y': int(y if y is not None else h // 2),
                                             'deltaX': 0, 'deltaY': int(dy)})
        time.sleep(0.4)

    def set_view(self, v):
        if v not in VIEWS:
            raise ValueError('pc 또는 mobile')
        self.view = v
        if self.running():
            with self.lock:
                self._apply_view()
                self._s('Page.reload')
            time.sleep(0.3)
            self.wait_load(8)

    def tabs(self):
        self.start()
        ts = [t for t in self.cdp.send('Target.getTargets')['targetInfos'] if t['type'] == 'page']
        return [{'id': t['targetId'][:8], 'title': t.get('title', '')[:60], 'url': t.get('url', '')[:120], 'current': t['targetId'] == self.target} for t in ts]

    def switch(self, short):
        self.start()
        ts = [t for t in self.cdp.send('Target.getTargets')['targetInfos'] if t['type'] == 'page' and t['targetId'].startswith(str(short))]
        if not ts:
            raise ValueError('그 탭이 없어요')
        with self.lock:
            self.cdp.send('Target.activateTarget', {'targetId': ts[0]['targetId']})
            self._attach(ts[0]['targetId'])

    def new_tab(self, url='about:blank'):
        u = 'about:blank'
        if url and url != 'about:blank':
            u, err = safe_url(url)
            if err:
                raise ValueError(err)
        self.start()
        with self.lock:
            tid = self.cdp.send('Target.createTarget', {'url': u})['targetId']
            self._attach(tid)
        self.wait_load(8)

    def close_tab(self):
        self.start()
        pages = [t for t in self.cdp.send('Target.getTargets')['targetInfos'] if t['type'] == 'page']
        if len(pages) <= 1:
            self.navigate('https://www.naver.com/')
            return
        with self.lock:
            self.cdp.send('Target.closeTarget', {'targetId': self.target})
            rest = [t for t in pages if t['targetId'] != self.target]
            self._attach(rest[0]['targetId'])

    def answer_dialog(self, accept, text=''):
        if not self.dialog or self.dialog.get('closed'):
            raise ValueError('열린 확인창이 없어요')
        self._s('Page.handleJavaScriptDialog', dict({'accept': bool(accept)}, **({'promptText': str(text)} if text else {})))
        self.dialog = None

    def upload(self, x, y, files):
        """파일 선택 칸(좌표)에 서버의 파일을 넣기 (상세 이미지 올리기 등)."""
        paths = [str(p) for p in files if Path(p).is_file()]
        if not paths:
            raise ValueError('올릴 파일이 없어요')
        with self.lock:
            self._s('DOM.enable')
            self._s('DOM.getDocument', {'depth': 0})
            node = self._s('DOM.getNodeForLocation', {'x': int(x), 'y': int(y), 'includeUserAgentShadowDOM': True})
            bid = node.get('backendNodeId')
            desc = self._s('DOM.describeNode', {'backendNodeId': bid})['node']
            attrs = dict(zip(desc.get('attributes', [])[::2], desc.get('attributes', [])[1::2]))
            if desc.get('nodeName', '').lower() != 'input' or attrs.get('type') != 'file':
                # 버튼 안쪽에 숨은 파일 칸 찾기
                r = self._s('Runtime.evaluate', {'expression': f"""(() => {{ const e = document.elementFromPoint({int(x)}, {int(y)});
                    const box = e && (e.closest('label,form,div,section') || e); const f = (e && e.matches('input[type=file]')) ? e :
                    (box && box.querySelector('input[type=file]')) || document.querySelector('input[type=file]'); return f; }})()"""})
                oid = (r.get('result') or {}).get('objectId')
                if not oid:
                    raise ValueError('그 자리에 파일 선택 칸이 없어요')
                self._s('DOM.setFileInputFiles', {'files': paths, 'objectId': oid})
            else:
                self._s('DOM.setFileInputFiles', {'files': paths, 'backendNodeId': bid})
        time.sleep(0.8)
        return len(paths)


B = CloudBrowser()


def _idle_loop():
    while True:
        time.sleep(60)
        try:
            B.idle_check()
        except Exception:  # noqa: BLE001
            pass


threading.Thread(target=_idle_loop, daemon=True).start()


# ─────────────────────────────────────────── AI 도구 (승인·비밀 칸 보호)
def _shot_b64():
    return base64.b64encode(B.screenshot(55)).decode()


def agent_act(name, a, approved=(), files_resolver=None):
    """AI 도구 cloud_* → 실제 조작. 반환 dict (image: 조작 뒤 화면 JPEG base64)."""
    act = name[len('cloud_'):]
    if act == 'open':
        u = B.navigate(a.get('url'))
        return {'ok': True, 'url': u, **B.info(), 'image': _shot_b64()}
    if act == 'screenshot':
        return {'ok': True, **B.info(), 'image': _shot_b64(), 'note': f"좌표는 이 화면 기준 (가로 {VIEWS[B.view][0]} · 세로 {VIEWS[B.view][1]}, 왼쪽 위 0,0)"}
    if act == 'read':
        return dict(B.read(int(a.get('max_chars') or 6000)), ok=True)
    if act == 'click':
        if a.get('text') and (a.get('x') is None or a.get('y') is None):
            items = B.read(500).get('items') or []
            want = str(a['text']).strip()
            hit = next((i for i in items if i['text'] == want), None) or next((i for i in items if want in i['text']), None)
            if not hit:
                return {'ok': False, 'error': f"화면에서 '{want}' 를 못 찾았어요. cloud_read 로 다시 보거나 스크롤해 보세요."}
            a = dict(a, x=hit['x'], y=hit['y'])
        el = B.element_at(a.get('x'), a.get('y')) or {}
        label = (el.get('text') or str(a.get('text') or a.get('what') or '')).strip()[:80]
        seller = bool(SELLER_SITES.search(B.info().get('url') or ''))
        risky = RISKY.search(label) or RISKY.search(str(a.get('what') or '')) or (seller and el.get('tag') in ('button', 'a', 'input') and SELLER_RISKY.search(label))
        if risky and label not in approved:
            return {'ok': False, 'needs_approval': True, 'label': label or str(a.get('what') or '버튼')}
        B.click(a['x'], a['y'], 2 if a.get('double') else 1)
        return {'ok': True, 'clicked': label, 'used_approval': label if label in approved else None, **B.info(), 'image': _shot_b64()}
    if act == 'type':
        f = B.focused() or {}
        blob = ' '.join(str(f.get(k) or '') for k in ('type', 'name', 'id', 'ac', 'ph', 'label'))
        if f.get('type') == 'password' or SECRET_FIELD.search(blob):
            return {'ok': False, 'error': '비밀번호·카드·통관부호 같은 칸은 AI가 입력하지 않아요. 사장님이 ☁️ 원격 화면에서 직접 입력해 주세요.'}
        if not f:
            return {'ok': False, 'error': '입력 칸이 선택되어 있지 않아요. 먼저 입력 칸을 클릭하세요.'}
        B.type_text(a.get('text') or '')
        if a.get('enter'):
            B.key('Enter')
        return {'ok': True, 'typed': len(str(a.get('text') or '')), **B.info(), 'image': _shot_b64()}
    if act == 'key':
        B.key(str(a.get('key') or 'Enter'))
        return {'ok': True, **B.info(), 'image': _shot_b64()}
    if act == 'scroll':
        B.scroll(int(a.get('dy') or 600))
        return {'ok': True, **B.info(), 'image': _shot_b64()}
    if act == 'back':
        B.history(-1)
        return {'ok': True, **B.info(), 'image': _shot_b64()}
    if act == 'tabs':
        return {'ok': True, 'tabs': B.tabs()}
    if act == 'switch_tab':
        B.switch(a.get('tab'))
        return {'ok': True, **B.info(), 'image': _shot_b64()}
    if act == 'dialog':
        d = B.info()['dialog']
        if not d:
            return {'ok': False, 'error': '열린 확인창이 없어요'}
        if a.get('accept') and (d.get('type') == 'confirm' or RISKY.search(d.get('message', ''))) and ('확인창: ' + d['message'][:60]) not in approved:
            return {'ok': False, 'needs_approval': True, 'label': '확인창: ' + d['message'][:60]}
        B.answer_dialog(bool(a.get('accept')), a.get('text') or '')
        return {'ok': True, 'used_approval': ('확인창: ' + d['message'][:60]) if a.get('accept') else None, **B.info(), 'image': _shot_b64()}
    if act == 'upload':
        files = files_resolver(a.get('files') or []) if files_resolver else []
        n = B.upload(a.get('x'), a.get('y'), files)
        return {'ok': True, 'uploaded': n, **B.info(), 'image': _shot_b64()}
    raise ValueError('알 수 없는 도구: ' + name)
