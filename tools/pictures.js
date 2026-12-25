// The little samples beside the choices on the settings pages, written by the real engine with each
// choice switched on. Uses an invented hand: a build made from tools/sample.py.
// node tools/pictures.js assets-folder template/pictures.json   (sizes in millimetres, true to life)
const fs = require('fs'), { Hand, styleFrom, runs } = require('../engine/hand.js'), R = f => JSON.parse(fs.readFileSync(`${process.argv[2]}/${f}`));
const L = R('learned.json'), COMP = JSON.parse(fs.readFileSync(__dirname + '/../engine/compounds.json')), hands = {}, INK = '#212b3d', BLUE = '#9ccbe0', RED = '#d98a8a';
const hand = h => hands[JSON.stringify(h)] ||= Hand(R('strokes.json'), { ...L, ...h, compounds: COMP, habits: { tie: 0, across: 0, ...(h.habits || {}) } });
const base = { vary: .6, spacing: .88, pen: .65, fit: .08, unity: .6, join: 0, terms: 260, real: true, nib: 'even', style: styleFrom(L.spread), loose: .3, shake: .04, force: .5, sleepy: 0, rush: 0, size: 5, leading: 8, left: 0, right: 0, top: 0, bottom: 0, width: 400, height: 4000, seed: 11 };
const MOOD = { normal: [.3, .04, .5, 0, 0], care: [0, 0, .6, 0, 0], rush: [.5, .05, .4, 0, .95], sleepy: [.5, .08, .25, .85, 0], shaky: [.3, .65, .5, 0, 0], press: [.75, .08, 1, 0, .15] };
const r2 = v => Math.round(v * 100) / 100;
// ink: strokes with the first line of writing on y = 0
const ink = (t, o = {}, h = {}, x = 0, y = 0, c = INK) => runs(hand(h).write(t, { ...base, ...o }).pages[0]).map(u => ({ c, w: r2(u.w), p: u.p.filter((_, i, a) => i % 2 === 0 || i === a.length - 1).map(q => [r2(q[0] + x), r2(q[1] + y)]) }));
const line = (x0, y0, x1, y1, c = BLUE, w = .2, d = 0) => ({ c, w, d, p: [[x0, y0], [x1, y1]] }), dots = (x0, x1, y) => line(x0, y, x1, y, '#6b7788', .3, 1);
const mood = m => { const [loose, shake, force, sleepy, rush] = MOOD[m]; return { loose, shake, force, sleepy, rush }; };
const P = {}, all = (k, V, f) => P[k] = V.map(f);
all('mood', Object.keys(MOOD), m => ink('น้ำใส', { ...mood(m), size: 6.6 }));
all('vary', [.25, .42, .6, .85, 1.15], vary => ink('กกกก', { vary, twins: 0, size: 7, unity: .3 }));
all('unity', [.3, .6, .85], unity => [0, 1].flatMap(i => ink('มานานมานาน', { unity, vary: 1.15, twins: 0, size: 5.6, seed: 40 + i }, {}, 0, i * 6.6)));
all('stretch', [.8, .9, 1, 1.1, 1.2], stretch => ink('กรด', { stretch, size: 7.5 }));
all('lean', [-.14, 0, .1, .22], lean => ink('กรด hat', { lean, size: 6.6 }));
const scaled = (test, k) => ({ real: Object.fromEntries(Object.entries(L.real).map(([c, I]) => [c, test(c) ? I.map(s => s.map(q => q.map(a => a.map(v => v * k)))) : I])) });
all('caps', [.88, 1, 1.12], k => ink('สาร NaCl', { size: 7 }, scaled(c => /^[A-Za-z]$/.test(c), k)));
all('small', [.5, .66, 0], k => ink('Nano Base', { size: 7 }, scaled(c => /^[acemnorsuvwxzgpqyi]$/.test(c), k ? k / .71 : 1)));
all('digits', [.88, 1, 1.12], k => ink('ข้อ 25', { size: 7 }, scaled(c => /^[0-9]$/.test(c), k)));
all('marks', [.4, 1, 1.7], k => ink('ที่นี้', { size: 7.4 }, { place: Object.fromEntries(Object.entries(L.place).map(([c, [x, y]]) => [c, [x, y * k * (k > 1 ? 1.5 : 1)]])) }));
all('tie', [0, null, .35, .8], t => t === null ? [] : ink('hum มานา', { tie: t === .35 ? .5 : t ? 1 : 0, size: 6.2, seed: 5 }));
const go = pat => [...pat].flatMap((j, i) => ink('การ', { tie: +j, size: 5.6, seed: 3 + i * (1 - j) }, {}, i * 9.6));
P.join = ['000', '010', '110', '111'].map(go);
all('twins', [1, 0], twins => ink('กก ll งง', { twins, size: 7, vary: .85 }));
P.across = ['00', '10', '11'].map(p => [...p].flatMap((a, i) => ink('เป็น', { size: 7, seed: 21 + i }, { habits: { tie: 0, across: +a ? 1 : 0 } }, i * 14)));
all('spacing', [.76, .82, .88, .96, 1.06], spacing => ink('ทดลอง', { spacing, size: 5.8 }));
all('wordgap', [.75, 1, 1.3, 1.6], wordgap => ink('มา กิน น้ำ', { wordgap, size: 5.6 }));
all('terms', [0, 140, 260, 420], terms => ink('ใส่ KCl แล้ว', { terms, size: 5.6 }));
all('color', ['#000347', '#1d3fbb', '#17181c', '#c5202e', '#55565c'], c => ink('น้ำใส', { size: 7 }, {}, 0, 0, c));
all('pen', [.65, .82, 1, 1.25, 1.6], k => ink('กรด', { size: 7, pen: .65 * k }));
all('nib', ['even', 'ball'], nib => ink('ลายมือ', { size: 9, nib, force: .8, pen: .75 }));
const sheet = f => [line(0, -5.5, 24, -5.5), line(24, -5.5, 24, 6), line(24, 6, 0, 6), line(0, 6, 0, -5.5), ...f, ...ink('มานาน', { size: 4 }, {}, 4, -.8), ...ink('ลงมา', { size: 4 }, {}, 4, 4.2)];
P.paper = [sheet([line(0, 0, 24, 0), line(0, 5, 24, 5), line(3, -5.5, 3, 6, RED)]), sheet([...[4, 8, 12, 16, 20].map(x => line(x, -5.5, x, 6)), ...[-3, 1, 5].map(y => line(0, y, 24, y))]), sheet([])];
all('leading', [6, 7, 8, 9, 10, 12], d => [line(0, 0, 19, 0), line(0, d, 19, d), ...ink('มานาน', { size: 4.6 }, {}, 1, -.7), ...ink('ลงมา', { size: 4.6 }, {}, 1, d - .7)]);
all('size', [4, 5, 6, 7, 8, 10], size => ink('กิน', { size }));
all('lift', [.5, 1, 1.5], k => [line(0, 0, 34, 0), ...ink('น้ำใสมาก', { size: 6 }, {}, 1, -.84 * k)]);
all('indent', [0, 5, 9, 15, 20], d => [line(0, -4, 0, 7.5, RED), ...ink('มา', { size: 4.6 }, {}, d + .6), ...ink('ฝนตกหนัก', { size: 4.6 }, {}, .6, 6.4)]);
all('over', [0, 3, 7, 12], d => { const s = ink('มานาน', { size: 5.6 }), w = Math.max(...s.flatMap(u => u.p.map(p => p[0]))), e = 20; return [dots(0, e, .9), ...s.map(u => ({ ...u, p: u.p.map(p => [r2(p[0] + e + d - w), p[1]]) }))]; });
// each as long a line as that choice can still take in
P.squeeze = [1e-6, .04, .09, .14].map((q, i) => { const t = 'น้ำใส KCl 25', o = { size: 5.2, seed: 8, squeeze: q, over: .001, units: 1 }, nat = Math.max(...ink(t, { size: 5.2, seed: 8 }).flatMap(u => u.p.map(p => p[0]))); let cut = .25;
  while (i && hand({}).write(t, { ...base, ...o, width: nat * (1 - cut) }).lines > 1) cut -= .004; const W = nat * (1 - (i ? cut : .06)); if (i) console.log('squeeze', q, 'takes in', (cut * 100).toFixed(1) + '%');
  return [line(W, -5, W, i ? 1.5 : 8.5, RED), ...ink(t, { ...o, width: W, leading: 7 })]; });
P.links = [['น้ำ และ', 'กรด'], ['น้ำ', 'และ กรด']].map(T => T.flatMap((t, i) => ink(t, { size: 5.6 }, {}, 0, i * 6.8)));
P.units = [['อุ่นที่', '25 °C'], ['อุ่นที่ 25', '°C']].map(T => T.flatMap((t, i) => ink(t, { size: 5.6 }, {}, 0, i * 6.8)));
P.align = [12, 1].map(x => [dots(0, 34, .9), ...ink('7.00', { size: 6.4 }, {}, x)]);
P.each = [ink('ก', { size: 6 }), ink('ก', { size: 7.4 }), ink('ก', { size: 4.8 })];
fs.writeFileSync(process.argv[3], JSON.stringify(P)); console.log(Object.keys(P).length, 'questions with pictures,', (fs.statSync(process.argv[3]).size / 1024 | 0) + ' KB');
