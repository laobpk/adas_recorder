@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    .venv\Scripts\python.exe check_service.py
) else (
    python check_service.py
)
pause
