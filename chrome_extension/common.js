// 쇼핑몰 도우미 공통 함수 (계산 규칙은 파이썬 프로그램 sourcing.py와 같음)
const SD = {
  DEFAULTS: { cn_ship_cny: 0, agent_krw: 0, intl_krw: 4000, duty_pct: 0, extra_krw: 500, fee_pct: 12, target_margin: 20,
              rate_add_pct: 0, manual_rate: 195, imspeed_url: 'https://imspeed.kr/', chinaggook_url: 'https://chinaggook.domeggook.com/home/leaving/write.php',
              auto_check: false, auto_add: true },
  AGENTS: { chinaggook: { name: '차이나꾹', host: 'chinaggook.domeggook.com', key: 'chinaggook_url' },
            imspeed: { name: '아이엠스피드', host: 'imspeed.kr', key: 'imspeed_url' } },
  async settings() { const s = await chrome.storage.local.get('settings'); return Object.assign({}, SD.DEFAULTS, s.settings || {}); },
  landed(priceCny, rate, s) {
    const eff = rate * (1 + s.rate_add_pct / 100);
    const goods = priceCny * eff, cn = s.cn_ship_cny * eff, duty = (goods + cn) * s.duty_pct / 100;
    return Math.round(goods + cn + s.agent_krw + s.intl_krw + duty + s.extra_krw);
  },
  suggest(cost, s) { const d = 1 - s.fee_pct / 100 - s.target_margin / 100; return d > 0 ? Math.ceil(cost / d / 100) * 100 : null; },
  profit(price, cost, s) { const p = price - cost - price * s.fee_pct / 100; return { profit: Math.round(p), margin: price ? Math.round(p / price * 1000) / 10 : null }; },
  verdict(m, t) { if (m === null || m <= 0) return ['❌ 손해', '#dc2626']; if (m < t) return ['⚠️ 마진 낮음', '#d97706']; return ['✅ 팔 만해요', '#16a34a']; },
  won(n) { return (n || 0).toLocaleString('ko-KR') + '원'; },
  esc(t) { const d = document.createElement('div'); d.textContent = String(t == null ? '' : t); return d.innerHTML; },
  // 쿠팡 검색 결과 카드 읽기 (사용자가 연 화면에 보이는 내용만)
  readCoupang() {
    const out = [], seen = {};
    document.querySelectorAll('a[href*="/vp/products/"]').forEach(a => {
      const m = a.href.match(/\/vp\/products\/(\d+)/); if (!m || seen[m[1]]) return;
      let el = a, t = '';
      for (let i = 0; i < 8 && el; i++) { t = el.innerText || ''; if (/\d원/.test(t) && t.length > 6) break; el = el.parentElement; }
      if (!el || !/\d원/.test(t)) return; seen[m[1]] = 1;
      const clean = t.replace(/\([^()]*당[^()]*\)/g, ' ');
      const prices = [...clean.matchAll(/(\d{1,3}(?:,\d{3})+|\d{3,8})\s*원/g)].map(x => +x[1].replace(/,/g, '')).filter(v => v >= 100);
      if (!prices.length) return;
      const rv = [...t.matchAll(/\((\d{1,3}(?:,\d{3})*)\)/g)].map(x => +x[1].replace(/,/g, ''));
      const alts = [...el.querySelectorAll('img')].map(i => i.alt || '').join(' ');
      const all = t + ' ' + alts;
      const lines = t.split('\n').map(x => x.trim()).filter(x => x.length >= 6 && !/\d원|^\(|리뷰|로켓|도착|무료배송|광고/.test(x));
      const img0 = el.querySelector('img');
      const title = ((img0 && img0.alt && img0.alt.length >= 6) ? img0.alt : (lines.sort((a, b) => b.length - a.length)[0] || '')).slice(0, 120);
      out.push({ id: m[1], title, price: Math.min(...prices), reviews: rv.length ? rv[rv.length - 1] : 0, rocket: /로켓/.test(all), ad: /(^|\s)(광고|AD)(\s|$)/.test(all) });
    });
    return out;
  },
  // 차이나꾹 1688상품관 검색 결과 화면: 상품 링크마다 가까운 카드에서 이름·가격만 읽기
  readSupplyList() {
    const out = [], seen = {}, PRICE = /[¥￥]\s*\d|\d[\d,]*\s*원/;
    document.querySelectorAll('a[href]').forEach(a => {
      let u; try { u = new URL(a.getAttribute('href'), location.href); } catch (e) { return; }
      if (!/^https?:$/.test(u.protocol) || !(u.host === location.host || /(^|\.)1688\.com$/.test(u.host))) return;
      if (u.pathname === location.pathname && u.search === location.search) return;
      const key = u.origin + u.pathname + u.search; if (seen[key]) return;
      let el = a, t = '';
      for (let i = 0; i < 6 && el; i++) { t = el.innerText || ''; if (PRICE.test(t)) break; el = el.parentElement; }
      if (!el || !PRICE.test(t) || t.length > 600) return;
      const inner = new Set([...el.querySelectorAll('a[href]')].map(x => { try { const v = new URL(x.getAttribute('href'), location.href); return v.host === location.host ? v.pathname + v.search : ''; } catch (e) { return ''; } }).filter(Boolean));
      if (inner.size > 2) return;   // 상품 1개 카드가 아니라 목록 전체·메뉴 영역
      const img = el.querySelector('img');
      const lines = t.split('\n').map(x => x.trim()).filter(x => x && !PRICE.test(x) && !/^[\d,.\s%]+$/.test(x));
      const title = ((a.getAttribute('title') || '').trim() || (img && (img.alt || '').trim()) || lines.sort((x, y) => y.length - x.length)[0] || '').slice(0, 120);
      if (title.length < 4) return;
      const cny = (t.match(/[¥￥]\s*(\d{1,6}(?:\.\d{1,2})?)/) || [])[1];
      const krws = [...t.replace(/\([^()]*당[^()]*\)/g, ' ').matchAll(/(\d{1,3}(?:,\d{3})+|\d{3,8})\s*원/g)].map(x => +x[1].replace(/,/g, '')).filter(v => v >= 100);
      if (!cny && !krws.length) return;
      const orig = [...el.querySelectorAll('a[href*="1688.com/offer/"]')].map(x => x.href.split('?')[0])[0] || (/1688\.com$/.test(u.host) ? key.split('?')[0] : '');
      seen[key] = 1;
      const mq = t.match(/MOQ\s*[:：]?\s*(\d+)/i) || t.match(/최소\s*(?:주문|구매)?\s*(?:수량)?\s*[:：]?\s*(\d+)/) || t.match(/(\d+)\s*(?:개|件|pcs)\s*(?:이상|起批|起)/i) || t.match(/≥\s*(\d+)/);
      out.push({ title, cny: cny ? +cny : null, krw: krws.length ? Math.min(...krws.filter(v => !mq || v !== +mq[1])) : null, url: key, orig,
                 img: img ? (img.currentSrc || img.src || '') : '', moq: mq ? +mq[1] : null });
    });
    return out;
  },
  // 차이나꾹 상품 상세 화면: 화면에 보이는 것만 (상품명·가격·옵션·이미지·배송 조건·MOQ). 못 찾은 값은 비움.
  readDetail() {
    const body = document.body.innerText || '';
    const og = (document.querySelector('meta[property="og:title"]') || {}).content || '';
    const h1 = (document.querySelector('h1') || {}).innerText || '';
    const title = (og || h1 || document.title).replace(/\s*[-_|]\s*(阿里巴巴|1688).*$/, '').trim();
    const cny = (body.match(/[¥￥]\s*(\d{1,6}(?:\.\d{1,2})?)/) || [])[1];
    const krw = (body.match(/(\d{1,3}(?:,\d{3})+)\s*원/) || [])[1];
    const lines = body.split('\n').map(x => x.trim()).filter(Boolean);
    const optKeys = ['颜色分类', '颜色', '尺码', '尺寸', '规格', '款式', '型号', '색상', '사이즈', '컬러', '규격', '옵션'];
    const options = {};
    lines.forEach((ln, i) => { const key = optKeys.find(k => ln.startsWith(k)); if (!key || ln.length > 12 || options[ln]) return;
      const vals = [];
      for (const n of lines.slice(i + 1, i + 40)) { if (optKeys.some(k => n.startsWith(k)) || /[¥￥₩]|库存|数量|가격|재고|배송|수량/.test(n)) break; if (n.length <= 30 && !vals.includes(n)) vals.push(n); }
      if (vals.length) options[ln] = vals.slice(0, 40); });
    const ship = lines.filter(l => /배송|발송|택배|운송|运费|发货|출고/.test(l) && l.length <= 80).slice(0, 6);
    const mq = body.match(/MOQ\s*[:：]?\s*(\d+)/i) || body.match(/최소\s*(?:주문|구매)?\s*(?:수량)?\s*[:：]?\s*(\d+)/) || body.match(/(\d+)\s*(?:개|件|pcs)\s*(?:이상|起批|起)/i);
    const imgs = [];
    const ogi = (document.querySelector('meta[property="og:image"]') || {}).content; if (ogi) imgs.push(ogi);
    document.querySelectorAll('img').forEach(i => { const u = i.currentSrc || i.src || ''; const w = i.naturalWidth || i.width || 0;
      if (/^https?:/.test(u) && (w >= 300 || /alicdn|cbu0|img/.test(u)) && !/logo|icon|sprite|banner/i.test(u) && !imgs.includes(u)) imgs.push(u); });
    const orig = [...document.querySelectorAll('a[href*="1688.com/offer/"]')].map(x => x.href.split('?')[0])[0] || '';
    return { title, cny: cny ? +cny : null, krw: krw ? +krw.replace(/,/g, '') : null, options, shipping: ship, moq: mq ? +mq[1] : null,
             images: imgs.slice(0, 20), orig };
  },
  summarize(cards) {
    const org = (cards.filter(c => !c.ad).slice(0, 20)); const use = org.length ? org : cards.slice(0, 20);
    if (!use.length) return null;
    const med = xs => { const s = [...xs].sort((a, b) => a - b), n = s.length; return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2; };
    const p = use.map(c => c.price), r = use.map(c => c.reviews), mp = med(p), mr = med(r);
    const top = cards.slice(0, Math.max(use.length, 20));
    return { n: use.length, min: Math.min(...p), max: Math.max(...p), median: Math.round(mp), reviews: Math.round(mr),
             adShare: top.length ? Math.round(top.filter(c => c.ad).length / top.length * 100) : null,
             rocketShare: Math.round(use.filter(c => c.rocket).length / use.length * 100),
             level: mr < 50 ? '낮음' : (mr < 500 ? '중간' : '높음'), rec: Math.floor(mp / 100) * 100 - 100 };
  }
};
