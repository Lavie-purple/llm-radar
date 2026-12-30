@echo off
chcp 65001 >nul
set "PY=C:\Users\lavie\.workbuddy\binaries\python\versions\3.13.12\python.exe"
set "NODE=C:\Users\lavie\.workbuddy\binaries\node\versions\22.22.2-6\node.exe"
set "ROOT=H:\AI project\demo7\llm-radar"
if not exist "%ROOT%\logs" mkdir "%ROOT%\logs"
echo.>>"%ROOT%\logs\run.log"
echo ===== %DATE% %TIME% =====>>"%ROOT%\logs\run.log"
rem LMArena: arena.ai sits behind Cloudflare. Grab the 12 leaderboard pages with real Chrome first
rem (dedicated profile in %LOCALAPPDATA%\llm-radar\arena-profile). On failure the page dir is emptied
rem so fetch_lmarena.py will report missing pages instead of reusing yesterday's HTML.
"%NODE%" "%ROOT%\tools\grab_lmarena.js">>"%ROOT%\logs\run.log" 2>&1
"%PY%" "%ROOT%\tools\run_all.py" --lmarena-pages "%ROOT%\data\_lmarena_pages">>"%ROOT%\logs\run.log" 2>&1
echo [exit %ERRORLEVEL%]>>"%ROOT%\logs\run.log"
