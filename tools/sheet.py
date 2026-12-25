"""The writing sheets: A4, one box per letter, light blue so that the boxes drop out of a scan.

Every sheet starts with four settings pages to tick. Three sizes: the 10-page sheet starts with the 5 pages of the small one, the 20-page sheet with the
10 pages of that, so a writer can begin small and go on later. Any box may stay empty.

python3 tools/sheet.py template [Thai font for the labels]
"""
import html, json, os, sys
import pymupdf
import settings

INK, SOFT, BOX, LINE, TINT = (.13, .17, .24), (.42, .47, .55), (.72, .86, .93), (.45, .72, .86), (.95, .98, .995)
W, H, M = 595, 842, 34
UP, LOW = 'ัิีึื็่้๊๋์ํ', 'ุู'
P1 = 'กขฃคฅฆงจฉชซฌญฎฏฐฑฒณดตถทธนบปผฝพฟภมยรลวศษสหฬอฮ'
P2 = 'ะาเแโใไๆฯฤ' + UP + LOW + '0123456789' + '๐๑๒๓๔๕๖๗๘๙'
P3 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
P4 = '.,:;!?\'"()[]/\\+-=<>%&*#@_~^°฿→±|'
GO = ['การ', 'ที่', 'และ', 'ให้', 'มี', 'หรือ', 'ความ', 'ได้', 'the', 'ing', 'and', 'tion']
GO2 = ['ว่า', 'กับ', 'ต้อง', 'อยู่', 'จะ', 'นี้', 'ไป', 'มา', 'of', 'to', 'is', 'er']
STACK = 'เป็น ปี ป้า ปั้น ฝึก ฝั่ง ฝ้า ฟ้า ฟัน ผึ้ง ถึง ซื้อ ชื่อ เมื่อ เพื่อ เครื่อง รู้ ผู้ ดู ลุ่ม ก็ เห็น เล็ก น้ำ ทำ คำ ช้ำ สั้น ขึ้น ครั้ง ต้น ด้วย ใช้ ไม่ แล้ว นิ้ว กิ่ง โต๊ะ จ๋า'.split()
WORDS = [w.split() for w in (
    'ของ เป็นคน ใน จาก ไม่มี คน วัน งาน บ้าน เวลา ทาง เรา เขา ฉัน นัก ผล ค่า ข้อ แบบ อย่าง อะไร เรื่อง ใหม่ มาก น้อย ก่อน หลัง แต่ เพราะ ถ้า โดย ซึ่ง ตาม ระหว่าง ทุก บาง กัน เอง แล้วก็',
    'เรียน ครู ห้อง หนังสือ อ่าน เขียน คิด ถาม ตอบ สอบ จำ สรุป บทที่ หน้า ตัวอย่าง คำนวณ ทดลอง สาร น้ำหนัก กรด เบส เกลือ แรง พลังงาน ค่าเฉลี่ย เท่ากับ มากกว่า น้อยกว่า สมการ กราฟ ตาราง รูปที่ แสดง วิธีทำ ดังนั้น เนื่องจาก ประเทศ สังคม ภาษา',
    'สวัสดี ขอบคุณ ครับ ค่ะ นะ วันนี้ พรุ่งนี้ เมื่อวาน อาหาร ร้าน ซื้อของ เงิน บาท เพื่อน พ่อ แม่ พี่ น้อง รัก ชอบ ดี สวย ร้อน เย็น ฝน เดิน กิน นอน ดูแล โทร ส่ง รอ เสร็จ แก้ไข นัด ประชุม เช้า เที่ยง กลับ',
    'that with this have from what when your which their about would there other these water first could people after study where because between answer number example energy hello thank please not you for are was all but can')]
SCI = 'NaOH HCl H2O H2SO4 CO2 O2 CaCO3 NH3 pH DNA mL cm mm km/h m/s kg mol °C 25% x2 sin cos log F=ma E=mc 3.14 0.05 100 2569 10:30 1/2 (1) No. vs. etc. A4 x+y x=5'.split()
TEXTS = [
    ['ผู้ใหญ่ซื้อขนมฝากเพื่อน ณ ตลาดฟ้าใส', 'ธงชาติ ศิษย์เฒ่า ภาษาจุฬา ปฏิบัติ รัฐ มณฑล', 'ฉันฆ่าเวลาอ่านหนังสือ ก็ดี สัตว์ป่า ทำงาน ซ้ำ', 'กรรม ธรรม สรร ถนน วนนี้ ผลลัพธ์ บบ งง ออ',
     'the quick brown fox jumps over the lazy dog', 'Book 10 pages, will happen in week 25', 'เติม NaOH 2.5 mL ที่อุณหภูมิ 25 °C แล้วรอ 10 นาที', 'น้ำใส ฟ้ากว้าง ลมพัดเย็น อาหารอร่อยมาก'],
    ['วันนี้อากาศดี เราจึงเดินไปโรงเรียนด้วยกัน', 'ครูให้การบ้านวิชาเคมี บทที่ 3 ข้อ 1 ถึง 5', 'ถ้าฝนตกหนัก รถจะติดนานกว่าปกติ', 'เด็กชายฐิติ ณ เชียงใหม่ เก็บดอกไม้ริมทาง',
     'Pack my box with five dozen liquor jugs', 'She said hello, then smiled and left', 'ความเข้มข้น 0.5 mol/L ปริมาตร 100 mL', 'ปูม้าฝูงใหญ่ ว่ายผ่านแนวปะการังอย่างช้าๆ'],
    ['สมุดเล่มนี้จดไว้อ่านก่อนสอบปลายภาค', 'พ่อค้าผักยิ้มให้ลูกค้าทุกคนที่แวะมา', 'เมฆครึ้มแต่เช้า คาดว่าบ่ายนี้ฝนจะตก', 'ญาติผู้ใหญ่เล่าเรื่องเมืองเก่าให้ฟัง',
     'เครื่องบินลำสุดท้ายออกเวลาสี่ทุ่มครึ่ง', 'หมอแนะนำให้ดื่มน้ำมากๆ และพักผ่อน', 'กฎข้อที่สองกล่าวว่า แรงเท่ากับมวลคูณความเร่ง', 'เรือใบสีขาวแล่นออกจากฝั่งไปไกลลิบ'],
    ['How vexingly quick daft zebras jump', 'Please write the answer in the box below', 'Energy is neither created nor destroyed', 'My little sister collects yellow shells',
     'F = ma = 25 x 9.81 = 245.25 N', 'ละลาย KCl 74.56 g ในน้ำกลั่น 1000 mL', 'pH = -log[H+] = 3 แสดงว่าเป็นกรด', 'อัตราเร็วเฉลี่ย 60 km/h ใช้เวลา 2.5 ชั่วโมง']]
SKIP = set('ฃฅ๐๑๒๓๔๕๖๗๘๙\\<>*#@_~^฿→±|')      # rarely needed: may be left empty


def wrap(t, n):
    """Thai text in lines of about n letters, cut at spaces only."""
    out = ['']
    for w in t.split():
        if out[-1] and sum(c not in UP + LOW for c in out[-1] + w) > n: out.append('')
        out[-1] = (out[-1] + ' ' + w).strip()
    return out


class Sheet:
    def __init__(s, font, of):
        s.of = of; s.pics = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'template', 'pictures.json'))); s.d, s.font, s.boxes, s.lines, s.ticks = pymupdf.open(), font, [], [], []
        s.arc = pymupdf.Archive(os.path.dirname(font)); f = s.f = pymupdf.Font(fontfile=font); s.up = .5 + (f.ascender + f.descender) / 2      # where the baseline falls in a line of height 1

    def text(s, x, y, t, size, color=INK, right=False, mid=False):
        """Text with its baseline at y, shaped properly so that Thai tone marks sit where they should."""
        w = 520; a = x - (w if right else w / 2 if mid else 0); c = '#' + ''.join(f'{round(v * 255):02x}' for v in color)
        css = f"@font-face{{font-family:H;src:url({os.path.basename(s.font)})}} *{{font-family:H;font-size:{size}px;color:{c};line-height:1;margin:0;white-space:nowrap;text-align:{'right' if right else 'center' if mid else 'left'}}}"
        s.p.insert_htmlbox((a, y - size * (s.up + 1), a + w, y + size * 2), f'<div style="padding-top:{size}px">{html.escape(t)}</div>', css=css, archive=s.arc, scale_low=1)[0] >= 0 or sys.exit('does not fit: ' + t)

    def page(s, title, note, n=None):
        side = f'{n - 20}/{settings.N}' if n else f'{len(s.d) - settings.N + 1}/{s.of}'; n = s.n = n or len(s.d) - settings.N + 1      # 21 and up are the settings, 1-20 the writing
        s.p = s.d.new_page(width=W, height=H); q = s.p.new_shape()
        for x, y in ((14, 14), (W - 24, 14), (14, H - 24), (W - 24, H - 24)): q.draw_rect((x, y, x + 10, y + 10))      # corners, to straighten a scan
        q.finish(fill=INK, color=INK, width=0)
        for i in range(5): q.draw_circle((W / 2 + (i - 2) * 13, H - 19), 3.4); q.finish(color=INK, fill=INK if n >> (4 - i) & 1 else (1, 1, 1), width=.8)      # the page number in binary, for the reader
        q.commit(overlay=False); s.text(M, 38, title, 19); s.text(M, 55, note, 10.5, SOFT); s.text(W - M, 38, side, 13, SOFT, right=True); s.text(W - 32, H - 16, f'laimue-{n:02d}', 6, SOFT, right=True)

    def help(s):
        q = s.p.new_shape(); x, y = 436, 16      # how a letter sits: on the solid line, up to the dashed one
        q.draw_rect((x, y, x + 34, y + 40)); q.finish(color=BOX, width=.8); q.draw_line((x + 3, y + 29), (x + 31, y + 29)); q.finish(color=LINE, width=.9); q.draw_line((x + 3, y + 15), (x + 31, y + 15)); q.finish(color=BOX, width=.8, dashes='[2 2] 0')
        for a, c in ((y + 29, LINE), (y + 15, BOX)): q.draw_line((x + 35, a), (x + 41, a)); q.finish(color=c, width=.7)
        q.draw_circle((x + 45, y + 3), 1.9); q.finish(color=LINE, fill=LINE, width=0); q.commit()
        s.text(x + 17, y + 28.5, 'ก', 21, mid=True); s.text(x + 43, y + 31.5, 'นั่งบนเส้นนี้', 8, SOFT); s.text(x + 43, y + 17.5, 'สูงถึงเส้นนี้', 8, SOFT); s.text(x + 50, y + 5.8, 'ข้ามได้', 8, SOFT)

    def wide(s, t, size): return s.f.text_length(t, size)

    def tick(s, q, x, y, a, key, v):
        q.draw_rect((x, y, x + a, y + a)); q.finish(color=LINE, fill=(1, 1, 1), width=.9); s.ticks.append(dict(p=s.n, key=key, v=v, r=[round(t, 1) for t in (x, y, x + a, y + a)]))

    def sample(s, q, strokes, x, y):
        """A picture from pictures.json, true to size, its writing line at y."""
        mm = 72 / 25.4
        for u in strokes:
            P = [(x + a * mm, y + b * mm) for a, b in u['p']]; q.draw_polyline(P) if len(P) > 1 else q.draw_line(P[0], P[0])
            q.finish(color=tuple(int(u['c'][i:i + 2], 16) / 255 for i in (1, 3, 5)), width=u['w'] * mm, lineCap=1, lineJoin=1, closePath=False, dashes='[0 2.6] 0' if u.get('d') else None)

    def choose(s, sections, y=70, air=10):
        q = s.p.new_shape(); mm = 72 / 25.4; s.air = air
        for name, Q in sections:
            q.draw_rect((M, y, W - M, y + 15)); q.finish(fill=TINT, color=TINT, width=0); s.text(M + 7, y + 11.2, name, 11); y += 17
            for key, ask, hint, opts, d in Q:
                pics = s.pics.get(key); say = settings.SAY.get(key); x0 = 172; w = (W - M - x0) / len(opts)
                up = max([-b for P in pics for u in P for _, b in u['p']], default=0) * mm if pics else 0; down = max([b for P in pics for u in P for _, b in u['p']], default=0) * mm if pics else 0
                row = max(46, 20 + up + down + s.air) if pics else 40
                for j, l in enumerate(wrap(ask, 30)): s.text(M + 5, y + 13.5 + j * 12, l, 10.2)
                for j2, l in enumerate(wrap(hint, 34) if hint else []): s.text(M + 5, y + 14.5 + (j + 1) * 12 + j2 * 9.5 - 2, l, 7.6, SOFT)
                for i, (label, _) in enumerate(opts):
                    x = x0 + i * w; s.tick(q, x, y + 4, 11, key, i); label, _, mm_ = label.partition('|'); z = 9.4 if len(label) * 4.6 < w - 18 - 20 * bool(mm_) else 8; s.text(x + 15, y + 13, label, z, INK if i == d else SOFT)
                    if mm_: s.text(x + 17 + s.wide(label, z), y + 13, mm_, 6.6, LINE)
                    if i == d: q.draw_circle((x - 4, y + 9.5), 1.6); q.finish(color=LINE, fill=LINE, width=0)
                    if say and say[i]: s.text(x, y + 28, say[i], 8, SOFT)
                    elif pics and pics[i]: s.sample(q, pics[i], x + .5, y + 21 + up)
                y += row; q.draw_line((M, y - 1), (W - M, y - 1)); q.finish(color=(.90, .94, .97), width=.5)
            y += 4
        assert y < H - 26, f'settings page too long: {y}'; q.commit(overlay=False)

    def legend(s):
        q = s.p.new_shape(); x = 300
        for t, i in (('ปกติ', 0), ('+  ใหญ่ขึ้น', 1), ('−  เล็กลง', 2), ('×  ไม่เอาตัวนี้', None)):
            if i is not None: s.sample(q, s.pics['each'][i], x, 52)
            s.text(x + (13 if i is not None else 0), 52, t, 9, SOFT); x += 62 if i != 0 else 48
        q.commit(overlay=False)

    def each(s, y0=74, cols=12):
        q = s.p.new_shape(); cw = (W - 2 * M) / cols; ch = 55.5
        for i, c in enumerate(settings.EACH):
            x, y = M + i % cols * cw, y0 + i // cols * ch; q.draw_rect((x + 1, y + 1, x + cw - 1, y + ch - 3)); q.finish(color=BOX, width=.6)
            s.text(x + cw / 2, y + 27, ('ก' if c in UP + LOW else '') + c, 16, mid=True)
            for k, key in enumerate(('bigger', 'smaller', 'leave_out')): s.tick(q, x + 4.2 + k * 12.6, y + 38, 10, key, c); s.text(x + 9.2 + k * 12.6, y + 45.8, '+−×'[k], 8, (.62, .74, .84), mid=True)
        q.commit(overlay=False)

    def groups(s, chars, cols, times, y0, step, body, size):
        q = s.p.new_shape(); gap = 12; cw = (W - 2 * M - gap * (cols - 1)) / cols; lab = 27; bw = (cw - lab) / times; h = step - 5
        for i, c in enumerate(chars):
            x = M + (i // -(-len(chars) // cols)) * (cw + gap); y = y0 + (i % -(-len(chars) // cols)) * step; base = y + h * (.70 if body < 16 else .72)
            q.draw_rect((x, y, x + lab, y + h)); q.finish(color=BOX, fill=TINT, width=.6)
            s.text(x + lab / 2, base, ('ก' if c in UP + LOW else '') + c, size, INK if c not in SKIP else SOFT, mid=True)
            if c in SKIP: q.draw_circle((x + 4.5, y + 4.5), 1.6); q.finish(color=LINE, fill=LINE, width=0)
            for k in range(times):
                a = x + lab + k * bw; q.draw_rect((a, y, a + bw, y + h)); q.finish(color=BOX, width=.6)
                q.draw_line((a + 2, base), (a + bw - 2, base)); q.finish(color=LINE, width=.7)
                q.draw_line((a + 2, base - body), (a + bw - 2, base - body)); q.finish(color=BOX, width=.6, dashes='[2 2] 0')
                if c in UP + LOW: s.text(a + bw / 2, base, 'ก', 17, (.80, .84, .88), mid=True)
                s.boxes.append(dict(p=s.n, c=c, r=[round(v, 1) for v in (a, y, a + bw, y + h)], base=round(base, 1)))
        q.commit(overlay=False)

    def words_(s, words, y0, step, times, lab=40):
        """Words and syllables: wider boxes, only the line to sit on."""
        q = s.p.new_shape(); cw = (W - 2 * M - 24) / 3; rows = -(-len(words) // 3); assert y0 + rows * step < H - 28, 'too many words for one page'; h = step - 5
        for i, c in enumerate(words):
            x = M + (i // rows) * (cw + 12); y = y0 + (i % rows) * step; base = y + h * .70; bw = (cw - lab) / times
            q.draw_rect((x, y, x + lab, y + h)); q.finish(color=BOX, fill=TINT, width=.6); s.text(x + lab / 2, base, c, min(13, 72 / max(4, len(c) - sum(m in UP + LOW for m in c))), mid=True)
            for k in range(times):
                a = x + lab + k * bw; q.draw_rect((a, y, a + bw, y + h)); q.finish(color=BOX, width=.6); q.draw_line((a + 3, base), (a + bw - 3, base)); q.finish(color=LINE, width=.7)
                s.boxes.append(dict(p=s.n, c=c, r=[round(v, 1) for v in (a, y, a + bw, y + h)], base=round(base, 1)))
        q.commit(overlay=False)

    def together(s, words, y0):
        s.text(M, y0, 'คำที่มือเขียนรวดเดียว', 14); s.text(M, y0 + 15, 'เขียนแบบที่มือถนัด ติดกันหรือไม่ยกปากกาก็ได้', 10.5, SOFT); s.words_(words, y0 + 26, 56, 2)

    def copy(s, texts, y0=86, step=90):
        q = s.p.new_shape()
        for i, t in enumerate(texts):
            y = y0 + i * step; s.text(M, y, f'{i + 1}', 10.5, LINE); s.text(M + 16, y, t, 12, SOFT)
            for g in (y + 32, y + 62): q.draw_line((M, g), (W - M, g)); q.finish(color=LINE, width=.7)
            s.lines.append(dict(p=s.n, t=t, base=[y + 32, y + 62]))
        q.commit(overlay=False)

    def free(s):
        q = s.p.new_shape(); G = [98 + i * 30 for i in range(23)]
        for g in G: q.draw_line((M, g), (W - M, g)); q.finish(color=LINE, width=.7)
        s.lines.append(dict(p=s.n, t='', base=G)); q.commit(overlay=False)


def build(of, font):
    s = Sheet(font, of); thai = 'เขียนตัวละ 5 ครั้งด้วยความเร็วปกติ ปากกาเดิมที่ใช้จดงาน'; copy = 'เขียนต่อเนื่องเหมือนจดงานปกติ ไม่ต้องบรรจง หน้านี้ใช้วัดช่องไฟ ความเอียง และระยะเหนือเส้น'
    again = 'อีกรอบหนึ่ง เขียนตามสบาย ตัวไม่ต้องเหมือนรอบก่อน'; word = 'เขียนทั้งคำแบบที่มือถนัด จะติดกันหรือรวบก็ได้ ข้ามคำที่ไม่อยากเขียนได้'
    def marks(t, n): s.page(t, n); s.groups(P2, 3, 5, 66, 48.6, 12, 17)
    def signs(t, n, go): s.page(t, n); s.groups(P4, 4, 4, 66, 54, 17, 15); s.together(go, 528)
    def words(t, w, times=2, lab=46): s.page(t, word); s.words_(w, 66, 56, times, lab)
    todo = [lambda: (s.page('พยัญชนะไทย', thai), s.help(), s.groups(P1, 3, 5, 66, 48.6, 12, 17)),
            lambda: marks('สระ วรรณยุกต์ ตัวเลข', 'ช่องที่มี ก จางๆ ให้เขียนเฉพาะสระหรือวรรณยุกต์ ตรงตำแหน่งที่มือวางจริง'),
            lambda: (s.page('English', 'เขียนตัวละ 4 ครั้ง เส้นประคือความสูงของตัวพิมพ์ใหญ่'), s.groups(P3, 4, 4, 66, 56, 17, 16)),
            lambda: signs('เครื่องหมาย และคำที่เขียนติดกัน', 'เครื่องหมายอย่างละ 4 ครั้ง', GO),
            lambda: (s.page('ลอกประโยค', copy), s.copy(TEXTS[0])),
            lambda: words('พยางค์ที่สระและวรรณยุกต์ซ้อนกัน', STACK, 3, 38),
            lambda: words('คำไทยที่ใช้บ่อย', WORDS[0]),
            lambda: (s.page('พยัญชนะไทย รอบ 2', again), s.groups(P1[::-1], 3, 5, 66, 48.6, 12, 17)),
            lambda: (s.page('English รอบ 2', again), s.groups(P3[26:] + P3[:26], 4, 4, 66, 56, 17, 16)),
            lambda: (s.page('ลอกประโยค ชุด 2', copy), s.copy(TEXTS[1])),
            lambda: (s.page('พยัญชนะไทย รอบ 3', again), s.groups(P1[22:] + P1[:22], 3, 5, 66, 48.6, 12, 17)),
            lambda: marks('สระ วรรณยุกต์ ตัวเลข รอบ 2', again),
            lambda: words('คำที่ใช้ในห้องเรียน', WORDS[1], 2, 52),
            lambda: words('คำที่ใช้ทุกวัน', WORDS[2]),
            lambda: words('Common words', WORDS[3], 2, 50),
            lambda: words('สูตร หน่วย และตัวเลข', SCI),
            lambda: signs('เครื่องหมาย รอบ 2', again, GO2),
            lambda: (s.page('ลอกประโยค ชุด 3', copy), s.copy(TEXTS[2])),
            lambda: (s.page('ลอกประโยค ชุด 4', copy), s.copy(TEXTS[3])),
            lambda: (s.page('เขียนอะไรก็ได้', 'จดเรื่องที่อยากเล่า ลอกเนื้อเพลง หรือบันทึกประจำวัน หน้านี้ใช้วัดจังหวะมือเท่านั้น ไม่มีใครอ่านข้อความ'), s.free())]
    how = 'ติ๊กในช่องสี่เหลี่ยม ข้อที่ไม่ติ๊กจะใช้แบบที่มีจุดฟ้า ติ๊กผิดให้ระบายช่องนั้นให้ทึบแล้วติ๊กใหม่'
    for i, (title, sections) in enumerate(settings.PAGES): s.page(title, how, 21 + i); s.choose(sections, air=(13, 14, 20)[i])
    s.page(f'ตั้งค่า {settings.N}: ปรับทีละตัว', 'ไม่ต้องติ๊กก็ได้ ติ๊กเฉพาะตัวที่ไม่ถูกใจ', 20 + settings.N); s.legend(); s.each()
    for f in todo[:of]: f()
    return s


def main(folder, font='/usr/share/fonts/opentype/tlwg/Loma.otf'):
    for of in (5, 10, 20):
        s = build(of, font); s.d.set_metadata(dict(title=f'laimue-kit writing sheet, {of} pages')); s.d.subset_fonts(); s.d.save(f'{folder}/sheet-{of}.pdf', deflate=True, garbage=3)
        print(f'{of} pages:', len({b["c"] for b in s.boxes if len(b["c"]) == 1}), 'characters,', len({b["c"] for b in s.boxes if len(b["c"]) > 1}), 'words,', len(s.boxes), 'boxes,', len(s.lines), 'copy lines')
    json.dump(dict(size=[W, H], boxes=s.boxes, lines=s.lines, ticks=s.ticks), open(f'{folder}/sheet.json', 'w'), ensure_ascii=False, separators=(',', ':'))


if __name__ == '__main__': main(*sys.argv[1:])
