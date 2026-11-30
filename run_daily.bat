@echo off
REM Dewpoint daily job: settle yesterday, log today's and tomorrow's forecasts vs Kalshi, rescore.
REM Schedule this for 11:00 AM Eastern so tomorrow's Kalshi books (open 10:00 AM ET) have prices.
cd /d "%~dp0"
if not exist logs mkdir logs
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd"') do set TODAY=%%i
where py >nul 2>&1 && (py -3 -m dewpoint daily >> "logs\%TODAY%.log" 2>&1) || (python -m dewpoint daily >> "logs\%TODAY%.log" 2>&1)
