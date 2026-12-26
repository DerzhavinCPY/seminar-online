@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist "%~dp0runtime\python\python.exe" (
  echo Не найден переносимый Python. Распакуйте полный комплект приложения.
  pause
  exit /b 1
)
"%~dp0runtime\python\python.exe" -B -m infrastructure.launcher.start %*
set "launch_result=%errorlevel%"
if not "%launch_result%"=="0" if not "%~1"=="--no-browser" pause
endlocal & exit /b %launch_result%
