@echo off
echo ========================================
echo DomiRank异步任务系统一键停止脚本
echo ========================================
echo.

color 0C

echo [信息] 正在停止所有服务...
echo.

REM 步骤1：停止Flower监控
echo [信息] 停止Flower监控...
taskkill /FI "WINDOWTITLE eq Flower Monitor*" /F >nul 2>nul
taskkill /IM python.exe /FI "WINDOWTITLE eq Flower Monitor*" /F >nul 2>nul
echo [成功] Flower监控已停止

REM 步骤2：停止FastAPI应用
echo [信息] 停止FastAPI应用...
taskkill /FI "WINDOWTITLE eq FastAPI Server*" /F >nul 2>nul
taskkill /IM python.exe /FI "WINDOWTITLE eq FastAPI Server*" /F >nul 2>nul
taskkill /IM uvicorn.exe /F >nul 2>nul
echo [成功] FastAPI应用已停止

REM 步骤3：停止Celery Worker
echo [信息] 停止Celery Worker...
taskkill /FI "WINDOWTITLE eq Celery Worker*" /F >nul 2>nul
taskkill /IM python.exe /FI "WINDOWTITLE eq Celery Worker*" /F >nul 2>nul
taskkill /IM celery.exe /F >nul 2>nul
echo [成功] Celery Worker已停止

REM 步骤4：停止Redis服务（可选）
echo.
set /p STOP_REDIS="是否停止Redis服务？(y/n): "
if /i "%STOP_REDIS%"=="y" (
    echo [信息] 停止Redis服务...
    taskkill /IM redis-server.exe /F >nul 2>nul
    echo [成功] Redis服务已停止
) else (
    echo [信息] Redis服务保持运行
)

echo.
echo ========================================
echo 服务停止完成
echo ========================================
echo.
echo 已停止的服务：
echo 1. Flower监控（如果正在运行）
echo 2. FastAPI应用
echo 3. Celery Worker
if "%STOP_REDIS%"=="y" (
echo 4. Redis服务
)
echo.
echo 注意：
echo - 服务已强制终止，未保存的数据可能会丢失
echo - 要重新启动服务，请运行 start_async_system.bat
echo.
echo 按任意键退出...
pause >nul

exit /b 0