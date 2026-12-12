"""네이버 검색광고 API — 키워드 도구(/keywordstool), 읽기 전용.
월간 검색수(PC/모바일)와 경쟁정도를 돌려준다. 광고를 만들거나 돈을 쓰는 기능은 없다.
키는 환경변수 또는 macOS 키체인(서비스 이름 shop-naverad)에서만 읽는다."""
import base64
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time

import requests

BASE = 'https://api.naver.com'
PATH = '/keywordstool'
ENV_API, ENV_SECRET, ENV_CUSTOMER = 'NAVER_AD_API_KEY', 'NAVER_AD_SECRET_KEY', 'NAVER_AD_CUSTOMER_ID'
ENV_NAMES = (ENV_API, ENV_SECRET, ENV_CUSTOMER)
KEYCHAIN_SERVICE = 'shop-naverad'
COMP_SCORE = {'낮음': 1, '중간': 2, '높음': 3}


class NaverAdError(RuntimeError):
    pass


# ------------------------------------------------------------- 키 보관 (쿠팡과 같은 방식)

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
    if set(values) != set(ENV_NAMES) or not all((v or '').strip() for v in values.values()):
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


def credentials(env=None, getter=None):
    env = os.environ if env is None else env
    getter = getter or _keychain_get
    vals = [env.get(k, '').strip() or getter(k) for k in ENV_NAMES]
    return tuple(vals) if all(vals) else None

# ------------------------------------------------------------- API

def signature(timestamp, method, path, secret):
    msg = f'{timestamp}.{method}.{path}'
    return base64.b64encode(hmac.new(secret.encode(), msg.encode(), hashlib.sha256).digest()).decode()


def _num(v):
    """'< 10' 같은 값은 5로(10 미만이라는 뜻) 보고, 표시용 원문은 따로 남긴다."""
    if isinstance(v, (int, float)):
        return v
    s = str(v or '').replace(',', '').strip()
    if s.startswith('<'):
        return 5
    try:
        return float(s)
    except ValueError:
        return 0


def keyword_stats(hints, creds, session=None, now_ms=None):
    """hints: 최대 5개. 입력 키워드 + 연관 키워드의 월간 검색수·경쟁정도 목록."""
    hints = [h.replace(' ', '') for h in hints if h and h.strip()]
    if not hints:
        raise ValueError('키워드를 1개 이상 입력하세요.')
    if len(hints) > 5:
        raise ValueError('한 번에 최대 5개까지 넣을 수 있어요.')
    api, secret, customer = creds
    ts = str(now_ms or int(time.time() * 1000))
    headers = {'X-Timestamp': ts, 'X-API-KEY': api, 'X-Customer': str(customer),
               'X-Signature': signature(ts, 'GET', PATH, secret)}
    session = session or requests
    try:
        r = session.get(BASE + PATH, params={'hintKeywords': ','.join(hints), 'showDetail': '1'},
                        headers=headers, timeout=15)
    except requests.RequestException as e:
        raise NaverAdError(f'네트워크 오류 ({type(e).__name__})') from None
    if r.status_code != 200:
        try:
            detail = json.dumps(r.json(), ensure_ascii=False)[:300]
        except ValueError:
            detail = ''
        for s in (api, secret):
            detail = detail.replace(s, '***')
        hint = {401: '키가 틀렸거나 맥 시계가 맞지 않음', 403: 'API 사용 권한 없음', 429: '호출이 너무 잦음 (잠시 후 다시)'}.get(r.status_code, '')
        raise NaverAdError(f'HTTP {r.status_code} {hint} {detail}'.strip())
    rows = []
    for k in r.json().get('keywordList', []):
        pc, mo = _num(k.get('monthlyPcQcCnt')), _num(k.get('monthlyMobileQcCnt'))
        rows.append({'키워드': k.get('relKeyword', ''), 'PC 검색수': int(pc), '모바일 검색수': int(mo),
                     '월 검색수 합계': int(pc + mo), '경쟁정도': k.get('compIdx', ''),
                     '광고 노출 깊이': k.get('plAvgDepth'),
                     '월 클릭수': round(_num(k.get('monthlyAvePcClkCnt')) + _num(k.get('monthlyAveMobileClkCnt')), 1),
                     '모바일 클릭률(%)': _num(k.get('monthlyAveMobileCtr'))})
    return rows


def niche_rows(rows, min_search=1000, max_search=30000, comps=('낮음', '중간'), must_contain=''):
    """틈새 후보: 검색수가 너무 적지도 많지도 않고, 경쟁정도가 낮거나 중간인 키워드.
    정렬: 경쟁 낮은 순 → 검색수 많은 순. 기준은 사용자가 바꿀 수 있는 가정값."""
    out = [r for r in rows
           if min_search <= r['월 검색수 합계'] <= max_search and r['경쟁정도'] in comps
           and (not must_contain or must_contain.replace(' ', '') in r['키워드'].replace(' ', ''))]
    out.sort(key=lambda r: (COMP_SCORE.get(r['경쟁정도'], 9), -r['월 검색수 합계']))
    return out
