"""v27: 1688·쿠팡 비교 · 차이나꾹 발주 장부 · 로켓그로스 입고·재고 · AI 고객센터 · 중복 방지 · 테스트 모드 · 백업."""
import json, os, sys
from datetime import datetime, timedelta
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import compare, cs, orders_cg, rocketgrowth as rg, coupang_upload as cu, autopilot as ap, bridge, gpt
from sourcing import DEFAULTS


def test_compare_similarity_and_summary(tmp_path):
    a = '여성 요가복 세트 상하의 2종 XL'
    assert compare.similarity(a, '여성 요가복 상하의 세트 2종 블랙 XL', {'사이즈': ['XL']}) >= 70
    assert compare.similarity(a, '남성 등산화 방수') < 30
    assert compare.similarity('양말 5켤레 10개입', '양말 3개입') < compare.similarity('양말 10개입', '양말 10개입 면')
    compare.remember_cards(tmp_path / 'c.json', '요가복', [{'id': '1', 'title': '여성 요가복 상하의 세트 2종', 'price': 19900, 'reviews': 120, 'rocket': True},
                                                         {'id': '2', 'title': '남성 등산화', 'price': 59000, 'reviews': 9},
                                                         {'id': 'x', 'title': 'bad'}])
    c = compare.cards_for(tmp_path / 'c.json', '요가 복')
    assert len(c['cards']) == 2
    rows, sm = compare.compare(a, None, c['cards'], 22000)
    assert rows[0]['id'] == '1' and rows[0]['판정'] == '유사' and sm['유사 상품 수'] == 1 and sm['유사 최저가'] == 19900
    assert sm['내 가격 위치'] == '유사 상품 1/1개가 더 쌈'


def test_bridge_price_saves_competitor_cards(tmp_path):
    code, _ = bridge.handle('/price', {'keyword': '요가복', 'summary': {'rec': 18900, 'median': 19900},
                                       'cards': [{'id': '11', 'title': '요가복 세트', 'price': 19900, 'reviews': 3}]}, tmp_path)
    assert code == 200 and compare.cards_for(tmp_path / 'coupang_cards.json', '요가복')['cards'][0]['상품명'] == '요가복 세트'


def test_orders_estimate_duplicate_and_status(tmp_path):
    p = tmp_path / 'o.json'
    s = dict(DEFAULTS, cg_fee_pct=5)
    e = orders_cg.estimate(30, 10, s)
    assert e['상품가'] == round(30 * 205.27 * 10) and e['대행 수수료'] == round(30 * 205.27 * 10 * 0.05) and e['개당 원가'] * 10 <= e['예상 총비용'] + 10
    it = {'상품명': '요가복', '상품 주소': 'https://1688.domeggook.com/g?no=1#sd-order', '옵션': '블랙/XL', '수량': 10, '단가(위안)': 30}
    o = orders_cg.add(p, it, s)
    assert o['상태'] == '신청서 작성' and o['상품 주소'].endswith('no=1')
    with pytest.raises(ValueError):
        orders_cg.add(p, it, s)                                     # 중복 발주 방지
    orders_cg.add(p, dict(it, 옵션='그레이/XL'), s)                  # 다른 옵션은 OK
    orders_cg.add(p, it, s, force=True)
    orders_cg.update(p, o['발주ID'], state='결제 완료', **{'실제 견적(원)': 81000})
    r = next(x for x in orders_cg.load(p) if x['발주ID'] == o['발주ID'])
    assert r['상태'] == '결제 완료' and r['실제 견적(원)'] == 81000 and '사장님 입력' in r['확인 방법']
    assert orders_cg.summary(orders_cg.load(p))['결제 완료'] == 1


def test_rocketgrowth_flow_and_alerts(tmp_path):
    p = tmp_path / 'rg.json'
    order = {'발주ID': 'O1', '상품명': '요가복', '수량': 10}
    assert rg.from_order(p, order, '777') and rg.from_order(p, order) is None   # 같은 발주는 한 번만
    rg.update(p, 'O1', 단계='발송')
    al = {k for k, _, _ in rg.alerts(rg.load(p))}
    assert '입고 번호 누락' in al and '입고 준비 미완' in al
    rg.update(p, 'O1', 단계='판매 가능', **{'입고 신청 번호': 'IB1', '실제 입고 수량': 9, '판매 가능 재고': 3, '체크': {c: True for c in rg.CHECKLIST}})
    al = {k for k, _, _ in rg.alerts(rg.load(p), low_stock=5)}
    assert al == {'재고 부족', '입고 수량 불일치'}
    rows = rg.load(p)
    rows[0]['단계'] = '입고 처리 중'
    rows[0]['마지막 확인'] = (datetime.now() - timedelta(days=4)).strftime('%Y-%m-%d %H:%M')
    assert any(k == '확인 필요' for k, _, _ in rg.alerts(rows))
    assert rg.summary(rows)['입고 처리 중'] == 1


def test_cs_classify_check_and_templates():
    assert cs.classify('XL 사이즈 있나요?') == ('사이즈·색상', True)
    assert cs.classify('불량이라 환불해 주세요')[0].startswith('⛔')
    assert cs.classify('배송 언제 와요?') == ('배송 상태', False)
    assert cs.check_reply('보상해 드릴게요') and cs.check_reply('') and not cs.check_reply('안녕하세요, 감사합니다.')
    assert cs.check_reply('내일 도착합니다')
    assert cs.template_reply('사이즈·색상', None) is None                       # 근거 없으면 답 안 지어냄
    assert 'XL' in cs.template_reply('사이즈·색상', {'옵션': {'사이즈': ['L', 'XL']}})
    assert cs.template_reply('재고', {'판매 가능 재고': None}) is None


def _inq(iid, text, kind='상품 문의', pid='77'):
    return {'문의ID': iid, '종류': kind, '내용': text, '상품ID': pid, '문의 시각': datetime.now().strftime('%Y-%m-%dT%H:%M')}


def test_cs_process_auto_safe_only_dedupe_and_kill_switch(tmp_path):
    p = tmp_path / 'cs.json'
    qs = [_inq('1', 'XL 사이즈 있나요?'), _inq('2', '불량이라 환불해주세요'), _inq('3', '교환 어떻게 해요?'),
          _inq('4', '사이즈 문의', kind='고객센터 문의'), _inq('5', '이거 좋아요?')]
    assert cs.ingest(p, qs) == 5 and cs.ingest(p, qs) == 0                 # 중복 문의는 한 번만
    facts = {'옵션': {'사이즈': ['L', 'XL']}}
    sent = []
    ctx = {'facts': lambda pid: facts, 'gpt': None, 'send': lambda i, c: sent.append(i), 'live': True}
    r = cs.process(p, ctx, {'cs_auto': True})
    d = cs.load(p)
    assert sorted(sent) == ['1', '3'] and r['자동 발송'] == 2
    assert d['2']['상태'] == '사람 확인' and d['4']['상태'] == '사람 확인' and d['5']['상태'] == '사람 확인'
    cs.process(p, ctx, {'cs_auto': True})
    assert sorted(sent) == ['1', '3']                                          # 다시 돌려도 중복 발송 없음
    with pytest.raises(ValueError):
        cs.manual_send(p, '1', '다시', ctx)                                     # 이미 답변 → 수정 불가
    # 테스트 모드: 보내지 않음
    p2 = tmp_path / 'cs2.json'
    cs.ingest(p2, [_inq('9', 'XL 사이즈 있나요?')])
    sent2 = []
    cs.process(p2, dict(ctx, live=False, send=lambda i, c: sent2.append(i)), {'cs_auto': True})
    assert sent2 == [] and cs.load(p2)['9']['상태'] == '테스트 발송'
    # 연속 실패 2번 → 자동응답 끔
    p3 = tmp_path / 'cs3.json'
    cs.ingest(p3, [_inq('a', 'XL 사이즈 있나요?'), _inq('b', '색상 뭐 있어요?'), _inq('c', '사이즈 있나요')])
    def boom(i, c):
        raise RuntimeError('HTTP 500')
    r3 = cs.process(p3, dict(ctx, send=boom), {'cs_auto': True})
    assert r3['자동응답 꺼짐'] and r3['실패'] == 2 and cs.load(p3)['c']['상태'] == '미처리'
    assert cs.counts(cs.load(p3))['미처리'] == 3


def test_cs_api_calls_shape():
    calls = []
    def send(method, path, params, body, creds):
        calls.append((method, path, params, body))
        return {'data': {'content': [{'inquiryId': 5, 'content': 'XL?', 'sellerProductId': 9, 'inquiryAt': '2026-11-13T10:00:00'}]}}
    q = cs.fetch_online(('a', 'b', 'A1'), send)
    assert q[0]['문의ID'] == '5' and q[0]['상품ID'] == '9' and calls[0][2]['answeredType'] == 'NOANSWER'
    cs.send_reply(('a', 'b', 'A1'), send, '5', '안녕하세요', 'wing')
    assert calls[-1][0] == 'POST' and calls[-1][1].endswith('/onlineInquiries/5/replies') and calls[-1][3]['replyBy'] == 'wing'


def test_gpt_cs_answer_refuses_without_basis():
    class R:
        status_code = 200
        def __init__(self, d): self.d = d
        def json(self): return self.d
    class S:
        def __init__(self, d): self.d = d
        def post(self, url, **k): return R({'choices': [{'message': {'content': json.dumps(self.d, ensure_ascii=False)}}]})
    assert gpt.cs_answer('소재?', '특징·사용법', {}, 'k', session=S({'답변': '면 100%', '근거있음': False})) is None
    assert gpt.cs_answer('XL?', '사이즈·색상', {'옵션': 1}, 'k', session=S({'답변': 'XL 있어요', '근거있음': True})) == 'XL 있어요'


def test_upload_duplicate_skip_validate_and_auto_conditions(tmp_path):
    log = tmp_path / 'log.json'
    log.write_text(json.dumps([{'id': 'P1', '결과': '성공'}]), encoding='utf-8')
    r = cu.upload([('P1', {})], ('a', 'b', 'c'), log, approved=True)
    assert r[0]['결과'] == '건너뜀'
    assert 'items 비어 있음' in cu.validate({'requested': False})
    assert cu.validate({'requested': True, 'items': [{}]})
    job = {'목록 정보': {'분류': '🟢 우선 검토'}, 'plan': {'x': 1}, 'category': {'code': 1}, '이미지_권한_확인': True}
    assert ap.auto_upload_ok(job, {'확인필요': ''}, {}, [{'결과': '성공'}]) == (True, [])
    ok, why = ap.auto_upload_ok(dict(job, 이미지_권한_확인=False), {'확인필요': '소재'}, {}, [])
    assert not ok and len(why) == 3
