@echo off
python "%~dp0lumi_run.py" %*
exit /b %ERRORLEVEL%
