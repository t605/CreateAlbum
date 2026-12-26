# Used by the GitHub Actions workflow only: installs CreateAlbum-Setup.exe silently,
# checks the installed program, starts it, takes a picture of the screen and closes its window,
# installs again over a running program and uninstalls a running program.
# Nothing may be left: no process, no program file, no shortcut, no unpacked temporary folder.
# It installs for the current user, so do not run it on a computer where you use CreateAlbum.
param([Parameter(Mandatory)][string]$Setup, [Parameter(Mandatory)][string]$Screenshots)
$ErrorActionPreference = "Stop"

$app = Join-Path $env:LOCALAPPDATA "Programs\CreateAlbum"
$exe = Join-Path $app "CreateAlbum.exe"
$start = Join-Path ([Environment]::GetFolderPath("Programs")) "CreateAlbum.lnk"
$desktop = Join-Path ([Environment]::GetFolderPath("Desktop")) "CreateAlbum.lnk"
if (Test-Path $app) { throw "CreateAlbum is already installed here: stop, this check would remove it." }

function Get-Copies { @(Get-Process -Name CreateAlbum -ErrorAction SilentlyContinue) }
function Get-Unpacked { @(Get-ChildItem $env:TEMP -Directory -Filter "_MEI*" -ErrorAction SilentlyContinue | ForEach-Object Name) }
function Wait-NoCopies([int]$Seconds, [string]$After) {
    $watch = [Diagnostics.Stopwatch]::StartNew()
    while (Get-Copies) {
        if ($watch.Elapsed.TotalSeconds -gt $Seconds) { throw "Still running $Seconds s after $After" }
        Start-Sleep -Milliseconds 250
    }
    Write-Host ("No CreateAlbum process {0:N1} s after {1}" -f $watch.Elapsed.TotalSeconds, $After)
}
function Start-Window {   # starts the installed program and waits for its window
    $watch = [Diagnostics.Stopwatch]::StartNew()
    Start-Process $exe
    do {
        Start-Sleep -Milliseconds 500
        $window = Get-Copies | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
        if ($watch.Elapsed.TotalSeconds -gt 90) { throw "No window after 90 s" }
    } until ($window)
    Write-Host ("Window after {0:N1} s, processes: {1}" -f $watch.Elapsed.TotalSeconds, (Get-Copies).Count)
    Start-Sleep -Seconds 5
    $window
}
function Invoke-Setup([string]$Name, [string[]]$More) {
    $run = Start-Process $Setup -ArgumentList (@("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART") + $More) -Wait -PassThru
    if ($run.ExitCode -ne 0) { throw "$Name failed with code $($run.ExitCode)" }
}
$unpackedBefore = Get-Unpacked

Invoke-Setup "Setup" "/TASKS=desktopicon"
foreach ($file in $exe, $start, $desktop, (Join-Path $app "README.txt"), (Join-Path $app "THIRD-PARTY-NOTICES.txt"), (Join-Path $app "licenses\LGPL-3.0.txt")) {
    if (-not (Test-Path $file)) { throw "Missing after install: $file" }
}
Write-Host "Installed: program, shortcuts, README and licence notices"

$run = Start-Process $exe -ArgumentList "--selftest" -Wait -PassThru
if ($run.ExitCode -ne 0) { throw "The installed program failed its self check" }

# The self checks print "selftest ok" into log.txt (the .exe has no console), so start with an empty log.
$log = Join-Path $env:LOCALAPPDATA "CreateAlbum\log.txt"
if (Test-Path $log) { Remove-Item $log }
$window = Start-Window
New-Item -ItemType Directory -Force -Path $Screenshots | Out-Null
try {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $area = [Windows.Forms.Screen]::PrimaryScreen.Bounds
    $picture = New-Object Drawing.Bitmap $area.Width, $area.Height
    [Drawing.Graphics]::FromImage($picture).CopyFromScreen($area.Location, [Drawing.Point]::Empty, $area.Size)
    $picture.Save((Join-Path $Screenshots "installed_program_screen.png"), [Drawing.Imaging.ImageFormat]::Png)
} catch { Write-Host "No screen picture: $_" }

# 1. close the window as a person does: every process has to end by itself
if (-not $window.CloseMainWindow()) { throw "The window did not accept closing" }
Wait-NoCopies 30 "closing the window"
if ((Test-Path $log) -and (Get-Content $log -Raw)) { Get-Content $log; throw "The program wrote errors to log.txt" }
Write-Host "Started, closed, no errors in the log"

# 2. install again while the program is open
$null = Start-Window
Invoke-Setup "Setup over a running program" "/TASKS=desktopicon"
Wait-NoCopies 5 "installing over the running program"
if (-not (Test-Path $exe)) { throw "Missing after installing again: $exe" }

# 3. uninstall while the program is open
$null = Start-Window
Start-Process (Join-Path $app "unins000.exe") -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait
foreach ($attempt in 1..30) {   # the uninstaller finishes in a copy of itself
    if (-not ((Test-Path $app) -or (Test-Path $start) -or (Test-Path $desktop))) { break }
    Start-Sleep -Seconds 2
}
foreach ($item in $app, $start, $desktop) {
    if (Test-Path $item) { Get-ChildItem $item -Recurse | ForEach-Object FullName; throw "Still there after uninstall: $item" }
}
Wait-NoCopies 5 "uninstalling the running program"
$left = @(Get-Unpacked | Where-Object { $unpackedBefore -notcontains $_ })
if ($left) { throw "Unpacked folders left in TEMP: $($left -join ', ')" }
Write-Host "Uninstalled"
