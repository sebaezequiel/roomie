@echo off
cd /d "%~dp0"
if not exist .venv (
  py -3.12 -m venv .venv || goto error
  .venv\Scripts\python -m pip install -r requirements.txt || goto error
)
if not exist .env (
  copy .env.example .env >nul
  echo Se creo roomie\.env: completa EXPERIENTIAL_API_KEY y volve a abrir este archivo.
  start "" notepad .env
  pause
  goto :eof
)
start "" /b cmd /c "timeout /t 4 >nul && start http://127.0.0.1:8020"
.venv\Scripts\python -m uvicorn --factory backend.api:app_local --host 127.0.0.1 --port 8020 --timeout-graceful-shutdown 3
goto :eof
:error
echo No se pudo preparar el entorno.
pause
