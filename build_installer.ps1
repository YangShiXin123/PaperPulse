$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$IssPath = Join-Path $ProjectRoot "installer\PaperPulse.iss"

# 1. Locate Inno Setup Compiler (ISCC.exe)
$IsccCandidates = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$Iscc = $null
foreach ($c in $IsccCandidates) {
    if (Test-Path $c) { $Iscc = $c; break }
}
if (-not $Iscc) {
    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { $Iscc = $cmd.Source }
}
if (-not $Iscc) {
    throw "Inno Setup 6 (ISCC.exe) not found. Install via: winget install JRSoftware.InnoSetup --scope user"
}

# 2. Build fast-startup onedir payload first (no temp extraction on C: drive)
Write-Host "[Step 1/3] Building onedir PaperPulse payload..." -ForegroundColor Cyan
& powershell -ExecutionPolicy Bypass -File (Join-Path $ProjectRoot "build_exe.ps1") -Mode onedir
if ($LASTEXITCODE -ne 0) { throw "build_exe.ps1 -Mode onedir failed" }

# 3. Ensure PaperPulse.iss has UTF-8 BOM so Inno Setup 6 renders Chinese wizard text cleanly
Write-Host "[Step 2/3] Ensuring UTF-8 BOM on PaperPulse.iss..." -ForegroundColor Cyan
$rawText = [System.IO.File]::ReadAllText($IssPath, [System.Text.UTF8Encoding]::new($false))
[System.IO.File]::WriteAllText($IssPath, $rawText, [System.Text.UTF8Encoding]::new($true))

# 4. Read version from paper_pulse/__init__.py & compile Inno Setup Installer
$VenvPy = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$AppVer = (& $VenvPy -c "import sys; sys.path.insert(0, r'$ProjectRoot'); from paper_pulse import __version__; print(__version__)").Trim()
if (-not $AppVer) { $AppVer = "1.0.1" }

Write-Host "[Step 3/3] Compiling PaperPulse-Setup-$AppVer.exe with Inno Setup..." -ForegroundColor Cyan
& $Iscc "/DMyAppVersion=$AppVer" $IssPath
if ($LASTEXITCODE -ne 0) { throw "ISCC compilation failed" }

$SetupExe = Join-Path $ProjectRoot "dist\PaperPulse-Setup-$AppVer.exe"
if (-not (Test-Path $SetupExe)) {
    throw "Expected installer not found: $SetupExe"
}
$sizeMB = [math]::Round((Get-Item $SetupExe).Length / 1MB, 1)
Write-Host ""
Write-Host "Installer build succeeded!" -ForegroundColor Green
Write-Host "  Setup EXE: $SetupExe ($sizeMB MB)" -ForegroundColor Green
