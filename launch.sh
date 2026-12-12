#!/bin/bash
# 쇼핑몰 분석기를 켜고 '크롬'으로 엽니다. (바탕화면 '쇼핑몰켜기'가 이 파일을 실행)
cd "$(dirname "$0")"
ST="$HOME/Downloads/shop/.venv/bin/streamlit"
[ -x ./.venv/bin/streamlit ] && ST=./.venv/bin/streamlit
if [ ! -x "$ST" ]; then echo "설치가 안 되어 있어요. README 1단계를 먼저 해 주세요."; read -r -p "Enter를 누르면 닫힙니다"; exit 1; fi
# 이미 켜진 프로그램이 있으면 끄고 새로 켬
lsof -ti tcp:8501 2>/dev/null | xargs kill 2>/dev/null
sleep 1
PIP="$(dirname "$ST")/pip"
[ -x "$PIP" ] && "$PIP" install -q --disable-pip-version-check --no-cache-dir -r requirements.txt >/dev/null 2>&1
# 크롬 확장 ↔ 프로그램 연결 통로 (내 맥 안에서만)
lsof -ti tcp:8502 2>/dev/null | xargs kill 2>/dev/null
"$(dirname "$ST")/python" bridge.py &
BRIDGE=$!
trap 'kill $BRIDGE 2>/dev/null' EXIT
"$ST" run app.py --server.port 8501 &
PID=$!
for i in $(seq 1 30); do
  curl -s -o /dev/null http://localhost:8501 && break
  sleep 1
done
if [ -d "/Applications/Google Chrome.app" ]; then
  open -a "Google Chrome" http://localhost:8501
else
  echo "크롬이 없어서 기본 브라우저로 엽니다."; open http://localhost:8501
fi
echo "프로그램이 켜졌어요. 끄려면 이 창을 닫으세요."
wait $PID
