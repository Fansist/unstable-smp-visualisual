"""world.py - hand-designed, Dynmap-style top-down world for the Unstable SMP war map (v3).

The core (cells 0..286 x 0..240) follows the wiki's Spawn Kingdom map: its lakes and sand are kept and every
city sits at its wiki marker. Everything around it (Cindercrest's badlands to the east, the Newtopia mountains,
the northern tundra, the western wilds and the Mist, the southern coast) is an estimate placed from wiki pages
and episode transcripts; nobody knows the exact geography of the server, so these placements are approximate.

Units: 1 map cell = 4 blocks = 12 master pixels (1 block = 3 px). One cell is roughly 350 in-game blocks.
"""
import math, time, zlib
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

U0, V0, WU, WV = -210, -160, 710, 560      # world extent in cells
BPC, BPX = 4, 3                              # blocks per cell, px per block
CS = BPC * BPX
NBX, NBY = WU * BPC, WV * BPC
MW, MH = NBX * BPX, NBY * BPX

def B(u, v):            # cell -> block coords (float)
    return ((u - U0) * BPC + BPC / 2, (v - V0) * BPC + BPC / 2)

def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def fbm(gw, gh, seed, octaves=6, base=3, persist=0.5):
    rng = np.random.default_rng(seed); out = np.zeros((gh, gw), np.float32); amp = 1.0; tot = 0.0
    for o in range(octaves):
        nx = base * 2 ** o; ny = max(2, int(round(nx * gh / gw)))
        g = rng.random((ny + 3, nx + 3)).astype(np.float32)
        z = ndimage.zoom(g, ((gh + 2 * gh / ny) / (ny + 3), (gw + 2 * gw / nx) / (nx + 3)), order=3, mode="reflect")
        oy, ox = int(gh / ny), int(gw / nx)
        z = z[oy:oy + gh, ox:ox + gw]
        if z.shape != (gh, gw): z = np.pad(z, ((0, gh - z.shape[0]), (0, gw - z.shape[1])), mode="edge")
        out += amp * z; tot += amp; amp *= persist
    out /= tot; return (out - out.min()) / (out.max() - out.min() + 1e-9)

def catmull(pts, n=12):
    if len(pts) < 3:
        return [(pts[0][0] + (pts[-1][0] - pts[0][0]) * i / n, pts[0][1] + (pts[-1][1] - pts[0][1]) * i / n) for i in range(n + 1)]
    P = [pts[0]] + list(pts) + [pts[-1]]; out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n; t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2 +
                                    (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in range(2)))
    out.append(pts[-1]); return out

# ============================================================================ GEOGRAPHY (cells)
# rivers: (points, width at start, width at end) in cells
RIVERS = [
    # the great river: north -> Merchant City (flows through it) -> The Bridge -> Highwater -> the southern sea
    ([(205, -165), (212, -110), (197, -45), (204, 10), (226, 62), (236, 100), (240, 123), (233, 134), (226, 142),
      (213, 149), (199, 157), (196, 171), (212, 198), (232, 228), (252, 268), (262, 300)], 1.6, 4.2),
    # Highwater channel west to the lakes south of Spawn and on to Capitol City (Parrot's escape by boat)
    ([(197, 170), (186, 173), (160, 168), (136, 158), (112, 150), (92, 142), (80, 134)], 2.2, 1.5),
    # northern stream past the Northern Council and the east side of Spawn ("the nearby river")
    ([(86, -150), (96, -60), (100, 20), (107, 70), (116, 92), (132, 110), (137, 135), (137, 157)], 0.9, 1.9),
    # western river through the Steampunk valley to the south-west coast
    ([(-30, -165), (8, -90), (32, -20), (44, 30), (52, 60), (30, 102), (6, 150), (-14, 205), (-34, 262)], 1.0, 2.8),
    # southern river beside LAW City
    ([(146, 176), (166, 200), (182, 222), (188, 250), (196, 290)], 0.9, 2.0),
    # badlands river through Cindercrest country
    ([(392, -165), (366, -60), (338, 30), (330, 96), (342, 160), (372, 214), (394, 260)], 1.2, 2.8),
    # far-west river into the Mist
    ([(-120, -165), (-104, -60), (-118, 40), (-96, 140), (-120, 240), (-110, 330)], 1.0, 2.6),
]
# highways from Spawn (straight obsidian roads, as the wiki describes leaving the wasteland)
SPAWN = (124, 125)
HIGHWAYS = ["capital", "council", "steampunk", "ironclad", "highwater", "merchant", "newtopia", "law"]
ROADS = [  # gravel / stone roads between towns (cells)
    [(74, 129), (62, 150), (50, 170)], [(240, 123), (254, 122), (267, 121)], [(208, 159), (200, 190), (190, 220)],
    [(174, 36), (198, 50), (222, 66)], [(111, 97), (80, 70), (46, 48)], [(267, 121), (300, 118), (330, 116), (360, 112)],
    [(74, 129), (40, 125), (-40, 110)], [(46, 48), (12, 30)], [(44, 186), (20, 220), (10, 235)], [(190, 220), (176, 232)],
    [(360, 112), (330, 30)], [(-40, 110), (-70, 70)], [(-40, 110), (-90, 140)], [(222, 66), (236, 50)],
]
FOOD_TUNNEL = [(46, 48), (70, 66), (92, 82), (111, 97)]     # Steampunk -> Northern Council (underground)

# city footprints: key -> style dict (cells for position; radius in blocks)
CITY_STYLE = {
    "capital":   dict(R=42, shape="oct", wall=(208, 186, 128), ground=(222, 206, 160), roofs=[(214, 160, 80), (196, 120, 64), (232, 214, 150), (70, 120, 170), (220, 190, 110)], dens=0.85, keep="tower"),
    "council":   dict(R=24, shape="square", wall=(122, 122, 126), ground=(150, 148, 142), roofs=[(90, 96, 110), (70, 80, 120), (120, 60, 50), (110, 110, 116)], dens=0.6, keep="hall"),
    "steampunk": dict(R=32, shape="hex", wall=(146, 70, 52), ground=(120, 104, 92), roofs=[(86, 150, 128), (184, 108, 66), (150, 150, 156), (110, 70, 50), (70, 128, 110)], dens=0.85, keep="factory"),
    "ironclad":  dict(R=28, shape="square", wall=(168, 168, 172), ground=(128, 124, 120), roofs=[(150, 150, 156), (90, 90, 96), (120, 100, 80), (176, 176, 180)], dens=0.75, keep="hall"),
    "newtopia":  dict(R=58, shape="ellipse", wall=(30, 20, 44), ground=(176, 172, 160), roofs=[(232, 230, 222), (90, 130, 190), (220, 214, 200), (60, 150, 140), (200, 200, 210)], dens=0.55, keep="tower"),
    "highwater": dict(R=30, shape="square", wall=(128, 128, 128), ground=(140, 132, 120), roofs=[(224, 222, 214), (170, 60, 48), (236, 236, 230), (150, 110, 70)], dens=0.8, keep="barns"),
    "law":       dict(R=28, shape="square", wall=(98, 102, 110), ground=(128, 130, 134), roofs=[(70, 76, 90), (100, 106, 120), (60, 66, 80), (130, 134, 146)], dens=0.9, keep="hall"),
    "merchant":  dict(R=36, shape="hex", wall=(150, 140, 120), ground=(160, 140, 108), roofs=[(170, 120, 70), (110, 80, 50), (200, 180, 120), (80, 56, 36), (180, 100, 60), (150, 60, 50)], dens=0.9, keep="market"),
    "fort":      dict(R=22, shape="star", wall=(96, 72, 46), ground=(140, 120, 90), roofs=[(232, 228, 216), (220, 214, 196), (110, 80, 50)], dens=0.6, keep="yard"),
    "nullcap":   dict(R=20, shape="square", wall=(40, 26, 56), ground=(150, 120, 170), roofs=[(170, 120, 190), (60, 40, 80), (200, 170, 210)], dens=0.5, keep="castle"),
    "colony":    dict(R=13, shape="square", wall=(46, 30, 34), ground=(110, 40, 40), roofs=[(80, 30, 30), (60, 50, 56)], dens=0.6, keep="yard"),
}

# minor places: (name, cell, kind, size in blocks, label note); drawn into the master + labelled at runtime
MINOR = [
    ("Spawn Prison & Catacombs", (132, 140), "under", 7, "underground"),
    ("Black Market", (68, 136), "under", 4, "under Capitol City"),
    ("Monarch Civilization", (160, 86), "monarch", 18, ""),
    ("Kingdom of the Caves", (252, 152), "cave", 10, "underground"),
    ("Sculk Kingdom", (264, 170), "sculk", 9, "deep dark"),
    ("FlameFrags' Base", (200, 210), "house", 5, ""),
    ("Lomedy's Farm", (174, 234), "farm", 12, "seized by LAW"),
    ("LAW's Old Base", (56, 152), "ruin", 8, ""),
    ("Festival Grounds", (98, 182), "arena", 11, ""),
    ("Redstone Town", (12, 30), "town", 14, ""),
    ("Mafia City (ruins)", (170, 186), "under", 9, "underground, y -50"),
    ("Cindercrest Stronghold", (362, 112), "citadel", 26, "est."),
    ("Cindercrest Outpost", (300, 86), "outpost", 9, ""),
    ("Cindercrest Outpost", (312, 168), "outpost", 9, ""),
    ("Skymore (destroyed)", (334, 26), "ruin", 14, "razed by Cindercrest"),
    ("Proton Prison", (40, -78), "prison", 14, ""),
    ("Zam Empire (ruins)", (-70, 70), "ruin", 16, ""),
    ("Wemmbu's Civilization", (-40, 112), "walled", 14, ""),
    ("Egg Civilization", (-92, 142), "tree", 12, "ManePear's Tree"),
    ("Skyblock Civilization", (-22, 2), "sky", 12, ""),
    ("Ice Mountain Civilization", (150, -100), "ice", 14, ""),
    ("Sleepy Nation", (-112, 214), "town", 10, "in the mountainside"),
    ("Wheat Kingdom", (12, 236), "wheat", 16, ""),
    ("Mysterious Tomb", (30, 254), "tomb", 6, ""),
    ("District 13", (-52, 182), "bunker", 7, ""),
    ("Point Nemo", (452, 312), "island", 8, "est."),
    ("Ironclad Mines", (186, 22), "mine", 10, ""),
]
# off-map signposts (direction from the map) - distances from the wiki
SIGNS = [
    ("THE GREAT SEA", "about 3,000,000 blocks", (470, 330), (1, 1)),
    ("PARROT'S CIVILIZATION", "about 400,000 blocks", (-190, 260), (-1, 1)),
    ("WINDGROVE & TERMINUS", "millions of blocks", (-196, -10), (-1, 0)),
    ("THE FAR LANDS", "about 12,550,000 blocks", (470, -120), (1, -1)),
]
REGIONS = [  # big faint region names for wide shots
    ("CINDERCREST BADLANDS", (392, 60)), ("NORTHERN TUNDRA", (120, -110)), ("NEWTOPIA MOUNTAINS", (20, 214)),
    ("THE MIST", (-168, 120)), ("SOUTHERN SEA", (300, 330)), ("SPAWN KINGDOM", (150, 4)), ("CAPITOL DESERT", (96, 150)),
    ("WESTERN WILDS", (-60, 30)),
]

# ============================================================================ TERRAIN
def build(wiki_water, wiki_sand, city_uv, log=print):
    t0 = time.time()
    jj, ii = np.mgrid[0:NBY, 0:NBX].astype(np.float32)
    U = ii / BPC + U0; V = jj / BPC + V0             # cell coords of each block
    n1 = fbm(NBX, NBY, 11, 7, 3); n2 = fbm(NBX, NBY, 12, 6, 4); n3 = fbm(NBX, NBY, 13, 5, 6)
    n4 = fbm(NBX, NBY, 14, 5, 14); n5 = fbm(NBX, NBY, 15, 6, 10); n6 = fbm(NBX, NBY, 16, 5, 40)
    log(f"  noise {time.time() - t0:.1f}s")
    # --- continent: noisy ellipse, coast in the south/south-east, mist in the west
    de = np.sqrt(((U - 140) / 440) ** 2 + ((V - 70) / 252) ** 2) + (n1 - 0.5) * 0.30 + (n3 - 0.5) * 0.10
    land = 1.0 - de                                    # >0 = land
    # --- elevation (0 = sea level)
    E = 0.16 + 0.22 * (n2 - 0.5) + 0.10 * (n3 - 0.5)
    ridged = 1 - np.abs(2 * n3 - 1)
    def gauss(cu, cv, ru, rv): return np.exp(-(((U - cu) / ru) ** 2 + ((V - cv) / rv) ** 2))
    # Newtopia's trapped mountains: a ring open to the north-east (towards Capitol City)
    nu, nv = city_uv["newtopia"]; dd = np.hypot(U - nu, V - nv); ang = np.arctan2(V - nv, U - nu)
    opening = np.exp(-((((ang - math.atan2(-57, 30)) + math.pi) % (2 * math.pi) - math.pi) / 0.55) ** 2)
    mt = np.exp(-((dd - 27 - (n5 - 0.5) * 16) / 7.5) ** 2) * (1 - 0.95 * opening) * (0.6 + 0.8 * n4) + 0.55 * gauss(nu - 40, nv + 20, 40, 34)
    # northern range and tundra peaks, western ridge, ice mountain spikes, badland mesas
    mt += 0.95 * smooth(-V, 50, 120) * smooth(n5 + 0.35 * ridged, 0.5, 0.8)
    mt += 0.75 * np.exp(-((U + 80) / 18) ** 2) * smooth(V, -150, -60) * (1 - smooth(V, 260, 320)) * (0.4 + 0.6 * ridged)
    mt += 1.1 * gauss(150, -100, 16, 12) * (0.5 + 0.5 * n1)
    mt += 0.45 * gauss(-10, 40, 30, 26) * ridged
    E += 0.55 * mt * (0.55 + 0.45 * ridged) + 0.22 * np.clip(mt, 0, 1) * (n6 - 0.5) + 0.30 * np.clip(mt, 0, 1) * ((1 - np.abs(2 * n6 - 1)) ** 2 - 0.4) + 0.12 * np.clip(mt, 0, 1) * ((1 - np.abs(2 * n4 - 1)) ** 3)
    mesa = smooth(U + (n1 - 0.5) * 90 + (n3 - 0.5) * 30, 280, 330) * (1 - smooth(V, 250, 290))
    E += mesa * (0.12 * np.floor((n2 * 0.6 + ridged * 0.25 + n4 * 0.15) * 7) / 7 + 0.05 * n6)
    # core follows the wiki map: lakes and sand
    core = (U >= 0) & (U < 286) & (V >= 0) & (V < 240)
    wu = np.clip(U.astype(int), 0, 285); wv = np.clip(V.astype(int), 0, 239)
    ww = ndimage.gaussian_filter(wiki_water.astype(np.float32), 1.5)
    wsn = ndimage.gaussian_filter(wiki_sand.astype(np.float32), 1.4)
    wwB = np.where(core, ndimage.map_coordinates(ww, [np.clip(V, 0, 239), np.clip(U, 0, 285)], order=1), 0)
    wsB = np.where(core, ndimage.map_coordinates(wsn, [np.clip(V, 0, 239), np.clip(U, 0, 285)], order=1), 0)
    cdist = np.minimum.reduce([U, 286 - U, V, 240 - V])
    edgefade = smooth(cdist + (n2 - 0.5) * 50, 22, 44)
    wild = np.clip((n5 - 0.66) * 3.2, 0, 1) * (0.7 + 0.6 * n2)
    lake = np.maximum((wwB + (n3 - 0.5) * 0.45 + (n4 - 0.5) * 0.2) * edgefade, wild * (1 - 0.5 * edgefade))
    lake *= 1 - smooth(-V, 90, 120)
    E = np.where(lake > 0.52, np.minimum(E, -0.05 - (lake - 0.52) * 0.4), E)
    # keep every city on dry ground
    for k, (cu, cv) in city_uv.items():
        g = np.exp(-(((U - cu) ** 2 + (V - cv) ** 2) / (2 * 7.0 ** 2)))
        E = E * (1 - g) + np.maximum(E, 0.14) * g
    E = np.where(land > 0, E, np.minimum(E, -0.02 + land * 1.2))
    E += np.where(land > 0, 0, 0)
    log(f"  elevation {time.time() - t0:.1f}s")
    # --- rivers (rasterised on the block grid)
    rmask = Image.new("L", (NBX, NBY), 0); rd = ImageDraw.Draw(rmask)
    rng = np.random.default_rng(4)
    cvals = list(city_uv.values())
    for ri, (pts, w0, w1) in enumerate(RIVERS):
        cps = catmull(pts, 24); nn = len(cps)
        sacc = 0.0; mc = []
        for i in range(nn):
            if i: sacc += math.hypot(cps[i][0] - cps[i - 1][0], cps[i][1] - cps[i - 1][1])
            j0, j1 = max(0, i - 1), min(nn - 1, i + 1)
            tx, ty = cps[j1][0] - cps[j0][0], cps[j1][1] - cps[j0][1]; tl = math.hypot(tx, ty) or 1
            off = 2.6 * math.sin(sacc / 6.0 + ri) + 1.2 * math.sin(sacc / 2.4 + 2 * ri)
            dmin = min(math.hypot(cps[i][0] - a_[0], cps[i][1] - a_[1]) for a_ in cvals)
            off *= min(1.0, max(0.0, (dmin - 8) / 14))
            mc.append((cps[i][0] - ty / tl * off, cps[i][1] + tx / tl * off))
        cps = mc
        for i in range(nn - 1):
            w = (w0 + (w1 - w0) * i / nn) * BPC * 1.3
            a = B(*cps[i]); b = B(*cps[i + 1])
            rd.line([a, b], fill=255, width=max(2, int(round(w))))
            rd.ellipse([a[0] - w / 2, a[1] - w / 2, a[0] + w / 2, a[1] + w / 2], fill=255)
    river = np.asarray(rmask) > 127
    E = np.where(river, np.minimum(E, -0.03), E)
    water = E < 0
    depth = np.clip(-E, 0, 0.6)
    # --- biomes: Minecraft-style regions (warped Voronoi cells) picked from a climate map
    from scipy.spatial import cKDTree
    rs = np.random.default_rng(101)
    SP = 32.0
    gu = np.arange(U0 - SP, U0 + WU + SP, SP); gv = np.arange(V0 - SP, V0 + WV + SP, SP)
    su_, sv_ = np.meshgrid(gu, gv); su_ = su_.ravel() + rs.uniform(-0.45, 0.45, su_.size) * SP; sv_ = sv_.ravel() + rs.uniform(-0.45, 0.45, sv_.size) * SP
    Uw = U + (n1 - 0.5) * 40 + (n4 - 0.5) * 26 + (n6 - 0.5) * 9; Vw = V + (n2 - 0.5) * 40 + (n5 - 0.5) * 26 + (n6[::-1, ::-1] - 0.5) * 9
    _, rid = cKDTree(np.c_[su_, sv_]).query(np.c_[Uw.ravel(), Vw.ravel()], workers=-1)
    rid = rid.reshape(NBY, NBX).astype(np.int32)
    del Uw, Vw
    nreg = su_.size; rr = rs.random(nreg); rh = rs.random(nreg)
    T = 0.58 - 0.62 * smooth(-sv_, 10, 130) + 0.30 * smooth(su_, 250, 380) + 0.12 * smooth(sv_, 180, 300) + (rr - 0.5) * 0.30
    Hm = 0.50 + 0.28 * smooth(-su_, -20, 140) - 0.40 * smooth(su_, 270, 380) + 0.15 * smooth(sv_, 200, 290) + (rh - 0.5) * 0.45
    BIOMES = ["plains", "flower_plains", "forest", "birch", "flower_forest", "dark_forest", "taiga", "old_taiga", "snowy_plains",
              "snowy_taiga", "ice_spikes", "savanna", "jungle", "swamp", "cherry", "badlands", "wooded_badlands", "meadow", "sparse_forest"]
    BI = {k: i for i, k in enumerate(BIOMES)}
    breg = np.zeros(nreg, np.int32)
    for i in range(nreg):
        t, h, u_, v_ = T[i], Hm[i], su_[i], sv_[i]; q = rs.random()
        if t < 0.16: b_ = "ice_spikes" if (q < 0.18 and h < 0.5) else ("snowy_taiga" if h > 0.5 else "snowy_plains")
        elif t < 0.34: b_ = "old_taiga" if (h > 0.62 and q < 0.5) else "taiga" if h > 0.38 else "snowy_taiga" if t < 0.22 else "meadow"
        elif t < 0.70:
            if h > 0.86: b_ = "swamp"
            elif h > 0.66: b_ = "dark_forest" if q < 0.30 else "forest"
            elif h > 0.52: b_ = ["forest", "birch", "flower_forest", "forest"][int(q * 4)]
            elif h > 0.36: b_ = ["plains", "sparse_forest", "birch", "plains", "flower_plains"][int(q * 5)]
            else: b_ = "plains" if q < 0.7 else "flower_plains"
        elif t < 0.86: b_ = "jungle" if h > 0.62 else "savanna" if h < 0.42 else ("forest" if q < 0.5 else "plains")
        else: b_ = "badlands" if (u_ > 290 and q < 0.75) else "wooded_badlands" if u_ > 290 else "savanna"
        if 286 < u_ < 460 and -60 < v_ < 250 and t >= 0.7 and b_ not in ("jungle",): b_ = "badlands" if q < 0.65 else "wooded_badlands"
        if math.hypot(u_ - nu, v_ - nv) < 40: b_ = "dark_forest" if q < 0.6 else "old_taiga" if q < 0.8 else "forest"
        if math.hypot(u_ - 170, v_ - 64) < 16: b_ = "cherry"
        breg[i] = BI[b_]
    bio = breg[rid]; del rid
    def isb(*names): return np.isin(bio, [BI[n] for n in names])
    desert = np.clip(wsB * 1.3 * smooth(cdist + (n1 - 0.5) * 50, 22, 40) + 0.9 * gauss(96, 128, 34, 26) + 0.7 * gauss(120, 40, 40, 44) * (n1 > 0.45) + 0.6 * gauss(196, 236, 30, 18) - 0.25, 0, 1)
    desert = ((desert + (n3 - 0.5) * 0.3) > 0.42) | (isb("savanna") & (n5 > 0.72))
    snowy = isb("snowy_plains", "snowy_taiga", "ice_spikes")
    snow = (snowy & (E < 0.6)) | (E > 0.70) | ((E > 0.56) & (n6 > 0.55))
    stone = (E > 0.48) & ~snow
    badl = isb("badlands", "wooded_badlands") & ~stone & ~snow & ~desert
    darkf = isb("dark_forest") & ~stone & ~snow & ~desert
    mist = smooth(-U + (n2 - 0.5) * 70, 120, 175)
    su, sv = SPAWN; ds = np.hypot(U - su, V - sv)
    waste = ds + (n3 - 0.5) * 10 + (n1 - 0.5) * 6 < 9.5
    # --- ground colours (Dynmap-like top textures, biome-blended like Minecraft grass tint)
    GC = {"plains": (122, 164, 76), "flower_plains": (126, 168, 76), "forest": (98, 146, 60), "birch": (116, 160, 78),
          "flower_forest": (110, 160, 70), "dark_forest": (72, 116, 46), "taiga": (98, 132, 86), "old_taiga": (112, 94, 60),
          "snowy_plains": (236, 240, 248), "snowy_taiga": (232, 236, 246), "ice_spikes": (214, 228, 248), "savanna": (170, 164, 86),
          "jungle": (84, 156, 44), "swamp": (90, 104, 58), "cherry": (134, 176, 92), "badlands": (190, 112, 66),
          "wooded_badlands": (160, 132, 76), "meadow": (128, 176, 110), "sparse_forest": (112, 156, 70)}
    gtab = np.array([GC[b] for b in BIOMES], np.float32)
    rng0 = np.random.default_rng(31)
    col = gtab[bio]
    col = ndimage.uniform_filter(col, size=(13, 13, 1))           # biome blend at borders
    col *= (0.90 + 0.20 * n6)[..., None] * (0.95 + 0.10 * n4)[..., None]
    # podzol / coarse dirt patches in old taiga, mud in swamps, dry grass in savanna
    pod = isb("old_taiga") & (n6 > 0.5); col[pod] = np.array((96, 74, 46), np.float32) * (0.9 + 0.2 * n4[pod, None])
    og = isb("old_taiga") & ~pod; col[og] = (88, 124, 76)
    mud = isb("swamp") & (n6 < 0.32); col[mud] = (70, 62, 54)
    # desert dunes
    dune = 0.95 + 0.05 * np.sin((U * 0.9 + V * 0.5) * 1.3 + n4 * 30 + n6 * 10) + 0.06 * (n6 - 0.5)
    sandc = np.array((222, 208, 158), np.float32)
    col[desert] = sandc * dune[desert, None]
    # badlands terracotta bands
    bands = [(170, 84, 44), (196, 122, 70), (150, 76, 56), (214, 160, 108), (178, 104, 64), (226, 186, 140), (160, 96, 80), (206, 132, 60)]
    bidx = (np.clip(E, 0, 1) * 110 + n4 * 6 + n6 * 2).astype(int) % len(bands)
    bcol = np.array(bands, np.float32)[bidx] * 0.9 + 14
    col[badl] = bcol[badl]
    wb = isb("wooded_badlands") & badl & (E > 0.25) & (n5 > 0.45); col[wb] = (128, 124, 64)
    # mountains: stone, gravel, snow caps
    stc = np.array((128, 128, 124), np.float32) * (0.78 + 0.44 * n6[..., None]) + (n2[..., None] - 0.5) * 30
    n7 = ndimage.gaussian_filter(rng0.random((NBY, NBX), dtype=np.float32), 0.8)
    stc *= (0.8 + 0.6 * (n7[..., None] - 0.5) * 4).clip(0.7, 1.25)
    col[stone] = stc[stone]
    grav = stone & (n4 > 0.62); col[grav] = (150, 142, 134)
    sc = np.array((238, 242, 250), np.float32) * (0.93 + 0.08 * n6[..., None]) - np.array((10, 6, 0)) * (n7[..., None] > 0.55)
    col[snow] = sc[snow]
    # ice spikes
    ice = isb("ice_spikes") & (rng0.random((NBY, NBX)) < 0.012)
    ice = ndimage.binary_dilation(ice, iterations=1) & ~water
    col[ice] = (150, 184, 236)
    # flowers & tall grass specks
    fl = isb("flower_plains", "flower_forest", "meadow", "cherry", "plains") & ~desert & ~water
    fr = rng0.random((NBY, NBX))
    fd = np.where(isb("flower_forest", "flower_plains"), 0.05, np.where(isb("meadow", "cherry"), 0.03, 0.004))
    fmask = fl & (fr < fd)
    fcols = np.array([(232, 210, 60), (220, 60, 50), (240, 240, 240), (150, 110, 220), (240, 140, 40), (90, 130, 230)], np.float32)
    col[fmask] = fcols[(fr[fmask] * 1e4).astype(int) % len(fcols)]
    tg = ~fmask & ~desert & ~snow & ~stone & ~badl & (fr > 0.97); col[tg] *= 1.12
    # beaches
    wd = ndimage.distance_transform_edt(~water)
    beach = (wd > 0) & (wd < 1.6) & ~stone & ~snow & ~river & (E < 0.24)
    beach &= (n4 > 0.40) | desert
    col[beach] = (212, 200, 150)
    gbeach = (wd > 0) & (wd < 2.6) & snowy & ~river; col[gbeach] = (160, 160, 168)
    # wasteland at Spawn: lava casts, blackstone, wither craters
    wc = np.array((76, 70, 66), np.float32) + (n2[..., None] - 0.5) * 30
    col[waste] = wc[waste]
    cast = waste & (n1 > 0.55); col[cast] = (42, 40, 44)
    lava = waste & (np.random.default_rng(9).random(waste.shape) < 0.006); col[lava] = (240, 120, 30)
    # water: depth tint, swamp and frozen variants
    shallow = np.clip(1 - depth / 0.12, 0, 1)[..., None]
    wcol = np.array((40, 66, 160), np.float32) * (1 - shallow) + np.array((70, 112, 204), np.float32) * shallow
    wcol *= (1 - np.clip(depth[..., None] - 0.12, 0, 0.5) * 0.9)
    inland = (land > 0.06)[..., None]
    sw = (isb("swamp")[..., None] & inland); wcol = np.where(sw, wcol * 0.45 + np.array((52, 80, 60), np.float32) * 0.55, wcol)
    warm = smooth(V, 250, 330)[..., None] * smooth(U, 150, 300)[..., None] * shallow
    wcol = wcol * (1 - 0.6 * warm) + np.array((60, 170, 200), np.float32) * 0.6 * warm
    col[water] = wcol[water]
    frozen = water & snowy & (land > 0.06) & ((n6 > 0.35) | (wd < 1)); col[frozen] = (170, 196, 240)
    log(f"  biomes {time.time() - t0:.1f}s")
    # --- trees: one canopy layer per tree type (oak, birch, dark oak, spruce, acacia, jungle, cherry, swamp oak)
    rng = np.random.default_rng(21)
    open_ = ~water & ~waste & ~beach & ~desert & ~stone & ~badl & ~ice
    def dmap(**kw):
        m = np.zeros(NBY * NBX, np.float32).reshape(NBY, NBX)
        for k, v in kw.items(): m += v * (bio == BI[k])
        return m * open_
    TREES = [  # (density map, radius, colour, highlight colour)
        (dmap(forest=0.11, flower_forest=0.05, plains=0.004, flower_plains=0.003, sparse_forest=0.035, swamp=0.04, meadow=0.004), 1.7, (52, 100, 34), (80, 132, 52)),
        (dmap(birch=0.12, forest=0.025, sparse_forest=0.01), 1.3, (104, 140, 66), (132, 168, 86)),
        (dmap(dark_forest=0.28), 2.6, (34, 64, 24), (54, 90, 36)),
        (dmap(taiga=0.12, old_taiga=0.16, snowy_taiga=0.11, snowy_plains=0.006, meadow=0.006), 1.25, (40, 68, 50), (60, 92, 66)),
        (dmap(savanna=0.02), 2.4, (92, 116, 40), (118, 140, 54)),
        (dmap(jungle=0.22), 2.8, (40, 112, 28), (66, 146, 40)),
        (dmap(cherry=0.12), 2.2, (232, 150, 188), (248, 190, 214)),
        (dmap(wooded_badlands=0.03), 1.4, (60, 84, 32), (84, 108, 44)),
    ]
    for (dm, R_, c0, c1) in TREES:
        if dm.max() <= 0: continue
        seeds = rng.random((NBY, NBX)) < dm * 0.5
        dist, (iy, ix) = ndimage.distance_transform_edt(~seeds, return_indices=True)
        rad = R_ * (0.8 + 0.4 * rng.random((NBY, NBX), dtype=np.float32))[iy, ix]
        can = (dist <= rad) & open_
        shadow = np.zeros_like(can); shadow[2:, 2:] = can[:-2, :-2]; shadow &= ~can & ~water
        col[shadow] *= 0.72
        u_ = (dist / np.maximum(rad, 1e-3))
        hl = (((jj - iy) + (ii - ix)) < -0.5)
        tc = np.array(c0, np.float32)[None, None] * (1.12 - 0.3 * u_)[..., None]
        tc = np.where(hl[..., None], np.array(c1, np.float32) * (1.05 - 0.2 * u_)[..., None], tc)
        if R_ == 1.25:      # spruce: snow on the snowy ones
            tc = np.where((snowy[iy, ix] & can)[..., None], np.array((226, 234, 240), np.float32) * (1.05 - 0.25 * u_)[..., None], tc)
        col[can] = tc[can]
        del dist, iy, ix, rad, can, shadow, tc, u_, hl
    cac = desert & ~water & (rng.random((NBY, NBX)) < 0.0025); col[cac] = (60, 110, 40)
    bush = isb("savanna", "badlands") & open_ & (rng.random((NBY, NBX)) < 0.006); col[bush] = (110, 92, 48)
    # --- hillshade
    Es = ndimage.gaussian_filter(np.where(water, 0, E), 1.0)
    gy, gx = np.gradient(Es)
    hs = np.clip(1.0 + (-gx - gy) * 26, 0.62, 1.3)
    hs = np.where(water, 1.0, hs)
    col *= hs[..., None]
    # per-block jitter
    col *= (0.975 + 0.05 * rng.random((NBY, NBX), dtype=np.float32))[..., None]
    g = col.mean(-1, keepdims=True); mm = (mist * np.where(water, 0.35, 0.85))[..., None]
    col[:] = col * (1 - mm) + (col * 0.35 + g * 0.45 + 70) * mm
    # unexplored void beyond a ragged chunk edge
    tile = 6
    tv = (np.arange(NBY) // (tile * BPC)); tu = (np.arange(NBX) // (tile * BPC))
    TT = np.random.default_rng(5).random((tv.max() + 1, tu.max() + 1))
    edge_d = np.minimum.reduce([U - U0, U0 + WU - U, V - V0, V0 + WV - V])
    void = (edge_d < 4 + TT[tv][:, tu] * 16)
    col[void] = (14, 18, 30)
    log(f"  shading {time.time() - t0:.1f}s")
    # --- upscale to pixels with a subtle block bevel
    tilep = np.array([[1.07, 1.03, 1.0], [1.03, 1.0, 0.97], [1.0, 0.97, 0.93]], np.float32)
    out = np.empty((MH, MW, 3), np.uint8)
    step = 200
    for y0 in range(0, NBY, step):
        blk = col[y0:y0 + step]
        big = np.repeat(np.repeat(blk, BPX, 0), BPX, 1)
        tp = np.tile(tilep, (blk.shape[0], NBX))[..., None]
        big = big * np.where(np.repeat(np.repeat(void[y0:y0 + step], BPX, 0), BPX, 1)[..., None], 1.0, tp)
        out[y0 * BPX:(y0 + blk.shape[0]) * BPX] = np.clip(big, 0, 255).astype(np.uint8)
    img = Image.fromarray(out)
    del out
    # void grid (unexplored)
    dv = ImageDraw.Draw(img)
    log(f"  raster {time.time() - t0:.1f}s")
    # cell-level masks for territory etc.
    landc = ~water[BPC // 2::BPC, BPC // 2::BPC]
    return img, dict(E=E, water=water, river=river, void=void, landc=landc)

# ============================================================================ DRAWING HELPERS
class Pen:
    def __init__(self, img):
        self.img = img; self.d = ImageDraw.Draw(img)
    def blk(self, x0, y0, x1, y1, c):          # block rect, inclusive
        if x1 < x0: x0, x1 = x1, x0
        if y1 < y0: y0, y1 = y1, y0
        self.d.rectangle([int(round(x0)) * BPX, int(round(y0)) * BPX, int(round(x1)) * BPX + BPX - 1, int(round(y1)) * BPX + BPX - 1], fill=tuple(int(v) for v in c))
    def line(self, pts, c, w):                  # pts in blocks, width in blocks
        P = [(x * BPX + BPX / 2, y * BPX + BPX / 2) for x, y in pts]
        self.d.line(P, fill=tuple(int(v) for v in c), width=max(1, int(round(w * BPX))), joint="curve")
    def poly(self, pts, c, outline=None, w=1):
        P = [(x * BPX + BPX / 2, y * BPX + BPX / 2) for x, y in pts]
        self.d.polygon(P, fill=tuple(int(v) for v in c) if c is not None else None)
        if outline is not None: self.d.line(P + [P[0]], fill=tuple(int(v) for v in outline), width=max(1, int(round(w * BPX))), joint="curve")
    def disc(self, x, y, r, c, outline=None, w=1, sy=1.0):
        X, Y = x * BPX + BPX / 2, y * BPX + BPX / 2; R = r * BPX
        self.d.ellipse([X - R, Y - R * sy, X + R, Y + R * sy], fill=tuple(int(v) for v in c) if c is not None else None,
                       outline=tuple(int(v) for v in outline) if outline is not None else None, width=max(1, int(round(w * BPX))))

def mul(c, k): return tuple(max(0, min(255, int(v * k))) for v in c)

def house(pen, x, y, w, h, c, rng, ground):
    pen.blk(x + 1, y + 1, x + w, y + h, mul(ground, 0.62))                  # drop shadow
    if w >= h:
        pen.blk(x, y, x + w - 1, y + h // 2 - 1 if h > 1 else y, mul(c, 1.14))
        pen.blk(x, y + h // 2, x + w - 1, y + h - 1, mul(c, 0.84))
        if h >= 3: pen.blk(x, y + h // 2, x + w - 1, y + h // 2, mul(c, 0.7))
    else:
        pen.blk(x, y, x + w // 2 - 1 if w > 1 else x, y + h - 1, mul(c, 1.14))
        pen.blk(x + w // 2, y, x + w - 1, y + h - 1, mul(c, 0.84))
        if w >= 3: pen.blk(x + w // 2, y, x + w // 2, y + h - 1, mul(c, 0.7))
    if rng.random() < 0.35: pen.blk(x + rng.integers(0, max(1, w)), y + rng.integers(0, max(1, h)), x + rng.integers(0, max(1, w)), y + rng.integers(0, max(1, h)), mul(c, 0.6))

def shape_pts(kind, cx, cy, R, rot=0.0, sy=1.0):
    if kind == "oct": n, k = 8, 1.0
    elif kind == "hex": n, k = 6, 1.0
    elif kind == "square": n, k = 4, 1.0
    elif kind == "ellipse": n, k = 48, 1.0
    elif kind == "star":
        pts = []
        for i in range(10):
            a = rot - math.pi / 2 + i * math.pi / 5; r = R if i % 2 == 0 else R * 0.62
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a) * sy))
        return pts
    else: n, k = 24, 1.0
    off = math.pi / n if kind in ("square", "oct") else 0
    return [(cx + R * math.cos(rot + off + 2 * math.pi * i / n), cy + R * math.sin(rot + off + 2 * math.pi * i / n) * sy) for i in range(n)]

def inside_mask(pts, x0, y0, w, h):
    m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in pts], fill=255)
    return np.asarray(m) > 0

def city(pen, cx, cy, S, rng, info, river=None):
    cx, cy = int(round(cx)), int(round(cy))
    R = S["R"]; kind = S["shape"]; sy = 0.78 if kind == "ellipse" else 1.0
    wall, ground, roofs = S["wall"], S["ground"], S["roofs"]
    outer = shape_pts(kind, cx, cy, R, sy=sy)
    pen.poly(outer, ground)
    x0, y0 = int(cx - R - 2), int(cy - R - 2); w = h = int(2 * R + 5)
    inner = shape_pts(kind, cx, cy, R - 3, sy=sy)
    M = inside_mask(inner, x0, y0, w, h)
    sp = 8 if S["dens"] > 0.7 else 10
    occ = np.zeros_like(M)
    for gx in range(-R, R + 1, sp):
        xx = int(cx + gx);
        if 0 <= xx - x0 < w: occ[:, xx - x0] = True
    for gy in range(-R, R + 1, sp):
        yy = int(cy + gy)
        if 0 <= yy - y0 < h: occ[yy - y0, :] = True
    road = mul(ground, 0.8)
    for xx in range(w):
        if occ[:, xx].any() and M[:, xx].any():
            ys = np.where(M[:, xx] & occ[:, xx])[0]
            if len(ys) > 4: pen.blk(x0 + xx, y0 + ys.min(), x0 + xx, y0 + ys.max(), road)
    for yy in range(h):
        if occ[yy, :].any() and M[yy, :].any():
            xs = np.where(M[yy, :] & occ[yy, :])[0]
            if len(xs) > 4: pen.blk(x0 + xs.min(), y0 + yy, x0 + xs.max(), y0 + yy, road)
    keepR = {"tower": 9, "hall": 8, "factory": 7, "barns": 0, "market": 7, "yard": 6, "castle": 9}.get(S["keep"], 6)
    # houses packed into the street blocks (two rows per block, 1-block gaps)
    for gx in range(-R, R + 1, sp):
        for gy in range(-R, R + 1, sp):
            bx0, by0 = int(cx + gx) + 1, int(cy + gy) + 1; bw = bh = sp - 1
            rows = [(by0, (bh - 1) // 2), (by0 + (bh - 1) // 2 + 1, bh - (bh - 1) // 2 - 1)]
            for (ry, rh) in rows:
                if rh < 2: continue
                x = bx0
                barn = S["keep"] == "barns" and rng.random() < 0.5
                while x < bx0 + bw - 1:
                    hw = bw if barn else int(rng.integers(3, 6)); hw = min(hw, bx0 + bw - x)
                    if hw < 2: break
                    ok = True
                    px_, py_ = x - x0, ry - y0
                    sub = M[max(0, py_):py_ + rh, max(0, px_):px_ + hw] if px_ >= 0 and py_ >= 0 else None
                    if sub is None or sub.shape != (rh, hw) or not sub.all(): ok = False
                    if ok and math.hypot(x + hw / 2 - cx, (ry + rh / 2 - cy) / sy) < keepR + 2: ok = False
                    if ok and river is not None and river[ry:ry + rh, x:x + hw].any(): ok = False
                    if ok and rng.random() < S["dens"] + 0.1:
                        c = (232, 230, 222) if barn else roofs[int(rng.integers(0, len(roofs)))]
                        house(pen, x, ry, hw, rh, c, rng, ground)
                    elif ok and rng.random() < 0.5:
                        pen.blk(x, ry, x + hw - 1, ry + rh - 1, (86, 128, 52))      # garden
                    x += hw + 1
    if river is not None:          # rivers run through the city: water + plank bridges on the streets
        for yy in range(h):
            for xx in range(w):
                X, Y = x0 + xx, y0 + yy
                if M[yy, xx] and 0 <= Y < river.shape[0] and 0 <= X < river.shape[1] and river[Y, X]:
                    onst = ((X - (cx - R)) % sp == 0) or ((Y - (cy - R)) % sp == 0)
                    pen.blk(X, Y, X, Y, (150, 112, 70) if onst else (58, 92, 186))
    # walls & towers
    nw = 2 if R > 20 else 1.5
    pen.poly(outer, None, outline=mul(wall, 0.55), w=nw + 1.2)
    pen.poly(outer, None, outline=wall, w=nw)
    corner = outer if kind != "ellipse" else outer[::6]
    for (vx, vy) in corner:
        pen.blk(vx - 2, vy - 2, vx + 2, vy + 2, mul(wall, 0.75)); pen.blk(vx - 1, vy - 1, vx + 1, vy + 1, mul(wall, 1.1))
    # gates
    for a in (0, math.pi / 2, math.pi, -math.pi / 2):
        gx, gy = cx + (R - 0.5) * math.cos(a), cy + (R - 0.5) * math.sin(a) * sy
        pen.blk(gx - 1.5, gy - 1.5, gx + 1.5, gy + 1.5, road)
    # keep
    k = S["keep"]
    if k == "tower":
        pen.disc(cx, cy, keepR, mul(wall, 0.7)); pen.disc(cx, cy, keepR - 1.5, mul(wall, 1.05))
        pen.disc(cx, cy, keepR - 4, (236, 196, 70)); pen.disc(cx, cy, 2, (255, 236, 150))
    elif k == "hall" or k == "castle":
        c = roofs[min(1, len(roofs) - 1)] if k == "hall" else (70, 46, 96)
        house(pen, cx - keepR, cy - keepR * 0.6, int(keepR * 2), int(keepR * 1.2), c, rng, ground)
        for (dx, dy) in ((-keepR, -keepR * 0.6), (keepR - 2, -keepR * 0.6), (-keepR, keepR * 0.6 - 2), (keepR - 2, keepR * 0.6 - 2)):
            pen.blk(cx + dx - 1, cy + dy - 1, cx + dx + 2, cy + dy + 2, mul(c, 0.6))
    elif k == "factory":
        house(pen, cx - 7, cy - 5, 14, 10, (150, 150, 156), rng, ground)
        for dx in (-5, -1, 3): pen.blk(cx + dx, cy - 3, cx + dx + 1, cy - 2, (40, 36, 36))
    elif k == "market":
        pen.blk(cx - keepR, cy - keepR, cx + keepR, cy + keepR, mul(ground, 1.12))
        for i in range(-keepR + 1, keepR, 3):
            for j in range(-keepR + 1, keepR, 3):
                if rng.random() < 0.7: pen.blk(cx + i, cy + j, cx + i + 1, cy + j + 1, roofs[int(rng.integers(0, len(roofs)))])
    elif k == "yard":
        pen.blk(cx - keepR, cy - keepR, cx + keepR, cy + keepR, mul(ground, 1.1))

def minor(pen, name, bx, by, kind, R, rng):
    g = (126, 120, 112)
    if kind == "under":
        pen.disc(bx, by, R, None, outline=(60, 54, 50), w=1); pen.blk(bx - 1, by - 1, bx + 1, by + 1, (26, 22, 20))
        pen.blk(bx - 2, by - 0.5, bx + 2, by - 0.5, (120, 90, 60))
    elif kind == "monarch":
        pen.disc(bx, by, R * 0.55, (70, 60, 52)); pen.disc(bx, by, R * 0.38, (36, 32, 30))
        pts = [(bx + R * math.cos(2 * math.pi * i / 10), by + R * math.sin(2 * math.pi * i / 10)) for i in range(10)]
        for i in range(10): pen.line([pts[i], pts[(i + 1) % 10]], (150, 120, 80), 1)
        for (x, y) in pts: house(pen, x - 2, y - 2, 4, 4, (90, 70, 140), rng, g); pen.blk(x - 0.5, y - 3, x + 0.5, y - 3, (230, 200, 80))
    elif kind == "cave":
        pen.disc(bx, by, R * 0.7, (52, 46, 44)); pen.disc(bx, by, R * 0.4, (22, 20, 20))
        for i in range(8):
            a = rng.random() * 6.28; r = R * (0.6 + rng.random() * 0.5); pen.blk(bx + r * math.cos(a), by + r * math.sin(a), bx + r * math.cos(a) + 1, by + r * math.sin(a) + 1, (40, 36, 34))
    elif kind == "sculk":
        for i in range(60):
            a = rng.random() * 6.28; r = R * math.sqrt(rng.random()); pen.blk(bx + r * math.cos(a), by + r * math.sin(a), bx + r * math.cos(a) + 1, by + r * math.sin(a), (14, 54, 66) if rng.random() < 0.7 else (40, 200, 210))
    elif kind == "house":
        house(pen, bx - 3, by - 2, 6, 5, (110, 80, 50), rng, g); pen.blk(bx - 4, by + 3, bx + 4, by + 3, (130, 120, 100))
    elif kind == "farm":
        for i in range(-R, R, 4):
            pen.blk(bx - R, by + i, bx + R, by + i + 2, (150, 130, 60) if (i // 4) % 2 else (90, 120, 50)); pen.blk(bx - R, by + i + 3, bx + R, by + i + 3, (60, 90, 170))
        house(pen, bx - 3, by - R - 6, 6, 5, (150, 60, 50), rng, g)
    elif kind == "ruin" or kind == "outpost" or kind == "walled" or kind == "town" or kind == "prison" or kind == "citadel" or kind == "bunker":
        S = {"ruin": dict(R=R, shape="square", wall=(90, 86, 82), ground=(96, 90, 84), roofs=[(60, 56, 54), (80, 70, 64)], dens=0.35, keep="yard"),
             "outpost": dict(R=R, shape="square", wall=(60, 30, 30), ground=(120, 70, 50), roofs=[(150, 40, 36), (40, 30, 30)], dens=0.5, keep="yard"),
             "walled": dict(R=R, shape="oct", wall=(30, 20, 44), ground=(150, 140, 120), roofs=[(110, 80, 50), (150, 60, 50), (200, 190, 170)], dens=0.6, keep="tower"),
             "town": dict(R=R, shape="oct", wall=(130, 120, 100), ground=(150, 136, 110), roofs=[(160, 40, 36), (110, 80, 50), (150, 150, 150)], dens=0.7, keep="yard"),
             "prison": dict(R=R, shape="square", wall=(36, 30, 40), ground=(80, 78, 84), roofs=[(60, 60, 66), (100, 100, 108)], dens=0.8, keep="hall"),
             "citadel": dict(R=R, shape="star", wall=(60, 24, 24), ground=(130, 70, 50), roofs=[(170, 40, 34), (40, 30, 30), (210, 150, 60)], dens=0.8, keep="castle"),
             "bunker": dict(R=R, shape="square", wall=(90, 90, 90), ground=(110, 110, 104), roofs=[(80, 84, 80)], dens=0.3, keep="yard")}[kind]
        city(pen, bx, by, S, rng, {})
        if kind == "ruin":
            for i in range(40):
                a = rng.random() * 6.28; r = R * math.sqrt(rng.random()); pen.blk(bx + r * math.cos(a), by + r * math.sin(a), bx + r * math.cos(a) + 1, by + r * math.sin(a) + 1, (30, 28, 28))
    elif kind == "tree":
        pen.disc(bx, by, R, (40, 80, 30)); pen.disc(bx - 2, by - 2, R * 0.7, (60, 110, 40)); pen.disc(bx - 3, by - 3, R * 0.35, (90, 140, 60))
        pen.disc(bx + R + 4, by, 3, (200, 190, 170)); pen.disc(bx + R + 4, by, 1.5, (240, 230, 200))
    elif kind == "sky":
        for i in range(7):
            x, y = bx + rng.normal() * R * 0.6, by + rng.normal() * R * 0.6
            pen.disc(x + 3, y + 3, 3, (20, 30, 50)); pen.disc(x, y, 3, (90, 140, 60)); pen.blk(x - 1, y - 1, x, y, (110, 80, 50))
    elif kind == "ice":
        for i in range(26):
            x, y = bx + rng.normal() * R * 0.5, by + rng.normal() * R * 0.5
            pen.poly([(x, y - 4), (x + 2, y + 1), (x - 2, y + 1)], (170, 200, 240)); pen.blk(x, y - 3, x, y - 1, (240, 250, 255))
        house(pen, bx - 3, by + 2, 6, 4, (120, 150, 200), rng, (230, 240, 250))
    elif kind == "wheat":
        for i in range(-R, R, 3): pen.blk(bx - R, by + i, bx + R, by + i + 1, (214, 190, 90) if (i // 3) % 2 else (190, 168, 70))
        city(pen, bx + R + 8, by, dict(R=8, shape="square", wall=(150, 140, 120), ground=(160, 150, 130), roofs=[(150, 60, 50)], dens=0.6, keep="hall"), rng, {})
    elif kind == "tomb":
        pen.disc(bx, by, R, (40, 60, 80)); pen.disc(bx, by, R * 0.5, (120, 80, 200)); pen.blk(bx - 0.5, by - 3, bx + 0.5, by + 3, (90, 220, 230))
    elif kind == "island":
        pen.disc(bx, by, R + 3, (210, 200, 150)); pen.disc(bx, by, R, (90, 140, 60)); house(pen, bx - 3, by - 2, 6, 4, (60, 60, 70), rng, (210, 200, 150))
    elif kind == "arena":
        pen.disc(bx, by, R, (150, 140, 130), sy=0.7); pen.disc(bx, by, R - 2, (196, 170, 110), sy=0.7); pen.disc(bx, by, R - 2, None, outline=(110, 100, 90), sy=0.7)
    elif kind == "mine":
        for i, r in enumerate((R, R * 0.75, R * 0.5, R * 0.28)): pen.disc(bx, by, r, mul((120, 116, 112), 1 - i * 0.18))
        pen.blk(bx - 1, by - 1, bx + 1, by + 1, (20, 18, 18))

# ============================================================================ FULL WORLD
def make_world(wiki_water, wiki_sand, CITIES, log=print):
    city_uv = {k: c["uv"] for k, c in CITIES.items()}
    img, masks = build(wiki_water, wiki_sand, city_uv, log)
    t0 = time.time()
    pen = Pen(img); rng = np.random.default_rng(77)
    water = masks["water"]
    def onwater(x, y):
        xi, yi = int(x), int(y); return 0 <= yi < NBY and 0 <= xi < NBX and water[yi, xi]
    # roads first (under cities)
    for pts in ROADS:
        cp = [B(*p) for p in catmull(pts, 8)]
        pen.line(cp, (118, 110, 98), 1.6); pen.line(cp, (150, 142, 128), 0.9)
    # Capitol City rail lines (the wiki: 50 tracks to stations across the spawn area) - a selection of them
    cu, cv = city_uv["capital"]
    for i in range(12):
        a = 2 * math.pi * i / 12 + 0.13; L = 28 + 16 * ((i * 7) % 5) / 4
        p0 = B(cu + 4 * math.cos(a), cv + 4 * math.sin(a)); p1 = B(cu + L * math.cos(a), cv + L * math.sin(a))
        pen.line([p0, p1], (90, 80, 70), 1.0);
        n = int(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) / 2)
        for k in range(0, n, 1):
            x = p0[0] + (p1[0] - p0[0]) * k / n; y = p0[1] + (p1[1] - p0[1]) * k / n
            if k % 2 == 0: pen.blk(x, y, x, y, (150, 120, 80))
        pen.blk(p1[0] - 2, p1[1] - 2, p1[0] + 2, p1[1] + 2, (160, 150, 130)); pen.blk(p1[0] - 1, p1[1] - 1, p1[0] + 1, p1[1] + 1, (200, 120, 60))
    # obsidian highways out of Spawn
    s0 = B(*SPAWN)
    for k in HIGHWAYS:
        p1 = B(*city_uv[k]); L = math.hypot(p1[0] - s0[0], p1[1] - s0[1]); n = int(L)
        pen.line([s0, p1], (24, 18, 34), 2.0); pen.line([s0, p1], (62, 44, 92), 0.8)
        for j in range(n):          # bridges where the highway crosses water
            x = s0[0] + (p1[0] - s0[0]) * j / n; y = s0[1] + (p1[1] - s0[1]) * j / n
            if onwater(x, y): pen.blk(x - 1, y - 1, x + 1, y + 1, (30, 22, 40))
    # Steampunk -> Northern Council food tunnel (underground: dashed)
    cp = [B(*p) for p in catmull(FOOD_TUNNEL, 10)]
    for i in range(0, len(cp) - 1, 2): pen.line([cp[i], cp[i + 1]], (80, 60, 40), 1.2)
    # cities
    for k, S in CITY_STYLE.items():
        if k not in city_uv: continue
        x, y = B(*city_uv[k]); city(pen, x, y, S, np.random.default_rng(zlib.crc32(k.encode())), {}, masks["river"])
    # Newtopia: three obsidian walls (radii match the animated overlay) and an elder-guardian moat between them
    x, y = B(*city_uv["newtopia"])
    for r, mo in ((59.4, True), (45.7, True), (32.0, False)):
        if mo: pen.disc(x, y, r - 4.5, None, outline=(40, 110, 120), w=2.2, sy=0.78)
        pen.disc(x, y, r, None, outline=(16, 10, 26), w=3.2, sy=0.78); pen.disc(x, y, r, None, outline=(70, 40, 120), w=0.8, sy=0.78)
    # Merchant City: inner hex wall, giant nether portal + owl statue on the east side
    x, y = B(*city_uv["merchant"])
    pen.poly(shape_pts("hex", x, y, 18), None, outline=(120, 110, 96), w=1.6)
    pen.blk(x + 31, y - 6, x + 33, y + 6, (20, 12, 30)); pen.blk(x + 31.5, y - 5, x + 32.5, y + 5, (150, 60, 220))
    pen.disc(x + 38, y, 3, (60, 56, 64)); pen.disc(x + 38, y - 1, 1.6, (236, 236, 236))
    # Highwater docks on the river + arrow cannon towers
    x, y = B(*city_uv["highwater"])
    for i in range(5): pen.blk(x - 40, y + 2 + i * 5, x - 31, y + 3 + i * 5, (150, 112, 70))
    for dx, dy in ((-18, -22), (18, -22)): pen.blk(x + dx - 3, y + dy - 3, x + dx + 3, y + dy + 3, (60, 60, 64)); pen.blk(x + dx - 1, y + dy - 1, x + dx + 1, y + dy + 1, (200, 80, 40))
    # LAW City arrow cannons on the walls
    x, y = B(*city_uv["law"])
    for dx in (-24, -8, 8, 24): pen.blk(x + dx - 2, y - 30, x + dx + 2, y - 27, (50, 50, 56))
    # Spawn: the old blue-and-gold castle, scarred
    x, y = B(*SPAWN)
    pen.blk(x - 9, y - 9, x + 9, y + 9, (200, 170, 70)); pen.blk(x - 7, y - 7, x + 7, y + 7, (60, 90, 170))
    pen.blk(x - 3, y - 3, x + 3, y + 3, (230, 200, 90)); pen.blk(x - 1, y - 1, x + 1, y + 1, (40, 60, 130))
    for (dx, dy) in ((-9, -9), (7, -9), (-9, 7), (7, 7)): pen.blk(x + dx, y + dy, x + dx + 2, y + dy + 2, (220, 190, 80))
    rr = np.random.default_rng(3)
    for i in range(14):
        a = rr.random() * 6.28; r = 14 + rr.random() * 28; pen.disc(x + r * math.cos(a), y + r * math.sin(a), 2 + rr.random() * 4, (34, 30, 30))
    # Fort Feather training camp tents
    # NULL capital end portal
    x, y = B(*city_uv["nullcap"])
    pen.blk(x - 3, y - 3, x + 3, y + 3, (210, 200, 150)); pen.blk(x - 2, y - 2, x + 2, y + 2, (10, 20, 30))
    pen.line([B(*city_uv["nullcap"]), B(city_uv["nullcap"][0], city_uv["nullcap"][1] + 14)], (170, 120, 190), 2)
    # minor places
    for (name, uv, kind, R, note) in MINOR:
        bx, by = B(*uv); minor(pen, name, bx, by, kind, R, np.random.default_rng(zlib.crc32(name.encode())))
    # off-map signposts at the world edge
    for (name, dist, uv, (dx, dy)) in SIGNS:
        bx, by = B(*uv)
        pen.disc(bx, by, 6, (30, 24, 20)); pen.disc(bx, by, 4.6, (240, 214, 120))
    log(f"  features {time.time() - t0:.1f}s")
    return img, masks
