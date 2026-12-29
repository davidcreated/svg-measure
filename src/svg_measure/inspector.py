"""Measure an SVG design export so UI can be built from its exact numbers.

    svg-inspect design.svg                   render, slices and geometry
    svg-inspect design.svg --out ./design    choose the output folder
    svg-inspect design.svg --min-y 120       drop rows above y=120 (a status bar)
    svg-inspect design.svg --font Lato-Bold.ttf --text "Create mode:96.2"

Writes to the output folder:
  render.png    the design at 2x, drawn by headless Chrome
  slice_N.png   render.png cut into pieces 1400 px tall, small enough to read
  geometry.txt  every drawn element, top to bottom, in design-frame units:
                y x w h tag fill stroke sw rx [text]
                tags: p path, r rect, c circle, e ellipse, l line,
                      g polygon or polyline, t text, i image, u use

Design tools outline text into paths, so a font size is rarely written down.
Pass --font with one or more --text "label:width" pairs, where width is the
width of the label's path in geometry.txt, to get the font size that draws the
label at exactly that width. Add the height too ("label:width:height") for a
second estimate that should agree with the first.

Needs Google Chrome or Chromium (set CHROME=/path/to/chrome to pick one).
Slices and --font need Pillow: pip install "svg-measure[fonts]".
"""

import argparse
import json
import os
import re
import sys
import tempfile

from svg_measure._chrome import read_svg, run_in_page, screenshot

SLICE_HEIGHT = 1400
RENDER_SCALE = 2
FIT_SIZE = 400
DISAGREEMENT = 0.02

GEOMETRY_JS = r"""
const TAGS = {path: 'p', rect: 'r', circle: 'c', ellipse: 'e', line: 'l', polygon: 'g',
              polyline: 'g', text: 't', image: 'i', use: 'u'};
const rows = [];
for (const el of drawnElements()) {
  const b = frameBox(el);
  if (!b || (b.w < 1 && b.h < 1)) continue;
  const cs = getComputedStyle(el);
  const name = el.localName;
  const stroke = paint(cs.stroke, parseFloat(cs.strokeOpacity));
  const row = {
    y: b.y, x: b.x, w: b.w, h: b.h, tag: TAGS[name],
    fill: name === 'image' ? {kind: 'none'} : paint(cs.fill, parseFloat(cs.fillOpacity)),
    stroke,
    sw: stroke.kind === 'none' ? null : parseFloat(cs.strokeWidth) * b.scale,
    rx: null,
    text: null,
  };
  if (name === 'rect') {
    const r = parseFloat(el.getAttribute('rx') || el.getAttribute('ry') || cs.rx);
    if (r > 0) row.rx = r * b.scale;
  }
  if (name === 'text') {
    row.text = {
      size: parseFloat(cs.fontSize) * b.scale,
      weight: cs.fontWeight,
      family: cs.fontFamily.split(',')[0].replace(/["']/g, '').trim(),
      string: el.textContent.replace(/\s+/g, ' ').trim(),
    };
  }
  rows.push(row);
}
emit(rows);
"""

HEADER = "      y       x       w       h  tag  fill         stroke       sw     rx     text"
SVG_TAG = re.compile(r"<svg\b[^>]*>", re.S)
VIEW_BOX = re.compile(r"""viewBox\s*=\s*["']\s*([-+\d.eE]+)[\s,]+([-+\d.eE]+)[\s,]+([-+\d.eE]+)[\s,]+([-+\d.eE]+)""")
LENGTH = r"""\s*=\s*["']\s*([\d.]+)(px)?\s*["']"""


def frame_size(svg):
    root = SVG_TAG.search(svg)
    if not root:
        sys.exit("no <svg> element found")
    tag = root.group(0)
    box = VIEW_BOX.search(tag)
    if box:
        return float(box.group(3)), float(box.group(4))
    width = re.search(r"\bwidth" + LENGTH, tag)
    height = re.search(r"\bheight" + LENGTH, tag)
    if width and height:
        return float(width.group(1)), float(height.group(1))
    sys.exit("the root <svg> has no viewBox and no width/height in px")


def geometry_rows(svg):
    rows = run_in_page(svg, GEOMETRY_JS)
    return sorted(rows, key=lambda r: (round(r["y"], 1), round(r["x"], 1)))


def colour(p):
    if p["kind"] == "none":
        return "-"
    if p["kind"] == "url":
        return "url"
    if p["kind"] == "other":
        return p["value"]
    alpha = p["alpha"]
    return p["hex"] if alpha >= 0.995 else f"{p['hex']}/{round(alpha * 100)}%"


def number(value):
    return "-" if value is None else f"{round(value, 2):g}"


def format_row(row):
    line = (f"{row['y']:7.1f} {row['x']:7.1f} {row['w']:7.1f} {row['h']:7.1f}"
            f"  {row['tag']:>3}  {colour(row['fill']):<12} {colour(row['stroke']):<12}"
            f" {number(row['sw']):>5}  {number(row['rx']):>5}")
    text = row.get("text")
    if text:
        line += (f"     {number(text['size'])}px {text['weight']} {text['family'] or '-'}"
                 f" {json.dumps(text['string'], ensure_ascii=False)}")
    return line.rstrip()


def write_geometry(svg, out, min_y):
    rows = [r for r in geometry_rows(svg) if r["y"] >= min_y]
    with open(os.path.join(out, "geometry.txt"), "w", encoding="utf-8") as f:
        f.write(HEADER + "\n" + "\n".join(format_row(r) for r in rows) + "\n")
    print(f"geometry.txt: {len(rows)} elements")


def render(svg_path, out, width, height):
    png = os.path.join(out, "render.png")
    screenshot(svg_path, png, width, height, RENDER_SCALE)
    try:
        from PIL import Image
    except ImportError:
        print('render.png (pip install "svg-measure[fonts]" for slices)')
        return
    with Image.open(png) as image:
        count = 0
        for top in range(0, image.size[1], SLICE_HEIGHT):
            bottom = min(top + SLICE_HEIGHT, image.size[1])
            image.crop((0, top, image.size[0], bottom)).save(os.path.join(out, f"slice_{count}.png"))
            count += 1
        print(f"render.png {image.size[0]}x{image.size[1]}, {count} slice(s)")


def is_number(value):
    try:
        float(value)
    except ValueError:
        return False
    return True


def parse_label(pair):
    parts = pair.split(":")
    measured = []
    while len(parts) > 1 and len(measured) < 2 and is_number(parts[-1]):
        measured.insert(0, float(parts.pop()))
    if not measured:
        sys.exit(f'--text {pair!r}: expected "label:width" or "label:width:height"')
    label = ":".join(parts)
    return label, measured[0], measured[1] if len(measured) == 2 else None


def ink_extent(font_path, label):
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(font_path, FIT_SIZE)
    left, top, right, bottom = font.getbbox(label)
    pad = FIT_SIZE
    canvas = Image.new("L", (int(right - left) + 2 * pad, int(bottom - top) + 2 * pad), 0)
    ImageDraw.Draw(canvas).text((pad - left, pad - top), label, font=font, fill=255)
    ink = canvas.point(lambda v: 255 if v >= 128 else 0).getbbox()
    if not ink:
        sys.exit(f"{label!r} draws nothing in {font_path}")
    return (ink[2] - ink[0]) / FIT_SIZE, (ink[3] - ink[1]) / FIT_SIZE


def fit_size(font_path, label, width, height=None):
    ink_width, ink_height = ink_extent(font_path, label)
    from_width = width / ink_width
    from_height = height / ink_height if height is not None else None
    return from_width, from_height


def fit_fonts(font_path, pairs):
    try:
        from PIL import features
    except ImportError:
        sys.exit('--font needs Pillow: pip install "svg-measure[fonts]"')
    if not features.check("raqm"):
        print("note: Pillow has no libraqm, so kerning is ignored; for labels with kerned pairs"
              " such as To or AV, trust the size from height")
    for pair in pairs:
        label, width, height = parse_label(pair)
        from_width, from_height = fit_size(font_path, label, width, height)
        line = f"{from_width:6.2f}px  {label!r}  (width {width:g})"
        if from_height is not None:
            line += f"; {from_height:.2f}px from height {height:g}"
            if abs(from_height - from_width) / from_width > DISAGREEMENT:
                line += "  <- disagree: check the font, weight, or that the path holds only this label"
        print(line)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="svg-inspect", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("svg", help="the design export")
    parser.add_argument("--out", help="output folder (default: a new temp folder)")
    parser.add_argument("--min-y", type=float, default=0.0, help="drop rows above this y")
    parser.add_argument("--font", help="TTF/OTF file to fit --text labels against")
    parser.add_argument("--text", action="append", default=[], metavar="LABEL:WIDTH[:HEIGHT]",
                        help="a label and its measured glyph width (repeatable)")
    args = parser.parse_args(argv)
    if args.text and not args.font:
        parser.error("--text needs --font")
    svg = read_svg(args.svg)
    width, height = frame_size(svg)
    out = args.out or tempfile.mkdtemp(prefix="svg_inspect_")
    os.makedirs(out, exist_ok=True)
    print(f"frame {width:g} x {height:g}  ->  {out}")
    render(args.svg, out, width, height)
    write_geometry(svg, out, args.min_y)
    if args.font and args.text:
        fit_fonts(args.font, args.text)


if __name__ == "__main__":
    main()
