"""100점 평가 (초기 설계안 — 판매 데이터가 쌓이면 배점 조정).
  수요 25 · 경쟁 25 · 순이익 25 · 차별화 15 · 소싱/판매 안정성 10
원칙: 확인된 자료가 없는 항목은 0점이고 '자료 없음'으로 표시한다. 자료가 부족하면 총점 상한을 둔다(높은 점수 금지)."""
import math

TARGET_WORDS = ['중년', '여성', '남성', '빅사이즈', '임산부', '키즈', '아동', '노인', '시니어', '학생', '직장인', '캠핑', '원룸',
                '자취', '신혼', '반려', '강아지', '고양이', '출산', '골프', '등산', '요가', '필라테스', '러닝', '사무실', '차량']
RISK_WORDS = {'어린이': '어린이제품 KC 인증', '아동': '어린이제품 KC 인증', '유아': '어린이제품 KC 인증', '키즈': '어린이제품 KC 인증',
              '충전': '전기용품 KC 인증', '전기': '전기용품 KC 인증', '전자': '전파·전기 인증', '배터리': '전기용품·운송 제한',
              '블루투스': '전파 인증', 'led': '전기용품 KC 인증', '화장품': '화장품 책임판매업', '크림': '화장품 책임판매업',
              '영양제': '건강기능식품', '식품': '식품 수입신고', '간식': '식품 수입신고', '의료': '의료기기 허가', '마스크': '의료기기·KC 확인',
              '칼': '안전 확인', '젖병': '식품용 기구·어린이', '장난감': '어린이제품 KC 인증', '브랜드': '지식재산권(상표)'}


def risk_of(text):
    t = (text or '').lower()
    return sorted({v for k, v in RISK_WORDS.items() if k in t})


def _demand(n, growth):
    if not n:
        return 0, '자료 없음'
    s = 25 * max(0.0, min(1.0, math.log10(max(n, 1) / 300) / 2))   # 300회→0점, 30,000회→25점
    if n > 100000:
        s -= 5   # 너무 큰 대표 키워드는 신규 판매자에게 불리
    note = f'네이버 월 {int(n):,}회'
    if growth is not None:
        s += max(-5, min(5, growth / 10))
        note += f' · 증가율 {growth:+.0f}%'
    return round(max(0, min(25, s)), 1), note


def _competition(market, naver_comp):
    if market and market.get('리뷰 중간값') is not None:
        rv = market['리뷰 중간값']
        s = 20 if rv < 50 else 15 if rv < 200 else 10 if rv < 500 else 5 if rv < 2000 else 2
        ad = market.get('광고 비중(%)')
        if ad is not None:
            s += 5 if ad < 20 else 3 if ad < 40 else 0
        return s, f"쿠팡 리뷰 중간값 {rv:,}" + (f' · 광고 {ad:.0f}%' if ad is not None else '')
    if naver_comp in ('낮음', '중간', '높음'):   # 쿠팡 자료가 없으면 네이버 경쟁정도로 절반만
        return {'낮음': 12, '중간': 7, '높음': 2}[naver_comp], f'네이버 경쟁 {naver_comp} (쿠팡 미확인)'
    return 0, '자료 없음'


def _profit(profit, margin, target_profit):
    if profit is None or margin is None:
        return 0, '자료 없음'
    if profit <= 0:
        return 0, '적자'
    s = 12.5 * min(1, profit / max(1, target_profit)) + 12.5 * min(1, max(0, margin) / 25)
    return round(s, 1), f'순이익 {profit:,}원 · {margin}%'


def _differentiation(keyword, title, market):
    words = [w for w in (keyword or '').split() if w]
    s, notes = 0, []
    if len(words) >= 3:
        s += 7; notes.append('구체적 롱테일')
    elif len(words) == 2:
        s += 4; notes.append('2단어 키워드')
    tw = [w for w in TARGET_WORDS if w in (keyword or '') + (title or '')]
    if tw:
        s += 4; notes.append('타깃 ' + '·'.join(tw[:2]))
    if market and market.get('최저가') and market.get('최고가') and market['최저가'] > 0:
        if market['최고가'] / market['최저가'] >= 2:
            s += 4; notes.append('가격대 넓음(구성 차별화 여지)')
    return min(15, s), ' · '.join(notes) + ' (추정)' if notes else '추정 근거 없음'


def _stability(supply_count, supply_today, risks):
    s, notes = 0, []
    if supply_today:
        s += 4; notes.append('오늘 공급가 확인')
    if supply_count >= 3:
        s += 3; notes.append(f'공급처 {supply_count}곳')
    if risks:
        notes.append('⚠️ ' + ', '.join(risks))
    else:
        s += 3
    return s, ' · '.join(notes) or '자료 없음'


def score(keyword, title='', search=None, growth=None, naver_comp=None, market=None, profit=None, margin=None,
          target_profit=5000, supply_count=0, supply_today=False):
    risks = risk_of(f'{keyword} {title}')
    parts = {'수요': _demand(search, growth), '경쟁': _competition(market, naver_comp), '순이익': _profit(profit, margin, target_profit),
             '차별화': _differentiation(keyword, title, market), '안정성': _stability(supply_count, supply_today, risks)}
    have = sum([bool(search), bool(market and market.get('리뷰 중간값') is not None), profit is not None, bool(supply_today)])
    conf = '높음' if have >= 4 else '중간' if have >= 3 else '낮음'
    total = round(sum(v[0] for v in parts.values()), 1)
    cap = {'높음': 100, '중간': 75, '낮음': 50}[conf]
    return {'총점': min(total, cap), '신뢰도': conf, '위험': risks,
            **{f'{k} 점수': v[0] for k, v in parts.items()}, '근거': ' / '.join(f'{k}: {v[1]}' for k, v in parts.items())}
