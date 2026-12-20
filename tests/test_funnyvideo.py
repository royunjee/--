"""v122 😂 웃긴 영상 공장 시험 — 장면표 읽기·컷 계산·무료 AI 연결·(FFmpeg 있으면) 실제 영상·웹 흐름."""
import json
import socket
import threading
import time

import pytest
import requests
from PIL import Image

from shop2 import agent as ag
from shop2 import db
from shop2 import funnyvideo as fv
from shop2 import video as vs

PLAN = """좋아요! 장면표입니다.
**장면 1**
1. 사진: 귀금속 가게 진열장 속 딸기 한 팩
- 자막: 보석상 신상 입고. 품목은… 딸기
- 자막: 다이아몬드 아닙니다. 딸기입니다.
장면 2
사진: 마트에서 가격표 보고 놀란 손님
자막 1: "가격표 보고 3초간 일시정지"
자막 2: (지갑도 같이 놀랐습니다)
장면 3
사진: 겨울 비닐하우스
자막: 과일쉼표였습니다"""


def test_parse_plan_lines_and_json():
    sc = fv.parse_plan(PLAN)
    assert [len(s['caps']) for s in sc] == [2, 2, 1]
    assert sc[1]['caps'] == ['가격표 보고 3초간 일시정지', '지갑도 같이 놀랐습니다']
    assert sc[0]['photo'] == '귀금속 가게 진열장 속 딸기 한 팩'
    j = fv.parse_plan('```json\n[{"photo":"a","caps":["x","y"]},{"사진":"b","자막":"z"}]\n```')
    assert j == [{'photo': 'a', 'caps': ['x', 'y']}, {'photo': 'b', 'caps': ['z']}]
    assert fv.parse_plan('아무 형식 없음') == []
    assert fv.parse_plan(fv.plan_text(sc)) == sc          # 저장한 장면표를 다시 읽어도 같음


def test_request_and_prompts():
    t = fv.request_text('금값 딸기', 30, '과일쉼표')
    assert '장면 30개' in t and '금값 딸기' in t and '지어낸 숫자' in t and '과일쉼표' in t
    p = fv.photo_prompts(fv.parse_plan(PLAN))
    assert p[0].startswith('01. 실제 사진') and '워터마크 없이' in p[0] and p[0].endswith('딸기 한 팩')


def test_cuts_and_seconds(tmp_path):
    job = fv.new_job(tmp_path, '딸기', minutes=8, brand='과일쉼표')
    job['scenes'] = [{'photo': f'p{i}', 'caps': ['a', 'b']} for i in range(25)]
    cl = fv.cuts(job, 25)
    assert len(cl) == 50 and cl[0][1] == 'W' and cl[2][0] == 1
    sec, note = fv.cut_seconds(job, len(cl))
    assert sec == 9.6 and not note
    sec, note = fv.cut_seconds(job, 20)                      # 컷이 적으면 10초로 막고 안내
    assert sec == fv.MAX_CUT and '장면을 늘려' in note
    assert {c[0] for c in fv.cuts(job, 3)} == {0, 1, 2}         # 사진이 적으면 돌려 씀
    assert fv.new_job(tmp_path, 'x', minutes=99)['minutes'] == 15.0


def test_make_plan_free_ai_only(tmp_path, monkeypatch):
    c = db.connect(tmp_path / 't.sqlite3')
    monkeypatch.setitem(ag.OLLAMA, '_seen', (0.0, None))
    monkeypatch.setitem(ag.GET, 'fn', lambda url, **k: type('R', (), {'json': lambda s: {'models': [{'name': 'qwen3:8b'}]}, 'status_code': 200})())
    db.set_setting(c, 'agent', {'provider': 'ollama', 'ollama_model': 'qwen3:8b'})
    sc, why = fv.make_plan(c, '딸기', 3, caller=lambda *a: {'text': '<think>음</think>' + PLAN})
    assert len(sc) == 3 and '무료' in why
    sc, why = fv.make_plan(c, '딸기', 3, caller=lambda *a: {'text': '모르겠어요'})
    assert sc == [] and 'Gemini 웹' in why
    db.set_setting(c, 'agent', {'provider': 'claude'})
    sc, why = fv.make_plan(c, '딸기', 3, caller=lambda *a: pytest.fail('유료 AI는 부르면 안 돼요'))
    assert sc == [] and '유료' in why


def _photos(d, n):
    d.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        Image.new('RGB', (1344, 768), (200, 40 + i * 40, 60)).save(d / f'{i + 1}.png')


@pytest.mark.skipif(not (vs.find_ffmpeg() and vs.find_font()), reason='FFmpeg·한글 글꼴 없음')
def test_build_real_video(tmp_path):
    job = fv.new_job(tmp_path, '딸기', minutes=1, ratio='shorts', brand='과일쉼표')
    job['scenes'] = fv.parse_plan(PLAN)
    fv.save_job(tmp_path, job)
    _photos(tmp_path / job['id'] / 'img', 2)
    r = fv.build(tmp_path, job['id'], vs.find_ffmpeg(), vs.find_font())
    assert r['ok'] and '5컷' in r['message'], r
    info = vs.probe(vs.find_ffmpeg(), r['path'])
    assert info is not None
    assert fv.status(tmp_path, job['id'])['state'] == 'done'
    assert (tmp_path / job['id'] / '장면표.txt').read_text(encoding='utf-8').count('자막:') == 5
    assert not (tmp_path / job['id'] / 'work').exists()


def test_build_needs_inputs(tmp_path):
    job = fv.new_job(tmp_path, '딸기')
    assert '장면표' in fv.build(tmp_path, job['id'], 'ffmpeg', 'f')['message']
    job['scenes'] = fv.parse_plan(PLAN)
    fv.save_job(tmp_path, job)
    assert '사진' in fv.build(tmp_path, job['id'], 'ffmpeg', 'f')['message']
    _photos(tmp_path / job['id'] / 'img', 1)
    assert 'FFmpeg' in fv.build(tmp_path, job['id'], None, 'f')['message']


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv('SHOP2_DB', str(tmp_path / 'web.db'))
    monkeypatch.setenv('SHOP2_MEDIA', str(tmp_path / 'media'))
    monkeypatch.setenv('SHOP_NO_AUTOSHORTS', '1')
    import importlib
    import uvicorn
    import shop2.web as web
    web = importlib.reload(web)
    s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
    srv = uvicorn.Server(uvicorn.Config(web.app, host='127.0.0.1', port=port, log_level='warning'))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.1)
    yield f'http://127.0.0.1:{port}', web
    srv.should_exit = True
    t.join(5)


def test_web_flow(server, tmp_path):
    url, web = server
    r = requests.get(url + '/funny-video')
    assert r.status_code == 200 and '웃긴 영상 공장' in r.text and '① 무엇에 대한' in r.text
    r = requests.post(url + '/funny-video/new', data={'topic': ''}, allow_redirects=False)
    assert '/funny-video?msg=' in r.headers['location']
    r = requests.post(url + '/funny-video/new', data={'topic': '금값 딸기', 'minutes': '1', 'scenes': '3', 'ratio': 'wide', 'brand': '과일쉼표'}, allow_redirects=False)
    loc = r.headers['location']
    jid = loc.split('job=')[1].split('&')[0]
    r = requests.get(url + f'/funny-video?job={jid}')
    assert '요청문 복사' in r.text and '장면 3개' in r.text
    r = requests.post(url + f'/funny-video/{jid}/plan', data={'plan': '엉망'}, allow_redirects=True)
    assert '못 읽었어요' in r.text
    r = requests.post(url + f'/funny-video/{jid}/plan', data={'plan': PLAN}, allow_redirects=True)
    assert '사진 주문서' in r.text and '01. 실제 사진' in r.text
    _photos(tmp_path / 'p', 2)
    files = [('files', (f'{i}.png', open(tmp_path / 'p' / f'{i}.png', 'rb'), 'image/png')) for i in (1, 2)] + [('files', ('x.txt', b'no', 'text/plain'))]
    r = requests.post(url + f'/funny-video/{jid}/images', files=files, allow_redirects=True)
    assert '사진 2장을 올렸어요' in r.text and '돌려 써요' in r.text
    assert requests.get(url + f'/funny-video/file/{jid}/001.png').status_code == 200
    assert requests.get(url + f'/funny-video/file/{jid}/job.json').status_code == 404     # 작업 파일은 안 내보냄
    r = requests.post(url + f'/funny-video/{jid}/settings', data={'minutes': '1', 'brand': '쉼표', 'blur_mark': '1'}, allow_redirects=True)
    assert '저장했어요' in r.text and fv.load_job(web.FV_DIR, jid)['brand'] == '쉼표'
    r = requests.post(url + f'/funny-video/{jid}/seo', allow_redirects=True)
    assert '업로드 글을 만들었어요' in r.text and '롱테일 키워드 후보' in r.text and '인스타그램 캡션' in r.text
    assert '틱톡' in requests.get(url + f'/funny-video/file/{jid}/업로드_글.txt').text
    if not (vs.find_ffmpeg() and vs.find_font()):
        return
    assert requests.post(url + f'/api/funny-video/{jid}/render').json()['ok']
    for _ in range(240):
        st = requests.get(url + f'/api/funny-video/{jid}/status').json()
        if st['state'] in ('done', 'error'):
            break
        time.sleep(0.5)
    assert st['state'] == 'done', st
    r = requests.get(url + f'/funny-video/file/{jid}/video.mp4')
    assert r.status_code == 200 and r.content[4:8] == b'ftyp'
    assert '🎬' in requests.get(url + '/funny-video').text


def _job(tmp_path):
    job = fv.new_job(tmp_path, '금값 딸기, 왜 이렇게 비쌀까?', minutes=8, brand='과일쉼표')
    caps = [['보석상 신상 입고. 품목은… 딸기', '다이아몬드 아닙니다'], ['겨울 딸기는 비닐하우스 출신', '난방비가 녹아 있어요'],
            ['하나, 모양 아쉬운 못난이 딸기도 맛은 그대로', '둘, 마트 할인 시간 노리기'], ['비싼 딸기만 좋은 건 아니에요', '딸기 보관은 냉장'],
            ['셋, 직거래도 비교', '과일쉼표였습니다']] * 3
    job['scenes'] = [{'photo': f'딸기 장면 {i}', 'caps': c} for i, c in enumerate(caps)]
    return job


def test_seo_rules_no_ai(tmp_path, monkeypatch):
    import naver_ad as nad
    monkeypatch.setattr(nad, 'credentials', lambda *a, **k: None)
    job = _job(tmp_path)
    s = fv.seo(None, job, 15)
    assert s['main'] == '딸기' and s['longtail'][:2] == ['딸기', '금값 딸기']
    assert '딸기 고르는 법' in s['longtail'] and '못난이 딸기' in s['longtail'] and '비싼 딸기' in s['longtail']
    assert not any(k in s['longtail'] for k in ('딸기 딸기', '아니에요 딸기'))
    assert s['youtube']['titles'][0] == '금값 딸기, 왜 이렇게 비쌀까?'
    assert '00:00' in s['youtube']['desc'] and '✔ 하나, 모양' in s['youtube']['desc']
    assert '#과일쉼표' in s['instagram']['hashtags'] and len(s['tiktok']['caption']) <= 150
    assert s['volumes'] == {} and '키가 없어요' in s['vol_source']
    t = fv.seo_text(job, s)
    assert '(검색량 미확인)' in t and '자동 업로드 기능 없음' in t


def test_seo_naver_niche_and_ai_guard(tmp_path, monkeypatch):
    import naver_ad as nad
    monkeypatch.setattr(nad, 'credentials', lambda *a, **k: ('k', 's', '1'))
    vols = {'딸기': (400000, '높음'), '딸기고르는법': (3200, '낮음'), '못난이딸기': (8800, '중간'), '딸기보관법': (12000, '높음')}

    def stats(hints, creds):
        return [{'키워드': h, '월 검색수 합계': vols[h][0], '경쟁정도': vols[h][1]} for h in hints if h in vols]
    c = db.connect(tmp_path / 't.sqlite3')
    monkeypatch.setitem(ag.OLLAMA, '_seen', (0.0, None))
    monkeypatch.setitem(ag.GET, 'fn', lambda url, **k: type('R', (), {'json': lambda s: {'models': [{'name': 'qwen3:8b'}]}, 'status_code': 200})())
    db.set_setting(c, 'agent', {'provider': 'ollama', 'ollama_model': 'qwen3:8b'})
    ai = {'youtube_titles': ['딸기 값 3배 폭등의 진실', '금값 딸기 고르는 법'], 'youtube_desc': '딸기 이야기', 'instagram': '1위 딸기!',
          'tiktok': '딸기 꿀팁', 'longtail': ['겨울 딸기 고르는 법', '딸기 99% 할인'], 'hashtags': ['딸기꿀팁']}
    s = fv.seo(c, _job(tmp_path), 15, caller=lambda *a: {'text': json.dumps(ai, ensure_ascii=False)}, stats_fn=stats)
    assert s['youtube']['titles'] == ['금값 딸기 고르는 법']            # 장면표에 없는 숫자 문장은 버림
    assert '1위' not in s['instagram']['caption'] and '겨울 딸기 고르는 법' in s['longtail'] and '딸기 99% 할인' not in s['longtail']
    assert [r['키워드'] for r in s['niche']] == ['딸기고르는법', '못난이딸기']   # 경쟁 낮음 먼저, 높음·너무 큰 건 제외
    assert '네이버 검색광고 API' in s['vol_source'] and '월 3,200' in fv.seo_text(_job(tmp_path), s)


def test_reference_links_search_pages_only():
    r = fv.reference_links('금값 딸기, 왜 이렇게 비쌀까?')
    assert r['main'] == '딸기' and r['zh'] == '草莓'
    sites = {x['site'] for x in r['sites']}
    assert {'샤오홍수', '더우인', '빌리빌리', '유튜브', '틱톡', '인스타그램'} <= sites
    xhs = [x for x in r['sites'] if x['site'] == '샤오홍수']
    assert xhs[0]['kw'] == '天价草莓' and xhs[0]['url'].startswith('https://www.xiaohongshu.com/search_result?keyword=%E5%A4%A9')
    assert all(x['url'].startswith('https://') and 'download' not in x['url'] for x in r['sites'])
    assert '내려받거나' in r['note']
    r = fv.reference_links('두리언즈 영상')                     # 사전에 없고 AI 없음 → 중국 사이트 빼고 안내
    assert r['zh'] is None and not any(x['site'] == '더우인' for x in r['sites']) and '중국어를 몰라서' in r['note']
    r = fv.reference_links('두리언즈 영상', translate=lambda w: '榴莲 (durian)')
    assert r['zh'] == '榴莲'


def test_reference_chat_tool(tmp_path):
    c = db.connect(tmp_path / 't.sqlite3')
    names = [t['name'] for t in ag.TOOLS]
    assert 'reference_videos' in names and ag.LABELS['reference_videos']
    r = ag.run_program_tool(c, 'reference_videos', {'topic': '딸기 웃긴 영상'}, {})
    assert r['zh'] == '草莓' and '/funny-video' in r['next']
