# Crop scans, normalize, vectorize.
# Drop your filled PDF/PNG into .\input\ first.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

python -m khfont.scan_processor    --config "$root\config.yaml"
python -m khfont.glyph_normalizer  --config "$root\config.yaml"
python -m khfont.vectorizer        --config "$root\config.yaml"
