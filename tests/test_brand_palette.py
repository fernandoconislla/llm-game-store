"""Regression checks for the approved Neural Azure visual identity."""
import re
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
PALETTE = PUBLIC / "assets/brand/palette.css"
HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
APPROVED = {"#00B4FF", "#11151D", "#FFFFFF"}


def test_shared_palette_has_approved_base_colors():
    css = PALETTE.read_text(encoding="utf-8")
    for name, value in {"primary": "#00B4FF", "secondary": "#11151D", "contrast": "#FFFFFF"}.items():
        assert re.search(rf"--{name}:\s*{value}\s*;", css)


def test_ui_styles_use_shared_palette():
    for path, link in (
        (ROOT / "frontend/index.html", "/assets/brand/palette.css"),
        (PUBLIC / "owasp-lab/index.html", "../assets/brand/palette.css"),
    ):
        html = path.read_text(encoding="utf-8")
        assert link in html
    for path in (ROOT / "frontend/src/styles.css", PUBLIC / "owasp-lab/lab.css"):
        css = path.read_text(encoding="utf-8")
        assert not HEX.search(css), f"Hardcoded color in {path}"
        assert "var(--primary)" in css


def test_all_public_svg_brand_colors():
    paths = list(PUBLIC.rglob("*.svg"))
    assert len(paths) >= 4
    for path in paths:
        root = ElementTree.parse(path).getroot()
        for element in root.iter():
            for attribute in ("fill", "stroke", "stop-color"):
                value = element.get(attribute, "")
                if value.startswith("#"):
                    assert value.upper() in APPROVED, f"{path}: {value}"
        assert not re.search(r"#39ff14|#151815", path.read_text(encoding="utf-8"), re.I)


def test_no_legacy_brand_colors_in_ui_sources():
    paths = list((ROOT / "frontend/src").rglob("*")) + list((PUBLIC / "owasp-lab").rglob("*"))
    for path in paths:
        if path.is_file() and path.suffix in {".css", ".tsx", ".ts", ".html", ".mjs", ".js"}:
            assert not re.search(r"#39ff14|#151815|--green\b", path.read_text(encoding="utf-8"), re.I), path
