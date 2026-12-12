"""주문 바구니: 여러 공급처에서 고른 '마진 좋은 상품'을 한곳에 모아 이익 순으로 보고, 주문 화면으로 바로 이동.
실제 결제·주문은 각 공급처 화면에서 사용자가 한다 (도매꾹은 Private API 승인 후 자동 발주 추가 예정)."""
from datetime import datetime

import shop_core as core

STATUSES = ['담김', '주문함', '취소']


def load(path):
    try:
        return core.load_rows(path)
    except core.CorruptDBError:
        return []


def add(path, items):
    """items: [{'출처','상품명','공급가(원)','판매가(원)','1개당 순이익','마진율(%)','주문 링크'}]. 같은 링크는 중복 저장 안 함."""
    rows = load(path)
    have = {r.get('주문 링크') for r in rows if r.get('주문 링크')}
    added = 0
    for it in items:
        link = it.get('주문 링크', '')
        if link and link in have:
            continue
        rows.append({'담은 날': datetime.now().strftime('%m-%d %H:%M'), '상태': '담김', '수량': 1, **it})
        have.add(link)
        added += 1
    core.save_rows(path, rows)
    return added


def summary(rows):
    live = [r for r in rows if r.get('상태') != '취소']
    def num(v):
        try:
            return float(v or 0)
        except (TypeError, ValueError):
            return 0.0
    profit = sum(num(r.get('1개당 순이익')) * max(1, int(num(r.get('수량')) or 1)) for r in live)
    cost = sum(num(r.get('공급가(원)')) * max(1, int(num(r.get('수량')) or 1)) for r in live)
    return {'상품 수': len(live), '예상 매입액': round(cost), '예상 총이익': round(profit),
            '주문 대기': sum(1 for r in live if r.get('상태') == '담김')}


def sorted_rows(rows):
    order = {'담김': 0, '주문함': 1, '취소': 2}
    def num(v):
        try:
            return float(v or 0)
        except (TypeError, ValueError):
            return 0.0
    return sorted(rows, key=lambda r: (order.get(r.get('상태'), 3), -num(r.get('1개당 순이익'))))
