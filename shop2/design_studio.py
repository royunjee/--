"""🎨 상세페이지 디자인 제작실 (v117) — 캔바처럼 사진·글자를 하나씩 움직이는 편집기 + 템플릿 50종 + 폰트 100종 + 장점 분석.

- 기존 화면·기능은 건드리지 않고 /design 탭으로 따로 붙어요.
- 장점 분석은 AI 없이(토큰 0) 원문 글자에서 '확인된 것만' 뽑아요. 원문에 없는 효능·기능은 만들지 않아요.
- 레퍼런스: 사장님 캔바 계정 디자인 미리보기(실제 수집) + 자체 제작 레이아웃(구분 표시).
- 프로젝트는 상품별 JSON 파일로 저장 (design_projects 폴더).
"""
import base64
import io
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

import requests

STATIC = Path(__file__).parent / 'static' / 'design'
STORE = {'dir': None, 'media': None}
_lock = threading.Lock()

# ─────────────────────────────────────────── 폰트 100종 (구글 무료 글꼴 · 상업적 사용 가능 OFL)
# (글꼴 이름, 화면 이름, 분류, 한글 지원)
FONTS = [(f, n, '한글 고딕', True) for f, n in [
    ('Noto Sans KR', '본고딕'), ('Nanum Gothic', '나눔고딕'), ('Gothic A1', '고딕 A1'), ('IBM Plex Sans KR', 'IBM 플렉스'), ('Gowun Dodum', '고운돋움'),
    ('Sunflower', '해바라기'), ('Orbit', '오르빗'), ('Nanum Gothic Coding', '나눔고딕코딩'), ('Dongle', '동글'), ('Hahmlet', '함렛')]] + \
    [(f, n, '한글 명조', True) for f, n in [
        ('Noto Serif KR', '본명조'), ('Nanum Myeongjo', '나눔명조'), ('Gowun Batang', '고운바탕'), ('Song Myung', '송명'), ('Diphylleia', '디필레이아'),
        ('Grandiflora One', '그랜디플로라')]] + \
    [(f, n, '한글 제목', True) for f, n in [
        ('Black Han Sans', '블랙한산스'), ('Do Hyeon', '도현'), ('Jua', '주아'), ('Gugi', '구기'), ('Gasoek One', '가석'), ('Bagel Fat One', '베이글'),
        ('Black And White Picture', '흑백사진'), ('Stylish', '스타일리시'), ('Yeon Sung', '연성'), ('Moirai One', '모이라이'), ('Kirang Haerang', '기랑해랑')]] + \
    [(f, n, '한글 손글씨', True) for f, n in [
        ('Nanum Pen Script', '나눔손글씨 펜'), ('Nanum Brush Script', '나눔손글씨 붓'), ('Gaegu', '개구'), ('Hi Melody', '하이멜로디'), ('Poor Story', '푸어스토리'),
        ('Cute Font', '귀여운'), ('Dokdo', '독도'), ('East Sea Dokdo', '동해독도'), ('Gamja Flower', '감자꽃'), ('Single Day', '싱글데이')]] + \
    [(f, n, '일본어 (잡지형)', False) for f, n in [
        ('Noto Sans JP', 'Noto Sans JP'), ('Noto Serif JP', 'Noto Serif JP'), ('M PLUS Rounded 1c', 'M+ Rounded'), ('Zen Maru Gothic', 'Zen Maru'),
        ('Zen Kaku Gothic New', 'Zen Kaku'), ('Zen Old Mincho', 'Zen Old Mincho'), ('Shippori Mincho', 'Shippori Mincho'), ('Sawarabi Mincho', 'Sawarabi Mincho'),
        ('Kiwi Maru', 'Kiwi Maru'), ('Klee One', 'Klee One'), ('Yomogi', 'Yomogi'), ('Hina Mincho', 'Hina Mincho'), ('Kosugi Maru', 'Kosugi Maru'),
        ('BIZ UDPGothic', 'BIZ UDPGothic'), ('Dela Gothic One', 'Dela Gothic'), ('RocknRoll One', 'RocknRoll'), ('Reggae One', 'Reggae One'),
        ('Yusei Magic', 'Yusei Magic'), ('DotGothic16', 'DotGothic16'), ('Murecho', 'Murecho')]] + \
    [(f, n, '중국어 (샤오홍슈형)', False) for f, n in [
        ('Noto Sans SC', 'Noto Sans SC'), ('Noto Serif SC', 'Noto Serif SC'), ('ZCOOL XiaoWei', 'ZCOOL 小薇'), ('ZCOOL QingKe HuangYou', 'ZCOOL 黄油'),
        ('ZCOOL KuaiLe', 'ZCOOL 快乐'), ('Ma Shan Zheng', '马善政'), ('Long Cang', '龙藏'), ('Liu Jian Mao Cao', '刘建毛草'), ('Zhi Mang Xing', '志莽行'),
        ('LXGW WenKai TC', '霞鹜文楷')]] + \
    [(f, f, '영문', False) for f in [
        'Playfair Display', 'Cormorant Garamond', 'DM Serif Display', 'Libre Baskerville', 'Lora', 'Bodoni Moda', 'Cinzel', 'Marcellus', 'Italiana',
        'Abril Fatface', 'Montserrat', 'Poppins', 'Inter', 'Raleway', 'Josefin Sans', 'Lato', 'Roboto', 'Space Grotesk', 'Syne', 'Bebas Neue', 'Oswald',
        'Anton', 'Archivo Black', 'Barlow Condensed', 'Teko', 'Righteous', 'Comfortaa', 'Great Vibes', 'Dancing Script', 'Pacifico', 'Caveat', 'Satisfy',
        'Allura']]
assert len(FONTS) == 100, len(FONTS)
FONT_NAMES = {f for f, _, _, _ in FONTS}
HANGUL_FONTS = {f for f, _, _, h in FONTS if h}

# ─────────────────────────────────────────── 쇼핑몰별 출력 규격
# verified: 사장님이 보내 준 화면 등으로 확인한 값 · 나머지는 '기본값' (공식 안내에서 꼭 확인)
PLATFORMS = {
    'coupang': {'이름': '쿠팡', 'w': 780, 'max_h': 5000, 'mb': 10, 'fmt': 'JPG·PNG', 'thumb': [1000, 1000], 'verified': True,
                'note': 'WING 상세페이지 이미지 업로드 안내: 권장 780px × 5,000px / 10MB 이하 JPG·PNG (2026-11 화면 확인)',
                'guide': 'https://helpseller.coupang.com/', 'site': 'https://wing.coupang.com/'},
    'smartstore': {'이름': '네이버 스마트스토어', 'w': 860, 'max_h': 3000, 'mb': 20, 'fmt': 'JPG·PNG·GIF', 'thumb': [1000, 1000], 'verified': False,
                   'note': '기본값 — 스마트스토어센터 도움말에서 현재 규격을 확인하세요', 'guide': 'https://help.sell.smartstore.naver.com/', 'site': 'https://sell.smartstore.naver.com/'},
    'gmarket': {'이름': 'G마켓', 'w': 860, 'max_h': 3000, 'mb': 10, 'fmt': 'JPG·PNG·GIF', 'thumb': [1000, 1000], 'verified': False,
                'note': '기본값 — ESM PLUS 공지·도움말에서 확인', 'guide': 'https://www.esmplus.com/', 'site': 'https://www.esmplus.com/'},
    'auction': {'이름': '옥션', 'w': 860, 'max_h': 3000, 'mb': 10, 'fmt': 'JPG·PNG·GIF', 'thumb': [1000, 1000], 'verified': False,
                'note': '기본값 — ESM PLUS 공지·도움말에서 확인', 'guide': 'https://www.esmplus.com/', 'site': 'https://www.esmplus.com/'},
    '11st': {'이름': '11번가', 'w': 860, 'max_h': 3000, 'mb': 10, 'fmt': 'JPG·PNG·GIF', 'thumb': [1000, 1000], 'verified': False,
             'note': '기본값 — 셀러오피스 도움말에서 확인', 'guide': 'https://soffice.11st.co.kr/', 'site': 'https://soffice.11st.co.kr/'},
    'ably': {'이름': '에이블리', 'w': 860, 'max_h': 3000, 'mb': 10, 'fmt': 'JPG·PNG', 'thumb': [1000, 1000], 'verified': False,
             'note': '기본값 — 에이블리 파트너센터 안내에서 확인', 'guide': 'https://partners.a-bly.com/', 'site': 'https://partners.a-bly.com/'},
    'kurly': {'이름': '컬리', 'w': 860, 'max_h': 3000, 'mb': 10, 'fmt': 'JPG·PNG', 'thumb': [1000, 1000], 'verified': False,
              'note': '기본값 — 컬리 파트너스 안내에서 확인', 'guide': 'https://partners.kurly.com/', 'site': 'https://partners.kurly.com/'},
}

# ─────────────────────────────────────────── 장면 (상세페이지 한 장씩)
SCENES = [('hero', '메인 대표 이미지'), ('copy', '감성 광고 카피'), ('pain', '고객 고민 공감'), ('inconv', '기존 제품의 불편함'),
          ('solution', '우리 제품의 해결 방법'), ('adv1', '핵심 장점 1'), ('adv2', '핵심 장점 2'), ('adv3', '핵심 장점 3'), ('detail', '제품 디테일'),
          ('usage', '실제 사용·착용 장면'), ('options', '옵션·색상'), ('size', '사이즈·규격'), ('material', '소재·관리 방법'),
          ('notice', '상품정보제공고시'), ('closing', '브랜드 마무리')]
EXTRA_SCENES = [('thumb', '대표 이미지 1000×1000'), ('compare', '비교표'), ('adv4', '핵심 장점 4'), ('yoga_set', '요가: 상하의 세트'),
                ('yoga_waist', '요가: 허리·하이웨스트 라인'), ('yoga_sheer', '요가: 비침 테스트'), ('yoga_styling', '요가: 색상별 스타일링'),
                ('yoga_sizeguide', '요가: 사이즈별 착용 가이드'), ('yoga_fabric', '요가: 원단 촉감·신축성'), ('free', '빈 장면')]
SCENE_LABEL = dict(SCENES + EXTRA_SCENES)
YOGA_ORDER = ['hero', 'copy', 'pain', 'yoga_set', 'adv1', 'adv2', 'adv3', 'yoga_waist', 'yoga_fabric', 'yoga_sheer', 'usage', 'yoga_styling',
              'yoga_sizeguide', 'material', 'notice']   # 15장 (사이즈표·디테일·마무리는 + 장면으로 추가)

# ─────────────────────────────────────────── 디자인 유형 10 × 5 = 템플릿 50종
GROUPS = [
    ('premium', '프리미엄 브랜드 감성형', ['#1f1b16', '#efe7dc', '#b08d57'], ['Cormorant Garamond', 'Noto Serif KR']),
    ('yoga', '요가복·필라테스 패션형', ['#5b4636', '#f3ece4', '#c49a7a'], ['Gowun Batang', 'Noto Sans KR']),
    ('empathy', '고객 고민 공감형', ['#2b2b2b', '#fff6e9', '#ff7a45'], ['Do Hyeon', 'Noto Sans KR']),
    ('benefit', '제품 장점 강조형', ['#102a43', '#f0f4f8', '#2f80ed'], ['Black Han Sans', 'Noto Sans KR']),
    ('compare', '문제 해결·비교 분석형', ['#1b2631', '#eef2f3', '#16a085'], ['Gothic A1', 'IBM Plex Sans KR']),
    ('japan', '일본 잡지·미니멀형', ['#2e2a26', '#f7f4ef', '#8c7b6b'], ['Shippori Mincho', 'Zen Kaku Gothic New']),
    ('xhs', '중국 샤오홍슈 감성형', ['#3a2e39', '#fff1f3', '#ff4d6d'], ['Gaegu', 'Noto Sans KR']),
    ('living', '생활용품·수납용품형', ['#22313f', '#f4f7f6', '#3fa796'], ['Gowun Dodum', 'Noto Sans KR']),
    ('sports', '스포츠·보호대 기능성형', ['#0d0d0f', '#e9fbfa', '#22d3c5'], ['Black Han Sans', 'Gothic A1']),
    ('travel', '여행·차량·반려동물 용품형', ['#22333b', '#fdf8ee', '#f4a259'], ['Jua', 'Noto Sans KR']),
]
PALETTES = {   # 유형별 5가지 색 (글자, 바탕, 강조, 보조 바탕)
    'premium': [('#1f1b16', '#efe7dc', '#b08d57', '#ffffff'), ('#f5efe6', '#1c1a17', '#c9a96e', '#2a2723'), ('#2d2a26', '#f6f1ea', '#7d5a44', '#e8ddd0'),
                ('#141414', '#ffffff', '#141414', '#f2f2f2'), ('#3b2f2f', '#f4ece6', '#9e6b5a', '#ffffff')],
    'yoga': [('#5b4636', '#f3ece4', '#c49a7a', '#ffffff'), ('#4a3b33', '#f8f3ee', '#a47864', '#efe6dc'), ('#4d3a3a', '#fbf1f1', '#d4a5a5', '#ffffff'),
             ('#3f3a35', '#fffdf8', '#bfa58a', '#f2ebe1'), ('#5a4a42', '#efe9e4', '#8b6f5c', '#ffffff')],
    'empathy': [('#2b2b2b', '#fff6e9', '#ff7a45', '#ffffff'), ('#222222', '#ffffff', '#e63946', '#f1f1f1'), ('#1d3557', '#f1faee', '#e76f51', '#ffffff'),
                ('#333333', '#fef9ef', '#f4a261', '#fff1dc'), ('#2d3436', '#f5f6fa', '#6c5ce7', '#ffffff')],
    'benefit': [('#102a43', '#f0f4f8', '#2f80ed', '#ffffff'), ('#ffffff', '#0b1f3a', '#4cc9f0', '#13294b'), ('#1b1b1b', '#fffbea', '#ffb703', '#ffffff'),
                ('#0f3d3e', '#f1f8f6', '#0fa3b1', '#ffffff'), ('#222222', '#ffffff', '#ef476f', '#f6f6f6')],
    'compare': [('#1b2631', '#eef2f3', '#16a085', '#ffffff'), ('#1c1c1c', '#ffffff', '#2d6cdf', '#f2f5fa'), ('#2c3e50', '#fdfefe', '#e67e22', '#f4f6f7'),
                ('#263238', '#eceff1', '#00897b', '#ffffff'), ('#212529', '#f8f9fa', '#d6336c', '#ffffff')],
    'japan': [('#2e2a26', '#f7f4ef', '#8c7b6b', '#ffffff'), ('#222222', '#ffffff', '#b5651d', '#f5f1ea'), ('#3d3d3d', '#eeeae4', '#6b705c', '#ffffff'),
              ('#2f2f2f', '#fbfaf7', '#a5a58d', '#efede6'), ('#1e1e1e', '#f2eee9', '#cb997e', '#ffffff')],
    'xhs': [('#3a2e39', '#fff1f3', '#ff4d6d', '#ffffff'), ('#2d2d2d', '#fff8e7', '#ff8fab', '#ffffff'), ('#403d39', '#f6fff8', '#57cc99', '#ffffff'),
            ('#3c3c3c', '#f3f0ff', '#9d4edd', '#ffffff'), ('#4a4a4a', '#fff4e6', '#ff922b', '#ffffff')],
    'living': [('#22313f', '#f4f7f6', '#3fa796', '#ffffff'), ('#2f3e46', '#ffffff', '#52796f', '#eef3f1'), ('#333333', '#fdfcfa', '#e09f3e', '#f5efe3'),
               ('#1f2d3d', '#eef5ff', '#3a86ff', '#ffffff'), ('#3d3d3d', '#f7f7f2', '#8ab17d', '#ffffff')],
    'sports': [('#ffffff', '#0d0d0f', '#22d3c5', '#1a1a1e'), ('#ffffff', '#111827', '#f97316', '#1f2937'), ('#0b0b0b', '#f4f4f5', '#e11d48', '#ffffff'),
               ('#ffffff', '#0f172a', '#a3e635', '#1e293b'), ('#111111', '#ffffff', '#0ea5e9', '#f1f5f9')],
    'travel': [('#22333b', '#fdf8ee', '#f4a259', '#ffffff'), ('#264653', '#f1faee', '#2a9d8f', '#ffffff'), ('#3d405b', '#f4f1de', '#e07a5f', '#ffffff'),
               ('#1d3557', '#ffffff', '#457b9d', '#eaf4f4'), ('#4a4e69', '#fff9f0', '#9a8c98', '#ffffff')],
}
FONT_PAIRS = {
    'premium': [('Cormorant Garamond', 'Noto Serif KR'), ('Playfair Display', 'Nanum Myeongjo'), ('Noto Serif KR', 'Noto Sans KR'), ('Cinzel', 'Gowun Batang'), ('Bodoni Moda', 'Noto Serif KR')],
    'yoga': [('Gowun Batang', 'Noto Sans KR'), ('Noto Serif KR', 'Gowun Dodum'), ('Nanum Myeongjo', 'Noto Sans KR'), ('Italiana', 'Gowun Dodum'), ('Song Myung', 'Nanum Gothic')],
    'empathy': [('Do Hyeon', 'Noto Sans KR'), ('Jua', 'Nanum Gothic'), ('Black Han Sans', 'Noto Sans KR'), ('Nanum Pen Script', 'Gowun Dodum'), ('Gasoek One', 'Noto Sans KR')],
    'benefit': [('Black Han Sans', 'Noto Sans KR'), ('Do Hyeon', 'Gothic A1'), ('Gasoek One', 'IBM Plex Sans KR'), ('Noto Sans KR', 'Noto Sans KR'), ('Bagel Fat One', 'Nanum Gothic')],
    'compare': [('Gothic A1', 'IBM Plex Sans KR'), ('Noto Sans KR', 'Nanum Gothic'), ('Do Hyeon', 'Noto Sans KR'), ('IBM Plex Sans KR', 'Gothic A1'), ('Black Han Sans', 'Noto Sans KR')],
    'japan': [('Noto Serif KR', 'Noto Sans KR'), ('Gowun Batang', 'Gowun Dodum'), ('Nanum Myeongjo', 'Nanum Gothic'), ('Song Myung', 'Noto Sans KR'), ('Hahmlet', 'Gothic A1')],
    'xhs': [('Gaegu', 'Noto Sans KR'), ('Nanum Pen Script', 'Gowun Dodum'), ('Hi Melody', 'Noto Sans KR'), ('Cute Font', 'Nanum Gothic'), ('Gamja Flower', 'Gowun Dodum')],
    'living': [('Gowun Dodum', 'Noto Sans KR'), ('Sunflower', 'Nanum Gothic'), ('Noto Sans KR', 'Gothic A1'), ('Jua', 'Noto Sans KR'), ('Orbit', 'IBM Plex Sans KR')],
    'sports': [('Black Han Sans', 'Gothic A1'), ('Gasoek One', 'Noto Sans KR'), ('Do Hyeon', 'IBM Plex Sans KR'), ('Bagel Fat One', 'Gothic A1'), ('Black And White Picture', 'Noto Sans KR')],
    'travel': [('Jua', 'Noto Sans KR'), ('Gowun Dodum', 'Nanum Gothic'), ('Do Hyeon', 'Gowun Dodum'), ('Sunflower', 'Noto Sans KR'), ('Yeon Sung', 'Nanum Gothic')],
}
DECO = ['line', 'pill', 'frame', 'polaroid', 'badge', 'number', 'arch', 'tag', 'bubble', 'grid']
# 장면별 배치 방식 수 (studio.js 의 VARIANTS 와 같아야 함)
NVAR = {'hero': 6, 'copy': 4, 'pain': 4, 'inconv': 3, 'solution': 3, 'adv': 5, 'detail': 3, 'usage': 3, 'options': 3, 'size': 2, 'material': 2,
        'notice': 1, 'closing': 3, 'thumb': 2, 'compare': 2}
REC = {'premium': '화장품·향수·프리미엄 의류', 'yoga': '요가복·필라테스복·레깅스', 'empathy': '생활 불편 해결 상품 전반', 'benefit': '가전·기능성 생활용품',
       'compare': '비교 포인트가 분명한 상품 (공기청정기·수납 등)', 'japan': '의류·리빙·주방 소품', 'xhs': '패션잡화·뷰티·디저트', 'living': '수납·정리·주방·욕실',
       'sports': '보호대·운동화·스포츠 용품', 'travel': '여행·차량·반려동물 용품'}


def _templates():
    out = []
    for gi, (gid, gname, _pal, _f) in enumerate(GROUPS):
        for ti in range(5):
            var = {}
            for si, (k, n) in enumerate(sorted(NVAR.items())):
                var[k] = (gi * 3 + ti * (1 + si % 3) + si) % n
            tx, bg, ac, bg2 = PALETTES[gid][ti]
            ft, fb = FONT_PAIRS[gid][ti]
            out.append({'id': f'{gid}{ti + 1}', 'group': gid, 'group_name': gname, 'name': f'{gname} {ti + 1}',
                        'palette': {'tx': tx, 'bg': bg, 'ac': ac, 'bg2': bg2}, 'font_title': ft, 'font_body': fb,
                        'deco': DECO[(gi + ti * 3) % len(DECO)], 'var': var, 'yoga': gid == 'yoga', 'recommend': REC[gid],
                        'radius': [0, 12, 24, 999, 6][ti], 'align': ['center', 'left', 'center', 'left', 'center'][(gi + ti) % 5]})
    return out


TEMPLATES = _templates()
assert len(TEMPLATES) == 50

# ─────────────────────────────────────────── 레퍼런스 50종: 실제 수집(캔바 계정 26장) + 자체 제작 24종
REAL_REFS = [
    ('yoga_jacket_1', 'yoga', '요가 집업 자켓 + 부츠컷 팬츠 상세 (표지)', 'DAHcFeFw4zk', '연보라 큰 제목 · 점선 장식 소재 한 줄 · 둥근 테두리 액자 사진', '연보라 #9b7fd4 · 흰 바탕', '굵은 고딕 제목 + 작은 본문', '가운데 큰 액자 사진 1장', '위 제목 2줄 → 소재 한 줄 → 사진', '요가복·애슬레저'),
    ('sneaker_2', 'sports', '운동화 상세 (발이 편한 이유)', 'DAGgpaIjpB8', '사진 위 콜아웃 4개 + 오른쪽 검정 세로 제목', '검정·민트 #4fe3dc', '굵은 디스플레이 고딕', '큰 사진 + 오른쪽 검정 띠', '세로 제목 + 사진 위 선 콜아웃', '운동화·보호대'),
    ('sneaker_3', 'sports', '운동화 상세 (소재부터 다른)', 'DAGgpaIjpB8', '화살표 띠 + 기능 3칸 + 아래 사진 3장', '검정·민트', '굵은 고딕', '하단 3분할 사진', '기능명 민트 강조 3열', '스포츠 기능성 상품'),
    ('sneaker_4', 'sports', '운동화 상세 (제품 상세정보)', 'DAGgpaIjpB8', '색상 사진 띠 + 꺾쇠 라벨 정보 목록', '검정·민트·노랑 띠', '굵은 고딕', '가로 4장 사진 띠', '<색상> 라벨형 정보', '운동화·패션잡화'),
    ('bedding_1', 'empathy', '침구 상세 (표지)', 'DAHErglcdBw', '노랑 그라데이션 + 주황 초대형 제목', '노랑 #fdf3d7 · 주황 #f26a3d', '두꺼운 제목체', '아래 큰 사진', '작은 카피 위 · 큰 제목', '침구·생활 패브릭'),
    ('bedding_2', 'empathy', '침구 상세 (왜 ○○이어야 할까요?)', 'DAHErglcdBw', '질문형 제목 + 흰 알약 5줄', '연노랑 + 흰 알약', '고딕', '배경 사진 흐림', '질문 → 알약 목록', '고민 해결 상품'),
    ('bedding_3', 'benefit', '침구 상세 (패키지 구성)', 'DAHErglcdBw', '사진 위 주황 라벨 + 점·선 콜아웃', '흰 바탕 · 살구 라벨', '고딕', '큰 공간 사진', '라벨 콜아웃', '세트 구성 상품'),
    ('bedding_5', 'benefit', '침구 상세 (포인트 01)', 'DAHErglcdBw', '번호 동그라미 + 제목 + 둥근 사진 + 설명', '흰 바탕 · 살구 동그라미', '고딕', '둥근 모서리 사진', '번호 → 제목 → 사진 → 설명', '장점 나열형 전반'),
    ('bedding_7', 'premium', '침구 상세 (포인트 03)', 'DAHErglcdBw', '사진 위에 번호·제목을 얹은 감성 장면', '크림 톤', '고딕', '전면 사진', '사진 위 제목', '리빙 감성 상품'),
    ('bedding_9', 'compare', '침구 상세 (자주 묻는 질문)', 'DAHErglcdBw', 'Q 제목 + 연노랑 답 상자', '흰 바탕 · 올리브 상자', '고딕', '사진 없음', 'Q&A 3세트', '문의 많은 상품'),
    ('kids_1', 'japan', '아동복 상세 (표지)', 'DAGgowroG-c', '아치 선 + 얇은 제목 + 기울인 폴라로이드', '크림 #f7f3ee · 모브', '얇은 고딕', '폴라로이드 2장', '아치 안 제목', '아동복·감성 의류'),
    ('kids_2', 'japan', '아동복 상세 (컬러 라인업)', 'DAGgowroG-c', '폴라로이드 + 리본 라벨 색상명', '크림 · 모브', '얇은 고딕', '폴라로이드 3장 계단', '리본 라벨', '색상 많은 의류'),
    ('kids_3', 'japan', '아동복 상세 (갤러리·사이즈 차트)', 'DAGgowroG-c', '사진 콜라주 + 모브 헤더 사이즈표', '크림 · 모브 표 머리', '얇은 고딕', '콜라주 3장', '표 중심', '사이즈 중요한 의류'),
    ('kids_4', 'living', '아동복 상세 (배송·교환 안내)', 'DAGgowroG-c', '아이콘 2칸 + 테두리 박스 안내', '크림 · 모브', '얇은 고딕', '선 아이콘', '박스 안 목록', '안내 장면 공통'),
    ('airpurifier_1', 'benefit', '공기청정기 상세 (표지)', 'DAHEqdrxyp0', '작은 태그 + 큰 2줄 제목 + 설명 + 공간 사진', '연한 회청 #e9edf3 · 파랑 태그', '얇은 고딕 큰 제목', '아래 공간 사진', '왼쪽 정렬 텍스트 블록', '가전·생활가전'),
    ('downjacket_1', 'premium', '다운재킷 상세 (표지)', 'DAHEZnHdVco', '영문 세리프 큰 제목 + 하단 3칸 특징 띠', '눈 사진 · 짙은 회색 띠', '세리프 영문 + 고딕', '전면 사진', '사진 위 영문 제목 + 하단 3칸', '아우터·패션'),
    ('campingchair_1', 'empathy', '캠핑체어 상세 (표지)', 'DAHEqe9YUlU', '고민 질문 + 화살표 + 큰 숫자 1.2kg', '자연 사진 · 흰 글씨 · 빨간 배지', '명조풍', '전면 사진', '질문 → 숫자 → 해결 문장', '캠핑·아웃도어'),
    ('cosmetic_white_1', 'premium', '화장품 상세 (표지)', 'DAHEqeKpl8M', '오른쪽 정렬 질문형 제목 + 하단 특징 목록', '흰 회색 톤', '굵은 고딕', '제품 단독 사진', '오른쪽 정렬', '화장품·뷰티'),
    ('dining_1', 'japan', '식탁 상세 (표지)', 'DAHEu3DTdfw', '손글씨 작은 문구 + 영문 세리프 제목 + 선', '크림 · 갈색 #79431a', '세리프 영문 + 손글씨', '아래 큰 공간 사진', '가운데 정렬', '가구·인테리어'),
    ('dining_2', 'living', '식탁 상세 (Check Point)', 'DAHEu3DTdfw', '4칸 체크포인트 + 번호 + 선 아이콘', '베이지 · 갈색 번호', '고딕', '아이콘만', '2×2 격자', '장점 요약 장면'),
    ('lalana_bedding_1', 'premium', '이불 상세 (표지)', 'DAGgpfa8sFw', '굵은 영문 상·하 + 가운데 손글씨 곡선', '베이지 사진 · 흰 글씨', '두꺼운 영문 + 손글씨', '전면 사진', '위·아래 영문, 가운데 문구', '침구·패브릭'),
    ('protein_6', 'empathy', '보충제 상세 (공감 말풍선)', 'DAHEvP1hrNU', '해시태그 알약 + 말풍선 2개 + 빨간 큰 결론', '흰 바탕 · 빨강·검정', '두꺼운 제목체', '사진 없음', '말풍선 대화형', '공감형 전반 (효능 문구 주의)'),
    ('strawberry_1', 'xhs', '딸기 상세 (표지)', 'DAGgpff2gE4', '테두리 알약 + 빨간 큰 제목 + 설명', '크림 · 빨강', '굵은 고딕', '아래 큰 사진', '가운데 정렬', '과일·식품'),
    ('dumpling_1', 'travel', '만두 상세 (표지)', 'DAGgpbXZ9Wg', '장식 문양 제목 + 아치형 사진 + 하단 3칸 띠', '카키 · 갈색', '굵은 명조풍', '아치 사진', '제목 → 2줄 설명 → 사진', '식품·간식'),
    ('ampoule_1', 'premium', '수분 앰플 상세 (표지)', 'DAGfBrzjqq4', '영문 자간 넓은 띠 + 흰 큰 제목 + 갈색 알약', '살구 베이지 그라데이션', '고딕 + 영문 자간', '전면 연출 사진', '가운데 정렬 + 하단 설명 띠', '화장품'),
    ('overseas_ship_1', 'travel', '해외배송 안내', 'DAGmNor4kB0', '갈색 원 아이콘 8단계 흐름 + 안내 글', '크라프트 종이 · 갈색', '고딕', '아이콘', '단계 화살표 흐름', '구매대행 공통 안내'),
]
REF_SITES = [('캔바 템플릿', 'https://www.canva.com/templates/'), ('비핸스', 'https://www.behance.net/'), ('핀터레스트', 'https://www.pinterest.com/'),
             ('샤오홍슈', 'https://www.xiaohongshu.com/'), ('미리캔버스', 'https://www.miricanvas.com/'), ('쿠팡', 'https://www.coupang.com/'), ('1688', 'https://www.1688.com/')]


def references():
    out, per = [], {g[0]: 0 for g in GROUPS}
    for fid, gid, title, did, feat, color, font, img, txt, rec in REAL_REFS:
        per[gid] += 1
        out.append({'id': 'r_' + fid, 'kind': '실제 수집 (내 캔바)', 'group': gid, 'title': title, 'image': f'/static/design/refs/{fid}.jpg',
                    'source': f'https://www.canva.com/design/{did}/view', 'feature': feat, 'color': color, 'font': font,
                    'image_layout': img, 'text_layout': txt, 'recommend': rec, 'template': next(t['id'] for t in TEMPLATES if t['group'] == gid)})
    for gid, gname, _p, _f in GROUPS:   # 유형마다 5개가 되도록 자체 제작 레이아웃으로 채움
        tpls = [t for t in TEMPLATES if t['group'] == gid]
        i = 0
        while per[gid] < 5:
            t = tpls[i % 5]
            i += 1
            per[gid] += 1
            out.append({'id': 'r_self_' + t['id'] + str(i), 'kind': '자체 제작 레이아웃', 'group': gid, 'title': f"{t['name']} 레이아웃", 'image': '',
                        'source': '', 'feature': f"{gname} · 장식 '{t['deco']}' · 정렬 {t['align']}", 'color': ' · '.join(t['palette'].values()),
                        'font': f"{t['font_title']} / {t['font_body']}", 'image_layout': '템플릿 미리보기 참고', 'text_layout': '템플릿 미리보기 참고',
                        'recommend': t['recommend'], 'template': t['id']})
    order = [g[0] for g in GROUPS]
    out.sort(key=lambda r: (order.index(r['group']), r['kind'] != '실제 수집 (내 캔바)'))
    return out


# ─────────────────────────────────────────── 제품 장점 분석 (AI 없음 · 원문에 있는 것만)
# (찾을 말, 장점 제목, 설명, 고객 고민, 확인 필요 메모)
RULES = [
    (r'高腰|하이\s*웨이?스트|high\s*waist', '하이웨스트 디자인', '허리를 높게 감싸는 디자인이에요', '숙이거나 앉을 때 허리가 내려가는 불편함', ''),
    (r'套装|两件套|二件套|세트|set\b', '상하의 세트 구성', '상의와 하의를 한 번에 맞춰 입을 수 있어요', '위아래 따로 맞추기 번거로움', ''),
    (r'撞色|拼色|배색', '세련된 배색', '두 가지 이상의 색을 맞춘 배색 디자인이에요', '단조로운 운동복', ''),
    (r'交叉|裹身|交叉领|크로스|랩\s*디자인|wrap', '랩·교차 디자인', '교차되는 라인으로 상체 실루엣을 정돈해 보여요', '밋밋한 상의 핏', ''),
    (r'弹力|高弹|四面弹|伸缩|弹性|스판|신축|stretch', '신축성 있는 원단', '몸의 움직임을 따라 늘어나는 원단이에요', '동작할 때 당기거나 불편한 옷', ''),
    (r'裸感|亲肤|柔软|细腻|顺滑|부드러|soft', '부드러운 촉감', '피부에 닿는 느낌이 부드러운 원단이에요', '까슬한 원단', ''),
    (r'速干|快干|吸湿排汗|排汗|빠른\s*건조|속건', '땀 흡수·빠른 건조', '판매처 원단 표기 기준으로 흡습·속건 소재예요', '땀에 젖어 무거워지는 옷', '판매처 표기 — 실제 시험 결과 없으면 표현 주의'),
    (r'不透|防走光|不透光|비침\s*없|비침\s*방지', '비침 부담을 줄인 원단', '판매처가 비침이 적다고 표기한 원단이에요', '밝은 색 레깅스의 비침', '비침 테스트 사진으로 직접 확인 후 사용'),
    (r'收腹|提臀|塑形', '허리·힙 라인 정돈 패턴', '라인을 정돈해 보이도록 재단한 패턴이에요', '체형이 드러나는 부담', "'보정·교정' 같은 효능 표현은 쓰지 않기"),
    (r'口袋|포켓|pocket', '포켓 수납', '작은 소지품을 넣을 수 있는 포켓이 있어요', '휴대폰·열쇠 둘 곳이 없음', ''),
    (r'折叠|可折叠|접이식|폴딩', '접어서 보관', '접어서 작게 보관할 수 있어요', '자리를 많이 차지함', ''),
    (r'便携|轻便|휴대', '휴대 간편', '가지고 다니기 쉬운 크기·구조예요', '들고 다니기 번거로움', ''),
    (r'轻量|超轻|轻盈|경량|가벼', '가벼운 무게', '가볍게 쓰기 좋아요', '무거워서 손이 안 감', '무게 숫자는 실측·표기값만'),
    (r'收纳|置物|整理|수납|정리', '정리·수납', '물건을 나눠 정리할 수 있어요', '어수선한 공간', ''),
    (r'大容量|容量大|대용량', '넉넉한 용량', '많이 담을 수 있는 크기예요', '자주 넘쳐서 불편함', ''),
    (r'加厚|厚实|두꺼|두툼', '두툼한 두께', '두께감 있게 만들었어요', '얇아서 금방 망가짐', ''),
    (r'透气|网眼|통기', '통기성 있는 구조', '판매처 표기 기준 바람이 통하는 소재·구조예요', '답답하고 덥다', ''),
    (r'防滑|止滑|미끄럼', '미끄럼 방지 처리', '바닥·면에 미끄럼 방지 처리가 되어 있어요', '자꾸 미끄러짐', ''),
    (r'防水|泼水|방수|발수', '생활 방수 (판매처 표기)', '판매처 표기 기준 물에 강한 소재예요', '물에 젖으면 망가짐', '방수 등급이 없으면 "생활 방수" 정도로만'),
    (r'可调|调节|松紧|조절', '크기·길이 조절', '조절해서 맞춰 쓸 수 있어요', '사이즈가 안 맞음', ''),
    (r'免打孔|无痕|무타공|못\s*없이', '구멍 없이 설치', '벽에 구멍을 내지 않고 설치하는 방식이에요', '벽에 구멍 내기 부담', ''),
    (r'磁吸|磁铁|자석', '자석 부착', '자석으로 붙여 쓰는 구조예요', '고정이 번거로움', ''),
    (r'USB|充电|충전', 'USB 충전', '충전해서 쓰는 방식이에요', '건전지 교체 번거로움', ''),
    (r'护膝|护腕|护腰|护踝|护肘|보호대', '관절 부위 보호대 구조', '움직임이 많은 부위를 감싸는 구조예요', '운동 중 관절 부위가 신경 쓰임', "'통증 완화·치료' 표현 금지"),
    (r'宠物|猫|狗|반려|강아지|고양이', '반려동물용 설계', '반려동물이 쓰기 좋게 만든 제품이에요', '사람용을 대신 쓰는 불편', ''),
    (r'车载|汽车|车用|차량', '차량용', '차 안에서 쓰기 좋은 구조예요', '차 안 정리가 어려움', ''),
    (r'旅行|出行|여행', '여행용', '여행·외출에 챙기기 좋아요', '여행 짐이 많음', ''),
    (r'无缝|봉제선\s*없|seamless', '봉제선 없는 마감', '이음선이 적게 마감했어요', '봉제선이 피부에 닿는 불편', ''),
    (r'不锈钢|스테인리스|stainless', '스테인리스 소재', '판매처 표기 기준 스테인리스 소재예요', '녹이 잘 슬던 제품', ''),
    (r'硅胶|실리콘|silicone', '실리콘 소재', '판매처 표기 기준 실리콘 소재예요', '딱딱한 재질', ''),
]
FIBERS = {'聚酯纤维': '폴리에스터', '涤纶': '폴리에스터', '氨纶': '스판덱스', '锦纶': '나일론', '尼龙': '나일론', '棉': '면', '莫代尔': '모달', '粘纤': '레이온',
          '粘胶': '레이온', '天丝': '텐셀(라이오셀)', '腈纶': '아크릴', '羊毛': '울', '麻': '마', 'polyester': '폴리에스터', 'spandex': '스판덱스', 'nylon': '나일론'}
CAT_WORDS = [('요가복', r'瑜伽|普拉提|健身服|运动套装|요가|필라테스|레깅스|leggings|yoga'), ('보호대', r'护膝|护腕|护腰|护踝|보호대'),
             ('반려동물', r'宠物|猫|狗|반려|강아지|고양이'), ('차량', r'车载|汽车|차량'), ('여행', r'旅行|出行|여행'),
             ('수납', r'收纳|置物|整理|수납|정리'), ('주방', r'厨房|锅|碗|주방'), ('뷰티', r'化妆|护肤|面霜|精华|화장품|세럼')]
TARGETS = {'요가복': '요가·필라테스·홈트를 하는 20~50대 여성', '보호대': '운동·등산을 즐기는 분', '반려동물': '반려동물과 사는 분', '차량': '차를 자주 타는 분',
           '여행': '여행·캠핑을 자주 가는 분', '수납': '집 정리가 고민인 분', '주방': '요리를 자주 하는 분', '뷰티': '피부 관리에 관심 많은 분', '': '실용적인 물건을 찾는 분'}
GROUP_FOR = {'요가복': ['yoga', 'premium', 'japan'], '보호대': ['sports', 'benefit', 'compare'], '반려동물': ['travel', 'xhs', 'empathy'], '차량': ['travel', 'benefit', 'compare'],
             '여행': ['travel', 'living', 'xhs'], '수납': ['living', 'compare', 'benefit'], '주방': ['living', 'japan', 'benefit'], '뷰티': ['premium', 'xhs', 'japan'],
             '': ['benefit', 'empathy', 'compare']}


def materials(text):
    out = []
    for m in re.finditer(r'([一-鿿A-Za-z가-힣]{1,8})\s*[:：]?\s*(\d{1,3}(?:\.\d)?)\s*%', text or ''):
        name = m.group(1)
        ko = next((v for k, v in FIBERS.items() if k.lower() in name.lower()), name if re.search('[가-힣]', name) else '')
        if ko:
            out.append((ko, float(m.group(2))))
    seen, res = set(), []
    for k, v in out:
        if k not in seen:
            seen.add(k)
            res.append({'name': k, 'pct': v})
    return res


def analyze(d, product=None):
    """입력: url, number, title, desc(중국어 상세), keyword, category, photos → 분석 결과 (원문 근거 포함)."""
    p = product or {}
    title = str(d.get('title') or p.get('source_title') or '')
    desc = str(d.get('desc') or '')
    feats = str(p.get('features') or '')
    text = ' '.join([title, desc, feats, str(p.get('material') or ''), str(p.get('options') or '')])
    kw = str(d.get('keyword') or p.get('keyword') or '').strip()
    cat = next((c for c, rx in CAT_WORDS if re.search(rx, text + ' ' + kw + ' ' + str(p.get('category') or ''), re.I)), '')
    advs, pains, cautions = [], [], []
    for rx, t, dsc, pain, caution in RULES:
        m = re.search(rx, text, re.I)
        if m:
            advs.append({'title': t, 'desc': dsc, 'evidence': m.group(0)})
            pains.append(pain)
            if caution:
                cautions.append(f'{t}: {caution}')
    for f in [x.strip() for x in re.split(r'[,\n/·]', feats) if x.strip()]:   # 사장님이 직접 적은 특징
        if not any(f in a['title'] for a in advs):
            advs.append({'title': f[:16], 'desc': '', 'evidence': '상품 특징 입력'})
    mats = materials(text)
    if mats:
        advs.append({'title': '소재 ' + ' · '.join(f"{m['name']} {m['pct']:g}%" for m in mats[:3]), 'desc': '판매처 표기 혼용률이에요', 'evidence': '혼용률 표기'})
    advs = advs[:5]
    name_kw = kw or (re.sub(r'[^\w가-힣 ]', ' ', title)[:20].strip() if re.search('[가-힣]', title) else '')
    target = TARGETS.get(cat, TARGETS[''])
    groups = GROUP_FOR.get(cat, GROUP_FOR[''])
    rec_t = [t['id'] for g in groups for t in TEMPLATES if t['group'] == g][:6]
    main = (advs[0]['title'] + '으로 완성하는 ' + (name_kw or '데일리 아이템')) if advs else (name_kw or '상품명을 입력하세요')
    if cat == '요가복':
        main = (advs[0]['title'] if advs else '편안한 핏') + ', 매일 입고 싶은 ' + (name_kw or '요가복')
    words = [w for a in advs for w in re.findall(r'[가-힣]{2,}', a['title'])][:8]
    longtail = list(dict.fromkeys([f'{name_kw} {w}'.strip() for w in words] + ([f'{name_kw} {target.split()[0]}'] if name_kw else [])))[:12]
    cname = ' '.join(dict.fromkeys(([name_kw] if name_kw else []) + [a['title'] for a in advs[:2] if len(a['title']) <= 10]))[:50]
    reasons = [f"{a['title']} — {a['desc'] or '상품 정보에서 확인'}" for a in advs[:3]]
    diffs = [f"{a['title']} (원문 근거: {a['evidence']})" for a in advs[:3]]
    if not advs:
        cautions.append('원문에서 장점을 찾지 못했어요 → 중국어 상세설명을 붙여 넣거나 상품 특징을 직접 적어 주세요.')
    return {'category': cat or '일반', 'keyword': name_kw, 'advantages': advs, 'differentiators': diffs, 'pains': list(dict.fromkeys(pains))[:4],
            'reasons': reasons, 'target': target, 'templates': rec_t, 'main_copy': main[:30],
            'sub_copy': (advs[1]['title'] + ' · ' + advs[2]['title']) if len(advs) >= 3 else target,
            'adv_copy': [{'title': a['title'], 'desc': a['desc']} for a in advs], 'coupang_name': cname, 'longtail': longtail,
            'materials': mats, 'cautions': cautions, 'source': {'url': d.get('url') or p.get('source_url') or '', 'number': d.get('number') or ''},
            'how': '규칙 분석 (AI 토큰 0) — 원문에 있는 말만 사용'}


# ─────────────────────────────────────────── 프로젝트 저장
def _dir():
    d = Path(STORE['dir'])
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_id(pid):
    if not re.fullmatch(r'[a-z0-9]{6,20}', str(pid or '')):
        raise ValueError('잘못된 프로젝트 번호')
    return pid


def list_projects(product_id=None):
    out = []
    for f in sorted(_dir().glob('*.json'), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            j = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if product_id and str(j.get('product_id')) != str(product_id):
            continue
        out.append({k: j.get(k) for k in ('id', 'name', 'product_id', 'kind', 'template_id', 'updated', 'platform')} | {
            'scenes': len(j.get('scenes') or []), 'thumb': ((j.get('scenes') or [{}])[0] or {}).get('thumb', '')})
    return out


def get_project(pid):
    f = _dir() / f'{_safe_id(pid)}.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else None


def save_project(j):
    j['id'] = _safe_id(j.get('id'))
    j['updated'] = time.strftime('%Y-%m-%d %H:%M:%S')
    data = json.dumps(j, ensure_ascii=False)
    if len(data) > 40 * 1024 * 1024:
        raise ValueError('프로젝트가 너무 커요 (사진은 업로드 파일로 넣어 주세요)')
    with _lock:
        f = _dir() / f"{j['id']}.json"
        tmp = f.with_suffix('.tmp')
        tmp.write_text(data, encoding='utf-8')
        os.replace(tmp, f)
    return j


def new_project(name, product_id=None, kind='신규', template_id='', width=860):
    return save_project({'id': uuid.uuid4().hex[:12], 'name': name or '새 상세페이지', 'product_id': product_id, 'kind': kind if kind in ('신규', '기존 판매', '템플릿') else '신규',
                         'template_id': template_id, 'platform': 'coupang', 'width': int(width or 860), 'thumb_size': [1000, 1000],
                         'scenes': [], 'assets': [], 'analysis': None, 'created': time.strftime('%Y-%m-%d %H:%M:%S')})


def delete_project(pid):
    f = _dir() / f'{_safe_id(pid)}.json'
    if f.exists():
        f.unlink()


def duplicate_project(pid, kind=None):
    j = get_project(pid)
    if not j:
        raise ValueError('프로젝트 없음')
    j = dict(j, id=uuid.uuid4().hex[:12], name=j['name'] + ' (복사)')
    if kind:
        j['kind'] = kind
    return save_project(j)


# ─────────────────────────────────────────── 파일 (업로드 · 외부 사진 · 결과)
def media_dir(*parts):
    d = Path(STORE['media']).joinpath('design', *parts)
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_upload(project_id, filename, data):
    ext = Path(filename or 'a.jpg').suffix.lower()
    if ext not in ('.jpg', '.jpeg', '.png', '.webp', '.gif'):
        raise ValueError(f'{filename}: JPG·PNG·WEBP·GIF만 올릴 수 있어요')
    if len(data) > 25 * 1024 * 1024:
        raise ValueError(f'{filename}: 25MB 이하만')
    from PIL import Image
    im = Image.open(io.BytesIO(data))
    im.load()
    name = uuid.uuid4().hex[:10] + ('.png' if im.mode in ('RGBA', 'LA', 'P') else '.jpg')
    out = media_dir('up', _safe_id(project_id)) / name
    if name.endswith('.png'):
        im.save(out, 'PNG')
    else:
        im.convert('RGB').save(out, 'JPEG', quality=92)
    return {'url': f'/design/file/up/{project_id}/{name}', 'name': Path(filename).name, 'w': im.width, 'h': im.height}


def file_path(rel):
    base = media_dir().resolve()
    p = (base / rel).resolve()
    if base not in p.parents or not p.is_file():
        return None
    return p


def fetch_remote(url, get=requests.get):
    """외부 사진(1688 등)을 같은 주소로 가져와 캔버스에서 내려받기가 되도록 (내 PC에 캐시)."""
    import hashlib
    if not re.match(r'^https?://', url or ''):
        raise ValueError('http 주소만')
    h = hashlib.sha1(url.encode()).hexdigest()[:20]
    d = media_dir('cache')
    for f in d.glob(h + '.*'):
        return f
    r = get(url, timeout=25, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://detail.1688.com/'})
    r.raise_for_status()
    ct = r.headers.get('content-type', '')
    if not ct.startswith('image/'):
        raise ValueError('이미지가 아니에요')
    f = d / (h + {'image/png': '.png', 'image/webp': '.webp', 'image/gif': '.gif'}.get(ct.split(';')[0], '.jpg'))
    f.write_bytes(r.content)
    return f


def save_outputs(project_id, files):
    """편집기에서 만든 이미지(dataURL)를 내 PC에 저장 → 반환 [경로]."""
    d = media_dir('out', _safe_id(project_id))
    out = []
    for i, f in enumerate(files):
        m = re.match(r'^data:image/(png|jpeg);base64,(.+)$', f.get('data') or '', re.S)
        if not m:
            continue
        ext = 'png' if m.group(1) == 'png' else 'jpg'
        name = re.sub(r'[^\w가-힣.\-]+', '_', f.get('name') or f'scene_{i + 1:02d}')[:60]
        if not name.endswith('.' + ext):
            name += '.' + ext
        p = d / name
        p.write_bytes(base64.b64decode(m.group(2)))
        out.append(p)
    return out


def check_links(get=requests.get):
    res = {}
    urls = {v['guide'] for v in PLATFORMS.values()} | {v['site'] for v in PLATFORMS.values()} | {u for _, u in REF_SITES}
    for u in urls:
        try:
            r = get(u, timeout=8, headers={'User-Agent': 'Mozilla/5.0'}, allow_redirects=True)
            res[u] = r.status_code < 500
        except Exception:  # noqa: BLE001
            res[u] = False
    return res


FEATURES = [   # (기능, 상태, 설명) — '작동' / 'API 필요' / '설치 필요' / '외부 연결'
    ('템플릿 50종 · 장면 자동 구성(12~18장)', '작동', '상품 정보·분석 결과로 장면을 만들고 바로 편집'),
    ('캔바식 편집 (선택·이동·크기·회전·글자·도형·표)', '작동', '브라우저 안에서 동작 · 실행 취소/다시 실행 · 자동 저장'),
    ('폰트 100종', '작동 (인터넷 필요)', '구글 무료 글꼴을 불러와요 · 한글 미지원 글꼴은 경고'),
    ('제품 장점 분석 (규칙)', '작동', 'AI 없이 원문에서 확인된 장점만 · 토큰 0'),
    ('제품 장점 분석 (AI로 다듬기)', 'API 필요', 'AI 작업 탭에 저장한 Claude·GPT·Gemini 키 사용 (유료)'),
    ('누끼 (배경 지우기)', '설치 필요', 'rembg 설치 시 내 PC에서 처리 (무료)'),
    ('장면별 PNG·JPG · ZIP · 세로 연결 · 쇼핑몰 규격 분할', '작동', '내 PC로 바로 다운로드'),
    ('프로그램 상품에 상세 연결', '작동', '만든 JPG를 상품의 상세페이지로 연결 → 쿠팡 등록 화면에서 사용'),
    ('Canva 직접 편집 연동', '외부 연결', '캔바 공개 API 자동 편집은 기업용 → [캔바에서 열기] + 캔바에서 받은 이미지 올리기'),
    ('1688·차이나꾹 주소 자동 수집', '외부 연결', '로그인·보안문자 때문에 자동 수집 대신 AI 작업 탭(크롬 조작)·확장 [쇼핑몰로] 사용'),
]


# ─────────────────────────────────────────── 📸 사진만 넣으면 → AI(GPT·Claude·Gemini)가 사진을 보고 장점·문구 (API 사용)
VISION_PROMPT = """너는 쿠팡 상세페이지 기획자야. 상품 사진을 보고 JSON 하나만 출력해. 한국어.
규칙(쿠팡 기준): 사진에서 실제로 보이는 것과 사장님 메모에 적힌 것만 써. 효능·치료·인증·KC·특허·최고·1위·최저가·할인·숫자 스펙(사진·메모에 없는 것)·다른 브랜드 이름 금지.
비침·방수·소재 혼용률처럼 사진으로 확인할 수 없는 것은 cautions 에 '확인 필요'로만 적어.
형식:
{"keyword":"대표 키워드(예: 요가복 세트)","category":"요가복|생활용품|보호대|반려동물|차량|여행|수납|주방|뷰티|일반","target":"주요 고객층",
 "main_copy":"메인 광고 문구 20자 안팎","sub_copy":"보조 문구 30자 안팎",
 "advantages":[{"title":"장점 14자 이내","desc":"설명 32자 이내","evidence":"사진 n번에서 보이는 것"}],
 "pains":["고객 고민 3개"],"reasons":["구매 이유 3개"],"colors":["사진에 보이는 색상"],"coupang_name":"쿠팡 상품명 50자 이내 (키워드 앞쪽)",
 "longtail":["롱테일 검색어 8~12개"],"cautions":["확인 필요한 것"]}"""


def _img_parts(paths, max_n=6, side=1024):
    from PIL import Image
    out = []
    for p in paths[:max_n]:
        try:
            im = Image.open(p).convert('RGB')
            im.thumbnail((side, side))
            buf = io.BytesIO()
            im.save(buf, 'JPEG', quality=82)
            out.append(base64.b64encode(buf.getvalue()).decode())
        except Exception:  # noqa: BLE001 — 깨진 사진은 건너뜀
            pass
    return out


def vision_copy(provider, key, model, paths, memo='', post=requests.post):
    """사진(내 PC 경로) → AI가 본 장점·문구 dict. 반환 (dict, 설명)."""
    imgs = _img_parts(paths)
    if not imgs:
        raise ValueError('읽을 수 있는 사진이 없어요')
    text = VISION_PROMPT + ('\n\n사장님 메모(사실): ' + memo[:1500] if memo else '')
    if provider == 'openai':
        body = {'model': model, 'messages': [{'role': 'user', 'content': [{'type': 'text', 'text': text}] + [
            {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + b}} for b in imgs]}]}
        r = post(os.environ.get('SHOP_AGENT_OPENAI_URL') or 'https://api.openai.com/v1/chat/completions', json=body, headers={'Authorization': 'Bearer ' + key}, timeout=180)
        if r.status_code >= 400:
            raise RuntimeError(f'GPT 오류 {r.status_code}: {r.text[:300]}')
        out = r.json()['choices'][0]['message'].get('content') or ''
    elif provider == 'claude':
        body = {'model': model, 'max_tokens': 2000, 'messages': [{'role': 'user', 'content': [
            {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg', 'data': b}} for b in imgs] + [{'type': 'text', 'text': text}]}]}
        r = post(os.environ.get('SHOP_AGENT_CLAUDE_URL') or 'https://api.anthropic.com/v1/messages', json=body,
                 headers={'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'}, timeout=180)
        if r.status_code >= 400:
            raise RuntimeError(f'Claude 오류 {r.status_code}: {r.text[:300]}')
        out = ''.join(b.get('text', '') for b in r.json().get('content') or [])
    elif provider == 'ollama':   # v121 내 PC 무료 AI: 사진을 볼 수 있는 모델일 때만 (아니면 규칙 분석으로 넘어감)
        from . import agent as _ag
        if not any(v in model.lower() for v in _ag.OLLAMA_VISION):
            raise ValueError(f'무료 AI 모델 {model}은 사진을 볼 수 없어요 (사진용: qwen2.5vl:7b 등)')
        r = post(_ag.OLLAMA['url'] + '/api/chat', json={'model': model, 'stream': False, 'options': {'num_ctx': 8192, 'temperature': 0.2},
                 'messages': [{'role': 'user', 'content': text, 'images': imgs}]}, timeout=600)
        if r.status_code >= 400:
            raise RuntimeError(f'무료 AI 오류 {r.status_code}: {r.text[:300]}')
        out = re.sub(r'<think>.*?</think>', '', (r.json().get('message') or {}).get('content') or '', flags=re.S)
    else:
        body = {'contents': [{'role': 'user', 'parts': [{'text': text}] + [{'inlineData': {'mimeType': 'image/jpeg', 'data': b}} for b in imgs]}]}
        r = post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent', json=body, headers={'x-goog-api-key': key}, timeout=180)
        if r.status_code >= 400:
            raise RuntimeError(f'Gemini 오류 {r.status_code}: {r.text[:300]}')
        out = ''.join(p.get('text', '') for p in ((r.json().get('candidates') or [{}])[0].get('content') or {}).get('parts') or [] if not p.get('thought'))
    m = re.search(r'\{[\s\S]*\}', out)
    if not m:
        raise RuntimeError('AI 답에서 JSON을 찾지 못했어요')
    return json.loads(m.group(0)), len(imgs)


def from_vision(v, n_imgs, provider_name):
    """AI 결과 → 분석(analyze)과 같은 모양 + 쿠팡 기준 금지 표현 제거."""
    from .coupang_std import clean_text as ok
    advs = [{'title': ok(a.get('title'))[:16], 'desc': ok(a.get('desc'))[:40], 'evidence': str(a.get('evidence') or '사진')[:40]}
            for a in (v.get('advantages') or []) if isinstance(a, dict) and ok(a.get('title'))][:5]
    cat = str(v.get('category') or '')
    cat = cat if cat in TARGETS else ''
    groups = GROUP_FOR.get(cat, GROUP_FOR[''])
    return {'category': cat or '일반', 'keyword': ok(v.get('keyword'))[:30], 'advantages': advs, 'adv_copy': [{'title': a['title'], 'desc': a['desc']} for a in advs],
            'differentiators': [f"{a['title']} ({a['evidence']})" for a in advs[:3]], 'pains': [ok(x) for x in (v.get('pains') or []) if ok(x)][:4],
            'reasons': [ok(x) for x in (v.get('reasons') or []) if ok(x)][:4], 'target': ok(v.get('target')) or TARGETS.get(cat, TARGETS['']),
            'templates': [t['id'] for g in groups for t in TEMPLATES if t['group'] == g][:6], 'main_copy': ok(v.get('main_copy'))[:30],
            'sub_copy': ok(v.get('sub_copy'))[:40], 'coupang_name': ok(v.get('coupang_name'))[:50], 'longtail': [ok(x) for x in (v.get('longtail') or []) if ok(x)][:12],
            'colors': [ok(x) for x in (v.get('colors') or []) if ok(x)][:6], 'materials': [],
            'cautions': [str(x)[:80] for x in (v.get('cautions') or [])][:6], 'source': {},
            'how': f'{provider_name}가 사진 {n_imgs}장을 보고 작성 (API 1회) · 쿠팡 금지 표현은 자동 삭제'}
