@echo off
chcp 65001 >nul
title 外网服务器 (Flask + Cloudflare)

:: 切换到脚本所在目录（确保 Flask 路径正确）
cd /d "%~dp0"

:: ---------- 检查 Python ----------
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到 Python，请确保已安装并加入 PATH。
    pause & exit /b 1
)

:: ---------- 检查 app.py ----------
if not exist "app.py" (
    echo [错误] 找不到 app.py，请将脚本放在项目根目录。
    pause & exit /b 1
)

:: ---------- 检查 cloudflared（全局 PATH 或当前目录） ----------
where cloudflared >nul 2>&1
if errorlevel 1 (
    if not exist "cloudflared.exe" (
        echo [错误] 找不到 cloudflared。
        echo 请确认已通过 MSI 安装，或将 cloudflared.exe 放在当前目录。
        pause & exit /b 1
    )
    set CF_CMD=cloudflared.exe
) else (
    set CF_CMD=cloudflared
)

:: ---------- 启动 Flask（后台） ----------
echo [1/3] 正在启动 Flask 服务器...
start /b python app.py > flask.log 2>&1

:: ---------- 等待 Flask 端口就绪 ----------
echo [2/3] 等待 Flask 就绪（检测 localhost:8000）...
set /a tries=0
:waitloop
timeout /t 1 /nobreak >nul
set /a tries+=1

:: 优先使用 curl，否则用 PowerShell
where curl >nul 2>&1
if %errorlevel% equ 0 (
    curl -s --connect-timeout 1 http://127.0.0.1:8000 >nul 2>&1
    if %errorlevel% equ 0 goto flask_ready
) else (
    powershell -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8000' -TimeoutSec 1; exit 0 } catch { exit 1 }" >nul 2>&1
    if %errorlevel% equ 0 goto flask_ready
)

if %tries% geq 30 (
    echo [警告] 等待超时，Flask 可能未完全启动，尝试继续...
    goto flask_ready
)
goto waitloop

:flask_ready
echo [成功] Flask 已就绪

:: ---------- 启动 Cloudflare 隧道 ----------
echo [3/3] 启动 Cloudflare 隧道...
echo ========================================
echo  外网地址正在生成，请复制下方链接：
echo ========================================
%CF_CMD% tunnel --url http://localhost:8000

pause