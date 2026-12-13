@echo off
chcp 65001 >nul
title 무료 AI 설치 (Ollama)
echo ============================================
echo   내 PC 무료 AI 설치 - 키도 토큰 요금도 없어요
echo ============================================
echo.
where ollama >nul 2>&1
if errorlevel 1 (
  echo [1/3] Ollama 가 없어요. 설치를 시도할게요...
  winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements
  if errorlevel 1 (
    echo.
    echo 자동 설치가 안 됐어요. 열리는 주소에서 Windows용 Ollama 를 직접 설치한 뒤
    echo 이 파일을 다시 더블클릭해 주세요.
    start "" https://ollama.com/download
    pause
    exit /b 1
  )
  echo.
  echo Ollama 를 설치했어요. 이 창을 닫고 이 파일을 한 번 더 더블클릭해 주세요.
  pause
  exit /b 0
)
echo [1/3] Ollama 확인 완료
echo [2/3] 무료 AI 모델 받는 중 (qwen3:8b, 약 5GB, 처음 한 번만 - 인터넷 속도에 따라 5~20분)
ollama pull qwen3:8b
if errorlevel 1 (
  echo 모델 받기에 실패했어요. 인터넷 연결을 확인하고 다시 실행해 주세요.
  pause
  exit /b 1
)
echo [3/3] 시험 대답 받아 보기...
ollama run qwen3:8b "한국어로 '준비 완료'라고만 답해"
echo.
echo ============================================
echo  끝! 쇼핑몰 프로그램 - AI 작업 - AI 설정에서
echo  '내 PC 무료 AI (Ollama)'를 고르고 저장하세요.
echo ============================================
pause
