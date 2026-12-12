// 쇼핑몰 프로그램(127.0.0.1:8600) 화면이 열린 탭에 '쇼핑몰 탭' 표시 → 그 탭에서 다른 사이트로 가면 backbar.js가 [← 뒤로 · 🛒 쇼핑몰] 버튼을 띄움.
chrome.runtime.sendMessage({ type: 'markTab' }, () => void chrome.runtime.lastError);
// 🏆 베스트 화면의 버튼 ↔ 확장 (이 프로그램 화면에서 온 요청만)
window.addEventListener('message', ev => {
  if (ev.source !== window || !/^http:\/\/(127\.0\.0\.1|localhost):8600$/.test(ev.origin) || !ev.data || !ev.data.sdBest) return;
  const k = ev.data.sdBest;
  if (!['ping', 'refresh', 'auto', 'split', 'winner', 'cgshot', 'rgscan', 'rgauto'].includes(k)) return;
  chrome.runtime.sendMessage({ type: 'best_' + k, minutes: ev.data.minutes, url: ev.data.url, scr: ev.data.scr }, res => {
    void chrome.runtime.lastError;
    window.postMessage({ sdBestReply: k, res: res || null }, ev.origin);
  });
});
