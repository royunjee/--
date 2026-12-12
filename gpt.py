"""AI 글쓰기 (Gemini · GPT · Claude 중 선택)로 상세페이지 자동 제작 · 채팅 수정 · CS 답변. 이미지 수정은 OpenAI만. 유료 API — 사장님이 켜고 예산을 정해야 실행된다.
원칙: 차이나꾹에서 실제로 수집한 정보(상품명·옵션·가격·이미지·배송 조건)만 근거로 쓰고, 없는 수치·인증·효능은 쓰지 않는다.
키는 환경변수 OPENAI_API_KEY 또는 macOS 키체인(shop-openai)에서만 읽는다.
모델 이름은 설정에서 바꿀 수 있다 (OpenAI가 모델을 자주 바꾸므로)."""
import base64
import json
import re
from datetime import date
from pathlib import Path

import requests

import detailpage as dp
import keystore

SERVICE, KEY_NAME = 'shop-openai', 'OPENAI_API_KEY'
BASE = 'https://api.openai.com/v1'
DEFAULT_TEXT_MODEL = 'gpt-5.4-mini'
DEFAULT_IMAGE_MODEL = 'gpt-image-2'
# 비용 추정 (원, 가정값 — 설정에서 수정). 실제 청구는 OpenAI 사용량 화면 기준.
EST_TEXT_KRW = 30      # 상세페이지 1개 생성 또는 채팅 수정 1번
EST_IMAGE_KRW = 250    # 이미지 수정 1장


class GPTError(RuntimeError):
    pass


def api_key():
    return keystore.get(SERVICE, KEY_NAME)


# ------------------------------------------------------------- 예산 (월 단위, 원)

def spent(path, month=None):
    p = Path(path)
    try:
        d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    except (ValueError, OSError):
        d = {}
    return int(d.get(month or date.today().strftime('%Y-%m'), 0))


def charge(path, krw, budget):
    """쓰기 전에 호출. 이번 달 예산을 넘으면 GPTError."""
    m = date.today().strftime('%Y-%m')
    cur = spent(path, m)
    if cur + krw > budget:
        raise GPTError(f'이번 달 GPT 예산 {budget:,}원 중 {cur:,}원 사용 — 예산을 올리거나 다음 달에 하세요.')
    p = Path(path)
    try:
        d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    except (ValueError, OSError):
        d = {}
    d[m] = cur + int(krw)
    p.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
    return d[m]


# ------------------------------------------------------------- 호출

def _post_json(path, body, key, session=None):
    session = session or requests
    try:
        r = session.post(BASE + path, headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
                         data=json.dumps(body, ensure_ascii=False).encode('utf-8'), timeout=120)
    except requests.RequestException as e:
        raise GPTError(f'네트워크 오류 ({type(e).__name__})') from None
    try:
        d = r.json()
    except ValueError:
        d = {}
    if r.status_code != 200:
        msg = ((d.get('error') or {}).get('message') or '')[:300].replace(key, '***')
        hint = {401: 'API 키가 틀림', 429: '사용 한도·잔액 부족 또는 호출 과다', 404: '모델 이름 확인 필요'}.get(r.status_code, '')
        raise GPTError(f'HTTP {r.status_code} {hint} {msg}'.strip())
    return d


PROVIDERS = {
    'gemini': {'이름': 'Gemini (Google)', 'service': 'shop-gemini', 'key': 'GEMINI_API_KEY', 'model': 'gemini-2.5-flash'},
    'openai': {'이름': 'GPT (OpenAI)', 'service': SERVICE, 'key': KEY_NAME, 'model': DEFAULT_TEXT_MODEL},
    'claude': {'이름': 'Claude (Anthropic)', 'service': 'shop-anthropic', 'key': 'ANTHROPIC_API_KEY', 'model': 'claude-haiku-5-5'},
}
LAST_USAGE = {}   # 마지막 호출의 실제 토큰 수 {'provider','model','입력 토큰','출력 토큰'}


def provider_key(provider):
    p = PROVIDERS[provider]
    return keystore.get(p['service'], p['key'])


def _parse_json_text(text):
    t = (text or '').strip()
    if t.startswith('```'):
        t = t.strip('`')
        t = t[t.find('{'):] if '{' in t else t
    a, b = t.find('{'), t.rfind('}')
    if a < 0 or b < a:
        raise GPTError('AI 답을 읽지 못했어요 (JSON 아님).')
    try:
        return json.loads(t[a:b + 1])
    except ValueError:
        raise GPTError('AI 답을 읽지 못했어요 (JSON 형식 오류).') from None


def _http_fail(r, d, key, provider):
    msg = ''
    if isinstance(d, dict):
        e = d.get('error')
        msg = (e.get('message') if isinstance(e, dict) else str(e or '')) or ''
    msg = msg[:300].replace(key, '***')
    hint = {401: 'API 키가 틀림', 403: '권한 없음·키 확인', 404: '모델 이름 확인 필요', 400: '요청·모델 이름 확인',
            429: ('무료 사용 한도 초과 — 잠시 뒤 또는 내일 다시 (또는 유료 전환)' if provider == 'gemini' else '사용 한도·잔액 부족 또는 호출 과다')
            }.get(r.status_code, '')
    raise GPTError(f'{PROVIDERS[provider]["이름"]} HTTP {r.status_code} {hint} {msg}'.strip())


PICKED = {}   # 자동으로 바꾼 모델 (앱이 설정에 저장): {'gemini': 'gemini-…'}


def _ver(name):
    return tuple(int(x) for x in re.findall(r'\d+', name.split('-flash')[0])[:3]) or (0,)


def gemini_pick_model(key, session=None, hint=''):
    """쓸 수 없는 Gemini 모델일 때: 오류 안내에 적힌 새 모델 → 없으면 모델 목록(공식 API)에서 가장 새 'flash' 모델."""
    m = re.findall(r'use\s+models/(gemini-[\w.\-]+)', hint or '', re.I) or re.findall(r'models/(gemini-[\w.\-]+)', hint or '')[1:]
    if m:
        return m[-1].rstrip('.')   # 안내 문장 속 '새' 모델 (첫 번째는 단종된 모델 이름)
    try:
        r = (session or requests).get('https://generativelanguage.googleapis.com/v1beta/models', headers={'x-goog-api-key': key},
                                      params={'pageSize': 200}, timeout=30)
        ms = r.json().get('models') or [] if r.status_code == 200 else []
    except (requests.RequestException, ValueError):
        return ''
    cands = [x['name'].split('/', 1)[-1] for x in ms if 'generateContent' in (x.get('supportedGenerationMethods') or [])]
    cands = [c for c in cands if 'flash' in c and not re.search(r'lite|image|tts|live|audio|thinking|exp|embed', c)]
    if not cands:
        return ''
    stable = [c for c in cands if 'preview' not in c] or cands
    return sorted(stable, key=lambda c: (_ver(c), -len(c)), reverse=True)[0]


def chat_json(messages, key, model=None, session=None, provider='openai', _retried=False):
    """messages: [{'role': 'system'|'user'|'assistant', 'content': str}] → JSON(dict). 공급사별 형식으로 바꿔 보냄."""
    session = session or requests
    model = model or PROVIDERS[provider]['model']
    system = '\n'.join(m['content'] for m in messages if m['role'] == 'system')
    convo = [m for m in messages if m['role'] != 'system']
    try:
        if provider == 'openai':
            r = session.post(BASE + '/chat/completions', headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
                             data=json.dumps({'model': model, 'messages': messages, 'response_format': {'type': 'json_object'}},
                                             ensure_ascii=False).encode('utf-8'), timeout=120)
        elif provider == 'gemini':
            body = {'contents': [{'role': 'model' if m['role'] == 'assistant' else 'user', 'parts': [{'text': m['content']}]} for m in convo],
                    'generationConfig': {'responseMimeType': 'application/json'}}
            if system:
                body['systemInstruction'] = {'parts': [{'text': system}]}
            r = session.post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                             headers={'x-goog-api-key': key, 'Content-Type': 'application/json'},
                             data=json.dumps(body, ensure_ascii=False).encode('utf-8'), timeout=120)
        elif provider == 'claude':
            body = {'model': model, 'max_tokens': 4000, 'system': system + '\n반드시 JSON 객체 하나만 출력해.',
                    'messages': [{'role': m['role'], 'content': m['content']} for m in convo]}
            r = session.post('https://api.anthropic.com/v1/messages',
                             headers={'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'},
                             data=json.dumps(body, ensure_ascii=False).encode('utf-8'), timeout=120)
        else:
            raise GPTError(f'모르는 AI: {provider}')
    except requests.RequestException as e:
        raise GPTError(f'네트워크 오류 ({type(e).__name__})') from None
    try:
        d = r.json()
    except ValueError:
        d = {}
    if r.status_code == 404 and provider == 'gemini' and not _retried:   # 모델 단종 → 새 모델로 자동 전환 후 1번 재시도
        e = d.get('error') if isinstance(d, dict) else None
        new = gemini_pick_model(key, session, (e.get('message') if isinstance(e, dict) else '') or '')
        if new and new != model:
            out = chat_json(messages, key, new, session, provider, _retried=True)
            PICKED['gemini'] = new
            return out
    if r.status_code != 200:
        _http_fail(r, d, key, provider)
    try:
        if provider == 'openai':
            text = d['choices'][0]['message']['content']
            u = d.get('usage') or {}
            tin, tout = u.get('prompt_tokens'), u.get('completion_tokens')
        elif provider == 'gemini':
            text = ''.join(p.get('text', '') for p in d['candidates'][0]['content']['parts'])
            u = d.get('usageMetadata') or {}
            tin, tout = u.get('promptTokenCount'), u.get('candidatesTokenCount')
        else:
            text = ''.join(c.get('text', '') for c in d['content'] if c.get('type') == 'text')
            u = d.get('usage') or {}
            tin, tout = u.get('input_tokens'), u.get('output_tokens')
    except (KeyError, IndexError, TypeError):
        raise GPTError(f'{PROVIDERS[provider]["이름"]} 답을 읽지 못했어요 (안전 필터로 막혔거나 빈 답).') from None
    LAST_USAGE.clear()
    LAST_USAGE.update({'provider': provider, 'model': model, '입력 토큰': tin, '출력 토큰': tout})
    return _parse_json_text(text)


def record_usage(path, est_krw=0):
    """실제 토큰 수를 월별로 기록 (화면의 사용량 표)."""
    if not LAST_USAGE:
        return
    p = Path(path)
    try:
        d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    except (ValueError, OSError):
        d = {}
    m = date.today().strftime('%Y-%m')
    k = f"{m}|{LAST_USAGE['provider']}|{LAST_USAGE['model']}"
    rec = d.setdefault(k, {'월': m, 'AI': PROVIDERS[LAST_USAGE['provider']]['이름'], '모델': LAST_USAGE['model'],
                           '호출 수': 0, '입력 토큰': 0, '출력 토큰': 0, '예상 비용(원)': 0})
    rec['호출 수'] += 1
    rec['입력 토큰'] += int(LAST_USAGE.get('입력 토큰') or 0)
    rec['출력 토큰'] += int(LAST_USAGE.get('출력 토큰') or 0)
    rec['예상 비용(원)'] += int(est_krw)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')


def usage_rows(path):
    p = Path(path)
    try:
        return list((json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}).values())
    except (ValueError, OSError):
        return []


PII = [(re.compile(r'01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}'), '[전화번호]'), (re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+'), '[이메일]'),
       (re.compile(r'\d{8,}'), '[번호]'), (re.compile(r'(\S+(시|도)\s)?\S+(구|군)\s\S+(로|길|동)\s?\d+[-\d]*'), '[주소]')]


def redact(text):
    """무료 AI로 보낼 때 개인정보(전화·이메일·긴 번호·주소)를 지움."""
    t = text or ''
    for pat, rep in PII:
        t = pat.sub(rep, t)
    return t


RULES = """[규칙 — 꼭 지킬 것]
1. 아래 '수집된 사실'에 있는 정보만 근거로 써. 없는 수치(사이즈·무게·%), 소재, 인증(KC 등), 효능, '1위/최고' 표현은 절대 지어내지 마.
2. 모르는 것은 '확인필요' 목록에 적어 (예: 소재, 사이즈표, 세탁 방법).
3. 판매 콘셉트는 타깃 고객과 구매 의도(키워드 분석)에 맞춰 하나로 뾰족하게.
4. 쿠팡상품명은 50자 이내, 옵션값(색상·사이즈)은 상품명에 넣지 마 (쿠팡이 자동으로 붙임).
5. 검색키워드는 키워드 분석의 롱테일·구매 의도 높은 말 위주로 10개.
6. 반드시 JSON 하나로만 답해."""

PLAN_SHAPE = ('{"쿠팡상품명": "", "컨셉": "", "타깃": "", "검색키워드": [], "핵심특징": [], "헤드카피": "", "서브카피": "", '
              '"특징설명": [{"제목": "", "설명": ""}], "사용추천": [], "확인필요": []}')


def facts_text(facts):
    keep = {k: v for k, v in facts.items() if v not in (None, '', [], {})}
    return json.dumps(keep, ensure_ascii=False)


def make_plan(facts, analysis, key, model=None, tone='친근하고 개성 있게', session=None, provider='openai', concept=''):
    """facts: 수집된 사실(상품명·옵션·가격·배송·이미지 수), analysis: 키워드·마진 분석 요약 → 상세페이지 기획(JSON)."""
    msgs = [{'role': 'system', 'content': '너는 쿠팡 상세페이지 전문 카피라이터야. ' + RULES},
            {'role': 'user', 'content': (f'[사장님이 확정한 상세페이지 컨셉 — 반드시 이 구성·분위기를 따를 것. 단, 사실이 아닌 내용은 쓰지 말 것]\n{concept.strip()[:1500]}\n'
                                         if (concept or '').strip() else '') + f'[말투] {tone}\n[수집된 사실]\n{facts_text(facts)}\n[키워드·마진 분석]\n'
                                        f'{json.dumps(analysis, ensure_ascii=False)}\n[출력 JSON 형식]\n{PLAN_SHAPE}'}]
    d = chat_json(msgs, key, model, session, provider)
    return normalize(d)


def normalize(d):
    row = dp.parse_answer(json.dumps([dict(d, id=d.get('id', 'X'))], ensure_ascii=False))[0]
    row.pop('id', None)
    return row


def chat_edit(plan, facts, history, message, key, model=None, session=None, provider='openai'):
    """채팅으로 문구 수정: {'답변': '무엇을 바꿨는지', '기획': 수정된 기획 전체}."""
    msgs = [{'role': 'system', 'content': '너는 쿠팡 상세페이지 편집자야. 사장님 요청대로 기획을 고치고, 고친 기획 전체와 짧은 답변을 JSON으로 줘. '
                                          + RULES + '\n출력: {"답변": "", "기획": ' + PLAN_SHAPE + '}'},
            {'role': 'user', 'content': f'[수집된 사실]\n{facts_text(facts)}\n[지금 기획]\n{json.dumps(plan, ensure_ascii=False)}'}]
    for h in history[-6:]:
        msgs.append({'role': h['role'], 'content': h['content']})
    msgs.append({'role': 'user', 'content': message})
    d = chat_json(msgs, key, model, session, provider)
    new = d.get('기획') if isinstance(d.get('기획'), dict) else plan
    return {'답변': str(d.get('답변') or '수정했어요.'), '기획': normalize(new)}


def edit_image(image_bytes, instruction, key, model=DEFAULT_IMAGE_MODEL, session=None, filename='image.png'):
    """이미지 수정 (배경 바꾸기·글자 넣기 등). 사장님이 지시할 때만. 결과 PNG 바이트."""
    session = session or requests
    prompt = (instruction + '\n상품의 모양·색상·디자인은 바꾸지 말고, 없는 기능이나 인증 표시는 넣지 마.').strip()
    try:
        r = session.post(BASE + '/images/edits', headers={'Authorization': f'Bearer {key}'},
                         data={'model': model, 'prompt': prompt, 'size': '1024x1024'},
                         files={'image': (filename, image_bytes, 'image/png')}, timeout=180)
    except requests.RequestException as e:
        raise GPTError(f'네트워크 오류 ({type(e).__name__})') from None
    try:
        d = r.json()
    except ValueError:
        d = {}
    if r.status_code != 200:
        raise GPTError(f"HTTP {r.status_code} {((d.get('error') or {}).get('message') or '')[:300].replace(key, '***')}")
    try:
        return base64.b64decode(d['data'][0]['b64_json'])
    except (KeyError, IndexError, ValueError, TypeError):
        raise GPTError('이미지 결과를 읽지 못했어요.') from None


def cs_answer(inquiry, kind, facts, key, model=None, session=None, provider='openai'):
    """고객 문의 답변. 확인된 사실로 답할 수 없으면 None (사람에게 넘김)."""
    msgs = [{'role': 'system', 'content': '너는 쿠팡 판매자 고객센터 담당이야. 아래 [확인된 정보]만 근거로 짧고 정중하게 답해 (2~400자). '
                                          '확인된 정보에 없는 사이즈·소재·재고·배송 날짜·환불·보상은 절대 말하지 마. 전화번호·외부 연락처 금지. '
                                          '정보가 부족하면 근거있음=false. JSON만: {"답변": "", "근거있음": true}'},
            {'role': 'user', 'content': f'[문의 유형] {kind}\n[문의] {inquiry}\n[확인된 정보] {facts_text(facts or {})}'}]
    d = chat_json(msgs, key, model, session, provider)
    if not d.get('근거있음') or not str(d.get('답변') or '').strip():
        return None
    return str(d['답변']).strip()[:1000]
