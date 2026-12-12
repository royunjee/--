"""실제 실행 점검 (사장님 맥에서도 그대로): python3 -m shop2.selftest
테스트용 샘플 상품 3개(요가복·필라테스복·운동바지)로 → 등록 데이터 생성 → 마진 검증 → 상세페이지 HTML 파일 → 쿠팡 연결 테스트 → 로그 출력.
샘플 값은 '시험용 가정'이에요 (실제 상품·가격 아님). 별도 DB(shop2_selftest.sqlite3)를 써서 실제 목록은 건드리지 않아요."""
import sys
from pathlib import Path

from . import core, db
from . import coupang as cpg

BASE = Path(__file__).resolve().parent.parent
IMG = 'http://127.0.0.1:{port}/'


def _svg(w, h, color, label):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<rect width="{w}" height="{h}" fill="{color}"/><text x="50%" y="50%" font-size="40" text-anchor="middle" fill="#fff">{label}</text></svg>')


def image_server(folder):
    """시험용 사진(SVG)을 이 맥 안에서만 열리는 주소로 보여 줌 (쿠팡 형식 검사에 http 주소가 필요해서)."""
    import http.server
    import threading
    files = {'main.svg': (800, 800, '#c9b5aa', 'MAIN'), 'd1.svg': (800, 1100, '#97abc0', 'DETAIL 1'), 'd2.svg': (800, 900, '#7b8d76', 'DETAIL 2'),
             'black.svg': (600, 600, '#222', 'BLACK'), 'tall.svg': (400, 1500, '#999', 'TALL')}
    folder.mkdir(parents=True, exist_ok=True)
    for n, (w, h, col, lab) in files.items():
        (folder / n).write_text(_svg(w, h, col, lab), encoding='utf-8')
        try:   # 같은 이름의 PNG도 (영상은 PNG/JPG 사진만 씀)
            from PIL import Image, ImageDraw
            im = Image.new('RGB', (w, h), col)
            ImageDraw.Draw(im).rectangle([20, 20, w - 20, h - 20], outline=(255, 255, 255), width=10)
            im.save(folder / n.replace('.svg', '.png'))
        except ImportError:
            pass

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(folder), **k)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, IMG.format(port=srv.server_address[1])


def samples(u, ext='svg'):
    """시험용 가정값 3개 (실제 상품·가격 아님)."""
    return [x if ext == 'svg' else {k: (v.replace('.svg', '.' + ext) if isinstance(v, str) else v) for k, v in x.items()} for x in _samples(u)]


def _samples(u):
    return [
        {'카테고리': '요가복', '키워드': '요가복 세트', '1688링크': 'https://detail.1688.com/offer/000000000001.html', '원문상품명': '',
         '매입가(위안)': '35', '중국배송비(위안)': '3', '무게(kg)': '0.3', '최소수량': '2', '옵션': '색상=블랙,그레이; 사이즈=S,M,L',
         '이미지': f'{u}main.svg\n{u}d1.svg\n{u}d2.svg', '경쟁가격': '29900, 32900, 27500', '특징': '하이웨스트, 쫀쫀한 밴딩',
         '소재': '나일론 75% 스판 25%', '사이즈표': '사이즈,가슴,허리,엉덩이,총장\nS,76,60,84,88\nM,80,64,88,90\nL,84,68,92,92',
         '색상사진': f'블랙={u}black.svg'},
        {'카테고리': '필라테스복', '키워드': '필라테스 레깅스', '1688링크': 'https://detail.1688.com/offer/000000000002.html',
         '매입가(위안)': '28', '중국배송비(위안)': '3', '무게(kg)': '0.25', '옵션': '색상=블랙,네이비; 사이즈=S,M,L,XL',
         '이미지': f'{u}main.svg\n{u}d1.svg\n{u}d2.svg', '경쟁가격': '24900, 26900', '특징': '9부 기장, 무봉제 허리', '소재': '폴리 80% 스판 20%',
         '사이즈표': '사이즈,허리,엉덩이,허벅지,총장\nS,58,82,48,86\nM,62,86,50,88\nL,66,90,52,90\nXL,70,94,54,92'},
        {'카테고리': '운동바지', '키워드': '조거팬츠 남녀공용', '1688링크': 'https://detail.1688.com/offer/000000000003.html',
         '매입가(위안)': '42', '중국배송비(위안)': '4', '무게(kg)': '0.45', '옵션': '색상=블랙,차콜; 사이즈=M,L,XL',
         '이미지': f'{u}tall.svg\n{u}d1.svg\n{u}nope.svg\n{u}d2.svg', '경쟁가격': '31900, 35900, 33900', '특징': '밴딩 허리, 지퍼 주머니',
         '소재': '면 60% 폴리 40%', '사이즈표': '사이즈,허리,엉덩이,허벅지,밑단,총장\nM,68,100,62,24,98\nL,72,104,64,25,100\nXL,76,108,66,26,102'},
    ]


SAMPLES = samples('https://example.com/')   # (예전 시험 호환용)


def expected_cost(cny, ship, kg, s):
    goods = (cny + ship) * s['rate']
    intl = max(s['intl_min'], kg * s['intl_per_kg'])
    duty = (goods + intl) * s['duty_pct'] / 100
    return round(goods) + round(goods * s['agent_pct'] / 100) + round(intl) + round(duty) + round((goods + intl + duty) * s['import_vat_pct'] / 100)


def run(db_path=None, out_dir=None, creds_fn=None, chrome=None):
    import coupang_api as cp
    from . import detail
    db_path = Path(db_path or BASE / 'shop2_selftest.sqlite3')
    if db_path.exists():
        db_path.unlink()
    out_dir = Path(out_dir or BASE / 'selftest_out')
    out_dir.mkdir(exist_ok=True)
    srv, u = image_server(out_dir / 'img')
    c = db.connect(db_path)
    s = dict(core.COST_DEFAULTS)
    ok = True

    def check(cond, msg):
        nonlocal ok
        print(('  ✅ ' if cond else '  ❌ ') + msg, flush=True)
        ok = ok and cond

    chrome = chrome or detail.find_chrome()
    print('① 상품 3개 → [🛠 자동 제작] (제작 → 크롬 검수 → 자동 수정)')
    check(bool(chrome), f"검수용 크롬: {chrome or '없음 → Google Chrome을 설치하세요'}")
    try:
        import PIL  # noqa: F401
        ext = 'png'
    except ImportError:
        ext = 'svg'
    for d in samples(u, ext):
        pid = db.insert(c, core.from_input(d))
        p = db.get(c, pid)
        out = core.build(p, s, None, chrome)
        db.update(c, pid, out)
        p = db.get(c, pid)
        rep = p['detail_report']
        check(p['detail_status'] == '완성', f"{p['sku']} {p['category']} · 상세페이지 {p['detail_status']} (시도 {rep['attempts']}번)"
              + (f" · 누락 {rep['missing']}" if p['detail_status'] != '완성' else '') + (f" · 문제 {rep['issues']}" if rep['issues'] else ''))
        for line in rep['log']:
            print('       ' + line)
        check(not core.readiness(p), f"{p['sku']} '{p['coupang_name']}' · 옵션 {len(core.option_combos(p['options']))}개 · 판매가 {p['sell_price']:,}원 → 쿠팡 등록 준비 끝")

    print('② 정보가 부족하면 완성으로 치지 않음')
    bad = core.from_input({'카테고리': '요가복', '키워드': '요가 브라탑', '매입가(위안)': '20', '이미지': f'{u}main.svg', '옵션': '사이즈=S,M'})
    r = core.build(dict(bad, id=0, sku='X-0'), s, None, chrome)
    check(r['detail_status'] == '정보 부족' and len(r['detail_report']['missing']) >= 3,
          f"사진 1장·색상·사이즈표·소재 없음 → '{r['detail_status']}' · 누락 표시: {', '.join(r['detail_report']['missing'])}")

    print('③ 마진 계산 검증 (손으로 계산한 값과 비교)')
    for p in db.all_products(c):
        m = core.margin(p, s)
        exp = expected_cost(p['cost_cny'], p['cn_ship_cny'], p['weight_kg'], s)
        check(m['원가']['개당 원가'] == exp, f"{p['sku']} 개당 원가 {m['원가']['개당 원가']:,}원 = 직접 계산 {exp:,}원")
        fee = round(p['sell_price'] * s['fee_pct'] / 100)
        net = p['sell_price'] - fee - exp - s['domestic_krw'] - s['packing_krw'] - s['return_krw'] - s['ad_krw']
        check(abs(m['순이익'] - net) <= 1, f"{p['sku']} 순이익 {m['순이익']:,}원 = 판매가 {p['sell_price']:,} − 수수료 {fee:,} − 원가 − 물류·포장·반품 ({net:,})")
        be = m['손익분기 판매가']
        check(core.margin(p, s, be)['순이익'] >= 0 and core.margin(p, s, be - 100)['순이익'] < 0, f"{p['sku']} 손익분기 판매가 {be:,}원 (100원 낮추면 적자)")

    print('④ 상세페이지 파일 + 화면 캡처')
    for p in db.all_products(c):
        f = out_dir / f"{p['sku']}.html"
        f.write_text('<!doctype html><meta charset="utf-8"><body style="margin:0">' + p['detail_html'], encoding='utf-8')
        shot = screenshot(f, out_dir / f"{p['sku']}.png", chrome)
        check(p['coupang_name'] in p['detail_html'] and p['material'] in p['detail_html'] and 'SIZE' in p['detail_html'],
              f"{f.name} — 상품명·소재·사이즈표 포함" + (f" · 캡처 {shot.name}" if shot else ''))

    print('④-2 디자인 3종 + 상품 영상 (Y-001)')
    from . import video
    y = db.all_products(c)[0]
    rs = detail.produce_all(y, core.notice_lines(None), chrome)
    for t, r0 in rs.items():
        check(r0['status'] == '완성', f"{detail.THEMES[t]['이름']}: {r0['status']} (시도 {r0['attempts']}번)")
        (out_dir / f"{y['sku']}_{t}.html").write_text('<!doctype html><meta charset="utf-8"><body style="margin:0">' + r0['html'], encoding='utf-8')
    ff = video.find_ffmpeg()
    if ff and video.find_font():
        vr = video.make_video(y, out_dir / f"{y['sku']}.mp4")
        w, h, secs = video.probe(ff, out_dir / f"{y['sku']}.mp4") if vr['ok'] else (0, 0, 0)
        check(vr['ok'] and (w, h) == (1080, 1920), f"영상 {vr['message']} → 파일 확인 {w}×{h} {secs:.1f}초")
    else:
        print('  ⚠️ FFmpeg 또는 한글 글꼴이 없어 영상 점검을 건너뜀')

    print('⑤ 쿠팡 API 연결 테스트')
    creds = (creds_fn or cp.credentials)()
    r = cpg.test_connection(creds)
    db.log(c, 'INFO' if r['ok'] else 'WARN', 'coupang_test', r['message'])
    print(('  ✅ ' if r['ok'] else '  ⚠️ ') + r['message'])
    summ = cpg.register_many(db.all_products(c), {}, None,   # 자가 점검은 키가 있어도 절대 실제 전송 안 함 (테스트 모드 검사만)
                             lambda lv, a, m, sku='': db.log(c, lv, a, m, sku),
                             lambda pid, d: db.update(c, pid, d), out_dir / 'upload_log.json')
    check(summ['성공'] == 3 and summ['실패'] == 0, f"등록 데이터 검사 (테스트 모드 · 전송 안 함): 성공 {summ['성공']} · 실패 {summ['실패']}")

    print('⑥ 오류 처리')
    try:
        core.from_input({'키워드': '요가복', '매입가(위안)': '0'})
        check(False, '매입가 0을 막아야 함')
    except ValueError as e:
        db.log(c, 'ERROR', 'save', str(e))
        check(True, f'잘못된 입력을 막고 기록함: {e}')
    stopped = cpg.register_many(db.all_products(c), {'sales_stopped': True}, None, lambda *a: None, lambda *a: None, out_dir / 'x.json')
    check(stopped['성공'] == 0 and '판매중지' in stopped['멈춤'], '판매중지 상태에서 자동 등록 중단')

    print('⑦ 차이나꾹 가져오기 · 가격 제안')
    from . import chinaggook2 as cg2
    sample = ('상품코드 : 600809720503\n여성 하이웨스트 요가 바지\nKRW 12,300원\n¥ 63元\n최소구매수량 1개\n'
              '크기\nS\nM\n색상\n블랙\n12,300원 (63元)\n500개 판매 가능\n그레이\n12,300원 (63元)\n300개 판매 가능\n총 상품금액')
    r = cg2.import_text(c, sample, [], s['rate'], '운동바지', '', '자가점검')
    q = db.get(c, r['saved'][0][0]) if r['saved'] else {}
    check(q.get('cg_code') == '600809720503' and q.get('cost_cny') == 63 and q.get('stock') == 800 and '사이즈=S,M' in q.get('options', ''),
          f"차이나꾹 글자 → 상품 저장: 상품코드 {q.get('cg_code')} · {q.get('cost_cny')}元 · 재고 {q.get('stock')} · {q.get('options')}")
    again = cg2.import_text(c, sample, [], s['rate'], '운동바지', '', '자가점검')
    check(again['saved'] and again['saved'][0][1] == '고침', '같은 상품코드 다시 가져오면 새로 안 만들고 고침 (중복 방지)')
    risky = cg2.import_text(c, sample.replace('600809720503', '600809720504').replace('여성', '룰루 여성'), [], s['rate'])
    check(risky['saved'] and risky['saved'][0][3], '브랜드 모방 단어 경고: ' + ' / '.join(risky['saved'][0][3] if risky['saved'] else []))
    props = core.price_proposals(dict(q, comp_prices=[19900, 22900]), s)
    check(len(props) == 4 and all(x['판매가'] % 10 == 0 for x in props), '가격 제안 4개: ' + ' · '.join(f"{x['이름']} {x['판매가']:,}원(이익 {x['순이익']:,})" for x in props))
    srv.shutdown()
    print('\n— 기록 (최근 12개) —')
    for l in reversed(db.logs(c, 12)):
        print(f"  {l['ts']} {l['level']:5} {l['action']:13} {l['sku']:6} {l['message'][:110]}")
    print('\n결과:', '✅ 모두 통과' if ok else '❌ 실패 있음', f'· 상세페이지 파일·캡처: {out_dir}')
    return ok


def screenshot(html_file, png, chrome):
    import subprocess
    import tempfile
    if not chrome:
        return None
    with tempfile.TemporaryDirectory() as td:
        args = [chrome, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--window-size=860,5200', f'--user-data-dir={td}',
                '--virtual-time-budget=8000', f'--screenshot={png}', Path(html_file).resolve().as_uri()]
        if sys.platform.startswith('linux'):
            args.insert(1, '--no-sandbox')
        try:
            subprocess.run(args, capture_output=True, timeout=60)
        except (subprocess.TimeoutExpired, OSError):
            return None
    return png if Path(png).exists() else None


if __name__ == '__main__':
    sys.exit(0 if run() else 1)
