# Compose syllables + build the TTF.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
python -m khfont.font_builder --config "$root\config.yaml"
