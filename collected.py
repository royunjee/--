"""차이나꾹 상품 상세 수집 결과 보관 (확장이 보낸 것만 — 실데이터). 키 = 주소(# 뒤 제외)."""
import json
from datetime import datetime
from pathlib import Path


def _k(url):
    return (url or '').split('#')[0].strip()


def load(path):
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    except (ValueError, OSError):
        return {}


def clean(d):
    d = d or {}
    opts = {str(k)[:20]: [str(v)[:40] for v in (vals or [])][:40] for k, vals in (d.get('options') or {}).items() if vals}
    num = lambda v: v if isinstance(v, (int, float)) and v > 0 else None  # noqa: E731
    return {'title': str(d.get('title') or '')[:150], 'cny': num(d.get('cny')), 'krw': num(d.get('krw')), 'options': opts,
            'shipping': [str(x)[:80] for x in (d.get('shipping') or [])][:6], 'moq': num(d.get('moq')),
            'images': [u for u in (d.get('images') or []) if str(u).startswith('http')][:20], 'orig': str(d.get('orig') or '')}


def remember(path, url, data, source=''):
    """source='사장님 입력': 쉬운 등록에서 사장님이 차이나꾹 화면을 보고 직접 적은 값 (확장 수집과 구분해 표시)."""
    d = load(path)
    c = clean(data)
    if not c['title'] and not (c['cny'] or c['krw']):
        return False
    c['수집 시각'] = datetime.now().strftime('%Y-%m-%d %H:%M')
    if source:
        c['출처'] = source
    d[_k(url)] = c
    Path(path).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    return True


def get(path, url):
    return load(path).get(_k(url))
