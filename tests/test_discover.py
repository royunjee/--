"""v23: 키워드 없이 자동 발굴 · 타깃 롱테일 우선 · 7일 저장본 재사용 · 호출 한도 · 어제와 비교 · 상태 표시."""
import os, sys
from datetime import date, timedelta
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import discover
import quota
import status


def stats(seeds, creds):
    base = seeds[0].replace(' ', '')
    return [{'키워드': base, '월 검색수 합계': 90000, '경쟁정도': '높음'},
            {'키워드': '중년여성' + base, '월 검색수 합계': 3000, '경쟁정도': '중간'},
            {'키워드': '자취' + base, '월 검색수 합계': 2000, '경쟁정도': '낮음'},
            {'키워드': '예쁜' + base, '월 검색수 합계': 8000, '경쟁정도': '낮음'},
            {'키워드': '시니어' + base, '월 검색수 합계': 100, '경쟁정도': '낮음'}]


def test_rotation_changes_daily():
    d1 = discover.todays_categories(n=4, day=date(2026, 11, 12))
    d2 = discover.todays_categories(n=4, day=date(2026, 11, 13))
    assert len(set(d1)) == 4 and d1 != d2


def test_target_longtails_first_and_cache(tmp_path):
    calls = []
    def counted(seeds, creds):
        calls.append(seeds); return stats(seeds, creds)
    lab = tmp_path / 'lab.json'
    kws, notes = discover.daily_keywords(('a', 'b', '1'), [], lab, counted, n_cats=2, per_cat=3)
    assert len(calls) == 2 and all('실데이터' in n for n in notes)
    for cat in {k['카테고리'] for k in kws}:
        per = [k for k in kws if k['카테고리'] == cat]
        assert all(k['타깃'] != '-' for k in per[:2])                    # 카테고리마다 타깃이 보이는 롱테일이 먼저
    assert not any(k['키워드'].startswith('시니어') for k in kws)          # 검색수 300 미만 제외
    assert all(k['데이터 상태'] == '실데이터' for k in kws)
    kws2, notes2 = discover.daily_keywords(('a', 'b', '1'), [], lab, counted, n_cats=2, per_cat=3)
    assert len(calls) == 2 and all('저장본' in n for n in notes2)       # 7일 안이면 다시 안 부름


def test_excel_first_and_no_key_marks_unknown(tmp_path):
    tools = [{'키워드': '중년 등산 양말', '검색량': 2500, '도구': '아이템스카우트'}, {'키워드': '양말', '검색량': 99999}]
    kws, notes = discover.daily_keywords(None, tools, tmp_path / 'l.json', stats, n_cats=1, per_cat=3)
    assert kws[0]['키워드'] == '중년 등산 양말' and kws[0]['데이터 상태'] == '실데이터(엑셀)'
    assert any(k['데이터 상태'] == '미확인' and k['월 검색수'] is None for k in kws[1:])
    assert any('미연결' in n for n in notes)


def test_quota(tmp_path):
    p = tmp_path / 'u.json'
    lim = {'naver_ad': 2}
    quota.use(p, 'naver_ad', 1, lim); quota.use(p, 'naver_ad', 1, lim)
    with pytest.raises(quota.QuotaExceeded):
        quota.use(p, 'naver_ad', 1, lim)
    assert quota.left(p, 'naver_ad', lim) == 0 and quota.used(p, 'naver_ad') == 2
    kws, notes = discover.daily_keywords(('a', 'b', '1'), [], tmp_path / 'lab.json', stats,
                                         quota_fn=lambda: quota.use(p, 'naver_ad', 1, lim), n_cats=1)
    assert any('한도' in n for n in notes)                                 # 한도 넘으면 부르지 않고 이유 표시


def _row(kw, url, score, profit):
    return {'키워드': kw, '주소': url, '상품명': kw + ' 상품', '총점': score, '1개당 순이익': profit, '판매가': 19000, '분류': ''}


def test_history_compare(tmp_path):
    h = tmp_path / 'h.json'
    y = (date.today() - timedelta(days=1)).isoformat()
    discover.save_snapshot(h, [_row('a', 'u1', 70, 5000), _row('b', 'u2', 60, 4000), _row('c', 'u3', 50, 3000)], day=y)
    prev, diff = discover.compare(h, [_row('b', 'u2', 72, 4500), _row('a', 'u1', 65, 5000), _row('d', 'u4', 40, 2000)])
    by = {d['상품명']: d for d in diff}
    assert prev == y and by['b 상품']['변화'] == '▲1' and by['b 상품']['점수 변화'] == 12 and by['b 상품']['순이익 변화'] == 500
    assert by['a 상품']['변화'] == '▼1' and by['d 상품']['변화'] == '🆕 신규' and by['c 상품']['변화'] == '⬇️ 빠짐'
    assert discover.compare(tmp_path / 'none.json', [])[0] is None


def test_status_is_honest(tmp_path):
    import runlog
    none = {r['기능']: r for r in status.features({})}
    assert none['쿠팡 상품 조회 (내 판매 상품)']['상태'] == status.NOAPI and none['쿠팡 상품 조회 (내 판매 상품)']['조치'] == ('setup', 'coupang')
    ai = 'AI 글쓰기 (Gemini) — 상품명·키워드·상세페이지·채팅 수정·CS'
    assert none[ai]['조치'] == ('setup', 'gemini')                      # 기본 AI = Gemini
    assert none['쿠팡 전체 검색량·판매량']['상태'] == status.UNSUPPORTED and none['쿠팡 클릭률(CTR)']['상태'] == status.UNSUPPORTED
    assert none['차이나꾹 공급가 · 상품 상세 수집']['조치'] == ('setup', 'chinaggook')
    # 키만 저장 → 연결 성공 아님 (실제 테스트 필요)
    saved = {r['기능']: r for r in status.features({'coupang': True, 'ai_key': True})}
    assert saved['쿠팡 상품 조회 (내 판매 상품)']['상태'] == status.VERIFY and saved['쿠팡 상품 조회 (내 판매 상품)']['조치'] == ('test', 'coupang')
    assert saved[ai]['상태'] == status.VERIFY and saved[ai]['조치'] == ('test', 'gemini')
    ok = {r['기능']: r for r in status.features({'coupang': True, 'ai_key': True, 'ai_free': True,
                                                'tests': {'coupang': {'결과': '✅ 성공'}, 'gemini': {'결과': '✅ 성공'}}})}
    assert ok['쿠팡 상품 조회 (내 판매 상품)']['상태'] == status.AUTO and ok[ai]['상태'] == status.AUTO   # 무료는 승인 없이
    paid = {r['기능']: r for r in status.features({'ai_provider': 'claude', 'ai_key': True, 'tests': {'claude': {'결과': '✅ 성공'}}})}
    assert paid['AI 글쓰기 (Claude) — 상품명·키워드·상세페이지·채팅 수정·CS']['상태'] == status.CLICK          # 유료는 승인·예산 필요
    c = {'template': True, 'supply_seen': True}
    log = tmp_path / 'log.json'
    runlog.record(log, 'supply', 0, 1, ['화면 구조 바뀜'])
    err = {r['기능']: r for r in status.features(c, log)}['차이나꾹 공급가 검색 (확장)']
    assert err['상태'] == status.ERROR and '화면 구조 바뀜' in err['설명']
    runlog.record(log, 'supply', 3, 0)
    assert {r['기능']: r['상태'] for r in status.features(c, log)}['차이나꾹 공급가 검색 (확장)'] == status.AUTO
    sm = {r['작업']: r for r in runlog.summary(log, {'today_auto': True})}
    assert sm['차이나꾹 공급가 수신 (확장)']['오늘 성공'] == 3
    assert any('예약' in p['항목'] for p in status.PLANNED)
    assert all(r['조치'] is None or r['조치'][0] in ('setup', 'test', 'page', 'ext') for r in status.features({}))


def test_pipeline_kpis():
    import pipeline
    rows = [{'분류': '🟢 우선 검토'}, {'분류': '🟡 추가 검토'}, {'분류': '🔴 제외'}]
    bk = [{'상태': '주문함', '주문 링크': 'a'}, {'상태': '담김', '주문 링크': 'b'}, {'상태': '취소', '주문 링크': 'c'}]
    ready = [{'id': 'P1', '공급처 링크': 'a'}, {'id': 'P2', '공급처 링크': 'z'}]
    k = pipeline.kpis(rows, bk, ready, [{'id': 'P1', '결과': '성공'}, {'id': 'P2', '결과': '실패'}])
    assert k == {'오늘 분석 상품': 3, '마진 기준 통과': 2, '우선 검토': 1, '소싱 대기': 1, '차이나꾹 소싱 완료': 1,
                 '상세페이지 제작 대기': 1, '쿠팡 등록 대기': 1, '쿠팡 등록 성공': 1, '쿠팡 등록 실패': 1}
    acts = pipeline.next_actions(k, {})
    assert acts[0][1] == '🔬 전문 키워드 분석' and any('쿠팡 등록 대기' in a[0] for a in acts)
