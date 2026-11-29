@echo off
setlocal
call "%~dp0scripts\run-python.bat" setup
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%
