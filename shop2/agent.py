"""🤖 AI 작업 (v117) — 채팅으로 시키면 AI(Claude · GPT · Gemini)가 직접 작업합니다.

- 프로그램 기능: 상품 만들기·수정, 추천가, 컨셉·문구 저장, 상세페이지 자동 제작, 캔바 상세 연결, 쿠팡 등록(승인 후)
- 크롬 조작: '쇼핑몰 도우미' 확장이 실제 마우스·키보드처럼 크롬을 움직임 (1688 · 차이나꾹 · 캔바 · 쿠팡 WING · 이 프로그램 화면)

안전장치
- 결제·구매·신청·제출·판매요청·삭제 같은 버튼은 확장이 누르기 전에 멈추고 사장님 승인을 받음
- 비밀번호·카드번호·통관부호 칸에는 입력하지 않음 (로그인·보안문자는 사장님이 직접)
- 쿠팡 등록은 화면의 [승인] 버튼을 눌러야 실행 (기존 등록 기능 · 테스트 모드 그대로)
- 파일 올리기는 이 프로그램의 media 폴더와 '다운로드' 폴더의 파일만
"""
import io
import json
import os
import re
import threading
import time
import uuid
import zipfile
from datetime import date
from pathlib import Path

import requests

# web.py가 시작할 때 채워 줌 (서로 import 하지 않게)
HOOKS = {}
STORE = {'path': None}
POST = {'fn': requests.post}          # 시험에서 바꿔 끼움
GET = {'fn': requests.get}

PROVIDERS = {
    'claude': {'이름': 'Claude (Anthropic)', 'service': 'shop-anthropic', 'key': 'ANTHROPIC_API_KEY', 'conn': 'claude'},
    'openai': {'이름': 'GPT (OpenAI)', 'service': 'shop-openai', 'key': 'OPENAI_API_KEY', 'conn': 'openai'},
    'gemini': {'이름': 'Gemini (Google)', 'service': 'shop-gemini', 'key': 'GEMINI_API_KEY', 'conn': 'gemini'},
    'ollama': {'이름': '내 PC 무료 AI (Ollama · 토큰 0원)', 'service': None, 'key': None, 'conn': 'ollama', 'local': True},
}
DEFAULTS = {'pc_control': False, 'provider': 'gemini', 'claude_model': 'claude-opus-5-5', 'openai_model': 'gpt-4.1', 'gemini_model': 'gemini-2.5-flash',
            'ollama_model': 'qwen3:8b', 'ollama_ctx': 16384, 'ollama_screen': False,
            'max_steps': 40, 'daily_max': 400, 'canva_template': ''}
# v121: 내 PC 무료 AI (Ollama). 인터넷 AI 회사로 아무것도 보내지 않고, 키·토큰 요금이 없음.
OLLAMA = {'url': (os.environ.get('SHOP_OLLAMA_URL') or 'http://127.0.0.1:11434').rstrip('/'), 'ctx': 16384, '_seen': (0.0, None)}
OLLAMA_VISION = ('vl', 'llava', 'gemma3', 'minicpm-v', 'moondream', 'vision')   # 사진을 볼 수 있는 모델 이름 조각
OLLAMA_HELP = ('내 PC 무료 AI(Ollama)가 꺼져 있거나 설치되지 않았어요. ① ollama.com 에서 Ollama 설치 → ② 프로그램 폴더의 '
               '[무료AI_설치.bat] 더블클릭 (모델 받기 · 처음 한 번, 약 5GB) → ③ 이 화면 새로고침.')
IMG_EXT = ('.jpg', '.jpeg', '.png')
KEEP_SHOTS = 2          # AI에게 다시 보내는 최근 화면 캡처 수 (비용 절약)
_lock = threading.Lock()


def ollama_models(force=False):
    """켜져 있는 Ollama의 모델 이름 목록. 꺼져 있으면 None. 화면이 느려지지 않게 10초 동안 기억."""
    t, seen = OLLAMA['_seen']
    if not force and time.time() - t < 10:
        return seen
    try:
        r = GET['fn'](OLLAMA['url'] + '/api/tags', timeout=1.5)
        seen = [m.get('name', '') for m in (r.json().get('models') or [])] if r.status_code == 200 else None
    except Exception:  # noqa: BLE001
        seen = None
    OLLAMA['_seen'] = (time.time(), seen)
    return seen


def _has_model(names, model):
    want = model if ':' in model else model + ':latest'
    return any(n == model or n == want for n in (names or []))


def _key(provider):
    import keystore
    p = PROVIDERS[provider]
    if p.get('local'):
        return 'ollama' if ollama_models() is not None else ''
    return keystore.get(p['service'], p['key'])


def settings(c):
    from . import db
    return dict(DEFAULTS, **(db.get_setting(c, 'agent', {}) or {}))


def usage_today(c):
    from . import db
    u = db.get_setting(c, 'agent_usage', {}) or {}
    return int(u.get(date.today().isoformat(), 0))


def _add_usage(c, n=1):
    from . import db
    u = db.get_setting(c, 'agent_usage', {}) or {}
    d = date.today().isoformat()
    db.set_setting(c, 'agent_usage', {d: int(u.get(d, 0)) + n})


def status(c):
    s = settings(c)
    return {'provider': s['provider'], 'name': PROVIDERS[s['provider']]['이름'], 'keys': {k: bool(_key(k)) for k in PROVIDERS},
            'today': usage_today(c), 'daily_max': s['daily_max']}


# ─────────────────────────────────────────── 채팅 기록 (JSON 파일 · 화면 캡처는 저장 안 함)
def _load():
    try:
        return json.loads(Path(STORE['path']).read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        return []


def _save_all(chats):
    p = Path(STORE['path'])
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(chats, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, p)


def list_chats():
    with _lock:
        return [{'id': c['id'], 'title': c['title'], 'updated': c.get('updated', '')} for c in _load()]


def get_chat(cid):
    with _lock:
        return next((c for c in _load() if c['id'] == cid), None)


def new_chat():
    ch = {'id': uuid.uuid4().hex[:10], 'title': '새 작업', 'messages': [], 'pending': {}, 'approved': [], 'updated': time.strftime('%Y-%m-%d %H:%M')}
    with _lock:
        chats = _load()
        chats.insert(0, ch)
        _save_all(chats[:200])
    return ch


def save_chat(ch):
    ch['updated'] = time.strftime('%Y-%m-%d %H:%M')
    keep = dict(ch, messages=[{k: v for k, v in m.items() if k != 'image'} for m in ch['messages']])
    with _lock:
        chats = [x for x in _load() if x['id'] != ch['id']]
        chats.insert(0, keep)
        _save_all(chats[:200])


def delete_chat(cid):
    with _lock:
        _save_all([c for c in _load() if c['id'] != cid])


def view_messages(ch):
    """화면에 다시 그릴 때 쓰는 형태."""
    out, calls = [], {}
    for m in ch.get('messages', []):
        if m['role'] == 'user':
            t = re.sub(r'^\[사장님이 지금 보고 있는 화면: [^\]]*\]\s*', '', m['content'])   # 💬 GPT 창이 붙인 화면 정보는 숨김
            out.append({'kind': 'sys' if t.startswith('[') else 'user', 'text': t})
        elif m['role'] == 'assistant':
            if m.get('content'):
                out.append({'kind': 'ai', 'text': m['content']})
            for t in m.get('tool_calls') or []:
                calls[t['id']] = {'kind': 'step', 'id': t['id'], 'name': t['name'], 'label': LABELS.get(t['name'], t['name']), 'args': t.get('args') or {}}
                out.append(calls[t['id']])
        elif m['role'] == 'tool' and m.get('tool_call_id') in calls:
            try:
                r = json.loads(m['content'])
            except ValueError:
                r = m['content']
            calls[m['tool_call_id']].update(ok=not (isinstance(r, dict) and (r.get('error') or r.get('ok') is False)), result=r)
    return out


# ─────────────────────────────────────────── 크롬 확장 중계 (채팅 화면 ↔ 확장)
class Relay:
    def __init__(self):
        self.waiting = {}

    def new(self):
        cid = uuid.uuid4().hex[:12]
        self.waiting[cid] = [threading.Event(), None]
        return cid

    def wait(self, cid, timeout):
        ev = self.waiting[cid][0]
        ok = ev.wait(timeout)
        res = self.waiting.pop(cid, [None, None])[1]
        return res if ok else None

    def put(self, cid, res):
        w = self.waiting.get(cid)
        if not w:
            return False
        w[1] = res
        w[0].set()
        return True


RELAY = Relay()
STOP = {'flag': False}   # 채팅 [■ 멈추기]


# ─────────────────────────────────────────── 도구 정의
def _obj(props=None, req=None):
    return {'type': 'object', 'properties': props or {}, 'required': req or []}


S, N, I, B = {'type': 'string'}, {'type': 'number'}, {'type': 'integer'}, {'type': 'boolean'}
ARR_S = {'type': 'array', 'items': {'type': 'string'}}
TAB = {'type': 'integer', 'description': 'browser_open/browser_tabs 로 받은 탭 번호'}
XY = {'x': {'type': 'integer', 'description': '화면 캡처 기준 가로 좌표'}, 'y': {'type': 'integer', 'description': '화면 캡처 기준 세로 좌표'}}

TOOLS = [
    # ---- 프로그램
    {'name': 'list_products', 'description': '프로그램에 저장된 상품 목록 (번호·SKU·이름·판매가·상세 상태·쿠팡 상태).',
     'parameters': _obj({'keyword': dict(S, description='이 글자가 들어간 상품만 (선택)')})},
    {'name': 'get_product', 'description': '상품 1개의 자세한 정보 + 마진 계산 + 쿠팡 등록 전 빠진 것.',
     'parameters': _obj({'product_id': I}, ['product_id'])},
    {'name': 'create_product', 'description': '새 상품 저장. 매입가(위안) 또는 국내도매가(원) 중 하나는 꼭 필요. 카테고리는 요가복·필라테스복·운동바지·과일·생활용품 중 하나 (일반 잡화는 생활용품).',
     'parameters': _obj({'keyword': dict(S, description='대표 키워드 (예: 미니 선풍기)'), 'category': S, 'source_url': dict(S, description='1688/차이나꾹 상품 주소'),
                         'source_title': dict(S, description='원문 상품명'), 'cost_cny': N, 'cn_ship_cny': N, 'weight_kg': N, 'moq': I,
                         'options': dict(S, description='예: 색상=블랙,화이트; 사이즈=S,M,L'), 'images': dict(ARR_S, description='상품 사진 주소 (0번=대표)'),
                         'features': dict(S, description='특징 쉼표로'), 'material': S, 'origin': S, 'size_table': S, 'cost_krw': I, 'supplier': S},
                        ['keyword'])},
    {'name': 'update_product', 'description': '상품 정보 고치기 (상품명·판매가·태그·특징·사진 순서 등). 바꿀 칸만 넣기.',
     'parameters': _obj({'product_id': I, 'coupang_name': dict(S, description='쿠팡 노출 상품명 (50자 안팎, 과장·특수문자 금지)'), 'sell_price': I,
                         'tags': dict(S, description='검색태그 쉼표로'), 'features': S, 'material': S, 'options': S, 'images': ARR_S,
                         'keyword': S, 'source_title': S, 'cost_cny': N, 'origin': S, 'size_table': S}, ['product_id'])},
    {'name': 'price_suggestions', 'description': '설정의 환율·배송·수수료로 손익분기·목표이익·경쟁가 기준 추천 판매가와 순이익.',
     'parameters': _obj({'product_id': I}, ['product_id'])},
    {'name': 'save_concept', 'description': '상세페이지 컨셉·카피 저장 (캔바 작업과 프로그램 자동 상세에 함께 씀). 사실(상품정보)에 없는 숫자·효능·인증·최고/1위 표현 금지.',
     'parameters': _obj({'product_id': I, 'target': dict(S, description='타깃 고객'), 'concept': dict(S, description='한 줄 컨셉 (22자 이내)'),
                         'headline': dict(S, description='메인 카피 (24자 이내)'), 'sub': dict(S, description='보조 카피 (40자 이내)'),
                         'points': {'type': 'array', 'items': _obj({'title': dict(S, description='14자 이내'), 'desc': dict(S, description='32자 이내')}, ['title']),
                                    'description': '핵심 장점 3~4개'},
                         'recommend_for': dict(ARR_S, description='이런 분께 추천 3개'), 'tone': S}, ['product_id', 'headline', 'points'])},
    {'name': 'build_detail', 'description': '프로그램 템플릿으로 상세페이지 자동 제작 + 크롬 자동 검수 (save_concept 문구 사용). 캔바 상세가 없을 때나 비교용.',
     'parameters': _obj({'product_id': I}, ['product_id'])},
    {'name': 'prepare_canva_images', 'description': '상품 사진을 내 PC에 내려받아 캔바에 올릴 파일 경로 목록을 돌려줌 (browser_upload 에 그대로 사용).',
     'parameters': _obj({'product_id': I, 'max': dict(I, description='최대 장수 (기본 10)')}, ['product_id'])},
    {'name': 'list_downloads', 'description': "PC의 '다운로드' 폴더에서 최근 받은 이미지·zip 파일 (캔바에서 내려받은 상세페이지 찾기).",
     'parameters': _obj({'minutes': dict(I, description='최근 몇 분 (기본 30)')})},
    {'name': 'attach_detail_images', 'description': '캔바에서 내려받은 JPG/PNG(또는 zip)를 상품의 상세페이지로 연결 (기존 상세 파일은 교체). 순서대로 위→아래.',
     'parameters': _obj({'product_id': I, 'files': dict(ARR_S, description='list_downloads 로 받은 파일 경로')}, ['product_id', 'files'])},
    {'name': 'get_detail_files', 'description': '상품에 연결된 상세페이지 이미지 파일 경로 (쿠팡 WING 화면에 직접 올릴 때 browser_upload 에 사용).',
     'parameters': _obj({'product_id': I}, ['product_id'])},
    {'name': 'coupang_register', 'description': '쿠팡 등록 요청 (기존 등록 기능 · 키 없으면 테스트 모드). 실제 실행은 사장님이 화면에서 [승인]을 눌러야 함. use_canva_detail=true 면 연결된 캔바/디자인제작실 상세 이미지로 등록 (공개 이미지 주소 설정 필요). sell_type="로켓그로스" 면 로켓그로스용으로 표시.',
     'parameters': _obj({'product_ids': {'type': 'array', 'items': {'type': 'integer'}}, 'use_canva_detail': B, 'sell_type': dict(S, description='일반 또는 로켓그로스')}, ['product_ids'])},
    {'name': 'market_register', 'description': '네이버 스마트스토어(naver)·11번가(st11) 공식 API 등록 요청 (사장님 [승인] 후 실행 · 키 없으면 테스트). 지마켓·옥션은 API가 없어 ESM PLUS 화면을 browser_* 로 조작.',
     'parameters': _obj({'product_ids': {'type': 'array', 'items': {'type': 'integer'}}, 'market': dict(S, description='naver 또는 st11')}, ['product_ids', 'market'])},
    {'name': 'score_candidate', 'description': '소싱 후보 평가: 1688/차이나꾹 원가(위안)와 쿠팡에서 실제로 본 경쟁 판매가들로 예상 순이익·이익률·판정을 계산 (설정의 환율·배송·관세·수수료). save=true 면 후보 목록에 저장.',
     'parameters': _obj({'title': S, 'keyword': S, 'cost_cny': N, 'cn_ship_cny': N, 'weight_kg': N, 'coupang_prices': {'type': 'array', 'items': {'type': 'number'}, 'description': '쿠팡 검색 결과에서 본 비슷한 상품 판매가(원)들'},
                         'source_url': S, 'coupang_url': S, 'image': S, 'save': B}, ['cost_cny', 'coupang_prices'])},
    {'name': 'photo_detail', 'description': '📸 사진만으로 상세페이지: 상품 사진을 AI가 보고 장점·문구를 만든 뒤(쿠팡 기준) 디자인 제작실에 15장 상세를 자동 구성할 주소를 돌려줌 + 프로그램 상세(make_detail_page)도 같은 문구로 제작.',
     'parameters': _obj({'product_id': I, 'memo': dict(S, description='사장님이 알려준 사실 (소재·구성 등)')}, ['product_id'])},
    {'name': 'make_video', 'description': '상품 홍보 영상(MP4) 만들기. ratio: shorts(쇼츠·릴스 세로)·square(정사각)·wide(가로). sec=장면당 초(기본 2.6). music=영상 제작실에 올린 음악 파일 이름(선택). end_text=마지막 장면 문구(생략하면 "쿠팡에서 키워드 검색").',
     'parameters': _obj({'product_id': I, 'ratio': S, 'sec': N, 'music': S, 'end_text': S}, ['product_id'])},
    {'name': 'auto_shorts', 'description': '🤖 쇼츠 자동화(0원): 상품 하나(product_id) 또는 자동 선택으로 채널별 글(쇼츠 대본·자막·유튜브 제목·인스타·블로그·스마트스토어·샤오홍수·해시태그)과 자막 쇼츠 MP4를 만들어 폴더에 정리. 무료 AI만 씀, 업로드는 안 함. 매일 예약은 /auto-shorts 화면에서 켬.',
     'parameters': _obj({'product_id': I})},
    {'name': 'reference_videos', 'description': '🔎 참고 영상 찾기: 주제(예: 딸기 웃긴 영상)를 중국어로 바꿔 샤오홍수·더우인·빌리빌리·유튜브·틱톡·인스타 검색 주소를 돌려줌. 검색 화면만 열고 남의 영상은 내려받지 않음(아이디어 참고용).',
     'parameters': _obj({'topic': S}, ['topic'])},
    {'name': 'gemini_detail', 'description': '✨ Gemini 상세페이지 엔진: 상품 사진으로 Gemini 상세 작업을 만들어 두고 주소를 돌려줌. Gemini가 사진을 분석(타깃·판매 포인트)→기획→원본을 지킨 실사 연출 이미지→쿠팡(780px)·네이버(860px) 규격 이미지 파일까지 만듦. 유료 호출이라 사장님이 그 주소에서 [승인하고 만들기]를 눌러야 시작됨 — 주소를 알려 주고 기다리세요.',
     'parameters': _obj({'product_id': I, 'memo': dict(S, description='사장님이 알려준 사실 (소재·구성 등)')}, ['product_id'])},
    {'name': 'image_studio', 'description': '🖼 AI 실사 이미지 작업실: 상품 사진을 /gimage 보관함에 넣고 주소를 돌려줌. 거기서 고급 스튜디오·배경 바꾸기·흰 배경·색 바꾸기·각도·모델 착용·라이프스타일·불필요한 것 지우기(유료, 사장님 승인 후) / 해상도 2배·비율 맞추기·한국어 문구(무료). 원본 상품의 형태·봉제선·색·로고를 지키게 함.',
     'parameters': _obj({'product_id': I}, ['product_id'])},
    {'name': 'list_candidates', 'description': '저장된 소싱 후보 목록 (이익 큰 순).', 'parameters': _obj({'limit': I})},
    {'name': 'make_detail_page', 'description': '쿠팡 기준 상세페이지 자동 제작: 저장된 컨셉(save_concept) + 상품 사진 + 캔바풍 템플릿 → 쿠팡 기준 검사(금지 표현·크기·필수 정보) + 폰트 점검(한글 지원 폰트만). template 생략 시 카테고리에 맞게 자동.',
     'parameters': _obj({'product_id': I, 'template': dict(S, description='lavender·blacksport·warmfamily·arch·minimal·checkpoint·nthpoint·problem 중 (생략 가능)')}, ['product_id'])},
    # ---- 크롬
    {'name': 'browser_tabs', 'description': '크롬에 열린 탭 목록 (번호·제목·주소). 사장님이 이미 로그인해 둔 탭을 쓸 때.', 'parameters': _obj()},
    {'name': 'browser_open', 'description': 'AI 작업용 크롬 창에 새 탭으로 주소 열기.', 'parameters': _obj({'url': S}, ['url'])},
    {'name': 'browser_navigate', 'description': '그 탭에서 다른 주소로 이동 (url="back" 이면 뒤로).', 'parameters': _obj({'tab': TAB, 'url': S}, ['tab', 'url'])},
    {'name': 'browser_screenshot', 'description': '탭 화면 캡처 (보이는 부분). 좌표는 이 캡처 기준. 클릭 전후 확인용.', 'parameters': _obj({'tab': TAB}, ['tab'])},
    {'name': 'browser_read', 'description': '페이지 글자 + 누를 수 있는 요소 목록(ref 번호·글자·좌표) + 큰 이미지 주소. 1688 상품 정보·사진 수집에 사용.',
     'parameters': _obj({'tab': TAB, 'max_chars': dict(I, description='본문 최대 글자 (기본 5000)')}, ['tab'])},
    {'name': 'browser_click', 'description': 'ref(browser_read) 또는 x,y(화면 캡처 좌표)를 실제 마우스로 클릭. double=true 면 더블클릭(캔바 글자 편집).',
     'parameters': _obj(dict({'tab': TAB, 'ref': I, 'double': B}, **XY), ['tab'])},
    {'name': 'browser_type', 'description': '글자 입력. ref 또는 x,y 를 주면 먼저 클릭. clear=true 면 기존 글자 전체 선택 후 덮어씀. enter=true 면 입력 후 Enter.',
     'parameters': _obj(dict({'tab': TAB, 'text': S, 'ref': I, 'clear': B, 'enter': B}, **XY), ['tab', 'text'])},
    {'name': 'browser_key', 'description': '키 누르기. 예: Enter, Escape, Tab, Backspace, ArrowDown, ctrl+a, ctrl+z',
     'parameters': _obj({'tab': TAB, 'key': S}, ['tab', 'key'])},
    {'name': 'browser_scroll', 'description': '스크롤 (dy 양수=아래). x,y 를 주면 그 위치에서 스크롤 (캔바 페이지 목록 등).',
     'parameters': _obj(dict({'tab': TAB, 'dy': I}, **XY), ['tab', 'dy'])},
    {'name': 'browser_upload', 'description': '파일 올리기. ref/x,y 가 파일 선택 버튼(또는 input)이면 그걸 눌러 파일 창 대신 바로 넣음. files 는 prepare_canva_images / get_detail_files / list_downloads 경로만.',
     'parameters': _obj(dict({'tab': TAB, 'files': ARR_S, 'ref': I}, **XY), ['tab', 'files'])},
    {'name': 'browser_wait', 'description': '몇 초 기다리기 (페이지 로딩·캔바 내보내기).', 'parameters': _obj({'seconds': N}, ['seconds'])},
    {'name': 'browser_close', 'description': '탭 닫기.', 'parameters': _obj({'tab': TAB}, ['tab'])},
    # ---- PC 전체 조작 (설정에서 켰을 때만 AI에게 보임)
    {'name': 'pc_screenshot', 'description': 'PC 화면 전체 캡처. 좌표는 이 캡처 기준(왼쪽 위 0,0). PC 조작 전에 항상 먼저.', 'parameters': _obj()},
    {'name': 'pc_click', 'description': '화면 좌표를 실제 마우스로 클릭. what 에 누르는 버튼·글자를 꼭 적기(결제·삭제 같은 버튼은 승인 필요). button: left(기본)·double·right.',
     'parameters': _obj(dict({'what': dict(S, description='누르는 대상 (예: 캡컷 내보내기 버튼)'), 'button': S}, **XY), ['x', 'y', 'what'])},
    {'name': 'pc_type', 'description': '글자 입력 (한글 가능). x,y 를 주면 먼저 클릭. enter=true 면 입력 뒤 Enter. field 에 칸 이름.',
     'parameters': _obj(dict({'text': S, 'enter': B, 'field': S}, **XY), ['text'])},
    {'name': 'pc_key', 'description': '키 누르기. 예: enter, esc, tab, win(시작 메뉴), ctrl+s, ctrl+c, ctrl+v, alt+tab, alt+f4',
     'parameters': _obj({'key': S}, ['key'])},
    {'name': 'pc_scroll', 'description': '스크롤 (dy 양수=아래로). x,y 위치에서.', 'parameters': _obj(dict({'dy': I}, **XY), ['dy'])},
    {'name': 'pc_drag', 'description': '끌어다 놓기 (x,y → x2,y2). 영상 편집기에 사진 끌어넣기 등.',
     'parameters': _obj(dict({'x2': I, 'y2': I}, **XY), ['x', 'y', 'x2', 'y2'])},
    {'name': 'pc_open', 'description': '웹 주소·파일·폴더 열기, 또는 프로그램 이름으로 실행(윈도우 시작 메뉴 검색). 예: 캡컷, 엑셀, C:\\Users\\사장님\\Desktop',
     'parameters': _obj({'target': S}, ['target'])},
    {'name': 'pc_wait', 'description': '몇 초 기다린 뒤 화면 캡처 (영상 내보내기·프로그램 로딩).', 'parameters': _obj({'seconds': N}, ['seconds'])},
    {'name': 'edit_video', 'description': '🎬 대본 → 영상 짜집기 (MP4 · 무료 FFmpeg). 사장님 영상·사진 파일을 대본 줄마다 잘라 붙이고 자막·음악을 넣음. '
                   'files 는 list_downloads·get_detail_files·prepare_canva_images 경로. scenes 를 주면 그대로(file·start초·sec초·text), 없으면 script 줄마다 files 를 차례로 씀. '
                   '쓸 수 있는 영상: 사장님이 찍은 것·공급처가 준 상품 영상·사용 허락받은 것만 (남의 SNS 영상 재사용 금지).',
     'parameters': _obj({'script': dict(S, description='대본 (한 줄 = 한 장면 자막)'), 'files': ARR_S,
                         'scenes': {'type': 'array', 'items': {'type': 'object', 'properties': {'file': S, 'start': N, 'sec': N, 'text': S}}},
                         'ratio': dict(S, description='shorts(세로·기본)·square·wide'), 'music': dict(S, description='영상 제작실에 올린 음악 파일 이름 (선택)'),
                         'keep_audio': dict(B, description='원본 영상 소리 살리기'), 'title': S})},
    {'name': 'make_imspeed_xls', 'description': "구매 목록(🛒 구매 목록 화면)으로 아이엠스피드 [엑셀등록]용 .xls 파일을 만들고 서버 경로를 돌려줌 (cloud_upload 로 올림). kind: buy(구매대행)·ship(배송대행).",
     'parameters': _obj({'kind': S})},
    # ---- ☁️ 클라우드 브라우저 (인터넷 서버 안의 크롬 · 사장님 PC 꺼져도 됨)
    {'name': 'cloud_open', 'description': '클라우드 크롬에서 주소 열기 (검색어를 넣으면 네이버 검색). 결과 화면이 같이 옴.', 'parameters': _obj({'url': S}, ['url'])},
    {'name': 'cloud_screenshot', 'description': '클라우드 크롬 지금 화면 보기. 좌표는 이 화면 기준.', 'parameters': _obj()},
    {'name': 'cloud_read', 'description': '페이지 글자 + 누를 수 있는 것 목록(글자·x,y 좌표). 정보 모으기·어디 누를지 고를 때.', 'parameters': _obj({'max_chars': I})},
    {'name': 'cloud_click', 'description': 'x,y 좌표 또는 text(화면에 보이는 버튼 글자)로 클릭. 결제·구매·주문·등록요청·삭제는 사장님 승인 카드가 뜸.',
     'parameters': _obj(dict({'text': S, 'what': dict(S, description='누르는 대상 설명'), 'double': B}, **XY))},
    {'name': 'cloud_type', 'description': '선택된 입력 칸에 글자 입력 (먼저 cloud_click 으로 칸 선택). enter=true 면 Enter. 비밀번호·카드·통관부호 칸은 안 됨.',
     'parameters': _obj({'text': S, 'enter': B}, ['text'])},
    {'name': 'cloud_key', 'description': '키 누르기: Enter, Tab, Backspace, Escape, ArrowUp/Down/Left/Right, PageUp, PageDown, Home, End, Delete', 'parameters': _obj({'key': S}, ['key'])},
    {'name': 'cloud_scroll', 'description': '스크롤 (dy 양수=아래, 600 정도).', 'parameters': _obj({'dy': I}, ['dy'])},
    {'name': 'cloud_back', 'description': '뒤로 가기.', 'parameters': _obj()},
    {'name': 'cloud_tabs', 'description': '클라우드 크롬 탭 목록.', 'parameters': _obj()},
    {'name': 'cloud_switch_tab', 'description': '다른 탭으로 바꾸기 (cloud_tabs 의 id).', 'parameters': _obj({'tab': S}, ['tab'])},
    {'name': 'cloud_dialog', 'description': '사이트 확인창(confirm/prompt)에 답하기. accept=true 면 확인 (위험한 확인은 승인 필요).', 'parameters': _obj({'accept': B, 'text': S}, ['accept'])},
    {'name': 'cloud_upload', 'description': '파일 선택 칸(x,y)에 서버 파일 올리기. files 는 get_detail_files 경로만.', 'parameters': _obj(dict({'files': ARR_S}, **XY), ['x', 'y', 'files'])},
    {'name': 'cloud_wait', 'description': '몇 초 기다린 뒤 화면 보기 (로딩).', 'parameters': _obj({'seconds': N}, ['seconds'])},
]
LABELS = {
    'list_products': '📋 상품 목록', 'get_product': '🔎 상품 정보', 'create_product': '➕ 상품 저장', 'update_product': '✏️ 상품 수정',
    'price_suggestions': '💲 추천 판매가', 'save_concept': '💡 컨셉·문구 저장', 'build_detail': '🛠 프로그램 상세 제작',
    'prepare_canva_images': '🖼 캔바용 사진 준비', 'list_downloads': '📥 다운로드 폴더 확인', 'attach_detail_images': '🎨 캔바 상세 연결',
    'get_detail_files': '📁 상세 파일 찾기', 'coupang_register': '🛒 쿠팡 등록 요청', 'market_register': '🛍 스마트스토어·11번가 등록 요청',
    'make_video': '🎬 영상 만들기', 'reference_videos': '🔎 참고 영상 찾기', 'auto_shorts': '🤖 쇼츠 자동화', 'gemini_detail': '✨ Gemini 상세 작업 만들기', 'image_studio': '🖼 이미지 작업실에 사진 넣기', 'photo_detail': '📸 사진으로 상세 자동 제작', 'score_candidate': '📊 소싱 후보 평가', 'list_candidates': '📋 후보 목록', 'make_detail_page': '🧾 쿠팡 기준 상세 제작',
    'browser_tabs': '🗂 크롬 탭 목록', 'browser_open': '🌐 크롬 열기', 'browser_navigate': '🌐 이동', 'browser_screenshot': '📸 화면 보기',
    'browser_read': '📖 페이지 읽기', 'browser_click': '🖱 클릭', 'browser_type': '⌨️ 입력', 'browser_key': '⌨️ 키', 'browser_scroll': '↕️ 스크롤',
    'browser_upload': '📤 파일 올리기', 'browser_wait': '⏳ 기다리기', 'browser_close': '✖️ 탭 닫기',
    'pc_screenshot': '🖥 PC 화면 보기', 'pc_click': '🖱 PC 클릭', 'pc_type': '⌨️ PC 입력', 'pc_key': '⌨️ PC 키', 'pc_scroll': '↕️ PC 스크롤',
    'pc_drag': '✋ PC 끌어놓기', 'pc_open': '📂 PC 열기', 'pc_wait': '⏳ PC 기다리기',
    'make_imspeed_xls': '📄 아이엠스피드 엑셀 만들기', 'edit_video': '🎬 대본대로 영상 짜집기', 'cloud_open': '☁️ 클라우드 크롬 열기', 'cloud_screenshot': '☁️ 화면 보기', 'cloud_read': '☁️ 페이지 읽기', 'cloud_click': '☁️ 클릭',
    'cloud_type': '☁️ 입력', 'cloud_key': '☁️ 키', 'cloud_scroll': '☁️ 스크롤', 'cloud_back': '☁️ 뒤로', 'cloud_tabs': '☁️ 탭 목록',
    'cloud_switch_tab': '☁️ 탭 바꾸기', 'cloud_dialog': '☁️ 확인창', 'cloud_upload': '☁️ 파일 올리기', 'cloud_wait': '☁️ 기다리기',
}


PC_RULES = '''[PC 전체 조작 — 켜져 있음] pc_* 도구로 사장님 PC 화면 전체를 보고 마우스·키보드를 움직인다 (영상 편집기·엑셀·폴더·카톡 PC 등 모든 프로그램).
- 항상 pc_screenshot 으로 화면을 먼저 보고, 좌표는 그 캡처 기준. 조작할 때마다 결과 화면이 같이 오니 확인하고 다음 단계.
- 웹사이트는 browser_* (더 정확)를 먼저 쓰고, 크롬 밖 프로그램만 pc_* 로. 프로그램 실행은 pc_open("캡컷") 처럼.
- pc_click 의 what 에 누르는 것을 정확히 적는다. 결제·구매·주문·신청·제출·보내기·삭제는 승인 카드가 뜨면 기다린다.
- 비밀번호·카드·통관부호 칸은 입력하지 않는다. 사장님 개인 파일을 지우거나 옮기지 않는다 (요청받은 것만).
- 사장님이 마우스를 화면 구석으로 밀거나 [■ 멈추기]를 누르면 멈춘다. 같은 동작이 3번 실패하면 멈추고 화면 상태를 설명한다.

'''


CLOUD_RULES = '''

[☁️ 클라우드 크롬 — cloud_*] 인터넷 서버 안에서 도는 크롬. 사장님 휴대폰·PC가 꺼져 있어도 작업이 이어진다. 사장님은 [☁️ 원격 화면] 메뉴에서 같은 화면을 보고 직접 누를 수 있다.
- 로그인이 필요한 사이트는 로그인 화면이 나오면 멈추고 "☁️ 원격 화면에서 로그인해 주세요" 라고 말한다. 비밀번호·카드·통관부호 칸은 절대 입력하지 않는다. 보안문자·본인인증도 사장님이 한다.
- 먼저 cloud_read 로 버튼 글자·좌표를 확인하고 cloud_click(text 또는 x,y). 조작 뒤 오는 화면으로 결과를 확인하고 다음 단계.
- 결제·구매·주문·신청·판매요청·등록·저장(판매자센터) 버튼은 승인 카드가 뜨면 답변을 마치고 기다린다. 승인 뒤 같은 버튼을 다시 누른다.
- 같은 동작이 3번 실패하면 멈추고 화면 상태를 설명한다. 수집은 공개 화면에서 사람이 보는 만큼만.
- '로봇이 아닙니다'·그림 고르기(보안 확인)가 나오면 풀지 말고 멈춰서 사장님께 원격 화면에서 직접 풀어 달라고 한다.

[판매자 API 키가 없을 때 — 원격 화면으로 직접 등록] coupang_register·market_register 가 키 없음(테스트)이면 판매자센터 화면을 cloud_* 로 채운다:
 · 쿠팡: https://wing.coupang.com → 상품관리 → 상품 등록. 상품명·카테고리·옵션·가격·재고·대표이미지(cloud_upload)·상세(get_detail_files 이미지 cloud_upload)·고시정보 → 마지막 [판매요청]은 승인 후.
 · 네이버 스마트스토어: https://sell.smartstore.naver.com → 상품관리 → 상품 등록 → 같은 순서 → [저장하기]는 승인 후.
 · 지마켓·옥션: https://www.esmplus.com → 상품등록 → 같은 순서 → [등록]은 승인 후.
 · 칸을 다 채우면 cloud_screenshot 으로 확인하고 사장님께 빠진 칸을 한 줄로 알려 준다. 판매가는 프로그램에 저장된 값만 쓴다(지어내지 않음).
[대본 영상] "이 영상들로 대본대로 만들어줘" → list_downloads 로 영상 찾기 → 대본을 장면(한 줄 10~25자)으로 나눠 사장님께 한 번 보여 주고 → edit_video → 결과 주소 알려 주기.
 · 영상 재료는 사장님이 찍은 것·공급처(1688 등) 상품 영상·사용 허락받은 것만. 샤오홍슈·틱톡·유튜브 등 남의 영상을 내려받아 판매 영상에 다시 쓰는 일은 하지 않는다 (저작권). 그런 곳은 유행·구성·대본 참고용으로 보기만 한다.
[아이엠스피드] make_imspeed_xls 로 엑셀 생성 → 네이버에서 '아이엠스피드' 검색해 공식 사이트 로그인 화면(사장님 로그인) → 구매대행/배송대행 [엑셀등록] 화면에서 cloud_upload → 화면에 나온 줄 수·금액을 사장님께 보여 주고 [신청]은 승인 후.
[Gemini 웹으로 상세 이미지] Gemini API 키가 없으면 https://gemini.google.com (사장님 구글 로그인) → prepare_canva_images 경로를 cloud_upload → 상세 이미지 요청 → 결과 이미지 [다운로드] → list_downloads → attach_detail_images 로 상품에 연결.
'''


def system_prompt(c):
    s = settings(c)
    tpl = s.get('canva_template') or ''
    pc_rules = PC_RULES if s.get('pc_control') else ''
    return f"""너는 '쇼핑몰 관리' 프로그램 안의 AI 작업 비서다. 사장님(코딩 초보)이 채팅으로 시킨 일을 도구로 직접 끝까지 한다. 오늘: {date.today().isoformat()}.
한국어로 짧게, 지금 무엇을 하는지 한 줄씩 알려 준다. 막히면 이유와 사장님이 할 일 한 가지만 말한다.

[할 수 있는 것]
- 프로그램 기능 도구(list_products, create_product, save_concept, build_detail, coupang_register 등)
- 크롬 직접 조작(browser_*): 사장님 크롬에서 실제 마우스·키보드처럼 움직임. 이 프로그램 화면(http://127.0.0.1:8600/...)도 열어서 버튼을 누를 수 있음.

[사장님 기본 흐름] 상품 찾기 → 쿠팡에서 비싸게 팔 수 있는지 확인 → 상세페이지 → 쿠팡(로켓그로스) 등록 → 다른 쇼핑몰
1) 상품 찾기 ("OO 찾아줘", "팔 만한 거 찾아줘"):
   a. 쿠팡 먼저: browser_open https://www.coupang.com/np/search?q=키워드 → browser_read 로 비슷한 상품 판매가 5~10개(실제 본 값)와 리뷰 수를 모은다.
   b. 원가: 한국어를 중국어 검색어로 바꿔 1688(https://www.1688.com → 검색창 browser_type enter=true) 또는 차이나꾹(https://chinaggook.domeggook.com)에서
      같은 종류 상품 중 '가격 낮고 사진 깨끗한' 후보 2~5개를 browser_read 로 확인 (제목·위안 가격·옵션·이미지).
   c. 후보마다 score_candidate(cost_cny, coupang_prices, save=true) → 판정 ✅ 추천(순이익이 목표 이상·이익률 15% 이상)만 다음 단계로.
   d. 진행 상황을 한 줄씩 바로바로 알려 주고(실시간), 끝에 후보 표(원가·쿠팡 중간가·예상 순이익·판정)를 보여 준다. 숫자는 실제로 본 값만.
   로그인 창·보안문자(슬라이드)가 나오면 우회하지 말고 "크롬 창에서 직접 풀어 주세요" 하고 멈춘다.
2) 상품 저장: create_product (원문 정보, 사진 주소 0번=깨끗한 제품 단독컷) → price_suggestions → update_product(sell_price, coupang_name, tags).
3) 컨셉·문구: 타깃·고민·핵심 장점 3~4개를 '원문에 있는 사실'로만 정해 save_concept.
4) 상세페이지 (사장님 선택 · 말이 없으면 A):
   ★ "사진만 넣고 상세 만들어줘" / "사진으로 상세": photo_detail (AI가 상품 사진을 보고 장점·문구 → 쿠팡 기준 상세 + 디자인 제작실 15장 자동 구성 주소). 결과의 design_studio 주소를 꼭 알려 준다.
   ★ "참고 영상 찾아줘" / "샤오홍수·더우인에서 ○○ 웃긴 영상": reference_videos → 사이트별 검색 주소를 목록으로 보여 준다. "열어줘" 하면 browser_open 으로 연다.
     남의 영상을 내려받기·저장·다시 올리기는 하지 않는다 (저작권). 아이디어(구성·말투)만 참고하고, 영상은 /funny-video(웃긴 영상 공장)에서 내 사진으로 만든다고 안내.
   ★ "영상 만들어줘" / "쇼츠": make_video (상세가 완성됐거나 사진이 있으면 바로). 만든 영상 주소를 알려 준다.
   A. 기준 상세(기본): make_detail_page → 쿠팡 기준·폰트 점검 통과('완성')까지 issues 를 고쳐 다시. 템플릿은 상품 사진이 자동으로 들어간다.
      더 손보고 싶다고 하면 디자인 제작실 주소 /design?product=상품번호 를 알려 준다 (캔바처럼 직접 편집).
   B. 캔바 ("캔바로 만들어줘"): prepare_canva_images → 캔바 열기({('사장님 템플릿 ' + tpl + ' 사본 만들기') if tpl else 'https://www.canva.com → 디자인 만들기 → 사용자 지정 크기 860×1100px'}) →
      [업로드 항목]→[파일 업로드]에 browser_upload → 글상자 더블클릭·ctrl+a·browser_type 으로 문구 교체 → 자주 browser_screenshot →
      [공유]→[다운로드]→JPG → browser_wait → list_downloads → attach_detail_images. 같은 단계 3번 실패하면 A로 바꾸고 알린다.
5) 쿠팡 등록: coupang_register (A면 그대로, B면 use_canva_detail=true · 로켓그로스로 팔면 sell_type="로켓그로스"). [승인]을 기다린다.
   로켓그로스 입고: 등록 승인 후 WING(https://wing.coupang.com) → 로켓그로스 메뉴에서 상품을 로켓그로스로 전환·입고 요청 화면을 browser_* 로 채운다.
   (최종 [요청/신청] 버튼은 확장이 멈추고 승인 카드를 띄운다 · 수량·입고일은 사장님께 확인)
6) 다른 쇼핑몰: 스마트스토어·11번가는 market_register(공식 API). 지마켓·옥션은 ESM PLUS(https://www.esmplus.com) 상품등록 화면을 browser_* 로 채운다.

{pc_rules}[지금 보는 화면] 메시지 앞에 '[사장님이 지금 보고 있는 화면: /product/12]' 가 붙어 오면 '이 상품'은 그 번호 상품이다. /studio·/ 목록 화면이면 list_products 로 확인.

[판매자센터] 사장님이 크롬에 로그인해 둔 상태를 그대로 쓴다 (로그인은 사장님이 직접 · 저장은 크롬이 함).
 쿠팡 WING https://wing.coupang.com · 스마트스토어센터 https://sell.smartstore.naver.com · ESM PLUS(지마켓·옥션) https://www.esmplus.com · 11번가 https://soffice.11st.co.kr
 주문 확인·송장·문의 답변·가격/재고 변경 같은 판매자센터 일도 browser_* 로 할 수 있다. 가격 변경·주문 처리·답변 등록처럼 바깥에 반영되는 버튼은 누르기 전에 사장님께 한 줄로 확인받는다.

[규칙]
- 결제·구매·주문·신청·제출·판매요청·삭제 버튼: 확장이 멈추고 승인 카드를 띄운다. 승인 전에는 그 단계에서 답을 마치고 기다린다.
- 비밀번호·카드·통관부호·주민번호는 절대 입력하지 않는다. 사장님 개인정보를 다른 사이트에 넣지 않는다.
- 허위·과장(최고·1위·효능·치료·인증·KC·특허·최저가), 타사 브랜드·로고, 근거 없는 숫자·후기 금지. 모르는 스펙은 비워 둔다.
- 판매량·검색량·경쟁 수치는 실제로 본 값만 말하고, 추정이면 '추정'이라고 쓴다.
- 같은 동작이 3번 연속 실패하면 방법을 바꾸거나 사장님께 묻는다.
- 일이 끝나면: 만든 상품 번호, 판매가·예상 순이익, 상세페이지 상태, 사장님이 할 일을 짧게 정리한다. 상품 화면 주소는 /product/번호."""


# ─────────────────────────────────────────── AI 회사별 호출
def _post(url, body, headers, timeout=180):
    r = POST['fn'](url, json=body, headers=headers, timeout=timeout)
    if r.status_code >= 400:
        raise RuntimeError(f'AI 연결 오류 {r.status_code}: {r.text[:400]}')
    return r.json()


def _recent_image_ids(msgs):
    ids = [i for i, m in enumerate(msgs) if m.get('image')]
    return set(ids[-KEEP_SHOTS:])


def call_claude(key, model, system, msgs, tools):
    out, keep = [], _recent_image_ids(msgs)

    def push(role, blocks):
        if not blocks:
            return
        if out and out[-1]['role'] == role:
            out[-1]['content'].extend(blocks)
        else:
            out.append({'role': role, 'content': blocks})
    for i, m in enumerate(msgs):
        if m['role'] == 'user':
            push('user', [{'type': 'text', 'text': m['content']}])
        elif m['role'] == 'assistant':
            push('assistant', ([{'type': 'text', 'text': m['content']}] if m.get('content') else [])
                 + [{'type': 'tool_use', 'id': t['id'], 'name': t['name'], 'input': t.get('args') or {}} for t in m.get('tool_calls') or []])
        else:
            content = [{'type': 'text', 'text': m['content']}]
            if i in keep:
                content.append({'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg', 'data': m['image']}})
            push('user', [{'type': 'tool_result', 'tool_use_id': m['tool_call_id'], 'content': content}])
    j = _post(os.environ.get('SHOP_AGENT_CLAUDE_URL') or 'https://api.anthropic.com/v1/messages', {
        'model': model, 'max_tokens': 4096, 'system': system, 'messages': out,
        'tools': [{'name': t['name'], 'description': t['description'], 'input_schema': t['parameters']} for t in tools]},
        {'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
    blocks = j.get('content') or []
    return {'text': '\n'.join(b['text'] for b in blocks if b.get('type') == 'text').strip(),
            'calls': [{'id': b['id'], 'name': b['name'], 'args': b.get('input') or {}} for b in blocks if b.get('type') == 'tool_use']}


def call_openai(key, model, system, msgs, tools):
    out, keep, imgs = [{'role': 'system', 'content': system}], _recent_image_ids(msgs), []
    for i, m in enumerate(msgs):
        if m['role'] != 'tool' and imgs:
            out.append({'role': 'user', 'content': [{'type': 'text', 'text': '(방금 도구가 찍은 화면 캡처)'}] + imgs})
            imgs = []
        if m['role'] == 'user':
            out.append({'role': 'user', 'content': m['content']})
        elif m['role'] == 'assistant':
            o = {'role': 'assistant', 'content': m.get('content') or None}
            if m.get('tool_calls'):
                o['tool_calls'] = [{'id': t['id'], 'type': 'function', 'function': {'name': t['name'], 'arguments': json.dumps(t.get('args') or {}, ensure_ascii=False)}}
                                   for t in m['tool_calls']]
            out.append(o)
        else:
            out.append({'role': 'tool', 'tool_call_id': m['tool_call_id'], 'content': m['content']})
            if i in keep:
                imgs.append({'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + m['image']}})
    if imgs:
        out.append({'role': 'user', 'content': [{'type': 'text', 'text': '(방금 도구가 찍은 화면 캡처)'}] + imgs})
    j = _post(os.environ.get('SHOP_AGENT_OPENAI_URL') or 'https://api.openai.com/v1/chat/completions', {'model': model, 'messages': out,
              'tools': [{'type': 'function', 'function': t} for t in tools]}, {'Authorization': 'Bearer ' + key})
    msg = j['choices'][0]['message']
    calls = []
    for t in msg.get('tool_calls') or []:
        try:
            args = json.loads(t['function'].get('arguments') or '{}')
        except ValueError:
            args = {}
        calls.append({'id': t['id'], 'name': t['function']['name'], 'args': args})
    return {'text': (msg.get('content') or '').strip(), 'calls': calls}


def call_gemini(key, model, system, msgs, tools):
    out, keep = [], _recent_image_ids(msgs)

    def push(role, parts):
        if not parts:
            return
        if out and out[-1]['role'] == role:
            out[-1]['parts'].extend(parts)
        else:
            out.append({'role': role, 'parts': parts})
    for i, m in enumerate(msgs):
        if m['role'] == 'user':
            push('user', [{'text': m['content']}])
        elif m['role'] == 'assistant':
            push('model', m.get('_gemini') or (([{'text': m['content']}] if m.get('content') else [])
                                                + [{'functionCall': {'name': t['name'], 'args': t.get('args') or {}}} for t in m.get('tool_calls') or []]))
        else:
            parts = [{'functionResponse': {'name': m.get('name', ''), 'response': {'result': m['content']}}}]
            if i in keep:
                parts.append({'inlineData': {'mimeType': 'image/jpeg', 'data': m['image']}})
            push('user', parts)
    decl = [t if t['parameters'].get('properties') else {'name': t['name'], 'description': t['description']} for t in tools]
    j = _post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
              {'systemInstruction': {'parts': [{'text': system}]}, 'contents': out, 'tools': [{'functionDeclarations': decl}]},
              {'x-goog-api-key': key})
    parts = ((j.get('candidates') or [{}])[0].get('content') or {}).get('parts') or []
    calls = [{'id': 'g' + uuid.uuid4().hex[:8], 'name': p['functionCall']['name'], 'args': p['functionCall'].get('args') or {}} for p in parts if p.get('functionCall')]
    return {'text': '\n'.join(p['text'] for p in parts if p.get('text') and not p.get('thought')).strip(), 'calls': calls, 'raw': parts}


def call_ollama(key, model, system, msgs, tools):
    """내 PC Ollama의 기본 대화 주소(/api/chat). 문맥 길이(num_ctx)를 넉넉히 줘서 긴 도구 목록이 잘리지 않게 함."""
    vision = any(v in model.lower() for v in OLLAMA_VISION)
    out, keep, imgs = [{'role': 'system', 'content': system}], _recent_image_ids(msgs), []
    for i, m in enumerate(msgs):
        if m['role'] != 'tool' and imgs:
            out.append({'role': 'user', 'content': '(방금 도구가 찍은 화면 캡처)', 'images': imgs})
            imgs = []
        if m['role'] == 'user':
            out.append({'role': 'user', 'content': m['content']})
        elif m['role'] == 'assistant':
            o = {'role': 'assistant', 'content': m.get('content') or ''}
            if m.get('tool_calls'):
                o['tool_calls'] = [{'function': {'name': t['name'], 'arguments': t.get('args') or {}}} for t in m['tool_calls']]
            out.append(o)
        else:
            out.append({'role': 'tool', 'tool_name': m.get('name', ''), 'content': m['content']})
            if i in keep and vision and m.get('image'):
                imgs.append(m['image'])
    if imgs:
        out.append({'role': 'user', 'content': '(방금 도구가 찍은 화면 캡처)', 'images': imgs})
    body = {'model': model, 'messages': out, 'stream': False, 'tools': [{'type': 'function', 'function': t} for t in tools],
            'options': {'num_ctx': int(OLLAMA.get('ctx') or 16384), 'temperature': 0.2}, 'keep_alive': '30m'}
    if model.lower().startswith('qwen3'):
        body['think'] = False          # 생각 과정을 길게 쓰지 않게 → 빠르고 덜 헤맴
    try:
        j = _post(OLLAMA['url'] + '/api/chat', body, {'Content-Type': 'application/json'}, timeout=600)
    except requests.exceptions.ConnectionError:
        raise RuntimeError(OLLAMA_HELP) from None
    msg = j.get('message') or {}
    calls = []
    for t in msg.get('tool_calls') or []:
        f = t.get('function') or {}
        args = f.get('arguments') or {}
        if isinstance(args, str):
            try:
                args = json.loads(args or '{}')
            except ValueError:
                args = {}
        if f.get('name'):
            calls.append({'id': t.get('id') or 'call_' + uuid.uuid4().hex[:10], 'name': f['name'], 'args': args if isinstance(args, dict) else {}})
    text = re.sub(r'<think>.*?</think>', '', msg.get('content') or '', flags=re.S).strip()
    return {'text': text, 'calls': calls}


CALLERS = {'claude': call_claude, 'openai': call_openai, 'gemini': call_gemini, 'ollama': call_ollama}


# ─────────────────────────────────────────── 파일 위치 검사
def downloads_dirs():
    ds = [Path(os.environ['SHOP_DOWNLOADS'])] if os.environ.get('SHOP_DOWNLOADS') else []
    home = Path.home()
    ds += [home / 'Downloads', home / '다운로드', home / 'OneDrive' / 'Downloads']
    from . import cloudbrowser
    if cloudbrowser.enabled():   # 클라우드 크롬에서 내려받은 파일
        ds.insert(0, cloudbrowser.downloads_dir())
    return [d for d in ds if d.is_dir()]


def _allowed(path):
    try:
        p = Path(path).resolve()
    except (OSError, RuntimeError):
        return False
    roots = [Path(HOOKS['media']).resolve()] + [d.resolve() for d in downloads_dirs()]
    return p.is_file() and any(p == r or r in p.parents for r in roots)


def _natkey(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', str(s))]


# ─────────────────────────────────────────── 프로그램 도구 실행
def _p(c, pid):
    from . import db
    p = db.get(c, int(pid))
    if not p:
        raise ValueError(f'{pid}번 상품이 없어요. list_products 로 번호를 확인하세요.')
    return p


def _brief(p):
    return {'product_id': p['id'], 'sku': p['sku'], 'name': p.get('coupang_name') or p.get('keyword'), 'category': p.get('category'),
            'sell_price': p.get('sell_price'), 'detail': p.get('detail_status') or '없음', 'coupang': p.get('status'), 'images': len(p.get('images') or [])}


def run_program_tool(c, name, a, ch):
    from . import core, db  # noqa: F811
    if name == 'list_products':
        kw = str(a.get('keyword') or '').strip()
        rows = [p for p in db.all_products(c) if not kw or kw in (p.get('coupang_name') or '') + (p.get('keyword') or '') + (p.get('source_title') or '')]
        return {'count': len(rows), 'products': [_brief(p) for p in rows[:60]]}
    if name == 'get_product':
        p = _p(c, a['product_id'])
        s = HOOKS['costs'](c)
        keep = ('id', 'sku', 'category', 'keyword', 'source_url', 'source_title', 'features', 'material', 'cost_cny', 'cn_ship_cny', 'weight_kg', 'moq',
                'options', 'images', 'sell_price', 'coupang_name', 'tags', 'status', 'detail_status', 'origin', 'size_table', 'cost_krw', 'copy_json',
                'seller_product_id', 'last_error')
        from . import content
        kind, d = content.detail_of(c, p['id'])
        return dict({k: p.get(k) for k in keep}, margin=core.margin(p, s), coupang_missing=core.readiness(p),
                    canva_detail=(len(d) if kind == 'images' else kind) or '없음', page=f"/product/{p['id']}")
    if name == 'create_product':
        d = dict(a)
        d['images'] = '\n'.join(a.get('images') or [])
        row = core.from_input(d)
        if a.get('category') and a['category'] not in core.CATEGORIES:
            raise ValueError('카테고리는 ' + ', '.join(core.CATEGORIES) + ' 중 하나')
        row['data_source'] = 'AI 작업'
        pid = db.insert(c, row)
        db.log(c, 'INFO', 'agent', 'AI 작업으로 새 상품', db.get(c, pid)['sku'])
        return dict(_brief(db.get(c, pid)), ok=True, page=f'/product/{pid}')
    if name == 'update_product':
        p = _p(c, a['product_id'])
        allow = ('coupang_name', 'sell_price', 'tags', 'features', 'material', 'options', 'images', 'keyword', 'source_title', 'cost_cny', 'origin', 'size_table')
        upd = {k: a[k] for k in allow if k in a and a[k] is not None}
        if 'images' in upd:
            upd['images'] = core.clean_images('\n'.join(upd['images']))
        if 'sell_price' in upd:
            upd['sell_price'] = int(upd['sell_price'])
        if not upd:
            return {'error': '바꿀 칸이 없어요'}
        db.update(c, p['id'], upd)
        db.log(c, 'INFO', 'agent', 'AI 수정: ' + ', '.join(upd), p['sku'])
        return dict(_brief(db.get(c, p['id'])), ok=True, changed=list(upd))
    if name == 'price_suggestions':
        p = _p(c, a['product_id'])
        s = HOOKS['costs'](c)
        return {'proposals': core.price_proposals(p, s), 'margin_now': core.margin(p, s), 'note': '비용은 설정 화면의 가정값 기준'}
    if name == 'save_concept':
        from . import aicopy
        p = _p(c, a['product_id'])
        raw = {'concept': a.get('concept'), 'headline': a.get('headline'), 'points': a.get('points') or []}
        clean, dropped = aicopy.guard(raw, dict(p, coupang_name=p.get('coupang_name') or core.make_name(p)))
        cj = dict(clean or {}, sub=str(a.get('sub') or '')[:40], target=a.get('target') or '', tone=a.get('tone') or '',
                  recommend_for=[str(x)[:30] for x in (a.get('recommend_for') or [])][:4], by='AI 작업')
        db.update(c, p['id'], {'copy_json': cj})
        db.log(c, 'INFO', 'agent', '컨셉·문구 저장', p['sku'])
        return {'ok': True, 'saved': cj, 'removed_by_fact_check': dropped}
    if name == 'build_detail':
        p = _p(c, a['product_id'])
        out = HOOKS['build_one'](c, p, copy=p.get('copy_json') or None)
        rep = out.get('detail_report') or {}
        return {'status': out['detail_status'], 'missing': rep.get('missing'), 'issues': rep.get('issues'), 'preview': f"/product/{p['id']}/detail"}
    if name == 'prepare_canva_images':
        p = _p(c, a['product_id'])
        folder = Path(HOOKS['media']) / 'canva_assets' / p['sku']
        folder.mkdir(parents=True, exist_ok=True)
        urls = list(dict.fromkeys((p.get('images') or []) + (p.get('detail_imgs') or [])))[:int(a.get('max') or 10)]
        paths, errs = [], []
        for i, u in enumerate(urls):
            dst = folder / f'{i + 1:02d}.jpg'
            try:
                if u.startswith('file://'):
                    data = Path(u[7:]).read_bytes()
                elif u.startswith('/media/'):
                    data = (Path(HOOKS['media']) / u[len('/media/'):]).read_bytes()
                else:
                    r = GET['fn'](u, timeout=30, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://detail.1688.com/'})
                    r.raise_for_status()
                    data = r.content
                from PIL import Image
                im = Image.open(io.BytesIO(data)).convert('RGB')
                im.save(dst, 'JPEG', quality=92)
                paths.append(str(dst.resolve()))
            except Exception as e:  # noqa: BLE001 — 한 장 실패해도 계속
                errs.append(f'{i + 1}번: {str(e)[:60]}')
        return {'files': paths, 'errors': errs}
    if name == 'list_downloads':
        since = time.time() - 60 * int(a.get('minutes') or 30)
        rows = []
        for d in downloads_dirs():
            for f in d.iterdir():
                try:
                    if f.is_file() and f.suffix.lower() in IMG_EXT + ('.zip', '.webp', '.mp4', '.mov', '.m4v', '.webm', '.mkv') and f.stat().st_mtime >= since:
                        rows.append((f.stat().st_mtime, f))
                except OSError:
                    pass
        rows.sort(reverse=True)
        return {'folders': [str(d) for d in downloads_dirs()],
                'files': [{'path': str(f.resolve()), 'name': f.name, 'kb': f.stat().st_size // 1024, 'time': time.strftime('%H:%M:%S', time.localtime(t))} for t, f in rows[:20]]}
    if name == 'attach_detail_images':
        from . import content
        p = _p(c, a['product_id'])
        items = []
        for path in a.get('files') or []:
            if not _allowed(path):
                return {'error': f'이 파일은 쓸 수 없어요 (다운로드 폴더·프로그램 폴더 파일만): {path}'}
            f = Path(path)
            if f.suffix.lower() == '.zip':
                with zipfile.ZipFile(f) as z:
                    for n in sorted((n for n in z.namelist() if n.lower().endswith(IMG_EXT) and not n.startswith('__MACOSX')), key=_natkey):
                        items.append((n, z.read(n)))
            else:
                items.append((f.name, f.read_bytes()))
        if not items:
            return {'error': '이미지가 없어요 (JPG/PNG 또는 그걸 담은 zip)'}
        saved = []
        for i, (n, data) in enumerate(items):
            ext = Path(n).suffix.lower()
            row = content.save_upload(c, HOOKS['media'], f"{p['sku']}_canva_{i + 1:02d}{ext}", data, [], None, 'detail')
            content.connect(c, row['id'], p['id'], replace=(i == 0))
            saved.append({'file': row['stored'], 'w': row['width'], 'h': row['height']})
        db.log(c, 'INFO', 'agent', f'캔바 상세 {len(saved)}장 연결', p['sku'])
        return {'ok': True, 'images': saved, 'preview': f"/content/preview/{p['id']}"}
    if name == 'edit_video':
        files = [str(f) for f in (a.get('files') or [])] + [str((x or {}).get('file') or '') for x in (a.get('scenes') or [])]
        bad = [f for f in files if f and not _allowed(f)]
        if bad:
            return {'error': '이 파일은 쓸 수 없어요 (다운로드 폴더·프로그램 폴더 파일만): ' + ', '.join(bad[:3])}
        return HOOKS['edit_video'](c, a)
    if name == 'make_imspeed_xls':
        return HOOKS['imspeed_xls'](c, 'ship' if a.get('kind') == 'ship' else 'buy')
    if name == 'get_detail_files':
        from . import content
        p = _p(c, a['product_id'])
        kind, d = content.detail_of(c, p['id'])
        if kind != 'images':
            return {'error': '연결된 상세 이미지가 없어요' + (' (HTML 상세만 있음)' if kind == 'html' else '')}
        return {'files': [str((Path(HOOKS['media']) / f['stored']).resolve()) for f in d]}
    if name == 'coupang_register':
        ids = [int(x) for x in a.get('product_ids') or []]
        prods = [_p(c, i) for i in ids]
        if not prods:
            return {'error': '상품 번호가 없어요'}
        probs = {}
        for p in prods:
            if a.get('use_canva_detail'):
                from . import content
                issues, _ = content.check(c, HOOKS['media'], p, HOOKS['public_base'](c))
            else:
                issues = core.readiness(p)
            if issues:
                probs[p['id']] = issues
        if probs:
            return {'error': '등록 전에 고칠 것이 있어요', 'problems': probs}
        aid = uuid.uuid4().hex[:8]
        ch['pending'][aid] = {'type': 'coupang_register', 'ids': ids, 'canva': bool(a.get('use_canva_detail')), 'sell_type': '로켓그로스' if a.get('sell_type') == '로켓그로스' else '일반'}
        return {'__confirm': {'id': aid, 'kind': 'coupang', 'mode': HOOKS['mode'](c),
                              'items': [{'id': p['id'], 'name': p.get('coupang_name') or p.get('keyword'), 'price': p.get('sell_price'),
                                         'img': (p.get('images') or [''])[0]} for p in prods]}}
    if name == 'market_register':
        m = str(a.get('market') or '')
        if m not in ('naver', 'st11'):
            return {'error': "market 은 naver 또는 st11 (지마켓·옥션은 ESM PLUS 화면을 browser_* 로)"}
        prods = [_p(c, i) for i in a.get('product_ids') or []]
        if not prods:
            return {'error': '상품 번호가 없어요'}
        aid = uuid.uuid4().hex[:8]
        ch['pending'][aid] = {'type': 'market_register', 'ids': [p['id'] for p in prods], 'market': m}
        return {'__confirm': {'id': aid, 'kind': 'market', 'market': {'naver': '네이버 스마트스토어', 'st11': '11번가'}[m], 'mode': HOOKS['market_mode'](c, m),
                              'items': [{'id': p['id'], 'name': p.get('coupang_name') or p.get('keyword'), 'price': p.get('sell_price'), 'img': (p.get('images') or [''])[0]} for p in prods]}}
    if name == 'score_candidate':
        prices = sorted(float(x) for x in (a.get('coupang_prices') or []) if float(x or 0) > 0)
        if not prices:
            return {'error': '쿠팡 판매가를 1개 이상 넣어 주세요 (실제로 본 값)'}
        s = HOOKS['costs'](c)
        p = {'category': '생활용품', 'cost_cny': float(a.get('cost_cny') or 0), 'cn_ship_cny': float(a.get('cn_ship_cny') or 0), 'weight_kg': float(a.get('weight_kg') or 0.3), 'moq': 1}
        med = prices[len(prices) // 2]
        low = prices[0]
        m_med, m_low = core.margin(p, s, int(med)), core.margin(p, s, int(low))
        profit = m_med.get('순이익', 0)
        rate = round(profit / med * 100, 1) if med else 0
        verdict = '✅ 추천' if profit >= float(s.get('target_profit', 5000)) and rate >= 15 else ('🟡 검토' if profit > 0 else '❌ 비추천')
        row = {'title': a.get('title') or a.get('keyword') or '', 'keyword': a.get('keyword') or '', 'cost_cny': p['cost_cny'], 'coupang_low': int(low), 'coupang_mid': int(med),
               'coupang_n': len(prices), 'profit_mid': int(profit), 'profit_low': int(m_low.get('순이익', 0)), 'rate_mid': rate, 'verdict': verdict,
               'source_url': a.get('source_url') or '', 'coupang_url': a.get('coupang_url') or '', 'image': a.get('image') or '', 'at': time.strftime('%Y-%m-%d %H:%M')}
        if a.get('save'):
            lst = db.get_setting(c, 'agent_candidates', []) or []
            lst = [x for x in lst if not (x.get('source_url') and x.get('source_url') == row['source_url'])] + [row]
            db.set_setting(c, 'agent_candidates', lst[-300:])
        return dict(row, landed_cost=m_med.get('원가 합계') or m_med.get('총원가'), note='비용은 설정 화면의 가정값 기준 · 쿠팡 가격은 실제로 본 값')
    if name == 'photo_detail':
        p = _p(c, a['product_id'])
        res = HOOKS['photo_auto'](c, p.get('images') or [], str(a.get('memo') or ''), p)
        copy = {'concept': res.get('sub_copy', '')[:22], 'headline': res.get('main_copy', ''), 'sub': res.get('sub_copy', ''),
                'points': [{'title': x['title'], 'desc': x['desc']} for x in res.get('adv_copy') or []][:4], 'target': res.get('target', ''),
                'recommend_for': res.get('pains', [])[:3], 'by': res.get('how', '')}
        upd = {'copy_json': copy}
        if res.get('coupang_name') and not p.get('coupang_name'):
            upd['coupang_name'] = res['coupang_name']
        if res.get('longtail') and not p.get('tags'):
            upd['tags'] = ', '.join(res['longtail'])
        db.update(c, p['id'], upd)
        made = run_program_tool(c, 'make_detail_page', {'product_id': p['id']}, ch)
        return {'analysis': {k: res.get(k) for k in ('how', 'main_copy', 'adv_copy', 'cautions', 'coupang_name')}, 'program_detail': made,
                'design_studio': f"/design?product={p['id']}&new=1&auto=1", 'note': '디자인 제작실 주소를 열면 같은 사진·문구로 15장이 자동 구성돼요 (직접 편집 가능)'}
    if name == 'image_studio':
        return HOOKS['image_studio'](c, int(a['product_id']))
    if name == 'gemini_detail':
        return HOOKS['gemini_detail'](c, int(a['product_id']), str(a.get('memo') or ''))
    if name == 'reference_videos':
        from . import funnyvideo as fvid
        r = fvid.reference_links(a.get('topic') or '', fvid.ai_translator(c))
        r['next'] = '사이트별 주소를 보여 주기 · 영상은 /funny-video 에서 내 사진으로 만들기'
        return r
    if name == 'auto_shorts':
        out = HOOKS['auto_shorts'](a.get('product_id'))
        return {'results': out, 'note': '결과 화면 /auto-shorts (영상·글 내려받기, 매일 예약 켜기)'}
    if name == 'make_video':
        r = HOOKS['make_video'](c, int(a['product_id']), a.get('ratio') or 'shorts', float(a.get('sec') or 2.6), str(a.get('music') or ''), a.get('end_text'))
        if r.get('ok'):
            r['note'] = f"영상 주소 {r['url']} (영상 제작실 /video 에서 재생·내려받기)"
        return r
    if name == 'list_candidates':
        lst = sorted(db.get_setting(c, 'agent_candidates', []) or [], key=lambda x: -x.get('profit_mid', 0))
        return {'count': len(lst), 'candidates': lst[:int(a.get('limit') or 20)]}
    if name == 'make_detail_page':
        from . import coupang_std
        p = _p(c, a['product_id'])
        tid = a.get('template') or coupang_std.pick_template(p.get('category'))
        if tid not in HOOKS['templates']:
            tid = coupang_std.pick_template(p.get('category'))
        copy = p.get('copy_json') or coupang_std.auto_copy(p)
        out = HOOKS['build_one'](c, p, copy=copy, themes=[tid])
        rep = out.get('detail_report') or {}
        fonts = coupang_std.font_check(out.get('detail_html') or '')
        return {'status': out['detail_status'], 'template': tid, 'coupang_rules': rep.get('coupang'), 'issues': rep.get('issues'), 'missing': rep.get('missing'),
                'fonts': fonts, 'preview': f"/product/{p['id']}/detail", 'next': '완성이면 coupang_register · 아니면 issues/missing 을 고친 뒤 다시'}
    raise ValueError('알 수 없는 도구: ' + name)


def confirm(c, chat_id, aid, decision):
    """확인 카드 버튼 → 실제 실행. 반환 (결과 dict, 채팅에 남길 메모)."""
    from . import db
    ch = get_chat(chat_id)
    act = (ch or {}).get('pending', {}).pop(aid, None)
    if not act:
        return {'error': '이미 처리했거나 없는 요청이에요.'}, None
    if decision != 'ok':
        note = '[사장님] 취소했어요.' + (f" ('{act.get('label')}' 클릭 안 함)" if act['type'] == 'click' else ' (쿠팡 등록 안 함)')
        res = {'ok': True, 'canceled': True}
    elif act['type'] == 'click':
        ch.setdefault('approved', []).append(act['label'])
        note = f"[사장님 승인] '{act['label']}' 버튼을 눌러도 돼요. 같은 버튼을 다시 클릭해서 이어서 진행하세요."
        res = {'ok': True, 'approved': act['label']}
    elif act['type'] == 'market_register':
        prods = [db.get(c, i) for i in act['ids']]
        summ = HOOKS['market_register'](c, act['market'], prods)
        note = f"[{summ['name']} 등록 결과] {summ['mode']} · 성공 {summ['ok']} · 실패 {summ['bad']}" + (f" · 오류: {summ['err']}" if summ.get('err') else '')
        res = {'ok': True, 'summary': summ}
    else:
        if act.get('sell_type') == '로켓그로스':
            for i in act['ids']:
                db.update(c, i, {'sell_type': '로켓그로스'})
        prods = [db.get(c, i) for i in act['ids']]
        if act.get('canva'):
            from . import content
            targets = []
            for p in prods:
                issues, html = content.check(c, HOOKS['media'], p, HOOKS['public_base'](c))
                if not issues:
                    targets.append(dict(p, detail_html=html, detail_status='', detail_imgs=[], status='입력' if p['status'] == '실패' else p['status']))
            prods = targets
        summ = HOOKS['register'](c, prods)
        note = ('[로켓그로스] ' if act.get('sell_type') == '로켓그로스' else '') + f"[쿠팡 등록 결과] {summ['모드']} · 성공 {summ['성공']} · 실패 {summ['실패']} · 건너뜀 {summ['건너뜀']}" + (f" · 멈춤: {summ['멈춤']}" if summ.get('멈춤') else '')
        fails = [f"{p['sku']}: {db.get(c, p['id']).get('last_error')}" for p in prods if db.get(c, p['id']).get('last_error')]
        if fails:
            note += ' · 오류: ' + ' / '.join(fails[:3])
        res = {'ok': True, 'summary': summ}
    ch['messages'].append({'role': 'user', 'content': note})
    save_chat(ch)
    return res, note


# ─────────────────────────────────────────── 크롬 명령 만들기 · 결과 정리
def browser_cmd(name, a, ch):
    act = name[len('browser_'):]
    cmd = {'action': act, **{k: v for k, v in a.items() if v is not None}}
    if act == 'upload':
        bad = [f for f in a.get('files') or [] if not _allowed(f)]
        if bad or not a.get('files'):
            raise ValueError('올릴 수 있는 파일은 prepare_canva_images · get_detail_files · list_downloads 경로뿐이에요: ' + ', '.join(bad[:3]))
        cmd['files'] = [str(Path(f).resolve()) for f in a['files']]
    if act in ('click', 'type'):
        cmd['approved'] = ch.get('approved') or []
    if act in ('open', 'navigate') and a.get('url') not in (None, 'back') and not re.match(r'^https?://', str(a.get('url'))):
        cmd['url'] = 'https://' + str(a['url']).lstrip('/')
    return cmd


def _cloud_files(files):
    bad = [f for f in files if not _allowed(f)]
    if bad or not files:
        raise ValueError('올릴 수 있는 파일은 get_detail_files 등 프로그램이 만든 파일뿐이에요: ' + ', '.join(map(str, bad[:3])))
    return [str(Path(f).resolve()) for f in files]


def _shorten(r):
    if not isinstance(r, dict):
        return r
    o = {k: v for k, v in r.items() if k != 'image'}
    if isinstance(o.get('text'), str) and len(o['text']) > 400:
        o['text'] = o['text'][:400] + '…'
    for k in ('elements', 'images', 'tabs', 'items'):
        if isinstance(o.get(k), list) and len(o[k]) > 8:
            o[k] = o[k][:8] + [f'… 외 {len(o[k]) - 8}개']
    return o


# ─────────────────────────────────────────── 대화 한 번 (화면으로 보낼 사건을 하나씩 내보냄)
def run(c, chat_id, text):
    ch = get_chat(chat_id)
    if not ch:
        yield 'error', {'error': '대화를 찾을 수 없어요.'}
        return
    s = settings(c)
    prov = s['provider'] if s['provider'] in PROVIDERS else 'claude'
    key = _key(prov)
    if not key:
        yield 'error', {'error': OLLAMA_HELP if prov == 'ollama' else f"{PROVIDERS[prov]['이름']} API 키가 없어요 → 이 화면 오른쪽 위 [⚙️ AI 설정]에서 넣어 주세요."}
        return
    model = s.get(prov + '_model') or DEFAULTS[prov + '_model']
    if prov == 'ollama':
        names = ollama_models(force=True)
        if names is None:
            yield 'error', {'error': OLLAMA_HELP}
            return
        if not _has_model(names, model):
            yield 'error', {'error': f"내 PC에 '{model}' 모델이 아직 없어요. 프로그램 폴더의 [무료AI_설치.bat]을 실행하거나, 명령창에 ollama pull {model} 을 입력해 주세요."
                                     + (f" (지금 있는 모델: {', '.join(names)})" if names else '')}
            return
        OLLAMA['ctx'] = max(4096, min(int(s.get('ollama_ctx') or 16384), 131072))
    ch['messages'].append({'role': 'user', 'content': text})
    if ch['title'] == '새 작업':
        ch['title'] = text[:30]
    save_chat(ch)
    system = system_prompt(c)
    tools = [t for t in TOOLS if s.get('pc_control') or not t['name'].startswith('pc_')]
    if prov == 'ollama' and not s.get('ollama_screen'):
        # 작은 무료 AI는 화면을 보고 누르는 일에서 자주 틀림 → 기본은 프로그램 기능(정해진 작업)만. 틀릴 일이 적고 토큰 0원.
        tools = [t for t in tools if not t['name'].startswith(('browser_', 'pc_', 'cloud_'))]
        system += ('\n\n[내 PC 무료 AI 모드] 화면 조작 도구는 꺼져 있다. 프로그램 기능 도구로만 일한다. 웹사이트를 직접 눌러야 하는 일은 '
                   '하지 말고 "이 일은 화면 조작이 필요해요. [⚙️ AI 설정]에서 Gemini·Claude로 바꾸거나 무료 AI 화면 조작을 켜 주세요"라고 안내한다. '
                   '도구 결과에 없는 숫자·상품명·가격은 절대 지어내지 않는다. 한국어로 짧게 답한다.')
    from . import cloudbrowser
    if os.environ.get('SHOP_SERVER') == '1':   # 인터넷 서버엔 사장님 크롬·화면이 없음 → 서버 안 클라우드 크롬을 씀
        tools = [t for t in tools if not t['name'].startswith(('browser_', 'pc_'))]
        system += '\n\n[인터넷 서버에서 실행 중] 사장님 PC 크롬·화면 도구(browser_*, pc_*) 대신 서버 안의 클라우드 크롬(cloud_*)을 쓴다. browser_* 라고 적힌 안내는 모두 cloud_* 로 바꿔서 한다.'
    if cloudbrowser.enabled():
        system += CLOUD_RULES
        if os.environ.get('SHOP_SERVER') != '1':
            system += '\n[내 PC에서 실행 중] 웹사이트 작업은 cloud_*(프로그램이 따로 띄운 크롬 · 크롬 확장 필요 없음)를 기본으로 쓴다. 사장님이 "내 크롬 탭에서"라고 할 때만 browser_*(크롬 확장 필요).'
    else:
        tools = [t for t in tools if not t['name'].startswith('cloud_')]
    STOP['flag'] = False
    from . import pcuse
    pcuse.STATE['stop'] = False
    for _step in range(int(s['max_steps'])):
        if STOP['flag']:
            yield 'text', {'text': '■ 멈췄어요. 이어서 하려면 다시 말씀해 주세요.'}
            break
        if usage_today(c) >= int(s['daily_max']):
            yield 'error', {'error': f"오늘 AI 호출 상한({s['daily_max']}번)에 도달했어요 (비용 보호). [⚙️ AI 설정]에서 바꿀 수 있어요."}
            break
        yield 'thinking', {}
        try:
            resp = CALLERS[prov](key, model, system, ch['messages'], tools)
        except Exception as e:  # noqa: BLE001
            yield 'error', {'error': str(e)[:500]}
            break
        _add_usage(c)
        am = {'role': 'assistant', 'content': resp['text'], 'tool_calls': resp['calls']}
        if resp.get('raw'):
            am['_gemini'] = resp['raw']
        ch['messages'].append(am)
        if resp['text']:
            yield 'text', {'text': resp['text']}
        save_chat(ch)
        if not resp['calls']:
            return
        for tc in resp['calls']:
            name, a = tc['name'], tc.get('args') or {}
            yield 'tool_call', {'id': tc['id'], 'name': name, 'label': LABELS.get(name, name), 'args': a}
            image = None
            try:
                if name == 'browser_wait':
                    time.sleep(max(0.0, min(float(a.get('seconds') or 1), 30)))
                    res = {'ok': True}
                elif name.startswith('pc_'):
                    if not s.get('pc_control'):
                        raise ValueError('PC 전체 조작이 꺼져 있어요 → [⚙️ AI 설정]에서 켜 주세요')
                    ok, why = pcuse.available()
                    if not ok:
                        raise ValueError(why)
                    act = {'pc_click': 'click', 'pc_type': 'type', 'pc_key': 'key', 'pc_scroll': 'scroll', 'pc_drag': 'drag', 'pc_open': 'open',
                           'pc_wait': 'wait', 'pc_screenshot': 'screenshot'}[name]
                    if act == 'click' and a.get('button') in ('double', 'right'):
                        act = a['button'] + '_click'
                    res = pcuse.act(act, a, ch.get('approved') or [])
                    image = res.pop('image', None)
                    if res.get('needs_approval'):
                        aid = uuid.uuid4().hex[:8]
                        ch['pending'][aid] = {'type': 'click', 'label': res.get('label', '')}
                        yield 'confirm', {'id': aid, 'kind': 'click', 'label': res.get('label', ''), 'url': 'PC 화면'}
                        res = {'ok': False, 'waiting_approval': res.get('label'), 'note': '사장님 승인이 필요해서 누르지 않았어요. 이번 답변을 마치고 기다리세요.'}
                    else:
                        act_used(ch, res)
                elif name.startswith('cloud_'):
                    if name == 'cloud_wait':
                        time.sleep(max(0.0, min(float(a.get('seconds') or 1), 30)))
                        name_ = 'cloud_screenshot'
                    else:
                        name_ = name
                    res = cloudbrowser.agent_act(name_, a, ch.get('approved') or [], files_resolver=_cloud_files)
                    image = res.pop('image', None)
                    if res.get('needs_approval'):
                        aid = uuid.uuid4().hex[:8]
                        ch['pending'][aid] = {'type': 'click', 'label': res.get('label', '')}
                        yield 'confirm', {'id': aid, 'kind': 'click', 'label': res.get('label', ''), 'url': '☁️ 클라우드 크롬 · ' + (cloudbrowser.B.info().get('url') or '')}
                        res = {'ok': False, 'waiting_approval': res.get('label'),
                               'note': '이 버튼은 사장님 승인이 필요해서 누르지 않았어요. 화면에 승인 카드를 띄웠으니 이번 답변을 마치고 기다리세요.'}
                    else:
                        act_used(ch, res)
                elif name.startswith('browser_'):
                    cmd = browser_cmd(name, a, ch)
                    rid = RELAY.new()
                    yield 'browser', {'id': rid, 'cmd': cmd}
                    res = RELAY.wait(rid, 150) or {'ok': False, 'error': "크롬 확장(쇼핑몰 도우미)이 응답하지 않아요. 이 화면을 크롬에서 열었는지, chrome://extensions 에서 확장을 '새로고침' 했는지 확인해 주세요."}
                    image = res.pop('image', None) if isinstance(res, dict) else None
                    if isinstance(res, dict) and res.get('needs_approval'):
                        aid = uuid.uuid4().hex[:8]
                        ch['pending'][aid] = {'type': 'click', 'label': res.get('label', ''), 'tab': a.get('tab')}
                        yield 'confirm', {'id': aid, 'kind': 'click', 'label': res.get('label', ''), 'url': res.get('url', '')}
                        res = {'ok': False, 'waiting_approval': res.get('label'),
                               'note': '이 버튼은 사장님 승인이 필요해서 누르지 않았어요. 화면에 승인 카드를 띄웠으니 이번 답변을 마치고 기다리세요.'}
                    else:
                        act_used(ch, res)
                else:
                    res = run_program_tool(c, name, a, ch)
                    if isinstance(res, dict) and res.get('__confirm'):
                        yield 'confirm', res['__confirm']
                        res = {'ok': True, 'waiting_approval': True, 'note': '화면에 [쿠팡 등록 승인] 카드를 띄웠어요. 사장님이 누를 때까지 기다리세요. 이번 답변을 마치세요.'}
            except Exception as e:  # noqa: BLE001 — 도구 하나 실패는 AI에게 알려 주고 계속
                res = {'error': str(e)[:500]}
            content = json.dumps(res, ensure_ascii=False, default=str)[:14000]
            tm = {'role': 'tool', 'tool_call_id': tc['id'], 'name': name, 'content': content}
            if image:
                tm['image'] = image
            ch['messages'].append(tm)
            ok = not (isinstance(res, dict) and (res.get('error') or res.get('ok') is False))
            yield 'tool_result', {'id': tc['id'], 'ok': ok, 'result': _shorten(res), 'image': image}
        save_chat(ch)
    else:
        yield 'text', {'text': f"(한 번에 {s['max_steps']}단계까지만 해요. '계속'이라고 보내면 이어서 할게요.)"}
    save_chat(ch)


def act_used(ch, res):
    """승인받은 버튼을 실제로 눌렀으면 승인 목록에서 지움 (한 번만 유효)."""
    lab = isinstance(res, dict) and res.get('used_approval')
    if lab and lab in ch.get('approved', []):
        ch['approved'].remove(lab)


def sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"

