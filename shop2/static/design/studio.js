/* 🎨 상세페이지 디자인 제작실 (v117) — 캔바식 편집기 (Fabric.js 5)
   사진·글자·도형을 하나씩 선택해서 움직이고, 장면(상세 한 장)별로 저장·다운로드해요. */
'use strict';
const $ = (s, el) => (el || document).querySelector(s);
const $$ = (s, el) => [...(el || document).querySelectorAll(s)];
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const PROPS = ['sdFrame', 'frameShape', 'fw', 'fh', 'zoom', 'panX', 'panY', 'radius', 'src', 'sdRole', 'name', 'selectable', 'evented', 'sdLocked',
  'lockMovementX', 'lockMovementY', 'lockScalingX', 'lockScalingY', 'lockRotation', 'hasControls', 'fx'];
let META = null, PROJ = null, PRODUCTS = [], cur = 0, canvas = null, zoom = 0.6, saveTimer = null, histTimer = null, suspend = false;
const HIST = {};          // 장면별 실행 취소 기록
const loadedFonts = new Set();

function toast(msg, ms) { const t = $('#toast'); t.innerHTML = msg; t.style.display = 'block'; clearTimeout(toast._t); toast._t = setTimeout(() => t.style.display = 'none', ms || 3500); }
function uid() { return Math.random().toString(36).slice(2, 10); }
async function api(url, opt) {
  const o = Object.assign({ headers: { 'Content-Type': 'application/json' } }, opt || {});
  if (o.body && typeof o.body !== 'string' && !(o.body instanceof FormData)) o.body = JSON.stringify(o.body);
  if (o.body instanceof FormData) delete o.headers;
  const r = await fetch(url, o); const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || r.statusText); return j;
}
function img(u) {   // 외부 사진은 같은 주소로 (내려받기 때문에)
  if (!u) return '';
  if (u.startsWith('/design/') || u.startsWith('data:') || u.startsWith('/static/')) return u;
  return '/design/img?u=' + encodeURIComponent(u);
}

// ─────────────────────────────────────────── 폰트
function fontInfo(f) { return META.fonts.find(x => x.family === f); }
function loadFont(f) {
  if (!f || loadedFonts.has(f)) return Promise.resolve();
  loadedFonts.add(f);
  const l = document.createElement('link'); l.rel = 'stylesheet';
  l.href = 'https://fonts.googleapis.com/css2?family=' + encodeURIComponent(f).replace(/%20/g, '+') + '&display=swap';
  document.head.appendChild(l);
  return new Promise(res => { l.onload = () => document.fonts.load('32px "' + f + '"', '가나다ABC').then(res, res); l.onerror = res; setTimeout(res, 2500); });
}
async function fontsOf(json) {
  const fams = new Set(); (json.objects || []).forEach(function walk(o) { if (o.fontFamily) fams.add(o.fontFamily); (o.objects || []).forEach(walk); });
  await Promise.all([...fams].map(loadFont));
}

// ─────────────────────────────────────────── 상품·분석 → 장면에 넣을 내용
function parseOptions(s) {
  const out = {}; String(s || '').split(/[;\n]/).forEach(part => { const m = part.split('='); if (m.length === 2) out[m[0].trim()] = m[1].split(',').map(x => x.trim()).filter(Boolean); });
  return { colors: out['색상'] || out['컬러'] || out['color'] || [], sizes: out['사이즈'] || out['size'] || [] };
}
function parseTable(s) { return String(s || '').split(/\n|\s\/\s/).map(r => r.split(/[,\t]/).map(x => x.trim())).filter(r => r.length > 1 && r.some(Boolean)); }
function makeCtx() {
  const p = PRODUCTS.find(x => String(x.id) === String(PROJ.product_id)) || {};
  const a = PROJ.analysis || {};
  const o = parseOptions(p.options);
  const advs = (a.adv_copy && a.adv_copy.length ? a.adv_copy : (p.copy && p.copy.points) || []).filter(x => x && x.title);
  const feats = String(p.features || '').split(/[,\n]/).map(x => x.trim()).filter(Boolean);
  const A = advs.length ? advs : feats.map(f => ({ title: f, desc: '' }));
  while (A.length < 4) A.push({ title: '[장점 ' + (A.length + 1) + ' 제목]', desc: '[장점 설명을 적어 주세요 — 확인된 사실만]' });
  const photos = (PROJ.assets || []).map(x => x.url).concat((p.images || []).map(img)).filter(Boolean);
  const name = p.name || a.keyword || PROJ.name || '상품 이름';
  const isYoga = /요가|필라테스|레깅스/.test((p.category || '') + (a.category || '') + name);
  const mats = a.materials && a.materials.length ? a.materials : (String(p.material || '').match(/([가-힣A-Za-z]+)\s*(\d{1,3})\s*%/g) || []).map(m => { const x = m.match(/([가-힣A-Za-z]+)\s*(\d{1,3})/); return { name: x[1], pct: +x[2] }; });
  const care = isYoga ? ['찬물(30℃ 이하) 손세탁 또는 세탁망 사용', '섬유유연제·표백제 사용 금지', '건조기 사용 금지 · 그늘에서 뉘어 건조', '처음 세탁 전 케어 라벨 확인']
    : ['처음 사용 전 제품 라벨의 관리 방법을 확인해 주세요', '직사광선과 높은 온도를 피해 보관해 주세요'];
  return {
    name, keyword: a.keyword || p.keyword || name, brand: PROJ.brand || '', main: a.main_copy || (p.copy && p.copy.headline) || name,
    sub: a.sub_copy || (p.copy && p.copy.sub) || (a.target || ''), pains: (a.pains && a.pains.length ? a.pains : ['[고객 고민 1]', '[고객 고민 2]', '[고객 고민 3]']),
    reasons: a.reasons || [], target: a.target || '', advs: A, colors: o.colors, sizes: o.sizes, sizeRows: parseTable(p.size_table),
    material: p.material || mats.map(m => m.name + ' ' + m.pct + '%').join(' / '), mats, origin: p.origin || '', care, photos, isYoga, category: p.category || a.category || ''
  };
}

// ─────────────────────────────────────────── 장면 만들기 (템플릿 × 장면 종류 × 배치 방식)
function tplById(id) { return META.templates.find(t => t.id === id) || META.templates[0]; }
function sceneBuilder(type, tpl, c, W) {
  const P = tpl.palette, s = W / 860, ft = tpl.font_title, fb = tpl.font_body, R = tpl.radius, AL = tpl.align;
  let pi = 0; const ph = () => c.photos.length ? c.photos[(pi++) % c.photos.length] : null;
  const o = [];
  const fitSize = (text, w, size, lh, lines) => {   // 긴 제목은 정해진 줄 수 안에 들어가게 글자 크기를 줄임 (겹침 방지)
    const len = [...String(text)].reduce((a, ch) => a + (/[\x00-\x7f]/.test(ch) ? 0.55 : 1), 0);
    let sz = size; while (sz > size * 0.55 && Math.ceil(len * sz * 0.98 / w) > lines) sz -= 2; return sz;
  };
  const HF = f => { const i = META.fonts.find(x => x.family === f); return !!(i && i.hangul); };
  const korFont = (f, text) => (/[가-힣]/.test(String(text)) && !HF(f)) ? (HF(fb) ? fb : 'Noto Sans KR') : f;   // 한글에 한글 없는 폰트 → 자동으로 한글 폰트
  const T = (text, x, y, w, size, opt) => { opt = opt || {}; if (size >= 30 && opt.fit !== false) size = fitSize(text, w, size, opt.lh || 1.35, opt.lines || 2); o.push({ type: 'textbox', styles: {}, text: String(text), left: x * s, top: y * s, width: w * s, fontSize: size * s, fontFamily: korFont(opt.f || fb, text), fill: opt.c || P.tx, textAlign: opt.a || 'left', fontWeight: opt.b ? 'bold' : 'normal', lineHeight: opt.lh || 1.35, charSpacing: opt.cs || 0, opacity: opt.op == null ? 1 : opt.op, name: opt.name || '글자', angle: opt.angle || 0, fontStyle: opt.i ? 'italic' : 'normal' }); };
  const Rc = (x, y, w, h, fill, opt) => { opt = opt || {}; o.push({ type: 'rect', left: x * s, top: y * s, width: w * s, height: h * s, fill, rx: (opt.r || 0) * s, ry: (opt.r || 0) * s, stroke: opt.st || null, strokeWidth: (opt.sw || 0) * s, opacity: opt.op == null ? 1 : opt.op, name: opt.name || '도형', angle: opt.angle || 0, strokeDashArray: opt.dash || null }); };
  const Ci = (cx, cy, r, fill, opt) => { opt = opt || {}; o.push({ type: 'circle', left: (cx - r) * s, top: (cy - r) * s, radius: r * s, fill, stroke: opt.st || null, strokeWidth: (opt.sw || 0) * s, opacity: opt.op == null ? 1 : opt.op, name: opt.name || '원' }); };
  const Ln = (x1, y1, x2, y2, col, w) => o.push({ type: 'line', x1: x1 * s, y1: y1 * s, x2: x2 * s, y2: y2 * s, left: Math.min(x1, x2) * s, top: Math.min(y1, y2) * s, stroke: col, strokeWidth: (w || 2) * s, name: '선' });
  const F = (x, y, w, h, shape, opt) => { opt = opt || {}; o.push({ type: 'rect', left: x * s, top: y * s, width: w * s, height: h * s, fill: '#ddd6ce', sdFrame: true, frameShape: shape || 'rect', radius: (shape === 'round' ? (opt.r || R || 16) : 0) * s, src: opt.src === undefined ? ph() : opt.src, zoom: 1, panX: 0.5, panY: 0.5, name: '사진 칸', angle: opt.angle || 0, stroke: opt.st || null, strokeWidth: (opt.sw || 0) * s }); };
  const label = (t, x, y, w, a) => {   // 템플릿 장식에 맞춘 작은 라벨
    const d = tpl.deco;
    if (d === 'pill' || d === 'tag' || d === 'badge') { const tw = Math.min(w, t.length * 13 + 40); const lx = a === 'center' ? x + (w - tw) / 2 : x; Rc(lx, y, tw, 34, P.ac, { r: 17 }); T(t, lx, y + 7, tw, 15, { c: '#fff', a: 'center', b: true }); return 50; }
    if (d === 'number') { T(t, x, y, w, 15, { c: P.ac, a, b: true, cs: 300 }); Ln(a === 'center' ? x + w / 2 - 20 : x, y + 26, a === 'center' ? x + w / 2 + 20 : x + 40, y + 26, P.ac, 2); return 44; }
    T(t, x, y, w, 15, { c: P.ac, a, b: true, cs: 200 }); if (d === 'line' || d === 'frame') Ln(a === 'center' ? x + w / 2 - 30 : x, y + 26, a === 'center' ? x + w / 2 + 30 : x + 60, y + 26, P.ac, 2); return 40;
  };
  const bg = (h, col) => ({ h, bg: { type: 'solid', c1: col || P.bg, c2: P.bg2, angle: 180 } });
  const gbg = (h, c1, c2, ang) => ({ h, bg: { type: 'gradient', c1, c2, angle: ang == null ? 180 : ang } });
  const v = k => (tpl.var[k] || 0);
  const A = c.advs, n = type.match(/^adv(\d)$/);
  let out;
  if (type === 'thumb') {
    if (v('thumb') === 0) { F(80, 80, 840, 840, 'rect'); if (c.brand) T(c.brand, 80, 930, 840, 34, { a: 'center', f: ft, b: true }); out = bg(1000, P.bg2); }
    else { F(0, 0, 1000, 1000, 'rect'); Ci(860, 140, 100, P.ac); T(A[0].title.slice(0, 8), 770, 115, 180, 26, { c: '#fff', a: 'center', b: true }); out = bg(1000); }
    out.w = 1000; return Object.assign(out, { objs: o });
  }
  if (type === 'hero') {
    switch (v('hero')) {
      case 0: F(0, 0, 860, 1100, 'rect'); Rc(0, 640, 860, 460, '#000000', { op: 0.35, name: '어둡게' }); T(c.sub, 60, 760, 740, 24, { c: '#fff', a: AL }); T(c.main, 60, 810, 740, 58, { c: '#fff', f: ft, b: true, a: AL, lh: 1.2 }); out = bg(1100); break;
      case 1: { const lh = label(c.keyword, 60, 70, 740, 'center'); T(c.main, 60, 70 + lh, 740, 54, { f: ft, b: true, a: 'center', lh: 1.25 }); T(c.sub, 60, 230, 740, 22, { a: 'center', c: P.tx, op: 0.75 }); F(60, 300, 740, 740, R >= 999 ? 'round' : (R ? 'round' : 'rect'), { st: P.ac, sw: tpl.deco === 'frame' ? 4 : 0 }); out = bg(1100); break; }
      case 2: F(0, 0, 500, 1100, 'rect'); T(c.main, 540, 300, 280, 46, { f: ft, b: true, lh: 1.3 }); T(c.sub, 540, 560, 280, 20, { op: 0.8 }); Ln(540, 270, 620, 270, P.ac, 3); out = bg(1100, P.bg2); break;
      case 3: T(c.sub, 60, 90, 740, 22, { a: 'center', c: P.ac, b: true }); T(c.main, 60, 130, 740, 52, { f: ft, b: true, a: 'center', lh: 1.25 }); F(150, 330, 560, 560, 'circle'); Ci(430, 610, 300, 'rgba(0,0,0,0)', { st: P.ac, sw: 3 }); out = bg(1100); break;
      case 4: F(40, 40, 620, 900, 'rect'); T(c.keyword.toUpperCase(), 700, 60, 120, 44, { f: ft, b: true, c: P.ac, angle: 90 }); T(c.main, 40, 970, 620, 34, { f: ft, b: true }); T(c.sub, 40, 1030, 780, 18, { op: 0.75 }); out = bg(1100); break;
      default: T(c.main, 60, 120, 740, 72, { f: ft, b: true, a: 'center', c: P.bg2 === '#ffffff' ? '#ffffff' : P.tx, lh: 1.15 }); T(c.sub, 60, 330, 740, 24, { a: 'center', c: '#ffffff' }); F(130, 440, 600, 600, 'round', { r: 40 }); out = gbg(1100, P.ac, P.tx, 160);
    }
  } else if (type === 'copy') {
    switch (v('copy')) {
      case 0: Ln(380, 330, 480, 330, P.ac, 3); T(c.main, 80, 380, 700, 46, { f: ft, a: 'center', lh: 1.45 }); T(c.sub, 80, 560, 700, 22, { a: 'center', op: 0.75 }); Ln(380, 650, 480, 650, P.ac, 3); out = bg(900, P.bg2); break;
      case 1: T('“', 60, 160, 200, 160, { f: 'Playfair Display', c: P.ac }); T(c.main, 80, 360, 700, 44, { f: ft, lh: 1.45, b: true }); T(c.sub, 80, 560, 700, 22, { op: 0.75 }); out = bg(900); break;
      case 2: F(0, 0, 860, 900, 'rect'); Rc(0, 0, 860, 900, '#000', { op: 0.45, name: '어둡게' }); T(c.main, 80, 360, 700, 46, { f: ft, c: '#fff', a: 'center', b: true, lh: 1.4 }); T(c.sub, 80, 520, 700, 22, { c: '#fff', a: 'center' }); out = bg(900); break;
      default: Rc(140, 400, 580, 30, P.ac, { op: 0.35 }); T(c.main, 80, 340, 700, 50, { f: ft, a: 'center', b: true, lh: 1.35 }); T(c.sub, 80, 520, 700, 22, { a: 'center', op: 0.8 }); out = bg(900);
    }
  } else if (type === 'pain') {
    const P3 = c.pains.slice(0, 3);
    switch (v('pain')) {
      case 0: T('혹시 이런 고민 있으셨나요?', 60, 90, 740, 40, { f: ft, b: true, a: 'center' }); P3.forEach((t, i) => { const x = i % 2 ? 300 : 80, y = 220 + i * 200; Rc(x, y, 480, 130, i % 2 ? P.ac : P.bg2, { r: 30 }); T(t, x + 30, y + 40, 420, 24, { c: i % 2 ? '#fff' : P.tx, a: 'center' }); }); out = bg(900); break;
      case 1: T('이런 분들께 필요해요', 60, 90, 740, 40, { f: ft, b: true, a: AL }); P3.forEach((t, i) => { Rc(80, 220 + i * 150, 700, 110, '#fff', { r: 16, st: P.ac, sw: 2 }); T('✓', 110, 250 + i * 150, 40, 34, { c: P.ac, b: true }); T(t, 170, 255 + i * 150, 580, 24); }); out = bg(800, P.bg2); break;
      case 2: T('왜 늘 불편했을까요?', 60, 120, 740, 54, { f: ft, b: true, a: 'center', c: P.ac }); P3.forEach((t, i) => { Rc(130, 290 + i * 120, 600, 84, '#fff', { r: 42 }); T(t, 150, 316 + i * 120, 560, 22, { a: 'center', b: true }); }); out = bg(760); break;
      default: F(60, 60, 740, 420, 'round', { r: 24 }); P3.forEach((t, i) => { T('•  ' + t, 80, 540 + i * 70, 700, 26); }); T('혹시 나도?', 60, 760, 740, 40, { f: ft, b: true, c: P.ac, a: 'center' }); out = bg(860);
    }
  } else if (type === 'inconv') {
    const P3 = c.pains.slice(0, 3);
    switch (v('inconv')) {
      case 0: T('기존 제품, 이런 점이 아쉬웠어요', 60, 90, 740, 38, { f: ft, b: true, a: 'center' }); P3.forEach((t, i) => { Ci(120, 260 + i * 140, 32, '#ef4444'); T('✕', 102, 238 + i * 140, 36, 34, { c: '#fff', a: 'center', b: true }); T(t, 180, 245 + i * 140, 620, 26); }); out = bg(760, P.bg2); break;
      case 1: Rc(60, 80, 740, 620, '#e5e7eb', { r: 20 }); T('BEFORE', 100, 120, 300, 30, { b: true, c: '#6b7280', cs: 300 }); F(100, 180, 660, 300, 'round', { r: 12 }); P3.forEach((t, i) => T('– ' + t, 100, 510 + i * 50, 660, 22, { c: '#374151' })); out = bg(780); break;
      default: F(0, 0, 860, 520, 'rect'); Rc(0, 0, 860, 520, '#6b7280', { op: 0.5, name: '흐리게' }); T('불편했던 순간', 60, 580, 740, 38, { f: ft, b: true, a: AL }); P3.forEach((t, i) => T('✕  ' + t, 60, 650 + i * 50, 740, 24, { c: '#b91c1c' })); out = bg(860);
    }
  } else if (type === 'solution') {
    switch (v('solution')) {
      case 0: Rc(40, 120, 370, 600, '#e5e7eb', { r: 16 }); Rc(450, 120, 370, 600, P.ac, { r: 16 }); T('BEFORE', 40, 150, 370, 24, { a: 'center', b: true, c: '#6b7280' }); T('AFTER', 450, 150, 370, 24, { a: 'center', b: true, c: '#fff' });
        c.pains.slice(0, 3).forEach((t, i) => T(t, 70, 220 + i * 150, 310, 22, { a: 'center', c: '#374151' })); A.slice(0, 3).forEach((x, i) => T(x.title, 480, 220 + i * 150, 310, 24, { a: 'center', c: '#fff', b: true }));
        T('그래서 이렇게 바꿨어요', 40, 40, 780, 36, { f: ft, b: true, a: 'center' }); out = bg(780, P.bg2); break;
      case 1: T(c.name + '의 해결 방법', 60, 80, 740, 38, { f: ft, b: true, a: 'center' }); A.slice(0, 3).forEach((x, i) => { Ci(160 + i * 270, 300, 90, i === 1 ? P.ac : P.bg2, { st: P.ac, sw: 3 }); T(String(i + 1), 110 + i * 270, 270, 100, 52, { a: 'center', b: true, c: i === 1 ? '#fff' : P.ac, f: ft }); T(x.title, 70 + i * 270, 420, 180, 22, { a: 'center', b: true }); if (i < 2) T('➜', 280 + i * 270, 275, 60, 40, { c: P.ac, a: 'center' }); }); out = bg(620); break;
      default: T('그래서 만들었어요', 60, 100, 740, 56, { f: ft, b: true, a: 'center', c: P.ac }); T(c.main, 60, 200, 740, 28, { a: 'center' }); F(60, 290, 740, 560, 'round', { r: 20 }); out = bg(920);
    }
  } else if (n || type === 'adv4') {
    const i = n ? +n[1] - 1 : 3, x = A[i] || A[0], tag = 'POINT ' + String(i + 1).padStart(2, '0');
    switch ((v('adv') + i) % 5) {
      case 0: F(0, 0, 860, 700, 'rect'); { const lh = label(tag, 60, 750, 740, AL); T(x.title, 60, 750 + lh, 740, 42, { f: ft, b: true, a: AL }); T(x.desc, 60, 820 + lh, 740, 22, { a: AL, op: 0.8 }); } out = bg(1000); break;
      case 1: T(String(i + 1).padStart(2, '0'), 60, 70, 200, 120, { f: ft, b: true, c: P.ac, op: 0.9 }); T(x.title, 60, 220, 380, 38, { f: ft, b: true }); T(x.desc, 60, 340, 360, 21, { op: 0.8 }); F(460, 60, 360, 640, 'round', { r: R ? 20 : 0 }); out = bg(760, P.bg2); break;
      case 2: F(0, 0, 860, 1000, 'rect'); Rc(60, 720, 740, 220, P.bg, { r: R ? 18 : 0, op: 0.94 }); T(tag, 100, 750, 660, 15, { c: P.ac, b: true, cs: 200 }); T(x.title, 100, 785, 660, 36, { f: ft, b: true }); T(x.desc, 100, 845, 660, 20, { op: 0.8 }); out = bg(1000); break;
      case 3: Ci(430, 100, 40, P.ac); T(String(i + 1).padStart(2, '0'), 390, 78, 80, 30, { a: 'center', c: '#fff', b: true }); T(x.title, 60, 170, 740, 40, { f: ft, b: true, a: 'center' }); F(80, 260, 700, 560, 'round', { r: 24 }); T(x.desc, 80, 850, 700, 22, { a: 'center', op: 0.8 }); out = bg(960); break;
      default: { const left = i % 2 === 0; F(left ? 0 : 430, 0, 430, 760, 'rect'); T(tag, left ? 470 : 40, 220, 350, 15, { c: P.ac, b: true, cs: 200 }); T(x.title, left ? 470 : 40, 260, 350, 36, { f: ft, b: true }); T(x.desc, left ? 470 : 40, 400, 340, 20, { op: 0.8 }); out = bg(760, P.bg2); }
    }
  } else if (type === 'detail') {
    switch (v('detail')) {
      case 0: T('DETAIL', 60, 60, 740, 18, { c: P.ac, b: true, cs: 400, a: 'center' }); T('가까이 보면 더 좋아요', 60, 95, 740, 34, { f: ft, b: true, a: 'center' }); [0, 1, 2, 3].forEach(k => { F(40 + (k % 2) * 400, 180 + Math.floor(k / 2) * 420, 380, 380, 'round', { r: R ? 12 : 0 }); T(A[k] ? A[k].title : '디테일', 40 + (k % 2) * 400, 570 + Math.floor(k / 2) * 420, 380, 18, { a: 'center' }); }); out = bg(1040); break;
      case 1: F(0, 0, 860, 900, 'rect'); [0, 1, 2].forEach(k => { Ci(150 + k * 280, 1000, 110, '#fff', { st: P.ac, sw: 4 }); F(50 + k * 280, 900, 200, 200, 'circle'); T(A[k] ? A[k].title : '디테일', 30 + k * 280, 1120, 240, 18, { a: 'center', b: true }); }); out = bg(1180); break;
      default: [0, 1, 2].forEach(k => F(20 + k * 280, 140, 260, 760, 'round', { r: R ? 14 : 0 })); T('디테일 컷', 60, 50, 740, 34, { f: ft, b: true, a: 'center' }); out = bg(960, P.bg2);
    }
  } else if (type === 'usage') {
    switch (v('usage')) {
      case 0: F(0, 0, 860, 1000, 'rect'); T(c.isYoga ? '요가·필라테스·데일리까지' : '이렇게 사용해요', 60, 1030, 740, 30, { f: ft, b: true, a: 'center' }); out = bg(1110); break;
      case 1: F(40, 120, 510, 680, 'round', { r: 16 }); F(570, 120, 250, 330, 'round', { r: 16 }); F(570, 470, 250, 330, 'round', { r: 16 }); T('사용 장면', 40, 50, 780, 34, { f: ft, b: true, a: AL }); out = bg(860, P.bg2); break;
      default: F(70, 120, 400, 480, 'rect', { st: '#fff', sw: 14, angle: -4 }); F(400, 320, 400, 480, 'rect', { st: '#fff', sw: 14, angle: 4 }); T('일상 속에서', 60, 40, 740, 34, { f: ft, b: true, a: 'center' }); out = bg(900, P.bg2);
    }
  } else if (type === 'options' || type === 'yoga_styling') {
    const cols = c.colors.length ? c.colors : ['색상 1', '색상 2', '색상 3'];
    T(type === 'yoga_styling' ? '색상별 스타일링' : 'COLOR', 60, 60, 740, type === 'yoga_styling' ? 36 : 20, { f: ft, b: true, a: 'center', c: type === 'yoga_styling' ? P.tx : P.ac, cs: type === 'yoga_styling' ? 0 : 400 });
    switch (type === 'yoga_styling' ? 1 : v('options')) {
      case 0: T(cols.length + '가지 색상', 60, 100, 740, 34, { f: ft, b: true, a: 'center' }); cols.slice(0, 4).forEach((col, k) => { const w = 760 / Math.min(4, cols.length); F(50 + k * w, 190, w - 20, (w - 20) * 1.3, 'round', { r: R ? 12 : 0 }); T(col, 50 + k * w, 210 + (w - 20) * 1.3, w - 20, 22, { a: 'center', b: true }); }); out = bg(780); break;
      case 1: cols.slice(0, 4).forEach((col, k) => { F(40 + (k % 2) * 400, 140 + Math.floor(k / 2) * 520, 380, 460, 'round', { r: R ? 14 : 0 }); Rc(40 + (k % 2) * 400, 560 + Math.floor(k / 2) * 520, 160, 40, P.ac, { r: 4 }); T(col, 40 + (k % 2) * 400, 568 + Math.floor(k / 2) * 520, 160, 18, { c: '#fff', a: 'center', b: true }); }); out = bg(140 + Math.ceil(Math.min(4, cols.length) / 2) * 520 + 40, P.bg2); break;
      default: cols.slice(0, 3).forEach((col, k) => { F(60 + k * 250, 160 + (k % 2) * 60, 220, 260, 'rect', { st: '#fff', sw: 10, angle: k === 1 ? 2 : -2 }); Rc(50 + k * 250, 420 + (k % 2) * 60, 140, 36, '#fff', { st: P.ac, sw: 2 }); T(col, 50 + k * 250, 427 + (k % 2) * 60, 140, 17, { a: 'center', b: true }); }); out = bg(620, P.bg2);
    }
  } else if (type === 'size' || type === 'yoga_sizeguide') {
    const rows = type === 'yoga_sizeguide' ? [['사이즈', '키(cm)', '몸무게(kg)', '추천'], ...(c.sizes.length ? c.sizes : ['S', 'M', 'L']).map(z => [z, '', '', ''])]
      : (c.sizeRows.length ? c.sizeRows : [['사이즈', '가슴', '허리', '총장'], ...(c.sizes.length ? c.sizes : ['S', 'M', 'L']).map(z => [z, '', '', ''])]);
    T(type === 'yoga_sizeguide' ? '사이즈별 착용 가이드' : 'SIZE', 60, 60, 740, type === 'yoga_sizeguide' ? 34 : 22, { f: ft, b: true, a: 'center', c: type === 'yoga_sizeguide' ? P.tx : P.ac, cs: type === 'yoga_sizeguide' ? 0 : 400 });
    const h = tableObjs(o, rows, 60 * s, 140 * s, 740 * s, 56 * s, P, fb, s);
    T(type === 'yoga_sizeguide' ? '* 빈칸은 실제 착용 정보로 채워 주세요 (모델 정보·추천 체형)' : '* 재는 방법에 따라 1~2cm 차이가 있을 수 있어요', 60, 160 + h / s, 740, 16, { a: 'center', op: 0.6 });
    if (v('size') === 1 && type === 'size') { Rc(60, 220 + h / s, 740, 120, P.bg2, { r: 12 }); T('모델 정보: [키 · 몸무게 · 착용 사이즈]', 90, 262 + h / s, 680, 20, { a: 'center' }); out = bg(400 + h / s); }
    else out = bg(260 + h / s);
  } else if (type === 'material' || type === 'yoga_fabric') {
    T(type === 'yoga_fabric' ? '원단 촉감 · 신축성' : 'MATERIAL & CARE', 60, 60, 740, type === 'yoga_fabric' ? 36 : 20, { f: ft, b: true, a: 'center', c: type === 'yoga_fabric' ? P.tx : P.ac, cs: type === 'yoga_fabric' ? 0 : 400 });
    let y = 140;
    if (c.mats.length) { c.mats.slice(0, 4).forEach((m, k) => { T(m.name, 80, y, 200, 22, { b: true }); Rc(260, y + 4, 480, 22, '#e5e7eb', { r: 11 }); Rc(260, y + 4, 480 * Math.min(100, m.pct) / 100, 22, P.ac, { r: 11 }); T(m.pct + '%', 750, y, 60, 20, { b: true }); y += 56; }); }
    else { T(c.material || '[소재를 적어 주세요]', 80, y, 700, 24, { a: 'center' }); y += 60; }
    if (type === 'yoga_fabric') { F(60, y + 20, 360, 360, 'round', { r: 18 }); F(440, y + 20, 360, 360, 'round', { r: 18 }); T('신축성 (늘려 본 사진)', 60, y + 395, 360, 18, { a: 'center' }); T('원단 클로즈업', 440, y + 395, 360, 18, { a: 'center' }); out = bg(y + 460, P.bg2); }
    else { y += 20; Rc(60, y, 740, 40 + c.care.length * 44, P.bg2, { r: 14 }); c.care.forEach((t, k) => T((k + 1) + '. ' + t, 90, y + 24 + k * 44, 680, 20)); out = bg(y + 80 + c.care.length * 44); }
  } else if (type === 'notice') {
    const rows = [['항목', '내용'], ['제품명', c.name], ['소재', c.material || '상세페이지 참조'], ['색상', c.colors.join(', ') || '상세페이지 참조'], ['치수', c.sizes.join(', ') || '상세페이지 참조'],
      ['제조자/수입자', '[입력해 주세요]'], ['제조국', c.origin || '[입력해 주세요]'], ['세탁방법 및 취급시 주의사항', '상세페이지 참조'], ['제조연월', '[입력해 주세요]'], ['품질보증기준', '관련 법 및 소비자분쟁해결기준에 따름'], ['A/S 책임자와 전화번호', '[쿠팡 문의로 안내]']];
    T('상품정보제공고시', 60, 60, 740, 30, { f: ft, b: true, a: 'center' });
    const h = tableObjs(o, rows, 60 * s, 130 * s, 740 * s, 52 * s, P, fb, s, [0.34, 0.66]);
    out = bg(190 + h / s, '#ffffff');
  } else if (type === 'closing') {
    switch (v('closing')) {
      case 0: F(0, 0, 860, 900, 'rect'); T(c.brand || c.name, 60, 940, 740, 34, { f: ft, b: true, a: 'center' }); T(c.sub, 60, 995, 740, 20, { a: 'center', op: 0.7 }); out = bg(1080); break;
      case 1: T(c.main, 60, 300, 740, 44, { f: ft, b: true, a: 'center', c: '#fff', lh: 1.35 }); T(c.brand || 'THANK YOU', 60, 470, 740, 22, { a: 'center', c: '#fff', cs: 400 }); out = gbg(760, P.ac, P.tx, 135); break;
      default: T((c.brand || c.keyword).toUpperCase(), 60, 260, 740, 80, { f: ft, b: true, a: 'center', c: P.ac }); Ln(330, 400, 530, 400, P.ac, 2); T(c.sub, 60, 430, 740, 22, { a: 'center' }); out = bg(700, P.bg2);
    }
  } else if (type === 'compare') {
    const rows = [['비교 항목', c.name, '일반 제품'], ...A.slice(0, 4).map(x => [x.title, '✓', '[직접 확인 후 입력]'])];
    T('한눈에 비교해 보세요', 60, 60, 740, 36, { f: ft, b: true, a: 'center' });
    const h = tableObjs(o, rows, 60 * s, 140 * s, 740 * s, 64 * s, P, fb, s, [0.4, 0.3, 0.3], 1);
    T('* 비교 내용은 실제로 확인한 사실만 적어 주세요 (타사 이름 X)', 60, 160 + h / s, 740, 16, { a: 'center', op: 0.6 }); out = bg(240 + h / s, P.bg2);
  } else if (type === 'yoga_set') {
    T('상하의 세트 구성', 60, 60, 740, 38, { f: ft, b: true, a: 'center' }); F(60, 150, 340, 480, 'round', { r: R ? 16 : 0 }); T('+', 400, 340, 60, 60, { a: 'center', c: P.ac, b: true }); F(460, 150, 340, 480, 'round', { r: R ? 16 : 0 });
    T('상의', 60, 650, 340, 22, { a: 'center', b: true }); T('하의', 460, 650, 340, 22, { a: 'center', b: true }); T('위아래를 맞춰 입는 세트예요 (구성은 판매 옵션 기준)', 60, 710, 740, 20, { a: 'center', op: 0.75 }); out = bg(800, P.bg2);
  } else if (type === 'yoga_waist') {
    F(0, 0, 860, 900, 'rect'); Ln(200, 380, 560, 380, '#ffffff', 3); Ci(560, 380, 10, '#fff'); Rc(580, 350, 240, 60, P.ac, { r: 30 }); T('하이웨스트 라인', 580, 366, 240, 22, { c: '#fff', a: 'center', b: true });
    T('허리 라인', 60, 940, 740, 34, { f: ft, b: true, a: 'center' }); T('[허리 밴드 높이·구조를 실제 정보로 적어 주세요]', 60, 995, 740, 20, { a: 'center', op: 0.7 }); out = bg(1080);
  } else if (type === 'yoga_sheer') {
    T('비침 테스트', 60, 60, 740, 38, { f: ft, b: true, a: 'center' }); F(60, 150, 360, 480, 'round', { r: 16, src: null }); F(440, 150, 360, 480, 'round', { r: 16, src: null });
    T('밝은 조명 · 스쿼트 자세', 60, 650, 360, 18, { a: 'center' }); T('원단을 늘린 상태', 440, 650, 360, 18, { a: 'center' });
    T('※ 직접 찍은 테스트 사진을 넣어 주세요. 사진 없이 "비침 없음"이라고 쓰지 마세요.', 60, 710, 740, 17, { a: 'center', c: '#b91c1c' }); out = bg(800, P.bg2);
  } else { T('[빈 장면]', 60, 400, 740, 30, { a: 'center', op: 0.4 }); out = bg(1100); }
  return Object.assign(out, { objs: o });
}
function tableObjs(o, rows, x, y, w, rh, P, fb, s, ratios, hiCol) {
  const cols = rows[0].length; const rs = ratios || Array(cols).fill(1 / cols); let yy = y;
  const objs = [];
  rows.forEach((r, ri) => {
    let xx = x;
    r.forEach((cell, ci) => {
      const cw = w * rs[ci];
      objs.push({ type: 'rect', left: xx, top: yy, width: cw, height: rh, fill: ri === 0 ? P.ac : (ci === hiCol ? '#ffffff' : (ri % 2 ? '#ffffff' : '#f8fafc')), stroke: '#e2e8f0', strokeWidth: 1 });
      objs.push({ type: 'textbox', styles: {}, left: xx + 6 * s, top: yy + rh / 2 - 11 * s, width: cw - 12 * s, text: String(cell || ''), fontSize: 18 * s, fontFamily: fb, fill: ri === 0 ? '#ffffff' : P.tx, textAlign: 'center', fontWeight: ri === 0 || ci === hiCol ? 'bold' : 'normal' });
      xx += cw;
    });
    yy += rh;
  });
  o.push({ type: 'group', name: '표', objects: objs.map(ob => Object.assign({}, ob)), left: x, top: y, _abs: true });
  return yy - y;
}
function sceneFromTemplate(type, tpl, c, W) {
  const b = sceneBuilder(type, tpl, c, W);
  const w = b.w || W, h = Math.round(b.h * (b.w ? 1 : W / 860));
  const objs = b.objs.map(fixGroup);
  return { id: uid(), type, name: (META.sceneLabel[type] || type), w, h, bg: b.bg, json: { version: '5.3.0', objects: [bgObj(b.bg, w, h)].concat(objs) }, thumb: '' };
}
function fixGroup(ob) {   // 표 그룹: 안쪽 좌표를 그룹 기준으로
  if (ob.type !== 'group' || !ob._abs) return ob;
  const minX = Math.min(...ob.objects.map(x => x.left)), minY = Math.min(...ob.objects.map(x => x.top));
  const maxX = Math.max(...ob.objects.map(x => x.left + (x.width || 0))), maxY = Math.max(...ob.objects.map(x => x.top + (x.height || 0)));
  const w = maxX - minX, h = maxY - minY;
  return { type: 'group', name: ob.name, left: minX, top: minY, width: w, height: h, objects: ob.objects.map(x => Object.assign({}, x, { left: x.left - minX - w / 2, top: x.top - minY - h / 2 })) };
}
function bgObj(bg, w, h) {
  const fill = bg.type === 'gradient' ? gradientFill(bg, w, h) : bg.c1;
  return { type: 'rect', left: 0, top: 0, width: w, height: h, fill, selectable: false, evented: false, sdRole: 'bg', name: '배경', hasControls: false };
}
function gradientFill(bg, w, h) {
  const a = (bg.angle || 180) * Math.PI / 180, cx = w / 2, cy = h / 2, r = Math.max(w, h) / 2;
  return { type: 'linear', gradientUnits: 'pixels', coords: { x1: cx - Math.sin(a) * r, y1: cy + Math.cos(a) * r, x2: cx + Math.sin(a) * r, y2: cy - Math.cos(a) * r },
    colorStops: [{ offset: 0, color: bg.c1 }, { offset: 1, color: bg.c2 || '#ffffff' }] };
}

// ─────────────────────────────────────────── 사진 칸 (자르기·확대·위치)
function fitFrame(im) {
  const el = im.getElement(); const nw = el.naturalWidth || el.width, nh = el.naturalHeight || el.height;
  const fw = im.fw, fh = im.fh, z = Math.max(1, im.zoom || 1);
  const sc = Math.max(fw / nw, fh / nh) * z, sw = fw / sc, sh = fh / sc;
  im.set({ cropX: (nw - sw) * (im.panX == null ? 0.5 : im.panX), cropY: (nh - sh) * (im.panY == null ? 0.5 : im.panY), width: sw, height: sh, scaleX: sc, scaleY: sc });
  if (im.frameShape === 'circle') im.clipPath = new fabric.Ellipse({ rx: sw / 2, ry: sh / 2, originX: 'center', originY: 'center' });
  else if (im.frameShape === 'round') im.clipPath = new fabric.Rect({ width: sw, height: sh, rx: (im.radius || 16) / sc, ry: (im.radius || 16) / sc, originX: 'center', originY: 'center' });
  else im.clipPath = null;
  im.setCoords();
}
function loadImage(url) { return new Promise((res, rej) => fabric.Image.fromURL(url, o => o && o.getElement() && (o.getElement().naturalWidth || o.width) ? res(o) : rej(new Error('사진을 불러오지 못했어요')), { crossOrigin: 'anonymous' })); }
async function frameFromRect(cv, r) {
  const im = await loadImage(r.src);
  im.set({ left: r.left, top: r.top, angle: r.angle || 0, sdFrame: true, frameShape: r.frameShape, fw: r.width * (r.scaleX || 1), fh: r.height * (r.scaleY || 1), zoom: r.zoom || 1, panX: r.panX == null ? 0.5 : r.panX, panY: r.panY == null ? 0.5 : r.panY, radius: r.radius || 0, name: '사진', stroke: r.stroke, strokeWidth: r.strokeWidth || 0, src: r.src });
  fitFrame(im);
  const idx = cv.getObjects().indexOf(r); cv.remove(r); cv.insertAt(im, idx < 0 ? cv.getObjects().length : idx);
  return im;
}
function fixStyles(list) { (list || []).forEach(o => { if (o.type === 'textbox' || o.type === 'i-text' || o.type === 'text') { if (!o.styles) o.styles = {}; } if (o._objects) fixStyles(o._objects); }); }
async function fillFrames(cv) {
  fixStyles(cv.getObjects());
  const todo = cv.getObjects().filter(x => x.sdFrame && x.type === 'rect' && x.src);
  await Promise.all(todo.map(r => frameFromRect(cv, r).catch(() => { r.set({ src: null, fill: '#fde2e2' }); })));
  cv.getObjects().filter(x => x.type === 'image' && x.sdFrame).forEach(im => { if (!im.clipPath && im.frameShape && im.frameShape !== 'rect') fitFrame(im); });
}
async function setFramePhoto(target, url) {
  if (target.type === 'rect') { target.set({ src: url }); await frameFromRect(canvas, target); }
  else {
    const im = await loadImage(url);
    im.set({ left: target.left, top: target.top, angle: target.angle, sdFrame: true, frameShape: target.frameShape, fw: target.fw, fh: target.fh, zoom: 1, panX: 0.5, panY: 0.5, radius: target.radius, name: '사진', src: url, stroke: target.stroke, strokeWidth: target.strokeWidth, opacity: target.opacity, filters: target.filters });
    fitFrame(im); if (im.filters && im.filters.length) im.applyFilters();
    const i = canvas.getObjects().indexOf(target); canvas.remove(target); canvas.insertAt(im, i);
  }
  canvas.requestRenderAll(); changed();
}

// ─────────────────────────────────────────── 캔버스 · 장면 전환
function initCanvas() {
  canvas = new fabric.Canvas('cv', { preserveObjectStacking: true, backgroundColor: '#ffffff', selection: true, enableRetinaScaling: true });
  canvas.on('object:modified', e => { const t = e.target; if (t && t.sdFrame && t.type === 'image' && (Math.abs(t.scaleX - t.scaleY) > 0.001 || t._wasScaled)) { refitAfterScale(t); } changed(); renderProps(); });
  canvas.on('object:scaling', e => { e.target._wasScaled = true; });
  canvas.on('object:added', () => { if (!suspend) changed(); });
  canvas.on('object:removed', () => { if (!suspend) changed(); });
  canvas.on('text:changed', () => changed());
  canvas.on('selection:created', renderProps); canvas.on('selection:updated', renderProps); canvas.on('selection:cleared', renderProps);
  const wrap = $('#canvasWrap');
  wrap.addEventListener('dragover', e => { e.preventDefault(); wrap.classList.add('dragover'); });
  wrap.addEventListener('dragleave', () => wrap.classList.remove('dragover'));
  wrap.addEventListener('drop', async e => {
    e.preventDefault(); wrap.classList.remove('dragover');
    if (e.dataTransfer.files && e.dataTransfer.files.length) { const up = await uploadFiles(e.dataTransfer.files); if (up[0]) addPhotoAt(up[0].url, e); return; }
    const url = e.dataTransfer.getData('text/sd-photo'); if (url) addPhotoAt(url, e);
  });
}
function refitAfterScale(t) { t.fw = t.width * t.scaleX; t.fh = t.height * t.scaleY; t._wasScaled = false; fitFrame(t); canvas.requestRenderAll(); }
function addPhotoAt(url, e) {
  const p = canvas.getPointer(e);
  const hit = canvas.getObjects().slice().reverse().find(o => o.sdFrame && o.containsPoint(new fabric.Point(p.x * zoom, p.y * zoom)));
  if (hit) return setFramePhoto(hit, url);
  const sc = PROJ.scenes[cur];
  const w = sc.w * 0.6, h = w;
  const r = new fabric.Rect({ left: Math.max(0, p.x - w / 2), top: Math.max(0, p.y - h / 2), width: w, height: h, sdFrame: true, frameShape: 'rect', src: url, zoom: 1, panX: 0.5, panY: 0.5, fill: '#ddd' });
  canvas.add(r); frameFromRect(canvas, r).then(im => { canvas.setActiveObject(im); canvas.requestRenderAll(); changed(); });
}
function setZoom(z) {
  const sc = PROJ.scenes[cur]; if (!sc) return;
  zoom = Math.max(0.15, Math.min(2, z));
  canvas.setZoom(zoom); canvas.setDimensions({ width: sc.w * zoom, height: sc.h * zoom });
  $('#zoomVal').textContent = Math.round(zoom * 100) + '%';
  canvas.calcOffset(); canvas.renderAll();
}
function fitZoom() { const sc = PROJ.scenes[cur]; if (!sc) return; const st = $('#stage'); setZoom(Math.min((st.clientWidth - 60) / sc.w, 1)); }
function saveSceneNow() {
  const sc = PROJ.scenes[cur]; if (!sc || !canvas) return;
  sc.json = canvas.toJSON(PROPS);
  try { sc.thumb = canvas.toDataURL({ format: 'jpeg', quality: 0.55, multiplier: 110 / (sc.w * zoom) }); } catch (e) { sc.thumb = ''; }
}
async function openScene(i) {
  if (PROJ.scenes[cur] && canvas.getObjects().length) saveSceneNow();
  cur = Math.max(0, Math.min(i, PROJ.scenes.length - 1));
  const sc = PROJ.scenes[cur]; if (!sc) { canvas.clear(); renderScenes(); return; }
  suspend = true;
  canvas.clear(); canvas.setZoom(zoom); canvas.setDimensions({ width: sc.w * zoom, height: sc.h * zoom });
  await fontsOf(sc.json);
  await new Promise(res => canvas.loadFromJSON(sc.json, res));
  await fillFrames(canvas);
  canvas.getObjects().forEach(o => { if (o.sdRole === 'bg') o.set({ selectable: false, evented: false }); if (o.type === 'image' && o.filters && o.filters.length) o.applyFilters(); });
  canvas.requestRenderAll(); suspend = false;
  if (!HIST[sc.id]) HIST[sc.id] = { st: [JSON.stringify(canvas.toJSON(PROPS))], i: 0 };
  $('#sceneTitle').textContent = `${cur + 1}. ${sc.name} · ${sc.w}×${sc.h}px`;
  fitZoom(); renderScenes(); renderProps();
}
function changed() {
  if (suspend || !PROJ) return;
  $('#saveState').textContent = '저장 중…';
  clearTimeout(histTimer); histTimer = setTimeout(pushHist, 350);
  clearTimeout(saveTimer); saveTimer = setTimeout(saveProject, 1500);
}
function pushHist() {
  const sc = PROJ.scenes[cur]; if (!sc) return; const h = HIST[sc.id] || (HIST[sc.id] = { st: [], i: -1 });
  const j = JSON.stringify(canvas.toJSON(PROPS)); if (h.st[h.i] === j) return;
  h.st = h.st.slice(0, h.i + 1); h.st.push(j); if (h.st.length > 60) h.st.shift(); h.i = h.st.length - 1;
}
async function undoRedo(d) {
  const sc = PROJ.scenes[cur]; const h = HIST[sc.id]; if (!h) return;
  const ni = h.i + d; if (ni < 0 || ni >= h.st.length) return toast(d < 0 ? '더 되돌릴 게 없어요' : '다시 할 게 없어요', 1500);
  h.i = ni; suspend = true;
  await new Promise(res => canvas.loadFromJSON(JSON.parse(h.st[ni]), res)); await fillFrames(canvas);
  canvas.getObjects().forEach(o => { if (o.sdRole === 'bg') o.set({ selectable: false, evented: false }); if (o.type === 'image' && o.filters && o.filters.length) o.applyFilters(); });
  canvas.requestRenderAll(); suspend = false; clearTimeout(saveTimer); saveTimer = setTimeout(saveProject, 800); renderProps();
}
async function saveProject() {
  if (!PROJ) return;
  saveSceneNow();
  PROJ.name = $('#projName').value.trim() || PROJ.name; PROJ.kind = $('#projKind').value;
  const pv = $('#projProduct').value; PROJ.product_id = pv ? +pv : null; PROJ.platform = $('#platform').value;
  try { const r = await api('/design/api/projects/' + PROJ.id, { method: 'PUT', body: PROJ }); $('#saveState').textContent = '✅ 저장됨 ' + r.updated.slice(11, 16); }
  catch (e) { $('#saveState').textContent = '⚠️ 저장 실패: ' + e.message; }
  renderScenes();
}

// ─────────────────────────────────────────── 장면 목록
function renderScenes() {
  const box = $('#sceneList');
  box.innerHTML = PROJ.scenes.map((s, i) => `<div class="sc ${i === cur ? 'on' : ''}" draggable="true" data-i="${i}"><img src="${s.thumb || ''}" alt=""><div class="t"><b>${i + 1}. ${esc(s.name)}</b><small>${s.w}×${s.h}${s.type === 'thumb' ? ' · 대표' : ''}</small></div>
    <div class="ops"><button data-op="up" title="위로">▲</button><button data-op="down" title="아래로">▼</button><button data-op="dup" title="복제">⧉</button><button data-op="del" title="삭제">✕</button></div></div>`).join('') || '<p class="muted">장면이 없어요. [템플릿] 또는 [장점 분석]에서 자동 구성하거나 + 장면을 눌러 주세요.</p>';
  $$('.sc', box).forEach(el => {
    el.onclick = e => { const op = e.target.dataset.op, i = +el.dataset.i; if (op) return sceneOp(op, i); openScene(i); };
    el.ondragstart = e => e.dataTransfer.setData('text/sd-scene', el.dataset.i);
    el.ondragover = e => e.preventDefault();
    el.ondrop = e => { e.preventDefault(); const from = +e.dataTransfer.getData('text/sd-scene'), to = +el.dataset.i; if (isNaN(from) || from === to) return; saveSceneNow(); const [m] = PROJ.scenes.splice(from, 1); PROJ.scenes.splice(to, 0, m); cur = to; renderScenes(); changed(); };
  });
}
function sceneOp(op, i) {
  saveSceneNow();
  if (op === 'del') { if (!confirm('이 장면을 지울까요? (실행 취소로 되돌릴 수 없어요)')) return; PROJ.scenes.splice(i, 1); cur = Math.min(cur, PROJ.scenes.length - 1); openScene(cur); saveProject(); return; }
  if (op === 'dup') { const c = JSON.parse(JSON.stringify(PROJ.scenes[i])); c.id = uid(); c.name += ' (복제)'; PROJ.scenes.splice(i + 1, 0, c); openScene(i + 1); saveProject(); return; }
  const j = op === 'up' ? i - 1 : i + 1; if (j < 0 || j >= PROJ.scenes.length) return;
  [PROJ.scenes[i], PROJ.scenes[j]] = [PROJ.scenes[j], PROJ.scenes[i]]; if (cur === i) cur = j; else if (cur === j) cur = i; renderScenes(); saveProject();
}
function addScene(type) {
  const tpl = tplById(PROJ.template_id || META.templates[0].id);
  saveSceneNow();
  PROJ.scenes.splice(cur + 1, 0, sceneFromTemplate(type, tpl, makeCtx(), PROJ.width || 860));
  openScene(cur + 1); saveProject();
}
function buildAll(tplId, keep) {
  const tpl = tplById(tplId); const c = makeCtx(); const W = PROJ.width || 860;
  let order = (c.isYoga || tpl.yoga) ? META.yoga_order.slice() : META.scenes.map(s => s[0]);
  if (tpl.group === 'compare' && order.indexOf('compare') < 0) order.splice(order.indexOf('solution') + 1, 0, 'compare');
  if (c.isYoga || tpl.yoga) order = order.filter(t => t !== 'inconv' && t !== 'solution');
  PROJ.template_id = tpl.id;
  PROJ.scenes = [sceneFromTemplate('thumb', tpl, c, W)].concat(order.map(t => sceneFromTemplate(t, tpl, c, W)));
  cur = 1; Object.keys(HIST).forEach(k => delete HIST[k]);
  openScene(1).then(saveProject);
  toast(`✅ ${tpl.name} · 상세 ${order.length}장 + 대표 이미지로 구성했어요. 글자는 두 번 눌러 고치고, 사진은 끌어다 놓아 바꾸세요.`, 5000);
}

// ─────────────────────────────────────────── 오른쪽: 선택한 요소 설정
function renderProps() {
  const box = $('#props'); const o = canvas && canvas.getActiveObject(); const sc = PROJ && PROJ.scenes[cur];
  if (!sc) { box.innerHTML = '<p class="muted">장면을 먼저 만들어 주세요.</p>'; return; }
  const bg = sc.bg || { type: 'solid', c1: '#ffffff', c2: '#eeeeee', angle: 180 };
  let h = `<h4>장면</h4><div class="prop"><span>이름</span><input id="pSceneName" value="${esc(sc.name)}"></div>
    <div class="prop"><span>높이(px)</span><input id="pSceneH" type="number" value="${sc.h}" min="200" max="6000"></div>
    <div class="prop"><span>배경</span><select id="pBgType"><option value="solid" ${bg.type === 'solid' ? 'selected' : ''}>단색</option><option value="gradient" ${bg.type === 'gradient' ? 'selected' : ''}>그라데이션</option></select></div>
    <div class="prop"><span>색 1 / 2</span><div class="row" style="margin:0"><input id="pBg1" type="color" value="${toHex(bg.c1)}"><input id="pBg2" type="color" value="${toHex(bg.c2 || '#ffffff')}"></div></div>
    <div class="prop"><span>방향(도)</span><input id="pBgAng" type="range" min="0" max="360" value="${bg.angle || 180}"></div>`;
  if (o) {
    const isText = o.type === 'textbox', isImg = o.type === 'image', isFrame = o.sdFrame;
    h += `<h4>선택: ${esc(o.name || o.type)}</h4><div class="btns"><button class="b sm" data-a="dup">⧉ 복제</button><button class="b sm" data-a="del">🗑 삭제</button><button class="b sm" data-a="front">맨 앞</button><button class="b sm" data-a="fwd">앞으로</button><button class="b sm" data-a="back">뒤로</button><button class="b sm" data-a="center">가운데</button><button class="b sm" data-a="lock">${o.lockMovementX ? '🔓 풀기' : '🔒 잠금'}</button></div>
      <div class="prop"><span>투명도</span><input id="pOpacity" type="range" min="0" max="1" step="0.05" value="${o.opacity == null ? 1 : o.opacity}"></div>
      <div class="prop"><span>회전</span><input id="pAngle" type="range" min="-180" max="180" value="${Math.round(o.angle || 0) > 180 ? Math.round(o.angle) - 360 : Math.round(o.angle || 0)}"></div>`;
    if (isText) {
      const fi = fontInfo(o.fontFamily), warn = fi && !fi.hangul && /[가-힣]/.test(o.text);
      h += `<h4>글자</h4><div class="prop"><span>폰트</span><select id="pFont">${META.fonts.map(f => `<option value="${esc(f.family)}" ${f.family === o.fontFamily ? 'selected' : ''}>${esc(f.label)}${f.hangul ? '' : ' (한글X)'}</option>`).join('')}</select></div>
        ${warn ? '<p class="bad">⚠️ 이 폰트는 한글이 없어 다른 글꼴로 보여요</p>' : ''}
        <div class="prop"><span>크기</span><input id="pSize" type="number" value="${Math.round(o.fontSize)}"></div>
        <div class="prop"><span>자간</span><input id="pCs" type="range" min="-100" max="800" value="${o.charSpacing || 0}"></div>
        <div class="prop"><span>행간</span><input id="pLh" type="range" min="0.8" max="2.5" step="0.05" value="${o.lineHeight || 1.3}"></div>
        <div class="prop"><span>색</span><input id="pColor" type="color" value="${toHex(o.fill)}"></div>
        <div class="btns"><button class="b sm" data-a="bold">굵게</button><button class="b sm" data-a="italic">기울임</button><button class="b sm" data-a="al">왼쪽</button><button class="b sm" data-a="ac">가운데</button><button class="b sm" data-a="ar">오른쪽</button><button class="b sm" data-a="shadow">그림자</button></div>
        <div class="prop"><span>글자 배경</span><input id="pTextBg" type="color" value="${toHex(o.textBackgroundColor || '#ffffff')}"></div><button class="b sm" data-a="nobgtext">글자 배경 없애기</button>`;
    } else if (o.type === 'rect' || o.type === 'circle' || o.type === 'triangle' || o.type === 'polygon' || o.type === 'path' || o.type === 'ellipse') {
      h += `<h4>도형</h4><div class="prop"><span>채우기</span><input id="pFill" type="color" value="${toHex(typeof o.fill === 'string' ? o.fill : '#cccccc')}"></div>
        <div class="prop"><span>테두리</span><input id="pStroke" type="color" value="${toHex(o.stroke || '#000000')}"></div>
        <div class="prop"><span>두께</span><input id="pSw" type="range" min="0" max="30" value="${o.strokeWidth || 0}"></div>
        ${o.type === 'rect' ? `<div class="prop"><span>모서리</span><input id="pRx" type="range" min="0" max="300" value="${o.rx || 0}"></div>` : ''}`;
      if (isFrame) h += '<p class="muted">📷 사진 칸이에요. 왼쪽 [사진]에서 사진을 끌어다 놓거나 클릭하세요.</p>';
    }
    if (isImg) {
      const F = o.fx || {};
      h += `<h4>사진 조건</h4>${isFrame ? `<div class="prop"><span>확대(자르기)</span><input id="pZoom" type="range" min="1" max="4" step="0.05" value="${o.zoom || 1}"></div>
        <div class="prop"><span>좌우 위치</span><input id="pPanX" type="range" min="0" max="1" step="0.01" value="${o.panX == null ? 0.5 : o.panX}"></div>
        <div class="prop"><span>위아래 위치</span><input id="pPanY" type="range" min="0" max="1" step="0.01" value="${o.panY == null ? 0.5 : o.panY}"></div>
        <div class="prop"><span>모양</span><select id="pShape"><option value="rect">사각</option><option value="round" ${o.frameShape === 'round' ? 'selected' : ''}>둥근 사각</option><option value="circle" ${o.frameShape === 'circle' ? 'selected' : ''}>원</option></select></div>
        <div class="prop"><span>모서리</span><input id="pRad" type="range" min="0" max="200" value="${o.radius || 0}"></div>` : ''}
        <div class="prop"><span>밝기</span><input id="fxB" type="range" min="-0.5" max="0.5" step="0.02" value="${F.b || 0}"></div>
        <div class="prop"><span>대비</span><input id="fxC" type="range" min="-0.5" max="0.5" step="0.02" value="${F.c || 0}"></div>
        <div class="prop"><span>채도</span><input id="fxS" type="range" min="-1" max="1" step="0.05" value="${F.s || 0}"></div>
        <div class="prop"><span>흐림</span><input id="fxBl" type="range" min="0" max="0.5" step="0.02" value="${F.bl || 0}"></div>
        <div class="prop"><span>흑백</span><input id="fxG" type="checkbox" ${F.g ? 'checked' : ''} style="width:auto"></div>
        <div class="prop"><span>테두리</span><div class="row" style="margin:0"><input id="pImgStroke" type="color" value="${toHex(o.stroke || '#ffffff')}"><input id="pImgSw" type="number" min="0" max="40" value="${o.strokeWidth || 0}" style="width:70px"></div></div>
        <div class="btns"><button class="b sm" data-a="flip">좌우 뒤집기</button><button class="b sm" data-a="nobg" ${META.nobg ? '' : 'disabled title="rembg 설치 필요"'}>✂ 누끼(배경 지우기)</button><button class="b sm" data-a="fxreset">사진 조건 초기화</button></div>`;
    }
  } else h += '<p class="muted">캔버스에서 글자·사진·도형을 눌러 선택하세요. 두 번 누르면 글자를 바로 고쳐요. Delete 키로 삭제, Ctrl+Z 실행 취소.</p>';
  box.innerHTML = h;
  const on = (id, ev, fn) => { const el = $('#' + id); if (el) el.addEventListener(ev, fn); };
  on('pSceneName', 'change', e => { sc.name = e.target.value; renderScenes(); changed(); });
  on('pSceneH', 'change', e => { sc.h = Math.max(200, Math.min(6000, +e.target.value || sc.h)); const b = canvas.getObjects().find(x => x.sdRole === 'bg'); if (b) { b.set({ height: sc.h }); applyBg(); } setZoom(zoom); $('#sceneTitle').textContent = `${cur + 1}. ${sc.name} · ${sc.w}×${sc.h}px`; changed(); });
  const bgUp = () => { sc.bg = { type: $('#pBgType').value, c1: $('#pBg1').value, c2: $('#pBg2').value, angle: +$('#pBgAng').value }; applyBg(); changed(); };
  ['pBgType', 'pBg1', 'pBg2', 'pBgAng'].forEach(id => on(id, 'input', bgUp));
  if (!o) return;
  const set = (k, v) => { o.set(k, v); if (o.type === 'textbox') { o.initDimensions && o.initDimensions(); } o.setCoords(); canvas.requestRenderAll(); changed(); };
  on('pOpacity', 'input', e => set('opacity', +e.target.value)); on('pAngle', 'input', e => set('angle', +e.target.value));
  on('pFont', 'change', e => { const f = e.target.value; set('fontFamily', f); renderProps(); loadFont(f).then(() => { fabric.util.clearFabricFontCache(f); o.initDimensions(); canvas.requestRenderAll(); }); });
  on('pSize', 'change', e => set('fontSize', +e.target.value)); on('pCs', 'input', e => set('charSpacing', +e.target.value)); on('pLh', 'input', e => set('lineHeight', +e.target.value));
  on('pColor', 'input', e => set('fill', e.target.value)); on('pTextBg', 'input', e => set('textBackgroundColor', e.target.value));
  on('pFill', 'input', e => set('fill', e.target.value)); on('pStroke', 'input', e => set('stroke', e.target.value)); on('pSw', 'input', e => set('strokeWidth', +e.target.value)); on('pRx', 'input', e => { set('rx', +e.target.value); set('ry', +e.target.value); });
  const refit = () => { fitFrame(o); canvas.requestRenderAll(); changed(); };
  on('pZoom', 'input', e => { o.zoom = +e.target.value; refit(); }); on('pPanX', 'input', e => { o.panX = +e.target.value; refit(); }); on('pPanY', 'input', e => { o.panY = +e.target.value; refit(); });
  on('pShape', 'change', e => { o.frameShape = e.target.value; refit(); }); on('pRad', 'input', e => { o.radius = +e.target.value; refit(); });
  on('pImgStroke', 'input', e => set('stroke', e.target.value)); on('pImgSw', 'input', e => set('strokeWidth', +e.target.value));
  const fx = () => { o.fx = { b: +$('#fxB').value, c: +$('#fxC').value, s: +$('#fxS').value, bl: +$('#fxBl').value, g: $('#fxG').checked }; applyFx(o); canvas.requestRenderAll(); changed(); };
  ['fxB', 'fxC', 'fxS', 'fxBl', 'fxG'].forEach(id => on(id, 'input', fx));
  $$('[data-a]', box).forEach(b => b.onclick = () => propAction(b.dataset.a, o));
}
function applyFx(o) {
  const F = o.fx || {}, f = fabric.Image.filters, L = [];
  if (F.b) L.push(new f.Brightness({ brightness: F.b })); if (F.c) L.push(new f.Contrast({ contrast: F.c })); if (F.s) L.push(new f.Saturation({ saturation: F.s }));
  if (F.bl) L.push(new f.Blur({ blur: F.bl })); if (F.g) L.push(new f.Grayscale());
  o.filters = L; o.applyFilters();
}
function applyBg() {
  const sc = PROJ.scenes[cur], b = canvas.getObjects().find(x => x.sdRole === 'bg'); if (!b) return;
  b.set({ width: sc.w, height: sc.h });
  b.set('fill', sc.bg.type === 'gradient' ? new fabric.Gradient(gradientFill(sc.bg, sc.w, sc.h)) : sc.bg.c1); canvas.requestRenderAll();
}
function toHex(c) { if (!c || typeof c !== 'string') return '#ffffff'; if (/^#[0-9a-f]{6}$/i.test(c)) return c; if (/^#[0-9a-f]{3}$/i.test(c)) return '#' + c.slice(1).split('').map(x => x + x).join(''); const m = c.match(/\d+/g); return m ? '#' + m.slice(0, 3).map(x => (+x).toString(16).padStart(2, '0')).join('') : '#ffffff'; }
async function propAction(a, o) {
  if (a === 'del') { canvas.remove(o); canvas.discardActiveObject(); }
  else if (a === 'dup') { o.clone(cl => { cl.set({ left: o.left + 20, top: o.top + 20 }); PROPS.forEach(k => { if (o[k] !== undefined) cl[k] = o[k]; }); if (cl.sdFrame && cl.type === 'image') fitFrame(cl); canvas.add(cl); canvas.setActiveObject(cl); }, PROPS); }
  else if (a === 'front') o.bringToFront(); else if (a === 'fwd') o.bringForward(); else if (a === 'back') { o.sendBackwards(); const b = canvas.getObjects().find(x => x.sdRole === 'bg'); if (b) b.sendToBack(); }
  else if (a === 'center') { o.centerH(); o.setCoords(); }
  else if (a === 'lock') { const l = !o.lockMovementX; o.set({ lockMovementX: l, lockMovementY: l, lockScalingX: l, lockScalingY: l, lockRotation: l, hasControls: !l }); }
  else if (a === 'bold') o.set('fontWeight', o.fontWeight === 'bold' ? 'normal' : 'bold'); else if (a === 'italic') o.set('fontStyle', o.fontStyle === 'italic' ? 'normal' : 'italic');
  else if (a === 'al' || a === 'ac' || a === 'ar') o.set('textAlign', { al: 'left', ac: 'center', ar: 'right' }[a]);
  else if (a === 'shadow') o.set('shadow', o.shadow ? null : new fabric.Shadow({ color: 'rgba(0,0,0,.35)', blur: 8, offsetX: 2, offsetY: 2 }));
  else if (a === 'nobgtext') o.set('textBackgroundColor', '');
  else if (a === 'flip') o.set('flipX', !o.flipX);
  else if (a === 'fxreset') { o.fx = {}; applyFx(o); }
  else if (a === 'nobg') {
    toast('✂ 배경 지우는 중… (처음엔 1분 정도)', 60000);
    try { const raw = decodeURIComponent((o.src || o.getSrc()).replace(/^.*[?&]u=/, '')); const r = await api('/design/api/nobg', { method: 'POST', body: { url: (o.src || '').startsWith('/design/file/') ? o.src : raw } }); await setFramePhoto(o, r.url); addAsset(r.url, '누끼'); toast('✅ 배경을 지웠어요'); }
    catch (e) { toast('⚠️ ' + e.message); }
    return;
  }
  canvas.requestRenderAll(); changed(); renderProps();
}

// ─────────────────────────────────────────── 사진 (올리기 · 보관)
async function uploadFiles(files) {
  const fd = new FormData(); fd.append('project_id', PROJ.id); [...files].forEach(f => fd.append('files', f));
  toast('📤 올리는 중… ' + files.length + '장', 20000);
  const r = await api('/design/api/upload', { method: 'POST', body: fd });
  r.files.forEach(f => addAsset(f.url, f.name, true));
  toast(`✅ ${r.files.length}장 올렸어요` + (r.errors.length ? ' · 실패: ' + r.errors.join(', ') : ''));
  changed(); renderAssets(); return r.files;
}
function addAsset(url, name, noRender) { PROJ.assets = PROJ.assets || []; if (!PROJ.assets.some(a => a.url === url)) PROJ.assets.push({ url, name: name || '' }); if (!noRender) { renderAssets(); changed(); } }
function renderAssets() {
  const g = $('#assetGrid'); const list = PROJ.assets || [];
  g.innerHTML = list.map((a, i) => `<div class="as"><img src="${esc(a.url)}" draggable="true" data-u="${esc(a.url)}" title="${esc(a.name)}" loading="lazy"><button data-i="${i}">빼기</button></div>`).join('') || '<p class="muted">아직 사진이 없어요.</p>';
  $$('img', g).forEach(im => { im.ondragstart = e => e.dataTransfer.setData('text/sd-photo', im.dataset.u); im.onclick = () => { const o = canvas.getActiveObject(); if (o && o.sdFrame) setFramePhoto(o, im.dataset.u); else addPhotoAt(im.dataset.u, { clientX: 0, clientY: 0, target: canvas.upperCanvasEl, __center: true }); }; });
  $$('button', g).forEach(b => b.onclick = () => { PROJ.assets.splice(+b.dataset.i, 1); renderAssets(); changed(); });
}

// ─────────────────────────────────────────── 요소 넣기
function addObj(o) { const sc = PROJ.scenes[cur]; if (!o.left) o.set({ left: sc.w / 2 - (o.width || 100) * (o.scaleX || 1) / 2, top: Math.min(sc.h / 2, 300) }); canvas.add(o); canvas.setActiveObject(o); canvas.requestRenderAll(); }
function tpl() { return tplById(PROJ.template_id || META.templates[0].id); }
const SHAPES = { '▭': () => new fabric.Rect({ width: 260, height: 160, fill: tpl().palette.ac, name: '사각형' }), '▢': () => new fabric.Rect({ width: 260, height: 160, rx: 24, ry: 24, fill: tpl().palette.bg2, stroke: tpl().palette.ac, strokeWidth: 3, name: '둥근 사각형' }),
  '●': () => new fabric.Circle({ radius: 80, fill: tpl().palette.ac, name: '원' }), '▲': () => new fabric.Triangle({ width: 160, height: 140, fill: tpl().palette.ac, name: '삼각형' }),
  '―': () => new fabric.Line([0, 0, 300, 0], { stroke: tpl().palette.ac, strokeWidth: 4, name: '선' }), '┅': () => new fabric.Line([0, 0, 300, 0], { stroke: tpl().palette.ac, strokeWidth: 3, strokeDashArray: [10, 8], name: '점선' }),
  '★': () => new fabric.Polygon(star(5, 80, 36), { fill: '#f59e0b', name: '별' }), '➜': () => new fabric.Path('M0 20 L70 20 L70 0 L110 35 L70 70 L70 50 L0 50 Z', { fill: tpl().palette.ac, name: '화살표' }) };
function star(n, R, r) { const p = []; for (let i = 0; i < n * 2; i++) { const a = Math.PI / n * i - Math.PI / 2, rr = i % 2 ? r : R; p.push({ x: R + Math.cos(a) * rr, y: R + Math.sin(a) * rr }); } return p; }
const ICONS = ['✓', '✕', '★', '♥', '☀', '❄', '⚡', '◎', '◆', '✦', '❶', '❷', '❸', '❹', '💧', '🌿', '🔥', '🛡', '📦', '🚚', '🧺', '🧘', '👟', '🐾', '🚗', '✈', '🧳', '🏠', '⏱', '📏'];
function addElement(k) {
  const P = tpl().palette, ft = tpl().font_title, fb = tpl().font_body;
  if (k === 'advbox') { const r = new fabric.Rect({ width: 360, height: 150, rx: 18, ry: 18, fill: P.bg2, stroke: P.ac, strokeWidth: 3 }); const t1 = new fabric.Textbox('장점 제목', { left: 24, top: 24, width: 312, fontSize: 30, fontFamily: ft, fontWeight: 'bold', fill: P.tx }); const t2 = new fabric.Textbox('확인된 사실로 설명을 적어 주세요', { left: 24, top: 74, width: 312, fontSize: 19, fontFamily: fb, fill: P.tx }); addObj(new fabric.Group([r, t1, t2], { name: '장점 강조 박스', subTargetCheck: true })); }
  else if (k === 'badge') { const c = new fabric.Circle({ radius: 70, fill: P.ac }); const t = new fabric.Textbox('NEW', { width: 140, top: 50, fontSize: 30, fontWeight: 'bold', fill: '#fff', textAlign: 'center', fontFamily: ft }); addObj(new fabric.Group([c, t], { name: '원형 배지' })); }
  else if (k === 'pill') { const r = new fabric.Rect({ width: 220, height: 50, rx: 25, ry: 25, fill: P.ac }); const t = new fabric.Textbox('POINT 01', { width: 220, top: 12, fontSize: 22, fontWeight: 'bold', fill: '#fff', textAlign: 'center', fontFamily: fb }); addObj(new fabric.Group([r, t], { name: '알약 라벨' })); }
  else if (k === 'bubble') { const p = new fabric.Path('M20 0 H300 Q320 0 320 20 V110 Q320 130 300 130 H90 L50 170 L60 130 H20 Q0 130 0 110 V20 Q0 0 20 0 Z', { fill: '#1f2937' }); const t = new fabric.Textbox('이런 고민 있으셨죠?', { left: 20, top: 46, width: 280, fontSize: 26, fill: '#fff', textAlign: 'center', fontFamily: ft, fontWeight: 'bold' }); addObj(new fabric.Group([p, t], { name: '말풍선' })); }
  else if (k === 'frame' || k === 'frameCircle') { addObj(new fabric.Rect({ width: 400, height: 400, fill: '#ddd6ce', sdFrame: true, frameShape: k === 'frame' ? 'rect' : 'circle', rx: k === 'frame' ? 0 : 200, ry: k === 'frame' ? 0 : 200, zoom: 1, panX: 0.5, panY: 0.5, name: '사진 칸' })); }
  changed();
}
function addText(kind) {
  const P = tpl().palette;
  const d = { h1: ['큰 제목을 적어 주세요', 56, tpl().font_title, 'bold'], h2: ['작은 제목', 34, tpl().font_title, 'bold'], p: ['본문을 적어 주세요. 확인된 사실만 써 주세요.', 22, tpl().font_body, 'normal'], en: ['COLLECTION', 44, 'Cormorant Garamond', 'normal'] }[kind];
  const t = new fabric.Textbox(d[0], { width: 620, fontSize: d[1], fontFamily: d[2], fontWeight: d[3], fill: P.tx, textAlign: 'center', name: '글자', charSpacing: kind === 'en' ? 300 : 0 });
  addObj(t); changed();
  loadFont(d[2]).then(() => { fabric.util.clearFabricFontCache(d[2]); t.initDimensions(); canvas.requestRenderAll(); });   // 글꼴은 받아지는 대로 다시 그림
}
function tableDialog(kind) {
  const c = makeCtx();
  const def = kind === 'size' ? (c.sizeRows.length ? c.sizeRows : [['사이즈', '가슴', '허리', '총장'], ['S', '', '', ''], ['M', '', '', ''], ['L', '', '', '']])
    : [['비교 항목', c.name, '일반 제품'], ...c.advs.slice(0, 3).map(a => [a.title, '✓', ''])];
  modal(kind === 'size' ? '사이즈표 만들기' : '비교표 만들기', `<p class="muted">한 줄에 한 행, 칸은 쉼표로 나눠요. 첫 줄은 제목 줄이에요.${kind === 'size' ? '' : ' 비교는 실제로 확인한 사실만 (타사 이름 X).'}</p>
    <textarea id="tbText" rows="8">${esc(def.map(r => r.join(', ')).join('\n'))}</textarea><div class="row"><button class="b pri" id="tbOk">표 넣기</button></div>`);
  $('#tbOk').onclick = () => {
    const rows = parseTable($('#tbText').value); if (!rows.length) return;
    const o = []; const sc = PROJ.scenes[cur]; const P = tpl().palette;
    tableObjs(o, rows, 0, 0, sc.w - 120, 54, P, tpl().font_body, 1, null, kind === 'size' ? null : 1);
    const g = fixGroup(o[0]);
    fabric.util.enlivenObjects([g], objs => { const grp = objs[0]; grp.set({ left: 60, top: Math.min(200, sc.h - 100), name: kind === 'size' ? '사이즈표' : '비교표' }); canvas.add(grp); canvas.setActiveObject(grp); canvas.requestRenderAll(); changed(); });
    closeModal();
  };
}

// ─────────────────────────────────────────── 템플릿 · 레퍼런스 미리보기
const PREV = {};
async function preview(tplId) {
  if (PREV[tplId]) return PREV[tplId];
  const t = tplById(tplId); const c = makeCtx(); const sc = sceneFromTemplate('hero', t, c, 860);
  await fontsOf(sc.json);
  const s = new fabric.StaticCanvas(null, { width: sc.w, height: sc.h, enableRetinaScaling: false });
  await new Promise(res => s.loadFromJSON(sc.json, res)); await fillFrames(s); s.renderAll();
  let u = ''; try { u = s.toDataURL({ format: 'jpeg', quality: 0.6, multiplier: 240 / sc.w }); } catch (e) { u = ''; }
  s.dispose(); PREV[tplId] = u; return u;
}
function renderTemplates() {
  const g = $('#tplGroup').value; const list = META.templates.filter(t => !g || t.group === g);
  const rec = (PROJ.analysis && PROJ.analysis.templates) || [];
  $('#tplGrid').innerHTML = list.map(t => `<div class="card"><img data-tpl="${t.id}" alt=""><div class="ci"><b>${esc(t.name)}${rec.includes(t.id) ? ' ⭐추천' : ''}</b><small>${esc(t.font_title)} · ${esc(t.deco)} · ${esc(t.recommend)}</small>
    <div class="row" style="margin:2px 0 0"><button class="b sm pri" data-all="${t.id}">전체 적용</button><button class="b sm" data-one="${t.id}">이 장면만</button></div></div></div>`).join('');
  $$('[data-all]').forEach(b => b.onclick = () => { if (PROJ.scenes.length && !confirm('장면을 이 템플릿으로 새로 구성할까요? 지금 장면은 사라져요 (먼저 보관함에서 복제해 두면 안전해요).')) return; buildAll(b.dataset.all); });
  $$('[data-one]').forEach(b => b.onclick = () => { const sc = PROJ.scenes[cur]; if (!sc) return addScene('hero'); const n = sceneFromTemplate(sc.type, tplById(b.dataset.one), makeCtx(), PROJ.width || 860); n.id = sc.id; n.name = sc.name; PROJ.scenes[cur] = n; HIST[sc.id] = null; delete HIST[sc.id]; openScene(cur).then(saveProject); });
  lazyPreviews($$('img[data-tpl]', $('#tplGrid')));
}
async function lazyPreviews(imgs) { for (const im of imgs) { if (!im.isConnected) return; im.src = await preview(im.dataset.tpl); } }
function renderRefs() {
  const g = $('#refGroup').value; const list = META.references.filter(r => !g || r.group === g);
  $('#refGrid').innerHTML = list.map(r => `<div class="card"><img ${r.image ? `src="${r.image}"` : `data-tpl="${r.template}"`} alt="" loading="lazy"><div class="ci">
    <span class="tag ${r.kind.startsWith('실제') ? 'real' : 'self'}">${esc(r.kind)}</span><b>${esc(r.title)}</b>
    <small>특징: ${esc(r.feature)}<br>색: ${esc(r.color)}<br>폰트: ${esc(r.font)}<br>사진: ${esc(r.image_layout)} · 글: ${esc(r.text_layout)}<br>추천: ${esc(r.recommend)}</small>
    ${r.source ? `<a href="${esc(r.source)}" target="_blank" rel="noopener" class="muted">출처 열기 ↗</a>` : ''}<button class="b sm" data-ref-tpl="${r.template}">이 스타일로 구성</button></div></div>`).join('');
  $$('[data-ref-tpl]').forEach(b => b.onclick = () => { if (PROJ.scenes.length && !confirm('이 스타일의 템플릿으로 장면을 새로 구성할까요?')) return; buildAll(b.dataset.refTpl); });
  lazyPreviews($$('img[data-tpl]', $('#refGrid')));
  $('#refSites').innerHTML = META.ref_sites.map(([n, u]) => `<a href="${u}" target="_blank" rel="noopener">${esc(n)} ↗</a>`).join('');
}

// ─────────────────────────────────────────── 장점 분석
async function analyze(useAi) {
  const body = { product_id: $('#anProduct').value, url: $('#anUrl').value, number: $('#anNumber').value, title: $('#anTitle').value, desc: $('#anDesc').value, keyword: $('#anKeyword').value, use_ai: !!useAi };
  $('#anResult').innerHTML = '<p class="muted">분석 중…</p>';
  try { const r = await api('/design/api/analyze', { method: 'POST', body }); PROJ.analysis = r; if (body.product_id && !PROJ.product_id) { PROJ.product_id = +body.product_id; $('#projProduct').value = body.product_id; } renderAnalysis(); changed(); }
  catch (e) { $('#anResult').innerHTML = '<p class="bad">⚠️ ' + esc(e.message) + '</p>'; }
}
function renderAnalysis() {
  const a = PROJ.analysis; if (!a) { $('#anResult').innerHTML = ''; return; }
  const li = arr => (arr || []).map(x => `<li>${esc(x)}</li>`).join('');
  $('#anResult').innerHTML = `<h4>분석 결과 <small class="muted">${esc(a.how)}</small></h4>
    <label>메인 광고 문구</label><input id="aMain" value="${esc(a.main_copy)}"><label>보조 문구</label><input id="aSub" value="${esc(a.sub_copy)}">
    <label>핵심 장점 (원문 근거)</label>${(a.adv_copy || []).map((x, i) => `<div class="an-adv"><input data-adv-t="${i}" value="${esc(x.title)}"><input data-adv-d="${i}" value="${esc(x.desc)}" placeholder="설명"><small class="muted">근거: ${esc((a.advantages[i] || {}).evidence || '')}</small></div>`).join('') || '<p class="bad">찾은 장점이 없어요</p>'}
    <label>고객 고민</label><ul>${li(a.pains)}</ul><label>구매 이유</label><ul>${li(a.reasons)}</ul><label>차별점</label><ul>${li(a.differentiators)}</ul>
    <label>주요 고객층</label><p>${esc(a.target)}</p><label>쿠팡 상품명</label><input id="aName" value="${esc(a.coupang_name)}">
    <label>롱테일 키워드</label><p>${(a.longtail || []).map(esc).join(', ')}</p>
    ${(a.cautions || []).length ? `<label>⚠️ 확인 필요</label><ul class="bad">${li(a.cautions)}</ul>` : ''}
    <label>추천 디자인</label><p>${(a.templates || []).map(id => esc(tplById(id).name)).join(', ')}</p>
    <div class="row"><button class="b pri" id="btnBuildFromAn">이 분석으로 상세 자동 구성</button></div>`;
  const sync = () => { a.main_copy = $('#aMain').value; a.sub_copy = $('#aSub').value; a.coupang_name = $('#aName').value; $$('[data-adv-t]').forEach(el => { a.adv_copy[+el.dataset.advT].title = el.value; }); $$('[data-adv-d]').forEach(el => { a.adv_copy[+el.dataset.advD].desc = el.value; }); changed(); };
  $$('#anResult input').forEach(el => el.addEventListener('change', sync));
  $('#btnBuildFromAn').onclick = () => { sync(); if (PROJ.scenes.length && !confirm('지금 장면을 분석 결과로 새로 구성할까요?')) return; buildAll((a.templates || [])[0] || META.templates[0].id); };
}

// ─────────────────────────────────────────── 📸 사진만 넣으면 자동 완성 (AI가 사진을 보고 문구 → 15장 구성 → 폰트 점검)
async function autoFromPhotos() {
  const urls = (PROJ.assets || []).map(a => a.url);
  const all = urls.length ? urls : makeCtx().photos;
  if (!all.length) { switchTab('photos'); return toast('📤 먼저 상품 사진을 올려 주세요 (여러 장 한 번에 가능). 올린 뒤 다시 누르면 돼요.', 6000); }
  const memo = [$('#anKeyword').value, $('#anTitle').value, $('#anDesc').value].filter(Boolean).join('\n');
  toast('✨ 사진 ' + Math.min(all.length, 6) + '장을 보고 장점·문구를 만드는 중… (AI 키가 있으면 1회 호출)', 120000);
  try {
    const r = await api('/design/api/auto-photos', { method: 'POST', body: { project_id: PROJ.id, product_id: $('#projProduct').value || null, urls: all, memo } });
    PROJ.analysis = r; renderAnalysis();
    buildAll((r.templates || [])[0] || META.templates[0].id);
    setTimeout(() => {
      const iss = fontIssues().filter(x => x.indexOf('불러오지') < 0);
      if (iss.length) { fixFonts(); openScene(cur); }
      toast('✅ 자동 완성: ' + esc(r.how) + (r.cautions && r.cautions.length ? '<br>⚠️ 확인 필요: ' + r.cautions.map(esc).join(' · ') : '') + '<br>글자는 두 번 눌러 고치고, [⬇ 다운로드]나 [🔗 상품에 연결]로 마무리하세요.', 12000);
    }, 1500);
  } catch (e) { toast('⚠️ ' + esc(e.message), 8000); }
}

// ─────────────────────────────────────────── 내보내기 (PNG·JPG·ZIP·세로 연결·쇼핑몰 규격)
async function renderSceneURL(sc, outW, fmt, q) {
  await fontsOf(sc.json);
  const s = new fabric.StaticCanvas(null, { width: sc.w, height: sc.h, enableRetinaScaling: false });
  await new Promise(res => s.loadFromJSON(sc.json, res)); await fillFrames(s);
  s.getObjects().forEach(o => { if (o.type === 'image' && o.filters && o.filters.length) o.applyFilters(); });
  s.renderAll();
  const u = s.toDataURL({ format: fmt === 'png' ? 'png' : 'jpeg', quality: q || 0.92, multiplier: outW / sc.w }); s.dispose(); return u;
}
function dataToBlob(u) { const [h, b] = u.split(','); const bin = atob(b); const a = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) a[i] = bin.charCodeAt(i); return new Blob([a], { type: h.match(/:(.*?);/)[1] }); }
function download(blob, name) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1500); }
function detailScenes() { return PROJ.scenes.filter(s => s.type !== 'thumb'); }
function fontIssues() {
  const out = []; PROJ.scenes.forEach((sc, i) => (sc.json.objects || []).forEach(function walk(o) {
    (o.objects || []).forEach(walk);
    if (!o.fontFamily) return; const f = fontInfo(o.fontFamily);
    if (!f) out.push(`${i + 1}장 '${String(o.text).slice(0, 12)}': 목록에 없는 폰트 (${o.fontFamily})`);
    else if (!f.hangul && /[가-힣]/.test(o.text || '')) out.push(`${i + 1}장 '${String(o.text).slice(0, 12)}': ${f.label} 폰트는 한글이 없어요`);
    else if (!document.fonts.check('16px "' + o.fontFamily + '"', '가')) out.push(`${i + 1}장: ${f.label} 폰트를 불러오지 못했어요 (인터넷 연결 확인) → 기본 글꼴로 나올 수 있어요`);
  }));
  return [...new Set(out)];
}
function fixFonts() { PROJ.scenes.forEach(sc => (sc.json.objects || []).forEach(function walk(o) { (o.objects || []).forEach(walk); if (o.fontFamily) { const f = fontInfo(o.fontFamily); if (!f || (!f.hangul && /[가-힣]/.test(o.text || ''))) o.fontFamily = 'Noto Sans KR'; } })); }
async function stitch(urls, maxH) {   // 세로로 이어 붙이고 maxH 넘으면 나누기
  const ims = await Promise.all(urls.map(u => new Promise(r => { const i = new Image(); i.onload = () => r(i); i.src = u; })));
  const W = ims[0].width, parts = []; let cur = [], h = 0;
  ims.forEach(i => { if (maxH && h + i.height > maxH && cur.length) { parts.push(cur); cur = []; h = 0; } cur.push(i); h += i.height; });
  if (cur.length) parts.push(cur);
  const out = [];
  for (const p of parts) {
    const H = p.reduce((a, i) => a + i.height, 0);
    const slices = []; // 장면 한 장이 maxH보다 크면 그 장면도 잘라요
    if (maxH && H > maxH) { for (let y = 0; y < H; y += maxH) slices.push([y, Math.min(maxH, H - y)]); } else slices.push([0, H]);
    const full = document.createElement('canvas'); full.width = W; full.height = H; const g = full.getContext('2d'); let y = 0; p.forEach(i => { g.drawImage(i, 0, y); y += i.height; });
    for (const [sy, sh] of slices) { const c = document.createElement('canvas'); c.width = W; c.height = sh; c.getContext('2d').drawImage(full, 0, sy, W, sh, 0, 0, W, sh); out.push(c); }
  }
  return out;
}
async function canvasJpeg(c, mb) { let q = 0.92, u; do { u = c.toDataURL('image/jpeg', q); q -= 0.08; } while (mb && u.length * 0.75 > mb * 1048576 && q > 0.4); return u; }
function platformCfg() { const id = $('#platform').value; const p = META.platforms[id]; const ov = (PROJ.out || {})[id] || {}; return Object.assign({ id }, p, ov); }
async function exportFlow() {
  saveSceneNow();
  const issues = fontIssues(); const P = platformCfg();
  modal('⬇ 다운로드', `${issues.length ? `<div class="bad">⚠️ 폰트 점검: ${issues.length}개<ul>${issues.slice(0, 8).map(x => `<li>${esc(x)}</li>`).join('')}</ul></div><button class="b sm warn" id="exFix">한글 없는 폰트를 본고딕으로 바꾸기</button>` : '<p class="ok">✅ 폰트 점검 통과 (한글 지원 글꼴만 사용)</p>'}
    <h4>출력 규격 — ${esc(P['이름'])} ${P.verified ? '<span class="tag real">확인됨</span>' : '<span class="tag self">기본값 · 공식 안내 확인</span>'}</h4><p class="muted">${esc(P.note)} · <a href="${esc(P.guide)}" target="_blank" rel="noopener">공식 안내 ↗</a></p>
    <div class="row"><label style="margin:0">상세 가로</label><input id="exW" type="number" value="${P.w}" style="width:90px"><label style="margin:0">한 장 최대 세로</label><input id="exH" type="number" value="${P.max_h}" style="width:90px"><label style="margin:0">장당 MB</label><input id="exMb" type="number" value="${P.mb}" style="width:70px"></div>
    <div class="row"><label style="margin:0">대표 이미지</label><input id="exTw" type="number" value="${P.thumb[0]}" style="width:90px">×<input id="exTh" type="number" value="${P.thumb[1]}" style="width:90px"><button class="b sm" id="exSaveCfg">이 규격 저장</button></div>
    <h4>받기</h4><div class="btns">
      <button class="b" data-ex="cur-png">지금 장면 PNG</button><button class="b" data-ex="cur-jpg">지금 장면 JPG</button>
      <button class="b" data-ex="zip-jpg">장면별 JPG 전체 ZIP</button><button class="b" data-ex="zip-png">장면별 PNG 전체 ZIP</button>
      <button class="b pri" data-ex="long">세로 연결 (규격대로 나눔)</button><button class="b" data-ex="long1">세로 연결 1장 (나누지 않음)</button>
      <button class="b" data-ex="thumb">대표 이미지</button><button class="b" data-ex="photos">추가 상품사진 ZIP</button><button class="b" data-ex="all">전체 ZIP (대표+상세+사진)</button></div><div id="exMsg" class="muted"></div>`);
  if ($('#exFix')) $('#exFix').onclick = () => { fixFonts(); openScene(cur); saveProject(); closeModal(); toast('✅ 한글 지원 폰트로 바꿨어요. 다시 다운로드를 눌러 주세요.'); };
  $('#exSaveCfg').onclick = () => { PROJ.out = PROJ.out || {}; PROJ.out[P.id] = { w: +$('#exW').value, max_h: +$('#exH').value, mb: +$('#exMb').value, thumb: [+$('#exTw').value, +$('#exTh').value] }; changed(); toast('규격을 이 프로젝트에 저장했어요'); };
  $$('[data-ex]').forEach(b => b.onclick = () => doExport(b.dataset.ex).catch(e => { $('#exMsg').textContent = '⚠️ ' + e.message; }));
}
async function doExport(k) {
  const W = +$('#exW').value || 860, MH = +$('#exH').value || 0, MB = +$('#exMb').value || 10, nm = (PROJ.name || 'detail').replace(/[^\w가-힣]+/g, '_');
  const msg = t => { $('#exMsg').textContent = t; };
  const ds = detailScenes();
  if (k === 'cur-png' || k === 'cur-jpg') { const sc = PROJ.scenes[cur]; const u = await renderSceneURL(sc, sc.type === 'thumb' ? +$('#exTw').value : W, k.endsWith('png') ? 'png' : 'jpg'); download(dataToBlob(u), `${nm}_${String(cur + 1).padStart(2, '0')}.${k.endsWith('png') ? 'png' : 'jpg'}`); return msg('✅ 받았어요'); }
  const zip = new JSZip();
  const addScenes = async (fmt, folder) => { for (let i = 0; i < ds.length; i++) { msg(`만드는 중… ${i + 1}/${ds.length}`); const u = await renderSceneURL(ds[i], W, fmt); (folder ? zip.folder(folder) : zip).file(`${String(i + 1).padStart(2, '0')}_${ds[i].name.replace(/[^\w가-힣]+/g, '_')}.${fmt}`, u.split(',')[1], { base64: true }); } };
  const thumbURL = async () => { const t = PROJ.scenes.find(s => s.type === 'thumb') || sceneFromTemplate('thumb', tpl(), makeCtx(), 1000); return renderSceneURL(t, +$('#exTw').value || 1000, 'jpg'); };
  const longParts = async (maxH) => { const urls = []; for (let i = 0; i < ds.length; i++) { msg(`만드는 중… ${i + 1}/${ds.length}`); urls.push(await renderSceneURL(ds[i], W, 'png')); } return stitch(urls, maxH); };
  const photos = async (folder) => { const list = (PROJ.assets || []).map(a => a.url).concat((makeCtx().photos || [])); const uniq = [...new Set(list)]; for (let i = 0; i < uniq.length; i++) { msg(`사진 모으는 중… ${i + 1}/${uniq.length}`); try { const b = await (await fetch(uniq[i])).blob(); (folder ? zip.folder(folder) : zip).file(`photo_${String(i + 1).padStart(2, '0')}.${b.type.includes('png') ? 'png' : 'jpg'}`, b); } catch (e) { } } return uniq.length; };
  if (k === 'zip-jpg' || k === 'zip-png') { await addScenes(k.endsWith('png') ? 'png' : 'jpg'); }
  else if (k === 'long' || k === 'long1') { const parts = await longParts(k === 'long' ? MH : 0); if (k === 'long1' && parts.length === 1) { download(dataToBlob(await canvasJpeg(parts[0], 0)), `${nm}_long.jpg`); return msg('✅ 세로 연결 1장을 받았어요'); } for (let i = 0; i < parts.length; i++) zip.file(`${nm}_long_${String(i + 1).padStart(2, '0')}.jpg`, (await canvasJpeg(parts[i], MB)).split(',')[1], { base64: true }); }
  else if (k === 'thumb') { download(dataToBlob(await thumbURL()), `${nm}_대표.jpg`); return msg('✅ 대표 이미지를 받았어요'); }
  else if (k === 'photos') { const n = await photos(); if (!n) return msg('사진이 없어요'); }
  else if (k === 'all') { zip.file(`${nm}_대표.jpg`, (await thumbURL()).split(',')[1], { base64: true }); await addScenes('jpg', '장면별'); const parts = await longParts(MH); for (let i = 0; i < parts.length; i++) zip.folder('쇼핑몰_업로드용').file(`${nm}_${String(i + 1).padStart(2, '0')}.jpg`, (await canvasJpeg(parts[i], MB)).split(',')[1], { base64: true }); await photos('상품사진'); }
  msg('ZIP 묶는 중…'); const blob = await zip.generateAsync({ type: 'blob' }); download(blob, `${nm}_${k}.zip`); msg(`✅ ZIP을 받았어요 (${(blob.size / 1048576).toFixed(1)}MB)`);
}
async function attachToProduct() {
  saveSceneNow();
  const pid = $('#projProduct').value; if (!pid) return toast('위쪽에서 연결할 상품을 먼저 골라 주세요');
  const issues = fontIssues(); if (issues.length && !confirm('폰트 점검에서 문제가 있어요:\n' + issues.slice(0, 5).join('\n') + '\n\n그래도 연결할까요?')) return;
  const P = platformCfg(); toast('상품 상세로 연결할 이미지 만드는 중…', 60000);
  const urls = []; for (const sc of detailScenes()) urls.push(await renderSceneURL(sc, P.w, 'png'));
  const parts = await stitch(urls, P.max_h); const files = [];
  for (let i = 0; i < parts.length; i++) files.push({ name: `detail_${String(i + 1).padStart(2, '0')}.jpg`, data: await canvasJpeg(parts[i], P.mb) });
  try { const r = await api('/design/api/attach', { method: 'POST', body: { product_id: pid, project_id: PROJ.id, files } }); toast(`✅ 상품 상세로 ${r.count}장 연결했어요 (${esc(P['이름'])} 규격 ${P.w}px). <a href="${r.preview}" target="_blank" style="color:#93c5fd">미리보기</a>`, 8000); }
  catch (e) { toast('⚠️ ' + e.message); }
}

// ─────────────────────────────────────────── 보관함 (상품별 프로젝트)
async function projectsDialog() {
  const [list] = await Promise.all([api('/design/api/projects')]);
  const prodName = id => (PRODUCTS.find(p => String(p.id) === String(id)) || {}).name || '상품 미연결';
  const kinds = ['전체', '신규', '기존 판매', '템플릿'];
  modal('📁 상품별 작업 보관함', `<div class="row"><select id="pjKind">${kinds.map(k => `<option>${k}</option>`).join('')}</select><select id="pjNewProduct"><option value="">(상품 없이)</option>${PRODUCTS.map(p => `<option value="${p.id}">${esc(p.sku)} ${esc(p.name.slice(0, 30))}</option>`).join('')}</select><select id="pjNewKind"><option>신규</option><option>기존 판매</option></select><button class="b pri" id="pjNew">+ 새 프로젝트</button></div>
    <div class="plist" id="pjList"></div>`);
  const draw = () => { const k = $('#pjKind').value; $('#pjList').innerHTML = list.filter(p => k === '전체' || p.kind === k).map(p => `<div class="pc" data-id="${p.id}"><img src="${p.thumb || ''}" alt=""><b>${esc(p.name)}</b><br><small class="muted">${esc(p.kind)} · ${esc(prodName(p.product_id))} · 장면 ${p.scenes} · ${esc(p.updated)}</small>
    <div class="btns"><button class="b sm" data-op="open">열기</button><button class="b sm" data-op="dup">복제</button><button class="b sm" data-op="old">기존 판매로 보관</button><button class="b sm" data-op="del">삭제</button></div></div>`).join('') || '<p class="muted">프로젝트가 없어요.</p>';
    $$('#pjList .pc').forEach(el => el.onclick = async e => { const op = e.target.dataset.op || 'open', id = el.dataset.id;
      if (op === 'open') { closeModal(); await openProject(id); }
      else if (op === 'dup' || op === 'old') { await api(`/design/api/projects/${id}/duplicate`, { method: 'POST', body: { kind: op === 'old' ? '기존 판매' : null } }); projectsDialog(); }
      else if (op === 'del') { if (confirm('이 프로젝트를 지울까요?')) { await api(`/design/api/projects/${id}/delete`, { method: 'POST', body: {} }); projectsDialog(); } } }); };
  $('#pjKind').onchange = draw; draw();
  $('#pjNew').onclick = async () => { const pid = $('#pjNewProduct').value; const p = PRODUCTS.find(x => String(x.id) === pid); const j = await api('/design/api/projects', { method: 'POST', body: { name: p ? p.name.slice(0, 40) + ' 상세' : '새 상세페이지', product_id: pid || null, kind: $('#pjNewKind').value } }); closeModal(); await openProject(j.id, true); };
}
async function maybeAuto() { const q = new URLSearchParams(location.search); if (q.get('auto') && PROJ && !PROJ.scenes.length) { history.replaceState(null, '', '/design?project=' + PROJ.id); await autoFromPhotos(); } }
async function openProject(id, fresh) {
  if (PROJ) await saveProject();
  PROJ = await api('/design/api/projects/' + id);
  try { localStorage.setItem('sdLastProject', id); } catch (e) { }
  $('#projName').value = PROJ.name; $('#projKind').value = PROJ.kind || '신규'; $('#projProduct').value = PROJ.product_id || ''; $('#platform').value = PROJ.platform || 'coupang';
  if (PROJ.product_id) $('#anProduct').value = PROJ.product_id;
  Object.keys(HIST).forEach(k => delete HIST[k]);
  cur = 0; renderAssets(); renderAnalysis();
  if (!PROJ.scenes.length) { renderScenes(); renderProps(); canvas.clear(); if ((fresh || PROJ.product_id) && !new URLSearchParams(location.search).get('auto')) { const p = PRODUCTS.find(x => String(x.id) === String(PROJ.product_id)); if (p) { $('#anProduct').value = p.id; $('#anKeyword').value = p.keyword; await analyze(false); } toast('새 프로젝트예요. [장점 분석] 결과로 자동 구성하거나 [템플릿]에서 고르세요.', 5000); switchTab(PROJ.product_id ? 'analyze' : 'templates'); } }
  else await openScene(0);
  $('#saveState').textContent = '열림 · ' + (PROJ.updated || '').slice(5, 16);
  await maybeAuto();
}

// ─────────────────────────────────────────── 공통
function modal(title, html) { $('#modalTitle').textContent = title; $('#modalBody').innerHTML = html; $('#modal').classList.add('on'); }
function closeModal() { $('#modal').classList.remove('on'); }
function switchTab(t) { $$('#leftTabs button').forEach(b => b.classList.toggle('on', b.dataset.t === t)); $$('.pane').forEach(p => p.classList.toggle('on', p.id === 'pane-' + t)); if (t === 'templates') renderTemplates(); if (t === 'refs') renderRefs(); }
function renderFonts() {
  const q = $('#fontSearch').value.trim().toLowerCase();
  const list = META.fonts.filter(f => !q || (f.family + f.label + f.group).toLowerCase().includes(q));
  $('#fontList').innerHTML = list.map(f => `<div data-f="${esc(f.family)}" style="font-family:'${esc(f.family)}'">${esc(f.label)} 가나다 Aa<small>${esc(f.group)}${f.hangul ? '' : ' · 한글X'}</small></div>`).join('');
  $$('#fontList div').forEach(el => { el.onmouseenter = () => loadFont(el.dataset.f); el.onclick = async () => { await loadFont(el.dataset.f); const o = canvas.getActiveObject(); if (o && o.type === 'textbox') { fabric.util.clearFabricFontCache(el.dataset.f); o.set('fontFamily', el.dataset.f); o.initDimensions(); canvas.requestRenderAll(); changed(); renderProps(); } else toast('글자를 먼저 선택하세요'); }; });
}

async function boot() {
  [META, PRODUCTS] = await Promise.all([api('/design/api/meta'), api('/design/api/products')]);
  META.sceneLabel = Object.fromEntries(META.scenes.concat(META.extra_scenes));
  initCanvas();
  const prodOpts = '<option value="">(상품 연결 안 함)</option>' + PRODUCTS.map(p => `<option value="${p.id}">${esc(p.sku)} · ${esc(p.name.slice(0, 26))}</option>`).join('');
  $('#projProduct').innerHTML = prodOpts; $('#anProduct').innerHTML = prodOpts;
  $('#platform').innerHTML = Object.entries(META.platforms).map(([k, v]) => `<option value="${k}">${esc(v['이름'])} (${v.w}px)</option>`).join('');
  $('#addSceneType').innerHTML = META.scenes.concat(META.extra_scenes).map(([k, n]) => `<option value="${k}">${esc(n)}</option>`).join('');
  const gopts = '<option value="">전체 유형</option>' + META.groups.map(([k, n]) => `<option value="${k}">${esc(n)}</option>`).join('');
  $('#tplGroup').innerHTML = gopts; $('#refGroup').innerHTML = gopts;
  $('#shapeBtns').innerHTML = Object.keys(SHAPES).map(k => `<button data-shape="${k}" title="${k}">${k}</button>`).join('');
  $('#iconBtns').innerHTML = ICONS.map(k => `<button data-icon="${k}">${k}</button>`).join('');
  $('#featList').innerHTML = '<table class="tb"><tr><th>기능</th><th>상태</th></tr>' + META.features.map(([a, b, c]) => `<tr><td>${esc(a)}<br><small class="muted">${esc(c)}</small></td><td class="${b.startsWith('작동') ? 'ok' : 'bad'}">${esc(b)}</td></tr>`).join('') + '</table>';
  $('#platList').innerHTML = Object.values(META.platforms).map(p => `<div class="an-adv"><b>${esc(p['이름'])}</b> ${p.w}px · 세로 ${p.max_h}px · ${p.mb}MB · ${esc(p.fmt)} ${p.verified ? '<span class="tag real">확인</span>' : '<span class="tag self">기본값</span>'}<br><a href="${esc(p.guide)}" target="_blank" rel="noopener" data-link="${esc(p.guide)}">공식 안내 ↗</a> <small class="muted">${esc(p.note)}</small></div>`).join('');
  // 이벤트
  $$('#leftTabs button').forEach(b => b.onclick = () => switchTab(b.dataset.t));
  $('#btnAddScene').onclick = () => addScene($('#addSceneType').value);
  $('#fileInput').onchange = e => { if (e.target.files.length) uploadFiles(e.target.files); e.target.value = ''; };
  const dz = $('#dropZone'); dz.ondragover = e => { e.preventDefault(); dz.classList.add('over'); }; dz.ondragleave = () => dz.classList.remove('over'); dz.ondrop = e => { e.preventDefault(); dz.classList.remove('over'); if (e.dataTransfer.files.length) uploadFiles(e.dataTransfer.files); };
  $('#btnProductPhotos').onclick = () => { const p = PRODUCTS.find(x => String(x.id) === $('#projProduct').value); if (!p) return toast('위쪽에서 상품을 먼저 골라 주세요'); (p.images || []).concat(p.detail_imgs || []).forEach(u => addAsset(img(u), '상품 사진', true)); renderAssets(); changed(); };
  $$('[data-shape]').forEach(b => b.onclick = () => { addObj(SHAPES[b.dataset.shape]()); changed(); });
  $$('[data-icon]').forEach(b => b.onclick = () => { addObj(new fabric.Textbox(b.dataset.icon, { width: 120, fontSize: 90, textAlign: 'center', fill: tpl().palette.ac, name: '아이콘' })); changed(); });
  $$('[data-el]').forEach(b => b.onclick = () => addElement(b.dataset.el));
  $$('[data-tx]').forEach(b => b.onclick = () => addText(b.dataset.tx));
  $('#btnCompare').onclick = () => tableDialog('compare'); $('#btnSizeTable').onclick = () => tableDialog('size');
  $('#fontSearch').oninput = renderFonts; renderFonts();
  $('#tplGroup').onchange = renderTemplates; $('#refGroup').onchange = renderRefs;
  $('#btnAnalyze').onclick = () => analyze(false); $('#btnAnalyzeAI').onclick = () => { if (confirm('AI 작업 탭에 저장한 API 키로 1번 호출해요 (유료). 진행할까요?')) analyze(true); };
  $('#anProduct').onchange = () => { const p = PRODUCTS.find(x => String(x.id) === $('#anProduct').value); if (p) { $('#anUrl').value = p.source_url; $('#anTitle').value = p.source_title; $('#anKeyword').value = p.keyword; } };
  $('#btnCheckLinks').onclick = async () => { toast('주소 확인 중…'); const r = await api('/design/api/links'); $$('[data-link]').forEach(a => { const ok = r[a.dataset.link]; a.textContent = ok ? '공식 안내 ↗ ✅' : '❌ 열리지 않음 (이 PC 기준)'; if (!ok) a.removeAttribute('href'); }); toast('확인했어요'); };
  $$('.btnAuto').forEach(b => b.onclick = autoFromPhotos);
  $('#btnProjects').onclick = projectsDialog; $('#modalClose').onclick = closeModal; $('#modal').onclick = e => { if (e.target.id === 'modal') closeModal(); };
  $('#btnUndo').onclick = () => undoRedo(-1); $('#btnRedo').onclick = () => undoRedo(1);
  $('#btnDownload').onclick = () => PROJ.scenes.length ? exportFlow() : toast('장면이 없어요');
  $('#btnAttach').onclick = attachToProduct;
  $('#btnCanva').onclick = () => { window.open('https://www.canva.com/', '_blank'); toast('캔바에서 [디자인 만들기 → 사용자 지정 크기] 860 × 1100px로 만들고, 다운로드한 JPG/PNG를 [사진]에 올려 쓰세요.', 7000); };
  ['projName', 'projKind', 'projProduct', 'platform'].forEach(id => $('#' + id).addEventListener('change', () => { changed(); }));
  $('#zoomIn').onclick = () => setZoom(zoom + 0.1); $('#zoomOut').onclick = () => setZoom(zoom - 0.1); $('#zoomFit').onclick = fitZoom;
  window.addEventListener('resize', () => PROJ && PROJ.scenes.length && fitZoom());
  document.addEventListener('keydown', e => {
    if (/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return; const o = canvas.getActiveObject(); if (o && o.isEditing) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); undoRedo(e.shiftKey ? 1 : -1); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') { e.preventDefault(); undoRedo(1); }
    else if ((e.key === 'Delete' || e.key === 'Backspace') && o && o.sdRole !== 'bg') { e.preventDefault(); canvas.getActiveObjects().forEach(x => canvas.remove(x)); canvas.discardActiveObject(); canvas.requestRenderAll(); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'd' && o) { e.preventDefault(); propAction('dup', o); }
    else if (o && ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.key)) { e.preventDefault(); const d = e.shiftKey ? 10 : 1; o.set({ left: o.left + (e.key === 'ArrowLeft' ? -d : e.key === 'ArrowRight' ? d : 0), top: o.top + (e.key === 'ArrowUp' ? -d : e.key === 'ArrowDown' ? d : 0) }); o.setCoords(); canvas.requestRenderAll(); changed(); }
  });
  window.addEventListener('beforeunload', () => { if (PROJ) { saveSceneNow(); navigator.sendBeacon && fetch('/design/api/projects/' + PROJ.id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(PROJ), keepalive: true }).catch(() => { }); } });
  // 시작: 주소의 ?project= 또는 마지막 프로젝트 또는 ?product= 로 새로
  const q = new URLSearchParams(location.search);
  let last = q.get('project'); try { last = last || localStorage.getItem('sdLastProject'); } catch (e) { }
  if (q.get('product') && !q.get('new')) { const ex = await api('/design/api/projects?product_id=' + encodeURIComponent(q.get('product'))); if (ex.length) return openProject(ex[0].id); }
  if (q.get('product')) { const p = PRODUCTS.find(x => String(x.id) === q.get('product')); const j = await api('/design/api/projects', { method: 'POST', body: { name: p ? p.name.slice(0, 40) + ' 상세' : '새 상세페이지', product_id: q.get('product'), kind: q.get('kind') || '신규' } }); return openProject(j.id, true); }
  if (last) { try { return await openProject(last); } catch (e) { } }
  const list = await api('/design/api/projects');
  if (list.length) return openProject(list[0].id);
  const j = await api('/design/api/projects', { method: 'POST', body: { name: '첫 상세페이지', kind: '신규' } }); openProject(j.id, true);
}
// 사진을 클릭으로 넣을 때(끌어다 놓기 아님) 가운데에 넣기
const _gp = fabric.Canvas.prototype.getPointer;
fabric.Canvas.prototype.getPointer = function (e, ignoreZoom) { if (e && e.__center) { const sc = PROJ.scenes[cur]; return { x: sc.w / 2, y: Math.min(sc.h / 2, 500) }; } return _gp.call(this, e, ignoreZoom); };
boot().catch(e => { document.body.insertAdjacentHTML('beforeend', `<div style="position:fixed;top:60px;left:40%;background:#fee2e2;padding:14px;border-radius:10px;z-index:99">⚠️ 시작 오류: ${esc(e.message)}</div>`); console.error(e); });
