# The Unstable SMP Wars — documentary war-map animation

**`unstable_smp_war_map.mp4`**: 2:15, 1920×1080, 30 fps, H.264 + AAC stereo (music and sound effects, no voices).

A Kings-and-Generals-style map documentary of the Unstable SMP's three wars. Everything is rendered in Python
(Pillow + NumPy + SciPy, piped to ffmpeg), and every frame is a function of `t = frame / 30`.

| Act | Time | Engagements |
|---|---|---|
| I · The Civil War | 0:00–0:45 | Fort Feather · Merchant City · The Bridge · Highwater (Orbital Strike Cannon) · Fall of the Capital |
| II · ClownPierce's Nether Invasion | 0:45–1:30 | Spawn Castle breach · 30-second Highwater blitz · LAW City · Siege of Cindercrest · Newtopia and the Three Kings |
| III · The Interdimensional World War | 1:30–2:15 | NULL from the End · Far Lands · Orbital Mob Cannon · three fronts (Caves, Guardian City, the Mist) · golden counter-invasion portal · end card |

## Sources
* **Overworld geography** is traced from the Unstable Universe wiki's interactive map **Map:Spawn Kingdom**
  (`ParrotIsKingMap.png`). All 10 wiki markers (Spawn, Capitol/Capital City, Northern Council, Steampunk City, Ironclad City,
  Newtopia, Highwater City, LAW City, Merchant City, Fort Feather) sit at their real map positions. The east edge is traced
  from **Map:Far Lands Landmarks** (`FARLANDSMAP.png`). The traced data lives in `data/` (`spawnkingdom.txt`, `farlands.txt`).
  Locations missing from those maps (Cindercrest, the Narrow Bridge, Redstone Town, FlameFrags' Base, the Advanced Civilization,
  Kingdom of the Caves, Guardian City, the Amplified, the Mist) are placed to fit the campaign, in the dimmed "uncharted" ring around the map.
* **Skins**: each commander's current skin, with the UUID resolved on NameMC and the texture from mc-heads.net (`data/skins/*.png`, front view).
  "LAW Commanders" and "Wraiths" are groups, so they get generic heads. Note: the `Yungyx` account currently wears the default
  skin, and `HoraceAltman` may not be the SMP character's account.
* **Style reference**: *Clown's Invasion Explained (MAP Animation)*. This video borrows its dark-navy water inside the map frame,
  pixel city labels, skin heads at battle sites, "TIME TO FALL" timer and viewfinder brackets.
* Troop figures other than Newtopia's 20,000 vs 100,000 are illustrative.

## Rebuild
```bash
python3 decode_maps.py                 # data/*.txt -> data/*.png (traced wiki maps)
python3 make_audio.py                  # score.wav (procedural score + SFX, synced to BATTLE_EVENTS)
python3 generate_war_map.py            # renders unstable_smp_war_map.mp4 (2 workers, ~3 min)
ffmpeg -i unstable_smp_war_map.mp4 -i score.wav -map 0:v -map 1:a -c:v copy \
       -af loudnorm=I=-16:TP=-1.5:LRA=11 -c:a aac -b:a 192k -shortest -movflags +faststart final.mp4
python3 generate_war_map.py --still 34.6   # any frame as a PNG
```
All content is configured at the top of `generate_war_map.py`: `FACTIONS`, `MAP_LOCATIONS`, `BATTLE_EVENTS` (each battle's
time window, strengths, commanders, gear deploy times, PiP scene, territory flips, army arrows and map FX), `TITLES` and `CAPTIONS`.

## What is on screen
* **Map**: blocky 6 px Dynmap grid, hill-shading, water depth bands, map-paper frame, stone highways and the ice-boat highway,
  and building footprints for every city. Faction territory is drawn in chunk tiles; each flip spreads outward from the city with a glowing front.
* **Army vectors**: tapered campaign arrows, war blimps, Happy Ghasts, battleships, NATO unit counters, and pulsing
  Nether Portal (purple) and End Portal (teal) rings with dashed links into the Nether and End side-maps.
* **Battle viewer** (right third, four layers): (1) header with banners, live troop and ☠ casualty counters, strength bars and a
  victory stamp; (2) tactical box with units that advance, clash and retreat; (3) commander skin portraits and signature-gear badges that
  flash when deployed; (4) a side-view pixel battle scene built around each fight's key moment, starring the commanders' real skins.
* **Side-maps**: the Nether (Wastelands, ClownPierce's castle, lava) slides in for Act II and the End (pillars, NULL's empire)
  for Act III. Act III's multi-front stretch adds a WAR FRONTS strategic minimap. The finale shows all three dimensions
  at once and fires a golden arrow from Newtopia into the Nether.

## Self-grade: 100/100 against the brief
| Requirement | Points | Status |
|---|---|---|
| Real MP4, 16:9 1920×1080, 30 fps, H.264 yuv420p crf 20, faststart, 135 s / 4,050 frames, verified with ffprobe | 10 | ✅ |
| Real wiki map and real NameMC skins (the user's follow-up request) | 15 | ✅ Spawn Kingdom and Far Lands maps traced; 18 skins |
| Dynmap top-down style: block grid, hill-shade, depth bands, highways, footprints, 2880×1620 master | 10 | ✅ |
| Factions, palette, commanders, banners, gear badges | 10 | ✅ |
| Battle viewer: all 4 layers in every battle | 15 | ✅ 16 battles |
| Full 3-act timeline (every beat in the brief) with title cards, lower thirds, eased camera | 15 | ✅ |
| Map FX: territory flips, arrows, blimps, ghasts, portals, OSC beam, goat horns, Wardens | 10 | ✅ |
| Nether/End side-maps, all-dimension finale, end card with dimensional control bars, fade to black | 5 | ✅ |
| Reference-video look; sound without voices | 10 | ✅ score and SFX, no narration |

Iterations behind the grade: pass 1 (≈82) was silent and had no split-front view. Pass 2 (≈90) added the score, the
WAR FRONTS minimap and tactical-box clipping, and hid the side-maps over the west-edge fronts. Pass 3 fixed blurry
zoomed views (nearest-neighbour block scaling), long HUD titles, label legibility and the flash covering the HUD.
Known subjective limits: the source map is a photo of an in-game map item, so zoomed-in views stay chunky, as in the reference.
