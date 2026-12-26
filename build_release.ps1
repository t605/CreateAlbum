# Release build: run the tests, check the version, make one .exe, check it, pack the release.
$Root = $PSScriptRoot
Set-Location -LiteralPath $Root
$Data = Join-Path $env:LOCALAPPDATA 'CreateAlbum'
$Python = Join-Path $Data 'venv\Scripts\python.exe'
$Paths = & (Join-Path $Root 'build_paths.ps1') -Root $Root
$Logo = $Paths.Logo
$Release = $Paths.Release

function Stop-Build($Message) {
    Write-Host ''
    Write-Host $Message -ForegroundColor Red
    exit 1
}
function Step($Message) { Write-Host ''; Write-Host "== $Message" }

Step 'Python environment and libraries'
& cmd.exe /c '.\CreateAlbum.bat --setup-only'
if ($LASTEXITCODE -ne 0) { Stop-Build 'Could not prepare Python.' }
& $Python -m pip install -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { Stop-Build 'Could not install the build tools.' }

Step 'Version'
$Match = Select-String -LiteralPath 'core\version.py' -Pattern 'VERSION = "([0-9.]+)"'
if (-not $Match) { Stop-Build 'No version in core\version.py.' }
$Version = $Match.Matches[0].Groups[1].Value
if (-not (Select-String -LiteralPath 'README.txt' -SimpleMatch "Version $Version" -Quiet)) {
    Stop-Build "README.txt does not say 'Version $Version'."
}
Write-Host "Version $Version"

Step 'Tests'
& $Python -m unittest discover -s tests -t .
if ($LASTEXITCODE -ne 0) { Stop-Build 'Tests failed.' }

Step 'Logo'
if (-not (Test-Path -LiteralPath 'assets\logo.ico')) {
    if (Test-Path -LiteralPath $Logo) { Copy-Item -LiteralPath $Logo -Destination 'assets\logo.ico' }
}
if (-not (Test-Path -LiteralPath 'assets\logo.ico')) { Stop-Build "Logo not found: $Logo" }

Step 'Building CreateAlbum.exe (a few minutes)'
& $Python -m PyInstaller --noconfirm --clean --onefile --windowed --name CreateAlbum `
    --icon 'assets\app.ico' --add-data 'assets\logo.ico;assets' `
    --collect-data cv2 --collect-all pillow_heif --collect-all pikepdf main.py
if ($LASTEXITCODE -ne 0) { Stop-Build 'PyInstaller failed.' }

& $Python -c "import sys, pillow_heif; sys.exit(1 if pillow_heif.libheif_info().get('HEIF') else 0)"
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Note: this build contains the x265 HEIC encoder (GPL). It is fine for your own use.' -ForegroundColor Yellow
    Write-Host 'To give the program to others, use the files of the GitHub release (README.md, Release).' -ForegroundColor Yellow
}

Step 'Checking the new program'
$Run = Start-Process -FilePath (Join-Path $Root 'dist\CreateAlbum.exe') -ArgumentList '--selftest' -Wait -PassThru
if ($Run.ExitCode -ne 0) { Stop-Build "Self check failed, see $Data\selftest.txt" }

Step 'Release'
New-Item -ItemType Directory -Force -Path $Release | Out-Null
$Files = @('dist\CreateAlbum.exe', 'README.txt', 'THIRD-PARTY-NOTICES.txt', 'licenses') | ForEach-Object { Join-Path $Root $_ }  # only these
$Zip = Join-Path $Release 'CreateAlbum.zip'
$Packed = $false
foreach ($Attempt in 1..10) {   # an antivirus often holds a new .exe for a few seconds
    try { Compress-Archive -LiteralPath $Files -DestinationPath $Zip -Force -ErrorAction Stop; $Packed = $true; break }
    catch { Start-Sleep -Seconds 6 }
}
if (-not $Packed) { Stop-Build "Could not write $Zip" }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$Archive = [IO.Compression.ZipFile]::OpenRead($Zip)
$Names = @($Archive.Entries | ForEach-Object { $_.Name })
$Archive.Dispose()
foreach ($Name in 'CreateAlbum.exe', 'README.txt', 'THIRD-PARTY-NOTICES.txt', 'LGPL-3.0.txt', 'GPL-3.0.txt') {
    if ($Names -notcontains $Name) { Stop-Build "$Zip is incomplete: $Name is missing." }
}
Write-Host ''
if ($Paths.Shared) {
    Step 'Installers for Windows and Linux'
    & (Join-Path $Root 'build_installer.ps1') -Dest $Release
}
Write-Host "Done. Version $Version is in $Release" -ForegroundColor Green
Invoke-Item -LiteralPath $Release
