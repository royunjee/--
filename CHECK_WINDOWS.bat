@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set "APP=%USERPROFILE%\ShopAuto\app"
set "PY=%USERPROFILE%\ShopAuto\.venv\Scripts\python.exe"
echo.
echo [쇼핑몰 문제 확인] 켜져 있는 서버를 끄고 이 창에서 직접 켜요.
echo 오류가 나오면 이 창을 캡처해서 보내 주세요.
echo.
if not exist "%PY%" (
  echo [!] 아직 설치가 안 되어 있어요. 같은 폴더의 START_WINDOWS.bat 를 먼저 실행해 주세요.
  pause
  exit /b
)
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'start_shop.ps1' -or $_.CommandLine -match 'shop2.web:app' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
cd /d "%APP%"
"%PY%" -c "import sys; print('Python', sys.version.split()[0])"
"%PY%" -c "import shop2.web; print('OK: 프로그램 불러오기 성공')"
if errorlevel 1 (
  echo.
  echo [!] 위 오류 내용을 캡처해서 보내 주세요.
  pause
  exit /b
)
echo 서버를 켜요. 잠시 뒤 크롬에 화면이 떠요. 이 창은 닫지 마세요.
start "" "http://127.0.0.1:8600/hub"
"%PY%" -m uvicorn shop2.web:app --host 127.0.0.1 --port 8600
echo.
echo [!] 서버가 멈췄어요. 위 오류 내용을 캡처해서 보내 주세요.
pause
