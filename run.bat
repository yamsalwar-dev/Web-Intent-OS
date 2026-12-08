@echo off
setlocal EnableExtensions

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" goto :missing_venv
if not exist ".venv\pyvenv.cfg" goto :broken_venv

".venv\Scripts\python.exe" -c "import uvicorn, fastapi, browser_use" >nul 2>&1
if errorlevel 1 goto :missing_deps
goto :run_app

:broken_venv
echo [WARN] Detected broken virtual environment (missing .venv\pyvenv.cfg).
goto :repair_or_fail

:missing_venv
echo [WARN] Virtual environment not found at ".venv".
goto :repair_or_fail

:missing_deps
echo [WARN] Required packages are missing from ".venv".

:repair_or_fail
where uv >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Please create/repair .venv with Python 3.12 and install dependencies:
    echo   py -3.12 -m venv .venv
    echo   .venv\Scripts\pip install browser-use==1.0.9 fastapi==0.165.2 uvicorn==0.55.0 jinja2==3.1.6 pydantic==2.14.3 python-dotenv==1.2.4 python-multipart==0.0.34 httpx==0.29.0
    pause
    exit /b 1
)
echo [INFO] Bootstrapping .venv dependencies with uv...
if not exist ".venv\pyvenv.cfg" (
    uv venv --python 3.12
    if errorlevel 1 (
        echo [ERROR] Could not create .venv. Remove the broken .venv folder and re-run run.bat.
        pause
        exit /b 1
    )
)
uv pip install --python ".venv\Scripts\python.exe" browser-use==1.0.9 fastapi==0.165.2 uvicorn==0.55.0 jinja2==3.1.6 pydantic==2.14.3 python-dotenv==1.2.4 python-multipart==0.0.34 httpx==0.29.0
if errorlevel 1 (
    echo [ERROR] Dependency installation failed.
    pause
    exit /b 1
)

:run_app
if not exist ".env" (
    if exist ".env.example" (
        copy /Y ".env.example" ".env" >nul
        echo [INFO] Created .env from .env.example. Edit .env to add your LLM API key if needed.
    )
)

if "%APP_HOST%"=="" set "APP_HOST=127.0.0.1"
if "%APP_PORT%"=="" set "APP_PORT=8000"
if "%WEB_PORT%"=="" set "WEB_PORT=3000"
set "BACKEND_URL=http://%APP_HOST%:%APP_PORT%"

where npm >nul 2>&1
if errorlevel 1 (
    echo [WARN] Node/npm not found on PATH; running FastAPI backend only at http://%APP_HOST%:%APP_PORT%
    if /i not "%OPEN_BROWSER%"=="0" (
        start "" /b cmd /c "timeout /t 2 /nobreak >nul && start http://%APP_HOST%:%APP_PORT%"
    )
    ".venv\Scripts\python.exe" -m uvicorn app.main:app --host %APP_HOST% --port %APP_PORT%
    exit /b %ERRORLEVEL%
)

if not exist "frontend\node_modules" (
    echo [INFO] Installing Next.js frontend dependencies...
    call npm --prefix frontend install
    if errorlevel 1 (
        echo [ERROR] Frontend npm install failed.
        pause
        exit /b 1
    )
)

if not exist "frontend\.next\BUILD_ID" (
    echo [INFO] Building Next.js SSR frontend...
    call npm --prefix frontend run build
    if errorlevel 1 (
        echo [ERROR] Frontend Next.js build failed.
        pause
        exit /b 1
    )
)

echo Starting BrowserFlow Backend (http://%APP_HOST%:%APP_PORT%) and Next.js SSR UI (http://127.0.0.1:%WEB_PORT%)
echo Press Ctrl+C to stop.
echo.

start "BrowserFlow Backend" /b ".venv\Scripts\python.exe" -m uvicorn app.main:app --host %APP_HOST% --port %APP_PORT%

if /i not "%OPEN_BROWSER%"=="0" (
    start "" /b cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:%WEB_PORT%"
)

call npm --prefix frontend run start -- -H 127.0.0.1 -p %WEB_PORT%
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [ERROR] Server exited with code %EXIT_CODE%.
    pause
)

exit /b %EXIT_CODE%
