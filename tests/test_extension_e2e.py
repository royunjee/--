"""크롬 확장(쇼핑몰 도우미) 전체 흐름을 진짜 크롬에서 시험: 1688 패널 → 쿠팡 시세 → 판정 → 아이엠스피드 자동 입력.
Playwright와 화면 서버(xvfb)가 있는 개발 환경에서만 실행되고, 없으면 건너뜁니다."""
import json, os, shutil, subprocess
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, 'tests', 'fixtures')
PW = '/opt/node22/lib/node_modules/playwright'
EXT = os.path.join(ROOT, 'chrome_extension')


def test_manifest_and_scripts_exist():
    m = json.load(open(os.path.join(EXT, 'manifest.json'), encoding='utf-8'))
    assert m['manifest_version'] == 3
    for cs in m['content_scripts']:
        for f in cs['js']:
            assert os.path.exists(os.path.join(EXT, f))
    hosts = ' '.join(m['host_permissions'] + [x for cs in m['content_scripts'] for x in cs['matches']])
    assert '*.1688.com' not in hosts and 'imspeed' not in hosts          # v25: 차이나꾹 단일 경로
    js = open(os.path.join(EXT, 'agentfill.js'), encoding='utf-8').read()
    assert '.submit(' not in js and '.click()' not in js  # 신청 버튼은 절대 누르지 않음


@pytest.mark.skip(reason='v25: 1688.com 직접 화면·아이엠스피드 경로는 사용 안 함 (차이나꾹 단일 경로는 test_supply_e2e·test_chinaggook_e2e)')
def test_extension_full_flow(tmp_path):
    for f in ('p1688.html', 'coupang.html', 'orderform.html'):
        shutil.copy(os.path.join(FIX, f), tmp_path / f)
    script = r"""
const { chromium } = require('%PW%'); const fs = require('fs');
(async () => {
  const ext = '%EXT%';
  const ctx = await chromium.launchPersistentContext('%PROF%', { headless: false, args: ['--disable-extensions-except=' + ext, '--load-extension=' + ext] });
  const html = f => ({ contentType: 'text/html; charset=utf-8', body: fs.readFileSync(f, 'utf8') });
  await ctx.route('https://detail.1688.com/**', r => r.fulfill(html('p1688.html')));
  await ctx.route('https://www.coupang.com/np/search**', r => r.fulfill(html('coupang.html')));
  await ctx.route('https://imspeed.kr/**', r => r.fulfill(html('orderform.html')));
  await ctx.route('https://api.frankfurter.**/**', r => r.fulfill({ contentType: 'application/json', body: JSON.stringify({ date: 'd', rates: { KRW: 200 } }) }));
  const p = await ctx.newPage();
  await p.goto('https://detail.1688.com/offer/712345678901.html');
  await p.waitForSelector('#sd-panel', { timeout: 20000 });
  await p.fill('#sd-kw', '여성 요가복');
  await Promise.all([ctx.waitForEvent('page'), p.click('#sd-check')]);
  await p.waitForFunction(() => document.querySelector('#sd-sell').value !== '', null, { timeout: 20000 });
  const sell = await p.inputValue('#sd-sell'); const verdict = await p.textContent('#sd-verdict');
  await p.selectOption('#sd-opt0', { label: '黑色' }); await p.selectOption('#sd-opt1', { label: 'XL' }); await p.fill('#sd-qty', '2');
  const [im] = await Promise.all([ctx.waitForEvent('page'), p.click('#sd-order')]);
  await im.waitForSelector('#u', { timeout: 20000 });
  await im.waitForFunction(() => document.getElementById('u').value !== '', null, { timeout: 20000 });
  const v = await im.evaluate(() => ({ sub: window.__submitted || 0, f: Object.fromEntries(['u','o','q','p','addr','pccc'].map(i => [i, document.getElementById(i).value])) }));
  console.log(JSON.stringify({ sell, verdict, v }));
  await ctx.close();
})().catch(e => { console.log(JSON.stringify({ error: e.message })); process.exit(1); });
""".replace('%PW%', PW).replace('%EXT%', EXT).replace('%PROF%', str(tmp_path / 'prof'))
    (tmp_path / 'run.js').write_text(script, encoding='utf-8')
    out = subprocess.run(['xvfb-run', '-a', 'node', 'run.js'], cwd=tmp_path, capture_output=True, text=True, timeout=180)
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert 'error' not in r, r
    assert r['sell'] == '18400' and '팔 만해요' in r['verdict']
    assert r['v']['sub'] == 0
    assert r['v']['f'] == {'u': 'https://detail.1688.com/offer/712345678901.html', 'o': '黑色 XL', 'q': '2', 'p': '28.5', 'addr': '', 'pccc': ''}
