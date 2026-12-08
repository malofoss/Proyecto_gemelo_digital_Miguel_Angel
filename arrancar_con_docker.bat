@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Gemelo Z400 - arranque con Docker
echo Parando el arranque sin Docker, si esta en marcha (usa los mismos puertos)...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -match 'servicios\.|amqtt|streamlit' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
if not exist .env copy .env.example .env >nul
rem Datos del arranque sin Docker: se pasan a la estructura de Docker (runtime\conector y runtime\gemelo)
if exist runtime\historico.sqlite (
  if not exist runtime\conector mkdir runtime\conector
  move /y runtime\historico.sqlite* runtime\conector\ >nul
  if exist runtime\lago move /y runtime\lago runtime\conector\lago >nul
)
if exist runtime\gemelo.sqlite (
  if not exist runtime\gemelo mkdir runtime\gemelo
  move /y runtime\gemelo.sqlite* runtime\gemelo\ >nul
)
echo Construyendo y arrancando (la primera vez descarga las imagenes y tarda unos minutos)...
docker compose up -d --build || goto :error
echo.
docker compose ps
echo.
echo Listo. Dashboard en http://localhost:8501
echo Simular una salida: docker compose --profile demo run --rm simulador --modo vivo --factor 10 --hasta-km 8 --anomalias
echo Parar: docker compose stop
start "" http://localhost:8501
pause
exit /b 0
:error
echo Ha fallado el arranque con Docker. Revisa el mensaje de arriba (Docker Desktop tiene que estar abierto).
pause
