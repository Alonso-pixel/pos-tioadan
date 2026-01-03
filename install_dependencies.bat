@echo off
REM Installation script for Telegram Notification Service
REM This script installs required Python dependencies and sets up the environment

title Telegram Notification Service - Setup
color 0A

echo ============================================================
echo   Telegram Notification Service - Setup
echo ============================================================
echo.

REM Check if Python is installed
echo [1/4] Checking Python installation...
python --version >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: Python is not installed or not in PATH!
    echo Please install Python 3.7 or later from https://www.python.org/
    echo.
    pause
    exit /b 1
)

python --version
echo OK - Python is installed
echo.

REM Install dependencies
echo [2/4] Installing Python dependencies...
echo Installing: requests, pytz
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo ERROR: Failed to install dependencies!
    echo Please check your internet connection and try again.
    echo.
    pause
    exit /b 1
)
echo OK - Dependencies installed
echo.

REM Create logs directory
echo [3/4] Creating directory structure...
if not exist "logs" (
    mkdir logs
    echo Created logs\ directory
) else (
    echo logs\ directory already exists
)
echo.

REM Check for config.json
echo [4/4] Checking configuration...
if not exist "config.json" (
    echo.
    echo WARNING: config.json not found!
    echo.
    echo You need to create a config.json file before running the service.
    echo.
    echo Steps:
    echo   1. Copy config.example.json to config.json
    echo   2. Edit config.json and add your Telegram bot token and chat ID
    echo   3. Run test_telegram.py to verify your configuration
    echo   4. Run run_service.bat to start the notification service
    echo.
) else (
    echo OK - config.json found
    echo.
    echo Next step: Run test_telegram.py to verify your Telegram configuration
    echo   Command: python test_telegram.py
    echo.
)

echo ============================================================
echo   Setup Complete!
echo ============================================================
echo.
echo Next steps:
if not exist "config.json" (
    echo   1. Copy config.example.json to config.json
    echo   2. Edit config.json with your Telegram credentials
    echo   3. Run: python test_telegram.py
    echo   4. Run: run_service.bat
) else (
    echo   1. Run: python test_telegram.py
    echo   2. Run: run_service.bat
)
echo.
pause
