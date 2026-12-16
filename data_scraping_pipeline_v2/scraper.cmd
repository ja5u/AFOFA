@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not defined DATABASE_URL set "DATABASE_URL=postgresql://postgres@127.0.0.1:5433/capterra_pipeline"
if exist "..\.venv-catalog\Scripts\python.exe" (
    "..\.venv-catalog\Scripts\python.exe" -m capterra_pipeline %*
) else (
    python -m capterra_pipeline %*
)
set "scraper_exit=%errorlevel%"
popd
exit /b %scraper_exit%
