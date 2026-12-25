@echo off
title StreamDeck Python
chcp 65001 >nul

rem ---- 1. Trouver deck_companion.py --------------------------------
set "DECK="
if exist "%~dp0deck_companion.py" set "DECK=%~dp0"
if not defined DECK if exist "%~dp0StreamDeck_Python\deck_companion.py" set "DECK=%~dp0StreamDeck_Python\"
if not defined DECK (
  echo Recherche du dossier StreamDeck...
  for %%R in ("%USERPROFILE%\Desktop" "%USERPROFILE%\Downloads" "%USERPROFILE%\Documents" "%USERPROFILE%\OneDrive\Bureau" "%USERPROFILE%\OneDrive\Desktop") do (
    if not defined DECK if exist "%%~R" (
      for /f "delims=" %%F in ('dir /s /b "%%~R\deck_companion.py" 2^>nul') do if not defined DECK set "DECK=%%~dpF"
    )
  )
)
if not defined DECK (
  echo.
  echo [ERREUR] deck_companion.py introuvable.
  echo Place ce fichier .bat dans le dossier StreamDeck_Python, a cote de deck_companion.py.
  pause
  exit /b 1
)
cd /d "%DECK%"
echo Dossier : %DECK%

rem ---- 2. Verifier Python -------------------------------------------
where py >nul 2>nul
if errorlevel 1 (
  echo [ERREUR] Python introuvable. Installe-le depuis python.org en cochant "Add python.exe to PATH".
  pause
  exit /b 1
)

rem ---- 3. Installer les modules la premiere fois --------------------
py -c "import psutil, serial" >nul 2>nul
if errorlevel 1 (
  echo Installation des modules necessaires, une seule fois...
  py -m pip install -q -r requirements.txt
)

rem ---- 4. Lancer ------------------------------------------------------
echo.
echo Lancement du StreamDeck... (ferme cette fenetre ou Ctrl+C pour arreter)
echo.
py deck_companion.py --open
echo.
echo Le StreamDeck s'est arrete.
pause
