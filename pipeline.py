"""홈 대시보드 숫자: 발굴 → 마진 통과 → 소싱 → 상세페이지 → 쿠팡 등록. 저장된 파일에서만 센다(지어내지 않음)."""


def kpis(rows_today, basket_rows, ready_rows, upload_log):
    live = [b for b in basket_rows if b.get('상태') != '취소']
    ready_links = ({str(r.get('공급처 링크') or '') for r in ready_rows} | {str(r.get('상품명') or '') for r in ready_rows}) - {''}
    ok_ids = {r['id'] for r in upload_log if r.get('결과') == '성공'}
    return {
        '오늘 분석 상품': len(rows_today),
        '마진 기준 통과': sum(1 for r in rows_today if r.get('분류') in ('🟢 우선 검토', '🟡 추가 검토')),
        '우선 검토': sum(1 for r in rows_today if r.get('분류') == '🟢 우선 검토'),
        '소싱 대기': sum(1 for b in live if b.get('상태') == '담김'),
        '차이나꾹 소싱 완료': sum(1 for b in live if b.get('상태') == '주문함'),
        '상세페이지 제작 대기': sum(1 for b in live if str(b.get('주문 링크') or '') not in ready_links and str(b.get('상품명') or '') not in ready_links),
        '쿠팡 등록 대기': sum(1 for r in ready_rows if r.get('id') not in ok_ids),
        '쿠팡 등록 성공': len(ok_ids),
        '쿠팡 등록 실패': sum(1 for r in upload_log if r.get('결과') == '실패'),
    }


def next_actions(k, ctx):
    """지금 해야 할 일 (우선순위 순) → (설명, 이동할 메뉴)."""
    out = []
    if not ctx.get('naver'):
        out.append(('네이버 검색광고 키 저장 — 자동 발굴이 실데이터로 바뀌어요', '🔬 전문 키워드 분석'))
    if not ctx.get('gpt'):
        out.append(('GPT 연결 (선택) — 상세페이지 자동 제작·채팅 수정', '✍️ AI 상세페이지 제작'))
    if not ctx.get('template'):
        out.append(('차이나꾹 검색 주소 등록 (처음 한 번)', '🔎 오늘의 상품 발굴'))
    if k['오늘 분석 상품'] == 0:
        out.append(('오늘의 상품 발굴 → 공급가·시세 자동 확인', '🔎 오늘의 상품 발굴'))
    if k['마진 기준 통과']:
        out.append((f"마진 통과 {k['마진 기준 통과']}개 검토 → 소싱센터로 보내기", '🔎 오늘의 상품 발굴'))
    if k['소싱 대기']:
        out.append((f"소싱 대기 {k['소싱 대기']}개 → 차이나꾹 신청", '🛒 차이나꾹 소싱센터'))
    if k['상세페이지 제작 대기']:
        out.append((f"상세페이지 제작 대기 {k['상세페이지 제작 대기']}개", '✍️ AI 상세페이지 제작'))
    if k['쿠팡 등록 대기']:
        out.append((f"쿠팡 등록 대기 {k['쿠팡 등록 대기']}개 → 승인 후 임시저장", '🚀 마켓 상품 등록'))
    return out
