@echo off
setlocal
cd /d "%~dp0" || exit /b 1

where py >nul 2>nul
if errorlevel 1 goto fallback
py -3 -c "import sys; sys.exit(not sys.version_info >= (3,10))" >nul 2>nul
if errorlevel 1 goto fallback
py -3 -B App\app.py %*
goto done

:fallback
where python >nul 2>nul
if errorlevel 1 goto missing
python -c "import sys; sys.exit(not sys.version_info >= (3,10))" >nul 2>nul
if errorlevel 1 goto missing
python -B App\app.py %*
goto done

:missing
echo Python 3.10 or newer is required. Install it and reopen this launcher.
pause
exit /b 1

:done
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" pause
exit /b %RESULT%
