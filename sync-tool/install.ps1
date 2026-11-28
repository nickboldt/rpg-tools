# sync-tool Windows installer.
# One line, from any PowerShell window:
#   powershell -ExecutionPolicy Bypass -c "irm https://raw.githubusercontent.com/nickboldt/rpg-tools/main/sync-tool/install.ps1 | iex"
# Installs to %USERPROFILE%\rpg-tools\sync-tool. Re-running updates the code.

$ErrorActionPreference = 'Stop'
$dest = Join-Path $env:USERPROFILE 'rpg-tools'
$tool = Join-Path $dest 'sync-tool'

# --- 1. Node.js (skip if already installed) ---
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Host 'Installing Node.js LTS via winget...'
    winget install --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements
    if ($LASTEXITCODE -ne 0) { throw 'winget failed - install Node.js from https://nodejs.org, open a NEW PowerShell, re-run' }
    # pick up the PATH winget just wrote, so we don't need a new window
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                [Environment]::GetEnvironmentVariable('Path', 'User')
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
        throw 'Node.js installed but not on PATH - open a NEW PowerShell window and re-run this installer'
    }
}

# --- 2. Download the code (zip, no git needed) ---
Write-Host "Downloading rpg-tools..."
$zip = Join-Path $env:TEMP 'rpg-tools.zip'
Invoke-WebRequest 'https://github.com/nickboldt/rpg-tools/archive/refs/heads/main.zip' -OutFile $zip
Expand-Archive $zip $env:TEMP -Force
New-Item -ItemType Directory -Force $dest | Out-Null
Copy-Item (Join-Path $env:TEMP 'rpg-tools-main\sync-tool') $dest -Recurse -Force
Remove-Item (Join-Path $env:TEMP 'rpg-tools-main') -Recurse -Force
Remove-Item $zip -Force

# --- 3. Dependencies ---
Write-Host 'Installing dependencies (js-yaml)...'
Push-Location $tool
npm install --no-fund --no-audit
if ($LASTEXITCODE -ne 0) { throw 'npm install failed' }
Pop-Location

# --- 4. Starter config ---
$cfg = Join-Path $tool 'my.sync.yaml'
if (-not (Test-Path $cfg)) {
    Copy-Item (Join-Path $tool 'example.sync.yaml') $cfg
    Write-Host "Created starter config: $cfg - edit your sources/targets in it."
}

Write-Host ''
Write-Host 'Done. To sync, edit the config then run:'
Write-Host "  cd $tool"
Write-Host '  node sync.js my.sync.yaml            (copy new/changed files)'
Write-Host '  node sync.js my.sync.yaml --delete   (also remove stale files)'
Write-Host '  node sync.js my.sync.yaml --dry-run  (preview only)'
