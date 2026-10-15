@echo off
chcp 65001 >nul
title Bot Discord - Windhelm
color 0B

echo ===================================================
echo             INICIANDO BOT DISCORD - WINDHELM         
echo ===================================================
echo.

:: Navega para o diretório onde o arquivo .bat está localizado
cd /d "%~dp0"

:: Verifica se o Python está instalado e acessível no PATH
where python >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERRO] Python nao foi encontrado no sistema!
    echo Por favor, instale o Python ou certifique-se de adiciona-lo ao PATH.
    echo.
    pause
    exit /b
)

:: Verifica/instala dependências (opcional / silencioso se já instalado)
echo Verificando dependencias...
python -m pip install -r requirements.txt --quiet --disable-pip-version-check

echo.
echo Iniciando main.py...
echo ===================================================
echo.

python main.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ===================================================
    echo [AVISO] O bot foi encerrado ou ocorreu um erro.
    echo ===================================================
)

echo.
pause
