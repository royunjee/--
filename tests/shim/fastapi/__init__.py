"""시험 전용: 이 작업 환경에는 FastAPI를 설치할 수 없어(인터넷 차단), 같은 바탕(Starlette)으로 shop2가 쓰는 부분만 흉내.
사장님 맥에서는 진짜 FastAPI(requirements.txt)가 쓰여요. shop2의 모든 화면은 Request 하나만 받으므로 동작이 같아요."""
from starlette.applications import Starlette
from starlette.requests import Request  # noqa: F401
from starlette.routing import Route


class FastAPI(Starlette):
    def __init__(self, title=None, **kw):
        super().__init__()

    def _add(self, path, methods):
        def deco(fn):
            self.router.routes.append(Route(path, fn, methods=methods))
            return fn
        return deco

    def get(self, path, **kw):
        return self._add(path, ['GET'])

    def post(self, path, **kw):
        return self._add(path, ['POST'])
