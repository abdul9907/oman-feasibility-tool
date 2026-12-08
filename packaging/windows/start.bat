@echo off
setlocal
cd /d "%~dp0"
title Oman Industrial Feasibility Assistant
if not exist "python\python.exe" goto notextracted
if not exist "app\launch.py" goto notextracted
rem Use only the Python inside this folder, never another Python or Anaconda on this computer
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONSTARTUP="
set "PYTHONNOUSERSITE=1"
set "PYTHONUTF8=1"
"python\python.exe" "app\launch.py"
if errorlevel 1 pause
exit /b

:notextracted
echo.
echo  The tool cannot start from inside the zip file.
echo  Right-click the downloaded zip, choose "Extract All...", open the extracted
echo  OmanFeasibilityTool folder and double-click "Start Oman Feasibility Tool" again.
echo.
pause
exit /b 1
