@echo off
rem Starts CreateAlbum from the source folder. Finds or installs Python and the libraries.
rem The finished program for other people is CreateAlbum.exe, made by build.bat.
setlocal
cd /d "%~dp0"
set "DATA=%LOCALAPPDATA%\CreateAlbum"
set "VENV=%DATA%\venv"
set "PY=%VENV%\Scripts\python.exe"
if not exist "%DATA%" mkdir "%DATA%"

if not exist "%PY%" goto find
"%PY%" -c "pass" 2>nul
if not errorlevel 1 goto packages
rmdir /s /q "%VENV%"

:find
echo Creating a private Python environment...
py -3 -m venv "%VENV%" 2>nul
if exist "%PY%" goto packages
python -m venv "%VENV%" 2>nul
if exist "%PY%" goto packages
call :installed_python
if exist "%PY%" goto packages
echo Python was not found. Installing it with winget...
winget install -e --id Python.Python.3.12 --scope user --silent
call :installed_python
if exist "%PY%" goto packages
echo.
echo Could not install Python. Get it from https://www.python.org/downloads/ and run this file again.
pause
exit /b 1

:packages
"%PY%" -c "import PySide6, PIL, pillow_heif, numpy, cv2, img2pdf; cv2.CascadeClassifier" 2>nul
if not errorlevel 1 goto ready
echo Installing libraries. This takes a few minutes and needs internet...
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto failed

:ready
if not exist "assets\logo.ico" if exist "%~dp0..\..\_Shared\logo.ico" copy "%~dp0..\..\_Shared\logo.ico" "assets\logo.ico" >nul
if "%~1"=="--setup-only" exit /b 0
start "" "%VENV%\Scripts\pythonw.exe" "%~dp0main.py"
exit /b 0

:failed
echo.
echo Could not install the libraries. Check the internet connection and run this file again.
pause
exit /b 1

:installed_python
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if not exist "%PY%" "%%D\python.exe" -m venv "%VENV%"
)
exit /b 0
