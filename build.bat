@echo off
setlocal
cd /d "%~dp0"

if exist "venv\Scripts\python.exe" (
    set "PYTHON=venv\Scripts\python.exe"
) else (
    set "PYTHON=python"
)

echo Installing project and build dependencies...
"%PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo.
echo Building Launcher...
"%PYTHON%" -m PyInstaller --noconfirm --clean Launcher.spec
if errorlevel 1 goto :error

echo.
echo Build completed: dist\Launcher\Launcher.exe
pause
exit /b 0

:error
echo.
echo Build failed. Check the error messages above.
pause
exit /b 1
