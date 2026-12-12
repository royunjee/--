"""쿠팡 AI 고객센터. 쿠팡 WING Open API로 '상품 문의'와 '고객센터 문의'를 조회하고, 확인된 정보로 답변을 만든다.
자동 발송 원칙 (하나라도 어기면 사장님 확인으로 넘김):
  · 자동응답 ON + 실제 실행 모드 + 상품 문의(상품별 고객문의)만 — 고객센터 문의는 초안만 만들고 WING에서 직접 답변
  · 안전한 유형만: 사이즈·색상 / 특징·사용법 / 재고 / 교환·반품 절차 / 일반 주문 안내
  · 환불 분쟁·보상·파손·불량·확인 안 된 배송 일정·개인정보·욕설 등은 자동 발송 금지
  · 답변 근거(수집한 상품 정보)가 없으면 자동 발송 금지 — 지어내지 않음
  · 같은 문의에는 한 번만 (기록으로 중복 방지), 연속 실패 2번이면 자동응답을 스스로 끔
쿠팡 답변은 2~1,000자, 등록 후 수정 불가. 고객센터 문의는 24시간 지나면 쿠팡이 자동 종료한다."""
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import coupang_api as cp

ONLINE_PATH = '/v2/providers/openapi/apis/api/v5/vendors/{vendor}/onlineInquiries'
ONLINE_REPLY = '/v2/providers/openapi/apis/api/v5/vendors/{vendor}/onlineInquiries/{iid}/replies'
CALL_PATH = '/v2/providers/openapi/apis/api/v5/vendors/{vendor}/callCenterInquiries'

TYPES = {
    '사이즈·색상': ['사이즈', '치수', '색상', '컬러', '색깔', '몇 사이즈', '키', '몸무게', '정사이즈', '작나요', '크나요', '기장'],
    '특징·사용법': ['소재', '재질', '사용법', '어떻게 사용', '세탁', '두께', '신축', '비침', '무게', '기능'],
    '재고': ['재고', '품절', '언제 입고', '구매 가능', '남았'],
    '배송 상태': ['배송', '언제 와', '언제 도착', '출고', '발송', '송장'],
    '교환·반품 절차': ['교환', '반품', '사이즈 교환', '반송'],
    '주문 일반': ['주문', '결제', '취소', '옵션 변경', '수량'],
}
BLOCK = {  # 자동 발송 금지 (사람 확인)
    '환불·분쟁': ['환불', '돈 돌려', '사기', '신고', '소비자원', '고소', '분쟁'],
    '보상 요구': ['보상', '배상', '쿠폰 주', '적립금'],
    '불량·파손': ['불량', '파손', '찢어', '구멍', '하자', '오염', '냄새', '깨져'],
    '개인정보': ['전화번호', '연락처', '주소 변경', '주소를', '계좌', '010-', '카드번호'],
    '불만·욕설': ['짜증', '화나', '최악', '씨발', '개같', '병신'],
    '안전·건강': ['알레르기', '아기', '피부 트러블', '임산부', '의료'],
}
AUTO_OK = {'사이즈·색상', '특징·사용법', '재고', '교환·반품 절차', '주문 일반'}   # 배송 상태는 확인된 송장 정보가 있을 때만
BAD_REPLY = [r'보상', r'환불(해|을) ?드리', r'약속', r'내일 (도착|배송)', r'\d+일 ?(안|내)에 ?(도착|배송)', r'010-?\d', r'100%', r'무조건', r'최고']
SAFE_RETURN = ('교환·반품은 상품을 받으신 날부터 7일 이내에 쿠팡 [마이쿠팡 → 주문목록 → 교환/반품 신청]에서 접수하실 수 있어요. '
               '단순 변심의 경우 왕복 배송비가 발생할 수 있습니다.')


def classify(text):
    t = (text or '').replace(' ', '')
    for k, words in BLOCK.items():
        if any(w.replace(' ', '') in t for w in words):
            return '⛔ ' + k, False
    for k, words in TYPES.items():
        if any(w.replace(' ', '') in t for w in words):
            return k, k in AUTO_OK
    return '기타', False


def check_reply(text):
    """보내기 전 검사: 길이 2~1,000자, 금지 표현 없음."""
    probs = []
    n = len((text or '').strip())
    if n < 2 or n > 1000:
        probs.append(f'길이 {n}자 (2~1,000자)')
    for pat in BAD_REPLY:
        if re.search(pat, text or ''):
            probs.append(f'금지 표현: {pat}')
    return probs


def template_reply(kind, facts):
    """GPT 없이 쓰는 안전한 답변. 확인된 사실이 없으면 None (= 자동 발송 안 함)."""
    f = facts or {}
    if kind == '교환·반품 절차':
        return '안녕하세요, 문의 감사합니다. ' + SAFE_RETURN
    if kind == '사이즈·색상':
        opts = f.get('옵션')
        if not opts:
            return None
        o = ' / '.join(f"{k}: {', '.join(v)}" for k, v in opts.items())
        return f'안녕하세요, 문의 감사합니다. 이 상품의 옵션은 {o} 입니다. 자세한 치수는 상세페이지의 사이즈 안내를 참고 부탁드려요.'
    if kind == '재고':
        st = f.get('판매 가능 재고')
        if st is None:
            return None
        return ('안녕하세요, 문의 감사합니다. 현재 구매 가능합니다.' if st > 0 else
                '안녕하세요, 문의 감사합니다. 현재 품절 상태이며, 재입고 일정이 확인되면 상품 페이지에 반영할게요.')
    if kind == '주문 일반':
        return ('안녕하세요, 문의 감사합니다. 주문 취소·옵션 변경은 출고 전까지 쿠팡 [마이쿠팡 → 주문목록]에서 직접 하실 수 있어요. '
                '이미 출고된 경우에는 받으신 뒤 교환·반품으로 접수 부탁드립니다.')
    return None


def safe_default(kind):
    return ('안녕하세요, 문의 주셔서 감사합니다. 정확한 확인을 위해 담당자가 내용을 살펴본 뒤 빠르게 다시 안내드리겠습니다. 조금만 기다려 주세요.')


# ------------------------------------------------------------- 쿠팡 API

def fetch_online(creds, send, days=7, answered='NOANSWER'):
    end = date.today()
    d = send('GET', ONLINE_PATH.format(vendor=creds[2]),
             {'inquiryStartAt': (end - timedelta(days=min(days, 7))).isoformat(), 'inquiryEndAt': end.isoformat(),
              'answeredType': answered, 'pageNum': 1, 'pageSize': 50}, None, creds)
    out = []
    for q in (d.get('data') or {}).get('content') or []:
        out.append({'문의ID': str(q.get('inquiryId')), '종류': '상품 문의', '내용': q.get('content', ''),
                    '상품ID': str(q.get('sellerProductId') or q.get('productId') or ''), '문의 시각': str(q.get('inquiryAt', ''))[:16]})
    return out


def fetch_callcenter(creds, send, days=7):
    end = date.today()
    d = send('GET', CALL_PATH.format(vendor=creds[2]),
             {'inquiryStartAt': (end - timedelta(days=min(days, 7))).isoformat(), 'inquiryEndAt': end.isoformat(),
              'partnerCounselingStatus': 'NO_ANSWER', 'pageNum': 1, 'pageSize': 30}, None, creds)
    out = []
    for q in (d.get('data') or {}).get('content') or []:
        out.append({'문의ID': str(q.get('inquiryId')), '종류': '고객센터 문의', '내용': q.get('content', ''),
                    '상품ID': str(q.get('sellerProductId') or ''), '주문번호': str(q.get('orderId') or ''),
                    '문의 시각': str(q.get('inquiryAt') or q.get('receiptAt') or '')[:16]})
    return out


def send_reply(creds, send, inquiry_id, content, wing_id):
    return send('POST', ONLINE_REPLY.format(vendor=creds[2], iid=inquiry_id), None,
                {'content': content, 'vendorId': creds[2], 'replyBy': wing_id}, creds)


# ------------------------------------------------------------- 기록 · 자동 처리

def load(path):
    p = Path(path)
    try:
        d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
        return d if isinstance(d, dict) else {}
    except (ValueError, OSError):
        return {}


def save(path, d):
    Path(path).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')


def ingest(path, inquiries):
    """새 문의만 장부에 추가 (같은 문의ID는 한 번만)."""
    d = load(path)
    new = 0
    for q in inquiries:
        if q['문의ID'] in d:
            continue
        kind, ok = classify(q['내용'])
        d[q['문의ID']] = dict(q, 유형=kind, 자동가능=ok, 상태='미처리', 답변='', 근거='', 기록=[], 받은시각=datetime.now().strftime('%Y-%m-%d %H:%M'))
        new += 1
    save(path, d)
    return new


def hours_left(rec, now=None):
    """처리 기한까지 남은 시간 (고객센터 문의 24시간, 상품 문의는 48시간 목표)."""
    now = now or datetime.now()
    try:
        t0 = datetime.strptime(rec.get('문의 시각') or rec['받은시각'], '%Y-%m-%dT%H:%M' if 'T' in (rec.get('문의 시각') or '') else '%Y-%m-%d %H:%M')
    except (ValueError, KeyError):
        return None
    limit = 24 if rec['종류'] == '고객센터 문의' else 48
    return round(limit - (now - t0).total_seconds() / 3600, 1)


def process(path, ctx, settings):
    """미처리 문의마다 답변 초안 → 조건이 맞으면 자동 발송. ctx: facts(상품ID)->dict|None, gpt(문의, 사실)->str|None,
    send(문의ID, 내용) (실제 발송), live(bool). 반환 요약."""
    d = load(path)
    res = {'초안': 0, '자동 발송': 0, '테스트 발송': 0, '사람 확인': 0, '실패': 0, '자동응답 꺼짐': False}
    fails = int(settings.get('cs_fail_streak', 0))
    for iid, r in d.items():
        if r['상태'] not in ('미처리', '초안'):
            continue
        facts = ctx['facts'](r.get('상품ID'))
        ans, basis = None, ''
        if r['자동가능'] or r['유형'] == '배송 상태':
            try:
                ans = ctx['gpt'](r, facts) if ctx.get('gpt') else None
                basis = 'GPT + 수집된 상품 정보' if ans else ''
            except Exception as e:  # noqa: BLE001
                r['기록'].append(f'GPT 오류: {e}')
            if not ans:
                ans = template_reply(r['유형'], facts)
                basis = '규칙 답변 + 수집된 정보' if ans else ''
        if not ans:
            ans, basis = safe_default(r['유형']), '기본 안내 (근거 부족 → 사람 확인)'
        r['답변'], r['근거'] = ans, basis
        probs = check_reply(ans)
        auto = (settings.get('cs_auto') and r['종류'] == '상품 문의' and r['자동가능'] and basis and '사람 확인' not in basis
                and not probs and (facts is not None or r['유형'] in ('교환·반품 절차', '주문 일반')))
        if not auto:
            r['상태'] = '사람 확인' if (r['유형'].startswith('⛔') or probs or '사람 확인' in basis or r['종류'] == '고객센터 문의') else '초안'
            res['사람 확인' if r['상태'] == '사람 확인' else '초안'] += 1
            if probs:
                r['기록'].append('검사: ' + ', '.join(probs))
            continue
        if not ctx.get('live'):
            r['상태'] = '테스트 발송'
            r['기록'].append(datetime.now().strftime('%m-%d %H:%M') + ' 테스트 모드 — 실제로 보내지 않음')
            res['테스트 발송'] += 1
            continue
        try:
            ctx['send'](iid, ans)
            r['상태'] = '발송 완료'
            r['발송 시각'] = datetime.now().strftime('%Y-%m-%d %H:%M')
            res['자동 발송'] += 1
            fails = 0
        except Exception as e:  # noqa: BLE001
            r['상태'] = '발송 실패'
            r['기록'].append(f'발송 실패: {e}')
            res['실패'] += 1
            fails += 1
            if fails >= 2:
                res['자동응답 꺼짐'] = True
                break
    save(path, d)
    res['연속 실패'] = fails
    return res


def manual_send(path, iid, content, ctx):
    d = load(path)
    r = d[iid]
    if r['상태'] == '발송 완료':
        raise ValueError('이미 답변한 문의예요 (쿠팡 답변은 수정할 수 없어요).')
    if r['종류'] != '상품 문의':
        raise ValueError('고객센터 문의는 WING에서 직접 답변해 주세요.')
    probs = check_reply(content)
    if probs:
        raise ValueError('보낼 수 없어요: ' + ', '.join(probs))
    if not ctx.get('live'):
        r['상태'] = '테스트 발송'
        r['기록'].append('테스트 모드 — 실제로 보내지 않음')
    else:
        ctx['send'](iid, content)
        r['상태'] = '발송 완료'
        r['발송 시각'] = datetime.now().strftime('%Y-%m-%d %H:%M')
    r['답변'] = content
    save(path, d)
    return r['상태']


def counts(d, now=None):
    pend = [r for r in d.values() if r['상태'] not in ('발송 완료', '테스트 발송', '처리 완료')]
    urgent = [r for r in pend if (hours_left(r, now) or 99) <= 6]
    return {'미처리': len(pend), '기한 임박(6시간)': len(urgent), '자동 발송': sum(1 for r in d.values() if r['상태'] == '발송 완료'),
            '사람 확인': sum(1 for r in d.values() if r['상태'] == '사람 확인')}
