"""🤖 쇼츠 자동화 (v121) — 정해 둔 시간에 내 상품으로 '채널별 글 + 자막 쇼츠 영상'을 자동으로 만들어 한 폴더에 정리.

흐름: 상품 고르기(사진 있는 상품을 돌아가며) → 무료 AI로 채널별 글(쇼츠 대본·자막·유튜브 제목·인스타·블로그·스마트스토어·샤오홍수·해시태그)
      → 사실 검사(입력에 없는 숫자·효능·최고 같은 표현은 뺌) → 자막 넣은 쇼츠(MP4) → media/videos/auto/<날짜_상품코드>/ 에 영상+글 저장.

- 비용 0원: 내 PC 무료 AI(Ollama) 또는 Gemini 무료 키. Claude·OpenAI(유료)는 자동화에서 부르지 않고 기본 문구로 만들어요.
  AI가 없거나 실패해도 기본 문구(상품 정보 그대로)로 끝까지 만들어요.
- 남의 글·사진을 긁어 오지 않아요. 재료는 내 상품 사진·정보뿐.
- 업로드는 하지 않아요 (유튜브·인스타 등은 사장님이 폴더의 파일로 직접 올림).
"""
import json
import re
import time
from datetime import datetime
from pathlib import Path

DEFAULTS = {'on': False, 'time': '18:00', 'per_day': 1, 'ratio': 'shorts', 'sec': 2.8, 'music': '', 'use_ai': True}
FREE_AI = ('ollama', 'gemini')
CHANNELS = [('youtube_title', '유튜브 쇼츠 제목'), ('script', '쇼츠 내레이션 대본 (30초)'), ('subtitles', '영상 자막'),
            ('instagram', '인스타그램 릴스 캡션'), ('blog_title', '네이버 블로그 제목'), ('blog', '네이버 블로그 글'),
            ('smartstore', '스마트스토어 숏클립·상품 소개'), ('xiaohongshu', '샤오홍수 글 (중국어)'), ('hashtags', '해시태그')]

SYSTEM = """너는 한국 온라인 쇼핑몰의 SNS 마케터야. 상품 하나로 여러 채널용 글을 쓴다. JSON 하나만 출력해.
규칙:
1) 주어진 사실(상품명·카테고리·특징·소재·옵션)만 근거로 써. 숫자·치수·가격·%·효능·인증·'최고/1위/최저가' 같은 표현을 새로 만들지 마.
2) hook: 첫 3초에 시선을 잡는 한 줄(16자 이내). subtitles: 영상 자막 4~6줄, 줄마다 16자 이내.
3) script: 30초 분량 한국어 내레이션(150~220자). youtube_title: 40자 이내.
4) instagram: 감성적인 캡션 3~5줄. blog_title + blog: 검색에 잡히게 상품 특징을 쉬운 말로 400~700자.
5) smartstore: 상품 소개 3~4문장. xiaohongshu: 같은 내용을 자연스러운 중국어(简体)로 3~5줄.
6) hashtags: 8~12개, '#' 없이 단어만.
형식: {"hook":"","subtitles":[""],"script":"","youtube_title":"","instagram":"","blog_title":"","blog":"","smartstore":"","xiaohongshu":"","hashtags":[""]}"""


def settings(c):
    from . import db
    s = dict(DEFAULTS, **(db.get_setting(c, 'autoshorts', {}) or {}))
    s['per_day'] = max(1, min(int(s.get('per_day') or 1), 5))
    if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', str(s.get('time') or '')):
        s['time'] = DEFAULTS['time']
    return s


def save_settings(c, form):
    from . import db
    s = settings(c)
    s['on'] = bool(form.get('on'))
    t = str(form.get('time') or '').strip()
    if re.fullmatch(r'\d{1,2}:\d{2}', t):
        h, m = t.split(':')
        if int(h) < 24 and int(m) < 60:
            s['time'] = f'{int(h):02d}:{m}'
    try:
        s['per_day'] = max(1, min(int(form.get('per_day') or 1), 5))
        s['sec'] = max(1.5, min(float(form.get('sec') or 2.8), 6.0))
    except (TypeError, ValueError):
        pass
    if form.get('ratio') in ('shorts', 'square', 'wide'):
        s['ratio'] = form['ratio']
    s['music'] = Path(str(form.get('music') or '')).name
    s['use_ai'] = bool(form.get('use_ai'))
    db.set_setting(c, 'autoshorts', s)
    return s


# ─────────────────────────── 글 만들기
def facts(p):
    from .aicopy import facts_text
    return facts_text(p)


def _clean_line(t, allowed, banned):
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    if not t or banned.search(t) or (set(re.findall(r'\d+(?:\.\d+)?', t)) - allowed):
        return ''
    return t


def guard(d, p):
    """AI 글 사실 검사. 문장 단위로 문제 있는 문장만 뺌. 반환 (깨끗한 dict 또는 None, 뺀 문장 수)."""
    from .aicopy import BANNED, _nums
    if not isinstance(d, dict):
        return None, 0
    allowed, dropped = _nums(facts(p)), [0]

    def line(t, n):
        r = _clean_line(t, allowed, BANNED)
        if not r and str(t or '').strip():
            dropped[0] += 1
        return r[:n]

    def para(t, n):
        rows = []
        for row in str(t or '').split('\n'):
            sents = [x for x in re.split(r'(?<=[.!?])\s+|(?<=[。！？])', row) if x.strip()]
            rows.append(' '.join(s for s in (line(x, 400) for x in sents) if s))
        return re.sub(r'\n{3,}', '\n\n', '\n'.join(rows)).strip()[:n]
    out = {'hook': line(d.get('hook'), 20),
           'subtitles': [s for s in (line(x, 20) for x in (d.get('subtitles') or [])[:6]) if s],
           'script': para(d.get('script'), 400), 'youtube_title': line(d.get('youtube_title'), 60),
           'instagram': para(d.get('instagram'), 600), 'blog_title': line(d.get('blog_title'), 60), 'blog': para(d.get('blog'), 1500),
           'smartstore': para(d.get('smartstore'), 500), 'xiaohongshu': para(d.get('xiaohongshu'), 500),
           'hashtags': [h for h in (re.sub(r'[#\s]', '', str(x)) for x in (d.get('hashtags') or [])[:12]) if h and not BANNED.search(h)]}
    if not out['hook'] and len(out['subtitles']) < 2:
        return None, dropped[0]
    return out, dropped[0]


def template(p):
    """AI 없이 상품 정보 그대로 만드는 기본 글 (지어내는 내용 없음)."""
    from .detail import features_of
    name = (p.get('coupang_name') or p.get('keyword') or '상품').strip()
    kw = (p.get('keyword') or name).strip()
    feats = features_of(p)
    cat = (p.get('category') or '').strip()
    mat = (p.get('material') or '').strip()
    subs = [name[:16]] + [f[:16] for f in feats[:4]]
    if mat:
        subs.append(f'소재 {mat}'[:16])
    body = ', '.join(feats) if feats else '자세한 정보는 상품 페이지에서 확인해 주세요'
    k0 = re.sub(r'\s+', '', kw)
    tags = [t for t in dict.fromkeys([k0, cat.replace(' ', ''), k0 + '추천', re.sub(r'\s+', '', name)[:20]] +
                                     [re.sub(r'\s+', '', f)[:15] for f in feats[:3]]) if len(t) >= 2][:10]
    return {'hook': f'{kw[:12]} 찾으세요?', 'subtitles': subs[:6],
            'script': f'{kw} 찾고 계셨나요? 오늘 소개할 상품은 {name}입니다. 특징은 {body}. 쿠팡이나 스마트스토어에서 \'{kw}\'로 검색해 보세요.',
            'youtube_title': f'{name[:40]} 소개', 'instagram': f'{name}\n{body}\n프로필 링크에서 확인하세요.',
            'blog_title': f'{kw} 추천 | {name[:30]}', 'blog': f'오늘은 {name}을(를) 소개합니다.\n\n주요 특징: {body}.' + (f'\n소재: {mat}.' if mat else '') +
            f'\n\n{cat + " " if cat else ""}상품을 찾고 계셨다면 상품 페이지에서 옵션과 상세 정보를 확인해 보세요.',
            'smartstore': f'{name}. {body}.', 'xiaohongshu': '', 'hashtags': tags}


def _parse_json(text):
    t = re.sub(r'<think>.*?</think>', '', str(text or ''), flags=re.S).strip()
    t = re.sub(r'^```(?:json)?\s*|\s*```$', '', t)
    m = re.search(r'\{.*\}', t, re.S)
    return json.loads(m.group(0)) if m else None


def make_channels(c, p, use_ai=True, caller=None):
    """반환 (글 dict, 출처 설명). 무료 AI(Ollama·Gemini)만 부르고, 안 되면 기본 문구."""
    from . import agent as ag
    base = template(p)
    if not use_ai:
        return base, '기본 문구 (AI 끔)'
    s = ag.settings(c)
    prov = s.get('provider')
    if prov not in FREE_AI:
        return base, f"기본 문구 ({ag.PROVIDERS.get(prov, {}).get('이름', prov)}는 유료라 자동화에서 안 써요 · AI 설정에서 무료 AI를 고르세요)"
    key = ag._key(prov)
    if not key:
        return base, '기본 문구 (무료 AI가 꺼져 있거나 키가 없어요)'
    if prov == 'ollama':
        ag.OLLAMA['ctx'] = max(4096, min(int(s.get('ollama_ctx') or 16384), 131072))
    model = s.get(prov + '_model')
    try:
        out = (caller or ag.CALLERS[prov])(key, model, SYSTEM, [{'role': 'user', 'content': facts(p) + '\n\n위 상품으로 JSON을 써 줘.'}], [])
        raw = _parse_json(out.get('text'))
    except Exception as e:  # noqa: BLE001 — 실패해도 기본 문구로 계속
        return base, f'기본 문구 (AI 오류: {str(e)[:100]})'
    clean, dropped = guard(raw, p)
    if not clean:
        return base, '기본 문구 (AI 글이 사실 검사를 통과 못함)'
    for k, v in base.items():          # 빈 칸은 기본 문구로 채움
        if not clean.get(k):
            clean[k] = v
    return clean, f"{ag.PROVIDERS[prov]['이름']}" + (f' · 사실 검사로 뺀 문장 {dropped}개' if dropped else '')


def to_text(p, ch, source):
    lines = [f"■ 상품: {p.get('sku', '')} {p.get('coupang_name') or p.get('keyword') or ''}", f'■ 글 출처: {source}', '']
    for k, lab in CHANNELS:
        v = ch.get(k)
        if not v:
            continue
        if k == 'hashtags':
            v = ' '.join('#' + h for h in v)
        elif k == 'subtitles':
            v = '\n'.join(f'{i + 1}. {x}' for i, x in enumerate([ch.get('hook')] + list(v)) if x)
        lines += [f'【{lab}】', str(v), '']
    lines.append('※ 숫자·효능 표현은 자동으로 뺐어요. 올리기 전에 한 번 읽어 보고 사실과 다르면 고쳐 주세요.')
    return '\n'.join(lines)


# ─────────────────────────── 한 상품 처리
def video_copy(ch):
    """채널 글 → 영상 장면 문구 (영상 제작실 형식)."""
    subs = list(ch.get('subtitles') or [])
    return {'headline': ch.get('hook') or (subs[0] if subs else ''), 'points': [{'title': s, 'desc': ''} for s in subs[:6]]}


def run_one(c, pid, out_root, make_video, cfg=None, caller=None):
    """상품 하나 → 폴더(영상 + 채널별_글.txt + channels.json). make_video(c, pid, ratio, sec, music, end_text, copy) 는 web.py 것."""
    from . import db
    cfg = cfg or settings(c)
    p = db.get(c, int(pid))
    if not p:
        return {'ok': False, 'message': '상품을 찾을 수 없어요.'}
    ch, source = make_channels(c, p, cfg.get('use_ai', True), caller)
    folder = Path(out_root) / f"{datetime.now():%m%d_%H%M%S}_{re.sub(r'[^0-9A-Za-z가-힣_-]+', '_', str(p.get('sku') or pid))[:30]}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / '채널별_글.txt').write_text(to_text(p, ch, source), encoding='utf-8')
    (folder / 'channels.json').write_text(json.dumps({'product_id': p['id'], 'source': source, 'channels': ch}, ensure_ascii=False, indent=1), encoding='utf-8')
    v = make_video(c, p['id'], cfg.get('ratio', 'shorts'), float(cfg.get('sec') or 2.8), cfg.get('music') or '', None, video_copy(ch))
    res = {'ok': bool(v.get('ok')), 'product_id': p['id'], 'sku': p.get('sku'), 'folder': folder.name, 'source': source,
           'video': '', 'message': ''}
    if v.get('ok') and v.get('path'):
        dst = folder / 'shorts.mp4'
        try:
            dst.write_bytes(Path(v['path']).read_bytes())
            res['video'] = 'shorts.mp4'
        except OSError:
            res['video'] = ''
        res['message'] = f"{p.get('sku')} 완료 · {v.get('message', '')} · 글: {source}"
    else:
        res['message'] = f"{p.get('sku')} 글은 저장, 영상 실패: {v.get('message', '')}"
    db.log(c, 'INFO' if res['ok'] else 'ERROR', 'autoshorts', res['message'][:300], p.get('sku'))
    return res


# ─────────────────────────── 예약 실행
def pick(c, n):
    """사진 있는 상품 중 가장 오래전에 만든(또는 한 번도 안 만든) 순서로 n개."""
    from . import db
    done = (db.get_setting(c, 'autoshorts_done', {}) or {})
    prods = [p for p in db.all_products(c) if p.get('images')]
    prods.sort(key=lambda p: (done.get(str(p['id']), ''), p['id']))
    return [p['id'] for p in prods[:n]]


def due(cfg, state, now=None):
    now = now or datetime.now()
    if not cfg.get('on'):
        return False
    return now.strftime('%H:%M') >= cfg['time'] and state.get('last_day') != now.strftime('%Y-%m-%d')


def tick(c, out_root, make_video, now=None, force=False, caller=None):
    """1분마다 불림. 시간이 됐고 오늘 아직 안 했으면 실행. 반환 결과 목록(안 했으면 [])."""
    from . import db
    now = now or datetime.now()
    cfg = settings(c)
    state = db.get_setting(c, 'autoshorts_state', {}) or {}
    if not force and not due(cfg, state, now):
        return []
    state['last_day'] = now.strftime('%Y-%m-%d')      # 먼저 적어서 실패해도 같은 날 계속 반복하지 않게
    db.set_setting(c, 'autoshorts_state', state)
    ids = pick(c, cfg['per_day'])
    if not ids:
        db.log(c, 'ERROR', 'autoshorts', '사진 있는 상품이 없어 자동 쇼츠를 못 만들었어요.')
        return [{'ok': False, 'message': '사진 있는 상품이 없어요. 상품에 사진을 먼저 넣어 주세요.'}]
    out = []
    for pid in ids:
        try:
            r = run_one(c, pid, out_root, make_video, cfg, caller)
        except Exception as e:  # noqa: BLE001 — 한 상품이 실패해도 다음 상품 계속
            r = {'ok': False, 'product_id': pid, 'message': f'오류: {str(e)[:200]}'}
            db.log(c, 'ERROR', 'autoshorts', r['message'])
        out.append(r)
        done = db.get_setting(c, 'autoshorts_done', {}) or {}
        done[str(pid)] = now.strftime('%Y-%m-%d %H:%M')
        db.set_setting(c, 'autoshorts_done', done)
    state['last'] = {'at': now.strftime('%Y-%m-%d %H:%M'), 'results': out}
    db.set_setting(c, 'autoshorts_state', state)
    return out


def results(out_root, limit=30):
    root = Path(out_root)
    if not root.exists():
        return []
    rows = []
    for d in sorted((x for x in root.iterdir() if x.is_dir()), key=lambda x: x.name, reverse=True)[:limit]:
        try:
            j = json.loads((d / 'channels.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            j = {}
        rows.append({'name': d.name, 'video': (d / 'shorts.mp4').exists(), 'source': j.get('source', ''),
                     'channels': j.get('channels') or {}, 'text': (d / '채널별_글.txt').read_text(encoding='utf-8') if (d / '채널별_글.txt').exists() else ''})
    return rows


def next_run(cfg, state, now=None):
    now = now or datetime.now()
    if not cfg.get('on'):
        return '꺼져 있음'
    if state.get('last_day') == now.strftime('%Y-%m-%d'):
        return f"내일 {cfg['time']}"
    return f"오늘 {cfg['time']}" if now.strftime('%H:%M') < cfg['time'] else '곧 (1분 안에)'


def loop(conn_fn, out_root, make_video, stop=None, every=60):
    """프로그램이 켜져 있는 동안 1분마다 확인 (web.py 시작할 때 한 번만 띄움)."""
    while not (stop and stop.is_set()):
        try:
            tick(conn_fn(), out_root, make_video)
        except Exception:  # noqa: BLE001 — 자동화 오류로 프로그램이 죽지 않게
            pass
        time.sleep(every)
