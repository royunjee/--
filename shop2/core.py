"""상품 정리 · 키워드 분류 · 경쟁가격 비교 · 마진 · 상품명/상세페이지 생성 — 전부 무료(자체 계산·템플릿). 유료 AI 호출 없음."""
import csv
import io
import itertools
import re
import statistics
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import profit  # noqa: E402  (기존 프로그램의 순이익 계산기 재사용)

CATEGORIES = {
    '요가복': ['요가복', '요가복세트', '요가레깅스', '요가브라탑', '요가탑', '요가팬츠', '요가'],
    '필라테스복': ['필라테스복', '필라테스', '필라테스레깅스', '필라테스세트', '필라테스탑', '필라테스양말'],
    '운동바지': ['운동바지', '트레이닝바지', '조거팬츠', '트레이닝팬츠', '스포츠바지', '러닝바지', '헬스바지', '레깅스'],
    '과일': ['과일', '사과', '배', '감귤', '귤', '한라봉', '천혜향', '샤인머스캣', '포도', '복숭아', '딸기', '참외', '수박', '망고', '키위', '단감', '곶감', '블루베리'],
    '생활용품': ['생활용품', '주방', '수납', '욕실', '청소', '정리함', '집게', '행주', '수세미', '다이소'],
}
DOMESTIC_CATS = ('과일', '생활용품')   # 국내 도매(원화 매입) 상품 — 사이즈표·색상 없이도 상세페이지 가능

# 비용 기본값 — 모두 '가정'(설정에서 고침). 실제 금액은 대행사 견적·쿠팡 정산서 기준.
COST_DEFAULTS = {
    'rate': 195.0,            # 원/위안
    'agent_pct': 5.0,         # 구매대행 수수료 %
    'intl_per_kg': 7000,      # 국제배송 원/kg
    'intl_min': 1500,         # 상품당 최소 국제배송비
    'duty_pct': 13.0,         # 관세율 % (의류 가정)
    'import_vat_pct': 10.0,   # 수입 부가세 % (원가에 포함 — 일반과세자는 환급 가능)
    'domestic_krw': 3000,     # 국내 배송/로켓그로스 물류비 (개당)
    'packing_krw': 300,       # 포장·라벨
    'fee_pct': 10.8,          # 쿠팡 판매수수료 % (카테고리마다 다름 — 확인 필요)
    'return_krw': 500,        # 반품·불량 충당 (개당)
    'ad_krw': 0,              # 광고비 (개당)
    'vat_mode': 0,            # 1 = 판매 부가세 납부액도 빼기
    'target_profit': 5000,    # 목표 순이익 (개당)
}

BANNED = ['최저가', '무료배송', '특가', '할인', '세일', '1+1', '증정', '사은품', '최고', '정품', '병행수입', '당일발송', 'best', '베스트', '인기', '추천',
          '이벤트', '파격', '한정']
GENDER = {'요가복': '여성', '필라테스복': '여성', '운동바지': ''}


# ------------------------------------------------------------------ 분류 · 옵션 · 이미지
def classify(text, keyword=''):
    """상품 키워드·이름에서 카테고리 판단. 반환 (카테고리, 맞은 단어들)."""
    t = re.sub(r'\s+', '', f'{keyword} {text}')
    best, hits = '', []
    for cat, words in CATEGORIES.items():
        h = [w for w in words if w in t]
        if len(h) > len(hits):
            best, hits = cat, h
    return best, hits


def option_groups(text):
    """'색상=블랙,그레이; 사이즈=S,M,L' → [('색상',[...]),('사이즈',[...])]"""
    out = []
    for part in (text or '').replace('\n', ';').split(';'):
        if '=' in part:
            k, v = part.split('=', 1)
            vals = list(dict.fromkeys(x.strip() for x in v.split(',') if x.strip()))
            if k.strip() and vals:
                out.append((k.strip(), vals))
    return out


def option_combos(text, limit=200):
    g = option_groups(text)
    if not g:
        return []
    return [dict(zip([x[0] for x in g], c)) for c in itertools.product(*[x[1] for x in g])][:limit]


def clean_images(lines):
    """이미지 일괄 등록: 줄/쉼표로 받은 주소 → http(s)만, 중복 제거, 최대 10장 (첫 장 = 대표)."""
    if isinstance(lines, str):
        lines = re.split(r'[\n,]+', lines)
    out = []
    for u in lines or []:
        u = str(u).strip()
        if re.match(r'^https?://[\w-]+(\.[\w-]+)*(:\d+)?(/\S*)?$', u) and u not in out:
            out.append(u)
    return out[:10]


def parse_prices(text):
    if isinstance(text, list):
        return [int(x) for x in text if str(x).isdigit() and int(x) > 0]
    return [int(x.replace(',', '')) for x in re.findall(r'\d[\d,]*', str(text or '')) if int(x.replace(',', '')) >= 100]


# ------------------------------------------------------------------ 경쟁가격 · 마진
def comp_stats(prices, mine=0):
    p = sorted(int(x) for x in prices or [] if x)
    if not p:
        return {'개수': 0}
    out = {'개수': len(p), '최저': p[0], '중간': int(statistics.median(p)), '최고': p[-1]}
    if mine:
        cheaper = sum(1 for x in p if x < mine)
        out['내 가격 순위'] = f'{cheaper + 1}/{len(p) + 1}번째로 쌈'
        out['중간가 대비'] = f"{(mine - out['중간']) / out['중간'] * 100:+.1f}%"
    return out


def landed_cost(p, s):
    """개당 원가 (원): 상품가 + 중국 내 배송 + 대행 수수료 + 국제배송 + 관세 + 수입 부가세. 각 항목을 돌려줌.
    국내 도매(cost_krw)면: 도매가 그대로 (도매처가 고객에게 바로 보내는 위탁 → 택배비는 도매가에 포함으로 봄)."""
    s = dict(COST_DEFAULTS, **(s or {}))
    if int(p.get('cost_krw') or 0) > 0:
        return {'국내 도매가': int(p['cost_krw']), '개당 원가': int(p['cost_krw'])}
    goods = (float(p.get('cost_cny') or 0) + float(p.get('cn_ship_cny') or 0)) * float(s['rate'])
    agent = goods * float(s['agent_pct']) / 100
    intl = max(float(s['intl_min']), float(p.get('weight_kg') or 0) * float(s['intl_per_kg']))
    duty = (goods + intl) * float(s['duty_pct']) / 100
    ivat = (goods + intl + duty) * float(s['import_vat_pct']) / 100
    parts = {'상품가(위안×환율)': goods, '대행 수수료': agent, '국제배송': intl, '관세': duty, '수입 부가세': ivat}
    parts = {k: round(v) for k, v in parts.items()}
    parts['개당 원가'] = sum(parts.values())
    return parts


def margin(p, s, sell=None):
    s = dict(COST_DEFAULTS, **(s or {}))
    lc = landed_cost(p, s)
    sell = int(sell if sell is not None else (p.get('sell_price') or 0))
    args = dict(intl=0, domestic=s['domestic_krw'], fee_pct=s['fee_pct'], etc=s['packing_krw'], returns=s['return_krw'], ad=s['ad_krw'],
                vat_mode=int(s['vat_mode']))
    if int(p.get('cost_krw') or 0) > 0:   # 위탁: 포장·택배는 도매처 몫
        args.update(domestic=0, etc=0)
    out = {'원가': lc,
           '손익분기 판매가': profit.price_for_target(lc['개당 원가'], target_profit=0, **args),
           '목표이익 판매가': profit.price_for_target(lc['개당 원가'], target_profit=s['target_profit'], **args)}
    if sell:
        r = profit.calc(sell, lc['개당 원가'], **args)
        out.update({'판매가': sell, '판매 수수료': r['판매 수수료'], '순이익': r['순이익'], '이익률(%)': r['이익률(%)'],
                    '판정': profit.classify(r['순이익'], r['이익률(%)'])[0]})
    return out


# ------------------------------------------------------------------ 상품명 · 태그 · 상세페이지 (템플릿, 무료)
def _words(text):
    return [w for w in re.split(r'[\s,/|·]+', text or '') if w]


def make_name(p, max_len=50):
    """쿠팡 상품명 규칙형 생성: (성별) + 키워드 + 특징 2~3개 + 대표 옵션 정보. 홍보 문구·중복 단어 제거."""
    cat = p.get('category') or classify(p.get('source_title') or '', p.get('keyword') or '')[0]
    parts = []
    g = GENDER.get(cat, '')
    if g and g not in (p.get('keyword') or ''):
        parts.append(g)
    parts += _words(p.get('keyword'))
    parts += _words(p.get('features'))[:3]
    groups = dict(option_groups(p.get('options')))
    sizes = groups.get('사이즈') or groups.get('size')
    if sizes and len(sizes) > 1:
        parts.append(f'{sizes[0]}~{sizes[-1]}')
    out, seen = [], set()
    for w in parts:
        lw = w.lower()
        if any(b.lower() in lw for b in BANNED) or lw in seen:
            continue
        seen.add(lw)
        if len(' '.join(out + [w])) > max_len:
            break
        out.append(w)
    return ' '.join(out)


def make_tags(p, limit=20):
    cat = p.get('category') or classify(p.get('source_title') or '', p.get('keyword') or '')[0]
    base = _words(p.get('keyword')) + [str(p.get('keyword') or '').replace(' ', '')] + CATEGORIES.get(cat, []) + _words(p.get('features'))
    out = []
    for w in base:
        w = w.strip()
        if w and len(w) <= 20 and w not in out and not any(b in w for b in BANNED):
            out.append(w)
    return out[:limit]


_env = Environment(loader=FileSystemLoader(str(Path(__file__).parent / 'templates')), autoescape=select_autoescape(['html']))


NOTICE_DEFAULT = '모니터 설정에 따라 실제 색상과 조금 다를 수 있어요.'


def notice_lines(notice=None):
    return [x.strip() for x in str(NOTICE_DEFAULT if notice is None else notice).splitlines() if x.strip()]


def make_detail_html(p, notice=None):
    """상세페이지 HTML (사진 중심 고정 레이아웃 · 검수 없이 그리기만). 검수까지는 detail.produce."""
    from . import detail
    return detail.render(p, notice_lines(notice))


def _old_detail_html(p, lines):
    return _env.get_template('detail.html').render(notice=lines,
        name=p.get('coupang_name') or make_name(p), images=p.get('images') or [], features=_words(p.get('features')),
        material=p.get('material') or '', options=option_groups(p.get('options')), category=p.get('category') or '')


def generate(p, notice=None):
    """상품명·태그·상세페이지 한꺼번에 (검수 없이)."""
    name = p.get('coupang_name') or make_name(p)
    q = dict(p, coupang_name=name)
    return {'coupang_name': name, 'tags': ', '.join(make_tags(q)), 'detail_html': make_detail_html(q, notice)}


def build(p, settings=None, notice=None, chrome=None, copy=None, themes=None, prefer='clean'):
    """[🛠 자동 제작]: 상품명·태그·판매가(비었으면 추천가) → 디자인 3종(깔끔·감성·스포티) 자동 제작 → 크롬 자동 검수 → 자동 수정.
    완성된 것 중 기본 디자인(prefer)을 고름. DB에 넣을 값 반환."""
    from . import detail
    q = dict(p)
    if not q.get('sell_price'):
        q['sell_price'] = margin(q, settings)['목표이익 판매가'] or 0
    q['coupang_name'] = q.get('coupang_name') or make_name(q)
    rs = detail.produce_all(q, notice_lines(notice), chrome, copy, themes or [prefer])
    pick = detail.pick_best(rs, prefer) or (prefer if prefer in rs else next(iter(rs)))
    r = rs[pick]
    rep = {k: r.get(k) for k in ('missing', 'recommend', 'issues', 'warnings', 'attempts', 'log', 'dropped', 'height', 'coupang')}
    variants = {t: {'status': x['status'], 'html': x['html'], 'missing': x['missing'], 'issues': x['issues'], 'log': x['log'], 'attempts': x['attempts']}
                for t, x in rs.items()}
    out = {'coupang_name': q['coupang_name'], 'tags': ', '.join(make_tags(q)), 'sell_price': q['sell_price'], 'detail_html': r['html'],
           'detail_status': r['status'], 'detail_report': rep, 'detail_variants': variants, 'theme': pick, 'copy_json': copy or {}}
    if r['dropped']:   # 열리지 않는 사진은 쿠팡에도 보내지 않음 (원래 주소는 기록에 남김)
        out['images'] = [u for u in (p.get('images') or []) if u not in r['dropped']]
    return out


# ------------------------------------------------------------------ 1688 링크·자료 → 상품
CSV_COLS = ['카테고리', '키워드', '1688링크', '원문상품명', '매입가(위안)', '중국배송비(위안)', '무게(kg)', '최소수량', '옵션', '이미지', '경쟁가격',
            '특징', '소재', '판매가', '사이즈표', '색상사진', '제조국']


def _num(v, cast=float, default=0):
    try:
        return cast(str(v).replace(',', '').strip() or default)
    except ValueError:
        return default


def from_input(d):
    """화면 입력/CSV 한 줄 → products 행. 1688은 링크·자료 입력 방식 (공식 API는 기업 개발자 승인 필요 · 미연결)."""
    url = str(d.get('1688링크') or d.get('source_url') or '').strip()
    if url and not re.match(r'^https?://', url):
        raise ValueError(f'링크 형식이 아니에요: {url[:60]}')
    kw = str(d.get('키워드') or d.get('keyword') or '').strip()
    title = str(d.get('원문상품명') or d.get('source_title') or '').strip()
    cat = str(d.get('카테고리') or d.get('category') or '').strip() or classify(title, kw)[0]
    if cat and cat not in CATEGORIES:
        raise ValueError(f'카테고리는 {", ".join(CATEGORIES)} 중 하나예요: {cat}')
    row = {'category': cat, 'keyword': kw, 'source_url': url, 'source_title': title,
           'cost_cny': _num(d.get('매입가(위안)', d.get('cost_cny'))), 'cn_ship_cny': _num(d.get('중국배송비(위안)', d.get('cn_ship_cny'))),
           'weight_kg': _num(d.get('무게(kg)', d.get('weight_kg'))), 'moq': _num(d.get('최소수량', d.get('moq')), int, 1) or 1,
           'options': str(d.get('옵션') or d.get('options') or '').strip(), 'images': clean_images(d.get('이미지') or d.get('images') or ''),
           'comp_prices': parse_prices(d.get('경쟁가격') or d.get('comp_prices') or ''), 'features': str(d.get('특징') or d.get('features') or '').strip(),
           'material': str(d.get('소재') or d.get('material') or '').strip(), 'sell_price': _num(d.get('판매가', d.get('sell_price')), int, 0),
           'size_table': str(d.get('사이즈표') or d.get('size_table') or '').replace(' / ', '\n').replace('/', '\n').strip(),
           'color_images': str(d.get('색상사진') or d.get('color_images') or '').replace(' / ', '\n').strip(),
           'origin': str(d.get('제조국') or d.get('origin') or '').strip()}
    if not kw:
        raise ValueError('키워드가 필요해요.')
    row['cost_krw'] = _num(d.get('국내도매가(원)', d.get('cost_krw')), int, 0)
    row['supplier'] = str(d.get('도매처') or d.get('supplier') or '').strip()
    if row['cost_cny'] <= 0 and row['cost_krw'] <= 0:
        raise ValueError(f'{kw}: 매입가(위안) 또는 국내 도매가(원)가 필요해요.')
    return row


def read_csv(data):
    """CSV(엑셀에서 'CSV UTF-8'로 저장) → (행 목록, 오류 목록)."""
    text = data.decode('utf-8-sig') if isinstance(data, bytes) else data
    rows, errs = [], []
    for i, r in enumerate(csv.DictReader(io.StringIO(text)), start=2):
        if str(r.get('키워드') or '').startswith('(예시)') or not any(str(v or '').strip() for v in r.values()):
            continue   # 양식의 예시 줄 · 빈 줄은 건너뜀
        try:
            rows.append(from_input(r))
        except ValueError as e:
            errs.append(f'{i}행: {e}')
    return rows, errs


def csv_template():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLS)
    w.writerow(['요가복', '(예시) 요가복 세트', 'https://detail.1688.com/offer/000000000000.html', '(1688 상품명 붙여넣기)', '35', '3', '0.3', '2',
                '색상=블랙,그레이; 사이즈=S,M,L', 'https://…/1.jpg', '29900, 32900', '하이웨스트, 쫀쫀한 밴딩', '나일론 75% 스판 25%', '',
                '사이즈,허리,엉덩이,총장 / S,60,84,88 / M,64,88,90', '블랙=https://…/black.jpg / 그레이=https://…/gray.jpg', '중국'])
    return '﻿' + buf.getvalue()


# ------------------------------------------------------------------ 쿠팡 등록용 데이터
def readiness(p):
    miss = []
    if not p.get('coupang_name'):
        miss.append('상품명 생성')
    if not p.get('sell_price'):
        miss.append('판매가')
    if not (p.get('images') or []):
        miss.append('이미지 (최소 1장)')
    if (p.get('detail_imgs') or []) and not p.get('img_rights'):
        miss.append('공급처 사진 사용 확인 (체크)')
    if not p.get('detail_html'):
        miss.append('상세페이지 생성')
    elif p.get('detail_status') and p.get('detail_status') != '완성':
        miss.append(f"상세페이지 검수 통과 (지금: {p['detail_status']})")
    cg = p.get('cg_info') or {}
    if cg.get('risk') and not cg.get('risk_ok'):
        miss.append('브랜드 모방 위험 확인 (' + ', '.join(cg['risk']) + ')')
    return miss


def to_coupang_item(p):
    """기존 coupang_upload.build_payload 가 받는 형식으로 변환."""
    imgs = p.get('images') or []
    return {'id': p['sku'], '쿠팡상품명': p.get('coupang_name', ''), '판매가': p.get('sell_price', 0), '검색어(태그)': p.get('tags', ''),
            '옵션': p.get('options', ''), '대표이미지': imgs[0] if imgs else '', '추가이미지': imgs[1:], '상세HTML': p.get('detail_html', '')}



def price_proposals(p, settings=None):
    """가격 추천·제안: 손익분기 · 목표이익 · 경쟁 최저보다 100원 싸게 · 경쟁 중간가. 각 가격의 순이익·이익률 (같은 비용 설정)."""
    s = dict(COST_DEFAULTS, **(settings or {}))
    m = margin(p, s)
    comp = comp_stats(p.get('comp_prices'))
    cands = [('손익분기 (남는 것 0)', m['손익분기 판매가'], '이보다 싸면 손해'),
             (f"목표 이익 (개당 {int(s['target_profit']):,}원)", m['목표이익 판매가'], '추천')]
    if comp.get('개수'):
        cands.append(('경쟁 최저가보다 100원 싸게', max(100, int(comp['최저']) - 100), f"경쟁 {comp['개수']}개 중 가장 쌈"))
        cands.append(('경쟁 중간 가격', int(comp['중간']), '중간 위치'))
    out = []
    for label, price, note in cands:
        price = int(round(price / 10.0) * 10)
        r = margin(p, s, price)
        good = r['순이익'] >= s['target_profit']
        out.append({'이름': label, '판매가': price, '순이익': r['순이익'], '이익률(%)': r['이익률(%)'], '메모': note,
                    '판정': '추천' if good else ('손해' if r['순이익'] < 0 else '이익 적음')})
    best = next((x for x in out if x['이름'].startswith('경쟁') and x['판정'] == '추천'), None) or out[1]
    best['추천'] = True
    return out



def roas(p, s=None, price=None):
    """광고 손익분기 ROAS = 판매가 ÷ (광고 전) 개당 순이익 × 100. 이보다 낮으면 광고할수록 손해.
    추천 목표 = 손익분기 × 2 (광고비로 이익의 절반만 쓰기)."""
    m = margin(p, s, price or p.get('sell_price') or None)
    sell = m.get('판매가') or price or p.get('sell_price') or 0
    prof = m.get('순이익', 0)
    if not sell or prof <= 0:
        return {'판매가': sell, '순이익': prof, '손익분기 ROAS': None, '목표 ROAS': None, '판매 1개당 쓸 수 있는 광고비': 0}
    be = round(sell / prof * 100)
    return {'판매가': sell, '순이익': prof, '손익분기 ROAS': be, '목표 ROAS': be * 2, '판매 1개당 쓸 수 있는 광고비': prof}
