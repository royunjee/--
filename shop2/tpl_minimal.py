"""🧩 프로그램 템플릿 '미니멀 베이지' (v108)

캔바의 미니멀 상세페이지처럼 [표지 → 소개 → 포인트 카드 3장 → 마무리 사진 → 사이즈 → 정보 → 세탁 안내] 순서로,
상품 사진·문구를 자동으로 채우고 글꼴·강조색·사진 순서를 바꿀 수 있는 프로그램 자체 템플릿이에요.
(캔바 파일을 복사한 게 아니라 같은 흐름을 프로그램 HTML로 새로 만든 것. 캔바 견본 모델 사진은 쓰지 않아요.)
"""
from jinja2 import Environment, select_autoescape

# 무료 글꼴 (Google Fonts · OFL) — 없으면 윈도우/맥 기본 고딕으로 보여요
FONTS = {
    'noto': ('본고딕 (Noto Sans KR)', "'Noto Sans KR'", 'Noto+Sans+KR:wght@400;500;700;800'),
    'myeongjo': ('나눔명조', "'Nanum Myeongjo'", 'Nanum+Myeongjo:wght@400;700;800'),
    'gowun_batang': ('고운바탕', "'Gowun Batang'", 'Gowun+Batang:wght@400;700'),
    'gowun_dodum': ('고운돋움', "'Gowun Dodum'", 'Gowun+Dodum'),
    'nanum_gothic': ('나눔고딕', "'Nanum Gothic'", 'Nanum+Gothic:wght@400;700;800'),
    'ibm': ('IBM Plex Sans KR', "'IBM Plex Sans KR'", 'IBM+Plex+Sans+KR:wght@400;500;700'),
    'black_han': ('블랙한산스 (제목용)', "'Black Han Sans'", 'Black+Han+Sans'),
    'do_hyeon': ('도현 (제목용)', "'Do Hyeon'", 'Do+Hyeon'),
}
FALLBACK = "'Apple SD Gothic Neo','Malgun Gothic',sans-serif"
PHOTO_SLOTS = [('cover', '표지 큰 사진'), ('intro', '소개 사진'), ('p1', '포인트 01 사진'), ('p2', '포인트 02 사진'),
               ('p3', '포인트 03 사진'), ('p4', '포인트 04 사진'), ('closing', '마무리 큰 사진')]
CARE_DEFAULT = {
    '요가복': ['처음 세탁 전 제품의 케어 라벨을 먼저 확인해 주세요.', '찬물(30℃ 이하)에 중성세제로 손세탁하거나 세탁망에 넣어 주세요.',
            '섬유유연제는 기능성 원단의 흡습·속건 기능을 떨어뜨릴 수 있어요.', '건조기 사용은 피하고 그늘에서 뉘어서 말려 주세요.'],
}
CARE_GENERIC = ['처음 사용 전 제품 라벨의 관리 방법을 확인해 주세요.', '직사광선과 높은 온도를 피해서 보관해 주세요.']
DEFAULTS = {'font_title': 'noto', 'font_body': 'noto', 'accent': '', 'cream': '', 'brand': '', 'brand_en': '',
            'eyebrow': '', 'closing': '', 'care_title': '세탁 시 주의사항', 'care': ''}


def clean(d):
    import re
    out = dict(DEFAULTS)
    for k in DEFAULTS:
        if k in d and d.get(k) is not None:
            out[k] = str(d.get(k)).strip()[:600 if k == 'care' else 60]
    for k in ('font_title', 'font_body'):
        if out[k] not in FONTS:
            out[k] = 'noto'
    for k in ('accent', 'cream'):          # '' = 템플릿 기본색
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', out[k]):
            out[k] = ''
    return out


def assign_photos(imgs, pick=None):
    """사진 칸 → 주소. pick = {칸: 사진 번호(0부터)} (사장님이 고른 순서). 사진이 모자라면 앞에서부터 다시 써요."""
    pick = pick or {}
    out = {}
    if not imgs:
        return out
    for i, (slot, _) in enumerate(PHOTO_SLOTS):
        j = pick.get(slot)
        if isinstance(j, int) and 0 <= j < len(imgs):
            out[slot] = imgs[j]
        elif j == -1:              # 비워 두기
            continue
        else:
            out[slot] = imgs[i % len(imgs)]
    return out


TEMPLATE = r"""{% set FT = fonts[t.font_title] %}{% set FB = fonts[t.font_body] %}
<div class="sd t-minimal" style="--accent:{{ t.accent }};--cream:{{ t.cream }}">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family={{ FT[2] }}{% if t.font_body != t.font_title %}&family={{ FB[2] }}{% endif %}&display=swap">
<style>
.t-minimal{max-width:{{ W }}px;margin:0 auto;background:#fff;color:#2b2b2b;font-family:{{ FB[1]|safe }},{{ fallback|safe }};font-size:{{ F.body }}px;line-height:1.7;word-break:keep-all;overflow-wrap:{{ 'anywhere' if F.wrap else 'break-word' }}}
.t-minimal *{box-sizing:border-box}
.t-minimal img{display:block;width:100%;height:auto;margin:0}
.t-minimal .tt{font-family:{{ FT[1]|safe }},{{ fallback|safe }}}
.t-minimal .eb{color:var(--accent);font-size:15px;letter-spacing:2px;font-weight:700;margin:0 0 14px}
.t-minimal .cover-t{text-align:center;padding:64px 40px 44px}
.t-minimal .cover-t h1{font-size:{{ F.title }}px;line-height:1.45;margin:0;font-weight:700}
.t-minimal .cover-p{position:relative}
.t-minimal .cover-p img{aspect-ratio:4/5;object-fit:cover}
.t-minimal .cover-p .vt{position:absolute;right:26px;top:50%;transform:translateY(-50%);writing-mode:vertical-rl;color:#fff;letter-spacing:6px;font-size:15px;text-shadow:0 1px 6px rgba(0,0,0,.35)}
.t-minimal .cover-p .cap{position:absolute;left:0;right:0;bottom:22px;text-align:center;color:#fff;font-style:italic;font-size:17px;text-shadow:0 1px 6px rgba(0,0,0,.4)}
.t-minimal .intro{display:flex;align-items:center;gap:0;padding:56px 0 56px 44px;background:linear-gradient(90deg,#fff 0,#fff 55%,var(--cream) 55%)}
.t-minimal .intro .tx{flex:1;padding-right:24px}
.t-minimal .intro h2{font-size:{{ F.title - 4 }}px;color:var(--accent);margin:0 0 26px;line-height:1.4}
.t-minimal .intro .sub2{font-size:{{ F.body }}px;color:#666;margin:0}
.t-minimal .intro .sub3{font-size:{{ F.title - 8 }}px;font-weight:700;margin:4px 0 0}
.t-minimal .intro .ph{width:46%;aspect-ratio:3/4;border-radius:999px 0 0 999px;overflow:hidden}
.t-minimal .intro .ph img{width:100%;height:100%;object-fit:cover}
.t-minimal .why{text-align:center;font-size:{{ F.title - 6 }}px;font-weight:700;padding:28px 40px 48px;margin:0}
.t-minimal .pt{background:#fff;border-top:1px solid #eee}
.t-minimal .pt .ph img{aspect-ratio:1/1;object-fit:cover}
.t-minimal .pt .bx{text-align:center;padding:40px 40px 56px}
.t-minimal .pill{display:inline-block;background:var(--accent);color:#fff;border-radius:999px;padding:4px 16px;font-size:14px;font-weight:700;letter-spacing:.5px}
.t-minimal .pt h3{font-size:{{ F.title - 6 }}px;margin:18px 0 10px;font-weight:700}
.t-minimal .pt p{margin:0;color:#666;font-size:{{ F.body }}px}
.t-minimal .closing .tx{padding:56px 44px 30px}
.t-minimal .closing h2{color:var(--accent);font-size:{{ F.title - 6 }}px;line-height:1.5;margin:0}
.t-minimal .closing img{aspect-ratio:4/5;object-fit:cover}
.t-minimal .sec{padding:52px 40px;background:#fff}
.t-minimal .sec h2{text-align:center;font-size:{{ F.title - 6 }}px;margin:0 0 26px}
.t-minimal table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:15px}
.t-minimal th,.t-minimal td{border-bottom:1px solid #e8e2d8;padding:12px 6px;text-align:center}
.t-minimal thead th{background:var(--cream);font-weight:700}
.t-minimal .info th{width:28%;text-align:left;background:var(--cream);padding-left:16px}
.t-minimal .info td{text-align:left;padding-left:16px}
.t-minimal .note{font-size:13px;color:#999;text-align:center;margin-top:12px}
.t-minimal .colors .row{display:flex;flex-wrap:wrap;justify-content:center;gap:22px}
.t-minimal .sw{width:130px;text-align:center;font-size:15px}
.t-minimal .sw i{display:block;width:60px;height:60px;border-radius:50%;margin:0 auto 8px;border:1px solid #ddd}
.t-minimal .sw img{width:130px;height:130px;object-fit:cover;border-radius:10px;margin:0 0 8px}
.t-minimal .care{background:var(--cream);padding:52px 56px}
.t-minimal .care h2{text-align:center;font-size:{{ F.title - 8 }}px;margin:0 0 28px;padding-bottom:22px;border-bottom:1px solid #e3dccf}
.t-minimal .care ol{margin:0;padding-left:22px;color:#555;font-size:{{ F.body - 1 }}px}
.t-minimal .care li{margin:0 0 12px}
.t-minimal .notice{background:#fafafa;font-size:14px;color:#777;padding:30px 40px}
.t-minimal .notice ul{margin:0;padding-left:18px}
.t-minimal .canva img{display:block;width:100%}
{% if F.hero_box %}[data-sec=hero] img{object-fit:contain!important;background:var(--cream)}{% endif %}
</style>
{% macro cv(k) %}{% if canva.get(k) %}<div class="canva" data-sec="canva-{{ k }}">{% for u in canva[k] %}<img src="{{ u }}" alt="">{% endfor %}</div>{% endif %}{% endmacro %}
{{ cv('top') }}
<div data-sec="hero">
  <div class="cover-t">{% if t.eyebrow or category %}<p class="eb">{{ t.eyebrow or category }}</p>{% endif %}<h1 class="tt">{{ head1 }}{% if head2 %}<br>{{ head2 }}{% endif %}</h1></div>
  {% if ph.cover %}<div class="cover-p"><img src="{{ ph.cover }}" alt="{{ name }}">{% if t.brand_en %}<span class="vt">{{ t.brand_en }}</span>{% endif %}{% if t.brand %}<span class="cap">{{ t.brand }}</span>{% endif %}</div>{% endif %}
</div>
{% if ph.intro %}<div data-sec="intro">
<div class="intro"><div class="tx">{% if t.brand %}<p class="eb">{{ t.brand }}</p>{% endif %}<h2 class="tt">{{ concept }}</h2>
  <p class="sub2">{{ sub_a }}</p><p class="sub3 tt">{{ sub_b }}</p></div><div class="ph"><img src="{{ ph.intro }}" alt=""></div></div>
<p class="why tt">{{ why }}</p></div>{% endif %}
{% for pt in points[:3] %}{% set k = 'p' ~ loop.index %}
<div class="pt" data-sec="point{{ loop.index }}">{% if ph[k] %}<div class="ph"><img src="{{ ph[k] }}" alt=""></div>{% endif %}
  <div class="bx"><span class="pill">Point {{ '%02d' % loop.index }}</span><h3 class="tt">{{ pt.title }}</h3>{% if pt.desc %}<p>{{ pt.desc }}</p>{% endif %}</div></div>
{% endfor %}
{{ cv('mid') }}
{% if colors %}<div class="sec colors" data-sec="colors"><h2 class="tt">색상 {{ colors|length }}가지</h2><div class="row">
  {% for c in colors %}<div class="sw">{% if color_imgs.get(c) %}<img src="{{ color_imgs[c] }}" alt="{{ c }}">{% elif swatch.get(c) %}<i style="background:{{ swatch[c] }}"></i>{% endif %}{{ c }}</div>{% endfor %}</div></div>{% endif %}
{% if details %}<div data-sec="detail">{% for d in details %}<img src="{{ d }}" alt="{{ name }} 상세 {{ loop.index }}">{% endfor %}</div>{% endif %}
{% if ph.closing %}<div class="closing" data-sec="closing"><div class="tx"><h2 class="tt">{{ closing1 }}{% if closing2 %}<br>{{ closing2 }}{% endif %}</h2></div><img src="{{ ph.closing }}" alt=""></div>{% endif %}
{{ cv('before_size') }}
{% if size %}<div class="sec" data-sec="size"><h2 class="tt">사이즈 (cm)</h2>
  <table><thead><tr>{% for h in size[0] %}<th>{{ h }}</th>{% endfor %}</tr></thead><tbody>{% for r in size[1] %}<tr>{% for c in r %}<td>{{ c }}</td>{% endfor %}</tr>{% endfor %}</tbody></table>
  <p class="note">재는 방법에 따라 1~2cm 차이가 있을 수 있어요.</p></div>{% endif %}
{% if info %}<div class="sec info" data-sec="info"><h2 class="tt">상품 정보</h2><table>{% for k, v in info %}<tr><th>{{ k }}</th><td>{{ v }}</td></tr>{% endfor %}</table></div>{% endif %}
{% if care %}<div class="care" data-sec="care"><h2 class="tt">{{ t.care_title }}</h2><ol>{% for c in care %}<li>{{ c }}</li>{% endfor %}</ol></div>{% endif %}
{% if notice %}<div class="notice" data-sec="notice"><ul>{% for n in notice %}<li>{{ n }}</li>{% endfor %}</ul></div>{% endif %}
{{ cv('bottom') }}
</div>"""

_tpl = Environment(autoescape=select_autoescape(default=True, default_for_string=True)).from_string(TEMPLATE)


def _two_lines(s):
    s = (s or '').strip()
    if len(s) <= 14 or ' ' not in s:
        return s, ''
    words = s.split()
    best, cut = 10**9, 1
    for i in range(1, len(words)):
        a, b = ' '.join(words[:i]), ' '.join(words[i:])
        if abs(len(a) - len(b)) < best:
            best, cut = abs(len(a) - len(b)), i
    return ' '.join(words[:cut]), ' '.join(words[cut:])


def render(ctx):
    """ctx: detail.render가 준비한 값 + t(템플릿 설정) + photos(pick)."""
    t = clean(ctx.get('t') or {})
    t['accent'] = t['accent'] or '#c46a2b'
    t['cream'] = t['cream'] or '#f7f4ee'
    copy = ctx.get('copy') or {}
    feats = ctx.get('feats') or []
    pts = [x if isinstance(x, dict) else {'title': str(x), 'desc': ''} for x in (copy.get('points') or [])]
    pts = [{'title': str(x.get('title') or ''), 'desc': str(x.get('desc') or '')} for x in pts if x.get('title')] or [{'title': f, 'desc': ''} for f in feats]
    h1, h2 = _two_lines(copy.get('headline') or ctx['name'])
    c1, c2 = _two_lines(t['closing'] or copy.get('sub') or (f"{t['brand']}와 함께하는 매일" if t['brand'] else '매일의 움직임을 더 편하게'))
    care_lines = [x.strip() for x in (t['care'] or '').splitlines() if x.strip()] or CARE_DEFAULT.get(ctx.get('category') or '', CARE_GENERIC)
    return _tpl.render(t=t, fonts=FONTS, fallback=FALLBACK, W=ctx['W'], F=ctx['F'], canva=ctx.get('canva') or {}, name=ctx['name'],
                       category=ctx.get('category') or '', head1=h1, head2=h2, ph=assign_photos(ctx['imgs'], ctx.get('pick')),
                       concept=copy.get('concept') or (f"{ctx.get('category')}, 매일 입기 좋게" if ctx.get('category') else '매일 쓰기 좋게'),
                       sub_a=copy.get('sub') or '쓸수록 느껴지는', sub_b=h1 + (' ' + h2 if h2 else ''), why=(f"왜 {t['brand']}일까요?" if t['brand'] else '이 상품을 고르는 이유'),
                       points=pts, colors=ctx.get('colors') or [], color_imgs=ctx.get('color_imgs') or {}, swatch=ctx.get('swatch') or {},
                       details=ctx.get('details') or [], closing1=c1, closing2=c2, size=ctx.get('size'), info=ctx.get('info') or [],
                       care=care_lines, notice=ctx.get('notice') or [])
