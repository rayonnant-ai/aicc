@echo off
rem WhiteoutRows live viewer: serves the stream page on http://127.0.0.1:8765/
rem Reads the race feed from the aicc-live folder next to this one.
py -3 "%~dp0live_view.py" --feed "%~dp0..\aicc-live"
if errorlevel 1 python "%~dp0live_view.py" --feed "%~dp0..\aicc-live"
pause
