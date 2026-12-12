// 🤖 AI 작업 (v3.6) — 쇼핑몰 프로그램 채팅창(127.0.0.1:8600/agent)에서 온 명령으로 크롬을 직접 조작.
// chrome.debugger(크롬 개발자 프로토콜)로 실제 마우스·키보드와 같은 입력을 보냄 → 캔바·1688·쿠팡 WING 같은 복잡한 화면도 동작.
// 조작 중에는 크롬 위에 "쇼핑몰 도우미이(가) 이 브라우저를 디버깅하기 시작했습니다" 띠가 보여요 (정상). [취소]를 누르면 조작이 멈춰요.
// 안전: 결제·구매·주문·신청·제출·판매요청·삭제 버튼은 누르기 전에 멈추고 승인 요청 · 비밀번호·카드·통관부호 칸에는 입력 안 함.

const AG = { attached: new Set(), scale: {}, win: null, chooser: {} };
const AG_RISKY = /결제|구매하기|바로\s*구매|주문하기|주문\s*완료|신청하기|신청\s*완료|대행\s*신청|제출|판매\s*요청|승인\s*요청|검수\s*요청|등록\s*요청|삭제|탈퇴|송금|이체|checkout|place\s*order|pay\s*now|buy\s*now|submit|delete/i;
const AG_SECRET = /password|passwd|비밀번호|비번|card|카드\s*번호|cvc|cvv|통관|개인통관|pccc|주민|security\s*code/i;
const agSleep = ms => new Promise(r => setTimeout(r, ms));

function agDbg(tabId, method, params) { return chrome.debugger.sendCommand({ tabId }, method, params || {}); }
async function agAttach(tabId) {
  if (AG.attached.has(tabId)) return;
  try { await chrome.debugger.attach({ tabId }, '1.3'); }
  catch (e) {
    const m = String((e && e.message) || e);
    if (!/already attached/i.test(m)) throw new Error('이 탭은 조작할 수 없어요 (크롬 설정 화면이거나 개발자도구가 열려 있으면 닫아 주세요): ' + m);
  }
  AG.attached.add(tabId);
  try { await agDbg(tabId, 'Page.enable'); await agDbg(tabId, 'Runtime.enable'); await agDbg(tabId, 'DOM.enable'); } catch (e) {}
}
chrome.debugger.onDetach.addListener(src => AG.attached.delete(src.tabId));
chrome.debugger.onEvent.addListener((src, method, params) => { if (method === 'Page.fileChooserOpened') AG.chooser[src.tabId] = params; });
chrome.tabs.onRemoved.addListener(id => { AG.attached.delete(id); delete AG.scale[id]; });

async function agEval(tabId, expr) {
  const r = await agDbg(tabId, 'Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error('페이지 스크립트 오류: ' + ((r.exceptionDetails.exception && r.exceptionDetails.exception.description) || r.exceptionDetails.text));
  return r.result ? r.result.value : undefined;
}
async function agWaitLoad(tabId, ms) {
  const t0 = Date.now();
  while (Date.now() - t0 < (ms || 30000)) { const t = await chrome.tabs.get(tabId); if (t.status === 'complete') break; await agSleep(400); }
  await agSleep(900);
}
async function agWindow(senderTab) {   // AI 작업용 크롬 창 (채팅 창 옆)
  if (AG.win) { try { await chrome.windows.get(AG.win); return AG.win; } catch (e) { AG.win = null; } }
  const opts = { type: 'normal', focused: true, url: 'about:blank' };
  try {
    const w = await chrome.windows.get(senderTab.windowId);
    if (w.state === 'normal' && w.width >= 1100) {
      const half = Math.floor(w.width / 2);
      await chrome.windows.update(w.id, { width: half });
      Object.assign(opts, { left: w.left + half, top: w.top, width: w.width - half, height: w.height });
    }
  } catch (e) {}
  let w;
  try { w = await chrome.windows.create(opts); }
  catch (e) { w = await chrome.windows.create({ type: 'normal', focused: true, url: 'about:blank' }); }   // 화면이 작아 옆자리에 못 놓으면 그냥 새 창
  AG.win = w.id; AG.blank = w.tabs && w.tabs[0] ? w.tabs[0].id : null;
  return w.id;
}
async function agFront(tabId) {   // 화면 캡처·클릭 전에 그 탭을 앞으로 (채팅 창은 그대로)
  const t = await chrome.tabs.get(tabId);
  if (!t.active) { await chrome.tabs.update(tabId, { active: true }); await agSleep(350); }
  await agAttach(tabId);
}
function agCheckUrl(u) { if (!/^https?:\/\//.test(String(u || ''))) throw new Error('http/https 주소만 열 수 있어요'); }

async function agShot(tabId) {
  await agFront(tabId);
  const [w, h] = await agEval(tabId, '[innerWidth, innerHeight]');
  const r = await agDbg(tabId, 'Page.captureScreenshot', { format: 'jpeg', quality: 80 });
  const blob = await (await fetch('data:image/jpeg;base64,' + r.data)).blob();
  const bmp = await createImageBitmap(blob);
  const outW = Math.min(1280, w), sc = outW / w, outH = Math.round(h * sc);
  const cv = new OffscreenCanvas(outW, outH);
  cv.getContext('2d').drawImage(bmp, 0, 0, outW, outH);
  const ob = await cv.convertToBlob({ type: 'image/jpeg', quality: 0.6 });
  const buf = new Uint8Array(await ob.arrayBuffer());
  let bin = ''; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  AG.scale[tabId] = sc;
  return { image: btoa(bin), width: outW, height: outH };
}
async function agScale(tabId) {
  if (AG.scale[tabId]) return AG.scale[tabId];
  const w = await agEval(tabId, 'innerWidth'); AG.scale[tabId] = Math.min(1280, w) / w; return AG.scale[tabId];
}

const AG_READ = `(() => {
  const sc = __SC__, MAX = __MAX__;
  const vis = el => { const r = el.getBoundingClientRect(); if (r.width < 4 || r.height < 4 || r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) return null;
    const s = getComputedStyle(el); if (s.visibility === 'hidden' || s.display === 'none' || +s.opacity === 0) return null; return r; };
  let n = window.__sdRef || 0; const els = [];
  document.querySelectorAll('a,button,input,select,textarea,[role=button],[role=link],[role=tab],[role=menuitem],[role=option],[role=checkbox],[contenteditable=true],[onclick],summary,label').forEach(el => {
    if (els.length >= 150) return; const r = vis(el); if (!r) return;
    if (!el.dataset.sdref) el.dataset.sdref = String(++n);
    const t = (el.innerText || el.value || el.getAttribute('aria-label') || el.placeholder || el.title || el.alt || '').trim().replace(/\\s+/g, ' ').slice(0, 60);
    els.push({ ref: +el.dataset.sdref, tag: el.tagName.toLowerCase() + (el.type ? ':' + el.type : ''), text: t, x: Math.round((r.left + r.width / 2) * sc), y: Math.round((r.top + r.height / 2) * sc) });
  });
  window.__sdRef = n;
  const seen = new Set(), imgs = [];
  [...document.images].forEach(i => { const s = i.currentSrc || i.src || i.dataset.src || ''; if (!s || seen.has(s) || s.startsWith('data:')) return;
    if ((i.naturalWidth || i.width) >= 250 && (i.naturalHeight || i.height) >= 250) { seen.add(s); imgs.push({ src: s, w: i.naturalWidth, h: i.naturalHeight }); } });
  return { title: document.title, url: location.href, text: (document.body ? document.body.innerText : '').replace(/\\n{3,}/g, '\\n\\n').slice(0, MAX),
    elements: els, images: imgs.slice(0, 40), scroll_y: Math.round(scrollY), page_height: document.documentElement.scrollHeight, viewport: [Math.round(innerWidth * sc), Math.round(innerHeight * sc)] };
})()`;

async function agPoint(tabId, cmd) {   // ref 또는 캡처 좌표 → 화면(CSS) 좌표
  if (cmd.ref) {
    const p = await agEval(tabId, `(() => { const e = document.querySelector('[data-sdref="${Number(cmd.ref)}"]'); if (!e) return null;
      e.scrollIntoView({ block: 'center', inline: 'center' }); const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()`);
    if (!p) throw new Error('ref ' + cmd.ref + ' 요소를 찾지 못했어요. browser_read 를 다시 해 주세요.');
    await agSleep(250);
    return p;
  }
  if (cmd.x == null || cmd.y == null) return null;
  const sc = await agScale(tabId);
  return [cmd.x / sc, cmd.y / sc];
}
async function agLabelAt(tabId, x, y) {
  return await agEval(tabId, `(() => { const e = document.elementFromPoint(${x}, ${y}); if (!e) return ['', ''];
    const b = e.closest('button,a,[role=button],input,label,summary') || e;
    return [(b.innerText || b.value || b.getAttribute('aria-label') || b.title || '').trim().replace(/\\s+/g, ' ').slice(0, 60), location.href]; })()`);
}
async function agClickAt(tabId, x, y, count) {
  await agDbg(tabId, 'Input.dispatchMouseEvent', { type: 'mouseMoved', x, y });
  for (let i = 1; i <= (count || 1); i++) {
    await agDbg(tabId, 'Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: i });
    await agDbg(tabId, 'Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: i });
  }
}
const AG_KEYS = { Enter: [13, '\r'], Tab: [9], Escape: [27], Backspace: [8], Delete: [46], ArrowDown: [40], ArrowUp: [38], ArrowLeft: [37], ArrowRight: [39],
  PageDown: [34], PageUp: [33], Home: [36], End: [35], Space: [32, ' '] };
const AG_CMDS = { a: 'selectAll', c: 'copy', v: 'paste', x: 'cut', z: 'undo', y: 'redo' };
async function agPress(tabId, combo) {
  const parts = String(combo).split('+').map(s => s.trim()).filter(Boolean);
  let key = parts.pop(); let mods = 0, cmdMod = false;
  for (const m of parts.map(s => s.toLowerCase())) { if (m === 'alt') mods |= 1; else if (m === 'ctrl' || m === 'control') { mods |= 2; cmdMod = true; } else if (m === 'meta' || m === 'cmd') { mods |= 4; cmdMod = true; } else if (m === 'shift') mods |= 8; }
  if (key === ' ') key = 'Space';
  const def = AG_KEYS[key] || AG_KEYS[key[0].toUpperCase() + key.slice(1)];
  const one = !def && key.length === 1;
  const vk = def ? def[0] : key.toUpperCase().charCodeAt(0);
  const base = { modifiers: mods, windowsVirtualKeyCode: vk, key: def ? (key === 'Space' ? ' ' : key) : key, code: def ? (key === 'Space' ? 'Space' : key) : ('Key' + key.toUpperCase()) };
  const down = Object.assign({ type: 'keyDown' }, base);
  if (cmdMod && one && AG_CMDS[key.toLowerCase()]) down.commands = [AG_CMDS[key.toLowerCase()]];
  else if (!cmdMod && ((def && def[1]) || one)) down.text = def ? def[1] : key;
  await agDbg(tabId, 'Input.dispatchKeyEvent', down);
  await agDbg(tabId, 'Input.dispatchKeyEvent', Object.assign({ type: 'keyUp' }, base));
}
function agApproved(label, list) { return (list || []).some(a => a && label && (a === label || label.indexOf(a) >= 0 || a.indexOf(label) >= 0)); }

async function agRun(cmd, senderTab) {
  const a = cmd.action, tab = cmd.tab != null ? Number(cmd.tab) : null;
  if (a === 'tabs') {
    const ts = await chrome.tabs.query({});
    return { ok: true, tabs: ts.filter(t => /^https?:/.test(t.url || '') && t.id !== senderTab.id).slice(0, 40).map(t => ({ tab: t.id, title: (t.title || '').slice(0, 60), url: (t.url || '').slice(0, 150), active: t.active })) };
  }
  if (a === 'open') {
    agCheckUrl(cmd.url);
    const wid = await agWindow(senderTab);
    const t = await chrome.tabs.create({ windowId: wid, url: cmd.url, active: true });
    if (AG.blank) { chrome.tabs.remove(AG.blank).catch(() => {}); AG.blank = null; }
    await agWaitLoad(t.id); await agAttach(t.id);
    const t2 = await chrome.tabs.get(t.id);
    return { ok: true, tab: t.id, title: t2.title, url: t2.url };
  }
  if (tab == null) throw new Error('tab 번호가 필요해요 (browser_open 또는 browser_tabs)');
  if (tab === senderTab.id) throw new Error('채팅 화면 탭은 조작하지 않아요. 프로그램 화면은 browser_open 으로 새 탭에 여세요.');
  if (a === 'close') { await chrome.tabs.remove(tab); return { ok: true }; }
  if (a === 'navigate') {
    await agAttach(tab);
    if (cmd.url === 'back') await agEval(tab, 'history.back()'); else { agCheckUrl(cmd.url); await chrome.tabs.update(tab, { url: cmd.url }); }
    await agSleep(600); await agWaitLoad(tab);
    const t = await chrome.tabs.get(tab); return { ok: true, title: t.title, url: t.url };
  }
  if (a === 'screenshot') { const s = await agShot(tab); const t = await chrome.tabs.get(tab); return Object.assign({ ok: true, title: t.title, url: t.url }, s); }
  if (a === 'read') {
    await agFront(tab);
    const sc = await agScale(tab);
    const r = await agEval(tab, AG_READ.replace('__SC__', String(sc)).replace('__MAX__', String(Math.min(Number(cmd.max_chars) || 5000, 15000))));
    return Object.assign({ ok: true, note: '좌표(x,y)는 browser_screenshot 캡처 기준' }, r);
  }
  if (a === 'scroll') {
    await agFront(tab);
    let p = await agPoint(tab, cmd);
    if (!p) { const wh = await agEval(tab, '[innerWidth / 2, innerHeight / 2]'); p = wh; }
    await agDbg(tab, 'Input.dispatchMouseEvent', { type: 'mouseWheel', x: p[0], y: p[1], deltaX: 0, deltaY: Number(cmd.dy) || 600 });
    await agSleep(500);
    return { ok: true, scroll_y: await agEval(tab, 'Math.round(scrollY)') };
  }
  if (a === 'click') {
    await agFront(tab);
    const p = await agPoint(tab, cmd);
    if (!p) throw new Error('ref 또는 x,y 가 필요해요');
    const [label, url] = await agLabelAt(tab, p[0], p[1]);
    let used = null;
    if (AG_RISKY.test(label)) {
      if (!agApproved(label, cmd.approved)) return { ok: false, needs_approval: true, label, url };
      used = (cmd.approved || []).find(x => x && (x === label || label.indexOf(x) >= 0 || x.indexOf(label) >= 0));
    }
    await agClickAt(tab, p[0], p[1], cmd.double ? 2 : 1);
    await agSleep(700);
    const t = await chrome.tabs.get(tab);
    return { ok: true, clicked: label, title: t.title, url: t.url, used_approval: used };
  }
  if (a === 'type') {
    await agFront(tab);
    const p = await agPoint(tab, cmd);
    if (p) { await agClickAt(tab, p[0], p[1], 1); await agSleep(250); }
    const info = await agEval(tab, `(() => { const e = document.activeElement; if (!e) return '';
      return [e.type || '', e.name || '', e.id || '', e.placeholder || '', e.autocomplete || '', e.getAttribute('aria-label') || '', (e.labels && e.labels[0] ? e.labels[0].innerText : '')].join(' '); })()`);
    if (AG_SECRET.test(info || '')) return { ok: false, error: '비밀번호·카드·통관부호 같은 칸은 AI가 입력하지 않아요. 사장님이 직접 입력해 주세요.' };
    if (cmd.clear) { await agPress(tab, 'ctrl+a'); await agPress(tab, 'Backspace'); }
    await agDbg(tab, 'Input.insertText', { text: String(cmd.text || '') });
    if (cmd.enter) { await agSleep(150); await agPress(tab, 'Enter'); await agSleep(900); }
    return { ok: true, typed: String(cmd.text || '').length };
  }
  if (a === 'key') { await agFront(tab); await agPress(tab, cmd.key || 'Enter'); await agSleep(400); return { ok: true }; }
  if (a === 'upload') {
    await agFront(tab);
    const files = (cmd.files || []).map(String);
    if (!files.length) throw new Error('올릴 파일이 없어요');
    const isInput = cmd.ref ? await agEval(tab, `!!(document.querySelector('[data-sdref="${Number(cmd.ref)}"]') || {}).matches && document.querySelector('[data-sdref="${Number(cmd.ref)}"]').matches('input[type=file]')`) : false;
    const doc = await agDbg(tab, 'DOM.getDocument', { depth: 0 });
    if (isInput) {
      const q = await agDbg(tab, 'DOM.querySelector', { nodeId: doc.root.nodeId, selector: `[data-sdref="${Number(cmd.ref)}"]` });
      await agDbg(tab, 'DOM.setFileInputFiles', { files, nodeId: q.nodeId });
      return { ok: true, uploaded: files.length, how: 'input' };
    }
    const p = await agPoint(tab, cmd);
    if (!p) {   // 버튼 위치를 안 주면 화면의 첫 파일 칸에 바로 넣기
      const q = await agDbg(tab, 'DOM.querySelector', { nodeId: doc.root.nodeId, selector: 'input[type=file]' });
      if (!q.nodeId) throw new Error('파일 올리기 칸을 찾지 못했어요. 업로드 버튼의 ref 또는 x,y 를 주세요.');
      await agDbg(tab, 'DOM.setFileInputFiles', { files, nodeId: q.nodeId });
      return { ok: true, uploaded: files.length, how: 'first-input' };
    }
    delete AG.chooser[tab];
    await agDbg(tab, 'Page.setInterceptFileChooserDialog', { enabled: true });
    try {
      await agClickAt(tab, p[0], p[1], 1);
      for (let i = 0; i < 30 && !AG.chooser[tab]; i++) await agSleep(200);
      if (!AG.chooser[tab]) throw new Error('파일 선택 창이 열리지 않았어요. [파일 업로드] 버튼 위치를 다시 확인해 주세요.');
      await agDbg(tab, 'DOM.setFileInputFiles', { files, backendNodeId: AG.chooser[tab].backendNodeId });
    } finally { await agDbg(tab, 'Page.setInterceptFileChooserDialog', { enabled: false }).catch(() => {}); }
    await agSleep(800);
    return { ok: true, uploaded: files.length, how: 'chooser' };
  }
  throw new Error('모르는 명령: ' + a);
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (!msg || msg.type !== 'sdAgent') return;
  if (!sender.tab || !/^http:\/\/(127\.0\.0\.1|localhost):8600\/agent/.test(sender.url || sender.tab.url || '')) { reply({ ok: false, error: '허용되지 않은 화면' }); return; }
  agRun(msg.cmd || {}, sender.tab).then(reply, e => reply({ ok: false, error: String((e && e.message) || e) }));
  return true;
});
