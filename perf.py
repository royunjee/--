"""등록 후 성과: ① 판매 실적 (쿠팡 WING 주문 API, 조회만) ② 검색 노출 순위 (크롬 확장이 쿠팡 검색 화면에서 내 상품 위치를 찾음)
③ 클릭률 — 쿠팡이 공식 API로 주지 않음 → '미연결' (WING 화면에서 확인). ④ 개선안 (규칙 기반, 근거 표시).
판매·노출 숫자는 실제로 가져온 것만 쓰고, 없으면 '미확인'으로 둔다."""
import json
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

import coupang_api as cp

ORDERS_PATH = '/v2/providers/openapi/apis/api/v4/vendors/{vendor}/ordersheets'
PRODUCT_PATH = '/v2/providers/seller_api/apis/api/v1/marketplace/seller-products/{sid}'
ORDER_STATUSES = ['ACCEPT', 'INSTRUCT', 'DEPARTURE', 'DELIVERING', 'FINAL_DELIVERY']


def orders_by_product(creds, days=30, send=None):
    """최근 days일 주문을 상태별로 조회해 sellerProductId별 판매 수량·매출 합계 (판매자배송 주문 기준, 로켓그로스 주문은 별도 API)."""
    import coupang_upload as cu
    send = send or cu._send
    end = date.today()
    start = end - timedelta(days=min(days, 30))
    out = {}
    for stt in ORDER_STATUSES:
        d = send('GET', ORDERS_PATH.format(vendor=creds[2]),
                 {'createdAtFrom': start.isoformat(), 'createdAtTo': end.isoformat(), 'status': stt, 'maxPerPage': 50}, None, creds)
        for o in d.get('data') or []:
            for it in o.get('orderItems') or []:
                sid = str(it.get('sellerProductId') or '')
                rec = out.setdefault(sid, {'판매 수량': 0, '매출(원)': 0, '주문 건수': 0})
                rec['판매 수량'] += int(it.get('shippingCount') or 0)
                rec['매출(원)'] += int(float(it.get('orderPrice') or 0))
                rec['주문 건수'] += 1
    return out


def product_info(creds, seller_product_id, send=None):
    """등록한 상품의 상태와 쿠팡 상품번호(productId, 승인 후 생김)."""
    import coupang_upload as cu
    send = send or cu._send
    d = (send('GET', PRODUCT_PATH.format(sid=seller_product_id), None, None, creds).get('data') or {})
    return {'상태': d.get('statusName', ''), 'productId': d.get('productId')}


def rank_url(keyword, product_id):
    return 'https://www.coupang.com/np/search?q=' + quote(keyword) + f'#sd-rank={product_id}'


def load_ranks(path):
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    except (ValueError, OSError):
        return {}


def remember_rank(path, keyword, product_id, rank, total):
    d = load_ranks(path)
    d.setdefault(str(product_id), []).append({'날짜': date.today().isoformat(), '키워드': keyword, '순위': rank, '확인 상품 수': total})
    d[str(product_id)] = d[str(product_id)][-60:]
    Path(path).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')


def suggestions(rank_hist, sales, market, my_price, analysis):
    """규칙 기반 개선안: (우선순위, 제안, 근거)."""
    out = []
    last = rank_hist[-1] if rank_hist else None
    lt = [x['키워드'] for x in (analysis or {}).get('롱테일', []) if x.get('구매 의도') == '구매 의도 높음'][:5]
    if not rank_hist:
        out.append(('높음', '검색 노출 순위를 먼저 확인하세요 ([노출 순위 확인]).', '노출 자료 없음'))
    elif last['순위'] is None:
        out.append(('높음', '메인 키워드 검색 상위에 안 보여요. 상품명 앞부분을 구매 의도 높은 롱테일로 바꾸고 검색태그를 보강하세요: ' + ', '.join(lt),
                    f"'{last['키워드']}' 상위 {last['확인 상품 수']}개 안에 없음"))
    elif last['순위'] > 20:
        out.append(('중간', '1페이지 밖이에요. 롱테일 키워드로 상품명을 좁히고 대표 이미지를 바꿔 보세요.', f"현재 {last['순위']}위"))
    if len(rank_hist) >= 2 and rank_hist[-1]['순위'] and rank_hist[-2]['순위'] and rank_hist[-1]['순위'] > rank_hist[-2]['순위'] + 5:
        out.append(('중간', '순위가 떨어지고 있어요. 가격·리뷰를 경쟁 상품과 비교하세요.', f"{rank_hist[-2]['순위']}위 → {rank_hist[-1]['순위']}위"))
    if sales is not None:
        if sales.get('판매 수량', 0) == 0 and last and last['순위'] and last['순위'] <= 20:
            out.append(('높음', '노출은 되는데 안 팔려요 → 대표 이미지·가격·첫 화면 문구를 바꿔 보세요 (AI 채팅으로 수정).',
                        f"{last['순위']}위 노출 · 최근 30일 판매 0"))
    else:
        out.append(('낮음', '판매 실적은 쿠팡 API 연결 후 보여요.', '판매 자료 미연결'))
    if market and my_price and market.get('중간 가격') and my_price > market['중간 가격'] * 1.15:
        out.append(('중간', f"판매가가 경쟁 중간가보다 15% 이상 높아요 ({my_price:,}원 vs {market['중간 가격']:,}원). 구성(세트)으로 차별화하거나 가격 조정 검토.",
                    '쿠팡 시세 기록'))
    if market and (market.get('리뷰 중간값') or 0) >= 500:
        out.append(('중간', '경쟁 상품 리뷰가 많아요 → 체험단보다 롱테일 키워드·구성 차별화가 효과적.', f"리뷰 중간값 {market['리뷰 중간값']}"))
    out.append(('정보', '클릭률(CTR)은 쿠팡이 공식 API로 주지 않아요 → WING 판매분석·광고 보고서에서 확인하세요.', '미연결'))
    order = {'높음': 0, '중간': 1, '낮음': 2, '정보': 3}
    return sorted(out, key=lambda x: order[x[0]])
