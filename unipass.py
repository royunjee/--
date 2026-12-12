"""관세청 UNI-PASS 화물통관진행정보 조회 (공식 Open API, 무료 · 인증키 필요).
발급: unipass.customs.go.kr → 서비스 안내 → OPEN API 신청 → '화물통관진행정보' 인증키.
처음 실제 조회가 성공하기 전까지는 '실사용 검증 필요'로 표시한다."""
import xml.etree.ElementTree as ET
from datetime import date

URL = 'https://unipass.customs.go.kr:38010/ext/rest/cargCsclPrgsInfoQry/retrieveCargCsclPrgsInfo'
SERVICE, KEY = 'shop-unipass', 'UNIPASS_CARGO_KEY'


def _txt(el, tag):
    x = el.find(tag) if el is not None else None
    return (x.text or '').strip() if x is not None and x.text else ''


def parse(xml_text):
    """응답 XML → {'건수','진행상태','통관진행','품명','처리시각','기록':[...], '안내'}"""
    root = ET.fromstring(xml_text)
    head = root.find('cargCsclPrgsInfoQryVo')
    out = {'건수': int(_txt(root, 'tCnt') or 0), '안내': _txt(root, 'ntceInfo'),
           '진행상태': _txt(head, 'prgsStts'), '통관진행': _txt(head, 'csclPrgsStts'), '품명': _txt(head, 'prnm'),
           '처리시각': _txt(head, 'prcsDttm'), '기록': []}
    for d in root.findall('cargCsclPrgsInfoDtlQryVo'):
        out['기록'].append({'처리': _txt(d, 'cargTrcnRelaBsopTpcd'), '시각': _txt(d, 'prcsDttm'), '장소': _txt(d, 'shedNm')})
    return out


def query(key, hbl, year=None, session=None):
    """House B/L(대행사가 주는 통관 번호)로 통관 진행 조회. 반환 (결과 dict | None, conn 형식 결과 기록)."""
    import conn
    params = {'crkyCn': key, 'hblNo': str(hbl).strip(), 'blYy': str(year or date.today().year)}
    r, res = conn.http('GET', URL, [key], session, params=params)
    if r is None or r.status_code != 200:
        return None, res
    try:
        out = parse(r.text)
    except ET.ParseError:
        res.update({'결과': '⛔ 실패', '해결 방법': '응답 형식이 예상과 달라요 (XML 아님) → 인증키 종류(화물통관진행정보)를 확인하세요.'})
        return None, res
    if out['안내'] and not out['건수']:
        res.update({'결과': '⛔ 실패' if '인증' in out['안내'] else '✅ 성공', '해결 방법': out['안내']})
    return out, res
