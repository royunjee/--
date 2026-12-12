"""v33: 쿠팡 상품 화면 [🔎 차이나꾹에서 찾기] → 검색어 자동 정리 → 차이나꾹 검색 탭 → 공급가가 프로그램에 기록."""
import json, os, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, 'tests'))
import bridge
import chinaggook as cg
from test_supply_e2e import need, _port, PW, EXT

TMPL = 'https://1688.domeggook.com/search?sw={kw}'


def test_keyword_from_title_strips_noise():
    assert cg.keyword_from_title('[홈앤쿡] 접이식 실리콘 밀폐용기 3개입 세트 무료배송') == '접이식 실리콘 밀폐용기 세트'
    assert cg.keyword_from_title('차량용 핸드폰 거치대 1+1 특가') == '차량용 핸드폰 거치대'
    assert cg.keyword_from_title('스텐 텀블러 500ml (블랙)') == '스텐 텀블러'
    assert cg.keyword_from_title('') == ''


def test_bridge_cg_search(tmp_path):
    code, r = bridge.handle('/cg_search', {'title': '[요가랩] 여성 요가복 세트 2개입'}, tmp_path)
    assert code == 200 and not r['ok'] and r['keyword'] == '여성 요가복 세트' and '자동 연결 센터' in r['message']
    (tmp_path / 'settings.json').write_text(json.dumps({'chinaggook_search_url': TMPL}), encoding='utf-8')
    code, r = bridge.handle('/cg_search', {'title': '무시', 'keyword': '요가복'}, tmp_path)
    assert r['ok'] and r['url'] == cg.search_url(TMPL, '요가복') + '&stay=1' and '#sd-supply=' in r['url']
    assert not bridge.handle('/cg_search', {'title': '1+1 특가'}, tmp_path)[1]['ok']


@need
def test_coupang_product_button_opens_chinaggook_and_records_supply(tmp_path):
    import mock_sites
    mport = _port()
    mock = mock_sites.start(str(tmp_path), mport)
    data = tmp_path / 'data'; data.mkdir()
    (data / 'settings.json').write_text(json.dumps({'chinaggook_search_url': TMPL}), encoding='utf-8')
    br = subprocess.Popen([sys.executable, os.path.join(ROOT, 'bridge.py'), '8502', str(data)])
    try:
        time.sleep(1)
        args = json.dumps(['--disable-extensions-except=' + EXT, '--load-extension=' + EXT] + mock_sites.chrome_args(mport))
        script = r"""
const { chromium } = require('%PW%');
(async () => {
  const ctx = await chromium.launchPersistentContext('%PROF%', { headless: false, ignoreHTTPSErrors: true, args: %ARGS% });
  const p = await ctx.newPage();
  await p.goto('https://www.coupang.com/vp/products/123456?itemId=1');
  await p.waitForSelector('#sd-cg-open', { timeout: 20000 });
  await p.click('#sd-cg-open');
  await p.waitForFunction(() => document.querySelector('#sd-cg-kw').value !== '', null, { timeout: 20000 });
  const kw = await p.$eval('#sd-cg-kw', e => e.value);
  await p.fill('#sd-cg-kw', '요가복');
  const [s] = await Promise.all([ctx.waitForEvent('page', pg => pg.url().includes('1688.domeggook.com/search'), { timeout: 20000 }), p.click('#sd-cg-go')]);
  const surl = s.url();
  await new Promise(r => setTimeout(r, 6000));
  const msg = await p.$eval('#sd-cg-msg', e => e.textContent);
  console.log(JSON.stringify({ kw, surl, msg }));
  await ctx.close();
})().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(1); });
""".replace('%PW%', PW).replace('%PROF%', str(tmp_path / 'prof')).replace('%ARGS%', args)
        (tmp_path / 'run.js').write_text(script, encoding='utf-8')
        out = subprocess.run(['xvfb-run', '-a', 'node', 'run.js'], cwd=tmp_path, capture_output=True, text=True, timeout=180)
        r = json.loads(out.stdout.strip().splitlines()[-1])
        assert 'error' not in r, (r, out.stderr[-2000:])
        assert r['kw'] == '여성 요가복 세트'
        assert 'sw=%EC%9A%94%EA%B0%80%EB%B3%B5' in r['surl'] and '✅' in r['msg']
        sup = cg.load_supply(data / 'supply_finds.json')['요가복']['items']
        assert {i['상품명'] for i in sup} == {'여성 요가복 세트 빅사이즈 상하의', '중년 여성 요가 레깅스 하이웨스트', '요가 브라탑 세트'}
    finally:
        br.terminate()
        mock.shutdown()


# ---------------------------------------------------------------- 대량 신청 대기열
import order_queue as oq


def test_queue_add_next_mark_and_duplicates(tmp_path):
    p = tmp_path / 'q.json'
    with __import__('pytest').raises(ValueError):
        oq.add(p, {'상품 주소': 'javascript:x'})
    a, new = oq.add(p, {'상품명': 'A', '상품 주소': 'https://1688.domeggook.com/goods/view?no=1#x', '옵션': '블랙 XL', '수량': 3})
    assert new and a['상품 주소'] == 'https://1688.domeggook.com/goods/view?no=1'
    assert oq.add(p, {'상품 주소': 'https://1688.domeggook.com/goods/view?no=1', '옵션': '블랙 XL'})[1] is False   # 중복 안 담김
    oq.add(p, {'상품명': 'B', '상품 주소': 'https://1688.domeggook.com/goods/view?no=2', '수량': 0})
    r1, c = oq.next_item(p)
    assert r1['상품명'] == 'A' and c['진행 중'] == 1
    assert oq.order_url(r1).endswith(f"#sd-order=chinaggook&qty=3&qid={r1['ID']}&opt=%EB%B8%94%EB%9E%99%20XL")
    assert oq.next_item(p)[0]['ID'] == r1['ID']             # 진행 중인 것을 먼저 (창을 닫았던 경우)
    assert oq.mark(p, r1['ID'], '신청 완료')[1] and not oq.mark(p, r1['ID'], '신청 완료')[1]   # 두 번 와도 한 번만
    r2, _ = oq.next_item(p)
    assert r2['상품명'] == 'B' and r2['수량'] == 1
    oq.stop(p)
    assert oq.counts(oq.load(p)) == {'대기': 1, '진행 중': 0, '신청 완료': 1, '건너뜀': 0}
    assert [r['상품명'] for r in oq.clear(p)] == ['B']


def test_bridge_queue_endpoints(tmp_path):
    code, r = bridge.handle('/queue_add', {'page': 'https://1688.domeggook.com/goods/view?no=9', 'title': '요가복', 'qty': 2}, tmp_path)
    assert r['ok'] and r['new'] and r['waiting'] == 1
    assert not bridge.handle('/queue_add', {'page': 'https://1688.domeggook.com/goods/view?no=9', 'title': '요가복'}, tmp_path)[1]['new']
    r = bridge.handle('/queue_next', {}, tmp_path)[1]
    assert not r['done'] and r['total'] == 1 and '#sd-order=chinaggook&qty=2&qid=' in r['url']
    assert bridge.handle('/queue_mark', {'qid': r['item']['ID'], 'result': 'done'}, tmp_path)[1]['changed']
    assert bridge.handle('/queue_mark', {'qid': 'x', 'result': 'pay'}, tmp_path)[0] == 400
    assert bridge.handle('/queue_next', {}, tmp_path)[1]['done']
    log = json.loads((tmp_path / 'automation_log.json').read_text(encoding='utf-8'))
    assert any('대량 신청 신청 완료' in x['내용'] for x in log)


def test_concept_gate_blocks_ai_until_confirmed():
    import autopilot as ap
    job = {'steps': {k: {'상태': ap.TODO} for k, _ in ap.STEPS}}
    ap.set_step(job, 'detail', ap.NEED, ap.CONCEPT_MEMO)
    jobs = {'a': job}
    assert ap.release_concept_wait(jobs) == 1 and job['steps']['detail']['상태'] == ap.TODO


def test_make_plan_includes_confirmed_concept():
    import gpt
    seen = {}
    orig = gpt.chat_json
    gpt.chat_json = lambda msgs, *a, **k: seen.setdefault('m', msgs) and {'쿠팡상품명': 'x'}
    try:
        try:
            gpt.make_plan({'상품명': 'A'}, {}, 'k', concept='문제 해결형: 불편 → 해결')
        except Exception:  # noqa: BLE001 — normalize 형식은 여기서 상관없음
            pass
    finally:
        gpt.chat_json = orig
    assert '사장님이 확정한 상세페이지 컨셉' in seen['m'][1]['content'] and '불편 → 해결' in seen['m'][1]['content']


@need
def test_bulk_queue_opens_forms_one_by_one_after_submit(tmp_path):
    """대기열 2개: 첫 신청서 자동 입력 → 사장님이 [신청](submit) → 두 번째 신청서가 자동으로 열림. 제출은 테스트가 직접 누름."""
    import mock_sites
    mport = _port()
    mock = mock_sites.start(str(tmp_path), mport)
    data = tmp_path / 'data'; data.mkdir()
    for n in (1, 2):
        oq.add(data / 'order_queue.json', {'상품명': f'상품{n}', '상품 주소': f'https://1688.domeggook.com/goods/view?no={n}', '수량': n + 4})
    br = subprocess.Popen([sys.executable, os.path.join(ROOT, 'bridge.py'), '8502', str(data)])
    try:
        time.sleep(1)
        args = json.dumps(['--disable-extensions-except=' + EXT, '--load-extension=' + EXT] + mock_sites.chrome_args(mport))
        script = r"""
const { chromium } = require('%PW%');
(async () => {
  const ctx = await chromium.launchPersistentContext('%PROF%', { headless: false, ignoreHTTPSErrors: true, args: %ARGS% });
  const p = await ctx.newPage();
  const f1p = ctx.waitForEvent('page', pg => pg.url().includes('chinaggook.domeggook.com'), { timeout: 30000 });
  await p.goto('https://1688.domeggook.com/#sd-queue=start');
  const f1 = await f1p;
  await f1.waitForSelector('#q', { timeout: 20000 });
  await f1.waitForFunction(() => document.getElementById('q').value !== '', null, { timeout: 20000 });
  await f1.waitForFunction(() => document.body.innerText.includes('대량 신청 1 / 2'), null, { timeout: 10000 });
  const v1 = await f1.evaluate(() => ({ q: document.getElementById('q').value, tel: document.getElementById('tel').value, sub: window.__submitted || 0 }));
  const f2p = ctx.waitForEvent('page', pg => pg.url().includes('chinaggook.domeggook.com') && pg !== f1, { timeout: 30000 });
  await f1.click('button[type=submit]');          // 사장님이 [신청하기]를 누름
  const f2 = await f2p;
  await f2.waitForSelector('#q', { timeout: 20000 });
  await f2.waitForFunction(() => document.getElementById('q').value !== '', null, { timeout: 20000 });
  const v2 = await f2.evaluate(() => ({ q: document.getElementById('q').value, sub: window.__submitted || 0, bar: document.body.innerText.includes('대량 신청 2 / 2') }));
  await new Promise(z => setTimeout(z, 1500));
  const productTabs = ctx.pages().filter(x => x.url().includes('goods/view')).length;
  console.log(JSON.stringify({ v1, v2, productTabs }));
  await ctx.close();
})().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(1); });
""".replace('%PW%', PW).replace('%PROF%', str(tmp_path / 'prof')).replace('%ARGS%', args)
        (tmp_path / 'run.js').write_text(script, encoding='utf-8')
        out = subprocess.run(['xvfb-run', '-a', 'node', 'run.js'], cwd=tmp_path, capture_output=True, text=True, timeout=180)
        r = json.loads(out.stdout.strip().splitlines()[-1])
        assert 'error' not in r, (r, out.stderr[-2000:])
        assert r['v1'] == {'q': '5', 'tel': '', 'sub': 0}           # 수량 자동 · 연락처는 안 채움 · 자동 제출 안 함
        assert r['v2']['q'] == '6' and r['v2']['sub'] == 0 and r['v2']['bar']
        assert r['productTabs'] == 0                                  # 상품 탭은 정리됨
        q = oq.load(data / 'order_queue.json')
        assert [x['상태'] for x in q] == ['신청 완료', '진행 중']
    finally:
        br.terminate()
        mock.shutdown()


@need
def test_coupang_search_bulk_check_opens_chinaggook_searches(tmp_path):
    import mock_sites
    mport = _port()
    mock = mock_sites.start(str(tmp_path), mport)
    data = tmp_path / 'data'; data.mkdir()
    (data / 'settings.json').write_text(json.dumps({'chinaggook_search_url': TMPL}), encoding='utf-8')
    br = subprocess.Popen([sys.executable, os.path.join(ROOT, 'bridge.py'), '8502', str(data)])
    try:
        time.sleep(1)
        args = json.dumps(['--disable-extensions-except=' + EXT, '--load-extension=' + EXT] + mock_sites.chrome_args(mport))
        script = r"""
const { chromium } = require('%PW%');
(async () => {
  const ctx = await chromium.launchPersistentContext('%PROF%', { headless: false, ignoreHTTPSErrors: true, args: %ARGS% });
  const p = await ctx.newPage();
  await p.goto('https://www.coupang.com/np/search?q=%EC%9A%94%EA%B0%80%EB%B3%B5');
  await p.waitForSelector('.sd-bulk-cb', { timeout: 20000 });
  const boxes = await p.$$('.sd-bulk-cb');
  await boxes[0].click(); await boxes[1].click();
  const url = p.url();
  await p.click('#sd-bulk-go');
  await p.waitForFunction(() => /검색 탭 \d개/.test(document.getElementById('sd-bulk-msg').textContent), null, { timeout: 20000 });
  await new Promise(r => setTimeout(r, 5000));
  const msg = await p.$eval('#sd-bulk-msg', e => e.textContent);
  const tabs = ctx.pages().map(x => x.url()).filter(u => u.includes('1688.domeggook.com/search'));
  console.log(JSON.stringify({ n: boxes.length, stayed: url === p.url(), msg, tabs }));
  await ctx.close();
})().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(1); });
""".replace('%PW%', PW).replace('%PROF%', str(tmp_path / 'prof')).replace('%ARGS%', args)
        (tmp_path / 'run.js').write_text(script, encoding='utf-8')
        out = subprocess.run(['xvfb-run', '-a', 'node', 'run.js'], cwd=tmp_path, capture_output=True, text=True, timeout=180)
        r = json.loads(out.stdout.strip().splitlines()[-1])
        assert 'error' not in r, (r, out.stderr[-2000:])
        assert r['n'] >= 2 and r['stayed'] and '2개' in r['msg'] and len(r['tabs']) == 2   # 체크해도 상품 화면으로 안 넘어감 · 검색 탭은 남아 있음
        assert set(cg.load_supply(data / 'supply_finds.json'))   # 결과가 프로그램에 기록됨
    finally:
        br.terminate()
        mock.shutdown()
