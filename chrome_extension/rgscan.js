// 🔎 로켓 없는 상품 찾기: 쿠팡 검색 결과의 상품 카드(이름·가격·리뷰 수·로켓 표시)를 쇼핑몰 프로그램으로.
// 자동(#sd-rgscan으로 연 탭) 또는 사장님이 [🔎 로켓 없는 상품 담기]를 누를 때만. 로그인·주문 정보는 안 읽음.
(function () {
  if (window.__sdRg) return;
  window.__sdRg = true;
  const auto = location.hash.indexOf('sd-rgscan') >= 0;
  function kindOf(card) {
    const html = card.innerHTML || '';
    const alts = [...card.querySelectorAll('img')].map(i => (i.alt || '') + ' ' + (i.src || '')).join(' ');
    const txt = (card.innerText || '') + ' ' + alts;
    if (/판매자\s*로켓|rocket[-_]?seller|seller[-_]?rocket|merchant/i.test(txt)) return '판매자로켓';
    if (/로켓\s*직구|rocket[-_]?jikgu|jikgu/i.test(txt)) return '로켓직구';
    if (/로켓\s*프레시|rocket[-_]?fresh/i.test(txt)) return '로켓프레시';
    if (/로켓\s*배송|로켓\s*와우|rocket/i.test(txt + ' ' + html.slice(0, 4000))) return '로켓배송';
    return '';
  }
  function cardOf(a) {
    let el = a;
    for (let i = 0; i < 8 && el; i++) {
      if (el.tagName === 'LI') return el;
      const t = el.innerText || '';
      if (el.querySelector && el.querySelector('img') && /\d[\d,]{2,}\s*원/.test(t) && t.length < 900) return el;
      el = el.parentElement;
    }
    return a;
  }
  function collect() {
    const seen = new Set(), out = [];
    document.querySelectorAll('a[href*="/vp/products/"]').forEach(a => {
      const m = a.href.match(/\/vp\/products\/(\d+)/);
      if (!m || seen.has(m[1]) || out.length >= 72) return;
      const card = cardOf(a);
      const txt = card.innerText || '';
      const img = card.querySelector('img');
      const lines = txt.split('\n').map(s => s.trim()).filter(s => s.length >= 6 && !/\d[\d,]{2,}\s*원|^\(|도착|배송|할인|쿠폰|적립|%/.test(s));
      const title = ((img && img.alt && img.alt.length >= 6) ? img.alt : (lines.sort((x, y) => y.length - x.length)[0] || '')).trim();
      const price = (txt.match(/(\d[\d,]{2,})\s*원/) || [])[1] || '';
      const rev = (txt.match(/\((\d[\d,]*)\)/) || [])[1] || '0';
      if (!title || !price) return;
      seen.add(m[1]);
      out.push({ t: title, price: price.replace(/,/g, ''), reviews: rev.replace(/,/g, ''), rocket: kindOf(card), ad: /(^|\n)\s*AD\s*($|\n)|광고/.test(txt),
                 href: a.href.split('?')[0].split('#')[0], img: img ? (img.currentSrc || img.src || '') : '' });
    });
    return out;
  }
  function send(btn) {
    const items = collect();
    chrome.runtime.sendMessage({ type: 'rgscanCapture', data: { url: location.href.split('#')[0], items } }, res => {
      void chrome.runtime.lastError;
      if (btn) btn.textContent = res && res.ok ? '✅ ' + res.message : '⛔ ' + ((res && res.message) || '쇼핑몰 프로그램 응답 없음');
    });
  }
  if (auto) {
    let tries = 0;
    const go = () => { if (collect().length < 8 && tries++ < 10) { setTimeout(go, 800); return; } send(null); };
    setTimeout(go, 1800);
    return;
  }
  const b = document.createElement('button');
  b.id = 'sd-rgscan-btn';
  b.textContent = '🔎 로켓 없는 상품 담기';
  b.title = '이 검색 결과의 로켓/로켓 없음 비율과 로켓 없는 상품을 쇼핑몰 프로그램 🚀 로켓그로스 탭으로';
  b.style.cssText = 'position:fixed;left:16px;bottom:16px;z-index:2147483647;background:#2563eb;color:#fff;border:0;border-radius:24px;padding:11px 16px;font:700 14px -apple-system,sans-serif;box-shadow:0 4px 12px rgba(0,0,0,.25);cursor:pointer;max-width:420px';
  b.onclick = () => { b.textContent = '보내는 중…'; send(b); };
  document.documentElement.appendChild(b);
})();
