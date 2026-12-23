@echo off
cd /d "%~dp0"
if not exist "team\private" mkdir "team\private"
echo Place four individual JSON exports in team\private before running this check.
if exist "runtime\rulings.json" (
  python -B -X utf8 -m study.formal --rulings runtime/rulings.json
) else (
  python -B -X utf8 -m study.formal
)
if errorlevel 1 (
  echo Re-evaluation was not completed. Check the review files and any unresolved cases.
  pause
  exit /b 1
)
echo Review and new paired run completed. See runtime for the new results.
pause
