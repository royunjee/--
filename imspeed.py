"""1688 상품 → 아이엠스피드(imspeed.kr) 구매대행 신청서 자동 입력 보조.
프로그램은 신청서를 '제출'하지 않는다. 사용자가 연 신청서 화면에서 [아이엠스피드 채우기] 버튼을 누르면
칸 이름(라벨)을 보고 상품URL·상품명·옵션·수량·단가·요청사항만 채우고, 확인·신청·결제는 사용자가 한다."""
import json

DEFAULT_URL = 'https://imspeed.kr/'

_FILL_JS = r"""(async()=>{let raw='';
try{raw=await navigator.clipboard.readText();}catch(e){}
if(!raw||raw.indexOf('imspeed-order')<0){raw=prompt('쇼핑몰 프로그램에서 복사한 [주문 정보]를 붙여 넣으세요 (Command+V)')||'';}
let o;try{o=JSON.parse(raw);}catch(e){alert('주문 정보가 아니에요. 프로그램에서 [주문 정보]를 다시 복사해 주세요.');return;}
if(o.kind!=='imspeed-order'){alert('주문 정보가 아니에요.');return;}
const lab=e=>{let l='';if(e.id){const lb=document.querySelector('label[for="'+e.id+'"]');if(lb)l=lb.innerText;}
if(!l&&e.closest('label'))l=e.closest('label').innerText;
if(!l){const c=e.closest('td,dd,li,div');const p=c&&c.previousElementSibling;l=p?p.innerText:'';}
if(!l){const tr=e.closest('tr');const th=tr&&tr.querySelector('th');l=th?th.innerText:'';}
return ((l||'')+' '+(e.name||'')+' '+(e.placeholder||'')).toLowerCase();};
const bad=/수취|받는|배송지|우편|주소지|통관|연락|전화|휴대|이메일|email|phone|tel|zip|addr|pccc|비밀|password/;
const rules=[['url',/(상품|구매|쇼핑몰)?\s*(url|링크|link)|상품\s*주소|goods_?url|item_?url/],['title',/상품명|품명|제품명|goods_?name|item_?name/],
['option',/옵션|색상|사이즈|규격|option|color|size/],['qty',/수량|개수|qty|quantity|\bea\b/],
['price',/단가|가격|금액|price|위안|cny/],['memo',/요청|메모|비고|memo|request|comment/]];
const els=[...document.querySelectorAll('input,textarea,select')].filter(e=>!['hidden','password','checkbox','radio','submit','button','file'].includes(e.type)&&!e.disabled&&!e.readOnly);
const done={};const filled=[];
const setv=(e,v)=>{const proto=e.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:(e.tagName==='SELECT'?HTMLSelectElement.prototype:HTMLInputElement.prototype);
const d=Object.getOwnPropertyDescriptor(proto,'value');d&&d.set?d.set.call(e,v):(e.value=v);
e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));
e.style.outline='3px solid #22c55e';};
for(const e of els){const L=lab(e);if(bad.test(L))continue;
for(const [k,re] of rules){if(done[k]||o[k]===undefined||o[k]===''||o[k]===null)continue;if(!re.test(L))continue;
if(e.value&&String(e.value).trim()!=='')continue;
if(e.tagName==='SELECT'){const opt=[...e.options].find(x=>x.text.indexOf(String(o[k]))>=0);if(!opt)continue;setv(e,opt.value);}
else setv(e,String(o[k]));done[k]=1;filled.push(k);break;}}
const names={url:'상품URL',title:'상품명',option:'옵션',qty:'수량',price:'단가',memo:'요청사항'};
const miss=Object.keys(names).filter(k=>o[k]!==undefined&&o[k]!==''&&!done[k]).map(k=>names[k]);
alert('초록 테두리 칸 '+filled.length+'개를 채웠어요.'+(miss.length?'\n못 찾은 칸: '+miss.join(', ')+' → 직접 넣어 주세요.':'')+'\n내용을 확인한 뒤 신청은 직접 눌러 주세요.');})();"""

FILL_BOOKMARKLET = 'javascript:' + ''.join(line.strip() for line in _FILL_JS.splitlines())


def build_order(url, title, option, qty, price_cny, memo=''):
    """아이엠스피드 채우기 버튼이 읽는 주문 정보(JSON 한 줄)."""
    if not (url or '').strip():
        raise ValueError('1688 상품 주소가 없어요. 1688 상품 상세 화면에서 [상품 가져오기]를 눌러 주세요.')
    if int(qty) < 1:
        raise ValueError('수량은 1 이상이어야 해요.')
    data = {'kind': 'imspeed-order', 'url': url.strip(), 'title': (title or '').strip(), 'option': (option or '').strip(),
            'qty': int(qty), 'price': round(float(price_cny), 2) if price_cny else '', 'memo': (memo or '').strip()}
    return json.dumps(data, ensure_ascii=False)
