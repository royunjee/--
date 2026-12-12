// 쿠팡 검색 화면: 상품마다 ☑ 체크 → [선택 N개 차이나꾹에서 찾기] (최대 10개, 사장님이 누를 때만).
// 프로그램이 자동으로 연 탭(#sd-auto · #sd-rank)이나 도우미가 연 시세 확인 탭에서는 아무것도 하지 않는다.
(function () {
  if (window.__sdBulk || /sd-/.test(location.hash)) return; window.__sdBulk = true;
  const picked = new Map();
  const bar = document.createElement('div');
  bar.id = 'sd-bulkbar';
  bar.style.cssText = 'position:fixed;right:18px;bottom:18px;z-index:2147483647;display:none;background:#111827;color:#fff;border-radius:22px;padding:8px 10px 8px 16px;font:14px -apple-system,"Apple SD Gothic Neo",sans-serif;box-shadow:0 4px 14px rgba(0,0,0,.3)';
  bar.innerHTML = '<span id="sd-bulk-n"></span> <button id="sd-bulk-go" style="margin-left:8px;background:#ff6a00;color:#fff;border:0;border-radius:16px;padding:7px 12px;font-weight:700;cursor:pointer">🔎 차이나꾹에서 한꺼번에 찾기</button><div id="sd-bulk-msg" style="font-size:12px;margin-top:4px"></div>';
  document.documentElement.appendChild(bar);
  const upd = () => { bar.style.display = picked.size ? 'block' : 'none'; bar.querySelector('#sd-bulk-n').textContent = `☑ ${picked.size}개 선택`; };
  const nameOf = a => {
    const n = a.querySelector('[class*="name"], [class*="title"]');
    const img = a.querySelector('img[alt]');
    return ((n && n.innerText) || (img && img.alt) || (a.innerText || '').split('\n')[0] || '').trim();
  };
  const mark = () => {
    document.querySelectorAll('a[href*="/vp/products/"]').forEach(a => {
      if (a.dataset.sdBulk) return;
      const m = a.href.match(/\/vp\/products\/(\d+)/); const name = nameOf(a);
      if (!m || !name || name.length < 4) return;
      a.dataset.sdBulk = '1';
      const cb = document.createElement('input'); cb.type = 'checkbox'; cb.className = 'sd-bulk-cb'; cb.title = '차이나꾹에서 찾을 상품으로 선택';
      cb.style.cssText = 'position:absolute;top:6px;left:6px;z-index:10;width:20px;height:20px;cursor:pointer;accent-color:#ff6a00';
      cb.addEventListener('click', ev => { ev.stopPropagation(); if (cb.checked) picked.set(m[1], name); else picked.delete(m[1]); upd(); }, true);
      const host = a; if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
      host.prepend(cb);
      cb.addEventListener('mousedown', ev => ev.stopPropagation());
      host.addEventListener('click', ev => { if (ev.target === cb) ev.preventDefault(); }, true);
    });
  };
  mark(); new MutationObserver(mark).observe(document.body, { childList: true, subtree: true });
  bar.querySelector('#sd-bulk-go').onclick = async () => {
    const titles = [...picked.values()].slice(0, 10);
    bar.querySelector('#sd-bulk-msg').textContent = '여는 중…';
    const r = await new Promise(z => chrome.runtime.sendMessage({ type: 'cgSearchMany', titles }, z));
    bar.querySelector('#sd-bulk-msg').textContent = (r && r.message) || '열지 못했어요.';
  };
})();
