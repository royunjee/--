"""🎬 대본 → 영상 짜집기 (v120) — 사장님이 가진 영상·사진 파일을 대본 줄마다 잘라 붙이고 자막·음악을 넣어 MP4로.

- 무료 로컬 도구(FFmpeg·Pillow)만 사용. 유료 영상 서비스·유튜브 업로드 없음.
- 쓸 수 있는 영상: 사장님이 직접 찍은 것, 공급처가 쓰라고 준 상품 영상, 사용 허락(라이선스)을 받은 것.
  남의 SNS(샤오홍슈·틱톡 등) 영상을 내려받아 판매용으로 다시 쓰는 건 저작권 문제가 있어 넣지 않음.
"""
import subprocess
import tempfile
from pathlib import Path

from . import video as _v
from .videostudio import SIZES, FPS

VIDEO_EXT = ('.mp4', '.mov', '.m4v', '.webm', '.mkv', '.avi')
IMAGE_EXT = ('.jpg', '.jpeg', '.png', '.webp')


def _sub_png(text, size, font_path, path):
    """자막 한 장 (투명 바탕 + 아래쪽 반투명 띠)."""
    from PIL import Image, ImageDraw, ImageFont
    W, H = size
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    text = str(text or '').strip()
    if text:
        d = ImageDraw.Draw(im)
        fs = max(36, W // 16)
        font = ImageFont.truetype(font_path, fs)
        lines = _v._wrap(d, text, font, int(W * 0.86))[:3]
        lh = int(fs * 1.35)
        box_h = lh * len(lines) + fs
        y0 = int(H * 0.78) - box_h // 2
        d.rounded_rectangle([int(W * 0.05), y0, int(W * 0.95), y0 + box_h], radius=fs // 2, fill=(0, 0, 0, 150))
        y = y0 + fs // 2
        for ln in lines:
            w = d.textlength(ln, font=font)
            d.text(((W - w) / 2, y), ln, font=font, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255))
            y += lh
    im.save(path)


def _run(args, timeout):
    r = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError('FFmpeg 오류: ' + (r.stderr or '')[-300:])


def duration(ffmpeg, path):
    return _v.probe(ffmpeg, path)[2]


def auto_scenes(lines, files, ffmpeg=None, per_char=0.16, min_sec=2.0, max_sec=6.0):
    """대본 줄 → 장면. 줄마다 파일을 차례로 쓰고, 같은 영상을 다시 쓰면 이어지는 부분부터."""
    ffmpeg = ffmpeg or _v.find_ffmpeg()
    lines = [str(t).strip() for t in lines if str(t).strip()]
    files = [str(f) for f in files]
    if not lines or not files:
        return []
    used, out = {}, []
    for i, t in enumerate(lines):
        f = files[i % len(files)]
        sec = round(max(min_sec, min(max_sec, len(t) * per_char + 0.8)), 1)
        start = used.get(f, 0.0)
        if Path(f).suffix.lower() in VIDEO_EXT and ffmpeg:
            total = duration(ffmpeg, f) or 0
            if total and start + sec > total:
                start = 0.0 if total <= sec else max(0.0, total - sec)
        used[f] = start + sec
        out.append({'file': f, 'start': start, 'sec': sec, 'text': t})
    return out


def make(scenes, out_path, ratio='shorts', music=None, keep_audio=False, ffmpeg=None, font=None, timeout=900):
    """scenes=[{file, start, sec, text}] → MP4. 반환 {'ok', 'path', 'seconds', 'scenes', 'message'}"""
    ffmpeg = ffmpeg or _v.find_ffmpeg()
    font = font or _v.find_font()
    if not ffmpeg:
        return {'ok': False, 'message': 'FFmpeg이 없어요 (무료) → 설치 파일을 다시 실행하면 함께 설치돼요.'}
    if not font:
        return {'ok': False, 'message': '한글 글꼴을 찾지 못했어요.'}
    W, H, _ = SIZES.get(ratio, SIZES['shorts'])
    good = [s for s in scenes if Path(str(s.get('file') or '')).is_file() and Path(s['file']).suffix.lower() in VIDEO_EXT + IMAGE_EXT]
    if not good:
        return {'ok': False, 'message': '쓸 수 있는 영상·사진 파일이 없어요.'}
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total = 0.0
    try:
        with tempfile.TemporaryDirectory() as td:
            segs = []
            for i, s in enumerate(good):
                sec = max(0.5, min(float(s.get('sec') or 3), 30))
                start = max(0.0, float(s.get('start') or 0))
                png = Path(td) / f's{i}.png'
                _sub_png(s.get('text'), (W, H), font, png)
                seg = Path(td) / f'{i:03d}.mp4'
                is_img = Path(s['file']).suffix.lower() in IMAGE_EXT
                src = (['-loop', '1', '-t', f'{sec}', '-i', s['file']] if is_img else ['-ss', f'{start}', '-t', f'{sec}', '-i', s['file']])
                use_audio = keep_audio and not is_img
                fc = (f'[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS}[b];'
                      f'[b][1:v]overlay=0:0,format=yuv420p[v]')
                args = [ffmpeg, '-y', '-loglevel', 'error'] + src + ['-i', str(png)]
                if not use_audio:
                    args += ['-f', 'lavfi', '-t', f'{sec}', '-i', 'anullsrc=r=44100:cl=stereo']
                args += ['-filter_complex', fc, '-map', '[v]', '-map', '0:a?' if use_audio else '2:a', '-t', f'{sec}',
                         '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-c:a', 'aac', '-ar', '44100', '-ac', '2', str(seg)]
                _run(args, timeout)
                segs.append(seg)
                total += sec
            lst = Path(td) / 'list.txt'
            lst.write_text(''.join(f"file '{p.as_posix()}'\n" for p in segs), encoding='utf-8')
            joined = Path(td) / 'joined.mp4'
            _run([ffmpeg, '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', str(lst), '-c', 'copy', str(joined)], timeout)
            if music and Path(music).is_file():
                mix = ('[0:a][1:a]amix=inputs=2:duration=first:weights=1 0.35[a]' if keep_audio else '[1:a]volume=0.8[a]')
                _run([ffmpeg, '-y', '-loglevel', 'error', '-i', str(joined), '-stream_loop', '-1', '-i', str(music), '-filter_complex', mix,
                      '-map', '0:v', '-map', '[a]', '-t', f'{total}', '-c:v', 'copy', '-c:a', 'aac', '-movflags', '+faststart', str(out_path)], timeout)
            else:
                _run([ffmpeg, '-y', '-loglevel', 'error', '-i', str(joined), '-c', 'copy', '-movflags', '+faststart', str(out_path)], timeout)
    except subprocess.TimeoutExpired:
        return {'ok': False, 'message': '영상 만들기가 너무 오래 걸려 멈췄어요.'}
    except RuntimeError as e:
        return {'ok': False, 'message': str(e)}
    return {'ok': True, 'path': str(out_path), 'seconds': round(total, 1), 'scenes': len(good),
            'message': f'{len(good)}장면 · 약 {round(total, 1)}초 · {W}×{H}' + (f' · 못 쓴 파일 {len(scenes) - len(good)}개는 뺐어요' if len(good) < len(scenes) else '')}
