# 小满桌宠 — 桌面版启动脚本
$ErrorActionPreference = "Continue"
$ProjectDir = "C:\Users\xhcat\Desktop\HIL学习资料\xiaoman_pet"

Set-Location $ProjectDir

# 激活虚拟环境 (如果存在)
if (Test-Path "venv\Scripts\Activate.ps1") {
    . .\venv\Scripts\Activate.ps1
}

Write-Host "启动小满桌面版..."
python -u main.py
pause
