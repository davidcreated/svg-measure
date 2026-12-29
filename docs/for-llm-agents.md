# Using svg-measure with a coding agent

This page is for engineers who hand UI work to an LLM agent and want the result to match the design pixel for pixel.

## Why agents drift from a design

When the only reference is a screenshot, a vision model has to estimate every size from pixels. It does that reasonably, but the values that make a screen look right are small and close together. Text at 15px and 16px, padding of 12 and 16, a radius of 12 or 14: in a picture these are almost the same, so the model picks a plausible value, and it is often one step off. Large images are also scaled down before most models see them, so a full phone screen at 2x arrives with less detail than it left with.

The SVG export has the real values, but not in a form a model can use. Design tools outline text into paths, so a label is a long run of path commands with no font size anywhere. Positions hide inside nested groups with their own transforms, and colours can sit in a CSS block at the top of the file. A single screen is often hundreds of kilobytes, which costs a lot of context and still doesn't state the numbers the agent needs.

What you get either way is a screen that looks close, with spacing, type and radii slightly wrong all over, which someone then fixes by hand.

## What svg-measure gives the agent

`geometry.txt` turns the design into one line per drawn element, sorted from top to bottom, with the box already in design units after every transform. Copying a number from a line of text is exact, and a whole screen is usually a few hundred lines, small enough to read in full or to search by y range.

The slices are for structure. They show which rows belong to the same card, list item or button, at a size a model can read at full resolution. The numbers still come from the geometry.

Font fitting handles outlined text. The agent gives a label's measured width, and its height if it wants a check, and gets back the font size that draws that label at that width. When the width and height estimates disagree by more than 2%, the tool says so, which catches a wrong font or weight before it ships.

`svg-extract` copies an icon's own vectors out of the design. Without it, agents tend to pick the nearest match from an icon library, which looks right at a glance and differs in stroke, corners and proportions.

## The loop

1. Run `svg-inspect design.svg --out design`. Add `--min-y` to drop a status bar.
2. Read the slices to understand the layout: what the sections are and which rows belong to each.
3. Read `geometry.txt` for every number. Sizes are `w` and `h`. Padding is a child's `x` minus its container's `x`. The gap between two stacked elements is the lower one's `y` minus the upper one's `y + h`. Radii are in `rx`, stroke widths in `sw`, colours in `fill` and `stroke`.
4. Map each number to a design token the project already has: spacing, radius, colour, type. Add a token only when the design repeats a value that no token covers.
5. For each outlined label, find its `p` row and fit the size: `svg-inspect design.svg --font Font-Weight.ttf --text "label:w:h"`.
6. Cut icons out with `svg-extract design.svg x y w h icon.svg`.
7. Build the screen.
8. Screenshot it at the design's frame width and compare it with the slices. When something differs, reread the numbers for that element instead of adjusting by eye.

## Things that trip agents up

- An outlined label's box is its ink. The top of the ink isn't the top of the text box: capitals and ascenders start below the line's top, and descenders hang below the baseline. To centre a label in a button, compare the centre of the ink box with the centre of the button.
- A fill and a border are often exported as two shapes with the same box, one filled and one stroked. Treat them as one element with both.
- A stroke is centred on the shape's edge. A rect at x = 16.5 with a 1px stroke has its outer edge at 16.
- A colour written as `#101828/50%` is 50% transparent. Keep the alpha; don't round it away.
- `url` in a colour column is a gradient or pattern. Open the SVG to read its stops if the screen needs it.
- Coordinates are in the design's frame. If the frame is 390 wide and the device is 390 points wide, they map one to one; otherwise scale them, or set the layout up to scale for you.

## Paste into your agent instructions

Copy this into `AGENTS.md`, `CLAUDE.md`, `.cursor/rules` or your tool's equivalent:

```markdown
## Building UI from SVG designs

- Never estimate a size from a screenshot. Run `svg-inspect <design.svg> --out <dir>`
  and take every size, gap, radius, stroke and colour from `<dir>/geometry.txt`.
- Look at `<dir>/slice_N.png` only to understand the layout. Numbers come from
  geometry.txt.
- Text in exports is outlined. Find the label's `p` row and get its font size with
  `svg-inspect <design.svg> --font <font file> --text "<label>:<w>:<h>"`.
  If the tool says the two estimates disagree, the font or weight is wrong.
- Cut icons out with `svg-extract <design.svg> <x> <y> <w> <h> <icon.svg>` instead of
  picking a similar icon from a library.
- Map every number to an existing design token. Add a token only when the design
  repeats a value no token has.
- When the screen is built, screenshot it at the design's width and compare it with
  the slices. Fix differences by rereading geometry.txt, not by eye.
```
