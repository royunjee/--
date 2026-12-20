"""쇼핑몰 자동화 (무료판) — FastAPI + SQLite. 맥에서만: uvicorn shop2.web:app --host 127.0.0.1 --port 8600
유료 API는 하나도 부르지 않음. 쿠팡은 공식 Open API(구독료 없음)만. 1688은 링크·자료 입력 (공식 API는 기업 개발자 승인 필요 → 연결 필요)."""
import os
import re
import time
import threading
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import core, db
from . import imspeed_xls as ims
from . import canva as cv
from . import tpl_minimal as tm
from . import tpl_canva as tcv
from . import coupang as cpg

import coupang_api as cp  # 기존 프로그램 (키체인)

BASE = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get('SHOP2_DB') or db.DEFAULT_PATH)
UPLOAD_LOG = Path(os.environ.get('SHOP2_UPLOAD_LOG') or (BASE / 'shop2_upload_log.json'))
CREDS = {'fn': lambda: cp.credentials()}   # 시험에서 바꿔 끼울 수 있게
CHROME = {'path': None}                      # None = 자동으로 찾기 (맥: Google Chrome)
BGREMOVER = {'fn': None}                     # None = rembg 사용 (시험에서 바꿔 끼움)
IMPORT_LOADER = {'fn': None}                 # None = 인터넷에서 내려받기

app = FastAPI(title='쇼핑몰 자동화 (무료판)')
env = Environment(loader=FileSystemLoader(str(Path(__file__).parent / 'templates')), autoescape=select_autoescape(['html']))
env.policies['json.dumps_kwargs'] = {'ensure_ascii': False, 'sort_keys': False}
env.filters['won'] = lambda v: f'{int(v):,}원' if isinstance(v, (int, float)) and v else '-'


def conn():
    from . import content
    c = db.connect(DB_PATH)
    content.init(c)
    return c


def costs(c):
    return dict(core.COST_DEFAULTS, **(db.get_setting(c, 'costs', {}) or {}))


def cset(c):
    return db.get_setting(c, 'coupang', {}) or {}


TOOLS = [
    ('🛒 쿠팡', [('📦', '주문 처리', '/coupang/fulfill', '발주확인 · 도매처 발주서 · 송장 → 배송 시작'),
               ('🚀', '쿠팡 운영실', '/coupang/ops', '여기서 승인 요청·가격·재고·배송일·판매 중지'),
               ('🛒', '쿠팡 WING', 'https://wing.coupang.com/', '판매자센터 · 등록·승인·정산'),
               ('🚀', '로켓그로스', 'https://wing.coupang.com/', 'WING 안 로켓그로스 메뉴'),
               ('🔎', '쿠팡 검색', 'https://www.coupang.com/np/search?q=요가복', '경쟁 상품·가격 보기 (확장 [시세 읽기])')]),
    ('📊 키워드 분석', [('📥', '키워드 담기', '/keywords', '셀러라이프 표 붙여넣기 → 쿠팡·차이나꾹 검색'),
                     ('📣', '광고 보고서 분석', '/ads', '보고서 붙여넣기 → 제외 키워드 · 키울 키워드 · 버린 광고비'),
                     ('🔤', '상위노출 키워드 찾기', '/keywords', '검색량 ÷ 상품수로 경쟁 적은 꼬리 키워드 추천 → 상품명 만들기'),
                     ('📈', '셀러라이프', 'https://sellerlife.co.kr/', '쿠팡·네이버 키워드·시장 분석 (유료 멤버십 있음)'),
                     ('🧪', '아이템스카우트', 'https://itemscout.io/', '키워드 검색량·경쟁도'),
                     ('🥝', '블랙키위', 'https://blackkiwi.net/', '키워드 검색량·트렌드'),
                     ('🐼', '판다랭크', 'https://pandarank.net/', '키워드 분석·상품 순위·키워드 찾기 (무료 기능 있음)'),
                     ('📉', '네이버 데이터랩', 'https://datalab.naver.com/', '검색어 트렌드 (무료)'),
                     ('🔑', '네이버 키워드도구', 'https://searchad.naver.com/', '월간 검색수 (무료 · 검색광고 가입)')]),
    ('🤖 쇼핑몰 자동화 솔루션 (주문수집·상세페이지·대량등록) — 전부 유료, 무료 체험만', [
        ('🪁', '윈들리', 'https://windly.cc/', '수집·AI 상세 편집·등록·주문 · 2주 무료 체험 → 월 3만원대'),
        ('🔁', '사방넷', 'https://www.sabangnet.co.kr/', '쇼핑몰 600여 곳 연동 · 유료'),
        ('🎛', '플레이오토', 'https://www.plto.com/', '국내외 300여 곳 연동 · 유료'),
        ('🧷', '이 프로그램 (무료)', '/', '수집·마진·상세 제작·검수·쿠팡 등록·가격·배송일 — 0원')]),
    ('🤖 AI (무료 웹 · API 아님)', [('✨', 'Gemini', 'https://gemini.google.com/app', '상품 컨셉·문구 물어보기'),
                              ('💬', 'ChatGPT', 'https://chatgpt.com/', '상품 컨셉·문구 물어보기')]),
    ('🍎 국내 도매 (과일)', [('🍎', '국내 도매 마진', '/domestic', '도매처 목록 · 붙여넣기 · 마진 순위'),
                         ('🍀', '행운프레시', 'https://luckyfresh.co.kr/', '과일 B2B 위탁 · 쿠팡 연동')]),
    ('🇨🇳 소싱', [('🇨🇳', '차이나꾹', 'https://chinaggook.domeggook.com/', '1688 구매대행'),
                ('🏭', '1688', 'https://www.1688.com/', '중국 도매 원본')]),
]


OPEN_DEFAULT = {'cg': 'half', 'tools': 'new'}     # 차이나꾹 = 화면 반쪽 창(왼쪽 쇼핑몰 · 오른쪽 차이나꾹) · 바로가기 = 다른 창 (화면에서 바꿀 수 있음)


OPEN_NAMES = {'same': '이 창', 'new': '다른 창', 'half': '반쪽 창'}


def open_mode():
    try:
        return dict(OPEN_DEFAULT, **(db.get_setting(conn(), 'open_mode', {}) or {}))
    except Exception:  # noqa: BLE001
        return dict(OPEN_DEFAULT)


APP_VERSION = 'v122'


def page(name, **kw):
    kw.setdefault('tools', TOOLS)
    kw.setdefault('om', open_mode())
    kw.setdefault('app_ver', APP_VERSION)
    return HTMLResponse(env.get_template(name).render(**kw))


def back(url, msg=''):
    from urllib.parse import quote
    url, _, frag = url.partition('#')          # 'msg'는 # 앞에 붙여야 화면에 보임
    return RedirectResponse(url + (('&' if '?' in url else '?') + 'msg=' + quote(msg) if msg else '') + ('#' + frag if frag else ''), status_code=303)


def _chrome_ok():
    from . import detail
    return bool(CHROME['path'] or detail.find_chrome())


def features(c):
    """기능별 상태: ✅ 구현 완료 / 🔌 연결 필요 / ⛔ 미구현. 실제 연결 기록을 보고 판단."""
    creds = CREDS['fn']()
    ok_log = [r for r in db.logs(c, 500) if r['action'] == 'coupang_test' and r['level'] == 'INFO']
    cp_state = ('✅ 구현 완료 · 연결 확인됨' if ok_log else '🔌 연결 필요 (키 저장 후 [연결 테스트])') if creds else '🔌 연결 필요 (키 없음 → 테스트 모드)'
    return [
        ('상품 목록 관리 (SQLite)', '✅ 구현 완료', '추가·수정·삭제·CSV 일괄 가져오기'),
        ('카테고리·키워드 분류', '✅ 구현 완료', '요가복 · 필라테스복 · 운동바지 자동 분류'),
        ('경쟁가격 비교', '✅ 구현 완료', '사장님이 적은 경쟁 가격으로 최저·중간·최고·내 순위 (자동 수집 아님)'),
        ('마진 자동 계산', '✅ 구현 완료', '매입가·중국배송·대행·국제배송·관부가세·수수료·물류 → 순이익·손익분기·추천가'),
        ('상품명·태그 생성', '✅ 구현 완료', '규칙형 (무료) — 홍보 문구 제거 · 50자'),
        ('상세페이지 자동 제작 + 자동 검수', '✅ 구현 완료' if _chrome_ok() else '🔌 연결 필요 (Google Chrome 설치)',
         '사진 중심 고정 레이아웃 · 크롬으로 글자 잘림·비율·빈 영역·글씨 크기 검수 · 실패 시 자동 수정 · 통과만 완성'),
        ('디자인 3종 (깔끔·감성·스포티)', '✅ 구현 완료', '같은 상품을 3가지로 자동 제작·검수 · 완성된 것 중 기본 디자인 선택'),
        ('Gemini 컨셉·문구', ('✅ 켜짐' if ai_settings(c)['use_gemini'] else '⚪ 꺼짐 (기본 문구)') + (' · 키 있음' if GEMINI['key']() else ' · 🔌 키 없음'),
         '무료 범위만 · 하루 상한 · 숫자·효능·과장 문장은 자동으로 버림'),
        ('상품 영상 (MP4)', '✅ 구현 완료' if __import__('shop2.video', fromlist=['x']).find_ffmpeg() else '🔌 연결 필요 (FFmpeg)',
         'Pillow+FFmpeg · 세로 1080×1920 · 사진+자막+움직임 · 유료 서비스 없음'),
        ('배경 제거 (rembg)', '✅ 설치됨' if __import__('shop2.bgremove', fromlist=['x']).available() else '🔌 연결 필요 (설치 필요)',
         '내 맥에서 처리 · 쿠팡 등록 사진은 원본 주소 사용 (배경 지운 사진은 영상·내려받기용)'),
        ('이미지 일괄 등록 · 옵션 관리', '✅ 구현 완료', '주소 여러 줄 → 대표+상세 / 색상·사이즈 조합'),
        ('1688 링크·자료 → 쿠팡 등록 데이터', '✅ 구현 완료', '화면 입력 또는 CSV'),
        ('공급처 상세페이지 가져와 가공', '✅ 구현 완료', '사진 주소·HTML 붙여넣기 → 깨짐·아이콘·중복·글자 많은 사진 자동 제외 → 우리 디자인에 넣고 검수 · 다른 한국 판매자 사진은 받지 않음'),
        ('📦 콘텐츠 등록 관리실 (외부 제작 상세·영상)', '✅ 구현 완료', 'JPG·PNG·HTML·MP4 일괄 업로드·저장 · 상품코드 자동 매칭(불확실하면 확인 대기) · 모바일 미리보기 · 썸네일·길이·해상도·용량'),
        ('외부 제작 사이트 연동', '⚪ 바로가기만', 'Canva·CapCut 등은 자동 연동 없음 — 만든 파일을 내려받아 올리기'),
        ('쿠팡 상품영상 업로드', '⛔ 미구현 (방식 미확인)', '쿠팡 Open API 영상 등록 방식을 확인하지 못해 보내지 않음 · WING에서 직접'),
        ('JPG·PNG 상세 쿠팡 등록', '🔌 연결 필요 (공개 이미지 주소)', '쿠팡은 인터넷 주소의 이미지만 가져감 — 이미지 호스팅 주소 설정 필요 · HTML(공개 사진 주소)은 바로 가능'),
        ('상세페이지 JPG 내보내기', '✅ 구현 완료' if _chrome_ok() else '🔌 연결 필요 (크롬)', '완성된 상세페이지 → 860px JPG 여러 장 (zip)'),
        ('🇨🇳 차이나꾹 → 상품 목록 가져오기', '✅ 구현 완료', '붙여넣기 또는 확장 [➕ 쇼핑몰로] · 상품명·원/위안·옵션별 가격·재고·상품코드 · 같은 상품코드는 고침 · 브랜드 모방 경고'),
        ('차이나꾹 자동 로그인·자동 수집', '⛔ 미구현 (의도적)', '공식 API 없음 · 로그인 필요 → 사장님 화면에서 버튼으로만 가져옴'),
        ('차이나꾹 구매대행 신청·결제', '⚪ 반자동', '확장이 신청서 칸만 채움 · [신청]·결제는 사장님이 직접'),
        ('💲 가격 추천·제안', '✅ 구현 완료', '손익분기 · 목표이익 · 경쟁 최저 −100원 · 경쟁 중간 → 순이익·이익률 · [이 가격으로]'),
        ('쿠팡 등록 정보 (브랜드·품번·배송비·반품비·출고일)', '✅ 구현 완료', '한 번 적으면 모든 등록에 자동 · 품번(modelNo) 자동 · 브랜드 비면 실제 등록 막음 (2026-08-01 정책)'),
        ('쿠팡 배송일(출고 소요일) 수정', '🔌 연결 필요' if not creds else '✅ 구현 완료 (실키 검증 전)', '상품 조회 → 옵션별 출고일 바꿔 다시 보냄 · 재심사될 수 있음'),
        ('로켓그로스 현황', '🔌 연결 필요' if not creds else '✅ 구현 완료 (실키 검증 전)', '로켓창고 재고 조회 (읽기 전용) · 입고 신청은 WING에서'),
        ('1688 자동 수집', '⛔ 미구현', '1688 공식 API는 기업 개발자 계정·앱 권한 승인 필요 · 유료 대행 API는 쓰지 않음'),
        ('쿠팡 연결 테스트', cp_state, '내 상품 목록 조회로 실제 응답 확인'),
        ('쿠팡 상품 등록 (임시저장)', '✅ 구현 완료 · ' + ('키 연결됨' if creds else '키 없음 → 테스트 모드'), '실제 전송은 실제 모드 + 키 있을 때만'),
        ('쿠팡 가격 수정', '🔌 연결 필요' if not creds else '✅ 구현 완료 (실키 검증 전)', '옵션ID(쿠팡 승인 후 생김)로 수정'),
        ('쿠팡 재고 조회', '🔌 연결 필요' if not creds else '✅ 구현 완료 (실키 검증 전)', '옵션ID별 재고·판매 상태'),
        ('쿠팡 주문 조회', '🔌 연결 필요' if not creds else '✅ 구현 완료 (실키 검증 전)', '최근 N일 주문'),
        ('판매중지 시 자동 등록 중단', '✅ 구현 완료', '판매중지 스위치 · 쿠팡 정지 응답 · 연속 3번 실패'),
        ('실제 구매·결제', '⛔ 미구현 (의도적)', '사장님이 1688/대행사에서 직접'),
        ('AI 글쓰기 (GPT·Gemini 유료)', '⛔ 사용 안 함', '비용 보호 — 템플릿으로 대신'),
    ]


@app.get('/')
async def index(request: Request):
    c = conn()
    cat = request.query_params.get('category') or ''
    kw = request.query_params.get('keyword') or ''
    s = costs(c)
    rows = []
    for p in db.all_products(c, cat or None, kw or None):
        m = core.margin(p, s)
        rows.append(dict(p, m=m, comp=core.comp_stats(p['comp_prices'], p['sell_price']), miss=core.readiness(p)))
    allp = db.all_products(c)
    groups = {}
    for p in allp:
        groups.setdefault(p['category'] or '미분류', {}).setdefault(p['keyword'], 0)
        groups[p['category'] or '미분류'][p['keyword']] += 1
    st = {k: sum(1 for p in allp if p['status'] == k) for k in ('입력', '준비완료', '등록됨', '실패')}
    st['완성'] = sum(1 for p in allp if p.get('detail_status') == '완성')
    return page('index.html', rows=rows, groups=groups, total=len(allp), goal=60, st=st, cat=cat, kw=kw, cats=list(core.CATEGORIES),
                feats=features(c), mode=cpg.mode_of(cset(c), CREDS['fn']()), stopped=cset(c).get('sales_stopped'),
                msg=request.query_params.get('msg', ''))


@app.get('/product/new')
async def product_new(request: Request):
    return page('product.html', p=None, cats=list(core.CATEGORIES), m=None, comp=None, msg=request.query_params.get('msg', ''))


@app.get('/product/{pid}')
async def product_view(request: Request):
    c = conn()
    p = db.get(c, int(request.path_params['pid']))
    if not p:
        return back('/', '상품을 찾을 수 없어요.')
    s = costs(c)
    from . import detail
    need, rec = detail.check_inputs(p)
    return page('product.html', p=p, cats=list(core.CATEGORIES), m=core.margin(p, s), comp=core.comp_stats(p['comp_prices'], p['sell_price']),
                combos=core.option_combos(p['options']), miss=core.readiness(p), s=s, msg=request.query_params.get('msg', ''),
                need=need, rec=rec, rep=p.get('detail_report') or {}, chrome=bool(CHROME['path'] or detail.find_chrome()), themes=detail.THEMES,
                ikey=__import__('shop2.importer', fromlist=['x']).key, props=core.price_proposals(p, s), has_key=bool(CREDS['fn']()),
                cg=p.get('cg_info') or {}, capture_info=db.get_setting(c,'cg_capture_'+str(p['id']),{}) or {}, ship_days=cset(c).get('cp_ship_days', 3), roas=core.roas(p, s),
                taglist=[t.strip() for t in str(p.get('tags') or '').split(',') if t.strip()],
                **_cv_choice(c, p['id']), **_real_view(c, p), tpl_fonts=tm.FONTS, tpl_slots=tm.PHOTO_SLOTS, tpl_ids=TPL_IDS, tpl_names=TPL_NAMES, tpl_mine=(db.get_setting(c, 'tpl_pick', {}) or {}).get(str(p['id'])) or {},
                tpl_auto=tm.assign_photos(list(range(len(p.get('images') or []))), {}),
                similar=db.get_setting(c, 'coupang_similar_'+str(p['id']), {}) or {},
                size_hint=detail.LAYOUTS.get(p['category'], detail.DEFAULT_LAYOUT)['size_hint'])


def _form_to_input(f):
    return {'카테고리': f.get('category', ''), '키워드': f.get('keyword', ''), '1688링크': f.get('source_url', ''), '원문상품명': f.get('source_title', ''),
            '매입가(위안)': f.get('cost_cny', ''), '중국배송비(위안)': f.get('cn_ship_cny', ''), '무게(kg)': f.get('weight_kg', ''),
            '최소수량': f.get('moq', ''), '옵션': f.get('options', ''), '이미지': f.get('images', ''), '경쟁가격': f.get('comp_prices', ''),
            '특징': f.get('features', ''), '소재': f.get('material', ''), '판매가': f.get('sell_price', ''),
            '사이즈표': f.get('size_table', ''), '색상사진': f.get('color_images', ''), '제조국': f.get('origin', ''),
            '국내도매가(원)': f.get('cost_krw', ''), '도매처': f.get('supplier', '')}


@app.post('/product/save')
async def product_save(request: Request):
    f = await request.form()
    c = conn()
    try:
        row = core.from_input(_form_to_input(f))
    except ValueError as e:
        db.log(c, 'ERROR', 'save', str(e))
        return back(f"/product/{f.get('id')}" if f.get('id') else '/product/new', f'저장 못 했어요: {e}')
    if f.get('coupang_name') is not None and f.get('id'):
        row['coupang_name'] = f.get('coupang_name', '').strip()
    pid = int(f['id']) if f.get('id') else None
    if pid:
        db.update(c, pid, row)
        db.log(c, 'INFO', 'save', '수정', db.get(c, pid)['sku'])
    else:
        pid = db.insert(c, row)
        db.log(c, 'INFO', 'save', '새 상품', db.get(c, pid)['sku'])
    return back(f'/product/{pid}', '저장했어요.')


@app.post('/product/{pid}/delete')
async def product_delete(request: Request):
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    db.delete(c, pid)
    db.log(c, 'INFO', 'delete', '삭제', (p or {}).get('sku', ''))
    return back('/', '삭제했어요.')


MEDIA = Path(os.environ.get('SHOP2_MEDIA') or (BASE / 'media'))
from . import detail as _detail_mod, video as _video_mod, realshot as rs  # noqa: E402
_detail_mod.MEDIA_DIR = _video_mod.MEDIA_DIR = MEDIA          # v116: 직접 찍은 사진은 파일로 읽기
GEMINI = {'key': lambda: __import__('keystore').get('shop-gemini', 'GEMINI_API_KEY'), 'chat': None}


def ai_settings(c):
    return dict({'use_gemini': False, 'daily_max': 30, 'theme': 'clean'}, **(db.get_setting(c, 'ai', {}) or {}))


def gemini_today(c):
    from datetime import date
    return sum(1 for r in db.logs(c, 2000) if r['action'] == 'gemini' and r['ts'].startswith(date.today().isoformat()))


def get_copy(c, p):
    """Gemini 무료로 컨셉·문구 (켜져 있고, 키 있고, 오늘 상한 안 넘었을 때만). 아니면 기본 문구."""
    from . import aicopy
    a = ai_settings(c)
    if not a['use_gemini']:
        return {}, '기본 문구 (Gemini 꺼짐)'
    if gemini_today(c) >= int(a['daily_max']):
        return {}, f"기본 문구 (Gemini 오늘 {a['daily_max']}번 다 씀 — 비용 보호)"
    key = GEMINI['key']()
    if not key:
        return {}, '기본 문구 (Gemini 키 없음)'
    cp_, how = aicopy.make_copy(dict(p, coupang_name=p.get('coupang_name') or core.make_name(p)), key, chat=GEMINI['chat'])
    db.log(c, 'INFO' if cp_ else 'WARN', 'gemini', how, p['sku'])
    return cp_, how


def _build_one(c, p, reset_name=False, all_themes=True, copy=None, themes=None):
    from . import detail
    # v115: 임시등록 상품의 None·숫자 필드가 템플릿/정규식에 들어가 제작 전체가 죽지 않도록 정규화.
    p = dict(p)
    for field in ('keyword', 'source_title', 'coupang_name', 'features', 'options',
                  'material', 'size_table', 'color_images', 'origin', 'category'):
        p[field] = str(p.get(field) or '')
    for field in ('images', 'detail_imgs'):
        value = p.get(field)
        p[field] = [str(x) for x in value if x] if isinstance(value, (list, tuple)) else []
    cvc = _cv(c)
    p = dict(p, _canva=cv.pieces_for(cvc, MEDIA, p['id']), **_tpl_for(c, p['id']))   # v107 캔바 조각 · v108 미니멀 템플릿 설정
    if reset_name:
        p['coupang_name'] = ''
    if copy:
        how = '저장된 컨셉·문구'
    else:
        copy, how = get_copy(c, p)
        if not copy:   # v117: AI 없이(토큰 0) — 저장된 컨셉 또는 상품 정보로 만든 기본 문구
            from . import coupang_std
            copy = p.get('copy_json') or coupang_std.auto_copy(p)
            how += ' · ' + ('저장된 컨셉·문구' if p.get('copy_json') else '상품 정보로 만든 기본 문구 (토큰 0)')
    a = ai_settings(c)
    try:
        out = core.build(p, costs(c), db.get_setting(c, 'notice', None), CHROME['path'], copy,
                         themes or (list(detail.THEMES) if all_themes else [a['theme']]), (themes or [a['theme']])[0])
    except (TypeError, ValueError, AttributeError, KeyError) as exc:
        # v115: 특정 템플릿/누락값 오류가 나도 상품은 유지하고 기본형 HTML 초안을 제공.
        # 완료로 표시하지 않으며, 등록·판매 가능 상태로 승격하지 않음.
        import traceback
        frames = traceback.extract_tb(exc.__traceback__)
        loc = f'{Path(frames[-1].filename).name}:{frames[-1].lineno}' if frames else 'unknown'
        db.log(c, 'ERROR', 'build', f'템플릿 예외 {type(exc).__name__}: {exc} ({loc}), 기본 초안으로 전환', p['sku'])
        missing, recommend = detail.check_inputs(p)
        try:
            draft = detail.render(p, theme='clean')
        except Exception as draft_exc:
            import html
            draft = '<div style="padding:24px;font-family:sans-serif"><h2>상품 상세페이지 준비 중</h2><p>' + html.escape(p.get('keyword') or '상품정보 확인 필요') + '</p><p>사진·옵션 등 실제 상품정보를 보완해 주세요.</p></div>'
            db.log(c, 'ERROR', 'build', f'기본형 렌더링도 실패: {draft_exc}', p['sku'])
        report = {'missing': missing, 'recommend': recommend, 'issues': [f'제작 오류 ({loc}): {type(exc).__name__}'],
                  'warnings': [], 'attempts': 0, 'log': ['오류 때문에 기본형 임시 초안으로 전환했어요'],
                  'dropped': [], 'height': 0}
        out = {'coupang_name': p.get('coupang_name') or p.get('keyword') or p['sku'],
               'detail_html': draft, 'detail_status': '정보 부족', 'detail_report': report,
               'detail_variants': {'clean': {'status': '정보 부족', 'html': draft,
                   'missing': missing, 'issues': report['issues'], 'log': report['log'], 'attempts': 0}},
               'theme': 'clean', 'copy_json': copy or {}, 'sell_price': p.get('sell_price') or 0}
    out['detail_report']['copy'] = how
    sid = cv.set_for(cvc, p['id'])
    out['detail_report']['canva'] = cvc['sets'][sid]['name'] if sid else ''
    from . import keywords as _K
    out['tags'] = ', '.join(_K.smart_tags(dict(p, coupang_name=out.get('coupang_name')), (db.get_setting(c, 'keywords', {}) or {}).get('rows', [])))
    out['status'] = '입력' if p.get('status') in ('실패', '준비완료') else p.get('status', '입력')
    db.update(c, p['id'], out)
    rep = out['detail_report']
    db.log(c, 'INFO' if out['detail_status'] == '완성' else 'WARN', 'build',
           f"상세페이지 {out['detail_status']} · 시도 {rep['attempts']}번" + (f" · 누락: {', '.join(rep['missing'])}" if rep['missing'] else '')
           + (f" · 검수 문제: {', '.join(rep['issues'])}" if rep['issues'] else ''), p['sku'])
    return out


@app.post('/product/{pid}/generate')
async def product_generate(request: Request):
    c = conn()
    pid = int(request.path_params['pid'])
    f = await request.form()
    out = _build_one(c, db.get(c, pid), bool(f.get('reset_name')))
    from . import detail
    each = ' · '.join(f"{detail.THEMES[t]['이름']} {v['status']}" for t, v in out['detail_variants'].items())
    return back(f'/product/{pid}', f"🛠 자동 제작 결과: {out['detail_status']} ({each})")


@app.post('/generate/all')
async def generate_all(request: Request):
    """같은 방식으로 일괄 제작 — 상품 1개가 '완성'된 뒤에만."""
    c = conn()
    allp = db.all_products(c)
    if not any(p.get('detail_status') == '완성' for p in allp):
        return back('/', '먼저 상품 1개를 [🛠 자동 제작]해서 "완성"이 나와야 일괄 제작을 할 수 있어요.')
    cnt = {}
    for p in allp:
        if p.get('detail_status') == '완성' and p.get('detail_html'):
            continue
        st0 = _build_one(c, p, all_themes=False)['detail_status']   # 일괄은 기본 디자인 1종 (시간 절약)
        cnt[st0] = cnt.get(st0, 0) + 1
    db.log(c, 'INFO', 'build', f'일괄 제작 {cnt}')
    return back('/', '일괄 제작: ' + (' · '.join(f'{k} {v}개' for k, v in cnt.items()) or '새로 만들 상품 없음'))


@app.get('/product/{pid}/detail')
async def product_detail_html(request: Request):
    p = db.get(conn(), int(request.path_params['pid']))
    t = request.query_params.get('theme')
    v = ((p or {}).get('detail_variants') or {}).get(t) if t else None
    body = (v or {}).get('html') or (p['detail_html'] if p and p['detail_html'] else '<p>아직 상세페이지가 없어요.</p>')
    return HTMLResponse('<!doctype html><html lang="ko"><head><meta charset="utf-8"></head><body style="margin:0;background:#fff">' + body + '</body></html>')


@app.post('/product/{pid}/import_detail')
async def import_detail(request: Request):
    """공급처 상세페이지 가져오기: 붙여 넣은 주소/HTML → 사진 골라내기 → 내려받아 확인(깨짐·아이콘·중복·글자 많음 추정)."""
    from . import importer, video
    f = await request.form()
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    urls, blocked = importer.extract_urls(f.get('paste', ''))
    if blocked:
        db.log(c, 'WARN', 'import_detail', f'다른 판매자 사이트 사진 {len(blocked)}장은 받지 않음 (저작권)', p['sku'])
    if not urls:
        return back(f'/product/{pid}', '사진 주소를 찾지 못했어요.' + (f' (쿠팡·스마트스토어 등 다른 판매자 사진 {len(blocked)}장은 저작권 때문에 받지 않아요)' if blocked else ''))
    an = importer.analyze(urls, IMPORT_LOADER['fn'] or video.load_image)
    db.update(c, pid, {'supplier_imgs': an})
    kept = sum(1 for a in an if a['keep'])
    db.log(c, 'INFO', 'import_detail', f'사진 {len(an)}장 확인 · 사용 {kept}장 · 제외 {len(an) - kept}장', p['sku'])
    return back(f'/product/{pid}', f'공급처 사진 {len(an)}장을 확인했어요: 사용 {kept}장 · 자동 제외 {len(an) - kept}장. 아래에서 고르고 [이 사진으로 상세페이지 만들기]를 누르세요.'
                + (f' (다른 판매자 사진 {len(blocked)}장은 받지 않음)' if blocked else ''))


@app.post('/product/{pid}/import_apply')
async def import_apply(request: Request):
    from . import importer
    f = await request.form()
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    keep = set(f.getlist('keep')) if hasattr(f, 'getlist') else set()
    an = [dict(a, keep=importer.key(a['url']) in keep and a['w'] > 0) for a in (p.get('supplier_imgs') or [])]
    upd = importer.apply(p, an)
    upd.update({'supplier_imgs': an, 'img_rights': '확인함' if f.get('rights') == 'on' else ''})
    db.update(c, pid, upd)
    db.log(c, 'INFO', 'import_apply', f"상세 사진 {len(upd['detail_imgs'])}장 사용 · 사용 확인 {'O' if upd['img_rights'] else 'X'}", p['sku'])
    out = _build_one(c, db.get(c, pid))
    return back(f'/product/{pid}', f"공급처 사진 {len(upd['detail_imgs'])}장으로 만들었어요 → {out['detail_status']}")


@app.get('/product/{pid}/export.zip')
async def export_zip(request: Request):
    import io
    import tempfile
    import zipfile
    from starlette.responses import Response
    from . import detail
    c = conn()
    p = db.get(c, int(request.path_params['pid']))
    if not p or p.get('detail_status') != '완성':
        return back(f"/product/{request.path_params['pid']}", '검수를 통과한(완성) 상세페이지만 이미지로 내보낼 수 있어요.')
    with tempfile.TemporaryDirectory() as td:
        try:
            files = detail.export_jpgs(p['detail_html'], td, CHROME['path'], height=(p.get('detail_report') or {}).get('height'))
        except Exception as e:  # noqa: BLE001
            db.log(c, 'ERROR', 'export', str(e), p['sku'])
            return back(f"/product/{p['id']}", f'이미지로 바꾸지 못했어요: {e}')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            for fp in files:
                z.write(fp, f"{p['sku']}_{fp.name}")
    db.log(c, 'INFO', 'export', f'상세페이지 JPG {len(files)}장', p['sku'])
    return Response(buf.getvalue(), media_type='application/zip', headers={'Content-Disposition': f"attachment; filename=\"{p['sku']}_detail.zip\""})


@app.post('/product/{pid}/theme')
async def product_theme(request: Request):
    f = await request.form()
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    v = (p.get('detail_variants') or {}).get(f.get('theme'))
    if not v:
        return back(f'/product/{pid}', '그 디자인은 아직 안 만들었어요.')
    rep = dict(p.get('detail_report') or {}, missing=v['missing'], issues=v['issues'], log=v['log'], attempts=v['attempts'])
    db.update(c, pid, {'theme': f.get('theme'), 'detail_html': v['html'], 'detail_status': v['status'], 'detail_report': rep})
    db.log(c, 'INFO', 'theme', f"디자인 선택: {f.get('theme')} ({v['status']})", p['sku'])
    return back(f'/product/{pid}', '이 디자인으로 정했어요.')


@app.post('/product/{pid}/video')
async def product_video(request: Request):
    from . import video
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    q = dict(p)
    if p.get('main_nobg') and (MEDIA / p['main_nobg']).exists() and q.get('images'):
        q['images'] = [str(MEDIA / p['main_nobg'])] + q['images'][1:]   # 배경 지운 메인 사진 사용
    name = f"{p['sku']}.mp4"
    r = video.make_video(q, MEDIA / name, p.get('copy_json') or {})
    if r['ok']:
        db.update(c, pid, {'video_path': name})
    db.log(c, 'INFO' if r['ok'] else 'ERROR', 'video', r['message'], p['sku'])
    return back(f'/product/{pid}', ('🎬 영상을 만들었어요: ' if r['ok'] else '영상 실패: ') + r['message'])


@app.post('/product/{pid}/nobg')
async def product_nobg(request: Request):
    from . import bgremove, video
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    if not bgremove.available():
        db.log(c, 'WARN', 'nobg', 'rembg 미설치', p['sku'])
        return back(f'/product/{pid}', '배경 제거 도구(rembg)가 아직 설치되지 않았어요 → [쿠팡 연결·설정] 아래 설치 안내를 보세요.')
    if not p.get('images'):
        return back(f'/product/{pid}', '메인 사진이 없어요.')
    name = f"{p['sku']}_main_nobg.jpg"
    try:
        bgremove.process(p['images'][0], MEDIA / name, video.load_image, BGREMOVER['fn'])
    except Exception as e:  # noqa: BLE001
        db.log(c, 'ERROR', 'nobg', str(e)[:300], p['sku'])
        return back(f'/product/{pid}', f'배경 제거 실패: {e}')
    db.update(c, pid, {'main_nobg': name})
    db.log(c, 'INFO', 'nobg', '메인 사진 배경 제거', p['sku'])
    return back(f'/product/{pid}', '메인 사진 배경을 지웠어요 (영상·내려받기에 사용).')


@app.get('/media/{name}')
async def media(request: Request):
    from starlette.responses import FileResponse
    name = request.path_params['name']
    f = MEDIA / name
    if '/' in name or '..' in name or not f.is_file():
        return PlainTextResponse('없음', status_code=404)
    return FileResponse(str(f))


@app.post('/ai/settings')
async def ai_settings_save(request: Request):
    f = await request.form()
    c = conn()
    a = ai_settings(c)
    a.update({'use_gemini': f.get('use_gemini') == 'on', 'daily_max': int(f.get('daily_max') or 30), 'theme': f.get('theme') or 'clean'})
    db.set_setting(c, 'ai', a)
    if (f.get('gemini_key') or '').strip():
        try:
            __import__('keystore').save('shop-gemini', {'GEMINI_API_KEY': f.get('gemini_key').strip()})
            db.log(c, 'INFO', 'gemini_key', '키체인에 저장 (값은 기록 안 함)')
        except Exception as e:  # noqa: BLE001
            return back('/coupang', f'Gemini 키 저장 실패: {e}')
    db.log(c, 'INFO', 'settings', f"AI 설정: Gemini {'켬' if a['use_gemini'] else '끔'} · 하루 {a['daily_max']}번 · 기본 디자인 {a['theme']}")
    return back('/coupang', '저장했어요.')


@app.post('/import')
async def import_csv(request: Request):
    f = await request.form()
    up = f.get('file')
    c = conn()
    if not up or not hasattr(up, 'read'):
        return back('/', 'CSV 파일을 골라 주세요.')
    rows, errs = core.read_csv(await up.read())
    for r in rows:
        r['data_source'] = 'CSV'
        db.insert(c, r)
    for e in errs:
        db.log(c, 'ERROR', 'import', e)
    db.log(c, 'INFO', 'import', f'CSV {len(rows)}개 가져옴, 오류 {len(errs)}개')
    return back('/', f'{len(rows)}개 가져왔어요.' + (f' 오류 {len(errs)}개 → 기록 확인' if errs else ''))


@app.get('/import/template.csv')
async def import_template(request: Request):
    return PlainTextResponse(core.csv_template(), media_type='text/csv; charset=utf-8',
                             headers={'Content-Disposition': 'attachment; filename="products_template.csv"'})


@app.post('/register')
async def register(request: Request):
    f = await request.form()
    c = conn()
    ids = [int(x) for x in f.getlist('ids')] if hasattr(f, 'getlist') else []
    prods = [p for p in db.all_products(c) if (not ids or p['id'] in ids)]
    s = dict(cset(c))
    summ = cpg.register_many(prods, s, CREDS['fn'](), lambda lv, a, m, sku='': db.log(c, lv, a, m, sku),
                             lambda pid, d: db.update(c, pid, d), UPLOAD_LOG)
    if summ.get('sales_stopped'):
        s['sales_stopped'] = True
        db.set_setting(c, 'coupang', s)
    msg = f"[{summ['모드']}] 성공 {summ['성공']} · 실패 {summ['실패']} · 건너뜀 {summ['건너뜀']}" + (f" · ⛔ {summ['멈춤']}" if summ['멈춤'] else '')
    return back('/', msg)



# v97: 연동 비밀정보는 OS 자격증명 보관함에만 저장. DB 및 화면에 원문 저장 금지.
@app.get('/settings/keys')
async def settings_keys(request: Request):
    import conn as service_catalog
    import keystore
    services = []
    for sid, item in service_catalog.SERVICES.items():
        if not item.get('keys'):
            continue
        saved = [bool(keystore.get(item['service'], key)) for key in item['keys']]
        services.append(dict(id=sid, name=item['이름'], purpose=item['용도'],
                             keys=item['keys'], labels=item['labels'], saved=saved,
                             ready=all(saved), instructions=item['발급']))
    return page('keys_settings.html', services=services, msg=request.query_params.get('msg', ''))

@app.post('/settings/keys/{service_id}')
async def settings_keys_save(service_id: str, request: Request):
    import conn as service_catalog
    import keystore
    item = service_catalog.SERVICES.get(service_id)
    if not item or not item.get('keys'):
        return back('/settings/keys', '지원하지 않는 서비스입니다.')
    f = await request.form()
    vals = {key: str(f.get(key) or '').strip() for key in item['keys']}
    if not any(vals.values()):
        return back('/settings/keys', '새 키를 입력해 주세요.')
    # 부분 업데이트 가능 · 저장 직후 다시 읽어서 확인 (v100)
    try:
        keystore.save_checked(item['service'], vals)
    except Exception as e:  # noqa: BLE001
        return back(str(f.get('back') or '/settings/keys'), f'저장 실패: {str(e)[:120]} → ⚙️ 설정의 [🧪 저장 시험]으로 원인을 확인해 주세요.')
    if f.get('back') == '/settings':
        return back('/settings', item['이름'] + ' 키를 저장하고 다시 읽어서 확인했어요 ✅')
    return back('/settings/keys', item['이름'] + ' 키를 안전하게 저장했어요. 연결 확인은 해당 서비스 메뉴에서 진행해 주세요.')

@app.post('/settings/keys/{service_id}/delete')
async def settings_keys_delete(service_id: str, request: Request):
    import conn as service_catalog
    import keystore
    item = service_catalog.SERVICES.get(service_id)
    if not item or not item.get('keys'):
        return back('/settings/keys', '지원하지 않는 서비스입니다.')
    try:
        keystore.delete(item['service'], item['keys'])
    except Exception:
        return back('/settings/keys', '삭제에 실패했어요. 운영체제 자격 증명 저장소를 확인해 주세요.')
    return back('/settings/keys', item['이름'] + '에 저장된 키를 삭제했어요.')

@app.get('/coupang')
async def coupang_page(request: Request):
    c = conn()
    creds = CREDS['fn']()
    from . import bgremove, detail
    return page('coupang.html', s=cset(c), has_key=bool(creds), vendor=(creds or ('', '', ''))[2], mode=cpg.mode_of(cset(c), creds),
                ai=ai_settings(c), gem_key=bool(GEMINI['key']()), gem_today=gemini_today(c), themes=detail.THEMES, rembg=bgremove.available(),
                costs=costs(c), notice=db.get_setting(c, 'notice', core.NOTICE_DEFAULT), msg=request.query_params.get('msg', ''),
                result=None, labels=CP_LABELS, regs=[p for p in db.all_products(c) if p.get('seller_product_id')],
                ready=sum(1 for p in db.all_products(c) if not core.readiness(p) and p.get('status') != '등록됨'))


@app.post('/coupang/keys')
async def coupang_keys(request: Request):
    f = await request.form()
    c = conn()
    try:
        cp.keychain_save({cp.ENV_ACCESS: f.get('access', ''), cp.ENV_SECRET: f.get('secret', ''), cp.ENV_VENDOR: f.get('vendor', '')})
        db.log(c, 'INFO', 'coupang_keys', '키체인에 저장 (키 값은 기록 안 함)')
        return back('/coupang', '키를 맥 키체인에 저장했어요. [연결 테스트]를 눌러 주세요.')
    except (ValueError, RuntimeError, OSError) as e:
        db.log(c, 'ERROR', 'coupang_keys', str(e))
        return back('/coupang', f'저장 못 했어요: {e}')


@app.post('/coupang/settings')
async def coupang_settings(request: Request):
    f = await request.form()
    c = conn()
    s = cset(c)
    s.update({'mode': 'live' if f.get('mode') == 'live' else 'test', 'wing_id': f.get('wing_id', '').strip(),
              'category_code': int(f['category_code']) if str(f.get('category_code', '')).isdigit() else None,
              'sales_stopped': f.get('sales_stopped') == 'on'})
    for k in CP_FIELDS:
        if f.get(k) is not None:
            v = str(f.get(k)).strip()
            s[k] = int(v) if k in CP_INT and v.isdigit() else v
    db.set_setting(c, 'coupang', s)
    cs = {}
    for k, v in core.COST_DEFAULTS.items():
        if f.get('cost_' + k) not in (None, ''):
            try:
                cs[k] = type(v)(float(f.get('cost_' + k)))
            except ValueError:
                pass
    db.set_setting(c, 'costs', cs)
    if f.get('notice') is not None:
        db.set_setting(c, 'notice', f.get('notice'))
    db.log(c, 'INFO', 'settings', f"모드 {s['mode']} · 판매중지 {s['sales_stopped']}")
    return back('/coupang', '저장했어요.')


CP_FIELDS = ('cp_brand', 'cp_model_prefix', 'cp_ship_days', 'cp_delivery_charge', 'cp_return_charge', 'cp_delivery_company', 'cp_maker', 'cp_as_phone')
CP_INT = ('cp_ship_days', 'cp_delivery_charge', 'cp_return_charge')
CP_LABELS = {'cp_brand': ('브랜드 (2026-08-01부터 필수 · 자체 브랜드명)', ''), 'cp_model_prefix': ('품번 앞글자 (품번 = 앞글자+상품코드)', ''),
             'cp_ship_days': ('출고 소요일 (일)', 3), 'cp_delivery_charge': ('배송비 (0 = 무료배송)', 0),
             'cp_return_charge': ('반품 배송비 (편도)', 5000), 'cp_delivery_company': ('택배사 코드 (CJGLS·HANJIN·LOTTE·EPOST)', 'CJGLS'),
             'cp_maker': ('제조자/수입자 (상품정보고시)', ''), 'cp_as_phone': ('A/S 전화번호', '')}


@app.post('/coupang/test')
async def coupang_test(request: Request):
    c = conn()
    r = cpg.test_connection(CREDS['fn']())
    db.log(c, 'INFO' if r['ok'] else ('WARN' if r['mode'] == 'test' else 'ERROR'), 'coupang_test', r['message'])
    return back('/coupang', ('✅ ' if r['ok'] else '⚠️ ') + r['message'])


@app.post('/coupang/price')
async def coupang_price(request: Request):
    f = await request.form()
    c = conn()
    try:
        cpg.update_price(f.get('vid'), f.get('price'), CREDS['fn']())
        db.log(c, 'INFO', 'price', f"옵션 {f.get('vid')} → {f.get('price')}원")
        return back('/coupang', '가격을 바꿨어요.')
    except (cp.CoupangAPIError, ValueError) as e:
        db.log(c, 'ERROR', 'price', str(e))
        return back('/coupang', f'가격 수정 실패: {e}')


@app.get('/coupang/inventory')
async def coupang_inventory(request: Request):
    c = conn()
    try:
        r = cpg.inventory(request.query_params.get('vid'), CREDS['fn']())
        db.log(c, 'INFO', 'inventory', str(r))
        return JSONResponse({'ok': True, 'data': r})
    except (cp.CoupangAPIError, ValueError, TypeError) as e:
        db.log(c, 'ERROR', 'inventory', str(e))
        return JSONResponse({'ok': False, 'error': str(e)})


@app.get('/coupang/orders')
async def coupang_orders(request: Request):
    c = conn()
    try:
        r = cpg.orders(CREDS['fn'](), int(request.query_params.get('days') or 7))
        db.log(c, 'INFO', 'orders', f'{len(r)}건')
        return JSONResponse({'ok': True, 'data': r})
    except (cp.CoupangAPIError, ValueError) as e:
        db.log(c, 'ERROR', 'orders', str(e))
        return JSONResponse({'ok': False, 'error': str(e)})


@app.get('/logs')
async def logs_page(request: Request):
    return page('logs.html', logs=db.logs(conn(), 300))


@app.get('/api/products')
async def api_products(request: Request):
    c = conn()
    s = costs(c)
    return JSONResponse([dict({k: v for k, v in p.items() if k != 'detail_html'}, margin=core.margin(p, s)) for p in db.all_products(c)])



# ═══════════════════════════════════════════════ 📦 콘텐츠 등록 관리실
def _size(n):
    n = n or 0
    return f'{n / 1048576:.1f}MB' if n >= 1048576 else f'{max(1, round(n / 1024))}KB'


def _content_rows(c):
    from . import content
    pub = (db.get_setting(c, 'content', {}) or {}).get('public_base', '')
    rows = []
    for p in db.all_products(c):
        kind, d = content.detail_of(c, p['id'])
        v = content.video_of(c, p['id'])
        issues, _ = content.check(c, MEDIA, p, pub)
        rows.append(dict(p, d_kind=kind, d_files=d if kind == 'images' else ([d] if d else []), video=v, issues=issues,
                         state=content.reg_state(p, issues)))
    return rows, pub


@app.get('/content')
async def content_page(request: Request):
    from . import content
    c = conn()
    rows, pub = _content_rows(c)
    cnt = {k: sum(1 for r in rows if r['state'] == k) for k in ('승인 대기', '등록 대기', '테스트 통과', '등록 성공', '등록 실패', '수정 필요')}
    return page('content.html', rows=rows, pending=content.files(c, state='확인 대기'), products=db.all_products(c), cnt=cnt, pub=pub,
                sites=content.SITES, video_ok=content.VIDEO_UPLOAD_SUPPORTED, mode=cpg.mode_of(cset(c), CREDS['fn']()),
                msg=request.query_params.get('msg', ''), mb=_size)


@app.post('/content/upload')
async def content_upload(request: Request):
    from . import content, video
    f = await request.form()
    c = conn()
    kind = f.get('kind') if f.get('kind') in ('detail', 'video') else None
    ups = [u for u in (f.getlist('files') if hasattr(f, 'getlist') else []) if hasattr(u, 'read')]
    if not ups:
        return back('/content', '파일을 골라 주세요.')
    prods = db.all_products(c)
    ok, wait, errs = 0, 0, []
    for u in ups:
        try:
            r = content.save_upload(c, MEDIA, u.filename, await u.read(), prods, video.find_ffmpeg(), kind)
            ok += r['match_state'] == '연결됨'
            wait += r['match_state'] != '연결됨'
            db.log(c, 'INFO', 'content_upload', f"{r['filename']} → {r['match_state']} ({r['match_reason']})")
        except ValueError as e:
            errs.append(str(e))
            db.log(c, 'ERROR', 'content_upload', str(e))
    return back('/content', f'{ok + wait}개 저장: 자동 연결 {ok} · 확인 대기 {wait}' + (f" · 저장 못 함 {len(errs)}: {' / '.join(errs[:3])}" if errs else ''))


@app.post('/content/connect')
async def content_connect(request: Request):
    from . import content
    f = await request.form()
    c = conn()
    if not str(f.get('product_id', '')).isdigit():
        return back('/content', '연결할 상품을 골라 주세요.')
    content.connect(c, f.get('fid'), int(f['product_id']), replace=f.get('replace') == 'on')
    db.log(c, 'INFO', 'content_connect', f"{f.get('fid')} → 상품 {f['product_id']}" + (' (교체)' if f.get('replace') == 'on' else ''))
    return back('/content', '연결했어요.')


@app.post('/content/delete')
async def content_delete(request: Request):
    from . import content
    f = await request.form()
    c = conn()
    content.remove(c, MEDIA, f.get('fid'))
    db.log(c, 'INFO', 'content_delete', str(f.get('fid')))
    return back(f.get('next') or '/content', '삭제했어요.')


@app.post('/content/replace/{pid}')
async def content_replace(request: Request):
    """상품별 상세페이지/영상 교체: 새 파일 올리기 → 이 상품에 연결 → 같은 종류의 이전 파일은 떼어 냄."""
    from . import content, video
    f = await request.form()
    c = conn()
    pid = int(request.path_params['pid'])
    ups = [u for u in (f.getlist('files') if hasattr(f, 'getlist') else []) if hasattr(u, 'read')]
    kind = f.get('kind')
    if not ups:
        return back(f'/content/preview/{pid}', '파일을 골라 주세요.')
    first = True
    for u in ups:
        try:
            r = content.save_upload(c, MEDIA, u.filename, await u.read(), [], video.find_ffmpeg(), kind)
        except ValueError as e:
            return back(f'/content/preview/{pid}', str(e))
        content.connect(c, r['id'], pid, replace=first)
        first = False
    db.log(c, 'INFO', 'content_replace', f'{kind} {len(ups)}개로 교체', db.get(c, pid)['sku'])
    return back(f'/content/preview/{pid}', '교체했어요.')


@app.get('/content/preview/{pid}')
async def content_preview(request: Request):
    from . import content
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    if not p:
        return back('/content', '상품을 찾을 수 없어요.')
    kind, body = content.mobile_html(c, '/media', pid)
    _, d = content.detail_of(c, pid)
    html_src = (MEDIA / d['stored']).read_text(encoding='utf-8', errors='ignore') if kind == 'html' else ''
    rows, pub = _content_rows(c)
    r = next(x for x in rows if x['id'] == pid)
    return page('content_preview.html', p=p, r=r, kind=kind, body=body, html_src=html_src, v=content.video_of(c, pid),
                mb=_size, msg=request.query_params.get('msg', ''), video_ok=content.VIDEO_UPLOAD_SUPPORTED)


@app.get('/media/content/{name}')
async def media_content(request: Request):
    from starlette.responses import FileResponse
    name = request.path_params['name']
    f = MEDIA / 'content' / name
    if '/' in name or '..' in name or not f.is_file():
        return PlainTextResponse('없음', status_code=404)
    return FileResponse(str(f))


@app.get('/media/real/{name}')
async def media_real(request: Request):
    from starlette.responses import FileResponse
    name = request.path_params['name']
    f = MEDIA / 'real' / name
    if '/' in name or '..' in name or not f.is_file():
        return PlainTextResponse('없음', status_code=404)
    return FileResponse(str(f))


@app.post('/content/approve')
async def content_approve(request: Request):
    """승인 체크·재고 저장 — 승인한 상품만 쿠팡에 등록돼요."""
    f = await request.form()
    c = conn()
    on = set(f.getlist('approve')) if hasattr(f, 'getlist') else set()
    n = 0
    for p in db.all_products(c):
        upd = {}
        if f.get(f"seen_{p['id']}"):
            upd['approved'] = '승인' if str(p['id']) in on else ''
            n += str(p['id']) in on
        st_ = f.get(f"stock_{p['id']}")
        if st_ not in (None, '') and str(st_).isdigit():
            upd['stock'] = int(st_)
        if upd:
            c.execute(f"UPDATE products SET {','.join(k + '=?' for k in upd)} WHERE id=?", [*upd.values(), p['id']])
    c.commit()
    db.log(c, 'INFO', 'approve', f'승인 {n}개')
    return back('/content', f'저장했어요 (승인 {n}개).')


@app.post('/content/settings')
async def content_settings(request: Request):
    f = await request.form()
    c = conn()
    pub = (f.get('public_base') or '').strip()
    if pub and not re.match(r'^https?://', pub):
        return back('/content', '공개 이미지 주소는 http(s)로 시작해야 해요.')
    db.set_setting(c, 'content', {'public_base': pub})
    db.log(c, 'INFO', 'settings', f"공개 이미지 주소: {pub or '없음'}")
    return back('/content', '저장했어요.')


@app.post('/content/register')
async def content_register(request: Request):
    """승인한 상품만 일괄 등록 · only=failed 이면 실패한 상품만 다시. 검증에 걸리면 '수정 필요'로 두고 보내지 않음."""
    from . import content
    f = await request.form()
    c = conn()
    only_failed = f.get('only') == 'failed'
    rows, pub = _content_rows(c)
    targets, fixes = [], 0
    for r in rows:
        if not r.get('approved') or r['status'] == '등록됨':
            continue
        if only_failed and r['status'] != '실패':
            continue
        issues, html = content.check(c, MEDIA, r, pub)
        if issues:
            fixes += 1
            db.update(c, r['id'], {'last_error': '수정 필요: ' + ' · '.join(issues)})
            db.log(c, 'WARN', 'content_register', '수정 필요: ' + ' · '.join(issues), r['sku'])
            continue
        targets.append(dict(r, detail_html=html, detail_status='', detail_imgs=[], status='입력' if r['status'] == '실패' else r['status']))
    if not targets:
        return back('/content', f'보낼 상품이 없어요 (승인한 상품 중 수정 필요 {fixes}개).' if fixes else '승인한 상품이 없어요. 표에서 [승인]을 체크하고 저장하세요.')
    summ = cpg.register_many(targets, cset(c), CREDS['fn'](), lambda lv, a, m, sku='': db.log(c, lv, a, m, sku),
                             lambda pid, d: db.update(c, pid, d), UPLOAD_LOG)
    if summ.get('sales_stopped'):
        s0 = cset(c)
        s0['sales_stopped'] = True
        db.set_setting(c, 'coupang', s0)
    vid = '' if content.VIDEO_UPLOAD_SUPPORTED else ' · 상품영상은 쿠팡 API 등록 방식 미확인이라 보내지 않았어요'
    return back('/content', f"[{summ['모드']}] 성공 {summ['성공']} · 실패 {summ['실패']} · 건너뜀 {summ['건너뜀']} · 수정 필요 {fixes}"
                + (f" · ⛔ {summ['멈춤']}" if summ['멈춤'] else '') + vid)


# ═══════════════════════════════════════════════ 🇨🇳 차이나꾹 연결 · 💲 가격 추천 · 🚀 쿠팡 운영 (v48)
from . import chinaggook2 as cg2  # noqa: E402

EXT_ORIGIN = re.compile(r'^chrome-extension://[a-p]{32}$')


@app.get('/chinaggook')
async def chinaggook_page(request: Request):
    c = conn()
    rows = [p for p in db.all_products(c) if p.get('cg_code')]
    raw = (request.query_params.get('code') or '').strip()
    code = cg2.code_of(raw) or (raw if re.fullmatch(r'\d{9,15}', raw) else '')
    selected = next((p for p in rows if str(p.get('cg_code')) == code), None) if code else None
    kw = (request.query_params.get('kw') or '').strip()[:80]
    search_url = cg2.search_url(kw) if kw else ''
    # 차이나꾹의 PC 주소는 사용자가 제공한 실제 상세페이지 주소 형식.
    # 사이트가 iframe 또는 비로그인 접근을 차단하면 새 창을 사용해야 함.
    preview_url = f'{cg2.BASE}/home/product/view.php?id={code}' if code else ''
    return page('chinaggook.html', rows=rows, cats=list(core.CATEGORIES), base=cg2.BASE, wing=cg2.WING, rate=costs(c)['rate'],
                quick=CG_QUICK, recent=db.get_setting(c, 'cg_recent', []) or [],
                code=code, preview_url=preview_url, selected=selected, kw=kw, search_url=search_url, msg=request.query_params.get('msg', ''))


@app.post('/api/chinaggook/coupang-prices/{pid}')
async def chinaggook_coupang_prices(request: Request, pid: int):
    """User-opened Coupang page via Chrome extension: retail comparable prices, never cost."""
    if not EXT_ORIGIN.fullmatch(request.headers.get('origin', '')):
        return JSONResponse({'ok': False, 'message': '쇼핑몰 도우미 확장에서만 전송할 수 있어요.'}, status_code=403)
    c = conn()
    product = db.get(c, pid)
    if not product:
        return JSONResponse({'ok': False, 'message': '상품이 없습니다.'}, status_code=404)
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({'ok': False, 'message': '잘못된 데이터'}, status_code=400)
    prices = []
    for item in (data.get('cards') or [])[:30]:
        if not isinstance(item, dict) or item.get('ad'):
            continue
        try: price = int(item.get('price') or 0)
        except (TypeError, ValueError): continue
        if 100 <= price <= 10000000: prices.append(price)
    if not prices:
        return JSONResponse({'ok': False, 'message': '쿠팡에서 가격을 읽지 못했어요. 검색어를 수정하거나 수동으로 입력하세요.'})
    db.update(c, pid, {'comp_prices': prices})
    # 비교상품은 실제 공급처 제품의 정보가 아닌 참고자료로만 저장. 임의로 소재/옵션/사진을 복제하지 않음.
    candidates = []
    for item in (data.get('cards') or [])[:30]:
        if not isinstance(item, dict) or item.get('ad'):
            continue
        title = re.sub(r'\s+', ' ', str(item.get('title') or '')).strip()[:150]
        cid = str(item.get('id') or '')
        if title and re.fullmatch(r'\d{5,16}', cid):
            candidates.append({'title': title, 'price': int(item.get('price') or 0),
                               'url': 'https://www.coupang.com/vp/products/' + cid})
    db.set_setting(c, 'coupang_similar_' + str(pid), {'items': candidates[:20], 'at': __import__('datetime').datetime.now().isoformat(timespec='minutes')})
    db.log(c, 'INFO', 'coupang_comparable', f'쿠팡 유사상품 {len(candidates)}개 및 경쟁가 {len(prices)}개 저장', product['sku'])
    # 상세페이지는 확인된 공급처 자료가 갖춰진 경우에만 제작 시도.
    prepared = False
    if data.get('one_click') and product.get('images') and (product.get('source_title') or product.get('features')):
        try:
            _build_one(c, db.get(c, pid), all_themes=False)
            prepared = True
        except Exception as e:
            db.log(c, 'WARN', 'auto_detail', '상세 제작 보류: ' + str(e)[:180], product['sku'])
    current = db.get(c, pid)
    missing = core.readiness(current)
    registration = '정보 검수 대기'
    # 요청한 원클릭 흐름: 계정 연결 및 판매자 원본정보 검증을 통과한 경우에만 쿠팡 임시저장.
    # 비슷한 경쟁상품 데이터로 소재·사진·옵션을 채우거나 바로 판매 개시하지 않는다.
    if data.get('one_click') and not missing and current.get('source_title') and current.get('images'):
        settings = dict(cset(c))
        creds = CREDS['fn']()
        if creds and cpg.mode_of(settings, creds) == 'live':
            try:
                summary = cpg.register_many([current], settings, creds,
                    lambda lv, act, msg, sku='': db.log(c, lv, act, msg, sku),
                    lambda target, changes: db.update(c, target, changes), UPLOAD_LOG)
                registration = '쿠팡 임시저장 성공' if summary['성공'] else '쿠팡 임시저장 실패 또는 보류'
            except Exception as exc:
                registration = '쿠팡 임시저장 보류: ' + str(exc)[:120]
        else:
            registration = '쿠팡 연결 또는 실제 모드 설정 필요'
    return JSONResponse({'ok': True, 'count': len(prices), 'candidates': len(candidates),
                         'min': min(prices), 'max': max(prices), 'detail_attempted': prepared,
                         'missing': missing, 'registration': registration,
                         'open': '/product/' + str(pid) + '#coupang-similar',
                         'message': '유사상품 검색 및 등록 준비 처리 완료: ' + registration})


@app.post('/product/{pid}/competitor-prices')
async def competitor_prices_paste(request: Request, pid: int):
    c = conn()
    p = db.get(c, pid)
    if not p: return back('/chinaggook', '상품이 없습니다.')
    f = await request.form()
    prices = [int(x.replace(',', '')) for x in re.findall(r'\d{1,3}(?:,\d{3})+|\d{3,8}', str(f.get('prices') or '')) if 100 <= int(x.replace(',', '')) <= 10000000][:30]
    if not prices: return back(f'/product/{pid}', '쿠팡 판매가격을 입력해 주세요 (예: 15900, 16900).')
    db.update(c, pid, {'comp_prices': prices})
    return back(f'/product/{pid}', f'쿠팡 경쟁 판매가 {len(prices)}개 저장 완료! 추천가를 확인하세요. 중국 매입원가는 별도 확인이 필요해요.')


@app.post('/aliexpress/save-url')
async def aliexpress_save_url(request: Request):
    """Save an AliExpress item URL/id as a sourcing draft; never assume cost or item metadata."""
    from urllib.parse import urlparse
    f = await request.form()
    raw = str(f.get('url') or '').strip()
    url = raw
    if re.fullmatch(r'\d{10,20}', raw):
        item_id = raw
        url = f'https://www.aliexpress.com/item/{item_id}.html'
    else:
        try:
            parsed = urlparse(raw)
            host = (parsed.hostname or '').lower()
            if parsed.scheme != 'https' or not (host == 'aliexpress.com' or host.endswith('.aliexpress.com')):
                return back('/studio', '알리익스프레스의 HTTPS 상품 링크나 상품번호를 입력해 주세요.')
            match = re.search(r'/item/(?:[^/]*?/)?(\d{10,20})\.html', parsed.path)
            if not match:
                return back('/studio', '알리 개별 상품 링크만 저장할 수 있어요. 검색 결과 링크가 아니라 상품 상세 주소를 복사해 주세요.')
            item_id = match.group(1)
            url = f'https://www.aliexpress.com/item/{item_id}.html'
        except Exception:
            return back('/studio', '알리 상품 링크를 확인해 주세요.')
    c = conn()
    found = next((p for p in db.all_products(c) if p.get('source_url') == url), None)
    if found:
        return back(f"/product/{found['id']}", f'기존 알리 상품 {item_id}를 열었어요.')
    try:
        pid = db.insert(c, {'keyword': f'알리 상품 {item_id}', 'source_url': url,
                'supplier': 'AliExpress', 'data_source': '알리 상품 URL 임시등록',
                'cost_cny': 0, 'cost_krw': 0, 'sell_price': 0, 'status': '정보입력대기'})
        if not db.get(c, pid):
            return back('/studio', '상품 저장을 확인하지 못했어요.')
        return back(f'/product/{pid}', f'알리 상품 {item_id} 임시저장 완료. 실제 가격·사진·옵션을 확인해 채워 주세요.')
    except Exception as exc:
        return back('/studio', f'알리 상품 저장 실패: {exc}')


@app.post('/chinaggook/save-code')
async def chinaggook_save_code(request: Request):
    """상품번호만으로도 쇼핑몰에 임시 저장한다. 가격/이미지는 모르는 값 그대로 둔다."""
    f = await request.form()
    raw = str(f.get('code') or '').strip()
    code = cg2.code_of(raw) or (raw if re.fullmatch(r'\d{9,15}', raw) else '')
    if not code:
        return back('/chinaggook', '저장 실패: 차이나꾹 상품번호(9~15자리 숫자) 또는 상품 URL을 입력해 주세요.')
    c = conn()
    existing = next((p for p in db.all_products(c) if str(p.get('cg_code')) == code), None)
    if existing:
        return back(f"/product/{existing['id']}", f'이미 저장된 상품번호 {code}를 열었어요. 가격·이미지는 상품 정보를 가져와 채워 주세요.')
    url = f'{cg2.BASE}/home/product/view.php?id={code}'
    cg = {'code': code, 'url': url, 'url_1688': cg2.url_1688(code), 'source': '상품번호 임시등록', 'at': db.now(),
          'pending': True, 'krw': None, 'stock': None, 'rows': [], 'risk': [], 'est': False}
    row = {'keyword': f'차이나꾹 상품 {code}', 'source_title': '', 'category': '',
           'source_url': url, 'cg_code': code, 'cg_info': cg, 'cost_cny': 0,
           'sell_price': 0, 'data_source': '차이나꾹 상품번호 임시등록', 'status': '정보입력대기'}
    try:
        pid = db.insert(c, row)
        if not db.get(c, pid):
            return back('/chinaggook', '저장 오류: 상품이 데이터베이스에 기록되지 않았어요.')
        db.log(c, 'INFO', 'chinaggook', f'상품번호 임시 저장 완료 {code}', db.get(c, pid)['sku'])
    except Exception as exc:
        db.log(c, 'ERROR', 'chinaggook', f'상품번호 저장 실패 {code}: {exc}')
        return back('/chinaggook', f'저장 실패: {exc}')
    return back(f'/product/{pid}', f'상품번호 {code} 임시 저장 완료! 상품명·매입가·사진은 아직 비어 있어요. 차이나꾹에서 복사하여 채워 주세요.')


CG_QUICK = ['요가복 세트', '요가 레깅스', '테니스복', '테니스 스커트', '필라테스복', '스포츠브라', '운동복 세트', '러닝복', '골프웨어', '헬스복']


@app.get('/api/products/stamp')
async def products_stamp(request: Request):
    """반쪽 창에서 [➕ 쇼핑몰로] 하면 왼쪽 쇼핑몰 화면이 저절로 새로 보이게."""
    r = conn().execute('SELECT COUNT(*), COALESCE(MAX(updated_at), "") FROM products').fetchone()
    return JSONResponse({'stamp': f'{r[0]}|{r[1]}'})


@app.get('/chinaggook/search')
async def chinaggook_search(request: Request):
    """키워드 → 차이나꾹 검색 결과 화면으로 바로 (1688 상품 목록)."""
    kw = (request.query_params.get('kw') or '').strip()[:60]
    if not kw:
        return back('/chinaggook', '찾을 키워드를 적어 주세요.')
    c = conn()
    recent = [k for k in (db.get_setting(c, 'cg_recent', []) or []) if k != kw]
    db.set_setting(c, 'cg_recent', ([kw] + recent)[:12])
    return RedirectResponse(cg2.search_url(kw), status_code=303)


@app.post('/open_mode')
async def open_mode_save(request: Request):
    f = await request.form()
    c = conn()
    m = open_mode()
    for k in ('cg', 'tools'):
        if f.get(k) in ('same', 'new', 'half'):
            m[k] = f.get(k)
    db.set_setting(c, 'open_mode', m)
    return back(str(f.get('back') or '/') if str(f.get('back') or '/').startswith('/') else '/',
                f"기본 열기: 차이나꾹 = {OPEN_NAMES[m['cg']]} · 바로가기 사이트 = {OPEN_NAMES[m['tools']]}")


@app.get('/chinaggook/open')
async def chinaggook_open(request: Request):
    """상품코드(또는 1688 주소)로 차이나꾹 상품 화면 열기."""
    q = request.query_params.get('code', '')
    code = cg2.code_of(q) or (q.strip() if re.fullmatch(r'\d{9,15}', q.strip()) else '')
    if not code:
        return back('/chinaggook', '상품코드(숫자 9~15자리)를 적어 주세요.')
    to = request.query_params.get('to')
    return RedirectResponse(cg2.url_1688(code) if to == '1688' else cg2.product_url(code), status_code=303)


def _cg_msg(r):
    parts = [f"{'🆕' if how == '새로' else '✏️'} {t[:24] or pid}" + (' — ' + ' / '.join(w) if w else '') for pid, how, t, w in r['saved']]
    return (f"차이나꾹에서 {len(r['saved'])}개 가져왔어요: " + ' · '.join(parts) if r['saved'] else '') + ((' ⚠️ ' + ' / '.join(r['errors'])) if r['errors'] else '')


@app.post('/chinaggook/paste')
async def chinaggook_paste(request: Request):
    f = await request.form()
    c = conn()
    imgs = core.clean_images(f.get('images', ''))
    r = cg2.import_text(c, f.get('text', ''), imgs, costs(c)['rate'], f.get('category', ''), f.get('url', ''), '차이나꾹 붙여넣기')
    if len(r['saved']) == 1:
        return back(f"/product/{r['saved'][0][0]}", _cg_msg(r) + ' → 아래 [🛠 자동 제작]을 누르세요.')
    return back('/chinaggook', _cg_msg(r) or '가져온 게 없어요.')


@app.post('/chinaggook/paste-auto')
async def chinaggook_paste_auto(request: Request):
    """Auto-save pasted product info and return explicit success/error JSON, without navigating on failure."""
    f = await request.form()
    raw = str(f.get('text') or '').strip()
    # 상품번호만 붙여넣은 경우: 상품정보로 오인해 실패시키지 않고 번호를 임시 저장한다.
    # 실제 가격·사진·옵션을 찾았다는 뜻은 아니다.
    code_only = cg2.code_of(raw) or (raw if re.fullmatch(r'\d{9,15}', raw) else '')
    if code_only and (re.fullmatch(r'\d{9,15}', raw) or re.fullmatch(r'(?i)(?:상품\s*(?:코드|번호)\s*[:：]?\s*)\d{9,15}', raw) or (raw.startswith('https://') and len(raw.splitlines()) == 1)):
        # URLs are accepted only from the two recognized origin sites, never arbitrary links.
        if raw.startswith('https://'):
            from urllib.parse import urlparse
            host = (urlparse(raw).hostname or '').lower()
            if host not in ('chinaggook.domeggook.com', 'detail.1688.com'):
                return JSONResponse({'ok': False, 'message': '차이나꾹 또는 1688 상품 상세주소만 사용할 수 있어요.'}, status_code=400)
        c = conn()
        existing = next((p for p in db.all_products(c) if str(p.get('cg_code')) == code_only), None)
        if existing:
            return JSONResponse({'ok': True, 'pending': True, 'existing': True, 'message': f'상품번호 {code_only}는 이미 저장되어 있어요. 상품명·가격·사진은 원본에서 별도 가져와야 합니다.', 'open': f"/product/{existing['id']}", 'code': code_only, 'count': 1})
        url = f'{cg2.BASE}/home/product/view.php?id={code_only}'
        cg = {'code': code_only, 'url': url, 'url_1688': cg2.url_1688(code_only), 'source': '상품번호 임시등록', 'at': db.now(), 'pending': True, 'krw': None, 'stock': None, 'rows': [], 'risk': [], 'est': False}
        row = {'keyword': f'차이나꾹 상품 {code_only}', 'source_title': '', 'category': '', 'source_url': url, 'cg_code': code_only, 'cg_info': cg, 'cost_cny': 0, 'sell_price': 0, 'data_source': '차이나꾹 상품번호 임시등록', 'status': '정보입력대기'}
        try:
            pid = db.insert(c, row)
            if not db.get(c, pid):
                raise RuntimeError('저장된 상품을 확인할 수 없습니다')
        except Exception:
            return JSONResponse({'ok': False, 'message': '상품번호 임시 저장에 실패했습니다. 실행창 오류를 확인해 주세요.'}, status_code=500)
        return JSONResponse({'ok': True, 'pending': True, 'existing': False, 'message': f'상품번호 {code_only} 임시 저장 완료. 상품명·가격·사진은 아직 가져오지 않았어요.', 'open': f'/product/{pid}', 'code': code_only, 'count': 1})
    if len(raw) < 15:
        return JSONResponse({'ok': False, 'message': '상품번호(9~15자리) 또는 상품명·가격이 포함된 상품정보를 입력해 주세요.'}, status_code=400)
    c = conn()
    imgs = core.clean_images(f.get('images', ''))
    try:
        r = cg2.import_text(c, raw, imgs, costs(c)['rate'], f.get('category', ''), f.get('url', ''), '차이나꾹 붙여넣기')
    except Exception:
        return JSONResponse({'ok': False, 'message': '상품정보 저장 중 오류가 발생했습니다.'}, status_code=500)
    if not r['saved']:
        return JSONResponse({'ok': False, 'message': '상품정보를 분석하지 못했습니다. 차이나꾹에서 상품코드·상품명·가격을 함께 복사해 주세요. 형식이 다르면 상품코드: 922817204711 / 상품명: 요가복 / 가격: 12,879원처럼 한 줄씩 붙여넣어 보세요. 상품번호만 있으면 임시저장만 가능합니다.' + (' / ' + ' / '.join(r['errors']) if r['errors'] else '')}, status_code=422)
    pid = r['saved'][0][0]
    return JSONResponse({'ok': True, 'message': _cg_msg(r), 'open': f'/product/{pid}', 'count':len(r['saved'])})


# v85: user-initiated capture from the logged-in, currently visible product detail page.
# Saves screenshot for review; OCR is optional and only used when installed locally.
@app.get('/api/chinaggook/capture/{filename}')
async def capture_file(filename: str):
    from fastapi.responses import FileResponse
    if not re.fullmatch(r'[0-9a-f]{32}\.png', filename):
        return JSONResponse({'ok': False},status_code=404)
    f = BASE / 'captures_chinaggook' / filename
    if not f.is_file():
        return JSONResponse({'ok': False},status_code=404)
    return FileResponse(f,media_type='image/png',headers={'Cache-Control':'no-store'})

# Fallback when Chrome capture is blocked: accept a screenshot selected/pasted by the user
# from the shop's own same-origin product page, with no extension dependency.
@app.post('/api/product/{pid}/manual-capture')
async def product_manual_capture(pid: int, request: Request):
    import base64, binascii, uuid, subprocess, shutil
    from . import db as _db
    try:
        origin = request.headers.get('origin', '')
        if origin and origin not in ('http://127.0.0.1:8600', 'http://localhost:8600'):
            return JSONResponse({'ok': False, 'message': '로컬 쇼핑몰 화면에서만 업로드할 수 있어요.'}, status_code=403)
        d = await request.json()
        data = str(d.get('screenshot') or '')
        if not data.startswith('data:image/png;base64,') or len(data) > 9_000_000:
            return JSONResponse({'ok': False, 'message': 'PNG 캡처 파일을 붙여넣거나 선택해 주세요 (최대 6MB).'}, status_code=400)
        binary = base64.b64decode(data.split(',', 1)[1], validate=True)
        if len(binary) > 6_000_000 or not binary.startswith(b'\x89PNG\r\n\x1a\n'):
            return JSONResponse({'ok': False, 'message': '6MB 이하의 PNG 캡처 이미지만 저장할 수 있어요.'}, status_code=400)
        c = conn()
        product = next((p for p in _db.all_products(c) if int(p['id']) == pid), None)
        if not product:
            return JSONResponse({'ok': False, 'message': '상품을 찾을 수 없어요.'}, status_code=404)
        folder = BASE / 'captures_chinaggook'
        folder.mkdir(exist_ok=True)
        filename = uuid.uuid4().hex + '.png'
        filepath = folder / filename
        filepath.write_bytes(binary)
        ocr_text = ''
        if shutil.which('tesseract'):
            try:
                r = subprocess.run(['tesseract', str(filepath), 'stdout', '-l', 'kor+eng'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=12)
                if r.returncode == 0: ocr_text = r.stdout[:10000]
            except (OSError, subprocess.TimeoutExpired): pass
        url = '/api/chinaggook/capture/' + filename
        _db.set_setting(c, 'cg_capture_' + str(pid), {'path': url, 'url': product.get('source_url') or '', 'at': _db.now(), 'ocr': bool(ocr_text), 'manual': True})
        # Do not overwrite the product's title, price, stock or photos based on a screenshot alone.
        return JSONResponse({'ok': True, 'message': '캡처 이미지를 상품에 저장했어요. 가격·옵션 등은 화면을 보고 확인한 뒤 입력해 주세요.', 'capture_url': url, 'ocr_text': ocr_text, 'open': f'/product/{pid}'})
    except (ValueError, binascii.Error):
        return JSONResponse({'ok':False,'message':'PNG 데이터 해독에 실패했어요.'}, status_code=400)

@app.get('/api/product/{pid}/cg-url')
async def product_cg_url(request: Request):
    """📸 자동 캡처용: 이 상품의 차이나꾹 상품 화면 주소 (원래 주소 → 없으면 상품번호로 만듦)."""
    try:
        pid = int(request.path_params['pid'])
    except (KeyError, ValueError):
        return JSONResponse({'ok': False, 'message': '상품 번호 오류'}, status_code=400)
    p = db.get(conn(), pid)
    if not p:
        return JSONResponse({'ok': False, 'message': '상품을 찾을 수 없어요.'}, status_code=404)
    src = str(p.get('source_url') or (p.get('cg_info') or {}).get('url') or '')
    if re.match(r'^https://chinaggook\.domeggook\.com/(?:home|mob)/product/view\.php', src):
        return JSONResponse({'ok': True, 'url': src})
    if p.get('cg_code'):
        return JSONResponse({'ok': True, 'url': cg2.product_url(p['cg_code'])})
    return JSONResponse({'ok': False, 'message': '차이나꾹 주소·상품번호가 없는 상품이에요.'})


@app.post('/api/chinaggook/capture-import')
async def chinaggook_capture_import(request: Request):
    import base64, binascii, uuid, subprocess, shutil
    from urllib.parse import urlparse
    if not EXT_ORIGIN.fullmatch(request.headers.get('origin', '')):
        return JSONResponse({'ok':False,'message':'쇼핑몰 도우미 확장에서만 저장할 수 있어요.'},status_code=403)
    try: d=await request.json()
    except Exception: return JSONResponse({'ok':False,'message':'캡처 데이터 오류'},status_code=400)
    url=str(d.get('url') or '')[:1500]
    u=urlparse(url)
    if u.scheme!='https' or u.hostname!='chinaggook.domeggook.com' or not re.fullmatch(r'/(?:home|mob)/product/view\.php',u.path):
        return JSONResponse({'ok':False,'message':'차이나꾹 상품 상세 화면에서만 캡처해 주세요.'},status_code=400)
    code=cg2.code_of(url)
    if not code:
        return JSONResponse({'ok':False,'message':'주소에서 상품번호를 찾지 못했습니다.'},status_code=422)
    raw=str(d.get('text') or '')[:120000]
    imgs=core.clean_images('\n'.join(str(x) for x in (d.get('images') or [])[:30]))
    data=str(d.get('screenshot') or '')
    if not data.startswith('data:image/png;base64,') or len(data)>9_000_000:
        return JSONResponse({'ok':False,'message':'PNG 캡처 데이터가 없거나 너무 큽니다.'},status_code=413)
    try: pic=base64.b64decode(data.split(',',1)[1],validate=True)
    except (ValueError,binascii.Error): return JSONResponse({'ok':False,'message':'캡처 파일 형식 오류'},status_code=400)
    if len(pic)>6_000_000 or not pic.startswith(b'\x89PNG\r\n\x1a\n'):
        return JSONResponse({'ok':False,'message':'PNG 파일이 아니거나 6MB를 초과했습니다.'},status_code=413)
    folder=BASE/'captures_chinaggook'; folder.mkdir(exist_ok=True)
    filename=uuid.uuid4().hex+'.png'
    filepath=folder/filename
    filepath.write_bytes(pic)
    ocr=''
    if shutil.which('tesseract'):
        try:
            r=subprocess.run(['tesseract',str(filepath),'stdout','-l','kor+eng'],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=12)
            if r.returncode!=0:
                r=subprocess.run(['tesseract',str(filepath),'stdout','-l','eng'],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=12)
            if r.returncode==0:ocr=r.stdout[:15000]
        except (OSError,subprocess.TimeoutExpired): pass
    # The URL is authoritative for code. OCR is supplementary and may contain recognition errors.
    product_text='상품코드: '+code+'\n'+raw+'\n'+ocr
    info=cg2.parse_text(product_text)
    c=conn()
    found=next((p for p in db.all_products(c) if str(p.get('cg_code') or '')==code),None)
    has_price=bool(info.get('krw_max') or info.get('cny_max'))
    has_name=bool(info.get('title'))
    pid=None
    if has_price:
        result=cg2.import_text(c,product_text,imgs,costs(c)['rate'],'',url,'차이나꾹 화면 캡처')
        if result['saved']:pid=result['saved'][0][0]
    if not pid:
        update={'cg_code':code,'source_url':url,'data_source':'차이나꾹 화면 캡처 (부분 정보)', 'status':'정보확인필요'}
        if has_name: update['source_title']=info['title']
        if imgs: update['images']=imgs
        if found:
            db.update(c,found['id'],update); pid=found['id']
        else:
            update.update({'keyword':info['title'] if has_name else '차이나꾹 상품 '+code,'cost_cny':0,'sell_price':0})
            pid=db.insert(c,update)
    cap_url='/api/chinaggook/capture/'+filename
    # Keep the screenshot path in capture metadata; do not overwrite user-owned product photos.
    db.set_setting(c,'cg_capture_'+str(pid),{'path':cap_url,'url':url,'at':db.now(),'ocr':bool(ocr)})
    missing=[]
    if not has_name:missing.append('상품명')
    if not has_price:missing.append('가격')
    if not imgs:missing.append('상품 사진 URL')
    if not info.get('option_rows'):missing.append('옵션')
    msg='캡처 저장 및 상품 연결 완료.' + (' 확인/보완 필요: '+', '.join(missing)+'.' if missing else ' 상품정보를 확인하고 상세페이지로 이동하세요.')
    return JSONResponse({'ok':True,'product_id':pid,'open':f'http://127.0.0.1:8600/product/{pid}',
                         'capture_url':'http://127.0.0.1:8600'+cap_url,'missing':missing,'ocr_used':bool(ocr),'message':msg})

@app.post('/api/chinaggook/import')
async def chinaggook_api(request: Request):
    """크롬 확장 [➕ 쇼핑몰로] 버튼 전용. 확장(chrome-extension://)에서 온 요청만 받음 — 다른 웹사이트가 몰래 못 넣게."""
    if not EXT_ORIGIN.match(request.headers.get('origin', '')):
        return JSONResponse({'ok': False, 'message': '확장 프로그램에서만 보낼 수 있어요.'}, status_code=403)
    try:
        d = await request.json()
    except ValueError:
        return JSONResponse({'ok': False, 'message': '형식이 잘못됐어요.'}, status_code=400)
    c = conn()
    imgs = core.clean_images('\n'.join(str(x) for x in (d.get('images') or [])[:30]))
    r = cg2.import_text(c, str(d.get('text') or '')[:200000], imgs, costs(c)['rate'], '', str(d.get('url') or ''), '차이나꾹 확장')
    first = r['saved'][0][0] if r['saved'] else None
    return JSONResponse({'ok': bool(r['saved']), 'message': _cg_msg(r) or '가져온 게 없어요.',
                         'open': f'http://127.0.0.1:8600/product/{first}' if first else ''})


@app.post('/product/{pid}/risk_ok')
async def product_risk_ok(request: Request):
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    cg = dict(p.get('cg_info') or {}, risk_ok=True)
    db.update(c, pid, {'cg_info': cg})
    db.log(c, 'WARN', 'chinaggook', '브랜드 모방 위험을 사장님이 확인함 (책임 확인)', p['sku'])
    return back(f'/product/{pid}', '확인했어요. 브랜드 로고·이름이 없는 상품만 올리세요.')


@app.post('/product/{pid}/price')
async def product_price(request: Request):
    """가격 제안 [이 가격으로]: 판매가 저장. 쿠팡에 올라간 상품(옵션ID 있음)이면 체크했을 때만 쿠팡 가격도 바꿈."""
    f = await request.form()
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    try:
        price = int(float(f.get('price') or 0))
        if price < 100 or price % 10:
            raise ValueError('판매가는 100원 이상, 10원 단위')
    except ValueError as e:
        return back(f'/product/{pid}', f'가격을 바꾸지 못했어요: {e}')
    db.update(c, pid, {'sell_price': price})
    msg = f'판매가 {price:,}원으로 저장했어요.'
    if f.get('to_coupang') == 'on':
        vids = p.get('vendor_item_ids') or []
        if not vids:
            msg += ' 쿠팡 옵션ID가 아직 없어 쿠팡 가격은 그대로예요 (아래 [옵션ID 가져오기]).'
        else:
            ok, bad = 0, []
            for v in vids:
                try:
                    cpg.update_price(v, price, CREDS['fn']())
                    ok += 1
                except (cp.CoupangAPIError, ValueError) as e:
                    bad.append(str(e)[:80])
            db.log(c, 'INFO' if not bad else 'ERROR', 'price', f'쿠팡 가격 {price}원 · 성공 {ok} · 실패 {len(bad)} ' + ' / '.join(bad), p['sku'])
            msg += f' 쿠팡 옵션 {ok}개 가격 변경' + (f' · 실패 {len(bad)}: {bad[0]}' if bad else '')
    db.log(c, 'INFO', 'price', msg, p['sku'])
    return back(f'/product/{pid}', msg)


@app.post('/product/{pid}/coupang_items')
async def product_coupang_items(request: Request):
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    if not p.get('seller_product_id'):
        return back(f'/product/{pid}', '쿠팡 상품ID가 없어요 (먼저 등록).')
    try:
        r = cpg.product_items(p['seller_product_id'], CREDS['fn']())
        vids = [str(o['옵션ID']) for o in r['옵션'] if o.get('옵션ID')]
        db.update(c, pid, {'vendor_item_ids': vids})
        db.log(c, 'INFO', 'coupang_items', f"쿠팡 상태 {r['상태']} · 옵션ID {len(vids)}개", p['sku'])
        return back(f'/product/{pid}', f"쿠팡 상태: {r['상태'] or '확인 불가'} · 옵션ID {len(vids)}개" + ('' if vids else ' (승인 전이면 아직 없음)'))
    except (cp.CoupangAPIError, ValueError, TypeError) as e:
        db.log(c, 'ERROR', 'coupang_items', str(e), p['sku'])
        return back(f'/product/{pid}', f'쿠팡 조회 실패: {e}')


@app.post('/product/{pid}/ship_days')
async def product_ship_days(request: Request):
    f = await request.form()
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    if not p.get('seller_product_id'):
        return back(f'/product/{pid}', '쿠팡 상품ID가 없어요 (먼저 등록). 새로 올릴 상품은 [쿠팡 연결]의 출고 소요일이 쓰여요.')
    try:
        cpg.update_ship_days(p['seller_product_id'], f.get('days'), CREDS['fn']())
        db.log(c, 'INFO', 'ship_days', f"출고 소요일 → {f.get('days')}일", p['sku'])
        return back(f'/product/{pid}', f"출고 소요일을 {f.get('days')}일로 바꿔 보냈어요. WING에서 승인 상태를 확인하세요.")
    except (cp.CoupangAPIError, ValueError, TypeError) as e:
        db.log(c, 'ERROR', 'ship_days', str(e), p['sku'])
        return back(f'/product/{pid}', f'출고 소요일 변경 실패: {e}')


@app.get('/coupang/rg')
async def coupang_rg(request: Request):
    c = conn()
    try:
        rows = cpg.rg_status(CREDS['fn']())
        db.log(c, 'INFO', 'rocketgrowth', f'로켓창고 재고 {len(rows)}개')
        return JSONResponse({'ok': True, 'data': rows})
    except (cp.CoupangAPIError, ValueError, TypeError) as e:
        db.log(c, 'ERROR', 'rocketgrowth', str(e))
        return JSONResponse({'ok': False, 'error': str(e)})


# ═══════════════════════════════════════════════ 🛒 쿠팡 운영실 · 📊 키워드 (v50)
def _ops_back(spid, msg):
    return back(f'/coupang/ops/{spid}', msg)


@app.get('/coupang/ops')
async def coupang_ops(request: Request):
    c = conn()
    creds = CREDS['fn']()
    q = request.query_params
    rows, nxt, err = [], '', ''
    if creds:
        try:
            rows, nxt = cpg.my_products(creds, q.get('token', ''), 50, q.get('q', ''))
            db.log(c, 'INFO', 'coupang_ops', f'내 쿠팡 상품 {len(rows)}개 조회')
        except (cp.CoupangAPIError, ValueError) as e:
            err = str(e)
            db.log(c, 'ERROR', 'coupang_ops', err)
    mine = {p['seller_product_id']: p for p in db.all_products(c) if p.get('seller_product_id')}
    return page('coupang_ops.html', rows=rows, nxt=nxt, err=err, has_key=bool(creds), mine=mine, q=q.get('q', ''),
                msg=q.get('msg', ''), mode=cpg.mode_of(cset(c), creds))


@app.get('/coupang/ops/{spid}')
async def coupang_ops_one(request: Request):
    c = conn()
    spid = request.path_params['spid']
    d, err = None, ''
    try:
        d = cpg.product_detail(spid, CREDS['fn']())
    except (cp.CoupangAPIError, ValueError, TypeError) as e:
        err = str(e)
        db.log(c, 'ERROR', 'coupang_ops', err)
    mine = next((p for p in db.all_products(c) if p.get('seller_product_id') == str(spid)), None)
    return page('coupang_ops_one.html', d=d, err=err, spid=spid, mine=mine, msg=request.query_params.get('msg', ''),
                props=core.price_proposals(mine, costs(c)) if mine else None)


async def _ops_do(request, action, fn, ok_msg):
    f = await request.form()
    c = conn()
    spid = request.path_params['spid']
    try:
        fn(f, CREDS['fn']())
        db.log(c, 'INFO', action, f'상품 {spid} · ' + ok_msg(f))
        return _ops_back(spid, '✅ ' + ok_msg(f))
    except (cp.CoupangAPIError, ValueError, TypeError) as e:
        db.log(c, 'ERROR', action, f'상품 {spid} · {e}')
        return _ops_back(spid, f'⛔ 실패: {e}')


@app.post('/coupang/ops/{spid}/price')
async def ops_price(request: Request):
    return await _ops_do(request, 'price', lambda f, cr: cpg.update_price(f.get('vid'), f.get('price'), cr),
                         lambda f: f"옵션 {f.get('vid')} 가격 → {int(float(f.get('price') or 0)):,}원")


@app.post('/coupang/ops/{spid}/price_all')
async def ops_price_all(request: Request):
    def run(f, cr):
        vids = [v for v in str(f.get('vids', '')).split(',') if v.strip()]
        if not vids:
            raise ValueError('옵션ID가 없어요 (쿠팡 승인 후 생김)')
        for v in vids:
            cpg.update_price(v, f.get('price'), cr)
    return await _ops_do(request, 'price', run, lambda f: f"옵션 전체 가격 → {int(float(f.get('price') or 0)):,}원")


@app.post('/coupang/ops/{spid}/stock')
async def ops_stock(request: Request):
    return await _ops_do(request, 'stock', lambda f, cr: cpg.update_stock(f.get('vid'), f.get('qty'), cr),
                         lambda f: f"옵션 {f.get('vid')} 재고 → {f.get('qty')}개")


@app.post('/coupang/ops/{spid}/sale')
async def ops_sale(request: Request):
    return await _ops_do(request, 'sale', lambda f, cr: cpg.set_sale(f.get('vid'), f.get('on') == '1', cr),
                         lambda f: f"옵션 {f.get('vid')} " + ('판매 재개' if f.get('on') == '1' else '판매 중지'))


@app.post('/coupang/ops/{spid}/ship_days')
async def ops_ship_days(request: Request):
    spid = request.path_params['spid']
    return await _ops_do(request, 'ship_days', lambda f, cr: cpg.update_ship_days(spid, f.get('days'), cr),
                         lambda f: f"출고 소요일 → {f.get('days')}일 (쿠팡이 다시 심사할 수 있어요)")


@app.post('/coupang/ops/{spid}/approve')
async def ops_approve(request: Request):
    spid = request.path_params['spid']
    return await _ops_do(request, 'approve', lambda f, cr: cpg.request_approval(spid, cr), lambda f: '판매 승인 요청을 보냈어요 (쿠팡 심사 후 판매 시작)')


@app.get('/keywords')
async def keywords_page(request: Request):
    c = conn()
    kw = db.get_setting(c, 'keywords', {}) or {}
    from . import keywords as K
    tpl = (db.get_setting(c, 'cg_search', {}) or {}).get('template', '')
    import chinaggook as cgold
    rows = [dict(r, cp=K.coupang_search(r['키워드']), cg=cgold.search_url(tpl, r['키워드']) if tpl else '') for r in K.score(kw.get('cols', []), kw.get('rows', []))]
    return page('keywords.html', cols=kw.get('cols', []), rows=rows, scored=any(r.get('등급') for r in rows), src=kw.get('source', ''), at=kw.get('at', ''), tpl=tpl,
                msg=request.query_params.get('msg', ''))


@app.post('/keywords/paste')
async def keywords_paste(request: Request):
    f = await request.form()
    c = conn()
    from . import keywords as K
    cols, rows = K.parse(f.get('text', ''))
    if not rows:
        return back('/keywords', '키워드를 찾지 못했어요. 표를 드래그해서 복사한 뒤 붙여넣어 주세요.')
    old = db.get_setting(c, 'keywords', {}) or {}
    if f.get('append') == 'on' and old.get('rows'):
        have = {r['키워드'] for r in old['rows']}
        rows = old['rows'] + [r for r in rows if r['키워드'] not in have]
        cols = cols or old.get('cols', [])
    db.set_setting(c, 'keywords', {'cols': cols, 'rows': rows, 'source': f.get('source', '셀러라이프'), 'at': db.now()})
    db.log(c, 'INFO', 'keywords', f"{f.get('source', '')} 키워드 {len(rows)}개")
    return back('/keywords', f'키워드 {len(rows)}개를 담았어요.')


@app.post('/keywords/cg_template')
async def keywords_cg_template(request: Request):
    f = await request.form()
    c = conn()
    import chinaggook as cgold
    try:
        tpl = cgold.template_from_example(f.get('url', ''), f.get('kw', ''))
    except ValueError as e:
        return back('/keywords', f'저장 못 했어요: {e}')
    db.set_setting(c, 'cg_search', {'template': tpl})
    return back('/keywords', '차이나꾹 검색 주소를 저장했어요. 이제 키워드마다 [차이나꾹 검색]이 바로 열려요.')


# ═══════════════════════════════════════════════ 🍎 국내 도매 (과일·농산물 위탁) (v52)
from . import domestic as dom  # noqa: E402


def _dset(c):
    return dict(dom.DEFAULTS, **(db.get_setting(c, 'domestic', {}) or {}))


def _num(v, d=0):
    try:
        return float(str(v).replace(',', '').strip())
    except ValueError:
        return d


@app.get('/domestic')
async def domestic_page(request: Request):
    c = conn()
    s = _dset(c)
    rows = []
    for it in dom.items(c):
        sc = None if it['ship_cost'] in ('', None) else _num(it['ship_cost'])
        it['taxable'] = dom.taxable(it['supplier'])
        props = dom.proposals(it, s)
        cur = dom.margin(it['supply'], it['sell_price'], s, sc, it['taxable']) if it['sell_price'] else None
        best = next((p for p in props if p['이름'].startswith('경쟁') and p['판정'] == '추천'), props[1])
        rows.append(dict(it, props=props, cur=cur, best=best, cp=__import__('shop2.keywords', fromlist=['x']).coupang_search(it['name'][:30])))
    rows.sort(key=lambda r: -(r['cur'] or r['best'])['순이익'])
    return page('domestic.html', rows=rows, s=s, sups=dom.with_urls(db.get_setting(c, 'supplier_urls', {})), msg=request.query_params.get('msg', ''))


@app.post('/domestic/paste')
async def domestic_paste(request: Request):
    f = await request.form()
    c = conn()
    got = dom.parse_list(f.get('text', ''))
    if not got and f.get('name') and _num(f.get('supply')) > 0:
        got = [{'name': f.get('name').strip()[:80], 'supply': int(_num(f.get('supply')))}]
    new = 0
    for g in got:
        _, is_new = dom.add(c, g['name'], g['supply'], f.get('supplier', ''), f.get('url', ''), int(_num(f.get('comp'))), f.get('ship_cost', ''))
        new += is_new
    db.log(c, 'INFO', 'domestic', f"{f.get('supplier', '')} 도매 상품 {len(got)}개 (새로 {new})")
    return back('/domestic', f'{len(got)}개 담았어요 (새로 {new}개 · 같은 이름은 도매가만 고침).' if got else '상품명·가격(원)을 찾지 못했어요. 목록을 드래그해서 복사해 주세요.')


@app.post('/domestic/{iid}/save')
async def domestic_save(request: Request):
    f = await request.form()
    c = conn()
    kw = {k: f.get(k) for k in ('name', 'supplier', 'url', 'memo', 'ship_cost') if f.get(k) is not None}
    for k in ('supply', 'comp', 'sell_price'):
        if f.get(k) is not None:
            kw[k] = int(_num(f.get(k)))
    if 'sell_price' in kw and kw['sell_price'] and kw['sell_price'] % 10:
        return back('/domestic', '판매가는 10원 단위로 적어 주세요.')
    dom.update(c, request.path_params['iid'], **kw)
    return back('/domestic', '저장했어요.')


@app.post('/domestic/{iid}/delete')
async def domestic_delete(request: Request):
    c = conn()
    dom.delete(c, request.path_params['iid'])
    return back('/domestic', '지웠어요.')


@app.post('/domestic/settings')
async def domestic_settings(request: Request):
    f = await request.form()
    c = conn()
    s = {k: _num(f.get(k), dom.DEFAULTS[k]) for k in dom.DEFAULTS}
    db.set_setting(c, 'domestic', s)
    return back('/domestic', '국내 마진 설정을 저장했어요.')


# ═══════════════════════════════════════════════ 🪟 사이트를 프로그램 안에서 열기 · 도매처 주소 넣기 (v53)
from . import frame as frm  # noqa: E402
FRAME_CHECK = {'fn': frm.check}


@app.get('/api/frame')
async def api_frame(request: Request):
    url = request.query_params.get('url', '')
    if not frm.safe_url(url):
        return JSONResponse({'ok': False, 'why': '열 수 없는 주소'})
    return JSONResponse(await __import__('asyncio').get_event_loop().run_in_executor(None, FRAME_CHECK['fn'], url))


@app.get('/view')
async def view_page(request: Request):
    url = request.query_params.get('url', '')
    if not frm.safe_url(url):
        return back('/', '열 수 없는 주소예요.')
    from urllib.parse import urlparse as _up
    return page('view.html', url=url, host=_up(url).hostname.replace('www.', ''))


@app.post('/domestic/supplier_url')
async def domestic_supplier_url(request: Request):
    f = await request.form()
    c = conn()
    name, url = f.get('name', ''), str(f.get('url', '')).strip()
    if name not in {x['name'] for x in dom.SUPPLIERS}:
        return back('/domestic', '도매처 이름이 달라요.')
    if url and not url.startswith('http'):
        url = 'https://' + url
    if url and not frm.safe_url(url):
        return back('/domestic', '주소가 이상해요 (https://로 시작하는 사이트 주소).')
    saved = dict(db.get_setting(c, 'supplier_urls', {}) or {})
    if url:
        saved[name] = url
    else:
        saved.pop(name, None)
    db.set_setting(c, 'supplier_urls', saved)
    return back('/domestic', f'{name} 주소를 {"저장" if url else "지웠"}어요.')


@app.post('/domestic/{iid}/to_product')
async def domestic_to_product(request: Request):
    """국내 도매 후보 → 쇼핑몰 상품 (상세페이지 자동 제작 → 검수 → 쿠팡 등록까지 같은 흐름)."""
    c = conn()
    it = next((x for x in dom.items(c) if x['id'] == int(request.path_params['iid'])), None)
    if not it:
        return back('/domestic', '없는 상품이에요.')
    s = _dset(c)
    tx = dom.taxable(it['supplier'])
    cat = '생활용품' if tx else '과일'
    sell = it['sell_price'] or dom.price_for(it['supply'], s['target_profit'], s, None if it['ship_cost'] in ('', None) else _num(it['ship_cost']), tx)
    supply = int(it['supply'] + (_num(it['ship_cost']) if it['ship_cost'] not in ('', None) else s['ship_cost']))
    row = {'category': cat, 'keyword': it['name'][:40], 'source_url': it['url'], 'source_title': it['name'], 'cost_cny': 0, 'cost_krw': supply,
           'supplier': it['supplier'], 'sell_price': int(sell), 'comp_prices': [it['comp']] if it['comp'] else [], 'moq': 1,
           'origin': '국내산' if cat == '과일' else '', 'data_source': f"국내 도매 · {it['supplier']}"}
    old = next((p for p in db.all_products(c) if p.get('supplier') == it['supplier'] and p.get('source_title') == it['name']), None)
    if old:
        db.update(c, old['id'], {k: v for k, v in row.items() if k not in ('keyword',)})
        pid = old['id']
    else:
        pid = db.insert(c, row)
    db.log(c, 'INFO', 'domestic', f"상품으로 만듦: {it['name'][:30]} ({it['supplier']}) · 도매가 {supply:,}원 · 판매가 {int(sell):,}원", db.get(c, pid)['sku'])
    return back(f'/product/{pid}', '상품으로 만들었어요 → 도매처 상품 사진 주소(메인 1장 + 상세 2장 이상)를 넣고 [🛠 자동 제작] → 검수 통과 → [🚀 쿠팡 등록].')


# ═══════════════════════════════════════════════ 📦 주문 처리 · 일괄 가격/배송일 (v55)
import csv as _csv  # noqa: E402
import io as _io  # noqa: E402


def _sheets(status, days):
    rows = cpg.order_sheets(CREDS['fn'](), days, status)
    return cpg.supplier_po(rows, db.all_products(conn()))


@app.get('/coupang/fulfill')
async def coupang_fulfill(request: Request):
    q = request.query_params
    status, days = q.get('status', 'ACCEPT'), int(q.get('days') or 7)
    if status not in cpg.STATUS_NAMES:
        status = 'ACCEPT'
    rows, err = [], ''
    if CREDS['fn']():
        try:
            rows = _sheets(status, days)
            db.log(conn(), 'INFO', 'fulfill', f'{cpg.STATUS_NAMES[status]} {len(rows)}건 조회')
        except (cp.CoupangAPIError, ValueError) as e:
            err = str(e)
            db.log(conn(), 'ERROR', 'fulfill', err)
    boxes = {}
    for r in rows:
        boxes.setdefault(r['묶음배송번호'], []).append(r)
    return page('coupang_fulfill.html', rows=rows, boxes=boxes, status=status, days=days, names=cpg.STATUS_NAMES, couriers=cpg.COURIERS,
                err=err, has_key=bool(CREDS['fn']()), msg=q.get('msg', ''))


def _ff_back(status, msg):
    from urllib.parse import quote as _q
    return RedirectResponse(f'/coupang/fulfill?status={status}&msg={_q(msg)}', status_code=303)


@app.post('/coupang/fulfill/ack')
async def coupang_fulfill_ack(request: Request):
    f = await request.form()
    ids = f.getlist('box') if hasattr(f, 'getlist') else [f.get('box')]
    c = conn()
    try:
        res = cpg.acknowledge(ids, CREDS['fn']())
        ok = [r for r in res if r[1]]
        bad = [r for r in res if not r[1]]
        db.log(c, 'INFO' if not bad else 'ERROR', 'ack', f'발주확인 성공 {len(ok)} · 실패 {len(bad)} ' + ' / '.join(f'{b[0]}:{b[2]}' for b in bad[:5]))
        return _ff_back('INSTRUCT' if ok else 'ACCEPT', f'✅ 발주확인 {len(ok)}건' + (f' · ⛔ 실패 {len(bad)}건: {bad[0][2]}' if bad else '') + ' → 이제 도매처 발주 · 송장 입력')
    except (cp.CoupangAPIError, ValueError) as e:
        db.log(c, 'ERROR', 'ack', str(e))
        return _ff_back('ACCEPT', f'⛔ 발주확인 실패: {e}')


@app.post('/coupang/fulfill/invoice')
async def coupang_fulfill_invoice(request: Request):
    f = await request.form()
    c = conn()
    cc = f.get('courier') or 'CJGLS'
    items = cpg.parse_invoices(f.get('paste', ''), cc)
    for k in list(f.keys()):
        if k.startswith('inv_') and str(f.get(k)).strip():
            items.append((k[4:], re.sub(r'[^0-9A-Za-z]', '', str(f.get(k))), cc))
    if not items:
        return _ff_back('INSTRUCT', '송장번호를 적어 주세요 (칸에 직접 또는 엑셀 붙여넣기).')
    try:
        rows = _sheets('INSTRUCT', int(f.get('days') or 7))
        boxes = {}
        for r in rows:
            boxes.setdefault(r['묶음배송번호'], []).append(r)
        res = cpg.upload_invoices(items, boxes, CREDS['fn']())
        ok = [r for r in res if r[1]]
        bad = [r for r in res if not r[1]]
        db.log(c, 'INFO' if not bad else 'ERROR', 'invoice', f'송장 입력 성공 {len(ok)} · 실패 {len(bad)} ' + ' / '.join(f'{b[0]}:{b[2]}' for b in bad[:5]))
        return _ff_back('INSTRUCT' if bad else 'DEPARTURE', f'🚚 배송 시작 {len(ok)}건' + (f' · ⛔ 실패 {len(bad)}건: {bad[0][0]} {bad[0][2]}' if bad else ''))
    except (cp.CoupangAPIError, ValueError) as e:
        db.log(c, 'ERROR', 'invoice', str(e))
        return _ff_back('INSTRUCT', f'⛔ 송장 입력 실패: {e}')


PO_COLS = ['도매처', '도매상품', '도매가', '내SKU', '상품', '수량', '받는분', '연락처', '우편번호', '주소', '배송메모', '주문번호', '묶음배송번호', '주문일']


@app.get('/coupang/fulfill/po.csv')
async def coupang_fulfill_po(request: Request):
    """도매처 발주서 엑셀(CSV). 받는 분 개인정보가 들어 있어요 → 도매처 발주에만 쓰고 지우세요. 이 프로그램은 저장하지 않음."""
    q = request.query_params
    try:
        rows = _sheets(q.get('status', 'INSTRUCT'), int(q.get('days') or 7))
    except (cp.CoupangAPIError, ValueError) as e:
        return _ff_back('INSTRUCT', f'⛔ 발주서 만들기 실패: {e}')
    sup = q.get('supplier')
    if sup:
        rows = [r for r in rows if r['도매처'] == sup]
    buf = _io.StringIO()
    w = _csv.writer(buf)
    w.writerow(PO_COLS)
    for r in sorted(rows, key=lambda r: (r['도매처'], str(r['주문번호']))):
        w.writerow([r.get(k, '') for k in PO_COLS])
    db.log(conn(), 'INFO', 'po', f'도매처 발주서 {len(rows)}줄 내려받음' + (f' ({sup})' if sup else ''))
    from starlette.responses import Response as _R
    return _R(('﻿' + buf.getvalue()).encode('utf-8'), media_type='text/csv; charset=utf-8',
              headers={'Content-Disposition': f'attachment; filename="po_{date_str()}.csv"'})


def date_str():
    import datetime as _dt
    return _dt.datetime.now().strftime('%Y%m%d_%H%M')


@app.post('/coupang/ops/bulk')
async def coupang_ops_bulk(request: Request):
    """선택한 쿠팡 상품 여러 개: 배송일(출고 소요일) 한꺼번에 · 가격 +/−원 또는 % 한꺼번에."""
    f = await request.form()
    c = conn()
    spids = f.getlist('spid') if hasattr(f, 'getlist') else [f.get('spid')]
    spids = [s0 for s0 in spids if str(s0).strip()]
    act, val = f.get('action'), str(f.get('value') or '').strip()
    if not spids:
        return back('/coupang/ops', '상품을 골라 주세요.')
    creds = CREDS['fn']()
    ok, bad = 0, []
    for spid in spids:
        try:
            if act == 'ship_days':
                cpg.update_ship_days(spid, val, creds)
                ok += 1
            elif act in ('price_won', 'price_pct'):
                d = cpg.product_detail(spid, creds, with_stock=False)
                for o in d['옵션']:
                    if not o.get('옵션ID') or not o.get('판매가'):
                        continue
                    cur = int(o['판매가'])
                    new = cur + int(float(val)) if act == 'price_won' else cur * (1 + float(val) / 100)
                    new = max(100, int(round(new / 10.0)) * 10)
                    cpg.update_price(o['옵션ID'], new, creds)
                    ok += 1
            else:
                return back('/coupang/ops', '무엇을 바꿀지 골라 주세요.')
        except (cp.CoupangAPIError, ValueError, TypeError) as e:
            bad.append(f'{spid}: {str(e)[:60]}')
    what = {'ship_days': f'출고 소요일 {val}일', 'price_won': f'가격 {val}원', 'price_pct': f'가격 {val}%'}[act]
    db.log(c, 'INFO' if not bad else 'ERROR', 'bulk', f'{what} · 성공 {ok} · 실패 {len(bad)} ' + ' / '.join(bad[:5]))
    return back('/coupang/ops', f'{what} → 성공 {ok}' + ('개 상품' if act == 'ship_days' else '개 옵션') + (f' · ⛔ 실패 {len(bad)}: {bad[0]}' if bad else ''))


@app.get('/calc')
async def calc_page(request: Request):
    """🧮 쿠팡 마진 계산기 — 화면에서 바로 계산, 저장 안 함. ?price=&cny=&cost= 로 미리 채우기.
    v111: ?pid=상품번호 → 그 상품의 판매가·위안 원가·무게로 계산한 국제배송·대행수수료·관세를 자동으로 채워요."""
    c = conn()
    s = costs(c)
    q = {k: v for k, v in request.query_params.items() if re.fullmatch(r'[\d.]{1,9}', v or '')}
    prods = db.all_products(c)
    cur, warn = None, []
    pid = request.query_params.get('pid', '')
    if pid.isdigit():
        cur = next((p for p in prods if p['id'] == int(pid)), None)
    if cur:
        sd = dict(core.COST_DEFAULTS, **(s or {}))
        lc = core.landed_cost(cur, sd)
        props = core.price_proposals(cur, s)
        best = next((x for x in props if x.get('추천')), props[-1] if props else {})
        q.update({'price': str(cur.get('sell_price') or best.get('판매가') or ''), 'fee': str(sd['fee_pct']), 'agent': str(sd['agent_pct']),
                  'intl': str(lc.get('국제배송', 0)), 'duty': str(lc.get('관세', 0) + lc.get('수입 부가세', 0)), 'more': '1'})
        if int(cur.get('cost_krw') or 0) > 0:
            q.update({'cost': str(int(cur['cost_krw'])), 'cny': '', 'intl': '0', 'duty': '0'})
        else:
            cny = float(cur.get('cost_cny') or 0) + float(cur.get('cn_ship_cny') or 0)
            q.update({'cny': (f'{cny:g}' if cny else ''), 'cost': '0'})
            if not cny:
                warn.append('이 상품은 제품비(위안)가 비어 있어요 → 상품 화면에서 [📸 차이나꾹 자동 캡처]를 하거나 위안 가격을 넣어 주세요.')
        if not float(cur.get('weight_kg') or 0) and not int(cur.get('cost_krw') or 0):
            warn.append(f"무게가 없어서 국제배송비가 최소요금({int(float(sd['intl_min'])):,}원)으로 들어갔어요 → 상품 화면에서 무게(kg)를 넣으면 정확해져요.")
        if not cur.get('sell_price'):
            warn.append('판매가가 없어서 추천 판매가를 넣었어요.')
        if cur.get('sell_type') != '로켓그로스':
            q['rg'] = '0'
    return page('calc.html', q=q, rate=s.get('rate', 195), msg='', prods=prods, cur=cur, warn=warn)


@app.get('/help')
async def help_page(request: Request):
    return page('help.html', msg='')


# ═══════════════════════════════════════════════ 🧩 한 화면 작업대 · 📊 엑셀 대량 등록 (v57)
from . import excel as xl  # noqa: E402
from starlette.responses import Response as _Resp  # noqa: E402


@app.get('/studio')
async def studio(request: Request):
    """한 화면: 가져오기(차이나꾹·엑셀) → 차이나꾹 구매 → 상세 제작 → 가격 → 쿠팡 등록. 여러 개 체크해서 한꺼번에."""
    c = conn()
    s = costs(c)
    rows = []
    for p in db.all_products(c):
        cg = p.get('cg_info') or {}
        props = core.price_proposals(p, s)
        best = next((x for x in props if x.get('추천')), props[-1] if props else {'판매가': 0})
        m = core.margin(p, s, p['sell_price']) if (p.get('sell_price') and (float(p.get('cost_cny') or 0) > 0 or float(p.get('cost_krw') or 0) > 0)) else None
        miss = core.readiness(p)
        step = ('등록됨' if p.get('status') == '등록됨' else '등록 준비 끝' if not miss else
                '상세 만들기' if p.get('detail_status') != '완성' else '정보 채우기')
        rows.append(dict(p, cgurl=cg.get('url') or (p['source_url'] if 'domeggook' in str(p.get('source_url')) or '1688' in str(p.get('source_url')) else ''),
                         buy=cg.get('url') or p.get('source_url') or '', best=best, m=m, miss=miss, step=step,
                         thumb=(p.get('images') or [''])[0]))
    order = {'상세 만들기': 0, '정보 채우기': 1, '등록 준비 끝': 2, '등록됨': 3}
    rows.sort(key=lambda r: (order.get(r['step'], 9), -r['id']))
    cnt = {k: sum(1 for r in rows if r['step'] == k) for k in order}
    return page('studio.html', rows=rows, cnt=cnt, mode=cpg.mode_of(cset(c), CREDS['fn']()), done=any(r.get('detail_status') == '완성' for r in rows),
                cats=list(core.CATEGORIES), msg=request.query_params.get('msg', ''))


def _ids(f):
    return [int(x) for x in (f.getlist('ids') if hasattr(f, 'getlist') else []) if str(x).isdigit()]


@app.post('/studio/build')
async def studio_build(request: Request):
    f = await request.form()
    c = conn()
    ids = _ids(f)
    if not ids:
        return back('/studio', '상품을 체크해 주세요.')
    allp = db.all_products(c)
    if len(ids) > 1 and not any(p.get('detail_status') == '완성' for p in allp):
        return back('/studio', '먼저 상품 1개만 체크해서 [🛠 상세 만들기] → "완성"이 나오면 여러 개를 한꺼번에 만들 수 있어요.')
    cnt = {}
    for p in allp:
        if p['id'] in ids:
            st0 = _build_one(c, p, all_themes=len(ids) == 1)['detail_status']
            cnt[st0] = cnt.get(st0, 0) + 1
    db.log(c, 'INFO', 'build', f'작업대 상세 제작 {cnt}')
    return back('/studio', '상세페이지: ' + ' · '.join(f'{k} {v}개' for k, v in cnt.items()))


@app.post('/studio/auto')
async def studio_auto(request: Request):
    try:
        return await _studio_auto(request)
    except Exception as e:  # noqa: BLE001 — 500 화면 대신 이유를 보여줘요
        import traceback as _tb
        fr = _tb.extract_tb(e.__traceback__)[-1]
        db.log(conn(), 'ERROR', 'build', f'⚡ 한 번에 전체 실패: {e} ({Path(fr.filename).name}:{fr.lineno} {fr.name})')
        return back('/studio', f'⚡ 한 번에 실패: {str(e)[:80]} ({Path(fr.filename).name}:{fr.lineno}) — 이 문구를 캡처해서 보내 주세요.')


async def _studio_auto(request: Request):
    """v111: ⚡ 한 번에 — (캡처는 화면에서 먼저) → 판매가 없으면 추천가 → 상세페이지 자동 제작. 정보 없는 상품은 이유를 알려줘요."""
    f = await request.form()
    c = conn()
    s = costs(c)
    ids = _ids(f)
    if not ids:
        return back('/studio', '상품을 체크해 주세요.')
    cnt, lack, priced, errs = {}, [], 0, []
    for p in db.all_products(c):
        if p['id'] not in ids:
            continue
        try:
            if not (p.get('images') or p.get('detail_imgs')):
                lack.append(f"{p['sku']} 사진 없음")
            if not (float(p.get('cost_cny') or 0) or int(p.get('cost_krw') or 0)):
                lack.append(f"{p['sku']} 가격 없음")
            elif not p.get('sell_price'):
                props = core.price_proposals(p, s)
                best = next((x for x in props if x.get('추천')), props[-1] if props else None)
                if best and best.get('판매가'):
                    db.update(c, p['id'], {'sell_price': best['판매가']})
                    priced += 1
            p = db.get(c, p['id'])
            st0 = _build_one(c, p, all_themes=len(ids) == 1)['detail_status']
            cnt[st0] = cnt.get(st0, 0) + 1
        except Exception as e:  # noqa: BLE001 — 한 상품이 실패해도 나머지는 계속
            import traceback as _tb
            fr = _tb.extract_tb(e.__traceback__)[-1]
            where = f'{Path(fr.filename).name}:{fr.lineno}'
            errs.append(f"{p.get('sku')}: {str(e)[:60]} ({where})")
            db.log(c, 'ERROR', 'build', f'⚡ 한 번에 실패: {e} ({where} {fr.name})', p.get('sku'))
    db.log(c, 'INFO', 'build', f'⚡ 한 번에: 추천가 {priced} · 상세 {cnt} · 부족 {lack}')
    msg = f'⚡ 추천 가격 {priced}개 · 상세페이지: ' + ' · '.join(f'{k} {v}개' for k, v in cnt.items())
    if lack:
        msg += ' · 필수정보 확인: ' + ', '.join(lack[:5]) + ' → 원본 정보·사진을 가져와 주세요'
    if errs:
        msg += ' · 오류: ' + ' / '.join(errs[:3])
    return back('/studio', msg)


@app.get('/studio/auto')
async def studio_auto_get(request: Request):
    return back('/studio', '⚡ 한 번에는 상품 작업실에서 상품을 체크하고 버튼을 눌러 주세요.')


@app.post('/studio/price')
async def studio_price(request: Request):
    """체크한 상품을 추천 가격으로 한꺼번에 (쿠팡에 올라간 상품은 쿠팡 가격은 그대로 — 쿠팡 운영실에서)."""
    f = await request.form()
    c = conn()
    s = costs(c)
    n = 0
    for p in db.all_products(c):
        if p['id'] in _ids(f):
            props = core.price_proposals(p, s)
            best = next((x for x in props if x.get('추천')), props[-1])
            db.update(c, p['id'], {'sell_price': best['판매가']})
            n += 1
    db.log(c, 'INFO', 'price', f'작업대 추천 가격 적용 {n}개')
    return back('/studio', f'{n}개 상품에 추천 가격을 넣었어요.' if n else '상품을 체크해 주세요.')


@app.post('/studio/register')
async def studio_register(request: Request):
    f = await request.form()
    c = conn()
    ids = _ids(f)
    if not ids:
        return back('/studio', '상품을 체크해 주세요.')
    stype = '로켓그로스' if f.get('sell_type') == '로켓그로스' else '일반'
    for i in ids:
        db.update(c, i, {'sell_type': stype})
    prods = [p for p in db.all_products(c) if p['id'] in ids]
    s = dict(cset(c))
    summ = cpg.register_many(prods, s, CREDS['fn'](), lambda lv, a, m, sku='': db.log(c, lv, a, m, sku),
                             lambda pid, d: db.update(c, pid, d), UPLOAD_LOG)
    if summ.get('sales_stopped'):
        s['sales_stopped'] = True
        db.set_setting(c, 'coupang', s)
    rg = (' · 🚀 로켓그로스: WING → 상품관리에서 이 상품을 로켓그로스로 바꾸고 입고 요청하세요 (바꾼 뒤엔 이 프로그램으로 그 상품 수정이 안 돼요)'
          if stype == '로켓그로스' and summ['성공'] else '')
    return back('/studio', f"쿠팡 {stype} 등록 [{summ['모드']}] 성공 {summ['성공']} · 실패 {summ['실패']} · 건너뜀 {summ['건너뜀']}" + (f" · ⛔ {summ['멈춤']}" if summ['멈춤'] else '') + rg)


# ═══════════════════════════════════════════════ 🛒 대량 구매 목록 (v65) — 결제는 차이나꾹·도매처에서 사장님이 직접
def _buylist(c):
    return db.get_setting(c, 'buylist', {}) or {}


def _buy_rows(c):
    bl = _buylist(c)
    s = costs(c)
    rows = []
    for p in db.all_products(c):
        b = bl.get(str(p['id']))
        if b is None:
            continue
        combos = core.option_combos(p.get('options')) or [{}]
        opts = ['/'.join(x.values()) or '단일' for x in combos]
        qty = {o: int((b.get('qty') or {}).get(o, 0) or 0) for o in opts}
        n = sum(qty.values())
        cny = float(p.get('cost_cny') or 0)
        krw_unit = int(p.get('cost_krw') or 0) or round(cny * float(s['rate']))
        cg = p.get('cg_info') or {}
        rows.append(dict(p, opts=opts, qty=qty, n=n, cny=cny, unit=krw_unit, sub_cny=round(cny * n, 1), sub=krw_unit * n, done=bool(b.get('done')),
                         buy=cg.get('url') or p.get('source_url') or '', thumb=(p.get('images') or [''])[0]))
    return rows


@app.post('/buy/add')
async def buy_add(request: Request):
    f = await request.form()
    c = conn()
    ids = _ids(f)
    if not ids:
        return back('/studio', '상품을 체크해 주세요.')
    bl = _buylist(c)
    try:
        dq = max(0, min(999, int(f.get('default_qty') or 0)))
    except ValueError:
        dq = 0
    for p in db.all_products(c):
        if p['id'] in ids and str(p['id']) not in bl:
            opts = ['/'.join(x.values()) or '단일' for x in (core.option_combos(p.get('options')) or [{}])]
            bl[str(p['id'])] = {'qty': {o: dq for o in opts}, 'done': False}
    db.set_setting(c, 'buylist', bl)
    return back('/buy', f'{len(ids)}개를 구매 목록에 담았어요. 옵션별 수량을 확인하세요.')


@app.get('/buy')
async def buy_page(request: Request):
    c = conn()
    rows = _buy_rows(c)
    tot = {'n': sum(r['n'] for r in rows), 'cny': round(sum(r['sub_cny'] for r in rows), 1), 'krw': sum(r['sub'] for r in rows),
           'left': sum(1 for r in rows if not r['done'] and r['n'])}
    bl = _buylist(c)
    ims_cfg = db.get_setting(c, 'imspeed_v106', {}) or {}
    return page('buy.html', rows=rows, tot=tot, rate=costs(c)['rate'], msg=request.query_params.get('msg', ''), bl=bl, ims=ims,
                recv=ims_cfg.get('recv') or {}, recv_missing=ims.missing_recv(ims_cfg.get('recv') or {}))


def _ims_items(c, rows):
    """구매 목록 → 아이엠스피드 엑셀 줄 (옵션 조합마다 한 줄)."""
    bl = _buylist(c)
    items = []
    for r in rows:
        if r['done'] or not r['n']:
            continue
        b = bl.get(str(r['id']), {})
        combos = core.option_combos(r.get('options')) or [{}]
        src = r.get('source_url') or ''
        url = src if re.search(r'1688\.com|taobao\.com|tmall\.com', src) else (r.get('buy') or src)
        for combo in combos:
            o = '/'.join(combo.values()) or '단일'
            q = int(r['qty'].get(o, 0) or 0)
            if not q:
                continue
            color, size, rest = ims.split_option(combo)
            items.append({'label': (r.get('coupang_name') or r.get('keyword') or '')[:20] + ('' if o == '단일' else f' · {o}'),
                          'en': (b.get('en') or '').strip(), 'hs': str(b.get('hs') or '').strip(), 'cny': r['cny'], 'qty': q, 'url': url,
                          'img': r.get('thumb') or '', 'color': color, 'size': size, 'req': rest, 'tracking': (b.get('trk') or '').strip(),
                          'local_order': (b.get('lord') or '').strip()})
    return items


@app.post('/buy/imspeed')
async def buy_imspeed(request: Request):
    """v106: 구매 목록 → 아이엠스피드 [구매대행/배송대행 엑셀등록]용 .xls. 업로드·신청·결제는 사이트에서 직접."""
    f = await request.form()
    c = conn()
    bl = _buylist(c)
    for k, b in bl.items():
        for fk, key, n in (('en_', 'en', 120), ('hs_', 'hs', 10), ('trk_', 'trk', 60), ('lord_', 'lord', 60)):
            if fk + k in f:
                v = str(f.get(fk + k) or '').strip()[:n]
                b[key] = re.sub(r'[^0-9]', '', v) if key == 'hs' else v
    db.set_setting(c, 'buylist', bl)
    recv = ims.clean_recv(f)
    db.set_setting(c, 'imspeed_v106', {'recv': recv})
    act = f.get('act') or 'save'
    if act not in ('xls_buy', 'xls_ship'):
        return back('/buy#imspeed', '아이엠스피드 신청 정보를 저장했어요.')
    kind = 'buy' if act == 'xls_buy' else 'ship'
    items = _ims_items(c, _buy_rows(c))
    head, rows, probs = ims.build_rows(items, recv, kind)
    if probs:
        return back('/buy#imspeed', '엑셀을 못 만들었어요 → ' + ' · '.join(probs[:6]) + (f' 외 {len(probs) - 6}개' if len(probs) > 6 else ''))
    data = ims.to_xls(head, rows, ims.NOTE_BUY if kind == 'buy' else ims.NOTE_SHIP)
    name = f"imspeed_{'buy' if kind == 'buy' else 'ship'}_{rows[0][1]}.xls"
    db.log(c, 'info', '아이엠스피드 엑셀', f"{'구매대행' if kind == 'buy' else '배송대행'} {len(rows)}줄 · 신청번호 {rows[0][1]} (업로드는 사장님이 직접)")
    return _Resp(data, media_type='application/vnd.ms-excel', headers={'Content-Disposition': f'attachment; filename="{name}"'})


@app.post('/buy/save')
async def buy_save(request: Request):
    f = await request.form()
    c = conn()
    bl = _buylist(c)
    for r in _buy_rows(c):
        b = bl.get(str(r['id']), {})
        q = {}
        for i, o in enumerate(r['opts']):
            try:
                q[o] = max(0, min(9999, int(f.get(f"q_{r['id']}_{i}") or 0)))
            except ValueError:
                q[o] = 0
        b['qty'] = q
        b['done'] = f.get(f"done_{r['id']}") == 'on'
        bl[str(r['id'])] = b
    if f.get('remove'):
        bl.pop(str(f.get('remove')), None)
    db.set_setting(c, 'buylist', bl)
    return back('/buy', '저장했어요.')


@app.post('/buy/clear_done')
async def buy_clear_done(request: Request):
    c = conn()
    bl = {k: v for k, v in _buylist(c).items() if not v.get('done')}
    db.set_setting(c, 'buylist', bl)
    return back('/buy', '주문 끝난 상품을 목록에서 뺐어요.')


@app.get('/buy/list.xlsx')
async def buy_xlsx(request: Request):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    c = conn()
    wb = Workbook()
    ws = wb.active
    ws.title = '구매 목록'
    head = ['상품번호', '상품', '옵션', '수량', '단가(위안)', '합계(위안)', '단가(원)', '합계(원)', '등록 방식', '차이나꾹·도매처 주소', '주문함']
    ws.append(head)
    for i in range(1, len(head) + 1):
        ws.cell(1, i).font = Font(bold=True, color='FFFFFF')
        ws.cell(1, i).fill = PatternFill('solid', fgColor='E11D48')
    for r in _buy_rows(c):
        for o in r['opts']:
            q = r['qty'].get(o, 0)
            if q:
                ws.append([r.get('cg_code') or r['sku'], r.get('coupang_name') or r['keyword'], o, q, r['cny'], round(r['cny'] * q, 1), r['unit'], r['unit'] * q,
                           r.get('sell_type') or '일반', r['buy'], 'O' if r['done'] else ''])
    for col, w in zip('ABCDEFGHIJK', (16, 36, 16, 6, 10, 10, 10, 12, 10, 50, 6)):
        ws.column_dimensions[col].width = w
    buf = _io.BytesIO()
    wb.save(buf)
    return _Resp(buf.getvalue(), media_type=XLSX, headers={'Content-Disposition': f'attachment; filename="buy_list_{date_str()}.xlsx"'})


@app.post('/studio/delete')
async def studio_delete(request: Request):
    f = await request.form()
    c = conn()
    ids = _ids(f)
    for i in ids:
        db.delete(c, i)
    return back('/studio', f'{len(ids)}개 지웠어요.')


XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


@app.get('/excel/export.xlsx')
async def excel_export(request: Request):
    data = xl.export_xlsx(db.all_products(conn()))
    return _Resp(data, media_type=XLSX, headers={'Content-Disposition': f'attachment; filename="products_{date_str()}.xlsx"'})


@app.get('/excel/template.xlsx')
async def excel_template(request: Request):
    return _Resp(xl.template_xlsx(), media_type=XLSX, headers={'Content-Disposition': 'attachment; filename="products_template.xlsx"'})


@app.post('/excel/import')
async def excel_import(request: Request):
    f = await request.form()
    up = f.get('file')
    c = conn()
    if not up or not hasattr(up, 'read'):
        return back('/studio', '엑셀(.xlsx) 또는 CSV 파일을 골라 주세요.')
    rows, errs = xl.read_any(await up.read(), getattr(up, 'filename', '') or '')
    by_sku = {p['sku']: p for p in db.all_products(c)}
    new = upd = 0
    for sku, row in rows:
        if sku and sku in by_sku:
            keep = {k: v for k, v in row.items() if v not in ('', None, [], 0, 0.0)}
            db.update(c, by_sku[sku]['id'], keep)
            upd += 1
        else:
            row['data_source'] = '엑셀'
            db.insert(c, row)
            new += 1
    for e in errs:
        db.log(c, 'ERROR', 'excel', e)
    db.log(c, 'INFO', 'excel', f'엑셀 새로 {new} · 고침 {upd} · 오류 {len(errs)}')
    return back('/studio', f'엑셀: 새로 {new}개 · 고침 {upd}개' + (f' · 오류 {len(errs)}개 ({errs[0]}) → 🧾 기록' if errs else ''))



# ═══════════════════════════════════════════════ 🔎 검색어 20개 · 📣 광고 보고서 분석 (v58)
@app.post('/product/{pid}/tags')
async def product_tags(request: Request):
    f = await request.form()
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    from . import keywords as K
    if f.get('tags') is not None and f.get('mode') == 'save':
        tags = [t.strip() for t in str(f.get('tags')).replace('\n', ',').split(',') if t.strip() and len(t.strip()) <= 20][:20]
    else:
        tags = K.smart_tags(p, (db.get_setting(c, 'keywords', {}) or {}).get('rows', []))
    db.update(c, pid, {'tags': ', '.join(tags)})
    db.log(c, 'INFO', 'tags', f'검색어 {len(tags)}개', p['sku'])
    return back(f'/product/{pid}', f'쿠팡 검색어 {len(tags)}개를 저장했어요. 쿠팡 등록 때 같이 보내요.')


@app.post('/studio/tags')
async def studio_tags(request: Request):
    f = await request.form()
    c = conn()
    from . import keywords as K
    rows = (db.get_setting(c, 'keywords', {}) or {}).get('rows', [])
    n = 0
    for p in db.all_products(c):
        if p['id'] in _ids(f):
            db.update(c, p['id'], {'tags': ', '.join(K.smart_tags(p, rows))})
            n += 1
    return back('/studio', f'{n}개 상품에 검색어 20개를 채웠어요.' if n else '상품을 체크해 주세요.')


@app.get('/ads')
async def ads_page(request: Request):
    c = conn()
    s = costs(c)
    prods = [dict(p, r=core.roas(p, s)) for p in db.all_products(c) if p.get('sell_price')]
    return page('ads.html', prods=prods, res=None, be=350, msg=request.query_params.get('msg', ''))


@app.post('/ads')
async def ads_analyze(request: Request):
    f = await request.form()
    c = conn()
    from . import keywords as K
    s = costs(c)
    try:
        be = float(f.get('be') or 350)
    except ValueError:
        be = 350
    res = K.ad_report(f.get('text', ''), be, int(float(f.get('min_spend') or 3000)), int(float(f.get('min_clicks') or 10)))
    if res['rows']:
        db.log(c, 'INFO', 'ads', f"광고 보고서 키워드 {len(res['rows'])}개 · 버린 광고비 {res['합계']['버린 광고비']:,}원")
    prods = [dict(p, r=core.roas(p, s)) for p in db.all_products(c) if p.get('sell_price')]
    return page('ads.html', prods=prods, res=res, be=int(be), text=f.get('text', ''), msg=res.get('error', ''))


# ═══════════════════════════════════════════════ 🛍 여러 쇼핑몰 등록 · 🏆 플랫폼별 베스트 (v59)
from . import markets as mk  # noqa: E402
from . import best as bst  # noqa: E402
import requests  # noqa: E402

MCREDS = {'fn': lambda m: mk.creds(m)}            # 시험에서 바꿔 끼움
MHTTP = {'session': None, 'hasher': None, 'fetch': None}
M_FIELDS = {'naver': ('category_id', 'origin_code', 'as_phone', 'brand', 'maker', 'ship_fee', 'return_fee', 'stock', 'courier'),
            'st11': ('category_id', 'as_phone', 'brand', 'ship_fee', 'return_fee', 'stock', 'courier_11st', 'notice_type_11st')}
M_LABELS = {'category_id': '카테고리 번호', 'origin_code': '원산지 코드', 'as_phone': 'A/S 전화번호', 'brand': '브랜드 (없으면 비워 두기)', 'maker': '제조사/수입사',
            'ship_fee': '배송비 (0=무료)', 'return_fee': '반품 배송비 (편도)', 'stock': '재고 수량', 'courier': '택배사 코드 (예: CJGLS)',
            'courier_11st': '11번가 택배사 코드 (예: 00034=CJ)', 'notice_type_11st': '상품정보고시 유형 코드'}


def mset(c):
    return db.get_setting(c, 'markets', {}) or {}


def _mstate(c, m):
    s = mset(c).get(m, {})
    has = bool(MCREDS['fn'](m)) if m in mk.KEY_SERVICE else False
    return {'keys': has, 'ok_at': s.get('ok_at', '') if has else '', 'live': bool(s.get('live')) and has and bool(s.get('ok_at')),
            'cnt': 0, 'set': s}


@app.get('/markets')
async def markets_page(request: Request):
    c = conn()
    prods = db.all_products(c)
    st = {m: _mstate(c, m) for m in mk.MARKETS}
    for p in prods:
        for m in (p.get('market_ids') or {}):
            if m in st:
                st[m]['cnt'] += 1
    return page('markets.html', M=mk.MARKETS, st=st, prods=prods, F=M_FIELDS, L=M_LABELS, found=None, origins=None,
                msg=request.query_params.get('msg', ''))


@app.post('/markets/{m}/keys')
async def markets_keys(request: Request):
    m = request.path_params['m']
    if m not in mk.KEY_SERVICE:
        return back('/markets', '이 쇼핑몰은 키가 필요 없어요 (엑셀 방식).')
    f = await request.form()
    vals = {n: str(f.get(n) or '').strip() for n in mk.KEY_NAMES[m]}
    if not all(vals.values()):
        return back('/markets', '키 칸을 모두 채워 주세요.')
    c = conn()
    try:
        mk.save_keys(m, vals)
    except Exception as e:  # noqa: BLE001
        return back('/markets', f'키 저장 실패: {e}')
    s = mset(c)
    s.setdefault(m, {}).update({'ok_at': '', 'live': False})
    db.set_setting(c, 'markets', s)
    db.log(c, 'INFO', 'markets', f"{mk.MARKETS[m]['이름']} 키 저장 (키체인)")
    return back('/markets', f"{mk.MARKETS[m]['이름']} 키를 맥 키체인에 저장했어요 → [연결 테스트]를 눌러 주세요.")


@app.post('/markets/{m}/keys/delete')
async def markets_keys_delete(request: Request):
    m = request.path_params['m']
    c = conn()
    import keystore
    keystore.delete(mk.KEY_SERVICE[m], list(mk.KEY_NAMES[m]))
    s = mset(c)
    s.setdefault(m, {}).update({'ok_at': '', 'live': False})
    db.set_setting(c, 'markets', s)
    return back('/markets', '키를 지웠어요.')


@app.post('/markets/{m}/test')
async def markets_test(request: Request):
    m = request.path_params['m']
    c = conn()
    cr = MCREDS['fn'](m)
    if not cr:
        return back('/markets', '키가 없어요. 먼저 키를 넣어 주세요.')
    s = mset(c)
    try:
        res = (mk.naver_test(cr, MHTTP['session'], MHTTP['hasher']) if m == 'naver' else mk.st11_test(cr, MHTTP['session']))
    except (mk.MarketError, requests.RequestException) as e:
        s.setdefault(m, {}).update({'ok_at': '', 'live': False})
        db.set_setting(c, 'markets', s)
        db.log(c, 'ERROR', 'markets', f"{mk.MARKETS[m]['이름']} 연결 실패: {e}")
        return back('/markets', f"❌ {mk.MARKETS[m]['이름']} 연결 실패: {e}")
    s.setdefault(m, {})['ok_at'] = db.now()
    db.set_setting(c, 'markets', s)
    db.log(c, 'INFO', 'markets', f"{mk.MARKETS[m]['이름']} {res}")
    return back('/markets', f"✅ {mk.MARKETS[m]['이름']} {res}")


@app.post('/markets/{m}/settings')
async def markets_settings(request: Request):
    m = request.path_params['m']
    f = await request.form()
    c = conn()
    s = mset(c)
    cur = s.setdefault(m, {})
    for k in M_FIELDS.get(m, ()):
        if f.get(k) is not None:
            cur[k] = str(f.get(k)).strip()
    want_live = f.get('live') == 'on'
    if want_live and not cur.get('ok_at'):
        db.set_setting(c, 'markets', s)
        return back('/markets', '실제 모드는 [연결 테스트]가 ✅ 성공한 뒤에만 켤 수 있어요. 설정은 저장했어요.')
    cur['live'] = want_live
    db.set_setting(c, 'markets', s)
    return back('/markets', f"{mk.MARKETS[m]['이름']} 설정 저장 · {'🔴 실제 모드' if want_live else '🧪 테스트 모드 (보내지 않고 검사만)'}")


async def _naver_lookup(request, kind):
    f = await request.form()
    c = conn()
    cr = MCREDS['fn']('naver')
    word = str(f.get('word') or '').strip()
    found = origins = None
    msg = ''
    if not cr:
        msg = '스마트스토어 키가 없어요.'
    elif not word:
        msg = '찾을 낱말을 넣어 주세요.'
    else:
        try:
            if kind == 'cat':
                found = mk.naver_categories(cr, word, MHTTP['session'], MHTTP['hasher'])
            else:
                origins = mk.naver_origin_codes(cr, word, MHTTP['session'], MHTTP['hasher'])
        except (mk.MarketError, requests.RequestException) as e:
            msg = f'❌ {e}'
    prods = db.all_products(c)
    st = {m: _mstate(c, m) for m in mk.MARKETS}
    return page('markets.html', M=mk.MARKETS, st=st, prods=prods, F=M_FIELDS, L=M_LABELS, found=found, origins=origins, word=word, msg=msg)


@app.post('/markets/naver/category')
async def markets_naver_category(request: Request):
    return await _naver_lookup(request, 'cat')


@app.post('/markets/naver/origin')
async def markets_naver_origin(request: Request):
    return await _naver_lookup(request, 'origin')


@app.post('/markets/register')
async def markets_register(request: Request):
    """체크한 상품 → 고른 쇼핑몰. 테스트 모드 = 요청문만 만들어 검사 (안 보냄). 실제 모드 = 보냄 (스마트스토어는 '전시 중지'로)."""
    f = await request.form()
    c = conn()
    m = str(f.get('market') or '')
    ids = _ids(f)
    if m not in ('naver', 'st11'):
        return back('/markets', '등록할 쇼핑몰을 골라 주세요.')
    if not ids:
        return back('/markets', '상품을 체크해 주세요.')
    name = mk.MARKETS[m]['이름']
    stt = _mstate(c, m)
    s = dict(costs(c), **stt['set'])
    prods = [p for p in db.all_products(c) if p['id'] in ids]
    done_before = any(m in (p.get('market_ids') or {}) for p in db.all_products(c))
    if stt['live'] and len(prods) > 1 and not done_before:
        return back('/markets', f'{name} 첫 등록은 1개만 해 주세요. 1개가 성공해서 판매자센터에서 확인되면 여러 개를 한꺼번에 할 수 있어요.')
    ok = bad = 0
    first_err = ''
    for p in prods:
        if (p.get('market_ids') or {}).get(m):
            continue
        try:
            if not stt['live']:
                miss = (mk.naver_check(mk.naver_payload(p, s, list(p.get('images') or []))) if m == 'naver'
                        else mk.st11_check(mk.st11_xml(p, s)))
                if not p.get('images'):
                    miss.append('사진')
                if miss:
                    raise mk.MarketError('빠진 것: ' + ', '.join(miss))
                db.log(c, 'INFO', 'markets', f'{name} 🧪 테스트: 요청문 검사 통과 (보내지 않음)', p['sku'])
            else:
                cr = MCREDS['fn'](m)
                r = (mk.naver_register(p, s, cr, MHTTP['session'], MHTTP['hasher'], MHTTP['fetch']) if m == 'naver'
                     else mk.st11_register(p, s, cr, MHTTP['session']))
                ids_ = dict(p.get('market_ids') or {})
                ids_[m] = r['번호']
                db.update(c, p['id'], {'market_ids': ids_})
                db.log(c, 'INFO', 'markets', f"{name} 등록 성공 · 상품번호 {r['번호']}" + (' · 전시 중지 상태 → 스마트스토어센터에서 전시 켜기' if m == 'naver' else ''), p['sku'])
            ok += 1
        except (mk.MarketError, requests.RequestException) as e:
            bad += 1
            first_err = first_err or f"{p['sku']}: {e}"
            db.log(c, 'ERROR', 'markets', f'{name}: {e}', p['sku'])
    mode = '🔴 실제' if stt['live'] else '🧪 테스트 (안 보냄)'
    return back('/markets', f'{name} [{mode}] 통과/성공 {ok} · 실패 {bad}' + (f' — {first_err[:160]}' if first_err else ''))


@app.get('/markets/excel.xlsx')
async def markets_excel(request: Request):
    c = conn()
    raw = request.query_params.get('ids', '')
    want = {int(x) for x in raw.split(',') if x.strip().isdigit()}
    prods = [p for p in db.all_products(c) if not want or p['id'] in want]
    s = dict(costs(c), **mset(c).get('naver', {}))
    return _Resp(mk.market_xlsx(prods, s), media_type=XLSX,
                 headers={'Content-Disposition': f'attachment; filename="market_bulk_{date_str()}.xlsx"'})


@app.get('/best')
async def best_page(request: Request):
    c = conn()
    b = db.get_setting(c, 'best', {}) or {}
    urls = dict({k: u for k, _, u, _ in bst.PLATFORMS}, **(b.get('urls') or {}))
    kws = [x.strip() for x in str(b.get('cp_kws') or '').split(',') if x.strip()]
    kw = request.query_params.get('kw', '') or (kws[0] if kws else '')
    from urllib.parse import quote
    data = b.get('data') or {}
    pf = [{'key': k, 'name': n, 'url': urls.get(k, '').replace('{kw}', quote(kw or '인기')), 'raw': urls.get(k, ''), 'memo': mm,
           'n': sum(len(d.get('titles', [])) for kk, d in data.items() if kk.split(':')[0] == k),
           'at': max([d.get('at', '') for kk, d in data.items() if kk.split(':')[0] == k] or [''])} for k, n, _, mm in bst.PLATFORMS]
    vol = b.get('vol') or {}
    rows = []
    for r in bst.ranking(data):
        v = vol.get(r['키워드'].replace(' ', '')) or {}
        rows.append(dict(r, v=v.get('v'), comp=v.get('comp', ''), grade=_grade(v.get('v'), v.get('comp'))))
    niche = [dict(k=k, **x) for k, x in (b.get('rel') or {}).items() if _grade(x['v'], x['comp']).startswith('⭐')][:30]
    per = bst.per_platform(data)
    for x in per:
        for w in x['words']:
            vv = vol.get(w['w'].replace(' ', '')) or {}
            w['v'], w['grade'] = vv.get('v'), _grade(vv.get('v'), vv.get('comp'))
    return page('best.html', pf=pf, rows=rows, per=per, niche=niche, has_nad=bool(NAD['creds']()), nad_auto=bool(b.get('nad_auto')),
                nad_used=_nad_quota(b), nad_limit=NAD_DAY_LIMIT, kw=kw, cp_kws=', '.join(kws),
                auto=int(b.get('auto_min') or 0), stamp=b.get('stamp', ''), nurls=len(bst.refresh_urls(b)), msg=request.query_params.get('msg', ''))


@app.post('/best/settings')
async def best_settings(request: Request):
    f = await request.form()
    c = conn()
    b = db.get_setting(c, 'best', {}) or {}
    b['cp_kws'] = ', '.join([x.strip() for x in str(f.get('cp_kws') or '').replace('\n', ',').split(',') if x.strip()][:5])
    try:
        m = int(f.get('auto_min') or 0)
    except ValueError:
        m = 0
    b['auto_min'] = m if m in (0, 30, 60, 180) else 0
    db.set_setting(c, 'best', b)
    return back('/best', '저장했어요.' + (f" 크롬이 켜져 있으면 {b['auto_min']}분마다 베스트를 새로 읽어요." if b['auto_min'] else ' 자동 새로고침은 꺼져 있어요.'))


@app.post('/api/best/capture')
async def best_capture_api(request: Request):
    """크롬 확장 전용: 사장님 크롬에 열린 베스트 화면의 글자 → 플랫폼별 베스트 갱신."""
    if not EXT_ORIGIN.match(request.headers.get('origin', '')):
        return JSONResponse({'ok': False, 'message': '확장 프로그램에서만 보낼 수 있어요.'}, status_code=403)
    try:
        d = await request.json()
    except ValueError:
        return JSONResponse({'ok': False, 'message': '형식이 잘못됐어요.'}, status_code=400)
    pf = str(d.get('platform') or '')
    if pf not in bst.NAMES:
        return JSONResponse({'ok': False, 'message': '모르는 쇼핑몰이에요.'}, status_code=400)
    c = conn()
    b = db.get_setting(c, 'best', {}) or {}
    data, n = bst.merge(b.get('data') or {}, pf, str(d.get('text') or '')[:200000], db.now(), str(d.get('url') or '')[:500], d.get('items') if isinstance(d.get('items'), list) else None)
    if not n:
        return JSONResponse({'ok': False, 'n': 0, 'message': '상품 이름을 못 찾았어요 (화면이 다 열린 뒤 아래로 조금 내려 보세요)'})
    b['data'], b['stamp'] = data, db.now()
    db.set_setting(c, 'best', b)
    if b.get('nad_auto'):                     # 새 베스트 → 많이 나온 낱말 10개 검색량 (24시간 안에 본 건 건너뜀 · 하루 30번 한도)
        key = bst.platform_key(pf, str(d.get('url') or ''))
        top = [w for w, _ in sorted((data[key].get('words') or {}).items(), key=lambda x: -x[1])[:10]]
        best_volumes(c, top, max_calls=2)
    return JSONResponse({'ok': True, 'n': n})


@app.get('/api/best/urls')
async def best_urls_api(request: Request):
    b = db.get_setting(conn(), 'best', {}) or {}
    return JSONResponse({'urls': bst.refresh_urls(b), 'auto_min': int(b.get('auto_min') or 0)})


@app.get('/api/best/stamp')
async def best_stamp_api(request: Request):
    return JSONResponse({'stamp': (db.get_setting(conn(), 'best', {}) or {}).get('stamp', '')})


@app.post('/best/paste')
async def best_paste(request: Request):
    f = await request.form()
    c = conn()
    b = db.get_setting(c, 'best', {}) or {}
    pf = str(f.get('platform') or '')
    if pf not in bst.NAMES:
        return back('/best', '플랫폼을 골라 주세요.')
    data, n = bst.merge(b.get('data') or {}, pf, f.get('text', ''), db.now())
    if not n:
        return back('/best', '상품 이름을 찾지 못했어요. 베스트 화면에서 상품 목록을 드래그해서 복사해 주세요.')
    b['data'], b['stamp'] = data, db.now()
    db.set_setting(c, 'best', b)
    db.log(c, 'INFO', 'best', f'{bst.NAMES[pf]} 베스트 상품 {n}개')
    return back('/best', f'{bst.NAMES[pf]}: 상품 이름 {n}개를 읽었어요.')


@app.post('/best/url')
async def best_url(request: Request):
    f = await request.form()
    c = conn()
    b = db.get_setting(c, 'best', {}) or {}
    pf, u = str(f.get('platform') or ''), str(f.get('url') or '').strip()
    if pf in bst.NAMES and (not u or u.startswith(('http://', 'https://'))):
        b.setdefault('urls', {})[pf] = u
        db.set_setting(c, 'best', b)
        return back('/best', '주소를 고쳤어요.')
    return back('/best', 'http:// 또는 https:// 로 시작하는 주소를 넣어 주세요.')


@app.post('/best/clear')
async def best_clear(request: Request):
    c = conn()
    b = db.get_setting(c, 'best', {}) or {}
    b['data'] = {}
    db.set_setting(c, 'best', b)
    return back('/best', '붙여넣은 베스트 목록을 비웠어요.')


@app.post('/best/to_keywords')
async def best_to_keywords(request: Request):
    f = await request.form()
    c = conn()
    b = db.get_setting(c, 'best', {}) or {}
    pick = set(f.getlist('kw') if hasattr(f, 'getlist') else [])
    rows = [r for r in bst.ranking(b.get('data') or {}) if not pick or r['키워드'] in pick]
    if not rows:
        return back('/best', '넣을 키워드가 없어요.')
    old = db.get_setting(c, 'keywords', {}) or {}
    have = {r['키워드'] for r in old.get('rows', [])}
    cols = list(old.get('cols') or [])
    add = [{'키워드': r['키워드'], '값': [None] * len(cols)} for r in rows if r['키워드'] not in have]
    db.set_setting(c, 'keywords', {'cols': cols, 'rows': old.get('rows', []) + add, 'source': (old.get('source') or '') + ' + 베스트', 'at': db.now()})
    return back('/keywords', f'베스트 키워드 {len(add)}개를 키워드 목록에 더했어요. 검색량은 셀러라이프·데이터랩에서 확인하세요.')


# ═══════════════════════════════════════════════ 📊 베스트 낱말 + 네이버 검색광고 API 검색량 (v60, 공식·무료)
import naver_ad as nad  # noqa: E402

NAD = {'creds': lambda: nad.credentials(), 'session': None}
NAD_DAY_LIMIT = 30          # 하루 호출 한도 (1번에 5개 낱말)


def _nad_quota(b):
    q = b.get('nad_quota') or {}
    return q.get(date_str(), 0)


def best_volumes(c, words, max_calls=4):
    """베스트 낱말 → 네이버 월 검색수·경쟁정도 (24시간 안에 본 낱말은 다시 안 물어봄). 돌려줌: (새로 받은 수, 메시지)."""
    b = db.get_setting(c, 'best', {}) or {}
    cr = NAD['creds']()
    if not cr:
        return 0, '네이버 검색광고 키가 없어요.'
    vol = b.get('vol') or {}
    now = time.time()
    todo = [w for w in words if not (vol.get(w.replace(' ', '')) and now - vol[w.replace(' ', '')].get('t', 0) < 86400)]
    got, err, calls = 0, '', 0
    for i in range(0, len(todo), 5):
        if calls >= max_calls or _nad_quota(b) >= NAD_DAY_LIMIT:
            err = err or f'오늘 호출 한도({NAD_DAY_LIMIT}번)를 다 써서 나머지는 내일'
            break
        try:
            rows = nad.keyword_stats(todo[i:i + 5], cr, NAD['session'])
        except (nad.NaverAdError, ValueError) as e:
            err = str(e)
            break
        calls += 1
        b.setdefault('nad_quota', {})[date_str()] = _nad_quota(b) + 1
        hints = {w.replace(' ', '') for w in todo[i:i + 5]}
        rel = b.get('rel') or {}
        for r in rows:
            k = r['키워드'].replace(' ', '')
            vol[k] = {'v': r['월 검색수 합계'], 'comp': r['경쟁정도'], 't': now}
            if k in hints:
                got += 1
            else:
                rel[k] = {'v': r['월 검색수 합계'], 'comp': r['경쟁정도'], 'from': todo[i]}
        b['rel'] = dict(sorted(rel.items(), key=lambda x: -x[1]['v'])[:400])
    b['vol'] = dict(sorted(vol.items(), key=lambda x: -x[1].get('t', 0))[:1500])
    db.set_setting(c, 'best', b)
    return got, err


def _grade(v, comp):
    if not v:
        return ''
    if 1000 <= v <= 30000 and comp in ('낮음', '중간'):
        return '⭐ 노려볼 만'
    if v > 30000 and comp == '높음':
        return '경쟁 심함'
    if v < 300:
        return '검색 적음'
    return '보통'


@app.post('/best/volumes')
async def best_volumes_route(request: Request):
    c = conn()
    b = db.get_setting(c, 'best', {}) or {}
    words = [r['키워드'] for r in bst.ranking(b.get('data') or {})][:20]
    if not words:
        return back('/best', '먼저 베스트를 읽어 주세요.')
    got, err = best_volumes(c, words)
    db.log(c, 'INFO' if not err else 'WARN', 'naver_ad', f'베스트 낱말 검색량 {got}개' + (f' · {err}' if err else ''))
    return back('/best', f'네이버 검색량을 {got}개 붙였어요.' + (f' ({err})' if err else ''))


@app.post('/best/nad_keys')
async def best_nad_keys(request: Request):
    f = await request.form()
    vals = {k: str(f.get(k) or '').strip() for k in nad.ENV_NAMES}
    if not all(vals.values()):
        return back('/best', '키 3칸을 모두 채워 주세요.')
    try:
        nad.keychain_save(vals)
    except Exception as e:  # noqa: BLE001
        return back('/best', f'키 저장 실패: {e}')
    return back('/best', '네이버 검색광고 키를 맥 키체인에 저장했어요 → [📊 검색량 붙이기]를 눌러 확인하세요.')


@app.post('/best/nad_auto')
async def best_nad_auto(request: Request):
    f = await request.form()
    c = conn()
    b = db.get_setting(c, 'best', {}) or {}
    b['nad_auto'] = f.get('on') == 'on'
    db.set_setting(c, 'best', b)
    return back('/best', '새 베스트가 들어올 때마다 검색량을 자동으로 붙여요 (하루 30번 한도 안에서).' if b['nad_auto'] else '검색량 자동 붙이기를 껐어요.')



# ═══════════════════════════════════════════════ 📱 휴대폰으로 보기 (v67)
from . import mobile as mob  # noqa: E402


def mobile_token():
    try:
        c = conn()
        tok = db.get_setting(c, 'mobile_token', '')
        if not tok:
            tok = mob.new_token()
            db.set_setting(c, 'mobile_token', tok)
        return tok
    except Exception:  # noqa: BLE001
        return ''


app.add_middleware(mob.MobileGate, token_fn=mobile_token)
from . import servergate as _sg  # noqa: E402
app.add_middleware(_sg.ServerGate)   # v118: 인터넷 서버일 때 비밀번호 로그인 (SHOP_PASSWORD)


def _restart_soon():
    """서버를 잠깐 끄면 launchd가 10초 안에 다시 켬 → serve.sh가 새 설정(이 맥만/집 와이파이)으로 켬."""
    if os.environ.get('SHOP2_NO_RESTART'):
        return
    import subprocess
    import sys
    import threading
    if sys.platform == 'win32':   # 윈도우: start_windows.bat이 꺼지면 다시 켜도록 돌고 있음 → 이 서버만 끄면 새 설정으로 다시 켜짐
        threading.Timer(1.5, lambda: os._exit(3)).start()
        return
    threading.Timer(1.5, lambda: subprocess.Popen(['launchctl', 'kickstart', '-k', f'gui/{os.getuid()}/com.shopauto.site'],
                                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)).start()


from . import tunnel as tn  # noqa: E402


@app.post('/api/tunnel')
async def tunnel_set(request: Request):
    """🌍 어디서나 휴대폰으로: 켜기/끄기 (PC에서만)."""
    if os.environ.get('SHOP_SERVER') == '1' or mob.real_host(request.scope) not in mob.LOCAL:
        return JSONResponse({'error': 'PC에서만 켜고 끌 수 있어요.'}, 403)
    j = await request.json()
    if j.get('on'):
        tn.start_bg(int(os.environ.get('PORT') or 8600))
    else:
        tn.stop()
    return JSONResponse(tn.status())


@app.get('/api/tunnel')
async def tunnel_get(request: Request):
    if mob.real_host(request.scope) not in mob.LOCAL:
        return JSONResponse({'error': 'PC에서만'}, 403)
    st = tn.status()
    st['key_url'] = (st['url'] + '/m/' + mobile_token()) if st['url'] else ''
    return JSONResponse(st)


tn.autostart()


@app.get('/mobile')
async def mobile_page(request: Request):
    ip = mob.lan_ip()
    tok = mobile_token()
    host = mob.real_host(request.scope)
    return page('mobile.html', on=mob.is_on(), ip=ip, url=f'http://{ip}:8600/m/{tok}' if ip else '', local=host in mob.LOCAL,
                live=host not in mob.LOCAL or request.url.hostname not in ('127.0.0.1', 'localhost'), msg=request.query_params.get('msg', ''),
                tun=tn.status(), tok=tok, ws_on='/mobile')


@app.post('/mobile/set')
async def mobile_set(request: Request):
    if mob.real_host(request.scope) not in mob.LOCAL:
        return back('/mobile', '켜고 끄기는 PC에서만 할 수 있어요.')
    f = await request.form()
    c = conn()
    if f.get('new_token'):
        db.set_setting(c, 'mobile_token', mob.new_token())
        return back('/mobile', '새 열쇠를 만들었어요. 예전 주소로 들어온 휴대폰은 이제 못 들어와요.')
    on = f.get('on') == '1'
    mob.set_on(on)
    db.log(c, 'INFO', 'mobile', '휴대폰으로 보기 ' + ('켬' if on else '끔'))
    _restart_soon()
    return back('/mobile', ('켰어요. 10초쯤 뒤 이 화면을 새로고침하면 휴대폰 주소가 살아나요.' if on else '껐어요. 이제 이 맥에서만 열려요.'))



# ═══════════════════════════════════════════════ 🏆 쿠팡 위너 가격 · 쿠팡 탭 모음 (v68)
from . import winner as wn  # noqa: E402

CP_TABS = [  # (이름, 주소, 여기서 됨?)
    ('📦 상품 관리', '/coupang/ops', True), ('🏆 위너 가격', '/coupang/winner', True), ('📅 배송일', '/coupang/winner#ship', True),
    ('🛠 상세페이지 자동 제작', '/studio', True), ('🚀 상품 등록', '/studio', True), ('📦 주문·배송', '/coupang/fulfill', True),
    ('🚀 로켓그로스', '/coupang/ops#rg', True), ('📊 광고 분석', '/ads', True), ('🔑 키워드', '/keywords', True),
    ('🧮 마진', '/calc', True), ('💰 정산', 'https://wing.coupang.com/', False), ('💬 고객 문의', 'https://wing.coupang.com/', False),
    ('⭐ 리뷰', 'https://wing.coupang.com/', False), ('🎟 쿠폰·프로모션', 'https://wing.coupang.com/', False), ('📈 통계', 'https://wing.coupang.com/', False),
    ('🔐 쿠팡 연결', '/coupang', True)]
env.globals['CP_TABS'] = CP_TABS


def _wst(c):
    w = db.get_setting(c, 'winner', {}) or {}
    for k in ('items', 'caps', 'floors', 'hist'):
        w.setdefault(k, {})
    w.setdefault('cfg', {'step': wn.STEP, 'min_profit': wn.MIN_PROFIT, 'vendor': '', 'auto': False})
    return w


def _winner_rows(c, w):
    s = costs(c)
    mine = {p['seller_product_id']: p for p in db.all_products(c) if p.get('seller_product_id')}
    cfg = w['cfg']
    rows = []
    for vid, it in w['items'].items():
        p = mine.get(it.get('spid'))
        fl = w['floors'].get(vid)
        if fl is None and p:
            fl = wn.floor_price(p, s, int(cfg.get('min_profit') or wn.MIN_PROFIT))
        cap = w['caps'].get(vid) or {}
        pr = wn.propose(it, cap, fl, int(cfg.get('step') or wn.STEP), cfg.get('vendor', ''))
        rows.append(dict(it, vid=vid, cap=cap, floor=fl, floor_auto=w['floors'].get(vid) is None, st=wn.judge(it, cap, cfg.get('vendor', '')),
                         prop=pr, pid=p['id'] if p else None,
                         url=f"https://www.coupang.com/vp/products/{it['productId']}?vendorItemId={vid}" if it.get('productId') else ''))
    rows.sort(key=lambda r: (not r['st'].startswith('❌'), r.get('name', '')))
    return rows


@app.get('/coupang/winner')
async def winner_page(request: Request):
    c = conn()
    w = _wst(c)
    rows = _winner_rows(c, w)
    return page('winner.html', rows=rows, cfg=w['cfg'], has_key=bool(CREDS['fn']()), loaded_at=w.get('loaded_at', ''), stamp=w.get('checked_at', ''),
                n_lose=sum(1 for r in rows if r['st'].startswith('❌')), n_ok=sum(1 for r in rows if r['prop']['ok']),
                msg=request.query_params.get('msg', ''))


@app.post('/coupang/winner/load')
async def winner_load(request: Request):
    """내 쿠팡 상품(이 프로그램으로 올린 것 + WING에서 올린 것 첫 50개) → 옵션별 가격·노출상품ID."""
    c = conn()
    creds = CREDS['fn']()
    if not creds:
        return back('/coupang/winner', '쿠팡 키가 없어요 → 🔐 쿠팡 연결')
    w = _wst(c)
    spids = [p['seller_product_id'] for p in db.all_products(c) if p.get('seller_product_id')]
    try:
        rows, _ = cpg.my_products(creds, '', 50)
        spids += [r['상품ID'] for r in rows if '승인완료' in r['상태'] or '판매' in r['상태']]
    except (cp.CoupangAPIError, ValueError) as e:
        db.log(c, 'ERROR', 'winner', str(e))
    items, bad = {}, []
    for spid in list(dict.fromkeys(spids))[:60]:
        try:
            d = cpg.product_detail(spid, creds, with_stock=False)
        except (cp.CoupangAPIError, ValueError, TypeError) as e:
            bad.append(f'{spid}: {str(e)[:50]}')
            continue
        for o in d['옵션']:
            if o.get('옵션ID'):
                items[str(o['옵션ID'])] = {'spid': str(spid), 'name': d['상품명'][:40], 'opt': o.get('옵션', ''), 'price': int(o.get('판매가') or 0),
                                          'productId': d.get('노출상품ID', ''), 'days': o.get('출고 소요일')}
    w['items'], w['loaded_at'] = items, db.now()
    db.set_setting(c, 'winner', w)
    db.log(c, 'INFO', 'winner', f'위너 확인용 옵션 {len(items)}개 불러옴' + (f' · 실패 {len(bad)}' if bad else ''))
    return back('/coupang/winner', f'옵션 {len(items)}개를 불러왔어요 (승인 끝난 상품만 옵션ID가 있어요).' + (f' 실패 {len(bad)}: {bad[0]}' if bad else '')
                + ' → [🔄 위너 확인]을 누르세요.')


@app.post('/coupang/winner/settings')
async def winner_settings(request: Request):
    f = await request.form()
    c = conn()
    w = _wst(c)
    cfg = w['cfg']
    try:
        cfg['step'] = max(10, min(5000, int(f.get('step') or wn.STEP)))
        cfg['min_profit'] = max(0, min(100000, int(f.get('min_profit') or wn.MIN_PROFIT)))
    except ValueError:
        return back('/coupang/winner', '숫자로 넣어 주세요.')
    cfg['vendor'] = str(f.get('vendor') or '').strip()[:40]
    cfg['auto'] = f.get('auto') == 'on'
    for k, v in f.items():
        if k.startswith('floor_'):
            vid = k[6:]
            v = str(v).strip().replace(',', '')
            if v.isdigit():
                w['floors'][vid] = int(v)
            elif v == '':
                w['floors'].pop(vid, None)
    db.set_setting(c, 'winner', w)
    return back('/coupang/winner', '저장했어요.' + (' 🤖 자동 맞추기 켜짐: 위너 확인 때 바닥가 위에서만, 옵션마다 3시간에 1번·하루 5번까지 바꿔요.' if cfg['auto'] else ''))


def _apply_price(c, w, vid, price, why):
    cpg.update_price(vid, price, CREDS['fn']())
    w['items'][vid]['price'] = int(price)
    w['hist'].setdefault(vid, []).append(time.time())
    w['hist'][vid] = w['hist'][vid][-20:]
    db.log(c, 'INFO', 'winner', f"옵션 {vid} 가격 → {int(price):,}원 ({why})")


@app.post('/coupang/winner/apply')
async def winner_apply(request: Request):
    f = await request.form()
    c = conn()
    w = _wst(c)
    if not CREDS['fn']():
        return back('/coupang/winner', '쿠팡 키가 없어요.')
    want = set(f.getlist('vid') if hasattr(f, 'getlist') else [f.get('vid')])
    ok, bad = 0, []
    for r in _winner_rows(c, w):
        if r['vid'] not in want:
            continue
        if not r['prop']['ok']:
            bad.append(f"{r['opt'] or r['name']}: {r['prop']['이유']}")
            continue
        try:
            _apply_price(c, w, r['vid'], r['prop']['새 가격'], '위너 맞추기 · 사장님 적용')
            ok += 1
        except (cp.CoupangAPIError, ValueError, TypeError) as e:
            bad.append(f"{r['vid']}: {str(e)[:60]}")
    db.set_setting(c, 'winner', w)
    return back('/coupang/winner', f'가격 바꿈 {ok}개' + (f' · 안 바꿈 {len(bad)}: {bad[0]}' if bad else ''))


@app.get('/api/winner/stamp')
async def winner_stamp(request: Request):
    return JSONResponse({'stamp': _wst(conn()).get('checked_at', '')})


@app.get('/api/winner/urls')
async def winner_urls(request: Request):
    w = _wst(conn())
    return JSONResponse({'urls': [f"https://www.coupang.com/vp/products/{it['productId']}?vendorItemId={vid}#sd-winner"
                                  for vid, it in w['items'].items() if it.get('productId')][:40]})


@app.post('/api/winner/capture')
async def winner_capture(request: Request):
    """크롬 확장 전용: 쿠팡 상품 화면에 지금 보이는 가격·판매자 → 위너 판단 (+ 자동 맞추기가 켜져 있으면 바닥가 위에서만 적용)."""
    if not EXT_ORIGIN.match(request.headers.get('origin', '')):
        return JSONResponse({'ok': False, 'message': '확장 프로그램에서만 보낼 수 있어요.'}, status_code=403)
    try:
        d = await request.json()
    except ValueError:
        return JSONResponse({'ok': False}, status_code=400)
    from urllib.parse import urlparse, parse_qs
    vid = (parse_qs(urlparse(str(d.get('url') or '')).query).get('vendorItemId') or [''])[0]
    c = conn()
    w = _wst(c)
    if vid not in w['items']:
        return JSONResponse({'ok': False, 'message': '내 상품 목록에 없는 옵션이에요.'})
    try:
        price = int(d.get('price') or 0)
    except (TypeError, ValueError):
        price = 0
    if price < 100:
        return JSONResponse({'ok': False, 'message': '가격을 못 읽었어요.'})
    w['caps'][vid] = {'price': price, 'seller': str(d.get('seller') or '')[:60], 'others': int(d.get('others') or 0), 'at': db.now()}
    msg = wn.judge(w['items'][vid], w['caps'][vid], w['cfg'].get('vendor', ''))
    if w['cfg'].get('auto') and CREDS['fn']():
        r = next(x for x in _winner_rows(c, w) if x['vid'] == vid)
        allowed, why = wn.auto_allowed(w['hist'].get(vid))
        if r['prop']['ok'] and allowed:
            try:
                _apply_price(c, w, vid, r['prop']['새 가격'], '🤖 자동 맞추기')
                msg += f" → 🤖 {r['prop']['새 가격']:,}원으로 바꿈"
            except (cp.CoupangAPIError, ValueError, TypeError) as e:
                db.log(c, 'ERROR', 'winner', f'자동 맞추기 실패 {vid}: {e}')
        elif r['prop']['ok']:
            msg += f' (자동 안 바꿈: {why})'
    w['checked_at'] = db.now()
    db.set_setting(c, 'winner', w)
    return JSONResponse({'ok': True, 'message': msg})


@app.post('/coupang/winner/ship')
async def winner_ship(request: Request):
    """출고 소요일(배송일) 한꺼번에 — 빠를수록 위너에 유리."""
    f = await request.form()
    c = conn()
    w = _wst(c)
    spids = list(dict.fromkeys(it['spid'] for vid, it in w['items'].items()
                               if vid in set(f.getlist('vid') if hasattr(f, 'getlist') else [f.get('vid')])))
    days = str(f.get('days') or '').strip()
    if not spids or not days.isdigit():
        return back('/coupang/winner#ship', '상품을 체크하고 날짜(숫자)를 넣어 주세요.')
    ok, bad = 0, []
    for spid in spids:
        try:
            cpg.update_ship_days(spid, days, CREDS['fn']())
            ok += 1
            for it in w['items'].values():
                if it['spid'] == spid:
                    it['days'] = int(days)
        except (cp.CoupangAPIError, ValueError, TypeError) as e:
            bad.append(f'{spid}: {str(e)[:60]}')
    db.set_setting(c, 'winner', w)
    db.log(c, 'INFO' if not bad else 'ERROR', 'ship_days', f'출고 소요일 {days}일 · 성공 {ok} · 실패 {len(bad)}')
    return back('/coupang/winner', f'배송일(출고 소요일) {days}일 → 상품 {ok}개' + (f' · 실패 {len(bad)}: {bad[0]}' if bad else '') + ' (쿠팡이 다시 심사할 수 있어요)')


# v70: 상황실 공통 기능 라이브러리. 실제 존재하는 기존 내부 경로와 공식 진입점만 목록에 넣는다.
# '추가'는 저장된 즐겨찾기/메뉴 연결이며 자동화 성공을 의미하지 않는다.
HUB_CATALOG = {
 'china': [
  ('상품 검색·가져오기','/chinaggook','프로그램 기능'),
  ('상품 작업대','/studio','프로그램 기능'),
  ('구매 목록·발주 기록','/buy','프로그램 기능'),
  ('차이나꾹 원본 사이트','https://chinaggook.domeggook.com/','사이트 진입점'),
  ('★ 차이나꾹 신청내역·입고대기 바로가기','https://chinaggook.domeggook.com/home/leaving/list.php?s=32','사이트 진입점'),
  ('구매·배송 관리','/chinaggook','프로그램 기능'),
  ('담당 매니저 채팅','https://eg1688.eggdone.com/','사이트 진입점'),
  ('배송비 포함 마진 계산','/calc','프로그램 기능'),
  ('상품 목록·정보 변경','/','프로그램 기능'),
  ('키워드 분석','/keywords','프로그램 기능'),
  ('상품 콘텐츠·상세페이지','/content','프로그램 기능'),
  ('작업 진행 기록','/logs','프로그램 기능')],
 'speed': [
  ('아이엠스피드 원본 사이트','https://imspeed.kr/','사이트 진입점'),
  ('배송대행·합포장 (사이트에서 선택)','https://imspeed.kr/','사이트 진입점'),
  ('입고·검수 (사이트에서 선택)','https://imspeed.kr/','사이트 진입점'),
  ('국제배송·출고 (사이트에서 선택)','https://imspeed.kr/','사이트 진입점'),
  ('배송비 포함 마진 계산','/calc','프로그램 기능'),
  ('구매 목록·상품 연결','/buy','프로그램 기능'),
  ('상품 작업대','/studio','프로그램 기능'),
  ('작업 진행 기록','/logs','프로그램 기능'),
  ('📥 엑셀 신청서 만들기 (구매 목록)','/buy#imspeed','프로그램 기능')],
 'coupang': [
  ('가격 변경·운영 관리','/coupang/ops','프로그램 기능'),
  ('상세페이지 제작·등록 준비','/studio','프로그램 기능'),
  ('아이템위너·가격 관리','/coupang/winner','프로그램 기능'),
  ('상품 대량 등록 준비','/studio','프로그램 기능'),
  ('주문·발송 처리','/coupang/fulfill','프로그램 기능'),
  ('로켓그로스 재고 관리','/coupang/rg','프로그램 기능'),
  ('재고·상품 상태','/coupang/ops','프로그램 기능'),
  ('쿠팡 API 연결 설정','/coupang','프로그램 기능'),
  ('WING 고객문의·CS (사이트에서 선택)','https://wing.coupang.com/','사이트 진입점'),
  ('쿠팡 WING 로그인','https://wing.coupang.com/','사이트 진입점'),
  ('키워드 분석','/keywords','프로그램 기능'),
  ('판매·작업 기록','/logs','프로그램 기능'),
  ('상품 목록','/','프로그램 기능'),
  ('마진 계산','/calc','프로그램 기능')]
}

HUB_DEFAULT = {'china':[0,2,3,4,6], 'speed':[0,4,8], 'coupang':[0,1,2,4,5,8]}
HUB_NAMES = {'china':'차이나꾹','speed':'아이엠스피드','coupang':'쿠팡'}


def _hub_selected(c, site):
    values = db.get_setting(c, 'hub_menu_'+site, None)
    if not isinstance(values, list):
        values = HUB_DEFAULT[site]
    return [n for n in values if isinstance(n, int) and 0 <= n < len(HUB_CATALOG[site])]



# v98: 하나의 화면에서 마켓별 바로가기 및 영업 진행 상태를 저장합니다.
# 상태는 사용자가 확인해 표시한 것이며 API 연결/검색 노출 확인을 뜻하지 않습니다.
MARKET_PORTAL = [
    {'id':'coupang','name':'쿠팡','url':'https://wing.coupang.com/','desc':'로켓그로스·상품등록·광고','integration':'기존 쿠팡 연결 설정','internal':'/hub/coupang'},
    {'id':'naver','name':'네이버 스마트스토어','url':'https://sell.smartstore.naver.com/','desc':'네이버 쇼핑·상품 등록','integration':'기존 스마트스토어 API / 마켓 등록','internal':'/markets'},
    {'id':'st11','name':'11번가','url':'https://soffice.11st.co.kr/','desc':'셀러오피스·상품 등록','integration':'기존 11번가 API / 마켓 등록','internal':'/markets'},
    {'id':'gmarket','name':'G마켓','url':'https://www.esmplus.com/','desc':'ESM PLUS·상품·광고','integration':'현재 엑셀 등록 지원 · API 별도 설정 필요','internal':'/markets'},
    {'id':'auction','name':'옥션','url':'https://www.esmplus.com/','desc':'G마켓과 ESM PLUS 공동 관리','integration':'현재 엑셀 등록 지원 · API 별도 설정 필요','internal':'/markets'},
    {'id':'lotteon','name':'롯데ON','url':'https://store.lotteon.com/','desc':'스토어센터·입점 신청','integration':'원본 사이트 바로가기 · 수동 관리','internal':'/markets'},
    {'id':'ssg','name':'SSG.COM','url':'https://partners.ssgadm.com/','desc':'쓱파트너스·입점 안내','integration':'원본 사이트 바로가기 · 수동 관리','internal':'/markets'},
    {'id':'alwayz','name':'올웨이즈','url':'https://alwayzseller.ilevit.com/','desc':'판매자센터·상품 등록','integration':'기존 엑셀 등록 지원 · 업로드는 수동','internal':'/markets'},
]
MARKET_STATUSES = ['미입점','입점 신청 중','입점 완료','상품 준비','상품 등록 완료','판매 중','운영 중단']

@app.get('/market-hub')
async def marketplace_portal(request: Request):
    c = conn()
    saved = db.get_setting(c, 'market_portal_v98', {}) or {}
    if not isinstance(saved,dict): saved={}
    return page('market_portal.html', markets=MARKET_PORTAL, saved=saved,
                statuses=MARKET_STATUSES, msg=request.query_params.get('msg',''))

@app.post('/market-hub/save')
async def marketplace_portal_save(request: Request):
    f = await request.form()
    mid = str(f.get('market_id','')).strip()
    if mid not in {m['id'] for m in MARKET_PORTAL}:
        return back('/market-hub', '마켓을 찾을 수 없어요.')
    status = str(f.get('status','미입점')).strip()
    if status not in MARKET_STATUSES: status='미입점'
    note = str(f.get('note','')).strip()[:500]
    try:
        items = int(f.get('product_count') or 0)
    except (ValueError,TypeError):
        items=0
    items=max(0,min(items,10000000))
    c=conn(); saved=db.get_setting(c,'market_portal_v98',{}) or {}
    if not isinstance(saved,dict): saved={}
    saved[mid] = {'status':status,'note':note,'product_count':items,
                  'updated':time.strftime('%Y-%m-%d %H:%M:%S')}
    db.set_setting(c,'market_portal_v98',saved)
    return back('/market-hub', '마켓 운영 정보 저장 완료')

@app.get('/hub')
async def hub_home(request: Request):
    c = conn()
    t = _today_data(c)
    prods, rk_rows = t['prods'], t['rk_rows']
    order_n = 0
    try:
        order_n = sum(1 for o in _mb_all(c) if o.get('group') in ('🆕 신규 주문', '📦 발송 대기'))
    except Exception:  # noqa: BLE001
        pass
    money = None
    try:
        mv = _mn_view(c)
        money = {'wd': mv['w']['꺼내도 되는 돈'], 'coming': mv['w']['들어올 예정'], 'per': mv['r']['개당 순이익']}
    except Exception:  # noqa: BLE001
        pass
    lose = sum(x['n'] for x in t['todo'] if x['url'] == '/coupang/winner')
    moving = sum(1 for r in rk_rows if r['stage'] not in (rk.STAGES[0], rk.STAGES[-1]))
    cards = [
        ('🤖', 'AI 작업 (채팅으로 시키기)', '/agent', '', '1688 찾기 → 컨셉 → 캔바 상세 → 쿠팡 등록을 채팅으로', 'green'),
        ('🚀', '자동 상품등록', '/autoreg', '', '체크 → 판매가·상세·쿠팡 기준 자동 → [모두 등록]', 'green'),
        ('📋', '오늘 할 일', '/today', f"{len(t['todo'])}가지", '지금 처리할 것만 모아 봐요', 'red' if t['todo'] else ''),
        ('🧩', '상품 찾기 · 상세페이지', '/studio', f"{len(prods)}개", f"상세 완성 {sum(1 for p in prods if (p.get('detail_status') or '') == '완성')}개", ''),
        ('🇨🇳', '차이나꾹 주문 · 입고', '/hub/china', '', '구매 목록 → 차이나꾹 주문 → 입고 확인', ''),
        ('🚀', '로켓그로스 입고 · 재고', '/rocket', f"{moving}건 진행", f"재주문 필요 {sum(1 for r in rk_rows if r['ro']['재주문'])}개", 'amber' if moving else ''),
        ('🛒', '쿠팡 주문 · 위너 가격', '/hub/coupang', f"위너 아님 {lose}" if lose else '', '주문·발송 · 아이템위너 · 가격', 'amber' if lose else ''),
        ('🛍', '스마트스토어 · 11번가 · G마켓 · 옥션', '/mboard', f"처리할 주문 {order_n}건" if order_n else '', '주문 · 발송 · 상품 상세', 'red' if order_n else ''),
        ('💰', '자금 관리 · 정산', '/money', f"{money['wd']:,}원" if money else '', '생활비로 꺼내도 되는 돈 · 매입·순이익 계산', 'green' if money and money['wd'] else ''),
        ('⚙️', '설정 · API 키', '/settings', '', '쿠팡·네이버·11번가 키 저장 · 백업', ''),
    ]
    return page('hub_home.html', ws_on='/hub', cards=cards, todo=t['todo'][:6], n_todo=len(t['todo']), money=money, order_n=order_n,
                moving=moving, n_prod=len(prods), msg=request.query_params.get('msg', ''))


@app.post('/api/chinaggook/order-snapshot')
async def chinaggook_order_snapshot(request: Request):
    """User initiated capture from the existing browser extension. No buyer PII."""
    if not EXT_ORIGIN.match(request.headers.get('origin', '')):
        return JSONResponse({'ok': False, 'message': '쇼핑몰 확장에서만 전송할 수 있어요.'}, status_code=403)
    try:
        data = await request.json()
    except ValueError:
        return JSONResponse({'ok': False, 'message': '잘못된 데이터입니다.'}, status_code=400)
    url = str(data.get('url') or '')
    if not url.startswith('https://chinaggook.domeggook.com/home/leaving/'):
        return JSONResponse({'ok': False, 'message': '차이나꾹 신청내역 화면에서만 가져올 수 있어요.'}, status_code=400)
    allowed = ['견적대기','견적제출보류','수입대행불가','신청취소','수입대행결제대기','박스통관결제대기',
               '결제완료','미완료신청건','입고대기','중국내배송중','입고완료(견적대기)',
               '물류비결제대기','물류비결제완료','출고완료']
    raw = data.get('counts') or {}
    counts = {}
    for key in allowed:
        value = raw.get(key)
        if isinstance(value, int) and 0 <= value <= 999999:
            counts[key] = value
    orders = []
    for x in (data.get('orders') or [])[:100]:
        if not isinstance(x, dict): continue
        number = re.sub(r'[^0-9]', '', str(x.get('number') or ''))[:25]
        if not (8 <= len(number) <= 25): continue
        status = str(x.get('status') or '').strip()[:45]
        if status not in allowed: status = '상태 확인 필요'
        orders.append({'number':number, 'status':status})
    if not counts and not orders:
        return JSONResponse({'ok': False, 'message': '읽을 수 있는 주문 현황이 없어요. 신청리스트 화면을 열어 다시 눌러주세요.'}, status_code=400)
    snapshot = {'counts':counts, 'orders':orders, 'updated':time.strftime('%Y-%m-%d %H:%M:%S'), 'url':url}
    db.set_setting(conn(), 'chinaggook_order_snapshot', snapshot)
    return JSONResponse({'ok':True,'message':f'현황 저장 완료 · 상태 {len(counts)}개 · 주문 {len(orders)}건'})


@app.get('/hub/{site}')
async def hub_site(request: Request):
    site = request.path_params.get('site', '')
    if site not in HUB_CATALOG:
        return RedirectResponse('/hub', status_code=303)
    c = conn()
    chosen = _hub_selected(c, site)
    return page('hub_site.html', site=site, site_name=HUB_NAMES[site], catalog=HUB_CATALOG[site],
                chosen=chosen, wing_urls=(db.get_setting(c, 'hub_wing_feature_urls', {}) or {}) if site=='coupang' else {}, snapshot=(db.get_setting(c, 'chinaggook_order_snapshot', {}) or {}) if site=='china' else {}, msg=request.query_params.get('msg',''))


# v95 — 쿠팡 기능별 WING 주소: 검증된 기본 홈 + 사용자가 WING에서 복사한 개별 경로 저장.
# WING 페이지 URL을 추측하지 않으며, 다른 도메인과 javascript: 같은 스킴은 허용하지 않는다.
@app.post('/hub/coupang/wing-url')
async def hub_coupang_wing_url(request: Request):
    from urllib.parse import urlparse
    form = await request.form()
    try:
        number = int(form.get('feature', '-1'))
    except (TypeError, ValueError):
        return back('/hub/coupang', '올바르지 않은 기능 번호입니다.')
    if number not in range(len(HUB_CATALOG['coupang'])):
        return back('/hub/coupang', '기능을 찾을 수 없습니다.')
    value = str(form.get('wing_url', '')).strip()
    c = conn()
    urls = db.get_setting(c, 'hub_wing_feature_urls', {}) or {}
    if not isinstance(urls, dict):
        urls = {}
    if not value:
        urls.pop(str(number), None)
        msg = '개별 주소를 초기화했어요. 쿠팡 WING 홈으로 연결됩니다.'
    else:
        parts = urlparse(value)
        if parts.scheme != 'https' or parts.hostname != 'wing.coupang.com' or parts.username or parts.password or len(value)>1200:
            return back('/hub/coupang', 'https://wing.coupang.com/ 주소만 저장할 수 있어요.')
        urls[str(number)] = value
        msg = '쿠팡 메뉴 주소를 저장했어요. 다음부터 해당 기능 버튼에 적용됩니다.'
    db.set_setting(c, 'hub_wing_feature_urls', urls)
    return back('/hub/coupang', msg)


@app.post('/hub/{site}/toggle')
async def hub_toggle(request: Request):
    site = request.path_params.get('site', '')
    if site not in HUB_CATALOG:
        return RedirectResponse('/hub', status_code=303)
    data = await request.form()
    try:
        feature = int(data.get('feature', -1))
    except (ValueError, TypeError):
        return back('/hub/'+site, '잘못된 기능 번호입니다.')
    if feature not in range(len(HUB_CATALOG[site])):
        return back('/hub/'+site, '존재하지 않는 기능입니다.')
    c=conn()
    chosen = _hub_selected(c, site)
    if data.get('action') == 'add' and feature not in chosen:
        chosen.append(feature)
    elif data.get('action') == 'remove':
        chosen = [x for x in chosen if x != feature]
    db.set_setting(c, 'hub_menu_'+site, chosen)
    return RedirectResponse('/hub/'+site, status_code=303)


@app.post('/hub/{site}/menus')
async def hub_menus(request: Request, site: str):
    if site not in HUB_CATALOG:
        return RedirectResponse('/hub', status_code=303)
    data = await request.form()
    selected = set()
    for raw in data.getlist('feature'):
        try:
            n = int(raw)
            if 0 <= n < len(HUB_CATALOG[site]):
                selected.add(n)
        except (TypeError, ValueError):
            pass
    c=conn()
    db.set_setting(c, 'hub_menu_'+site, sorted(selected))
    return back('/hub/'+site, '선택한 기능을 상황실에 저장했어요. 사이트 연동 상태는 각 기능에서 확인해 주세요.')


# v79 — 국내 운동복 도매처와 배송비 포함 견적 비교 (기존 상품 데이터와 분리)
DOMESTIC_SOURCES_V79 = [
    {'name':'셀루프 B2B', 'url':'https://selloop.co.kr/category/1481', 'desc':'요가복·필라테스복 카테고리 · 도매가 로그인 확인'},
    {'name':'도매꾹', 'url':'https://domeggook.com/', 'desc':'국내 도매 상품 검색 · 최소주문량 확인'},
    {'name':'신상마켓', 'url':'https://www.sinsangmarket.kr/', 'desc':'동대문 의류 도매 · 회원 조건 확인'},
    {'name':'온채널', 'url':'https://www.onch3.co.kr/', 'desc':'B2B 공급처 · 상품별 출고 조건 확인'},
    {'name':'오너클랜', 'url':'https://www.ownerclan.com/', 'desc':'종합 도매 · 운동용품 등 검색'},
]

@app.get('/wholesale')
async def wholesale_page(request: Request):
    return page('wholesale.html', sources=DOMESTIC_SOURCES_V79,
                msg=request.query_params.get('msg', ''))


def _wholesale_total(row):
    qty = int(row['qty'])
    return int(row['price'])*qty + int(row['delivery']) + int(row['handling']) - int(row['discount'])


@app.get('/wholesale/compare')
async def wholesale_compare_page(request: Request):
    c = conn()
    quotes = db.get_setting(c, 'v79_wholesale_quotes', []) or []
    query = (request.query_params.get('product') or '').strip()
    shown = [dict(r, total=_wholesale_total(r), per_unit=round(_wholesale_total(r)/int(r['qty'])))
             for r in quotes if not query or r['product'].strip().casefold() == query.casefold()]
    shown.sort(key=lambda r: (r['total'], r['per_unit']))
    # 서로 다른 상품/수량의 견적을 최저가로 혼동하지 않도록 그룹 단위로만 최저 표시
    groups = {}
    for row in shown:
        key=(row['product'].strip().casefold(), int(row['qty']))
        groups.setdefault(key, []).append(row)
    for group in groups.values():
        for idx, row in enumerate(group):
            row['winner'] = idx == 0 and len(group) >= 2
            row['comparable'] = len(group) >= 2
    return page('wholesale_compare.html', rows=shown, sources=DOMESTIC_SOURCES_V79,
                query=query, msg=request.query_params.get('msg', ''))


@app.post('/wholesale/compare/add')
async def wholesale_compare_add(request: Request):
    from urllib.parse import quote as urlquote, urlsplit
    f = await request.form()
    product = str(f.get('product') or '').strip()[:120]
    supplier = str(f.get('supplier') or '').strip()[:80]
    try:
        qty = int(str(f.get('qty') or '1').replace(',',''))
        values = [int(str(f.get(field) or '0').replace(',','')) for field in ('price','delivery','handling','discount')]
    except ValueError:
        return back('/wholesale/compare', '가격·배송비·수량은 숫자로 입력해 주세요.')
    if not product or not supplier or qty < 1 or qty > 100000 or any(v < 0 or v > 1000000000 for v in values):
        return back('/wholesale/compare', '상품명·공급처·수량과 0 이상의 비용을 확인해 주세요.')
    if values[3] > values[0]*qty+values[1]+values[2]:
        return back('/wholesale/compare', '할인 금액이 전체 비용보다 클 수 없어요.')
    url = str(f.get('url') or '').strip()[:800]
    if url:
        parsed = urlsplit(url)
        if parsed.scheme not in ('https','http') or not parsed.hostname:
            return back('/wholesale/compare', '상품 링크는 http(s) 주소를 사용해 주세요.')
    c = conn()
    rows = db.get_setting(c, 'v79_wholesale_quotes', []) or []
    import uuid
    rows.append({'id':uuid.uuid4().hex, 'product':product,'supplier':supplier,'qty':qty,'price':values[0],
                 'delivery':values[1],'handling':values[2],'discount':values[3], 'url':url,
                 'updated_at':time.strftime('%Y-%m-%d %H:%M:%S')})
    db.set_setting(c, 'v79_wholesale_quotes', rows[-1000:])
    return RedirectResponse('/wholesale/compare?product='+urlquote(product)+'&msg='+urlquote('견적을 저장했어요. 같은 상품·같은 수량의 견적을 추가하면 최저가를 표시해요.'),status_code=303)


@app.post('/wholesale/compare/delete')
async def wholesale_compare_delete(request: Request):
    f=await request.form()
    c=conn()
    rows=db.get_setting(c, 'v79_wholesale_quotes', []) or []
    rows=[r for r in rows if r.get('id')!=str(f.get('id') or '')]
    db.set_setting(c, 'v79_wholesale_quotes', rows)
    return back('/wholesale/compare', '견적을 삭제했어요.')


# v94 — 대량발주·배송/취소 상황판: 기존 제품·쿠팡·차이나꾹 로직과 분리된 장부
@app.get('/shipments')
async def shipment_dashboard(request: Request):
    from . import shipment_board as sb
    c = conn()
    sb.init(c)
    rows = sb.all_rows(c)
    selected = request.query_params.get('supplier','전체')
    if selected in sb.SUPPLIERS:
        rows = [r for r in rows if r['supplier']==selected]
    selected_stage = request.query_params.get('stage','전체')
    if selected_stage in sb.STAGES:
        rows = [r for r in rows if r['stage']==selected_stage]
    search = request.query_params.get('q','').strip().lower()[:100]
    if search:
        rows = [r for r in rows if search in ' '.join(str(r.get(k,'')) for k in ('product_name','order_no','product_code','tracking_no')).lower()]
    return page('shipments.html', rows=rows, stats=sb.stats(rows), suppliers=sb.SUPPLIERS,
                stages=sb.STAGES, cancellations=sb.CANCEL_STATES, supplier=selected, stage=selected_stage,
                q=search, msg=request.query_params.get('msg',''))


@app.post('/shipments/save')
async def shipment_save(request: Request):
    from . import shipment_board as sb
    d = await request.form()
    c = conn()
    sb.init(c)
    try:
        row_id = int(d.get('row_id')) if d.get('row_id') else None
        sb.upsert(c,d,row_id)
        return back('/shipments', '상품별 배송 수량과 상태를 저장했어요. 실제 업체 주문/취소는 별도로 진행해야 합니다.')
    except (ValueError, __import__('sqlite3').IntegrityError) as e:
        return back('/shipments', '저장 실패: '+str(e)[:200])


@app.post('/shipments/bulk')
async def shipment_bulk(request: Request):
    from . import shipment_board as sb
    import csv, io, sqlite3
    d = await request.form()
    text = str(d.get('rows') or '')
    if len(text) > 100000:
        return back('/shipments','한번에 10만 자 이하로 입력해 주세요.')
    c = conn()
    sb.init(c)
    ok, failures = 0, []
    for idx, row in enumerate(csv.reader(io.StringIO(text, newline='')), 1):
        if idx > 300:
            failures.append('최대 300행까지만 처리합니다.')
            break
        if not row or not any(v.strip() for v in row):
            continue
        if idx == 1 and row[0].strip() in ('공급처','supplier'):
            continue
        try:
            if len(row) < 4:
                raise ValueError('공급처,주문번호,상품명,주문수량 4칸 이상 필요')
            # 공급처,주문번호,상품명,주문수량,발송수량,입고수량,상품코드,배송상태,취소상태,송장번호,박스수량,중량
            fields = ['supplier','order_no','product_name','ordered_qty','shipped_qty','received_qty','product_code','stage','cancel_status','tracking_no','boxes','total_weight_kg']
            item = {k:row[i].strip() for i,k in enumerate(fields) if i < len(row)}
            sb.upsert(c,item)
            ok += 1
        except (ValueError,sqlite3.IntegrityError) as e:
            failures.append(f'{idx}행: {str(e)[:65]}')
    return back('/shipments', f'{ok}건 저장 · 실패 {len(failures)}건' + (' ('+'; '.join(failures[:2])+')' if failures else ''))


# ═══════════════════════════════════════════════ 🚀 로켓그로스 입고·배송 (v99)
from . import rocket as rk  # noqa: E402

RK_LINKS = [('쿠팡 WING', 'https://wing.coupang.com/', '로그인 → 로켓그로스 → 입고 관리 · 입고 생성 · 바코드'),
            ('차이나꾹 신청내역', 'https://chinaggook.domeggook.com/home/leaving/list.php?s=32', '결제·출고·통관 상태'),
            ('쿠팡 마켓플레이스 판매자 도움말', 'https://helpseller.coupang.com/', '로켓그로스 입고 가이드 검색'),
            ('3102 폼 라벨지', 'https://www.coupang.com/np/search?q=3102+%ED%8F%BC%ED%85%8D+%EB%9D%BC%EB%B2%A8%EC%A7%80', 'A4 40칸 바코드 라벨지 사기')]


def _rk(c):
    d = db.get_setting(c, 'rocket_v99', {}) or {}
    d.setdefault('rows', {})
    d.setdefault('lead', 14)
    d.setdefault('safety', 7)
    return d


def _rk_rows(d):
    rows = []
    for rid, r in d['rows'].items():
        ro = rk.reorder(r.get('stock'), r.get('per_day'), int(d['lead']), int(d['safety'])) if r.get('stage') == rk.STAGES[-1] else {'남은 날': None, '재주문': False, '추천 수량': 0}
        rows.append(dict(r, rid=rid, ro=ro, si=rk.STAGES.index(r.get('stage', rk.STAGES[0])) if r.get('stage') in rk.STAGES else 0))
    rows.sort(key=lambda x: (x['si'], x.get('name', '')))
    return rows


def _rk_new(d, **kw):
    rid = f"r{int(time.time() * 1000) % 10**10}{len(d['rows'])}"
    base = {'pid': None, 'name': '', 'opt': '', 'sku': '', 'src': '직접', 'stage': rk.STAGES[0], 'barcode': '', 'ordered': 0, 'arrived': 0,
            'good': 0, 'bad': 0, 'inbound_no': '', 'vid': '', 'memo': '', 'stock': None, 'per_day': None, 'updated': db.now()}
    base.update(kw)
    d['rows'][rid] = base
    return rid


@app.get('/rocket')
async def rocket_page(request: Request):
    c = conn()
    d = _rk(c)
    rows = _rk_rows(d)
    by = {s: [r for r in rows if r['stage'] == s] for s in rk.STAGES}
    qty = lambda rs, k='ordered': sum(int(r.get(k) or 0) for r in rs)  # noqa: E731
    kpi = {'건': len(rows), '이동': qty(by[rk.STAGES[0]]), '작업': sum(qty(by[s], 'arrived') or qty(by[s]) for s in rk.STAGES[1:4]),
           '신청': qty(by[rk.STAGES[4]], 'good'), '판매': sum(int(r.get('stock') or 0) for r in by[rk.STAGES[-1]]),
           '재주문': sum(1 for r in rows if r['ro']['재주문'])}
    return page('rocket.html', ws_on='/rocket', rows=rows, by=by, kpi=kpi, stages=rk.STAGES, tips=rk.STAGE_TIPS, checklist=rk.CHECKLIST,
                links=RK_LINKS, lead=d['lead'], safety=d['safety'], has_key=bool(CREDS['fn']()), stock_at=d.get('stock_at', ''),
                scan=_rgs_view(_rgs(c)), scan_cfg=_rgs(c),
                msg=request.query_params.get('msg', ''))


@app.post('/rocket/import')
async def rocket_import(request: Request):
    """구매 목록(로켓그로스 상품) · 📦 대량발주·배송(입고 수량 있는 줄)에서 가져오기 — 이미 있는 건 건너뜀."""
    c = conn()
    d = _rk(c)
    have = {(r.get('src_key') or '') for r in d['rows'].values()}
    n = 0
    try:
        for r in _buy_rows(c):
            if (r.get('sell_type') or '') != '로켓그로스':
                continue
            for o in r['opts']:
                q = int(r['qty'].get(o) or 0)
                key = f"buy:{r['id']}:{o}"
                if q and key not in have:
                    _rk_new(d, pid=r['id'], name=(r.get('coupang_name') or r['keyword'])[:40], opt='' if o == '단일' else o, sku=r.get('sku', ''),
                            src='구매 목록', src_key=key, ordered=q)
                    n += 1
    except Exception as e:  # noqa: BLE001
        db.log(c, 'WARN', 'rocket', f'구매 목록 가져오기 건너뜀: {e}')
    try:
        from . import shipment_board as sb
        sb.init(c)
        for s in c.execute('SELECT * FROM bulk_shipments').fetchall():
            s = dict(s)
            key = f"ship:{s['id']}"
            if key in have or s.get('stage') == '취소 완료':
                continue
            arrived = int(s.get('received_qty') or 0)
            _rk_new(d, name=s['product_name'][:40], opt=s.get('product_code') or '', src=f"{s['supplier']} {s['order_no']}", src_key=key,
                    ordered=int(s.get('ordered_qty') or 0), arrived=arrived, stage=rk.STAGES[1] if arrived else rk.STAGES[0], memo=s.get('tracking_no') or '')
            n += 1
    except Exception as e:  # noqa: BLE001
        db.log(c, 'WARN', 'rocket', f'배송상황판 가져오기 건너뜀: {e}')
    db.set_setting(c, 'rocket_v99', d)
    return back('/rocket', f'새 입고 건 {n}개를 가져왔어요.' if n else '새로 가져올 건이 없어요. (구매 목록에서 🚀 로켓그로스 상품 수량을 넣었는지, 📦 대량발주·배송에 기록했는지 확인)')


@app.post('/rocket/add')
async def rocket_add(request: Request):
    f = await request.form()
    c = conn()
    d = _rk(c)
    name = str(f.get('name') or '').strip()[:60]
    if not name:
        return back('/rocket', '상품 이름을 넣어 주세요.')
    r = rk.clean_row(f)
    _rk_new(d, name=name, opt=str(f.get('opt') or '').strip()[:40], **{k: r[k] for k in ('ordered', 'barcode', 'stage', 'memo')})
    db.set_setting(c, 'rocket_v99', d)
    return back('/rocket', f'입고 건 [{name}]을 추가했어요.')


@app.post('/rocket/save')
async def rocket_save(request: Request):
    f = await request.form()
    c = conn()
    d = _rk(c)
    act = str(f.get('act') or 'save')
    pick = set(f.getlist('pick') if hasattr(f, 'getlist') else [])
    n = 0
    for rid, row in list(d['rows'].items()):
        if f.get(f'stage_{rid}') is not None:
            vals = rk.clean_row({k: f.get(f'{k}_{rid}') for k in ('stage', 'barcode', 'ordered', 'arrived', 'good', 'bad', 'inbound_no', 'vid', 'memo')})
            if vals['arrived'] and vals['good'] + vals['bad'] > vals['arrived']:
                return back('/rocket', f"[{row['name']}] 좋은 수량 + 불량 수량이 도착 수량보다 많아요.")
            row.update(vals)
        if rid in pick:
            if act == 'next' and row['stage'] != rk.STAGES[-1]:
                row['stage'] = rk.STAGES[rk.STAGES.index(row['stage']) + 1]
                n += 1
            elif act == 'delete':
                d['rows'].pop(rid)
                n += 1
                continue
        row['updated'] = db.now()
    db.set_setting(c, 'rocket_v99', d)
    return back('/rocket', {'next': f'{n}건을 다음 단계로 넘겼어요.', 'delete': f'{n}건을 지웠어요.'}.get(act, '저장했어요.'))


@app.post('/rocket/settings')
async def rocket_settings(request: Request):
    f = await request.form()
    c = conn()
    d = _rk(c)
    try:
        d['lead'] = max(1, min(120, int(f.get('lead') or 14)))
        d['safety'] = max(0, min(60, int(f.get('safety') or 7)))
    except ValueError:
        return back('/rocket', '숫자로 넣어 주세요.')
    db.set_setting(c, 'rocket_v99', d)
    return back('/rocket', f"재주문 기준: 차이나꾹 배송 {d['lead']}일 + 여유 {d['safety']}일")


@app.post('/rocket/stock')
async def rocket_stock(request: Request):
    """쿠팡 로켓창고 재고 (공식 API 읽기) → 옵션ID가 같은 줄에 재고·하루 판매량 넣기."""
    c = conn()
    d = _rk(c)
    try:
        inv = cpg.rg_status(CREDS['fn']())
    except (cp.CoupangAPIError, ValueError, TypeError) as e:
        return back('/rocket', f'로켓창고 재고를 못 불러왔어요: {str(e)[:120]}')
    by_vid = {str(x.get('옵션ID(vendorItemId)') or ''): x for x in inv}
    by_sku = {str(x.get('SKU') or ''): x for x in inv if x.get('SKU')}
    n = 0
    for r in d['rows'].values():
        x = by_vid.get(r.get('vid') or '-') or by_sku.get(r.get('sku') or '-')
        if x:
            r['stock'] = x.get('주문 가능 수량')
            r['per_day'] = rk.daily_sales(x.get('판매 수량(최근)'))
            n += 1
    d['stock_at'] = db.now()
    db.set_setting(c, 'rocket_v99', d)
    return back('/rocket', f'로켓창고 재고 {len(inv)}개 중 {n}개를 입고 건에 연결했어요.' + ('' if n else ' (줄마다 쿠팡 옵션ID를 넣어야 연결돼요)'))


@app.get('/rocket/labels')
async def rocket_labels(request: Request):
    """🏷 바코드 라벨 인쇄: 3102 폼(A4 40칸 · 52.5×29.7mm). 좋은 수량(없으면 도착·주문 수량)만큼."""
    c = conn()
    d = _rk(c)
    want = [x for x in request.query_params.get('ids', '').split(',') if x]
    labels, skipped = [], []
    for rid in want:
        r = d['rows'].get(rid)
        if not r:
            continue
        if not r.get('barcode'):
            skipped.append(r['name'])
            continue
        try:
            svg = rk.barcode_svg(r['barcode'])
        except ValueError:
            skipped.append(r['name'])
            continue
        try:
            n = int(request.query_params.get(f'n_{rid}') or 0)
        except ValueError:
            n = 0
        n = n or int(r.get('good') or r.get('arrived') or r.get('ordered') or 1)
        labels += [{'svg': svg, 'code': r['barcode'], 'name': r['name'], 'opt': r.get('opt', '')}] * min(n, 2000)
    return page('rocket_labels.html', labels=labels, skipped=skipped, msg='')


@app.get('/rocket/export.csv')
async def rocket_export(request: Request):
    c = conn()
    buf = _io.StringIO()
    w = _csv.writer(buf)
    w.writerow(['단계', '상품', '옵션', '바코드', '주문', '도착', '좋은 수량', '불량', '입고번호', '쿠팡 옵션ID', '로켓창고 재고', '하루 판매', '남은 날', '재주문', '출처', '메모', '수정'])
    for r in _rk_rows(_rk(c)):
        w.writerow([r['stage'], r['name'], r.get('opt'), r.get('barcode'), r.get('ordered'), r.get('arrived'), r.get('good'), r.get('bad'), r.get('inbound_no'),
                    r.get('vid'), r.get('stock'), r.get('per_day'), r['ro']['남은 날'], 'O' if r['ro']['재주문'] else '', r.get('src'), r.get('memo'), r.get('updated')])
    return _Resp(('﻿' + buf.getvalue()).encode('utf-8'), media_type='text/csv; charset=utf-8',
                 headers={'Content-Disposition': f'attachment; filename="rocket_{date_str()}.csv"'})


# ═══════════════════════════════════════════════ 🗺 판로 확장 전략 (v99)
from . import plan as pl  # noqa: E402


@app.get('/plan')
async def plan_page(request: Request):
    c = conn()
    saved = db.get_setting(c, 'plan_v99', {}) or {}
    flat = [ch for g in pl.GROUPS for ch in g['channels']]
    cnt = {s: sum(1 for ch in flat if (saved.get(ch['id']) or {}).get('status', pl.STATUSES[0]) == s) for s in pl.STATUSES}
    return page('plan.html', ws_on='/plan', groups=pl.GROUPS, roadmap=pl.ROADMAP, statuses=pl.STATUSES, saved=saved, cnt=cnt, total=len(flat),
                msg=request.query_params.get('msg', ''))


@app.post('/plan/save')
async def plan_save(request: Request):
    f = await request.form()
    cid = str(f.get('id') or '')
    if cid not in pl.CHANNEL_IDS:
        return back('/plan', '채널을 찾을 수 없어요.')
    c = conn()
    saved = db.get_setting(c, 'plan_v99', {}) or {}
    saved[cid] = dict(pl.clean(f), updated=db.now())
    db.set_setting(c, 'plan_v99', saved)
    return back(f'/plan#ch-{cid}', '저장했어요.')


# ═══════════════════════════════════════════════ 📋 오늘 할 일 (v99) — 여러 화면에 흩어진 할 일을 한 곳에
def _today_data(c):
    prods = db.all_products(c)
    rkd = _rk(c)
    rk_rows = _rk_rows(rkd)
    todo = []

    def add(icon, title, n, url, hint, level='blue'):
        if n:
            todo.append({'icon': icon, 'title': title, 'n': n, 'url': url, 'hint': hint, 'level': level})
    add('🔔', '로켓그로스 재주문 필요', sum(1 for r in rk_rows if r['ro']['재주문']), '/rocket', '남은 날이 배송 기간보다 짧아요 → 차이나꾹 주문', 'red')
    for i, s in enumerate(rk.STAGES[:-1]):
        add('🚀', f'로켓그로스 {s}', sum(1 for r in rk_rows if r['stage'] == s), f'/rocket#st{i + 1}', rk.STAGE_TIPS[s], 'amber' if i in (1, 2, 3) else 'blue')
    add('🏷', '바코드 숫자 없는 입고 건', sum(1 for r in rk_rows if r['stage'] in rk.STAGES[1:4] and not r.get('barcode')), '/rocket', 'WING에서 바코드 만들고 숫자 넣기', 'amber')
    add('📝', '정보 확인이 필요한 상품', sum(1 for p in prods if (p.get('status') or '') == '정보확인필요'), '/studio', '가격·옵션·사진 보완 → 📸 자동 캡처', 'amber')
    add('🛠', '상세페이지 없는 상품', sum(1 for p in prods if (p.get('detail_status') or '') != '완성'), '/studio', '작업실에서 체크 → 🛠 상세 만들기')
    add('🚀', '쿠팡 등록 전 상품', sum(1 for p in prods if not p.get('seller_product_id') and (p.get('detail_status') or '') == '완성'), '/studio', '상세 완성 → 🚀 쿠팡 등록 (승인 필요)')
    buy = _buylist(c)
    add('🛒', '구매 목록 주문 안 한 상품', sum(1 for b in buy.values() if not b.get('done') and sum(int(x or 0) for x in (b.get('qty') or {}).values())), '/buy', '차이나꾹에서 주문하고 ✔ 체크')
    snap = db.get_setting(c, 'chinaggook_order_snapshot', {}) or {}
    pay = sum(int(v) for k, v in (snap.get('counts') or {}).items() if '결제대기' in k)
    add('💳', '차이나꾹 결제 대기', pay, 'https://chinaggook.domeggook.com/home/leaving/list.php?s=32', f"신청내역 기준 {snap.get('updated', '')}", 'red')
    try:
        from . import shipment_board as sb
        sb.init(c)
        moving = c.execute("SELECT COUNT(*) FROM bulk_shipments WHERE stage NOT IN ('배송 완료','취소 완료')").fetchone()[0]
        add('📦', '배송 중인 대량발주', moving, '/shipments', '업체에서 배송 상태 확인 후 갱신')
    except Exception:  # noqa: BLE001
        pass
    w = db.get_setting(c, 'winner', {}) or {}
    from . import winner as _wn
    lose = sum(1 for vid, it in (w.get('items') or {}).items() if _wn.judge(it, (w.get('caps') or {}).get(vid), (w.get('cfg') or {}).get('vendor', '')).startswith('❌'))
    add('🏆', '쿠팡 위너가 아닌 옵션', lose, '/coupang/winner', '바닥가 위에서 가격 맞추기', 'amber')
    mbd = db.get_setting(c, 'mboard_v101', {}) or {}
    allo = [o for rows in (mbd.get('orders') or {}).values() for o in rows]
    add('🛍', '마켓 새 주문 (스마트스토어·11번가·G마켓·옥션)', sum(1 for o in allo if o.get('group') == '🆕 신규 주문'), '/mboard?g=%F0%9F%86%95%20%EC%8B%A0%EA%B7%9C%20%EC%A3%BC%EB%AC%B8', '발주확인 → 송장 넣고 발송처리', 'red')
    add('📦', '마켓 발송 대기', sum(1 for o in allo if o.get('group') == '📦 발송 대기'), '/mboard', '송장번호 넣고 발송처리', 'amber')
    try:
        mv = _mn_view(c)
        add('💰', '입금 예정일이 지난 정산 (입금 확인하기)', len(mv['due']), '/money#ledger', '통장 확인 → 장부 상태를 ✅ 입금 확인으로', 'amber')
        add('⚡', '빠른정산 신청할 수 있는 정산 예정 건', len(mv['fast']), '/money#settle', '판매자센터에서 사장님이 직접 신청 (자동 인출 안 해요)', 'amber')
        if mv['w']['꺼내도 되는 돈'] >= max(1, int(mv['d']['alert'])):
            add('💵', f"생활비로 꺼내도 되는 돈 {mv['w']['꺼내도 되는 돈']:,}원", 1, '/money#wd', '다음 매입비·세금·반품 대비를 빼고 남은 돈 · 인출은 직접 승인', 'green')
    except Exception:  # noqa: BLE001
        pass
    plan = db.get_setting(c, 'plan_v99', {}) or {}
    add('🗺', '판로 확장 — 할 일 적힌 채널', sum(1 for v in plan.values() if v.get('next')), '/plan', '판로 탭의 [다음 할 일]')
    links = [('쿠팡 WING', 'https://wing.coupang.com/'), ('차이나꾹', 'https://chinaggook.domeggook.com/'),
             ('차이나꾹 신청내역', 'https://chinaggook.domeggook.com/home/leaving/list.php?s=32'), ('스마트스토어센터', 'https://sell.smartstore.naver.com/'),
             ('11번가 셀러오피스', 'https://soffice.11st.co.kr/'), ('ESM PLUS', 'https://www.esmplus.com/'), ('네이버 데이터랩', 'https://datalab.naver.com/shoppingInsight/sCategory.naver')]
    return {'todo': todo, 'links': links, 'prods': prods, 'rk_rows': rk_rows}


@app.get('/today')
async def today_page(request: Request):
    t = _today_data(conn())
    return page('today.html', ws_on='/today', todo=t['todo'], links=t['links'], n_prod=len(t['prods']), n_rk=len(t['rk_rows']),
                msg=request.query_params.get('msg', ''))


# v103: 🏠 홈 = 자주 쓰는 것만. 예전 통합 작업실은 /hub-classic 에 그대로.
@app.get('/hub-classic')
async def hub_classic(request: Request):
    c = conn()
    products = db.all_products(c)
    return page('hub.html', total=len(products), ready=sum(bool(p.get('detail_status') == '완성') for p in products),
                selected={key: _hub_selected(c, key) for key in HUB_CATALOG}, catalog=HUB_CATALOG, msg=request.query_params.get('msg', ''))


# ═══════════════════════════════════════════════ 🔎 로켓 없는 상품 찾기 (v100) — 로켓그로스 탭 안
from . import rgscan as rgs  # noqa: E402
from urllib.parse import quote  # noqa: E402


def _rgs(c):
    d = db.get_setting(c, 'rgscan_v100', {}) or {}
    d.setdefault('kws', ['여성 요가복 세트', '요가 레깅스', '테니스 스커트', '필라테스복', '스포츠브라'])
    d.setdefault('auto_min', 0)
    d.setdefault('res', {})
    return d


def _rgs_view(d):
    rows = []
    for kw in d['kws']:
        r = d['res'].get(kw)
        rows.append({'kw': kw, 'r': r, 'cg': cg2.search_url(kw) if hasattr(cg2, 'search_url') else 'https://chinaggook.domeggook.com/',
                     'cp': f'https://www.coupang.com/np/search?q={quote(kw)}'})
    rows.sort(key=lambda x: -((x['r'] or {}).get('sum') or {}).get('score', -1))
    return rows


@app.get('/api/rgscan/urls')
async def rgscan_urls(request: Request):
    d = _rgs(conn())
    return JSONResponse({'urls': [rgs.search_url(k) for k in d['kws']][:rgs.MAX_KWS], 'auto_min': int(d.get('auto_min') or 0)})


@app.get('/api/rgscan/stamp')
async def rgscan_stamp(request: Request):
    return JSONResponse({'stamp': _rgs(conn()).get('at', '')})


@app.post('/api/rgscan/capture')
async def rgscan_capture(request: Request):
    """크롬 확장 전용: 쿠팡 검색 결과 화면의 상품 카드(이름·가격·리뷰 수·로켓 표시)."""
    if not EXT_ORIGIN.match(request.headers.get('origin', '')):
        return JSONResponse({'ok': False, 'message': '확장 프로그램에서만 보낼 수 있어요.'}, status_code=403)
    try:
        d = await request.json()
    except ValueError:
        return JSONResponse({'ok': False}, status_code=400)
    kw = rgs.kw_of(str(d.get('url') or ''))
    items = rgs.clean_items(d.get('items') if isinstance(d.get('items'), list) else [])
    if not kw or len(items) < 3:
        return JSONResponse({'ok': False, 'message': '검색 결과 상품을 못 읽었어요 (화면이 다 열린 뒤 다시).'})
    c = conn()
    st = _rgs(c)
    if kw not in st['kws']:
        st['kws'] = ([kw] + st['kws'])[:rgs.MAX_KWS]
    sm = rgs.summarize(items)
    st['res'][kw] = {'sum': sm, 'at': db.now()}
    st['at'] = db.now()
    db.set_setting(c, 'rgscan_v100', st)
    return JSONResponse({'ok': True, 'n': sm['n'], 'message': f"'{kw}' 상품 {sm['n']}개 · 로켓 {sm['rocket_share']}% · 로켓 없는 상품 {sm['cnt']['로켓 없음']}개"})


@app.post('/rgscan/settings')
async def rgscan_settings(request: Request):
    f = await request.form()
    c = conn()
    st = _rgs(c)
    kws = [k.strip()[:40] for k in re.split(r'[,\n]', str(f.get('kws') or '')) if k.strip()]
    st['kws'] = list(dict.fromkeys(kws))[:rgs.MAX_KWS]
    try:
        m = int(f.get('auto_min') or 0)
    except ValueError:
        m = 0
    st['auto_min'] = m if m in (0, 60, 180, 360, 720) else 0
    st['res'] = {k: v for k, v in st['res'].items() if k in st['kws']}
    db.set_setting(c, 'rgscan_v100', st)
    to = str(f.get('back') or '/rocket#rgscan')
    return back(to if to.startswith('/') else '/rocket', f"찾을 키워드 {len(st['kws'])}개 저장" + (f" · {st['auto_min']}분마다 자동 (크롬이 켜져 있을 때)" if st['auto_min'] else ''))


# ═══════════════════════════════════════════════ ⚙️ 설정 (v100) — API 키 · 기준값 · 저장 위치를 한 화면에
@app.get('/settings')
async def settings_page(request: Request):
    import conn as service_catalog
    import keystore
    c = conn()
    services = []
    for sid, item in service_catalog.SERVICES.items():
        if not item.get('keys'):
            continue
        saved = [bool(keystore.get(item['service'], k)) for k in item['keys']]
        services.append({'id': sid, 'name': item['이름'], 'purpose': item['용도'], 'keys': item['keys'], 'labels': item.get('labels') or item['keys'],
                         'saved': saved, 'ready': all(saved), 'how': item.get('발급', '')})
    rkd = _rk(c)
    return page('settings_ws.html', ws_on='/settings', services=services, store=keystore.store_kind(), rg=rkd, scan=_rgs(c), om=open_mode(),
                db_path=str(DB_PATH), base=str(BASE), msg=request.query_params.get('msg', ''))


@app.post('/settings/key-save')
async def settings_key_save(request: Request):
    import conn as service_catalog
    import keystore
    f = await request.form()
    sid = str(f.get('sid') or '')
    item = service_catalog.SERVICES.get(sid)
    if not item or not item.get('keys'):
        return back('/settings', '지원하지 않는 서비스예요.')
    vals = {k: str(f.get(k) or '').strip() for k in item['keys']}
    try:
        names = keystore.save_checked(item['service'], vals)
    except ValueError as e:
        return back(f'/settings#k-{sid}', str(e))
    except Exception as e:  # noqa: BLE001
        db.log(conn(), 'ERROR', 'keys', f"{item['이름']} 키 저장 실패: {type(e).__name__}")
        return back(f'/settings#k-{sid}', f'❌ 저장 실패: {str(e)[:140]} → 아래 [🧪 저장 시험]을 눌러 원인을 확인해 주세요.')
    db.log(conn(), 'INFO', 'keys', f"{item['이름']} 키 {len(names)}칸 저장·확인 (값은 기록 안 함)")
    return back(f'/settings#k-{sid}', f"✅ {item['이름']} 키 {len(names)}칸을 저장하고 다시 읽어서 확인했어요. 프로그램을 껐다 켜도 남아 있어요.")


@app.post('/settings/key-delete')
async def settings_key_delete(request: Request):
    import conn as service_catalog
    import keystore
    f = await request.form()
    item = service_catalog.SERVICES.get(str(f.get('sid') or ''))
    if not item or not item.get('keys'):
        return back('/settings', '지원하지 않는 서비스예요.')
    keystore.delete(item['service'], item['keys'])
    return back('/settings', f"{item['이름']} 키를 지웠어요.")


@app.post('/settings/key-test')
async def settings_key_test(request: Request):
    """🧪 저장 시험: 시험용 값을 저장 → 다시 읽기 → 지우기. 실제 키는 건드리지 않음."""
    import keystore
    import secrets as _sec
    val = 'test-' + _sec.token_hex(4)
    try:
        keystore.save_checked('shop-selftest', {'PING': val})
        keystore.delete('shop-selftest', ['PING'])
    except Exception as e:  # noqa: BLE001
        return back('/settings#keytest', f'❌ 저장 시험 실패: {str(e)[:160]} · 저장 방식: {keystore.store_kind()} → 설치 파일(install_windows.bat)을 다시 실행하면 필요한 부품이 깔려요.')
    return back('/settings#keytest', f'✅ 저장 시험 통과 · 저장 방식: {keystore.store_kind()}')


@app.get('/settings/backup.db')
async def settings_backup(request: Request):
    """상품·설정 DB 백업 받기 (API 키는 DB에 없음)."""
    import sqlite3
    import tempfile
    tmp = Path(tempfile.mkdtemp()) / 'backup.sqlite3'
    src = sqlite3.connect(str(DB_PATH))
    dst = sqlite3.connect(str(tmp))
    src.backup(dst)
    dst.close()
    src.close()
    return _Resp(tmp.read_bytes(), media_type='application/octet-stream',
                 headers={'Content-Disposition': f'attachment; filename="shop2_backup_{date_str()}.sqlite3"'})


# ═══════════════════════════════════════════════ 🛍 마켓 상황판 (v101) — 스마트스토어 · 11번가 · G마켓 · 옥션
from . import marketboard as mb  # noqa: E402


def _mb_naver_creds():
    import keystore
    a, b = keystore.get('shop-smartstore', 'NAVER_COMMERCE_CLIENT_ID'), keystore.get('shop-smartstore', 'NAVER_COMMERCE_CLIENT_SECRET')
    if a and b:
        return (a, b)
    try:
        return mk.creds('naver')          # 🛍 다른 쇼핑몰(v59)에 넣어 둔 키
    except Exception:  # noqa: BLE001
        return None


def _mb_st11_key():
    import keystore
    k = keystore.get('shop-11st', 'ST11_API_KEY')
    return k or None


MB = {'naver': _mb_naver_creds, 'st11': _mb_st11_key, 'session': None, 'hasher': None}


def _mbs(c):
    d = db.get_setting(c, 'mboard_v101', {}) or {}
    for k in ('orders', 'at', 'err', 'products'):
        d.setdefault(k, {})
    d.setdefault('cfg', {'hours': 24, 'auto': 5, 'st11_path': mb.ST11_ORDERS})
    return d


def _mb_all(d):
    out = []
    for m, rows in d['orders'].items():
        out += rows
    out.sort(key=lambda o: o.get('ordered_at') or '', reverse=True)
    return out


def _mb_sync(c, m):
    d = _mbs(c)
    try:
        if m == 'naver':
            rows = mb.naver_orders(MB['naver'](), int(d['cfg'].get('hours') or 24), MB['session'], MB['hasher'])
        elif m == 'st11':
            rows = mb.st11_orders(MB['st11'](), int(d['cfg'].get('hours') or 24), MB['session'], path=d['cfg'].get('st11_path') or mb.ST11_ORDERS)
        else:
            raise mb.MarketError('G마켓·옥션은 ESM+ 주문 엑셀을 올려 주세요.')
    except (mb.MarketError, requests.RequestException) as e:
        d['err'][m] = f'{db.now()} · {str(e)[:180]}'
        db.set_setting(c, 'mboard_v101', d)
        return False, str(e)
    d['orders'][m] = rows
    d['at'][m] = db.now()
    d['err'].pop(m, None)
    db.set_setting(c, 'mboard_v101', d)
    return True, f"{mb.MARKETS[m]['이름']} 주문 {len(rows)}건 불러옴"


@app.get('/mboard')
async def mboard_page(request: Request):
    c = conn()
    d = _mbs(c)
    m = request.query_params.get('m', '')
    tab = request.query_params.get('tab', 'orders')
    grp = request.query_params.get('g', '')
    if m and m not in mb.MARKETS:
        m = ''
    orders = d['orders'].get(m, []) if m else _mb_all(d)
    cards = []
    for k, info in mb.MARKETS.items():
        rows = d['orders'].get(k, [])
        has = bool(MB['naver']()) if k == 'naver' else (bool(MB['st11']()) if k == 'st11' else True)
        cards.append(dict(info, key=k, sum=mb.summary(rows), at=d['at'].get(k, ''), err=d['err'].get(k, ''), has=has,
                          regs=sum(1 for p in db.all_products(c) if k in (p.get('market_ids') or {}) or (k in ('gmarket', 'auction') and 'esm' in (p.get('market_ids') or {})))))
    total = mb.summary(orders)
    shown = [o for o in orders if not grp or o['group'] == grp]
    prods, ptotal = (d['products'].get(m) or {}).get('rows', []), (d['products'].get(m) or {}).get('total', 0)
    mine = [p for p in db.all_products(c) if m and (m in (p.get('market_ids') or {}) or (m in ('gmarket', 'auction') and 'esm' in (p.get('market_ids') or {})))]
    return page('mboard.html', ws_on='/mboard', m=m, info=mb.MARKETS.get(m), tab=tab, grp=grp, cards=cards, total=total, orders=shown[:500],
                groups=mb.GROUPS, couriers=mb.COURIERS, cfg=d['cfg'], prods=prods, ptotal=ptotal, pat=(d['products'].get(m) or {}).get('at', ''),
                mine=mine, stamp=max(list(d['at'].values()) or ['']), msg=request.query_params.get('msg', ''))


@app.post('/mboard/sync')
async def mboard_sync(request: Request):
    f = await request.form()
    c = conn()
    m = str(f.get('m') or '')
    targets = [m] if m in ('naver', 'st11') else [k for k in ('naver', 'st11') if (MB['naver']() if k == 'naver' else MB['st11']())]
    if not targets:
        return back('/mboard' + (f'?m={m}' if m else ''), '불러올 수 있는 마켓이 없어요 → ⚙️ 설정에서 스마트스토어·11번가 키를 넣어 주세요. (G마켓·옥션은 엑셀 올리기)')
    msgs = []
    for k in targets:
        ok, msg = _mb_sync(c, k)
        msgs.append(('✅ ' if ok else '❌ ') + (msg if ok else f"{mb.MARKETS[k]['이름']}: {msg}"))
    if f.get('ajax'):
        return JSONResponse({'ok': True, 'messages': msgs})
    return back('/mboard' + (f'?m={m}' if m else ''), ' · '.join(msgs))


@app.post('/mboard/upload')
async def mboard_upload(request: Request):
    f = await request.form()
    up = f.get('file')
    m = str(f.get('m') or 'gmarket')
    if not up or not getattr(up, 'filename', ''):
        return back(f'/mboard?m={m}', '엑셀 파일을 골라 주세요.')
    data = await up.read()
    if len(data) > 15_000_000:
        return back(f'/mboard?m={m}', '파일이 너무 커요 (15MB까지).')
    try:
        rows = mb.esm_import(up.filename, data, m if m in ('gmarket', 'auction') else 'gmarket')
    except mb.MarketError as e:
        return back(f'/mboard?m={m}', f'❌ {e}')
    except Exception as e:  # noqa: BLE001
        return back(f'/mboard?m={m}', f'❌ 파일을 읽지 못했어요: {type(e).__name__}')
    c = conn()
    d = _mbs(c)
    n = {}
    for k in ('gmarket', 'auction'):
        new = [r for r in rows if r['market'] == k]
        if not new:
            continue
        old = {(o['order_no'], o['item_no']): o for o in d['orders'].get(k, [])}
        for r in new:
            old[(r['order_no'], r['item_no'])] = r
        d['orders'][k] = list(old.values())[-2000:]
        d['at'][k] = db.now()
        n[k] = len(new)
    db.set_setting(c, 'mboard_v101', d)
    return back(f'/mboard?m={m}', '✅ ' + ' · '.join(f"{mb.MARKETS[k]['이름']} {v}건" for k, v in n.items()) + ' 반영 (고객 이름·주소·전화는 저장 안 함)')


@app.post('/mboard/naver/confirm')
async def mboard_naver_confirm(request: Request):
    f = await request.form()
    ids = [x for x in (f.getlist('item') if hasattr(f, 'getlist') else []) if re.fullmatch(r'\d{6,30}', x or '')]
    if not ids:
        return back('/mboard?m=naver', '발주확인할 주문을 체크해 주세요.')
    c = conn()
    try:
        mb.naver_confirm(MB['naver'](), ids, MB['session'], MB['hasher'])
    except (mb.MarketError, requests.RequestException) as e:
        return back('/mboard?m=naver', f'❌ 발주확인 실패: {e}')
    db.log(c, 'INFO', 'mboard', f'스마트스토어 발주확인 {len(ids)}건')
    _mb_sync(c, 'naver')
    return back('/mboard?m=naver', f'✅ 발주확인 {len(ids)}건 (스마트스토어에 반영)')


@app.post('/mboard/naver/dispatch')
async def mboard_naver_dispatch(request: Request):
    f = await request.form()
    rows = []
    for k in (f.getlist('item') if hasattr(f, 'getlist') else []):
        tr = re.sub(r'[^0-9A-Za-z-]', '', str(f.get(f'trk_{k}') or ''))[:30]
        if re.fullmatch(r'\d{6,30}', k or '') and tr:
            rows.append({'item_no': k, 'courier': str(f.get(f'cour_{k}') or 'CJGLS'), 'tracking': tr})
    if not rows:
        return back('/mboard?m=naver', '발송할 주문을 체크하고 송장번호를 넣어 주세요.')
    if any(r['courier'] not in dict(mb.COURIERS) for r in rows):
        return back('/mboard?m=naver', '택배사를 골라 주세요.')
    c = conn()
    try:
        mb.naver_dispatch(MB['naver'](), rows, MB['session'], MB['hasher'])
    except (mb.MarketError, requests.RequestException) as e:
        return back('/mboard?m=naver', f'❌ 발송처리 실패: {e}')
    db.log(c, 'INFO', 'mboard', f'스마트스토어 발송처리 {len(rows)}건')
    _mb_sync(c, 'naver')
    return back('/mboard?m=naver', f'✅ 발송처리 {len(rows)}건 (송장 등록)')


@app.post('/mboard/products')
async def mboard_products(request: Request):
    f = await request.form()
    c = conn()
    d = _mbs(c)
    try:
        rows, total = mb.naver_products(MB['naver'](), 1, 100, MB['session'], MB['hasher'])
    except (mb.MarketError, requests.RequestException) as e:
        return back('/mboard?m=naver&tab=products', f'❌ 상품 목록 실패: {e}')
    d['products']['naver'] = {'rows': rows, 'total': total, 'at': db.now()}
    db.set_setting(c, 'mboard_v101', d)
    return back('/mboard?m=naver&tab=products', f'✅ 스마트스토어 상품 {len(rows)}개 (전체 {total}개)')


@app.get('/mboard/product')
async def mboard_product(request: Request):
    no = re.sub(r'\D', '', request.query_params.get('no', ''))
    try:
        det = mb.naver_product_detail(MB['naver'](), no, MB['session'], MB['hasher'])
        err = ''
    except (mb.MarketError, requests.RequestException) as e:
        det, err = None, str(e)
    return page('mboard_product.html', ws_on='/mboard', det=det, err=err, no=no, msg='')


@app.post('/mboard/settings')
async def mboard_settings(request: Request):
    f = await request.form()
    c = conn()
    d = _mbs(c)
    try:
        d['cfg']['hours'] = max(1, min(24, int(f.get('hours') or 24)))
        d['cfg']['auto'] = int(f.get('auto') or 0) if int(f.get('auto') or 0) in (0, 3, 5, 10, 30) else 5
    except ValueError:
        return back('/mboard', '숫자로 넣어 주세요.')
    p = str(f.get('st11_path') or '').strip()
    if p:
        if not (p.startswith('https://api.11st.co.kr/') and '{start}' in p and '{end}' in p):
            return back('/mboard?tab=settings', '11번가 주소는 https://api.11st.co.kr/ 로 시작하고 {start}·{end}가 있어야 해요.')
        d['cfg']['st11_path'] = p
    db.set_setting(c, 'mboard_v101', d)
    return back('/mboard', '마켓 상황판 설정을 저장했어요.')


@app.get('/api/mboard/stamp')
async def mboard_stamp(request: Request):
    d = _mbs(conn())
    return JSONResponse({'stamp': max(list(d['at'].values()) or ['']), 'auto': int(d['cfg'].get('auto') or 0)})


# ═══════════════════════════════════════════════ 💰 자금 관리 (v102) — 매입비 · 순이익 · 정산 · 생활비
# 계산·기록만 해요. 정산금 자동 조회/자동 인출 없음 → 인출은 판매자센터에서 사장님이 직접.
from . import money as mn  # noqa: E402


def _mn(c):
    d = db.get_setting(c, 'money_v102', {}) or {}
    s = dict(mn.DEFAULTS)
    s.update(d.get('s') or {})
    d['s'] = s
    d.setdefault('calc', dict(mn.CALC_DEFAULTS))
    d.setdefault('saved', [])
    d.setdefault('ledger', {})
    d.setdefault('next_buy', None)
    d.setdefault('alert', 100000)
    d.setdefault('fast_ok', [])
    return d


def _mn_reorder(c, unit):
    rows = [r for r in _rk_rows(_rk(c)) if r['ro']['재주문']]
    qty = sum(int(r['ro']['추천 수량'] or 0) for r in rows)
    return {'rows': rows, 'qty': qty, 'est': int(qty * unit)}


def _mn_view(c):
    d = _mn(c)
    r = mn.calc(d['calc'])
    ro = _mn_reorder(c, r['개당 원가(도착까지)'])
    next_buy = ro['est'] if d['next_buy'] is None else int(d['next_buy'])
    ledger = [dict(v, lid=k) for k, v in d['ledger'].items()]
    ledger.sort(key=lambda x: (x.get('date') or '9999', x['lid']), reverse=True)
    w = mn.withdrawable(ledger, d['s'], next_buy)
    today = time.strftime('%Y-%m-%d')
    due = [x for x in ledger if x['state'] in mn.STATES[:2] and x.get('date') and x['date'] <= today]
    fast = [x for x in ledger if x['state'] == mn.STATES[0] and x['kind'] == mn.KINDS[0] and x['market'] in d['fast_ok']]
    s = d['s']
    goal = {'min': s['month_min'] * s['target_profit'], 'max': s['month_max'] * s['target_profit'],
            'per_ok': r['개당 순이익'] >= s['target_profit'],
            'need_qty_min': -(-s['month_min'] * s['target_profit'] // r['개당 순이익']) if r['개당 순이익'] > 0 else None}
    return {'d': d, 'r': r, 'fc': mn.fund_check(r, s), 'ro': ro, 'next_buy': next_buy, 'ledger': ledger, 'w': w, 'due': due,
            'fast': fast, 'goal': goal, 'today': today}


@app.get('/version')
async def version_page(request: Request):
    return JSONResponse({'version': APP_VERSION, 'tabs': ['/today', '/rocket', '/mboard', '/money', '/plan', '/settings']})


@app.get('/money')
async def money_page(request: Request):
    v = _mn_view(conn())
    return page('money.html', ws_on='/money', settle=mn.SETTLE, kinds=mn.KINDS, states=mn.STATES, markets=mn.MARKETS,
                msg=request.query_params.get('msg', ''), **v)


@app.post('/money/settings')
async def money_settings(request: Request):
    f = await request.form()
    c = conn()
    d = _mn(c)
    for k, dv in mn.DEFAULTS.items():
        if k in f:
            d['s'][k] = mn.num(f.get(k), dv, hi=100 if k.endswith('pct') else 10**10)
    if 'alert' in f:
        d['alert'] = mn.num(f.get('alert'), 100000)
    if 'next_buy' in f:
        nb = str(f.get('next_buy') or '').strip()
        d['next_buy'] = None if nb == '' else mn.num(nb)
    if f.get('fast_form'):
        d['fast_ok'] = [m for m in mn.MARKETS if f.get('fast_' + m)]
    db.set_setting(c, 'money_v102', d)
    return back('/money' + str(f.get('anchor') or '#set'), '저장했어요.')


@app.post('/money/calc')
async def money_calc(request: Request):
    f = await request.form()
    c = conn()
    d = _mn(c)
    d['calc'] = {k: mn.num(f.get(k), v, as_float=k.endswith('pct'), hi=100 if k.endswith('pct') else 10**10) for k, v in mn.CALC_DEFAULTS.items()}
    msg = '계산했어요.'
    if f.get('act') == 'save':
        r = mn.calc(d['calc'])
        d['saved'].insert(0, {'name': str(f.get('name') or '').strip()[:60] or f"계산 {len(d['saved']) + 1}", 'at': db.now(), 'in': d['calc'],
                              'out': {k: v for k, v in r.items() if k != 'in'}})
        d['saved'] = d['saved'][:200]
        msg = '계산 결과를 저장했어요.'
    db.set_setting(c, 'money_v102', d)
    return back('/money#calc', msg)


@app.post('/money/calc-delete')
async def money_calc_delete(request: Request):
    f = await request.form()
    c = conn()
    d = _mn(c)
    i = mn.num(f.get('i'), -1, lo=-1)
    if 0 <= i < len(d['saved']):
        act = f.get('act')
        if act == 'load':
            d['calc'] = dict(d['saved'][i]['in'])
            db.set_setting(c, 'money_v102', d)
            return back('/money#calc', '저장한 계산을 불러왔어요.')
        d['saved'].pop(i)
        db.set_setting(c, 'money_v102', d)
        return back('/money#saved', '지웠어요.')
    return back('/money#saved', '찾을 수 없어요.')


@app.post('/money/ledger')
async def money_ledger(request: Request):
    f = await request.form()
    c = conn()
    d = _mn(c)
    lid = str(f.get('lid') or '')
    act = f.get('act') or 'save'
    if act == 'delete':
        d['ledger'].pop(lid, None)
        msg = '지웠어요.'
    else:
        e = mn.clean_entry(f)
        if not e['amount'] and not e['withdrawn']:
            return back('/money#ledger', '금액을 넣어 주세요.')
        if lid not in d['ledger']:
            lid = f"m{int(time.time() * 1000) % 10**10}{len(d['ledger'])}"
        d['ledger'][lid] = dict(e, updated=db.now())
        msg = '장부에 기록했어요.'
    db.set_setting(c, 'money_v102', d)
    return back('/money#ledger', msg)


@app.get('/money/export.csv')
async def money_export(request: Request):
    c = conn()
    v = _mn_view(c)
    buf = _io.StringIO()
    w = _csv.writer(buf)
    what = request.query_params.get('what', 'ledger')
    if what == 'calcs':
        keys = [k for k in v['r'] if k != 'in']
        w.writerow(['이름', '저장', '매입가', '수량', '대행수수료%', '국제배송/개', '관세/개', '판매가', '마켓수수료%', '로켓그로스/개', '광고/개', '빠른정산%'] + keys)
        for s in v['d']['saved']:
            i = s['in']
            w.writerow([s['name'], s['at'], i['unit_cost'], i['qty'], i['agent_pct'], i['intl'], i['duty'], i['price'], i['fee_pct'], i['rg_fee'], i['ad'], i['fast_pct']]
                       + [s['out'].get(k) for k in keys])
        name = 'calcs'
    else:
        w.writerow(['날짜', '마켓', '종류', '상태', '정산금', '수수료', '생활비로 꺼낸 돈', '메모', '수정'])
        for x in v['ledger']:
            w.writerow([x.get('date'), x['market'], x['kind'], x['state'], x['amount'], x['fee'], x['withdrawn'], x.get('memo'), x.get('updated')])
        w.writerow([])
        for k, val in v['w'].items():
            w.writerow([k, val])
        name = 'ledger'
    return _Resp(('﻿' + buf.getvalue()).encode('utf-8'), media_type='text/csv; charset=utf-8',
                 headers={'Content-Disposition': f'attachment; filename="money_{name}_{date_str()}.csv"'})


def _cv_choice(c, pid):
    d = _cv(c)
    if not d['sets']:
        return {'canva_sets': [], 'canva_cur': ''}
    dn = d['sets'][d['default']]['name'] if d['default'] in d['sets'] else '없음'
    opts = [('default', f'기본 세트 따르기 ({dn})')] + [(k, v['name']) for k, v in d['sets'].items()] + [('none', '안 씀')]
    return {'canva_sets': opts, 'canva_cur': d['pick'].get(str(pid), 'default')}


# ═══════════════════════════════════════════════ 🎨 캔바 꾸밈 조각 (v107) — 캔바 무료로 만든 고정 디자인 → 상세페이지에 자동으로
def _cv(c):
    d = db.get_setting(c, 'canva_v107', None) or cv.empty()
    for k, v in cv.empty().items():
        d.setdefault(k, v)
    return d


@app.get('/canva')
async def canva_page(request: Request):
    c = conn()
    d = _cv(c)
    prods = db.all_products(c)
    return page('canva.html', ws_on='/canva', d=d, slots=cv.SLOTS, count=cv.count, prods=prods, set_for=cv.set_for,
                tpl=tm.clean(db.get_setting(c, 'tpl_v108', {}) or {}), tpl_fonts=tm.FONTS, tpl_ids=TPL_IDS, tpl_names=TPL_NAMES, tpl_desc=TPL_DESC,
                msg=request.query_params.get('msg', ''))


@app.post('/canva/set')
async def canva_set(request: Request):
    f = await request.form()
    c = conn()
    d = _cv(c)
    act = f.get('act') or 'new'
    sid = str(f.get('sid') or '')
    if act == 'new':
        name = cv.clean_name(f.get('name')) or f"조각 세트 {len(d['sets']) + 1}"
        sid = cv.new_id(d['sets'])
        d['sets'][sid] = {'name': name, 'slots': {k: [] for k in cv.SLOT_KEYS}}
        if not d['default']:
            d['default'] = sid
        msg = f"'{name}' 세트를 만들었어요. 칸마다 캔바 이미지를 올리세요."
    elif sid not in d['sets']:
        return back('/canva', '세트를 찾을 수 없어요.')
    elif act == 'rename':
        d['sets'][sid]['name'] = cv.clean_name(f.get('name')) or d['sets'][sid]['name']
        msg = '이름을 바꿨어요.'
    elif act == 'default':
        d['default'] = sid
        msg = f"'{d['sets'][sid]['name']}'을 기본 세트로 정했어요. 다음 [🛠 자동 제작]부터 들어가요."
    elif act == 'delete':
        for k in cv.SLOT_KEYS:
            for x in d['sets'][sid]['slots'].get(k, []):
                try:
                    (MEDIA / x['file']).unlink()
                except OSError:
                    pass
        name = d['sets'].pop(sid)['name']
        if d['default'] == sid:
            d['default'] = next(iter(d['sets']), '')
        d['pick'] = {k: v for k, v in d['pick'].items() if v != sid}
        msg = f"'{name}' 세트를 지웠어요."
    else:
        return back('/canva', '알 수 없는 동작이에요.')
    db.set_setting(c, 'canva_v107', d)
    return back(f'/canva#{sid}' if sid in d['sets'] else '/canva', msg)


@app.post('/canva/upload')
async def canva_upload(request: Request):
    f = await request.form()
    c = conn()
    d = _cv(c)
    sid, slot = str(f.get('sid') or ''), str(f.get('slot') or '')
    if sid not in d['sets'] or slot not in cv.SLOT_KEYS:
        return back('/canva', '세트나 칸을 찾을 수 없어요.')
    lst = d['sets'][sid]['slots'].setdefault(slot, [])
    ok, bad = 0, []
    for up in f.getlist('files') if hasattr(f, 'getlist') else [f.get('files')]:
        if not up or not getattr(up, 'filename', ''):
            continue
        if len(lst) >= cv.MAX_PER_SLOT:
            bad.append(f'{up.filename}: 한 칸에 {cv.MAX_PER_SLOT}장까지')
            continue
        try:
            name, h = cv.save_piece(MEDIA, await up.read(), up.filename)
        except ValueError as e:
            bad.append(f'{up.filename}: {e}')
            continue
        lst.append({'file': name, 'h': h, 'src': cv.clean_name(up.filename, 80)})
        ok += 1
    db.set_setting(c, 'canva_v107', d)
    msg = f'{ok}장 올렸어요 (가로 860px로 맞춤).' if ok else '올린 이미지가 없어요.'
    if bad:
        msg += ' 못 올린 것: ' + ' · '.join(bad[:4])
    return back(f'/canva#{sid}', msg)


@app.post('/canva/piece')
async def canva_piece(request: Request):
    f = await request.form()
    c = conn()
    d = _cv(c)
    sid, slot = str(f.get('sid') or ''), str(f.get('slot') or '')
    try:
        i = int(f.get('i'))
    except (TypeError, ValueError):
        i = -1
    lst = ((d['sets'].get(sid) or {}).get('slots') or {}).get(slot)
    if lst is None or not 0 <= i < len(lst):
        return back('/canva', '조각을 찾을 수 없어요.')
    act = f.get('act')
    if act == 'up' and i > 0:
        lst[i - 1], lst[i] = lst[i], lst[i - 1]
    elif act == 'down' and i < len(lst) - 1:
        lst[i + 1], lst[i] = lst[i], lst[i + 1]
    elif act == 'delete':
        x = lst.pop(i)
        try:
            (MEDIA / x['file']).unlink()
        except OSError:
            pass
    db.set_setting(c, 'canva_v107', d)
    return back(f'/canva#{sid}', '바꿨어요.')


@app.post('/canva/pick')
async def canva_pick(request: Request):
    """상품별로 쓸 세트 (기본 / 다른 세트 / 안 씀)."""
    f = await request.form()
    c = conn()
    d = _cv(c)
    ids = _ids(f) or ([int(f.get('pid'))] if str(f.get('pid') or '').isdigit() else [])
    v = str(f.get('set') or '')
    for pid in ids:
        if v in ('', 'default'):
            d['pick'].pop(str(pid), None)
        elif v == 'none' or v in d['sets']:
            d['pick'][str(pid)] = v
    db.set_setting(c, 'canva_v107', d)
    to = str(f.get('back') or '/canva')
    to = to if to.startswith('/') and not to.startswith('//') else '/canva'
    return back(to, f'{len(ids)}개 상품의 캔바 세트를 바꿨어요. [🛠 자동 제작]을 다시 누르면 반영돼요.')


@app.get('/canva/preview')
async def canva_preview(request: Request):
    """세트 미리보기: 첫 상품(없으면 예시)으로 상세페이지를 그려 봐요."""
    from . import detail
    c = conn()
    d = _cv(c)
    sid = request.query_params.get('sid', '')
    if sid not in d['sets']:
        return HTMLResponse('<p>세트를 찾을 수 없어요.</p>', status_code=404)
    prods = db.all_products(c)
    pid = request.query_params.get('pid', '')
    p = next((x for x in prods if str(x['id']) == pid), None) or (prods[0] if prods else
        {'id': 0, 'keyword': '예시 상품', 'coupang_name': '예시 상품 (미리보기)', 'category': '요가복', 'features': '부드러운 촉감\n신축성 좋아요\n데일리로 편해요',
         'options': '색상=블랙,그레이; 사이즈=S,M,L', 'size_table': '사이즈,허리,엉덩이\nS,62,86\nM,66,90\nL,70,94', 'material': '나일론 75% 스판 25%'})
    dd = dict(d, pick={}, default=sid)
    html = detail.render(dict(p, _canva=cv.pieces_for(dd, MEDIA, p.get('id', 0))), core.notice_lines(db.get_setting(c, 'notice', None)))
    return HTMLResponse('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=860"><title>캔바 세트 미리보기</title></head>'
                        '<body style="margin:0;background:#eef1f5"><div style="max-width:860px;margin:0 auto;background:#fff">' + html + '</div></body></html>')


# ═══════════════════════════════════════════════ 🧩 미니멀 베이지 템플릿 (v108) — 사진 자동 배치 · 글꼴 · 강조색 · 사진 순서
TPL_IDS = ['minimal'] + list(tcv.INFO)
TPL_NAMES = {'minimal': '미니멀 베이지', **{k: v['이름'] for k, v in tcv.INFO.items()}}
TPL_DESC = {'minimal': '표지 → 소개(둥근 사진) → 포인트 카드 3장 → 마무리 사진 → 사이즈 → 정보 → 세탁 안내', **{k: v['desc'] for k, v in tcv.INFO.items()}}


def _tpl_for(c, pid):
    g = tm.clean(db.get_setting(c, 'tpl_v108', {}) or {})
    mine = (db.get_setting(c, 'tpl_pick', {}) or {}).get(str(pid)) or {}
    for k in ('font_title', 'font_body'):
        if mine.get(k) in tm.FONTS:
            g[k] = mine[k]
    pick = {k: v for k, v in mine.items() if k in dict(tm.PHOTO_SLOTS) and isinstance(v, int)}
    return {'_tpl': g, '_tpl_pick': pick}


@app.post('/tpl/settings')
async def tpl_settings(request: Request):
    f = await request.form()
    c = conn()
    cur = db.get_setting(c, 'tpl_v108', {}) or {}
    cur.update({k: f.get(k) for k in tm.DEFAULTS if k in f})
    if f.get('accent_default'):
        cur['accent'] = ''
    if f.get('cream_default'):
        cur['cream'] = ''
    db.set_setting(c, 'tpl_v108', tm.clean(cur))
    return back('/canva#tpl', '미니멀 베이지 템플릿 설정을 저장했어요. 상품에서 [🛠 자동 제작]을 누르면 반영돼요.')


@app.get('/tpl/preview')
async def tpl_preview(request: Request):
    """저장 안 하고 바로 보기 (검수 없이 그리기만)."""
    from . import detail
    c = conn()
    prods = db.all_products(c)
    pid = request.query_params.get('pid', '')
    p = next((x for x in prods if str(x['id']) == pid), None) or (prods[0] if prods else None)
    if not p:
        p = {'id': 0, 'keyword': '예시 상품', 'coupang_name': '예시 요가복 세트 부드러운 촉감', 'category': '요가복', 'features': '부드러운 촉감\n신축성 좋아요\n데일리로 편해요',
             'options': '색상=블랙,그레이; 사이즈=S,M,L', 'size_table': '사이즈,허리,엉덩이\nS,62,86\nM,66,90\nL,70,94', 'material': '나일론 75% 스판 25%', 'images': []}
    q = dict(p, _canva=cv.pieces_for(_cv(c), MEDIA, p.get('id', 0)), **_tpl_for(c, p.get('id', 0)))
    tid = request.query_params.get('tid', 'minimal')
    tid = tid if tid in TPL_IDS else 'minimal'
    html = detail.render(q, core.notice_lines(db.get_setting(c, 'notice', None)), theme=tid, copy=p.get('copy_json') or {})
    return HTMLResponse('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=860"><title>템플릿 미리보기</title></head>'
                        '<body style="margin:0;background:#eef1f5"><div style="max-width:860px;margin:0 auto;background:#fff">' + html + '</div></body></html>')


@app.post('/product/{pid}/tpl')
async def product_tpl(request: Request):
    """상품별: 사진 칸마다 몇 번째 사진을 쓸지 · 글꼴 바꾸기 → (선택) 미니멀 디자인만 다시 만들기."""
    f = await request.form()
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    if not p:
        return back('/', '상품을 찾을 수 없어요.')
    allp = db.get_setting(c, 'tpl_pick', {}) or {}
    mine = {}
    n = len(p.get('images') or [])
    for slot, _ in tm.PHOTO_SLOTS:
        v = str(f.get('ph_' + slot) or '')
        if v == 'none':
            mine[slot] = -1
        elif v.isdigit() and int(v) < n:
            mine[slot] = int(v)
    for k in ('font_title', 'font_body'):
        if f.get(k) in tm.FONTS:
            mine[k] = f.get(k)
    allp[str(pid)] = mine
    db.set_setting(c, 'tpl_pick', allp)
    if f.get('act') != 'build':
        return back(f'/product/{pid}#tpl', '사진 순서·글꼴을 저장했어요. [👀 바로 보기]로 확인하세요.')
    from . import detail
    tid = f.get('tid') if f.get('tid') in TPL_IDS else 'minimal'
    q = dict(p, _canva=cv.pieces_for(_cv(c), MEDIA, pid), **_tpl_for(c, pid))
    copy = p.get('copy_json') or {}
    out = core.build(q, costs(c), db.get_setting(c, 'notice', None), CHROME['path'], copy, [tid], tid)
    variants = dict(p.get('detail_variants') or {})
    variants.update(out['detail_variants'])
    upd = {'detail_variants': variants}
    if out['detail_status'] == '완성' or not p.get('detail_html'):
        upd.update({'theme': tid, 'detail_html': out['detail_html'], 'detail_status': out['detail_status'],
                    'detail_report': dict(out['detail_report'], copy=(p.get('detail_report') or {}).get('copy', ''))})
    db.update(c, pid, upd)
    db.log(c, 'INFO', 'build', f"{TPL_NAMES[tid]} 다시 만들기: {out['detail_status']}", p['sku'])
    return back(f'/product/{pid}#tpl', f"🧩 {TPL_NAMES[tid]}: {out['detail_status']}" + (' → 이 디자인을 선택했어요.' if 'theme' in upd else ' (검수 문제로 기존 선택 유지)'))


# ═══════════════════════════════════════════════ 🎥 실물 촬영 → 판매 (v116)
# 상품 사입 → 실물 촬영 → 쿠팡 상세페이지 → 쇼츠 → 상품 구매 유도. 기존 기능은 그대로, 상품 화면 '상세페이지 제작' 부분에 추가.
def _real(c):
    return db.get_setting(c, 'real_v116', {}) or {}


def _real_of(c, pid):
    r = _real(c).get(str(pid)) or {}
    r.setdefault('photos', [])
    r.setdefault('videos', [])
    return r


def _real_save(c, pid, r):
    allr = _real(c)
    allr[str(pid)] = r
    db.set_setting(c, 'real_v116', allr)


def _real_view(c, p):
    r = _real_of(c, p['id'])
    b = _buylist(c).get(str(p['id'])) or {}
    tpl = tm.clean(db.get_setting(c, 'tpl_v108', {}) or {})
    pr = rs.promo(p, tpl.get('brand') or '', r.get('word') or '', r.get('link') or '')
    done = {'buy': bool(b.get('done')), 'shoot': len(r['photos']) >= 3 or bool(r['videos']),
            'detail': p.get('detail_status') == '완성', 'shorts': bool(r.get('shorts')), 'promo': bool(r.get('word') or r.get('link'))}
    return {'real': r, 'real_steps': rs.STEPS, 'real_done': done, 'real_shots': rs.shots_for(p.get('category')), 'real_promo': pr,
            'real_inbuy': bool(b), 'real_used': sum(1 for u in (p.get('images') or []) if rs.is_local(u))}


@app.post('/product/{pid}/real/upload')
async def real_upload(request: Request):
    f = await request.form()
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    if not p:
        return back('/', '상품을 찾을 수 없어요.')
    r = _real_of(c, pid)
    uses = f.getlist('use') if hasattr(f, 'getlist') else [f.get('use')]
    use = '1' in uses or not any(uses)
    ok, errs, newp = 0, [], []
    for u in (f.getlist('files') if hasattr(f, 'getlist') else []):
        if not hasattr(u, 'read') or not getattr(u, 'filename', ''):
            continue
        ext = Path(u.filename).suffix.lower()
        kind = 'video' if ext in rs.VIDEO_EXT else 'photo'
        try:
            rel = rs.save_file(MEDIA, u.filename, await u.read(), kind)
        except ValueError as e:
            errs.append(str(e))
            continue
        (r['videos'] if kind == 'video' else r['photos']).append(rel)
        if kind == 'photo':
            newp.append(rs.local_url(rel))
        ok += 1
    _real_save(c, pid, r)
    if newp and use:
        db.update(c, pid, {'images': rs.merge_images(newp, p.get('images') or [])})
    db.log(c, 'INFO', 'realshot', f'실물 촬영 파일 {ok}개 올림', p['sku'])
    msg = f'📸 {ok}개 올렸어요' + (' · 사진은 상품 사진 맨 앞에 넣었어요 → [🛠 상세 다시 만들기]' if newp and use else '')
    if errs:
        msg += ' · 못 올린 것: ' + ' / '.join(errs[:3])
    return back(f'/product/{pid}#real', msg)


@app.post('/product/{pid}/real/edit')
async def real_edit(request: Request):
    """사진 빼기 · 공급사 사진 빼고 내 사진만 · 검색어/주소 저장."""
    f = await request.form()
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    if not p:
        return back('/', '상품을 찾을 수 없어요.')
    r = _real_of(c, pid)
    act = f.get('act')
    if act == 'delete':
        rel = str(f.get('rel') or '')
        if rel in r['photos'] or rel in r['videos']:
            for k in ('photos', 'videos'):
                r[k] = [x for x in r[k] if x != rel]
            if r.get('shorts_src') == rel:
                r.pop('shorts_src', None)
            try:
                (MEDIA / rel).unlink()
            except OSError:
                pass
            db.update(c, pid, {'images': [u for u in (p.get('images') or []) if u != rs.local_url(rel)]})
            msg = '뺐어요.'
        else:
            msg = '찾을 수 없어요.'
    elif act == 'only_mine':
        mine = [rs.local_url(x) for x in r['photos']]
        if not mine:
            return back(f'/product/{pid}#real', '내가 찍은 사진이 없어요.')
        db.update(c, pid, {'images': mine})
        msg = f'상품 사진을 내가 찍은 사진 {len(mine)}장으로만 바꿨어요 → [🛠 상세 다시 만들기]'
    elif act == 'mine_first':
        db.update(c, pid, {'images': rs.merge_images([rs.local_url(x) for x in r['photos']], p.get('images') or [])})
        msg = '내 사진을 맨 앞으로 넣었어요.'
    elif act == 'promo':
        r['word'] = str(f.get('word') or '').strip()[:40]
        link = str(f.get('link') or '').strip()[:300]
        r['link'] = link if re.match(r'^https://(www\.|link\.)?coupang\.com/', link) else ''
        msg = '구매 안내 문구를 저장했어요.' + (' (주소는 쿠팡 주소만 넣을 수 있어요)' if link and not r['link'] else '')
    else:
        msg = '알 수 없는 동작이에요.'
    _real_save(c, pid, r)
    return back(f'/product/{pid}#real', msg)


@app.post('/product/{pid}/shorts')
async def real_shorts(request: Request):
    """④ 쇼츠: 내가 찍은 영상이 있으면 그걸로, 없으면 내 사진(없으면 상품 사진)으로."""
    f = await request.form()
    c = conn()
    pid = int(request.path_params['pid'])
    p = db.get(c, pid)
    if not p:
        return back('/', '상품을 찾을 수 없어요.')
    r = _real_of(c, pid)
    tpl = tm.clean(db.get_setting(c, 'tpl_v108', {}) or {})
    pr = rs.promo(p, tpl.get('brand') or '', r.get('word') or '', r.get('link') or '')
    name = f"{p['sku']}_shorts.mp4"
    src = str(f.get('src') or '')
    if src in r['videos']:
        title = (p.get('copy_json') or {}).get('headline') or (p.get('coupang_name') or p.get('keyword') or '')[:24]
        res = rs.shorts_from_video(_video_mod.find_ffmpeg(), _video_mod.find_font(), MEDIA / src, MEDIA / name, title[:30], pr['end'],
                                   seconds=int(f.get('sec') or 15) if str(f.get('sec') or '').isdigit() else 15)
    else:
        q = dict(p)
        mine = [rs.local_url(x) for x in r['photos']]
        if mine:
            q['images'] = rs.merge_images(mine, p.get('images') or [])
        res = _video_mod.make_video(q, MEDIA / name, p.get('copy_json') or {})
        if res.get('ok'):
            res['message'] += ' · 사진으로 만든 쇼츠 (끝에 구매 안내는 설명란·고정 댓글로)'
    if res.get('ok'):
        r['shorts'] = name
        r['shorts_src'] = src if src in r['videos'] else 'photos'
        _real_save(c, pid, r)
    db.log(c, 'INFO' if res.get('ok') else 'ERROR', 'shorts', res['message'], p['sku'])
    return back(f'/product/{pid}#real', ('🎬 쇼츠를 만들었어요: ' if res.get('ok') else '쇼츠 실패: ') + res['message'])


# ═══════════════════════════════════════════════ 🤖 AI 작업 (v117) — 채팅으로 시키면 AI가 프로그램 기능 + 크롬(확장)을 직접 조작
from fastapi.responses import StreamingResponse  # noqa: E402
from . import agent as ag, coupang_std as cstd, detail as _dt  # noqa: E402

AGENT_TPLS = ['lavender', 'blacksport', 'warmfamily', 'arch', 'minimal', 'checkpoint', 'nthpoint', 'problem']


def _register(c, prods):
    s = dict(cset(c))
    summ = cpg.register_many(prods, s, CREDS['fn'](), lambda lv, a, m, sku='': db.log(c, lv, a, m, sku),
                             lambda pid, d: db.update(c, pid, d), UPLOAD_LOG)
    if summ.get('sales_stopped'):
        s['sales_stopped'] = True
        db.set_setting(c, 'coupang', s)
    return summ


ag.STORE['path'] = str(Path(os.environ.get('SHOP2_AGENT_CHATS') or (DB_PATH.parent / 'agent_chats.json')))
def _market_register(c, m, prods):
    """AI 작업 [승인] → 스마트스토어·11번가 등록 (/markets/register 와 같은 방식 · 테스트 모드면 검사만)."""
    name = mk.MARKETS[m]['이름']
    stt = _mstate(c, m)
    s = dict(costs(c), **stt['set'])
    ok = bad = 0
    err = ''
    for p in prods:
        if (p.get('market_ids') or {}).get(m):
            continue
        try:
            if not stt['live']:
                miss = (mk.naver_check(mk.naver_payload(p, s, list(p.get('images') or []))) if m == 'naver' else mk.st11_check(mk.st11_xml(p, s)))
                if not p.get('images'):
                    miss.append('사진')
                if miss:
                    raise mk.MarketError('빠진 것: ' + ', '.join(miss))
            else:
                cr = MCREDS['fn'](m)
                r = (mk.naver_register(p, s, cr, MHTTP['session'], MHTTP['hasher'], MHTTP['fetch']) if m == 'naver' else mk.st11_register(p, s, cr, MHTTP['session']))
                ids_ = dict(p.get('market_ids') or {})
                ids_[m] = r['번호']
                db.update(c, p['id'], {'market_ids': ids_})
            ok += 1
            db.log(c, 'INFO', 'markets', f'{name} AI 작업 등록 ' + ('성공' if stt['live'] else '테스트 통과'), p['sku'])
        except (mk.MarketError, requests.RequestException) as e:
            bad += 1
            err = err or f"{p['sku']}: {e}"
            db.log(c, 'ERROR', 'markets', f'{name}: {e}', p['sku'])
    return {'name': name, 'mode': '실제' if stt['live'] else '테스트 (보내지 않음)', 'ok': ok, 'bad': bad, 'err': err[:200]}


ag.HOOKS.update(market_register=_market_register, market_mode=lambda c, m: 'live' if _mstate(c, m)['live'] else 'test', templates=AGENT_TPLS)
ag.HOOKS.update(media=MEDIA, costs=costs, build_one=_build_one, register=_register,
                public_base=lambda c: (db.get_setting(c, 'content', {}) or {}).get('public_base', ''),
                mode=lambda c: cpg.mode_of(cset(c), CREDS['fn']()))


def _local(request):
    """AI 작업은 크롬 조작·내 PC 파일을 다루므로 이 PC에서만 (휴대폰 보기에서는 막음)."""
    if os.environ.get('SHOP_SERVER') == '1':   # v118 인터넷 서버: 비밀번호로 들어온 사람만 여기까지 옴
        return True
    if mob.real_host(request.scope) in ('127.0.0.1', '::1', 'localhost', 'testclient'):
        return True
    # v120: 휴대폰 — 열쇠 주소로 들어온 기기만 여기까지 옴(MobileGate)이라 AI 작업·원격 화면도 쓸 수 있게
    return mob.is_on() or mob.tunnel_on()


@app.get('/agent')
async def agent_page(request: Request):
    c = conn()
    if not _local(request):
        return back('/hub', '🤖 AI 작업은 쇼핑몰 프로그램이 켜진 PC에서만 쓸 수 있어요.')
    prods = db.all_products(c)
    return page('agent.html', ws_on='/agent', st=ag.status(c), s=ag.settings(c), providers=ag.PROVIDERS, prods=prods,
                tpls=[(t, _dt.THEMES[t]['이름']) for t in AGENT_TPLS], rules=cstd.RULES, msg=request.query_params.get('msg', ''),
                request_pid=request.query_params.get('pid', ''))


@app.post('/agent/quickkey')
async def agent_quickkey(request: Request):
    """v120: 키 하나만 붙여 넣으면 종류를 알아서 고르고 저장 (Gemini 키는 ✨ Gemini 상세에도 같이 쓰임)."""
    import keystore
    if not _local(request):
        return back('/hub', '이 PC에서만 바꿀 수 있어요.')
    f = await request.form()
    k = re.sub(r'\s+', '', str(f.get('key') or ''))
    if len(k) < 20:
        return back('/agent', '키가 너무 짧아요. 복사한 키 전체를 붙여 넣어 주세요.')
    pid = 'claude' if k.startswith('sk-ant-') else 'openai' if k.startswith('sk-') else 'gemini'
    pv = ag.PROVIDERS[pid]
    try:
        keystore.save_checked(pv['service'], {pv['key']: k})
    except Exception as e:  # noqa: BLE001
        return back('/agent', f'키 저장 실패: {str(e)[:100]}')
    c = conn()
    s = ag.settings(c)
    s['provider'] = pid
    note = ''
    if pid == 'gemini':
        try:
            from starlette.concurrency import run_in_threadpool
            ms = await run_in_threadpool(lambda: gd.list_models(k))
            names = [m['name'] for m in (ms.get('text') or [])]
            gs = gd.get_settings(c)
            if not gs.get('text_model') or not gs.get('image_model'):   # ✨ Gemini 상세·AI 실사 이미지 모델도 같이 골라 둠
                gd.save_settings(c, {k: v for k, v in gd.pick_defaults(ms).items() if v and not gs.get(k)})
            if names:
                pick = next((n for n in names if 'flash' in n and 'lite' not in n), names[0])
                s['gemini_model'] = pick
                note = f' · 확인 완료 (모델 {pick})'
        except Exception as e:  # noqa: BLE001
            note = f' · ⚠️ 구글이 이 키를 받지 않았어요 ({str(e)[:80]}). 키를 다시 복사해 주세요'
    db.set_setting(c, 'agent', s)
    return back('/agent', f"{pv['이름']} 키를 저장했어요{note}. 이제 아래 채팅에 할 일을 쓰세요.")


@app.post('/agent/settings')
async def agent_settings_save(request: Request):
    import keystore
    if not _local(request):
        return back('/hub', '이 PC에서만 바꿀 수 있어요.')
    f = await request.form()
    c = conn()
    s = ag.settings(c)
    if f.get('provider') in ag.PROVIDERS:
        s['provider'] = f.get('provider')
    for k in ('claude_model', 'openai_model', 'gemini_model', 'ollama_model', 'canva_template'):
        if f.get(k) is not None:
            s[k] = str(f.get(k)).strip()[:200]
    s['pc_control'] = f.get('pc_control') == 'on'
    if f.get('ollama_model') is not None:          # 무료 AI 칸이 있는 화면에서 저장할 때만 바꿈
        s['ollama_screen'] = f.get('ollama_screen') == 'on'
        if str(f.get('ollama_ctx') or '').isdigit():
            s['ollama_ctx'] = max(4096, min(int(f.get('ollama_ctx')), 131072))
    for k in ('max_steps', 'daily_max'):
        if str(f.get(k) or '').isdigit():
            s[k] = max(1, min(int(f.get(k)), 5000))
    db.set_setting(c, 'agent', s)
    saved = []
    for pid, pv in ag.PROVIDERS.items():
        v = str(f.get('key_' + pid) or '').strip()
        if v:
            try:
                keystore.save_checked(pv['service'], {pv['key']: v})
                saved.append(pv['이름'])
            except Exception as e:  # noqa: BLE001
                return back('/agent', f"{pv['이름']} 키 저장 실패: {str(e)[:100]}")
    db.log(c, 'INFO', 'agent', 'AI 작업 설정 저장' + (f" · 키 저장: {', '.join(saved)} (값은 기록 안 함)" if saved else ''))
    return back('/agent', '설정을 저장했어요.' + (f" 키 저장: {', '.join(saved)}" if saved else ''))


@app.get('/api/agent/chats')
async def agent_chats(request: Request):
    return JSONResponse(ag.list_chats() if _local(request) else [])


@app.post('/api/agent/chats')
async def agent_chat_new(request: Request):
    if not _local(request):
        return JSONResponse({'error': 'local only'}, 403)
    return JSONResponse(ag.new_chat())


@app.get('/api/agent/chats/{cid}')
async def agent_chat_get(cid: str, request: Request):
    ch = ag.get_chat(cid) if _local(request) else None
    if not ch:
        return JSONResponse({'error': '없음'}, 404)
    r = AGENT_RUNS.get(cid)
    return JSONResponse({'id': ch['id'], 'title': ch['title'], 'view': ag.view_messages(ch), 'pending': ch.get('pending') or {},
                         'running': bool(r and not r['done']), 'n': len(r['events']) if r else 0})


@app.post('/api/agent/chats/{cid}/delete')
async def agent_chat_delete(cid: str, request: Request):
    if _local(request):
        ag.delete_chat(cid)
    return JSONResponse({'ok': True})


@app.post('/api/agent/chat')
async def agent_chat(request: Request):
    if not _local(request):
        return JSONResponse({'error': 'local only'}, 403)
    j = await request.json()
    cid, text = str(j.get('chat_id') or ''), str(j.get('message') or '').strip()
    if not text:
        return JSONResponse({'error': '내용이 없어요'}, 400)

    r = AGENT_RUNS.get(cid)
    if r and not r['done']:
        return JSONResponse({'error': '이 대화는 아직 작업 중이에요. 끝나면 다시 보내 주세요.'}, 409)
    r = AGENT_RUNS[cid] = {'events': [], 'done': False, 'started': time.time()}

    def work():   # v120: 휴대폰을 닫아도 서버에서 끝까지 진행 (화면은 /api/agent/live 로 다시 붙음)
        c = conn()
        try:
            for ev, data in ag.run(c, cid, text):
                r['events'].append((ev, data))
        except Exception as e:  # noqa: BLE001
            db.log(c, 'ERROR', 'agent', str(e)[:300])
            r['events'].append(('error', {'error': str(e)[:300]}))
        finally:
            r['done'] = True
    threading.Thread(target=work, daemon=True).start()
    return StreamingResponse(_agent_stream(r, 0), media_type='text/event-stream', headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


AGENT_RUNS = {}


async def _agent_stream(r, after):
    import asyncio
    i, last = after, time.time()
    while True:
        while i < len(r['events']):
            ev, data = r['events'][i]
            i += 1
            last = time.time()
            yield ag.sse(ev, dict(data, _n=i) if isinstance(data, dict) else data)
        if r['done'] and i >= len(r['events']):
            break
        if time.time() - last > 20:   # 연결 유지 (휴대폰·프록시가 끊지 않게)
            last = time.time()
            yield ': ping\n\n'
        await asyncio.sleep(0.3)
    yield ag.sse('done', {})


@app.get('/api/agent/live/{cid}')
async def agent_live(cid: str, request: Request, after: int = 0):
    """진행 중인 AI 작업에 다시 붙기 (휴대폰을 닫았다 열었을 때)."""
    r = AGENT_RUNS.get(cid) if _local(request) else None
    if not r:
        return JSONResponse({'error': '진행 중인 작업이 없어요'}, 404)
    return StreamingResponse(_agent_stream(r, max(0, int(after))), media_type='text/event-stream', headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@app.post('/api/agent/browser/result')
async def agent_browser_result(request: Request):
    if not _local(request):
        return JSONResponse({'error': 'local only'}, 403)
    j = await request.json()
    return JSONResponse({'ok': ag.RELAY.put(str(j.get('id') or ''), j.get('res') or {})})


@app.post('/api/agent/confirm')
async def agent_confirm(request: Request):
    if not _local(request):
        return JSONResponse({'error': 'local only'}, 403)
    j = await request.json()
    res, note = ag.confirm(conn(), str(j.get('chat_id') or ''), str(j.get('id') or ''), 'ok' if j.get('ok') else 'no')
    return JSONResponse(dict(res, note=note))


@app.post('/agent/quick')
async def agent_quick(request: Request):
    """⚡ 토큰 없이 바로 만들기: AI 호출 없이 상품 정보 + 캔바풍 템플릿 + 쿠팡 기준 검사 → 상세페이지."""
    f = await request.form()
    c = conn()
    if not str(f.get('product_id') or '').isdigit():
        return back('/agent#quick', '상품을 골라 주세요.')
    p = db.get(c, int(f['product_id']))
    if not p:
        return back('/agent#quick', '상품을 찾을 수 없어요.')
    tid = f.get('tid') or 'auto'
    tid = cstd.pick_template(p.get('category')) if tid == 'auto' else tid
    if tid not in AGENT_TPLS:
        tid = 'minimal'
    q = dict(p)
    if not q.get('sell_price'):
        props = core.price_proposals(q, costs(c))
        best = next((x for x in props if x.get('추천')), props[-1] if props else None)
        if best and best.get('판매가'):
            db.update(c, p['id'], {'sell_price': best['판매가']})
            q = db.get(c, p['id'])
    copy = q.get('copy_json') or cstd.auto_copy(q)
    out = _build_one(c, q, copy=copy, themes=[tid])
    rep = out.get('detail_report') or {}
    msg = f"⚡ {_dt.THEMES[tid]['이름']} → {out['detail_status']} (AI 토큰 0)"
    if rep.get('issues'):
        msg += ' · 고칠 것: ' + ' / '.join(rep['issues'][:3])
    return back(f"/agent?pid={p['id']}#quick", msg)


# ═══════════════════════════════════════════════ 🎨 상세페이지 디자인 제작실 (v117) — 캔바식 편집기 · 템플릿 50 · 폰트 100
from fastapi.responses import FileResponse  # noqa: E402
from . import design_studio as ds  # noqa: E402
import json  # noqa: E402
import uuid  # noqa: E402

ds.STORE['dir'] = str(Path(os.environ.get('SHOP2_DESIGN_DIR') or (DB_PATH.parent / 'design_projects')))
ds.STORE['media'] = str(MEDIA)
_STATIC_TYPES = {'.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.jpg': 'image/jpeg', '.png': 'image/png', '.svg': 'image/svg+xml'}


@app.get('/static/design/{name:path}')
async def design_static(name: str):
    base = ds.STATIC.resolve()
    p = (base / name).resolve()
    if base not in p.parents or not p.is_file():
        return PlainTextResponse('not found', 404)
    return FileResponse(p, media_type=_STATIC_TYPES.get(p.suffix, 'application/octet-stream'), headers={'Cache-Control': 'max-age=3600'})


def _pbrief(p):
    return {'id': p['id'], 'sku': p['sku'], 'name': p.get('coupang_name') or p.get('keyword') or p['sku'], 'keyword': p.get('keyword') or '',
            'category': p.get('category') or '', 'images': p.get('images') or [], 'detail_imgs': p.get('detail_imgs') or [], 'options': p.get('options') or '',
            'material': p.get('material') or '', 'origin': p.get('origin') or '', 'size_table': p.get('size_table') or '', 'features': p.get('features') or '',
            'sell_price': p.get('sell_price') or 0, 'source_url': p.get('source_url') or '', 'source_title': p.get('source_title') or '', 'copy': p.get('copy_json') or {}}


@app.get('/design')
async def design_page(request: Request):
    if not _local(request):
        return back('/hub', '🎨 디자인 제작실은 프로그램이 켜진 PC에서 써 주세요.')
    return HTMLResponse(env.get_template('design_studio.html').render(app_ver=APP_VERSION))


@app.get('/design/api/meta')
async def design_meta():
    from . import bgremove
    return JSONResponse({'fonts': [{'family': f, 'label': n, 'group': g, 'hangul': h} for f, n, g, h in ds.FONTS], 'platforms': ds.PLATFORMS,
                         'scenes': ds.SCENES, 'extra_scenes': ds.EXTRA_SCENES, 'yoga_order': ds.YOGA_ORDER, 'groups': [(g[0], g[1]) for g in ds.GROUPS],
                         'templates': ds.TEMPLATES, 'references': ds.references(), 'ref_sites': ds.REF_SITES, 'features': ds.FEATURES,
                         'nobg': bgremove.available(), 'ai_keys': ag.status(conn())['keys']})


@app.get('/design/api/products')
async def design_products():
    return JSONResponse([_pbrief(p) for p in db.all_products(conn())])


@app.get('/design/api/projects')
async def design_projects(request: Request):
    return JSONResponse(ds.list_projects(request.query_params.get('product_id') or None))


@app.post('/design/api/projects')
async def design_project_new(request: Request):
    j = await request.json()
    pid = int(j['product_id']) if str(j.get('product_id') or '').isdigit() else None
    return JSONResponse(ds.new_project(str(j.get('name') or '')[:80], pid, j.get('kind') or '신규', j.get('template_id') or '', j.get('width') or 860))


@app.get('/design/api/projects/{pid}')
async def design_project_get(pid: str):
    try:
        j = ds.get_project(pid)
    except ValueError as e:
        return JSONResponse({'error': str(e)}, 400)
    return JSONResponse(j) if j else JSONResponse({'error': '없음'}, 404)


@app.put('/design/api/projects/{pid}')
async def design_project_put(pid: str, request: Request):
    j = await request.json()
    if j.get('id') != pid:
        return JSONResponse({'error': '번호가 달라요'}, 400)
    try:
        ds.save_project(j)
    except ValueError as e:
        return JSONResponse({'error': str(e)}, 400)
    return JSONResponse({'ok': True, 'updated': j['updated']})


@app.post('/design/api/projects/{pid}/duplicate')
async def design_project_dup(pid: str, request: Request):
    j = await request.json()
    return JSONResponse(ds.duplicate_project(pid, j.get('kind')))


@app.post('/design/api/projects/{pid}/delete')
async def design_project_del(pid: str):
    ds.delete_project(pid)
    return JSONResponse({'ok': True})


@app.post('/design/api/analyze')
async def design_analyze(request: Request):
    j = await request.json()
    c = conn()
    p = db.get(c, int(j['product_id'])) if str(j.get('product_id') or '').isdigit() else None
    res = ds.analyze(j, p)
    if j.get('use_ai'):
        res = _design_ai_polish(c, res, j, p) or res
    return JSONResponse(res)


def _design_ai_polish(c, res, j, p):
    """선택: AI로 문구 다듬기 (API 비용 발생 · 원문에 없는 기능은 쓰지 말라고 지시)."""
    s = ag.settings(c)
    prov = s['provider']
    key = ag._key(prov)
    if not key:
        res['how'] += ' · AI 키가 없어 규칙 분석만 했어요'
        return res
    prompt = ('아래 1688 상품 원문과 규칙 분석 결과로 쿠팡 상세페이지 문구를 다듬어 JSON 하나만 출력해. 원문에 없는 기능·효능·인증·숫자는 절대 만들지 마. '
              '형식: {"main_copy":"", "sub_copy":"", "adv_copy":[{"title":"","desc":""}], "pains":[], "reasons":[], "coupang_name":"", "longtail":[]}\n\n'
              f"원문 제목: {j.get('title') or (p or {}).get('source_title') or ''}\n원문 상세: {str(j.get('desc') or '')[:3000]}\n규칙 분석: {json.dumps(res, ensure_ascii=False)[:3000]}")
    try:
        out = ag.CALLERS[prov](key, s.get(prov + '_model') or ag.DEFAULTS[prov + '_model'], '쿠팡 상세페이지 카피라이터. JSON만 출력.', [{'role': 'user', 'content': prompt}], ag.TOOLS[:1])
        ag._add_usage(c)
        m = re.search(r'\{[\s\S]*\}', out['text'])
        extra = json.loads(m.group(0)) if m else {}
        for k in ('main_copy', 'sub_copy', 'adv_copy', 'pains', 'reasons', 'coupang_name', 'longtail'):
            if extra.get(k):
                res[k] = extra[k]
        res['how'] = f"규칙 분석 + {ag.PROVIDERS[prov]['이름']} 다듬기 (API 1회)"
    except Exception as e:  # noqa: BLE001
        res['how'] += f' · AI 다듬기 실패: {str(e)[:80]}'
    return res


@app.post('/design/api/upload')
async def design_upload(request: Request):
    f = await request.form()
    pid = str(f.get('project_id') or '')
    out, errs = [], []
    for u in (f.getlist('files') if hasattr(f, 'getlist') else []):
        if hasattr(u, 'read'):
            try:
                out.append(ds.save_upload(pid, u.filename, await u.read()))
            except Exception as e:  # noqa: BLE001
                errs.append(str(e)[:120])
    return JSONResponse({'files': out, 'errors': errs})


@app.get('/design/file/{rel:path}')
async def design_file(rel: str):
    p = ds.file_path(rel)
    if not p:
        return PlainTextResponse('not found', 404)
    return FileResponse(p)


@app.get('/design/img')
async def design_img(request: Request):
    u = request.query_params.get('u') or ''
    try:
        if u.startswith('/'):
            if u.startswith('/media/'):
                p = (MEDIA / u[len('/media/'):]).resolve()
                if MEDIA.resolve() in p.parents and p.is_file():
                    return FileResponse(p)
            return PlainTextResponse('not found', 404)
        if u.startswith('file://'):
            p = Path(u[7:]).resolve()
            if MEDIA.resolve() in p.parents and p.is_file():
                return FileResponse(p)
            return PlainTextResponse('not allowed', 403)
        return FileResponse(ds.fetch_remote(u), headers={'Cache-Control': 'max-age=86400'})
    except Exception as e:  # noqa: BLE001
        return PlainTextResponse(f'이미지를 가져오지 못했어요: {str(e)[:80]}', 502)


@app.post('/design/api/nobg')
async def design_nobg(request: Request):
    from . import bgremove
    j = await request.json()
    if not bgremove.available():
        return JSONResponse({'error': '배경 지우기 도구(rembg)가 설치되지 않았어요. 설정 화면의 설치 안내를 보세요.'}, 400)
    u = str(j.get('url') or '')
    try:
        if u.startswith('/design/file/'):
            src = ds.file_path(u[len('/design/file/'):])
        else:
            src = ds.fetch_remote(u)
        out = ds.media_dir('nobg') / (uuid.uuid4().hex[:10] + '.png')
        bgremove.cutout(Path(src), out, BGREMOVER['fn'])
        return JSONResponse({'url': '/design/file/nobg/' + out.name})
    except Exception as e:  # noqa: BLE001
        return JSONResponse({'error': str(e)[:200]}, 500)


@app.get('/design/api/links')
async def design_links():
    return JSONResponse(ds.check_links())


@app.post('/design/api/attach')
async def design_attach(request: Request):
    """만든 상세 이미지를 프로그램 상품의 상세페이지로 연결 (+ 대표 이미지는 파일로 저장)."""
    from . import content
    j = await request.json()
    c = conn()
    if not str(j.get('product_id') or '').isdigit():
        return JSONResponse({'error': '연결할 상품을 골라 주세요'}, 400)
    p = db.get(c, int(j['product_id']))
    paths = ds.save_outputs(j.get('project_id'), j.get('files') or [])
    n = 0
    for i, path in enumerate(paths):
        row = content.save_upload(c, MEDIA, f"{p['sku']}_design_{i + 1:02d}{path.suffix}", path.read_bytes(), [], None, 'detail')
        content.connect(c, row['id'], p['id'], replace=(i == 0))
        n += 1
    db.log(c, 'INFO', 'design', f'디자인 제작실 상세 {n}장 연결', p['sku'])
    return JSONResponse({'ok': True, 'count': n, 'preview': f"/content/preview/{p['id']}", 'folder': str(paths[0].parent) if paths else ''})



def _photo_paths(urls):
    """디자인 제작실 사진 주소들 → 내 PC 파일 경로 (업로드 파일 · 외부 사진은 캐시로 받아서)."""
    from urllib.parse import unquote
    out = []
    for u in urls or []:
        u = str(u or '')
        try:
            if u.startswith('/design/file/'):
                p = ds.file_path(u[len('/design/file/'):])
            elif u.startswith('/design/img?u='):
                inner = unquote(u.split('u=', 1)[1])
                p = (MEDIA / inner[len('/media/'):]) if inner.startswith('/media/') else ds.fetch_remote(inner)
            elif u.startswith('/media/'):
                p = MEDIA / u[len('/media/'):]
            elif u.startswith('file://'):
                p = Path(u[7:])
                p = p if MEDIA.resolve() in p.resolve().parents else None
            else:
                p = ds.fetch_remote(u)
            if p and Path(p).is_file():
                out.append(Path(p))
        except Exception:  # noqa: BLE001 — 못 받은 사진은 건너뜀
            pass
    return out


def photo_auto(c, urls, memo='', product=None):
    """📸 사진만 넣으면: AI 키가 있으면 사진을 보고(API 1회), 없으면 규칙 분석(토큰 0)."""
    paths = _photo_paths(urls)
    s = ag.settings(c)
    prov = s['provider']
    key = ag._key(prov)
    if key and paths:
        try:
            v, n = ds.vision_copy(prov, key, s.get(prov + '_model') or ag.DEFAULTS[prov + '_model'], paths, memo)
            ag._add_usage(c)
            res = ds.from_vision(v, n, ag.PROVIDERS[prov]['이름'])
            if product:
                res['keyword'] = res['keyword'] or product.get('keyword') or ''
            return res
        except Exception as e:  # noqa: BLE001
            res = ds.analyze({'desc': memo}, product)
            res['how'] += f' · AI 사진 분석 실패 → 규칙 분석으로 대신: {str(e)[:120]}'
            return res
    res = ds.analyze({'desc': memo}, product)
    res['how'] += ' · ' + ('AI 키가 없어 사진은 배치만 하고 문구는 규칙으로 (AI 작업 탭에서 GPT 키를 넣으면 사진을 보고 써요)' if not key else '사진을 읽지 못했어요')
    return res


@app.post('/design/api/auto-photos')
async def design_auto_photos(request: Request):
    j = await request.json()
    c = conn()
    p = db.get(c, int(j['product_id'])) if str(j.get('product_id') or '').isdigit() else None
    urls = list(j.get('urls') or [])
    if not urls and p:
        urls = list(p.get('images') or [])
    if not urls:
        return JSONResponse({'error': '사진을 먼저 올려 주세요'}, 400)
    memo = str(j.get('memo') or '')
    if p:
        memo = (memo + '\n' + ' / '.join(str(p.get(k) or '') for k in ('keyword', 'features', 'material', 'options', 'origin'))).strip()
    from starlette.concurrency import run_in_threadpool
    return JSONResponse(await run_in_threadpool(lambda: photo_auto(conn(), urls, memo, p)))   # DB 연결은 작업 스레드에서 새로


ag.HOOKS['photo_auto'] = photo_auto


# ═══════════════════════════════════════════════ 🚀 자동 상품등록 (v117) — 체크 → 판매가·상세·쿠팡 기준 자동 → [모두 등록]
from . import autoreg as ar  # noqa: E402

ar.HOOKS.update(conn=conn, costs=costs, build_one=_build_one, photo_auto=photo_auto, register=_register, market_register=_market_register, templates=AGENT_TPLS)


@app.get('/autoreg')
async def autoreg_page(request: Request):
    c = conn()
    prods = db.all_products(c)
    cands = sorted(db.get_setting(c, 'agent_candidates', []) or [], key=lambda x: -x.get('profit_mid', 0))
    return page('autoreg.html', ws_on='/autoreg', prods=prods, cands=cands, modes=ar.DETAIL_MODES, tpls=[(t, _dt.THEMES[t]['이름']) for t in AGENT_TPLS],
                st=ag.status(c), mode=cpg.mode_of(cset(c), CREDS['fn']()), msg=request.query_params.get('msg', ''))


@app.post('/api/autoreg/start')
async def autoreg_start(request: Request):
    j = await request.json()
    ids = [int(x) for x in j.get('ids') or [] if str(x).isdigit()]
    opts = {'detail': j.get('detail') if j.get('detail') in ar.DETAIL_MODES else 'photo', 'template': str(j.get('template') or 'auto'),
            'sell_type': '로켓그로스' if j.get('sell_type') == '로켓그로스' else '일반', 'coupang': bool(j.get('coupang', True)),
            'markets': [m for m in (j.get('markets') or []) if m in ('naver', 'st11')], 'video': bool(j.get('video')), 'video_ratio': j.get('video_ratio') or 'shorts'}
    try:
        job = ar.start(ids, opts)
    except ValueError as e:
        return JSONResponse({'error': str(e)}, 400)
    return JSONResponse({'id': job['id']})


@app.get('/api/autoreg/jobs')
async def autoreg_jobs():
    return JSONResponse([{k: v for k, v in j.items()} for j in sorted(ar.JOBS.values(), key=lambda x: x['id'], reverse=True)][:5])


@app.post('/api/autoreg/{job_id}/approve')
async def autoreg_approve(job_id: str):
    from starlette.concurrency import run_in_threadpool
    try:
        job = await run_in_threadpool(ar.approve, job_id)
    except ValueError as e:
        return JSONResponse({'error': str(e)}, 400)
    return JSONResponse({'ok': True, 'result': job['result']})


@app.post('/api/autoreg/{job_id}/stop')
async def autoreg_stop(job_id: str):
    if job_id in ar.JOBS:
        ar.JOBS[job_id]['stop'] = True
    return JSONResponse({'ok': True})


@app.post('/autoreg/candidate')
async def autoreg_candidate(request: Request):
    f = await request.form()
    try:
        pid = ar.candidate_to_product(conn(), int(f.get('idx')))
    except (ValueError, TypeError) as e:
        return back('/autoreg', f'후보를 상품으로 만들지 못했어요: {e}')
    return back('/autoreg', f'후보를 {pid}번 상품으로 저장했어요. 체크하고 [자동으로 준비]를 눌러 주세요.')


@app.post('/api/agent/stop')
async def agent_stop(request: Request):
    """채팅 [■ 멈추기]: AI 작업과 PC 조작을 바로 멈춤."""
    from . import pcuse
    ag.STOP['flag'] = True
    pcuse.STATE['stop'] = True
    return JSONResponse({'ok': True})


# ═══════════════════════════════════════════════ 🎬 영상 제작실 (v118) — 비율·장면 길이·배경음악·마지막 문구 · 채팅으로도
from . import videostudio as vs  # noqa: E402

VDIR = MEDIA / 'videos'


def _video_list():
    VDIR.mkdir(parents=True, exist_ok=True)
    out = []
    for f in sorted(VDIR.glob('*.mp4'), key=lambda x: x.stat().st_mtime, reverse=True)[:40]:
        out.append({'name': f.name, 'url': '/video/file/' + f.name, 'mb': round(f.stat().st_size / 1048576, 1), 'time': time.strftime('%m-%d %H:%M', time.localtime(f.stat().st_mtime))})
    return out


def _music_list():
    d = VDIR / 'music'
    d.mkdir(parents=True, exist_ok=True)
    return [f.name for f in sorted(d.iterdir()) if f.suffix.lower() in vs.MUSIC_EXT]


def make_product_video(c, pid, ratio='shorts', sec=2.6, music='', end_text=None, copy=None):
    """상품 → 영상 파일 (채팅·자동 등록·영상 제작실 공통)."""
    p = db.get(c, int(pid))
    if not p:
        return {'ok': False, 'message': '상품을 찾을 수 없어요.'}
    q = dict(p)
    if p.get('main_nobg') and (MEDIA / p['main_nobg']).exists() and q.get('images'):
        q['images'] = [str(MEDIA / p['main_nobg'])] + q['images'][1:]
    if end_text is None:
        kw = p.get('keyword') or ''
        end_text = f"쿠팡에서\n'{kw}' 검색" if kw else ''
    mp = (VDIR / 'music' / Path(music).name) if music else None
    if mp and not mp.exists():
        mp = None
    name = f"{p['sku']}_{ratio}_{vs.stamp()}.mp4"
    r = vs.for_product(q, VDIR / name, ratio, sec, mp, end_text or '', copy=copy)
    if r['ok']:
        r['url'] = '/video/file/' + name
        r['name'] = name
        db.update(c, p['id'], {'video_path': 'videos/' + name})
    db.log(c, 'INFO' if r['ok'] else 'ERROR', 'video', ('영상 제작실: ' + r['message']), p['sku'])
    return r


@app.get('/video')
async def video_page(request: Request):
    c = conn()
    from . import video as _v
    return page('video_studio.html', ws_on='/video', prods=db.all_products(c), sizes=vs.SIZES, videos=_video_list(), music=_music_list(),
                ffmpeg=bool(_v.find_ffmpeg()), font=bool(_v.find_font()), pick=request.query_params.get('pid', ''), msg=request.query_params.get('msg', ''))


@app.get('/video/file/{name}')
async def video_file(name: str):
    p = (VDIR / Path(name).name)
    if not p.is_file():
        return PlainTextResponse('not found', 404)
    return FileResponse(p, media_type='video/mp4', filename=p.name)


@app.post('/api/video/make')
async def video_make(request: Request):
    j = await request.json()
    from starlette.concurrency import run_in_threadpool
    if not str(j.get('product_id') or '').isdigit():
        return JSONResponse({'ok': False, 'message': '상품을 골라 주세요.'}, 400)
    ratio = j.get('ratio') if j.get('ratio') in vs.SIZES else 'shorts'
    r = await run_in_threadpool(lambda: make_product_video(conn(), int(j['product_id']), ratio, float(j.get('sec') or 2.6), str(j.get('music') or ''), j.get('end_text')))
    return JSONResponse(r, 200 if r.get('ok') else 400)


@app.post('/api/video/music')
async def video_music(request: Request):
    f = await request.form()
    d = VDIR / 'music'
    d.mkdir(parents=True, exist_ok=True)
    n = 0
    for u in (f.getlist('files') if hasattr(f, 'getlist') else []):
        if hasattr(u, 'read') and Path(u.filename or '').suffix.lower() in vs.MUSIC_EXT:
            data = await u.read()
            if 0 < len(data) <= 30 * 1048576:
                (d / vs.safe_name(Path(u.filename).name)).write_bytes(data)
                n += 1
    return back('/video', f'배경음악 {n}개를 올렸어요.' if n else 'MP3·M4A·WAV 파일만 (30MB 이하) 올릴 수 있어요.')


@app.post('/api/video/from-images')
async def video_from_images(request: Request):
    """디자인 제작실 상세 장면(이미지) → 영상."""
    j = await request.json()
    from starlette.concurrency import run_in_threadpool
    paths = ds.save_outputs(j.get('project_id'), j.get('files') or [])
    if not paths:
        return JSONResponse({'ok': False, 'message': '장면 이미지가 없어요.'}, 400)
    ratio = j.get('ratio') if j.get('ratio') in vs.SIZES else 'shorts'
    name = f"design_{vs.safe_name(j.get('name') or 'detail')}_{ratio}_{vs.stamp()}.mp4"
    mp = (VDIR / 'music' / Path(str(j.get('music') or '')).name) if j.get('music') else None
    r = await run_in_threadpool(lambda: vs.from_images(paths, VDIR / name, ratio, float(j.get('sec') or 3), mp if mp and mp.exists() else None))
    if r.get('ok'):
        r['url'] = '/video/file/' + name
    return JSONResponse(r, 200 if r.get('ok') else 400)


ag.HOOKS['make_video'] = make_product_video


# ═══════════════════════════════════════════════ 🤖 쇼츠 자동화 (v121)
from . import autoshorts as ash  # noqa: E402
ASH_DIR = VDIR / 'auto'
ASH_RUN = {'busy': False, 'last': None}


def _ash_run(pid=None):
    """지금 만들기 (pid 없으면 예약과 같은 방식으로 상품을 골라서)."""
    if ASH_RUN['busy']:
        return [{'ok': False, 'message': '이미 만드는 중이에요. 끝나면 다시 눌러 주세요.'}]
    ASH_RUN['busy'] = True
    try:
        c = conn()
        if pid:
            out = [ash.run_one(c, int(pid), ASH_DIR, make_product_video)]
        else:
            out = ash.tick(c, ASH_DIR, make_product_video, force=True)
        ASH_RUN['last'] = out
        return out
    finally:
        ASH_RUN['busy'] = False


@app.get('/auto-shorts')
async def auto_shorts_page(request: Request):
    c = conn()
    cfg = ash.settings(c)
    st = db.get_setting(c, 'autoshorts_state', {}) or {}
    s = ag.settings(c)
    from . import video as _v
    return page('auto_shorts.html', ws_on='/auto-shorts', cfg=cfg, state=st, next_run=ash.next_run(cfg, st), rows=ash.results(ASH_DIR),
                prods=[p for p in db.all_products(c) if p.get('images')], music=_music_list(), sizes=vs.SIZES, busy=ASH_RUN['busy'],
                ai_name=ag.PROVIDERS[s['provider']]['이름'], ai_free=s['provider'] in ash.FREE_AI, ai_on=bool(ag._key(s['provider'])) if s['provider'] in ash.FREE_AI else False,
                ffmpeg=bool(_v.find_ffmpeg()), msg=request.query_params.get('msg', ''))


@app.post('/auto-shorts/settings')
async def auto_shorts_settings(request: Request):
    f = await request.form()
    cfg = ash.save_settings(conn(), dict(f))
    return back('/auto-shorts', (f"자동화를 켰어요. 매일 {cfg['time']}에 상품 {cfg['per_day']}개씩 만들어요 (프로그램이 켜져 있어야 해요)." if cfg['on'] else '저장했어요. 자동화는 꺼져 있어요.'))


@app.post('/api/auto-shorts/run')
async def auto_shorts_run(request: Request):
    from starlette.concurrency import run_in_threadpool
    try:
        j = await request.json()
    except Exception:  # noqa: BLE001
        j = {}
    pid = str(j.get('product_id') or '')
    out = await run_in_threadpool(lambda: _ash_run(int(pid) if pid.isdigit() else None))
    return JSONResponse({'ok': any(r.get('ok') for r in out), 'results': out})


@app.get('/auto-shorts/file/{folder}/{name}')
async def auto_shorts_file(folder: str, name: str):
    p = ASH_DIR / Path(folder).name / Path(name).name
    if not p.is_file() or p.suffix not in ('.mp4', '.txt', '.json'):
        return PlainTextResponse('not found', 404)
    return FileResponse(p, filename=f'{Path(folder).name}_{p.name}')


# ═══════════════════════════════════════════════ 😂 웃긴 영상 공장 (v122)
from . import funnyvideo as fvid  # noqa: E402
FV_DIR = VDIR / 'funny'
FV_RUN = {'busy': None}


def _fv_ai(c):
    s = ag.settings(c)
    return {'name': ag.PROVIDERS[s['provider']]['이름'], 'free': s['provider'] in fvid.FREE_AI,
            'on': bool(ag._key(s['provider'])) if s['provider'] in fvid.FREE_AI else False}


@app.get('/funny-video')
async def funny_video_page(request: Request):
    from . import video as _v
    c = conn()
    jid = Path(request.query_params.get('job', '')).name
    job = fvid.load_job(FV_DIR, jid) if jid else None
    imgs = [f.name for f in fvid.images(FV_DIR, jid)] if job else []
    info = {}
    if job and job.get('scenes'):
        cl = fvid.cuts(job, len(imgs) or len(job['scenes']))
        sec, note = fvid.cut_seconds(job, len(cl))
        info = {'cuts': len(cl), 'sec': sec, 'note': note, 'total': sec * len(cl)}
    return page('funny_video.html', ws_on='/funny-video', job=job, imgs=imgs, info=info, jobs=fvid.jobs(FV_DIR), sizes=fvid.SIZES,
                req=fvid.request_text(job['topic'], job['n'], job.get('brand', '')) if job else '',
                prompts=fvid.photo_prompts(job['scenes']) if job else [], plan=fvid.plan_text(job['scenes']) if job else '',
                ai=_fv_ai(c), music=_music_list(), ffmpeg=bool(_v.find_ffmpeg()), st=fvid.status(FV_DIR, jid) if job else {},
                busy=FV_RUN['busy'], msg=request.query_params.get('msg', ''))


@app.post('/funny-video/new')
async def funny_video_new(request: Request):
    from starlette.concurrency import run_in_threadpool
    f = await request.form()
    if not str(f.get('topic') or '').strip():
        return back('/funny-video', '주제를 적어 주세요. (예: 금값 딸기, 왜 이렇게 비쌀까?)')
    try:
        job = fvid.new_job(FV_DIR, f.get('topic'), float(f.get('minutes') or 8), f.get('ratio'), f.get('brand'), int(f.get('scenes') or 25))
    except (TypeError, ValueError):
        return back('/funny-video', '숫자 칸을 확인해 주세요.')
    msg = '작업을 만들었어요. ② 장면표를 넣어 주세요.'
    if f.get('use_ai'):
        sc, why = await run_in_threadpool(lambda: fvid.make_plan(conn(), job['topic'], job['n'], job['brand']))
        if sc:
            job['scenes'] = sc
            fvid.save_job(FV_DIR, job)
            msg = f'{why}로 장면 {len(sc)}개를 만들었어요. 고칠 곳이 있으면 ②에서 고쳐 주세요.'
        else:
            msg = f'무료 AI로는 못 만들었어요 ({why}).'
    return back(f"/funny-video?job={job['id']}#step2", msg)


@app.post('/funny-video/{jid}/plan')
async def funny_video_plan(jid: str, request: Request):
    f = await request.form()
    job = fvid.load_job(FV_DIR, jid)
    if not job:
        return back('/funny-video', '작업을 찾을 수 없어요.')
    sc = fvid.parse_plan(f.get('plan'))
    if not sc:
        return back(f'/funny-video?job={job["id"]}#step2', '장면을 못 읽었어요. "사진:" 줄과 "자막:" 줄이 있는지 확인해 주세요.')
    job['scenes'] = sc
    fvid.save_job(FV_DIR, job)
    return back(f'/funny-video?job={job["id"]}#step3', f'장면 {len(sc)}개 · 자막 {sum(len(s["caps"]) for s in sc)}개를 저장했어요. ③ 사진 주문서를 Gemini에 붙여넣어 주세요.')


@app.post('/funny-video/{jid}/images')
async def funny_video_images(jid: str, request: Request):
    f = await request.form()
    job = fvid.load_job(FV_DIR, jid)
    if not job:
        return back('/funny-video', '작업을 찾을 수 없어요.')
    d = FV_DIR / job['id'] / 'img'
    if f.get('replace'):
        for old in fvid.images(FV_DIR, job['id']):
            old.unlink()
    n0, n = len(fvid.images(FV_DIR, job['id'])), 0
    for up in f.getlist('files'):
        name = Path(getattr(up, 'filename', '') or '').name
        if Path(name).suffix.lower() not in fvid.IMG_EXT:
            continue
        data = await up.read()
        if not data:
            continue
        n += 1
        (d / f'{n0 + n:03d}{Path(name).suffix.lower()}').write_bytes(data)
    total = len(fvid.images(FV_DIR, job['id']))
    tip = '' if total >= len(job['scenes']) else f' (장면은 {len(job["scenes"])}개라 모자란 만큼 사진을 돌려 써요)'
    return back(f'/funny-video?job={job["id"]}#step4', f'사진 {n}장을 올렸어요. 지금 {total}장{tip}.')


@app.post('/funny-video/{jid}/settings')
async def funny_video_settings(jid: str, request: Request):
    f = await request.form()
    job = fvid.load_job(FV_DIR, jid)
    if not job:
        return back('/funny-video', '작업을 찾을 수 없어요.')
    try:
        job['minutes'] = max(1.0, min(float(f.get('minutes') or job['minutes']), 15.0))
    except (TypeError, ValueError):
        pass
    job['brand'] = str(f.get('brand') or '').strip()[:12]
    job['music'] = Path(str(f.get('music') or '')).name
    job['blur_mark'] = bool(f.get('blur_mark'))
    fvid.save_job(FV_DIR, job)
    return back(f'/funny-video?job={job["id"]}#step4', '저장했어요.')


@app.get('/api/funny-video/refs')
async def funny_video_refs(topic: str = ''):
    from starlette.concurrency import run_in_threadpool
    if not topic.strip():
        return JSONResponse({'sites': [], 'note': '주제를 적어 주세요.'})
    return JSONResponse(await run_in_threadpool(lambda: fvid.reference_links(topic, fvid.ai_translator(conn()))))


@app.post('/funny-video/{jid}/seo')
async def funny_video_seo(jid: str):
    from starlette.concurrency import run_in_threadpool
    job = fvid.load_job(FV_DIR, jid)
    if not job or not job.get('scenes'):
        return back('/funny-video', '장면표를 먼저 넣어 주세요.')
    s = await run_in_threadpool(lambda: fvid.seo(conn(), job, len(fvid.images(FV_DIR, jid))))
    job['seo'] = s
    fvid.save_job(FV_DIR, job)
    (FV_DIR / job['id'] / '업로드_글.txt').write_text(fvid.seo_text(job, s), encoding='utf-8')
    return back(f"/funny-video?job={job['id']}#step5", f"업로드 글을 만들었어요 (글: {s['source']}). 키워드 {len(s['longtail'])}개" + (f" · 틈새 {len(s['niche'])}개" if s['niche'] else ''))


@app.post('/api/funny-video/{jid}/render')
async def funny_video_render(jid: str):
    from . import video as _v
    job = fvid.load_job(FV_DIR, jid)
    if not job:
        return JSONResponse({'ok': False, 'message': '작업을 찾을 수 없어요.'})
    if FV_RUN['busy']:
        return JSONResponse({'ok': False, 'message': '다른 영상을 만드는 중이에요. 끝나면 눌러 주세요.'})
    music = (VDIR / 'music' / job['music']) if job.get('music') else ''

    def work():
        try:
            r = fvid.build(FV_DIR, job['id'], _v.find_ffmpeg(), _v.find_font(), music)
            if not r.get('ok'):
                fvid._set_status(FV_DIR / job['id'], state='error', message=r.get('message'))
        except Exception as e:  # noqa: BLE001
            fvid._set_status(FV_DIR / job['id'], state='error', message=str(e)[:200])
        finally:
            FV_RUN['busy'] = None

    FV_RUN['busy'] = job['id']
    fvid._set_status(FV_DIR / job['id'], state='running', done=0, total=0, step='시작')
    threading.Thread(target=work, daemon=True).start()
    return JSONResponse({'ok': True, 'message': '만들기 시작했어요.'})


@app.get('/api/funny-video/{jid}/status')
async def funny_video_status(jid: str):
    return JSONResponse(fvid.status(FV_DIR, jid))


@app.get('/funny-video/file/{jid}/{name}')
async def funny_video_file(jid: str, name: str):
    base = FV_DIR / Path(jid).name
    p = (base / 'img' / Path(name).name) if Path(name).suffix.lower() in fvid.IMG_EXT else base / Path(name).name
    if not p.is_file() or p.suffix.lower() not in ('.mp4', '.txt', *fvid.IMG_EXT):
        return PlainTextResponse('not found', 404)
    return FileResponse(p, filename=f'{Path(jid).name}_{p.name}' if p.suffix == '.mp4' else p.name)


@app.on_event('startup')
def _ash_start():
    if os.environ.get('SHOP_NO_AUTOSHORTS') == '1' or ASH_RUN.get('thread'):
        return
    t = threading.Thread(target=ash.loop, args=(conn, ASH_DIR, make_product_video), daemon=True)
    ASH_RUN['thread'] = t
    t.start()


ag.HOOKS['auto_shorts'] = _ash_run
ar.HOOKS['make_video'] = make_product_video


# ═══════════════════════════════════════════════ ✨ Gemini 상세페이지 엔진 (v119)
from . import gemini_detail as gd  # noqa: E402


def _gd_key():
    return GEMINI['key']() or ''


def _gd_need(c):
    """키·모델이 다 있는지. 반환 (key, settings) 또는 오류 문장."""
    key = _gd_key()
    s = gd.get_settings(c)
    if not key:
        return None, s, 'Gemini API 키가 없어요 → 아래 [⚙️ Gemini 설정]에서 키를 넣어 주세요 (Google AI Studio에서 발급).'
    if not s['text_model'] or not s['image_model']:
        return key, s, '사용할 모델을 아직 안 골랐어요 → [⚙️ Gemini 설정]에서 [최신 모델 불러오기]를 눌러 주세요.'
    return key, s, ''


@app.get('/gdetail')
async def gdetail_home(request: Request):
    c = conn()
    s = gd.get_settings(c)
    return page('gdetail.html', ws_on='/gdetail', projects=gd.list_projects(), prods=db.all_products(c), s=s, has_key=bool(_gd_key()),
                used=gd.usage_today(c), specs=gd.SPECS, msg=request.query_params.get('msg', ''), pid='')


@app.get('/gdetail/p/{pid}')
async def gdetail_project(pid: str, request: Request):
    c = conn()
    try:
        proj = gd.load(pid)
    except ValueError as e:
        return back('/gdetail', str(e))
    return page('gdetail.html', ws_on='/gdetail', projects=[], prods=[], s=gd.get_settings(c), has_key=bool(_gd_key()), used=gd.usage_today(c),
                specs=gd.SPECS, msg=request.query_params.get('msg', ''), pid=pid, proj=proj)


@app.post('/gdetail/new')
async def gdetail_new(request: Request):
    f = await request.form()
    files = []
    for u in (f.getlist('photos') if hasattr(f, 'getlist') else []):
        if hasattr(u, 'read'):
            data = await u.read()
            if 0 < len(data) <= 25 * 1048576:
                files.append((u.filename or 'p.jpg', data))
    pid_ = str(f.get('product_id') or '')
    p = db.get(conn(), int(pid_)) if pid_.isdigit() else None
    memo = str(f.get('memo') or '')
    if p:
        memo = (memo + '\n' + ' / '.join(f'{k}: {p.get(k)}' for k in ('keyword', 'features', 'material', 'options', 'origin', 'size_table') if p.get(k))).strip()
        if not files:
            files = [str(x) for x in _photo_paths(p.get('images') or [])]
    try:
        proj = gd.new_project(str(f.get('name') or (p and (p.get('coupang_name') or p.get('keyword'))) or '새 상세페이지'), files, memo, p['id'] if p else None)
    except ValueError as e:
        return back('/gdetail', str(e))
    return back(f"/gdetail/p/{proj['id']}", '사진을 올렸어요. 이제 [✨ 승인하고 만들기]를 누르면 Gemini가 시작해요.')


@app.get('/gdetail/api/p/{pid}')
async def gdetail_get(pid: str):
    try:
        proj = gd.load(pid)
    except ValueError as e:
        return JSONResponse({'error': str(e)}, 404)
    return JSONResponse({'proj': proj, 'job': gd.JOBS.get(pid, {})})


@app.get('/gdetail/api/models')
async def gdetail_models():
    key = _gd_key()
    if not key:
        return JSONResponse({'error': 'Gemini API 키를 먼저 넣어 주세요'}, 400)
    from starlette.concurrency import run_in_threadpool
    try:
        m = await run_in_threadpool(lambda: gd.list_models(key))
    except Exception as e:  # noqa: BLE001
        return JSONResponse({'error': str(e)[:300]}, 400)
    return JSONResponse(dict(m, suggest=gd.pick_defaults(m)))


@app.post('/gdetail/api/settings')
async def gdetail_settings(request: Request):
    j = await request.json()
    c = conn()
    if str(j.get('key') or '').strip():
        try:
            __import__('keystore').save('shop-gemini', {'GEMINI_API_KEY': str(j['key']).strip()})
            db.log(c, 'INFO', 'gemini_key', 'Gemini 키 저장 (값은 기록 안 함)')
        except Exception as e:  # noqa: BLE001
            return JSONResponse({'error': f'키 저장 실패: {e}'}, 400)
    try:
        s = gd.save_settings(c, j)
    except ValueError as e:
        return JSONResponse({'error': str(e)}, 400)
    return JSONResponse({'ok': True, 'settings': s, 'has_key': bool(_gd_key())})


@app.post('/gdetail/api/p/{pid}/run')
async def gdetail_run(pid: str, request: Request):
    """유료 호출. approve=true 가 없으면 예상 횟수만 알려 줘요 (사장님 사전 승인)."""
    j = await request.json()
    c = conn()
    try:
        proj = gd.load(pid)
    except ValueError as e:
        return JSONResponse({'error': str(e)}, 404)
    what = j.get('what') if j.get('what') in ('plan', 'images', 'all', 'image') else 'all'
    est = gd.estimate(proj, what)
    if j.get('approve') is not True:
        return JSONResponse({'need_approval': True, 'estimate': est})
    key, s, err = _gd_need(c)
    if err:
        return JSONResponse({'error': err}, 400)
    if what in ('images', 'image') and not proj['sections']:
        return JSONResponse({'error': '먼저 기획(분석)부터 해 주세요'}, 400)
    steps = {'plan': [('plan',)], 'images': [('images',)], 'all': [('plan',), ('images',)]}.get(what)
    if what == 'image':
        i = int(j.get('i') or 0)
        if i >= len(proj['sections']) or not proj['sections'][i].get('image'):
            return JSONResponse({'error': '이미지가 있는 섹션이 아니에요'}, 400)
        steps = [('image', i, str(j.get('extra') or '')[:500])]
    try:
        job = gd.run_job(pid, steps, conn, key, s)
    except RuntimeError as e:
        return JSONResponse({'error': str(e)}, 409)
    db.log(c, 'INFO', 'gdetail', f"Gemini 상세 {what} 승인 실행 (예상 텍스트 {est['text']} · 이미지 {est['image']})")
    return JSONResponse({'ok': True, 'job': job})


@app.post('/gdetail/api/p/{pid}/chat')
async def gdetail_chat(pid: str, request: Request):
    j = await request.json()
    c = conn()
    try:
        proj = gd.load(pid)
    except ValueError as e:
        return JSONResponse({'error': str(e)}, 404)
    text = str(j.get('text') or '').strip()
    if not text:
        return JSONResponse({'error': '수정할 내용을 적어 주세요'}, 400)
    if j.get('approve') is not True:
        return JSONResponse({'need_approval': True, 'estimate': gd.estimate(proj, 'chat')})
    key, s, err = _gd_need(c)
    if err:
        return JSONResponse({'error': err}, 400)
    from starlette.concurrency import run_in_threadpool
    try:
        r = await run_in_threadpool(lambda: gd.chat_edit(conn(), proj, key, s['text_model'], text))
    except Exception as e:  # noqa: BLE001
        return JSONResponse({'error': str(e)[:300]}, 400)
    return JSONResponse(dict(r, ok=True))


@app.post('/gdetail/api/p/{pid}/section')
async def gdetail_section(pid: str, request: Request):
    """직접 고치기 (무료): 글자·이미지 방식·순서·삭제."""
    j = await request.json()
    try:
        proj = gd.load(pid)
        i = int(j.get('i'))
        s = proj['sections'][i]
    except (ValueError, IndexError, TypeError) as e:
        return JSONResponse({'error': f'섹션을 찾을 수 없어요 ({e})'}, 404)
    if j.get('delete'):
        proj['sections'].pop(i)
    elif j.get('move') in (-1, 1):
        k = i + j['move']
        if 0 <= k < len(proj['sections']):
            proj['sections'][i], proj['sections'][k] = proj['sections'][k], proj['sections'][i]
    else:
        from .coupang_std import clean_text as ok
        if 'title' in j:
            s['title'] = ok(j['title'])[:24]
        if 'body' in j:
            s['body'] = ok(j['body'])[:300]
        if s.get('image'):
            if 'prompt' in j:
                s['image']['prompt'] = str(j['prompt'])[:1200]
            if j.get('mode') == 'original':
                s['image']['mode'] = 'original'
            elif j.get('mode') == 'generate' and s['image'].get('file'):
                s['image']['mode'] = 'generate'
            if str(j.get('ref', '')).isdigit():
                s['image']['ref'] = min(int(j['ref']), len(proj['photos']) - 1)
    gd.save(proj)
    return JSONResponse({'ok': True, 'proj': proj})


@app.get('/gdetail/preview/{pid}')
async def gdetail_preview(pid: str, request: Request):
    try:
        proj = gd.load(pid)
    except ValueError as e:
        return PlainTextResponse(str(e), 404)
    w = 860 if request.query_params.get('platform') == 'naver' else 780
    return HTMLResponse(gd.page(proj, w))


@app.get('/gdetail/f/{pid}/{kind}/{name}')
async def gdetail_file(pid: str, kind: str, name: str):
    try:
        d = gd._pdir(pid)
    except ValueError:
        return PlainTextResponse('not found', 404)
    sub = {'photos': 'photos', 'gen': 'gen', 'coupang': 'out/coupang', 'naver': 'out/naver'}.get(kind)
    p = d / sub / Path(name).name if sub else None
    if not p or not p.is_file():
        return PlainTextResponse('not found', 404)
    return FileResponse(p, media_type='image/jpeg')


@app.post('/gdetail/api/p/{pid}/export')
async def gdetail_export(pid: str, request: Request):
    j = await request.json()
    plat = j.get('platform') if j.get('platform') in gd.SPECS else 'coupang'
    try:
        proj = gd.load(pid)
    except ValueError as e:
        return JSONResponse({'error': str(e)}, 404)
    if not proj['sections']:
        return JSONResponse({'error': '먼저 상세를 만들어 주세요'}, 400)
    from starlette.concurrency import run_in_threadpool
    try:
        r = await run_in_threadpool(lambda: gd.export(proj, plat))
    except Exception as e:  # noqa: BLE001
        return JSONResponse({'error': str(e)[:300]}, 400)
    r['urls'] = [f'/gdetail/f/{pid}/{plat}/{f}' for f in r['files']]
    r['zip'] = f'/gdetail/zip/{pid}/{plat}'
    return JSONResponse(dict(r, ok=True))


@app.get('/gdetail/zip/{pid}/{plat}')
async def gdetail_zip(pid: str, plat: str):
    from starlette.responses import Response
    from urllib.parse import quote
    try:
        proj = gd.load(pid)
    except ValueError as e:
        return PlainTextResponse(str(e), 404)
    if plat not in gd.SPECS:
        return PlainTextResponse('not found', 404)
    data = gd.zip_export(proj, plat)
    fn = quote(f"{proj['name']}_{gd.SPECS[plat]['name']}_상세.zip")
    return Response(data, media_type='application/zip', headers={'Content-Disposition': f"attachment; filename*=UTF-8''{fn}"})


def gdetail_for_agent(c, product_id, memo=''):
    """AI 작업 도구: 상품 사진으로 Gemini 상세 작업을 만들어 두기만 해요 (유료 호출은 사장님이 화면에서 승인)."""
    p = db.get(c, int(product_id))
    if not p:
        raise ValueError('상품을 찾을 수 없어요')
    paths = [str(x) for x in _photo_paths(p.get('images') or [])]
    memo = (str(memo or '') + '\n' + ' / '.join(f'{k}: {p.get(k)}' for k in ('keyword', 'features', 'material', 'options', 'origin', 'size_table') if p.get(k))).strip()
    proj = gd.new_project(p.get('coupang_name') or p.get('keyword') or p['sku'], paths, memo, p['id'])
    return {'ok': True, 'url': f"/gdetail/p/{proj['id']}", 'photos': len(proj['photos']),
            'note': '작업을 만들어 뒀어요. 유료(Gemini) 호출이라 사장님이 이 주소에서 [✨ 승인하고 만들기]를 눌러야 시작돼요.'}


ag.HOOKS['gemini_detail'] = gdetail_for_agent


# ═══════════════════════════════════════════════ 🖼 AI 실사 이미지 작업실 (v119)
from . import image_studio as ist  # noqa: E402


@app.get('/gimage')
async def gimage_page(request: Request):
    c = conn()
    s = gd.get_settings(c)
    return page('gimage.html', ws_on='/gimage', ops=ist.OPS, views=ist.VIEWS, ratios=list(ist.RATIOS), has_key=bool(_gd_key()),
                model=s['image_model'], used=gd.usage_today(c), daily=s['daily_max'], prods=db.all_products(c), msg=request.query_params.get('msg', ''))


@app.post('/gimage/upload')
async def gimage_upload(request: Request):
    f = await request.form()
    files = []
    for u in (f.getlist('photos') if hasattr(f, 'getlist') else []):
        if hasattr(u, 'read'):
            data = await u.read()
            if 0 < len(data) <= 25 * 1048576:
                files.append((u.filename or 'p.jpg', data))
    pid_ = str(f.get('product_id') or '')
    p = db.get(conn(), int(pid_)) if pid_.isdigit() else None
    if p and not files:
        files = [(x.name, x.read_bytes()) for x in _photo_paths(p.get('images') or [])]
    group = ist.safe_group(f.get('group') or (p and (p.get('coupang_name') or p.get('keyword'))) or '')
    try:
        n = len(ist.upload(files, group))
    except ValueError as e:
        return back('/gimage', str(e))
    return back('/gimage', f'사진 {n}장을 보관함에 넣었어요. 사진을 고르고 작업을 골라 주세요.')


@app.get('/gimage/api/items')
async def gimage_items():
    return JSONResponse({'items': list(reversed(ist.items()))[:400], 'job': ist.JOB})


@app.get('/gimage/f/{name}')
async def gimage_file(name: str, dl: str = ''):
    p = ist.base_dir() / 'img' / Path(name).name
    if not re.fullmatch(r'[0-9a-f]{10}\.jpg', p.name) or not p.is_file():
        return PlainTextResponse('not found', 404)
    return FileResponse(p, media_type='image/jpeg', filename=p.name if dl else None)


@app.get('/gimage/api/history/{iid}')
async def gimage_history(iid: str):
    return JSONResponse(ist.history(iid))


@app.post('/gimage/api/delete')
async def gimage_delete(request: Request):
    j = await request.json()
    return JSONResponse({'ok': ist.delete(str(j.get('id') or ''))})


@app.post('/gimage/api/run')
async def gimage_run(request: Request):
    """유료 작업은 approve=true 가 있어야 실행 (먼저 예상 장수 안내)."""
    j = await request.json()
    c = conn()
    ids = [str(x) for x in (j.get('ids') or []) if ist.get(str(x))][:20]
    op = str(j.get('op') or '')
    if not ids:
        return JSONResponse({'error': '사진을 먼저 골라 주세요'}, 400)
    try:
        est = ist.estimate(ids, op)
    except ValueError as e:
        return JSONResponse({'error': str(e)}, 400)
    if est['image'] and j.get('approve') is not True:
        return JSONResponse({'need_approval': True, 'estimate': est})
    key, s, err = _gd_need(c)
    if est['image'] and (not key or not s['image_model']):
        return JSONResponse({'error': err or 'Gemini 이미지 모델을 골라 주세요'}, 400)
    params = j.get('params') if isinstance(j.get('params'), dict) else {}
    try:
        job = ist.run_batch(ids, op, params, conn, key, s['image_model'])
    except RuntimeError as e:
        return JSONResponse({'error': str(e)}, 409)
    if est['image']:
        db.log(c, 'INFO', 'gimage', f"AI 이미지 {ist.OPS[op][0]} {len(ids)}장 승인 실행")
    return JSONResponse({'ok': True, 'job': job})


def gimage_for_agent(c, product_id):
    """AI 작업 도구: 상품 사진을 이미지 작업실 보관함에 넣기만 (무료). 유료 편집은 사장님이 화면에서 승인."""
    p = db.get(c, int(product_id))
    if not p:
        raise ValueError('상품을 찾을 수 없어요')
    files = [(x.name, x.read_bytes()) for x in _photo_paths(p.get('images') or [])]
    rows = ist.upload(files, ist.safe_group(p.get('coupang_name') or p.get('keyword') or p['sku']))
    return {'ok': True, 'url': '/gimage', 'photos': len(rows),
            'note': '보관함에 넣었어요. 배경·모델 착용 등 AI 편집은 유료라 사장님이 /gimage 에서 사진을 고르고 [승인]을 눌러야 해요. 해상도·비율·문구 넣기는 무료.'}


ag.HOOKS['image_studio'] = gimage_for_agent


# ═══════════════════════════════════════════════ ☁️ 원격 화면 (v120) — 서버 안 클라우드 크롬을 휴대폰으로 보며 조종 · AI도 같은 크롬 사용
from fastapi.responses import Response  # noqa: E402
from . import cloudbrowser as cb  # noqa: E402


@app.get('/cloud')
def cloud_page(request: Request, msg: str = ''):
    return page('cloud.html', ws_on='/cloud', msg=msg, enabled=cb.enabled(), chrome=bool(cb.find_chrome()), sites=cb.SITES, keys=list(cb.KEYS))


def _cb_guard(request):
    if not _local(request):
        return JSONResponse({'error': '이 PC 또는 로그인한 서버에서만 쓸 수 있어요'}, 403)
    if not cb.enabled():
        return JSONResponse({'error': '원격 화면이 꺼져 있어요 (SHOP_CLOUD_BROWSER=0)'}, 400)
    return None


@app.get('/cloud/api/shot')
def cloud_shot(request: Request, q: int = 60):
    bad = _cb_guard(request)
    if bad:
        return bad
    try:
        data = cb.B.screenshot(max(20, min(int(q), 85)))
    except Exception as e:  # noqa: BLE001
        return JSONResponse({'error': str(e)[:300]}, 500)
    return Response(data, media_type='image/jpeg', headers={'Cache-Control': 'no-store'})


@app.get('/cloud/api/info')
def cloud_info(request: Request):
    bad = _cb_guard(request)
    if bad:
        return bad
    if not cb.B.running():
        return JSONResponse({'running': False, 'view': cb.B.view, 'size': cb.VIEWS[cb.B.view][:2]})
    return JSONResponse(dict(cb.B.info(), tabs=cb.B.tabs()))


@app.post('/cloud/api/act')
def cloud_act(request: Request, j: dict):
    """사장님이 원격 화면에서 직접 하는 조작 (사람이 누르는 것이라 승인 카드 없음)."""
    bad = _cb_guard(request)
    if bad:
        return bad
    a, B = str(j.get('act') or ''), cb.B
    try:
        if a == 'start':
            B.start()
        elif a == 'stop':
            B.stop()
            return JSONResponse({'ok': True, 'running': False})
        elif a == 'open':
            B.navigate(j.get('url'))
        elif a == 'click':
            B.click(j['x'], j['y'], 2 if j.get('double') else 1)
        elif a == 'type':
            B.type_text(str(j.get('text') or ''))
        elif a == 'key':
            B.key(str(j.get('key')))
        elif a == 'scroll':
            B.scroll(int(j.get('dy') or 500), j.get('x'), j.get('y'))
        elif a == 'back':
            B.history(-1)
        elif a == 'forward':
            B.history(1)
        elif a == 'reload':
            B.reload()
        elif a == 'view':
            B.set_view(str(j.get('view')))
        elif a == 'new_tab':
            B.new_tab(j.get('url') or 'https://www.naver.com/')
        elif a == 'close_tab':
            B.close_tab()
        elif a == 'switch':
            B.switch(str(j.get('tab')))
        elif a == 'dialog':
            B.answer_dialog(bool(j.get('accept')), str(j.get('text') or ''))
        else:
            return JSONResponse({'error': '알 수 없는 조작'}, 400)
    except (ValueError, KeyError) as e:
        return JSONResponse({'error': str(e)[:300]}, 400)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({'error': str(e)[:300]}, 500)
    return JSONResponse(dict(B.info(), ok=True))


def imspeed_for_agent(c, kind):
    """AI 도구: 구매 목록 → 아이엠스피드 엑셀(.xls)을 서버에 저장하고 경로를 돌려줌 (원격 화면에서 올림)."""
    recv = (db.get_setting(c, 'imspeed_v106', {}) or {}).get('recv') or {}
    items = _ims_items(c, _buy_rows(c))
    if not items:
        return {'error': '🛒 구매 목록이 비었어요. 먼저 구매 목록에 상품·수량을 넣어 주세요.'}
    head, rows, probs = ims.build_rows(items, recv, kind)
    if probs:
        return {'error': '엑셀을 못 만들었어요 → ' + ' · '.join(probs[:6]), 'fix': '/buy#imspeed 화면에서 빠진 칸을 채워 주세요'}
    data = ims.to_xls(head, rows, ims.NOTE_BUY if kind == 'buy' else ims.NOTE_SHIP)
    d = Path(MEDIA) / 'imspeed'
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"imspeed_{kind}_{rows[0][1]}.xls"
    f.write_bytes(data)
    db.log(c, 'info', '아이엠스피드 엑셀', f"AI 작업용 {len(rows)}줄 · 신청번호 {rows[0][1]}")
    return {'ok': True, 'file': str(f.resolve()), 'rows': len(rows), 'order_no': rows[0][1], 'kind': '구매대행' if kind == 'buy' else '배송대행'}


ag.HOOKS['imspeed_xls'] = imspeed_for_agent


def edit_video_for_agent(c, a):
    """AI 도구: 대본 → 영상 짜집기 (무료 FFmpeg)."""
    from . import clipedit as ce
    ratio = a.get('ratio') if a.get('ratio') in vs.SIZES else 'shorts'
    scenes = [x for x in (a.get('scenes') or []) if isinstance(x, dict) and x.get('file')]
    if not scenes:
        lines = [t for t in str(a.get('script') or '').splitlines() if t.strip()]
        scenes = ce.auto_scenes(lines, a.get('files') or [])
    if not scenes:
        return {'error': '대본(script)과 영상·사진 파일(files)이 필요해요.'}
    mp = (VDIR / 'music' / Path(str(a.get('music') or '')).name) if a.get('music') else None
    name = f"edit_{vs.safe_name(a.get('title') or 'video')}_{ratio}_{vs.stamp()}.mp4"
    r = ce.make(scenes, VDIR / name, ratio, mp if mp and mp.exists() else None, bool(a.get('keep_audio')))
    if r.get('ok'):
        r['url'] = '/video/file/' + name
        r.pop('path', None)
        db.log(c, 'info', '영상', f"대본 영상 {r['scenes']}장면 {r['seconds']}초")
    return r


ag.HOOKS['edit_video'] = edit_video_for_agent


# ═══════════════════════════════════════════════ ⬆ 최신 버전 (v120) — 버튼 한 번으로 GitHub 최신 프로그램 받기 (상품·설정·키는 그대로)
UPDATE = {'state': '', 'msg': ''}
UPDATE_URL = os.environ.get('SHOP2_UPDATE_URL', 'https://codeload.github.com/royunjee/--/zip/refs/heads/main')
_KEEP = {'media', '.venv', 'logs', 'cloudbrowser', '.git', '__pycache__', 'captures_chinaggook', 'tests'}


def _do_update():
    import io as _i
    import shutil
    import subprocess
    import sys
    import zipfile as _z
    import requests
    try:
        UPDATE.update(state='run', msg='최신 프로그램 내려받는 중…')
        r = requests.get(UPDATE_URL, timeout=120)
        r.raise_for_status()
        z = _z.ZipFile(_i.BytesIO(r.content))
        top = z.namelist()[0].split('/')[0]
        if not any(n.startswith(top + '/shop2/web.py') for n in z.namelist()):
            raise RuntimeError('받은 파일이 쇼핑몰 프로그램이 아니에요')
        n = 0
        for info in z.infolist():
            rel = info.filename[len(top) + 1:]
            if not rel or info.is_dir():
                continue
            parts = rel.split('/')
            if parts[0] in _KEEP or rel.endswith(('.sqlite3', '.json')) and '/' not in rel:
                continue
            dst = BASE / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(dst, 'wb') as out:
                shutil.copyfileobj(src, out)
            n += 1
        UPDATE.update(msg=f'파일 {n}개를 바꿨어요. 부품 확인 중…')
        req = BASE / ('requirements_windows.txt' if os.name == 'nt' else 'requirements.txt')
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--disable-pip-version-check', '-r', str(req)], timeout=900)
        if os.environ.get('SHOP2_LOOP') == '1':
            UPDATE.update(state='restart', msg='다시 켜는 중… 10초 뒤 화면이 새로 열려요.')
            threading.Timer(1.5, lambda: os._exit(0)).start()
        else:
            UPDATE.update(state='done', msg='다 받았어요. 프로그램 창을 닫고 다시 켜 주세요 (바탕화면 [쇼핑몰켜기]).')
    except Exception as e:  # noqa: BLE001
        UPDATE.update(state='error', msg='최신 버전 받기 실패: ' + str(e)[:200])


@app.post('/api/update')
async def update_start(request: Request):
    if os.environ.get('SHOP_SERVER') == '1':
        return JSONResponse({'state': 'error', 'msg': '인터넷 서버는 GitHub에 올리면 자동으로 바뀌어요.'})
    if not _local(request):
        return JSONResponse({'state': 'error', 'msg': '이 PC에서만 할 수 있어요.'}, 403)
    if UPDATE['state'] != 'run':
        threading.Thread(target=_do_update, daemon=True).start()
        UPDATE.update(state='run', msg='시작했어요…')
    return JSONResponse(UPDATE)


@app.get('/api/update')
async def update_status():
    return JSONResponse(dict(UPDATE, version=APP_VERSION))
