"""기능별 자동화 상태 — 작동하지 않는 기능을 정상처럼 보이지 않게.
  🟢 자동 실행 가능   : 사람이 안 눌러도 돈다 (조건: 프로그램을 열어 둠 / Mac·크롬 확장)
  🟠 사용자 클릭 필요 : 일부러 사람이 누르게 만든 단계 (승인·결제·복사붙여넣기·엑셀 넣기)
  🔴 API 미연결       : 키·주소가 없거나 공식 자료가 없음
  🟡 실사용 검증 필요 : 만들었지만 실제 사이트에서 성공 기록이 아직 없음
  ⛔ 오류 발생        : 마지막 실행이 실패함 (원인 표시)"""
import runlog

AUTO, CLICK, NOAPI, VERIFY, ERROR = '🟢 자동 실행 가능', '🟠 사용자 클릭 필요', '🔴 API 미연결', '🟡 실사용 검증 필요', '⛔ 오류 발생'
UNSUPPORTED = '⚫ 공식 API 미지원'
STATES = [AUTO, CLICK, NOAPI, VERIFY, ERROR, UNSUPPORTED]
# 조치(버튼): ('setup', 서비스) = 연결 센터의 그 서비스 설정 열기 / ('test', 서비스) = 실제 연결 테스트 실행
#            ('page', 화면) = 해당 작업 화면으로 이동 / ('ext', 종류) = 크롬 확장 실제 테스트 실행 / None = 할 수 있는 조치 없음


PLANNED = [  # 아직 없는 기능 — 별도 개발 항목
    {'항목': '매일 예약 실행 (프로그램을 안 열어도 정해진 시각에 실행)', '현재': '없음 — 프로그램을 그날 처음 열 때 하루 1회 자동 발굴만 됨',
     '필요한 것': 'Mac 예약 작업(launchd) 등록 + 맥·크롬이 켜져 있어야 함', '상태': '🧩 별도 개발 항목'},
    {'항목': '로켓그로스 주문·재고·입고 조회', '현재': '없음 — 판매 실적은 판매자배송 주문(ordersheets)만', '필요한 것': '쿠팡 로켓그로스 API 연결', '상태': '🧩 별도 개발 항목'},
    {'항목': 'AI 수정 이미지 쿠팡 자동 업로드', '현재': '내려받아 WING에서 교체', '필요한 것': '이미지를 올릴 인터넷 주소(호스팅) — 쿠팡 API는 이미지 주소만 받음', '상태': '🧩 별도 개발 항목'},
    {'항목': '과일 도매 시세 (aT)', '현재': '응답 항목 연결 미완성', '필요한 것': '공공데이터포털 키 + 응답 확인', '상태': '🧩 별도 개발 항목'},
    {'항목': 'Gemini 이미지 생성 (선택 연결)', '현재': '없음 — OpenAI 이미지 수정만', '필요한 것': 'Google AI API 키·비용 승인', '상태': '🧩 별도 개발 항목'},
    {'항목': '쿠팡 등록 상품 수정(API)', '현재': '중복 등록은 막고, 수정은 WING에서', '필요한 것': '상품 수정 API 실사용 검증', '상태': '🧩 별도 개발 항목'},
    {'항목': '쿠팡 클릭률(CTR) 자동 수집', '현재': '없음 — 쿠팡 공식 API 없음', '필요한 것': 'WING·광고 보고서 엑셀 가져오기 기능', '상태': '🧩 별도 개발 항목'},
]


def _ok(c, sid):
    t = (c.get('tests') or {}).get(sid) or {}
    return str(t.get('결과', '')).startswith('✅')


def _svc(c, sid, saved_key):
    """API 서비스 상태: 키 없음 → API 미연결(설정), 키 있음·테스트 성공 기록 없음 → 실사용 검증 필요(테스트), 성공 → 연결됨."""
    if not c.get(saved_key):
        return NOAPI, ('setup', sid)
    if not _ok(c, sid):
        return VERIFY, ('test', sid)
    return AUTO, ('test', sid)


def features(c, log_path=None):
    """c: status_ctx() 결과. 각 행 = 기능, 상태, 설명, 조치(버튼으로 바로 해결 화면/테스트)."""
    def err(job):
        return runlog.failed_last(log_path, job) if log_path else None

    rows = []

    def add(name, state, note, action, job=None):
        e = err(job) if job else None
        if e and state != UNSUPPORTED:
            state, note = ERROR, f"{e['시각']} 실패: {e['실패 원인'] or '원인 기록 없음'}"
        rows.append({'기능': name, '상태': state, '설명': note, '조치': action})

    st_n, ac_n = _svc(c, 'naver_ad', 'naver')
    add('키워드 자동 발굴 · 네이버 검색량', st_n, '네이버 검색광고 공식 API', ac_n, 'discover')
    st_c, ac_c = _svc(c, 'coupang', 'coupang')
    add('쿠팡 상품 조회 (내 판매 상품)', st_c, 'WING Open API (HMAC 인증)', ac_c, 'coupang_lookup')
    add('쿠팡 임시저장 등록', NOAPI if not c.get('coupang') else (CLICK if c.get('upload_ok') else VERIFY),
        '승인 후 전송 · 테스트 모드면 검사만', ('setup', 'coupang') if not c.get('coupang') else ('page', '⚡ 상품 자동화 작업실'), 'upload')
    add('쿠팡 주문·배송 조회', NOAPI if not c.get('coupang') else (AUTO if c.get('orders_ok') else VERIFY), '판매자배송 주문 (ordersheets)',
        ('setup', 'coupang') if not c.get('coupang') else ('page', '📊 실제 운영 현황'), 'orders')
    add('AI 고객센터 (상품 문의 조회·답변)', NOAPI if not c.get('coupang') else (AUTO if c.get('cs_auto') and c.get('live') else VERIFY if not c.get('cs_ok') else CLICK),
        '안전 유형만 자동 발송 · 고객센터 문의는 초안만', ('setup', 'coupang') if not c.get('coupang') else ('page', '💬 AI 고객센터'), 'cs')
    st_r, ac_r = _svc(c, 'rocketgrowth', 'coupang')
    add('로켓그로스 재고·주문 조회', st_r, '로켓그로스 공식 API (쿠팡 키 사용)', ac_r if c.get('coupang') else ('setup', 'coupang'))
    st_s, ac_s = _svc(c, 'smartstore', 'smartstore')
    add('스마트스토어 주문 조회', st_s, '네이버 커머스API (전자서명 토큰 인증)', ac_s)
    pv = c.get('ai_provider') or 'gemini'
    pv_name = {'gemini': 'Gemini', 'openai': 'GPT', 'claude': 'Claude'}[pv]
    nm = f'AI 글쓰기 ({pv_name}) — 상품명·키워드·상세페이지·채팅 수정·CS'
    if not c.get('ai_key'):
        add(nm, NOAPI, f'{pv_name} API 키 필요' + (' (무료 구간 있음)' if pv == 'gemini' else ' (유료)'), ('setup', pv), 'gpt')
    elif not _ok(c, pv):
        add(nm, VERIFY, '키 저장됨 → 실제 AI 답변 테스트 필요', ('test', pv), 'gpt')
    elif not (c.get('gpt') or c.get('ai_free')):
        add(nm, CLICK, '연결 성공 → 유료 사용 승인·월 예산 설정 필요', ('page', '🔑 GPT 연결 · 예산'), 'gpt')
    else:
        add(nm, AUTO, '무료 구간 · 한도 안에서 자동' if c.get('ai_free') else '월 예산 안에서 자동', ('test', pv), 'gpt')
    if c.get('openai_key'):
        add('AI 이미지 수정 (GPT 전용)', AUTO if c.get('gpt') and _ok(c, 'openai') else VERIFY, 'OpenAI 이미지 수정 · 유료',
            ('test', 'openai') if not _ok(c, 'openai') else ('page', '🔑 GPT 연결 · 예산'))
    st_d, ac_d = _svc(c, 'domeggook', 'dg')
    add('도매꾹 상품 검색', st_d, '도매꾹 Open API', ac_d)
    # 크롬 확장 (차이나꾹·쿠팡 화면) — API가 아니라 허용된 화면 읽기
    if not c.get('template'):
        add('차이나꾹 공급가 · 상품 상세 수집', NOAPI, '공식 API 없음 → 크롬 확장 + 검색 주소 등록 필요', ('setup', 'chinaggook'), 'supply')
    else:
        add('차이나꾹 공급가 검색 (확장)', AUTO if c.get('supply_seen') else VERIFY, '크롬 확장이 1688상품관 검색 결과를 읽음', ('ext', 'supply'), 'supply')
        add('차이나꾹 상품 상세 수집 (확장)', AUTO if c.get('collect_seen') else VERIFY, '옵션·가격·이미지·배송 조건 — 작업실에서 상품 하나로 시험',
            ('page', '⚡ 상품 자동화 작업실'), 'collect')
    add('쿠팡 경쟁상품 가격·리뷰 (확장)', AUTO if c.get('price_seen') else VERIFY, '크롬 확장이 쿠팡 검색 화면을 읽음', ('ext', 'coupang'), 'coupang_price')
    add('쿠팡 검색 노출 순위 (확장)', CLICK if c.get('rank_seen') else VERIFY, '등록 후 내 상품 위치', ('page', '📊 노출·판매 성과'), 'rank')
    add('차이나꾹 신청서 자동 입력 (확장)', VERIFY, '칸만 채움 · 신청·결제는 직접', ('page', '⚡ 상품 자동화 작업실'))
    # 사용자 클릭이 필요한 단계
    add('키워드 툴 엑셀 (아이템스카우트·셀러라이프·GPT셀러)', CLICK, '공개 API 없음 → 엑셀 넣기', ('page', '🔑 키워드 툴 가져오기 (아이템스카우트·셀러라이프·GPT셀러)'))
    add('순이익·손익분기·100점 평가', AUTO, '계산 자동 · 관세율·수수료는 설정 가정값', ('page', '💰 실전 순이익 계산기'))
    # 공식 API 미지원 (키를 넣어도 해결 안 됨)
    add('쿠팡 전체 검색량·판매량', UNSUPPORTED, '쿠팡이 공개 API로 주지 않음 → 네이버 검색량·키워드 툴 엑셀로 대신', None)
    add('쿠팡 클릭률(CTR)', UNSUPPORTED, '공개 API 없음 → 비즈니스 인사이트 엑셀 가져오기(개발 예정)', None)
    add('차이나꾹 주문·결제 상태', UNSUPPORTED, '공개 API 없음 → 발주 관리에서 사장님이 상태 입력', ('page', '📋 차이나꾹 발주 관리'))
    add('로켓그로스 입고 신청·바코드 출력', UNSUPPORTED, '공개 API 목록에 없음 → WING에서 직접 · 체크리스트 기록', ('page', '📦 로켓그로스 입고·재고'))
    add('1688.com 직접 검색·주문', UNSUPPORTED, '중국 기업 인증 필요 → 차이나꾹 1688상품관으로 대신', None)
    return [r for r in rows if r]


def counts(rows):
    return {s: sum(1 for r in rows if r['상태'] == s) for s in STATES}
