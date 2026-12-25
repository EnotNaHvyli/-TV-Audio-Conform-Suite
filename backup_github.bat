@echo off
chcp 65001 >nul
cd /d "%~dp0"

git add .
git diff --cached --quiet
if %errorlevel%==0 (
    echo Немає нових змін для бекапу.
    pause
    exit /b 0
)

for /f "delims=" %%i in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd HH:mm'"') do set "TS=%%i"
git commit -m "backup %TS%"
if errorlevel 1 (
    echo Помилка під час створення коміту.
    pause
    exit /b 1
)

git push
if errorlevel 1 (
    echo Помилка під час відправки на GitHub.
    pause
    exit /b 1
)

echo Бекап успішно оновлено: %TS%
pause