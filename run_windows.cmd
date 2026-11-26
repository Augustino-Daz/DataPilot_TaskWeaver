@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set "APP_PYTHON=python"
if exist "..\.venv\Scripts\python.exe" set "APP_PYTHON=%~dp0..\.venv\Scripts\python.exe"
if exist ".venv\Scripts\python.exe" set "APP_PYTHON=%~dp0.venv\Scripts\python.exe"
echo Python: %APP_PYTHON%
"%APP_PYTHON%" -m streamlit run app.py
pause
