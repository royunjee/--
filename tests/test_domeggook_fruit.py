import os, sys
import pytest, requests
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import domeggook as dg  # noqa: E402
import fruit  # noqa: E402
import keystore  # noqa: E402
import sourcing as src  # noqa: E402


class R:
    def __init__(s, c, p, text=''): s.status_code, s.p, s.text = c, p, text
    def json(s):
        if isinstance(s.p, Exception): raise s.p
        return s.p


class S:
    def __init__(s, r): s.r, s.calls = r, []
    def get(s, url, params=None, timeout=None):
        s.calls.append((url, params))
        if isinstance(s.r, Exception): raise s.r
        return s.r


DG = {'domeggook': {'header': {'numberOfItems': '1234'}, 'list': {'item': [
    {'no': '1', 'title': '여성 요가복 세트', 'price': '9,800', 'thumb': 't1', 'url': 'u1', 'unitQty': '1',
     'deli': {'who': 'P', 'fee': '3000'}, 'market': {'domeggook': 'true', 'supply': 'true'}},
    {'no': '2', 'title': '요가복 무료배송', 'price': '12000', 'thumb': 't2', 'url': 'u2', 'unitQty': '10',
     'deli': {'who': 'S', 'fee': '3000'}, 'comOnly': 'true'},
    {'no': '3', 'title': '가격없음', 'price': '0'}]}}}


def test_search_params_and_parse():
    s = S(R(200, DG))
    items, total = dg.search('요가복', 'KEY1', 'supply', 50, 'se', session=s)
    url, p = s.calls[0]
    assert url == 'https://domeggook.com/ssl/api/'
    assert p['ver'] == '4.1' and p['mode'] == 'getItemList' and p['market'] == 'supply' and p['kw'] == '요가복' and p['om'] == 'json'
    assert total == 1234 and len(items) == 2
    assert items[0]['공급가'] == 9800 and items[0]['배송비'] == 3000 and items[0]['도매매 판매']
    assert items[1]['배송비'] == 0 and items[1]['최소구매수량'] == 10 and items[1]['사업자전용']


def test_search_single_item_dict():
    one = {'domeggook': {'list': {'item': {'no': '9', 'title': 'x', 'price': '5000', 'deli': {}}}}}
    items, _ = dg.search('x', 'K', session=S(R(200, one)))
    assert len(items) == 1


@pytest.mark.parametrize('resp,err', [(R(500, {}), 'HTTP 500'), (R(200, ValueError()), '응답'),
                                      (R(200, {'domeggook': {'errors': {'msg': 'bad K'}}}), '도매꾹 오류'),
                                      (requests.Timeout(), '네트워크')])
def test_search_errors(resp, err):
    with pytest.raises(dg.DomeError, match=err):
        dg.search('x', 'K', session=S(resp))


def test_search_error_hides_key():
    with pytest.raises(dg.DomeError) as e:
        dg.search('x', 'SECRETKEY', session=S(R(200, {'domeggook': {'errors': {'msg': 'invalid SECRETKEY'}}})))
    assert 'SECRETKEY' not in str(e.value)


def test_rank_with_and_without_sell_price():
    items, _ = dg.search('요가복', 'K', session=S(R(200, DG)))
    s = dict(src.DEFAULTS)
    r = dg.rank(items, 22000, s)
    # 9800+3000+500=13300 → 22000 판매: 22000-13300-2640=6060 (27.5%)
    top = [x for x in r if x['공급가'] == 9800][0]
    assert top['총원가'] == 13300 and top['1개당 순이익'] == 6060 and top['판정'] == '✅ 팔 만해요'
    r2 = dg.rank(items, 0, s)
    assert all(x['판매가'] > 0 for x in r2)


def test_fruit_cost_and_plan():
    c = fruit.fruit_cost(30000, 5, 2, 10, 1500, 4000)
    # 30000/5*2 = 12000 /0.9 = 13333
    assert c['과일 원가'] == 13333 and c['총원가'] == 18833
    p = fruit.fruit_price_plan(c['총원가'], 12, 20)
    assert p['추천 판매가'] == 27700 and p['판매가'] == 27700
    with pytest.raises(ValueError):
        fruit.fruit_cost(1, 0, 1, 0, 0, 0)


def test_probe_finds_records_and_hides_key():
    data = {'response': {'body': {'items': {'item': [{'a': 1, 'b': 2}, {'a': 3, 'b': 4}]}}}}
    recs = fruit.probe_kat('KEY', '2026-11-11', session=S(R(200, data)))
    assert recs == [{'a': 1, 'b': 2}, {'a': 3, 'b': 4}]
    with pytest.raises(fruit.FruitAPIError) as e:
        fruit.probe_kat('KEYXYZ', 'd', session=S(R(401, {}, text='bad KEYXYZ')))
    assert 'KEYXYZ' not in str(e.value)


def test_keystore_env_first_and_save_validation():
    assert keystore.get('svc', 'X', env={'X': ' v '}) == 'v'
    with pytest.raises(ValueError):
        keystore.save('svc', {'X': ''}, run=lambda *a, **k: None)


def test_rank_quotes():
    q = [{'공급처': 'A', '품목': '배', '중량(kg)': 5, '공급가(원)': 20000, '배송비 포함': '포함', '별도 배송비(원)': 0, '판매가(원)': 0},
         {'공급처': 'B', '품목': '배', '중량(kg)': 5, '공급가(원)': 15000, '배송비 포함': False, '별도 배송비(원)': 3500, '판매가(원)': 25000},
         {'공급처': '', '공급가(원)': 1000}, {'공급처': 'C', '공급가(원)': 'abc'}]
    r = fruit.rank_quotes(q, 12, 20, 500)
    assert [x['공급처'] for x in r] == ['B', 'A'] or [x['공급처'] for x in r] == ['A', 'B']
    b = [x for x in r if x['공급처'] == 'B'][0]
    assert b['1건 원가'] == 19000 and b['kg당 원가'] == 3800 and b['판매가 출처'] == '입력'
    a = [x for x in r if x['공급처'] == 'A'][0]
    assert a['판매가 출처'] == '추천(목표 마진)' and a['판정'] == '✅ 팔 만해요'
    assert len(r) == 2


def test_suppliers_have_links():
    assert all(s['주소'].startswith('http') for s in fruit.SUPPLIERS) and len(fruit.SUPPLIERS) >= 5
