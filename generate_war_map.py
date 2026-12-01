#!/usr/bin/env python3
"""generate_war_map.py - "The Unstable SMP Wars" documentary war map (135 s, 1920x1080, 30 fps).

Base geography is traced from the Unstable Universe wiki's interactive maps:
  * Map:Spawn Kingdom (ParrotIsKingMap.png, 1342x1064, 10 markers) -> the core of the Overworld
  * Map:Far Lands Landmarks (FARLANDSMAP.png) -> the striped Far Lands band on the east edge
Commander portraits and battle figures use each player's current Minecraft skin
(UUIDs resolved on NameMC, textures fetched from mc-heads.net) - see skins/*.png.

Run:  python3 generate_war_map.py            (full render -> unstable_smp_war_map.mp4)
      python3 generate_war_map.py --still 34.6 [--still 80 ...]   (PNG stills)
"""
import math, os, sys, subprocess, random, time, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
W, H, FPS, DUR = 1920, 1080, 30, 135.0
NFRAMES = int(round(DUR * FPS))
MW, MH = 2880, 1620          # master overworld buffer
BS = 6                       # Minecraft block size in master px
GW, GH = MW // BS, MH // BS  # 480 x 270 block grid
OUT = os.path.join(HERE, "unstable_smp_war_map.mp4")

FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_M = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
_FC = {}
def F(size, path=FONT_B):
    k = (path, size)
    if k not in _FC: _FC[k] = ImageFont.truetype(path, size)
    return _FC[k]

# ----------------------------------------------------------------------------- helpers
def clamp(x, a=0.0, b=1.0): return a if x < a else b if x > b else x
def ease(x):
    x = clamp(x); return 4 * x * x * x if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2
def eout(x): x = clamp(x); return 1 - (1 - x) ** 3
def lerp(a, b, u): return a + (b - a) * u
def seg(t, t0, t1): return clamp((t - t0) / (t1 - t0)) if t1 > t0 else float(t >= t0)
def win(t, t0, t1, fi=0.4, fo=0.4): return min(seg(t, t0, t0 + fi), 1 - seg(t, t1 - fo, t1))
def hexc(h): return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
def mix(c1, c2, u): return tuple(int(lerp(a, b, u)) for a, b in zip(c1, c2))
def lighten(c, u): return mix(c, (255, 255, 255), u)
def darken(c, u): return mix(c, (0, 0, 0), u)
def rgba(c, a): return (c[0], c[1], c[2], int(clamp(a, 0, 255)))

# ============================================================================= CONFIG
FACTIONS = {
    "spawn":   dict(name="SPAWN KINGDOM", short="ROYAL ARMY",  c=hexc("#2563EB"), c2=hexc("#FACC15")),
    "cinder":  dict(name="CINDERCREST",   short="CINDERCREST", c=hexc("#EA580C"), c2=hexc("#1F2937")),
    "law":     dict(name="THE LAW",       short="LAW",         c=hexc("#64748B"), c2=hexc("#06B6D4")),
    "nether":  dict(name="NETHER KINGDOM", short="NETHER",     c=hexc("#DC2626"), c2=hexc("#4C0519")),
    "null":    dict(name="NULL / END EMPIRE", short="NULL",    c=hexc("#9333EA"), c2=hexc("#09090B")),
    "ally":    dict(name="UNITED OVERWORLD ALLIANCE", short="ALLIANCE", c=hexc("#EAB308"), c2=hexc("#10B981")),
    "neutral": dict(name="UNCLAIMED", short="—", c=(150, 150, 140), c2=(60, 60, 60)),
}
FKEYS = list(FACTIONS)
FIDX = {k: i for i, k in enumerate(FKEYS)}

# Spawn Kingdom wiki-map marker pixels (origin bottom-left, image 1342x1064) -> master px.
def _sk(px, py):
    gx, gy = px / 8.0, (1064 - py) / 8.0
    return (int(696 + (gx - 12) * 12), int(114 + (gy - 9) * 12))

MAP_LOCATIONS = {
    # key: name, (x, y) master px, style, claim radius, initial owner, source
    "spawn_castle": dict(name="Spawn Castle",     xy=_sk(584, 507),  style="castle",    r=150, owner="spawn",  src="wiki"),
    "capital":      dict(name="Capital City",     xy=_sk(386, 491),  style="city",      r=170, owner="spawn",  src="wiki"),
    "council":      dict(name="Northern Council", xy=_sk(533, 621),  style="council",   r=150, owner="spawn",  src="wiki"),
    "steampunk":    dict(name="Steampunk City",   xy=_sk(273, 817),  style="steampunk", r=210, owner="spawn",  src="wiki"),
    "ironclad":     dict(name="Ironclad City",    xy=_sk(783, 865),  style="compound",  r=210, owner="spawn",  src="wiki"),
    "newtopia":     dict(name="Newtopia",         xy=_sk(264, 266),  style="citadel",   r=250, owner="spawn",  src="wiki"),
    "highwater":    dict(name="Highwater City",   xy=_sk(921, 372),  style="coastal",   r=200, owner="spawn",  src="wiki"),
    "law":          dict(name="LAW City",         xy=_sk(848, 129),  style="compound",  r=190, owner="law",    src="wiki"),
    "merchant":     dict(name="Merchant City",    xy=_sk(1046, 516), style="market",    r=150, owner="spawn",  src="wiki"),
    "fort_feather": dict(name="Fort Feather",     xy=_sk(1155, 525), style="fort",      r=130, owner="spawn",  src="wiki"),
    # not on the wiki maps - placed to fit the campaign geography
    "bridge":       dict(name="The Narrow Bridge", xy=(2046, 948),   style="bridge",    r=110, owner="spawn",  src="placed"),
    "redstone":     dict(name="Redstone Town",    xy=(1985, 575),    style="redstone",  r=150, owner="spawn",  src="placed"),
    "flamefrags":   dict(name="FlameFrags' Base", xy=(1640, 1290),   style="fort",      r=130, owner="cinder", src="placed"),
    "cindercrest":  dict(name="Cindercrest",      xy=(2275, 1335),   style="volcanic",  r=230, owner="cinder", src="placed"),
    "advciv":       dict(name="Advanced Civilization", xy=(2615, 1445), style="geometric", r=190, owner="neutral", src="placed"),
    "farlands":     dict(name="Far Lands · Monarch Civ", xy=(2650, 560), style="monarch", r=260, owner="neutral", src="wiki-farlands"),
    "caves":        dict(name="Kingdom of the Caves", xy=(430, 700), style="caves",     r=240, owner="neutral", src="placed"),
    "guardian":     dict(name="Guardian City",    xy=(300, 235),     style="guardian",  r=200, owner="neutral", src="placed"),
    "amplified":    dict(name="The Amplified",    xy=(235, 1060),    style="amplified", r=200, owner="neutral", src="placed"),
    "mist":         dict(name="The Mist · Treebo Village", xy=(500, 1430), style="mist", r=220, owner="neutral", src="placed"),
}
LKEYS = list(MAP_LOCATIONS)
def LXY(k, dx=0, dy=0):
    x, y = MAP_LOCATIONS[k]["xy"]; return (x + dx, y + dy)

SKIN_NAMES = ["ParrotX2", "TheobaldTheBird", "ReinaDrop", "LettuceK", "Saparata", "FlameFrags", "ShoeBilly_",
              "Wemmbu", "ClownPierce", "FerreMC", "Mugm", "TorrinTheTitan", "4Blaze", "SpokeIsHere", "Nitenly",
              "Jaden_MAN", "Yungyx", "HoraceAltman"]
DISPLAY = {"HoraceAltman": "Horace Altman", "TheobaldTheBird": "Theo", "TorrinTheTitan": "Triple T",
           "SpokeIsHere": "Spoke", "LAW_Commanders": "LAW Cmdrs", "Wraiths": "Wraiths"}

# -- Inset (Nether / End) points, normalised
NETHER_PTS = {"castle": (0.74, 0.60), "wastelands": (0.22, 0.30), "p_spawn": (0.44, 0.44), "p_highwater": (0.62, 0.66),
              "p_law": (0.58, 0.82), "p_cinder": (0.80, 0.82), "p_caves": (0.14, 0.52), "p_gold": (0.36, 0.78)}
END_PTS = {"empire": (0.66, 0.40), "portal": (0.30, 0.62), "pillars": (0.46, 0.50), "gate": (0.84, 0.74)}

# ----------------------------------------------------------------------------- battles
# a/d = (start, end) strengths; gear = (side, label, icon, flash_time); flips = (loc, faction, time)
BATTLE_EVENTS = [
 dict(id="fort_feather", name="BATTLE OF FORT FEATHER", act=1, n=1, t0=6.0, t1=14.0, site="fort_feather", zoom=1150,
      atk="cinder", dfn="spawn", a=(1800, 1320), d=(1200, 410), winner="atk", air=True, origin="cindercrest",
      atk_cmd=["Saparata", "FlameFrags"], def_cmd=["ParrotX2", "TheobaldTheBird"],
      gear=[("atk", "War Blimps", "blimp", 7.2), ("def", "TNT Traps", "tnt", 10.6)],
      pip="blimp_tnt", stamp="CINDERCREST VICTORY",
      cap="Cindercrest's war blimps strike Fort Feather. Parrot springs his TNT traps to cover the retreat.",
      flips=[("fort_feather", "cinder", 12.0)],
      arrows=[dict(f="cinder", pts=["cindercrest", (2390, 1080), "fort_feather"], t0=6.1, t1=8.8, kind="blimp"),
              dict(f="spawn", pts=["fort_feather", (2220, 870), "merchant"], t0=11.8, t1=13.6, kind="retreat", w=14)],
      fx=[dict(kind="boom", t=10.7, at="fort_feather", n=5)]),
 dict(id="merchant", name="BATTLE OF MERCHANT CITY", act=1, n=2, t0=14.0, t1=22.0, site="merchant", zoom=1150,
      atk="cinder", dfn="spawn", a=(2400, 700), d=(900, 760), winner="def", air=True, origin="fort_feather",
      atk_cmd=["Saparata", "FlameFrags", "ShoeBilly_"], def_cmd=["ParrotX2", "TheobaldTheBird"],
      gear=[("atk", "War Blimps", "blimp", 14.6), ("def", "Arrow Cannon", "arrow_cannon", 17.4)],
      pip="arrow_salvo", stamp="ROYAL VICTORY",
      cap="After a fake surrender, Parrot unveils hidden Arrow Cannons. The blimp wave is shredded.",
      flips=[],
      arrows=[dict(f="cinder", pts=["fort_feather", (2230, 760), "merchant"], t0=14.2, t1=16.6, kind="blimp"),
              dict(f="cinder", pts=["merchant", (2240, 770), "fort_feather"], t0=20.0, t1=21.8, kind="retreat", w=14)],
      fx=[dict(kind="volley", t=17.4, dur=2.4, at="merchant")]),
 dict(id="bridge", name="BATTLE OF THE BRIDGE", act=1, n=3, t0=22.0, t1=29.0, site="bridge", zoom=1000,
      atk="cinder", dfn="spawn", a=(2000, 1520), d=(800, 290), winner="atk", air=False, origin="fort_feather",
      dname="ROYAL ARMY + LAW",
      atk_cmd=["Saparata", "FlameFrags"], def_cmd=["ParrotX2", "LAW_Commanders"],
      gear=[("def", "Cobweb Walls", "cobweb", 23.4), ("def", "LAW Phalanx", "shield", 25.4), ("atk", "Elytra Maces", "mace", 26.8)],
      pip="cobweb_bridge", stamp="CINDERCREST BREAKTHROUGH",
      cap="At the narrow pass Parrot stalls with cobwebs. LAW reinforces from the south, but Cindercrest breaks through.",
      flips=[("bridge", "cinder", 27.6)],
      arrows=[dict(f="cinder", pts=["fort_feather", (2150, 930), "bridge"], t0=22.2, t1=24.6, kind="army"),
              dict(f="law", pts=["law", (1980, 1220), "bridge"], t0=24.6, t1=26.6, kind="army", w=16)],
      fx=[]),
 dict(id="highwater", name="BATTLE OF HIGHWATER CITY", act=1, n=4, t0=29.0, t1=38.0, site="highwater", zoom=1150,
      atk="cinder", dfn="spawn", a=(3000, 2150), d=(1500, 180), winner="atk", air=True, origin="bridge",
      atk_cmd=["Saparata", "FlameFrags", "ShoeBilly_", "Wemmbu"], def_cmd=["ParrotX2", "ReinaDrop"],
      gear=[("def", "Arrow Cannon", "arrow_cannon", 30.4), ("atk", "Infiltrators", "mace", 32.2),
            ("atk", "Orbital Strike Cannon", "osc", 34.4)],
      pip="osc_beam", stamp="HIGHWATER FALLS",
      cap="FlameFrags and ShoeBilly_ sabotage the Arrow Cannons. Saparata calls in Wemmbu, and his Orbital Strike Cannon hits Highwater.",
      flips=[("highwater", "cinder", 35.6)],
      arrows=[dict(f="cinder", pts=["bridge", (1990, 1010), "highwater"], t0=29.2, t1=31.4, kind="blimp"),
              dict(f="cinder", pts=["cindercrest", (2100, 1210), "highwater"], t0=29.6, t1=32.0, kind="army", w=18)],
      fx=[dict(kind="beam", t=34.4, at="highwater")]),
 dict(id="capital", name="FALL OF THE CAPITAL", act=1, n=5, t0=38.0, t1=45.0, site="capital", zoom=1500, zoom_site=(1300, 860),
      atk="cinder", dfn="spawn", a=(4000, 3550), d=(1000, 140), winner="atk", air=True, origin="highwater",
      atk_cmd=["Saparata", "FlameFrags", "ShoeBilly_"], def_cmd=["ParrotX2", "TheobaldTheBird", "ReinaDrop"],
      gear=[("atk", "War Blimps", "blimp", 38.6), ("def", "Happy Ghasts", "ghast", 41.4)],
      pip="blimp_raid", stamp="CAPITAL FALLS · PARROT EXILED",
      cap="Cindercrest closes on the Capital. Parrot, Theo and ReinaDrop raid the blimps and escape on Happy Ghasts into exile.",
      flips=[("spawn_castle", "cinder", 42.6), ("capital", "cinder", 43.0), ("council", "cinder", 43.4),
             ("steampunk", "cinder", 44.0), ("ironclad", "cinder", 44.2), ("redstone", "cinder", 43.8)],
      arrows=[dict(f="cinder", pts=["highwater", (1700, 960), "spawn_castle"], t0=38.2, t1=40.4, kind="blimp"),
              dict(f="cinder", pts=["spawn_castle", (1280, 900), "capital"], t0=40.4, t1=42.4, kind="army", w=18),
              dict(f="spawn", pts=["capital", (1000, 1000), "newtopia"], t0=42.6, t1=44.8, kind="ghast", w=12)],
      fx=[]),
 # ---------------- ACT II
 dict(id="spawn_breach", name="BREACH OF SPAWN CASTLE", act=2, n=6, t0=47.6, t1=52.0, cam_t0=45.2, site="spawn_castle", zoom=1300,
      atk="nether", dfn="cinder", a=(5000, 4880), d=(2500, 1500), winner="atk", air=False, origin="spawn_castle",
      dname="CINDERCREST + ROYALS",
      atk_cmd=["ClownPierce", "FerreMC", "TorrinTheTitan"], def_cmd=["Saparata", "ParrotX2"],
      gear=[("atk", "Nether Portal Strike", "portal_n", 47.8), ("atk", "Netherite Legions", "netherite", 49.0)],
      pip="portal_surge", stamp="SPAWN BREACHED",
      cap="A Nether Portal ignites on top of Spawn Castle. ClownPierce, FerreMC and TorrinTheTitan pour through.",
      flips=[("spawn_castle", "nether", 49.6), ("capital", "nether", 50.4), ("council", "nether", 50.8)],
      arrows=[dict(f="nether", space="nether", pts=["castle", (0.6, 0.48), "p_spawn"], t0=45.6, t1=47.4, kind="army", w=14),
              dict(f="nether", pts=["spawn_castle", (1250, 820), "capital"], t0=49.2, t1=51.2, kind="army", w=18)],
      fx=[dict(kind="portal", t=47.0, dur=6.0, at="spawn_castle", style="nether", link=("nether", "p_spawn"))]),
 dict(id="highwater2", name="FALL OF HIGHWATER · 30-SECOND BLITZ", act=2, n=7, t0=52.0, t1=59.0, site="highwater", zoom=1300,
      atk="nether", dfn="cinder", a=(6000, 5720), d=(1800, 0), winner="atk", air=False, origin="spawn_castle",
      atk_cmd=["ClownPierce", "Mugm"], def_cmd=["FlameFrags", "ReinaDrop"], countdown=True,
      gear=[("atk", "Nether Portal Strike", "portal_n", 52.4), ("atk", "Happy Ghasts", "ghast", 54.0)],
      pip="countdown", stamp="HIGHWATER FALLS IN 30s",
      cap="A crimson portal surge floods Highwater in thirty seconds. ReinaDrop slips away south-east to the Advanced Civilization.",
      flips=[("highwater", "nether", 56.6)],
      arrows=[dict(f="nether", pts=["spawn_castle", (1700, 1000), "highwater"], t0=52.2, t1=54.2, kind="army", w=20),
              dict(f="spawn", pts=["highwater", (2300, 1200), "advciv"], t0=55.8, t1=58.8, kind="army", w=10)],
      fx=[dict(kind="portal", t=52.0, dur=5.0, at="highwater", style="nether", link=("nether", "p_highwater"))]),
 dict(id="law", name="FALL OF LAW CITY", act=2, n=8, t0=59.0, t1=67.0, site="law", zoom=1300,
      atk="nether", dfn="law", a=(7000, 6480), d=(2200, 300), winner="atk", air=False, origin="highwater",
      atk_cmd=["TorrinTheTitan", "FerreMC"], def_cmd=["ParrotX2", "TheobaldTheBird", "LAW_Commanders"],
      gear=[("def", "Kinetic Launcher", "launcher", 61.8), ("atk", "Triple T Mace", "mace", 63.4),
            ("def", "Blimp Extraction", "blimp", 65.0)],
      pip="launcher_ambush", stamp="LAW CITY FALLS",
      cap="Nether legions overrun LAW HQ. Parrot and Theo launch out and are ambushed mid-air by TorrinTheTitan before a Cindercrest blimp pulls them clear.",
      flips=[("law", "nether", 63.8), ("flamefrags", "nether", 65.2), ("redstone", "nether", 66.2)],
      arrows=[dict(f="nether", pts=["highwater", (1880, 1250), "law"], t0=59.2, t1=61.4, kind="army", w=20),
              dict(f="nether", space="nether", pts=["castle", "p_law"], t0=59.4, t1=61.0, kind="army", w=10),
              dict(f="cinder", pts=["law", (2060, 1420), "cindercrest"], t0=64.8, t1=66.8, kind="blimp", w=12)],
      fx=[dict(kind="portal", t=59.2, dur=4.5, at="law", style="nether", link=("nether", "p_law"))]),
 dict(id="cindercrest", name="SIEGE OF CINDERCREST", act=2, n=9, t0=67.0, t1=77.0, site="cindercrest", zoom=1250,
      atk="nether", dfn="cinder", a=(9000, 7800), d=(3500, 600), winner="atk", air=False, origin="law",
      atk_cmd=["ClownPierce", "FerreMC", "TorrinTheTitan"], def_cmd=["Saparata", "ParrotX2", "TheobaldTheBird", "ShoeBilly_"],
      gear=[("def", "Two-Layer Walls", "walls", 67.8), ("atk", "Bow-Boosted Maces", "mace", 69.2),
            ("atk", "Netherite Legions", "netherite", 70.6), ("def", "Chain Escape", "chains", 74.0)],
      pip="siege_walls", stamp="CINDERCREST FALLS",
      cap="ClownPierce storms Cindercrest's two-layer walls. Parrot denies Clown the captive villagers, then escapes up the chains with ShoeBilly_.",
      flips=[("cindercrest", "nether", 74.2), ("steampunk", "nether", 75.2), ("ironclad", "nether", 75.6)],
      arrows=[dict(f="nether", pts=["law", (2050, 1430), "cindercrest"], t0=67.2, t1=69.6, kind="army", w=22),
              dict(f="nether", pts=["highwater", (2200, 1150), "cindercrest"], t0=67.6, t1=70.0, kind="army", w=16),
              dict(f="nether", space="nether", pts=["castle", "p_cinder"], t0=67.4, t1=69.0, kind="army", w=10)],
      fx=[dict(kind="portal", t=67.4, dur=5.0, at="cindercrest", style="nether", link=("nether", "p_cinder"))]),
 dict(id="newtopia", name="BATTLE OF NEWTOPIA", act=2, n=10, t0=77.0, t1=90.0, site="newtopia", zoom=1800, zoom_site=(1300, 1180),
      atk="nether", dfn="spawn", a=(100000, 61000), d=(20000, 12400), winner="def", air=False, origin="spawn_castle",
      dname="NEWTOPIA + ADV. CIV", def_switch=(85.0, "ally", "UNITED OVERWORLD ALLIANCE"),
      atk_cmd=["ClownPierce", "FerreMC", "TorrinTheTitan", "Mugm"], def_cmd=["ParrotX2", "HoraceAltman", "Saparata", "LettuceK"],
      gear=[("def", "Advanced Civ Legions", "advciv", 79.0), ("def", "Kinetic Launchers", "launcher", 81.0),
            ("def", "Three Goat Horns", "horn", 85.0)],
      pip="goat_horns", stamp="NETHER REPULSED",
      cap="100,000 Nether troops converge on Horace Altman's Newtopia. Parrot's 20,000-strong army from the Advanced Civilization arrives in time.",
      cap2=(85.0, "Three goat horns sound. ParrotX2, Saparata and LettuceK unite as the Three Kings, and the Nether falls back."),
      flips=[("newtopia", "ally", 87.0), ("advciv", "ally", 87.4), ("merchant", "ally", 87.8), ("fort_feather", "ally", 88.0),
             ("bridge", "ally", 88.2), ("caves", "ally", 88.6), ("steampunk", "ally", 88.8)],
      arrows=[dict(f="nether", pts=["spawn_castle", (1250, 1050), "newtopia"], t0=77.2, t1=80.0, kind="army", w=30),
              dict(f="nether", pts=["capital", (1040, 1050), "newtopia"], t0=77.4, t1=80.2, kind="army", w=24),
              dict(f="nether", pts=["law", (1350, 1330), "newtopia"], t0=77.6, t1=80.6, kind="army", w=26),
              dict(f="spawn", pts=["advciv", (1900, 1560), (1300, 1420), "newtopia"], t0=78.0, t1=82.4, kind="army", w=22),
              dict(f="nether", pts=["newtopia", (1200, 1000), "spawn_castle"], t0=86.0, t1=88.6, kind="retreat", w=20),
              dict(f="nether", pts=["newtopia", (1300, 1300), "law"], t0=86.2, t1=88.8, kind="retreat", w=18)],
      fx=[dict(kind="horns", t=85.0, at="newtopia")]),
 # ---------------- ACT III
 dict(id="null_invasion", name="NULL INVADES FROM THE END", act=3, n=11, t0=92.6, t1=98.0, cam_t0=90.4, site="spawn_castle", zoom=1200,
      atk="null", dfn="nether", a=(3000, 2940), d=(1200, 90), winner="atk", air=False, origin="spawn_castle",
      atk_cmd=["SpokeIsHere", "Nitenly"], def_cmd=["FerreMC"],
      gear=[("atk", "End Portal TNT Breach", "portal_e", 93.0), ("atk", "TNT Minecarts", "minecart", 94.0),
            ("atk", "Invis Squads", "invis", 95.6)],
      pip="end_breach", stamp="NULL CAPITAL ESTABLISHED",
      cap="SpokeIsHere pushes TNT minecarts through the End Portal, blows open Spawn Castle's guard trap and plants NULL's Overworld capital.",
      flips=[("spawn_castle", "null", 95.0), ("council", "null", 96.0)],
      arrows=[dict(f="null", space="end", pts=["empire", (0.48, 0.58), "portal"], t0=90.8, t1=92.6, kind="army", w=12)],
      fx=[dict(kind="portal", t=92.6, dur=5.4, at="spawn_castle", style="end", link=("end", "portal")),
          dict(kind="boom", t=94.6, at="spawn_castle", n=6)]),
 dict(id="farlands", name="BATTLE OF THE FAR LANDS", act=3, n=12, t0=98.0, t1=106.0, site="farlands", zoom=1250,
      atk="null", dfn="ally", a=(2500, 1580), d=(1400, 480), winner="atk", air=True, origin="spawn_castle",
      dname="WEMMBU + MONARCH CIV",
      atk_cmd=["SpokeIsHere", "Wraiths"], def_cmd=["Wemmbu", "Jaden_MAN"],
      gear=[("atk", "Wither-Skeleton Flyers", "flyer", 99.8), ("atk", "TNT Duping", "tnt", 101.4), ("def", "Riptide Escape", "trident", 104.0)],
      pip="farlands", stamp="COSTLY NULL VICTORY",
      cap="NULL Wraiths and TNT-duping wither-skeleton flying machines hit the Far Lands. Wemmbu escapes on a Riptide trident.",
      flips=[("farlands", "null", 104.4)],
      arrows=[dict(f="null", pts=["spawn_castle", (1900, 640), (2350, 520), "farlands"], t0=98.2, t1=101.0, kind="blimp", w=18)],
      fx=[]),
 dict(id="mob_cannon", name="NETHER vs NULL · THE ORBITAL MOB CANNON", act=3, n=13, t0=106.0, t1=115.0, site="spawn_castle", zoom=1300,
      atk="nether", dfn="null", a=(8000, 4400), d=(3500, 2850), winner="def", air=False, origin="capital",
      atk_cmd=["ClownPierce", "4Blaze"], def_cmd=["SpokeIsHere", "Nitenly"],
      gear=[("atk", "Nether Portal Strike", "portal_n", 106.6), ("atk", "Portal TNT Minecarts", "minecart", 108.0),
            ("def", "Orbital Mob Cannon", "warden", 110.4)],
      pip="warden_rain", stamp="NETHER ASSAULT SHATTERED",
      cap="ClownPierce strikes NULL over use of the Nether highway, and 4Blaze shells their capital. Spoke answers with the Orbital Mob Cannon.",
      cap2=(110.4, "Wardens rain from the sky onto the crimson ranks, and the Nether assault breaks."),
      flips=[],
      arrows=[dict(f="nether", pts=["capital", (1300, 800), "spawn_castle"], t0=106.4, t1=108.4, kind="army", w=22),
              dict(f="nether", space="nether", pts=["castle", (0.6, 0.5), "p_spawn"], t0=106.2, t1=107.8, kind="army", w=12)],
      fx=[dict(kind="portal", t=106.2, dur=4.0, at="capital", style="nether", link=("nether", "p_spawn")),
          dict(kind="wardens", t=110.4, at="spawn_castle")]),
 dict(id="caves", name="KINGDOM OF THE CAVES", act=3, n=14, t0=115.0, t1=119.0, site="caves", zoom=1300,
      atk="nether", dfn="ally", a=(6000, 1500), d=(3000, 2600), winner="def", air=False, origin="steampunk", front="FRONT 1 / 3",
      atk_cmd=["FerreMC", "Mugm"], def_cmd=["Yungyx", "ParrotX2", "Saparata"],
      gear=[("def", "Ice-Boat Highway", "iceboat", 116.4), ("def", "Combined Maces", "mace", 117.4)],
      pip="caves_ice", stamp="NETHER CRUSHED",
      cap="Multi-front war. In the mountains Yungyx, Parrot and Saparata crush a Nether invasion of the Kingdom of the Caves.",
      flips=[],
      arrows=[dict(f="nether", space="nether", pts=["castle", (0.4, 0.62), "p_caves"], t0=115.0, t1=116.4, kind="army", w=10),
              dict(f="nether", pts=[(760, 620), "caves"], t0=115.2, t1=116.6, kind="army", w=18),
              dict(f="ally", pts=["caves", (1000, 760), "capital"], t0=118.0, t1=119.0, kind="ice", w=10)],
      fx=[dict(kind="portal", t=115.0, dur=2.4, at="caves", style="nether", link=("nether", "p_caves"))]),
 dict(id="guardian", name="NAVAL CLASH AT GUARDIAN CITY", act=3, n=15, t0=119.0, t1=122.6, site="guardian", zoom=1250,
      atk="nether", dfn="ally", a=(4000, 3560), d=(3200, 1900), winner="atk", air=False, origin="caves", front="FRONT 2 / 3",
      atk_cmd=["ClownPierce"], def_cmd=["Jaden_MAN", "ParrotX2"],
      gear=[("atk", "Nether Battleships", "ship", 119.4), ("def", "Combined Blimps", "blimp", 120.4)],
      pip="fleet", stamp="ALLIED FLEET WITHDRAWS",
      cap="The Overworld fleet meets ClownPierce's battleships over Guardian City and is forced to withdraw.",
      flips=[("guardian", "nether", 121.6)],
      arrows=[dict(f="nether", pts=[(640, 120), (470, 160), "guardian"], t0=119.1, t1=120.4, kind="ship", w=16),
              dict(f="ally", pts=["guardian", (330, 560), "amplified"], t0=121.6, t1=122.6, kind="retreat", w=12)],
      fx=[]),
 dict(id="mist", name="RETREAT THROUGH THE AMPLIFIED & THE MIST", act=3, n=16, t0=122.6, t1=126.0, site="mist", zoom=1350, zoom_site=(400, 1260),
      atk="nether", dfn="ally", a=(3000, 2720), d=(2000, 1280), winner="atk", air=False, origin="amplified", front="FRONT 3 / 3",
      atk_cmd=["ClownPierce", "Mugm"], def_cmd=["ShoeBilly_", "LettuceK"],
      gear=[("def", "Happy Ghast Flock", "ghast", 122.8), ("atk", "Capture", "chains", 124.6)],
      pip="mist_retreat", stamp="SHOEBILLY_ CAPTURED",
      cap="The allies fall back across the Amplified under Happy Ghast cover. In the Mist, ShoeBilly_ is captured.",
      flips=[("mist", "nether", 125.0), ("amplified", "nether", 125.4)],
      arrows=[dict(f="ally", pts=["amplified", (330, 1300), "mist"], t0=122.7, t1=124.0, kind="ghast", w=12),
              dict(f="nether", pts=[(800, 1300), "mist"], t0=123.0, t1=124.4, kind="army", w=16)],
      fx=[]),
]
BATTLES = {b["id"]: b for b in BATTLE_EVENTS}
for _b in BATTLE_EVENTS:
    _b.setdefault("dname", None); _b.setdefault("cam_t0", _b["t0"] - 0.1)

EXTRA_FLIPS = [("advciv", "spawn", 58.6)]
FINALE_T0, ENDCARD_T0 = 126.0, 130.4

TITLES = [
    dict(t0=0.3, t1=5.6, kicker="THE UNSTABLE SMP WARS", act="ACT I", title="THE CIVIL WAR", big=True),
    dict(t0=45.0, t1=49.2, kicker="ACT II", act="", title="CLOWNPIERCE'S NETHER INVASION"),
    dict(t0=90.0, t1=94.0, kicker="ACT III", act="", title="THE INTERDIMENSIONAL WORLD WAR"),
]
ACT_RANGES = [(0, 45, "ACT I · THE CIVIL WAR"), (45, 90, "ACT II · THE NETHER INVASION"), (90, 135.1, "ACT III · THE WORLD WAR")]
CAPTIONS = [
    (0.6, 5.8, "The Spawn Kingdom under ParrotX2 faces Cindercrest in the south-east. The map is traced from the Unstable Universe wiki.", "spawn"),
    (FINALE_T0 + 0.2, ENDCARD_T0, "Saparata lights a golden counter-invasion portal at Newtopia, aimed straight at ClownPierce's fortress deep in the Nether.", "ally"),
]

# ============================================================================= WORLD
def fbm(gw, gh, seed, octaves=5, base=3, persist=0.5):
    rng = np.random.default_rng(seed); out = np.zeros((gh, gw)); amp = 1.0; tot = 0.0
    for o in range(octaves):
        nx = base * 2 ** o; ny = max(2, int(round(nx * gh / gw)))
        g = rng.random((ny + 1, nx + 1))
        z = ndimage.zoom(g, (gh / (ny + 1), gw / (nx + 1)), order=3, mode="nearest")[:gh, :gw]
        if z.shape != (gh, gw): z = np.pad(z, ((0, gh - z.shape[0]), (0, gw - z.shape[1])), mode="edge")
        out += amp * z; tot += amp; amp *= persist
    out /= tot; out = (out - out.min()) / (out.max() - out.min() + 1e-9)
    return out

def gauss(xx, yy, cx, cy, sx, sy=None):
    sy = sy or sx
    return np.exp(-(((xx - cx) / sx) ** 2 + ((yy - cy) / sy) ** 2))

def build_world():
    t_0 = time.time()
    yy, xx = np.mgrid[0:GH, 0:GW].astype(float)
    xb = xx * BS + 3; yb = yy * BS + 3     # master px of block centre
    # ---- traced Spawn Kingdom map
    sk = np.load(os.path.join(DATA, "sk_clean.npy")).astype(float)      # 133 x 167 x 3
    inner = np.load(os.path.join(DATA, "sk_inner.npy"))
    gxi = 12 + ((xx - 116) // 2).astype(int); gyi = 9 + ((yy - 19) // 2).astype(int)
    valid = (gxi >= 0) & (gxi < sk.shape[1]) & (gyi >= 0) & (gyi < sk.shape[0])
    gxc = np.clip(gxi, 0, sk.shape[1] - 1); gyc = np.clip(gyi, 0, sk.shape[0] - 1)
    tin = valid & inner[gyc, gxc]
    tcol = sk[gyc, gxc]
    tr, tg, tb = tcol[..., 0], tcol[..., 1], tcol[..., 2]
    twater = (tb > tr + 22) & (tb >= tg - 4)
    tsnow = (tr > 170) & (tg > 170) & (tb > 140)
    # ---- procedural surroundings
    e = fbm(GW, GH, 11, 6, 3)
    m = fbm(GW, GH, 23, 5, 4)
    n2 = fbm(GW, GH, 37, 4, 8)
    land = e.copy() + 0.08
    land -= 0.9 * gauss(xb, yb, 250, 230, 520, 420)        # NW ocean (Guardian City)
    land -= 0.5 * gauss(xb, yb, 120, 620, 180, 260)
    land -= 0.45 * gauss(xb, yb, 560, 60, 300, 120)
    land += 0.30 * gauss(xb, yb, 430, 700, 260, 240)       # Kingdom of the Caves massif
    land += 0.35 * gauss(xb, yb, 235, 1060, 200, 200)      # Amplified
    land += 0.25 * gauss(xb, yb, 2275, 1335, 230, 210)     # Cindercrest highland
    land += 0.25 * gauss(xb, yb, 2615, 1445, 260, 200)     # Advanced Civ plain
    land += 0.20 * gauss(xb, yb, 500, 1430, 260, 200)      # Mist
    pwater = land < 0.42
    # transition: dither nearest traced colour into a band outside the traced map
    d_out, idx = ndimage.distance_transform_edt(~tin, return_indices=True)
    near_col = tcol[idx[0], idx[1]]; near_water = twater[idx[0], idx[1]]
    band = np.zeros((GH, GW), bool)
    # ---- base colours
    col = np.zeros((GH, GW, 3))
    water = np.where(tin, twater, np.where(band, near_water, pwater))
    # procedural land palette sampled from the traced map's own greens
    LANDP = np.array([(88, 120, 88), (88, 104, 88), (104, 120, 88), (120, 120, 72), (56, 104, 40), (56, 104, 56), (88, 120, 72)], float)
    li = np.clip((m * 6.99).astype(int), 0, 6)
    pcol = LANDP[li]
    col[:] = pcol
    col[tin] = tcol[tin]
    col[band] = near_col[band]
    # region overrides (outside the traced map)
    out = ~tin & ~band
    def region(cx, cy, rx, ry, thr=0.45):
        return out & (gauss(xb, yb, cx, cy, rx, ry) + 0.25 * (n2 - 0.5) > thr)
    caves = region(430, 700, 230, 220)
    col[caves & ~water] = np.array([(120, 120, 120), (135, 135, 135), (100, 100, 100)])[(n2[caves & ~water] * 2.99).astype(int)]
    peaks = caves & (e > 0.62); col[peaks & ~water] = (236, 240, 246)
    ampl = region(235, 1060, 190, 190); col[ampl & ~water] = (128, 128, 128)
    mist = region(500, 1430, 250, 190, 0.4)
    snowy = mist & ~water
    col[snowy] = np.where((m[snowy] > 0.5)[:, None], np.array([(46, 74, 52)]), np.array([(224, 232, 236)]))
    cin = region(2275, 1335, 210, 190, 0.42)
    col[cin & ~water] = np.array([(62, 58, 60), (78, 70, 66), (50, 46, 48)])[(n2[cin & ~water] * 2.99).astype(int)]
    lava = cin & (n2 > 0.66) & ~water
    adv = region(2615, 1445, 230, 160, 0.45); col[adv & ~water] = (112, 160, 72)
    # Far Lands band from the wiki Far Lands map (east edge)
    fl = np.array(Image.open(os.path.join(DATA, "farlands.png")).convert("RGB")).astype(float)  # 56 x 106
    fband = (xb >= 2400) & (yb < 1180)
    fx0 = ((xx - 400) * 76 / 80 + 30).astype(int)
    ty = (yy % 112).astype(int); fy = np.where(ty < 56, ty, 111 - ty)
    fcol = fl[np.clip(fy, 0, 55), np.clip(fx0, 0, 105)]
    edgefade = (xb >= 2400) & (xb < 2440) & (n2 > 0.5 + (xb - 2400) / 80.0)
    fb = fband & ~edgefade
    col[fb] = fcol[fb]
    fr, fg, fbb = fcol[..., 0], fcol[..., 1], fcol[..., 2]
    fwater = (fbb > fr + 40) & (fbb > fg + 20) & (fr < 120)
    water[fb] = fwater[fb]
    voidm = fb & (fr > 140) & (fbb > 190) & (fg > 170) & (np.abs(fr - fbb) > 25)   # void lands (pale blue noise)
    # guardian city water stays deep; ensure ocean for NW
    gmask = gauss(xb, yb, 300, 235, 140, 110) > 0.5
    water[gmask] = True
    # ---- water depth bands
    dist_land = ndimage.distance_transform_edt(water)
    shallow = np.array((58, 86, 150.)); mid = np.array((40, 62, 122.)); deep = np.array((28, 44, 94.)); abyss = np.array((20, 30, 70.))
    dl = dist_land
    wcol = np.where((dl < 2.5)[..., None], shallow, np.where((dl < 7)[..., None], mid, np.where((dl < 16)[..., None], deep, abyss)))
    wcol = wcol * (0.95 + 0.1 * n2[..., None])
    # traced water keeps a hint of the map's own tone
    wcol = np.where(tin[..., None], 0.85 * wcol + 0.15 * np.array([tr, tg, tb]).transpose(1, 2, 0), wcol)
    col = np.where(water[..., None], wcol, col)
    # ---- enhance land colours (dull map-photo -> crisp dynmap)
    lnd = ~water & ~voidm
    c = col[lnd]; mx = c.mean(1, keepdims=True)
    c = mx + (c - mx) * 1.6; c = c * np.array([1.2, 1.14, 0.86]) + 8
    col[lnd] = np.clip(c, 0, 255)
    col[lava] = (230, 110, 30)
    # uncharted lands beyond the wiki map: dimmer & desaturated (reference style), Far Lands band keeps full colour
    unch = ~tin & ~fb
    g_ = col[unch].mean(1, keepdims=True)
    col[unch] = (0.6 * col[unch] + 0.4 * g_) * 0.72
    # map-item paper frame around the traced Spawn Kingdom map
    dt = ndimage.distance_transform_edt(~tin)
    frame_ = (~tin) & (dt <= 2.5)
    col[frame_] = np.where((dt[frame_] > 1.5)[:, None], np.array([(120, 96, 66)]), np.array([(206, 184, 140)]))
    water = water & ~frame_
    # ---- elevation & hill-shade
    elev = 0.45 * e + 0.25 * n2 + 0.06 * np.minimum(ndimage.distance_transform_edt(~water), 14)
    elev += 0.9 * (caves & ~water) * e + 0.8 * peaks + 1.4 * (ampl & (n2 > 0.55)) + 0.5 * cin
    elev += 0.35 * tsnow * tin
    elev[water] = 0
    gy_, gx_ = np.gradient(ndimage.gaussian_filter(elev, 0.8))
    shade = 1.0 + 2.6 * (-gx_ - gy_)
    shade = np.clip(shade, 0.62, 1.32)
    shade[water] = 1.0
    jit = 0.94 + 0.12 * np.random.default_rng(9).random((GH, GW))
    jit[water] = 0.985 + 0.03 * np.random.default_rng(10).random(water.sum())
    col = np.clip(col * shade[..., None] * jit[..., None], 0, 255)
    # ---- upscale to master with block texture
    big = np.repeat(np.repeat(col, BS, 0), BS, 1)
    yy2, xx2 = np.mgrid[0:MH, 0:MW]
    edge = ((yy2 % BS) == BS - 1) | ((xx2 % BS) == BS - 1)
    wbig = np.repeat(np.repeat(water, BS, 0), BS, 1)
    big[edge & ~wbig] *= 0.9
    tex = ((yy2 % BS) // 2 + (xx2 % BS) // 2) % 2 == 0
    big[tex & ~wbig] *= 1.035
    master = Image.fromarray(np.clip(big, 0, 255).astype(np.uint8))
    # ---- claim regions (territory)
    claim = np.full((GH, GW), -1, int); best = np.full((GH, GW), 1e9)
    for i, k in enumerate(LKEYS):
        L = MAP_LOCATIONS[k]; x, y = L["xy"]
        d = np.hypot(xb - x, yb - y) / L["r"]
        ok = (d < 1.0) & (d < best)
        claim[ok] = i; best[ok] = d[ok]
    landish = ~water | gmask
    claim[~landish] = -1
    dseed = best.copy()
    print(f"  world built in {time.time() - t_0:.1f}s")
    return master, dict(claim=claim, dseed=dseed, water=water, tin=tin)

# ----------------------------------------------------------------------------- structures (drawn on master)
def snap(v): return int(round(v / BS)) * BS
def blk(d, x, y, w, h, c, outline=None):
    x, y = snap(x), snap(y)
    d.rectangle([x, y, x + w * BS - 1, y + h * BS - 1], fill=c, outline=outline)

def draw_structures(master):
    d = ImageDraw.Draw(master)
    rng = random.Random(4)
    # highways (stone) and the ice-boat highway
    def road(pts, c=(150, 150, 146), w=2, edge=(110, 110, 106)):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            x0, y0, x1, y1 = snap(x0), snap(y0), snap(x1), snap(y1)
            d.line([(x0, y0), (x1, y0)], fill=edge, width=(w + 1) * BS); d.line([(x1, y0), (x1, y1)], fill=edge, width=(w + 1) * BS)
            d.line([(x0, y0), (x1, y0)], fill=c, width=w * BS); d.line([(x1, y0), (x1, y1)], fill=c, width=w * BS)
    L = lambda k: MAP_LOCATIONS[k]["xy"]
    road([L("spawn_castle"), L("capital")]); road([L("spawn_castle"), L("council")]); road([L("council"), L("steampunk")])
    road([L("spawn_castle"), (1438, 1050), L("newtopia")]); road([L("spawn_castle"), (1700, 847), L("merchant")])
    road([L("merchant"), L("fort_feather")]); road([L("council"), L("ironclad")]); road([L("spawn_castle"), (1700, 1050), L("highwater")])
    road([L("highwater"), L("law")]); road([L("merchant"), L("redstone")]); road([L("highwater"), L("cindercrest")])
    road([L("cindercrest"), L("advciv")])
    road([L("caves"), (900, 700), L("capital")], c=(160, 200, 240), edge=(120, 160, 210))   # ice-boat highway
    for k, Lc in MAP_LOCATIONS.items():
        x, y = Lc["xy"]; s = Lc["style"]
        if s == "castle":
            blk(d, x - 66, y - 66, 22, 22, (170, 170, 166)); blk(d, x - 60, y - 60, 20, 20, (120, 140, 90))
            for cx, cy in [(-66, -66), (54, -66), (-66, 54), (54, 54)]: blk(d, x + cx - 6, y + cy - 6, 4, 4, (110, 110, 110))
            blk(d, x - 24, y - 24, 8, 8, (70, 80, 120)); blk(d, x - 18, y - 18, 6, 6, (60, 66, 100))
            blk(d, x + 72, y + 12, 4, 4, (30, 40, 36)); blk(d, x + 78, y + 18, 2, 2, (60, 200, 180))  # end portal hub
        elif s == "city":
            blk(d, x - 96, y - 72, 32, 24, (150, 150, 146))
            for i in range(44):
                bx = x - 90 + rng.randrange(0, 28) * BS; by = y - 66 + rng.randrange(0, 20) * BS
                blk(d, bx, by, rng.randrange(2, 5), rng.randrange(2, 4), rng.choice([(140, 70, 50), (90, 70, 50), (150, 150, 150), (110, 50, 40), (70, 90, 120)]))
        elif s == "council":
            d.ellipse([x - 42, y - 42, x + 42, y + 42], fill=(200, 200, 196)); d.ellipse([x - 24, y - 24, x + 24, y + 24], fill=(60, 80, 140))
        elif s == "fort":
            blk(d, x - 48, y - 42, 16, 14, (110, 80, 50)); blk(d, x - 42, y - 36, 14, 12, (150, 120, 80))
            for cx, cy in [(-48, -42), (42, -42), (-48, 36), (42, 36)]: blk(d, x + cx, y + cy, 2, 2, (120, 120, 120))
            for i in range(4):
                a = i * 1.7; cx, cy = x + 80 * math.cos(a), y + 70 * math.sin(a)
                d.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=(70, 60, 50), outline=(120, 110, 100), width=4)
        elif s == "market":
            blk(d, x - 72, y - 54, 24, 18, (140, 140, 136)); blk(d, x - 66, y - 48, 22, 16, (180, 170, 140))
            for i in range(30):
                blk(d, x - 66 + (i % 6) * 24, y - 48 + (i // 6) * 18, 2, 2, rng.choice([(220, 60, 60), (60, 160, 220), (240, 200, 40), (120, 200, 60), (200, 90, 200), (240, 140, 40)]))
        elif s == "bridge":
            d.line([(x - 30, y - 90), (x - 10, y), (x + 14, y + 90)], fill=(18, 22, 40), width=30)
            d.line([(x - 30, y - 90), (x - 10, y), (x + 14, y + 90)], fill=(40, 60, 120), width=10)
            blk(d, x - 48, y - 6, 16, 2, (150, 110, 60))
            for i in range(8): blk(d, x - 120 + rng.randrange(0, 40) * BS, y - 120 + rng.randrange(0, 40) * BS, 3, 3, (235, 240, 245))
        elif s == "coastal":
            for tier in range(3):
                for i in range(8):
                    blk(d, x - 72 + i * 18, y - 60 + tier * 30, 2 + (i % 2), 3, mix((180, 170, 150), (90, 110, 150), tier / 3))
            for i in range(5): blk(d, x - 60 + i * 30, y + 36, 1, 7, (130, 100, 60))   # docks
            for i in range(6): blk(d, x - 160 + i * 6, y - 120, 1, 10, (220, 190, 60) if i % 2 else (190, 160, 40))   # wheat
            for cx, cy in [(-110, 20), (100, -60)]: blk(d, x + cx, y + cy, 2, 2, (20, 20, 24))
        elif s == "compound":
            blk(d, x - 60, y - 60, 20, 20, (90, 96, 104)); blk(d, x - 48, y - 48, 16, 16, (130, 136, 144))
            for i in range(6): blk(d, x - 42 + (i % 3) * 30, y - 42 + (i // 3) * 42, 4, 2, (60, 70, 84))
        elif s == "steampunk":
            for i in range(16):
                blk(d, x - 72 + (i % 4) * 36, y - 60 + (i // 4) * 30, 4, 3, (184, 106, 64) if i % 3 else (80, 160, 140))
            for i in range(4):
                cx, cy = x - 60 + i * 40, y + 70; d.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], outline=(200, 150, 60), width=4)
        elif s == "redstone":
            for i in range(9): blk(d, x - 54 + (i % 3) * 42, y - 42 + (i // 3) * 36, 3, 3, (150, 140, 130))
            d.line([(x - 70, y + 60), (x + 70, y + 60), (x + 70, y - 60)], fill=(200, 20, 20), width=6)
        elif s == "volcanic":
            d.ellipse([x - 120, y - 120, x + 120, y + 120], outline=(230, 110, 30), width=12)
            blk(d, x - 84, y - 84, 28, 28, (40, 36, 40)); blk(d, x - 72, y - 72, 24, 24, (90, 70, 60))
            blk(d, x - 54, y - 54, 18, 18, (40, 36, 40)); blk(d, x - 42, y - 42, 14, 14, (110, 85, 70))
            blk(d, x - 18, y - 18, 6, 6, (234, 88, 12))
            for cx, cy in [(-150, -60), (140, -90), (130, 90)]:
                blk(d, x + cx, y + cy, 1, 4, (120, 100, 70)); d.ellipse([x + cx - 24, y + cy - 34, x + cx + 30, y + cy - 14], fill=(160, 160, 160))
        elif s == "citadel":
            for j in range(40):
                for i in range(34):
                    if j in (0, 1, 38, 39) or i in (0, 1, 32, 33):
                        stripe = [(160, 160, 160), (130, 100, 70), (100, 170, 70)][((i + j) // 2) % 3]
                        blk(d, x - 120 + i * BS * 1, y - 102 + j * BS, 1, 1, stripe)
            for i in range(30): blk(d, x - 100 + (i % 6) * 30, y - 84 + (i // 6) * 30, 3, 3, (170, 160, 150))
            for i in range(6): blk(d, x - 40 + i * 18, y + 140, 1, 1, (20, 20, 20))   # escape tunnel shafts
        elif s == "caves":
            for cx, cy in [(-50, -20), (40, 30), (-10, 60), (70, -50)]: blk(d, x + cx, y + cy, 3, 2, (16, 16, 20))
            blk(d, x - 30, y - 30, 10, 10, (90, 90, 96)); blk(d, x - 18, y - 18, 6, 6, (160, 200, 240))
        elif s == "geometric":
            for r_ in range(4):
                rr = 90 - r_ * 22
                d.polygon([(x, y - rr), (x + rr, y), (x, y + rr), (x - rr, y)], fill=[(236, 236, 230), (120, 220, 230), (236, 236, 230), (40, 180, 200)][r_])
        elif s == "monarch":
            blk(d, x - 48, y - 48, 16, 16, (90, 60, 120)); blk(d, x - 36, y - 36, 12, 12, (200, 170, 60)); blk(d, x - 18, y - 18, 6, 6, (120, 80, 160))
        elif s == "guardian":
            blk(d, x - 72, y - 48, 24, 16, (60, 110, 100)); blk(d, x - 60, y - 36, 20, 12, (99, 171, 158))
            for i in range(8): blk(d, x - 54 + (i % 4) * 30, y - 30 + (i // 4) * 30, 1, 1, (220, 240, 230))
        elif s == "amplified":
            for i in range(26):
                cx = x + rng.randint(-160, 160); cy = y + rng.randint(-150, 150)
                d.rectangle([snap(cx) + 8, snap(cy) + 8, snap(cx) + 30, snap(cy) + 50], fill=(50, 50, 56))
                blk(d, cx, cy, 3, 3, (150, 150, 150)); blk(d, cx + 6, cy, 1, 1, (240, 244, 250))
        elif s == "mist":
            for i in range(7): blk(d, x - 60 + (i % 4) * 36, y - 30 + (i // 4) * 40, 3, 3, (110, 80, 50))
    # fog over the Mist
    fog = Image.new("L", (MW, MH), 0); fd = ImageDraw.Draw(fog)
    x, y = MAP_LOCATIONS["mist"]["xy"]
    for i in range(40):
        cx, cy = x + rng.randint(-260, 260), y + rng.randint(-200, 180); r = rng.randint(50, 120)
        fd.ellipse([cx - r, cy - r * 0.6, cx + r, cy + r * 0.6], fill=70)
    from PIL import ImageFilter
    fog = fog.filter(ImageFilter.GaussianBlur(24))
    master.paste((235, 238, 242), (0, 0), fog)

# ----------------------------------------------------------------------------- insets
def build_insets():
    IW, IH = 1040, 686; bs = 8; gw, gh = IW // bs, IH // bs
    yy, xx = np.mgrid[0:gh, 0:gw].astype(float)
    # NETHER
    e = fbm(gw, gh, 71, 5, 3); m = fbm(gw, gh, 72, 4, 4)
    col = np.zeros((gh, gw, 3)); col[:] = (112, 36, 36)
    col[m > 0.62] = (68, 64, 70)                    # basalt deltas
    col[(m < 0.25)] = (150, 26, 40)                 # crimson forest
    lava = e < 0.30
    col[lava] = (236, 110, 24)
    col[(e > 0.3) & (e < 0.33)] = (255, 170, 40)
    col *= (0.88 + 0.24 * np.random.default_rng(3).random((gh, gw)))[..., None]
    nb = np.repeat(np.repeat(np.clip(col, 0, 255), bs, 0), bs, 1)
    nether = Image.fromarray(nb.astype(np.uint8)); d = ImageDraw.Draw(nether)
    # highway
    d.line([(int(0.05 * IW), int(0.5 * IH)), (int(0.95 * IW), int(0.5 * IH))], fill=(30, 26, 30), width=14)
    d.line([(int(0.44 * IW), int(0.1 * IH)), (int(0.44 * IW), int(0.9 * IH))], fill=(30, 26, 30), width=14)
    cx, cy = NETHER_PTS["castle"][0] * IW, NETHER_PTS["castle"][1] * IH
    d.rectangle([cx - 110, cy - 90, cx + 110, cy + 90], fill=(44, 20, 24)); d.rectangle([cx - 80, cy - 62, cx + 80, cy + 62], fill=(84, 26, 30))
    d.rectangle([cx - 40, cy - 30, cx + 40, cy + 30], fill=(30, 12, 16)); d.rectangle([cx - 14, cy - 10, cx + 14, cy + 10], fill=(230, 180, 40))
    for i in range(4):
        tx, ty = cx + (-1) ** i * 110, cy + (-1) ** (i // 2) * 90; d.rectangle([tx - 20, ty - 20, tx + 20, ty + 20], fill=(60, 20, 24))
    wx, wy = NETHER_PTS["wastelands"][0] * IW, NETHER_PTS["wastelands"][1] * IH
    rr = random.Random(5)
    for i in range(14): bx, by = wx + rr.randint(-110, 110), wy + rr.randint(-70, 70); d.rectangle([bx, by, bx + 24, by + 16], fill=(120, 116, 120))
    # END
    gw2, gh2 = gw, gh
    col = np.zeros((gh2, gw2, 3)); col[:] = (10, 8, 16)
    rng = np.random.default_rng(8); st = rng.random((gh2, gw2)) > 0.985; col[st] = (180, 170, 220)
    e2 = fbm(gw2, gh2, 81, 4, 3)
    yyn, xxn = yy / gh2, xx / gw2
    main = (np.hypot((xxn - 0.46) * 1.4, yyn - 0.5) < 0.30 + 0.08 * (e2 - 0.5))
    isl = ((np.hypot((xxn - 0.84) * 1.4, yyn - 0.72) < 0.12 + 0.08 * (e2 - 0.5)) |
           (np.hypot((xxn - 0.16) * 1.4, yyn - 0.22) < 0.09 + 0.06 * (e2 - 0.5)) |
           (np.hypot((xxn - 0.75) * 1.4, yyn - 0.2) < 0.08 + 0.06 * (e2 - 0.5)))
    col[main | isl] = (222, 222, 160)
    col[(main | isl)] *= (0.85 + 0.25 * e2[(main | isl)])[..., None]
    eb = np.repeat(np.repeat(np.clip(col, 0, 255), bs, 0), bs, 1)
    end = Image.fromarray(eb.astype(np.uint8)); d = ImageDraw.Draw(end)
    for i in range(10):
        a = i / 10 * 2 * math.pi; px_, py_ = 0.46 * IW + 190 * math.cos(a), 0.5 * IH + 140 * math.sin(a)
        d.ellipse([px_ - 16, py_ - 16, px_ + 16, py_ + 16], fill=(20, 14, 30), outline=(147, 51, 234), width=3)
    ex, ey = END_PTS["empire"][0] * IW, END_PTS["empire"][1] * IH
    for i in range(12):
        bx, by = ex + rr.randint(-90, 90), ey + rr.randint(-60, 60); d.rectangle([bx, by, bx + 26, by + 26], fill=(170, 110, 190), outline=(110, 60, 140), width=3)
    return nether, end

# ----------------------------------------------------------------------------- sprites
def load_skins():
    figs, heads = {}, {}
    for n in SKIN_NAMES:
        p = os.path.join(DATA, "skins", n + ".png")
        im = Image.open(p).convert("RGBA"); figs[n] = im; heads[n] = im.crop((4, 0, 12, 8))
    # generic heads for unit groups (no individual skin)
    law = Image.new("RGBA", (8, 8), (100, 110, 124, 255)); dl = ImageDraw.Draw(law)
    dl.rectangle([1, 3, 6, 4], fill=(20, 24, 30)); dl.point([(2, 3), (5, 3)], fill=(6, 182, 212)); dl.rectangle([0, 0, 7, 1], fill=(140, 150, 164))
    wr = Image.new("RGBA", (8, 8), (20, 16, 28, 255)); dw = ImageDraw.Draw(wr)
    dw.rectangle([2, 3, 5, 6], fill=(6, 4, 10)); dw.point([(2, 4), (5, 4)], fill=(190, 90, 255))
    heads["LAW_Commanders"] = law; heads["Wraiths"] = wr
    for k, h in (("LAW_Commanders", law), ("Wraiths", wr)):
        f = Image.new("RGBA", (16, 32)); f.paste(h, (4, 0))
        ImageDraw.Draw(f).rectangle([4, 8, 11, 19], fill=(70, 76, 90, 255) if k[0] == "L" else (30, 20, 40, 255))
        ImageDraw.Draw(f).rectangle([0, 8, 3, 19], fill=(60, 66, 80, 255)); ImageDraw.Draw(f).rectangle([12, 8, 15, 19], fill=(60, 66, 80, 255))
        ImageDraw.Draw(f).rectangle([4, 20, 11, 31], fill=(40, 44, 54, 255)); figs[k] = f
    return figs, heads

def make_banner(fk):
    f = FACTIONS[fk]; c, c2 = f["c"], f["c2"]
    im = Image.new("RGBA", (10, 18), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 9, 0], fill=(110, 80, 50, 255)); d.rectangle([0, 1, 9, 17], fill=c + (255,))
    d.rectangle([0, 15, 9, 17], fill=c2 + (255,))
    if fk == "spawn": d.polygon([(2, 9), (2, 5), (3, 7), (5, 4), (7, 7), (8, 5), (8, 9)], fill=c2 + (255,))
    elif fk == "cinder": d.polygon([(5, 3), (8, 9), (6, 12), (4, 12), (2, 9)], fill=(255, 190, 60, 255)); d.point([(5, 9)], fill=c2 + (255,))
    elif fk == "law": d.rectangle([2, 4, 7, 11], fill=c2 + (255,)); d.rectangle([4, 5, 5, 10], fill=c + (255,))
    elif fk == "nether": d.rectangle([2, 4, 7, 9], fill=(240, 220, 210, 255)); d.point([(3, 6), (6, 6)], fill=c2 + (255,)); d.rectangle([3, 10, 6, 11], fill=(240, 220, 210, 255))
    elif fk == "null": d.ellipse([2, 5, 7, 10], fill=c2 + (255,)); d.point([(4, 7), (5, 7)], fill=(220, 120, 255, 255))
    elif fk == "ally":
        for sx in (2, 5, 8): d.rectangle([sx - 1, 5, sx, 6], fill=c2 + (255,))
        d.rectangle([2, 9, 7, 11], fill=(255, 255, 255, 255))
    return im.resize((40, 72), Image.NEAREST)

def make_icon(kind):
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    if kind == "blimp":
        d.ellipse([1, 3, 14, 9], fill=(190, 190, 196, 255), outline=(90, 90, 96, 255)); d.rectangle([5, 10, 10, 12], fill=(120, 80, 40, 255)); d.polygon([(0, 4), (2, 6), (0, 8)], fill=(234, 88, 12, 255))
    elif kind == "tnt":
        d.rectangle([3, 3, 12, 12], fill=(210, 40, 30, 255)); d.rectangle([3, 6, 12, 9], fill=(240, 240, 240, 255)); d.line([(8, 3), (10, 0)], fill=(80, 60, 40, 255))
    elif kind == "arrow_cannon":
        d.rectangle([2, 4, 11, 13], fill=(120, 120, 120, 255)); d.rectangle([5, 7, 8, 10], fill=(30, 30, 30, 255))
        for i in range(3): d.line([(9, 3 + i * 3), (15, 1 + i * 3)], fill=(240, 230, 200, 255))
    elif kind == "cobweb":
        for a in range(4): d.line([(8, 8), (8 + 7 * math.cos(a * math.pi / 4 * 2 + 0.4), 8 + 7 * math.sin(a * math.pi / 4 * 2 + 0.4))], fill=(240, 240, 240, 255))
        d.ellipse([3, 3, 13, 13], outline=(220, 220, 220, 255)); d.line([(1, 8), (15, 8)], fill=(240, 240, 240, 255)); d.line([(8, 1), (8, 15)], fill=(240, 240, 240, 255))
    elif kind == "shield":
        d.polygon([(3, 2), (13, 2), (13, 9), (8, 14), (3, 9)], fill=(100, 116, 139, 255), outline=(6, 182, 212, 255))
    elif kind == "mace":
        d.line([(3, 13), (9, 7)], fill=(120, 90, 50, 255), width=2); d.rectangle([8, 2, 14, 8], fill=(160, 160, 170, 255), outline=(80, 80, 90, 255))
    elif kind == "osc":
        d.ellipse([2, 2, 14, 14], outline=(255, 60, 60, 255), width=2); d.ellipse([6, 6, 10, 10], fill=(255, 220, 220, 255)); d.line([(8, 0), (8, 16)], fill=(255, 80, 80, 255))
    elif kind == "ghast":
        d.rectangle([3, 2, 12, 10], fill=(236, 240, 244, 255), outline=(150, 170, 190, 255)); d.rectangle([3, 7, 12, 8], fill=(110, 170, 230, 255))
        for x in (4, 7, 10): d.line([(x, 11), (x, 14)], fill=(200, 200, 210, 255))
    elif kind == "portal_n":
        d.rectangle([3, 1, 12, 14], fill=(20, 16, 30, 255)); d.rectangle([5, 3, 10, 12], fill=(150, 60, 230, 255)); d.point([(6, 5), (8, 9), (9, 6)], fill=(220, 160, 255, 255))
    elif kind == "portal_e":
        d.rectangle([1, 1, 14, 14], fill=(60, 80, 60, 255)); d.rectangle([3, 3, 12, 12], fill=(8, 20, 24, 255)); d.point([(5, 6), (9, 4), (10, 10), (6, 10)], fill=(120, 255, 230, 255))
    elif kind == "netherite":
        d.rectangle([3, 2, 12, 13], fill=(70, 62, 66, 255), outline=(30, 26, 28, 255)); d.rectangle([5, 5, 10, 6], fill=(120, 100, 100, 255))
    elif kind == "launcher":
        d.rectangle([2, 10, 13, 14], fill=(120, 100, 60, 255)); d.line([(4, 9), (6, 5), (8, 9), (10, 5), (12, 9)], fill=(200, 200, 200, 255)); d.polygon([(6, 0), (10, 0), (8, 3)], fill=(255, 200, 60, 255))
    elif kind == "walls":
        d.rectangle([1, 4, 14, 14], fill=(60, 56, 60, 255)); d.rectangle([4, 7, 11, 14], fill=(110, 90, 80, 255))
        for x in (1, 5, 9, 13): d.rectangle([x, 2, x + 1, 4], fill=(60, 56, 60, 255))
    elif kind == "chains":
        for y in range(0, 16, 4): d.ellipse([6, y, 10, y + 4], outline=(170, 170, 180, 255))
    elif kind == "advciv":
        d.polygon([(8, 1), (15, 8), (8, 15), (1, 8)], fill=(236, 236, 230, 255)); d.polygon([(8, 4), (12, 8), (8, 12), (4, 8)], fill=(40, 180, 200, 255))
    elif kind == "horn":
        d.arc([1, 1, 15, 15], 120, 300, fill=(230, 210, 160, 255), width=3); d.ellipse([10, 1, 15, 6], fill=(250, 230, 180, 255))
    elif kind == "minecart":
        d.rectangle([2, 4, 13, 11], fill=(120, 120, 126, 255)); d.rectangle([4, 2, 11, 7], fill=(210, 40, 30, 255)); d.rectangle([4, 4, 11, 5], fill=(240, 240, 240, 255))
        d.ellipse([3, 11, 6, 14], fill=(40, 40, 40, 255)); d.ellipse([9, 11, 12, 14], fill=(40, 40, 40, 255))
    elif kind == "invis":
        d.ellipse([2, 4, 14, 12], outline=(200, 160, 255, 160)); d.line([(2, 14), (14, 2)], fill=(200, 160, 255, 255), width=2)
    elif kind == "flyer":
        d.rectangle([4, 5, 11, 10], fill=(50, 50, 56, 255)); d.line([(0, 6), (4, 7)], fill=(90, 90, 96, 255)); d.line([(11, 7), (15, 6)], fill=(90, 90, 96, 255))
        for x in (5, 8): d.rectangle([x, 2, x + 2, 4], fill=(30, 30, 30, 255))
    elif kind == "trident":
        d.line([(3, 14), (11, 4)], fill=(70, 160, 170, 255), width=2)
        for dx in (-3, 0, 3): d.line([(11 + dx, 1), (11 + dx // 2, 5)], fill=(90, 200, 210, 255))
    elif kind == "warden":
        d.rectangle([3, 2, 12, 13], fill=(16, 40, 56, 255)); d.rectangle([5, 7, 10, 10], fill=(40, 220, 230, 255)); d.point([(5, 4), (10, 4)], fill=(80, 255, 255, 255))
        d.arc([0, 0, 15, 15], 200, 340, fill=(80, 255, 255, 200))
    elif kind == "iceboat":
        d.rectangle([1, 9, 14, 12], fill=(170, 210, 245, 255)); d.polygon([(3, 6), (12, 6), (11, 9), (4, 9)], fill=(140, 100, 60, 255))
    elif kind == "ship":
        d.polygon([(1, 8), (15, 8), (12, 13), (4, 13)], fill=(80, 40, 30, 255)); d.line([(8, 1), (8, 8)], fill=(200, 200, 200, 255)); d.polygon([(8, 1), (13, 6), (8, 6)], fill=(220, 38, 38, 255))
    else:
        d.rectangle([3, 3, 12, 12], fill=(200, 200, 200, 255))
    return im

_ptext_cache = {}
def ptext(text, scale=3, color=(255, 255, 255), size=11, shadow=(0, 0, 0)):
    """Pixel-font text: small aliased render upscaled with nearest-neighbour (Minecraft-like)."""
    k = (text, scale, color, size, shadow)
    if k in _ptext_cache: return _ptext_cache[k]
    f = F(size)
    bb = f.getbbox(text)
    w, h = bb[2] - bb[0] + 3, bb[3] - bb[1] + 3
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im); d.fontmode = "1"
    if shadow is not None: d.text((2 - bb[0], 2 - bb[1]), text, font=f, fill=shadow + (220,))
    d.text((1 - bb[0], 1 - bb[1]), text, font=f, fill=color + (255,))
    im = im.resize((w * scale, h * scale), Image.NEAREST)
    _ptext_cache[k] = im
    return im

# ============================================================================= TERRITORY
class Territory:
    def __init__(self, world):
        self.claim = world["claim"]; self.dseed = world["dseed"]
        n = len(LKEYS)
        self.events = {k: [] for k in LKEYS}   # (t, new_owner)
        for b in BATTLE_EVENTS:
            for loc, fk, t in b["flips"]: self.events[loc].append((t, fk))
        for loc, fk, t in EXTRA_FLIPS: self.events[loc].append((t, fk))
        for k in LKEYS: self.events[k].sort()
        self.lab = self.claim + 1           # 0 = unclaimed
        self.FLIP_DUR = 1.4
        cols = [FACTIONS[k]["c"] for k in FKEYS]
        self.fill = np.array([(0, 0, 0, 0)] + [c + (78,) for c in cols], np.uint8)
        self.fill[1 + FIDX["neutral"]] = (0, 0, 0, 0)
        self.border = np.array([(0, 0, 0, 0)] + [lighten(c, 0.15) + (235,) for c in cols], np.uint8)
        self.border[1 + FIDX["neutral"]] = (0, 0, 0, 0)

    def owners(self, t):
        old = np.zeros(len(LKEYS) + 1, int); new = np.zeros(len(LKEYS) + 1, int); rad = np.full(len(LKEYS) + 1, 9.0)
        for i, k in enumerate(LKEYS):
            o = MAP_LOCATIONS[k]["owner"]; prev = o; cur = o; r = 9.0
            for (tf, fk) in self.events[k]:
                if t >= tf + self.FLIP_DUR: prev = cur = fk
                elif t >= tf: prev, cur, r = cur, fk, eout((t - tf) / self.FLIP_DUR) * 1.05
                else: break
            old[i + 1] = FIDX[prev]; new[i + 1] = FIDX[cur]; rad[i + 1] = r
        return old, new, rad

    def owner_of(self, k, t):
        o = MAP_LOCATIONS[k]["owner"]
        for (tf, fk) in self.events[k]:
            if t >= tf + 0.5 * self.FLIP_DUR: o = fk
        return o

    def image(self, t):
        old, new, rad = self.owners(t)
        lab = self.lab
        own = np.where(self.dseed <= rad[lab], new[lab], old[lab]) + 1
        own[lab == 0] = 0
        rgba_ = self.fill[own].copy()
        # borders between different owners
        b = np.zeros_like(own, bool)
        b[:, 1:] |= own[:, 1:] != own[:, :-1]; b[:, :-1] |= own[:, :-1] != own[:, 1:]
        b[1:, :] |= own[1:, :] != own[:-1, :]; b[:-1, :] |= own[:-1, :] != own[1:, :]
        bm = b & (own > 0)
        rgba_[bm] = self.border[own[bm]]
        # flip front glow
        front = (np.abs(self.dseed - rad[lab]) < 0.06) & (rad[lab] < 1.2) & (lab > 0)
        rgba_[front] = (255, 255, 235, 230)
        return Image.fromarray(rgba_, "RGBA")

    def shares(self, t):
        old, new, rad = self.owners(t)
        own = np.where(self.dseed <= rad[self.lab], new[self.lab], old[self.lab])[self.lab > 0]
        cnt = np.bincount(own, minlength=len(FKEYS)).astype(float)
        cnt[FIDX["neutral"]] = 0
        return cnt / max(cnt.sum(), 1)

# ============================================================================= CAMERA
def cam_on(site_xy, w, fx):
    x, y = site_xy
    return (x + (0.5 - fx) * w, y, w)

def build_camera_keys():
    keys = [(0.0, (MW / 2, MH / 2, MW)), (4.6, (MW / 2, MH / 2, MW * 0.97))]
    for b in BATTLE_EVENTS:
        fx = 0.36 if (b["t0"] < 45 or 114.5 < b["t0"] < 126) else 0.46
        site = b.get("zoom_site") or LXY(b["site"])
        keys.append((b["cam_t0"] + 1.1, cam_on(site, b["zoom"], fx)))
        keys.append((b["t1"] - 0.15, cam_on(site, b["zoom"] * 0.93, fx)))
    keys.append((FINALE_T0 + 3.2, (MW / 2, MH / 2, MW)))
    keys.append((DUR + 1, (MW / 2, MH / 2, MW)))
    return keys
CAM_KEYS = None
def camera(t):
    ks = CAM_KEYS
    for (t0, a), (t1, b) in zip(ks, ks[1:]):
        if t0 <= t <= t1:
            u = ease((t - t0) / (t1 - t0)) if t1 > t0 else 1
            cx, cy = lerp(a[0], b[0], u), lerp(a[1], b[1], u)
            # zoom interpolated in log space for even perceived speed
            w = math.exp(lerp(math.log(a[2]), math.log(b[2]), u))
            break
    else:
        cx, cy, w = ks[-1][1]
    w = min(w, MW); h = w * 9 / 16
    cx = clamp(cx, w / 2, MW - w / 2); cy = clamp(cy, h / 2, MH - h / 2)
    return cx, cy, w, h

def viewport(t):
    u = ease(seg(t, FINALE_T0, FINALE_T0 + 3.0))
    return tuple(int(lerp(a, b, u)) for a, b in zip((0, 0, W, H), (596, 168, 1280, 720)))

def inset_rect(which, t):
    ts = 45.3 if which == "nether" else 90.3
    u = ease(seg(t, FINALE_T0, FINALE_T0 + 3.0))
    if which == "nether": a, b = (18, 128, 440, 290), (40, 168, 520, 343)
    else: a, b = (18, 432, 440, 290), (40, 545, 520, 343)
    x, y, w, h = (lerp(p, q, u) for p, q in zip(a, b))
    x -= (1 - eout(seg(t, ts, ts + 0.9))) * 520
    # tuck the side-maps away while the camera works the far-west fronts (Caves, Guardian City, the Mist)
    hide = seg(t, 114.4, 115.0) * (1 - seg(t, FINALE_T0 + 0.4, FINALE_T0 + 1.4))
    x -= ease(hide) * 520
    return int(x), int(y), int(w), int(h), t >= ts and x + w > 0

# ============================================================================= DRAW PRIMITIVES
def catmull(pts, n=18):
    if len(pts) == 2:
        return [(lerp(pts[0][0], pts[1][0], i / (n * 2)), lerp(pts[0][1], pts[1][1], i / (n * 2))) for i in range(n * 2 + 1)]
    P = [pts[0]] + list(pts) + [pts[-1]]; out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for j in range(n):
            s = j / n; s2, s3 = s * s, s * s * s
            out.append(tuple(0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * s + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * s2 +
                                    (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * s3) for k in (0, 1)))
    out.append(pts[-1]); return out

def path_cut(path, prog):
    L = [0.0]
    for a, b in zip(path, path[1:]): L.append(L[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    tot = L[-1] or 1; tgt = prog * tot; out = [path[0]]
    for i in range(1, len(path)):
        if L[i] <= tgt: out.append(path[i])
        else:
            u = (tgt - L[i - 1]) / max(L[i] - L[i - 1], 1e-6)
            out.append((lerp(path[i - 1][0], path[i][0], u), lerp(path[i - 1][1], path[i][1], u))); break
    return out, tot

def draw_arrow(d, pts, prog, width, color, alpha, dashed=False):
    path = catmull(pts)
    cut, tot = path_cut(path, prog)
    if len(cut) < 2 or tot * prog < 4: return None
    hl = width * 2.0; hw = width * 1.45
    # trim body for head
    body, _ = path_cut(cut, max(0.0, 1 - hl * 0.75 / max(tot * prog, 1)))
    P = cut[-1]; Q = cut[-2] if len(cut) > 1 else cut[0]
    k = len(cut) - 2
    while k > 0 and math.hypot(P[0] - cut[k][0], P[1] - cut[k][1]) < hl * 0.5: k -= 1
    Q = cut[k]
    dx, dy = P[0] - Q[0], P[1] - Q[1]; ln = math.hypot(dx, dy) or 1; dx, dy = dx / ln, dy / ln
    L, R = [], []
    n = len(body)
    for i, (x, y) in enumerate(body):
        if i < n - 1: tx, ty = body[i + 1][0] - x, body[i + 1][1] - y
        else: tx, ty = dx, dy
        tl = math.hypot(tx, ty) or 1; nx, ny = -ty / tl, tx / tl
        ww = width * (0.45 + 0.55 * min(1, i / max(n * 0.25, 1))) / 2
        L.append((x + nx * ww, y + ny * ww)); R.append((x - nx * ww, y - ny * ww))
    B = body[-1]
    head = [(B[0] - dy * hw, B[1] + dx * hw), (P[0] + dx * hl * 0.25, P[1] + dy * hl * 0.25), (B[0] + dy * hw, B[1] - dx * hw)]
    poly = L + [head[2]] + [head[1]] + [head[0]] + R[::-1]
    # note orientation: L side is +normal; head[0] is +normal side
    poly = L + [head[0], head[1], head[2]] + R[::-1]
    dc = darken(color, 0.55)
    d.polygon(poly, fill=rgba(color, alpha * 0.82), outline=rgba(dc, alpha))
    # inner highlight stripe
    if len(body) > 3:
        d.line(body[: max(2, int(len(body) * 0.96))], fill=rgba(lighten(color, 0.35), alpha * 0.45), width=max(1, int(width * 0.16)))
    return P, (dx, dy)

def draw_blimp(d, x, y, s, fcol):
    w, h = 26 * s, 10 * s
    d.ellipse([x - w / 2, y - h / 2, x + w / 2, y + h / 2], fill=(196, 196, 200, 255), outline=(70, 70, 76, 255), width=max(1, int(s)))
    d.rectangle([x - 5 * s, y + h / 2, x + 5 * s, y + h / 2 + 4 * s], fill=(110, 76, 40, 255))
    d.polygon([(x - w / 2, y - 4 * s), (x - w / 2 - 6 * s, y - 7 * s), (x - w / 2 - 6 * s, y + 3 * s)], fill=fcol + (255,))
    d.rectangle([x - 2 * s, y - h / 2 + 1 * s, x + 4 * s, y - h / 2 + 3 * s], fill=fcol + (255,))

def draw_ghast(d, x, y, s):
    d.rectangle([x - 7 * s, y - 7 * s, x + 7 * s, y + 5 * s], fill=(238, 242, 246, 255), outline=(140, 160, 180, 255))
    d.rectangle([x - 7 * s, y - 1 * s, x + 7 * s, y + 1 * s], fill=(110, 170, 230, 255))
    for i in range(-2, 3): d.line([(x + i * 3 * s, y + 5 * s), (x + i * 3 * s, y + 10 * s)], fill=(210, 214, 222, 255), width=max(1, int(s)))

def draw_counter(d, x, y, fk, label=None, s=1.0, font=None):
    c = FACTIONS[fk]["c"]; w, h = 30 * s, 20 * s
    d.rectangle([x - w / 2, y - h / 2, x + w / 2, y + h / 2], fill=c + (240,), outline=(12, 14, 20, 255), width=2)
    d.line([(x - w / 2 + 3, y - h / 2 + 3), (x + w / 2 - 3, y + h / 2 - 3)], fill=(255, 255, 255, 230), width=2)
    d.line([(x - w / 2 + 3, y + h / 2 - 3), (x + w / 2 - 3, y - h / 2 + 3)], fill=(255, 255, 255, 230), width=2)
    if label:
        f = font or F(14)
        d.text((x + w / 2 + 4, y - 9), label, font=f, fill=(255, 255, 255, 240), stroke_width=2, stroke_fill=(0, 0, 0, 220))

def draw_boom(d, x, y, r, ph, seed=0):
    rng = random.Random(seed)
    a = 255 * (1 - ph)
    d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 140, 40, int(a * 0.55)))
    d.ellipse([x - r * 0.6, y - r * 0.6, x + r * 0.6, y + r * 0.6], fill=(255, 230, 120, int(a * 0.8)))
    for i in range(10):
        ang = rng.random() * 6.28; dd = r * (0.6 + 1.1 * ph) * rng.random() + r * 0.4
        px, py = x + math.cos(ang) * dd, y + math.sin(ang) * dd; s = 3 + rng.random() * 5
        d.rectangle([px - s, py - s, px + s, py + s], fill=(80, 70, 60, int(a)))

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

# ============================================================================= HUD
def side_faction(b, side, t):
    if side == "atk": return b["atk"]
    ds = b.get("def_switch")
    if ds and t >= ds[0]: return ds[1]
    return b["dfn"]

def side_name(b, side, t):
    if side == "atk": return FACTIONS[b["atk"]]["name"]
    ds = b.get("def_switch")
    if ds and t >= ds[0]: return ds[2]
    return b["dname"] or FACTIONS[b["dfn"]]["name"]

def strength(b, side, t):
    s0, s1 = b["a"] if side == "atk" else b["d"]
    u = ease(seg(t, b["t0"] + 0.12 * (b["t1"] - b["t0"]), b["t0"] + 0.9 * (b["t1"] - b["t0"])))
    return s0 + (s1 - s0) * u

_tac_cache = {}
def tac_terrain(b, master, size):
    if b["id"] in _tac_cache: return _tac_cache[b["id"]]
    x, y = LXY(b["site"]); bw, bh = size
    cw, ch = 520, 520 * bh / bw
    crop = master.crop((int(x - cw / 2), int(y - ch / 2), int(x + cw / 2), int(y + ch / 2))).resize(size, Image.NEAREST)
    crop = Image.blend(crop, Image.new("RGB", size, (10, 14, 24)), 0.28)
    _tac_cache[b["id"]] = crop
    return crop

def draw_tactical(frame, d, b, t, box, master):
    X0, Y0, bw, bh = box
    canvas = tac_terrain(b, master, (bw, bh)).copy()
    frame_out, frame = frame, canvas
    d = ImageDraw.Draw(canvas, "RGBA"); x0, y0 = 0, 0
    u = seg(t, b["t0"], b["t1"])
    ox, oy = LXY(b["origin"]) if b["origin"] != b["site"] else (LXY(b["site"])[0] + 300, LXY(b["site"])[1] - 200)
    sx, sy = LXY(b["site"])
    vx, vy = sx - ox, sy - oy; ln = math.hypot(vx, vy) or 1; vx, vy = vx / ln, vy / ln
    cx, cy = x0 + bw / 2, y0 + bh / 2
    fa, fd = b["atk"], side_faction(b, "def", t)
    sa0, sd0 = b["a"][0], b["d"][0]
    fa_ = strength(b, "atk", t) / max(sa0, 1); fd_ = strength(b, "def", t) / max(sd0, 1)
    na = max(1 if fa_ > 0.01 else 0, int(round(14 * fa_))); nd = max(1 if fd_ > 0.01 else 0, int(round(9 * fd_)))
    adv = ease(seg(u, 0.0, 0.5))
    start = (cx - vx * bw * 0.42, cy - vy * bh * 0.42); contact = (cx - vx * 34, cy - vy * 34)
    ret = seg(u, 0.86, 1.0)
    win = b["winner"]
    px_, py_ = -vy, vx
    rng = random.Random(int(t * 12))
    def unit(x, y, fk, air):
        c = FACTIONS[fk]["c"]
        if air: draw_blimp(d, x, y, 0.8, c)
        else:
            d.rectangle([x - 10, y - 7, x + 10, y + 7], fill=c + (245,), outline=(8, 10, 16, 255), width=2)
            d.line([(x - 8, y - 5), (x + 8, y + 5)], fill=(255, 255, 255, 220), width=1); d.line([(x - 8, y + 5), (x + 8, y - 5)], fill=(255, 255, 255, 220), width=1)
    clash = 0.5 < u < 0.88
    for i in range(na):
        row, col_ = i // 5, i % 5
        bx = lerp(start[0], contact[0], adv) + px_ * (col_ - 2) * 26 - vx * row * 22
        by = lerp(start[1], contact[1], adv) + py_ * (col_ - 2) * 26 - vy * row * 22
        if clash: bx += rng.uniform(-3, 3); by += rng.uniform(-3, 3)
        if win == "def" and ret > 0: bx -= vx * ret * 120; by -= vy * ret * 120
        unit(bx, by, fa, b["air"] and i % 3 == 0)
    for i in range(nd):
        row, col_ = i // 4, i % 4
        bx = cx + vx * (16 + row * 22) + px_ * (col_ - 1.5) * 26; by = cy + vy * (16 + row * 22) + py_ * (col_ - 1.5) * 26
        if clash: bx += rng.uniform(-2, 2); by += rng.uniform(-2, 2)
        if win == "atk" and ret > 0: bx += vx * ret * 140; by += vy * ret * 140
        unit(bx, by, fd, False)
    if clash:
        for k in range(14):
            ex = contact[0] + vx * 18 + px_ * rng.uniform(-70, 70) + rng.uniform(-8, 8)
            ey = contact[1] + vy * 18 + py_ * rng.uniform(-70, 70) + rng.uniform(-8, 8)
            s = rng.randint(2, 4); d.rectangle([ex - s, ey - s, ex + s, ey + s], fill=(255, 240, 150, 255) if k % 2 else (255, 255, 255, 255))
    # attack arrow
    d.line([start, contact], fill=rgba(FACTIONS[fa]["c"], 120), width=6)
    if b.get("countdown"):
        secs = max(0, int(math.ceil(30 * (1 - seg(t, b["t0"] + 0.3, b["t1"] - 0.6)))))
        tx = ptext(f"00:{secs:02d}", 3, (255, 70, 70) if secs <= 10 else (255, 255, 255), 12)
        frame.paste(tx, (x0 + bw - tx.width - 10, y0 + 8), tx)
    lbl = ptext("TACTICAL VIEW", 2, (200, 210, 230), 9)
    frame.paste(lbl, (x0 + 8, y0 + 6), lbl)
    frame_out.paste(canvas, (X0, Y0))

def fmt(n): return f"{int(round(n)):,}"

def draw_hud(frame, d, b, t, slide, master):
    X = int(1290 + (1 - slide) * 680); PWID = 612
    if X >= W: return
    fa, fd = b["atk"], side_faction(b, "def", t)
    ca, cd = FACTIONS[fa]["c"], FACTIONS[fd]["c"]
    BG = (10, 14, 24, 242)
    # ---- 1. header
    y0 = 14; hh = 186
    d.rectangle([X, y0, X + PWID, y0 + hh], fill=BG)
    d.rectangle([X, y0, X + PWID // 2, y0 + 2], fill=ca + (255,)); d.rectangle([X + PWID // 2, y0, X + PWID, y0 + 2], fill=cd + (255,))
    d.rectangle([X, y0, X + 1, y0 + hh], fill=ca + (255,)); d.rectangle([X + PWID - 2, y0, X + PWID, y0 + hh], fill=cd + (255,))
    d.rectangle([X, y0 + hh - 2, X + PWID, y0 + hh], fill=(60, 66, 80, 255))
    ttl = ptext(b["name"], 2, (255, 255, 255), 11)
    if ttl.width <= PWID - 20: frame.paste(ttl, (X + PWID // 2 - ttl.width // 2, y0 + 8), ttl)
    else: d.text((X + PWID // 2, y0 + 22), b["name"], font=F(21), fill=(255, 255, 255, 255), anchor="mm")
    sub = f"ACT {'I' * b['act'] if b['act'] < 4 else b['act']} · ENGAGEMENT {b['n']} OF 16" + (f" · {b['front']}" if b.get("front") else "")
    d.text((X + PWID // 2, y0 + 44), sub, font=F(13, FONT_R), fill=(170, 180, 200, 255), anchor="mm")
    for side, fk, bx, al in (("atk", fa, X + 14, "l"), ("def", fd, X + PWID - 14, "r")):
        ban = BANNERS[fk]
        bxp = bx if al == "l" else bx - ban.width
        frame.paste(ban, (bxp, y0 + 62), ban)
        tx = bxp + ban.width + 10 if al == "l" else bxp - 10
        anc = "la" if al == "l" else "ra"
        nm = side_name(b, side, t)
        fnt = F(15) if len(nm) < 22 else F(12)
        d.text((tx, y0 + 62), nm, font=fnt, fill=FACTIONS[fk]["c"] if fk != "null" else (190, 130, 255), anchor=anc, stroke_width=1, stroke_fill=(0, 0, 0))
        s = strength(b, side, t); s0 = (b["a"] if side == "atk" else b["d"])[0]
        d.text((tx, y0 + 82), fmt(s), font=F(30), fill=(255, 255, 255, 255), anchor=anc)
        cas = s0 - s
        d.text((tx, y0 + 120), f"☠ Casualties {fmt(cas)}", font=F(14, FONT_B), fill=(255, 140, 140, 255), anchor=anc)
        mx = max(b["a"][0], b["d"][0])
        bwid = 200; frac = s / mx; frac0 = s0 / mx
        by_ = y0 + 148
        if al == "l":
            d.rectangle([bx, by_, bx + bwid, by_ + 12], fill=(30, 34, 46, 255))
            d.rectangle([bx, by_, bx + bwid * frac0, by_ + 12], fill=darken(FACTIONS[fk]["c"], 0.6) + (255,))
            d.rectangle([bx, by_, bx + bwid * frac, by_ + 12], fill=FACTIONS[fk]["c"] + (255,))
        else:
            d.rectangle([bx - bwid, by_, bx, by_ + 12], fill=(30, 34, 46, 255))
            d.rectangle([bx - bwid * frac0, by_, bx, by_ + 12], fill=darken(FACTIONS[fk]["c"], 0.6) + (255,))
            d.rectangle([bx - bwid * frac, by_, bx, by_ + 12], fill=FACTIONS[fk]["c"] + (255,))
    vs = ptext("VS", 3, (250, 204, 21), 11); frame.paste(vs, (X + PWID // 2 - vs.width // 2, y0 + 92), vs)
    # ---- 2. tactical box
    ty0 = y0 + hh + 8; th = 276
    box = (X + 2, ty0 + 2, PWID - 4, th - 4)
    d.rectangle([X, ty0, X + PWID, ty0 + th], fill=ca + (255,))
    draw_tactical(frame, d, b, t, box, master)
    # ---- 3. commanders + gear
    cy0 = ty0 + th + 8; chh = 196
    d.rectangle([X, cy0, X + PWID, cy0 + chh], fill=BG); d.rectangle([X, cy0, X + PWID, cy0 + 2], fill=(80, 90, 110, 255))
    d.text((X + 12, cy0 + 8), "COMMANDERS", font=F(12), fill=(150, 160, 180, 255))
    d.text((X + PWID - 12, cy0 + 8), "SIGNATURE GEAR", font=F(12), fill=(150, 160, 180, 255), anchor="ra")
    for side, cmds, fk, ox in (("atk", b["atk_cmd"], fa, X + 12), ("def", b["def_cmd"], fd, X + PWID // 2 + 8)):
        for i, nm in enumerate(cmds[:4]):
            hx = ox + i * 70; hy = cy0 + 28
            d.rectangle([hx - 3, hy - 3, hx + 51, hy + 51], fill=FACTIONS[fk]["c"] + (255,))
            frame.paste(HEADS48[nm], (hx, hy))
            label = DISPLAY.get(nm, nm)
            fnt = F(11) if len(label) < 10 else F(9)
            d.text((hx + 24, hy + 58), label, font=fnt, fill=(230, 234, 240, 255), anchor="ma")
        gears = [g for g in b["gear"] if g[0] == side]
        for j, (sd, label, icon, tf) in enumerate(gears[:3]):
            gx = ox + j * 96; gy = cy0 + 104
            on = t >= tf; fl = 1 - seg(t, tf, tf + 1.6) if on else 0
            if fl > 0:
                pad = 4 + 6 * fl
                d.rectangle([gx - pad, gy - pad, gx + 40 + pad, gy + 40 + pad], fill=rgba(lighten(FACTIONS[fk]["c"], 0.5), 120 * fl + 60))
            d.rectangle([gx - 2, gy - 2, gx + 42, gy + 42], fill=(FACTIONS[fk]["c"] + (255,)) if on else (50, 56, 70, 255))
            d.rectangle([gx, gy, gx + 40, gy + 40], fill=(18, 22, 34, 255))
            ic = ICONS40[icon] if on else ICONS40_DIM[icon]
            frame.paste(ic, (gx + 4, gy + 4), ic)
            words = label.split(" "); lines = []
            cur = ""
            for w_ in words:
                if len(cur + " " + w_) > 13 and cur: lines.append(cur); cur = w_
                else: cur = (cur + " " + w_).strip()
            lines.append(cur)
            for li, ln in enumerate(lines[:3]):
                d.text((gx + 20, gy + 46 + li * 12), ln, font=F(10), fill=(255, 255, 255, 255) if on else (110, 116, 130, 255), anchor="ma")
    d.line([(X + PWID // 2, cy0 + 26), (X + PWID // 2, cy0 + chh - 8)], fill=(60, 66, 80, 255), width=1)
    # ---- 4. PiP
    py0 = cy0 + chh + 8; ph_ = 1066 - py0
    d.rectangle([X, py0, X + PWID, py0 + ph_], fill=BG)
    d.rectangle([X, py0, X + PWID, py0 + 2], fill=ca + (255,))
    pip = pip_scene(b, t)
    pw, phh = pip.size
    sc = min((PWID - 16) / pw, (ph_ - 34) / phh)
    if sc < 0.999: pip = pip.resize((int(pw * sc), int(phh * sc)), Image.NEAREST)
    px0 = X + PWID // 2 - pip.width // 2
    frame.paste(pip.convert("RGB"), (px0, py0 + 26))
    d.rectangle([px0 - 1, py0 + 25, px0 + pip.width, py0 + 26 + pip.height], outline=(80, 90, 110, 255))
    d.text((X + 12, py0 + 7), "▶ BATTLE SCENE", font=F(12), fill=(150, 160, 180, 255))
    rec = int(t * 2) % 2 == 0
    d.ellipse([X + PWID - 60, py0 + 9, X + PWID - 50, py0 + 19], fill=(230, 40, 40, 255) if rec else (90, 20, 20, 255))
    d.text((X + PWID - 44, py0 + 7), "LIVE", font=F(12), fill=(230, 230, 230, 255))
    # ---- stamp
    su = seg(t, b["t1"] - 0.24 * (b["t1"] - b["t0"]), b["t1"] - 0.24 * (b["t1"] - b["t0"]) + 0.35)
    if su > 0:
        st = STAMPS[b["id"]]
        sc = 1.6 - 0.6 * eout(su)
        img = st if abs(sc - 1) < 0.01 else st.resize((int(st.width * sc), int(st.height * sc)), Image.BILINEAR)
        frame.paste(img, (X + PWID // 2 - img.width // 2, ty0 + th // 2 - img.height // 2), img)

def make_stamp(text, fk):
    c = FACTIONS[fk]["c"] if fk != "null" else (190, 110, 255)
    f = F(34)
    bb = f.getbbox(text); w = bb[2] - bb[0] + 44; h = bb[3] - bb[1] + 30
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w - 1, h - 1], fill=(10, 12, 18, 200), outline=c + (255,), width=5)
    d.rectangle([7, 7, w - 8, h - 8], outline=c + (200,), width=2)
    d.text((22 - bb[0], 15 - bb[1]), text, font=f, fill=lighten(c, 0.2) + (255,))
    im = im.rotate(-6, expand=True, resample=Image.BICUBIC)
    if im.width > 580:
        s = 580 / im.width; im = im.resize((int(im.width * s), int(im.height * s)), Image.BILINEAR)
    return im

# ============================================================================= FRAME
def wrap(text, font, maxw, d):
    words = text.split(); lines = []; cur = ""
    for w_ in words:
        tst = (cur + " " + w_).strip()
        if d.textlength(tst, font=font) > maxw and cur: lines.append(cur); cur = w_
        else: cur = tst
    if cur: lines.append(cur)
    return lines

def draw_caption(d, frame, text, fk, a, hud_on):
    if a <= 0: return
    f = F(24, FONT_B)
    maxw = 1180 if hud_on else 1500
    lines = wrap(text, f, maxw - 60, d)
    hh = 28 + 34 * len(lines)
    x0 = 40; y0 = H - 40 - hh
    if hud_on: x0 = 30
    w = max(d.textlength(l, font=f) for l in lines) + 60
    yoff = (1 - eout(a)) * 30
    d.rectangle([x0, y0 + yoff, x0 + w, y0 + hh + yoff], fill=(8, 10, 18, int(215 * a)))
    d.rectangle([x0, y0 + yoff, x0 + 8, y0 + hh + yoff], fill=rgba(FACTIONS[fk]["c"], 255 * a))
    for i, l in enumerate(lines):
        d.text((x0 + 30, y0 + 14 + i * 34 + yoff), l, font=f, fill=(255, 255, 255, int(255 * a)))

def project(cam, vp):
    cx, cy, w, h = cam; vx, vy, vw, vh = vp
    x0, y0 = cx - w / 2, cy - h / 2; s = vw / w
    return lambda p: (vx + (p[0] - x0) * s, vy + (p[1] - y0) * s), s

def inset_proj(which, t):
    x, y, w, h, vis = inset_rect(which, t)
    return (lambda p: (x + p[0] * w, y + 26 + p[1] * (h - 26))), (x, y, w, h, vis)

def resolve(pt, space):
    if isinstance(pt, str):
        if space == "nether": return NETHER_PTS[pt]
        if space == "end": return END_PTS[pt]
        return LXY(pt)
    return pt

def render_frame(fi):
    t = fi / FPS
    frame = Image.new("RGB", (W, H), (8, 6, 14))
    vp = viewport(t)
    if vp[2] < W:   # finale backdrop: void starfield
        frame.paste(STARFIELD, (0, 0))
    cam = camera(t)
    cx, cy, cw, ch = cam
    x0, y0 = cx - cw / 2, cy - ch / 2
    base = MASTER.resize((vp[2], vp[3]), Image.NEAREST if vp[2] / cw > 1.05 else Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))
    terr = TERR.image(t).resize((vp[2], vp[3]), Image.NEAREST, box=(x0 / BS, y0 / BS, (x0 + cw) / BS, (y0 + ch) / BS))
    base.paste(terr, (0, 0), terr)
    frame.paste(base, (vp[0], vp[1]))
    d = ImageDraw.Draw(frame, "RGBA")
    P, s = project(cam, vp)
    if vp[2] < W:
        d.rectangle([vp[0] - 3, vp[1] - 3, vp[0] + vp[2] + 2, vp[1] + vp[3] + 2], outline=(200, 200, 210, 255), width=3)
        d.rectangle([vp[0], vp[1] - 30, vp[0] + 220, vp[1] - 4], fill=(10, 14, 24, 230))
        d.text((vp[0] + 10, vp[1] - 27), "THE OVERWORLD", font=F(18), fill=(255, 255, 255, 255))
    active = [b for b in BATTLE_EVENTS if b["cam_t0"] - 0.3 <= t <= b["t1"] + 1.2]
    # ---- map labels
    lsc = 2 if s < 0.9 else 3
    for k, L in MAP_LOCATIONS.items():
        sx, sy = P(L["xy"])
        if not (vp[0] - 50 < sx < vp[0] + vp[2] + 50 and vp[1] - 20 < sy < vp[1] + vp[3] + 20): continue
        own = TERR.owner_of(k, t); oc = FACTIONS[own]["c"]
        # pixel pin (reference style)
        d.rectangle([sx - 7, sy - 7, sx + 7, sy + 7], fill=(12, 12, 16, 255))
        d.rectangle([sx - 5, sy - 5, sx + 5, sy + 5], fill=oc + (255,))
        d.rectangle([sx - 2, sy - 2, sx + 2, sy + 2], fill=lighten(oc, 0.6) + (255,))
        lab = ptext(L["name"], 2, (255, 255, 255), 11 if s < 0.9 else 13, (10, 10, 16))
        frame.paste(lab, (int(sx - lab.width / 2), int(sy + 10)), lab)
    # ---- arrows (overworld space)
    insetP = {}
    for wh in ("nether", "end"):
        insetP[wh] = inset_proj(wh, t)
    def arrows_pass(space):
        for b in BATTLE_EVENTS:
            for a in b["arrows"]:
                if a.get("space", "map") != space: continue
                t0, t1 = a["t0"], a["t1"]; t2 = t1 + 2.2
                if not (t0 <= t <= t2): continue
                prog = eout(seg(t, t0, t1)); alpha = 255 * (1 - seg(t, t2 - 0.8, t2))
                if space == "map":
                    pts = [P(resolve(p, "map")) for p in a["pts"]]; wdt = max(7, a.get("w", 20) * s * 1.25)
                else:
                    pr, rect = insetP[space]
                    if not rect[4]: continue
                    pts = [pr(resolve(p, space)) for p in a["pts"]]; wdt = max(5, a.get("w", 12) * rect[2] / 440)
                kind = a.get("kind", "army"); fk = a["f"]
                col = FACTIONS[fk]["c"]
                if kind == "retreat": col = mix(col, (230, 230, 230), 0.35)
                if kind == "ice": col = (160, 210, 250)
                res = draw_arrow(d, pts, prog, wdt, col, alpha)
                if res and prog < 1 and space == "map":
                    (hx, hy), (dx, dy) = res
                    if kind == "blimp":
                        for k in range(3): draw_blimp(d, hx - dx * (20 + k * 34) + dy * (k - 1) * 18, hy - dy * (20 + k * 34) - dx * (k - 1) * 18, max(0.8, 1.6 * s * 1.3), FACTIONS[fk]["c"])
                    elif kind == "ghast":
                        for k in range(3): draw_ghast(d, hx - dx * (18 + k * 26) + dy * (k - 1) * 14, hy - dy * (18 + k * 26), max(0.9, 1.4 * s * 1.3))
                    elif kind == "ship":
                        d.polygon([(hx - 14, hy), (hx + 14, hy), (hx + 10, hy + 8), (hx - 10, hy + 8)], fill=(70, 30, 26, 255))
                    elif kind in ("army",):
                        draw_counter(d, hx - dx * 30, hy - dy * 30, fk, None, max(0.8, s * 1.4))
    arrows_pass("map")
    # ---- battle site markers (defenders + clash sparks)
    for b in BATTLE_EVENTS:
        if not (b["t0"] <= t <= b["t1"]): continue
        sx, sy = P(LXY(b["site"])); u = seg(t, b["t0"], b["t1"])
        fd = side_faction(b, "def", t)
        if b["winner"] == "atk" and u > 0.8: pass
        else: draw_counter(d, sx + 22, sy + 66, fd, fmt(strength(b, "def", t)), max(0.9, s * 1.4))
        if 0.35 < u < 0.9:
            rng = random.Random(int(t * 15))
            for k in range(10):
                ex, ey = sx + rng.uniform(-40, 40) * s * 1.6, sy + rng.uniform(-30, 30) * s * 1.6
                r = rng.randint(2, 5); d.rectangle([ex - r, ey - r, ex + r, ey + r], fill=(255, 240, 160, 230) if k % 2 else (255, 255, 255, 230))
        pr = 26 + 10 * math.sin(t * 6)
        d.ellipse([sx - pr, sy - pr, sx + pr, sy + pr], outline=rgba(FACTIONS[b["atk"]]["c"], 200), width=3)
    # ---- commander skin heads on the map at the active battle (reference style)
    for b in BATTLE_EVENTS:
        if not (b["t0"] <= t <= b["t1"]): continue
        a_ = win(t, b["t0"], b["t1"], 0.5, 0.4)
        sx, sy = P(LXY(b["site"]))
        hs = 30
        for side, cmds, off in (("atk", b["atk_cmd"], -1), ("def", b["def_cmd"], 1)):
            fk = side_faction(b, side, t); c = FACTIONS[fk]["c"]
            for i, nm in enumerate(cmds[:3]):
                hx = sx + off * (46 + i * (hs + 8)) - hs / 2; hy = sy - 70 - (i % 2) * 6
                d.rectangle([hx - 3, hy - 3, hx + hs + 3, hy + hs + 3], fill=rgba(c, 255 * a_))
                hd = HEADS30[nm]
                if a_ > 0.98: frame.paste(hd, (int(hx), int(hy)))
                else: frame.paste(hd, (int(hx), int(hy)), Image.new("L", hd.size, int(255 * a_)))
        if b.get("countdown"):
            secs = max(0, int(math.ceil(30 * (1 - seg(t, b["t0"] + 0.3, b["t1"] - 0.6)))))
            tl = ptext(f"TIME TO FALL  0:{secs:02d}", 3, (255, 90, 90) if secs <= 10 else (255, 255, 255), 9)
            d.rectangle([sx - tl.width / 2 - 10, sy - 140, sx + tl.width / 2 + 10, sy - 140 + tl.height + 10], fill=(10, 12, 20, 220))
            frame.paste(tl, (int(sx - tl.width / 2), int(sy - 135)), tl)
    # ---- map FX
    flash = 0.0
    for b in BATTLE_EVENTS:
        for fx in b["fx"]:
            k = fx["kind"]; at = fx["at"]; sx, sy = P(LXY(at)); tf = fx["t"]
            if k == "boom":
                for i in range(fx.get("n", 4)):
                    ph = seg(t, tf + i * 0.12, tf + i * 0.12 + 0.9)
                    if 0 < ph < 1:
                        rr = random.Random(i); draw_boom(d, sx + rr.uniform(-60, 60) * s * 1.5, sy + rr.uniform(-40, 40) * s * 1.5, 34 * s * 1.6, ph, i)
            elif k == "volley" and tf <= t <= tf + fx["dur"]:
                rr = random.Random(int(t * 20))
                for i in range(30):
                    ph = (t * 2.2 + i * 0.033) % 1
                    ax, ay = sx + (-20 + ph * 220) * s * 1.4, sy - ph * 200 * s * 1.4 + rr.uniform(-15, 15)
                    d.line([(ax, ay), (ax + 10, ay - 8)], fill=(255, 245, 210, 230), width=2)
            elif k == "beam":
                ph = seg(t, tf - 0.4, tf + 1.6)
                if 0 < ph < 1:
                    bw = (6 + 40 * math.sin(ph * math.pi)) * max(0.6, s)
                    d.rectangle([sx - bw, vp[1], sx + bw, sy], fill=(255, 40, 40, int(200 * math.sin(ph * math.pi))))
                    d.rectangle([sx - bw * 0.35, vp[1], sx + bw * 0.35, sy], fill=(255, 240, 240, int(255 * math.sin(ph * math.pi))))
                    if t > tf: flash = max(flash, 1 - seg(t, tf, tf + 0.35))
                sh = seg(t, tf, tf + 2.0)
                if 0 < sh < 1:
                    for j in range(3):
                        rr_ = (60 + 520 * eout(clamp(sh - j * 0.08))) * s * 1.3
                        d.ellipse([sx - rr_, sy - rr_ * 0.7, sx + rr_, sy + rr_ * 0.7], outline=(255, 220, 200, int(220 * (1 - sh))), width=max(2, int(8 * (1 - sh))))
                    draw_boom(d, sx, sy, 90 * s * 1.4, sh, 11)
            elif k == "portal" and tf <= t <= tf + fx["dur"]:
                a_ = win(t, tf, tf + fx["dur"], 0.4, 0.6)
                st = fx["style"]; c = {"nether": (147, 51, 234), "end": (20, 200, 180), "gold": (250, 204, 21)}[st]
                for j in range(3):
                    rr_ = (24 + j * 14 + 6 * math.sin(t * 5 + j)) * max(0.8, s * 1.6)
                    d.ellipse([sx - rr_, sy - rr_ * 0.75, sx + rr_, sy + rr_ * 0.75], outline=rgba(c, 255 * a_ * (1 - j * 0.25)), width=4)
                d.ellipse([sx - 14, sy - 10, sx + 14, sy + 10], fill=rgba(c, 160 * a_))
                if fx.get("link"):
                    wh, pt = fx["link"]; pr, rect = insetP[wh]
                    if rect[4]:
                        qx, qy = pr(NETHER_PTS[pt] if wh == "nether" else END_PTS[pt])
                        n_ = 22
                        for i in range(n_):
                            if (i + int(t * 8)) % 2: continue
                            u0, u1 = i / n_, (i + 0.6) / n_
                            d.line([(lerp(qx, sx, u0), lerp(qy, sy, u0)), (lerp(qx, sx, u1), lerp(qy, sy, u1))], fill=rgba(c, 220 * a_), width=3)
            elif k == "horns":
                ph = seg(t, tf, tf + 3.0)
                if 0 < ph < 1:
                    for j in range(3):
                        rr_ = (40 + 600 * eout(clamp(ph - j * 0.1))) * s * 1.3
                        d.ellipse([sx - rr_, sy - rr_ * 0.75, sx + rr_, sy + rr_ * 0.75], outline=(250, 204, 21, int(230 * (1 - ph))), width=6)
            elif k == "wardens":
                for i in range(9):
                    rr = random.Random(i + 40); ox, oy = rr.uniform(-160, 120), rr.uniform(-110, 110)
                    ph = seg(t, tf + i * 0.18, tf + i * 0.18 + 0.7)
                    if ph <= 0: continue
                    wx, wy = sx + ox * s * 1.4, sy + oy * s * 1.4
                    yy_ = lerp(vp[1] - 40, wy, ph * ph)
                    sz = 9 * max(1, s * 1.6)
                    if ph < 1:
                        d.ellipse([wx - sz, wy - sz * 0.4, wx + sz, wy + sz * 0.4], fill=(0, 0, 0, int(120 * ph)))
                    d.rectangle([wx - sz, yy_ - sz * 2.2, wx + sz, yy_], fill=(16, 40, 56, 255), outline=(40, 220, 230, 255))
                    if ph >= 1:
                        ring = ((t - tf - i * 0.18 - 0.7) * 1.4) % 1
                        rr_ = sz * (1.5 + 5 * ring); d.ellipse([wx - rr_, wy - rr_ * 0.6, wx + rr_, wy + rr_ * 0.6], outline=(80, 255, 255, int(220 * (1 - ring))), width=3)
    # finale golden portal + counter-invasion
    if t >= FINALE_T0 + 1.0:
        a_ = seg(t, FINALE_T0 + 1.0, FINALE_T0 + 2.0)
        sx, sy = P(LXY("newtopia"))
        for j in range(3):
            rr_ = (16 + j * 10 + 4 * math.sin(t * 5 + j)) * 1.4
            d.ellipse([sx - rr_, sy - rr_ * 0.75, sx + rr_, sy + rr_ * 0.75], outline=rgba((250, 204, 21), 255 * a_ * (1 - j * 0.25)), width=4)
    # ---- insets
    for wh, base_im, title, col, ts in (("nether", NETHER_IM, "THE NETHER", FACTIONS["nether"]["c"], 45.3), ("end", END_IM, "THE END", FACTIONS["null"]["c"], 90.3)):
        pr, (ix, iy, iw, ih, vis) = insetP[wh]
        if not vis or ix + iw < 0: continue
        im = base_im.resize((iw, ih - 26), Image.NEAREST)
        frame.paste(im, (ix, iy + 26))
        d.rectangle([ix, iy, ix + iw, iy + 26], fill=(10, 14, 24, 240))
        d.text((ix + 10, iy + 4), title, font=F(16), fill=col + (255,) if wh == "nether" else (200, 140, 255, 255))
        d.text((ix + iw - 10, iy + 6), "DIMENSION MAP", font=F(11, FONT_R), fill=(150, 160, 180, 255), anchor="ra")
        glow = 0.5 + 0.5 * math.sin(t * 3)
        d.rectangle([ix - 2, iy - 2, ix + iw + 1, iy + ih + 1], outline=rgba(col if wh == "nether" else (180, 110, 255), 180 + 70 * glow), width=3)
        pts = NETHER_PTS if wh == "nether" else END_PTS
        labels = {"castle": "ClownPierce's Nether Castle", "wastelands": "Wastelands mining cities"} if wh == "nether" else {"empire": "NULL's End Empire", "pillars": "Obsidian pillars"}
        fsz = F(12 if iw < 480 else 14)
        for kk, lb in labels.items():
            qx, qy = pr(pts[kk]); d.rectangle([qx - 5, qy - 5, qx + 5, qy + 5], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255))
            d.text((qx + 9, qy - 8), lb, font=fsz, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255))
        if wh == "nether" and t >= FINALE_T0 + 1.6:
            qx, qy = pr(NETHER_PTS["p_gold"]); a_ = seg(t, FINALE_T0 + 1.6, FINALE_T0 + 2.4)
            d.ellipse([qx - 16, qy - 12, qx + 16, qy + 12], outline=rgba((250, 204, 21), 255 * a_), width=4)
    arrows_pass("nether"); arrows_pass("end")
    # ---- multi-front overview (1:55 - 2:06): all three fronts on one strategic minimap
    mf = win(t, 114.9, 126.0, 0.6, 0.5)
    if mf > 0:
        mw_, mh_ = 470, 264; mx0, my0 = int(20 - (1 - eout(mf)) * 500), 106
        mini = MINIMAP.copy()
        tr_ = TERR.image(t).resize((mw_, mh_), Image.NEAREST); mini.paste(tr_, (0, 0), tr_)
        md = ImageDraw.Draw(mini, "RGBA")
        sc_ = mw_ / MW
        fronts = [("caves", 115.0, 119.0), ("guardian", 119.0, 122.6), ("mist", 122.6, 126.0)]
        for i, (k, f0, f1) in enumerate(fronts):
            qx, qy = LXY(k); qx *= sc_; qy *= sc_
            act_ = f0 <= t < f1
            ox_, oy_ = LXY("spawn_castle"); ox_ *= sc_; oy_ *= sc_
            draw_arrow(md, [(ox_ + 10, oy_), ((ox_ + qx) / 2, (oy_ + qy) / 2 - 20), (qx, qy)], 1.0, 9 if act_ else 6, FACTIONS["nether"]["c"], 255 if act_ else 120)
            rr_ = 13 + (4 * math.sin(t * 8) if act_ else 0)
            md.ellipse([qx - rr_, qy - rr_, qx + rr_, qy + rr_], outline=(255, 255, 255, 255) if act_ else (200, 200, 200, 140), width=3)
            lab = ptext(str(i + 1), 2, (255, 255, 255) if act_ else (160, 160, 160), 10)
            mini.paste(lab, (int(qx - lab.width / 2), int(qy - lab.height / 2)), lab)
        d.rectangle([mx0 - 3, my0 - 30, mx0 + mw_ + 2, my0 + mh_ + 2], fill=(10, 14, 24, int(240 * mf)))
        d.text((mx0 + 8, my0 - 26), "WAR FRONTS · OVERWORLD", font=F(16), fill=(250, 204, 21, int(255 * mf)))
        frame.paste(mini, (mx0, my0)) if mf > 0.98 else frame.paste(mini, (mx0, my0), Image.new("L", mini.size, int(255 * mf)))
        d.rectangle([mx0 - 3, my0 - 3, mx0 + mw_ + 2, my0 + mh_ + 2], outline=(250, 204, 21, int(255 * mf)), width=2)
    # finale: golden cross-dimensional arrow Overworld -> Nether castle
    if t >= FINALE_T0 + 1.8:
        pr, rect = insetP["nether"]
        a0 = P(LXY("newtopia")); a1 = pr(NETHER_PTS["p_gold"]); a2 = pr(NETHER_PTS["castle"])
        prog = eout(seg(t, FINALE_T0 + 1.8, FINALE_T0 + 4.2))
        draw_arrow(d, [a0, ((a0[0] + a1[0]) / 2, a1[1] + 120), a1, a2], prog, 22, FACTIONS["ally"]["c"], 255 * (1 - seg(t, ENDCARD_T0 + 0.5, ENDCARD_T0 + 1.2)))
    # ---- HUD
    hud_b = None
    for b in BATTLE_EVENTS:
        if b["t0"] - 0.05 <= t <= b["t1"] + 0.55: hud_b = b if hud_b is None or b["t0"] > hud_b["t0"] else hud_b
    hud_on = False
    if hud_b is not None and t < FINALE_T0 + 0.6:
        b = hud_b
        prev_adjacent = any(abs(o["t1"] - b["t0"]) < 0.05 for o in BATTLE_EVENTS if o is not b)
        next_adjacent = any(abs(o["t0"] - b["t1"]) < 0.05 for o in BATTLE_EVENTS if o is not b)
        sin_ = 1.0 if prev_adjacent else eout(seg(t, b["t0"] - 0.05, b["t0"] + 0.55))
        sout = 1.0 if next_adjacent else 1 - ease(seg(t, b["t1"], b["t1"] + 0.55))
        tt_ = min(t, b["t1"])
        draw_hud(frame, d, b, tt_, min(sin_, sout), MASTER)
        hud_on = True
    # ---- captions
    capb = None
    for b in BATTLE_EVENTS:
        if b["t0"] + 0.2 <= t <= b["t1"] - 0.1: capb = b
    if capb:
        txt = capb["cap"]; tA, tB = capb["t0"] + 0.2, capb["t1"] - 0.1
        if capb.get("cap2") and t >= capb["cap2"][0]: txt = capb["cap2"][1]; tA = capb["cap2"][0]
        elif capb.get("cap2"): tB = capb["cap2"][0]
        draw_caption(d, frame, txt, side_faction(capb, "def", t) if capb["winner"] == "def" else capb["atk"], win(t, tA, tB, 0.35, 0.3), True)
    for (a0_, a1_, txt, fk) in CAPTIONS:
        if a0_ <= t <= a1_: draw_caption(d, frame, txt, fk, win(t, a0_, a1_, 0.4, 0.4), False)
    # ---- act chip
    for (a0_, a1_, lbl) in ACT_RANGES:
        if a0_ <= t < a1_ and t < ENDCARD_T0:
            d.rectangle([18, 18, 18 + d.textlength(lbl, font=F(16)) + 26, 50], fill=(10, 14, 24, 220))
            d.rectangle([18, 18, 22, 50], fill=(250, 204, 21, 255))
            d.text((32, 24), lbl, font=F(16), fill=(255, 255, 255, 255))
            prog = (t - a0_) / (a1_ - a0_)
            d.rectangle([18, 52, 18 + 260 * prog, 55], fill=(250, 204, 21, 200))
    # ---- title cards
    for T in TITLES:
        a_ = win(t, T["t0"], T["t1"], 0.6, 0.7)
        if a_ <= 0: continue
        big = TITLE_IMG[T["title"]]; kick = TITLE_KICK[T["kicker"]]
        cxx = (W // 2) if not hud_on else (1290 // 2 + 120)
        yy_ = 120 + (1 - eout(a_)) * -30
        pad = 36
        bw_ = max(big.width, kick.width) + pad * 2
        d.rectangle([cxx - bw_ // 2, yy_ - 20, cxx + bw_ // 2, yy_ + kick.height + big.height + 40], fill=(8, 10, 18, int(200 * a_)))
        d.rectangle([cxx - bw_ // 2, yy_ - 20, cxx + bw_ // 2, yy_ - 16], fill=(250, 204, 21, int(255 * a_)))
        k2 = kick.copy(); k2.putalpha(k2.getchannel("A").point(lambda v: int(v * a_)))
        b2 = big.copy(); b2.putalpha(b2.getchannel("A").point(lambda v: int(v * a_)))
        frame.paste(k2, (cxx - k2.width // 2, int(yy_)), k2)
        frame.paste(b2, (cxx - b2.width // 2, int(yy_ + kick.height + 10)), b2)
        if T.get("big") and t < 6:
            # faction legend
            ly = int(yy_ + kick.height + big.height + 46)
            items = [(fk, FACTIONS[fk]["name"]) for fk in ("spawn", "cinder", "law")]
            widths = [36 + d.textlength(n_, font=F(18)) for _, n_ in items]
            tot = sum(widths) + 40 * (len(items) - 1); lx = cxx - tot / 2
            d.rectangle([lx - 16, ly - 10, lx + tot + 16, ly + 36], fill=(8, 10, 18, int(200 * a_)))
            for (fk, n_), wd in zip(items, widths):
                d.rectangle([lx, ly, lx + 26, ly + 26], fill=FACTIONS[fk]["c"] + (int(255 * a_),), outline=(0, 0, 0, 255))
                d.text((lx + 36, ly + 2), n_, font=F(18), fill=(255, 255, 255, int(255 * a_)))
                lx += wd + 40
    # ---- end card
    if t >= ENDCARD_T0:
        a_ = seg(t, ENDCARD_T0, ENDCARD_T0 + 0.8)
        draw_endcard(frame, d, t, a_)
    # ---- flash / vignette / fade
    frame.paste((0, 0, 0), (0, 0), VIGNETTE)
    if vp[2] == W and t < ENDCARD_T0:
        bxr = 1270 if hud_on else W - 24
        for (qx, qy, sx_, sy_) in ((24, 70, 1, 1), (bxr, 70, -1, 1), (24, H - 24, 1, -1), (bxr, H - 24, -1, -1)):
            d.rectangle([min(qx, qx + sx_ * 46), min(qy, qy + sy_ * 4), max(qx, qx + sx_ * 46), max(qy, qy + sy_ * 4)], fill=(120, 170, 220, 150))
            d.rectangle([min(qx, qx + sx_ * 4), min(qy, qy + sy_ * 46), max(qx, qx + sx_ * 4), max(qy, qy + sy_ * 46)], fill=(120, 170, 220, 150))
    if flash > 0: frame.paste((255, 235, 230), (0, 0, 1280, H), Image.new("L", (1280, H), int(150 * flash)))
    fade = max(1 - seg(t, 0, 0.6), seg(t, DUR - 1.0, DUR - 0.1))
    if fade > 0: frame.paste((0, 0, 0), (0, 0), Image.new("L", (W, H), int(255 * fade)))
    return frame

ENDSTATS = None
def draw_endcard(frame, d, t, a_):
    x0, y0, w, h = 330, 150, 1260, 760
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=(8, 10, 18, int(235 * a_)), outline=(250, 204, 21, int(255 * a_)), width=3)
    tt = TITLE_IMG["THE UNSTABLE SMP WARS"]; t2 = tt.copy(); t2.putalpha(t2.getchannel("A").point(lambda v: int(v * a_)))
    frame.paste(t2, (x0 + w // 2 - tt.width // 2, y0 + 34), t2)
    d.text((x0 + w // 2, y0 + 140), "CAMPAIGN SUMMARY", font=F(20), fill=(170, 180, 200, int(255 * a_)), anchor="mm")
    stats = [("3", "ACTS"), ("16", "MAJOR ENGAGEMENTS"), ("3", "DIMENSIONS"), (ENDSTATS["flips"], "CITIES CHANGED HANDS"), (ENDSTATS["cas"], "TOTAL CASUALTIES")]
    for i, (v, l) in enumerate(stats):
        cx = x0 + 130 + i * 250
        d.text((cx, y0 + 210), v, font=F(46), fill=(255, 255, 255, int(255 * a_)), anchor="mm")
        d.text((cx, y0 + 252), l, font=F(13), fill=(170, 180, 200, int(255 * a_)), anchor="mm")
    d.text((x0 + 60, y0 + 310), "DIMENSIONAL CONTROL", font=F(20), fill=(250, 204, 21, int(255 * a_)))
    bars = [("OVERWORLD", ENDSTATS["ow"]), ("THE NETHER", {"nether": 0.93, "ally": 0.07}), ("THE END", {"null": 1.0})]
    for i, (nm, sh) in enumerate(bars):
        by = y0 + 360 + i * 92
        d.text((x0 + 60, by), nm, font=F(16), fill=(230, 230, 240, int(255 * a_)))
        bx = x0 + 260; bw = w - 320; cur = bx
        grow = eout(seg(t, ENDCARD_T0 + 0.5 + i * 0.3, ENDCARD_T0 + 1.6 + i * 0.3))
        for fk, v in sorted(sh.items(), key=lambda kv: -kv[1]):
            if v <= 0: continue
            ww = bw * v * grow
            d.rectangle([cur, by - 4, cur + ww, by + 26], fill=FACTIONS[fk]["c"] + (int(255 * a_),))
            if ww > 70: d.text((cur + 8, by + 2), f"{FACTIONS[fk]['short']} {v * 100:.0f}%", font=F(13), fill=(255, 255, 255, int(255 * a_)), stroke_width=2, stroke_fill=(0, 0, 0, int(200 * a_)))
            cur += ww
        d.rectangle([bx, by - 4, bx + bw, by + 26], outline=(90, 100, 120, int(255 * a_)), width=1)
    d.text((x0 + w // 2, y0 + h - 70), "The war goes on. Saparata's golden portal opens straight into the Nether.", font=F(18, FONT_R), fill=(220, 220, 230, int(255 * a_)), anchor="mm")
    d.text((x0 + w // 2, y0 + h - 36), "Map: Unstable Universe wiki (Spawn Kingdom & Far Lands maps) · Skins: NameMC / mc-heads.net", font=F(13, FONT_R), fill=(130, 140, 160, int(255 * a_)), anchor="mm")

# ============================================================================= INIT
MINIMAP = HEADS30 = MASTER = TERR = NETHER_IM = END_IM = FIGS = HEADS = HEADS48 = BANNERS = ICONS40 = ICONS40_DIM = STAMPS = None
TITLE_IMG = TITLE_KICK = VIGNETTE = STARFIELD = None

def init():
    global MINIMAP, HEADS30, MASTER, TERR, NETHER_IM, END_IM, FIGS, HEADS, HEADS48, BANNERS, ICONS40, ICONS40_DIM, STAMPS
    global TITLE_IMG, TITLE_KICK, VIGNETTE, STARFIELD, CAM_KEYS, ENDSTATS
    print("Pre-rendering world, insets and sprites ...")
    MASTER, world = build_world()
    draw_structures(MASTER)
    TERR = Territory(world)
    NETHER_IM, END_IM = build_insets()
    FIGS, HEADS = load_skins()
    HEADS48 = {k: v.convert("RGB").resize((48, 48), Image.NEAREST) for k, v in HEADS.items()}
    HEADS30 = {k: v.convert("RGB").resize((30, 30), Image.NEAREST) for k, v in HEADS.items()}
    BANNERS = {k: make_banner(k) for k in FACTIONS}
    kinds = {g[2] for b in BATTLE_EVENTS for g in b["gear"]}
    ICONS40 = {k: make_icon(k).resize((32, 32), Image.NEAREST) for k in kinds}
    ICONS40_DIM = {}
    for k, im in ICONS40.items():
        g = im.convert("LA").convert("RGBA"); a = im.getchannel("A").point(lambda v: v // 2); g.putalpha(a); ICONS40_DIM[k] = g
    STAMPS = {b["id"]: make_stamp(b["stamp"], b["atk"] if b["winner"] == "atk" else ("ally" if b.get("def_switch") else b["dfn"])) for b in BATTLE_EVENTS}
    TITLE_IMG = {T["title"]: ptext(T["title"], 4 if len(T["title"]) < 20 else 3, (255, 255, 255), 14) for T in TITLES}
    TITLE_IMG["THE UNSTABLE SMP WARS"] = ptext("THE UNSTABLE SMP WARS", 4, (250, 204, 21), 14)
    TITLE_KICK = {T["kicker"]: ptext(T["kicker"] + ("  ·  " + T["act"] if T["act"] else ""), 2, (250, 204, 21), 12) for T in TITLES}
    yy, xx = np.mgrid[0:H, 0:W]
    v = np.clip((np.hypot((xx - W / 2) / (W * 0.62), (yy - H / 2) / (H * 0.62)) - 0.55) * 1.6, 0, 1) * 150
    VIGNETTE = Image.fromarray(v.astype(np.uint8), "L")
    sf = np.zeros((H, W, 3), np.uint8); sf[:] = (8, 6, 14)
    rng = np.random.default_rng(1); ys, xs = rng.integers(0, H, 900), rng.integers(0, W, 900); sf[ys, xs] = (200, 200, 230)
    STARFIELD = Image.fromarray(sf)
    CAM_KEYS = build_camera_keys()
    MINIMAP = MASTER.resize((470, 264), Image.BILINEAR)
    flips = len({(loc) for b in BATTLE_EVENTS for (loc, fk, tt) in b["flips"]} | {"advciv"})
    cas = sum((b["a"][0] - b["a"][1]) + (b["d"][0] - b["d"][1]) for b in BATTLE_EVENTS)
    sh = TERR.shares(DUR)
    ENDSTATS = dict(flips=str(flips), cas=f"{cas:,}", ow={k: float(sh[i]) for i, k in enumerate(FKEYS) if sh[i] > 0.005})
    print("  init done")

# ============================================================================= MAIN
def encode_range(args):
    wid, f0, f1, path = args
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-threads", "1", path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    t0 = time.time()
    for fi in range(f0, f1):
        p.stdin.write(render_frame(fi).tobytes())
        if (fi - f0) % 150 == 0:
            el = time.time() - t0; done = fi - f0 + 1
            print(f"  [w{wid}] frame {fi}/{f1}  {el / done:.3f}s/f  eta {el / done * (f1 - fi) / 60:.1f} min", flush=True)
    p.stdin.close(); p.wait()
    return path

def main():
    args = sys.argv[1:]
    init()
    if "--still" in args:
        os.makedirs(os.path.join(HERE, "stills"), exist_ok=True)
        ts = [float(args[i + 1]) for i, a in enumerate(args) if a == "--still"]
        for t in ts:
            t0 = time.time(); im = render_frame(int(round(t * FPS)))
            p = os.path.join(HERE, "stills", f"still_{t:06.2f}.png"); im.save(p); print(p, f"{time.time() - t0:.2f}s")
        return
    workers = int(os.environ.get("WORKERS", "2"))
    bounds = [int(NFRAMES * i / workers) for i in range(workers + 1)]
    parts = [(i, bounds[i], bounds[i + 1], os.path.join(HERE, f"_part{i}.mp4")) for i in range(workers)]
    t0 = time.time()
    import multiprocessing as mp
    with mp.get_context("fork").Pool(workers) as pool:
        done = pool.map(encode_range, parts)
    lst = os.path.join(HERE, "_parts.txt")
    with open(lst, "w") as f:
        for p in done: f.write(f"file '{p}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", OUT], check=True)
    for p in done: os.remove(p)
    os.remove(lst)
    print(f"Rendered {OUT} in {(time.time() - t0) / 60:.1f} min")
    pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                         "stream=width,height,r_frame_rate,nb_read_packets,codec_name,pix_fmt:format=duration,size", "-of", "json", OUT],
                        capture_output=True, text=True)
    print(pr.stdout)

if __name__ == "__main__":
    main()
