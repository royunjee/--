"""API 호출 횟수 제한 (하루 기준). 무료 API라도 과하게 부르지 않도록, 그리고 유료 API가 생기면 비용을 막도록.
기록 파일: api_usage.json  {'2026-11-12': {'naver_ad': 3, 'coupang_api': 1, 'chrome_tabs': 20}}"""
import json
from datetime import date
from pathlib import Path

LIMITS = {  # 하루 최대 (설정에서 바꿀 수 있음)
    'naver_ad': 30,        # 네이버 검색광고 키워드 도구 (무료, 1회에 씨앗 5개)
    'coupang_api': 60,     # 쿠팡 WING API (무료, 조회·등록)
    'chrome_tabs': 60,     # 크롬 확장이 뒤에서 여는 검색 탭 (쿠팡·차이나꾹) — 과하면 사이트가 막을 수 있음
}
NAMES = {'naver_ad': '네이버 검색광고 API', 'coupang_api': '쿠팡 WING API', 'chrome_tabs': '크롬 자동 검색 탭'}


class QuotaExceeded(RuntimeError):
    pass


def _load(path):
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    except (ValueError, OSError):
        return {}


def used(path, api, day=None):
    return int(_load(path).get(day or date.today().isoformat(), {}).get(api, 0))


def left(path, api, limits=None):
    return max(0, int((limits or LIMITS).get(api, 0)) - used(path, api))


def use(path, api, n=1, limits=None):
    """n번 쓰기 전에 호출. 남은 횟수가 모자라면 QuotaExceeded (아무것도 기록 안 함)."""
    lim = int((limits or LIMITS).get(api, 0))
    d = _load(path)
    today = date.today().isoformat()
    cur = int(d.get(today, {}).get(api, 0))
    if cur + n > lim:
        raise QuotaExceeded(f"{NAMES.get(api, api)} 오늘 한도 {lim}회 중 {cur}회 사용 — 내일 다시 하거나 설정에서 한도를 올리세요.")
    d.setdefault(today, {})[api] = cur + n
    for k in sorted(d)[:-14]:   # 2주치만 보관
        d.pop(k, None)
    Path(path).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding='utf-8')
    return cur + n


def today_table(path, limits=None):
    lim = limits or LIMITS
    return [{'API': NAMES.get(k, k), '오늘 사용': used(path, k), '하루 한도': lim[k], '비용': '무료'} for k in lim]
