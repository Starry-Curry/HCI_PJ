@echo off
cd /d "%~dp0.."
if not exist team\private\v3 mkdir team\private\v3
if exist runtime\adjudication-v3.json (
  python -B -X utf8 -m study.confirm --records team/private/v3 --rulings runtime/adjudication-v3.json
) else (
  python -B -X utf8 -m study.confirm --records team/private/v3
)
if errorlevel 1 (
  echo Check missing records, conflicting labels or validation errors above.
) else (
  echo Completed a new twelve-pair run under runtime.
)
pause
