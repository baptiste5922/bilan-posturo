@echo off
setlocal
title Repetition des mises a jour
set "PY=%ProgramFiles%\Python314\python.exe"
if not exist "%PY%" (
    echo Python 3.14 n'est pas installe pour tous les utilisateurs.
    echo Reprendre le guide a l'etape Python.
    pause
    exit /b 1
)
net session >nul 2>&1
if errorlevel 1 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)
cd /d "%~dp0"
"%PY%" -B "%~dp0repetition.py"
pause
