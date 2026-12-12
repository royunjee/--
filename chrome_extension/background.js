importScripts('agent_bg.js');   // v3.6 🤖 AI 작업: 프로그램 채팅창 명령으로 크롬 조작
// 탭 사이 연결: 1688 → 쿠팡(시세 읽기) → 1688(결과 표시) → 아이엠스피드(자동 입력)
async function rate() {
  const c = (await chrome.storage.local.get('rate')).rate;
  if (c && Date.now() - c.at < 6 * 3600 * 1000) return c;
  for (const u of ['https://api.frankfurter.dev/v1/latest?base=CNY&symbols=KRW', 'https://api.frankfurter.app/latest?from=CNY&to=KRW']) {
    try { const r = await fetch(u); if (r.ok) { const d = await r.json(); if (d.rates && d.rates.KRW) { const v = { value: d.rates.KRW, date: d.date, at: Date.now() }; await chrome.storage.local.set({ rate: v }); return v; } } } catch (e) {}
  }
  return null;
}
// 대량 신청 대기열: 다음 상품 화면을 연다 (그 화면의 도우미 패널이 신청서를 열어 칸을 채움 — 신청은 사장님이 직접)
async function queueNext(reuseTab) {
  let j;
  try {
    const r = await fetch('http://127.0.0.1:8502/queue_next', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    j = await r.json();
  } catch (e) { return; }
  if (!j.ok) return;
  if (j.done) { await chrome.storage.local.remove('queueInfo'); await chrome.tabs.create({ url: 'http://127.0.0.1:8501/', active: true }); return; }
  const c = j.counts || {};
  await chrome.storage.local.set({ queueInfo: { pos: (c['신청 완료'] || 0) + (c['건너뜀'] || 0) + 1, total: j.total, qid: j.item.ID } });
  if (reuseTab) { try { await chrome.tabs.update(reuseTab, { url: j.url, active: true }); return; } catch (e) {} }
  await chrome.tabs.create({ url: j.url, active: true });
}
// 신청서 주소: 쇼핑몰 프로그램(🔌 자동 연결 센터)에 적은 주소가 우선, 없으면 확장 설정값
async function formUrls() {
  const s = Object.assign({ imspeed_url: 'https://imspeed.kr/', chinaggook_url: 'https://chinaggook.domeggook.com/home/leaving/write.php' },
                          (await chrome.storage.local.get('settings')).settings || {});
  try {
    const c = await (await fetch('http://127.0.0.1:8502/config')).json();
    if (c && c.chinaggook_form_url) s.chinaggook_url = c.chinaggook_form_url;
  } catch (e) {}
  return s;
}
// 🏆 베스트 자동 새로고침: 프로그램이 알려 준 베스트 주소를 뒤쪽 탭으로 열고 → best2shop.js가 읽어 보내면 → 탭을 닫음
async function bestRefreshAll(api) {
  let j;
  try { j = await (await fetch('http://127.0.0.1:8600' + (api || '/api/best/urls'))).json(); } catch (e) { return { ok: false, message: '쇼핑몰 프로그램이 꺼져 있어요.' }; }
  const urls = (j.urls || []).slice(0, 12);
  if (!urls.length) return { ok: false, message: api ? '확인할 상품이 없어요 → 먼저 [내 쿠팡 상품 불러오기]' : '열 베스트 주소가 없어요.' };
  // 작업 화면을 가리지 않게 '최소화된 창' 하나에서 열고, 다 읽으면 창째 닫음
  let win;
  try { win = await chrome.windows.create({ url: urls[0], state: 'minimized', focused: false }); } catch (e) { return { ok: false, message: '창을 못 열었어요.' }; }
  const ids = [win.tabs[0].id];
  const remember = async id => { const { bestTabs = [] } = await chrome.storage.session.get('bestTabs'); await chrome.storage.session.set({ bestTabs: bestTabs.concat(id).slice(-50), bestWin: win.id }); };
  await remember(ids[0]);
  for (const u of urls.slice(1)) {
    await new Promise(z => setTimeout(z, 1500));      // 한꺼번에 몰아서 열지 않음
    try { const t = await chrome.tabs.create({ windowId: win.id, url: u, active: false }); ids.push(t.id); await remember(t.id); } catch (e) {}
  }
  setTimeout(() => chrome.windows.remove(win.id).catch(() => {}), 60000);   // 못 읽은 탭이 있어도 1분 뒤 창 닫기
  return { ok: true, opened: ids.length };
}
async function bestAuto(minutes) {
  await chrome.alarms.clear('bestAuto');
  if (minutes && minutes >= 30) chrome.alarms.create('bestAuto', { periodInMinutes: minutes, delayInMinutes: 1 });
  await chrome.storage.local.set({ bestAutoMin: minutes || 0 });
  return { ok: true, minutes: minutes || 0 };
}
chrome.alarms && chrome.alarms.onAlarm.addListener(a => { if (a.name === 'bestAuto') bestRefreshAll(); if (a.name === 'rgscanAuto') bestRefreshAll('/api/rgscan/urls'); });
chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  (async () => {
    if (msg.type === 'best_split') {   // ◧ 반쪽 창: 쇼핑몰 창 = 왼쪽 반 · 사이트 창 = 오른쪽 반 (오른쪽 창이 이미 있으면 새 탭으로)
      const u = String(msg.url || '');
      if (!/^https?:\/\//.test(u)) { reply({ ok: false }); return; }
      const s = msg.scr || {}, L = s.left | 0, T = s.top | 0, W = Math.max(800, s.width | 0), H = Math.max(500, s.height | 0), half = Math.floor(W / 2);
      try {
        const me = sender.tab.windowId;
        await chrome.windows.update(me, { state: 'normal' });
        await chrome.windows.update(me, { left: L, top: T, width: half, height: H });
        const { splitWin } = await chrome.storage.session.get('splitWin');
        let ok = false;
        if (splitWin) {
          try { await chrome.tabs.create({ windowId: splitWin, url: u, active: true }); await chrome.windows.update(splitWin, { state: 'normal', left: L + half, top: T, width: W - half, height: H, focused: true }); ok = true; } catch (e) {}
        }
        if (!ok) {
          const w = await chrome.windows.create({ url: u, left: L + half, top: T, width: W - half, height: H, focused: true, type: 'normal' });
          await chrome.storage.session.set({ splitWin: w.id });
        }
        reply({ ok: true });
      } catch (e) { reply({ ok: false, message: String(e) }); }
      return;
    }
    if (msg.type === 'best_winner') { reply(await bestRefreshAll('/api/winner/urls')); return; }
    if (msg.type === 'winnerCapture') {  // 쿠팡 상품 화면 가격·판매자 → 프로그램 (자동으로 연 탭이면 닫음)
      let res;
      try {
        const r = await fetch('http://127.0.0.1:8600/api/winner/capture', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(msg.data || {}) });
        res = await r.json();
      } catch (e) { res = { ok: false, message: '쇼핑몰 프로그램이 꺼져 있어요.' }; }
      const tid = sender && sender.tab && sender.tab.id;
      const { bestTabs = [] } = await chrome.storage.session.get('bestTabs');
      if (bestTabs.includes(tid)) {
        await chrome.storage.session.set({ bestTabs: bestTabs.filter(x => x !== tid) });
        setTimeout(() => chrome.tabs.remove(tid).catch(() => {}), 1500);
      }
      reply(res); return;
    }
    if (msg.type === 'best_cgshot') {   // 📸 쇼핑몰 화면 [자동 캡처] → 차이나꾹 상품 창 열기 → 캡처 + 글자 → 저장 → 창 닫기
      const u = String(msg.url || '');
      if (!/^https:\/\/chinaggook\.domeggook\.com\/(?:home|mob)\/product\/view\.php/.test(u)) { reply({ ok: false, message: '차이나꾹 상품 주소가 아니에요.' }); return; }
      let win;
      try {
        win = await chrome.windows.create({ url: u, focused: true, type: 'normal', width: 1280, height: 1000 });
        const tid = win.tabs[0].id;
        for (let i = 0; i < 50; i++) { const tb = await chrome.tabs.get(tid); if (tb.status === 'complete') break; await new Promise(z => setTimeout(z, 500)); }
        await new Promise(z => setTimeout(z, 2500));          // 사진·가격이 다 그려질 때까지
        const tb = await chrome.tabs.get(tid);
        if (!/chinaggook\.domeggook\.com\/(?:home|mob)\/product\/view\.php/.test(tb.url || '')) {
          reply({ ok: false, message: '차이나꾹 로그인 화면으로 넘어갔어요 → 차이나꾹에 먼저 로그인해 주세요.' });
          chrome.windows.remove(win.id).catch(() => {}); return;
        }
        let page = null;
        try { page = await chrome.tabs.sendMessage(tid, { type: 'sdGetPage' }); } catch (e) {}
        const png = await chrome.tabs.captureVisibleTab(win.id, { format: 'png' });
        const r = await fetch('http://127.0.0.1:8600/api/chinaggook/capture-import', { method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url: (page && page.url) || tb.url, text: (page && page.text) || '', images: (page && page.images) || [], screenshot: png, capture_mode: 'auto' }) });
        const res = await r.json();
        chrome.windows.remove(win.id).catch(() => {});
        reply(res);
      } catch (e) {
        if (win) chrome.windows.remove(win.id).catch(() => {});
        reply({ ok: false, message: '자동 캡처 실패: ' + String(e).slice(0, 120) });
      }
      return;
    }
    if (msg.type === 'best_rgscan') { reply(await bestRefreshAll('/api/rgscan/urls')); return; }
    if (msg.type === 'best_rgauto') {   // 로켓 없는 상품 자동 찾기 (1시간 이상 간격만)
      const m = parseInt(msg.minutes || 0, 10);
      await chrome.alarms.clear('rgscanAuto');
      if (m >= 60) chrome.alarms.create('rgscanAuto', { periodInMinutes: m, delayInMinutes: m });
      reply({ ok: true, minutes: m >= 60 ? m : 0 }); return;
    }
    if (msg.type === 'rgscanCapture') {
      let res;
      try {
        const r = await fetch('http://127.0.0.1:8600/api/rgscan/capture', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(msg.data || {}) });
        res = await r.json();
      } catch (e) { res = { ok: false, message: '쇼핑몰 프로그램이 꺼져 있어요.' }; }
      const tid = sender && sender.tab && sender.tab.id;
      const { bestTabs = [] } = await chrome.storage.session.get('bestTabs');
      if (bestTabs.includes(tid)) {
        await chrome.storage.session.set({ bestTabs: bestTabs.filter(x => x !== tid) });
        setTimeout(() => chrome.tabs.remove(tid).catch(() => {}), 1500);
      }
      reply(res); return;
    }
    if (msg.type === 'best_ping') { reply({ ok: true, version: chrome.runtime.getManifest().version, minutes: (await chrome.storage.local.get('bestAutoMin')).bestAutoMin || 0 }); return; }
    if (msg.type === 'best_refresh') { reply(await bestRefreshAll()); return; }
    if (msg.type === 'best_auto') { reply(await bestAuto(parseInt(msg.minutes || 0, 10))); return; }
    if (msg.type === 'bestCapture') {  // 베스트 화면 글자 → 프로그램
      let res;
      try {
        const r = await fetch('http://127.0.0.1:8600/api/best/capture', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(msg.data || {}) });
        res = await r.json();
      } catch (e) { res = { ok: false, message: '쇼핑몰 프로그램(127.0.0.1:8600)이 꺼져 있어요.' }; }
      const tid = sender && sender.tab && sender.tab.id;
      const { bestTabs = [] } = await chrome.storage.session.get('bestTabs');
      if (res.ok && bestTabs.includes(tid)) {         // 자동으로 연 탭만 닫음 (사장님이 연 탭은 그대로)
        await chrome.storage.session.set({ bestTabs: bestTabs.filter(x => x !== tid) });
        setTimeout(() => chrome.tabs.remove(tid).catch(() => {}), 4000);
      }
      reply(res); return;
    }
    if (msg.type === 'rate') { reply(await rate()); return; }
    if (msg.type === 'checkCoupang') {
      const url = 'https://www.coupang.com/np/search?q=' + encodeURIComponent(msg.keyword);
      const tab = await chrome.tabs.create({ url, active: !msg.auto, openerTabId: sender.tab.id });
      const pend = (await chrome.storage.local.get('pending')).pending || {};
      pend[tab.id] = { src: sender.tab.id, auto: !!msg.auto, keyword: msg.keyword }; await chrome.storage.local.set({ pending: pend });
      reply({ ok: true }); return;
    }
    if (msg.type === 'cgSearch') {  // 쿠팡 상품 화면 [🔎 차이나꾹에서 찾기] (사장님이 누를 때만)
      let res;
      try {
        const r = await fetch('http://127.0.0.1:8502/cg_search', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(msg.data || {}) });
        res = await r.json();
      } catch (e) { reply({ ok: false, message: '쇼핑몰 프로그램이 꺼져 있어요. 바탕화면 [쇼핑몰켜기]를 눌러 주세요.' }); return; }
      if (res.ok && res.url && !(msg.data || {}).dry) await chrome.tabs.create({ url: res.url, openerTabId: sender.tab.id });
      reply(res); return;
    }
    if (msg.type === 'cgSearchMany') {  // 쿠팡 검색 화면에서 고른 상품들 → 차이나꾹 검색 탭 (최대 10개, 사장님이 누를 때만)
      let n = 0, last = '';
      for (const t of (msg.titles || []).slice(0, 10)) {
        try {
          const r = await fetch('http://127.0.0.1:8502/cg_search', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title: t }) });
          const j = await r.json();
          if (j.ok && j.url) { await chrome.tabs.create({ url: j.url, active: false }); n++; await new Promise(z => setTimeout(z, 1200)); }
          else last = j.message || '';
        } catch (e) { reply({ ok: false, message: '쇼핑몰 프로그램이 꺼져 있어요. 바탕화면 [쇼핑몰켜기]를 눌러 주세요.' }); return; }
      }
      reply({ ok: n > 0, opened: n, message: n ? `차이나꾹 검색 탭 ${n}개를 열었어요.` : (last || '열지 못했어요.') }); return;
    }
    if (msg.type === 'markTab') {   // 쇼핑몰 프로그램이 열린 탭 기억 (브라우저 끄면 사라짐)
      const tid = sender && sender.tab && sender.tab.id;
      if (tid != null) {
        const { shopTabs = [] } = await chrome.storage.session.get('shopTabs');
        if (!shopTabs.includes(tid)) await chrome.storage.session.set({ shopTabs: shopTabs.concat(tid).slice(-50) });
      }
      reply({ ok: true });
      return;
    }
    if (msg.type === 'isMarked') {
      const tid = sender && sender.tab && sender.tab.id;
      const { shopTabs = [] } = await chrome.storage.session.get('shopTabs');
      reply({ marked: tid != null && shopTabs.includes(tid) });
      return;
    }
    if (msg.type === 'chinaOrderSnapshot') {
      try {
        const r = await fetch('http://127.0.0.1:8600/api/chinaggook/order-snapshot', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(msg.data || {}) });
        reply(await r.json());
      } catch (e) { reply({ok:false,message:'쇼핑몰 프로그램이 꺼져 있거나 연결되지 않았어요.'}); }
      return;
    }
    if (msg.type === 'cgCapture') {
      const tab = sender.tab;
      if (!tab || !/^https:\/\/chinaggook\.domeggook\.com\/(?:home|mob)\/product\/view\.php/.test(tab.url || '')) {
        reply({ok:false,message:'차이나꾹 개별 상품 화면에서만 캡처할 수 있어요.'}); return;
      }
      try {
        const active = await chrome.tabs.query({active:true,windowId:tab.windowId});
        if (!active[0] || active[0].id !== tab.id) { reply({ok:false,message:'캡처할 차이나꾹 상품 탭을 먼저 선택해 주세요.'}); return; }
        const png = await chrome.tabs.captureVisibleTab(tab.windowId, {format:'png'});
        reply({ok:true,png});
      } catch(e) {reply({ok:false,message:'캡처 실패: '+String(e)});}
      return;
    }
    if (msg.type === 'shopCaptureImport') {
      try {
        const r = await fetch('http://127.0.0.1:8600/api/chinaggook/capture-import',
          {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(msg.data||{})});
        reply(await r.json());
      } catch(e) { reply({ok:false,message:'쇼핑몰 프로그램(8600)이 실행 중인지 확인해 주세요.'}); }
      return;
    }
    if (msg.type === 'shopImport') {  // 차이나꾹 [➕ 쇼핑몰로] → 쇼핑몰 프로그램 (사장님이 누를 때만)
      try {
        const r = await fetch('http://127.0.0.1:8600/api/chinaggook/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(msg.data || {}) });
        reply(await r.json());
      } catch (e) { reply({ ok: false, message: '쇼핑몰 프로그램(127.0.0.1:8600)이 꺼져 있어요. 바탕화면 [쇼핑몰켜기]를 눌러 주세요.' }); }
      return;
    }
    if (msg.type === 'queueAdd') {  // 상품 화면 [➕ 대량 신청 대기열에 담기]
      try {
        const r = await fetch('http://127.0.0.1:8502/queue_add', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(msg.data || {}) });
        reply(await r.json());
      } catch (e) { reply({ ok: false, message: '쇼핑몰 프로그램이 꺼져 있어요.' }); }
      return;
    }
    if (msg.type === 'queueStart') { await queueNext(sender.tab && sender.tab.id); reply({ ok: true }); return; }
    if (msg.type === 'queueInfo') { reply((await chrome.storage.local.get('queueInfo')).queueInfo || null); return; }
    if (msg.type === 'queueResult') {  // 신청서 화면: 사장님이 [신청]을 눌렀음 / 건너뜀 / 멈춤
      const post = (path, body) => fetch('http://127.0.0.1:8502' + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).catch(() => {});
      if (msg.result === 'stop') { await post('/queue_stop', {}); await chrome.storage.local.remove('queueInfo'); reply({ ok: true }); return; }
      await post('/queue_mark', { qid: msg.qid, result: msg.result });
      setTimeout(() => queueNext(null), 1500);
      reply({ ok: true }); return;
    }
    if (msg.type === 'bridge') {  // 쇼핑몰 프로그램(내 맥)으로 보내기
      try {
        const r = await fetch('http://127.0.0.1:8502' + msg.path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(msg.data) });
        reply(await r.json());
      } catch (e) { reply({ ok: false, error: '쇼핑몰 프로그램이 꺼져 있어요. 바탕화면 [쇼핑몰켜기]를 눌러 주세요.' }); }
      return;
    }
    if (msg.type === 'shopComparable') {
      let res;
      try {
        const response = await fetch('http://127.0.0.1:8600/api/chinaggook/coupang-prices/' + encodeURIComponent(msg.productId),
          { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ cards: msg.cards || [], one_click: !!msg.oneClick }) });
        res = await response.json();
      } catch (e) { res = { ok: false, message: '쇼핑몰 서버(8600)에 연결되지 않습니다.' }; }
      reply(res); return;
    }
    if (msg.type === 'appPrice') {  // 프로그램이 '시세 자동 확인'으로 연 쿠팡 탭
      let res = { ok: false };
      try {
        const r = await fetch('http://127.0.0.1:8502/price', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ keyword: msg.keyword, summary: msg.summary, cards: msg.cards || [] }) });
        res = await r.json();
      } catch (e) {}
      setTimeout(() => chrome.tabs.remove(sender.tab.id).catch(() => {}), 1200);
      reply(res); return;
    }
    if (msg.type === 'supplyResult') {  // 프로그램이 연 차이나꾹 1688상품관 검색 탭
      let res = { ok: false };
      try {
        const r = await fetch('http://127.0.0.1:8502/supply', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ keyword: msg.keyword, items: msg.items }) });
        res = await r.json();
      } catch (e) {}
      if (!msg.stay) setTimeout(() => chrome.tabs.remove(sender.tab.id).catch(() => {}), 1200);
      reply(res); return;
    }
    if (msg.type === 'collectResult' || msg.type === 'rankResult') {  // 원클릭 자동화: 상세 수집 · 노출 순위
      const path = msg.type === 'collectResult' ? '/product' : '/rank';
      let res = { ok: false };
      try {
        const r = await fetch('http://127.0.0.1:8502' + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(msg) });
        res = await r.json();
      } catch (e) {}
      setTimeout(() => chrome.tabs.remove(sender.tab.id).catch(() => {}), 1200);
      reply(res); return;
    }
    if (msg.type === 'amIPending') {
      const pend = (await chrome.storage.local.get('pending')).pending || {};
      const pi = pend[sender.tab.id];
      reply({ source: pi ? (pi.src || pi) : null }); return;
    }
    if (msg.type === 'coupangResult') {
      const pend = (await chrome.storage.local.get('pending')).pending || {};
      const pi = pend[sender.tab.id]; delete pend[sender.tab.id]; await chrome.storage.local.set({ pending: pend });
      const src = pi ? (pi.src || pi) : null;
      if (src) {
        try { await chrome.tabs.sendMessage(src, { type: 'coupangResult', summary: msg.summary }); } catch (e) {}
        if (pi.auto) { setTimeout(() => chrome.tabs.remove(sender.tab.id).catch(() => {}), 800); }
        else { try { await chrome.tabs.update(src, { active: true }); } catch (e) {} }
        if (msg.summary && pi.keyword) {  // 시세를 프로그램에도 기록 (꺼져 있으면 조용히 넘어감)
          fetch('http://127.0.0.1:8502/price', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ keyword: pi.keyword, summary: msg.summary }) }).catch(() => {});
        }
      }
      reply({ ok: !!src }); return;
    }
    if (msg.type === 'orderAgent' || msg.type === 'orderImspeed') {  // 구매대행 신청서 열기 (차이나꾹 / 아이엠스피드)
      const agent = msg.agent || 'imspeed';
      let ledger = '';
      try {   // 프로그램 발주 장부에 자동 기록 (같은 상품·옵션 중복이면 알려 줌)
        const r = await fetch('http://127.0.0.1:8502/order', { method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(Object.assign({ page: sender.tab ? sender.tab.url : '' }, msg.order)) });
        const j = await r.json(); ledger = j.message || '';
      } catch (e) { ledger = '프로그램이 꺼져 있어 발주 장부에는 기록하지 못했어요.'; }
      await chrome.storage.local.set({ imOrder: Object.assign({ at: Date.now(), agent, ledger }, msg.order) });
      const s = await formUrls();
      await chrome.tabs.create({ url: agent === 'chinaggook' ? s.chinaggook_url : s.imspeed_url, active: true });
      if (msg.order && msg.order.qid && sender.tab) setTimeout(() => chrome.tabs.remove(sender.tab.id).catch(() => {}), 800);  // 대량 신청: 상품 탭은 정리
      reply({ ok: true }); return;
    }
    if (msg.type === 'formUrls') { reply(await formUrls()); return; }
    if (msg.type === 'takeOrder') {
      const o = (await chrome.storage.local.get('imOrder')).imOrder;
      const ok = o && Date.now() - o.at < 30 * 60 * 1000 && (!msg.agent || (o.agent || 'imspeed') === msg.agent);
      reply(ok ? o : null); return;
    }
    if (msg.type === 'orderDone') { await chrome.storage.local.remove('imOrder'); reply({ ok: true }); return; }
  })();
  return true;
});
