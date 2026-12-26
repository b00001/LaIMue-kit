// Handwriting engine: stroke equations + a model of how a hand varies.
//
// A stroke is  P(t) = sum_k c_k cos(pi k t),  t in [0,1].
// One written instance of a glyph is
//   P'(t) = b + s R(P(t) + D(P(t)))
// D is a smooth random field shared by the whole glyph (so joins stay joined),
// R a small random slant/turn/scale, b a baseline that drifts from letter to letter.
//
// Pen and width: a writer keeps the white inside a letter in proportion to the ink, so
//   width = natural width * (pen / natural pen)^fit,   height unchanged.
// fit = 0 ignores the pen, fit = 1 keeps the white/ink ratio fixed. Measured from the
// writer's own notes, fit is close to 0: a thicker pen makes the whole letter bigger.
(function (root) {
  // Spread of each random part, in font units (1000 = letter size) or ratios.
  // NEAT was set by eye. The spread for a real hand comes in learned.json and
  // replaces it through styleFrom(); see tools/read.py.
  const NEAT = { warp: 15, turn: 0.022, slant: 0.035, sx: 0.035, sy: 0.035, size: 0.035, base: 13, gap: 16, press: 0.06, drift: 0.004 };
  const H = 596; // median height of a font letter in font units
  const styleFrom = m => ({ ...NEAT, warp: m.warp * H * 0.55, turn: m.slope, slant: m.slant, sx: m.sx, sy: m.sy, size: m.size, base: m.base * H, gap: m.gap * H, drift: 0.006 });
  // Shapes the notes do not tell apart are written with the same strokes.
  const SAME = { O: '0', o: '0', S: '5', s: '5' };

  const ABOVE = 'ัิีึื็ํ', TONE = '่้๊๋์๎', BELOW = 'ฺุู';
  // Doubled letters repeat the same movement: same shape, level and slant, close together.
  // Look-alike neighbours keep their own shapes but share level and size.
  const LETTER = /^[ก-ฮเA-Za-z]$/, KIN = ['วน', 'นว', 'ศส', 'สศ'];
  // Letters that may run into a neighbour without a pen lift.
  const FLOW = /^[ก-ฮเาa-z]$/;
  const isMark = c => (ABOVE + TONE + BELOW).includes(c);
  const ALIAS = { '–': '-', '—': '-', '…': '...', '\t': '    ', '\u00a0': ' ', '“': '"', '”': '"', '′': "'", '×': 'x' };

  function rng(seed) {
    let a = seed >>> 0;
    const u = () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
    const n = () => { const r = Math.sqrt(-2 * Math.log(1 - u())); return Math.max(-2.4, Math.min(2.4, r * Math.cos(2 * Math.PI * u()))); };
    return { u, n };
  }
  const mix = (a, b) => Math.imul((a ^ Math.imul(b + 1, 0x9e3779b1)) >>> 0, 0x85ebca6b) ^ (b << 7);

  function curve(s, terms) {
    const m = Math.max(8, Math.ceil(s.n / 11)), K = Math.min(terms || s.x.length, s.x.length), out = [];
    for (let i = 0; i <= m; i++) {
      const t = i / m; let x = 0, y = 0, w = 0;
      for (let k = 0; k < K; k++) { const c = Math.cos(Math.PI * k * t); x += s.x[k] * c; y += s.y[k] * c; }
      for (let k = 0; k < s.w.length; k++) w += s.w[k] * Math.cos(Math.PI * k * t);
      out.push([x, y, w]);
    }
    return out;
  }
  function box(strokes) {
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const s of strokes) for (const [x, y] of s) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
    return { x0, y0, x1, y1 };
  }
  const shift = (strokes, dx, dy, k = 1) => {
    if (k !== 1) { const b = box(strokes), cx = (b.x0 + b.x1) / 2; return strokes.map(s => s.map(([x, y, w]) => [cx + (x - cx) * k + dx, b.y0 + (y - b.y0) * k + dy, w * (0.4 + 0.6 * k)])); }
    return strokes.map(s => s.map(([x, y, w]) => [x + dx, y + dy, w]));
  };

  function Hand(data, learned) {
    const G = data.glyphs, cache = {};
    const mid = a => a.sort((p, q) => p - q)[a.length >> 1] || 1;
    const penOf = c => G[c].s.reduce((a, b) => b.n > a.n ? b : a).w[0], PEN = mid(Object.keys(G).filter(c => G[c].s.length).map(penOf));
    // One pen wrote everything: pull each glyph's line weight toward the common one.
    const shape = c => cache[c] || (cache[c] = G[c].s.map(s => { const f = Math.min(1.3, Math.max(0.6, (PEN / penOf(c)) ** 0.75)); return curve(s).map(([x, y, w]) => [x, y, w * f]); }));
    if (G[' ']) G[' '] = { a: Math.max(G[' '].a, 430), s: [] };
    const has = c => !!G[c];

    // New example of a learned character: mean path + random amounts of its main variations.
    const LC = learned ? learned.chars : {};
    const EV = Array.from({ length: 16 }, (_, i) => Array.from({ length: 14 }, (_, q) => Math.cos(Math.PI * q * (i + 0.5) / 16)));
    const path = co => co.flatMap(s => EV.map(e => [0, 1].map(d => e.reduce((t, h, q) => t + h * s[d][q], 0))));
    const means = Object.keys(LC).map(k => ({ k, m: LC[k].mean, p: path(LC[k].mean) }));
    const slim = co => { const b = box([path(co)]); return (b.x1 - b.x0) / (b.y1 - b.y0 || 1); };
    // Read the new letter back: which learned character does it look like most?
    function reads(co) {
      const p = path(co); let best = 1e18, next = 1e18, k = '';
      for (const t of means) if (t.m.length === co.length) { const d = p.reduce((a, q, i) => a + (q[0] - t.p[i][0]) ** 2 + (q[1] - t.p[i][1]) ** 2, 0); if (k && t.k[0] === k[0]) best = Math.min(best, d); else if (d < best) { next = best; best = d; k = t.k; } else next = Math.min(next, d); }
      return best * 2.2 < next ? k[0] : ''; // clearly that letter, not just nearest
    }
    function sample(c, r, v, P) {
      const k = SAME[c] || c, alt = [k, k + '~'].filter(a => LC[a]);
      if (!alt.length) return null;
      let u = r.u() * alt.reduce((a, q) => a + LC[q].n, 0), m = LC[alt[0]];
      for (const q of alt) { m = LC[q]; if ((u -= LC[q].n) <= 0) break; }
      let co = m.mean;
      for (let t = 0; t < 8; t++) {
        const z = m.modes.map((_, j) => Math.max(-1.3, Math.min(1.3, 0.8 * (P ? P.a * P.n(k.charCodeAt(0) * 16 + j) + P.b * r.n() : r.n()))) * Math.min(v, 1.2) * 0.85 ** t);
        const q_ = m.mean.map((s, i) => [0, 1].map(d => s[d].map((a, q) => a + z.reduce((t, zz, j) => t + zz * m.modes[j][i][d][q], 0))));
        if (reads(q_) === k && slim(q_) > 0.8 * slim(m.mean)) { co = q_; break; }
      }
      const fb = box(shape(c)), math = '+-='.includes(k), unit = math ? H * m.rel / 1000 : Math.max(fb.x1 - fb.x0, fb.y1 - fb.y0) / 1000;
      const st = co.map(co => {
        const out = [], M = 44;
        for (let i = 0; i <= M; i++) {
          let x = 0, y = 0;
          for (let q = 0; q < co[0].length; q++) { const h = Math.cos(Math.PI * q * i / M); x += co[0][q] * h; y += co[1][q] * h; }
          out.push([x * unit, y * unit, PEN]);
        }
        return out;
      });
      if (REAL.ก) { // size, level and spacing as in running handwriting
        const b = box(st), t = SIZE[k[0]] || (math ? [H / 2 - (b.y1 - b.y0) / 2, H / 2 + (b.y1 - b.y0) / 2] : /\d/.test(c) ? [0, 0.78 * 596] : [fb.y0 < -60 ? fb.y0 : 0, Math.max(60, fb.y1)]);
        const z = (math ? 1 : Math.min(3, (t[1] - t[0]) / (b.y1 - b.y0 || 1))) * LAT, zx = z * (t[2] || 1), w = (b.x1 - b.x0) * zx;
        return { strokes: st.map(s => s.map(([x, y]) => [(x - b.x0) * zx + 40, (y - b.y0) * z + t[0] * LAT, PEN])), adv: (w + EN.gap * LAT) / 0.88 };
      }
      const b = box(st), dx = fb.x0 - b.x0, dy = (math ? H / 2 : (fb.y0 + fb.y1) / 2) - (b.y0 + b.y1) / 2;
      return { strokes: shift(st, dx, dy), adv: G[c].a + (b.x1 - b.x0) - (fb.x1 - fb.x0) };
    }

    function clean(text) {
      const missing = new Set();
      let t = text.normalize('NFC').replace(/\r\n?/g, '\n').replace(/ํ([่้๊๋]?)า/g, '$1ำ').replace(/./gsu, c => ALIAS[c] ?? c);
      t = Array.from(t).filter(c => c === '\n' || has(c) || (/\S/.test(c) && !/\p{Cf}/u.test(c) && missing.add(c), false)).join('');
      return { t, missing: [...missing] };
    }
    function clusters(t) {
      const out = [];
      for (const c of t) {
        const last = out[out.length - 1];
        if (isMark(c) && last && /[ก-ฮ]/.test(last.base)) last.marks.push(c);
        else if (c === 'ำ' && last && /[ก-ฮ]/.test(last.base) && !last.am) last.am = true;
        else out.push({ base: c, marks: [], am: false });
      }
      return out;
    }

    // Leftmost and rightmost ink per 60-unit height band, to keep neighbours apart.
    function sides(strokes) {
      const L = Array(36).fill(1e9), R = Array(36).fill(-1e9);
      for (const s of strokes) for (const [x, y] of s) for (let d = -1; d <= 1; d++) {
        const b = Math.floor((y + 600) / 60) + d;
        if (b >= 0 && b < 36) { L[b] = Math.min(L[b], x); R[b] = Math.max(R[b], x); }
      }
      return { L, R };
    }

    // A letter as really written on the writer's own sheet (tools/read.py): mostly the same
    // example through one sitting, now and then another. Letters not on that page come from
    // the font, brought down to the size of the written ones.
    const REAL = learned && learned.real || {}, TH = 430, SHRINK = 0.78, LAT = learned && learned.lat || 1.33; // height of capitals beside Thai
    const HABIT = learned && learned.habits || {}; // ways of one writer, off unless the data asks for them
    const EN = learned && learned.latin || { gap: 80 }, PLACE = learned && learned.place || {}, SIZE = learned && learned.size || {};
    const isThai = c => c >= '\u0e01' && c <= '\u0e5b';
    const thin = st => st.map(s => s.map(([x, y]) => [x, y, PEN]));
    function inst(c, r, P) {
      const I = REAL[c];
      if (!I) { const st = thin(shape(c).map(s => s.map(([x, y]) => [x * SHRINK, y * SHRINK]))); return { strokes: st, adv: G[c].a * SHRINK }; }
      const code = c.charCodeAt(0), fav = Math.floor((Math.abs(P ? P.n(700 + code) : 0) * 7.31) % I.length), i = P && r.u() < 0.75 * P.a ? fav : Math.floor(r.u() * I.length);
      const th = isThai(c[0]), k = th ? 1 : LAT;
      const st = I[i].map(([X, Y]) => {
        const out = [];
        for (let i = 0; i <= 44; i++) { let x = 0, y = 0; for (let q = 0; q < X.length; q++) { const h = Math.cos(Math.PI * q * i / 44); x += X[q] * h; y += Y[q] * h; } out.push([x * k + 40, y * k, PEN]); }
        return out;
      });
      // A point is a blot that can be seen: 2.5 must never read as 25.
      if (c === '.' || c === ':') for (const s of st) { const b = box([s]); if (Math.max(b.x1 - b.x0, b.y1 - b.y0) < 45) { const x = (b.x0 + b.x1) / 2, y = (b.y0 + b.y1) / 2; s.forEach((p, i) => { p[0] = x + 15 * Math.cos(i / 7); p[1] = y + 15 * Math.sin(i / 7); }); } }
      return { strokes: st, adv: (box(st).x1 - 40 + (th ? learned.normal.gap * TH : EN.gap * LAT)) / 0.88 };
    }

    // White between two letters. Optional: only when the data has `gaps`, quantiles of the gaps measured on
    // the writer's own pages, in glyph units: inside a Thai word, where two words meet without a space, at a space, between small
    // letters, capitals, digits. One middle value for all made a line too even and too short.
    const GAPS = learned && learned.gaps, kindOf = c => isThai(c[0]) ? 't' : /[0-9.]/.test(c) ? 'd' : /[a-z]/.test(c[0]) ? 'l' : 'c';
    const spread = (q, u) => { const x = Math.max(0, Math.min(q.length - 1.001, u * q.length - 0.5)), i = Math.floor(x); return q[i] + (x - i) * (q[i + 1] - q[i]); };
    function white(a, b, start, u) {
      const p = kindOf(a), q = kindOf(b);
      if (p === 't' && q === 't') return spread(start ? GAPS.word : GAPS.th, /[เแโใไ]/.test(a) ? 0.75 * u : u); // a leading vowel stays by its consonant
      if (p === 'd' && q === 'd') return spread(GAPS.digit, 0.85 * u) * (b === '.' ? 0.35 : 1);
      if (p === 'l' && q === 'l') return spread(GAPS.low, u) + (/[aceo]/.test(a) && b === 'l' ? 0.3 * TH : 0); // an l close behind an o reads as a d: mol, nd
      return spread(GAPS.cap, u) * (p === 'l' || q === 'l' ? 0.75 : 1);
    }

    // Some groups are written in one go, but not every time.
    const JOINS = Object.keys(REAL).filter(c => c.length > 1).sort((a, b) => b.length - a.length);
    function gather(word, r, p) {
      const out = []; let i = 0;
      while (i < word.length) {
        const j = JOINS.find(q => word.startsWith(q, i) && !isMark(word[i + q.length] || ' ') && word[i + q.length] !== 'ำ');
        if (j && r.u() < p) { out.push({ base: j, marks: [], am: false }); i += j.length; continue; }
        let k = i + 1; while (k < word.length && (isMark(word[k]) || word[k] === 'ำ')) k++;
        out.push(...clusters(word.slice(i, k))); i = k;
      }
      return out;
    }

    // Neutral strokes of one cluster, marks stacked clear of what is under them.
    const built = {};
    function build(cl, get, r) {
      const key = cl.base + cl.marks.join('') + (cl.am ? 'ำ' : '');
      if (!get && built[key]) return built[key];
      const low = cl.marks.filter(c => BELOW.includes(c)), up = cl.marks.filter(c => ABOVE.includes(c)), tone = cl.marks.filter(c => TONE.includes(c));
      let own = get && get(cl.base);
      // Some writers put ็ of เป็น across the tail of ป, and the vowels over ฝ across its tail.
      const across = HABIT.across && get && r && (cl.base === 'ป' && cl.marks.includes('็') || cl.base === 'ฝ' && up.length) && r.u() < HABIT.across;
      if (across) for (let i = 0; i < 12 && box(own.strokes).y1 < (cl.base === 'ป' ? 1.75 : 1.65) * TH; i++) own = get(cl.base); // needs one with a tail to cross
      let base = own ? own.strokes : shape(cl.base), adv = own ? own.adv : G[cl.base].a;
      if (low.length && 'ญฐ'.includes(cl.base)) base = base.filter(s => box([s]).y1 > 0);
      const b = box(base), parts = [...base];
      const tall = !get && 'ปฝฟฬ'.includes(cl.base) && b.y1 > 640, air = get ? 55 : 75;
      const src = c => { // a mark, over the right part of its letter
        if (!get) return shift(shape(c), adv, 0);
        const m = get(c).strokes, q = box(m), at = b.x0 + (b.x1 - b.x0) * (PLACE[c] && !'ปฝฟ'.includes(cl.base) ? Math.min(0.95, PLACE[c][0]) : 'ปฝฟ'.includes(cl.base) ? 0.35 : TONE.includes(c) ? 0.75 : 0.62);
        return shift(m, at - (q.x0 + q.x1) / 2, 0);
      };
      const edge = (set, bx, top) => { let v = top ? -1e9 : 1e9; for (const s of set) for (const [x, y] of s) if (x > bx.x0 - 45 && x < bx.x1 + 45) v = top ? Math.max(v, y) : Math.min(v, y); return v; };
      const place = (g, k, top, gap) => {
        let m = shift(g, tall && top ? 0 : 0, 0, k), bx = box(m);
        if (tall && top) { const dx = Math.min(0, b.x1 - 115 - bx.x1); m = shift(m, dx, 0); bx = box(m); }
        const e = edge(parts, bx, top);
        const dy = top ? Math.max(0, e + gap - bx.y0) : Math.min(0, e - gap - bx.y1);
        m = shift(m, 0, dy); parts.push(...m); return m;
      };
      for (const c of low) place(src(c), 1, false, get && PLACE[c] ? 0.55 * PLACE[c][1] : air);
      let slid = 0;
      for (const c of up) {
        if (across && (c === '็' || cl.base === 'ฝ')) {
          const m = src(c), q = box(m), h = q.y1 - q.y0, pts = base.flat(), head = Math.max(...pts.filter(p => p[0] < b.x0 + 0.35 * (b.x1 - b.x0)).map(p => p[1]));
          const dy = Math.max(head + (cl.base === 'ป' ? 75 : 45), b.y1 - (1.05 + 0.3 * r.u()) * h) - q.y0, end = m.flat().reduce((a, p) => p[0] > a[0] ? p : a);
          // sideways only as far as it takes to cross the tail
          const tail = pts.filter(p => p[0] > (b.x0 + b.x1) / 2).reduce((a, p) => Math.abs(p[1] - end[1] - dy) < Math.abs(a[1] - end[1] - dy) ? p : a, [b.x1, 1e9]);
          slid = Math.max(0, tail[0] + (('ีื'.includes(c) ? 0.42 : 0.12) + 0.2 * r.u()) * (q.x1 - q.x0) - q.x1); // the upright of ี ื stands clear of the tail
          parts.push(...shift(m, slid, dy)); continue;
        }
        place(src(c), 1, true, get && PLACE[c] ? 0.55 * PLACE[c][1] : air + 5);
      }
      let tail = [];
      if (cl.am) {
        const g = shape('ำ'), ring = g.filter(s => box([s]).x1 < 0), aa = g.filter(s => box([s]).x1 >= 0);
        const sm = get ? SHRINK : 1, rb = ring.length && box(ring), a2 = get && get('า'), dot = get && REAL['ํ'] && get('ํ').strokes;
        if (dot) { const q = box(dot); place(shift(dot, b.x0 + (b.x1 - b.x0) * 0.9 - (q.x0 + q.x1) / 2, 0), 1, true, air); }
        else if (ring.length) place(get ? shift(thin(ring), b.x0 + (b.x1 - b.x0) * 0.8 - (rb.x0 + rb.x1) / 2, 0, sm) : shift(ring, adv, 0), 1, true, air);
        tail = shift(a2 ? a2.strokes : aa, adv, 0); if (a2) cl = { ...cl, aa: a2.adv };
      }
      const stacked = up.length || cl.am;
      for (const c of tone) place(slid ? shift(src(c), slid, 0) : src(c), stacked && !REAL[c] ? 0.8 : 1, true, air);
      if (cl.am) { parts.push(...tail); adv += cl.aa || G['ำ'].a; }
      const res = { strokes: parts, adv, side: sides(parts), thai: !!get };
      return get ? res : built[key] = res;
    }

    // The state of the hand for one sitting. Every letter is a mix of this shared part and
    // its own: share = unity. On real pages slant, width, shake and looseness rise together
    // (the first axis of the page averages), so `loose` drives them as one.
    function sitting(o, S) {
      const u = Math.min(0.97, Math.max(0, o.unity ?? 0)), memo = {}, a = Math.sqrt(u), b = Math.sqrt(1 - u);
      const n = i => memo[i] ?? (memo[i] = rng(mix(o.seed ^ 0x7e57, i)).n()), g = ((o.loose ?? 0.3) - 0.3) / 0.7, rush = o.rush || 0, heat = Math.max(0, (o.force ?? 0.5) - 0.5) * 2;
      // In a hurry this writer's letters grow tall and very slender, touch
      // each other, and the line gets thin.
      return { a, b, n, g, rush, heat, tall: 1 + 0.36 * rush + 0.06 * heat, slant: a * S.slant * o.vary * 0.5 * n(1) + 0.13 * g + (o.lean || 0), wide: Math.exp(a * S.sx * o.vary * 0.4 * n(2) + 0.12 * g - 0.55 * rush), wild: 1 + 0.6 * g };
    }
    // Only the letter body stretches; marks above it move up with it and keep their size.
    const lean = (strokes, P, wd) => strokes.map(s => s.map(([x, y, w]) => { const Y = y + (P.tall - 1) * Math.max(0, Math.min(y, H)); return [x * wd + P.slant * Y, Y, w]; }));
    const keepWide = (strokes, P) => { if (!strokes.length) return P.wide; const b = box(strokes); return P.wide ** Math.max(0.3, Math.min(1, ((b.x1 - b.x0) / (b.y1 - b.y0 || 1) - 0.15) / 0.45)); };

    function vary(strokes, r, v, S, P) {
      let i_ = 100; const own = { u: r.u, n: () => P.a * P.n(i_++) + P.b * r.n() };
      const th = r.n() * S.turn * v, sl = P.b * r.n() * S.slant * v, sx = Math.exp(P.b * r.n() * S.sx * v), sy = Math.exp(own.n() * S.sy * v), pr = 1 + own.n() * S.press * v;
      const f = [];
      for (let i = 0; i <= 2; i++) for (let j = 0; j <= 2; j++) if (i + j) f.push([i, j, r.n() / (i * i + j * j) ** 0.6, r.n() / (i * i + j * j) ** 0.6, r.u() * 6.3, r.u() * 6.3]);
      const f2 = f.map(([i, j], q) => [i, j, P.n(200 + 4 * q) / (i * i + j * j) ** 0.6, P.n(201 + 4 * q) / (i * i + j * j) ** 0.6, P.n(202 + 4 * q) * 3, P.n(203 + 4 * q) * 3]);
      const c = Math.cos(th), s = Math.sin(th), A = S.warp * v;
      return strokes.map(st => st.map(([x, y, w]) => {
        let dx = 0, dy = 0;
        for (const [F_, m] of [[f, P.b], [f2, P.a]]) for (const [i, j, a, b, p, q] of F_) { const g = (i * x + j * y) * Math.PI / 620; dx += m * a * Math.cos(g + p); dy += m * b * Math.cos(g + q); }
        const X = (x + A * dx) * sx + sl * y, Y = (y + A * dy) * sy;
        return [X * c - Y * s, X * s + Y * c, w * pr];
      }));
    }

    const seg = typeof Intl !== 'undefined' && Intl.Segmenter ? new Intl.Segmenter('th', { granularity: 'word' }) : null;
    function words(line) {
      const part = t => [...seg.segment(t)].map(s => s.segment), raw = seg ? part(line) : line.split(/( +)/);
      // The word list trips over some verbs after การ and ความ: การเตรียม came out as การเต|รี|ยม. Cut after
      // the prefix instead wherever that leaves fewer pieces.
      if (seg) for (let i = 0; i < raw.length; i++) {
        const m = raw[i].match(/^(การ|ความ)[ก-๎]+/); if (!m) continue;
        for (let n = Math.min(4, raw.length - i); n > 1; n--) {
          const run = raw.slice(i, i + n); if (!run.every(w => /^[ก-๎]+$/.test(w))) continue;
          const alt = [m[1], ...part(run.join('').slice(m[1].length))]; if (alt.length < n || alt.length === n + 1 && /^[ก-ฮ]{2}$/.test(run[1])) { raw.splice(i, n, ...alt); break; }
        }
      }
      for (let i = 1; i < raw.length; i++) if (/^รด/.test(raw[i]) && /.ก$/.test(raw[i - 1])) { raw[i - 1] = raw[i - 1].slice(0, -1); raw[i] = 'ก' + raw[i]; } // เป็นก|รด
      const out = [];
      for (const w of raw) { // keep closing marks and ๆ with the word before
        if (out.length && (/\/$/.test(out[out.length - 1]) && /\S/.test(w) || /^[)\]}\/.,!?:;ๆฯ%"'’”\u0e31\u0e33-\u0e3a\u0e47-\u0e4e]/.test(w)) && /\S/.test(out[out.length - 1])) out[out.length - 1] += w;
        else out.push(w);
      }
      return out;
    }

    // What a line never ends in the middle of: a word (compounds too), a number and its unit,
    // and a joining word (โดย และ ...) from what comes before it, so that no line starts with one.
    const LINK = /^(โดย|และ|หรือ|แต่|ซึ่ง|เพื่อ|แล้ว|กับ|and|or|by)$/, NUM = /([0-9๐-๙]|__|\.\.|…)$/;
    const UNIT = /^([°%±]|(มก|ก|กก|มล|ล|ซม|มม|ม|กม|นาที|ชม|ชั่วโมง|วินาที|วัน|สัปดาห์|เดือน|ปี|เท่า|ชุด|ครั้ง|คน|ตัว|ต้น|ใบ|ข้อ|หน้า|บาท|องศา|โมล|กรัม|กิโลกรัม|มิลลิกรัม|ลิตร|มิลลิลิตร|เมตร|เซนติเมตร|มิลลิเมตร|กิโลเมตร|ปอนด์|ตารางนิ้ว|N|M|mM|g|kg|mg|L|l|ml|mL|m|cm|mm|km|s|min|h|K|J|kJ|Pa|atm|V|A|W|Hz|mol|ppm)(?![ก-๎A-Za-z]))/;
    const COMP = new Set(learned && learned.compounds ? learned.compounds.split(' ') : []);
    function chunks(line, { links, units } = {}) { // links, units: 1 lets a line break there
      const w = words(line), out = [];
      const inside = new Set(); // cuts that fall inside a compound
      for (let i = 0; i < w.length; i++) {
        let m = (w[i].match(/[ก-๎]+$/) || [''])[0];
        for (let n = i + 1; m && n < Math.min(w.length, i + 5); n++) {
          const q = (w[n].match(/^[ก-๎]+/) || [''])[0]; if (!q) break;
          m += q; if (COMP.has(m)) for (let j = i + 1; j <= n; j++) inside.add(j);
          if (q.length < w[n].length) break;
        }
      }
      w.forEach((t, i) => inside.has(i) ? out[out.length - 1] += t : out.push(t));
      const res = [];
      for (const t of out) {
        const a = res[res.length - 1], b = res[res.length - 2], gap = a && !a.trim() && b;
        if (a && a.trim() && (!links && LINK.test(t) || /(^|[^ก-๎])(การ|ความ|ผู้)$/.test(a) || /[°±(]$/.test(a) || /[0-9][-–]$/.test(a) && /^[0-9]/.test(t) || /[0-9]$/.test(a) && /^[-–]/.test(t) || !units && NUM.test(a) && UNIT.test(t))) res[res.length - 1] += t;
        else if (gap && b.trim() && (!links && LINK.test(t) || !units && NUM.test(b) && UNIT.test(t))) { res.pop(); res[res.length - 1] += a + t; }
        else res.push(t);
      }
      return res;
    }

    // Fitting a line that is E mm too long: the hand hurries, the more so the nearer the edge of the
    // paper. Hurry makes letters slender and tall, thins the line, sharpens the turns and closes
    // the gaps. Gives the hurry of every letter; most is as far as it may go. null: does not fit.
    const TIGHT = (h, space, after) => ({ q: Math.exp(-0.55 * h), g: 1 - h * (space ? 0.4 : after ? 0.25 : 0.6) }); // width of ink and of white left; words must stay apart
    function squeezed(line, E, most) {
      const full = line.reduce((a, c) => a + c.adv, 0);
      for (const from of [0.6, 0.45, 0.3, 0.12]) { // as late in the line as will do
        let at = 0; const P = line.map((c, i) => {
          const u = Math.max(0, Math.min(1, (at + c.adv / 2 - from * full) / (0.92 * full - from * full))); at += c.adv;
          return { w: u * u * (3 - 2 * u), ink: Math.min(c.ink || 0, c.adv), white: Math.max(0, c.adv - (c.ink || 0)), space: c.space, after: line[i - 1] && line[i - 1].space };
        });
        const won = R => P.reduce((a, p) => { const t = TIGHT(R * p.w, p.space, p.after); return a + p.ink * (1 - t.q) + p.white * (1 - t.g); }, 0);
        if (won(most) < E) continue;
        let lo = 0, hi = most; for (let i = 0; i < 24; i++) { const m = (lo + hi) / 2; if (won(m) < E) lo = m; else hi = m; }
        return P.map(p => ({ h: hi * p.w, ...TIGHT(hi * p.w, p.space, p.after) }));
      }
      return null;
    }

    // Returns pages of strokes in millimetres, y down.
    function write(text, o) {
      const S = o.style || NEAT, P = sitting(o, S), join = Math.min(0.97, (o.join ?? 0.5) * (1 + 0.9 * (o.rush || 0)) * (P.g < 0 ? 1 + P.g : 1)), v = o.vary * P.wild, sleepy = o.sleepy || 0, k = o.size / 1000, W = o.width - o.left - o.right;
      const f = squeeze(o.pen, o.fit) * (o.stretch || 1), nib = o.nibmm ? o.nibmm / (PEN * k) : o.pen, ink = PEN * nib; // nibmm: the same pen, whatever the size of the letters
      const { t, missing } = clean(text), lines = [];
      let prev = null, before = '';
      let id = 0;
      for (const [pi, para] of t.split('\n').entries()) {
        let line = [], w = o.indents && o.indents[pi] || 0; prev = null; before = ''; line.x0 = w;
        const push = (cl) => { if (!line.length) { cl.adv -= cl.lead; cl.lead = 0; } line.push(cl); w += cl.adv; };
        const all = o.squeeze ? chunks(para, o) : words(para); let fresh = true;
        for (const [wi, word] of all.entries()) {
          if (!line.length && !fresh && o.squeeze && !word.trim()) continue; // no line starts with the space of the one before
          fresh = false;
          const pieces = GAPS && o.real ? words(word) : [word];
          const cs = pieces.flatMap((w_, j) => (o.real && JOINS.length ? gather(w_, rng(mix(o.seed ^ 0x71, id + 977 * j)), join) : clusters(w_)).map((c, i) => ({ ...c, start: !i }))).map(c => {
            const r = rng(mix(o.seed, id++)), after = prev && !prev.marks.length && !prev.am;
            const twin = o.twins !== 0 && after && prev.base === c.base && !prev.twin && LETTER.test(c.base), kin = after && KIN.includes(prev.base + c.base), copy = twin && !c.marks.length && !c.am;
            let flow = o.real && REAL.ก && after && !twin && FLOW.test(prev.base.slice(-1)) && FLOW.test(c.base[0]) && isThai(prev.base[0]) === isThai(c.base[0]) && prev.strokes.length === 1 && (prev.chain || 0) < 3 && r.u() < (o.tie ?? (HABIT.tie ?? 0.6) * join);
            const th = o.real && learned.real && (isThai(c.base[0]) || REAL[c.base]), L = o.real && !th && !c.marks.length && !c.am && sample(c.base, r, v, P);
            const g = copy ? { strokes: prev.strokes, side: prev.side, adv: prev.nat, done: prev.done, thai: prev.thai } : L ? { ...L, side: sides(L.strokes), done: true } : th ? build(c, q => twin && q === c.base ? { strokes: prev.strokes, adv: prev.nat } : inst(q, r, P), r) : build(c), wd = keepWide(g.strokes, P), held = q => isThai(q[0]) ? learned.normal.gap * TH : EN.gap * LAT, free = GAPS && o.real, chance = () => 0.5 + (Math.min(1, Math.max(0, 0.5 + 0.5 * erf((P.a * P.n(3) * 0.35 + (1 - 0.06 * P.a) * r.n()) / 1.414))) - 0.5) * Math.min(1, v / 0.5), step = free && c.base === ' ' && prev ? f * Math.max(60, spread(prev.base !== ' ' && !isThai(before[0] || 'ก') ? GAPS.lowspace : GAPS.space, chance()) * (o.wordgap || 1) - held(before || 'ก')) * P.wide * (1 + 0.3 * sleepy * r.n()) : f * Math.max(60, (o.real && learned.normal && c.base === ' ' ? (learned.normal.word - learned.normal.gap) * TH / 0.88 * (o.wordgap || 1) : g.adv) * o.spacing + (c.base === ' ' ? 40 : free ? 0.3 * sleepy * S.gap : S.gap) * v * (0.2 * P.a * P.n(3) + P.b * r.n()) * (1 + sleepy)) * P.wide;
            let lead = 0, more = 0;
            if (free && prev && c.base !== ' ' && prev.base !== ' ' && prev.base !== '/') more = (white(prev.base.slice(-1), c.base[0], c.start, chance()) - held(prev.base)) * f * P.wide * o.spacing / 0.88;
            if (prev) {
              const pstep = prev.step + more;
              // smallest gap between the two shapes, over all heights; a rushed hand closes it
              const want = ((o.real && REAL.ก ? 12 : 45) * f + ink) * (1 - P.rush) + P.rush * (0.85 * ink + 0.08 * S.gap * v * r.n());
              const point = '.:'.includes(c.base) && /^[0-9]/.test(prev.base) || '.:'.includes(prev.base) && /^[0-9]/.test(c.base);
              let need = -1e6;
              for (let b = 0; b < 36; b++) need = Math.max(need, want + (point ? 48 : 0) - (pstep + f * (wd * g.side.L[b] - prev.wd * prev.side.R[b])));
              if (flow) { // closer than usual, and only where the pen can move on forward
                const close = Math.max(need - want + ink * (isThai(c.base[0]) ? 1.9 : 0.8), -0.8 * pstep), e = prev.strokes[0], q = g.strokes[0];
                const ahead = pstep + close + f * wd * q[0][0] - f * prev.wd * e[e.length - 1][0];
                flow = ahead > 25 && ahead < 0.75 * TH; if (flow) lead = close;
              }
              if (flow) ;
              else if ((twin || kin) && !free) lead = Math.max(need - want + ink + 35 * f, -0.8 * pstep);
              else lead = need > 0 ? need : need > -1e5 ? Math.max(P.rush * need, -0.8 * pstep) : 0;
              // The next letter tucks in under a flag (โ ไ ซ /): inside a word the white between two
              // letters stays under a third of the letter size, as on the real pages.
              const air = want - need, most = Math.max((230 + 80 * r.u()) * f, free ? more + (held(prev.base) + 90) * f : 0);
              if (o.real && REAL.ก && !flow && need > -1e5 && air + lead > most && prev.base !== ' ' && c.base !== ' ') lead = Math.max(most - air, -0.6 * pstep);
            }
            lead = Math.min(lead, 260) + more;
            // Room around a foreign word or a formula in Thai text, typed with a space or without one.
            if (o.terms && prev && c.base !== ' ') {
              const a = prev.base === ' ' ? before : prev.base, lat = q => /^[A-Za-z]/.test(q), th = q => isThai(q[0]);
              if (a && (lat(a) && th(c.base) || th(a) && lat(c.base))) lead += o.terms * (0.85 + 0.3 * r.u());
              else if (prev.base === ' ' && (lat(a) && /^[0-9]/.test(c.base) || /^[0-9]/.test(a) && lat(c.base))) lead += 0.6 * o.terms; // "BA 2" is not "BA2"
            }
            if (c.base !== ' ') before = c.base;
            const q = { ...g, ink: g.strokes.length ? (bx => (bx.x1 - bx.x0) * wd * f * k)(box(g.strokes)) : 0, nat: g.adv, r, step, wd, flow, chain: flow ? (prev.chain || 0) + 1 : 0, twin, copy, kin, base: c.base, marks: c.marks, am: c.am, lead: lead * k, adv: (step + lead) * k, space: c.base === ' ' };
            prev = q; return q;
          });
          const ww = cs.reduce((a, c) => a + c.adv, 0);
          // Paper with a margin to spare (o.over, mm): fill the line and run a little past its end; the last
          // word of a paragraph a little further (o.overLast), rather than stand alone on the next line.
          // o.squeeze says how much hurry may win back where the paper itself ends.
          const last = wi === all.length - 1, edge = W + (last ? o.overLast || o.over || 0 : o.over || 0);
          if (line.length && o.squeeze && cs.every(c => c.space)) { cs.forEach(push); continue; }
          // The last line there is (o.rows): nothing can go on to a next one, so all of the rest is kept and fitted at once.
          const end = o.rows && lines.length === o.rows - 1 && pi === t.split('\n').length - 1;
          if (end) {
            cs.forEach(push); line.edge = Math.max(line.edge || 0, edge);
            if (last && w > edge) { const plan = w - edge < (o.squeeze || 0) * 1.4 * W && squeezed(line, w - edge, Math.min(0.95, 0.25 + 5 * o.squeeze)); if (plan) line.tight = plan; else lines.push([]); }
            continue;
          }
          if (line.length && w + ww > edge) {
            if (cs.every(c => c.space)) continue;
            if (w + ww - edge < (o.squeeze || 0) * (last || / /.test(word) ? 1.4 : 1) * W) {
              const n = line.length, w0 = w; cs.forEach(push); const plan = squeezed(line, w - edge, Math.min(0.95, 0.25 + 5 * o.squeeze));
              if (plan) { line.tight = plan; line.edge = edge; lines.push(line); line = []; w = 0; continue; }
              line.length = n; w = w0;
            }
            if (ww <= W || w > W * 0.7) { lines.push(line); line = []; w = 0; }
          }
          line.edge = Math.max(line.edge || 0, edge);
          for (const c of cs) { if (line.length && w + c.adv > edge) { lines.push(line); line = []; w = 0; } push(c); }
        }
        if (line.length || !para.trim() || !o.squeeze) lines.push(line);
      }
      const per = Math.max(1, Math.floor((o.height - o.top - o.bottom) / o.leading) + 1), pages = [];
      const total = id || 1; let done = 0;
      lines.forEach((line, i) => {
        const p = Math.floor(i / per), y0 = o.top + (i % per) * o.leading, r = rng(mix(o.seed ^ 0x5bd1, i));
        const page = pages[p] || (pages[p] = []);
        let x = o.left + (line.x0 || 0) + r.n() * 0.6 * v, b = r.n() * S.base * v, tie = null, same = null, slope = (P.a * P.n(4) + P.b * r.n()) * S.drift * v, size = 0, sag = 0;
        const first = page.length; let beside = null;
        for (const [ci, c] of line.entries()) {
          // Running out of paper: in more and more of a hurry.
          const { g: gq, q: nq, h: rushed } = line.tight ? line.tight[ci] : { g: 1, q: 1, h: 0 }, hurry = Math.min(0.95, P.rush + rushed), grow = 1 + 0.3 * rushed * (1 - P.rush), thin = 1 - 0.32 * rushed * (1 - P.rush);
          // sleepiness deepens along the text and comes in waves
          const t = done++ / total, nod = sleepy * (0.45 + 0.4 * t + 0.35 * Math.sin(done / 9 + 6 * P.n(5)));
          if (!c.twin && !c.kin) b = 0.72 * b + 0.69 * S.base * v * (1 + 1.4 * nod) * c.r.n();
          if (!c.twin && !c.kin) size = 0.4 * size + 0.92 * P.b * S.size * v * c.r.n(); // neighbours in the notes: correlation 0.4
          sag += Math.max(0, nod) * c.adv * 0.05;
          const z = k * Math.exp(size + 0.5 * P.a * S.size * v * P.n(6)), y = y0 - b * k + slope * (x - o.left) + sag;
          const body = c.copy && same ? again(same, c.r) : lean(c.done ? c.strokes : vary(c.strokes, c.r, c.thai ? v * 0.5 : v, S, P), P, c.wd);
          if (!c.copy || !same) {
            if (hurry > 0 && !/^[.:]$/.test(c.base)) hasten(body, hurry);
            if (nod > 0.15 && !/^[.:]$/.test(c.base)) droop(body, nod, c.r);
          }
          same = body.map(s => s.map(p => p.slice()));
          const lsb = line.tight && body.length ? box(body).x0 : 0;
          const put = body.map(s => s.map(([a, d, w]) => [x + c.lead * gq + (lsb * gq + (a - lsb) * nq) * z * f, y - d * z * grow, Math.max(0.05, w * z * nib * thin)]));
          // A point stays a blot, clear of the figures beside it, in any mood: hurry flattens it and throws
          // the tail of the figure before it out over it, after the spacing was worked out.
          const dot = c.base === '.' || c.base === ':', near = line[ci - 1], number = near && (dot && /^[0-9]/.test(near.base) || (near.base === '.' || near.base === ':') && /^[0-9]/.test(c.base));
          if (dot) for (const st of put) { const q = box([st]); if (Math.max(q.x1 - q.x0, q.y1 - q.y0) < 0.075 * o.size) { const cx = (q.x0 + q.x1) / 2, cy = (q.y0 + q.y1) / 2, a = Math.max(0.015 * o.size, 0.25 * PEN * nib * k); st.forEach((p, i) => { p[0] = cx + a * Math.cos(i / 7); p[1] = cy + a * Math.sin(i / 7); p[2] = Math.max(p[2], PEN * nib * k); }); st.blot = true; } }
          if (number && beside) {
            const clear = 0.05 * o.size + PEN * nib * k, pts = put.flat(), old = beside.flat(), [spot, other] = dot ? [pts, old] : [old, pts], q = box([spot]), level = other.filter(p => p[1] > q.y0 - 0.1 * o.size && p[1] < q.y1 + 0.1 * o.size);
            const push = level.length ? dot ? Math.max(...level.map(p => p[0])) + clear - q.x0 : q.x1 + clear - Math.min(...level.map(p => p[0])) : 0;
            if (push > 0) { for (const st of put) for (const p of st) p[0] += push; x += push; }
          }
          beside = put;
          for (const st of put) st.thin = thin;
          // No pen lift: the end of one letter leads straight into the next. Often the two merge,
          // the tail of the first and the lead-in of the second giving way to one line.
          const plain = !c.marks.length && !c.am, e = tie && tie[tie.length - 1], q = put.length && put[0][0];
          if (e && q && c.flow && Math.hypot(q[0] - e[0], q[1] - e[1]) < 1.1 * TH * k) {
            const next = put.shift(), blend = c.r.u() < 0.6, n1 = tie.length, n2 = next.length;
            if (blend) { tie.length = Math.max(6, Math.round(n1 * (1 - 0.1 * c.r.u()))); next.splice(0, Math.min(n2 - 8, Math.round(n2 * (0.06 + 0.12 * c.r.u())))); }
            const a = tie[tie.length - 1], a0 = tie[Math.max(0, tie.length - 4)], b = next[0], b0 = next[Math.min(next.length - 1, 3)], d = Math.hypot(b[0] - a[0], b[1] - a[1]), u = (p, q) => { const l = Math.hypot(q[0] - p[0], q[1] - p[1]) || 1; return [(q[0] - p[0]) / l * d * 0.45, (q[1] - p[1]) / l * d * 0.45]; };
            const v1 = u(a0, a), v2 = u(b, b0); // leave and arrive in the direction the pen is moving
            for (let i = 1; i < 7; i++) { const t = i / 7, s = 1 - t, w = [s * s * s + 3 * s * s * t, 3 * s * s * t, t * t * t + 3 * s * t * t, 3 * s * t * t]; tie.push([w[0] * a[0] + w[1] * v1[0] + w[2] * b[0] - w[3] * v2[0], w[0] * a[1] + w[1] * v1[1] + w[2] * b[1] - w[3] * v2[1], a[2]]); }
            tie.push(...next);
          } else tie = null;
          page.push(...put);
          tie = plain ? (put.length === 1 ? put[0] : put.length ? null : tie) : null;
          x += line.tight ? Math.min(c.ink, c.adv) * nq + Math.max(0, c.adv - c.ink) * gq : c.adv;
        }
        if (o.squeeze) { // the real ink may stick out a little more than planned: never past the end allowed
          const own = page.slice(first), max = Math.max(...own.flat().map(p => p[0])), lim = o.left + (line.edge || W + (o.over || 0)) - 0.35, from = o.left + 0.35 * W;
          if (max > lim && lim > from) for (const st of own) for (const p of st) if (p[0] > from) p[0] = from + (p[0] - from) * (lim - from) / (max - from);
        }
      });
      const run = pages.map((p, i) => move(p, { ...o, line: PEN * nib * k }, P, rng(mix(o.seed ^ 0x3c6e, i))));
      return { pages: run.length ? run.map(q => q.strokes) : [[]], times: run.length ? run.map(q => q.time) : [0], missing, lines: lines.length, tight: lines.filter(l => l.tight).length };
    }
    // A paragraph that runs over several lines starts a little way in; short lines and numbered items do not.
    const indents = (text, o, first = true) => o.indent ? text.split('\n').map((p, i) => (i || first) && !/^\s*([0-9๐-๙]+[.)]|[-•*])/.test(p) && write(p, { ...o, indents: 0, height: 1e6 }).lines > 1 ? o.indent : 0) : 0;
    return { write, chunks, indents, sample: (c, r, v, P) => REAL[c] ? inst(c, r, P) : sample(c, r, v, P), examples: c => REAL[c] ? REAL[c].length : LC[SAME[c] || c] ? LC[SAME[c] || c].n : 0, PEN, glyphs: G, curve, shape, build, clusters, clean };
  }

  const erf = x => { const t = 1 / (1 + 0.3275911 * Math.abs(x)), y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x); return x < 0 ? -y : y; };
  const squeeze = (pen, fit = 0) => Math.min(1.45, Math.max(0.5, pen ** fit));

  // The same letter once more: about nine tenths alike.
  function again(strokes, r) {
    const a = 0.012 * r.n(), sx = 1 + 0.025 * r.n(), sy = 1 + 0.02 * r.n(), p = r.u() * 6, q = r.u() * 6, b = box(strokes), cx = (b.x0 + b.x1) / 2;
    return strokes.map(s => s.map(([x, y, w]) => { const X = (x - cx) * sx + 5 * Math.sin(y / 110 + p), Y = y * sy + 5 * Math.sin(x / 110 + q); return [cx + X - a * Y, Y + a * X, w]; }));
  }
  // A rushed hand throws the pen along the long parts and jerks it round the bends: find the
  // turning points, pull the path between them toward a straight line, so curves come to a
  // point, and let the last long throw run past its end.
  function hasten(strokes, rush) {
    const near = (s, q, lim) => { let j = -1, m = lim; s.forEach((p, i) => { const d = Math.hypot(p[0] - q[0], p[1] - q[1]); if (d < m) { m = d; j = i; } }); return j; };
    const keep = strokes.map((s, a) => strokes.flatMap((o, b) => a === b || !o.length ? [] : [near(s, o[0], 45), near(s, o[o.length - 1], 45)]).filter(i => i > 0));
    strokes.forEach((s, a) => {
      const n = s.length - 1; if (n < 7) return;
      const turn = new Set([0, n, ...keep[a]]), bb = box([s]), tol = Math.max(16, Math.min(62, 0.26 * (bb.x1 - bb.x0)));
      const split = (i, j) => {
        const [x, y] = s[i], dx = s[j][0] - x, dy = s[j][1] - y, L = Math.hypot(dx, dy); let m = 0, k = 0;
        for (let q = i + 1; q < j; q++) { const u = s[q][0] - x, v = s[q][1] - y, c = L < 1 ? 0 : Math.max(0, Math.min(1, (u * dx + v * dy) / L / L)), d = Math.hypot(u - c * dx, v - c * dy); if (d > m) { m = d; k = q; } }
        if (m > tol) { turn.add(k); split(i, k); split(k, j); }
      };
      const fixed = [...turn].sort((p, q) => p - q); for (let q = 1; q < fixed.length; q++) split(fixed[q - 1], fixed[q]);
      const V = [...turn].sort((p, q) => p - q), out = s.map(p => p.slice());
      for (let q = 1; q < V.length; q++) {
        const i = V[q - 1], j = V[q], L = [0]; for (let k = i + 1; k <= j; k++) L.push(L[k - i - 1] + Math.hypot(s[k][0] - s[k - 1][0], s[k][1] - s[k - 1][1]));
        for (let k = i + 1; k < j; k++) { const t = L[k - i] / (L[j - i] || 1), w = 0.72 * rush; for (const d of [0, 1]) out[k][d] = (1 - w) * s[k][d] + w * (s[i][d] + t * (s[j][d] - s[i][d])); }
      }
      const i = V[V.length - 2], ex = out[n][0] - out[i][0], ey = out[n][1] - out[i][1], len = Math.hypot(ex, ey);
      if (len > 260) for (let k = i + 1; k <= n; k++) { const t = ((k - i) / (n - i)) ** 2 * 0.1 * rush; out[k][0] += ex * t; out[k][1] += ey * t; }
      out.forEach((p, k) => s[k] = p);
    });
  }
  // A sleepy hand cuts corners, and now and then the pen slides on after the letter ends.
  function droop(strokes, nod, r) {
    for (const s of strokes) for (let q = Math.round(nod * 8); q > 0; q--) for (let i = 1, a = s[0]; i < s.length - 1; i++) { const p = s[i]; s[i] = [(a[0] + 2 * p[0] + s[i + 1][0]) / 4, (a[1] + 2 * p[1] + s[i + 1][1]) / 4, p[2]]; a = p; }
    const s = strokes[strokes.length - 1];
    if (s && s.length > 8 && r.u() < 0.3 * nod) { const [x, y, w] = s[s.length - 1], L = 90 + 160 * r.u(); for (let i = 1; i <= 8; i++) s.push([x + L * i / 8, y - L * 0.5 * (i / 8) ** 2, w * (1 - 0.06 * i)]); }
  }
  // Split strokes into runs of equal pen width, for canvas, SVG and PDF alike.
  function runs(strokes, q = 0.03) {
    const out = [];
    for (const s of strokes) {
      let cur = null;
      for (let i = 1; i < s.length; i++) {
        const w = Math.max(1, Math.round((s[i][2] + s[i - 1][2]) / 2 / q)) * q;
        if (!cur || cur.w !== w) out.push(cur = { w, p: [s[i - 1]] });
        cur.p.push(s[i]);
      }
    }
    return out;
  }
  // The pen as a mass moved by the hand. The hand means to follow a target r(t); the ink is
  // where the pen really goes, from the equation of motion solved in steps of DT:
  //   m a = m g_ff r'' + k (r - x) + c (r' - v) + F_tremor + F_noise + F_droop      (m = 1)
  // r(t) runs along the planned letter with lognormal pushes (kinematic theory of rapid
  // movement): distance s(t) = sum_i D_i Phi((ln(t - t_i) - mu) / sigma), one push from each
  // turning point to the next. Every push takes about the same time, so long lines need a
  // large acceleration, and the pen must brake to turn. Pen lifts are part of the motion:
  // speed carries over, so strokes end in a flick and may drag a hairline to the next one.
  const DT = 0.002, MU = -2.1, SIG = 0.32;
  const PHI = z => 1 / (1 + Math.exp(-1.6 * z - 0.07 * z ** 3));
  function move(strokes, o, P, r) {
    const rush = P.rush, sleepy = o.sleepy || 0, size = o.size, pace = (1 + 0.9 * sleepy) * (1 - 0.3 * P.g) * (1 - 0.45 * rush) * (1 + 0.15 * P.heat);
    const gap = Math.round((0.085 + 0.05 * rush) * pace / DT), step = gap * DT, X = [], Y = [], W = [], on = [], cuts = [];
    const K = Array.from({ length: Math.ceil(0.9 * pace / DT) }, (_, m) => m ? PHI((Math.log(m * DT / pace) - MU) / SIG) : 0); // one push, share of its distance done
    const put = (x, y, w, c) => { X.push(x); Y.push(y); W.push(w); on.push(c); };
    strokes.forEach((s, id) => {
      const n = s.length, L = [0], cut = [0];
      for (let i = 1; i < n; i++) L.push(L[i - 1] + Math.hypot(s[i][0] - s[i - 1][0], s[i][1] - s[i - 1][1]));
      const all = L[n - 1], q = Math.max(2, Math.round(n / 14));
      const bend = s.map((p, i) => { if (i < q || i >= n - q) return 0; const a = s[i - q], b = s[i + q], d = Math.atan2(b[1] - p[1], b[0] - p[0]) - Math.atan2(p[1] - a[1], p[0] - a[0]); return Math.abs(Math.atan2(Math.sin(d), Math.cos(d))); });
      for (let i = q; i < n - q; i++) if (bend[i] > 0.7 && i - cut[cut.length - 1] >= q && bend.slice(i - q, i + q + 1).every(b => b <= bend[i])) cut.push(i);
      cut.push(n - 1);
      if (X.length) { // lifted: travel to the next stroke
        const x0 = X[X.length - 1], y0 = Y[Y.length - 1], d = Math.hypot(s[0][0] - x0, s[0][1] - y0), m = Math.round((0.075 + 0.035 * Math.log(1 + d)) * pace / DT);
        const drag = s.blot || strokes[id - 1] && strokes[id - 1].blot ? 0 : d < 0.6 * size ? Math.round((0.008 + (0.034 * rush + 0.02 * sleepy) * r.u()) / DT) : 0, w0 = W[W.length - 1];
        for (let i = 1; i <= m; i++) { const u = i / m, e = u * u * u * (10 - 15 * u + 6 * u * u); put(x0 + e * (s[0][0] - x0), y0 + e * (s[0][1] - y0), w0, i <= drag ? id - 1 : -1); }
      }
      const D = cut.slice(1).map((c, i) => L[c] - L[cut[i]]), T = D.length * step + 0.3 * pace; let j = 0;
      const at = m => { let a = 0; for (let i = 0; i < D.length && i * gap < m; i++) a += D[i] * (K[m - i * gap] ?? 1); return a; };
      for (let m = 0, t = 0; t <= T; m++, t += DT) {
        const g = all > 0 ? Math.min(all, at(m)) : 0;
        while (j < n - 2 && L[j + 1] < g) j++;
        const a = s[j], b = s[Math.min(n - 1, j + 1)], u = Math.min(1, (g - L[j]) / ((L[j + 1] ?? L[j]) - L[j] || 1));
        put(a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1]), a[2] + u * (b[2] - a[2]), id);
        if (all > 0 ? g > 0.985 * all : t > 0.05) { put(s[n - 1][0], s[n - 1][1], b[2], id); break; }
      }
    });
    const N = X.length; if (!N) return { strokes: [], time: 0 };
    const soft = A => { for (let q = 0; q < 2; q++) { let a = 0; const B = A.slice(), h = 3; for (let i = -h; i <= h; i++) a += B[Math.min(N - 1, Math.max(0, i))]; for (let i = 0; i < N; i++) { A[i] = a / (2 * h + 1); a += B[Math.min(N - 1, i + h + 1)] - B[Math.max(0, i - h)]; } } };
    soft(X); soft(Y);
    const w = 2 * Math.PI * 9 * (1 - 0.35 * sleepy) * (1 + 0.15 * P.heat), k = w * w, c = 2 * 0.75 * w, ff = 0.95 - 0.1 * rush - 0.1 * sleepy;
    const shake = (o.shake || 0) * (1 + 0.5 * P.g) * 0.05 * size * k, droop = 0.02 * size * sleepy * k, ph = [11, 12, 13, 14, 15, 16].map(i => P.n(i) * 3);
    const force = o.force ?? 0.5, even = o.nib === 'even', load = (0.75 + 0.5 * force + 0.35 * P.heat) * (1 - 0.4 * rush), v0 = 45 * size / 9, thin = 0.3 * force + 0.45 * rush, out = strokes.map(() => []);
    const len = strokes.map(() => 0), seen = strokes.map(() => 0); for (const q of on) if (q >= 0) len[q]++;
    const rise = 0.02 / DT, fall = (0.02 + 0.05 * Math.max(rush, P.heat)) / DT;
    let x = X[0], y = Y[0], vx = 0, vy = 0, nx = 0, ny = 0;
    for (let i = 0; i < N; i++) {
      const a = Math.max(0, i - 1), b = Math.min(N - 1, i + 1), rx = (X[b] - X[a]) / (b - a || 1) / DT, ry = (Y[b] - Y[a]) / (b - a || 1) / DT;
      const ax = (X[b] - 2 * X[i] + X[a]) / DT / DT, ay = (Y[b] - 2 * Y[i] + Y[a]) / DT / DT, t = 2 * Math.PI * i * DT, e = shake * (0.7 + 0.3 * Math.sin(0.35 * t + ph[0]));
      const mag = 0.05 * Math.hypot(ax, ay); nx += 0.15 * (r.n() - nx); ny += 0.15 * (r.n() - ny); // the harder the push, the less exact
      const Fx = ff * ax + k * (X[i] - x) + c * (rx - vx) + e * (0.6 * Math.sin(8.3 * t + ph[1]) + 0.4 * Math.sin(10.9 * t + ph[2])) + mag * nx;
      const Fy = ff * ay + k * (Y[i] - y) + c * (ry - vy) + e * (0.6 * Math.sin(9.1 * t + ph[3]) + 0.4 * Math.sin(11.7 * t + ph[4])) + mag * ny + droop;
      vx += Fx * DT; vy += Fy * DT; x += vx * DT; y += vy * DT;
      const q = on[i]; if (q < 0) continue;
      const h = seen[q]++, left = len[q] - 1 - h; if (h % 3 && left) continue;
      const v = Math.hypot(vx, vy), press = Math.min(1, 0.7 + 0.3 * h / rise) * Math.min(1, 0.3 + 0.7 * left / fall) * (1 + 0.09 * P.heat * Math.sin(0.4 * i * DT + ph[5]));
      out[q].push([x, y, Math.max(0.05, even ? o.line * load * (strokes[q].thin || 1) : W[i] * load * press * (1 + 0.35 * thin - thin * v / (v + v0))), i * DT]);
    }
    // A point is set down and lifted: no trail to it or from it, and it keeps its place and roundness.
    strokes.forEach((s, q) => { if (s.blot && out[q].length) { const w = Math.max(...out[q].map(p => p[2])), t = out[q][0][3]; out[q] = s.map(p => [p[0], p[1], w, t]); } });
    return { strokes: out.filter(q => q.length > 1), time: N * DT };
  }
  const api = { Hand, runs, squeeze, NEAT, styleFrom, rng };
  if (typeof module !== 'undefined') module.exports = api; else root.Handwriting = api;
})(typeof self !== 'undefined' ? self : this);
