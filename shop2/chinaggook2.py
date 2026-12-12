"""🇨🇳 차이나꾹 연결 (무료 · 공식 API 없음).
차이나꾹은 로그인해야 상품 정보가 보여서 프로그램이 서버에서 직접 가져올 수 없어요. 그래서 두 가지 길:
  ① 크롬 확장 '쇼핑몰 도우미': 차이나꾹 화면(검색 결과·상품 정보 창)에 [➕ 쇼핑몰로] 버튼 → 화면 글자·사진을 그대로 보내 줌
  ② 붙여넣기: 차이나꾹 상품 정보 창이나 검색 결과를 길게 눌러 전체 선택·복사 → 프로그램에 붙여넣기
어느 쪽이든 같은 글자 해석기(parse_text / parse_cards)로 상품명·가격(원·위안)·최소구매수량·재고·사이즈·색상·상품코드를 뽑아요.
신청·결제는 차이나꾹에서 사장님이 직접 (자동 제출 없음)."""
import re

BASE = 'https://chinaggook.domeggook.com'
WING = 'https://wing.coupang.com'


def product_url(code):
    """차이나꾹 상품 화면 (사장님 화면 녹화에서 확인한 주소 형식)."""
    return f'{BASE}/mob/product/view.php?id={code}&ss=1688'


def search_url(kw):
    from urllib.parse import quote
    return f'{BASE}/home/product/list.php?ss=1688&sk=name&sv={quote(kw)}'


def url_1688(code):
    return f'https://detail.1688.com/offer/{code}.html'


def code_of(text):
    m = re.search(r'상품\s*코드\s*[:：]?\s*(\d{9,15})', text or '') or re.search(r'[?&](?:id|product_id|itemId)=(\d{9,15})', text or '') \
        or re.search(r'offer/(\d{9,15})', text or '')
    if not m:
        m = re.search(r'(?:상품\s*(?:번호|코드)|product\s*(?:id|code)|商品编号|货号)\s*[:：#]?\s*(\d{9,15})', text or '', re.I)
    return m.group(1) if m else ''


def _num(s):
    try:
        return float(str(s).replace(',', ''))
    except ValueError:
        return None


PRICE_LINE = re.compile(r'^[\d,]+\s*원\s*\(\s*[\d.]+\s*元\s*\)$')
STOCK_LINE = re.compile(r'^[\d,]+\s*[부개]\s*판매\s*가능$')
HEADS = {'size': re.compile(r'^(크기|사이즈|尺码|尺寸)'), 'color': re.compile(r'^(색상|컬러|颜色|颜色分类)')}
STOP = re.compile(r'^(총\s*상품금액|문의상품추가|상품추가|대행신청|마이픽|옵션추가)')
CN = re.compile(r'[一-鿿]')
HANGUL = re.compile(r'[가-힣]')


def _clean_opt(s):
    s = re.sub(r'\(([^()]*)\)$', lambda m: '' if m.group(1).replace(' ', '') in s.replace(' ', '')[:len(m.group(1)) + 1] else m.group(0), s.strip())
    return re.sub(r'\s+', ' ', s.replace(',', ' ').replace(';', ' ').replace('=', '/')).strip()


def parse_text(text):
    """차이나꾹 '상품 정보' 창의 글자 → dict. 모르는 칸은 비워 둠 (지어내지 않음)."""
    lines = [l.strip() for l in (text or '').replace('\r', '').split('\n') if l.strip()]
    out = {'code': code_of(text), 'title': '', 'title_cn': '', 'krw_min': None, 'krw_max': None, 'cny_min': None, 'cny_max': None,
           'moq': None, 'stock': None, 'sizes': [], 'colors': [], 'option_rows': [], 'images': re.findall(r'https?://[^\s"\'<>]+\.(?:jpe?g|png|webp)', text or '')}
    m = re.search(r'KRW\s*([\d,]+)\s*원(?:\s*~\s*([\d,]+)\s*원)?', text or '')
    if m:
        out['krw_min'] = _num(m.group(1))
        out['krw_max'] = _num(m.group(2) or m.group(1))
    m = re.search(r'¥\s*([\d.]+)\s*元(?:\s*~\s*([\d.]+)\s*元)?', text or '')
    if m:
        out['cny_min'] = _num(m.group(1))
        out['cny_max'] = _num(m.group(2) or m.group(1))
    # 차이나꾹 복사 텍스트는 페이지에 따라 KRW/¥ 표시 없이 원 또는 元만 나올 수 있음.
    if out['krw_max'] is None:
        kr = re.search(r'(?:판매가|상품가|가격|공급가|단가|상품금액)\s*[:：]?\s*(?:KRW\s*)?([\d,]+)\s*원', text or '', re.I)
        if not kr:
            kr = re.search(r'(?<![\d])([\d,]{4,})\s*원(?!\s*(?:배송|할인))', text or '')
        if kr:
            out['krw_min'] = out['krw_max'] = _num(kr.group(1))
    if out['cny_max'] is None:
        cn_price = re.search(r'(?:价格|单价|售价|¥|￥)\s*[:：]?\s*([\d,.]+)\s*(?:元)?', text or '', re.I)
        if cn_price:
            out['cny_min'] = out['cny_max'] = _num(cn_price.group(1))
    explicit_title = re.search(r'^(?:상품명|제품명|상품\s*이름|商品名称)\s*[:：]\s*(.{3,150})$', text or '', re.M)
    m = re.search(r'최소\s*구매\s*수량\s*[:：]?\s*([\d,]+)', text or '')
    out['moq'] = int(_num(m.group(1))) if m else None
    m = re.search(r'재고\s*수량\s*[:：]?\s*([\d,]+)', text or '')
    out['stock'] = int(_num(m.group(1))) if m else None
    # 상품명: 'KRW' 앞의 한글 줄들 (창 제목 '문의상품정보'·'상품정보' 제외), 중국어 줄은 원문명
    head = []
    for l in lines:
        if l.startswith('KRW') or l.startswith('(¥') or l.startswith('¥'):
            break
        if l in ('문의상품정보', '상품정보', '상품 정보', '×', 'X') or re.match(r'상품\s*코드', l):
            continue
        head.append(l)
    ko = [l for l in head if HANGUL.search(l) and len(CN.findall(l)) < 3]
    cn = [l for l in head if len(CN.findall(l)) >= 3]
    out['title'] = (explicit_title.group(1).strip() if explicit_title else re.sub(r'\s+', ' ', ' '.join(ko)).strip())[:150]
    out['title_cn'] = ' '.join(cn)[:200]
    # 옵션 구역
    sec = None
    cur = None
    for l in lines:
        if STOP.match(l):
            sec = None
            continue
        hit = next((k for k, rx in HEADS.items() if rx.match(l)), None)
        if hit:
            sec, cur = hit, None
            continue
        if not sec:
            continue
        if PRICE_LINE.match(l):
            if cur is not None:
                pm = re.match(r'([\d,]+)\s*원\s*\(\s*([\d.]+)', l)
                cur['krw'], cur['cny'] = _num(pm.group(1)), _num(pm.group(2))
            continue
        if STOCK_LINE.match(l):
            if cur is not None:
                cur['stock'] = int(_num(re.match(r'([\d,]+)', l).group(1)))
            continue
        tokens = l.split() if re.fullmatch(r'(\S+\(\S+\)\s*)+', l) and len(l.split()) > 1 else [l]   # '2=S(2=S) 4=M(4=M)' 칩 한 줄
        for t in tokens:
            name = _clean_opt(t)
            if not name or len(name) > 40:
                continue
            cur = {'kind': sec, 'name': name, 'krw': None, 'cny': None, 'stock': None}
            out['option_rows'].append(cur)
            lst = out['sizes'] if sec == 'size' else out['colors']
            if name not in lst:
                lst.append(name)
    if out['stock'] is None:   # '재고수량' 칸이 없으면: 옵션 앞의 'N개 판매 가능' → 없으면 옵션 재고 합
        first_opt = next((i for i, l in enumerate(lines) if any(rx.match(l) for rx in HEADS.values())), len(lines))
        st = next((l for l in lines[:first_opt] if STOCK_LINE.match(l)), None)
        if st:
            out['stock'] = int(_num(re.match(r'([\d,]+)', st).group(1)))
        else:
            ks = [r['stock'] for r in out['option_rows'] if r['stock']]
            out['stock'] = sum(ks) if ks else None
    prices = [r['cny'] for r in out['option_rows'] if r['cny']]
    if prices and out['cny_max'] is None:
        out['cny_min'], out['cny_max'] = min(prices), max(prices)
    return out


def parse_cards(text):
    """검색 결과 화면 글자 → 상품 카드 목록 (상품코드 기준으로 나눔)."""
    parts = re.split(r'(상품\s*코드\s*[:：]?\s*\d{9,15})', text or '')
    cards = []
    for i in range(1, len(parts), 2):
        before = parts[i - 1]
        code = code_of(parts[i])
        lines = [l.strip() for l in before.split('\n') if l.strip() and l.strip() not in ('대행신청', '마이픽담기')]
        price_i = next((j for j in range(len(lines) - 1, -1, -1) if re.fullmatch(r'[\d,]+\s*원', lines[j])), None)
        if price_i is None:
            continue
        title_lines = []
        for l in reversed(lines[:price_i]):
            if re.search(r'원$|%|월구매량|재구매율|상품코드', l) or len(title_lines) >= 2:
                break
            title_lines.insert(0, l)
        tail = '\n'.join(lines[price_i:])
        rr = re.search(r'재구매율\s*\|?\s*([\d.]+)\s*%', tail)
        mm = re.search(r'월구매량\s*([\d,]+)', tail)
        cards.append({'code': code, 'title': ' '.join(title_lines).replace('...', '').strip(), 'krw': _num(lines[price_i].replace('원', '')),
                      'rebuy': _num(rr.group(1)) if rr else None, 'monthly': int(_num(mm.group(1))) if mm else None})
    return cards


BRAND_RISK = re.compile(r'룰루|lulu|나이키|nike|아디다스|adidas|언더아머|under\s*armou?r|젝시믹스|안다르|뮬라웨어|알로|alo\s*yoga|'
                        r'샤넬|구찌|프라다|디올|발렌시아가|노스페이스|뉴발란스|오리지널\s*라벨|원표|原标|同款', re.I)
STOPWORDS = {'오리지널', '라벨', '디자인', '여성용', '남성용', '신상', '인기', '외부', '착용', '얇은', '스포츠', '피트니스', '신축성', '고품질', '정품'}


def brand_risk(text):
    """유명 브랜드 이름·'같은 디자인(同款)·원표' 같은 표현 → 짝퉁 위험 (쿠팡 판매 정지·상표권 침해)."""
    return sorted({m.group(0) for m in BRAND_RISK.finditer(text or '')})


def keyword_from(title, n=3):
    t = BRAND_RISK.sub(' ', re.sub(r'[\[\](){}…\.]+', ' ', title or ''))
    words = [w for w in t.split() if len(w) >= 2 and w not in STOPWORDS and not re.fullmatch(r'[\d\W]+', w) and not re.fullmatch(r'[A-Za-z]?\d+', w)]
    use = next((w for w in words if w in USES), '')
    noun = next((w for w in words if any(w.endswith(x) for x in NOUNS)), '')
    if noun:
        return ' '.join(x for x in (use, noun) if x)
    return ' '.join(words[:n])


USES = ('요가', '필라테스', '운동', '러닝', '트레이닝', '헬스', '스포츠', '골프', '등산')
NOUNS = ('레깅스', '바지', '팬츠', '재킷', '자켓', '브라탑', '탑', '세트', '반바지', '쇼츠', '조거', '티셔츠', '원피스', '점프수트', '조끼', '스커트', '양말')


def to_product(info, rate=195.0, images=None, source='차이나꾹 붙여넣기'):
    """parse_text/카드 결과 → 쇼핑몰 상품 입력값 (core.from_input 형식). 위안이 없으면 원÷환율로 추정하고 그 사실을 표시."""
    cny = info.get('cny_max') or info.get('cny')
    est = False
    if not cny and (info.get('krw_max') or info.get('krw')):
        cny = round((info.get('krw_max') or info.get('krw')) / float(rate), 2)
        est = True
    opts = []
    if info.get('colors'):
        opts.append('색상=' + ','.join(info['colors'][:30]))
    if info.get('sizes'):
        opts.append('사이즈=' + ','.join(info['sizes'][:20]))
    code = info.get('code') or ''
    imgs = list(dict.fromkeys((images or []) + (info.get('images') or [])))
    return {'키워드': keyword_from(info.get('title')) or (f'차이나꾹 {code}' if code else '차이나꾹 상품'),
            '원문상품명': (info.get('title') or '') + ((' / ' + info['title_cn']) if info.get('title_cn') else ''),
            '1688링크': product_url(code) if code else '', '매입가(위안)': cny or 0, '최소수량': info.get('moq') or 1,
            '옵션': '; '.join(opts), '이미지': '\n'.join(imgs), '_code': code, '_stock': info.get('stock'), '_est': est, '_source': source,
            '_risk': brand_risk(f"{info.get('title', '')} {info.get('title_cn', '')}"), '_rows': info.get('option_rows') or [],
            '_krw': info.get('krw_max') or info.get('krw'), '_monthly': info.get('monthly'), '_rebuy': info.get('rebuy')}


def import_text(c, text, images=None, rate=195.0, category='', page_url='', source='차이나꾹 붙여넣기'):
    """차이나꾹 화면 글자 → 상품 저장. 상품코드가 같으면 새로 만들지 않고 고침 (중복 방지).
    상품 정보 창(가격·옵션 있음) 1개 또는 검색 결과 카드 여러 개. 반환 {'saved':[(pid, '새로'|'고침', 제목, 경고)], 'errors':[...]}"""
    from . import core, db
    info = parse_text(text)
    if not info['code'] and page_url:
        info['code'] = code_of(page_url)
    cards = parse_cards(text)
    detail = bool(info['code'] and (info['cny_max'] or info['krw_max'] or info['option_rows']))
    items = [info] if (detail and len(cards) <= 1) else [dict(cd, krw_max=cd['krw']) for cd in cards]
    out = {'saved': [], 'errors': []}
    if not items:
        out['errors'].append('상품코드나 가격을 찾지 못했어요. 차이나꾹 상품 정보 창(또는 검색 결과)을 전체 선택해서 복사해 주세요.')
        return out
    by_code = {p.get('cg_code'): p for p in db.all_products(c) if p.get('cg_code')}
    for it in items:
        d = to_product(it, rate, images if len(items) == 1 else None, source)
        if category:
            d['카테고리'] = category
        try:
            row = core.from_input(d)
        except ValueError as e:
            out['errors'].append(f"{it.get('code') or it.get('title', '')[:20]}: {e}")
            continue
        warn = []
        if d['_est']:
            warn.append('위안 가격이 없어 원÷환율로 추정 (상품 정보 창을 가져오면 정확해짐)')
        if d['_risk']:
            warn.append(f"⚠️ 브랜드 모방 위험 단어: {', '.join(d['_risk'])} → 쿠팡 등록 금지 권장")
        info_d = {'code': d['_code'], 'url': product_url(d['_code']) if d['_code'] else page_url, 'url_1688': url_1688(d['_code']) if d['_code'] else '',
                  'krw': d['_krw'], 'stock': d['_stock'], 'rows': d['_rows'][:60], 'monthly': d['_monthly'], 'rebuy': d['_rebuy'],
                  'est': d['_est'], 'risk': d['_risk'], 'source': source, 'at': db.now()}
        row.update({'cg_code': d['_code'], 'cg_info': info_d, 'stock': int(d['_stock'] or 0), 'data_source': source + (' (위안 추정)' if d['_est'] else '')})
        old = by_code.get(d['_code']) if d['_code'] else None
        if old:
            keep = {k: v for k, v in row.items() if v not in ('', None, [], 0) or k in ('cg_info',)}
            keep.pop('keyword', None) if old.get('keyword') else None
            if not keep.get('images'):
                keep.pop('images', None)
            db.update(c, old['id'], keep)
            out['saved'].append((old['id'], '고침', it.get('title', ''), warn))
        else:
            pid = db.insert(c, row)
            by_code[d['_code']] = {'id': pid}
            out['saved'].append((pid, '새로', it.get('title', ''), warn))
        db.log(c, 'WARN' if warn else 'INFO', 'chinaggook', f"{'새로' if not old else '고침'} · 상품코드 {d['_code']} · {it.get('title', '')[:30]}" + (' · ' + ' / '.join(warn) if warn else ''))
    return out
