# Lumi installer for Windows.
#   irm https://stevejaman.github.io/lumi-ai/install.ps1 | iex
# Installs Lumi into %LOCALAPPDATA%\Lumi (or $env:LUMI_HOME), on the newest release, with its own
# Python environment; starts her at sign-in and turns on self-updates. Asks before installing
# Git, Python 3.11 or Ollama with winget. Run it again any time to repair an install.
#
# LumiSetup.exe runs this same script with its choices in the environment (no questions):
#   LUMI_YES=1            install missing Git / Python without asking
#   LUMI_OLLAMA=1|0       install Ollama / skip it        LUMI_STARTUP=0   don't start at sign-in
#   LUMI_AUTO_UPDATE=0    don't take releases automatically
#   LUMI_OPEN=0           don't open the setup page at the end
#   LUMI_REF=<commit>     install that commit instead of the newest release (CI)

$ErrorActionPreference = "Stop"
$Repo = "https://github.com/SteveJaman/lumi-ai.git"
$Dir = if ($env:LUMI_HOME) { $env:LUMI_HOME } else { Join-Path $env:LOCALAPPDATA "Lumi" }

function Say($msg) { Write-Host "  $msg" -ForegroundColor Cyan }
function Ask($msg) {
    if ($env:LUMI_YES -eq "1") { Say "$msg yes"; return $true }
    (Read-Host "  $msg [Y/n]") -notmatch '^(n|no)$'
}
function Off($name) { [Environment]::GetEnvironmentVariable($name) -eq "0" }
function Have($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}
function Winget-Install($id, $what) {
    if (-not (Have winget)) { throw "$what is missing and winget isn't available. Install $what, then run this again." }
    if (-not (Ask "Install $what with winget?")) { throw "$what is needed. Install it, then run this again." }
    winget install --id $id -e --source winget
    Refresh-Path
}

Write-Host "`nLumi installer" -ForegroundColor Magenta
Say "Folder: $Dir"

if (-not (Have git)) { Winget-Install "Git.Git" "Git" }
$py = $null
if (Have py) { try { & py -3.11 -c "import sys" 2>$null; if ($LASTEXITCODE -eq 0) { $py = @("py", "-3.11") } } catch {} }
if (-not $py) {
    Winget-Install "Python.Python.3.11" "Python 3.11"
    $py = @("py", "-3.11")
}

if (Test-Path (Join-Path $Dir ".git")) {
    Say "Updating the existing install"
    git -C $Dir fetch --tags --force --quiet origin
} else {
    Say "Downloading Lumi"
    git clone --quiet $Repo $Dir
}

# Newest release tag; before the first release, the current main (detached, so updates can move it).
$tag = git -C $Dir tag -l "v*" --sort=-v:refname | Select-Object -First 1
if ($env:LUMI_REF) { Say "Using $($env:LUMI_REF) (LUMI_REF)"; git -C $Dir checkout --quiet --detach $env:LUMI_REF }
elseif ($tag) { Say "Using release $tag"; git -C $Dir checkout --quiet $tag }
else { Say "No release yet: using the latest main"; git -C $Dir checkout --quiet --detach origin/main }

$venv = Join-Path $Dir ".venv"
$vpy = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $vpy)) {
    Say "Making Lumi's Python environment"
    & $py[0] $py[1] -m venv $venv
}
Say "Installing Lumi's packages (this takes a while the first time)"
& $vpy -m pip install --upgrade pip -q
& $vpy -m pip install -r (Join-Path $Dir "requirements.txt") -q
if ($LASTEXITCODE -ne 0) { throw "Installing packages failed; see the messages above." }

$envFile = Join-Path $Dir ".env"
if (-not (Test-Path $envFile)) { New-Item -ItemType File $envFile | Out-Null }
if (Off "LUMI_AUTO_UPDATE") {
    # Chosen off (also on a re-run): drop the line an earlier install added.
    $kept = @(Get-Content $envFile | Where-Object { $_ -notmatch '^LUMI_AUTO_UPDATE=' -and $_ -notmatch '^# Installed from the website: take releases' })
    Set-Content -Path $envFile -Value $kept -Encoding utf8
} elseif (-not (Select-String -Path $envFile -Pattern '^LUMI_AUTO_UPDATE=' -Quiet)) {
    Add-Content -Path $envFile -Value "`n# Installed from the website: take releases automatically when idle`nLUMI_AUTO_UPDATE=1" -Encoding utf8
}

if ((Off "LUMI_OLLAMA") -and -not (Have ollama)) {
    Say "Skipped Ollama: pick a cloud model in Lumi's setup, or install Ollama later."
} elseif (-not (Have ollama)) {
    if ($env:LUMI_OLLAMA -eq "1" -or (Ask "Lumi thinks with local models through Ollama. Install Ollama now?")) {
        winget install --id Ollama.Ollama -e --source winget
        Refresh-Path
    } else {
        Say "Skipped Ollama: pick a cloud model in Lumi's setup instead."
    }
}

if (Off "LUMI_STARTUP") {
    & $vpy (Join-Path $Dir "scripts\install_lumi_service.py") --remove | Out-Null
    Say "Not starting at sign-in (open Lumi from the Start menu)"
} else {
    Say "Starting Lumi at sign-in"
    & $vpy (Join-Path $Dir "scripts\install_lumi_service.py")
}
Say "Starting Lumi now (the first start takes a minute or two)"
& $vpy (Join-Path $Dir "scripts\lumi_open.py") --no-browser

Write-Host "`n  Lumi is installed. She'll open at http://127.0.0.1:5000 in a minute to finish setup." -ForegroundColor Green
Write-Host "  She updates herself when a new release comes out. Log: $Dir\data\tasks\service.log`n"
if (-not (Off "LUMI_OPEN")) { Start-Process "http://127.0.0.1:5000/setup" }
