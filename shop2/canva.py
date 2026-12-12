"""🎨 캔바 꾸밈 조각 (v107) — 캔바(무료)로 만든 고정 디자인을 상세페이지에 자동으로 끼워 넣기.

캔바에서 상단 배너 · 공통 문구 · 사이즈 재는 법 · 배송/교환 안내 같은 '상품마다 같은 부분'을 PNG/JPG로 받아 올리면,
프로그램이 상품마다 사진·글(상품명·포인트·색상·사이즈표·정보)을 그 사이에 넣어 상세페이지를 만들어요.
캔바 유료 기능(대량 제작 · API)은 쓰지 않아요.
"""
import base64
import io
import re
import time
from pathlib import Path

SLOTS = [
    ('top', '① 맨 위', '브랜드·스토어 배너, 이벤트 띠 (메인 사진 위)'),
    ('mid', '② 포인트 다음', "'이런 분께 추천해요', 공통 장점 소개"),
    ('before_size', '③ 사이즈표 앞', '사이즈 재는 법 · 모델 정보 · 착용 팁'),
    ('bottom', '④ 맨 아래', '배송 · 교환 · 반품 안내, 주의사항'),
]
SLOT_KEYS = [k for k, _, _ in SLOTS]
WIDTH = 860
MAX_BYTES = 15 * 1024 * 1024
MAX_PER_SLOT = 6


def empty():
    return {'sets': {}, 'default': '', 'pick': {}}


def clean_name(s, n=40):
    return re.sub(r'[<>"\']', '', str(s or '')).strip()[:n]


def new_id(sets):
    i = len(sets) + 1
    while f's{i}' in sets:
        i += 1
    return f's{i}'


def save_piece(media, data, filename=''):
    """올린 이미지 → 860px 폭 JPG로 저장. 반환 (파일이름, 높이). 이미지가 아니면 ValueError."""
    from PIL import Image
    if not data or len(data) > MAX_BYTES:
        raise ValueError('파일이 비었거나 15MB를 넘어요')
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception as e:  # noqa: BLE001
        raise ValueError('PNG·JPG 이미지만 올릴 수 있어요') from e
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        bg = Image.new('RGB', im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[-1])
        im = bg
    else:
        im = im.convert('RGB')
    if im.width != WIDTH:
        im = im.resize((WIDTH, max(1, round(im.height * WIDTH / im.width))), Image.LANCZOS)
    media = Path(media)
    media.mkdir(parents=True, exist_ok=True)
    name = f'canva_{int(time.time() * 1000)}_{abs(hash(filename)) % 10000}.jpg'
    im.save(media / name, 'JPEG', quality=88, optimize=True)
    return name, im.height


def data_uri(media, name):
    f = Path(media) / name
    if '/' in name or '..' in name or not f.is_file():
        return ''
    return 'data:image/jpeg;base64,' + base64.b64encode(f.read_bytes()).decode()


def set_for(cfg, pid):
    """상품에 쓸 조각 세트 id ('' = 안 씀)."""
    pick = (cfg.get('pick') or {}).get(str(pid))
    if pick == 'none':
        return ''
    sid = pick or cfg.get('default') or ''
    return sid if sid in (cfg.get('sets') or {}) else ''


def pieces_for(cfg, media, pid):
    """상세페이지에 넣을 {슬롯: [data URI…]} (조각 없으면 {})."""
    sid = set_for(cfg, pid)
    if not sid:
        return {}
    slots = (cfg['sets'][sid].get('slots') or {})
    out = {}
    for k in SLOT_KEYS:
        uris = [u for u in (data_uri(media, x['file']) for x in slots.get(k, [])) if u]
        if uris:
            out[k] = uris
    return out


def count(s):
    return sum(len(v) for v in (s.get('slots') or {}).values())
