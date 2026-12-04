@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
call "%~dp0scripts\run-python.bat" setup
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
