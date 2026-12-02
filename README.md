# The Unstable SMP Wars: map animation (v4)

A 6-minute map documentary of the Unstable SMP wars in the style of Guumble's *Clown's Invasion Explained (MAP Animation)*. It is 1920×1080, 30 fps, 358 s, H.264 + AAC, with a procedural score and no voices.

`unstable_smp_war_map.mp4` is rendered entirely by `generate_war_map.py`, with the timeline in `story.py`.

## What changed in v4 (after the 3/10 review: "missing tons of events, map is bad")
- **The map is the real thing.** v3 replaced the wiki map with procedural terrain. v4 uses the actual wiki *Spawn Kingdom* map item instead:
  - every map pixel, nearest-neighbour crisp, inside the cream map-item frame, as the reference does;
  - pixel-crisp faction territory, with bright borders and an advancing white front line when a city flips.
- **The wider world** is the wiki's *Unstable Landmark Map*, darkened into a navy blueprint backdrop. It carries its landmarks with distances from spawn: Mafia City, Proton, the old Capital City, the Zam Empire, Wemmbu's Civ, BAT HQ, FlameFrags' house, Redstone Town, Ice Mountain and ManePear's treehouse.
- **Off-map places:**
  - Cindercrest's camp, the Kingdom of the Caves, Terminus and the Monarch Civilization sit just outside the map item.
  - Parrot's Advanced Civilization (about 400k blocks), the Far Lands, the Great Sea and the Mist are edge signposts.
- **Coverage (about 60 sourced beats, 358 s, up from 135 s):**
  - **Act I:**
    - Background: famine, Cindercrest and the Caves form, the Skymore massacre, the 43-player frame-up, and Parrot building the 15,000-strong Royal Army.
    - The battles:
      1. Fort Feather
      2. Merchant City I (fake surrender plus anti-air), followed by the spy and the Northern Council war meeting
      3. Merchant City II (Kingdom of the Caves)
      4. Smuggler's Pass (CorporalPaul's LAW charge)
      5. Highwater (arrow cannons, the sea assault, Wemmbu's orbital strikes, ParamountX killed)
      6. Steampunk (blimp raid, Happy Ghasts)
      7. The captured supplies and the river
      8. The Cindercrest camp (the mole)
      9. Capitol City (nuke shot, the army defects), after Reina is traded for LettuceK and FlameFrags and Lomedy defect
      10. The duel at Spawn, and Saparata becomes the second King
  - **Interlude:** Flame escapes Terminus and leads the LAW; the NULL blow up the Spawn Castle and take the NULL Capital; Parrot builds the Advanced Civilization; Steampunk is abandoned and Merchant City puts up its lava blockade.
  - **Act II:**
    - The Cold War at the NULL Capital, and the Monarch Civilization and the Worms.
    - Parrot's villager plot: the theft at the lava blockade, OutlawAndrew and the King's River, JumperWho, the betrayal, and the invisible scouts.
    - Clown arrives a week early on the Spawn Castle. The Tomb of the Mafia and Spoke's capture and escape.
    - Highwater falls in 30 s; NULL Capital II; Merchant City; LAW City (EmberRat, TorrinTheTitan); the LAW Outpost portal trap; "4 HOURS".
    - Capitol City: anti-portal machines and the villager breeding; Parrot kills 3 of 4.
    - The Nether colony raid (Galsin, Morr0w, 04KL3AF, 4Blaze killed, the pearl orbital).
    - Bossstream's reveal at Newtopia.
  - **Act III:** a Newtopia inset (trapped mountains, Guardians and Wardens below, three wall lines). First wall down, archers in the trees, second wall down, the 20,000-strong Advanced Civilization marches in from the west, the retreat, the three kings, and the cliffhanger.
- **38 real skins** (NameMC / mc-heads), 20 of them new this version.

Sources and research notes are in `research_events.md`:
- the wiki battle pages (*Civil War (event)*, *Interdimensional War (event)*)
- the episode pages
- the city pages
- the reference video's frames
- YouTube's transcript-based Ask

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

## Self-grade (v4)
I'm not going to claim a 100. Weak points:
- The PiP "POV" window is still procedural pixel art, not real gameplay.
- The territory split between cities is estimated, because nobody has published borders.
- The outer-world landmark map is fan-made and not to scale.
