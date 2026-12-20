"""😂 웃긴 영상 공장 (v122) — 주제 하나로 '풍자 자막 + 움직이는 사진' 롱폼(최대 15분) 영상을 만들어요.

흐름: ① 주제 입력 → ② 장면표(사진 설명 + 웃긴 자막) 만들기
        - 무료 AI(Ollama·Gemini 키)가 연결돼 있으면 자동으로, 아니면 'Gemini에 붙여넣을 요청문'을 복사해서 Gemini 웹에서 받아 붙여넣기
      → ③ 사진 주문서를 Gemini(이미지 만들기)에 붙여넣어 사진을 만들고 내려받아 올리기
      → ④ 영상 만들기 (사진마다 넓게/가까이 컷 · 컷마다 10초 이하 · 천천히 움직임 · 자막 · 로고 · 배경음악)

- 비용 0원: FFmpeg + Pillow만 써요. 유료 영상 서비스·유튜브 업로드는 넣지 않았어요.
- 남의 사진·영상을 긁어 오지 않아요. 사진은 사장님이 직접 만들거나 찍은 것만 올려요.
"""
import json
import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FREE_AI = ('ollama', 'gemini')
SIZES = {'wide': (1920, 1080, '가로 16:9 (유튜브 롱폼)'), 'shorts': (1080, 1920, '세로 9:16 (쇼츠·릴스)')}
MAX_CUT = 10.0      # 컷 하나 최대 길이(초)
MIN_CUT = 3.0
IMG_EXT = ('.jpg', '.jpeg', '.png', '.webp')
REAL = ('스마트폰으로 찍은 평범한 실제 다큐 사진처럼 자연광, 약간의 노이즈와 자연스러운 흠. '
        '과장된 조명·CG·광고 느낌·지나치게 매끈한 표면 금지. 글자·숫자·로고·워터마크 없이.')


# ─────────────────────────────── ② 장면표
def request_text(topic, scenes=25, brand=''):
    """Gemini·GPT 웹에 그대로 붙여넣는 요청문 (무료 AI가 없을 때)."""
    topic = (topic or '').strip() or '주제'
    who = f"'{brand}' 채널" if brand else '내 채널'
    return f"""{who}의 유튜브 영상 '{topic}' 장면표를 만들어줘. 말투는 가볍게 비꼬는 풍자, 피식 웃기게.
규칙:
1) 장면 {scenes}개. 장면마다 사진 1장 + 화면 자막 2개.
2) 사진: 실제로 찍을 수 있는 평범한 장면을 한 문장으로 (사람·물건·장소). 글자·간판·로고가 보이는 장면은 빼.
3) 자막: 한 줄에 22자 이내. 정보는 정확하게, 웃음은 비유와 반전으로. 지어낸 숫자·통계·가격·연구결과 금지.
4) 순서: 웃긴 도입 → 이유·과정 설명 → 실생활 꿀팁 → 마무리. 마지막 자막은 "{brand or '채널'}이었습니다" 같은 인사.
5) 아래 형식만 출력. 다른 말은 쓰지 마.
장면 1
사진: (사진 설명)
자막: (첫 번째 자막)
자막: (두 번째 자막)
장면 2
..."""


def parse_plan(text):
    """'사진:/자막:' 줄 형식(또는 JSON 목록)을 [{'photo': str, 'caps': [str]}]로."""
    t = re.sub(r'<think>.*?</think>', '', str(text or ''), flags=re.S).strip()
    t = re.sub(r'^```(?:json)?\s*|\s*```$', '', t)
    if t[:1] in '[{':
        try:
            d = json.loads(t)
            d = d.get('scenes', d) if isinstance(d, dict) else d
            out = []
            for s in d:
                caps = s.get('caps') or s.get('captions') or s.get('자막') or []
                caps = [caps] if isinstance(caps, str) else caps
                out.append({'photo': str(s.get('photo') or s.get('사진') or '').strip(), 'caps': [_cap(x) for x in caps if _cap(x)]})
            return [s for s in out if s['photo'] or s['caps']]
        except (ValueError, AttributeError, TypeError):
            pass
    scenes, cur = [], None
    for raw in t.splitlines():
        ln = re.sub(r'^[\s\-*•>#\d.)]*', '', raw).strip().replace('**', '')
        m = re.match(r'(사진|이미지|장면\s*사진|photo)\s*[:：]\s*(.+)', ln, re.I)
        if m:
            cur = {'photo': m.group(2).strip(), 'caps': []}
            scenes.append(cur)
            continue
        m = re.match(r'(자막|캡션|caption)\s*\d*\s*[:：]\s*(.+)', ln, re.I)
        if m and _cap(m.group(2)):
            if cur is None:
                cur = {'photo': '', 'caps': []}
                scenes.append(cur)
            cur['caps'].append(_cap(m.group(2)))
    return [s for s in scenes if s['caps']]


def _cap(x):
    x = re.sub(r'^\(|\)$', '', str(x or '').strip()).strip().strip('"“”\'')
    return x[:40]


def photo_prompts(scenes):
    """Gemini '이미지 만들기'에 붙여넣을 사진 주문서 (번호 = 올릴 파일 순서)."""
    return [f'{i + 1:02d}. 실제 사진 1장 만들어줘. 가로 16:9. {REAL} 장면: {s["photo"]}' for i, s in enumerate(scenes)]


def make_plan(c, topic, scenes=25, brand='', caller=None):
    """무료 AI로 장면표. 반환 (scenes, 설명). AI가 없거나 실패하면 ([], 이유)."""
    from . import agent as ag
    s = ag.settings(c)
    prov = s.get('provider')
    if prov not in FREE_AI:
        return [], f"{ag.PROVIDERS.get(prov, {}).get('이름', prov)}는 유료라 쓰지 않아요 → 요청문을 Gemini 웹에 붙여넣어 주세요"
    key = ag._key(prov)
    if not key:
        return [], '무료 AI가 꺼져 있어요 → 요청문을 Gemini 웹에 붙여넣어 주세요'
    if prov == 'ollama':
        ag.OLLAMA['ctx'] = max(8192, min(int(s.get('ollama_ctx') or 16384), 131072))
    try:
        out = (caller or ag.CALLERS[prov])(key, s.get(prov + '_model'), '너는 한국 유튜브 풍자 영상 작가야.',
                                          [{'role': 'user', 'content': request_text(topic, scenes, brand)}], [])
        sc = parse_plan(out.get('text'))
    except Exception as e:  # noqa: BLE001
        return [], f'AI 오류: {str(e)[:100]} → 요청문을 Gemini 웹에 붙여넣어 주세요'
    if len(sc) < 3:
        return [], 'AI 답이 형식에 안 맞았어요 → 요청문을 Gemini 웹에 붙여넣어 주세요'
    return sc, ag.PROVIDERS[prov]['이름']


# ─────────────────────────────── 작업 폴더
def new_job(root, topic, minutes=8, ratio='wide', brand='', scenes=25):
    root = Path(root)
    jid = time.strftime('%Y%m%d_%H%M%S')
    d = root / jid
    (d / 'img').mkdir(parents=True, exist_ok=True)
    job = {'id': jid, 'topic': str(topic or '').strip()[:60], 'minutes': max(1.0, min(float(minutes or 8), 15.0)),
           'ratio': ratio if ratio in SIZES else 'wide', 'brand': str(brand or '').strip()[:12], 'n': max(3, min(int(scenes or 25), 80)),
           'scenes': [], 'music': '', 'blur_mark': True, 'created': time.strftime('%m-%d %H:%M')}
    save_job(root, job)
    return job


def load_job(root, jid):
    p = Path(root) / Path(str(jid)).name / 'job.json'
    return json.loads(p.read_text(encoding='utf-8')) if p.is_file() else None


def save_job(root, job):
    p = Path(root) / job['id'] / 'job.json'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(job, ensure_ascii=False, indent=1), encoding='utf-8')


def images(root, jid):
    d = Path(root) / Path(str(jid)).name / 'img'
    return sorted([f for f in d.glob('*') if f.suffix.lower() in IMG_EXT], key=lambda f: _natural(f.name)) if d.is_dir() else []


def _natural(s):
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r'(\d+)', s)]


def jobs(root, limit=20):
    out = []
    for d in sorted(Path(root).glob('*/job.json'), reverse=True)[:limit]:
        try:
            j = json.loads(d.read_text(encoding='utf-8'))
        except ValueError:
            continue
        j['video'] = (d.parent / 'video.mp4').is_file()
        j['nimg'] = len(images(root, j['id']))
        out.append(j)
    return out


def status(root, jid):
    p = Path(root) / Path(str(jid)).name / 'status.json'
    for _ in range(5):
        try:
            return json.loads(p.read_text(encoding='utf-8')) if p.is_file() else {'state': 'idle'}
        except (ValueError, OSError):
            time.sleep(0.05)
    return {'state': 'running', 'step': '…'}


_SLOCK = threading.Lock()


def _set_status(d, **kw):
    with _SLOCK:                                   # 반쯤 쓴 파일을 읽지 않게: 임시 파일에 쓰고 바꿔치기
        tmp = d / 'status.tmp'
        tmp.write_text(json.dumps(kw, ensure_ascii=False), encoding='utf-8')
        tmp.replace(d / 'status.json')


# ─────────────────────────────── ④ 영상
def cuts(job, nimg):
    """[(사진번호, 움직임, 자막)] — 자막 1개 = 컷 1개. 사진이 장면보다 적으면 돌려 써요."""
    out, modes = [], ['W', 'R', 'C', 'L', 'w']
    for i, s in enumerate(job['scenes']):
        for k, cap in enumerate(s['caps'][:3]):
            out.append((i % max(1, nimg), 'W' if k == 0 and i % 2 == 0 else ('w' if k == 0 else modes[(i + k) % 5]), cap))
    return out


def cut_seconds(job, n):
    if not n:
        return 0.0, ''
    sec = job['minutes'] * 60 / n
    note = ''
    if sec > MAX_CUT:
        note = f"컷이 {n}개라 컷당 {MAX_CUT:.0f}초로 맞추면 {n * MAX_CUT / 60:.1f}분이에요. {job['minutes']:.0f}분을 채우려면 장면을 늘려 주세요."
        sec = MAX_CUT
    return max(MIN_CUT, round(sec, 2)), note


def _font(path, size):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def _wrap(draw, text, font, maxw):
    lines, cur = [], ''
    for w in text.split(' '):
        t = (cur + ' ' + w).strip()
        if draw.textlength(t, font=font) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    out = []
    for ln in lines:                      # 띄어쓰기 없이 긴 줄은 글자 단위로
        while draw.textlength(ln, font=font) > maxw and len(ln) > 1:
            k = len(ln)
            while k > 1 and draw.textlength(ln[:k], font=font) > maxw:
                k -= 1
            out.append(ln[:k])
            ln = ln[k:]
        out.append(ln)
    return out[:3]


def prep_image(src, dst, W, H, blur_mark=True):
    """사진을 화면보다 10% 크게 잘라 맞추고(움직일 여유), Gemini 별표 자리를 흐리게."""
    from PIL import Image, ImageFilter, ImageOps
    im = ImageOps.exif_transpose(Image.open(src)).convert('RGB')
    if blur_mark:
        w, h = im.size
        box = (int(w * .885), int(h * .79), int(w * .95), int(h * .9))
        im.paste(im.crop(box).filter(ImageFilter.GaussianBlur(max(6, w // 120))), box[:2])
        box = (0, int(h * .955), int(w * .035), h)          # 화면 캡처에 남은 작은 아이콘 자리
        im.paste(im.crop(box).filter(ImageFilter.GaussianBlur(8)), box[:2])
    SW, SH = round(W * 1.1), round(H * 1.1)
    im = ImageOps.fit(im, (SW, SH), Image.LANCZOS)
    im.save(dst, quality=93)
    return SW, SH


def overlay(dst, W, H, cap, brand, font_path):
    from PIL import Image, ImageDraw
    o = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(o)
    fs = round(W * (0.032 if W > H else 0.062))
    f = _font(font_path, fs)
    lines = _wrap(d, cap, f, W * 0.88)
    lh = fs * 1.3
    y = H * (0.93 if W > H else 0.80) - lh * len(lines)
    for i, ln in enumerate(lines):
        d.text((W / 2 - d.textlength(ln, font=f) / 2, y + i * lh), ln, font=f, fill='white', stroke_width=max(4, fs // 9), stroke_fill=(30, 25, 25))
    if brand:
        f2 = _font(font_path, round(W * 0.0156 if W > H else W * 0.03))
        tw = d.textlength(brand, font=f2)
        pad, top, right = W * 0.012, H * 0.034, W * 0.979
        bh = f2.size * 1.9
        d.rounded_rectangle((right - tw - pad * 2.4, top, right, top + bh), radius=int(bh / 2), fill=(214, 48, 49, 235))
        d.text((right - tw - pad * 1.2, top + bh / 2 - f2.size * 0.62), brand, font=f2, fill='white')
    o.save(dst)


def _motion(mode, W, H, SW, SH, D):
    """crop 식 — W/w: 화면 크기로 좌→우/우→좌, L/R/C: 80%로 가까이 잡고 살짝 이동."""
    if mode in 'Ww':
        cw, ch, y = W, H, (SH - H) // 2
        a, b = (0, SW - W) if mode == 'W' else (SW - W, 0)
    else:
        cw, ch = round(W * 0.8) // 2 * 2, round(H * 0.8) // 2 * 2
        y = (SH - ch) // 2
        span = SW - cw
        a, b = {'L': (0, span * 0.16), 'R': (span, span * 0.84), 'C': (span * 0.42, span * 0.58)}[mode]
    return f"crop={cw}:{ch}:'{a:.1f}+({b - a:.1f})*t/{D}':{y},scale={W}:{H}:flags=lanczos"


def music_args(ffmpeg, music, total):
    if music and Path(music).is_file():
        return ['-stream_loop', '-1', '-i', str(music)], f'volume=0.55,afade=in:d=1.5,afade=out:st={max(0, total - 4):.2f}:d=4'
    k = 'mod(floor(t/2.4),4)'
    f = f'(261.63*eq({k},0)+196*eq({k},1)+220*eq({k},2)+174.61*eq({k},3))'
    pad = f'0.05*(sin(2*PI*{f}*t)+sin(2*PI*{f}*1.2599*t)+sin(2*PI*{f}*1.4983*t)+0.8*sin(PI*{f}*t))'
    nt = f'(1+0.2599*eq(mod(floor(t*2.5),4),1)+0.4983*eq(mod(floor(t*2.5),4),2)+eq(mod(floor(t*2.5),4),3))'
    pluck = f'0.09*sin(2*PI*2*{f}*{nt}*t)*exp(-7*mod(t,0.4))'
    expr = f'{pad}+{pluck}'
    return (['-f', 'lavfi', '-i', f"aevalsrc='{expr}':s=44100:d={total:.2f}"],
            f'lowpass=f=4200,volume=0.8,afade=in:d=2,afade=out:st={max(0, total - 4):.2f}:d=4')


def build(root, jid, ffmpeg, font_path, music='', workers=2, run=subprocess.run):
    """영상 만들기. 반환 {'ok', 'path'|'message', ...}. status.json에 진행 상황을 남겨요."""
    root = Path(root)
    d = root / Path(str(jid)).name
    job = load_job(root, jid)
    if not job:
        return {'ok': False, 'message': '작업을 찾을 수 없어요.'}
    imgs = images(root, jid)
    if not job.get('scenes'):
        return {'ok': False, 'message': '장면표가 없어요. ②를 먼저 해 주세요.'}
    if not imgs:
        return {'ok': False, 'message': '사진이 없어요. ③에서 사진을 올려 주세요.'}
    if not ffmpeg:
        return {'ok': False, 'message': '영상 도구(FFmpeg)가 없어요. 설치 파일을 다시 실행해 주세요.'}
    if not font_path:
        return {'ok': False, 'message': '한글 글꼴을 찾지 못했어요.'}
    W, H = SIZES[job['ratio']][:2]
    cl = cuts(job, len(imgs))
    D, note = cut_seconds(job, len(cl))
    work = d / 'work'
    if work.exists():
        shutil.rmtree(work)
    (work / 'parts').mkdir(parents=True)
    _set_status(d, state='running', done=0, total=len(cl), step='사진 준비')
    SW = SH = 0
    for i, f in enumerate(imgs):
        SW, SH = prep_image(f, work / f'src_{i:02d}.jpg', W, H, job.get('blur_mark', True))
    errs = []
    done = [0]
    lock = threading.Lock()

    def one(k):
        ii, mode, cap = cl[k]
        ov = work / f'cap_{k:03d}.png'
        overlay(ov, W, H, cap, job.get('brand', ''), font_path)
        fade = ',fade=in:st=0:d=0.8' if k == 0 else (f',fade=out:st={D - 1.5:.2f}:d=1.5' if k == len(cl) - 1 else '')
        tmp, out = work / 'parts' / f't_{k:03d}.mp4', work / 'parts' / f'p_{k:03d}.mp4'
        cmd = [ffmpeg, '-y', '-loglevel', 'error', '-framerate', '30', '-i', str(work / f'src_{ii:02d}.jpg'), '-i', str(ov),
               '-filter_complex', f"[0:v]loop=-1:1,trim=duration={D},{_motion(mode, W, H, SW, SH, D)}[b];[b][1:v]overlay=0:0,format=yuv420p{fade}",
               '-r', '30', '-c:v', 'libx264', '-crf', '20', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', str(tmp)]
        r = run(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            errs.append((k, (r.stderr or '')[-200:]))
            return
        tmp.replace(out)
        with lock:
            done[0] += 1
            _set_status(d, state='running', done=done[0], total=len(cl), step='컷 만드는 중')

    with ThreadPoolExecutor(max(1, workers)) as ex:
        list(ex.map(one, range(len(cl))))
    if errs:
        _set_status(d, state='error', message=f'{len(errs)}개 컷 실패: {errs[0][1]}')
        return {'ok': False, 'message': f'{len(errs)}개 컷을 못 만들었어요: {errs[0][1]}'}
    (work / 'parts' / 'list.txt').write_text(''.join(f"file 'p_{k:03d}.mp4'\n" for k in range(len(cl))), encoding='utf-8')
    total = D * len(cl)
    _set_status(d, state='running', done=len(cl), total=len(cl), step='음악 넣는 중')
    ain, af = music_args(ffmpeg, music, total)
    tmp = d / 'video_tmp.mp4'
    cmd = [ffmpeg, '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', str(work / 'parts' / 'list.txt'), *ain,
           '-map', '0:v', '-map', '1:a', '-af', af, '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-t', f'{total:.2f}', str(tmp)]
    r = run(cmd, capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        _set_status(d, state='error', message=(r.stderr or '')[-200:])
        return {'ok': False, 'message': '합치기 실패: ' + (r.stderr or '')[-200:]}
    tmp.replace(d / 'video.mp4')
    (d / '장면표.txt').write_text(plan_text(job['scenes']), encoding='utf-8')
    shutil.rmtree(work, ignore_errors=True)
    msg = f'{len(cl)}컷 · 컷당 {D:.1f}초 · 총 {int(total // 60)}분 {int(total % 60)}초' + (f' · {note}' if note else '')
    _set_status(d, state='done', message=msg)
    return {'ok': True, 'path': str(d / 'video.mp4'), 'message': msg}


def plan_text(scenes):
    return '\n'.join(f'장면 {i + 1}\n사진: {s["photo"]}\n' + ''.join(f'자막: {c}\n' for c in s['caps']) for i, s in enumerate(scenes))


# ─────────────────────────────── ⑤ 업로드 글 (유튜브·인스타·틱톡) + 틈새 키워드
# 자동 업로드는 하지 않아요. 글·해시태그를 만들어 주면 사장님이 복사해서 올려요.
# 검색량 숫자는 네이버 검색광고 API(공식·사장님 키)로 확인된 것만 보여 줘요. 없으면 '검색량 미확인'으로 표시.
INTENTS = ['가격', '오른 이유', '싸게 사는 법', '고르는 법', '보관법', '꿀팁', '현실', '비교', '실패 없는 선택', '제철']
GENERIC_TAGS = ['생활꿀팁', '알뜰소비', '장보기꿀팁', '정보', '꿀팁']
_JOSA = re.compile(r'(은|는|이|가|을|를|에|의|도|로|으로|와|과|랑|에서|까지|부터|만|이랑|처럼|보다)$')
_STOP = {'그런데', '그럼', '오늘', '우리', '정말', '진짜', '이렇게', '도대체', '어떻게', '하나', '바로', '여기', '지금', '아직', '그래도',
         '결국', '조금', '살짝', '너무', '같이', '다시', '이분', '사진', '장면', '실제', '모습', '있다', '한다', '있는', '하는', '없이',
         '왜', '이유', '방법', '채널', '오래', '대부분', '먼저', '제일', '가장'}


def _words(text):
    out = []
    for w in re.findall(r'[가-힣A-Za-z0-9]{2,}', str(text or '')):
        w = _JOSA.sub('', w) if len(w) > 2 else w
        if len(w) >= 2 and w not in _STOP and not re.search(r'(니다|어요|아요|해요|세요|까요|비쌀까|습니다|었|였|겠)$', w):
            out.append(w)
    return out


def core_words(job):
    """주제에서 핵심 낱말 (장면표에 자주 나오는 순)."""
    from collections import Counter
    body = Counter(_words(' '.join(s['photo'] + ' ' + ' '.join(s['caps']) for s in job.get('scenes', []))))
    topic = _words(job.get('topic', ''))
    ranked = sorted(dict.fromkeys(topic), key=lambda w: -body.get(w, 0))
    extra = [w for w, n in body.most_common(12) if n >= 2 and w not in ranked]
    return (ranked + extra)[:8] or [job.get('topic', '영상')[:10]]


def longtail(job, limit=24):
    """롱테일 후보: 핵심 낱말 + 검색 의도(가격·고르는 법…) + 장면표에 나온 '꾸밈말 + 핵심' 묶음."""
    core = core_words(job)
    main = core[0]
    caps = ' '.join(' '.join(s['caps']) for s in job.get('scenes', []))
    photos = ' '.join(s['photo'] for s in job.get('scenes', []))
    bad_end = re.compile(r'(을|를|은|는|의|에|도|로|와|과|러|고|면|서|지|게|있|었|던|며|든|아|어|요|다|까|죠|네)$')
    pairs = {}
    for src, w8 in ((caps, 2), (photos, 1)):
        for m in re.finditer(r'(?<![가-힣])([가-힣]{2,5})\s+' + re.escape(main) + r"(?:[은는이가을를도의에와과만]|[\'’\"]|\s|$)(?![가-힣]{2})", src):
            w = m.group(1)
            if w != main and w not in _STOP and not bad_end.search(w):
                pairs[f'{w} {main}'] = pairs.get(f'{w} {main}', 0) + w8
    for m in re.finditer(r'(?<![가-힣])' + re.escape(main) + r'\s+([가-힣]{2,4})(?![가-힣])', caps + ' ' + photos):
        w = m.group(1)
        if w != main and w not in _STOP and not bad_end.search(w) and not re.search(r'(니다|입니|예요|이에)', w):
            pairs[f'{main} {w}'] = pairs.get(f'{main} {w}', 0) + 1
    topic_pairs = [f'{c} {main}' for c in core[1:3] if c != main and c in job.get('topic', '')]
    ranked = [k for k, _ in sorted(pairs.items(), key=lambda kv: -kv[1])]
    out = [main] + topic_pairs + [f'{main} {i}' for i in INTENTS[:5]] + ranked[:8] + [f'{main} {i}' for i in INTENTS[5:]] + ranked[8:]
    return list(dict.fromkeys(k.strip() for k in out if k.strip()))[:limit]


def chapters(job, nimg):
    """유튜브 챕터 (00:00부터, 5장면마다)."""
    cl = cuts(job, nimg or len(job.get('scenes', [])))
    sec, _ = cut_seconds(job, len(cl))
    out, t, k = [], 0.0, 0
    for i, s in enumerate(job.get('scenes', [])):
        if i % 5 == 0:
            out.append(f'{int(t // 60):02d}:{int(t % 60):02d} {s["caps"][0][:30]}')
        t += sec * min(3, len(s['caps']))
        k += 1
    return out if len(out) >= 3 else []


def _tag(w):
    return '#' + re.sub(r'\s+', '', w)


SEO_SYSTEM = """너는 한국 유튜브·인스타·틱톡 운영자야. 영상 장면표를 보고 업로드 글을 쓴다. JSON 하나만 출력해.
규칙: 장면표에 없는 숫자·가격·통계·효능·'1위/최고' 같은 표현을 새로 만들지 마. 검색량을 추측해서 쓰지 마.
형식: {"youtube_titles":["(핵심 키워드를 앞에, 50자 이내) 3개"],"youtube_desc":"3~5줄","instagram":"3~5줄 + 마지막 줄 질문",
"tiktok":"100자 이내 한 줄","longtail":["검색될 만한 3~5어절 롱테일 키워드 15개"],"hashtags":["#없이 15개"]}"""


def _seo_ai(c, job, caller=None):
    from . import agent as ag
    s = ag.settings(c)
    prov = s.get('provider')
    if prov not in FREE_AI or not ag._key(prov):
        return None, ''
    try:
        out = (caller or ag.CALLERS[prov])(ag._key(prov), s.get(prov + '_model'), SEO_SYSTEM,
                                          [{'role': 'user', 'content': f"주제: {job['topic']}\n채널: {job.get('brand', '')}\n장면표:\n{plan_text(job['scenes'])[:6000]}"}], [])
        t = re.sub(r'<think>.*?</think>', '', str(out.get('text') or ''), flags=re.S)
        m = re.search(r'\{.*\}', t, re.S)
        d = json.loads(m.group(0)) if m else None
    except Exception:  # noqa: BLE001
        return None, ''
    if not isinstance(d, dict):
        return None, ''
    allowed = set(re.findall(r'\d+', job['topic'] + ' '.join(c for s in job['scenes'] for c in s['caps'])))

    def ok(x):     # 장면표에 없는 숫자가 들어간 문장은 버림
        return isinstance(x, str) and x.strip() and set(re.findall(r'\d+', x)) <= allowed and not re.search(r'1위|최고|최저가|무조건', x)
    clean = {
        'youtube_titles': [x.strip()[:60] for x in d.get('youtube_titles', []) if ok(x)][:3],
        'youtube_desc': d.get('youtube_desc') if ok(d.get('youtube_desc')) else '',
        'instagram': d.get('instagram') if ok(d.get('instagram')) else '',
        'tiktok': (d.get('tiktok') or '')[:150] if ok(d.get('tiktok')) else '',
        'longtail': [re.sub(r'\s+', ' ', x).strip() for x in d.get('longtail', []) if ok(x) and 2 <= len(x) <= 30][:15],
        'hashtags': [re.sub(r'[#\s]', '', x) for x in d.get('hashtags', []) if ok(x)][:15],
    }
    return clean, ag.PROVIDERS[prov]['이름']


def naver_volumes(keywords, stats_fn=None):
    """네이버 검색광고 API(공식) 월간 검색수·경쟁정도. 키가 없으면 ({}, 이유)."""
    try:
        import naver_ad as nad
    except ImportError:
        return {}, '네이버 검색광고 도구를 못 찾았어요'
    creds = nad.credentials()
    if not creds:
        return {}, '네이버 검색광고 API 키가 없어요 (설정 → 키 관리에서 넣으면 실제 검색량이 보여요)'
    rows = {}
    try:
        for i in range(0, min(len(keywords), 15), 5):
            for r in (stats_fn or nad.keyword_stats)(keywords[i:i + 5], creds):
                rows[r['키워드']] = r
    except Exception as e:  # noqa: BLE001
        return rows, f'네이버 검색량 조회 실패: {str(e)[:80]}'
    return rows, '네이버 검색광고 API (네이버 검색 기준 · 유튜브·인스타 검색량은 아님)'


def niche(rows, lo=100, hi=20000):
    """틈새: 검색이 너무 적지도 많지도 않고 경쟁이 낮거나 중간인 키워드 (기준은 가정값)."""
    out = [r for r in rows.values() if lo <= r['월 검색수 합계'] <= hi and r['경쟁정도'] in ('낮음', '중간')]
    return sorted(out, key=lambda r: ({'낮음': 0, '중간': 1}.get(r['경쟁정도'], 2), -r['월 검색수 합계']))[:15]


def seo(c, job, nimg=0, caller=None, stats_fn=None):
    """업로드 글 묶음. 반환 dict (화면·txt 공통)."""
    core = core_words(job)
    main = core[0]
    brand = job.get('brand', '')
    lt = longtail(job)
    ai, ai_name = _seo_ai(c, job, caller) if c is not None else (None, '')
    if ai and ai['longtail']:
        lt = list(dict.fromkeys(ai['longtail'] + lt))[:30]
    hooks = [s['caps'][0] for s in job.get('scenes', [])[:3] if s['caps']]
    ch = chapters(job, nimg)
    topic = job['topic'].strip()
    titles = (ai or {}).get('youtube_titles') or [
        (topic if main in topic else f'{main} {topic}')[:55],
        f"{main} 싸게 사는 법 | {hooks[0] if hooks else topic}"[:55],
        f"{main} 오른 이유, 알고 사세요" + (f' | {brand}' if brand else '')]
    allcaps = [c for s in job.get('scenes', []) for c in s['caps']]
    tips = [c for c in allcaps if re.search(r'^(하나|둘|셋|넷|다섯|여섯)[,.\s]', c)][:6]
    desc = (ai or {}).get('youtube_desc') or '\n'.join(
        [hooks[0] if hooks else job['topic'], f"{job['topic']} — 이유부터 알뜰하게 사는 법까지 정리했어요."] + [f'✔ {t}' for t in tips])
    base_tags = [main] + [k for k in lt[1:14]] + ((ai or {}).get('hashtags') or []) + GENERIC_TAGS + ([brand] if brand else [])
    tags = list(dict.fromkeys(re.sub(r'\s+', '', t) for t in base_tags if t))
    vol, vol_src = naver_volumes([re.sub(r'\s+', '', k) for k in lt[:15]], stats_fn)
    yt_desc = desc + ('\n\n📌 목차\n' + '\n'.join(ch) if ch else '') + '\n\n' + ' '.join(_tag(t) for t in tags[:5])
    insta = (ai or {}).get('instagram') or '\n'.join(
        [hooks[0] if hooks else job['topic'], hooks[1] if len(hooks) > 1 else '', f'{main} 살 때 여러분은 뭘 먼저 보세요? 댓글로 알려주세요 👇'])
    tiktok = (ai or {}).get('tiktok') or f"{hooks[0] if hooks else job['topic']} | {main}, 알고 사면 덜 비싸요"
    return {
        'main': main, 'core': core, 'longtail': lt, 'source': ai_name or '규칙 (장면표에서 뽑음)',
        'volumes': vol, 'vol_source': vol_src, 'niche': niche(vol),
        'youtube': {'titles': titles, 'desc': yt_desc, 'tags': ', '.join(tags)[:480], 'chapters': ch},
        'instagram': {'caption': insta.strip(), 'hashtags': ' '.join(_tag(t) for t in tags[:20])},
        'tiktok': {'caption': tiktok[:150], 'hashtags': ' '.join(_tag(t) for t in ([main] + lt[1:4] + ['꿀팁', '정보'])[:6])},
    }


def seo_text(job, s):
    L = [f"■ {job['topic']} — 업로드 글 (글: {s['source']})", '', '[유튜브 제목 후보]'] + [f'- {t}' for t in s['youtube']['titles']]
    L += ['', '[유튜브 설명]', s['youtube']['desc'], '', '[유튜브 태그]', s['youtube']['tags'],
          '', '[인스타그램 캡션]', s['instagram']['caption'], '', s['instagram']['hashtags'],
          '', '[틱톡 캡션]', s['tiktok']['caption'] + ' ' + s['tiktok']['hashtags'],
          '', '[롱테일 키워드 후보]'] + [f"- {k}" + (f"  (네이버 월 {s['volumes'][k.replace(' ', '')]['월 검색수 합계']:,} · 경쟁 {s['volumes'][k.replace(' ', '')]['경쟁정도']})" if k.replace(' ', '') in s['volumes'] else '  (검색량 미확인)') for k in s['longtail']]
    if s['niche']:
        L += ['', '[틈새 키워드 (네이버 검색 100~2만 · 경쟁 낮음/중간 — 기준은 가정값)]'] + [f"- {r['키워드']}  월 {r['월 검색수 합계']:,} · 경쟁 {r['경쟁정도']}" for r in s['niche']]
    L += ['', f"검색량 출처: {s['vol_source']}", '※ 업로드는 직접 해 주세요 (자동 업로드 기능 없음).']
    return '\n'.join(L)


# ─────────────────────────────── 🔎 참고 영상 찾기 (검색 주소만 · 내려받기 없음)
# 샤오홍수·더우인 등은 '보고 아이디어만' 얻는 용도. 남의 영상을 내려받거나 다시 올리지 않아요.
ZH = {'딸기': '草莓', '사과': '苹果', '배': '梨', '귤': '橘子', '감귤': '柑橘', '한라봉': '丑橘', '오렌지': '橙子', '포도': '葡萄', '샤인머스캣': '阳光玫瑰',
      '바나나': '香蕉', '수박': '西瓜', '참외': '香瓜', '복숭아': '桃子', '망고': '芒果', '키위': '猕猴桃', '체리': '车厘子', '블루베리': '蓝莓',
      '레몬': '柠檬', '감': '柿子', '곶감': '柿饼', '밤': '栗子', '석류': '石榴', '자몽': '西柚', '파인애플': '菠萝', '멜론': '哈密瓜', '두리안': '榴莲', '용과': '火龙果', '아보카도': '牛油果', '과일': '水果',
      '채소': '蔬菜', '토마토': '番茄', '고구마': '红薯', '감자': '土豆', '요가복': '瑜伽服', '레깅스': '瑜伽裤', '강아지': '狗狗', '고양이': '猫咪',
      '반려동물': '宠物', '텀블러': '保温杯', '주방': '厨房', '가격': '价格', '금값': '天价', '비싼': '贵', '마트': '超市', '시장': '菜市场', '농장': '农场',
      '겨울': '冬天', '할인': '打折', '보관': '保存', '고르는': '挑选', '꿀팁': '小技巧'}
ZH_MOD = {'가격', '금값', '비싼', '마트', '시장', '농장', '겨울', '할인', '보관', '고르는', '꿀팁', '과일'}
SITES = [('샤오홍수', 'https://www.xiaohongshu.com/search_result?keyword={q}', 'zh'),
         ('더우인', 'https://www.douyin.com/search/{q}', 'zh'),
         ('빌리빌리', 'https://search.bilibili.com/all?keyword={q}', 'zh'),
         ('유튜브', 'https://www.youtube.com/results?search_query={q}', 'ko'),
         ('틱톡', 'https://www.tiktok.com/search?q={q}', 'ko'),
         ('인스타그램', 'https://www.instagram.com/explore/tags/{q}/', 'tag')]


def zh_word(word, translate=None):
    """한국어 낱말 → 중국어 (내장 사전 → 없으면 무료 AI 번역 함수가 있을 때만)."""
    w = str(word or '').strip()
    if w in ZH:
        return ZH[w]
    for k, v in ZH.items():                       # '못난이딸기'처럼 붙은 말
        if len(k) >= 2 and k in w:
            return v
    if translate:
        try:
            t = re.sub(r'[^\u4e00-\u9fff]', '', str(translate(w) or ''))[:8]
            return t or None
        except Exception:  # noqa: BLE001
            return None
    return None


def reference_links(topic, translate=None):
    """주제 → 사이트별 검색 주소. 반환 {'main', 'zh', 'sites': [{'site', 'kw', 'url'}], 'note'}."""
    from urllib.parse import quote
    words = _words(topic) or [str(topic or '').strip()[:10]]
    main = next((w for w in words if w in ZH and w not in ZH_MOD), None) or next((w for w in words if w not in ZH_MOD), words[0])
    zh = zh_word(main, translate)
    mods = [ZH[w] for w in words if w in ('금값', '비싼', '겨울')]
    ko_q = [f'{main} 웃긴 영상', ' '.join(words[:3]), f'{main} 쇼츠']
    zh_q = ([f'{mods[0]}{zh}'] if mods else []) + [f'{zh}搞笑', f'{zh}挑选技巧', f'{zh}价格'] if zh else []
    out = []
    for site, url, lang in SITES:
        qs = zh_q if lang == 'zh' else ([re.sub(r'\s+', '', main), re.sub(r'\s+', '', main) + '꿀팁'] if lang == 'tag' else ko_q)
        for q in list(dict.fromkeys(q for q in qs if q.strip()))[:3]:
            out.append({'site': site, 'kw': q, 'url': url.format(q=quote(q))})
    note = '검색 화면만 열어요. 아이디어(구성·말투·장면)만 참고하고, 남의 영상은 내려받거나 다시 올리지 마세요.'
    if not zh:
        note += f" ('{main}'의 중국어를 몰라서 중국 사이트는 뺐어요 — 무료 AI를 켜면 번역해요)"
    return {'main': main, 'zh': zh, 'sites': out, 'note': note}


def ai_translator(c):
    """무료 AI(Ollama·Gemini 키)가 있으면 한→중 번역 함수, 없으면 None."""
    from . import agent as ag
    s = ag.settings(c)
    prov = s.get('provider')
    if prov not in FREE_AI or not ag._key(prov):
        return None
    key, model = ag._key(prov), s.get(prov + '_model')
    return lambda w: (ag.CALLERS[prov](key, model, '한국어 낱말을 중국 SNS 검색어(简体)로만 답해. 설명 없이 낱말만.',
                                       [{'role': 'user', 'content': w}], []) or {}).get('text')
