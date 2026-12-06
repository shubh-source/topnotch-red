@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\pythonw.exe" goto launch

echo First-time setup: locating Python...
set "PY_EXE="
set "PY_ARGS="

python --version >nul 2>nul
if %errorlevel%==0 (
    set "PY_EXE=python"
)

if not defined PY_EXE (
    py -3 --version >nul 2>nul
    if %errorlevel%==0 (
        set "PY_EXE=py"
        set "PY_ARGS=-3"
    )
)

if not defined PY_EXE (
    for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
        if exist "%%D\python.exe" set "PY_EXE=%%D\python.exe"
    )
)

if not defined PY_EXE (
    where winget >nul 2>nul
    if %errorlevel%==0 (
        echo Installing Python 3.12 via winget...
        winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
        for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
            if exist "%%D\python.exe" set "PY_EXE=%%D\python.exe"
        )
    )
)

if not defined PY_EXE (
    echo Downloading Python 3.12 directly from python.org...
    powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile \"$env:TEMP\python-installer.exe\""
    if exist "%TEMP%\python-installer.exe" (
        echo Installing Python 3.12 ^(please wait^)...
        "%TEMP%\python-installer.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_pip=1
        del "%TEMP%\python-installer.exe" >nul 2>nul
        for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
            if exist "%%D\python.exe" set "PY_EXE=%%D\python.exe"
        )
    )
)

if not defined PY_EXE (
    echo.
    echo Could not find or install Python automatically.
    echo Please install Python 3.12 from https://www.python.org/downloads/
    echo ^(Check "Add Python to PATH" during setup^) and run this file again.
    echo.
    pause
    exit /b 1
)

echo Creating virtual environment...
"!PY_EXE!" !PY_ARGS! -m venv "%~dp0.venv"
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Failed to create virtual environment.
    pause
    exit /b 1
)

echo Installing required packages ^(PySide6, psutil^)...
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
