"""자동화 실행 기록: 무엇이 언제 돌았고, 몇 건 성공·실패했고, 왜 실패했는지.
기록 파일 automation_log.json (최근 500건). 프로그램·연결 통로(bridge)가 함께 쓴다."""
import json
from datetime import datetime, timedelta
from pathlib import Path

JOBS = {
    'discover': '키워드 자동 발굴',
    'open_tabs': '공급가·시세 자동 확인 (크롬 탭 열기)',
    'coupang_price': '쿠팡 시세 수신 (확장)',
    'supply': '차이나꾹 공급가 수신 (확장)',
    'coupang_lookup': '쿠팡 조회 (출고지·카테고리 등)',
    'upload': '쿠팡 임시저장 등록',
    'collect': '차이나꾹 상품 상세 수집 (확장)',
    'gpt': 'GPT 상세페이지·수정',
    'rank': '쿠팡 노출 순위 확인 (확장)',
    'orders': '쿠팡 판매 실적 조회',
    'cs': 'AI 고객센터 (문의 조회·답변)',
    'conn_test': '연결 테스트',
    'ops': '운영 현황 조회',
    'order': '차이나꾹 대행신청 (발주 장부 기록)',
}


def _load(path):
    p = Path(path)
    try:
        d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else []
        return d if isinstance(d, list) else []
    except (ValueError, OSError):
        return []


def record(path, job, ok=0, fail=0, errors=None, detail='', now=None):
    d = _load(path)
    d.append({'job': job, '작업': JOBS.get(job, job), '시각': (now or datetime.now()).strftime('%Y-%m-%d %H:%M:%S'),
              '성공': int(ok), '실패': int(fail), '실패 원인': ' / '.join(str(e) for e in (errors or []) if e)[:400], '내용': detail[:200]})
    Path(path).write_text(json.dumps(d[-500:], ensure_ascii=False, indent=1), encoding='utf-8')


def load(path):
    return _load(path)


def last(path, job):
    return next((r for r in reversed(_load(path)) if r['job'] == job), None)


def next_run(job, settings, now=None):
    now = now or datetime.now()
    if job == 'discover':
        if not settings.get('today_auto'):
            return '자동 꺼짐'
        nxt = (now + timedelta(days=1)).strftime('%m-%d')
        return f'{nxt} 이후 프로그램을 처음 열 때 (예약 실행 없음)'
    if job == 'open_tabs':
        return '발굴 직후 자동 (Mac·크롬)' if settings.get('today_auto_price') else '사용자 클릭 시'
    if job in ('coupang_price', 'supply', 'collect', 'rank'):
        return '크롬 탭이 열릴 때마다'
    return '사용자 클릭 시'


def summary(path, settings, now=None):
    d = _load(path)
    today = (now or datetime.now()).strftime('%Y-%m-%d')
    out = []
    for job, name in JOBS.items():
        rs = [r for r in d if r['job'] == job]
        lt = rs[-1] if rs else None
        td = [r for r in rs if r['시각'].startswith(today)]
        fails = [r['실패 원인'] for r in rs if r['실패'] and r['실패 원인']]
        out.append({'작업': name, '마지막 실행': lt['시각'] if lt else '기록 없음',
                    '오늘 성공': sum(r['성공'] for r in td), '오늘 실패': sum(r['실패'] for r in td),
                    '최근 실패 원인': fails[-1] if fails else '', '다음 실행 예정': next_run(job, settings, now)})
    return out


def failed_last(path, job):
    lt = last(path, job)
    return lt if lt and lt['실패'] and not lt['성공'] else None
