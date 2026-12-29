import os

import pytest

from conftest import ON_CI, needs_chrome, svg
from svg_measure.inspector import fit_size, geometry_rows

FONTS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Verdana.ttf",
    "C:/Windows/Fonts/arial.ttf",
)
FONT = next((f for f in FONTS if os.path.exists(f)), None)
needs_font = pytest.mark.skipif(FONT is None and not ON_CI, reason="no known TrueType font on this machine")


def outlined(label, size):
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont

    font = TTFont(FONT)
    glyphs = font.getGlyphSet()
    scale = size / font["head"].unitsPerEm
    pen = SVGPathPen(glyphs)
    advance = 0
    for character in label:
        name = font.getBestCmap()[ord(character)]
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, 20 + advance * scale, 100)))
        advance += font["hmtx"][name][0]
    return pen.getCommands()


def measured_run(label):
    rows = geometry_rows(svg(f'<path d="{outlined(label, 16)}" fill="#000"/>', width=300))
    return rows[0]["w"], rows[0]["h"]


@needs_chrome
@needs_font
@pytest.mark.parametrize("label", ["Hello", "Create mode"])
def test_an_outlined_label_fits_back_to_its_font_size(label):
    from_width, from_height = fit_size(FONT, label, *measured_run(label))
    assert from_width == pytest.approx(16, abs=0.1)
    assert from_height == pytest.approx(16, abs=0.25)


@needs_chrome
@needs_font
def test_the_height_estimate_holds_when_kerning_differs():
    from_width, from_height = fit_size(FONT, "Total balance", *measured_run("Total balance"))
    assert from_height == pytest.approx(16, abs=0.25)
