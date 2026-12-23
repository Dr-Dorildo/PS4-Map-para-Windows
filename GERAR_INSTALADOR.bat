@echo off
title PS4 Map - Gerador de EXE e Instalador (Fase 3)
cd /d "%~dp0"

echo ========================================================
echo   PS4 Map para Windows - Build da Fase 3
echo ========================================================
echo.

echo [1/3] Verificando dependencias e PyInstaller...
python -m pip install --upgrade pip >nul 2>&1
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
    echo [ERRO] Falha ao instalar dependencias/PyInstaller.
    pause
    exit /b 1
)

echo.
echo [2/3] Compilando "PS4 Map.exe" (sem janela CMD, com sua logo)...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
python -m PyInstaller --noconfirm PS4Map.spec
if errorlevel 1 (
    echo [ERRO] Falha ao compilar com PyInstaller.
    pause
    exit /b 1
)

echo.
echo [3/3] Procurando Inno Setup (ISCC.exe) para gerar o instalador...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"

if "%ISCC%"=="" (
    echo Inno Setup 6 nao encontrado. Tentando instalar via winget...
    winget install --id JRSoftware.InnoSetup -e --accept-package-agreements --accept-source-agreements
    if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
)

if "%ISCC%"=="" (
    echo.
    echo [AVISO] O executavel foi gerado em: dist\PS4 Map\PS4 Map.exe
    echo Para gerar o instalador unico, instale o Inno Setup 6 e abra:
    echo   installer\PS4Map_Setup.iss
    echo   (ou rode: winget install JRSoftware.InnoSetup)
    pause
    exit /b 0
)

"%ISCC%" "installer\PS4Map_Setup.iss"
if errorlevel 1 (
    echo [ERRO] Falha ao compilar o instalador no Inno Setup.
    pause
    exit /b 1
)

echo.
echo ========================================================
echo   CONCLUIDO COM SUCESSO!
echo   Executavel:  dist\PS4 Map\PS4 Map.exe
echo   Instalador:  installer\output\PS4Map_Setup_v1.0.1.exe
echo ========================================================
start "" "installer\output"
pause
