"""Build an installable font from tools/glyphs.js output.

Each character has several versions; the calt feature steps through them while typing.
Groups written without lifting the pen replace the letters about half of the time.
Usage: python font.py glyphs.json out.ttf "Font Name"
"""
import itertools, json, math, re, sys
from concurrent.futures import ProcessPoolExecutor
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from shapely.geometry import MultiPoint, Point
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

K = 1.25            # Thai letters fill the line like an ordinary Thai font
BELOW, VOWEL, TONE = 'ฺุู', 'ัิีึื็ํ', '่้๊๋์๎'


def outline(strokes, dx=0, dy=0):
    parts = []
    for s in strokes:
        s = s[:-1:2] + s[-1:] if len(s) > 24 else s
        d = [Point(x * K + dx, y * K + dy).buffer(w * K / 2, 6) for x, y, w in s]
        parts += [MultiPoint([*a.exterior.coords, *b.exterior.coords]).convex_hull for a, b in zip(d, d[1:])] or d
    g = unary_union(parts).simplify(1.6)
    return [p for p in (g.geoms if hasattr(g, 'geoms') else [g]) if p.area > 60]


def versions(V): return [(outline(v['s']), outline(v['t']['s']) if 't' in v else None) for v in V]


def curve(pen, c):
    """Smooth closed contour: gentle corners become quadratic control points, sharp ones stay."""
    out, n = [], len(c)     # (point, on the curve?)
    turn = lambda a, b, d: abs(math.remainder(math.atan2(d[1] - b[1], d[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]), 2 * math.pi))
    for i in range(n):
        a, b, d = c[i - 1], c[i], c[(i + 1) % n]; sharp = turn(a, b, d) > .7; L = math.dist(b, d)
        out.append((b, sharp))
        if L > 26:          # keep long straight edges straight
            for t in (12 / L, 1 - 12 / L): out.append(((round(b[0] + t * (d[0] - b[0])), round(b[1] + t * (d[1] - b[1]))), True))
    k = next((i for i, q in enumerate(out) if q[1]), None)
    if k is None: pen.qCurveTo(*[q for q, _ in out], None); pen.closePath(); return
    out = out[k:] + out[:k]; pen.moveTo(out[0][0]); off = []
    for q, on in out[1:] + out[:1]:
        if not on: off.append(q)
        elif off: pen.qCurveTo(*off, q); off = []
        elif q != out[0][0]: pen.lineTo(q)
    pen.closePath()


def draw(polys):
    pen = TTGlyphPen(None)
    for p in polys:
        p = orient(p, -1)
        for ring in (p.exterior, *p.interiors):
            c = [(round(x), round(y)) for x, y in ring.coords[:-1]]
            c = [q for i, q in enumerate(c) if q != c[i - 1]]
            if len(c) < 3: continue
            curve(pen, c)
    return pen.glyph()


def prune(t):
    """A sheet need not be full, so some rules come out empty: drop them and whatever leans on them."""
    gone = set()
    while True:
        old = t
        for n in re.findall(r'^(@\w+) = \[\s*\];$', t, re.M): gone.add(n)
        t = re.sub(r'^@\w+ = \[\s*\];\n', '', t, flags=re.M)
        bad = r'\[\s*\]' + ''.join(rf"|{re.escape(n)}(?!\w)" if n[0] == '@' else rf"|lookup {n}(?!\w)" for n in sorted(gone))
        t = '\n'.join(q for q in t.split('\n') if not (re.match(r'\s*(sub|ignore sub|pos) ', q) and re.search(bad, q)))
        t = re.sub(r'^lookup (\w+) \{ sub [^;{}]*\[\s*\][^;{}]*; \} \1;\n', lambda m: gone.add(m[1]) or '', t, flags=re.M)
        t = re.sub(r'^lookup (\w+) \{\s*(?:lookupflag [^;]*;)?\s*\} \1;\n', lambda m: gone.add(m[1]) or '', t, flags=re.M)
        t = re.sub(r'^feature calt \{.*$', lambda m: re.sub(r'lookup (\w+); ', lambda q: '' if q[1] in gone else q[0], m[0]), t, flags=re.M)
        t = re.sub(r'^feature (\w+) \{\s*\} \1;\n', '', t, flags=re.M)
        if t == old: return t


def main(src, out, NAME):
    D = json.load(open(src)); N = D['n']; LINES = min(20, N - 1)      # ways to write the same line
    glyphs, adv, cmap, order, sets, marks, joins = {'.notdef': TTGlyphPen(None).glyph(), 'space': TTGlyphPen(None).glyph()}, {'.notdef': 500, 'space': 480}, {32: 'space', 160: 'space'}, ['.notdef', 'space'], {}, {}, {}
    anchor, twins, form = {}, {}, {}
    def add(n, polys, a): glyphs[n] = draw(polys); adv[n] = a; order.append(n)
    with ProcessPoolExecutor(4) as ex: base = dict(zip(D['base'], ex.map(versions, D['base'].values(), chunksize=4)))
    for k in range(1, LINES): add(f'space.s{k}', [], 90 if k == 1 else 12)
    for k in range(LINES): add(f'code.{k}', [], 0)
    for k, w in enumerate(D['latinWords']): add(f'space.l{k}', [], round(w * K))
    for k, w in enumerate(D['words']): add(f'space.w{k}', [], round(w * K))
    adv['space'] = round(D['words'][2] * K)
    for c, V in D['base'].items():
        u = f'uni{ord(c):04X}'; cmap[ord(c)] = u; sets[c] = []
        for i, v in enumerate(V):
            n = u if i == 0 else f'{u}.v{i}'; P = base[c][i][0]; add(n, P, round(v['a'] * K)); sets[c].append(n)
            todo = [(n, P)]
            if 't' in v: add(n + '.tw' if i else u + '.v0.tw', base[c][i][1], round(v['t']['a'] * K)); twins.setdefault(c, []).append(order[-1]); todo.append((order[-1], base[c][i][1]))
            if c in 'วนศส':
                q = [(x, y) for s in v['s'] for x, y, _ in s]; my = sum(y for _, y in q) / len(q); mx = sum(x for x, _ in q) / len(q)
                form[n] = (min(y for _, y in q), max(y for _, y in q), 300 * sum((x - mx) * (y - my) for x, y in q) / sum((y - my) ** 2 for _, y in q))
            for n, P in todo if 'ก' <= c <= 'ฮ' else ():
                U = unary_union(P); x0, y0, x1, y1 = U.bounds; w = x1 - x0; tall = c in 'ปฝฟ'
                at = x0 + w * (.38 if tall else .68)
                band = U.intersection(MultiPoint([(at - 90, -900), (at + 90, 2000)]).envelope); top = band.bounds[3] if not band.is_empty else y1
                anchor[n] = (round(at), round(max(top, y1 * .72) if tall else max(top, y1 * .9)), round(x0 + w * .62), round(min(0, y0)))
    for c, V in D['mark'].items():
        u = f'uni{ord(c):04X}'; cmap[ord(c)] = u; marks[c] = []
        for i, v in enumerate(V):
            n = u if i == 0 else f'{u}.v{i}'
            b = unary_union(outline(v['s'])).bounds; dx = -b[0] - (b[2] - b[0]) / 2 - 170; dy = (-55 - b[3]) if c in BELOW else 560 - b[1]
            P = outline(v['s'], dx, dy); add(n, P, 0); b = unary_union(P).bounds
            at, far = D['place'].get(c, (.68, 80)); ax = (b[0] + b[2]) / 2 - (min(at, .95) - .68) * 330 * K; far = .55 * far * K - 45     # where the mark sits on its letter
            marks[c].append((n, round(ax), round(b[1] - (0 if c in BELOW else far)), round(b[3] + (far if c in BELOW else 0))))
    for c, V in D['join'].items():
        joins[c] = []
        for i, v in enumerate(V):
            n = 'join_' + '_'.join(f'{ord(x):04X}' for x in c) + (f'.v{i}' if i else ''); add(n, outline(v['s']), round(v['a'] * K)); joins[c].append(n)

    pairs = {}
    with ProcessPoolExecutor(4) as ex: drawn = dict(zip(D['pair'], ex.map(versions, D['pair'].values(), chunksize=4)))
    for c, V in D['pair'].items():
        if not (c[0] in sets and c[1] in sets) or c[1] in 'ปฝฟ': continue      # marks over a tall letter would hit the joined one
        for i, v in enumerate(V):
            n = f'pair_{ord(c[0]):04X}_{ord(c[1]):04X}' + (f'.v{i}' if i else ''); P = drawn[c][i][0]; add(n, P, round(v['a'] * K)); pairs.setdefault(c, []).append(n)
            if 'ก' <= c[1] <= 'ฮ':      # vowel marks belong to the second letter
                U = unary_union(P); x0, y0, x1, y1 = U.bounds; w = v['w'] * K; at = x1 - w * (.62 if c[1] in 'ปฝฟ' else .32)
                band = U.intersection(MultiPoint([(at - 90, -900), (at + 90, 2000)]).envelope); top = band.bounds[3] if not band.is_empty else y1
                anchor[n] = (round(at), round(top), round(x1 - w * .38), round(min(0, y0)))

    every = {**sets, **{c: [m[0] for m in M] for c, M in marks.items()}}
    full = [c for c in every if len(every[c]) == N]
    cl = lambda v, cs: '[' + ' '.join(every[c][v] for c in cs) + ']'
    f = ['languagesystem DFLT dflt;', 'languagesystem thai dflt;', 'languagesystem latn dflt;']
    f += [f'@V{v} = {cl(v, [c for c in full if c not in marks])};' for v in range(N)]
    group = [[c for i, c in enumerate(c for c in full if c not in marks) if i % 3 == g] for g in range(3)]
    f += [f'lookup T{g}{v} {{ sub {cl(0, group[g])} by {cl(v, group[g])}; }} T{g}{v};' for g in range(3) for v in range(1, N)]
    # Next version = version of the letter before + a step (1-3) set by this letter, skipping
    # vowel marks. 23 is prime and steps are small, so no short word lands on itself again.
    # An app shapes every line alone, so equal lines would come out equal. Something at the
    # start of the line picks one of 20 ways: 1-19 spaces (made narrow), or a code such as
    # "\\7 " which turns into nothing visible.
    f += [f'lookup S{k} {{ sub space by space.s{k}; }} S{k};' for k in range(1, LINES)]
    f.append('@SEED = [' + ' '.join([f'space.s{k}' for k in range(1, LINES)] + [f'code.{k}' for k in range(LINES)]) + '];')
    anyg = '[' + ' '.join(n for n in order if n != '.notdef' and not n.startswith(('space.', 'join_', 'pair_', 'code.'))) + ']'
    f.append('lookup codes {')
    # Thai and English parts of a line are shaped apart, so an English word after Thai needs its
    # own code, made of Latin letters to stay in its part: "zz7 hello".
    for k in range(LINES, 0, -1):
        for head in ('uni005C', 'uni007A uni007A') if set('0123456789') <= set(every) else (): f.append(head.split()[0] in glyphs and f'  sub {head} ' + ' '.join(f'uni{ord(x):04X}' for x in str(k)) + f' space by code.{k - 1};')
    f = [q for q in f if q]; heads = '[' + ' '.join(g for g in ('uni005C', 'uni007A') if g in glyphs) + ']'
    f += ['} codes;', 'lookup code {', f"  sub {anyg} {heads}' ;".replace('sub', 'ignore sub', 1).replace(' ;', ';'), f"  sub {heads}' lookup codes;", '} code;']
    f.append('lookup lead {')
    f += [f"  sub space.s{k} space' lookup S{k + 1};" for k in range(1, LINES - 1)] + [f"  ignore sub space.s{LINES - 1} space';", f"  ignore sub [{anyg[1:-1]} @SEED] space';", "  sub space' lookup S1;", '} lead;']
    bases = [[c for c in g if c not in marks] for g in group]
    f.append('lookup cycle { lookupflag IgnoreMarks;')
    def rule(ctx, g, t, after=''): f.append(f"  {'sub' if t else 'ignore sub'} {ctx} {cl(0, bases[g])}'{f' lookup T{g}{t}' if t else ''}{after};")
    for p in range(N):
        for g in range(3): rule(f'@V{p}', g, (p + g + 1) % N)
    for p in range(N):
        for g in range(3): rule(f'@V{p} space', g, (p + g + 5) % N)
    for k in range(LINES - 1, -1, -1):      # first letters of a line: which three they are, plus the number of the way
        # (the plain line comes last: its rules ask for nothing before the letter)
        ctx = '' if k == 0 else f'[space.s{k} code.{k}]'
        for g in range(3):
            for h in range(3):
                for q in range(3): rule(ctx, g, (g + 3 * h + 5 * q + 1 + k) % N, f' {cl(0, bases[h])} {cl(0, bases[q])}')
        for g in range(3):
            for h in range(3): rule(ctx, g, (g + 3 * h + 1 + k) % N, ' ' + cl(0, bases[h]))
        for g in range(3): rule(ctx, g, (g + 1 + k) % N)
    f.append('} cycle;')
    # doubles: the second of two equal letters repeats the version of the first
    tw = [c for c in full if c in twins]
    for v in range(N): f += [f'lookup W{v} {{'] + [f"  sub [{' '.join(every[c])}] by {twins[c][v]};" for c in tw] + [f'}} W{v};']
    f += ['lookup double {'] + [f"  sub {every[c][v]} [{' '.join(every[c])}]' lookup W{v};" for c in tw for v in range(N)] + ['} double;']
    # look-alike neighbours: take the version whose level, height and slant fit best
    f_kin, used = [], {}
    alike = [q for q in ('วน', 'นว', 'ศส', 'สศ') if q[0] in every and q[1] in every]
    for a, b in alike:
        for n in every[a]:
            m = min(every[b], key=lambda q: sum((x - y) ** 2 for x, y in zip(form[n], form[q])))
            used.setdefault(m, b); f_kin.append(f"  sub {n} [{' '.join(every[b])}]' lookup Q_{m.replace('.', '_')};")
    for m, b in used.items(): f.append(f"lookup Q_{m.replace('.', '_')} {{ sub [{' '.join(every[b])}] by {m}; }} Q_{m.replace('.', '_')};")
    f += ['lookup kin {'] + f_kin + ['} kin;']
    f += [f'@A{v} = [' + ' '.join([every[c][v] for c in full if c not in marks] + [twins[c][v] for c in tw]) + '];' for v in range(N)]
    f += [f'lookup Z{k} {{ sub space by space.w{k}; }} Z{k};' for k in range(5)]
    f += [f'lookup Y{k} {{ sub space by space.l{k}; }} Y{k};' for k in range(5)]
    f += [f'@E{v} = [' + ' '.join([every[c][v] for c in full if c not in marks and c < '\u0e00'] + [twins[c][v] for c in tw if c < '\u0e00']) + '];' for v in range(N)]
    f += ['lookup words { lookupflag IgnoreMarks;'] + [f"  sub @E{p} space' lookup Y{(p * 3) % 5};" for p in range(N)] + [f"  sub @A{p} space' lookup Z{(p * 3) % 5};" for p in range(N)] + [f"  sub [{' '.join(n for c, J in pairs.items() if (c[0] < 'ก') == en for n in J)}] space' lookup {'Y' if en else 'Z'}3;" for en in (True, False) if any((c[0] < 'ก') == en for c in pairs)] + ['} words;']
    mk = [c for c in full if c in marks]
    f += [f'lookup M{v} {{ sub {cl(0, mk)} by {cl(v, mk)}; }} M{v};' for v in range(1, N)]
    allm = '[' + ' '.join(m[0] for M in marks.values() for m in M) + ']'
    f.append('lookup markcycle {')
    for p in range(N):
        for ctx, q in ((f'@A{p} {allm}', (p + 4) % N), (f'@A{p}', p)): f.append(f"  {'sub' if q else 'ignore sub'} {ctx} {cl(0, mk)}'{f' lookup M{q}' if q else ''};")
    f.append('} markcycle;')
    some = lambda *q: [v for v in range(N) if v % (3 if len(q) == 1 else 6) in q]
    f.append('lookup zero { ' + ' '.join(f"sub [{' '.join(every[c])}] by {every[c][0]};" for c in full) + ' } zero;')
    prep, one = [], []
    for c, J in sorted(joins.items(), key=lambda q: -len(q[0])):
        if not all(x in every for x in c): continue
        for k, v in enumerate(some(0) if len(c) > 2 or c[1] not in 'าร' else some(1, 6)):   # first letter in one of these versions: written in one go
            prep.append(f"  sub {every[c[0]][v]}' " + ' '.join('[' + ' '.join(every[x]) + "]' lookup zero" for x in c[1:]) + ';')
            one.append(f"  sub {every[c[0]][v]} {' '.join(every[x][0] for x in c[1:])} by {J[k % len(J)]};")
    grouped = bool(one)
    if one: f += ['lookup gather {'] + prep + ['} gather;', 'lookup joined {'] + one + ['} joined;']
    prep, one = [], []
    for c, J in pairs.items():
        for k, v in enumerate(some(1)):
            prep.append(f"  sub {every[c[0]][v]}' [{' '.join(every[c[1]])}]' lookup zero;"); one.append(f'  sub {every[c[0]][v]} {every[c[1]][0]} by {J[k % len(J)]};')
    if one: f += ['lookup near {'] + prep + ['} near;', 'lookup flow {'] + one + ['} flow;']
    run = 'lookup near; lookup flow; ' if one else ''
    f.append('feature calt { lookup code; lookup lead; lookup cycle; lookup kin; lookup double; lookup markcycle; ' + ('lookup gather; ' if grouped else '') + '' + ('lookup joined; ' if grouped else '') + run + 'lookup words; } calt;')
    for c in BELOW + VOWEL + TONE:
        for n, x, lo, hi in marks.get(c, []):
            f.append(f"markClass {n} <anchor {x} {hi if c in BELOW else lo}> @{'LOW' if c in BELOW else 'UP'};")
    f += ['feature kern {'] + [f"  pos [{' '.join(every[a])}] [{' '.join(every[b])}] {-round(80 * K)};" for a, b in alike] + ['} kern;']
    f.append('feature mark {')
    hi_, lo_ = any(c in marks for c in VOWEL + TONE), any(c in marks for c in BELOW)
    if hi_ or lo_: f += [f'  pos base {n}' + f' <anchor {x} {t + 45}> mark @UP' * hi_ + f' <anchor {bx} {b - 45}> mark @LOW' * lo_ + ';' for n, (x, t, bx, b) in anchor.items()]
    f.append('} mark;'); f.append('feature mkmk {')
    f += [f'  pos mark {n} <anchor {x + 50} {hi + 35}> mark @UP;' for c in VOWEL for n, x, lo, hi in marks.get(c, [])]
    f.append('} mkmk;')
    f.append('table GDEF { GlyphClassDef [' + ' '.join(n for v in [*sets.values(), *twins.values(), *pairs.values()] for n in v) + ' space @SEED ' + ' '.join(f'space.{t}{k}' for t in 'wl' for k in range(5)) + '], ' + (lambda *v: ', '.join('[' + ' '.join(q) + ']' if q else '' for q in v))([n for v in joins.values() for n in v], [m[0] for v in marks.values() for m in v]) + ', ; } GDEF;')

    fb = FontBuilder(1000, isTTF=True); fb.setupGlyphOrder(order); fb.setupCharacterMap(cmap); fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics({n: (adv[n], getattr(glyphs[n], 'xMin', 0) or 0) for n in order})
    fb.setupHorizontalHeader(ascent=1180, descent=-420)
    fb.setupNameTable(dict(familyName=NAME, styleName='Regular', uniqueFontIdentifier=NAME + ' 1.0', fullName=NAME, psName=NAME.replace(' ', '-'), version='Version 1.000'))
    fb.setupOS2(sTypoAscender=1180, sTypoDescender=-420, sTypoLineGap=0, usWinAscent=1300, usWinDescent=460, sxHeight=540, sCapHeight=745, fsType=0, fsSelection=0x40 | 0x80, version=4,
                ulUnicodeRange1=1 | 2 | 1 << 24, ulCodePageRange1=1 | 1 << 16)
    fb.setupPost(); addOpenTypeFeaturesFromString(fb.font, prune('\n'.join(f) + '\n')); fb.save(out)
    print(len(order), 'glyphs', {c: len(v) for c, v in joins.items()})


if __name__ == '__main__':
    main(*sys.argv[1:])
