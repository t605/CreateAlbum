# Used by the GitHub Actions workflow only: installs CreateAlbum-Setup.exe silently,
# checks the installed program, starts it, takes a picture of the screen and uninstalls.
# It installs for the current user, so do not run it on a computer where you use CreateAlbum.
param([Parameter(Mandatory)][string]$Setup, [Parameter(Mandatory)][string]$Screenshots)
$ErrorActionPreference = "Stop"

$app = Join-Path $env:LOCALAPPDATA "Programs\CreateAlbum"
$exe = Join-Path $app "CreateAlbum.exe"
$start = Join-Path ([Environment]::GetFolderPath("Programs")) "CreateAlbum.lnk"
$desktop = Join-Path ([Environment]::GetFolderPath("Desktop")) "CreateAlbum.lnk"
if (Test-Path $app) { throw "CreateAlbum is already installed here: stop, this check would remove it." }

$run = Start-Process $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/TASKS=desktopicon" -Wait -PassThru
if ($run.ExitCode -ne 0) { throw "Setup failed with code $($run.ExitCode)" }
foreach ($file in $exe, $start, $desktop, (Join-Path $app "README.txt"), (Join-Path $app "THIRD-PARTY-NOTICES.txt"), (Join-Path $app "licenses\LGPL-3.0.txt")) {
    if (-not (Test-Path $file)) { throw "Missing after install: $file" }
}
Write-Host "Installed: program, shortcuts, README and licence notices"

$run = Start-Process $exe -ArgumentList "--selftest" -Wait -PassThru
if ($run.ExitCode -ne 0) { throw "The installed program failed its self check" }

# The self checks print "selftest ok" into log.txt (the .exe has no console), so start with an empty log.
$log = Join-Path $env:LOCALAPPDATA "CreateAlbum\log.txt"
if (Test-Path $log) { Remove-Item $log }
$program = Start-Process $exe -PassThru
Start-Sleep -Seconds 25
if ($program.HasExited) { throw "The installed program closed by itself (code $($program.ExitCode))" }
New-Item -ItemType Directory -Force -Path $Screenshots | Out-Null
try {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $area = [Windows.Forms.Screen]::PrimaryScreen.Bounds
    $picture = New-Object Drawing.Bitmap $area.Width, $area.Height
    [Drawing.Graphics]::FromImage($picture).CopyFromScreen($area.Location, [Drawing.Point]::Empty, $area.Size)
    $picture.Save((Join-Path $Screenshots "installed_program_screen.png"), [Drawing.Imaging.ImageFormat]::Png)
} catch { Write-Host "No screen picture: $_" }
Stop-Process -Name CreateAlbum -Force
Start-Sleep -Seconds 3
if ((Test-Path $log) -and (Get-Content $log -Raw)) { Get-Content $log; throw "The program wrote errors to log.txt" }
Write-Host "Started and stayed open, no errors in the log"

Start-Process (Join-Path $app "unins000.exe") -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait
foreach ($attempt in 1..30) {   # the uninstaller finishes in a copy of itself
    if (-not ((Test-Path $exe) -or (Test-Path $start) -or (Test-Path $desktop))) { break }
    Start-Sleep -Seconds 2
}
foreach ($file in $exe, $start, $desktop) {
    if (Test-Path $file) { throw "Still there after uninstall: $file" }
}
Write-Host "Uninstalled"
