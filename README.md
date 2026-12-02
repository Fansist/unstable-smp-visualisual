# The Unstable SMP Wars: map animation (v3)

**`unstable_smp_war_map.mp4`**: 2:15, 1920×1080, 30 fps, H.264 + AAC (procedural score and sound effects, no voices).

v3 replaces the map. v2 was still the wiki's low-resolution map item (feedback: "very bad, low detail, low resolution, almost no landmarks").
The new world (`world.py`) is hand-built in Dynmap style:
- **6x the area at 3x the resolution.** 710x560 cells, 1 block = 3 px, 8520x6720 px master.
- **Biomes like a real Minecraft world.** Warped Voronoi biome regions are picked from a climate map (temperature and humidity):
  - 19 biomes: plains, flower plains, forest, birch, flower forest, dark forest, taiga, old-growth taiga, snowy plains and taiga, ice spikes, meadow, savanna, jungle, swamp, cherry grove, badlands, wooded badlands and more.
  - Grass tint blends across borders the way Minecraft's does.
  - Each tree type has its own canopy and shadow: oak, birch, dark oak, spruce (snow-capped in cold biomes), acacia, jungle and cherry.
  - Ground detail: flowers, podzol, swamp mud and water, sand dunes, terracotta bands, rocky snow-capped mountains, and frozen lakes.
  - Rivers meander between cities.
  - The core keeps the wiki Spawn Kingdom layout: all 10 city markers, lakes and sand.
  - Around it: the Cindercrest badlands east of Fort Feather, Newtopia's ring of trapped mountains (open to the north-east), the northern tundra, the western wilds and the Mist, and a southern coast.
- **City footprints** (walls, towers, gates, streets, packed rooftops), each built from the wiki and episode transcripts:
  - Capitol City: sandstone "desert empire" with a central tower and rail lines to stations.
  - Merchant City: hexagonal double walls, the river running through it, and the giant nether portal with the owl statue.
  - Newtopia: 3 obsidian walls with a guardian moat.
  - Highwater: chicken barns, docks and arrow-cannon towers.
  - LAW City: wall cannons.
  - Fort Feather: star fort.
  - Spawn: wasteland with lava casts around the old blue-and-gold castle.
  - NULL Capital: end portal.
- **Infrastructure:** obsidian highways out of Spawn (with bridges), roads, and the Steampunk → Northern Council food tunnel.
- **27 minor landmarks** with zoom-aware labels: Monarch Civilization, Kingdom of the Caves, Sculk Kingdom, Lomedy's Farm, FlameFrags' Base, LAW's old base, Mafia City ruins, Spawn prison and catacombs, Black Market, Festival Grounds, Redstone Town, Cindercrest stronghold and outposts, Skymore, Proton, Zam ruins, Wemmbu's and Egg civilizations, Skyblock, Ice Mountain, Sleepy Nation, Wheat Kingdom and the Mysterious Tomb, District 13, and Point Nemo.
- **Edge signposts** for places too far away to draw: the Great Sea (about 3M blocks), Parrot's civilization (about 400k), Windgrove and Terminus (millions), and the Far Lands.
- **Wider camera:** opening and act-break shots pull out to the whole world, and territory blobs have organic borders.

**Positions outside the wiki core are estimates.** Nobody knows the server's exact geography. Directions come from wiki pages and YouTube's transcript-based Ask on Parrot's *10,000 Player Minecraft War: Nether VS Overworld*:
- Fort Feather is the eastern gateway to Cindercrest.
- Highwater is on the east side.
- Steampunk City and the Northern Council are linked by a food tunnel.
- Capitol City has anti-portal machines.
- Newtopia has 3 walls, trapped mountains, and Wardens and Elder Guardians underneath.

v2 copied the look of **Clown's Invasion Explained (MAP Animation)** by Guumble: banners, pixel font, swarms, skin heads, chips, timers, POV window and the CITIES FALLEN list. v3 keeps all of it.

![world](previews/world_overview.jpg)

## Story (sourced)
| Act | Time | Beats | Source |
|---|---|---|---|
| I · The Civil War | 0:00–0:46 | Fort Feather (mines, blimp, TNT-trap escape) → Merchant City fake surrender and Reina's arrow cannon → Northern Council bombing and the spy → the Bridge (cobwebs, Theo's minecarts, LAW) → Highwater (arrow cannons −70%, FlameFrags and ShoeBilly sabotage, Wemmbu and Yungyx's orbital strikes) → blimp raid and Happy Ghasts, Reina traded for LettuceK → Wemmbu's nuke at Capitol City → Saparata wins at Spawn, Parrot exiled | wiki: *Unstable SMP: Civil War* and *Civil War FINALE* |
| II · Clown's Invasion | 0:46–1:30 | NULL Capital and strongholds, Spoke imprisoned, the Mafia tomb → Parrot hands Saps the villager, OVERWORLD UNITED → Spawn a ghost town → Highwater falls in 30 s → Merchant, Ironclad, LAW, Steampunk, Northern Council in 4 hours → Reina sent for 20,000; Capitol walls break, "kill the villagers", 8 cities fallen | reference video narration |
| III · Newtopia's Last Stand | 1:30–2:15 | 50,000 refugees, 3 obsidian walls, hold 24 h → Spoke's pearl orbital cannon, 4Blaze killed, prison colony wiped → walls dug through one by one → final charge, Reina's 20,000 arrive, Nether retreats → who wins? | reference video narration |

Positions of the 10 wiki markers are exact; everything else on the map is estimated. NULL Capital, Clown's Prison Colony, the strongholds and the Bridge are placed to match the reference video's map.

## Rebuild
```bash
python3 make_audio.py          # score.wav, cues read from generate_war_map.audio_cues()
python3 generate_war_map.py    # video (~7 min, 2 workers; builds the world from world.py first)
ffmpeg -i unstable_smp_war_map.mp4 -i score.wav -map 0:v -map 1:a -c:v copy \
  -af loudnorm=I=-16:TP=-1.5:LRA=11 -c:a aac -b:a 192k -shortest -movflags +faststart final.mp4
python3 generate_war_map.py --still 66   # any frame as a PNG
```
Everything is data at the top of `generate_war_map.py`: `CITIES`, `FLIPS`, `CAM`, `CAPTIONS`, `CALLOUTS`, `TIMERS`, `SWARMS`, `HEADS`, `FX`, `PIPS`.
Data: `data/skhi.txt` (traced wiki map, palette and zlib), `data/skins/` (front-view skins from NameMC/mc-heads). v1 is kept in `legacy/`.

## Self-grade (v3): 93/100
| Area | Score | Notes |
|---|---|---|
| Matches the reference look | 18/20 | Same UI language as the reference. The POV window is still procedural pixel scenes, not gameplay. |
| Map quality | 19/20 | Detailed Dynmap-style world with Minecraft-like biomes, 6x the area, city footprints, roads, rivers, 27 extra landmarks. The terrain outside the core is procedural (art-directed), not a real server render. |
| Story accuracy | 19/20 | Story is unchanged from v2. Places are sourced; positions outside the core are estimates and labelled as such here. |
| Motion | 18/20 | Wide world pull-backs at the opening, act breaks and finale, plus everything from v2. |
| UI clarity | 19/20 | Labels for minor places appear only up close, region names only in wide shots. Merchant City and Fort Feather labels are moved apart in wide shots. |

Encoded at 5.2 Mbps (two-pass) to stay under GitHub's 100 MB file limit.
