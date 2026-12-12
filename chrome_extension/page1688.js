// 차이나꾹 1688상품관 상품 화면에 도우미 패널 표시 (1688.com 직접 화면은 v1.6부터 사용 안 함)
(async () => {
  const onDome = /(^|\.)domeggook\.com$/.test(location.host);   // 도매꾹 1688상품관 (차이나꾹) — v2.2: 실제 주소는 domeggook.com (1688.domeggook.com 아님)
  const isDetail = /offer\/\d{6,}\.html/.test(location.href) || /offerId=\d{6,}/.test(location.href)
    || (onDome && /[¥￥]\s*\d|\d[\d,]*\s*원/.test(document.body.innerText || '') && /1688|차이나꾹|[¥￥]/.test((document.body.innerText || '') + document.title)
        && !/list\.php/.test(location.pathname) && !!document.querySelector('h1, meta[property="og:title"]'));
  if (/sd-supply=|sd-collect/.test(location.hash) || !isDetail || document.getElementById('sd-panel')) return;
  const autoOrder = (location.hash.match(/sd-order=(chinaggook|imspeed)/) || [])[1];   // 프로그램 [신청서 열기]가 연 탭
  const autoQty = +((location.hash.match(/qty=(\d+)/) || [])[1] || 0);
  const qid = (location.hash.match(/qid=([0-9a-f]{6,12})/) || [])[1] || '';   // 대량 신청 대기열에서 연 상품
  const qopt = decodeURIComponent((location.hash.match(/[#&]opt=([^&]*)/) || [])[1] || '');
  const s = await SD.settings();
  const r = await chrome.runtime.sendMessage({ type: 'rate' });
  const rate = r && r.value ? r.value : s.manual_rate;
  const body = document.body.innerText || '';
  const og = (document.querySelector('meta[property="og:title"]') || {}).content || '';
  const h1 = (document.querySelector('h1') || {}).innerText || '';
  const title = (og || h1 || document.title).replace(/\s*[-_|]\s*(阿里巴巴|1688).*$/, '').trim();
  const cny = (body.match(/[¥￥]\s*(\d{1,6}(?:\.\d{1,2})?)/) || [])[1];
  const krw = (body.match(/₩\s*(\d{1,3}(?:,\d{3})+|\d{1,9})/) || body.match(/(\d{1,3}(?:,\d{3})+)\s*원/) || [])[1];
  let price = cny ? +cny : (krw ? Math.round(+krw.replace(/,/g, '') / rate * 100) / 100 : 0);
  const lines = body.split('\n').map(x => x.trim()).filter(Boolean);
  const optKeys = ['颜色分类', '颜色', '尺码', '尺寸', '规格', '款式', '型号', '색상', '사이즈', '컬러', '규격'];
  const groups = {};
  lines.forEach((ln, i) => { const key = optKeys.find(k => ln.startsWith(k)); if (!key || ln.length > 12 || groups[ln]) return;
    const vals = [];
    for (const n of lines.slice(i + 1, i + 30)) { if (optKeys.some(k => n.startsWith(k)) || /[¥￥₩]|库存|数量|가격|재고/.test(n)) break; if (n.length <= 30 && !vals.includes(n)) vals.push(n); }
    if (vals.length) groups[ln] = vals.slice(0, 40); });
  const gnames = Object.keys(groups).slice(0, 3);
  const kwDefault = /[가-힣]/.test(title) ? title.split(/\s+/).slice(0, 4).join(' ') : '';
  const orig = [...document.querySelectorAll('a[href*="1688.com/offer/"]')].map(x => x.href)[0];
  const url = onDome ? (orig ? orig.split('?')[0] : location.href) : location.origin + location.pathname;

  const p = document.createElement('div'); p.id = 'sd-panel';
  p.style.cssText = 'position:fixed;top:80px;right:16px;width:300px;z-index:2147483647;background:#fff;border:2px solid #f97316;border-radius:12px;box-shadow:0 8px 24px rgba(0,0,0,.2);font:13px/1.5 -apple-system,sans-serif;color:#111;padding:12px;max-height:80vh;overflow:auto';
  p.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center"><b>🛒 쇼핑몰 도우미</b><span id="sd-x" style="cursor:pointer">✕</span></div>
  <div style="margin:6px 0;color:#555">${SD.esc(title).slice(0, 80)}</div>
  <label>매입가 (위안)<input id="sd-cny" type="number" step="0.1" value="${price}" style="width:100%"></label>
  <div style="color:#666;font-size:12px">환율 ¥1 = ${Math.round(rate * 100) / 100}원${r && r.date ? ' (' + r.date + ')' : ' (설정값)'}</div>
  <label>쿠팡 검색어 (한국어)<input id="sd-kw" value="${SD.esc(kwDefault)}" placeholder="예: 여성 요가복 세트" style="width:100%"></label>
  <button id="sd-check" style="width:100%;margin:6px 0;padding:6px;background:#f97316;color:#fff;border:0;border-radius:6px">① 쿠팡 시세 확인</button>
  <div id="sd-res" style="font-size:12px;color:#333"></div>
  <label>판매가 (원)<input id="sd-sell" type="number" step="100" style="width:100%"></label>
  <div id="sd-verdict" style="margin:6px 0;font-weight:bold"></div>
  ${gnames.length ? gnames.map((g, gi) => `<label>${SD.esc(g)}<select class="sd-optg" id="sd-opt${gi}" style="width:100%">${groups[g].map(o => `<option>${SD.esc(o)}</option>`).join('')}</select></label>`).join('')
    : '<label>옵션 (직접 입력)<input id="sd-opt0" class="sd-optg" style="width:100%"></label>'}
  <label>수량 (로켓그로스 입고용이면 10벌 등)<input id="sd-qty" type="number" min="1" value="10" style="width:100%"></label>
  <label>요청사항<input id="sd-memo" style="width:100%"></label>
  <button id="sd-china" style="width:100%;margin-top:8px;padding:6px;background:#dc2626;color:#fff;border:0;border-radius:6px">② 차이나꾹 대행신청 (자동 입력)</button>
  <button id="sd-queue" style="width:100%;margin-top:6px;padding:6px;background:#16a34a;color:#fff;border:0;border-radius:6px">➕ 대량 신청 대기열에 담기</button>
  <button id="sd-add" style="width:100%;margin-top:6px;padding:6px;background:#2563eb;color:#fff;border:0;border-radius:6px">③ 바구니에 담기 (상세페이지 제작으로)</button>
  <div id="sd-status" style="font-size:12px;margin-top:6px;color:#2563eb"></div>
  <div style="font-size:11px;color:#888;margin-top:6px">신청서는 자동으로 채워지고, 신청·결제는 직접 누릅니다.</div>`;
  document.body.appendChild(p);
  const $ = id => p.querySelector('#' + id);
  $('sd-x').onclick = () => p.remove();
  const recalc = () => {
    const c = +$('sd-cny').value || 0, sell = +$('sd-sell').value || 0;
    if (!c) { $('sd-verdict').textContent = '매입가를 넣어 주세요.'; return; }
    const cost = SD.landed(c, rate, s);
    if (!sell) { const sug = SD.suggest(cost, s); $('sd-verdict').textContent = `총원가 ${SD.won(cost)} · 목표 마진 추천가 ${sug ? SD.won(sug) : '계산 불가'}`; return; }
    const { profit, margin } = SD.profit(sell, cost, s); const [label, color] = SD.verdict(margin, s.target_margin);
    $('sd-verdict').innerHTML = `<span style="color:${color}">${label}</span><br>1개당 약 ${SD.won(profit)} 남음 (마진 ${margin}%, 총원가 ${SD.won(cost)})`;
  };
  $('sd-cny').oninput = recalc; $('sd-sell').oninput = recalc; recalc();
  let last = null;
  const check = async (auto) => {
    const kw = $('sd-kw').value.trim();
    if (!kw) { if (!auto) alert('쿠팡 검색어를 한국어로 넣어 주세요.'); else $('sd-res').textContent = '쿠팡 검색어(한국어)를 넣고 ① 버튼을 눌러 주세요.'; return; }
    $('sd-res').textContent = auto ? '쿠팡 시세를 자동으로 확인하는 중… (뒤에서 검색 1번)' : '쿠팡 검색 탭에서 시세를 읽는 중…';
    await chrome.runtime.sendMessage({ type: 'checkCoupang', keyword: kw, auto });
  };
  $('sd-check').onclick = () => check(false);
  const item = () => {
    const c = +$('sd-cny').value || 0, sell = +$('sd-sell').value || 0, cost = SD.landed(c, rate, s), pm = SD.profit(sell, cost, s);
    return { '출처': '1688(도우미)', '상품명': title, '공급가(원)': cost, '판매가(원)': sell || '', '1개당 순이익': sell ? pm.profit : '',
             '마진율(%)': sell ? pm.margin : '', '주문 링크': url, '키워드': $('sd-kw').value.trim(),
             '대표 이미지': (document.querySelector('meta[property="og:image"]') || {}).content || '' };
  };
  const addBasket = async (auto) => {
    const r = await chrome.runtime.sendMessage({ type: 'bridge', path: '/basket', data: { item: item() } });
    $('sd-status').textContent = r && r.ok ? (r.added ? (auto ? '✅ 팔 만해서 바구니에 자동으로 담았어요 → 프로그램 [📦 대량 상세페이지 제작]' : '바구니에 담았어요.') : '이미 바구니에 있어요.')
                                         : ((r && r.error) || '바구니에 담지 못했어요.');
  };
  $('sd-add').onclick = () => addBasket(false);
  chrome.runtime.onMessage.addListener(m => {
    if (m.type !== 'coupangResult') return;
    const sm = m.summary;
    if (!sm) { $('sd-res').textContent = '쿠팡 결과를 읽지 못했어요. 검색어를 바꿔 보세요.'; return; }
    $('sd-res').innerHTML = `쿠팡 상위 ${sm.n}개(광고 제외): ${SD.won(sm.min)} ~ ${SD.won(sm.max)}, 중간 ${SD.won(sm.median)}<br>리뷰 중간값 ${sm.reviews} → 경쟁 <b>${sm.level}</b> · <b>추천 판매가 ${SD.won(sm.rec)}</b>`;
    $('sd-sell').value = sm.rec; recalc();
    const c = +$('sd-cny').value || 0;
    if (c && s.auto_add) { const pm = SD.profit(sm.rec, SD.landed(c, rate, s), s); if (pm.margin !== null && pm.margin >= s.target_margin) addBasket(true); }
  });
  if (s.auto_check && !autoOrder) check(true);
  const orderTo = async (agent) => {
    const c = +$('sd-cny').value || 0, q = Math.max(1, +$('sd-qty').value || 1);
    await chrome.runtime.sendMessage({ type: 'orderAgent', agent, order: { kind: 'imspeed-order', url, title,
      option: qopt || [...p.querySelectorAll('.sd-optg')].map(e => (e.value || '').trim()).filter(Boolean).join(' '), qty: q, price: c || '', memo: $('sd-memo').value.trim(), qid } });
  };
  $('sd-china').onclick = () => orderTo('chinaggook');
  $('sd-queue').onclick = async () => {
    const r = await chrome.runtime.sendMessage({ type: 'queueAdd', data: { page: location.href.split('#')[0], title, qty: Math.max(1, +$('sd-qty').value || 1),
      option: [...p.querySelectorAll('.sd-optg')].map(e => (e.value || '').trim()).filter(Boolean).join(' '), price: +$('sd-cny').value || '', keyword: $('sd-kw').value.trim(),
      img: (document.querySelector('meta[property="og:image"]') || {}).content || '' } });
    $('sd-status').textContent = (r && (r.message || r.error)) || '담지 못했어요.';
  };
  if (autoOrder) {   // 오늘의 추천에서 고른 상품: 추천 구매처 신청서를 바로 열어 자동 입력 (신청·결제는 사장님이 직접)
    if (autoQty) $('sd-qty').value = autoQty;
    $('sd-status').textContent = (SD.AGENTS[autoOrder] || {}).name + ' 신청서를 여는 중… 옵션(색상·사이즈)은 신청서에서 꼭 확인하세요.';
    orderTo(autoOrder);
  }
})();
