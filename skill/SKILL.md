---
name: __SLUG__
description: Writes text in the user's own handwriting (Thai, English, digits, equations), as a new PDF/PNG/SVG page or onto a PDF they send, such as a worksheet with dotted lines or boxes. Use it whenever the user types /__SLUG__ or asks for something in "ลายมือฉัน", "ลายมือของฉัน", "เขียนด้วยลายมือ", "เขียนลงใบงาน", "my handwriting" or "handwritten", even if they name no style or format. Not for choosing fonts, recognising handwriting, or imitating anyone else's hand.
---

# Handwrite

The user's real handwriting, read from a sheet they filled in, is stored in `assets/`. The
engine writes every letter anew, so nothing repeats, and the same sentence twice looks written
twice. When this skill is on, handwriting for this user means this one; keep using it for later
requests in the conversation.

**Use the defaults and get on with it.** The user chose them on the sheet: __DEFAULTS__.
The script applies them by itself. Do not ask
about style. Change something only when they say so.

Run the script from this skill's folder; `scripts/handwrite.py --help` lists everything. It needs
Node.js and the Python packages Pillow, pypdf, pdfplumber, pypdfium2 and numpy.

## Text to a page

```bash
python3 scripts/handwrite.py write text.txt -o out.__FORMAT__
```

Save the text to a UTF-8 file first. One line of the file is one paragraph; lines wrap by themselves.

| They say | Add |
|---|---|
| รีบ / ตั้งใจ / ง่วง / มือสั่น / กดแรง | `--mood rush` / `care` / `sleepy` / `shaky` / `press` |
| bigger, smaller | `--size 8` (line spacing follows) |
| grid, blank paper | `--paper grid`, `--paper plain` |
| a picture to paste, transparent | `-o out.png` (cut to the writing, no paper) |
| ballpoint look for printing | `--nib ball` |
| black, red | `--color "#17181c"`, `--color "#c5202e"` |

## Onto a PDF they send

1. `python3 scripts/handwrite.py spots form.pdf` lists the places to write (dotted lines, rules,
   boxes) with ids such as `p1-3`, in reading order, and saves pictures with the places marked.
   Look at the pictures: the `label` is only the nearest printed text and can be wrong.
2. Write `jobs.json`, then place it:

```json
[{"at": ["p1-1", "p1-2"], "text": "an answer that starts after the label and runs on below"},
 {"at": "p1-3", "text": "first line\nsecond line", "skip": 1},
 {"page": 2, "x": 30, "y": 120, "width": 90, "lines": 2, "pitch": 8, "text": "anywhere"}]
```

```bash
python3 scripts/handwrite.py place form.pdf jobs.json -o form-written.pdf
```

`at` may be several places filled in turn. Without `at`, give millimetres from the top left, `y`
being the printed line to write on; a printed line within 2.5 mm of it is found and used, so
reading `y` off the grid by eye is accurate enough. `skip` leaves lines empty at the top; `size` and `mood` can
be set per item. Letter size follows the line spacing and shrinks a little to fit.

Layout is done for you: a short answer goes in the middle of its blank,
a paragraph starts a little way in, and lines are filled to the end, running a little past it
(up to 7 mm); only where that would reach the edge of the paper or
a printed frame are the last words hurried (more and more rush) to fit; writing never goes through a frame. A line never ends inside a word
or between a number and its unit, and never starts with a joining word such as โดย or และ.
Chemical names and foreign words get extra room from the Thai around them, with or without a space. So give
each paragraph as one line of text, with no spaces for indenting or centring and no breaks of your
own, and prefer the ids from `spots` for blanks. `"align": "left"` or `"center"` overrides it.

3. Look at the pictures it prints before sending the file: right place, not over printed text,
   and floating just above the line. People do not write along a line, though a letter or a tail
   dipping a little below it now and then is normal. The script does this by itself; if a line still runs through the letters, the
   printed line was not found, so give a better `y`. Heed any `WARNING` about writing over print.

If a page has no lines or boxes, or is a scan, `spots` saves it with a millimetre grid. Read x, y
and width off the grid, one item per answer.

If the text does not fit, nothing is saved and the message says by how much. Tell the user, or use
free lines nearby; do not cut their words silently.

## What to write

- Write the user's words exactly. If they ask you to work out or draft the content, do that, and
  show them the text in the reply as well: handwriting is harder to proofread.
- `WARNING: left out` names characters the handwriting does not have, such as subscripts. Rewrite
  them (`H₂O` as `H2O`) or tell the user; do not let them vanish unnoticed.
- If someone must read it easily, offer
  `--mood care` or a larger size.
- Leave signature lines empty and say so. A signature is the person's own act.
