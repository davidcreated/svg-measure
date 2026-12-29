import pytest

from conftest import needs_chrome, svg
from svg_measure.extractor import extract
from svg_measure.inspector import geometry_rows

ICON_IN_A_GROUP = svg('<style>.ic{fill:#00897B}</style>'
                      '<rect width="200" height="200" fill="#fff"/>'
                      '<g transform="translate(40 50) scale(2)"><path class="ic" d="M0 0H10V10H0Z"/></g>')


@needs_chrome
def test_an_icon_keeps_its_inherited_transform_and_colour():
    document, count = extract(ICON_IN_A_GROUP, 40, 50, 20, 20, keep_colours=True)
    assert count == 1
    row = geometry_rows(document)[0]
    assert (row["x"], row["y"], row["w"], row["h"]) == pytest.approx((40, 50, 20, 20))
    assert row["fill"]["hex"] == "#00897b"


@needs_chrome
def test_colours_become_current_color_by_default():
    document, _ = extract(ICON_IN_A_GROUP, 40, 50, 20, 20)
    assert 'fill="currentColor"' in document
    assert "#00897b" not in document


@needs_chrome
def test_the_view_box_is_squared_around_the_region():
    document, _ = extract(ICON_IN_A_GROUP, 40, 50, 30, 20)
    assert 'viewBox="40 45 30 30"' in document


@needs_chrome
def test_an_empty_region_extracts_nothing():
    assert extract(ICON_IN_A_GROUP, 150, 150, 10, 10) == (None, 0)


@needs_chrome
def test_the_view_box_grows_to_keep_overhanging_strokes():
    stroked = svg('<rect x="10" y="10" width="20" height="20" stroke="#000" stroke-width="2" fill="none"/>')
    document, _ = extract(stroked, 10, 10, 20, 20)
    assert 'viewBox="9 9 22 22"' in document
