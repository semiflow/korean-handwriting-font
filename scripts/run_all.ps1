# Full pipeline: template → (you write & scan) → process → build.
# Assumes scans are already in .\input\.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
& "$PSScriptRoot\1_make_template.ps1"
Write-Host ""
Write-Host "Now print or open templates\*.pdf in your iPad note app, write the"
Write-Host "characters, export the filled file back to .\input\, then re-run"
Write-Host "scripts\2_process_scans.ps1 and scripts\3_build_font.ps1."
