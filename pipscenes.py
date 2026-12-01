"""pipscenes.py - side-view pixel vignettes shown in the POV window (adapted from v1)."""
import math, random
from PIL import Image, ImageDraw, ImageFont
F_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
_FC = {}
def F(size):
    if size not in _FC: _FC[size] = ImageFont.truetype(F_PATH, size)
    return _FC[size]
def clamp(x, a=0.0, b=1.0): return a if x < a else b if x > b else x
def eout(x): x = clamp(x); return 1 - (1 - x) ** 3
def lerp(a, b, u): return a + (b - a) * u
def seg(t, t0, t1): return clamp((t - t0) / (t1 - t0)) if t1 > t0 else float(t >= t0)
def mix(c1, c2, u): return tuple(int(lerp(a, b, u)) for a, b in zip(c1, c2))
def darken(c, u): return mix(c, (0, 0, 0), u)
FACTIONS = {}
FIGS = {}
def ptext(text, scale, color, size):
    import pixelfont as pf
    return pf.render(text, scale, color)
def draw_boom(d, x, y, r, ph, seed=0):
    rng = random.Random(seed); a = 255 * (1 - ph)
    d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 140, 40, int(a * 0.55)))
    d.ellipse([x - r * 0.6, y - r * 0.6, x + r * 0.6, y + r * 0.6], fill=(255, 230, 120, int(a * 0.8)))
    for i in range(10):
        ang = rng.random() * 6.28; dd = r * (0.6 + 1.1 * ph) * rng.random() + r * 0.4
        px, py = x + math.cos(ang) * dd, y + math.sin(ang) * dd; s = 3 + rng.random() * 5
        d.rectangle([px - s, py - s, px + s, py + s], fill=(80, 70, 60, int(a)))
def draw_blimp(d, x, y, s, fcol):
    w, h = 26 * s, 10 * s
    d.ellipse([x - w / 2, y - h / 2, x + w / 2, y + h / 2], fill=(196, 196, 200, 255), outline=(70, 70, 76, 255), width=max(1, int(s)))
    d.rectangle([x - 5 * s, y + h / 2, x + 5 * s, y + h / 2 + 4 * s], fill=(110, 76, 40, 255))
    d.polygon([(x - w / 2, y - 4 * s), (x - w / 2 - 6 * s, y - 7 * s), (x - w / 2 - 6 * s, y + 3 * s)], fill=fcol + (255,))
def draw_ghast(d, x, y, s):
    d.rectangle([x - 7 * s, y - 7 * s, x + 7 * s, y + 5 * s], fill=(238, 242, 246, 255), outline=(140, 160, 180, 255))
    d.rectangle([x - 7 * s, y - 1 * s, x + 7 * s, y + 1 * s], fill=(110, 170, 230, 255))
    for i in range(-2, 3): d.line([(x + i * 3 * s, y + 5 * s), (x + i * 3 * s, y + 10 * s)], fill=(210, 214, 222, 255), width=max(1, int(s)))
def side_faction(b, side, t):
    if side == "atk": return b["atk"]
    ds = b.get("def_switch")
    if ds and t >= ds[0]: return ds[1]
    return b["dfn"]
# ============================================================================= PiP SCENES (side view, 290x170 canvas, x2 upscale)
PW, PH = 290, 170
_sky_cache = {}
def pip_sky(kind):
    if kind in _sky_cache: return _sky_cache[kind]
    top, bot = {"day": ((110, 160, 240), (180, 210, 250)), "dusk": ((60, 50, 100), (240, 140, 90)), "night": ((10, 14, 34), (40, 50, 90)),
                "nether": ((60, 10, 10), (150, 40, 20)), "end": ((8, 4, 16), (40, 20, 60)), "fog": ((170, 176, 186), (220, 224, 230)),
                "storm": ((50, 60, 80), (110, 120, 140))}[kind]
    im = Image.new("RGBA", (PW, PH)); d = ImageDraw.Draw(im)
    for y in range(PH): d.line([(0, y), (PW, y)], fill=mix(top, bot, y / PH) + (255,))
    if kind in ("night", "end"):
        r = random.Random(2)
        for i in range(60): d.point((r.randrange(PW), r.randrange(PH // 2)), fill=(230, 230, 255, 255))
    _sky_cache[kind] = im
    return im

def p_ground(d, y, c=(96, 150, 60), c2=(120, 86, 56)):
    d.rectangle([0, y, PW, y + 3], fill=c + (255,)); d.rectangle([0, y + 4, PW, PH], fill=c2 + (255,))
    for x in range(0, PW, 8): d.line([(x, y + 4), (x, PH)], fill=darken(c2, 0.1) + (255,))

def p_troop(d, x, y, fk, ph=0.0, s=1):
    c = FACTIONS[fk]["c"]; bob = int(round(math.sin(ph) * 0.8))
    d.rectangle([x - 1 * s, y - 8 * s + bob, x + 1 * s, y - 6 * s + bob], fill=(220, 180, 140, 255))
    d.rectangle([x - 1 * s, y - 5 * s + bob, x + 1 * s, y - 2 * s + bob], fill=c + (255,))
    d.rectangle([x - 1 * s, y - 1 * s, x + 1 * s, y], fill=darken(c, 0.5) + (255,))

def p_hero(im, name, x, y, flip=False):
    f = FIGS[name]
    if flip: f = f.transpose(Image.FLIP_LEFT_RIGHT)
    im.alpha_composite(f, (int(x - 8), int(y - 32)))

def p_label(d, x, y, text, c=(255, 255, 255)):
    f = F(9); d.text((x, y), text, font=f, fill=c + (255,), stroke_width=1, stroke_fill=(0, 0, 0, 255))

def p_army(d, fk, n, x0, x1, y, tt, spread=1.0, seed=0):
    r = random.Random(seed)
    for i in range(n):
        x = lerp(x0, x1, (i + 0.5) / max(n, 1)) + r.uniform(-3, 3) * spread
        p_troop(d, x, y - r.randrange(0, 3), fk, tt * 9 + i)

def p_wall(d, x, y, w, h, c=(130, 130, 130)):
    d.rectangle([x, y, x + w, y + h], fill=c + (255,))
    for xx in range(int(x), int(x + w), 6): d.rectangle([xx, y - 3, xx + 3, y], fill=c + (255,))
    for yy in range(int(y) + 4, int(y + h), 5): d.line([(x, yy), (x + w, yy)], fill=darken(c, 0.2) + (255,))

def pip_scene(b, t):
    u = seg(t, b["t0"], b["t1"]); tt = t; kind = b["pip"]
    atk, dfn = b["atk"], side_faction(b, "def", t)
    im = None
    if kind in ("blimp_tnt", "arrow_salvo", "cobweb_bridge", "osc_beam", "goat_horns", "caves_ice"): im = pip_sky("day").copy()
    elif kind in ("blimp_raid", "countdown", "launcher_ambush"): im = pip_sky("night").copy()
    elif kind in ("portal_surge", "siege_walls", "warden_rain"): im = pip_sky("dusk").copy()
    elif kind == "end_breach": im = pip_sky("end").copy()
    elif kind == "farlands": im = pip_sky("day").copy()
    elif kind == "fleet": im = pip_sky("storm").copy()
    elif kind == "mist_retreat": im = pip_sky("fog").copy()
    else: im = pip_sky("day").copy()
    d = ImageDraw.Draw(im)
    G = 140
    if kind == "blimp_tnt":
        p_ground(d, G); p_wall(d, 20, G - 40, 50, 40, (120, 86, 50))
        for i in range(3):
            bx = lerp(330, 120 + i * 50, eout(seg(u, 0.0, 0.45))) ; by = 30 + i * 14
            draw_blimp(d, bx, by, 1.2, FACTIONS[atk]["c"])
            if 0.25 < u < 0.7:
                for k in range(3):
                    fy = by + 10 + ((tt * 40 + k * 13 + i * 7) % 90)
                    if fy < G: p_troop(d, bx + k * 4 - 4, fy, atk, tt)
        p_army(d, atk, 8, 140, 250, G, tt, seed=1)
        p_army(d, dfn, 5, lerp(90, 20, seg(u, 0.4, 0.7)), lerp(130, 60, seg(u, 0.4, 0.7)), G, tt, seed=2)
        p_hero(im, "ParrotX2", lerp(110, 40, seg(u, 0.4, 0.7)), G, flip=True)
        for i, tx in enumerate((150, 185, 220, 255)):
            if u < 0.62: d.rectangle([tx, G - 6, tx + 6, G], fill=(210, 40, 30, 255) if int(tt * 6) % 2 or u < 0.5 else (255, 255, 255, 255)); d.rectangle([tx, G - 4, tx + 6, G - 2], fill=(240, 240, 240, 255))
            ph = seg(u, 0.62 + i * 0.03, 0.82 + i * 0.03)
            if 0 < ph < 1: draw_boom(d, tx + 3, G - 6, 26, ph, i)
            if u > 0.7: d.chord([tx - 12, G - 6, tx + 18, G + 14], 0, 180, fill=(50, 40, 34, 255))
    elif kind == "arrow_salvo":
        p_ground(d, G)
        for i in range(6): d.rectangle([30 + i * 26, G - 12, 46 + i * 26, G], fill=[(220, 60, 60), (60, 160, 220), (240, 200, 40), (120, 200, 60), (200, 90, 200), (240, 140, 40)][i] + (255,))
        d.rectangle([12, G - 22, 30, G], fill=(120, 120, 120, 255)); d.rectangle([18, G - 16, 24, G - 10], fill=(20, 20, 20, 255))
        p_hero(im, "ParrotX2", 40, G)
        for i in range(5):
            bx = lerp(320 + i * 30, 150 + i * 28, eout(seg(u, 0, 0.4))); by = 26 + (i % 3) * 16
            hit = seg(u, 0.5 + i * 0.05, 0.6 + i * 0.05)
            if hit > 0: by += hit * hit * 120; bx += hit * 20
            if by < G - 4: draw_blimp(d, bx, by, 1.1, FACTIONS[atk]["c"])
            if 0 < hit < 1: draw_boom(d, bx, by, 14, hit, i)
        if u > 0.38:
            r = random.Random(int(tt * 30))
            for k in range(26):
                s = (tt * 3 + k * 0.137) % 1; x = 24 + s * 260; y = G - 18 - s * 130 + r.uniform(-6, 6)
                d.line([(x, y), (x + 7, y - 4)], fill=(250, 240, 210, 255))
        p_army(d, dfn, 6, 60, 140, G, tt, seed=3)
    elif kind == "cobweb_bridge":
        d.rectangle([0, G, 110, PH], fill=(110, 110, 116, 255)); d.rectangle([180, G, PW, PH], fill=(110, 110, 116, 255))
        d.rectangle([110, G + 4, 180, PH], fill=(14, 16, 28, 255)); d.rectangle([105, G - 2, 185, G + 2], fill=(150, 110, 60, 255))
        d.polygon([(0, G), (40, 40), (90, G)], fill=(150, 150, 156, 255)); d.polygon([(40, 40), (52, 64), (28, 64)], fill=(240, 244, 250, 255))
        d.polygon([(200, G), (250, 30), (PW, G)], fill=(150, 150, 156, 255)); d.polygon([(250, 30), (264, 58), (236, 58)], fill=(240, 244, 250, 255))
        webs = u < 0.78
        if webs:
            for wx in (128, 145, 162):
                for wy in (G - 8, G - 16):
                    d.line([(wx, wy - 4), (wx + 8, wy + 4)], fill=(240, 240, 240, 255)); d.line([(wx, wy + 4), (wx + 8, wy - 4)], fill=(240, 240, 240, 255)); d.ellipse([wx + 1, wy - 3, wx + 7, wy + 3], outline=(220, 220, 220, 255))
        ax = lerp(270, 180, seg(u, 0, 0.3)) if u < 0.78 else lerp(180, 60, seg(u, 0.78, 1))
        p_army(d, atk, 9, ax, ax + 80, G, tt, seed=4)
        p_army(d, dfn, 4, lerp(100, 20, seg(u, 0.2, 0.5)), lerp(120, 50, seg(u, 0.2, 0.5)), G, tt, seed=5)
        if u > 0.35: p_army(d, "law", 6, lerp(-60, 30, seg(u, 0.35, 0.55)), lerp(-10, 95, seg(u, 0.35, 0.55)) if u < 0.8 else 10, G, tt, seed=6)
    elif kind == "osc_beam":
        d.rectangle([0, G + 8, PW, PH], fill=(40, 70, 160, 255))
        coll = seg(u, 0.62, 0.8)
        for i in range(9):
            hgt = (30 + (i * 37) % 40) * (1 - 0.7 * coll * (1 if i % 2 else 0.8))
            d.rectangle([60 + i * 20, G + 8 - hgt, 76 + i * 20, G + 8], fill=mix((190, 180, 160), (120, 120, 130), i / 9) + (255,))
        for cx in (80, 200):
            if u < 0.38: d.rectangle([cx, G - 52, cx + 10, G - 44], fill=(120, 120, 120, 255))
            if 0.3 < u < 0.42: draw_boom(d, cx + 5, G - 48, 14, seg(u, 0.3, 0.42), cx)
        if 0.2 < u < 0.4:
            p_hero(im, "FlameFrags", lerp(10, 70, seg(u, 0.2, 0.32)), G + 8); p_hero(im, "ShoeBilly_", lerp(0, 190, seg(u, 0.2, 0.36)), G + 8)
        if u > 0.5: p_hero(im, "Wemmbu", 26, G + 8)
        bm = seg(u, 0.56, 0.62) * (1 - seg(u, 0.78, 0.9))
        if bm > 0:
            d.rectangle([150 - 14 * bm, 0, 150 + 14 * bm, G], fill=(255, 40, 40, int(200 * bm)))
            d.rectangle([150 - 5 * bm, 0, 150 + 5 * bm, G], fill=(255, 235, 235, int(255 * bm)))
        if 0.6 < u < 0.85: draw_boom(d, 150, G, 60, seg(u, 0.6, 0.85), 7)
    elif kind == "blimp_raid":
        p_ground(d, G, (70, 90, 60), (60, 50, 40)); p_wall(d, 140, G - 40, 120, 40, (130, 130, 136))
        for i in range(3): draw_blimp(d, 70 + i * 80, 40 + (i % 2) * 18, 1.4, FACTIONS[atk]["c"])
        for k, n in enumerate(["ParrotX2", "TheobaldTheBird", "ReinaDrop"]):
            ph = seg(u, 0.1 + k * 0.08, 0.35 + k * 0.08)
            x = lerp(20 + k * 14, 70 + k * 80, ph); y = lerp(G, 58 + (k % 2) * 18, math.sin(ph * math.pi / 2))
            if u > 0.55:
                g = seg(u, 0.55, 1); x = lerp(70 + k * 80, -40 + k * 30, g); y = lerp(58, 20, g)
                draw_ghast(d, x, y - 30, 1.3)
            p_hero(im, n, x, y + 10)
        if u > 0.8: d.rectangle([196, G - 70, 198, G - 40], fill=(90, 70, 50, 255)); d.rectangle([198, G - 70, 214, G - 60], fill=FACTIONS[atk]["c"] + (255,))
    elif kind == "portal_surge":
        p_ground(d, G, (110, 110, 110), (80, 80, 84)); p_wall(d, 10, G - 46, 60, 46); p_wall(d, 220, G - 46, 60, 46)
        d.rectangle([118, G - 60, 160, G], fill=(20, 14, 30, 255))
        for k in range(30):
            r = random.Random(k); yy_ = G - 54 + ((tt * 30 + k * 7) % 50); xx_ = 124 + r.randrange(0, 30)
            d.rectangle([xx_, yy_, xx_ + 2, yy_ + 2], fill=(170 + r.randrange(60), 60, 240, 255))
        n = int(2 + 14 * seg(u, 0.1, 0.8))
        p_army(d, "nether", n, 160, 160 + n * 7, G, tt, seed=7)
        for k, nm in enumerate(["ClownPierce", "FerreMC", "TorrinTheTitan"]):
            ph = seg(u, 0.15 + k * 0.12, 0.45 + k * 0.12)
            if ph > 0: p_hero(im, nm, lerp(140, 190 + k * 22, ph), G)
        p_army(d, "cinder", 5, lerp(110, 20, seg(u, 0.4, 0.9)), lerp(140, 60, seg(u, 0.4, 0.9)), G, tt, seed=8)
    elif kind == "countdown":
        p_ground(d, G, (80, 110, 80), (70, 56, 44))
        for i in range(7): d.rectangle([160 + i * 16, G - 26 - (i % 3) * 8, 172 + i * 16, G], fill=(150, 140, 130, 255))
        d.rectangle([20, G - 44, 46, G], fill=(20, 14, 30, 255)); d.rectangle([24, G - 40, 42, G - 4], fill=(150, 60, 230, 255))
        n = int(3 + 20 * seg(u, 0, 0.85)); p_army(d, "nether", n, 50, 50 + n * 9, G, tt, seed=9)
        p_army(d, "cinder", max(0, int(6 * (1 - u))), 200, 270, G, tt, seed=10)
        p_hero(im, "ReinaDrop", lerp(250, 330, seg(u, 0.55, 0.95)), G)
        secs = max(0, int(math.ceil(30 * (1 - seg(u, 0.05, 0.92)))))
        tx = ptext(f"0:{secs:02d}", 2, (255, 80, 80) if secs < 10 else (255, 255, 255), 12)
        im.alpha_composite(tx, (PW // 2 - tx.width // 2, 12))
        draw_ghast(d, 100 + 20 * math.sin(tt), 60, 1.4)
    elif kind == "launcher_ambush":
        p_ground(d, G, (90, 100, 110), (60, 60, 66)); d.rectangle([20, G - 10, 50, G], fill=(120, 100, 60, 255))
        for k, nm in enumerate(["ParrotX2", "TheobaldTheBird"]):
            ph = seg(u, 0.08, 0.5)
            x = lerp(35, 230, ph) + k * 10; y = G - math.sin(ph * math.pi) * 110 - k * 6
            if u > 0.5: x, y = 160 + k * 10, G - 70 - k * 6
            if u > 0.66:
                g = seg(u, 0.66, 1); x = lerp(160, 330, g) + k * 10; y = lerp(G - 70, 30, g) - k * 6
            p_hero(im, nm, x, y)
        th = seg(u, 0.36, 0.5)
        tx_, ty_ = 230, G - th * 90
        if u > 0.5: tx_, ty_ = 168, G - 60
        p_hero(im, "TorrinTheTitan", tx_, ty_, flip=True)
        if 0.48 < u < 0.62:
            r = 10 + 60 * seg(u, 0.48, 0.62); d.ellipse([170 - r, G - 70 - r, 170 + r, G - 70 + r], outline=(255, 255, 255, int(255 * (1 - seg(u, 0.48, 0.62)))), width=3)
        if u > 0.6: draw_blimp(d, lerp(-40, 330, seg(u, 0.6, 1)), 34, 1.6, FACTIONS["cinder"]["c"])
        p_army(d, "nether", 10, 180, 280, G, tt, seed=11)
    elif kind == "siege_walls":
        p_ground(d, G, (60, 56, 60), (40, 36, 40))
        c1 = seg(u, 0.3, 0.5); c2 = seg(u, 0.62, 0.78)
        p_wall(d, 120, G - 60, 20, 60 * (1 - 0.6 * c1), (60, 56, 60)); p_wall(d, 60, G - 80, 20, 80 * (1 - 0.5 * c2), (90, 76, 70))
        for k in range(int(8 * c1)): d.line([(122 + k * 2, G - 50 + k * 5), (136 - k, G - 40 + k * 4)], fill=(20, 20, 20, 255))
        p_army(d, "nether", 18, lerp(300, 150, seg(u, 0, 0.5)), lerp(380, 280, seg(u, 0, 0.5)), G, tt, seed=12)
        for k in range(3):
            ph = (tt * 1.3 + k * 0.33) % 1; d.ellipse([lerp(260, 130, ph) - 3, G - 40 - math.sin(ph * 3.14) * 50 - 3, lerp(260, 130, ph) + 3, G - 40 - math.sin(ph * 3.14) * 50 + 3], fill=(255, 200, 60, 255))
        p_hero(im, "ClownPierce", lerp(320, 180, seg(u, 0.2, 0.6)), G, flip=True)
        p_army(d, "cinder", max(1, int(6 * (1 - u))), 20, 58, G, tt, seed=13)
        if u > 0.72:
            d.line([(70, 0), (70, G - 80)], fill=(170, 170, 180, 255), width=2); d.line([(78, 0), (78, G - 80)], fill=(170, 170, 180, 255), width=2)
            g = seg(u, 0.74, 1); p_hero(im, "ParrotX2", 70, lerp(G - 80, -10, g)); p_hero(im, "ShoeBilly_", 80, lerp(G - 70, 0, g))
        else: p_hero(im, "ParrotX2", 40, G); p_hero(im, "Saparata", 100, G - 60)
    elif kind == "goat_horns":
        p_ground(d, G)
        for i in range(40):
            stripe = [(160, 160, 160), (130, 100, 70), (100, 170, 70)][(i // 2) % 3]
            d.rectangle([70 + i * 2, G - 60, 72 + i * 2, G], fill=stripe + (255,))
        rev = seg(u, 0.66, 1)
        n = 30
        x0 = lerp(320, 170, seg(u, 0, 0.6)); x0 += rev * 160
        p_army(d, "nether", n, x0, x0 + 150, G, tt, spread=1.4, seed=14)
        dc = "ally" if t >= b["def_switch"][0] else "spawn"
        p_army(d, dc, 10, 76, 146, G - 60, tt, seed=15)
        for k, nm in enumerate(["ParrotX2", "Saparata", "LettuceK"]): p_hero(im, nm, 90 + k * 22, G - 60)
        if u > 0.6:
            for k in range(3):
                r = (seg(u, 0.6 + k * 0.04, 1) * 160)
                d.arc([112 - r, G - 80 - r, 112 + r, G - 80 + r], -60, 60, fill=(250, 210, 60, int(255 * (1 - r / 170))), width=3)
        if u > 0.75: d.rectangle([112, G - 110, 113, G - 80], fill=(90, 70, 50, 255)); d.rectangle([114, G - 110, 132, G - 98], fill=FACTIONS["ally"]["c"] + (255,)); d.rectangle([114, G - 102, 132, G - 98], fill=FACTIONS["ally"]["c2"] + (255,))
    elif kind == "end_breach":
        d.rectangle([0, G, PW, PH], fill=(120, 120, 120, 255)); p_wall(d, 230, G - 60, 50, 60, (150, 150, 150))
        d.rectangle([20, G - 40, 60, G], fill=(60, 80, 60, 255)); d.rectangle([26, G - 34, 54, G - 4], fill=(8, 20, 24, 255))
        for k in range(8): d.point((30 + (k * 7) % 22, G - 30 + (k * 5) % 24), fill=(120, 255, 230, 255))
        d.line([(40, G - 1), (240, G - 1)], fill=(160, 120, 80, 255), width=2)
        for k in range(3):
            ph = seg(u, 0.05 + k * 0.08, 0.4 + k * 0.08); x = lerp(40, 225, ph)
            if ph < 1: d.rectangle([x - 8, G - 12, x + 8, G - 2], fill=(120, 120, 126, 255)); d.rectangle([x - 6, G - 16, x + 6, G - 10], fill=(210, 40, 30, 255))
        bm = seg(u, 0.42, 0.62)
        if 0 < bm < 1: draw_boom(d, 235, G - 30, 50, bm, 3)
        if u > 0.5: d.rectangle([230, G - 60 + 40 * seg(u, 0.5, 0.6), 280, G], fill=(150, 150, 150, 255))
        n = int(12 * seg(u, 0.55, 0.95)); p_army(d, "null", n, 70, 70 + n * 12, G, tt, seed=16)
        if u > 0.5: p_hero(im, "SpokeIsHere", 80, G)
        if u > 0.8: d.rectangle([250, G - 100, 251, G - 60], fill=(60, 60, 60, 255)); d.rectangle([252, G - 100, 270, G - 88], fill=FACTIONS["null"]["c"] + (255,))
    elif kind == "farlands":
        for i in range(30):
            c = [(110, 160, 60), (130, 100, 70), (150, 150, 150)][i % 3]
            d.rectangle([150 + i * 5, 30 + (i * 13) % 30, 155 + i * 5, PH], fill=c + (255,))
        p_ground(d, G)
        for k in range(3):
            fx_ = lerp(-40, 200, seg(u, 0, 0.5)) + k * 40; fy_ = 30 + k * 16
            d.rectangle([fx_, fy_, fx_ + 22, fy_ + 10], fill=(50, 50, 56, 255)); d.rectangle([fx_ + 4, fy_ - 6, fx_ + 10, fy_], fill=(30, 30, 30, 255))
            if u > 0.25:
                ph = (tt * 1.5 + k * 0.3) % 1
                d.rectangle([fx_ + 8, fy_ + 10 + ph * 100, fx_ + 14, fy_ + 16 + ph * 100], fill=(210, 40, 30, 255))
        if u < 0.72: p_hero(im, "Wemmbu", 120, G); p_hero(im, "Jaden_MAN", 150, G)
        else:
            g = seg(u, 0.72, 1); x, y = lerp(120, 40, g), lerp(G, -20, g)
            for k in range(6): d.arc([x - 10 - k, y - 30 - k * 4, x + 10 + k, y - 20 + k * 2], 0, 300, fill=(90, 200, 210, 255))
            p_hero(im, "Wemmbu", x, y)
        p_army(d, "null", 8, 20, 100, G, tt, seed=17)
        for k in range(int(5 * seg(u, 0.3, 0.8))): draw_boom(d, 180 + k * 20, G - 4, 12, (tt * 2 + k * 0.3) % 1, k)
    elif kind == "warden_rain":
        p_ground(d, G, (110, 40, 40), (70, 30, 30))
        sc = seg(u, 0.5, 0.9)
        r = random.Random(18)
        for i in range(24):
            x0 = 20 + i * 11; dx = (x0 - 150) * sc * 0.8
            p_troop(d, x0 + dx + r.uniform(-2, 2), G, "nether", tt * 9 + i)
        p_hero(im, "ClownPierce", 150 + 0, G) if u < 0.6 else p_hero(im, "ClownPierce", lerp(150, 330, seg(u, 0.6, 1)), G)
        for k in range(4):
            ph = seg(u, 0.45 + k * 0.06, 0.6 + k * 0.06); x = 60 + k * 55
            y = lerp(-30, G, ph * ph)
            d.rectangle([x - 8, y - 22, x + 8, y], fill=(16, 40, 56, 255)); d.rectangle([x - 4, y - 16, x + 4, y - 10], fill=(40, 220, 230, 255))
            if ph >= 1:
                rr = 10 + ((tt * 60 + k * 17) % 50); d.ellipse([x - rr, y - 10 - rr * 0.5, x + rr, y - 10 + rr * 0.5], outline=(80, 255, 255, 200), width=2)
        if u > 0.35: d.line([(0, 8), (PW, 8)], fill=(147, 51, 234, 160), width=3)
    elif kind == "caves_ice":
        d.polygon([(0, PH), (0, 40), (60, 10), (130, 50), (200, 0), (PW, 30), (PW, PH)], fill=(110, 110, 116, 255))
        d.polygon([(60, 10), (74, 26), (46, 26)], fill=(240, 244, 250, 255)); d.polygon([(200, 0), (216, 18), (184, 18)], fill=(240, 244, 250, 255))
        d.ellipse([110, G - 40, 170, G + 10], fill=(16, 16, 20, 255))
        d.rectangle([0, G, PW, G + 6], fill=(170, 210, 245, 255)); d.rectangle([0, G + 6, PW, PH], fill=(80, 80, 86, 255))
        for k in range(3):
            x = (tt * 120 + k * 100) % 360 - 40; d.polygon([(x, G - 2), (x + 16, G - 2), (x + 13, G + 2), (x + 3, G + 2)], fill=(140, 100, 60, 255))
        nN = max(1, int(14 * (1 - seg(u, 0.4, 0.9)))); p_army(d, "nether", nN, 190, 190 + nN * 7, G, tt, seed=19)
        p_army(d, "ally", 9, lerp(20, 120, seg(u, 0.2, 0.6)), lerp(90, 190, seg(u, 0.2, 0.6)), G, tt, seed=20)
        for k, nm in enumerate(["Yungyx", "ParrotX2", "Saparata"]): p_hero(im, nm, lerp(40, 140, seg(u, 0.2, 0.6)) + k * 18, G)
    elif kind == "fleet":
        for y in range(G - 20, PH, 4): d.line([(0, y), (PW, y)], fill=mix((40, 70, 150), (20, 40, 100), (y - G + 20) / 50) + (255,))
        d.rectangle([110, G - 4, 180, G + 20], fill=(60, 110, 100, 255)); d.rectangle([126, G - 14, 164, G], fill=(99, 171, 158, 255))
        for k in range(3):
            x = lerp(330, 190, seg(u, 0, 0.5)) + k * 34; y = G - 22 + k * 3
            d.polygon([(x, y), (x + 32, y), (x + 26, y + 10), (x + 6, y + 10)], fill=(70, 30, 26, 255)); d.line([(x + 16, y - 24), (x + 16, y)], fill=(200, 200, 200, 255)); d.polygon([(x + 16, y - 24), (x + 28, y - 12), (x + 16, y - 12)], fill=(220, 38, 38, 255))
        for k in range(2):
            x = lerp(20, -20, seg(u, 0.75, 1)) + k * 40; y = G - 20
            d.polygon([(x, y), (x + 30, y), (x + 24, y + 10), (x + 6, y + 10)], fill=(110, 80, 50, 255)); d.line([(x + 15, y - 22), (x + 15, y)], fill=(200, 200, 200, 255)); d.polygon([(x + 15, y - 22), (x + 3, y - 10), (x + 15, y - 10)], fill=FACTIONS["ally"]["c"] + (255,))
        for k in range(6):
            ph = (tt * 0.9 + k * 0.17) % 1; x0_, x1_ = (220, 40) if k % 2 else (50, 220)
            x = lerp(x0_, x1_, ph); y = G - 30 - math.sin(ph * math.pi) * 60; d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(30, 30, 30, 255))
        draw_blimp(d, lerp(60, 120, u), 30, 1.2, FACTIONS["ally"]["c"])
    elif kind == "mist_retreat":
        p_ground(d, G, (230, 234, 238), (120, 110, 100))
        for i in range(8): x = 10 + i * 36; d.polygon([(x, G), (x + 10, G - 50 - (i % 3) * 12), (x + 20, G)], fill=(40, 66, 46, 255))
        for k in range(3): draw_ghast(d, lerp(300, -30, seg(u, 0, 0.8)) + k * 40, 34 + k * 10, 1.3)
        p_army(d, "ally", 6, lerp(200, 20, seg(u, 0, 0.7)), lerp(260, 80, seg(u, 0, 0.7)), G, tt, seed=21)
        p_army(d, "nether", 10, lerp(330, 200, seg(u, 0.2, 0.8)), 330, G, tt, seed=22)
        sx = 190 if u > 0.55 else lerp(260, 190, seg(u, 0.2, 0.55))
        p_hero(im, "ShoeBilly_", sx, G)
        if u > 0.6:
            d.rectangle([sx - 11, G - 34, sx + 11, G + 1], outline=(220, 38, 38, 255), width=2)
            p_label(d, sx - 26, G - 48, "CAPTURED", (255, 120, 120))
        fog = Image.new("RGBA", (PW, PH), (236, 240, 244, 70)); im.alpha_composite(fog)
    return im.resize((PW * 2, PH * 2), Image.NEAREST)

