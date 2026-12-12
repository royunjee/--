// 🏆 쇼핑몰 베스트 화면 → 쇼핑몰 프로그램(127.0.0.1:8600) 자동 담기.
// 사장님 크롬에서 베스트 화면이 열려 있을 때만, 화면에 보이는 글자(상품 이름 목록)를 읽어서 보냄. 로그인 정보·쿠키는 보내지 않음.
// [🔄 지금 모두 새로고침]이나 자동 새로고침으로 열린 탭은 읽은 뒤 확장이 닫음.
(function () {
  if (window.__sdBest) return;
  window.__sdBest = true;
  const h = location.hostname, u = location.href;
  const pf = (/coupang\.com$/.test(h) && /sorter=saleCountDesc/.test(u)) ? 'coupang'
    : h === 'snxbest.naver.com' ? 'naver'
    : (h === 'datalab.naver.com' && /shoppingInsight/i.test(u)) ? 'datalab'
    : (/11st\.co\.kr$/.test(h) && /BestSeller/i.test(u)) ? 'st11'
    : (/gmarket\.co\.kr$/.test(h) && /\/n\/best/i.test(u)) ? 'gmarket'
    : (/auction\.co\.kr$/.test(h) && /best/i.test(u)) ? 'auction' : '';
  if (!pf) return;
  let lastLen = 0, sent = 0, timer = null;
  function badge(msg, ok) {
    let d = document.getElementById('sd-best-badge');
    if (!d) { d = document.createElement('div'); d.id = 'sd-best-badge'; document.documentElement.appendChild(d); }
    d.style.cssText = 'position:fixed;left:14px;bottom:14px;z-index:2147483647;background:' + (ok ? '#fefce8' : '#fef2f2') + ';border:2px solid ' + (ok ? '#ca8a04' : '#dc2626') + ';color:#111;border-radius:10px;padding:8px 12px;font:600 13px -apple-system,sans-serif;box-shadow:0 3px 10px rgba(0,0,0,.2)';
    d.textContent = msg;
  }
  // 상품 카드: 사진 + 상품 이름 + 상품 주소 (사진 주소만 보냄, 사진 파일은 안 받음)
  const BAD = /\d[\d,]{2,}\s*원|%|할인|쿠폰|배송|도착|리뷰|적립|평점|구매|품절|광고/;
  function imgUrl(im) {
    for (const u of [im.currentSrc, im.src, im.dataset && (im.dataset.src || im.dataset.original || im.dataset.lazy)]) {
      if (u && /^https?:/.test(u) && !/\.gif(\?|$)|blank|spacer|placeholder/i.test(u)) return u.startsWith('//') ? 'https:' + u : u;
    }
    return '';
  }
  function items() {
    const out = [], seen = new Set();
    document.querySelectorAll('img').forEach(im => {
      if (out.length >= 100) return;
      const w = im.naturalWidth || im.width || 0;
      const src = imgUrl(im);
      if (!src || (w && w < 80)) return;
      let el = im, title = '';
      for (let i = 0; i < 7 && el && !title; i++) {
        el = el.parentElement;
        if (!el) break;
        const tx = (el.innerText || '');
        if (tx.length < 6 || tx.length > 600) continue;
        const lines = tx.split('\n').map(s => s.trim()).filter(s => s.length >= 6 && s.length <= 120 && !BAD.test(s) && /[가-힣a-zA-Z]{2}/.test(s));
        lines.sort((a, b) => b.length - a.length);
        title = lines[0] || '';
      }
      if (!title || seen.has(title)) return;
      seen.add(title);
      const a = im.closest('a') || (el && el.querySelector && el.querySelector('a'));
      out.push({ t: title, img: src, href: a && /^https?:/.test(a.href) ? a.href : '' });
    });
    return out;
  }
  function send() {
    const text = (document.body && document.body.innerText || '').slice(0, 200000);
    if (text.length < 300 || Math.abs(text.length - lastLen) < 200 && sent) return;   // 바뀐 게 거의 없으면 다시 안 보냄
    lastLen = text.length; sent++;
    chrome.runtime.sendMessage({ type: 'bestCapture', data: { platform: pf, text, url: u, items: items() } }, res => {
      if (chrome.runtime.lastError || !res) { badge('🏆 쇼핑몰 프로그램 응답 없음', false); return; }
      badge(res.ok ? '🏆 쇼핑몰에 베스트 ' + res.n + '개 담음' : '🏆 ' + (res.message || '못 읽었어요'), !!res.ok);
    });
  }
  function later(ms) { clearTimeout(timer); timer = setTimeout(send, ms); }
  later(2500);                                                        // 화면이 다 그려질 때까지 조금 기다림
  new MutationObserver(() => { if (sent < 6) later(3000); }).observe(document.documentElement, { childList: true, subtree: true });
  window.addEventListener('scroll', () => { if (sent < 6) later(2000); }, { passive: true });   // 아래로 내리면 더 읽음
})();
