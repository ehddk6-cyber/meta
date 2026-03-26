# LM Studio 서버 설정 스크립트 (Windows 용)
# 이 스크립트를 Windows PowerShell 에서 관리자 권한으로 실행하세요

Write-Host "=== LM Studio 서버 설정 ===" -ForegroundColor Green

# 1. LM Studio 프로세스 확인
Write-Host "`n1. LM Studio 프로세스 확인..." -ForegroundColor Yellow
Get-Process | Where-Object {$_.Name -like "*LMStudio*" -or $_.Name -like "*lm-studio*"} | Select-Object Name, Id, StartTime

# 2. 포트 사용 상태 확인
Write-Host "`n2. 포트 12345 사용 상태..." -ForegroundColor Yellow
Get-NetTCPConnection -LocalPort 12345 -ErrorAction SilentlyContinue | Select-Object LocalPort, State, OwningProcess

# 3. 방화벽 규칙 확인
Write-Host "`n3. 방화벽 규칙 확인..." -ForegroundColor Yellow
Get-NetFirewallRule | Where-Object {$_.DisplayName -like "*LMStudio*" -or $_.DisplayName -like "*lm-studio*"} | Select-Object DisplayName, Enabled, Direction

# 4. 방화벽 인바운드 규칙 추가 (필요시)
Write-Host "`n4. 방화벽 인바운드 규칙 추가..." -ForegroundColor Yellow
New-NetFirewallRule -DisplayName "LM Studio Server" -Direction Inbound -LocalPort 12345 -Protocol TCP -Action Allow -Enabled True -ErrorAction SilentlyContinue
Write-Host "✅ 방화벽 규칙 추가 완료" -ForegroundColor Green

# 5. LM Studio 설정 파일 위치
Write-Host "`n5. LM Studio 설정 파일 위치:" -ForegroundColor Yellow
Write-Host "   %APPDATA%\LMStudio" -ForegroundColor Cyan

Write-Host "`n=== 설정 완료 ===" -ForegroundColor Green
Write-Host "`n다음 단계:" -ForegroundColor Yellow
Write-Host "1. LM Studio 를 관리자 권한으로 실행" -ForegroundColor White
Write-Host "2. 설정 → Server Port 를 12345 로 변경" -ForegroundColor White
Write-Host "3. 모델 로드 후 'Start Server' 클릭" -ForegroundColor White
Write-Host "4. WSL 에서 'curl http://localhost:12345/v1/models' 로 연결 확인" -ForegroundColor White
