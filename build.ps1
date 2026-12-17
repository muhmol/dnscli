param(
    [switch]$PortableOnly
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    throw "Create .venv and install requirements-build.txt first. See README.md."
}

& $python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller is missing. Run .venv\Scripts\python.exe -m pip install -r requirements-build.txt."
}

& $python -m PyInstaller `
    --clean `
    --noconfirm `
    --onefile `
    --console `
    --name DNSCLI `
    --distpath (Join-Path $root "dist") `
    --workpath (Join-Path $root "build") `
    --specpath (Join-Path $root "build") `
    (Join-Path $root "main.py")
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed to build DNSCLI.exe."
}

if ($PortableOnly) {
    Write-Host "Portable executable created at dist\DNSCLI.exe"
    exit 0
}

$compiler = (Get-Command ISCC.exe -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (-not $compiler) {
    $candidates = @(
        (Join-Path ([Environment]::GetFolderPath("LocalApplicationData")) "Programs\Inno Setup 6\ISCC.exe"),
        (Join-Path ([Environment]::GetFolderPath("ProgramFilesX86")) "Inno Setup 6\ISCC.exe"),
        (Join-Path ([Environment]::GetFolderPath("ProgramFiles")) "Inno Setup 6\ISCC.exe")
    )
    $compiler = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $compiler) {
    throw "Portable executable was built. Install Inno Setup 6 to create the installer, then rerun build.ps1."
}

New-Item -ItemType Directory -Force -Path (Join-Path $root "dist\installer") | Out-Null
& $compiler (Join-Path $root "DNSCLI.iss")
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup failed to create the installer."
}

Write-Host "Portable executable: dist\DNSCLI.exe"
Write-Host "Installer: dist\installer\DNSCLI-Setup.exe"
