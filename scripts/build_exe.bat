@echo off
REM ============================================================
REM  Study & Habit Tracker — PyInstaller Build Script
REM ============================================================
REM  Run from the project root:
REM    scripts\build_exe.bat
REM ============================================================

echo.
echo ========================================
echo   Building Study Tracker Desktop App
echo ========================================
echo.

REM Navigate to project root
cd /d "%~dp0\.."

REM Check pyinstaller is installed
where pyinstaller >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] pyinstaller not found. Install it with:
    echo   pip install pyinstaller
    pause
    exit /b 1
)

echo [1/3] Cleaning previous builds...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist StudyTracker.spec del StudyTracker.spec

echo [2/3] Running PyInstaller...
pyinstaller ^
    --onefile ^
    --noconsole ^
    --name "StudyTracker" ^
    --add-data ".env;." ^
    --add-data "database;database" ^
    --add-data "desktop;desktop" ^
    --hidden-import "customtkinter" ^
    --hidden-import "PIL" ^
    --hidden-import "psycopg2" ^
    --collect-all "customtkinter" ^
    desktop/app.py

echo.
if exist dist\StudyTracker.exe (
    echo [3/3] Build SUCCESSFUL!
    echo.
    echo   Output: dist\StudyTracker.exe
    echo.
    echo   IMPORTANT: Make sure your .env file is in the
    echo   same directory as the .exe when running it.
    echo.
) else (
    echo [ERROR] Build FAILED. Check the output above.
)

pause
