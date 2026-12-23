@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3.13 -m venv .venv
if errorlevel 1 goto failed
if not exist .venv\ready (
 .venv\Scripts\python.exe -m pip install -r requirements.txt
 if errorlevel 1 goto failed
 echo OK>.venv\ready
)
echo http://127.0.0.1:8038
.venv\Scripts\python.exe local.py
:failed
pause
