@echo off
REM Build script for POS Application executable
REM This creates a single .exe file

title Building POS Executable...

echo ============================================================
echo   Building POS Application Executable
echo ============================================================
echo.

REM Clean previous builds
echo [1/3] Cleaning previous builds...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"
if exist "pos_app.spec" del /q "pos_app.spec"
echo OK - Cleaned
echo.

REM Build executable
echo [2/3] Building executable with PyInstaller...
echo This may take 2-5 minutes...
pyinstaller --onefile --windowed --name="POS_TioAdan" ^
  --hidden-import=openpyxl ^
  --hidden-import=fpdf ^
  pos_app.py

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
echo   Executable created: dist\POS_TioAdan.exe
echo ============================================================
echo.
echo The executable is in the 'dist' folder.
echo You can distribute just the .exe file.
echo.
echo IMPORTANT: The .exe will create these folders on first run:
echo   - pos_inventory.db (database)
echo   - receipts/ (PDF receipts)
echo   - reports/ (daily reports)
echo   - error_logs/ (import errors)
echo.
pause
