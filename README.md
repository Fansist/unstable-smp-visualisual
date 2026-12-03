# The Unstable SMP Wars: map animation (v5)

A 6-minute map documentary of the Unstable SMP wars in the style of Guumble's *Clown's Invasion Explained (MAP Animation)*. It is 1920×1080, 30 fps, 358 s, H.264 + AAC, with a procedural score and no voices.

`unstable_smp_war_map.mp4` is rendered entirely by `generate_war_map.py`. The timeline is in `story.py` and the world geography in `worldmap.py`.

## What changed in v5 (the map rebuild)
v4 was rated 3/10, with "the map is shit" as the headline. For v5 the map was rebuilt from research rather than from guesswork.

**Research method.** Gemini read the transcripts of 14 videos and pulled out every spatial statement: direction, distance, terrain and what sits next to what. The sources were Parrot's Civil War / Finale / Nether vs Overworld / I Became King / 100 Days as King / Searching for a Civilization / World's Largest Army / 50,000 Player War / Advanced Civilization, FlameFrags' 1000 vs 1000 and 10,000 vs 10,000, Spoke's World War and Cold War, and Wemmbu. Gemini also watched Guumble's map animation frame by frame. All the notes and a synthesis are in `gemini_geo.md`.

**The kingdom (highest detail).** It is still the real wiki *Spawn Kingdom* map item, pixel-crisp, with researched geography drawn onto it:
- the Spawn wall with towers;
- the kingdom border wall (the kingdom is about ±10k blocks);
- Fort Feather as the eastern gate, with the 3,000-block horse tunnel to Merchant City;
- Smuggler's Pass, an icy bridge over the mountain range, with the river down to Highwater;
- Highwater's lighthouse and the offshore island;
- the King's River north of the border, with the Theobald statue, the ravine and the Cindercrest checkpoint;
- LAW HQ in the desert with FlameFrags' base behind it and the LAW bridge;
- the NULL Capital across the eastern river by the skull;
- the Capitol cobblestone road and the 8-platform railway;
- the Steampunk → Northern Council food tunnel;
- player bases: JumperWho, Galsin, Lomedy's farm, the Bandit Dungeon and the Shipwreck base.

**The whole world (not neglected).** The world is an honest **log-distance projection**. Inside the kingdom it is linear (80 blocks per map cell). Past 11,000 blocks, the radius grows with ln(distance) and direction is kept, so a place 40k out and a place 850k out can share one screen. Dashed rings mark 25k / 50k / 100k / 250k / 1M / 10M blocks. Every civ is placed at the direction and distance given by its source:
- the Monarch crater (the closest civ);
- the Kingdom of the Caves, 40k south under a giant mountain, with its ice-boat network to the Great Sea;
- Cindercrest's homeland by sea to the east;
- Skymore, 100k+ out, with its east-chain camps;
- Mafia City at about (80k, 40k);
- Parrot's Advanced Civilization at (233,897, 217,176), in jungle;
- the Great Sea, the Amplified and the Mist;
- TEN's house at (600k, 600k);
- the Far Lands at 12.55M.

The Nether and the End are left out, as requested (nobody knows their layout).

![v5 world](previews/v5_002.jpg)
![v5 kingdom](previews/v5_226.jpg)

## Story (sourced)
| Act | Time | Beats |
|---|---|---|
| Prologue | 0:00–0:08 | The world, its scale, and where the kingdom sits in it |
| I · The Civil War | 0:08–2:52 | Background (famine, Cindercrest, the Caves, the Skymore massacre, the Royal Army) → Fort Feather → Merchant City I & II → Smuggler's Pass → Highwater → Steampunk → the river → the Cindercrest camp → Capitol City → the duel at Spawn |
| Interlude | 2:52–3:20 | LAW under Flame, the NULL Capital, the Advanced Civilization, the Merchant lava blockade |
| II · Clown's Invasion | 3:20–5:11 | The Cold War, the villager plot via the King's River, Clown on the Spawn Castle, the 4-hour collapse, Capitol City, the Nether colony raid |
| III · Newtopia's Last Stand | 5:11–5:58 | The walls fall, the 20,000-strong Advanced Civilization arrives, three kings, cliffhanger |

Event sources are in `research_events.md`; geography sources are in `gemini_geo.md`. Positions of the 10 wiki markers are exact; everything else on the map is estimated. NULL Capital, Clown's Prison Colony, the strongholds and the Bridge are placed to match the reference video's map.

## Rebuild
```bash
python3 make_audio.py          # score.wav, cues read from generate_war_map.audio_cues()
python3 generate_war_map.py    # video (~40 min with 2 workers; imports worldmap.py)
ffmpeg -i unstable_smp_war_map.mp4 -i score.wav -map 0:v -map 1:a -c:v copy \
  -af loudnorm=I=-16:TP=-1.5:LRA=11 -c:a aac -b:a 192k -shortest -movflags +faststart final.mp4
python3 generate_war_map.py --still 66   # any frame as a PNG
```
Everything is data at the top of `generate_war_map.py`: `CITIES`, `FLIPS`, `CAM`, `CAPTIONS`, `CALLOUTS`, `TIMERS`, `SWARMS`, `HEADS`, `FX`, `PIPS`.
Data: `data/skhi.txt` (traced wiki map, palette and zlib), `data/skins/` (front-view skins from NameMC/mc-heads). v1 is kept in `legacy/`.

## Self-grade (v5): 74/100
Better:
- The kingdom now matches what the players actually say about it on stream.
- The outer world is to scale (log) instead of signposts.
- 14 primary sources fed the map.

Still weak:
- The PiP "POV" window is still procedural pixel art, not real gameplay.
- The borders between cities are estimated, because nobody has published them.
- Outer-world directions for some civs (Proton, Trevive, Zoe's Trail) are one source each. Those places are marked as lower-confidence.
- The music is procedural.
