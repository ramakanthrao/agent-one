@echo off
REM Run PoC with real Chrome browser
REM 
REM Prerequisites:
REM 1. App running at http://localhost:4173
REM 2. chrome-devtools-mcp server available (npx chrome-devtools-mcp@latest)

set MOCK_CHROME=false

echo ========================================
echo Running PoC with REAL Chrome browser
echo ========================================
echo.
echo IMPORTANT: Make sure your app is running at http://localhost:4173
echo.
pause

d:/projects/agent-one/.venv/Scripts/python.exe poc_runner.py schemas/bug_report_start_task_navigation.json
