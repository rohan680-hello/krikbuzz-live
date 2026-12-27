@echo off
title Krikbuzz Live - AI setup
cd /d "%~dp0"
if exist "..\.venv\Scripts\python.exe" (
    "..\.venv\Scripts\python.exe" start_ai.py
) else if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" start_ai.py
) else (
    python start_ai.py
)
pause
