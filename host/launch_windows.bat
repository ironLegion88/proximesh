@echo off
cd /d "%~dp0"
py proximesh_gui.py
if errorlevel 1 pause
