import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import basket  # noqa: E402


def it(name, link, profit, cost=10000):
    return {'출처': '도매매', '상품명': name, '공급가(원)': cost, '판매가(원)': 20000, '1개당 순이익': profit,
            '마진율(%)': 20.0, '주문 링크': link}


def test_add_dedupes_by_link(tmp_path):
    p = tmp_path / 'basket.json'
    assert basket.add(p, [it('a', 'u1', 3000), it('b', 'u2', 5000)]) == 2
    assert basket.add(p, [it('a again', 'u1', 3000), it('c', 'u3', 1000)]) == 1
    rows = basket.load(p)
    assert len(rows) == 3 and all(r['상태'] == '담김' and r['수량'] == 1 for r in rows)


def test_sort_and_summary(tmp_path):
    p = tmp_path / 'basket.json'
    basket.add(p, [it('a', 'u1', 3000), it('b', 'u2', 5000), it('c', 'u3', 9000)])
    rows = basket.load(p)
    rows[2]['상태'] = '취소'
    rows[0]['수량'] = 2
    srt = basket.sorted_rows(rows)
    assert [r['상품명'] for r in srt] == ['b', 'a', 'c']
    sm = basket.summary(rows)
    assert sm == {'상품 수': 2, '예상 매입액': 30000, '예상 총이익': 11000, '주문 대기': 2}
