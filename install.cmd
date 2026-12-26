@echo off
rem ====================================================================================
rem install.cmd
rem
rem Starts the installation of makeEspArduino on Windows, see install.py
rem Python and Git for Windows are installed with winget if they are missing
rem
rem Options:
rem   --use_defaults       No prompts, default values are used
rem   --root=DIR           Installation root directory, default %USERPROFILE%\.makeEspArduino
rem   --bin_dir=DIR        Directory for the command shortcuts, default bin in the root
rem   --chips=CHIPS        The cores to install: esp8266, esp32 or both
rem   --esp8266=VERSION    Tag or branch of the ESP8266 Arduino repo, or latest
rem   --esp32=VERSION      Tag or branch of the ESP32 Arduino repo, or latest
rem   --default=yes^|no     Use the installed cores when ESP_ROOT is not specified
rem
rem This file must have Windows line endings
rem
rem This file is part of makeESPArduino
rem License: LGPL 2.1
rem General and full license information is available at:
rem    https://github.com/plerup/makeEspArduino
rem
rem Copyright (c) 2026 Peter Lerup. All rights reserved.
rem
rem ====================================================================================
setlocal
set "WINGET_OPTIONS=--exact --source winget --silent --accept-source-agreements --accept-package-agreements"

call :find_git
if not errorlevel 1 goto git_ok
echo Installing Git for Windows, admin rights are required for this...
call :winget Git.Git
call :find_git
if not errorlevel 1 goto git_ok
echo * Error: Failed to install Git. Install it from https://git-scm.com and try again
exit /b 1
:git_ok

call :find_python
if not errorlevel 1 goto python_ok
echo Installing Python...
call :winget Python.Python.3.13
call :find_python
if not errorlevel 1 goto python_ok
echo * Error: Failed to install Python. Install it from https://python.org and try again
exit /b 1
:python_ok

%PYTHON_COM% "%~dp0install.py" %*
exit /b %errorlevel%

rem ------------------------------------------------------------------------------------
:winget
where winget >nul 2>nul
if errorlevel 1 echo * winget was not found
if errorlevel 1 exit /b 1
winget install --id %1 %WINGET_OPTIONS%
exit /b

rem ------------------------------------------------------------------------------------
rem The path of this command window is not updated by an installation, so the default
rem directories are also checked
:find_git
where git >nul 2>nul
if not errorlevel 1 exit /b 0
if exist "%ProgramFiles%\Git\cmd\git.exe" goto git_system
if exist "%LocalAppData%\Programs\Git\cmd\git.exe" goto git_user
exit /b 1
:git_system
set "PATH=%PATH%;%ProgramFiles%\Git\cmd"
exit /b 0
:git_user
set "PATH=%PATH%;%LocalAppData%\Programs\Git\cmd"
exit /b 0

rem ------------------------------------------------------------------------------------
rem Python is started as a test, as the command can be just a link to the Microsoft Store
:find_python
set "PYTHON_TEST=import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 8))"
set "PYTHON_COM=py -3"
%PYTHON_COM% -c "%PYTHON_TEST%" >nul 2>nul
if not errorlevel 1 exit /b 0
set "PYTHON_COM=python"
%PYTHON_COM% -c "%PYTHON_TEST%" >nul 2>nul
if not errorlevel 1 exit /b 0
set "PYTHON_COM="
for /d %%D in ("%LocalAppData%\Programs\Python\Python3*" "%ProgramFiles%\Python3*") do if exist "%%~D\python.exe" set PYTHON_COM="%%~D\python.exe"
if not defined PYTHON_COM exit /b 1
%PYTHON_COM% -c "%PYTHON_TEST%" >nul 2>nul
if not errorlevel 1 exit /b 0
exit /b 1
