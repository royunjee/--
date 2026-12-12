// 프로그램 [🚀 대량 신청 시작]이 연 탭 (#sd-queue=start): 대기열의 첫 상품부터 차례로 연다.
if (/sd-queue=start/.test(location.hash)) chrome.runtime.sendMessage({ type: 'queueStart' });

// 쇼핑몰 프로그램이 [오늘의 추천]에서 연 차이나꾹 1688상품관 검색 탭이면 (#sd-supply=검색어):
// 화면에 보이는 상품 이름·가격만 읽어 프로그램으로 보내고 탭을 닫는다. 로그인·장바구니·주문은 하지 않는다.
(async () => {
  const m = location.hash.match(/sd-supply=([^&]*)/);
  if (!m) return;
  window.__sdSupplyMode = true;
  const kw = decodeURIComponent(m[1]);
  let items = [], prev = -1;
  for (let i = 0; i < 24; i++) {
    items = SD.readSupplyList();
    if (items.length >= 30 || (items.length > 0 && items.length === prev)) break;
    prev = items.length; await new Promise(r => setTimeout(r, 500));
  }
  const t = document.createElement('div');
  t.style.cssText = 'position:fixed;top:16px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#111;color:#fff;padding:10px 16px;border-radius:8px;font:14px -apple-system,sans-serif';
  t.textContent = items.length ? `쇼핑몰 도우미: '${kw}' 상품 ${items.length}개 가격을 프로그램으로 보냈어요.` + (/[#&]stay=1/.test(location.hash) ? ' 같은 상품을 눌러 [➕ 대량 신청 대기열에 담기]를 누르세요.' : '') : '쇼핑몰 도우미: 상품 가격을 읽지 못했어요.';
  document.body.appendChild(t);
  await chrome.runtime.sendMessage({ type: 'supplyResult', keyword: kw, items: items.slice(0, 30), stay: /[#&]stay=1/.test(location.hash) });
})();

// 원클릭 자동화가 연 차이나꾹 상품 상세 탭이면 (#sd-collect): 상세 정보를 읽어 프로그램으로 보내고 탭을 닫는다.
(async () => {
  if (location.hash.indexOf('sd-collect') < 0) return;
  window.__sdSupplyMode = true;
  let d = null;
  for (let i = 0; i < 16; i++) { d = SD.readDetail(); if (d.title && (d.cny || d.krw) && Object.keys(d.options).length) break; await new Promise(r => setTimeout(r, 500)); }
  const t = document.createElement('div');
  t.style.cssText = 'position:fixed;top:16px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#111;color:#fff;padding:10px 16px;border-radius:8px;font:14px -apple-system,sans-serif';
  t.textContent = '쇼핑몰 도우미: 상품 정보를 읽어 프로그램으로 보냈어요.';
  document.body.appendChild(t);
  await chrome.runtime.sendMessage({ type: 'collectResult', url: location.href.split('#')[0], data: d });
})();
