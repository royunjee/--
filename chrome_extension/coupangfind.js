// 쿠팡 상품 화면 → [🔎 차이나꾹에서 찾기]
// 사장님이 버튼을 누를 때만 동작. 상품명으로 검색어를 만들어 차이나꾹(1688상품관) 검색 탭을 연다.
// 열린 검색 탭은 기존 기능(#sd-supply)으로 공급가를 읽어 쇼핑몰 프로그램에 넘긴다. 구매·결제·등록은 하지 않는다.
(function () {
  if (window.__sdCgFind) return; window.__sdCgFind = true;
  const title = () => {
    const h = document.querySelector('h1.prod-buy-header__title, .prod-buy-header__title, h1[class*="title"], h1');
    const t = (h && h.innerText.trim()) || (document.querySelector('meta[property="og:title"]') || {}).content || document.title;
    return String(t || '').replace(/\s*-\s*쿠팡!?\s*$/, '').trim();
  };
  const price = () => {
    const el = document.querySelector('.total-price strong, .prod-sale-price .total-price, [class*="final-price"], [class*="price-amount"]');
    const m = el && el.innerText.replace(/,/g, '').match(/\d{3,8}/);
    return m ? +m[0] : null;
  };
  // 🏆 위너 확인 탭(#sd-winner): 지금 화면의 가격·판매자·다른 판매자 수만 읽어 쇼핑몰 프로그램에 보내고 끝 (버튼은 안 띄움)
  if (location.hash.indexOf('sd-winner') >= 0) {
    const seller = () => {
      const el = document.querySelector('.prod-sale-vendor-name, a.prod-sale-vendor-name, [class*="vendor-name"], [class*="seller-name"]');
      if (el && el.innerText.trim()) return el.innerText.trim();
      const m = (document.body.innerText || '').match(/판매자\s*[:：]?\s*([^\n]{2,40})/);
      return m ? m[1].trim() : '';
    };
    const others = () => { const m = (document.body.innerText || '').match(/다른\s*판매자[^\d\n]{0,12}(\d{1,4})/); return m ? +m[1] : 0; };
    let tries = 0;
    const go = () => {
      const p = price();
      if (!p && tries++ < 12) { setTimeout(go, 700); return; }
      chrome.runtime.sendMessage({ type: 'winnerCapture', data: { url: location.href.split('#')[0], price: p, seller: seller(), others: others() } }, () => void chrome.runtime.lastError);
    };
    setTimeout(go, 1500);
    return;
  }
  const box = document.createElement('div');
  box.id = 'sd-cgfind';
  box.style.cssText = 'position:fixed;right:18px;bottom:18px;z-index:2147483647;font:14px/1.4 -apple-system,"Apple SD Gothic Neo",sans-serif;';
  box.innerHTML = '<button id="sd-cg-open" style="background:#ff6a00;color:#fff;border:0;border-radius:22px;padding:11px 18px;font-weight:700;box-shadow:0 4px 14px rgba(0,0,0,.25);cursor:pointer">🔎 차이나꾹에서 찾기</button>' +
    '<div id="sd-cg-panel" style="display:none;margin-top:8px;width:300px;background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:12px;box-shadow:0 6px 20px rgba(0,0,0,.18)">' +
    '<div style="font-weight:700;margin-bottom:6px">차이나꾹 검색어</div>' +
    '<input id="sd-cg-kw" style="width:100%;box-sizing:border-box;padding:7px;border:1px solid #d1d5db;border-radius:8px">' +
    '<div style="color:#6b7280;font-size:12px;margin:6px 0">상품명에서 자동으로 뽑았어요. 고쳐도 돼요.</div>' +
    '<button id="sd-cg-go" style="width:100%;background:#111827;color:#fff;border:0;border-radius:8px;padding:9px;font-weight:700;cursor:pointer">차이나꾹 검색 열기</button>' +
    '<div id="sd-cg-msg" style="margin-top:8px;font-size:12px;color:#b45309"></div></div>';
  document.documentElement.appendChild(box);
  const $ = id => box.querySelector('#' + id);
  const send = data => new Promise(r => chrome.runtime.sendMessage({ type: 'cgSearch', data }, r));
  $('sd-cg-open').onclick = async () => {
    const p = $('sd-cg-panel'); const show = p.style.display === 'none'; p.style.display = show ? 'block' : 'none';
    if (show && !$('sd-cg-kw').value) {
      const res = await send({ title: title(), dry: true });
      $('sd-cg-kw').value = (res && res.keyword) || '';
      if (res && !res.ok && res.message) $('sd-cg-msg').textContent = res.message;
    }
  };
  $('sd-cg-go').onclick = async () => {
    $('sd-cg-msg').textContent = '여는 중…';
    const res = await send({ title: title(), keyword: $('sd-cg-kw').value.trim(), coupang_url: location.href.split('?')[0], coupang_price: price() });
    $('sd-cg-msg').textContent = res && res.ok ? '✅ 차이나꾹 검색 탭을 열었어요. 결과는 쇼핑몰 프로그램에도 기록돼요.' : ((res && (res.message || res.error)) || '열지 못했어요.');
  };
})();
