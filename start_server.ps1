# 小满手机版 — 服务端启动脚本
# 用法: .\start_server.ps1                  (仅本机访问)
#       .\start_server.ps1 --host 0.0.0.0   (允许手机访问)
#       .\start_server.ps1 --port 9000      (自定义端口)

$ErrorActionPreference = "Continue"
$ProjectDir = "C:\Users\xhcat\Desktop\HIL学习资料\xiaoman_pet"

Set-Location $ProjectDir

# 激活虚拟环境 (如果存在)
if (Test-Path "venv\Scripts\Activate.ps1") {
    . .\venv\Scripts\Activate.ps1
}

Write-Host "启动小满手机版服务端..."
python server/main.py @args
pause
