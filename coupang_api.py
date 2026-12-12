"""쿠팡 OPEN API (WING 판매자) — 현재는 읽기 전용 기능만 제공.
상품 등록·수정·가격 변경 같은 쓰기 기능은 이 파일에 없으며, 추가하더라도 사용자 승인 후에만 실행한다.
키는 환경변수 또는 macOS 키체인(서비스 이름 shop-coupang)에서만 읽는다. 코드·파일에는 저장하지 않는다."""
import hashlib
import hmac
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from urllib.parse import urlencode

import requests

BASE = 'https://api-gateway.coupang.com'
ENV_ACCESS, ENV_SECRET, ENV_VENDOR = 'COUPANG_ACCESS_KEY', 'COUPANG_SECRET_KEY', 'COUPANG_VENDOR_ID'
SELLER_PRODUCTS_PATH = '/v2/providers/seller_api/apis/api/v1/marketplace/seller-products'


class CoupangAPIError(RuntimeError):
    """키가 들어가지 않은 안전한 메시지만 담는다."""


KEYCHAIN_SERVICE = 'shop-coupang'
ENV_NAMES = (ENV_ACCESS, ENV_SECRET, ENV_VENDOR)


def keychain_available():
    return sys.platform in ('darwin', 'win32')


def _keychain_get(name, run=subprocess.run):
    if not keychain_available():
        return ''
    if sys.platform == 'win32':
        import keystore
        return keystore.win_get(KEYCHAIN_SERVICE, name)
    try:
        r = run(['security', 'find-generic-password', '-s', KEYCHAIN_SERVICE, '-a', name, '-w'],
                capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ''
    return r.stdout.strip() if r.returncode == 0 else ''


def keychain_save(values, run=subprocess.run):
    """values: {환경변수 이름: 값}. 같은 이름이 있으면 덮어쓴다(-U)."""
    for name, val in values.items():
        val = (val or '').strip()
        if name not in ENV_NAMES or not val:
            raise ValueError('세 칸을 모두 입력하세요.')
    for name, val in values.items():
        if sys.platform == 'win32':
            import keystore
            keystore.win_set(KEYCHAIN_SERVICE, name, val)
            continue
        r = run(['security', 'add-generic-password', '-U', '-s', KEYCHAIN_SERVICE, '-a', name, '-w', val.strip()],
                capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            raise RuntimeError('키체인 저장 실패 (macOS에서만 가능합니다)')


def keychain_delete(run=subprocess.run):
    for name in ENV_NAMES:
        if sys.platform == 'win32':
            import keystore
            keystore.win_del(KEYCHAIN_SERVICE, name)
            continue
        run(['security', 'delete-generic-password', '-s', KEYCHAIN_SERVICE, '-a', name],
            capture_output=True, text=True, timeout=10)


def _lookup(env=None, use_keychain=True, getter=None):
    env = os.environ if env is None else env
    getter = getter or _keychain_get
    out, source = {}, {}
    for k in ENV_NAMES:
        v = env.get(k, '').strip()
        if v:
            out[k], source[k] = v, '환경변수'
        elif use_keychain:
            v = getter(k)
            if v:
                out[k], source[k] = v, '키체인'
    return out, source


def credentials(env=None, use_keychain=True, getter=None):
    vals, _ = _lookup(env, use_keychain, getter)
    return tuple(vals[k] for k in ENV_NAMES) if len(vals) == 3 else None


def credential_sources(env=None, use_keychain=True, getter=None):
    return _lookup(env, use_keychain, getter)[1]


def missing_env(env=None, use_keychain=True, getter=None):
    vals, _ = _lookup(env, use_keychain, getter)
    return [k for k in ENV_NAMES if k not in vals]


def signed_date(now=None):
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc).strftime('%y%m%dT%H%M%SZ')


def authorization(method, path, query, access_key, secret_key, now=None):
    """쿠팡 HMAC 서명: message = signed-date + METHOD + path + query(물음표 제외)."""
    dt = signed_date(now)
    message = dt + method.upper() + path + query
    sig = hmac.new(secret_key.encode('utf-8'), message.encode('utf-8'), hashlib.sha256).hexdigest()
    return f'CEA algorithm=HmacSHA256, access-key={access_key}, signed-date={dt}, signature={sig}'


def _get(path, params, creds, session=None):
    session = session or requests
    access, secret, _ = creds
    query = urlencode(params)
    headers = {'Authorization': authorization('GET', path, query, access, secret),
               'Content-Type': 'application/json;charset=UTF-8'}
    try:
        r = session.get(BASE + path + ('?' + query if query else ''), headers=headers, timeout=15)
    except requests.RequestException as e:
        raise CoupangAPIError(f'네트워크 오류 ({type(e).__name__})') from None
    if r.status_code != 200:
        try:
            detail = json.dumps(r.json(), ensure_ascii=False)[:300]
        except ValueError:
            detail = ''
        for s in creds[:2]:
            detail = detail.replace(s, '***')
        hint = {401: '키가 틀렸거나, 맥의 시계가 맞지 않음', 403: 'API 권한 없음 또는 허용되지 않은 접속 위치(IP)',
                429: '호출이 너무 잦음'}.get(r.status_code, '')
        raise CoupangAPIError(f'HTTP {r.status_code} {hint} {detail}'.strip())
    return r.json()


def list_my_products(creds, max_per_page=10, session=None):
    """내 판매자 계정에 등록된 상품 목록 조회 (읽기 전용) — 연결 확인용."""
    data = _get(SELLER_PRODUCTS_PATH, {'vendorId': creds[2], 'nextToken': 1, 'maxPerPage': max_per_page},
                creds, session)
    rows = []
    for p in data.get('data') or []:
        rows.append({'상품명': p.get('sellerProductName', ''), '상품ID': p.get('sellerProductId', ''),
                     '상태': p.get('statusName', ''), '등록일': str(p.get('createdAt', ''))[:10]})
    return rows
