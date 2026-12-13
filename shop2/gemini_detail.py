"""✨ Gemini 상세페이지 제작 엔진 (v119)

사진 + 상품 정보 → Gemini가 분석(구매 타깃·판매 포인트) → 상세 기획(섹션) → 원본을 지킨 실사 연출 이미지 →
HTML/CSS 상세(휴대폰 자동 맞춤) → 쿠팡·네이버 규격 이미지 파일.

- 모델 이름은 고정하지 않아요: Google API 의 모델 목록에서 고르고 저장해요 (list_models).
- 유료 호출(분석·이미지·채팅 수정)은 화면에서 [승인]을 눌러야만 실행돼요 (approve=True 없으면 예상 횟수만 돌려줌).
- 문구는 쿠팡 금지 표현을 자동으로 빼고(clean_text), 사진에 없는 효능·스펙은 만들지 않게 지시해요.
- 생성 이미지는 원본과 색이 많이 달라졌는지 자동 비교해서 알려 줘요 (참고용).
"""
import base64
import html as _h
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import date
from pathlib import Path

import requests

API = 'https://generativelanguage.googleapis.com/v1beta'

# 쿠팡: 사장님이 보내 준 WING 화면 기준. 네이버: 널리 쓰는 권장값 (공식 확인 필요)
SPECS = {
    'coupang': {'name': '쿠팡', 'width': 780, 'max_h': 5000, 'max_mb': 10, 'note': '쿠팡 WING 상세 이미지: 가로 780px · 세로 5,000px 이하 · 10MB 이하 · JPG/PNG (사장님 캡처 기준)'},
    'naver': {'name': '네이버 스마트스토어', 'width': 860, 'max_h': 3000, 'max_mb': 20, 'note': '네이버: 가로 860px 권장 · 한 장 3,000px로 나눔 (일반 권장값 — 스마트스토어 센터에서 최신 기준 확인 필요)'},
}
ASPECTS = {'hero': '4:5', 'point': '1:1', 'detail': '1:1', 'usage': '4:3', 'lifestyle': '4:5'}
DEFAULT_SETTINGS = {'text_model': '', 'image_model': '', 'daily_max': 60}
PRESERVE = ('[원본 보존 규칙 — 반드시 지켜]\n'
            '첨부한 상품 사진의 상품은 실제로 판매하는 물건이다. 상품의 형태·구조·실루엣·봉제선·재질 느낌·색상·패턴·로고·글자·부품·구성품 개수를 '
            '절대로 바꾸거나 새로 만들지 마라. 바꿔도 되는 것은 배경·조명·카메라 구도·소품·모델(사람)뿐이다. '
            '상품에 없는 글자·로고·워터마크를 넣지 마라. 사진처럼 사실적인 고급 쇼핑몰 촬영 스타일로 만들어라.\n')
PLAN_PROMPT = """너는 한국 온라인 쇼핑몰(쿠팡·네이버 스마트스토어) 상세페이지 기획자야. 첨부한 상품 사진과 사장님 메모를 보고 JSON 하나만 출력해. 한국어.
규칙: 사진에 실제로 보이는 것과 메모에 적힌 것만 써. 효능·치료·인증·KC·특허·최고·1위·최저가·할인·사진/메모에 없는 숫자 스펙·다른 브랜드 이름은 쓰지 마.
사진으로 확인할 수 없는 것(소재 혼용률, 방수, 비침 등)은 cautions 에 '확인 필요'로만 적어.
sections 는 6~9개. 순서: hero(메인) → point(판매 포인트 2~4개) → detail(디테일) → usage(사용 장면) → spec(정보표, 이미지 없음) → notice(안내, 이미지 없음).
이미지가 필요한 섹션의 image.mode: "original"(원본 사진 그대로) 또는 "generate"(원본 상품을 유지한 연출 사진을 새로 만듦).
image.prompt 는 연출 사진 지시(영어 또는 한국어, 배경·조명·구도·모델만 묘사, 상품 자체는 바꾸지 말 것). image.ref 는 참고할 원본 사진 번호(0부터).
형식:
{"analysis":{"keyword":"대표 키워드","target":"구매 타깃","selling_points":["핵심 판매 포인트 3~5개"],"tone":"디자인 톤(예: 깨끗한 화이트 프리미엄)",
  "colors":["사진에 보이는 상품 색"],"product_name":"상품명 50자 이내","cautions":["확인 필요"]},
 "design":{"accent":"#hex 강조색","bg":"#hex 배경색","text":"#hex 글자색"},
 "sections":[{"type":"hero|point|detail|usage|spec|notice","title":"제목 18자 이내","body":"설명 60자 이내",
   "rows":[["항목","값"]],"image":{"mode":"original|generate","ref":0,"prompt":"연출 지시"}}]}"""
CHAT_PROMPT = """너는 상세페이지 수정 도우미야. 아래 현재 상세 기획(JSON)과 사장님 요청을 보고, 바뀐 결과를 JSON 하나로만 답해. 한국어.
같은 규칙: 사진·메모에 없는 효능·스펙·과장 표현 금지. 상품 자체의 디자인은 바꾸지 않음.
형식: {"reply":"사장님께 한두 문장 설명","design":{...바꿀 때만},"sections":[...전체 섹션 목록(바꾼 것 포함, 순서대로)],"regen":[다시 만들 이미지 섹션 번호(0부터)]}
이미지만 다시 만들어야 하면 해당 섹션 image.prompt 를 고치고 regen 에 번호를 넣어."""

_LOCK = threading.Lock()
JOBS = {}   # pid → {'state','done','total','msg'}


def base_dir():
    d = Path(os.environ.get('SHOP2_GDETAIL_DIR') or (Path(os.environ.get('SHOP2_MEDIA') or (Path(__file__).resolve().parent.parent / 'media')) / 'gdetail'))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _pdir(pid):
    if not re.fullmatch(r'[0-9a-f]{12}', str(pid or '')):
        raise ValueError('잘못된 작업 번호')
    return base_dir() / pid


# ─────────────────────────────────────────── 설정 · 모델 목록 (이름 고정 안 함)
def get_settings(c):
    from . import db
    return dict(DEFAULT_SETTINGS, **(db.get_setting(c, 'gdetail', {}) or {}))


def save_settings(c, upd):
    from . import db
    s = get_settings(c)
    for k in ('text_model', 'image_model'):
        if k in upd:
            v = str(upd[k] or '').strip().removeprefix('models/')
            if v and not re.fullmatch(r'[A-Za-z0-9._-]{3,80}', v):
                raise ValueError('모델 이름 형식이 이상해요')
            s[k] = v
    if 'daily_max' in upd:
        s['daily_max'] = max(1, min(500, int(upd['daily_max'] or 60)))
    db.set_setting(c, 'gdetail', s)
    return s


def _ver(name):
    """모델 이름에서 버전 숫자 → 정렬용 (gemini-3.1-pro → (3,1))."""
    m = re.search(r'gemini-(\d+)(?:\.(\d+))?', name)
    return (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)


def list_models(key, get=None):
    """Google 에 지금 쓸 수 있는 모델을 물어봐요 (토큰 안 씀). 반환 {'text': [...], 'image': [...]}"""
    get = get or requests.get
    out, token = [], ''
    for _ in range(5):
        r = get(f'{API}/models', params={'pageSize': 200, **({'pageToken': token} if token else {})}, headers={'x-goog-api-key': key}, timeout=30)
        if r.status_code >= 400:
            raise RuntimeError(f'Gemini 모델 목록 오류 {r.status_code}: {r.text[:200]}')
        j = r.json()
        out += j.get('models') or []
        token = j.get('nextPageToken') or ''
        if not token:
            break
    text, image = [], []
    for m in out:
        name = str(m.get('name', '')).removeprefix('models/')
        meth = m.get('supportedGenerationMethods') or []
        if 'generateContent' not in meth or not name.startswith('gemini'):
            continue
        low = name.lower()
        if any(x in low for x in ('embedding', 'tts', 'audio', 'live', 'aqa')):
            continue
        row = {'name': name, 'label': m.get('displayName') or name}
        (image if 'image' in low else text).append(row)
    key_fn = lambda r: (_ver(r['name']), 'pro' in r['name'], 'preview' not in r['name'] and 'exp' not in r['name'])  # noqa: E731
    text.sort(key=key_fn, reverse=True)
    image.sort(key=key_fn, reverse=True)
    return {'text': text, 'image': image}


def pick_defaults(models):
    """최신 버전 우선. 정식(미리보기 아님)을 조금 더 선호."""
    def best(rows):
        stable = [r for r in rows if 'preview' not in r['name'] and 'exp' not in r['name']]
        return (stable or rows or [{'name': ''}])[0]['name']
    return {'text_model': best(models.get('text') or []), 'image_model': best(models.get('image') or [])}


# ─────────────────────────────────────────── 사용량 (비용 보호)
def usage_today(c):
    from . import db
    u = db.get_setting(c, 'gdetail_usage', {}) or {}
    return int(u.get(date.today().isoformat(), 0))


def add_usage(c, n=1):
    from . import db
    u = db.get_setting(c, 'gdetail_usage', {}) or {}
    k = date.today().isoformat()
    u = {k: int(u.get(k, 0)) + n}
    db.set_setting(c, 'gdetail_usage', u)


def _check_budget(c, need):
    s = get_settings(c)
    if usage_today(c) + need > int(s['daily_max']):
        raise RuntimeError(f"오늘 Gemini 호출 상한({s['daily_max']}번)을 넘어요 (비용 보호). 설정에서 바꿀 수 있어요.")


# ─────────────────────────────────────────── Gemini 호출
def _b64(path, side=1280):
    from PIL import Image
    im = Image.open(path).convert('RGB')
    im.thumbnail((side, side))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=88)
    return base64.b64encode(buf.getvalue()).decode()


def _call(key, model, parts, gen=None, post=None, timeout=240):
    post = post or requests.post
    body = {'contents': [{'role': 'user', 'parts': parts}]}
    if gen:
        body['generationConfig'] = gen
    r = post(f'{API}/models/{model}:generateContent', json=body, headers={'x-goog-api-key': key}, timeout=timeout)
    if r.status_code >= 400:
        raise RuntimeError(f'Gemini 오류 {r.status_code}: {r.text[:300]}')
    cands = r.json().get('candidates') or []
    if not cands:
        raise RuntimeError('Gemini가 답을 주지 않았어요 (안전 필터에 걸렸을 수 있어요)')
    return [p for p in ((cands[0].get('content') or {}).get('parts') or []) if not p.get('thought')]


def _json_of(parts):
    txt = ''.join(p.get('text', '') for p in parts)
    m = re.search(r'\{[\s\S]*\}', txt)
    if not m:
        raise RuntimeError('Gemini 답에서 JSON을 찾지 못했어요')
    return json.loads(m.group(0))


def gen_image(key, model, ref_paths, prompt, aspect='1:1', post=None, preserve=None):
    """원본 사진(들) + 지시 → 새 이미지 bytes. 원본 보존 규칙을 항상 앞에 붙여요."""
    parts = [{'text': (PRESERVE if preserve is None else preserve) + '\n[연출 지시]\n' + str(prompt or '깨끗한 스튜디오 배경의 상품 사진')[:1500]}]
    parts += [{'inlineData': {'mimeType': 'image/jpeg', 'data': _b64(p)}} for p in ref_paths[:3]]
    gen = {'responseModalities': ['TEXT', 'IMAGE'], 'imageConfig': {'aspectRatio': aspect}}
    try:
        out = _call(key, model, parts, gen, post=post)
    except RuntimeError as e:
        if 'imageConfig' in str(e) or 'aspect' in str(e).lower():   # 비율 설정을 모르는 모델
            out = _call(key, model, parts, {'responseModalities': ['TEXT', 'IMAGE']}, post=post)
        else:
            raise
    for p in out:
        d = p.get('inlineData') or p.get('inline_data')
        if d and d.get('data'):
            return base64.b64decode(d['data'])
    raise RuntimeError('이 모델은 이미지를 만들지 않았어요 → 설정에서 이름에 "image"가 들어간 모델을 골라 주세요')


# ─────────────────────────────────────────── 원본 색 비교 (참고용)
def _palette(im):
    """가장자리 색(배경)과 비슷한 곳은 빼고, 상품 쪽 색 분포(12구간 색상 + 명도)."""
    from PIL import Image
    im = im.convert('RGB')
    im.thumbnail((160, 160))
    w, h = im.size
    px = list(im.getdata())
    edge = [im.getpixel((x, 0)) for x in range(w)] + [im.getpixel((x, h - 1)) for x in range(w)]
    br = tuple(sorted(e[i] for e in edge)[len(edge) // 2] for i in range(3))
    keep = [p for p in px if sum(abs(p[i] - br[i]) for i in range(3)) > 60] or px
    hsv = Image.new('RGB', (len(keep), 1))
    hsv.putdata(keep)
    hsv = list(hsv.convert('HSV').getdata())
    hist = [0.0] * 16
    for hh, s, v in hsv:
        if s < 40:
            hist[12 + min(3, v // 64)] += 1   # 무채색은 명도 4구간
        else:
            hist[hh * 12 // 256] += 1
    t = sum(hist) or 1
    return [x / t for x in hist]


def color_match(orig_path, new_bytes):
    """0~100 (높을수록 원본과 색이 비슷). 60 미만이면 '색이 바뀌었을 수 있음'."""
    from PIL import Image
    a = _palette(Image.open(orig_path))
    b = _palette(Image.open(io.BytesIO(new_bytes)))
    return round(100 * sum(min(x, y) for x, y in zip(a, b)))


# ─────────────────────────────────────────── 작업(프로젝트) 저장
def new_project(name, photo_files, memo='', product_id=None):
    """photo_files: [(파일이름, bytes)] 또는 [경로]. 유료 호출 없음."""
    from PIL import Image
    pid = uuid.uuid4().hex[:12]
    d = _pdir(pid)
    (d / 'photos').mkdir(parents=True)
    (d / 'gen').mkdir()
    photos = []
    for i, f in enumerate(photo_files[:8]):
        data = f[1] if isinstance(f, tuple) else Path(f).read_bytes()
        try:
            im = Image.open(io.BytesIO(data)).convert('RGB')
        except Exception:  # noqa: BLE001 — 사진이 아니면 건너뜀
            continue
        im.thumbnail((2000, 2000))
        fn = f'p{i}.jpg'
        im.save(d / 'photos' / fn, quality=92)
        photos.append(fn)
    if not photos:
        shutil.rmtree(d, ignore_errors=True)
        raise ValueError('읽을 수 있는 상품 사진이 없어요')
    proj = {'id': pid, 'name': (name or '새 상세페이지')[:60], 'memo': str(memo or '')[:3000], 'product_id': product_id, 'photos': photos,
            'analysis': {}, 'design': {'accent': '#ff6a00', 'bg': '#ffffff', 'text': '#1f2937'}, 'sections': [], 'chat': [],
            'exports': {}, 'created': time.strftime('%F %T'), 'updated': time.strftime('%F %T')}
    save(proj)
    return proj


def save(proj):
    proj['updated'] = time.strftime('%F %T')
    p = _pdir(proj['id']) / 'project.json'
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(proj, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(p)


def load(pid):
    p = _pdir(pid) / 'project.json'
    if not p.exists():
        raise ValueError('작업을 찾을 수 없어요')
    return json.loads(p.read_text(encoding='utf-8'))


def list_projects():
    out = []
    for p in sorted(base_dir().glob('*/project.json'), key=lambda x: -x.stat().st_mtime)[:100]:
        try:
            j = json.loads(p.read_text(encoding='utf-8'))
            out.append({'id': j['id'], 'name': j['name'], 'updated': j['updated'], 'photo': j['photos'][0] if j['photos'] else '',
                        'sections': len(j['sections']), 'job': JOBS.get(j['id'], {}).get('state', '')})
        except Exception:  # noqa: BLE001
            pass
    return out


def photo_path(proj, i):
    return _pdir(proj['id']) / 'photos' / proj['photos'][max(0, min(int(i or 0), len(proj['photos']) - 1))]


# ─────────────────────────────────────────── 계획 · 정리 (쿠팡 금지 표현 자동 삭제)
def _clean_sections(secs, n_photos):
    from .coupang_std import clean_text as ok
    out = []
    for s in (secs or [])[:12]:
        if not isinstance(s, dict):
            continue
        t = s.get('type') if s.get('type') in ('hero', 'point', 'detail', 'usage', 'spec', 'notice') else 'point'
        row = {'type': t, 'title': ok(s.get('title'))[:24], 'body': ok(s.get('body'))[:140],
               'rows': [[ok(a)[:20], ok(b)[:60]] for a, b in (x for x in (s.get('rows') or []) if isinstance(x, list) and len(x) == 2)][:12]}
        im = s.get('image') if isinstance(s.get('image'), dict) else None
        if im and t not in ('spec', 'notice'):
            row['image'] = {'mode': 'generate' if im.get('mode') == 'generate' else 'original', 'ref': max(0, min(int(im.get('ref') or 0), n_photos - 1)),
                            'prompt': str(im.get('prompt') or '')[:1200], 'file': (s.get('image') or {}).get('file', ''),
                            'match': (s.get('image') or {}).get('match')}
        out.append(row)
    return out


def _hex(v, d):
    return v if isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', v) else d


def estimate(proj, what, sid=None):
    gens = [i for i, s in enumerate(proj['sections']) if (s.get('image') or {}).get('mode') == 'generate']
    if what == 'plan':
        return {'text': 1, 'image': 0}
    later = {'note': '연출 이미지 수는 기획이 끝나야 정해져요 (보통 3~6장 · 최대 9장)'} if not proj['sections'] else {}
    if what == 'images':
        return dict({'text': 0, 'image': len(gens) or 6}, **later)
    if what == 'all':
        return dict({'text': 1, 'image': 6}, **later) if not proj['sections'] else {'text': 1, 'image': len(gens) or 6,
                                                                                     'note': '다시 기획하면 이미지 수가 달라질 수 있어요'}
    if what == 'image':
        return {'text': 0, 'image': 1}
    if what == 'chat':
        return {'text': 1, 'image': 0, 'note': '수정 내용에 따라 이미지 다시 만들기가 이어질 수 있어요 (그때 다시 승인)'}
    return {'text': 0, 'image': 0}


def plan(c, proj, key, model, post=None):
    _check_budget(c, 1)
    parts = [{'text': PLAN_PROMPT + ('\n\n사장님 메모(사실): ' + proj['memo'] if proj['memo'] else '')}]
    parts += [{'inlineData': {'mimeType': 'image/jpeg', 'data': _b64(photo_path(proj, i), 1024)}} for i in range(min(6, len(proj['photos'])))]
    j = _json_of(_call(key, model, parts, {'responseMimeType': 'application/json'}, post=post))
    add_usage(c, 1)
    from .coupang_std import clean_text as ok
    a = j.get('analysis') or {}
    proj['analysis'] = {'keyword': ok(a.get('keyword'))[:30], 'target': ok(a.get('target'))[:80],
                        'selling_points': [ok(x)[:60] for x in (a.get('selling_points') or []) if ok(x)][:5], 'tone': ok(a.get('tone'))[:60],
                        'colors': [ok(x)[:20] for x in (a.get('colors') or []) if ok(x)][:6], 'product_name': ok(a.get('product_name'))[:50],
                        'cautions': [str(x)[:80] for x in (a.get('cautions') or [])][:6]}
    dz = j.get('design') or {}
    proj['design'] = {'accent': _hex(dz.get('accent'), '#ff6a00'), 'bg': _hex(dz.get('bg'), '#ffffff'), 'text': _hex(dz.get('text'), '#1f2937')}
    proj['sections'] = _clean_sections(j.get('sections'), len(proj['photos']))
    if not proj['sections']:
        raise RuntimeError('Gemini가 섹션을 만들지 않았어요. 다시 해 주세요.')
    save(proj)
    return proj


def make_image(c, proj, i, key, model, extra='', post=None):
    s = proj['sections'][int(i)]
    im = s.get('image')
    if not im:
        raise ValueError('이 섹션은 이미지가 없어요')
    _check_budget(c, 1)
    ref = photo_path(proj, im['ref'])
    asp = ASPECTS.get(s['type'], '1:1')
    data = gen_image(key, model, [ref], (im.get('prompt') or '') + (('\n추가 요청: ' + extra[:500]) if extra else ''), asp, post=post)
    add_usage(c, 1)
    from PIL import Image
    fn = f's{i}_{uuid.uuid4().hex[:6]}.jpg'
    Image.open(io.BytesIO(data)).convert('RGB').save(_pdir(proj['id']) / 'gen' / fn, quality=92)
    im.update({'mode': 'generate', 'file': fn, 'match': color_match(ref, data)})
    save(proj)
    return im


def chat_edit(c, proj, key, model, text, post=None):
    _check_budget(c, 1)
    cur = {'analysis': proj['analysis'], 'design': proj['design'], 'sections': proj['sections']}
    parts = [{'text': CHAT_PROMPT + '\n\n[현재 기획]\n' + json.dumps(cur, ensure_ascii=False)[:20000] + '\n\n[사장님 요청]\n' + str(text)[:2000]}]
    j = _json_of(_call(key, model, parts, {'responseMimeType': 'application/json'}, post=post))
    add_usage(c, 1)
    old = proj['sections']
    if j.get('sections'):
        new = _clean_sections(j['sections'], len(proj['photos']))
        for k, s in enumerate(new):   # 이미 만든 이미지는 그대로 이어받기 (다시 만들 것만 regen)
            if s.get('image') and k < len(old) and (old[k].get('image') or {}).get('file') and not s['image'].get('file'):
                s['image']['file'] = old[k]['image']['file']
                s['image']['match'] = old[k]['image'].get('match')
        proj['sections'] = new
    if isinstance(j.get('design'), dict):
        proj['design'] = {k: _hex(j['design'].get(k), proj['design'][k]) for k in ('accent', 'bg', 'text')}
    regen = [int(x) for x in (j.get('regen') or []) if str(x).isdigit() and int(x) < len(proj['sections']) and proj['sections'][int(x)].get('image')]
    reply = str(j.get('reply') or '수정했어요.')[:400]
    proj['chat'] = (proj.get('chat') or [])[-40:] + [{'role': 'user', 'text': str(text)[:2000]}, {'role': 'ai', 'text': reply, 'regen': regen}]
    save(proj)
    return {'reply': reply, 'regen': regen}


# ─────────────────────────────────────────── 백그라운드 작업 (화면을 닫아도 서버에서 계속)
def run_job(pid, steps, conn_fn, key, settings):
    """steps: [('plan',), ('image', i), ...] 차례대로. 사장님이 승인한 것만 들어와요."""
    if JOBS.get(pid, {}).get('state') == 'running':
        raise RuntimeError('이미 작업 중이에요')
    JOBS[pid] = {'state': 'running', 'done': 0, 'total': len(steps), 'msg': '시작', 'errors': []}

    def work():
        c = conn_fn()
        try:
            for st in steps:
                with _LOCK:
                    proj = load(pid)
                if st[0] == 'plan':
                    JOBS[pid]['msg'] = 'Gemini가 사진을 보고 기획하는 중'
                    plan(c, proj, key, settings['text_model'])
                elif st[0] == 'images':   # 기획 직후 '생성' 섹션 전체
                    idx = [i for i, s in enumerate(proj['sections']) if (s.get('image') or {}).get('mode') == 'generate']
                    JOBS[pid]['total'] += len(idx) - 1
                    for i in idx:
                        JOBS[pid]['msg'] = f'이미지 만드는 중 ({i + 1}번 섹션)'
                        try:
                            make_image(c, load(pid), i, key, settings['image_model'])
                        except Exception as e:  # noqa: BLE001 — 한 장 실패는 기록하고 계속
                            JOBS[pid]['errors'].append(f'{i + 1}번: {str(e)[:160]}')
                        JOBS[pid]['done'] += 1
                    continue
                elif st[0] == 'image':
                    JOBS[pid]['msg'] = f'이미지 만드는 중 ({st[1] + 1}번 섹션)'
                    try:
                        make_image(c, proj, st[1], key, settings['image_model'], st[2] if len(st) > 2 else '')
                    except Exception as e:  # noqa: BLE001
                        JOBS[pid]['errors'].append(f'{st[1] + 1}번: {str(e)[:160]}')
                JOBS[pid]['done'] += 1
            JOBS[pid].update(state='done', msg='완료' + (f" (실패 {len(JOBS[pid]['errors'])}장)" if JOBS[pid]['errors'] else ''))
        except Exception as e:  # noqa: BLE001
            JOBS[pid].update(state='error', msg=str(e)[:300])
    threading.Thread(target=work, daemon=True).start()
    return JOBS[pid]


# ─────────────────────────────────────────── HTML/CSS 상세 (휴대폰 자동 맞춤)
FONT = "'Nanum Gothic','NanumGothic','Malgun Gothic','Apple SD Gothic Neo','Noto Sans KR',sans-serif"


def img_url(proj, s, base='/gdetail/f'):
    im = s.get('image') or {}
    if im.get('mode') == 'generate' and im.get('file'):
        return f"{base}/{proj['id']}/gen/{im['file']}"
    return f"{base}/{proj['id']}/photos/{proj['photos'][im.get('ref', 0)]}"


def render(proj, width=780, base='/gdetail/f', editable=False):
    """width = 출력 폭. 화면이 좁으면 100%로 줄어요(휴대폰)."""
    d = proj['design']
    e = lambda x: _h.escape(str(x or ''))  # noqa: E731
    out = [f"""<div class="gd" style="--w:{width}px;--ac:{d['accent']};--bg:{d['bg']};--tx:{d['text']}"><style>
.gd{{width:100%;max-width:var(--w);margin:0 auto;background:var(--bg);color:var(--tx);font-family:{FONT};word-break:keep-all;overflow-wrap:anywhere}}
.gd *{{box-sizing:border-box}}.gd img{{display:block;width:100%;height:auto}}
.gd .sec{{padding:calc(var(--w)*0.06) calc(var(--w)*0.06);text-align:center}}.gd .hero{{padding:0}}
.gd .hero .cap{{padding:7% 6% 6%}}.gd .kw{{color:var(--ac);font-weight:800;letter-spacing:.06em;font-size:clamp(13px,2.2vw,18px)}}
.gd h2{{font-size:clamp(22px,5vw,40px);line-height:1.3;margin:.3em 0 .4em;font-weight:800}}
.gd p{{font-size:clamp(15px,3.2vw,22px);line-height:1.7;margin:0 0 1em;opacity:.85}}
.gd .num{{display:inline-block;background:var(--ac);color:#fff;border-radius:999px;padding:.25em .9em;font-weight:800;font-size:clamp(12px,2.4vw,16px)}}
.gd .ph{{border-radius:14px;overflow:hidden;margin-top:4%}}.gd .alt{{background:color-mix(in srgb,var(--ac) 6%,var(--bg))}}
.gd table{{width:100%;border-collapse:collapse;font-size:clamp(14px,3vw,19px);text-align:left}}
.gd td{{border-top:1px solid #e5e7eb;padding:.8em .6em}}.gd td:first-child{{width:32%;font-weight:700;background:#f8fafc}}
.gd .note{{font-size:clamp(13px,2.6vw,17px);text-align:left;opacity:.75;white-space:pre-line}}
.gd .edit{{display:{'block' if editable else 'none'};margin:6px auto 0;font-size:12px}}
</style>"""]
    k = 0
    for i, s in enumerate(proj['sections']):
        t = s['type']
        img = f'<div class="ph"><img src="{e(img_url(proj, s, base))}" alt=""></div>' if s.get('image') else ''
        if t == 'hero':
            out.append(f'<section class="sec hero" data-i="{i}">{img.replace("ph", "", 1) if img else ""}<div class="cap">'
                       f'<div class="kw">{e(proj["analysis"].get("keyword"))}</div><h2>{e(s["title"])}</h2><p>{e(s["body"])}</p></div></section>')
        elif t == 'spec':
            rows = ''.join(f'<tr><td>{e(a)}</td><td>{e(b)}</td></tr>' for a, b in s.get('rows') or [])
            out.append(f'<section class="sec" data-i="{i}"><h2>{e(s["title"] or "상품 정보")}</h2>{f"<table>{rows}</table>" if rows else f"<p>{e(s["body"])}</p>"}</section>')
        elif t == 'notice':
            out.append(f'<section class="sec alt" data-i="{i}"><h2>{e(s["title"] or "꼭 확인해 주세요")}</h2><p class="note">{e(s["body"])}</p></section>')
        else:
            k += t == 'point'
            badge = f'<span class="num">POINT {k:02d}</span>' if t == 'point' else ''
            out.append(f'<section class="sec{" alt" if i % 2 else ""}" data-i="{i}">{badge}<h2>{e(s["title"])}</h2><p>{e(s["body"])}</p>{img}</section>')
    out.append('</div>')
    return ''.join(out)


def page(proj, width=780, base='/gdetail/f'):
    return ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{_h.escape(proj["name"])}</title></head><body style="margin:0;background:#fff">{render(proj, width, base)}</body></html>')


# ─────────────────────────────────────────── 이미지 파일 출력 (쿠팡 · 네이버 규격)
def find_chrome():
    from .detail import find_chrome as f
    return f()


def export(proj, platform='coupang', chrome=None):
    """크롬으로 실제 폭에 그려서 JPG로 자르기. 반환 {'files': [...], 'checks': [...]}"""
    from PIL import Image
    from .coupang_std import font_check
    sp = SPECS[platform]
    W = sp['width']
    chrome = chrome or find_chrome()
    if not chrome:
        raise RuntimeError('크롬(Chromium)이 없어 이미지로 바꿀 수 없어요')
    d = _pdir(proj['id'])
    html = page(proj, W, base=base_dir().as_uri())
    fonts = font_check(html)
    outd = d / 'out' / platform
    shutil.rmtree(outd, ignore_errors=True)
    outd.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / 'p.html'
        f.write_text(html, encoding='utf-8')
        png = Path(td) / 'full.png'
        h = 1400
        for _ in range(3):   # 높이를 모르니 넉넉히 → 아래 흰 여백은 잘라냄
            args = [chrome, '--headless=new', '--disable-gpu', '--hide-scrollbars', f'--window-size={W},{h}', '--virtual-time-budget=15000',
                    '--allow-file-access-from-files', f'--user-data-dir={td}/prof', f'--screenshot={png}', f.as_uri()]
            if sys.platform.startswith('linux'):
                args.insert(1, '--no-sandbox')
            subprocess.run(args, capture_output=True, timeout=180)
            if not png.exists():
                raise RuntimeError('크롬 캡처 실패')
            im = Image.open(png).convert('RGB')
            px = im.load()
            bottom = im.height
            while bottom > 10 and all(px[x, bottom - 1] == (255, 255, 255) for x in range(0, W, 37)):
                bottom -= 1
            if bottom < im.height - 30 or h >= 30000:
                break
            h = min(30000, h * 3)
        files, checks = [], []
        for n, top in enumerate(range(0, bottom, sp['max_h']), start=1):
            part = im.crop((0, top, W, min(bottom, top + sp['max_h'])))
            fn = outd / f"{platform}_{n:02d}.jpg"
            q = 92
            while True:
                part.save(fn, quality=q, optimize=True)
                if fn.stat().st_size <= sp['max_mb'] * 1024 * 1024 * 0.95 or q <= 55:
                    break
                q -= 8
            files.append(fn.name)
            checks.append({'file': fn.name, 'size': f'{part.width}×{part.height}px', 'mb': round(fn.stat().st_size / 1048576, 2),
                           'ok': part.width == W and part.height <= sp['max_h'] and fn.stat().st_size <= sp['max_mb'] * 1048576})
    proj['exports'][platform] = {'files': files, 'at': time.strftime('%F %T')}
    save(proj)
    warn = [f"{i + 1}번 섹션 이미지: 원본과 색이 달라졌을 수 있어요 (비슷함 {s['image']['match']}점)"
            for i, s in enumerate(proj['sections']) if (s.get('image') or {}).get('match') is not None and s['image']['match'] < 60]
    return {'files': files, 'checks': checks, 'spec': sp, 'fonts': fonts, 'warnings': warn}


def zip_export(proj, platform):
    import zipfile
    d = _pdir(proj['id']) / 'out' / platform
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for f in sorted(d.glob('*.jpg')):
            z.write(f, f'{proj["name"]}_{f.name}')
    return buf.getvalue()
