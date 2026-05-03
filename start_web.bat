@echo off
title LLM-Collab Web
set ROOT=%~dp0

echo ============================================
echo   LLM-Collab - Start Web Interface
echo ============================================
echo.

:: Backend
echo [1/2] Starting FastAPI backend...
start "LLM-Collab API" cmd /c "cd /d %ROOT%llm_collab && python -m uvicorn server.main:app --host 127.0.0.1 --port 8000"

echo         Waiting for backend...
timeout /t 3 /nobreak >nul

:: Frontend
echo [2/2] Starting Vite frontend...
start "LLM-Collab Web" cmd /c "cd /d %ROOT%llm_collab\web && npm run dev"

timeout /t 3 /nobreak >nul

:: Open browser
start http://localhost:5173

echo.
echo   Backend:  http://127.0.0.1:8000
echo   API docs: http://127.0.0.1:8000/docs
echo   Frontend: http://localhost:5173
echo.
echo   Close the two terminal windows to stop all services.
echo ============================================
pause
