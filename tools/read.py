"""Read a filled writing sheet: which letter was written in which box, how the hand spaces its
letters, and how far it stays above the line.

Takes the PDF a note-taking app exports (pen strokes kept as lines or as ink notes), or a scan or
photo of the paper. Pages may be missing, in any order, and boxes may be empty.
"""
import collections, json, math
import numpy as np
import pymupdf
from PIL import Image
from scipy import ndimage as ndi
from scipy.fft import dct
from trace import trace
import settings

UP, LOW = set('ัิีึื็่้๊๋์ํ'), set('ุู')
HANG = set('ญฐฎฏฤๆgjpqyQJ,;()[]/|_')          # these go below the line, or stand anywhere:
FLOAT = set('\'"*^~°-+=<>→±')
BODY = set('กคงฉชซณดตถทธนบพภมยรลวศษสหอฮ')
TH = 430                                        # height of an ordinary Thai letter in engine units
DPI = 600


# ---- where the ink is

def lines_of(page):
    """Pen strokes a tablet app stored as lines: [(points in pt, width in pt)], page upright."""
    out = []; M = page.rotation_matrix
    for a in page.annots() or []:
        if a.type[0] == 15:
            w = (a.border or {}).get('width') or 1
            out += [(np.array([tuple(pymupdf.Point(p) * M) for p in s], float), w) for s in a.vertices or [] if len(s)]
    for g in page.get_drawings():
        c = g.get('color')
        if g['type'] != 's' or not c or template(c): continue
        for part in split(g['items']): out.append((np.array([tuple(pymupdf.Point(p) * M) for p in part], float), g.get('width') or 1))
    return [(p, w) for p, w in out if len(p) > 1 or len(p) == 1]


def template(c):
    """The sheet's own light blue, and the dark blue-grey of its marks."""
    return min(sum(abs(a - b) for a, b in zip(c, t)) for t in ((.72, .86, .93), (.45, .72, .86), (.13, .17, .24))) < .06


def split(items):
    parts, last = [], None
    for it in items:
        if it[0] == 'l': q = [it[1], it[2]]
        elif it[0] == 'c':
            a, b, c, d = (np.array(tuple(p)) for p in it[1:5]); q = [(1 - t) ** 3 * a + 3 * t * (1 - t) ** 2 * b + 3 * t * t * (1 - t) * c + t ** 3 * d for t in np.linspace(0, 1, 9)]
        else: continue
        q = [tuple(p) for p in q]
        if last and math.dist(last, q[0]) < .05: parts[-1] += q[1:]
        else: parts.append(q)
        last = q[-1]
    return parts


def picture(page):
    """The page as a grey picture laid exactly on the sheet, using its four corner marks."""
    pm = page.get_pixmap(dpi=DPI, colorspace='rgb', alpha=False); im = np.frombuffer(pm.samples, np.uint8).reshape(pm.height, pm.width, 3); k = DPI / 72; H, W = im.shape[:2]
    grey = im.astype(float) @ (.3, .59, .11); small = grey[::4, ::4]; paper = np.percentile(small, 70); lab, n = ndi.label(small < .45 * paper); found = []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        h, w = (s.stop - s.start for s in sl)
        if .6 < h / w < 1.6 and .009 * W / 4 < w < .03 * W / 4 and (lab[sl] == i).mean() > .72: found.append(((sl[1].start + sl[1].stop) * 2, (sl[0].start + sl[0].stop) * 2))
    want = [(19, 19), (576, 19), (19, 823), (576, 823)]; got = []
    for x, y in want:
        near = [f for f in found if abs(f[0] / W - x / 595) < .09 and abs(f[1] / H - y / 842) < .09]
        if not near: got = None; break
        got.append(min(near, key=lambda f: math.hypot(f[0] / W - x / 595, f[1] / H - y / 842)))
    if got:
        A = []; b = []
        for (x, y), (u, v) in zip(want, got): x *= k; y *= k; A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]; b += [u, v]
        im = np.asarray(Image.fromarray(im).transform((round(595 * k), round(842 * k)), Image.PERSPECTIVE, tuple(np.linalg.solve(A, b)), Image.BILINEAR, fillcolor=(255, 255, 255)))
        grey = im.astype(float) @ (.3, .59, .11)
    ground = ndi.zoom(ndi.percentile_filter(grey[::24, ::24], 80, 9), [a / b for a, b in zip(grey.shape, grey[::24, ::24].shape)], order=1)
    return grey / np.maximum(ground, 1), bool(got)


def number(page, order, pic=None):
    """Which page of the sheet this is: from its small print, else the dots at the foot, else the order."""
    for w in page.get_text('words'):
        if w[4].startswith('laimue-'): return int(w[4][7:9])
    if pic is not None:
        k = DPI / 72; r = 1.6 * k; n = 0
        for i in range(5): x, y = (297.5 + (i - 2) * 13) * k, 823 * k; n = 2 * n + (pic[int(y - r):int(y + r), int(x - r):int(x + r)].mean() < .55)
        if 0 < n <= 20 + settings.N: return n
    return order - settings.N if order > settings.N else order + 20


# ---- letters

def smooth(p, n=96):
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; keep = np.r_[True, np.diff(s) > 1e-9]; p, s = p[keep], s[keep]
    if len(p) < 2: return np.repeat(p[:1], n, 0) + np.c_[np.linspace(0, .4, n), np.zeros(n)]
    t = (np.arange(n) + .5) / n * s[-1]; return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]


def dot(p):
    """A touch of the pen: a round blot that can be seen, not a hair."""
    a = np.linspace(0, 2 * np.pi, 24); return p.mean(0) + np.c_[np.cos(a), np.sin(a)] * 17


def series(p, tol=3.5, most=44):
    """Cosine series of a stroke, as short as it can be and stay within tol units."""
    q = smooth(p); c = dct(q, axis=0) / len(q); c[0] /= 2; t = (np.arange(len(q)) + .5) / len(q)
    for k in range(3, most + 1):
        if np.hypot(*(np.cos(np.pi * np.outer(t, np.arange(k))) @ c[:k] - q).T).max() < tol: break
    return np.round(c[:k], 1).T.tolist()


def draw(co, n=60): return np.cos(np.pi * np.outer(np.linspace(0, 1, n), np.arange(len(co[0])))) @ np.array(co).T


def read(pdfs, sheet):
    J = json.load(open(sheet)); by = collections.defaultdict(list); rows = []; note = []
    for b in J['boxes']: by[b['p']].append(b)
    ticks = collections.defaultdict(list); ticked = {}
    for i, t in enumerate(J['ticks']): ticks[t['p']].append((i, t))
    got, widths, seen = [], [], set()
    for f in pdfs:
        doc = pymupdf.open(f)
        for i, page in enumerate(doc, 1):
            ink = lines_of(page); pic = None; n = number(page, i)
            tick = ticks.get(n, []); box = by.get(n, []); fx, fy = 595 / page.rect.width, 842 / page.rect.height
            if len(ink) < 4 and (page.get_images() or not page.get_text('words')) or len(ink) == 0 and n <= 20:
                pic, ok = picture(page); n = number(page, i, pic); tick = ticks.get(n, []); box = by.get(n, []); k = DPI / 72
                for q, t in tick:
                    x0, y0, x1, y1 = (int(round(v * k)) for v in t['r']); m = int(1.7 * k); ticked[q] = 220 * float((pic[y0 + m:y1 - m, x0 + m:x1 - m] < .5).mean())      # as if it were mm of pen line
                if not ok: note.append(f'page {i}: corner marks not found, read as it lies')
                fx = fy = 1; ink = []; text = [l for l in J['lines'] if l['p'] == n]
                for b in box:
                    x0, y0, x1, y1 = (int(v * k) for v in b['r']); m = int(1.6 * k)
                    ink += [(p / k + (x0 / k + m / k, y0 / k + m / k), w / k) for p, w in trace(pic[y0 + m:y1 - m, x0 + m:x1 - m] < .5)]
                for l in text:
                    for g in l['base']:
                        y0, y1 = int((g - 17) * k), int((g + 9) * k); ink += [(p / k + (34, y0 / k), w / k) for p, w in trace(pic[y0:y1, int(34 * k):int(561 * k)] < .5)]
            if n in seen: note.append(f'page {i}: sheet page {n} came twice, both used')
            seen.add(n); ink = [(p * (fx, fy), w) for p, w in ink]; mine = collections.defaultdict(list)
            if pic is None:
                for p, w in ink:        # a tick may stick out of its box: it belongs where most of it is
                    step = np.hypot(*np.diff(p, axis=0).T); mids = (p[1:] + p[:-1]) / 2; best = max(((float(step[((mids > np.array(t['r'][:2]) - 1.5) & (mids < np.array(t['r'][2:]) + 1.5)).all(1)].sum()), q) for q, t in tick), default=(0, 0))
                    if best[0] > 2: ticked[best[1]] = ticked.get(best[1], 0) + best[0]
            for p, w in ink:
                c = (p.min(0) + p.max(0)) / 2
                for j, b in enumerate(box):
                    if b['r'][0] <= c[0] <= b['r'][2] and b['r'][1] - 5 <= c[1] <= b['r'][3] + 3: mine[j].append(p); widths.append(w); break
            got += [(n, box[j], S) for j, S in mine.items()]
            for l in J['lines']:
                if l['p'] == n:
                    for g in l['base']:
                        R = [(p, w) for p, w in ink if g - 21 < p[:, 1].mean() < g + 7]
                        if len(R) > 3: rows.append((l['t'], g, [p for p, _ in R])); widths += [w for _, w in R]
    like = wishes(J['ticks'], ticked, note)
    if not got: raise SystemExit('No handwriting found in the boxes. Was the filled sheet exported with its pen strokes?')
    letters, m = learn(got, rows, float(np.median(widths))); return dict(letters=letters, measure=m, like=like), sorted(seen), note


def wishes(ticks, ticked, note):
    """The settings pages: a tick is a short line in a box, a box filled in solid is a tick taken back."""
    on = [ticks[i] for i, ink in sorted(ticked.items()) if 4.5 < ink < 75]; out = {}; ask = {q[0]: q for _, S in settings.PAGES for _, Q in S for q in Q}
    for key, q in ask.items():
        i = [t['v'] for t in on if t['key'] == key]
        if q[4] is None: out.update({key: [q[3][k][1] for k in i]} if i else {})
        elif len(i) == 1: out[key] = q[3][i[0]][1]
        elif i: note.append(f'"{q[1]}" has {len(i)} ticks, so the usual choice is used')
    for key in ('bigger', 'smaller', 'leave_out'):
        c = ''.join(t['v'] for t in on if t['key'] == key)
        if c: out[key] = c
    return out


def learn(got, rows, pen):
    tall = lambda S: max(s[:, 1].max() for s in S) - min(s[:, 1].min() for s in S); foot = lambda S: max(s[:, 1].max() for s in S)
    body = [tall(S) for _, b, S in got if b['c'] in BODY] or [tall(S) / 1.42 for _, b, S in got if b['c'] in set('ABDEHKLMNPRTUXZ')] or [tall(S) for _, b, S in got if b['c'] in set('acemnorsuvwxz')]
    if not body: raise SystemExit('Please write at least some of the plain letters on page 1 or 3 first.')
    z = TH / float(np.median(body)); sits = {}
    for n in {g[0] for g in got}:       # how far above or below its line this page was written
        F = [foot(S) - b['base'] for m, b, S in got if m == n and (len(b['c']) > 1 or b['c'] not in HANG | FLOAT | UP | LOW)]; sits[n] = float(np.median(F)) if F else 0
    raw, place = collections.defaultdict(list), collections.defaultdict(list)
    for n, b, S in got:
        c = b['c']; base = b['base'] + sits[n]
        if c in UP | LOW:       # a mark, written over the printed grey letter
            cx = (b['r'][0] + b['r'][2]) / 2; kx0, kx1, top = cx - 4.6, cx + 4.6, b['base'] - 9.3
            if len(S) > 1: S = [s for s in S if not (kx0 - 3 < s[:, 0].mean() < kx1 + 3 and s[:, 1].max() > b['base'] - 3 and s[:, 1].min() < top + 4)] or S      # wrote the letter too
            A = np.concatenate(S); x0, y1 = A[:, 0].min(), A[:, 1].max()
            place[c].append((((x0 + A[:, 0].max()) / 2 - kx0) / (kx1 - kx0), ((A[:, 1].min() - b['base']) if c in LOW else (top - y1)) * z)); raw[c].append([np.c_[s[:, 0] - x0, y1 - s[:, 1]] * z for s in S]); continue
        x0 = min(s[:, 0].min() for s in S); raw[c].append([np.c_[s[:, 0] - x0, base - s[:, 1]] * z for s in S])
    real, odd = {}, []
    for c, I in raw.items():
        H = np.array([np.ptp(np.concatenate(S)[:, 1]) for S in I]); Wd = np.array([np.ptp(np.concatenate(S)[:, 0]) for S in I]); F = np.array([min(s[:, 1].min() for s in S) for S in I]); keep = np.ones(len(I), bool)
        if len(I) > 2: size = np.maximum(H, Wd); keep = (size > .5 * np.median(size)) & (size < 1.9 * np.median(size))      # slips
        odd += [c] * int((~keep).sum()); mid = float(np.median(F[keep])); out = []
        for S, f, k in zip(I, F, keep):
            if not k: continue
            if len(c) == 1 and c not in UP | LOW: S = [s + (0, mid * (c in HANG | FLOAT) + np.clip(f - mid, -22, 22) - f) for s in S]      # set on the line, give or take
            S = [dot(s) if np.ptp(s, axis=0).max() < 42 else s for s in S]
            if c in '.:': S = [s - (0, min(q[:, 1].min() for q in S)) for s in S]        # 2.5 must never read as 25
            out.append([series(s, *((3.5, 44) if len(c) == 1 else (5, 60))) for s in S])
        real[c] = out
    if 'เ' in real and 'แ' not in real: real['แ'] = [[*a, *([[ [s[0][0] + 150, *s[0][1:]], s[1]] for s in b])] for a, b in zip(real['เ'], real['เ'][1:] + real['เ'][:1])]
    if '\\' not in real: real['\\'] = [[[[95, 95], [330, -330]]]]        # needed for the codes at the start of a line
    # Does this hand run letters together? Pen lifts saved in whole words, per join.
    one = {c: float(np.median([len(S) for S in I])) for c, I in real.items() if len(c) == 1}; saved = joins = 0
    for c, I in raw.items():
        if len(c) > 1 and all(k in one for k in c): saved += sum(max(0, sum(one[k] for k in c) - len(S)) for S in I); joins += (len(c) - 1) * len(I)
    tie = round(min(1., 1.4 * saved / joins), 2) if joins > 9 else 0.
    m = dict(tie=tie if tie > .08 else 0., z=z, pen=pen * z / TH, body_mm=TH / z * 25.4 / 72, odd=odd, place={c: np.round(np.median(P, 0), 2).tolist() for c, P in place.items()}); m.update(spacing(rows, z)); return real, m


def spacing(rows, z):
    """Gaps, slant of the lines and height above them, from the copied sentences."""
    gaps = {'th': [], 'en': []}; words = {'th': [], 'en': []}; lift, wob = [], []
    for t, g, S in rows:
        S = sorted(S, key=lambda s: s[:, 0].min()); C = []
        for s in S:
            a, b, y = s[:, 0].min(), s[:, 0].max(), s[:, 1].max()
            if C and a < C[-1][1] - .4: C[-1] = [C[-1][0], max(b, C[-1][1]), max(y, C[-1][2])]
            else: C.append([a, b, y])
        if len(C) < 4: continue
        k = 'th' if sum('ก' <= c <= '๛' for c in t) > .4 * len(t) or not t else 'en'; G = np.array([b[0] - a[1] for a, b in zip(C, C[1:])]) * z; cut = max(1.6 * float(np.median(G)), 230)
        if t: gaps[k] += G[G < cut].tolist(); words[k] += G[G >= cut].tolist()
        y = np.array([c[2] for c in C]); x = np.array([(c[0] + c[1]) / 2 for c in C]); y = y[abs(y - np.median(y)) < 5]; lift.append((g - float(np.median(y))) * z); wob.append(float(np.std(y)) * z)
    q = lambda v, d: np.round(np.quantile(v, [.1, .3, .5, .7, .9])).tolist() if len(v) > 4 else d
    out = dict(gap=float(np.median(gaps['th'])) if len(gaps['th']) > 9 else 150., gapsd=float(np.std(gaps['th'])) if len(gaps['th']) > 9 else 80., words=q(words['th'], [480, 540, 600, 700, 860]),
               en_gap=float(np.median(gaps['en'])) if len(gaps['en']) > 9 else 105., en_sd=float(np.std(gaps['en'])) if len(gaps['en']) > 9 else 60., en_words=q(words['en'], [380, 450, 500, 560, 660]), rows=len(lift))
    if len(lift) > 2: out['lift'] = float(np.clip(np.median(lift) / 1000, .06, .24)); out['base'] = float(np.clip(np.median(wob) / 596, .02, .12))
    return out


# ---- the two files the engine reads

def proportion(letters, small, cap=None):
    """Small letters `small` times as high as the capitals (0: as written). Letters with a tall stem
    (b d f h j k l t) may be as high as a capital; g p q y keep their tails."""
    top = lambda I, c: float(np.median([max(draw(s)[:, 1].max() for s in ([max(S, key=lambda s: np.ptp(draw(s)[:, 1]))] if c == 'i' else S)) for S in I]))
    big = [top(letters[c], c) for c in 'ABDEHKLMNPRTUXZ' if c in letters]; cap = cap or (float(np.median(big)) if big else 0); out = dict(letters)
    if not small or not cap: return out
    for c in 'acemnorsuvwxzgpqyibdfhkltj':
        if c not in letters: continue
        t = top(letters[c], c); k = cap / t if c in 'bdfhkltj' and t > cap else 1 if c in 'bdfhkltj' or t <= 0 else small * cap / t
        out[c] = [[[[round(v * k, 1) for v in ax] for ax in s] for s in S] for S in letters[c]]
    return out


def assets(letters, m, like):
    letters = proportion(letters, like['small'])
    # the writer's wishes that change the letters themselves
    kind = lambda c: like['caps'] if c.isascii() and c.isalpha() else like['digits'] if c in '0123456789' else 1
    def fit(c):
        k = kind(c) * (settings.BIG if c in like['bigger'] else 1) * (settings.SMALL if c in like['smaller'] else 1)
        return letters[c] if k == 1 else [[[[round(v * k, 1) for v in ax] for ax in s] for s in I] for I in letters[c]]
    letters = {c: fit(c) if len(c) == 1 else I for c, I in letters.items() if len(c) > 1 or c not in like['leave_out']}
    if like['marks'] != 1: m['place'] = {c: [x, round(h * like['marks'], 1)] for c, (x, h) in m['place'].items()}
    m['pen'] *= like['pen']; m['lift'] = m.get('lift', .14) * like['lift']
    pen = float(np.clip(m['pen'], .06, .26)); width = round(pen * TH / .65, 1); G = {' ': dict(a=430, s=[])}
    for c, I in letters.items():
        if len(c) > 1: continue
        S = [dict(x=[round(v / .78, 1) for v in s[0]], y=[round(v / .78, 1) for v in s[1]], w=[width], n=max(12, round(float(np.hypot(*np.diff(draw(s), axis=0).T).sum() / .78)))) for s in I[0]]
        x1 = max(draw(s)[:, 0].max() for s in I[0]); G[c] = dict(a=0 if c in UP | LOW else round((x1 + 110) / .78), s=S)
        if c in UP | LOW:       # a mark hangs to the left of its origin
            for s in S: s['x'][0] = round(s['x'][0] - x1 / .78 - 60, 1)
    if 'ํ' in G and 'า' in G: G['ำ'] = dict(a=G['า']['a'], s=[*({**s} for s in G['ํ']['s']), *G['า']['s']])
    L = dict(chars={}, lat=1, real=letters, place=m['place'], size={},
             spread=dict(warp=.03, slope=.02, slant=.05, sx=.05, sy=.04, size=.06, base=round(m.get('base', .05), 3), gap=round(min(.2, m['gapsd'] / 596 / 2), 3)),
             normal=dict(body=TH, gapsd=round(m['gapsd'] / TH, 3), pen=round(pen, 3), gap=round(m['gap'] / TH, 3), word=round(float(np.median(m['words'])) / TH, 3), words=[round(w / TH, 3) for w in m['words']]),
             latin=dict(gap=round(m['en_gap']), sd=round(m['en_sd']), words=m['en_words']))
    L['habits'] = dict(tie=m['tie'] if like['tie'] is None else like['tie'], across=like['across']); L['lift'] = round(m['lift'], 3)
    ways = ('vary', 'unity', 'stretch', 'lean', 'join', 'twins', 'spacing', 'wordgap', 'terms', 'links', 'units')
    L['settings'] = {k: like[k] for k in ways}; L['like'] = {**L['settings'], **{k: like[k] for k in ('color', 'nib', 'paper', 'leading', 'size', 'indent', 'over', 'squeeze', 'align', 'format')}, 'vibe': like['mood'], 'mood': like['mood']}
    return dict(upm=1000, glyphs=G), L


def check(letters, path):
    """A picture of everything that was read, to look over by eye."""
    from PIL import ImageDraw
    K = sorted(letters, key=lambda c: (len(c) > 1, c)); n = 24; cell = 62; cols = 3; per = 7
    rows = -(-len(K) // cols); W = Image.new('RGB', (cols * (per + 1) * cell, max(1, rows) * cell), 'white'); d = ImageDraw.Draw(W)
    for i, c in enumerate(K):
        x, y = i // rows * (per + 1) * cell, i % rows * cell; d.line((x, y + cell - 1, x + (per + 1) * cell, y + cell - 1), fill=(228, 232, 238))
        for j, I in enumerate(letters[c][:per + 1]):
            P = [draw(s) for s in I]; A = np.concatenate(P); a, b = A.min(0), A.max(0); k = min(44 / max(b[0] - a[0], b[1] - a[1], 260), .085)
            for p in P: d.line([(x + j * cell + 8 + (u - a[0]) * k, y + cell / 2 - (v - (a[1] + b[1]) / 2) * k) for u, v in p], fill=(20, 26, 70), width=2)
    W.save(path)
