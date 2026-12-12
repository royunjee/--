"""🧩 캔바에서 모은 상세페이지 구성으로 만든 프로그램 템플릿 (v109)

사장님 캔바 계정의 상세페이지 9개(에슬레저 · 식탁 · 다운재킷 · 공기청정기 · 캠핑체어 · 침구 · 화장품 …)의
'페이지 흐름'만 참고해서 프로그램 HTML로 새로 만든 템플릿이에요. 캔바 파일·사진·문구는 복사하지 않았어요.
사진은 상품 사진이 자동으로 들어가고, 글꼴 · 강조색 · 사진 순서는 미니멀 베이지와 같은 설정으로 바꿔요.
예시 후기 · 타사 비교 · 만족도 % 같은 '근거 없는 숫자'는 넣지 않아요.
"""
import re

from jinja2 import Environment, select_autoescape

from .tpl_minimal import FALLBACK, FONTS, CARE_DEFAULT, CARE_GENERIC, assign_photos, clean, _two_lines

INFO = {
    'checkpoint': {'이름': '체크포인트 (식탁·다운재킷풍)', 'accent': '#79431a', 'cream': '#f6f1ea', 'desc': '큰 영문 제목 표지 → CHECK POINT 목차 → 포인트별 큰 사진 → 색상 → INFORMATION(사이즈·소재·관리)'},
    'nthpoint': {'이름': 'N번째 포인트 (공기청정기풍)', 'accent': '#4f6ef7', 'cream': '#f3f6ff', 'desc': '한 줄 약속 표지 → "무엇이 다른가요?" 요약 → 첫번째~네번째 포인트 → 큰 숫자 → 정보표'},
    'problem': {'이름': '문제 해결형 (캠핑체어풍)', 'accent': '#2f6b3f', 'cream': '#fefaf0', 'desc': '고민 질문 → 해결 한 줄 → 큰 숫자 하나 → 장점 아이콘 3개 → 스펙표 → 디테일·색상'},
    # v117: 사장님 캔바 디자인에서 가져온 구성 (캔바 파일·사진·문구는 복사하지 않음 · 흐름과 색만)
    'lavender': {'이름': '라벤더 프레임 (요가 집업 자켓풍)', 'accent': '#9b7fd4', 'cream': '#f6f2fc', 'desc': '연보라 큰 제목 → ─●소재●─ 한 줄 → 둥근 테두리 액자 사진 → 포인트마다 액자 사진 → 색상·정보 (캔바: 요가 집업 자켓 + 부츠컷 팬츠 상세페이지)'},
    'blacksport': {'이름': '블랙 민트 스포츠 (운동화풍)', 'accent': '#4fe3dc', 'cream': '#eefbfa', 'desc': '검정 배경 큰 제목 + 화살표 띠 → 세로 제목 + 장점 콜아웃 → 기능 3칸(사진 포함) → 상세정보 (캔바: 검은색 민트색 운동화 상세페이지)'},
    'warmfamily': {'이름': '따뜻한 노랑 (침구풍)', 'accent': '#f26a3d', 'cream': '#fdf3d7', 'desc': '노랑 그라데이션 표지 + 주황 큰 제목 → "왜 ○○이어야 할까요?" 알약 목록 → 01·02·03 동그라미 포인트 → 구매 전 확인 Q&A (캔바: 노란색과 흰색 모던 침구)'},
    'arch': {'이름': '크림 아치 폴라로이드 (아동복풍)', 'accent': '#9c8478', 'cream': '#f7f3ee', 'desc': '크림 배경 아치 테두리 제목 → 기울인 폴라로이드 사진 → 컬러 라인업 리본 → 갤러리 → 사이즈 차트 (캔바: 아이보리 베이지 아동복)'},
}
UNIT = r'(kg|g|cm|mm|ml|mL|L|dB|W|mAh|시간|분|개입|매|겹|%)'


def big_number(texts):
    """상품명·특징·소재에서 '1.2kg' '300g' 같은 숫자+단위 하나 찾기 (없으면 None). 지어내지 않아요."""
    for t in texts:
        m = re.search(r'(\d+(?:[.,]\d+)?)\s?' + UNIT + r'(?![A-Za-z가-힣])', t or '')
        if m:
            return m.group(1) + m.group(2), re.sub(r'\s+', ' ', (t or '').replace(m.group(0), '')).strip(' ,·-')
    return None


_ENG = {'요가복': 'YOGA WEAR', '레깅스': 'LEGGINGS', '운동복': 'ACTIVE WEAR', '티셔츠': 'T-SHIRT', '바지': 'PANTS', '원피스': 'ONE PIECE',
        '패딩': 'DOWN JACKET', '자켓': 'JACKET', '재킷': 'JACKET', '가방': 'BAG', '모자': 'CAP', '양말': 'SOCKS', '이불': 'BEDDING',
        '캠핑': 'CAMPING', '의자': 'CHAIR', '테이블': 'TABLE', '식탁': 'DINING TABLE', '조명': 'LIGHTING', '화장품': 'COSMETICS'}


def eng_title(t, name, category):
    if t.get('brand_en'):
        return t['brand_en'].upper()
    for k, v in _ENG.items():
        if k in (name or '') or k in (category or ''):
            return v
    return 'NEW ARRIVAL'


BASE_CSS = r"""
.tc{max-width:{{ W }}px;margin:0 auto;background:#fff;color:#222;font-family:{{ FB[1]|safe }},{{ fallback|safe }};font-size:{{ F.body }}px;line-height:1.7;word-break:keep-all;overflow-wrap:{{ 'anywhere' if F.wrap else 'break-word' }}}
.tc *{box-sizing:border-box}.tc img{display:block;width:100%;height:auto;margin:0}
.tc .tt{font-family:{{ FT[1]|safe }},{{ fallback|safe }}}
.tc .ac{color:var(--accent)}
.tc .sec{padding:52px 40px}
.tc .sec h2{text-align:center;font-size:{{ F.title - 4 }}px;margin:0 0 24px;line-height:1.4}
.tc table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:15px}
.tc th,.tc td{border-bottom:1px solid #e5e5e5;padding:12px 6px;text-align:center}
.tc thead th{background:var(--cream);font-weight:700}
.tc .info th{width:28%;text-align:left;background:var(--cream);padding-left:16px}.tc .info td{text-align:left;padding-left:16px}
.tc .note{font-size:13px;color:#888;text-align:center;margin-top:12px}
.tc .colors .row{display:flex;flex-wrap:wrap;justify-content:center;gap:22px}
.tc .sw{width:130px;text-align:center;font-size:15px}.tc .sw i{display:block;width:60px;height:60px;border-radius:50%;margin:0 auto 8px;border:1px solid #ddd}
.tc .sw img{width:130px;height:130px;object-fit:cover;border-radius:10px;margin:0 0 8px}
.tc .care ol{margin:0;padding-left:22px;color:#555}.tc .care li{margin:0 0 10px}
.tc .notice{background:#fafafa;font-size:14px;color:#777;padding:30px 40px}.tc .notice ul{margin:0;padding-left:18px}
.tc .canva img{display:block;width:100%}
{% if F.hero_box %}[data-sec=hero] img{object-fit:contain!important;background:var(--cream)}{% endif %}
"""

COMMON_TAIL = r"""
{% if colors %}<div class="sec colors" data-sec="colors"><h2 class="tt">{{ lab_color }}</h2><div class="row">
  {% for c in colors %}<div class="sw">{% if color_imgs.get(c) %}<img src="{{ color_imgs[c] }}" alt="{{ c }}">{% elif swatch.get(c) %}<i style="background:{{ swatch[c] }}"></i>{% endif %}{{ c }}</div>{% endfor %}</div></div>{% endif %}
{% if details %}<div data-sec="detail">{% for d in details %}<img src="{{ d }}" alt="{{ name }} 상세 {{ loop.index }}">{% endfor %}</div>{% endif %}
{{ cv('before_size') }}
{% if size or info %}<div class="sec" data-sec="info"><h2 class="tt">{{ lab_info }}</h2>
  {% if size %}<table><thead><tr>{% for h in size[0] %}<th>{{ h }}</th>{% endfor %}</tr></thead><tbody>{% for r in size[1] %}<tr>{% for c in r %}<td>{{ c }}</td>{% endfor %}</tr>{% endfor %}</tbody></table>
  <p class="note">* 측정 방법에 따라 1~2cm 차이가 있을 수 있어요.</p>{% endif %}
  {% if info %}<table class="info" style="margin-top:{{ 22 if size else 0 }}px">{% for k, v in info %}<tr><th>{{ k }}</th><td>{{ v }}</td></tr>{% endfor %}</table>{% endif %}</div>{% endif %}
{% if care %}<div class="sec care" data-sec="care" style="background:var(--cream)"><h2 class="tt">{{ t.care_title }}</h2><ol>{% for c in care %}<li>{{ c }}</li>{% endfor %}</ol></div>{% endif %}
{% if notice %}<div class="notice" data-sec="notice"><ul>{% for n in notice %}<li>{{ n }}</li>{% endfor %}</ul></div>{% endif %}
{{ cv('bottom') }}
"""

HEAD = r"""{% set FT = fonts[t.font_title] %}{% set FB = fonts[t.font_body] %}
<div class="sd tc t-{{ tid }}" style="--accent:{{ t.accent }};--cream:{{ t.cream }}">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family={{ FT[2] }}{% if t.font_body != t.font_title %}&family={{ FB[2] }}{% endif %}&display=swap">
{% macro cv(k) %}{% if canva.get(k) %}<div class="canva" data-sec="canva-{{ k }}">{% for u in canva[k] %}<img src="{{ u }}" alt="">{% endfor %}</div>{% endif %}{% endmacro %}
"""

TEMPLATES = {
    # ───────── 체크포인트: 식탁 테이블 · 다운재킷 구성
    'checkpoint': HEAD + r"""<style>""" + BASE_CSS + r"""
.t-checkpoint .cover{text-align:center;padding:60px 40px 36px}
.t-checkpoint .cover .small{font-size:15px;letter-spacing:3px;color:#777;margin:0 0 6px}
.t-checkpoint .cover .eng{font-size:{{ 58 if eng|length <= 12 else 44 }}px;line-height:1.05;letter-spacing:1px;margin:0 0 18px;color:var(--accent);font-weight:800}
.t-checkpoint .cover h1{font-size:{{ F.title - 4 }}px;line-height:1.5;margin:0;font-weight:700}
.t-checkpoint .cover-p img{aspect-ratio:4/5;object-fit:cover}
.t-checkpoint .toc{background:var(--cream);padding:52px 40px}
.t-checkpoint .toc h2{text-align:center;font-size:{{ F.title - 4 }}px;letter-spacing:3px;margin:0 0 26px;color:var(--accent)}
.t-checkpoint .toc .g{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.t-checkpoint .toc .c{background:#fff;border-radius:14px;padding:20px 18px}
.t-checkpoint .toc .n{display:inline-block;background:var(--accent);color:#fff;border-radius:6px;padding:2px 10px;font-size:14px;font-weight:700}
.t-checkpoint .toc b{display:block;font-size:{{ F.body + 2 }}px;margin-top:10px}
.t-checkpoint .pt .hd{text-align:center;padding:56px 40px 30px}
.t-checkpoint .pt .lab{font-size:15px;letter-spacing:3px;color:var(--accent);font-weight:700;margin:0 0 10px}
.t-checkpoint .pt h3{font-size:{{ F.title - 2 }}px;margin:0 0 12px;line-height:1.4}
.t-checkpoint .pt p{margin:0;color:#666}
.t-checkpoint .pt img{aspect-ratio:1/1;object-fit:cover}
</style>
{{ cv('top') }}
<div data-sec="hero"><div class="cover qa-big"><p class="small">{{ t.eyebrow or category }}</p><p class="eng tt">{{ eng }}</p><h1 class="tt">{{ head1 }}{% if head2 %}<br>{{ head2 }}{% endif %}</h1></div>
  {% if ph.cover %}<div class="cover-p"><img src="{{ ph.cover }}" alt="{{ name }}"></div>{% endif %}</div>
{% if points %}<div class="toc" data-sec="points"><h2 class="tt">CHECK POINT</h2><div class="g">
  {% for pt in points %}<div class="c"><span class="n">{{ '%02d' % loop.index }}</span><b class="tt">{{ pt.title }}</b></div>{% endfor %}</div></div>{% endif %}
{% for pt in points %}{% set k = 'p' ~ loop.index %}<div class="pt" data-sec="point{{ loop.index }}"><div class="hd"><p class="lab">CHECK POINT {{ '%02d' % loop.index }}</p>
  <h3 class="tt">{{ pt.title }}</h3>{% if pt.desc %}<p>{{ pt.desc }}</p>{% endif %}</div>{% if ph[k] %}<img src="{{ ph[k] }}" alt="">{% endif %}</div>{% endfor %}
{{ cv('mid') }}
""" + COMMON_TAIL + "</div>",

    # ───────── N번째 포인트: 공기청정기 구성
    'nthpoint': HEAD + r"""<style>""" + BASE_CSS + r"""
.t-nthpoint .cover{text-align:center;padding:60px 40px 30px;background:linear-gradient(180deg,var(--cream),#fff)}
.t-nthpoint .cover .lead{color:var(--accent);font-weight:700;font-size:{{ F.body + 3 }}px;margin:0 0 10px}
.t-nthpoint .cover h1{font-size:{{ F.title + 4 }}px;line-height:1.35;margin:0 0 14px}
.t-nthpoint .cover .sub{color:#5a616b;margin:0}
.t-nthpoint .cover-p{padding:0 40px 40px;background:#fff}.t-nthpoint .cover-p img{border-radius:20px;aspect-ratio:1/1;object-fit:cover}
.t-nthpoint .diff{padding:50px 40px;background:var(--cream)}
.t-nthpoint .diff h2{text-align:center;font-size:{{ F.title - 4 }}px;margin:0 0 22px}
.t-nthpoint .diff li{list-style:none;background:#fff;border-radius:12px;padding:14px 18px;margin:0 0 10px;font-weight:700}
.t-nthpoint .diff li::before{content:'✓';color:var(--accent);margin-right:10px}
.t-nthpoint .diff ul{margin:0;padding:0}
.t-nthpoint .pt{padding:56px 40px 0;text-align:center}
.t-nthpoint .pt .nth{color:var(--accent);font-weight:700;font-size:{{ F.body }}px;margin:0 0 8px}
.t-nthpoint .pt h3{font-size:{{ F.title }}px;line-height:1.4;margin:0 0 12px}
.t-nthpoint .pt p{color:#5a616b;margin:0 0 26px}
.t-nthpoint .pt img{border-radius:20px;aspect-ratio:4/3;object-fit:cover}
.t-nthpoint .big{text-align:center;padding:60px 40px;background:var(--cream)}
.t-nthpoint .big .num{font-size:96px;font-weight:800;color:var(--accent);line-height:1}
.t-nthpoint .big p{margin:12px 0 0;color:#5a616b}
</style>
{{ cv('top') }}
<div data-sec="hero"><div class="cover"><p class="lead">{{ t.eyebrow or concept }}</p><h1 class="tt">{{ head1 }}{% if head2 %}<br>{{ head2 }}{% endif %}</h1>
  {% if colors %}<p class="sub">{{ colors|length }}가지 색상 ({{ colors|join(', ') }})</p>{% endif %}</div>
  {% if ph.cover %}<div class="cover-p"><img src="{{ ph.cover }}" alt="{{ name }}"></div>{% endif %}</div>
{% if points %}<div class="diff" data-sec="points"><h2 class="tt">무엇이 다른가요?</h2><ul>{% for pt in points %}<li>{{ pt.title }}</li>{% endfor %}</ul></div>{% endif %}
{% for pt in points %}{% set k = 'p' ~ loop.index %}<div class="pt" data-sec="point{{ loop.index }}"><p class="nth">{{ nth[loop.index0] }} 포인트</p>
  <h3 class="tt">{{ pt.title }}</h3>{% if pt.desc %}<p>{{ pt.desc }}</p>{% else %}<p></p>{% endif %}{% if ph[k] %}<img src="{{ ph[k] }}" alt="">{% endif %}</div>{% endfor %}
{% if big %}<div class="big qa-big" data-sec="big"><div class="num tt">{{ big[0] }}</div>{% if big[1] %}<p>{{ big[1] }}</p>{% endif %}</div>{% endif %}
{{ cv('mid') }}
""" + COMMON_TAIL + "</div>",

    # ───────── 문제 해결형: 캠핑체어 구성
    'problem': HEAD + r"""<style>""" + BASE_CSS + r"""
.t-problem .q{padding:64px 40px 40px;text-align:center;background:var(--cream)}
.t-problem .q .ask{font-size:{{ F.title - 4 }}px;line-height:1.5;margin:0 0 18px;font-weight:700}
.t-problem .q .ans{font-size:{{ F.body + 2 }}px;color:#555;margin:0}
.t-problem .q .ans b{color:var(--accent)}
.t-problem .cover-p img{aspect-ratio:4/5;object-fit:cover}
.t-problem .hero2{text-align:center;padding:50px 40px}
.t-problem .hero2 .num{font-size:88px;font-weight:800;color:var(--accent);line-height:1;margin:0 0 6px}
.t-problem .hero2 h1{font-size:{{ F.title - 2 }}px;margin:10px 0 0}
.t-problem .icons{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;padding:0 40px 50px}
.t-problem .icons div{background:var(--cream);border-radius:14px;padding:22px 10px;text-align:center;font-weight:700}
.t-problem .icons i{display:block;font-style:normal;font-size:30px;margin-bottom:6px;color:var(--accent)}
.t-problem .why{background:var(--accent);color:#fff;text-align:center;padding:40px}
.t-problem .why h2{margin:0;font-size:{{ F.title - 4 }}px;color:#fff}
.t-problem .pt{display:flex;flex-direction:column}
.t-problem .pt img{aspect-ratio:4/3;object-fit:cover}
.t-problem .pt .bx{padding:30px 40px 46px}
.t-problem .pt .n{color:var(--accent);font-weight:800;font-size:{{ F.body + 2 }}px}
.t-problem .pt h3{font-size:{{ F.title - 6 }}px;margin:6px 0 8px}
.t-problem .pt p{margin:0;color:#666}
</style>
{{ cv('top') }}
<div data-sec="hero"><div class="q"><p class="ask tt">{{ ask }}</p><p class="ans">{{ answer_a }} <b>{{ answer_b }}</b></p></div>
  {% if ph.cover %}<div class="cover-p"><img src="{{ ph.cover }}" alt="{{ name }}"></div>{% endif %}</div>
<div data-sec="intro"><div class="hero2 qa-big">{% if big %}<div class="num tt">{{ big[0] }}</div>{% endif %}<h1 class="tt">{{ name }}</h1></div>
  {% if points %}<div class="icons">{% for pt in points[:3] %}<div><i>{{ ['◎', '◆', '✦'][loop.index0] }}</i>{{ pt.title }}</div>{% endfor %}</div>{% endif %}</div>
{% if points %}<div class="why" data-sec="why" data-dark-ok><h2 class="tt">왜 {{ name_short }}일까요?</h2></div>
{% for pt in points %}{% set k = 'p' ~ loop.index %}<div class="pt" data-sec="point{{ loop.index }}">{% if ph[k] %}<img src="{{ ph[k] }}" alt="">{% endif %}
  <div class="bx"><span class="n">{{ loop.index }}.</span><h3 class="tt">{{ pt.title }}</h3>{% if pt.desc %}<p>{{ pt.desc }}</p>{% endif %}</div></div>{% endfor %}{% endif %}
{{ cv('mid') }}
""" + COMMON_TAIL + "</div>",
    # ───────── 라벤더 프레임: 요가 집업 자켓 + 부츠컷 팬츠 (사장님 캔바)
    'lavender': HEAD + r"""<style>""" + BASE_CSS + r"""
.t-lavender{background:linear-gradient(180deg,var(--cream) 0,#fff 420px)}
.t-lavender .cover{text-align:center;padding:62px 40px 26px}
.t-lavender .cover h1{font-size:{{ F.title + 8 }}px;line-height:1.3;margin:0;color:var(--accent);font-weight:800;letter-spacing:-.5px}
.t-lavender .rule{display:flex;align-items:center;justify-content:center;gap:12px;margin:22px auto 0;color:#555;font-size:{{ F.body - 1 }}px;max-width:640px}
.t-lavender .rule i{flex:1;height:2px;background:var(--accent);opacity:.45;position:relative}
.t-lavender .rule i::after{content:'';position:absolute;top:-4px;width:10px;height:10px;border-radius:50%;background:var(--accent)}
.t-lavender .rule i:first-child::after{right:-2px}.t-lavender .rule i:last-child::after{left:-2px}
.t-lavender .frame{margin:30px 40px 46px;padding:10px;border-radius:22px;background:var(--cream);border:3px solid var(--accent);box-shadow:0 10px 26px rgba(80,60,140,.12);position:relative}
.t-lavender .frame img{border-radius:14px;aspect-ratio:4/5;object-fit:cover}
.t-lavender .frame .tag{position:absolute;top:-15px;left:50%;transform:translateX(-50%);background:#fff;color:var(--accent);border:2px solid var(--accent);border-radius:999px;padding:2px 16px;font-size:13px;font-weight:800;letter-spacing:2px}
.t-lavender .chips{display:flex;flex-wrap:wrap;justify-content:center;gap:10px;padding:0 40px 46px}
.t-lavender .chips span{background:#fff;border:1.5px solid var(--accent);color:#4b3f72;border-radius:999px;padding:8px 18px;font-weight:700;font-size:{{ F.body - 1 }}px}
.t-lavender .pt{text-align:center;padding:50px 0 6px}
.t-lavender .pt .pill{display:inline-block;background:var(--accent);color:#fff;border-radius:999px;padding:5px 18px;font-size:14px;font-weight:800;letter-spacing:1px}
.t-lavender .pt h3{font-size:{{ F.title - 2 }}px;margin:16px 40px 8px;line-height:1.4}
.t-lavender .pt p{margin:0 40px;color:#666}
.t-lavender .pt .frame{margin-top:26px}
</style>
{{ cv('top') }}
<div data-sec="hero"><div class="cover"><h1 class="tt">{{ head1 }}{% if head2 %}<br>{{ head2 }}{% endif %}</h1>
  {% if sub %}<div class="rule"><i></i><span>{{ sub }}</span><i></i></div>{% endif %}</div>
  {% if ph.cover %}<div class="frame"><span class="tag">{{ eng }}</span><img src="{{ ph.cover }}" alt="{{ name }}"></div>{% endif %}</div>
{% if points %}<div data-sec="points"><div class="chips">{% for pt in points %}<span>{{ pt.title }}</span>{% endfor %}</div></div>{% endif %}
{% for pt in points %}{% set k = 'p' ~ loop.index %}<div class="pt" data-sec="point{{ loop.index }}"><span class="pill">POINT {{ '%02d' % loop.index }}</span>
  <h3 class="tt">{{ pt.title }}</h3>{% if pt.desc %}<p>{{ pt.desc }}</p>{% endif %}
  {% if ph[k] %}<div class="frame"><img src="{{ ph[k] }}" alt=""></div>{% else %}<div style="height:40px"></div>{% endif %}</div>{% endfor %}
{{ cv('mid') }}
""" + COMMON_TAIL + "</div>",

    # ───────── 블랙 민트 스포츠: 운동화 상세페이지
    'blacksport': HEAD + r"""<style>""" + BASE_CSS + r"""
.t-blacksport .dk{background:#0b0b0d;color:#fff}
.t-blacksport .cover img{aspect-ratio:4/5;object-fit:cover}
.t-blacksport .band{padding:34px 40px 30px;text-align:center}
.t-blacksport .band .eb{color:var(--accent);font-weight:700;font-size:{{ F.body + 2 }}px;margin:0 0 8px}
.t-blacksport .band h1{font-size:{{ F.title + 10 }}px;line-height:1.2;margin:0;font-weight:900;color:#fff}
.t-blacksport .chev{display:flex;gap:6px;justify-content:center;padding:6px 0 34px}
.t-blacksport .chev b{width:58px;height:40px;background:linear-gradient(90deg,#0b0b0d,var(--accent));clip-path:polygon(0 0,62% 0,100% 50%,62% 100%,0 100%,38% 50%)}
.t-blacksport .why{display:flex;align-items:stretch}
.t-blacksport .why .ph{width:64%}.t-blacksport .why .ph img{height:100%;aspect-ratio:3/4;object-fit:cover}
.t-blacksport .why .side{width:36%;padding:40px 22px;display:flex;flex-direction:column;justify-content:space-between}
.t-blacksport .why .vt{writing-mode:vertical-rl;font-size:{{ F.title + 6 }}px;font-weight:900;letter-spacing:6px;margin:0 auto;color:#fff;max-height:380px}
.t-blacksport .why ul{margin:20px 0 0;padding:0;list-style:none}
.t-blacksport .why li{border-left:3px solid var(--accent);padding:4px 0 4px 12px;margin:0 0 14px;font-size:{{ F.body }}px;color:#e9e9e9}
.t-blacksport .feat{padding:50px 26px 0;text-align:center}
.t-blacksport .feat .eb{color:var(--accent);margin:0 0 6px;font-weight:700}
.t-blacksport .feat h2{font-size:{{ F.title }}px;margin:0 0 30px;color:#fff;font-weight:900}
.t-blacksport .feat .g{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.t-blacksport .feat .c p{color:#d6d6d6;font-size:{{ F.body - 1 }}px;margin:0 0 6px;min-height:48px}
.t-blacksport .feat .c b{display:block;color:var(--accent);font-size:{{ F.body + 2 }}px;margin:0 0 16px}
.t-blacksport .feat .c img{aspect-ratio:1/1;object-fit:cover;border-radius:4px}
.t-blacksport .feat .c i{display:block;width:12px;height:12px;border-radius:50%;background:var(--accent);margin:0 auto 10px}
.t-blacksport .big{padding:46px 40px 50px;text-align:center}
.t-blacksport .big h3{font-size:{{ F.title - 2 }}px;color:#fff;margin:0 0 8px}
.t-blacksport .big p{color:#cfcfcf;margin:0 0 24px}
.t-blacksport .big img{aspect-ratio:4/3;object-fit:cover;border-radius:6px}
.t-blacksport thead th{background:var(--accent)!important;color:#0b0b0d}
</style>
{{ cv('top') }}
<div data-sec="hero" class="dk" data-dark-ok>{% if ph.cover %}<div class="cover"><img src="{{ ph.cover }}" alt="{{ name }}"></div>{% endif %}
  <div class="band"><p class="eb">{{ concept or category }}</p><h1 class="tt">{{ head1 }}{% if head2 %}<br>{{ head2 }}{% endif %}</h1></div>
  <div class="chev">{% for i in range(6) %}<b></b>{% endfor %}</div></div>
{% if points %}<div data-sec="why" class="dk why" data-dark-ok>{% if ph.intro %}<div class="ph"><img src="{{ ph.intro }}" alt=""></div>{% endif %}
  <div class="side"><div class="vt tt">{{ name_short }}</div><ul>{% for pt in points %}<li>{{ pt.title }}</li>{% endfor %}</ul></div></div>
<div data-sec="points" class="dk feat" data-dark-ok><p class="eb">{{ sub or '디테일부터 다른' }}</p><h2 class="tt">{{ name_short }}</h2>
  <div class="g">{% for pt in points[:3] %}{% set k = 'p' ~ loop.index %}<div class="c"><p>{{ pt.desc or '' }}</p><b>{{ pt.title }}</b><i></i>{% if ph[k] %}<img src="{{ ph[k] }}" alt="">{% endif %}</div>{% endfor %}</div></div>
{% if points|length > 3 %}{% set pt = points[3] %}<div data-sec="point4" class="dk big" data-dark-ok><h3 class="tt">{{ pt.title }}</h3>{% if pt.desc %}<p>{{ pt.desc }}</p>{% endif %}{% if ph.p4 %}<img src="{{ ph.p4 }}" alt="">{% endif %}</div>{% endif %}
<div class="dk" data-dark-ok data-sec="gap" style="height:40px"></div>{% endif %}
{{ cv('mid') }}
""" + COMMON_TAIL + "</div>",

    # ───────── 따뜻한 노랑: 침구 상세페이지
    'warmfamily': HEAD + r"""<style>""" + BASE_CSS + r"""
.t-warmfamily .cover{text-align:center;padding:62px 40px 0;background:linear-gradient(180deg,var(--cream),#fffdf7)}
.t-warmfamily .cover .eb{font-size:{{ F.body + 3 }}px;color:#444;margin:0 0 10px}
.t-warmfamily .cover h1{font-size:{{ F.title + 14 }}px;line-height:1.15;margin:0 0 28px;color:var(--accent);font-weight:900;letter-spacing:-1px}
.t-warmfamily .cover img{aspect-ratio:1/1;object-fit:cover;border-radius:18px 18px 0 0}
.t-warmfamily .whyq{padding:58px 52px;background:linear-gradient(180deg,#fffdf7,var(--cream));text-align:center}
.t-warmfamily .whyq h2{font-size:{{ F.title - 2 }}px;line-height:1.4;margin:0 0 30px}
.t-warmfamily .whyq li{list-style:none;background:#fff;border-radius:999px;padding:16px 22px;margin:0 0 12px;font-weight:700;box-shadow:0 2px 8px rgba(0,0,0,.05)}
.t-warmfamily .whyq ul{margin:0;padding:0}
.t-warmfamily .pt{text-align:center;padding:56px 40px 10px}
.t-warmfamily .pt .num{display:inline-block;width:58px;height:58px;line-height:58px;border-radius:50%;background:#f8c9a8;color:#fff;font-weight:800;font-size:22px}
.t-warmfamily .pt h3{font-size:{{ F.title - 2 }}px;margin:18px 0 22px;line-height:1.35}
.t-warmfamily .pt img{border-radius:16px;aspect-ratio:4/3;object-fit:cover}
.t-warmfamily .pt p{margin:22px 0 30px;color:#555}
.t-warmfamily .qa{padding:52px 48px}
.t-warmfamily .qa .eb{text-align:center;font-weight:800;margin:0}
.t-warmfamily .qa h2{margin:2px 0 26px}
.t-warmfamily .qa b{display:block;font-size:{{ F.body + 3 }}px;margin:18px 0 10px}
.t-warmfamily .qa .a{background:#f1efd2;border-radius:14px;padding:16px 22px;color:#444}
</style>
{{ cv('top') }}
<div data-sec="hero"><div class="cover"><p class="eb">{{ concept or sub or category }}</p><h1 class="tt">{{ head1 }}{% if head2 %}<br>{{ head2 }}{% endif %}</h1>
  {% if ph.cover %}<img src="{{ ph.cover }}" alt="{{ name }}">{% endif %}</div></div>
{% if recs or points %}<div class="whyq" data-sec="why"><h2 class="tt">왜 {{ name_short }}{{ josa }}<br>할까요?</h2><ul>{% for r in (recs or points|map(attribute='title')|list) %}<li>{{ r }}</li>{% endfor %}</ul></div>{% endif %}
{% for pt in points %}{% set k = 'p' ~ loop.index %}<div class="pt" data-sec="point{{ loop.index }}"><span class="num">{{ '%02d' % loop.index }}</span>
  <h3 class="tt">{{ pt.title }}</h3>{% if ph[k] %}<img src="{{ ph[k] }}" alt="">{% endif %}{% if pt.desc %}<p>{{ pt.desc }}</p>{% else %}<p></p>{% endif %}</div>{% endfor %}
{{ cv('mid') }}
""" + COMMON_TAIL.replace("{% if notice %}", r"""{% if qa %}<div class="qa" data-sec="qa"><p class="eb ac">Q&amp;A</p><h2 class="tt">구매 전 확인해 주세요</h2>
  {% for q, a in qa %}<b class="tt">Q{{ loop.index }}. {{ q }}</b><div class="a">{{ a }}</div>{% endfor %}</div>{% endif %}
{% if notice %}""") + "</div>",

    # ───────── 크림 아치 폴라로이드: 아동복 상세페이지
    'arch': HEAD + r"""<style>""" + BASE_CSS + r"""
.t-arch{background:var(--cream)}
.t-arch .arch{margin:46px 40px 0;border:2px solid #cbbdb5;border-bottom:0;border-radius:300px 300px 0 0;padding:44px 30px 34px;text-align:center}
.t-arch .by{font-size:14px;color:var(--accent);font-weight:700;letter-spacing:1px;margin:0 0 14px}
.t-arch .arch .sm{font-size:{{ F.body + 3 }}px;color:#6d5f57;margin:0 0 10px}
.t-arch .arch h1{font-size:{{ F.title + 8 }}px;line-height:1.3;margin:0;font-weight:500;color:#4a3f39}
.t-arch .arch h2{font-size:{{ F.title }}px;font-weight:500;margin:0;color:#4a3f39}
.t-arch .pol{background:#fff;padding:12px 12px 16px;box-shadow:0 8px 20px rgba(60,40,30,.15)}
.t-arch .pol img{aspect-ratio:1/1;object-fit:cover}
.t-arch .duo{display:flex;gap:22px;padding:30px 46px 50px}
.t-arch .duo .pol{flex:1}.t-arch .duo .pol:first-child{transform:rotate(-3deg)}.t-arch .duo .pol:last-child{transform:rotate(3deg);margin-top:40px}
.t-arch .line{display:flex;gap:18px;padding:28px 46px 20px;align-items:flex-start}
.t-arch .line .pol{flex:1;position:relative}.t-arch .line .pol:nth-child(2){margin-top:44px}
.t-arch .rib{position:absolute;left:-8px;bottom:-14px;background:#fff;border-left:16px solid #b9a59c;padding:4px 14px;font-weight:700;font-size:14px;color:#4a3f39;box-shadow:0 2px 6px rgba(0,0,0,.1);letter-spacing:1px}
.t-arch .box{margin:34px 46px 50px;border:1.5px solid #cbbdb5;padding:22px 26px;text-align:center;color:#5d514a;background:#fbf9f6}
.t-arch .pt{padding:0 46px 40px;text-align:center}
.t-arch .pt .n{color:var(--accent);font-weight:800;letter-spacing:2px;font-size:14px}
.t-arch .pt h3{font-size:{{ F.title - 4 }}px;font-weight:600;margin:8px 0 8px;color:#4a3f39}
.t-arch .pt p{margin:0 0 18px;color:#6d5f57}
.t-arch .pt .pol{margin:0 30px}
.t-arch thead th{background:#cdbcb5!important;color:#3d332e}
.t-arch .sec,.t-arch .care{background:var(--cream)!important}
</style>
{{ cv('top') }}
<div data-sec="hero"><div class="arch">{% if t.brand %}<p class="by">by {{ t.brand }}</p>{% endif %}<p class="sm">{{ concept or sub or category }}</p>
  <h1 class="tt">{{ head1 }}</h1>{% if head2 %}<h2 class="tt">{{ head2 }}</h2>{% endif %}</div>
  {% if ph.cover %}<div class="duo"><div class="pol"><img src="{{ ph.cover }}" alt="{{ name }}"></div>{% if ph.intro %}<div class="pol"><img src="{{ ph.intro }}" alt=""></div>{% endif %}</div>{% endif %}</div>
{% if lineup %}<div data-sec="lineup"><div class="arch"><h2 class="tt">{{ '컬러 라인업' if colors else '포인트 한눈에' }}</h2></div>
  <div class="line">{% for lab, img in lineup[:3] %}<div class="pol"><img src="{{ img }}" alt="{{ lab }}"><span class="rib">{{ lab }}</span></div>{% endfor %}</div>
  {% if sub %}<div class="box">{{ sub }}</div>{% else %}<div style="height:40px"></div>{% endif %}</div>{% endif %}
{% for pt in points %}{% set k = 'p' ~ loop.index %}<div class="pt" data-sec="point{{ loop.index }}"><p class="n">POINT {{ '%02d' % loop.index }}</p><h3 class="tt">{{ pt.title }}</h3>
  {% if pt.desc %}<p>{{ pt.desc }}</p>{% endif %}{% if ph[k] %}<div class="pol" style="transform:rotate({{ [-2, 2, -1, 1][loop.index0] }}deg)"><img src="{{ ph[k] }}" alt=""></div>{% endif %}</div>{% endfor %}
{{ cv('mid') }}
""" + COMMON_TAIL + "</div>",
}

_env = Environment(autoescape=select_autoescape(default=True, default_for_string=True))
_compiled = {k: _env.from_string(v) for k, v in TEMPLATES.items()}
NTH = ['첫번째', '두번째', '세번째', '네번째', '다섯번째', '여섯번째']


def render(ctx, tid):
    t = clean(ctx.get('t') or {})
    t['accent'] = t['accent'] or INFO[tid]['accent']
    t['cream'] = t['cream'] or INFO[tid]['cream']
    copy = ctx.get('copy') or {}
    feats = ctx.get('feats') or []
    pts = [x if isinstance(x, dict) else {'title': str(x), 'desc': ''} for x in (copy.get('points') or [])]
    pts = [{'title': str(x.get('title') or ''), 'desc': str(x.get('desc') or '')} for x in pts if x.get('title')]
    pts = (pts or [{'title': f, 'desc': ''} for f in feats])[:4]
    from .coupang_std import clean_text as _ok   # v117: 쿠팡 기준 금지 표현은 템플릿에 넣기 전에 뺌 (AI 없이)
    pts = [{'title': _ok(x['title']), 'desc': _ok(x['desc'])} for x in pts]
    pts = [x for x in pts if x['title']]
    name = ctx['name']
    h1, h2 = _two_lines(_ok(copy.get('headline')) or name)
    care = [x.strip() for x in (t['care'] or '').splitlines() if x.strip()] or CARE_DEFAULT.get(ctx.get('category') or '', CARE_GENERIC)
    big = big_number([name] + feats + [p.get('title', '') + ' ' + p.get('desc', '') for p in pts])
    short = (ctx.get('category') or name.split()[0] if name else '이 상품')[:12]
    if tid in ('lavender', 'blacksport', 'warmfamily', 'arch') and ctx.get('keyword'):
        short = _ok(ctx['keyword'])[:12] or short   # v117: 새 템플릿은 카테고리 대신 상품 키워드
    first = pts[0]['title'] if pts else '꼭 필요한 기능'
    colors = ctx.get('colors') or []
    imgs = ctx['imgs'] or []
    cimg = ctx.get('color_imgs') or {}
    lineup = [(c, cimg.get(c) or imgs[(i + 1) % len(imgs)]) for i, c in enumerate(colors)] if (colors and imgs) else \
             [(p['title'][:10], imgs[(i + 1) % len(imgs)]) for i, p in enumerate(pts[:3])] if imgs else []
    info = dict(ctx.get('info') or [])
    qa = []      # 상품 정보에 실제로 있는 것만 (지어낸 답 없음)
    if colors:
        qa.append(('색상은 어떤 게 있나요?', ', '.join(colors) + ' 중에서 고를 수 있어요. 모니터에 따라 색이 조금 달라 보일 수 있어요.'))
    if info.get('사이즈'):
        qa.append(('사이즈는 어떻게 되나요?', info['사이즈'] + (' · 아래 사이즈표를 확인해 주세요.' if ctx.get('size') else '')))
    if info.get('소재'):
        qa.append(('소재는 무엇인가요?', info['소재']))
    if care:
        qa.append(('관리는 어떻게 하나요?', care[0]))
    last = (short or ' ')[-1]
    josa = '여야' if ('가' <= last <= '힣' and (ord(last) - 0xAC00) % 28 == 0) else '이어야'
    return _compiled[tid].render(
        sub=_ok(copy.get('sub') or ''), recs=[_ok(x) for x in (copy.get('recommend_for') or []) if _ok(x)][:5], josa=josa, qa=qa[:4], lineup=lineup,
        tid=tid, t=t, fonts=FONTS, fallback=FALLBACK, W=ctx['W'], F=ctx['F'], canva=ctx.get('canva') or {}, name=name, name_short=short,
        category=ctx.get('category') or '', head1=h1, head2=h2, eng=eng_title(t, name, ctx.get('category')), concept=copy.get('concept') or '',
        ph=assign_photos(ctx['imgs'], ctx.get('pick')), points=pts, nth=NTH, big=big,
        ask=copy.get('problem') or f"{short}, 이런 점이 아쉬우셨나요?", answer_a=f"{first},", answer_b=f"{short}로 해결하세요.",
        colors=ctx.get('colors') or [], color_imgs=ctx.get('color_imgs') or {}, swatch=ctx.get('swatch') or {}, details=ctx.get('details') or [],
        size=ctx.get('size'), info=ctx.get('info') or [], care=care, notice=ctx.get('notice') or [],
        lab_color='COLOR' if tid == 'checkpoint' else '색상', lab_info='INFORMATION' if tid == 'checkpoint' else '상품 정보')
