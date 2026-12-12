// 🤖 AI 작업 화면(/agent) ↔ 확장 (v3.7): 채팅창이 보낸 크롬 조작 명령을 배경 스크립트로 전달.
// 모든 화면 오른쪽 아래 💬 GPT 창(쇼핑몰 화면 안의 작은 창) 안에서도 동작하도록 all_frames 로 들어가요.
window.addEventListener('message', ev => {
  if (ev.source !== window || !/^http:\/\/(127\.0\.0\.1|localhost):8600$/.test(ev.origin) || !ev.data || !ev.data.sdAgent) return;
  if (!/^\/agent/.test(location.pathname)) return;
  const d = ev.data.sdAgent;
  if (d.ping) { window.postMessage({ sdAgentReply: 'ping', res: { ok: true, agent: true, version: chrome.runtime.getManifest().version } }, ev.origin); return; }
  chrome.runtime.sendMessage({ type: 'sdAgent', cmd: d.cmd }, res => {
    const err = chrome.runtime.lastError;
    window.postMessage({ sdAgentReply: d.id, res: res || { ok: false, error: err ? err.message : '확장 응답 없음' } }, ev.origin);
  });
});
