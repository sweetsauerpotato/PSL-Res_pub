@echo off
REM PSL Deploy-Smoke-Test — nach jedem Deploy doppelklicken.
REM Prueft den LAUFENDEN Server. start.bat muss also vorher laufen.
chcp 65001 > nul
title PSL Deploy-Smoke-Test

set "ROOT=%~dp0.."
set "PY=%ROOT%\backend\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

echo.
"%PY%" "%~dp0psl_smoke.py"
set CODE=%ERRORLEVEL%

echo.
if "%CODE%"=="0" echo Ergebnis: ALLES OK — Deploy freigegeben.
if "%CODE%"=="2" echo Ergebnis: OK MIT HINWEISEN — Deploy freigegeben, Hinweise oben lesen.
if "%CODE%"=="1" echo Ergebnis: FEHLER — Deploy NICHT freigeben, siehe oben.

echo.
echo Fenster kann jetzt geschlossen werden.
pause > nul
exit /b %CODE%
