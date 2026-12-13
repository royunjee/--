#!/bin/bash
set -e
cd "$(dirname "$0")"
PORT=8600
if curl -fsS "http://127.0.0.1:$PORT/hub" >/dev/null 2>&1; then
  open "http://127.0.0.1:$PORT/hub"
  exit 0
fi
if [ -x .venv/bin/python ]; then PY=.venv/bin/python
elif [ -x "$HOME/ShopAuto/.venv/bin/python" ]; then PY="$HOME/ShopAuto/.venv/bin/python"
else
  PY=$(command -v python3 || true)
fi
if [ -z "$PY" ]; then echo 'Python 3를 설치해 주세요.'; read -r; exit 1; fi
if ! "$PY" -c 'import fastapi,uvicorn,jinja2,multipart,websocket' >/dev/null 2>&1; then
  echo '최초 실행에 필요한 패키지를 설치합니다.'
  "$PY" -m pip install -r requirements.txt
fi
( sleep 2; open "http://127.0.0.1:$PORT/hub" ) &
echo "쇼핑몰 상황실: http://127.0.0.1:$PORT/hub"
echo '종료하려면 Ctrl+C를 누르세요.'
"$PY" -m uvicorn shop2.web:app --host 127.0.0.1 --port "$PORT"
