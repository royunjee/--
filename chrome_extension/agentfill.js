// 차이나꾹 구매대행 신청서: 상품 화면에서 [② 차이나꾹 대행신청]을 누르면 상품 정보를 자동으로 채움.
// 1) 칸 이름(상품URL·상품명·옵션·수량·단가·요청사항)으로 자동 찾기  2) 못 찾은 칸은 [📍 칸 지정] → 그 칸을 한 번 클릭하면
//    다음부터 그 칸에 자동으로 채움(이 크롬에 기억).  ⚠️ 배송지·연락처·통관부호·비밀번호 칸은 절대 채우지 않고, 신청·결제 버튼도 누르지 않음.
(async () => {
  const st0 = (await chrome.runtime.sendMessage({ type: 'formUrls' })) || (await SD.settings());
  const formHost = u => { try { return new URL(u).host; } catch (e) { return ''; } };
  // 신청서 화면(설정한 대행신청 주소와 같은 사이트)에서만 동작 — 도매꾹 상품·검색 화면에서는 아무것도 안 함
  const agent = formHost(st0.chinaggook_url) === location.host ? 'chinaggook' : (formHost(st0.imspeed_url) === location.host ? 'imspeed' : '');
  if (!agent) return;
  const o = await chrome.runtime.sendMessage({ type: 'takeOrder', agent });
  if (!o) return;
  const bad = /수취|받는|배송지|우편|주소지|(받|배송|수령)\S*\s*주소|통관|연락|전화|휴대|이메일|email|phone|tel|zip|addr|pccc|비밀|password|카드|계좌/;
  const rules = [['url', /(상품|구매|쇼핑몰)?\s*(url|링크|link)|상품\s*주소|구매\s*주소|goods_?url|item_?url|prd_?url/], ['title', /상품명|품명|제품명|goods_?name|item_?name|prd_?name/],
    ['option', /옵션|색상|사이즈|규격|option|color|size/], ['qty', /수량|개수|qty|quantity|\bea\b|cnt/], ['price', /단가|가격|금액|price|위안|cny|元/],
    ['memo', /요청|메모|비고|memo|request|comment/]];
  const names = { url: '상품URL', title: '상품명', option: '옵션', qty: '수량', price: '단가(위안)', memo: '요청사항' };
  const MAPKEY = 'fieldmap_' + location.host + location.pathname;
  const learned = (await chrome.storage.local.get(MAPKEY))[MAPKEY] || {};
  const lab = e => { let l = ''; if (e.id) { const lb = document.querySelector('label[for="' + e.id + '"]'); if (lb) l = lb.innerText; }
    if (!l && e.closest('label')) l = e.closest('label').innerText;
    if (!l) { const c = e.closest('td,dd,li,div'); const p = c && c.previousElementSibling; l = p ? p.innerText : ''; }
    if (!l) { const tr = e.closest('tr'); const th = tr && tr.querySelector('th'); l = th ? th.innerText : ''; }
    return ((l || '') + ' ' + (e.name || '') + ' ' + (e.id || '') + ' ' + (e.placeholder || '')).toLowerCase(); };
  const setv = (e, v) => { const proto = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : (e.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype);
    const d = Object.getOwnPropertyDescriptor(proto, 'value'); d && d.set ? d.set.call(e, v) : (e.value = v);
    e.dispatchEvent(new Event('input', { bubbles: true })); e.dispatchEvent(new Event('change', { bubbles: true })); e.style.outline = '3px solid #22c55e'; };
  const sel = e => {   // 다음에도 같은 칸을 찾을 수 있는 주소
    if (e.name) return e.tagName.toLowerCase() + '[name="' + e.name + '"]';
    if (e.id) return '#' + CSS.escape(e.id);
    const all = [...document.querySelectorAll(e.tagName)]; return e.tagName.toLowerCase() + ':nth-of-type-global(' + all.indexOf(e) + ')';
  };
  const find = s => { const m = s.match(/^(\w+):nth-of-type-global\((\d+)\)$/); if (m) return document.querySelectorAll(m[1])[+m[2]] || null;
    try { return document.querySelector(s); } catch (e) { return null; } };
  const usable = e => e && !['hidden', 'password', 'checkbox', 'radio', 'submit', 'button', 'file'].includes(e.type) && !e.disabled && !e.readOnly;
  const esc = v => String(v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const has = k => o[k] !== undefined && o[k] !== '' && o[k] !== null;
  const put = (e, k) => { if (e.tagName === 'SELECT') { const opt = [...e.options].find(x => x.text.indexOf(String(o[k])) >= 0); if (!opt) return false; setv(e, opt.value); }
    else setv(e, String(o[k])); return true; };
  const done = {};
  const fill = () => {
    for (const [k, s] of Object.entries(learned)) {   // ① 사장님이 지정해 둔 칸 먼저
      if (done[k] || !has(k)) continue; const e = find(s);
      if (usable(e) && !bad.test(lab(e)) && !(e.value && String(e.value).trim()) && put(e, k)) done[k] = 1;
    }
    const els = [...document.querySelectorAll('input,textarea,select')].filter(usable);
    for (const e of els) { const L = lab(e); if (bad.test(L)) continue;   // ② 칸 이름으로 자동 찾기
      for (const [k, re] of rules) { if (done[k] || !has(k) || !re.test(L)) continue;
        if (e.value && String(e.value).trim() !== '') continue;
        if (put(e, k)) { done[k] = 1; break; } } }
    return Object.keys(done).length;
  };
  // 안내 패널
  const box = document.createElement('div');
  box.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483647;width:330px;background:#fff;border:2px solid #16a34a;border-radius:12px;'
    + 'box-shadow:0 8px 24px rgba(0,0,0,.2);font:13px -apple-system,sans-serif;color:#111;padding:12px';
  document.body.appendChild(box);
  let picking = null;
  // 대량 신청 대기열: 사장님이 사이트의 [신청]을 누르면(또는 아래 버튼) 다음 상품 신청서를 자동으로 연다.
  const qi = o.qid ? (await chrome.runtime.sendMessage({ type: 'queueInfo' })) || {} : {};
  let qstate = '';
  const qbar = () => !o.qid ? '' : `<div style="margin-top:8px;padding-top:8px;border-top:1px dashed #16a34a">
      <b>📦 대량 신청 ${qi.pos || '?'} / ${qi.total || '?'}</b> ${qstate ? '<span style="color:#166534">' + esc(qstate) + '</span>' : ''}
      <div style="color:#666;margin:4px 0">확인 후 사이트의 [신청]을 누르면 다음 상품 신청서가 자동으로 열려요.</div>
      <div style="display:flex;gap:4px">${qstate ? '' : `<button data-q="done" style="flex:2;border:0;background:#16a34a;color:#fff;border-radius:6px;padding:5px;cursor:pointer">✅ 신청했어요 → 다음</button>
      <button data-q="skip" style="flex:1;border:1px solid #999;background:#fff;border-radius:6px;padding:5px;cursor:pointer">⏭ 건너뛰기</button>`}
      <button data-q="stop" style="flex:1;border:1px solid #dc2626;color:#dc2626;background:#fff;border-radius:6px;padding:5px;cursor:pointer">⏹ 멈춤</button></div></div>`;
  let qsent = false;
  const qres = r => {
    if (!o.qid || (qsent && r !== 'stop')) return;
    qsent = true;
    qstate = { done: '✅ 신청 완료 — 다음 상품을 여는 중…', skip: '⏭ 건너뜀 — 다음 상품을 여는 중…', stop: '⏹ 멈췄어요. 프로그램에서 다시 시작할 수 있어요.' }[r];
    chrome.runtime.sendMessage({ type: 'queueResult', qid: o.qid, result: r });
    render();
  };
  document.addEventListener('submit', ev => { if (!box.contains(ev.target)) qres('done'); }, true);
  const render = () => {
    const rows = Object.keys(names).filter(has).map(k => `<div style="display:flex;justify-content:space-between;align-items:center;margin:4px 0">
      <span>${done[k] ? '✅' : '⬜'} <b>${names[k]}</b> <span style="color:#666">${esc(String(o[k]).slice(0, 26))}</span></span>
      ${done[k] ? '' : `<button data-k="${k}" style="border:1px solid #16a34a;background:#f0fdf4;border-radius:6px;padding:2px 6px;cursor:pointer">📍 칸 지정</button>`}</div>`).join('');
    box.innerHTML = `<div style="font-weight:700;margin-bottom:6px">🛒 쇼핑몰 도우미 — ${SD.AGENTS[agent].name} 신청서 자동 입력</div>${o.ledger ? '<div style="color:#166534;margin-bottom:4px">' + esc(o.ledger) + '</div>' : ''}${rows}
      <div style="color:#666;margin-top:6px">${picking ? '👉 <b>' + names[picking] + '</b>을(를) 넣을 칸을 클릭하세요 (Esc 취소)'
        : '못 채운 칸은 [📍 칸 지정] 후 그 칸을 한 번 클릭하면, 다음부터 자동으로 채워요. 확인 후 신청·결제는 직접 눌러 주세요.'}</div>
      <div style="color:#b45309;margin-top:4px">배송지·연락처·통관부호 칸은 채우지 않아요.</div>${qbar()}`;
    box.querySelectorAll('button[data-k]').forEach(b => b.onclick = ev => { ev.stopPropagation(); picking = b.dataset.k; render(); });
    box.querySelectorAll('button[data-q]').forEach(b => b.onclick = ev => { ev.stopPropagation(); qres(b.dataset.q); });
  };
  document.addEventListener('click', async ev => {
    if (!picking || box.contains(ev.target)) return;
    const e = ev.target.closest('input,textarea,select');
    if (!usable(e)) return;
    ev.preventDefault(); ev.stopPropagation();
    if (bad.test(lab(e))) { alertBox('이 칸은 개인정보(배송지·연락처·통관부호) 칸이라 자동 입력하지 않아요.'); picking = null; render(); return; }
    learned[picking] = sel(e);
    await chrome.storage.local.set({ [MAPKEY]: learned });
    if (put(e, picking)) done[picking] = 1;
    picking = null; render(); check();
  }, true);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && picking) { picking = null; render(); } });
  const alertBox = m => { const n = document.createElement('div'); n.textContent = m;
    n.style.cssText = 'position:fixed;top:16px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#b45309;color:#fff;padding:8px 14px;border-radius:8px;font:13px sans-serif';
    document.body.appendChild(n); setTimeout(() => n.remove(), 3500); };
  let sent = false;
  const check = () => { if (!sent && Object.keys(done).length >= 2) { sent = true; chrome.runtime.sendMessage({ type: 'orderDone', filled: Object.keys(done) }); } };
  fill(); render(); check();
  const obs = new MutationObserver(() => { const before = Object.keys(done).length; fill(); if (Object.keys(done).length !== before) { render(); check(); } });
  obs.observe(document.body, { childList: true, subtree: true });
})();
