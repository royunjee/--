import hashlib, hmac, os, sys
from datetime import datetime, timezone
import pytest, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import coupang_api as cp  # noqa: E402

CREDS = ('ACCESS_abc', 'SECRET_xyz', 'A00012345')
NOW = datetime(2026, 11, 12, 1, 2, 3, tzinfo=timezone.utc)


def test_signed_date_format():
    assert cp.signed_date(NOW) == '261112T010203Z'


def test_authorization_matches_spec():
    q = 'vendorId=A00012345&nextToken=1&maxPerPage=10'
    h = cp.authorization('get', cp.SELLER_PRODUCTS_PATH, q, 'AK', 'SK', NOW)
    msg = '261112T010203Z' + 'GET' + cp.SELLER_PRODUCTS_PATH + q
    sig = hmac.new(b'SK', msg.encode(), hashlib.sha256).hexdigest()
    assert h == f'CEA algorithm=HmacSHA256, access-key=AK, signed-date=261112T010203Z, signature={sig}'


NOKC = lambda name: ''  # noqa: E731  키체인 없음


def test_credentials_and_missing():
    assert cp.credentials({}, getter=NOKC) is None
    assert cp.missing_env({cp.ENV_ACCESS: 'a'}, getter=NOKC) == [cp.ENV_SECRET, cp.ENV_VENDOR]
    env = {cp.ENV_ACCESS: 'a', cp.ENV_SECRET: 'b', cp.ENV_VENDOR: 'c'}
    assert cp.credentials(env, getter=NOKC) == ('a', 'b', 'c')


def test_keychain_fallback_and_env_priority():
    kc = {cp.ENV_ACCESS: 'kA', cp.ENV_SECRET: 'kS', cp.ENV_VENDOR: 'A001'}
    assert cp.credentials({}, getter=kc.get) == ('kA', 'kS', 'A001')
    # 환경변수가 있으면 환경변수 우선
    assert cp.credentials({cp.ENV_VENDOR: 'A999'}, getter=kc.get) == ('kA', 'kS', 'A999')
    src = cp.credential_sources({cp.ENV_VENDOR: 'A999'}, getter=kc.get)
    assert src == {cp.ENV_ACCESS: '키체인', cp.ENV_SECRET: '키체인', cp.ENV_VENDOR: '환경변수'}
    assert cp.credentials({}, use_keychain=False, getter=kc.get) is None


class Done:
    def __init__(s, code=0, out=''): s.returncode, s.stdout = code, out


def test_keychain_get_uses_security(monkeypatch):
    monkeypatch.setattr(cp, 'keychain_available', lambda: True)
    calls = []
    def run(cmd, **k):
        calls.append(cmd); return Done(0, 'VALUE\n')
    assert cp._keychain_get(cp.ENV_SECRET, run=run) == 'VALUE'
    assert calls[0][:2] == ['security', 'find-generic-password'] and cp.KEYCHAIN_SERVICE in calls[0]
    assert cp._keychain_get(cp.ENV_SECRET, run=lambda c, **k: Done(44)) == ''


def test_keychain_save_validates_and_calls(monkeypatch):
    calls = []
    run = lambda cmd, **k: calls.append(cmd) or Done(0)  # noqa: E731
    with pytest.raises(ValueError):
        cp.keychain_save({cp.ENV_ACCESS: 'a', cp.ENV_SECRET: '', cp.ENV_VENDOR: 'A1'}, run=run)
    assert calls == []  # 하나라도 비면 아무것도 저장 안 함
    cp.keychain_save({cp.ENV_ACCESS: ' a ', cp.ENV_SECRET: 's', cp.ENV_VENDOR: 'A1'}, run=run)
    assert len(calls) == 3 and all(c[:3] == ['security', 'add-generic-password', '-U'] for c in calls)
    assert calls[0][-1] == 'a'
    with pytest.raises(RuntimeError):
        cp.keychain_save({cp.ENV_ACCESS: 'a', cp.ENV_SECRET: 's', cp.ENV_VENDOR: 'A1'}, run=lambda c, **k: Done(1))


class R:
    def __init__(s, code, p): s.status_code, s.p = code, p
    def json(s):
        if isinstance(s.p, Exception): raise s.p
        return s.p


class S:
    def __init__(s, r): s.r, s.calls = r, []
    def get(s, url, headers=None, timeout=None):
        s.calls.append((url, headers))
        if isinstance(s.r, Exception): raise s.r
        return s.r


def test_list_products_read_only_get():
    s = S(R(200, {'code': 'SUCCESS', 'data': [{'sellerProductName': '요가복', 'sellerProductId': 1,
                                               'statusName': '승인완료', 'createdAt': '2026-10-01T10:00:00'}]}))
    rows = cp.list_my_products(CREDS, session=s)
    assert rows == [{'상품명': '요가복', '상품ID': 1, '상태': '승인완료', '등록일': '2026-10-01'}]
    url, headers = s.calls[0]
    assert url.startswith(cp.BASE + cp.SELLER_PRODUCTS_PATH + '?vendorId=A00012345')
    assert headers['Authorization'].startswith('CEA algorithm=HmacSHA256, access-key=ACCESS_abc')
    assert 'SECRET_xyz' not in headers['Authorization']


def test_empty_data():
    assert cp.list_my_products(CREDS, session=S(R(200, {'data': None}))) == []


@pytest.mark.parametrize('resp', [R(401, {'message': 'bad ACCESS_abc SECRET_xyz'}), R(500, ValueError()),
                                  requests.ConnectionError('SECRET_xyz')])
def test_errors_hide_keys(resp):
    with pytest.raises(cp.CoupangAPIError) as e:
        cp.list_my_products(CREDS, session=S(resp))
    assert 'SECRET_xyz' not in str(e.value) and 'ACCESS_abc' not in str(e.value)


def test_vendor_id_kept_in_error():
    with pytest.raises(cp.CoupangAPIError) as e:
        cp.list_my_products(CREDS, session=S(R(400, {'message': '업체[A00012345] 오류'})))
    assert 'A00012345' in str(e.value)


def test_no_write_functions():
    src = open(cp.__file__, encoding='utf-8').read()
    assert 'session.post' not in src and 'session.put' not in src and 'session.delete' not in src
