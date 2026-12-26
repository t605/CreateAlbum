@echo off
rem Double-click: tests, builds CreateAlbum.exe and puts the release in Finished tools.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_release.ps1"
pause
