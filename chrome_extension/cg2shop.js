// 차이나꾹 화면 → 쇼핑몰 프로그램(127.0.0.1:8600)으로 상품 정보 보내기. 사장님이 [➕ 쇼핑몰로]를 누를 때만 동작.
// 보내는 것: 화면에 보이는 글자(상품명·가격·옵션·재고·상품코드)와 상품 사진 주소. 로그인 정보·주소·결제 정보는 보내지 않음.
(function () {
  if (location.hostname !== 'chinaggook.domeggook.com' || document.getElementById('sd-cg2shop')) return;
  function dialogEl() {
    const cands = [...document.querySelectorAll('[role=dialog], .modal, .layer, .popup, div')].filter(el => {
      const cs = getComputedStyle(el);
      if (!(cs.position === 'fixed' || cs.position === 'absolute' || el.getAttribute('role') === 'dialog')) return false;
      const r = el.getBoundingClientRect();
      if (r.width < 250 || r.height < 250 || cs.display === 'none' || cs.visibility === 'hidden') return false;
      const t = el.innerText || '';
      return /상품\s*코드/.test(t) && /元/.test(t);
    });
    cands.sort((a, b) => (a.innerText || '').length - (b.innerText || '').length);
    return cands[0] || null;
  }
  function images(root) {
    const out = [];
    root.querySelectorAll('img').forEach(im => {
      const u = im.currentSrc || im.src || '';
      if (/^https?:/.test(u) && (im.naturalWidth || im.width) >= 200 && !out.includes(u)) out.push(u);
    });
    return out.slice(0, 20);
  }
  // 📸 자동 캡처(쇼핑몰 화면의 버튼)가 연 창: 화면 글자·사진 주소를 확장에 돌려줌 (사장님이 누른 [자동 캡처]에서만)
  chrome.runtime.onMessage.addListener((m, sender, reply) => {
    if (!m || m.type !== 'sdGetPage') return;
    const mine = [...document.querySelectorAll('[id^="sd-"]')];          // 확장이 붙인 버튼 글자는 빼고 읽기
    const keep = mine.map(el => el.style.display); mine.forEach(el => { el.style.display = 'none'; });
    const root = dialogEl() || document.body;
    const text = (root.innerText || '').slice(0, 120000);
    mine.forEach((el, i) => { el.style.display = keep[i]; });
    reply({ url: location.href, text: text, images: images(document.body) });
  });
  const b = document.createElement('button');
  b.id = 'sd-cg2shop';
  b.textContent = '➕ 쇼핑몰로';
  b.title = '보이는 상품 정보를 내 쇼핑몰 프로그램에 저장 (상품 정보 창을 열고 누르면 옵션·위안 가격까지)';
  b.style.cssText = 'position:fixed;right:18px;bottom:90px;z-index:2147483647;background:#e11d48;color:#fff;border:0;border-radius:28px;padding:13px 20px;font-size:16px;font-weight:800;box-shadow:0 4px 14px rgba(0,0,0,.3);cursor:pointer';
  document.documentElement.appendChild(b);
  b.addEventListener('click', () => {
    const root = dialogEl() || document.body;
    const data = { text: (root.innerText || '').slice(0, 200000), images: images(root), url: location.href };
    b.textContent = '보내는 중…';
    chrome.runtime.sendMessage({ type: 'shopImport', data }, res => {
      b.textContent = '➕ 쇼핑몰로';
      if (!res) { alertBox('확장 프로그램 응답이 없어요. 확장을 새로고침해 주세요.', false); return; }
      alertBox(res.message || (res.ok ? '저장했어요' : '실패'), res.ok, res.open);
    });
  });
  // Captures only a product detail page, on an explicit click. Does not capture payment/order pages.
  if (/\/(home|mob)\/product\/view\.php/.test(location.pathname)) {
    const cap = document.createElement('button');
    cap.id='sd-cg-capture';
    cap.textContent='📸 캡처해서 가져오기';
    cap.title='지금 보이는 상품 화면을 캡처하고 읽을 수 있는 텍스트·이미지를 함께 쇼핑몰에 저장';
    cap.style.cssText='position:fixed;right:18px;bottom:145px;z-index:2147483647;background:#2563eb;color:white;border:0;border-radius:24px;padding:12px 15px;font-size:15px;font-weight:750;box-shadow:0 4px 13px #0004;cursor:pointer';
    document.documentElement.appendChild(cap);
    cap.addEventListener('click',()=>{
      const root=dialogEl()||document.querySelector('main, .product-detail, #productDetail')||document.body;
      const text=(root.innerText||'').slice(0,120000);
      const imgs=images(root);
      cap.style.visibility='hidden'; b.style.visibility='hidden';
      const previous=document.getElementById('sd-cg2shop-msg'); if(previous) previous.style.visibility='hidden';
      chrome.runtime.sendMessage({type:'cgCapture'},res=>{
        cap.style.visibility='visible'; b.style.visibility='visible';
        if(previous) previous.style.visibility='visible';
        if(!res||!res.ok||!res.png){alertBox(res?.message||'화면 캡처에 실패했어요.',false);return;}
        cap.textContent='저장 중…';
        chrome.runtime.sendMessage({type:'shopCaptureImport',data:{url:location.href,text,images:imgs,screenshot:res.png}},r=>{
          cap.textContent='📸 캡처해서 가져오기';
          if(!r){alertBox('쇼핑몰 프로그램 응답이 없습니다.',false);return;}
          alertBox(r.message||(r.ok?'캡처 저장 완료':'실패'),r.ok,r.open);
          if(r.capture_url){
            const box=document.getElementById('sd-cg2shop-msg');
            const a=document.createElement('a'); a.href=r.capture_url;a.target='_blank';a.textContent=' 📷 저장된 캡처 확인';a.style.cssText='display:block;color:#1d4ed8;font-weight:bold;margin-top:6px';box.appendChild(a);
          }
        });
      });
    });
  }
  // 드래그 영역을 선택하면 해당 부분만 스크린샷으로 잘라 쇼핑몰에 전송.
  // 페이지 DOM 캡처가 아닌 브라우저 visible-tab 캡처이므로 iframe/캔버스 등도 보이는 범위에서 포함.
  if (/\/(home|mob)\/product\/view\.php/.test(location.pathname)) {
    const dragButton = document.createElement('button');
    dragButton.id = 'sd-cg-drag-capture';
    dragButton.textContent = '▧ 영역 드래그 가져오기';
    dragButton.title = '클릭 후 상품 사진/정보 영역을 드래그하면 쇼핑몰에 자동 저장';
    dragButton.style.cssText = 'position:fixed;right:18px;bottom:198px;z-index:2147483647;background:#0f766e;color:white;border:0;border-radius:24px;padding:12px 15px;font-size:15px;font-weight:750;box-shadow:0 4px 13px #0004;cursor:pointer';
    document.documentElement.appendChild(dragButton);
    dragButton.addEventListener('click', () => {
      if (document.getElementById('sd-cg-drag-overlay')) return;
      const overlay = document.createElement('div');
      overlay.id = 'sd-cg-drag-overlay';
      overlay.style.cssText = 'position:fixed;inset:0;background:rgba(2,6,23,.20);cursor:crosshair;z-index:2147483646;touch-action:none';
      const rectBox = document.createElement('div');
      rectBox.style.cssText = 'position:absolute;border:3px solid #0d9488;background:#14b8a633;box-sizing:border-box;pointer-events:none;display:none';
      overlay.appendChild(rectBox);
      const msg = document.createElement('div');
      msg.textContent = '상품정보 영역을 드래그하세요 · ESC 취소';
      msg.style.cssText = 'position:absolute;left:20px;top:16px;background:#fff;padding:11px 15px;border-radius:10px;color:#111;font:600 15px sans-serif;box-shadow:0 2px 10px #0003;pointer-events:none';
      overlay.appendChild(msg);
      document.documentElement.appendChild(overlay);
      let start=null;
      const cancel=()=>{overlay.remove();document.removeEventListener('keydown',esc,true);dragButton.disabled=false;dragButton.textContent='▧ 영역 드래그 가져오기';};
      const esc=e=>{if(e.key==='Escape'){e.preventDefault();cancel();}};
      document.addEventListener('keydown',esc,true);
      overlay.addEventListener('pointerdown', e => {
        if (e.button!==0) return;
        start={x:e.clientX,y:e.clientY}; overlay.setPointerCapture(e.pointerId); rectBox.style.display='block';
      });
      overlay.addEventListener('pointermove', e => {
        if (!start) return;
        const x=Math.min(start.x,e.clientX),y=Math.min(start.y,e.clientY);
        Object.assign(rectBox.style,{left:x+'px',top:y+'px',width:Math.abs(e.clientX-start.x)+'px',height:Math.abs(e.clientY-start.y)+'px'});
      });
      overlay.addEventListener('pointerup', async e => {
        if (!start) return;
        const x=Math.min(start.x,e.clientX), y=Math.min(start.y,e.clientY);
        const w=Math.abs(e.clientX-start.x), h=Math.abs(e.clientY-start.y);
        start=null;
        if (w<40||h<40){msg.textContent='40px 이상 넓게 드래그해 주세요';return;}
        const selection={x,y,w,h,dpr:window.devicePixelRatio||1};
        dragButton.disabled=true;dragButton.textContent='캡처 중…';
        // 오버레이가 캡처에 섞이지 않도록 렌더 프레임 두 번을 기다림.
        overlay.style.display='none';
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        chrome.runtime.sendMessage({type:'cgCapture'}, async res => {
          if(!res?.ok||!res.png){cancel();alertBox(res?.message||'캡처 실패',false);return;}
          try {
            const pic=new Image();pic.src=res.png;await pic.decode();
            // screenshot 크기가 css viewport와 다를 때도 크롭 좌표 보정
            const sx=pic.naturalWidth/window.innerWidth,sy=pic.naturalHeight/window.innerHeight;
            const canvas=document.createElement('canvas');
            canvas.width=Math.max(1,Math.round(w*sx));canvas.height=Math.max(1,Math.round(h*sy));
            canvas.getContext('2d').drawImage(pic,x*sx,y*sy,w*sx,h*sy,0,0,canvas.width,canvas.height);
            const root=dialogEl()||document.querySelector('main, .product-detail, #productDetail')||document.body;
            const payload={url:location.href,text:(root.innerText||'').slice(0,120000),images:images(root),screenshot:canvas.toDataURL('image/png'),capture_mode:'drag',selection};
            dragButton.textContent='저장 중…';
            chrome.runtime.sendMessage({type:'shopCaptureImport',data:payload}, response => {
              cancel();alertBox(response?.message||(response?.ok?'영역 캡처 저장 완료':'쇼핑몰 저장 실패'),!!response?.ok,response?.open);
            });
          } catch(err) {cancel();alertBox('영역 처리 실패: '+String(err),false);}
        });
      });
    });
  }
  function alertBox(msg, ok, open) {
    let d = document.getElementById('sd-cg2shop-msg');
    if (!d) { d = document.createElement('div'); d.id = 'sd-cg2shop-msg'; document.documentElement.appendChild(d); }
    d.style.cssText = 'position:fixed;right:18px;bottom:150px;z-index:2147483647;max-width:360px;background:' + (ok ? '#ecfdf5' : '#fef2f2') + ';border:2px solid ' + (ok ? '#16a34a' : '#dc2626') + ';color:#111;border-radius:12px;padding:12px 14px;font-size:14px;line-height:1.5;box-shadow:0 4px 14px rgba(0,0,0,.2)';
    d.textContent = (ok ? '✅ ' : '⛔ ') + msg;
    if (open) { const a = document.createElement('a'); a.href = open; a.target = '_blank'; a.textContent = ' → 쇼핑몰에서 열기'; a.style.cssText = 'font-weight:800;color:#e11d48;display:block;margin-top:6px'; d.appendChild(a); }
    setTimeout(() => { if (d) d.remove(); }, 12000);
  }
})();
