"""🗺 판로 확장 전략 (v99) — 쿠팡에서 시작해 국내 오픈마켓 · 전문몰 · 폐쇄몰 · 해외 · 두바이까지.

- 주소(url)는 확인한 판매자센터만 넣고, 확인 못 한 곳은 '입점 페이지 찾기'(검색)로 연결해요.
- 수수료·조건은 자주 바뀌어서 숫자를 지어내지 않아요. 확인된 일반 경향만 적고, 정확한 값은 각 판매자센터에서 확인.
- 연동: API = 이 프로그램에서 바로 등록 · 엑셀 = 공통 엑셀로 대량등록 · 수동 = 판매자센터에서 직접.
"""
from urllib.parse import quote


def _find(q):
    return 'https://www.google.com/search?q=' + quote(q)


GROUPS = [
    {'key': 'open', 'name': '🇰🇷 국내 오픈마켓', 'why': '상품을 올리면 그 쇼핑몰 검색에 바로 노출 · 누구나 입점 · 판매 시작이 가장 빠름', 'channels': [
        {'id': 'coupang', 'name': '쿠팡 (로켓그로스 / 판매자배송)', 'url': 'https://wing.coupang.com/', 'link': 'API', 'inner': '/hub/coupang',
         'how': '사업자등록 + 통신판매업 신고 → WING 가입', 'tip': '지금 주력. 로켓그로스로 로켓 배지 → 노출·전환 ↑. 위너 가격·리뷰 먼저.'},
        {'id': 'naver', 'name': '네이버 스마트스토어', 'url': 'https://sell.smartstore.naver.com/', 'link': 'API', 'inner': '/markets',
         'how': '네이버 아이디로 판매자 가입 (개인·사업자)', 'tip': '네이버 쇼핑 검색 노출. 상품명·태그·카테고리가 중요 → 📊 키워드.'},
        {'id': 'st11', 'name': '11번가', 'url': 'https://soffice.11st.co.kr/', 'link': 'API', 'inner': '/markets',
         'how': '셀러오피스 판매자 가입', 'tip': '쿠팡·네이버와 같은 상품을 그대로 확장.'},
        {'id': 'esm', 'name': 'G마켓 · 옥션 (ESM+)', 'url': 'https://www.esmplus.com/', 'link': '엑셀', 'inner': '/markets',
         'how': 'ESM PLUS 판매자 가입 (한 계정으로 두 곳)', 'tip': '공통 엑셀 → ESM 대량등록.'},
        {'id': 'alwayz', 'name': '올웨이즈 (앱 공동구매형)', 'url': 'https://alwayzseller.ilevit.com/', 'link': '엑셀', 'inner': '/markets',
         'how': '판매자센터 가입', 'tip': '팀구매 특가 구조 → 저가·회전 빠른 상품.'},
        {'id': 'lotteon', 'name': '롯데ON', 'url': 'https://store.lotteon.com/', 'link': '수동', 'inner': '/market-hub',
         'how': '스토어센터 입점 신청', 'tip': '종합몰 성격 · 가격 저항 낮음.'},
        {'id': 'ssg', 'name': 'SSG.COM', 'url': 'https://partners.ssgadm.com/', 'link': '수동', 'inner': '/market-hub',
         'how': '쓱파트너스 입점 신청', 'tip': '종합몰 성격.'},
        {'id': 'toss', 'name': '토스쇼핑', 'url': _find('토스쇼핑 판매자 입점'), 'link': '수동', 'inner': '',
         'how': '입점 신청 (조건은 판매자센터 확인)', 'tip': '앱 사용자 많음 · 특가 노출.', 'find': True},
        {'id': 'kakao', 'name': '카카오 선물하기 · 톡스토어', 'url': _find('카카오 톡스토어 판매자 입점'), 'link': '수동', 'inner': '',
         'how': '입점 신청 (선물하기는 심사)', 'tip': '선물용 구성(세트·포장)이 잘 맞음.', 'find': True},
    ]},
    {'key': 'fashion', 'name': '👗 패션·운동복 전문몰', 'why': '요가복·테니스복처럼 옷은 전문몰 고객층이 맞음 · 사진·모델컷 중요', 'channels': [
        {'id': 'ably', 'name': '에이블리', 'url': _find('에이블리 판매자 입점'), 'link': '수동', 'inner': '', 'how': '파트너스 입점 신청',
         'tip': '20~30대 여성 · 저가 의류 강함.', 'find': True},
        {'id': 'zigzag', 'name': '지그재그', 'url': _find('지그재그 파트너센터 입점'), 'link': '수동', 'inner': '', 'how': '파트너센터 입점 신청',
         'tip': '쇼핑몰형 입점 · 스타일 사진.', 'find': True},
        {'id': 'musinsa', 'name': '무신사', 'url': _find('무신사 입점 신청'), 'link': '수동', 'inner': '', 'how': '입점 심사 (브랜드 중심)',
         'tip': '자체 브랜드가 생긴 뒤에.', 'find': True},
        {'id': 'ohou', 'name': '오늘의집', 'url': _find('오늘의집 판매자 입점'), 'link': '수동', 'inner': '', 'how': '파트너센터 입점',
         'tip': '생활용품·홈트 용품이면.', 'find': True},
    ]},
    {'key': 'closed', 'name': '🔒 폐쇄몰 (복지몰 · 임직원몰 · 앱공구 · SNS 공구)', 'why': '검색에 가격이 공개되지 않는 회원 전용 몰 · 가격 비교가 덜함 · 대신 낮은 공급가 필요', 'channels': [
        {'id': 'welfare', 'name': '복지몰 (이지웰 등 공무원·기업 복지몰)', 'url': _find('이지웰 입점 제안'), 'link': '수동', 'inner': '', 'how': '입점 제안 또는 벤더(중간 유통) 경유',
         'tip': '온라인 최저가보다 싸게 + 수수료 → 마진 큰 상품만.', 'find': True},
        {'id': 'staff', 'name': '임직원몰 (예: 삼성 블루베리몰)', 'url': _find('임직원몰 입점 벤더'), 'link': '수동', 'inner': '', 'how': '대부분 벤더 경유',
         'tip': '폐쇄몰 전용 구성(세트·다른 모델명)으로 가격 충돌 피하기.', 'find': True},
        {'id': 'appgongu', 'name': '앱공구 (공구마켓 · 심쿵할인 · 할인중독 등)', 'url': _find('공구마켓 입점 제안'), 'link': '수동', 'inner': '', 'how': 'MD 제안',
         'tip': '짧은 기간 대량 판매 · 재고 준비 필요.', 'find': True},
        {'id': 'sns', 'name': 'SNS · 블로그 공동구매', 'url': '', 'link': '수동', 'inner': '', 'how': '인플루언서 직접 제안',
         'tip': '운동복은 요가·필라테스 강사 공구와 잘 맞음.'},
    ]},
    {'key': 'global', 'name': '🌏 해외 유명 쇼핑몰', 'why': 'K-패션·K-뷰티 수요 · 다만 언어·해외배송·반품·관세 준비 필요', 'channels': [
        {'id': 'amazon', 'name': '아마존 (미국·일본 등) — 글로벌셀링 코리아', 'url': _find('아마존 글로벌셀링 코리아 판매자 등록'), 'link': '수동', 'inner': '',
         'how': '셀러 센트럴 가입 · 영문 상세 · FBA(아마존 물류) 선택', 'tip': 'FBA 요금은 자주 바뀜 → 셀러 센트럴 수익 계산기로 확인.', 'find': True},
        {'id': 'qoo10', 'name': '큐텐 재팬 (일본)', 'url': _find('큐텐 재팬 한국 판매자 입점'), 'link': '수동', 'inner': '', 'how': '판매자 가입 · 일본어 상세',
         'tip': '일본은 K-패션 수요 큼 · 처음 해외로 가기 좋음.', 'find': True},
        {'id': 'shopee', 'name': '쇼피 (동남아·대만)', 'url': _find('쇼피 코리아 셀러 입점'), 'link': '수동', 'inner': '', 'how': '쇼피 코리아 통해 입점',
         'tip': '저가 의류 많이 팔림 · 가격 경쟁 셈.', 'find': True},
        {'id': 'ebay', 'name': '이베이 (CBT 한국)', 'url': _find('이베이 한국 셀러 입점'), 'link': '수동', 'inner': '', 'how': '판매자 가입',
         'tip': '판매 국가가 넓음.', 'find': True},
    ]},
    {'key': 'dubai', 'name': '🇦🇪 두바이 · 중동', 'why': 'UAE 온라인 쇼핑 성장 · 단, noon은 UAE 사업자(무역 라이선스)가 기본 조건', 'channels': [
        {'id': 'noon', 'name': 'noon (UAE·사우디 1위권)', 'url': 'https://sell.noon.com/uae-en/getting-started', 'link': '수동', 'inner': '',
         'how': 'UAE(또는 사우디·이집트)에 등록된 회사 + 무역/전자상거래 라이선스 · 신분증 · 은행 서류',
         'tip': '한국 사업자만으로는 바로 어려움 → 프리존 법인 설립 또는 현지 파트너(유통사) 경유 검토.'},
        {'id': 'amazon_ae', 'name': 'Amazon.ae (아마존 UAE)', 'url': _find('Amazon.ae sell international seller requirements'), 'link': '수동', 'inner': '',
         'how': '셀러 센트럴 · 해외 판매자 가능 여부 · 서류 확인 필요', 'tip': '아마존 계정이 생기면 확장 후보.', 'find': True},
        {'id': 'namshi', 'name': 'Namshi (중동 패션몰)', 'url': _find('Namshi seller brand partnership'), 'link': '수동', 'inner': '',
         'how': '브랜드 파트너 제안', 'tip': '패션 전문 · 브랜드가 있어야 유리.', 'find': True},
    ]},
]

STATUSES = ['🔍 알아보는 중', '📝 서류 준비', '⏳ 입점 신청', '✅ 입점 완료', '📦 상품 등록', '💰 판매 중', '⏸ 보류']

ROADMAP = [
    {'n': '1단계 · 지금', 'title': '쿠팡 로켓그로스로 첫 상품 키우기', 'do': ['요가복·테니스복 3~5개 소량 테스트 입고', '위너 가격·리뷰·대표사진 관리', '팔리는 옵션만 재주문'],
     'go': '월 판매가 꾸준한 상품 3개 확보', 'tabs': [('/rocket', '🚀 로켓그로스'), ('/coupang/winner', '🏆 위너 가격'), ('/calc', '🧮 마진')]},
    {'n': '2단계', 'title': '같은 상품을 국내 오픈마켓에 복사', 'do': ['스마트스토어·11번가 (API)', 'G마켓·옥션·올웨이즈 (공통 엑셀)', '쇼핑몰마다 검색어·대표사진 조금씩 바꾸기'],
     'go': '쿠팡 외 2곳 이상에서 주문 발생', 'tabs': [('/markets', '🛍 다른 쇼핑몰'), ('/best', '🏆 베스트'), ('/keywords', '📊 키워드')]},
    {'n': '3단계', 'title': '운동복 전문몰 · 앱공구', 'do': ['에이블리·지그재그에 스타일 사진으로', '앱공구 MD에 특가 구성 제안', '재고를 미리 넉넉히'],
     'go': '모델컷·스타일컷 사진 준비 · 재고 여유', 'tabs': [('/studio', '🧩 상품 작업실'), ('/buy', '🛒 구매 목록')]},
    {'n': '4단계', 'title': '폐쇄몰 (복지몰·임직원몰)', 'do': ['마진 30% 이상 남는 상품만', '폐쇄몰 전용 구성(세트·다른 이름)으로 가격 충돌 피하기', '벤더 수수료까지 넣어 계산'],
     'go': '공급가를 온라인가보다 충분히 낮출 수 있는 상품', 'tabs': [('/calc', '🧮 마진 계산')]},
    {'n': '5단계', 'title': '해외 — 일본(큐텐·아마존JP) → 동남아(쇼피) → 미국(아마존)', 'do': ['일본어·영어 상세 만들기', '해외배송·반품·관세 방법 정하기', '플랫폼 물류(FBA 등) 요금 계산'],
     'go': '국내에서 검증된 상품 + 해외 배송 방법 확보', 'tabs': [('/studio', '🧩 상세 만들기')]},
    {'n': '6단계', 'title': '두바이 — noon · Amazon.ae', 'do': ['UAE 프리존 법인/라이선스 비용과 기간 알아보기', '또는 현지 유통 파트너 찾기', '중동 인기 색상·사이즈 조사'],
     'go': '해외 판매 경험 + 현지 사업자 또는 파트너', 'tabs': []},
]

CHANNEL_IDS = {ch['id'] for g in GROUPS for ch in g['channels']}


def clean(f):
    st = f.get('status') if f.get('status') in STATUSES else STATUSES[0]
    return {'status': st, 'next': str(f.get('next') or '').strip()[:120], 'due': str(f.get('due') or '').strip()[:10],
            'memo': str(f.get('memo') or '').strip()[:300]}
