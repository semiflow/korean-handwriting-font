# Generate the handwriting template PDF.
# Usage:  .\scripts\1_make_template.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
python -m khfont.template_generator --config "$root\config.yaml"
