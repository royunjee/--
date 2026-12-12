"""공급처(1688·차이나꾹) 상세페이지 가져오기 → 가공. 무료 · 내 맥에서 처리.
사용법: 1688/차이나꾹 상품 화면에서 상세 사진 주소들을 복사하거나, 상세 영역 HTML(오른쪽 클릭 → 검사 → 복사)을 통째로 붙여 넣기.
- 사진 주소만 골라냄 (작은 썸네일 접미사 제거 → 원본 크기)
- 내려받아 크기 확인 · 깨진 것·아이콘·중복 자동 제외 · 글자가 많아 보이는 사진은 '추정' 표시 (빼기 권장)
- 고른 사진을 우리 상세페이지 디자인의 '상세 사진' 자리에 넣음 (메인·포인트·색상·사이즈표·정보는 한국어로)
- 다른 한국 판매자(쿠팡·스마트스토어) 상세페이지는 저작권 문제로 받지 않음"""
import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

BLOCKED_HOSTS = re.compile(r'(^|\.)(coupang\.com|coupangcdn\.com|smartstore\.naver\.com|shop-phinf\.pstatic\.net|shopping\.naver\.com|'
                           r'11st\.co\.kr|gmarket\.co\.kr|auction\.co\.kr|ssg\.com|lotteon\.com)$', re.I)
IMG_EXT = re.compile(r'\.(jpe?g|png|webp|gif)(\?|$)', re.I)
MIN_W, MIN_H = 400, 200


def normalize(u):
    u = u.strip().strip('"\'').replace('&amp;', '&')
    if u.startswith('//'):
        u = 'https:' + u
    # 1688/알리 썸네일 접미사 → 원본: xxx.jpg_400x400.jpg / xxx.jpg_.webp / xxx.400x400.jpg
    u = re.sub(r'(\.(?:jpe?g|png|webp))_(?:\d+x\d+(?:q\d+)?)?\.(?:jpe?g|png|webp)$', r'\1', u, flags=re.I)
    u = re.sub(r'(\.(?:jpe?g|png))_\.webp$', r'\1', u, flags=re.I)
    u = re.sub(r'\.\d{2,4}x\d{2,4}(\.(?:jpe?g|png|webp))$', r'\1', u, flags=re.I)
    return u


def extract_urls(text):
    """붙여 넣은 글(주소 여러 줄 또는 HTML)에서 사진 주소만. 반환 (주소 목록, 막은 주소 목록)."""
    raw = re.findall(r'(?:https?:)?//[^\s"\'<>()]+', text or '')
    out, blocked = [], []
    for r in raw:
        u = normalize(r)
        if not (IMG_EXT.search(u) or 'alicdn.com' in u or 'cbu01' in u):
            continue
        host = urlparse(u).hostname or ''
        if BLOCKED_HOSTS.search(host):
            if u not in blocked:
                blocked.append(u)
            continue
        if u not in out:
            out.append(u)
    return out[:60], blocked


def ahash(img):
    g = img.convert('L').resize((8, 8))
    px = list(g.getdata())
    avg = sum(px) / 64
    return ''.join('1' if p > avg else '0' for p in px)


def text_score(img):
    """글자가 많은 사진 추정 (0~1). 가로로 촘촘한 명암 변화가 많은 줄의 비율. OCR 아님 — '추정'으로만 씀."""
    from PIL import ImageFilter
    g = img.convert('L')
    w = 300
    g = g.resize((w, max(1, int(g.height * w / g.width))))
    e = g.filter(ImageFilter.FIND_EDGES)
    px = e.load()
    rows = 0
    for y in range(e.height):
        sharp = sum(1 for x in range(0, w, 2) if px[x, y] > 90)
        if sharp > w * 0.06:
            rows += 1
    return round(rows / max(1, e.height), 3)


def analyze(urls, loader, workers=6):
    """사진마다 내려받아 확인. 반환 [{'url','w','h','keep','why','text'}]"""
    def one(u):
        try:
            im = loader(u)
            return u, im, ''
        except Exception as e:  # noqa: BLE001
            return u, None, type(e).__name__
    with ThreadPoolExecutor(workers) as ex:
        got = list(ex.map(one, urls))
    seen, out = {}, []
    for u, im, err in got:
        if im is None:
            out.append({'url': u, 'w': 0, 'h': 0, 'keep': False, 'why': f'열리지 않음 ({err})', 'text': None})
            continue
        w, h = im.size
        rec = {'url': u, 'w': w, 'h': h, 'keep': True, 'why': '', 'text': None}
        hsh = ahash(im)
        if w < MIN_W or h < MIN_H:
            rec.update(keep=False, why=f'작은 사진·아이콘 ({w}×{h})')
        elif hsh in seen:
            rec.update(keep=False, why=f'중복 ({seen[hsh] + 1}번째와 같음)')
        else:
            seen[hsh] = len(out)
            t = text_score(im)
            rec['text'] = t
            if t >= 0.35:
                rec.update(keep=False, why=f'글자가 많아 보임 (추정 {int(t * 100)}%) — 중국어 설명 이미지일 수 있어 빼 둠')
        out.append(rec)
    return out


def apply(p, analyzed):
    """고른 사진 반영 → {'images': 쿠팡 등록용(메인+최대 9장), 'detail_imgs': 상세페이지 '상세 사진' 자리(최대 30장)}.
    메인 사진은 사장님이 넣은 첫 사진 그대로 → 없으면 고른 첫 장."""
    keep = [a['url'] for a in analyzed if a.get('keep')]
    cur = list(p.get('images') or [])
    main = cur[0] if cur else (keep[0] if keep else None)
    detail_imgs = [u for u in keep if u != main][:30]
    images = ([main] if main else []) + [u for u in (cur[1:] + detail_imgs) if u != main]
    return {'images': list(dict.fromkeys(images))[:10], 'detail_imgs': detail_imgs}


def key(u):
    return hashlib.md5(u.encode()).hexdigest()[:10]
