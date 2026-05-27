@echo off
setlocal enabledelayedexpansion

echo ========================================
echo DomiRank异步任务系统一键启动脚本
echo ========================================
echo.

REM 设置颜色
color 0A

REM 检查是否在fastapi目录中
set "CURRENT_DIR=%~dp0"
if not exist "%CURRENT_DIR%main.py" (
    echo [错误] 请确保在fastapi目录中运行此脚本
    echo 当前目录: %CURRENT_DIR%
    echo 未找到main.py文件
    pause
    exit /b 1
)

echo [信息] 当前目录: %CURRENT_DIR%
echo.

REM 函数：显示步骤
:show_step
echo.
echo ========================================
echo 步骤 %1: %2
echo ========================================
echo.
goto :eof

REM ========================================
REM 步骤1：检查Redis服务
REM ========================================
call :show_step 1 "检查Redis服务状态"

set REDIS_RUNNING=0

REM 方法1：检查Redis服务进程
tasklist /FI "IMAGENAME eq redis-server.exe" 2>nul | find /I "redis-server.exe" >nul
if %errorlevel% equ 0 (
    echo [成功] Redis服务正在运行
    set REDIS_RUNNING=1
) else (
    echo [警告] Redis服务未运行
    echo [信息] 正在尝试启动Redis...

    REM 尝试不同位置的Redis
    set REDIS_PATHS=("C:\Program Files\Redis\redis-server.exe" "C:\redis\redis-server.exe" "redis-server.exe")

    set FOUND_REDIS=0
    for %%R in %REDIS_PATHS% do (
        if exist %%R (
            echo [信息] 找到Redis: %%R
            start "Redis Server" %%R
            timeout /t 3 >nul
            set FOUND_REDIS=1

            REM 再次检查是否启动成功
            tasklist /FI "IMAGENAME eq redis-server.exe" 2>nul | find /I "redis-server.exe" >nul
            if %errorlevel% equ 0 (
                echo [成功] Redis启动成功
                set REDIS_RUNNING=1
            ) else (
                echo [警告] Redis启动可能失败
            )
            goto :redis_check_done
        )
    )

    :redis_check_done
    if !FOUND_REDIS! equ 0 (
        echo [错误] 未找到Redis可执行文件
        echo [信息] 请从以下地址下载Redis for Windows:
        echo [信息] https://github.com/microsoftarchive/redis/releases
        echo [信息] 或使用其他方式启动Redis服务
        echo.
        set /p CONTINUE_WITHOUT_REDIS="是否在没有Redis的情况下继续？(y/n): "
        if /i not "!CONTINUE_WITHOUT_REDIS!"=="y" (
            echo [信息] 脚本终止
            pause
            exit /b 1
        )
    )
)

REM ========================================
REM 步骤2：检查Python环境
REM ========================================
call :show_step 2 "检查Python环境和依赖"

REM 检查Python
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [错误] 未找到Python，请确保已安装Python并添加到PATH
    pause
    exit /b 1
)

python --version
echo.

REM 检查pip
where pip >nul 2>nul
if %errorlevel% neq 0 (
    echo [警告] 未找到pip，尝试使用python -m pip
    set PIP_CMD=python -m pip
) else (
    set PIP_CMD=pip
)

REM 检查关键依赖
echo [信息] 检查关键依赖包...
set MISSING_DEPS=0

for %%P in (celery redis eventlet) do (
    %PIP_CMD% show %%P >nul 2>nul
    if %errorlevel% neq 0 (
        echo [警告] 依赖包 %%P 未安装
        set MISSING_DEPS=1
    ) else (
        echo [成功] %%P 已安装
    )
)

if !MISSING_DEPS! equ 1 (
    echo.
    set /p INSTALL_DEPS="是否自动安装缺失的依赖？(y/n): "
    if /i "!INSTALL_DEPS!"=="y" (
        echo [信息] 正在安装依赖包...
        %PIP_CMD% install -r requirements.txt
        if %errorlevel% neq 0 (
            echo [警告] 依赖安装可能失败
        )
    ) else (
        echo [警告] 依赖不完整，部分功能可能无法正常工作
    )
)

REM ========================================
REM 步骤3：启动Celery Worker
REM ========================================
call :show_step 3 "启动Celery Worker"

echo [信息] 正在启动Celery Worker...
echo [信息] 队列配置: high_priority, medium_priority, default
echo.

REM 创建启动Celery的命令
set CELERY_CMD=celery -A celery_app worker --loglevel=info --pool=eventlet -Q high_priority,medium_priority,default

REM 启动新的CMD窗口运行Celery
echo [信息] 启动Celery Worker窗口...
start "Celery Worker - Async Task Processor" cmd /c "cd /d "%CURRENT_DIR%" && echo [Celery] Starting... && echo [Celery] Command: %CELERY_CMD% && echo [Celery] Work dir: %CD% && echo. && %CELERY_CMD%"

echo [成功] Celery Worker已启动（新窗口）
timeout /t 2 >nul

REM ========================================
REM 步骤4：启动FastAPI应用
REM ========================================
call :show_step 4 "启动FastAPI应用"

echo [信息] 正在启动FastAPI应用...
echo [信息] API文档: http://localhost:8000/docs
echo [信息] 监控端点: http://localhost:8000/monitoring/stats
echo [信息] 缓存管理: http://localhost:8000/cache/stats
echo.

REM 启动新的CMD窗口运行FastAPI
echo [信息] 启动FastAPI Server窗口...
start "FastAPI Server - DomiRank Analysis" cmd /c "cd /d "%CURRENT_DIR%" && echo [FastAPI] Starting... && echo [FastAPI] API Docs: http://localhost:8000/docs && echo [FastAPI] Work dir: %CD% && echo. && uvicorn main:app --reload"

echo [成功] FastAPI应用已启动（新窗口）
timeout /t 2 >nul

REM ========================================
REM 步骤5：可选 - 启动Flower监控
REM ========================================
call :show_step 5 "可选组件配置"

echo [信息] 可选组件:
echo [信息] 1. Flower监控面板 - 任务监控和管理
echo [信息] 2. Prometheus + Grafana - 性能指标可视化
echo.

set /p START_FLOWER="是否启动Flower监控面板？(y/n): "
if /i "!START_FLOWER!"=="y" (
    echo [信息] 正在启动Flower监控...
    echo [信息] Flower地址: http://localhost:5555

    %PIP_CMD% show flower >nul 2>nul
    if %errorlevel% neq 0 (
        echo [信息] Flower未安装，正在安装...
        %PIP_CMD% install flower
    )

    echo [信息] 启动Flower监控窗口...
    start "Flower Monitor - Celery Task Monitor" cmd /c "cd /d "%CURRENT_DIR%" && echo [Flower] Starting... && echo [Flower] Monitor: http://localhost:5555 && echo [Flower] Work dir: %CD% && echo. && flower -A celery_app --port=5555"

    echo [成功] Flower监控已启动（新窗口）
) else (
    echo [信息] 跳过Flower监控启动
)

REM ========================================
REM 步骤6：显示服务状态
REM ========================================
call :show_step 6 "服务状态汇总"

echo [成功] 所有服务启动完成！
echo.
echo ========================================
echo 服务访问地址汇总
echo ========================================
echo.
echo 主要服务：
echo 1. FastAPI应用      - http://localhost:8000
echo 2. API文档         - http://localhost:8000/docs
echo 3. 异步任务管理     - http://localhost:8000/docs#/异步任务管理端点
echo.
echo 监控和管理：
echo 4. 缓存统计        - http://localhost:8000/cache/stats
echo 5. 性能监控        - http://localhost:8000/monitoring/stats
echo 6. 缓存健康检查    - http://localhost:8000/cache/health
echo.
if "!START_FLOWER!"=="y" (
echo 7. Flower监控      - http://localhost:5555
echo.
)
echo 异步任务端点：
echo - POST /topology/analysis/domirank/async
echo - WebSocket进度    - /ws/tasks/{task_id}/progress
echo.
echo ========================================
echo 重要提示
echo ========================================
echo.
echo 1. Redis状态       : !REDIS_RUNNING! (1=运行中, 0=未运行)
echo 2. Celery Worker   : 已启动（独立窗口）
echo 3. FastAPI应用     : 已启动（独立窗口）
echo 4. 依赖完整性      : !MISSING_DEPS! (1=有缺失, 0=完整)
echo.
echo 注意：
echo - 请勿关闭服务窗口，否则服务将停止
echo - 要停止服务，直接关闭对应的CMD窗口
echo - 重启服务时，请先停止所有服务再重新运行此脚本
echo.
echo ========================================
echo 脚本执行完成
echo ========================================

echo.
echo 按任意键查看快速测试命令...
pause >nul

echo.
echo ========================================
echo 快速测试命令
echo ========================================
echo.
echo 1. 测试缓存系统：
echo    curl -X GET "http://localhost:8000/cache/health"
echo.
echo 2. 测试监控系统：
echo    curl -X GET "http://localhost:8000/monitoring/stats"
echo.
echo 3. 测试API端点（需要数据集）：
echo    curl -X POST "http://localhost:8000/topology/analysis/domirank/async?dataset_id=test&analytical=true"
echo.
echo 按任意键退出...
pause >nul

exit /b 0

REM ========================================
REM 函数定义
REM ========================================

