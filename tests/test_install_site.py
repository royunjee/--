"""v26: '내 맥 전용 사이트' 설치 스크립트 — 코드 복사 · 예전 자료 옮기기 · 업데이트 때 자료 보존 (launchd 단계는 시험 모드에서 생략)."""
import json, os, shutil, subprocess, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(home):
    env = dict(os.environ, SHOP_TEST='1', SHOP_HOME=str(home))
    return subprocess.run(['bash', str(home / 'Downloads/shop_v26/install_site.sh')], env=env, capture_output=True, text=True, timeout=60)


def test_install_copies_code_migrates_latest_data_and_keeps_it(tmp_path):
    dl = tmp_path / 'Downloads'
    (dl / 'shop 3').mkdir(parents=True)
    (dl / 'shop 3' / 'settings.json').write_text('{"old": 1}', encoding='utf-8')
    time.sleep(1.1)
    (dl / 'shop_v25').mkdir()
    (dl / 'shop_v25' / 'settings.json').write_text('{"v25": 1}', encoding='utf-8')
    (dl / 'shop_v25' / 'ai_images').mkdir()
    (dl / 'shop_v25' / 'ai_images' / 'a.png').write_bytes(b'x')
    shutil.copytree(ROOT, dl / 'shop_v26', ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache', '*.json', 'ShopAuto'))
    shutil.copytree(os.path.join(ROOT, 'chrome_extension'), dl / 'shop_v26' / 'chrome_extension', dirs_exist_ok=True)
    r = run(tmp_path)
    assert r.returncode == 0, r.stderr
    app = tmp_path / 'ShopAuto' / 'app'
    assert (app / 'app.py').exists() and (app / 'serve.sh').exists() and (app / 'chrome_extension' / 'manifest.json').exists()
    assert json.loads((app / 'settings.json').read_text(encoding='utf-8')) == {'v25': 1}      # 가장 최근 자료
    assert (app / 'ai_images' / 'a.png').exists()
    (app / 'settings.json').write_text('{"mine": 1}', encoding='utf-8')
    (dl / 'shop_v26' / 'settings.json').write_text('{"stale": 1}', encoding='utf-8')
    assert run(tmp_path).returncode == 0                                                     # 업데이트(다시 설치)
    assert json.loads((app / 'settings.json').read_text(encoding='utf-8')) == {'mine': 1}    # 자료는 그대로


def test_scripts_are_valid_bash_and_local_only():
    for f in ('install_site.sh', 'serve.sh', 'uninstall_site.sh'):
        assert subprocess.run(['bash', '-n', os.path.join(ROOT, f)]).returncode == 0
    serve = open(os.path.join(ROOT, 'serve.sh'), encoding='utf-8').read()
    assert '--server.address 127.0.0.1' in serve                     # 이 맥 안에서만 열림


def test_update_keeps_sqlite_db(tmp_path):
    import os, subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    home = tmp_path / 'home'; app = home / 'ShopAuto' / 'app'; app.mkdir(parents=True)
    (app / 'shop2.sqlite3').write_bytes(b'MYDATA'); (app / 'old_code.py').write_text('x')
    env = dict(os.environ, SHOP_TEST='1', HOME=str(home), SHOP_HOME=str(home))
    r = subprocess.run(['bash', os.path.join(root, 'install_site.sh')], env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (app / 'shop2.sqlite3').read_bytes() == b'MYDATA' and not (app / 'old_code.py').exists() and (app / 'shop2' / 'web.py').exists()
    assert list((home / 'ShopAuto' / 'backups').glob('*.tgz'))
