import shutil
import pytest

from khfont.vectorizer import parse_svg


SAMPLE_SVG = '''<?xml version="1.0" standalone="no"?>
<svg version="1.0" xmlns="http://www.w3.org/2000/svg"
 width="256.000000pt" height="256.000000pt" viewBox="0 0 256.000000 256.000000"
 preserveAspectRatio="xMidYMid meet">
<g transform="translate(0.000000,256.000000) scale(0.1,-0.1)" fill="#000000" stroke="none">
<path d="M100 100 L900 100 L900 900 L100 900 Z"/>
</g>
</svg>'''


def test_parse_svg_extracts_path_and_viewbox():
    parsed = parse_svg(SAMPLE_SVG)
    assert parsed["viewBox"][:2] == [0.0, 0.0]
    assert len(parsed["paths"]) == 1
    assert parsed["paths"][0].startswith("M100 100")
    assert parsed["transform"] is not None


def test_potrace_invocation_when_available(tmp_path):
    if not shutil.which("potrace"):
        pytest.skip("potrace not installed")
    # Smoke: just verify the binary works on a tiny bitmap.
    from PIL import Image
    img = Image.new("1", (32, 32), 1)
    for x in range(8, 24):
        for y in range(8, 24):
            img.putpixel((x, y), 0)
    pbm = tmp_path / "a.pbm"; img.save(pbm)
    out = tmp_path / "a.svg"
    import subprocess
    res = subprocess.run(["potrace", "-s", "-o", str(out), str(pbm)],
                         capture_output=True, text=True)
    assert res.returncode == 0
    assert out.exists()
    assert "<svg" in out.read_text()
