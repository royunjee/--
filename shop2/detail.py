"""상세페이지 자동 제작 → 자동 검수 → (실패 시) 자동 수정·재렌더링 → 통과한 것만 '완성'. 무료 (크롬 헤드리스로 검수).
- 사진 중심 흰 배경 쇼핑몰 레이아웃, 카테고리(요가복·필라테스복·운동바지)별 고정 순서
- 메인 사진 · 상세 사진 · 색상 · 사이즈표 · 상품 정보를 자동 배치
- 없는 정보는 만들어내지 않고 '누락'으로 표시 (필수 누락이 있으면 완성 아님)
- 검수: 글자 잘림 · 이미지 비율 · 빈 영역 · 너무 큰/작은 글씨 · 가로 넘침 · 어두운 배경 · 사진 없는 텍스트뿐인 페이지"""
import html as _html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from jinja2 import Environment, select_autoescape

WIDTH = 860
MAX_ATTEMPTS = 4

LAYOUTS = {
    '요가복': {'accent': '#8a7b6f', 'soft': '#f6f2ee', 'order': ['hero', 'points', 'colors', 'detail', 'size', 'info', 'notice'],
             'size_hint': '사이즈, 가슴, 허리, 엉덩이, 총장'},
    '필라테스복': {'accent': '#6f8496', 'soft': '#f0f4f7', 'order': ['hero', 'points', 'colors', 'detail', 'size', 'info', 'notice'],
              'size_hint': '사이즈, 허리, 엉덩이, 허벅지, 총장'},
    '운동바지': {'accent': '#4a5568', 'soft': '#f2f3f5', 'order': ['hero', 'points', 'detail', 'size', 'colors', 'info', 'notice'],
             'size_hint': '사이즈, 허리, 엉덩이, 허벅지, 밑단, 총장'},
}
LAYOUTS['과일'] = {'accent': '#3f7d3a', 'soft': '#f2f8ef', 'order': ['hero', 'points', 'detail', 'info', 'notice'], 'size_hint': '', 'simple': True}
LAYOUTS['생활용품'] = {'accent': '#3b6e8f', 'soft': '#eef5f9', 'order': ['hero', 'points', 'detail', 'colors', 'info', 'notice'], 'size_hint': '', 'simple': True}
DEFAULT_LAYOUT = LAYOUTS['요가복']

# 흔한 색 이름 → 견본 색 (모르는 이름은 색을 지어내지 않고 이름만 표시)
SWATCH = {'블랙': '#1a1a1a', '검정': '#1a1a1a', '화이트': '#ffffff', '흰색': '#ffffff', '아이보리': '#f6f1e4', '크림': '#f3ead6',
          '그레이': '#9a9a9a', '회색': '#9a9a9a', '라이트그레이': '#c9c9c9', '차콜': '#3d3d3d', '네이비': '#1f2a44', '블루': '#2f6db5',
          '스카이블루': '#8ec5ea', '베이지': '#d9c7a7', '브라운': '#7a5236', '카키': '#6b6b45', '올리브': '#6f7240', '그린': '#3f8f5a',
          '민트': '#9fdcc9', '핑크': '#f2a7b8', '라벤더': '#c3b1e1', '퍼플': '#7a4ea3', '레드': '#c8323b', '와인': '#6e1f2e', '버건디': '#6e1f2e',
          '오렌지': '#ef8a3c', '옐로우': '#f2d14b', '머스타드': '#d0a537', '코랄': '#f08070', '모카': '#8b6b55', '피치': '#f6c1a0'}

REQUIRED = [('main', '메인 사진 (1장 이상)'), ('detail', '상세 사진 (2장 이상)'), ('colors', '색상 옵션 (예: 색상=블랙,그레이)'),
            ('size', '사이즈표 (사이즈와 치수 2줄 이상)'), ('material', '소재')]
RECOMMENDED = [('features', '특징 (상품 장점, 쉼표로)')]


# ------------------------------------------------------------------ 입력 정리
def color_names(options):
    for part in (options or '').replace('\n', ';').split(';'):
        if '=' in part:
            k, v = part.split('=', 1)
            if re.search(r'색|컬러|color', k, re.I):
                return list(dict.fromkeys(x.strip() for x in v.split(',') if x.strip()))
    return []


def size_names(options):
    for part in (options or '').replace('\n', ';').split(';'):
        if '=' in part:
            k, v = part.split('=', 1)
            if re.search(r'사이즈|size|치수', k, re.I):
                return list(dict.fromkeys(x.strip() for x in v.split(',') if x.strip()))
    return []


def parse_size_table(text):
    """'사이즈,허리,엉덩이\\nS,60,84\\nM,64,88' (쉼표·탭·| 구분) → (머리줄, [줄...]). 2줄·2칸 미만이면 None."""
    rows = []
    for line in (text or '').splitlines():
        cells = [c.strip() for c in re.split(r'[,\t|]', line) if c.strip()]
        if cells:
            rows.append(cells)
    if len(rows) < 2 or len(rows[0]) < 2:
        return None
    n = len(rows[0])
    body = [r[:n] + [''] * (n - len(r)) for r in rows[1:]]
    return rows[0], body


def parse_color_images(text):
    """'블랙=https://…\\n그레이=https://…' → {'블랙': url}"""
    out = {}
    for line in (text or '').splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            if k.strip() and re.match(r'^https?://', v.strip()):
                out[k.strip()] = v.strip()
    return out


def features_of(p):
    return [w.strip() for w in re.split(r'[,\n]+', p.get('features') or '') if w.strip()][:6]


def check_inputs(p):
    """반환 (필수 누락, 권장 누락)."""
    imgs = p.get('images') or []
    have = {'main': len(imgs) >= 1, 'detail': len(imgs) >= 3 or len(p.get('detail_imgs') or []) >= 2, 'colors': bool(color_names(p.get('options'))),
            'size': parse_size_table(p.get('size_table')) is not None, 'material': bool((p.get('material') or '').strip()),
            'features': bool(features_of(p))}
    req = REQUIRED
    if LAYOUTS.get(p.get('category'), {}).get('simple'):   # 과일·생활용품: 사이즈표·색상·소재 필수 아님
        req = [(k, lab) for k, lab in REQUIRED if k in ('main', 'detail')]
    return [lab for k, lab in req if not have[k]], [lab for k, lab in RECOMMENDED if not have[k]]


# ------------------------------------------------------------------ 렌더링
THEMES = {
    'clean': {'이름': '깔끔형', 'css': ''},
    'mood': {'이름': '감성형', 'css': """
.sd.t-mood{background:#fffdf9}
.sd.t-mood h1,.sd.t-mood h2{font-family:'AppleMyungjo','Nanum Myeongjo','Noto Serif KR','Noto Serif CJK KR',serif;font-weight:700;letter-spacing:-.3px}
.sd.t-mood .hero-img{padding:28px 28px 0}
.sd.t-mood .hero-img img,.sd.t-mood .hero-box{border-radius:20px;overflow:hidden}
.sd.t-mood .detail{padding:0 28px}
.sd.t-mood .detail img{border-radius:16px;margin:18px 0 0}
.sd.t-mood .points{background:#faf6ef}
.sd.t-mood .pt{background:transparent;border-radius:0;border-bottom:1px solid #e6dccd;justify-content:center;text-align:center;flex-direction:column;gap:4px}
.sd.t-mood .pt b{font-size:14px;letter-spacing:2px}
.sd.t-mood .chips span{border:0;background:#f3ece2;color:#6b5b4b}
.sd.t-mood .sub{font-style:italic}"""},
    'minimal': {'이름': '미니멀 베이지 (캔바풍)', 'css': ''},   # v108: tpl_minimal.py — 글꼴·강조색·사진 순서 바꾸기
    'checkpoint': {'이름': '체크포인트 (식탁·다운재킷풍)', 'css': ''},   # v109: tpl_canva.py (캔바에서 모은 구성)
    'nthpoint': {'이름': 'N번째 포인트 (공기청정기풍)', 'css': ''},
    'problem': {'이름': '문제 해결형 (캠핑체어풍)', 'css': ''},
    'lavender': {'이름': '라벤더 프레임 (요가 집업 자켓풍)', 'css': ''},   # v117: 사장님 캔바 디자인 구성
    'blacksport': {'이름': '블랙 민트 스포츠 (운동화풍)', 'css': ''},
    'warmfamily': {'이름': '따뜻한 노랑 (침구풍)', 'css': ''},
    'arch': {'이름': '크림 아치 폴라로이드 (아동복풍)', 'css': ''},
    'sporty': {'이름': '스포티형', 'css': """
.sd.t-sporty .cap{letter-spacing:4px;font-size:14px}
.sd.t-sporty .hero-t{text-align:left;padding:30px 36px 12px}
.sd.t-sporty .hero-t h1{border-left:8px solid var(--accent);padding-left:14px}
.sd.t-sporty .chips{justify-content:flex-start}
.sd.t-sporty .chips span{background:var(--accent);color:#fff;border-radius:6px;border:0}
.sd.t-sporty h2{text-align:left;border-bottom:3px solid var(--accent);padding-bottom:8px}
.sd.t-sporty .cap{text-align:left}
.sd.t-sporty .pt{border-left:6px solid var(--accent);border-radius:6px}
.sd.t-sporty .pt b{font-style:italic;font-size:26px}
.sd.t-sporty thead th{background:var(--accent);color:#fff}"""},
}


TEMPLATE = r"""<div class="sd t-{{ theme }}" style="--accent:{{ L.accent }};--soft:{{ L.soft }};--title:{{ F.title }}px;--body:{{ F.body }}px">
<style>
.sd{max-width:{{ W }}px;margin:0 auto;background:#fff;color:#222;font-family:'Apple SD Gothic Neo','Noto Sans KR','Malgun Gothic',sans-serif;
  font-size:var(--body);line-height:1.65;word-break:keep-all;overflow-wrap:{{ 'anywhere' if F.wrap else 'break-word' }}}
.sd *{box-sizing:border-box}
.sd img{display:block;width:100%;height:auto;margin:0}
.sd section{padding:44px 32px}
.sd .cap{font-size:13px;letter-spacing:3px;color:var(--accent);text-align:center;font-weight:700;margin:0 0 6px}
.sd h2{font-size:calc(var(--title) - 6px);text-align:center;margin:0 0 22px;font-weight:800;line-height:1.35}
.sd .hero-img{background:#fff}
.sd .hero-box{width:100%;aspect-ratio:1/1;display:flex;align-items:center;justify-content:center;background:#fff}
.sd .hero-box img{width:100%;height:100%;object-fit:contain}
.sd .hero-t{padding:30px 32px 10px;text-align:center}
.sd .hero-t h1{font-size:var(--title);margin:0;font-weight:800;line-height:1.35}
.sd .chips{display:flex;flex-wrap:wrap;justify-content:center;gap:8px;margin:16px 0 0}
.sd .chips span{border:1px solid var(--accent);color:var(--accent);border-radius:999px;padding:5px 14px;font-size:14px;font-weight:600}
.sd .points{background:var(--soft)}
.sd .pt{background:#fff;border-radius:14px;padding:20px 22px;margin:12px 0;display:flex;gap:16px;align-items:center}
.sd .pt b{color:var(--accent);font-size:20px;min-width:34px}
.sd .pt span{font-size:calc(var(--body) + 1px);font-weight:600}
.sd .colors .row{display:flex;flex-wrap:wrap;justify-content:center;gap:18px}
.sd .sw{width:140px;text-align:center;font-size:15px;font-weight:600}
.sd .sw i{display:block;width:64px;height:64px;border-radius:50%;margin:0 auto 8px;border:1px solid #ddd}
.sd .sw img{width:140px;height:140px;object-fit:cover;border-radius:12px;margin:0 0 8px}
.sd .detail{padding:0}
.sd .detail img + img{margin-top:0}
.sd table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:15px}
.sd th,.sd td{border:1px solid #e3e3e3;padding:10px 6px;text-align:center}
.sd thead th{background:var(--soft);font-weight:700}
.sd .info th{width:28%;background:var(--soft);text-align:left;padding-left:14px}
.sd .info td{text-align:left;padding-left:14px}
.sd .note{font-size:12.5px;color:#888;text-align:center;margin-top:10px}
.sd .notice{background:#fafafa;font-size:14px;color:#666}
.sd .notice ul{margin:0;padding-left:18px}
.sd .sub{font-size:calc(var(--body) + 1px);color:#666;margin:10px 0 0}
.sd .pt .pd{display:block;font-weight:400;color:#555;font-size:var(--body);margin-top:2px}
{{ theme_css|safe }}
.sd .canva img{display:block;width:100%;height:auto;margin:0}
</style>
{% macro cv(k) %}{% if canva.get(k) %}<div class="canva" data-sec="canva-{{ k }}">{% for u in canva[k] %}<img src="{{ u }}" alt="">{% endfor %}</div>{% endif %}{% endmacro %}
{% set ns = namespace(bs=false, mid=false) %}
{{ cv('top') }}
{% for sec in L.order %}
{% if not ns.mid and sec in ('colors', 'detail', 'size', 'info', 'notice') and loop.index > 1 %}{{ cv('mid') }}{% set ns.mid = true %}{% endif %}
{% if not ns.bs and ((sec == 'size' and size) or (sec == 'info' and not size)) %}{{ cv('before_size') }}{% set ns.bs = true %}{% endif %}
{% if sec == 'hero' and (main or name) %}
<div data-sec="hero">
  {% if main %}<div class="hero-img">{% if F.hero_box %}<div class="hero-box"><img src="{{ main }}" alt="{{ name }}"></div>{% else %}<img src="{{ main }}" alt="{{ name }}">{% endif %}</div>{% endif %}
  <div class="hero-t">{% if category %}<p class="cap">{{ category }}</p>{% endif %}<h1>{{ copy.headline or name }}</h1>
  {% if copy.headline %}<p class="sub">{{ name }}</p>{% elif copy.sub %}<p class="sub">{{ copy.sub }}</p>{% endif %}
  {% if feats %}<div class="chips">{% for f in feats[:3] %}<span>{{ f }}</span>{% endfor %}</div>{% endif %}</div>
</div>
{% elif sec == 'points' and (copy.points or feats) %}
<section class="points" data-sec="points"><p class="cap">POINT</p><h2>{{ copy.concept or '이 상품의 포인트' }}</h2>
  {% if copy.points %}{% for pt in copy.points %}<div class="pt"><b>{{ '%02d' % loop.index }}</b><span>{{ pt.title }}<span class="pd">{{ pt.desc }}</span></span></div>{% endfor %}
  {% else %}{% for f in feats %}<div class="pt"><b>{{ '%02d' % loop.index }}</b><span>{{ f }}</span></div>{% endfor %}{% endif %}</section>
{{ cv('mid') }}{% set ns.mid = true %}
{% elif sec == 'colors' and colors %}
<section class="colors" data-sec="colors"><p class="cap">COLOR</p><h2>색상 {{ colors|length }}가지</h2><div class="row">
  {% for c in colors %}<div class="sw">{% if color_imgs.get(c) %}<img src="{{ color_imgs[c] }}" alt="{{ c }}">{% elif swatch.get(c) %}<i style="background:{{ swatch[c] }}"></i>{% endif %}{{ c }}</div>{% endfor %}
  </div></section>
{% elif sec == 'detail' and details %}
<div class="detail" data-sec="detail">{% for d in details %}<img src="{{ d }}" alt="{{ name }} 상세 {{ loop.index }}">{% endfor %}</div>
{% elif sec == 'size' and size %}
<section data-sec="size"><p class="cap">SIZE</p><h2>사이즈 (cm)</h2>
  <table><thead><tr>{% for h in size[0] %}<th>{{ h }}</th>{% endfor %}</tr></thead>
  <tbody>{% for r in size[1] %}<tr>{% for c in r %}<td>{{ c }}</td>{% endfor %}</tr>{% endfor %}</tbody></table>
  <p class="note">재는 방법에 따라 1~2cm 차이가 있을 수 있어요.</p></section>
{% elif sec == 'info' and info %}
<section class="info" data-sec="info"><p class="cap">INFO</p><h2>상품 정보</h2>
  <table>{% for k, v in info %}<tr><th>{{ k }}</th><td>{{ v }}</td></tr>{% endfor %}</table></section>
{% elif sec == 'notice' and notice %}
<section class="notice" data-sec="notice"><ul>{% for n in notice %}<li>{{ n }}</li>{% endfor %}</ul></section>
{% endif %}
{% endfor %}
{% if not ns.mid %}{{ cv('mid') }}{% endif %}{% if not ns.bs %}{{ cv('before_size') }}{% endif %}
{{ cv('bottom') }}
</div>"""

_env = Environment(autoescape=select_autoescape(default=True, default_for_string=True))
_tpl = _env.from_string(TEMPLATE)
BASE_FIX = {'title': 30, 'body': 16, 'wrap': False, 'hero_box': False, 'drop': [], 'hide': []}


def notice_default():
    return ['모니터 설정에 따라 실제 색상과 조금 다를 수 있어요.']


def render(p, notice_lines=None, fix=None, theme='clean', copy=None):
    F = dict(BASE_FIX, **(fix or {}))
    cat = p.get('category') or ''
    L = LAYOUTS.get(cat, DEFAULT_LAYOUT)
    drop = set(F['drop'])
    imgs = [u for u in (p.get('images') or []) if u not in drop]
    colors = color_names(p.get('options'))
    sizes = size_names(p.get('options'))
    info = [(k, v) for k, v in [('소재', (p.get('material') or '').strip()), ('색상', ', '.join(colors)), ('사이즈', ', '.join(sizes)),
                                 ('제조국', (p.get('origin') or '').strip())] if v]
    order = [s for s in L['order'] if s not in F['hide']]
    theme = theme if theme in THEMES else 'clean'
    if theme in ('minimal', 'checkpoint', 'nthpoint', 'problem', 'lavender', 'blacksport', 'warmfamily', 'arch'):
        from . import tpl_minimal, tpl_canva
        ctx = {'W': WIDTH, 'F': F, 'copy': copy or {}, 'keyword': p.get('keyword') or '', 'name': p.get('coupang_name') or p.get('keyword') or '', 'category': cat,
                                   'imgs': imgs, 'pick': p.get('_tpl_pick') or {}, 't': p.get('_tpl') or {}, 'feats': features_of(p), 'colors': colors,
                                   'color_imgs': {k: v for k, v in parse_color_images(p.get('color_images')).items() if v not in drop}, 'swatch': SWATCH,
                                   'details': [u for u in (p.get('detail_imgs') or []) if u not in drop], 'size': parse_size_table(p.get('size_table')),
                                   'info': info, 'notice': notice_lines or [], 'canva': p.get('_canva') or {}}
        return tpl_minimal.render(ctx) if theme == 'minimal' else tpl_canva.render(ctx, theme)
    return _tpl.render(L=dict(L, order=order), F=F, W=WIDTH, theme=theme, theme_css=THEMES[theme]['css'], copy=copy or {}, name=p.get('coupang_name') or p.get('keyword') or '', category=cat,
                       main=imgs[0] if imgs else '',
                       details=[u for u in (p.get('detail_imgs') or []) if u not in drop] or imgs[1:], feats=features_of(p), colors=colors,
                       color_imgs={k: v for k, v in parse_color_images(p.get('color_images')).items() if v not in drop},
                       swatch=SWATCH, size=parse_size_table(p.get('size_table')), info=info, notice=notice_lines or [],
                       canva=p.get('_canva') or {})


# ------------------------------------------------------------------ 자동 검수 (크롬 헤드리스 · 무료)
QA_JS = r"""
<script>
(function(){
  function done(){
    var W = %(W)d, out = {imgs: [], issues: []};
    var root = document.querySelector('.sd');
    if (!root) { out.issues.push({code:'no_root'}); return emit(out); }
    var dw = document.documentElement.scrollWidth;
    if (dw > W + 2) out.issues.push({code:'page_overflow', detail: dw + 'px > ' + W + 'px'});
    var imgs = root.querySelectorAll('img'), loaded = 0;
    imgs.forEach(function(im){
      var r = im.getBoundingClientRect(), nw = im.naturalWidth, nh = im.naturalHeight;
      var rec = {src: im.getAttribute('src'), nw: nw, nh: nh, rw: Math.round(r.width), rh: Math.round(r.height), hero: !!im.closest('[data-sec=hero]')};
      out.imgs.push(rec);
      if (!nw || !nh) { out.issues.push({code:'img_broken', src: rec.src}); return; }
      loaded++;
      var fit = getComputedStyle(im).objectFit;
      if (fit !== 'contain' && fit !== 'cover' && r.width && Math.abs((r.width / r.height) - (nw / nh)) / (nw / nh) > 0.02)
        out.issues.push({code:'img_distorted', src: rec.src});
      if (rec.hero && fit !== 'contain' && (nw / nh < 0.6 || nw / nh > 1.6)) out.issues.push({code:'hero_ratio', detail: (nw / nh).toFixed(2)});
      if (!rec.hero && !im.closest('.sw') && nw < 400) out.issues.push({code:'img_small', src: rec.src, detail: nw + 'px'});
    });
    if (!loaded) out.issues.push({code:'text_only', detail:'열리는 사진이 하나도 없음'});
    root.querySelectorAll('h1,h2,span,td,th,li,p,b,div.sw').forEach(function(el){
      if (el.classList.contains('pd')) return;
      var fs = parseFloat(getComputedStyle(el).fontSize);
      if (el.closest('.qa-big') && fs <= 110) fs = Math.min(fs, 40);   /* v109: 큰 숫자·영문 제목 같은 꾸밈 글씨 */
      if (fs > 40) out.issues.push({code:'font_big', detail: el.tagName + ' ' + fs + 'px'});
      if (fs < 12 && (el.innerText || '').trim()) out.issues.push({code:'font_small', detail: el.tagName + ' ' + fs + 'px'});
      if (el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflowX !== 'visible')
        out.issues.push({code:'text_clip', detail: (el.innerText || '').slice(0, 20)});
      var r = el.getBoundingClientRect();
      if (r.right > W + 2) out.issues.push({code:'text_overflow', detail: (el.innerText || '').slice(0, 20)});
    });
    root.querySelectorAll('[data-sec]').forEach(function(s){
      var r = s.getBoundingClientRect(), txt = (s.innerText || '').trim(), ok = false;
      s.querySelectorAll('img').forEach(function(im){ if (im.naturalWidth) ok = true; });
      if (r.height > 60 && !txt && !ok) out.issues.push({code:'empty_area', sec: s.getAttribute('data-sec')});
      var bg = getComputedStyle(s).backgroundColor.match(/\d+/g);
      if (bg && bg.length >= 3 && (bg.length < 4 || +bg[3] > 0) && !s.hasAttribute('data-dark-ok')) {
        var lum = (0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]);
        if (lum < 90 && r.height > 200) out.issues.push({code:'dark_bg', sec: s.getAttribute('data-sec')});
      }
    });
    out.height = Math.round(root.getBoundingClientRect().height);
    emit(out);
  }
  function emit(o){ var s = document.createElement('script'); s.type = 'application/json'; s.id = 'sd-qa'; s.textContent = JSON.stringify(o); document.body.appendChild(s); }
  function waitImgs(){ var im = [].slice.call(document.images); return Promise.all(im.map(function(i){ return i.complete ? 1 : new Promise(function(r){ i.onload = i.onerror = r; setTimeout(r, 6000); }); })); }
  window.addEventListener('load', function(){ waitImgs().then(done); });
})();
</script>"""


def find_chrome():
    cands = [os.environ.get('SHOP2_CHROME') or '', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
             '/Applications/Chromium.app/Contents/MacOS/Chromium', shutil.which('google-chrome') or '', shutil.which('chromium') or '',
             shutil.which('chromium-browser') or '']
    for base in (os.environ.get('PROGRAMFILES'), os.environ.get('PROGRAMFILES(X86)'), os.environ.get('LOCALAPPDATA')):   # 윈도우
        if base:
            cands.append(os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe'))
    return next((c for c in cands if c and Path(c).exists()), None)


MEDIA_DIR = None   # web.py가 시작할 때 채워요 (직접 찍은 사진 폴더)


def browser_check(html, chrome=None, timeout=40):
    """크롬 헤드리스로 실제 화면 크기(860px)에 그려 보고 측정. 반환 dict 또는 None(크롬 없음)."""
    chrome = chrome or find_chrome()
    if not chrome:
        return None
    from .realshot import localize
    html = localize(html, MEDIA_DIR)            # v116: 직접 찍은 사진(내 컴퓨터) → 파일 경로로 검사
    page = ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=%d"></head>'
            '<body style="margin:0;background:#fff">%s%s</body></html>') % (WIDTH, html, QA_JS % {'W': WIDTH})
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / 'p.html'
        f.write_text(page, encoding='utf-8')
        args = [chrome, '--headless=new', '--disable-gpu', '--hide-scrollbars', f'--window-size={WIDTH},1400', '--virtual-time-budget=12000',
                f'--user-data-dir={td}/prof', '--dump-dom', f.as_uri()]
        if sys.platform.startswith('linux'):
            args.insert(1, '--no-sandbox')
        try:
            r = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        except (subprocess.TimeoutExpired, OSError) as e:
            return {'error': f'크롬 검수 실행 실패: {type(e).__name__}'}
    m = re.search(r'<script type="application/json" id="sd-qa">(.*?)</script>', r.stdout or '', re.S)
    if not m:
        return {'error': '크롬이 검수 결과를 돌려주지 않았어요'}
    return json.loads(_html.unescape(m.group(1)))


ISSUE_KO = {'page_overflow': '가로 넘침', 'img_broken': '사진 주소가 열리지 않음', 'img_distorted': '이미지 비율 찌그러짐', 'hero_ratio': '메인 사진 비율이 너무 길거나 넓음',
            'img_small': '사진 해상도 낮음(가로 400px 미만)', 'text_only': '사진 없이 글자뿐', 'font_big': '글씨가 너무 큼', 'font_small': '글씨가 너무 작음',
            'text_clip': '글자 잘림', 'text_overflow': '글자가 화면 밖으로 나감', 'empty_area': '빈 영역', 'dark_bg': '어두운 배경', 'no_root': '렌더링 실패'}
WARN_ONLY = {'img_small'}   # 알려 주기만 (통과는 막지 않음)


def next_fix(fix, issues):
    """검수 결과 → 템플릿 수정값. 더 고칠 게 없으면 None."""
    f = dict(fix, drop=list(fix['drop']), hide=list(fix['hide']))
    changed = False
    codes = {i['code'] for i in issues}
    for i in issues:
        if i['code'] == 'img_broken' and i.get('src') and i['src'] not in f['drop']:
            f['drop'].append(i['src'])
            changed = True
        if i['code'] in ('empty_area', 'dark_bg') and i.get('sec') and i['sec'] not in f['hide'] and i['sec'] not in ('hero',):
            f['hide'].append(i['sec'])
            changed = True
    if codes & {'font_big', 'text_clip', 'text_overflow', 'page_overflow'} and f['title'] > 22:
        f['title'] = max(22, f['title'] - 4)
        changed = True
    if codes & {'text_clip', 'text_overflow', 'page_overflow'} and not f['wrap']:
        f['wrap'] = True
        changed = True
    if 'font_big' in codes and f['body'] > 15:
        f['body'] = 15
        changed = True
    if 'font_small' in codes and f['body'] < 16:
        f['body'] = 16
        changed = True
    if codes & {'hero_ratio', 'img_distorted'} and not f['hero_box']:
        f['hero_box'] = True
        changed = True
    return f if changed else None


def produce(p, notice_lines=None, chrome=None, theme='clean', copy=None):
    """상세페이지 자동 제작 + 자동 검수 + 자동 수정. 반환:
    {'html', 'status': '완성'|'정보 부족'|'검수 실패'|'검수 불가', 'missing', 'recommend', 'issues', 'warnings', 'attempts', 'log', 'dropped'}"""
    missing, rec = check_inputs(p)
    fix = dict(BASE_FIX)
    log, html, issues, warns = [], '', [], []
    chrome = chrome or find_chrome()
    height = 0
    for n in range(1, MAX_ATTEMPTS + 1):
        html = render(p, notice_lines, fix, theme, copy)
        if not chrome:
            log.append(f'{n}차: 크롬을 찾지 못해 화면 검수를 못 했어요')
            return {'html': html, 'status': '정보 부족' if missing else '검수 불가', 'missing': missing, 'recommend': rec, 'issues': [], 'warnings': [],
                    'attempts': n, 'log': log, 'dropped': fix['drop']}
        qa = browser_check(html, chrome)
        if qa is None or qa.get('error'):
            log.append(f"{n}차: {(qa or {}).get('error', '검수 실패')}")
            return {'html': html, 'status': '정보 부족' if missing else '검수 불가', 'missing': missing, 'recommend': rec, 'issues': [], 'warnings': [],
                    'attempts': n, 'log': log, 'dropped': fix['drop']}
        height = qa.get('height') or 0
        issues = [i for i in qa['issues'] if i['code'] not in WARN_ONLY]
        warns = [i for i in qa['issues'] if i['code'] in WARN_ONLY]
        log.append(f"{n}차: 높이 {qa.get('height')}px · 사진 {sum(1 for i in qa['imgs'] if i['nw'])}/{len(qa['imgs'])}장 열림 · "
                   + ('문제 없음' if not issues else '문제 ' + ', '.join(sorted({ISSUE_KO.get(i['code'], i['code']) for i in issues}))))
        if not issues:
            break
        nf = next_fix(fix, issues)
        if not nf:
            break
        fix = nf
        log.append(f"   → 자동 수정: 제목 {fix['title']}px · 본문 {fix['body']}px · 줄바꿈 {'강제' if fix['wrap'] else '기본'} · "
                   f"메인 사진 {'정사각 틀' if fix['hero_box'] else '원본 비율'} · 뺀 사진 {len(fix['drop'])} · 숨긴 영역 {fix['hide'] or '없음'}")
    # 자동 수정으로 사진을 뺐으면 필수 항목을 다시 확인 (뺀 사진은 '열리지 않음'으로 누락 처리)
    if fix['drop']:   # 뺀 사진 없이도 필수 항목이 채워지는지 다시 확인 · 뺀 사진은 참고로 알려 줌
        missing, rec = check_inputs(dict(p, images=[u for u in (p.get('images') or []) if u not in fix['drop']],
                                         detail_imgs=[u for u in (p.get('detail_imgs') or []) if u not in fix['drop']]))
        warns = warns + [{'code': 'img_broken', 'detail': f'{len(fix["drop"])}장은 주소가 열리지 않아 빼고 만들었어요'}]
    from . import coupang_std   # v117: 쿠팡 상세페이지 기준 자동 검사 (금지 표현·크기·필수 정보)
    cstd = coupang_std.check(html, p, height)
    log.append('쿠팡 기준: ' + ('통과' if not cstd['errors'] else '문제 ' + str(len(cstd['errors'])) + '개'))
    if missing:
        # 수집 전의 임시 상품은 디자인 검수 실패보다 원본 상품정보 부족을 먼저 알려준다.
        status = '정보 부족'
    elif issues or cstd['errors']:
        status = '검수 실패'
    else:
        status = '완성'
    return {'html': html, 'status': status, 'missing': missing, 'recommend': rec,
            'issues': [ISSUE_KO.get(i['code'], i['code']) + (f" ({i.get('detail') or i.get('sec') or ''})" if (i.get('detail') or i.get('sec')) else '') for i in issues]
            + ['쿠팡 기준 ' + e for e in cstd['errors']],
            'warnings': [ISSUE_KO.get(i['code'], i['code']) + f" {i.get('detail', '')}" for i in warns] + ['쿠팡 기준 ' + w for w in cstd['warnings']],
            'attempts': n, 'log': log, 'dropped': fix['drop'], 'height': height, 'coupang': cstd}



def produce_all(p, notice_lines=None, chrome=None, copy=None, themes=None):
    """같은 상품을 디자인 3종(깔끔형·감성형·스포티형)으로 자동 제작·검수. 반환 {theme: produce 결과}."""
    return {t: produce(p, notice_lines, chrome, t, copy) for t in (themes or THEMES)}


def pick_best(results, prefer='clean'):
    """완성된 것 중 기본 선호 → 아니면 첫 완성 → 없으면 None."""
    if results.get(prefer, {}).get('status') == '완성':
        return prefer
    return next((t for t, r in results.items() if r.get('status') == '완성'), None)



def export_jpgs(html, out_dir, chrome=None, slice_h=1600, height=None):
    """완성된 상세페이지 → 860px 폭 JPG 여러 장 (쿠팡 상세에 '이미지'로 올릴 때). 반환 파일 목록."""
    from PIL import Image
    chrome = chrome or find_chrome()
    if not chrome:
        raise RuntimeError('크롬이 없어 이미지로 바꿀 수 없어요.')
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    h = min(int(height or 6000) + 40, 16000)
    from .realshot import localize
    page = ('<!doctype html><html lang="ko"><head><meta charset="utf-8"></head><body style="margin:0;background:#fff">%s</body></html>') % localize(html, MEDIA_DIR)
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / 'p.html'
        f.write_text(page, encoding='utf-8')
        png = Path(td) / 'full.png'
        args = [chrome, '--headless=new', '--disable-gpu', '--hide-scrollbars', f'--window-size={WIDTH},{h}', '--virtual-time-budget=12000',
                f'--user-data-dir={td}/prof', f'--screenshot={png}', f.as_uri()]
        if sys.platform.startswith('linux'):
            args.insert(1, '--no-sandbox')
        subprocess.run(args, capture_output=True, timeout=120)
        if not png.exists():
            raise RuntimeError('크롬 캡처 실패')
        im = Image.open(png).convert('RGB')
        bottom = im.height   # 아래쪽 흰 여백 잘라냄
        px = im.load()
        while bottom > 10 and all(px[x, bottom - 1] == (255, 255, 255) for x in range(0, WIDTH, 43)):
            bottom -= 1
        files = []
        for i, top in enumerate(range(0, bottom, slice_h), start=1):
            part = out_dir / f'detail_{i:02d}.jpg'
            im.crop((0, top, WIDTH, min(bottom, top + slice_h))).save(part, quality=90)
            files.append(part)
    return files
