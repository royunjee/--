"""확장 ↔ 프로그램 연결: 1688 상품을 열기만 하면 쿠팡 시세 자동 확인 → 팔 만하면 바구니 자동 담기 → 시세 기록.
그리고 프로그램의 '시세 자동 확인'(#sd-auto) 탭 처리. 진짜 크롬 + 확장 + bridge 서버로 시험."""
import json, os, shutil, subprocess, sys, time, urllib.request
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bridge  # noqa: E402

FIX = os.path.join(ROOT, 'tests', 'fixtures')
PW = '/opt/node22/lib/node_modules/playwright'
EXT = os.path.join(ROOT, 'chrome_extension')


def test_handle_basket_and_price(tmp_path):
    code, r = bridge.handle('/basket', {'item': {'상품명': 'a', '주문 링크': 'u'}}, tmp_path)
    assert code == 200 and r['added'] == 1
    assert bridge.handle('/basket', {'item': {'상품명': 'a', '주문 링크': 'u'}}, tmp_path)[1]['added'] == 0
    assert bridge.handle('/basket', {'item': {}}, tmp_path)[0] == 400
    assert bridge.handle('/price', {'keyword': '요가복', 'summary': {'rec': 18400, 'median': 18500, 'level': '중간'}}, tmp_path)[0] == 200
    mp = json.loads((tmp_path / 'market_prices.json').read_text(encoding='utf-8'))
    assert mp['요가복']['판매가'] == 18400
    assert bridge.handle('/nope', {}, tmp_path)[0] == 404


def _free_port():
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


def test_bridge_rejects_web_pages(tmp_path):
    port = _free_port()
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, 'bridge.py'), str(port), str(tmp_path)])
    try:
        time.sleep(1)
        req = urllib.request.Request(f'http://127.0.0.1:{port}/basket', data=json.dumps({'item': {'상품명': 'x', '주문 링크': 'u'}}).encode(),
                                     headers={'Content-Type': 'application/json', 'Origin': 'https://evil.example'})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        assert e.value.code == 403 and not (tmp_path / 'basket.json').exists()
    finally:
        proc.terminate()


@pytest.mark.skipif(not (shutil.which('node') and shutil.which('xvfb-run') and shutil.which('openssl') and os.path.isdir(PW)), reason='크롬 확장 시험 환경 없음')
def test_open_1688_auto_adds_to_basket(tmp_path):
    sys.path.insert(0, os.path.join(ROOT, 'tests'))
    import mock_sites
    mport = _free_port()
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
  await p.goto('https://1688.domeggook.com/goods/view?no=1');
  await p.waitForSelector('#sd-check', { timeout: 20000 });
  await p.waitForTimeout(2500);
  const autoOpened = ctx.pages().map(x => x.url()).filter(u => u.includes('coupang')).length;   // v34: 쿠팡 자동 확인은 기본 꺼짐
  await p.click('#sd-check');
  await p.waitForFunction(() => { const e = document.querySelector('#sd-status'); return e && e.textContent.length > 0; }, null, { timeout: 40000 });
  const status = await p.textContent('#sd-status'); const sell = await p.inputValue('#sd-sell');
  await p.waitForTimeout(2000);
  for (const x of ctx.pages()) if (x.url().includes('coupang')) await x.close();   // 직접 누른 확인 탭은 사장님이 보도록 남아 있음 → 정리
  const openTabs = ctx.pages().map(x => x.url()).filter(u => u.includes('coupang'));
  const q = await ctx.newPage(); await q.goto('https://www.coupang.com/np/search?q=' + encodeURIComponent('레깅스') + '#sd-auto');
  await p.waitForTimeout(5000);
  const after = ctx.pages().map(x => x.url()).filter(u => u.includes('coupang'));
  console.log(JSON.stringify({ status, sell, openTabs, after, autoOpened }));
  await ctx.close();
})().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(1); });
""".replace('%PW%', PW).replace('%PROF%', str(tmp_path / 'prof')).replace('%ARGS%', args)
        (tmp_path / 'run.js').write_text(script, encoding='utf-8')
        out = subprocess.run(['xvfb-run', '-a', 'node', 'run.js'], cwd=tmp_path, capture_output=True, text=True, timeout=180)
        r = json.loads(out.stdout.strip().splitlines()[-1])
        assert 'error' not in r, r
        assert r['autoOpened'] == 0                                # 상품을 열기만 해서는 쿠팡 탭이 안 열림
        assert r['sell'] == '18400' and '담았어요' in r['status']
        assert r['openTabs'] == [] and r['after'] == []           # 자동으로 연 쿠팡 탭은 스스로 닫힘
        basket = json.loads((data / 'basket.json').read_text(encoding='utf-8'))
        assert basket[0]['출처'] == '1688(도우미)' and basket[0]['판매가(원)'] == 18400 and basket[0]['주문 링크'].endswith('712345678901.html')
        prices = json.loads((data / 'market_prices.json').read_text(encoding='utf-8'))
        assert {'여성요가복세트빅사이즈', '레깅스'} <= set(prices)   # 1688 화면 키워드 + 프로그램이 요청한 키워드
    finally:
        br.terminate()
        mock.shutdown()
