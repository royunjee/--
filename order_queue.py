"""차이나꾹 대량 신청 대기열.
고른 상품을 줄 세워 두면 크롬 확장이 하나씩 신청서를 열어 칸을 채운다.
[신청] 버튼은 매번 사장님이 직접 누르고, 누른 뒤에 다음 상품으로 넘어간다 (무인 제출·결제 없음)."""
import hashlib
import json
from datetime import datetime
from pathlib import Path

STATES = ['대기', '진행 중', '신청 완료', '건너뜀']
MAX_QTY = 9999


def _now():
    return datetime.now().strftime('%Y-%m-%d %H:%M')


def load(path):
    p = Path(path)
    try:
        d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else []
        return d if isinstance(d, list) else []
    except (ValueError, OSError):
        return []


def save(path, rows):
    Path(path).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')


def add(path, item):
    """item: {'상품명','상품 주소'(1688상품관 상품 화면),'옵션','수량','단가(위안)','쿠팡 주소','검색어'}.
    같은 상품·옵션이 아직 대기/진행 중이면 추가하지 않고 기존 줄을 돌려준다 (반환: (row, 새로 추가했는지))."""
    url = str(item.get('상품 주소') or '').split('#')[0].strip()
    if not url.startswith('https://'):
        raise ValueError('차이나꾹(1688상품관) 상품 주소가 필요해요.')
    opt = str(item.get('옵션') or '').strip()[:100]
    qty = max(1, min(MAX_QTY, int(item.get('수량') or 1)))
    rows = load(path)
    for r in rows:
        if r['상품 주소'] == url and r['옵션'] == opt and r['상태'] in ('대기', '진행 중'):
            return r, False
    row = {'ID': hashlib.md5(f'{url}|{opt}|{_now()}|{len(rows)}'.encode()).hexdigest()[:8], '상태': '대기',
           '상품명': str(item.get('상품명') or '')[:150], '상품 주소': url, '옵션': opt, '수량': qty,
           '단가(위안)': item.get('단가(위안)') or '', '검색어': str(item.get('검색어') or '')[:60],
           '쿠팡 주소': str(item.get('쿠팡 주소') or '').split('?')[0][:300],
           '사진': (str(item.get('사진') or '') if str(item.get('사진') or '').startswith('https://') else '')[:500], '담은 시각': _now(), '처리 시각': ''}
    rows.append(row)
    save(path, rows)
    return row, True


def counts(rows):
    return {s: sum(1 for r in rows if r['상태'] == s) for s in STATES}


def next_item(path):
    """다음 '대기' 상품을 '진행 중'으로 바꿔 돌려준다. 이미 진행 중인 것이 있으면 그것을 먼저 (중간에 창을 닫은 경우)."""
    rows = load(path)
    cur = next((r for r in rows if r['상태'] == '진행 중'), None) or next((r for r in rows if r['상태'] == '대기'), None)
    if not cur:
        return None, counts(rows)
    cur['상태'] = '진행 중'
    save(path, rows)
    return cur, counts(rows)


def mark(path, qid, state):
    if state not in STATES:
        raise ValueError('알 수 없는 상태')
    rows = load(path)
    for r in rows:
        if r['ID'] == qid:
            if r['상태'] == state:
                return r, False   # 같은 표시가 두 번 와도 한 번만 처리
            r['상태'] = state
            r['처리 시각'] = _now()
            save(path, rows)
            return r, True
    return None, False


def stop(path):
    """멈춤: 진행 중인 것을 다시 대기로."""
    rows = load(path)
    for r in rows:
        if r['상태'] == '진행 중':
            r['상태'] = '대기'
    save(path, rows)


def clear(path, states=('신청 완료', '건너뜀')):
    rows = [r for r in load(path) if r['상태'] not in states]
    save(path, rows)
    return rows


def order_url(row):
    """확장이 여는 주소: 상품 화면 → 패널이 신청서를 열어 칸 채움 (qid로 대기열과 연결)."""
    from urllib.parse import quote
    opt = f"&opt={quote(row['옵션'])}" if row.get('옵션') else ''
    return f"{row['상품 주소']}#sd-order=chinaggook&qty={int(row['수량'])}&qid={row['ID']}{opt}"
