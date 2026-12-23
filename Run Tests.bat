@echo off
setlocal
cd /d "%~dp0"
title Deal Hunter - automatic tests
set "VPY=.venv\Scripts\python.exe"
set "UV_PYTHON_INSTALL_DIR=%~dp0tools\python"
set "UV_NO_CACHE=1"
set "UV_LINK_MODE=copy"
if not exist "%VPY%" goto nosetup
echo Installing the test tool if needed...
if exist "tools\uv\uv.exe" goto with_uv
"%VPY%" -m pip install -q -r requirements-dev.txt
goto run
:with_uv
"tools\uv\uv.exe" pip install -q --python "%VPY%" -r requirements-dev.txt
:run
echo.
echo Running the automatic tests. The last line should say "passed".
echo.
"%VPY%" -m pytest -p no:cacheprovider tests
echo.
pause
exit /b 0

:nosetup
echo Please double-click "Start Deal Hunter.bat" once first, then run this again.
pause
exit /b 1
