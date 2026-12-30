@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set "UV_PYTHON_INSTALL_DIR=%CD%\.runtime"
set "UV_CACHE_DIR=%CD%\.cache"
set "UV_LINK_MODE=copy"
set "UV=.bootstrap\bin\uv.exe"
echo NEXUS AI - Local setup and repair
echo Project location: "%CD%"
echo Only this directory will be used for the runtime and libraries.
echo Downloads: uv 15.9 MB, Python about 23 MB, Windows packages about 260 MB.
echo Additional local models are selectable in Setup. Ctrl+C cancels. Re-run for repair.
if /i "%~1"=="--prepare" goto prepare
choice /C YN /M "Install or verify these project dependencies"
if errorlevel 2 exit /b
:prepare
if not exist "%UV%" python.exe -m pip install --disable-pip-version-check --no-cache-dir --target .bootstrap uv==0.14.0
if not exist "%UV%" goto failed
"%UV%" python install 3.12.16 --no-bin --no-registry || goto failed
if not exist .venv\Scripts\python.exe goto create
.venv\Scripts\python.exe -c "import sys;assert sys.version_info[:2]==(3,12)" >nul 2>&1 && goto packages
:create
"%UV%" venv --python 3.12.16 --managed-python .venv || goto failed
:packages
"%UV%" pip install --python .venv\Scripts\python.exe --only-binary :all: -r requirements.lock || goto failed
"%UV%" pip check --python .venv\Scripts\python.exe || goto failed
.venv\Scripts\python.exe -c "import sys,PySide6,sounddevice,win32gui,psutil,faster_whisper,piper_tts,av;assert av.__version__=='16.1.0'" || goto failed
if /i "%~1"=="--prepare" exit /b 0
start "" ".venv\Scripts\pythonw.exe" "main.py" --setup
exit /b 0
:failed
echo Setup incomplete. Check your connection, disk space and Python with pip. Run install.bat again.
if /i not "%~1"=="--prepare" pause
exit /b 1
