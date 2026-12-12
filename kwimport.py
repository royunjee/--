"""키워드 사이트(셀러라이프 등) 결과 가져오기: 화면 표 복사(북마크 버튼) 또는 엑셀·CSV 파일.
열 이름을 보고 키워드·검색량·경쟁·판매량·매출·상품수를 찾아 하나의 표로 만든다."""
import io
import json
import re

# 화면에 보이는 표(<table> 또는 role=grid/row 형태)를 그대로 복사하는 북마크 버튼
_TABLE_JS = r"""(()=>{const out=[];
document.querySelectorAll('table').forEach(t=>{const rows=[...t.querySelectorAll('tr')].map(r=>[...r.querySelectorAll('th,td')].map(c=>c.innerText.trim()));if(rows.length>1)out.push(rows);});
const grids=[...document.querySelectorAll('[role=grid],[role=table]')];
grids.forEach(g=>{const rows=[...g.querySelectorAll('[role=row]')].map(r=>[...r.querySelectorAll('[role=columnheader],[role=cell],[role=gridcell]')].map(c=>c.innerText.trim()));if(rows.length>1)out.push(rows);});
const s=JSON.stringify({kind:'tables',url:location.href,tables:out});
if(!out.length){alert('표를 찾지 못했어요. 엑셀 다운로드가 있으면 그 파일을 프로그램에 넣어 주세요.');return;}
navigator.clipboard.writeText(s).then(()=>alert('표 '+out.length+'개를 복사했어요. 쇼핑몰 프로그램 [키워드 가져오기]에 붙여 넣으세요.'),()=>prompt('Command+C로 복사하세요.',s))})();"""
TABLE_BOOKMARKLET = 'javascript:' + ''.join(l.strip() for l in _TABLE_JS.splitlines())

COLS = {
    '키워드': ['키워드', '검색어', 'keyword', '연관키워드', '연관 키워드'],
    '검색량': ['검색량', '검색수', '월간검색', '월간 검색', '월 검색', '총검색', '조회수'],
    '경쟁강도': ['경쟁강도', '경쟁 강도', '경쟁률', '경쟁도', '경쟁'],
    '판매량': ['판매량', '6개월 판매', '판매수'],
    '매출': ['매출'],
    '상품수': ['상품수', '상품 수', '등록상품', '쇼핑상품'],
    '증가율': ['증가율', '성장률', '전월대비', '전월 대비', '증감'],
    '클릭수': ['클릭수', '클릭 수'],
    '평균가': ['평균가', '평균 가격', '평균판매가'],
}
TOOLS = ['아이템스카우트', '셀러라이프', 'GPT셀러', '판다랭크', '기타']


def _num(v):
    s = str(v or '').replace(',', '').replace('회', '').replace('개', '').replace('원', '').strip()
    m = re.match(r'^[<>~약]*\s*(\d+(?:\.\d+)?)\s*(만|천|억)?', s)
    if not m:
        return None
    n = float(m.group(1)) * {'만': 1e4, '천': 1e3, '억': 1e8, None: 1}[m.group(2)]
    return int(n) if n == int(n) else n


def _map_header(header):
    found = {}
    for i, h in enumerate(header):
        hh = str(h).replace('\n', ' ').strip().lower()
        for key in ('증가율', '클릭수', '평균가', '상품수', '판매량', '매출', '경쟁강도', '검색량', '키워드'):
            names = COLS[key]
            if key not in found and any(n.lower() in hh for n in names):
                found[key] = i
                break
    return found


def from_rows(rows):
    """[[헤더...], [값...], ...] → 표준 키워드 행. 키워드 열이 없으면 빈 목록."""
    if not rows or len(rows) < 2:
        return []
    hdr_i = next((i for i, r in enumerate(rows[:5]) if '키워드' in _map_header(r)), None)
    if hdr_i is None:
        return []
    m = _map_header(rows[hdr_i])
    out, seen = [], set()
    for r in rows[hdr_i + 1:]:
        if m['키워드'] >= len(r):
            continue
        kw = str(r[m['키워드']]).strip()
        if not kw or kw in seen or kw.lower() == 'nan':
            continue
        seen.add(kw)
        row = {'선택': False, '키워드': kw}
        for k in ('검색량', '경쟁강도', '판매량', '매출', '상품수', '증가율', '클릭수', '평균가'):
            if k in m and m[k] < len(r):
                row[k] = r[m[k]] if k == '경쟁강도' and _num(r[m[k]]) is None else _num(r[m[k]])
        out.append(row)
    return out


def from_clipboard(raw):
    raw = (raw or '').strip()
    if not raw:
        raise ValueError('붙여 넣은 내용이 없어요.')
    if raw.startswith('{'):
        try:
            d = json.loads(raw)
        except ValueError:
            raise ValueError('내용이 잘렸어요. 다시 복사해 주세요.') from None
        best = []
        for t in d.get('tables', []):
            rows = from_rows(t)
            if len(rows) > len(best):
                best = rows
        if not best:
            raise ValueError('키워드 열이 있는 표를 찾지 못했어요.')
        return best
    # 탭으로 구분된 표(엑셀·구글시트에서 복사)
    rows = [ln.split('\t') for ln in raw.splitlines() if ln.strip()]
    got = from_rows(rows)
    if not got:  # 키워드만 줄마다 적은 경우
        got = [{'선택': False, '키워드': ln.strip()} for ln in raw.splitlines() if ln.strip() and '\t' not in ln][:300]
    return got


def from_file(name, data):
    import pandas as pd
    if name.lower().endswith('.csv'):
        import csv
        text = None
        for enc in ('utf-8-sig', 'cp949'):
            try:
                text = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValueError('파일 글자를 읽지 못했어요 (UTF-8/CP949 아님).')
        rows = [r for r in csv.reader(io.StringIO(text))]
        got = from_rows(rows)
        if not got:
            raise ValueError('파일에서 "키워드" 열을 찾지 못했어요.')
        return got
    try:
        df = pd.read_excel(io.BytesIO(data), header=None, dtype=str)
    except ImportError:
        raise ValueError('엑셀을 읽는 부품(openpyxl)이 없어요. 프로그램을 [쇼핑몰켜기]로 다시 켜면 자동 설치돼요.') from None
    rows = df.fillna('').values.tolist()
    got = from_rows(rows)
    if not got:
        raise ValueError('파일에서 "키워드" 열을 찾지 못했어요.')
    return got


def sort_rows(rows):
    """검색량 많고 경쟁 낮은 순 (경쟁이 글자면 낮음<중간<높음)."""
    lvl = {'낮음': 0, '보통': 1, '중간': 1, '높음': 2, '매우높음': 3}
    def comp(r):
        c = r.get('경쟁강도')
        if isinstance(c, (int, float)):
            return c
        return lvl.get(str(c or '').replace(' ', ''), 1.5)
    return sorted(rows, key=lambda r: (comp(r), -(r.get('검색량') or 0)))


def merge_tool(saved, new_rows, tool):
    """도구별로 따로 보관: 같은 도구 자료는 새것으로 바꾸고, 다른 도구 자료는 그대로 둔다."""
    keep = [r for r in saved if r.get('도구', '기타') != tool]
    from datetime import date
    return keep + [dict(r, 도구=tool, 수집일=date.today().isoformat()) for r in new_rows]
