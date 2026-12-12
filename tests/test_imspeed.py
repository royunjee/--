import json, os, shutil, subprocess, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import imspeed  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures')
PW = '/opt/node22/lib/node_modules/playwright'


def test_build_order():
    o = json.loads(imspeed.build_order(' https://detail.1688.com/offer/1.html ', '瑜伽服', '黑色 XL', 2, 28.456, '검수'))
    assert o == {'kind': 'imspeed-order', 'url': 'https://detail.1688.com/offer/1.html', 'title': '瑜伽服',
                 'option': '黑色 XL', 'qty': 2, 'price': 28.46, 'memo': '검수'}
    with pytest.raises(ValueError):
        imspeed.build_order('', 't', '', 1, 1)
    with pytest.raises(ValueError):
        imspeed.build_order('u', 't', '', 0, 1)


def test_fill_bookmarklet_never_submits_or_touches_personal_fields():
    js = imspeed.FILL_BOOKMARKLET
    assert js.startswith('javascript:') and '\n' not in js
    assert '.submit(' not in js and 'click()' not in js and 'fetch(' not in js
    for word in ('수취', '통관', '전화', 'password'):
        assert word in js  # 개인정보 칸은 건너뛰는 규칙에 포함


@pytest.mark.skipif(not (shutil.which('node') and os.path.isdir(PW)), reason='헤드리스 크롬(Playwright) 없음')
def test_fill_in_real_browser(tmp_path):
    order = imspeed.build_order('https://detail.1688.com/offer/9.html', '女士瑜伽服', '黑色 XL', 3, 28.5, '검수')
    (tmp_path / 'fill.js').write_text(imspeed.FILL_BOOKMARKLET[len('javascript:'):], encoding='utf-8')
    (tmp_path / 'order.json').write_text(order, encoding='utf-8')
    shutil.copy(os.path.join(FIX, 'orderform.html'), tmp_path / 'orderform.html')
    script = f"""
const {{ chromium }} = require('{PW}'); const fs = require('fs');
(async () => {{
  const b = await chromium.launch(); const p = await (await b.newContext()).newPage();
  await p.route('https://imspeed.kr/order', r => r.fulfill({{ contentType: 'text/html; charset=utf-8', body: fs.readFileSync('orderform.html','utf8') }}));
  await p.goto('https://imspeed.kr/order');
  await p.evaluate(o => {{ navigator.clipboard.readText = () => Promise.resolve(o); window.alert = m => {{ window.__a = m; }}; }}, fs.readFileSync('order.json','utf8'));
  await p.evaluate(fs.readFileSync('fill.js','utf8')); await p.waitForTimeout(300);
  const r = await p.evaluate(() => ({{ sub: window.__submitted || 0, v: Object.fromEntries(['u','n','o','q','p','addr','pccc','m'].map(i => [i, document.getElementById(i).value])) }}));
  console.log(JSON.stringify(r)); await b.close();
}})();"""
    (tmp_path / 'run.js').write_text(script, encoding='utf-8')
    out = subprocess.run(['node', 'run.js'], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r['sub'] == 0
    assert r['v'] == {'u': 'https://detail.1688.com/offer/9.html', 'n': '女士瑜伽服', 'o': '黑色 XL', 'q': '3',
                      'p': '28.5', 'addr': '', 'pccc': '', 'm': '검수'}
