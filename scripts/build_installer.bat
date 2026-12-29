@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0\.."

echo ============================================================
echo  Step 1: Building Standalone Executable via build_exe.bat
echo ============================================================
call "scripts\build_exe.bat"
if errorlevel 1 (
    echo [ERROR] build_exe.bat failed. Cannot continue installer build.
    exit /b 1
)

echo.
echo ============================================================
echo  Step 2: Locating Inno Setup 6 Compiler (ISCC.exe)
echo ============================================================
set "ISCC_PATH="

if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" (
    set "ISCC_PATH=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
) else if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" (
    set "ISCC_PATH=%ProgramFiles%\Inno Setup 6\ISCC.exe"
) else if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" (
    set "ISCC_PATH=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
) else (
    for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do (
        if not defined ISCC_PATH set "ISCC_PATH=%%I"
    )
)

if not defined ISCC_PATH (
    echo [INFO] Inno Setup 6 ^(ISCC.exe^) was not found on this machine.
    echo [INFO] Your standalone executable is ready at:
    echo        dist\CryptoStockPortfolioTracker.exe
    echo [INFO] To build the Windows Setup Installer ^(.exe^), install Inno Setup 6 from:
    echo        https://jrsoftware.org/isdl.php
    exit /b 0
)

echo [INFO] Found ISCC.exe at: "%ISCC_PATH%"
"%ISCC_PATH%" "installer\setup.iss"
if errorlevel 1 (
    echo [ERROR] Inno Setup compilation failed.
    exit /b 1
)

echo [SUCCESS] Windows Installer built at: dist_installer\CryptoStockPortfolioTracker_Setup.exe
exit /b 0
