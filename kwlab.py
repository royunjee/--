"""전문 키워드 분석실: 네이버 검색광고(공식 API) + 키워드 툴 엑셀(아이템스카우트·셀러라이프·GPT셀러) + 쿠팡 시세(확장)
를 키워드 하나에 한 줄로 합친다. 각 숫자 옆에 출처·수집일을 남기고, 없는 자료는 비워 둔다(지어내지 않음).
네이버 검색량은 쿠팡 검색량이 아니므로 따로 표시한다."""
import json
from datetime import date
from pathlib import Path

import scoring


def norm(k):
    return (k or '').replace(' ', '').lower()


def longtails(naver_rows, seed, limit=50):
    """씨앗 키워드를 품고 더 긴(구체적인) 연관 키워드 — 고객층·목적이 드러나는 롱테일. 검색수 많은 순."""
    s = norm(seed)
    out = [r for r in naver_rows if s and s in norm(r['키워드']) and norm(r['키워드']) != s]
    out.sort(key=lambda r: -(r.get('월 검색수 합계') or 0))
    return out[:limit]


def merge(naver_rows, tool_rows, prices, supply, today=None):
    """반환: 키워드별 통합 행 목록 (예비 점수 높은 순). 순이익 점수는 공급가·판매가가 있을 때만."""
    today = today or date.today().isoformat()
    by = {}

    def row(k):
        n = norm(k)
        if n not in by:
            by[n] = {'선택': False, '키워드': k, '네이버 월검색': None, '네이버 클릭수': None, '네이버 경쟁': None,
                     '툴 검색량': None, '툴 상품수': None, '툴 판매량': None, '증가율(%)': None,
                     '쿠팡 중간가': None, '쿠팡 리뷰 중간값': None, '쿠팡 광고(%)': None,
                     '공급가 확인': '', '출처': set(), '수집일': set()}
        return by[n]

    for r in naver_rows or []:
        x = row(r['키워드'])
        x['네이버 월검색'] = r.get('월 검색수 합계')
        x['네이버 클릭수'] = r.get('월 클릭수')
        x['네이버 경쟁'] = r.get('경쟁정도')
        x['출처'].add('네이버 검색광고')
        x['수집일'].add(today)
    for r in tool_rows or []:
        x = row(r['키워드'])
        for src, dst in (('검색량', '툴 검색량'), ('상품수', '툴 상품수'), ('판매량', '툴 판매량'), ('증가율', '증가율(%)')):
            if r.get(src) not in (None, '') and x[dst] is None:
                x[dst] = r[src]
        if x['네이버 경쟁'] is None and isinstance(r.get('경쟁강도'), str):
            x['네이버 경쟁'] = r['경쟁강도'].replace('보통', '중간').replace(' ', '')
        x['출처'].add(r.get('도구', '키워드 툴'))
        if r.get('수집일'):
            x['수집일'].add(r['수집일'])
    for x in by.values():
        mp = prices.get(norm(x['키워드']))
        if mp:
            x['쿠팡 중간가'] = mp.get('중간 가격') or mp.get('판매가')
            x['쿠팡 리뷰 중간값'] = mp.get('리뷰 중간값')
            x['쿠팡 광고(%)'] = mp.get('광고 비중(%)')
            x['출처'].add('쿠팡 시세(' + str(mp.get('출처', '')) + ')')
            x['수집일'].add(str(mp.get('date', '')))
        sp = supply.get(norm(x['키워드']))
        if sp and sp.get('items'):
            x['공급가 확인'] = f"{len(sp['items'])}개 ({sp.get('date', '')})"
        search = x['네이버 월검색'] or (x['툴 검색량'] if isinstance(x['툴 검색량'], (int, float)) else None)
        growth = x['증가율(%)'] if isinstance(x['증가율(%)'], (int, float)) else None
        market = {'리뷰 중간값': mp.get('리뷰 중간값'), '광고 비중(%)': mp.get('광고 비중(%)'),
                  '최저가': mp.get('최저가'), '최고가': mp.get('최고가')} if mp and mp.get('리뷰 중간값') is not None else None
        sc = scoring.score(x['키워드'], '', search, growth, x['네이버 경쟁'], market, None, None, 5000,
                           len(sp['items']) if sp and sp.get('items') else 0, bool(sp and sp.get('date') == today))
        x['예비 점수(75)'] = round(sc['수요 점수'] + sc['경쟁 점수'] + sc['차별화 점수'] + sc['안정성 점수'], 1)
        x['위험'] = ', '.join(sc['위험'])
        x['근거'] = sc['근거']
        x['출처'] = ', '.join(sorted(x['출처']))
        x['수집일'] = ', '.join(sorted(d for d in x['수집일'] if d))
        n_src = sum([x['네이버 월검색'] is not None, x['툴 검색량'] is not None, x['쿠팡 리뷰 중간값'] is not None])
        x['데이터 신뢰도'] = '높음' if n_src >= 3 else '중간' if n_src == 2 else '낮음'
    out = list(by.values())
    out.sort(key=lambda r: -r['예비 점수(75)'])
    return out


def save(path, seed, naver_rows):
    d = {}
    p = Path(path)
    if p.exists():
        try:
            d = json.loads(p.read_text(encoding='utf-8'))
        except (ValueError, OSError):
            d = {}
    d[norm(seed)] = {'씨앗': seed, 'date': date.today().isoformat(), 'rows': naver_rows}
    p.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')


def load_all_rows(path):
    p = Path(path)
    if not p.exists():
        return []
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
    except (ValueError, OSError):
        return []
    rows, seen = [], set()
    for v in sorted(d.values(), key=lambda v: v.get('date', ''), reverse=True):
        for r in v.get('rows') or []:
            if norm(r['키워드']) not in seen:
                seen.add(norm(r['키워드']))
                rows.append(r)
    return rows


# ------------------------------------------------------------- 구매 의도

BUY_WORDS = ['세트', '대용량', '최저가', '할인', '특가', '구매', '주문', '빅사이즈', '사이즈', '여름', '겨울', '기모', '방수', '무료배송', '묶음', '1+1']
INFO_WORDS = ['추천', '후기', '비교', '순위', '방법', '뜻', '종류', '차이', '만들기', '하는법']
BRAND_HINT = ['나이키', '아디다스', '룰루레몬', '젝시믹스', '안다르', '뮬라웨어', '다이소', '이케아', '노스페이스']


def intent(keyword):
    """구매 의도 (규칙 기반 추정): 높음 = 바로 살 사람이 치는 말, 정보 탐색 = 비교·후기 단계, 브랜드 = 상표 키워드(사용 금지)."""
    k = (keyword or '').replace(' ', '')
    if any(b in k for b in BRAND_HINT):
        return '⚠️ 브랜드', '타사 상표 — 상품명·태그에 쓰면 안 됨'
    if any(w in k for w in INFO_WORDS):
        return '정보 탐색', '추천·후기·비교 단계 — 상세페이지 비교표로 공략'
    import discover
    hits, strong = discover.target_of(keyword)
    if any(w in k for w in BUY_WORDS) or strong:
        return '구매 의도 높음', ('구체적 타깃' if strong else '구매형 단어') + ' 포함'
    if len(k) >= 6 or hits:
        return '구매 의도 중간', '품목+조건 조합'
    return '구매 의도 낮음', '대표 키워드 — 경쟁 큼'


def analyze(keyword, naver_rows, prices, profit_info=None, limit=15):
    """한 상품의 키워드 분석 묶음: 메인 키워드 지표 + 롱테일(구매 의도 포함) + 쿠팡 경쟁 + 수수료·순이익."""
    n = norm(keyword)
    main = next((r for r in naver_rows if norm(r['키워드']) == n), None)
    lt = []
    for r in longtails(naver_rows, keyword, 50) or sorted(naver_rows, key=lambda x: -(x.get('월 검색수 합계') or 0))[:30]:
        it, why = intent(r['키워드'])
        if it.startswith('⚠️'):
            continue
        lt.append({'키워드': r['키워드'], '월 검색수': r.get('월 검색수 합계'), '경쟁': r.get('경쟁정도'),
                   '월 클릭수': r.get('월 클릭수'), '구매 의도': it, '근거': why})
    order = {'구매 의도 높음': 0, '구매 의도 중간': 1, '정보 탐색': 2, '구매 의도 낮음': 3}
    lt.sort(key=lambda x: (order.get(x['구매 의도'], 9), {'낮음': 0, '중간': 1, '높음': 2}.get(x['경쟁'], 1), -(x['월 검색수'] or 0)))
    mp = prices.get(n) or {}
    it, why = intent(keyword)
    return {
        '키워드': keyword, '데이터': '실데이터(네이버 검색광고)' if naver_rows else '미연결 — 네이버 키 필요',
        '월 검색수': main.get('월 검색수 합계') if main else None, '경쟁(네이버)': main.get('경쟁정도') if main else None,
        '월 클릭수': main.get('월 클릭수') if main else None, '구매 의도': it, '의도 근거': why,
        '쿠팡 중간가': mp.get('중간 가격'), '쿠팡 리뷰 중간값': mp.get('리뷰 중간값'), '쿠팡 광고 비중(%)': mp.get('광고 비중(%)'),
        '쿠팡 로켓 비중(%)': mp.get('로켓 비중(%)'), '쿠팡 시세 확인일': mp.get('date'),
        '롱테일': lt[:limit], '수익': profit_info or {},
    }
