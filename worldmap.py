"""worldmap.py - v5 researched geography of the Unstable SMP (see gemini_geo.md for sources).

Coordinate frames
  blocks : Minecraft X (east +) / Z (south +), Spawn at (0, 0)
  cells  : the wiki Spawn Kingdom map item (286 x 240), Spawn at cell (124, 125)

Inside the kingdom (+-11,000 blocks) the projection is linear (80 blocks per cell). Beyond it, distances
are drawn on a LOG scale so that places 15,000 and 12,550,000 blocks away fit on one map; directions are kept.
"""
import math

SPAWN_CELL = (124.0, 125.0)
BPC = 80.0                 # blocks per map cell inside the kingdom
D0 = 11000.0               # where the log scale starts
K = 150.0                  # cells per e-fold of distance

def r_of(d):
    if d <= D0: return d / BPC
    return D0 / BPC + K * math.log(d / D0)

def d_of(r):
    if r <= D0 / BPC: return r * BPC
    return D0 * math.exp((r - D0 / BPC) / K)

def proj(x, z):
    d = math.hypot(x, z)
    if d < 1e-6: return SPAWN_CELL
    r = r_of(d)
    return (SPAWN_CELL[0] + x / d * r, SPAWN_CELL[1] + z / d * r)

# ---------------------------------------------------------------------------------------------- far places
# (name, x, z, kind, size_cells, note, certainty)   certainty: "lore" = distance/direction stated, "est" = estimated
FAR = [
    ("Monarch Civilization", 12500, -9500, "crater", 9, "CLOSEST CIV TO SPAWN · CRATER CITY", "est"),
    ("Vael Company Castle", -19000, 6000, "castle", 7, "ON A STRONGHOLD · ~20K FROM SPAWN", "lore"),
    ("Redstone Town", -21000, -13000, "town", 9, "RAILWAY FROM CAPITOL · ~25K", "lore"),
    ("Wemmbu's Civilization", -25000, 16000, "town", 7, "~30K FROM SPAWN", "lore"),
    ("Zam Empire (ruins)", -33000, 22000, "ruin", 10, "~40K FROM SPAWN", "lore"),
    ("Kingdom of the Caves", 3000, 51000, "caves", 14, "40K PAST THE SOUTHERN BORDER", "lore"),
    ("NULL Perimeter", 52000, -26000, "pit", 8, "50K FROM NULL CAPITAL · DEEP DARK", "lore"),
    ("Turtle Kingdom", 58000, -34000, "swamp", 8, "SHELLDON'S SWAMP CASTLE", "est"),
    ("Old Capital City", -62000, -48000, "walled", 10, "THE CORRUPT MINING CITY · ~80K", "lore"),
    ("Mafia City (ruins)", 80000, 40000, "mafia", 14, "~5,000 x 5,000 BLOCKS AT (80K, 40K)", "lore"),
    ("Cindercrest Homeland", 104000, -6000, "cinder", 14, "THE OLD PLAYERS' WHEAT KINGDOM", "est"),
    ("Skymore", 122000, 9000, "ruin", 10, "100K+ OUT · 990 OF 1,000 KILLED", "lore"),
    ("Zoe's Trail", 150000, 4000, "desert", 16, "EAST: TOWN, CAMP, DESERT, FOREST", "lore"),
    ("Trevive (Tree Civ)", 108000, 30000, "tree", 8, "JUST OUTSIDE CINDERCREST LAND", "lore"),
    ("Proton Prison", -200000, 12000, "prison", 9, "~200K FROM SPAWN", "lore"),
    ("Parrot's Advanced Civilization", 233897, 217176, "jungle", 18, "~400K OUT · JUNGLE · 20,000 SOLDIERS", "lore"),
    ("The Great Sea", -210000, 620000, "sea", 70, "4 HOURS BY ICE BOAT FROM THE CAVES", "lore"),
    ("Guardian City", -170000, 640000, "guardian", 9, "LARGEST CITY OF THE GREAT SEA", "lore"),
    ("The Amplified", 520000, 560000, "amplified", 40, "~100K NETHER-ROOF BLOCKS EAST OF THE SEA", "lore"),
    ("Treebo Village", 470000, 610000, "tree", 7, "GIANT TREE · PARROT & THEO STATUE", "lore"),
    ("The Mist", 560000, 650000, "mist", 30, "SNOW, ICE AND FOG", "lore"),
    ("TEN's House", 600000, 600000, "house", 5, "X 600,000  Z 600,000", "lore"),
    ("The Far Lands", 12550000, 0, "farlands", 90, "X 12,550,000", "lore"),
]
ROUTES = [  # (name, [(x, z), ...], style)
    ("ICE BOAT NETWORK", [(3000, 51000), (-60000, 260000), (-170000, 600000)], "ice"),
    ("REINA'S 400,000-BLOCK BOAT RUN", [(9000, 7000), (90000, 80000), (233897, 217176)], "boat"),
    ("NETHER ROOF", [(-150000, 620000), (200000, 600000), (470000, 610000)], "nether"),
    ("CAPITOL RAILWAY", [(-4000, 300), (-12000, -6000), (-21000, -13000)], "rail"),
]
RINGS = [25000, 50000, 100000, 250000, 1000000, 10000000]

# ---------------------------------------------------------------------------------------------- kingdom detail (cells)
def C(px, py): return ((px - 88) / 4.0, (1064 - py - 56) / 4.0)
CITY = {"spawn": C(584, 507), "capital": C(386, 491), "council": C(533, 621), "steampunk": C(273, 817),
        "ironclad": C(783, 865), "newtopia": C(264, 266), "highwater": C(921, 372), "law": C(848, 129),
        "merchant": C(1046, 516), "fort": C(1155, 525)}
BRIDGE = (226, 142)
# lines drawn into the map item: (kind, [cells...])
LINES = [
    ("road", [CITY["spawn"], (110, 126), (96, 128), CITY["capital"]]),                       # cobblestone path
    ("rail", [CITY["capital"], (60, 124), (40, 118), (16, 112), (-6, 104)]),               # platform 8 -> Redstone Town
    ("tunnel", [CITY["steampunk"], (70, 64), (92, 82), CITY["council"]]),                    # food distribution tunnel
    ("tunnel", [CITY["fort"], (256, 121), CITY["merchant"]]),                               # Fort Feather escape tunnel
    ("road", [CITY["merchant"], (232, 133), BRIDGE, (216, 150), CITY["highwater"]]),         # route over Smuggler's Pass
    ("river", [(150, -6), (151, 8), (157, 18), (161, 30), (156, 46), (146, 62), (136, 78)]), # King's River (from the north)
    ("river", [BRIDGE, (221, 148), (214, 154), CITY["highwater"]]),                          # river from the pass to Highwater
    ("road", [CITY["council"], (118, 112), CITY["spawn"]]),
    ("road", [CITY["law"], (190, 208)]),                                                    # LAW bridge approach
]
MOUNTAINS = [(232, 146), (236, 152), (229, 154), (238, 141), (222, 158), (241, 158)]       # range at Smuggler's Pass
POI = [  # (name, cell, icon, note)
    ("Spawn Wall", (124, 113), "wall", "NEUTRAL ZONE"),
    ("Theobald Statue", (153, 12), "statue", "ON THE KING'S RIVER"),
    ("Northern Border Wall", (150, 4), "wall", ""),
    ("Cindercrest Checkpoint", (160, 30), "check", ""),
    ("The Ravine", (158, 24), "ravine", ""),
    ("Shipwreck Base", (204, 94), "ship", "THEO & REINA"),
    ("Bandit Cave", (150, 96), "cave", "ROYAL ARMY BASE"),
    ("Galsin's Base", (136, 136), "cave", "UNDERGROUND"),
    ("Smuggler's Pass", (226, 142), "bridge", "SAVES 3 HOURS"),
    ("Highwater Lighthouse", (222, 165), "light", ""),
    ("Offshore Island", (232, 172), "island", ""),
    ("FlameFrags' Base", (198, 226), "flame", "BEHIND LAW HQ"),
    ("Cindercrest Outpost", (190, 204), "outpost", "ACROSS THE LAW BRIDGE"),
    ("LAW Bridge", (190, 210), "bridge", ""),
    ("Skull Landmark", (214, 74), "skull", "ACROSS THE RIVER"),
    ("Cindercrest Barn", (240, 186), "barn", "HIDEOUT"),
    ("Bandit Dungeon", (196, 52), "dungeon", "SECRET ENCHANTER"),
    ("JumperWho's Base", (128, -14), "cave", "BY THE ICEBERGS"),
    ("Lomedy's Farm", (176, 234), "farm", ""),
]
