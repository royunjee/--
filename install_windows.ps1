# 쇼핑몰 자동화 — 윈도우 설치 (install_windows.bat이 실행)
$ErrorActionPreference = 'Continue'
$env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'   # v118: 한글·이모지 때문에 설치·서버가 멈추지 않게
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$src  = Split-Path -Parent $MyInvocation.MyCommand.Path
$base = Join-Path $env:USERPROFILE 'ShopAuto'
$app  = Join-Path $base 'app'
$URL  = 'http://127.0.0.1:8600'
function Say($t) { Write-Host $t }
function Up { try { Invoke-WebRequest $URL -UseBasicParsing -TimeoutSec 2 | Out-Null; $true } catch { $false } }
Say ''
Say '🛒 쇼핑몰 자동화 (v120) 윈도우 설치를 시작해요. 창을 닫지 마세요.'
Get-ChildItem -Path $src -Recurse -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue

Say '① 파이썬 찾기'
$ProgressPreference = 'SilentlyContinue'   # 내려받기 진행 표시 때문에 느려지지 않게
function Find-Py {
  foreach ($c in @('py -3', 'python')) {
    try { $v = & cmd /c "$c --version 2>&1"; if ($v -match 'Python 3\.(\d+)' -and [int]$Matches[1] -ge 9) { return $c } } catch {}
  }
  # PATH 에 아직 안 잡혀도 설치된 위치를 직접 찾기 (v118)
  $cands = @()
  foreach ($root in @("$env:LOCALAPPDATA\Programs\Python", "$env:ProgramFiles", "${env:ProgramFiles(x86)}", 'C:\')) {
    if ($root -and (Test-Path $root)) { $cands += Get-ChildItem -Path $root -Filter 'Python3*' -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending }
  }
  foreach ($d in $cands) {
    $exe = Join-Path $d.FullName 'python.exe'
    if (Test-Path $exe) {
      $v = & $exe --version 2>&1
      if ("$v" -match 'Python 3\.(\d+)' -and [int]$Matches[1] -ge 9) { return "`"$exe`"" }
    }
  }
  return $null
}
$py = Find-Py
if (-not $py) {
  Say '   파이썬이 없어요 → 무료로 설치해요 (2~5분 · 창을 닫지 마세요)'
  if (Get-Command winget -ErrorAction SilentlyContinue) {
    winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $py = Find-Py
  }
  if (-not $py) {   # v118: winget 이 없는 PC (Windows Server 등) → python.org 공식 설치 파일로
    Say '   python.org 에서 공식 설치 파일을 내려받아요…'
    try {
      [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
      $pyurl = if ([Environment]::Is64BitOperatingSystem) { 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe' } else { 'https://www.python.org/ftp/python/3.12.8/python-3.12.8.exe' }
      # v120: 설치 창을 두 번 열어도 서로 부딪치지 않게 (다른 창이 설치 중이면 기다림)
      for ($w = 0; $w -lt 60 -and (Get-Process -Name 'python-3.12.8*' -ErrorAction SilentlyContinue); $w++) { if ($w -eq 0) { Say '   다른 창에서 파이썬을 설치 중이에요 → 끝날 때까지 기다려요…' }; Start-Sleep -Seconds 5 }
      $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
      $py = Find-Py
      if ($py) { throw 'done' }
      $inst = Join-Path $env:TEMP ('python-3.12.8-installer-' + $PID + '.exe')
      Invoke-WebRequest $pyurl -OutFile $inst -UseBasicParsing
      Say '   설치 중이에요 (1~3분)…'
      Start-Process -FilePath $inst -ArgumentList '/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_launcher=1', 'Include_test=0' -Wait
      $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
      $py = Find-Py
    } catch { if ($_.Exception.Message -ne 'done') { Say ('   내려받기·설치 오류: ' + $_.Exception.Message) } }
  }
}
if (-not $py) {
  Say '❌ 파이썬을 설치하지 못했어요.'
  Say '   https://www.python.org/downloads/ 에서 [Download Python] → 설치할 때 맨 아래 [Add python.exe to PATH]를 꼭 체크한 뒤, 이 파일을 다시 실행하세요.'
  Read-Host '엔터를 누르면 닫혀요'; exit 1
}
Say "   ✅ $py"

Say '② 프로그램 복사 (기존 상품·설정은 그대로)'
New-Item -ItemType Directory -Force -Path $app, (Join-Path $base 'logs') | Out-Null
robocopy $src $app /E /XD .venv __pycache__ .pytest_cache tests /XF *.sqlite3 /NFL /NDL /NJH /NJS /NP | Out-Null

Say '③ 전용 파이썬 환경 준비 (처음엔 2~5분)'
$venvPy = Join-Path $base '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPy)) {
  if ($py.StartsWith('"')) { & $py.Trim('"') -m venv "$base\.venv" }   # v118: 경로로 찾은 파이썬 (공백 있는 경로도 안전하게)
  else { & cmd /c "$py -m venv `"$base\.venv`"" }
}
& $venvPy -m pip install -q --disable-pip-version-check --upgrade pip
& $venvPy -m pip install -q --disable-pip-version-check -r (Join-Path $app 'requirements_windows.txt')
if ($LASTEXITCODE -ne 0) { Say '❌ 부품 설치 실패 — 이 창을 캡처해서 보내 주세요.'; Read-Host '엔터'; exit 1 }

Say '④ 켜기 파일 · 윈도우 켤 때 자동 실행'
$run = Join-Path $base 'start_shop.ps1'
@'
# 쇼핑몰 서버: 꺼지면 다시 켬 (📱 휴대폰으로 보기를 켜면 집 와이파이에서도 열림 · 열쇠 주소 필요)
$base = Join-Path $env:USERPROFILE 'ShopAuto'
Set-Location (Join-Path $base 'app')
try { Invoke-WebRequest 'http://127.0.0.1:8600' -UseBasicParsing -TimeoutSec 2 | Out-Null; exit } catch {}
$env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'; $env:SHOP2_LOOP = '1'
while ($true) {
  $h = '127.0.0.1'; if (Test-Path (Join-Path $base 'mobile_on')) { $h = '0.0.0.0' }
  Add-Content (Join-Path $base 'logs\site.log') ("{0} 쇼핑몰 서버 시작 {1}:8600" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $h)
  & (Join-Path $base '.venv\Scripts\python.exe') -m uvicorn shop2.web:app --host $h --port 8600 *>> (Join-Path $base 'logs\site.log')
  Start-Sleep -Seconds 3
}
'@ | Set-Content -Path $run -Encoding UTF8
$vbs = Join-Path $base 'start_shop.vbs'
('CreateObject("WScript.Shell").Run "powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""' + $run + '""", 0, False') | Set-Content -Path $vbs -Encoding Unicode
$startup = [Environment]::GetFolderPath('Startup')
Copy-Item $vbs (Join-Path $startup '쇼핑몰자동화.vbs') -Force

$chrome = @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
$desk = [Environment]::GetFolderPath('Desktop')
$open = if ($chrome) { "start `"`" `"$chrome`" --app=$URL/hub" } else { "start `"`" $URL/hub" }
@"
@echo off
wscript "$vbs"
timeout /t 4 /nobreak >nul
$open
"@ | Set-Content -Path (Join-Path $desk '쇼핑몰켜기.bat') -Encoding Default

Say '⑤ 켜기'
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match 'shop2.web:app' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1
& wscript $vbs
for ($i = 0; $i -lt 60; $i++) { if (Up) { break }; Start-Sleep -Seconds 1 }
if (Up) {
  if ($chrome) { Start-Process $chrome "--app=$URL/hub" } else { Start-Process "$URL/hub" }
  Say ''
  Say "✅ 완료! 주소: $URL"
  Say '   - 바탕화면 [쇼핑몰켜기] = 사이트 열기 · 윈도우를 켜면 자동으로 켜져요'
  Say '   - ☁️ 원격 화면: 프로그램이 크롬을 따로 띄워 AI가 조종해요 (확장 설치 없이). 쿠팡 WING·스마트스토어 로그인은 거기서 한 번만'
  Say "   - 크롬 확장: chrome://extensions → 개발자 모드 → [압축해제된 확장 프로그램 로드] → $app\chrome_extension"
  Say '   - 이 PC는 iMac과 따로예요 (상품·설정이 새로 시작). 쿠팡 키는 [🛒 쿠팡 연결]에서 다시 넣어요.'
} else {
  Say '⚠️ 사이트가 아직 안 열렸어요. 아래 기록을 캡처해서 보내 주세요:'
  Get-Content (Join-Path $base 'logs\site.log') -Tail 25 -ErrorAction SilentlyContinue
  Copy-Item (Join-Path $base 'logs\site.log') (Join-Path ([Environment]::GetFolderPath('Desktop')) '쇼핑몰_오류기록.txt') -Force -ErrorAction SilentlyContinue
  Say '   → 바탕화면에 [쇼핑몰_오류기록.txt]를 저장했어요. 이 파일이나 이 창을 보내 주세요.'
  Say '   → 폴더 안 CHECK_WINDOWS.bat 를 실행하면 오류가 화면에 그대로 보여요.'
}
Read-Host '엔터를 누르면 이 창이 닫혀요'
