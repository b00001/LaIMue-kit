#!/usr/bin/env python3
"""Write text in one person's handwriting, the one stored in assets/.

  handwrite.py write notes.txt -o out.pdf        text to a page (.pdf, .png or .svg by the name)
  handwrite.py spots form.pdf                    where the PDF leaves room to write
  handwrite.py place form.pdf jobs.json -o out.pdf   write into those places

All lengths are millimetres from the top left of the page. "-" reads text from stdin.
"""
import argparse, json, math, os, random, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE, PT = Path(__file__).resolve().parent, 72 / 25.4
HAND = json.loads((HERE.parent / 'assets' / 'learned.json').read_text(encoding='utf8')); LIKE = HAND.get('like', {})      # what the writer ticked on the settings pages
INK = LIKE.get('color', '#000347'); SIZE, LEADING = LIKE.get('size', 6), LIKE.get('leading', 8)
LIFT = HAND.get('lift', .14)      # how high this hand floats above a line, in letter sizes
WANDER = .04     # how far a line of writing wanders up and down, in letter sizes
INDENT = LIKE.get('indent', 9)       # first line of a paragraph
OVER, EDGE = LIKE.get('over', 7), 5       # how far writing may run past the end of a line; how close it may come to the edge of the paper
SQUEEZE = LIKE.get('squeeze', .09)   # at the edge of the paper: how much of the line hurry may win back
WALL = 1.2      # how close writing may come to a printed frame or to words after the line
APART = 60       # the engine writes its lines this far apart, so each can be set on its own printed line
MOODS = ['normal', 'care', 'rush', 'sleepy', 'shaky', 'press']


def need(name, package=None):
    try: return __import__(name)
    except ImportError: sys.exit(f'Missing Python package: pip install {package or name}')


def engine(jobs):
    node = shutil.which('node') or sys.exit('Node.js is needed to run the handwriting engine (node was not found).')
    r = subprocess.run([node, str(HERE / 'strokes.js')], input=json.dumps(jobs), capture_output=True, text=True, encoding='utf8')
    if r.returncode: sys.exit('The handwriting engine failed:\n' + r.stderr[-1500:])
    return json.loads(r.stdout)


def tint(colour, force):       # light pressure leaves paler ink
    m = max(0, .5 - force) * .55
    return '#' + ''.join(f'{round(c + (255 - c) * m):02x}' for c in (int(colour[i:i + 2], 16) for i in (1, 3, 5)))


def rules(paper, w, h, top, left, leading):
    if paper == 'lined':
        n = int((h - 8 - top) / leading) + 1
        return [(0, top + i * leading + .8, w, top + i * leading + .8, '#b9cdea') for i in range(n)] + [(left - 5, 0, left - 5, h, '#eda0a6')]
    if paper == 'grid':
        return [(x, 0, x, h, '#d3deee') for x in range(5, int(w), 5)] + [(0, y, w, y, '#d3deee') for y in range(5, int(h), 5)]
    return []


def pdf_bytes(pages):
    """Vector PDF. pages: (width mm, height mm, rules, [(colour, strokes)])."""
    rgb = lambda c: ' '.join(f'{int(c[i:i + 2], 16) / 255:.3f}' for i in (1, 3, 5))
    objs = ['<</Type/Catalog/Pages 2 0 R>>', f'<</Type/Pages/Count {len(pages)}/Kids[{" ".join(f"{3 + 2 * i} 0 R" for i in range(len(pages)))}]>>']
    for i, (w, h, lines, inks) in enumerate(pages):
        c = [f'{PT:.5f} 0 0 {-PT:.5f} 0 {h * PT:.3f} cm 1 J 1 j .18 w'] + [f'{rgb(k)} RG {a:.2f} {b:.2f} m {x:.2f} {y:.2f} l S' for a, b, x, y, k in lines]
        for colour, strokes in inks:
            c.append(rgb(colour) + ' RG')
            for u in strokes: c.append(f'{u["w"]:.3f} w ' + ' '.join(f'{x:.2f} {y:.2f} {"l" if n else "m"}' for n, (x, y) in enumerate(u['p'])) + ' S')
        s = '\n'.join(c)
        objs += [f'<</Type/Page/Parent 2 0 R/MediaBox[0 0 {w * PT:.3f} {h * PT:.3f}]/Resources<<>>/Contents {4 + 2 * i} 0 R>>', f'<</Length {len(s)}>>stream\n{s}\nendstream']
    out, at = '%PDF-1.4\n', []
    for n, o in enumerate(objs): at.append(len(out)); out += f'{n + 1} 0 obj\n{o}\nendobj\n'
    x = len(out)
    return (out + f'xref\n0 {len(objs) + 1}\n0000000000 65535 f \n' + ''.join(f'{p:010d} 00000 n \n' for p in at) + f'trailer<</Size {len(objs) + 1}/Root 1 0 R>>\nstartxref\n{x}\n%%EOF').encode('latin1')


def picture(page, clear, dpi=300, up=2):
    need('PIL', 'Pillow')
    from PIL import Image, ImageDraw
    w, h, lines, inks = page; k = dpi / 25.4 * up; box = (0, 0, w, h)
    if clear:       # transparent: trimmed to the writing
        P = [q for _, S in inks for u in S for q in u['p']]
        if P: box = (min(p[0] for p in P) - 2, min(p[1] for p in P) - 2, max(p[0] for p in P) + 2, max(p[1] for p in P) + 2)
    size = (math.ceil((box[2] - box[0]) * k / up) * up, math.ceil((box[3] - box[1]) * k / up) * up)
    im = Image.new('RGBA', (size[0] // up, size[1] // up), (255, 255, 255, 0 if clear else 255))
    for colour, strokes in [(c, [{'w': .18, 'p': [(a, b), (x, y)]}]) for a, b, x, y, c in lines] + inks:
        m = Image.new('L', size, 0); d = ImageDraw.Draw(m)
        for u in strokes:
            q = [((x - box[0]) * k, (y - box[1]) * k) for x, y in u['p']]; r = u['w'] * k / 2
            d.line(q, fill=255, width=max(1, round(2 * r)))
            for x, y in q: d.ellipse((x - r, y - r, x + r, y + r), fill=255)
        im.paste(Image.new('RGBA', im.size, colour), (0, 0), m.resize(im.size, Image.LANCZOS))
    return im


def svg(page, clear):
    w, h, lines, inks = page
    s = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}" fill="none" stroke-linecap="round" stroke-linejoin="round">'
    if not clear: s += f'<rect width="{w}" height="{h}" fill="#fff"/>'
    s += ''.join(f'<path d="M{a} {b}L{x} {y}" stroke="{k}" stroke-width=".18"/>' for a, b, x, y, k in lines)
    for colour, S in inks: s += f'<g stroke="{colour}">' + ''.join(f'<path stroke-width="{u["w"]}" d="M' + 'L'.join(f'{x} {y}' for x, y in u['p']) + '"/>' for u in S) + '</g>'
    return s + '</svg>'


def sheets(pdf):
    """Pages as grey pictures, 10 dots a millimetre, for finding what is really printed where."""
    pdfium, np = need('pypdfium2'), need('numpy'); doc, seen = pdfium.PdfDocument(str(pdf)), {}
    def page(n):
        if n not in seen: seen[n] = np.array(doc[n - 1].render(scale=254 / 72).to_pil().convert('L'))
        return seen[n]
    return page


def printed(im, x, width, lo, hi, want):
    """The printed line (dots, rule, scan; slightly tilted too) nearest to `want` between lo and hi.
    Gives its upper edge at x, its thickness and its slope, or None."""
    np = need('numpy'); a, b = max(0, int((x + 1) * 10)), min(im.shape[1], int((x + width - 1) * 10)); t0 = max(0, int((lo - 2.5) * 10)); t1 = min(im.shape[0], int((hi + 2.5) * 10))
    if b - a < 100 or t1 - t0 < 12: return None
    n = max(6, int((b - a) / 45)); cut = np.linspace(a, b, n + 1).astype(int); dark = im[t0:t1] < 170
    D = np.array([dark[:, p:q].mean(1) for p, q in zip(cut, cut[1:])]); mid = (cut[:-1] + cut[1:]) / 2 - x * 10; best = None
    for slope in sorted(np.linspace(-.02, .02, 33), key=abs):
        E = np.full_like(D, 0)
        for i, m in enumerate(mid):
            h = int(round(slope * m)); E[i] = np.roll(D[i], -h)
        full = (E > .03).mean(0); ink = E.mean(0); rows = np.nonzero(full >= .85)[0]
        for g in np.split(rows, np.nonzero(np.diff(rows) > 1)[0] + 1) if len(rows) else []:
            u, v = g[0], g[-1] + 1; y = (t0 + u) / 10
            if v - u > 9 or not lo <= y <= hi: continue
            around = np.r_[ink[max(0, u - 9):max(0, u - 3)], ink[v + 3:v + 9]]       # text has ink above and below, a line has not
            if len(around) and around.mean() > .45 * ink[u:v].max(): continue
            w = ink[max(0, u - 4):v + 4]; score = (w * w).sum() / w.sum() - .1 * max(0, abs(y - want) - 1) - .3 * abs(slope)      # sharpest when the tilt is right
            if best is None or score > best[0] + 1e-6: best = (score, y, (v - u) / 10, float(slope))
    return best and best[1:]


def centre(strokes, x, width, rnd):
    """A short answer goes in the middle of its blank, by eye."""
    X = [q[0] for u in strokes for q in u['p']]
    if not X: return strokes
    free = width - (max(X) - min(X)); d = x + width / 2 - (max(X) + min(X)) / 2 + max(-1.5, min(1.5, rnd.gauss(0, .03 * max(0, free))))
    return [{'w': u['w'], 'p': [(round(a + d, 3), b) for a, b in u['p']]} for u in strokes]


def over_print(im, strokes, lines):
    """Length of writing (mm) that falls on printing other than the lines written on."""
    hit = 0
    for u in strokes:
        for (a, b), (c, d) in zip(u['p'], u['p'][1:]):
            x, y = (a + c) / 2, (b + d) / 2; p, q = int(y * 10), int(x * 10)
            if 0 <= p < im.shape[0] and 0 <= q < im.shape[1] and im[p, q] < 130 and not any(x0 - 1 < x < x0 + w + 1 and -.3 < y - v - sl * (x - x0) < th + .3 for v, th, sl, x0, w in lines): hit += math.hypot(c - a, d - b)
    return hit


def by_line(strokes, top, n):
    out = [[] for _ in range(n)]
    for u in strokes:
        y = sum(q[1] for q in u['p']) / len(u['p']); i = min(n - 1, max(0, round((y - top) / APART)))
        out[i].append({'w': u['w'], 'p': [(q[0], q[1] - top - i * APART) for q in u['p']]})
    return out


def lying(line, at, thick, tol):
    """Share of the ink that lies along the printed line instead of above it or crossing it."""
    on = total = 0
    for u in line:
        for (a, b), (c, d) in zip(u['p'], u['p'][1:]):
            l = math.hypot(c - a, d - b); total += l; y = (b + d) / 2 - at((a + c) / 2)
            if -tol < y < max(tol, thick): on += l
    return on / total if total else 0


def settle(lines, rows, size, pitch, rnd):
    """Set each written line on its printed line the way a hand does: floating a little above it,
    each line by its own amount, sinking slightly to the right, a letter or a tail dipping below now
    and then, but no writing along the line itself. rows: (x, y, thickness, slope, printed?).
    Seen on real ruled pages: 9 to 26 % of the letter size, 0 to 2 % of the ink on the line."""
    top = max(.10, min(.26, .17 * pitch / size)); usual = min(top, max(.09, math.exp(rnd.gauss(math.log(LIFT), .3)))); out = []
    for line, (x0, y, thick, slope, real) in zip(lines, rows):
        if not line: continue
        X = [q[0] for u in line for q in u['p']]; mid, wide = (min(X) + max(X)) / 2, max(X) - min(X)
        lift = min(top, max(.08, usual + rnd.gauss(0, .025))) * size if real else .02 * size
        sink = min(rnd.uniform(0, .012), .5 * lift / wide if wide else 0)
        if real and wide > 5 * size:        # drowsy writing sinks far; on paper with lines the line holds it back
            np = need('numpy'); P = np.array([q for u in line for q in u['p']]); bend = np.polyfit((P[:, 0] - x0) / 100, P[:, 1], 2); b = np.polyval(bend, (np.linspace(min(X), max(X), 30) - x0) / 100); over = b.max() - b.min()
            if over > .25 * size: keep = .6 * lift / over; line = [{'w': u['w'], 'p': [(q[0], q[1] - (1 - keep) * (float(np.polyval(bend, (q[0] - x0) / 100)) - b[0])) for q in u['p']]} for u in line]
        waves = [(rnd.gauss(0, WANDER * size), rnd.uniform(.12, .3) * 6 / size, rnd.uniform(0, 6.3)) for _ in range(2)] if real else []; sway = lambda a: sum(h * math.sin(f * a + t) for h, f, t in waves); at = lambda x: y + slope * (x - x0)
        put = lambda up: [{'w': u['w'], 'p': [(a, b + .03 * size + at(a) - up + sink * (a - mid) + sway(a)) for a, b in u['p']]} for u in line]
        done = put(lift)
        for _ in range(8 if real else 0):
            if lying(done, at, thick, .025 * size) <= .02: break
            lift += .02 * size; done = put(lift)
        if real and lying(done, at, thick, .025 * size) > .02:       # still sagging in places: the hand comes back up just there
            np = need('numpy'); C = np.arange(min(X), max(X) + size, size)
            for _ in range(4):
                P = np.array([(q[0], q[1] - at(q[0])) for u in done for q in u['p']]); push = []
                for c in C: near = P[abs(P[:, 0] - c) < size, 1]; push.append(max(0, float(np.percentile(near, 90)) + .1 * size) if len(near) else 0)
                push = np.convolve(np.pad(push, 1, mode='edge'), [.25, .5, .25], 'valid')
                done = [{'w': u['w'], 'p': [(a, b - float(np.interp(a, C, push))) for a, b in u['p']]} for u in done]
                if lying(done, at, thick, .025 * size) <= .02: break
        out += done
    return [{'w': u['w'], 'p': [(round(a, 3), round(b, 3)) for a, b in u['p']]} for u in out]


def blocked(im, start, end, rows, size):
    """Where the first thing printed between `start` and `end` stands beside these lines, in mm, or None: a frame
    or a table rule in any colour, or words. A hand stops before them just as it stops at the edge of the paper."""
    np = need('numpy'); a, b = max(0, int(start * 10)), min(im.shape[1], int(end * 10)); first = None
    for x, y, _, slope, _ in rows:
        y += slope * ((start + end) / 2 - x) if slope else 0
        tall = im[max(0, int((y - 1.3 * size) * 10)):int((y + .5 * size) * 10), a:b]; band = im[max(0, int((y - .8 * size) * 10)):max(0, int((y - 1.2) * 10)), a:b]
        if not tall.size or not band.size: continue
        hit = np.flatnonzero(((tall < 225).mean(0) > .9) | ((band < 140).sum(0) >= 3))
        if len(hit) and (first is None or hit[0] < first): first = int(hit[0])
    return None if first is None else (a + first) / 10


def past(free, wall=None, hard=1):
    """How a line may end when there are `free` mm of blank paper after it. It may run a little past its
    end; only when the edge of the paper, or a printed frame `wall` mm on, comes before that does the hand
    hurry (more and more rush) to get the word in; `hard`: no line is left to go on to, so hurry more."""
    room = free - EDGE if wall is None else min(free - EDGE, wall - WALL); return dict(over=max(0, min(OVER, room)), overLast=max(0, min(1.6 * OVER, room)), squeeze=hard * SQUEEZE if room < OVER else 1e-6)


def tell_missing(results):
    m = sorted({c for r in results for c in r['missing']})
    if m: print('WARNING: left out, the handwriting has no such character:', ' '.join(m))


def write(a):
    text = (sys.stdin.read() if a.text == '-' else Path(a.text).read_text(encoding='utf8')).rstrip('\n')
    if not text.strip(): sys.exit('There is no text to write.')
    out = Path(a.output); kind = out.suffix.lower()
    if kind not in ('.pdf', '.png', '.svg'): sys.exit('The output name must end in .pdf, .png or .svg')
    paper = a.paper or ('none' if kind == '.png' else LIKE.get('paper', 'lined')); left = a.left if a.left is not None else 26 if paper == 'lined' else 18
    seed = a.seed if a.seed is not None else random.SystemRandom().randrange(1 << 30)
    leading = a.leading or round(a.size * LEADING / SIZE, 2)
    r, = engine([dict(text=text, mood=a.mood, nib=a.nib, size=a.size, leading=APART, seed=seed, width=210, height=APART * 5000, left=left, right=14, top=28, bottom=0, indent=INDENT, **past(14))])
    tell_missing([r]); ink = tint(a.color, r['force']); per = int((297 - 28 - 16) / leading) + 1; L = by_line(r['pages'][0], 28, r['lines']); pages = []; ruled = paper == 'lined'
    for i in range(0, len(L), per):
        rows = [(left, 28 + j * leading + (.8 if ruled else 0), .18, 0, ruled) for j in range(per)]
        pages.append((210, 297, rules(paper, 210, 297, 28, left, leading), [(ink, settle(L[i:i + per], rows, a.size, leading, random.Random(seed * 31)))]))
    out.parent.mkdir(parents=True, exist_ok=True); names = [out]
    if kind == '.pdf': out.write_bytes(pdf_bytes(pages))
    else:
        names = [out] if len(pages) == 1 else [out.with_name(f'{out.stem}-{i + 1}{kind}') for i in range(len(pages))]
        for n, p in zip(names, pages):
            if kind == '.png': picture(p, paper == 'none').save(n, dpi=(300, 300))
            else: n.write_text(svg(p, paper == 'none'), encoding='utf8')
    print(f'{len(pages)} page(s), {r["lines"]} line(s):', *names)


def find(pdf):
    """Dotted lines, rules and boxes to write on. Neighbouring lines of one width form one place."""
    plumber = need('pdfplumber'); found = []; view = sheets(pdf)
    with plumber.open(pdf) as doc:
        for n, page in enumerate(doc.pages, 1):
            L, B = [], []
            dots = sorted((c for c in page.chars if c['text'] in '._…·‥'), key=lambda c: (round(c['bottom']), c['x0'])); run = []
            for c in dots + [None]:
                if run and (c is None or abs(c['bottom'] - run[-1]['bottom']) > 1.5 or c['x0'] - run[-1]['x1'] > 6):
                    if run[-1]['x1'] - run[0]['x0'] > 20 and len(run) + 2 * sum(q['text'] == '…' for q in run) > 4: L.append((run[0]['x0'], run[-1]['x1'], run[0]['bottom'] - .2 * run[0]['size'], run[0]['top'], run[0]['bottom']))
                    run = []
                if c: run.append(c)
            square = lambda c: 4 <= len(c['pts']) <= 7 and all(min(abs(x - c['x0']), abs(x - c['x1'])) < 1.5 and min(abs(y - c['top']), abs(y - c['bottom'])) < 1.5 for x, y in c['pts'])
            for r in page.rects + [c for c in page.curves if square(c)]:
                w, h = r['x1'] - r['x0'], r['bottom'] - r['top']
                if h < 2 and w > 60: L.append((r['x0'], r['x1'], r['bottom']))
                elif w > 60 and h > 14 and w * h < .85 * page.width * page.height: B.append((r['x0'], r['x1'], r['top'], r['bottom']))
            edge = lambda y, x0, x1: any(min(abs(y - b[2]), abs(y - b[3])) < 2 and x0 > b[0] - 3 and x1 < b[1] + 3 for b in B)
            for l in page.lines:
                if abs(l['top'] - l['bottom']) < 1.5 and l['x1'] - l['x0'] > 60 and not edge(l['top'], l['x0'], l['x1']): L.append((l['x0'], l['x1'], l['top']))
            exact = []      # where the line is on the paper; a font does not say how high its dots sit
            for q in L:
                lo, hi = (q[3], q[4]) if len(q) > 3 else (q[2] - 3, q[2] + 3); m = printed(view(n), q[0] / PT, (q[1] - q[0]) / PT, lo / PT, hi / PT, q[2] / PT)
                exact.append((q[0], q[1], m[0] * PT if m else q[2], m[1] if m else .2, m[2] if m else 0))
            L = exact; L.sort(key=lambda q: (q[2], q[0])); words = page.extract_words()
            dup = lambda q: any(o is not q and abs(o[2] - q[2]) < 1.5 and o[0] <= q[0] + 2 and o[1] >= q[1] - 2 and L.index(o) < L.index(q) for o in L)
            L = [q for q in L if not dup(q)]; groups = []
            text = [w for w in words if set(w['text']) - set('._…')]; level = lambda q: [w for w in text if w['top'] < q[2] < w['bottom'] + 3]
            before = lambda q: any(q[0] - 60 < w['x1'] <= q[0] + 4 for w in level(q)) or any(w['x0'] < q[0] - 2 and w['x1'] > q[0] + 4 for w in level(q))
            after = lambda q: any(q[1] - 4 <= w['x0'] < q[1] + 25 for w in level(q)) or any(w['x0'] < q[1] - 4 and w['x1'] > q[1] + 2 for w in level(q))
            for q in L:
                for g in groups:
                    p = g[-1]; gap = q[2] - p[2]
                    if not before(q) and not after(q) and not after(p) and abs(q[0] - p[0]) < 8 and abs(q[1] - p[1]) < 12 and 10 < gap < 60 and (len(g) < 2 or abs(gap - (g[1][2] - g[0][2])) < 2): g.append(q); break
                else: groups.append([q])
            near = lambda x0, y, up: ' '.join(w['text'] for w in words if (abs(w['bottom'] - y) < 7 and w['x1'] <= x0 + 3 if not up else y - 26 < w['bottom'] <= y - 1) and set(w['text']) - set('._…'))[-60:]
            for g in groups:
                pitch = (g[-1][2] - g[0][2]) / (len(g) - 1) if len(g) > 1 else None
                found.append(dict(page=n, kind='lines', x=max(q[0] for q in g) / PT, y=g[0][2] / PT, width=(min(q[1] for q in g) - max(q[0] for q in g)) / PT, lines=len(g), rows=[(q[0] / PT, q[2] / PT, q[3], q[4], True) for q in g], pitch=pitch and pitch / PT, inline=after(g[0]), beside=before(g[0]), label=near(g[0][0], g[0][2], False) or near(g[0][0], g[0][2], True)))
            for b in B:
                if any(b[0] - 3 < q[0] and q[1] < b[1] + 3 and b[2] < q[2] < b[3] - 2 for q in L): continue      # a ruled box: its lines are listed
                inside = [w for w in words if b[0] < w['x0'] < b[1] and b[2] < w['top'] < b[3]]; top = max([w['bottom'] for w in inside], default=b[2])
                if b[3] - top > 14: found.append(dict(page=n, kind='box', x=b[0] / PT + 2, y=top / PT, width=(b[1] - b[0]) / PT - 4, height=(b[3] - top) / PT, lines=None, pitch=None, label=' '.join(w['text'] for w in inside)[-60:]))
        sizes = [(p.width / PT, p.height / PT) for p in doc.pages]
    count = {}; found.sort(key=lambda f: (f['page'], round(f['y']), f['x']))      # numbered in reading order
    for f in found:
        count[f['page']] = count.get(f['page'], 0) + 1; f['id'] = f'p{f["page"]}-{count[f["page"]]}'
        for k in ('x', 'y', 'width', 'height', 'pitch'):
            if f.get(k): f[k] = round(f[k], 1)
    return found, sizes


def show(pdf, pages, folder, marks=(), grid=False):
    """Pictures of pages to look at, with places or a millimetre grid drawn on."""
    pdfium = need('pypdfium2'); from PIL import ImageDraw, ImageFont
    doc, names, k = pdfium.PdfDocument(str(pdf)), [], 130 / 25.4
    folder.mkdir(parents=True, exist_ok=True); font = ImageFont.load_default(15)
    for n in pages:
        im = doc[n - 1].render(scale=130 / 72).to_pil().convert('RGB'); d = ImageDraw.Draw(im)
        if grid:
            for v in range(10, 1000, 10):
                if v * k < im.width: d.line((v * k, 0, v * k, im.height), fill=(255, 120, 120) if v % 50 == 0 else (255, 215, 215)); d.text((v * k + 2, 2), str(v), fill='red', font=font)
                if v * k < im.height: d.line((0, v * k, im.width, v * k), fill=(255, 120, 120) if v % 50 == 0 else (255, 215, 215)); d.text((2, v * k + 1), str(v), fill='red', font=font)
        for f in marks:
            if f['page'] == n:
                y1 = f['y'] + (f.get('height') or (f['lines'] - 1) * (f['pitch'] or 0)); y0 = f['y'] - (0 if f['kind'] == 'box' else 5)
                d.rectangle((f['x'] * k, y0 * k, (f['x'] + f['width']) * k, y1 * k), outline='red', width=2); d.text((f['x'] * k + 3, y0 * k + 1), f['id'], fill='red', font=font)
        names.append(folder / f'page-{n}.png'); im.save(names[-1])
    return names


def spots(a):
    found, sizes = find(a.pdf); folder = Path(a.pictures or tempfile.mkdtemp(prefix='handwrite-')); empty = [n for n in range(1, len(sizes) + 1) if not any(f['page'] == n for f in found)]
    print(json.dumps(dict(pages=[dict(page=i + 1, width=round(w, 1), height=round(h, 1)) for i, (w, h) in enumerate(sizes)], spots=[{k: v for k, v in f.items() if k not in ('rows', 'beside')} for f in found]), ensure_ascii=False, indent=1))
    P = show(a.pdf, sorted({f['page'] for f in found}), folder, found) if found else []
    G = show(a.pdf, empty[:8], folder, grid=True) if empty else []
    if P: print('Pictures with the places marked:', *P)
    if G: print('No lines or boxes found on page(s)', *empty, '- choose x, y and width from the millimetre grid in:', *G)


def place(a):
    pypdf = need('pypdf'); jobs = json.loads(Path(a.jobs).read_text(encoding='utf8')); known = {}
    known = {f['id']: f for f in find(a.pdf)[0]}; view = sheets(a.pdf)
    reader = pypdf.PdfReader(a.pdf); seed = a.seed if a.seed is not None else random.SystemRandom().randrange(1 << 30)
    if Path(a.output).resolve() == Path(a.pdf).resolve(): sys.exit('Choose another output name; the original is kept as it is.')
    sizes = [(float(p.cropbox.width) / PT, float(p.cropbox.height) / PT)[::-1 if p.rotation % 180 else 1] for p in reader.pages]
    ready, bad = [], []
    for i, j in enumerate(jobs):
        at = j.get('at'); at = at if isinstance(at, list) else [at]; name = '+'.join(at) if at[0] else f'job {i + 1}'
        if at[0] and any(q not in known for q in at): bad.append(f'{name}: no such place; run "spots" again'); continue
        T = []          # the lines to fill, in reading order
        for q in at:
            s = {**known.get(q, {}), **{k: v for k, v in j.items() if k != 'at'}}
            if any(k not in s for k in ('page', 'x', 'y', 'width', 'text')): bad.append(f'{name}: needs "at", or page, x, y and width, and text'); break
            if not 1 <= s['page'] <= len(sizes): bad.append(f'{name}: there is no page {s["page"]}'); break
            if q is None:       # chosen by eye: if it is one of the places found, take that one's exact lines
                for f in known.values():
                    if f['page'] == s['page'] and f['kind'] == 'lines' and f['lines'] == 1 == (s.get('lines') or 1) and abs(f['y'] - s['y']) < 2.5 and min(f['x'] + f['width'], s['x'] + s['width']) - max(f['x'], s['x']) > .6 * max(4, min(f['width'], s['width'])) and s['width'] < 1.6 * f['width']:
                        s = {**f, **{k: v for k, v in j.items() if k not in ('x', 'y', 'width', 'lines', 'pitch')}, 'exact': True}; break
            pitch = s.get('pitch') or (8 if s.get('kind') == 'box' else None); y, n = s['y'], s.get('lines') or 1
            if s.get('kind') == 'box': y += pitch * .85; n = max(1, int((s['height'] - pitch * .85 - 1) / pitch) + 1)
            step = pitch or (s.get('size') or 5.2) * 8 / 6; rows = s.get('rows') if s.get('kind') == 'lines' and (s.get('exact') or not {'x', 'y', 'width', 'lines', 'pitch'} & set(j)) else None
            if not rows:
                rows = []
                for m in range(n):          # a place chosen by eye: use the printed line close by, if there is one
                    want = y + m * step; e = None if s.get('kind') == 'box' else printed(view(s['page']), s['x'], s['width'], want - 2.5, want + 2.5, want)
                    rows.append((s['x'], e[0], e[1], e[2], True) if e else (s['x'], want, 0, 0, False))
            if s.get('skip') and not T: rows = rows[s['skip']:]; n -= s['skip']
            if n < 1: bad.append(f'{name}: no line is left after skipping'); break
            if s.get('kind') not in ('lines', 'box'):       # chosen by eye: do not write through a frame
                wall = blocked(view(s['page']), s['x'] + 12, s['x'] + s['width'], [(*r[:4], True) for r in rows], 5) if s['width'] > 14 else None
                if wall and wall - WALL - s['x'] < s['width']: print(f'{name}: made narrower, {s["width"]:.0f} to {wall - WALL - s["x"]:.0f} mm, to stay clear of something printed there'); s['width'] = wall - WALL - s['x']
            T.append((s, pitch, rows, n))
        if len(T) < len(at): continue
        known_pitch = [t[1] for t in T if t[1]]; size = j.get('size') or min(max(6, SIZE), max(3.4, min(known_pitch, default=7) * min(.95, .987 * SIZE / LEADING))); done = None
        rows_all = sum(t[3] for t in T); short = rows_all == 1 and (T[0][0].get('inline') or T[0][0]['width'] < 90)
        for z, hard in [(size * f, h) for f in ((1,) if j.get('size') else (1, .92, .85, .78, .72)) for h in (1, 2)]:
            rest, parts, on = str(j['text']), [], bool(T[0][0].get('beside')) or len(T) > 1 and T[0][0]['x'] > T[1][0]['x'] + 5     # dots that start further in are the indent
            for m, (s, pitch, rows, n) in enumerate(T):
                if not rest: break
                W, H = sizes[s['page'] - 1]; last = m == len(T) - 1; end = s['x'] + s['width']; gap = blocked(view(s['page']), end - 6, min(W, end + 1.6 * OVER + WALL), rows, z)
                if gap: end = min(end, gap - WALL); gap -= end       # dots that run through a frame are only good up to it
                r, = engine([dict(text=rest, mood=j.get('mood', a.mood), nib=a.nib, seed=seed + 7919 * i + m, width=W, height=APART * 5000, left=s['x'] + 1, right=max(0, W - end + 1), top=0, bottom=0, leading=APART, size=z, **(dict(over=0, squeeze=1e-6) if s.get('inline') or s.get('kind') == 'box' or s['width'] < 90 else past(W - end, gap, hard)), on=on, indent=INDENT if rows_all > 2 and s['width'] > 90 else 0, **({'rows': n} if last else {'room': n}))])
                rest = r['rest']; on = not r['newline']; over = last and r['lines'] > n
                if not over: r['pages'] = [settle(by_line(r['pages'][0], 0, r['lines']), rows, z, pitch or z * 8 / 6, random.Random(seed * 31 + i))]
                if not over and r['lines'] == 1 and j.get('align', LIKE.get('align', 'center') if short else 'left') == 'center': r['pages'] = [centre(r['pages'][0], s['x'], s['width'], random.Random(seed + i))]
                parts.append((s['page'], tint(j.get('color', a.color), r['force']), r))
            if not rest and not over: done = parts; break
        room = sum(t[3] for t in T)
        if not done: bad.append(f'{name}: the text does not fit on {room} line(s), even with {z:.1f} mm letters (about {r["lines"] - T[-1][3]} line(s) too long). Shorten it, or add another place'); continue
        ready += done
        for n, _, r in done:
            mm = over_print(view(n), r['pages'][0], [q for f in known.values() if f['page'] == n for q in ((v[1], v[2], v[3], v[0], f['width']) for v in f.get('rows') or [])] + [(v[1], v[2], v[3], v[0], t[0]['width']) for t in T if t[0]['page'] == n for v in t[2] if v[4]])
            if mm > 2: print(f'WARNING: {name}: about {mm:.0f} mm of the writing runs over something printed on page {n}. Look at the picture; move it, or use a smaller size')
        print(f'{name}: page {done[0][0]}, {sum(r["lines"] for *_, r in done)} of {room} line(s), letters {z:.1f} mm')
    if bad: sys.exit('Nothing was saved.\n' + '\n'.join(bad))
    tell_missing([r for *_, r in ready]); writer = pypdf.PdfWriter(clone_from=reader)
    for n in sorted({p for p, *_ in ready}):
        page = writer.pages[n - 1]
        if page.rotation: page.transfer_rotation_to_content()
        W, H = sizes[n - 1]; tmp = tempfile.NamedTemporaryFile(suffix='.pdf', delete=False); tmp.write(pdf_bytes([(W, H, [], [(c, r['pages'][0]) for p, c, r in ready if p == n])])); tmp.close()
        page.merge_translated_page(pypdf.PdfReader(tmp.name).pages[0], float(page.cropbox.left), float(page.cropbox.bottom)); os.unlink(tmp.name)
    Path(a.output).parent.mkdir(parents=True, exist_ok=True); writer.write(a.output)
    P = show(a.output, sorted({p for p, *_ in ready})[:8], Path(a.pictures or tempfile.mkdtemp(prefix='handwrite-')))
    print('Saved', a.output); print('Look at these before handing it over:', *P)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = p.add_subparsers(dest='do', required=True)
    def common(q): q.add_argument('--mood', choices=MOODS, default=LIKE.get('mood', 'normal')); q.add_argument('--nib', choices=['even', 'ball'], default=LIKE.get('nib', 'even')); q.add_argument('--color', default=INK); q.add_argument('--seed', type=int)
    q = sub.add_parser('write'); q.add_argument('text'); q.add_argument('-o', '--output', required=True); q.add_argument('--size', type=float, default=SIZE); q.add_argument('--leading', type=float); q.add_argument('--left', type=float); q.add_argument('--paper', choices=['lined', 'grid', 'plain', 'none']); common(q); q.set_defaults(run=write)
    q = sub.add_parser('spots'); q.add_argument('pdf'); q.add_argument('--pictures'); q.set_defaults(run=spots)
    q = sub.add_parser('place'); q.add_argument('pdf'); q.add_argument('jobs'); q.add_argument('-o', '--output', required=True); q.add_argument('--pictures'); common(q); q.set_defaults(run=place)
    a = p.parse_args()
    if getattr(a, 'color', INK)[:1] != '#' or len(getattr(a, 'color', INK)) != 7: sys.exit('Give the colour as #rrggbb')
    a.run(a)


if __name__ == '__main__': main()
