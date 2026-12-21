@echo off
cd /d "%~dp0"
call Iniciar.cmd --gerar
if not errorlevel 1 pause
