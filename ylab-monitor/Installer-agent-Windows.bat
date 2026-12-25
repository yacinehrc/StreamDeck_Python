@echo off
rem Installe l'agent sur ce PC (RAM, stockage, temperatures). Le dashboard doit deja tourner.
powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -NoExit -ExecutionPolicy Bypass -File \"%~dp0install-agent.ps1\"'"
