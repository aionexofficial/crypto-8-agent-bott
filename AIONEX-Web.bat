@echo off
cd /d "%~dp0"
git pull --ff-only origin main || goto fail
if not exist .desktop-venv\Scripts\python.exe py -3.12 -m venv .desktop-venv
.desktop-venv\Scripts\python.exe -m pip install "websockets>=14,<16" "ccxt>=4.4,<5" "defusedxml>=0.7.1,<1" || goto fail
.desktop-venv\Scripts\python.exe -m pip uninstall -y orjson || goto fail
.desktop-venv\Scripts\python.exe -m pip check || goto fail
.desktop-venv\Scripts\python.exe web_terminal.py
:fail
pause
