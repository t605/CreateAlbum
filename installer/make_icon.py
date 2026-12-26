"""Draws assets/app.ico, the program icon (brown album with golden corners, owner's choice 2026-12-26).

Usage, from the project folder: python installer/make_icon.py
"""
from PIL import Image, ImageDraw, ImageFilter

S = 1024


def grad(c1, c2):
    g = Image.linear_gradient('L').resize((S*2, S*2)).rotate(45).crop((S//2, S//2, S//2+S, S//2+S))
    return Image.composite(Image.new('RGBA', (S, S), c2), Image.new('RGBA', (S, S), c1), g)


def paste(dst, box, r, c1, c2):
    m = Image.new('L', (S, S), 0)
    ImageDraw.Draw(m).rounded_rectangle(box, r, fill=255)
    sh = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    sh.paste((0, 0, 0, 110), (0, 18), m)
    dst.alpha_composite(sh.filter(ImageFilter.GaussianBlur(20)))
    dst.paste(grad(c1, c2), (0, 0), m)


def landscape(w, h, r=20):
    p = Image.new('RGBA', (w, h), '#7fd3ff')
    d = ImageDraw.Draw(p)
    d.ellipse((w*.64, h*.12, w*.84, h*.12+w*.2), fill='#ffd54a')
    d.polygon([(-w*.1, h), (w*.34, h*.34), (w*.78, h)], fill='#2f9e6b')
    d.polygon([(w*.32, h), (w*.7, h*.52), (w*1.1, h)], fill='#1f7a52')
    m = Image.new('L', (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w-1, h-1), r, fill=255)
    p.putalpha(m)
    return p


c = Image.new('RGBA', (S, S), (0, 0, 0, 0))
paste(c, (185, 95, 900, 965), 50, '#fff4d8', '#e8d3a0')
paste(c, (125, 50, 855, 920), 56, '#a1532f', '#5e2a17')
d = ImageDraw.Draw(c)
d.rectangle((215, 50, 250, 920), fill='#3f1b0e')
for pts in ([(855, 230), (855, 106), (799, 50), (675, 50)], [(855, 740), (855, 864), (799, 920), (675, 920)]):
    d.polygon(pts, fill='#f2c14e')
for y in (240, 700):
    d.rounded_rectangle((100, y, 285, y+45), 20, fill='#f2c14e')
f = Image.new('RGBA', (430, 390), (0, 0, 0, 0))
ImageDraw.Draw(f).rounded_rectangle((0, 0, 429, 389), 30, fill='white')
f.alpha_composite(landscape(370, 300), (30, 30))
sh = Image.new('RGBA', (S, S), (0, 0, 0, 0))
sh.paste((0, 0, 0, 120), (335, 306), f.split()[3])
c.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
c.alpha_composite(f, (335, 290))
c.save('assets/app.ico', sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
