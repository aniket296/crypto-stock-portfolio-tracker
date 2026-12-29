@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0\.."

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Run run_local.bat or create .venv first.
    exit /b 1
)

call ".venv\Scripts\activate.bat"

echo [1/3] Running automated unit test suite ...
pytest -v
if errorlevel 1 (
    echo [ERROR] Unit tests failed. Aborting build.
    exit /b 1
)

echo [2/3] Generating multi-resolution application icon ...
python scripts\generate_icon.py
if errorlevel 1 (
    echo [ERROR] Failed to generate app_icon.ico.
    exit /b 1
)

echo [3/3] Building standalone Windows executable with PyInstaller ...
pyinstaller --clean --noconfirm build_windows.spec
if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    exit /b 1
)

if not exist "dist\CryptoStockPortfolioTracker.exe" (
    echo [ERROR] Expected dist\CryptoStockPortfolioTracker.exe was not produced.
    exit /b 1
)

echo [SUCCESS] Built standalone executable: dist\CryptoStockPortfolioTracker.exe
exit /b 0
