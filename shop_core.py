"""쇼핑몰 분석기의 화면(UI)과 분리된 계산·저장·API 로직.
Streamlit 없이 테스트할 수 있도록 app.py에서 분리했다."""
import json
import os
import shutil
from datetime import date, datetime
from pathlib import Path

import requests

# ---------------------------------------------------------------- 계산

def calc_profit(price, cost, shipping, reserve, fee_pct):
    """1개당 예상 순이익(원)과 마진율(%). 광고비·세금·인건비는 포함하지 않음."""
    profit = price - cost - shipping - reserve - price * fee_pct / 100
    margin = round(profit / price * 100, 1) if price else None
    return round(profit), margin


def hypothesis_score(demand, competition, visibility):
    """사용자 가정값으로 만든 휴리스틱(0~10). 실제 판매 확률이 아님."""
    return round(0.4 * demand + 0.3 * (10 - competition) + 0.3 * visibility, 2)


def make_candidate(name, market, price, cost, shipping, reserve, fee, demand, competition, visibility, source):
    profit, margin = calc_profit(price, cost, shipping, reserve, fee)
    return {'상품': name, '마켓': market, '판매가': price, '매입원가': cost, '배송·포장': shipping,
            '반품·기타': reserve, '수수료율': fee, '예상순이익': profit,
            '예상마진율': margin if margin is not None else 0,
            '수요(가정)': demand, '경쟁(가정)': competition, '노출(가정)': visibility,
            '가설점수(10점)': hypothesis_score(demand, competition, visibility), '확인 검색어': source}

# ---------------------------------------------------------------- 저장

class CorruptDBError(RuntimeError):
    pass


def load_rows(path):
    """파일이 없으면 빈 목록. 파일이 깨졌으면 백업을 만들고 오류를 알림
    (예전에는 조용히 빈 목록을 돌려줘서, 다음 저장 때 기존 데이터가 덮어써졌다)."""
    path = Path(path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, list):
            raise ValueError('목록 형식이 아님')
        return data
    except (ValueError, OSError) as e:
        backup = path.with_name(f'{path.stem}.broken-{datetime.now():%Y%m%d-%H%M%S}{path.suffix}')
        shutil.copy2(path, backup)
        raise CorruptDBError(f'{path.name} 파일을 읽을 수 없어 {backup.name}으로 백업했습니다. ({e})') from None


def save_rows(path, rows):
    """임시 파일에 먼저 쓰고 교체 → 저장 중 꺼져도 파일이 반쯤 깨지지 않음."""
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, path)

# ---------------------------------------------------------------- 네이버 쇼핑인사이트 (NAVER API HUB, 읽기 전용)

HUB_URL = 'https://naverapihub.apigw.ntruss.com/shopping/v1/category/keywords'
ENV_ID, ENV_SECRET = 'NAVER_HUB_CLIENT_ID', 'NAVER_HUB_CLIENT_SECRET'

# 네이버쇼핑 최상위 분야 코드(cat_id). 정확한 하위 분야는 네이버쇼핑에서 분야 클릭 후 주소의 cat_id로 확인.
TOP_CATEGORIES = {
    '50000000': '패션의류', '50000001': '패션잡화', '50000002': '화장품/미용', '50000003': '디지털/가전',
    '50000004': '가구/인테리어', '50000005': '출산/육아', '50000006': '식품', '50000007': '스포츠/레저',
    '50000008': '생활/건강', '50000009': '여가/생활편의',
}
AGE_CODES = ['10', '20', '30', '40', '50', '60']


class NaverAPIError(RuntimeError):
    """키가 들어가지 않은 안전한 메시지만 담는다."""


def hub_credentials(env=None):
    env = os.environ if env is None else env
    cid, sec = env.get(ENV_ID, '').strip(), env.get(ENV_SECRET, '').strip()
    return (cid, sec) if cid and sec else None


def build_keyword_trend_body(category, keywords, start, end, time_unit='month', gender='', ages=None, device=''):
    kws = [k.strip() for k in keywords if k and k.strip()]
    if not kws:
        raise ValueError('키워드를 1개 이상 입력하세요.')
    if len(kws) > 5:
        raise ValueError('키워드는 한 번에 최대 5개까지 비교할 수 있습니다.')
    if not str(category).isdigit():
        raise ValueError('분야 코드는 숫자(cat_id)여야 합니다.')
    if start < date(2017, 8, 1):
        raise ValueError('2017-08-01 이후 날짜만 조회할 수 있습니다.')
    if start > end:
        raise ValueError('시작일이 종료일보다 늦습니다.')
    if time_unit not in ('date', 'week', 'month'):
        raise ValueError('구간 단위 오류')
    body = {'startDate': start.isoformat(), 'endDate': end.isoformat(), 'timeUnit': time_unit,
            'category': str(category), 'keyword': [{'name': k, 'param': [k]} for k in kws]}
    if gender in ('m', 'f'):
        body['gender'] = gender
    if device in ('pc', 'mo'):
        body['device'] = device
    if ages:
        bad = [a for a in ages if a not in AGE_CODES]
        if bad:
            raise ValueError(f'연령 코드 오류: {bad}')
        body['ages'] = list(ages)
    return body


def fetch_keyword_trend(body, creds, session=None):
    session = session or requests
    cid, sec = creds
    try:
        r = session.post(HUB_URL, json=body, timeout=15, headers={
            'X-NCP-APIGW-API-KEY-ID': cid, 'X-NCP-APIGW-API-KEY': sec, 'Content-Type': 'application/json'})
    except requests.RequestException as e:
        raise NaverAPIError(f'네트워크 오류 ({type(e).__name__})') from None
    if r.status_code != 200:
        try:
            detail = json.dumps(r.json(), ensure_ascii=False)[:300]
        except ValueError:
            detail = ''
        for s in (cid, sec):
            detail = detail.replace(s, '***')
        hint = {401: '키가 틀렸거나 만료됨', 403: 'API HUB에서 쇼핑인사이트 사용 신청/권한 확인 필요',
                429: '호출 한도 초과'}.get(r.status_code, '')
        raise NaverAPIError(f'HTTP {r.status_code} {hint} {detail}'.strip())
    return r.json()


def trend_rows(resp):
    """API 응답 → [{'키워드','기간','상대값'}] (표·차트용)."""
    out = []
    for res in resp.get('results', []):
        for d in res.get('data', []):
            out.append({'키워드': res.get('title', ''), '기간': d.get('period', ''), '상대값': d.get('ratio')})
    return out


def trend_summary(resp, recent=3):
    """키워드별 평균 상대값과 '최근 N구간 평균 ÷ 직전 N구간 평균' 변화율.
    모든 값은 같은 요청 안에서만 비교 가능한 상대값(최대=100)이며 실제 검색·판매 수가 아님."""
    out = []
    for res in resp.get('results', []):
        vals = [d['ratio'] for d in res.get('data', []) if isinstance(d.get('ratio'), (int, float))]
        avg = round(sum(vals) / len(vals), 1) if vals else None
        change = None
        if len(vals) >= 2 * recent:
            prev, last = vals[-2 * recent:-recent], vals[-recent:]
            p = sum(prev) / recent
            if p > 0:
                change = round((sum(last) / recent / p - 1) * 100, 1)
        out.append({'키워드': res.get('title', ''), '구간 수': len(vals), '평균 상대값': avg,
                    f'최근 {recent}구간 변화율(%)': change})
    out.sort(key=lambda r: (r['평균 상대값'] is not None, r['평균 상대값'] or 0), reverse=True)
    return out
