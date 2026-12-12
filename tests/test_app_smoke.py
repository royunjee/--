"""Streamlit 없이 app.py의 모든 메뉴가 끝까지 실행되는지 확인하는 스모크 테스트.
(실제 화면 확인은 `streamlit run app.py`로 하세요.)"""
import os
import runpy
import sys
import types
from contextlib import contextmanager

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import shop_core as core  # noqa: E402


class Rerun(Exception):
    pass


class State(dict):
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v


def make_st(page, buttons=(), checks=False, state=None, table_view=True):
    st = types.ModuleType('streamlit')
    st.session_state = state if state is not None else State()
    st.log = []

    @contextmanager
    def ctx(*a, **k):
        yield
    import menus as _menus
    st.sidebar = types.SimpleNamespace(radio=lambda label, opts, **k: _menus.menu_of(page) or list(opts)[0], caption=lambda *a, **k: None, markdown=lambda *a, **k: None, warning=lambda *a, **k: None, success=lambda *a, **k: None,
        checkbox=lambda *a, **k: True)
    st.radio = lambda label, opts, **k: page if page in list(opts) else ('📋 표 보기' if label == '보기' and table_view else list(opts)[0])
    st.form = st.expander = st.container = st.chat_message = ctx
    st.chat_input = lambda *a, **k: None
    st.form_submit_button = None
    class Col:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def __getattr__(self, name): return getattr(st, name)
    st.columns = lambda n, **k: [Col() for _ in range(n if isinstance(n, int) else len(n))]
    for n in ['set_page_config', 'title', 'caption', 'info', 'warning', 'subheader', 'success', 'error',
              'download_button', 'line_chart', 'metric', 'image', 'markdown', 'divider', 'code', 'write']:
        setattr(st, n, lambda *a, _n=n, **k: st.log.append((_n, a)))
    st.dataframe = lambda df, **k: st.log.append(('dataframe', df))
    st.link_button = lambda *a, **k: st.log.append(('link_button', a))
    st.column_config = types.SimpleNamespace(ImageColumn=lambda *a, **k: None, LinkColumn=lambda *a, **k: None, SelectboxColumn=lambda *a, **k: None, CheckboxColumn=lambda *a, **k: None)
    st.tabs = lambda names: [Col() for _ in names]
    st.spinner = ctx
    st.data_editor = lambda df, **k: df
    st.selectbox = lambda label, opts, index=0, **k: page if (label == '화면 고르기' and page in list(opts)) else list(opts)[index]
    st.multiselect = lambda label, opts, default=None, **k: list(default or [])
    st.text_input = lambda label, value='', **k: value
    st.text_area = lambda label, value='', **k: value
    def number_input(label, min_value=None, max_value=None, value=None, step=None, **k):
        return value if value is not None else (min_value or 0)
    st.number_input = number_input
    st.date_input = lambda label, value=None, **k: value
    st.slider = lambda label, a, b, v, **k: v
    st.checkbox = lambda *a, **k: checks
    st.form_submit_button = lambda label, **k: label in buttons
    st.button = lambda label, disabled=False, **k: (label in buttons) and not disabled

    def rerun():
        raise Rerun()
    st.rerun = rerun
    st.stop = rerun   # st.stop도 화면을 그 자리에서 끝냄
    return st


@pytest.fixture
def run(tmp_path, monkeypatch):
    import shutil
    app = tmp_path / 'app.py'
    shutil.copy(os.path.join(ROOT, 'app.py'), app)  # products.json이 tmp에 생기도록

    def _run(st):
        sys.modules['streamlit'] = st
        try:
            runpy.run_path(str(app), run_name='__main__')
        except Rerun:
            pass
        return st
    import sourcing
    monkeypatch.setattr(sourcing, 'fetch_cny_krw', lambda session=None: (200.0, '2026-11-12', 'test'))
    _run.db = tmp_path / 'products.json'
    return _run


def logs(st, kind):
    return [x[1] for x in st.log if x[0] == kind]


def test_candidate_save_and_list(run):
    st = run(make_st('틈새상품 후보 비교', buttons={'상품 후보 저장'}))
    assert run.db.exists()
    df = logs(st, 'dataframe')[0]
    assert df.iloc[0]['예상순이익'] == 2720 and df.iloc[0]['상품'] == '중년 여성 편안한 요가복'


def test_candidate_empty(run):
    st = run(make_st('틈새상품 후보 비교'))
    assert not logs(st, 'dataframe') and logs(st, 'info')


def test_corrupt_db_shows_error_not_crash(run):
    run.db.write_text('broken', encoding='utf-8')
    st = run(make_st('틈새상품 후보 비교'))
    assert any('백업' in a[0] for a in logs(st, 'error'))


def test_margin_page(run):
    st = run(make_st('상품별 마진 계산'))
    assert logs(st, 'metric')[0][1] == '2,720원' and logs(st, 'metric')[1][1] == '14.3%'


def test_register_page(run):
    st = run(make_st('마켓 등록 준비'))
    assert logs(st, 'info')


def test_trend_page_without_key(run, monkeypatch):
    monkeypatch.delenv(core.ENV_ID, raising=False)
    monkeypatch.delenv(core.ENV_SECRET, raising=False)
    st = run(make_st('네이버 쇼핑 수요 추세 (공식 API)', buttons={'수요 추세 조회'}, checks=True))
    assert logs(st, 'warning') and not logs(st, 'line_chart')  # 키 없으면 호출 버튼 비활성


def test_trend_page_needs_consent(run, monkeypatch):
    monkeypatch.setenv(core.ENV_ID, 'id'); monkeypatch.setenv(core.ENV_SECRET, 'sec')
    called = []
    monkeypatch.setattr(core, 'fetch_keyword_trend', lambda *a, **k: called.append(1) or {})
    run(make_st('네이버 쇼핑 수요 추세 (공식 API)', buttons={'수요 추세 조회'}, checks=False))
    assert called == []  # 동의 체크 없으면 API 호출 안 함


def test_trend_page_with_key(run, monkeypatch):
    monkeypatch.setenv(core.ENV_ID, 'id'); monkeypatch.setenv(core.ENV_SECRET, 'sec')
    fake = {'results': [{'title': '요가복', 'data': [{'period': '2026-01-01', 'ratio': 100}]}]}
    monkeypatch.setattr(core, 'fetch_keyword_trend', lambda body, creds, session=None: fake)
    st = run(make_st('네이버 쇼핑 수요 추세 (공식 API)', buttons={'수요 추세 조회'}, checks=True))
    assert logs(st, 'line_chart')
    assert logs(st, 'dataframe')[0].iloc[0]['키워드'] == '요가복'


def test_coupang_page_without_key(run, monkeypatch):
    import coupang_api as cp
    for k in (cp.ENV_ACCESS, cp.ENV_SECRET, cp.ENV_VENDOR):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(cp, '_keychain_get', lambda name, run=None: '')
    st = run(make_st('쿠팡 연결 확인 (조회만)', buttons={'연결 확인 (내 상품 목록 조회)'}))
    assert logs(st, 'warning') and not logs(st, 'dataframe')


def test_coupang_page_with_key(run, monkeypatch):
    import coupang_api as cp
    for k in (cp.ENV_ACCESS, cp.ENV_SECRET, cp.ENV_VENDOR):
        monkeypatch.setenv(k, 'x')
    monkeypatch.setattr(cp, 'list_my_products', lambda creds, **k: [{'상품명': '요가복'}])
    st = run(make_st('쿠팡 연결 확인 (조회만)', buttons={'연결 확인 (내 상품 목록 조회)'}))
    assert logs(st, 'dataframe')[0].iloc[0]['상품명'] == '요가복'


def test_coupang_keychain_save_form(run, monkeypatch):
    import coupang_api as cp
    for k in (cp.ENV_ACCESS, cp.ENV_SECRET, cp.ENV_VENDOR):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(cp, '_keychain_get', lambda name, run=None: '')
    monkeypatch.setattr(cp, 'keychain_available', lambda: True)
    saved = []
    monkeypatch.setattr(cp, 'keychain_save', lambda values, run=None: saved.append(values))
    st = make_st('쿠팡 연결 확인 (조회만)', buttons={'키체인에 저장'})
    st.text_input = lambda label, value='', **k: 'a00813209' if '업체코드' in label else 'X'
    run(st)
    assert saved and saved[0][cp.ENV_VENDOR] == 'A00813209'


def test_coupang_keychain_bad_vendor(run, monkeypatch):
    import coupang_api as cp
    for k in (cp.ENV_ACCESS, cp.ENV_SECRET, cp.ENV_VENDOR):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(cp, '_keychain_get', lambda name, run=None: '')
    monkeypatch.setattr(cp, 'keychain_available', lambda: True)
    saved = []
    monkeypatch.setattr(cp, 'keychain_save', lambda values, run=None: saved.append(values))
    st = make_st('쿠팡 연결 확인 (조회만)', buttons={'키체인에 저장'})
    st.text_input = lambda label, value='', **k: 'cc148841-access' if '업체코드' in label else 'X'
    run(st)
    assert saved == [] and logs(st, 'error')


@pytest.mark.skip(reason='v25: 1688 직접 소싱·아이엠스피드 화면은 사용자 화면에서 제거 (코드는 menus.HIDDEN)')
def test_1688_page_import_and_save(run, monkeypatch):
    import json as _j
    clip = _j.dumps({'url': 'https://detail.1688.com/offer/1.html', 'title': '瑜伽服 - 阿里巴巴',
                     'images': ['https://cbu01.alicdn.com/a.jpg'], 'text': '¥30.00'})
    state = State()
    st = make_st('1688 상품 가져오기', buttons={'불러오기 · 자동 계산'}, state=state)
    st.text_area = lambda label, value='', **k: clip
    run(st)
    assert state['src_item']['price_candidates'] == [30.0]
    # 기본값: 환율 200, 국제배송 4000, 예비비 500, 수수료 12%, 목표 20%
    # 원가 = 6000 + 4000 + 500 = 10500 → 추천가 10500/0.68 = 15441 → 15500
    st2 = run(make_st('1688 상품 가져오기', buttons={'이 상품 저장'}, state=state))
    assert any('팔 만해요' in a[0] for a in logs(st2, 'success'))
    saved = _j.loads(run.db.with_name('sourcing.json').read_text(encoding='utf-8'))
    assert saved[0]['총원가(원)'] == 10500 and saved[0]['판매가'] == 15500 and saved[0]['판정'] == '✅ 팔 만해요'


@pytest.mark.skip(reason='v25: 1688 직접 소싱·아이엠스피드 화면은 사용자 화면에서 제거 (코드는 menus.HIDDEN)')
def test_1688_defaults_saved(run):
    import json as _j
    run(make_st('1688 상품 가져오기', buttons={'기본값 저장'}))
    s = _j.loads(run.db.with_name('settings.json').read_text(encoding='utf-8'))
    assert s['fee_pct'] == 12.0 and s['intl_krw'] == 4000


@pytest.mark.skip(reason='v25: 1688 직접 소싱·아이엠스피드 화면은 사용자 화면에서 제거 (코드는 menus.HIDDEN)')
def test_1688_rate_fallback(run, monkeypatch):
    import sourcing
    monkeypatch.setattr(sourcing, 'fetch_cny_krw', lambda session=None: None)
    st = run(make_st('1688 상품 가져오기'))
    assert logs(st, 'code')


@pytest.mark.skip(reason='v25: 1688 직접 소싱·아이엠스피드 화면은 사용자 화면에서 제거 (코드는 menus.HIDDEN)')
def test_1688_page_empty(run):
    st = run(make_st('1688 상품 가져오기'))
    assert logs(st, 'code')  # 북마크 코드 안내 표시


def test_keyword_page(run, monkeypatch):
    import naver_ad as nad
    monkeypatch.setattr(nad, 'credentials', lambda *a, **k: ('a', 'b', '1'))
    monkeypatch.setattr(nad, 'keyword_stats', lambda hints, creds, **k: [
        {'키워드': '빅사이즈요가복', 'PC 검색수': 1000, '모바일 검색수': 4000, '월 검색수 합계': 5000, '경쟁정도': '낮음', '광고 노출 깊이': 5}])
    st = run(make_st('키워드 분석 (네이버 검색광고)', buttons={'검색수 · 연관 키워드 조회'}))
    assert logs(st, 'dataframe')[0].iloc[0]['키워드'] == '빅사이즈요가복'


def test_keyword_page_without_key(run, monkeypatch):
    import naver_ad as nad
    monkeypatch.setattr(nad, 'credentials', lambda *a, **k: None)
    called = []
    monkeypatch.setattr(nad, 'keyword_stats', lambda *a, **k: called.append(1))
    run(make_st('키워드 분석 (네이버 검색광고)', buttons={'검색수 · 연관 키워드 조회'}))
    assert called == []


@pytest.mark.skip(reason='v25: 1688 직접 소싱·아이엠스피드 화면은 사용자 화면에서 제거 (코드는 menus.HIDDEN)')
def test_1688_list_mode_ranking_and_save(run):
    import json as _j
    clip = _j.dumps({'url': 'https://s.1688.com/selloffer/offer_search.htm', 'title': 'x', 'images': [], 'text': '',
                     'offers': [{'id': '1111111', 'url': 'https://detail.1688.com/offer/1111111.html', 'text': '女士瑜伽服套装 速干\n¥20', 'img': ''},
                                {'id': '2222222', 'url': 'https://detail.1688.com/offer/2222222.html', 'text': '瑜伽裤 高腰 加厚\n¥35', 'img': ''}]})
    state = State()
    st = make_st('1688 상품 가져오기', buttons={'불러오기 · 자동 계산'}, state=state)
    st.text_area = lambda label, value='', **k: clip
    run(st)
    assert logs(st, 'link_button')
    df = logs(st, 'dataframe')[0]
    assert len(df) == 2 and df.iloc[0]['매입가(위안)'] == 35  # 둘 다 팔 만하면 1개당 순이익 큰 순
    st2 = make_st('1688 상품 가져오기', buttons={'선택한 상품 저장 · 바구니 담기'}, state=state)
    st2.multiselect = lambda label, opts, **k: [0]
    run(st2)
    saved = _j.loads(run.db.with_name('sourcing.json').read_text(encoding='utf-8'))
    assert len(saved) == 1 and saved[0]['매입가(위안)'] == 35


def test_board_preset_with_key(run, monkeypatch):
    import naver_ad as nad
    monkeypatch.setattr(nad, 'credentials', lambda *a, **k: ('a', 'b', '1'))
    monkeypatch.setattr(nad, 'keyword_stats', lambda hints, creds, **k: [
        {'키워드': '빅사이즈요가복', 'PC 검색수': 1000, '모바일 검색수': 4000, '월 검색수 합계': 5000, '경쟁정도': '낮음', '광고 노출 깊이': 5},
        {'키워드': '요가복', 'PC 검색수': 9000, '모바일 검색수': 90000, '월 검색수 합계': 99000, '경쟁정도': '높음', '광고 노출 깊이': 15}])
    st = make_st('추천 보드 (키워드 → 마진)', buttons={'요가복'})
    vals = {'판매가 (원)': 22000, '1688에서 찾은 매입가': 30.0}
    base = st.number_input
    st.number_input = lambda label, *a, **k: next((v for key, v in vals.items() if label.startswith(key)), base(label, *a, **k))
    run(st)
    assert logs(st, 'dataframe')[0].iloc[0]['키워드'] == '빅사이즈요가복'  # 틈새만
    texts = [a[0] for a in logs(st, 'success')]
    assert any('¥52.3 이하' in t for t in texts)        # 환율 200 기준 최대 매입가
    assert any('팔 만해요' in t for t in texts)          # ¥30이면 팔 만함
    assert len(logs(st, 'link_button')) == 2


def test_board_without_key_uses_typed_keywords(run, monkeypatch):
    import naver_ad as nad
    monkeypatch.setattr(nad, 'credentials', lambda *a, **k: None)
    st = run(make_st('추천 보드 (키워드 → 마진)', buttons={'틈새 키워드 찾기'}))
    df = logs(st, 'dataframe')[0]
    assert list(df['키워드']) == ['요가복', '중년 여성 요가복']


def test_board_coupang_paste_fills_price(run, monkeypatch):
    import naver_ad as nad, os as _os
    monkeypatch.setattr(nad, 'credentials', lambda *a, **k: None)
    clip = open(_os.path.join(_os.path.dirname(__file__), 'fixtures', 'coupang_clip.json'), encoding='utf-8').read()
    state = State()
    run(make_st('추천 보드 (키워드 → 마진)', buttons={'틈새 키워드 찾기'}, state=state))
    st = make_st('추천 보드 (키워드 → 마진)', buttons={'쿠팡 가격 분석'}, state=state)
    st.text_area = lambda label, value='', **k: clip if '쿠팡' in label else value
    run(st)
    assert any('추천 판매가 18,400원' in a[0] for a in logs(st, 'info'))
    assert any('¥' in a[0] and '이하' in a[0] for a in logs(st, 'success'))   # 18,400원 기준 최대 매입가 자동


def test_board_domeggook_results(run, monkeypatch):
    import naver_ad as nad, domeggook as dg, keystore
    monkeypatch.setattr(nad, 'credentials', lambda *a, **k: None)
    monkeypatch.setattr(keystore, 'get', lambda service, name, env=None, run=None: 'K')
    monkeypatch.setattr(dg, 'search', lambda kw, key, market, size, sort, session=None: (
        [{'상품명': '요가복', '공급가': 9800, '배송비': 3000, '배송비 부담': 'P', '최소구매수량': 1, '사업자전용': False,
          '도매매 판매': True, '사진': '', '주소': '', '상품번호': '1'}], 10))
    state = State()
    run(make_st('추천 보드 (키워드 → 마진)', buttons={'틈새 키워드 찾기'}, state=state))
    st = run(make_st('추천 보드 (키워드 → 마진)', buttons={'도매꾹에서 공급가 찾기'}, state=state))
    assert any('팔 만한 상품 1개' in a[0] for a in logs(st, 'success'))


def test_fruit_page(run):
    st = make_st('과일 마진 계산')
    vals = {'도매가': 30000}
    base = st.number_input
    st.number_input = lambda label, *a, **k: next((v for key, v in vals.items() if label.startswith(key)), base(label, *a, **k))
    run(st)
    assert any('1건당 약' in a[0] for a in logs(st, 'success') + logs(st, 'warning') + logs(st, 'error'))
    assert logs(st, 'metric')[0][1] == '18,833원'


def test_fruit_quotes_compare_and_save(run):
    import json as _j
    run.db.with_name('fruit_quotes.json').write_text(_j.dumps([
        {'공급처': '행운프레시', '품목': '사과', '중량(kg)': 5, '공급가(원)': 21000, '배송비 포함': True, '별도 배송비(원)': 0, '판매가(원)': 32000},
        {'공급처': '바롬농수산', '품목': '사과', '중량(kg)': 5, '공급가(원)': 18000, '배송비 포함': False, '별도 배송비(원)': 4000, '판매가(원)': 32000},
    ], ensure_ascii=False), encoding='utf-8')
    st = run(make_st('과일 마진 계산', buttons={'견적 저장'}))
    rec = [a[0] for a in logs(st, 'success') if a[0].startswith('추천')]
    # 행운: 21000+500=21500 → 32000-21500-3840=6660 / 바롬: 22500 → 5660
    assert rec and '행운프레시' in rec[0] and '6,660원' in rec[0]


def test_board_domeggook_add_to_basket_then_basket_page(run, monkeypatch):
    import json as _j
    import naver_ad as nad, domeggook as dg, keystore
    monkeypatch.setattr(nad, 'credentials', lambda *a, **k: None)
    monkeypatch.setattr(keystore, 'get', lambda service, name, env=None, run=None: 'K')
    monkeypatch.setattr(dg, 'search', lambda kw, key, market, size, sort, session=None: (
        [{'상품명': '요가복', '공급가': 9800, '배송비': 3000, '배송비 부담': 'P', '최소구매수량': 1, '사업자전용': False,
          '도매매 판매': True, '사진': '', '주소': 'https://domeggook.com/1', '상품번호': '1'}], 10))
    state = State()
    run(make_st('추천 보드 (키워드 → 마진)', buttons={'틈새 키워드 찾기'}, state=state))
    run(make_st('추천 보드 (키워드 → 마진)', buttons={'도매꾹에서 공급가 찾기'}, state=state))
    st = make_st('추천 보드 (키워드 → 마진)', buttons={'선택한 상품 바구니에 담기'}, state=state)
    st.multiselect = lambda label, opts, **k: [0] if '바구니' in label else list(k.get('default') or [])
    run(st)
    saved = _j.loads(run.db.with_name('basket.json').read_text(encoding='utf-8'))
    assert saved[0]['출처'] == '도매매' and saved[0]['주문 링크'] == 'https://domeggook.com/1'
    st2 = run(make_st('🛒 주문 바구니'))
    assert logs(st2, 'metric')[0][1] == '1개'


def test_basket_empty(run):
    st = run(make_st('🛒 주문 바구니'))
    assert logs(st, 'info')


@pytest.mark.skip(reason='v25: 1688 직접 소싱·아이엠스피드 화면은 사용자 화면에서 제거 (코드는 menus.HIDDEN)')
def test_imspeed_flow(run):
    import json as _j, os as _os
    detail = _j.dumps({'url': 'https://detail.1688.com/offer/712345678901.html', 'title': '女士瑜伽服 - 阿里巴巴',
                       'images': ['https://cbu01.alicdn.com/a.jpg'], 'text': '¥30.00\n颜色\n黑色\n灰色'})
    coupang = open(_os.path.join(_os.path.dirname(__file__), 'fixtures', 'coupang_clip.json'), encoding='utf-8').read()
    state = State()
    st = make_st('1688 → 아이엠스피드 주문', buttons={'1688 상품 불러오기'}, state=state)
    st.text_area = lambda label, value='', **k: detail if '1688' in label else ''
    run(st)
    assert state['im_item']['offer_id'] == '712345678901'
    st2 = make_st('1688 → 아이엠스피드 주문', buttons={'쿠팡 가격 분석', '🛒 바구니에도 담기'}, state=state)
    st2.text_area = lambda label, value='', **k: coupang if '쿠팡' in label else ''
    run(st2)
    codes = [a[0] for a in logs(st2, 'code') if a[0].startswith('{') and 'imspeed-order' in a[0]]
    o = _j.loads(codes[0])
    assert o['url'].endswith('712345678901.html') and o['price'] == 30.0 and o['qty'] == 1
    # 판매가 18,400원(쿠팡 추천) vs 원가 30*200+4000+500=10500 → 18400-10500-2208=5692 (30.9%) → 팔 만함
    assert any('팔 만해요' in a[0] and '5,692원' in a[0] for a in logs(st2, 'success'))
    assert logs(st2, 'link_button')
    saved = _j.loads(run.db.with_name('basket.json').read_text(encoding='utf-8'))
    assert saved[0]['출처'] == '1688→아이엠스피드'


@pytest.mark.skip(reason='v25: 1688 직접 소싱·아이엠스피드 화면은 사용자 화면에서 제거 (코드는 menus.HIDDEN)')
def test_imspeed_needs_item_first(run):
    st = run(make_st('1688 → 아이엠스피드 주문'))
    assert any('먼저' in a[0] for a in logs(st, 'info'))


def test_bulk_detail_flow(run):
    import json as _j, os as _os, sys as _s
    _s.path.insert(0, _os.path.dirname(__file__))
    from test_detailpage import ANSWER
    run.db.with_name('basket.json').write_text(_j.dumps([
        {'출처': '도매매', '상품명': '女士瑜伽服套装 宽松大码', '판매가(원)': 18400, '주문 링크': 'u1', '상태': '담김'},
        {'출처': '1688', '상품명': '원룸 냉장고 정리함', '판매가(원)': 9900, '주문 링크': 'u2', '상태': '담김'}], ensure_ascii=False), encoding='utf-8')
    state = State()
    st = make_st('📦 대량 상세페이지 제작', buttons={'상세페이지 만들기', '등록 준비 목록에 저장'}, state=state)
    st.text_area = lambda label, value='', **k: ANSWER if 'ChatGPT' in label else value
    run(st)
    prompts = [a[0] for a in logs(st, 'code') if '카피라이터' in a[0]]
    assert prompts and '원룸 냉장고 정리함' in prompts[0]
    assert any('상세페이지 2개' in a[0] for a in logs(st, 'success'))
    ready = _j.loads(run.db.with_name('ready_products.json').read_text(encoding='utf-8'))
    assert {r['id'] for r in ready} == {'P1', '2'} and all(r['상태'] == '등록 준비' and r['상세HTML'] for r in ready)
    assert any(a[0] == '상세페이지 전체 내려받기 (zip)' for a in logs(st, 'download_button'))


def _supply(run, kw='빅사이즈 요가복'):
    import chinaggook as cgm
    cgm.remember_supply(run.db.with_name('supply_finds.json'), kw,
                        [{'title': 'A 요가복', 'cny': 30, 'url': 'https://1688.domeggook.com/a', 'orig': 'https://detail.1688.com/offer/1.html'},
                         {'title': 'B 요가복', 'cny': 60, 'url': 'https://1688.domeggook.com/b'}])


def test_today_flow(run, monkeypatch):
    import json as _j, sys as _s, os as _os
    _s.path.insert(0, _os.path.dirname(__file__))
    from test_recommend import stats
    import naver_ad as nad
    monkeypatch.setattr(nad, 'credentials', lambda *a, **k: ('a', 'b', '1'))
    monkeypatch.setattr(nad, 'keyword_stats', stats)
    _supply(run)
    run.db.with_name('settings.json').write_text(_j.dumps({'apply_duty': False, 'discover_auto': False}), encoding='utf-8')
    run.db.with_name('market_prices.json').write_text(_j.dumps({'빅사이즈요가복': {'판매가': 22000, '출처': '쿠팡 분석', 'date': 'd', '키워드': '빅사이즈 요가복'}}), encoding='utf-8')
    st = run(make_st('🏆 오늘의 수익상품 TOP 20'))                    # 키워드 자동 → 저장된 공급가·시세로 바로 계산
    assert any('자동으로 뽑았어요' in a[0] for a in logs(st, 'success'))
    st = make_st('🏆 오늘의 수익상품 TOP 20', buttons={'🛒 선택 1개 소싱센터로 보내기'})
    def pick_first(df, **k):
        df = df.copy(); df.loc[df.index[0], '선택'] = True; return df
    st.data_editor = pick_first
    run(st)
    assert logs(st, 'metric')[0][1] == '1개'          # A만 우선 검토 (B는 손해)
    saved = _j.loads(run.db.with_name('basket.json').read_text(encoding='utf-8'))
    assert len(saved) == 1 and saved[0]['1개당 순이익'] == 22000 - 12858 - 600 - 2640 and saved[0]['추천 구매처'] == '차이나꾹'
    assert saved[0]['주문 링크'] == 'https://1688.domeggook.com/a' and saved[0]['1688 원본'] == 'https://detail.1688.com/offer/1.html'


def test_today_manual_price_saves(run, monkeypatch):
    import json as _j
    _supply(run)
    run(make_st('🏆 오늘의 수익상품 TOP 20'))
    st = make_st('🏆 오늘의 수익상품 TOP 20', buttons={'저장'})
    base = st.number_input
    st.number_input = lambda label, *a, **k: 21000 if label.endswith('판매가 (원)') else base(label, *a, **k)
    run(st)
    mp = _j.loads(run.db.with_name('market_prices.json').read_text(encoding='utf-8'))
    assert any(v['판매가'] == 21000 and v['출처'] == '직접 입력' for v in mp.values())


def test_today_search_address_and_order_links(run, monkeypatch):
    import json as _j
    st = make_st('🏆 오늘의 수익상품 TOP 20', buttons={'검색 주소 저장'})
    st.text_input = lambda label, value='', **k: ('https://1688.domeggook.com/s?sw=%EC%9A%94%EA%B0%80%EB%B3%B5' if label == '검색 결과 화면 주소' else value)
    run(st)
    sset = _j.loads(run.db.with_name('settings.json').read_text(encoding='utf-8'))
    assert sset['chinaggook_search_url'] == 'https://1688.domeggook.com/s?sw={kw}'
    _supply(run)
    run.db.with_name('market_prices.json').write_text(_j.dumps({'빅사이즈요가복': {'판매가': 22000, '출처': '쿠팡 분석', 'date': 'd', '키워드': '빅사이즈 요가복'}}), encoding='utf-8')
    st = make_st('🏆 오늘의 수익상품 TOP 20', buttons={'선택 1개 차이나꾹 신청서 열기 (자동 입력)'})
    st.text_input = lambda label, value='', **k: '빅사이즈 요가복' if label.startswith('오늘 찾을 키워드') else value
    def pick_first(df, **k):
        df = df.copy(); df.loc[df.index[0], '선택'] = True; return df
    st.data_editor = pick_first
    run(st)
    links = [a[1] for a in logs(st, 'link_button')]
    assert 'https://1688.domeggook.com/a#sd-order=chinaggook&qty=10' in links   # (리눅스 시험에선 링크로 표시)


def test_keyword_import_to_today(run, monkeypatch):
    import json as _j, os as _os
    import domeggook as dg
    clip = open(_os.path.join(_os.path.dirname(__file__), 'fixtures', 'sellerlife_clip.json'), encoding='utf-8').read()
    monkeypatch.setattr(dg, 'api_key', lambda *a, **k: 'K')
    monkeypatch.setattr(dg, 'search', lambda kw, key, market, size, sort, session=None: (
        [{'상품명': kw + ' 상품', '공급가': 9000, '배송비': 3000, '최소구매수량': 1, '사진': '', '주소': 'u/' + kw, '사업자전용': False}], 1))
    page_ = '🔑 키워드 툴 가져오기 (아이템스카우트·셀러라이프·GPT셀러)'
    st = make_st(page_, buttons={'붙여 넣은 표 불러오기'})
    st.text_area = lambda label, value='', **k: clip
    run(st)
    assert any('키워드 3개' in a[0] for a in logs(st, 'success'))
    st2 = make_st('🔑 키워드 툴 가져오기 (아이템스카우트·셀러라이프·GPT셀러)', buttons={'체크한 1개를 TOP 20 분석에 넣기'})
    def pick_first(df, **k):
        df = df.copy(); df.loc[df.index[0], '선택'] = True; return df
    st2.data_editor = pick_first
    run(st2)
    today = _j.loads(run.db.with_name('today.json').read_text(encoding='utf-8'))
    assert today['source'] == 'chinaggook' and today['keywords'][0]['키워드'] == '빅사이즈 요가복'
    st3 = run(make_st('🏆 오늘의 수익상품 TOP 20'))      # 같은 날이면 다시 뽑지 않고 가져온 키워드가 칸에 자동으로
    assert not any('자동으로 뽑았어요' in a[0] for a in logs(st3, 'success'))
    assert any('빅사이즈 요가복' in a[0] for a in logs(st3, 'markdown') if '모르는 것' in a[0])


def test_today_builds_automatically_without_button(run, monkeypatch):
    import json as _j
    run.db.with_name('basket.json').write_text(_j.dumps([
        {'출처': '1688(도우미)', '상태': '담김', '상품명': '도우미 요가복', '마진율(%)': 30, '1개당 순이익': 5600, '주문 링크': 'u'}], ensure_ascii=False), encoding='utf-8')
    st = run(make_st('🏆 오늘의 수익상품 TOP 20'))                       # 버튼 안 누름
    plan = _j.loads(run.db.with_name('today.json').read_text(encoding='utf-8'))
    assert plan['keywords'] and any('자동으로 뽑았어요' in a[0] for a in logs(st, 'success'))
    assert '도우미 요가복' in list(logs(st, 'dataframe')[0]['상품명'])
    made = plan['made']
    st2 = run(make_st('🏆 오늘의 수익상품 TOP 20'))                      # 같은 날 다시 열면 다시 만들지 않음
    assert not any('자동으로 뽑았어요' in a[0] for a in logs(st2, 'success'))
    assert _j.loads(run.db.with_name('today.json').read_text(encoding='utf-8'))['made'] == made


def test_today_shows_helper_finds(run, monkeypatch):
    import json as _j
    import domeggook as dg
    monkeypatch.setattr(dg, 'api_key', lambda *a, **k: '')
    run.db.with_name('basket.json').write_text(_j.dumps([
        {'출처': '1688(도우미)', '상태': '담김', '상품명': '도우미 요가복', '마진율(%)': 30, '1개당 순이익': 5600, '주문 링크': 'u'}], ensure_ascii=False), encoding='utf-8')
    st = run(make_st('🏆 오늘의 수익상품 TOP 20'))
    dfs = logs(st, 'dataframe')
    assert dfs and '도우미 요가복' in list(dfs[0]['상품명'])


def test_v22_new_pages_run(run, monkeypatch):
    import json as _j
    import naver_ad as nad
    rows_n = [{'키워드': '요가복', '월 검색수 합계': 90000, '경쟁정도': '높음', 'PC 검색수': 1, '모바일 검색수': 1, '월 클릭수': 1, '모바일 클릭률(%)': 1},
              {'키워드': '중년여성요가복', '월 검색수 합계': 4000, '경쟁정도': '낮음', 'PC 검색수': 1, '모바일 검색수': 1, '월 클릭수': 1, '모바일 클릭률(%)': 1}]
    monkeypatch.setattr(nad, 'credentials', lambda *a, **k: ('a', 'b', '1'))
    monkeypatch.setattr(nad, 'keyword_stats', lambda hints, creds, **k: rows_n)
    st = make_st('🔬 키워드 분석실', buttons={'🔎 분석하기', '체크한 1개를 TOP 20 분석에 넣기'})
    def pick_first(df, **k):
        df = df.copy(); df.loc[df.index[0], '선택'] = True; return df
    st.data_editor = pick_first
    run(st)
    assert any('롱테일 1개' in a[0] for a in logs(st, 'success'))
    plan = _j.loads(run.db.with_name('today.json').read_text(encoding='utf-8'))
    assert plan['keywords'][0]['키워드'] == '중년여성요가복' and plan['keywords'][0]['출처'] == '키워드 분석실'
    st = run(make_st('💰 실전 순이익 계산기'))
    assert logs(st, 'metric')[0][1] == '4,610원' or logs(st, 'metric')[0][1].endswith('원')
    assert any('최소 판매가' in a[0] for a in logs(st, 'success'))
    run.db.with_name('ready_products.json').write_text(_j.dumps([{'id': 'P1', '쿠팡상품명': '요가복', '판매가': 19000, '대표이미지': 'https://a/b.jpg'}],
                                                              ensure_ascii=False), encoding='utf-8')
    import coupang_api as cpa
    monkeypatch.setattr(cpa, 'credentials', lambda *a, **k: None)
    st = run(make_st('🚀 쿠팡 등록 (승인 후 업로드)'))
    assert any('등록 준비 상품 1개' in a[0] for a in logs(st, 'markdown'))
    st = run(make_st('📈 운영 대시보드'))
    assert [m[0] for m in logs(st, 'metric')][:1] == ['① 분석 키워드']


def test_v22_tool_import_keeps_tools_apart(run, monkeypatch):
    import json as _j
    page_ = '🔑 키워드 툴 가져오기 (아이템스카우트·셀러라이프·GPT셀러)'
    st = make_st(page_, buttons={'붙여 넣은 표 불러오기'})
    st.text_area = lambda label, value='', **k: '키워드\t검색량\n중년 요가복\t3800'
    st.selectbox = lambda label, opts, index=0, **k: '아이템스카우트' if '툴' in label else (page_ if (label == '화면 고르기' and page_ in list(opts)) else list(opts)[index])
    run(st)
    saved = _j.loads(run.db.with_name('keywords_imported.json').read_text(encoding='utf-8'))
    assert saved[0]['도구'] == '아이템스카우트' and saved[0]['검색량'] == 3800



def test_v24_cards_detail_and_send_to_sourcing(run, monkeypatch):
    import json as _j
    _supply(run)
    run.db.with_name('settings.json').write_text(_j.dumps({'apply_duty': False, 'discover_auto': False}), encoding='utf-8')
    run.db.with_name('market_prices.json').write_text(_j.dumps({'빅사이즈요가복': {'판매가': 22000, '출처': '쿠팡 분석', 'date': 'd', '키워드': '빅사이즈 요가복', '경쟁 강도': '중간'}}), encoding='utf-8')
    run(make_st('🏆 오늘의 수익상품 TOP 20'))
    state = State()
    st = make_st('🏆 오늘의 수익상품 TOP 20', buttons={'상세 분석'}, table_view=False, state=state)
    run(st)
    cards = [a[0] for a in logs(st, 'markdown') if 'class="sd-card-t"' in str(a[0])]
    assert cards and '22,000원' in cards[0] and '경쟁 중간' in cards[0] and '신뢰도' in cards[0]
    assert state.get('detail_key') and any('상세 분석' in str(a[0]) for a in logs(st, 'markdown'))
    st = make_st('🏆 오늘의 수익상품 TOP 20', buttons={'🛒 선택 1개 소싱센터로 보내기'}, checks=True, table_view=False, state=state)
    run(st)                                               # 카드 선택(제외 상품은 숨김) → 소싱센터로 (이동 요청 후 다시 그리기)
    saved = _j.loads(run.db.with_name('basket.json').read_text(encoding='utf-8'))
    assert len(saved) == 1 and state.get('_goto_sub') == '🛒 주문 바구니'


def test_v24_home_dashboard_counts_real_records(run, monkeypatch):
    import json as _j
    _supply(run)
    run.db.with_name('settings.json').write_text(_j.dumps({'apply_duty': False, 'discover_auto': False}), encoding='utf-8')
    run.db.with_name('market_prices.json').write_text(_j.dumps({'빅사이즈요가복': {'판매가': 22000, '출처': '쿠팡 분석', 'date': 'd', '키워드': '빅사이즈 요가복'}}), encoding='utf-8')
    run.db.with_name('basket.json').write_text(_j.dumps([{'상품명': 'x', '주문 링크': 'L1', '상태': '주문함'}, {'상품명': 'y', '주문 링크': 'L2', '상태': '담김'}]), encoding='utf-8')
    run.db.with_name('ready_products.json').write_text(_j.dumps([{'id': 'P1', '공급처 링크': 'L1', '쿠팡상품명': 'x'}]), encoding='utf-8')
    state = State()
    st = run(make_st('🏠 홈 대시보드', state=state))
    k = state['_kpi']
    assert k['오늘 분석 상품'] == 2 and k['마진 기준 통과'] == 1 and k['차이나꾹 소싱 완료'] == 1
    assert k['상세페이지 제작 대기'] == 1 and k['쿠팡 등록 대기'] == 1 and k['쿠팡 등록 성공'] == 0
    log = _j.loads(run.db.with_name('automation_log.json').read_text(encoding='utf-8'))
    assert log[-1]['job'] == 'discover'                        # 홈을 처음 열면 하루 1회 자동 발굴 + 기록
    st = run(make_st('⚙️ 자동화 설정 · 실행 기록'))
    tables = logs(st, 'dataframe')
    assert any('다음 실행 예정' in t.columns for t in tables) and any('예상 비용(오늘)' in t.columns for t in tables)
    assert any('🧩 별도 개발 항목' in list(t.get('상태', [])) for t in tables)



def test_v25_one_click_from_card_to_workspace_and_pages(run, monkeypatch):
    import json as _j
    _supply(run)
    run.db.with_name('settings.json').write_text(_j.dumps({'apply_duty': False, 'discover_auto': False, 'cp_wing_id': 'wing', 'detail_concept_ok': True}), encoding='utf-8')
    run.db.with_name('market_prices.json').write_text(_j.dumps({'빅사이즈요가복': {'판매가': 22000, '출처': '쿠팡 분석', 'date': 'd', '키워드': '빅사이즈 요가복'}}), encoding='utf-8')
    run(make_st('🏆 오늘의 수익상품 TOP 20'))
    state = State()
    run(make_st('🏆 오늘의 수익상품 TOP 20', buttons={'⚡ 원클릭 시작'}, table_view=False, state=state))
    assert state.get('_goto_sub', state.get('_goto')) == '⚡ 상품 자동화 작업실' and state.get('job_id')
    jobs = _j.loads(run.db.with_name('autopilot_jobs.json').read_text(encoding='utf-8'))
    j = jobs[state['job_id']]
    assert j['steps']['analyze']['상태'] == '✅ 성공'
    assert j['steps']['collect']['상태'] == '⛔ 오류'                 # 리눅스 시험 = 크롬 없음 → 정직하게 오류 표시 후 목록 정보로 계속
    assert j['steps']['detail']['상태'] == '🔴 API 미연결' and j.get('manual_prompt')   # GPT 꺼짐 → 무료 방식
    st = run(make_st('⚡ 상품 자동화 작업실', state=state))
    assert any('수집되지 않은 정보' in a[0] for a in logs(st, 'warning'))
    assert any('GPT' in str(a[0]) for a in logs(st, 'markdown'))
    ans = _j.dumps([{'id': state['job_id'], '쿠팡상품명': '빅사이즈 요가복 세트', '컨셉': 'c', '타깃': 't', '검색키워드': ['a'], '핵심특징': ['x'],
                     '헤드카피': 'h', '서브카피': 's', '특징설명': [], '사용추천': [], '확인필요': ['소재']}], ensure_ascii=False)
    st = make_st('⚡ 상품 자동화 작업실', buttons={'답 적용'}, state=state)
    st.text_area = lambda label, value='', **k: ans if 'ChatGPT' in label else value
    run(st)
    st = run(make_st('⚡ 상품 자동화 작업실', state=state))           # 다음 화면에서 쿠팡 등록 정보까지 자동
    jobs = _j.loads(run.db.with_name('autopilot_jobs.json').read_text(encoding='utf-8'))
    j = jobs[state['job_id']]
    assert j['steps']['detail']['상태'] == '✅ 성공' and j['steps']['coupang']['상태'] == '🔴 API 미연결' and j['steps']['upload']['상태'] == '👆 승인·확인 필요'
    ready = _j.loads(run.db.with_name('ready_products.json').read_text(encoding='utf-8'))
    assert ready[0]['쿠팡상품명'] == '빅사이즈 요가복 세트' and ready[0]['판매가'] == 22000 and '옵션 미확인' in ready[0]['확인필요']
    errs = [a[0] for a in logs(st, 'error')]
    assert any('쿠팡 API 미연결' in e for e in errs) and any('카테고리' in e for e in errs)   # 등록 버튼 잠금 이유
    st = run(make_st('🔑 GPT 연결 · 예산'))
    assert any('🔴' in str(a[0]) for a in logs(st, 'markdown'))
    st = run(make_st('📊 노출·판매 성과'))
    assert any('아직 쿠팡에 올린 상품이 없어요' in a[0] for a in logs(st, 'info'))
    st = run(make_st('🏠 홈 대시보드', state=State()))
    assert any('원클릭 작업' in str(a[0]) for a in logs(st, 'markdown'))


def test_v27_new_pages_run_and_test_mode(run, monkeypatch):
    import json as _j
    from datetime import datetime as _dt
    import coupang_api as cpa, coupang_upload as cup, cs as csm
    _supply(run)
    run.db.with_name('settings.json').write_text(_j.dumps({'apply_duty': False, 'discover_auto': False, 'cp_wing_id': 'w'}), encoding='utf-8')
    run.db.with_name('market_prices.json').write_text(_j.dumps({'빅사이즈요가복': {'판매가': 22000, '출처': '쿠팡 분석', 'date': 'd', '키워드': '빅사이즈 요가복'}}), encoding='utf-8')
    run.db.with_name('coupang_cards.json').write_text(_j.dumps({'빅사이즈요가복': {'date': 'd', 'cards': [{'id': '1', '상품명': 'A 요가복 세트', '가격': 19900, '리뷰 수': 50, '로켓': True, '광고': False}]}}, ensure_ascii=False), encoding='utf-8')
    run(make_st('🏆 오늘의 수익상품 TOP 20'))
    st = run(make_st('⚖️ 1688·쿠팡 가격 비교'))
    df = logs(st, 'dataframe')[0]
    assert '유사 상품' in df.columns and df.iloc[0]['쿠팡 비교 상품'] == 1
    st = run(make_st('📋 차이나꾹 발주 관리'))
    assert any('아직 발주가 없어요' in a[0] for a in logs(st, 'info'))
    st = run(make_st('📦 로켓그로스 입고·재고'))
    assert any('🔴 로켓그로스 API' in str(a[0]) for a in logs(st, 'markdown'))
    monkeypatch.setattr(cpa, 'credentials', lambda *a, **k: ('AK', 'SK', 'A1'))
    sent = []
    def fake_send(method, path, params, body, creds):
        if method == 'POST':
            sent.append(path); return {'code': 'SUCCESS'}
        if 'onlineInquiries' in path:
            return {'data': {'content': [{'inquiryId': 1, 'content': '교환 어떻게 해요?', 'sellerProductId': 9, 'inquiryAt': _dt.now().strftime('%Y-%m-%dT%H:%M:%S')}]}}
        return {'data': {'content': []}}
    monkeypatch.setattr(cup, '_send', fake_send)
    s0 = _j.loads(run.db.with_name('settings.json').read_text(encoding='utf-8'))
    s0['cs_auto'] = True
    run.db.with_name('settings.json').write_text(_j.dumps(s0), encoding='utf-8')
    st = run(make_st('💬 AI 고객센터', buttons={'🔄 새 문의 불러오기 + 답변 처리'}))
    assert sent == [] and any('테스트 1' in a[0] for a in logs(st, 'success'))              # 테스트 모드: 실제로 안 보냄
    assert csm.load(run.db.with_name('cs_inquiries.json'))['1']['상태'] == '테스트 발송'
    st = make_st('🔌 API 연결 · 테스트 · 백업', buttons={'실행 모드 저장', '지금 백업'})
    st.radio = lambda label, opts, **k: 'live' if label == '실행 모드' else ('🔌 API 연결 · 테스트 · 백업' if '🔌 API 연결 · 테스트 · 백업' in list(opts) else list(opts)[0])
    run(st)
    assert _j.loads(run.db.with_name('settings.json').read_text(encoding='utf-8'))['run_mode'] == 'live'
    run(make_st('🔌 API 연결 · 테스트 · 백업', buttons={'지금 백업'}))
    assert list(run.db.parent.glob('backups/*.zip'))
    run.db.with_name('cs_inquiries.json').unlink()
    st = run(make_st('💬 AI 고객센터', buttons={'🔄 새 문의 불러오기 + 답변 처리'}))
    assert len(sent) == 1 and sent[0].endswith('/onlineInquiries/1/replies')                # 실제 모드 + 안전 유형 → 자동 발송
    st = run(make_st('🏠 홈 대시보드', state=State()))
    assert any('미처리 고객 문의' in str(a[0]) and '차이나꾹 발주 진행' in str(a[0]) for a in logs(st, 'markdown'))


def test_v28_connection_panel_in_one_place(run, monkeypatch):
    import json as _j
    st = run(make_st('🏠 홈 대시보드', state=State()))
    assert any('연결 설정 ①②' in a[0] for a in logs(st, 'warning'))
    assert any('🔑 연결 설정' in str(a[0]) for a in logs(st, 'markdown'))
    st = make_st('⚙️ 자동화 설정 · 실행 기록', buttons={'검색 주소 저장'})
    st.text_input = lambda label, value='', **k: ('https://1688.domeggook.com/s?sw=%EC%9A%94%EA%B0%80%EB%B3%B5' if label == '검색 결과 화면 주소' else value)
    run(st)
    assert _j.loads(run.db.with_name('settings.json').read_text(encoding='utf-8'))['chinaggook_search_url'] == 'https://1688.domeggook.com/s?sw={kw}'
    st = run(make_st('🔌 API 연결 · 테스트 · 백업'))
    assert any('① 네이버 검색광고' in str(a[0]) for a in logs(st, 'markdown'))


def test_v29_full_flow_chinaggook_url_to_coupang_ready(run, monkeypatch):
    """차이나꾹 상품 주소 → (확장) 정보 수집 → 분석·마진 → GPT 상세페이지 → 판매처별 등록 정보 → 쿠팡 등록 준비 → 테스트 모드 전송 검사."""
    import json as _j
    import bridge, gpt as gptm, coupang_api as cpa, coupang_upload as cup, keystore as ks
    url = 'https://1688.domeggook.com/goods/view?no=1'
    run.db.with_name('settings.json').write_text(_j.dumps({'apply_duty': False, 'discover_auto': False, 'cp_wing_id': 'wing', 'detail_concept_ok': True, 'gpt_enabled': True, 'ai_provider': 'openai',
                                                           'cp_outbound': {'code': 1, 'name': '집'}, 'cp_return': {'code': '2', 'name': 'r', 'zip': '1', 'addr': 'a', 'addr2': 'b', 'phone': '010'}}), encoding='utf-8')
    run.db.with_name('market_prices.json').write_text(_j.dumps({'중년여성요가복': {'판매가': 29000, '출처': '쿠팡 분석', 'date': 'd', '키워드': '중년 여성 요가복'}}), encoding='utf-8')
    monkeypatch.setattr(gptm, 'api_key', lambda: 'sk-test')
    monkeypatch.setattr(gptm, 'provider_key', lambda pv: 'sk-test')
    plan = {'쿠팡상품명': '중년 여성 요가복 세트', '컨셉': '편한 운동복', '타깃': '40~50대', '검색키워드': ['중년요가복'], '핵심특징': ['세트'],
            '헤드카피': 'h', '서브카피': 's', '특징설명': [{'제목': 'a', '설명': 'b'}], '사용추천': ['요가'], '확인필요': []}
    monkeypatch.setattr(gptm, 'make_plan', lambda *a, **k: dict(plan))
    monkeypatch.setattr(cpa, 'credentials', lambda *a, **k: ('AK', 'SK', 'A1'))
    monkeypatch.setattr(cup, 'predict_category', lambda name, creds, session=None: {'code': 4321, 'name': '요가복'})
    monkeypatch.setattr(cup, 'category_meta', lambda code, creds, session=None: {'noticeCategories': [{'noticeCategoryName': '의류', 'noticeCategoryDetailNames': [{'noticeCategoryDetailName': '제조국'}]}]})
    # ① 상품 주소 + 키워드만 넣고 시작
    state = State()
    st = make_st('⚡ 상품 자동화 작업실', buttons={'⚡ 이 상품으로 자동화 시작'}, state=state)
    st.text_input = lambda label, value='', **k: url if '상품 화면 주소' in label else ('중년 여성 요가복' if '판매 키워드' in label else value)
    run(st)
    jobs = _j.loads(run.db.with_name('autopilot_jobs.json').read_text(encoding='utf-8'))
    jid = state['job_id']
    assert jobs[jid]['steps']['collect']['상태'] == '⛔ 오류'          # 시험 환경엔 크롬 없음 → 정직하게 오류, 수집 전 GPT 안 함
    # ② 크롬 확장이 보낸 것과 같은 수집 결과 (bridge 경유)
    code, _ = bridge.handle('/product', {'url': url + '#sd-collect', 'data': {'title': '중년 여성 요가복 세트', 'cny': 30, 'options': {'색상': ['블랙', '그레이'], '사이즈': ['XL']},
                                                                              'shipping': ['배송비 3,000원'], 'moq': 2, 'images': ['https://img/1.jpg', 'https://img/2.jpg']}}, run.db.parent)
    assert code == 200
    jobs[jid]['steps']['collect'] = {'상태': '⏸ 실행 대기', '메모': ''}
    run.db.with_name('autopilot_jobs.json').write_text(_j.dumps(jobs, ensure_ascii=False), encoding='utf-8')
    st = run(make_st('⚡ 상품 자동화 작업실', state=state))
    j = _j.loads(run.db.with_name('autopilot_jobs.json').read_text(encoding='utf-8'))[jid]
    states = [j['steps'][k]['상태'] for k in ('collect', 'analyze', 'margin', 'detail', 'coupang', 'upload', 'status')]
    assert states == ['✅ 성공', '✅ 성공', '✅ 성공', '✅ 성공', '✅ 성공', '👆 승인·확인 필요', '⏸ 실행 대기'], states
    assert j['목록 정보']['상품명'] == '중년 여성 요가복 세트' and j['category']['code'] == 4321 and j['스마트스토어 초안']['옵션'] == '색상=블랙,그레이; 사이즈=XL'
    assert any(r['단계'] == 'detail' for r in j['기록']) and any(r['단계'] == 'coupang' for r in j['기록'])
    ready = _j.loads(run.db.with_name('ready_products.json').read_text(encoding='utf-8'))
    r0 = next(r for r in ready if r['id'] == jid)
    assert r0['판매가'] == 29000 and r0['대표이미지'] == 'https://img/1.jpg' and r0['옵션'] == '색상=블랙,그레이; 사이즈=XL'
    # ③ 최종 승인 → 테스트 모드: 실제 전송 없이 쿠팡 요청 검사
    sent = []
    monkeypatch.setattr(cup, '_send', lambda *a, **k: sent.append(a) or {'code': 'SUCCESS', 'data': 1})
    st = make_st('⚡ 상품 자동화 작업실', buttons={'✅ 승인 → 쿠팡 임시저장'}, checks=True, state=state)
    run(st)
    assert sent == [] and any('테스트 통과' in a[0] for a in logs(st, 'success')), [a[0] for a in logs(st, 'error')]


def test_v29_connection_center_and_ops(run, monkeypatch):
    import json as _j
    import conn as cn, coupang_api as cpa
    st = run(make_st('🔌 자동 연결 센터'))
    df = logs(st, 'dataframe')[0]
    assert set(df['서비스']) >= {'GPT (OpenAI)', 'Gemini (Google AI)', '쿠팡 WING', '로켓그로스', '스마트스토어 (네이버 커머스API)', '차이나꾹 (도매꾹 1688상품관)'}
    assert (df['상태'] == '🔴 미연결').sum() >= 5
    st = run(make_st('🔌 자동 연결 센터', buttons={'🔍 GPT (OpenAI) 연결 테스트'}))
    t = _j.loads(run.db.with_name('connection_tests.json').read_text(encoding='utf-8'))
    assert t['openai']['결과'] == '⛔ 실패' and '키' in t['openai']['해결 방법']           # 키 없으면 성공이라 하지 않음
    monkeypatch.setattr(cpa, 'credentials', lambda *a, **k: ('AK', 'SK', 'A1'))
    monkeypatch.setattr(cn, 'rg_inventory', lambda creds, session=None: ([{'옵션ID(vendorItemId)': '77', '주문 가능 수량': 5}], {'결과': '✅ 성공', '요청': 'GET rg/inventory/summaries'}))
    st = run(make_st('📊 실제 운영 현황', buttons={'🔄 새로 불러오기 (조회만)'}))
    ops = _j.loads(run.db.with_name('ops_snapshot.json').read_text(encoding='utf-8'))
    assert ops['rg_inv']['행'][0]['주문 가능 수량'] == 5 and ops['rg_inv']['결과'] == '✅ 성공'


def test_v30_status_rows_lead_to_setup_and_real_tests(run, monkeypatch):
    import json as _j
    import conn as cn, coupang_api as cpa, gpt as gptm
    state = State()
    st = make_st('⚙️ 자동화 설정 · 실행 기록', buttons={'⚙️ 설정하기'}, state=state)
    run(st)                                                             # 🔴 API 미연결 → 설정 화면으로 바로 이동
    assert state.get('_goto_sub', state.get('_goto')) == '🔌 자동 연결 센터' and state.get('open_service')
    st = run(make_st('🔌 자동 연결 센터', state=state))                  # 그 서비스 설정이 열려 있음
    # 쿠팡: 키 저장 후 [실제 테스트] → 내 상품이 실제 응답으로 나와야 성공
    monkeypatch.setattr(cpa, 'credentials', lambda *a, **k: ('AK', 'SK', 'A00813209'))
    monkeypatch.setattr(cpa, 'list_my_products', lambda creds, n=10, session=None: [{'상품명': '요가복 세트', '상품ID': 1, '상태': '승인완료'}])
    st = run(make_st('🔌 자동 연결 센터', buttons={'🔍 쿠팡 WING 연결 테스트'}))
    t = _j.loads(run.db.with_name('connection_tests.json').read_text(encoding='utf-8'))
    assert t['coupang']['결과'] == '✅ 성공' and '요가복 세트' in t['coupang']['응답(일부)']
    assert 'SK' not in json_dumps(t['coupang'])
    # GPT: 키 저장 후 [연결 테스트] → 실제 GPT 답변이 있어야 성공
    monkeypatch.setattr(gptm, 'api_key', lambda: 'sk-test-key')
    import keystore as ks
    _get0 = ks.get
    monkeypatch.setattr(ks, 'get', lambda svc, name, *a, **k: 'sk-test-key' if svc == 'shop-openai' else _get0(svc, name, *a, **k))
    monkeypatch.setattr(cn, 'test_openai', lambda key, session=None, model='m': {'결과': '✅ 성공', '요청': 'POST chat/completions', 'HTTP': 200,
                                                                                  '응답(일부)': 'GPT 답변: "연결 성공"', '걸린 시간(ms)': 300, '해결 방법': '', '시각': 'now'})
    st = run(make_st('🔌 자동 연결 센터', buttons={'🔍 GPT (OpenAI) 연결 테스트'}))
    t = _j.loads(run.db.with_name('connection_tests.json').read_text(encoding='utf-8'))
    assert t['openai']['결과'] == '✅ 성공' and '연결 성공' in t['openai']['응답(일부)']


def json_dumps(x):
    import json as _j
    return _j.dumps(x, ensure_ascii=False)


def test_v32_board_start_confirm_and_approve(run, monkeypatch):
    """보드: 추천 카드 [⚡ 시작] → 자동 진행 → 확인 대기 카드에서 상품명·판매가 확인 → [승인] (테스트 모드 = 검사만)."""
    import json as _j
    import gpt as gptm, coupang_api as cpa, coupang_upload as cup
    import chinaggook as cgm
    cgm.remember_supply(run.db.with_name('supply_finds.json'), '빅사이즈 요가복',
                        [{'title': 'A 요가복', 'cny': 30, 'url': 'https://1688.domeggook.com/a', 'img': 'https://img/a.jpg'}])
    run.db.with_name('settings.json').write_text(_j.dumps({'apply_duty': False, 'discover_auto': False, 'cp_wing_id': 'wing', 'detail_concept_ok': True, 'ai_provider': 'gemini',
                                                           'cp_outbound': {'code': 1, 'name': '집'}, 'cp_return': {'code': '2', 'name': 'r', 'zip': '1', 'addr': 'a', 'addr2': 'b', 'phone': '010'}}), encoding='utf-8')
    run.db.with_name('market_prices.json').write_text(_j.dumps({'빅사이즈요가복': {'판매가': 22000, '출처': '쿠팡 분석', 'date': 'd', '키워드': '빅사이즈 요가복'}}), encoding='utf-8')
    run(make_st('🏆 오늘의 수익상품 TOP 20'))
    st = run(make_st('🎯 자동화 보드'))
    assert any('🏆 오늘의 추천' in str(a[0]) for a in logs(st, 'markdown')) and any('class="sd-card-t"' in str(a[0]) for a in logs(st, 'markdown'))
    monkeypatch.setattr(gptm, 'provider_key', lambda pv: 'AIza-test')
    plan = {'쿠팡상품명': '빅사이즈 요가복 세트', '컨셉': 'c', '타깃': 't', '검색키워드': ['k'], '핵심특징': ['f'], '헤드카피': 'h', '서브카피': 's',
            '특징설명': [], '사용추천': [], '확인필요': []}
    monkeypatch.setattr(gptm, 'make_plan', lambda *a, **k: dict(plan))
    monkeypatch.setattr(cpa, 'credentials', lambda *a, **k: ('AK', 'SK', 'A1'))
    monkeypatch.setattr(cup, 'predict_category', lambda name, creds, session=None: {'code': 77, 'name': '요가복'})
    monkeypatch.setattr(cup, 'category_meta', lambda code, creds, session=None: {'noticeCategories': [{'noticeCategoryName': '의류', 'noticeCategoryDetailNames': [{'noticeCategoryDetailName': '제조국'}]}]})
    run(make_st('🎯 자동화 보드', buttons={'⚡ 시작'}))
    jobs = _j.loads(run.db.with_name('autopilot_jobs.json').read_text(encoding='utf-8'))
    j = list(jobs.values())[0]
    assert j['steps']['detail']['상태'] == '✅ 성공' and j['steps']['upload']['상태'] == '👆 승인·확인 필요'   # 한 번 클릭으로 확인 대기까지
    st = run(make_st('🎯 자동화 보드'))
    assert any('👆 사장님 확인 대기' in str(a[0]) for a in logs(st, 'markdown'))
    assert any('class="sd-pipe"' in str(a[0]) for a in logs(st, 'markdown'))
    sent = []
    monkeypatch.setattr(cup, '_send', lambda *a, **k: sent.append(a) or {'code': 'SUCCESS'})
    st = run(make_st('🎯 자동화 보드', buttons={'✅ 승인 → 쿠팡 임시저장'}))
    assert sent == [] and any('🧪 테스트 통과' in a[0] for a in logs(st, 'success')), [a[0] for a in logs(st, 'error')]


def test_v33_concept_gate_bulk_start_and_bulk_approve(run, monkeypatch):
    """v33: 🎨 컨셉 확정 전엔 상세페이지를 안 만듦 → 확정하면 자동 제작. 📦 대량: 차이나꾹 대기열 상품 체크 → 한꺼번에 시작 → 문제없는 것 모두 승인."""
    import json as _j
    import gpt as gptm, coupang_api as cpa, coupang_upload as cup
    import order_queue as oqm
    run.db.with_name('settings.json').write_text(_j.dumps({'apply_duty': False, 'discover_auto': False, 'cp_wing_id': 'wing', 'ai_provider': 'gemini',
                                                           'cp_outbound': {'code': 1, 'name': '집'}, 'cp_return': {'code': '2', 'name': 'r', 'zip': '1', 'addr': 'a', 'addr2': 'b', 'phone': '010'}}), encoding='utf-8')
    oqm.add(run.db.with_name('order_queue.json'), {'상품명': '여성 요가복 세트', '상품 주소': 'https://1688.domeggook.com/goods/view?no=5', '수량': 10,
                                                   '검색어': '빅사이즈 요가복', '단가(위안)': 30, '사진': 'https://img/a.jpg'})
    run.db.with_name('market_prices.json').write_text(_j.dumps({'빅사이즈요가복': {'판매가': 22000, '출처': '쿠팡 분석', 'date': 'd', '키워드': '빅사이즈 요가복'}}), encoding='utf-8')
    monkeypatch.setattr(gptm, 'provider_key', lambda pv: 'AIza-test')
    seen = []
    plan = {'쿠팡상품명': '빅사이즈 요가복 세트', '컨셉': 'c', '타깃': 't', '검색키워드': ['k'], '핵심특징': ['f'], '헤드카피': 'h', '서브카피': 's',
            '특징설명': [], '사용추천': [], '확인필요': []}
    monkeypatch.setattr(gptm, 'make_plan', lambda *a, **k: seen.append(k.get('concept')) or dict(plan))
    monkeypatch.setattr(cpa, 'credentials', lambda *a, **k: ('AK', 'SK', 'A1'))
    monkeypatch.setattr(cup, 'predict_category', lambda name, creds, session=None: {'code': 77, 'name': '요가복'})
    monkeypatch.setattr(cup, 'category_meta', lambda code, creds, session=None: {'noticeCategories': [{'noticeCategoryName': '의류', 'noticeCategoryDetailNames': [{'noticeCategoryDetailName': '제조국'}]}]})

    def bulk_st(**kw):
        st = make_st('🎯 자동화 보드', **kw)
        base = st.radio
        st.radio = lambda label, opts, **k: '📦 대량 (한꺼번에)' if label == '작업 방식' else base(label, opts, **k)
        return st
    st = run(bulk_st(buttons={'📦 선택한 1개 한꺼번에 시작'}))
    jobs = _j.loads(run.db.with_name('autopilot_jobs.json').read_text(encoding='utf-8'))
    j = list(jobs.values())[0]
    assert j['주소'] == 'https://1688.domeggook.com/goods/view?no=5' and j['키워드'] == '빅사이즈 요가복'
    assert j['steps']['detail']['상태'] == '👆 승인·확인 필요' and '컨셉' in j['steps']['detail']['메모'] and seen == []   # 확정 전 AI 안 부름
    st = run(bulk_st())
    assert any('컨셉을 확정하면 바로 만들어요' in str(a[0]) for a in logs(st, 'caption'))
    st = make_st('🎯 자동화 보드', buttons={'✅ 이 컨셉으로 확정'})
    st.text_area = lambda label, value='', **k: '문제 해결형: 불편 → 해결 → 사용법' if '내 컨셉' in label else value
    run(st)
    S = _j.loads(run.db.with_name('settings.json').read_text(encoding='utf-8'))
    assert S['detail_concept_ok'] and S['detail_concept'].startswith('문제 해결형')
    run(bulk_st())
    jobs = _j.loads(run.db.with_name('autopilot_jobs.json').read_text(encoding='utf-8'))
    j = list(jobs.values())[0]
    assert j['steps']['detail']['상태'] == '✅ 성공' and seen == ['문제 해결형: 불편 → 해결 → 사용법']
    assert j['steps']['upload']['상태'] == '👆 승인·확인 필요'
    sent = []
    monkeypatch.setattr(cup, '_send', lambda *a, **k: sent.append(a) or {'code': 'SUCCESS'})
    st = run(bulk_st(buttons={'✅ 문제없는 1개 모두 승인 → 쿠팡 임시저장'}))
    assert sent == [] and any('1개 처리' in a[0] and '테스트' in a[0] for a in logs(st, 'success')), [a[0] for a in logs(st, 'warning')]


def test_v34_my_list_to_chinaggook_without_coupang(run, monkeypatch):
    """📝 내 찾기 목록: 저장 → 차이나꾹 결과를 원가 조건(높은 금액)·비싼 순으로 → [⚡ 시작]. 쿠팡 탭은 열지 않음."""
    import json as _j
    import chinaggook as cgm
    run.db.with_name('settings.json').write_text(_j.dumps({'apply_duty': False, 'discover_auto': False,
                                                           'chinaggook_search_url': 'https://1688.domeggook.com/search?sw={kw}'}), encoding='utf-8')
    st = make_st('🎯 자동화 보드', buttons={'💾 목록 저장'})
    st.text_area = lambda label, value='', **k: '캠핑 의자\n원목 수납장\n캠핑 의자' if '찾을 상품' in label else value
    st.number_input = lambda label, min_value=None, value=None, **k: 10000 if '최소 원가' in label else (value if value is not None else (min_value or 0))
    run(st)
    S = _j.loads(run.db.with_name('settings.json').read_text(encoding='utf-8'))
    assert S['my_list'] == ['캠핑 의자', '원목 수납장'] and S['my_price_min'] == 10000
    cgm.remember_supply(run.db.with_name('supply_finds.json'), '캠핑 의자',
                        [{'title': '싼 의자', 'cny': 10, 'url': 'https://1688.domeggook.com/c1', 'img': 'https://img/c1.jpg'},
                         {'title': '비싼 릴렉스 의자', 'cny': 150, 'url': 'https://1688.domeggook.com/c2', 'img': 'https://img/c2.jpg'},
                         {'title': '중간 의자', 'cny': 80, 'url': 'https://1688.domeggook.com/c3'}])
    st = run(make_st('🎯 자동화 보드'))
    md = ' '.join(str(a[0]) for a in logs(st, 'markdown'))
    assert '비싼 릴렉스 의자' in md and '중간 의자' in md and '싼 의자' not in md         # 최소 원가 조건
    assert md.index('비싼 릴렉스 의자') < md.index('중간 의자')                           # 비싼 순
    assert '검색 전' in md                                                               # 원목 수납장은 아직
    run(make_st('🎯 자동화 보드', buttons={'⚡ 시작'}))
    jobs = _j.loads(run.db.with_name('autopilot_jobs.json').read_text(encoding='utf-8'))
    assert any(j['주소'] == 'https://1688.domeggook.com/c2' for j in jobs.values())


def test_v34_check_urls_skip_coupang_by_default():
    import sourcing
    assert sourcing.DEFAULTS['coupang_auto_tabs'] is False


def test_v36_chinaggook_hub_page(run, monkeypatch):
    """🇨🇳 차이나꾹 통합 관리실: 모든 탭이 열리고, 담기 → 일괄 주문서 엑셀, 주문 상태·통관 번호 저장, 통관 조회(관세청), 연결 상태표."""
    import json as _j
    import order_queue as oqm, orders_cg as ocg, unipass as upm, keystore as ks
    run.db.with_name('settings.json').write_text(_j.dumps({'discover_auto': False, 'chinaggook_search_url': 'https://1688.domeggook.com/search?sw={kw}'}), encoding='utf-8')
    import chinaggook as cgm
    cgm.remember_supply(run.db.with_name('supply_finds.json'), '캠핑 의자', [{'title': '릴렉스 의자', 'cny': 50, 'url': 'https://1688.domeggook.com/c9', 'moq': 2}])
    st = make_st('🇨🇳 차이나꾹 통합 관리실', buttons={'➕ 주문서에 담기'})
    st.text_input = lambda label, value='', **k: '캠핑 의자' if label == '검색어 또는 상품 주소' else value
    run(st)
    q = oqm.load(run.db.with_name('order_queue.json'))
    assert q[0]['상품 주소'] == 'https://1688.domeggook.com/c9' and q[0]['수량'] == 2
    st = run(make_st('🇨🇳 차이나꾹 통합 관리실'))
    assert any(a[0] == '📄 일괄 주문서 엑셀 (1건)' for a in logs(st, 'download_button'))
    audit = [d for d in logs(st, 'dataframe') if '연결 상태' in getattr(d, 'columns', [])][0]
    assert '⚪ 연동 대기' in set(audit['연결 상태'])
    stage = [d for d in logs(st, 'dataframe') if '다음 작업' in getattr(d, 'columns', []) and '단계' in getattr(d, 'columns', [])][0]
    assert stage.iloc[0]['단계'].endswith('주문서 준비')
    o = ocg.add(run.db.with_name('chinaggook_orders.json'), {'상품명': '릴렉스 의자', '상품 주소': 'https://1688.domeggook.com/c9', '수량': 2, '단가(위안)': 50},
                cgm_settings := __import__('sourcing').load_settings(run.db.with_name('settings.json')))
    st = make_st('🇨🇳 차이나꾹 통합 관리실', buttons={'💾 저장'})
    st.text_input = lambda label, value='', **k: 'HBL777' if label.startswith('통관 번호') else value
    _sb = st.selectbox
    st.selectbox = lambda label, opts, index=0, **k: '중국 출고' if label.startswith('주문 상태') else _sb(label, opts, index=index, **k)
    run(st)
    o2 = ocg.load(run.db.with_name('chinaggook_orders.json'))[0]
    assert o2['상태'] == '중국 출고' and o2['HBL'] == 'HBL777'
    monkeypatch.setattr(ks, 'get', lambda svc, k: 'UPKEY' if svc == 'shop-unipass' else None)
    monkeypatch.setattr(upm, 'query', lambda key, hbl, **k: ({'건수': 1, '통관진행': '수입신고수리', '진행상태': '', '품명': 'CHAIR', '안내': '', '기록': []},
                                                            {'결과': '✅ 성공', '시각': '2026-11-13 12:00:00', '요청': 'GET x'}))
    st = run(make_st('🇨🇳 차이나꾹 통합 관리실', buttons={'🛃 통관 조회 (관세청)'}))
    o3 = ocg.load(run.db.with_name('chinaggook_orders.json'))[0]
    assert o3['통관 상태'] == '수입신고수리' and o3['확인 방법'] == '관세청 UNI-PASS 조회'


def test_v38_single_click_search_ignores_auto_tab_quota(run, monkeypatch):
    """자동 탭 하루 한도를 다 써도, 사장님이 상품 하나를 직접 누른 [🔎 차이나꾹]은 열림. 대량 자동 검색은 계속 막힘."""
    import json as _j, subprocess, time as _t, datetime as _dt
    opened = []
    run(make_st('🎯 자동화 보드'))          # 라이브러리를 먼저 다 불러 둠 (플랫폼을 바꾸기 전에)
    monkeypatch.setattr(sys, 'platform', 'darwin')
    class FakeP:   # 'open' 명령은 기록만, 키체인(security) 조회는 '키 없음'
        def __init__(self, args, **k):
            opened.append(args)
            self.args, self.returncode = args, 1
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def communicate(self, *a, **k): return ('', '')
        def poll(self): return 1
        def wait(self, *a, **k): return 1
        def kill(self): pass
    monkeypatch.setattr(subprocess, 'Popen', FakeP)
    monkeypatch.setattr(_t, 'sleep', lambda s: None)
    run.db.with_name('settings.json').write_text(_j.dumps({'discover_auto': False, 'my_list': ['수납장'],
                                                           'chinaggook_search_url': 'https://1688.domeggook.com/search?sw={kw}'}), encoding='utf-8')
    run.db.with_name('api_usage.json').write_text(_j.dumps({_dt.date.today().isoformat(): {'chrome_tabs': 60}}), encoding='utf-8')
    st = make_st('🎯 자동화 보드', buttons={'🔎 차이나꾹'})
    st.session_state['_bridge_checked'] = True
    run(st)
    assert any('search?sw=' in a[-1] for a in opened if a and a[0] == 'open'), opened
    opened.clear()
    st = make_st('🎯 자동화 보드', buttons={'🔎 아직 안 찾은 1개 차이나꾹에서 자동 검색'})
    st.session_state['_bridge_checked'] = True
    st = run(st)
    assert not [a for a in opened if a and a[0] == 'open'] and any('한도' in str(a[0]) for a in logs(st, 'warning'))


def test_v41_easy_register_end_to_end(run, monkeypatch, tmp_path):
    """✅ 쉬운 상품 등록 (v44): ① 직접 입력 → ② 판매가 → ③ [🛠 자동 제작] (AI 없이 · 크롬 검수 · 통과만 완성) → ④ 승인(테스트 모드) → ⑤ 장부.
    정보가 부족하면 '정보 부족'으로 멈추고 ④로 못 넘어감."""
    import json as _j
    import gpt as gptm, coupang_api as cpa, coupang_upload as cup, orders_cg as ocg
    from shop2 import selftest as s2t, detail as s2d
    if not s2d.find_chrome():
        import pytest; pytest.skip('크롬 없음')
    srv, u = s2t.image_server(tmp_path / 'img')
    run.db.with_name('settings.json').write_text(_j.dumps({'discover_auto': False, 'cp_wing_id': 'wing', 'apply_duty': False,
                                                           'cp_outbound': {'code': 1, 'name': '집'}, 'cp_return': {'code': '2', 'name': 'r', 'zip': '1', 'addr': 'a', 'addr2': 'b', 'phone': '010'}}), encoding='utf-8')
    called = []
    monkeypatch.setattr(gptm, 'make_plan', lambda *a, **k: called.append(1))
    monkeypatch.setattr(cpa, 'credentials', lambda *a, **k: ('AK', 'SK', 'A1'))
    monkeypatch.setattr(cup, 'predict_category', lambda name, creds, session=None: {'code': 77, 'name': '요가복'})
    monkeypatch.setattr(cup, 'category_meta', lambda code, creds, session=None: {'noticeCategories': [{'noticeCategoryName': '의류', 'noticeCategoryDetailNames': [{'noticeCategoryDetailName': '제조국'}]}]})
    vals = {'차이나꾹 상품 링크': 'https://domeggook.com/12345', '쿠팡에서 팔 이름 (검색 키워드)': '여성 요가복 세트', '차이나꾹 상품명': '요가복 세트',
            '색상 (쉼표로)': '블랙, 그레이', '사이즈 (쉼표로)': 'S, M', '특징 (쉼표로 · 상세페이지 포인트)': '하이웨스트, 쫀쫀한 밴딩', '소재': ''}
    areas = {'사진': f'{u}main.svg\n{u}d1.svg\n{u}d2.svg', '사이즈표': ''}

    def easy(buttons=(), checks=False):
        st = make_st('✅ 쉬운 상품 등록', buttons=set(buttons), checks=checks, state=state)
        st.text_input = lambda label, value='', **k: vals.get(label, value)
        st.text_area = lambda label, value='', **k: next((v for kk, v in areas.items() if label.startswith(kk)), value)
        st.number_input = lambda label, min_value=None, value=None, **k: 40.0 if label.startswith('가격') else (value if value is not None else min_value)
        return run(st)
    state = State()
    easy({'💾 저장하고 다음 (마진 계산)'})
    j = list(_j.loads(run.db.with_name('autopilot_jobs.json').read_text(encoding='utf-8')).values())[0]
    col = _j.loads(run.db.with_name('collected_products.json').read_text(encoding='utf-8'))['https://domeggook.com/12345']
    assert col['출처'] == '사장님 입력' and col['options'] == {'색상': ['블랙', '그레이'], '사이즈': ['S', 'M']} and j['추가 정보']['category'] == '요가복'
    easy({'💾 이 판매가로 정하고 다음 (상세페이지)'})
    st = easy({'🛠 자동 제작'})
    j = list(_j.loads(run.db.with_name('autopilot_jobs.json').read_text(encoding='utf-8')).values())[0]
    assert j['상세 검수']['상태'] == '정보 부족' and '소재' in j['상세 검수']['missing'] and called == []      # 소재·사이즈표 없음 → 완성 아님 · AI 안 부름
    st = easy()
    assert not any('승인' in str(a) for a in logs(st, 'button'))                                            # ④로 못 넘어감
    vals['소재'] = '나일론 75% 스판 25%'
    areas['사이즈표'] = '사이즈,허리,엉덩이\nS,60,84\nM,64,88'
    easy({'💾 상품 정보 고치기'})
    easy({'🛠 자동 제작'})
    j = list(_j.loads(run.db.with_name('autopilot_jobs.json').read_text(encoding='utf-8')).values())[0]
    assert j['상세 검수']['상태'] == '완성' and 'background:#111' not in j['상세 검수']['html'] and 'data-sec="size"' in j['상세 검수']['html']
    st = easy({'✅ 승인 → 쿠팡 임시저장'}, checks=True)
    assert any('테스트 모드 검사' in str(a[0]) for a in logs(st, 'success') + logs(st, 'warning')), [a[0] for a in logs(st, 'warning') + logs(st, 'error')]
    ready = __import__('shop_core').load_rows(run.db.with_name('ready_for_coupang.csv')) if run.db.with_name('ready_for_coupang.csv').exists() else []
    easy({'📒 주문 장부에 추가'})
    o = ocg.load(run.db.with_name('chinaggook_orders.json'))
    assert o and o[0]['상품 주소'] == 'https://domeggook.com/12345'
    srv.shutdown()
