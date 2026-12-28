@echo off
setlocal DisableDelayedExpansion
title Bilan posturologique - desinstallation
set "BILAN_SCRIPT=%~dp0desinstaller-poste.ps1"
set "PS51=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%BILAN_SCRIPT%" goto extraire
echo Windows va demander une autorisation : repondre Oui.
"%PS51%" -NoProfile -ExecutionPolicy Bypass -Command "$env:PSModulePath = $PSHOME + '\Modules'; $q = [string][char]34; try { Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -Verb RunAs -Wait -ErrorAction Stop -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File ' + $q + $env:BILAN_SCRIPT + $q); exit 0 } catch { exit 1 }"
if errorlevel 1 goto refusee
echo.
echo La fenetre de desinstallation est fermee. Son resultat est aussi note dans installation.log.
echo Rien d'autre a faire apres "terminee" ou "abandonnee". Sinon, suivre la consigne de l'autre fenetre.
echo Si elle s'est fermee sans rien afficher, Windows a bloque le script.
pause
exit /b 0

:refusee
echo.
echo Autorisation refusee : rien n'a ete touche.
pause
exit /b 1

:extraire
echo Extraire d'abord tout le paquet : clic droit sur le fichier .zip, Extraire tout.
echo Puis relancer Desinstaller depuis le dossier de l'installation.
pause
exit /b 2
