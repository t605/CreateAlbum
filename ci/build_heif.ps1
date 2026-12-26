# Builds pillow-heif for Windows with a HEIC library that can only READ: no x265 (GPL) inside.
# Used by the GitHub Actions workflows. Needs Visual Studio and git, as the GitHub runners have them.
# Installs the result into the Python given by -Python, replacing the ready-made package from PyPI.
param([Parameter(Mandatory)][string]$Python)
$ErrorActionPreference = "Stop"

$pillowHeif = "1.9.0"
$vcpkgCommit = "d7b4974a4199586fda8201d74f80cacaaa27368d"   # vcpkg with libheif 1.23.7
$root = Join-Path $env:RUNNER_TEMP "heif"
$vcpkg = Join-Path $root "vcpkg"
$env:VCPKG_ROOT = $vcpkg

function Invoke-Native([string]$what) { if ($LASTEXITCODE -ne 0) { throw "$what failed" } }

if (-not (Test-Path (Join-Path $vcpkg "vcpkg.exe"))) {
    git init -q $vcpkg; Invoke-Native "git init"
    git -C $vcpkg fetch -q --depth 1 https://github.com/microsoft/vcpkg $vcpkgCommit; Invoke-Native "git fetch"
    git -C $vcpkg checkout -q FETCH_HEAD; Invoke-Native "git checkout"
    & (Join-Path $vcpkg "bootstrap-vcpkg.bat") -disableMetrics; Invoke-Native "vcpkg bootstrap"
}
# "core" leaves out the default features, one of which is the x265 encoder; libde265 is the reader.
& (Join-Path $vcpkg "vcpkg.exe") install "libheif[core,libde265]:x64-windows"; Invoke-Native "vcpkg install"

$installed = Join-Path $vcpkg "installed\x64-windows"
Copy-Item (Join-Path $installed "lib\heif.lib") (Join-Path $installed "lib\libheif.lib") -Force
$env:MSYS2_PREFIX = $installed     # pillow-heif's setup.py looks for the library under this name

$raw = Join-Path $root "raw"; $wheel = Join-Path $root "wheel"
foreach ($folder in $raw, $wheel) { if (Test-Path $folder) { Remove-Item $folder -Recurse -Force } }
& $Python -m pip wheel "pillow-heif==$pillowHeif" --no-binary pillow-heif --no-deps --no-cache-dir -w $raw; Invoke-Native "pip wheel"
& $Python -m pip install delvewheel; Invoke-Native "pip install delvewheel"
$built = (Get-ChildItem $raw -Filter "pillow_heif-*.whl").FullName
& $Python -m delvewheel repair --add-path (Join-Path $installed "bin") -w $wheel $built; Invoke-Native "delvewheel"
$repaired = (Get-ChildItem $wheel -Filter "pillow_heif-*.whl").FullName
& $Python -m pip install --force-reinstall --no-deps $repaired; Invoke-Native "pip install"

& $Python (Join-Path $PSScriptRoot "check_heif.py") $repaired; Invoke-Native "HEIC check"
