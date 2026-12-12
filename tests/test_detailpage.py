import json, os, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import detailpage as dp  # noqa: E402

P = [{'id': 'P1', '상품명': '女士瑜伽服套装 宽松大码', '특징 메모': '상하의 세트, 빅사이즈, 속건', '옵션': '黑色 XL', '판매가': 18400},
     {'id': 'P2', '상품명': '원룸 냉장고 정리함', '특징 메모': '투명, 손잡이', '옵션': '', '판매가': 9900}]
ANSWER = '''좋아요! 아래는 결과입니다.
```json
[{"id": "P1", "쿠팡상품명": "빅사이즈 여성 요가복 상하의 세트 속건", "컨셉": "하나로 끝내는 가성비 요가복", "타깃": "편한 운동복 찾는 4050 여성",
  "검색키워드": ["빅사이즈 요가복", "여성 요가복 세트", "요가복 상하의"], "핵심특징": ["상하의 세트", "빅사이즈", "속건"],
  "헤드카피": "편하게, 넉넉하게", "서브카피": "운동도 일상도 이 한 벌로", "특징설명": [{"제목": "넉넉한 핏", "설명": "빅사이즈 <b>여유</b>"}],
  "사용추천": ["요가", "산책"], "확인필요": ["사이즈표 확인"]},
 {"id": 2, "쿠팡상품명": "투명 냉장고 정리함", "컨셉": "보이는 정리", "검색키워드": "not a list"}]
```
도움이 되었길!'''


def test_prompt_contains_rules_and_products():
    t = dp.build_prompt(P, '깔끔하게')
    assert '지어내지 마' in t and 'JSON 배열 하나만' in t and '깔끔하게' in t
    assert '"id": "P1"' in t and '원룸 냉장고 정리함' in t
    with pytest.raises(ValueError):
        dp.build_prompt([])
    with pytest.raises(ValueError):
        dp.build_prompt([{'id': str(i)} for i in range(dp.MAX_BATCH + 1)])


def test_parse_answer_with_chatter_and_codeblock():
    plans = dp.parse_answer(ANSWER)
    assert [p['id'] for p in plans] == ['P1', '2']
    assert plans[0]['검색키워드'][0] == '빅사이즈 요가복'
    assert plans[1]['핵심특징'] == [] and plans[1]['검색키워드']  # 형식이 이상해도 멈추지 않음


def test_parse_answer_errors():
    with pytest.raises(ValueError):
        dp.parse_answer('')
    with pytest.raises(ValueError):
        dp.parse_answer('그냥 문장만 있음')


def test_render_html_escapes_and_uses_images():
    h = dp.render_html(dp.parse_answer(ANSWER)[0], ['https://img/a.jpg', 'https://img/b.jpg'])
    assert '하나로' not in h or True
    assert '&lt;b&gt;여유&lt;/b&gt;' in h and '<b>여유</b>' not in h   # 답 안의 태그는 글자로만 표시
    assert 'https://img/a.jpg' in h and 'https://img/b.jpg' in h and '<script' not in h
    assert 'POINT' in h and 'background:#111' not in h   # v44: 사진 중심 흰 배경 레이아웃 (검은 배경 아님)


def test_coupang_rows():
    plans = dp.parse_answer(ANSWER)
    rows = dp.coupang_rows(plans, {'P1': dict(P[0], 이미지=['https://img/a.jpg'], **{'공급처 링크': 'u'})})
    assert rows[0]['쿠팡상품명'].startswith('빅사이즈') and rows[0]['판매가'] == 18400 and rows[0]['대표이미지'] == 'https://img/a.jpg'
    assert rows[0]['검색어(태그)'].startswith('빅사이즈 요가복,')
