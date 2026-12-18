@echo off
REM Lanceur du serveur du bilan posturologique.
REM A double-cliquer chaque matin. Laisser la fenetre ouverte.
REM
REM En console ADMINISTRATEUR, donner le chemin complet du python.exe que
REM l'installateur a controle (celui qui est a cote du pythonw.exe affiche par
REM installer-demarrage.ps1), jamais celui du PATH, que n'importe quel programme
REM de la session peut avoir modifie :
REM     demarrer-serveur.bat "C:\Program Files\Python313\python.exe"

cd /d "%~dp0"
title Bilan posturologique - serveur

set "PYTHON=python"
if not "%~1"=="" set "PYTHON=%~1"

REM Niveau d'integrite eleve ou systeme du jeton (SID non traduits) : une propriete du
REM jeton, qui ne depend d'aucun service (l'ancienne detection exigeait le service Serveur).
whoami /groups | findstr /c:"S-1-16-12288" /c:"S-1-16-16384" >nul 2>&1
if not errorlevel 1 if "%~1"=="" (
    echo.
    echo Console administrateur : donner le chemin complet du python.exe controle
    echo par l'installateur, par exemple :
    echo     demarrer-serveur.bat "C:\Program Files\Python313\python.exe"
    echo Le Python du PATH n'a pas ete controle : il ne s'execute pas ici.
    echo.
    echo Appuyez sur une touche pour fermer cette fenetre.
    pause >nul
    exit /b 1
)

"%PYTHON%" serveur\serveur.py
if errorlevel 1 (
    echo.
    echo Le serveur s^'est arrete sur une erreur. Voir le message ci-dessus.
)

echo.
echo Appuyez sur une touche pour fermer cette fenetre.
pause >nul
