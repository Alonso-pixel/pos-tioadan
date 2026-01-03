@echo off
REM Launcher script for Telegram Notification Service
REM This script starts the notification service and keeps the console window open

title Telegram Notification Service - Running
color 0B

echo ============================================================
echo   Telegram Notification Service
echo ============================================================
echo.
echo Starting service...
echo Press Ctrl+C to stop
echo.

REM Check if config.json exists
if not exist "config.json" (
    echo ERROR: config.json not found!
    echo.
    echo Please create config.json before running the service:
    echo   1. Copy config.example.json to config.json
    echo   2. Edit config.json with your Telegram credentials
    echo   3. Run: python test_telegram.py to verify
    echo.
    pause
    exit /b 1
)

REM Run the notification service
python notification_service.py

REM This will be reached if the service exits
echo.
echo ============================================================
echo Service stopped
echo ============================================================
echo.
pause
