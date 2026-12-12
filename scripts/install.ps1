<#
.SYNOPSIS
  Install the Claude Bridge MO2 plugin, the mo2 CLI and the Claude skill from this repo.

.DESCRIPTION
  - Links mo2_plugin\claude_bridge into <MO2>\plugins\claude_bridge (a directory junction,
    so edits in the repo take effect after an MO2 restart).
  - pip-installs the CLI in editable mode for the current user (`python -m mo2cli`, and `mo2`
    if your user Scripts folder is on PATH).
  - Links skills\mo2 into ~\.claude\skills\mo2.

.PARAMETER MO2Path
  Mod Organizer 2 install folder (the one containing ModOrganizer.exe).

.PARAMETER Uninstall
  Remove the links and uninstall the CLI.

.EXAMPLE
  .\scripts\install.ps1 -MO2Path C:\Modding\MO2
#>
[CmdletBinding()]
param(
    [string]$MO2Path = "C:\Modding\MO2",
    [switch]$SkipPlugin,
    [switch]$SkipCli,
    [switch]$SkipSkill,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$pluginSource = Join-Path $repo "mo2_plugin\claude_bridge"
$skillSource = Join-Path $repo "skills\mo2"
$skillTarget = Join-Path $HOME ".claude\skills\mo2"

function Set-Junction([string]$Link, [string]$Target) {
    if (Test-Path $Link) {
        $item = Get-Item $Link -Force
        if ($item.LinkType -eq "Junction" -or $item.LinkType -eq "SymbolicLink") {
            if (($item.Target | Select-Object -First 1) -eq $Target) {
                Write-Host "  already linked: $Link"
                return
            }
            $item.Delete()
        } else {
            throw "$Link exists and is not a link; move it aside first."
        }
    }
    New-Item -ItemType Directory -Force (Split-Path -Parent $Link) | Out-Null
    New-Item -ItemType Junction -Path $Link -Target $Target | Out-Null
    Write-Host "  linked $Link -> $Target"
}

function Remove-Junction([string]$Link) {
    if (Test-Path $Link) {
        $item = Get-Item $Link -Force
        if ($item.LinkType) {
            $item.Delete()
            Write-Host "  removed $Link"
        } else {
            Write-Warning "$Link is not a link; left alone."
        }
    }
}

if (-not $SkipPlugin) {
    if (-not (Test-Path (Join-Path $MO2Path "ModOrganizer.exe"))) {
        throw "ModOrganizer.exe not found in '$MO2Path'. Pass -MO2Path."
    }
    $pluginLink = Join-Path $MO2Path "plugins\claude_bridge"
    Write-Host "MO2 plugin:"
    if ($Uninstall) { Remove-Junction $pluginLink } else { Set-Junction $pluginLink $pluginSource }
    if (Get-Process ModOrganizer -ErrorAction SilentlyContinue) {
        Write-Warning "Mod Organizer 2 is running: restart it to load the change."
    }
}

if (-not $SkipCli) {
    Write-Host "CLI:"
    if ($Uninstall) {
        python -m pip uninstall -y mo2cli
    } else {
        python -m pip install --user --quiet -e $repo
        if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
        $scripts = python -c "import sysconfig; print(sysconfig.get_path('scripts', 'nt_user'))"
        Write-Host "  installed: run 'python -m mo2cli status'"
        if (($env:Path -split ";") -notcontains $scripts) {
            Write-Host "  (for a bare 'mo2' command, add $scripts to your PATH)"
        }
    }
}

if (-not $SkipSkill) {
    Write-Host "Claude skill:"
    if ($Uninstall) { Remove-Junction $skillTarget } else { Set-Junction $skillTarget $skillSource }
}

Write-Host "Done."
