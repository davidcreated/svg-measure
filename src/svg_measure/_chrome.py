"""Headless Chrome helpers shared by svg-inspect and svg-extract."""

import html
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
)
COMMANDS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")

EMBEDDED_IMAGE = re.compile(r"data:image/[a-zA-Z0-9.+-]+;base64,[A-Za-z0-9+/=\s]+")
SCRIPT_ELEMENT = re.compile(r"<script\b.*?</script\s*>", re.S | re.I)
EVENT_ATTRIBUTE = re.compile(r"\son[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*')", re.I)
OUTPUT_ID = "svg-measure-out"

PAGE_HELPERS_JS = r"""
const ROOT = document.querySelector('svg');
const TO_ROOT = ROOT.getScreenCTM().inverse();
const NOT_DRAWN = 'defs,pattern,clipPath,mask,marker,symbol,linearGradient,radialGradient,filter';
const SHAPES = 'path,rect,circle,ellipse,line,polygon,polyline,text,image,use';

function drawnElements() {
  return [...ROOT.querySelectorAll(SHAPES)].filter(el => {
    if (el.closest(NOT_DRAWN)) return false;
    const cs = getComputedStyle(el);
    return cs.display !== 'none' && cs.visibility !== 'hidden';
  });
}

function frameBox(el) {
  let b;
  try { b = el.getBBox(); } catch (e) { return null; }
  const ctm = el.getScreenCTM();
  if (!ctm) return null;
  const m = TO_ROOT.multiply(ctm);
  const corners = [[b.x, b.y], [b.x + b.width, b.y], [b.x, b.y + b.height], [b.x + b.width, b.y + b.height]];
  const xs = corners.map(([x, y]) => m.a * x + m.c * y + m.e);
  const ys = corners.map(([x, y]) => m.b * x + m.d * y + m.f);
  const x = Math.min(...xs), y = Math.min(...ys);
  return {
    x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y,
    scale: Math.sqrt(Math.abs(m.a * m.d - m.b * m.c)),
    matrix: [m.a, m.b, m.c, m.d, m.e, m.f],
  };
}

function paint(value, opacity) {
  if (!value || value === 'none') return {kind: 'none'};
  if (value.startsWith('url')) return {kind: 'url', value};
  const m = value.match(/rgba?\(([^)]*)\)/);
  if (!m) return {kind: 'other', value: value.replace(/\s+/g, '')};
  const p = m[1].split(/[\s,\/]+/).filter(Boolean).map(parseFloat);
  const hex = '#' + p.slice(0, 3).map(v => Math.round(v).toString(16).padStart(2, '0')).join('');
  const alpha = (p.length > 3 ? p[3] : 1) * (isNaN(opacity) ? 1 : opacity);
  return {kind: 'colour', hex, alpha};
}

function emit(value) {
  document.getElementById('%s').textContent = JSON.stringify(value);
}
""" % OUTPUT_ID


def find_chrome():
    override = os.environ.get("CHROME")
    if override:
        return override
    for path in CANDIDATES:
        if os.path.exists(path):
            return path
    for name in COMMANDS:
        found = shutil.which(name)
        if found:
            return found
    return None


def require_chrome():
    path = find_chrome()
    if not path:
        sys.exit("Chrome not found: install Google Chrome or Chromium, or set CHROME=/path/to/chrome")
    return path


def chrome_command(*args):
    return [require_chrome(), "--headless", "--hide-scrollbars",
            *shlex.split(os.environ.get("CHROME_FLAGS", "")), *args]


def read_svg(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def sanitise(svg):
    svg = EMBEDDED_IMAGE.sub("", svg)
    svg = SCRIPT_ELEMENT.sub("", svg)
    return EVENT_ATTRIBUTE.sub("", svg)


def run_in_page(svg, script):
    workdir = tempfile.mkdtemp(prefix="svg_measure_")
    page = Path(workdir, "page.html")
    page.write_text(
        '<!doctype html><html><body style="margin:0">' + sanitise(svg)
        + f'<pre id="{OUTPUT_ID}"></pre><script>' + PAGE_HELPERS_JS + script
        + "</script></body></html>",
        encoding="utf-8")
    try:
        dom = subprocess.run(chrome_command("--dump-dom", page.as_uri()),
                             capture_output=True, text=True, timeout=180).stdout
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    found = re.search(f'<pre id="{OUTPUT_ID}">(.*?)</pre>', dom, re.S)
    if not found or not found.group(1).strip():
        sys.exit("Chrome returned no measurements; check that the file is a valid SVG")
    return json.loads(html.unescape(found.group(1)))


def screenshot(svg_path, png_path, width, height, scale):
    workdir = tempfile.mkdtemp(prefix="svg_measure_")
    page = Path(workdir, "render.html")
    page.write_text(
        '<!doctype html><html><body style="margin:0;background:#fff">'
        f'<img src="{Path(svg_path).resolve().as_uri()}" '
        f'style="display:block;width:{width}px;height:{height}px"></body></html>',
        encoding="utf-8")
    try:
        subprocess.run(chrome_command(
            f"--screenshot={os.path.abspath(png_path)}",
            f"--window-size={math.ceil(width)},{math.ceil(height)}",
            f"--force-device-scale-factor={scale:g}", page.as_uri()),
            capture_output=True, timeout=180)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    if not os.path.exists(png_path):
        sys.exit("Chrome did not write a screenshot")
