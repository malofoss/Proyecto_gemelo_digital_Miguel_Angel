@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Gemelo Z400 - simulador
set PYTHONUTF8=1
echo Simulando 8 km de Samil a Oia, 10 veces mas rapido, con anomalias...
.venv\Scripts\python -m servicios.simulador --modo vivo --factor 10 --hasta-km 8 --anomalias
echo El viaje se cerrara 30 s despues de la ultima posicion.
pause
