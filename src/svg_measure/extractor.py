"""Cut one icon or illustration out of a design export into its own SVG.

    svg-extract design.svg 30 266 20 15 icon.svg
    svg-extract design.svg 30 266 20 15 icon.svg --keep-colours
    svg-extract design.svg 30 266 20 15 icon.svg --keep-aspect

The four numbers are x y width height of a region in the design frame, as
svg-inspect prints them in geometry.txt. Every shape that lies wholly inside
the region is copied out with its exact vectors, and any transform it inherits
from parent groups is kept, so it lands where it was drawn. The new viewBox is
the region widened to a square around it, because apps draw icons in square
boxes (--keep-aspect keeps the region's own shape). It also grows just enough
to keep strokes that overhang the region from being clipped.

Fills and strokes become currentColor so the app can colour the icon from its
theme. --keep-colours writes the design's colours instead. Gradients and
patterns are not copied.

Needs Google Chrome or Chromium (set CHROME=/path/to/chrome to pick one).
"""

import argparse
import itertools
import json
import re
import sys

from svg_measure._chrome import read_svg, run_in_page

TOLERANCE = 0.6

PICK_JS = r"""
const [RX, RY, RW, RH, EPS] = %s;
const VECTOR = new Set(['path', 'rect', 'circle', 'ellipse', 'line', 'polygon', 'polyline']);

function setPaint(node, name, value, opacity) {
  const p = paint(value, parseFloat(opacity));
  node.removeAttribute(name + '-opacity');
  if (p.kind === 'none') { node.setAttribute(name, 'none'); return; }
  if (p.kind !== 'colour') { node.setAttribute(name, p.value); return; }
  node.setAttribute(name, p.hex);
  if (p.alpha < 0.995) node.setAttribute(name + '-opacity', +p.alpha.toFixed(3));
}

const picked = [];
for (const el of drawnElements()) {
  if (!VECTOR.has(el.localName)) continue;
  const b = frameBox(el);
  if (!b || (b.w < 0.01 && b.h < 0.01)) continue;
  if (b.x < RX - EPS || b.y < RY - EPS || b.x + b.w > RX + RW + EPS || b.y + b.h > RY + RH + EPS) continue;
  const cs = getComputedStyle(el);
  const copy = el.cloneNode(true);
  for (const name of ['class', 'style', 'transform', 'clip-path', 'mask', 'filter']) copy.removeAttribute(name);
  setPaint(copy, 'fill', cs.fill, cs.fillOpacity);
  setPaint(copy, 'stroke', cs.stroke, cs.strokeOpacity);
  if (cs.fillRule === 'evenodd') copy.setAttribute('fill-rule', 'evenodd');
  if (cs.stroke !== 'none') {
    copy.setAttribute('stroke-width', parseFloat(cs.strokeWidth));
    if (cs.strokeLinecap !== 'butt') copy.setAttribute('stroke-linecap', cs.strokeLinecap);
    if (cs.strokeLinejoin !== 'miter') copy.setAttribute('stroke-linejoin', cs.strokeLinejoin);
    if (cs.strokeDasharray !== 'none') copy.setAttribute('stroke-dasharray', cs.strokeDasharray.replace(/px/g, ''));
  }
  const pad = cs.stroke === 'none' ? 0 : parseFloat(cs.strokeWidth) * b.scale / 2;
  picked.push({matrix: b.matrix, svg: copy.outerHTML, box: [b.x - pad, b.y - pad, b.w + 2 * pad, b.h + 2 * pad]});
}
emit(picked);
"""

PAINT_ATTRIBUTE = re.compile(r'\b(fill|stroke)="(?!none")[^"]*"')
NAME_ATTRIBUTE = re.compile(r'\s(id|data-name)="[^"]*"')
IDENTITY = (1, 0, 0, 1, 0, 0)


def number(value):
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def placed(picked):
    groups = []
    for matrix, items in itertools.groupby(picked, key=lambda item: tuple(item["matrix"])):
        body = "\n".join(item["svg"] for item in items)
        if all(abs(a - b) < 1e-9 for a, b in zip(matrix, IDENTITY)):
            groups.append(body)
        else:
            groups.append(f'<g transform="matrix({" ".join(number(v) for v in matrix)})">\n{body}\n</g>')
    return "\n".join(groups)


def view_box(region, picked, keep_aspect):
    x, y, w, h = region
    left = min([x] + [item["box"][0] for item in picked])
    top = min([y] + [item["box"][1] for item in picked])
    right = max([x + w] + [item["box"][0] + item["box"][2] for item in picked])
    bottom = max([y + h] + [item["box"][1] + item["box"][3] for item in picked])
    x, y, w, h = left, top, right - left, bottom - top
    if keep_aspect:
        return x, y, w, h
    side = max(w, h)
    return x - (side - w) / 2, y - (side - h) / 2, side, side


def extract(svg, x, y, w, h, keep_colours=False, keep_aspect=False):
    picked = run_in_page(svg, PICK_JS % json.dumps([x, y, w, h, TOLERANCE]))
    if not picked:
        return None, 0
    body = placed(picked)
    if not keep_colours:
        body = PAINT_ATTRIBUTE.sub(r'\1="currentColor"', body)
        body = NAME_ATTRIBUTE.sub("", body)
    box = " ".join(number(v) for v in view_box((x, y, w, h), picked, keep_aspect))
    document = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" fill="none">\n'
                f"{body}\n</svg>\n")
    return document, len(picked)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="svg-extract", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("svg", help="the design export")
    parser.add_argument("x", type=float)
    parser.add_argument("y", type=float)
    parser.add_argument("w", type=float)
    parser.add_argument("h", type=float)
    parser.add_argument("out", help="where to write the icon SVG")
    parser.add_argument("--keep-colours", action="store_true", help="keep the design's colours")
    parser.add_argument("--keep-aspect", action="store_true",
                        help="keep the region's own shape instead of a square")
    args = parser.parse_args(argv)
    document, count = extract(read_svg(args.svg), args.x, args.y, args.w, args.h,
                              args.keep_colours, args.keep_aspect)
    if not document:
        sys.exit("nothing is drawn wholly inside that region")
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(document)
    print(f"{args.out}: {count} element(s)")


if __name__ == "__main__":
    main()
