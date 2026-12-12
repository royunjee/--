import json
import os
import sys
from datetime import date

import pytest
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_core as core  # noqa: E402

CREDS = ('MY_ID_123', 'MY_SECRET_456')


def test_calc_profit_example():
    # 19000 - 11000 - 2500 - 500 - 19000*12% (2280) = 2720
    assert core.calc_profit(19000, 11000, 2500, 500, 12.0) == (2720, 14.3)


def test_calc_profit_zero_price():
    assert core.calc_profit(0, 100, 0, 0, 10) == (-100, None)


def test_hypothesis_score():
    assert core.hypothesis_score(6, 4, 6) == 6.0
    assert core.hypothesis_score(10, 0, 10) == 10.0
    assert core.hypothesis_score(0, 10, 0) == 0.0


def test_make_candidate_matches_old_columns():
    r = core.make_candidate('요가복', '쿠팡', 19000, 11000, 2500, 500, 12.0, 6, 4, 6, '중년 여성 요가복')
    assert list(r) == ['상품', '마켓', '판매가', '매입원가', '배송·포장', '반품·기타', '수수료율', '예상순이익',
                       '예상마진율', '수요(가정)', '경쟁(가정)', '노출(가정)', '가설점수(10점)', '확인 검색어']
    assert r['예상순이익'] == 2720 and r['가설점수(10점)'] == 6.0


def test_save_and_load_roundtrip(tmp_path):
    p = tmp_path / 'products.json'
    assert core.load_rows(p) == []
    core.save_rows(p, [{'상품': '요가복'}])
    assert core.load_rows(p) == [{'상품': '요가복'}]
    assert not (tmp_path / 'products.json.tmp').exists()


def test_corrupt_file_is_backed_up_not_lost(tmp_path):
    p = tmp_path / 'products.json'
    p.write_text('{깨진 데이터', encoding='utf-8')
    with pytest.raises(core.CorruptDBError):
        core.load_rows(p)
    backups = list(tmp_path.glob('products.broken-*.json'))
    assert len(backups) == 1 and backups[0].read_text(encoding='utf-8') == '{깨진 데이터'


def test_hub_credentials():
    assert core.hub_credentials({}) is None
    assert core.hub_credentials({core.ENV_ID: 'a', core.ENV_SECRET: ' '}) is None
    assert core.hub_credentials({core.ENV_ID: 'a', core.ENV_SECRET: 'b'}) == ('a', 'b')


def test_build_body_matches_official_format():
    body = core.build_keyword_trend_body('50000007', ['요가복', ' ', '요가바지'], date(2025, 11, 1), date(2026, 10, 31),
                                         'month', 'f', ['40', '50'])
    assert body == {'startDate': '2025-11-01', 'endDate': '2026-10-31', 'timeUnit': 'month', 'category': '50000007',
                    'keyword': [{'name': '요가복', 'param': ['요가복']}, {'name': '요가바지', 'param': ['요가바지']}],
                    'gender': 'f', 'ages': ['40', '50']}


@pytest.mark.parametrize('kwargs', [
    dict(keywords=[]),
    dict(keywords=list('abcdef')),
    dict(category='abc'),
    dict(start=date(2017, 7, 31)),
    dict(start=date(2026, 2, 1), end=date(2026, 1, 1)),
    dict(ages=['45']),
])
def test_build_body_rejects_bad_input(kwargs):
    args = dict(category='50000007', keywords=['요가복'], start=date(2026, 1, 1), end=date(2026, 2, 1))
    args.update(kwargs)
    with pytest.raises(ValueError):
        core.build_keyword_trend_body(**args)


class FakeResp:
    def __init__(self, status, payload):
        self.status_code, self._p = status, payload

    def json(self):
        if isinstance(self._p, Exception):
            raise self._p
        return self._p


class FakeSession:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def post(self, url, json=None, timeout=None, headers=None):
        self.calls.append((url, json, headers))
        if isinstance(self.resp, Exception):
            raise self.resp
        return self.resp


SAMPLE = {'results': [
    {'title': '요가복', 'data': [{'period': f'2026-0{m}-01', 'ratio': v} for m, v in zip(range(1, 7), [40, 50, 60, 80, 90, 100])]},
    {'title': '요가바지', 'data': [{'period': '2026-01-01', 'ratio': 10}]},
]}


def test_fetch_sends_official_headers():
    s = FakeSession(FakeResp(200, SAMPLE))
    body = {'x': 1}
    assert core.fetch_keyword_trend(body, CREDS, session=s) == SAMPLE
    url, sent, headers = s.calls[0]
    assert url == 'https://naverapihub.apigw.ntruss.com/shopping/v1/category/keywords'
    assert sent == body
    assert headers['X-NCP-APIGW-API-KEY-ID'] == CREDS[0] and headers['X-NCP-APIGW-API-KEY'] == CREDS[1]


def test_fetch_error_hides_keys():
    s = FakeSession(FakeResp(401, {'error': f'bad key {CREDS[0]} {CREDS[1]}'}))
    with pytest.raises(core.NaverAPIError) as e:
        core.fetch_keyword_trend({}, CREDS, session=s)
    msg = str(e.value)
    assert '401' in msg and CREDS[0] not in msg and CREDS[1] not in msg


def test_fetch_network_error_hides_keys():
    s = FakeSession(requests.ConnectionError(f'boom {CREDS[1]}'))
    with pytest.raises(core.NaverAPIError) as e:
        core.fetch_keyword_trend({}, CREDS, session=s)
    assert CREDS[1] not in str(e.value)


def test_fetch_non_json_error():
    s = FakeSession(FakeResp(500, ValueError('not json')))
    with pytest.raises(core.NaverAPIError, match='500'):
        core.fetch_keyword_trend({}, CREDS, session=s)


def test_trend_rows_and_summary():
    rows = core.trend_rows(SAMPLE)
    assert len(rows) == 7 and rows[0] == {'키워드': '요가복', '기간': '2026-01-01', '상대값': 40}
    s = core.trend_summary(SAMPLE)
    assert s[0]['키워드'] == '요가복' and s[0]['평균 상대값'] == 70.0
    # 최근 3구간 평균 90 vs 직전 50 → +80%
    assert s[0]['최근 3구간 변화율(%)'] == 80.0
    assert s[1]['최근 3구간 변화율(%)'] is None  # 구간이 부족하면 지어내지 않음


def test_summary_handles_empty():
    assert core.trend_summary({}) == []
    assert core.trend_summary({'results': [{'title': 'x', 'data': []}]})[0]['평균 상대값'] is None
