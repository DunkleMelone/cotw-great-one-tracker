@echo off
chcp 65001 >nul
title Great One Tracker
cd /d "%~dp0app"
where py >nul 2>nul && (py -3 tracker.py & goto :end)
where python >nul 2>nul && (python tracker.py & goto :end)
echo Python wurde nicht gefunden. Bitte Python 3 installieren: https://www.python.org/downloads/
pause
:end
