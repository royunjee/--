"""🚚 아이엠스피드 엑셀 신청서 (v106).

아이엠스피드는 외부 프로그램용 주문 API가 없어요. 대신 로그인한 화면의
[구매대행 엑셀등록] · [배송대행 엑셀등록]에 .xls 파일을 올리는 대량 신청 기능이 있어요.
이 모듈은 그 양식(사이트의 SAMPLE 파일과 같은 열 순서)대로 .xls를 만들어요.
업로드 · 신청서 확인 · 결제는 사장님이 사이트에서 직접 해요 (자동 신청·자동 결제 없음).

외부 패키지 없이 BIFF8(.xls)를 직접 써요 (xlwt 없이 윈도우·맥 어디서나).
"""
import re
import struct
import time

BUY_UPLOAD = 'https://imspeed.kr/service/service_02_excel.php'
SHIP_UPLOAD = 'https://imspeed.kr/service/service_03_excel.php'
HS_TABLE = 'https://imspeed.kr/service/service_02_excel.php'   # 품목코드표 보기 · 엑셀다운은 이 화면에 있어요

# 사이트 SAMPLE 파일(set_buy_order.xls · set_ship_order.xls)의 2번째 줄 머리글 — 2026-11 확인
_COMMON_HEAD = ['그룹번호', '신청번호*', '제품번호*', '배대지국가', '받는국가', '신청인', '해외총구매비', '운송방법* 항공 (37) 해운 (38)',
                '운송업체', '운송장번호', '통관조회번호', '부가서비스[입고]', '부가서비스[출고]']
_ITEM_HEAD = ['상품명*', '품목(HS)', '품목번호*', '단가*', '수량*', '상세url', '현지트레킹번호*', '현지주문번호*', '이미지url', '색상', '사이즈', '요청사항',
              '오픈마켓 주문번호', '현지운송료', '현지세금', '제품상태', '입고메모']
_RECV_HEAD = ['수취인*', '수취인영문*', '우편번호*', '주소*', '상세주소*', '영문주소*', '영문상세주소*', '연락처*', '개인통관번호', '배송메시지']
_TAIL_HEAD = ['신청일', '출고일', '출고보류', '운송방법', '가로', '세로', '높이', '부피무게', '실무게', '적용무게', '기본배송비', '포장박스수량', '무게할증료',
              '부피할증료', '부가서비스비용[입고]', '부가서비스비용[출고]', '수수료', '추가금액', '추가금액메모', '추가할인', '추가할인메모', '배송비합계']
BUY_HEAD = _COMMON_HEAD + _ITEM_HEAD + _RECV_HEAD + _TAIL_HEAD                                     # 62열
SHIP_HEAD = (_COMMON_HEAD[:2] + ['제품번호'] + _COMMON_HEAD[3:] + ['재고번호'] + _ITEM_HEAD[:6] + ['현지트레킹번호', '현지주문번호'] + _ITEM_HEAD[8:]
             + _RECV_HEAD + _TAIL_HEAD)                                                             # 63열
NOTE_BUY = ('구매대행 신청서 엑셀대량 등록 · 쇼핑몰 프로그램이 만든 파일이에요. 업로드 후 사이트에서 신청서를 꼭 확인하세요. '
            '신청번호가 같은 줄은 한 신청서의 제품으로 들어가요.')
NOTE_SHIP = '배송대행 신청서 엑셀대량 등록 · 쇼핑몰 프로그램이 만든 파일이에요. 업로드 후 사이트에서 신청서를 꼭 확인하세요.'

# 자주 쓰는 품목번호 (아이엠스피드 품목코드표에서 확인 · 다른 품목은 사이트 품목코드표에서 찾아 직접 입력)
HS_COMMON = [
    (861, '요가복', 'Yoga Gear'), (1119, '레깅스(여)', 'ladys leggings'), (1121, '바지(여)', 'ladys trousers'), (1135, '티셔츠(여)', 'ladys T-shirt'),
    (1124, '원피스', 'One-piece'), (1130, '청바지(여)', 'Jeans'), (1092, '바지(남)', 'Mens trousers'), (1102, '티셔츠(남)', 'Mens T-shirt'),
    (1097, '청바지(남)', "Men's jeans"), (3014, '반바지', 'shorts'), (1953, '운동 조끼', 'Sports vest'), (690, '골프의류', 'Golf Jersey'),
    (929, '테니스의류', 'tennis togs'), (2352, '태양보호 의류', 'Sunscreen clothing'), (1182, '발목양말', 'ankle-length socks'), (738, '모자', 'Hat'),
    (1189, '가방', 'bag'), (860, '요가매트', 'Yoga Mat'),
]
HS_EN = {c: en for c, _, en in HS_COMMON}
SHIP_METHOD = {'항공': 37, '해운': 38}
MAX_PER_ORDER = 30   # 신청서 1장에 넣을 수 있는 제품 수 (사이트 or_max_itcnt=30)
RECV_KEYS = [('name', '수취인'), ('name_en', '수취인 영문'), ('zip', '우편번호'), ('addr', '주소'), ('addr2', '상세주소'),
             ('addr_en', '영문 주소'), ('addr2_en', '영문 상세주소'), ('tel', '연락처')]


# ───────────────────────────────── 입력 정리
def clean_recv(f):
    d = {k: str(f.get('r_' + k) or '').strip()[:120] for k, _ in RECV_KEYS}
    d['tel'] = re.sub(r'[^0-9\-+]', '', d['tel'])[:20]
    d['zip'] = re.sub(r'[^0-9]', '', d['zip'])[:6]
    d['memo'] = str(f.get('r_memo') or '').strip()[:100]
    d['method'] = '해운' if f.get('r_method') == '해운' else '항공'
    return d


def missing_recv(r):
    return [lab for k, lab in RECV_KEYS if not (r or {}).get(k)]


def is_ascii_name(s):
    return bool(s) and bool(re.fullmatch(r"[A-Za-z0-9 .,'&()/+\-_%#]+", s))


def split_option(combo):
    """옵션 조합 dict → (색상, 사이즈, 나머지)."""
    color, size, rest = '', '', []
    for k, v in (combo or {}).items():
        lk = str(k).lower()
        if not color and any(w in lk for w in ('색', '컬러', 'color', '颜色')):
            color = v
        elif not size and any(w in lk for w in ('사이즈', '크기', 'size', '尺码', '尺寸')):
            size = v
        else:
            rest.append(f'{k}: {v}')
    return color, size, ' / '.join(rest)


def order_no(now=None):
    return time.strftime('%y%m%d%H%M%S', time.localtime(now))


def build_rows(items, recv, kind='buy', now=None):
    """items: [{'en','hs','cny','qty','url','img','color','size','req','tracking','local_order','local_ship'}]
    → (header, rows, problems). 문제가 있으면 rows는 그래도 만들지만 problems에 이유를 적어요."""
    head = BUY_HEAD if kind == 'buy' else SHIP_HEAD
    no = order_no(now)
    probs = []
    if missing_recv(recv):
        probs.append('받는 사람 정보가 비었어요: ' + ', '.join(missing_recv(recv)))
    for k in ('name_en', 'addr_en', 'addr2_en'):
        if recv.get(k) and not is_ascii_name(recv[k]):
            probs.append(f'{dict(RECV_KEYS)[k]}는 영문으로 적어 주세요.')
    rows = []
    for i, it in enumerate(items, 1):
        lab = f"{i}번째 줄({it.get('label') or it.get('en') or '상품'})"
        if not it.get('qty'):
            continue
        if not is_ascii_name(it.get('en', '')):
            probs.append(f'{lab}: 영문 상품명이 필요해요 (통관용).')
        if not it.get('hs'):
            probs.append(f'{lab}: 품목번호가 필요해요.')
        if not it.get('cny'):
            probs.append(f'{lab}: 단가(위안)가 0이에요.')
        if kind == 'ship' and not it.get('tracking'):
            probs.append(f'{lab}: 배송대행은 중국 현지 운송장(트래킹) 번호가 있어야 입고 확인이 돼요.')
        v = {h: '' for h in head}
        j = len(rows)
        sheet_no = f'{no}{j // MAX_PER_ORDER + 1:02d}'
        v['신청번호*'] = sheet_no
        v['제품번호*' if kind == 'buy' else '제품번호'] = f'{sheet_no}{j % MAX_PER_ORDER + 1:02d}'
        v['운송방법* 항공 (37) 해운 (38)'] = SHIP_METHOD.get(recv.get('method'), 37)
        v['상품명*'] = it.get('en', '')
        v['품목번호*'] = int(it['hs']) if str(it.get('hs', '')).isdigit() else it.get('hs', '')
        v['단가*'] = float(it.get('cny') or 0)
        v['수량*'] = int(it.get('qty') or 0)
        v['상세url'] = it.get('url', '')
        v['현지트레킹번호*' if kind == 'buy' else '현지트레킹번호'] = it.get('tracking', '')
        v['현지주문번호*' if kind == 'buy' else '현지주문번호'] = it.get('local_order', '')
        v['이미지url'] = it.get('img', '') if str(it.get('img', '')).startswith('http') else ''
        v['색상'], v['사이즈'], v['요청사항'] = it.get('color', ''), it.get('size', ''), it.get('req', '')
        if it.get('local_ship'):
            v['현지운송료'] = float(it['local_ship'])
        for k, h in [('name', '수취인*'), ('name_en', '수취인영문*'), ('zip', '우편번호*'), ('addr', '주소*'), ('addr2', '상세주소*'),
                     ('addr_en', '영문주소*'), ('addr2_en', '영문상세주소*'), ('tel', '연락처*'), ('memo', '배송메시지')]:
            v[h] = recv.get(k, '')
        rows.append([v[h] for h in head])
    if not rows:
        probs.append('수량이 있는 상품이 없어요.')
    return head, rows, probs


# ───────────────────────────────── BIFF8 .xls 쓰기 (최소 구성)
def _rec(t, data=b''):
    return struct.pack('<HH', t, len(data)) + data


def _ustr16(s):          # XLUnicodeString (cch u16)
    return struct.pack('<HB', len(s), 1) + s.encode('utf-16-le')


def _ustr8(s):           # ShortXLUnicodeString (cch u8)
    return struct.pack('<BB', len(s), 1) + s.encode('utf-16-le')


def _globals(sheet_pos, sheet_name):
    out = _rec(0x0809, struct.pack('<HHHHII', 0x0600, 0x0005, 0x0DBB, 0x07CC, 0, 6))
    out += _rec(0x00E1, struct.pack('<H', 0x04B0))                      # INTERFACEHDR (UTF-16)
    out += _rec(0x0042, struct.pack('<H', 1200))                        # CODEPAGE
    out += _rec(0x003D, struct.pack('<HHHHHHHHH', 0, 0, 0x4000, 0x2000, 0x0038, 0, 0, 1, 600))   # WINDOW1
    font = struct.pack('<HHHHHBBBB', 200, 0, 0x7FFF, 400, 0, 0, 0, 0, 0) + _ustr8('Arial')
    for _ in range(5):
        out += _rec(0x0031, font)
    for i in range(16):                                                 # 15 style XF + 1 cell XF
        prot = 0xFFF5 if i < 15 else 0x0001
        out += _rec(0x00E0, struct.pack('<HHHBBBBIIH', 0, 0, prot, 0x20, 0, 0, 0 if i < 15 else 0xF8, 0, 0, 0x20C0))
    out += _rec(0x0293, struct.pack('<HBB', 0x8000, 0, 0xFF))           # STYLE Normal
    bs_off = len(out)
    out += _rec(0x0085, struct.pack('<IBB', sheet_pos, 0, 0) + _ustr8(sheet_name))
    out += _rec(0x000A)
    return out, bs_off


def _sheet(rows):
    ncol = max((len(r) for r in rows), default=1)
    out = _rec(0x0809, struct.pack('<HHHHII', 0x0600, 0x0010, 0x0DBB, 0x07CC, 0, 6))
    out += _rec(0x0200, struct.pack('<IIHHH', 0, len(rows), 0, ncol, 0))
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            if v is None or v == '':
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out += _rec(0x0203, struct.pack('<HHHd', r, c, 15, float(v)))
            else:
                s = str(v)[:8000]
                out += _rec(0x0204, struct.pack('<HHH', r, c, 15) + _ustr16(s))
    out += _rec(0x023E, struct.pack('<HHHHHHHI', 0x06B6, 0, 0, 64, 0, 0, 0, 0))
    out += _rec(0x000A)
    return out


def _workbook(rows, sheet_name='Sheet1'):
    g, bs = _globals(0, sheet_name)
    g, _ = _globals(len(g), sheet_name)
    return g + _sheet(rows)


def _cfb(stream, name='Workbook'):
    SEC = 512
    if len(stream) < 4096:                                              # 작은 스트림(미니 스트림) 피하기
        stream = stream + b'\0' * (4096 - len(stream))
    data = stream + b'\0' * (-len(stream) % SEC)
    n_data = len(data) // SEC
    n_fat = 1
    while (n_data + n_fat + 1) > n_fat * 128:
        n_fat += 1
    if n_fat > 109:
        raise ValueError('파일이 너무 커요')
    fat = []
    for i in range(n_data):
        fat.append(i + 1 if i < n_data - 1 else 0xFFFFFFFE)
    fat_start = n_data
    fat += [0xFFFFFFFD] * n_fat
    dir_sec = n_data + n_fat
    fat.append(0xFFFFFFFE)
    fat += [0xFFFFFFFF] * (n_fat * 128 - len(fat))
    fat_bytes = struct.pack('<%dI' % len(fat), *fat)

    def entry(nm, typ, child, start, size):
        e = nm.encode('utf-16-le') + b'\0\0'
        e = e + b'\0' * (64 - len(e))
        e += struct.pack('<HBB', len(nm) * 2 + 2 if nm else 0, typ, 1)
        e += struct.pack('<III', 0xFFFFFFFF, 0xFFFFFFFF, child)
        e += b'\0' * 16 + struct.pack('<I', 0) + b'\0' * 16
        e += struct.pack('<III', start, size, 0)
        return e
    d = entry('Root Entry', 5, 1, 0xFFFFFFFE, 0) + entry(name, 2, 0xFFFFFFFF, 0, len(stream))
    empty = b'\0' * 64 + struct.pack('<HBB', 0, 0, 0) + struct.pack('<III', 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF) + b'\0' * 48
    d += empty * 2
    difat = [fat_start + i for i in range(n_fat)] + [0xFFFFFFFF] * (109 - n_fat)
    hdr = (bytes.fromhex('D0CF11E0A1B11AE1') + b'\0' * 16 + struct.pack('<HHHHH', 0x3E, 3, 0xFFFE, 9, 6) + b'\0' * 6
           + struct.pack('<IIIIIIII', 0, n_fat, dir_sec, 0, 4096, 0xFFFFFFFE, 0, 0xFFFFFFFE) + struct.pack('<I', 0)
           + struct.pack('<109I', *difat))
    assert len(hdr) == 512, len(hdr)
    return hdr + data + fat_bytes + d


def to_xls(head, rows, note=''):
    """머리글 2번째 줄 + 데이터 (사이트 SAMPLE과 같은 모양: 1번째 줄 안내 문구)."""
    return _cfb(_workbook([['', note]] + [head] + rows))
