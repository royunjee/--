// 쇼핑몰 프로그램에서 넘어온 탭에서만, 어떤 사이트든 오른쪽 위에 [← 뒤로 · 🛒 쇼핑몰] 버튼을 띄움.
// 사이트 내용은 읽지 않음 (버튼만 붙임). 버튼을 숨기려면 ✕.
(function () {
  if (window.top !== window || location.host === '127.0.0.1:8600' || location.host === 'localhost:8600' || document.getElementById('sd-backbar')) return;
  chrome.runtime.sendMessage({ type: 'isMarked' }, res => {
    if (chrome.runtime.lastError || !res || !res.marked) return;
    const box = document.createElement('div');
    box.id = 'sd-backbar';
    box.style.cssText = 'position:fixed;top:10px;right:10px;z-index:2147483647;display:flex;gap:6px;font:700 14px -apple-system,"Apple SD Gothic Neo",sans-serif;box-shadow:0 4px 14px rgba(0,0,0,.25);border-radius:10px;background:#0f172a;padding:5px';
    const btn = (txt, bg, fn, title) => {
      const b = document.createElement('button');
      b.textContent = txt; b.title = title || '';
      b.style.cssText = 'all:unset;cursor:pointer;color:#fff;background:' + bg + ';padding:7px 12px;border-radius:7px;white-space:nowrap';
      b.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); fn(); });
      box.appendChild(b);
    };
    btn('← 뒤로', '#334155', () => { if (history.length > 1) history.back(); else location.href = 'http://127.0.0.1:8600/'; }, '이전 화면');
    btn('🛒 쇼핑몰', '#f97316', () => { location.href = 'http://127.0.0.1:8600/'; }, '쇼핑몰 프로그램으로');
    btn('✕', '#475569', () => box.remove(), '버튼 숨기기');
    (document.body || document.documentElement).appendChild(box);
  });
})();
