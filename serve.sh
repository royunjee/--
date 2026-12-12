#!/bin/bash
# 쇼핑몰 사이트 서버 (맥 로그인 때 자동 실행 — launchd가 이 파일을 실행하고, 꺼지면 다시 켬)
# 주소: http://127.0.0.1:8501  (이 맥 안에서만 열림 — 다른 기기·인터넷에서는 접속 불가)
cd "$(dirname "$0")"
PY="$HOME/ShopAuto/.venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"
lsof -ti tcp:8502 2>/dev/null | xargs kill 2>/dev/null
lsof -ti tcp:8501 2>/dev/null | xargs kill 2>/dev/null
lsof -ti tcp:8600 2>/dev/null | xargs kill 2>/dev/null
sleep 1
"$PY" bridge.py &
BRIDGE=$!
# v42 무료판 (FastAPI + SQLite): http://127.0.0.1:8600
# 📱 휴대폰으로 보기를 켜면(~/ShopAuto/mobile_on) 집 와이파이에서도 열림 — 그래도 열쇠 주소 없이는 못 들어옴
HOST=127.0.0.1; [ -f "$HOME/ShopAuto/mobile_on" ] && HOST=0.0.0.0
echo "$(date '+%F %T') 쇼핑몰 서버 주소: $HOST:8600"
"$PY" -m uvicorn shop2.web:app --host "$HOST" --port 8600 &
SHOP2=$!
trap 'kill $BRIDGE $SHOP2 2>/dev/null' EXIT TERM INT
echo "$(date '+%F %T') 쇼핑몰 사이트 시작"
"$PY" -m streamlit run app.py --server.port 8501 --server.address 127.0.0.1 --server.headless true
