@echo off
title Cricket Trump Cards - Online Public Link
cd /d "%~dp0"
echo Starting Cricket Trump Cards server + public HTTPS link...
echo.
start "Cricket Trump Server" cmd /k "python server.py"
timeout /t 2 /nobreak >nul
echo Creating free public HTTPS link (works on ANY internet/mobile data)...
echo Copy the https://... URL shown below and share it with your friends!
echo Keep this window open while playing. Press Ctrl+C to stop.
echo.
ssh -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 -R 80:127.0.0.1:8000 nokey@localhost.run
pause
