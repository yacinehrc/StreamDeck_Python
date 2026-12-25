@echo off
rem Lance le dashboard Y-LAB Monitor puis le StreamDeck.
cd /d "%~dp0"
start "Y-LAB Monitor" cmd /c ylab-monitor\Demarrer-Windows.bat
if not exist ylab-monitor\data\config.json (
  echo Premiere fois : choisis tes mots de passe dans l'autre fenetre, puis appuie ici sur une touche.
  pause
)
call Lancer_StreamDeck.bat
