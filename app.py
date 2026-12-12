from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

import basket
import chinaggook as cg
import coupang_api as cp
import detailpage as dp
import domeggook as dg
import fruit
import imspeed
import keystore
import kwlab
import conn
import sys
import compare
import cs
import orders_cg
import order_queue
import rocketgrowth as rg
import autopilot as ap
import collected
import gpt
import perf
import pipeline
import runlog
import ui
import discover
import quota
import status
import menus
import profit as pf
import coupang_upload as cu
import kwimport as kwi
import naver_ad as nad
import recommend as rc
import shop_core as core
import sourcing as src

st.set_page_config(page_title='쇼핑몰 자동화', page_icon='🛒', layout='wide')
st.markdown(ui.CSS, unsafe_allow_html=True)
try:   # 크롬 자동 번역이 한국어 화면을 망가뜨리지 않게: 문서 언어를 ko로, 번역 끄기
    import streamlit.components.v1 as _cv1
    _cv1.html('<script>try{const d=window.parent.document;d.documentElement.lang="ko";d.documentElement.setAttribute("translate","no");'
              'd.documentElement.classList.add("notranslate");if(!d.querySelector(\'meta[name="google"]\')){const m=d.createElement("meta");'
              'm.name="google";m.content="notranslate";d.head.appendChild(m);}}catch(e){}</script>', height=0)
except Exception:  # noqa: BLE001
    pass
MARKETS = ['쿠팡', '네이버 스마트스토어', 'G마켓', '옥션', '11번가', '오늘의집']
DB = Path(__file__).parent / 'products.json'
SRC_DB = Path(__file__).parent / 'sourcing.json'
SETTINGS = Path(__file__).parent / 'settings.json'
QUOTES_DB = Path(__file__).parent / 'fruit_quotes.json'
BASKET_DB = Path(__file__).parent / 'basket.json'
READY_DB = Path(__file__).parent / 'ready_products.json'
WORK_DB = Path(__file__).parent / 'detail_work.json'
PRICES_DB = Path(__file__).parent / 'market_prices.json'
TODAY_DB = Path(__file__).parent / 'today.json'
KW_DB = Path(__file__).parent / 'keywords_imported.json'
SUPPLY_DB = Path(__file__).parent / 'supply_finds.json'
LAB_DB = Path(__file__).parent / 'keyword_lab.json'
UPLOAD_LOG = Path(__file__).parent / 'coupang_uploads.json'
USAGE_DB = Path(__file__).parent / 'api_usage.json'
HISTORY_DB = Path(__file__).parent / 'top20_history.json'
RUN_LOG = Path(__file__).parent / 'automation_log.json'
COLLECT_DB = Path(__file__).parent / 'collected_products.json'
JOBS_DB = Path(__file__).parent / 'autopilot_jobs.json'
GPT_SPEND = Path(__file__).parent / 'gpt_spend.json'
RANKS_DB = Path(__file__).parent / 'ranks.json'
PERF_DB = Path(__file__).parent / 'perf_data.json'
IMG_DIR = Path(__file__).parent / 'ai_images'
CARDS_DB = Path(__file__).parent / 'coupang_cards.json'
ORDERS_DB = Path(__file__).parent / 'chinaggook_orders.json'
QUEUE_DB = Path(__file__).parent / 'order_queue.json'   # 차이나꾹 대량 신청 대기열 (확장이 bridge로 담음)
CONCEPTS = {   # 🎨 상세페이지 컨셉 기본 틀 (사장님이 고쳐 쓰고 확정)
    '깔끔·신뢰형': '흰 배경에 핵심 장점 3가지 → 소재·사이즈 표 → 사용 장면 → 배송·교환 안내 순서. 과장 없이 담백한 문장.',
    '감성 라이프스타일형': '첫 화면에 사용 장면과 감성 한 줄 → 이런 분께 추천 → 디테일 설명 → 소재·사이즈 → 관리 방법. 부드럽고 따뜻한 말투.',
    '가성비·실속형': '첫 화면에 가격 대비 장점 → 구성품·수량 한눈에 → 고르는 기준(사실만) → 사이즈·소재 → 배송 안내. 짧고 명확하게.',
    '문제 해결형': '첫 화면에 고객이 겪는 불편 → 이 상품이 해결하는 방법 → 사용 방법 단계 → 소재·사이즈 → 자주 묻는 질문. 공감하는 말투.',
    '프리미엄형': '여백 많은 구성, 소재·마감 디테일 강조 → 스타일링 제안 → 사이즈·관리 → 구매 안심 안내. 절제되고 고급스러운 말투.',
}
RG_DB = Path(__file__).parent / 'rocketgrowth.json'
CS_DB = Path(__file__).parent / 'cs_inquiries.json'
TESTS_DB = Path(__file__).parent / 'connection_tests.json'
BACKUP_DIR = Path(__file__).parent / 'backups'
OPS_DB = Path(__file__).parent / 'ops_snapshot.json'

if st.session_state.get('_goto'):   # 다른 화면의 버튼이 보낸 이동 요청
    _g = st.session_state.pop('_goto')
    if _g == menus.ADVANCED:
        st.session_state['show_adv'] = True
    st.session_state['nav_menu'] = _g
st.sidebar.markdown('### 🛒 쇼핑몰 자동화')
_show_adv = st.sidebar.checkbox('📂 전체 기능 보기 (고급)', key='show_adv')
_menu_list = list(menus.MAIN) + ([menus.ADVANCED] if _show_adv else [])
if st.session_state.get('nav_menu') not in _menu_list:
    st.session_state['nav_menu'] = _menu_list[0]
menu = st.sidebar.radio('메뉴', _menu_list, key='nav_menu', label_visibility='collapsed')
if src.load_settings(SETTINGS).get('run_mode') != 'live':
    st.sidebar.warning('🧪 테스트 모드 — 쿠팡 등록·CS 답변을 실제로 보내지 않아요 (🔌 자동 연결 센터에서 실제 실행으로 전환)')
else:
    st.sidebar.success('🚀 실제 실행 모드')
if (Path.home() / 'Library/LaunchAgents/com.shopauto.site.plist').exists():
    st.sidebar.caption('🌐 내 맥 전용 사이트 · http://localhost:8501 · 맥 로그인 때 자동 실행')
_subs = menus.MAIN.get(menu) or menus.advanced_pages()
if st.session_state.get('_goto_sub') in _subs:
    st.session_state['sub_' + menu] = st.session_state.pop('_goto_sub')
st.markdown(ui.header(menu.split(' ', 1)[1], menus.MAIN_DESC.get(menu, '이전 버전의 모든 화면 (기능은 그대로)')), unsafe_allow_html=True)
if menu == menus.ADVANCED:
    page = st.selectbox('화면 고르기', _subs, key='sub_' + menu)
else:
    page = st.radio('세부 화면', _subs, horizontal=True, key='sub_' + menu, label_visibility='collapsed') if len(_subs) > 1 else _subs[0]


def key_box(title, service, names, labels, help_md):
    """키를 한 번만 넣으면 키체인에 저장되는 공통 칸."""
    have = all(keystore.get(service, n) for n in names)
    with st.expander(f'🔐 {title} 키 저장 (처음 한 번만)', expanded=not have):
        st.markdown(help_md)
        if not keystore.available():
            st.info('키체인 저장은 Mac에서만 됩니다.')
            return have
        with st.form(f'kb_{service}', clear_on_submit=True):
            vals = {n: st.text_input(l, type='password') for n, l in zip(names, labels)}
            ok = st.form_submit_button('키체인에 저장')
        if ok:
            try:
                keystore.save(service, vals)
                st.rerun()
            except (ValueError, RuntimeError) as e:
                st.error(str(e))
        if have and st.button(f'저장된 {title} 키 지우기', key=f'kdel_{service}'):
            keystore.delete(service, names)
            st.rerun()
    return have


from contextlib import nullcontext as ctx_none


def get_rate():
    """오늘 위안 환율 (자동). 실패하면 직접 입력 칸."""
    if 'cny_rate' not in st.session_state:
        st.session_state['cny_rate'] = src.fetch_cny_krw()
    fx = st.session_state['cny_rate']
    if fx:
        st.caption(f'오늘 환율 자동 적용: ¥1 = {fx[0]:,.2f}원 ({fx[2]}, 기준일 {fx[1]})')
        return fx[0]
    return st.number_input('환율을 자동으로 못 가져왔어요. 직접 입력 (¥1 = ?원)', min_value=1.0, value=195.0, step=1.0)


try:
    rows = core.load_rows(DB)
except core.CorruptDBError as e:
    st.error(str(e) + ' 새 후보를 저장하면 빈 목록에서 다시 시작합니다. 백업 파일은 그대로 남아 있습니다.')
    rows = []

def limits():
    S0 = src.load_settings(SETTINGS)
    return {'naver_ad': S0['limit_naver_ad'], 'coupang_api': S0['limit_coupang_api'], 'chrome_tabs': S0['limit_chrome_tabs']}


def creds_for(sid):
    if sid == 'naver_ad':
        return nad.credentials()
    if sid in ('coupang', 'rocketgrowth'):
        return cp.credentials()
    sv = conn.SERVICES[sid]
    vals = [keystore.get(sv['service'], k) for k in sv['keys']]
    return vals if all(vals) else None


def status_ctx():
    S0 = src.load_settings(SETTINGS)
    prices0 = rc.load_prices(PRICES_DB)
    try:
        dgk = bool(dg.api_key())
    except Exception:  # noqa: BLE001
        dgk = False
    return {'naver': bool(nad.credentials()), 'coupang': bool(cp.credentials()), 'dg': dgk,
            'coupang_ok': bool(st.session_state.get('coupang_ok')) or cu.tested_ok(cu.load_log(UPLOAD_LOG)),
            'template': bool(S0.get('chinaggook_search_url')), 'supply_seen': bool(cg.load_supply(SUPPLY_DB)),
            'price_seen': any(v.get('출처') == '쿠팡 분석' for v in prices0.values()),
            'upload_ok': cu.tested_ok(cu.load_log(UPLOAD_LOG)), 'auto_price': bool(S0.get('today_auto_price')),
            'gpt': gpt_ready(S0)[0], 'collect_seen': bool(collected.load(COLLECT_DB)),
            'rank_seen': bool(perf.load_ranks(RANKS_DB)), 'orders_ok': any(r['job'] == 'orders' and r['성공'] for r in runlog.load(RUN_LOG)),
            'cs_auto': bool(S0.get('cs_auto')), 'live': S0.get('run_mode') == 'live',
            'cs_ok': any(r['job'] == 'cs' and r['성공'] and '수동 발송 완료' in r.get('내용', '') for r in runlog.load(RUN_LOG)),
            'openai_key': bool(gpt.api_key()), 'ai_provider': S0.get('ai_provider') or 'gemini', 'ai_key': bool(gpt.provider_key(S0.get('ai_provider') or 'gemini')),
            'ai_free': (S0.get('ai_provider') or 'gemini') == 'gemini' and S0.get('gemini_tier', 'free') == 'free', 'claude': bool(creds_for('claude')), 'smartstore': bool(creds_for('smartstore')), 'gemini': bool(creds_for('gemini')),
            'tests': conn.load(TESTS_DB)}


try:
    _c = status_ctx()
    st.sidebar.caption('연결 상태 — 네이버 ' + ('🟢' if _c['naver'] else '🔴 미연결') + ' · 쿠팡 ' + ('🟢' if _c['coupang'] else '🔴 미연결')
                       + ' · 차이나꾹 ' + ('🟢' if _c['supply_seen'] else '🟡 미검증' if _c['template'] else '🔴 미연결')
                       + '  (자세히: 🔌 자동 연결 센터)')
except Exception:  # noqa: BLE001
    pass


LEGACY_PAGE = {'⚡ 원클릭 작업실': '⚡ 상품 자동화 작업실', '🔎 오늘의 상품 발굴': '🏆 오늘의 수익상품 TOP 20',
               '🛒 차이나꾹 소싱센터': '🛒 주문 바구니', '🚀 마켓 상품 등록': '🚀 쿠팡 등록 (승인 후 업로드)',
               '✍️ AI 상세페이지 제작': '🔑 GPT 연결 · 예산', '🔬 전문 키워드 분석': '🔬 키워드 분석실', '🏠 홈 대시보드': '🏠 홈 대시보드',
               '💰 실전 순이익 계산': '💰 실전 순이익 계산기', '⚙️ 자동화 설정 및 실행 기록': '⚙️ 자동화 설정 · 실행 기록'}


def go(target, sub=None):
    """다른 화면으로 이동. target = 메뉴 이름(예전 이름도 됨) 또는 화면 이름."""
    page_t = sub or LEGACY_PAGE.get(target) or (menus.MAIN[target][0] if target in menus.MAIN else target)
    st.session_state['_goto'] = menus.menu_of(page_t) or target
    st.session_state['_goto_sub'] = page_t
    st.rerun()


def open_bg(urls, by_user=False):
    """크롬에서 뒤로 탭 열기 (확장이 읽고 스스로 닫음). Mac에서만. 하루 한도 적용 + 실행 기록.
    by_user=True: 사장님이 상품 하나를 직접 누른 것 (3개 이하) → 한도가 차도 열어 줌 (사람이 검색하는 것과 같음)."""
    import subprocess, sys as _sys, time as _t
    if _sys.platform != 'darwin' or not urls:
        if urls:
            runlog.record(RUN_LOG, 'open_tabs', 0, len(urls), ['Mac이 아니라서 크롬 탭을 열 수 없음'])
        return False
    room = quota.left(USAGE_DB, 'chrome_tabs', limits())
    if by_user and len(urls) <= 3:
        room = max(room, len(urls))
    if room <= 0:
        runlog.record(RUN_LOG, 'open_tabs', 0, len(urls), ['크롬 자동 검색 탭 하루 한도 초과'])
        st.warning(f"크롬 자동 검색 탭 오늘 한도({limits().get('chrome_tabs')}개)를 다 썼어요 — 차이나꾹이 막지 않도록 정해 둔 개수예요 (무료). "
                   "상품 하나씩 [🔎 차이나꾹]은 계속 돼요. 한도는 ⚙️ 자동화 설정 · 실행 기록 → 📞 API 사용량에서 올릴 수 있어요.")
        return False
    urls = urls[:room]
    try:
        quota.use(USAGE_DB, 'chrome_tabs', len(urls), limits())
    except quota.QuotaExceeded:
        if not by_user:
            raise
    bar = st.progress(0) if hasattr(st, 'progress') else None
    for i, u in enumerate(urls):
        subprocess.Popen(['open', '-g', '-a', 'Google Chrome', u])
        _t.sleep(3)
        if bar:
            bar.progress((i + 1) / len(urls))
    _t.sleep(4)
    runlog.record(RUN_LOG, 'open_tabs', len(urls), 0, detail=f'탭 {len(urls)}개 (결과는 확장 수신 기록 참고)')
    return True


def check_urls(kw_names, S0, prices0):
    tmpl0 = S0.get('chinaggook_search_url') or ''
    sup = cg.load_supply(SUPPLY_DB)
    urls = [cg.search_url(tmpl0, k) for k in kw_names if tmpl0 and not cg.supply_for(sup, k, today_only=True)]
    if S0.get('coupang_auto_tabs'):
        urls += [src.coupang_search_url(k) + '#sd-auto' for k in kw_names if not rc.price_for(prices0, k)]
    return [u for u in urls if u][:40]


def run_discovery(S0, prices0, saved_cats0):
    """오늘의 키워드 자동 발굴 → 분석 목록 저장 + 실행 기록. 반환 키워드 수."""
    imported = load_tool_rows()
    if S0['discover_auto']:
        kws_new, notes = discover.daily_keywords(
            nad.credentials(), imported, LAB_DB, nad.keyword_stats,
            quota_fn=lambda: quota.use(USAGE_DB, 'naver_ad', 1, limits()),
            n_cats=int(S0['discover_cats']), per_cat=int(S0['discover_per_cat']))
        kerr = []
        st.session_state['disc_notes'] = notes
        fails = [n for n in notes if '실패' in n]
    else:
        kws_new, kerr = cg.auto_keywords(saved_cats0, nad.credentials(), imported, prices0, per_cat=3)
        fails = kerr
    cg.save_plan(TODAY_DB, kws_new, kerr)
    runlog.record(RUN_LOG, 'discover', len(kws_new), len(fails), fails,
                  f"{sum(1 for k in kws_new if k.get('데이터 상태', '실데이터').startswith('실데이터'))}개 실데이터")
    return len(kws_new)


def today_rows(S0, prices0):
    plan0 = rc.load_today(TODAY_DB) or {}
    if plan0.get('source') != 'chinaggook':
        return [], [], [], plan0
    r0, ns0, np0 = cg.build_rows(plan0.get('keywords') or [], cg.load_supply(SUPPLY_DB), prices0, S0)
    return r0, ns0, np0, plan0


MY_SORTS = {'비싼 순': lambda r: -(r.get('총원가') or 0), '싼 순': lambda r: r.get('총원가') or 0,
            '마진 높은 순': lambda r: -(r.get('마진율(%)') or -999), '점수 높은 순': lambda r: -(r.get('총점') or 0)}


def my_list_rows(S0, prices0):
    """📝 내 찾기 목록 → 차이나꾹 검색 결과로 만든 상품 줄 (가격 조건·정렬 적용). 반환 (rows, 아직 안 찾은 키워드)."""
    kws0 = [{'키워드': k, '출처': '내 목록'} for k in (S0.get('my_list') or [])]
    r0, no_sup, _ = cg.build_rows(kws0, cg.load_supply(SUPPLY_DB), prices0, S0)
    floor = int(S0.get('my_price_min') or 0)
    r0 = [r for r in r0 if (r.get('총원가') or 0) >= floor]
    r0.sort(key=MY_SORTS.get(S0.get('my_sort'), MY_SORTS['비싼 순']))
    return r0, no_sup


def my_list_section(S0, prices0, started0, bulk0):
    """🎯 보드 맨 위: 내가 정한 상품 목록 → [🔎 차이나꾹에서 찾기](자동으로 정보 읽기) → 결과에서 [⚡ 시작]. 쿠팡 탭은 열지 않음."""
    st.markdown(ui.section('📝 내 찾기 목록 → 차이나꾹', '찾고 싶은 상품을 적어 두면 차이나꾹에서 자동으로 검색해 이름·가격·최소수량을 읽어 와요. '
                           '쿠팡은 열지 않아요.'), unsafe_allow_html=True)
    with st.expander('⚙️ 목록·가격 조건 설정', expanded=not S0.get('my_list')):
        lt = st.text_area('찾을 상품 (한 줄에 하나)', '\n'.join(S0.get('my_list') or []), height=120, key='my_list_txt',
                          placeholder='예)\n캠핑 의자\n원목 수납장\n전동 마사지건')
        m1, m2 = st.columns(2)
        pmin = m1.number_input('최소 원가 (원) — 높은 금액 상품만 보기', min_value=0, step=1000, value=int(S0.get('my_price_min') or 0), key='my_pmin')
        srt = m2.selectbox('정렬', list(MY_SORTS), index=list(MY_SORTS).index(S0.get('my_sort')) if S0.get('my_sort') in MY_SORTS else 0, key='my_sort')
        if st.button('💾 목록 저장', key='my_save'):
            S0['my_list'] = list(dict.fromkeys(x.strip() for x in (lt or '').splitlines() if x.strip()))[:50]
            S0['my_price_min'], S0['my_sort'] = int(pmin), srt
            src.save_settings(SETTINGS, S0)
            st.success(f"{len(S0['my_list'])}개 저장했어요.")
            st.rerun()
    if not S0.get('my_list'):
        st.caption('목록이 비어 있어요. 위 설정에 찾을 상품을 적고 저장하세요.')
        return
    if not S0.get('chinaggook_search_url'):
        st.warning('차이나꾹 검색 주소가 아직 없어요. 🔌 자동 연결 센터 → 차이나꾹에서 한 번만 등록하면 자동 검색돼요.')
        if st.button('🔌 차이나꾹 검색 주소 등록하기', key='my_cg_setup'):
            st.session_state['open_service'] = 'chinaggook'
            go('🔌 자동 연결 센터', '🔌 자동 연결 센터')
        return
    rows0, no_sup = my_list_rows(S0, prices0)
    c1, c2 = st.columns(2)
    if c1.button(f'🔎 아직 안 찾은 {len(no_sup)}개 차이나꾹에서 자동 검색', type='primary', disabled=not no_sup, key='my_all'):
        if open_bg([cg.search_url(S0['chinaggook_search_url'], k) for k in no_sup]):
            st.success('차이나꾹 검색 탭을 뒤에서 열어 정보를 읽고 있어요. 잠시 후 [🔄 결과 새로고침]을 누르세요.')
        else:
            st.warning('자동 검색은 맥의 크롬(쇼핑몰 도우미 확장)에서만 돼요.')
    if c2.button('🔄 결과 새로고침', key='my_refresh'):
        st.rerun()
    for k in S0['my_list']:
        mine = [r for r in rows0 if r['키워드'] == k][:5]
        with st.container(border=True):
            h1, h2 = st.columns([4, 1])
            h1.markdown(f"**{ui.e(k)}** · " + (f'{len(mine)}개 (조건 통과)' if mine else ('검색 전' if k in no_sup else '조건에 맞는 상품 없음')))
            if h2.button('🔎 차이나꾹', key='my_one_' + k):
                if not open_bg([cg.search_url(S0['chinaggook_search_url'], k)], by_user=True):
                    st.link_button('차이나꾹에서 열기 ↗', cg.search_url(S0['chinaggook_search_url'], k) + '&stay=1')
            for r in mine:
                g1, g2, g3 = st.columns([1, 4, 2])
                if r.get('사진'):
                    g1.image(r['사진'])
                sell_t = f"{r['판매가']:,}원 (시세)" if r.get('판매가') else (f"{r['목표이익 판매가']:,}원 이상 (목표 이익 기준)" if r.get('목표이익 판매가') else '미정')
                g2.markdown(f"{ui.e(r['상품명'][:60])}<br><span style='font-size:12px;color:#64748b'>원가 <b>{(r.get('총원가') or 0):,}원</b> · "
                            f"판매가 {sell_t} · 최소수량 {ui.e(r.get('MOQ'))}</span>", unsafe_allow_html=True)
                g3.link_button('차이나꾹 상품 보기 ↗', r['주소'])
                if r['주소'] in started0:
                    g3.caption('✅ 시작함')
                elif g3.button('⚡ 시작', key='my_go_' + r['주소'], type='primary'):
                    start_autopilot([r], S0, prices0)
                    st.rerun()


def send_to_sourcing(chosen):
    return basket.add(BASKET_DB, [{'출처': '차이나꾹 1688상품관(오늘의 추천)', '상품명': r['상품명'], '공급가(원)': r['총원가'],
                                   '판매가(원)': r['판매가'] or '', '1개당 순이익': r['1개당 순이익'] or '',
                                   '마진율(%)': r['마진율(%)'] or '', '주문 링크': r['주소'], '1688 원본': r.get('원본', ''), '키워드': r['키워드'],
                                   '추천 구매처': r['추천 구매처'], '점수': r['총점'], '분류': r['분류'],
                                   '대표 이미지': r.get('사진') or ''} for r in chosen])


AI_USAGE = Path(__file__).parent / 'ai_usage.json'


def ai_args(S0):
    """지금 고른 글쓰기 AI: (공급사, 키, 모델, 무료 여부)."""
    pv = S0.get('ai_provider') or 'gemini'
    model = {'gemini': S0.get('gemini_model'), 'claude': S0.get('claude_model'), 'openai': S0.get('gpt_text_model')}.get(pv)
    free = pv == 'gemini' and S0.get('gemini_tier', 'free') == 'free'
    return pv, gpt.provider_key(pv), model, free


def gpt_ready(S0):
    """AI 글쓰기 가능? Gemini 무료 = 키만 있으면 됨 / 유료(GPT·Claude·Gemini 유료) = 키 + 사장님이 켬 + 예산 남음."""
    pv, key, model, free = ai_args(S0)
    name = gpt.PROVIDERS[pv]['이름']
    if not key:
        return False, f'{name} 키 없음 (🔌 자동 연결 센터)'
    if free:
        return True, f'{name} 무료 구간 · 모델 {model}'
    if not S0.get('gpt_enabled'):
        return False, f'{name} 유료 사용이 꺼져 있음 (AI 글쓰기 연결에서 켜기)'
    left = int(S0['gpt_budget_krw']) - gpt.spent(GPT_SPEND)
    if left < int(S0['gpt_text_krw']):
        return False, f'이번 달 예산 부족 (남은 {left:,}원)'
    return True, f'{name} 사용 가능 · 이번 달 {gpt.spent(GPT_SPEND):,}/{int(S0["gpt_budget_krw"]):,}원'


def ai_write(S0, kind, fn):
    """AI 호출 공통: 유료면 예산 차감 → 호출 → 실제 토큰 기록 → 실행 기록."""
    pv, key, model, free = ai_args(S0)
    cost = 0 if free else int(S0['gpt_text_krw'])
    if cost:
        gpt.charge(GPT_SPEND, cost, int(S0['gpt_budget_krw']))
    try:
        out = fn(key, model, pv, free)
        gpt.record_usage(AI_USAGE, cost)
        if gpt.PICKED.get('gemini') and pv == 'gemini' and gpt.PICKED['gemini'] != S0.get('gemini_model'):   # 단종 모델 → 새 모델 저장
            S0['gemini_model'] = gpt.PICKED['gemini']
            S_save = src.load_settings(SETTINGS)
            S_save['gemini_model'] = S0['gemini_model']
            src.save_settings(SETTINGS, S_save)
        runlog.record(RUN_LOG, 'gpt', 1, 0, detail=f"{gpt.PROVIDERS[pv]['이름']} {kind} · 토큰 {gpt.LAST_USAGE.get('입력 토큰')}/{gpt.LAST_USAGE.get('출력 토큰')}")
        return out
    except gpt.GPTError as e:
        runlog.record(RUN_LOG, 'gpt', 0, 1, [str(e)], kind)
        raise


def save_ready_row(row):
    try:
        ready = core.load_rows(READY_DB) if READY_DB.exists() else []
    except core.CorruptDBError:
        ready = []
    ready = [r for r in ready if r.get('id') != row['id']] + [row]
    core.save_rows(READY_DB, ready)


def naver_for(keyword):
    """키워드 분석용 네이버 자료: 7일 안 저장본 → 없으면 공식 API 1회 (한도 적용). 키 없으면 []."""
    import json as _json
    lab = {}
    if LAB_DB.exists():
        try:
            lab = _json.loads(LAB_DB.read_text(encoding='utf-8'))
        except ValueError:
            lab = {}
    rec = lab.get(kwlab.norm(keyword))
    from datetime import date as _d, timedelta as _td
    if rec and rec.get('date', '') >= (_d.today() - _td(days=7)).isoformat():
        return rec['rows']
    creds = nad.credentials()
    if not creds:
        return []
    try:
        quota.use(USAGE_DB, 'naver_ad', 1, limits())
        rows0 = nad.keyword_stats([keyword], creds)
        kwlab.save(LAB_DB, keyword, rows0)
        return rows0
    except Exception:  # noqa: BLE001
        return []


def profit_info(job, col, S0, prices0):
    cny = (col or {}).get('cny') or (round(col['krw'] / float(S0['cg_rate']), 2) if (col or {}).get('krw') else None) \
        or job['목록 정보'].get('1688가(¥)')
    mp = rc.price_for(prices0, job['키워드']) or {}
    sell = job.get('판매가_확정') or mp.get('판매가')
    if not cny:
        return {'판매가': sell, '원가 근거': '가격 미확인'}
    goods = cg.agent_goods(float(cny), 'chinaggook', S0)
    dom = float(S0['rg_krw']) if S0['use_rg'] else float(S0['domestic_krw'])
    out = {'판매가': sell, '판매가 근거': ('사장님 확정' if job.get('판매가_확정') else f"쿠팡 시세 {mp.get('date', '')}") if sell else '쿠팡 시세 미확인',
           '1688가(¥)': cny, '상품 원가(관부가세 포함)': goods, '국제배송': int(S0['intl_krw']),
           '물류(로켓그로스)' if S0['use_rg'] else '국내 배송': int(dom), '반품·불량': int(S0['return_krw']), '광고비': int(S0['ad_krw']),
           '기타': int(S0['extra_krw']), '수수료율(%)': S0['fee_pct'], '원가 근거': '차이나꾹 상세 수집' if col else '검색 목록 가격',
           '손익분기 판매가': pf.price_for_target(goods, S0['intl_krw'], dom, S0['fee_pct'], S0['extra_krw'], S0['return_krw'], S0['ad_krw'],
                                             int(S0['vat_mode']), target_profit=0),
           '목표이익 판매가': pf.price_for_target(goods, S0['intl_krw'], dom, S0['fee_pct'], S0['extra_krw'], S0['return_krw'], S0['ad_krw'],
                                             int(S0['vat_mode']), target_profit=S0['target_profit'])}
    if sell:
        r = pf.from_settings(sell, goods, S0)
        out.update({'판매 수수료': r['판매 수수료'], '순이익': r['순이익'], '이익률(%)': r['이익률(%)'],
                    '분류': pf.classify(r['순이익'], r['이익률(%)'], {k: S0[k] for k in ('p1_profit', 'p1_margin', 'p2_profit', 'hold_margin')})[0]})
    return out


def autopilot_ctx(S0, prices0):
    creds = cp.credentials()

    def _gpt(facts0, summary0):
        ok, why = gpt_ready(S0)
        if not ok:
            return None
        return ai_write(S0, '상세페이지 자동 제작',
                        lambda key, model, pv, free: gpt.make_plan(facts0, summary0, key, model, S0['gpt_tone'], provider=pv,
                                                                   concept=S0.get('detail_concept') or ''))

    def _prep(row0):
        if not creds:
            return None
        quota.use(USAGE_DB, 'coupang_api', 1, limits())
        c0 = cu.predict_category(row0['쿠팡상품명'], creds)
        runlog.record(RUN_LOG, 'coupang_lookup', 1, 0, detail=f"카테고리 추천 {c0.get('name')}")
        return {'category': c0}

    return {'collected': lambda u: collected.get(COLLECT_DB, u), 'open_collect': lambda u: open_bg([u.split('#')[0] + '#sd-collect'], by_user=True),
            'naver': naver_for, 'prices': prices0, 'analyze': lambda j, c: profit_info(j, c, S0, prices0), 'gpt': _gpt,
            'render': dp.render_html, 'save_ready': save_ready_row, 'coupang_prepare': _prep,
            'concept_ok': bool(S0.get('detail_concept_ok')) if S0.get('concept_gate', True) else None,
            'coupang_status': (lambda sid: perf.product_info(creds, sid)) if creds else (lambda sid: None)}


def start_autopilot(rows0, S0, prices0, limit=5, advance_n=5):
    """카드 [⚡ 원클릭 시작] / 📦 대량 시작: 작업 만들기 → 앞의 몇 개만 바로 진행(나머지는 보드가 차례로) → 작업실로 이동."""
    jobs0 = ap.load(JOBS_DB)
    ctx0 = autopilot_ctx(S0, prices0)
    last_id = None
    for i, r0 in enumerate(rows0[:limit]):
        jid = ap.create(JOBS_DB, r0)
        if i < advance_n:
            jobs0 = ap.load(JOBS_DB)
            ap.advance(jobs0[jid], ctx0)
            ap.save(JOBS_DB, jobs0)
        last_id = jid
    st.session_state['job_id'] = last_id
    return last_id


def upload_job(job, S0):
    """최종 승인 후: 출고지·반품지(처음 한 번 불러와 저장) + 카테고리 고시정보 → 임시저장 등록."""
    creds = cp.credentials()
    if not creds:
        raise cp.CoupangAPIError('쿠팡 키가 없어요.')
    if not S0.get('cp_outbound') or not S0.get('cp_return'):
        quota.use(USAGE_DB, 'coupang_api', 2, limits())
        outs0, rets0 = cu.outbound_places(creds), cu.return_centers(creds)
        if not outs0 or not rets0:
            raise cp.CoupangAPIError('WING에 출고지·반품지가 없어요. WING에서 먼저 등록해 주세요.')
        S0['cp_outbound'], S0['cp_return'] = outs0[0], rets0[0]
        src.save_settings(SETTINGS, S0)
    code = (job.get('category') or {}).get('code')
    if not code:
        raise cp.CoupangAPIError('카테고리를 아직 못 찾았어요 (쿠팡 연결 후 자동).')
    quota.use(USAGE_DB, 'coupang_api', 2, limits())
    meta0 = cu.category_meta(code, creds)
    ready0 = {r['id']: r for r in (core.load_rows(READY_DB) if READY_DB.exists() else [])}
    row0 = ready0[job['ready_id']]
    body = cu.build_payload(row0, S0, creds[2], S0['cp_wing_id'], S0['cp_outbound'], S0['cp_return'], code, cu.notices_from_meta(meta0, S0))
    for i, u in enumerate((row0.get('추가이미지') or [])[:9]):
        for it in body['items']:
            it['images'].append({'imageOrder': i + 1, 'imageType': 'DETAIL', 'vendorPath': u})
    if S0.get('run_mode') != 'live':   # 테스트 모드: 보내지 않고 검사만
        probs = cu.validate(body)
        runlog.record(RUN_LOG, 'upload', 0 if probs else 1, 1 if probs else 0, probs, '테스트 모드 검사 (전송 안 함)')
        return {'id': job['id'], '결과': '테스트', '오류': ', '.join(probs), '보낼 내용': body}
    res = cu.upload([(job['id'], body)], creds, UPLOAD_LOG, approved=True)
    runlog.record(RUN_LOG, 'upload', sum(1 for x in res if x['결과'] == '성공'), sum(1 for x in res if x['결과'] != '성공'),
                  [x.get('오류', '') for x in res if x['결과'] != '성공'])
    return res[0]


def connections_panel(expanded=True):
    """🔑 연결 설정을 한 곳에서: 네이버 검색광고 · 차이나꾹 검색 주소 · 쿠팡 WING · OpenAI(선택). 키는 맥 키체인에만 저장."""
    S0 = src.load_settings(SETTINGS)
    have_n = bool(nad.credentials())
    have_c = bool(cp.credentials())
    have_t = bool(S0.get('chinaggook_search_url'))
    have_g = bool(gpt.api_key())
    st.markdown('### 🔑 연결 설정 (여기서 한 번만 입력)')
    st.markdown(ui.badge(('🟢' if have_n else '🔴') + ' ① 네이버 검색광고') + ui.badge(('🟢' if have_t else '🔴') + ' ② 차이나꾹 검색 주소')
                + ui.badge(('🟢' if have_c else '🔴') + ' ③ 쿠팡 WING') + ui.badge(('🟢' if have_g else '⚪') + ' ④ OpenAI (선택·유료)'),
                unsafe_allow_html=True)
    key_box('① 네이버 검색광고', nad.KEYCHAIN_SERVICE, list(nad.ENV_NAMES),
            ['API 라이선스 (액세스라이선스)', '비밀키', 'CUSTOMER_ID (숫자)'],
            'searchad.naver.com 로그인 → **도구 → API 사용 관리** → 표에 있는 값 3개를 복사해 넣으세요. (무료)')
    with st.expander('🔐 ② 차이나꾹 검색 주소 (처음 한 번만)', expanded=not have_t):
        st.markdown('크롬에서 **도매꾹 1688상품관(domeggook.com)** 에 들어가 `요가복`을 검색 → 주소창 주소 전체 복사(⌘C) → 아래에 붙여 넣기')
        u_ = st.text_input('검색 결과 화면 주소', S0.get('chinaggook_search_url') or '', key='conn_cg_url')
        k_ = st.text_input('그때 넣은 검색어', '요가복', key='conn_cg_kw')
        if st.button('검색 주소 저장', key='conn_cg_save'):
            try:
                S0['chinaggook_search_url'] = cg.template_from_example(u_, k_)
                src.save_settings(SETTINGS, S0)
                st.success('저장했어요.')
                st.rerun()
            except ValueError as e:
                st.error(str(e))
    key_box('③ 쿠팡 WING', cp.KEYCHAIN_SERVICE, list(cp.ENV_NAMES), ['Access Key', 'Secret Key', '업체코드 (A로 시작)'],
            'WING → **판매자 정보 → 추가판매정보 → OPEN API 키 발급** 에 있는 값 3개. (이미 연결했으면 🟢로 보여요)')
    key_box('④ OpenAI (선택·유료)', gpt.SERVICE, [gpt.KEY_NAME], ['OpenAI API 키 (sk-로 시작)'],
            '상세페이지 자동 제작·AI 고객센터 답변용. 없어도 무료 복사 방식으로 돼요. 켜기·예산은 [✍️ AI 상세페이지 제작 → 🔑 GPT 연결 · 예산].')
    st.caption('키는 이 맥의 키체인에만 저장돼서 화면·파일에 남지 않고, 프로그램을 업데이트해도 그대로예요.')
    return have_n and have_t


def run_conn_test(sid):
    """실제 공식 API를 한 번 호출해 결과 기록 (조회만)."""
    S = src.load_settings(SETTINGS)
    c_ = creds_for(sid)
    if sid != 'chinaggook' and not c_:
        return {'결과': '⛔ 실패', '요청': '-', 'HTTP': 'nokey', '응답(일부)': '키 없음', '걸린 시간(ms)': 0,
                '해결 방법': conn.FIX['nokey'], '시각': ap.now()}
    if sid == 'openai':
        return conn.test_openai(c_[0], model=S['gpt_text_model'])
    if sid == 'gemini':
        res_g = conn.test_gemini(c_[0], model=S.get('gemini_model') or 'gemini-2.5-flash')
        if res_g.get('자동 모델'):   # 구글이 모델을 종료함 → 새 모델을 설정에 저장
            S['gemini_model'] = res_g.pop('자동 모델')
            src.save_settings(SETTINGS, S)
        return res_g
    if sid == 'claude':
        return conn.test_claude(c_[0], model=S.get('claude_model') or 'claude-haiku-5-5')
    if sid == 'coupang':
        quota.use(USAGE_DB, 'coupang_api', 1, limits())
        return conn.test_coupang(c_)
    if sid == 'rocketgrowth':
        quota.use(USAGE_DB, 'coupang_api', 1, limits())
        return conn.test_rocketgrowth(c_)
    if sid == 'naver_ad':
        quota.use(USAGE_DB, 'naver_ad', 1, limits())
        return conn.test_naver_ad(c_)
    if sid == 'domeggook':
        return conn.test_domeggook(c_[0])
    if sid == 'unipass':
        import unipass
        out_u, res = unipass.query(c_[0], 'TEST00000000')
        if out_u is not None and res['결과'].startswith('✅'):
            res['응답(일부)'] = f"관세청 응답 받음 (시험 번호라 결과 {out_u['건수']}건: {out_u['안내'][:60]})"
        return res
    if sid == 'smartstore':
        tok, res = conn.smartstore_token(c_[0], c_[1])
        return res
    if sid == 'chinaggook':
        ensure_bridge()   # 꺼져 있으면 먼저 다시 켜 봄
        r_, res = conn.http('GET', 'http://127.0.0.1:8502/ping', [], None)   # (v36까지 POST로 물어봐서 켜져 있어도 '꺼짐'으로 나왔음)
        seen = [x for x in runlog.load(RUN_LOG) if x['job'] in ('collect', 'supply') and x['성공']]
        ok_ = (r_ is not None and r_.status_code == 200) and bool(S.get('chinaggook_search_url'))
        res.update({'결과': '✅ 성공' if ok_ else '⛔ 실패',
                    '응답(일부)': f"연결 통로 {'동작' if r_ is not None and r_.status_code == 200 else '꺼짐'} · 검색 주소 {'있음' if S.get('chinaggook_search_url') else '없음'}"
                                 f" · 확장 수신 기록 {len(seen)}건 (마지막 {seen[-1]['시각'] if seen else '없음'})",
                    '해결 방법': '' if ok_ else ('검색 주소를 등록하세요.' if not S.get('chinaggook_search_url')
                                                 else '연결 통로가 꺼져 있어요 → 아래 [🔧 연결 통로 다시 켜기]를 누르세요. 그래도 안 되면 터미널 확인 명령을 안내대로 실행하세요.')})
        return res
    return None



def bridge_alive():
    try:
        import requests as _rq
        r_ = _rq.get('http://127.0.0.1:8502/ping', timeout=2)   # GET만 확장 아닌 곳에서 허용됨 (POST는 403)
        return r_.status_code == 200 and (r_.json() or {}).get('app') == 'shop'
    except Exception:  # noqa: BLE001
        return False


def ensure_bridge(force=False):
    """크롬 확장 ↔ 프로그램 연결 통로(bridge, 127.0.0.1:8502)가 꺼져 있으면 다시 켬. 오류는 ~/ShopAuto/logs/bridge.log 에.
    반환 (켜져 있음?, 안내)."""
    import subprocess, sys as _sys, time as _t
    if bridge_alive():
        return True, '연결 통로 동작 중'
    if _sys.platform != 'darwin' and not force:
        return False, '연결 통로는 맥에서만 켜요'
    logd = Path.home() / 'ShopAuto' / 'logs'
    logd = logd if logd.is_dir() else Path(__file__).parent
    logf = logd / 'bridge.log'
    with open(logf, 'a', encoding='utf-8') as fh:
        subprocess.Popen([_sys.executable, str(Path(__file__).parent / 'bridge.py')], cwd=str(Path(__file__).parent),
                         stdout=fh, stderr=fh, start_new_session=True)
    for _ in range(10):
        _t.sleep(0.5)
        if bridge_alive():
            return True, '연결 통로를 다시 켰어요'
    tail = ''
    try:
        tail = logf.read_text(encoding='utf-8', errors='ignore')[-600:]
    except OSError:
        pass
    return False, '연결 통로가 켜지지 않아요. 기록: ' + (tail.strip().splitlines()[-1] if tail.strip() else str(logf))


if sys.platform == 'darwin' and not st.session_state.get('_bridge_checked'):   # 프로그램을 열 때 한 번: 연결 통로가 죽어 있으면 다시 켬
    st.session_state['_bridge_checked'] = True
    ensure_bridge()


def do_conn_test(sid):
    try:
        res_t = run_conn_test(sid)
    except quota.QuotaExceeded as e:
        res_t = {'결과': '⛔ 실패', '요청': '-', 'HTTP': 'quota', '응답(일부)': str(e), '걸린 시간(ms)': 0, '해결 방법': '내일 다시 하거나 한도를 올리세요.', '시각': ap.now()}
    conn.record(TESTS_DB, sid, res_t)
    good = res_t['결과'].startswith('✅')
    runlog.record(RUN_LOG, 'conn_test', 1 if good else 0, 0 if good else 1, [] if good else [res_t.get('해결 방법', '')], conn.SERVICES[sid]['이름'])
    return res_t


def render_actions(rows, key='act'):
    """기능 상태표 → 행마다 바로 해결하는 버튼 (설정 열기 / 실제 테스트 / 작업 화면으로)."""
    order = {s0: i for i, s0 in enumerate([status.ERROR, status.NOAPI, status.VERIFY, status.CLICK, status.AUTO, status.UNSUPPORTED])}
    rows = sorted(rows, key=lambda r: order.get(r['상태'], 9))
    st.markdown(''.join(ui.badge(f'{s0} {n}') for s0, n in status.counts(rows).items()), unsafe_allow_html=True)
    label = {'setup': '⚙️ 설정하기', 'test': '🔍 실제 테스트', 'page': '➡️ 작업 화면', 'ext': '🧪 실제 테스트 실행'}
    for i, r in enumerate(rows):
        c1, c2, c3, c4 = st.columns([3, 2, 4, 2])
        c1.markdown(f"**{ui.e(r['기능'])}**", unsafe_allow_html=True)
        c2.markdown(ui.badge(r['상태']), unsafe_allow_html=True)
        c3.caption(r['설명'])
        act = r.get('조치')
        if not act:
            c4.caption('조치 없음 (공식 미지원)' if r['상태'] == status.UNSUPPORTED else '')
            continue
        if not c4.button(label[act[0]], key=f'{key}_{i}'):
            continue
        kind, target = act
        if kind == 'setup':
            st.session_state['open_service'] = target
            go('🔌 자동 연결 센터', '🔌 자동 연결 센터')
        elif kind == 'test':
            res_t = do_conn_test(target)
            (st.success if res_t['결과'].startswith('✅') else st.error)(
                f"{conn.SERVICES[target]['이름']}: {res_t['결과']} — {res_t['응답(일부)']}" + (f" · 해결: {res_t['해결 방법']}" if res_t.get('해결 방법') else ''))
        elif kind == 'page':
            go(target, target)
        elif kind == 'ext':
            S0 = src.load_settings(SETTINGS)
            if target == 'supply':
                urls_x = [cg.search_url(S0.get('chinaggook_search_url') or '', '요가복')]
            else:
                urls_x = [src.coupang_search_url('요가복') + '#sd-auto']
            if open_bg([u for u in urls_x if u]):
                st.success('크롬에서 시험 탭을 열었어요. 10초쯤 뒤 이 화면을 새로고침하면 결과(성공/실패)가 상태에 반영돼요.')
            else:
                st.error('크롬 확장 시험은 맥의 크롬(쇼핑몰 도우미 확장)에서만 돼요. 확장이 켜져 있는지 확인하세요.')


def add_to_plan(new_kws):
    """키워드를 오늘의 수익상품 TOP 20 분석 목록에 더하기 (겹치면 한 번만)."""
    plan0 = rc.load_today(TODAY_DB)
    have = (plan0 or {}).get('keywords') if (plan0 or {}).get('source') == 'chinaggook' else []
    seen = {kwlab.norm(k['키워드']) for k in have or []}
    merged = list(have or []) + [k for k in new_kws if kwlab.norm(k['키워드']) not in seen]
    cg.save_plan(TODAY_DB, merged, (plan0 or {}).get('errors') or [])
    return len(merged) - len(have or [])


def load_tool_rows():
    try:
        return core.load_rows(KW_DB) if KW_DB.exists() else []
    except core.CorruptDBError:
        return []


if page == '🔑 키워드 툴 가져오기 (아이템스카우트·셀러라이프·GPT셀러)':
    st.subheader('🔑 키워드 툴 가져오기 — 아이템스카우트 · 셀러라이프 · GPT셀러')
    st.caption('각 툴에서 **엑셀 다운로드**한 파일을 넣거나, 화면의 표를 [표 복사] 버튼으로 복사해 붙여 넣으세요. '
               '툴마다 따로 보관되고, [🔬 키워드 분석실]에서 네이버 검색광고·쿠팡 시세와 한 줄로 합쳐져요. '
               '(이 툴들은 공개 API가 없어 프로그램이 직접 긁어 오지 않아요 — 계정 정지 위험)')
    tool = st.selectbox('어느 툴 자료인가요?', kwi.TOOLS)
    with st.expander('처음 한 번만: 크롬에 [표 복사] 버튼 만들기', expanded=not KW_DB.exists()):
        st.markdown('즐겨찾기 줄 빈 곳 **우클릭 → 페이지 추가** → 이름 `표 복사`, URL 칸에 아래 코드를 붙여 넣고 저장. '
                    '키워드 툴 결과 화면에서 누르면 화면의 표가 복사돼요.')
        st.code(kwi.TABLE_BOOKMARKLET, language='javascript')
    i1, i2 = st.columns(2)
    got = None
    with i1:
        raw = st.text_area('복사한 표 붙여넣기 (또는 키워드를 줄마다 하나씩)', height=110, key='kw_raw')
        if st.button('붙여 넣은 표 불러오기'):
            try:
                got = kwi.from_clipboard(raw)
            except ValueError as e:
                st.error(str(e))
    with i2:
        up = st.file_uploader('엑셀·CSV 파일 넣기', type=['xlsx', 'xls', 'csv']) if hasattr(st, 'file_uploader') else None
        if up is not None and st.button('파일 불러오기'):
            try:
                got = kwi.from_file(up.name, up.getvalue())
            except ValueError as e:
                st.error(str(e))
    if got:
        core.save_rows(KW_DB, kwi.merge_tool(load_tool_rows(), got, tool))
        st.success(f'{tool} 키워드 {len(got)}개를 불러왔어요.')
    kws_saved = load_tool_rows()
    if kws_saved:
        kws_saved = kwi.sort_rows(kws_saved)
        by_tool = {}
        for r in kws_saved:
            by_tool[r.get('도구', '기타')] = by_tool.get(r.get('도구', '기타'), 0) + 1
        st.markdown(f'**가져온 키워드 {len(kws_saved)}개** (' + ', '.join(f'{k} {v}개' for k, v in by_tool.items()) + ') — 쓸 키워드를 체크하세요.')
        cc = getattr(st, 'column_config', None)
        cfg = {'선택': cc.CheckboxColumn('선택')} if cc and hasattr(cc, 'CheckboxColumn') else None
        ed_k = st.data_editor(pd.DataFrame(kws_saved), hide_index=True, width='stretch', key='kw_editor', column_config=cfg,
                              disabled=[c for c in pd.DataFrame(kws_saved).columns if c != '선택'])
        chosen_k = [r for r in pd.DataFrame(ed_k).to_dict('records') if r.get('선택')]
        b1, b2 = st.columns(2)
        if b1.button(f'체크한 {len(chosen_k)}개를 TOP 20 분석에 넣기', type='primary', disabled=not chosen_k):
            n = add_to_plan([{'키워드': r['키워드'], '월 검색수': r.get('검색량'), '경쟁': r.get('경쟁강도'),
                              '증가율': r.get('증가율'), '출처': r.get('도구', '가져온 키워드')} for r in chosen_k[:15]])
            st.success(f'키워드 {n}개를 넣었어요. [🏆 오늘의 수익상품 TOP 20]에서 [자동 확인]을 누르세요.')
        if b2.button('체크한 키워드를 추천 보드로 보내기', disabled=not chosen_k):
            st.session_state['board_seeds'] = ', '.join(r['키워드'] for r in chosen_k[:5])
            st.session_state['board_go'] = True
            st.success('보냈어요. [추천 보드]를 누르세요.')
        if len(chosen_k) > 15:
            st.caption('한 번에 15개까지 넣어요.')

elif page == '🔬 키워드 분석실':
    st.subheader('🔬 전문 키워드 분석실 — 고객층·목적이 구체적인 키워드 찾기')
    st.caption('씨앗 키워드(예: 요가복)를 넣으면 네이버 검색광고 공식 API로 연관 키워드를 가져와 롱테일(예: 중년여성요가복)을 뽑고, '
               '키워드 툴 엑셀·쿠팡 시세·차이나꾹 공급가와 한 줄로 합쳐 예비 점수를 매겨요. 순이익 점수(25점)는 TOP 20에서 더해져요.')
    st.info('⚠️ 네이버 검색량은 **쿠팡 검색량이 아니에요.** 쿠팡 경쟁은 쿠팡 시세(리뷰 수·광고 비중)로 따로 봐요.')
    ncreds = nad.credentials()
    if not ncreds:
        st.warning('네이버 검색광고 키가 없어요. [키워드 분석 (네이버 검색광고)] 화면에서 한 번만 저장하세요. 지금은 툴 엑셀 자료만 보여요.')
    l1, l2 = st.columns([3, 1])
    seed = l1.text_input('씨앗 키워드 (쉼표로 최대 5개)', '요가복', key='lab_seed')
    if l2.button('🔎 분석하기', type='primary', disabled=not ncreds):
        try:
            seeds = [x.strip() for x in seed.split(',') if x.strip()][:5]
            nrows = nad.keyword_stats(seeds, ncreds)
            kwlab.save(LAB_DB, seed, nrows)
            lt = []
            for sd in seeds:
                lt += kwlab.longtails(nrows, sd)
            st.success(f'연관 키워드 {len(nrows)}개, 롱테일 {len(lt)}개를 가져왔어요 (네이버 검색광고, 오늘 기준).')
        except (ValueError, nad.NaverAdError) as e:
            st.error(str(e))
    nrows_all = kwlab.load_all_rows(LAB_DB)
    prices_l = rc.load_prices(PRICES_DB)
    merged_l = kwlab.merge(nrows_all, load_tool_rows(), prices_l, cg.load_supply(SUPPLY_DB))
    if merged_l:
        f1, f2, f3 = st.columns(3)
        only_long = f1.checkbox('롱테일만 (씨앗보다 구체적인 키워드)', value=True, key='lab_long')
        min_s = f2.number_input('네이버 월검색 최소', min_value=0, value=500, step=100, key='lab_min')
        max_s = f3.number_input('네이버 월검색 최대', min_value=0, value=50000, step=1000, key='lab_max')
        seeds_n = [kwlab.norm(x) for x in seed.split(',') if x.strip()]
        view = [r for r in merged_l
                if (not only_long or any(sn in kwlab.norm(r['키워드']) and kwlab.norm(r['키워드']) != sn for sn in seeds_n) or r['툴 검색량'] is not None)
                and (r['네이버 월검색'] is None or min_s <= r['네이버 월검색'] <= max_s)][:200]
        st.markdown(f'**키워드 {len(view)}개** — 예비 점수 높은 순 (수요 25 + 경쟁 25 + 차별화 15 + 안정성 10 = 75점 만점)')
        cc = getattr(st, 'column_config', None)
        cfg = {'선택': cc.CheckboxColumn('담기')} if cc and hasattr(cc, 'CheckboxColumn') else None
        ed_l = st.data_editor(pd.DataFrame(view), hide_index=True, width='stretch', key='lab_editor', column_config=cfg,
                              disabled=[c for c in pd.DataFrame(view).columns if c != '선택']) if view else None
        chosen_l = [r for r in pd.DataFrame(ed_l).to_dict('records') if r.get('선택')] if view else []
        st.caption('데이터 신뢰도: 네이버·툴·쿠팡 세 출처가 다 있으면 높음. 신뢰도가 낮으면 TOP 20에서 점수 상한(50점)이 걸려요. '
                   '쿠팡 리뷰·광고 비중은 TOP 20의 [자동 확인]을 하면 채워져요.')
        if st.button(f'체크한 {len(chosen_l)}개를 TOP 20 분석에 넣기', type='primary', disabled=not chosen_l):
            n = add_to_plan([{'키워드': r['키워드'], '월 검색수': r['네이버 월검색'] or (r['툴 검색량'] if isinstance(r['툴 검색량'], (int, float)) else None),
                              '경쟁': r['네이버 경쟁'], '증가율': r['증가율(%)'], '출처': '키워드 분석실'} for r in chosen_l[:20]])
            st.success(f'{n}개를 넣었어요. [🏆 오늘의 수익상품 TOP 20]에서 [자동 확인]을 누르세요.')
    else:
        st.info('씨앗 키워드로 [분석하기]를 누르거나, [키워드 툴 가져오기]에서 엑셀을 넣어 주세요.')

elif page == '💰 실전 순이익 계산기':
    st.subheader('💰 실전 순이익 계산기 — 통장에 실제로 남는 돈')
    st.caption('입력값은 모두 가정이에요. 실제 수수료·부가세·관세·통관 부대비·로켓그로스 요금은 판매 조건에 맞춰 확인해서 넣으세요.')
    S = src.load_settings(SETTINGS)
    dom0 = int(S['rg_krw']) if S['use_rg'] else int(S['domestic_krw'])
    c1, c2, c3 = st.columns(3)
    sell = c1.number_input('쿠팡 판매가 (원)', min_value=0, value=19000, step=100)
    goods = c2.number_input('1688 상품 원가 (원, 대행 수수료·관세 포함)', min_value=0, value=6500, step=100)
    intl = c3.number_input('국제배송·통관 배분비 (원)', min_value=0, value=int(S['intl_krw']), step=100)
    if S['use_rg']:
        with c1.expander(f'로켓그로스 물류비 (합계 {dom0:,}원)', expanded=False):
            rgi = st.number_input('입고·출고 (개당)', min_value=0, value=int(S['rg_inout_krw']), step=50)
            rgs = st.number_input('배송 (개당)', min_value=0, value=int(S['rg_ship_krw']), step=50)
            rgk = st.number_input('보관 (개당 예상 · 무료 기간 지나면)', min_value=0, value=int(S['rg_storage_krw']), step=10)
        dom = int(rgi + rgs + rgk)
        c1.caption(f'로켓그로스 물류비 {dom:,}원 = 입출고 {rgi:,} + 배송 {rgs:,} + 보관 {rgk:,}')
    else:
        dom = c1.number_input('국내 배송·포장비 (원)', min_value=0, value=dom0, step=100)
        rgi, rgs, rgk = int(S['rg_inout_krw']), int(S['rg_ship_krw']), int(S['rg_storage_krw'])
    fee = c2.number_input('판매 수수료 (%)', min_value=0.0, max_value=50.0, value=float(S['fee_pct']), step=0.5)
    etc = c3.number_input('기타 비용 (원, 포장 등)', min_value=0, value=int(S['extra_krw']), step=100)
    ret = c1.number_input('반품·불량 예상비 (원)', min_value=0, value=int(S['return_krw']), step=100)
    ad = c2.number_input('판매당 광고비 (원)', min_value=0, value=int(S['ad_krw']), step=100)
    vat = c3.selectbox('부가세', pf.VAT_MODES, index=int(S['vat_mode']))
    vm = pf.VAT_MODES.index(vat)
    r = pf.calc(sell, goods, intl, dom, fee, etc, ret, ad, vm)
    rules = {k: S[k] for k in ('p1_profit', 'p1_margin', 'p2_profit', 'hold_margin')}
    cls, why = pf.classify(r['순이익'], r['이익률(%)'], rules, missing=not sell)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric('예상 순이익 / 건', f"{r['순이익']:,}원")
    m2.metric('판매가 대비 순이익률', f"{r['이익률(%)']}%" if r['이익률(%)'] is not None else '-')
    m3.metric('10벌 팔면', f"{r['순이익'] * 10:,}원")
    m4.metric('분류', cls)
    st.caption(f"분류 이유: {why} · 판매 수수료 {r['판매 수수료']:,}원 · 부가세 {r['부가세 납부(추정)']:,}원 · 총비용 {r['총비용']:,}원")
    st.markdown('**🎯 목표에서 거꾸로 계산 — 이만큼 남기려면 최소 얼마에 팔아야 할까?**')
    t1, t2 = st.columns(2)
    tp = t1.number_input('목표 순이익 (원/건)', min_value=0, value=int(S['target_profit']), step=500)
    tm = t2.number_input('목표 이익률 (%)', min_value=0.0, max_value=80.0, value=float(S['p1_margin']), step=1.0)
    need = pf.price_for_target(goods, intl, dom, fee, etc, ret, ad, vm, target_profit=tp, target_margin=tm)
    if need:
        st.success(f'최소 판매가 **{need:,}원** (순이익 {tp:,}원 · 이익률 {tm}% 둘 다 만족)')
    else:
        st.error('수수료·목표 이익률이 너무 커서 계산할 수 없어요.')
    with st.expander('⚙️ 자동 분류 기준 · 기본 비용 저장 (TOP 20에도 똑같이 적용)'):
        k1, k2, k3, k4 = st.columns(4)
        p1p = k1.number_input('우선 검토: 순이익 이상', min_value=0, value=int(S['p1_profit']), step=500)
        p1m = k2.number_input('우선 검토: 이익률 이상(%)', min_value=0.0, value=float(S['p1_margin']), step=1.0)
        p2p = k3.number_input('추가 검토: 순이익 이상', min_value=0, value=int(S['p2_profit']), step=500)
        hm = k4.number_input('보류: 이익률 미만(%)', min_value=0.0, value=float(S['hold_margin']), step=1.0)
        if st.button('이 값들을 기본값으로 저장'):
            S.update(p1_profit=p1p, p1_margin=p1m, p2_profit=p2p, hold_margin=hm, intl_krw=intl, fee_pct=fee, extra_krw=etc,
                     return_krw=ret, ad_krw=ad, vat_mode=vm, target_profit=tp)
            if S['use_rg']:
                S.update(rg_krw=dom, rg_inout_krw=int(rgi), rg_ship_krw=int(rgs), rg_storage_krw=int(rgk))
            else:
                S['domestic_krw'] = dom
            src.save_settings(SETTINGS, S)
            st.success('저장했어요. TOP 20 계산에도 바로 적용돼요.')
    st.markdown('**📑 비용 출처 · 적용일 · 가정값** — 숫자마다 어디서 왔는지 적어 두세요 (TOP 20·원클릭 계산에 같은 값이 쓰여요)')
    COST_ITEMS = [('환율 (차이나꾹, 원/위안)', 'cg_rate'), ('중국 내 배송비 (위안/개)', 'cn_ship_cny'), ('국제 운송비 (원/개)', 'intl_krw'),
                  ('차이나꾹 대행 수수료 (%)', 'cg_fee_pct'), ('관세율 (%)', 'tariff_pct'), ('수입부가세 (%)', 'import_vat_pct'),
                  ('쿠팡 판매 수수료 (%)', 'fee_pct'), ('로켓그로스 입출고 (원/개)', 'rg_inout_krw'), ('로켓그로스 배송 (원/개)', 'rg_ship_krw'),
                  ('로켓그로스 보관 (원/개)', 'rg_storage_krw'), ('반품·불량 (원/개)', 'return_krw'), ('광고비 (원/건)', 'ad_krw'), ('기타 (원/개)', 'extra_krw')]
    srcs = S.get('cost_sources') or {}
    DEF_SRC = {'cg_rate': '차이나꾹 화면 (매일 바뀜)', 'rg_inout_krw': '로켓그로스 요금표 소형 기준 (부가세 별도)', 'rg_ship_krw': '로켓그로스 요금표 소형 기준 (부가세 별도)',
               'tariff_pct': '가정 — 의류 기본 (HS코드 확인 필요)', 'import_vat_pct': '부가가치세법 10%', 'cg_fee_pct': '가정 — 공개 요금 없음'}
    tbl_c = [{'항목': n, '값': S.get(k), '출처': (srcs.get(k) or {}).get('출처') or DEF_SRC.get(k, '가정값 (확인 필요)'),
              '적용일': (srcs.get(k) or {}).get('적용일', ''), '키': k} for n, k in COST_ITEMS]
    ed_c = st.data_editor(pd.DataFrame(tbl_c), hide_index=True, width='stretch', key='cost_src', disabled=['항목', '값', '키'])
    if st.button('출처·적용일 저장'):
        S['cost_sources'] = {r['키']: {'출처': str(r['출처'] or ''), '적용일': str(r['적용일'] or '')} for r in pd.DataFrame(ed_c).to_dict('records')}
        src.save_settings(SETTINGS, S)
        st.success('저장했어요.')
    st.markdown('**🛒 차이나꾹 원가 계산 — 상품 가격(위안)만 넣으면 관부가세까지**')
    cny_in = st.number_input('상품 가격 (위안)', min_value=0.0, value=30.0, step=0.5)
    if cny_in:
        d_, v_ = cg.duty_parts(cny_in, 'chinaggook', S)
        st.dataframe(pd.DataFrame([{'항목': '상품 원가 (환율·수수료·관부가세 포함)', '값': ui.won(cg.agent_goods(cny_in, 'chinaggook', S))},
                                   {'항목': '적용 환율', '값': S['cg_rate']}, {'항목': '대행 수수료(%)', '값': S['cg_fee_pct']},
                                   {'항목': '예상 관세 / 수입부가세', '값': f'{ui.won(d_)} / {ui.won(v_)}'}]), hide_index=True, width='stretch')
        st.caption('환율·수수료·관세율은 [오늘의 상품 발굴 → ⚙️ 설정] 값이에요. 수수료는 공개된 값이 없어 0%로 되어 있으니 꼭 확인해서 고치세요.')

elif page == '🏆 오늘의 수익상품 TOP 20':
    st.subheader('🏆 오늘의 수익상품 TOP 20 — 100점 평가 · 실전 순이익 기준')
    st.caption('키워드 자동 선정 → 크롬 확장이 쿠팡 검색(시세·리뷰·광고 비중)과 차이나꾹 1688상품관 검색(공급가)을 뒤에서 읽음 → '
               '차이나꾹 원가로 실전 순이익 계산 → 100점 평가(수요25·경쟁25·순이익25·차별화15·안정성10). '
               '자료가 부족하면 점수 상한이 걸려요. 신청·결제·쿠팡 등록은 사장님이 직접 눌러요.')
    S = src.load_settings(SETTINGS)
    saved_cats = [c for c in (S.get('today_cats') or []) if c in src.PRESETS] or ['요가복']
    prices = rc.load_prices(PRICES_DB)
    # 1688 도우미가 둘러보는 동안 자동으로 찾은 팔 만한 상품
    finds = rc.helper_finds(basket.load(BASKET_DB), S['target_margin'])
    if finds:
        st.markdown(f'**🔥 1688 도우미가 찾은 팔 만한 상품 {len(finds)}개** (1688을 둘러보는 동안 자동으로 담김)')
        cc0 = getattr(st, 'column_config', None)
        st.dataframe(pd.DataFrame(finds)[[c for c in ['상품명', '공급가(원)', '판매가(원)', '1개당 순이익', '마진율(%)', '주문 링크'] if c in pd.DataFrame(finds)]],
                     hide_index=True,
                     column_config={'주문 링크': cc0.LinkColumn('1688', display_text='열기')} if cc0 else None)
        st.caption('이 상품들은 이미 바구니에 있어요. [📦 대량 상세페이지 제작]으로 바로 이어집니다.')

    tmpl = S.get('chinaggook_search_url') or ''
    with st.expander('처음 한 번만: 차이나꾹 1688상품관 검색 주소 알려 주기', expanded=not tmpl):
        st.markdown('1. 크롬에서 **도매꾹 1688상품관 (domeggook.com)** 에 들어가 검색창에 `요가복`을 넣고 검색\n'
                    '2. 검색 결과가 나오면 **주소창을 클릭 → 전체 복사** (⌘C)\n'
                    '3. 아래 칸에 붙여 넣고 [검색 주소 저장]\n\n'
                    '그다음부터는 프로그램이 검색어만 바꿔서 자동으로 검색해요.')
        ex_url = st.text_input('검색 결과 화면 주소', tmpl, key='cg_url_in')
        ex_kw = st.text_input('그때 넣은 검색어', '요가복', key='cg_kw_in')
        if st.button('검색 주소 저장'):
            try:
                S['chinaggook_search_url'] = cg.template_from_example(ex_url, ex_kw)
                src.save_settings(SETTINGS, S)
                tmpl = S['chinaggook_search_url']
                st.success('저장했어요. 이제 자동으로 검색해요.')
            except ValueError as e:
                st.error(str(e))
    with st.expander('⚙️ 자동 추천 · 차이나꾹 비용 설정 (실제 요금은 차이나꾹에 확인해서 고치세요)', expanded=False):
        cats_set = st.multiselect('매일 볼 카테고리', list(src.PRESETS), default=saved_cats, key='today_cats_set')
        auto_on = st.checkbox('하루 한 번 자동으로 추천 만들기', value=bool(S['today_auto']), key='today_auto_set')
        auto_price = st.checkbox('추천 때 공급가·쿠팡 시세를 크롬 확장으로 자동 확인 (Mac·크롬 확장 필요)',
                                 value=bool(S['today_auto_price']), key='today_auto_price_set')
        e1, e2 = st.columns(2)
        cg_rate = e1.number_input('차이나꾹 환율 (원/위안)', min_value=1.0, value=float(S['cg_rate']), step=0.1, key='cg_rate_set')
        im_rate = float(S['im_rate'])
        cg_fee = e1.number_input('차이나꾹 대행 수수료 (%)', min_value=0.0, value=float(S['cg_fee_pct']), step=0.5, key='cg_fee_set')
        im_fee = float(S['im_fee_pct'])
        intl = e1.number_input('국제배송비 (1벌당, 원)', min_value=0, value=int(S['intl_krw']), step=100, key='intl_set')
        tariff = e2.number_input('관세율 (%) — 의류 13% 가정', min_value=0.0, value=float(S['tariff_pct']), step=1.0, key='tariff_set')
        apply_duty = st.checkbox('예상 관세 + 수입부가세 10% 넣기 (사업자 일반수입)', value=bool(S['apply_duty']), key='duty_on')
        disc_on = st.checkbox('키워드 없이 매일 자동 발굴 (카테고리를 돌아가며)', value=bool(S['discover_auto']), key='disc_on')
        dn = e1.number_input('하루에 돌아볼 카테고리 수', min_value=1, max_value=10, value=int(S['discover_cats']), key='disc_n')
        dpc = e2.number_input('카테고리당 키워드 수', min_value=1, max_value=10, value=int(S['discover_per_cat']), key='disc_pc')
        ln = e1.number_input('네이버 API 하루 한도', min_value=0, value=int(S['limit_naver_ad']), key='lim_n')
        lt = e2.number_input('크롬 자동 검색 탭 하루 한도', min_value=0, value=int(S['limit_chrome_tabs']), key='lim_t')
        use_rg = st.checkbox('로켓그로스 비용 넣기', value=bool(S['use_rg']), key='use_rg_set')
        rg_v = e1.number_input('로켓그로스 입출고+배송 (1벌당, 원)', min_value=0, value=int(S['rg_krw']), step=100, key='rg_set')
        qty = e2.number_input('신청서에 넣을 수량', min_value=1, value=int(S['order_qty']), step=1, key='qty_set')
        st.caption('환율은 각 사이트 화면에서 본 값이에요(매일 바뀜). 수수료·배송비는 공개된 값이 없어 기본 0원/설정값이니 꼭 확인해서 고치세요.')
        if st.button('설정 저장'):
            S.update(today_cats=cats_set or ['요가복'], today_auto=auto_on, today_auto_price=auto_price, cg_rate=cg_rate, im_rate=im_rate,
                     cg_fee_pct=cg_fee, im_fee_pct=im_fee, intl_krw=intl, tariff_pct=tariff, apply_duty=apply_duty, use_rg=use_rg,
                     rg_krw=rg_v, order_qty=int(qty), discover_auto=disc_on, discover_cats=int(dn), discover_per_cat=int(dpc),
                     limit_naver_ad=int(ln), limit_chrome_tabs=int(lt))
            src.save_settings(SETTINGS, S)
            st.success('저장했어요.')
    if not nad.credentials():
        st.info('네이버 검색광고 키가 있으면 틈새 키워드를 뽑아요. 지금은 카테고리 기본 키워드·가져온 키워드를 써요. ([키워드 분석] 메뉴에서 키 저장)')

    _open_bg = open_bg

    def _check_urls(kw_names):
        return check_urls(kw_names, S, prices)

    plan = rc.load_today(TODAY_DB)
    if plan and plan.get('source') != 'chinaggook':
        plan = None
    remake = st.button('오늘의 키워드 다시 뽑기')
    auto_made = False
    if remake or (bool(S['today_auto']) and rc.needs_refresh(plan)):
        with st.spinner('오늘의 키워드를 자동으로 뽑는 중…') if hasattr(st, 'spinner') else ctx_none():
            n_new = run_discovery(S, prices, saved_cats)
            plan = rc.load_today(TODAY_DB)
            auto_made = True
            st.success(f'오늘의 키워드 {n_new}개를 자동으로 뽑았어요.')
    plan_kws = (plan or {}).get('keywords') or []
    if st.session_state.get('disc_notes'):
        st.caption('자동 발굴: ' + ' · '.join(st.session_state['disc_notes']))
    if plan_kws:
        cc_k = getattr(st, 'column_config', None)
        with st.expander(f'오늘 분석할 키워드 {len(plan_kws)}개 — 어디서 왔고 데이터 상태는?', expanded=False):
            st.dataframe(pd.DataFrame(plan_kws), hide_index=True, width='stretch')
            st.caption('데이터 상태: 실데이터 = 네이버 검색광고/엑셀에서 확인한 검색량 · 미확인 = 조합으로 만든 키워드(검색량 모름, 점수 상한).')
    typed = st.text_input('오늘 찾을 키워드 (자동으로 채워져요 · 쉼표로 고치거나 더 넣어도 돼요)', ', '.join(k['키워드'] for k in plan_kws))
    meta = {k['키워드']: k for k in plan_kws}
    kws = [meta.get(x, {'키워드': x, '출처': '직접 입력'}) for x in dict.fromkeys(t.strip() for t in typed.split(',') if t.strip())]
    if plan is not None and [k['키워드'] for k in kws] != [k['키워드'] for k in plan_kws] and st.button('고친 키워드 저장'):
        cg.save_plan(TODAY_DB, kws, plan.get('errors') or [])
        st.success('저장했어요.')
    for e in (plan or {}).get('errors') or []:
        st.warning(e)
    if auto_made and S['today_auto_price'] and _open_bg(_check_urls([k['키워드'] for k in kws])):
        st.rerun()

    rows_t, no_supply, no_price = cg.build_rows(kws, cg.load_supply(SUPPLY_DB), prices, S)
    good = [r for r in rows_t if r['분류'] == '🟢 우선 검토']
    m1, m2, m3, m4 = st.columns(4)
    m1.metric('🟢 우선 검토', f'{len(good)}개')
    m2.metric('🟡 추가 검토', f"{sum(1 for r in rows_t if r['분류'] == '🟡 추가 검토')}개")
    m3.metric('최고 1벌당 순이익', f"{max([r['1개당 순이익'] or 0 for r in rows_t] or [0]):,}원")
    m4.metric('🔎 확인 필요 키워드', f'{len(set(no_supply) | set(no_price))}개')
    st.caption('상태 표시: 공급가·시세 열에 실데이터(확장이 오늘 읽음) / 저장본(예전에 읽음) / 직접 입력 / 미확인이 나와요. '
               '쿠팡 판매량은 공식 자료가 없어 쓰지 않아요. 관세율·국제배송·대행 수수료는 설정 가정값이에요.')
    if rows_t:
        discover.save_snapshot(HISTORY_DB, rows_t)
        prev_day, diff = discover.compare(HISTORY_DB, rows_t)
        if prev_day:
            with st.expander(f"📊 지난 분석({prev_day})과 비교 — 신규 {sum(1 for d in diff if d['변화'] == '🆕 신규')}개 · "
                             f"빠짐 {sum(1 for d in diff if d['변화'] == '⬇️ 빠짐')}개", expanded=False):
                st.dataframe(pd.DataFrame(diff), hide_index=True, width='stretch')
    if kws and (no_supply or no_price):
        if not tmpl and no_supply:
            st.warning('차이나꾹 검색 주소가 아직 없어요. 위 [처음 한 번만]을 먼저 해 주세요. (쿠팡 시세는 지금도 확인돼요)')
        st.markdown(f"**🔎 아직 모르는 것** — 공급가: {', '.join(no_supply) or '없음'} / 쿠팡 시세: {', '.join(no_price) or '없음'}")
        if st.button('🤖 차이나꾹 공급가 + 쿠팡 시세 자동 확인 (크롬 확장 필요)', type='primary'):
            if _open_bg(_check_urls([k['키워드'] for k in kws])):
                st.rerun()
            else:
                st.warning('자동 확인은 Mac의 크롬에서만 돼요. 아래 버튼으로 직접 열어도 확장이 읽어 와요.')
        st.caption('누르면 크롬이 검색 화면을 하나씩 뒤에서 열어 가격만 읽고 자동으로 닫아요(키워드당 2번). 끝나면 이 화면이 다시 계산돼요.')
        with st.expander('직접 열기 · 판매가 직접 넣기', expanded=False):
            for k in sorted(set(no_supply) | set(no_price)):
                k1, k2, k3, k4 = st.columns([2, 2, 2, 1])
                if tmpl and k in no_supply:
                    k1.link_button(f'차이나꾹 검색 ↗ {k}', cg.search_url(tmpl, k))
                k2.link_button(f'쿠팡 보기 ↗ {k}', src.coupang_search_url(k))
                if k in no_price:
                    v = k3.number_input(f'{k} 판매가 (원)', min_value=0, value=0, step=500, key=f'mp_{k}')
                    if k4.button('저장', key=f'mps_{k}') and v > 0:
                        rc.remember_price(PRICES_DB, k, manual_price=v)
                        st.rerun()
    if rows_t:
        f1, f2, f3 = st.columns([2, 1, 1])
        view_mode = f1.radio('보기', ['🗂️ 카드 보기', '📋 표 보기'], horizontal=True, key='top_view')
        show_all = f2.checkbox(f'전체 {len(rows_t)}개 (끄면 TOP 20)', value=False, key='top_all')
        hide_bad = f3.checkbox('🔴 제외 숨기기', value=True, key='top_hide')
        sort_t = st.radio('정렬', ['총점 (추천)', '예상 이익 높은 순', '경쟁 낮은 순'], horizontal=True, key='top_sort')
        if sort_t == '예상 이익 높은 순':
            rows_t = sorted(rows_t, key=lambda r: -(r['1개당 순이익'] if r['1개당 순이익'] is not None else -1e9))
        elif sort_t == '경쟁 낮은 순':
            rows_t = sorted(rows_t, key=lambda r: (r.get('쿠팡 리뷰 중간값') if r.get('쿠팡 리뷰 중간값') is not None else 1e9, -(r['1개당 순이익'] or 0)))
        view_t = [r for r in rows_t if not (hide_bad and r['분류'] == '🔴 제외')]
        view_t = view_t if show_all else view_t[:20]
        rkey = lambda r: f"{r['키워드']}|{r['주소']}"  # noqa: E731
        chosen = []
        if view_mode == '📋 표 보기':
            cc = getattr(st, 'column_config', None)
            cfg = None
            if cc and hasattr(cc, 'CheckboxColumn'):
                cfg = {'선택': cc.CheckboxColumn('선택'), '사진': cc.ImageColumn('사진', width='small'),
                       '주소': cc.LinkColumn('상품관', display_text='열기'), '원본': cc.LinkColumn('1688 원본', display_text='열기')}
            ed = st.data_editor(pd.DataFrame(view_t), hide_index=True, width='stretch', key='today_editor', column_config=cfg,
                                disabled=[c for c in pd.DataFrame(view_t).columns if c != '선택']) if view_t else pd.DataFrame()
            chosen = [r for r in pd.DataFrame(ed).to_dict('records') if r.get('선택')]
        else:
            for i in range(0, len(view_t), 3):
                cols = st.columns(3)
                for col, r in zip(cols, view_t[i:i + 3]):
                    with col:
                        with st.container(border=True):
                            if r.get('사진'):
                                st.image(r['사진'])
                            st.markdown(ui.product_card(r), unsafe_allow_html=True)
                            if st.checkbox('선택', key='pick_' + rkey(r)):
                                chosen.append(r)
                            c_a, c_b = st.columns(2)
                            if c_a.button('상세 분석', key='det_' + rkey(r)):
                                st.session_state['detail_key'] = rkey(r)
                            if c_b.button('⚡ 원클릭 시작', key='go_' + rkey(r), type='primary'):
                                start_autopilot([r], S, prices)
                                go('⚡ 원클릭 작업실')
        st.caption(f"순이익 = 쿠팡 판매가 − 수수료 {S['fee_pct']}% − 상품 원가(구매처 환율·수수료·관세) − 국제배송 − "
                   f"{'로켓그로스' if S['use_rg'] else '국내 배송'} − 반품·불량 − 광고비 − 기타. 판매가는 쿠팡 시세 기록만 써요. "
                   '비용 기준은 [💰 실전 순이익 계산]에서 바꿔요.')
        b1, b2, b3 = st.columns(3)
        if b1.button(f'⚡ 선택 {len(chosen)}개 원클릭 시작', type='primary', disabled=not chosen):
            start_autopilot(chosen, S, prices)
            go('⚡ 원클릭 작업실')
        if b2.button(f'🛒 선택 {len(chosen)}개 소싱센터로 보내기', disabled=not chosen):
            n = send_to_sourcing(chosen)
            st.success(f'{n}개를 소싱센터(주문 바구니)에 담았어요.')
            go('🛒 차이나꾹 소싱센터', '🛒 주문 바구니')
        if b3.button(f'선택 {len(chosen)}개 차이나꾹 신청서 열기 (자동 입력)', disabled=not chosen):
            urls = [r['주소'] + f"#sd-order=chinaggook&qty={int(S['order_qty'])}" for r in chosen[:5]]
            import subprocess, sys as _sys
            if _sys.platform == 'darwin':
                for u in urls:
                    subprocess.Popen(['open', '-a', 'Google Chrome', u])
                st.success(f'{len(urls)}개 신청서를 크롬에서 열어 자동으로 채워요. 옵션(색상·사이즈)·주소를 확인하고 신청은 직접 눌러 주세요.')
            else:
                for u in urls:
                    st.link_button('신청서 열기 ↗', u)
            if len(chosen) > 5:
                st.caption('한 번에 5개까지 열어요.')
        det = next((r for r in rows_t if rkey(r) == st.session_state.get('detail_key')), None)
        if det:
            st.divider()
            with st.container(border=True):
                st.markdown(f"#### 🔍 상세 분석 — {ui.e(det['상품명'])}", unsafe_allow_html=True)
                st.markdown(ui.badge(det['분류']) + ui.badge('신뢰도 ' + str(det['신뢰도'])) + ui.badge(ui.competition(det))
                            + ui.badge('공급가 ' + str(det['공급가 상태'])) + ui.badge('시세 ' + str(det['시세 상태'])), unsafe_allow_html=True)
                st.markdown(ui.kpis([('총점', det['총점'], '100점 만점 (자료 부족 시 상한)', 'accent'),
                                     ('예상 판매가', ui.won(det['판매가']), det['판매가 근거'] or '쿠팡 시세 미확인', 'info'),
                                     ('1개당 순이익', ui.won(det['1개당 순이익']), f"마진율 {det['마진율(%)']}%" if det['마진율(%)'] is not None else '판매가 필요', 'good'),
                                     ('손익분기 판매가', ui.won(det['손익분기 판매가']), f"목표이익 판매가 {ui.won(det['목표이익 판매가'])}", '')]),
                            unsafe_allow_html=True)
                d1, d2 = st.columns(2)
                with d1:
                    st.markdown('**점수 구성**')
                    st.dataframe(pd.DataFrame([{'항목': k, '점수': det[f'{k} 점수'], '만점': m} for k, m in
                                               [('수요', 25), ('경쟁', 25), ('순이익', 25), ('차별화', 15), ('안정성', 10)]]),
                                 hide_index=True, width='stretch')
                    st.caption(det['점수 근거'])
                with d2:
                    st.markdown('**원가 구성 (1개)**')
                    st.dataframe(pd.DataFrame([
                        {'항목': '1688 가격', '값': f"¥{det['1688가(¥)']}"},
                        {'항목': '차이나꾹 원가', '값': ui.won(det['차이나꾹 원가'])},
                        {'항목': '예상 관세 / 수입부가세', '값': f"{ui.won(det['예상 관세'])} / {ui.won(det['예상 수입부가세'])}"},
                        {'항목': '국제배송(개당)', '값': ui.won(det['국제배송(개당)'])},
                        {'항목': 'MOQ / 최소 주문액', '값': f"{det['MOQ']} / {ui.won(det['최소 주문액(원)'])}"},
                        {'항목': '매칭도', '값': f"{det['매칭도(%)']}%"}, {'항목': '판매량', '값': det['판매량']}]),
                        hide_index=True, width='stretch')
                cc_d = compare.cards_for(compare.load(CARDS_DB), det['키워드'])
                col_d = collected.get(COLLECT_DB, det['주소'])
                crow, csum = compare.compare(det['상품명'], (col_d or {}).get('options'), (cc_d or {}).get('cards'), det['판매가'])
                st.markdown(f"**⚖️ 쿠팡 경쟁 상품 비교** — 확인일 {(cc_d or {}).get('date', '미확인')} · 동일성은 상품명·규격·옵션으로 추정")
                if crow:
                    st.caption(' · '.join(f'{k} {v:,}' if isinstance(v, int) else f'{k} {v}' for k, v in csum.items()))
                    st.dataframe(pd.DataFrame(crow[:15]), hide_index=True, width='stretch')
                else:
                    st.caption('쿠팡 경쟁 상품 목록이 아직 없어요 → [🤖 공급가·시세 자동 확인] (확장 v1.7)')
                l1, l2, l3 = st.columns(3)
                l1.link_button('차이나꾹 상품관 ↗', det['주소'])
                if det.get('원본'):
                    l2.link_button('원본 상품 ↗', det['원본'])
                l3.link_button('쿠팡 검색 ↗', src.coupang_search_url(det['키워드']))
                if st.button('⚡ 이 상품 원클릭 시작', type='primary', key='det_go'):
                    start_autopilot([det], S, prices)
                    go('⚡ 원클릭 작업실')
    elif kws:
        st.info('공급가·시세를 확인하면 여기에 많이 남는 순서로 나와요.')
    else:
        st.info('[오늘의 키워드 다시 뽑기]를 누르거나 키워드를 넣어 주세요.')

elif page == '📦 대량 상세페이지 제작':
    st.subheader('📦 대량 상세페이지 제작 — 상품 여러 개를 한 번에')
    st.caption('① 상품 고르기 → ② ChatGPT에 질문 글 붙여넣기 → ③ 답을 붙여 넣으면 상품별 상세페이지·쿠팡 상품명·키워드가 한꺼번에 완성돼요.')
    # 바구니·1688 저장 상품 + 직접 추가한 상품
    try:
        work = core.load_rows(WORK_DB)
    except core.CorruptDBError:
        work = []
    if not work:
        for i, r in enumerate(basket.load(BASKET_DB) + (core.load_rows(SRC_DB) if SRC_DB.exists() else [])):
            name = r.get('상품명') or r.get('중국어 상품명') or ''
            if not name:
                continue
            work.append({'id': f'P{i + 1}', '상품명': name, '특징 메모': '', '옵션': '', '판매가': r.get('판매가(원)') or r.get('판매가') or '',
                         '이미지': r.get('대표 이미지', ''), '공급처 링크': r.get('주문 링크') or r.get('1688 주소') or ''})
    if not work:
        work = [{'id': 'P1', '상품명': '', '특징 메모': '', '옵션': '', '판매가': '', '이미지': '', '공급처 링크': ''}]
    st.markdown('**① 상품 목록** — 바구니·1688에서 담은 상품이 자동으로 들어와요. 줄을 추가해 직접 넣어도 돼요. '
                '**특징 메모**에 소재·기능·구성 등 아는 내용을 적을수록 결과가 좋아져요.')
    edited_w = st.data_editor(pd.DataFrame(work), num_rows='dynamic', width='stretch', hide_index=True, key='work_editor')
    wrows = [r for r in pd.DataFrame(edited_w).fillna('').to_dict('records') if str(r.get('상품명', '')).strip()]
    for i, r in enumerate(wrows):
        r['id'] = str(r.get('id') or f'P{i + 1}')
    if st.button('상품 목록 저장'):
        core.save_rows(WORK_DB, wrows)
        st.success('저장했어요.')
    ids = [r['id'] for r in wrows]
    pick_ids = st.multiselect(f'상세페이지를 만들 상품 (한 번에 최대 {dp.MAX_BATCH}개)', ids, default=ids[:dp.MAX_BATCH],
                              format_func=lambda x: f"{x} · {next(r['상품명'] for r in wrows if r['id'] == x)[:30]}")
    tone = st.selectbox('말투', ['친근하고 개성 있게', '깔끔하고 신뢰감 있게', '발랄하고 트렌디하게', '고급스럽게'])
    st.markdown('**② ChatGPT에 질문하기** — 아래 글을 복사(오른쪽 위 아이콘)해서 ChatGPT에 붙여 넣으세요.')
    try:
        prompt = dp.build_prompt([r for r in wrows if r['id'] in pick_ids], tone)
        st.code(prompt, language='text')
        st.link_button('ChatGPT 열기 ↗', 'https://chatgpt.com/')
    except ValueError as e:
        st.info(str(e))
    st.markdown('**③ ChatGPT 답 붙여넣기** — 답 전체를 복사해서 붙여 넣으세요.')
    ans = st.text_area('ChatGPT 답', height=120, key='gpt_answer')
    if st.button('상세페이지 만들기', type='primary'):
        try:
            st.session_state['plans'] = dp.parse_answer(ans)
        except ValueError as e:
            st.error(str(e))
    plans = st.session_state.get('plans')
    if plans:
        by_id = {r['id']: dict(r, 이미지=[r.get('이미지')] if r.get('이미지') else []) for r in wrows}
        st.success(f'상세페이지 {len(plans)}개를 만들었어요. 아래에서 확인하고 한꺼번에 내려받거나 등록 준비 목록에 저장하세요.')
        htmls = {}
        for pl in plans:
            src_row = by_id.get(pl['id'], {})
            htmls[pl['id']] = dp.render_html(pl, src_row.get('이미지'))
            with st.expander(f"{pl['id']} · {pl['쿠팡상품명'] or '(상품명 없음)'} — {pl['컨셉']}"):
                st.markdown(f"**타깃** {pl['타깃']}  \n**검색키워드** {', '.join(pl['검색키워드'])}")
                if pl.get('확인필요'):
                    st.warning('확인 필요: ' + ' / '.join(map(str, pl['확인필요'])))
                try:
                    import streamlit.components.v1 as components
                    components.html(htmls[pl['id']], height=500, scrolling=True)
                except Exception:  # noqa: BLE001
                    st.code(htmls[pl['id']][:500], language='html')
        rows_c = dp.coupang_rows(plans, by_id)
        import io, zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            for pid, h in htmls.items():
                z.writestr(f'{pid}_상세페이지.html', h)
            z.writestr('쿠팡_등록정보.csv', pd.DataFrame(rows_c).to_csv(index=False).encode('utf-8-sig'))
        d1, d2 = st.columns(2)
        d1.download_button('상세페이지 전체 내려받기 (zip)', buf.getvalue(), 'detail_pages.zip', 'application/zip')
        if d2.button('등록 준비 목록에 저장'):
            ready = core.load_rows(READY_DB) if READY_DB.exists() else []
            have = {r['id'] for r in ready}
            for rc in rows_c:
                rc = dict(rc, 상세HTML=htmls[rc['id']], 상태='등록 준비')
                ready = [r for r in ready if r['id'] != rc['id']] + [rc] if rc['id'] in have else ready + [rc]
            core.save_rows(READY_DB, ready)
            st.success(f'{len(rows_c)}개를 등록 준비 목록에 저장했어요. 다음 단계: 쿠팡 대량 등록.')
        st.dataframe(pd.DataFrame(rows_c), hide_index=True, width='stretch')
        if nad.credentials():
            kw_pick = st.selectbox('검색수를 확인할 상품', [p['id'] for p in plans], key='kwchk')
            if st.button('이 상품 키워드 검색수 확인 (네이버)'):
                kws = next(p['검색키워드'] for p in plans if p['id'] == kw_pick)[:5]
                try:
                    st.dataframe(pd.DataFrame(nad.keyword_stats(kws, nad.credentials())).head(30), hide_index=True, width='stretch')
                except (ValueError, nad.NaverAdError) as e:
                    st.error(str(e))

elif page == '🛒 주문 바구니':
    st.subheader('🛒 주문 바구니 — 마진 좋은 상품을 모아서 주문')
    st.caption('오늘의 상품 발굴·추천 보드·과일 메뉴에서 담은 상품이 여기 모여요. [차이나꾹 신청서 열기]를 누르면 신청서가 자동으로 채워지고, '
               '신청·결제는 차이나꾹 화면에서 직접 하세요.')
    brows = basket.sorted_rows(basket.load(BASKET_DB))
    if not brows:
        st.info('아직 담은 상품이 없어요. [추천 보드]에서 키워드를 고르고 도매꾹 공급가를 찾은 뒤 [바구니에 담기]를 눌러 보세요.')
    else:
        sm = basket.summary(brows)
        b1, b2, b3, b4 = st.columns(4)
        b1.metric('담은 상품', f"{sm['상품 수']}개")
        b2.metric('주문 대기', f"{sm['주문 대기']}개")
        b3.metric('예상 매입액', f"{sm['예상 매입액']:,}원")
        b4.metric('예상 총이익', f"{sm['예상 총이익']:,}원")
        cc = getattr(st, 'column_config', None)
        cfg = None
        if cc and hasattr(cc, 'SelectboxColumn'):
            cfg = {'상태': cc.SelectboxColumn('상태', options=basket.STATUSES),
                   '주문 링크': cc.LinkColumn('주문하러 가기', display_text='주문하러 가기 ↗')}
        edited_b = st.data_editor(pd.DataFrame(brows), width='stretch', hide_index=True, key='basket_editor', column_config=cfg,
                                  disabled=['담은 날', '출처', '상품명', '공급가(원)', '판매가(원)', '1개당 순이익', '마진율(%)', '주문 링크', '키워드'])
        c1, c2 = st.columns(2)
        if c1.button('변경 저장 (상태·수량)'):
            core.save_rows(BASKET_DB, pd.DataFrame(edited_b).fillna('').to_dict('records'))
            st.success('저장했어요.')
        cg_wait = [r for r in brows if r.get('상태') == '담김' and 'domeggook.com' in str(r.get('주문 링크', ''))]
        S_b = src.load_settings(SETTINGS)
        if st.button(f'🛒 담긴 차이나꾹 상품 {len(cg_wait)}개 신청서 열기 (자동 입력, 최대 5개)', type='primary', disabled=not cg_wait):
            urls_b = [r['주소'] if r.get('주소') else r['주문 링크'] for r in cg_wait[:5]]
            urls_b = [u + f"#sd-order=chinaggook&qty={int(S_b['order_qty'])}" for u in urls_b]
            import subprocess, sys as _sys
            if _sys.platform == 'darwin':
                for u in urls_b:
                    subprocess.Popen(['open', '-a', 'Google Chrome', u])
                st.success(f'{len(urls_b)}개 신청서를 크롬에서 열어 채워요. 옵션·주소 확인 후 신청은 직접 눌러 주세요.')
            else:
                for u in urls_b:
                    st.link_button('신청서 열기 ↗', u)
        if c2.button('취소한 상품 정리'):
            core.save_rows(BASKET_DB, [r for r in brows if r.get('상태') != '취소'])
            st.rerun()
        st.caption('주문을 마치면 상태를 [주문함]으로 바꾸고 [변경 저장]을 누르세요. '
                   '도매꾹·도매매는 Private API 권한이 승인되면 여기서 [승인 → 자동 발주]로 바뀝니다.')

elif page == '추천 보드 (키워드 → 마진)':
    st.subheader('추천 보드 — 키워드 누르면 틈새 키워드 · 마진 예상')
    S = src.load_settings(SETTINGS)
    rate = get_rate()
    st.markdown('**① 카테고리를 누르거나 키워드를 입력하세요**')
    pcols = st.columns(len(src.PRESETS))
    for i, (pname, pkws) in enumerate(src.PRESETS.items()):
        if pcols[i].button(pname, key=f'preset_{pname}'):
            st.session_state['board_seeds'] = ', '.join(pkws)
            st.session_state['board_go'] = True
    seeds = st.text_input('🔎 찾을 상품·키워드 (아무거나 입력, 쉼표로 최대 5개)', st.session_state.get('board_seeds', '요가복, 중년 여성 요가복'))
    go = st.button('틈새 키워드 찾기', type='primary') or st.session_state.pop('board_go', False)
    ncreds = nad.credentials()
    seed_list = [x.strip() for x in seeds.split(',') if x.strip()][:5]
    if go:
        if ncreds:
            try:
                st.session_state['board_rows'] = nad.keyword_stats(seed_list, ncreds)
            except (ValueError, nad.NaverAdError) as e:
                st.error(f'조회 실패: {e}')
        else:
            st.session_state['board_rows'] = [{'키워드': k, 'PC 검색수': None, '모바일 검색수': None, '월 검색수 합계': None,
                                               '경쟁정도': '키 없음', '광고 노출 깊이': None} for k in seed_list]
    if not ncreds:
        st.info('네이버 검색광고 키를 넣으면 **검색수·경쟁정도·연관 틈새 키워드**까지 나와요. '
                '(왼쪽 [키워드 분석] 메뉴의 🔐 키 저장) 지금은 입력한 키워드로만 마진을 계산합니다.')
    brows = st.session_state.get('board_rows')
    if brows:
        if ncreds and brows and brows[0].get('월 검색수 합계') is not None:
            niche = nad.niche_rows(brows)
            show = niche if niche else sorted(brows, key=lambda r: -r['월 검색수 합계'])[:30]
            st.markdown(f"**② 틈새 키워드 {len(niche)}개** (검색수 1,000~30,000 · 경쟁 낮음/중간)" if niche
                        else '**② 기준에 맞는 틈새 키워드가 없어 검색수 많은 순으로 보여 드려요**')
        else:
            show = brows
            st.markdown('**② 키워드**')
        df_b = pd.DataFrame(show)
        ev = st.dataframe(df_b, hide_index=True, width='stretch', on_select='rerun', selection_mode='single-row', key='board_table')
        picked = []
        try:
            picked = list(ev.selection.rows)
        except AttributeError:
            pass
        names = [r['키워드'] for r in show]
        idx = picked[0] if picked else 0
        kw = st.selectbox('③ 마진을 볼 키워드 (표에서 줄을 눌러도 돼요)', names, index=min(idx, len(names) - 1))
        row = next(r for r in show if r['키워드'] == kw)
        st.markdown(f'### 「{kw}」')
        if row.get('월 검색수 합계') is not None:
            st.caption(f"네이버 월 검색수 {row['월 검색수 합계']:,} · 경쟁정도 {row['경쟁정도']}")
        cn = src.to_chinese(kw)
        l1, l2 = st.columns(2)
        l1.link_button('쿠팡에서 판매가 보기 ↗', src.coupang_search_url(kw))
        l2.link_button(f'1688에서 찾기 ↗ ({cn})', src.search_url(cn))
        st.caption('쿠팡 검색 결과가 열리면 즐겨찾기의 **[상품 가져오기]**를 누르고, 아래에 붙여 넣으세요. 상위 상품 가격·리뷰를 자동 분석합니다.')
        cp_raw = st.text_area('쿠팡 검색 결과 붙여넣기', height=70, key=f'cpraw_{kw}')
        if st.button('쿠팡 가격 분석', key=f'cpbtn_{kw}'):
            try:
                it = src.parse_clipboard(cp_raw)
                if it['mode'] != 'coupang' or not it['coupang']:
                    st.error('쿠팡 검색 결과에서 상품을 못 찾았어요. 쿠팡 검색 결과 화면에서 [상품 가져오기]를 눌렀는지 확인해 주세요.')
                else:
                    st.session_state[f'cp_{kw}'] = it['coupang']
                    rc.remember_price(PRICES_DB, kw, src.coupang_summary(it['coupang']))
            except src.ParseError as e:
                st.error(str(e))
        cards = st.session_state.get(f'cp_{kw}')
        rec_price = 0
        if cards:
            sm = src.coupang_summary(cards)
            rec_price = sm['추천 판매가'] or 0
            st.info(f"쿠팡 상위 {sm['분석 상품 수']}개(광고 제외) — 가격 {sm['최저가']:,}~{sm['최고가']:,}원, 중간 {sm['중간 가격']:,}원 · "
                    f"리뷰 중간값 {sm['리뷰 수 중간값']:,}개 → 경쟁 **{sm['경쟁 강도']}** · 로켓배송 {sm['로켓배송 비율(%)']}% · "
                    f"**추천 판매가 {rec_price:,}원** (중간 가격보다 살짝 낮게)")
            with st.expander('쿠팡 상위 상품 보기'):
                st.dataframe(pd.DataFrame(cards).drop(columns=['사진']), hide_index=True, width='stretch')
        sell = st.number_input('판매가 (원) — 쿠팡 분석값이 자동으로 들어가요. 직접 고쳐도 됩니다', min_value=0, value=int(rec_price),
                               step=1000, key=f'sell_{kw}_{rec_price}')
        if sell > 0:
            maxc = src.max_purchase_cny(sell, rate, S)
            if maxc > 0:
                st.success(f"**{sell:,}원**에 팔 때 목표 마진 {S['target_margin']:g}%를 남기려면 "
                           f"**1688 매입가가 ¥{maxc:g} 이하**여야 해요 (약 {maxc * rate:,.0f}원).")
            else:
                st.error('이 판매가로는 배송비·수수료를 빼면 목표 마진이 안 나와요. 더 비싸게 팔 수 있는 키워드를 찾아보세요.')
            buy = st.number_input('1688에서 찾은 매입가 (위안) — 넣으면 바로 판정', min_value=0.0, value=0.0, step=0.5, key=f'buy_{kw}')
            if buy > 0:
                cost = src.auto_calc(buy, rate, S)['cost']
                p, mg = src.profit_at(sell, cost['총원가(원)'], S['fee_pct'])
                label, kind = src.verdict(mg, S['target_margin'])
                getattr(st, kind)(f'{label} — {sell:,}원에 팔면 1개당 약 **{p:,}원** 남아요 (마진 {mg}%, 총원가 {cost["총원가(원)"]:,}원)')
        st.markdown('---')
        st.markdown('**🇰🇷 국내 도매 공급가 자동 조회 (도매꾹·도매매)**')
        has_dg = key_box('도매꾹', dg.SERVICE, [dg.KEY_NAME], ['도매꾹 Open API 키 (aid)'],
                         '도매꾹 로그인 → Open API 신청 메뉴에서 받은 **API 키(aid)**를 넣으세요.')
        g1, g2 = st.columns(2)
        with g1:
            dg_market = st.selectbox('어디서', list(dg.MARKETS), format_func=dg.MARKETS.get, key=f'dgm_{kw}')
        with g2:
            dg_sort = st.selectbox('정렬', list(dg.SORTS), format_func=dg.SORTS.get, key=f'dgs_{kw}')
        if st.button('도매꾹에서 공급가 찾기', disabled=not has_dg, key=f'dgbtn_{kw}'):
            try:
                st.session_state[f'dg_{kw}'] = dg.search(kw, dg.api_key(), dg_market, 50, dg_sort)
            except (ValueError, dg.DomeError) as e:
                st.error(f'도매꾹 조회 실패: {e}')
        dres = st.session_state.get(f'dg_{kw}')
        if dres:
            items, total = dres
            ranked_dg = dg.rank(items, sell, S)
            good = sum(1 for r in ranked_dg if r['판정'] == '✅ 팔 만해요')
            basis = f'판매가 {sell:,}원 기준' if sell else '목표 마진으로 계산한 추천 판매가 기준'
            st.success(f'도매꾹 검색 {total:,}개 중 {len(items)}개 계산 ({basis}) → **팔 만한 상품 {good}개**')
            cc = getattr(st, 'column_config', None)
            cfg = {'사진': cc.ImageColumn('사진', width='small'), '주소': cc.LinkColumn('주소', display_text='열기')} if cc else None
            st.dataframe(pd.DataFrame(ranked_dg), hide_index=True, width='stretch', column_config=cfg)
            st.caption('배송비는 도매꾹에 표시된 1건 기준 금액이에요. 최소구매수량이 1보다 크면 묶음으로 사야 해요.')
            pick_dg = st.multiselect('🛒 바구니에 담을 상품', range(len(ranked_dg)), key=f'dgpick_{kw}',
                                     format_func=lambda i: f"{i + 1}. {ranked_dg[i]['판정']} {ranked_dg[i]['상품명'][:28]} (+{ranked_dg[i]['1개당 순이익']:,}원)")
            if st.button('선택한 상품 바구니에 담기', disabled=not pick_dg, key=f'dgadd_{kw}'):
                n = basket.add(BASKET_DB, [{'출처': '도매매' if dg_market == 'supply' else '도매꾹', '상품명': ranked_dg[i]['상품명'],
                                            '공급가(원)': ranked_dg[i]['총원가'], '판매가(원)': ranked_dg[i]['판매가'],
                                            '1개당 순이익': ranked_dg[i]['1개당 순이익'], '마진율(%)': ranked_dg[i]['마진율(%)'],
                                            '주문 링크': ranked_dg[i]['주소'], '키워드': kw} for i in pick_dg])
                st.success(f'{n}개를 바구니에 담았어요. 왼쪽 [🛒 주문 바구니]에서 주문하세요.')
        st.caption(f"계산 기본값: 수수료 {S['fee_pct']:g}% · 국제배송 {S['intl_krw']:,}원 · 목표 마진 {S['target_margin']:g}% "
                   '— [1688 상품 가져오기] 메뉴의 ⚙️ 기본값에서 바꿀 수 있어요.')

elif page == '과일 마진 계산':
    st.subheader('과일 마진 계산')
    Sf = src.load_settings(SETTINGS)
    t1, t2, t3 = st.tabs(['① 공급처 가격 비교 (위탁)', '② 직접 매입 계산', '③ 과일 공급처 목록'])
    with t1:
        st.caption('여러 공급처에서 받은 같은 과일의 공급가를 넣으면, 어디가 가장 많이 남는지 순서대로 보여 줘요. '
                   '판매가를 비워 두면 목표 마진으로 추천가를 계산해요.')
        q1, q2, q3 = st.columns(3)
        qfee = q1.number_input('마켓 수수료율 (%)', min_value=0.0, max_value=70.0, value=float(Sf['fee_pct']), step=0.5, key='qfee')
        qtarget = q2.number_input('목표 마진율 (%)', min_value=0.0, max_value=80.0, value=float(Sf['target_margin']), step=1.0, key='qtarget')
        qextra = q3.number_input('반품·CS 예비비 (원, 1건)', min_value=0, value=500, step=100, key='qextra')
        try:
            saved_q = core.load_rows(QUOTES_DB)
        except core.CorruptDBError as e:
            st.error(str(e)); saved_q = []
        base_df = pd.DataFrame(saved_q or [{'공급처': '', '품목': '사과', '중량(kg)': 5.0, '공급가(원)': 0, '배송비 포함': True,
                                            '별도 배송비(원)': 0, '판매가(원)': 0}], columns=fruit.QUOTE_COLUMNS)
        edited = st.data_editor(base_df, num_rows='dynamic', width='stretch', key='quotes_editor',
                                column_config={'공급처': st.column_config.SelectboxColumn('공급처', options=[s['공급처'] for s in fruit.SUPPLIERS] + ['기타'])}
                                if getattr(st, 'column_config', None) and hasattr(st.column_config, 'SelectboxColumn') else None)
        if st.button('견적 저장'):
            core.save_rows(QUOTES_DB, pd.DataFrame(edited).fillna('').to_dict('records'))
            st.success('저장했어요.')
        ranked_q = fruit.rank_quotes(pd.DataFrame(edited).fillna('').to_dict('records'), qfee, qtarget, qextra)
        if ranked_q:
            best = ranked_q[0]
            st.success(f"추천: **{best['공급처']}**의 {best['품목']} — {best['판매가']:,}원에 팔면 1건당 약 "
                       f"**{best['1건당 순이익']:,}원** 남아요 (마진 {best['마진율(%)']}%)")
            st.dataframe(pd.DataFrame(ranked_q), hide_index=True, width='stretch')
            links = {s['공급처']: s['주소'] for s in fruit.SUPPLIERS}
            fpick = st.multiselect('🛒 바구니에 담을 견적', range(len(ranked_q)), default=[0], key='fpick',
                                   format_func=lambda i: f"{ranked_q[i]['판정']} {ranked_q[i]['공급처']} {ranked_q[i]['품목']} (+{ranked_q[i]['1건당 순이익']:,}원)")
            if st.button('선택한 견적 바구니에 담기', disabled=not fpick):
                n = basket.add(BASKET_DB, [{'출처': f"과일·{ranked_q[i]['공급처']}", '상품명': f"{ranked_q[i]['품목']} {ranked_q[i]['중량(kg)'] or ''}kg",
                                            '공급가(원)': ranked_q[i]['1건 원가'], '판매가(원)': ranked_q[i]['판매가'],
                                            '1개당 순이익': ranked_q[i]['1건당 순이익'], '마진율(%)': ranked_q[i]['마진율(%)'],
                                            '주문 링크': links.get(ranked_q[i]['공급처'], '')} for i in fpick])
                st.success(f'{n}개를 바구니에 담았어요.' if n else '이미 바구니에 있는 공급처예요.')
        else:
            st.info('공급처와 공급가를 한 줄 이상 넣으면 비교가 시작돼요. 표 아래 + 를 누르면 줄이 추가돼요.')
    with t3:
        st.caption('재고 없이 주문이 들어올 때 산지에서 바로 보내 주는 과일 위탁 공급처예요. 특징은 각 업체 소개 문구 기준이며, '
                   '처음엔 같은 과일을 2~3곳에서 1건씩 주문해 맛·포장·배송을 비교해 보세요.')
        cc = getattr(st, 'column_config', None)
        st.dataframe(pd.DataFrame(fruit.SUPPLIERS), hide_index=True,
                     column_config={'주소': cc.LinkColumn('주소', display_text='열기 ↗')} if cc else None)
    with t2:
        st.caption('과일은 선별·상처로 버리는 양(손실률)과 냉장 택배비가 마진을 크게 좌우해요. 값은 실제로 확인한 금액을 넣어 주세요.')
        f1, f2, f3 = st.columns(3)
        with f1:
            fname = st.selectbox('과일', fruit.FRUITS)
            box_price = st.number_input('도매가 (원, 1박스)', min_value=0, value=0, step=1000,
                                        help='가락시장 경락가, 산지 직거래가, 도매처 견적 등')
            box_kg = st.number_input('1박스 중량 (kg)', min_value=0.1, value=5.0, step=0.5)
        with f2:
            sell_kg = st.number_input('판매 단위 (kg)', min_value=0.1, value=2.0, step=0.5)
            loss = st.number_input('선별·손실률 (%)', min_value=0.0, max_value=90.0, value=10.0, step=1.0)
            pack = st.number_input('포장재 (원, 1건)', min_value=0, value=1500, step=100, help='박스·완충재·아이스팩 등')
        with f3:
            ship = st.number_input('택배비 (원, 1건)', min_value=0, value=4000, step=500, help='냉장이면 더 비쌀 수 있어요')
            ffee = st.number_input('마켓 수수료율 (%)', min_value=0.0, max_value=70.0, value=float(Sf['fee_pct']), step=0.5)
            ftarget = st.number_input('목표 마진율 (%)', min_value=0.0, max_value=80.0, value=float(Sf['target_margin']), step=1.0)
        if box_price <= 0:
            st.info('도매가(1박스)를 넣으면 바로 계산돼요.')
        else:
            fc = fruit.fruit_cost(box_price, box_kg, sell_kg, loss, pack, ship)
            fsell = st.number_input('실제 판매가 (원) — 비워 두면 추천가로 계산', min_value=0, value=0, step=500)
            plan = fruit.fruit_price_plan(fc['총원가'], ffee, ftarget, fsell)
            label, kind = src.verdict(plan['마진율(%)'], ftarget) if plan['판매가'] else ('계산 불가', 'error')
            getattr(st, kind)(f"{label} — {fname} {sell_kg:g}kg을 **{plan['판매가']:,}원**에 팔면 1건당 약 "
                              f"**{plan['1건당 순이익']:,}원** 남아요 (마진 {plan['마진율(%)']}%)")
            m1, m2, m3 = st.columns(3)
            m1.metric('1건 총원가', f"{fc['총원가']:,}원")
            m2.metric('추천 판매가', f"{plan['추천 판매가']:,}원" if plan['추천 판매가'] else '계산 불가')
            m3.metric('1건당 순이익', f"{plan['1건당 순이익']:,}원")
            st.dataframe(pd.DataFrame([fc]), hide_index=True, width='stretch')
            st.link_button('쿠팡에서 이 과일 판매가 보기 ↗', src.coupang_search_url(f'{fname} {sell_kg:g}kg'))
        st.markdown('---')
        st.markdown('**공영도매시장 정산가격 자동 연결 (준비 단계)**')
        has_kat = key_box('공공데이터포털', fruit.SERVICE, [fruit.KEY_NAME], ['공공데이터포털 인증키 (일반 인증키)'],
                          'data.go.kr → "전국 공영도매시장 정산정보"(한국농수산식품유통공사) 활용신청 → 마이페이지의 **일반 인증키**를 넣으세요.')
        pdate = st.date_input('정산일자 (최근 평일)', date.today() - timedelta(days=1))
        if st.button('연결 확인 (응답 구조 보기)', disabled=not has_kat):
            try:
                recs = fruit.probe_kat(fruit.data_key(), pdate.isoformat())
                if recs:
                    st.success(f'연결 성공! 첫 {len(recs)}건의 항목 이름과 값이에요. 이 화면을 Claude에게 보내 주시면 과일 가격 자동 채우기를 붙일게요.')
                    st.dataframe(pd.DataFrame(recs), hide_index=True, width='stretch')
                else:
                    st.warning('연결은 됐지만 그날 데이터가 없어요. 다른 평일로 바꿔 보세요.')
            except fruit.FruitAPIError as e:
                st.error(f'연결 실패: {e}')

elif page == '키워드 분석 (네이버 검색광고)':
    st.subheader('키워드 분석 — 월간 검색수 · 경쟁정도 · 틈새 후보')
    st.info('네이버 검색광고 공식 키워드 도구 API로 **조회만** 합니다. 광고를 만들거나 돈이 나가지 않습니다. '
            '검색수는 네이버 기준 최근 한 달 값이며, 쿠팡 검색수와는 다릅니다.')
    ncreds = nad.credentials()
    with st.expander('🔐 네이버 검색광고 키 저장 (처음 한 번만)', expanded=not ncreds):
        st.markdown('searchad.naver.com 로그인 → **광고시스템** → **도구 → API 사용 관리** → '
                    '**네이버 검색광고 API 서비스 신청** → 나오는 **액세스라이선스 / 비밀키 / CUSTOMER_ID**를 아래에 넣으세요.')
        if nad.keychain_available():
            with st.form('naverad_keys', clear_on_submit=True):
                k_api = st.text_input('액세스라이선스 (API KEY)', type='password')
                k_sec = st.text_input('비밀키 (SECRET KEY)', type='password')
                k_cus = st.text_input('CUSTOMER_ID (숫자)')
                ok = st.form_submit_button('키체인에 저장')
            if ok:
                try:
                    nad.keychain_save({nad.ENV_API: k_api, nad.ENV_SECRET: k_sec, nad.ENV_CUSTOMER: k_cus})
                    st.rerun()
                except (ValueError, RuntimeError) as e:
                    st.error(str(e))
            if ncreds and st.button('저장된 네이버 검색광고 키 지우기'):
                nad.keychain_delete(); st.rerun()
        else:
            st.info('키체인 저장은 Mac에서만 됩니다.')
    if ncreds:
        st.success('네이버 검색광고 키가 준비되어 있어요.')
    seeds = st.text_input('분석할 키워드 (쉼표로 구분, 최대 5개)', '요가복, 중년 여성 요가복, 필라테스복, 운동 레깅스, 빅사이즈 요가복')
    if st.button('검색수 · 연관 키워드 조회', type='primary', disabled=not ncreds):
        try:
            st.session_state['kw_rows'] = nad.keyword_stats([s for s in seeds.split(',')], ncreds)
        except (ValueError, nad.NaverAdError) as e:
            st.error(f'조회 실패: {e}')
    kw = st.session_state.get('kw_rows')
    if kw:
        st.caption(f'연관 키워드 포함 {len(kw)}개 · 출처: 네이버 검색광고 키워드 도구 · "< 10"은 5로 계산')
        c1, c2, c3 = st.columns(3)
        with c1:
            lo = st.number_input('최소 월 검색수', min_value=0, value=1000, step=500)
        with c2:
            hi = st.number_input('최대 월 검색수', min_value=0, value=30000, step=1000)
        with c3:
            word = st.text_input('반드시 들어갈 단어 (선택)', '')
        niche = nad.niche_rows(kw, lo, hi, must_contain=word)
        st.markdown(f'**틈새 후보 {len(niche)}개** — 검색수 {lo:,}~{hi:,}, 경쟁정도 낮음·중간 (기준은 위에서 바꿀 수 있어요)')
        if niche:
            st.dataframe(pd.DataFrame(niche), hide_index=True, width='stretch')
        with st.expander(f'전체 결과 {len(kw)}개 보기'):
            st.dataframe(pd.DataFrame(kw).sort_values('월 검색수 합계', ascending=False), hide_index=True, width='stretch')
        st.download_button('키워드 결과 CSV', pd.DataFrame(kw).to_csv(index=False).encode('utf-8-sig'), 'keywords.csv', 'text/csv')
        st.caption('다음: 틈새 후보 키워드로 쿠팡에서 직접 검색해 상위 상품의 리뷰 수·가격을 확인하세요. 경쟁정도는 네이버 광고 경쟁 기준입니다.')

elif page == '1688 → 아이엠스피드 주문':
    st.subheader('1688 → 쿠팡 판매가 → 마진 → 아이엠스피드 주문')
    S = src.load_settings(SETTINGS)
    rate = get_rate()
    ext_dir = Path(__file__).parent / 'chrome_extension'
    with st.expander('⭐ 가장 편한 방법: 크롬 확장 [쇼핑몰 도우미] 설치 (1688 화면에서 바로 판정·자동 입력)', expanded=True):
        st.markdown(
            '설치하면 **1688 상품 화면 오른쪽에 도우미 패널**이 떠요. **[① 쿠팡 시세 확인]** → 추천 판매가·마진 판정이 자동, '
            '**[② 아이엠스피드로 주문]** → 신청서 자동 입력. 사장님은 **신청·결제만** 누르면 돼요.\n\n'
            '**설치 (한 번만)**\n'
            '1. 크롬 주소창에 `chrome://extensions` 입력 → Enter\n'
            '2. 오른쪽 위 **개발자 모드** 켜기\n'
            '3. **압축해제된 확장 프로그램을 로드합니다** 클릭 → 아래 폴더 선택\n'
            '4. 퍼즐(🧩) 아이콘에서 **쇼핑몰 도우미** 📌 고정 → 아이콘을 누르면 수수료·배송비 등 기본값 설정')
        st.code(str(ext_dir), language='text')
        st.caption('아래 화면은 확장을 설치하지 않았을 때 쓰는 방법이에요 (복사·붙여넣기 방식).')
    with st.expander('처음 한 번만: 크롬 즐겨찾기에 버튼 2개 만들기', expanded=False):
        st.markdown('즐겨찾기 줄 빈 곳 **우클릭 → 페이지 추가** → 이름을 쓰고, URL 칸에 아래 코드를 붙여 넣어 저장하세요. '
                    '(회색 칸 오른쪽 위 복사 아이콘)')
        st.markdown('**① 상품 가져오기** — 1688·쿠팡 화면에서 누르면 상품 정보를 복사')
        st.code(src.BOOKMARKLET, language='javascript')
        st.markdown('**② 아이엠스피드 채우기** — 아이엠스피드 신청서에서 누르면 상품URL·옵션·수량·단가를 자동 입력 (신청은 직접)')
        st.code(imspeed.FILL_BOOKMARKLET, language='javascript')

    st.markdown('### ① 1688 상품')
    st.caption('1688 상품 **상세 화면**(또는 1688 플러그인으로 찾은 상품)에서 [상품 가져오기]를 누르고 붙여 넣으세요.')
    raw1 = st.text_area('1688 상품 붙여넣기', height=70, key='im_raw1')
    if st.button('1688 상품 불러오기'):
        try:
            it1 = src.parse_clipboard(raw1)
            if it1['mode'] == 'coupang':
                st.error('쿠팡 화면이에요. 1688 상품 화면에서 [상품 가져오기]를 눌러 주세요.')
            else:
                if it1['mode'] == 'list':
                    st.warning('검색 결과 화면이에요. 주문할 상품을 클릭해 상세 화면에서 다시 가져오면 더 정확해요.')
                st.session_state['im_item'] = it1
        except src.ParseError as e:
            st.error(str(e))
    item = st.session_state.get('im_item')
    if not item:
        st.info('1688 상품을 먼저 불러와 주세요.')
    else:
        if item['images']:
            st.image(item['images'][:4], width=100)
        st.markdown(f"**{item['title_cn'] or '(상품명 못 찾음)'}**")
        cands = item['price_candidates']
        price_cny = st.number_input('매입가 (위안, 1개당) — 자동으로 찾은 값, 다르면 고치세요', min_value=0.0,
                                    value=float(cands[0]) if cands else 0.0, step=0.5, key='im_price')
        opt_hint = ' / '.join(f"{k}: {', '.join(v[:6])}" for k, v in item['options'].items())
        if opt_hint:
            st.caption('찾은 옵션: ' + opt_hint)

        st.markdown('### ② 쿠팡 판매가')
        ckw = st.text_input('쿠팡 검색어 (한국어)', st.session_state.get('im_ckw', ''), key='im_ckw')
        if ckw:
            st.link_button('쿠팡에서 검색 ↗', src.coupang_search_url(ckw))
        st.caption('쿠팡 검색 결과에서 [상품 가져오기]를 누르고 붙여 넣으면 판매가를 추천해 드려요.')
        raw2 = st.text_area('쿠팡 검색 결과 붙여넣기', height=70, key='im_raw2')
        if st.button('쿠팡 가격 분석', key='im_cp'):
            try:
                it2 = src.parse_clipboard(raw2)
                if it2['mode'] != 'coupang' or not it2['coupang']:
                    st.error('쿠팡 검색 결과에서 상품을 못 찾았어요.')
                else:
                    st.session_state['im_cards'] = it2['coupang']
                    if ckw:
                        rc.remember_price(PRICES_DB, ckw, src.coupang_summary(it2['coupang']))
            except src.ParseError as e:
                st.error(str(e))
        rec = 0
        cards = st.session_state.get('im_cards')
        if cards:
            sm = src.coupang_summary(cards)
            rec = sm['추천 판매가'] or 0
            st.info(f"쿠팡 상위 {sm['분석 상품 수']}개 — {sm['최저가']:,}~{sm['최고가']:,}원, 중간 {sm['중간 가격']:,}원 · "
                    f"경쟁 {sm['경쟁 강도']} → **추천 판매가 {rec:,}원**")
        sell = st.number_input('판매가 (원)', min_value=0, value=int(rec), step=500, key=f'im_sell_{rec}')

        st.markdown('### ③ 마진 판정')
        calc = src.auto_calc(price_cny, rate, S)
        cost = calc['cost']['총원가(원)']
        good = False
        if price_cny > 0 and sell > 0:
            p, mg = src.profit_at(sell, cost, S['fee_pct'])
            label, kind = src.verdict(mg, S['target_margin'])
            good = kind == 'success'
            getattr(st, kind)(f'{label} — {sell:,}원에 팔면 1개당 약 **{p:,}원** 남아요 (마진 {mg}%, 총원가 {cost:,}원)')
        elif price_cny > 0:
            st.info(f'판매가를 넣으면 판정해요. 참고: 목표 마진 기준 추천가는 {calc["추천 판매가"]:,}원이에요.' if calc['추천 판매가'] else '판매가를 넣어 주세요.')

        st.markdown('### ④ 아이엠스피드 주문')
        if price_cny > 0 and sell > 0 and not good:
            st.warning('마진이 목표보다 낮아요. 그래도 주문하려면 아래를 진행하세요.')
        o1, o2 = st.columns([3, 1])
        option = o1.text_input('주문할 옵션 (중국어 그대로, 예: 黑色 XL)', key='im_opt')
        qty = o2.number_input('수량', min_value=1, value=1, step=1, key='im_qty')
        memo = st.text_input('요청사항 (선택)', key='im_memo')
        try:
            order_json = imspeed.build_order(item['url'], item['title_cn'], option, qty, price_cny, memo)
            st.markdown('**1) 주문 정보 복사** — 아래 칸 오른쪽 위 복사 아이콘을 누르세요')
            st.code(order_json, language='json')
            st.markdown('**2) 아이엠스피드 신청서 열기** → 신청서 화면에서 즐겨찾기의 **[아이엠스피드 채우기]**를 누르세요. '
                        '초록 테두리 칸이 자동으로 채워져요. 내용을 확인하고 **신청·결제는 직접** 눌러 주세요.')
            st.link_button('아이엠스피드 신청서 열기 ↗', S['imspeed_url'])
            if st.button('🛒 바구니에도 담기', key='im_basket'):
                n = basket.add(BASKET_DB, [{'출처': '1688→아이엠스피드', '상품명': item['title_cn'], '공급가(원)': cost,
                                            '판매가(원)': sell, '1개당 순이익': src.profit_at(sell, cost, S['fee_pct'])[0] if sell else 0,
                                            '마진율(%)': src.profit_at(sell, cost, S['fee_pct'])[1] if sell else None,
                                            '주문 링크': item['url']}])
                st.success('바구니에 담았어요.' if n else '이미 바구니에 있어요.')
        except ValueError as e:
            st.error(str(e))
        with st.expander('아이엠스피드 신청서 주소 바꾸기'):
            new_url = st.text_input('신청서 화면 주소', S['imspeed_url'], key='im_url')
            if st.button('주소 저장', key='im_url_save'):
                S['imspeed_url'] = new_url.strip() or imspeed.DEFAULT_URL
                src.save_settings(SETTINGS, S)
                st.success('저장했어요.')

elif page == '1688 상품 가져오기':
    st.subheader('1688 상품 → 자동 원가·마진 계산')
    st.caption('붙여 넣기만 하면 환율·배송비·수수료를 자동으로 넣어 계산하고, 팔 만한지 판정합니다. '
               '프로그램이 1688에 직접 접속하지는 않습니다.')
    S = src.load_settings(SETTINGS)
    rate = get_rate()
    with st.expander('⚙️ 계산 기본값 (처음 한 번만 설정하면 모든 상품에 자동 적용)', expanded=not SETTINGS.exists()):
        with st.form('defaults'):
            d1, d2 = st.columns(2)
            with d1:
                v_market = st.selectbox('주로 파는 마켓', MARKETS, index=MARKETS.index(S['market']) if S['market'] in MARKETS else 0)
                v_fee = st.number_input('마켓 총 수수료율 (%) — WING에서 카테고리 수수료 확인', 0.0, 70.0, float(S['fee_pct']), 0.5)
                v_target = st.number_input('목표 마진율 (%)', 0.0, 80.0, float(S['target_margin']), 1.0)
                v_rate_add = st.number_input('환전·결제 수수료 (환율에 더할 %)', 0.0, 20.0, float(S['rate_add_pct']), 0.5)
            with d2:
                v_cn = st.number_input('중국 내 배송비 (위안, 1개당)', 0.0, 1000.0, float(S['cn_ship_cny']), 0.5)
                v_agent = st.number_input('구매대행·배대지 수수료 (원, 1개당)', 0, 1000000, int(S['agent_krw']), 100)
                v_intl = st.number_input('국제배송비 (원, 1개당)', 0, 1000000, int(S['intl_krw']), 500)
                v_duty = st.number_input('관부가세 (%) — 목록통관 면세면 0', 0.0, 100.0, float(S['duty_pct']), 1.0)
                v_extra = st.number_input('포장·반품 예비비 (원)', 0, 1000000, int(S['extra_krw']), 100)
            if st.form_submit_button('기본값 저장'):
                S.update(market=v_market, fee_pct=v_fee, target_margin=v_target, rate_add_pct=v_rate_add,
                         cn_ship_cny=v_cn, agent_krw=v_agent, intl_krw=v_intl, duty_pct=v_duty, extra_krw=v_extra)
                src.save_settings(SETTINGS, S)
                st.success('저장했어요. 이제 붙여 넣기만 하면 이 값으로 계산합니다.')
    with st.expander('처음 한 번만: 크롬에 [상품 가져오기] 버튼 만들기 (1688·쿠팡 공용)', expanded=False):
        st.markdown(
            '1. 아래 회색 칸 **오른쪽 위 구석의 복사 아이콘**을 누릅니다.\n'
            '2. 크롬 즐겨찾기 줄(주소창 바로 아래)의 **빈 곳을 오른쪽 클릭 → 페이지 추가...**\n'
            '3. 이름 `상품 가져오기`, URL 칸은 지우고 `Command + V` → 저장\n\n'
            '버튼 없이 하려면: 1688 상품 페이지에서 `Command + A` → `Command + C` 후 아래에 붙여 넣으세요 (사진 제외).')
        st.code(src.BOOKMARKLET, language='javascript')
    st.markdown('**① 1688에서 검색하기**')
    q1, q2 = st.columns([3, 1])
    with q1:
        kw_1688 = st.text_input('검색어 (한국어 또는 중국어)', st.session_state.get('kw_1688', '女士瑜伽服 大码'),
                                help='중국어로 검색하면 결과가 더 정확해요. 예: 女士瑜伽服 = 여성 요가복, 大码 = 빅사이즈')
    with q2:
        st.link_button('1688에서 검색 ↗', src.search_url(kw_1688))
    st.caption('검색 결과가 새 탭에 열리면, 그 화면에서 크롬 즐겨찾기의 **[상품 가져오기]**를 누르세요. 상품 수십 개가 한꺼번에 복사됩니다.')
    st.markdown('**② 복사한 내용을 붙여 넣기** (검색 결과 화면 또는 상품 상세 화면 모두 가능)')
    raw = st.text_area('붙여 넣기 (Command + V)', height=90, key='src_raw', label_visibility='collapsed')
    if st.button('불러오기 · 자동 계산', type='primary'):
        try:
            st.session_state['src_item'] = src.parse_clipboard(raw)
        except src.ParseError as e:
            st.error(str(e))
    item = st.session_state.get('src_item')
    if item and item.get('mode') == 'coupang':
        st.info('쿠팡 화면을 붙여 넣으셨네요. 쿠팡 가격 분석은 [추천 보드]에서 키워드를 고른 뒤 붙여 넣어 주세요.')
    elif item and item.get('mode') == 'list':
        ranked = src.rank_offers(item['offers'], rate, S)
        good = sum(1 for r in ranked if r['판정'] == '✅ 팔 만해요')
        st.success(f"상품 {len(ranked)}개를 자동 계산했어요. **팔 만한 상품 {good}개** — 위에서부터 추천 순서입니다.")
        cc = getattr(st, 'column_config', None)
        cfg = {'사진': cc.ImageColumn('사진', width='small'), '1688 주소': cc.LinkColumn('1688 주소', display_text='열기')} if cc else None
        st.dataframe(pd.DataFrame(ranked).drop(columns=['_id']), hide_index=True, width='stretch', column_config=cfg)
        st.caption('가격은 검색 결과에 보이는 대표가(보통 가장 싼 옵션·대량 구매가)라 실제보다 낮을 수 있어요. '
                   '마음에 드는 상품은 상세 페이지를 열어 [1688 가져오기]로 한 번 더 확인하세요.')
        pick = st.multiselect('저장할 상품 고르기', range(len(ranked)), format_func=lambda i: f"{i + 1}. {ranked[i]['판정']} {ranked[i]['상품명'][:30]}")
        if st.button('선택한 상품 저장 · 바구니 담기', disabled=not pick):
            try:
                saved_rows = core.load_rows(SRC_DB)
            except core.CorruptDBError as e:
                st.error(str(e)); saved_rows = []
            for i in pick:
                r = ranked[i]
                saved_rows.append({'중국어 상품명': r['상품명'], '1688 주소': r['1688 주소'], '대표 이미지': r['사진'],
                                   '매입가(위안)': r['매입가(위안)'], '총원가(원)': r['총원가(원)'], '마켓': S['market'],
                                   '판매가': r['추천 판매가'], '예상순이익': r['1개당 순이익'], '예상마진율': r['마진율(%)'],
                                   '판정': r['판정'], '상태': '검토 전 (검색 결과 대표가)'})
            core.save_rows(SRC_DB, saved_rows)
            basket.add(BASKET_DB, [{'출처': '1688', '상품명': ranked[i]['상품명'], '공급가(원)': ranked[i]['총원가(원)'],
                                    '판매가(원)': ranked[i]['추천 판매가'], '1개당 순이익': ranked[i]['1개당 순이익'],
                                    '마진율(%)': ranked[i]['마진율(%)'], '주문 링크': ranked[i]['1688 주소']} for i in pick])
            st.success(f'{len(pick)}개 저장하고 🛒 바구니에도 담았어요.')
    elif item:
        if item['images']:
            st.image(item['images'][:6], width=110)
        st.markdown(f"**{item['title_cn'] or '(상품명 못 찾음)'}**")
        cands = item['price_candidates']
        if not cands and not (item.get('price_krw_candidates')):
            st.warning('위안(¥) 가격을 찾지 못했어요. 1688 화폐 설정을 CNY로 바꾸거나, 아래에 직접 넣어 주세요.')
        krw = item.get('price_krw_candidates') or []
        default_cny = float(cands[0]) if cands else (round(krw[0] / rate, 2) if krw else 0.0)
        if not cands and krw:
            st.info(f'원화 가격(₩{krw[0]:,.0f})만 보여서 위안으로 환산했어요(근사값). 1688 화폐를 CNY로 바꾸면 더 정확해요.')
        price_cny = st.number_input('매입가 (위안, 1개당) — 자동으로 찾은 값, 다르면 고치세요', min_value=0.0,
                                    value=default_cny, step=0.5)
        if len(cands) > 1:
            st.caption('화면에서 찾은 다른 가격: ' + ', '.join(f'¥{v:g}' for v in cands[1:8]) + ' (수량별 가격일 수 있어요)')
        calc = src.auto_calc(price_cny, rate, S)
        cost = calc['cost']
        if price_cny > 0 and calc['추천 판매가']:
            label, kind = src.verdict(calc['예상마진율'], S['target_margin'])
            getattr(st, kind)(f"{label} — {S['market']}에 **{calc['추천 판매가']:,}원**에 팔면 1개당 약 "
                              f"**{calc['예상순이익']:,}원** 남아요 (마진 {calc['예상마진율']}%)")
            m1, m2, m3 = st.columns(3)
            m1.metric('총원가', f"{cost['총원가(원)']:,}원")
            m2.metric('추천 판매가', f"{calc['추천 판매가']:,}원")
            m3.metric('1개당 순이익', f"{calc['예상순이익']:,}원")
            with st.expander('원가 내역 보기'):
                st.dataframe(pd.DataFrame([cost]), hide_index=True, width='stretch')
            if item['options']:
                with st.expander('화면에서 찾은 옵션 (확인용)'):
                    for k, vals in item['options'].items():
                        st.write(f'**{k}**: ' + ', '.join(vals[:20]))
            if st.button('이 상품 저장'):
                try:
                    saved_rows = core.load_rows(SRC_DB)
                except core.CorruptDBError as e:
                    st.error(str(e)); saved_rows = []
                saved_rows.append({'중국어 상품명': item['title_cn'], '1688 주소': item['url'],
                                   '대표 이미지': (item['images'] or [''])[0], '매입가(위안)': price_cny,
                                   '적용 환율': calc['적용 환율'], **cost, '마켓': S['market'], '수수료율': S['fee_pct'],
                                   '판매가': calc['추천 판매가'], '예상순이익': calc['예상순이익'],
                                   '예상마진율': calc['예상마진율'], '판정': label, '상태': '검토 전'})
                core.save_rows(SRC_DB, saved_rows)
                st.success('저장했어요.')
        elif price_cny > 0:
            st.error('수수료율과 목표 마진율 합이 100% 이상이라 계산할 수 없어요. 기본값을 확인해 주세요.')
    try:
        saved_rows = core.load_rows(SRC_DB)
    except core.CorruptDBError:
        saved_rows = []
    if saved_rows:
        st.divider()
        st.markdown('**저장한 1688 상품**')
        df_s = pd.DataFrame(saved_rows)
        cols = [c for c in ['판정', '중국어 상품명', '매입가(위안)', '총원가(원)', '판매가', '예상순이익', '예상마진율', '상태'] if c in df_s]
        st.dataframe(df_s[cols], hide_index=True, width='stretch')

elif page == '틈새상품 후보 비교':
    st.subheader('마켓별 상품 후보 추가')
    with st.form('candidate'):
        a, b, c = st.columns(3)
        with a:
            name = st.text_input('틈새상품 이름', '중년 여성 편안한 요가복')
            market = st.selectbox('마켓', MARKETS)
            price = st.number_input('판매가(원)', min_value=0, value=19000, step=500)
        with b:
            cost = st.number_input('매입원가(원)', min_value=0, value=11000, step=500)
            shipping = st.number_input('배송·포장비(원)', min_value=0, value=2500, step=500)
            reserve = st.number_input('반품·기타 예상비용(원)', min_value=0, value=500, step=100)
            fee = st.number_input('총 수수료율(%) — 직접 확인', min_value=0.0, max_value=70.0, value=12.0, step=0.5)
        with c:
            demand = st.slider('수요 신호(가정)', 0, 10, 6)
            competition = st.slider('경쟁 강도(가정)', 0, 10, 4)
            visibility = st.slider('노출 기회(가정)', 0, 10, 6)
            source = st.text_input('근거/확인할 검색어', '중년 여성 요가복')
        submit = st.form_submit_button('상품 후보 저장', type='primary')
    if submit:
        rows.append(core.make_candidate(name, market, price, cost, shipping, reserve, fee,
                                        demand, competition, visibility, source))
        core.save_rows(DB, rows)
        st.success('후보를 저장했어요. 아래에서 비교할 수 있어요.')
    if rows:
        df = pd.DataFrame(rows).sort_values(['가설점수(10점)', '예상순이익'], ascending=False)
        st.dataframe(df, hide_index=True, width='stretch')
        st.download_button('후보 CSV 다운로드', df.to_csv(index=False).encode('utf-8-sig'), 'shopping_candidates.csv', 'text/csv')
        with st.expander('후보 삭제'):
            labels = [f"{i + 1}. {r.get('상품', '')} / {r.get('마켓', '')} / {r.get('판매가', '')}원" for i, r in enumerate(rows)]
            drop = st.multiselect('지울 후보 선택', range(len(rows)), format_func=lambda i: labels[i])
            if st.button('선택한 후보 삭제', disabled=not drop):
                rows = [r for i, r in enumerate(rows) if i not in set(drop)]
                core.save_rows(DB, rows)
                st.rerun()
    else:
        st.info('상품을 하나씩 입력해서 마켓별로 비교해 보세요.')

elif page == '네이버 쇼핑 수요 추세 (공식 API)':
    st.subheader('네이버 쇼핑인사이트 — 키워드별 쇼핑 클릭 추세')
    st.info('네이버 공식 NAVER API HUB의 쇼핑인사이트 API를 **읽기 전용**으로 호출합니다. '
            '결과는 실제 검색수·판매량이 아니라, 이번 조회 안에서 가장 큰 값을 100으로 둔 **상대값**입니다. '
            '쿠팡은 판매자에게 시장 수요 데이터를 주는 공식 API가 없어 여기서 다루지 않습니다.')
    creds = core.hub_credentials()
    if creds:
        st.success('NAVER API HUB 키가 설정되어 있어요. (키 값은 화면에 표시하지 않습니다)')
    else:
        st.warning(f'키가 아직 없어요. README의 "2단계" 안내대로 `{core.ENV_ID}`, `{core.ENV_SECRET}` 환경변수를 설정한 뒤 앱을 다시 실행하세요.')
    cat_opts = list(core.TOP_CATEGORIES) + ['직접 입력']
    a, b = st.columns(2)
    with a:
        cat_pick = st.selectbox('쇼핑 분야', cat_opts, index=cat_opts.index('50000007'),
                                format_func=lambda k: f'{core.TOP_CATEGORIES[k]} ({k})' if k in core.TOP_CATEGORIES else k)
        category = st.text_input('분야 코드(cat_id)', '') if cat_pick == '직접 입력' else cat_pick
        kw_text = st.text_area('비교할 키워드 (줄마다 1개, 최대 5개)', '요가복\n여성 요가복\n빅사이즈 요가복\n요가바지\n필라테스복', height=130)
    with b:
        today = date.today()
        start = st.date_input('시작일', today - timedelta(days=365))
        end = st.date_input('종료일', today - timedelta(days=1))
        unit = st.selectbox('구간 단위', ['month', 'week', 'date'], format_func={'month': '월별', 'week': '주별', 'date': '일별'}.get)
        gender = st.selectbox('성별', ['f', 'm', ''], format_func={'f': '여성', 'm': '남성', '': '전체'}.get)
        ages = st.multiselect('연령대', core.AGE_CODES, default=['40', '50'], format_func=lambda a: '60대 이상' if a == '60' else f'{a}대')
    agree = st.checkbox('네이버 API를 1회 호출하는 데 동의합니다 (읽기 전용 · 이용 요금은 API HUB 요금 안내에서 확인)')
    if st.button('수요 추세 조회', type='primary', disabled=not (creds and agree)):
        try:
            body = core.build_keyword_trend_body(category, kw_text.splitlines(), start, end, unit, gender, ages)
            resp = core.fetch_keyword_trend(body, creds)
            st.session_state['trend'] = {'resp': resp, 'body': body}
        except (ValueError, core.NaverAPIError) as e:
            st.error(f'조회 실패: {e}')
    saved = st.session_state.get('trend')
    if saved:
        resp, body = saved['resp'], saved['body']
        st.caption(f"출처: NAVER API HUB 쇼핑인사이트 · 분야 {body['category']} · {body['startDate']}~{body['endDate']} · 상대값(최대 100)")
        tr = pd.DataFrame(core.trend_rows(resp))
        if tr.empty:
            st.info('결과가 비어 있습니다. 분야 코드나 키워드를 바꿔 보세요. (검색량이 아주 적으면 값이 나오지 않을 수 있어요)')
        else:
            st.line_chart(tr.pivot_table(index='기간', columns='키워드', values='상대값'))
            summary = pd.DataFrame(core.trend_summary(resp))
            st.dataframe(summary, hide_index=True, width='stretch')
            st.caption('읽는 법: 평균 상대값이 높을수록 같은 조건 안에서 쇼핑 클릭이 많은 키워드예요. '
                       '변화율은 최근 3구간과 그 직전 3구간을 비교한 것입니다. 다른 날 조회한 결과끼리는 기준이 달라 비교하면 안 돼요.')
            st.download_button('추세 CSV 다운로드', tr.to_csv(index=False).encode('utf-8-sig'), 'naver_trend.csv', 'text/csv')

elif page == '상품별 마진 계산':
    st.subheader('실제 판매 전 마진 계산')
    sell = st.number_input('판매가', value=19000, min_value=0, step=500)
    cost = st.number_input('매입원가', value=11000, min_value=0, step=500)
    ship = st.number_input('배송·포장비', value=2500, min_value=0, step=500)
    others = st.number_input('반품·기타 예상비용', value=500, min_value=0, step=100)
    fee = st.number_input('마켓 수수료율(%)', value=12.0, min_value=0.0, max_value=70.0)
    profit, margin = core.calc_profit(sell, cost, ship, others, fee)
    st.metric('추정 1개당 순이익', f'{profit:,.0f}원')
    st.metric('추정 마진율', f'{margin:.1f}%' if margin is not None else '계산 불가')
    st.caption('광고·세금·인건비·기타 변동비가 빠져 있을 수 있습니다. 수수료율은 마켓에서 직접 확인하세요.')

elif page == '쿠팡 연결 확인 (조회만)':
    st.subheader('쿠팡 WING 공식 API 연결 확인')
    st.info('내 쿠팡 판매자 계정에 등록된 상품 목록을 **조회만** 합니다. 상품 등록·수정·가격 변경은 하지 않습니다.')
    creds = cp.credentials()
    if not creds:
        st.warning('아직 쿠팡 키가 없어요. 아래 "키 저장"에서 한 번만 저장하면 다음부터 자동으로 불러옵니다.')
    else:
        src = set(cp.credential_sources().values())
        st.success('쿠팡 키가 준비되어 있어요 (' + '·'.join(sorted(src)) + '에서 불러옴, 키 값은 표시하지 않음).')
    with st.expander('🔐 쿠팡 키 저장 (맥 키체인, 처음 한 번만)', expanded=not creds):
        if not cp.keychain_available():
            st.info('키체인 저장은 Mac에서만 됩니다.')
        else:
            st.caption('키는 이 맥의 키체인(비밀번호 보관함)에만 저장되고, 파일이나 화면에는 남지 않습니다.')
            with st.form('coupang_keys', clear_on_submit=True):
                v_vendor = st.text_input('업체코드 (A00으로 시작)', value='')
                v_access = st.text_input('Access Key', type='password')
                v_secret = st.text_input('Secret Key', type='password')
                save_keys = st.form_submit_button('키체인에 저장')
            if save_keys:
                vendor = v_vendor.strip().upper()
                if not (vendor.startswith('A') and vendor[1:].isdigit()):
                    st.error('업체코드는 A00813209처럼 A로 시작하고 숫자가 이어져야 해요.')
                else:
                    try:
                        cp.keychain_save({cp.ENV_VENDOR: vendor, cp.ENV_ACCESS: v_access, cp.ENV_SECRET: v_secret})
                        st.success('저장했어요. 다음부터는 키를 다시 넣지 않아도 됩니다.')
                        st.rerun()
                    except (ValueError, RuntimeError) as e:
                        st.error(str(e))
            if st.button('저장된 쿠팡 키 지우기'):
                cp.keychain_delete()
                st.rerun()
    if st.button('연결 확인 (내 상품 목록 조회)', type='primary', disabled=not creds):
        try:
            items = cp.list_my_products(creds)
            st.session_state['coupang_ok'] = True
            runlog.record(RUN_LOG, 'coupang_lookup', 1, 0, detail='내 상품 목록 조회')
            st.success(f'연결 성공! 등록된 상품 {len(items)}개를 불러왔어요 (최대 10개 표시).')
            if items:
                st.dataframe(pd.DataFrame(items), hide_index=True, width='stretch')
            else:
                st.info('아직 등록된 상품이 없어요. 연결 자체는 정상입니다.')
        except cp.CoupangAPIError as e:
            runlog.record(RUN_LOG, 'coupang_lookup', 0, 1, [str(e)])
            st.error(f'연결 실패: {e}')

elif page == '마켓 등록 준비':
    st.subheader('실제 등록 전 확인 목록')
    for name in ['판매자 계정과 공식 API 권한', '정확한 카테고리·필수 속성', '상품 이미지 사용 권리', '가격·배송·재고 입력',
                 '인증·수입 규제 검토', '상품명·키워드 검토', '등록 최종 승인']:
        st.checkbox(name)
    st.info('쿠팡 등록은 [🚀 쿠팡 등록 (승인 후 업로드)]에서 해요. 항상 임시저장으로 올라가고, 판매 시작은 WING에서 사장님이 직접 승인 요청해요.')

elif page == '🚀 쿠팡 등록 (승인 후 업로드)':
    st.subheader('🚀 쿠팡 등록 — 쿠팡 공식 API로 올리기 (사장님 승인 후)')
    st.caption('[✍️ AI 상세페이지 제작실]에서 [등록 준비 목록에 저장]한 상품이 여기 와요. 등록은 항상 **임시저장**으로 보내요 → '
               '쿠팡에 바로 팔리지 않고, WING [상품 조회/수정]에서 확인한 뒤 사장님이 [승인 요청]을 눌러야 판매가 시작돼요.')
    S = src.load_settings(SETTINGS)
    creds = cp.credentials()
    if not creds:
        st.warning('쿠팡 키가 없어요. [쿠팡 연결 확인 (조회만)] 화면에서 한 번만 저장하세요.')
    try:
        ready = core.load_rows(READY_DB) if READY_DB.exists() else []
    except core.CorruptDBError:
        ready = []
    log = cu.load_log(UPLOAD_LOG)
    done_ids = {r['id'] for r in log if r.get('결과') == '성공'}
    with st.expander('① 등록 기본 정보 (처음 한 번만)', expanded=not S['cp_wing_id']):
        g1, g2 = st.columns(2)
        wing = g1.text_input('WING 로그인 아이디', S['cp_wing_id'])
        maker = g2.text_input('제조자(수입자) — 고시정보', S['cp_maker'])
        asp = g1.text_input('A/S 책임자·전화번호 — 고시정보', S['cp_as_phone'])
        brand = g2.text_input('브랜드 (없으면 비워 두기)', S['cp_brand'])
        rch = g1.number_input('반품배송비 편도 (원)', min_value=0, value=int(S['cp_return_charge']), step=500)
        dch = g2.number_input('배송비 (0 = 무료배송)', min_value=0, value=int(S['cp_delivery_charge']), step=500)
        if st.button('기본 정보 저장'):
            S.update(cp_wing_id=wing.strip(), cp_maker=maker.strip(), cp_as_phone=asp.strip(), cp_brand=brand.strip(),
                     cp_return_charge=rch, cp_delivery_charge=dch)
            src.save_settings(SETTINGS, S)
            st.success('저장했어요.')
        st.caption('출고지·반품지는 WING에 등록된 것을 아래에서 불러와 고르게 돼요. 노브랜드 수입 상품은 바코드가 없어서, '
                   'WING에서 [바코드 없음] 예외 승인을 받아야 할 수 있어요.')
    todo = [r for r in ready if r['id'] not in done_ids]
    if not ready:
        st.info('아직 등록 준비된 상품이 없어요. [✍️ AI 상세페이지 제작실]에서 상세페이지를 만들고 [등록 준비 목록에 저장]을 누르세요.')
    else:
        st.markdown(f'**② 등록 준비 상품 {len(todo)}개** (이미 올린 것 {len(ready) - len(todo)}개)')
        st.dataframe(pd.DataFrame([{k: r.get(k, '') for k in ('id', '쿠팡상품명', '판매가', '옵션', '대표이미지', '확인필요')} for r in todo]),
                     hide_index=True, width='stretch')
        st.caption("옵션은 '색상=블랙,그레이; 사이즈=M,L' 형식으로 [등록 준비 목록]에 적으면 옵션별로 나눠서 올라가요.")
        if creds and st.button('③ 쿠팡에서 출고지·반품지·카테고리 불러오기 (조회만)'):
            try:
                quota.use(USAGE_DB, 'coupang_api', 2 + min(20, len(todo)), limits())
                st.session_state['cp_out'] = cu.outbound_places(creds)
                st.session_state['cp_ret'] = cu.return_centers(creds)
                cats = {}
                for r in todo[:20]:
                    c = cu.predict_category(r['쿠팡상품명'], creds)
                    cats[r['id']] = c
                st.session_state['cp_cats'] = cats
                runlog.record(RUN_LOG, 'coupang_lookup', 1, 0, detail=f'출고지 {len(st.session_state["cp_out"])} · 카테고리 {len(cats)}')
                st.success('불러왔어요.')
            except (cp.CoupangAPIError, quota.QuotaExceeded) as e:
                runlog.record(RUN_LOG, 'coupang_lookup', 0, 1, [str(e)])
                st.error(f'조회 실패: {e}')
        outs, rets, cats = st.session_state.get('cp_out') or [], st.session_state.get('cp_ret') or [], st.session_state.get('cp_cats') or {}
        if outs and rets:
            o = st.selectbox('출고지', outs, format_func=lambda x: f"{x['name']} ({x['code']})")
            rt = st.selectbox('반품지', rets, format_func=lambda x: f"{x['name']} ({x['code']})")
            st.dataframe(pd.DataFrame([{'id': k, '추천 카테고리': v.get('name'), '코드': v.get('code')} for k, v in cats.items()]),
                         hide_index=True, width='stretch')
            limit = len(todo) if cu.tested_ok(log) else 1
            pick = st.multiselect(f'올릴 상품 (지금은 최대 {limit}개' + ('' if limit > 1 else ' — 첫 시험 등록') + ')',
                                  [r['id'] for r in todo if r['id'] in cats], default=[r['id'] for r in todo if r['id'] in cats][:limit])
            payloads, errs = [], []
            for r in todo:
                if r['id'] not in pick[:limit]:
                    continue
                try:
                    mc = st.session_state.setdefault('cp_meta', {})
                    code = cats[r['id']]['code']
                    if code not in mc:
                        mc[code] = cu.category_meta(code, creds)
                    meta = mc[code]
                    payloads.append((r['id'], cu.build_payload(r, S, creds[2], S['cp_wing_id'], o, rt, cats[r['id']]['code'],
                                                               cu.notices_from_meta(meta, S))))
                except (ValueError, cp.CoupangAPIError) as e:
                    errs.append(str(e))
            for e in errs:
                st.error(e)
            if payloads:
                with st.expander('보낼 내용 미리보기 (JSON)'):
                    st.code(__import__('json').dumps(payloads[0][1], ensure_ascii=False, indent=2)[:6000], language='json')
                ok = st.checkbox(f'상품 {len(payloads)}개의 상품명·가격·이미지·카테고리를 확인했고, 임시저장으로 올리는 것을 승인합니다.')
                if st.button(f'✅ 승인 — {len(payloads)}개 임시저장으로 올리기', type='primary', disabled=not (ok and S['cp_wing_id'])):
                    try:
                        res = cu.upload(payloads, creds, UPLOAD_LOG, approved=True)
                        runlog.record(RUN_LOG, 'upload', sum(1 for x in res if x['결과'] == '성공'), sum(1 for x in res if x['결과'] != '성공'),
                                      [x.get('오류', '') for x in res if x['결과'] != '성공'])
                        for x in res:
                            (st.success if x['결과'] == '성공' else st.error)(f"{x['id']}: {x['결과']} {x.get('쿠팡 상품ID') or x.get('오류', '')}")
                        st.info('WING → 상품관리 → 상품 조회/수정에서 [임시저장] 상품을 확인하고 [승인 요청]을 누르세요.')
                    except PermissionError as e:
                        st.error(str(e))
                if not S['cp_wing_id']:
                    st.caption('① 기본 정보에 WING 로그인 아이디를 먼저 저장해 주세요.')
    if log:
        st.markdown('**등록 기록**')
        st.dataframe(pd.DataFrame(log), hide_index=True, width='stretch')

elif page == '📈 운영 대시보드':
    st.subheader('📈 운영 대시보드 — 지금 어디까지 왔나')
    S = src.load_settings(SETTINGS)
    plan_d = rc.load_today(TODAY_DB) or {}
    rows_d, ns, npr = cg.build_rows(plan_d.get('keywords') or [], cg.load_supply(SUPPLY_DB), rc.load_prices(PRICES_DB), S) \
        if plan_d.get('source') == 'chinaggook' else ([], [], [])
    bk = basket.load(BASKET_DB)
    try:
        ready_d = core.load_rows(READY_DB) if READY_DB.exists() else []
    except core.CorruptDBError:
        ready_d = []
    log_d = cu.load_log(UPLOAD_LOG)
    st.markdown('**🧭 기능별 실제 상태** — 화면만 있는 기능을 실제처럼 보이지 않게 구분해요')
    st.dataframe(pd.DataFrame(status.features(status_ctx(), RUN_LOG)), hide_index=True, width='stretch')
    st.markdown('**📞 오늘 API·자동 검색 사용량** (한도는 [TOP 20 → ⚙️ 설정])')
    st.dataframe(pd.DataFrame(quota.today_table(USAGE_DB, limits())), hide_index=True, width='stretch')
    d1, d2, d3, d4, d5 = st.columns(5)
    d1.metric('① 분석 키워드', f"{len(plan_d.get('keywords') or [])}개", help=f"만든 시각 {plan_d.get('made', '-')}")
    d2.metric('② 우선 검토 상품', f"{sum(1 for r in rows_d if r['분류'] == '🟢 우선 검토')}개")
    d3.metric('③ 담은 상품 (주문 대기)', f"{basket.summary(bk)['주문 대기']}개")
    d4.metric('④ 등록 준비', f'{len(ready_d)}개')
    d5.metric('⑤ 쿠팡 임시저장 성공', f"{sum(1 for r in log_d if r.get('결과') == '성공')}개")
    if ns or npr:
        st.warning(f"확인 필요 — 공급가 모름: {', '.join(ns) or '없음'} / 쿠팡 시세 모름: {', '.join(npr) or '없음'} → [🏆 TOP 20]에서 [자동 확인]")
    if bk:
        sm = basket.summary(bk)
        st.markdown(f"**담은 상품** {sm['상품 수']}개 · 예상 매입 {sm['예상 매입액']:,}원 · 1개씩 팔 때 예상 이익 {sm['예상 총이익']:,}원")
        st.dataframe(pd.DataFrame(basket.sorted_rows(bk)), hide_index=True, width='stretch')
    prices_d = rc.load_prices(PRICES_DB)
    if prices_d:
        st.markdown('**쿠팡 시세 기록** (키워드별, 최신 확인일)')
        st.dataframe(pd.DataFrame(list(prices_d.values())), hide_index=True, width='stretch')
    if log_d:
        st.markdown('**쿠팡 등록 기록**')
        st.dataframe(pd.DataFrame(log_d), hide_index=True, width='stretch')
    st.caption('판매량·정산 추적은 쿠팡 주문 API 연결 후 추가돼요 (조회만).')

elif page == '🏠 홈 대시보드':
    S = src.load_settings(SETTINGS)
    if not (nad.credentials() and S.get('chinaggook_search_url')):
        st.warning('⚠️ 자동화를 시작하려면 아래 **연결 설정 ①②**를 먼저 채워 주세요. (한 번만 하면 돼요)')
        with st.container(border=True):
            connections_panel()
    prices = rc.load_prices(PRICES_DB)
    saved_cats = [c for c in (S.get('today_cats') or []) if c in src.PRESETS] or ['요가복']
    plan_h = rc.load_today(TODAY_DB)
    if bool(S['today_auto']) and rc.needs_refresh(plan_h if (plan_h or {}).get('source') == 'chinaggook' else None):
        n_new = run_discovery(S, prices, saved_cats)   # 하루 한 번 자동 (예약 실행 아님 — 처음 열 때)
        st.success(f'오늘의 키워드 {n_new}개를 자동으로 뽑았어요. [공급가·시세 자동 확인]을 누르면 상품이 채워져요.')
    rows_h, ns_h, np_h, plan_h = today_rows(S, prices)
    bk_h = basket.load(BASKET_DB)
    try:
        ready_h = core.load_rows(READY_DB) if READY_DB.exists() else []
    except core.CorruptDBError:
        ready_h = []
    log_h = cu.load_log(UPLOAD_LOG)
    k = pipeline.kpis(rows_h, bk_h, ready_h, log_h)
    st.markdown(ui.kpis([
        ('오늘 분석한 상품', f"{k['오늘 분석 상품']}개", f"키워드 {len((plan_h or {}).get('keywords') or [])}개 · {(plan_h or {}).get('made', '아직 없음')}", 'info'),
        ('마진 기준 통과', f"{k['마진 기준 통과']}개", f"🟢 우선 검토 {k['우선 검토']}개", 'good'),
        ('차이나꾹 소싱 완료', f"{k['차이나꾹 소싱 완료']}개", f"소싱 대기 {k['소싱 대기']}개 (주문 바구니)", 'accent'),
        ('상세페이지 제작 대기', f"{k['상세페이지 제작 대기']}개", '담은 상품 중 등록 준비 전', ''),
        ('쿠팡 등록 대기', f"{k['쿠팡 등록 대기']}개", '등록 준비 목록', ''),
        ('쿠팡 등록 성공', f"{k['쿠팡 등록 성공']}개", f"임시저장 · 실패 {k['쿠팡 등록 실패']}건", 'good'),
    ]), unsafe_allow_html=True)
    orders_h = orders_cg.load(ORDERS_DB)
    rg_h = rg.load(RG_DB)
    cs_h = cs.counts(cs.load(CS_DB))
    pdata_h = {}
    if PERF_DB.exists():
        import json as _json
        try:
            pdata_h = _json.loads(PERF_DB.read_text(encoding='utf-8'))
        except ValueError:
            pdata_h = {}
    sales_h = pdata_h.get('_orders')
    st.markdown(ui.kpis([
        ('차이나꾹 발주 진행', f"{sum(1 for o in orders_h if o['상태'] in orders_cg.OPEN)}건",
         f"결제 완료 {sum(1 for o in orders_h if o['상태'] == '결제 완료')} · 한국 도착 {sum(1 for o in orders_h if o['상태'] == '한국 도착')}", 'info'),
        ('로켓그로스', f"판매 가능 {sum(1 for r in rg_h if r['단계'] == '판매 가능')}개",
         f"입고 진행 {sum(1 for r in rg_h if r['단계'] != '판매 가능')} · 알림 {len(rg.alerts(rg_h, int(S['low_stock'])))}건", 'accent'),
        ('쿠팡 판매 (30일)', f"{sum(v['판매 수량'] for v in sales_h.values())}개" if sales_h else '미확인',
         f"조회 {pdata_h.get('_orders_at', '안 함')} · 판매자배송 기준", 'good'),
        ('미처리 고객 문의', f"{cs_h['미처리']}건", f"기한 임박 {cs_h['기한 임박(6시간)']}건 · 사람 확인 {cs_h['사람 확인']}건", 'accent'),
    ]), unsafe_allow_html=True)
    for lbl, v in [('오늘 분석 상품', k['오늘 분석 상품']), ('마진 기준 통과', k['마진 기준 통과']), ('차이나꾹 소싱 완료', k['차이나꾹 소싱 완료']),
                   ('상세페이지 제작 대기', k['상세페이지 제작 대기']), ('쿠팡 등록 대기', k['쿠팡 등록 대기']), ('쿠팡 등록 성공', k['쿠팡 등록 성공'])]:
        st.session_state.setdefault('_kpi', {})[lbl] = v
    st.markdown('##### 지금 할 일')
    acts = pipeline.next_actions(k, status_ctx())
    jobs_h = ap.load(JOBS_DB)
    wait_h = [j for j in jobs_h.values() if j['steps']['upload']['상태'] != ap.DONE]
    if wait_h:
        acts.insert(0, (f'⚡ 원클릭 작업 {len(wait_h)}개 — 최종 확인만 하면 쿠팡 임시저장', '⚡ 원클릭 작업실'))
    a1, a2 = st.columns([3, 2])
    with a1:
        with st.container(border=True):
            if not acts:
                st.markdown('할 일이 없어요. 👍')
            for i, (txt, dest) in enumerate(acts[:6]):
                t1, t2 = st.columns([4, 1])
                t1.markdown(f'**{i + 1}.** {ui.e(txt)}')
                if t2.button('이동', key=f'act_{i}'):
                    go(dest)
    with a2:
        with st.container(border=True):
            st.markdown('**빠른 실행** (기존 자동화 기능 그대로)')
            if st.button('▶ 오늘의 상품 발굴 지금 실행', type='primary'):
                n_new = run_discovery(S, prices, saved_cats)
                st.success(f'키워드 {n_new}개를 뽑았어요.')
            names_h = [x['키워드'] for x in (rc.load_today(TODAY_DB) or {}).get('keywords') or []]
            if st.button(f'🤖 공급가·시세 자동 확인 ({len(check_urls(names_h, S, prices))}개 탭)',
                         disabled=not check_urls(names_h, S, prices)):
                if open_bg(check_urls(names_h, S, prices)):
                    st.rerun()
                else:
                    st.warning('자동 확인은 Mac의 크롬(쇼핑몰 도우미 확장)에서만 돼요.')
            if st.button('🔎 추천 상품 카드로 보기'):
                go('🔎 오늘의 상품 발굴', '🏆 오늘의 수익상품 TOP 20')
    st.markdown('##### 자동화 상태')
    feats = status.features(status_ctx(), RUN_LOG)
    cnt = status.counts(feats)
    st.markdown(''.join(ui.badge(f'{s0} {n}') for s0, n in cnt.items()), unsafe_allow_html=True)
    probs = [f for f in feats if not f['상태'].startswith('🟢')]
    if probs:
        st.dataframe(pd.DataFrame(probs), hide_index=True, width='stretch')
    st.markdown('##### 오늘의 TOP 5')
    if rows_h:
        top5 = [r for r in rows_h if r['분류'] != '🔴 제외'][:5]
        cols = st.columns(max(1, len(top5)))
        for col, r in zip(cols, top5):
            with col:
                with st.container(border=True):
                    if r.get('사진'):
                        st.image(r['사진'])
                    st.markdown(ui.product_card(r), unsafe_allow_html=True)
    else:
        st.info('아직 분석된 상품이 없어요. [공급가·시세 자동 확인]을 누르거나 차이나꾹 검색 주소를 등록해 주세요.' if (plan_h or {}).get('keywords')
                else '[오늘의 상품 발굴 지금 실행]을 눌러 주세요.')
    st.markdown('##### 최근 실행 기록')
    recent = runlog.load(RUN_LOG)[-8:][::-1]
    if recent:
        st.dataframe(pd.DataFrame(recent)[['시각', '작업', '성공', '실패', '실패 원인', '내용']], hide_index=True, width='stretch')
    else:
        st.caption('아직 실행 기록이 없어요.')

elif page == '⚙️ 자동화 설정 · 실행 기록':
    connections_panel()
    st.divider()
    S = src.load_settings(SETTINGS)
    prices = rc.load_prices(PRICES_DB)
    t_state, t_log, t_api, t_set = st.tabs(['🧭 기능별 상태', '🧾 실행 기록', '📞 API 사용량·비용', '⚙️ 자동화 설정'])
    with t_state:
        render_actions(status.features(status_ctx(), RUN_LOG), key='sact')
        st.caption('🔴 API 미연결 → [⚙️ 설정하기] · 🟡 실사용 검증 필요 → [🔍 실제 테스트] · 🟠 사용자 클릭 필요 → [➡️ 작업 화면] · '
                   '⚫ 공식 API 미지원 = 키를 넣어도 해결 안 되는 항목 (대안 표시) · ⛔ 오류 = 마지막 실행 실패')
        st.markdown('**🧩 별도 개발 항목 (아직 없는 기능)**')
        st.dataframe(pd.DataFrame(status.PLANNED), hide_index=True, width='stretch')
    with t_log:
        st.dataframe(pd.DataFrame(runlog.summary(RUN_LOG, S)), hide_index=True, width='stretch')
        st.caption('다음 실행 예정: 매일 예약 실행 기능은 아직 없어서, 그날 프로그램을 처음 열 때 자동으로 돌아요.')
        full = runlog.load(RUN_LOG)[::-1][:100]
        if full:
            st.markdown('**전체 기록 (최근 100건)**')
            st.dataframe(pd.DataFrame(full)[['시각', '작업', '성공', '실패', '실패 원인', '내용']], hide_index=True, width='stretch')
        r1, r2 = st.columns(2)
        if r1.button('▶ 자동 발굴 지금 실행', type='primary'):
            st.success(f"키워드 {run_discovery(S, prices, [c for c in S['today_cats'] if c in src.PRESETS] or ['요가복'])}개를 뽑았어요.")
        names_s = [x['키워드'] for x in (rc.load_today(TODAY_DB) or {}).get('keywords') or []]
        if r2.button('🤖 공급가·시세 자동 확인 지금 실행', disabled=not check_urls(names_s, S, prices)):
            if not open_bg(check_urls(names_s, S, prices)):
                st.warning('자동 확인은 Mac의 크롬(쇼핑몰 도우미 확장)에서만 돼요.')
    with t_api:
        tbl = quota.today_table(USAGE_DB, limits())
        for r in tbl:
            r['예상 비용(오늘)'] = '0원'
        tbl.append({'API': 'GPT API (상세페이지 직접 생성)', '오늘 사용': 0, '하루 한도': 0, '비용': '유료 — 미사용', '예상 비용(오늘)': '0원 (별도 개발 항목)'})
        st.dataframe(pd.DataFrame(tbl), hide_index=True, width='stretch')
        st.caption('지금 쓰는 API(네이버 검색광고·쿠팡 WING·환율)는 무료예요. 한도는 사이트 차단·과호출을 막기 위한 값이에요.')
    with t_set:
        c1, c2 = st.columns(2)
        ta = c1.checkbox('하루 한 번 자동 발굴 (그날 처음 열 때)', value=bool(S['today_auto']), key='as_ta')
        tp = c1.checkbox('발굴 직후 공급가·시세 자동 확인 (Mac·크롬 확장)', value=bool(S['today_auto_price']), key='as_tp')
        da = c1.checkbox('키워드 없이 카테고리를 돌아가며 발굴', value=bool(S['discover_auto']), key='as_da')
        dn = c2.number_input('하루 카테고리 수', min_value=1, max_value=10, value=int(S['discover_cats']), key='as_dn')
        dp_ = c2.number_input('카테고리당 키워드 수', min_value=1, max_value=10, value=int(S['discover_per_cat']), key='as_dp')
        l1, l2, l3 = st.columns(3)
        ln = l1.number_input('네이버 API 하루 한도', min_value=0, value=int(S['limit_naver_ad']), key='as_ln')
        lc = l2.number_input('쿠팡 API 하루 한도', min_value=0, value=int(S['limit_coupang_api']), key='as_lc')
        lt = l3.number_input('크롬 자동 탭 하루 한도', min_value=0, value=int(S['limit_chrome_tabs']), key='as_lt')
        if st.button('자동화 설정 저장', type='primary'):
            S.update(today_auto=ta, today_auto_price=tp, discover_auto=da, discover_cats=int(dn), discover_per_cat=int(dp_),
                     limit_naver_ad=int(ln), limit_coupang_api=int(lc), limit_chrome_tabs=int(lt))
            src.save_settings(SETTINGS, S)
            st.success('저장했어요.')
        st.caption('비용·환율·관세 설정은 [🔎 오늘의 상품 발굴 → ⚙️ 설정]과 [💰 실전 순이익 계산]에 있어요.')

elif page == '⚡ 상품 자동화 작업실':
    import json as _json
    S = src.load_settings(SETTINGS)
    prices = rc.load_prices(PRICES_DB)
    jobs = ap.load(JOBS_DB)
    with st.expander('➕ 새 상품 시작 — 차이나꾹 상품 주소를 붙여 넣거나, 추천 상품에서 고르기', expanded=not jobs):
        n1, n2 = st.columns([3, 2])
        new_url = n1.text_input('차이나꾹(1688상품관) 상품 화면 주소', placeholder='https://domeggook.com/…', key='ws_new_url')
        new_kw = n2.text_input('판매 키워드 (예: 중년 여성 요가복)', key='ws_new_kw')
        st.caption('꼭 필요한 정보는 이 두 가지뿐이에요. 상품명·옵션·가격·이미지는 크롬 확장이 상품 화면에서 직접 가져와요 (없는 값은 지어내지 않음).')
        c_a, c_b = st.columns(2)
        if c_a.button('⚡ 이 상품으로 자동화 시작', type='primary', disabled=not (new_url.strip().startswith('http') and new_kw.strip())):
            if 'domeggook.com' not in new_url:
                st.warning('차이나꾹 1688상품관(domeggook.com) 상품 주소인지 확인해 주세요. 다른 주소는 자동 수집이 안 될 수 있어요.')
            row0 = {'키워드': new_kw.strip(), '주소': new_url.strip().split('#')[0], '원본': '', '상품명': '(수집 중)'}
            start_autopilot([row0], S, prices)
            st.rerun()
        if c_b.button('🏆 추천 상품에서 고르기'):
            go('⚡ 상품 자동화 작업실', '🏆 오늘의 수익상품 TOP 20')
    if not jobs:
        st.info('위에서 상품 주소를 넣거나, [🏆 추천 상품에서 고르기] → 카드의 **[⚡ 원클릭 시작]**을 누르세요.')
    else:
        ids = sorted(jobs, key=lambda j: jobs[j]['만든 시각'], reverse=True)
        cur = st.session_state.get('job_id') if st.session_state.get('job_id') in jobs else ids[0]
        jid = st.selectbox('작업 상품', ids, index=ids.index(cur),
                           format_func=lambda j: f"{(jobs[j]['목록 정보'].get('상품명') or '')[:40]} · {ap.progress(jobs[j])[0]}/{len(ap.STEPS)} 단계 성공")
        st.session_state['job_id'] = jid
        job = jobs[jid]
        ap.advance(job, autopilot_ctx(S, prices))            # 열 때마다 할 수 있는 단계를 자동 진행
        col0 = collected.get(COLLECT_DB, job['주소'])
        if col0 and col0.get('title') and job['목록 정보'].get('상품명') in (None, '', '(수집 중)'):
            job['목록 정보']['상품명'] = col0['title']
        ap.save(JOBS_DB, jobs)
        col = col0
        f = ap.facts(job, col)
        # 실행 상태 (단계별)
        st.markdown(ui.steps([(name, job['steps'][k]['상태']) for k, name in ap.STEPS]), unsafe_allow_html=True)
        st.dataframe(pd.DataFrame([{'단계': name, '상태': job['steps'][k]['상태'], '내용': job['steps'][k].get('메모', ''),
                                    '시각': job['steps'][k].get('시각', '')} for k, name in ap.STEPS]), hide_index=True, width='stretch')
        with st.expander(f"🧾 실행 기록 — 실제 요청·응답·걸린 시간 ({len(job.get('기록', []))}건)"):
            if job.get('기록'):
                st.dataframe(pd.DataFrame(job['기록'][::-1]), hide_index=True, width='stretch')
            else:
                st.caption('아직 기록이 없어요.')
        if job['steps']['collect']['상태'] == ap.WAIT:
            st.info('⏳ 크롬 확장이 차이나꾹 상세 화면에서 옵션·가격·이미지·배송 조건을 읽는 중이에요… (최대 3분, 자동으로 이어져요)')
            import sys as _sys, time as _time
            if _sys.platform == 'darwin':
                _time.sleep(3)
                st.rerun()
            if st.button('새로고침'):
                st.rerun()
        t_ok, t_info, t_an, t_ai, t_perf = st.tabs(['✅ 최종 확인 · 등록', '📋 수집 정보', '🔬 키워드·마진 분석', '🤖 상세페이지 · AI 채팅', '📊 성과'])
        an = job.get('analysis') or {}
        pi = an.get('수익') or {}
        with t_ok:
            st.markdown('**사장님이 확인할 결정적인 것만** — 나머지는 자동으로 채웠어요.')
            ready_all = {r['id']: r for r in (core.load_rows(READY_DB) if READY_DB.exists() else [])}
            row = ready_all.get(job.get('ready_id'))
            k1, k2 = st.columns([3, 2])
            with k1:
                name_v = st.text_input('쿠팡 상품명', (row or {}).get('쿠팡상품명') or (job.get('plan') or {}).get('쿠팡상품명') or f['상품명'] or '', key=f'nm_{jid}')
                sell_v = st.number_input('판매가 (원)', min_value=0, step=100, value=int((row or {}).get('판매가') or pi.get('판매가') or 0), key=f'sp_{jid}')
                if sell_v and pi.get('상품 원가(관부가세 포함)'):
                    rr = pf.from_settings(sell_v, pi['상품 원가(관부가세 포함)'], S)
                    st.markdown(ui.badge(pf.classify(rr['순이익'], rr['이익률(%)'], {k: S[k] for k in ('p1_profit', 'p1_margin', 'p2_profit', 'hold_margin')})[0])
                                + f" 1개당 순이익 **{rr['순이익']:,}원** · 마진 **{rr['이익률(%)']}%** · 손익분기 {ui.won(pi.get('손익분기 판매가'))}",
                                unsafe_allow_html=True)
                if st.button('상품명·판매가 저장'):
                    job['판매가_확정'] = int(sell_v) or None
                    if job.get('plan'):
                        job['plan']['쿠팡상품명'] = name_v.strip()
                    job['steps']['analyze']['상태'] = ap.TODO   # 판매가 바뀌면 수익 다시 계산
                    ap.save(JOBS_DB, jobs)
                    st.rerun()
                st.markdown('**옵션** ' + (ui.e(row.get('옵션')) if row and row.get('옵션') else '🟡 확인 필요 (수집 안 됨)'))
                st.markdown('**카테고리** ' + (ui.e((job.get('category') or {}).get('name')) or '🔴 쿠팡 연결 후 자동'))
                need = (row or {}).get('확인필요')
                if need:
                    st.warning('확인 필요: ' + need)
                if job.get('스마트스토어 초안'):
                    with st.expander('🟩 스마트스토어 등록 정보 (작성 완료 · 등록 API는 미구현 → 복사해서 등록)'):
                        st.code(_json.dumps(job['스마트스토어 초안'], ensure_ascii=False, indent=1), language='json')
            with k2:
                img0 = job.get('대표이미지_미리보기') or (row or {}).get('대표이미지')
                if img0:
                    st.image(img0, caption='대표 이미지')
            issues = ap.ready_issues(dict(row or {}, 쿠팡상품명=name_v, 판매가=sell_v), S) if row else ['등록 정보가 아직 없어요 (상세페이지 단계 먼저)']
            if not cp.credentials():
                issues.append('쿠팡 API 미연결 (🚀 마켓 상품 등록 → 쿠팡 연결 확인에서 키 저장)')
            if not (job.get('category') or {}).get('code'):
                issues.append('카테고리 미확인')
            for x in issues:
                st.error(x)
            if job['steps']['upload']['상태'] == ap.DONE:
                st.success(f"쿠팡 임시저장 완료 · 쿠팡 상품ID {job.get('쿠팡 상품ID')} → WING [상품 조회/수정]에서 [승인 요청]을 누르면 판매 시작")
            else:
                agree = st.checkbox('상품명·판매가·옵션·이미지·확인 필요 항목을 봤고, 쿠팡에 임시저장으로 올리는 것을 승인합니다.', key=f'ag_{jid}')
                if st.button('✅ 승인 → 쿠팡 임시저장', type='primary', disabled=bool(issues) or not agree):
                    try:
                        save_ready_row(dict(row, 쿠팡상품명=name_v.strip(), 판매가=int(sell_v)))
                        res = upload_job(job, S)
                        if res['결과'] == '테스트':
                            if res['오류']:
                                st.error('🧪 테스트 검사 실패 (전송 안 함): ' + res['오류'])
                            else:
                                st.success('🧪 테스트 통과 — 실제로는 보내지 않았어요. [🔌 API 연결 · 테스트 · 백업]에서 실제 실행 모드로 바꾸면 임시저장돼요.')
                        elif res['결과'] == '성공':
                            job['쿠팡 상품ID'] = res.get('쿠팡 상품ID')
                            ap.set_step(job, 'upload', ap.DONE, f"임시저장 · 상품ID {res.get('쿠팡 상품ID')}")
                            ap.set_step(job, 'status', ap.TODO, 'WING에서 [승인 요청] 후 자동으로 상태 확인')
                            st.success('임시저장했어요. WING에서 [승인 요청]을 눌러 주세요.')
                        else:
                            ap.set_step(job, 'upload', ap.ERR, res.get('오류', ''))
                            st.error(res.get('오류', '실패'))
                        ap.save(JOBS_DB, jobs)
                    except (cp.CoupangAPIError, quota.QuotaExceeded, PermissionError, ValueError, KeyError) as e:
                        st.error(f'등록 실패: {e}')
            st.divider()
            ir = st.checkbox('대표·상세 이미지가 실제 상품과 같고, 공급처(차이나꾹/1688) 이미지를 판매에 써도 되는지 확인했어요',
                             value=bool(job.get('이미지_권한_확인')), key=f'ir_{jid}')
            if ir != bool(job.get('이미지_권한_확인')):
                job['이미지_권한_확인'] = ir
                ap.save(JOBS_DB, jobs)
            ok_auto, why_auto = ap.auto_upload_ok(job, row, S, cu.load_log(UPLOAD_LOG))
            st.caption(('🤖 자동 등록 조건 충족' if ok_auto else '🤖 자동 등록 안 함: ' + ', '.join(why_auto))
                       + ' (자동 등록은 ⚙️ 설정에서 켜야 하고, 첫 시험 등록 성공 후에만 동작)')
            if ok_auto and S.get('auto_upload') and S.get('run_mode') == 'live' and job['steps']['upload']['상태'] != ap.DONE and not issues:
                try:
                    res_a = upload_job(job, S)
                    if res_a['결과'] == '성공':
                        job['쿠팡 상품ID'] = res_a.get('쿠팡 상품ID')
                        ap.set_step(job, 'upload', ap.DONE, f"자동 임시저장 · 상품ID {res_a.get('쿠팡 상품ID')}")
                        ap.save(JOBS_DB, jobs)
                        st.success('조건을 모두 만족해 자동으로 임시저장했어요. WING에서 [승인 요청]을 눌러 주세요.')
                except (cp.CoupangAPIError, quota.QuotaExceeded, PermissionError, ValueError, KeyError) as e:
                    st.error(f'자동 등록 실패: {e}')
            st.markdown('**🛒 차이나꾹 발주** (신청서 칸만 자동으로 채워요 · 신청·결제는 사장님이 직접)')
            o1, o2, o3 = st.columns([1, 2, 1])
            oq = o1.number_input('수량', min_value=1, value=int(S['order_qty']), key=f'oq_{jid}')
            oo = o2.text_input('옵션 (예: 블랙 / XL)', key=f'oo_{jid}')
            force = o3.checkbox('중복이어도 추가', key=f'of_{jid}')
            est = orders_cg.estimate(float(f.get('가격(위안)') or 0), int(oq), S) if f.get('가격(위안)') else None
            if est:
                st.caption(f"예상 총비용 {est['예상 총비용']:,}원 (개당 {est['개당 원가']:,}원) · {est['근거']} — 실제 견적은 차이나꾹 견적서로 확인")
            if st.button('🛒 차이나꾹 신청서 열기 + 발주 장부 기록', key=f'ord_{jid}', disabled=not f.get('가격(위안)')):
                try:
                    o = orders_cg.add(ORDERS_DB, {'상품명': f['상품명'], '상품 주소': job['주소'], '1688 원본': f.get('1688 원본') or '',
                                                  '옵션': oo.strip(), '수량': int(oq), '단가(위안)': f.get('가격(위안)'), '작업ID': jid}, S, force=force)
                    rg.from_order(RG_DB, o, str(job.get('쿠팡 상품ID') or ''))
                    u = job['주소'].split('#')[0] + f"#sd-order=chinaggook&qty={int(oq)}"
                    import subprocess, sys as _sys
                    if _sys.platform == 'darwin':
                        subprocess.Popen(['open', '-a', 'Google Chrome', u])
                        st.success(f"발주 {o['발주ID']} 기록 · 신청서를 크롬에서 채워요. 옵션·주소 확인 후 신청은 직접 눌러 주세요.")
                    else:
                        st.link_button('신청서 열기 ↗', u)
                except ValueError as e:
                    st.warning(str(e))
        with t_info:
            st.markdown(ui.badge('🟢 실데이터' if col else '🟡 목록 정보만') + f" {ui.e(f['정보 출처'])}", unsafe_allow_html=True)
            st.dataframe(pd.DataFrame([{'항목': k, '값': _json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else (v if v not in (None, '') else '🟡 확인 필요')}
                                       for k, v in f.items()]), hide_index=True, width='stretch')
            unk = ap.unknowns(f)
            if unk:
                st.warning('수집되지 않은 정보: ' + ', '.join(unk) + ' — 임의로 채우지 않았어요. 차이나꾹 화면에서 확인해 주세요.')
            if col and col.get('images'):
                st.image(col['images'][:8], width=120)
            c1, c2 = st.columns(2)
            c1.link_button('차이나꾹 상품 화면 ↗', job['주소'])
            if c2.button('상세 정보 다시 수집'):
                job['steps']['collect'] = {'상태': ap.TODO, '메모': ''}
                ap.save(JOBS_DB, jobs)
                st.rerun()
        with t_an:
            if an:
                st.markdown(ui.badge(('🟢 ' if an['데이터'].startswith('실데이터') else '🔴 ') + an['데이터']), unsafe_allow_html=True)
                st.markdown(ui.kpis([('월 검색수 (네이버)', f"{an['월 검색수']:,}" if an.get('월 검색수') else '미확인', f"경쟁 {an.get('경쟁(네이버)') or '미확인'}", 'info'),
                                     ('구매 의도', an['구매 의도'], an['의도 근거'], 'accent'),
                                     ('쿠팡 경쟁', f"리뷰 {an['쿠팡 리뷰 중간값']}" if an.get('쿠팡 리뷰 중간값') is not None else '미확인',
                                      f"광고 {an.get('쿠팡 광고 비중(%)')}% · 로켓 {an.get('쿠팡 로켓 비중(%)')}%" if an.get('쿠팡 리뷰 중간값') is not None else '쿠팡 시세 확인 필요', ''),
                                     ('1개당 순이익', ui.won(pi.get('순이익')), f"마진 {pi.get('이익률(%)')}% · 수수료 {pi.get('수수료율(%)')}%" if pi.get('순이익') is not None else '판매가 필요', 'good')]),
                            unsafe_allow_html=True)
                a1, a2 = st.columns([3, 2])
                with a1:
                    st.markdown('**롱테일 키워드 (구매 의도 높은 순)**')
                    st.dataframe(pd.DataFrame(an.get('롱테일') or [{'키워드': '네이버 키 연결 후 표시'}]), hide_index=True, width='stretch')
                with a2:
                    st.markdown('**수수료·순이익 계산 근거**')
                    st.dataframe(pd.DataFrame([{'항목': k, '값': v} for k, v in pi.items()]), hide_index=True, width='stretch')
                st.caption('구매 의도는 키워드 모양으로 추정한 값이에요 (규칙 기반). 쿠팡 검색량·판매량은 공식 자료가 없어 쓰지 않아요.')
        with t_ai:
            ok_gpt, why_gpt = gpt_ready(S)
            st.markdown(ui.badge(('🟢 GPT ' if ok_gpt else '🔴 GPT ') + why_gpt), unsafe_allow_html=True)
            plan = job.get('plan')
            if not plan:
                if job.get('manual_prompt'):
                    st.markdown('**GPT API가 꺼져 있어 무료 방식으로:** 아래 글을 ChatGPT에 붙여 넣고, 답을 아래 칸에 붙여 넣으세요.')
                    st.code(job['manual_prompt'], language='text')
                    ans = st.text_area('ChatGPT 답 붙여넣기', key=f'ans_{jid}')
                    if st.button('답 적용'):
                        try:
                            pl = dp.parse_answer(ans)[0]
                            pl.pop('id', None)
                            job['plan'] = pl
                            job['steps']['detail']['상태'] = ap.TODO
                            ap.save(JOBS_DB, jobs)
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))
                if job['steps']['detail']['상태'] == ap.ERR and st.button('GPT 다시 시도'):
                    job['steps']['detail']['상태'] = ap.TODO
                    ap.save(JOBS_DB, jobs)
                    st.rerun()
            else:
                p1, p2 = st.columns([3, 2])
                with p1:
                    st.markdown(f"**콘셉트** {ui.e(plan.get('컨셉'))} · **타깃** {ui.e(plan.get('타깃'))}", unsafe_allow_html=True)
                    try:
                        import streamlit.components.v1 as components
                        components.html(job.get('html') or '', height=560, scrolling=True)
                    except Exception:  # noqa: BLE001
                        st.code((job.get('html') or '')[:400], language='html')
                with p2:
                    st.markdown('**💬 AI 채팅으로 수정** — 예: "헤드카피 더 짧게", "40대 여성 출근룩 느낌으로"')
                    for h in job.get('chat', [])[-8:]:
                        with st.chat_message('user' if h['role'] == 'user' else 'assistant'):
                            st.write(h['content'])
                    msg = st.chat_input('수정할 내용을 말해 주세요', disabled=not ok_gpt, key=f'chat_{jid}')
                    if msg:
                        try:
                            res = ai_write(S, '채팅 수정', lambda key, model, pv, free: gpt.chat_edit(plan, f, job.get('chat', []), msg, key, model, provider=pv))
                            job['plan'] = res['기획']
                            job.setdefault('chat', []).extend([{'role': 'user', 'content': msg}, {'role': 'assistant', 'content': res['답변']}])
                            job['steps']['coupang']['상태'] = ap.TODO if job['steps']['coupang']['상태'] == ap.ERR else job['steps']['coupang']['상태']
                            ap.save(JOBS_DB, jobs)
                            st.rerun()
                        except gpt.GPTError as e:
                            runlog.record(RUN_LOG, 'gpt', 0, 1, [str(e)])
                            st.error(str(e))
                    st.divider()
                    st.markdown('**🖼️ AI 이미지 수정** (OpenAI로 이미지가 전송돼요 · 1장 약 ' + f"{int(S['gpt_image_krw'])}원 가정)")
                    imgs = (col or {}).get('images') or ([job['목록 정보'].get('사진')] if job['목록 정보'].get('사진') else [])
                    if imgs:
                        pick = st.selectbox('수정할 이미지', list(range(len(imgs))), format_func=lambda i: f'{i + 1}번 이미지', key=f'imgp_{jid}')
                        ins = st.text_input('어떻게 바꿀까요?', placeholder='배경을 밝은 스튜디오로, 중국어 글자 지우기', key=f'imgi_{jid}')
                        ok_img = bool(gpt.api_key()) and bool(S.get('gpt_enabled'))
                        if not ok_img:
                            st.caption('이미지 수정은 OpenAI(GPT) 키 + 유료 사용 켜기가 필요해요 (Gemini 무료·Claude로는 이미지 수정 불가).')
                        if st.button('이미지 수정', disabled=not (ok_img and ins)):
                            try:
                                import requests as _rq
                                gpt.charge(GPT_SPEND, int(S['gpt_image_krw']), int(S['gpt_budget_krw']))
                                raw = _rq.get(imgs[pick], timeout=30).content
                                out = gpt.edit_image(raw, ins, gpt.api_key(), S['gpt_image_model'])
                                IMG_DIR.mkdir(exist_ok=True)
                                fp = IMG_DIR / f'{jid}_{len(job.get("images", [])) + 1}.png'
                                fp.write_bytes(out)
                                job.setdefault('ai_images', []).append(str(fp))
                                runlog.record(RUN_LOG, 'gpt', 1, 0, detail='이미지 수정')
                                ap.save(JOBS_DB, jobs)
                                st.rerun()
                            except (gpt.GPTError, OSError) as e:
                                runlog.record(RUN_LOG, 'gpt', 0, 1, [str(e)])
                                st.error(str(e))
                    for fp in job.get('ai_images', [])[-4:]:
                        if Path(fp).exists():
                            st.image(fp)
                            st.download_button('내려받기', Path(fp).read_bytes(), Path(fp).name, 'image/png', key='dl_' + fp)
                    if job.get('ai_images'):
                        st.caption('⚠️ 쿠팡 API는 인터넷 주소의 이미지만 받아요. AI로 고친 이미지는 내려받아 WING에서 대표 이미지를 교체해 주세요.')
        with t_perf:
            if job['steps']['upload']['상태'] != ap.DONE:
                st.info('쿠팡 등록 후에 노출·판매 성과가 나와요.')
            else:
                if st.button('📊 성과 화면으로'):
                    go('🚀 마켓 상품 등록', '📊 노출·판매 성과')

elif page == '🔑 GPT 연결 · 예산':
    S = src.load_settings(SETTINGS)
    ok_gpt, why_gpt = gpt_ready(S)
    st.markdown('### ✍️ AI 글쓰기 연결 — 상품명·검색 키워드·상세페이지·채팅 수정·CS 답변')
    st.markdown(ui.badge(('🟢 ' if ok_gpt else '🔴 ') + why_gpt), unsafe_allow_html=True)
    PV = {'gemini': 'Gemini (Google) — 무료 구간 있음 · 기본', 'claude': 'Claude (Anthropic) — 유료', 'openai': 'GPT (OpenAI) — 유료 · 이미지 수정 가능'}
    pv = st.radio('글 쓰는 AI 고르기', list(PV), index=list(PV).index(S.get('ai_provider') or 'gemini'), format_func=lambda k: PV[k])
    tier = S.get('gemini_tier', 'free')
    if pv == 'gemini':
        tier = st.radio('Gemini 요금', ['free', 'paid'], index=0 if tier == 'free' else 1, horizontal=True,
                        format_func=lambda t: '무료 구간 (한도 낮음 · CS 문의는 개인정보 지우고 보냄)' if t == 'free' else '유료 (구글 결제 연결함 · 예산 한도 적용)')
    g1, g2 = st.columns(2)
    gm = g1.text_input('Gemini 모델', S.get('gemini_model') or 'gemini-2.5-flash')
    cm = g2.text_input('Claude 모델', S.get('claude_model') or 'claude-haiku-5-5')
    tm = g1.text_input('GPT 문구 모델', S['gpt_text_model'])
    im = g2.text_input('GPT 이미지 모델 (이미지 수정용)', S['gpt_image_model'])
    st.markdown('**유료 사용 (GPT · Claude · Gemini 유료)**')
    p1, p2, p3 = st.columns(3)
    en = p1.checkbox('유료 AI 사용 승인', value=bool(S['gpt_enabled']))
    bud = p2.number_input('이번 달 예산 (원)', min_value=0, value=int(S['gpt_budget_krw']), step=1000)
    tk = p3.number_input('글 1회 예상 비용 (원, 가정)', min_value=0, value=int(S['gpt_text_krw']), step=10)
    ik = p3.number_input('이미지 1장 예상 비용 (원, 가정)', min_value=0, value=int(S['gpt_image_krw']), step=10)
    TONES = ['친근하고 개성 있게', '깔끔하고 신뢰감 있게', '발랄하고 트렌디하게', '고급스럽게']
    tone = st.selectbox('기본 말투', TONES, index=TONES.index(S['gpt_tone']) if S['gpt_tone'] in TONES else 0)
    if st.button('AI 글쓰기 설정 저장', type='primary'):
        S.update(ai_provider=pv, gemini_tier=tier, gemini_model=gm.strip() or 'gemini-2.5-flash', claude_model=cm.strip() or 'claude-haiku-5-5',
                 gpt_enabled=en, gpt_budget_krw=int(bud), gpt_text_model=tm.strip() or gpt.DEFAULT_TEXT_MODEL,
                 gpt_image_model=im.strip() or gpt.DEFAULT_IMAGE_MODEL, gpt_text_krw=int(tk), gpt_image_krw=int(ik), gpt_tone=tone)
        src.save_settings(SETTINGS, S)
        st.success('저장했어요.')
        st.rerun()
    st.caption('키 넣기·연결 테스트는 [🔌 자동 연결 센터]의 Gemini / Claude / GPT 칸에서 해요.')
    if st.button('🔌 키 넣으러 가기'):
        st.session_state['open_service'] = pv
        go('🔌 자동 연결 센터', '🔌 자동 연결 센터')
    st.markdown('**실제 사용량 (AI가 알려 준 토큰 수)**')
    ur = gpt.usage_rows(AI_USAGE)
    if ur:
        st.dataframe(pd.DataFrame(ur), hide_index=True, width='stretch')
    else:
        st.caption('아직 사용 기록이 없어요.')
    st.caption(f'이번 달 유료 예상 비용 합계: {gpt.spent(GPT_SPEND):,}원 (가정값 기준 — 실제 청구는 각 회사 사용량 화면). Gemini 무료 구간은 0원으로 기록돼요.')

elif page == '📊 노출·판매 성과':
    import json as _json
    S = src.load_settings(SETTINGS)
    prices = rc.load_prices(PRICES_DB)
    creds = cp.credentials()
    jobs = ap.load(JOBS_DB)
    done = [j for j in jobs.values() if j['steps']['upload']['상태'] == ap.DONE]
    pdata = _json.loads(PERF_DB.read_text(encoding='utf-8')) if PERF_DB.exists() else {}
    st.markdown(ui.badge('🟢 판매 실적: 쿠팡 주문 API' if creds else '🔴 판매 실적: 쿠팡 API 미연결')
                + ui.badge('🟡 노출 순위: 크롬 확장 (실사용 검증 필요)') + ui.badge('🔴 클릭률: 쿠팡 공식 API 없음'), unsafe_allow_html=True)
    if not done:
        st.info('아직 쿠팡에 올린 상품이 없어요. [⚡ 상품 자동화 작업실]에서 승인 → 임시저장 후 WING 승인이 끝나면 여기서 성과를 봐요.')
    else:
        if creds and st.button('🔄 판매 실적 불러오기 (최근 30일, 조회만)', type='primary'):
            try:
                quota.use(USAGE_DB, 'coupang_api', len(perf.ORDER_STATUSES), limits())
                pdata['_orders'] = perf.orders_by_product(creds)
                pdata['_orders_at'] = ap.now()
                runlog.record(RUN_LOG, 'orders', 1, 0, detail=f"상품 {len(pdata['_orders'])}개")
            except (cp.CoupangAPIError, quota.QuotaExceeded) as e:
                runlog.record(RUN_LOG, 'orders', 0, 1, [str(e)])
                st.error(f'조회 실패: {e}')
            PERF_DB.write_text(_json.dumps(pdata, ensure_ascii=False), encoding='utf-8')
        for j in done:
            sid = str(j.get('쿠팡 상품ID') or '')
            rec = pdata.setdefault(sid, {})
            with st.container(border=True):
                st.markdown(f"**{ui.e(j['목록 정보'].get('상품명'))}** · 쿠팡 등록ID {ui.e(sid)}", unsafe_allow_html=True)
                c1, c2, c3 = st.columns(3)
                if creds and c1.button('상품 상태·쿠팡 상품번호 확인', key=f'pi_{sid}'):
                    try:
                        quota.use(USAGE_DB, 'coupang_api', 1, limits())
                        rec.update(perf.product_info(creds, sid))
                        PERF_DB.write_text(_json.dumps(pdata, ensure_ascii=False), encoding='utf-8')
                    except (cp.CoupangAPIError, quota.QuotaExceeded) as e:
                        st.error(str(e))
                url_in = c2.text_input('또는 쿠팡 상품 주소 붙여넣기', key=f'pu_{sid}', placeholder='https://www.coupang.com/vp/products/…')
                import re as _re
                m_ = _re.search(r'/vp/products/(\d+)', url_in or '')
                if m_ and rec.get('productId') != m_.group(1):
                    rec['productId'] = m_.group(1)
                    PERF_DB.write_text(_json.dumps(pdata, ensure_ascii=False), encoding='utf-8')
                pidn = rec.get('productId')
                kws_p = [j['키워드']] + [x['키워드'] for x in (j.get('analysis') or {}).get('롱테일', [])[:2]]
                if c3.button('🔎 검색 노출 순위 확인 (크롬)', key=f'rk_{sid}', disabled=not pidn):
                    if not open_bg([perf.rank_url(k, pidn) for k in kws_p]):
                        st.warning('노출 순위 확인은 Mac의 크롬(쇼핑몰 도우미 확장)에서만 돼요.')
                hist = perf.load_ranks(RANKS_DB).get(str(pidn), []) if pidn else []
                sales = (pdata.get('_orders') or {}).get(sid) if '_orders' in pdata else None
                m1, m2, m3, m4 = st.columns(4)
                m1.metric('상태', rec.get('상태') or '미확인')
                m2.metric('최근 노출 순위', (f"{hist[-1]['순위']}위" if hist[-1]['순위'] else '순위 밖') if hist else '미확인')
                m3.metric('30일 판매 수량', f"{sales['판매 수량']}개" if sales else ('0개' if '_orders' in pdata else '미확인'))
                m4.metric('클릭률', '미연결')
                if hist:
                    st.dataframe(pd.DataFrame(hist[-10:]), hide_index=True, width='stretch')
                st.markdown('**💡 개선안 (자동)**')
                sug = perf.suggestions(hist, sales if '_orders' in pdata else None, rc.price_for(prices, j['키워드']),
                                       (core.load_rows(READY_DB) and next((int(r.get('판매가') or 0) for r in core.load_rows(READY_DB) if r.get('id') == j.get('ready_id')), None)),
                                       j.get('analysis'))
                st.dataframe(pd.DataFrame(sug, columns=['우선순위', '제안', '근거']), hide_index=True, width='stretch')
        st.caption(f"판매 실적 마지막 조회: {pdata.get('_orders_at', '없음')} · 로켓그로스 주문은 별도 API라 아직 포함되지 않아요(별도 개발 항목).")

elif page == '⚖️ 1688·쿠팡 가격 비교':
    S = src.load_settings(SETTINGS)
    prices = rc.load_prices(PRICES_DB)
    rows_c, _, npr_c, _ = today_rows(S, prices)
    st.markdown(ui.badge('🟢 1688 원가: 차이나꾹 1688상품관 (확장 수집)') + ui.badge('🟢 쿠팡: 검색 화면 (확장 수집)')
                + ui.badge('🔴 쿠팡 판매량: 공식 자료 없음') + ui.badge('🟡 동일성: 상품명·규격·옵션으로 추정'), unsafe_allow_html=True)
    st.caption('1688.com 직접 검색은 로그인이 필요하고 공식 API는 중국 기업 인증이 필요해서, 1688 상품은 차이나꾹 1688상품관을 통해 가져와요.')
    cards_db = compare.load(CARDS_DB)
    sort_c = st.radio('정렬', ['예상 이익 높은 순', '경쟁 낮은 순', '동일성 높은 순'], horizontal=True, key='cmp_sort')
    out_c = []
    for r in rows_c:
        cc_ = compare.cards_for(cards_db, r['키워드'])
        col_ = collected.get(COLLECT_DB, r['주소'])
        _, sm_ = compare.compare(r['상품명'], (col_ or {}).get('options'), (cc_ or {}).get('cards'), r['판매가'])
        out_c.append({'상품명': r['상품명'], '키워드': r['키워드'], '1688가(¥)': r['1688가(¥)'], '총원가': r['총원가'], '판매가': r['판매가'],
                      '1개당 순이익': r['1개당 순이익'], '마진율(%)': r['마진율(%)'], '쿠팡 비교 상품': sm_['비교 상품 수'],
                      '유사 상품': sm_['유사 상품 수'], '유사 최저가': sm_.get('유사 최저가'), '유사 중간가': sm_.get('유사 중간가'),
                      '유사 리뷰 중간값': sm_.get('유사 리뷰 중간값'), '유사 로켓(%)': sm_.get('유사 로켓 비중(%)'),
                      '내 가격 위치': sm_.get('내 가격 위치', ''), '쿠팡 확인일': (cc_ or {}).get('date', '미확인'), '주소': r['주소']})
    if sort_c == '예상 이익 높은 순':
        out_c.sort(key=lambda x: -(x['1개당 순이익'] or -1e9))
    elif sort_c == '경쟁 낮은 순':
        out_c.sort(key=lambda x: (x['유사 리뷰 중간값'] if x['유사 리뷰 중간값'] is not None else 1e9, -(x['1개당 순이익'] or 0)))
    else:
        out_c.sort(key=lambda x: -x['유사 상품'])
    if out_c:
        st.dataframe(pd.DataFrame(out_c), hide_index=True, width='stretch')
        st.caption('쿠팡 경쟁 상품 이름은 [🤖 공급가·시세 자동 확인] 때 함께 저장돼요 (v1.7 확장부터). 상품별 비교표는 TOP 20 → [상세 분석]에서 볼 수 있어요.')
    else:
        st.info('오늘 분석한 상품이 없어요. [🏆 오늘의 수익상품 TOP 20]에서 자동 확인을 먼저 해 주세요.')

elif page == '📋 차이나꾹 발주 관리':
    S = src.load_settings(SETTINGS)
    orders = orders_cg.load(ORDERS_DB)
    qall = order_queue.load(QUEUE_DB)
    qc = order_queue.counts(qall)
    st.markdown(ui.section('🚀 대량 신청 대기열', '쿠팡 상품 → [🔎 차이나꾹에서 찾기] → 차이나꾹 상품 화면 [➕ 대량 신청 대기열에 담기]로 모여요. '
                           '시작하면 신청서가 하나씩 열려 자동으로 채워지고, 사장님이 [신청]을 누르면 다음 상품으로 넘어가요.'), unsafe_allow_html=True)
    st.markdown(ui.kpis([(k, f'{v}건', '', 'accent' if k == '대기' and v else '') for k, v in qc.items()]), unsafe_allow_html=True)
    if qall:
        st.dataframe(pd.DataFrame([{k: v for k, v in q.items() if k not in ('상품 주소', '쿠팡 주소', '사진')} for q in qall]), hide_index=True, width='stretch')
    q1, q2, q3 = st.columns(3)
    if q1.button(f"🚀 대량 신청 시작 ({qc['대기'] + qc['진행 중']}건)", type='primary', disabled=not (qc['대기'] + qc['진행 중'])):
        import subprocess, sys as _sys
        if _sys.platform == 'darwin':
            subprocess.Popen(['open', '-a', 'Google Chrome', 'https://domeggook.com/#sd-queue=start'])
            st.success('크롬에서 첫 신청서를 열어요. 옵션·수량 확인 → 사이트의 [신청]을 누르면 다음 상품이 자동으로 열려요. 결제는 차이나꾹에서 직접 하세요.')
        else:
            st.warning('대량 신청은 맥의 크롬(쇼핑몰 도우미 확장)에서만 돼요.')
    if q2.button('⚡ 대기열 상품 상세페이지·쿠팡 등록 시작', disabled=not qall):
        jobs_q = ap.load(JOBS_DB)
        started_q = {j['주소'] for j in jobs_q.values()}
        rows_q = [{'키워드': (q.get('검색어') or q['상품명'][:20]).strip(), '주소': q['상품 주소'], '원본': '', '상품명': q['상품명'],
                   '1688가(¥)': q.get('단가(위안)') or None, '사진': q.get('사진') or ''} for q in qall if q['상태'] != '건너뜀' and q['상품 주소'] not in started_q]
        if rows_q:
            start_autopilot(rows_q, S, rc.load_prices(PRICES_DB), limit=30, advance_n=2)
            st.success(f'{len(rows_q)}개 시작 → 🎯 자동화 보드에서 진행 상황과 승인')
        else:
            st.info('이미 모두 시작했어요.')
    if q3.button('완료·건너뜀 지우기', disabled=not (qc['신청 완료'] + qc['건너뜀'])):
        order_queue.clear(QUEUE_DB)
        st.rerun()
    st.markdown(ui.section('📋 발주 장부', ''), unsafe_allow_html=True)
    st.markdown(ui.badge('🟡 신청서 자동 입력: 칸만 채움 (실사용 검증 필요)') + ui.badge('🟠 신청·결제: 사장님 직접')
                + ui.badge('🔴 주문·결제 상태 자동 조회: 차이나꾹 공개 API 없음 → 사장님 입력'), unsafe_allow_html=True)
    sm_o = orders_cg.summary(orders)
    st.markdown(ui.kpis([(k, f'{v}건', '', 'info' if v else '') for k, v in sm_o.items() if k != '취소']), unsafe_allow_html=True)
    if not orders:
        st.info('아직 발주가 없어요. [⚡ 상품 자동화 작업실 → 최종 확인]의 [🛒 차이나꾹 신청서 열기 + 발주 장부 기록]을 누르면 여기에 쌓여요.')
    else:
        st.dataframe(pd.DataFrame(orders), hide_index=True, width='stretch')
        oid = st.selectbox('상태 바꿀 발주', [o['발주ID'] for o in orders][::-1],
                           format_func=lambda i: next(f"{o['상품명'][:30]} · {o['상태']}" for o in orders if o['발주ID'] == i))
        cur = next(o for o in orders if o['발주ID'] == oid)
        u1, u2, u3 = st.columns(3)
        ns = u1.selectbox('새 상태 (차이나꾹 화면에서 확인한 대로)', orders_cg.STATES, index=orders_cg.STATES.index(cur['상태']))
        qv = u2.number_input('실제 견적 (원, 차이나꾹 견적서)', min_value=0, value=int(cur.get('실제 견적(원)') or 0), step=1000)
        memo = u3.text_input('메모', cur.get('메모', ''))
        if st.button('발주 상태 저장', type='primary'):
            orders_cg.update(ORDERS_DB, oid, state=ns, **{'실제 견적(원)': int(qv) or None, '메모': memo})
            if ns in ('한국 도착', '로켓그로스 발송'):
                rg.from_order(RG_DB, cur)
                if ns == '로켓그로스 발송':
                    rg.update(RG_DB, oid, 단계='발송')
            st.success('저장했어요 (마지막 확인 시각 기록).')
            st.rerun()
        if S.get('rg_center_info'):
            st.markdown('**로켓그로스 물류센터 배송 정보 (차이나꾹 주문서 배송지 칸에 붙여 넣기)**')
            st.code(S['rg_center_info'], language='text')
        st.caption('개인정보 보호를 위해 확장은 주소·통관부호·연락처 칸을 자동으로 채우지 않아요. 위 정보를 복사해 직접 붙여 넣어 주세요.')
    with st.expander('로켓그로스 물류센터 배송 정보 저장 (한 번만)'):
        info = st.text_area('WING 입고 신청서에 나온 물류센터 주소·받는 사람·연락처', S.get('rg_center_info', ''))
        if st.button('배송 정보 저장'):
            S['rg_center_info'] = info.strip()
            src.save_settings(SETTINGS, S)
            st.success('저장했어요.')

elif page == '📦 로켓그로스 입고·재고':
    S = src.load_settings(SETTINGS)
    rows_r = rg.load(RG_DB)
    st.markdown(ui.badge('🔴 로켓그로스 API: 공개 문서로 확인 못 함 → WING 확인값 입력') + ui.badge('🟢 알림: 입력값 기준 자동'),
                unsafe_allow_html=True)
    sm_r = rg.summary(rows_r)
    st.markdown(ui.steps([(k, f'{v}건') for k, v in sm_r.items()]), unsafe_allow_html=True)
    al = rg.alerts(rows_r, int(S['low_stock']))
    for kind, name, msg in al:
        st.warning(f'**{kind}** · {name} — {msg}')
    if not rows_r:
        st.info('차이나꾹 발주를 기록하면 여기에 입고 준비 항목이 자동으로 생겨요.')
    else:
        view_r = [{k: v for k, v in r.items() if k != '체크'} | {'체크 완료': f"{sum(r['체크'].values())}/{len(r['체크'])}"} for r in rows_r]
        st.dataframe(pd.DataFrame(view_r), hide_index=True, width='stretch')
        rid = st.selectbox('업데이트할 상품', [r['발주ID'] for r in rows_r][::-1],
                           format_func=lambda i: next(f"{r['상품명'][:30]} · {r['단계']}" for r in rows_r if r['발주ID'] == i))
        cur = next(r for r in rows_r if r['발주ID'] == rid)
        a1, a2, a3 = st.columns(3)
        stage = a1.selectbox('단계', rg.STAGES, index=rg.STAGES.index(cur['단계']))
        pid = a2.text_input('쿠팡 상품 ID', cur.get('쿠팡 상품 ID', ''))
        sku = a3.text_input('SKU/옵션 ID', cur.get('SKU/옵션 ID', ''))
        inb = a1.text_input('입고 신청 번호', cur.get('입고 신청 번호', ''))
        ctr = a2.text_input('물류센터', cur.get('물류센터', ''))
        real = a3.number_input('실제 입고 수량 (0 = 아직)', min_value=0, value=int(cur.get('실제 입고 수량') or 0))
        stock = a1.number_input('판매 가능 재고 (WING, 0 = 미확인)', min_value=0, value=int(cur.get('판매 가능 재고') or 0))
        st.markdown('**입고 준비 체크리스트** (차이나꾹 → 물류센터 직배송이면 포장·바코드·입고 조건을 꼭 확인)')
        chk = {c: st.checkbox(c, value=cur['체크'].get(c, False), key=f'rgc_{rid}_{i}') for i, c in enumerate(rg.CHECKLIST)}
        if st.button('WING에서 확인한 값 저장', type='primary'):
            rg.update(RG_DB, rid, 단계=stage, **{'쿠팡 상품 ID': pid.strip(), 'SKU/옵션 ID': sku.strip(), '입고 신청 번호': inb.strip(),
                                               '물류센터': ctr.strip(), '실제 입고 수량': int(real) or None, '판매 가능 재고': int(stock) if stock else None,
                                               '체크': chk})
            st.success('저장했어요 (마지막 확인 시각 기록).')
            st.rerun()
        st.caption('로켓그로스 주문 현황·재고 자동 조회는 쿠팡이 공개 문서로 API를 확인해 주면 연결할게요 (지금은 🔴 미연결).')

elif page == '💬 AI 고객센터':
    S = src.load_settings(SETTINGS)
    creds = cp.credentials()
    live = S.get('run_mode') == 'live'
    d_cs = cs.load(CS_DB)
    cnt = cs.counts(d_cs)
    st.markdown(ui.badge('🟢 쿠팡 문의 조회·답변 API' if creds else '🔴 쿠팡 API 미연결') + ui.badge('🟡 실사용 검증 필요 (첫 발송 전)')
                + ui.badge('🟢 자동응답 ON' if S['cs_auto'] else '⚪ 자동응답 OFF') + ui.badge('🚀 실제 발송' if live else '🧪 테스트 (발송 안 함)'),
                unsafe_allow_html=True)
    st.markdown(ui.kpis([('미처리 문의', f"{cnt['미처리']}건", '', 'accent'), ('기한 임박 (6시간 이내)', f"{cnt['기한 임박(6시간)']}건", '고객센터 문의 24시간·상품 문의 48시간 기준', ''),
                         ('사람 확인 필요', f"{cnt['사람 확인']}건", '환불·불량·개인정보 등', ''), ('자동 발송 완료', f"{cnt['자동 발송']}건", '', 'good')]),
                unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    on = c1.checkbox('자동응답 ON (안전 유형·상품 문의만)', value=bool(S['cs_auto']))
    use_g = c2.checkbox('답변에 GPT 사용 (GPT가 켜져 있을 때)', value=bool(S['cs_gpt']))
    if c3.button('설정 저장'):
        S.update(cs_auto=on, cs_gpt=use_g, cs_fail_streak=0 if on and not S['cs_auto'] else S['cs_fail_streak'])
        src.save_settings(SETTINGS, S)
        st.rerun()

    def _send(iid, content):
        return cs.send_reply(creds, cu._send, iid, content, S['cp_wing_id'])

    def _facts(pid):
        jobs_ = ap.load(JOBS_DB)
        for j in jobs_.values():
            if str(j.get('쿠팡 상품ID') or '') == str(pid) and pid:
                f_ = ap.facts(j, collected.get(COLLECT_DB, j['주소']))
                stock_ = next((r['판매 가능 재고'] for r in rg.load(RG_DB) if r.get('쿠팡 상품 ID') == str(pid)), None)
                return dict(f_, **{'판매 가능 재고': stock_, '상세 기획': {k: (j.get('plan') or {}).get(k) for k in ('핵심특징', '사용추천')}})
        return None

    def _gpt_cs(r, facts_):
        ok_, _ = gpt_ready(S)
        if not (ok_ and S['cs_gpt'] and facts_):
            return None
        return ai_write(S, 'CS 답변', lambda key, model, pv, free: gpt.cs_answer(gpt.redact(r['내용']) if free else r['내용'], r['유형'], facts_, key, model, provider=pv))

    if st.button('🔄 새 문의 불러오기 + 답변 처리', type='primary', disabled=not creds):
        try:
            quota.use(USAGE_DB, 'coupang_api', 2, limits())
            new = cs.ingest(CS_DB, cs.fetch_online(creds, cu._send) + cs.fetch_callcenter(creds, cu._send))
            res_cs = cs.process(CS_DB, {'facts': _facts, 'gpt': _gpt_cs, 'send': _send, 'live': live}, S)
            if res_cs['자동응답 꺼짐']:
                S['cs_auto'] = False
            S['cs_fail_streak'] = res_cs['연속 실패']
            src.save_settings(SETTINGS, S)
            runlog.record(RUN_LOG, 'cs', res_cs['자동 발송'] + res_cs['테스트 발송'] + res_cs['초안'], res_cs['실패'],
                          ['자동응답 오류로 자동 중단'] if res_cs['자동응답 꺼짐'] else [], f'새 문의 {new}건')
            st.success(f"새 문의 {new}건 · 자동 발송 {res_cs['자동 발송']} · 테스트 {res_cs['테스트 발송']} · 초안 {res_cs['초안']} · 사람 확인 {res_cs['사람 확인']} · 실패 {res_cs['실패']}")
            if res_cs['자동응답 꺼짐']:
                st.error('발송이 연속으로 실패해서 자동응답을 껐어요. 원인을 확인한 뒤 다시 켜 주세요.')
        except (cp.CoupangAPIError, quota.QuotaExceeded) as e:
            runlog.record(RUN_LOG, 'cs', 0, 1, [str(e)])
            st.error(f'문의 조회 실패: {e}')
    d_cs = cs.load(CS_DB)
    pend = [r for r in d_cs.values() if r['상태'] not in ('발송 완료', '테스트 발송', '처리 완료')]
    pend.sort(key=lambda r: cs.hours_left(r) if cs.hours_left(r) is not None else 99)
    for r in pend[:20]:
        with st.container(border=True):
            hl = cs.hours_left(r)
            st.markdown(ui.badge(r['유형']) + ui.badge(r['종류']) + ui.badge(r['상태'])
                        + (ui.badge(f'⛔ 기한 {hl}시간' if hl is not None and hl <= 6 else f'남은 {hl}시간') if hl is not None else ''), unsafe_allow_html=True)
            st.markdown(f"**문의** {ui.e(r['내용'])}", unsafe_allow_html=True)
            txt = st.text_area('답변 (수정 가능 · 쿠팡 답변은 보낸 뒤 수정 불가)', r.get('답변', ''), key=f"cs_{r['문의ID']}")
            st.caption(f"근거: {r.get('근거') or '-'} · " + ' / '.join(r.get('기록', [])[-2:]))
            b1, b2 = st.columns(2)
            if r['종류'] == '상품 문의' and b1.button('이 답변 보내기', key=f"css_{r['문의ID']}", disabled=not creds):
                try:
                    stt = cs.manual_send(CS_DB, r['문의ID'], txt, {'send': _send, 'live': live})
                    runlog.record(RUN_LOG, 'cs', 1, 0, detail=f"수동 {stt}")
                    st.success(stt)
                    st.rerun()
                except (ValueError, cp.CoupangAPIError) as e:
                    runlog.record(RUN_LOG, 'cs', 0, 1, [str(e)])
                    st.error(str(e))
            if r['종류'] != '상품 문의':
                b1.caption('고객센터 문의는 WING에서 답변해 주세요 (답변 초안을 복사해 쓰세요).')
            if b2.button('처리 완료로 표시', key=f"csd_{r['문의ID']}"):
                d2 = cs.load(CS_DB)
                d2[r['문의ID']]['상태'] = '처리 완료'
                cs.save(CS_DB, d2)
                st.rerun()
    if not pend:
        st.info('미처리 문의가 없어요.' if d_cs else '[🔄 새 문의 불러오기]를 누르면 쿠팡 문의를 가져와요.')
    st.caption('예약 실행이 없어서 문의 확인은 이 버튼이나 홈 화면을 열 때만 돼요 (매일 예약 실행은 별도 개발 항목).')

elif page == '🔌 API 연결 · 테스트 · 백업':
    import json as _json
    connections_panel()
    st.divider()
    S = src.load_settings(SETTINGS)
    st.markdown('**실행 모드**')
    mode = st.radio('실행 모드', ['test', 'live'], index=0 if S.get('run_mode') != 'live' else 1, horizontal=True,
                    format_func=lambda m: '🧪 테스트 — 쿠팡 등록·CS 답변을 실제로 보내지 않고 검사만' if m == 'test' else '🚀 실제 실행 — 승인한 등록·조건 맞는 CS 답변을 실제로 보냄')
    auto_up = st.checkbox('조건을 모두 만족한 상품은 자동 임시저장 (첫 시험 등록 성공 후에만)', value=bool(S['auto_upload']))
    if st.button('실행 모드 저장', type='primary'):
        S.update(run_mode=mode, auto_upload=auto_up)
        src.save_settings(SETTINGS, S)
        st.success('저장했어요.')
        st.rerun()
    st.divider()
    st.markdown('**API 연결 테스트** (조회만 — 아무것도 바꾸지 않음)')
    tests_ = _json.loads(TESTS_DB.read_text(encoding='utf-8')) if TESTS_DB.exists() else {}
    t1, t2, t3 = st.columns(3)

    def _rec(name, ok, msg):
        tests_[name] = {'결과': '✅ 성공' if ok else '⛔ 실패', '내용': str(msg)[:200], '시각': ap.now()}
        TESTS_DB.write_text(_json.dumps(tests_, ensure_ascii=False), encoding='utf-8')

    if t1.button('네이버 검색광고 테스트'):
        c_ = nad.credentials()
        if not c_:
            _rec('네이버 검색광고', False, '키 없음')
        else:
            try:
                quota.use(USAGE_DB, 'naver_ad', 1, limits())
                _rec('네이버 검색광고', True, f"연관 키워드 {len(nad.keyword_stats(['요가복'], c_))}개")
            except Exception as e:  # noqa: BLE001
                _rec('네이버 검색광고', False, e)
    if t2.button('쿠팡 WING 테스트'):
        c_ = cp.credentials()
        if not c_:
            _rec('쿠팡 WING', False, '키 없음')
        else:
            try:
                quota.use(USAGE_DB, 'coupang_api', 1, limits())
                _rec('쿠팡 WING', True, f"내 상품 {len(cp.list_my_products(c_))}개 조회")
            except Exception as e:  # noqa: BLE001
                _rec('쿠팡 WING', False, e)
    if t3.button('OpenAI(GPT) 테스트'):
        k_ = gpt.api_key()
        if not k_:
            _rec('OpenAI', False, '키 없음')
        else:
            try:
                import requests as _rq
                r_ = _rq.get(gpt.BASE + '/models', headers={'Authorization': f'Bearer {k_}'}, timeout=20)
                _rec('OpenAI', r_.status_code == 200, f'HTTP {r_.status_code} (비용 없음)')
            except Exception as e:  # noqa: BLE001
                _rec('OpenAI', False, e)
    rows_t = [{'API': n, **tests_.get(n, {'결과': '미실행', '내용': '', '시각': ''})} for n in ('네이버 검색광고', '쿠팡 WING', 'OpenAI')]
    rows_t.append({'API': '크롬 확장 (쿠팡·차이나꾹 읽기)', '결과': '✅ 수신 기록 있음' if (collected.load(COLLECT_DB) or cg.load_supply(SUPPLY_DB)) else '미확인',
                   '내용': '확장이 보낸 자료 기준', '시각': ''})
    rows_t.append({'API': '로켓그로스 API', '결과': '🔴 미연결', '내용': '공개 문서로 확인 못 함', '시각': ''})
    rows_t.append({'API': '차이나꾹 API', '결과': '🔴 없음', '내용': '공개 API 없음 → 확장으로 칸만 채움', '시각': ''})
    st.dataframe(pd.DataFrame(rows_t), hide_index=True, width='stretch')
    st.caption('키는 이 맥의 키체인에 저장돼 있어서 프로그램을 업데이트해도 다시 연결할 필요가 없어요. 쿠팡 키는 6개월마다 재발급이 필요할 수 있어요.')
    st.divider()
    st.markdown('**자료 백업** (설치 스크립트가 업데이트 전에 자동 백업도 해요)')
    if st.button('지금 백업'):
        import zipfile as _zf
        BACKUP_DIR.mkdir(exist_ok=True)
        fp_b = BACKUP_DIR / f"backup_{ap.now().replace(':', '').replace(' ', '_')}.zip"
        with _zf.ZipFile(fp_b, 'w') as z:
            for f_ in Path(__file__).parent.glob('*.json'):
                z.write(f_, f_.name)
        st.success(f'백업했어요: {fp_b.name}')
    bks = sorted(BACKUP_DIR.glob('*.zip'), reverse=True)[:10] if BACKUP_DIR.exists() else []
    for b in bks:
        st.download_button(f'⬇️ {b.name}', b.read_bytes(), b.name, 'application/zip', key='bk_' + b.name)

elif page == '🔌 자동 연결 센터':
    S = src.load_settings(SETTINGS)
    tests_c = conn.load(TESTS_DB)
    st.markdown('각 서비스의 키를 넣고 **[연결 테스트]**를 누르면, 실제 공식 API를 한 번 조회해서 응답을 보여 줘요 (조회만 — 아무것도 바꾸지 않음). '
                '키는 이 맥의 키체인에만 저장돼요.')
    m1, m2 = st.columns([2, 3])
    mode_c = m1.radio('실행 모드', ['test', 'live'], index=0 if S.get('run_mode') != 'live' else 1, horizontal=True, key='center_mode',
                      format_func=lambda m: '🧪 테스트 (보내지 않음)' if m == 'test' else '🚀 실제 실행')
    if mode_c != S.get('run_mode'):
        S['run_mode'] = mode_c
        src.save_settings(SETTINGS, S)
        st.rerun()
    m2.caption('테스트: 쿠팡 등록·CS 답변을 실제로 보내지 않고 검사만 해요. 조회(연결 테스트·재고·주문)는 두 모드 모두 실제로 해요. '
               '등록·발주·결제는 실제 모드에서도 사장님 승인 후에만 실행돼요.')

    with st.expander('🧭 기능별 상태 — 빨간·노란 항목의 버튼을 누르면 바로 해결 화면/실제 테스트로 가요', expanded=False):
        render_actions(status.features(status_ctx(), RUN_LOG), key='cact')
    rows_state = []
    for sid, sv in conn.SERVICES.items():
        saved = True if sid == 'chinaggook' else (bool(creds_for(sid)))
        stt, hint = conn.state(sid, saved, tests_c.get(sid))
        rows_state.append({'서비스': sv['이름'], '상태': stt, '용도': sv['용도'], '비용': sv['비용'], '안내': hint})
    st.dataframe(pd.DataFrame(rows_state), hide_index=True, width='stretch')
    for sid, sv in conn.SERVICES.items():
        last = tests_c.get(sid)
        saved = True if sid == 'chinaggook' else bool(creds_for(sid))
        stt, hint = conn.state(sid, saved, last)
        with st.expander(f"{stt.split(' ')[0]} {sv['이름']} — {sv['용도']}", expanded=(st.session_state.get('open_service') == sid)
                         or ((stt.startswith('🔴') or stt.startswith('⛔')) and sid in ('openai', 'coupang') and not st.session_state.get('open_service'))):
            st.markdown(ui.badge(stt) + ui.badge('비용: ' + sv['비용']), unsafe_allow_html=True)
            st.caption('발급·준비: ' + sv['발급'])
            if sv['keys']:
                key_box(sv['이름'], sv['service'], sv['keys'], sv['labels'], '키를 붙여 넣고 저장하세요. (화면·파일에 남지 않고 키체인에만 저장)')
            if sid == 'chinaggook':
                u_ = st.text_input('차이나꾹 1688상품관 검색 결과 주소 (요가복 검색 후 주소창 복사)', S.get('chinaggook_search_url') or '', key='cc_url')
                if st.button('검색 주소 저장', key='cc_url_save'):
                    try:
                        S['chinaggook_search_url'] = cg.template_from_example(u_, '요가복')
                        src.save_settings(SETTINGS, S)
                        st.success('저장했어요.')
                    except ValueError as e:
                        st.error(str(e))
                st.caption('크롬 확장: chrome://extensions → 쇼핑몰 도우미 (홈 폴더/ShopAuto/app/chrome_extension) 가 켜져 있어야 해요.')
            if st.button(f"🔍 {sv['이름']} 연결 테스트", key=f'ct_{sid}'):
                res_t = do_conn_test(sid)
                last = res_t
                (st.success if res_t['결과'].startswith('✅') else st.error)(f"{res_t['결과']} — {res_t['응답(일부)']}")
                if res_t.get('상품'):
                    st.dataframe(pd.DataFrame(res_t['상품']), hide_index=True, width='stretch')
            if last:
                st.markdown('**마지막 테스트 결과 (실제 응답)**')
                st.dataframe(pd.DataFrame([{k: str(v) for k, v in last.items()}]), hide_index=True, width='stretch')
                if last.get('해결 방법'):
                    st.warning('해결 방법: ' + last['해결 방법'])
            st.markdown('**제한사항** — ' + ' / '.join(sv['제한']))
            if sid == 'chinaggook':
                S_c = src.load_settings(SETTINGS)
                fu = st.text_input('차이나꾹 대행신청(신청서) 화면 주소 — 크롬에서 신청서 화면을 열고 주소창 주소를 복사해 붙여 넣기',
                                   S_c.get('chinaggook_form_url') or '', key='cg_form_url', placeholder='https://...domeggook.com/...')
                if st.button('💾 신청서 주소 저장', key='cg_form_save', disabled=not (fu or '').strip().startswith('https://')):
                    S_c['chinaggook_form_url'] = fu.strip()
                    src.save_settings(SETTINGS, S_c)
                    st.success('저장했어요. 크롬 확장이 다음 신청부터 이 주소로 신청서를 열고 칸을 채워요.')
                if not S_c.get('chinaggook_form_url'):
                    st.warning('신청서 주소가 아직 없어요 → 신청서 자동 작성이 안 돼요.')
                if st.button('🔧 연결 통로 다시 켜기', key='bridge_fix'):
                    ok_b, msg_b = ensure_bridge(force=True)
                    (st.success if ok_b else st.error)(msg_b)
                    if ok_b:
                        do_conn_test('chinaggook')
                        st.rerun()
                st.caption('"연결 통로"는 크롬 확장이 읽은 정보를 이 프로그램에 넘겨 주는 작은 프로그램이에요 (내 맥 안에서만 · 127.0.0.1:8502).')
    with st.expander('🧾 연결 테스트 기록 (최근 100건)'):
        hist = tests_c.get('_history') or []
        if hist:
            st.dataframe(pd.DataFrame(hist[::-1]), hide_index=True, width='stretch')

elif page == '📊 실제 운영 현황':
    import json as _json
    S = src.load_settings(SETTINGS)
    creds = cp.credentials()
    ops = _json.loads(OPS_DB.read_text(encoding='utf-8')) if OPS_DB.exists() else {}

    def _save_ops():
        OPS_DB.write_text(_json.dumps(ops, ensure_ascii=False), encoding='utf-8')

    def _section(title, src_badge, key, fetch, cols_note=''):
        with st.container(border=True):
            got = ops.get(key) or {}
            st.markdown(f'**{title}** ' + ui.badge(src_badge) + ui.badge('마지막 조회 ' + (got.get('시각') or '없음')), unsafe_allow_html=True)
            if st.button('🔄 새로 불러오기 (조회만)', key='ops_' + key, disabled=fetch is None):
                t0 = ap.now()
                try:
                    rows_, res_ = fetch()
                    ops[key] = {'시각': t0, '행': rows_[:200], '요청': res_.get('요청', ''), '결과': res_.get('결과', ''), 'HTTP': res_.get('HTTP', ''),
                                '해결 방법': res_.get('해결 방법', '')}
                    runlog.record(RUN_LOG, 'ops', 1 if res_.get('결과', '').startswith('✅') else 0, 0 if res_.get('결과', '').startswith('✅') else 1,
                                  [res_.get('해결 방법', '')] if not res_.get('결과', '').startswith('✅') else [], title)
                except (cp.CoupangAPIError, quota.QuotaExceeded) as e:
                    ops[key] = {'시각': t0, '행': [], '결과': '⛔ 실패', '해결 방법': str(e)}
                _save_ops()
                got = ops[key]
            if got:
                if got.get('결과', '').startswith('⛔'):
                    st.error(f"조회 실패 (HTTP {got.get('HTTP')}): {got.get('해결 방법')}")
                if got.get('행'):
                    st.dataframe(pd.DataFrame(got['행']), hide_index=True, width='stretch')
                elif got.get('결과', '').startswith('✅'):
                    st.caption('조회 성공 · 해당 기간 자료 없음')
                st.caption(f"요청: {got.get('요청', '')} {cols_note}")
            elif fetch is None:
                st.caption('🔴 API 미연결 — [🔌 자동 연결 센터]에서 연결하세요.')

    from datetime import date as _date, timedelta as _td
    today_s = _date.today().isoformat()
    week_s = (_date.today() - _td(days=6)).isoformat()

    def _orders():
        quota.use(USAGE_DB, 'coupang_api', len(perf.ORDER_STATUSES), limits())
        rows_ = []
        def send_(m, p, prm, b, c):
            return cu._send(m, p, prm, b, c)
        o = perf.orders_by_product(creds, 7, send=send_)
        for sid_, v in o.items():
            rows_.append(dict({'등록상품ID': sid_}, **v))
        return rows_, {'결과': '✅ 성공', '요청': 'GET ordersheets (최근 7일, 상태 5종)'}

    def _products():
        quota.use(USAGE_DB, 'coupang_api', 1, limits())
        return cp.list_my_products(creds, 50), {'결과': '✅ 성공', '요청': 'GET seller-products (최대 50)'}

    def _rg_inv():
        quota.use(USAGE_DB, 'coupang_api', 1, limits())
        return conn.rg_inventory(creds)

    def _rg_ord():
        quota.use(USAGE_DB, 'coupang_api', 1, limits())
        return conn.rg_orders(creds, week_s, today_s)

    def _ss_orders():
        vals = [keystore.get('shop-smartstore', k) for k in conn.SERVICES['smartstore']['keys']]
        tok, res_ = conn.smartstore_token(*vals)
        if not tok:
            return [], res_
        return conn.smartstore_orders(tok, 24)

    ss_ok = all(keystore.get('shop-smartstore', k) for k in conn.SERVICES['smartstore']['keys'])
    o1, o2 = st.columns(2)
    with o1:
        _section('🛒 쿠팡 주문·배송 (판매자배송, 최근 7일)', '🟢 공식 API' if creds else '🔴 미연결', 'cp_orders', _orders if creds else None)
        _section('📦 로켓창고 재고 (로켓그로스)', '🟢 공식 API (실사용 검증 필요)' if creds else '🔴 미연결', 'rg_inv', _rg_inv if creds else None)
        _section('🟩 스마트스토어 주문 변경 (최근 24시간)', '🟢 공식 API (실사용 검증 필요)' if ss_ok else '🔴 미연결', 'ss_orders', _ss_orders if ss_ok else None)
    with o2:
        _section('🏷️ 쿠팡 상품 상태', '🟢 공식 API' if creds else '🔴 미연결', 'cp_products', _products if creds else None)
        _section('🚚 로켓그로스 주문 (최근 7일)', '🟡 공식 API · 날짜 형식 실사용 확인 필요' if creds else '🔴 미연결', 'rg_orders', _rg_ord if creds else None)
        with st.container(border=True):
            cnt_ = cs.counts(cs.load(CS_DB))
            st.markdown('**💬 고객 문의** ' + ui.badge('🟢 공식 API' if creds else '🔴 미연결'), unsafe_allow_html=True)
            st.markdown(ui.kpis([('미처리', f"{cnt_['미처리']}건", '', 'accent'), ('기한 임박', f"{cnt_['기한 임박(6시간)']}건", '', ''),
                                 ('사람 확인', f"{cnt_['사람 확인']}건", '', '')]), unsafe_allow_html=True)
            if st.button('💬 AI 고객센터 열기'):
                go('📊 실제 운영 현황', '💬 AI 고객센터')
    st.info('로켓그로스 제한사항: 입고 신청·입고 예약·바코드 출력은 공개 API 목록에 없어서 WING에서 직접 해요 → [📦 로켓그로스 입고·재고]에서 체크리스트·기록. '
            '로켓그로스 상품 수량은 입고 수량으로 정해져요 (API로 바꿀 수 없음).')

elif page == '🎯 자동화 보드':
    S = src.load_settings(SETTINGS)
    prices = rc.load_prices(PRICES_DB)
    jobs = ap.load(JOBS_DB)
    ctx_b = autopilot_ctx(S, prices)
    # 진행 중 작업은 열 때마다 다음 단계로 (한 번에 최대 3개 — AI·API 호출 아끼기)
    moving = [j for j in jobs.values() if j['steps']['upload']['상태'] != ap.DONE
              and not any(j['steps'][k]['상태'] in (ap.NEED, ap.BLOCK, ap.ERR) for k in ('detail', 'coupang', 'upload'))]
    for j in sorted(moving, key=lambda x: x['만든 시각'])[:3]:
        ap.advance(j, ctx_b)
    ap.save(JOBS_DB, jobs)
    ready_all = {r['id']: r for r in (core.load_rows(READY_DB) if READY_DB.exists() else [])}

    def _stage(j):
        stp = j['steps']
        if stp['upload']['상태'] == ap.DONE:
            return 'done'
        if stp['upload']['상태'] == ap.NEED or stp['margin']['상태'] == ap.NEED or stp['detail']['상태'] == ap.NEED or any(stp[k]['상태'] in (ap.BLOCK, ap.ERR) for k, _ in ap.STEPS):
            return 'confirm'
        return 'running'

    groups = {'confirm': [], 'running': [], 'done': []}
    for j in sorted(jobs.values(), key=lambda x: x['만든 시각'], reverse=True):
        groups[_stage(j)].append(j)
    rows_t, _, _, _ = today_rows(S, prices)
    started = {j['주소'] for j in jobs.values()}
    picks = [r for r in rows_t if r['분류'] in ('🟢 우선 검토', '🟡 추가 검토') and r['주소'] not in started][:6]
    st.markdown(ui.kpis([('🏆 오늘의 추천', f'{len(picks)}개', '마진 기준 통과 · 아직 시작 안 함', 'info'),
                         ('⚡ 자동 진행 중', f"{len(groups['running'])}개", '수집·분석·상세페이지 작성 중', ''),
                         ('👆 사장님 확인 대기', f"{len(groups['confirm'])}개", '승인하거나 빠진 정보만 채우면 끝', 'accent'),
                         ('✅ 쿠팡 등록 완료', f"{len(groups['done'])}개", '임시저장 · WING 승인 요청', 'good')]), unsafe_allow_html=True)
    if S.get('run_mode') != 'live':
        st.caption('🧪 지금은 테스트 모드라 [승인]을 눌러도 쿠팡에 실제로 보내지 않고 검사만 해요. (🔌 자동 연결 센터에서 실제 실행으로)')

    # 🎨 상세페이지 컨셉 — 사장님이 확정해야 AI가 상세페이지를 만들기 시작
    ok_c = bool(S.get('detail_concept_ok')) and bool((S.get('detail_concept') or '').strip())
    with st.expander(('🎨 상세페이지 컨셉: ✅ 확정됨 — ' + ui.e(S['detail_concept'][:40]) + '…') if ok_c
                     else '🎨 상세페이지 컨셉을 먼저 확정해 주세요 (확정 전에는 AI가 상세페이지를 만들지 않아요)', expanded=not ok_c):
        pc = st.radio('기본 틀', list(CONCEPTS), horizontal=True, key='b_cpreset')
        if st.button('이 틀로 채우기', key='b_cfill'):
            st.session_state['b_ctext'] = CONCEPTS[pc]
        txt_c = st.text_area('내 컨셉 — 구성 순서·분위기·꼭 넣을 말·피할 말을 자유롭게 고쳐 쓰세요',
                             S.get('detail_concept') or CONCEPTS[pc], height=130, key='b_ctext')
        if st.button('✅ 이 컨셉으로 확정', key='b_cok', type='primary', disabled=not (txt_c or '').strip()):
            S['detail_concept'], S['detail_concept_ok'] = txt_c.strip(), True
            src.save_settings(SETTINGS, S)
            n_rel = ap.release_concept_wait(jobs)
            ap.save(JOBS_DB, jobs)
            st.success('컨셉을 확정했어요.' + (f' 기다리던 상품 {n_rel}개를 이 컨셉으로 만들기 시작해요.' if n_rel else ''))
            st.rerun()
        st.caption('처음에는 🙋 하나씩으로 1개를 만들어 보고, 마음에 들면 📦 대량으로 나머지를 같은 컨셉으로 만드세요. '
                   '이미 만든 상품은 [자세히 보기 · AI 채팅 수정]에서 고쳐요. 사실(소재·사이즈·구성)은 수집된 정보만 써요.')

    mode = st.radio('작업 방식', ['🙋 하나씩 (내가 골라서)', '📦 대량 (한꺼번에)'], horizontal=True, key='board_mode')
    bulk = mode.startswith('📦')

    def _issues(j, row, nm=None, sp=None):
        iss = ap.ready_issues(dict(row, 쿠팡상품명=row.get('쿠팡상품명') if nm is None else nm,
                                   판매가=row.get('판매가') if sp is None else sp), S)
        if not cp.credentials():
            iss.append('쿠팡 API 미연결')
        if not (j.get('category') or {}).get('code'):
            iss.append('카테고리 미확인 (쿠팡 연결 후 자동)')
        return iss

    def _approve(j, row):
        save_ready_row(row)
        res = upload_job(j, S)
        if res['결과'] == '성공':
            j['쿠팡 상품ID'] = res.get('쿠팡 상품ID')
            ap.set_step(j, 'upload', ap.DONE, f"임시저장 · 상품ID {res.get('쿠팡 상품ID')}")
        return res

    # ① 사장님 확인 대기 — 가장 중요
    st.markdown(ui.section('👆 사장님 확인 대기', '결정적인 것만 보여 줘요: 상품명 · 판매가(순이익) · 대표 이미지 · 확인 필요 항목. 나머지는 이미 자동으로 채웠어요.'),
                unsafe_allow_html=True)
    if not groups['confirm']:
        st.caption('확인할 상품이 없어요.')
    ok_all = [(j, ready_all[j.get('ready_id')]) for j in groups['confirm'] if j['steps']['upload']['상태'] == ap.NEED
              and ready_all.get(j.get('ready_id')) and not _issues(j, ready_all[j['ready_id']])]
    if bulk and groups['confirm']:
        if st.button(f'✅ 문제없는 {len(ok_all)}개 모두 승인 → 쿠팡 임시저장', key='b_ok_all', type='primary', disabled=not ok_all):
            n_ok, errs = 0, []
            for j, row in ok_all:
                try:
                    res = _approve(j, row)
                    n_ok += res['결과'] in ('성공', '테스트') and not res.get('오류')
                    if res.get('오류'):
                        errs.append(f"{row.get('쿠팡상품명', '')[:20]}: {res['오류']}")
                except (cp.CoupangAPIError, quota.QuotaExceeded, PermissionError, ValueError, KeyError) as e:
                    errs.append(f"{row.get('쿠팡상품명', '')[:20]}: {e}")
            ap.save(JOBS_DB, jobs)
            (st.success if not errs else st.warning)(f'{n_ok}개 처리' + (' (🧪 테스트: 실제 전송 안 함)' if S.get('run_mode') != 'live' else '')
                                                    + (' · 실패: ' + ' / '.join(errs[:5]) if errs else ''))
        st.caption('상품명·판매가를 고치거나 확인할 게 있는 상품은 아래 카드에서 하나씩 승인하세요.')
    for j in groups['confirm']:
        jid = j['id']
        row = ready_all.get(j.get('ready_id'))
        an = j.get('analysis') or {}
        pi = an.get('수익') or {}
        with st.container(border=True):
            c_img, c_main, c_act = st.columns([1, 3, 2])
            img = (row or {}).get('대표이미지') or j['목록 정보'].get('사진')
            if img:
                c_img.image(img)
            with c_main:
                st.markdown(f"**{ui.e((row or {}).get('쿠팡상품명') or j['목록 정보'].get('상품명') or '(수집 중)')}** · {ui.e(j['키워드'])}",
                            unsafe_allow_html=True)
                st.markdown(ui.pipeline([j['steps'][k]['상태'] for k, _ in ap.STEPS]), unsafe_allow_html=True)
                why = [f"{n}: {j['steps'][k].get('메모', '')}" for k, n in ap.STEPS if j['steps'][k]['상태'] in (ap.NEED, ap.BLOCK, ap.ERR) and k != 'upload']
                for w in why[:3]:
                    st.caption('⚠️ ' + w)
            with c_act:
                if row and j['steps']['upload']['상태'] == ap.NEED:
                    nm = st.text_input('쿠팡 상품명', row.get('쿠팡상품명') or '', key=f'b_nm_{jid}')
                    sp = st.number_input('판매가 (원)', min_value=0, step=100, value=int(row.get('판매가') or pi.get('판매가') or 0), key=f'b_sp_{jid}')
                    if sp and pi.get('상품 원가(관부가세 포함)'):
                        rr = pf.from_settings(sp, pi['상품 원가(관부가세 포함)'], S)
                        st.markdown(f"순이익 **{rr['순이익']:,}원** · 마진 **{rr['이익률(%)']}%**")
                    issues = _issues(j, row, nm, sp)
                    if row.get('확인필요'):
                        st.caption('확인 필요: ' + str(row['확인필요'])[:120])
                    for x in issues:
                        st.caption('🔴 ' + x)
                    if st.button('✅ 승인 → 쿠팡 임시저장', key=f'b_ok_{jid}', type='primary', disabled=bool(issues)):
                        try:
                            res = _approve(j, dict(row, 쿠팡상품명=nm.strip(), 판매가=int(sp)))
                            if res['결과'] == '성공':
                                st.success('임시저장 완료 → WING에서 [승인 요청]')
                            elif res['결과'] == '테스트':
                                (st.error if res['오류'] else st.success)('🧪 테스트 ' + ('실패: ' + res['오류'] if res['오류'] else '통과 (실제 전송 안 함)'))
                            else:
                                st.error(res.get('오류', '실패'))
                            ap.save(JOBS_DB, jobs)
                        except (cp.CoupangAPIError, quota.QuotaExceeded, PermissionError, ValueError, KeyError) as e:
                            st.error(f'등록 실패: {e}')
                    if issues and any('API 미연결' in x for x in issues):
                        if st.button('🔌 쿠팡 연결하기', key=f'b_cn_{jid}'):
                            st.session_state['open_service'] = 'coupang'
                            go('🔌 자동 연결 센터', '🔌 자동 연결 센터')
                elif j['steps']['detail']['상태'] == ap.NEED:
                    st.caption('🎨 위쪽에서 상세페이지 컨셉을 확정하면 바로 만들어요.')
                elif j['steps']['detail']['상태'] == ap.ERR:
                    st.caption('AI 오류가 났어요 (자동으로 다시 하지 않아요 — 비용 보호).')
                    if st.button('🔁 상세페이지 다시 만들기', key=f'b_retry_{jid}', type='primary'):
                        ap.set_step(j, 'detail', ap.TODO, '')
                        if j['steps']['collect']['상태'] == ap.ERR:
                            j['steps']['collect'].pop('요청함', None)
                        ap.advance(j, autopilot_ctx(S, prices))
                        ap.save(JOBS_DB, jobs)
                        st.rerun()
                elif j['steps']['detail']['상태'] == ap.BLOCK:
                    st.caption('AI 글쓰기가 연결되지 않았어요.')
                    if st.button('🔌 AI(Gemini) 연결하기', key=f'b_ai_{jid}'):
                        st.session_state['open_service'] = (S.get('ai_provider') or 'gemini')
                        go('🔌 자동 연결 센터', '🔌 자동 연결 센터')
                elif j['steps']['margin']['상태'] == ap.NEED and not pi.get('판매가'):
                    sp0 = st.number_input('판매가 (원)', min_value=0, step=100, value=0, key=f'b_sp0_{jid}')
                    if st.button('판매가 저장', key=f'b_sps_{jid}', disabled=not sp0):
                        j['판매가_확정'] = int(sp0)
                        j['steps']['analyze']['상태'] = ap.TODO
                        ap.save(JOBS_DB, jobs)
                        st.rerun()
                if (row or {}).get('상세HTML') or j.get('html'):
                    with st.expander('📄 상세페이지 미리보기'):
                        try:
                            import streamlit.components.v1 as components
                            components.html((row or {}).get('상세HTML') or j.get('html') or '', height=520, scrolling=True)
                        except ImportError:
                            st.caption('미리보기는 [자세히 보기]에서 볼 수 있어요.')
                if st.button('자세히 보기 · AI 채팅 수정', key=f'b_det_{jid}'):
                    st.session_state['job_id'] = jid
                    go('⚡ 상품 자동화 작업실', '⚡ 상품 자동화 작업실')

    # ② 자동 진행 중
    st.markdown(ui.section('⚡ 자동 진행 중', '사장님이 할 일 없음 — 화면을 열어 두면 다음 단계로 넘어가요.'), unsafe_allow_html=True)
    if not groups['running']:
        st.caption('진행 중인 상품이 없어요.')
    for j in groups['running']:
        with st.container(border=True):
            r1, r2 = st.columns([2, 3])
            r1.markdown(f"**{ui.e(j['목록 정보'].get('상품명') or '(수집 중)')}**<br><span style='color:#64748b;font-size:12px'>{ui.e(j['키워드'])} · {ui.e(j['만든 시각'])}</span>",
                        unsafe_allow_html=True)
            r2.markdown(ui.pipeline([j['steps'][k]['상태'] for k, _ in ap.STEPS]), unsafe_allow_html=True)
    if any(j['steps']['collect']['상태'] == ap.WAIT for j in groups['running']):
        import sys as _sys, time as _time
        if _sys.platform == 'darwin' and st.session_state.get('board_auto', True):
            _time.sleep(4)
            st.rerun()

    # ③ 📝 내 찾기 목록 (오늘의 상품을 내가 정한 목록으로) → 차이나꾹
    my_list_section(S, prices, started, bulk)

    # ④ 시작할 상품 — 🙋 하나씩 / 📦 대량
    qrows = [q for q in order_queue.load(QUEUE_DB) if q['상품 주소'] not in started]

    def _qrow(q):
        return {'키워드': (q.get('검색어') or q['상품명'][:20]).strip(), '주소': q['상품 주소'], '원본': '', '상품명': q['상품명'],
                '1688가(¥)': q.get('단가(위안)') or None, '사진': q.get('사진') or '', '출처': '차이나꾹 신청 대기열'}

    if not bulk:
        st.markdown(ui.section('🏆 시작할 상품 고르기 — [⚡ 시작] 한 번이면 확인 대기까지 자동',
                               '오늘의 추천 또는 쿠팡에서 찾아 차이나꾹 대기열에 담은 상품이에요.'), unsafe_allow_html=True)
        if not picks and not qrows:
            st.caption('추천 상품이 아직 없어요.')
            if st.button('🤖 오늘의 상품 찾기 (공급가·시세 자동 확인)'):
                names_b = [x['키워드'] for x in (rc.load_today(TODAY_DB) or {}).get('keywords') or []]
                if not names_b:
                    run_discovery(S, prices, [c for c in (S.get('today_cats') or []) if c in src.PRESETS] or ['요가복'])
                    names_b = [x['키워드'] for x in (rc.load_today(TODAY_DB) or {}).get('keywords') or []]
                if not open_bg(check_urls(names_b, S, prices)):
                    st.warning('자동 확인은 맥의 크롬(쇼핑몰 도우미 확장)에서만 돼요. 또는 차이나꾹 상품 주소로 직접 시작하세요.')
        for i in range(0, len(picks), 3):
            cols = st.columns(3)
            for col, r in zip(cols, picks[i:i + 3]):
                with col:
                    with st.container(border=True):
                        if r.get('사진'):
                            st.image(r['사진'])
                        st.markdown(ui.product_card(r), unsafe_allow_html=True)
                        if st.button('⚡ 시작', key='b_go_' + r['주소'], type='primary'):
                            start_autopilot([r], S, prices)
                            st.rerun()
        for q in qrows[:10]:
            with st.container(border=True):
                q1, q2 = st.columns([4, 1])
                q1.markdown(f"🛒 **{ui.e(q['상품명'][:60])}** · {ui.e(q.get('옵션') or '')} · {q['수량']}개 "
                            f"<span style='color:#64748b;font-size:12px'>(차이나꾹 대기열 · {ui.e(q['상태'])})</span>", unsafe_allow_html=True)
                if q2.button('⚡ 시작', key='b_qgo_' + q['ID'], type='primary'):
                    start_autopilot([_qrow(q)], S, prices)
                    st.rerun()
        with st.expander('➕ 차이나꾹 상품 주소로 직접 시작'):
            u1, u2 = st.columns([3, 2])
            nu = u1.text_input('차이나꾹(1688상품관) 상품 주소', key='b_url')
            nk = u2.text_input('판매 키워드', key='b_kw')
            if st.button('⚡ 이 상품 시작', disabled=not (nu.strip().startswith('http') and nk.strip())):
                start_autopilot([{'키워드': nk.strip(), '주소': nu.strip().split('#')[0], '원본': '', '상품명': '(수집 중)'}], S, prices)
                st.rerun()
    else:
        st.markdown(ui.section('📦 대량 시작 — 체크한 상품을 같은 컨셉으로 한꺼번에',
                               '수집 → 분석 → 마진 → 상세페이지 → 쿠팡 등록정보까지 자동으로 채운 뒤 "확인 대기"에 올라와요. 등록은 승인한 것만.'),
                    unsafe_allow_html=True)
        all_picks = [r for r in rows_t if r['분류'] in ('🟢 우선 검토', '🟡 추가 검토') and r['주소'] not in started][:30]
        my_rows = [r for r in (my_list_rows(S, prices)[0] if S.get('my_list') else []) if r['주소'] not in started][:30]
        cand = ([dict(_qrow(q), 선택=True) for q in qrows] + [dict(r, 선택=False, 출처='내 찾기 목록') for r in my_rows]
                + [dict(r, 선택=False, 출처='오늘의 추천') for r in all_picks if r['주소'] not in {m['주소'] for m in my_rows}])
        if not cand:
            st.caption('대량으로 시작할 상품이 없어요. 쿠팡 상품 화면의 [🔎 차이나꾹에서 찾기] → 차이나꾹 상품의 [➕ 대량 신청 대기열에 담기]로 모으거나, '
                       '🙋 하나씩 화면에서 [🤖 오늘의 상품 찾기]를 눌러 주세요.')
        else:
            view_c = pd.DataFrame([{'선택': c['선택'], '출처': c['출처'], '상품명': str(c.get('상품명') or '')[:50], '키워드': c['키워드'],
                                    '1개당 순이익': c.get('1개당 순이익'), '마진율(%)': c.get('마진율(%)')} for c in cand])
            ed_c = st.data_editor(view_c, hide_index=True, width='stretch', key='b_bulk_pick',
                                  disabled=['출처', '상품명', '1개당 순이익', '마진율(%)'])
            ed_rows = pd.DataFrame(ed_c).to_dict('records')
            sel = [dict(c, 키워드=str(e.get('키워드') or c['키워드']).strip()) for c, e in zip(cand, ed_rows) if e.get('선택')]
            if not ok_c:
                st.warning('🎨 먼저 위에서 상세페이지 컨셉을 확정해 주세요. 시작은 되지만 상세페이지는 확정 후에 만들어요.')
            if st.button(f'📦 선택한 {len(sel)}개 한꺼번에 시작', type='primary', disabled=not sel, key='b_bulk_go'):
                start_autopilot(sel, S, prices, limit=30, advance_n=2)
                st.success(f'{min(len(sel), 30)}개를 시작했어요. 이 화면을 열어 두면 차례로 진행돼요 (한 번에 3개씩 — AI·API 아끼기).')
                st.rerun()

    # ④ 완료
    if groups['done']:
        st.markdown(ui.section('✅ 쿠팡 등록 완료', '노출·판매 성과는 📊 실제 운영 현황에서'), unsafe_allow_html=True)
        st.dataframe(pd.DataFrame([{'상품': j['목록 정보'].get('상품명'), '쿠팡 상품ID': j.get('쿠팡 상품ID'), '등록 상태': j['steps']['status']['상태'],
                                    '내용': j['steps']['status'].get('메모', '')} for j in groups['done']]), hide_index=True, width='stretch')


# ═══════════════════════════════════════════════ 🇨🇳 차이나꾹 통합 관리실
# 1688 검색 → 수집 → 원가·마진 → 주문서·신청서 → 결제·배송·통관 → 로켓그로스 입고 → 쿠팡 판매를 한 화면에서.
# 차이나꾹은 공개 주문 API가 없어 '실제로 되는 방식'(확장이 내 크롬 화면에서 읽기·칸 채우기 / 사장님 입력 / 공식 API)을 칸마다 표시.
elif page == '🇨🇳 차이나꾹 통합 관리실':
    import cg_hub
    from datetime import datetime
    S = src.load_settings(SETTINGS)
    prices = rc.load_prices(PRICES_DB)
    jobs = ap.load(JOBS_DB)
    queue_h = order_queue.load(QUEUE_DB)
    ledger_h = orders_cg.load(ORDERS_DB)
    rg_h = rg.load(RG_DB)
    rows_h = cg_hub.unified(jobs, queue_h, ledger_h, rg_h)
    st.markdown(ui.header('🇨🇳 차이나꾹 통합 관리실',
                          '1688 상품 검색부터 구매대행 · 배송 · 통관 · 로켓그로스 입고 · 쿠팡 판매까지 한 화면에서. '
                          '차이나꾹 홈페이지는 신청 버튼·결제할 때만 열려요.'), unsafe_allow_html=True)
    if S.get('run_mode') != 'live':
        st.caption('🧪 테스트 모드 — 쿠팡 등록은 검사만 해요. 차이나꾹 신청·결제는 어떤 모드에서도 자동으로 하지 않아요 (사장님이 직접).')
    cnt = {n: sum(1 for r in rows_h if r['단계'] == n) for n in cg_hub.STAGES}
    st.markdown(ui.kpis([('상품 전체', f'{len(rows_h)}개', '', ''),
                         ('주문서 준비', f"{cnt['주문서 준비']}개", '', 'accent' if cnt['주문서 준비'] else ''),
                         ('결제·배송·통관 중', f"{sum(cnt[k] for k in ('신청(사장님)', '결제(사장님)', '중국 배송', '통관', '국내 배송'))}개", '', ''),
                         ('로켓그로스 입고·판매', f"{cnt['로켓그로스 입고'] + cnt['판매 중']}개", '', '')]), unsafe_allow_html=True)
    t_find, t_cost, t_order, t_ship, t_rg, t_state = st.tabs(['🔎 상품 찾기·수집', '💰 원가·마진', '📝 주문서·신청서',
                                                               '🚚 주문·배송·통관', '📦 로켓그로스 입고', '🔌 연결 상태·점검'])

    with t_find:
        st.markdown(ui.section('1688 상품 검색·수집', '검색어 또는 차이나꾹(1688상품관) 상품 주소를 넣으세요. 맥 크롬의 "쇼핑몰 도우미"가 화면에서 읽어 와요 (공개 API 없음).'),
                    unsafe_allow_html=True)
        f1, f2 = st.columns([3, 2])
        q_in = f1.text_input('검색어 또는 상품 주소', key='hub_q', placeholder='예) 캠핑 의자  또는  https://domeggook.com/...')
        kw_in = f2.text_input('판매 키워드 (상품 주소일 때)', key='hub_kw')
        is_url = (q_in or '').strip().startswith('http')
        b1, b2 = st.columns(2)
        if b1.button('🔎 차이나꾹에서 검색' if not is_url else '📥 이 상품 정보 수집', type='primary', disabled=not (q_in or '').strip(), key='hub_go'):
            if is_url:
                u0 = q_in.strip().split('#')[0]
                ok_o = open_bg([u0 + '#sd-collect'], by_user=True)
                (st.success if ok_o else st.warning)('상품 화면을 뒤에서 열어 이름·옵션·가격·이미지를 읽고 있어요. 잠시 후 아래 [🔄 새로고침].' if ok_o
                                                     else '수집은 맥의 크롬(쇼핑몰 도우미 확장)에서만 돼요.')
            elif not S.get('chinaggook_search_url'):
                st.warning('차이나꾹 검색 주소가 없어요. 🔌 자동 연결 센터 → 차이나꾹에서 등록하세요.')
            else:
                ok_o = open_bg([cg.search_url(S['chinaggook_search_url'], q_in.strip())], by_user=True)
                (st.success if ok_o else st.warning)('차이나꾹 검색을 뒤에서 열어 결과를 읽고 있어요. 잠시 후 [🔄 새로고침].' if ok_o
                                                     else '검색은 맥의 크롬(쇼핑몰 도우미 확장)에서만 돼요.')
        if b2.button('⚡ 이 상품 전체 워크플로 시작 (수집→분석→상세→등록정보→주문서 준비)', disabled=not (is_url and (kw_in or '').strip()), key='hub_flow'):
            u0 = q_in.strip().split('#')[0]
            start_autopilot([{'키워드': kw_in.strip(), '주소': u0, '원본': '', '상품명': '(수집 중)'}], S, prices)
            order_queue.add(QUEUE_DB, {'상품명': kw_in.strip(), '상품 주소': u0, '수량': 1, '검색어': kw_in.strip()})
            st.success('시작했어요. 진행·승인은 🎯 자동화 보드, 주문서는 [📝 주문서·신청서] 탭에 준비돼요 (수량은 그 탭에서 고치세요).')
        st.button('🔄 새로고침', key='hub_refresh')
        sup_h = cg.load_supply(SUPPLY_DB)
        if (q_in or '').strip() and not is_url:
            rec = cg.supply_for(sup_h, q_in.strip())
            if rec and rec.get('items'):
                st.caption(f"검색 결과 {len(rec['items'])}개 · 🟢 실제 (차이나꾹 화면에서 읽음 {rec.get('date', '')})")
                for it in rec['items'][:12]:
                    with st.container(border=True):
                        c1, c2, c3 = st.columns([1, 4, 2])
                        if it.get('사진'):
                            c1.image(it['사진'])
                        c2.markdown(f"{ui.e(it['상품명'][:70])}<br><span style='font-size:12px;color:#64748b'>¥{it.get('가격') or it.get('cny') or '?'} · 최소수량 {ui.e(it.get('MOQ') or '미확인')}</span>",
                                    unsafe_allow_html=True)
                        c3.link_button('상품 보기 ↗', it['주소'])
                        if c3.button('➕ 주문서에 담기', key='hub_add_' + it['주소']):
                            r_q, new_q = order_queue.add(QUEUE_DB, {'상품명': it['상품명'], '상품 주소': it['주소'], '수량': it.get('MOQ') or 1,
                                                                    '단가(위안)': it.get('가격') or it.get('cny'), '검색어': q_in.strip(), '사진': it.get('사진')})
                            st.success('담았어요.' if new_q else '이미 담겨 있어요.')
            else:
                st.caption('아직 이 검색어의 결과가 없어요. [🔎 차이나꾹에서 검색]을 누르세요.')
        if is_url:
            info = collected.get(COLLECT_DB, q_in.strip())
            if info:
                st.caption('🟢 실제 수집 정보 (차이나꾹 상품 화면에서 읽음)')
                st.dataframe(pd.DataFrame([{'항목': k, '값': str(v)[:120]} for k, v in info.items() if not isinstance(v, (list, dict))]),
                             hide_index=True, width='stretch')
            else:
                st.caption('아직 수집 정보가 없어요. [📥 이 상품 정보 수집]을 누르세요.')

    with t_cost:
        st.markdown(ui.section('원가·마진 계산', '값마다 출처를 붙였어요: 🟢 실제 · ⚙️ 설정 가정 · 🧮 계산 · 🤖 AI 추정'), unsafe_allow_html=True)
        fx_h = st.session_state.get('cny_rate') or src.fetch_cny_krw()
        st.session_state['cny_rate'] = fx_h
        cc1, cc2 = st.columns(2)
        cc1.markdown(f"시장 환율: **{cg_hub.ai_or_real(f'¥1 = {fx_h[0]:,.2f}원 ({fx_h[1]})', 'real')}**" if fx_h else '시장 환율: 가져오기 실패')
        cc2.markdown(f"차이나꾹 적용 환율: **{cg_hub.ai_or_real(S['cg_rate'], 'assume')}** — 차이나꾹 화면 값으로 고쳐 두세요 (설정)")
        cny_h = st.number_input('1688 단가 (위안)', min_value=0.0, value=float(st.session_state.get('hub_cny', 30.0)), step=1.0, key='hub_cny_in')
        qty_h = st.number_input('수량', min_value=1, value=10, step=1, key='hub_qty')
        est_h = orders_cg.estimate(cny_h, int(qty_h), S)
        sell_h = st.number_input('쿠팡 판매가 (원) — 모르면 0', min_value=0, value=0, step=100, key='hub_sell')
        r_h = pf.from_settings(sell_h, est_h['개당 원가'], S) if sell_h else None
        st.dataframe(pd.DataFrame([
            {'항목': '상품가 (단가×수량×적용 환율)', '금액': est_h['상품가'], '출처': '🧮 계산 (⚙️ 설정 환율)'},
            {'항목': '대행 수수료', '금액': est_h['대행 수수료'], '출처': '⚙️ 설정 가정'},
            {'항목': '중국 내 배송', '금액': est_h['중국 내 배송'], '출처': '⚙️ 설정 가정'},
            {'항목': '국제배송', '금액': est_h['국제배송'], '출처': '⚙️ 설정 가정'},
            {'항목': '관세+수입부가세', '금액': est_h['관세+수입부가세'], '출처': '⚙️ 설정 가정 (관세율)'},
            {'항목': '예상 총비용', '금액': est_h['예상 총비용'], '출처': '🧮 계산 · 실제는 차이나꾹 견적서'},
            {'항목': '개당 원가', '금액': est_h['개당 원가'], '출처': '🧮 계산'}]), hide_index=True, width='stretch')
        if r_h:
            st.markdown(f"개당 순이익 **{r_h['순이익']:,}원** · 이익률 **{r_h['이익률(%)']}%** (🧮 계산 · 판매가는 사장님 입력)")
        else:
            st.caption('판매가를 넣으면 순이익·이익률이 계산돼요. 쿠팡 시세는 확장이 읽은 값만 🟢 실제로 표시해요.')

    with t_order:
        st.markdown(ui.section('주문서 · 신청서', '담아 둔 상품으로 ① 신청서 자동 작성(사장님이 [신청]) ② 일괄 주문서 엑셀을 만들어요. 결제는 차이나꾹에서 직접.'),
                    unsafe_allow_html=True)
        qc_h = order_queue.counts(queue_h)
        if queue_h:
            ed_q = st.data_editor(pd.DataFrame([{'ID': q['ID'], '상태': q['상태'], '상품명': q['상품명'][:50], '옵션': q.get('옵션', ''),
                                                 '수량': q['수량'], '단가(위안)': q.get('단가(위안)') or None} for q in queue_h]),
                                  hide_index=True, width='stretch', key='hub_qed', disabled=['ID', '상태', '상품명'])
            if st.button('💾 옵션·수량 저장', key='hub_qsave'):
                by_id = {r['ID']: r for r in pd.DataFrame(ed_q).to_dict('records')}
                for q in queue_h:
                    e = by_id.get(q['ID'])
                    if e:
                        q['옵션'] = str(e.get('옵션') or '')[:100]
                        q['수량'] = max(1, int(e.get('수량') or 1))
                        q['단가(위안)'] = e.get('단가(위안)') or q.get('단가(위안)')
                order_queue.save(QUEUE_DB, queue_h)
                st.success('저장했어요.')
        else:
            st.caption('담긴 상품이 없어요. [🔎 상품 찾기·수집]에서 [➕ 주문서에 담기], 또는 차이나꾹 상품 화면의 [➕ 대량 신청 대기열에 담기].')
        if not S.get('chinaggook_form_url'):
            st.warning('차이나꾹 신청서 화면 주소가 없어요 → 🔌 자동 연결 센터 → 차이나꾹에서 붙여 넣어 주세요 (주소창 복사).')
        o1, o2 = st.columns(2)
        if o1.button(f"🚀 신청서 자동 작성 시작 ({qc_h['대기'] + qc_h['진행 중']}건)", type='primary', disabled=not (qc_h['대기'] + qc_h['진행 중']), key='hub_qstart'):
            import subprocess, sys as _sys
            if _sys.platform == 'darwin':
                subprocess.Popen(['open', '-a', 'Google Chrome', 'https://domeggook.com/#sd-queue=start'])
                st.success('크롬에서 첫 신청서를 열어 칸을 채워요. 확인 후 [신청]을 누르면 다음 상품이 자동으로 열려요.')
            else:
                st.warning('신청서 자동 작성은 맥의 크롬(쇼핑몰 도우미 확장)에서만 돼요.')
        tpl = st.file_uploader('차이나꾹에서 받은 주문 엑셀 양식 (있으면) — 그 칸에 맞춰 채워요', type=['xlsx'], key='hub_tpl') if hasattr(st, 'file_uploader') else None
        sel_items = [q for q in queue_h if q['상태'] in ('대기', '진행 중')]
        if sel_items:
            try:
                xb, notes_x = cg_hub.order_xlsx(sel_items, tpl.getvalue() if tpl is not None else None)
                o2.download_button(f'📄 일괄 주문서 엑셀 ({len(sel_items)}건)', xb, file_name=f"주문서_{datetime.now():%Y%m%d_%H%M}.xlsx",
                                   mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', key='hub_xlsx')
                for n_ in notes_x:
                    st.caption('📄 ' + n_)
            except ValueError as e:
                st.warning(str(e))
        st.caption('차이나꾹의 공식 API·제휴 연동이나 엑셀 일괄 접수 양식은 공개된 자료로 확인하지 못했어요 → 자동 제출·결제는 "연동 대기".')

    with t_ship:
        st.markdown(ui.section('주문·배송·통관 한눈에', '상품 하나 = 한 줄. 단계와 다음 작업을 보여 줘요. 차이나꾹 주문 상태는 API가 없어 사장님이 차이나꾹 화면을 보고 바꿔 적어요.'),
                    unsafe_allow_html=True)
        if rows_h:
            st.dataframe(pd.DataFrame([{'단계': f"{r['단계번호'] + 1}. {r['단계']}", '상품명': (r['상품명'] or '')[:40], '다음 작업': r['다음 작업'],
                                        '발주 상태': (r['발주'] or {}).get('상태', ''), '마지막 확인': (r['발주'] or {}).get('마지막 확인', ''),
                                        '확인 방법': (r['발주'] or {}).get('확인 방법', '')} for r in rows_h]), hide_index=True, width='stretch')
        else:
            st.caption('아직 상품이 없어요.')
        up_key = creds_for('unipass')
        for o in [x for x in ledger_h if x['상태'] not in ('완료', '취소')][:30]:
            with st.expander(f"{o['상품명'][:40]} · {o['상태']} · 마지막 확인 {o['마지막 확인']}"):
                s1, s2 = st.columns(2)
                new_state = s1.selectbox('주문 상태 (차이나꾹 화면 기준)', orders_cg.STATES, index=orders_cg.STATES.index(o['상태']), key='hub_st_' + o['발주ID'])
                quote_v = s2.number_input('실제 견적 (원)', min_value=0, value=int(o.get('실제 견적(원)') or 0), step=1000, key='hub_qt_' + o['발주ID'])
                t1_, t2_, t3_ = st.columns(3)
                cn_no = t1_.text_input('중국 송장', o.get('중국 송장') or '', key='hub_cn_' + o['발주ID'])
                hbl = t2_.text_input('통관 번호 (House B/L)', o.get('HBL') or '', key='hub_hbl_' + o['발주ID'])
                kr_no = t3_.text_input('국내 송장', o.get('국내 송장') or '', key='hub_kr_' + o['발주ID'])
                if st.button('💾 저장', key='hub_osave_' + o['발주ID']):
                    orders_cg.update(ORDERS_DB, o['발주ID'], state=new_state, **{'실제 견적(원)': quote_v or None, '중국 송장': cn_no.strip(),
                                                                                 'HBL': hbl.strip(), '국내 송장': kr_no.strip()})
                    st.success('저장했어요.')
                if o.get('통관 상태'):
                    st.caption(f"통관: {o['통관 상태']} (관세청 UNI-PASS · {o.get('통관 확인', '')})")
                if st.button('🛃 통관 조회 (관세청)', key='hub_cs_' + o['발주ID'], disabled=not (o.get('HBL') and up_key)):
                    import unipass
                    out_u, res_u = unipass.query(up_key[0], o['HBL'])
                    conn.record(TESTS_DB, 'unipass', res_u)
                    if out_u and out_u['건수']:
                        orders_cg.update(ORDERS_DB, o['발주ID'], how='관세청 UNI-PASS 조회',
                                         **{'통관 상태': f"{out_u['통관진행'] or out_u['진행상태']}", '통관 확인': ap.now()})
                        st.success(f"통관: {out_u['통관진행'] or out_u['진행상태']} · {out_u['품명']}")
                    else:
                        st.warning((out_u or {}).get('안내') or res_u.get('해결 방법') or '조회 결과가 없어요.')
                if not up_key:
                    st.caption('🛃 통관 조회는 🔌 자동 연결 센터 → 관세청 UNI-PASS 키를 저장하면 켜져요 (무료).')
                if o['상태'] in ('한국 도착', '로켓그로스 발송') and not any(g['발주ID'] == o['발주ID'] for g in rg_h):
                    if st.button('📦 로켓그로스 입고 준비로 넘기기', key='hub_torg_' + o['발주ID']):
                        rg.from_order(RG_DB, o)
                        st.success('넘겼어요 → [📦 로켓그로스 입고] 탭')

    with t_rg:
        st.markdown(ui.section('로켓그로스 입고 · 재고', '입고 준비표는 프로그램이 만들고, 입고 신청은 쿠팡 WING에서 해요 (입고 신청 공개 API 미확인). 재고는 로켓그로스 Open API로 조회.'),
                    unsafe_allow_html=True)
        if rg_h:
            ed_rg = st.data_editor(pd.DataFrame([{'발주ID': g['발주ID'], '상품명': g['상품명'][:40], '단계': g['단계'], '입고 수량': g.get('예정 수량'),
                                                  '박스 수': g.get('박스 수') or 1, '쿠팡 옵션ID(vendorItemId)': g.get('SKU/옵션 ID') or '',
                                                  '입고 예정일': g.get('입고 예정일') or '', '입고 센터': g.get('물류센터') or ''} for g in rg_h]),
                                   hide_index=True, width='stretch', key='hub_rged', disabled=['발주ID', '상품명'])
            r1_, r2_ = st.columns(2)
            if r1_.button('💾 입고 정보 저장', key='hub_rgsave'):
                for e in pd.DataFrame(ed_rg).to_dict('records'):
                    rg.update(RG_DB, e['발주ID'], **{'예정 수량': e.get('입고 수량'), 'SKU/옵션 ID': str(e.get('쿠팡 옵션ID(vendorItemId)') or ''),
                                                     '물류센터': str(e.get('입고 센터') or ''), '단계': e.get('단계')})
                rows_rg = rg.load(RG_DB)
                for g in rows_rg:
                    e = next((x for x in pd.DataFrame(ed_rg).to_dict('records') if x['발주ID'] == g['발주ID']), {})
                    g['박스 수'], g['입고 예정일'] = e.get('박스 수'), str(e.get('입고 예정일') or '')
                rg.save(RG_DB, rows_rg)
                st.success('저장했어요.')
            sheet = [{'발주ID': g['발주ID'], '상품명': g['상품명'], '입고 수량': g.get('예정 수량'), '박스 수': g.get('박스 수') or 1,
                      '박스당 수량': round((g.get('예정 수량') or 0) / max(int(g.get('박스 수') or 1), 1)),
                      '쿠팡 옵션ID(vendorItemId)': g.get('SKU/옵션 ID') or '', '입고 예정일': g.get('입고 예정일') or '',
                      '입고 센터': g.get('물류센터') or ''} for g in rg_h if g['단계'] in ('입고 준비', '입고 신청')]
            if sheet:
                r2_.download_button(f'📄 입고 준비표 엑셀 ({len(sheet)}건)', cg_hub.rg_sheet_xlsx(sheet), file_name=f"로켓그로스_입고준비_{datetime.now():%Y%m%d}.xlsx",
                                    mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', key='hub_rgx')
        else:
            st.caption('입고할 상품이 없어요. [🚚 주문·배송·통관]에서 한국 도착한 주문을 넘기세요.')
        if st.button('🔄 로켓그로스 재고 불러오기 (공식 API)', key='hub_inv', disabled=not cp.credentials()):
            try:
                quota.use(USAGE_DB, 'coupang_api', 1, limits())
                inv, res_i = conn.rg_inventory(cp.credentials())
                conn.record(TESTS_DB, 'rocketgrowth', res_i)
                runlog.record(RUN_LOG, 'ops', 1 if res_i['결과'].startswith('✅') else 0, 0 if res_i['결과'].startswith('✅') else 1,
                              [res_i.get('해결 방법', '')], '로켓그로스 재고')
                if inv:
                    st.dataframe(pd.DataFrame(inv), hide_index=True, width='stretch')
                    st.caption(f"🟢 실제 (쿠팡 로켓그로스 API · {res_i['시각']})")
                else:
                    st.warning(res_i.get('해결 방법') or '재고가 없거나 조회 결과가 비었어요.')
            except quota.QuotaExceeded as e:
                st.warning(str(e))
        if not cp.credentials():
            st.caption('재고 연동은 🔌 자동 연결 센터 → 쿠팡 키를 저장하면 켜져요.')

    with t_state:
        st.markdown(ui.section('기능별 실제 연결 상태', '"화면만 있는 기능"과 "실제로 작동하는 기능"을 나눠서 보여 줘요. 연결 성공은 실제 응답을 받았을 때만 표시.'),
                    unsafe_allow_html=True)
        keys_ok = {sid: conn.keys_saved(sid) for sid in conn.SERVICES}
        if not gpt.provider_key('gemini'):
            keys_ok['gemini'] = False
        st.dataframe(pd.DataFrame(cg_hub.audit(runlog.load(RUN_LOG), conn.load(TESTS_DB), keys_ok)), hide_index=True, width='stretch')
        a1, a2 = st.columns(2)
        if a1.button('🔌 자동 연결 센터로', key='hub_toconn'):
            go('🔌 자동 연결 센터', '🔌 자동 연결 센터')
        if a2.button('🛃 관세청 UNI-PASS 연결하기', key='hub_unipass'):
            st.session_state['open_service'] = 'unipass'
            go('🔌 자동 연결 센터', '🔌 자동 연결 센터')


# ═══════════════════════════════════════════════ ✅ 쉬운 상품 등록 (v41)
# 차이나꾹 화면은 사장님이 보고 몇 칸만 적음 (크롬 확장 의존 없음) → 마진 → AI 상세페이지 → 쿠팡 임시저장. 위에서 아래로 한 줄.
elif page == '✅ 쉬운 상품 등록':
    S = src.load_settings(SETTINGS)
    prices = rc.load_prices(PRICES_DB)
    jobs = ap.load(JOBS_DB)
    mine = sorted([j for j in jobs.values() if j.get('쉬운 등록')], key=lambda j: j.get('만든 시각', ''), reverse=True)
    cur_id = st.session_state.get('easy_job')
    if cur_id not in jobs:
        cur_id = None

    def _step(n, title, state, hint=''):
        color = {'done': '#16a34a', 'now': '#f97316', 'wait': '#cbd5e1'}[state]
        st.markdown(f"<div style='display:flex;align-items:center;gap:10px;margin:22px 0 6px'>"
                    f"<div style='width:34px;height:34px;border-radius:50%;background:{color};color:#fff;font-weight:800;"
                    f"display:flex;align-items:center;justify-content:center;font-size:17px'>{'✓' if state == 'done' else n}</div>"
                    f"<div style='font-size:20px;font-weight:800'>{ui.e(title)}</div>"
                    f"<div style='color:#64748b;font-size:13px'>{ui.e(hint)}</div></div>", unsafe_allow_html=True)

    if S.get('run_mode') != 'live':
        st.caption('🧪 지금은 테스트 모드예요 — ④ 쿠팡 등록을 눌러도 실제로 보내지 않고 검사만 해요.')
    top1, top2 = st.columns([3, 1])
    if mine:
        labels = {j['id']: f"{(ap.facts(j, collected.get(COLLECT_DB, j['주소'])).get('상품명') or j['키워드'])[:30]} · {j.get('만든 시각', '')[:10]}" for j in mine}
        pick = top1.selectbox('작업 중인 상품', ['➕ 새 상품'] + [labels[j['id']] for j in mine],
                              index=(1 + [j['id'] for j in mine].index(cur_id)) if cur_id in labels else 0, key='easy_pick')
        cur_id = next((jid for jid, lb in labels.items() if lb == pick), None)
        st.session_state['easy_job'] = cur_id
    job = jobs.get(cur_id) if cur_id else None
    col = collected.get(COLLECT_DB, job['주소']) if job else None

    # ① 상품 정보 ─────────────────────────────────────────────
    _step(1, '상품 정보', 'done' if job else 'now', '차이나꾹 화면을 보고 적어 주세요 (1분)')
    with st.container(border=True):
        a1, a2 = st.columns(2)
        e_url = a1.text_input('차이나꾹 상품 링크', job['주소'] if job else '', key='e_url', placeholder='https://domeggook.com/…')
        e_kw = a2.text_input('쿠팡에서 팔 이름 (검색 키워드)', job['키워드'] if job else '', key='e_kw', placeholder='예) 여성 요가복 세트')
        b1, b2, b3 = st.columns(3)
        e_title = b1.text_input('차이나꾹 상품명', (col or {}).get('title') or '', key='e_title')
        e_cny = b2.number_input('가격 (위안 ¥)', min_value=0.0, step=0.5, value=float((col or {}).get('cny') or 0), key='e_cny')
        e_moq = b3.number_input('최소 주문 수량', min_value=1, step=1, value=int((col or {}).get('moq') or 1), key='e_moq')
        ex0 = (job or {}).get('추가 정보') or {}
        o0 = (col or {}).get('options') or {}
        c1_, c2_ = st.columns(2)
        e_col = c1_.text_input('색상 (쉼표로)', ', '.join(o0.get('색상') or o0.get('옵션') or []), key='e_col', placeholder='예) 블랙, 그레이, 라벤더')
        e_siz = c2_.text_input('사이즈 (쉼표로)', ', '.join(o0.get('사이즈') or []), key='e_siz', placeholder='예) S, M, L')
        d1_, d2_ = st.columns(2)
        e_mat = d1_.text_input('소재', ex0.get('material', ''), key='e_mat', placeholder='예) 나일론 75% 스판 25%')
        e_feat = d2_.text_input('특징 (쉼표로 · 상세페이지 포인트)', ex0.get('features', ''), key='e_feat', placeholder='예) 하이웨스트, 쫀쫀한 밴딩')
        e_size = st.text_area('사이즈표 (첫 줄 = 항목, 쉼표로)', ex0.get('size_table', ''), height=90, key='e_size',
                              placeholder='사이즈,허리,엉덩이,총장\nS,60,84,88\nM,64,88,90')
        e_img = st.text_area('사진 주소 — 첫 줄 = 메인 사진, 나머지 = 상세 사진 (차이나꾹 사진 위 오른쪽 클릭 → "이미지 주소 복사" · 3장 이상)',
                             '\n'.join((col or {}).get('images') or []), height=80, key='e_img')
        ok1 = (e_url or '').strip().startswith('http') and (e_kw or '').strip() and (e_title or '').strip() and e_cny > 0
        if st.button('💾 저장하고 다음 (마진 계산)' if not job else '💾 상품 정보 고치기', type='primary', disabled=not ok1, key='e_save1'):
            u = e_url.strip().split('#')[0]
            imgs = [x.strip() for x in (e_img or '').splitlines() if x.strip().startswith('http')]
            cols_ = [x.strip() for x in (e_col or '').split(',') if x.strip()]
            sizes_ = [x.strip() for x in (e_siz or '').split(',') if x.strip()]
            opts_ = {k: v for k, v in (('색상', cols_), ('사이즈', sizes_)) if v}
            collected.remember(COLLECT_DB, u, {'title': e_title.strip(), 'cny': float(e_cny), 'moq': int(e_moq), 'images': imgs,
                                               'options': opts_}, source='사장님 입력')
            if not job or job['주소'] != u:
                jid = ap.create(JOBS_DB, {'키워드': e_kw.strip(), '주소': u, '원본': '', '상품명': e_title.strip(), '1688가(¥)': float(e_cny),
                                          '사진': imgs[0] if imgs else ''})
                jobs = ap.load(JOBS_DB)
                job = jobs[jid]
                job['쉬운 등록'] = True
            else:
                job.pop('상세 검수', None)   # 정보가 바뀌면 상세페이지를 다시 검수
                job['키워드'] = e_kw.strip()
                for k in ('collect', 'analyze', 'margin', 'coupang'):   # 정보가 바뀌면 뒤 단계를 다시 계산 (AI 상세페이지는 그대로)
                    ap.set_step(job, k, ap.TODO, '')
            import shop2.core as s2c
            job['추가 정보'] = {'material': (e_mat or '').strip(), 'features': (e_feat or '').strip(), 'size_table': (e_size or '').strip(),
                              'category': s2c.classify(e_title or '', e_kw or '')[0]}
            ap.save(JOBS_DB, jobs)
            st.session_state['easy_job'] = job['id']
            st.rerun()
        st.caption('1688·차이나꾹 정보는 자동으로 수집되지 않아요 — 여기 적은 값만 쓰고, 없는 건 만들어내지 않고 ③에서 "누락"으로 알려 줘요.')

    if not job:
        st.stop()

    ctx_e = autopilot_ctx(S, prices)
    # ② 마진 ─────────────────────────────────────────────────
    ap.advance(job, dict(ctx_e, gpt=lambda *a: None, concept_ok=False)) if job['steps']['margin']['상태'] != ap.DONE and not job.get('판매가_확정') else None
    pi = profit_info(job, collected.get(COLLECT_DB, job['주소']), S, prices)
    _step(2, '마진 · 판매가', 'done' if job.get('판매가_확정') else 'now', '판매가를 정하면 순이익이 바로 나와요')
    with st.container(border=True):
        if not pi.get('상품 원가(관부가세 포함)'):
            st.warning('① 에 가격(위안)을 적어 주세요.')
        else:
            sug = int(pi.get('목표이익 판매가') or 0)
            c1, c2, c3 = st.columns(3)
            c1.metric('개당 원가 (관부가세 포함)', f"{int(pi['상품 원가(관부가세 포함)']):,}원")
            c2.metric('손익분기 판매가', f"{int(pi.get('손익분기 판매가') or 0):,}원")
            c3.metric(f"추천 판매가 (개당 {int(S['target_profit']):,}원 남김)", f"{sug:,}원")
            sell_e = st.number_input('쿠팡 판매가 (원)', min_value=0, step=100, value=int(job.get('판매가_확정') or sug or 0), key='e_sell')
            if sell_e:
                r_e = pf.from_settings(int(sell_e), pi['상품 원가(관부가세 포함)'], S)
                good = r_e['순이익'] > 0
                st.markdown(f"<div style='font-size:22px;font-weight:800;color:{'#16a34a' if good else '#dc2626'}'>"
                            f"개당 순이익 {r_e['순이익']:,}원 · 이익률 {r_e['이익률(%)']}%</div>"
                            "<div style='color:#64748b;font-size:12px'>수수료·국제배송·물류·반품·광고비는 ⚙️ 설정값(가정)으로 계산 · 실제 금액은 차이나꾹 견적서</div>",
                            unsafe_allow_html=True)
            if st.button('💾 이 판매가로 정하고 다음 (상세페이지)', type='primary', disabled=not sell_e, key='e_save2'):
                job['판매가_확정'] = int(sell_e)
                for k in ('analyze', 'margin', 'coupang'):
                    ap.set_step(job, k, ap.TODO, '')
                ap.save(JOBS_DB, jobs)
                st.rerun()

    if not job.get('판매가_확정'):
        st.stop()

    # ③ 상세페이지 자동 제작 (무료 · AI 없음) → 크롬 자동 검수 → 자동 수정 → 통과만 완성
    qa = job.get('상세 검수') or {}
    det_ok = qa.get('상태') == '완성'
    _step(3, '상세페이지 자동 제작', 'done' if det_ok else 'now', '버튼 한 번: 사진 중심 레이아웃 → 자동 검수 → 통과하면 완성')
    with st.container(border=True):
        if st.button('🛠 자동 제작' if not qa else '🛠 다시 제작', type='primary', key='e_build'):
            import shop2.core as s2c
            from shop2 import detail as sd
            col3 = collected.get(COLLECT_DB, job['주소']) or {}
            ex3 = dict(job.get('추가 정보') or {}, keyword=job['키워드'], options=ap.option_text(col3.get('options')))
            imgs3 = col3.get('images') or []
            p3 = dp.plan_to_product({'쿠팡상품명': ''}, imgs3, ex3)
            p3['coupang_name'] = s2c.make_name(p3)
            with st.spinner('제작하고 크롬으로 검수하는 중… (10~30초)'):
                r3 = sd.produce(p3, sd.notice_default())
            job['plan'] = {'쿠팡상품명': p3['coupang_name'], '검색키워드': s2c.make_tags(p3), '핵심특징': sd.features_of(p3), '컨셉': '자동 템플릿',
                           '타깃': '', '헤드카피': '', '서브카피': '', '특징설명': [], '사용추천': [], '확인필요': r3['missing']}
            job['상세 검수'] = {k: r3[k] for k in ('html', 'status', 'missing', 'recommend', 'issues', 'warnings', 'attempts', 'log')}
            job['상세 검수']['상태'] = r3['status']
            if r3['dropped']:
                collected.remember(COLLECT_DB, job['주소'], dict(col3, images=[u for u in imgs3 if u not in r3['dropped']]), source='사장님 입력')
            ap.set_step(job, 'detail', ap.DONE if r3['status'] == '완성' else ap.NEED, f"상세페이지 {r3['status']}")
            ap.set_step(job, 'coupang', ap.TODO, '')
            runlog.record(RUN_LOG, 'detail', 1 if r3['status'] == '완성' else 0, 0 if r3['status'] == '완성' else 1,
                          r3['missing'] + r3['issues'], f"상세페이지 자동 제작: {r3['status']}")
            ap.save(JOBS_DB, jobs)
            st.rerun()
        if qa:
            color3 = {'완성': '#16a34a', '정보 부족': '#dc2626', '검수 실패': '#dc2626'}.get(qa['상태'], '#f97316')
            st.markdown(f"<div style='font-size:20px;font-weight:800;color:{color3}'>상태: {ui.e(qa['상태'])}</div>", unsafe_allow_html=True)
            if qa['상태'] == '완성':
                st.success('검수를 통과했어요 (글자 잘림·비율·빈 영역·글씨 크기 확인). 쿠팡 등록에 쓸 수 있어요.')
            if qa.get('missing'):
                st.error('채워야 완성돼요 (만들어내지 않아요): ' + ' · '.join(qa['missing']) + ' → ① 에서 적고 다시 제작')
            if qa['상태'] == '검수 불가':
                st.warning('자동 검수에 Google Chrome이 필요해요 (무료). 크롬을 설치하면 검수까지 자동으로 돼요.')
            if qa.get('issues'):
                st.warning('자동 수정으로도 남은 문제: ' + ', '.join(qa['issues']))
            with st.expander(f"검수 기록 (시도 {qa.get('attempts')}번)"):
                st.code('\n'.join(qa.get('log') or []))
            st.markdown(f"**쿠팡 상품명:** {ui.e((job.get('plan') or {}).get('쿠팡상품명', ''))}")
            with st.expander('📄 상세페이지 미리보기', expanded=True):
                try:
                    import streamlit.components.v1 as components
                    components.html(qa.get('html') or '', height=640, scrolling=True)
                except ImportError:
                    st.caption('미리보기를 열 수 없어요.')

    if not det_ok:
        st.stop()
    det = ap.DONE

    # ④ 쿠팡 등록 ────────────────────────────────────────────
    if job['steps']['coupang']['상태'] != ap.DONE:
        ap.advance(job, ctx_e)
        ap.save(JOBS_DB, jobs)
    up = job['steps']['upload']['상태']
    _step(4, '쿠팡 등록', 'done' if up == ap.DONE else 'now', '[승인]을 누르면 쿠팡 WING에 임시저장 (판매 시작은 WING에서 직접)')
    with st.container(border=True):
        ready_e = {r['id']: r for r in (core.load_rows(READY_DB) if READY_DB.exists() else [])}.get(job.get('ready_id'))
        if up == ap.DONE:
            st.success(f"✅ 쿠팡에 임시저장했어요 · 상품ID {job.get('쿠팡 상품ID', '')} → WING에서 확인 후 판매 요청")
        elif not ready_e:
            st.info('등록 정보를 만드는 중이에요… 잠시 후 새로고침.')
            st.button('🔄 새로고침', key='e_ref4')
        else:
            iss_e = ap.ready_issues(ready_e, S)
            if not cp.credentials():
                iss_e.append('쿠팡 키 미연결')
            if not (job.get('category') or {}).get('code'):
                iss_e.append('카테고리 미확인 (쿠팡 연결 후 자동)')
            if iss_e:
                st.warning('먼저 해결할 것: ' + ' · '.join(iss_e))
                if not cp.credentials() and st.button('🔌 쿠팡 연결하러 가기', key='e_cp'):
                    st.session_state['open_service'] = 'coupang'
                    go('🔌 연결 설정', '🔌 자동 연결 센터')
            else:
                st.markdown(f"**{ui.e(ready_e.get('쿠팡상품명', ''))}** · 판매가 **{int(ready_e.get('판매가') or 0):,}원** · "
                            f"카테고리 {ui.e((job.get('category') or {}).get('name', ''))}")
            agree = st.checkbox('상품명·판매가·사진·상세페이지를 확인했고, 차이나꾹 사진을 판매에 써도 되는지 확인했어요', key='e_agree')
            if st.button('✅ 승인 → 쿠팡 임시저장', type='primary', disabled=bool(iss_e) or not agree, key='e_up'):
                try:
                    res_e = upload_job(job, S)
                    if res_e['결과'] == '성공':
                        job['쿠팡 상품ID'] = res_e.get('쿠팡 상품ID')
                        ap.set_step(job, 'upload', ap.DONE, f"임시저장 · 상품ID {res_e.get('쿠팡 상품ID')}")
                        st.success('쿠팡에 임시저장했어요!')
                    elif res_e['결과'] == '테스트':
                        (st.success if not res_e.get('오류') else st.warning)(
                            '🧪 테스트 모드 검사 ' + ('통과 — 실제로 올리려면 🔌 연결 설정 → API 연결에서 실제 실행으로 바꾸세요.' if not res_e.get('오류') else '문제: ' + res_e['오류']))
                    else:
                        st.error('쿠팡 오류: ' + str(res_e.get('오류', ''))[:300])
                except (cp.CoupangAPIError, quota.QuotaExceeded, PermissionError, ValueError, KeyError) as e:
                    st.error(str(e))
                ap.save(JOBS_DB, jobs)

    # ⑤ 주문 장부 ─────────────────────────────────────────────
    _step(5, '차이나꾹 주문 (선택)', 'wait', '주문할 때 장부에 적어 두면 배송·입고까지 따라가요')
    with st.container(border=True):
        q_e = st.number_input('주문 수량', min_value=1, step=1, value=int((col or {}).get('moq') or 10), key='e_qty')
        if st.button('📒 주문 장부에 추가', key='e_order'):
            try:
                orders_cg.add(ORDERS_DB, {'상품명': (col or {}).get('title') or job['키워드'], '상품 주소': job['주소'], '수량': int(q_e),
                                          '단가(위안)': (col or {}).get('cny'), '옵션': ', '.join(sum(((col or {}).get('options') or {}).values(), [])),
                                          '작업ID': job['id']}, S)
            except ValueError as e:
                st.warning(str(e))
                st.stop()
            st.success('장부에 적었어요 → 📒 주문·입고에서 결제·배송 상태를 관리해요. 신청·결제는 차이나꾹에서 직접 하세요.')
