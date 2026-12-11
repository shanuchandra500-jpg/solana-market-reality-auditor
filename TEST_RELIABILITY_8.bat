@echo off
cd /d "%~dp0"
python reliability.py --live --limit 8
pause
