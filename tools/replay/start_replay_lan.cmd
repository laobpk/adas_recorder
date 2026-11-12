@echo off
cd /d "%~dp0"
echo LAN mode: recordings, GPS and uploads are accessible without a password.
if exist ".venv\Scripts\python.exe" (
    .venv\Scripts\python.exe server.py --host 0.0.0.0 --port 8765
) else (
    python server.py --host 0.0.0.0 --port 8765
)
pause
