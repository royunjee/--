"""🖥 PC 전체 자동 조작 (v118) — AI가 화면을 보고 마우스·키보드를 직접 움직여요 (컴퓨터 사용 방식 AI 에이전트).

쇼핑몰 프로그램은 사장님 PC에서 돌기 때문에, 이 모듈이 그 PC의 화면을 찍고 마우스·키보드를 움직여요.
크롬뿐 아니라 영상 편집 프로그램(캡컷 등)·엑셀·폴더·카카오톡 PC 같은 모든 프로그램을 다룰 수 있어요.

안전장치
- 기본은 꺼짐: AI 설정에서 'PC 전체 조작 허용'을 켜야 동작
- 비상 정지: 마우스를 화면 네 귀퉁이로 확 밀면 즉시 멈춤 (PyAutoGUI 안전장치) · 채팅의 [■ 멈추기] 버튼
- 결제·구매·주문·신청·제출·판매요청·삭제·송금 같은 버튼은 누르기 전에 사장님 승인
- 비밀번호·카드번호·통관부호는 입력하지 않음
- PC가 꺼져 있거나 화면이 잠겨 있으면 조작할 수 없어요 (화면을 봐야 하니까요)
"""
import io
import base64
import os
import re
import subprocess
import sys
import threading
import time

STATE = {'stop': False, 'scale': 1.0, 'busy': threading.Lock()}
RISKY = re.compile(r'결제|구매|바로\s*구매|주문|신청|제출|판매\s*요청|승인\s*요청|등록\s*요청|삭제|탈퇴|송금|이체|보내기|전송|checkout|pay|buy|submit|delete|send|order', re.I)
SECRET = re.compile(r'password|passwd|비밀번호|비번|카드\s*번호|cvc|cvv|통관|주민', re.I)
MAX_W = 1280
_GUI = {'mod': None}


class Stopped(Exception):
    pass


def _gui():
    if _GUI['mod'] is None:
        try:
            import pyautogui
        except SystemExit as e:   # 일부 리눅스는 부품이 없으면 프로그램을 끝내 버려서 → 안내로 바꿈
            raise ImportError(f'pyautogui 를 불러오지 못했어요: {e}') from None
        pyautogui.FAILSAFE = True          # 마우스를 화면 귀퉁이로 → 즉시 멈춤
        pyautogui.PAUSE = 0.15
        _GUI['mod'] = pyautogui
    return _GUI['mod']


def available():
    """반환 (쓸 수 있는지, 이유)."""
    try:
        g = _gui()
        g.size()
        return True, ''
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if 'pyautogui' in msg.lower() or isinstance(e, ImportError):
            return False, 'PC 조작 부품(pyautogui)이 설치되지 않았어요 → 설치 파일을 다시 실행하면 설치돼요'
        return False, f'화면에 접근할 수 없어요 (화면 잠금·원격 데스크톱 끊김 확인): {msg[:120]}'


def _check():
    if STATE['stop']:
        raise Stopped('사장님이 [멈추기]를 눌러서 멈췄어요')


def screenshot():
    """화면 캡처 → (JPEG base64, 캡처 가로, 세로). 가로 1280px 이하로 줄이고 그 비율을 기억 (AI 좌표 → 실제 좌표)."""
    _check()
    try:
        from PIL import ImageGrab
        im = ImageGrab.grab(all_screens=False)
    except Exception:  # noqa: BLE001 — 리눅스 등은 pyautogui 로
        im = _gui().screenshot()
    sw, sh = _gui().size()   # 실제 마우스 좌표계 크기 (고해상도 화면 배율 보정)
    sc = min(1.0, MAX_W / im.width)
    out = im.convert('RGB').resize((round(im.width * sc), round(im.height * sc)))
    STATE['scale'] = sw / out.width
    STATE['yscale'] = sh / out.height
    buf = io.BytesIO()
    out.save(buf, 'JPEG', quality=60)
    return base64.b64encode(buf.getvalue()).decode(), out.width, out.height


def _xy(x, y):
    if x is None or y is None:
        raise ValueError('x, y 좌표가 필요해요 (pc_screenshot 캡처 기준)')
    return round(float(x) * STATE['scale']), round(float(y) * STATE.get('yscale', STATE['scale']))


def _after(shot=True, wait=0.7):
    time.sleep(wait)
    if not shot:
        return {}
    img, w, h = screenshot()
    return {'image': img, 'size': [w, h]}


def act(action, a, approved=()):
    """AI 도구 → 실제 조작. 반환 dict (image 가 있으면 조작 뒤 화면)."""
    g = _gui()
    with STATE['busy']:
        _check()
        if action == 'screenshot':
            img, w, h = screenshot()
            return {'ok': True, 'image': img, 'size': [w, h], 'note': '좌표는 이 캡처 기준 (왼쪽 위 0,0)'}
        if action in ('click', 'double_click', 'right_click'):
            what = str(a.get('what') or '')
            if RISKY.search(what) and what not in approved:
                return {'ok': False, 'needs_approval': True, 'label': what}
            x, y = _xy(a.get('x'), a.get('y'))
            if action == 'double_click':
                g.doubleClick(x, y)
            elif action == 'right_click':
                g.rightClick(x, y)
            else:
                g.click(x, y)
            return dict({'ok': True, 'clicked': what, 'used_approval': what if what in approved else None}, **_after())
        if action == 'move':
            g.moveTo(*_xy(a.get('x'), a.get('y')), duration=0.2)
            return {'ok': True}
        if action == 'drag':
            x1, y1 = _xy(a.get('x'), a.get('y'))
            x2, y2 = _xy(a.get('x2'), a.get('y2'))
            g.moveTo(x1, y1)
            g.dragTo(x2, y2, duration=0.6, button='left')
            return dict({'ok': True}, **_after())
        if action == 'type':
            text = str(a.get('text') or '')
            if SECRET.search(str(a.get('field') or '')):
                return {'ok': False, 'error': '비밀번호·카드·통관부호 칸은 AI가 입력하지 않아요. 사장님이 직접 입력해 주세요.'}
            if a.get('x') is not None and a.get('y') is not None:
                g.click(*_xy(a.get('x'), a.get('y')))
                time.sleep(0.25)
            _type(text)
            if a.get('enter'):
                g.press('enter')
            return dict({'ok': True, 'typed': len(text)}, **_after())
        if action == 'key':
            keys = [k.strip().lower() for k in str(a.get('key') or '').split('+') if k.strip()]
            keys = [{'ctrl': 'ctrl', 'control': 'ctrl', 'cmd': 'command', 'win': 'win', 'windows': 'win', 'esc': 'esc', 'return': 'enter'}.get(k, k) for k in keys]
            if not keys:
                raise ValueError('누를 키가 없어요 (예: enter, ctrl+s, win)')
            if len(keys) == 1:
                g.press(keys[0])
            else:
                g.hotkey(*keys)
            return dict({'ok': True}, **_after())
        if action == 'scroll':
            if a.get('x') is not None and a.get('y') is not None:
                g.moveTo(*_xy(a.get('x'), a.get('y')))
            g.scroll(-int(a.get('dy') or 5) * (1 if sys.platform == 'win32' else 1))
            return dict({'ok': True}, **_after(wait=0.5))
        if action == 'open':
            target = str(a.get('target') or '').strip()
            if not target:
                raise ValueError('열 주소·파일·폴더가 필요해요')
            _open(target)
            return dict({'ok': True, 'opened': target}, **_after(wait=2.5))
        if action == 'wait':
            time.sleep(max(0.0, min(float(a.get('seconds') or 1), 30)))
            return dict({'ok': True}, **_after(shot=bool(a.get('screenshot', True)), wait=0))
    raise ValueError('모르는 조작: ' + action)


def _type(text):
    """한글·특수문자는 클립보드 붙여넣기 (키보드 입력은 영문만 정확해서)."""
    g = _gui()
    if text.isascii() and '\n' not in text:
        g.write(text, interval=0.02)
        return
    import pyperclip
    pyperclip.copy(text)   # (원래 클립보드는 되돌리지 않음 — 읽다가 멈추는 PC가 있어서)
    g.hotkey('command' if sys.platform == 'darwin' else 'ctrl', 'v')
    time.sleep(0.2)


def _open(target):
    """웹 주소·파일·폴더·프로그램 열기."""
    if re.match(r'^https?://', target):
        import webbrowser
        webbrowser.open(target)
        return
    p = os.path.expandvars(os.path.expanduser(target))
    if sys.platform == 'win32':
        if os.path.exists(p):
            os.startfile(p)  # noqa: S606 — 사장님 PC의 파일·폴더 열기
        else:   # 프로그램 이름: 시작 메뉴 검색으로 (예: 캡컷, 엑셀)
            g = _gui()
            g.press('win')
            time.sleep(0.8)
            _type(target)
            time.sleep(1.2)
            g.press('enter')
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', p] if os.path.exists(p) else ['open', '-a', target])
    else:
        subprocess.Popen(['xdg-open', p])
