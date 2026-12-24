@echo off
REM One-click start: starts the simulator and opens http://localhost:8000
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The Python environment .venv was not found. See README.md, section "Setup".
  pause
  exit /b 1
)
start "" cmd /c "timeout /t 4 /nobreak >nul & start http://localhost:8000"
.venv\Scripts\python.exe -m uvicorn goldsim.server:app --port 8000
pause
