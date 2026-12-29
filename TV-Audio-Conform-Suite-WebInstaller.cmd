<# : batch portion
@echo off
title TV Audio Conform Suite - Web Installer
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-Expression ([System.IO.File]::ReadAllText('%~f0', [System.Text.Encoding]::UTF8))"
if errorlevel 1 pause
exit /b %errorlevel%
#>

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.Windows.Forms

$RepoOwner = "EnotNaHvyli"
$RepoName  = "-TV-Audio-Conform-Suite"
$Branch    = "release/offline-v1"

$defaultDir = Join-Path $env:LOCALAPPDATA "Programs\TV Audio Conform Suite"
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = "Оберіть папку для встановлення TV Audio Conform Suite"
$dialog.SelectedPath = $defaultDir
$dialog.ShowNewFolderButton = $true

if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK -or [string]::IsNullOrWhiteSpace($dialog.SelectedPath)) {
    Write-Host "Встановлення скасовано." -ForegroundColor Yellow
    exit 0
}
$InstallDir = $dialog.SelectedPath

$workRoot   = Join-Path $env:TEMP ("tv_audio_web_" + [Guid]::NewGuid().ToString("N").Substring(0, 8))
$srcArchive = Join-Path $workRoot "repo.zip"
$srcExtract = Join-Path $workRoot "src"
$pyiWork    = Join-Path $workRoot "pyi"
$stage      = Join-Path $workRoot "stage"

try {
    New-Item -ItemType Directory -Force -Path $workRoot, $srcExtract, (Join-Path $stage "bin") | Out-Null

    Write-Host "[1/5] Завантаження коду з GitHub ($Branch)..." -ForegroundColor Cyan
    $encodedBranch = [Uri]::EscapeDataString($Branch)
    $repoUrl = "https" + "://" + "https://github.com" + "/$RepoOwner/$RepoName/zip/refs/heads/$encodedBranch"
    Invoke-WebRequest -Uri $repoUrl -OutFile $srcArchive -UseBasicParsing
    Expand-Archive -LiteralPath $srcArchive -DestinationPath $srcExtract -Force
    $repoDir = (Get-ChildItem -LiteralPath $srcExtract -Directory | Select-Object -First 1).FullName

    Write-Host "[2/5] Підготовка Python та PyInstaller..." -ForegroundColor Cyan
    $pyCmd = $null
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $pyCmd = "py"
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        $pyCmd = "python"
    } else {
        $pySetup = Join-Path $workRoot "python-installer.exe"
        $pyUrl = "https" + "://" + "www.python.org" + "/ftp/python/3.12.8/python-3.12.8-amd64.exe"
        Write-Host "   Python не знайдено — встановлюю локально для користувача..." -ForegroundColor Yellow
        Invoke-WebRequest -Uri $pyUrl -OutFile $pySetup -UseBasicParsing
        Start-Process -FilePath $pySetup -ArgumentList "/quiet InstallAllUsers=0 PrependPath=0 Include_test=0" -Wait
        $localPy = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
        if (-not (Test-Path -LiteralPath $localPy)) {
            throw "Не вдалося знайти встановлений Python."
        }
        $pyCmd = $localPy
    }

    & $pyCmd -m PyInstaller --version *> $null
    if ($LASTEXITCODE -ne 0) {
        & $pyCmd -m pip install --user pyinstaller
    }

    Write-Host "[3/5] Компіляція conform_ui.exe та downmix_ui.exe..." -ForegroundColor Cyan
    Push-Location -LiteralPath $repoDir
    try {
        & $pyCmd -m PyInstaller --noconfirm --clean --onefile --windowed --noupx `
            --name conform_ui --paths "conform_24_25\src" `
            --workpath "$pyiWork\conform" --distpath $stage `
            "conform_24_25\src\ui_conform.py"

        & $pyCmd -m PyInstaller --noconfirm --clean --onefile --windowed --noupx `
            --name downmix_ui --paths "downmix_51_20\src" `
            --workpath "$pyiWork\downmix" --distpath $stage `
            "downmix_51_20\src\ui_downmix.py"
    } finally {
        Pop-Location
    }

    Write-Host "[4/5] Завантаження FFmpeg та FFprobe (Windows x64)..." -ForegroundColor Cyan
    $stageBin = Join-Path $stage "bin"
    $ffZip = Join-Path $workRoot "ffmpeg-win64.zip"
    $ffDir = Join-Path $workRoot "ffmpeg_extract"
    $ffUrl = "https" + "://" + "github.com" + "/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
    Invoke-WebRequest -Uri $ffUrl -OutFile $ffZip -UseBasicParsing
    Expand-Archive -LiteralPath $ffZip -DestinationPath $ffDir -Force
    $ffFound = Get-ChildItem -LiteralPath $ffDir -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
    $fpFound = Get-ChildItem -LiteralPath $ffDir -Recurse -Filter "ffprobe.exe" | Select-Object -First 1
    if (-not $ffFound -or -not $fpFound) {
        throw "Не вдалося знайти ffmpeg.exe / ffprobe.exe в архіві."
    }
    Copy-Item -LiteralPath $ffFound.FullName -Destination (Join-Path $stageBin "ffmpeg.exe") -Force
    Copy-Item -LiteralPath $fpFound.FullName -Destination (Join-Path $stageBin "ffprobe.exe") -Force

    Write-Host "[5/5] Перевірка SHA-256 та встановлення в: $InstallDir" -ForegroundColor Cyan
    $repoInstaller = Join-Path $repoDir "installer"
    foreach ($f in @("install.ps1", "uninstall.ps1", "Install.cmd", "Uninstall.cmd")) {
        Copy-Item -LiteralPath (Join-Path $repoInstaller $f) -Destination $stage -Force
    }

    $relFiles = @("conform_ui.exe", "downmix_ui.exe", "bin\ffmpeg.exe", "bin\ffprobe.exe")
    $sumLines = foreach ($rel in $relFiles) {
        $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $stage $rel)).Hash.ToLowerInvariant()
        "$hash  $rel"
    }
    $sumLines | Set-Content -LiteralPath (Join-Path $stage "SHA256SUMS.txt") -Encoding ASCII

    & (Join-Path $stage "install.ps1") -InstallDir $InstallDir

    [System.Windows.Forms.MessageBox]::Show(
        "Встановлення завершено!`nПапка: $InstallDir`nЯрлики створено на Робочому столі та в меню Пуск.",
        "TV Audio Conform Suite",
        [System.Windows.Forms.MessageBoxButtons]::OK,
        [System.Windows.Forms.MessageBoxIcon]::Information
    ) | Out-Null
} finally {
    if (Test-Path -LiteralPath $workRoot) {
        Remove-Item -LiteralPath $workRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
