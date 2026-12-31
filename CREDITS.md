# Credits and notices

This is an unofficial, non-commercial fan project. It is not affiliated with, endorsed by or
sponsored by Nintendo, Game Freak, Creatures Inc., The Pokémon Company, or the makers of Pokémon
Unbound.

## Pokémon

Pokémon and Pokémon character names are trademarks of Nintendo, Creatures Inc. and GAME FREAK inc.
The names, statistics and descriptions in the pack come from their games. Nothing here is sold, and
no game, ROM or patch is distributed.

## Pokémon Unbound

Pokémon Unbound is a fan-made game by Skeli789 and the Unbound team. The game itself is closed
source; this pack is built only from material its developers and community have published (below).
It is not an official companion to the game and may be wrong or out of date where the published
sources differ from the released game.

## What the pack is built from

| What | Who | Where | Terms |
|---|---|---|---|
| Species data: base stats, types, abilities, level-up learnsets, TM and tutor compatibility, egg moves, evolutions | Skeli789 and contributors, *Dynamic Pokémon Expansion*, branch `Unbound` | <https://github.com/Skeli789/Dynamic-Pokemon-Expansion> at `fe058e0e3ac23cf968cf950de43332135bc1549d` | WTFPL (its `LICENSE` file) |
| Moves and abilities with their names and descriptions, type chart, constants, base experience | Skeli789 and contributors, *Complete Fire Red Upgrade* | <https://github.com/Skeli789/Complete-Fire-Red-Upgrade> at `b637a27898b14e25dd24d0f69a3e302f0069deb8` | No licence file. Its README asks that it never be used commercially. Used here with credit, non-commercially. |
| Wild encounter table, tutor groups, per-species ability names | ydarissep, *Unbound Pokédex* | <https://github.com/ydarissep/Unbound-Pokedex> at `a250c4d8d1bdc9539e03bdd0fca30977064ac536` | No licence; © its author. Copies are kept in `sources/ydarissep/` with credit and will be removed on request. The same project showed which engine files matter; none of its code is used. |
| Where TMs, HMs, Mega Stones and Z-Crystals are; gift and static Pokémon; in-game trades; the Game Corner | The Pokémon Unbound community's *Location Guide* (its authors are not named in the sheet) | <https://docs.google.com/spreadsheets/d/1PyGm-yrit5Ow6cns2tBA9VEMwLVMzn3YhDRipABjLUM>, read 2026-12-30 | No licence stated; © its authors. Five tabs are kept in `sources/location-guide/` with credit and will be removed on request. |
| Ids and names of Pokémon, moves, abilities and items; sprite and icon slots; effect summaries; FireRed / LeafGreen wording of text the engine does not redefine; natures; height, weight and genus | [PokéAPI](https://github.com/PokeAPI/pokeapi), by way of [Dexter](https://github.com/dexter-db/dexter-db.github.io)'s built data | see Dexter's `THIRD_PARTY_NOTICES.md` | BSD 3-Clause, © 2013–2023 Paul Hallett and PokéAPI contributors |
| Move flags and stat-change data carried over for moves that also exist in the official games | [Pokémon Showdown](https://github.com/smogon/pokemon-showdown), by way of Dexter | as above | MIT, © 2011–2026 Guangcong Luo and other contributors |

The exact Dexter build a pack was made against is recorded inside the pack (`meta.json` → `src.dexter`
and the last credit's terms).

## This repository's own work

The scripts and documentation are MIT licensed (see `LICENSE`), © 2026 Dexter contributors. That
licence does not extend to the data.

## Takedown

If you hold rights in something here and want it changed or removed, open an issue at
<https://github.com/dexter-db/dexter-pack-unbound/issues>. It will be dealt with promptly.
