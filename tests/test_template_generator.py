from pathlib import Path
from khfont.template_generator import generate


def test_template_generates_pdf(tmp_path):
    out = tmp_path / "tmpl.pdf"
    # Pass an empty config dict via the real config.yaml; this is a smoke test.
    p = generate(output_path=out)
    assert Path(p).exists()
    assert Path(p).stat().st_size > 5_000  # non-trivial size
