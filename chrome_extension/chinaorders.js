// Explicit opt-in extraction of non-personal order status information from the ChinaGGook leaving list.
(() => {
  if (location.hostname !== 'chinaggook.domeggook.com' || !location.pathname.startsWith('/home/leaving/list.php')) return;
  if (document.getElementById('shop-order-sync')) return;
  const names=['견적대기','견적제출보류','수입대행불가','신청취소','수입대행결제대기','박스통관결제대기','결제완료','미완료신청건','입고대기','중국내배송중','입고완료(견적대기)','물류비결제대기','물류비결제완료','출고완료'];
  const b=document.createElement('button');b.id='shop-order-sync';b.textContent='📊 현황 쇼핑몰로 보내기';
  b.style.cssText='position:fixed;right:18px;bottom:155px;z-index:2147483647;background:#0f172a;color:white;padding:12px 16px;border:0;border-radius:25px;font-weight:700;box-shadow:0 3px 13px #0004;cursor:pointer';
  document.documentElement.appendChild(b);
  b.addEventListener('click',()=>{
    const counts={};
    // Prefer nearest list item / row, to avoid guessing numbers elsewhere on the page.
    for(const el of document.querySelectorAll('li,td,div')){
      if(el.children.length>4)continue;
      const txt=(el.innerText||'').replace(/\s+/g,' ').trim();
      if(txt.length>100)continue;
      for(const name of names){
        if(txt.startsWith(name)){
          const v=txt.slice(name.length).match(/^\s*([0-9]{1,6})\s*$/);
          if(v && counts[name]===undefined)counts[name]=Number(v[1]);
        }
      }
    }
    // Only numerical application IDs + shipping state. Do not collect buyer names, addresses, phone, invoices.
    const orders=[];const used=new Set();
    for(const row of document.querySelectorAll('table tr')){
      const txt=(row.innerText||'').replace(/\s+/g,' ');
      const id=txt.match(/(?:^|\s)(\d{10,16})(?=\s|$)/);
      if(!id||used.has(id[1]))continue;
      used.add(id[1]);
      const status=names.find(name=>txt.includes(name))||'상태 확인 필요';
      orders.push({number:id[1],status});
      if(orders.length>=100)break;
    }
    b.textContent='전송 중…';
    chrome.runtime.sendMessage({type:'chinaOrderSnapshot',data:{url:location.href,counts,orders}},res=>{
      b.textContent='📊 현황 쇼핑몰로 보내기';
      alert((res&&res.message)||'연동 확인에 실패했어요.');
      if(res&&res.ok)window.open('http://127.0.0.1:8600/hub/china','_blank');
    });
  });
})();
