@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
 echo Install Python 3.12 from python.org first.
 pause
 exit /b 1
)
if not exist ".venv\Scripts\python.exe" py -3.12 -m venv .venv
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pip install websocket-client
if errorlevel 1 exit /b 1
if not exist data mkdir data
set PAPER_EXCHANGE=bitget
set PAPER_BACKUP_DIR=%CD%\data\backups
:restart
".venv\Scripts\python.exe" -m v4.futures_runner --db data\bitget.sqlite
echo Worker stopped. Restarting in 15 seconds. Close this window to stop.
timeout /t 15 /nobreak >nul
goto restart
