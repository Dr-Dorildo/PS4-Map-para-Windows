@echo off
cd /d "%~dp0"

python -c "import hid, vgamepad, psutil, pystray, PIL" >nul 2>&1
if errorlevel 1 (
    title PS4 Map - Configurando dependencias...
    echo Instalando/atualizando dependencias pela primeira vez. Aguarde...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo [ERRO] Nao foi possivel instalar automaticamente.
        pause
        exit /b 1
    )
)

start "" pythonw "%~dp0main.py"
exit /b 0
