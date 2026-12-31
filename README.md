# Dexter pack: Pokémon Unbound

A data pack that adds the ROM hack **Pokémon Unbound** to [Dexter](https://github.com/dexter-db/dexter-db.github.io),
the offline Pokémon reference: Unbound's own Pokémon stats, types and abilities, moves, learnsets,
TMs, tutors, egg moves, evolutions and wild encounters, in place of the official games' data.

Unofficial and non-commercial. Not made or endorsed by the Unbound team, Nintendo, Game Freak or
The Pokémon Company. It contains no game, ROM or patch. See [CREDITS.md](CREDITS.md).

## Use it

Open <https://dexter-db.github.io/dexter-pack-unbound/> and tap **Add to Dexter**, or in Dexter: menu → **Packs** → add from a file or from a link.

- Link: `https://raw.githubusercontent.com/dexter-db/dexter-pack-unbound/main/dist/unbound.dexpack`
- File: download [`dist/unbound.dexpack`](dist/unbound.dexpack) and pick it.

## What is in it

| | |
|---|---|
| Pokémon | 1,121 (906 species; megas, regional forms and Gigantamax forms as forms), with Unbound's base stats, types, abilities, EV yield, held items, catch rate, egg groups |
| Moves | 871, with Unbound's power, accuracy, PP, type, category and in-game description |
| Abilities | 289, including Unbound's 23 renamed or new ones |
| Learnsets | level-up, 120 TMs and 8 HMs by number, 146 tutor moves, egg moves |
| Evolutions | every chain, with Unbound's methods (Link Stone, Hisui Rock, map evolutions …) |
| Encounters | 122 maps: grass / cave (day and night where they differ), surfing, the three rods, Rock Smash |
| Items | 687: the items that also exist in the official games, and every TM / HM with its Unbound move |

Not in it, or not Unbound's own:

- **Calculators are close, not exact.** Damage follows Gen 8 rules with Unbound's stats, types and move values;
  Unbound's own moves do damage from power, type and category only ("Effects not modelled"), and its own
  abilities are left out unless they are renamed copies of official ones. Catching follows the engine's public
  capture routine with its public settings; wild double battles, raids and the Safari Zone are left out.
- **NPCs are partial.** Where every TM, HM, Mega Stone and Z-Crystal is, gift and static Pokémon, trades and the
  Game Corner are in, from the community Location Guide. Shops, tutor locations, other item givers, raids and
  trainers are not.
- **43 encounter tables are left out** because the source could not name their maps.
- **Items are names and official descriptions only.** The published sources have no item table, so
  prices are absent, descriptions are the official games', and Unbound-only items are missing.
- **Effect summaries of moves and abilities** that also exist in the official games are the official
  ones; the in-game description beside them is Unbound's.
- **Pokédex entries and regional dex numbers** are absent.
- **Look-alike forms** the engine numbers separately (Unown letters, Vivillon patterns, Arceus and
  Silvally types, gender differences …) are folded into one Pokémon, as in Dexter.
- **Sprites** are Dexter's. The one Pokémon Dexter has no picture for (Shadow Warrior) shows a blank.

The game is closed source. The pack is built from the engine code its developer has published and
from the community Pokédex's hand-kept tables; a few compile-time settings of the real game are
assumptions (listed at the top of `scripts/build_pack.py`). Where the pack and the game disagree,
the game is right: please open an issue.

## Rebuild it

Needs Python 3 (standard library only), `bash`, `curl`, `tar`, and a checkout of Dexter with its
data built (`site/data/`).

```sh
scripts/fetch_sources.sh                                   # engine sources, pinned commits -> .sources/
python3 -I scripts/build_pack.py --dexter ../Dexter/site/data --unpacked
python3 -I scripts/check_pack.py dist/unbound.dexpack --dexter ../Dexter/site/data
```

The build prints what it made and everything it could not map. `--unpacked` also writes each data
file under `dist/unbound/` (ignored by git) for reading. `ids.json` holds the ids given to things
PokéAPI does not have; the build only ever adds to it, so ids stay the same between builds. Commit
it together with the pack.

| | |
|---|---|
| `scripts/fetch_sources.sh` | downloads the needed files of the two engine repositories at pinned commits |
| `scripts/build_pack.py` | sources → `dist/unbound.dexpack` |
| `scripts/check_pack.py` | checks any `.dexpack`; not specific to this pack |
| `sources/ydarissep/` | three hand-kept tables copied from the community Pokédex ([sources/README.md](sources/README.md)) |
| `sources/location-guide/` | five tabs of the community Location Guide, for the NPC pages ([sources/README.md](sources/README.md)) |
| `ids.json` | ids of custom moves, abilities, Pokémon and items |
| `docs/FORMAT.md` | the pack format, file by file |

The downloaded sources are data: the scripts parse them and never run anything from them.

## Make a pack for another hack

Read [docs/FORMAT.md](docs/FORMAT.md), write a build that produces the same shapes, and run
`scripts/check_pack.py` on the result. For a hack built on the same engine (CFRU + DPE), a copy of
this repository with other commits, another `vg` and its own tables is most of the work.

## Credits

Skeli789 and contributors (Complete Fire Red Upgrade, Dynamic Pokémon Expansion, Pokémon Unbound);
ydarissep (Unbound Pokédex: encounter table and more); PokéAPI and Pokémon Showdown by way of
Dexter. Details, terms and the Pokémon notice are in [CREDITS.md](CREDITS.md).

Scripts and documentation: MIT ([LICENSE](LICENSE)). The data keeps its own terms.

Something wrong, or something of yours you want removed: <https://github.com/dexter-db/dexter-pack-unbound/issues>.
