"""상세페이지 컨셉·문구: Gemini 무료 범위(선택) → 사실 검사 → 통과한 것만 사용. 없거나 실패하면 기본 문구(템플릿).
- 사실(소재·치수·숫자·효능)은 지어내지 못하게: 입력에 없는 숫자, 과장·효능·인증 표현이 있으면 그 문장을 버림.
- 유료 호출 방지: 하루 호출 상한, 무료 키 확인 안내 (결제 연결 안 된 Google AI Studio 키여야 무료)."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BANNED = re.compile(r'최고|최상|1위|일등|완벽|100\s*%|무조건|보장|효과|효능|치료|예방|의학|인증|KC|특허|다이어트|살\s*빠|체지방|혈액|통증|교정|정품|명품|최저가|세계|국내\s*유일')
LIMITS = {'headline': 24, 'sub': 40, 'concept': 22, 'title': 14, 'desc': 32}
SYSTEM = """너는 쿠팡 의류(요가복·필라테스복·운동바지) 상세페이지 카피라이터야. JSON 하나만 출력해.
규칙: 1) 주어진 사실(상품명·특징·소재·색상·사이즈)만 근거로 써. 숫자·치수·%·효능·인증·'최고/1위' 같은 표현을 새로 만들지 마.
2) 짧고 자연스러운 한국어. headline 24자 이내, concept 22자 이내, 각 point의 title 14자 이내·desc 32자 이내.
3) points는 특징 개수만큼(최대 4개), 특징을 쉬운 말로 풀어서.
형식: {"concept": "...", "headline": "...", "points": [{"title": "...", "desc": "..."}]}"""


def facts_text(p):
    return (f"상품명: {p.get('coupang_name') or p.get('keyword')}\n카테고리: {p.get('category', '')}\n특징: {p.get('features', '')}\n"
            f"소재: {p.get('material', '')}\n옵션: {p.get('options', '')}")


def _nums(text):
    return set(re.findall(r'\d+(?:\.\d+)?', text or ''))


def guard(copy, p):
    """사실 검사. 반환 (깨끗한 copy 또는 None, 버린 문장 목록)."""
    if not isinstance(copy, dict):
        return None, ['형식 오류']
    allowed = _nums(facts_text(p))
    dropped = []

    def ok(text, kind):
        t = re.sub(r'\s+', ' ', str(text or '')).strip()
        if not t:
            return ''
        bad = BANNED.search(t) or (_nums(t) - allowed)
        if bad:
            dropped.append(f'{kind}: {t}')
            return ''
        return t[:LIMITS[kind]]
    out = {'concept': ok(copy.get('concept'), 'concept'), 'headline': ok(copy.get('headline'), 'headline'), 'points': []}
    for pt in (copy.get('points') or [])[:4]:
        if isinstance(pt, dict):
            t, d = ok(pt.get('title'), 'title'), ok(pt.get('desc'), 'desc')
            if t:
                out['points'].append({'title': t, 'desc': d})
    if not out['headline'] and not out['points']:
        return None, dropped
    return out, dropped


def template_copy(p):
    """AI 없이 기본 문구 (특징 그대로)."""
    return {}


def make_copy(p, key=None, model=None, session=None, chat=None):
    """반환 (copy dict, 출처 설명). key 없으면 기본 문구."""
    if not key:
        return template_copy(p), '기본 문구 (Gemini 미연결)'
    import gpt
    chat = chat or gpt.chat_json
    try:
        raw = chat([{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': facts_text(p)}], key, model, session, 'gemini')
    except Exception as e:  # noqa: BLE001 — 실패하면 기본 문구로 계속
        return template_copy(p), f'기본 문구 (Gemini 오류: {str(e)[:120]})'
    c, dropped = guard(raw, p)
    if not c:
        return template_copy(p), '기본 문구 (Gemini 문구가 사실 검사를 통과 못함)'
    return c, 'Gemini 무료' + (f' · 사실 검사로 뺀 문장 {len(dropped)}개' if dropped else '')
