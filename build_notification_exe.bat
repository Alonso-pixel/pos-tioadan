@echo off
REM Build script for Telegram Notification Service executable
REM This creates a single .exe file for background monitoring

title Building Telegram Notifications Executable...

echo ============================================================
echo   Building Telegram Notification Service Executable
echo ============================================================
echo.

REM Clean previous builds
echo [1/3] Cleaning previous builds...
if exist "build" rmdir /s /q "build"
if exist "dist\TelegramNotifications.exe" del /q "dist\TelegramNotifications.exe"
if exist "notification_service.spec" del /q "notification_service.spec"
echo OK - Cleaned
echo.

REM Build executable
echo [2/3] Building executable with PyInstaller...
echo This may take 2-5 minutes...
pyinstaller --onefile --console --name="TelegramNotifications" ^
  --hidden-import=requests ^
  --hidden-import=pytz ^
  notification_service.py

if errorlevel 1 (
    echo.
    echo ERROR: Build failed!
    echo Check the output above for errors.
    pause
    exit /b 1
)

echo OK - Build complete
echo.

REM Show result
echo [3/3] Build Summary
echo ============================================================
echo   Executable created: dist\TelegramNotifications.exe
echo ============================================================
echo.
echo The executable is in the 'dist' folder.
echo.
echo DEPLOYMENT INSTRUCTIONS:
echo   1. Copy dist\TelegramNotifications.exe to monitoring machine
echo   2. Copy config.json to the same folder
echo   3. Run TelegramNotifications.exe
echo.
echo IMPORTANT: The .exe will create these on first run:
echo   - notification_state.db (tracks sent notifications)
echo   - logs/ (service logs)
echo.
echo The .exe needs these files in the same directory:
echo   - config.json (Telegram credentials)
echo   - pos_inventory.db (POS database to monitor)
echo.
pause
