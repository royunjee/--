import base64, hashlib, hmac, os, sys
import pytest, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import naver_ad as nad  # noqa: E402

CREDS = ('APIKEY_1', 'SECRET_2', '1234567')


def test_signature_spec():
    expect = base64.b64encode(hmac.new(b'S', b'1700000000000.GET./keywordstool', hashlib.sha256).digest()).decode()
    assert nad.signature('1700000000000', 'GET', '/keywordstool', 'S') == expect


class R:
    def __init__(s, c, p): s.status_code, s.p = c, p
    def json(s):
        if isinstance(s.p, Exception): raise s.p
        return s.p


class S:
    def __init__(s, r): s.r, s.calls = r, []
    def get(s, url, params=None, headers=None, timeout=None):
        s.calls.append((url, params, headers))
        if isinstance(s.r, Exception): raise s.r
        return s.r


DATA = {'keywordList': [
    {'relKeyword': '요가복', 'monthlyPcQcCnt': 12000, 'monthlyMobileQcCnt': 80000, 'compIdx': '높음', 'plAvgDepth': 15},
    {'relKeyword': '중년여성요가복', 'monthlyPcQcCnt': 400, 'monthlyMobileQcCnt': 2600, 'compIdx': '중간', 'plAvgDepth': 9},
    {'relKeyword': '빅사이즈요가복', 'monthlyPcQcCnt': '1,000', 'monthlyMobileQcCnt': 4000, 'compIdx': '낮음', 'plAvgDepth': 5},
    {'relKeyword': '요가복세트특가', 'monthlyPcQcCnt': '< 10', 'monthlyMobileQcCnt': '< 10', 'compIdx': '낮음'},
]}


def test_keyword_stats_request_and_parse():
    s = S(R(200, DATA))
    rows = nad.keyword_stats(['요가복', ' 중년 여성 요가복 '], CREDS, session=s, now_ms=1700000000000)
    url, params, headers = s.calls[0]
    assert url == 'https://api.naver.com/keywordstool'
    assert params == {'hintKeywords': '요가복,중년여성요가복', 'showDetail': '1'}
    assert headers['X-API-KEY'] == 'APIKEY_1' and headers['X-Customer'] == '1234567'
    assert headers['X-Signature'] == nad.signature('1700000000000', 'GET', '/keywordstool', 'SECRET_2')
    assert 'SECRET_2' not in str(headers)
    assert rows[2]['월 검색수 합계'] == 5000 and rows[3]['월 검색수 합계'] == 10


def test_niche_filter_and_sort():
    rows = nad.keyword_stats(['요가복'], CREDS, session=S(R(200, DATA)))
    n = nad.niche_rows(rows)
    assert [r['키워드'] for r in n] == ['빅사이즈요가복', '중년여성요가복']
    assert nad.niche_rows(rows, must_contain='중년 여성')[0]['키워드'] == '중년여성요가복'


@pytest.mark.parametrize('hints', [[], [' '], list('abcdef')])
def test_bad_hints(hints):
    with pytest.raises(ValueError):
        nad.keyword_stats(hints, CREDS, session=S(R(200, DATA)))


@pytest.mark.parametrize('resp', [R(401, {'title': 'bad SECRET_2 APIKEY_1'}), R(500, ValueError()), requests.Timeout('APIKEY_1')])
def test_errors_hide_keys(resp):
    with pytest.raises(nad.NaverAdError) as e:
        nad.keyword_stats(['요가복'], CREDS, session=S(resp))
    assert 'SECRET_2' not in str(e.value) and 'APIKEY_1' not in str(e.value)


def test_credentials_env_and_keychain():
    kc = dict(zip(nad.ENV_NAMES, CREDS))
    assert nad.credentials({}, getter=lambda n: '') is None
    assert nad.credentials({}, getter=kc.get) == CREDS


def test_keychain_save_requires_all():
    with pytest.raises(ValueError):
        nad.keychain_save({nad.ENV_API: 'a', nad.ENV_SECRET: '', nad.ENV_CUSTOMER: '1'}, run=lambda *a, **k: None)


def test_no_write_calls():
    src = open(nad.__file__, encoding='utf-8').read()
    assert 'session.post' not in src and 'session.put' not in src and 'session.delete' not in src
