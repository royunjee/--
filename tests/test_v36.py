"""v36: 🇨🇳 차이나꾹 통합 관리실 — 통합 단계, 일괄 주문서 엑셀(업체 양식 맞춤·개인정보 칸 비움), 통관 조회 파싱, 기능 감사표."""
import io
import os
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import cg_hub
import unipass
from openpyxl import Workbook, load_workbook

U1, U2, U3 = 'https://1688.domeggook.com/goods/view?no=1', 'https://1688.domeggook.com/goods/view?no=2', 'https://1688.domeggook.com/goods/view?no=3'


def test_unified_stages_and_next_action():
    jobs = {'a': {'주소': U1 + '#x', '키워드': '의자', 'steps': {'collect': {'상태': '✅ 성공'}, 'margin': {'상태': '✅ 성공'}}}}
    queue = [{'상품 주소': U2, '상품명': 'B', '상태': '대기'}]
    ledger = [{'발주ID': 'O1', '상품 주소': U3, '상품명': 'C', '상태': '중국 출고', '만든 시각': '2026-11-13 10:00', 'HBL': ''},
              {'발주ID': 'O0', '상품 주소': U3, '상품명': 'C', '상태': '취소', '만든 시각': '2026-11-01 10:00'}]
    rows = {r['상품 주소']: r for r in cg_hub.unified(jobs, queue, ledger, [])}
    assert rows[U1]['단계'] == '상세·등록정보' and rows[U1]['상품명'] == '의자'
    assert rows[U2]['단계'] == '주문서 준비' and '신청' in rows[U2]['다음 작업']
    assert rows[U3]['발주']['발주ID'] == 'O1' and rows[U3]['단계'] == '중국 배송' and 'House B/L' in rows[U3]['다음 작업']
    ledger[0]['HBL'] = '123'
    assert cg_hub.unified({}, [], ledger, [])[0]['단계'] == '통관'
    rows = cg_hub.unified({}, [], ledger, [{'발주ID': 'O1', '단계': '판매 가능'}])
    assert rows[0]['단계'] == '판매 중'


def test_order_xlsx_standard_and_template_without_private_columns():
    items = [{'상품명': '의자', '상품 주소': U1 + '#sd', '옵션': '블랙', '수량': 3, '단가(위안)': 20}]
    b, notes = cg_hub.order_xlsx(items)
    ws = load_workbook(io.BytesIO(b)).active
    assert [c.value for c in ws[1]][:6] == cg_hub.STD_COLS[:6] and ws['C2'].value == U1 and ws['H2'].value == 60
    assert '공식' in notes[0]
    wb = Workbook(); t = wb.active
    t.append(['No', '상품URL', '제품명', '옵션(색상/사이즈)', '수량', '받는분 주소', '연락처', '개인통관고유부호', '요청사항'])
    buf = io.BytesIO(); wb.save(buf)
    b2, notes2 = cg_hub.order_xlsx(items, buf.getvalue())
    ws2 = load_workbook(io.BytesIO(b2)).active
    row = [c.value for c in ws2[2]]
    assert row[1] == U1 and row[2] == '의자' and row[3] == '블랙' and row[4] == 3
    assert row[5] is None and row[6] is None and row[7] is None       # 개인정보 칸은 비움
    assert any('개인정보' in n for n in notes2)
    wb3 = Workbook(); wb3.active.append(['아무거나']); buf3 = io.BytesIO(); wb3.save(buf3)
    with __import__('pytest').raises(ValueError):
        cg_hub.order_xlsx(items, buf3.getvalue())


def test_unipass_parse():
    xml = ('<cargCsclPrgsInfoQryRtnVo><tCnt>1</tCnt><ntceInfo></ntceInfo><cargCsclPrgsInfoQryVo><prgsStts>반출완료</prgsStts>'
           '<csclPrgsStts>수입신고수리</csclPrgsStts><prnm>CHAIR</prnm><prcsDttm>20261113101010</prcsDttm></cargCsclPrgsInfoQryVo>'
           '<cargCsclPrgsInfoDtlQryVo><cargTrcnRelaBsopTpcd>반출신고</cargTrcnRelaBsopTpcd><prcsDttm>20261113</prcsDttm><shedNm>인천</shedNm></cargCsclPrgsInfoDtlQryVo>'
           '</cargCsclPrgsInfoQryRtnVo>')
    out = unipass.parse(xml)
    assert out['건수'] == 1 and out['통관진행'] == '수입신고수리' and out['기록'][0]['장소'] == '인천'


def test_unipass_query_marks_bad_key_as_failure():
    class R:
        status_code = 200
        text = '<cargCsclPrgsInfoQryRtnVo><tCnt>0</tCnt><ntceInfo>[N00] 인증키가 유효하지 않습니다</ntceInfo></cargCsclPrgsInfoQryRtnVo>'
        def json(self): raise ValueError
    class Sess:
        def get(self, url, **k):
            assert k['params']['crkyCn'] == 'KEY1' and k['params']['hblNo'] == 'H1'
            return R()
    out, res = unipass.query('KEY1', 'H1', session=Sess())
    assert res['결과'].startswith('⛔') and 'KEY1' not in res['요청']        # 키는 기록에 안 남김


def test_audit_never_claims_unverified():
    rows = {r['기능']: r for r in cg_hub.audit([], {}, {'coupang': False, 'unipass': False, 'gemini': False})}
    assert rows['차이나꾹 주문 자동 제출·자동 결제']['연결 상태'] == cg_hub.WAIT
    assert rows['쿠팡 상품 등록 (임시저장)']['연결 상태'] == '🔴 미연결'
    assert rows['통관 진행 조회']['연결 상태'] == '🔴 미연결'
    assert rows['1688 상품 검색 (검색어)']['연결 상태'].startswith('🟡')       # 실제 수신 기록 없으면 초록 아님
    log = [{'job': 'supply', '시각': '2026-11-13 10:00:00', '성공': 1, '실패': 0}]
    tests = {'gemini': {'결과': '✅ 성공', '시각': '2026-11-13 11:00:00'}}
    rows = {r['기능']: r for r in cg_hub.audit(log, tests, {'gemini': True})}
    assert rows['1688 상품 검색 (검색어)']['연결 상태'] == cg_hub.EXT and rows['1688 상품 검색 (검색어)']['마지막 동기화'] == '2026-11-13 10:00:00'
    assert rows['상품명·상세페이지 AI 제작']['연결 상태'] == '🟢 공식 API (테스트 성공)'
