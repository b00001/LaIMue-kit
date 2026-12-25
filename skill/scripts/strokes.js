// Runs the handwriting engine. Job list on stdin, pen strokes in millimetres on stdout.
const fs = require('fs'), path = require('path'), A = path.join(__dirname, '..', 'assets');
const { Hand, runs, styleFrom } = require(path.join(A, 'hand.js')), read = f => JSON.parse(fs.readFileSync(path.join(A, f), 'utf8'));
const learned = { ...read('learned.json'), compounds: read('compounds.json') }, hand = Hand(read('strokes.json'), learned), style = styleFrom(learned.spread);
const MOOD = { normal: [.3, .04, .5, 0, 0], care: [0, 0, .6, 0, 0], rush: [.5, .05, .4, 0, .95], sleepy: [.5, .08, .25, .85, 0], shaky: [.3, .65, .5, 0, 0], press: [.75, .08, 1, 0, .15] };
const r3 = v => Math.round(v * 1000) / 1000;
const out = JSON.parse(fs.readFileSync(0, 'utf8')).map(j => {
  const [loose, shake, force, sleepy, rush] = MOOD[j.mood || 'normal'];
  const o = { vary: .6, spacing: .88, pen: .65, fit: .08, unity: .6, join: .6, terms: 260, real: true, nib: 'even', style, loose, shake, force, sleepy, rush, ...learned.settings, ...j, mood: 0 };
  o.indents = hand.indents(j.text, o, !j.on);
  let text = j.text, rest = '';
  if (j.room) { // as many whole words as go on j.room lines; the rest continues elsewhere
    const w = text.split('\n').flatMap((p, i) => [...(i ? ['\n'] : []), ...hand.chunks(p, o)]), fits = n => hand.write(w.slice(0, n).join('').trimEnd(), o).lines <= j.room;
    let a = 0, b = w.length;
    while (a < b) { const m = (a + b + 1) >> 1; if (fits(m)) a = m; else b = m - 1; }
    rest = w.slice(a).join(''); text = w.slice(0, a).join('').trimEnd();
    rest = rest.replace(/^ +/, ''); j.newline = rest.startsWith('\n'); rest = rest.trimStart();
  }
  const d = hand.write(text, o);
  return { rest, newline: !!j.newline, tight: d.tight, missing: d.missing, lines: d.lines, force, pages: d.pages.map(p => runs(p).map(u => ({ w: r3(u.w), p: u.p.map(q => [r3(q[0]), r3(q[1])]) }))) };
});
process.stdout.write(JSON.stringify(out));
