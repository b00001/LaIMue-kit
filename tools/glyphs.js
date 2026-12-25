// Write every character several times with the engine and save the strokes, in font units,
// for font.py. Usage: node tools/glyphs.js data-folder pairs.json out.json
const { Hand, styleFrom, rng } = require('../engine/hand.js'), fs = require('fs'), path = require('path');
const R = f => JSON.parse(fs.readFileSync(path.join(process.argv[2], f)));
const L = R('learned.json'), h = Hand(R('strokes.json'), L), LK = L.like || {}, N = LK.versions || 23, LAT = L.lat || 1.33, PEN = Math.round(L.normal.pen * 430), Z = 1000 / 6;
const W0 = (LK.vary || 0.6) / 0.6, SP = (LK.spacing || 0.88) / 0.88;
const MARK = 'ัิีึืฺุู็่้๊๋์ํ๎', out = { n: N, base: {}, mark: {}, join: {} };
const o = { width: 400, height: 90, left: 20, right: 5, top: 40, bottom: 0, leading: 20, size: 6, spacing: 0.88, pen: 0.6, fit: 0.08, stretch: LK.stretch || 1, lean: LK.lean || 0, vary: 0.55 * W0, style: { ...styleFrom(L.spread), base: 0, drift: 0 }, real: 1, unity: 0, loose: 0.3, shake: 0.03, force: 0.5, join: 0 };
const r1 = v => Math.round(v * 10) / 10;
const box = st => { const p = st.flat(), x = p.map(q => q[0]), y = p.map(q => q[1]); return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)]; };
// marks and joined groups have few real examples: turn, slant, stretch and bend each copy
const jitter = (st, k, m) => {
  const r = rng(k * 7717 + 5), n = () => r.n() * m, a = 0.1 * n(), sl = 0.12 * n(), sx = Math.exp(0.11 * n()), sy = Math.exp(0.1 * n()), p = r.u() * 6, q = r.u() * 6, b = 11 * m, b0 = box(st), cx = (b0[0] + b0[2]) / 2, cy = b0[1];
  return st.map(s => s.map(([x, y, w]) => { const X = (x - cx) * sx + sl * (y - cy) + b * Math.sin(y / 85 + p), Y = (y - cy) * sy + b * Math.sin(x / 95 + q); return [r1(cx + X - a * Y), r1(cy + Y + a * X), w]; }));
};
// put versions that look alike far apart in the rotation
const sig = v => { const p = v.s.flat(), b = box(v.s); return Array.from({ length: 24 }, (_, i) => { const q = p[Math.round(i / 23 * (p.length - 1))]; return [q[0] - b[0], q[1]]; }); };
const spread = V => {
  const g = V.map(sig), d = (i, j) => Math.sqrt(g[i].reduce((a, q, k) => a + (q[0] - g[j][k][0]) ** 2 + (q[1] - g[j][k][1]) ** 2, 0) / 24), out = [0], left = V.map((_, i) => i).slice(1);
  while (left.length) { let best = -1, at = 0; left.forEach((i, k) => { const m = Math.min(...out.slice(-3).map(j => d(i, j)), ...(left.length < 3 ? out.slice(0, 3 - left.length + 1).map(j => d(i, j)) : [])); if (m > best) { best = m; at = k; } }); out.push(left.splice(at, 1)[0]); }
  spread.gap.push(...out.map((i, k) => d(i, out[(k + 1) % out.length])));
  return out.map(i => V[i]);
};
spread.gap = [];
const raw = c => (h.sample(c, rng(c.charCodeAt(0) * 31 + raw.k * 977), 0.6, null) || { strokes: h.shape(c).map(s => s.map(([x, y]) => [x * 0.78, y * 0.78])) }).strokes.map(s => s.map(([x, y]) => [r1(x), r1(y), PEN]));
for (const c of Object.keys(h.glyphs)) {
  if (!h.glyphs[c].s.length || (c >= '\ue000' && c <= '\uf8ff')) continue;
  const thai = c >= '\u0e01' && c <= '\u0e5b', V = [];
  // real letters: step through the examples so the versions really differ
  const n = Math.max(1, h.examples(c)), seen = new Set();
  const many = 'าเ'.includes(c) ? 40 : N; // short strokes: write more, keep the tall, clear ones
  for (let s = 1; V.length < many && s < 220; s++) {
    if (MARK.includes(c)) { raw.k = s; V.push({ s: jitter(raw(c), s, 1) }); continue; }
    const st = h.write(c, { ...o, vary: (thai ? 0.75 : 0.65) * W0, seed: s * 7919 + c.charCodeAt(0) }).pages[0].map(s => s.map(p => [r1((p[0] - 20) * Z), r1((40 - p[1]) * Z), r1(p[2] * Z)]));
    if (!st.length) continue;
    // a GoodNotes pen: the same width everywhere. Level and size wobble as on the real page, once: the engine's own wobble is off, or p would float up to a P.
    const j = rng(c.charCodeAt(0) * 101 + s * 7), dy = thai ? 46 * Math.min(1.2, (L.spread.base || 0.118) / 0.118) * j.n() : '.,:'.includes(c) ? 0 : 10 * j.n(), z = Math.exp((thai ? 0.1 : 0.03) * j.n());
    for (const q of st) for (const p of q) { p[0] = r1(p[0] * z); p[1] = r1(p[1] * z + dy); p[2] = PEN; }
    const b = box(st), key = Math.round((b[2] - b[0]) / 12) + '|' + Math.round((b[3] - b[1]) / 12);
    if (seen.has(key) && s < 90 && thai && n > V.length) continue;
    seen.add(key);
    const gap = thai ? Math.max(20, Math.min(420, (0.95 * 430 * L.normal.gap + 0.87 * 430 * (L.normal.gapsd ?? 0.308) * j.n()) * SP)) : Math.max(0, Math.min(260, (L.latin.gap + 12 + L.latin.sd * j.n()) * LAT * SP));
    const air = '.,:'.includes(c) ? 45 : 0; // a point keeps clear of the figures beside it
    V.push({ s: st.map(q => q.map(([x, y, w]) => [r1(x - b[0] + gap / 2 + air), y, w])), a: Math.round(b[2] - b[0] + gap + 2 * air) });
  }
  if (many > N) { const t = v => { const b = box(v.s); return b[3] - b[1]; }; V.sort((a, b) => t(b) - t(a)).splice(N); }
  const W = (MARK.includes(c) ? out.mark : out.base)[c] = spread(V);
  if (/^[ก-ฮเA-Za-z]$/.test(c)) for (const [i, v] of W.entries()) { // the same letter again, for doubles: close to the first and nearly alike
    const b = box(v.s), w = b[2] - b[0], side = v.a - w - b[0], t = jitter(v.s, i * 13 + c.charCodeAt(0), 0.36), y = box(t)[1] - b[1], x = box(t)[0], lsb = (w < 110 ? 95 : 62) - side;
    v.t = { s: t.map(q => q.map(([X, Y, W]) => [r1(X - x + lsb), r1(Y - y), W])), a: Math.round(lsb + box(t)[2] - x + side) };
  }
}
for (const c of Object.keys(L.real).filter(c => c.length > 1)) {
  const V = []; for (let s = 1; V.length < 8 && s < 60; s++) { raw.k = s; const st = jitter(raw(c), s, 0.6), b = box(st); V.push({ s: st.map(q => q.map(([x, y, w]) => [r1(x - b[0] + 75), y, w])), a: Math.round(b[2] - b[0] + 150) }); }
  out.join[c] = spread(V);
}
// Two letters without a pen lift. Kept only where the pen can really run on.
out.pair = {}; const P2 = (L.habits || {}).tie === 0 ? { th: [], en: [] } : JSON.parse(fs.readFileSync(process.argv[3]));
for (const [rank, p] of [...P2.th.entries(), ...P2.en.entries()]) {
  const most = rank < 90 ? 8 : 4; // one of eight versions of the first letter starts a joined pair
  const V = [], thai = p[0] >= '\u0e01', go = (s, tie) => h.write(p, { ...o, vary: 0.7, seed: s * 6151 + p.charCodeAt(0) * 17 + p.charCodeAt(1), tie }).pages[0].map(q => q.map(c => [r1((c[0] - 20) * Z), r1((40 - c[1]) * Z), PEN]));
  for (let s = 1; V.length < most && s < 5 * most; s++) {
    const st = go(s, 1), apart = go(s, 0); if (st.length >= apart.length) continue;
    const b = box(st), gap = thai ? 150 : L.latin.gap * LAT, last = box(apart.slice(1)); if (b[3] - b[1] > 1500) continue;
    V.push({ s: st.map(q => q.map(([x, y, w]) => [r1(x - b[0] + gap / 2), y, w])), a: Math.round(b[2] - b[0] + gap), w: Math.round(last[2] - last[0]) });
  }
  if (V.length > 1) out.pair[p] = V;
}
out.latinWords = L.latin.words.map(w => Math.round((w - L.latin.gap) * LAT * (LK.wordgap || 1))); out.place = L.place;
out.words = L.normal.words.map(w => Math.round((w * 430 * 1.12 - 150) * (LK.wordgap || 1)));
fs.writeFileSync(process.argv[4], JSON.stringify(out));
spread.gap.sort((a, b) => a - b); console.log('difference between neighbouring versions, font units: low', Math.round(spread.gap[spread.gap.length * 0.05 | 0]), 'median', Math.round(spread.gap[spread.gap.length >> 1]));
console.log('pairs that can run on', Object.keys(out.pair).length, 'of', P2.th.length + P2.en.length);
console.log('base', Object.keys(out.base).length, 'marks', Object.keys(out.mark).length, 'joined', Object.keys(out.join).join(' '));
