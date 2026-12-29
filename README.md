# svg-measure

Two command-line tools that read an SVG design export and print the numbers a coding agent needs to build that screen: where every shape sits, how big it is, its colours, stroke and corner radius, the font size of each label, and any icon as an SVG of its own.

Coding agents such as Claude Code, Cursor and Copilot write UI code well, but when all they have is a picture of the design, they estimate every size. Padding of 12 and 16 look much alike in a screenshot, and so do 15px and 16px text, so the screen comes out close to the design and a few pixels off almost everywhere. svg-measure takes those numbers from the design file instead.

## Why read the SVG

Figma, Sketch, Illustrator and Penpot can all export a frame as SVG, and the export holds the design's real geometry. A model can't use it directly, though. Text is usually outlined into paths, so no font size is written down, and one screen can be hundreds of kilobytes of path data. svg-measure has headless Chrome lay the file out, then reports every element's box in the design's own coordinates as a short table sorted from top to bottom.

## Install

```bash
pip install "svg-measure[fonts] @ git+https://github.com/davidcreated/svg-measure"
```

You need Python 3.9 or newer and Google Chrome or Chromium. If Chrome isn't found, set `CHROME=/path/to/chrome`. The `fonts` extra installs Pillow, which the slices and font fitting use; without it you still get `render.png` and `geometry.txt`.

## svg-inspect

```bash
svg-inspect design.svg --out design
```

It writes three kinds of file to `design/`:

| File | What it holds |
|---|---|
| `render.png` | the design at 2x, drawn by headless Chrome |
| `slice_N.png` | `render.png` cut into pieces 1400 px tall, small enough for a model to read at full size |
| `geometry.txt` | every drawn element, sorted top to bottom |

`--min-y 120` leaves out rows above y = 120, which skips a phone status bar.

### Reading geometry.txt

| Column | Meaning |
|---|---|
| `y x w h` | the element's box in design units, after every transform |
| `tag` | `p` path, `r` rect, `c` circle, `e` ellipse, `l` line, `g` polygon or polyline, `t` text, `i` image, `u` use |
| `fill`, `stroke` | the colour as rendered, including colours set by CSS; `#rrggbb/50%` when it is partly transparent, `url` for a gradient or pattern, `-` for none |
| `sw` | stroke width |
| `rx` | corner radius of a rect |
| `text` | for live `<text>`: font size, weight, family and the string |

Elements inside `defs`, clip paths, masks, patterns and symbols are left out, because they are never drawn on their own.

### Font sizes for outlined text

An outlined label appears as a `p` row whose box is the ink of its glyphs. Pass the font file and the label with its width, and optionally its height:

```console
$ svg-inspect design.svg --out design --font Lato-Bold.ttf --text "View history:85:13.7"
 15.02px  'View history'  (width 85); 15.01px from height 13.7
```

The tool draws the label at 400px with Pillow, measures the ink, and scales it to the width you gave. With a height it fits a second time from that. When the two sizes differ by more than 2% it says so, which usually means the wrong font or weight, or a path that holds more than this one label. Repeat `--text` for as many labels as you need.

## svg-extract

```bash
svg-extract design.svg 43 45 18 14 icon.svg
```

The four numbers are a region, `x y w h`, read from `geometry.txt`. Every shape that lies wholly inside it is copied into a new SVG with its original vectors and the transform it inherits from its parent groups. Fills and strokes become `currentColor` so the app can colour the icon from its theme; `--keep-colours` keeps the design's colours. The viewBox is squared around the region, since apps draw icons in square boxes (`--keep-aspect` keeps the region's shape), and it grows just enough that strokes hanging over the region's edge aren't clipped.

## Worked example

[`examples/card.svg`](examples/card.svg) is a small made-up card. Its three grey, black and blue labels are outlined from [Lato](https://fonts.google.com/specimen/Lato); "Add money" is live text, and the button's colour comes from a CSS class.

![The example card: a wallet icon, "Total balance", "2,480.00", an "Add money" button and a "View history" link](docs/card.png)

```console
$ svg-inspect examples/card.svg --out card
frame 360 x 240  ->  card
render.png 720x480, 1 slice(s)
geometry.txt: 10 elements
```

`card/geometry.txt`:

```text
      y       x       w       h  tag  fill         stroke       sw     rx     text
    0.0     0.0   360.0   240.0    r  #ffffff      -                -      -
   16.5    16.5   327.0   207.0    r  #f5f7fa      #e4e7ec          1     16
   32.0    32.0    40.0    40.0    c  #e8f1fd      -                -      -
   45.0    43.0    18.0    14.0    r  -            #1e88e5        1.5      3
   52.0    55.0     6.0     0.0    p  -            #1e88e5        1.5      -
   93.7    32.2    79.7    10.4    p  #667085      -                -      -
  119.5    33.2   108.2    24.4    p  #101828      -                -      -
  164.0    32.0   140.0    40.0    r  #1e88e5      -                -     12
  175.0    61.2    81.7    17.2    t  #ffffff      -                -      -     15px 700 Lato "Add money"
  177.9   196.0    85.0    13.7    p  #1e88e5      -                -      -
```

Reading it:

- The card has a 1px `#e4e7ec` border centred on 16.5, so its outer edge is 16 from the frame, and its corner radius is 16.
- The icon badge is a 40 × 40 circle at (32, 32): 16 of padding inside the card's edge.
- The button is 140 × 40 with radius 12. Its `#1e88e5` came from the CSS class, and its label is live text, so the size is in the file: 15px, weight 700.
- The other three labels are outlined, so their sizes come from fitting:

```console
$ svg-inspect examples/card.svg --out card --font Lato-Bold.ttf --text "2,480.00:108.2:24.4" --text "View history:85:13.7"
note: Pillow has no libraqm, so kerning is ignored; for labels with kerned pairs such as To or AV, trust the size from height
 27.99px  '2,480.00'  (width 108.2); 27.89px from height 24.4
 15.02px  'View history'  (width 85); 15.01px from height 13.7
```

These runs were on a Mac, where Pillow is built without libraqm, so each one prints that note; it is left out of the blocks below. The amount is 28px and the link is 15px.

"Total balance" was laid out with kerning, which pulls the "o" in under the "T". Without libraqm, Pillow sets the pair wider, so the width estimate comes out small while the height still gives 14:

```console
$ svg-inspect examples/card.svg --out card --font Lato-Regular.ttf --text "Total balance:79.7:10.4"
 13.74px  'Total balance'  (width 79.7); 13.96px from height 10.4
```

Fit "View history" against the regular weight by mistake and the two estimates split:

```console
$ svg-inspect examples/card.svg --out card --font Lato-Regular.ttf --text "View history:85:13.7"
 15.45px  'View history'  (width 85); 15.01px from height 13.7  <- disagree: check the font, weight, or that the path holds only this label
```

The wallet glyph sits at (43, 45), 18 × 14, inside a translated group. Cutting it out keeps the translation. The viewBox grows by half the 1.5 stroke on each side, then is squared:

```console
$ svg-extract examples/card.svg 43 45 18 14 wallet.svg
wallet.svg: 2 element(s)
```

```xml
<svg xmlns="http://www.w3.org/2000/svg" viewBox="42.25 42.25 19.5 19.5" fill="none">
<g transform="matrix(1 0 0 1 32 32)">
<rect x="11" y="13" width="18" height="14" rx="3" stroke="currentColor" stroke-width="1.5" fill="none"></rect>
<path d="M23 20H29" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" fill="none"></path>
</g>
</svg>
```

## Using it with a coding agent

Give the agent these commands and tell it to take every number from `geometry.txt`. [docs/for-llm-agents.md](docs/for-llm-agents.md) explains why this works better than a screenshot, walks through the loop an agent should follow, and has a block to paste into `AGENTS.md`, `CLAUDE.md` or your Cursor rules.

## Limits

- Boxes are axis-aligned, so a rotated shape reports the box around it.
- A live text row's box is the browser's layout box for the line. Its family is whatever the file names, installed or not.
- Font fitting lays the label out with Pillow. Pillow applies the font's kerning only when it is built with libraqm, as the Linux wheels are; elsewhere `svg-inspect` prints a note, and a label with kerned pairs such as "To" or "AV" fits a little small from its width. Letter spacing added in the design shifts the width estimate the same way. The height estimate doesn't depend on spacing, so trust it in both cases.
- svg-extract doesn't copy gradients or patterns.
- Both tools need Chrome. They rely on the browser's own layout of the SVG, so CSS, transforms and nested viewports are handled the way a browser handles them.

## Development

```bash
python -m venv .venv
.venv/bin/pip install -e '.[test]'
.venv/bin/pytest
```

Tests that need Chrome or a system font are skipped when those are missing, except on CI, where they fail instead.

## Licence

Apache-2.0. See [LICENSE](LICENSE).
