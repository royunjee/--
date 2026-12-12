"""API 키 보관 공통 함수: 환경변수 → (맥) 키체인 / (윈도우) Windows 자격 증명 관리자. 코드·파일에는 저장하지 않는다."""
import os
import subprocess
import sys


def is_win():
    return sys.platform == 'win32'


def _kr():
    import keyring  # 윈도우: Windows 자격 증명 관리자 (requirements_windows.txt)
    return keyring


# ───────────── 보조 저장소 (윈도우): 이 PC·이 윈도우 사용자만 풀 수 있게 DPAPI로 암호화한 파일
# 자격 증명 관리자(keyring)가 없거나 실패해도 키가 사라지지 않게 두 군데에 저장하고, 읽을 땐 둘 중 있는 것.
def vault_path():
    return os.environ.get('SHOP_KEY_VAULT') or os.path.join(os.path.expanduser('~'), 'ShopAuto', 'secure_keys.json')


def _dpapi(data, protect):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    src = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0x01, ctypes.byref(out)):
        raise OSError('DPAPI 실패')
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


PROTECT = {'on': lambda b: _dpapi(b, True), 'off': lambda b: _dpapi(b, False)}   # 시험에서 바꿔 끼움


def _vault_load():
    import json
    try:
        with open(vault_path(), encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _vault_write(d):
    import json
    p = vault_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f)
    os.replace(tmp, p)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def vault_get(service, name):
    import base64
    v = _vault_load().get(f'{service}|{name}')
    if not v:
        return ''
    try:
        return PROTECT['off'](base64.b64decode(v)).decode('utf-8').strip()
    except Exception:  # noqa: BLE001
        return ''


def vault_set(service, name, val):
    import base64
    d = _vault_load()
    d[f'{service}|{name}'] = base64.b64encode(PROTECT['on'](val.strip().encode('utf-8'))).decode()
    _vault_write(d)


def vault_del(service, name):
    d = _vault_load()
    if d.pop(f'{service}|{name}', None) is not None:
        _vault_write(d)


def win_get(service, name):
    try:
        v = (_kr().get_password(service, name) or '').strip()
    except Exception:  # noqa: BLE001
        v = ''
    return v or vault_get(service, name)


def win_set(service, name, val):
    """두 군데 저장 → 다시 읽어서 확인. 둘 다 실패할 때만 오류."""
    val = (val or '').strip()
    if not val:
        raise ValueError('빈 값은 저장하지 않아요.')
    errs = []
    try:
        _kr().set_password(service, name, val)
    except Exception as e:  # noqa: BLE001
        errs.append(f'자격 증명 관리자: {type(e).__name__}')
    try:
        vault_set(service, name, val)
    except Exception as e:  # noqa: BLE001
        errs.append(f'암호화 파일: {type(e).__name__}')
    if win_get(service, name) != val:
        raise RuntimeError('윈도우 키 저장 실패 (' + ' · '.join(errs or ['다시 읽기 불일치']) + ')')


def win_del(service, name):
    try:
        _kr().delete_password(service, name)
    except Exception:  # noqa: BLE001
        pass
    try:
        vault_del(service, name)
    except OSError:
        pass


def store_kind():
    """설정 화면 표시용: 지금 키가 어디에 저장되는지."""
    if is_win():
        try:
            _kr()
            kr = '윈도우 자격 증명 관리자'
        except Exception:  # noqa: BLE001
            kr = '자격 증명 관리자 없음(keyring 미설치)'
        return f'{kr} + 암호화 파일 ({vault_path()})'
    if server_mode():
        return f'서버 저장 공간 ({vault_path()} · 서버 주인만 읽기)'
    if sys.platform == 'darwin':
        return '맥 키체인'
    return '이 컴퓨터는 키 저장소가 없어요 (맥·윈도우만 지원)'


def save_checked(service, values, run=subprocess.run):
    """저장하고 바로 다시 읽어서 같은지 확인 → 실패면 RuntimeError. 반환: 저장한 이름 목록."""
    vals = {k: (v or '').strip() for k, v in values.items() if (v or '').strip()}
    if not vals:
        raise ValueError('새 키를 입력해 주세요.')
    save(service, vals, run=run)
    bad = [k for k, v in vals.items() if get(service, k, env={}, run=run) != v]
    if bad:
        raise RuntimeError('저장 뒤 다시 읽기 실패: ' + ', '.join(bad))
    return list(vals)


def server_mode():
    return os.environ.get('SHOP_SERVER') == '1'


def srv_get(service, name):
    return str((_vault_load().get(service) or {}).get(name) or '')


def srv_set(service, name, val):
    d = _vault_load()
    d.setdefault(service, {})[name] = val
    _vault_write(d)
    try:
        os.chmod(vault_path(), 0o600)
    except OSError:
        pass


def available():
    return sys.platform == 'darwin' or is_win() or server_mode()


def get(service, name, env=None, run=subprocess.run):
    env = os.environ if env is None else env
    v = env.get(name, '').strip()
    if v or not available():
        return v
    if server_mode():   # v118 인터넷 서버
        return srv_get(service, name)
    if is_win():
        return win_get(service, name)
    try:
        r = run(['security', 'find-generic-password', '-s', service, '-a', name, '-w'],
                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ''
    return r.stdout.strip() if r.returncode == 0 else ''


def save(service, values, run=subprocess.run):
    if not values or not all((v or '').strip() for v in values.values()):
        raise ValueError('칸을 모두 입력하세요.')
    for name, val in values.items():
        if server_mode():
            srv_set(service, name, val.strip())
            continue
        if is_win():
            win_set(service, name, val)
            continue
        r = run(['security', 'add-generic-password', '-U', '-s', service, '-a', name, '-w', val.strip()],
                capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            raise RuntimeError('키체인 저장 실패 (macOS에서만 가능합니다)')


def delete(service, names, run=subprocess.run):
    for name in names:
        if server_mode():
            d = _vault_load()
            (d.get(service) or {}).pop(name, None)
            _vault_write(d)
            continue
        if is_win():
            win_del(service, name)
            continue
        run(['security', 'delete-generic-password', '-s', service, '-a', name], capture_output=True, text=True, timeout=10)
