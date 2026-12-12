"""🛒 쿠팡 상세페이지 기준 (v117) — 상세페이지를 만들 때마다 자동으로 검사하고, AI 없이(토큰 0) 기본 문구도 만들어요.

기준은 쿠팡 WING 상품등록 안내·상품정보 제공고시·표시광고 관련 규정에서 셀러가 자주 반려되는 항목을 모은 '프로그램 기준'이에요.
쿠팡 정책은 바뀔 수 있으니, 반려되면 WING 공지의 최신 기준을 확인해 주세요.
"""
import re

WIDTH_MAX = 860          # 상세 이미지 가로 (쿠팡 권장 780~860px)
SLICE_MAX_H = 3000       # JPG로 나눌 때 한 장 최대 세로
FILE_MAX_MB = 10         # 한 장 최대 용량
BODY_MIN_PX = 14         # 모바일에서 읽히는 최소 글자 크기

# (항목, 기준, 자동 검사 여부)
RULES = [
    ('크기', f'가로 {WIDTH_MAX}px 이하 (780~860px 권장) · JPG로 나눌 때 한 장 세로 {SLICE_MAX_H}px 이하 · 장당 {FILE_MAX_MB}MB 이하', '자동'),
    ('첫 화면', '맨 위에 대표 사진 + 핵심 문구 (무엇을 파는지 한눈에)', '자동'),
    ('글자', f'본문 {BODY_MIN_PX}px 이상 · 가로 넘침·잘림 없음 · 사진 위 글씨는 대비 확보', '자동 (크롬 검수)'),
    ('필수 정보', '상품명 · 옵션(색상/사이즈) · 소재(재질) · 제조국 · 사이즈표(의류) · 관리/주의사항', '자동'),
    ('과장·최상급', "'최고·최상·1위·완벽·100%·무조건·보장·세계 최초·국내 유일' 같은 근거 없는 표현 금지", '자동'),
    ('가격·혜택 문구', "'최저가·할인·특가·세일·1+1·사은품·무료배송·쿠폰' 등 가격·혜택 문구는 상세에 넣지 않음 (가격은 바뀜)", '자동'),
    ('의학·효능', "'효과·효능·치료·예방·통증·교정·다이어트·살 빠짐·디톡스' 등 의약품 오인 표현 금지 (식품·화장품·공산품 공통)", '자동'),
    ('인증 표시', "'KC·특허·FDA·인증' 표시는 실제 인증서가 있을 때만 (없으면 자동으로 막음)", '자동'),
    ('외부 유도', '전화번호·이메일·카톡ID·홈페이지 주소·다른 쇼핑몰(스마트스토어·11번가 등) 안내 금지 → 고객 문의는 쿠팡 문의로', '자동'),
    ('후기·이벤트', "견본 후기·만족도 %·'리뷰 쓰면 쿠폰' 같은 리뷰 이벤트 금지", '자동'),
    ('상표·브랜드', '다른 회사 브랜드명·로고(나이키·아디다스·샤넬 등) 사용 금지 · 정품/병행수입 표기 주의', '자동 (글자만 · 사진 속 로고는 눈으로 확인)'),
    ('사진 권리', '내가 찍었거나 공급처가 사용을 허락한 사진만 · 다른 판매자 사진 금지', '눈으로 확인'),
]

PATTERNS = [
    ('과장·최상급', r'최고|최상|1\s*위|일등|넘버원|완벽|100\s*%|무조건|보장|세계\s*최초|국내\s*유일|유일한|극강|역대급'),
    ('가격·혜택 문구', r'최저가|할인|특가|세일|SALE|1\s*\+\s*1|사은품|증정|무료\s*배송|쿠폰|적립금|타임\s*딜'),
    ('의학·효능', r'효과|효능|치료|예방|통증|교정|디톡스|다이어트|살\s*빠|체지방|혈액\s*순환|면역|항균\s*99|피로\s*회복'),
    ('인증 표시', r'KC\s*인증|특허|FDA|식약처\s*인증|인증\s*완료'),
    ('외부 유도', r'0\d{1,2}[-\s.]?\d{3,4}[-\s.]?\d{4}|[\w.+-]+@[\w-]+\.[\w.]+|카카오\s*톡|카톡|오픈\s*채팅|www\.|https?://|스마트\s*스토어|11번가|지마켓|G마켓|옥션|네이버\s*쇼핑'),
    ('후기·이벤트', r'만족도\s*\d|재구매율|리뷰\s*이벤트|포토\s*리뷰.*(쿠폰|적립|증정)|후기\s*(이벤트|작성\s*시)'),
    ('상표·브랜드', r'나이키|NIKE|아디다스|adidas|샤넬|CHANEL|구찌|GUCCI|룰루레몬|lululemon|젝시믹스|안다르|노스페이스|다이슨|dyson|애플|Apple|삼성|정품|병행\s*수입'),
]
_RX = [(k, re.compile(rx, re.I)) for k, rx in PATTERNS]


def _text(html):
    t = re.sub(r'<(script|style)[\s\S]*?</\1>', ' ', html or '', flags=re.I)
    t = re.sub(r'<[^>]+>', ' ', t)
    return re.sub(r'\s+', ' ', t.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')).strip()


def find_words(text):
    """금지 표현 찾기 → [(항목, 찾은 말)]"""
    out = []
    for k, rx in _RX:
        for m in rx.finditer(text or ''):
            out.append((k, m.group(0)))
    return out


def clean_text(s):
    """문구에서 금지 표현을 빼기 (템플릿에 넣기 전 — AI 없이)."""
    s = str(s or '')
    for _k, rx in _RX:
        s = rx.sub('', s)
    return re.sub(r'\s{2,}', ' ', s).strip(' ,·-/')


def check(html, p=None, height=0):
    """상세 HTML 검사 → {'errors': [...], 'warnings': [...], 'passed': [...]} (사람이 읽는 문장)"""
    p = p or {}
    errors, warns, passed = [], [], []
    text = _text(html)
    hits = find_words(text)
    seen = {}
    for k, w in hits:
        seen.setdefault(k, [])
        if w not in seen[k]:
            seen[k].append(w)
    for k, ws in seen.items():
        errors.append(f"{k}: '{', '.join(ws[:5])}' → 빼거나 바꿔 주세요")
    if not seen:
        passed.append('금지 표현 없음 (과장·가격·효능·인증·외부 유도·후기·타사 브랜드)')
    m = re.search(r'max-width:\s*(\d+)px', html or '')
    if m and int(m.group(1)) > WIDTH_MAX:
        errors.append(f'가로 {m.group(1)}px → {WIDTH_MAX}px 이하로')
    else:
        passed.append(f'가로 {WIDTH_MAX}px 이하')
    first = (html or '')[:6000]
    if '<img' not in first:
        warns.append('첫 화면에 대표 사진이 없어요')
    else:
        passed.append('첫 화면 대표 사진')
    need = []
    cat = p.get('category') or ''
    if not (p.get('options') or '').strip():
        need.append('옵션(색상/사이즈)')
    if not (p.get('material') or '').strip() and cat not in ('과일',):
        need.append('소재(재질)')
    if not (p.get('origin') or '').strip():
        need.append('제조국')
    if cat in ('요가복', '필라테스복', '운동바지') and not (p.get('size_table') or '').strip():
        need.append('사이즈표')
    if need:
        warns.append('상세에 넣으면 좋은 정보 없음: ' + ', '.join(need) + ' (상품정보 제공고시와 맞춰 주세요)')
    else:
        passed.append('필수 정보 (옵션·소재·제조국' + (' · 사이즈표' if cat in ('요가복', '필라테스복', '운동바지') else '') + ')')
    if height and height > 30000:
        warns.append(f'상세가 아주 길어요 ({height}px) → 사진 수를 줄이면 모바일에서 빨리 열려요')
    return {'errors': errors, 'warnings': warns, 'passed': passed}


# ─────────────────────────────────────────── AI 없이 기본 컨셉·문구 (토큰 0)
TARGET = {
    '요가복': ('요가·홈트를 즐기는 분', ['운동할 때 옷이 자꾸 말려 올라가는 분', '집에서도 밖에서도 입을 운동복을 찾는 분', '편한 착용감을 원하는 분']),
    '필라테스복': ('필라테스를 시작하는 분', ['자세 확인이 쉬운 핏을 찾는 분', '움직임이 많은 동작을 하는 분', '데일리로도 입을 옷이 필요한 분']),
    '운동바지': ('운동과 일상을 함께 하는 분', ['헬스·러닝을 하는 분', '편한 바지를 매일 입고 싶은 분', '활동량이 많은 분']),
    '과일': ('신선한 과일을 찾는 분', ['가족 간식을 준비하는 분', '선물용 과일을 찾는 분', '제철 과일을 좋아하는 분']),
    '생활용품': ('살림을 편하게 하고 싶은 분', ['정리가 고민인 분', '자주 쓰는 물건을 바꾸고 싶은 분', '작은 공간을 잘 쓰고 싶은 분']),
}


def auto_copy(p):
    """상품 정보만으로 컨셉·문구 만들기 (AI 호출 없음). 숫자·효능은 새로 만들지 않아요."""
    cat = p.get('category') or ''
    name = clean_text(p.get('coupang_name') or p.get('keyword') or '')
    kw = clean_text(p.get('keyword') or name)
    feats = [clean_text(x) for x in re.split(r'[,\n/·]', p.get('features') or '') if clean_text(x)]
    mat = clean_text(p.get('material') or '')
    target, recs = TARGET.get(cat, ('매일 쓰는 물건이 중요한 분', ['실용적인 물건을 찾는 분', '선물을 고르는 분', '오래 쓸 물건을 찾는 분']))
    pts = [{'title': f[:14], 'desc': ''} for f in feats[:4]]
    if mat and len(pts) < 4:
        pts.append({'title': '소재', 'desc': mat[:32]})
    if not pts:
        pts = [{'title': kw[:14] or '상품 정보', 'desc': '자세한 정보는 아래 표를 확인해 주세요'[:32]}]
    head = (feats[0] + ' ' + kw) if feats else kw
    return {'concept': (f'{kw}, 매일 편하게')[:22], 'headline': head[:24], 'sub': (mat or target)[:40], 'points': pts,
            'target': target, 'recommend_for': recs, 'by': '기본 문구 (AI 없음)'}


def pick_template(category):
    """카테고리별 추천 캔바풍 템플릿."""
    return {'요가복': 'lavender', '필라테스복': 'lavender', '운동바지': 'blacksport', '과일': 'warmfamily', '생활용품': 'warmfamily'}.get(category or '', 'minimal')


# ─────────────────────────────────────────── 폰트 점검 (이상한 폰트 · 한글 없는 폰트)
def font_check(html):
    """상세 HTML에 쓰인 글꼴 → {'ok': bool, 'fonts': [...], 'problems': [...]}. 한글 지원 무료 글꼴 목록에 없으면 문제로 표시."""
    from .design_studio import HANGUL_FONTS, FONT_NAMES
    from .tpl_minimal import FONTS as TPL_FONTS
    allowed = set(HANGUL_FONTS) | {v[1].strip("'") for v in TPL_FONTS.values()}
    sys_ok = {'Apple SD Gothic Neo', 'Malgun Gothic', 'sans-serif', 'serif', 'AppleMyungjo', 'Noto Serif CJK KR', 'Noto Sans CJK KR', 'system-ui', '-apple-system'}
    used = set()
    for m in re.finditer(r'font-family\s*:\s*([^;}"]+)', html or '', re.I):
        for f in m.group(1).split(','):
            f = f.strip().strip('\'"').strip()
            if f and not f.startswith('{{'):
                used.add(f)
    first = []
    for m in re.finditer(r'font-family\s*:\s*([^;}"]+)', html or '', re.I):
        f = m.group(1).split(',')[0].strip().strip('\'"').strip()
        if f:
            first.append(f)
    problems = sorted({f for f in first if f not in allowed and f not in sys_ok and f in FONT_NAMES} |
                      {f for f in first if f not in allowed and f not in sys_ok and f not in FONT_NAMES})
    return {'ok': not problems, 'fonts': sorted(used)[:20], 'problems': [f'{f}: 한글 지원 무료 글꼴 목록에 없어요 → 다른 글꼴로 보일 수 있어요' for f in problems]}
