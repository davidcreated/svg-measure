import pytest

from conftest import needs_chrome, svg
from svg_measure.inspector import frame_size, geometry_rows, parse_label


def only_row(rows, tag):
    matches = [r for r in rows if r["tag"] == tag]
    assert len(matches) == 1, matches
    return matches[0]


@needs_chrome
def test_shapes_inside_transformed_groups_are_reported_in_the_design_frame():
    rows = geometry_rows(svg('<g transform="translate(100 60)"><rect width="50" height="30" fill="#000"/></g>'))
    rect = only_row(rows, "r")
    assert (rect["x"], rect["y"], rect["w"], rect["h"]) == pytest.approx((100, 60, 50, 30))


@needs_chrome
def test_scaled_groups_scale_the_corner_radius_and_stroke_width():
    rows = geometry_rows(svg(
        '<g transform="scale(2)"><rect x="5" y="5" width="10" height="10" rx="2" '
        'fill="none" stroke="#000" stroke-width="1.5"/></g>'))
    rect = only_row(rows, "r")
    assert (rect["x"], rect["w"], rect["rx"], rect["sw"]) == pytest.approx((10, 20, 4, 3))


@needs_chrome
def test_fills_set_by_css_classes_are_resolved():
    rows = geometry_rows(svg('<style>.card{fill:#1E88E5;fill-opacity:.5}</style>'
                             '<rect class="card" width="40" height="40"/>'))
    fill = only_row(rows, "r")["fill"]
    assert fill["hex"] == "#1e88e5"
    assert fill["alpha"] == pytest.approx(0.5)


@needs_chrome
def test_live_text_reports_its_font_size_and_string():
    rows = geometry_rows(svg('<text x="10" y="100" font-family="Arial" font-size="18" '
                             'font-weight="700">Total  balance</text>'))
    text = only_row(rows, "t")["text"]
    assert text["size"] == pytest.approx(18)
    assert text["weight"] == "700"
    assert text["string"] == "Total balance"


@needs_chrome
def test_definitions_and_clip_paths_are_not_reported():
    rows = geometry_rows(svg('<defs><rect id="d" width="9" height="9"/></defs>'
                             '<clipPath id="c"><rect width="200" height="200"/></clipPath>'
                             '<circle cx="50" cy="50" r="10" fill="#000" clip-path="url(#c)"/>'))
    assert [r["tag"] for r in rows] == ["c"]


def test_frame_size_reads_a_comma_separated_view_box():
    assert frame_size('<svg viewBox="0,0,390,844" width="100%">') == (390, 844)


def test_frame_size_falls_back_to_pixel_width_and_height():
    assert frame_size('<svg width="375px" height="812">') == (375, 812)


def test_frame_size_ignores_view_boxes_below_the_root():
    assert frame_size('<svg width="10" height="20"><symbol viewBox="0 0 1 1"/></svg>') == (10, 20)


@pytest.mark.parametrize("pair, expected", [
    ("Create mode:96.2", ("Create mode", 96.2, None)),
    ("Create mode:96.2:14.1", ("Create mode", 96.2, 14.1)),
    ("Total: £5:40.5:12", ("Total: £5", 40.5, 12)),
])
def test_parse_label_splits_trailing_measurements(pair, expected):
    assert parse_label(pair) == expected


def test_parse_label_rejects_a_label_without_a_width():
    with pytest.raises(SystemExit):
        parse_label("Create mode")
