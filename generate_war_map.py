#!/usr/bin/env python3
"""generate_war_map.py (v4) - "The Unstable SMP Wars", a map documentary, 1920x1080, 30 fps.

Style copies the reference "Clown's Invasion Explained (MAP Animation)":
  - the REAL wiki Spawn Kingdom map item (Map:Spawn Kingdom, 286x240 map pixels) drawn as crisp pixel art
    inside its cream map-item frame, with pixel-crisp faction territory on top;
  - around it, the wider world from the wiki's Unstable Landmark Map, darkened into a blueprint backdrop
    with its landmarks (Mafia City, Proton, the Zam Empire, ...) and signposts to the far places;
  - banners + pins + pixel-font labels, soldier swarms, skin heads, red-line callouts, centre cards,
    timers, a POV window and a CITIES FALLEN list.
The story (story.py) follows the wiki's battle pages and episode summaries, beat by beat.

    python3 generate_war_map.py               # full render -> unstable_smp_war_map.mp4 (video only)
    python3 generate_war_map.py --still 12.5  # PNG still(s)
"""
import math, os, sys, subprocess, random, time, base64, zlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data") if os.path.isdir(os.path.join(HERE, "data")) else HERE
sys.path.insert(0, HERE)
import pixelfont as pf
import pipscenes as PS
from story import *          # timeline data
from story import _cell

W, H, FPS = 1920, 1080, 30
NFRAMES = int(round(DUR * FPS))
OUT = os.path.join(HERE, "unstable_smp_war_map.mp4")
GU, GV = 286, 240                                # wiki map item, in map cells
CS = 12                                          # px per cell in the map layer
SU0, SV0, SNU, SNV = -40, -50, 390, 340          # map layer + territory grid extent (cells)
import worldmap as WM
OS = 1.5                                         # px per cell in the outer-world layer
OU0, OV0 = -760, -760                            # outer world: researched places on a log distance scale
ONU, ONV = 2180, 2020
BLOCKS_PER_CELL = WM.BPC                         # kingdom = +-10,000 blocks across the map item

FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
_FC = {}
def F(size, path=FONT_B):
    k = (path, size)
    if k not in _FC: _FC[k] = ImageFont.truetype(path, size)
    return _FC[k]

def clamp(x, a=0.0, b=1.0): return a if x < a else b if x > b else x
def ease(x):
    x = clamp(x); return 4 * x * x * x if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2
def eout(x): x = clamp(x); return 1 - (1 - x) ** 3
def eback(x):
    x = clamp(x); c = 1.7; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def lerp(a, b, u): return a + (b - a) * u
def seg(t, t0, t1): return clamp((t - t0) / (t1 - t0)) if t1 > t0 else float(t >= t0)
def win(t, t0, t1, fi=0.35, fo=0.35): return min(seg(t, t0, t0 + fi), 1 - seg(t, t1 - fo, t1))
def mix(c1, c2, u): return tuple(int(lerp(a, b, u)) for a, b in zip(c1, c2))
def lighten(c, u): return mix(c, (255, 255, 255), u)
def darken(c, u): return mix(c, (0, 0, 0), u)
def rgba(c, a): return (int(c[0]), int(c[1]), int(c[2]), int(clamp(a, 0, 255)))

FKEYS = list(FACTIONS); FIDX = {k: i for i, k in enumerate(FKEYS)}
CKEYS = list(CITIES)
SKINS = sorted(f[:-4] for f in os.listdir(os.path.join(DATA, "skins")) if f.endswith(".png"))

# ============================================================================= WORLD BUILD
def fbm(gw, gh, seed, octaves=5, base=3):
    rng = np.random.default_rng(seed); out = np.zeros((gh, gw)); amp = 1.0; tot = 0.0
    for o in range(octaves):
        nx = base * 2 ** o; ny = max(2, int(round(nx * gh / gw)))
        g = rng.random((ny + 1, nx + 1))
        z = ndimage.zoom(g, (gh / (ny + 1), gw / (nx + 1)), order=3, mode="nearest")[:gh, :gw]
        if z.shape != (gh, gw): z = np.pad(z, ((0, gh - z.shape[0]), (0, gw - z.shape[1])), mode="edge")
        out += amp * z; tot += amp; amp *= 0.5
    out /= tot; return (out - out.min()) / (out.max() - out.min() + 1e-9)

def load_map():
    """The wiki map item, label-free, in its original palette (one colour per map pixel)."""
    L = open(os.path.join(DATA, "skhi.txt")).read().split("\n")
    pal = np.array([[int(c[i:i + 2], 16) for i in (0, 2, 4)] for c in L[1][4:].split(",")], float)
    idx = np.frombuffer(zlib.decompress(base64.b64decode(L[2][4:])), np.uint8).reshape(GV, GU).copy()
    inner8 = np.load(os.path.join(DATA, "sk_inner.npy"))
    vv, uu = np.mgrid[0:GV, 0:GU]
    gx = (88 + 4 * uu + 2) // 8; gy = (56 + 4 * vv + 2) // 8
    inner = inner8[np.clip(gy, 0, inner8.shape[0] - 1), np.clip(gx, 0, inner8.shape[1] - 1)]
    markers = {"Spawn": (584, 507), "Capitol City": (386, 491), "Northern Council": (533, 621), "Steampunk City": (273, 817),
               "Ironclad City": (783, 865), "Newtopia": (264, 266), "Highwater city": (921, 372), "LAW City": (848, 129),
               "Merchant City": (1046, 516), "Fort Feather": (1155, 525)}
    for nm, (px, py) in markers.items():
        u, v = _cell(px, py); half = len(nm) * (1.25 if nm == "Fort Feather" else 2.1) + 3
        boxes = [(int(v + 0), int(v + 12), int(u - half), int(u + half + 1)), (int(v - 11), int(v + 2), int(u - 4), int(u + 5))]
        for (a, b_, c, d_) in boxes:
            a, c = max(a, 0), max(c, 0); b_, d_ = min(b_, GV), min(d_, GU)
            hgt = b_ - a
            src = a - hgt - 2 if a - hgt - 2 >= 0 else b_ + 2
            patch = idx[src:src + hgt, c:d_]
            if patch.shape == (hgt, d_ - c): idx[a:b_, c:d_] = patch
    col = pal[idx]
    m = col.mean(-1, keepdims=True)
    col = np.clip((m + (col - m) * 1.18 - 128) * 1.08 + 132, 0, 255)          # a touch more saturation / contrast
    return col, inner

def build_maplayer():
    """Crisp map item + cream frame + drop shadow, RGBA on the (SNU x SNV) cell grid at CS px/cell."""
    col, inner = load_map()
    grid = np.zeros((SNV, SNU, 4), np.float32)
    oy, ox = -SV0, -SU0
    ins = np.zeros((SNV, SNU), bool); ins[oy:oy + GV, ox:ox + GU] = inner
    grid[oy:oy + GV, ox:ox + GU, :3] = col
    d = ndimage.distance_transform_edt(~ins)
    rng = np.random.default_rng(3)
    noise = rng.random((SNV, SNU))
    frame = (d > 0) & (d <= 4.6)
    cream = np.array((214, 196, 146), np.float32)
    fc = cream[None, None, :] * (0.94 + 0.08 * noise[..., None])
    fc = np.where(((d > 0) & (d <= 1.2))[..., None], np.array((172, 148, 102), np.float32), fc)
    fc = np.where(((d > 3.6) & (d <= 4.6))[..., None], np.array((150, 124, 84), np.float32), fc)
    grid[frame, :3] = fc[frame]
    out = (d > 4.6) & (d <= 5.8); grid[out, :3] = (64, 48, 30)
    grid[ins | frame | out, 3] = 255
    # drop shadow
    solid = (d <= 5.8).astype(np.float32)
    sh = ndimage.shift(solid, (2.0, 2.4), order=1)
    sh = ndimage.gaussian_filter(sh, 1.4) * (1 - solid)
    grid[..., 3] = np.maximum(grid[..., 3], sh * 150)
    # ---- researched kingdom detail, drawn in map-item pixels (see worldmap.py / gemini_geo.md)
    ov = Image.new("RGBA", (SNU, SNV), (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
    def q(uv): return (uv[0] - SU0, uv[1] - SV0)
    # kingdom border wall just inside the map-item frame
    dd_in = ndimage.distance_transform_edt(ins)
    wall = (dd_in > 2.2) & (dd_in <= 3.4)
    wall_rgba = np.zeros((SNV, SNU, 4), np.uint8); wall_rgba[wall] = (78, 74, 70, 255)
    crenel = wall & ((np.add.outer(np.arange(SNV), np.arange(SNU)) % 3) == 0); wall_rgba[crenel] = (150, 146, 138, 255)
    ov = Image.alpha_composite(ov, Image.fromarray(wall_rgba, "RGBA")); od = ImageDraw.Draw(ov)
    for kind, pts in WM.LINES:
        P_ = [q(p) for p in pts]
        if kind == "river":
            od.line(P_, fill=(52, 86, 196, 255), width=3, joint="curve"); od.line(P_, fill=(80, 120, 226, 255), width=1)
        elif kind == "road":
            od.line(P_, fill=(120, 116, 108, 255), width=2)
        elif kind == "rail":
            od.line(P_, fill=(96, 70, 44, 255), width=2); od.line(P_, fill=(170, 170, 176, 255), width=1)
        elif kind == "tunnel":
            dense = []
            for a_, b_ in zip(P_, P_[1:]):
                L = max(1, int(math.hypot(b_[0] - a_[0], b_[1] - a_[1])))
                dense += [(lerp(a_[0], b_[0], i / L), lerp(a_[1], b_[1], i / L)) for i in range(L)]
            for i, (x, y) in enumerate(dense):
                if (i // 2) % 2 == 0: od.point((x, y), fill=(70, 46, 28, 255))
    for (u, v) in WM.MOUNTAINS:
        x, y = q((u, v))
        od.polygon([(x, y - 3), (x + 3, y + 1), (x - 3, y + 1)], fill=(124, 120, 116, 255), outline=(70, 66, 62, 255))
        od.point((x, y - 2), fill=(240, 244, 250, 255))
    sx_, sy_ = q(WM.CITY["spawn"])
    od.ellipse([sx_ - 13, sy_ - 11, sx_ + 13, sy_ + 11], outline=(150, 146, 140, 255), width=1)       # the spawn wall
    for k in range(12):
        a_ = k / 12 * 2 * math.pi; od.rectangle([sx_ + 13 * math.cos(a_) - 0.5, sy_ + 11 * math.sin(a_) - 0.5, sx_ + 13 * math.cos(a_) + 0.5, sy_ + 11 * math.sin(a_) + 0.5], fill=(90, 86, 80, 255))
    x, y = q(WM.BRIDGE); od.rectangle([x - 2, y - 1, x + 2, y], fill=(150, 108, 62, 255))
    x, y = q((216, 162)); od.rectangle([x, y - 2, x, y], fill=(240, 240, 236, 255)); od.point((x, y - 3), fill=(255, 220, 80, 255))
    x, y = q((230, 168)); od.ellipse([x - 3, y - 2, x + 3, y + 2], fill=(110, 150, 70, 255), outline=(206, 194, 140, 255))
    x, y = q((190, 210)); od.rectangle([x, y - 3, x + 1, y + 3], fill=(150, 108, 62, 255))
    x, y = q((214, 74)); od.rectangle([x - 1, y - 1, x + 1, y + 1], fill=(236, 232, 220, 255)); od.point((x - 2, y + 2), fill=(236, 232, 220, 255)); od.point((x + 2, y + 2), fill=(236, 232, 220, 255))
    x, y = q((153, 12)); od.rectangle([x, y - 2, x, y], fill=(200, 200, 196, 255)); od.point((x, y - 3), fill=(250, 210, 60, 255))
    ovn = np.asarray(ov).astype(np.float32); a_ = ovn[..., 3:4] / 255
    grid[..., :3] = grid[..., :3] * (1 - a_) + ovn[..., :3] * a_
    grid[..., 3] = np.maximum(grid[..., 3], ovn[..., 3])
    big = np.repeat(np.repeat(grid, CS, 0), CS, 1).astype(np.uint8)
    img = Image.fromarray(big, "RGBA")
    return img, ins

def _blob(d, cx, cy, r, fill, outline, seed, rough=0.28, n=40):
    rr = random.Random(seed); ph = [rr.random() * 6.28 for _ in range(4)]
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        k = 1 + rough * (0.5 * math.sin(3 * a + ph[0]) + 0.3 * math.sin(5 * a + ph[1]) + 0.2 * math.sin(9 * a + ph[2]))
        pts.append((cx + math.cos(a) * r * k, cy + math.sin(a) * r * k * 0.86))
    d.polygon(pts, fill=fill, outline=outline)
    return pts

BIOME = {"crater": ((96, 132, 62), (60, 50, 44)), "castle": ((104, 140, 70), None), "town": ((120, 150, 76), None),
         "ruin": ((122, 112, 92), None), "caves": ((70, 74, 80), (20, 22, 26)), "pit": ((40, 52, 60), (10, 40, 50)),
         "swamp": ((76, 96, 60), None), "walled": ((150, 140, 110), None), "mafia": ((110, 96, 110), None),
         "cinder": ((178, 150, 80), None), "desert": ((214, 196, 140), None), "tree": ((60, 120, 50), None),
         "prison": ((60, 56, 64), None), "jungle": ((40, 128, 40), None), "sea": ((30, 70, 150), None),
         "guardian": ((70, 140, 150), None), "amplified": ((130, 130, 136), None), "mist": ((210, 220, 232), None),
         "house": ((110, 150, 80), None), "farlands": ((90, 120, 70), None)}

def build_outer():
    """Researched world beyond the kingdom: dark sea, distance rings (log scale) and every far place as an island."""
    W_, H_ = int(ONU * OS), int(ONV * OS)
    rng = np.random.default_rng(7)
    n = fbm(W_ // 4, H_ // 4, 5, 6, 5)
    base = np.stack([8 + 10 * n, 14 + 16 * n, 28 + 26 * n], -1)
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).resize((W_, H_), Image.BICUBIC)
    d = ImageDraw.Draw(img, "RGBA")
    def Q(u, v): return ((u - OU0) * OS, (v - OV0) * OS)
    sx, sy = Q(*WM.SPAWN_CELL)
    for k in range(-30, 31):          # faint blueprint grid
        x = sx + k * 100 * OS; y = sy + k * 100 * OS
        d.line([(x, 0), (x, H_)], fill=(36, 54, 84, 120), width=1); d.line([(0, y), (W_, y)], fill=(36, 54, 84, 120), width=1)
    for R in WM.RINGS:
        r = WM.r_of(R) * OS
        for i in range(180):
            if i % 2: continue
            a0, a1 = i * 2, i * 2 + 2
            d.arc([sx - r, sy - r, sx + r, sy + r], a0, a1, fill=(90, 130, 190, 80), width=2)
    # the Great Sea and other big regions first
    for (nm, x, z, kind, size, note, cert) in WM.FAR:
        if kind not in ("sea", "amplified", "mist", "farlands"): continue
        u, v = WM.proj(x, z); cx, cy = Q(u, v); r = size * OS
        col, ol = BIOME[kind]
        if kind == "farlands":
            for j in range(26):
                yy = cy - r * 2.6 + j * r * 0.2
                d.rectangle([cx - r * 0.25 + (j % 3) * 6, yy, cx + r * 0.6, yy + r * 0.15], fill=(70 + (j % 4) * 14, 104 + (j % 3) * 10, 60, 255))
            d.rectangle([cx - r * 0.3, cy - r * 2.6, cx - r * 0.25, cy + r * 2.6], fill=(200, 200, 200, 200))
            continue
        _blob(d, cx, cy, r, col + (230,), (col[0] // 2, col[1] // 2, col[2] // 2, 255), zlib.crc32(nm.encode()) % 999, 0.35, 64)
        if kind == "sea":
            for i in range(30):
                a = rng.random() * 6.28; rr_ = r * 0.8 * math.sqrt(rng.random())
                ix, iy = cx + math.cos(a) * rr_, cy + math.sin(a) * rr_ * 0.8
                _blob(d, ix, iy, 3 + rng.random() * 6, (196, 186, 130, 255), None, i, 0.4, 14)
        if kind == "amplified":
            for i in range(60):
                a = rng.random() * 6.28; rr_ = r * 0.85 * math.sqrt(rng.random())
                ix, iy = cx + math.cos(a) * rr_, cy + math.sin(a) * rr_ * 0.8; s = 4 + rng.random() * 8
                d.polygon([(ix, iy - s), (ix + s * 0.8, iy + s * 0.6), (ix - s * 0.8, iy + s * 0.6)], fill=(160, 160, 168, 255), outline=(90, 90, 96, 255))
                d.polygon([(ix, iy - s), (ix + s * 0.3, iy - s * 0.4), (ix - s * 0.3, iy - s * 0.4)], fill=(240, 244, 250, 255))
        if kind == "mist":
            for i in range(40):
                a = rng.random() * 6.28; rr_ = r * math.sqrt(rng.random())
                ix, iy = cx + math.cos(a) * rr_, cy + math.sin(a) * rr_ * 0.8; s = 6 + rng.random() * 14
                d.ellipse([ix - s, iy - s * 0.5, ix + s, iy + s * 0.5], fill=(236, 240, 246, 90))
    # routes
    for (nm, pts, style) in WM.ROUTES:
        P_ = [Q(*WM.proj(x, z)) for (x, z) in pts]
        dense = []
        for (a_, b_) in zip(P_, P_[1:]):
            for i in range(40): dense.append((lerp(a_[0], b_[0], i / 40), lerp(a_[1], b_[1], i / 40)))
        col = {"ice": (150, 210, 255, 220), "boat": (248, 198, 44, 200), "nether": (220, 60, 50, 200), "rail": (170, 120, 70, 230)}[style]
        for i in range(0, len(dense) - 1, 2):
            d.line([dense[i], dense[i + 1]], fill=col, width=3)
    # places
    for (nm, x, z, kind, size, note, cert) in WM.FAR:
        if kind in ("sea", "amplified", "mist", "farlands"): continue
        u, v = WM.proj(x, z); cx, cy = Q(u, v); r = size * OS * 1.5
        col, ol = BIOME[kind]
        rr = random.Random(zlib.crc32(nm.encode()) % 9999)
        _blob(d, cx, cy, r * 1.25, (196, 184, 130, 255), None, zlib.crc32(nm.encode()) % 997, 0.3, 30)          # beach
        pts = _blob(d, cx, cy, r, col + (255,), (40, 36, 30, 255), zlib.crc32(nm.encode()) % 991, 0.3, 30)
        for i in range(int(size * 3)):
            a = rr.random() * 6.28; q = r * 0.75 * math.sqrt(rr.random()); s = 2 + rr.random() * 3
            px_, py_ = cx + math.cos(a) * q, cy + math.sin(a) * q * 0.86
            c2 = tuple(max(0, min(255, int(c * (0.75 + 0.5 * rr.random())))) for c in col)
            d.rectangle([px_ - s, py_ - s, px_ + s, py_ + s], fill=c2 + (255,))
        if kind in ("crater", "caves", "pit"):
            d.ellipse([cx - r * 0.45, cy - r * 0.4, cx + r * 0.45, cy + r * 0.4], fill=(24, 22, 26, 255), outline=(10, 10, 12, 255))
        if kind in ("walled", "castle", "cinder", "mafia", "prison", "town", "ruin", "jungle", "guardian"):
            w_ = r * 0.5
            wc = {"ruin": (90, 84, 80), "mafia": (60, 40, 60), "prison": (30, 26, 34), "cinder": (60, 30, 24), "jungle": (110, 110, 104)}.get(kind, (140, 136, 126))
            d.rectangle([cx - w_, cy - w_ * 0.8, cx + w_, cy + w_ * 0.8], outline=wc + (255,), width=max(2, int(OS * 1.2)))
            for i in range(6):
                hx = cx + rr.uniform(-w_ * 0.7, w_ * 0.7); hy = cy + rr.uniform(-w_ * 0.55, w_ * 0.55)
                d.rectangle([hx - 3, hy - 3, hx + 3, hy + 3], fill=(150 + rr.randint(0, 80), 70 + rr.randint(0, 60), 50, 255))
        if kind == "tree":
            d.ellipse([cx - r * 0.5, cy - r * 0.5, cx + r * 0.5, cy + r * 0.5], fill=(30, 90, 30, 255), outline=(16, 50, 16, 255))
    return img

# ============================================================================= TERRITORY (pixel-crisp, per map cell)
class Territory:
    def __init__(self, ins):
        vv, uu = np.mgrid[0:SNV, 0:SNU].astype(float)
        uu += SU0; vv += SV0
        nz = (fbm(SNU, SNV, 41, 5, 6) - 0.5) * 14 + (fbm(SNU, SNV, 42, 4, 18) - 0.5) * 5
        best = np.full(uu.shape, 1e9); lab = np.full(uu.shape, -1); dseed = np.zeros(uu.shape)
        for i, k in enumerate(CKEYS):
            C = CITIES[k]
            u, v = C["uv"]; dd = np.hypot(uu - u, vv - v)
            if C.get("out"):
                ok = (dd + nz * 0.4 < 10 * C["w"]) & ~ins
            else:
                w = dd / C["w"] + nz
                ok = (w < best) & (w < 44) & ins
                best[ok] = w[ok]
            lab[ok] = i; dseed[ok] = dd[ok]
        self.lab = lab; self.dseed = dseed; self.maxd = {}
        for i, k in enumerate(CKEYS):
            m = lab == i; self.maxd[i] = float(dseed[m].max()) if m.any() else 1.0
        self.events = {k: sorted([(t, f) for (t, c, f) in FLIPS if c == k]) for k in CKEYS}
        self.FLIP = 1.6
        self._key = None; self._img = None
        self.cols = np.array([FACTIONS[k]["c"] for k in FKEYS], np.float32)

    def owner_state(self, t):
        st = []
        for k in CKEYS:
            C = CITIES[k]
            prev = cur = C["own"]; r = 9.0
            if t < C.get("show", -1): prev = cur = "none"
            else:
                for (tf, fk) in self.events[k]:
                    if t >= tf + self.FLIP: prev = cur = fk
                    elif t >= tf: prev, cur, r = cur, fk, eout((t - tf) / self.FLIP) * 1.08; break
                    else: break
            st.append((prev, cur, r))
        return st

    def owner_of(self, k, t):
        o = CITIES[k]["own"]
        for (tf, fk) in self.events[k]:
            if t >= tf + 0.35: o = fk
        return o

    def image(self, t):
        st = self.owner_state(t)
        key = tuple((a, b, round(r, 2) if r < 2 else 9) for a, b, r in st)
        if key == self._key: return self._img
        own = np.full(self.lab.shape, -1); front = np.zeros(self.lab.shape, bool)
        for i, (a, b, r) in enumerate(st):
            m = self.lab == i
            if not m.any(): continue
            own[m] = FIDX[a]
            if r < 2:
                lim = r * self.maxd[i]
                own[m & (self.dseed <= lim)] = FIDX[b]
                front |= m & (np.abs(self.dseed - lim) < 1.6)
        own[own == FIDX["none"]] = -1
        A = np.zeros(own.shape, np.float32); rgb = np.zeros(own.shape + (3,), np.float32)
        has = own >= 0
        rgb[has] = self.cols[own[has]]
        fa = np.array([{"nether": 0.50, "null": 0.46, "caves": 0.44, "law": 0.42}.get(k, 0.42) for k in FKEYS], np.float32)
        A[has] = fa[own[has]]
        pad = np.pad(own, 1, constant_values=-1)
        edge = has & ((pad[:-2, 1:-1] != own) | (pad[2:, 1:-1] != own) | (pad[1:-1, :-2] != own) | (pad[1:-1, 2:] != own))
        rgb[edge] = rgb[edge] * 0.55 + 255 * 0.45; A[edge] = 0.92
        fr = front & has
        rgb[fr] = 255; A[fr] = 0.95
        im = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), A * 255]).astype(np.uint8), "RGBA")
        self._key = key; self._img = im
        return im

# ============================================================================= SPRITES
def load_skins():
    figs, heads = {}, {}
    for n in SKINS:
        im = Image.open(os.path.join(DATA, "skins", n + ".png")).convert("RGBA"); figs[n] = im; heads[n] = im.crop((4, 0, 12, 8))
    return figs, heads

def make_banner(kind):
    im = Image.new("RGBA", (10, 20), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 9, 0], fill=(120, 88, 50, 255))
    if kind == "royal":
        d.rectangle([0, 1, 9, 19], fill=(46, 96, 210, 255)); d.polygon([(2, 10), (2, 5), (3, 7), (5, 4), (7, 7), (8, 5), (8, 10)], fill=(250, 204, 21, 255))
        d.rectangle([0, 17, 9, 19], fill=(250, 204, 21, 255))
    elif kind == "cinder":
        d.rectangle([0, 1, 9, 19], fill=(30, 24, 26, 255)); d.polygon([(5, 4), (8, 11), (6, 15), (4, 15), (2, 11)], fill=(240, 120, 30, 255))
        d.polygon([(5, 8), (7, 12), (5, 14), (3, 12)], fill=(255, 220, 80, 255)); d.rectangle([0, 1, 1, 19], fill=(200, 150, 30, 255)); d.rectangle([8, 1, 9, 19], fill=(200, 150, 30, 255))
    elif kind == "caves":
        d.rectangle([0, 1, 9, 19], fill=(14, 40, 48, 255)); d.ellipse([2, 6, 7, 12], fill=(40, 220, 200, 255)); d.rectangle([4, 8, 5, 10], fill=(8, 20, 24, 255))
        d.rectangle([0, 16, 9, 19], fill=(30, 120, 120, 255))
    elif kind == "nether":
        d.rectangle([0, 1, 9, 19], fill=(236, 236, 236, 255)); d.polygon([(5, 5), (8, 10), (5, 15), (2, 10)], fill=(24, 24, 24, 255))
        d.point([(4, 10), (6, 10)], fill=(236, 236, 236, 255))
    elif kind == "null":
        d.rectangle([0, 1, 9, 19], fill=(110, 50, 180, 255)); d.ellipse([2, 7, 7, 12], fill=(10, 8, 14, 255)); d.point([(4, 9), (5, 9)], fill=(220, 140, 255, 255))
    elif kind == "law":
        d.rectangle([0, 1, 9, 19], fill=(60, 110, 160, 255)); d.rectangle([3, 5, 6, 13], fill=(200, 236, 255, 255)); d.rectangle([2, 7, 7, 8], fill=(200, 236, 255, 255))
    elif kind == "white":
        d.rectangle([0, 1, 9, 19], fill=(244, 244, 240, 255)); d.rectangle([0, 1, 9, 2], fill=(210, 210, 206, 255))
    else:
        d.rectangle([0, 1, 9, 19], fill=(110, 110, 110, 255)); d.line([(2, 4), (7, 15)], fill=(60, 60, 60, 255)); d.line([(7, 4), (2, 15)], fill=(60, 60, 60, 255))
    return im

def make_icon(kind, s=1):
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    if kind == "portal":
        d.rectangle([3, 0, 12, 15], fill=(18, 12, 28, 255)); d.rectangle([5, 2, 10, 13], fill=(130, 50, 220, 255))
        d.point([(6, 4), (8, 8), (9, 5), (7, 11)], fill=(220, 160, 255, 255))
    elif kind == "stronghold":
        d.rectangle([2, 4, 13, 13], fill=(40, 70, 60, 255)); d.rectangle([3, 5, 12, 12], fill=(220, 214, 160, 255))
        d.rectangle([5, 7, 10, 10], fill=(16, 40, 40, 255)); d.point([(7, 8), (8, 9)], fill=(80, 220, 180, 255))
    elif kind == "villager":
        d.rectangle([4, 0, 11, 7], fill=(170, 120, 90, 255)); d.rectangle([7, 4, 8, 9], fill=(150, 100, 70, 255)); d.point([(5, 3), (10, 3)], fill=(40, 120, 40, 255))
        d.rectangle([3, 8, 12, 15], fill=(110, 80, 50, 255))
    elif kind == "tnt":
        d.rectangle([3, 3, 12, 12], fill=(210, 40, 30, 255)); d.rectangle([3, 6, 12, 9], fill=(240, 240, 240, 255))
    elif kind == "crown":
        d.polygon([(1, 13), (1, 4), (4, 8), (8, 2), (12, 8), (15, 4), (15, 13)], fill=(250, 204, 21, 255), outline=(150, 100, 10, 255))
    elif kind == "chains":
        for y in range(0, 16, 4): d.ellipse([5, y, 10, y + 5], outline=(190, 190, 200, 255), width=2)
    elif kind == "web":
        d.line([(1, 1), (14, 14)], fill=(240, 240, 240, 255)); d.line([(1, 14), (14, 1)], fill=(240, 240, 240, 255)); d.line([(8, 0), (8, 15)], fill=(240, 240, 240, 255))
        d.line([(0, 8), (15, 8)], fill=(240, 240, 240, 255)); d.ellipse([3, 3, 12, 12], outline=(230, 230, 230, 255))
    elif kind == "clock":
        d.ellipse([1, 1, 14, 14], fill=(240, 240, 240, 255), outline=(60, 60, 60, 255)); d.line([(8, 8), (8, 3)], fill=(30, 30, 30, 255), width=2); d.line([(8, 8), (11, 10)], fill=(30, 30, 30, 255), width=2)
    elif kind == "cannon":
        d.rectangle([2, 6, 13, 14], fill=(60, 60, 66, 255)); d.rectangle([5, 1, 10, 8], fill=(150, 60, 220, 255)); d.point([(7, 3), (8, 5)], fill=(240, 200, 255, 255))
    elif kind == "boat":
        d.polygon([(0, 7), (15, 7), (12, 12), (3, 12)], fill=(130, 90, 50, 255)); d.line([(2, 7), (13, 7)], fill=(170, 120, 70, 255))
    elif kind == "drumstick":
        d.ellipse([5, 2, 14, 10], fill=(190, 110, 60, 255)); d.line([(6, 9), (2, 13)], fill=(240, 230, 210, 255), width=2)
    elif kind == "skull":
        d.rectangle([3, 2, 12, 11], fill=(230, 230, 220, 255)); d.rectangle([5, 6, 6, 7], fill=(20, 20, 20, 255)); d.rectangle([9, 6, 10, 7], fill=(20, 20, 20, 255))
        d.rectangle([5, 12, 10, 14], fill=(230, 230, 220, 255))
    elif kind == "tomb":
        P = ["..######..", ".#..##..#.", "#..####..#", "#.##..##.#", "####..####", "#.##..##.#", "#..####..#", ".#..##..#.", "..######..", ".........."]
        for y, row in enumerate(P):
            for x, ch in enumerate(row):
                if ch == "#": d.rectangle([x + 3, y + 3, x + 3, y + 3], fill=(200, 90, 240, 255))
    elif kind == "rod":
        for i in range(10): d.rectangle([2 + i, 13 - i, 3 + i, 14 - i], fill=(150, 100, 50, 255))
        d.line([(12, 4), (12, 12)], fill=(220, 220, 220, 255)); d.ellipse([9, 11, 15, 15], fill=(40, 160, 140, 255))
    return im.resize((16 * s, 16 * s), Image.NEAREST)

# ============================================================================= CAMERA
def camera(t):
    ks = CAM
    for (t0, u0, v0, w0), (t1, u1, v1, w1) in zip(ks, ks[1:]):
        if t0 <= t <= t1:
            e = ease((t - t0) / (t1 - t0)) if t1 > t0 else 1
            u, v = lerp(u0, u1, e), lerp(v0, v1, e)
            w = math.exp(lerp(math.log(w0), math.log(w1), e)); break
    else:
        _, u, v, w = ks[-1]
    u += 0.006 * w * math.sin(t * 0.21); v += 0.004 * w * math.cos(t * 0.17)
    h = w * H / W
    u = clamp(u, OU0 + w / 2, OU0 + ONU - w / 2); v = clamp(v, OV0 + h / 2, OV0 + ONV - h / 2)
    return u, v, w, h

def paste_layer(frame, img, ppc, L0u, L0v, cu0, cv0, wc, hc, resample, alpha=True):
    """Crop the camera window (in cells) out of a layer whose origin is (L0u, L0v) at ppc px/cell and paste it."""
    nu, nv = img.width / ppc, img.height / ppc
    a0 = max(cu0, L0u); b0 = max(cv0, L0v); a1 = min(cu0 + wc, L0u + nu); b1 = min(cv0 + hc, L0v + nv)
    if a1 <= a0 or b1 <= b0: return
    z = W / wc
    sx0, sy0 = (a0 - cu0) * z, (b0 - cv0) * z; sx1, sy1 = (a1 - cu0) * z, (b1 - cv0) * z
    ix0, iy0, ix1, iy1 = int(math.floor(sx0)), int(math.floor(sy0)), int(math.ceil(sx1)), int(math.ceil(sy1))
    ix1 = min(ix1, W); iy1 = min(iy1, H)
    if ix1 - ix0 < 1 or iy1 - iy0 < 1: return
    ua0 = cu0 + ix0 / z; va0 = cv0 + iy0 / z; ua1 = cu0 + ix1 / z; va1 = cv0 + iy1 / z
    box = ((ua0 - L0u) * ppc, (va0 - L0v) * ppc, (ua1 - L0u) * ppc, (va1 - L0v) * ppc)
    box = (max(0, box[0]), max(0, box[1]), min(img.width, box[2]), min(img.height, box[3]))
    if box[2] - box[0] < 0.5 or box[3] - box[1] < 0.5: return
    part = img.resize((ix1 - ix0, iy1 - iy0), resample, box=box)
    if alpha and part.mode == "RGBA": frame.paste(part, (ix0, iy0), part)
    else: frame.paste(part.convert("RGB"), (ix0, iy0))

# ============================================================================= DRAW HELPERS
def catmull(pts, n=16):
    if len(pts) == 1: return [pts[0]]
    if len(pts) == 2: return [(lerp(pts[0][0], pts[1][0], i / n), lerp(pts[0][1], pts[1][1], i / n)) for i in range(n + 1)]
    P = [pts[0]] + list(pts) + [pts[-1]]; out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for j in range(n):
            s = j / n; s2, s3 = s * s, s * s * s
            out.append(tuple(0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * s + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * s2 + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * s3) for k in (0, 1)))
    out.append(pts[-1]); return out

_path_cache = {}
def along_c(path, u):
    k = tuple(path)
    if k not in _path_cache:
        if len(path) == 1: _path_cache[k] = [path[0]] * 201
        else:
            dense = catmull(path); L = [0.0]
            for a, b in zip(dense, dense[1:]): L.append(L[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
            tab = []
            for i in range(201):
                tgt = i / 200 * L[-1]; j = 1
                while j < len(dense) - 1 and L[j] < tgt: j += 1
                f = (tgt - L[j - 1]) / max(L[j] - L[j - 1], 1e-6)
                tab.append((lerp(dense[j - 1][0], dense[j][0], f), lerp(dense[j - 1][1], dense[j][1], f)))
            _path_cache[k] = tab
    tab = _path_cache[k]; x = clamp(u) * 200; i = int(x); f = x - i
    if i >= 200: return tab[200]
    return (lerp(tab[i][0], tab[i + 1][0], f), lerp(tab[i][1], tab[i + 1][1], f))

def draw_soldier(d, x, y, fk, s, a=255, ph=0.0):
    c = FACTIONS[fk]["c"]; bob = math.sin(ph) * 0.6 * s
    if fk == "nether": body, head = (200, 40, 32), (36, 30, 34)
    elif fk == "null": body, head = (150, 76, 230), (28, 20, 40)
    elif fk == "caves": body, head = (30, 150, 140), (20, 40, 44)
    else: body, head = c, (226, 186, 150)
    d.rectangle([x - 1.2 * s, y - 6 * s + bob, x + 1.2 * s, y - 3.8 * s + bob], fill=rgba(head, a))
    d.rectangle([x - 1.4 * s, y - 3.8 * s + bob, x + 1.4 * s, y - 1.2 * s + bob], fill=rgba(body, a))
    d.rectangle([x - 1.2 * s, y - 1.2 * s, x + 1.2 * s, y], fill=rgba(darken(body, 0.55), a))

def draw_blimp(d, x, y, s, fcol, a=255):
    w, h = 30 * s, 11 * s
    d.ellipse([x - w / 2, y - h / 2, x + w / 2, y + h / 2], fill=(200, 200, 204, a), outline=(60, 60, 66, a), width=max(1, int(s)))
    d.rectangle([x - 6 * s, y + h / 2, x + 6 * s, y + h / 2 + 4 * s], fill=(110, 76, 40, a))
    d.polygon([(x - w / 2, y - 4 * s), (x - w / 2 - 7 * s, y - 8 * s), (x - w / 2 - 7 * s, y + 3 * s)], fill=rgba(fcol, a))

def draw_ghast(d, x, y, s, a=255):
    d.rectangle([x - 7 * s, y - 7 * s, x + 7 * s, y + 5 * s], fill=(238, 242, 246, a), outline=(140, 160, 180, a))
    d.rectangle([x - 7 * s, y - 1 * s, x + 7 * s, y + 1 * s], fill=(110, 170, 230, a))
    for i in range(-2, 3): d.line([(x + i * 3 * s, y + 5 * s), (x + i * 3 * s, y + 10 * s)], fill=(210, 214, 222, a), width=max(1, int(s)))

def draw_boom(d, x, y, r, ph, seed=0):
    rng = random.Random(seed); a = 255 * (1 - ph)
    d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 140, 40, int(a * 0.5)))
    d.ellipse([x - r * 0.55, y - r * 0.55, x + r * 0.55, y + r * 0.55], fill=(255, 236, 140, int(a * 0.85)))
    for i in range(12):
        ang = rng.random() * 6.28; dd = r * (0.5 + 1.2 * ph) * rng.random() + r * 0.4
        px, py = x + math.cos(ang) * dd, y + math.sin(ang) * dd; s = 2 + rng.random() * 5
        d.rectangle([px - s, py - s, px + s, py + s], fill=(70, 60, 54, int(a)))

def fade_img(im, a):
    if a >= 0.995: return im
    im = im.copy(); im.putalpha(im.getchannel("A").point(lambda v: int(v * a))); return im

def chip(frame, d, x, y, text, accent, hl=None, scale=3, alpha=1.0):
    if hl and hl in text:
        i = text.index(hl); parts = [(text[:i], (255, 255, 255)), (hl, accent), (text[i + len(hl):], (255, 255, 255))]
    else: parts = [(text, (255, 255, 255))]
    imgs = [pf.render(p, scale, c) for p, c in parts if p]
    tw = sum(im.width for im in imgs); th = imgs[0].height
    pad = 14
    bw, bh = tw + pad * 2 + 8, th + pad * 2 - 4
    x0, y0 = x - bw / 2, y - bh / 2
    d.rectangle([x0, y0, x0 + bw, y0 + bh], fill=(8, 10, 16, int(225 * alpha)))
    d.rectangle([x0, y0, x0 + 6, y0 + bh], fill=rgba(accent, 255 * alpha))
    cx = x0 + pad + 8
    for im in imgs:
        im = fade_img(im, alpha); frame.paste(im, (int(cx), int(y0 + pad - 2)), im); cx += im.width

def draw_arrow(d, pts, col, width, a=255, head=18):
    if len(pts) < 2: return
    d.line(pts, fill=rgba(darken(col, 0.5), a), width=width + 4, joint="curve")
    d.line(pts, fill=rgba(col, a), width=width, joint="curve")
    (x1, y1), (x2, y2) = pts[-2], pts[-1]
    ang = math.atan2(y2 - y1, x2 - x1)
    p1 = (x2 + math.cos(ang) * head * 0.6, y2 + math.sin(ang) * head * 0.6)
    p2 = (x2 + math.cos(ang + 2.5) * head, y2 + math.sin(ang + 2.5) * head)
    p3 = (x2 + math.cos(ang - 2.5) * head, y2 + math.sin(ang - 2.5) * head)
    d.polygon([p1, p2, p3], fill=rgba(col, a), outline=rgba(darken(col, 0.5), a))

# ============================================================================= NEWTOPIA INSET (Act III)
NT_U0, NT_V0, NT_NU, NT_NV = 31, 166, 26, 34      # compound window in map cells (front = north)
def build_newtopia():
    """Pixel inset of Newtopia: trapped mountains on three sides, three wall lines across the front."""
    S = 8; img = Image.new("RGBA", (NT_NU * S, NT_NV * S), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    rng = random.Random(5)
    for v in range(NT_NV):
        for u in range(NT_NU):
            x, y = u * S, v * S
            mtn = u < 5 or u >= NT_NU - 5 or v >= NT_NV - 3
            if mtn:
                g = rng.randint(96, 150); c = (g, g, g + 4)
                if rng.random() < 0.18: c = (236, 240, 246)
            elif v < 6: c = (96 + rng.randint(-8, 8), 136 + rng.randint(-8, 8), 66)          # approach meadow
            elif v < 21: c = (128 + rng.randint(-10, 10), 98 + rng.randint(-8, 8), 66)       # trampled dirt between the walls
            else: c = (176 + rng.randint(-10, 10), 170 + rng.randint(-10, 10), 158)          # the city
            d.rectangle([x, y, x + S - 1, y + S - 1], fill=c + (255,))
    for (u, v, w, h, c) in [(9, 24, 3, 2, (60, 90, 170)), (13, 23, 4, 3, (230, 228, 220)), (18, 25, 3, 2, (60, 150, 140)), (8, 28, 4, 2, (220, 214, 200)),
                            (15, 27, 3, 3, (200, 200, 210)), (11, 30, 3, 1, (90, 130, 190))]:
        d.rectangle([u * S, v * S, (u + w) * S - 1, (v + h) * S - 1], fill=c + (255,), outline=(70, 70, 76, 255))
    for k in range(18):          # archers' trees near the second wall
        u = rng.randint(6, NT_NU - 7); v = rng.choice([13, 14, 15, 16])
        d.ellipse([u * S, v * S, u * S + S * 1.4, v * S + S * 1.4], fill=(40, 100, 40, 255), outline=(20, 60, 20, 255))
    return img

WALL_V = [-11.0, -5.0, 1.0]       # wall lines relative to the Newtopia marker (outer, second, gate)
def draw_newtopia(frame, d, P, z, t, p):
    a = seg(t, p_t0(p), p_t0(p) + 0.8) * (1 - seg(t, p["t1"] - 0.8, p["t1"]))
    if a <= 0: return
    nu, nv = UV("newtopia")
    x0, y0 = P((NT_U0, NT_V0)); x1, y1 = P((NT_U0 + NT_NU, NT_V0 + NT_NV))
    if x1 < 0 or y1 < 0 or x0 > W or y0 > H: return
    im = NEWTOPIA.resize((max(1, int(x1 - x0)), max(1, int(y1 - y0))), Image.NEAREST)
    frame.paste(fade_img(im, a), (int(x0), int(y0)), fade_img(im, a))
    d.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], outline=rgba((20, 16, 12), 255 * a), width=3)
    tl = LABELS.get("NTL")
    if tl is None: tl = LABELS["NTL"] = pf.render("NEWTOPIA", 3, (244, 232, 200), (30, 26, 20))
    q0 = P((nu, NT_V0 + NT_NV - 2.2))
    d.rectangle([q0[0] - tl.width / 2 - 8, q0[1] - 4, q0[0] + tl.width / 2 + 8, q0[1] + tl.height + 4], fill=rgba((20, 16, 12), 170 * a))
    frame.paste(fade_img(tl, a), (int(q0[0] - tl.width / 2), int(q0[1])), fade_img(tl, a))
    NF = NEWTOPIA_FIGHT
    for j, dv in enumerate(WALL_V):
        tb = NF["walls"][j][0] if j < len(NF["walls"]) else None
        yy = P((nu, nv + dv))[1]; xl = P((NT_U0 + 5, 0))[0]; xr = P((NT_U0 + NT_NU - 5, 0))[0]
        broken = tb is not None and t > tb
        thick = max(4, int(z * 0.9))
        if broken:
            gap0, gap1 = lerp(xl, xr, 0.38), lerp(xl, xr, 0.62)
            for (q0, q1) in ((xl, gap0), (gap1, xr)):
                d.rectangle([q0, yy - thick / 2, q1, yy + thick / 2], fill=rgba((26, 16, 40), 255 * a))
            rr = random.Random(j)
            for k in range(10):
                bx = lerp(gap0, gap1, rr.random()); by = yy + rr.uniform(-1.5, 1.5) * z
                d.rectangle([bx - z * 0.3, by - z * 0.3, bx + z * 0.3, by + z * 0.3], fill=rgba((40, 28, 56), 255 * a))
            if tb < t < tb + 0.7: draw_boom(d, (gap0 + gap1) / 2, yy, 3 * z, (t - tb) / 0.7, j)
        else:
            d.rectangle([xl, yy - thick / 2, xr, yy + thick / 2], fill=rgba((26, 16, 40), 255 * a))
            d.rectangle([xl, yy - thick / 2, xr, yy - thick / 2 + max(1, thick // 4)], fill=rgba((110, 70, 170), 200 * a))
        for xx in (xl, xr):
            d.rectangle([xx - z * 0.7, yy - z * 0.7, xx + z * 0.7, yy + z * 0.7], fill=rgba((40, 28, 56), 255 * a))
    # armies: the Nether presses down from the north, the Overworld holds behind the current wall
    if t < 320.6: nfront = nv - 20
    elif t < 325.0: nfront = lerp(nv - 20, nv + WALL_V[0] - 1.5, eout(seg(t, 320.6, 322.4)))
    elif t < 332.0: nfront = lerp(nv + WALL_V[0] + 1, nv + WALL_V[1] - 1.5, eout(seg(t, 325.0, 326.6)))
    elif t < NF["retreat"]: nfront = lerp(nv + WALL_V[1] + 1, nv + WALL_V[2] - 1.5, eout(seg(t, 332.0, 333.6)))
    else: nfront = lerp(nv + WALL_V[2] - 1.5, nv - 26, ease(seg(t, NF["retreat"], NF["retreat"] + 2.2)))
    if t < 325.0: dfront = nv + WALL_V[0] + 1.2
    elif t < 332.0: dfront = nv + WALL_V[1] + 1.2
    elif t < NF["charge"]: dfront = nv + WALL_V[2] + 1.2
    else: dfront = lerp(nv + WALL_V[2] + 1.2, nv + WALL_V[0], eout(seg(t, NF["charge"], NF["charge"] + 3.0)))
    rng = random.Random(11)
    n_n = int(120 * (1 - 0.35 * seg(t, 327, 333)))
    for k in range(n_n):
        du = rng.uniform(-7.2, 7.2); dv = -rng.random() ** 1.6 * 9
        q = P((nu + du, nfront + dv))
        if 0 < q[0] < W and 0 < q[1] < H: draw_soldier(d, q[0], q[1], "nether", 0.11 * z, int(255 * a), t * 9 + k)
    n_o = int(70 * (1 - 0.4 * seg(t, 327, 334)) + 120 * seg(t, NF["charge"] - 1.0, NF["charge"] + 1.5))
    for k in range(n_o):
        du = rng.uniform(-7.2, 7.2); dv = rng.random() ** 1.4 * 5
        fk = "cinder" if k < 70 else "royal"
        q = P((nu + du, dfront + dv))
        if 0 < q[0] < W and 0 < q[1] < H: draw_soldier(d, q[0], q[1], fk, 0.11 * z, int(255 * a), t * 9 + k)
    if 327.4 < t < 333.0:                     # archers in the trees
        for k in range(20):
            ph = (t * 1.8 + k * 0.071) % 1; sx = P((nu + rng.uniform(-7, 7), nv - 3.0))
            ex = P((nu + rng.uniform(-7, 7), nfront - 2))
            px_, py_ = lerp(sx[0], ex[0], ph), lerp(sx[1], ex[1], ph) - math.sin(ph * math.pi) * 40
            d.line([(px_, py_), (px_ + 6, py_ - 6)], fill=(255, 248, 220, int(235 * a)), width=2)
    if 320.6 < t < NF["retreat"] and int(t * 5) % 2 == 0:
        rr = random.Random(int(t * 5))
        for k in range(5):
            q = P((nu + rr.uniform(-6, 6), nfront + rr.uniform(-1, 1)))
            d.rectangle([q[0] - 3, q[1] - 3, q[0] + 3, q[1] + 3], fill=(240, 236, 220, int(200 * a)))
    lab = pf.render("ELDER GUARDIANS & WARDENS BELOW", 2, (140, 230, 220), (10, 20, 20))
    q = P((nu, nv + WALL_V[2] + 3.4))
    if 314.6 < t < 321:
        la = win(t, 314.6, 321, 0.4, 0.4)
        frame.paste(fade_img(lab, a * la), (int(q[0] - lab.width / 2), int(q[1] - lab.height)), fade_img(lab, a * la))
def p_t0(p): return p["_t0"]

# ============================================================================= PiP scenes
PS_KINDS = ("blimp_tnt", "arrow_salvo", "cobweb_bridge", "osc_beam", "blimp_raid", "countdown", "launcher_ambush", "siege_walls",
            "goat_horns", "end_breach", "farlands", "warden_rain", "caves_ice", "fleet", "mist_retreat", "portal_surge")
PIP_SIDES = {"blimp_tnt": ("cinder", "spawn"), "arrow_salvo": ("cinder", "spawn"), "cobweb_bridge": ("cinder", "spawn"),
             "osc_beam": ("cinder", "spawn"), "blimp_raid": ("cinder", "spawn"), "countdown": ("nether", "cinder"),
             "launcher_ambush": ("nether", "spawn"), "end_breach": ("null", "cinder"), "portal_surge": ("nether", "null"),
             "goat_horns": ("cinder", "spawn")}
def pip_render(kind, u, t):
    if kind in PS_KINDS:
        atk, dfn = PIP_SIDES.get(kind, ("nether", "cinder"))
        b = dict(t0=0, t1=1, pip=kind, atk=atk, dfn=dfn, def_switch=(0.5, "ally"))
        return PS.pip_scene(b, u)
    PW, PH = PS.PW, PS.PH
    if kind == "capitol":
        im = PS.pip_sky("dusk").copy(); d = ImageDraw.Draw(im); G = 140
        PS.p_ground(d, G, (90, 90, 96), (60, 56, 60))
        br = seg(u, 0.32, 0.45)
        PS.p_wall(d, 120, G - 70 + 50 * br, 26, 70 - 50 * br, (150, 150, 156))
        PS.p_army(d, "nether", 24, lerp(330, 150, seg(u, 0, 0.35)), lerp(420, 300, seg(u, 0, 0.35)), G, u * 5, seed=3)
        PS.p_army(d, "cinder", max(2, int(14 * (1 - seg(u, 0.4, 0.9)))), 20, 112, G, u * 5, seed=4)
        for k in range(4):
            vx = 54 + k * 14
            if u < 0.7 or k == 3: d.rectangle([vx, G - 10, vx + 6, G], fill=(170, 120, 90, 255)); d.rectangle([vx + 1, G - 14, vx + 5, G - 10], fill=(150, 100, 70, 255))
            elif u < 0.82: PS.draw_boom(d, vx + 3, G - 6, 10, seg(u, 0.7 + k * 0.03, 0.82), k)
        PS.p_hero(im, "ParrotX2", 40 if u < 0.66 else 70, G); PS.p_hero(im, "Saparata", 100, G)
        if u > 0.2: PS.p_hero(im, "ClownPierce", lerp(300, 150, seg(u, 0.2, 0.7)), G, flip=True)
    elif kind == "pearl_rain":
        im = PS.pip_sky("night").copy(); d = ImageDraw.Draw(im); G = 140
        PS.p_ground(d, G, (110, 50, 44), (70, 34, 30))
        for i in range(4): PS.p_wall(d, 20 + i * 70, G - 30, 30, 30, (90, 80, 84))
        nN = max(0, int(18 * (1 - seg(u, 0.55, 0.9)))); PS.p_army(d, "nether", nN, 30, 280, G, u * 5, seed=6)
        PS.p_hero(im, "SpokeIsHere", lerp(-10, 70, seg(u, 0, 0.25)), G)
        if u < 0.32: PS.p_hero(im, "4Blaze", 140, G, flip=True)
        elif u < 0.45: PS.draw_boom(d, 140, G - 14, 16, seg(u, 0.32, 0.45), 1)
        if u > 0.45:
            for k in range(22):
                ph = seg(u, 0.45 + (k % 7) * 0.03, 0.62 + (k % 7) * 0.03); x = 20 + (k * 37) % 260
                y = lerp(-20, G, ph * ph)
                d.rectangle([x - 2, y - 8, x + 2, y], fill=(150, 70, 230, 255)); d.rectangle([x - 2, y - 11, x + 2, y - 8], fill=(30, 20, 40, 255))
                if ph >= 1 and u < 0.8: PS.draw_boom(d, x, G - 4, 8, seg(u, 0.62, 0.8), k)
        if u > 0.3: PS.p_hero(im, "04KL3AF", 100, G)
    elif kind == "obsidian":
        im = PS.pip_sky("day").copy(); d = ImageDraw.Draw(im); G = 140
        PS.p_ground(d, G)
        walls = [(170, 0.34), (130, 0.93), (90, 9)]
        for i, (x, tb) in enumerate(walls):
            hh = 64 if u < tb else 64 * (1 - seg(u, tb, tb + 0.05))
            d.rectangle([x, G - hh, x + 14, G], fill=(28, 18, 40, 255))
            for yy in range(int(G - hh), G, 6): d.line([(x, yy), (x + 14, yy)], fill=(60, 40, 90, 255))
        front = 184 if u < 0.34 else 150 if u < 0.93 else 110
        PS.p_army(d, "nether", 30, front + 4, front + 140, G, u * 6, spread=1.3, seed=7)
        if int(u * 40) % 3 == 0: PS.draw_boom(d, front + 8, G - 30, 7, (u * 20) % 1, 2)
        PS.p_hero(im, "Saparata", 80 if u > 0.93 else 120, G - 64)
        PS.p_army(d, "cinder", 6, 10, 80, G, u * 6, seed=8)
        for k in range(6):
            ph = (u * 3 + k * 0.17) % 1; x = lerp(100, 260, ph); y = G - 70 + ph * 60
            d.line([(x, y), (x + 6, y + 3)], fill=(240, 236, 210, 255))
    elif kind == "final_charge":
        im = PS.pip_sky("day").copy(); d = ImageDraw.Draw(im); G = 140
        PS.p_ground(d, G)
        d.rectangle([20, G - 40, 34, G], fill=(28, 18, 40, 255))
        ch = seg(u, 0.05, 0.5)
        PS.p_army(d, "cinder", 12, lerp(30, 120, ch), lerp(90, 200, ch), G, u * 7, seed=9)
        PS.p_hero(im, "ParrotX2", lerp(60, 160, ch), G)
        ra = seg(u, 0.35, 0.8)
        PS.p_army(d, "spawn", 40, lerp(330, 170, ra), lerp(460, 300, ra), G, u * 7, spread=1.3, seed=10)
        if u > 0.35: PS.p_hero(im, "ReinaDrop", lerp(320, 200, ra), G)
        PS.p_army(d, "nether", max(3, int(26 * (1 - seg(u, 0.6, 1)))), lerp(200, 230, seg(u, 0.6, 1)), 300, G, u * 7, seed=11)
    else:
        im = PS.pip_sky("day").copy()
    return im.resize((PW * 2, PH * 2), Image.NEAREST)

# ============================================================================= FRAME
MAPL = OUTER = TERR = FIGS = HEADIMG = HEADS36 = BANNERS = ICONS = VIGNETTE = NEWTOPIA = None
LABELS = {}

def init():
    global MAPL, OUTER, TERR, FIGS, HEADIMG, HEADS36, BANNERS, ICONS, VIGNETTE, NEWTOPIA
    print("Pre-rendering world and sprites ...")
    t0 = time.time()
    MAPL, ins = build_maplayer()
    OUTER = build_outer()
    TERR = Territory(ins)
    NEWTOPIA = build_newtopia()
    FIGS, HEADIMG = load_skins()
    PS.FIGS.update(FIGS)
    PS.FACTIONS.update({"cinder": dict(c=FACTIONS["cinder"]["c"]), "spawn": dict(c=FACTIONS["royal"]["c"]), "nether": dict(c=(196, 40, 32)),
                        "null": dict(c=FACTIONS["null"]["c"]), "law": dict(c=FACTIONS["law"]["c"]), "caves": dict(c=FACTIONS["caves"]["c"]),
                        "ally": dict(c=FACTIONS["cinder"]["c"], c2=(40, 30, 30))})
    HEADS36 = {k: v.convert("RGB").resize((36, 36), Image.NEAREST) for k, v in HEADIMG.items()}
    BANNERS = {k: make_banner(k).resize((30, 60), Image.NEAREST) for k in ("royal", "cinder", "caves", "nether", "null", "law", "white", "none")}
    ICONS = {k: make_icon(k, 2) for k in ("portal", "stronghold", "villager", "tnt", "crown", "chains", "web", "clock", "cannon", "boat", "drumstick", "skull", "tomb", "rod")}
    for f in FX:
        f[2]["_t0"] = f[1]
    yy, xx = np.mgrid[0:H, 0:W]
    v = np.clip((np.hypot((xx - W / 2) / (W * 0.6), (yy - H / 2) / (H * 0.6)) - 0.6) * 1.8, 0, 1) * 170
    VIGNETTE = Image.fromarray(v.astype(np.uint8), "L")
    print(f"  init done in {time.time() - t0:.1f}s")

def render_frame(fi):
    t = fi / FPS
    cu, cv, wc, hc = camera(t)
    cu0, cv0 = cu - wc / 2, cv - hc / 2
    z = W / wc                                    # screen px per map cell
    frame = Image.new("RGB", (W, H), (8, 12, 22))
    paste_layer(frame, OUTER, OS, OU0, OV0, cu0, cv0, wc, hc, Image.BILINEAR, alpha=False)
    paste_layer(frame, MAPL, CS, SU0, SV0, cu0, cv0, wc, hc, Image.BILINEAR if z < CS else Image.NEAREST)
    paste_layer(frame, TERR.image(t), 1, SU0, SV0, cu0, cv0, wc, hc, Image.NEAREST)
    d = ImageDraw.Draw(frame, "RGBA")
    def P(uv): return ((uv[0] - cu0) * z, (uv[1] - cv0) * z)
    zz = clamp(z / 7.0, 0.7, 2.2)
    wide = 1 - seg(z, 1.6, 2.6)                   # 1 when looking at the whole world
    # ---- outer-world landmarks and signposts
    if z < 4.0:
        oa = 1 - seg(z, 2.8, 4.0)
        for (nm, uv, note) in OUTER_PLACES:
            x, y = P(uv)
            if not (-120 < x < W + 120 and -60 < y < H + 60): continue
            im = LABELS.get(("O", nm))
            if im is None:
                a1 = pf.render(nm, 2, (226, 232, 244), (10, 14, 24)); a2 = pf.render(note, 1, (150, 170, 200), (10, 14, 24))
                im = Image.new("RGBA", (max(a1.width, a2.width) + 12, a1.height + a2.height + 12), (8, 12, 22, 170))
                im.paste(a1, (6, 4), a1); im.paste(a2, (6, a1.height + 8), a2); LABELS[("O", nm)] = im
            d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(220, 226, 240, int(230 * oa)), outline=(10, 14, 24, int(255 * oa)), width=2)
            d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(10, 14, 24, int(255 * oa)))
            fi_ = fade_img(im, oa); frame.paste(fi_, (int(x - im.width / 2), int(y + 10)), fi_)
    if z < 3.0:                                   # distance rings (log scale)
        ra = 1 - seg(z, 2.0, 3.0)
        for R in WM.RINGS:
            r = WM.r_of(R); x, y = P((WM.SPAWN_CELL[0], WM.SPAWN_CELL[1] - r))
            if -100 < x < W + 100 and 30 < y < H - 30:
                im = LABELS.get(("R", R))
                if im is None: im = LABELS[("R", R)] = pf.render(f"{R:,} BLOCKS", 2, (150, 190, 240), (8, 12, 22))
                fi_ = fade_img(im, ra * 0.9); frame.paste(fi_, (int(x - im.width / 2), int(y - im.height - 4)), fi_)
        if wc > 900:
            im = LABELS.get("LOGNOTE")
            if im is None: im = LABELS["LOGNOTE"] = pf.render("BEYOND THE KINGDOM, DISTANCES ARE ON A LOG SCALE", 2, (150, 170, 200), (8, 12, 22))
            fi_ = fade_img(im, ra * 0.85); frame.paste(fi_, (int(W - im.width - 60), int(H - 52)), fi_)
    if z > 5.2:                                   # researched points of interest inside the kingdom
        pa = seg(z, 5.2, 6.4)
        for (nm, uv, icon, note) in WM.POI:
            x, y = P(uv)
            if not (40 < x < W - 40 and 40 < y < H - 120): continue
            im = LABELS.get(("P", nm))
            if im is None:
                a1 = pf.render(nm, 2, (240, 236, 222), (14, 12, 10)); a2 = pf.render(note, 1, (200, 196, 180), (14, 12, 10)) if note else None
                im = Image.new("RGBA", (max(a1.width, a2.width if a2 else 0) + 10, a1.height + (a2.height + 4 if a2 else 0) + 8), (14, 12, 10, 150))
                im.paste(a1, (5, 4), a1)
                if a2: im.paste(a2, (5, a1.height + 7), a2)
                LABELS[("P", nm)] = im
            d.polygon([(x, y - 6), (x + 6, y), (x, y + 6), (x - 6, y)], fill=(240, 236, 222, int(230 * pa)), outline=(20, 16, 12, int(255 * pa)))
            fi_ = fade_img(im, pa * 0.92); frame.paste(fi_, (int(x - im.width / 2), int(y + 9)), fi_)
    for (nm, dist_, uv, (dx_, dy_)) in SIGNS:
        x, y = P(uv)
        if not (-200 < x < W + 200 and -100 < y < H + 100): continue
        im = LABELS.get(("S", nm))
        if im is None:
            a1 = pf.render(nm, 2, (250, 214, 90), (16, 14, 12)); a2 = pf.render(dist_, 2, (220, 220, 220), (16, 14, 12))
            im = Image.new("RGBA", (max(a1.width, a2.width) + 16, a1.height + a2.height + 20), (12, 12, 16, 210))
            im.paste(a1, (8, 6), a1); im.paste(a2, (8, a1.height + 12), a2); LABELS[("S", nm)] = im
        L_ = math.hypot(dx_, dy_); ux, uy = dx_ / L_, dy_ / L_
        bx_, by_ = x - ux * (im.width / 2 + 24) - im.width / 2, y - uy * (im.height / 2 + 24) - im.height / 2
        bx_ = clamp(bx_, 10, W - im.width - 10); by_ = clamp(by_, 60, H - im.height - 10)
        frame.paste(im, (int(bx_), int(by_)), im)
        tip = (x + ux * 16, y + uy * 16)
        d.polygon([tip, (x - uy * 11, y + ux * 11), (x + uy * 11, y - ux * 11)], fill=(250, 214, 90, 255), outline=(20, 16, 12, 255))
    # ---- strongholds & portals
    for kind, tf, p in FX:
        if kind == "strongholds" and tf <= t <= p["t1"]:
            for i, uv in enumerate(STRONGHOLDS):
                if t < 183: col = (90, 160, 140)
                elif t < 262.5: col = (168, 88, 240) if (i % 3 != 1 or t < 205) else (232, 52, 48)
                else: col = (232, 52, 48)
                x, y = P(uv); r = 15 * zz
                d.ellipse([x - r, y - r, x + r, y + r], fill=rgba(col, 120)); d.ellipse([x - r * 0.66, y - r * 0.66, x + r * 0.66, y + r * 0.66], fill=rgba(lighten(col, 0.15), 190))
                ic = ICONS["stronghold"]; frame.paste(ic, (int(x - 16), int(y - 16)), ic)
        if kind == "portal" and tf <= t <= p["t1"]:
            x, y = P(p["uv"]); a = seg(t, tf, tf + 0.5)
            c = p.get("col", (147, 51, 234)); g = 18 + 4 * math.sin(t * 4)
            d.ellipse([x - g * zz, y - g * zz * 0.8, x + g * zz, y + g * zz * 0.8], fill=rgba(c, 90 * a))
            ic = ICONS["portal"]; frame.paste(fade_img(ic, a), (int(x - 16), int(y - 16)), fade_img(ic, a))
        if kind == "newtopia" and tf <= t <= p["t1"]:
            draw_newtopia(frame, d, P, z, t, p)
    # ---- city markers
    nt_on = any(kind == "newtopia" and tf + 0.6 <= t <= p["t1"] - 0.6 for kind, tf, p in FX)
    for k, C in CITIES.items():
        if t < C.get("show", -1): continue
        if k == "newtopia" and nt_on: continue
        x, y = P(C["uv"])
        if not (-120 < x < W + 120 and -120 < y < H + 160): continue
        own = TERR.owner_of(k, t)
        evs = [tf for (tf, fk) in TERR.events[k]]
        sq = 1.0
        for tf in evs:
            if tf - 0.2 < t < tf + 0.5: sq = abs(math.cos((t - tf + 0.2) / 0.7 * math.pi))
        btype = own
        for kind, tf, p in FX:
            if kind == "whiteflags" and p["city"] == k and tf <= t <= p["t1"]: btype = "white"
        small = C.get("small")
        bs = (0.72 if small else 1.0) * clamp(zz, 0.6, 1.5)
        if wide > 0.5 and small: continue
        ban = BANNERS[btype if btype in BANNERS else "none"]
        bw, bh = int(30 * bs * max(sq, 0.08)), int(60 * bs)
        bimg = ban.resize((max(1, bw), bh), Image.NEAREST)
        pole_top = y - 70 * bs - 18
        d.rectangle([x - 1, pole_top, x + 1, y - 14 * bs], fill=(60, 44, 30, 255))
        frame.paste(bimg, (int(x - bw / 2), int(pole_top)), bimg)
        pc = FACTIONS[own]["c"] if own != "none" else (200, 200, 200)
        pr = 9 * bs; py = y - 12 * bs
        for tf in evs:
            if tf <= t < tf + 0.6: py -= math.sin((t - tf) / 0.6 * math.pi) * 14
        d.polygon([(x - pr * 0.8, py + pr * 0.5), (x + pr * 0.8, py + pr * 0.5), (x, y + 4)], fill=rgba(darken(pc, 0.1), 255))
        d.ellipse([x - pr, py - pr, x + pr, py + pr], fill=rgba(pc, 255), outline=(20, 20, 24, 255), width=2)
        d.ellipse([x - pr * 0.35, py - pr * 0.35, x + pr * 0.35, py + pr * 0.35], fill=(255, 255, 255, 230))
        for tf in evs:
            if tf <= t < tf + 1.2:
                ph = (t - tf) / 1.2; r = (20 + 90 * ph) * bs
                d.ellipse([x - r, y - r * 0.7, x + r, y + r * 0.7], outline=rgba(pc, 255 * (1 - ph)), width=4)
        if wide > 0.5 and k not in ("spawn",): continue
        lsc = 2 if (small or z < 6.5) else 3
        lab = LABELS.get(("C", C["name"], lsc))
        if lab is None: lab = LABELS[("C", C["name"], lsc)] = pf.render(C["name"], lsc, (244, 232, 200), (30, 26, 20))
        lx, ly = int(x - lab.width / 2), int(y + 10 * bs)
        if C.get("lab") == "right" and z < 7.5: lx, ly = int(x + 12 * bs), int(y - lab.height / 2)
        if C.get("lab") == "left" and z < 7.5: lx, ly = int(x - 12 * bs - lab.width), int(y - lab.height / 2)
        d.rectangle([lx - 6, ly - 4, lx + lab.width + 4, ly + lab.height + 2], fill=(20, 16, 12, 160))
        frame.paste(lab, (lx, ly), lab)
    # ---- routes, flights and moving sprites
    for kind, tf, p in FX:
        if kind == "tunnel" and tf <= t <= p["t1"] + 1.0:
            pts = [P(q) for q in catmull(p["path"])]; prog = eout(seg(t, tf, p["t1"]))
            m = max(2, int(len(pts) * prog)); a = 255 * (1 - seg(t, p["t1"], p["t1"] + 1.0))
            for i in range(m - 1):
                if i % 2 == 0: d.line([pts[i], pts[i + 1]], fill=(250, 220, 140, int(a)), width=4)
        elif kind == "boat" and tf <= t <= p["t1"] + 0.4:
            pts = [P(q) for q in catmull(p["path"])]
            prog = ease(seg(t, tf, p["t1"]))
            for i in range(len(pts) - 1):
                if i % 2 == 0 and i / len(pts) < prog: d.line([pts[i], pts[i + 1]], fill=(230, 240, 255, 190), width=3)
            bx, by = P(along_c(p["path"], prog))
            ic = ICONS["boat"]; frame.paste(ic, (int(bx - 16), int(by - 16)), ic)
            if p.get("villagers"):
                vi = ICONS["villager"]; frame.paste(vi, (int(bx + 6), int(by - 34)), vi)
        elif kind == "villager" and tf <= t <= p["t1"]:
            n = p.get("n", 1); kt = p.get("killed"); born = p.get("born")
            for j in range(n):
                if n > 1 and born and j >= 2 and t < lerp(born[0], born[1], (j - 2) / max(1, n - 3)): continue
                if kt and t > kt + j * 0.15 and j < 3: continue
                q = P(along_c(p["path"], ease(seg(t, tf, p["t1"] - 0.3))))
                vi = ICONS["villager"]; frame.paste(vi, (int(q[0] - 16 + (j - (n - 1) / 2) * 26), int(q[1] - 40)), vi)
        elif kind == "blimp" and tf <= t <= p["t1"] + 1.2:
            dies = p.get("dies")
            if dies and t > dies + 0.6: continue
            q = P(along_c(p["path"], ease(seg(t, tf, p["t1"]))))
            yoff = (t - dies) * 120 if (dies and t > dies) else 0
            draw_blimp(d, q[0], q[1] - 30 * zz + yoff, 1.6 * zz, FACTIONS[p["f"]]["c"])
            if dies and dies <= t < dies + 0.6: draw_boom(d, q[0], q[1] - 30 * zz + yoff, 40 * zz, (t - dies) / 0.6, 3)
        elif kind == "ghasts" and tf <= t <= p["t1"]:
            for k in range(3):
                q = P(along_c(p["path"], ease(seg(t, tf + k * 0.15, p["t1"]))))
                draw_ghast(d, q[0] + k * 18 * zz, q[1] - 40 * zz + k * 8, 1.6 * zz)
        elif kind == "cannon" and tf <= t <= p["t1"]:
            q = P(p["uv"]); ic = ICONS["cannon"]; frame.paste(ic, (int(q[0] - 16), int(q[1] - 16)), ic)
            lab = pf.render(p.get("label", "Cannon"), 2, (230, 200, 255)); frame.paste(lab, (int(q[0] - lab.width / 2), int(q[1] + 18)), lab)
            ph = seg(t, tf + 0.6, tf + 1.4); dst = P(p["dst"])
            if 0 < ph < 1:
                for k in range(8):
                    fx_ = lerp(q[0], dst[0], ph) + (k - 4) * 6; fy_ = lerp(q[1], dst[1], ph) - math.sin(ph * math.pi) * 120
                    d.rectangle([fx_ - 3, fy_ - 3, fx_ + 3, fy_ + 3], fill=(170, 100, 255, 230))
        elif kind == "tntflight" and tf <= t <= p["t1"]:
            s0, s1 = P(p["src"]), P(p["dst"])
            for k in range(6):
                ph = ((t - tf) * 0.9 + k / 6) % 1
                x_ = lerp(s0[0], s1[0], ph); y_ = lerp(s0[1], s1[1], ph) - math.sin(ph * math.pi) * 80 * zz
                ic = ICONS["tnt"]; frame.paste(ic, (int(x_ - 16), int(y_ - 16)), ic)
        elif kind == "lava" and tf <= t <= p["t1"]:
            x, y = P(p["uv"]); a = win(t, tf, p["t1"], 0.8, 0.8)
            for j in range(3):
                r = (11 + j * 1.2) * z
                d.ellipse([x - r, y - r * 0.8, x + r, y + r * 0.8], outline=rgba((255, 120 + 40 * j, 20), 220 * a), width=max(3, int(z * 0.8)))
        elif kind == "beacon" and tf <= t <= p["t1"]:
            x, y = P(p["uv"]); a = win(t, tf, p["t1"], 0.3, 0.3)
            d.rectangle([x - 5, 0, x + 5, y], fill=(255, 60, 60, int(110 * a))); d.rectangle([x - 2, 0, x + 2, y], fill=(255, 220, 220, int(200 * a)))
        elif kind == "famine" and tf <= t <= p["t1"]:
            rr = random.Random(9)
            for k in range(16):
                u_, v_ = rr.uniform(20, 260), rr.uniform(20, 225); t_k = tf + rr.random() * (p["t1"] - tf - 1.2)
                if t_k <= t <= t_k + 1.2:
                    x, y = P((u_, v_)); ph = seg(t, t_k, t_k + 1.2)
                    ic = ICONS["skull" if k % 3 == 0 else "drumstick"]
                    fi_ = fade_img(ic, math.sin(ph * math.pi)); frame.paste(fi_, (int(x - 16), int(y - 16 - ph * 20)), fi_)
    # ---- swarms
    for i_s, S_ in enumerate(SWARMS):
        if not (S_["t0"] - 0.05 <= t <= S_["end"] + 0.6): continue
        n = S_["n"]; mode = S_.get("mode", "march"); fk = S_["f"]
        die = S_.get("die"); fade = 1 - seg(t, S_["end"], S_["end"] + 0.6)
        turn = S_.get("turn")
        if turn and t >= turn[0]: fk = turn[1]
        rng = random.Random(i_s * 977); path = S_["path"]
        for k in range(n):
            lag = rng.random() * (0.35 if mode != "hold" else 0)
            off = (rng.uniform(-1, 1), rng.uniform(-1, 1)); rdie = rng.random(); rr2 = rng.random()
            if mode == "rain":
                ph = seg(t, S_["t0"] + rr2 * 0.6, S_["t1"] + rr2 * 0.4)
                if ph <= 0: continue
                sx, sy = P((path[-1][0] + off[0] * S_["spread"], path[-1][1] + off[1] * S_["spread"]))
                draw_soldier(d, sx, lerp(-30, sy, ph * ph), fk, 1.5 * zz, int(255 * fade), t * 9 + k)
                continue
            if die and t > die[0] and rdie < die[1] * seg(t, die[0], die[0] + 1.2): continue
            if mode == "stream":
                if t > S_["t1"] + 0.3: continue
                prog = ((t - S_["t0"]) / (S_["t1"] - S_["t0"]) * 0.6 + rr2) % 1.0
            else:
                prog = ease(seg(t, S_["t0"] + lag * (S_["t1"] - S_["t0"]), S_["t1"] + lag * 0.4))
            if mode == "hold" and len(path) > 1:
                base = path[k % len(path)]
            else:
                base = along_c(path, prog)
            spread = S_["spread"] * (0.35 + 0.65 * (prog if mode != "hold" else 1))
            jx = math.sin(t * 3 + k) * 0.4; jy = math.cos(t * 2.6 + k * 1.3) * 0.4
            if mode == "hold" and len(path) > 1: spread = 5
            x, y = P((base[0] + off[0] * spread + jx, base[1] + off[1] * spread * 0.7 + jy))
            if -20 < x < W + 20 and -20 < y < H + 20:
                draw_soldier(d, x, y, fk, 1.25 * zz, int(255 * fade), t * 10 + k)
    # ---- arrows (scouts, reinforcements)
    for (a0, a1, src, dst, col) in ARROWS:
        if a0 <= t <= a1:
            a = win(t, a0, a1, 0.2, 0.4); prog = eout(seg(t, a0, a0 + 1.0))
            s0, s1 = P(src), P(dst)
            mx, my = (s0[0] + s1[0]) / 2, (s0[1] + s1[1]) / 2; nx, ny = -(s1[1] - s0[1]) * 0.15, (s1[0] - s0[0]) * 0.15
            ctrl = [s0, (mx + nx, my + ny), s1]
            pts = [P(along_c([src, ((src[0] + dst[0]) / 2 - (dst[1] - src[1]) * 0.15, (src[1] + dst[1]) / 2 + (dst[0] - src[0]) * 0.15), dst], prog * i / 20)) for i in range(21)]
            draw_arrow(d, pts, col, max(5, int(7 * zz)), int(255 * a))
    # ---- map FX
    flash = 0.0
    for kind, tf, p in FX:
        if kind == "boom":
            for i in range(p.get("n", 4)):
                ph = seg(t, tf + i * 0.12, tf + i * 0.12 + 0.9)
                if 0 < ph < 1:
                    rr = random.Random(i + int(tf * 10)); u_, v_ = p["uv"]
                    x, y = P((u_ + rr.uniform(-5, 5), v_ + rr.uniform(-4, 4)))
                    draw_boom(d, x, y, (30 if not p.get("big") else 44) * zz, ph, i)
        elif kind == "mines":
            for i in range(p["n"]):
                ph = seg(t, tf + i * 0.25, tf + i * 0.25 + 0.8)
                if 0 < ph < 1:
                    rr = random.Random(i * 7); u_, v_ = p["uv"]
                    x, y = P((u_ + rr.uniform(-8, 8), v_ + rr.uniform(-6, 6))); draw_boom(d, x, y, 20 * zz, ph, i)
        elif kind == "volley" and tf <= t <= tf + p["dur"]:
            x, y = P(p["uv"]); rr = random.Random(int(t * 20))
            for i in range(36):
                ph = (t * 2.4 + i * 0.028) % 1
                ax, ay = x + (-30 + ph * 260) * zz, y - ph * 260 * zz + rr.uniform(-20, 20)
                d.line([(ax, ay), (ax + 12, ay - 9)], fill=(255, 248, 220, 235), width=2)
        elif kind == "target" and tf <= t <= p["t1"]:
            x, y = P(p["uv"]); a = win(t, tf, p["t1"]); r = 50 + 8 * math.sin(t * 6)
            d.ellipse([x - r, y - r, x + r, y + r], outline=rgba((255, 80, 60), 255 * a), width=4)
            d.line([(x - r - 14, y), (x - r + 14, y)], fill=rgba((255, 80, 60), 255 * a), width=3); d.line([(x + r - 14, y), (x + r + 14, y)], fill=rgba((255, 80, 60), 255 * a), width=3)
        elif kind == "webs" and tf <= t <= p["t1"]:
            x, y = P(p["uv"])
            for k in range(5):
                ic = ICONS["web"]; frame.paste(ic, (int(x - 60 + k * 22), int(y - 10 + (k % 2) * 10)), ic)
        elif kind == "beam":
            ph = seg(t, tf - 0.3, tf + 1.2)
            if 0 < ph < 1:
                x, y = P(p["uv"]); big = p.get("big")
                bw = (8 + (60 if big else 36) * math.sin(ph * math.pi)) * max(0.7, zz * 0.8)
                c = p.get("col", (255, 50, 40))
                d.rectangle([x - bw, 0, x + bw, y], fill=rgba(c, 190 * math.sin(ph * math.pi)))
                d.rectangle([x - bw * 0.35, 0, x + bw * 0.35, y], fill=rgba((255, 240, 240), 255 * math.sin(ph * math.pi)))
                if t > tf: flash = max(flash, (0.8 if big else 0.45) * (1 - seg(t, tf, tf + 0.4)))
            sh = seg(t, tf, tf + 1.8)
            if 0 < sh < 1:
                x, y = P(p["uv"])
                for j in range(3):
                    rr_ = (40 + (520 if p.get("big") else 300) * eout(clamp(sh - j * 0.08))) * zz * 0.8
                    d.ellipse([x - rr_, y - rr_ * 0.7, x + rr_, y + rr_ * 0.7], outline=(255, 226, 200, int(220 * (1 - sh))), width=max(2, int(8 * (1 - sh))))
                draw_boom(d, x, y, (90 if p.get("big") else 60) * zz, sh, 11)
        elif kind == "fire" and tf <= t <= p["t1"]:
            x, y = P(p["uv"]); rr = random.Random(int(t * 12))
            for k in range(14):
                fx_, fy_ = x + rr.uniform(-40, 40) * zz, y + rr.uniform(-30, 20) * zz; sz = rr.uniform(4, 10) * zz
                d.rectangle([fx_ - sz, fy_ - sz * 1.6, fx_ + sz, fy_], fill=(255, rr.randint(90, 190), 30, 210))
        elif kind == "tntcannons" and tf <= t <= p["t1"]:
            x, y = P(p["uv"])
            for k in range(6):
                ph = ((t - tf) * 1.6 + k / 6) % 1
                sx_, sy_ = x + 160 * zz, y - 60 * zz
                tx_, ty_ = lerp(sx_, x + (k - 3) * 8, ph), lerp(sy_, y, ph) - math.sin(ph * math.pi) * 90 * zz
                ic = ICONS["tnt"]; frame.paste(ic, (int(tx_ - 16), int(ty_ - 16)), ic)
                if ph > 0.92: draw_boom(d, x + (k - 3) * 8, y, 26 * zz, (ph - 0.92) / 0.08, k)
        elif kind == "walls_capital" and tf <= t <= p["t1"]:
            x, y = P(p["uv"]); br = t >= p["breaks"]
            for j, r in enumerate((7.5, 10.0)):
                if br and j == 0: continue
                rr_ = r * z; d.ellipse([x - rr_, y - rr_ * 0.75, x + rr_, y + rr_ * 0.75], outline=(60, 50, 70, 230), width=max(3, int(0.7 * z)))
        elif kind == "crown" and tf <= t <= p["t1"]:
            x, y = P(p["uv"]); yo = (1 - eback(seg(t, tf, tf + 0.6))) * -40
            ic = ICONS["crown"].resize((48, 48), Image.NEAREST); frame.paste(ic, (int(x - 24), int(y - 24 + yo)), ic)
    # ---- heads
    for (nm, h0, h1, pos, fk, extra) in HEADS:
        if not (h0 <= t <= h1): continue
        a = win(t, h0, h1, 0.3, 0.3)
        uv = along_c(pos, ease(seg(t, h0 + 0.2, h1 - 0.3))) if isinstance(pos, list) else pos
        x, y = P(uv)
        if not (-60 < x < W + 60 and -60 < y < H + 60): continue
        pop = eback(seg(t, h0, h0 + 0.35)); szp = max(2, int(36 * max(0.1, pop)))
        c = FACTIONS[fk]["c"] if fk != "none" else (200, 200, 200)
        d.rectangle([x - szp / 2 - 4, y - szp / 2 - 4, x + szp / 2 + 4, y + szp / 2 + 4], fill=(14, 14, 18, int(255 * a)))
        d.rectangle([x - szp / 2 - 2, y - szp / 2 - 2, x + szp / 2 + 2, y + szp / 2 + 2], fill=rgba(c, 255 * a))
        hd = HEADS36[nm] if szp == 36 else HEADIMG[nm].convert("RGB").resize((szp, szp), Image.NEAREST)
        if a > 0.98: frame.paste(hd, (int(x - szp / 2), int(y - szp / 2)))
        else: frame.paste(hd, (int(x - szp / 2), int(y - szp / 2)), Image.new("L", hd.size, int(255 * a)))
        if z > 5.0 and a > 0.5:
            nl = LABELS.get(("H", nm))
            if nl is None: nl = LABELS[("H", nm)] = pf.render(nm, 2, (235, 235, 240), (10, 10, 14))
            frame.paste(fade_img(nl, a), (int(x - nl.width / 2), int(y + szp / 2 + 6)), fade_img(nl, a))
        if extra == "crown" or (extra == "crown_late" and t > 168.8):
            ic = ICONS["crown"]; frame.paste(ic, (int(x - 16), int(y - szp / 2 - 30)), ic)
        if extra == "chains":
            ic = ICONS["chains"]; frame.paste(ic, (int(x + szp / 2 - 6), int(y - 10)), ic)
        if extra == "exile" and t > h0 + 3.5:
            lab = pf.render("EXILED", 2, (255, 120, 120)); frame.paste(lab, (int(x - lab.width / 2), int(y + 34)), lab)
        if extra and extra.startswith("x_at_"):
            tx_ = float(extra[5:])
            if t > tx_:
                e = seg(t, tx_, tx_ + 0.25) * 22
                d.line([(x - e, y - e), (x + e, y + e)], fill=(255, 40, 40, 255), width=6); d.line([(x - e, y + e), (x + e, y - e)], fill=(255, 40, 40, 255), width=6)
    # ---- red-line map notes
    for (n0, n1, uv, title, sub, col) in MAPNOTES:
        if not (n0 <= t <= n1): continue
        a = win(t, n0, n1, 0.3, 0.3); x, y = P(uv)
        if not (-50 < x < W + 50 and -50 < y < H + 50): continue
        im = LABELS.get(("N", title, sub))
        if im is None:
            a1 = pf.render(title, 3, (255, 255, 255), (20, 20, 24)); a2 = pf.render(sub, 2, (200, 206, 220), (20, 20, 24)) if sub else None
            wv = max(a1.width, a2.width if a2 else 0) + 30; hv = a1.height + (a2.height + 10 if a2 else 0) + 22
            im = Image.new("RGBA", (wv, hv), (8, 10, 16, 228)); dd = ImageDraw.Draw(im)
            dd.rectangle([0, 0, 4, hv], fill=col + (255,))
            im.paste(a1, (18, 10), a1)
            if a2: im.paste(a2, (18, 20 + a1.height), a2)
            LABELS[("N", title, sub)] = im
        pip_on = any(p0 <= t <= p1 for (p0, p1, *_r) in PIPS)
        side = 1 if x < (W * 0.40 if pip_on else W * 0.62) else -1
        bx = x + side * 150 - (0 if side > 0 else im.width); by = y - 110
        by = clamp(by, 70, H - 240 - im.height); bx = clamp(bx, 20, W - im.width - 20)
        ex = bx if side > 0 else bx + im.width
        grow = eout(seg(t, n0, n0 + 0.35))
        d.line([(x, y), (lerp(x, ex, grow), lerp(y, by + im.height / 2, grow))], fill=rgba(col, 255 * a), width=3)
        d.ellipse([x - 8, y - 8, x + 8, y + 8], outline=rgba(col, 255 * a), width=3); d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=rgba(col, 255 * a))
        if grow > 0.9: frame.paste(fade_img(im, a), (int(bx), int(by)), fade_img(im, a))
    # ---- screen-space UI
    step = 500
    for st_ in (500, 1000, 2500, 5000, 10000, 25000, 50000, 100000):
        step = st_
        if st_ / BLOCKS_PER_CELL * z >= 170: break
    k0 = int(math.floor((cu0 - 124) * BLOCKS_PER_CELL / step)); k1 = int(math.ceil((cu0 + wc - 124) * BLOCKS_PER_CELL / step))
    for kx in range(k0, k1 + 1):
        sx = ((124 + kx * step / BLOCKS_PER_CELL) - cu0) * z
        if 60 < sx < W - 60:
            d.line([(sx, 0), (sx, 8)], fill=(120, 150, 190, 150)); d.text((sx + 4, 8), f"X {kx * step:,}", font=F(11, FONT_R), fill=(120, 150, 190, 170))
    k0 = int(math.floor((cv0 - 125) * BLOCKS_PER_CELL / step)); k1 = int(math.ceil((cv0 + hc - 125) * BLOCKS_PER_CELL / step))
    for kv in range(k0, k1 + 1):
        sy = ((125 + kv * step / BLOCKS_PER_CELL) - cv0) * z
        if 60 < sy < H - 60:
            d.line([(0, sy), (8, sy)], fill=(120, 150, 190, 150)); d.text((8, sy + 3), f"Z {kv * step:,}", font=F(11, FONT_R), fill=(120, 150, 190, 170))
    for (qx, qy, sx_, sy_) in ((28, 28, 1, 1), (W - 28, 28, -1, 1), (28, H - 28, 1, -1), (W - 28, H - 28, -1, -1)):
        d.line([(qx, qy), (qx + sx_ * 44, qy)], fill=(130, 180, 230, 170), width=3); d.line([(qx, qy), (qx, qy + sy_ * 44)], fill=(130, 180, 230, 170), width=3)
    for (a0, a1, lbl) in ACTS:
        if a0 <= t < a1 and t < ENDCARD_T:
            im = LABELS.get(("A", lbl))
            if im is None: im = LABELS[("A", lbl)] = pf.render(lbl, 2, (255, 255, 255))
            d.rectangle([44, 44, 44 + im.width + 26, 44 + im.height + 14], fill=(8, 10, 16, 210)); d.rectangle([44, 44, 48, 44 + im.height + 14], fill=(250, 204, 21, 255))
            frame.paste(im, (60, 51), im)
    for (w0, w1) in FALLEN_WINDOWS:
        if w0 <= t <= w1:
            a = win(t, w0, w1, 0.4, 0.4); xo = int((1 - eout(seg(t, w0, w0 + 0.5))) * -420)
            px0, py0 = 44 + xo, 118
            items = [f for f in FALLEN if f[1] <= t + 1.0]
            hgt = 60 + 34 * len(items)
            d.rectangle([px0, py0, px0 + 380, py0 + hgt], fill=(8, 10, 16, int(215 * a))); d.rectangle([px0, py0, px0 + 4, py0 + hgt], fill=(230, 72, 50, int(255 * a)))
            hd = pf.render(f"CITIES FALLEN: {len([f for f in FALLEN if f[1] <= t])}", 2, (240, 110, 90)); frame.paste(fade_img(hd, a), (px0 + 22, py0 + 16), fade_img(hd, a))
            for j, (nm, tfl) in enumerate(items):
                im = pf.render(nm, 2, (240, 110, 90)); yy_ = py0 + 52 + j * 34
                frame.paste(fade_img(im, a), (px0 + 22, yy_), fade_img(im, a))
                e = seg(t, tfl, tfl + 0.4) * im.width
                d.rectangle([px0 + 20, yy_ + 7, px0 + 22 + e, yy_ + 10], fill=(240, 90, 70, int(255 * a)))
    timer_on = False
    for (t0_, t1_, label, fn, col) in TIMERS:
        if t0_ <= t <= t1_:
            timer_on = True
            a = win(t, t0_, t1_, 0.3, 0.3)
            lab = pf.render(label, 2, (200, 210, 230)); val = pf.render(fn(t), 5, col)
            bw = max(lab.width, val.width) + 90; bx = W - 60 - bw; by = 60
            d.rectangle([bx, by, bx + bw, by + 110], fill=(8, 10, 16, int(220 * a))); d.rectangle([bx, by, bx + bw, by + 4], fill=rgba(col, 255 * a))
            ic = ICONS["clock"]; frame.paste(ic, (bx + 16, by + 40), ic)
            frame.paste(fade_img(lab, a), (bx + 64, by + 16), fade_img(lab, a)); frame.paste(fade_img(val, a), (bx + 64, by + 42), fade_img(val, a))
            break
    for (p0, p1, title, scene) in PIPS:
        if p0 <= t <= p1:
            u = seg(t, p0, p1)
            img = pip_render(scene, u, t)
            pw = 480; ph = int(pw * img.height / img.width)
            img = img.resize((pw, ph), Image.NEAREST).convert("RGB")
            wx = W - 60 - pw - 4; wy = 60 + (148 if timer_on else 30)
            wx += int((1 - eout(seg(t, p0, p0 + 0.4))) * 640) + int(seg(t, p1 - 0.35, p1) ** 2 * 640)
            d.rectangle([wx - 4, wy - 30, wx + pw + 4, wy + ph + 4], fill=(10, 14, 22, 245), outline=(200, 210, 230, 200), width=2)
            tl = pf.render(title, 2, (230, 236, 245)); frame.paste(tl, (wx + 6, wy - 25), tl)
            if int(t * 2) % 2 == 0: d.ellipse([wx + pw - 18, wy - 22, wx + pw - 6, wy - 10], fill=(230, 40, 40, 255))
            frame.paste(img, (wx, wy))
    for (c0, c1, text, acc, hl, anchor) in CALLOUTS:
        if c0 <= t <= c1:
            a = win(t, c0, c1, 0.25, 0.3)
            chip(frame, d, W / 2, 150 + (1 - eback(seg(t, c0, c0 + 0.35))) * -40, text, acc, hl, 4, alpha=a)
    for (k0_, k1_, big, sub, col, icon) in CARDS:
        if k0_ <= t <= k1_:
            draw_card(frame, d, t, k0_, k1_, big, sub, col, icon)
    for (c0, c1, txt) in CAPTIONS:
        if c0 <= t <= c1:
            a = win(t, c0, c1, 0.3, 0.3); f = F(27)
            words = txt.split(); lines = []; cur = ""
            for w_ in words:
                tst = (cur + " " + w_).strip()
                if d.textlength(tst, font=f) > 1400 and cur: lines.append(cur); cur = w_
                else: cur = tst
            lines.append(cur)
            lh = 38; tot = lh * len(lines) + 26; ybase = H - 64 - tot
            wmax = max(d.textlength(l, font=f) for l in lines)
            d.rectangle([W / 2 - wmax / 2 - 26, ybase, W / 2 + wmax / 2 + 26, ybase + tot], fill=(6, 8, 14, int(205 * a)))
            for i, l in enumerate(lines):
                d.text((W / 2, ybase + 13 + i * lh), l, font=f, fill=(255, 255, 255, int(255 * a)), anchor="ma", stroke_width=2, stroke_fill=(0, 0, 0, int(200 * a)))
    for T in TITLES:
        a = win(t, T["t0"], T["t1"], 0.6, 0.7)
        if a <= 0: continue
        big = pf.render(T["title"], 8 if len(T["title"]) < 18 else 6, (255, 255, 255), (30, 30, 40))
        kick = pf.render(T["kicker"] + ("  ·  " + T["sub"] if T["sub"] else ""), 3, (250, 204, 21), (40, 30, 10))
        bw = max(big.width, kick.width) + 100; bh = big.height + kick.height + 70
        bx, by = W / 2 - bw / 2, 250 + (1 - eout(a)) * -20
        d.rectangle([bx, by, bx + bw, by + bh], fill=(6, 8, 14, int(215 * a))); d.rectangle([bx, by, bx + bw, by + 5], fill=(250, 204, 21, int(255 * a)))
        for im, yy_ in ((kick, by + 26), (big, by + 40 + kick.height)):
            im2 = fade_img(im, a); frame.paste(im2, (int(W / 2 - im.width / 2), int(yy_)), im2)
    if t >= ENDCARD_T: draw_endcard(frame, d, t)
    frame.paste((0, 0, 0), (0, 0), VIGNETTE)
    if flash > 0: frame.paste((255, 236, 228), (0, 0), Image.new("L", (W, H), int(170 * flash)))
    fade = max(1 - seg(t, 0, 0.6), seg(t, DUR - 1.2, DUR - 0.1))
    if fade > 0: frame.paste((0, 0, 0), (0, 0), Image.new("L", (W, H), int(255 * fade)))
    return frame

def draw_card(frame, d, t, k0, k1, big, sub, col, icon):
    a = win(t, k0, k1, 0.3, 0.4)
    pop = max(0.02, eback(seg(t, k0, k0 + 0.4)))
    cx, cy = W / 2, H / 2 - 40
    if icon:
        rr = random.Random(4)
        for k in range(16):           # rays
            ang = k / 16 * 2 * math.pi + t * 0.25; L1 = 520 * pop
            p1 = (cx + math.cos(ang - 0.06) * 60, cy - 40 + math.sin(ang - 0.06) * 60)
            p2 = (cx + math.cos(ang) * L1, cy - 40 + math.sin(ang) * L1); p3 = (cx + math.cos(ang + 0.06) * 60, cy - 40 + math.sin(ang + 0.06) * 60)
            d.polygon([p1, p2, p3], fill=rgba(col, 60 * a))
        ic = ICONS[icon].resize((int(200 * pop) or 1, int(200 * pop) or 1), Image.NEAREST)
        d.rectangle([cx - 110 * pop, cy - 150 * pop, cx + 110 * pop, cy + 70 * pop], fill=(12, 10, 16, int(230 * a)))
        frame.paste(fade_img(ic, a), (int(cx - ic.width / 2), int(cy - 40 - ic.height / 2)), fade_img(ic, a))
        bigim = pf.render(big, 6, lighten(col, 0.3), (20, 10, 30)); subim = pf.render(sub, 3, (230, 230, 236), (10, 10, 14))
        frame.paste(fade_img(bigim, a), (int(cx - bigim.width / 2), int(cy + 90)), fade_img(bigim, a))
        frame.paste(fade_img(subim, a), (int(cx - subim.width / 2), int(cy + 90 + bigim.height + 16)), fade_img(subim, a))
    else:
        bigim = pf.render(big, 10, col, (30, 10, 10)); subim = pf.render(sub, 3, (240, 240, 244), (10, 10, 14))
        bw = max(bigim.width, subim.width) + 120; bh = bigim.height + subim.height + 80
        bx, by = cx - bw / 2, cy - bh / 2
        d.rectangle([bx, by, bx + bw, by + bh], fill=(8, 8, 12, int(225 * a))); d.rectangle([bx, by, bx + 8, by + bh], fill=rgba(col, 255 * a))
        frame.paste(fade_img(bigim, a), (int(cx - bigim.width / 2), int(by + 28)), fade_img(bigim, a))
        frame.paste(fade_img(subim, a), (int(cx - subim.width / 2), int(by + 44 + bigim.height)), fade_img(subim, a))

def draw_endcard(frame, d, t):
    a = seg(t, ENDCARD_T, ENDCARD_T + 0.8)
    x0, y0, w, h = 330, 140, 1260, 700
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=(6, 8, 14, int(236 * a)), outline=(250, 204, 21, int(255 * a)), width=3)
    def P_(im, x, y):
        im2 = fade_img(im, a); frame.paste(im2, (int(x - im.width / 2), int(y)), im2)
    P_(pf.render("THE UNSTABLE SMP WARS", 6, (250, 204, 21), (50, 36, 8)), x0 + w / 2, y0 + 40)
    P_(pf.render("WHERE THE WAR STANDS", 3, (200, 210, 230)), x0 + w / 2, y0 + 120)
    stats = [("10", "CIVIL WAR BATTLES"), ("9", "PLACES TAKEN BY CLOWN"), ("20,000", "SOLDIERS FROM PARROT'S CIV"), ("3", "KINGS UNITED")]
    for i, (v, l) in enumerate(stats):
        cx = x0 + 160 + i * 313
        P_(pf.render(v, 6, (255, 255, 255)), cx, y0 + 190); P_(pf.render(l, 2, (170, 180, 200)), cx, y0 + 256)
    rows = [("THE NETHER", "Holds the kingdom's cities, the last villager and TEN", (232, 52, 48)),
            ("THE OVERWORLD", "Newtopia stands; Parrot, Saparata and LettuceK fight together", (244, 182, 40)),
            ("NULL / THE END", "Spoke has the pearl orbital and an alliance with the LAW", (168, 88, 240)),
            ("NEXT", "Saparata's portal leads straight to Clown's fortress", (66, 128, 238))]
    for i, (nm, desc, c) in enumerate(rows):
        yy = y0 + 320 + i * 64
        d.rectangle([x0 + 70, yy, x0 + 90, yy + 20], fill=rgba(c, 255 * a))
        im = fade_img(pf.render(nm, 3, c), a); frame.paste(im, (x0 + 110, yy - 4), im)
        d.text((x0 + 470, yy - 2), desc, font=F(22), fill=(230, 230, 236, int(255 * a)))
    d.text((x0 + w / 2, y0 + h - 40), "Map: wiki Spawn Kingdom map item + geography researched from 14 episode transcripts with Gemini · Story: wiki battle pages & episodes · Skins: NameMC / mc-heads",
           font=F(14, FONT_R), fill=(130, 140, 160, int(255 * a)), anchor="mm")

# ============================================================================= AUDIO CUES (consumed by make_audio.py)
def audio_cues():
    cues = []
    for kind, tf, p in FX:
        if kind == "boom": cues.append((tf, "boom", p.get("n", 4)))
        elif kind == "mines": cues.append((tf, "boom", p["n"]))
        elif kind == "beam": cues.append((tf, "beam_big" if p.get("big") else "beam", 1))
        elif kind == "volley": cues.append((tf, "volley", p["dur"]))
        elif kind == "portal" and tf < DUR - 10: cues.append((tf, "portal", 1))
        elif kind == "tntcannons": cues.append((tf, "tnt", 4))
        elif kind == "newtopia":
            for (b, _) in NEWTOPIA_FIGHT["walls"]: cues.append((b, "wallbreak", 1))
    for s in SWARMS:
        if s.get("mode") == "rain": cues.append((s["t0"], "rain", 1))
    for (t0_, t1_, label, fn, col) in TIMERS:
        if label == "TIME TO FALL": cues.append((t0_, "ticks30", t1_))
    for (tf, c, fk) in FLIPS: cues.append((tf, "flip", 1))
    for (c0, c1, *_r) in CALLOUTS: cues.append((c0, "chip", 1))
    for (c0, *_r) in CARDS: cues.append((c0, "title", 1))
    for (p0, p1, *_r) in PIPS: cues.append((p0, "whoosh", 1))
    for T in TITLES: cues.append((T["t0"], "title", 1))
    cues += [(NEWTOPIA_FIGHT["charge"], "charge", 1), (340.8, "horn", 1), (342.0, "horn", 1), (343.2, "horn", 1), (ENDCARD_T, "title", 1)]
    return sorted(cues)

# ============================================================================= MAIN
def encode_range(args):
    wid, f0, f1, path = args
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-threads", "1", path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE); t0 = time.time()
    for fi in range(f0, f1):
        p.stdin.write(render_frame(fi).tobytes())
        if (fi - f0) % 300 == 0:
            el = time.time() - t0; done = fi - f0 + 1
            print(f"  [w{wid}] {fi}/{f1} {el / done:.3f}s/f eta {el / done * (f1 - fi) / 60:.1f}m", flush=True)
    p.stdin.close(); p.wait(); return path

def main():
    args = sys.argv[1:]
    init()
    if "--still" in args:
        os.makedirs(os.path.join(HERE, "stills"), exist_ok=True)
        for i, a in enumerate(args):
            if a == "--still":
                tt = float(args[i + 1]); t0 = time.time(); im = render_frame(int(round(tt * FPS)))
                pth = os.path.join(HERE, "stills", f"v4_{tt:06.2f}.png"); im.save(pth); print(pth, f"{time.time() - t0:.2f}s")
        return
    workers = int(os.environ.get("WORKERS", "2"))
    bounds = [int(NFRAMES * i / workers) for i in range(workers + 1)]
    parts = [(i, bounds[i], bounds[i + 1], os.path.join(HERE, f"_part{i}.mp4")) for i in range(workers)]
    t0 = time.time()
    import multiprocessing as mp
    with mp.get_context("fork").Pool(workers) as pool: done = pool.map(encode_range, parts)
    lst = os.path.join(HERE, "_parts.txt")
    with open(lst, "w") as f:
        for p in done: f.write(f"file '{p}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", OUT], check=True)
    for p in done: os.remove(p)
    os.remove(lst)
    print(f"Rendered {OUT} in {(time.time() - t0) / 60:.1f} min")

if __name__ == "__main__":
    main()
