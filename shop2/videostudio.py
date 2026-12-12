"""🎬 영상 제작실 (v118) — 상품 사진·상세페이지로 홍보 영상(MP4) 자동 제작. 무료 로컬 도구만 (Pillow + FFmpeg).

- 비율: 쇼츠·릴스 세로 9:16 (1080×1920) · 정사각 1:1 (1080×1080) · 가로 16:9 (1920×1080)
- 장면 길이 · 배경음악(사장님이 올린 MP3 — 저작권 걱정 없는 음악만) · 마지막 안내 문구
- 문구는 상품 정보·저장된 컨셉(GPT가 사진 보고 쓴 문구 포함)에 있는 것만. 효능·최저가 같은 표현은 쿠팡 기준으로 자동 삭제.
- 유튜브 업로드·유료 영상 서비스는 쓰지 않아요 (만든 파일을 사장님이 올려요).
"""
import re
import subprocess
import tempfile
import time
from pathlib import Path

SIZES = {'shorts': (1080, 1920, '쇼츠·릴스 세로 9:16'), 'square': (1080, 1080, '정사각 1:1 (피드·상품 영상)'), 'wide': (1920, 1080, '가로 16:9 (유튜브·상세 영상)')}
FPS = 30
MUSIC_EXT = ('.mp3', '.m4a', '.wav', '.aac')


def _rgb(h, default=(138, 123, 111)):
    try:
        return tuple(int(h[k:k + 2], 16) for k in (1, 3, 5))
    except (TypeError, ValueError):
        return default


def _fit(img, w, h, bg):
    """사진을 비율 그대로 상자 안에 (남는 곳은 같은 사진을 흐리게 깔아서)."""
    from PIL import Image, ImageFilter
    canvas = Image.new('RGB', (w, h), bg)
    if img is None:
        return canvas
    back = img.copy()
    sc = max(w / back.width, h / back.height)
    back = back.resize((max(1, int(back.width * sc)), max(1, int(back.height * sc)))).filter(ImageFilter.GaussianBlur(30))
    canvas.paste(back, ((w - back.width) // 2, (h - back.height) // 2))
    veil = Image.new('RGB', (w, h), bg)
    canvas = Image.blend(canvas, veil, 0.35)
    k = min(w / img.width, h / img.height)   # 작은 사진도 상자에 꽉 차게 (비율 유지)
    fg = img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))))
    canvas.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    return canvas


def scene(img, title, sub, font, size, accent, bg):
    """장면 한 장: 비율마다 사진·자막 자리를 다르게."""
    from PIL import Image, ImageDraw
    from .video import _font, _wrap
    W, H = size
    c = Image.new('RGB', (W, H), bg)
    if W < H:      # 세로: 사진 위 · 자막 카드 아래
        c.paste(_fit(img, W - 120, int(H * 0.64), bg), (60, 140))
        box = [60, int(H * 0.75), W - 60, int(H * 0.94)]
    elif W == H:   # 정사각: 사진 크게 · 자막 띠 아래
        c.paste(_fit(img, W, int(H * 0.74), bg), (0, 0))
        box = [40, int(H * 0.77), W - 40, H - 40]
    else:          # 가로: 사진 왼쪽 · 자막 오른쪽
        c.paste(_fit(img, int(W * 0.6), H, bg), (0, 0))
        box = [int(W * 0.63), int(H * 0.28), W - 60, int(H * 0.72)]
    d = ImageDraw.Draw(c)
    if title or sub:
        d.rounded_rectangle(box, radius=32, fill=(255, 255, 255))
        d.rectangle([box[0], box[1], box[0] + 12, box[3]], fill=accent)
        bw = box[2] - box[0] - 100
        big = max(40, min(68, int(min(W, H) * 0.062)))
        f1, f2 = _font(font, big), _font(font, int(big * 0.64))
        y = box[1] + 40
        for line in _wrap(d, title or '', f1, bw)[:2]:
            d.text((box[0] + 50, y), line, font=f1, fill=(30, 30, 30))
            y += int(big * 1.27)
        for line in _wrap(d, sub or '', f2, bw)[:2]:
            d.text((box[0] + 50, y + 8), line, font=f2, fill=(95, 95, 95))
            y += int(big * 0.85)
    return c


def end_card(lines, font, size, accent):
    from PIL import Image, ImageDraw
    from .video import _font
    W, H = size
    c = Image.new('RGB', (W, H), accent)
    d = ImageDraw.Draw(c)
    big = max(48, int(min(W, H) * 0.075))
    f1, f2 = _font(font, big), _font(font, int(big * 0.6))
    lines = [x for x in lines if x][:3]
    y = H // 2 - (len(lines) * big) // 2
    for i, t in enumerate(lines):
        d.text((W // 2, y), t, font=f1 if i == 0 else f2, fill=(255, 255, 255), anchor='mm')
        y += int(big * 1.4)
    return c


def render(frames, out_path, size, scene_sec=2.6, music=None, ffmpeg=None, timeout=420, fit_only=False):
    """장면 이미지들 → MP4 (천천히 확대 + 부드럽게 넘김 + 배경음악)."""
    from .video import find_ffmpeg
    ffmpeg = ffmpeg or find_ffmpeg()
    if not ffmpeg:
        return {'ok': False, 'message': 'FFmpeg이 없어요 (무료) → 설치 파일을 다시 실행하면 함께 설치돼요.'}
    if len(frames) < 1:
        return {'ok': False, 'message': '장면이 없어요.'}
    W, H = size
    n, fade = len(frames), 0.4
    scene_sec = max(1.2, min(float(scene_sec or 2.6), 8.0))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total = round(scene_sec * n - fade * (n - 1), 2)
    with tempfile.TemporaryDirectory() as td:
        args = [ffmpeg, '-y', '-loglevel', 'error']
        for i, fr in enumerate(frames):
            f = Path(td) / f'{i:02d}.png'
            fr.save(f)
            args += ['-i', str(f)]
        if music:
            args += ['-stream_loop', '-1', '-i', str(music)]
        parts = []
        for i in range(n):
            z = "1" if fit_only else "min(zoom+0.0006,1.06)"
            parts.append(f"[{i}:v]scale={W * 3 // 2}:{H * 3 // 2},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                         f":d={int(scene_sec * FPS)}:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v{i}]")
        last, off = 'v0', scene_sec - fade
        for i in range(1, n):
            parts.append(f'[{last}][v{i}]xfade=transition=fade:duration={fade}:offset={off:.2f}[x{i}]')
            last, off = f'x{i}', off + scene_sec - fade
        args += ['-filter_complex', ';'.join(parts), '-map', f'[{last}]']
        if music:
            args += ['-map', f'{n}:a', '-af', f'volume=0.8,afade=t=in:d=0.6,afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5', '-c:a', 'aac', '-b:a', '160k', '-t', f'{total:.2f}']
        args += ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-pix_fmt', 'yuv420p', '-r', str(FPS), '-movflags', '+faststart', str(out_path)]
        try:
            r = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        except subprocess.TimeoutExpired:
            return {'ok': False, 'message': '영상 만들기가 너무 오래 걸려 멈췄어요 (장면 수를 줄여 보세요).'}
        if r.returncode != 0 or not out_path.exists():
            return {'ok': False, 'message': 'FFmpeg 오류: ' + (r.stderr or '')[-400:]}
    return {'ok': True, 'path': str(out_path), 'seconds': total, 'scenes': n, 'size': f'{W}×{H}', 'music': bool(music),
            'message': f'{n}장면 · 약 {total}초 · {W}×{H}' + (' · 배경음악' if music else ' · 음악 없음')}


def for_product(p, out_path, ratio='shorts', scene_sec=2.6, music=None, end_text='', copy=None, loader=None):
    """상품 사진 + 문구 → 영상."""
    from . import detail
    from .coupang_std import clean_text as ok
    from .video import find_font, load_image, plan_scenes, color_scene
    font = find_font()
    if not font:
        return {'ok': False, 'message': '한글 글꼴을 찾지 못했어요.'}
    if not (p.get('images') or []):
        return {'ok': False, 'message': '사진이 없어서 영상을 만들 수 없어요 (상품 사진을 먼저 넣어 주세요).'}
    W, H, _ = SIZES.get(ratio, SIZES['shorts'])
    L = detail.LAYOUTS.get(p.get('category'), detail.DEFAULT_LAYOUT)
    accent, bg = _rgb(L['accent']), _rgb(L['soft'], (246, 242, 238))
    loader = loader or load_image
    frames, skipped, cache = [], [], {}
    for src, t1, t2 in plan_scenes(p, copy or p.get('copy_json') or {}):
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
        frames.append(scene(im, ok(t1), ok(t2), font, (W, H), accent, bg))
    colors = detail.color_names(p.get('options'))
    if colors and W <= H:
        cs = color_scene(colors, detail.SWATCH, font, accent, bg)
        frames.insert(min(2, len(frames)), _fit(cs, W, H, bg) if (W, H) != cs.size else cs)
    if end_text:
        frames.append(end_card(end_text.split('\n'), font, (W, H), accent))
    if len(frames) < 2:
        return {'ok': False, 'message': '열리는 사진이 부족해서 영상을 만들 수 없어요.', 'skipped': skipped}
    r = render(frames, out_path, (W, H), scene_sec, music)
    r['skipped'] = skipped
    return r


def from_images(paths, out_path, ratio='shorts', scene_sec=3.0, music=None, bg=(255, 255, 255)):
    """디자인 제작실 상세 장면(이미지들) → 영상. 긴 장면은 비율에 맞게 들어가요."""
    from PIL import Image
    W, H, _ = SIZES.get(ratio, SIZES['shorts'])
    frames = []
    for p in paths:
        try:
            frames.append(_fit(Image.open(p).convert('RGB'), W, H, bg))
        except Exception:  # noqa: BLE001
            pass
    if not frames:
        return {'ok': False, 'message': '장면 이미지를 읽지 못했어요.'}
    return render(frames, out_path, (W, H), scene_sec, music)


def safe_name(s):
    return re.sub(r'[^\w가-힣.\-]+', '_', str(s or 'video'))[:60]


def stamp():
    return time.strftime('%m%d_%H%M%S')
