@echo off
rem Zagon posodabljanja za Windows Task Scheduler. Izpis gre v posodobi_lokalno.log v mapi backend.
cd /d "%~dp0"
echo ==== %date% %time% ==== >> posodobi_lokalno.log
python posodobi_lokalno.py >> posodobi_lokalno.log 2>&1
