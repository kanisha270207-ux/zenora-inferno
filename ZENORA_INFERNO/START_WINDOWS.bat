@echo off
title ZENORA INFERNO
cd /d "%~dp0"
for %%V in (3.13 3.12 3.14) do (
  py -%%V -c "" >nul 2>nul && (
    py -%%V start.py %*
    goto end
  )
)
python -c "" >nul 2>nul && (
  python start.py %*
  goto end
)
echo Python is not installed.
echo Get Python 3.13 from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
echo Then double-click this file again.
:end
pause
