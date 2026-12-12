"""크롬 확장(쇼핑몰 도우미) ↔ 쇼핑몰 프로그램 연결 통로. 내 맥 안(127.0.0.1)에서만 열리고,
크롬 확장에서 온 요청(Origin: chrome-extension://)만 받는다. 바구니 담기, 쿠팡 시세·노출 순위 기록, 차이나꾹 공급가·상세 정보 기록만 한다."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import basket
import chinaggook as cg
import collected
import perf
import recommend
import runlog

BASE = Path(__file__).parent
PORT = 8502


def handle(path, data, base=BASE):
    """요청 처리 (테스트하기 쉽게 서버와 분리)."""
    if path == '/order':   # 확장에서 [차이나꾹 대행신청]을 누르면 발주 장부에 자동 기록 (결제·제출은 안 함)
        import orders_cg
        import sourcing
        page_url = str(data.get('page') or data.get('url') or '').split('#')[0]
        if not page_url.startswith('http'):
            return 400, {'ok': False, 'message': '상품 주소가 없어요.'}
        item = {'상품명': str(data.get('title') or '')[:150], '상품 주소': page_url, '1688 원본': str(data.get('url') or ''),
                '옵션': str(data.get('option') or '')[:100], '수량': int(data.get('qty') or 1), '단가(위안)': data.get('price') or 0}
        try:
            o = orders_cg.add(base / 'chinaggook_orders.json', item, sourcing.load_settings(base / 'settings.json'))
            runlog.record(base / 'automation_log.json', 'order', 1, 0, detail=item['상품명'][:40])
            return 200, {'ok': True, 'message': f"발주 장부 기록 {o['발주ID']} · 예상 총비용 {o['예상 총비용']:,}원"}
        except ValueError as e:
            return 200, {'ok': False, 'message': '⚠️ ' + str(e).split('.')[0] + ' — 그래도 신청하려면 그대로 진행하세요.'}
    if path == '/cg_search':   # 쿠팡 상품 화면 [차이나꾹에서 찾기] → 검색어 정리 + 차이나꾹 검색 주소
        import sourcing
        kw = str(data.get('keyword') or '').strip() or cg.keyword_from_title(data.get('title'))
        tmpl = sourcing.load_settings(base / 'settings.json').get('chinaggook_search_url') or ''
        if not kw:
            return 200, {'ok': False, 'message': '상품명에서 검색어를 찾지 못했어요. 검색어를 직접 적어 주세요.'}
        if '{kw}' not in tmpl:
            return 200, {'ok': False, 'keyword': kw,
                         'message': '차이나꾹 검색 주소가 아직 없어요. 쇼핑몰 프로그램 → 🔌 자동 연결 센터 → 차이나꾹에서 한 번만 등록해 주세요.'}
        return 200, {'ok': True, 'keyword': kw, 'url': cg.search_url(tmpl, kw) + '&stay=1'}
    if path in ('/queue_add', '/queue_next', '/queue_mark', '/queue_stop'):   # 대량 신청 대기열 (신청 버튼은 사장님이 직접)
        import order_queue as oq
        qp = base / 'order_queue.json'
        if path == '/queue_add':
            try:
                row, new = oq.add(qp, {'상품명': data.get('title'), '상품 주소': data.get('page') or data.get('url'), '옵션': data.get('option'),
                                       '수량': data.get('qty'), '단가(위안)': data.get('price'), '쿠팡 주소': data.get('coupang_url'),
                                       '검색어': data.get('keyword'), '사진': data.get('img')})
            except (ValueError, TypeError) as e:
                return 200, {'ok': False, 'message': str(e)}
            c = oq.counts(oq.load(qp))
            return 200, {'ok': True, 'new': new, 'waiting': c['대기'],
                         'message': (f"대기열에 담았어요 (대기 {c['대기']}건)" if new else f"이미 대기열에 있어요 (대기 {c['대기']}건)")}
        if path == '/queue_stop':
            oq.stop(qp)
            return 200, {'ok': True}
        if path == '/queue_mark':
            state = {'done': '신청 완료', 'skip': '건너뜀'}.get(data.get('result'))
            if not state:
                return 400, {'ok': False}
            row, changed = oq.mark(qp, str(data.get('qid') or ''), state)
            if row and changed:
                runlog.record(base / 'automation_log.json', 'order', 1 if state == '신청 완료' else 0, 0,
                              detail=f"대량 신청 {state}: {row['상품명'][:30]}")
            return 200, {'ok': bool(row), 'changed': changed}
        row, c = oq.next_item(qp)
        if not row:
            return 200, {'ok': True, 'done': True, 'counts': c}
        return 200, {'ok': True, 'done': False, 'url': oq.order_url(row), 'item': row, 'counts': c,
                     'total': c['대기'] + c['진행 중'] + c['신청 완료'] + c['건너뜀']}
    if path == '/ping':   # 자동 연결 센터: 연결 통로 동작 확인
        return 200, {'ok': True, 'bridge': 'shop'}
    if path == '/basket':
        it = data.get('item') or {}
        if not it.get('주문 링크') or not it.get('상품명'):
            return 400, {'ok': False, 'error': '상품 정보가 부족해요.'}
        n = basket.add(base / 'basket.json', [it])
        return 200, {'ok': True, 'added': n}
    if path == '/price':
        kw, sm = (data.get('keyword') or '').strip(), data.get('summary') or {}
        if not kw or not sm.get('rec'):
            runlog.record(base / 'automation_log.json', 'coupang_price', 0, 1, ['쿠팡 화면에서 가격을 읽지 못함'], kw)
            return 400, {'ok': False, 'error': '시세 정보가 부족해요.'}
        runlog.record(base / 'automation_log.json', 'coupang_price', 1, 0, detail=kw)
        recommend.remember_price(base / 'market_prices.json', kw,
                                 {'추천 판매가': sm.get('rec'), '중간 가격': sm.get('median'), '경쟁 강도': sm.get('level'),
                                  '리뷰 중간값': sm.get('reviews'), '광고 비중(%)': sm.get('adShare'), '로켓 비중(%)': sm.get('rocketShare'),
                                  '최저가': sm.get('min'), '최고가': sm.get('max'), '상품 수': sm.get('n')})
        import compare
        compare.remember_cards(base / 'coupang_cards.json', kw, data.get('cards') or [])
        return 200, {'ok': True}
    if path == '/supply':  # 차이나꾹 1688상품관 검색 결과 (확장이 화면에서 읽은 이름·가격)
        kw = (data.get('keyword') or '').strip()
        if not kw or not isinstance(data.get('items'), list):
            return 400, {'ok': False, 'error': '공급가 정보가 부족해요.'}
        n = cg.remember_supply(base / 'supply_finds.json', kw, data['items'])
        runlog.record(base / 'automation_log.json', 'supply', 1 if n else 0, 0 if n else 1,
                      [] if n else ['차이나꾹 화면에서 상품 가격을 읽지 못함 (화면 구조 확인 필요)'], kw)
        return 200, {'ok': True, 'saved': n}
    if path == '/product':  # 원클릭 자동화: 차이나꾹 상품 상세 수집
        ok = collected.remember(base / 'collected_products.json', data.get('url', ''), data.get('data') or {})
        runlog.record(base / 'automation_log.json', 'collect', 1 if ok else 0, 0 if ok else 1,
                      [] if ok else ['상세 화면에서 상품명·가격을 읽지 못함 (화면 구조 확인 필요)'], str(data.get('url', ''))[:80])
        return (200, {'ok': True}) if ok else (400, {'ok': False, 'error': '상품 정보를 읽지 못했어요.'})
    if path == '/rank':  # 등록한 상품의 쿠팡 검색 노출 순위
        pid = str(data.get('productId') or '')
        if not pid.isdigit():
            return 400, {'ok': False}
        rank = data.get('rank') if isinstance(data.get('rank'), int) else None
        perf.remember_rank(base / 'ranks.json', str(data.get('keyword') or ''), pid, rank, int(data.get('total') or 0))
        runlog.record(base / 'automation_log.json', 'rank', 1, 0, detail=f"{data.get('keyword')}: {rank or '순위 밖'}")
        return 200, {'ok': True}
    return 404, {'ok': False}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        origin = self.headers.get('Origin', '')
        if origin.startswith('chrome-extension://'):
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.end_headers()
        self.wfile.write(body)

    def _allowed(self):
        return self.headers.get('Origin', '').startswith('chrome-extension://')

    def do_OPTIONS(self):  # noqa: N802
        self._send(200 if self._allowed() else 403, {})

    def do_GET(self):  # noqa: N802
        if self.path == '/config':   # 확장이 읽어 가는 설정 (주소만 · 비밀 정보 없음)
            import sourcing
            sb = sourcing.load_settings(Path(getattr(self.server, 'base', BASE)) / 'settings.json')
            return self._send(200, {'ok': True, 'chinaggook_form_url': sb.get('chinaggook_form_url') or '',
                                    'chinaggook_search_url': sb.get('chinaggook_search_url') or ''})
        self._send(200, {'ok': True, 'app': 'shop'} if self.path == '/ping' else {'ok': False})

    def do_POST(self):  # noqa: N802
        if not self._allowed():
            return self._send(403, {'ok': False, 'error': '확장 프로그램에서 온 요청만 받아요.'})
        try:
            n = int(self.headers.get('Content-Length') or 0)
            data = json.loads(self.rfile.read(min(n, 200000)).decode('utf-8') or '{}')
        except (ValueError, UnicodeDecodeError):
            return self._send(400, {'ok': False})
        self._send(*handle(self.path, data, getattr(self.server, 'base', BASE)))

    def log_message(self, *a):
        pass


def serve(port=PORT, base=BASE):
    httpd = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    httpd.base = Path(base)
    httpd.serve_forever()


if __name__ == '__main__':
    import sys
    serve(int(sys.argv[1]) if len(sys.argv) > 1 else PORT, sys.argv[2] if len(sys.argv) > 2 else BASE)
