@echo off
cd /d "C:\Users\USER\OneDrive\Desktop\alpha_vantage"
call venv\Scripts\activate.bat
python stock_analysis.py >> run_log.txt 2>&1