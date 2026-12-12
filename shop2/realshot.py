"""🎥 실물 촬영 → 판매 흐름 (v116): 상품 사입 → 실물 촬영 → 쿠팡 상세페이지 → 쇼츠 → 상품 구매 유도.

- 사장님이 직접 찍은 사진·영상을 상품에 붙여요 (공급사 사진보다 앞에). 직접 찍은 거라 저작권 걱정이 줄어요.
- 쇼츠: 내가 찍은 세로 영상(있으면) 또는 내 사진으로 1080×1920 MP4. 자막은 그림으로 얹어요 (윈도우 글꼴 경로 문제 없음).
- 구매 유도 문구: 쿠팡 검색어/상품 주소를 넣은 제목·설명·고정 댓글·해시태그. 업로드는 사장님이 직접 (자동 업로드 없음).
"""
import re
import subprocess
import tempfile
from pathlib import Path

LOCAL_PREFIXES = ('http://127.0.0.1:8600/media/', 'http://localhost:8600/media/')
PHOTO_EXT = {'.jpg', '.jpeg', '.png', '.webp'}
VIDEO_EXT = {'.mp4', '.mov', '.m4v'}
MAX_PHOTO = 25 * 1024 * 1024
MAX_VIDEO = 400 * 1024 * 1024
STEPS = [('buy', '① 상품 사입'), ('shoot', '② 실물 촬영'), ('detail', '③ 쿠팡 상세페이지'), ('shorts', '④ 쇼츠 제작'), ('promo', '⑤ 구매 유도')]
SHOTS = {
    '요가복': ['정면 전신 (밝은 배경)', '뒷면 전신', '옆모습 (핏)', '원단 클로즈업 (손으로 늘려 보기)', '허리 밴드·봉제 디테일', '색상별 한 장씩', '착용 동작 (스트레칭)',
             '세로 영상 10~15초: 입고 움직이기 · 원단 늘리기'],
}
SHOTS_DEFAULT = ['정면 (밝은 배경)', '뒷면', '옆면', '디테일 클로즈업', '실제 사용 모습', '구성품 전체', '세로 영상 10~15초: 쓰는 모습']


def shots_for(category):
    return SHOTS.get(category or '', SHOTS_DEFAULT)


def local_url(name):
    return LOCAL_PREFIXES[0] + name


def is_local(u):
    return str(u or '').startswith(LOCAL_PREFIXES)


def localize(html, media_dir):
    """헤드리스 크롬 검수·JPG 내보내기용: 내 컴퓨터 사진 주소 → 파일 경로 (같은 프로그램에 다시 접속하지 않게)."""
    if not media_dir or not html:
        return html
    base = Path(media_dir).resolve().as_uri() + '/'
    for pfx in LOCAL_PREFIXES:
        html = html.replace(pfx, base)
    return html


def local_path(u, media_dir):
    for pfx in LOCAL_PREFIXES:
        if str(u).startswith(pfx):
            return Path(media_dir) / str(u)[len(pfx):]
    return None


def save_file(media_dir, filename, data, kind):
    """kind: photo|video. 반환 저장 이름 (media 기준 상대경로). 잘못된 파일이면 ValueError."""
    name = Path(filename or 'file').name
    ext = Path(name).suffix.lower()
    if kind == 'photo':
        if ext not in PHOTO_EXT:
            raise ValueError(f'{name}: 사진은 JPG·PNG·WEBP만')
        if len(data) > MAX_PHOTO:
            raise ValueError(f'{name}: 사진이 너무 커요')
        from PIL import Image, ImageOps
        import io
        try:
            im = Image.open(io.BytesIO(data))
            im = ImageOps.exif_transpose(im).convert('RGB')      # 휴대폰 사진 회전 바로잡기
        except Exception as e:  # noqa: BLE001
            raise ValueError(f'{name}: 사진을 열 수 없어요') from e
        if max(im.size) > 2000:
            im.thumbnail((2000, 2000))
        folder = Path(media_dir) / 'real'
        folder.mkdir(parents=True, exist_ok=True)
        out = folder / f"{_stamp()}_{re.sub(r'[^0-9A-Za-z가-힣_-]+', '_', Path(name).stem)[:30]}.jpg"
        im.save(out, 'JPEG', quality=90)
        return f'real/{out.name}'
    if ext not in VIDEO_EXT:
        raise ValueError(f'{name}: 영상은 MP4·MOV만')
    if len(data) > MAX_VIDEO:
        raise ValueError(f'{name}: 영상이 너무 커요 (400MB까지)')
    if not data:
        raise ValueError(f'{name}: 빈 파일')
    folder = Path(media_dir) / 'real'
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{_stamp()}_{re.sub(r'[^0-9A-Za-z가-힣_-]+', '_', Path(name).stem)[:30]}{ext}"
    out.write_bytes(data)
    return f'real/{out.name}'


def _stamp():
    import time
    import random
    return time.strftime('%y%m%d%H%M%S') + f'{random.randint(0, 999):03d}'


def merge_images(real, current, real_first=True):
    """상품 사진 = 내 사진 + 기존 사진 (겹치면 하나만)."""
    out = []
    for u in (list(real) + list(current or [])) if real_first else (list(current or []) + list(real)):
        if u and u not in out:
            out.append(u)
    return out


def search_word(p):
    """쿠팡에서 찾을 때 쓸 짧은 검색어: 직접 정한 것 > 쿠팡 상품명 앞 3낱말."""
    name = re.sub(r'[\[\]()]', ' ', str(p.get('coupang_name') or p.get('keyword') or '')).split()
    return ' '.join(name[:3])


def promo(p, brand='', word='', link=''):
    """쇼츠 제목 · 설명 · 고정 댓글 · 해시태그. 과장·근거 없는 숫자 없이."""
    name = p.get('coupang_name') or p.get('keyword') or ''
    word = (word or search_word(p)).strip()
    cat = p.get('category') or ''
    where = f'쿠팡에서 "{word}" 검색' + (f' 또는 {link}' if link else '')
    tags = ['#' + re.sub(r'\s+', '', x) for x in [cat, word.split()[0] if word else '', brand, '쿠팡추천', '쇼츠'] if x]
    title = f'{name[:40]} 실물 그대로 보여드려요'
    desc = (f'{brand + " · " if brand else ""}{name}\n직접 사서 직접 찍은 실물 영상이에요.\n\n'
            f'🛒 구매: {where}\n\n{" ".join(dict.fromkeys(tags))}')
    pin = f'📌 이 상품은 {where} 하시면 바로 나와요! 사이즈·색상 궁금한 점은 댓글로 물어봐 주세요.'
    return {'title': title[:100], 'desc': desc, 'pin': pin, 'tags': ' '.join(dict.fromkeys(tags)), 'word': word, 'end': f'쿠팡에서 "{word}" 검색'}


def text_png(path, lines, font, width=1080, size=58, box=True):
    """자막 그림 (투명 배경 PNG)."""
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(font, size)
    tmp = Image.new('RGBA', (width, 10))
    d = ImageDraw.Draw(tmp)
    wrapped = []
    for ln in lines:
        cur = ''
        for ch in ln:
            if d.textlength(cur + ch, font=f) > width - 140:
                wrapped.append(cur)
                cur = ch
            else:
                cur += ch
        wrapped.append(cur)
    lh = int(size * 1.35)
    h = lh * len(wrapped) + 60
    im = Image.new('RGBA', (width, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if box:
        d.rounded_rectangle((40, 0, width - 40, h), radius=28, fill=(0, 0, 0, 150))
    for i, ln in enumerate(wrapped):
        w = d.textlength(ln, font=f)
        d.text(((width - w) / 2, 30 + i * lh), ln, font=f, fill=(255, 255, 255, 255))
    im.save(path)
    return h


def shorts_from_video(ffmpeg, font, src, out, title, end_text, seconds=15, timeout=300):
    """내가 찍은 영상 → 세로 1080×1920 · 최대 15초 · 위 제목 자막 · 마지막 4초 구매 안내 자막. 소리는 그대로."""
    if not ffmpeg:
        return {'ok': False, 'message': 'FFmpeg이 없어요 (무료) → 설치 명령을 다시 실행하면 함께 설치돼요.'}
    if not font:
        return {'ok': False, 'message': '한글 글꼴을 찾지 못했어요.'}
    seconds = max(5, min(60, int(seconds)))
    try:
        from .video import probe
        dur = probe(ffmpeg, src)[2]
        if dur and dur < seconds:
            seconds = max(3, int(dur))         # 찍은 영상이 더 짧으면 그 길이로 (구매 안내는 마지막 4초)
    except Exception:  # noqa: BLE001
        pass
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        t1, t2 = Path(td) / 't.png', Path(td) / 'e.png'
        text_png(t1, [title], font, size=60)
        text_png(t2, [end_text, '설명란에 구매 안내가 있어요'], font, size=62)
        endst = max(0, seconds - 4)
        fc = ('[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30[b];'
              '[b][1:v]overlay=(W-w)/2:160[t];'
              f"[t][2:v]overlay=(W-w)/2:H-h-260:enable='gte(t,{endst})',format=yuv420p[v]")
        args = [ffmpeg, '-y', '-loglevel', 'error', '-i', str(src), '-i', str(t1), '-i', str(t2), '-t', str(seconds),
                '-filter_complex', fc, '-map', '[v]', '-map', '0:a?', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
                '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', str(out)]
        try:
            r = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        except subprocess.TimeoutExpired:
            return {'ok': False, 'message': '쇼츠 만들기가 너무 오래 걸려 멈췄어요.'}
        if r.returncode != 0 or not out.exists():
            return {'ok': False, 'message': 'FFmpeg 오류: ' + (r.stderr or '')[-300:]}
    return {'ok': True, 'message': f'내 영상으로 쇼츠 · 약 {seconds}초 · 1080×1920 · 마지막 4초 구매 안내 자막'}
