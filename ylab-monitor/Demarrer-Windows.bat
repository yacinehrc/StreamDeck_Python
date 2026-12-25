@echo off
rem Lance le dashboard Y-LAB Monitor sur ce PC. Garde cette fenetre ouverte.
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py -3
%PY% --version >nul 2>nul || (echo Python est absent. Installe-le depuis python.org puis relance. & pause & exit /b 1)
if not exist data\config.json %PY% server.py setup
start "" /b cmd /c "timeout /t 3 >nul & start http://localhost:8099"
%PY% server.py
pause
