"""🌍 어디서나 휴대폰으로 (v120) — 집 밖·데이터에서도 내 PC의 쇼핑몰을 열기.

- Cloudflare 무료 '빠른 터널'(cloudflared, 가입·카드 필요 없음)로 https://….trycloudflare.com 주소를 만들어요.
- 그 주소도 '열쇠 주소'(/m/열쇠)로 한 번 들어와야 열려요 (열쇠 모르면 403 · 틀린 열쇠 20번이면 1시간 막힘).
- PC가 켜져 있고 잠자기가 아니어야 열려요. PC를 다시 켜면 주소가 바뀌어요 (휴대폰에서 QR을 다시 찍기).
"""
import os
import re
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

URL_RE = re.compile(r'https://[a-z0-9-]+\.trycloudflare\.com')
REL = 'https://github.com/cloudflare/cloudflared/releases/latest/download/'
STATE = {'busy': False, 'msg': ''}


def base():
    d = Path(os.environ.get('SHOP2_TUNNEL_DIR') or os.path.expanduser('~/ShopAuto'))
    d.mkdir(parents=True, exist_ok=True)
    return d


def is_on():
    return (base() / 'tunnel_on').exists()


def bin_path():
    return base() / ('cloudflared.exe' if os.name == 'nt' else 'cloudflared')


def _asset():
    import platform
    m = platform.machine().lower()
    if os.name == 'nt':
        return 'cloudflared-windows-amd64.exe' if '64' in m else 'cloudflared-windows-386.exe'
    if sys.platform == 'darwin':
        return 'cloudflared-darwin-arm64.tgz' if m in ('arm64', 'aarch64') else 'cloudflared-darwin-amd64.tgz'
    return 'cloudflared-linux-arm64' if m in ('arm64', 'aarch64') else 'cloudflared-linux-amd64'


def download(get=None):
    """cloudflared 무료 프로그램 내려받기 (처음 한 번 · 약 40MB · Cloudflare 공식 GitHub)."""
    import requests
    get = get or requests.get
    b = bin_path()
    if b.exists() and b.stat().st_size > 1_000_000:
        return b
    name = _asset()
    STATE['msg'] = 'Cloudflare 터널 프로그램 내려받는 중 (처음 한 번 · 1~2분)…'
    r = get(REL + name, timeout=300)
    r.raise_for_status()
    tmp = b.with_suffix('.part')
    tmp.write_bytes(r.content)
    if name.endswith('.tgz'):
        with tarfile.open(tmp) as t:
            m = next(x for x in t.getmembers() if x.name.endswith('cloudflared'))
            b.write_bytes(t.extractfile(m).read())
        tmp.unlink()
    else:
        tmp.replace(b)
    if os.name != 'nt':
        b.chmod(0o755)
    return b


def _pid_alive(pid):
    try:
        if os.name == 'nt':
            out = subprocess.run(['tasklist', '/FI', f'PID eq {int(pid)}'], capture_output=True, text=True, timeout=10,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
            return 'cloudflared' in out.lower()
        os.kill(int(pid), 0)
        return True
    except Exception:  # noqa: BLE001
        return False


def _kill(pid):
    try:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/F', '/PID', str(int(pid))], capture_output=True, timeout=10, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        else:
            os.kill(int(pid), 15)
    except Exception:  # noqa: BLE001
        pass


def _read(name):
    try:
        return (base() / name).read_text(encoding='utf-8').strip()
    except OSError:
        return ''


def status():
    pid, url = _read('tunnel.pid'), _read('tunnel_url')
    running = bool(pid) and _pid_alive(pid)
    return {'on': is_on(), 'running': running, 'url': url if running else '', 'busy': STATE['busy'], 'msg': STATE['msg']}


def start(port=8600, get=None, wait=45):
    """터널 켜기 → https 주소. 이미 돌고 있으면 그 주소 그대로 (프로그램을 다시 켜도 주소 유지)."""
    s = status()
    if s['running'] and s['url']:
        (base() / 'tunnel_on').write_text('1')
        return s['url']
    old = _read('tunnel.pid')
    if old:
        _kill(old)
    b = download(get)
    STATE['msg'] = '인터넷 주소 만드는 중…'
    log = base() / 'tunnel.log'
    lf = open(log, 'w', encoding='utf-8', errors='replace')
    p = subprocess.Popen([str(b), 'tunnel', '--no-autoupdate', '--url', f'http://127.0.0.1:{port}'], stdout=lf, stderr=lf,
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    (base() / 'tunnel.pid').write_text(str(p.pid))
    end = time.time() + wait
    while time.time() < end:
        m = URL_RE.search(log.read_text(encoding='utf-8', errors='replace'))
        if m:
            (base() / 'tunnel_url').write_text(m.group(0))
            (base() / 'tunnel_on').write_text('1')
            STATE['msg'] = ''
            return m.group(0)
        if p.poll() is not None:
            break
        time.sleep(0.5)
    _kill(p.pid)
    tail = [ln for ln in log.read_text(encoding='utf-8', errors='replace').splitlines() if ln.strip()][-1:]
    raise RuntimeError('인터넷 주소를 만들지 못했어요' + (f' ({tail[0][-160:]})' if tail else ''))


def stop():
    pid = _read('tunnel.pid')
    if pid:
        _kill(pid)
    for n in ('tunnel_on', 'tunnel.pid', 'tunnel_url'):
        (base() / n).unlink(missing_ok=True)
    STATE['msg'] = ''


def start_bg(port=8600):
    if STATE['busy']:
        return

    def run():
        STATE['busy'] = True
        try:
            start(port)
        except Exception as e:  # noqa: BLE001
            STATE['msg'] = '⚠️ ' + str(e)[:200]
        finally:
            STATE['busy'] = False
    threading.Thread(target=run, daemon=True).start()


def autostart(port=8600):
    """프로그램이 켜질 때: 켜 둔 상태였으면 터널도 다시 (이미 돌고 있으면 그대로)."""
    if is_on() and os.environ.get('SHOP_SERVER') != '1':
        start_bg(port)
