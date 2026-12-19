@echo off
rem YiGiE Studio: starts the local server and opens the app window
rem The environment made by setup.bat goes first: Python itself may be missing from PATH
set "PYW=%~dp0..\venv_uk\Scripts\pythonw.exe"
if exist "%PYW%" (start "" "%PYW%" "%~dp0studio.py" & exit /b)
where pythonw >nul 2>nul && (start "" pythonw "%~dp0studio.py" & exit /b)
echo Python not found. Run setup.bat first.
pause
