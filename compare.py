"""1688(차이나꾹 1688상품관) 상품 ↔ 쿠팡 경쟁 상품 비교.
쿠팡 상품은 크롬 확장이 검색 화면에서 읽은 것(이름·가격·리뷰 수·로켓/광고 표시)만 쓴다. 판매량은 쿠팡이 공개하지 않아 쓰지 않는다.
'동일성'은 상품명 낱말·수량(2개입·3종)·규격(사이즈·cm·ml)·옵션 낱말이 얼마나 겹치는지로 계산한 추정치다 (이미지 비교 아님)."""
import json
import re
from datetime import date
from pathlib import Path

STOP = {'여성', '남성', '공용', '무료배송', '정품', '신상', '인기', '추천', '특가', '빅사이즈', '세트', '용', '및', 'the'}
SPEC = re.compile(r'(\d+(?:\.\d+)?)\s*(개입|개|매|장|종|팩|p|pcs|cm|mm|m|ml|l|g|kg|인치|호)', re.I)
SIZES = ['xs', 's', 'm', 'l', 'xl', 'xxl', '2xl', '3xl', '4xl', 'free', '프리']


def load(path):
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    except (ValueError, OSError):
        return {}


def remember_cards(path, keyword, cards):
    d = load(path)
    clean = []
    for c in cards[:20]:
        if not isinstance(c, dict) or not str(c.get('id', '')).isdigit():
            continue
        clean.append({'id': str(c['id']), '상품명': str(c.get('title') or '')[:120], '가격': int(c.get('price') or 0),
                      '리뷰 수': int(c.get('reviews') or 0), '로켓': bool(c.get('rocket')), '광고': bool(c.get('ad'))})
    d[(keyword or '').replace(' ', '').lower()] = {'키워드': keyword, 'date': date.today().isoformat(), 'cards': clean}
    Path(path).write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
    return len(clean)


def cards_for(path_or_dict, keyword):
    d = path_or_dict if isinstance(path_or_dict, dict) else load(path_or_dict)
    return d.get((keyword or '').replace(' ', '').lower())


def tokens(text):
    t = re.sub(r'[\[\]\(\)/,·|+\-_]', ' ', (text or '').lower())
    return {w for w in t.split() if len(w) >= 2 and w not in STOP}


def specs(text):
    return {(float(n), u.lower().replace('개입', '개')) for n, u in SPEC.findall(text or '')}


def similarity(a_title, b_title, a_options=None):
    """0~100 추정. 낱말 겹침 60 + 규격·수량 일치 25 + 옵션(사이즈) 겹침 15. 규격이 서로 다르면 감점."""
    ta, tb = tokens(a_title), tokens(b_title)
    word = len(ta & tb) / max(1, min(len(ta), len(tb))) if ta and tb else 0
    sa, sb = specs(a_title), specs(b_title)
    if sa and sb:
        spec = 1.0 if sa & sb else -0.6
    else:
        spec = 0.3
    opt_words = {str(v).lower() for vals in (a_options or {}).values() for v in vals}
    bl = (b_title or '').lower()
    opt = 1.0 if opt_words and any(w in bl for w in opt_words if w in SIZES or len(w) >= 2) else 0.0
    return max(0, min(100, round(word * 60 + spec * 25 + opt * 15)))


def compare(item_title, item_options, cards, my_price=None):
    """쿠팡 카드마다 동일성 추정 + 요약 (비슷한 상품만의 가격·리뷰)."""
    rows = []
    for c in cards or []:
        sim = similarity(item_title, c['상품명'], item_options)
        rows.append(dict(c, **{'동일성(추정)': sim, '판정': '유사' if sim >= 50 else '다름'}))
    rows.sort(key=lambda r: -r['동일성(추정)'])
    near = [r for r in rows if r['판정'] == '유사' and r['가격']]
    summ = {'비교 상품 수': len(rows), '유사 상품 수': len(near)}
    if near:
        ps = sorted(r['가격'] for r in near)
        summ.update({'유사 최저가': ps[0], '유사 중간가': ps[len(ps) // 2], '유사 리뷰 중간값': sorted(r['리뷰 수'] for r in near)[len(near) // 2],
                     '유사 로켓 비중(%)': round(100 * sum(r['로켓'] for r in near) / len(near))})
        if my_price:
            summ['내 가격 위치'] = f"유사 상품 {sum(1 for p in ps if p < my_price)}/{len(ps)}개가 더 쌈"
    return rows, summ
