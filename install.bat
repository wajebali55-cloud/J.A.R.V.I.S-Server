@echo off
title JARVIS PC Server Installer - S4 Agent - Haseeb Ali
color 0B
echo.
echo  =====================================================
echo   J.A.R.V.I.S  PC TOOL SERVER  —  S4 AGENT
echo   Created by Haseeb Ali
echo  =====================================================
echo.
echo  NEW IN THIS VERSION:
echo   + Persistent Memory (cross-session)
echo   + Task Queue (priority + cancel)
echo   + Error Recovery (RETRY/SKIP/REPLAN/ABORT)
echo   + File Controller (read/write/copy/move/find)
echo   + Playwright Browser Automation (real click/type)
echo   + Desktop Manager (organize/wallpaper/stats)
echo   + Reminder System (Windows Task Scheduler)
echo.

:: Step 1 - Check Python
echo [1/6] Checking Python...
set "PYTHON_CMD=python"
python --version >nul 2>&1
if %errorlevel% equ 0 goto python_ok

py --version >nul 2>&1
if %errorlevel% equ 0 (set "PYTHON_CMD=py" & goto python_ok)

python3 --version >nul 2>&1
if %errorlevel% equ 0 (set "PYTHON_CMD=python3" & goto python_ok)

for %%P in (
    "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
    "C:\Python313\python.exe"
    "C:\Python312\python.exe"
    "C:\Python311\python.exe"
) do (
    if exist %%P (
        set "PYTHON_CMD=%%~P"
        goto python_found
    )
)

echo.
echo  Python not found! Install from python.org
echo  Check "Add Python to PATH" during install.
pause
exit /b 1

:python_found
for %%P in ("%PYTHON_CMD%") do set "PATH=%%~dpP;%PATH%"

:python_ok
%PYTHON_CMD% --version
echo  Python OK
echo.

:: Step 2 - Install Python packages
echo [2/6] Installing Python packages...
%PYTHON_CMD% -m pip install --upgrade pip --quiet
%PYTHON_CMD% -m pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo  Trying one by one...
    %PYTHON_CMD% -m pip install PyQt5
    %PYTHON_CMD% -m pip install websockets
    %PYTHON_CMD% -m pip install pyautogui
    %PYTHON_CMD% -m pip install psutil
    %PYTHON_CMD% -m pip install Pillow
    %PYTHON_CMD% -m pip install pygetwindow
    %PYTHON_CMD% -m pip install pytesseract
    %PYTHON_CMD% -m pip install playwright
    %PYTHON_CMD% -m pip install pyperclip
    %PYTHON_CMD% -m pip install duckduckgo-search
    %PYTHON_CMD% -m pip install pywinauto
)
echo  Python packages OK
echo.

:: Step 3 - Install Playwright browsers
echo [3/6] Installing Playwright browsers (real browser automation)...
%PYTHON_CMD% -m playwright install chromium
if %errorlevel% equ 0 (
    echo  Playwright Chromium OK
) else (
    echo  Playwright install had issues - browser automation may be limited
    echo  Run manually: python -m playwright install chromium
)
echo.

:: Step 4 - Install Tesseract OCR
echo [4/6] Checking Tesseract OCR...
tesseract --version >nul 2>&1
if %errorlevel% equ 0 (
    echo  Tesseract already installed OK
    goto tesseract_done
)

set "TESS_PATH="
if exist "C:\Program Files\Tesseract-OCR\tesseract.exe"       set "TESS_PATH=C:\Program Files\Tesseract-OCR"
if exist "C:\Program Files (x86)\Tesseract-OCR\tesseract.exe" set "TESS_PATH=C:\Program Files (x86)\Tesseract-OCR"

if not "%TESS_PATH%"=="" (
    setx PATH "%PATH%;%TESS_PATH%" >nul 2>&1
    set "PATH=%PATH%;%TESS_PATH%"
    echo  Tesseract found and PATH fixed OK
    goto tesseract_done
)

echo  Tesseract not found. Trying winget...
winget install UB-Mannheim.TesseractOCR --silent >nul 2>&1
if %errorlevel% equ 0 (
    setx PATH "%PATH%;C:\Program Files\Tesseract-OCR" >nul 2>&1
    echo  Tesseract installed via winget OK
    goto tesseract_done
)

echo  Tesseract auto-install failed. Install manually:
echo  winget install UB-Mannheim.TesseractOCR

:tesseract_done
echo.

:: Step 5 - Desktop shortcut
echo [5/6] Creating Desktop shortcut...
set "JARVIS_PATH=%~dp0jarvis.py"
set "DESKTOP=%USERPROFILE%\Desktop"

echo Set WS = CreateObject("WScript.Shell") > "%TEMP%\mkshortcut.vbs"
echo Set SC = WS.CreateShortcut("%DESKTOP%\JARVIS PC Server.lnk") >> "%TEMP%\mkshortcut.vbs"
echo SC.TargetPath = "%PYTHON_CMD%" >> "%TEMP%\mkshortcut.vbs"
echo SC.Arguments = """%JARVIS_PATH%""" >> "%TEMP%\mkshortcut.vbs"
echo SC.WorkingDirectory = "%~dp0" >> "%TEMP%\mkshortcut.vbs"
echo SC.WindowStyle = 1 >> "%TEMP%\mkshortcut.vbs"
echo SC.Description = "J.A.R.V.I.S S4 Agent PC Tool Server - Haseeb Ali" >> "%TEMP%\mkshortcut.vbs"
echo SC.Save >> "%TEMP%\mkshortcut.vbs"
cscript //nologo "%TEMP%\mkshortcut.vbs"
del "%TEMP%\mkshortcut.vbs" >nul 2>&1
echo  Shortcut created on Desktop
echo.

:: Step 6 - Verify
echo [6/6] Verifying installation...
%PYTHON_CMD% -c "import PyQt5, websockets, pyautogui, psutil, PIL, pygetwindow; print('Core packages OK')" 2>&1
%PYTHON_CMD% -c "from playwright.sync_api import sync_playwright; print('Playwright OK')" 2>&1
%PYTHON_CMD% -c "import pytesseract; print('pytesseract OK')" 2>&1
echo.

echo  =====================================================
echo   INSTALLATION COMPLETE — S4 AGENT READY!
echo  =====================================================
echo.
echo  NEW FEATURES:
echo   memory    — JARVIS remembers you across sessions
echo   files     — read/write/copy/move/find any file
echo   browser   — real click/type in Chrome (Playwright)
echo   desktop   — organize files, set wallpaper
echo   reminders — "remind me at 5pm to call Ahmed"
echo   tasks     — priority queue, cancel any task
echo   recovery  — auto RETRY/SKIP/REPLAN on errors
echo.
echo  HOW TO USE:
echo   1. Double-click "JARVIS PC Server" on Desktop
echo   2. Server starts + Cloudflare tunnel
echo   3. Copy WSS:// URL shown in the app
echo   4. Open https://jarvis-haseeb.vercel.app
echo   5. Settings → paste WSS:// URL → Save
echo.
set /p X="  Launch JARVIS PC Server now? (Y/N): "
if /i "%X%"=="Y" (
    start "" %PYTHON_CMD% "%JARVIS_PATH%"
)
echo.
pause