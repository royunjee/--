"""상품 홍보 영상(MP4) 자동 제작 — 무료 로컬 도구만: Pillow(장면·자막 그리기) + FFmpeg(움직임·이어붙이기).
세로 1080×1920 · 30fps · H.264. 장면: 메인 사진+상품명 → 상세 사진+포인트 자막 → 색상 → 마무리. 사진·문구는 상품 정보에 있는 것만."""
import io
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import requests

W, H, FPS, SCENE_SEC = 1080, 1920, 30, 2.6
FONTS = ['/System/Library/Fonts/AppleSDGothicNeo.ttc', '/System/Library/Fonts/Supplemental/AppleGothic.ttf', '/Library/Fonts/NanumGothic.ttf',
         '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc', '/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf',
         # v118: 윈도우 한글 글꼴 (맑은 고딕) — 없으면 윈도우에서 영상이 '한글 글꼴 없음'으로 실패했어요
         os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', 'malgunbd.ttf'),
         os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', 'malgun.ttf'),
         os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', 'gulim.ttc')]


def find_ffmpeg():
    exe = os.environ.get('SHOP2_FFMPEG') or shutil.which('ffmpeg')
    if exe:
        return exe
    try:
        import imageio_ffmpeg   # pip로 받는 무료 FFmpeg (requirements)
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None


def find_font():
    env = os.environ.get('SHOP2_FONT')
    if env and Path(env).exists():
        return env
    f = next((f for f in FONTS if Path(f).exists()), None)
    if f:
        return f
    try:   # v118: 리눅스 등 — 시스템에 깔린 한글 글꼴 찾기
        r = subprocess.run(['fc-list', ':lang=ko', 'file'], capture_output=True, text=True, timeout=10)
        cands = [ln.split(':')[0].strip() for ln in r.stdout.splitlines() if ln.strip()]
        cands = [c for c in cands if not re.search(r'unifont', c, re.I)] or cands
        return next((c for c in cands if Path(c).exists()), None)
    except Exception:  # noqa: BLE001
        return None


MEDIA_DIR = None   # web.py가 채워요


def load_image(src, timeout=20):
    from PIL import Image
    from .realshot import local_path
    lp = local_path(src, MEDIA_DIR) if MEDIA_DIR else None
    if lp is not None:                      # 직접 찍은 사진: 같은 프로그램에 다시 접속하지 않고 파일로 읽기
        return Image.open(lp).convert('RGB')
    if src.startswith('file://'):
        data = Path(src[7:]).read_bytes()
    elif src.startswith('http'):
        r = requests.get(src, timeout=timeout, headers={'User-Agent': 'Mozilla/5.0'})
        r.raise_for_status()
        data = r.content
    else:
        data = Path(src).read_bytes()
    return Image.open(io.BytesIO(data)).convert('RGB')


def _font(path, size):
    from PIL import ImageFont
    return ImageFont.truetype(path, size)


def _wrap(draw, text, font, maxw):
    """띄어쓰기 단위로 줄바꿈 (단어가 너무 길면 글자 단위)."""
    lines, cur = [], ''
    for word in (text or '').split():
        t = (cur + ' ' + word).strip()
        if draw.textlength(t, font=font) <= maxw:
            cur = t
            continue
        if cur:
            lines.append(cur)
        cur = ''
        for ch in word:
            if draw.textlength(cur + ch, font=font) > maxw and cur:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
    if cur:
        lines.append(cur)
    return lines[:3]


def scene(img, title, sub, font_path, accent=(138, 123, 111), bg=(246, 242, 238)):
    """장면 한 장 (1080×1920): 사진을 비율 그대로 위쪽에, 자막을 아래 흰 카드에."""
    from PIL import Image, ImageDraw
    canvas = Image.new('RGB', (W, H), bg)
    if img is not None:
        box_w, box_h = W - 120, 1240
        im = img.copy()
        im.thumbnail((box_w, box_h))
        canvas.paste(im, ((W - im.width) // 2, 140 + (box_h - im.height) // 2))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([60, 1440, W - 60, 1800], radius=36, fill=(255, 255, 255))
    d.rectangle([60, 1440, 72, 1800], fill=accent)
    f1, f2 = _font(font_path, 66), _font(font_path, 42)
    y = 1490
    for line in _wrap(d, title or '', f1, W - 220)[:2]:
        d.text((110, y), line, font=f1, fill=(30, 30, 30))
        y += 84
    for line in _wrap(d, sub or '', f2, W - 220)[:2]:
        d.text((110, y + 10), line, font=f2, fill=(100, 100, 100))
        y += 56
    return canvas


def color_scene(colors, swatch, font_path, accent, bg):
    from PIL import Image, ImageDraw
    canvas = Image.new('RGB', (W, H), bg)
    d = ImageDraw.Draw(canvas)
    f1, f2 = _font(font_path, 70), _font(font_path, 46)
    d.text((W // 2, 520), f'색상 {len(colors)}가지', font=f1, fill=(30, 30, 30), anchor='mm')
    n = min(len(colors), 6)
    gap = W // (n + 1)
    for i, c in enumerate(colors[:6]):
        x = gap * (i + 1)
        hexv = swatch.get(c)
        if hexv:
            rgb = tuple(int(hexv[k:k + 2], 16) for k in (1, 3, 5))
            d.ellipse([x - 70, 820, x + 70, 960], fill=rgb, outline=(210, 210, 210), width=3)
        d.text((x, 1040), c, font=f2, fill=(40, 40, 40), anchor='mm')
    return canvas


def plan_scenes(p, copy=None):
    """(사진 주소 또는 None, 큰 자막, 작은 자막) 목록. 없는 정보는 넣지 않음."""
    from . import detail
    imgs = list(p.get('images') or [])
    copy = copy or {}
    pts = copy.get('points') or [{'title': f, 'desc': ''} for f in detail.features_of(p)]
    name = p.get('coupang_name') or p.get('keyword') or ''
    out = [(imgs[0] if imgs else None, copy.get('headline') or name, name if copy.get('headline') else (p.get('category') or ''))]
    for i, src in enumerate(imgs[1:6]):
        pt = pts[i] if i < len(pts) else None
        out.append((src, pt['title'] if pt else name, (pt.get('desc') or '') if pt else ''))
    for pt in pts[len(imgs) - 1 if imgs else 0:][:2]:   # 사진보다 포인트가 많으면 메인 사진 위에 이어서
        if imgs and len(out) < 8:
            out.append((imgs[0], pt['title'], pt.get('desc') or ''))
    return out


def make_video(p, out_path, copy=None, ffmpeg=None, font=None, loader=load_image, timeout=240):
    """MP4 만들기. 반환 {'ok', 'path', 'seconds', 'scenes', 'skipped', 'message'}"""
    from . import detail
    ffmpeg = ffmpeg or find_ffmpeg()
    font = font or find_font()
    if not ffmpeg:
        return {'ok': False, 'message': 'FFmpeg이 없어요 (무료) → 설치 명령을 다시 실행하면 함께 설치돼요.'}
    if not font:
        return {'ok': False, 'message': '한글 글꼴을 찾지 못했어요.'}
    if not (p.get('images') or []):
        return {'ok': False, 'message': '사진이 없어서 영상을 만들 수 없어요 (사진 주소를 먼저 넣어 주세요).'}
    L = detail.LAYOUTS.get(p.get('category'), detail.DEFAULT_LAYOUT)
    accent = tuple(int(L['accent'][k:k + 2], 16) for k in (1, 3, 5))
    bg = tuple(int(L['soft'][k:k + 2], 16) for k in (1, 3, 5))
    skipped, frames = [], []
    cache = {}
    for src, t1, t2 in plan_scenes(p, copy):
        im = None
        if src:
            if src not in cache:
                try:
                    cache[src] = loader(src)
                except Exception:  # noqa: BLE001
                    cache[src] = None
                    skipped.append(src)
            im = cache[src]
            if im is None:
                continue
        frames.append(scene(im, t1, t2, font, accent, bg))
    colors = detail.color_names(p.get('options'))
    if colors:
        frames.insert(min(2, len(frames)), color_scene(colors, detail.SWATCH, font, accent, bg))
    if len(frames) < 2:
        return {'ok': False, 'message': '열리는 사진이 부족해서 영상을 만들 수 없어요.', 'skipped': skipped}
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    n = len(frames)
    fade = 0.4
    with tempfile.TemporaryDirectory() as td:
        args = [ffmpeg, '-y', '-loglevel', 'error']
        for i, fr in enumerate(frames):
            f = Path(td) / f'{i:02d}.png'
            fr.save(f)
            args += ['-i', str(f)]   # 사진 1장 → zoompan이 장면 길이만큼 프레임을 만듦
        # 장면마다 아주 천천히 확대(움직임) → 장면 사이 부드럽게 넘김
        parts = []
        for i in range(n):
            parts.append(f"[{i}:v]scale={W * 3 // 2}:{H * 3 // 2},zoompan=z='min(zoom+0.0006,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                         f":d={int(SCENE_SEC * FPS)}:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v{i}]")
        last, off = 'v0', SCENE_SEC - fade
        for i in range(1, n):
            parts.append(f'[{last}][v{i}]xfade=transition=fade:duration={fade}:offset={off:.2f}[x{i}]')
            last, off = f'x{i}', off + SCENE_SEC - fade
        args += ['-filter_complex', ';'.join(parts), '-map', f'[{last}]', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
                 '-pix_fmt', 'yuv420p', '-r', str(FPS), '-movflags', '+faststart', str(out_path)]
        try:
            r = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        except subprocess.TimeoutExpired:
            return {'ok': False, 'message': '영상 만들기가 너무 오래 걸려 멈췄어요.'}
        if r.returncode != 0 or not out_path.exists():
            return {'ok': False, 'message': 'FFmpeg 오류: ' + (r.stderr or '')[-400:]}
    secs = round(SCENE_SEC * n - fade * (n - 1), 1)
    return {'ok': True, 'path': str(out_path), 'seconds': secs, 'scenes': n, 'skipped': skipped,
            'message': f'{n}장면 · 약 {secs}초 · 1080×1920' + (f' · 열리지 않은 사진 {len(skipped)}장은 뺐어요' if skipped else '')}


def probe(ffmpeg, path):
    """만든 영상 확인: (가로, 세로, 초)."""
    r = subprocess.run([ffmpeg, '-i', str(path)], capture_output=True, text=True, encoding='utf-8', errors='replace')
    m = re.search(r'(\d{3,4})x(\d{3,4})', r.stderr or '')
    t = re.search(r'Duration: (\d+):(\d+):([\d.]+)', r.stderr or '')
    secs = int(t.group(1)) * 3600 + int(t.group(2)) * 60 + float(t.group(3)) if t else 0
    return (int(m.group(1)), int(m.group(2)), secs) if m else (0, 0, secs)
