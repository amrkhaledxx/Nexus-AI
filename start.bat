@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\pythonw.exe" goto missing
start "" ".venv\Scripts\pythonw.exe" "main.py"
exit /b 0
:missing
echo Local runtime missing. Run install.bat to repair it.
pause
exit /b 1
