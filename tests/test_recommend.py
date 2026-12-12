import os, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import recommend as rc  # noqa: E402
import sourcing as src  # noqa: E402

S = dict(src.DEFAULTS)


def stats(seeds, creds):
    return [{'키워드': '빅사이즈요가복', '월 검색수 합계': 5000, '경쟁정도': '낮음'},
            {'키워드': '요가복', '월 검색수 합계': 99000, '경쟁정도': '높음'},
            {'키워드': '중년여성요가복', '월 검색수 합계': 3000, '경쟁정도': '중간'}]


def search(kw, key, market, size, sort):
    return ([{'상품명': f'{kw} A', '공급가': 9000, '배송비': 3000, '최소구매수량': 1, '사진': '', '주소': f'u/{kw}/a', '사업자전용': False},
             {'상품명': f'{kw} B', '공급가': 15000, '배송비': 0, '최소구매수량': 1, '사진': '', '주소': f'u/{kw}/b', '사업자전용': False}], 2)


def test_remember_and_price_for(tmp_path):
    p = tmp_path / 'mp.json'
    rc.remember_price(p, '빅사이즈 요가복', {'추천 판매가': 22000, '중간 가격': 22100, '경쟁 강도': '중간'})
    assert rc.price_for(rc.load_prices(p), '빅사이즈요가복')['판매가'] == 22000   # 띄어쓰기 무시
    rc.remember_price(p, '레깅스', manual_price=15000)
    assert rc.price_for(rc.load_prices(p), '레깅스')['출처'] == '직접 입력'
    rc.remember_price(p, 'x', {'추천 판매가': None})
    assert rc.price_for(rc.load_prices(p), 'x') is None


def test_build_today_uses_only_known_prices(tmp_path):
    prices = {'빅사이즈요가복': {'판매가': 22000, '출처': '쿠팡 분석', 'date': '2026-11-12'}}
    rows, errs = rc.build_today(['요가복'], ('a', 'b', '1'), 'K', S, prices, per_cat=2, stats_fn=stats, search_fn=search)
    assert not errs
    kws = {r['키워드'] for r in rows}
    assert kws == {'빅사이즈요가복', '중년여성요가복'}            # 틈새만 (경쟁 높은 '요가복' 제외)
    top = rows[0]
    # 9000+3000+500=12500 → 22000 판매: 22000-12500-2640=6860 (31.2%)
    assert top['판정'] == '✅ 팔 만해요' and top['1개당 순이익'] == 6860 and top['판매가 근거'].startswith('쿠팡 분석')
    unknown = [r for r in rows if r['키워드'] == '중년여성요가복']
    assert all(r['판정'] == '🔎 시세 확인 필요' and r['판매가'] is None and r['1개당 순이익'] is None for r in unknown)


def test_apply_prices_recomputes():
    rows, _ = rc.build_today(['요가복'], ('a', 'b', '1'), 'K', S, {}, per_cat=1, stats_fn=stats, search_fn=search)
    assert all(r['판정'] == '🔎 시세 확인 필요' for r in rows)
    out = rc.apply_prices(rows, {'빅사이즈요가복': {'판매가': 20000, '출처': '직접 입력', 'date': 'd'}}, S)
    assert out[0]['판정'] == '✅ 팔 만해요' and out[0]['판매가'] == 20000


def test_without_naver_key_uses_preset_and_needs_dg_key():
    rows, _ = rc.build_today(['요가복'], None, 'K', S, {}, per_cat=2, search_fn=search)
    assert {r['키워드'] for r in rows} == set(src.PRESETS['요가복'][:2]) and rows[0]['경쟁'] == '키 없음'
    with pytest.raises(ValueError):
        rc.build_today(['요가복'], None, '', S, {})


def test_errors_are_collected_not_crash():
    def bad(*a, **k): raise RuntimeError('boom')
    rows, errs = rc.build_today(['요가복'], ('a', 'b', '1'), 'K', S, {}, stats_fn=bad, search_fn=search)
    assert rows == [] and errs and '요가복' in errs[0]


def test_needs_refresh_and_helper_finds():
    assert rc.needs_refresh(None) and rc.needs_refresh({'made': '2026-11-11 09:00'}, '2026-11-12')
    assert not rc.needs_refresh({'made': '2026-11-12 08:00'}, '2026-11-12')
    rows = [{'출처': '1688(도우미)', '상태': '담김', '마진율(%)': 25, '1개당 순이익': 4000, '상품명': 'a'},
            {'출처': '1688(도우미)', '상태': '담김', '마진율(%)': 31, '1개당 순이익': 6000, '상품명': 'b'},
            {'출처': '1688(도우미)', '상태': '주문함', '마진율(%)': 40, '1개당 순이익': 9000, '상품명': 'c'},
            {'출처': '도매매', '상태': '담김', '마진율(%)': 40, '1개당 순이익': 9000, '상품명': 'd'},
            {'출처': '1688(도우미)', '상태': '담김', '마진율(%)': 10, '1개당 순이익': 900, '상품명': 'e'}]
    assert [r['상품명'] for r in rc.helper_finds(rows, 20)] == ['b', 'a']
