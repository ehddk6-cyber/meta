@echo off
setlocal
cd /d "%~dp0"

where streamlit >nul 2>nul
if errorlevel 1 (
  echo [error] streamlit is not installed.
  echo Install with: python -m pip install -e .[web]
  exit /b 1
)

streamlit run streamlit_app.py
