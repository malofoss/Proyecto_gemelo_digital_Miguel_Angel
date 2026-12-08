@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Gemelo Z400 - arranque sin Docker
if not exist .venv\Scripts\python.exe (
  echo Creando el entorno virtual con Python 3.13...
  py -3.13 -m venv .venv || goto :error
)
echo Instalando dependencias (la primera vez tarda unos minutos)...
.venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements-dev.txt || goto :error
set GEMELO_CIERRE_S=30
set PYTHONUTF8=1
start "Broker MQTT" .venv\Scripts\python -m amqtt.scripts.broker_script -c herramientas\amqtt_local.yaml
timeout /t 4 >nul
start "Conector" cmd /c "set GD_RUNTIME=%CD%\runtime\conector&& .venv\Scripts\python -m servicios.conector"
timeout /t 4 >nul
start "Gemelo" cmd /c "set GD_RUNTIME=%CD%\runtime\gemelo&& .venv\Scripts\python -m servicios.gemelo"
start "Dashboard" .venv\Scripts\python -m streamlit run app.py --server.headless true --server.port 8501 --browser.gatherUsageStats false
echo.
echo Listo. Dashboard en http://localhost:8501
echo Para simular una salida, ejecuta simular_salida.bat
echo Para parar, cierra las ventanas Broker, Conector, Gemelo y Dashboard.
pause
exit /b 0
:error
echo Ha fallado la instalacion. Revisa el mensaje de arriba.
pause
