"""1688 반자동 가져오기 + 수입 원가·마진 계산.
프로그램이 1688에 직접 접속하지 않는다. 사용자가 자기 브라우저에서 연 페이지를
'1688 가져오기' 북마크 버튼으로 복사해 붙여 넣은 내용만 해석한다."""
import json
import math
import re

# 크롬 북마크의 URL 칸에 넣는 코드. 현재 보고 있는 페이지의 제목·대표이미지·이미지 주소·화면 글자를 클립보드로 복사.
_BM_JS = r"""(()=>{const q=s=>document.querySelector(s);
const m=n=>(q('meta[property="'+n+'"]')||{}).content||'';
const src=i=>i?(i.currentSrc||i.src||i.getAttribute('data-src')||i.getAttribute('data-lazy-src')||i.getAttribute('data-img-src')||''):'';
const imgs=[...new Set([...document.querySelectorAll('img')].map(src).filter(u=>/alicdn\.com/.test(u)))].slice(0,60);
const offers=[];const seen={};
document.querySelectorAll('a[href]').forEach(a=>{const mm=a.href.match(/offer\/(\d{6,})\.html|offerId=(\d{6,})|\/vp\/products\/(\d+)/);if(!mm)return;
const id=mm[1]||mm[2]||mm[3];const site=mm[3]?'coupang':'1688';if(seen[id])return;let el=a,t='';
for(let i=0;i<8&&el;i++){t=el.innerText||'';if(/[¥￥₩]|\d원/.test(t)&&t.length>6)break;el=el.parentElement;}
if(!el||!/[¥￥₩]|\d원/.test(t))return;seen[id]=1;
const alts=[...el.querySelectorAll('img')].map(i=>i.alt||'').join(' ');
offers.push({id:id,site:site,url:a.href,text:t.slice(0,600),alts:alts.slice(0,200),img:src(el.querySelector('img'))});});
const d={source:'bookmarklet',url:location.href,title:m('og:title')||document.title,image:m('og:image'),
images:imgs,offers:offers.slice(0,100),text:document.body.innerText.slice(0,30000)};
const s=JSON.stringify(d);
navigator.clipboard.writeText(s).then(()=>alert('복사 완료! (상품 '+offers.length+'개) 쇼핑몰 프로그램에 붙여 넣으세요.'),
()=>prompt('자동 복사가 막혔어요. 아래 내용을 Command+C로 복사하세요.',s))})();"""

# 크롬 북마크의 URL 칸에 넣는 코드 (한 줄). 상품 상세 페이지와 검색 결과 페이지 모두에서 동작.
BOOKMARKLET = 'javascript:' + ''.join(line.strip() for line in _BM_JS.splitlines())


def search_url(keyword):
    """1688 검색 결과 페이지 주소 (사용자 브라우저 새 탭에서 연다)."""
    from urllib.parse import quote
    return 'https://s.1688.com/selloffer/offer_search.htm?charset=utf8&keywords=' + quote((keyword or '').strip())


TITLE_SUFFIXES = [r'\s*[-_|]\s*阿里巴巴.*$', r'\s*[-_|]\s*1688\.com.*$', r'\s*[-_|]\s*1688.*$']
OPTION_KEYS = ['颜色', '尺码', '尺寸', '规格', '款式', '型号', '颜色分类', '尺码分类']


class ParseError(ValueError):
    pass


def clean_title(title):
    t = (title or '').strip()
    for pat in TITLE_SUFFIXES:
        t = re.sub(pat, '', t)
    return t.strip()


def clean_image_url(u):
    """알리 CDN 썸네일 꼬리(_400x400.jpg 등)를 떼어 원본 주소로."""
    u = (u or '').strip()
    if u.startswith('//'):
        u = 'https:' + u
    u = re.sub(r'(\.(?:jpe?g|png|webp))_[^/]*$', r'\1', u, flags=re.I)
    return u


def extract_prices(text):
    """화면 글자에서 위안 가격 후보 찾기 (¥ 12.50, ￥12.5, 12.50元, 价格 12.5)."""
    vals = []
    pats = [r'[¥￥]\s*(\d{1,6}(?:\.\d{1,2})?)', r'(\d{1,6}(?:\.\d{1,2})?)\s*元',
            r'价格[^\d\n]{0,6}(\d{1,6}(?:\.\d{1,2})?)']
    for p in pats:
        for m in re.finditer(p, text or ''):
            v = float(m.group(1))
            if 0 < v < 100000 and v not in vals:
                vals.append(v)
    return vals


def extract_krw(text):
    vals = []
    for m in re.finditer(r'₩\s*(\d{1,3}(?:,\d{3})+|\d{1,9})', text or ''):
        v = float(m.group(1).replace(',', ''))
        if 0 < v < 100000000 and v not in vals:
            vals.append(v)
    return vals


def _offer_title(text):
    lines = [ln.strip() for ln in (text or '').splitlines() if ln.strip()]
    cands = [ln for ln in lines if not re.search(r'[¥￥₩]|^\d', ln) and len(ln) >= 6]
    return max(cands, key=len)[:120] if cands else (lines[0][:120] if lines else '')


def parse_offers(offers):
    out = []
    for o in offers or []:
        t = o.get('text', '')
        cny, krw = extract_prices(t), extract_krw(t)
        out.append({'id': str(o.get('id', '')), 'url': o.get('url', ''), 'title': _offer_title(t),
                    'price_cny': cny[0] if cny else None, 'price_krw': krw[0] if krw else None,
                    'img': clean_image_url(o.get('img', ''))})
    return [x for x in out if x['price_cny'] or x['price_krw']]


def extract_options(text, limit=30):
    """'颜色', '尺码' 같은 단어 다음 줄들에서 옵션 후보를 짧게 모음 (확인용 힌트)."""
    lines = [ln.strip() for ln in (text or '').splitlines() if ln.strip()]
    found = {}
    for i, ln in enumerate(lines):
        for key in OPTION_KEYS:
            if ln.startswith(key) and len(ln) <= 12:
                vals = []
                for nxt in lines[i + 1:i + 1 + limit]:
                    if any(nxt.startswith(k) for k in OPTION_KEYS) or re.search(r'[¥￥]|库存|数量|价格', nxt):
                        break
                    if 0 < len(nxt) <= 30 and nxt not in vals:
                        vals.append(nxt)
                if vals:
                    found.setdefault(key, vals)
    return found


def parse_clipboard(raw):
    """북마크 버튼으로 복사한 내용 → 정리된 상품 정보. JSON이 아니면 그냥 화면 글자로 간주."""
    raw = (raw or '').strip()
    if not raw:
        raise ParseError('붙여 넣은 내용이 없어요.')
    data = None
    if raw.startswith('{'):
        try:
            data = json.loads(raw)
        except ValueError:
            raise ParseError('내용이 중간에 잘린 것 같아요. 1688 페이지에서 버튼을 다시 눌러 주세요.') from None
    if data is None:
        data = {'source': 'text', 'url': '', 'title': raw.splitlines()[0][:100], 'image': '', 'images': [], 'text': raw}
    imgs = []
    for u in [data.get('image', '')] + list(data.get('images') or []):
        cu = clean_image_url(u)
        if cu and cu not in imgs and re.search(r'\.(jpe?g|png|webp)$', cu, re.I):
            imgs.append(cu)
    text = data.get('text', '')
    url = data.get('url', '')
    offer = re.search(r'offer/(\d+)\.html', url)
    offers = parse_offers([o for o in (data.get('offers') or []) if o.get('site', '1688') == '1688'])
    coupang = parse_coupang_cards([o for o in (data.get('offers') or []) if o.get('site') == 'coupang'])
    is_detail = bool(offer)
    return {
        'mode': 'coupang' if (coupang and 'coupang.com' in url) else ('list' if (len(offers) >= 2 and not is_detail) else 'detail'),
        'coupang': coupang,
        'offers': offers,
        'price_krw_candidates': extract_krw(text),
        'url': url, 'offer_id': offer.group(1) if offer else '',
        'title_cn': clean_title(data.get('title', '')),
        'price_candidates': extract_prices(text),
        'options': extract_options(text),
        'images': imgs[:30],
        'is_1688': '1688.com' in url,
    }


def landed_cost(price_cny, qty_per_item, rate, cn_ship_cny, agent_fee_krw, intl_ship_krw, duty_pct, extra_krw):
    """상품 1개를 한국 고객에게 보내기까지 드는 원가(원).
    duty_pct: 관부가세를 (상품가+중국내배송) 대비 %로 직접 입력 (목록통관 면세면 0)."""
    goods = price_cny * qty_per_item * rate
    cn_ship = cn_ship_cny * rate
    duty = (goods + cn_ship) * duty_pct / 100
    total = goods + cn_ship + agent_fee_krw + intl_ship_krw + duty + extra_krw
    return {'상품가(원)': round(goods), '중국내배송(원)': round(cn_ship), '구매대행·배대지(원)': round(agent_fee_krw),
            '국제배송(원)': round(intl_ship_krw), '관부가세(원)': round(duty), '기타(원)': round(extra_krw),
            '총원가(원)': round(total)}


def suggest_price(total_cost, fee_pct, target_margin_pct, round_to=100):
    """목표 마진율을 남기는 판매가 = 원가 / (1 - 수수료율 - 목표마진율). 100원 단위 올림."""
    denom = 1 - fee_pct / 100 - target_margin_pct / 100
    if denom <= 0:
        return None
    return int(math.ceil(total_cost / denom / round_to) * round_to)


def profit_at(price, total_cost, fee_pct):
    profit = price - total_cost - price * fee_pct / 100
    margin = round(profit / price * 100, 1) if price else None
    return round(profit), margin


# ------------------------------------------------------------- 자동 계산용: 환율 · 기본값 · 판정

RATE_URLS = [  # 유럽중앙은행(ECB) 기준 환율을 무료로 주는 Frankfurter API (키 없음, 무료)
    'https://api.frankfurter.dev/v1/latest?base=CNY&symbols=KRW',
    'https://api.frankfurter.app/latest?from=CNY&to=KRW',
]

DEFAULTS = {
    'cn_ship_cny': 0.0,      # 중국 내 배송비 (위안, 1개당)
    'agent_krw': 0,          # 구매대행·배대지 수수료 (원, 1개당)
    'intl_krw': 4000,        # 국제배송비 (원, 1개당)
    'duty_pct': 0.0,         # 관부가세 % (목록통관 면세면 0)
    'extra_krw': 500,        # 포장·반품 예비비 (원)
    'fee_pct': 12.0,         # 마켓 총 수수료율 %
    'target_margin': 20.0,   # 목표 마진율 %
    'rate_add_pct': 0.0,     # 환전 수수료 등 환율 가산 %
    'market': '쿠팡',
    'imspeed_url': 'https://imspeed.kr/',  # 아이엠스피드 구매대행 신청서 주소 (바꿀 수 있음)
    'my_list': [],                 # 📝 내 찾기 목록 (오늘의 상품을 내가 정한 상품·키워드로)
    'my_price_min': 0,             # 내 목록: 차이나꾹 원가 이 금액 이상만 (높은 금액 상품 찾기)
    'my_sort': '비싼 순',
    'coupang_auto_tabs': False,    # 오늘의 상품 찾을 때 쿠팡 탭 자동으로 열지 않음 (사장님 요청)
    'today_cats': ['요가복'],      # 오늘의 추천 자동 실행 카테고리
    'today_auto': True,            # 하루 한 번 화면을 열면 자동으로 추천 만들기
    'today_auto_price': True,      # 추천 때 공급가·시세 모르는 키워드를 크롬 확장으로 자동 확인 (Mac)
    # --- 차이나꾹 1688상품관 · 아이엠스피드 비교 (실제 요금은 각 회사에 확인 후 고치세요)
    'detail_concept': '', 'detail_concept_ok': False, 'detail_concept_name': '',   # 🎨 상세페이지 컨셉 (사장님 확정 후에만 AI 제작)
    'chinaggook_search_url': '',
    'chinaggook_form_url': '',     # 차이나꾹 대행신청(신청서) 화면 주소 — 사장님 크롬 주소창에서 복사 (확장이 /config로 받아 감)   # 1688상품관 검색 결과 주소 틀 ({kw} 자리에 검색어)
    'cg_rate': 205.27,             # 차이나꾹 적용 환율 (원/위안, 화면에서 본 값)
    'im_rate': 217.0,              # 아이엠스피드 적용 환율 (원/위안, 화면에서 본 값)
    'cg_fee_pct': 0.0,             # 차이나꾹 구매대행 수수료 %
    'im_fee_pct': 0.0,             # 아이엠스피드 구매대행 수수료 %
    'use_rg': True,                # 로켓그로스 비용 넣기
    'rg_krw': 2200,                # 로켓그로스 1개당 입출고+배송 (소형 기준 650+1,550원, 부가세 별도)
    'order_qty': 10,               # 신청서에 넣을 기본 수량
    # --- 실전 순이익 계산 (모두 가정값, 직접 확인 후 수정)
    'return_krw': 600,             # 반품·불량 예상비 (1개당)
    'ad_krw': 0,                   # 판매 1건당 광고비
    'domestic_krw': 3000,          # 로켓그로스를 안 쓸 때 국내 택배·포장비
    'vat_mode': 0,                 # 0 = 부가세 계산 안 함, 1 = 일반과세자 납부액 빼기(추정)
    'target_profit': 5000,         # 목표 순이익 (1개당)
    'p1_profit': 5000, 'p1_margin': 25.0, 'p2_profit': 3000, 'hold_margin': 15.0,   # 자동 분류 기준
    # --- 쿠팡 등록 기본값 (WING에서 확인한 값)
    'cp_return_charge': 5000,      # 반품배송비 (편도)
    'cp_delivery_charge': 0,       # 배송비 (0 = 무료배송)
    'cp_ship_days': 3,             # 출고 소요일
    'cp_maker': '',                # 제조자(수입자) — 고시정보용
    'cp_as_phone': '',             # A/S 책임자·전화번호 — 고시정보용
    'cp_wing_id': '',              # WING 로그인 아이디 (등록 요청에 필요)
    'cp_brand': '',                # 브랜드 (없으면 비워 둠)
    'cp_delivery_company': 'CJGLS',  # 택배사 코드 (CJ대한통운 = CJGLS)
    # --- v23: 수입 세금 · 자동 발굴 · 호출 한도
    'apply_duty': True,            # 예상 관부가세 넣기 (사업자 일반수입 가정)
    'tariff_pct': 13.0,            # 관세율 % (의류 기본 가정 — 품목별 HS코드 확인)
    'import_vat_pct': 10.0,        # 수입부가세 %
    'discover_auto': True,         # 매일 키워드 없이 자동 발굴
    'discover_cats': 4,            # 하루에 돌아볼 카테고리 수
    'discover_per_cat': 5,         # 카테고리당 키워드 수
    'limit_naver_ad': 30, 'limit_coupang_api': 60, 'limit_chrome_tabs': 60,   # 하루 호출 한도
    # --- v25: 차이나꾹 단일 소싱 · GPT(유료, 사장님이 켜야 실행)
    'agents_enabled': ['chinaggook'],   # 소싱 경로 (아이엠스피드 비교는 끔)
    'gpt_enabled': False,          # GPT API로 상세페이지 자동 제작·채팅 수정 (유료)
    'gpt_budget_krw': 10000,       # 이번 달 GPT 예산 (원)
    'gpt_text_model': 'gpt-5.4-mini',
    'gpt_image_model': 'gpt-image-2',
    'gpt_text_krw': 30, 'gpt_image_krw': 250,   # 1회 예상 비용 (원, 가정)
    'gpt_tone': '친근하고 개성 있게',
    'cp_outbound': {}, 'cp_return': {},   # 쿠팡 출고지·반품지 (처음 등록 때 불러와 저장)
    # --- v31: 글 쓰는 AI 고르기 (기본 Gemini 무료)
    'ai_provider': 'gemini',       # gemini / openai / claude
    'gemini_tier': 'free',         # free = 무료 구간 (한도 낮음·개인정보 지우고 보냄) / paid = 유료 결제 연결됨
    'gemini_model': 'gemini-2.5-flash',
    'claude_model': 'claude-haiku-5-5',
    # --- v27: 실행 모드 · CS · 로켓그로스 · 자동 등록 · 비용 출처
    'run_mode': 'test',            # test = 쿠팡 등록·CS 답변을 실제로 보내지 않음 / live = 실제 실행
    'cs_auto': False,              # AI 고객센터 자동 발송 (안전 유형만)
    'cs_gpt': True,                # CS 답변에 GPT 사용 (GPT가 켜져 있을 때)
    'cs_fail_streak': 0,
    'auto_upload': False,          # 조건을 모두 만족한 상품 자동 임시저장 (첫 시험 등록 성공 후에만)
    'low_stock': 5,                # 로켓그로스 재고 부족 알림 기준
    'rg_inout_krw': 650, 'rg_ship_krw': 1550, 'rg_storage_krw': 0,   # 로켓그로스 입출고 · 배송 · 보관(개당) — rg_krw = 합계
    'rg_center_info': '',          # 로켓그로스 물류센터 배송 정보 (차이나꾹 주문서에 복사용)
    'cost_sources': {},            # 비용 항목별 {'출처': '', '적용일': ''}
}


def fetch_cny_krw(session=None):
    """(환율, 기준일, 출처) 또는 None. 실패해도 프로그램은 멈추지 않는다."""
    import requests as _rq
    session = session or _rq
    for url in RATE_URLS:
        try:
            r = session.get(url, timeout=8)
            if r.status_code == 200:
                d = r.json()
                rate = (d.get('rates') or {}).get('KRW')
                if isinstance(rate, (int, float)) and rate > 0:
                    return float(rate), d.get('date', ''), '유럽중앙은행(ECB) 기준 · Frankfurter'
        except Exception:  # noqa: BLE001 — 네트워크 문제는 조용히 다음 주소로
            continue
    return None


def load_settings(path):
    from pathlib import Path as _P
    p = _P(path)
    s = dict(DEFAULTS)
    if p.exists():
        try:
            saved = json.loads(p.read_text(encoding='utf-8'))
            if isinstance(saved, dict):
                s.update({k: saved[k] for k in DEFAULTS if k in saved})
        except (ValueError, OSError):
            pass
    return s


def save_settings(path, s):
    from pathlib import Path as _P
    _P(path).write_text(json.dumps({k: s[k] for k in DEFAULTS}, ensure_ascii=False, indent=2), encoding='utf-8')


def auto_calc(price_cny, rate, s, qty=1):
    """기본값으로 원가 → 추천 판매가 → 순이익 → 판정까지 한 번에."""
    eff_rate = rate * (1 + s['rate_add_pct'] / 100)
    cost = landed_cost(price_cny, qty, eff_rate, s['cn_ship_cny'], s['agent_krw'], s['intl_krw'], s['duty_pct'], s['extra_krw'])
    price = suggest_price(cost['총원가(원)'], s['fee_pct'], s['target_margin'])
    profit, margin = profit_at(price or 0, cost['총원가(원)'], s['fee_pct'])
    return {'적용 환율': round(eff_rate, 2), 'cost': cost, '추천 판매가': price, '예상순이익': profit, '예상마진율': margin}


def verdict(margin, target):
    if margin is None or margin <= 0:
        return '❌ 손해', 'error'
    if margin < target:
        return '⚠️ 마진 낮음', 'warning'
    return '✅ 팔 만해요', 'success'


def rank_offers(offers, rate, s):
    """검색 결과 상품 전체를 자동 계산해 '팔 만한 순서'로. 원화로만 표시된 가격은 환율로 위안 환산(근사)."""
    rows = []
    for o in offers:
        cny = o['price_cny'] if o['price_cny'] else round(o['price_krw'] / rate, 2)
        c = auto_calc(cny, rate, s)
        label, _ = verdict(c['예상마진율'], s['target_margin']) if c['추천 판매가'] else ('계산 불가', 'error')
        rows.append({'판정': label, '사진': o['img'], '상품명': o['title'], '매입가(위안)': cny,
                     '가격 출처': '위안' if o['price_cny'] else '원화→위안 환산',
                     '총원가(원)': c['cost']['총원가(원)'], '추천 판매가': c['추천 판매가'],
                     '1개당 순이익': c['예상순이익'], '마진율(%)': c['예상마진율'], '1688 주소': o['url'], '_id': o['id']})
    order = {'✅ 팔 만해요': 0, '⚠️ 마진 낮음': 1, '❌ 손해': 2}
    rows.sort(key=lambda r: (order.get(r['판정'], 3), -(r['1개당 순이익'] or 0)))
    return rows


# ------------------------------------------------------------- 추천 보드용

PRESETS = {
    '요가복': ['요가복', '여성 요가복', '중년 여성 요가복', '빅사이즈 요가복', '요가복 세트'],
    '레깅스': ['레깅스', '여성 레깅스', '기모 레깅스', '빅사이즈 레깅스', '임산부 레깅스'],
    '필라테스복': ['필라테스복', '필라테스 상의', '필라테스 레깅스', '필라테스 양말', '필라테스복 세트'],
    '러닝복': ['러닝복', '남성 러닝복', '여성 러닝복', '러닝 반바지', '러닝 조끼'],
    '자취 수납': ['자취 수납', '원룸 수납', '냉장고 정리', '싱크대 정리', '옷장 정리'],
    '과일 선물': ['과일 선물세트', '샤인머스캣', '감 선물세트', '사과 선물세트', '제철과일'],
}

# 1688 검색용 간단 번역 (단어 단위). 모르는 단어는 한국어 그대로 둔다.
KO_CN = {
    '요가복': '瑜伽服', '요가': '瑜伽', '필라테스복': '普拉提服', '필라테스': '普拉提', '레깅스': '打底裤',
    '러닝복': '跑步服', '러닝': '跑步', '여성': '女士', '남성': '男士', '중년': '中老年', '빅사이즈': '大码',
    '세트': '套装', '상의': '上衣', '반바지': '短裤', '조끼': '马甲', '기모': '加绒', '임산부': '孕妇',
    '양말': '袜子', '수납': '收纳', '정리': '整理', '냉장고': '冰箱', '싱크대': '水槽', '옷장': '衣柜',
    '원룸': '小户型', '자취': '宿舍', '운동복': '运动服', '티셔츠': 'T恤', '바지': '裤子',
}


def to_chinese(keyword):
    words = (keyword or '').split()
    out = [KO_CN.get(w, w) for w in words]
    joined = ' '.join(out)
    # 붙여 쓴 키워드(예: 중년여성요가복)도 아는 단어를 순서대로 치환
    if len(words) == 1 and joined == keyword:
        s = keyword
        for ko in sorted(KO_CN, key=len, reverse=True):
            s = s.replace(ko, KO_CN[ko] + ' ')
        joined = ' '.join(s.split())
    return joined


def coupang_search_url(keyword):
    from urllib.parse import quote
    return 'https://www.coupang.com/np/search?q=' + quote((keyword or '').strip())


def max_purchase_cny(sell_price, rate, s):
    """이 판매가로 목표 마진을 남기려면 1688 매입가(위안)가 최대 얼마여야 하는지.
    판매가×(1-수수료-목표마진) - 고정비(국제배송·대행·예비비) = 상품가+중국배송 원가(관부가세 포함) 한도."""
    eff = rate * (1 + s['rate_add_pct'] / 100)
    budget = sell_price * (1 - s['fee_pct'] / 100 - s['target_margin'] / 100) - s['intl_krw'] - s['agent_krw'] - s['extra_krw']
    goods_and_cn_ship = budget / (1 + s['duty_pct'] / 100)
    cny = goods_and_cn_ship / eff - s['cn_ship_cny']
    return round(cny, 2) if cny > 0 else 0.0



# ------------------------------------------------------------- 쿠팡 검색 결과 분석 (사용자가 연 화면을 복사한 내용)

def _won_values(text):
    """'12,900원' 금액들. '(100g당 1,000원)' 같은 단위가격은 제외."""
    vals = []
    text = re.sub(r'\([^()]*당[^()]*\)', ' ', text or '')
    for m in re.finditer(r'(\d{1,3}(?:,\d{3})+|\d{3,8})\s*원', text):
        v = int(m.group(1).replace(',', ''))
        if 100 <= v <= 50000000:
            vals.append(v)
    return vals


def parse_coupang_cards(offers):
    out = []
    for o in offers or []:
        t = o.get('text', '')
        prices = _won_values(t)
        if not prices:
            continue
        rv = re.findall(r'\((\d{1,3}(?:,\d{3})*)\)', t)
        lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
        names = [ln for ln in lines if '원' not in ln and len(ln) >= 8 and not re.fullmatch(r'[\d,().%\s]+', ln)]
        alltxt = t + ' ' + o.get('alts', '')
        out.append({'상품명': max(names, key=len)[:100] if names else '', '판매가': min(prices),
                    '리뷰 수': int(rv[-1].replace(',', '')) if rv else 0,
                    '로켓배송': '로켓' in alltxt, '광고': bool(re.search(r'(^|\s)(광고|AD)(\s|$)', alltxt)),
                    '주소': o.get('url', ''), '사진': o.get('img', '')})
    return out


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    if not n:
        return None
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def coupang_summary(cards, top=20):
    """상위(광고 제외) 상품들의 가격·리뷰로 추천 판매가와 경쟁 강도를 추정 (사용자가 본 화면 기준)."""
    organic = [c for c in cards if not c['광고']][:top] or cards[:top]
    if not organic:
        return None
    prices = [c['판매가'] for c in organic]
    reviews = [c['리뷰 수'] for c in organic]
    med_rev = _median(reviews)
    level = '낮음' if med_rev < 50 else ('중간' if med_rev < 500 else '높음')
    p_sorted = sorted(prices)
    low_q = p_sorted[max(0, len(p_sorted) // 4 - 1)] if len(p_sorted) >= 4 else p_sorted[0]
    med = _median(prices)
    rec = int(math.floor(med / 100) * 100 - 100) if med else None  # 중간값보다 살짝 낮게 (100원 단위)
    return {'분석 상품 수': len(organic), '최저가': p_sorted[0], '하위 25% 가격': low_q, '중간 가격': int(med),
            '최고가': p_sorted[-1], '리뷰 수 중간값': int(med_rev), '로켓배송 비율(%)': round(100 * sum(c['로켓배송'] for c in organic) / len(organic)),
            '경쟁 강도': level, '추천 판매가': rec, '리뷰 중간값': int(med_rev), '상품 수': len(organic),
            '광고 비중(%)': round(100 * sum(1 for c in cards[:top] if c['광고']) / len(cards[:top])),
            '로켓 비중(%)': round(100 * sum(c['로켓배송'] for c in organic) / len(organic))}
