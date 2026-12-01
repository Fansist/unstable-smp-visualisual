# The Unstable SMP Wars: map animation (v2)

**`unstable_smp_war_map.mp4`**: 2:15, 1920×1080, 30 fps, H.264 + AAC (procedural score and sound effects, no voices).

v2 is a full rebuild after feedback on v1 (65/100: map looked wrong, HUD too busy, animation static, story inaccurate).
It copies the look of the reference video, **Clown's Invasion Explained (MAP Animation)** by Guumble:
- the wiki's in-game map item (Map:Spawn Kingdom), re-traced at 2× the v1 detail (286×240), on a dark blueprint void with coordinate ticks
- glowing faction territory blobs (Parrot's Kingdom teal, Cindercrest gold, Nether red, NULL purple)
- banners on poles over map pins, pixel-font city labels (an original 5×7 font, `pixelfont.py`), soldier swarms and real skin heads
- reference-style UI: callout chips ("OVERWORLD UNITED", "EVERY KILL = ONE LESS SOLDIER"), timers ("TIME TO FALL 0:30", "HOLD FOR 24 HOURS"),
  a "LOCATION // POV" window and a strike-through **CITIES FALLEN** list. The big battle panel is gone.

## Story (sourced)
| Act | Time | Beats | Source |
|---|---|---|---|
| I · The Civil War | 0:00–0:46 | Fort Feather (mines, blimp, TNT-trap escape) → Merchant City fake surrender and Reina's arrow cannon → Northern Council bombing and the spy → the Bridge (cobwebs, Theo's minecarts, LAW) → Highwater (arrow cannons −70%, FlameFrags and ShoeBilly sabotage, Wemmbu and Yungyx's orbital strikes) → blimp raid and Happy Ghasts, Reina traded for LettuceK → Wemmbu's nuke at Capitol City → Saparata wins at Spawn, Parrot exiled | wiki: *Unstable SMP: Civil War* and *Civil War FINALE* |
| II · Clown's Invasion | 0:46–1:30 | NULL Capital and strongholds, Spoke imprisoned, the Mafia tomb → Parrot hands Saps the villager, OVERWORLD UNITED → Spawn a ghost town → Highwater falls in 30 s → Merchant, Ironclad, LAW, Steampunk, Northern Council in 4 hours → Reina sent for 20,000; Capitol walls break, "kill the villagers", 8 cities fallen | reference video narration |
| III · Newtopia's Last Stand | 1:30–2:15 | 50,000 refugees, 3 obsidian walls, hold 24 h → Spoke's pearl orbital cannon, 4Blaze killed, prison colony wiped → walls dug through one by one → final charge, Reina's 20,000 arrive, Nether retreats → who wins? | reference video narration |

Positions of the 10 wiki markers are exact. NULL Capital, Clown's Prison Colony, the strongholds and the Bridge are placed to match the reference video's map.

## Rebuild
```bash
python3 make_audio.py          # score.wav, cues read from generate_war_map.audio_cues()
python3 generate_war_map.py    # video (~7 min, 2 workers)
ffmpeg -i unstable_smp_war_map.mp4 -i score.wav -map 0:v -map 1:a -c:v copy \
  -af loudnorm=I=-16:TP=-1.5:LRA=11 -c:a aac -b:a 192k -shortest -movflags +faststart final.mp4
python3 generate_war_map.py --still 66   # any frame as a PNG
```
Everything is data at the top of `generate_war_map.py`: `CITIES`, `FLIPS`, `CAM`, `CAPTIONS`, `CALLOUTS`, `TIMERS`, `SWARMS`, `HEADS`, `FX`, `PIPS`.
Data: `data/skhi.txt` (traced wiki map, palette and zlib), `data/skins/` (front-view skins from NameMC/mc-heads). v1 is kept in `legacy/`.

## Self-grade (v2): 88/100
| Area | Score | Notes |
|---|---|---|
| Matches the reference look | 18/20 | Map item on a void, blobs, banners and pins, chips, timers, POV window, fallen list all match. The POV window shows procedural pixel scenes, not real gameplay footage. |
| Map quality | 17/20 | 2× detail, smooth upscaling, cream sand. Still limited by the wiki image's resolution at close zoom. |
| Story accuracy | 19/20 | Act I from the wiki episode pages, Acts II–III from the reference narration. Troop counts are only those stated in the sources. |
| Motion | 17/20 | Swarms march, siege and retreat; territory spreads from each city; banners flip; the camera never stops. Swarm soldiers are small at wide zoom. |
| UI clarity | 17/20 | Small HUD; one caption, chip and timer at a time. |

Known gaps: no real gameplay clips (only procedural scenes in the POV window), and no narration, as requested.
