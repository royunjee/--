// 도우미가 연 쿠팡 검색 탭이면: 화면에 보이는 상위 상품 가격을 읽어 1688 탭으로 보냄
(async () => {
  // 상품 작업실에서 연 쿠팡 검색의 가격을 해당 로컬 상품에 저장한다.
  const autoShop = location.hash.match(/sd-oneclick=(\d+)/);
  const shop = autoShop || location.hash.match(/sd-shopid=(\d+)/);
  if (shop) {
    let cards = [], prev = -1;
    for (let i = 0; i < 18; i++) {
      cards = SD.readCoupang();
      if (cards.length >= 12 || (cards.length && cards.length === prev)) break;
      prev = cards.length;
      await new Promise(resolve => setTimeout(resolve, 550));
    }
    const resp = await chrome.runtime.sendMessage({ type: 'shopComparable', productId: Number(shop[1]), oneClick: !!autoShop, cards: cards.slice(0, 30) });
    const note = document.createElement('div');
    note.style.cssText = 'position:fixed;top:15px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#172554;color:white;padding:12px 18px;border-radius:12px;font:14px sans-serif';
    note.textContent = resp && resp.ok ? `✅ 쿠팡 경쟁가 ${resp.count}개를 쇼핑몰에 저장했어요. 쇼핑몰 화면을 새로고침하세요.` : ('시세 저장 실패: ' + ((resp && resp.message) || '확장 프로그램 연결 확인 필요'));
    document.body.appendChild(note);
    if (autoShop && resp && resp.ok) setTimeout(() => { location.href = 'http://127.0.0.1:8600/product/' + shop[1] + '#coupang-similar'; }, 1400);
    return;
  }
  const rk = location.hash.match(/sd-rank=(\d+)/);
  if (rk) {   // 등록한 내 상품이 이 검색 결과 몇 번째에 보이는지 (화면에 보이는 것만)
    let cards = [], prev = -1;
    for (let i = 0; i < 20; i++) { cards = SD.readCoupang(); if (cards.length >= 36 || (cards.length > 0 && cards.length === prev)) break; prev = cards.length; await new Promise(r => setTimeout(r, 500)); }
    const pos = cards.findIndex(c => c.id === rk[1]);
    const kw = new URLSearchParams(location.search).get('q') || '';
    await chrome.runtime.sendMessage({ type: 'rankResult', keyword: kw, productId: rk[1], rank: pos >= 0 ? pos + 1 : null, total: cards.length });
    return;
  }
  const appAuto = location.hash.indexOf('sd-auto') >= 0;   // 쇼핑몰 프로그램의 [시세 자동 확인]이 연 탭
  const me = appAuto ? { source: 'app' } : await chrome.runtime.sendMessage({ type: 'amIPending' });
  if (!me || !me.source) return;
  let cards = [];
  let prev = -1;
  for (let i = 0; i < 20; i++) { cards = SD.readCoupang(); if (cards.length >= 10 || (cards.length > 0 && cards.length === prev)) break; prev = cards.length; await new Promise(r => setTimeout(r, 500)); }
  const summary = cards.length ? SD.summarize(cards) : null;
  const t = document.createElement('div');
  t.style.cssText = 'position:fixed;top:16px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#111;color:#fff;padding:10px 16px;border-radius:8px;font:14px -apple-system,sans-serif';
  t.textContent = summary ? `쇼핑몰 도우미: 상품 ${summary.n}개 시세를 읽어 1688 화면으로 보냈어요.` : '쇼핑몰 도우미: 가격을 읽지 못했어요.';
  document.body.appendChild(t);
  if (appAuto) {
    const kw = new URLSearchParams(location.search).get('q') || '';
    await chrome.runtime.sendMessage({ type: 'appPrice', keyword: kw, summary, cards: cards.slice(0, 20) });   // 못 읽어도 보내서 실패 기록을 남김
    return;
  }
  await chrome.runtime.sendMessage({ type: 'coupangResult', summary });
})();
