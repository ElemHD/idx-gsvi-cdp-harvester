@echo off
chcp 65001 >nul
title Launch Chrome with Remote Debugging (Port 9222)

echo ===================================================================
echo   Local Browser-Injected GSVI Harvester - Chrome CDP Launcher
echo ===================================================================
echo.

set "CHROME_PATH="
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" (
    set "CHROME_PATH=C:\Program Files\Google\Chrome\Application\chrome.exe"
) else if exist "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" (
    set "CHROME_PATH=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
) else if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" (
    set "CHROME_PATH=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
) else if exist "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" (
    set "CHROME_PATH=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
)

if "%CHROME_PATH%"=="" (
    echo [ERROR] Google Chrome atau Microsoft Edge tidak ditemukan!
    pause
    exit /b 1
)

set "USER_DATA_DIR=%USERPROFILE%\.chrome_gsvi_debug_profile"
if not exist "%USER_DATA_DIR%" (
    mkdir "%USER_DATA_DIR%"
)

echo Menjalankan peramban:
echo   Executable : "%CHROME_PATH%"
echo   Debug Port : 9222
echo   Profile Dir: "%USER_DATA_DIR%"
echo   Target URL : https://trends.google.com/trends/explore?geo=ID
echo.
echo [TIPS] Jika Anda ingin login ke Akun Google, silakan login di jendela peramban ini.
echo.

start "" "%CHROME_PATH%" --remote-debugging-port=9222 --user-data-dir="%USER_DATA_DIR%" "https://trends.google.com/trends/explore?geo=ID"

echo Browser berhasil dibuka! Tunggu beberapa detik, lalu jalankan:
echo   python gsvi_harvester.py
echo.
