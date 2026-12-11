@echo off
cd /d "%~dp0"
python audit.py --demo
if errorlevel 1 echo Audit did not complete.
pause
