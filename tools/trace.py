"""Pen strokes out of a picture of ink: thin it to the line the pen followed, then follow the line
through every crossing the straightest way. Used for paper scans and for apps that save ink as shapes."""
import math
import numpy as np
from scipy import ndimage as ndi
from skimage.morphology import skeletonize


def nbrs(p, S_):
    y, x = p
    return [(y + a, x + b) for a in (-1, 0, 1) for b in (-1, 0, 1) if (a or b) and (y + a, x + b) in S_]


def graph(sk, dist):
    """Nodes (merged junctions and ends) and edges (pixel chains) of a skeleton."""
    P = set(map(tuple, np.argwhere(sk)))
    jun = np.zeros(sk.shape, bool)
    for p in P:
        if len(nbrs(p, P)) >= 3:
            jun[p] = True
    lab, n = ndi.label(jun, np.ones((3, 3)))
    nodes = {i: np.argwhere(lab == i).mean(0) for i in range(1, n + 1)}
    rest = {p for p in P if not jun[p]}
    seen, edges = set(), []
    starts = [p for p in rest if len(nbrs(p, rest)) <= 1] + sorted(rest)
    for s in starts:
        if s in seen:
            continue
        chain = [s]; seen.add(s)
        while True:
            nx = [q for q in nbrs(chain[-1], rest) if q not in seen]
            if not nx:
                break
            nx.sort(key=lambda q: abs(q[0] - chain[-1][0]) + abs(q[1] - chain[-1][1]))
            chain.append(nx[0]); seen.add(nx[0])
        def at(p):
            y, x = p
            v = lab[y - 1:y + 2, x - 1:x + 2]
            v = v[v > 0]
            return int(v[0]) if len(v) else None
        a, b = at(chain[0]), at(chain[-1])
        if len(chain) == 1:
            y, x = chain[0]
            v = sorted(set(lab[y - 1:y + 2, x - 1:x + 2].ravel()) - {0})
            a, b = (int(v[0]), int(v[1])) if len(v) > 1 else ((int(v[0]), None) if v else (None, None))
        closed = a is None and b is None and len(chain) > 8 and math.dist(chain[0], chain[-1]) < 2
        edges.append(dict(a=a, b=b, p=np.array(chain, float), closed=closed))
    return nodes, edges


def clean(nodes, edges, dist):
    r = lambda p: dist[int(round(p[0])), int(round(p[1]))]
    # drop thinning spurs
    keep = []
    for e in edges:
        free = (e["a"] is None) + (e["b"] is None)
        if free == 1 and not e["closed"]:
            j = nodes[e["a"] if e["a"] is not None else e["b"]]
            tip = e["p"][-1] if e["a"] is not None else e["p"][0]
            if len(e["p"]) + r(tip) < 1.35 * r(j):
                continue
        keep.append(e)
    # a crossing thins to two close junctions: merge them
    par = {i: i for i in nodes}
    def find(i):
        while par[i] != i: i = par[i]
        return i
    out = []
    for e in keep:
        a, b = e["a"], e["b"]
        if a is not None and b is not None and a != b and len(e["p"]) < 1.3 * max(r(nodes[a]), r(nodes[b])):
            par[find(a)] = find(b)
        else:
            out.append(e)
    grp = {}
    for i in nodes: grp.setdefault(find(i), []).append(nodes[i])
    nodes = {k: np.mean(v, 0) for k, v in grp.items()}
    for e in out:
        for k in "ab":
            if e[k] is not None: e[k] = find(e[k])
    return nodes, [e for e in out if not (e["a"] is not None and e["a"] == e["b"] and len(e["p"]) < 6)]


def strokes(nodes, edges, dist):
    """Continue through each junction along the straightest pair."""
    ends = {}
    for i, e in enumerate(edges):
        for k in "ab":
            if e[k] is not None: ends.setdefault(e[k], []).append((i, k))
    link = {}
    for n, L in ends.items():
        c = nodes[n]; far = 1.6 * dist[int(round(c[0])), int(round(c[1]))]
        def direc(i, k):
            p = edges[i]["p"] if k == "a" else edges[i]["p"][::-1]
            d = np.hypot(*(p - c).T)
            q = p[min(np.argmax(d > far) if (d > far).any() else len(p) - 1, len(p) - 1)]
            v = q - c
            return v / (np.hypot(*v) + 1e-9)
        D = [direc(*x) for x in L]
        pairs = sorted((float(D[i] @ D[j]), i, j) for i in range(len(L)) for j in range(i + 1, len(L)))
        used = set()
        for c_, i, j in pairs:
            if c_ > -0.35 and len(L) > 2: break
            if i in used or j in used: continue
            used |= {i, j}; link[L[i]] = L[j]; link[L[j]] = L[i]
    done, out = set(), []
    free = [(i, k) for i, e in enumerate(edges) for k in "ab" if (i, k) not in link]
    free += [(i, "a") for i in range(len(edges))]
    for i, k in free:
        if i in done: continue
        pts = []; f0 = edges[i][k] is None and not edges[i]["closed"]
        while True:
            done.add(i); e = edges[i]
            p = e["p"] if k == "a" else e["p"][::-1]
            o = "b" if k == "a" else "a"
            if e[k] is not None: pts.append(nodes[e[k]][None])
            pts.append(p)
            if e["closed"]: pts.append(p[:1])
            if e[o] is not None: last = nodes[e[o]][None]
            else: last = None
            nx = link.get((i, o))
            if nx is None or nx[0] in done:
                if last is not None: pts.append(last)
                break
            i, k = nx
        out.append((np.concatenate(pts), (f0, last is None and not edges[i]["closed"])))
    return out


def reach(p, dist):
    """Extend a free end until its round cap touches the edge of the ink."""
    q = p[min(len(p) - 1, 8)]
    v = p[0] - q; L = np.hypot(*v)
    if L < 1e-6: return p
    v = v / L; k = 0
    at = lambda z: dist[int(np.clip(round(z[0]), 0, dist.shape[0] - 1)), int(np.clip(round(z[1]), 0, dist.shape[1] - 1))]
    r = np.median([at(z) for z in p[:12]])
    while at(p[0] + v * (k + 1)) > 0: k += 1
    k = min(max(0, k - r), 1.2 * r)
    return np.concatenate([p[0] + v * np.arange(int(k), 0, -1)[:, None], p]) if k >= 1 else p


def resample(p, n):
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    keep = np.r_[True, np.diff(s) > 1e-9]; p, s = p[keep], s[keep]
    if len(p) < 2: return np.repeat(p[:1], n, 0), 0.0
    t = (np.arange(n) + .5) / n * s[-1]
    return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])], s[-1]


def trace(ink):
    """ink: boolean picture. Gives [(points as x, y in pixels, pen width in pixels)]."""
    ink = np.pad(ink, 3); lab, n = ndi.label(ink, np.ones((3, 3)))
    if n: size = ndi.sum(ink, lab, range(1, n + 1)); ink = ink & np.isin(lab, 1 + np.nonzero(size >= max(12, .02 * size.max()))[0])      # specks
    if not ink.any(): return []
    dist = ndi.distance_transform_edt(ink); sk = skeletonize(ink); w = 2 * float(np.median(dist[sk])); out = []
    for p, free in strokes(*clean(*graph(sk, dist), dist), dist):
        if free[0]: p = reach(p, dist)
        if free[1]: p = reach(p[::-1], dist)[::-1]
        if len(p) > 12: p = ndi.gaussian_filter1d(p, max(1., w / 5), axis=0, mode='nearest')
        a, b = p[0], p[-1]
        if a[1] + .6 * a[0] > b[1] + .6 * b[0]: p = p[::-1]        # written left to right, else top to bottom
        out.append((p[:, ::-1] - 3, w))
    return sorted(out, key=lambda s: s[0][0, 0] - .3 * s[0][0, 1])
