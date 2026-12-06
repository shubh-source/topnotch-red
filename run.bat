@echo off
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\pythonw.exe" goto launch

echo First-time setup: creating Python virtual environment...
where python >nul 2>nul
if %errorlevel%==0 (
    python -m venv "%~dp0.venv"
) else (
    where py >nul 2>nul
    if %errorlevel%==0 (
        py -3 -m venv "%~dp0.venv"
    ) else (
        echo.
        echo Python is not installed on this PC!
        echo Please install Python 3.10+ from https://www.python.org/downloads/
        echo (Make sure to check "Add Python to PATH" during installation.^)
        echo.
        pause
        exit /b 1
    )
)

echo Installing required packages (PySide6, psutil)...
"%~dp0.venv\Scripts\python.exe" -m pip install --upgrade pip
"%~dp0.venv\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
    echo.
    echo Package installation failed. Please check your internet connection and try again.
    pause
    exit /b 1
)

:launch
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0main.py"
