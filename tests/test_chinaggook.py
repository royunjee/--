import os, sys
from datetime import date
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import chinaggook as cg
import bridge
from sourcing import DEFAULTS

S = dict(DEFAULTS, apply_duty=False)


def test_template_from_example():
    t = cg.template_from_example('https://1688.domeggook.com/main/search?sw=%EC%9A%94%EA%B0%80%EB%B3%B5&pg=1', '요가복')
    assert t == 'https://1688.domeggook.com/main/search?sw={kw}&pg=1'
    assert cg.search_url(t, '빅사이즈 레깅스').startswith('https://1688.domeggook.com/main/search?sw=%EB%B9%85')
    assert cg.search_url(t, '레깅스').endswith('#sd-supply=%EB%A0%88%EA%B9%85%EC%8A%A4')
    assert cg.template_from_example('https://x.com/s?q=a+b', 'a b') == 'https://x.com/s?q={kw}'
    with pytest.raises(ValueError):
        cg.template_from_example('https://x.com/s?q=abc', '요가복')
    with pytest.raises(ValueError):
        cg.template_from_example('주소 아님', '요가복')
    assert cg.search_url('', '요가복') == ''


def test_clean_items_drops_bad_and_duplicates():
    got = cg.clean_items([{'title': '요가복 세트', 'krw': '5,132', 'url': 'https://1688.domeggook.com/1'},
                          {'title': '요가복 세트', 'krw': 5132, 'url': 'https://1688.domeggook.com/1'},
                          {'title': '', 'cny': 3, 'url': 'https://a/2'}, {'title': '가격없음', 'url': 'https://a/3'},
                          {'title': '레깅스', 'cny': 21.5, 'url': 'javascript:void(0)'}, 'x'])
    assert len(got) == 1 and got[0]['원화'] == 5132 and got[0]['위안'] is None


def test_costs_and_cheaper_agent():
    cny = 30
    assert cg.agent_goods(cny, 'chinaggook', S) == round(30 * 205.27)
    assert cg.agent_goods(cny, 'imspeed', S) == round(30 * 217)
    assert cg.agent_cost(cny, 'chinaggook', S) == round(30 * 205.27) + 4000 + 500 + 2200 + 600
    s2 = dict(S, cg_fee_pct=10)          # 차이나꾹 수수료가 크면 아이엠스피드가 더 쌈
    assert cg.agent_goods(cny, 'chinaggook', s2) > cg.agent_goods(cny, 'imspeed', s2)
    assert cg.agent_cost(cny, 'chinaggook', dict(S, use_rg=False)) == round(30 * 205.27) + 4500 + 3000 + 600
    assert cg.unit_cny({'원화': 5132}, S) == round(5132 / 205.27, 2)


def test_build_rows(tmp_path):
    p = tmp_path / 's.json'
    cg.remember_supply(p, '빅사이즈 요가복', [{'title': 'A 요가복', 'cny': 30, 'url': 'https://1688.domeggook.com/a', 'orig': 'https://detail.1688.com/offer/1.html'},
                                       {'title': 'B 요가복', 'cny': 80, 'url': 'https://1688.domeggook.com/b'}])
    prices = {'빅사이즈요가복': {'판매가': 25000, '출처': '쿠팡 분석', 'date': 'd', '키워드': '빅사이즈 요가복', '리뷰 중간값': 120, '광고 비중(%)': 30}}
    kws = [{'키워드': '빅사이즈 요가복', '출처': '네이버 틈새', '월 검색수': 8000, '경쟁': '중간'}, {'키워드': '요가 레깅스'}]
    rows, no_s, no_p = cg.build_rows(kws, cg.load_supply(p), prices, S)
    assert no_s == ['요가 레깅스'] and no_p == ['요가 레깅스']
    a = rows[0]
    assert a['상품명'] == 'A 요가복' and a['분류'] == '🟢 우선 검토' and a['추천 구매처'] == '차이나꾹'
    assert a['1개당 순이익'] == 25000 - round(30 * 205.27) - 4000 - 2200 - 500 - 600 - 3000
    assert a['10벌 이익'] == a['1개당 순이익'] * 10 and a['신뢰도'] == '높음' and 0 < a['총점'] <= 100
    assert a['목표이익 판매가'] % 100 == 0
    assert rows[1]['분류'] == '🔴 제외'
    rows2, _, _ = cg.build_rows(kws, cg.load_supply(p), {}, S)       # 시세 모르면 지어내지 않음
    assert all(r['분류'] == '⚪ 보류' and r['판매가'] is None for r in rows2)
    assert all(r['총점'] <= 75 for r in rows2)                         # 자료 부족 → 점수 상한
    assert cg.supply_for(cg.load_supply(p), '빅사이즈요가복', today_only=True)['date'] == date.today().isoformat()


def test_auto_keywords_mix_and_dedupe():
    imported = [{'키워드': '빅사이즈 요가복', '검색량': 5000, '경쟁강도': '낮음'}, {'키워드': '요가 바지', '검색량': 900, '경쟁강도': '높음'}]
    prices = {'x': {'키워드': '요가 브라탑', 'date': '2026-11-10', '판매가': 9000}}
    kws, errs = cg.auto_keywords(['요가복'], None, imported, prices, per_cat=3)
    names = [k['키워드'] for k in kws]
    assert names[0] == '빅사이즈 요가복' and '요가 브라탑' in names and len(names) == len(set(n.replace(' ', '') for n in names))
    assert not errs
    def bad(*a, **k):
        raise RuntimeError('x')
    kws2, errs2 = cg.auto_keywords(['요가복'], ('a', 'b', '1'), [], {}, stats_fn=bad)
    assert errs2 and kws2 == []


def test_bridge_supply(tmp_path):
    code, r = bridge.handle('/supply', {'keyword': '요가복', 'items': [{'title': '요가복 세트', 'krw': 5132, 'url': 'https://1688.domeggook.com/1'}]}, tmp_path)
    assert code == 200 and r['saved'] == 1
    assert cg.load_supply(tmp_path / 'supply_finds.json')['요가복']['items'][0]['원화'] == 5132
    assert bridge.handle('/supply', {'keyword': '', 'items': []}, tmp_path)[0] == 400


def test_duty_moq_breakeven_match(tmp_path):
    s = dict(DEFAULTS)                      # 관세 13% + 수입부가세 10% 가정
    duty, vat = cg.duty_parts(30, 'chinaggook', s)
    cif = 30 * 205.27 + 4000
    assert duty == round(cif * 0.13) and vat == round((cif + cif * 0.13) * 0.10)
    assert cg.agent_goods(30, 'chinaggook', s) == round(30 * 205.27 + duty + vat)
    p = tmp_path / 's.json'
    cg.remember_supply(p, '중년 여성 요가복', [{'title': '중년 여성 요가복 세트', 'cny': 30, 'moq': 2, 'url': 'https://1688.domeggook.com/a'},
                                         {'title': '남성 반바지', 'cny': 30, 'url': 'https://1688.domeggook.com/b'}])
    prices = {'중년여성요가복': {'판매가': 29000, '출처': '쿠팡 분석', 'date': 'd'}}
    rows, _, _ = cg.build_rows([{'키워드': '중년 여성 요가복'}], cg.load_supply(p), prices, s)
    a = next(r for r in rows if r['상품명'].startswith('중년'))
    b = next(r for r in rows if r['상품명'].startswith('남성'))
    assert a['MOQ'] == 2 and a['최소 주문액(원)'] == 2 * a['차이나꾹 원가'] and b['MOQ'] == '미확인'
    assert a['매칭도(%)'] == 100 and b['매칭도(%)'] == 0
    import profit as pf
    be = a['손익분기 판매가']
    assert pf.from_settings(be, a['차이나꾹 원가'], s)['순이익'] >= 0 > pf.from_settings(be - 100, a['차이나꾹 원가'], s)['순이익']
    assert a['판매량'].startswith('미확인') and a['시세 상태'] == '실데이터(확장)'
