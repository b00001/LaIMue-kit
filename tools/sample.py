"""An invented filled sheet, for trying the kit without writing: the skeleton of a printed font,
wobbled a little. python3 tools/sample.py 10 out.pdf [--scan] [--empty 0.1] [--font file]
[--tick mood=2 --tick bigger=a]   the choice by its number from 0, or the letter"""
import argparse, io, json
from pathlib import Path
import numpy as np
import pymupdf
import settings
from PIL import Image, ImageDraw, ImageFont
from trace import trace

a = argparse.ArgumentParser(); a.add_argument('pages', type=int, choices=(5, 10, 20)); a.add_argument('out'); a.add_argument('--scan', action='store_true'); a.add_argument('--empty', type=float, default=.1); a.add_argument('--tick', action='append', default=[]); a.add_argument('--font', default='/usr/share/fonts/opentype/tlwg/Loma.otf'); a = a.parse_args()
T = Path(__file__).resolve().parent.parent / 'template'; J = json.load(open(T / 'sheet.json')); R = np.random.default_rng(7); Z = 12; memo = {}; UP = set('ัิีึื็่้๊๋์ํุู'); pens = {}
F = ImageFont.truetype(a.font, 17 * Z)


def mask(t):
    im = Image.new('L', (int(F.getlength(t) + 60 * Z), 50 * Z)); ImageDraw.Draw(im).text((20 * Z, 32 * Z), t, font=F, fill=255, anchor='ls'); return np.array(im) > 128


def strokes(t):
    if t not in memo:
        m = mask('ก' + t if t in UP else t)
        if t in UP: k = mask('ก'); m[:, :k.shape[1]] &= ~k[:, :m.shape[1]]
        memo[t] = [p / Z - (20, 32) for p, _ in trace(m)]
    return memo[t]


def write(page, t, x, y, k=1.):
    r = lambda s: R.normal(0, s); sl, sx, sy, dy, ph = r(.05) + .1, 1 + r(.05), 1 + r(.05), r(.5), R.uniform(0, 6, 2)
    for p in strokes(t):
        X = p[:, 0] * sx * k; Y = p[:, 1] * sy * k; q = np.c_[x + X - sl * Y + .35 * np.sin(Y / 5 + ph[0]), y + Y + dy + .35 * np.sin(X / 5 + ph[1])]; q = q[::4] if len(q) > 12 else q
        s = pens.setdefault(page.number, page.new_shape()); s.draw_polyline([tuple(v) for v in q]) if len(q) > 1 else s.draw_line(tuple(q[0]), tuple(q[0] + .3)); s.finish(color=(0, .01, .28), width=.95, lineCap=1, lineJoin=1, closePath=False)


d = pymupdf.open(T / f'sheet-{a.pages}.pdf')
for b in J['boxes']:
    if b['p'] > a.pages or R.random() < a.empty: continue
    x0, _, x1, _ = b['r']; P = np.concatenate(strokes(b['c'])) if strokes(b['c']) else None
    if P is None: continue
    if b['c'] in UP: write(d[b['p'] + settings.N - 1], b['c'], (x0 + x1) / 2 - 4.7, b['base'] - .3); continue
    w = np.ptp(P[:, 0]); k = min(1, (x1 - x0 - 5) / max(w, 1)); write(d[b['p'] + settings.N - 1], b['c'], (x0 + x1) / 2 - (P[:, 0].min() + w / 2) * k, b['base'] - .5, k)
for l in J['lines']:
    if l['p'] > a.pages or not l['t']: continue
    x = 36; y = l['base'][0] - 1.6 + R.normal(0, .4)
    for w in l['t'].split():
        write(d[l['p'] + settings.N - 1], w, x, y); x += float(F.getlength(w)) / Z + 7.5
for t in a.tick:        # "key=choice", or "key=-choice" for one ticked and then blotted out
    k, v = t.split('='); blot = v[0] == '-' and len(v) > 1; v = v.lstrip('-') if blot else v
    q = next(q for q in J['ticks'] if q['key'] == k and str(q['v']) == v); x, y, x1, y1 = q['r']; w = x1 - x; page = d[q['p'] - 21]; s = pens.setdefault(page.number, page.new_shape()); j = lambda: float(R.normal(0, .6))
    line = [(x + 1 + j() + w * u, y + (1 if i % 2 else w - 1) + j()) for i, u in enumerate(np.linspace(0, .85, 14))] if blot else [(x + .15 * w + j(), y + .5 * w + j()), (x + .42 * w + j(), y + .88 * w), (x + 1.15 * w + j(), y - .2 * w + j())]
    s.draw_polyline(line); s.finish(color=(0, .01, .28), width=.95, lineCap=1, lineJoin=1, closePath=False)
for s in pens.values(): s.commit()
if a.scan:
    s = pymupdf.open()
    for p in d:
        m = p.get_pixmap(dpi=300, alpha=False); im = Image.frombytes('RGB', (m.width, m.height), m.samples).rotate(float(R.normal(0, .8)), resample=3, fillcolor=(247, 245, 240), translate=(float(R.normal(0, 9)), float(R.normal(0, 9)))); v = np.asarray(im).astype(float) * (.93 + .07 * np.linspace(0, 1, im.width))[None, :, None] + R.normal(0, 6, (im.height, im.width, 1))
        q = s.new_page(width=595, height=842); f = io.BytesIO(); Image.fromarray(v.clip(0, 255).astype('uint8')).save(f, 'JPEG', quality=88); q.insert_image(q.rect, stream=f.getvalue())
    d = s
d.save(a.out, deflate=True); print(a.out, len(d), 'pages')
