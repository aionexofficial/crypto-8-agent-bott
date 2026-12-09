@echo off
setlocal
cd /d "%~dp0"
where git >nul 2>&1 || goto fail
where py >nul 2>&1 || goto fail
git fetch origin main || goto fail
git merge --ff-only origin/main || goto fail
if not exist ".desktop-venv\Scripts\python.exe" (
  py -3.12 -m venv .desktop-venv || goto fail
)
".desktop-venv\Scripts\python.exe" -m pip install "ccxt>=4.4,<5" "websocket-client>=1.8,<2" || goto fail
".desktop-venv\Scripts\python.exe" desktop_terminal.py
exit /b
:fail
echo AIONEX kurulum veya guncelleme hatasi. Git ve Python 3.12 gerekli.
pause
exit /b 1
