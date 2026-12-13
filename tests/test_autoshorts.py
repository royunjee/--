"""v121 🤖 쇼츠 자동화 시험 — 가짜 AI·가짜 영상 함수로 흐름·사실 검사·예약을 확인."""
import json
from datetime import datetime
from pathlib import Path

import pytest

from shop2 import agent as ag
from shop2 import autoshorts as ash
from shop2 import db


@pytest.fixture
def c(tmp_path, monkeypatch):
    monkeypatch.setitem(ag.OLLAMA, '_seen', (0.0, None))
    monkeypatch.setitem(ag.GET, 'fn', lambda url, **k: type('R', (), {'json': lambda s: {'models': [{'name': 'qwen3:8b'}]}, 'status_code': 200})())
    c = db.connect(tmp_path / 't.sqlite3')
    db.set_setting(c, 'agent', {'provider': 'ollama', 'ollama_model': 'qwen3:8b'})
    for i, (kw, imgs) in enumerate([('요가복 세트', ['a.jpg', 'b.jpg']), ('필라테스 바지', ['c.jpg']), ('사진없음', [])]):
        db.insert(c, {'sku': f'Y-00{i + 1}', 'keyword': kw, 'coupang_name': f'중년 여성 {kw}', 'category': '요가복',
                           'features': '허리 밴드 편안함, 신축성 좋은 원단, 무릎 늘어남 적음', 'material': '폴리 80 스판 20', 'images': imgs})
    return c


def fake_video(calls):
    def mv(c, pid, ratio, sec, music, end_text, copy):
        calls.append({'pid': pid, 'ratio': ratio, 'copy': copy})
        import tempfile; f = Path(tempfile.mkdtemp()) / 'fake.mp4'
        f.write_bytes(b'\x00\x00\x00 ftypmp4')
        return {'ok': True, 'path': str(f), 'message': '3장면'}
    return mv


AI_OK = {'hook': '편한 요가복 찾으세요?', 'subtitles': ['허리 밴드가 편안해요', '1위 요가복', '신축성 좋은 원단'],
         'script': '편한 요가복 찾으셨죠. 허리 밴드가 편안해요. 체지방이 빠지는 효과! 폴리 80 스판 20 원단이에요.',
         'youtube_title': '중년 여성 요가복 세트 소개', 'instagram': '오늘도 편하게\n가격 9900원 할인', 'blog_title': '요가복 추천',
         'blog': '허리 밴드가 편안해요. 무릎이 덜 늘어나요.', 'smartstore': '편안한 요가복 세트입니다.', 'xiaohongshu': '舒服的瑜伽服。腰部很舒服。',
         'hashtags': ['#요가복', '최저가', '필라테스']}


def test_guard_drops_made_up_numbers_and_banned_words(c):
    p = db.get(c, 1)
    out, dropped = ash.guard(AI_OK, p)
    assert '1위 요가복' not in out['subtitles'] and '허리 밴드가 편안해요' in out['subtitles']
    assert '체지방' not in out['script'] and '폴리 80 스판 20' in out['script']      # 입력에 있는 숫자는 남김
    assert '9900' not in out['instagram'] and '오늘도 편하게' in out['instagram']
    assert out['hashtags'] == ['요가복', '필라테스'] and dropped >= 3


def test_make_channels_with_free_ai_and_fallbacks(c):
    p = db.get(c, 1)
    seen = []

    def caller(key, model, system, msgs, tools):
        seen.append((model, msgs[0]['content']))
        return {'text': '<think>음</think>```json\n' + json.dumps(AI_OK, ensure_ascii=False) + '\n```', 'calls': []}
    ch, src = ash.make_channels(c, p, True, caller)
    assert seen[0][0] == 'qwen3:8b' and '허리 밴드' in seen[0][1] and 'Ollama' in src and ch['hook'] == '편한 요가복 찾으세요?'
    ch, src = ash.make_channels(c, p, True, lambda *a: {'text': '모르겠어요'})
    assert '기본 문구' in src and ch['subtitles'][0].startswith('중년 여성')
    db.set_setting(c, 'agent', {'provider': 'claude'})
    ch, src = ash.make_channels(c, p, True, lambda *a: pytest.fail('유료 AI를 부르면 안 됨'))
    assert '유료' in src


def test_template_invents_nothing(c):
    t = ash.template(db.get(c, 1))
    allowed = set('80 20'.split())
    import re
    for k in ('script', 'blog', 'instagram', 'smartstore'):
        assert set(re.findall(r'\d+', t[k])) <= allowed, k


def test_run_one_writes_folder(c, tmp_path):
    calls = []
    r = ash.run_one(c, 1, tmp_path / 'auto', fake_video(calls), caller=lambda *a: {'text': json.dumps(AI_OK, ensure_ascii=False)})
    d = tmp_path / 'auto' / r['folder']
    assert r['ok'] and (d / 'shorts.mp4').exists() and (d / 'channels.json').exists()
    txt = (d / '채널별_글.txt').read_text(encoding='utf-8')
    assert '【유튜브 쇼츠 제목】' in txt and '#요가복' in txt and '1위' not in txt
    assert calls[0]['copy']['headline'] == '편한 요가복 찾으세요?' and calls[0]['copy']['points'][0]['title'] == '허리 밴드가 편안해요'
    rows = ash.results(tmp_path / 'auto')
    assert rows and rows[0]['video'] and rows[0]['channels']['hook']


def test_schedule_runs_once_a_day_and_rotates(c, tmp_path):
    calls = []
    mv = fake_video(calls)
    cal = lambda *a: {'text': json.dumps(AI_OK, ensure_ascii=False)}
    db.set_setting(c, 'autoshorts', {'on': True, 'time': '18:00', 'per_day': 1})
    assert ash.tick(c, tmp_path, mv, now=datetime(2026, 12, 14, 17, 59), caller=cal) == []       # 아직 시간 전
    r1 = ash.tick(c, tmp_path, mv, now=datetime(2026, 12, 14, 18, 0), caller=cal)
    assert len(r1) == 1 and r1[0]['product_id'] == 1
    assert ash.tick(c, tmp_path, mv, now=datetime(2026, 12, 14, 18, 1), caller=cal) == []        # 같은 날 두 번 안 함
    r2 = ash.tick(c, tmp_path, mv, now=datetime(2026, 12, 15, 18, 5), caller=cal)
    assert r2[0]['product_id'] == 2                                                              # 다음 상품 (사진 없는 3번은 안 고름)
    assert ash.next_run(ash.settings(c), db.get_setting(c, 'autoshorts_state'), datetime(2026, 12, 15, 19, 0)) == '내일 18:00'
    db.set_setting(c, 'autoshorts', {'on': False})
    assert ash.tick(c, tmp_path, mv, now=datetime(2026, 12, 16, 18, 5)) == []


def test_one_failure_does_not_stop_others(c, tmp_path):
    db.set_setting(c, 'autoshorts', {'on': True, 'per_day': 2, 'use_ai': False})

    def mv(c_, pid, *a):
        if pid == 1:
            raise RuntimeError('영상 고장')
        return {'ok': False, 'message': 'FFmpeg 없음'}
    out = ash.tick(c, tmp_path, mv, force=True)
    assert [r['ok'] for r in out] == [False, False] and '영상 고장' in out[0]['message'] and '글은 저장' in out[1]['message']


def test_settings_are_clamped(c):
    s = ash.save_settings(c, {'on': '1', 'time': '25:99', 'per_day': '99', 'sec': '0', 'ratio': 'x', 'music': '../../a.mp3'})
    assert s['time'] == '18:00' and s['per_day'] == 5 and s['sec'] == 1.5 and s['ratio'] == 'shorts' and s['music'] == 'a.mp3'


def test_agent_tool_listed():
    assert any(t['name'] == 'auto_shorts' for t in ag.TOOLS)
