@echo off
chcp 65001 >nul
echo ============================================
echo   论文排版检测系统 — 启动脚本
echo ============================================
echo.
echo 启动后端 Python API 服务 (端口 5000)...
start "论文检测API" cmd /c "cd /d %~dp0word && python server.py --port 5000"

echo 等待后端服务启动...
timeout /t 2 /nobreak >nul

echo 启动前端开发服务器 (端口 3000)...
start "前端界面" cmd /c "cd /d %~dp0web-front && npm run dev"

echo.
echo ============================================
echo   启动完成!
echo   后端 API:  http://127.0.0.1:5000
echo   前端界面:  http://localhost:3000
echo ============================================
echo.
echo 在浏览器中打开 http://localhost:3000 即可使用
echo 关闭本窗口不会停止服务，请分别关闭两个服务窗口
echo.
pause
