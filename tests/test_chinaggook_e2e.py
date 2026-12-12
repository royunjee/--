"""차이나꾹: 1688 화면 → [② 차이나꾹 대행신청] → 차이나꾹 신청서 자동 입력 (개인정보 칸·신청 버튼은 건드리지 않음).
도매꾹 1688상품관 화면에서도 패널이 뜨고, 신청서에는 1688 원본 주소가 들어가는지 확인."""
import json, os, shutil, subprocess, sys, time
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
PW = '/opt/node22/lib/node_modules/playwright'
EXT = os.path.join(ROOT, 'chrome_extension')
need = pytest.mark.skipif(not (shutil.which('node') and shutil.which('xvfb-run') and shutil.which('openssl') and os.path.isdir(PW)),
                          reason='크롬 확장 시험 환경 없음')


def _port():
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


def _run(tmp_path, start_url):
    import mock_sites
    mport = _port()
    mock = mock_sites.start(str(tmp_path), mport)
    args = json.dumps(['--disable-extensions-except=' + EXT, '--load-extension=' + EXT] + mock_sites.chrome_args(mport))
    script = r"""
const { chromium } = require('%PW%');
(async () => {
  const ctx = await chromium.launchPersistentContext('%PROF%', { headless: false, ignoreHTTPSErrors: true, args: %ARGS% });
  const p = await ctx.newPage();
  await p.goto('%START%');
  await p.waitForSelector('#sd-panel', { timeout: 30000 });
  await p.fill('#sd-qty', '10');
  const opts = await p.$$eval('.sd-optg', els => els.map(e => e.value));
  const [f] = await Promise.all([ctx.waitForEvent('page', pg => pg.url().includes('chinaggook')), p.click('#sd-china')]);
  await f.waitForSelector('#u', { timeout: 20000 });
  await f.waitForFunction(() => document.getElementById('u').value !== '', null, { timeout: 20000 });
  const v = await f.evaluate(() => ({ sub: window.__submitted || 0, f: Object.fromEntries(['u','n','o','q','p','tel','pccc'].map(i => [i, document.getElementById(i).value])),
                                     banner: [...document.querySelectorAll('div')].map(d => d.innerText).find(t => t.includes('쇼핑몰 도우미')) || '' }));
  console.log(JSON.stringify(Object.assign({ opts }, v)));
  await ctx.close();
})().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(1); });
""".replace('%PW%', PW).replace('%PROF%', str(tmp_path / 'prof')).replace('%ARGS%', args).replace('%START%', start_url)
    (tmp_path / 'run.js').write_text(script, encoding='utf-8')
    try:
        out = subprocess.run(['xvfb-run', '-a', 'node', 'run.js'], cwd=tmp_path, capture_output=True, text=True, timeout=180)
    finally:
        mock.shutdown()
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert 'error' not in r, r
    return r


@pytest.mark.skip(reason='v25: 1688.com 직접 화면은 사용 안 함')
def test_1688_to_chinaggook_autofill(tmp_path):
    r = _run(tmp_path, 'https://detail.1688.com/offer/712345678901.html')
    assert r['sub'] == 0 and '차이나꾹' in r['banner']
    f = r['f']
    assert f['u'] == 'https://detail.1688.com/offer/712345678901.html' and f['q'] == '10' and f['p'] == '28.5'
    assert f['o'] == ' '.join(r['opts']) and f['n']
    assert f['tel'] == '' and f['pccc'] == ''          # 연락처·통관부호 칸은 그대로


@need
def test_domeggook_1688_mall_page_uses_original_link(tmp_path):
    r = _run(tmp_path, 'https://1688.domeggook.com/goods/view?no=1')
    f = r['f']
    assert f['u'] == 'https://detail.1688.com/offer/712345678901.html'   # 상품관 주소 대신 1688 원본 주소
    assert f['p'] == '25.66'      # 상품관이 원화(5,132원)로 보여 주면 환율 200으로 위안 환산
    assert f['o'] == '블랙 XL' and f['q'] == '10'
