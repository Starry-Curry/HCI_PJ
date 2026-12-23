@echo off
cd /d "%~dp0"
python -B -X utf8 -m study.local_ci
if errorlevel 1 exit /b 1
echo Local checks passed. See runtime for the run log.
