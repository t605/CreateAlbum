# Builds the installers from the finished dist\CreateAlbum.exe and the sources:
# CreateAlbum-Setup.exe (Windows), CreateAlbum-Setup.deb + CreateAlbum-Linux.zip + CreateAlbum-Linux.tar.gz (Mint).
# Only the Setup exe goes to -Dest (Finished tools). The Linux files stay in dist\linux: upload the
# .tar.gz to Google Drive. Called at the end of build_release.ps1.
param([string]$Dest = "")
$ErrorActionPreference = "Stop"
$src = $PSScriptRoot
if (-not $Dest) { $Dest = (& (Join-Path $src "build_paths.ps1") -Root $src).Release }
$py = Join-Path $env:LOCALAPPDATA "CreateAlbum\venv\Scripts\python.exe"
$env:PYTHONDONTWRITEBYTECODE = "1"

function Invoke-Native([string]$line, [string]$fail) {
    cmd /c "$line 2>&1" | Out-Host
    if ($LASTEXITCODE -ne 0) { throw $fail }
}

$verText = Get-Content (Join-Path $src "core\version.py") -Raw
if ($verText -notmatch 'VERSION\s*=\s*"([^"]+)"') { throw "VERSION not found." }
$ver = $Matches[1]
if (-not (Test-Path (Join-Path $src "dist\CreateAlbum.exe"))) { throw "dist\CreateAlbum.exe is missing: run build.bat." }
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 not found: winget install -e --id JRSoftware.InnoSetup --scope user" }

$linux = Join-Path $src "dist\linux"
if (Test-Path $linux) { Remove-Item $linux -Recurse -Force }
New-Item -ItemType Directory -Force -Path $Dest, $linux | Out-Null
Invoke-Native "`"$iscc`" /Qp `"/O$Dest`" `"/DAppVer=$ver`" `"/DSourceDir=$src\dist`" `"/DProjectDir=$src`" `"$src\installer\CreateAlbum.iss`"" "Inno Setup failed."
Write-Host "Windows installer built (version $ver)"
Invoke-Native "`"$py`" `"$src\installer\build_deb.py`" `"$linux`"" "Building the Linux files failed."
Invoke-Native "`"$py`" `"$src\installer\pack_linux.py`" `"$linux\CreateAlbum-Linux.tar.gz`" `"$linux\CreateAlbum-Setup.deb`" `"$linux\CreateAlbum-Linux.zip`"" "Packing the .tar.gz failed."
Write-Host "Upload $linux\CreateAlbum-Linux.tar.gz to Google Drive: Linux Finished Projects\CreateAlbum"
