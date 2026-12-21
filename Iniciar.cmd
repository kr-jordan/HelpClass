@echo off
setlocal
cd /d "%~dp0" || goto erro
if exist ".venv\Scripts\python.exe" goto pacotes
set "EXE=python"
python -V >nul 2>&1
if not errorlevel 1 goto criar
set "EXE=py"
:criar
"%EXE%" -m venv .venv || goto erro
:pacotes
".venv\Scripts\python.exe" -c "from cryptography.hazmat.primitives.ciphers.aead import AESGCM" >nul 2>&1
if not errorlevel 1 goto executar
echo Preparando o ambiente local do HelpClass. A primeira vez exige internet.
".venv\Scripts\python.exe" -m pip install --only-binary=:all: -r requirements.txt || goto erro
:executar
".venv\Scripts\python.exe" -u rede.py %1
if errorlevel 1 goto erro
exit /b 0
:erro
echo Nao foi possivel iniciar. Verifique a mensagem acima.
pause
exit /b 1
