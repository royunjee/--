#!/bin/bash
# 쇼핑몰 프로그램을 '내 맥 전용 사이트'로 설치/업데이트합니다.  실행:  bash ~/Downloads/shop_v116/install_site.sh
#  - 프로그램을 ~/ShopAuto/app 으로 복사 (다운로드 폴더와 분리 → 버전이 바뀌어도 자료 유지)
#  - 예전 버전 폴더의 자료(설정·바구니·작업 기록 등 .json)를 한 번 옮겨 옴 (이미 있으면 덮어쓰지 않음)
#  - 맥에 로그인하면 자동으로 켜지게 등록 (launchd) → 주소 http://127.0.0.1:8501 이 늘 열려 있음
#  - 바탕화면 '쇼핑몰켜기'는 이제 사이트 창을 여는 바로가기
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
BASE="${SHOP_HOME:-$HOME}/ShopAuto"
APP="$BASE/app"
LABEL="com.shopauto.site"
PLIST="${SHOP_HOME:-$HOME}/Library/LaunchAgents/$LABEL.plist"
URL="http://127.0.0.1:8600"
TEST="${SHOP_TEST:-}"

if [ "$(uname)" != "Darwin" ] && [ -z "$TEST" ]; then echo "맥에서만 설치할 수 있어요."; exit 1; fi
mkdir -p "$APP" "$BASE/logs" "$BASE/backups"
if ls "$APP"/*.json "$APP"/*.sqlite3 2>/dev/null | grep -q .; then
  B="$BASE/backups/before_update_$(date +%Y%m%d_%H%M%S).tgz"
  ( cd "$APP" && tar -czf "$B" $(ls *.json *.sqlite3 2>/dev/null) $( [ -d ai_images ] && echo ai_images ) ) && echo "⓪ 업데이트 전 자료 백업 → $B"
fi
echo "① 프로그램 복사 → $APP"
# 코드만 덮어쓰고, 자료(맨 위의 .json · .sqlite3 상품 DB · AI 이미지)는 건드리지 않음
find "$APP" -mindepth 1 -maxdepth 1 ! -name '*.json' ! -name '*.sqlite3' ! -name 'ai_images' ! -name '.migrated' -exec rm -rf {} +
( cd "$SRC" && find . -mindepth 1 -maxdepth 1 ! -name '*.json' ! -name '*.sqlite3' ! -name 'ai_images' ! -name '.venv' ! -name '__pycache__' ! -name '.pytest_cache' ! -name 'selftest_out' -exec cp -R {} "$APP/" \; )

echo "② 예전 자료 옮기기 (처음 한 번)"
if [ ! -f "$APP/.migrated" ]; then
  # 가장 최근에 저장된 자료(.json)가 있는 예전 폴더를 고름
  NEWEST="$(ls -t "${SHOP_HOME:-$HOME}"/Downloads/shop*/*.json 2>/dev/null | head -1)"
  OLD=""
  [ -n "$NEWEST" ] && OLD="$(dirname "$NEWEST")"
  if [ -n "$OLD" ]; then
    for f in "$OLD"/*.json; do b="$(basename "$f")"; [ -e "$APP/$b" ] || cp "$f" "$APP/$b"; done
    [ -d "$OLD/ai_images" ] && [ ! -d "$APP/ai_images" ] && cp -R "$OLD/ai_images" "$APP/ai_images"
    echo "   자료를 옮겨 왔어요: $OLD"
  else
    echo "   옮길 예전 자료가 없어요 (새로 시작)."
  fi
  date > "$APP/.migrated"
fi

if [ -n "$TEST" ]; then echo "(시험 모드: 설치 단계 ③~⑥ 생략)"; exit 0; fi

echo "③ 전용 파이썬 환경 준비 (처음엔 1~3분)"
if [ ! -x "$BASE/.venv/bin/python" ]; then /usr/bin/python3 -m venv "$BASE/.venv"; fi
"$BASE/.venv/bin/pip" install -q --disable-pip-version-check -r "$APP/requirements.txt"

echo "④ 로그인할 때 자동 실행 등록"
mkdir -p "$(dirname "$PLIST")"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$APP/serve.sh</string></array>
  <key>WorkingDirectory</key><string>$APP</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>EnvironmentVariables</key><dict>
    <key>PATH</key><string>/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>LANG</key><string>ko_KR.UTF-8</string>
  </dict>
  <key>StandardOutPath</key><string>$BASE/logs/site.log</string>
  <key>StandardErrorPath</key><string>$BASE/logs/site.log</string>
</dict></plist>
PL
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
lsof -ti tcp:8501 2>/dev/null | xargs kill 2>/dev/null || true
lsof -ti tcp:8502 2>/dev/null | xargs kill 2>/dev/null || true
lsof -ti tcp:8600 2>/dev/null | xargs kill 2>/dev/null || true
sleep 1
# 껐다 켤 때 맥이 늦게 정리하면 첫 등록이 실패함 → 몇 번 다시 시도 + 강제로 켜기
for i in 1 2 3 4 5; do
  launchctl bootstrap "gui/$(id -u)" "$PLIST" 2>/dev/null && break
  launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1 && break
  sleep 2
done
launchctl kickstart -k "gui/$(id -u)/$LABEL" 2>/dev/null || launchctl load -w "$PLIST" 2>/dev/null || true

echo "⑤ 바탕화면 '쇼핑몰켜기' → 사이트 바로가기로 바꾸기"
cat > "$HOME/Desktop/쇼핑몰켜기.command" <<'LN'
#!/bin/bash
URL="http://127.0.0.1:8600"
if ! curl -s -o /dev/null "$URL"; then
  echo "사이트를 깨우는 중…"
  launchctl kickstart -k "gui/$(id -u)/com.shopauto.site" 2>/dev/null
  for i in $(seq 1 40); do curl -s -o /dev/null "$URL" && break; sleep 1; done
fi
open -na "Google Chrome" --args --app="$URL/hub"
exit 0
LN
chmod +x "$HOME/Desktop/쇼핑몰켜기.command"

echo "⑥ 실제 실행 점검 (샘플 3개 · 쿠팡에는 보내지 않음)"
(cd "$APP" && "$BASE/.venv/bin/python" -m shop2.selftest) || echo "⚠️ 점검에 실패한 항목이 있어요 — 위 ❌ 줄을 캡처해 보내 주세요."

echo "⑦ 사이트 열기"
for i in $(seq 1 60); do curl -s -o /dev/null "$URL" && break; sleep 1; done
if curl -s -o /dev/null "$URL"; then
  open -na "Google Chrome" --args --app="$URL/hub"
  echo ""
  echo "✅ 완료! 주소: $URL  (이 맥에서만 열려요)"
  echo "   - 맥을 켜고 로그인하면 자동으로 켜져 있어요. 터미널을 열어 둘 필요 없어요."
  echo "   - 바탕화면 '쇼핑몰켜기' = 사이트 창 열기"
  echo "   - 이전 화면(Streamlit)은 http://127.0.0.1:8501 에 그대로 있어요."
else
  echo "⚠️ 사이트가 아직 안 열렸어요. 기록 보기:  tail -40 $BASE/logs/site.log"
fi
