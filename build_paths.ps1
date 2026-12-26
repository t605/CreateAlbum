# Where a build goes. Two levels above the project there may be shared folders ("_Shared" with a logo,
# "Finished tools" for finished builds). Without them everything stays inside the project.
param([string]$Root = $PSScriptRoot)
$above = [IO.Path]::GetFullPath((Join-Path $Root '..\..'))
$finished = Join-Path $above 'Finished tools'
$hasFinished = Test-Path -LiteralPath $finished
$release = Join-Path $Root 'dist\release'
if ($hasFinished) { $release = Join-Path $finished 'CreateAlbum' }
[pscustomobject]@{ Logo = (Join-Path $above '_Shared\logo.ico'); Release = $release; Shared = $hasFinished }
