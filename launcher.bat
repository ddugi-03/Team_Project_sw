@echo off
setlocal
call "%~dp0scripts\run-python.bat" launcher
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" pause
exit /b %RESULT%
