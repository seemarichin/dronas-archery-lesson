@echo off
start "Hastinapur API" cmd /k "python -m uvicorn server.app:app --reload --port 8000"
start "Hastinapur Web" cmd /k "npm.cmd run dev --prefix web"
timeout /t 2 /nobreak >nul
start http://localhost:5173