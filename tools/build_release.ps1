# Builds dist\ShipsMind-<version>.zip from what is in git, so nothing private can slip in.
param([Parameter(Mandatory = $true)][string]$Version)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$zip = Join-Path $root "dist\ShipsMind-$Version.zip"
New-Item -ItemType Directory -Force (Split-Path -Parent $zip) | Out-Null
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip }
git -C $root archive --format=zip "--prefix=ShipsMind-$Version/" -o $zip HEAD
if ($LASTEXITCODE -ne 0) { throw "git archive failed" }
Write-Host ("built {0} ({1:n1} MB)" -f $zip, ((Get-Item -LiteralPath $zip).Length / 1MB))
