"""📦 콘텐츠 등록 관리실 — 외부 사이트에서 만든 상세페이지(JPG·PNG·HTML)와 상품영상(MP4)을 가져와 상품에 연결하고 쿠팡에 등록.
- 파일은 내 맥에 저장: media/content/<파일ID>_<원래이름>
- 자동 매칭: 파일 이름에 상품코드(SKU, 예: Y-001)가 있으면 연결. 없거나 애매하면 '확인 대기'
- 쿠팡 등록: 상세페이지는 쿠팡이 내려받을 수 있는 '공개 주소'가 있어야 함 (내 맥 파일은 쿠팡이 못 가져감)
  · HTML 상세: 안의 사진이 http(s) 주소면 그대로 등록 가능
  · JPG/PNG 상세: [공개 이미지 주소] 설정(내가 올려 둔 곳의 주소 앞부분)이 있어야 등록 — 없으면 '수정 필요'로 알려 줌
- 상품영상: 쿠팡 Open API의 영상 등록 방식을 확인하지 못해 업로드하지 않음 (보관·미리보기·썸네일만)"""
import json
import re
import subprocess
import uuid
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS content_files (
  id TEXT PRIMARY KEY, product_id INTEGER, kind TEXT, filename TEXT, stored TEXT, size INTEGER,
  width INTEGER, height INTEGER, duration REAL, thumb TEXT, sort INTEGER DEFAULT 0,
  match_state TEXT, match_reason TEXT, suggest_id INTEGER, created_at TEXT
);
"""
DETAIL_EXT = {'.jpg': 'image', '.jpeg': 'image', '.png': 'image', '.html': 'html', '.htm': 'html'}
VIDEO_EXT = {'.mp4'}
MAX_SIZE = {'image': 20 * 1024 * 1024, 'html': 5 * 1024 * 1024, 'video': 500 * 1024 * 1024}
VIDEO_UPLOAD_SUPPORTED = False   # 쿠팡 Open API 상품영상 등록 방식 미확인 → 올리지 않음
SITES = [('Canva', 'https://www.canva.com/', '상세페이지·썸네일 템플릿'), ('미리캔버스', 'https://www.miricanvas.com/', '한국어 상세페이지 템플릿'),
         ('CapCut', 'https://www.capcut.com/', '상품 사진+자막+움직임 영상'), ('Clipchamp', 'https://clipchamp.com/', '무료 1080p 영상 편집'),
         ('VEED', 'https://www.veed.io/', '영상·자막 편집'), ('Kapwing', 'https://www.kapwing.com/', '짧은 온라인 영상'),
         ('Descript', 'https://www.descript.com/', '대본·음성 기반 영상')]


def now():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def init(c):
    c.executescript(SCHEMA)
    have = {r[1] for r in c.execute('PRAGMA table_info(products)')}
    for k, t in {'approved': "TEXT DEFAULT ''", 'stock': 'INTEGER DEFAULT 0', 'public_detail': "TEXT DEFAULT ''"}.items():
        if k not in have:
            c.execute(f'ALTER TABLE products ADD COLUMN {k} {t}')
    c.commit()


def files(c, product_id=None, state=None, kind=None):
    q, a = 'SELECT * FROM content_files WHERE 1=1', []
    for col, v in (('product_id', product_id), ('match_state', state), ('kind', kind)):
        if v is not None:
            q += f' AND {col}=?'
            a.append(v)
    return [dict(r) for r in c.execute(q + ' ORDER BY product_id, kind, sort, filename', a).fetchall()]


# ------------------------------------------------------------------ 파일 정보
def image_info(path):
    from PIL import Image
    with Image.open(path) as im:
        im.verify()
    with Image.open(path) as im:
        return im.size


def video_info(ffmpeg, path):
    """(가로, 세로, 초). 영상이 아니면 ValueError."""
    r = subprocess.run([ffmpeg, '-hide_banner', '-i', str(path)], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
    m = re.search(r'Video:.*?(\d{2,5})x(\d{2,5})', r.stderr or '')
    t = re.search(r'Duration: (\d+):(\d+):([\d.]+)', r.stderr or '')
    if not m or not t:
        raise ValueError('MP4 영상으로 읽히지 않아요')
    return int(m.group(1)), int(m.group(2)), round(int(t.group(1)) * 3600 + int(t.group(2)) * 60 + float(t.group(3)), 2)


def make_thumb(ffmpeg, path, out, secs):
    at = min(1.0, max(0.0, (secs or 0) / 3))
    subprocess.run([ffmpeg, '-y', '-loglevel', 'error', '-ss', f'{at:.2f}', '-i', str(path), '-frames:v', '1', '-vf', 'scale=480:-2', str(out)],
                   capture_output=True, timeout=60)
    return out if Path(out).exists() else None


# ------------------------------------------------------------------ 자동 매칭
def _norm(s):
    return re.sub(r'[^0-9a-z가-힣]+', ' ', str(s or '').lower()).strip()


def match(filename, products):
    """파일 이름 → (상태, 상품 id 또는 None, 이유). SKU가 정확히 하나 들어 있으면 연결, 아니면 확인 대기."""
    stem = Path(filename).stem
    hits = [p for p in products if p.get('sku') and re.search(r'(?<![0-9a-z])' + re.escape(p['sku'].lower()) + r'(?![0-9])', stem.lower())]
    if len(hits) == 1:
        return '연결됨', hits[0]['id'], f"파일 이름의 상품코드 {hits[0]['sku']}"
    if len(hits) > 1:
        return '확인 대기', None, '상품코드가 여러 개 들어 있음: ' + ', '.join(p['sku'] for p in hits)
    words = set(_norm(stem).split())
    best, score = None, 0
    for p in products:
        pw = set(_norm(f"{p.get('keyword', '')} {p.get('coupang_name', '')}").split())
        s = len(words & pw)
        if s > score:
            best, score = p, s
    if best and score >= 2:
        return '확인 대기', best['id'], f"이름이 비슷함 → {best['sku']} {best.get('keyword', '')}? (확인해 주세요)"
    return '확인 대기', None, '상품코드를 찾지 못했어요 (파일 이름에 Y-001 같은 상품코드를 넣으면 자동 연결)'


def save_upload(c, media, filename, data, products, ffmpeg=None, kind_hint=None):
    """업로드 파일 1개 저장 + 정보 확인 + 자동 매칭. 반환 저장된 행 (오류면 ValueError)."""
    name = Path(filename or 'file').name
    ext = Path(name).suffix.lower()
    if ext in VIDEO_EXT:
        kind, sub = 'video', 'video'
    elif ext in DETAIL_EXT:
        kind, sub = 'detail', DETAIL_EXT[ext]
    else:
        raise ValueError(f'{name}: 지원하지 않는 파일 (JPG·PNG·HTML·MP4만)')
    if kind_hint and kind_hint != kind:
        raise ValueError(f"{name}: {'상세페이지' if kind_hint == 'detail' else '상품영상'} 칸에는 {'JPG·PNG·HTML' if kind_hint == 'detail' else 'MP4'}만 올려 주세요")
    if len(data) > MAX_SIZE[sub]:
        raise ValueError(f'{name}: 파일이 너무 커요 ({len(data) / 1048576:.1f}MB)')
    if not data:
        raise ValueError(f'{name}: 빈 파일')
    fid = uuid.uuid4().hex[:10]
    folder = Path(media) / 'content'
    folder.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[^\w.\-가-힣]+', '_', name)[-80:]
    stored = folder / f'{fid}_{safe}'
    stored.write_bytes(data)
    row = {'id': fid, 'kind': kind if sub != 'html' else 'html', 'filename': name, 'stored': f'content/{stored.name}', 'size': len(data),
           'width': None, 'height': None, 'duration': None, 'thumb': None, 'created_at': now()}
    try:
        if sub == 'image':
            row['width'], row['height'] = image_info(stored)
        elif sub == 'html':
            data.decode('utf-8')
        else:
            if not ffmpeg:
                raise ValueError('FFmpeg이 없어 영상 정보를 읽을 수 없어요')
            row['width'], row['height'], row['duration'] = video_info(ffmpeg, stored)
            t = make_thumb(ffmpeg, stored, folder / f'{fid}_thumb.jpg', row['duration'])
            row['thumb'] = f'content/{t.name}' if t else None
    except Exception as e:  # noqa: BLE001 — 깨진 파일은 저장하지 않음
        stored.unlink(missing_ok=True)
        raise ValueError(f'{name}: 파일을 읽을 수 없어요 ({str(e)[:80]})') from None
    state, pid, why = match(name, products)
    m = re.search(r'(?:[_\- ]|^)(\d{1,3})$', Path(name).stem)
    row.update(product_id=pid if state == '연결됨' else None, suggest_id=pid if state != '연결됨' else None, match_state=state, match_reason=why,
               sort=int(m.group(1)) if m else 0)
    keys = list(row)
    c.execute(f"INSERT INTO content_files ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})", [row[k] for k in keys])
    c.commit()
    return row


def connect(c, fid, product_id, replace=False):
    """파일을 상품에 연결 (확인 대기 → 연결됨). replace=True면 그 상품의 같은 종류 기존 파일은 '교체됨'으로 뗌."""
    f = dict(c.execute('SELECT * FROM content_files WHERE id=?', (fid,)).fetchone())
    if replace:
        kinds = ('image', 'html', 'detail') if f['kind'] in ('image', 'html', 'detail') else ('video',)
        c.execute(f"UPDATE content_files SET match_state='교체됨', product_id=NULL, match_reason=? WHERE product_id=? AND kind IN ({','.join('?' * len(kinds))}) AND id<>?",
                  [f'{now()} 새 파일로 교체', product_id, *kinds, fid])
    c.execute("UPDATE content_files SET product_id=?, match_state='연결됨', match_reason=?, suggest_id=NULL WHERE id=?",
              (product_id, f"사장님 확인 ({now()})" if not replace else f'교체 ({now()})', fid))
    c.commit()


def remove(c, media, fid):
    f = c.execute('SELECT * FROM content_files WHERE id=?', (fid,)).fetchone()
    if f:
        for k in ('stored', 'thumb'):
            if f[k]:
                (Path(media) / f[k]).unlink(missing_ok=True)
        c.execute('DELETE FROM content_files WHERE id=?', (fid,))
        c.commit()


def detail_of(c, product_id):
    """상품의 상세페이지: ('html', 파일) 또는 ('images', [파일...]) 또는 (None, [])."""
    fs = [f for f in files(c, product_id=product_id) if f['match_state'] == '연결됨' and f['kind'] in ('detail', 'image', 'html')]
    html = [f for f in fs if f['kind'] == 'html']
    if html:
        return 'html', html[-1]
    imgs = [f for f in fs if f['kind'] in ('detail', 'image')]
    return ('images', imgs) if imgs else (None, [])


def video_of(c, product_id):
    v = [f for f in files(c, product_id=product_id, kind='video') if f['match_state'] == '연결됨']
    return v[-1] if v else None


def mobile_html(c, media_url, product_id):
    """모바일 미리보기용 (화면 폭 375px)."""
    kind, d = detail_of(c, product_id)
    if kind == 'images':
        body = ''.join(f'<img src="{media_url}/{f["stored"]}" style="width:100%;display:block">' for f in d)
    elif kind == 'html':
        body = None
    else:
        body = '<p style="padding:20px;color:#888">상세페이지가 아직 없어요.</p>'
    return kind, body


def public_detail_html(c, media, product_id, public_base):
    """쿠팡에 보낼 상세 HTML. 반환 (html 또는 None, 문제 설명)."""
    kind, d = detail_of(c, product_id)
    if not kind:
        return None, '상세페이지 파일이 연결되지 않았어요'
    if kind == 'html':
        html = (Path(media) / d['stored']).read_text(encoding='utf-8', errors='ignore')
        srcs = re.findall(r'<img[^>]+src=["\']([^"\']+)', html, re.I)
        local = [s for s in srcs if not re.match(r'^https?://', s)]
        if local:
            return None, f'HTML 안의 사진 {len(local)}장이 공개 주소(http)가 아니에요 → 쿠팡이 못 가져가요'
        if not srcs and len(re.sub(r'<[^>]+>', '', html).strip()) < 20:
            return None, 'HTML 상세페이지가 비어 있어요'
        return html, ''
    if not public_base:
        return None, 'JPG/PNG 상세는 쿠팡이 내려받을 공개 주소가 필요해요 → [공개 이미지 주소]를 설정하세요 (내 맥 파일은 쿠팡이 못 가져가요)'
    base = public_base.rstrip('/')
    return ''.join(f'<img src="{base}/{Path(f["stored"]).name}" style="width:100%;display:block">' for f in d), ''


def reg_state(p, issues):
    if p.get('status') == '등록됨':
        return '등록 성공'
    if p.get('status') == '실패':
        return '등록 실패'
    if p.get('status') == '준비완료' and not issues:
        return '테스트 통과'
    if issues:
        return '수정 필요'
    return '등록 대기' if p.get('approved') else '승인 대기'


def check(c, media, p, public_base):
    """쿠팡 등록 전 필수정보 검증 → 문제 목록."""
    issues = []
    for k, lab in (('coupang_name', '상품명'), ('sell_price', '판매가'), ('options', '옵션')):
        if not p.get(k):
            issues.append(f'{lab} 없음')
    if not (p.get('images') or []):
        issues.append('대표 이미지 주소 없음 (상품 정보의 사진 주소)')
    html, why = public_detail_html(c, media, p['id'], public_base)
    if not html:
        issues.append(why)
    return issues, html


def dumps(x):
    return json.dumps(x, ensure_ascii=False)
