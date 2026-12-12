import json, os, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sourcing as src  # noqa: E402

PAGE_TEXT = """女士瑜伽服套装 宽松大码
价格
¥ 35.00
¥32.50
颜色
黑色
灰色
藏青色
尺码
M
L
XL
2XL
库存 9999
"""
CLIP = json.dumps({'source': '1688-bookmarklet', 'url': 'https://detail.1688.com/offer/712345678901.html?spm=x',
                   'title': '女士瑜伽服套装 宽松大码 - 阿里巴巴', 'image': '//cbu01.alicdn.com/img/ibank/O1.jpg_400x400.jpg',
                   'images': ['https://cbu01.alicdn.com/img/ibank/O1.jpg', 'https://cbu01.alicdn.com/img/ibank/O2.png_.webp',
                              'https://cbu01.alicdn.com/sprite.gif'], 'text': PAGE_TEXT}, ensure_ascii=False)


def test_parse_bookmarklet_json():
    it = src.parse_clipboard(CLIP)
    assert it['is_1688'] and it['offer_id'] == '712345678901'
    assert it['title_cn'] == '女士瑜伽服套装 宽松大码'
    assert it['price_candidates'][:2] == [35.0, 32.5]
    assert it['images'] == ['https://cbu01.alicdn.com/img/ibank/O1.jpg', 'https://cbu01.alicdn.com/img/ibank/O2.png']
    assert it['options']['颜色'] == ['黑色', '灰色', '藏青色']
    assert it['options']['尺码'] == ['M', 'L', 'XL', '2XL']


def test_parse_plain_text_fallback():
    it = src.parse_clipboard(PAGE_TEXT)
    assert not it['is_1688'] and 35.0 in it['price_candidates']


@pytest.mark.parametrize('raw', ['', '   ', '{"url": "cut'])
def test_parse_errors(raw):
    with pytest.raises(src.ParseError):
        src.parse_clipboard(raw)


def test_prices_yuan_variants():
    assert src.extract_prices('￥12.5 / 8元 / 价格：20') == [12.5, 8.0, 20.0]


def test_landed_cost_and_price():
    c = src.landed_cost(30, 1, 200, 2, 1000, 4000, 10, 500)
    # 상품 6000 + 중국배송 400 + 대행 1000 + 국제 4000 + 관세 (6400*10%=640) + 기타 500
    assert c['총원가(원)'] == 12540 and c['관부가세(원)'] == 640
    # 12540 / (1 - 0.12 - 0.20) = 18441.2 → 18500
    assert src.suggest_price(12540, 12, 20) == 18500
    assert src.suggest_price(10000, 60, 40) is None
    p, m = src.profit_at(18500, 12540, 12)
    assert p == 3740 and m == 20.2


def test_bookmarklet_is_single_line_js():
    assert src.BOOKMARKLET.startswith('javascript:') and '\n' not in src.BOOKMARKLET
    assert 'fetch(' not in src.BOOKMARKLET and 'XMLHttpRequest' not in src.BOOKMARKLET  # 외부 전송 없음


class _R:
    def __init__(s, c, p): s.status_code, s.p = c, p
    def json(s): return s.p


class _S:
    def __init__(s, seq): s.seq, s.urls = list(seq), []
    def get(s, url, timeout=None):
        s.urls.append(url)
        r = s.seq.pop(0)
        if isinstance(r, Exception): raise r
        return r


def test_fetch_rate_first_ok():
    s = _S([_R(200, {'date': '2026-11-11', 'rates': {'KRW': 201.37}})])
    assert src.fetch_cny_krw(s) == (201.37, '2026-11-11', '유럽중앙은행(ECB) 기준 · Frankfurter')


def test_fetch_rate_falls_back_then_none():
    s = _S([ConnectionError('x'), _R(200, {'rates': {'KRW': 199.0}, 'date': 'd'})])
    assert src.fetch_cny_krw(s)[0] == 199.0 and len(s.urls) == 2
    assert src.fetch_cny_krw(_S([_R(500, {}), _R(200, {'rates': {}})])) is None


def test_settings_roundtrip(tmp_path):
    p = tmp_path / 'settings.json'
    s = src.load_settings(p)
    assert s == src.DEFAULTS
    s['fee_pct'] = 10.8
    src.save_settings(p, s)
    assert src.load_settings(p)['fee_pct'] == 10.8
    p.write_text('broken', encoding='utf-8')
    assert src.load_settings(p) == src.DEFAULTS


def test_auto_calc_and_verdict():
    s = dict(src.DEFAULTS, rate_add_pct=2.0)
    c = src.auto_calc(30, 200, s)
    assert c['적용 환율'] == 204.0
    assert c['cost']['총원가(원)'] == round(30 * 204) + 4000 + 500
    assert src.verdict(c['예상마진율'], 20)[0] == '✅ 팔 만해요'
    assert src.verdict(10, 20)[0] == '⚠️ 마진 낮음'
    assert src.verdict(-3, 20)[0] == '❌ 손해' and src.verdict(None, 20)[1] == 'error'


LIST_CLIP = json.dumps({'source': '1688-bookmarklet', 'url': 'https://s.1688.com/selloffer/offer_search.htm?keywords=x',
    'title': '女士瑜伽服 - 1688', 'images': [], 'text': '',
    'offers': [
        {'id': '111111', 'url': 'https://detail.1688.com/offer/111111.html', 'text': '女士瑜伽服套装 宽松大码 速干\n¥28.50\n已售1000+件', 'img': '//cbu01.alicdn.com/a.jpg_220x220.jpg'},
        {'id': '222222', 'url': 'https://detail.1688.com/offer/222222.html', 'text': '高端瑜伽服 品牌款 加厚面料\n¥168.00', 'img': ''},
        {'id': '333333', 'url': 'https://detail.1688.com/offer/333333.html', 'text': '한국어 번역 요가복 세트 여성용\n₩5,980', 'img': ''},
        {'id': '444444', 'url': 'https://detail.1688.com/offer/444444.html', 'text': 'no price here', 'img': ''},
    ]}, ensure_ascii=False)


def test_parse_list_page():
    it = src.parse_clipboard(LIST_CLIP)
    assert it['mode'] == 'list' and len(it['offers']) == 3
    o = it['offers'][0]
    assert o['title'] == '女士瑜伽服套装 宽松大码 速干' and o['price_cny'] == 28.5
    assert o['img'] == 'https://cbu01.alicdn.com/a.jpg'
    assert it['offers'][2]['price_krw'] == 5980 and it['offers'][2]['price_cny'] is None


def test_detail_page_stays_detail():
    assert src.parse_clipboard(CLIP)['mode'] == 'detail'


def test_rank_offers_orders_by_verdict_then_profit():
    it = src.parse_clipboard(LIST_CLIP)
    rows = src.rank_offers(it['offers'], 200.0, dict(src.DEFAULTS))
    assert len(rows) == 3
    assert rows[0]['판정'] == '✅ 팔 만해요'
    assert rows[0]['1개당 순이익'] >= rows[1]['1개당 순이익']
    krw_row = [r for r in rows if r['_id'] == '333333'][0]
    assert krw_row['가격 출처'] == '원화→위안 환산' and krw_row['매입가(위안)'] == 29.9


def test_search_url_encodes():
    u = src.search_url('女士 瑜伽服')
    assert u.startswith('https://s.1688.com/selloffer/offer_search.htm?') and '%E5%A5%B3' in u and ' ' not in u


def test_to_chinese():
    assert src.to_chinese('중년 여성 요가복') == '中老年 女士 瑜伽服'
    assert src.to_chinese('빅사이즈요가복') == '大码 瑜伽服'
    assert src.to_chinese('모르는단어') == '모르는단어'


def test_max_purchase_and_consistency():
    s = dict(src.DEFAULTS)  # 수수료12 목표20 국제4000 예비500
    m = src.max_purchase_cny(22000, 200, s)
    # 22000*0.68 - 4500 = 10460 → /200 = 52.3
    assert m == 52.3
    # 그 매입가로 사면 마진이 정확히 목표치 근처
    cost = src.auto_calc(m, 200, s)['cost']['총원가(원)']
    p, mg = src.profit_at(22000, cost, 12)
    assert abs(mg - 20) < 0.2
    assert src.max_purchase_cny(5000, 200, s) == 0.0


def test_presets_and_urls():
    assert all(1 <= len(v) <= 5 for v in src.PRESETS.values())
    assert src.coupang_search_url('요가 복').startswith('https://www.coupang.com/np/search?q=%EC%9A%94')


FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures')


def test_coupang_clip_from_real_browser():
    # 헤드리스 크롬에서 북마크 코드를 실제로 실행해 얻은 복사 내용
    it = src.parse_clipboard(open(os.path.join(FIX, 'coupang_clip.json'), encoding='utf-8').read())
    assert it['mode'] == 'coupang'
    by = {c['판매가']: c for c in it['coupang']}
    assert set(by) == {22900, 18500, 59000, 12900}      # 할인 전 39,000원·단위가격 1,000원 제외
    assert by[22900]['리뷰 수'] == 1234 and by[22900]['로켓배송']
    assert by[59000]['광고'] and not by[18500]['광고']
    sm = src.coupang_summary(it['coupang'])
    assert sm['분석 상품 수'] == 3 and sm['중간 가격'] == 18500 and sm['추천 판매가'] == 18400
    assert sm['경쟁 강도'] == '중간'


def test_1688_clip_from_real_browser():
    it = src.parse_clipboard(open(os.path.join(FIX, 's1688_clip.json'), encoding='utf-8').read())
    assert it['mode'] == 'list' and [o['price_cny'] for o in it['offers']] == [28.5, 45.0]


def test_coupang_summary_levels_and_empty():
    mk = lambda p, r: {'판매가': p, '리뷰 수': r, '로켓배송': False, '광고': False}
    assert src.coupang_summary([]) is None
    assert src.coupang_summary([mk(10000, 10), mk(12000, 20)])['경쟁 강도'] == '낮음'
    assert src.coupang_summary([mk(10000, 900), mk(12000, 2000)])['경쟁 강도'] == '높음'


def test_won_values_skips_unit_price():
    assert src._won_values('22,900원 (100g당 1,000원) 5,000 원') == [22900, 5000]
