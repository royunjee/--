"""v25: 원클릭 자동화 · GPT(가짜 응답) · 구매 의도 분석 · 성과·개선안 · 상세 수집 보관."""
import base64, json, os, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import autopilot as ap
import bridge
import collected
import gpt
import kwlab
import perf
import detailpage as dp

ROW = {'키워드': '중년 여성 요가복', '주소': 'https://1688.domeggook.com/goods/view?no=1', '원본': 'https://detail.1688.com/offer/1.html',
       '상품명': '중년 여성 요가복 세트', '1688가(¥)': 30, '판매가': 25000, '사진': 'https://img/a.jpg', 'MOQ': '미확인',
       '총원가': 12000, '1개당 순이익': 6000, '마진율(%)': 24, '분류': '🟡 추가 검토', '총점': 60, '신뢰도': '중간'}
COL = {'title': '중년 여성 요가복 세트', 'cny': 30, 'krw': None, 'options': {'색상': ['블랙', '그레이'], '사이즈': ['L', 'XL']},
       'shipping': ['배송비 3,000원'], 'moq': 2, 'images': ['https://img/1.jpg', 'https://img/2.jpg'], 'orig': ''}
PLAN = {'쿠팡상품명': '중년 여성 요가복 세트 하이웨스트', '컨셉': '편한 출근룩', '타깃': '40~50대 여성', '검색키워드': ['중년요가복', '여성요가복세트'],
        '핵심특징': ['세트 구성'], '헤드카피': '편하게', '서브카피': '매일', '특징설명': [{'제목': 'a', '설명': 'b'}], '사용추천': ['요가'], '확인필요': ['소재']}


def ctx(col=None, gpt_plan=None, open_ok=True, prep=None, calls=None):
    calls = calls if calls is not None else []
    saved = {}
    return {'collected': lambda u: col, 'open_collect': lambda u: calls.append(u) or open_ok,
            'naver': lambda k: [{'키워드': '중년여성요가복', '월 검색수 합계': 3000, '경쟁정도': '낮음'},
                                {'키워드': '중년여성요가복세트', '월 검색수 합계': 900, '경쟁정도': '낮음'},
                                {'키워드': '요가복추천', '월 검색수 합계': 5000, '경쟁정도': '중간'}],
            'prices': {}, 'analyze': lambda j, c: {'판매가': 25000, '순이익': 6000}, 'gpt': lambda f, a: gpt_plan,
            'render': dp.render_html, 'save_ready': lambda r: saved.update({r['id']: r}), 'coupang_prepare': lambda r: prep,
            '_saved': saved, '_calls': calls}


def test_one_click_flow_waits_for_collect_then_runs_to_approval(tmp_path):
    p = tmp_path / 'jobs.json'
    jid = ap.create(p, ROW)
    jobs = ap.load(p)
    c = ctx(col=None, gpt_plan=PLAN, prep={'category': {'code': 123, 'name': '요가복'}})
    ap.advance(jobs[jid], c)
    j = jobs[jid]
    assert j['steps']['collect']['상태'] == ap.WAIT and c['_calls'] == [ROW['주소']]
    assert j['steps']['analyze']['상태'] == ap.DONE and j['steps']['detail']['상태'] == ap.TODO   # 수집 끝나야 상세페이지
    c2 = ctx(col=COL, gpt_plan=PLAN, prep={'category': {'code': 123, 'name': '요가복'}})
    ap.advance(j, c2)
    assert [j['steps'][k]['상태'] for k, _ in ap.STEPS] == [ap.DONE, ap.DONE, ap.DONE, ap.DONE, ap.DONE, ap.NEED, ap.TODO]
    assert any(r['단계'] == 'detail' and r['결과'] == '성공' for r in j['기록']) and all('걸린 시간(ms)' in r for r in j['기록'])
    row = c2['_saved'][jid]
    assert row['옵션'] == '색상=블랙,그레이; 사이즈=L,XL' and row['대표이미지'] == 'https://img/1.jpg' and row['판매가'] == 25000
    assert row['쿠팡상품명'] == PLAN['쿠팡상품명'] and '소재' in row['확인필요'] and 'MOQ 미확인' not in row['확인필요']
    assert j['category']['code'] == 123 and '<h1' in j['html']
    assert len(c2['_calls']) == 0                                   # 이미 요청한 수집은 다시 안 엶


def test_no_gpt_no_mac_no_coupang_is_honest(tmp_path):
    p = tmp_path / 'jobs.json'
    jid = ap.create(p, ROW)
    j = ap.load(p)[jid]
    c = ctx(col=None, gpt_plan=None, open_ok=False, prep=None)
    ap.advance(j, c)
    assert j['steps']['collect']['상태'] == ap.ERR and '목록 정보로 계속' in j['steps']['collect']['메모']
    assert j['steps']['detail']['상태'] == ap.BLOCK and j.get('manual_prompt')      # 무료 복사 방식 안내
    f = ap.facts(j, None)
    assert f['옵션'] is None and f['배송 조건'] is None and '옵션' in ap.unknowns(f)   # 지어내지 않음
    j['plan'] = PLAN
    j['steps']['detail']['상태'] = ap.TODO
    ap.advance(j, c)
    assert j['steps']['coupang']['상태'] == ap.BLOCK and j['steps']['upload']['상태'] == ap.NEED
    row = c['_saved'][jid]
    assert row['옵션'] == '' and '옵션 미확인' in row['확인필요'] and '배송 조건 미확인' in row['확인필요']
    assert ap.ready_issues(row, {'cp_wing_id': ''}) == ['WING 아이디 미입력 (🚀 마켓 상품 등록 → 기본 정보)']


def test_gpt_error_is_not_retried_automatically(tmp_path):
    p = tmp_path / 'jobs.json'
    jid = ap.create(p, ROW)
    j = ap.load(p)[jid]
    n = []
    def boom(f, a):
        n.append(1); raise gpt.GPTError('HTTP 429')
    c = ctx(col=COL)
    c['gpt'] = boom
    ap.advance(j, c); ap.advance(j, c)
    assert j['steps']['detail']['상태'] == ap.ERR and len(n) == 1           # 비용 보호


class R:
    def __init__(self, code, data):
        self.status_code, self._d = code, data

    def json(self):
        return self._d


class S:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def post(self, url, **k):
        self.calls.append((url, k))
        return self.resp


def test_gpt_plan_chat_image_and_budget(tmp_path):
    body = json.dumps(dict(PLAN, 쿠팡상품명='A'), ensure_ascii=False)
    s = S(R(200, {'choices': [{'message': {'content': body}}]}))
    plan = gpt.make_plan({'상품명': 'x', '옵션': None}, {'키워드': 'k'}, 'sk-test', session=s)
    sent = json.loads(s.calls[0][1]['data'].decode('utf-8'))
    assert plan['쿠팡상품명'] == 'A' and sent['response_format'] == {'type': 'json_object'} and '지어내지' in sent['messages'][0]['content']
    assert '"옵션"' not in sent['messages'][1]['content']                        # 모르는 값은 GPT에 안 보냄
    s2 = S(R(200, {'choices': [{'message': {'content': json.dumps({'답변': '짧게 바꿨어요', '기획': dict(PLAN, 헤드카피='짧게')}, ensure_ascii=False)}}]}))
    r = gpt.chat_edit(PLAN, {}, [], '헤드카피 짧게', 'sk-test', session=s2)
    assert r['답변'] == '짧게 바꿨어요' and r['기획']['헤드카피'] == '짧게'
    s3 = S(R(200, {'data': [{'b64_json': base64.b64encode(b'PNG').decode()}]}))
    assert gpt.edit_image(b'raw', '배경 흰색', 'sk-test', session=s3) == b'PNG'
    assert s3.calls[0][1]['data']['model'] == gpt.DEFAULT_IMAGE_MODEL and '바꾸지 말고' in s3.calls[0][1]['data']['prompt']
    bad = S(R(401, {'error': {'message': 'bad key sk-test'}}))
    with pytest.raises(gpt.GPTError) as e:
        gpt.make_plan({}, {}, 'sk-test', session=bad)
    assert 'sk-test' not in str(e.value)
    sp = tmp_path / 'spend.json'
    gpt.charge(sp, 30, 50)
    with pytest.raises(gpt.GPTError):
        gpt.charge(sp, 30, 50)
    assert gpt.spent(sp) == 30


def test_intent_and_analysis():
    assert kwlab.intent('중년 여성 요가복 세트')[0] == '구매 의도 높음'
    assert kwlab.intent('요가복 추천')[0] == '정보 탐색'
    assert kwlab.intent('젝시믹스 레깅스')[0].startswith('⚠️')
    a = kwlab.analyze('중년여성요가복', [{'키워드': '중년여성요가복', '월 검색수 합계': 3000, '경쟁정도': '낮음', '월 클릭수': 40},
                                    {'키워드': '중년여성요가복세트', '월 검색수 합계': 900, '경쟁정도': '낮음'},
                                    {'키워드': '중년여성요가복추천', '월 검색수 합계': 2000, '경쟁정도': '중간'},
                                    {'키워드': '중년여성요가복젝시믹스', '월 검색수 합계': 2000, '경쟁정도': '중간'}],
                      {'중년여성요가복': {'중간 가격': 22000, '리뷰 중간값': 80}}, {'순이익': 5000})
    assert a['월 검색수'] == 3000 and a['쿠팡 리뷰 중간값'] == 80 and a['수익'] == {'순이익': 5000}
    assert [x['키워드'] for x in a['롱테일']] == ['중년여성요가복세트', '중년여성요가복추천']   # 브랜드 제외, 구매 의도 높은 것 먼저
    assert kwlab.analyze('x', [], {})['데이터'].startswith('미연결')


def test_option_text_and_collected_store(tmp_path):
    assert ap.option_text({'颜色分类': ['黑色'], '尺码': ['L', 'X,L']}) == '색상=黑色; 사이즈=L,X L'
    p = tmp_path / 'c.json'
    assert not collected.remember(p, 'https://a/1#sd-collect', {'title': '', 'cny': None})
    assert collected.remember(p, 'https://a/1#sd-collect', {'title': 'T', 'cny': 3, 'images': ['javascript:x', 'https://i/1.jpg'], 'options': {'색상': []}})
    c = collected.get(p, 'https://a/1')
    assert c['images'] == ['https://i/1.jpg'] and c['options'] == {} and c['수집 시각']


def test_bridge_product_and_rank(tmp_path):
    assert bridge.handle('/product', {'url': 'https://a/1#sd-collect', 'data': {'title': 'T', 'krw': 5000}}, tmp_path)[0] == 200
    assert bridge.handle('/product', {'url': 'https://a/2', 'data': {}}, tmp_path)[0] == 400
    assert bridge.handle('/rank', {'keyword': 'k', 'productId': '333', 'rank': 3, 'total': 36}, tmp_path)[0] == 200
    assert bridge.handle('/rank', {'keyword': 'k', 'productId': 'x'}, tmp_path)[0] == 400
    log = json.loads((tmp_path / 'automation_log.json').read_text(encoding='utf-8'))
    assert [r['job'] for r in log] == ['collect', 'collect', 'rank'] and log[1]['실패'] == 1


def test_perf_orders_and_suggestions():
    def send(method, path, params, body, creds):
        if params['status'] == 'ACCEPT':
            return {'data': [{'orderItems': [{'sellerProductId': 77, 'shippingCount': 2, 'orderPrice': 50000}]}]}
        return {'data': []}
    o = perf.orders_by_product(('a', 'b', 'A1'), send=send)
    assert o == {'77': {'판매 수량': 2, '매출(원)': 50000, '주문 건수': 1}}
    an = {'롱테일': [{'키워드': '중년여성요가복세트', '구매 의도': '구매 의도 높음'}]}
    sug = perf.suggestions([{'날짜': 'd', '키워드': '요가복', '순위': None, '확인 상품 수': 36}], {'판매 수량': 0}, {'중간 가격': 20000}, 25000, an)
    assert sug[0][0] == '높음' and '중년여성요가복세트' in sug[0][1] and any('15%' in x[1] for x in sug) and sug[-1][0] == '정보'
    sug2 = perf.suggestions([{'날짜': 'd', '키워드': '요가복', '순위': 5, '확인 상품 수': 36}], {'판매 수량': 0}, None, None, an)
    assert any('안 팔려요' in x[1] for x in sug2)
    assert perf.rank_url('요가 복', 333).endswith('#sd-rank=333')
