"""🖼 AI 실사 이미지 작업실 (v119) — 상품 사진을 올리고, 원본 상품을 지키면서 바꾸기.

유료(Gemini 이미지): 고급 스튜디오 · 배경 바꾸기 · 흰 배경 · 색 바꾸기 · 각도(정면/측면/후면) · 모델 착용 · 라이프스타일 · 불필요한 것 지우기
무료(내 서버/PC): 해상도 2배 · 크기·비율 맞추기 · 한국어 문구 넣기 · (rembg 가 있으면) 흰 배경

- 유료는 [승인]을 눌러야만 실행 (approve=True 없으면 예상 장수만).
- 모든 결과는 보관함에 저장되고, 결과를 다시 골라 이어서 편집할 수 있어요 (원본 기록 유지).
- 각도 바꾸기·모델 착용은 AI가 '추정'한 모습이라 실제 상품과 다를 수 있어요 → 판매 사진으로 쓰기 전에 꼭 확인.
"""
import io
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

from . import gemini_detail as gd

KEEP_ALL = gd.PRESERVE
KEEP_BUT_COLOR = KEEP_ALL.replace('색상·', '') + '단, 이번에는 [연출 지시]에 적힌 대로 상품 색만 바꿔라 (같은 원단 질감·음영 유지).\n'
VIEWS = {'front': '정면', 'side': '측면', 'back': '후면', 'top': '위에서 본 모습', 'detail': '가까이 본 디테일'}
RATIOS = {'1:1': (1080, 1080), '4:5': (1080, 1350), '9:16': (1080, 1920), '16:9': (1920, 1080), '3:4': (1080, 1440),
          'coupang': (780, 780), 'naver': (860, 860)}
# id: (이름, 유료?, 필요한 칸, 설명)
OPS = {
    'studio': ('📸 고급 스튜디오 촬영', True, [], '깔끔한 고급 스튜디오 조명·배경'),
    'bg_white': ('⬜ 배경 지우고 흰 배경', True, [], '쿠팡 대표 이미지용 흰 배경 (rembg 가 있으면 무료)'),
    'bg_scene': ('🏞 배경 바꾸기', True, ['scene'], '예) 따뜻한 거실, 요가 스튜디오, 대리석 테이블'),
    'color': ('🎨 상품 색 바꾸기', True, ['color'], '예) 네이비 → 와인색 (실제로 파는 색만!)'),
    'angle': ('🔄 각도 바꾸기', True, ['view'], '정면·측면·후면 — AI 추정이라 꼭 실물과 비교'),
    'model': ('🧍 모델 착용', True, ['model'], '예) 40대 한국 여성, 자연스러운 미소, 요가 매트 위'),
    'lifestyle': ('☕ 라이프스타일 연출', True, ['scene'], '예) 아침 햇살 드는 창가에서 사용하는 장면'),
    'clean': ('🧹 불필요한 것 지우기', True, ['what'], '예) 바닥의 그림자, 태그, 뒤쪽 잡동사니'),
    'upscale': ('🔍 해상도 2배 (무료)', False, [], '작은 사진을 크게 (최대 4096px)'),
    'ratio': ('📐 크기·비율 맞추기 (무료)', False, ['ratio'], '1:1 · 4:5 · 9:16 · 16:9 · 쿠팡 780 · 네이버 860'),
    'text': ('🔤 한국어 문구 넣기 (무료)', False, ['text', 'pos'], '쿠팡 금지 표현은 자동 삭제'),
}
_LOCK = threading.Lock()
JOB = {}


def base_dir():
    d = Path(os.environ.get('SHOP2_GIMAGE_DIR') or (gd.base_dir().parent / 'gimage'))
    (d / 'img').mkdir(parents=True, exist_ok=True)
    return d


def _index_path():
    return base_dir() / 'index.json'


def items():
    p = _index_path()
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else []


def _save_items(lst):
    p = _index_path()
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(lst[-2000:], ensure_ascii=False, indent=0), encoding='utf-8')
    tmp.replace(p)


def get(iid):
    return next((x for x in items() if x['id'] == iid), None)


def path_of(it):
    return base_dir() / 'img' / Path(it['file']).name


def _add(im, op, src=None, params=None, note='', match=None, group=''):
    from PIL import Image
    iid = uuid.uuid4().hex[:10]
    fn = f'{iid}.jpg'
    im = im.convert('RGB') if isinstance(im, Image.Image) else Image.open(io.BytesIO(im)).convert('RGB')
    im.save(base_dir() / 'img' / fn, quality=93)
    root = (get(src) or {}).get('root') if src else None
    row = {'id': iid, 'file': fn, 'op': op, 'src': src, 'root': root or src or iid, 'params': params or {}, 'note': note, 'match': match,
           'size': f'{im.width}×{im.height}', 'group': group or ((get(src) or {}).get('group', '') if src else ''), 'at': time.strftime('%F %T')}
    with _LOCK:
        lst = items()
        lst.append(row)
        _save_items(lst)
    return row


def upload(files, group=''):
    """[(이름, bytes)] → 보관함 '원본'으로. 무료."""
    from PIL import Image
    out = []
    for name, data in files[:20]:
        try:
            im = Image.open(io.BytesIO(data))
            im.load()
        except Exception:  # noqa: BLE001
            continue
        im = im.convert('RGB')
        im.thumbnail((3000, 3000))
        out.append(_add(im, 'upload', params={'name': str(name)[:80]}, group=str(group or '')[:60]))
    if not out:
        raise ValueError('읽을 수 있는 사진이 없어요')
    return out


def delete(iid):
    with _LOCK:
        lst = items()
        it = next((x for x in lst if x['id'] == iid), None)
        if not it:
            return False
        lst = [x for x in lst if x['id'] != iid]
        _save_items(lst)
    try:
        path_of(it).unlink()
    except OSError:
        pass
    return True


# ─────────────────────────────────────────── 무료 작업 (Pillow)
def _edge_color(im):
    w, h = im.size
    px = [im.getpixel((x, 0)) for x in range(0, w, max(1, w // 50))] + [im.getpixel((x, h - 1)) for x in range(0, w, max(1, w // 50))]
    return tuple(sorted(p[i] for p in px)[len(px) // 2] for i in range(3))


def op_upscale(im):
    from PIL import ImageFilter
    w, h = im.size
    k = min(2.0, 4096 / max(w, h))
    if k <= 1.01:
        return im, '이미 충분히 커요 (4096px)'
    im = im.resize((int(w * k), int(h * k)), 3).filter(ImageFilter.UnsharpMask(radius=1.6, percent=60, threshold=2))
    return im, f'{w}×{h} → {im.width}×{im.height}'


def op_ratio(im, ratio):
    from PIL import Image
    W, H = RATIOS.get(ratio, RATIOS['1:1'])
    bg = _edge_color(im)
    k = min(W / im.width, H / im.height)
    small = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), 3)
    can = Image.new('RGB', (W, H), bg)
    can.paste(small, ((W - small.width) // 2, (H - small.height) // 2))
    return can, f'{W}×{H} (빈 곳은 사진 테두리 색으로 채움)'


def op_text(im, text, pos='bottom', font=None):
    from PIL import Image, ImageDraw, ImageFont
    from .coupang_std import clean_text
    from .video import find_font
    t = clean_text(text)[:80]
    if not t:
        raise ValueError('넣을 문구가 없어요 (금지 표현만 있었다면 자동으로 빠졌어요)')
    fp = font or find_font()
    if not fp:
        raise RuntimeError('한글 글꼴을 찾지 못했어요')
    im = im.convert('RGBA')
    W, H = im.size
    size = max(22, W // 16)
    f = ImageFont.truetype(fp, size)
    d = ImageDraw.Draw(im)
    lines, cur = [], ''
    for word in t.split(' '):   # 폭에 맞게 줄바꿈
        nxt = (cur + ' ' + word).strip()
        if d.textlength(nxt, font=f) > W * 0.86 and cur:
            lines.append(cur)
            cur = word
        else:
            cur = nxt
    lines.append(cur)
    lh = int(size * 1.35)
    box_h = lh * len(lines) + size
    top = {'top': 0, 'middle': (H - box_h) // 2}.get(pos, H - box_h)
    over = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(over).rectangle((0, top, W, top + box_h), fill=(0, 0, 0, 120))
    im = Image.alpha_composite(im, over)
    d = ImageDraw.Draw(im)
    for k, ln in enumerate(lines):
        d.text(((W - d.textlength(ln, font=f)) / 2, top + size // 2 + k * lh), ln, font=f, fill=(255, 255, 255, 255))
    return im.convert('RGB'), f'문구: {t}' + (' (금지 표현 일부 삭제)' if t != str(text).strip()[:80] else '')


# ─────────────────────────────────────────── 유료 작업 (Gemini 이미지)
def prompt_for(op, p):
    p = {k: str(v or '')[:300] for k, v in (p or {}).items()}
    return {
        'studio': 'High-end e-commerce studio product photo: soft diffused key light, subtle shadow, clean seamless light background, sharp focus, true-to-life color.',
        'bg_white': 'Remove the background completely and place the product on a pure white (#FFFFFF) background, centered, with a very soft natural shadow. Product fills about 80% of the frame.',
        'bg_scene': f'Replace only the background with: {p.get("scene") or "a bright, tidy interior"}. Realistic lighting that matches the scene; product stays identical.',
        'color': f'Change ONLY the product color to: {p.get("color")}. Keep the same fabric texture, folds, seams, shading and every other detail.',
        'angle': f'Show the same product from the {VIEWS.get(p.get("view"), "정면")} view ({p.get("view") or "front"}). Do not invent parts that are not visible in the reference; keep proportions.',
        'model': f'A realistic photo of a model wearing/using exactly this product. Model: {p.get("model") or "Korean woman in her 40s, natural smile"}. Natural pose, high-end catalogue photo. The product must look exactly like the reference.',
        'lifestyle': f'Realistic lifestyle photo of the product in use: {p.get("scene") or "a calm morning at home"}. Premium magazine style, natural light.',
        'clean': f'Remove only these unwanted elements: {p.get("what") or "distracting objects and dust"}. Keep everything else unchanged.',
    }[op]


def estimate(ids, op):
    if op not in OPS:
        raise ValueError('알 수 없는 작업')
    paid = OPS[op][1] and not (op == 'bg_white' and _rembg())
    return {'image': len(ids) if paid else 0, 'free': not paid, 'count': len(ids),
            'note': 'AI가 추정한 모습이라 실제 상품과 다를 수 있어요 — 판매 사진으로 쓰기 전 꼭 실물과 비교하세요' if op in ('angle', 'model') else ''}


def _rembg():
    from . import bgremove
    return bgremove.available()


def apply(c, iid, op, params, key=None, model=None, post=None):
    """한 장 처리 → 새 보관함 항목."""
    from PIL import Image
    it = get(iid)
    if not it:
        raise ValueError('사진을 찾을 수 없어요')
    src = path_of(it)
    im = Image.open(src).convert('RGB')
    params = {k: v for k, v in (params or {}).items() if k in ('scene', 'color', 'view', 'model', 'what', 'ratio', 'text', 'pos')}
    if op == 'upscale':
        out, note = op_upscale(im)
        return _add(out, op, iid, params, note)
    if op == 'ratio':
        out, note = op_ratio(im, params.get('ratio') or '1:1')
        return _add(out, op, iid, params, note)
    if op == 'text':
        out, note = op_text(im, params.get('text') or '', params.get('pos') or 'bottom')
        return _add(out, op, iid, params, note)
    if op == 'bg_white' and _rembg():
        from . import bgremove
        return _add(bgremove.remove_to_white(im), op, iid, params, '배경 제거 (rembg · 무료)')
    for need in OPS[op][2]:
        if need != 'pos' and not str(params.get(need) or '').strip() and op not in ('angle',):
            raise ValueError(f'"{need}" 칸을 채워 주세요')
    if not key or not model:
        raise RuntimeError('Gemini 키·이미지 모델이 없어요 → ✨ Gemini 상세 화면의 [⚙️ Gemini 설정]에서 넣어 주세요')
    gd._check_budget(c, 1)
    asp = {'model': '4:5', 'lifestyle': '4:5'}.get(op, '1:1')
    data = gd.gen_image(key, model, [src], prompt_for(op, params), asp, post=post, preserve=KEEP_BUT_COLOR if op == 'color' else None)
    gd.add_usage(c, 1)
    root = get(it.get('root') or iid) or it
    m = None if op == 'color' else gd.color_match(path_of(root), data)
    note = ' · '.join(x for x in (('⚠️ AI 추정 — 실물과 비교 필요' if op in ('angle', 'model') else ''),
                                  (f'원본과 색 비슷함 {m}점' if m is not None else '색을 바꾼 사진'), f'{Image.open(io.BytesIO(data)).width}px') if x)
    return _add(data, op, iid, params, note, m)


def run_batch(ids, op, params, conn_fn, key, model):
    """여러 장을 서버에서 차례로 (화면을 닫아도 계속)."""
    if JOB.get('state') == 'running':
        raise RuntimeError('이미 작업 중이에요. 끝나면 다시 해 주세요.')
    JOB.clear()
    JOB.update(state='running', done=0, total=len(ids), op=OPS[op][0], made=[], errors=[], msg='시작')

    def work():
        c = conn_fn()
        for k, iid in enumerate(ids):
            JOB['msg'] = f"{OPS[op][0]} {k + 1}/{len(ids)}"
            try:
                JOB['made'].append(apply(c, iid, op, params, key, model)['id'])
            except Exception as e:  # noqa: BLE001 — 한 장 실패는 기록하고 다음 장
                JOB['errors'].append(f'{k + 1}번: {str(e)[:160]}')
                if '상한' in str(e):
                    break
            JOB['done'] = k + 1
        JOB.update(state='done', msg=f"완료 {len(JOB['made'])}장" + (f" · 실패 {len(JOB['errors'])}장" if JOB['errors'] else ''))
    threading.Thread(target=work, daemon=True).start()
    return dict(JOB)


def history(iid):
    """이 사진이 어떻게 만들어졌는지 (원본까지)."""
    out, cur, seen = [], get(iid), set()
    while cur and cur['id'] not in seen:
        seen.add(cur['id'])
        out.append({'id': cur['id'], 'op': OPS.get(cur['op'], ('원본',))[0] if cur['op'] != 'upload' else '원본', 'note': cur.get('note', '')})
        cur = get(cur['src']) if cur.get('src') else None
    return list(reversed(out))


def safe_group(s):
    return re.sub(r'[^\w가-힣 ._-]', '', str(s or ''))[:60]
