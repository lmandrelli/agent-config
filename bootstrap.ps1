# One-line install (Windows PowerShell):
#   irm https://raw.githubusercontent.com/lmandrelli/agent-config/main/bootstrap.ps1 | iex
# AGENT_CONFIG_DIR (default ~\DEV\agent-config) and AGENT_CONFIG_REPO override the defaults.
# Enable Developer Mode first so the installer can create symlinks.
$ErrorActionPreference = 'Stop'

$RepoUrl = if ($env:AGENT_CONFIG_REPO) { $env:AGENT_CONFIG_REPO } else { 'https://github.com/lmandrelli/agent-config' }
$Dir = if ($env:AGENT_CONFIG_DIR) { $env:AGENT_CONFIG_DIR } else { Join-Path $HOME 'DEV\agent-config' }

if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'agent-config: git is required' }
$Py = if (Get-Command py -ErrorAction SilentlyContinue) { @('py', '-3') }
      elseif (Get-Command python -ErrorAction SilentlyContinue) { @('python') }
      else { throw 'agent-config: Python 3 is required' }

if (Test-Path (Join-Path $Dir '.git')) {
    if (git -C $Dir status --porcelain) { Write-Host "agent-config: local changes in $Dir, not pulling" }
    else { git -C $Dir pull --ff-only --quiet }
} else {
    New-Item -ItemType Directory -Force -Path (Split-Path $Dir) | Out-Null
    git clone --quiet $RepoUrl $Dir
}

$exe = $Py[0]
$pyArgs = @($Py | Select-Object -Skip 1) + @((Join-Path $Dir 'install.py')) + $args
& $exe @pyArgs
exit $LASTEXITCODE
