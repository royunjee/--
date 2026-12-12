"""🇨🇳 차이나꾹 통합 관리실 — 흩어진 상품·작업·대기열·발주·배송·입고 정보를 상품 주소 하나로 묶는다.
실제 연결 여부를 정직하게 표시: 공식 API / 확장(사장님 화면에서 읽기) / 사장님 입력 / 연동 대기."""
import io
import re
from datetime import datetime

# 한 상품이 지나가는 전체 단계 (앞 4개는 프로그램 자동, 결제는 사장님, 배송·통관은 기록/조회)
STAGES = ['수집', '분석·마진', '상세·등록정보', '주문서 준비', '신청(사장님)', '결제(사장님)', '중국 배송', '통관', '국내 배송',
          '로켓그로스 입고', '판매 중']

# 연결 방식 표시
API, EXT, MANUAL, WAIT, VERIFY = '🟢 공식 API', '🟢 확장(내 크롬 화면에서 읽기)', '✍️ 사장님 입력', '⚪ 연동 대기', '🟡 공식 API · 실사용 검증 필요'

# 기능 감사표 — (기능, 방식, 근거·한계, 관련 기록(runlog job / conn sid))
FEATURES = [
    ('1688 상품 검색 (검색어)', EXT, '차이나꾹 검색 화면을 크롬 확장이 읽음 · 공개 검색 API 없음', ('supply', 'chinaggook')),
    ('상품명·옵션·가격·이미지 수집 (URL)', EXT, '차이나꾹 상품 화면을 확장이 읽음 (#sd-collect)', ('collect', 'chinaggook')),
    ('환율', '🟢 공개 환율 조회', '프로그램이 매일 원/위안 환율을 받아 옴 (실패하면 설정값)', (None, None)),
    ('국제배송비·수입비용·관부가세', MANUAL, '내 설정값으로 계산한 추정 — 실제 금액은 차이나꾹 견적서', (None, None)),
    ('마진 계산', '🟢 프로그램 계산', '판매가 근거(쿠팡 시세 실제 / 목표이익 역산 / AI 추정)를 함께 표시', (None, None)),
    ('구매대행 신청서 자동 작성', EXT, '확장이 칸만 채움 · [신청]은 사장님 · 배송지·연락처·통관부호는 안 채움', ('order', 'chinaggook')),
    ('여러 상품 일괄 신청', EXT, '대기열 → 신청서 하나씩 자동으로 열고 채움 · 사장님이 [신청] 누르면 다음', ('order', 'chinaggook')),
    ('일괄 주문서 엑셀', '🟢 프로그램 생성', '표준 양식 / 차이나꾹에서 받은 양식을 올리면 칸 이름에 맞춰 채움 · 차이나꾹 공식 엑셀 일괄 접수는 확인 못함',
     (None, None)),
    ('주문 결제·처리 상태', MANUAL, '차이나꾹 주문 조회 API 없음 → 차이나꾹 화면에서 보고 바꿔 적음 (마지막 확인 시각 기록)', (None, None)),
    ('중국 배송·국내 배송 단계', MANUAL, '송장번호를 적어 두는 방식 · 택배 조회 API 미연결', (None, None)),
    ('통관 진행 조회', VERIFY, '관세청 UNI-PASS 화물통관진행정보 API (무료 인증키) · House B/L 번호 필요', (None, 'unipass')),
    ('로켓그로스 입고 정보 작성', '🟢 프로그램 생성', '입고 준비표(엑셀) 작성 · 쿠팡 입고 신청 자체는 WING에서 (공개 API 미확인)', (None, None)),
    ('로켓그로스 재고 연동', API, '쿠팡 로켓그로스 Open API 재고 조회', ('ops', 'rocketgrowth')),
    ('쿠팡 상품 등록 (임시저장)', API, '쿠팡 WING Open API · 사장님 승인 후에만', ('upload', 'coupang')),
    ('상품명·상세페이지 AI 제작', VERIFY, 'Gemini 무료 API (기본) · 확정한 컨셉으로 · 사실은 수집 정보만', ('gpt', 'gemini')),
    ('차이나꾹 주문 자동 제출·자동 결제', WAIT, '공식 API·제휴 연동 없음 → 지원 안 함 (사장님이 직접)', (None, None)),
    ('차이나꾹 주문·배송 상태 자동 동기화', WAIT, '공식 API 없음 → 도매꾹 기술지원(techsupport@ggook.com)에 제휴 연동 문의 필요', (None, None)),
]


def audit(runlog_rows, tests, keys_ok):
    """기능마다: 방식 · 실제 상태 · 마지막 동기화 · 오류 원인 · 다음 작업."""
    out = []
    for name, how, note, (job, sid) in FEATURES:
        last = next((r for r in reversed(runlog_rows or []) if job and r.get('job') == job), None)
        t = (tests or {}).get(sid) if sid else None
        state, nxt, err, when = how, '', '', ''
        if last:
            when = last['시각']
            if last.get('실패') and not last.get('성공'):
                err = last.get('실패 원인') or '실패'
        if t:
            when = max(when, t.get('시각', '')) if when else t.get('시각', '')
            if not t['결과'].startswith('✅'):
                err = err or t.get('해결 방법') or '연결 테스트 실패'
        if how == VERIFY:
            if t and t['결과'].startswith('✅'):
                state = '🟢 공식 API (테스트 성공)'
            elif sid and keys_ok.get(sid) is False:
                state, nxt = '🔴 미연결', '🔌 자동 연결 센터에서 키 저장 → [연결 테스트]'
            else:
                nxt = '[연결 테스트]로 실제 응답 확인'
        elif how == API:
            if sid and keys_ok.get(sid) is False:
                state, nxt = '🔴 미연결', '🔌 자동 연결 센터에서 키 저장'
            elif not (t and t['결과'].startswith('✅')):
                state, nxt = '🟡 키 저장됨 · 테스트 전' if t is None else '⛔ 테스트 실패', '[연결 테스트]'
        elif how == EXT:
            if not last:
                nxt = '맥 크롬 + 쇼핑몰 도우미 확장으로 한 번 실행해 보세요 (아직 실제 수신 기록 없음)'
                state = '🟡 확장 · 실제 수신 기록 없음'
        elif how == WAIT:
            nxt = '사장님이 차이나꾹에서 직접 · 이 화면에 상태만 기록'
        elif how == MANUAL:
            nxt = '주문 카드에서 상태·번호를 바꿔 적기'
        out.append({'기능': name, '연결 상태': state, '마지막 동기화': when or '-', '오류 원인': err or '-',
                    '다음 작업': nxt or '-', '근거·한계': note})
    return out


def _base(u):
    return (u or '').split('#')[0].strip()


def unified(jobs, queue, ledger, rg_rows):
    """상품 주소 기준으로 작업(자동화)·대기열·발주 장부·로켓그로스 입고를 한 줄로. 반환 [{..., '단계', '단계번호', '다음 작업'}]"""
    by = {}

    def slot(url, name=''):
        k = _base(url)
        if not k:
            return None
        d = by.setdefault(k, {'상품 주소': k, '상품명': name, '작업': None, '대기열': None, '발주': None, '입고': None})
        if name and not d['상품명']:
            d['상품명'] = name
        return d

    for j in (jobs or {}).values():
        d = slot(j.get('주소'), (j.get('facts') or {}).get('상품명') or j.get('상품명') or j.get('키워드', ''))
        if d is not None:
            d['작업'] = j
    for q in queue or []:
        d = slot(q.get('상품 주소'), q.get('상품명'))
        if d is not None:
            d['대기열'] = q
    for o in ledger or []:
        d = slot(o.get('상품 주소'), o.get('상품명'))
        if d is not None and (d['발주'] is None or o['만든 시각'] >= d['발주']['만든 시각']):
            d['발주'] = o
    oid = {o['발주ID']: _base(o.get('상품 주소')) for o in ledger or []}
    for g in rg_rows or []:
        k = oid.get(g.get('발주ID'))
        if k and k in by:
            by[k]['입고'] = g
    rows = []
    for d in by.values():
        n, nxt = stage_of(d)
        rows.append(dict(d, 단계=STAGES[n], 단계번호=n, **{'다음 작업': nxt}))
    rows.sort(key=lambda r: (r['단계번호'], r['상품명']))
    return rows


def stage_of(d):
    """(단계 번호, 다음 작업 한 줄). 뒤쪽 정보가 있으면 뒤쪽을 우선."""
    g, o, q, j = d.get('입고'), d.get('발주'), d.get('대기열'), d.get('작업')
    if g:
        if g.get('단계') == '판매 가능':
            return 10, '판매 중 · 재고는 로켓그로스 API로 확인'
        return 9, f"로켓그로스 {g.get('단계', '입고 준비')} → WING에서 입고 진행 후 단계 바꾸기"
    if o:
        st = o.get('상태')
        if st in ('로켓그로스 발송', '완료'):
            return 9, '로켓그로스 입고 준비표 작성 · WING 입고 신청'
        if st == '한국 도착':
            return 8, '국내 송장 기록 → 로켓그로스 발송'
        if st == '중국 출고':
            return (7 if o.get('HBL') else 6), ('[통관 조회]로 진행 확인' if o.get('HBL') else '대행사가 준 통관 번호(House B/L) 적기')
        if st == '결제 완료':
            return 6, '중국 출고되면 상태 바꾸기 (중국 송장 기록)'
        if st == '견적 확인':
            return 5, '차이나꾹에서 견적 확인 후 결제 (사장님)'
        if st == '취소':
            return 4, '취소됨'
        return 4, '차이나꾹 신청 확인 → 견적 오면 상태 바꾸기'
    if q:
        if q.get('상태') == '신청 완료':
            return 4, '발주 장부에서 견적·결제 상태 기록'
        return 3, '[🚀 대량 신청 시작]으로 신청서 자동 작성'
    if j:
        s = j.get('steps') or {}
        done = lambda k: str((s.get(k) or {}).get('상태', '')).startswith('✅')  # noqa: E731
        if done('upload') or done('coupang'):
            return 3, '주문서 준비 (대기열에 담기)'
        if done('margin'):
            return 2, '상세페이지·등록정보 만드는 중 (자동)'
        if done('collect'):
            return 1, '분석·마진 계산 중 (자동)'
        return 0, '상품 정보 수집 중 (맥 크롬 확장)'
    return 0, '수집 시작'


# ------------------------------------------------------------------ 일괄 주문서 엑셀
STD_COLS = ['번호', '상품명', '상품 주소', '1688 원본 주소', '옵션', '수량', '단가(위안)', '예상 금액(위안)', '메모']
SYNONYMS = {  # 차이나꾹 등 업체 양식의 칸 이름 → 우리 값
    '상품명': ['상품명', '품명', '제품명', '商品', 'item'], '상품 주소': ['상품주소', '상품 url', '상품링크', 'url', '링크', '주소(url)', '상품 주소'],
    '1688 원본 주소': ['원본', '1688', '원주소'], '옵션': ['옵션', '색상', '사이즈', '규격', 'sku', '颜色'],
    '수량': ['수량', '개수', 'qty', '数量'], '단가(위안)': ['단가', '위안', '가격', '单价', 'cny'], '메모': ['메모', '요청', '비고', '备注'],
}
PRIVATE = re.compile(r'수취|받는|배송지|주소지|우편|통관|개인|연락|전화|휴대|이메일|email|phone|tel|zip|addr|pccc|비밀|password|카드|계좌')


def order_rows(items):
    out = []
    for i, it in enumerate(items, 1):
        cny = float(it.get('단가(위안)') or 0) or None
        qty = int(it.get('수량') or 1)
        out.append({'번호': i, '상품명': it.get('상품명', ''), '상품 주소': _base(it.get('상품 주소')), '1688 원본 주소': it.get('1688 원본', '') or '',
                    '옵션': it.get('옵션', ''), '수량': qty, '단가(위안)': cny, '예상 금액(위안)': round(cny * qty, 2) if cny else None,
                    '메모': it.get('메모', '')})
    return out


def order_xlsx(items, template_bytes=None):
    """일괄 주문서 .xlsx 바이트. template_bytes(업체에서 받은 양식)가 있으면 1행 칸 이름을 보고 맞는 칸만 채움 —
    배송지·연락처·통관부호 같은 개인정보 칸은 비워 둠. 반환 (bytes, 메모 리스트)."""
    from openpyxl import Workbook, load_workbook
    rows = order_rows(items)
    notes = []
    if template_bytes:
        wb = load_workbook(io.BytesIO(template_bytes))
        ws = wb.active
        hdr = {}
        for c in ws[1]:
            h = str(c.value or '').strip()
            hl = h.lower().replace(' ', '')
            if not h:
                continue
            if PRIVATE.search(hl):
                notes.append(f"'{h}' 칸은 개인정보라 비워 뒀어요 (직접 입력)")
                continue
            for key, syn in SYNONYMS.items():
                if any(s.lower().replace(' ', '') in hl for s in syn):
                    hdr.setdefault(key, c.column)
                    break
        if not hdr:
            raise ValueError('양식 1행에서 상품명·수량 같은 칸 이름을 찾지 못했어요. 1행이 칸 이름인 엑셀을 올려 주세요.')
        missing = [k for k in ('상품명', '수량') if k not in hdr]
        if missing:
            notes.append('양식에서 못 찾은 칸: ' + ', '.join(missing))
        for i, r in enumerate(rows, start=2):
            for key, col in hdr.items():
                ws.cell(row=i, column=col, value=r.get(key))
        notes.insert(0, f"업체 양식의 {len(hdr)}개 칸에 맞춰 {len(rows)}줄을 채웠어요.")
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = '일괄 주문서'
        ws.append(STD_COLS)
        for r in rows:
            ws.append([r[c] for c in STD_COLS])
        for col, w in zip('ABCDEFGHI', (6, 40, 45, 45, 20, 8, 12, 14, 30)):
            ws.column_dimensions[col].width = w
        notes.append('표준 주문서예요 (차이나꾹 공식 일괄 접수 양식이 아님). 차이나꾹에서 받은 엑셀 양식이 있으면 올려 주세요 — 그 칸에 맞춰 채워요.')
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), notes


# ------------------------------------------------------------------ 로켓그로스 입고 준비표
RG_COLS = ['발주ID', '상품명', '옵션', '입고 수량', '박스 수', '박스당 수량', '쿠팡 옵션ID(vendorItemId)', '바코드', '입고 예정일', '입고 센터', '메모']


def rg_sheet_xlsx(rows):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = '로켓그로스 입고 준비'
    ws.append(RG_COLS)
    for r in rows:
        ws.append([r.get(c, '') for c in RG_COLS])
    ws.append([])
    ws.append(['※ 입고 신청은 쿠팡 WING → 로켓그로스 → 입고 관리에서 직접 하세요 (이 표는 준비용 · 쿠팡 공식 업로드 양식 아님).'])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def ai_or_real(value, source):
    """값 옆에 붙일 출처 표시: 실제 / AI 추정 / 설정 가정."""
    tag = {'real': '🟢 실제', 'ai': '🤖 AI 추정', 'assume': '⚙️ 설정 가정', 'calc': '🧮 계산'}.get(source, '')
    return f'{value} ({tag})' if tag else str(value)


def now():
    return datetime.now().strftime('%Y-%m-%d %H:%M')
