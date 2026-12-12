const LABELS = { fee_pct: '마켓 총 수수료율 (%)', target_margin: '목표 마진율 (%)', intl_krw: '국제배송비 (원, 1개당)',
  agent_krw: '구매대행 수수료 (원, 1개당)', cn_ship_cny: '중국 내 배송비 (위안, 1개당)', duty_pct: '관부가세 (%)',
  extra_krw: '포장·반품 예비비 (원)', rate_add_pct: '환전 수수료 (환율에 더할 %)', manual_rate: '수동 환율 (¥1 = 원)',
  chinaggook_url: '차이나꾹 대행신청 주소', imspeed_url: '아이엠스피드 신청서 주소', auto_check: '1688 상품을 열면 쿠팡 시세 자동 확인 (1=켜기, 0=끄기)',
  auto_add: '팔 만한 상품은 바구니에 자동 담기 (1=켜기, 0=끄기)' };
(async () => {
  const s = await SD.settings(); const f = document.getElementById('f');
  for (const k of Object.keys(LABELS)) { const l = document.createElement('label'); l.textContent = LABELS[k];
    const i = document.createElement('input'); i.id = k; i.value = typeof s[k] === 'boolean' ? (s[k] ? 1 : 0) : s[k]; if (!k.endsWith('_url')) i.type = 'number'; l.appendChild(i); f.appendChild(l); }
  document.getElementById('save').onclick = async () => {
    const out = {}; for (const k of Object.keys(LABELS)) { const v = document.getElementById(k).value; out[k] = k.endsWith('_url') ? v.trim() : (k.startsWith('auto_') ? !!(+v) : +v); }
    await chrome.storage.local.set({ settings: out }); document.getElementById('msg').textContent = '저장했어요.'; };
})();
