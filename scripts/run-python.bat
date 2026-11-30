@echo off
setlocal
rem Bootstrap may be free-threaded; python_select.py selects the actual runtime.
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if not errorlevel 1 goto use_py
python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if not errorlevel 1 goto use_python
echo Standard CPython 3.10+ is required. Install Python and reopen CMD.
exit /b 1
:use_py
py -3 "%~dp0python_select.py" %1
exit /b %ERRORLEVEL%
:use_python
python "%~dp0python_select.py" %1
exit /b %ERRORLEVEL%
