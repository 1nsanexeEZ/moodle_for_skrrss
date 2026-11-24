@echo off
rem Запуск сервера Heimdall в Docker: двойной щелчок по этому файлу.
chcp 65001 >nul
cd /d "%~dp0"
title Heimdall Server

docker info >nul 2>&1
if errorlevel 1 (
    echo Запускаю Docker Desktop...
    start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
    for /l %%i in (1,1,60) do (
        timeout /t 3 /nobreak >nul
        docker info >nul 2>&1 && goto docker_ready
    )
    echo Docker Desktop не запустился. Запустите его вручную и повторите.
    pause
    exit /b 1
)
:docker_ready

echo Запускаю сервер Heimdall...
docker compose up -d
if errorlevel 1 (
    echo Сервер не запустился, причина выше.
    pause
    exit /b 1
)

echo.
echo Кабинет преподавателя: http://localhost
echo Адреса для обучающихся (порт 80):
powershell -NoProfile -Command "Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.|172\.(1[6-9]|2[0-9]|3[01])\.)' } | ForEach-Object { '   ' + $_.IPAddress }"
start "" http://localhost
echo.
pause
