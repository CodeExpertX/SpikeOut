@echo off
rem SpikeOut app: the window (spikeout app), started without a console.
rem pythonw.exe prints nothing and opens no window of its own; the app's own
rem window is the only UI. The brain starts by itself on the first task, as it
rem does for the CLI. Arguments go through, e.g. --port 8799.
setlocal EnableExtensions DisableDelayedExpansion
set "HERE=%~dp0"
set "PY=%HERE%brain\python\pythonw.exe"
if not exist "%PY%" set "PY=%HERE%brain\python\python.exe"
if not exist "%PY%" goto no_python
start "" "%PY%" -B -m spikeout app %*
exit /b 0

:no_python
echo SpikeOut cannot open its window: the bundled Python is missing:
echo   "%HERE%brain\python\python.exe"
echo Reinstall SpikeOut to put it back.
pause
exit /b 1
