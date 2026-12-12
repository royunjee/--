"""v22: 실전 순이익 계산기 · 100점 평가 · 키워드 분석실 · 쿠팡 등록(승인·임시저장) · 메뉴."""
import json, os, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profit as pf
import scoring
import kwlab
import kwimport as kwi
import coupang_upload as cu
import menus
from sourcing import DEFAULTS


def test_profit_matches_example_and_reverse():
    r = pf.calc(19000, 6500, 1600, 2800, 11, 800, 600, 0)
    assert r['순이익'] == 4610 and r['이익률(%)'] == 24.3
    need = pf.price_for_target(6500, 1600, 2800, 11, 800, 600, 0, target_profit=5000)
    assert pf.calc(need, 6500, 1600, 2800, 11, 800, 600, 0)['순이익'] >= 5000
    assert pf.calc(need - 100, 6500, 1600, 2800, 11, 800, 600, 0)['순이익'] < 5000
    need2 = pf.price_for_target(6500, 1600, 2800, 11, 800, 600, 0, target_profit=5000, target_margin=25)
    assert pf.calc(need2, 6500, 1600, 2800, 11, 800, 600, 0)['이익률(%)'] >= 25
    v = pf.calc(19000, 6500, 1600, 2800, 11, 800, 600, 0, vat_mode=1)
    assert v['부가세 납부(추정)'] > 0 and v['순이익'] < 4610
    nv = pf.price_for_target(6500, 1600, 2800, 11, 800, 600, 0, vat_mode=1, target_profit=5000)
    assert pf.calc(nv, 6500, 1600, 2800, 11, 800, 600, 0, vat_mode=1)['순이익'] >= 5000
    assert pf.price_for_target(1000, fee_pct=50, target_margin=60) is None


def test_classify():
    assert pf.classify(6000, 30)[0] == '🟢 우선 검토'
    assert pf.classify(4000, 30)[0] == '🟡 추가 검토'
    assert pf.classify(6000, 12)[0] == '⚪ 보류'
    assert pf.classify(-100, -1)[0] == '🔴 제외'
    assert pf.classify(None, None)[0] == '⚪ 보류'
    assert pf.classify(9000, 40, risky=True)[0] == '🔴 제외'
    assert pf.classify(4000, 30, {'p1_profit': 3000})[0] == '🟢 우선 검토'


def test_score_caps_without_data_and_flags_risk():
    full = scoring.score('중년 여성 요가복', '요가복 세트', 8000, 20, '중간', {'리뷰 중간값': 80, '광고 비중(%)': 10, '최저가': 9000, '최고가': 30000},
                         6000, 30, 5000, 5, True)
    assert full['신뢰도'] == '높음' and full['총점'] > 70
    thin = scoring.score('요가복', '', None, None, None, None, None, None)
    assert thin['신뢰도'] == '낮음' and thin['총점'] <= 50 and '자료 없음' in thin['근거']
    kid = scoring.score('어린이 장난감', '', 8000, None, '낮음', None, 6000, 30, 5000, 3, True)
    assert kid['위험'] and kid['안정성 점수'] < 10
    big = scoring.score('요가복', '', 500000)
    assert big['수요 점수'] < 25


def test_kwlab_merge_and_longtails(tmp_path):
    naver = [{'키워드': '요가복', '월 검색수 합계': 90000, '경쟁정도': '높음', '월 클릭수': 300},
             {'키워드': '중년여성요가복', '월 검색수 합계': 4000, '경쟁정도': '낮음', '월 클릭수': 50},
             {'키워드': '요가매트', '월 검색수 합계': 20000, '경쟁정도': '중간'}]
    assert [r['키워드'] for r in kwlab.longtails(naver, '요가복')] == ['중년여성요가복']
    tools = kwi.merge_tool([], [{'키워드': '중년 여성 요가복', '검색량': 3800, '상품수': 1200}], '아이템스카우트')
    tools = kwi.merge_tool(tools, [{'키워드': '빅사이즈 레깅스', '검색량': 5000}], '셀러라이프')
    tools = kwi.merge_tool(tools, [{'키워드': '중년 여성 요가복', '검색량': 3900}], '아이템스카우트')   # 같은 툴은 교체
    assert len(tools) == 2
    prices = {'중년여성요가복': {'판매가': 19000, '중간 가격': 19900, '리뷰 중간값': 60, '광고 비중(%)': 15, '출처': '쿠팡 분석', 'date': '2026-11-12'}}
    m = kwlab.merge(naver, tools, prices, {})
    top = next(r for r in m if kwlab.norm(r['키워드']) == '중년여성요가복')
    assert top['네이버 월검색'] == 4000 and top['툴 검색량'] == 3900 and top['쿠팡 리뷰 중간값'] == 60
    assert top['데이터 신뢰도'] == '높음' and '아이템스카우트' in top['출처'] and '네이버 검색광고' in top['출처']
    assert m[0]['키워드'] == top['키워드']
    kwlab.save(tmp_path / 'lab.json', '요가복', naver)
    assert len(kwlab.load_all_rows(tmp_path / 'lab.json')) == 3


def test_kwimport_more_columns():
    rows = kwi.from_rows([['키워드', '월간 검색수', '검색량 증가율', '상품수', '경쟁강도'], ['중년 요가복', '3,800', '12', '1,200', '낮음']])
    assert rows[0]['검색량'] == 3800 and rows[0]['증가율'] == 12 and rows[0]['상품수'] == 1200 and rows[0]['경쟁강도'] == '낮음'


ITEM = {'id': 'P1', '쿠팡상품명': '중년 여성 요가복 세트', '판매가': 19000, '검색어(태그)': '요가복,중년요가복',
        '옵션': '색상=블랙,그레이; 사이즈=L,XL', '대표이미지': 'https://cbu01.alicdn.com/a.jpg', '상세HTML': '<div>상세</div>'}
OUT = {'code': 111, 'name': '집'}
RET = {'code': '222', 'name': '반품지', 'zip': '12345', 'addr': '서울', 'addr2': '1층', 'phone': '010-0000-0000'}


def test_build_payload_is_temp_save_with_options():
    meta = {'noticeCategories': [{'noticeCategoryName': '의류', 'noticeCategoryDetailNames': [
        {'noticeCategoryDetailName': '제품 소재'}, {'noticeCategoryDetailName': '제조국'}, {'noticeCategoryDetailName': '제조자, 수입품의 경우 수입자를 함께 표기'}]}]}
    s = dict(DEFAULTS, cp_maker='로윤지 상점')
    b = cu.build_payload(ITEM, s, 'A00813209', 'wingid', OUT, RET, 12345, cu.notices_from_meta(meta, s))
    assert b['requested'] is False and b['vendorId'] == 'A00813209' and b['displayCategoryCode'] == 12345
    assert len(b['items']) == 4 and b['items'][0]['attributes'] == [{'attributeTypeName': '색상', 'attributeValueName': '블랙'},
                                                                  {'attributeTypeName': '사이즈', 'attributeValueName': 'L'}]
    n = {x['noticeCategoryDetailName']: x['content'] for x in b['items'][0]['notices']}
    assert n['제조국'] == '중국' and n['제품 소재'] == '상세페이지 참조' and '로윤지' in n['제조자, 수입품의 경우 수입자를 함께 표기']
    assert b['returnCenterCode'] == '222' and b['outboundShippingPlaceCode'] == 111 and b['deliveryChargeType'] == 'FREE'
    with pytest.raises(ValueError):
        cu.build_payload(dict(ITEM, 대표이미지=''), s, 'A', 'w', OUT, RET, 1, [])
    assert cu.parse_options('블랙, 그레이') == []


class FakeResp:
    def __init__(self, code, data):
        self.status_code, self._d = code, data

    def json(self):
        return self._d


class FakeSession:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def post(self, url, headers=None, data=None, timeout=None):
        self.calls.append((url, json.loads(data.decode('utf-8')), headers))
        return self.resp


def test_upload_needs_approval_and_tests_one_first(tmp_path):
    log = tmp_path / 'log.json'
    creds = ('AK', 'SK', 'A00813209')
    body = cu.build_payload(ITEM, DEFAULTS, 'A00813209', 'w', OUT, RET, 1, [])
    with pytest.raises(PermissionError):
        cu.upload([('P1', body)], creds, log, approved=False, session=FakeSession(None))
    with pytest.raises(PermissionError):
        cu.upload([('P1', body), ('P2', body)], creds, log, approved=True, session=FakeSession(None))
    bad = FakeSession(FakeResp(400, {'code': 'ERROR', 'message': 'SK 키 오류'}))
    r = cu.upload([('P1', body)], creds, log, approved=True, session=bad)
    assert r[0]['결과'] == '실패' and 'SK' not in r[0]['오류'] and '***' in r[0]['오류']
    ok = FakeSession(FakeResp(200, {'code': 'SUCCESS', 'data': 1234567}))
    r = cu.upload([('P1', body)], creds, log, approved=True, session=ok)
    assert r[0]['결과'] == '성공' and r[0]['쿠팡 상품ID'] == 1234567
    url, sent, headers = ok.calls[0]
    assert url.endswith(cu.CREATE_PATH) and sent['requested'] is False and headers['Authorization'].startswith('CEA ')
    r = cu.upload([('P2', body), ('P3', body)], creds, log, approved=True, session=ok)   # 시험 성공 후엔 여러 개 가능
    assert len(r) == 2 and len(cu.load_log(log)) == 4


def test_menus_cover_all_pages():
    import re
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app.py'), encoding='utf-8').read()
    pages = set(re.findall(r"page == '([^']+)'", src))
    subs = {p for v in menus.MENUS.values() for p in v}
    assert pages == menus.all_pages() | set(menus.HIDDEN) and not (menus.all_pages() & set(menus.HIDDEN)) and len(menus.MAIN) == 3
    assert all(p in menus.all_pages() for v in menus.MAIN.values() for p in v) and list(menus.MENUS)[0] == '🏠 홈 대시보드'
