import io, os, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import kwimport as k  # noqa: E402
import recommend as rc  # noqa: E402
import sourcing as src  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures')


def test_clip_from_real_browser_picks_keyword_table():
    rows = k.from_clipboard(open(os.path.join(FIX, 'sellerlife_clip.json'), encoding='utf-8').read())
    by = {r['키워드']: r for r in rows}
    assert set(by) == {'빅사이즈 요가복', '요가복 세트', '중년 요가복'}
    assert by['빅사이즈 요가복']['검색량'] == 5230 and by['빅사이즈 요가복']['판매량'] == 12000 and by['요가복 세트']['판매량'] == 90000
    assert [r['키워드'] for r in k.sort_rows(rows)][0] == '빅사이즈 요가복'


def test_tab_separated_and_plain_lines():
    tsv = '키워드\t월간검색수\t경쟁률\n여성 레깅스\t3,000\t0.5\n기모 레깅스\t약 1만\t1.2'
    rows = k.from_clipboard(tsv)
    assert rows[1]['검색량'] == 10000 and rows[0]['경쟁강도'] == 0.5
    plain = k.from_clipboard('캠핑 의자\n접이식 의자\n')
    assert [r['키워드'] for r in plain] == ['캠핑 의자', '접이식 의자']


def test_csv_cp949_and_excel():
    import pandas as pd
    csv = '제목줄\n키워드,검색량,경쟁강도\n샤인머스캣,8000,높음\n'.encode('cp949')
    assert k.from_file('a.csv', csv)[0]['키워드'] == '샤인머스캣'
    pytest.importorskip('openpyxl')
    buf = io.BytesIO()
    pd.DataFrame([['키워드', '검색량'], ['감 선물세트', '1,500']]).to_excel(buf, header=False, index=False)
    assert k.from_file('a.xlsx', buf.getvalue())[0]['검색량'] == 1500
    with pytest.raises(ValueError):
        k.from_file('b.csv', '가,나\n1,2'.encode('utf-8'))


def test_errors():
    with pytest.raises(ValueError):
        k.from_clipboard('')
    with pytest.raises(ValueError):
        k.from_clipboard('{"tables": [[["a","b"],["1","2"]]]}')


def test_bookmarklet_is_read_only():
    js = k.TABLE_BOOKMARKLET
    assert js.startswith('javascript:') and 'fetch(' not in js and '.click()' not in js and '.submit(' not in js


def test_build_today_direct_keywords():
    def search(kw, key, market, size, sort):
        return ([{'상품명': kw, '공급가': 5000, '배송비': 0, '최소구매수량': 1, '사진': '', '주소': 'u/' + kw, '사업자전용': False}], 1)
    rows, errs = rc.build_today([], None, 'K', dict(src.DEFAULTS), {}, search_fn=search,
                                direct=[{'키워드': '캠핑 의자', '월 검색수 합계': 900, '경쟁정도': '낮음'}])
    assert not errs and rows[0]['카테고리'] == '직접 고른 키워드' and rows[0]['월 검색수'] == 900
