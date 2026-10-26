@echo off
rem Startet Muezza aus dem Quellcode mit Adminrechten (UAC-Abfrage).
cd /d "%~dp0"
powershell -NoProfile -Command "Start-Process -FilePath '%~dp0.venv\Scripts\pythonw.exe' -ArgumentList '-m','muezza.presentation.account_manager.main' -WorkingDirectory '%~dp0' -Verb RunAs"
