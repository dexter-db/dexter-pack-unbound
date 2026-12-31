# The Dexter pack format

A pack is one game for [Dexter](https://github.com/dexter-db/dexter-db.github.io): a complete stand-in for
Dexter's `site/data/` folder, describing a single game, in one file. This page describes that file
and every data file inside it, as learned from Dexter's `scripts/build_data.py` and from how
`site/index.html` reads each field. Where something was not verified it says so.

`scripts/check_pack.py` checks most of what is written here and works on any pack.

## The file

`<id>.dexpack` is gzip of one UTF-8 JSON object:

| Field | Type | Meaning |
|---|---|---|
| `dexpack` | number | Format version. `1`. |
| `id` | text | `[a-z0-9-]+`. Identifies the pack; adding a pack with the same id replaces it. |
| `name` | text | Full name, e.g. `Pokémon Unbound`. |
| `short` | text | Label for the game button, about 5 characters at most. |
| `version` | text | The hack version the data reflects, as best known; else what the sources were. |
| `built` | text | `YYYY-MM-DD`. |
| `vg` | number | The pack's game ("version group") id, 1000 or more. Its single version has the same id. |
| `gen` | number | 1–9: whose battle rules, type chart and stat formula the game follows. |
| `calc` | true/false | Whether the damage calculator is offered: `true` when battles follow the rules of `gen`. The pack's stats, types and move values are laid over the calculator's; `sd.json` and `like` (below) help it. |
| `mech` | list, optional | With `calc`: which of `"z"`, `"max"`, `"tera"` the game has. Without it, the one its generation had. |
| `catch` | false, true or a name | The catch calculator: none, the official rules of `gen`, or an engine's own routine that Dexter has (`"cfru"`: Complete Fire Red Upgrade). |
| `credits` | list | `{what, who, url, terms}`, all text. Shown to the user. |
| `files` | object | `{"index.json": …, "meta.json": …, …}`: file name → the parsed JSON value. |

While a pack is in use the app answers every `data/<name>.json` from `files` and never from the
official data. A file that is not in the pack fails to load, as if offline.

| File | Needed? | Without it |
|---|---|---|
| `index.json`, `meta.json`, `moves.json`, `chains.json` | yes | the app does not start |
| `p<N>.json` | yes | a Pokémon's page stays on "Loading…" |
| `learn.json` | yes in practice | a move's "Learned by" stays on "Loading…" |
| `l<vg>.json` | if `meta.lg` names the game | move filters and egg-move parents say "No connection" |
| `avail.json` | no | "in this game" and catchable filters fall back to generation |
| `breed.json` | no | no egg-move parents |
| `hm.json` | no | no HM tab in the team builder |
| `items.json` | no | no Items pages |
| `npcs.json`, `text.json`, `sd.json` | no | no NPC pages; one wording per text; `sd.json` is only for the damage calculator |

Sprites and item icons are not part of a pack. A pack entry points at a cell of Dexter's own sheets
(`x`, below) by copying the value from Dexter's data for the same Pokémon or item.

## Rules for the whole pack

- **One game.** Everything keyed by game uses the pack's `vg`; everything keyed by version uses the
  same number. As object keys they are text: `"1001"`.
- **Ids.** A Pokémon, move, ability, item or type that exists in Dexter's data keeps its id there
  (PokéAPI's). Anything the hack adds gets an id of 200000 or more, and keeps it for good: keep a
  map from the source's own name to the id in the repository (`ids.json` here) and only add to it.
  Pokémon ids and species ids are separate spaces in PokéAPI but a default form's id equals its
  species id; a custom species should do the same.
- **`g` (generation) on every Pokémon, move, ability and item** must be a whole number from 1 to the
  pack's `gen`. Anything higher is hidden when the game is picked. Clamp, and give custom things `gen`.
- **No history fields.** Dexter's own data carries what things were in older games: `h`, `x`, `crh`,
  `sch` on moves, `h` on abilities, `tp`, `ap`, `bp` on Pokémon, `effp` in meta. The app applies
  them by comparing with the picked game's order or generation, and would apply them to a pack's
  game. Leave them out (`effp`: an empty list) and put the game's own values in the main fields.
- **Plain text.** The app escapes text; write no HTML, and no `<` at all (the checker refuses it).
- **Numbers stay numbers.** Levels, rates, power, accuracy, PP, priority, costs, stats and ids are
  printed without escaping. A string in their place is a bug.

## `meta.json`

| Key | Shape | Meaning |
|---|---|---|
| `types` | `{id: name}` | Types 1–18 as in PokéAPI (1 Normal, 2 Fighting, 3 Flying, 4 Poison, 5 Ground, 6 Rock, 7 Bug, 8 Ghost, 9 Steel, 10 Fire, 11 Water, 12 Grass, 13 Electric, 14 Psychic, 15 Ice, 16 Dragon, 17 Dark, 18 Fairy). A new type would have no colour in the app. |
| `vgs` | `[{i, n, g, o, v}]` | Exactly one entry: `i` the pack's `vg`, `n` its name, `g` its `gen`, `o` order (`1`), `v` `[vg]`. |
| `vers` | `{id: {n, vg}}` | Exactly one: the version's short name (shown beside encounters) and its game. |
| `methods` | `{id: name}` | Learn methods. 1 Level up, 2 Egg, 3 Tutor, 4 Machine are the ones the app treats specially; copy Dexter's. |
| `eff` | `{attacking type: {defending type: factor}}` | The type chart, factor × 100 (`0`, `50`, `100`, `200`). Every pair must be present. |
| `effp` | list | Older charts. `[]` in a pack. |
| `nat` | `{id: [name, raised stat, lowered stat]}` | Natures; stats numbered 0–5 as in `b`. Copy Dexter's. |
| `abil` | `[{i, n, g, e, l, f}]` | Every ability. `e` one-line effect (list rows show `e`, else `f`), `l` long effect (the "Effect" paragraph on its page), `f` the in-game description (shown large on its page and on Pokémon pages). |
| `exp` | `{growth rate name: experience at level 100}` | Keys are what species use as `gw`. Copy Dexter's. |
| `shard` | number | Species per `p<N>.json`. Dexter uses 16. |
| `per` | number | Sprites per sheet (100). Not read by the app. |
| `lg` | list | `[vg]` when the pack has `l<vg>.json`, else `[]`. |
| `dx` | `{vg: [dex name, …]}` | Which regional dexes the game uses, by the names in species' `dx`. `{}` if none. |
| `src` | object | Where the data came from. `built` (`YYYY-MM-DD`) is shown in the menu; the rest is free. Put the source commits and Dexter's own `src` here. |

## `index.json`

A list, one row per Pokémon (a form with its own stats or typing is its own Pokémon). **Row order is
the list's "dex number" order**, and `l<vg>.json` refers to rows by position.

| Key | Meaning |
|---|---|
| `i` | Pokémon id. |
| `s` | Species id: the number shown as the dex number, the key into shards and chains. |
| `n` | Name. For a non-default form, the whole name ("Alolan Raichu"). |
| `t` | Types, one or two ids. |
| `g` | Generation (see above). |
| `b` | Base stats: HP, Attack, Defense, Sp. Atk, Sp. Def, Speed. |
| `a` | Ability ids in slot order; a hidden ability is negative. |
| `x` | Sprite slot in Dexter's sheets: sheet `floor(x / 100)`, cell `x % 100`. `-1` or absent: a blank box is drawn. |
| `f` | Form label, optional ("Alolan Form"). Shown in list rows only for default rows. |
| `d` | `0` marks a non-default form: hidden from lists unless Forms is switched on, never the species' representative. Leave the key out on the default. **Every species needs exactly one row without `d: 0`.** |
| `j` | Optional second name to search by (Dexter: the Japanese name). |

## `p<N>.json`

Details, `meta.shard` species per file: species `s` is in file `floor((s - 1) / shard)` together
with all its Pokémon. `{"s": {species id: …}, "p": {Pokémon id: …}}`.

Species (`s`):

| Key | Meaning | If left out |
|---|---|---|
| `fm` | Every Pokémon id of the species, the default included. | page fails |
| `fl` | `{version id: Pokédex text}`. `{}` for none. Only the pack's version as key. | page fails |
| `dx` | `[[dex name, number], …]`. `[]` for none. | page fails |
| `eg` | Egg group names. `[]` shows "—". | page fails |
| `gw` | Growth rate, a key of `meta.exp`. | blank |
| `gr` | Gender: eighths that are female, 0–8; `-1` genderless. | "NaN%" |
| `cr` | Capture rate, 0–255. | "undefined" |
| `hp` | Base friendship. | "—" |
| `hc` | Egg cycles. | "—" |
| `ge` | Genus ("Seed Pokémon"). | blank |
| `ch` | Key of its chain in `chains.json`. | "No evolutions" |
| `lg`, `my`, `bb` | `1` if legendary, mythical, baby. | not marked |
| `g`, `nm` | Generation; names in other languages. Written by Dexter, not read by the app. | — |

Pokémon (`p`):

| Key | Meaning | If left out |
|---|---|---|
| `mv` | `{vg: [[move, method, level, label?], …]}`. Method is a `meta.methods` id. Level matters for method 1 only; `0` there means "on evolving". `label` is a machine's name as shown ("TM24", "HM03") for method 4. **The pack's `vg` must be a key even when the list is empty**: it is how the page finds the game. | page fails |
| `en` | `{version: [[place, method, min level, max level, rate], …]}`. Place and method are free text; rate is a percentage, `0` to show none. **One row per place + method**: the app merges rows on that pair and keeps the first one's numbers, so add rates and widen levels yourself, or put the difference into the method text ("Grass / cave · Night"). `{}` for none. | page fails |
| `it` | `{version: [[item name, percent, item id?], …]}` held in the wild. `{}` for none. | page fails |
| `ev` | EV yield, six numbers in stat order. | page fails |
| `ab` | `[[ability, hidden 0/1], …]`. Must agree with the index row's `a`. | page fails |
| `h`, `w` | Height in decimetres, weight in hectograms. | "NaN" |
| `bx` | Base experience. | "—" |

Method names Dexter itself uses for encounters, if you want the same wording: `Grass / cave`,
`Surf`, `Old rod`, `Good rod`, `Super rod`, `Rock smash`, `Gift`. A method containing "gift" or
"trade" is treated as not catchable.

## `moves.json`

A list of moves.

| Key | Meaning |
|---|---|
| `i`, `n` | Id, name. |
| `t` | Type id. |
| `c` | Category: 1 Status, 2 Physical, 3 Special. |
| `p`, `a` | Power, accuracy; `null` for none / never misses / varies. |
| `pp`, `pr` | PP, priority. Always numbers. |
| `ec` | Chance of the secondary effect in percent, or `null`. |
| `g` | Generation (see above). |
| `tg` | Target, free text ("Selected Pokémon", "All opponents", "User" …). |
| `e` | Effect in a line. **This is the line every list shows**; if it is empty the row has no description. |
| `f` | The in-game description. Shown on the move's page as "In-game". |
| `fl` | Flags, a bit set, bit 0 first: contact, sound, punch, bite, pulse, ball/bomb, slicing, wind, powder, dance, charge, recharge, defrost, bypasses Substitute, blocked by Protect, reflectable, snatchable, copied by Mirror Move, blocked by Gravity, heals. Optional. |
| `k` | Effect kinds, a bit set: multi-hit, drain, recoil, flinch, high crit. Optional. |
| `cr`, `sc` | Critical-hit ratio and stat changes, for the damage calculator only (shapes: see Dexter's `build_data.py`). Optional; not verified beyond that. |

## `chains.json`

`{key: node}`; a node is `{s, c?, e?}`: species id, how it evolved from its parent (free text; the
root has none), and the nodes it evolves into. A species finds its chain through `ch` in its shard.

- `s` is a **species**, drawn as that species' default Pokémon. An evolution into or from another
  form cannot be drawn as that form: say it in `c` ("Use Thunder Stone … (into Alolan Raichu)").
- A species must be in one chain only.
- Dexter gives every species a chain, a single node when it does not evolve; a chain is only shown
  when its root has `e`.
- Wording Dexter uses: `Level 16`, `Level up with high friendship`, `Use Fire Stone`, `Trade`,
  `Trade holding X`, `Level up knowing X`, `… during the day`, alternatives joined with ` or `.

## `learn.json` and `l<vg>.json`

Both answer "who learns this move". They must agree with the `mv` lists.

- `learn.json`: `{move: [[Pokémon, generation bits], …]}`. Bit `gen - 1` set means "learns it in a
  game of that generation": in a pack, always exactly `1 << (gen - 1)` (128 for Gen 8).
- `l<vg>.json`: `{move: [methods, runs, methods, runs, …]}`. `methods` is a bit set (1 level-up,
  2 egg, 4 tutor, 8 machine: bit = method id − 1); `runs` lists the Pokémon with exactly those
  methods as **positions in `index.json`**: `[gap, extra, gap, extra, …]`, each pair meaning "skip
  `gap` rows after the previous run, then `1 + extra` rows in a row". Build it last, from the final
  order of `index.json`.

## `avail.json`

Six keys, all required (if one is missing the app drops the whole file). Lists are sorted ids packed
as inclusive runs: `[from, to, from, to, …]`.

| Key | Shape | Meaning |
|---|---|---|
| `in` | `{vg: runs}` | Pokémon that exist in the game: every id in `index.json`. |
| `wild` | `{version: runs}` | Pokémon with any encounter row. |
| `gift` | `{version: runs}` | The subset of `wild` that is only ever handed over. |
| `lg`, `my`, `bb` | runs | **Species** ids: legendary, mythical, baby. |

## `breed.json`

`{"g": {egg group id: name}, "s": {species: [[egg group ids], gender rate]}}`. Keep PokéAPI's group
ids: the app knows 13 as Ditto and 15 as "cannot breed". Gender rate as `gr` above. The breeding
rules themselves (who can pass a move on) are the app's, by generation.

## `hm.json`

`{vg: [[HM number, move], …]}`. Used by the team builder to say which HMs a team covers.

## `items.json`

| Key | Meaning |
|---|---|
| `list` | The items (below). |
| `cat` | `{category id: [name, pocket id]}`. Every item's `c` must be here. Keep PokéAPI's ids: the app decides what can be held by category id. |
| `pk` | `{pocket id: name}`. |
| `vgs` | Games with an exact item list (items then need a `v` bit). `[]` in a pack: items go by `g`. |
| `per` | Icons per sheet (400). Not read. |

An item: `i`, `n`, `c` category, `g` generation, `x` icon slot in Dexter's sheets (sheet
`floor(x / 400)`, 20 × 20; `-1` for none), and optionally `$` price, `f` in-game description, `e`
short effect, `l` long effect, `fp` Fling power, `fe` Fling effect, `h` `{vg: [[Pokémon, percent],
…]}` wild holders, `ev` `[[from species, to species], …]` evolutions it is used in.

A machine is an item with `tm`: `[[move, vg]]`. It is shown by its move, and hidden unless the pack's
`vg` is listed. It needs no description.

## Files a pack can leave out

`npcs.json` (tutors, trades, gifts, shops; shape in Dexter's `scripts/npcs/README.md`; ids are
`game × 1000 + n`; not tried in a pack), `text.json` (older wordings; pointless for one game),
`sd.json` (Pokémon → Pokémon Showdown id, for the damage calculator). For the same purpose an ability in `meta.abil` that is a renamed copy of an official one carries `like`, that ability's id.

## Known limits (for pack authors)

- Evolutions between forms can only be described in words (see chains).
- A Pokémon with no cell in Dexter's sprite sheets shows a blank box.
- Regional dex numbers need both `meta.dx` and each species' `dx`; without them only the national
  number shows, and a custom species' number is its id (200001 …).
