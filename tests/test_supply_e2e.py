"""오늘의 추천 자동화: 프로그램이 연 차이나꾹 1688상품관 검색 탭(#sd-supply=키워드) → 확장이 이름·가격을 읽어 프로그램에 기록 → 탭 스스로 닫힘.
그리고 [추천 구매처 신청서 열기](#sd-order=chinaggook&qty=7) → 아이엠스피드 신청서 자동 입력. 진짜 크롬 + 확장 + bridge."""
import json, os, shutil, subprocess, sys, time
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests'))
PW = '/opt/node22/lib/node_modules/playwright'
EXT = os.path.join(ROOT, 'chrome_extension')
need = pytest.mark.skipif(not (shutil.which('node') and shutil.which('xvfb-run') and shutil.which('openssl') and os.path.isdir(PW)),
                          reason='크롬 확장 시험 환경 없음')


def _port():
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


@need
def test_supply_tab_and_auto_order(tmp_path):
    import mock_sites
    import chinaggook as cg
    mport = _port()
    mock = mock_sites.start(str(tmp_path), mport)
    data = tmp_path / 'data'; data.mkdir()
    br = subprocess.Popen([sys.executable, os.path.join(ROOT, 'bridge.py'), '8502', str(data)])
    url = cg.search_url('https://1688.domeggook.com/search?sw={kw}', '요가복')
    try:
        time.sleep(1)
        args = json.dumps(['--disable-extensions-except=' + EXT, '--load-extension=' + EXT] + mock_sites.chrome_args(mport))
        script = r"""
const { chromium } = require('%PW%');
(async () => {
  const ctx = await chromium.launchPersistentContext('%PROF%', { headless: false, ignoreHTTPSErrors: true, args: %ARGS% });
  const p = await ctx.newPage();
  await p.goto('%URL%');
  const panel = await p.$('#sd-panel');
  await new Promise(r => setTimeout(r, 6000));
  const left = ctx.pages().map(x => x.url()).filter(u => u.includes('search'));
  const q = await ctx.newPage();
  const [f] = await Promise.all([ctx.waitForEvent('page', pg => pg.url().includes('chinaggook'), { timeout: 30000 }),
                                 q.goto('https://1688.domeggook.com/goods/view?no=1#sd-order=chinaggook&qty=7')]);
  await f.waitForSelector('#u', { timeout: 20000 });
  await f.waitForFunction(() => document.getElementById('u').value !== '', null, { timeout: 20000 });
  const v = await f.evaluate(() => ({ u: document.getElementById('u').value, q: document.getElementById('q').value, sub: window.__submitted || 0 }));
  console.log(JSON.stringify({ panel: !!panel, left, form: v }));
  await ctx.close();
})().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(1); });
""".replace('%PW%', PW).replace('%PROF%', str(tmp_path / 'prof')).replace('%ARGS%', args).replace('%URL%', url)
        (tmp_path / 'run.js').write_text(script, encoding='utf-8')
        out = subprocess.run(['xvfb-run', '-a', 'node', 'run.js'], cwd=tmp_path, capture_output=True, text=True, timeout=180)
        r = json.loads(out.stdout.strip().splitlines()[-1])
        assert 'error' not in r, (r, out.stderr[-2000:])
        assert r['left'] == []                       # 검색 탭은 스스로 닫힘
        sup = cg.load_supply(data / 'supply_finds.json')['요가복']['items']
        got = {i['상품명']: i for i in sup}
        assert set(got) == {'여성 요가복 세트 빅사이즈 상하의', '중년 여성 요가 레깅스 하이웨스트', '요가 브라탑 세트'}, got
        assert got['여성 요가복 세트 빅사이즈 상하의']['원화'] == 5132 and got['여성 요가복 세트 빅사이즈 상하의']['MOQ'] == 2
        assert got['중년 여성 요가 레깅스 하이웨스트']['MOQ'] == 3 and got['요가 브라탑 세트']['MOQ'] is None
        assert got['중년 여성 요가 레깅스 하이웨스트']['위안'] == 18.5
        assert got['요가 브라탑 세트']['원화'] == 7390 and got['요가 브라탑 세트']['원본'] == 'https://detail.1688.com/offer/700000000103.html'
        assert got['여성 요가복 세트 빅사이즈 상하의']['주소'] == 'https://1688.domeggook.com/goods/view?no=101'
        f = r['form']
        assert f['u'] == 'https://detail.1688.com/offer/712345678901.html' and f['q'] == '7' and f['sub'] == 0
    finally:
        br.terminate()
        mock.shutdown()


@need
def test_collect_detail_and_rank(tmp_path):
    """원클릭 자동화: 상세 수집(#sd-collect) → 프로그램 기록, 쿠팡 노출 순위(#sd-rank) → 기록. 탭은 스스로 닫힘."""
    import mock_sites
    import collected, perf
    mport = _port()
    mock = mock_sites.start(str(tmp_path), mport)
    data = tmp_path / 'data'; data.mkdir()
    br = subprocess.Popen([sys.executable, os.path.join(ROOT, 'bridge.py'), '8502', str(data)])
    try:
        time.sleep(1)
        args = json.dumps(['--disable-extensions-except=' + EXT, '--load-extension=' + EXT] + mock_sites.chrome_args(mport))
        script = r"""
const { chromium } = require('%PW%');
(async () => {
  const ctx = await chromium.launchPersistentContext('%PROF%', { headless: false, ignoreHTTPSErrors: true, args: %ARGS% });
  const p = await ctx.newPage();
  await p.goto('https://1688.domeggook.com/goods/view?no=1#sd-collect');
  const panel = await p.$('#sd-panel');
  const q = await ctx.newPage();
  await q.goto('https://www.coupang.com/np/search?q=' + encodeURIComponent('요가복') + '#sd-rank=333');
  await new Promise(r => setTimeout(r, 7000));
  console.log(JSON.stringify({ panel: !!panel, left: ctx.pages().map(x => x.url()).filter(u => u.includes('sd-')) }));
  await ctx.close();
})().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(1); });
""".replace('%PW%', PW).replace('%PROF%', str(tmp_path / 'prof')).replace('%ARGS%', args)
        (tmp_path / 'run.js').write_text(script, encoding='utf-8')
        out = subprocess.run(['xvfb-run', '-a', 'node', 'run.js'], cwd=tmp_path, capture_output=True, text=True, timeout=180)
        r = json.loads(out.stdout.strip().splitlines()[-1])
        assert 'error' not in r, (r, out.stderr[-1500:])
        assert r['left'] == [] and r['panel'] is False                 # 수집 탭은 패널 없이 읽고 닫힘
        c = collected.get(data / 'collected_products.json', 'https://1688.domeggook.com/goods/view?no=1')
        assert c['title'] == '여성 요가복 세트 빅사이즈' and c['krw'] == 5132 and c['moq'] == 2
        assert c['options'] == {'색상': ['블랙', '그레이'], '사이즈': ['XL']}
        assert c['images'][0] == 'https://1688.domeggook.com/img/main.jpg' and any('배송비' in x for x in c['shipping'])
        assert c['orig'] == 'https://detail.1688.com/offer/712345678901.html'
        rk = perf.load_ranks(data / 'ranks.json')['333'][-1]
        assert rk['키워드'] == '요가복' and rk['순위'] == 3 and rk['확인 상품 수'] >= 3
    finally:
        br.terminate()
        mock.shutdown()


@need
def test_agent_form_learns_unknown_field_and_records_order(tmp_path):
    """신청서에 이름을 못 찾는 칸이 있으면 [📍 칸 지정] → 칸 클릭으로 채우고 기억, 다음 주문부터 자동. 개인정보 칸은 거부. 발주 장부 자동 기록."""
    import mock_sites, orders_cg
    mport = _port()
    mock = mock_sites.start(str(tmp_path), mport)
    data = tmp_path / 'data'; data.mkdir()
    br = subprocess.Popen([sys.executable, os.path.join(ROOT, 'bridge.py'), '8502', str(data)])
    try:
        time.sleep(1)
        args = json.dumps(['--disable-extensions-except=' + EXT, '--load-extension=' + EXT] + mock_sites.chrome_args(mport))
        script = r"""
const { chromium } = require('%PW%');
(async () => {
  const ctx = await chromium.launchPersistentContext('%PROF%', { headless: false, ignoreHTTPSErrors: true, args: %ARGS% });
  let sw = ctx.serviceWorkers()[0]; if (!sw) sw = await ctx.waitForEvent('serviceworker');
  await sw.evaluate(() => chrome.storage.local.set({ settings: { chinaggook_url: 'https://chinaggook.domeggook.com/home/leaving/write2.php' } }));
  const order = async (qty) => {
    const q = await ctx.newPage();
    const [f] = await Promise.all([ctx.waitForEvent('page', pg => pg.url().includes('write2'), { timeout: 30000 }),
                                   q.goto('https://1688.domeggook.com/goods/view?no=1#sd-order=chinaggook&qty=' + qty)]);
    await f.waitForFunction(() => document.getElementById('u').value !== '', null, { timeout: 20000 });
    return f;
  };
  const f1 = await order(3);
  const before = await f1.evaluate(() => document.getElementById('n2').value);
  await f1.click('button[data-k="title"]');
  await f1.click('#addr');                               // 개인정보 칸 → 거부
  const addr = await f1.evaluate(() => document.getElementById('addr').value);
  await f1.click('button[data-k="title"]');
  await f1.click('#n2');                                 // 상품명 칸 지정
  const after = await f1.evaluate(() => document.getElementById('n2').value);
  const ledger1 = await f1.evaluate(() => document.body.innerText.includes('발주 장부 기록'));
  const f2 = await order(5);                              // 다음 주문: 지정한 칸 자동
  await f2.waitForFunction(() => document.getElementById('n2').value !== '', null, { timeout: 10000 });
  const v2 = await f2.evaluate(() => ({ n2: document.getElementById('n2').value, q: document.getElementById('q').value, addr: document.getElementById('addr').value, sub: window.__submitted || 0 }));
  const ledger2 = await f2.evaluate(() => document.body.innerText.includes('이미 진행 중'));
  console.log(JSON.stringify({ before, addr, after, ledger1, v2, ledger2 }));
  await ctx.close();
})().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(1); });
""".replace('%PW%', PW).replace('%PROF%', str(tmp_path / 'prof')).replace('%ARGS%', args)
        (tmp_path / 'run.js').write_text(script, encoding='utf-8')
        out = subprocess.run(['xvfb-run', '-a', 'node', 'run.js'], cwd=tmp_path, capture_output=True, text=True, timeout=180)
        r = json.loads(out.stdout.strip().splitlines()[-1])
        assert 'error' not in r, (r, out.stderr[-1500:])
        assert r['before'] == '' and r['addr'] == '' and r['after'] == '여성 요가복 세트 빅사이즈'
        assert r['v2']['n2'] == '여성 요가복 세트 빅사이즈' and r['v2']['q'] == '5' and r['v2']['addr'] == '' and r['v2']['sub'] == 0
        assert r['ledger1'] and r['ledger2']
        rows = orders_cg.load(data / 'chinaggook_orders.json')
        assert len(rows) == 1 and rows[0]['수량'] == 3                      # 두 번째는 중복 경고 (같은 상품·옵션)
    finally:
        br.terminate()
        mock.shutdown()
