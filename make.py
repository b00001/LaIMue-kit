#!/usr/bin/env python3
"""Turn a filled writing sheet into your own handwriting font, web page and Claude skill.

  python3 make.py filled.pdf --name "My Hand"
  python3 make.py filled.pdf --name "My Hand" --settings build/settings.json      after changing that file
  python3 make.py filled.pdf --set color=#1d3fbb --set size=7

Several files are fine (one per part of the sheet), pages may be missing and boxes may be empty.
"""
import argparse, json, re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / 'tools'))
THAI = 'กขคฆงจฉชซฌญฎฏฐฑฒณดตถทธนบปผฝพฟภมยรลวศษสหฬอฮะาเแโใไัิีึืุู็่้์'


def dump(p, o): p.write_text(json.dumps(o, ensure_ascii=False, separators=(',', ':')), encoding='utf8')


def node(*a):
    exe = shutil.which('node') or sys.exit('Node.js is needed for this step: https://nodejs.org')
    r = subprocess.run([exe, *map(str, a)], capture_output=True, text=True, encoding='utf8')
    if r.returncode: sys.exit('This step failed:\n' + r.stderr[-1500:])
    return r.stdout


def wishes(settings, ticked, a):
    """Usual choices, then the ticked pages, then a settings file, then --set."""
    like = {**settings.defaults(), **ticked}; right = {q[0]: [v for _, v in q[3]] for _, S in settings.PAGES for _, Q in S for q in Q}
    if a.settings:
        try: more = json.loads(Path(a.settings).read_text(encoding='utf8'))
        except (OSError, ValueError) as e: sys.exit(f'Cannot read {a.settings}: {e}')
        like.update(more)
    for s in a.set:
        k, _, v = s.partition('=')
        try: like[k] = json.loads('0' + v if v.startswith('.') else v.replace('-.', '-0.', 1))
        except ValueError: like[k] = v.split('+') if k == 'make' else v
    for k, v in like.items():
        if k not in settings.defaults(): sys.exit(f'Unknown setting "{k}". Known: ' + ', '.join(settings.defaults()))
        if k in ('bigger', 'smaller', 'leave_out'): like[k] = str(v)
        elif k == 'color': re.fullmatch('#[0-9a-fA-F]{6}', str(v)) or sys.exit('color must look like #1d3fbb')
        elif k == 'versions' and v not in right[k] or isinstance(right[k][0], str) and not set(v if isinstance(v, list) else [v]) <= set(right[k]): sys.exit(f'{k} must be one of: ' + ', '.join(map(str, right[k])))
        elif not isinstance(right[k][0], str):
            n = [x for x in right[k] if x is not None]
            if v is not None and (isinstance(v, (str, bool, list)) or not min(n) - .3 * abs(min(n)) - 1e-9 <= v <= max(n) * 1.5): sys.exit(f'{k} must be a number from {min(n)} to {max(n)}')
    return like


def words(settings, like):
    """The writer's choices in words, for the skill."""
    label = {q[0]: {repr(v): t for t, v in q[3]} for _, S in settings.PAGES for _, Q in S for q in Q}; say = lambda k: label[k].get(repr(like[k]), like[k])
    paper = dict(lined='ruled', grid='squared', plain='blank')[like['paper']]
    return f"mood `{like['mood']}`, ink `{like['color']}`, {like['size']} mm letters, {like['leading']} mm lines, {paper} A4, {like['format'].upper()}"


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('pdf', nargs='+'); a.add_argument('--name', default='My Hand'); a.add_argument('--out', default='build'); a.add_argument('--settings', help='a settings.json to use in place of the ticked pages'); a.add_argument('--set', action='append', default=[], metavar='KEY=VALUE'); a.add_argument('--no-font', action='store_true', help='skip the font, the slow part'); a = a.parse_args()
    for f in a.pdf:
        if not Path(f).is_file(): sys.exit(f'No such file: {f}')
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,30}", a.name): sys.exit('Use up to 31 English letters, digits and spaces for --name; font menus need that.')
    try: import read, settings
    except ImportError as e: sys.exit(f'Missing Python package ({e.name}). Run: pip install -r requirements.txt')
    out, slug = Path(a.out), re.sub(r'[^a-z0-9]+', '-', a.name.lower()).strip('-'); file = a.name.replace(' ', ''); out.mkdir(parents=True, exist_ok=True)

    print('1/4 reading the sheet'); got, pages, note = read.read(a.pdf, HERE / 'template/sheet.json'); letters, m = got['letters'], got['measure']; like = wishes(settings, got['like'], a)
    one = {c: v for c, v in letters.items() if len(c) == 1}; strokes, learned = read.assets(letters, m, like); read.check(letters, out / 'check.png')
    print(f'    sheet pages {", ".join(map(str, pages))}: {len(one)} characters, {len(letters) - len(one)} words, {sum(map(len, letters.values()))} examples')
    for n in note: print('    note:', n)
    usual = settings.defaults(); mine = {k: v for k, v in like.items() if v != usual[k]}; print('    your choices:', ', '.join(f'{k} = {"+".join(v) if isinstance(v, list) else v}' for k, v in mine.items()) or 'all as usual')
    (out / 'settings.json').write_text(json.dumps(like, ensure_ascii=False, indent=1), encoding='utf8'); learned['like']['versions'] = like['versions']
    gone = [c for c in THAI if c not in one and any('ก' <= k <= 'ฮ' for k in one)]; latin = [c for c in map(chr, [*range(65, 91), *range(97, 123), *range(48, 58)]) if c not in one]
    if gone or latin: print('    not written, so left out:', ' '.join(gone + latin))
    if m['odd']: print('    set aside, unlike the other examples:', ' '.join(sorted(set(m['odd']))))
    learned['compounds'] = json.loads((HERE / 'engine/compounds.json').read_text(encoding='utf8'))

    print('2/4 web page'); data = json.dumps(dict(strokes=strokes, learned=learned), ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    page = (HERE / 'engine/page.html').read_text(encoding='utf8').replace('__NAME__', a.name).replace('__ENGINE__', (HERE / 'engine/hand.js').read_text(encoding='utf8').replace('</', '<\\/')).replace('__DATA__', data)
    if 'page' in like['make']: (out / f'{file}.html').write_text(page, encoding='utf8')

    print('3/4 skill'); comp = learned.pop('compounds')
    if 'skill' in like['make']:
      with zipfile.ZipFile(out / f'{slug}.skill', 'w', zipfile.ZIP_DEFLATED) as z:
          z.writestr(f'{slug}/SKILL.md', (HERE / 'skill/SKILL.md').read_text(encoding='utf8').replace('__SLUG__', slug).replace('__DEFAULTS__', words(settings, like)).replace('__FORMAT__', like['format']))
          for n in ('handwrite.py', 'strokes.js'): z.write(HERE / 'skill/scripts' / n, f'{slug}/scripts/{n}')
          z.write(HERE / 'engine/hand.js', f'{slug}/assets/hand.js')
          for n, o in (('strokes', strokes), ('learned', learned), ('compounds', comp)): z.writestr(f'{slug}/assets/{n}.json', json.dumps(o, ensure_ascii=False, separators=(',', ':')))

    if a.no_font or 'font' not in like['make']: print('4/4 font skipped')
    else:
        print('4/4 font, a few minutes')
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); dump(t / 'strokes.json', strokes); dump(t / 'learned.json', learned); node(HERE / 'tools/glyphs.js', t, HERE / 'engine/pairs.json', t / 'glyphs.json')
            r = subprocess.run([sys.executable, str(HERE / 'tools/font.py'), str(t / 'glyphs.json'), str(out / f'{file}.ttf'), a.name], capture_output=True, text=True)
            if r.returncode: sys.exit('The font could not be built:\n' + r.stderr[-1500:])
    print('\nDone. Look at check.png first: every letter as it was read.'); [print('  ', p) for p in sorted(out.iterdir()) if p.name.startswith((file, slug, 'check'))]


if __name__ == '__main__': main()
