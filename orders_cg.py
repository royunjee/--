"""차이나꾹 발주 장부. 차이나꾹은 공개 API가 없어서: 신청서는 크롬 확장이 '칸만' 채우고(제출·결제 안 함),
주문·결제 상태는 사장님이 차이나꾹 화면에서 본 대로 바꿔 적는다 (마지막 확인 시각 기록). 같은 상품·옵션 중복 발주를 막는다."""
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

STATES = ['신청서 작성', '견적 확인', '결제 완료', '중국 출고', '한국 도착', '로켓그로스 발송', '완료', '취소']
OPEN = STATES[:6]
TRACK = ('중국 송장', 'HBL', '국내 송장', '통관 상태', '통관 확인')   # 배송·통관 기록 칸 (통관 상태는 UNI-PASS 조회로도 채움)


def now():
    return datetime.now().strftime('%Y-%m-%d %H:%M')


def load(path):
    p = Path(path)
    try:
        d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else []
        return d if isinstance(d, list) else []
    except (ValueError, OSError):
        return []


def save(path, rows):
    Path(path).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')


def key(url, option, qty):
    return hashlib.md5(f"{(url or '').split('#')[0]}|{option or ''}|{int(qty)}".encode('utf-8')).hexdigest()[:10]


def duplicate(rows, url, option='', days=14):
    """같은 상품(+옵션)이 최근 days일 안에 진행 중이면 그 주문을 돌려줌."""
    base = (url or '').split('#')[0]
    lim = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
    for r in rows:
        if r['상품 주소'] == base and (r.get('옵션') or '') == (option or '') and r['상태'] in OPEN and r['만든 시각'][:10] >= lim:
            return r
    return None


def estimate(cny, qty, s):
    """견적(추정): 상품가×수량 + 중국 배송 + 대행 수수료 + 국제배송 + 관부가세. 실제 견적은 차이나꾹 견적서로 확인."""
    import chinaggook as cg
    rate = float(s['cg_rate'])
    goods = cny * rate * qty
    fee = goods * float(s['cg_fee_pct']) / 100
    cn = float(s['cn_ship_cny']) * rate * qty
    intl = float(s['intl_krw']) * qty
    duty, vat = cg.duty_parts(cny, 'chinaggook', s)
    total = goods + fee + cn + intl + (duty + vat) * qty + float(s['agent_krw'])
    return {'상품가': round(goods), '대행 수수료': round(fee), '중국 내 배송': round(cn), '국제배송': round(intl),
            '관세+수입부가세': round((duty + vat) * qty), '예상 총비용': round(total), '개당 원가': round(total / max(qty, 1)),
            '근거': f"환율 {rate} · 수수료 {s['cg_fee_pct']}% · 관세 {s.get('tariff_pct')}% (설정 가정값)"}


def add(path, item, s, force=False):
    """item: {'상품명','상품 주소','1688 원본','옵션','수량','단가(위안)','작업ID'}. 중복이면 ValueError (force=True면 그래도 추가)."""
    rows = load(path)
    dup = duplicate(rows, item['상품 주소'], item.get('옵션', ''))
    if dup and not force:
        raise ValueError(f"이미 진행 중인 발주가 있어요 ({dup['만든 시각']} · {dup['상태']}). 정말 또 주문하려면 '중복이어도 추가'를 체크하세요.")
    qty = int(item.get('수량') or 1)
    est = estimate(float(item.get('단가(위안)') or 0), qty, s)
    r = {'발주ID': 'O' + key(item['상품 주소'], item.get('옵션'), qty) + datetime.now().strftime('%m%d%H%M'), '만든 시각': now(),
         '상품명': item.get('상품명', ''), '상품 주소': item['상품 주소'].split('#')[0], '1688 원본': item.get('1688 원본', ''),
         '옵션': item.get('옵션', ''), '수량': qty, '단가(위안)': item.get('단가(위안)'), '예상 총비용': est['예상 총비용'],
         '개당 원가': est['개당 원가'], '견적 근거': est['근거'], '실제 견적(원)': None, '상태': '신청서 작성',
         '마지막 확인': now(), '확인 방법': '신청서 자동 입력 (제출은 사장님)', '작업ID': item.get('작업ID', ''), '메모': ''}
    rows.append(r)
    save(path, rows)
    return r


def update(path, order_id, **changes):
    rows = load(path)
    for r in rows:
        if r['발주ID'] == order_id:
            if 'state' in changes and changes['state'] in STATES:
                r['상태'] = changes.pop('state')
            r.update({k: v for k, v in changes.items() if k in ('실제 견적(원)', '메모', '수량') + TRACK})
            r['마지막 확인'] = now()
            r['확인 방법'] = changes.get('how') or '사장님 입력 (차이나꾹 화면 확인)'
    save(path, rows)


def summary(rows):
    return {s: sum(1 for r in rows if r['상태'] == s) for s in STATES}
