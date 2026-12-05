param(
    [string]$Version = "2.1.0",
    [string]$PythonExe = "C:\Users\Nan\AppData\Local\Programs\Python\Python314\python.exe",
    [switch]$SkipPortable,
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot
$IconPath = Join-Path $RepoRoot "app.ico"
$VersionFile = Join-Path $RepoRoot "version.txt"
$MainPy = Join-Path $RepoRoot "main.py"

New-Item -ItemType Directory -Path (Join-Path $RepoRoot "release") -Force | Out-Null

if (-not $SkipInstaller) {
    Write-Host "=== [1/3] Building fast-startup --onedir bundle ===" -ForegroundColor Cyan
    $OnedirDist = Join-Path $RepoRoot "dist\AI_ImageViewer_onedir"
    if (Test-Path $OnedirDist) {
        Remove-Item -Path $OnedirDist -Recurse -Force
    }
    & $PythonExe -m PyInstaller `
        --noconfirm `
        --clean `
        --onedir `
        --noconsole `
        --icon=$IconPath `
        --add-data "$IconPath;." `
        --collect-all pillow_heif `
        --version-file=$VersionFile `
        --name=AI_ImageViewer `
        --distpath "dist\_onedir_stage" `
        --workpath "build\onedir" `
        --specpath "build\onedir" `
        $MainPy
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller --onedir build failed." }

    Move-Item -Path (Join-Path $RepoRoot "dist\_onedir_stage\AI_ImageViewer") -Destination $OnedirDist -Force
    Remove-Item -Path (Join-Path $RepoRoot "dist\_onedir_stage") -Recurse -Force

    Write-Host "=== [2/3] Compiling Inno Setup installer ===" -ForegroundColor Cyan
    $IsccCandidates = @(
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe"
    )
    $Iscc = $IsccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $Iscc) {
        $cmd = Get-Command iscc -ErrorAction SilentlyContinue
        if ($cmd) { $Iscc = $cmd.Source }
    }
    if (-not $Iscc) {
        throw "Inno Setup 6 (ISCC.exe) not found."
    }

    & $Iscc "/DMyAppVersion=$Version" (Join-Path $PSScriptRoot "AI_ImageViewer.iss")
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed." }
}

if (-not $SkipPortable) {
    Write-Host "=== [3/3] Building Portable --onefile executable ===" -ForegroundColor Cyan
    & $PythonExe -m PyInstaller `
        --noconfirm `
        --onefile `
        --noconsole `
        --icon=$IconPath `
        --add-data "$IconPath;." `
        --collect-all pillow_heif `
        --version-file=$VersionFile `
        --name=AI_ImageViewer `
        --distpath "dist\_portable_stage" `
        --workpath "build\portable" `
        --specpath "build\portable" `
        $MainPy
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller --onefile build failed." }

    Copy-Item `
        -Path (Join-Path $RepoRoot "dist\_portable_stage\AI_ImageViewer.exe") `
        -Destination (Join-Path $RepoRoot "release\AI_ImageViewer_v$Version`_Portable.exe") `
        -Force
    Remove-Item -Path (Join-Path $RepoRoot "dist\_portable_stage") -Recurse -Force
}

Write-Host "`nBuild complete! Artifacts in release\:" -ForegroundColor Green
Get-ChildItem (Join-Path $RepoRoot "release") -Filter "*v$Version*" | Select-Object Name, @{N="SizeMB";E={[math]::Round($_.Length/1MB, 2)}}, LastWriteTime | Format-Table -AutoSize
