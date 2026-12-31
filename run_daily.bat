@echo off
cd /d C:\Users\lavan\myntra-cx-radar
set PYTHONIOENCODING=utf-8
echo ===== %date% %time% >> outputs\daily_log.txt
"C:\Python314\python.exe" run_daily.py >> outputs\daily_log.txt 2>&1

