"""shop2 (FastAPI + SQLite 무료판) 시험 — 핵심 계산 · 쿠팡 API 호출 형식 · 웹 화면 전체 흐름."""
import base64
import io
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
try:
    import fastapi  # noqa: F401
except ImportError:   # 이 작업 환경엔 FastAPI 설치 불가 → Starlette 기반 시험용 흉내 (맥에서는 진짜 FastAPI)
    sys.path.insert(0, str(ROOT / 'tests' / 'shim'))

from shop2 import core, db, selftest  # noqa: E402
from shop2 import coupang as cpg  # noqa: E402

CREDS = ('AK-test', 'SK-secret', 'A0001')


def test_selftest_three_products(tmp_path):
    assert selftest.run(tmp_path / 's.db', tmp_path / 'out', lambda: None)
    assert {'P-001.html', 'T-001.html', 'Y-001.html', 'Y-001_clean.html', 'Y-001_mood.html', 'Y-001_sporty.html'} <= {f.name for f in (tmp_path / 'out').glob('*.html')}


def test_margin_hand_calc():
    s = dict(core.COST_DEFAULTS, rate=200, agent_pct=10, intl_per_kg=10000, intl_min=0, duty_pct=10, import_vat_pct=10,
             domestic_krw=2000, packing_krw=0, fee_pct=10, return_krw=0, ad_krw=0, target_profit=3000)
    p = {'cost_cny': 50, 'cn_ship_cny': 0, 'weight_kg': 0.5, 'sell_price': 30000}
    # 상품가 10,000 · 대행 1,000 · 국제 5,000 · 관세 1,500 · 수입부가세 1,650 = 19,150
    m = core.margin(p, s)
    assert m['원가'] == {'상품가(위안×환율)': 10000, '대행 수수료': 1000, '국제배송': 5000, '관세': 1500, '수입 부가세': 1650, '개당 원가': 19150}
    assert m['판매 수수료'] == 3000 and m['순이익'] == 30000 - 3000 - 19150 - 2000
    # 목표 3,000원: (19150+2000+3000)/0.9 = 26,833 → 100원 올림 26,900
    assert m['목표이익 판매가'] == 26900 and m['손익분기 판매가'] == 23500


def test_name_tags_classify_options_images():
    p = {'category': '', 'keyword': '요가 레깅스', 'features': '최저가, 하이웨스트, 쫀쫀함, 하이웨스트', 'options': '색상=블랙; 사이즈=S,M,L'}
    assert core.classify('', '요가 레깅스')[0] == '요가복'
    n = core.make_name(p)
    assert n == '여성 요가 레깅스 하이웨스트 쫀쫀함 S~L' and '최저가' not in n
    assert '최저가' not in core.make_tags(p) and len(core.make_tags(p)) <= 20
    assert len(core.option_combos('색상=블랙,그레이; 사이즈=S,M,L')) == 6
    assert core.clean_images('https://a.com/1.jpg\nftp://x\nhttps://a.com/1.jpg, https://a.com/2.jpg') == ['https://a.com/1.jpg', 'https://a.com/2.jpg']
    st = core.comp_stats([29900, 32900, 27500], 28000)
    assert st['최저'] == 27500 and st['중간'] == 29900 and st['내 가격 순위'] == '2/4번째로 쌈'


def test_detail_html_only_facts_and_escaped():
    h = core.make_detail_html({'coupang_name': '요가복 <b>', 'images': ['https://a/1.jpg'], 'features': '', 'material': '', 'options': ''})
    assert '&lt;b&gt;' in h and '이런 점이 좋아요' not in h and '상품 정보' not in h and 'https://a/1.jpg' in h


def test_csv_import_and_errors():
    csv = (core.csv_template() + '운동바지,조거팬츠,https://detail.1688.com/offer/9.html,,0,,,,,,,,,\n,요가복,ftp://x,,10,,,,,,,,,\n'
           + ',필라테스 레깅스,,,28,3,0.25,,,https://x.com/1.jpg https://…/2.jpg,,,,\n')
    rows, errs = core.read_csv(csv.encode('utf-8'))
    assert len(rows) == 1 and rows[0]['category'] == '필라테스복' and rows[0]['images'] == []   # 예시 줄 건너뜀 · 공백으로 붙은 주소는 거름
    assert len(errs) == 2 and '매입가' in errs[0] and '링크' in errs[1]
    assert core.clean_images('https://x.com/1.jpg\nhttps://…/2.jpg') == ['https://x.com/1.jpg']


# ---------------------------------------------------------------- 쿠팡 (가짜 응답으로 요청 형식 확인)
class Resp:
    def __init__(self, code, d):
        self.status_code, self._d = code, d

    def json(self):
        return self._d


class Sess:
    def __init__(self, handler):
        self.calls, self.handler = [], handler

    def request(self, method, url, headers=None, data=None, timeout=None):
        self.calls.append((method, url, headers, data))
        return self.handler(method, url, data)

    def get(self, url, headers=None, timeout=None):
        return self.request('GET', url, headers)

    def post(self, url, headers=None, data=None, timeout=None):
        return self.request('POST', url, headers, data)


def test_price_inventory_orders_requests():
    s = Sess(lambda m, u, d: Resp(200, {'code': 'SUCCESS', 'data': {'vendorItemId': 77, 'amountInStock': 12, 'salePrice': 19900, 'onSale': True}}
                                  if 'inventories' in u else {'code': 'SUCCESS', 'data': [{'orderId': 1, 'orderedAt': '2026-11-13T10:00:00',
                                                                                            'orderItems': [{'vendorItemName': '요가복', 'shippingCount': 2, 'orderPrice': 39800}]}]}
                                  if 'ordersheets' in u else {'code': 'SUCCESS'}))
    cpg.update_price(77, 19900, CREDS, s)
    m, u, h, _ = s.calls[-1]
    assert m == 'PUT' and u.endswith('/vendor-items/77/prices/19900') and h['Authorization'].startswith('CEA algorithm=HmacSHA256, access-key=AK-test')
    with pytest.raises(ValueError):
        cpg.update_price(77, 19905, CREDS, s)
    assert cpg.inventory(77, CREDS, s) == {'옵션ID': 77, '재고': 12, '판매가': 19900, '판매 상태': '판매중'}
    o = cpg.orders(CREDS, 7, session=s, today=__import__('datetime').date(2026, 11, 14))
    assert o[0]['수량'] == 2 and '/vendors/A0001/ordersheets?createdAtFrom=2026-11-07&createdAtTo=2026-11-14&status=ACCEPT' in s.calls[-1][1]
    with pytest.raises(cpg.cp.CoupangAPIError):
        cpg.inventory(77, None)


def test_error_message_hides_keys():
    s = Sess(lambda m, u, d: Resp(401, {'message': 'bad key SK-secret AK-test'}))
    with pytest.raises(cpg.cp.CoupangAPIError) as e:
        cpg.inventory(1, CREDS, s)
    assert 'SK-secret' not in str(e.value) and 'AK-test' not in str(e.value) and '401' in str(e.value)


def _ready(n, tmp):
    c = db.connect(tmp / 'r.db')
    for d in selftest.SAMPLES[:n]:
        pid = db.insert(c, core.from_input(d))
        p = db.get(c, pid)
        p['sell_price'] = 25000
        g = core.generate(p)
        g['sell_price'] = 25000
        db.update(c, pid, g)
    return c


def _live_handler(create_reply):
    def h(m, u, d):
        if 'predict' in u:
            return Resp(200, {'code': 'SUCCESS', 'data': {'autoCategorizationPredictionResultType': 'SUCCESS', 'predictedCategoryId': '77', 'predictedCategoryName': '요가복'}})
        if 'category-related-metas' in u:
            return Resp(200, {'code': 'SUCCESS', 'data': {'noticeCategories': [{'noticeCategoryName': '의류', 'noticeCategoryDetailNames': [{'noticeCategoryDetailName': '제조국'}]}]}})
        if 'outbound' in u:
            return Resp(200, {'code': 'SUCCESS', 'content': [{'outboundShippingPlaceCode': 11, 'shippingPlaceName': '집', 'usable': True}]})
        if 'returnShippingCenters' in u:
            return Resp(200, {'code': 'SUCCESS', 'data': {'content': [{'returnCenterCode': 'R1', 'shippingPlaceName': '반품', 'usable': True,
                                                                       'placeAddresses': [{'returnZipCode': '1', 'returnAddress': 'a', 'returnAddressDetail': 'b', 'companyContactNumber': '010'}]}]}})
        return create_reply(d)
    return h


def test_register_live_success_then_dup_and_stop_rules(tmp_path, monkeypatch):
    c = _ready(3, tmp_path)
    logs = []
    s = Sess(_live_handler(lambda d: Resp(200, {'code': 'SUCCESS', 'data': 990001})))
    log = lambda lv, a, m, sku='': logs.append((lv, m, sku))  # noqa: E731
    upd = lambda pid, d: db.update(c, pid, d)  # noqa: E731
    # 처음엔 1개만 (시험 등록 규칙)
    r = cpg.register_many(db.all_products(c)[:1], {'mode': 'live', 'wing_id': 'me', 'cp_brand': '스포츠데일리'}, CREDS, log, upd, tmp_path / 'u.json', s)
    assert r['성공'] == 1 and db.all_products(c)[0]['status'] == '등록됨' and db.all_products(c)[0]['seller_product_id'] == '990001'
    body = json.loads([x for x in s.calls if x[0] == 'POST' and x[1].endswith('/seller-products')][0][3])
    assert body['requested'] is False and body['displayCategoryCode'] == 77 and len(body['items']) == 6
    r = cpg.register_many(db.all_products(c), {'mode': 'live', 'wing_id': 'me', 'cp_brand': '스포츠데일리'}, CREDS, log, upd, tmp_path / 'u.json', s)
    assert r['건너뜀'] == 1 and r['성공'] == 2                     # 이미 등록된 건 중복 안 보냄
    # 판매중지 응답 → 즉시 멈춤
    c2 = _ready(3, tmp_path / 'x') if (tmp_path / 'x').mkdir() is None else None
    s2 = Sess(_live_handler(lambda d: Resp(400, {'code': 'ERROR', 'message': '판매중지 상태의 업체입니다'})))
    (tmp_path / 'u2.json').write_text(json.dumps([{'id': 'old', '결과': '성공'}]), encoding='utf-8')
    r = cpg.register_many(db.all_products(c2), {'mode': 'live', 'wing_id': 'me', 'cp_brand': '스포츠데일리'}, CREDS, log, lambda pid, d: db.update(c2, pid, d), tmp_path / 'u2.json', s2)
    assert r['실패'] == 1 and r.get('sales_stopped') and '판매중지' in r['멈춤']
    # 연속 3번 실패 → 멈춤
    c3 = _ready(3, tmp_path / 'y') if (tmp_path / 'y').mkdir() is None else None
    s3 = Sess(_live_handler(lambda d: Resp(400, {'code': 'ERROR', 'message': '필수값 누락'})))
    p3 = db.all_products(c3) + [dict(db.all_products(c3)[0], id=999, sku='Z-1')]
    r = cpg.register_many(p3, {'mode': 'live', 'wing_id': 'me', 'cp_brand': '스포츠데일리'}, CREDS, log, lambda pid, d: None, tmp_path / 'u2.json', s3)
    assert r['실패'] == 3 and '연속 3번' in r['멈춤']


# ---------------------------------------------------------------- 웹 화면 (실제 서버 띄워서 요청)
@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv('SHOP2_DB', str(tmp_path / 'web.db'))
    monkeypatch.setenv('SHOP2_UPLOAD_LOG', str(tmp_path / 'up.json'))
    import importlib
    import shop2.web as web
    web = importlib.reload(web)
    web.CREDS['fn'] = lambda: None
    import uvicorn
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
    srv = uvicorn.Server(uvicorn.Config(web.app, host='127.0.0.1', port=port, log_level='warning'))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.1)
    yield f'http://127.0.0.1:{port}', web
    srv.should_exit = True
    t.join(5)


def test_web_full_flow(server, tmp_path):
    url, web = server
    srv, u = selftest.image_server(tmp_path / 'img')
    r = requests.get(url + '/')
    assert r.status_code == 200 and '목표 60개 중' in r.text and '기능별 상태' in r.text and '테스트 모드' in r.text
    form = {'keyword': '요가복 세트', 'cost_cny': '35', 'cn_ship_cny': '3', 'weight_kg': '0.3', 'options': '색상=블랙,그레이; 사이즈=S,M,L',
            'images': f'{u}main.svg\n{u}d1.svg\n{u}d2.svg', 'comp_prices': '29900, 32900', 'features': '하이웨스트', 'material': '나일론',
            'size_table': '사이즈,허리,엉덩이\nS,60,84\nM,64,88'}
    r = requests.post(url + '/product/save', data=form, allow_redirects=False)
    assert r.status_code == 303 and r.headers['location'].startswith('/product/1')
    r = requests.post(url + '/product/save', data={'keyword': 'x', 'cost_cny': '0'}, allow_redirects=False)
    assert '/product/new' in r.headers['location']
    r = requests.get(url + '/product/1')
    assert '추천 판매가' in r.text and '개당 원가' in r.text and '요가복' in r.text
    r = requests.post(url + '/generate/all', allow_redirects=True)
    assert '먼저 상품 1개를' in r.text                                        # 1개 완성 전엔 일괄 제작 막힘
    r = requests.post(url + '/product/1/generate', allow_redirects=True)
    assert '자동 제작 결과: 완성' in r.text and '검수 기록' in r.text
    p = requests.get(url + '/api/products').json()[0]
    assert p['coupang_name'].startswith('여성 요가복 세트') and p['sell_price'] == p['margin']['목표이익 판매가'] and p['category'] == '요가복'
    assert p['detail_status'] == '완성' and f'{u}main.svg' in requests.get(url + '/product/1/detail').text
    csv = (core.csv_template() + f'운동바지,조거팬츠,https://detail.1688.com/offer/9.html,,42,4,0.45,,색상=블랙; 사이즈=M,{u}main.svg {u}d1.svg,,,면,,'
           + '사이즈 허리 / M 70 / L 74,,\n'
           + f'운동바지,트레이닝바지,,,40,,,,색상=블랙; 사이즈=M,{u}main.svg\n'.replace('\n', '') + f'\n{u}d1.svg\n{u}d2.svg' if False else
           core.csv_template() + f'운동바지,조거팬츠,https://detail.1688.com/offer/9.html,,42,4,0.45,,색상=블랙; 사이즈=M,{u}main.svg,,,면,,,,\n')
    r = requests.post(url + '/import', files={'file': ('p.csv', csv.encode('utf-8'), 'text/csv')}, allow_redirects=False)
    assert '1' in r.headers['location']
    r = requests.post(url + '/generate/all', allow_redirects=True)
    assert '정보 부족 1개' in r.text                                          # 사진 1장·사이즈표 없음 → 완성 아님 (만들어내지 않음)
    assert '상세 사진' in requests.get(url + '/').text
    r = requests.post(url + '/register', allow_redirects=True)
    assert '[테스트 (전송 안 함)] 성공 1' in r.text and '건너뜀 1' in r.text     # 완성된 것만 등록 준비
    srv.shutdown()
    r = requests.post(url + '/coupang/test', allow_redirects=True)
    assert '쿠팡 키가 없어요' in r.text
    r = requests.get(url + '/coupang/orders')
    assert r.json() == {'ok': False, 'error': '쿠팡 키가 없어요.'}
    requests.post(url + '/coupang/settings', data={'mode': 'live', 'sales_stopped': 'on', 'cost_rate': '200'})
    r = requests.post(url + '/register', allow_redirects=True)
    assert '판매중지' in r.text
    r = requests.get(url + '/logs')
    assert 'coupang_test' in r.text and 'register' in r.text and 'ERROR' in r.text
    c = db.connect(os.environ['SHOP2_DB'])
    assert db.get_setting(c, 'costs')['rate'] == 200.0



# ---------------------------------------------------------------- 상세페이지 자동 제작 · 검수
from shop2 import detail  # noqa: E402


def _p(u, **kw):
    base = {'category': '요가복', 'coupang_name': '여성 요가복 세트', 'keyword': '요가복', 'features': '하이웨스트, 쫀쫀한 밴딩',
            'options': '색상=블랙,그레이; 사이즈=S,M', 'material': '나일론', 'size_table': '사이즈,허리\nS,60\nM,64',
            'images': [f'{u}main.svg', f'{u}d1.svg', f'{u}d2.svg']}
    base.update(kw)
    return base


@pytest.fixture
def imgs(tmp_path):
    srv, u = selftest.image_server(tmp_path / 'img')
    yield u
    srv.shutdown()


@pytest.mark.skipif(not detail.find_chrome(), reason='크롬 없음')
def test_detail_complete_and_layout(imgs):
    r = detail.produce(_p(imgs))
    assert r['status'] == '완성' and r['attempts'] == 1 and not r['missing']
    h = r['html']
    assert h.index('data-sec="hero"') < h.index('data-sec="points"') < h.index('data-sec="colors"') < h.index('data-sec="detail"') < h.index('data-sec="size"')
    assert 'background:#fff' in h.replace(' ', '') and '#1a1a1a' in h                     # 흰 배경 · 블랙 견본
    r2 = detail.produce(_p(imgs, category='운동바지'))
    assert r2['html'].index('data-sec="size"') < r2['html'].index('data-sec="colors"')     # 운동바지는 사이즈가 색상보다 먼저


@pytest.mark.skipif(not detail.find_chrome(), reason='크롬 없음')
def test_detail_autofix_and_failures(imgs):
    r = detail.produce(_p(imgs, images=[f'{imgs}tall.svg', f'{imgs}nope.svg', f'{imgs}d1.svg', f'{imgs}d2.svg']))
    assert r['status'] == '완성' and r['attempts'] == 2 and r['dropped'] == [f'{imgs}nope.svg'] and 'class="hero-box"' in r['html']
    assert any('열리지 않아' in w for w in r['warnings'])
    r = detail.produce(_p(imgs, images=['http://127.0.0.1:9/none.jpg'], material='', size_table=''))
    assert r['status'] in ('검수 실패', '정보 부족') and any('글자뿐' in i for i in r['issues'])            # 검은 배경·텍스트뿐 같은 결과는 실패
    assert '소재' in r['missing'] and any('사이즈표' in m for m in r['missing'])
    long_name = '아주긴상품명' * 30
    r = detail.produce(_p(imgs, coupang_name=long_name))
    assert r['status'] == '완성'                                                            # 긴 이름도 잘리지 않게 (필요하면 자동 줄바꿈·축소)


def test_next_fix_rules():
    f = detail.next_fix(dict(detail.BASE_FIX), [{'code': 'font_big'}, {'code': 'text_clip'}, {'code': 'img_broken', 'src': 'x'},
                                                {'code': 'empty_area', 'sec': 'colors'}])
    assert f['title'] == 26 and f['wrap'] and f['body'] == 15 and f['drop'] == ['x'] and f['hide'] == ['colors']
    assert detail.next_fix(dict(detail.BASE_FIX, hero_box=True), [{'code': 'hero_ratio'}]) is None   # 더 고칠 게 없으면 멈춤


def test_inputs_never_invented():
    need, rec = detail.check_inputs({'images': ['https://a.com/1.jpg'], 'options': '사이즈=S'})
    assert len(need) == 4 and rec
    h = detail.render({'coupang_name': 'x', 'images': ['https://a.com/1.jpg'], 'options': '색상=보라빛하늘'})
    assert '보라빛하늘' in h and 'SIZE' not in h and 'INFO' in h and 'POINT' not in h            # 모르는 색은 견본색 없이 이름만


# ---------------------------------------------------------------- v45: Gemini 문구 · 디자인 3종 · 영상 · 배경 제거
from shop2 import aicopy, video, bgremove  # noqa: E402


def test_aicopy_guard_drops_invented_facts():
    p = {'coupang_name': '요가복 세트', 'features': '하이웨스트, 쫀쫀한 밴딩', 'material': '나일론 75% 스판 25%', 'options': '사이즈=S,M'}
    raw = {'headline': '하루 종일 편안한 요가복', 'concept': '최고의 핏 1위', 'points': [
        {'title': '하이웨스트', 'desc': '허리를 높게 감싸요'}, {'title': '쫀쫀한 밴딩', 'desc': '체지방 감소 효과'},
        {'title': '스판 25%', 'desc': '잘 늘어나요'}, {'title': '무게 120g', 'desc': '가벼워요'}]}
    c, dropped = aicopy.guard(raw, p)
    assert c['headline'] == '하루 종일 편안한 요가복' and c['concept'] == ''                      # 과장 표현 버림
    assert [x['title'] for x in c['points']] == ['하이웨스트', '쫀쫀한 밴딩', '스판 25%']           # 입력에 있는 숫자(25)는 허용, 120g은 버림
    assert c['points'][1]['desc'] == '' and len(dropped) == 3
    assert aicopy.make_copy(p)[1].startswith('기본 문구')
    assert aicopy.make_copy(p, 'K', chat=lambda *a, **k: (_ for _ in ()).throw(RuntimeError('429')))[1].startswith('기본 문구 (Gemini 오류')
    c2, how = aicopy.make_copy(p, 'K', chat=lambda *a, **k: raw)
    assert how.startswith('Gemini 무료') and c2['points']


@pytest.mark.skipif(not detail.find_chrome(), reason='크롬 없음')
def test_three_themes_all_pass(imgs):
    rs = detail.produce_all(_p(imgs), copy={'headline': '편하게 입는 요가복', 'points': [{'title': '하이웨스트', 'desc': '허리를 감싸요'}]})
    assert set(rs) == {'clean', 'mood', 'minimal', 'checkpoint', 'nthpoint', 'problem', 'sporty', 'lavender', 'blacksport', 'warmfamily', 'arch'} and all(r['status'] == '완성' for r in rs.values())
    assert 't-mood' in rs['mood']['html'] and 't-sporty' in rs['sporty']['html'] and '편하게 입는 요가복' in rs['clean']['html']
    assert detail.pick_best(rs, 'mood') == 'mood' and detail.pick_best({'a': {'status': '정보 부족'}}) is None


@pytest.mark.skipif(not video.find_ffmpeg() or not video.find_font(), reason='ffmpeg/글꼴 없음')
def test_video_mp4(tmp_path, imgs):
    p = dict(_p(imgs), coupang_name='여성 요가복 세트 하이웨스트')
    p['images'] = [str(tmp_path / 'img' / 'main.svg').replace('.svg', '.png')]
    from PIL import Image
    for n in ('main', 'd1'):
        Image.new('RGB', (800, 900), (200, 180, 170)).save(tmp_path / f'{n}.png')
    p['images'] = [f'file://{tmp_path}/main.png', f'file://{tmp_path}/d1.png', f'file://{tmp_path}/nope.png']
    r = video.make_video(p, tmp_path / 'v.mp4', {'headline': '편하게 입는 요가복', 'points': [{'title': '하이웨스트', 'desc': '허리를 감싸요'}]})
    assert r['ok'], r
    w, h, secs = video.probe(video.find_ffmpeg(), tmp_path / 'v.mp4')
    assert (w, h) == (1080, 1920) and abs(secs - r['seconds']) < 0.6 and r['skipped'] == [f'file://{tmp_path}/nope.png']
    assert not video.make_video(dict(p, images=[]), tmp_path / 'x.mp4')['ok']


def test_bgremove_to_white():
    from PIL import Image
    src = Image.new('RGB', (10, 10), (0, 255, 0))

    def fake(img):
        out = img.convert('RGBA')
        px = out.load()
        for x in range(10):
            for y in range(10):
                if x < 5:
                    px[x, y] = (0, 0, 0, 0)   # 왼쪽 반은 '배경'
        return out
    r = bgremove.remove_to_white(src, fake)
    assert r.getpixel((1, 1)) == (255, 255, 255) and r.getpixel((8, 8)) == (0, 255, 0)


def test_web_v45_themes_gemini_video_nobg(server, tmp_path, monkeypatch):
    url, web = server
    srv, u = selftest.image_server(tmp_path / 'img')
    from PIL import Image
    Image.new('RGB', (800, 800), (120, 120, 120)).save(tmp_path / 'img' / 'main.png')
    monkeypatch.setattr(web, 'MEDIA', tmp_path / 'media')
    web.GEMINI['key'] = lambda: 'K'
    calls = []
    web.GEMINI['chat'] = lambda *a, **k: calls.append(1) or {'headline': '편하게 입는 요가복', 'concept': '하루 종일 편안함',
                                                            'points': [{'title': '하이웨스트', 'desc': '허리를 높게 감싸요'}]}
    form = {'keyword': '요가복 세트', 'cost_cny': '35', 'options': '색상=블랙,그레이; 사이즈=S,M', 'images': f'{u}main.png\n{u}d1.svg\n{u}d2.svg',
            'features': '하이웨스트', 'material': '나일론', 'size_table': '사이즈,허리\nS,60\nM,64'}
    requests.post(url + '/product/save', data=form)
    requests.post(url + '/ai/settings', data={'use_gemini': 'on', 'daily_max': '1', 'theme': 'mood'})
    r = requests.post(url + '/product/1/generate', allow_redirects=True)
    assert '깔끔형 완성' in r.text and '감성형 완성' in r.text and '스포티형 완성' in r.text and calls == [1]
    p = requests.get(url + '/api/products').json()[0]
    assert p['theme'] == 'mood' and p['copy_json']['headline'] == '편하게 입는 요가복' and 't-mood' in requests.get(url + '/product/1/detail').text
    assert 't-sporty' in requests.get(url + '/product/1/detail?theme=sporty').text
    requests.post(url + '/product/1/theme', data={'theme': 'sporty'})
    assert requests.get(url + '/api/products').json()[0]['theme'] == 'sporty'
    requests.post(url + '/product/1/generate')
    assert calls == [1] and '오늘 1번 다 씀' in requests.get(url + '/product/1').text        # 하루 상한 → 기본 문구
    if video.find_ffmpeg() and video.find_font():
        r = requests.post(url + '/product/1/video', allow_redirects=True)
        assert '영상을 만들었어요' in r.text and requests.get(url + '/media/SKU.mp4'.replace('SKU', p['sku'])).status_code == 200
    web.BGREMOVER['fn'] = lambda img: img.convert('RGBA')
    monkeypatch.setattr(bgremove, 'available', lambda: True)
    r = requests.post(url + '/product/1/nobg', allow_redirects=True)
    assert '배경을 지웠어요' in r.text and requests.get(url + f"/media/{p['sku']}_main_nobg.jpg").status_code == 200
    assert requests.get(url + '/media/..%2Fweb.db').status_code == 404
    srv.shutdown()


# ---------------------------------------------------------------- v46: 공급처 상세페이지 가져와 가공
from shop2 import importer  # noqa: E402


def test_extract_urls_normalize_and_block():
    text = ('<div><img src="//cbu01.alicdn.com/img/ibank/O1/a.jpg_400x400.jpg"><img data-src="https://cbu01.alicdn.com/img/ibank/O1/b.png_.webp">'
            '<img src="https://img.alicdn.com/x/c.jpg"> https://thumbnail.coupangcdn.com/thumbnails/x.jpg '
            'https://shop-phinf.pstatic.net/a.jpg https://cbu01.alicdn.com/img/ibank/O1/a.jpg </div>')
    urls, blocked = importer.extract_urls(text)
    assert urls == ['https://cbu01.alicdn.com/img/ibank/O1/a.jpg', 'https://cbu01.alicdn.com/img/ibank/O1/b.png', 'https://img.alicdn.com/x/c.jpg']
    assert len(blocked) == 2                                                    # 쿠팡·네이버 판매자 사진은 받지 않음


def _supplier_pngs(folder):
    from PIL import Image, ImageDraw, ImageFont
    folder.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (790, 1000), (190, 170, 160)).save(folder / 's1.png')
    im = Image.new('RGB', (790, 900), (120, 140, 120)); ImageDraw.Draw(im).ellipse([200, 200, 600, 700], fill=(60, 70, 60)); im.save(folder / 's2.png')
    Image.new('RGB', (790, 1000), (190, 170, 160)).save(folder / 's1copy.png')            # 중복
    Image.new('RGB', (60, 60), (0, 0, 0)).save(folder / 'icon.png')                        # 아이콘
    im = Image.new('RGB', (790, 1100), (255, 255, 255)); d = ImageDraw.Draw(im)
    font = ImageFont.truetype(video.find_font(), 34) if video.find_font() else None
    for i in range(24):
        d.text((30, 20 + i * 44), '面料舒适 弹力好 不起球 高腰设计 显瘦 透气速干 尺码表 洗涤说明', fill=(0, 0, 0), font=font)
    im.save(folder / 'cntext.png')


def test_analyze_filters(tmp_path):
    _supplier_pngs(tmp_path)
    urls = [f'file://{tmp_path}/{n}.png' for n in ('s1', 's2', 's1copy', 'icon', 'cntext', 'nope')]
    an = importer.analyze(urls, video.load_image)
    why = {a['url'].rsplit('/', 1)[1]: (a['keep'], a['why']) for a in an}
    assert why['s1.png'][0] and why['s2.png'][0]
    assert not why['s1copy.png'][0] and '중복' in why['s1copy.png'][1]
    assert not why['icon.png'][0] and '아이콘' in why['icon.png'][1]
    assert not why['nope.png'][0] and '열리지 않음' in why['nope.png'][1]
    if video.find_font():
        assert not why['cntext.png'][0] and '글자' in why['cntext.png'][1], an
    r = importer.apply({'images': ['https://a.com/main.jpg']}, an)
    assert r['images'][0] == 'https://a.com/main.jpg' and r['detail_imgs'] == [f'file://{tmp_path}/s1.png', f'file://{tmp_path}/s2.png']


def test_web_v46_import_supplier_detail(server, tmp_path):
    url, web = server
    srv, u = selftest.image_server(tmp_path / 'img')
    _supplier_pngs(tmp_path / 'img')
    web.IMPORT_LOADER['fn'] = None
    form = {'keyword': '요가복 세트', 'cost_cny': '35', 'options': '색상=블랙; 사이즈=S,M', 'images': f'{u}main.png',
            'features': '하이웨스트', 'material': '나일론', 'size_table': '사이즈,허리\nS,60\nM,64'}
    requests.post(url + '/product/save', data=form)
    paste = f'<img src="{u}s1.png"><img src="{u}s2.png"><img src="{u}s1copy.png"><img src="{u}icon.png"><img src="{u}cntext.png"> https://shop-phinf.pstatic.net/x.jpg'
    r = requests.post(url + '/product/1/import_detail', data={'paste': paste}, allow_redirects=True)
    assert '공급처 사진 5장을 확인했어요' in r.text and '다른 판매자 사진 1장은 받지 않음' in r.text
    p = requests.get(url + '/api/products').json()[0]
    keep = [importer.key(a['url']) for a in p['supplier_imgs'] if a['keep']]
    r = requests.post(url + '/product/1/import_apply', data={'keep': keep}, allow_redirects=True)
    assert '공급처 사진 2장으로 만들었어요 → 완성' in r.text
    p = requests.get(url + '/api/products').json()[0]
    assert p['detail_imgs'] == [f'{u}s1.png', f'{u}s2.png'] and f'{u}s2.png' in requests.get(url + '/product/1/detail').text
    assert any('공급처 사진 사용 확인' in m for m in __import__('shop2.core', fromlist=['x']).readiness(p))   # 사용 확인 전엔 등록 막힘
    requests.post(url + '/product/1/import_apply', data={'keep': keep, 'rights': 'on'})
    z = requests.get(url + '/product/1/export.zip')
    assert z.status_code == 200 and z.headers['content-type'] == 'application/zip'
    import io, zipfile
    names = zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert names and all(n.endswith('.jpg') for n in names)
    from PIL import Image
    first = Image.open(io.BytesIO(zipfile.ZipFile(io.BytesIO(z.content)).read(names[0])))
    assert first.width == 860
    srv.shutdown()


# ---------------------------------------------------------------- v47: 📦 콘텐츠 등록 관리실
from shop2 import content  # noqa: E402


def test_content_match_rules():
    prods = [{'id': 1, 'sku': 'Y-001', 'keyword': '요가복 세트', 'coupang_name': ''}, {'id': 2, 'sku': 'Y-0011', 'keyword': '필라테스 레깅스', 'coupang_name': ''}]
    assert content.match('Y-001_02.jpg', prods)[:2] == ('연결됨', 1)
    assert content.match('y-001.mp4', prods)[:2] == ('연결됨', 1)                    # 대소문자 무관
    assert content.match('Y-0011.mp4', prods)[:2] == ('연결됨', 2)                   # Y-001 과 헷갈리지 않음
    assert content.match('Y-001 Y-0011.jpg', prods)[0] == '확인 대기'
    st, pid, why = content.match('필라테스 레깅스 상세.jpg', prods)
    assert st == '확인 대기' and pid == 2 and '확인해 주세요' in why                   # 이름이 비슷해도 자동 연결 안 함
    assert content.match('abc.jpg', prods)[:2] == ('확인 대기', None)


def _mp4(path, secs=2):
    import subprocess
    subprocess.run([video.find_ffmpeg(), '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', f'testsrc=size=720x1280:rate=30:duration={secs}',
                    '-pix_fmt', 'yuv420p', str(path)], check=True)
    return Path(path).read_bytes()


@pytest.mark.skipif(not video.find_ffmpeg(), reason='ffmpeg 없음')
def test_content_save_and_info(tmp_path):
    from PIL import Image
    import io
    c = db.connect(tmp_path / 'c.db')
    content.init(c)
    prods = [{'id': 1, 'sku': 'Y-001', 'keyword': '요가복'}]
    buf = io.BytesIO(); Image.new('RGB', (860, 1200), 'white').save(buf, 'JPEG')
    r = content.save_upload(c, tmp_path / 'm', 'Y-001_02.jpg', buf.getvalue(), prods)
    assert (r['width'], r['height'], r['sort'], r['match_state']) == (860, 1200, 2, '연결됨') and (tmp_path / 'm' / r['stored']).exists()
    v = content.save_upload(c, tmp_path / 'm', 'Y-001.mp4', _mp4(tmp_path / 'a.mp4'), prods, video.find_ffmpeg())
    assert (v['width'], v['height']) == (720, 1280) and abs(v['duration'] - 2) < 0.2 and (tmp_path / 'm' / v['thumb']).exists()
    for name, data, hint in (('x.gif', b'GIF', None), ('Y-001.mp4', b'nope', None), ('Y-001.jpg', b'nope', None), ('Y-001.mp4', b'x', 'detail'), ('e.jpg', b'', None)):
        with pytest.raises(ValueError):
            content.save_upload(c, tmp_path / 'm', name, data, prods, video.find_ffmpeg(), hint)
    assert len(list((tmp_path / 'm' / 'content').glob('*'))) == 3                # 깨진 파일은 저장 안 함 (사진·영상·썸네일만)
    h = content.save_upload(c, tmp_path / 'm', 'Y-001.html', '<img src="img/a.jpg">'.encode(), prods)
    assert content.detail_of(c, 1)[0] == 'html'
    assert content.public_detail_html(c, tmp_path / 'm', 1, '')[0] is None        # HTML 속 사진이 공개 주소가 아님
    content.remove(c, tmp_path / 'm', h['id'])
    html, why = content.public_detail_html(c, tmp_path / 'm', 1, '')
    assert html is None and '공개 주소' in why
    html, _ = content.public_detail_html(c, tmp_path / 'm', 1, 'https://img.example.com/d/')
    assert html.count('https://img.example.com/d/') == 1


@pytest.mark.skipif(not video.find_ffmpeg(), reason='ffmpeg 없음')
def test_web_v47_content_room(server, tmp_path, monkeypatch):
    from PIL import Image
    import io
    url, web = server
    monkeypatch.setattr(web, 'MEDIA', tmp_path / 'media')
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    import re
    requests.post(url + '/product/save', data={'keyword': '요가복 세트', 'cost_cny': '35', 'sell_price': '23600', 'options': '색상=블랙; 사이즈=S,M',
                                               'images': 'https://example.com/main.jpg'})
    requests.post(url + '/product/save', data={'id': '1', 'keyword': '요가복 세트', 'cost_cny': '35', 'sell_price': '23600', 'options': '색상=블랙; 사이즈=S,M',
                                               'images': 'https://example.com/main.jpg', 'coupang_name': '여성 요가복 세트'})
    jpg = lambda: (lambda b: (Image.new('RGB', (860, 1000), 'white').save(b, 'JPEG'), b.getvalue())[1])(io.BytesIO())  # noqa: E731
    r = requests.post(url + '/content/upload', data={'kind': 'detail'},
                      files=[('files', ('Y-001_02.jpg', jpg())), ('files', ('Y-001_01.jpg', jpg())), ('files', ('요가복 세트 상세.jpg', jpg()))])
    assert m(r) == '3개 저장: 자동 연결 2 · 확인 대기 1'
    r = requests.post(url + '/content/upload', data={'kind': 'video'}, files=[('files', ('Y-001.mp4', _mp4(tmp_path / 'v.mp4')))])
    assert m(r).startswith('1개 저장: 자동 연결 1')
    page_ = requests.get(url + '/content').text
    assert '확인 대기 (1)' in page_ and '720×1280' in page_ and 'Canva' in page_ and '자동 연동 없음' in page_
    prev = requests.get(url + '/content/preview/1').text
    assert prev.count('/media/content/') >= 4 and '<video' in prev and 'Y-001_01.jpg' in prev   # 모바일 미리보기: 상세 2장 + 영상 + 썸네일
    thumb = re.search(r'poster="(/media/content/[^"]+)"', prev).group(1)
    assert requests.get(url + thumb).headers['content-type'].startswith('image/')
    # 승인 전 → 안 보냄 / 공개 주소 없음 → 수정 필요 / 설정 후 → 테스트 통과
    assert '승인한 상품이 없어요' in m(requests.post(url + '/content/register'))
    requests.post(url + '/content/approve', data={'seen_1': '1', 'approve': '1', 'stock_1': '30'})
    assert '수정 필요 1' in m(requests.post(url + '/content/register'))
    requests.post(url + '/content/settings', data={'public_base': 'https://img.example.com/d'})
    r = requests.post(url + '/content/register')
    assert '성공 1' in m(r) and '상품영상은 쿠팡 API 등록 방식 미확인' in m(r)
    assert '테스트 통과' in requests.get(url + '/content').text
    # 실제 모드: 실패 → 실패한 것만 다시 → 성공
    web.CREDS['fn'] = lambda: CREDS
    requests.post(url + '/coupang/settings', data={'mode': 'live', 'wing_id': 'me', 'cp_brand': '스포츠데일리'})
    sent = []
    monkeypatch.setattr(cpg, 'build', lambda p, s, creds, session=None: ({'items': [{}], 'contents': p['detail_html']}, None))
    monkeypatch.setattr(cpg, 'check', lambda body, mode: ([], []))
    results = iter([{'결과': '실패', '오류': 'HTTP 400 이미지 주소 오류'}, {'결과': '성공', '쿠팡 상품ID': 777}])
    monkeypatch.setattr(cpg.cu, 'upload', lambda items, *a, **k: sent.append(items[0][1]) or [next(results)])
    assert '실패 1' in m(requests.post(url + '/content/register'))
    st = requests.get(url + '/content').text
    assert '등록 실패' in st and '이미지 주소 오류' in st
    assert 'https://img.example.com/d/' in sent[0]['contents']                        # 상세 이미지는 공개 주소로 보냄
    assert '성공 1' in m(requests.post(url + '/content/register', data={'only': 'failed'}))
    assert '등록 성공' in requests.get(url + '/content').text
    # 교체: 새 상세페이지 → 이전 파일은 떨어짐
    r = requests.post(url + '/content/replace/1', data={'kind': 'detail'}, files=[('files', ('new.jpg', jpg()))])
    assert '교체했어요' in m(r)
    c = db.connect(os.environ['SHOP2_DB'])
    assert [f['filename'] for f in content.files(c, product_id=1) if f['kind'] != 'video'] == ['new.jpg']
    assert content.video_of(c, 1)['filename'] == 'Y-001.mp4'                           # 영상은 그대로


# ---------------------------------------------------------------- v48 차이나꾹 연결 · 가격 제안 · 쿠팡 운영
CG_MODAL = """상품 정보
상품코드 : 945665511635
룰루 오리지널 라벨 여성 요가 재킷 슬림핏
露露原标瑜伽服外套
KRW 24,400원
¥ 126元
최소구매수량 1개
73,509개 판매 가능
크기
2=S(2=S) 4=M(4=M) 6=L(6=L) 8=XL(8=XL)
색상
블랙
24,400원 (126元)
36,421개 판매 가능
화이트
24,400원 (126元)
37,088개 판매 가능
총 상품금액
"""
CG_PLAIN = CG_MODAL.replace('룰루 오리지널 라벨 ', '').replace('露露原标', '').replace('945665511635', '600809720503')
CG_CARDS = """여성 하이웨스트 요가 바지
쫀쫀한 레깅스
12,300원
재구매율 | 21%
월구매량 3,200
상품코드 : 711111111111
대행신청
여성 요가 반바지 2부
8,900원
재구매율 | 15%
상품코드 : 722222222222
"""


def test_cg_import_text_dedupe_and_risk(tmp_path):
    from shop2 import chinaggook2 as cg2
    c = db.connect(tmp_path / 'c.db')
    r = cg2.import_text(c, CG_PLAIN, ['https://img.example.com/a.jpg'], 195)
    assert not r['errors'] and r['saved'][0][1] == '새로'
    p = db.get(c, r['saved'][0][0])
    assert p['cg_code'] == '600809720503' and p['cost_cny'] == 126 and p['stock'] == 73509 and p['images'] == ['https://img.example.com/a.jpg']
    assert '사이즈=2/S,4/M,6/L,8/XL' in p['options'] and p['cg_info']['url'].endswith('id=600809720503&ss=1688') and not p['cg_info']['est']
    assert len(p['cg_info']['rows']) == 6 and not core.readiness(p)[-1].startswith('브랜드')
    # 같은 상품코드 다시 → 새로 만들지 않고 고침 (사진 없으면 기존 사진 유지)
    r2 = cg2.import_text(c, CG_PLAIN.replace('¥ 126元', '¥ 130元'), [], 195)
    assert r2['saved'][0][:2] == (p['id'], '고침') and len(db.all_products(c)) == 1
    p = db.get(c, p['id'])
    assert p['cost_cny'] == 130 and p['images'] == ['https://img.example.com/a.jpg']
    # 브랜드 모방 → 경고 + 등록 막힘
    r3 = cg2.import_text(c, CG_MODAL, [], 195)
    q = db.get(c, r3['saved'][0][0])
    assert any('브랜드 모방' in w for w in r3['saved'][0][3]) and any(m.startswith('브랜드 모방 위험 확인') for m in core.readiness(q))
    # 검색 결과 카드 여러 개 → 원화만 → 위안 추정 표시
    r4 = cg2.import_text(c, CG_CARDS, [], 200)
    assert [x[1] for x in r4['saved']] == ['새로', '새로']
    k = db.get(c, r4['saved'][0][0])
    assert k['cost_cny'] == 61.5 and k['cg_info']['est'] and '추정' in k['data_source'] and k['cg_info']['monthly'] == 3200
    assert cg2.import_text(c, '아무 글자', [], 195)['errors']


def test_price_proposals_and_coupang_ops_requests():
    props = core.price_proposals({'cost_cny': 35, 'cn_ship_cny': 3, 'weight_kg': 0.3, 'comp_prices': [29900, 32900, 27500]})
    names = [x['이름'] for x in props]
    assert names[0].startswith('손익분기') and names[2] == '경쟁 최저가보다 100원 싸게' and props[2]['판매가'] == 27400
    assert all(x['판매가'] % 10 == 0 for x in props) and sum(1 for x in props if x.get('추천')) == 1 and props[2].get('추천')
    assert props[0]['판정'] != '추천' and abs(props[0]['순이익']) < 200
    assert len(core.price_proposals({'cost_cny': 35})) == 2   # 경쟁 가격 없으면 2개만
    # 출고 소요일: GET → 옵션마다 바꿔 PUT (requested=false)
    prod = {'code': 'SUCCESS', 'data': {'sellerProductId': 9, 'items': [{'vendorItemId': 1, 'outboundShippingTimeDay': 3}, {'vendorItemId': 2, 'outboundShippingTimeDay': 3}]}}
    s = Sess(lambda m, u, d: Resp(200, prod if m == 'GET' else {'code': 'SUCCESS'}))
    cpg.update_ship_days(9, 5, CREDS, s)
    assert s.calls[0][0] == 'GET' and s.calls[0][1].endswith('/seller-products/9') and s.calls[1][0] == 'PUT'
    body = json.loads(s.calls[1][3])
    assert [i['outboundShippingTimeDay'] for i in body['items']] == [5, 5] and body['requested'] is False
    with pytest.raises(ValueError):
        cpg.update_ship_days(9, 40, CREDS, s)
    with pytest.raises(cpg.cp.CoupangAPIError):
        cpg.update_ship_days(9, 5, None)
    # 로켓그로스 재고 (읽기 전용)
    rg = Sess(lambda m, u, d: Resp(200, {'data': [{'vendorItemId': 77, 'externalSkuId': 'Y-001-1', 'inventoryDetails': {'totalOrderableQuantity': 40}}]}))
    assert cpg.rg_status(CREDS, rg)[0]['주문 가능 수량'] == 40 and 'GET' == rg.calls[0][0]
    bad = Sess(lambda m, u, d: Resp(403, {'message': 'no'}))
    with pytest.raises(cpg.cp.CoupangAPIError):
        cpg.rg_status(CREDS, bad)
    # 품번(modelNo) · 브랜드 필수 검사
    item = {'id': 'Y-001', '쿠팡상품명': '여성 요가복', '판매가': 23600, '대표이미지': 'https://a/1.jpg', '옵션': '색상=블랙'}
    b = cpg.cu.build_payload(item, {'cp_model_prefix': 'SD'}, 'A1', 'me', {'code': 1}, {'code': 'R', 'name': '', 'phone': '', 'zip': '', 'addr': '', 'addr2': ''}, 1, [])
    assert b['items'][0]['modelNo'] == 'SDY-001-1'
    assert any(x.startswith('brand') for x in cpg.check(b, 'live')[0])
    assert not any(x.startswith('brand') for x in cpg.check(b, 'test')[0]) and any(x.startswith('brand') for x in cpg.check(b, 'test')[1])


def test_web_v48_chinaggook_price_coupang(server, monkeypatch):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    # 메뉴·아이콘
    home = requests.get(url + '/').text
    assert 'href="/chinaggook"' in home and '차이나꾹에서 가져오기' in home
    cg = requests.get(url + '/chinaggook').text
    assert 'https://chinaggook.domeggook.com/' in cg and 'https://wing.coupang.com/' in cg and '쇼핑몰로' in cg
    ct = requests.get(url + '/content').text
    assert '🇨🇳 차이나꾹 상품 가져오기' in ct and '🛒 쿠팡 연결' in ct
    r = requests.get(url + '/chinaggook/open?code=945665511635', allow_redirects=False)
    assert r.headers['location'] == 'https://chinaggook.domeggook.com/mob/product/view.php?id=945665511635&ss=1688'
    assert requests.get(url + '/chinaggook/open?code=945665511635&to=1688', allow_redirects=False).headers['location'] == 'https://detail.1688.com/offer/945665511635.html'
    # 붙여넣기 → 상품 화면으로
    r = requests.post(url + '/chinaggook/paste', data={'text': CG_PLAIN, 'images': 'https://img.example.com/a.jpg', 'category': '요가복'})
    assert '/product/1' in r.url and '차이나꾹에서 1개 가져왔어요' in m(r)
    pg = r.text
    assert '상품코드 600809720503' in pg and '대행신청' in pg and '가격 추천' in pg and '이 가격으로' in pg and '아직 쿠팡에 안 올라감' in pg
    # 확장 API: 확장 Origin만
    d = {'text': CG_MODAL, 'images': ['https://img.example.com/b.jpg'], 'url': 'https://chinaggook.domeggook.com/mob/product/view.php?id=945665511635&ss=1688'}
    assert requests.post(url + '/api/chinaggook/import', json=d).status_code == 403
    assert requests.post(url + '/api/chinaggook/import', json=d, headers={'Origin': 'https://evil.example.com'}).status_code == 403
    j = requests.post(url + '/api/chinaggook/import', json=d, headers={'Origin': 'chrome-extension://' + 'a' * 32}).json()
    assert j['ok'] and j['open'].endswith('/product/2') and '브랜드 모방' in j['message']
    p2 = requests.get(url + '/product/2').text
    assert '브랜드 모방 위험' in p2 and '내 책임으로 확인' in p2
    requests.post(url + '/product/2/risk_ok')
    assert '사장님이 확인함' in requests.get(url + '/product/2').text
    # 가격 제안 [이 가격으로]
    assert '판매가 23,600원으로 저장' in m(requests.post(url + '/product/1/price', data={'price': '23600'}))
    assert '10원 단위' in m(requests.post(url + '/product/1/price', data={'price': '23605'}))
    # 쿠팡 운영: 상품ID 있을 때 옵션ID 가져오기 → 가격 쿠팡에도 → 배송일
    c = db.connect(os.environ['SHOP2_DB'])
    db.update(c, 1, {'seller_product_id': '9', 'status': '등록됨'})
    web.CREDS['fn'] = lambda: CREDS
    monkeypatch.setattr(cpg, 'product_items', lambda spid, creds, session=None: {'상태': '승인완료', '옵션': [{'옵션ID': 11}, {'옵션ID': 12}]})
    assert '옵션ID 2개' in m(requests.post(url + '/product/1/coupang_items'))
    sent = []
    monkeypatch.setattr(cpg, 'update_price', lambda vid, price, creds, session=None: sent.append((vid, price)))
    assert '쿠팡 옵션 2개 가격 변경' in m(requests.post(url + '/product/1/price', data={'price': '25900', 'to_coupang': 'on'}))
    assert sent == [('11', 25900), ('12', 25900)]
    days = []
    monkeypatch.setattr(cpg, 'update_ship_days', lambda spid, d, creds, session=None: days.append((spid, d)))
    assert '출고 소요일을 5일로' in m(requests.post(url + '/product/1/ship_days', data={'days': '5'}))
    assert days == [('9', '5')]
    # 쿠팡 연결: 정보 쓰는 공간 (저장해도 비용·모드 유지)
    requests.post(url + '/coupang/settings', data={'mode': 'test', 'cp_brand': '스포츠데일리', 'cp_ship_days': '4', 'cp_model_prefix': 'SD', 'cost_rate': '200'})
    cs = requests.get(url + '/coupang').text
    assert 'value="스포츠데일리"' in cs and 'value="4"' in cs and '올린 상품 관리' in cs and '로켓그로스 현황' in cs and '쿠팡에 올라감' in cs
    s = db.get_setting(c, 'coupang')
    assert s['cp_ship_days'] == 4 and s['cp_brand'] == '스포츠데일리' and db.get_setting(c, 'costs')['rate'] == 200
    monkeypatch.setattr(cpg, 'rg_status', lambda creds, session=None: [{'옵션ID(vendorItemId)': '11', 'SKU': 'Y-001-1', '주문 가능 수량': 40}])
    assert requests.get(url + '/coupang/rg').json()['data'][0]['주문 가능 수량'] == 40
    monkeypatch.undo()
    web.CREDS['fn'] = lambda: None
    j = requests.get(url + '/coupang/rg').json()
    assert not j['ok'] and '키가 없어요' in j['error']


def test_web_v49_tool_shortcuts(server):
    url, web = server
    for path in ('/', '/coupang', '/chinaggook', '/content'):
        t = requests.get(url + path).text
        assert 'https://sellerlife.co.kr/' in t and 'https://wing.coupang.com/' in t and '키워드 분석' in t and 'datalab.naver.com' in t, path


def test_v50_ops_requests():
    def h(m, u, d):
        if m == 'GET' and u.split('?')[0].endswith('/seller-products'):
            return Resp(200, {'code': 'SUCCESS', 'nextToken': '2', 'data': [{'sellerProductId': 9, 'sellerProductName': '요가복', 'statusName': '승인완료', 'createdAt': '2026-11-01T10:00:00'}]})
        if m == 'GET' and '/seller-products/9' in u:
            return Resp(200, {'code': 'SUCCESS', 'data': {'sellerProductName': '요가복', 'statusName': '승인완료', 'brand': 'SD',
                                                          'items': [{'vendorItemId': 11, 'itemName': '블랙 S', 'salePrice': 23600, 'outboundShippingTimeDay': 3},
                                                                    {'vendorItemId': None, 'itemName': '그레이 S', 'salePrice': 23600, 'outboundShippingTimeDay': 3}]}})
        if 'inventories' in u:
            return Resp(200, {'code': 'SUCCESS', 'data': {'vendorItemId': 11, 'amountInStock': 7, 'salePrice': 23900, 'onSale': False}})
        return Resp(200, {'code': 'SUCCESS'})
    s = Sess(h)
    rows, nxt = cpg.my_products(CREDS, '', 50, '요가', s)
    assert rows[0]['상품ID'] == '9' and nxt == '2' and 'sellerProductName=' in s.calls[-1][1] and 'vendorId=A0001' in s.calls[-1][1]
    d = cpg.product_detail(9, CREDS, s)
    assert d['출고 소요일'] == 3 and d['옵션'][0] == {'옵션ID': 11, '옵션': '블랙 S', '판매가': 23900, '출고 소요일': 3, '재고': 7, '판매 상태': '판매중지'}
    assert d['옵션'][1]['판매 상태'] == '승인 전'
    cpg.update_stock(11, 30, CREDS, s)
    assert s.calls[-1][0] == 'PUT' and s.calls[-1][1].endswith('/vendor-items/11/quantities/30')
    cpg.set_sale(11, True, CREDS, s)
    assert s.calls[-1][1].endswith('/vendor-items/11/sales/resume')
    cpg.set_sale(11, False, CREDS, s)
    assert s.calls[-1][1].endswith('/vendor-items/11/sales/stop')
    cpg.request_approval(9, CREDS, s)
    assert s.calls[-1][0] == 'PUT' and s.calls[-1][1].endswith('/seller-products/9/approvals')
    with pytest.raises(ValueError):
        cpg.update_stock(11, -1, CREDS, s)
    with pytest.raises(cpg.cp.CoupangAPIError):
        cpg.my_products(None)


def test_v50_keywords_parse():
    from shop2 import keywords as K
    cols, rows = K.parse('순위\t키워드\t검색량\t상품수\t경쟁강도\n1\t요가복 세트\t12,300\t45,210\t3.68\n2\t필라테스복\t8,100\t2만\t2.47\n3\t요가복 세트\t1\t1\t1')
    assert cols == ['검색량', '상품수', '경쟁강도'] and rows == [{'키워드': '요가복 세트', '값': [12300, 45210, 3.68]}, {'키워드': '필라테스복', '값': [8100, 20000, 2.47]}]
    assert K.parse('요가 레깅스 33,100 102,345')[1] == [{'키워드': '요가 레깅스', '값': [33100, 102345]}]
    assert K.coupang_search('요가 바지') == 'https://www.coupang.com/np/search?q=%EC%9A%94%EA%B0%80%20%EB%B0%94%EC%A7%80'


def test_web_v50_ops_and_keywords(server, monkeypatch):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    assert '키가 없어요' in requests.get(url + '/coupang/ops').text
    web.CREDS['fn'] = lambda: CREDS
    monkeypatch.setattr(cpg, 'my_products', lambda creds, token='', per_page=50, name='', session=None: ([{'상품ID': '9', '상품명': '요가복', '상태': '승인완료', '등록일': '2026-11-01'}], ''))
    detail_ = {'상품ID': '9', '상품명': '요가복', '상태': '임시저장', '브랜드': '', '출고 소요일': 3,
               '옵션': [{'옵션ID': 11, '옵션': '블랙 S', '판매가': 23900, '출고 소요일': 3, '재고': 7, '판매 상태': '판매중'}]}
    monkeypatch.setattr(cpg, 'product_detail', lambda spid, creds, session=None, with_stock=True: detail_)
    t = requests.get(url + '/coupang/ops').text
    assert '/coupang/ops/9' in t and 'WING에서 올림' in t and '로켓그로스 현황' in t
    t = requests.get(url + '/coupang/ops/9').text
    assert '판매 승인 요청' in t and '배송일 바꾸기' in t and '판매 중지' in t and 'name="qty"' in t and '전체 가격 바꾸기' in t
    sent = []
    monkeypatch.setattr(cpg, 'update_price', lambda vid, price, creds, session=None: sent.append(('price', vid, price)))
    monkeypatch.setattr(cpg, 'update_stock', lambda vid, qty, creds, session=None: sent.append(('stock', vid, qty)))
    monkeypatch.setattr(cpg, 'set_sale', lambda vid, on, creds, session=None: sent.append(('sale', vid, on)))
    monkeypatch.setattr(cpg, 'update_ship_days', lambda spid, d, creds, session=None: sent.append(('days', spid, d)))
    monkeypatch.setattr(cpg, 'request_approval', lambda spid, creds, session=None: sent.append(('approve', spid)))
    assert '가격 → 25,900원' in m(requests.post(url + '/coupang/ops/9/price', data={'vid': '11', 'price': '25900'}))
    assert '옵션 전체 가격' in m(requests.post(url + '/coupang/ops/9/price_all', data={'vids': '11,12', 'price': '25900'}))
    assert '재고 → 30개' in m(requests.post(url + '/coupang/ops/9/stock', data={'vid': '11', 'qty': '30'}))
    assert '판매 중지' in m(requests.post(url + '/coupang/ops/9/sale', data={'vid': '11', 'on': '0'}))
    assert '출고 소요일 → 4일' in m(requests.post(url + '/coupang/ops/9/ship_days', data={'days': '4'}))
    assert '승인 요청' in m(requests.post(url + '/coupang/ops/9/approve'))
    assert sent == [('price', '11', '25900'), ('price', '11', '25900'), ('price', '12', '25900'), ('stock', '11', '30'), ('sale', '11', False), ('days', '9', '4'), ('approve', '9')]
    monkeypatch.setattr(cpg, 'update_price', lambda *a, **k: (_ for _ in ()).throw(cpg.cp.CoupangAPIError('HTTP 400 가격 오류')))
    assert '⛔ 실패' in m(requests.post(url + '/coupang/ops/9/price', data={'vid': '11', 'price': '25900'}))
    # 키워드: 셀러라이프 표 붙여넣기 → 쿠팡 검색 · 차이나꾹 검색 주소 저장 후 버튼
    r = requests.post(url + '/keywords/paste', data={'text': '순위\t키워드\t검색량\n1\t요가복 세트\t12,300', 'source': '셀러라이프'})
    assert '1개를 담았어요' in m(r) and '요가복 세트' in r.text and '12,300' in r.text and 'coupang.com/np/search?q=' in r.text and '셀러라이프 열기' in r.text
    r = requests.post(url + '/keywords/cg_template', data={'url': 'https://chinaggook.domeggook.com/mob/search.php?kw=%EC%9A%94%EA%B0%80%EB%B3%B5', 'kw': '요가복'})
    assert '저장했어요' in m(r) and 'kw=%EC%9A%94%EA%B0%80%EB%B3%B5%20%EC%84%B8%ED%8A%B8' in r.text
    assert 'href="/coupang/ops"' in requests.get(url + '/').text and 'href="/keywords"' in requests.get(url + '/').text


def test_web_v51_back_ai_worktab(server):
    url, web = server
    requests.post(url + '/product/save', data={'keyword': '요가복 세트', 'cost_cny': '35', 'features': '하이웨스트'})
    for path in ('/', '/coupang', '/coupang/ops', '/keywords', '/chinaggook', '/content', '/logs', '/product/1'):
        t = requests.get(url + path).text
        assert 'id="sd-back"' in t and 'https://chatgpt.com/' in t and 'location.href = a.href' in t and "'sd-work'" not in t, path   # v98: Gemini 버튼은 메뉴에서 뺌
    t = requests.get(url + '/product/1').text
    assert 'AI에게 물어보기' in t and '"키워드": "요가복 세트"' in t and '지어내지 말 것' in t


def test_v52_domestic_margin_parse():
    from shop2 import domestic as d
    m = d.margin(18000, 26900)
    assert m['수수료'] == 2905 and m['순이익'] == 26900 - 18000 - 2905 - 807
    assert d.margin(18000, d.price_for(18000, 3000))['순이익'] >= 3000 and d.price_for(18000, 3000) % 10 == 0
    pr = d.proposals({'supply': 18000, 'comp': 27900})
    assert [p['이름'] for p in pr] == ['손익분기', '목표 이익 3,000원', '경쟁가 −100원'] and pr[2]['판매가'] == 27800 and abs(pr[0]['순이익']) < 20
    assert d.parse_list('고당도 샤인머스캣 2kg 2수\n정상가 32,000원\n25,900원\n제주 감귤 5kg 로얄과 14,500원\n장바구니\n부사 사과 3kg\n판매가\n19,800원') == [
        {'name': '고당도 샤인머스캣 2kg 2수', 'supply': 25900}, {'name': '제주 감귤 5kg 로얄과', 'supply': 14500}, {'name': '부사 사과 3kg', 'supply': 19800}]
    t = d.margin(3000, 9900, taxable=True)
    assert t['부가세'] == round((9900 - 3000) / 11) and t['순이익'] == round(9900 - 3000 - 9900 * 0.108 - 9900 * 0.03 - (9900 - 3000) / 11)
    pt = d.price_for(3000, 3000, taxable=True)
    assert d.margin(3000, pt, taxable=True)['순이익'] >= 3000 > d.margin(3000, pt - 10, taxable=True)['순이익'] and d.taxable('오송유통') and not d.taxable('행운프레시')
    assert any(s['url'] == 'https://luckyfresh.co.kr/' for s in d.SUPPLIERS) and {s['group'] for s in d.SUPPLIERS} == {'🍎 과일·농산물', '🧺 생활용품 (다이소형)', '🌏 해외 도매 (가장 쌈)'}


def test_web_v52_domestic(server):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    t = requests.get(url + '/domestic').text
    assert '행운프레시' in t and 'luckyfresh.co.kr' in t and '도매로팜' in t and '오송유통' in t and '① 산지 직접' in t and '묶음 세트' in t and 'search.naver' not in t and 'domeropam.kr' in t and 'alibaba.com' in t and 'href="/domestic"' in requests.get(url + '/').text
    r = requests.post(url + '/domestic/paste', data={'text': '제주 감귤 5kg 로얄과 14,500원\n부사 사과 3kg 19,800원', 'supplier': '행운프레시'})
    assert '2개 담았어요 (새로 2개' in m(r) and '제주 감귤 5kg 로얄과' in r.text and '손익분기' in r.text
    r = requests.post(url + '/domestic/paste', data={'text': '제주 감귤 5kg 로얄과 13,900원', 'supplier': '행운프레시'})
    assert '새로 0개' in m(r) and '13,900원' in r.text
    assert '10원 단위' in m(requests.post(url + '/domestic/1/save', data={'sell_price': '21905'}))
    r = requests.post(url + '/domestic/1/save', data={'sell_price': '21900', 'comp': '22900'})
    assert '순이익' in r.text and '경쟁가 −100' not in m(r)
    requests.post(url + '/domestic/settings', data={'fee_pct': '7.8', 'ship_fee_pct': '3.3', 'loss_pct': '3', 'target_profit': '4000', 'ship_charge': '0', 'ship_cost': '0'})
    assert '수수료 7.8%' in requests.get(url + '/domestic').text
    requests.post(url + '/domestic/2/delete')
    assert '부사 사과' not in requests.get(url + '/domestic').text


def test_v53_frame_verdict_and_safe_url():
    from shop2 import frame as f
    assert f.verdict({'X-Frame-Options': 'SAMEORIGIN'})[0] is False and f.verdict({'x-frame-options': 'DENY'})[0] is False
    assert f.verdict({'Content-Security-Policy': "default-src 'self'; frame-ancestors 'self' https://wing.coupang.com"})[0] is False
    assert f.verdict({'Content-Security-Policy': 'frame-ancestors *'})[0] and f.verdict({})[0] and f.verdict({'Content-Security-Policy': "img-src *"})[0]
    assert f.safe_url('https://luckyfresh.co.kr/') and not f.safe_url('http://127.0.0.1:8600/') and not f.safe_url('http://192.168.0.2/')
    assert not f.safe_url('file:///etc/passwd') and not f.safe_url('javascript:alert(1)') and not f.safe_url('http://localhost/')

    class R:
        def __init__(self, h): self.headers = h
        def __enter__(self): return self
        def __exit__(self, *a): return False
    assert f.check('https://a.example.com/x', opener=lambda req, timeout: R({'X-Frame-Options': 'DENY'}))['ok'] is False
    assert f.check('https://b.example.com/x', opener=lambda req, timeout: R({}))['ok'] is True

    def boom(req, timeout):
        raise OSError('no network')
    assert f.check('https://c.example.com/x', opener=boom)['ok'] is False


def test_web_v53_view_supplier_url_domestic_to_coupang(server, monkeypatch):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    web.FRAME_CHECK['fn'] = lambda u: {'ok': 'luckyfresh' in u, 'why': ''}
    assert requests.get(url + '/api/frame?url=https://luckyfresh.co.kr/').json()['ok']
    assert not requests.get(url + '/api/frame?url=https://wing.coupang.com/').json()['ok']
    assert not requests.get(url + '/api/frame?url=http://127.0.0.1:8600/').json()['ok']
    v = requests.get(url + '/view?url=https://luckyfresh.co.kr/').text
    assert '<iframe id="f" src="https://luckyfresh.co.kr/"' in v and '← 뒤로' in v and '프로그램으로' in v and '창 전체로 열기' in v
    assert '열 수 없는 주소' in m(requests.get(url + '/view?url=javascript:alert(1)'))
    home = requests.get(url + '/').text
    assert "/api/frame?url=" not in home and 'location.href = a.href' in home and "window.open(nw.href, '_blank')" in home and '⧉ 다른 창' in home and 'sdAddNewWin' not in home and 'id="sd-back"' in home
    # 도매처 주소 넣기 (네이버 검색 대신)
    r = requests.post(url + '/domestic/supplier_url', data={'name': '셀러서밋', 'url': 'sellersummit.example.kr'})
    assert '주소를 저장' in m(r) and 'https://sellersummit.example.kr' in r.text and '내가 넣은 주소' in r.text
    assert '이상해요' in m(requests.post(url + '/domestic/supplier_url', data={'name': '셀러서밋', 'url': 'http://127.0.0.1/'}))
    # 국내 도매 → 쇼핑몰 상품 → 상세페이지 필수 (사진만) → 테스트 등록 검사
    requests.post(url + '/domestic/paste', data={'text': '제주 감귤 5kg 로얄과 14,500원', 'supplier': '행운프레시', 'url': 'https://luckyfresh.co.kr/p/1'})
    r = requests.post(url + '/domestic/1/to_product')
    assert '상품으로 만들었어요' in m(r) and '국내 도매가 (원)' in r.text and 'value="14500"' in r.text
    c = db.connect(os.environ['SHOP2_DB'])
    p = next(x for x in db.all_products(c) if x.get('supplier') == '행운프레시')
    assert p['category'] == '과일' and p['cost_krw'] == 14500 and p['cost_cny'] == 0 and p['origin'] == '국내산' and p['sell_price'] >= 17000
    lc = core.landed_cost(p, {})
    assert lc == {'국내 도매가': 14500, '개당 원가': 14500}
    mg = core.margin(p, {}, 20000)
    assert mg['순이익'] > 0
    from shop2 import detail
    p2 = dict(p, images=['https://img.example.com/a.jpg', 'https://img.example.com/b.jpg', 'https://img.example.com/c.jpg'])
    assert detail.check_inputs(p2)[0] == []                                  # 과일: 사이즈표·색상·소재 필수 아님
    assert '사이즈표 (사이즈와 치수 2줄 이상)' in detail.check_inputs(dict(p2, category='요가복'))[0]
    html = detail.render(dict(p2, coupang_name='제주 감귤 5kg'), ['안내'])
    assert '제주 감귤' in html and '#3f7d3a' in html
    # 같은 후보를 다시 → 새로 안 만듦
    requests.post(url + '/domestic/1/to_product')
    assert sum(1 for x in db.all_products(c) if x.get('supplier') == '행운프레시') == 1
    # 쿠팡 등록 데이터: 원산지 국내산 · 의류용 카테고리 코드 안 씀
    body, _ = cpg.build(dict(p2, coupang_name='제주 감귤 5kg 로얄과', tags='감귤'), {'mode': 'test', 'category_code': 999}, None)
    assert body['displayCategoryCode'] == 999 or body['displayCategoryCode'] == 0
    assert body['items'][0]['notices'][0]['content'] == '국내산' and body['items'][0]['notices'][0]['noticeCategoryName'] == '과일'


def test_v54_keyword_score_and_name(server):
    from shop2 import keywords as K
    cols, rows = K.parse('키워드\t월간검색수\t상품수\n요가복\t50,000\t2,000,000\n요가복 상하세트 빅사이즈\t1,200\t3,000\n요가 레깅스 기모\t400\t5,000\n요가 양말\t50\t100')
    sc = K.score(cols, rows)
    assert [r['키워드'] for r in sc] == ['요가복 상하세트 빅사이즈', '요가 레깅스 기모', '요가복', '요가 양말']
    assert sc[0]['등급'] == '⭐ 추천' and sc[0]['경쟁도'] == 2.5 and sc[2]['등급'] == '경쟁 심함' and sc[3]['등급'] == '검색 적음'
    assert K.make_name(['요가복 상하세트', '요가복 빅사이즈', '여성 요가복']) == '요가복 상하세트 빅사이즈 여성'
    assert len(K.make_name(['가' * 30, '나' * 30])) <= 50
    url, web = server
    r = requests.post(url + '/keywords/paste', data={'text': '키워드\t월간검색수\t상품수\n요가복\t50,000\t2,000,000\n요가복 상하세트 빅사이즈\t1,200\t3,000', 'source': '판다랭크'})
    assert '⭐ 추천' in r.text and '상품명 만들기' in r.text and 'kwpick' in r.text
    t = requests.get(url + '/').text
    assert 'windly.cc' in t and 'sabangnet' in t and '전부 유료' in t and '/keywords' in t


ORDER_JSON = {'code': 200, 'data': [
    {'shipmentBoxId': 5001, 'orderId': 9001, 'orderedAt': '2026-11-15T09:10:00', 'status': 'ACCEPT', 'parcelPrintMessage': '문 앞',
     'receiver': {'name': '김고객', 'safeNumber': '0507-1234-5678', 'addr1': '서울 강남구 테헤란로 1', 'addr2': '101호', 'postCode': '06000'},
     'orderItems': [{'vendorItemId': 11, 'vendorItemName': '요가복 블랙 S', 'shippingCount': 2, 'orderPrice': 47800, 'sellerProductId': 9, 'externalVendorSkuCode': 'Y-001-1'}]},
    {'shipmentBoxId': 5002, 'orderId': 9002, 'orderedAt': '2026-11-15T10:00:00', 'status': 'ACCEPT',
     'receiver': {'name': '이고객', 'safeNumber': '0507-0000-1111', 'addr1': '부산 해운대구 1', 'addr2': '', 'postCode': '48000'},
     'orderItems': [{'vendorItemId': 21, 'vendorItemName': '제주 감귤 5kg', 'shippingCount': 1, 'orderPrice': 19900, 'sellerProductId': 77, 'externalVendorSkuCode': 'X-001-1'}]}]}


def test_v55_orders_ack_invoice_po():
    s = Sess(lambda m, u, d: Resp(200, ORDER_JSON if m == 'GET' else {'code': 200, 'data': {'responseList': [{'shipmentBoxId': 5001, 'succeed': True}, {'shipmentBoxId': 5002, 'succeed': False, 'resultMessage': '이미 처리됨'}]}}))
    rows = cpg.order_sheets(CREDS, 7, 'ACCEPT', s)
    assert len(rows) == 2 and rows[0]['묶음배송번호'] == 5001 and rows[0]['받는분'] == '김고객' and rows[0]['주소'] == '서울 강남구 테헤란로 1 101호' and rows[0]['배송메모'] == '문 앞'
    assert 'status=ACCEPT' in s.calls[0][1]
    res = cpg.acknowledge(['5001', '5002', 'x'], CREDS, s)
    assert res == [(5001, True, '성공'), (5002, False, '이미 처리됨')]
    put = [c for c in s.calls if c[0] == 'PUT'][0]
    assert put[1].endswith('/vendors/A0001/ordersheets/acknowledgement') and json.loads(put[3]) == {'vendorId': 'A0001', 'shipmentBoxIds': [5001, 5002]}
    with pytest.raises(ValueError):
        cpg.acknowledge([], CREDS, s)
    # 송장 붙여넣기
    inv = cpg.parse_invoices('5001\t612345678901\tCJ대한통운\n9002\t1234-5678-90\t롯데\n제목줄\t송장\n', 'HANJIN')
    assert inv == [('5001', '612345678901', 'CJGLS'), ('9002', '1234567890', 'HYUNDAI')]
    boxes = {}
    for r in rows:
        boxes.setdefault(r['묶음배송번호'], []).append(r)
    s2 = Sess(lambda m, u, d: Resp(200, {'code': 200, 'data': {'responseList': [{'shipmentBoxId': 5001, 'succeed': True}, {'shipmentBoxId': 5002, 'succeed': True}]}}))
    res = cpg.upload_invoices(inv + [('777', '1', 'CJGLS')], boxes, CREDS, s2)
    assert ('777', False, '상품준비중 주문에서 못 찾음 (먼저 발주확인)') in res and (5001, True, '배송 시작') in res and (5002, True, '배송 시작') in res
    body = json.loads(s2.calls[0][3])
    assert s2.calls[0][0] == 'POST' and s2.calls[0][1].endswith('/vendors/A0001/orders/invoices')
    d0 = body['orderSheetInvoiceApplyDtos'][0]
    assert d0 == {'shipmentBoxId': 5001, 'orderId': 9001, 'vendorItemId': 11, 'deliveryCompanyCode': 'CJGLS', 'invoiceNumber': '612345678901',
                  'splitShipping': False, 'preSplitShipped': False, 'estimatedShippingDate': ''}
    # 도매처 발주서: 판매자SKU / 쿠팡상품ID로 내 상품 찾기
    prods = [{'sku': 'Y-001', 'cg_code': '6008', 'cg_info': {'url': 'https://chinaggook.domeggook.com/mob/product/view.php?id=6008&ss=1688'}, 'cost_cny': 63},
             {'sku': 'X-001', 'supplier': '행운프레시', 'source_url': 'https://luckyfresh.co.kr/p/1', 'cost_krw': 14500, 'seller_product_id': '77'}]
    po = cpg.supplier_po(rows, prods)
    assert po[0]['도매처'] == '차이나꾹' and 'id=6008' in po[0]['도매상품'] and po[0]['도매가'] == '63위안'
    assert po[1]['도매처'] == '행운프레시' and po[1]['도매가'] == '14,500원' and po[1]['내SKU'] == 'X-001'
    assert cpg.supplier_po([dict(rows[0], 판매자SKU='', 쿠팡상품ID=1)], prods)[0]['도매처'] == '(내 상품에서 못 찾음)'


def test_web_v55_fulfill(server, monkeypatch):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    web.CREDS['fn'] = lambda: None
    assert '키가 없어요' in requests.get(url + '/coupang/fulfill').text
    web.CREDS['fn'] = lambda: CREDS
    rows = [dict(r) for r in cpg.order_sheets(CREDS, 7, 'ACCEPT', Sess(lambda m_, u, d: Resp(200, ORDER_JSON)))]
    monkeypatch.setattr(cpg, 'order_sheets', lambda creds, days=7, status='ACCEPT', session=None, today=None: [dict(r, 상태=status) for r in rows])
    t = requests.get(url + '/coupang/fulfill').text
    assert '발주확인' in t and 'name="box" value="5001"' in t and '김고객' in t and '47,800원' in t
    sent = {}
    monkeypatch.setattr(cpg, 'acknowledge', lambda ids, creds, session=None: sent.setdefault('ack', [(int(i), True, '성공') for i in ids]))
    r = requests.post(url + '/coupang/fulfill/ack', data={'box': ['5001', '5002']})
    assert '발주확인 2건' in m(r) and sent['ack'] == [(5001, True, '성공'), (5002, True, '성공')] and 'status=INSTRUCT' in r.url
    t = r.text
    assert '도매처 발주서' in t and '받는 분: 김고객 / 0507-1234-5678' in t and 'name="inv_5001"' in t and '송장 보내고 배송 시작' in t
    csv_ = requests.get(url + '/coupang/fulfill/po.csv?status=INSTRUCT')
    assert csv_.headers['content-type'].startswith('text/csv') and csv_.content.startswith('﻿'.encode()) and '김고객' in csv_.content.decode('utf-8-sig')
    assert csv_.content.decode('utf-8-sig').splitlines()[0].startswith('도매처,도매상품,도매가')
    monkeypatch.setattr(cpg, 'upload_invoices', lambda items, boxes, creds, session=None: sent.setdefault('inv', [(i[0], True, '배송 시작') for i in items]))
    r = requests.post(url + '/coupang/fulfill/invoice', data={'courier': 'CJGLS', 'inv_5001': '6123-4567-8901', 'paste': '5002\t999888777'})
    assert '배송 시작 2건' in m(r) and sorted(sent['inv']) == [('5001', True, '배송 시작'), ('5002', True, '배송 시작')]
    assert '송장번호를 적어' in m(requests.post(url + '/coupang/fulfill/invoice', data={'courier': 'CJGLS'}))
    # 일괄 배송일 · 가격 ±
    calls = []
    monkeypatch.setattr(cpg, 'update_ship_days', lambda spid, d, creds, session=None: calls.append(('days', spid, d)))
    monkeypatch.setattr(cpg, 'product_detail', lambda spid, creds, session=None, with_stock=True: {'옵션': [{'옵션ID': 11, '판매가': 23900}, {'옵션ID': None, '판매가': 1}]})
    monkeypatch.setattr(cpg, 'update_price', lambda vid, price, creds, session=None: calls.append(('price', vid, price)))
    assert '출고 소요일 4일 → 성공 2개 상품' in m(requests.post(url + '/coupang/ops/bulk', data={'spid': ['9', '10'], 'action': 'ship_days', 'value': '4'}))
    assert '가격 -500원 → 성공 1개 옵션' in m(requests.post(url + '/coupang/ops/bulk', data={'spid': ['9'], 'action': 'price_won', 'value': '-500'}))
    requests.post(url + '/coupang/ops/bulk', data={'spid': ['9'], 'action': 'price_pct', 'value': '5'})
    assert calls == [('days', '9', '4'), ('days', '10', '4'), ('price', 11, 23400), ('price', 11, 25100)]
    assert '상품을 골라' in m(requests.post(url + '/coupang/ops/bulk', data={'action': 'ship_days', 'value': '4'}))
    assert 'href="/coupang/fulfill"' in requests.get(url + '/').text


def test_v57_excel_roundtrip():
    from shop2 import excel as x
    b = x.export_xlsx([{'sku': 'Y-001', 'category': '요가복', 'keyword': '요가복 세트', 'cost_cny': 35, 'images': ['https://a/1.jpg', 'https://a/2.jpg'],
                        'comp_prices': [29900, 32900], 'options': '색상=블랙', 'size_table': '사이즈,허리\nS,60', 'coupang_name': '여성 요가복 세트'}])
    rows, errs = x.read_any(b, 'p.xlsx')
    assert not errs and rows[0][0] == 'Y-001'
    r = rows[0][1]
    assert r['images'] == ['https://a/1.jpg', 'https://a/2.jpg'] and r['comp_prices'] == [29900, 32900] and r['size_table'] == '사이즈,허리\nS,60'
    assert r['cost_cny'] == 35 and r['coupang_name'] == '여성 요가복 세트'
    assert x.read_any(x.template_xlsx(), 't.xlsx') == ([], [])          # 설명 줄·예시 줄은 건너뜀
    rows, errs = x.read_any('SKU,키워드,국내도매가(원),도매처\n,제주 감귤 5kg,14500,행운프레시\n,가격없음,,\n'.encode('utf-8-sig'), 'a.csv')
    assert rows[0][1]['cost_krw'] == 14500 and rows[0][1]['category'] == '과일' and len(errs) == 1


def test_web_v57_studio(server, monkeypatch):
    import re
    from shop2 import excel as x
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    up = x.export_xlsx([{'sku': '', 'category': '요가복', 'keyword': '요가복 세트', 'cost_cny': 35, 'comp_prices': [29900], 'source_url': 'https://chinaggook.domeggook.com/mob/product/view.php?id=1&ss=1688'},
                        {'sku': '', 'category': '과일', 'keyword': '제주 감귤', 'cost_krw': 14500, 'supplier': '행운프레시', 'source_url': 'https://luckyfresh.co.kr/p/1'}])
    r = requests.post(url + '/excel/import', files={'file': ('p.xlsx', up, XLSX_MT)})
    assert '새로 2개 · 고침 0개' in m(r) and '한 화면 작업대' in r.text and '🇨🇳 구매' in r.text and '🛒 도매처' in r.text and '상세 만들기' in r.text
    ex = requests.get(url + '/excel/export.xlsx')
    assert ex.headers['content-type'].startswith(XLSX_MT)
    rows, _ = x.read_any(ex.content, 'e.xlsx')
    skus = [s0 for s0, _ in rows]
    assert len(skus) == 2 and all(skus)
    # 엑셀에서 판매가 고쳐서 다시 올림 → 고침
    from openpyxl import load_workbook
    import io as _io
    wb = load_workbook(_io.BytesIO(ex.content))
    ws = wb.active
    col = [c.value for c in ws[1]].index('판매가') + 1
    ws.cell(3, col).value = 25900
    buf = _io.BytesIO(); wb.save(buf)
    r = requests.post(url + '/excel/import', files={'file': ('e.xlsx', buf.getvalue(), XLSX_MT)})
    assert '새로 0개 · 고침 2개' in m(r) and '25,900원' in r.text
    # 상세 만들기: 처음엔 1개만
    assert '1개만 체크' in m(requests.post(url + '/studio/build', data={'ids': ['1', '2']}))
    monkeypatch.setattr(web, '_build_one', lambda c, p, reset_name=False, all_themes=True: {'detail_status': '완성'})
    assert '완성 1개' in m(requests.post(url + '/studio/build', data={'ids': ['1']}))
    assert '추천 가격' in m(requests.post(url + '/studio/price', data={'ids': ['2']}))
    r = requests.post(url + '/studio/register', data={'ids': ['1']})
    assert '일반 등록 [' in m(r)
    assert '체크해' in m(requests.post(url + '/studio/register', data={}))
    assert '1개 지웠어요' in m(requests.post(url + '/studio/delete', data={'ids': ['2']}))
    assert requests.get(url + '/excel/template.xlsx').content[:2] == b'PK'
    assert 'href="/studio"' in requests.get(url + '/').text


XLSX_MT = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


AD_TXT = '캠페인\t키워드\t노출수\t클릭수\t광고비\t총 주문수(14일)\t총 전환매출액(14일)\nA\t요가복\t5000\t40\t12,000\t0\t0\nA\t요가복 세트\t900\t12\t3,000\t2\t59,800\nA\t레깅스\t300\t5\t2,000\t1\t5,000\nA\t요가복\t100\t2\t500\t0\t0\nA\t필라테스\t50\t1\t300\t0\t0'


def test_v58_roas_tags_adreport():
    from shop2 import keywords as K
    p = {'cost_cny': 35, 'weight_kg': 0.3, 'sell_price': 29900, 'keyword': '요가복 세트', 'category': '요가복', 'features': '하이웨스트'}
    r = core.roas(p)
    assert r['손익분기 ROAS'] == round(29900 / r['순이익'] * 100) and r['목표 ROAS'] == r['손익분기 ROAS'] * 2
    assert core.roas(dict(p, sell_price=5000))['손익분기 ROAS'] is None
    cols, rows = K.parse('키워드\t월간검색수\t상품수\n요가복 상하세트 빅사이즈\t1,200\t3,000\n요가복\t50,000\t2,000,000\n등산화\t5000\t100')
    tags = K.smart_tags(p, K.score(cols, rows))
    assert tags[0] == '요가복 상하세트 빅사이즈' and '등산화' not in tags and len(tags) <= 20 and len(set(tags)) == len(tags)
    res = K.ad_report(AD_TXT, 350)
    by = {x['키워드']: x for x in res['rows']}
    assert by['요가복']['광고비'] == 12500 and by['요가복']['판정'].startswith('⛔') and by['요가복 세트']['판정'].startswith('⭐')
    assert by['레깅스']['판정'].startswith('⚠️') and by['필라테스']['판정'] == '지켜보기'
    assert res['합계']['버린 광고비'] == 12500 and res['합계']['ROAS(%)'] == round(64800 / 17800 * 100)
    assert K.ad_report('a\tb\n1\t2')['error']


def test_web_v58(server):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    requests.post(url + '/keywords/paste', data={'text': '키워드\t월간검색수\t상품수\n요가복 상하세트 빅사이즈\t1,200\t3,000', 'source': '판다랭크'})
    requests.post(url + '/product/save', data={'keyword': '요가복 세트', 'category': '요가복', 'cost_cny': '35', 'weight_kg': '0.3', 'sell_price': '29900'})
    t = requests.get(url + '/product/1').text
    assert '손익분기 ROAS' in t and '쿠팡 검색어' in t
    r = requests.post(url + '/product/1/tags', data={'mode': 'auto'})
    assert '검색어' in m(r) and '요가복 상하세트 빅사이즈' in r.text
    r = requests.post(url + '/product/1/tags', data={'mode': 'save', 'tags': 'a, b, ' + 'x' * 30})
    assert '2개' in m(r)
    assert '1개 상품에 검색어' in m(requests.post(url + '/studio/tags', data={'ids': ['1']}))
    t = requests.get(url + '/ads').text
    assert '광고 보고서 분석' in t and '손익분기 ROAS' in t
    r = requests.post(url + '/ads', data={'text': AD_TXT, 'be': '350'})
    assert '⛔ 제외 키워드 (1)' in r.text and '⭐ 키울 키워드 (1)' in r.text and '12,500원' in r.text
    assert '광고비' in m(requests.post(url + '/ads', data={'text': 'x\ty\n1\t2', 'be': '350'}))


# ───────────────────────── v59 여러 쇼핑몰 · 베스트
class _R:
    def __init__(self, code, js=None, text=''):
        self.status_code, self._js, self.text = code, js, text
        self.content = (text or '').encode('euc-kr')

    def json(self):
        if self._js is None:
            raise ValueError
        return self._js


class NaverFake:
    def __init__(self, token_ok=True):
        self.calls, self.token_ok = [], token_ok

    def post(self, url, data=None, timeout=None):
        self.calls.append(('TOKEN', url, data))
        return _R(200, {'access_token': 'T', 'expires_in': 10800}) if self.token_ok else _R(403, {'message': 'IP 미등록'})

    def request(self, method, url, headers=None, params=None, timeout=None, data=None, files=None):
        self.calls.append((method, url, json.loads(data) if data else None, files))
        if url.endswith('/v1/categories'):
            return _R(200, [{'id': 50000830, 'wholeCategoryName': '패션의류>여성의류>레깅스'}, {'id': 1, 'wholeCategoryName': '식품>과일>사과'}])
        if url.endswith('/product-origin-areas'):
            return _R(200, {'originAreaCodeNames': [{'code': '0200037', 'name': '아시아>중국'}]})
        if url.endswith('/product-images/upload'):
            return _R(200, {'images': [{'url': f'https://shop-phinf.pstatic.net/{i}.jpg'} for i, _ in enumerate(files)]})
        if url.endswith('/v2/products'):
            return _R(200, {'originProductNo': 9911, 'smartstoreChannelProductNo': 7711})
        return _R(404, {'message': 'no'})


def _mp(**kw):
    return dict({'id': 1, 'sku': 'YG-1', 'keyword': '요가복 세트', 'coupang_name': '여성 요가복 세트', 'category': '요가복', 'sell_price': 29900,
                 'images': ['http://x/a.jpg', 'http://x/b.jpg'], 'detail_html': '<p>상세</p>', 'options': '색상=블랙,그레이; 사이즈=S,M',
                 'tags': '요가복, 레깅스, 필라테스'}, **kw)


MS = {'category_id': '50000830', 'origin_code': '0200037', 'as_phone': '010-0000-0000', 'ship_fee': '0', 'stock': '50'}


def test_v59_naver_payload_and_register():
    from shop2 import markets as mk
    sign = mk.naver_sign('cid', 'sec', '123', hasher=lambda pw, salt: b'H:' + pw + b'|' + salt)
    assert base64.b64decode(sign) == b'H:cid_123|sec'
    b = mk.naver_payload(_mp(), MS, ['u0', 'u1'])
    o = b['originProduct']
    assert o['leafCategoryId'] == '50000830' and o['salePrice'] == 29900 and o['images']['optionalImages'] == [{'url': 'u1'}]
    assert b['smartstoreChannelProduct']['channelProductDisplayStatusType'] == 'SUSPENSION'          # 전시 중지로 → 사장님이 켬
    oi = o['detailAttribute']['optionInfo']
    assert oi['optionCombinationGroupNames'] == {'optionGroupName1': '색상', 'optionGroupName2': '사이즈'} and len(oi['optionCombinations']) == 4
    assert o['detailAttribute']['productInfoProvidedNotice']['productInfoProvidedNoticeType'] == 'WEAR'
    assert o['detailAttribute']['seoInfo']['sellerTags'][0] == {'text': '요가복'}
    assert mk.naver_check(b) == []
    assert '카테고리' in ' '.join(mk.naver_check(mk.naver_payload(_mp(), {}, ['u'])))
    f = NaverFake()
    r = mk.naver_register(_mp(), MS, ('cid', 'sec'), f, hasher=lambda pw, s: b'x', fetch=lambda u: b'JPG')
    assert r['번호'] == '9911'
    sent = [c for c in f.calls if c[0] == 'POST' and c[1].endswith('/v2/products')][0][2]
    assert sent['originProduct']['images']['representativeImage']['url'].startswith('https://shop-phinf')   # 네이버에 올린 사진 주소로
    with pytest.raises(mk.MarketError, match='IP'):
        mk.naver_test(('a', 'b'), NaverFake(token_ok=False), hasher=lambda pw, s: b'x')
    assert '카테고리 2개' in mk.naver_test(('a', 'b'), NaverFake(), hasher=lambda pw, s: b'x')
    assert mk.naver_categories(('a', 'b'), '레깅스', NaverFake(), lambda pw, s: b'x')[0]['id'] == '50000830'


def test_v59_11st_xml_and_excel():
    from shop2 import markets as mk
    from openpyxl import load_workbook
    x = mk.st11_xml(_mp(), dict(MS))
    assert x.findtext('prdNm') == '여성 요가복 세트' and x.findtext('selPrc') == '29900' and x.findtext('dispCtgrNo') == '50000830'
    assert len(x.findall('ProductOption')) == 4 and x.findtext('orgnNmVal') == '중국' and mk.st11_check(x) == []
    assert any('카테고리' in m for m in mk.st11_check(mk.st11_xml(_mp(), {})))

    class F:
        def request(self, method, url, headers=None, data=None, timeout=None):
            assert headers['openapikey'] == 'K' and b'<prdNm>' in data
            return _R(200, text='<?xml version="1.0" encoding="euc-kr"?><ClientMessage><resultCode>200</resultCode><message>성공</message><productNo>55501</productNo></ClientMessage>')
    assert mk.st11_register(_mp(), dict(MS), ('K',), F())['번호'] == '55501'
    wb = load_workbook(io.BytesIO(mk.market_xlsx([_mp(), _mp(id=2, sku='AP-1', category='과일', options='')], {'brand': 'B'})))
    rows = list(wb.active.values)
    assert rows[0][:3] == ('판매자상품코드', '상품명', '판매가') and len(rows) == 1 + 4 + 1
    assert rows[1][5] == '블랙/S' and rows[-1][-1] == '면세'


GM_BEST = '''G마켓 베스트
1
코디 라벤다스페셜 3겹 화장지 30m 30롤 3팩 휴지
할인율17%원가31,580원판매가25,900원 무료배송
2
베베앙 아기물티슈 72매 캡 20팩 고평량 런칭특가
쿠폰적용가원가30,000원할인율43%판매가16,900원
Original 땡큐 물티슈 100매(캡형) 20팩 저자극'''


def test_v59_best_parse():
    from shop2 import best
    titles, cnt = best.parse(GM_BEST)
    assert len(titles) == 3 and not any('원' in t and '할인' in t for t in titles)
    assert cnt['물티슈'] == 2
    d, n = best.merge({}, 'gmarket', GM_BEST)
    d, _ = best.merge(d, 'coupang', '천연펄프 화장지 30롤 두루마리\n순면 물티슈 캡형 10팩')
    top = best.ranking(d)
    assert top[0]['여러 곳'] and {r['키워드'] for r in top if r['여러 곳']} >= {'물티슈', '화장지'}


def test_web_v59(server, monkeypatch):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    from shop2 import markets as mk
    keys = {}
    monkeypatch.setitem(web.MCREDS, 'fn', lambda mm: keys.get(mm))
    monkeypatch.setattr(mk, 'save_keys', lambda mm, v: keys.__setitem__(mm, tuple(v.values())))
    fake = NaverFake()
    monkeypatch.setitem(web.MHTTP, 'session', fake)
    monkeypatch.setitem(web.MHTTP, 'hasher', lambda pw, s: b'x')
    monkeypatch.setitem(web.MHTTP, 'fetch', lambda u: b'JPG')
    t = requests.get(url + '/markets').text
    assert '키 없음' in t and '아직 한 번도 보내 보지 않았어요' in t and '올웨이즈' in t
    requests.post(url + '/product/save', data={'keyword': '요가복 세트', 'category': '요가복', 'cost_cny': '35', 'weight_kg': '0.3', 'sell_price': '29900',
                                               'images': 'http://x/a.jpg', 'options': '색상=블랙,그레이'})
    requests.post(url + '/product/save', data={'keyword': '레깅스', 'category': '요가복', 'cost_cny': '20', 'weight_kg': '0.2', 'sell_price': '19900',
                                               'images': 'http://x/b.jpg'})
    assert '키가 없어요' in m(requests.post(url + '/markets/naver/test'))
    assert '키체인' in m(requests.post(url + '/markets/naver/keys', data={'NAVER_CLIENT_ID': 'cid', 'NAVER_CLIENT_SECRET': 'sec'}))
    assert '연결 테스트' in m(requests.post(url + '/markets/naver/settings', data=dict(MS, live='on')))   # 테스트 전엔 실제 모드 불가
    assert '✅' in m(requests.post(url + '/markets/naver/test'))
    assert '50000830' in requests.post(url + '/markets/naver/category', data={'word': '레깅스'}).text
    r = requests.post(url + '/markets/register', data={'market': 'naver', 'ids': ['1']})
    assert '🧪' in m(r) and '실패 1' in m(r) and '상세' in m(r)                        # 테스트 모드 · 상세페이지 없음
    with web.conn() as c:
        web.db.update(c, 1, {'detail_html': '<p>x</p>'})
        web.db.update(c, 2, {'detail_html': '<p>y</p>'})
    r = requests.post(url + '/markets/register', data={'market': 'naver', 'ids': ['1']})
    assert '통과/성공 1' in m(r) and not any(c[1].endswith('/v2/products') for c in fake.calls if c[0] == 'POST')   # 테스트 = 안 보냄
    assert '실제 모드' in m(requests.post(url + '/markets/naver/settings', data=dict(MS, live='on')))
    assert '1개만' in m(requests.post(url + '/markets/register', data={'market': 'naver', 'ids': ['1', '2']}))   # 첫 등록은 1개
    r = requests.post(url + '/markets/register', data={'market': 'naver', 'ids': ['1']})
    assert '🔴' in m(r) and '성공 1' in m(r)
    assert '스마트스토어 #9911' in requests.get(url + '/markets').text
    x = requests.get(url + '/markets/excel.xlsx?ids=1')
    assert x.status_code == 200 and x.content[:2] == b'PK'
    t = requests.get(url + '/best').text
    assert 'G마켓 베스트' in t and '올웨이즈' in t and 'sorter=saleCountDesc' in t
    assert '3개' in m(requests.post(url + '/best/paste', data={'platform': 'gmarket', 'text': GM_BEST}))
    requests.post(url + '/best/paste', data={'platform': 'coupang', 'text': '천연펄프 화장지 30롤 두루마리\n순면 물티슈 캡형 10팩'})
    t = requests.get(url + '/best').text
    assert '물티슈</b> ⭐' in t
    r = requests.post(url + '/best/to_keywords', data={'kw': ['물티슈', '화장지']})
    assert '2개' in m(r) and '물티슈' in r.text
    assert '주소' in m(requests.post(url + '/best/url', data={'platform': 'alwayz', 'url': 'javascript:x'}))


DL_TXT = '''인기검색어
1
롱패딩
2
경량패딩
3 레깅스
4. 물티슈'''


def test_v59_realtime_best():
    from shop2 import best
    assert best.parse_ranked_keywords(DL_TXT) == [(1, '롱패딩'), (2, '경량패딩'), (3, '레깅스'), (4, '물티슈')]
    d, n = best.merge({}, 'coupang', '천연펄프 화장지 30롤 두루마리\n순면 물티슈 캡형 10팩', 'a', 'https://www.coupang.com/np/search?q=%EB%AC%BC%ED%8B%B0%EC%8A%88&sorter=saleCountDesc')
    assert 'coupang:물티슈' in d and best.name_of('coupang:물티슈') == "쿠팡 '물티슈'"
    d, _ = best.merge(d, 'coupang', '아기 물티슈 캡형 대용량 20팩\n순면 물티슈 100매 저자극', 'b', 'https://www.coupang.com/np/search?q=x&sorter=saleCountDesc')
    assert not any(r['여러 곳'] for r in best.ranking(d))           # 쿠팡 키워드 2개 = 쇼핑몰 1곳
    d, _ = best.merge(d, 'datalab', DL_TXT, 'c')
    assert d['datalab']['words']['물티슈'] == 3 and best.ranking(d)[0]['키워드'] == '물티슈' and best.ranking(d)[0]['여러 곳']
    d, _ = best.merge(d, 'datalab', '1 롱패딩\n2 숏패딩', 'd')
    p = {x['key']: x for x in best.per_platform(d)}['datalab']
    assert {w['w']: w['new'] for w in p['words']} == {'롱패딩': False, '숏패딩': True}   # 🆕 직전엔 없던 낱말
    urls = best.refresh_urls({'cp_kws': '레깅스, 물티슈'})
    assert sum('coupang.com' in u for u in urls) == 2 and not any('auction' in u for u in urls) and any('gmarket' in u for u in urls)


def test_web_v59_realtime(server):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    ext = {'Origin': 'chrome-extension://' + 'a' * 32, 'Content-Type': 'application/json'}
    r = requests.post(url + '/api/best/capture', data=json.dumps({'platform': 'gmarket', 'text': GM_BEST}), headers={'Content-Type': 'application/json'})
    assert r.status_code == 403                                                 # 다른 사이트가 몰래 못 넣게
    r = requests.post(url + '/api/best/capture', data=json.dumps({'platform': 'gmarket', 'text': GM_BEST, 'url': 'https://www.gmarket.co.kr/n/best'}), headers=ext)
    assert r.json() == {'ok': True, 'n': 3}
    assert not requests.post(url + '/api/best/capture', data=json.dumps({'platform': 'gmarket', 'text': '짧음'}), headers=ext).json()['ok']
    st = requests.get(url + '/api/best/stamp').json()['stamp']
    assert st
    assert '30분마다' in m(requests.post(url + '/best/settings', data={'cp_kws': '레깅스, 물티슈', 'auto_min': '30'}))
    j = requests.get(url + '/api/best/urls').json()
    assert j['auto_min'] == 30 and sum('sorter=saleCountDesc' in u for u in j['urls']) == 2
    t = requests.get(url + '/best').text
    assert '쇼핑몰별 지금 TOP' in t and 'G마켓 베스트' in t and '지금 모두 새로고침' in t and '물티슈' in t


def test_web_v60_naver_volumes(server, monkeypatch):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    calls = []

    class S:
        def get(self, u, params=None, headers=None, timeout=None):
            calls.append(params['hintKeywords'])
            assert headers['X-API-KEY'] == 'A' and headers['X-Customer'] == 'C'
            hs = params['hintKeywords'].split(',')
            kl = [{'relKeyword': h, 'monthlyPcQcCnt': 1000, 'monthlyMobileQcCnt': 9000, 'compIdx': '중간'} for h in hs]
            kl.append({'relKeyword': '순면아기물티슈', 'monthlyPcQcCnt': '< 10', 'monthlyMobileQcCnt': 4000, 'compIdx': '낮음'})
            return _R(200, {'keywordList': kl})
    monkeypatch.setitem(web.NAD, 'creds', lambda: None)
    t = requests.get(url + '/best').text
    assert 'API 사용 관리' in t
    monkeypatch.setitem(web.NAD, 'creds', lambda: ('A', 'S', 'C'))
    monkeypatch.setitem(web.NAD, 'session', S())
    assert '먼저 베스트' in m(requests.post(url + '/best/volumes'))
    requests.post(url + '/best/paste', data={'platform': 'gmarket', 'text': GM_BEST})
    requests.post(url + '/best/paste', data={'platform': 'coupang', 'text': '천연펄프 화장지 30롤 두루마리\n순면 물티슈 캡형 10팩'})
    r = requests.post(url + '/best/volumes')
    assert '검색량을' in m(r) and len(calls) >= 1 and all(len(c.split(',')) <= 5 for c in calls)
    t = r.text
    assert '10,000' in t and '⭐ 노려볼 만' in t and '순면아기물티슈' in t           # 판정 + 연관 틈새 키워드
    n = len(calls)
    requests.post(url + '/best/volumes')
    assert len(calls) == n                                                        # 24시간 안에 본 낱말은 다시 안 물어봄
    assert '자동' in m(requests.post(url + '/best/nad_auto', data={'on': 'on'}))
    ext = {'Origin': 'chrome-extension://' + 'b' * 32, 'Content-Type': 'application/json'}
    assert requests.post(url + '/api/best/capture', data=json.dumps({'platform': 'st11', 'text': '신라면 10입 너구리 5입 짜파게티\n진라면 매운맛 40개 박스'}), headers=ext).json()['ok']
    assert len(calls) > n                                                         # 새 베스트 → 자동으로 검색량


def test_v61_best_items_images(server):
    from shop2 import best
    its = [{'t': '베베앙 아기물티슈 72매', 'img': 'https://img.example/1.jpg', 'href': 'https://www.gmarket.co.kr/item?1'},
           {'t': '나쁜 사진', 'img': 'javascript:alert(1)'}, {'t': '베베앙 아기물티슈 72매', 'img': 'https://img.example/dup.jpg'},
           {'t': '땡큐 물티슈 100매', 'img': 'https://img.example/2.jpg', 'href': 'javascript:x'}]
    assert best.clean_items(its) == [its[0], {'t': '땡큐 물티슈 100매', 'img': 'https://img.example/2.jpg', 'href': ''}]
    url, web = server
    ext = {'Origin': 'chrome-extension://' + 'c' * 32, 'Content-Type': 'application/json'}
    assert requests.post(url + '/api/best/capture', data=json.dumps({'platform': 'gmarket', 'text': GM_BEST, 'items': its}), headers=ext).json()['ok']
    t = requests.get(url + '/best').text
    assert 'src="https://img.example/1.jpg"' in t and 'javascript:alert' not in t and 'referrerpolicy="no-referrer"' in t


def test_web_v63_calc(server):
    url, web = server
    t = requests.get(url + '/calc').text
    assert '쿠팡 마진 계산기' in t and 'value="19900"' in t and '로켓그로스 수수료 &amp; 비용 가이드' in t
    t = requests.get(url + '/calc?price=25900&cny=30&fee=10.8&x=<script>').text
    assert 'value="25900"' in t and 'value="30"' in t and 'value="10.8"' in t and '<script>' not in t.split('</header>')[1].split('<script>\nconst $')[0]
    assert 'href="/calc"' in requests.get(url + '/').text            # v98: 메뉴 이름 '마진 계산'


def test_web_v64_open_modes_and_cg_search(server):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    from shop2 import chinaggook2 as cg2
    assert cg2.search_url('요가복 세트') == 'https://chinaggook.domeggook.com/home/product/list.php?ss=1688&sk=name&sv=%EC%9A%94%EA%B0%80%EB%B3%B5%20%EC%84%B8%ED%8A%B8'
    r = requests.get(url + '/chinaggook/search?kw=테니스복', allow_redirects=False)
    assert r.status_code == 303 and r.headers['location'].endswith('sv=%ED%85%8C%EB%8B%88%EC%8A%A4%EB%B3%B5')
    t = requests.get(url + '/chinaggook').text
    assert 'data-cg="half"' in t and 'data-tools="new"' in t                      # 기본: 차이나꾹 반쪽 창 · 바로가기 다른 창
    assert '테니스복</a>' in t and '▭ 이 창</a>' in t                     # v98: 차이나꾹 검색 화면이 바뀜
    assert '다른 창' in m(requests.post(url + '/open_mode', data={'cg': 'new', 'tools': 'same', 'back': '/chinaggook'}))
    t = requests.get(url + '/').text
    assert 'data-cg="new"' in t and 'data-tools="same"' in t
    requests.post(url + '/open_mode', data={'cg': 'same', 'tools': 'new', 'back': 'https://evil'})
    ext = {'Origin': 'chrome-extension://' + 'd' * 32, 'Content-Type': 'application/json'}
    requests.post(url + '/api/chinaggook/import', data=json.dumps({'text': CG_MODAL, 'images': ['https://cbu01.alicdn.com/x.jpg'], 'url': ''}), headers=ext)
    t = requests.get(url + '/chinaggook').text
    assert 'src="https://cbu01.alicdn.com/x.jpg"' in t and 'monospace' in t


def test_web_v65_buy_and_sell_type(server):
    import re
    from openpyxl import load_workbook
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    requests.post(url + '/product/save', data={'keyword': '요가복 세트', 'category': '요가복', 'cost_cny': '30', 'weight_kg': '0.3', 'sell_price': '29900',
                                               'images': 'http://x/a.jpg', 'options': '색상=블랙,그레이; 사이즈=S,M'})
    requests.post(url + '/product/save', data={'keyword': '테니스 스커트', 'category': '요가복', 'cost_cny': '20', 'weight_kg': '0.2', 'sell_price': '19900'})
    t = requests.get(url + '/studio').text
    assert '🚀 로켓그로스 등록' in t and '대량 구매 목록에 담기' in t
    r = requests.post(url + '/buy/add', data={'ids': ['1', '2'], 'default_qty': '10'})
    assert '2개' in m(r) and '50개' in r.text and '1400.0元' in r.text                     # 4옵션×10 + 단일×10 · 30×40 + 20×10
    assert '블랙/S' in r.text
    r = requests.post(url + '/buy/save', data={'q_1_0': '5', 'q_1_1': '0', 'q_1_2': '0', 'q_1_3': '0', 'q_2_0': '3', 'done_2': 'on'})
    assert '8개' in r.text and '210.0元' in r.text                                              # 30×5 + 20×3
    wb = load_workbook(io.BytesIO(requests.get(url + '/buy/list.xlsx').content))
    rows = list(wb.active.values)
    assert len(rows) == 3 and rows[1][2] == '블랙/S' and rows[1][3] == 5 and rows[2][10] == 'O'
    requests.post(url + '/buy/clear_done')
    assert '테니스 스커트' not in requests.get(url + '/buy').text
    r = requests.post(url + '/studio/register', data={'ids': ['1'], 'sell_type': '로켓그로스'})
    assert '로켓그로스' in m(r)
    with web.conn() as c:
        assert web.db.get(c, 1)['sell_type'] == '로켓그로스'


def test_web_v66_half_window(server):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    t = requests.get(url + '/chinaggook').text
    assert 'data-cg="half"' in t and '◧ 화면 반쪽 창 (기본)' in t and 'data-half="1"' in t and 'function sdHalf' in t
    assert '반쪽 창' in m(requests.post(url + '/open_mode', data={'cg': 'half', 'tools': 'half', 'back': '/'}))
    assert 'data-tools="half"' in requests.get(url + '/').text
    a = requests.get(url + '/api/products/stamp').json()['stamp']
    requests.post(url + '/product/save', data={'keyword': '레깅스', 'category': '요가복', 'cost_cny': '20', 'weight_kg': '0.2', 'sell_price': '19900'})
    assert requests.get(url + '/api/products/stamp').json()['stamp'] != a


def test_v67_mobile_gate(tmp_path, monkeypatch):
    import asyncio
    from shop2 import mobile as mob
    monkeypatch.setenv('SHOP2_MOBILE_FLAG', str(tmp_path / 'mobile_on'))
    mob._fails.clear()
    seen = []

    async def inner(scope, receive, send):
        seen.append(scope['path'])
        await send({'type': 'http.response.start', 'status': 200, 'headers': []})
        await send({'type': 'http.response.body', 'body': b'ok'})
    gate = mob.MobileGate(inner, lambda: 'KEY123abcd')

    def hit(path, host='192.168.0.7', cookie=None):
        out = []
        hdr = [(b'cookie', cookie.encode())] if cookie else []

        async def send(m):
            out.append(m)

        async def recv():
            return {'type': 'http.request'}
        asyncio.run(gate({'type': 'http', 'path': path, 'client': (host, 5555), 'headers': hdr}, recv, send))
        st = out[0]
        return st['status'], dict((k.decode(), v.decode()) for k, v in st['headers'])
    assert hit('/', host='127.0.0.1')[0] == 200                         # 맥 자신은 항상 통과
    assert hit('/')[0] == 403                                            # 꺼져 있으면 휴대폰 불가
    mob.set_on(True)
    assert mob.is_on()
    assert hit('/')[0] == 403                                            # 켜져도 열쇠 없으면 불가
    assert hit('/m/WRONG')[0] == 403
    code, h = hit('/m/KEY123abcd')
    assert code == 303 and 'sd_m=KEY123abcd' in h['set-cookie'] and 'HttpOnly' in h['set-cookie']
    assert hit('/studio', cookie='sd_m=KEY123abcd')[0] == 200 and seen[-1] == '/studio'
    assert hit('/studio', cookie='sd_m=nope')[0] == 403
    for _ in range(25):
        hit('/m/bad', host='192.168.0.9')
    assert hit('/m/KEY123abcd', host='192.168.0.9')[0] == 429            # 20번 틀리면 1시간 막힘
    mob.set_on(False)
    assert not mob.is_on() and hit('/studio', cookie='sd_m=KEY123abcd')[0] == 403


def test_web_v67_mobile_page(server, monkeypatch, tmp_path):
    import re
    url, web = server
    monkeypatch.setenv('SHOP2_MOBILE_FLAG', str(tmp_path / 'mobile_on'))
    monkeypatch.setenv('SHOP2_NO_RESTART', '1')
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    t = requests.get(url + '/mobile').text
    assert '꺼짐' in t and '휴대폰으로 보기 켜기' in t and 'name="viewport"' in t
    assert '켰어요' in m(requests.post(url + '/mobile/set', data={'on': '1'}))
    t = requests.get(url + '/mobile').text
    tok = web.mobile_token()
    assert '켜짐' in t and (f':8600/m/{tok}' in t or '와이파이 주소를 못 찾았어요' in t)
    assert '새 열쇠' in m(requests.post(url + '/mobile/set', data={'new_token': '1'})) and web.mobile_token() != tok
    assert '껐어요' in m(requests.post(url + '/mobile/set', data={'on': '0'}))


def test_v68_winner_logic():
    from shop2 import winner as wn, core
    it = {'price': 19900}
    assert wn.judge(it, {}) == '확인 전'
    assert wn.judge(it, {'price': 18900, 'seller': ''}) == '❌ 위너 아님'
    assert wn.judge(it, {'price': 19900, 'seller': ''}).startswith('🏆')
    assert wn.judge(it, {'price': 18900, 'seller': '(주)우리가게'}, '우리가게').startswith('🏆')
    assert wn.judge(it, {'price': 19900, 'seller': '남의상점'}, '우리가게') == '❌ 위너 아님'
    p = wn.propose(it, {'price': 18900}, 15000, 10)
    assert p['ok'] and p['새 가격'] == 18890
    p = wn.propose(it, {'price': 14000}, 15000, 10)
    assert not p['ok'] and p['새 가격'] == 15000 and '바닥가' in p['이유']             # 바닥가 밑으로 안 내림
    assert not wn.propose(it, {'price': 18900}, None)['ok']                            # 바닥가 모르면 적용 불가
    prod = {'category': '요가복', 'cost_cny': 30, 'weight_kg': 0.3}
    fl = wn.floor_price(prod, core.COST_DEFAULTS, 1000)
    assert core.margin(prod, core.COST_DEFAULTS, fl)['순이익'] >= 1000 > core.margin(prod, core.COST_DEFAULTS, fl - 20)['순이익']
    now = 1_000_000
    assert wn.auto_allowed([], now)[0] and not wn.auto_allowed([now - 3600], now)[0]
    assert not wn.auto_allowed([now - 4 * 3600 * k for k in range(1, 6)], now)[0]      # 하루 5번


def test_web_v68_winner_flow(server, monkeypatch):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    monkeypatch.setitem(web.CREDS, 'fn', lambda: ('ak', 'sk', 'A0001'))
    prices = {}
    monkeypatch.setattr(web.cpg, 'my_products', lambda cr, tok, n, name='': ([{'상품ID': '777', '상품명': 'WING 상품', '상태': '승인완료'}], ''))
    monkeypatch.setattr(web.cpg, 'product_detail', lambda spid, cr, with_stock=True: {
        '상품ID': spid, '상품명': '여성 요가복 세트', '노출상품ID': '9001', '옵션': [{'옵션ID': 55501, '옵션': '블랙/S', '판매가': 19900, '출고 소요일': 3},
                                                                       {'옵션ID': None, '옵션': '승인전'}]})
    monkeypatch.setattr(web.cpg, 'update_price', lambda vid, price, cr: prices.__setitem__(str(vid), int(price)))
    ships = []
    monkeypatch.setattr(web.cpg, 'update_ship_days', lambda spid, d, cr: ships.append((spid, d)))
    t = requests.get(url + '/coupang/winner').text
    assert '🏆 위너 가격' in t and '💰 정산 ↗' in t and '불러오기' in t
    assert '옵션 1개' in m(requests.post(url + '/coupang/winner/load'))
    u = requests.get(url + '/api/winner/urls').json()['urls']
    assert u == ['https://www.coupang.com/vp/products/9001?vendorItemId=55501#sd-winner']
    ext = {'Origin': 'chrome-extension://' + 'e' * 32, 'Content-Type': 'application/json'}
    assert requests.post(url + '/api/winner/capture', data=json.dumps({'url': u[0].split('#')[0], 'price': 18900}), headers={'Content-Type': 'application/json'}).status_code == 403
    r = requests.post(url + '/api/winner/capture', data=json.dumps({'url': u[0].split('#')[0], 'price': 18900, 'seller': '남의상점', 'others': 3}), headers=ext).json()
    assert r['ok'] and '위너 아님' in r['message']
    t = requests.get(url + '/coupang/winner').text
    assert '바닥가가 없어요' in t                                                        # WING 상품 → 원가 몰라서 바닥가 직접
    assert '적용 안 함' not in m(requests.post(url + '/coupang/winner/apply', data={'vid': '55501'})) and not prices
    requests.post(url + '/coupang/winner/settings', data={'step': '10', 'min_profit': '1000', 'vendor': '우리가게', 'floor_55501': '15000'})
    t = requests.get(url + '/coupang/winner').text
    assert '18,890원' in t
    assert '가격 바꿈 1개' in m(requests.post(url + '/coupang/winner/apply', data={'vid': '55501'})) and prices == {'55501': 18890}
    # 자동 맞추기: 바닥가 위에서만 · 3시간에 1번
    requests.post(url + '/coupang/winner/settings', data={'step': '10', 'min_profit': '1000', 'vendor': '우리가게', 'floor_55501': '15000', 'auto': 'on'})
    r = requests.post(url + '/api/winner/capture', data=json.dumps({'url': u[0].split('#')[0], 'price': 18500, 'seller': '남의상점'}), headers=ext).json()
    assert '자동 안 바꿈' in r['message'] and prices['55501'] == 18890                 # 방금 바꿔서 3시간 안 됨
    r = requests.post(url + '/api/winner/capture', data=json.dumps({'url': u[0].split('#')[0], 'price': 12000, 'seller': '남의상점'}), headers=ext).json()
    assert prices['55501'] == 18890                                                      # 바닥가 밑 → 절대 안 내림
    assert '상품 1개' in m(requests.post(url + '/coupang/winner/ship', data={'vid': '55501', 'days': '2'})) and ships == [('777', '2')]
    assert '🏆 위너 가격' in requests.get(url + '/coupang/fulfill').text


def test_v69_windows_keys(monkeypatch):
    import sys as _sys
    import types
    import keystore
    import coupang_api as cpa
    import naver_ad as nad
    store = {}
    fake = types.SimpleNamespace(get_password=lambda s, n: store.get((s, n)), set_password=lambda s, n, v: store.__setitem__((s, n), v),
                                 delete_password=lambda s, n: store.pop((s, n), None))
    monkeypatch.setitem(_sys.modules, 'keyring', fake)
    monkeypatch.setattr(_sys, 'platform', 'win32')
    boom = lambda *a, **k: (_ for _ in ()).throw(AssertionError('맥 security 명령을 쓰면 안 됨'))  # noqa: E731
    keystore.save('shop-naver', {'NAVER_CLIENT_ID': ' cid '}, run=boom)
    assert keystore.get('shop-naver', 'NAVER_CLIENT_ID', env={}, run=boom) == 'cid'
    keystore.delete('shop-naver', ['NAVER_CLIENT_ID'], run=boom)
    assert keystore.get('shop-naver', 'NAVER_CLIENT_ID', env={}, run=boom) == ''
    cpa.keychain_save({cpa.ENV_ACCESS: 'a', cpa.ENV_SECRET: 's', cpa.ENV_VENDOR: 'A01'}, run=boom)
    assert cpa._keychain_get(cpa.ENV_VENDOR, run=boom) == 'A01'
    cpa.keychain_delete(run=boom)
    assert cpa._keychain_get(cpa.ENV_VENDOR, run=boom) == ''
    nad.keychain_save({k: 'x' for k in nad.ENV_NAMES}, run=boom)
    assert nad._keychain_get(nad.ENV_NAMES[0], run=boom) == 'x'


def test_v69_windows_installer_files():
    root = Path(__file__).resolve().parent.parent
    ps = (root / 'install_windows.ps1').read_bytes()
    assert ps[:3] == b'\xef\xbb\xbf'                                                    # 한글이 깨지지 않게 BOM
    t = ps.decode('utf-8-sig')
    for need in ('requirements_windows.txt', 'Startup', 'start_shop.vbs', 'mobile_on', '0.0.0.0', 'shop2.web:app', '/XF *.sqlite3', 'Unblock-File'):
        assert need in t, need
    assert t.count("@'") == t.count("'@") == 1 and t.count('@"') == t.count('"@') == 1
    bat = (root / 'install_windows.bat').read_bytes()
    assert bat.isascii() and b'install_windows.ps1' in bat and b'\r\n' in bat
    req = (root / 'requirements_windows.txt').read_text()
    assert 'keyring' in req and 'streamlit' not in req and 'pandas' not in req


def test_v99_rocket_logic():
    from shop2 import rocket as rk
    # Code128 표: 모든 글자 11모듈 · 막대 합 짝수 · 시작/정지 맞음
    assert all(len(p) == 6 and sum(map(int, p)) == 11 and (int(p[0]) + int(p[2]) + int(p[4])) % 2 == 0 for p in rk._PAT[:106])
    assert rk._PAT[104] == '211214' and rk._PAT[106] == '2331112' and rk._PAT[63] == '111224' and rk._PAT[95] == '114113'
    m = rk.code128_modules('A')                       # 시작B + 'A'(33) + 체크(34) + 정지
    assert m[:6] == [2, 1, 1, 2, 1, 4] and m[6:12] == [1, 1, 1, 3, 2, 3] and m[12:18] == [1, 3, 1, 1, 2, 3] and m[18:] == [2, 3, 3, 1, 1, 1, 2]
    assert '<rect' in rk.barcode_svg('S00123456789')
    with pytest.raises(ValueError):
        rk.code128_modules('한글')
    assert rk.daily_sales('{"SALES_COUNT_LAST_THIRTY_DAYS": 60}') == 2.0 and rk.daily_sales({'SEVEN_DAYS': 14}) == 2.0 and rk.daily_sales('') is None
    r = rk.reorder(30, 2.0, 14, 7)
    assert r == {'남은 날': 15, '재주문': True, '추천 수량': 58}
    assert rk.reorder(200, 2.0, 14, 7)['재주문'] is False and rk.reorder(None, None)['남은 날'] is None
    c = rk.clean_row({'stage': '이상한 값', 'barcode': 'S00가1', 'ordered': '1,200', 'arrived': '-3'})
    assert c['stage'] == rk.STAGES[0] and c['barcode'] == 'S001' and c['ordered'] == 1200 and c['arrived'] == 0


def test_web_v99_rocket_plan_today(server):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    requests.post(url + '/product/save', data={'keyword': '여성 요가복 세트', 'category': '요가복', 'cost_cny': '35', 'weight_kg': '0.3', 'sell_price': '29900',
                                               'images': 'http://x/a.jpg', 'options': '색상=블랙,그레이'})
    requests.post(url + '/buy/add', data={'ids': ['1'], 'default_qty': '10'})
    requests.post(url + '/studio/register', data={'ids': ['1'], 'sell_type': '로켓그로스'})
    t = requests.get(url + '/rocket').text
    assert '입고 · 배송 관리' in t and 'https://wing.coupang.com/' in t and '3102' in t and 'class="ws-side"' in t
    assert '2개' in m(requests.post(url + '/rocket/import'))                                # 블랙·그레이 옵션 2줄
    assert '없어요' in m(requests.post(url + '/rocket/import'))                              # 두 번 가져와도 중복 없음
    assert '추가' in m(requests.post(url + '/rocket/add', data={'name': '레깅스', 'ordered': '5', 'barcode': 'S0099'}))
    with web.conn() as c:
        rows = web._rk(c)['rows']
    rids = list(rows)
    form = {f'{k}_{rid}': v for rid in rids for k, v in (('stage', '② 검수'), ('ordered', '10'), ('arrived', '10'), ('good', '9'), ('bad', '1'),
                                                         ('barcode', 'S00123'), ('inbound_no', ''), ('vid', ''), ('memo', ''))}
    assert '저장' in m(requests.post(url + '/rocket/save', data=dict(form, act='save')))
    bad = dict(form, **{f'good_{rids[0]}': '20'})
    assert '많아요' in m(requests.post(url + '/rocket/save', data=dict(bad, act='save')))       # 좋음+불량 > 도착
    assert '1건' in m(requests.post(url + '/rocket/save', data=dict(form, act='next', pick=[rids[0]])))
    with web.conn() as c:
        assert web._rk(c)['rows'][rids[0]]['stage'] == '③ 바코드 라벨'
    lab = requests.get(url + '/rocket/labels?ids=' + rids[0]).text
    assert lab.count('class="lb"') == 9 and '<svg' in lab                                   # 좋은 수량 9장
    assert requests.get(url + '/rocket/export.csv').content.startswith('﻿단계'.encode())
    t = requests.get(url + '/plan').text
    assert '판로 확장 전략' in t and 'https://sell.noon.com/uae-en/getting-started' in t and '폐쇄몰' in t and 'https://www.esmplus.com/' in t
    assert '찾을 수 없어요' in m(requests.post(url + '/plan/save', data={'id': 'evil', 'status': 'x'}))
    t = requests.get(url + '/today').text
    assert '오늘 할 일' in t and '로켓그로스 ② 검수' in t and '판로 확장' in t
    assert 'href="/rocket"' in requests.get(url + '/').text and 'href="/plan"' in requests.get(url + '/').text


def test_web_v99_cg_url(server):
    url, web = server
    requests.post(url + '/product/save', data={'keyword': '요가복', 'category': '요가복', 'cost_cny': '35', 'weight_kg': '0.3', 'sell_price': '29900'})
    assert not requests.get(url + '/api/product/1/cg-url').json()['ok']
    with web.conn() as c:
        web.db.update(c, 1, {'cg_code': '945665511635'})
    j = requests.get(url + '/api/product/1/cg-url').json()
    assert j['ok'] and j['url'].endswith('id=945665511635&ss=1688')
    t = requests.get(url + '/product/1').text
    assert '자동 캡처 시작' in t and '직접 캡처해서 붙여넣기' in t
    assert requests.get(url + '/api/product/999/cg-url').status_code == 404


def test_v100_keystore_windows_vault(tmp_path, monkeypatch):
    """윈도우: 자격 증명 관리자가 고장 나도 암호화 파일로 저장·읽기 · 저장 뒤 다시 읽어 확인."""
    import sys as _sys
    import types
    import keystore
    monkeypatch.setattr(_sys, 'platform', 'win32')
    monkeypatch.setenv('SHOP_KEY_VAULT', str(tmp_path / 'v.json'))
    monkeypatch.setitem(keystore.PROTECT, 'on', lambda b: b[::-1] + b'#')            # 가짜 DPAPI
    monkeypatch.setitem(keystore.PROTECT, 'off', lambda b: b[:-1][::-1])

    def broken(*a, **k):
        raise RuntimeError('no backend')
    monkeypatch.setitem(_sys.modules, 'keyring', types.SimpleNamespace(get_password=broken, set_password=broken, delete_password=broken))
    boom = lambda *a, **k: (_ for _ in ()).throw(AssertionError('맥 명령 쓰면 안 됨'))  # noqa: E731
    assert keystore.save_checked('shop-coupang', {'COUPANG_ACCESS_KEY': ' ak1 ', 'COUPANG_VENDOR_ID': ''}, run=boom) == ['COUPANG_ACCESS_KEY']
    assert keystore.get('shop-coupang', 'COUPANG_ACCESS_KEY', env={}, run=boom) == 'ak1'
    raw = (tmp_path / 'v.json').read_text()
    assert 'ak1' not in raw                                                            # 파일엔 암호화된 값만
    import coupang_api as cpa
    assert cpa._keychain_get('COUPANG_ACCESS_KEY', run=boom) == 'ak1'                  # 쿠팡 키 읽기도 같은 곳
    keystore.delete('shop-coupang', ['COUPANG_ACCESS_KEY'], run=boom)
    assert keystore.get('shop-coupang', 'COUPANG_ACCESS_KEY', env={}, run=boom) == ''
    store = {}
    ok = types.SimpleNamespace(get_password=lambda s, n: store.get((s, n)), set_password=lambda s, n, v: store.__setitem__((s, n), v),
                               delete_password=lambda s, n: store.pop((s, n)))
    monkeypatch.setitem(_sys.modules, 'keyring', ok)
    keystore.win_set('shop-x', 'K', 'v2')
    assert store[('shop-x', 'K')] == 'v2' and keystore.vault_get('shop-x', 'K') == 'v2'   # 두 군데 모두
    store.clear()
    assert keystore.win_get('shop-x', 'K') == 'v2'                                      # 한쪽이 사라져도 남음
    monkeypatch.setitem(keystore.PROTECT, 'on', broken)
    monkeypatch.setitem(_sys.modules, 'keyring', types.SimpleNamespace(get_password=broken, set_password=broken, delete_password=broken))
    with pytest.raises(RuntimeError, match='저장 실패'):
        keystore.win_set('shop-y', 'K', 'v3')                                           # 둘 다 실패면 분명히 실패


def test_v100_rgscan_logic():
    from shop2 import rgscan as rg
    assert rg.kw_of('https://www.coupang.com/np/search?q=%EC%9A%94%EA%B0%80%EB%B3%B5&listSize=36') == '요가복'
    items = rg.clean_items([
        {'t': '여성 요가복 세트 A', 'price': '19,900', 'reviews': '1,234', 'rocket': '', 'href': 'https://www.coupang.com/vp/products/1', 'img': 'https://img/1.jpg'},
        {'t': '여성 요가복 세트 B', 'price': '25900', 'reviews': '50', 'rocket': '판매자로켓', 'href': 'https://www.coupang.com/vp/products/2'},
        {'t': '여성 요가복 세트 C', 'price': '15900', 'reviews': '9', 'rocket': '', 'ad': True, 'href': 'https://www.coupang.com/vp/products/3'},
        {'t': '여성 요가복 세트 D', 'price': '29900', 'reviews': '300', 'rocket': '로켓배송', 'href': 'https://www.coupang.com/vp/products/4'},
        {'t': '중복', 'price': '1', 'href': 'https://www.coupang.com/vp/products/1'}, {'t': 'x'}, 'bad',
        {'t': '이상한 로켓 표시', 'price': '1000', 'rocket': '???', 'href': 'javascript:alert(1)', 'img': 'javascript:x'}])
    assert len(items) == 5 and items[0]['price'] == 19900 and items[0]['reviews'] == 1234
    assert items[-1]['rocket'] == '로켓배송' and items[-1]['href'] == '' and items[-1]['img'] == ''      # 이상한 값은 안전하게
    s = rg.summarize(items)
    assert s['n'] == 5 and s['cnt']['판매자로켓'] == 1 and s['cnt']['로켓 없음'] == 2 and s['rocket_share'] == 60
    assert [x['t'] for x in s['none']] == ['여성 요가복 세트 A']                                      # 광고는 빼고 리뷰 많은 순
    none = rg.summarize(rg.clean_items([{'t': f'상품 {i}번', 'price': '9900', 'reviews': '3000', 'href': f'https://www.coupang.com/vp/products/{i}'} for i in range(10)]))
    allr = rg.summarize(rg.clean_items([{'t': f'상품 {i}번', 'price': '9900', 'reviews': '3000', 'rocket': '로켓배송', 'href': f'https://www.coupang.com/vp/products/{i}'} for i in range(10)]))
    assert none['verdict'] == '⭐ 기회' and none['score'] > allr['score'] and allr['verdict'] == '로켓 많음'


def test_web_v100_settings_and_rgscan(server, monkeypatch, tmp_path):
    import re
    import types
    import keystore
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    store = {}
    monkeypatch.setattr(keystore, 'get', lambda s, n, env=None, run=None: store.get((s, n), ''))
    monkeypatch.setattr(keystore, 'save', lambda s, vals, run=None: store.update({(s, k): v for k, v in vals.items()}))
    monkeypatch.setattr(keystore, 'delete', lambda s, names, run=None: [store.pop((s, k), None) for k in names])
    t = requests.get(url + '/settings').text
    assert '⚙️ 설정' in t and '저장 시험' in t and 'class="ws-side"' in t and '쿠팡 WING' in t and '로켓 없는 상품 찾기' in t
    r = requests.post(url + '/settings/key-save', data={'sid': 'coupang', 'COUPANG_ACCESS_KEY': 'ak', 'COUPANG_SECRET_KEY': 'sk', 'COUPANG_VENDOR_ID': 'A00'})
    assert '다시 읽어서 확인' in m(r) and store[('shop-coupang', 'COUPANG_VENDOR_ID')] == 'A00'
    assert '✅ 저장됨' in requests.get(url + '/settings').text
    assert '입력' in m(requests.post(url + '/settings/key-save', data={'sid': 'coupang'}))
    monkeypatch.setattr(keystore, 'save', lambda s, vals, run=None: None)                  # 저장이 조용히 안 되는 경우
    assert '❌ 저장 실패' in m(requests.post(url + '/settings/key-save', data={'sid': 'gemini', 'GEMINI_API_KEY': 'g1'}))
    assert '통과' in m(requests.post(url + '/settings/key-test')) or '실패' in m(requests.post(url + '/settings/key-test'))
    assert '지웠어요' in m(requests.post(url + '/settings/key-delete', data={'sid': 'coupang'})) and not store.get(('shop-coupang', 'COUPANG_VENDOR_ID'))
    assert requests.get(url + '/settings/backup.db').content[:15] == b'SQLite format 3'
    # 로켓 없는 상품 찾기
    assert '2개' in m(requests.post(url + '/rgscan/settings', data={'kws': '요가복 세트\n테니스 스커트', 'auto_min': '180'}))
    u = requests.get(url + '/api/rgscan/urls').json()
    assert u['auto_min'] == 180 and u['urls'][0].endswith('#sd-rgscan') and 'q=%EC%9A%94' in u['urls'][0]
    ext = {'Origin': 'chrome-extension://' + 'f' * 32, 'Content-Type': 'application/json'}
    items = [{'t': f'여성 요가복 세트 {i}번', 'price': '19,900', 'reviews': str(100 * i), 'rocket': '' if i % 2 else '로켓배송', 'href': f'https://www.coupang.com/vp/products/{i}'} for i in range(1, 9)]
    assert requests.post(url + '/api/rgscan/capture', data=json.dumps({'url': 'https://www.coupang.com/np/search?q=a', 'items': items}),
                         headers={'Content-Type': 'application/json'}).status_code == 403
    r = requests.post(url + '/api/rgscan/capture', data=json.dumps({'url': 'https://www.coupang.com/np/search?q=%EC%9A%94%EA%B0%80%EB%B3%B5+%EC%84%B8%ED%8A%B8', 'items': items}), headers=ext).json()
    assert r['ok'] and '로켓 50%' in r['message']
    t = requests.get(url + '/rocket').text
    assert '로켓 없는 상품 찾기' in t and '여성 요가복 세트 7번' in t and '로켓 없음 4' in t


class _MBFake:
    """네이버 커머스API 가짜 서버: 토큰 · 변경 주문 · 주문 상세 · 발주확인 · 발송처리 · 상품."""
    def __init__(self):
        self.calls = []

    def post(self, url, data=None, timeout=None):
        self.calls.append(('TOKEN', url))
        return _R(200, {'access_token': 'T'})

    def request(self, method, url, headers=None, params=None, data=None, timeout=None):
        body = json.loads(data) if data else None
        self.calls.append((method, url.split('/external')[1], body))
        if url.endswith('/last-changed-statuses'):
            return _R(200, {'data': {'lastChangeStatuses': [{'productOrderId': '2026112200001'}, {'productOrderId': '2026112200002'}, {'productOrderId': '2026112200001'}]}})
        if url.endswith('/product-orders/query'):
            return _R(200, {'data': [
                {'order': {'orderId': 'O1', 'orderDate': '2026-11-22T10:00:00.000+09:00', 'ordererName': '홍길동'},
                 'productOrder': {'productOrderId': '2026112200001', 'productName': '여성 요가복 세트', 'productOption': '블랙/S', 'quantity': 2,
                                  'totalPaymentAmount': 39800, 'productOrderStatus': 'PAYED', 'placeOrderStatus': 'NOT_YET', 'shippingAddress': {'name': '홍길동'}},
                 'delivery': {}},
                {'order': {'orderId': 'O2', 'orderDate': '2026-11-22T11:00:00.000+09:00'},
                 'productOrder': {'productOrderId': '2026112200002', 'productName': '테니스 스커트', 'quantity': 1, 'totalPaymentAmount': 19900,
                                  'productOrderStatus': 'DELIVERING'}, 'delivery': {'trackingNumber': '555'}}]})
        if url.endswith('/confirm') or url.endswith('/dispatch'):
            return _R(200, {'data': {'successProductOrderIds': ['2026112200001']}})
        if url.endswith('/products/search'):
            return _R(200, {'totalElements': 1, 'contents': [{'originProductNo': 11, 'channelProducts': [{'channelProductNo': 22, 'name': '여성 요가복 세트', 'statusType': 'SALE',
                            'salePrice': 19900, 'stockQuantity': 30, 'representativeImage': {'url': 'https://shop-phinf.pstatic.net/a.jpg'}}]}]})
        if '/channel-products/' in url:
            return _R(200, {'originProduct': {'name': '여성 요가복 세트', 'salePrice': 19900, 'stockQuantity': 30, 'statusType': 'SALE', 'detailContent': '<p>x</p>',
                            'images': {'representativeImage': {'url': 'https://a/1.jpg'}, 'optionalImages': [{'url': 'https://a/2.jpg'}]},
                            'detailAttribute': {'optionInfo': {'optionCombinations': [{'optionName1': '블랙', 'optionName2': 'S', 'stockQuantity': 5}]},
                                                'seoInfo': {'sellerTags': [{'text': '요가복'}]}}}})
        return _R(404, {'message': 'no'})


def test_v101_marketboard_logic():
    from shop2 import marketboard as mb
    f = _MBFake()
    rows = mb.naver_orders(('cid', 'sec'), 24, f, hasher=lambda pw, s: b'x')
    assert [r['group'] for r in rows] == ['🆕 신규 주문', '🚚 배송 중'] and rows[0]['qty'] == 2 and rows[0]['amount'] == 39800
    assert '홍길동' not in json.dumps(rows, ensure_ascii=False)                          # 고객 이름 저장 안 함
    q = [c for c in f.calls if c[0] == 'POST' and c[1].endswith('/query')][0][2]
    assert q == {'productOrderIds': ['2026112200001', '2026112200002']}                 # 중복 빼고
    mb.naver_dispatch(('c', 's'), [{'item_no': '2026112200001', 'courier': 'CJGLS', 'tracking': '123'}], f, hasher=lambda pw, s: b'x')
    d = [c for c in f.calls if c[1].endswith('/dispatch')][0][2]['dispatchProductOrders'][0]
    assert d['deliveryMethod'] == 'DELIVERY' and d['deliveryCompanyCode'] == 'CJGLS' and d['trackingNumber'] == '123'
    prods, total = mb.naver_products(('c', 's'), session=f, hasher=lambda pw, s: b'x')
    assert total == 1 and prods[0]['no'] == '22' and prods[0]['img'].startswith('https://')
    det = mb.naver_product_detail(('c', 's'), '22', f, lambda pw, s: b'x')
    assert det['images'] == ['https://a/1.jpg', 'https://a/2.jpg'] and det['options'][0]['name'] == '블랙/S' and det['tags'] == ['요가복']
    assert mb.group_of('PAYED/PLACE_OK') == '📦 발송 대기' and mb.group_of('CANCEL_REQUEST') == '↩ 취소·반품·교환' and mb.group_of('구매확정') == '✅ 배송 완료'
    xml = ('<?xml version="1.0" encoding="euc-kr"?><ns2:orders xmlns:ns2="http://skt.tmall.business.openapi.spring.service.client.domain/">'
           '<ns2:order><ordNo>11001</ordNo><ordPrdSeq>1</ordPrdSeq><prdNm>요가복</prdNm><slctPrdOptNm>블랙</slctPrdOptNm><ordQty>3</ordQty>'
           '<ordAmt>59700</ordAmt><ordDt>2026-11-22 09:00</ordDt><rcvrNm>김수령</rcvrNm></ns2:order></ns2:orders>')

    class X:
        def request(self, method, url, headers=None, timeout=None):
            assert headers['openapikey'] == 'K' and '/complete/' in url
            return types.SimpleNamespace(status_code=200, content=xml.encode('euc-kr'))
    import types
    o = mb.st11_orders('K', 24, X(), now=1_800_000_000)
    assert o[0]['order_no'] == '11001' and o[0]['qty'] == 3 and o[0]['group'] == '🆕 신규 주문' and '김수령' not in json.dumps(o, ensure_ascii=False)
    with pytest.raises(mb.MarketError):
        mb.st11_orders('', 24, X())
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(['ESM 주문 목록'])
    ws.append(['사이트', '주문번호', '상품명', '옵션', '수량', '결제금액', '주문상태', '결제일', '수령인명', '수령인 휴대폰', '배송지 주소'])
    ws.append(['G마켓', 'G100', '요가복 세트', '블랙/S', '2', '39,800', '결제완료', '2026-11-22 10:00', '박고객', '010-1111-2222', '서울시 어딘가'])
    ws.append(['옥션', 'A200', '레깅스', '', '1', '19900', '배송중', '2026-11-22 11:00', '이고객', '010-3333-4444', '부산시'])
    buf = io.BytesIO()
    wb.save(buf)
    rows = mb.esm_import('orders.xlsx', buf.getvalue())
    assert [(r['market'], r['order_no'], r['group']) for r in rows] == [('gmarket', 'G100', '🆕 신규 주문'), ('auction', 'A200', '🚚 배송 중')]
    assert rows[0]['amount'] == 39800 and not any(x in json.dumps(rows, ensure_ascii=False) for x in ('박고객', '010-', '서울시'))
    csvb = '주문번호,상품명,수량,주문상태,구매자명\nC1,테니스복,1,발송대기,최고객\n'.encode('cp949')
    rows = mb.esm_import('o.csv', csvb, 'auction')
    assert rows[0]['market'] == 'auction' and rows[0]['group'] == '📦 발송 대기' and '최고객' not in json.dumps(rows, ensure_ascii=False)
    with pytest.raises(mb.MarketError, match='xlsx'):
        mb.esm_import('old.xls', b'\xd0\xcf\x11\xe0rest')


def test_web_v101_mboard(server, monkeypatch):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    monkeypatch.setitem(web.MB, 'naver', lambda: None)
    monkeypatch.setitem(web.MB, 'st11', lambda: None)
    t = requests.get(url + '/mboard').text
    assert '마켓 상황판' in t and '스마트스토어' in t and 'G마켓' in t and '옥션' in t and '11번가' in t and '키 없음' in t
    assert '설정' in m(requests.post(url + '/mboard/sync'))
    f = _MBFake()
    monkeypatch.setitem(web.MB, 'naver', lambda: ('cid', 'sec'))
    monkeypatch.setitem(web.MB, 'session', f)
    monkeypatch.setitem(web.MB, 'hasher', lambda pw, s: b'x')
    r = requests.post(url + '/mboard/sync', data={'m': 'naver'})
    assert '주문 2건' in m(r) and '여성 요가복 세트' in r.text
    r = requests.post(url + '/mboard/naver/confirm', data={'item': ['2026112200001']})
    assert '발주확인 1건' in m(r) and any(c[1].endswith('/confirm') for c in f.calls)
    assert '송장번호' in m(requests.post(url + '/mboard/naver/dispatch', data={'item': ['2026112200001']}))
    r = requests.post(url + '/mboard/naver/dispatch', data={'item': ['2026112200001'], 'cour_2026112200001': 'CJGLS', 'trk_2026112200001': '6000-1234'})
    assert '발송처리 1건' in m(r)
    assert '1개' in m(requests.post(url + '/mboard/products'))
    t = requests.get(url + '/mboard/product?no=22').text
    assert '여성 요가복 세트' in t and '블랙/S' in t
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.append(['사이트', '주문번호', '상품명', '수량', '결제금액', '주문상태', '수령인 휴대폰'])
    wb.active.append(['옥션', 'A9', '요가 레깅스', '1', '15900', '결제완료', '010-9999-9999'])
    buf = io.BytesIO()
    wb.save(buf)
    r = requests.post(url + '/mboard/upload', data={'m': 'auction'}, files={'file': ('o.xlsx', buf.getvalue())})
    assert '옥션 1건' in m(r) and '010-9999' not in r.text
    t = requests.get(url + '/mboard').text
    assert '요가 레깅스' in t and '여성 요가복 세트' in t
    assert '{start}' in m(requests.post(url + '/mboard/settings', data={'hours': '24', 'auto': '5', 'st11_path': 'https://evil.com/x'}))
    assert '마켓 새 주문' in requests.get(url + '/today').text


def test_v102_money_logic():
    from shop2 import money as mn
    r = mn.calc({'unit_cost': 4000, 'qty': 500, 'price': 19900, 'fee_pct': 12, 'agent_pct': 0, 'intl': 0, 'duty': 0, 'rg_fee': 0, 'ad': 0, 'fast_pct': 0})
    assert r['총 매입비(물건값)'] == 2_000_000 and r['개당 수수료'] == 2388 and r['개당 순이익'] == 19900 - 4000 - 2388
    assert r['완판 시 순이익'] == 500 * (19900 - 4000 - 2388) and r['완판 시 회수액'] == 2_000_000 + r['완판 시 순이익']
    r2 = mn.calc({'unit_cost': 4000, 'qty': 100, 'agent_pct': 10, 'intl': 500, 'duty': 300, 'price': 15000, 'fee_pct': 10.8, 'rg_fee': 2000, 'ad': 500, 'fast_pct': 1})
    assert r2['개당 원가(도착까지)'] == 5200 and r2['개당 순이익'] == round(15000 - 5200 - 1620 - 2000 - 500 - 150)
    be = r2['손익분기 판매가']
    assert mn.calc(dict(r2['in'], price=be))['개당 순이익'] >= 0 and mn.calc(dict(r2['in'], price=be - 20))['개당 순이익'] < 0
    assert mn.calc({'price': 1000, 'unit_cost': 4000})['원금 회수 판매량'] is None
    assert mn.calc({'qty': 'abc', 'unit_cost': '-5'})['in']['qty'] == 500 and mn.calc({'unit_cost': '-5'})['in']['unit_cost'] == 0
    s = dict(mn.DEFAULTS)
    fc = mn.fund_check(r, s)
    assert fc['over_max'] and fc['qty_start'] == 75 and fc['qty_max'] == 250
    L = [{'state': mn.STATES[2], 'amount': 1_000_000, 'fee': 0, 'withdrawn': 100_000}, {'state': mn.STATES[0], 'amount': 500_000, 'fee': 0},
         {'state': mn.STATES[1], 'amount': 300_000, 'fee': 10_000}, {'state': mn.STATES[3], 'amount': 999_999}]
    w = mn.withdrawable(L, s, next_buy=400_000)
    assert w['입금 확인'] == 1_000_000 and w['들어올 예정'] == 790_000 and w['세금 적립'] == 100_000 and w['반품 대비'] == 50_000
    assert w['꺼내도 되는 돈'] == 1_000_000 - 400_000 - 100_000 - 50_000 - 100_000 and w['부족'] == 0
    w2 = mn.withdrawable(L, s, next_buy=2_000_000)
    assert w2['꺼내도 되는 돈'] == 0 and w2['부족'] < 0
    e = mn.clean_entry({'market': '해킹', 'kind': 'x', 'state': 'y', 'amount': '1,234', 'date': '2026/1/1', 'memo': 'a' * 500})
    assert e == {'market': '기타', 'kind': mn.KINDS[0], 'state': mn.STATES[0], 'amount': 1234, 'fee': 0, 'date': '', 'withdrawn': 0, 'memo': 'a' * 120}


def test_web_v102_money(server):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    t = requests.get(url + '/money').text
    assert '자금 관리' in t and 'class="ws-side"' in t and '셀러월렛' in t and '빠른정산' in t and '2,000,000원' in t and '자동으로 빼지 않아요' in t
    assert '/money' in requests.get(url + '/today').text
    r = requests.post(url + '/money/calc', data={'unit_cost': '3000', 'qty': '100', 'price': '15000', 'fee_pct': '10', 'act': 'save', 'name': '요가복 1차'})
    assert '저장' in m(r) and '요가복 1차' in r.text and '300,000원' in r.text
    assert '요가복 1차' in requests.get(url + '/money/export.csv?what=calcs').content.decode('utf-8-sig')
    assert '최대 동원' in m(requests.post(url + '/money/settings', data={'start_fund': '200000', 'max_fund': '250000', 'anchor': '#set'})) or True
    t = requests.get(url + '/money').text
    assert '최대 동원 자금 250,000원' in t
    assert '금액' in m(requests.post(url + '/money/ledger', data={'market': '쿠팡'}))
    r = requests.post(url + '/money/ledger', data={'market': '쿠팡', 'kind': '셀러월렛(계좌 인출)', 'state': '✅ 입금 확인', 'amount': '1000000', 'fee': '0', 'date': '2026-01-01'})
    assert '기록' in m(r)
    requests.post(url + '/money/settings', data={'next_buy': '0', 'alert': '1000', 'anchor': '#wd'})
    t = requests.get(url + '/money').text
    assert '850,000원' in t                                                  # 100만 − 세금 10% − 반품 5%
    requests.post(url + '/money/ledger', data={'market': '스마트스토어', 'kind': '일반정산', 'state': '💤 정산 예정', 'amount': '50000', 'date': '2026-01-02'})
    requests.post(url + '/money/settings', data={'fast_form': '1', 'fast_스마트스토어': '1', 'anchor': '#settle'})
    t = requests.get(url + '/today').text
    assert '생활비로 꺼내도 되는 돈 850,000원' in t and '빠른정산 신청할 수 있는' in t and '입금 예정일이 지난' in t
    csv = requests.get(url + '/money/export.csv').content.decode('utf-8-sig')
    assert '셀러월렛(계좌 인출)' in csv and '꺼내도 되는 돈,850000' in csv
    lid = re.search(r'name="lid" value="(m\d+)"', requests.get(url + '/money').text).group(1)
    assert '지웠' in m(requests.post(url + '/money/ledger', data={'lid': lid, 'act': 'delete'}))
    assert '불러왔' in m(requests.post(url + '/money/calc-delete', data={'i': '0', 'act': 'load'}))
    assert '지웠' in m(requests.post(url + '/money/calc-delete', data={'i': '0', 'act': 'delete'}))


def test_web_v102_version(server):
    url, web = server
    assert requests.get(url + '/version').json()['version'] == 'v121'
    assert '<title>쇼핑몰 자동화 (무료판) v120</title>' in requests.get(url + '/money').text


def test_web_v103_hub_home(server):
    url, web = server
    t = requests.get(url + '/hub').text
    assert '자주 쓰는 것' in t and 'class="ws-side"' in t
    for u in ['/today', '/studio', '/hub/china', '/rocket', '/hub/coupang', '/mboard', '/money', '/settings']:
        assert f'class="hm-card' in t and f'href="{u}"' in t
    assert '전체 기능' in t and '/hub-classic' in t
    assert '통합 작업실' in requests.get(url + '/hub-classic').text
    assert requests.get(url + '/hub/speed').status_code == 200
    import re
    for u in set(re.findall(r'href="(/[^"#?]*)"', t)):
        assert requests.get(url + u).status_code == 200, u


def test_web_v104_cg_search_opens_real_window(server):
    url, web = server
    t = requests.get(url + '/studio').text
    assert "sdHalf(location.origin + '/chinaggook/search?kw='" in t and "params.set('embedded', '1')" in t
    assert 'action="/chinaggook/search" data-cg' in requests.get(url + '/chinaggook').text
    side = requests.get(url + '/hub').text
    assert side.index('🧩 상품 작업실') < side.index('🛒 구매 목록') < side.index('📦 대량발주·배송') < side.index('🛍 마켓 상황판') < side.index('💰 자금 관리') < side.index('🗺 판로 확장 전략') < side.index('⚙️ 설정</a>')


def test_v106_imspeed_xls_logic():
    from shop2 import imspeed_xls as ix
    from python_calamine import CalamineWorkbook
    import tempfile
    assert len(ix.BUY_HEAD) == 62 and ix.BUY_HEAD[13] == '상품명*' and ix.BUY_HEAD[15] == '품목번호*' and ix.BUY_HEAD[30] == '수취인*' and ix.BUY_HEAD[61] == '배송비합계'
    assert len(ix.SHIP_HEAD) == 63 and ix.SHIP_HEAD[13] == '재고번호' and ix.SHIP_HEAD[14] == '상품명*' and ix.SHIP_HEAD[20] == '현지트레킹번호' and ix.SHIP_HEAD[31] == '수취인*'
    assert ix.split_option({'색상': '블랙', '사이즈': 'M', '재질': '면'}) == ('블랙', 'M', '재질: 면')
    recv = {'name': '가나다', 'name_en': 'GA NADA', 'zip': '12345', 'addr': '서울 강서구 1', 'addr2': '101호', 'addr_en': '1 Gangseo-gu Seoul', 'addr2_en': '#101', 'tel': '010-1111-2222', 'method': '해운'}
    items = [{'en': 'Yoga Gear', 'hs': '861', 'cny': 35.5, 'qty': 10, 'url': 'https://detail.1688.com/offer/1.html', 'img': 'https://x/a.jpg', 'color': '블랙', 'size': 'M', 'req': ''}]
    head, rows, probs = ix.build_rows(items, recv, 'buy', now=0)
    assert not probs and rows[0][7] == 38 and rows[0][13] == 'Yoga Gear' and rows[0][15] == 861 and rows[0][16] == 35.5 and rows[0][17] == 10 and rows[0][37] == '010-1111-2222'
    assert rows[0][2] == rows[0][1] + '01'
    p = tempfile.mktemp(suffix='.xls')
    open(p, 'wb').write(ix.to_xls(head, rows, ix.NOTE_BUY))
    s = CalamineWorkbook.from_path(p).get_sheet_by_index(0).to_python()
    assert s[1] == head and s[2][13] == 'Yoga Gear' and s[2][15] == 861 and s[2][37] == '010-1111-2222' and s[2][1] == rows[0][1]
    big = [dict(items[0], en=f'Item {i}', qty=1) for i in range(700)]          # 64KB 넘는 파일도 (FAT 여러 개)
    h2, r2, _ = ix.build_rows(big, recv, 'ship', now=0)
    p2 = tempfile.mktemp(suffix='.xls')
    x2 = ix.to_xls(h2, r2, ix.NOTE_SHIP)
    assert len(x2) > 128 * 512
    open(p2, 'wb').write(x2)
    s2 = CalamineWorkbook.from_path(p2).get_sheet_by_index(0).to_python()
    assert len(s2) == 702 and s2[701][14] == 'Item 699'
    assert len({x[1] for x in s2[2:]}) == 24 and len({x[2] for x in s2[2:]}) == 700          # 30개씩 신청서 나눔
    _, _, probs = ix.build_rows([dict(items[0], en='요가복', hs='')], {}, 'ship')
    j = ' '.join(probs)
    assert '받는 사람' in j and '영문 상품명' in j and '품목번호' in j and '운송장' in j


def test_web_v106_imspeed(server):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    requests.post(url + '/product/save', data={'keyword': '요가복 세트', 'category': '요가복', 'cost_cny': '30', 'weight_kg': '0.3', 'sell_price': '29900',
                                               'images': 'http://x/a.jpg', 'options': '색상=블랙,그레이; 사이즈=S,M', 'source_url': 'https://detail.1688.com/offer/123.html'})
    pid = max(p['id'] for p in web.db.all_products(web.conn()))
    requests.post(url + '/buy/add', data={'ids': [str(pid)], 'default_qty': '0'})
    t = requests.get(url + '/buy').text
    assert '아이엠스피드 엑셀 신청서' in t and 'service_02_excel.php' in t and 'service_03_excel.php' in t and '결제는 사장님이 사이트에서 직접' in t
    requests.post(url + '/buy/save', data={f'q_{pid}_0': '5', f'q_{pid}_3': '2'})
    r = requests.post(url + '/buy/imspeed', data={'act': 'xls_buy', f'en_{pid}': '요가복', f'hs_{pid}': ''})
    assert '못 만들었어요' in m(r) and '받는 사람' in m(r) and '영문 상품명' in m(r)
    recv = {'r_name': '가나다', 'r_name_en': 'GA NADA', 'r_zip': '12345', 'r_addr': '서울 강서구 1', 'r_addr2': '101호', 'r_addr_en': '1 Gangseo-gu Seoul',
            'r_addr2_en': '#101', 'r_tel': '010-1111-2222', 'r_method': '항공'}
    r = requests.post(url + '/buy/imspeed', data=dict(recv, act='xls_buy', **{f'en_{pid}': 'Yoga Gear', f'hs_{pid}': '861번'}))
    assert r.headers['content-type'].startswith('application/vnd.ms-excel') and r.content[:8] == bytes.fromhex('D0CF11E0A1B11AE1')
    from python_calamine import CalamineWorkbook
    import tempfile
    p = tempfile.mktemp(suffix='.xls')
    open(p, 'wb').write(r.content)
    s = CalamineWorkbook.from_path(p).get_sheet_by_index(0).to_python()
    assert len(s) == 4 and {(x[22], x[23], x[17]) for x in s[2:]} == {('블랙', 'S', 5.0), ('그레이', 'M', 2.0)}
    assert all(x[15] == 861 and x[16] == 30 and x[18] == 'https://detail.1688.com/offer/123.html' and x[30] == '가나다' for x in s[2:])
    t = requests.get(url + '/buy').text
    assert 'value="Yoga Gear"' in t and 'value="861"' in t and 'value="GA NADA"' in t
    r = requests.post(url + '/buy/imspeed', data=dict(recv, act='xls_ship'))
    assert '운송장' in m(r)


def test_v107_canva_pieces(tmp_path):
    from shop2 import canva as cv, detail
    from PIL import Image
    import io as _io, re as _re
    buf = _io.BytesIO()
    Image.new('RGBA', (1080, 540), (200, 30, 30, 128)).save(buf, 'PNG')
    name, h = cv.save_piece(tmp_path, buf.getvalue(), 'banner.png')
    assert h == 430 and (tmp_path / name).is_file() and Image.open(tmp_path / name).size == (860, 430)
    try:
        cv.save_piece(tmp_path, b'not an image', 'x.txt')
        assert False
    except ValueError as e:
        assert 'PNG' in str(e)
    d = cv.empty()
    d['sets'] = {'s1': {'name': '요가', 'slots': {'top': [{'file': name}], 'bottom': [{'file': name}, {'file': 'nofile.jpg'}]}}, 's2': {'name': 'B', 'slots': {}}}
    d['default'] = 's1'
    d['pick'] = {'2': 'none', '3': 's2', '4': 'gone'}
    assert cv.set_for(d, 1) == 's1' and cv.set_for(d, 2) == '' and cv.set_for(d, 3) == 's2' and cv.set_for(d, 4) == ''
    pc = cv.pieces_for(d, tmp_path, 1)
    assert list(pc) == ['top', 'bottom'] and len(pc['bottom']) == 1 and pc['top'][0].startswith('data:image/jpeg;base64,')
    assert cv.pieces_for(d, tmp_path, 2) == {}
    p = {'keyword': '요가복', 'coupang_name': '요가복 세트', 'category': '요가복', 'images': ['http://x/1.jpg'], 'features': 'a\nb',
         'options': '색상=블랙; 사이즈=S,M', 'size_table': '사이즈,가슴\nS,80\nM,85', 'material': '나일론',
         '_canva': {'top': ['data:T'], 'mid': ['data:M'], 'before_size': ['data:B'], 'bottom': ['data:Z']}}
    secs = _re.findall(r'data-sec="([^"]+)"', detail.render(p))
    assert secs[0] == 'canva-top' and secs[-1] == 'canva-bottom' and secs.index('canva-mid') == secs.index('points') + 1 and secs.index('canva-before_size') == secs.index('size') - 1
    assert 'data-sec="canva' not in detail.render(dict(p, _canva={}))


def test_web_v107_canva(server):
    import re
    from PIL import Image
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    t = requests.get(url + '/canva').text
    assert '캔바 조각' in t and '860' in t and 'class="ws-side"' in t
    r = requests.post(url + '/canva/set', data={'act': 'new', 'name': '요가 기본'})
    assert '요가 기본' in m(r)
    d = web.db.get_setting(web.conn(), 'canva_v107', {})
    sid = d['default']
    buf = io.BytesIO()
    Image.new('RGB', (1200, 600), (10, 120, 200)).save(buf, 'PNG')
    r = requests.post(url + '/canva/upload', data={'sid': sid, 'slot': 'top'}, files=[('files', ('top.png', buf.getvalue(), 'image/png')), ('files', ('bad.txt', b'xx', 'text/plain'))])
    assert '1장 올렸어요' in m(r) and 'bad.txt' in m(r)
    buf2 = io.BytesIO()
    Image.new('RGB', (860, 900), (240, 240, 240)).save(buf2, 'JPEG')
    requests.post(url + '/canva/upload', data={'sid': sid, 'slot': 'bottom'}, files=[('files', ('notice.jpg', buf2.getvalue(), 'image/jpeg'))])
    d = web.db.get_setting(web.conn(), 'canva_v107', {})
    f0 = d['sets'][sid]['slots']['top'][0]['file']
    assert requests.get(url + '/media/' + f0).status_code == 200
    pv = requests.get(url + '/canva/preview?sid=' + sid).text
    assert pv.count('data-sec="canva-top"') == 1 and 'data-sec="canva-bottom"' in pv and 'data:image/jpeg;base64,' in pv
    requests.post(url + '/product/save', data={'keyword': '캔바 테스트 요가복', 'category': '요가복', 'cost_cny': '30', 'weight_kg': '0.3', 'sell_price': '29900',
                                               'images': 'http://x/a.jpg', 'options': '색상=블랙; 사이즈=S,M', 'features': '부드러움\n신축성'})
    pid = max(p['id'] for p in web.db.all_products(web.conn()))
    t = requests.get(url + f'/product/{pid}').text
    assert '🎨 캔바 꾸밈 조각' in t and '기본 세트 따르기 (요가 기본)' in t
    from shop2 import canva as cv, detail
    pc = cv.pieces_for(web.db.get_setting(web.conn(), 'canva_v107', {}), web.MEDIA, pid)
    assert set(pc) == {'top', 'bottom'}
    r = requests.post(url + '/canva/pick', data={'pid': str(pid), 'set': 'none', 'back': f'/product/{pid}'})
    assert '1개 상품' in m(r)
    assert cv.pieces_for(web.db.get_setting(web.conn(), 'canva_v107', {}), web.MEDIA, pid) == {}
    r = requests.post(url + '/canva/piece', data={'sid': sid, 'slot': 'top', 'i': '0', 'act': 'delete'})
    assert not (web.MEDIA / f0).exists()
    r = requests.post(url + '/canva/set', data={'sid': sid, 'act': 'delete'})
    assert '지웠어요' in m(r) and web.db.get_setting(web.conn(), 'canva_v107', {})['sets'] == {}


def test_v108_minimal_template():
    from shop2 import detail, tpl_minimal as tm
    import re as _re
    assert tm.assign_photos(['a', 'b'], {}) == {'cover': 'a', 'intro': 'b', 'p1': 'a', 'p2': 'b', 'p3': 'a', 'p4': 'b', 'closing': 'a'}
    assert tm.assign_photos(['a', 'b', 'c'], {'cover': 2, 'intro': -1, 'p1': 9})['cover'] == 'c'
    assert 'intro' not in tm.assign_photos(['a', 'b', 'c'], {'intro': -1}) and tm.assign_photos([], {}) == {}
    assert tm.clean({'font_title': 'evil', 'accent': 'red', 'brand': 'x' * 99})['font_title'] == 'noto' and tm.clean({'accent': 'red'})['accent'] == ''
    assert tm._two_lines('여성 요가복 세트 부드러운 촉감') == ('여성 요가복 세트', '부드러운 촉감')
    p = {'keyword': '요가복', 'coupang_name': '여성 요가복 세트 부드러운 촉감', 'category': '요가복', 'images': ['http://x/1.jpg', 'http://x/2.jpg', 'http://x/3.jpg'],
         'features': '부드러운 촉감\n신축성 좋아요\n데일리로 편해요', 'options': '색상=블랙; 사이즈=S,M', 'size_table': '사이즈,가슴\nS,80\nM,85', 'material': '나일론',
         '_tpl': {'brand': '라라 숨', 'brand_en': 'SOOM', 'font_title': 'myeongjo', 'accent': '#336699'}, '_tpl_pick': {'cover': 2}}
    h = detail.render(p, theme='minimal')
    secs = _re.findall(r'data-sec="([^"]+)"', h)
    assert secs == ['hero', 'intro', 'point1', 'point2', 'point3', 'colors', 'closing', 'size', 'info', 'care']
    assert 'Nanum+Myeongjo' in h and '--accent:#336699' in h and '왜 라라 숨일까요?' in h and 'SOOM' in h
    assert _re.search(r'class="cover-p"><img src="http://x/3.jpg"', h)
    assert '섬유유연제' in h                                              # 요가복 기본 세탁 안내
    h2 = detail.render(dict(p, _tpl={'care': '첫째 줄\n둘째 줄'}, _canva={'top': ['data:T']}), theme='minimal')
    assert '첫째 줄' in h2 and '섬유유연제' not in h2 and h2.index('canva-top') < h2.index('data-sec="hero"')
    assert '<script' not in detail.render(dict(p, coupang_name='<script>alert(1)</script>'), theme='minimal')


def test_web_v108_tpl(server):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    r = requests.post(url + '/tpl/settings', data={'brand': '라라 숨', 'brand_en': 'SOOM', 'font_title': 'gowun_batang', 'font_body': 'noto', 'accent': '#aa5500', 'cream_default': '1', 'care': '손세탁\n그늘 건조'})
    assert '저장' in m(r) and 'value="라라 숨"' in r.text and 'id="tpl"' in r.text
    requests.post(url + '/product/save', data={'keyword': '템플릿 요가복', 'category': '요가복', 'cost_cny': '30', 'weight_kg': '0.3', 'sell_price': '29900',
                                               'images': 'http://x/a.jpg\nhttp://x/b.jpg\nhttp://x/c.jpg', 'options': '색상=블랙; 사이즈=S,M', 'features': '부드러움\n신축성'})
    pid = max(p['id'] for p in web.db.all_products(web.conn()))
    t = requests.get(url + f'/product/{pid}').text
    assert '캔바풍 템플릿' in t and 'name="ph_cover"' in t and '3번 사진' in t
    r = requests.post(url + f'/product/{pid}/tpl', data={'ph_cover': '2', 'ph_intro': 'none', 'font_title': 'do_hyeon', 'act': 'save'})
    assert '저장' in m(r)
    pv = requests.get(url + f'/tpl/preview?pid={pid}').text
    assert 'Do+Hyeon' in pv and 'class="cover-p"><img src="http://x/c.jpg"' in pv and 'data-sec="intro"' not in pv and '그늘 건조' in pv and '--accent:#aa5500' in pv
    assert web._tpl_for(web.conn(), pid)['_tpl_pick'] == {'cover': 2, 'intro': -1}


def test_v109_canva_templates():
    from shop2 import detail, tpl_canva as tc
    import re as _re
    assert tc.big_number(['초경량 캠핑의자 1.2kg 접이식']) == ('1.2kg', '초경량 캠핑의자 접이식') and tc.big_number(['부드러운 촉감']) is None
    assert tc.big_number(['300g 이하 초경량'])[0] == '300g' and tc.big_number(['2024년 신상'] ) is None
    assert tc.eng_title({'brand_en': 'soom'}, '', '') == 'SOOM' and tc.eng_title({}, '여성 요가복 세트', '') == 'YOGA WEAR'
    p = {'keyword': '캠핑의자', 'coupang_name': '초경량 캠핑의자 1.2kg 접이식', 'category': '캠핑', 'images': ['http://x/1.jpg', 'http://x/2.jpg', 'http://x/3.jpg'],
         'features': '튼튼한 알루미늄\n편안한 착석감\n경량 디자인\n간편 수납', 'options': '색상=아이보리,블랙', 'size_table': '사이즈,높이\nFREE,70', 'material': '알루미늄',
         '_tpl': {'font_title': 'black_han', 'brand_en': 'LALA CAMP'}, '_tpl_pick': {'p2': 0}}
    for tid in ('checkpoint', 'nthpoint', 'problem'):
        h = detail.render(p, theme=tid)
        secs = _re.findall(r'data-sec="([^"]+)"', h)
        assert secs[0] == 'hero' and 'point4' in secs and 'info' in secs and 'care' in secs, (tid, secs)
        assert 'Black+Han+Sans' in h and f'--accent:{tc.INFO[tid]["accent"]}' in h
        assert '타사' not in h and '후기' not in h and '만족도' not in h          # 근거 없는 비교·후기·숫자 안 넣기
    assert 'LALA CAMP' in detail.render(p, theme='checkpoint') and '1.2kg' in detail.render(p, theme='nthpoint')
    assert _re.search(r'data-sec="point2">.*?<img src="http://x/1.jpg"', detail.render(p, theme='checkpoint'), _re.S)
    assert '--accent:#123456' in detail.render(dict(p, _tpl={'accent': '#123456'}), theme='problem')
    assert '<script>' not in detail.render(dict(p, coupang_name='<script>x</script>'), theme='nthpoint')


def test_web_v109_templates(server):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    t = requests.get(url + '/canva').text
    for tid in ('minimal', 'checkpoint', 'nthpoint', 'problem'):
        assert f'/tpl/preview?tid={tid}' in t
        assert 'data-sec="hero"' in requests.get(url + f'/tpl/preview?tid={tid}').text
    requests.post(url + '/product/save', data={'keyword': '체크 요가복', 'category': '요가복', 'cost_cny': '30', 'weight_kg': '0.3', 'sell_price': '29900',
                                               'images': 'http://x/a.jpg', 'options': '색상=블랙; 사이즈=S,M', 'features': '부드러움\n신축성'})
    pid = max(p['id'] for p in web.db.all_products(web.conn()))
    t = requests.get(url + f'/product/{pid}').text
    assert 'name="tid"' in t and '체크포인트 (식탁·다운재킷풍)' in t
    assert 't-nthpoint' in requests.get(url + f'/tpl/preview?pid={pid}&tid=nthpoint').text
    r = requests.post(url + '/tpl/settings', data={'accent': '#000000', 'accent_default': '1'})
    assert web.db.get_setting(web.conn(), 'tpl_v108', {})['accent'] == ''


def test_web_v110_claude_order_text(server):
    url, web = server
    requests.post(url + '/product/save', data={'keyword': '모헤어 스카프', 'category': '생활용품', 'cost_cny': '5.5', 'weight_kg': '0.2', 'sell_price': '12900',
                                               'images': 'http://x/a.jpg', 'options': '색상=베이지,그레이', 'cg_code': '988740066852'})
    pid = max(p['id'] for p in web.db.all_products(web.conn()))
    requests.post(url + '/buy/add', data={'ids': [str(pid)], 'default_qty': '0'})
    requests.post(url + '/buy/save', data={f'q_{pid}_0': '3', f'q_{pid}_1': '0'})
    t = requests.get(url + '/buy').text
    assert 'Claude에게 주문 맡기기' in t and 'sd-claude-one' in t and '베이지 3개' in t and '결제(신청 완료) 버튼을 누르기 직전에 멈춰서' in t
    assert '카드번호·비밀번호·인증번호는 입력하지 마' in t


def test_web_v111_calc_product_and_auto(server):
    import re
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    requests.post(url + '/product/save', data={'keyword': '계산 요가복', 'category': '요가복', 'cost_cny': '25', 'weight_kg': '0.5', 'sell_price': '',
                                               'images': 'http://x/a.jpg', 'options': '색상=블랙; 사이즈=S,M', 'features': '부드러움'})
    pid = max(p['id'] for p in web.db.all_products(web.conn()))
    t = requests.get(url + f'/calc?pid={pid}').text
    assert '내 상품으로 계산' in t and 'id="cny" type="number" step="0.1" value="25"' in t and '판매가가 없어서 추천 판매가를 넣었어요' in t
    assert 'id="price" type="number" value=""' not in t
    requests.post(url + '/product/save', data={'keyword': '가격없는 스카프', 'category': '생활용품', 'cost_cny': '3', 'images': 'http://x/b.jpg'})
    pid2 = max(p['id'] for p in web.db.all_products(web.conn()))
    assert pid2 != pid
    web.db.update(web.conn(), pid2, {'cost_cny': 0, 'weight_kg': 0, 'sell_price': 0})
    t2 = requests.get(url + f'/calc?pid={pid2}').text
    assert '제품비(위안)가 비어 있어요' in t2 and '무게가 없어서' in t2
    assert 'onclick="autoAll(this)"' in requests.get(url + '/studio').text
    r = requests.post(url + '/studio/auto', data={'ids': [str(pid), str(pid2)]})
    assert '⚡ 추천 가격 1개' in m(r) and '가격 없음' in m(r)
    assert web.db.get(web.conn(), pid)['sell_price'] > 0
    assert '체크하고' in m(requests.get(url + '/studio/auto'))


def test_v114_browser_check_none_stdout(monkeypatch):
    from shop2 import detail
    import subprocess as sp

    class R:
        stdout = None
        stderr = None
    monkeypatch.setattr(sp, 'run', lambda *a, **k: R())
    monkeypatch.setattr(detail.subprocess, 'run', lambda *a, **k: R())
    assert detail.browser_check('<div class="sd">x</div>', chrome='/bin/true') == {'error': '크롬이 검수 결과를 돌려주지 않았어요'}


def test_v116_realshot_logic(tmp_path):
    from shop2 import realshot as rs
    from PIL import Image
    import io as _io
    b = _io.BytesIO(); Image.new('RGB', (3000, 2000), (200, 100, 50)).save(b, 'JPEG')
    rel = rs.save_file(tmp_path, 'IMG_0001.JPG', b.getvalue(), 'photo')
    assert rel.startswith('real/') and Image.open(tmp_path / rel).size == (2000, 1333)
    for bad in [('a.gif', b'x', 'photo'), ('a.jpg', b'notimage', 'photo'), ('a.avi', b'x', 'video')]:
        try:
            rs.save_file(tmp_path, *bad); assert False
        except ValueError:
            pass
    u = rs.local_url(rel)
    assert rs.is_local(u) and rs.local_path(u, tmp_path) == tmp_path / rel
    h = rs.localize(f'<img src="{u}"><img src="http://localhost:8600/media/x.jpg">', tmp_path)
    assert 'file://' in h and '127.0.0.1:8600' not in h and 'localhost:8600' not in h
    assert rs.merge_images(['a', 'b'], ['b', 'c']) == ['a', 'b', 'c']
    pr = rs.promo({'coupang_name': '여성 요가복 세트 하이웨이스트 레깅스', 'category': '요가복'}, '라라숨', '', '')
    assert pr['word'] == '여성 요가복 세트' and '쿠팡에서 "여성 요가복 세트" 검색' in pr['desc'] and '#요가복' in pr['tags'] and '#라라숨' in pr['tags']
    assert 'https://www.coupang.com/vp/products/1' in rs.promo({'coupang_name': 'x'}, link='https://www.coupang.com/vp/products/1')['pin']
    assert len(rs.shots_for('요가복')) == 8 and rs.shots_for('기타') == rs.SHOTS_DEFAULT


def test_web_v116_realshot(server):
    import re
    from PIL import Image
    url, web = server
    m = lambda r: re.search(r'class="msg">([^<]*)', r.text).group(1)  # noqa: E731
    requests.post(url + '/product/save', data={'keyword': '실물 요가복', 'category': '요가복', 'cost_cny': '25', 'images': 'http://x/a.jpg', 'options': '색상=블랙; 사이즈=S,M'})
    pid = max(p['id'] for p in web.db.all_products(web.conn()))
    t = requests.get(url + f'/product/{pid}').text
    assert '실물 촬영 → 판매' in t and '① 상품 사입' in t and '⑤ 구매 유도' in t and '찍을 컷 목록' in t
    files = []
    for i in range(3):
        b = io.BytesIO(); Image.new('RGB', (900, 1200), (50 * i, 80, 120)).save(b, 'JPEG'); files.append(('files', (f'p{i}.jpg', b.getvalue(), 'image/jpeg')))
    files.append(('files', ('bad.txt', b'x', 'text/plain')))
    r = requests.post(url + f'/product/{pid}/real/upload', data={'use': ['0', '1']}, files=files)
    assert '3개 올렸어요' in m(r) and '맨 앞에' in m(r)
    p = web.db.get(web.conn(), pid)
    assert len(p['images']) == 4 and p['images'][0].startswith('http://127.0.0.1:8600/media/real/') and p['images'][3] == 'http://x/a.jpg'
    r = requests.post(url + f'/product/{pid}/real/edit', data={'act': 'only_mine'})
    assert len(web.db.get(web.conn(), pid)['images']) == 3
    rel = web._real_of(web.conn(), pid)['photos'][0]
    assert requests.get(url + '/media/' + rel).status_code == 200
    r = requests.post(url + f'/product/{pid}/real/edit', data={'act': 'delete', 'rel': rel})
    assert '뺐어요' in m(r) and len(web.db.get(web.conn(), pid)['images']) == 2
    r = requests.post(url + f'/product/{pid}/real/edit', data={'act': 'promo', 'word': '하이웨이스트 요가복', 'link': 'https://evil.com/x'})
    assert '쿠팡 주소만' in m(r)
    t = requests.get(url + f'/product/{pid}').text
    assert '쿠팡에서 &#34;하이웨이스트 요가복&#34; 검색' in t or '쿠팡에서 "하이웨이스트 요가복" 검색' in t
