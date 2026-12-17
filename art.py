"""Procedural 3D-style dish illustrations (SVG). No external assets needed."""
import random, zlib

def _sh(c, f):
    h = c.lstrip('#'); v = [int(h[i:i+2], 16) for i in (0, 2, 4)]
    return '#%02x%02x%02x' % tuple(max(0, min(255, int(x * f))) for x in v)

def _rg(i, a, b, cx=35, cy=30):
    return f'<radialGradient id="{i}" cx="{cx}%" cy="{cy}%" r="85%"><stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/></radialGradient>'

# kind, shape, main, shade, accent
ART = [
 ("السلمون", ("pieces","fillet","#F4A77F","#D2694A","#7A8450")),
 ("ديناميت", ("pieces","crescent","#F0B060","#D07A2A","#F5F0E0")),
 ("السوشي", ("pieces","roll","#FBF8EE","#2F3A2E","#F08A5D")),
 ("صيادية", ("mound","","#9A6538","#5B3820","#E9D7A5")),
 ("طاجن", ("bowl","","#D9573A","#8E2A1B","#F1C04A")),
 ("بالبشاميل", ("mound","","#F1D79A","#C98F45","#8B5A2B")),
 ("ستيك", ("pieces","fillet","#D49A66","#8A5630","#F0E6D0")),
 ("فيتوتشيني", ("mound","","#F5E3B0","#D9B66C","#6B7041")),
 ("المارغريتا", ("disc","","#E9C27A","#C4572F","#F5F0E6")),
 ("البرغر", ("burger","","#E0A257","#9A5A28","#F2B52E")),
 ("المنسف", ("mound","","#F7F2E3","#D9CDAE","#8A5A34")),
 ("الكبسة", ("mound","","#E0AE4A","#A8691F","#6B3A1A")),
 ("المحاشي", ("pieces","roll","#9DB366","#4F6130","#E9DDC6")),
 ("المقلوبة", ("mound","","#D3A04A","#8A5B1F","#E9D7A5")),
 ("الكبة", ("pieces","ball","#B5733E","#7A4220","#E9D7A5")),
 ("الحمص", ("bowl","","#F3E3BE","#D9BE86","#B8741F")),
 ("التبولة", ("bowl","","#8DAA4E","#4F7A2B","#D6452D")),
 ("بابا غنوج", ("bowl","","#CDB48D","#9C7F55","#C4452D")),
 ("السمبوسك", ("pieces","tri","#E0A857","#A8641F","#F5E6C8")),
 ("الفلافل", ("pieces","ball","#B58640","#6E4A1C","#E9D7A5")),
 ("الفراولة", ("glass","","#F6A1B0","#E0566F","#E04A5E")),
 ("الليموناضة", ("glass","","#F2EA9A","#CFD96A","#8DAA3A")),
 ("المانجو", ("glass","","#F7C04A","#EA8A2C","#F2C04E")),
 ("موهيتو", ("glass","","#F6808E","#E04A5E","#6B8E3A")),
 ("الجزر", ("glass","","#F7A33A","#E0701C","#F08A2C")),
 ("الكرواسون", ("pieces","crescent","#E6AE5C","#B8742A","#F5E6C8")),
 ("السبانخ", ("pieces","tri","#D9AC5C","#A8691F","#6B7041")),
 ("البيتزا الإيطالية", ("disc","","#E9B965","#C4452D","#F5F0E6")),
 ("الصفيحة", ("disc","","#C98A4F","#9A4B2A","#6B3A1A")),
 ("السميت", ("pieces","ring","#CF9440","#8A5420","#F5E6C8")),
 ("الكنافة", ("disc","","#E9A93C","#C97A22","#F6E3B0")),
 ("البسبوسة", ("pieces","tri","#E3B25A","#B8741F","#F5E6C8")),
 ("تشيز كيك", ("disc","","#D9B77A","#F3E8CC","#C8283C")),
 ("أم علي", ("bowl","","#F1DDB0","#D9A94E","#8A5A34")),
 ("المهلبية", ("bowl","","#F8F0E1","#E6D6B8","#6B8E3A")),
]
DEFAULT = {
 "seafood": ("pieces","fillet","#F4A77F","#D2694A","#7A8450"),
 "western": ("mound","","#F5E3B0","#D9B66C","#6B7041"),
 "eastern": ("mound","","#E0AE4A","#A8691F","#6B3A1A"),
 "appetizers": ("bowl","","#F3E3BE","#D9BE86","#B8741F"),
 "drinks": ("glass","","#F7C04A","#EA8A2C","#F2C04E"),
 "pastries": ("pieces","crescent","#E6AE5C","#B8742A","#F5E6C8"),
 "desserts": ("disc","","#E9A93C","#C97A22","#F6E3B0"),
}

def spec_for(title, slug):
    for k, v in ART:
        if k in title:
            return v
    return DEFAULT.get(slug, DEFAULT["eastern"])

def _plate(o):
    o.append('<ellipse cx="320" cy="385" rx="270" ry="70" fill="#3b2a1a" opacity=".22" filter="url(#bl)"/>'
             '<ellipse cx="320" cy="345" rx="262" ry="92" fill="url(#pl)"/>'
             '<ellipse cx="320" cy="342" rx="262" ry="92" fill="none" stroke="#fff" stroke-opacity=".7" stroke-width="3"/>'
             '<ellipse cx="320" cy="342" rx="208" ry="68" fill="#F4EEDF" stroke="#DCCFB4" stroke-width="2"/>')

def render(title, slug):
    kind, shape, c1, c2, ac = spec_for(title, slug)
    R = random.Random(zlib.crc32(title.encode()))
    d = ['<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F6EEDC"/><stop offset="1" stop-color="#D8C7A2"/></linearGradient>',
         '<radialGradient id="pl" cx="40%" cy="25%" r="90%"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#DCD2BC"/></radialGradient>',
         '<filter id="bl"><feGaussianBlur stdDeviation="9"/></filter>',
         _rg('f', _sh(c1, 1.12), c2), _rg('g', _sh(c1, 1.0), _sh(c1, .72)), _rg('h', _sh(c2, 1.1), _sh(c2, .7)),
         f'<linearGradient id="lq" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>']
    o = ['<rect width="640" height="480" fill="url(#bg)"/>',
         '<circle cx="470" cy="90" r="190" fill="#fff" opacity=".35"/>']
    if kind == "mound":
        _plate(o)
        L = [(150, 52, 330), (122, 45, 300), (92, 37, 272), (58, 27, 248)]
        for i, (rx, ry, cy) in enumerate(L):
            o.append(f'<ellipse cx="320" cy="{cy+10}" rx="{rx}" ry="{ry}" fill="{_sh(c2,.7)}" opacity=".5"/>'
                     f'<ellipse cx="320" cy="{cy}" rx="{rx}" ry="{ry}" fill="url(#f)"/>')
        for _ in range(34):
            rx, ry, cy = L[R.randint(0, 3)]; t = R.uniform(0, 6.28); u = R.uniform(.1, .85)
            x = 320 + rx * u * __import__('math').cos(t); y = cy + ry * u * __import__('math').sin(t) * .7
            o.append(f'<ellipse cx="{x:.0f}" cy="{y:.0f}" rx="{R.randint(3,8)}" ry="{R.randint(2,5)}" fill="{ac}" opacity=".9" transform="rotate({R.randint(0,180)} {x:.0f} {y:.0f})"/>')
        o.append('<ellipse cx="290" cy="238" rx="30" ry="9" fill="#fff" opacity=".28"/>')
    elif kind == "disc":
        _plate(o)
        o.append(f'<ellipse cx="320" cy="338" rx="222" ry="84" fill="{_sh(c1,.7)}"/>'
                 f'<ellipse cx="320" cy="326" rx="222" ry="84" fill="{_sh(c1,1.05)}"/>'
                 f'<ellipse cx="320" cy="324" rx="192" ry="70" fill="url(#h)"/>')
        for _ in range(16):
            x = 320 + R.uniform(-160, 160); y = 324 + R.uniform(-48, 48)
            if ((x-320)/175)**2 + ((y-324)/62)**2 < 1:
                o.append(f'<ellipse cx="{x:.0f}" cy="{y:.0f}" rx="{R.randint(16,28)}" ry="{R.randint(8,13)}" fill="{ac}" opacity=".92"/>')
        for _ in range(14):
            x = 320 + R.uniform(-150, 150); y = 324 + R.uniform(-44, 44)
            o.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{R.randint(4,7)}" fill="{_sh(c2,.55)}" opacity=".8"/>')
        o.append('<ellipse cx="250" cy="296" rx="70" ry="9" fill="#fff" opacity=".18"/>')
    elif kind == "bowl":
        o.append('<ellipse cx="320" cy="405" rx="200" ry="30" fill="#3b2a1a" opacity=".25" filter="url(#bl)"/>'
                 '<path d="M160 280 Q172 400 320 408 Q468 400 480 280 Z" fill="url(#pl)"/>'
                 '<path d="M160 280 Q172 400 320 408 Q468 400 480 280" fill="none" stroke="#CFC0A0" stroke-width="3"/>'
                 '<ellipse cx="320" cy="280" rx="160" ry="52" fill="#F4EEDF" stroke="#CFC0A0" stroke-width="3"/>'
                 f'<ellipse cx="320" cy="282" rx="138" ry="40" fill="url(#f)"/>'
                 f'<ellipse cx="320" cy="284" rx="64" ry="18" fill="none" stroke="{ac}" stroke-width="5" opacity=".55"/>')
        for _ in range(40):
            x = 320 + R.uniform(-125, 125); y = 282 + R.uniform(-34, 34)
            if ((x-320)/130)**2 + ((y-282)/36)**2 < 1:
                o.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{R.randint(2,5)}" fill="{ac}" opacity=".85"/>')
        o.append('<ellipse cx="260" cy="270" rx="44" ry="8" fill="#fff" opacity=".3"/>')
    elif kind == "glass":
        o.append('<ellipse cx="320" cy="425" rx="130" ry="24" fill="#3b2a1a" opacity=".28" filter="url(#bl)"/>'
                 '<path d="M236 110 L404 110 L388 410 Q320 430 252 410 Z" fill="#fff" fill-opacity=".22" stroke="#fff" stroke-opacity=".8" stroke-width="4"/>'
                 '<path d="M244 180 L396 180 L384 405 Q320 422 256 405 Z" fill="url(#lq)"/>'
                 f'<ellipse cx="320" cy="180" rx="76" ry="13" fill="{_sh(c1,1.15)}"/>')
        for _ in range(5):
            x = 275 + R.randint(0, 90); y = 215 + R.randint(0, 150)
            o.append(f'<rect x="{x}" y="{y}" width="38" height="38" rx="8" fill="#fff" opacity=".32" transform="rotate({R.randint(-25,25)} {x+19} {y+19})"/>')
        for _ in range(16):
            o.append(f'<circle cx="{R.randint(262,380)}" cy="{R.randint(200,395)}" r="{R.randint(2,5)}" fill="#fff" opacity=".45"/>')
        o.append(f'<line x1="355" y1="55" x2="325" y2="330" stroke="{ac}" stroke-width="9" stroke-linecap="round"/>'
                 f'<circle cx="408" cy="128" r="42" fill="{ac}"/><circle cx="408" cy="128" r="32" fill="{_sh(ac,1.25)}"/>'
                 '<ellipse cx="288" cy="104" rx="30" ry="12" fill="#6B7041" transform="rotate(-25 288 104)"/>'
                 '<ellipse cx="262" cy="118" rx="26" ry="10" fill="#7C8250" transform="rotate(15 262 118)"/>'
                 '<rect x="250" y="130" width="14" height="260" rx="7" fill="#fff" opacity=".3"/>')
    elif kind == "burger":
        _plate(o)
        o.append(f'<rect x="168" y="333" width="304" height="38" rx="19" fill="url(#g)"/>'
                 '<rect x="158" y="302" width="324" height="38" rx="19" fill="#4A2A18"/>'
                 '<rect x="170" y="306" width="300" height="10" rx="5" fill="#7A4A2A" opacity=".7"/>'
                 f'<path d="M163 304 L477 304 L456 334 L428 310 L320 340 L212 310 L184 334 Z" fill="{ac}"/>'
                 '<path d="M160 296 q20 -22 40 0 t40 0 t40 0 t40 0 t40 0 t40 0 t40 0 t40 0" stroke="#7FA23A" stroke-width="15" fill="none" stroke-linecap="round"/>'
                 '<ellipse cx="255" cy="283" rx="62" ry="11" fill="#D6452D"/><ellipse cx="390" cy="283" rx="62" ry="11" fill="#C23A25"/>'
                 '<path d="M172 272 Q172 168 320 164 Q468 168 468 272 Q320 290 172 272Z" fill="url(#f)"/>')
        for _ in range(22):
            x = R.randint(215, 425); y = R.randint(190, 250)
            o.append(f'<ellipse cx="{x}" cy="{y}" rx="7" ry="3.6" fill="#F8EFD8" transform="rotate({R.randint(-40,40)} {x} {y})"/>')
        o.append('<ellipse cx="250" cy="205" rx="55" ry="14" fill="#fff" opacity=".25"/>')
    else:  # pieces
        _plate(o)
        n = {"fillet": 3, "crescent": 4}.get(shape, 5)
        P = [(190, 322), (320, 338), (450, 322), (255, 290), (385, 290)]
        P = ([(190, 318), (450, 318), (320, 292)] if n == 3 else P[:n])
        for x, y in sorted(P, key=lambda p: p[1]):
            o.append(f'<ellipse cx="{x}" cy="{y+24}" rx="62" ry="14" fill="#3b2a1a" opacity=".22"/>')
            if shape == "fillet":
                o.append(f'<rect x="{x-66}" y="{y-26}" width="132" height="54" rx="26" fill="url(#g)"/>')
                for k in range(-2, 3):
                    o.append(f'<path d="M{x+k*22-8} {y-18} q10 14 0 34" stroke="{c2}" stroke-width="4" fill="none" opacity=".55"/>')
                o.append(f'<ellipse cx="{x-14}" cy="{y-18}" rx="36" ry="7" fill="#fff" opacity=".25"/><circle cx="{x+30}" cy="{y-10}" r="5" fill="{ac}"/><circle cx="{x-34}" cy="{y}" r="4" fill="{ac}"/>')
            elif shape == "crescent":
                o.append(f'<path d="M{x-58} {y+12} Q{x} {y-66} {x+58} {y+12}" stroke="{_sh(c2,.8)}" stroke-width="40" fill="none" stroke-linecap="round" transform="translate(0 5)"/>'
                         f'<path d="M{x-58} {y+12} Q{x} {y-66} {x+58} {y+12}" stroke="{c1}" stroke-width="38" fill="none" stroke-linecap="round"/>'
                         f'<path d="M{x-52} {y+4} Q{x} {y-60} {x+52} {y+4}" stroke="{c2}" stroke-width="38" stroke-dasharray="3 17" fill="none" opacity=".4"/>'
                         f'<path d="M{x-44} {y-6} Q{x-10} {y-44} {x+20} {y-40}" stroke="#fff" stroke-width="6" fill="none" stroke-linecap="round" opacity=".35"/>')
            elif shape == "roll":
                o.append(f'<rect x="{x-38}" y="{y-24}" width="76" height="46" fill="{c2}"/><ellipse cx="{x}" cy="{y+22}" rx="38" ry="14" fill="{_sh(c2,.85)}"/>'
                         f'<ellipse cx="{x}" cy="{y-24}" rx="38" ry="14" fill="{c1}" stroke="{c2}" stroke-width="5"/>'
                         f'<ellipse cx="{x-10}" cy="{y-24}" rx="11" ry="5" fill="{ac}"/><ellipse cx="{x+12}" cy="{y-25}" rx="8" ry="4" fill="#9DB366"/>'
                         f'<rect x="{x-30}" y="{y-20}" width="9" height="36" rx="4" fill="#fff" opacity=".18"/>')
            elif shape == "tri":
                o.append(f'<path d="M{x-56} {y+18} L{x+56} {y+18} L{x} {y-52}Z" fill="{_sh(c2,.8)}" transform="translate(0 6)"/>'
                         f'<path d="M{x-56} {y+18} L{x+56} {y+18} L{x} {y-52}Z" fill="url(#g)" stroke="{c2}" stroke-width="3" stroke-linejoin="round"/>'
                         f'<path d="M{x-40} {y+8} L{x+40} {y+8}" stroke="{c2}" stroke-width="3" stroke-dasharray="4 5" opacity=".7"/>'
                         f'<path d="M{x-20} {y-8} L{x-2} {y-40}" stroke="#fff" stroke-width="6" stroke-linecap="round" opacity=".3"/><circle cx="{x+14}" cy="{y-6}" r="4" fill="{ac}"/>')
            elif shape == "ball":
                o.append(f'<ellipse cx="{x}" cy="{y}" rx="52" ry="40" fill="url(#g)"/>')
                for _ in range(10):
                    o.append(f'<circle cx="{x+R.randint(-34,34)}" cy="{y+R.randint(-24,24)}" r="{R.randint(2,4)}" fill="{c2}" opacity=".6"/>')
                o.append(f'<ellipse cx="{x-16}" cy="{y-16}" rx="18" ry="8" fill="#fff" opacity=".3"/><circle cx="{x+20}" cy="{y+8}" r="3" fill="{ac}"/>')
            else:  # ring
                o.append(f'<ellipse cx="{x}" cy="{y+7}" rx="56" ry="38" fill="none" stroke="{_sh(c2,.8)}" stroke-width="28"/>'
                         f'<ellipse cx="{x}" cy="{y}" rx="56" ry="38" fill="none" stroke="{c1}" stroke-width="26"/>'
                         f'<ellipse cx="{x}" cy="{y-3}" rx="56" ry="38" fill="none" stroke="#fff" stroke-width="5" stroke-dasharray="40 200" opacity=".3"/>')
                for k in range(18):
                    t = k * 0.35
                    o.append(f'<ellipse cx="{x+56*__import__("math").cos(t):.0f}" cy="{y+38*__import__("math").sin(t)-2:.0f}" rx="3" ry="1.8" fill="{ac}"/>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 480" role="img"><defs>' + ''.join(d) + '</defs>' + ''.join(o) + '</svg>')
