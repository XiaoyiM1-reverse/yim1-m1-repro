"""film boxes for the film buttons of the colour page, 200x133: flat blocks of colour, a band at the left, a thin stripe, the short name upright.
Own drawings, no product pictures.   python tools/film_boxes.py [layout] -> data/looks/box_*.png"""
import os, sys
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image, ImageDraw, ImageFont
S = 8; W, H = 200, 133; BG = (42, 42, 44)
FILMS = {'lut': ('LUT', (120, 124, 132), (236, 236, 236), (58, 62, 72), (255, 255, 255)),
         'portra400': ('P400', (255, 196, 0), (255, 255, 255), (126, 44, 160), (255, 255, 255)),
         'ultramax400': ('U400', (255, 196, 0), (196, 18, 48), (34, 44, 146), (255, 255, 255)),
         'gold200': ('G200', (255, 142, 0), (222, 18, 40), (255, 205, 0), (46, 42, 134))}
def text(t, h, col):
    """the word h pixels high (times S), cut to its ink"""
    f = ImageFont.truetype('C:/Windows/Fonts/bahnschrift.ttf', int(h * S * 1.42)); f.set_variation_by_name('Bold Condensed')
    b = f.getbbox(t); im = Image.new('RGBA', (b[2] - b[0], b[3] - b[1]), (0, 0, 0, 0)); ImageDraw.Draw(im).text((-b[0], -b[1]), t, font=f, fill=col); return im
def box(name, w, h, upright=True):
    """the box, w x h pixels, band at the left"""
    t, band, stripe, main, ink = FILMS[name]; im = Image.new('RGBA', (w * S, h * S), (0, 0, 0, 0)); d = ImageDraw.Draw(im); r = round(min(w, h) * .075 * S)
    m = Image.new('L', im.size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w * S - 1, h * S - 1), r, fill=255)
    a, b = round(w * .27), round(w * .335)
    d.rectangle((0, 0, a * S, h * S), fill=band); d.rectangle((a * S, 0, b * S, h * S), fill=stripe); d.rectangle((b * S, 0, w * S, h * S), fill=main)
    cx, cw = w * .15, w * .105
    d.rounded_rectangle(((cx - cw / 2) * S, h * .39 * S, (cx + cw / 2) * S, h * .665 * S), 1.2 * S, fill=main); d.rounded_rectangle(((cx - cw / 2) * S, h * .725 * S, (cx + cw / 2) * S, h * .915 * S), 1.2 * S, fill=stripe)
    q = text(t, 40, ink).rotate(90, expand=True); room_w, room_h = (w - b) * .70 * S, h * .80 * S; k = min(room_w / q.width, room_h / q.height)
    q = q.resize((round(room_w), round(room_h)) if abs(room_w / q.width / (room_h / q.height) - 1) < .16 else (round(q.width * k), round(q.height * k)), Image.LANCZOS)
    im.alpha_composite(q, (round((b + (w - b) / 2) * S - q.width / 2), round(h * S / 2 - q.height / 2))); im.putalpha(m); return im
def cell(name, layout):
    c = Image.new('RGBA', (W * S, H * S), BG + (255,))
    x, y, w, h = {'right': (102, 11, 88, 111), 'mid': (62, 7, 76, 93), 'big': (54, 7, 92, 113)}[layout]
    c.alpha_composite(box(name, w, h), (x * S, y * S)); return c.convert('RGB').resize((W, H), Image.LANCZOS)
if __name__ == '__main__':
    lay = sys.argv[1] if len(sys.argv) > 1 else 'right'
    for n in FILMS: cell(n, lay).save('data/looks/box_%s.png' % n)
    a = Image.new('RGB', (len(FILMS) * 210, 3 * 143), (60, 60, 60))
    for j, l in enumerate(('right', 'mid', 'big')):
        for i, n in enumerate(FILMS): a.paste(cell(n, l), (5 + 210 * i, 5 + 143 * j))
    os.makedirs('work', exist_ok=True); a.save('work/box_layouts.png')
