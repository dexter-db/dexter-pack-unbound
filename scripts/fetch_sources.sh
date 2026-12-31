#!/usr/bin/env bash
# Fetch the engine source files the pack is built from, at pinned commits, into .sources/ (git-ignored).
#
#   .sources/dpe/   Skeli789/Dynamic-Pokemon-Expansion, branch "Unbound"  (species data)
#   .sources/cfru/  Skeli789/Complete-Fire-Red-Upgrade, branch "master"   (moves, abilities, constants)
#
# Only text files are kept; nothing fetched here is ever executed. The three hand-maintained files from
# ydarissep/Unbound-Pokedex are committed under sources/ydarissep/ instead (see sources/README.md).
# To move to newer commits: change the SHAs below, run this, rebuild, and read the build's report.
set -euo pipefail

DPE_REPO=Skeli789/Dynamic-Pokemon-Expansion
DPE_SHA=fe058e0e3ac23cf968cf950de43332135bc1549d   # branch Unbound, 2022-11-08
CFRU_REPO=Skeli789/Complete-Fire-Red-Upgrade
CFRU_SHA=b637a27898b14e25dd24d0f69a3e302f0069deb8  # branch master, 2025-01-24

cd "$(dirname "$0")/.."
OUT=.sources

fetch() {  # fetch <name> <repo> <sha> <path pattern>...
  local name=$1 repo=$2 sha=$3; shift 3
  local dir="$OUT/$name" top="${repo#*/}-$sha"
  if [ -f "$dir/.sha" ] && [ "$(cat "$dir/.sha")" = "$sha" ]; then
    echo "$name: already at $sha"; return
  fi
  rm -rf "$dir"; mkdir -p "$dir"
  local tmp; tmp=$(mktemp)
  echo "$name: downloading $repo@$sha"
  curl -fsSL "https://codeload.github.com/$repo/tar.gz/$sha" -o "$tmp"
  local pats=(); for p in "$@"; do pats+=("$top/$p"); done
  tar -xzf "$tmp" -C "$dir" --strip-components=1 --no-same-owner --no-same-permissions --wildcards "${pats[@]}"
  rm -f "$tmp"
  find "$dir" -type f -exec chmod 0644 {} +
  echo "$sha" > "$dir/.sha"
}

fetch dpe "$DPE_REPO" "$DPE_SHA" \
  'LICENSE' 'README.md' 'include/*.h' 'strings/*.string' 'charmap.tbl' \
  'src/Base_Stats.c' 'src/Learnsets.c' 'src/TM_Tutor_Tables.c' 'src/Evolution Table.c' 'src/Egg_Moves.c' \
  'src/Pokedex_Data_Table.c' 'src/Pokedex_Orders.c' \
  'src/tm_compatibility/*.txt' 'src/tutor_compatibility/*.txt'

fetch cfru "$CFRU_REPO" "$CFRU_SHA" \
  'README.md' 'charmap.tbl' 'src/config.h' 'src/ability_util.c' 'include/constants/*.h' \
  'src/Tables/battle_moves.c' 'src/Tables/type_tables.h' 'src/Tables/item_tables.c' 'src/Tables/pokemon_tables.c' \
  'src/Tables/wild_encounter_tables.c' 'src/Tables/experience_tables.c' \
  'strings/attack_name_table.string' 'strings/attack_descriptions.string' \
  'strings/ability_name_table.string' 'strings/ability_descriptions.string' 'strings/type_names.string' \
  'strings/z_move_names.string' \
  'assembly/data/move_tables.json' 'assembly/data/ability_tables.json' 'assembly/data/species_tables.json' \
  'assembly/data/item_tables.s' 'assembly/data/type_tables.s' \
  'assembly/data/attack_description_table.s' 'assembly/data/ability_description_table.s' 'assembly/data/z_move_name_table.s'

echo "sources are in $OUT/"
