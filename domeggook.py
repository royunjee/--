"""도매꾹·도매매 Open API — 상품 검색(getItemList 4.1), 읽기 전용.
주문·결제 기능은 없다. 키는 환경변수 DOMEGGOOK_API_KEY 또는 키체인(shop-domeggook)."""
import json

import requests

import keystore

URL = 'https://domeggook.com/ssl/api/'
SERVICE, KEY_NAME = 'shop-domeggook', 'DOMEGGOOK_API_KEY'
MARKETS = {'supply': '도매매 (위탁·1개부터)', 'dome': '도매꾹 (도매·묶음구매)'}
SORTS = {'se': '정확도순', 'ha': '인기상품순', 'aa': '낮은가격순'}


class DomeError(RuntimeError):
    pass


def api_key(env=None, getter=None):
    getter = getter or (lambda: keystore.get(SERVICE, KEY_NAME, env))
    return getter()


def _int(v):
    try:
        return int(float(str(v).replace(',', '').strip()))
    except (TypeError, ValueError):
        return 0


def _ship_fee(deli):
    """배송비: 판매자 부담(S)이면 0, 그 외는 표시된 금액(없으면 0)."""
    deli = deli or {}
    if str(deli.get('who', '')).upper() == 'S':
        return 0
    return _int(deli.get('fee'))


def search(keyword, key, market='supply', size=50, sort='se', session=None):
    if not (keyword or '').strip():
        raise ValueError('검색어를 입력하세요.')
    session = session or requests
    params = {'ver': '4.1', 'mode': 'getItemList', 'aid': key, 'market': market, 'om': 'json',
              'kw': keyword.strip(), 'sz': max(1, min(int(size), 200)), 'pg': 1, 'so': sort}
    try:
        r = session.get(URL, params=params, timeout=15)
    except requests.RequestException as e:
        raise DomeError(f'네트워크 오류 ({type(e).__name__})') from None
    if r.status_code != 200:
        raise DomeError(f'HTTP {r.status_code}')
    try:
        data = r.json()
    except ValueError:
        raise DomeError('응답을 읽지 못했어요 (키가 잘못됐을 수 있어요).') from None
    root = data.get('domeggook', data)
    if 'errors' in root or 'error' in root:
        msg = json.dumps(root.get('errors') or root.get('error'), ensure_ascii=False)[:200].replace(key, '***')
        raise DomeError(f'도매꾹 오류: {msg}')
    items = ((root.get('list') or {}).get('item')) or []
    if isinstance(items, dict):  # 결과가 1개면 목록이 아닌 하나로 오는 경우
        items = [items]
    out = []
    for it in items:
        price = _int(it.get('price'))
        if price <= 0:
            continue
        mk = it.get('market') or {}
        out.append({'상품명': it.get('title', ''), '공급가': price, '배송비': _ship_fee(it.get('deli')),
                    '배송비 부담': (it.get('deli') or {}).get('who', ''), '최소구매수량': _int(it.get('unitQty')) or 1,
                    '사업자전용': str(it.get('comOnly', '')).lower() in ('true', '1'),
                    '도매매 판매': str(mk.get('supply', '')).lower() in ('true', '1'),
                    '사진': it.get('thumb', ''), '주소': it.get('url', ''), '상품번호': it.get('no', '')})
    total = _int((root.get('header') or {}).get('numberOfItems'))
    return out, total


def rank(items, sell_price, s):
    """국내 공급가 기준 마진: 원가 = 공급가 + 배송비 + 예비비. 판매가가 없으면 목표 마진으로 추천가 계산."""
    from sourcing import profit_at, suggest_price, verdict
    rows = []
    for it in items:
        cost = it['공급가'] + it['배송비'] + int(s['extra_krw'])
        price = sell_price or suggest_price(cost, s['fee_pct'], s['target_margin']) or 0
        p, m = profit_at(price, cost, s['fee_pct'])
        label = verdict(m, s['target_margin'])[0] if price else '계산 불가'
        rows.append({'판정': label, '사진': it['사진'], '상품명': it['상품명'], '공급가': it['공급가'], '배송비': it['배송비'],
                     '총원가': cost, '판매가': price, '1개당 순이익': p, '마진율(%)': m,
                     '최소구매수량': it['최소구매수량'], '주소': it['주소']})
    order = {'✅ 팔 만해요': 0, '⚠️ 마진 낮음': 1, '❌ 손해': 2}
    rows.sort(key=lambda r: (order.get(r['판정'], 3), -(r['1개당 순이익'] or 0)))
    return rows
