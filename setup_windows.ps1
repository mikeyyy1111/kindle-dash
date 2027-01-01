# Chạy bằng PowerShell "Run as Administrator":
#   powershell -ExecutionPolicy Bypass -File C:\Users\ADMIN\.gemini\antigravity\scratch\kindle-dash\setup_windows.ps1
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pyw = (Get-Command pythonw.exe -ErrorAction Stop).Source

# 1) Mở cổng 8080 trong mạng nội bộ để Kindle tải được ảnh trực tiếp khi PC đang bật
if (-not (Get-NetFirewallRule -DisplayName "Kindle Dash 8080" -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName "Kindle Dash 8080" -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow -Profile Private,Domain,Public | Out-Null
}

# 2) Tự chạy server.py khi đăng nhập Windows (chạy ẩn)
$action  = New-ScheduledTaskAction -Execute $pyw -Argument "`"$dir\server.py`"" -WorkingDirectory $dir
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$set     = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit 0 -RestartCount 99 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "KindleDash" -Action $action -Trigger $trigger -Settings $set -Force | Out-Null
Start-ScheduledTask -TaskName "KindleDash"

# 3) Nếu đã có cloud_url.txt thì tự chạy pc_push.py để đẩy CPU/GPU/RAM + Antigravity usage lên Cloud 24/7
$cloudFile = Join-Path $dir "cloud_url.txt"
if (Test-Path $cloudFile) {
    $actPush = New-ScheduledTaskAction -Execute $pyw -Argument "`"$dir\pc_push.py`"" -WorkingDirectory $dir
    Register-ScheduledTask -TaskName "KindleDashCloudPush" -Action $actPush -Trigger $trigger -Settings $set -Force | Out-Null
    Start-ScheduledTask -TaskName "KindleDashCloudPush"
    Write-Host "Da bat dong bo Cloud 24/7 (pc_push.py)."
}

Write-Host "Xong! Da mo cong 8080 va bat KindleDash."
