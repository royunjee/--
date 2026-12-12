"""대량 상세페이지 제작: 상품 여러 개 → ChatGPT용 질문 글 1개 → 답(JSON) 붙여넣기 → 상품별 상세페이지 HTML.
ChatGPT는 사용자가 직접 쓰는 무료 방식. 원문에 없는 수치·인증·효능은 쓰지 않도록 질문에 규칙을 넣는다."""
import html
import json
import re

MAX_BATCH = 20
FIELDS = ['id', '쿠팡상품명', '컨셉', '타깃', '검색키워드', '핵심특징', '헤드카피', '서브카피', '특징설명', '사용추천', '확인필요']


def build_prompt(products, tone='친근하고 개성 있게'):
    """products: [{'id','상품명','특징 메모','매입가','판매가','옵션','공급처 링크'}] → ChatGPT에 붙여 넣을 글."""
    if not products:
        raise ValueError('상품을 1개 이상 고르세요.')
    if len(products) > MAX_BATCH:
        raise ValueError(f'한 번에 최대 {MAX_BATCH}개까지 넣을 수 있어요. 나눠서 진행하세요.')
    lines = []
    for p in products:
        lines.append(json.dumps({k: p.get(k, '') for k in ('id', '상품명', '특징 메모', '옵션', '판매가')}, ensure_ascii=False))
    return f"""너는 쿠팡 상세페이지 전문 카피라이터야. 아래 상품 {len(products)}개 각각에 대해 쿠팡 판매용 기획을 만들어 줘.

[규칙]
1. 상품명·메모에 있는 정보만 근거로 써. 원문에 없는 수치(사이즈, 무게, %), 인증(KC 등), 의학적 효능, '최고/1위' 같은 표현은 절대 지어내지 마.
2. 확인이 필요한 내용은 '확인필요' 목록에 적어.
3. 상품의 장점을 하나의 개성 있는 컨셉으로 잡아 줘. 예) 기능이 많으면 '하나로 다 되는 가성비 요가복'.
4. 말투: {tone}. 중국어 상품명은 자연스러운 한국어로 바꿔.
5. 쿠팡상품명은 50자 이내 권장, '브랜드 없음'이면 핵심 특징+품목 순서로.
6. 검색키워드는 실제 구매자가 쿠팡에서 칠 법한 말 10개.
7. 반드시 아래 형식의 JSON 배열 하나만 출력해. 설명 문장, 마크다운 금지.

[출력 형식]
[{{"id": "상품 id 그대로", "쿠팡상품명": "", "컨셉": "한 줄", "타깃": "누구에게", "검색키워드": ["", ...10개],
"핵심특징": ["", ...3~5개], "헤드카피": "", "서브카피": "", "특징설명": [{{"제목": "", "설명": ""}}, ...3~5개],
"사용추천": ["이럴 때 좋아요 1", ...3개], "확인필요": ["사이즈표 확인", ...]}}]

[상품 목록 — 한 줄에 하나]
""" + '\n'.join(lines)


def parse_answer(text):
    """ChatGPT 답에서 JSON 배열을 찾아 읽는다 (```json 블록, 앞뒤 설명이 있어도 됨)."""
    t = (text or '').strip()
    if not t:
        raise ValueError('ChatGPT 답을 붙여 넣어 주세요.')
    m = re.search(r'```(?:json)?\s*(\[.*?\])\s*```', t, re.S)
    cand = m.group(1) if m else t[t.find('['):t.rfind(']') + 1] if '[' in t and ']' in t else ''
    try:
        data = json.loads(cand)
    except ValueError:
        raise ValueError('JSON을 읽지 못했어요. ChatGPT에 "JSON 배열만 다시 출력해 줘"라고 한 번 더 요청해 보세요.') from None
    if isinstance(data, dict):
        data = [data]
    out = []
    for d in data:
        if not isinstance(d, dict):
            continue
        row = {k: d.get(k, [] if k in ('검색키워드', '핵심특징', '특징설명', '사용추천', '확인필요') else '') for k in FIELDS}
        row['id'] = str(row['id'])
        row['검색키워드'] = [str(x).strip() for x in (row['검색키워드'] or []) if str(x).strip()][:20]
        out.append(row)
    if not out:
        raise ValueError('상품 정보가 비어 있어요.')
    return out


def _old_render_html_dark(plan, images=None, price=None):   # v43까지 (검은 배경 · 글자 위주) — 쓰지 않음
    """쿠팡 상세 설명에 넣을 수 있는 단순한 HTML (외부 CSS·스크립트 없음)."""
    e = lambda s: html.escape(str(s or ''))  # noqa: E731
    imgs = [u for u in (images or []) if u][:8]
    feats = plan.get('특징설명') or []
    parts = ['<div style="max-width:860px;margin:0 auto;font-family:sans-serif;color:#222;line-height:1.6">']
    parts.append(f'<div style="background:#111;color:#fff;padding:48px 24px;text-align:center">'
                 f'<div style="font-size:15px;opacity:.8">{e(plan.get("타깃"))}</div>'
                 f'<h1 style="font-size:32px;margin:12px 0">{e(plan.get("헤드카피"))}</h1>'
                 f'<div style="font-size:18px">{e(plan.get("서브카피"))}</div></div>')
    if imgs:
        parts.append(f'<img src="{e(imgs[0])}" style="width:100%;display:block" alt="대표 이미지">')
    parts.append('<div style="padding:32px 24px;background:#f7f7f7"><h2 style="text-align:center">이런 점이 좋아요</h2><ul style="font-size:17px">'
                 + ''.join(f'<li>{e(x)}</li>' for x in (plan.get('핵심특징') or [])) + '</ul></div>')
    for i, f in enumerate(feats):
        title, desc = (f.get('제목'), f.get('설명')) if isinstance(f, dict) else (f, '')
        img = f'<img src="{e(imgs[i + 1])}" style="width:100%;display:block;margin-top:12px" alt="">' if len(imgs) > i + 1 else ''
        parts.append(f'<div style="padding:32px 24px"><div style="color:#f97316;font-weight:bold">POINT {i + 1}</div>'
                     f'<h2 style="margin:4px 0">{e(title)}</h2><p style="font-size:16px">{e(desc)}</p>{img}</div>')
    if plan.get('사용추천'):
        parts.append('<div style="padding:32px 24px;background:#fff7ed"><h2>이럴 때 추천해요</h2><ul>'
                     + ''.join(f'<li>{e(x)}</li>' for x in plan['사용추천']) + '</ul></div>')
    parts.append('<div style="padding:24px;font-size:13px;color:#666;border-top:1px solid #ddd">'
                 '상품 이미지는 모니터 환경에 따라 실제와 색상이 다를 수 있습니다.</div></div>')
    return '\n'.join(parts)


def coupang_rows(plans, products_by_id):
    """쿠팡 대량등록용 공통 항목 표 (카테고리별 엑셀 양식에 옮겨 담기 위한 중간 표)."""
    rows = []
    for p in plans:
        src = products_by_id.get(p['id'], {})
        rows.append({'id': p['id'], '쿠팡상품명': p['쿠팡상품명'], '판매가': src.get('판매가', ''), '검색어(태그)': ','.join(p['검색키워드'][:10]),
                     '컨셉': p['컨셉'], '옵션': src.get('옵션', ''), '대표이미지': (src.get('이미지') or [''])[0] if isinstance(src.get('이미지'), list) else src.get('이미지', ''),
                     '공급처 링크': src.get('공급처 링크', ''), '확인필요': ' / '.join(map(str, p.get('확인필요') or []))})
    return rows


def render_html(plan, images=None, price=None, extra=None):
    """v44: 사진 중심 흰 배경 고정 레이아웃 (shop2.detail). plan의 상품명·특징 + 사진 + extra(색상·사이즈·소재·사이즈표·카테고리)."""
    from shop2 import detail as sd
    return sd.render(plan_to_product(plan, images, extra), sd.notice_default())


def plan_to_product(plan, images=None, extra=None):
    ex = dict(extra or {})
    desc = [f"{d.get('제목', '')}: {d.get('설명', '')}".strip(': ') for d in (plan.get('특징설명') or []) if isinstance(d, dict)]
    feats = ex.get('features') or '\n'.join(str(x).replace(',', ' ') for x in (desc or plan.get('핵심특징') or [])[:6])
    return {'coupang_name': plan.get('쿠팡상품명') or '', 'keyword': ex.get('keyword', ''), 'category': ex.get('category', ''),
            'features': feats, 'material': ex.get('material', ''), 'size_table': ex.get('size_table', ''), 'options': ex.get('options', ''),
            'color_images': ex.get('color_images', ''), 'origin': ex.get('origin', ''), 'images': [u for u in (images or []) if u][:10]}
