@echo off
rem Uruchamia okno startowe bez okna konsoli.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" launcher.py
