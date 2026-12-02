#!/usr/bin/env python3
"""generate_war_map.py (v2) - "The Unstable SMP Wars" map documentary, 135 s, 1920x1080, 30 fps.

Style follows the reference "Clown's Invasion Explained (MAP Animation)": the wiki's in-game map item
(Map:Spawn Kingdom, traced at 286x240 from ParrotIsKingMap.png) floating on a dark blueprint void,
glowing faction territory blobs, banners + pins with pixel-font labels, soldier swarms, skin heads,
callout chips, timers, a POV window and a CITIES FALLEN list.

Story sources: wiki episodes "Unstable SMP: Civil War" / "Civil War FINALE" (Act I) and the reference
video's narration (Acts II-III: Clown's invasion and Newtopia's last stand).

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

W, H, FPS, DUR = 1920, 1080, 30, 135.0
NFRAMES = int(round(DUR * FPS))
OUT = os.path.join(HERE, "unstable_smp_war_map.mp4")
import world as WD
GU, GV = 286, 240          # wiki-traced core cells
CS = WD.CS                 # master px per map cell (1 cell = 4 blocks = 12 px)
PADX, PADY = -WD.U0 * CS, -WD.V0 * CS     # master px of cell (0, 0)
MW, MH = WD.MW, WD.MH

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
def M(u, v): return (PADX + u * CS + CS / 2, PADY + v * CS + CS / 2)

# ============================================================================= FACTIONS & PLACES
FACTIONS = {
    "royal":  dict(name="PARROT'S KINGDOM", c=(70, 170, 214)),
    "cinder": dict(name="CINDERCREST", c=(236, 188, 52)),
    "nether": dict(name="NETHER KINGDOM", c=(236, 64, 52)),
    "null":   dict(name="NULL / THE END", c=(160, 86, 236)),
    "law":    dict(name="THE LAW", c=(140, 156, 176)),
    "none":   dict(name="", c=(120, 120, 120)),
}
FKEYS = list(FACTIONS); FIDX = {k: i for i, k in enumerate(FKEYS)}

def _cell(px, py): return ((px - 88) / 4.0, (1064 - py - 56) / 4.0)   # wiki marker px -> map cell
CITIES = {   # key: label, cell, initial owner, claim weight
    "spawn":     dict(name="Spawn",            uv=_cell(584, 507),  own="royal", w=1.0),
    "capital":   dict(name="Capitol City",     uv=_cell(386, 491),  own="royal", w=1.1),
    "council":   dict(name="Northern Council", uv=_cell(533, 621),  own="royal", w=1.0),
    "steampunk": dict(name="Steampunk City",   uv=_cell(273, 817),  own="royal", w=1.2),
    "ironclad":  dict(name="Ironclad City",    uv=_cell(783, 865),  own="royal", w=1.2),
    "newtopia":  dict(name="Newtopia",         uv=_cell(264, 266),  own="royal", w=1.25),
    "highwater": dict(name="Highwater City",   uv=_cell(921, 372),  own="royal", w=1.15),
    "law":       dict(name="LAW",              uv=_cell(848, 129),  own="royal", w=1.0),
    "merchant":  dict(name="Merchant City",    uv=_cell(1046, 516), own="royal", w=0.9, lab="left"),
    "fort":      dict(name="Fort Feather",     uv=_cell(1155, 525), own="royal", w=0.8, lab="right"),
    "nullcap":   dict(name="NULL Capital",     uv=(222, 66),        own="royal", show=47.0,  w=0.55, small=True),
    "colony":    dict(name="Clown's Prison Colony", uv=(141, 150),  own="royal", show=55.0,  w=0.45, small=True),
    "cstrong":   dict(name="Cindercrest Stronghold", uv=(362, 112), own="cinder", w=1.7, small=True),
}
CKEYS = list(CITIES)
def UV(k, du=0, dv=0):
    u, v = CITIES[k]["uv"]; return (u + du, v + dv)
BRIDGE = (226, 142)
STRONGHOLDS = [(93, 30), (14, 100), (18, 168), (150, 192), (252, 210), (128, 232), (70, 232), (262, 40)]
SKINS = ["ParrotX2", "TheobaldTheBird", "ReinaDrop", "LettuceK", "Saparata", "FlameFrags", "ShoeBilly_", "Wemmbu",
         "ClownPierce", "FerreMC", "Mugm", "TorrinTheTitan", "4Blaze", "SpokeIsHere", "Nitenly", "Jaden_MAN", "Yungyx", "HoraceAltman"]

# ============================================================================= TIMELINE (story beats)
FLIPS = [
    (11.4, "fort", "cinder"),
    (34.4, "highwater", "cinder"),
    (41.6, "capital", "cinder"), (42.0, "council", "cinder"), (42.3, "steampunk", "cinder"), (42.6, "ironclad", "cinder"),
    (42.9, "merchant", "cinder"), (43.2, "law", "cinder"), (44.0, "spawn", "cinder"),
    (43.6, "nullcap", "cinder"), (44.0, "colony", "cinder"), (47.0, "nullcap", "null"),
    (51.4, "nullcap", "nether"), (53.4, "nullcap", "null"), (55.4, "colony", "nether"),
    (62.4, "spawn", "nether"), (67.6, "highwater", "nether"), (68.9, "nullcap", "nether"),
    (71.0, "merchant", "nether"), (71.4, "fort", "nether"), (72.5, "ironclad", "nether"), (74.3, "law", "nether"),
    (76.2, "steampunk", "nether"), (77.4, "council", "nether"), (87.2, "capital", "nether"),
    (104.8, "colony", "null"),
]
FALLEN = [("SPAWN", 62.4), ("HIGHWATER CITY", 67.6), ("MERCHANT CITY", 71.0), ("IRONCLAD CITY", 72.5), ("LAW", 74.3),
          ("STEAMPUNK CITY", 76.2), ("NORTHERN COUNCIL", 77.4), ("CAPITOL CITY", 87.2)]
FALLEN_WINDOWS = [(70.2, 79.4), (86.4, 89.6), (126.6, 130.6)]

CAM = [
    (0.0, 140, 96, 690), (2.0, 145, 110, 600), (5.4, 150, 126, 395),
    (7.2, 262, 122, 195), (13.0, 256, 122, 179),
    (14.6, 240, 124, 166), (19.2, 238, 124, 159),
    (20.6, 120, 104, 208), (22.2, 150, 128, 250),
    (24.0, 226, 140, 159), (28.4, 222, 146, 166),
    (30.0, 206, 157, 182), (36.6, 204, 156, 166),
    (38.0, 170, 118, 250), (39.8, 112, 104, 214), (41.4, 84, 128, 214), (43.6, 122, 124, 182), (45.8, 170, 100, 560),
    (49.6, 160, 110, 470), (51.2, 214, 74, 214), (55.6, 172, 108, 260),
    (57.2, 124, 124, 195), (61.0, 124, 124, 182), (62.6, 140, 136, 273),
    (64.2, 206, 156, 195), (69.6, 200, 132, 228),
    (71.0, 168, 116, 340), (79.2, 150, 126, 380),
    (81.0, 80, 128, 208), (88.8, 84, 128, 195), (90.2, 120, 140, 520),
    (93.4, 60, 182, 260), (96.0, 60, 182, 247),
    (97.8, 140, 140, 228), (100.0, 142, 150, 195), (105.6, 140, 150, 182),
    (107.6, 72, 176, 266), (118.8, 52, 186, 195),
    (121.0, 110, 180, 300), (125.6, 100, 172, 300),
    (127.6, 150, 120, 470), (131.0, 140, 100, 650), (DUR + 1, 140, 98, 690),
]

TITLES = [
    dict(t0=0.3, t1=5.4, kicker="THE UNSTABLE SMP WARS", sub="ACT I", title="THE CIVIL WAR"),
    dict(t0=46.0, t1=50.0, kicker="ACT II", sub="", title="CLOWNPIERCE'S INVASION"),
    dict(t0=90.0, t1=94.0, kicker="ACT III", sub="", title="NEWTOPIA'S LAST STAND"),
]
ACTS = [(0, 46, "ACT I · THE CIVIL WAR"), (46, 90, "ACT II · CLOWN'S INVASION"), (90, 135.1, "ACT III · NEWTOPIA'S LAST STAND")]

CAPTIONS = [
    (0.6, 5.4, "Parrot became King and opened spawn to new players. The old players broke away and formed Cindercrest."),
    (6.6, 10.6, "Cindercrest strikes Fort Feather, the kingdom's eastern gate. Saparata lures the defenders onto hidden mines, and a redstone blimp follows."),
    (10.6, 13.6, "Parrot springs a TNT trap in the storeroom and escapes through a tunnel to Merchant City."),
    (14.4, 19.4, "At Merchant City Parrot fakes a surrender. Cindercrest flies in by blimp, straight over Reina's hidden arrow cannon."),
    (20.0, 23.4, "A bomb hits the Northern Council. The captured spy talks: Cindercrest is marching on Highwater City, 80% of the kingdom's food."),
    (23.6, 28.6, "Parrot holds the bridge to buy time for 4CVIT's cannon. Cobwebs, Theo's TNT minecarts, then the LAW arrives as a distraction."),
    (29.2, 32.6, "At Highwater the arrow cannons wipe out 70% of Cindercrest. But FlameFrags and ShoeBilly sneak in and destroy both cannons."),
    (32.6, 36.6, "Then Wemmbu flies in with Yungyx and opens fire with orbital strike cannons. Highwater falls and Parrot escapes by boat."),
    (37.2, 40.2, "Parrot raids the Cindercrest blimps and escapes on Happy Ghasts. Reina is captured and traded for LettuceK."),
    (40.2, 43.4, "At Capitol City, Wemmbu's nuke shot kills hundreds. Parrot's own army turns on him."),
    (43.4, 46.0, "Saparata beats Parrot at Spawn and crowns himself the second King. Parrot flees into exile."),
    (50.2, 55.6, "Clown first strikes Spoke's NULL Capital. Spoke takes it back with orbital tech, so Clown seizes every stronghold and imprisons him."),
    (55.8, 61.0, "Parrot walks into Saparata's castle alone and hands him a villager. The two kings shake hands and the Overworld is united."),
    (61.2, 64.2, "Clown walks into Spawn without a fight. Saparata evacuates every civilian to Newtopia."),
    (64.4, 70.0, "Highwater took Cindercrest months to conquer. Clown takes it in 30 seconds with 10,000 soldiers. Parrot and Theo flee with the villagers."),
    (70.2, 79.4, "Merchant City, Ironclad, the LAW (5,000 soldiers and TNT cannons), Steampunk City, the Northern Council. The Overworld falls in four hours."),
    (79.6, 84.4, "Parrot sends Reina to bring 20,000 players from the far edge of the world. At Capitol City, 10,000 defenders face a wall of netherite."),
    (84.4, 89.6, "The walls break. Rather than hand Clown the villagers, Parrot orders them killed, and Capitol City falls: the eighth city."),
    (94.0, 97.8, "50,000 refugees shelter in Newtopia behind three obsidian walls. They only have to hold for 24 hours."),
    (97.8, 101.6, "Spoke, alone with no army, finds his commander's coded message: a pearl orbital cannon loaded with NULL's best fighters."),
    (101.6, 106.4, "With lost soldiers and Cindercrest deserters, Spoke frees his commander from Clown's prison colony, kills 4Blaze, and fires the cannon."),
    (106.6, 113.0, "TNT can't break obsidian, so the Nether digs. The first wall falls. On the second, Saparata patches holes as fast as they're dug."),
    (113.0, 118.8, "The second wall falls too. The Overworld is pushed back to the last gate."),
    (119.0, 126.0, "Parrot calls one final charge for the Overworld, and Reina arrives with 20,000 players behind her. The Nether retreats."),
    (126.4, 130.5, "Eight cities gone. Every NULL stronghold gone. The Overworld is down to one city, and the End wants the Nether next."),
]

CALLOUTS = [
    (5.8, 9.4, "CINDERCREST: THE OLD PLAYERS", (236, 188, 52), "CINDERCREST:", "top"),
    (14.6, 17.2, "FAKE SURRENDER", (240, 240, 240), None, "top"),
    (17.6, 19.4, "ROYAL VICTORY", (70, 170, 214), "VICTORY", "top"),
    (21.0, 23.4, "NEXT TARGET: 80% OF THE FOOD", (236, 188, 52), "80%", "top"),
    (24.0, 27.0, "DELAY THEM", (70, 170, 214), None, "top"),
    (30.4, 32.2, "ARROW CANNON: -70%", (70, 170, 214), "-70%", "top"),
    (33.0, 35.6, "WEMMBU ARRIVES", (196, 110, 255), "WEMMBU", "top"),
    (44.0, 46.0, "SAPARATA: THE SECOND KING", (236, 188, 52), "SECOND KING", "top"),
    (51.4, 54.6, "THE HUNT FOR THE MAFIA TOMB", (230, 72, 50), "MAFIA TOMB", "top"),
    (57.6, 61.0, "OVERWORLD UNITED", (236, 188, 52), "UNITED", "top"),
    (61.6, 64.0, "SPAWN: A GHOST TOWN", (230, 72, 50), None, "top"),
    (72.0, 76.0, "EVERY KILL = ONE LESS SOLDIER", (230, 72, 50), None, "top"),
    (76.4, 79.2, "4 HOURS", (230, 72, 50), None, "top"),
    (85.2, 87.6, "KILL THE VILLAGERS", (230, 72, 50), "KILL", "top"),
    (102.8, 106.0, "THE END IS BACK IN THE WAR", (160, 86, 236), "THE END", "top"),
    (119.4, 121.6, "FOR THE OVERWORLD", (70, 170, 214), None, "top"),
    (122.6, 126.0, "NEWTOPIA SURVIVES", (70, 170, 214), "SURVIVES", "top"),
    (128.2, 130.5, "IT'S TIME WE TAKE THE NETHER", (160, 86, 236), "THE NETHER", "top"),
]

def _clock(t0, t1, total_s):
    def f(t):
        s = max(0.0, math.ceil(total_s * (1 - seg(t, 64.65 + 0.05 * 5.17, 64.65 + 0.92 * 5.17)))); return f"{int(s // 60)}:{int(s % 60):02d}"
    return f
def _hours(t0, t1):
    def f(t):
        h = 24 * seg(t, t0, t1); return f"{int(h):02d}:{int((h % 1) * 60):02d}"
    return f
TIMERS = [
    (21.6, 28.6, "CANNON BUILD", lambda t: f"{max(0, 6 - int(6 * seg(t, 21.6, 30.2)))}H LEFT", (236, 188, 52)),
    (64.6, 69.82, "TIME TO FALL", _clock(64.6, 69.82, 30), (230, 72, 50)),
    (82.0, 85.0, "VILLAGER BREEDING", lambda t: "1 NIGHT + 10 MIN", (236, 188, 52)),
    (94.0, 125.0, "HOLD FOR 24 HOURS", _hours(94.0, 123.0), (70, 170, 214)),
]

SWARMS = [
    dict(f="cinder", path=[(300, 124), (278, 122), UV("fort")], t0=6.4, t1=9.6, n=40, end=11.8, spread=6),
    dict(f="royal", path=[UV("fort", -4, 0)], t0=6.0, t1=6.1, n=18, end=10.8, spread=5, mode="hold"),
    dict(f="cinder", path=[UV("fort"), (250, 118), UV("merchant", 4, -2)], t0=14.6, t1=17.0, n=34, end=18.0, spread=5),
    dict(f="cinder", path=[UV("merchant", 4, -2), (252, 120), UV("fort")], t0=18.0, t1=19.6, n=14, end=20.2, spread=5, mode="retreat"),
    dict(f="royal", path=[UV("merchant")], t0=14.2, t1=14.3, n=22, end=19.6, spread=4, mode="hold"),
    dict(f="cinder", path=[UV("fort"), (242, 132), BRIDGE], t0=23.8, t1=26.4, n=46, end=28.6, spread=6),
    dict(f="royal", path=[(BRIDGE[0] - 6, BRIDGE[1] + 6)], t0=23.6, t1=23.7, n=14, end=26.6, spread=4, mode="hold"),
    dict(f="law", path=[UV("law"), (204, 184), (BRIDGE[0] - 4, BRIDGE[1] + 8)], t0=25.4, t1=27.6, n=20, end=28.8, spread=4),
    dict(f="cinder", path=[BRIDGE, (218, 152), UV("highwater", 6, -3)], t0=29.2, t1=31.0, n=46, end=34.6, spread=7, die=(30.6, 0.7)),
    dict(f="royal", path=[UV("highwater")], t0=29.0, t1=29.1, n=26, end=34.6, spread=5, mode="hold"),
    dict(f="royal", path=[UV("highwater"), (196, 168), (170, 166), (120, 150)], t0=34.6, t1=37.0, n=10, end=37.4, spread=3, mode="retreat"),
    dict(f="cinder", path=[UV("highwater"), (160, 140), UV("capital", 4, 0)], t0=39.6, t1=41.4, n=50, end=44.2, spread=7),
    dict(f="royal", path=[UV("capital")], t0=40.0, t1=40.1, n=30, end=42.0, spread=6, mode="hold", turn=(41.6, "cinder")),
    dict(f="nether", path=[(236, 50), UV("nullcap")], t0=50.6, t1=51.6, n=30, end=53.2, spread=4),
    dict(f="null", path=[(238, 84), UV("nullcap")], t0=52.4, t1=53.4, n=16, end=54.6, spread=3),
    dict(f="nether", path=[UV("spawn", 0, -12), UV("spawn")], t0=61.4, t1=62.4, n=36, end=69.0, spread=5),
    dict(f="royal", path=[UV("capital"), (60, 158), UV("newtopia")], t0=62.6, t1=64.6, n=26, end=65.0, spread=3, mode="stream"),
    dict(f="nether", path=[(196, 142), UV("highwater")], t0=64.8, t1=66.6, n=70, end=72.0, spread=8),
    dict(f="cinder", path=[UV("highwater")], t0=64.6, t1=64.7, n=20, end=67.6, spread=4, mode="hold", die=(65.6, 0.95)),
    dict(f="nether", path=[UV("spawn"), (180, 120), UV("merchant")], t0=69.6, t1=71.0, n=40, end=79.0, spread=7),
    dict(f="nether", path=[UV("council", 20, -30), UV("ironclad")], t0=71.0, t1=72.4, n=40, end=79.0, spread=7),
    dict(f="nether", path=[UV("highwater"), UV("law")], t0=72.6, t1=74.0, n=50, end=79.0, spread=7),
    dict(f="cinder", path=[UV("law")], t0=73.0, t1=73.1, n=14, end=74.6, spread=4, mode="hold", die=(73.6, 0.9)),
    dict(f="nether", path=[UV("council"), (70, 70), UV("steampunk")], t0=74.6, t1=76.0, n=40, end=79.0, spread=7),
    dict(f="nether", path=[UV("spawn"), UV("council")], t0=76.0, t1=77.2, n=40, end=79.0, spread=7),
    dict(f="nether", path=[UV("spawn"), (104, 126), UV("capital", 7, 0)], t0=80.0, t1=82.4, n=90, end=89.0, spread=10),
    dict(f="cinder", path=[UV("capital")], t0=79.8, t1=79.9, n=40, end=87.2, spread=6, mode="hold", die=(84.4, 0.95)),
    dict(f="royal", path=[UV("capital"), (60, 160), UV("newtopia")], t0=87.2, t1=89.4, n=24, end=90.4, spread=3, mode="stream"),
    dict(f="royal", path=[UV("newtopia")], t0=92.6, t1=92.7, n=60, end=126.0, spread=7, mode="hold", die=(108.0, 0.5)),
    dict(f="null", path=[(130, 150)], t0=101.2, t1=101.3, n=10, end=103.4, spread=3, mode="hold"),
    dict(f="nether", path=[UV("colony")], t0=97.6, t1=97.7, n=30, end=104.6, spread=5, mode="hold", die=(103.0, 1.0)),
    dict(f="null", path=[(141, 100), UV("colony")], t0=103.0, t1=104.0, n=40, end=106.4, spread=6, mode="rain"),
    dict(f="nether", path=[UV("capital"), (64, 152), UV("newtopia", 12, -10)], t0=106.8, t1=109.6, n=120, end=124.6, spread=12),
    dict(f="nether", path=[UV("law"), (110, 210), UV("newtopia", 14, 8)], t0=107.2, t1=110.0, n=90, end=124.6, spread=12),
    dict(f="royal", path=[UV("newtopia"), (64, 176)], t0=119.4, t1=121.4, n=40, end=126.0, spread=6, mode="charge"),
    dict(f="royal", path=[(300, 200), (230, 214), (140, 206), UV("newtopia", 20, 6)], t0=121.2, t1=124.0, n=150, end=127.0, spread=12),
    dict(f="nether", path=[UV("newtopia", 12, -6), (90, 150), UV("capital")], t0=123.4, t1=126.2, n=80, end=126.8, spread=10, mode="retreat"),
]
HEADS = [
    ("ParrotX2", 0.4, 5.4, UV("spawn", 0, -14), "royal", "crown"),
    ("Saparata", 5.8, 13.6, [(296, 112), UV("fort", 8, -12)], "cinder", None),
    ("ShoeBilly_", 8.0, 13.6, UV("fort", 18, -14), "cinder", None),
    ("ParrotX2", 7.0, 13.4, [UV("fort", -6, -12), UV("merchant", -6, -12)], "royal", None),
    ("TheobaldTheBird", 7.0, 13.4, [UV("fort", -16, -10), UV("merchant", -16, -10)], "royal", None),
    ("ParrotX2", 14.0, 19.6, UV("merchant", -8, -12), "royal", None),
    ("ReinaDrop", 14.0, 19.6, UV("merchant", -18, -10), "royal", None),
    ("Saparata", 14.6, 19.6, UV("merchant", 14, -14), "cinder", None),
    ("ParrotX2", 23.6, 28.6, (BRIDGE[0] - 10, BRIDGE[1] - 10), "royal", None),
    ("TheobaldTheBird", 23.6, 28.6, (BRIDGE[0] - 20, BRIDGE[1] - 6), "royal", None),
    ("FlameFrags", 23.8, 28.6, (BRIDGE[0] + 14, BRIDGE[1] - 14), "cinder", None),
    ("ParrotX2", 29.0, 36.0, UV("highwater", -12, -12), "royal", None),
    ("ReinaDrop", 29.0, 36.0, UV("highwater", -22, -8), "royal", None),
    ("Saparata", 29.2, 36.0, UV("highwater", 14, -16), "cinder", None),
    ("FlameFrags", 31.0, 36.0, UV("highwater", 22, -8), "cinder", None),
    ("ShoeBilly_", 31.0, 36.0, UV("highwater", 30, -16), "cinder", None),
    ("Wemmbu", 32.8, 36.4, [(232, 120), UV("highwater", 4, -26)], "null", None),
    ("Yungyx", 33.2, 36.4, [(240, 126), UV("highwater", 14, -28)], "cinder", None),
    ("ReinaDrop", 38.4, 40.0, [UV("council", 10, -10)], "royal", "chains"),
    ("LettuceK", 38.6, 40.0, [UV("council", 22, -10)], "cinder", None),
    ("Wemmbu", 40.4, 43.4, UV("capital", 0, -16), "null", None),
    ("ParrotX2", 43.6, 46.0, [UV("spawn", -6, -12), (40, 120)], "royal", "exile"),
    ("Saparata", 43.6, 46.0, UV("spawn", 8, -14), "cinder", "crown"),
    ("ClownPierce", 50.6, 55.6, UV("nullcap", 10, -12), "nether", None),
    ("SpokeIsHere", 50.6, 55.6, [UV("nullcap", -10, -12), UV("nullcap", -10, -12), UV("colony", -6, -12)], "null", "chains_late"),
    ("ParrotX2", 56.0, 61.0, UV("spawn", -8, -14), "royal", None),
    ("Saparata", 56.0, 61.0, UV("spawn", 8, -14), "cinder", None),
    ("ShoeBilly_", 59.4, 61.0, [UV("spawn", 0, -2), UV("highwater")], "cinder", None),
    ("ClownPierce", 61.6, 64.0, UV("spawn", 0, -14), "nether", "crown"),
    ("ParrotX2", 66.8, 69.6, [UV("highwater", -8, -10), (170, 172), (110, 152)], "royal", None),
    ("TheobaldTheBird", 66.8, 69.6, [UV("highwater", -18, -6), (160, 176), (100, 156)], "royal", None),
    ("SpokeIsHere", 68.0, 70.0, [UV("colony", -6, -12), UV("nullcap", -14, 6)], "null", None),
    ("LettuceK", 73.4, 75.0, UV("law", -10, -12), "cinder", None),
    ("ReinaDrop", 79.6, 82.6, [UV("capital", 0, -10), (180, 200), (300, 200)], "royal", None),
    ("ParrotX2", 80.4, 89.0, UV("capital", -12, -14), "royal", None),
    ("Saparata", 80.4, 89.0, UV("capital", 2, -18), "cinder", None),
    ("ClownPierce", 81.4, 89.0, UV("capital", 22, -10), "nether", None),
    ("HoraceAltman", 92.8, 97.0, UV("newtopia", -12, -14), "royal", None),
    ("SpokeIsHere", 97.8, 106.4, [(170, 110), (150, 130), UV("colony", -12, -10)], "null", None),
    ("4Blaze", 101.6, 103.4, UV("colony", 10, -10), "nether", "x_at_102.6"),
    ("Nitenly", 102.4, 106.4, UV("colony", 0, -16), "null", None),
    ("ClownPierce", 107.0, 124.6, UV("newtopia", 24, -18), "nether", None),
    ("Saparata", 110.8, 119.0, UV("newtopia", -4, -18), "cinder", None),
    ("ParrotX2", 119.0, 126.0, UV("newtopia", -14, -16), "royal", None),
    ("ReinaDrop", 121.2, 126.2, [(300, 200), (230, 214), (150, 204), UV("newtopia", 28, 4)], "royal", None),
    ("SpokeIsHere", 129.0, 134.2, UV("nullcap", -10, -14), "null", "crown"),
]
FX = [
    ("mines", 8.0, dict(uv=UV("fort", 6, 4), n=5)),
    ("blimp", 8.6, dict(path=[(300, 100), UV("fort", 0, -6)], t1=10.6, f="cinder")),
    ("boom", 10.8, dict(uv=UV("fort", -2, 2), n=6, big=True)),
    ("tunnel", 11.0, dict(path=[UV("fort"), UV("merchant")], t1=13.0)),
    ("whiteflags", 14.4, dict(city="merchant", t1=17.4)),
    ("blimp", 15.0, dict(path=[UV("fort", -2, -10), UV("merchant", 0, -6)], t1=17.2, f="cinder", dies=17.6)),
    ("volley", 17.2, dict(uv=UV("merchant"), dur=1.6)),
    ("boom", 20.4, dict(uv=UV("council"), n=5)),
    ("target", 21.2, dict(uv=UV("highwater"), t1=23.4)),
    ("webs", 24.2, dict(uv=BRIDGE, t1=27.4)),
    ("boom", 25.2, dict(uv=(BRIDGE[0] + 4, BRIDGE[1] - 2), n=4)),
    ("volley", 30.2, dict(uv=UV("highwater"), dur=1.8)),
    ("boom", 31.8, dict(uv=UV("highwater", -4, -6), n=3)),
    ("beam", 33.6, dict(uv=UV("highwater", 2, 2))), ("beam", 34.2, dict(uv=UV("highwater", -6, 6))), ("beam", 34.8, dict(uv=UV("highwater", 8, -4))),
    ("boat", 34.8, dict(path=[UV("highwater", -4, 6), (190, 172), (160, 168)], t1=37.0)),
    ("ghasts", 37.4, dict(path=[(196, 104), (150, 100), (110, 96)], t1=39.8)),
    ("beam", 40.8, dict(uv=UV("capital"), big=True)),
    ("crown", 44.6, dict(uv=UV("spawn", 0, -24), t1=46.0)),
    ("strongholds", 46.0, dict(t1=135.0)),
    ("portal", 50.4, dict(uv=(236, 50), t1=135.0)),
    ("beam", 52.8, dict(uv=UV("nullcap"), col=(196, 110, 255))),
    ("villager", 56.6, dict(path=[UV("spawn", -14, 0), UV("spawn")], t1=58.0)),
    ("villager", 59.6, dict(path=[UV("spawn"), UV("highwater")], t1=61.0)),
    ("portal", 61.0, dict(uv=UV("spawn", 0, -12), t1=135.0)),
    ("portal", 64.4, dict(uv=(196, 142), t1=135.0)),
    ("boat", 66.8, dict(path=[UV("highwater", -4, 6), (170, 170), (110, 150), UV("capital", 6, 4)], t1=70.0, villagers=True)),
    ("fire", 68.4, dict(uv=UV("nullcap"), t1=72.0)),
    ("portal", 69.4, dict(uv=UV("council", 20, -30), t1=135.0)),
    ("tntcannons", 73.4, dict(uv=UV("law"), t1=75.0)),
    ("walls_capital", 80.0, dict(uv=UV("capital"), breaks=84.4)),
    ("villager", 82.2, dict(path=[UV("capital", -3, 0)], t1=86.0, killed=85.6)),
    ("boom", 84.4, dict(uv=UV("capital", 4, 0), n=5)),
    ("newtopia_walls", 92.6, dict(breaks=(110.4, 116.6), t1=127.0)),
    ("cannon", 99.0, dict(uv=(152, 104), t1=104.4)),
    ("rain", 103.0, dict(uv=UV("colony"), t1=104.6)),
    ("boom", 103.6, dict(uv=UV("colony"), n=6)),
    ("dig", 108.0, dict(uv=UV("newtopia", 10, -6), t1=117.0)),
    ("portal", 128.6, dict(uv=UV("nullcap", 0, 10), t1=135.0, col=(160, 86, 236))),
]
PIPS = [
    (8.6, 13.4, "FORT FEATHER // PARROT POV", "blimp_tnt"),
    (15.0, 19.4, "MERCHANT CITY // ARROW CANNON", "arrow_salvo"),
    (24.2, 28.4, "THE BRIDGE // THEO POV", "cobweb_bridge"),
    (31.4, 36.4, "HIGHWATER CITY // ORBITAL STRIKE", "osc_beam"),
    (37.4, 40.0, "CINDERCREST BLIMPS // RAID", "blimp_raid"),
    (64.65, 69.82, "HIGHWATER CITY // 30 SECONDS", "countdown"),
    (82.6, 88.8, "CAPITOL WALLS // PARROT POV", "capitol"),
    (101.4, 106.2, "PRISON COLONY // SPOKE POV", "pearl_rain"),
    (110.0, 118.6, "NEWTOPIA WALLS // SAPS POV", "obsidian"),
    (120.4, 126.0, "FINAL CHARGE // FOR THE OVERWORLD", "final_charge"),
]
FINALE_T, ENDCARD_T = 126.4, 130.6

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
    L = open(os.path.join(DATA, "skhi.txt")).read().split("\n")
    pal = np.array([[int(c[i:i + 2], 16) for i in (0, 2, 4)] for c in L[1][4:].split(",")], float)
    idx = np.frombuffer(zlib.decompress(base64.b64decode(L[2][4:])), np.uint8).reshape(GV, GU).copy()
    inner8 = np.load(os.path.join(DATA, "sk_inner.npy"))
    vv, uu = np.mgrid[0:GV, 0:GU]
    gx = (88 + 4 * uu + 2) // 8; gy = (56 + 4 * vv + 2) // 8
    inner = inner8[np.clip(gy, 0, inner8.shape[0] - 1), np.clip(gx, 0, inner8.shape[1] - 1)]
    # remove the baked-in wiki labels/pins: copy a texture patch from just above each box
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
    newpal = np.zeros_like(pal)
    iswater = np.zeros(len(pal), bool)
    for i, (r, g_, b_) in enumerate(pal):
        if b_ > r + 22 and b_ >= g_ - 6:
            iswater[i] = True
            lum = (r + g_ + b_) / 3; u_ = clamp((lum - 60) / 60)
            newpal[i] = lerp(np.array((40, 74, 122.)), np.array((92, 146, 176.)), u_)
        elif r > 180 and g_ > 170:
            newpal[i] = (min(255, r * 0.96 + 18), min(255, g_ * 0.98 + 14), min(255, b_ * 0.98 + 12))
        elif r > 140 and g_ > 120 and b_ > 100:
            newpal[i] = (min(255, r * 0.9 + 22), min(255, g_ * 0.92 + 20), min(255, b_ * 0.95 + 16))
        else:
            newpal[i] = (min(255, r * 1.62 + 8), min(255, g_ * 1.22 + 4), b_ * 0.56)
    issand = (pal[:, 0] > 180) & (pal[:, 1] > 170) & ~iswater
    return newpal[idx], inner, iswater[idx], issand[idx]

def build_world():
    t0 = time.time()
    col, inner, water, sand = load_map()
    sand = sand & inner; sand[:, 244:] = False
    master, masks = WD.make_world(water & inner, sand, CITIES, log=print)
    print(f"  world built in {time.time() - t0:.1f}s")
    return master, masks["landc"], None

# ============================================================================= TERRITORY
class Territory:
    TS = 4
    WU0, WV0, WNU, WNV = -40, -40, 470, 330          # territory window (cells)
    def __init__(self, landc):
        vv, uu = np.mgrid[0:self.WNV, 0:self.WNU].astype(float)
        uu += self.WU0; vv += self.WV0
        land = landc[self.WV0 - WD.V0:self.WV0 - WD.V0 + self.WNV, self.WU0 - WD.U0:self.WU0 - WD.U0 + self.WNU]
        land = ndimage.binary_closing(land, iterations=2)
        best = np.full(uu.shape, 1e9); lab = np.full(uu.shape, -1); dseed = np.zeros(uu.shape)
        nz = (fbm(self.WNU, self.WNV, 41, 5, 6) - 0.5) * 16 + (fbm(self.WNU, self.WNV, 42, 4, 18) - 0.5) * 5
        for i, k in enumerate(CKEYS):
            u, v = CITIES[k]["uv"]; dd = np.hypot(uu - u, vv - v); w = dd / CITIES[k]["w"] + nz
            ok = (w < best) & (w < 33); best[ok] = w[ok]; lab[ok] = i; dseed[ok] = dd[ok]
        lab[~land] = -1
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
            prev = cur = CITIES[k]["own"]; r = 9.0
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
        own = np.full(self.lab.shape, -1)
        for i, (a, b, r) in enumerate(st):
            m = self.lab == i
            if not m.any(): continue
            own[m] = FIDX[a]; own[m & (self.dseed <= r * self.maxd[i])] = FIDX[b]
        own[own == FIDX["none"]] = -1
        S = self.TS
        ownS = np.repeat(np.repeat(own, S, 0), S, 1)
        h, w = ownS.shape
        rgb = np.zeros((h, w, 3), np.float32); A = np.zeros((h, w), np.float32)
        for fi, fk in enumerate(FKEYS):
            m = ownS == fi
            if not m.any(): continue
            sm = ndimage.gaussian_filter(m.astype(np.float32), 3.2)
            inside = np.clip((sm - 0.5) * 6 + 0.5, 0, 1)
            edge = np.clip(1 - np.abs(sm - 0.5) * 7, 0, 1)
            glow = ndimage.gaussian_filter(edge, 3.0) * 1.6
            fa = {"royal": 0.16, "cinder": 0.2, "nether": 0.3, "null": 0.34, "law": 0.2}.get(fk, 0.2)
            a = inside * fa + np.clip(edge * 0.85 + glow * 0.30, 0, 0.92) * (sm > 0.22)
            c = self.cols[fi]
            e3 = edge[..., None] * 0.35
            cc = c[None, None, :] * (1 - e3) + np.array((255, 245, 225), np.float32)[None, None, :] * e3
            sel = a > A
            rgb[sel] = cc[sel]; A[sel] = a[sel]
        im0 = Image.fromarray(np.dstack([rgb, A * 255]).astype(np.uint8), "RGBA")
        im = Image.new("RGBA", (WD.WU * S, WD.WV * S), (0, 0, 0, 0))
        im.paste(im0, ((self.WU0 - WD.U0) * S, (self.WV0 - WD.V0) * S))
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
        d.rectangle([0, 1, 9, 19], fill=(46, 104, 200, 255)); d.polygon([(2, 10), (2, 5), (3, 7), (5, 4), (7, 7), (8, 5), (8, 10)], fill=(250, 204, 21, 255))
        d.rectangle([0, 17, 9, 19], fill=(250, 204, 21, 255))
    elif kind == "cinder":
        d.rectangle([0, 1, 9, 19], fill=(30, 24, 26, 255)); d.polygon([(5, 4), (8, 11), (6, 15), (4, 15), (2, 11)], fill=(240, 120, 30, 255))
        d.polygon([(5, 8), (7, 12), (5, 14), (3, 12)], fill=(255, 220, 80, 255)); d.rectangle([0, 1, 1, 19], fill=(150, 30, 30, 255)); d.rectangle([8, 1, 9, 19], fill=(150, 30, 30, 255))
    elif kind == "nether":
        d.rectangle([0, 1, 9, 19], fill=(236, 236, 236, 255)); d.polygon([(5, 5), (8, 10), (5, 15), (2, 10)], fill=(24, 24, 24, 255))
        d.point([(4, 10), (6, 10)], fill=(236, 236, 236, 255))
    elif kind == "null":
        d.rectangle([0, 1, 9, 19], fill=(110, 50, 180, 255)); d.ellipse([2, 7, 7, 12], fill=(10, 8, 14, 255)); d.point([(4, 9), (5, 9)], fill=(220, 140, 255, 255))
    elif kind == "law":
        d.rectangle([0, 1, 9, 19], fill=(110, 124, 140, 255)); d.rectangle([3, 5, 6, 13], fill=(6, 182, 212, 255))
    elif kind == "white":
        d.rectangle([0, 1, 9, 19], fill=(244, 244, 240, 255)); d.rectangle([0, 1, 9, 2], fill=(210, 210, 206, 255))
    else:
        d.rectangle([0, 1, 9, 19], fill=(130, 130, 130, 255))
    return im

def make_icon(kind, s=1):
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    if kind == "portal":
        d.rectangle([3, 0, 12, 15], fill=(18, 12, 28, 255)); d.rectangle([5, 2, 10, 13], fill=(130, 50, 220, 255))
        d.point([(6, 4), (8, 8), (9, 5), (7, 11)], fill=(220, 160, 255, 255))
    elif kind == "stronghold":
        d.rectangle([3, 5, 12, 12], fill=(70, 90, 80, 255)); d.rectangle([4, 3, 11, 6], fill=(40, 120, 110, 255)); d.rectangle([7, 7, 8, 9], fill=(230, 230, 190, 255))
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
        d.polygon([(0, 7), (15, 7), (12, 12), (3, 12)], fill=(130, 90, 50, 255))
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
    u += 1.2 * math.sin(t * 0.21); v += 0.8 * math.cos(t * 0.17)
    cx, cy = M(u, v); cw = w * CS; ch = cw * 9 / 16
    cx = clamp(cx, cw / 2, MW - cw / 2); cy = clamp(cy, ch / 2, MH - ch / 2)
    return cx, cy, cw, ch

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

# ============================================================================= PiP extra scenes
def pip_render(kind, u, t):
    if kind in ("blimp_tnt", "arrow_salvo", "cobweb_bridge", "osc_beam", "blimp_raid", "countdown"):
        b = dict(t0=0, t1=1, pip=kind, atk="cinder", dfn="spawn")
        if kind == "countdown": b.update(atk="nether", dfn="cinder")
        return PS.pip_scene(b, u)
    PW, PH = PS.PW, PS.PH
    if kind == "capitol":
        im = PS.pip_sky("dusk").copy(); d = ImageDraw.Draw(im); G = 140
        PS.p_ground(d, G, (90, 90, 96), (60, 56, 60))
        br = seg(u, 0.32, 0.45)
        PS.p_wall(d, 120, G - 70 + 50 * br, 26, 70 - 50 * br, (150, 150, 156))
        PS.p_army(d, "nether", 24, lerp(330, 150, seg(u, 0, 0.35)), lerp(420, 300, seg(u, 0, 0.35)), G, u * 5, seed=3)
        PS.p_army(d, "cinder", max(2, int(14 * (1 - seg(u, 0.4, 0.9)))), 20, 112, G, u * 5, seed=4)
        for k in range(3):
            vx = 60 + k * 16
            if u < 0.62: d.rectangle([vx, G - 10, vx + 6, G], fill=(170, 120, 90, 255)); d.rectangle([vx + 1, G - 14, vx + 5, G - 10], fill=(150, 100, 70, 255))
            elif u < 0.75: PS.draw_boom(d, vx + 3, G - 6, 10, seg(u, 0.62 + k * 0.03, 0.75), k)
        PS.p_hero(im, "ParrotX2", 40, G); PS.p_hero(im, "Saparata", 92, G)
        if u > 0.2: PS.p_hero(im, "ClownPierce", lerp(300, 200, seg(u, 0.2, 0.5)), G, flip=True)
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
        if u > 0.3: PS.p_hero(im, "Nitenly", 100, G)
    elif kind == "obsidian":
        im = PS.pip_sky("day").copy(); d = ImageDraw.Draw(im); G = 140
        PS.p_ground(d, G)
        walls = [(170, 0.04), (130, 0.76), (90, 9)]
        for i, (x, tb) in enumerate(walls):
            hh = 64 if u < tb else 64 * (1 - seg(u, tb, tb + 0.06))
            d.rectangle([x, G - hh, x + 14, G], fill=(28, 18, 40, 255))
            for yy in range(int(G - hh), G, 6): d.line([(x, yy), (x + 14, yy)], fill=(60, 40, 90, 255))
        front = 150 if u < 0.76 else 110
        PS.p_army(d, "nether", 30, front + 4, front + 140, G, u * 6, spread=1.3, seed=7)
        if int(u * 40) % 3 == 0: PS.draw_boom(d, front + 8, G - 30, 7, (u * 20) % 1, 2)
        PS.p_hero(im, "Saparata", 80 if u > 0.76 else 120, G - 64)
        PS.p_army(d, "spawn", 6, 10, 80, G, u * 6, seed=8)
        for k in range(6):
            ph = (u * 3 + k * 0.17) % 1; x = lerp(100, 260, ph); y = G - 70 + ph * 60
            d.line([(x, y), (x + 6, y + 3)], fill=(240, 236, 210, 255))
    elif kind == "final_charge":
        im = PS.pip_sky("day").copy(); d = ImageDraw.Draw(im); G = 140
        PS.p_ground(d, G)
        d.rectangle([20, G - 40, 34, G], fill=(28, 18, 40, 255))
        ch = seg(u, 0.05, 0.5)
        PS.p_army(d, "spawn", 12, lerp(30, 120, ch), lerp(90, 200, ch), G, u * 7, seed=9)
        PS.p_hero(im, "ParrotX2", lerp(60, 160, ch), G)
        ra = seg(u, 0.35, 0.8)
        PS.p_army(d, "spawn", 40, lerp(330, 170, ra), lerp(460, 300, ra), G, u * 7, spread=1.3, seed=10)
        if u > 0.35: PS.p_hero(im, "ReinaDrop", lerp(320, 200, ra), G)
        PS.p_army(d, "nether", max(3, int(26 * (1 - seg(u, 0.6, 1)))), lerp(200, 230, seg(u, 0.6, 1)), 300, G, u * 7, seed=11)
    else:
        im = PS.pip_sky("day").copy()
    return im.resize((PW * 2, PH * 2), Image.NEAREST)

# ============================================================================= FRAME
MASTER = TERR = FIGS = HEADIMG = HEADS36 = BANNERS = ICONS = VIGNETTE = None
LABELS = {}

def init():
    global MASTER, TERR, FIGS, HEADIMG, HEADS36, BANNERS, ICONS, VIGNETTE
    print("Pre-rendering world and sprites ...")
    MASTER, landc, _ = build_world()
    TERR = Territory(landc)
    FIGS, HEADIMG = load_skins()
    PS.FIGS.update(FIGS)
    PS.FACTIONS.update({"cinder": dict(c=FACTIONS["cinder"]["c"]), "spawn": dict(c=FACTIONS["royal"]["c"]), "nether": dict(c=(196, 40, 32)),
                        "null": dict(c=FACTIONS["null"]["c"]), "law": dict(c=FACTIONS["law"]["c"]), "ally": dict(c=FACTIONS["cinder"]["c"])})
    HEADS36 = {k: v.convert("RGB").resize((36, 36), Image.NEAREST) for k, v in HEADIMG.items()}
    BANNERS = {k: make_banner(k).resize((30, 60), Image.NEAREST) for k in ("royal", "cinder", "nether", "null", "law", "white", "none")}
    ICONS = {k: make_icon(k, 2) for k in ("portal", "stronghold", "villager", "tnt", "crown", "chains", "web", "clock", "cannon", "boat")}
    yy, xx = np.mgrid[0:H, 0:W]
    v = np.clip((np.hypot((xx - W / 2) / (W * 0.6), (yy - H / 2) / (H * 0.6)) - 0.6) * 1.8, 0, 1) * 170
    VIGNETTE = Image.fromarray(v.astype(np.uint8), "L")
    print("  init done")

def render_frame(fi):
    t = fi / FPS
    cx, cy, cw, ch = camera(t)
    x0, y0 = cx - cw / 2, cy - ch / 2
    s = W / cw
    frame = MASTER.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
    TS = Territory.TS
    terr = TERR.image(t)
    tb = (x0 / CS * TS, y0 / CS * TS, (x0 + cw) / CS * TS, (y0 + ch) / CS * TS)
    tr = terr.resize((W, H), Image.BILINEAR, box=tb)
    frame.paste(tr, (0, 0), tr)
    d = ImageDraw.Draw(frame, "RGBA")
    def P(uv):
        mx, my = M(uv[0], uv[1]); return ((mx - x0) * s, (my - y0) * s)
    z = s * CS
    zz = clamp(z / 7.0, 0.7, 2.2)
    # strongholds & portals
    for kind, tf, p in FX:
        if kind == "strongholds" and t >= tf:
            for i, uv in enumerate(STRONGHOLDS):
                taken = t >= 54.2 + i * 0.22
                x, y = P(uv); r = 16 * zz
                col = (230, 72, 50) if taken else (160, 86, 236)
                d.ellipse([x - r, y - r, x + r, y + r], fill=rgba(col, 110)); d.ellipse([x - r * 0.65, y - r * 0.65, x + r * 0.65, y + r * 0.65], fill=rgba(lighten(col, 0.2), 170))
                ic = ICONS["stronghold"]; frame.paste(ic, (int(x - 16), int(y - 16)), ic)
        if kind == "portal" and tf <= t <= p["t1"]:
            x, y = P(p["uv"]); a = seg(t, tf, tf + 0.5)
            c = p.get("col", (147, 51, 234)); g = 18 + 4 * math.sin(t * 4)
            d.ellipse([x - g * zz, y - g * zz * 0.8, x + g * zz, y + g * zz * 0.8], fill=rgba(c, 80 * a))
            ic = ICONS["portal"]; frame.paste(fade_img(ic, a), (int(x - 16), int(y - 16)), fade_img(ic, a))
    # city markers
    for k, C in CITIES.items():
        x, y = P(C["uv"])
        if not (-120 < x < W + 120 and -120 < y < H + 160): continue
        own = TERR.owner_of(k, t)
        if t < C.get("show", -1): continue
        evs = [tf for (tf, fk) in TERR.events[k]]
        sq = 1.0
        for tf in evs:
            if tf - 0.2 < t < tf + 0.5: sq = abs(math.cos((t - tf + 0.2) / 0.7 * math.pi))
        btype = own
        for kind, tf, p in FX:
            if kind == "whiteflags" and p["city"] == k and tf <= t <= p["t1"]: btype = "white"
        small = C.get("small")
        bs = (0.7 if small else 1.0) * clamp(zz, 0.75, 1.5)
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
        lsc = 2 if (small or z < 6.5) else 3
        lab = pf.render(C["name"], lsc, (244, 232, 200), (30, 26, 20))
        lx, ly = int(x - lab.width / 2), int(y + 10 * bs)
        if C.get("lab") == "right" and z < 7.5: lx, ly = int(x + 12 * bs), int(y - lab.height / 2)
        if C.get("lab") == "left" and z < 7.5: lx, ly = int(x - 12 * bs - lab.width), int(y - lab.height / 2)
        d.rectangle([lx - 6, ly - 4, lx + lab.width + 4, ly + lab.height + 2], fill=(20, 16, 12, 150))
        frame.paste(lab, (lx, ly), lab)
    # ---- map labels: region names (wide shots), minor places (close shots), off-map signposts
    ra = 1 - seg(z, 3.3, 4.8)
    if ra > 0.02:
        for (nm, uv) in WD.REGIONS:
            x, y = P(uv)
            if -300 < x < W + 300 and -60 < y < H + 60:
                im = LABELS.get(("R", nm))
                if im is None: im = LABELS[("R", nm)] = pf.render(" ".join(nm), 3, (246, 236, 206), (20, 16, 12))
                fi_ = fade_img(im, ra * 0.62); frame.paste(fi_, (int(x - im.width / 2), int(y - im.height / 2)), fi_)
    ma = seg(z, 5.8, 7.2)
    if ma > 0.02:
        for (nm, uv, kind, R_, note) in WD.MINOR:
            x, y = P(uv)
            if not (-100 < x < W + 100 and -40 < y < H + 40): continue
            im = LABELS.get(("M", nm))
            if im is None: im = LABELS[("M", nm)] = pf.render(nm, 2, (236, 230, 214), (16, 14, 12))
            ry = y + (R_ / 4 + 1.5) * z
            d.rectangle([x - im.width / 2 - 5, ry - 3, x + im.width / 2 + 5, ry + im.height + 3], fill=(14, 12, 10, int(150 * ma)))
            d.polygon([(x, y - 5), (x + 5, y), (x, y + 5), (x - 5, y)], fill=(250, 214, 90, int(230 * ma)), outline=(20, 16, 12, int(255 * ma)))
            fi_ = fade_img(im, ma); frame.paste(fi_, (int(x - im.width / 2), int(ry)), fi_)
    for (nm, dist_, uv, (dx_, dy_)) in WD.SIGNS:
        x, y = P(uv)
        if not (-200 < x < W + 200 and -100 < y < H + 100): continue
        im = LABELS.get(("S", nm))
        if im is None:
            a1 = pf.render(nm, 2, (250, 214, 90), (16, 14, 12)); a2 = pf.render(dist_, 2, (220, 220, 220), (16, 14, 12))
            im = Image.new("RGBA", (max(a1.width, a2.width) + 16, a1.height + a2.height + 20), (12, 12, 16, 200))
            im.paste(a1, (8, 6), a1); im.paste(a2, (8, a1.height + 12), a2); LABELS[("S", nm)] = im
        L_ = math.hypot(dx_, dy_); ux, uy = dx_ / L_, dy_ / L_
        bx_, by_ = x - ux * (im.width / 2 + 10) - im.width / 2, y - uy * (im.height / 2 + 10) - im.height / 2
        bx_ = clamp(bx_, 10, W - im.width - 10); by_ = clamp(by_, 10, H - im.height - 10)
        frame.paste(im, (int(bx_), int(by_)), im)
        tip = (x + ux * 14, y + uy * 14)
        d.polygon([tip, (x - uy * 9, y + ux * 9), (x + uy * 9, y - ux * 9)], fill=(250, 214, 90, 255), outline=(20, 16, 12, 255))
    x, y = P(BRIDGE)
    if 20 < t < 30 and -50 < x < W + 50:
        lab = pf.render("The Bridge", 2, (244, 232, 200), (30, 26, 20))
        d.rectangle([x - lab.width / 2 - 5, y + 10, x + lab.width / 2 + 5, y + 14 + lab.height], fill=(20, 16, 12, 150))
        frame.paste(lab, (int(x - lab.width / 2), int(y + 12)), lab)
    # routes and moving sprites
    for kind, tf, p in FX:
        if kind == "tunnel" and tf <= t <= p["t1"] + 1.0:
            pts = [P(q) for q in catmull(p["path"])]; prog = eout(seg(t, tf, p["t1"]))
            m = max(2, int(len(pts) * prog)); a = 255 * (1 - seg(t, p["t1"], p["t1"] + 1.0))
            for i in range(m - 1):
                if i % 2 == 0: d.line([pts[i], pts[i + 1]], fill=(250, 220, 140, int(a)), width=4)
        if kind == "boat" and tf <= t <= p["t1"] + 0.4:
            pts = [P(q) for q in catmull(p["path"])]
            prog = ease(seg(t, tf, p["t1"]))
            for i in range(len(pts) - 1):
                if i % 2 == 0 and i / len(pts) < prog: d.line([pts[i], pts[i + 1]], fill=(230, 240, 255, 170), width=3)
            bx, by = P(along_c(p["path"], prog))
            ic = ICONS["boat"]; frame.paste(ic, (int(bx - 16), int(by - 16)), ic)
            if p.get("villagers"):
                vi = ICONS["villager"]; frame.paste(vi, (int(bx + 6), int(by - 34)), vi)
        if kind == "villager" and tf <= t <= p["t1"]:
            kt = p.get("killed")
            if kt and t > kt: continue
            q = P(along_c(p["path"], ease(seg(t, tf, p["t1"] - 0.3))))
            vi = ICONS["villager"]; frame.paste(vi, (int(q[0] - 16), int(q[1] - 40)), vi)
        if kind == "blimp" and tf <= t <= p["t1"] + 1.2:
            dies = p.get("dies")
            if dies and t > dies + 0.6: continue
            q = P(along_c(p["path"], ease(seg(t, tf, p["t1"]))))
            yoff = (t - dies) * 120 if (dies and t > dies) else 0
            draw_blimp(d, q[0], q[1] - 30 * zz + yoff, 1.6 * zz, FACTIONS[p["f"]]["c"])
            if dies and dies <= t < dies + 0.6: draw_boom(d, q[0], q[1] - 30 * zz + yoff, 40 * zz, (t - dies) / 0.6, 3)
        if kind == "ghasts" and tf <= t <= p["t1"]:
            for k in range(3):
                q = P(along_c(p["path"], ease(seg(t, tf + k * 0.15, p["t1"]))))
                draw_ghast(d, q[0] + k * 18 * zz, q[1] - 40 * zz + k * 8, 1.6 * zz)
        if kind == "cannon" and tf <= t <= p["t1"]:
            q = P(p["uv"]); ic = ICONS["cannon"]; frame.paste(ic, (int(q[0] - 16), int(q[1] - 16)), ic)
            lab = pf.render("Pearl Orbital Cannon", 2, (230, 200, 255)); frame.paste(lab, (int(q[0] - lab.width / 2), int(q[1] + 18)), lab)
            if t > 102.8:
                ph = seg(t, 102.8, 103.4); dst = P(UV("colony"))
                for k in range(8):
                    fx_ = lerp(q[0], dst[0], ph) + (k - 4) * 6; fy_ = lerp(q[1], dst[1], ph) - math.sin(ph * math.pi) * 120
                    d.rectangle([fx_ - 3, fy_ - 3, fx_ + 3, fy_ + 3], fill=(170, 100, 255, 230))
    # swarms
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
            base = along_c(path, prog)
            spread = S_["spread"] * (0.35 + 0.65 * (prog if mode != "hold" else 1))
            jx = math.sin(t * 3 + k) * 0.4; jy = math.cos(t * 2.6 + k * 1.3) * 0.4
            x, y = P((base[0] + off[0] * spread + jx, base[1] + off[1] * spread * 0.7 + jy))
            if -20 < x < W + 20 and -20 < y < H + 20:
                draw_soldier(d, x, y, fk, 1.25 * zz, int(255 * fade), t * 10 + k)
    # map FX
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
        elif kind == "walls_capital" and tf <= t <= 89:
            x, y = P(p["uv"]); br = t >= p["breaks"]
            for j, r in enumerate((70, 92)):
                if br and j == 0: continue
                rr_ = r * zz; d.ellipse([x - rr_, y - rr_ * 0.75, x + rr_, y + rr_ * 0.75], outline=(60, 50, 70, 230), width=int(7 * zz))
        elif kind == "newtopia_walls" and tf <= t <= p["t1"]:
            x, y = P(UV("newtopia")); a = seg(t, tf, tf + 0.6)
            for j, r in enumerate((56, 80, 104)):
                idx_b = 2 - j
                tb_ = p["breaks"][idx_b] if idx_b < len(p["breaks"]) else None
                if tb_ and t > tb_ + 0.6: continue
                rr_ = r * zz
                al = 255 * a * (1 - (seg(t, tb_, tb_ + 0.6) if tb_ else 0))
                d.ellipse([x - rr_, y - rr_ * 0.78, x + rr_, y + rr_ * 0.78], outline=rgba((26, 16, 40), al), width=int(9 * zz))
                d.ellipse([x - rr_, y - rr_ * 0.78, x + rr_, y + rr_ * 0.78], outline=rgba((120, 70, 200), al * 0.6), width=max(1, int(2 * zz)))
                if tb_ and tb_ < t < tb_ + 0.6: draw_boom(d, x + rr_ * 0.6, y - rr_ * 0.4, 30 * zz, (t - tb_) / 0.6, j)
        elif kind == "dig" and tf <= t <= p["t1"]:
            x, y = P(p["uv"])
            if int(t * 6) % 2 == 0:
                rr = random.Random(int(t * 6))
                for k in range(4):
                    px_, py_ = x + rr.uniform(-60, 60) * zz, y + rr.uniform(-40, 40) * zz
                    d.rectangle([px_ - 4, py_ - 4, px_ + 4, py_ + 4], fill=(26, 16, 40, 230))
        elif kind == "crown" and tf <= t <= p["t1"]:
            x, y = P(p["uv"]); yo = (1 - eback(seg(t, tf, tf + 0.6))) * -40
            ic = ICONS["crown"].resize((48, 48), Image.NEAREST); frame.paste(ic, (int(x - 24), int(y - 24 + yo)), ic)
    # heads
    for (nm, h0, h1, pos, fk, extra) in HEADS:
        if not (h0 <= t <= h1): continue
        a = win(t, h0, h1, 0.3, 0.3)
        uv = along_c(pos, ease(seg(t, h0 + 0.2, h1 - 0.3))) if isinstance(pos, list) else pos
        x, y = P(uv)
        if not (-60 < x < W + 60 and -60 < y < H + 60): continue
        pop = eback(seg(t, h0, h0 + 0.35)); szp = max(2, int(36 * max(0.1, pop)))
        c = FACTIONS[fk]["c"]
        d.rectangle([x - szp / 2 - 4, y - szp / 2 - 4, x + szp / 2 + 4, y + szp / 2 + 4], fill=(14, 14, 18, int(255 * a)))
        d.rectangle([x - szp / 2 - 2, y - szp / 2 - 2, x + szp / 2 + 2, y + szp / 2 + 2], fill=rgba(c, 255 * a))
        hd = HEADS36[nm] if szp == 36 else HEADIMG[nm].convert("RGB").resize((szp, szp), Image.NEAREST)
        if a > 0.98: frame.paste(hd, (int(x - szp / 2), int(y - szp / 2)))
        else: frame.paste(hd, (int(x - szp / 2), int(y - szp / 2)), Image.new("L", hd.size, int(255 * a)))
        if extra == "crown":
            ic = ICONS["crown"]; frame.paste(ic, (int(x - 16), int(y - szp / 2 - 30)), ic)
        if extra == "chains" or (extra == "chains_late" and t > 54.8):
            ic = ICONS["chains"]; frame.paste(ic, (int(x + szp / 2 - 6), int(y - 10)), ic)
        if extra == "exile" and t > h0 + 0.8:
            lab = pf.render("EXILED", 2, (255, 120, 120)); frame.paste(lab, (int(x - lab.width / 2), int(y + 24)), lab)
        if extra and extra.startswith("x_at_"):
            tx_ = float(extra[5:])
            if t > tx_:
                e = seg(t, tx_, tx_ + 0.25) * 22
                d.line([(x - e, y - e), (x + e, y + e)], fill=(255, 40, 40, 255), width=6); d.line([(x - e, y + e), (x + e, y - e)], fill=(255, 40, 40, 255), width=6)
    # ---- screen-space UI
    BPCELL = 350.0      # ~blocks per map cell (Spawn Kingdom ~100,000 blocks across the wiki map)
    for kx in range(-30, 31):
        uu_ = 124 + kx * 10000 / BPCELL; sx = (M(uu_, 0)[0] - x0) * s
        if 60 < sx < W - 60:
            d.line([(sx, 0), (sx, 8)], fill=(120, 150, 190, 150)); d.text((sx + 4, 8), f"X {kx * 10000:,}", font=F(11, FONT_R), fill=(120, 150, 190, 170))
        vv_ = 125 + kx * 10000 / BPCELL; sy = (M(0, vv_)[1] - y0) * s
        if 60 < sy < H - 60:
            d.line([(0, sy), (8, sy)], fill=(120, 150, 190, 150)); d.text((8, sy + 3), f"Z {kx * 10000:,}", font=F(11, FONT_R), fill=(120, 150, 190, 170))
    for (qx, qy, sx_, sy_) in ((28, 28, 1, 1), (W - 28, 28, -1, 1), (28, H - 28, 1, -1), (W - 28, H - 28, -1, -1)):
        d.line([(qx, qy), (qx + sx_ * 44, qy)], fill=(130, 180, 230, 170), width=3); d.line([(qx, qy), (qx, qy + sy_ * 44)], fill=(130, 180, 230, 170), width=3)
    for (a0, a1, lbl) in ACTS:
        if a0 <= t < a1 and t < ENDCARD_T:
            im = pf.render(lbl, 2, (255, 255, 255))
            d.rectangle([44, 44, 44 + im.width + 26, 44 + im.height + 14], fill=(8, 10, 16, 210)); d.rectangle([44, 44, 48, 44 + im.height + 14], fill=(250, 204, 21, 255))
            frame.paste(im, (60, 51), im)
    for (w0, w1) in FALLEN_WINDOWS:
        if w0 <= t <= w1:
            a = win(t, w0, w1, 0.4, 0.4); xo = int((1 - eout(seg(t, w0, w0 + 0.5))) * -420)
            px0, py0 = 44 + xo, 118
            items = FALLEN if w0 > 85 else [f for f in FALLEN if f[1] <= max(t + 1.5, 70.5)]
            hgt = 60 + 34 * len(items)
            d.rectangle([px0, py0, px0 + 360, py0 + hgt], fill=(8, 10, 16, int(215 * a))); d.rectangle([px0, py0, px0 + 4, py0 + hgt], fill=(230, 72, 50, int(255 * a)))
            hd = pf.render("CITIES FALLEN", 2, (240, 110, 90)); frame.paste(fade_img(hd, a), (px0 + 22, py0 + 16), fade_img(hd, a))
            for j, (nm, tfl) in enumerate(items):
                fell = t >= tfl
                im = pf.render(nm, 2, (240, 110, 90) if fell else (255, 255, 255)); yy_ = py0 + 52 + j * 34
                frame.paste(fade_img(im, a), (px0 + 22, yy_), fade_img(im, a))
                if fell:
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
            pw = 500; ph = int(pw * img.height / img.width)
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
    for (c0, c1, txt) in CAPTIONS:
        if c0 <= t <= c1:
            a = win(t, c0, c1, 0.3, 0.3); f = F(27)
            words = txt.split(); lines = []; cur = ""
            for w_ in words:
                tst = (cur + " " + w_).strip()
                if d.textlength(tst, font=f) > 1380 and cur: lines.append(cur); cur = w_
                else: cur = tst
            lines.append(cur)
            lh = 38; tot = lh * len(lines) + 26; ybase = H - 70 - tot
            wmax = max(d.textlength(l, font=f) for l in lines)
            d.rectangle([W / 2 - wmax / 2 - 26, ybase, W / 2 + wmax / 2 + 26, ybase + tot], fill=(6, 8, 14, int(200 * a)))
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

def draw_endcard(frame, d, t):
    a = seg(t, ENDCARD_T, ENDCARD_T + 0.8)
    x0, y0, w, h = 380, 170, 1160, 640
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=(6, 8, 14, int(236 * a)), outline=(250, 204, 21, int(255 * a)), width=3)
    def P_(im, x, y):
        im2 = fade_img(im, a); frame.paste(im2, (int(x - im.width / 2), int(y)), im2)
    P_(pf.render("THE UNSTABLE SMP WARS", 6, (250, 204, 21), (50, 36, 8)), x0 + w / 2, y0 + 40)
    P_(pf.render("WHO WINS?", 3, (200, 210, 230)), x0 + w / 2, y0 + 120)
    stats = [("3", "ACTS"), ("8", "CITIES FALLEN"), ("1", "CITY LEFT"), ("50,000", "REFUGEES SAVED")]
    for i, (v, l) in enumerate(stats):
        cx = x0 + 150 + i * 287
        P_(pf.render(v, 6, (255, 255, 255)), cx, y0 + 190); P_(pf.render(l, 2, (170, 180, 200)), cx, y0 + 256)
    rows = [("THE NETHER", "8 cities, every NULL stronghold", (230, 72, 50)), ("THE OVERWORLD", "Newtopia, its last city", (70, 170, 214)),
            ("NULL / THE END", "Its king is back, and it's coming for the Nether", (160, 86, 236))]
    for i, (nm, desc, c) in enumerate(rows):
        yy = y0 + 320 + i * 70
        d.rectangle([x0 + 70, yy, x0 + 90, yy + 20], fill=rgba(c, 255 * a))
        im = fade_img(pf.render(nm, 3, c), a); frame.paste(im, (x0 + 110, yy - 4), im)
        d.text((x0 + 470, yy - 2), desc, font=F(22), fill=(230, 230, 236, int(255 * a)))
    d.text((x0 + w / 2, y0 + h - 40), "Map: hand-drawn, core from the Unstable Universe wiki, outer lands estimated · Story: wiki Civil War episodes & Clown's Invasion Explained · Skins via NameMC",
           font=F(14, FONT_R), fill=(130, 140, 160, int(255 * a)), anchor="mm")

# ============================================================================= AUDIO CUES (consumed by make_audio.py)
def audio_cues():
    cues = []
    for kind, tf, p in FX:
        if kind == "boom": cues.append((tf, "boom", p.get("n", 4)))
        elif kind == "mines": cues.append((tf, "boom", p["n"]))
        elif kind == "beam": cues.append((tf, "beam_big" if p.get("big") else "beam", 1))
        elif kind == "volley": cues.append((tf, "volley", p["dur"]))
        elif kind == "portal" and tf < 130: cues.append((tf, "portal", 1))
        elif kind == "tntcannons": cues.append((tf, "tnt", 4))
        elif kind == "rain": cues.append((tf, "rain", 1))
        elif kind == "newtopia_walls":
            for b in p["breaks"]: cues.append((b, "wallbreak", 1))
    for (t0_, t1_, label, fn, col) in TIMERS:
        if label == "TIME TO FALL": cues.append((t0_, "ticks30", t1_))
    for (tf, c, fk) in FLIPS: cues.append((tf, "flip", 1))
    for (c0, c1, *_r) in CALLOUTS: cues.append((c0, "chip", 1))
    for (p0, p1, *_r) in PIPS: cues.append((p0, "whoosh", 1))
    for T in TITLES: cues.append((T["t0"], "title", 1))
    cues += [(119.4, "charge", 1), (121.2, "horn", 1), (ENDCARD_T, "title", 1)]
    return sorted(cues)
BATTLE_WINDOWS = [(6.4, 13.6), (14.6, 19.6), (23.6, 28.6), (29.2, 36.6), (39.6, 45.0), (50.4, 55.0), (64.4, 70.0), (70.2, 79.2),
                  (80.0, 89.0), (101.4, 106.0), (106.8, 126.0)]

# ============================================================================= MAIN
def encode_range(args):
    wid, f0, f1, path = args
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-threads", "1", path]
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
                pth = os.path.join(HERE, "stills", f"v3_{tt:06.2f}.png"); im.save(pth); print(pth, f"{time.time() - t0:.2f}s")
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
