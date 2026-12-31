# Copied source files

The three files in `ydarissep/` are copies from the community Pokédex for Pokémon Unbound,
<https://github.com/ydarissep/Unbound-Pokedex>. They are hand-maintained there and are not derived
from any public source code, so they are kept here, at a fixed commit, to stop a change upstream from
breaking the build.

| File | Path in that repository | Commit copied | Last changed there |
|---|---|---|---|
| `ydarissep/encounters.json` | `src/locations/encounters.json` | `a250c4d8d1bdc9539e03bdd0fca30977064ac536` | 2026-02-27 (`89718941`) |
| `ydarissep/tutor_flags.json` | `src/moves/tutor_flags.json` | `a250c4d8d1bdc9539e03bdd0fca30977064ac536` | 2024-12-30 (`16000c90`) |
| `ydarissep/duplicate_abilities.json` | `src/abilities/duplicate_abilities.json` | `a250c4d8d1bdc9539e03bdd0fca30977064ac536` | 2026-12-04 (`a250c4d8`) |

Copied on 2026-12-30, unmodified.

That repository has no licence. These files are © their author (ydarissep) and contributors, and are
used here with credit and without any claim to them. **If you are the author and want them removed,
open an issue at <https://github.com/dexter-db/dexter-pack-unbound/issues> and they will be.**

What the build uses them for:

- `encounters.json`: every wild encounter (map, method, slot, level range).
- `duplicate_abilities.json`: which species show which name for abilities that share one engine slot.
  Used where `Base_Stats.c` has no note of its own.
- `tutor_flags.json`: which tutor moves belong to which tutor. Read by the build but not yet put in
  the pack (Dexter's NPC pages are not part of a pack yet).

The engine sources (Skeli789's Dynamic Pokémon Expansion and Complete Fire Red Upgrade) are not copied
here: `scripts/fetch_sources.sh` downloads them at pinned commits into `.sources/`, which git ignores.

## Location Guide

`location-guide/tabs.json` holds six tabs of the Pokémon Unbound community's Location Guide, a Google Sheet at
<https://docs.google.com/spreadsheets/d/1PyGm-yrit5Ow6cns2tBA9VEMwLVMzn3YhDRipABjLUM>: `TM & HM`, `Megastone`,
`Z-Crystal`, `Gift & Static Encounters`, `LegendMythical & Ultra Beasts` and `In-game trades & Game Corner`. Read on 2026-12-30, cell by cell (row
number, then column → text), wording unchanged; pictures and the other tabs are not copied.

The sheet states no licence and does not name its authors. It is © them, used here with credit and without any
claim to it. **If it is yours and you want it removed, or want to be named, open an issue at
<https://github.com/dexter-db/dexter-pack-unbound/issues>.**

The build turns it into the pack's `npcs.json` (the NPC section of `scripts/build_pack.py`) and prints every row it
could not use.
