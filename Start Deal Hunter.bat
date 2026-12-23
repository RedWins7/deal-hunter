@echo off
rem ==========================================================================
rem  Deal Hunter launcher
rem
rem  First run: downloads everything Deal Hunter needs INTO THIS FOLDER:
rem    tools\uv       a small official setup helper (uv, by Astral)
rem    tools\python   Python 3.13 (no installer, nothing added to Windows)
rem    .venv          the libraries Deal Hunter uses (PySide6)
rem  Later runs: just starts the app.
rem  To uninstall completely, delete the DealHunter folder.
rem ==========================================================================
setlocal
cd /d "%~dp0"
title Deal Hunter

set "UV=tools\uv\uv.exe"
set "VPY=.venv\Scripts\python.exe"
set "UV_PYTHON_INSTALL_DIR=%~dp0tools\python"
set "UV_NO_CACHE=1"
set "UV_LINK_MODE=copy"
set "UV_URL=https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"

rem --- Already set up and up to date? Then just start. ---
if not exist "%VPY%" goto setup
fc /b requirements.txt ".venv\installed-requirements.txt" >nul 2>nul || goto setup
"%VPY%" -c "import PySide6.QtWidgets" >nul 2>nul || goto setup
goto launch

:setup
echo ==================================================
echo   Deal Hunter - automatic setup
echo ==================================================
echo Everything is downloaded into this folder. Nothing is
echo installed into Windows. This takes a few minutes the
echo first time and needs an internet connection.
echo.
if not exist tools mkdir tools
if exist "%UV%" goto have_uv

echo Step 1 of 3: downloading the setup helper, about 20 MB...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing -Uri '%UV_URL%' -OutFile 'tools\uv.zip'; Expand-Archive -Force -Path 'tools\uv.zip' -DestinationPath 'tools\uv'" >nul 2>nul
if exist "%UV%" goto have_uv
rem Second way to download, in case PowerShell is blocked on this PC
if not exist tools\uv mkdir tools\uv
curl.exe -L --fail -s -o tools\uv.zip "%UV_URL%" && tar -xf tools\uv.zip -C tools\uv
if not exist "%UV%" goto try_system_python

:have_uv
if exist tools\uv.zip del /q tools\uv.zip
"%VPY%" -c "import sys" >nul 2>nul && goto install_libraries
echo Step 2 of 3: downloading Python 3.13, about 30 MB...
if exist .venv rmdir /s /q .venv
"%UV%" venv .venv --python 3.13 --python-preference only-managed
if errorlevel 1 goto fail

:install_libraries
echo Step 3 of 3: downloading the libraries Deal Hunter needs, about 100 MB...
"%UV%" pip install --python "%VPY%" -r requirements.txt
if errorlevel 1 goto fail
goto setup_done

:try_system_python
rem The helper could not be downloaded. Use Python if it is already installed.
echo The setup helper could not be downloaded. Looking for an installed Python...
set "PY="
py -3.13 -c "import sys" >nul 2>nul && set "PY=py -3.13"
if not defined PY py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>nul && set "PY=python"
if not defined PY goto fail_download
if exist "%VPY%" goto system_install
%PY% -m venv .venv
if errorlevel 1 goto fail
:system_install
"%VPY%" -m pip install -r requirements.txt
if errorlevel 1 goto fail

:setup_done
copy /y requirements.txt ".venv\installed-requirements.txt" >nul
echo.
echo Setup finished. Starting Deal Hunter...

:launch
if not exist ".venv\Scripts\pythonw.exe" goto launch_console
start "" ".venv\Scripts\pythonw.exe" main.py
exit /b 0

:launch_console
start "Deal Hunter" /min "%VPY%" main.py
exit /b 0

:fail_download
echo.
echo COULD NOT DOWNLOAD THE SETUP FILES.
echo Please check that you are connected to the internet, then double-click
echo "Start Deal Hunter.bat" again. If your antivirus or work network blocks
echo downloads from github.com, install Python 3.13 yourself from
echo https://www.python.org/downloads/windows/ - tick "Add python.exe to PATH" -
echo and then run this file again.
echo.
pause
exit /b 1

:fail
echo.
echo SETUP FAILED. Please check your internet connection and try again.
echo If it keeps failing, take a screenshot of this window and send it to your developer.
echo.
pause
exit /b 1
