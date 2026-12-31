#!/usr/bin/env python3
"""Build the Dexter data pack for Pokémon Unbound.

    scripts/fetch_sources.sh                      # engine sources at pinned commits -> .sources/
    python3 -I scripts/build_pack.py [--dexter ../Dexter/site/data] [--unpacked]

Reads (and only parses, never runs) the engine sources in .sources/, the three hand-maintained files in
sources/ydarissep/, and Dexter's own built data (for PokéAPI ids, names, sprite slots and the text the
engine sources do not carry). Writes dist/unbound.dexpack: gzip of one JSON object, see docs/FORMAT.md.

Everything it could not map is printed at the end, so gaps are visible.
Standard library only.
"""
import argparse, collections, datetime, gzip, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
ap.add_argument('--dexter', default=os.path.join(ROOT, '..', 'Dexter', 'site', 'data'), help="Dexter's built site/data folder")
ap.add_argument('--sources', default=os.path.join(ROOT, '.sources'), help='folder written by fetch_sources.sh')
ap.add_argument('--out', default=os.path.join(ROOT, 'dist'), help='output folder')
ap.add_argument('--unpacked', action='store_true', help='also write each file under <out>/unbound/ for inspection')
ap.add_argument('--built', help='build date to stamp (default: today)')
args = ap.parse_args()

# ---------------------------------------------------------------- the pack
PACK_ID, PACK_NAME, PACK_SHORT = 'unbound', 'Pokémon Unbound', 'Unb'
VG = 1001          # the pack's version group id; its one version has the same id
GEN = 8            # battle rules, type chart and stat formula it follows
CUSTOM_FROM = 200001  # ids for things PokéAPI doesn't have
# The engine is public, the game's own configuration is not. These are the compile-time switches the
# community dex (ydarissep/Unbound-Pokedex) assumes for Unbound; they decide a few moves' power, accuracy,
# effect chance and text. Everything else comes from CFRU's src/config.h as published.
DEFINE = {'UNBOUND', 'FROSTBITE'}
UNDEFINE = {'GEN_6_POWER_NERFS', 'BUFFED_LEECH_LIFE', 'DARK_VOID_ACC_NERF', 'ACTUAL_PLA_MOVE_POWERS'}
# CFRU teaches Draco Meteor to every Dragon type through the tutor, whatever the compatibility file says
# (the community dex does the same).
DRAGON_TUTOR = 'MOVE_DRACOMETEOR'
# Encounter tables whose map the hand-maintained file could not name. Left out, as the community dex does.
INCLUDE_UNNAMED_MAPS = False
VERSION = 'sources 2025-01'  # the hack's version isn't known from the sources (see CREDITS.md for the exact commits); shown beside the name, so short

S = args.sources
DPE, CFRU, YDA = os.path.join(S, 'dpe'), os.path.join(S, 'cfru'), os.path.join(ROOT, 'sources', 'ydarissep')
if not os.path.exists(os.path.join(DPE, 'src', 'Base_Stats.c')):
    sys.exit('No sources in %s: run scripts/fetch_sources.sh first' % S)
if not os.path.exists(os.path.join(args.dexter, 'index.json')):
    sys.exit("Dexter's data not found at %s: pass --dexter <path to site/data>" % args.dexter)

REPORT = collections.OrderedDict()
def note(section, item):
    REPORT.setdefault(section, []).append(item)

def read(*p):
    with open(os.path.join(*p), encoding='utf-8', errors='replace') as f:
        return f.read()
def sha(d):
    return read(d, '.sha').strip()
def dex(name):
    with open(os.path.join(args.dexter, name + '.json'), encoding='utf-8') as f:
        return json.load(f)
def nk(s):
    """Name key: lower-case letters and digits only (é -> e)."""
    return re.sub(r'[^a-z0-9]', '', s.lower().replace('é', 'e'))
def plain(t):
    """A string as the pack carries it: one line, no markup."""
    t = t.replace('\\n', ' ').replace('\\p', ' ').replace('\\l', ' ')
    t = re.sub(r'\s+', ' ', t).strip()
    return t.replace('<', '‹').replace('>', '›')
def runs(ids):
    out = []
    for i in sorted(set(ids)):
        if out and i == out[-1] + 1: out[-1] = i
        else: out += [i, i]
    return out
def gap_runs(nums):
    out, prev, s, k = [], -1, sorted(nums), 0
    while k < len(s):
        j = k
        while j + 1 < len(s) and s[j + 1] == s[j] + 1: j += 1
        out += [s[k] - prev - 1, j - k]
        prev, k = s[j], j + 1
    return out

# ---------------------------------------------------------------- C-ish source reading
def uncomment(t):
    t = re.sub(r'/\*.*?\*/', '', t, flags=re.S)
    return re.sub(r'//[^\n]*', '', t)

CONFIG = set(re.findall(r'^#define[ \t]+(\w+)[ \t]*(?://.*)?$', read(CFRU, 'src', 'config.h'), re.M))
DEFINED = (CONFIG | DEFINE) - UNDEFINE
CONSTS = set()  # every constant name seen, so "#ifdef SPECIES_X" works

def preprocess(t, what):
    """Resolve #ifdef / #ifndef / #if defined ... / #else / #endif against DEFINED. Comments must be gone."""
    out, stack = [], []  # stack of [taking, parent taking]
    for line in t.split('\n'):
        s = line.strip()
        m = re.match(r'#\s*(ifdef|ifndef|if|elif|else|endif)\b\s*(.*)', s)
        if not m:
            if all(x[0] for x in stack): out.append(line)
            continue
        d, rest = m.group(1), m.group(2).strip()
        if d in ('ifdef', 'ifndef'):
            on = (rest.split()[0] in DEFINED or rest.split()[0] in CONSTS) == (d == 'ifdef')
            stack.append([on])
        elif d == 'if':
            names = re.findall(r'defined\s*\(?\s*(\w+)', rest)
            if names and re.fullmatch(r'[\s()&]*(defined\s*\(?\s*\w+\s*\)?[\s()&]*)+', rest):
                on = all(n in DEFINED or n in CONSTS for n in names)
            else:
                on = True
                note('Preprocessor conditions not understood (taken as true)', f'{what}: #if {rest}')
            stack.append([on])
        elif d in ('else', 'elif'):
            if stack: stack[-1][0] = not stack[-1][0]
        elif d == 'endif':
            if stack: stack.pop()
    return '\n'.join(out)

def defines(path, prefix):
    """#define PREFIX_NAME <number or another constant>  ->  {name: int}, in file order."""
    out = collections.OrderedDict()
    for name, val in re.findall(r'^[ \t]*#define[ \t]+(%s\w+)[ \t]+(\S+)' % prefix, preprocess(uncomment(read(path)), path), re.M):
        try:
            out[name] = int(val, 0)
        except ValueError:
            if val in out: out[name] = out[val]
    CONSTS.update(out)
    return out

def blocks(t):
    """Designated initialisers  [KEY] = { .field = value, ... }  ->  [(KEY, {field: value text})]."""
    out = []
    for m in re.finditer(r'\[\s*(\w+)\s*\]\s*=\s*\{', t):
        depth, k = 1, m.end()
        while depth and k < len(t):
            depth += {'{': 1, '}': -1}.get(t[k], 0); k += 1
        body = t[m.end():k - 1]
        out.append((m.group(1), dict((a, b.strip().rstrip(',').strip()) for a, b in re.findall(r'\.(\w+)[ \t]*=[ \t]*([^\n]+)', body))))
    return out

def strings(path):
    """A .string file: '#org @LABEL' then the text on the following line(s)  ->  [(label, text)], in order."""
    t = preprocess(re.sub(r'^//.*$', '', read(path), flags=re.M), path)
    out = []
    for part in re.split(r'^#org[ \t]+@', t, flags=re.M)[1:]:
        lines = part.split('\n')
        out.append((lines[0].strip(), plain(' '.join(l for l in lines[1:] if l.strip() and not l.startswith('#')))))
    return out

SPECIES = defines(os.path.join(CFRU, 'include', 'constants', 'species.h'), 'SPECIES_')
MOVEC = defines(os.path.join(CFRU, 'include', 'constants', 'moves.h'), 'MOVE_')
ABILC = defines(os.path.join(CFRU, 'include', 'constants', 'abilities.h'), 'ABILITY_')
ITEMC = defines(os.path.join(CFRU, 'include', 'constants', 'items.h'), 'ITEM_')
MOVEC.pop('MOVE_NAME_LENGTH', None)

# ---------------------------------------------------------------- Dexter's data
D_IDX, D_META, D_MOVES, D_SD = dex('index'), dex('meta'), dex('moves'), dex('sd')
D_AVAIL, D_BREED = dex('avail'), dex('breed')
try: D_ITEMS = dex('items')
except OSError: D_ITEMS = None
try: D_TEXT = dex('text')
except OSError: D_TEXT = {'m': {}, 'a': {}}
D_BY = {e['i']: e for e in D_IDX}
D_P, D_S = {}, {}
k = 0
while os.path.exists(os.path.join(args.dexter, f'p{k}.json')):
    d = dex(f'p{k}')
    D_P.update((int(a), b) for a, b in d['p'].items()); D_S.update((int(a), b) for a, b in d['s'].items())
    k += 1
TYPE_ID = {nk(v): int(k) for k, v in D_META['types'].items()}
FRLG_ORDER = next(v['o'] for v in D_META['vgs'] if v['i'] == 7)
def frlg_text(kind, x):
    """Dexter's wording of a move or ability as FireRed / LeafGreen had it (what the hack shows for text it
    does not redefine), else the newest wording."""
    rs = D_TEXT.get(kind, {}).get(str(x['i']))
    if rs:
        t = rs[0][1]
        for o, s in rs:
            if o <= FRLG_ORDER: t = s
        return t
    return x.get('f', '')
def unrun(r):
    return {i for a, b in zip(r[::2], r[1::2]) for i in range(a, b + 1)}

# ---------------------------------------------------------------- stable ids for custom things
IDS_PATH = os.path.join(ROOT, 'ids.json')
IDS = json.load(open(IDS_PATH, encoding='utf-8')) if os.path.exists(IDS_PATH) else {}
ids_before = len(IDS)
def custom_id(name):
    if name not in IDS:
        IDS[name] = max(list(IDS.values()) + [CUSTOM_FROM - 1]) + 1
    return IDS[name]

# ---------------------------------------------------------------- moves
d_move_by = collections.defaultdict(list)
for m in D_MOVES: d_move_by[nk(m['n'])].append(m)
MOVE_ALIAS = {'MOVE_VICEGRIP': 'visegrip'}
move_names = {}  # constant -> in-game name; the name table is in move-id order
name_rows = [(l, t) for l, t in strings(os.path.join(CFRU, 'strings', 'attack_name_table.string')) if l.startswith('NAME_')]
name_by = {nk(l[5:].replace('_LONG', '')): t for l, t in name_rows}
by_num = {v: k for k, v in reversed(list(MOVEC.items()))}  # first constant with each number
for c in MOVEC:  # the name table's labels are the constants with underscores; Z-Moves and Max Moves have one name for both halves
    b = c[5:]
    t = name_by.get(nk(b)) or (name_by.get(nk(b[:-2])) if re.search(r'_[PS]$', b) else None)
    if t: move_names[c] = t
first_z = min((v for c, v in MOVEC.items() if re.search(r'_[PS]$', c)), default=0)
for n, (lab, txt) in enumerate(name_rows):  # before the Z-Moves the table is in move-id order, which covers labels that differ from the constant
    if n < first_z and n in by_num and by_num[n] not in move_names: move_names[by_num[n]] = txt
# descriptions: the pointer table is in move-id order too; a hex pointer is the base game's own text
desc_text = dict(strings(os.path.join(CFRU, 'strings', 'attack_descriptions.string')))
desc_ptr = re.findall(r'^\.word\s+(\S+)', read(CFRU, 'assembly', 'data', 'attack_description_table.s'), re.M)
move_desc = {}
for n, p in enumerate(desc_ptr):
    if n in by_num and p in desc_text: move_desc[by_num[n]] = desc_text[p]

bm = preprocess(uncomment(read(CFRU, 'src', 'Tables', 'battle_moves.c')), 'battle_moves.c')
bm = bm[:bm.index('gDynamaxMovePowers')] if 'gDynamaxMovePowers' in bm else bm
TARGET = {'MOVE_TARGET_SELECTED': 'Selected Pokémon', 'MOVE_TARGET_DEPENDS': 'Specific move', 'MOVE_TARGET_USER_OR_PARTNER': 'User or ally',
          'MOVE_TARGET_RANDOM': 'Random opponent', 'MOVE_TARGET_BOTH': 'All opponents', 'MOVE_TARGET_USER': 'User',
          'MOVE_TARGET_FOES_AND_ALLY': 'All other Pokémon', 'MOVE_TARGET_OPPONENTS_FIELD': 'Opponent’s field', 'MOVE_TARGET_ALL': 'All Pokémon',
          'MOVE_TARGET_PARTNER': 'Ally', 'MOVE_TARGET_USER_OR_SELECTED': 'User or ally'}
SPLIT = {'SPLIT_STATUS': 1, 'SPLIT_PHYSICAL': 2, 'SPLIT_SPECIAL': 3}
def num(v, d=0):
    m = re.match(r'-?(0x[0-9A-Fa-f]+|\d+)', v or '')
    return int(m.group(0), 0) if m else d
def type_of(c):
    return TYPE_ID.get(nk(c.replace('TYPE_', '').replace('FIGHT', 'FIGHTING').replace('FIGHTINGING', 'FIGHTING')))

MOVE_ID, moves_out, seen_move_ids = {}, [], set()
for const, f in blocks(bm):
    if const == 'MOVE_NONE' or const not in MOVEC or const in MOVE_ID or not f:
        continue
    base = const[5:]
    key = MOVE_ALIAS.get(const, nk(base))
    cat = SPLIT.get(f.get('split', ''), 1)
    cands, half = d_move_by.get(key, []), None
    if not cands and re.search(r'_[PS]$', base):  # Z-Moves and Max Moves come as a physical and a special entry
        cands, half = d_move_by.get(nk(base[:-2]), []), base[-1]
    dm = None
    if len(cands) > 1:
        dm = next((c for c in cands if c['c'] == cat), cands[0])
    elif cands:
        dm = cands[0]
        if half == 'S' and dm['i'] in seen_move_ids:  # Dexter has one entry for the pair: the physical one stands for both
            MOVE_ID[const] = dm['i']
            continue
    elif re.search(r'_S$', base) and const[:-1] + 'P' in MOVE_ID:  # a custom pair: likewise
        MOVE_ID[const] = MOVE_ID[const[:-1] + 'P']
        continue
    d_ec = (dm.get('ec') or None) if dm else None
    power, acc, ec, pr = num(f.get('power')), num(f.get('accuracy')), num(f.get('secondaryEffectChance')), num(f.get('priority'))
    if pr >= 128: pr -= 256
    text = move_desc.get(const)
    mo = {'i': dm['i'] if dm else custom_id(const),
          'n': dm['n'] if dm else (move_names.get(const) or base.replace('_', ' ').title()),
          't': type_of(f.get('type', '')), 'c': cat, 'p': power if power > 1 else None, 'a': acc or None, 'pp': num(f.get('pp')), 'pr': pr,
          'ec': ec or d_ec, 'g': min(dm['g'], GEN) if dm else GEN}
    if mo['t'] is None:
        mo['t'] = dm['t'] if dm else 1
        if not dm: note('Custom moves with a type Dexter has no id for (shown as Normal)', f"{const}: {f.get('type')}")
    if dm:
        mo['tg'] = dm['tg']
        mo['f'] = text or frlg_text('m', dm) or dm.get('f', '')
        # Dexter's effect line is PokéAPI's summary of the official move. Kept when the chance in it still holds;
        # otherwise the in-game description stands in, so no stale number is shown.
        mo['e'] = (dm.get('e') or mo['f']) if d_ec == mo['ec'] or not d_ec else mo['f']
        for kk in ('fl', 'k', 'cr', 'sc'):
            if kk in dm: mo[kk] = dm[kk]
        if d_ec != mo['ec'] and d_ec:
            note('Moves whose effect chance differs from the official one (effect line replaced by the in-game text)', f"{mo['n']}: {d_ec} -> {mo['ec']}")
    else:
        mo['tg'] = TARGET.get(f.get('target', ''), '')
        mo['f'] = mo['e'] = text or ''
        fl = 0
        for bit, flag in ((0, 'FLAG_MAKES_CONTACT'), (14, 'FLAG_PROTECT_AFFECTED'), (15, 'FLAG_MAGIC_COAT_AFFECTED'), (16, 'FLAG_SNATCH_AFFECTED'), (17, 'FLAG_MIRROR_MOVE_AFFECTED')):
            if flag in f.get('flags', ''): fl |= 1 << bit
        if fl: mo['fl'] = fl
        if base.startswith('G_MAX_'): mo['n'] = 'G-Max ' + re.sub(r'_[PS]$', '', base[6:]).replace('_', ' ').title()
        note('Custom moves (not in PokéAPI; given ids from ids.json)', f"{const} = {mo['n']}" + ('' if text else ' (no description in the sources)'))
    if mo['i'] in seen_move_ids:
        note('Move constants that map to an id already taken (skipped)', const)
        continue
    seen_move_ids.add(mo['i']); MOVE_ID[const] = mo['i']; moves_out.append(mo)
for const in MOVEC:
    if const not in MOVE_ID and const != 'MOVE_NONE' and not const.endswith('_COUNT') and 'MOVE_INDEX' not in const:
        note('Move constants with no entry in battle_moves.c (left out)', const)
moves_out.sort(key=lambda m: m['i'])
MOVE_NAME = {m['i']: m['n'] for m in moves_out}
tutor_flags = json.load(open(os.path.join(YDA, 'tutor_flags.json'), encoding='utf-8'))

# ---------------------------------------------------------------- abilities
d_abil_by = {nk(a['n']): a for a in D_META['abil']}
ABIL_ALIAS = {'alchemicpower': 'powerofalchemy', 'compoundeyes': 'compoundeyes'}
arows = strings(os.path.join(CFRU, 'strings', 'ability_name_table.string'))
abil_names = [t for l, t in arows if l.startswith('NAME_')]        # in ability-id order
extra_names = {l[len('gText_AbilityName_'):]: t for l, t in arows if l.startswith('gText_AbilityName_')}
adesc = dict(strings(os.path.join(CFRU, 'strings', 'ability_descriptions.string')))
aptr = re.findall(r'^\.word\s+(\S+)', read(CFRU, 'assembly', 'data', 'ability_description_table.s'), re.M)
abil_num = {}
for c, v in ABILC.items():
    if c not in ('ABILITY_NONE', 'ABILITIES_COUNT', 'ABILITY_UNUSED') and v not in abil_num.values() and 0 < v < len(abil_names):
        abil_num[c] = v
ABIL_ID, abil_out, abil_rec = {}, [], {}
def add_ability(const, name, text, like=None):
    """like: the engine ability this one is a renamed copy of (its record), for clones the hack adds."""
    key = nk(name); key = ABIL_ALIAS.get(key, key)
    da = d_abil_by.get(key) or d_abil_by.get(nk(const[8:]))
    if da:
        a = {'i': da['i'], 'n': da['n'], 'g': min(da['g'], GEN), 'e': da.get('e', ''), 'l': da.get('l', ''), 'f': text or frlg_text('a', da) or da.get('f', '')}
    else:
        a = {'i': custom_id(const), 'n': name, 'g': GEN, 'e': text or (like['f'] if like else ''), 'l': '', 'f': text or (like['f'] if like else '')}
        if like:
            # the damage calculator treats it as that ability, when the game describes the two in the same words
            # (Drill Beak shares Merciless's slot but does something else)
            if not text or text == like.get('f'): a['like'] = like['i']
            a['l'] = f"Works like {like['n']}." + (' ' + like['l'] if like.get('l') else '')
            if not text: a['e'] = f"Works like {like['n']}."
        note('Custom abilities (not in PokéAPI; given ids from ids.json)', f"{const} = {name}" + (f" (clone of {like['n']})" if like else ''))
    ABIL_ID[const] = a['i']
    if a['i'] not in abil_rec:
        abil_rec[a['i']] = a; abil_out.append(a)
    return abil_rec[a['i']]
for const, v in abil_num.items():
    name = abil_names[v]
    if not re.search(r'[A-Za-z]', name): continue
    add_ability(const, name, adesc.get(aptr[v]) if v < len(aptr) else None)
# Clones: the engine stores abilities in one byte, so some share a slot and are told apart by species.
# Two sources say which species shows which name: a "//-ABILITY_X" comment beside the field in Base_Stats.c
# (first choice), and duplicate_abilities.json, hand-maintained by the community dex.
extra_by = {nk(k): k for k in extra_names}
DUP_FIX = {'below': 'bellow', 'proud': 'pride'}  # duplicate_abilities.json's spelling -> the engine's
abil_key = {nk(c[8:]): c for c in ABIL_ID}
def clone(new, old):
    """The constant to use for ability `new`, a renamed copy of engine ability `old`; registers it when first seen."""
    key = nk(new[8:]); key = DUP_FIX.get(key, key)
    if key in abil_key: return abil_key[key]
    const = 'ABILITY_' + key.upper()
    label = extra_by.get(key)
    if not label: note('Clone ability names with no string in the engine (name made from the constant)', new)
    add_ability(const, extra_names[label] if label else new[8:].replace('_', ' ').title(),
                adesc.get('gText_AbilityDescription_' + label) if label else None, like=abil_rec[ABIL_ID[old]])
    abil_key[key] = const
    return const
ABIL_SWAP = collections.defaultdict(dict)   # species constant -> {engine ability constant: shown ability constant}  (the JSON)
ABIL_FIELD = collections.defaultdict(dict)  # species constant -> {field: shown ability constant}  (the source comments)
cur = None
for line in read(DPE, 'src', 'Base_Stats.c').split('\n'):
    m = re.search(r'\[\s*(SPECIES_\w+)\s*\]', line)
    if m: cur = m.group(1)
    m = re.search(r'\.(ability1|ability2|hiddenAbility)\s*=\s*(ABILITY_\w+)\s*,\s*//\s*-\s*(ABILITY_\w+)', line)
    if m and cur and m.group(2) in ABIL_ID: ABIL_FIELD[cur][m.group(1)] = clone(m.group(3), m.group(2))
dup = json.load(open(os.path.join(YDA, 'duplicate_abilities.json'), encoding='utf-8'))
for old, news in dup.items():
    for new, sps in news.items():
        if old not in ABIL_ID:
            note('duplicate_abilities.json rules naming an unknown ability (ignored)', f'{old} -> {new}'); continue
        c = clone(new, old)
        for sp in sps: ABIL_SWAP[sp][old] = c

# ---------------------------------------------------------------- species -> Dexter Pokémon
sd_by = collections.defaultdict(list)
for pid, key in D_SD.items(): sd_by[key].append(int(pid))
def sd_pick(key):
    c = sorted(sd_by.get(key, []), key=lambda p: (D_BY[p].get('d') == 0, p))
    return c[0] if c else None
# Constant suffixes -> Showdown's spelling (Dexter's sd.json gives each Pokémon's Showdown id).
SUFFIX = [('_MEGA_X', 'megax'), ('_MEGA_Y', 'megay'), ('_MEGA', 'mega'), ('_GIGA', 'gmax'), ('_A', 'alola'), ('_G', 'galar'), ('_H', 'hisui')]
EXACT = {'BASCULIN_RED': 'basculin', 'BASCULIN_BLUE': 'basculinbluestriped', 'BASCULIN_H': 'basculinwhitestriped', 'MEOWSTIC_FEMALE': 'meowsticf',
         'INDEEDEE_FEMALE': 'indeedeef', 'ASHGRENINJA': 'greninjaash', 'LYCANROC_N': 'lycanrocmidnight', 'WISHIWASHI_S': 'wishiwashischool',
         'ORICORIO_Y': 'oricoriopompom', 'ORICORIO_P': 'oricoriopau', 'ORICORIO_S': 'oricoriosensu', 'MAGEARNA_P': 'magearnaoriginal',
         'PIKACHU_CAP_ORIGINAL': 'pikachuoriginal', 'PIKACHU_CAP_HOENN': 'pikachuhoenn', 'PIKACHU_CAP_SINNOH': 'pikachusinnoh',
         'PIKACHU_CAP_UNOVA': 'pikachuunova', 'PIKACHU_CAP_KALOS': 'pikachukalos', 'PIKACHU_CAP_ALOLA': 'pikachualola', 'PIKACHU_CAP_PARTNER': 'pikachupartner',
         'URSHIFU_SINGLE': 'urshifu', 'URSHIFU_RAPID': 'urshifurapidstrike', 'URSHIFU_SINGLE_GIGA': 'urshifugmax', 'URSHIFU_RAPID_GIGA': 'urshifurapidstrikegmax',
         'CALYREX_ICE_RIDER': 'calyrexice', 'CALYREX_SHADOW_RIDER': 'calyrexshadow', 'DARMANITAN_G_ZEN': 'darmanitangalarzen', 'BASCULEGION_M': 'basculegion',
         'TOXTRICITY_LOW_KEY_GIGA': 'toxtricitylowkeygmax', 'ALCREMIE_STRAWBERRY': 'alcremie', 'MINIOR_SHIELD': 'miniormeteor', 'MINIOR': 'miniormeteor',
         'PUMPKABOO_XL': 'pumpkaboosuper', 'PUMPKABOO_L': 'pumpkaboolarge', 'GOURGEIST_XL': 'gourgeistsuper', 'GOURGEIST_L': 'gourgeistlarge'}
# Forms the engine numbers separately but Dexter (PokéAPI) keeps as one Pokémon: folded into the base Pokémon.
# The build reports any of these whose types, stats or abilities differ from the base they are folded into.
FOLD = [r'UNOWN_\w+', r'BURMY_\w+', r'(SHELLOS|GASTRODON)_EAST', r'(DEERLING|SAWSBUCK)_\w+', r'(FLABEBE|FLORGES)_\w+', r'FLOETTE_(BLUE|ORANGE|YELLOW|WHITE)',
        r'FURFROU_\w+', r'VIVILLON_\w+', r'ALCREMIE_(?!GIGA|STRAWBERRY)\w+', r'EXEGGCUTE_A|CUBONE_A|KOFFING_G|MIME_JR_G', r'CHERRIM_SUN', r'XERNEAS_NATURAL', r'PICHU_SPIKY', r'PIKACHU_(SURFING|FLYING)',
        r'(SINISTEA|POLTEAGEIST)_CHIPPED', r'(UNFEZANT|FRILLISH|JELLICENT|HIPPOPOTAS|HIPPOWDON)_F', r'PYROAR_FEMALE', r'GENESECT_\w+', r'ZYGARDE_(CELL|CORE)',
        r'ARCEUS_\w+', r'SILVALLY_\w+', r'MINIOR_(RED|BLUE|ORANGE|YELLOW|INDIGO|GREEN|VIOLET)', r'(PUMPKABOO|GOURGEIST)_M']
FOLD_TO = {'MINIOR_RED': 'minior', 'MINIOR_BLUE': 'minior', 'MINIOR_ORANGE': 'minior', 'MINIOR_YELLOW': 'minior', 'MINIOR_INDIGO': 'minior',
           'MINIOR_GREEN': 'minior', 'MINIOR_VIOLET': 'minior'}
FOLD_BASE = {'ALCREMIE': 'SPECIES_ALCREMIE_STRAWBERRY'}  # where the base form's constant is not the bare species name
SKIP = {'NONE', 'EGG', 'MANAPHY_EGG', 'MISSINGNO'}
species_name = {l[5:]: t for l, t in strings(os.path.join(DPE, 'strings', 'Pokemon_Name_Table.string')) if l.startswith('NAME_')}
species_name['SHADOW_WARRIOR'] = 'Shadow Warrior'  # the in-game name box holds 10 letters ("Warrior")

base_stats = {}
for const, f in blocks(uncomment(read(DPE, 'src', 'Base_Stats.c'))):
    if const in SPECIES and f and const not in base_stats: base_stats[const] = f
STAT_F = ('baseHP', 'baseAttack', 'baseDefense', 'baseSpAttack', 'baseSpDefense', 'baseSpeed')
def stat_list(f): return [num(f.get(x)) for x in STAT_F]

PID, FOLDED, primary = {}, {}, {}  # constant -> Pokémon id; folded constant -> base constant; Pokémon id -> the constant it is built from
custom_species = []
for const in SPECIES:
    b = const[8:]
    if b in SKIP or const.startswith('SPECIES_UNUSED') or const not in base_stats or not any(stat_list(base_stats[const])):
        if b not in SKIP and const in SPECIES and not const.startswith('NUM_'):
            note('Species constants with no base stats (left out)', const)
        continue
    fold = next((p for p in FOLD if re.fullmatch(p, b)), None)
    if fold:
        key = FOLD_TO.get(b)
        parts = b.split('_')
        basec = next(('SPECIES_' + '_'.join(parts[:k]) for k in range(len(parts) - 1, 0, -1) if 'SPECIES_' + '_'.join(parts[:k]) in SPECIES), FOLD_BASE.get(parts[0]))
        pid = sd_pick(key) if key else None
        FOLDED[const] = (basec, pid)
        continue
    key = EXACT.get(b)
    if not key:
        key = nk(b)
        if key not in sd_by:
            for suf, to in SUFFIX:
                if b.endswith(suf):
                    key = nk(b[:-len(suf)]) + to; break
    pid = sd_pick(key)
    if pid is None or pid in primary:
        if pid in primary: note('Species constants that map to a Pokémon already taken (given a custom id)', f'{const} (same as {primary[pid]})')
        pid = custom_id(const); custom_species.append(const)
    PID[const] = pid; primary[pid] = const
# Pumpkaboo / Gourgeist: the engine's plain constant is the small size; PokéAPI's default is the average one.
for sp_, dpid in (('PUMPKABOO', 710), ('GOURGEIST', 711)):
    c, m = 'SPECIES_' + sp_, 'SPECIES_' + sp_ + '_M'
    if c in PID and m in FOLDED and m in base_stats:
        small = sd_pick(sp_.lower() + 'small')
        if stat_list(base_stats[m]) == D_BY[dpid]['b'] or stat_list(base_stats[c])[0] < stat_list(base_stats[m])[0]:
            del primary[PID[c]], FOLDED[m]
            PID[c], PID[m] = small, dpid
            primary[small], primary[dpid] = c, m
for const, (basec, pid) in list(FOLDED.items()):
    if pid is not None and pid not in primary:   # a folded group with a Pokémon of its own in Dexter (Minior's core)
        PID[const] = pid; primary[pid] = const; del FOLDED[const]
    elif pid is not None:
        PID[const] = pid
    elif basec in PID:
        PID[const] = PID[basec]
    else:
        note('Folded forms whose base is missing (left out)', const); del FOLDED[const]

def abil_list(const):
    f, swap, out = base_stats[const], ABIL_SWAP.get(const, {}), []
    for fld, hid in (('ability1', 0), ('ability2', 0), ('hiddenAbility', 1)):
        a = f.get(fld, 'ABILITY_NONE')
        a = ABIL_FIELD.get(const, {}).get(fld) or swap.get(a, a)
        if a in ('ABILITY_NONE', '0') or a not in ABIL_ID:
            if a not in ('ABILITY_NONE', '0', ''): note('Abilities on a species that are not in the ability table (dropped)', f'{const}: {a}')
            continue
        if not hid and any(x[0] == ABIL_ID[a] and not x[1] for x in out): continue
        out.append([ABIL_ID[a], hid])
    return out
def type_list(f):
    t = [type_of(f.get('type1', '')), type_of(f.get('type2', ''))]
    t = [x for x in t if x]
    return t[:1] if len(t) == 2 and t[0] == t[1] else t
for sp, rules in ABIL_SWAP.items():
    if sp not in base_stats: note('duplicate_abilities.json species not in the game data (ignored)', sp); continue
    have = {base_stats[sp].get(x) for x in ('ability1', 'ability2', 'hiddenAbility')}
    for old in rules:
        if old not in have and rules[old] not in ABIL_FIELD.get(sp, {}).values():
            note('duplicate_abilities.json rules that match nothing (the species does not have that ability)', f'{sp}: {old} -> {rules[old]}')
        for fld, shown in ABIL_FIELD.get(sp, {}).items():
            if base_stats[sp].get(fld) == old and shown != rules[old]:
                note('Ability names where Base_Stats.c and duplicate_abilities.json disagree (Base_Stats.c used)', f'{sp}: {shown} vs {rules[old]}')
for const, (basec, _) in FOLDED.items():
    p = primary[PID[const]]
    if p != const and (type_list(base_stats[const]) != type_list(base_stats[p]) or stat_list(base_stats[const]) != stat_list(base_stats[p]) or abil_list(const) != abil_list(p)):
        what = [w for w, fn in (('types', type_list), ('stats', stat_list)) if fn(base_stats[const]) != fn(base_stats[p])] + (['abilities'] if abil_list(const) != abil_list(p) else [])
        note('Folded forms that differ from the Pokémon they are folded into', f"{const} -> {p}: {', '.join(what)}")

# ---------------------------------------------------------------- learnsets
ls = preprocess(uncomment(read(DPE, 'src', 'Learnsets.c')).replace('#ifdef EXPAND_LEARNSETS', ''), 'Learnsets.c')
lsets = {}
for name, body in re.findall(r'struct\s+LevelUpMove\s+(\w+)\s*\[\]\s*=\s*\{(.*?)\};', ls, re.S):
    lsets[name] = [(int(l), m) for l, m in re.findall(r'LEVEL_UP_MOVE\(\s*(\d+)\s*,\s*(MOVE_\w+)\s*\)', body)]
ls_ptr = dict(re.findall(r'\[\s*(SPECIES_\w+)\s*\]\s*=\s*(\w+)\s*,', ls[ls.index('gLevelUpLearnsets'):]))
tt = uncomment(read(DPE, 'src', 'TM_Tutor_Tables.c'))
def move_array(name):
    m = re.search(name + r'\s*\[[^\]]*\]\s*=\s*\{(.*?)\};', tt, re.S)
    return re.findall(r'MOVE_\w+', m.group(1))
TMHM, TUTOR = move_array('gTMHMMoves'), move_array('gMoveTutorMoves')
def compat(folder, count):
    out = {}
    for fn in os.listdir(os.path.join(DPE, 'src', folder)):
        m = re.match(r'(\d+) - .*\.txt$', fn)
        if m and 1 <= int(m.group(1)) <= count:
            out[int(m.group(1))] = (fn, ['SPECIES_' + l.strip() for l in read(DPE, 'src', folder, fn).split('\n')[1:] if l.strip()],
                                    read(DPE, 'src', folder, fn).split('\n')[0].strip())
    return out
tm_files, tutor_files = compat('tm_compatibility', len(TMHM)), compat('tutor_compatibility', len(TUTOR))
N_HM = sum(1 for v in tm_files.values() if re.search(r'HM\d+', v[2].upper())) or 8
N_TM = len(TMHM) - N_HM
def tm_label(n): return f'TM{n:02d}' if n <= N_TM else f'HM{n - N_TM:02d}'
tm_of, tutor_of = collections.defaultdict(list), collections.defaultdict(list)  # species constant -> [(n, move)]
for n, mv in enumerate(TMHM, 1):
    if n not in tm_files: note('TMs with no compatibility file', f'{tm_label(n)} {mv}'); continue
    head = tm_files[n][2]
    if tm_label(n) not in head.upper().replace(' ', ''): note('TM compatibility files whose heading disagrees with their number', f'{tm_files[n][0]}: "{head}"')
    for sp in tm_files[n][1]: tm_of[sp].append((n, mv))
for n, mv in enumerate(TUTOR, 1):
    if n not in tutor_files: note('Tutor moves with no compatibility file', mv); continue
    for sp in tutor_files[n][1]: tutor_of[sp].append((n, mv))
unknown_sp = sorted({sp for d in (tm_of, tutor_of) for sp in d if sp not in SPECIES})
if unknown_sp: note('Names in TM / tutor compatibility files that are not species constants', ', '.join(unknown_sp))

eg = uncomment(read(DPE, 'src', 'Egg_Moves.c'))
egg_of = {}
for sp, body in re.findall(r'egg_moves\(\s*(\w+)\s*,(.*?)\)', eg[eg.index('gEggMoves'):], re.S):
    egg_of['SPECIES_' + sp] = re.findall(r'MOVE_\w+', body)

# ---------------------------------------------------------------- evolutions
ev = uncomment(read(DPE, 'src', 'Evolution Table.c'))
ev = ev[ev.index('gEvolutionTable'):]
evo = collections.OrderedDict()
for m in re.finditer(r'\[\s*(SPECIES_\w+)\s*\]\s*=\s*\{', ev):
    depth, k = 1, m.end()
    while depth and k < len(ev):
        depth += {'{': 1, '}': -1}.get(ev[k], 0); k += 1
    evo[m.group(1)] = [[x.strip() for x in e.split(',')] for e in re.findall(r'\{([^{}]+)\}', ev[m.end():k - 1])]
MAPSEC = {}
for t in (read(DPE, 'include', 'evolution.h'), preprocess(uncomment(read(CFRU, 'include', 'constants', 'region_map_sections.h')), 'region_map_sections.h')):
    for a in re.findall(r'#define\s+(MAPSEC_\w+)', t): MAPSEC.setdefault(a, a[7:].replace('_', ' ').title().replace('Thundercap Mountain', 'Thundercap Mt.'))

# items by constant (names only; the engine sources have no item table)
d_item_by = {nk(x['n']): x for x in (D_ITEMS['list'] if D_ITEMS else [])}
ITEM_ALIAS = {'PARLYZHEAL': 'paralyzeheal', 'XDEFEND': 'xdefense', 'XSPECIAL': 'xspatk', 'BLACKGLASSES': 'blackglasses', 'NEVERMELTICE': 'nevermeltice',
              'TWISTEDSPOON': 'twistedspoon', 'SILVERPOWDER': 'silverpowder', 'BRIGHTPOWDER': 'brightpowder', 'DEEPSEATOOTH': 'deepseatooth',
              'DEEPSEASCALE': 'deepseascale', 'THUNDERSTONE': 'thunderstone', 'TINYMUSHROOM': 'tinymushroom', 'EXPSHARE': 'expshare', 'UPGRADE': 'upgrade',
              'STICK': 'leek', 'ENERGYPOWDER': 'energypowder', 'KINGSROCK': 'kingsrock', 'SSTICKET': 'ssticket', 'ITEMFINDER': 'dowsingmachine',
              'PPUP': 'ppup', 'PPMAX': 'ppmax', 'XDEFEND2': 'xdefense2'}
def item_rec(const):
    b = nk(const[5:])
    return d_item_by.get(ITEM_ALIAS.get(const[5:].replace('_', ''), b)) or d_item_by.get(b) or (d_item_by.get(b[:-4] + 'feather') if b.endswith('wing') else None)
def item_name(const):
    r = item_rec(const)
    return r['n'] if r else const[5:].replace('_', ' ').title()
def mon_name(const):
    pid = PID.get(const)
    if pid in D_BY: return D_BY[pid]['n']
    return species_name.get(const[8:], const[8:].replace('_', ' ').title())
def move_name(const):
    return MOVE_NAME.get(MOVE_ID.get(const), const[5:].title())
def type_name(const):
    t = type_of(const)
    return D_META['types'][str(t)] if t else const[5:].title()
def evo_text(e, const):
    meth, p, target = e[0], e[1], e[2]
    u = ', '.join(e[3:]) if len(e) > 3 else '0'
    lv = lambda: f'Level {num(p)}'
    if meth == 'EVO_FRIENDSHIP': return 'Level up with high friendship'
    if meth == 'EVO_FRIENDSHIP_DAY': return 'Level up with high friendship during the day'
    if meth == 'EVO_FRIENDSHIP_NIGHT': return 'Level up with high friendship during the night'
    if meth in ('EVO_LEVEL', 'EVO_LEVEL_NINJASK'): return lv()
    if meth == 'EVO_TRADE': return 'Trade'
    if meth == 'EVO_TRADE_ITEM': return 'Trade holding ' + item_name(p)
    if meth == 'EVO_ITEM':
        g = ''
        if p == 'ITEM_DAWN_STONE': g = ' (female)' if u in ('MON_FEMALE', '0xFE', '0xFF') else ' (male)'
        return 'Use ' + item_name(p) + g
    if meth == 'EVO_LEVEL_ATK_GT_DEF': return lv() + ' (Attack higher than Defense)'
    if meth == 'EVO_LEVEL_ATK_EQ_DEF': return lv() + ' (Attack equal to Defense)'
    if meth == 'EVO_LEVEL_ATK_LT_DEF': return lv() + ' (Attack lower than Defense)'
    if meth in ('EVO_LEVEL_SILCOON', 'EVO_LEVEL_CASCOON'): return lv() + ' (which one is fixed per individual)'
    if meth == 'EVO_LEVEL_SHEDINJA': return lv() + ' with an empty party slot (appears beside Ninjask)'
    if meth == 'EVO_BEAUTY': return 'Level up with high Beauty'
    if meth == 'EVO_RAINY_FOGGY_OW': return lv() + ' while raining or foggy'
    if meth == 'EVO_MOVE_TYPE': return 'Level up' + (' with high friendship' if u in ('TRUE', '1') else '') + f' knowing a {type_name(p)}-type move'
    if meth == 'EVO_TYPE_IN_PARTY': return lv() + f' with a {type_name(u)}-type in party'
    if meth == 'EVO_MAP': return 'Level up at ' + MAPSEC.get(p, p)
    if meth == 'EVO_MALE_LEVEL': return lv() + ' (male)'
    if meth == 'EVO_FEMALE_LEVEL': return lv() + ' (female)'
    if meth == 'EVO_LEVEL_NIGHT': return lv() + ' during the night'
    if meth == 'EVO_LEVEL_DAY': return lv() + ' during the day'
    if meth == 'EVO_HOLD_ITEM_NIGHT': return 'Level up holding ' + item_name(p) + ' during the night'
    if meth == 'EVO_HOLD_ITEM_DAY': return 'Level up holding ' + item_name(p) + ' during the day'
    if meth == 'EVO_MOVE': return 'Level up knowing ' + move_name(p)
    if meth == 'EVO_MOVE_MALE': return 'Level up knowing ' + move_name(p) + ' (male)'
    if meth == 'EVO_MOVE_FEMALE': return 'Level up knowing ' + move_name(p) + ' (female)'
    if meth == 'EVO_OTHER_PARTY_MON': return f'Level up with {mon_name(p)} in party'
    if meth == 'EVO_LEVEL_SPECIFIC_TIME_RANGE':
        h = re.findall(r'\d+', u)
        return lv() + (f' between {int(h[0]):02d}:00 and {int(h[1]) - 1:02d}:59' if len(h) == 2 else ' at a set time of day')
    if meth == 'EVO_CRITICAL_HIT': return 'Land 3 critical hits in one battle'
    if meth == 'EVO_NATURE_HIGH': return lv() + ' (Amped natures)'
    if meth == 'EVO_NATURE_LOW': return lv() + ' (Low Key natures)'
    if meth == 'EVO_DAMAGE_LOCATION': return f'Take {num(p)}+ damage in one battle without fainting, then walk to a set place'
    if meth == 'EVO_ITEM_LOCATION': return 'Use ' + item_name(p) + (' while standing in shallow water' if 'SHALLOW_WATER' in u else ' at a set place')
    if meth == 'EVO_LEVEL_HOLD_ITEM': return lv() + ' holding ' + item_name(u)
    if meth == 'EVO_ITEM_HOLD_ITEM': return 'Use ' + item_name(p) + ' holding ' + item_name(u)
    if meth == 'EVO_ITEM_NIGHT': return 'Use ' + item_name(p) + ' during the night'
    if meth == 'EVO_FLAG_SET': return 'Level up after a story event'
    note('Evolution methods with no wording (shown as "Special")', f'{const}: {meth}')
    return 'Special'
NOT_EVO = {'EVO_MEGA', 'EVO_GIGANTAMAX', 'EVO_NONE', '0'}
edges = []  # (from constant, to constant, text)
for const, es in evo.items():
    if const not in PID: continue
    for e in es:
        if len(e) < 3 or e[0] in NOT_EVO or not e[0].startswith('EVO_'): continue
        if e[2] not in PID:
            note('Evolutions into a species that is not in the pack (left out)', f'{const} -> {e[2]}'); continue
        edges.append((const, e[2], evo_text(e, const)))

# ---------------------------------------------------------------- index rows
def d_species(pid):
    return D_BY[pid]['s'] if pid in D_BY else pid
rows = []
for pid, const in primary.items():
    f, d = base_stats[const], D_BY.get(pid)
    ab = abil_list(const)
    e = {'i': pid, 's': d['s'] if d else pid, 'n': d['n'] if d else species_name.get(const[8:], const[8:].replace('_', ' ').title()),
         't': type_list(f) or [1], 'g': min(d['g'], GEN) if d else GEN, 'b': stat_list(f), 'a': [-a if h else a for a, h in ab],
         'x': d['x'] if d else -1}
    if d:
        for kk in ('f', 'd', 'j'):
            if kk in d: e[kk] = d[kk]
    else:
        note('Custom Pokémon (not in PokéAPI; id from ids.json, no sprite)', f"{const} = {e['n']}")
    rows.append((e, const, ab))
rows.sort(key=lambda r: r[0]['i'])
# every species needs exactly one default row
by_species = collections.defaultdict(list)
for r in rows: by_species[r[0]['s']].append(r[0])
for sid, es in by_species.items():
    defaults = [e for e in es if e.get('d') != 0]
    if not defaults:
        es[0].pop('d', None)
        note('Species whose default form is not in the game (another form made the default)', f"{es[0]['n']} (#{sid})")
index = [r[0] for r in rows]
row_of = {e['i']: k for k, e in enumerate(index)}
const_of = {r[0]['i']: r[1] for r in rows}
abil_of = {r[0]['i']: r[2] for r in rows}
default_of = {sid: next(e for e in es if e.get('d') != 0) for sid, es in by_species.items()}

# ---------------------------------------------------------------- move lists per Pokémon
edge_from = collections.defaultdict(list)
for a, b, _ in edges: edge_from[a].append(b)
def family_eggs():
    """Egg moves are listed for the first stage; everything it evolves into gets them too (as the community dex does)."""
    out = {}
    for c, mv in egg_of.items():
        todo, seen = [c], set()
        while todo:
            x = todo.pop()
            if x in seen: continue
            seen.add(x)
            out.setdefault(x, [])
            out[x] += [m for m in mv if m not in out[x]]
            todo += edge_from.get(x, [])
    return out
egg_all = family_eggs()
ptr_first = {}
for c in SPECIES:
    if c in ls_ptr and c in PID and c not in FOLDED: ptr_first.setdefault(ls_ptr[c], c)
def inherit(table, const):
    """TM / tutor / egg lists name base Pokémon only: a form with none takes the list of the Pokémon whose
    level-up learnset it shares, else of its species' default form."""
    if const in table: return table[const]
    src = ptr_first.get(ls_ptr.get(const))
    if src and src != const and src in table: return table[src]
    pid = PID[const]
    dflt = default_of[d_species(pid)]['i'] if d_species(pid) in default_of else None
    if dflt and dflt != pid and const_of[dflt] in table: return table[const_of[dflt]]
    return []
bad_moves = collections.Counter()
def mid(c):
    if c in MOVE_ID: return MOVE_ID[c]
    bad_moves[c] += 1
pmoves, learn = {}, collections.defaultdict(dict)
folded_into = collections.defaultdict(list)
for c in FOLDED: folded_into[PID[c]].append(c)
for e in index:
    pid, const = e['i'], const_of[e['i']]
    out, seen = [], set()
    def add(m, meth, lv=0, label=None):
        i = mid(m)
        if i is None or (i, meth, lv, label) in seen: return
        seen.add((i, meth, lv, label))
        out.append([i, meth, lv] + ([label] if label else []))
    for lv, m in lsets.get(ls_ptr.get(const, ''), []): add(m, 1, lv)
    tms = list(inherit(tm_of, const))
    tus = list(inherit(tutor_of, const))
    for c in folded_into.get(pid, []):  # folded forms can only add (e.g. nothing in practice; kept for safety)
        tms += [x for x in tm_of.get(c, []) if x not in tms]; tus += [x for x in tutor_of.get(c, []) if x not in tus]
    for n, m in tms: add(m, 4, 0, tm_label(n))
    for n, m in tus: add(m, 3)
    if DRAGON_TUTOR in MOVE_ID and TYPE_ID['dragon'] in e['t'] and tus: add(DRAGON_TUTOR, 3)
    for m in inherit(egg_all, const): add(m, 2)
    out.sort(key=lambda x: (x[1], x[2], x[3] if len(x) > 3 else '', MOVE_NAME.get(x[0], '')))
    pmoves[pid] = out
    for x in out: learn[x[0]][pid] = learn[x[0]].get(pid, 0) | (1 << (x[1] - 1))
    if not any(x[1] == 1 for x in out): note('Pokémon with no level-up moves', e['n'])
for c, n in bad_moves.most_common(): note('Moves in learnsets that are not in the move table (dropped)', f'{c} ×{n}')

# ---------------------------------------------------------------- encounters
enc_src = json.load(open(os.path.join(YDA, 'encounters.json'), encoding='utf-8'))
RATES = {'grassAnytime': ('Grass / cave', [20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1]), 'grassDay': ('Grass / cave · Day', [20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1]),
         'grassNight': ('Grass / cave · Night', [20, 20, 10, 10, 10, 10, 5, 5, 4, 4, 1, 1]), 'water': ('Surf', [60, 30, 5, 4, 1]),
         'rockSmash': ('Rock smash', [60, 30, 5, 4, 1])}
FISH = [('Old rod', 70), ('Old rod', 30), ('Good rod', 60), ('Good rod', 20), ('Good rod', 20), ('Super rod', 40), ('Super rod', 40), ('Super rod', 15), ('Super rod', 4), ('Super rod', 1)]
WORDS = {'MT': 'Mt.', 'EXT': 'Exterior', 'ROV': 'Ruins of Void', 'OF': 'of', 'CORP': 'Corp.'}
def place_name(n):
    toks = n.split('_')
    tail = ''
    # a trailing letter or number tells apart several maps of one place
    m = re.fullmatch(r'(.*?)_((?:B?\d+F|F\d+))_(\d+)(_BACK)?', n)
    out = []
    for k, t in enumerate(toks):
        if re.fullmatch(r'B?\d+F', t): out.append(t)
        elif re.fullmatch(r'F(\d+)', t): out.append(t[1:] + 'F')
        elif t in WORDS: out.append(WORDS[t])
        elif k == len(toks) - 1 and re.fullmatch(r'[A-D]', t) and k > 0: tail = f' (area {t})'
        elif k > 0 and re.fullmatch(r'\d+', t) and (re.fullmatch(r'B?\d+F', toks[k - 1]) or toks[k - 1] in ('WORLD', 'STORAGE')): out.append(f'room {t}' if toks[k - 1] != 'WORLD' else t)
        elif re.fullmatch(r'\d+', t): out.append(t)
        else: out.append(t.capitalize())
    return ' '.join(out) + tail
enc = collections.defaultdict(dict)  # pid -> {(place, method): [min, max, rate]}
enc_tables = enc_skipped = enc_rows = 0
unnamed_only = collections.defaultdict(set)
bad_enc_sp, bad_methods = collections.Counter(), collections.Counter()
place_seen = {}
for t in enc_src:
    named = t['mapName'].strip() not in ('Unknown', '')
    place = place_name(t['mapName'].strip()) if named else f"Unnamed map {t['mapGroup']}.{t['mapNum']}"
    if named: place_seen.setdefault(place, t['mapName'])
    if not named and not INCLUDE_UNNAMED_MAPS: enc_skipped += 1
    else: enc_tables += 1
    for meth, v in t['encounters'].items():
        for k, s in enumerate(v['slots']):
            if meth == 'fishing': label, rate = FISH[k] if k < len(FISH) else ('Fishing', 0)
            elif meth in RATES: label, rate = RATES[meth][0], (RATES[meth][1][k] if k < len(RATES[meth][1]) else 0)
            else:
                bad_methods[meth] += 1; continue
            pid = PID.get(s['species'])
            if pid is None:
                bad_enc_sp[s['species']] += 1; continue
            if not named and not INCLUDE_UNNAMED_MAPS:
                unnamed_only[pid].add(f"{t['mapGroup']}.{t['mapNum']}"); continue
            cur = enc[pid].get((place, label))
            if cur: cur[0] = min(cur[0], s['minLevel']); cur[1] = max(cur[1], s['maxLevel']); cur[2] = min(100, cur[2] + rate)
            else: enc[pid][(place, label)] = [int(s['minLevel']), int(s['maxLevel']), rate]
            enc_rows += 1
for c, n in bad_enc_sp.most_common(): note('Species in encounters.json that are not in the pack (dropped)', f'{c} ×{n}')
for c, n in bad_methods.most_common(): note('Encounter methods not understood (dropped)', f'{c} ×{n}')
if enc_skipped:
    only = sorted(D_BY[p]['n'] if p in D_BY else str(p) for p in unnamed_only if p not in enc)
    note('Encounter tables on maps the source could not name (left out)', f'{enc_skipped} tables; Pokémon found only there: ' + (', '.join(only) or 'none'))

# ---------------------------------------------------------------- held items, shards, breed
held_by = collections.defaultdict(dict)  # item id -> {pid: %}
def held(const, pid):
    f = base_stats[const]
    a, b = f.get('item1', 'ITEM_NONE'), f.get('item2', 'ITEM_NONE')
    out = []
    for it, pct in ([(a, 100)] if a == b else [(a, 50), (b, 5)]):
        if it in ('ITEM_NONE', '0', ''): continue
        r = item_rec(it)
        out.append([item_name(it), pct] + ([r['i']] if r else []))
        if r: held_by[r['i']][pid] = pct
        else: note('Held items with no match in Dexter (shown by name only)', f'{const}: {it}')
    return out
GROWTH = {'GROWTH_MEDIUM_FAST': 'medium', 'GROWTH_ERRATIC': 'erratic', 'GROWTH_FLUCTUATING': 'fluctuating', 'GROWTH_MEDIUM_SLOW': 'medium slow',
          'GROWTH_FAST': 'fast', 'GROWTH_SLOW': 'slow'}
EGG = ['NONE', 'MONSTER', 'WATER_1', 'BUG', 'FLYING', 'FIELD', 'FAIRY', 'GRASS', 'HUMAN_LIKE', 'WATER_3', 'MINERAL', 'AMORPHOUS', 'WATER_2', 'DITTO', 'DRAGON', 'UNDISCOVERED']
def gender(v):
    if 'GENDERLESS' in v or v in ('0xFF', '255'): return -1
    m = re.search(r'PERCENT_FEMALE\(\s*([\d.]+)\s*\)', v)
    if m: return round(float(m.group(1)) / 12.5)
    if 'MON_FEMALE' in v: return 8
    if 'MON_MALE' in v: return 0
    return round(num(v) / 254 * 8)
bexp = dict((c, num(v)) for c, v in re.findall(r'\[\s*(SPECIES_\w+)\s*\]\s*=\s*(\d+)', preprocess(uncomment(read(CFRU, 'src', 'Tables', 'experience_tables.c')), 'experience_tables.c').split('gExperienceTables')[0]))

# chains: one tree per family, keyed like Dexter's where the root is a PokéAPI species
sp_edges = collections.OrderedDict()  # (from species, to species) -> [texts]
for a, b, txt in edges:
    pa, pb = PID[a], PID[b]
    sa, sb = d_species(pa), d_species(pb)
    if sa == sb: continue
    da, db = default_of[sa]['i'] == pa, default_of[sb]['i'] == pb
    na, nb = index[row_of[pa]]['n'], index[row_of[pb]]['n']
    if not da and not db: txt += f' ({na} → {nb})'
    elif not da: txt += f' (from {na})'
    elif not db: txt += f' (into {nb})'
    l = sp_edges.setdefault((sa, sb), [])
    if txt not in l: l.append(txt)
kids, parent = collections.defaultdict(list), {}
for (a, b), _ in sp_edges.items():
    if b in parent and parent[b] != a:
        note('Species with two different pre-evolutions (second one left out of the chain)', f"{default_of[b]['n']}"); continue
    parent[b] = a
    if b not in kids[a]: kids[a].append(b)
chains, chain_of = {}, {}
def node(s, key, depth=0):
    chain_of[s] = key
    n = {'s': s}
    if s in parent:
        t = sp_edges[(parent[s], s)]
        lv = [x[len('Level up at '):] for x in t if x.startswith('Level up at ') and '(' not in x]
        if len(lv) > 1: t = ['Level up at ' + ', '.join(lv)] + [x for x in t if not (x.startswith('Level up at ') and '(' not in x)]
        n['c'] = ' or '.join(t)
    if kids.get(s) and depth < 8: n['e'] = [node(k, key, depth + 1) for k in kids[s]]
    return n
used_keys = set()
for s in sorted(by_species):
    if s in parent: continue   # a species that evolves from nothing and into nothing still gets a one-node chain, as in Dexter
    key = D_S[s]['ch'] if s in D_S and D_S[s].get('ch') not in used_keys else s + 100000
    used_keys.add(key)
    chains[key] = node(s, key)

lg_s, my_s, bb_s = unrun(D_AVAIL['lg']), unrun(D_AVAIL['my']), unrun(D_AVAIL['bb'])
SH = D_META.get('shard', 16)
shards = collections.defaultdict(lambda: {'p': {}, 's': {}})
breed_s = {}
for sid, es in sorted(by_species.items()):
    dflt = default_of[sid]
    const, f, ds = const_of[dflt['i']], base_stats[const_of[dflt['i']]], D_S.get(sid, {})
    groups = sorted({EGG.index(x[10:]) for x in (f.get('eggGroup1', ''), f.get('eggGroup2', '')) if x[10:] in EGG and x[10:] != 'NONE'})
    gr = gender(f.get('genderRatio', '0'))
    s = {'g': dflt['g'], 'gr': gr, 'cr': num(f.get('catchRate')), 'hp': num(f.get('friendship')), 'hc': num(f.get('eggCycles')),
         'gw': GROWTH.get(f.get('growthRate', ''), 'medium'), 'eg': [D_BREED['g'][str(g)] for g in groups], 'ge': ds.get('ge', ''),
         'nm': {}, 'dx': [], 'fl': {}, 'lg': int(sid in lg_s), 'my': int(sid in my_s), 'bb': int(sid in bb_s),
         'fm': [e['i'] for e in es]}
    if sid in chain_of: s['ch'] = chain_of[sid]
    shards[(sid - 1) // SH]['s'][sid] = s
    breed_s[sid] = [groups, gr]
    for e in es:
        pid, c = e['i'], const_of[e['i']]
        ff, dp = base_stats[c], D_P.get(pid, {})
        en = sorted([pl, me, *v] for (pl, me), v in enc.get(pid, {}).items())
        it = held(c, pid)
        shards[(sid - 1) // SH]['p'][pid] = {
            'h': dp.get('h'), 'w': dp.get('w'), 'bx': bexp.get(c) or num(ff.get('expYield')) or None,
            'ev': [num(ff.get('evYield_' + x)) for x in ('HP', 'Attack', 'Defense', 'SpAttack', 'SpDefense', 'Speed')],
            'ab': abil_of[pid], 'mv': {str(VG): pmoves[pid]}, 'en': {str(VG): en} if en else {}, 'it': {str(VG): it} if it else {}}

# ---------------------------------------------------------------- items
items_file = None
item_unmatched = []
if D_ITEMS:
    out, seen = [], set()
    tm_move = {tm_label(n): MOVE_ID.get(m) for n, m in enumerate(TMHM, 1)}
    d_tm = {x['n']: x for x in D_ITEMS['list'] if re.fullmatch(r'(TM|HM)\d+', x['n'])}
    tm_cat = next((x['c'] for x in d_tm.values()), 37)
    for lab, m in tm_move.items():
        if m is None: continue
        d = d_tm.get(lab)
        e = {'i': d['i'] if d else custom_id('ITEM_' + lab), 'n': lab, 'c': d['c'] if d else tm_cat, 'g': min(d['g'], GEN) if d else GEN,
             'x': d['x'] if d else d_tm['TM01']['x'] if 'TM01' in d_tm else -1, 'tm': [[m, VG]]}
        out.append(e); seen.add(e['i'])
    evo_items = collections.defaultdict(list)
    for const, es in evo.items():
        for e in es:
            if len(e) >= 3 and e[0] not in NOT_EVO and const in PID and e[2] in PID:
                for it in (e[1], e[3] if len(e) > 3 else ''):
                    r = item_rec(it) if it.startswith('ITEM_') else None
                    pair = [d_species(PID[const]), d_species(PID[e[2]])]
                    if r and pair[0] != pair[1] and pair not in evo_items[r['i']]: evo_items[r['i']].append(pair)
    for const in ITEMC:
        if const in ('ITEM_NONE', 'ITEMS_COUNT', 'ITEM_N_A') or re.fullmatch(r'ITEM_[0-9A-F]{3}', const) or re.match(r'ITEM_(TM|HM)\d', const) or re.search(r'_(START|END|COUNT)$|^ITEM_(FIRST|LAST)_', const): continue
        r = item_rec(const)
        if not r:
            item_unmatched.append(const); continue
        if r['i'] in seen or 'tm' in r: continue
        seen.add(r['i'])
        e = {kk: r[kk] for kk in ('i', 'n', 'c', 'x', 'f', 'e', 'l', 'fp', 'fe') if kk in r}
        e['g'] = min(r['g'], GEN)
        if r['i'] in held_by: e['h'] = {str(VG): sorted([p, c] for p, c in held_by[r['i']].items())}
        if r['i'] in evo_items: e['ev'] = evo_items[r['i']]
        out.append(e)
    out.sort(key=lambda e: e['i'])
    cats = {str(e['c']) for e in out}
    items_file = {'per': D_ITEMS.get('per', 400), 'vgs': [], 'pk': D_ITEMS['pk'], 'cat': {k: v for k, v in D_ITEMS['cat'].items() if k in cats}, 'list': out}
    if item_unmatched: note('Item constants with no match in Dexter (left out of items.json)', ', '.join(c[5:] for c in item_unmatched))

# ---------------------------------------------------------------- meta and the rest
# The type chart is the engine's own (src/Tables/type_tables.h); differences from the official Gen 6+ chart are reported.
tc = preprocess(uncomment(read(CFRU, 'src', 'Tables', 'type_tables.h')), 'type_tables.h')
tc = tc[tc.index('gTypeEffectiveness'):]
MUL = {'TYPE_MUL_SUPER_EFFECTIVE': 200, 'TYPE_MUL_NOT_EFFECTIVE': 50, 'TYPE_MUL_NO_EFFECT': 0, 'TYPE_MUL_NORMAL': 100}
eff = {a: {d: 100 for d in D_META['types']} for a in D_META['types']}
chart_rows = 0
for m in re.finditer(r'\[\s*(TYPE_\w+)\s*\]\s*=\s*\{([^{}]*)\}', tc):
    a = type_of(m.group(1))
    for dn, mul in re.findall(r'\[\s*(TYPE_\w+)\s*\]\s*=\s*(\w+)', m.group(2)):
        d = type_of(dn)
        if a and d and mul in MUL: eff[str(a)][str(d)] = MUL[mul]; chart_rows += 1
if chart_rows < 100:
    note('Type chart', f'could not read type_tables.h ({chart_rows} rows); Dexter\'s Gen 6+ chart used instead'); eff = D_META['eff']
else:
    for a in eff:
        for d in eff[a]:
            if eff[a][d] != D_META['eff'][a][d]:
                note('Type chart differs from the official Gen 6+ chart', f"{D_META['types'][a]} -> {D_META['types'][d]}: {eff[a][d] / 100:g} (official {D_META['eff'][a][d] / 100:g})")
meta = {'types': D_META['types'], 'vgs': [{'i': VG, 'n': PACK_NAME, 'g': GEN, 'o': 1, 'v': [VG]}], 'vers': {str(VG): {'n': 'Unbound', 'vg': VG}},
        'methods': D_META['methods'], 'eff': eff, 'effp': [],
        'src': {'built': args.built or datetime.date.today().isoformat(), 'pack': PACK_ID, 'dpe': sha(DPE), 'cfru': sha(CFRU), 'dexter': D_META.get('src', {})},
        'dx': {}, 'nat': D_META['nat'], 'abil': sorted(abil_out, key=lambda a: a['i']), 'exp': D_META['exp'], 'shard': SH, 'per': D_META.get('per', 100), 'lg': [VG]}
all_pids = [e['i'] for e in index]
species_ids = set(by_species)
avail = {'wild': {str(VG): runs(enc)}, 'gift': {str(VG): []}, 'in': {str(VG): runs(all_pids)},
         'lg': runs(lg_s & species_ids), 'my': runs(my_s & species_ids), 'bb': runs(bb_s & species_ids)}
hm = {str(VG): [[n - N_TM, MOVE_ID[m]] for n, m in enumerate(TMHM, 1) if n > N_TM and m in MOVE_ID]}
lfile = {}
for m_id, who in sorted(learn.items()):
    by_bits = collections.defaultdict(list)
    for pid, bits in who.items(): by_bits[bits].append(row_of[pid])
    lfile[str(m_id)] = [x for bits, rs in sorted(by_bits.items()) for x in (bits, gap_runs(rs))]
files = collections.OrderedDict()
# ---- NPCs: where TMs, HMs, Mega Stones and Z-Crystals are, gift and static Pokémon, trades, the Game Corner.
# From the community's Location Guide (sources/location-guide/tabs.json: five tabs of the sheet, cell by cell, row
# number then {column: text}; six tabs by now). Its wording is kept; a place is the text before the first bracket.
GUIDE = json.load(open(os.path.join(ROOT, 'sources', 'location-guide', 'tabs.json'), encoding='utf-8'))
ITEM_N = {nk(x['n']): x['i'] for x in (items_file or {'list': []})['list']}
def guide_item(name):
    """An item the guide places. One the engine's constants didn't give the pack (the Z-Crystals) is taken from Dexter by name."""
    k = nk(name)
    if k not in ITEM_N and items_file:
        r = next((x for x in D_ITEMS['list'] if nk(x['n']) == k and x['g'] <= GEN and 'tm' not in x), None)
        if r:
            e = {kk: r[kk] for kk in ('i', 'n', 'c', 'x', 'f', 'e', 'l', 'fp', 'fe', 'g') if kk in r}
            items_file['list'].append(e); items_file['list'].sort(key=lambda e: e['i']); items_file['cat'].setdefault(str(e['c']), D_ITEMS['cat'][str(e['c'])]); ITEM_N[k] = e['i']
    return ITEM_N.get(k)
POKE_N = {}
for e in index: POKE_N.setdefault(nk(e['n']), e['i'])
npcs, places = [], collections.OrderedDict()
def npc(o): o['i'] = VG * 1000 + len(npcs) + 1; o['g'] = VG; npcs.append(o); return o
def where(text):
    """'Place (detail) Post-game' -> (place, detail, need)"""
    text = text.replace('“', '"').replace('”', '"').strip()
    m = re.match(r'^Storyline \((.+?) - (.+)\)$', text)
    if m: return m.group(1), m.group(2), ''
    m = re.match(r'^([^()]+?)\s*\((.*)\)\s*(Post-game)?$', text)
    if m: return m.group(1), m.group(2), m.group(3) or ''
    m = re.match(r'^(.+?)\s+(Post-game)$', text)
    if m: return m.group(1), '', m.group(2)
    return text, '', ''
def found(item_id, text, label):
    if text.startswith('Reward for defeating '):  # the guide says who and where in one phrase: kept whole, under one heading
        places.setdefault('Trainer rewards', []).append([item_id, 0, 'Defeat ' + text[21:]]); return
    if re.match(r'^(Use this Mystery Gift|Currently Unavailable|Either found)', text): pl, det, need = 'Elsewhere', text, ''
    else: pl, det, need = where(text)
    places.setdefault(pl, []).append([item_id, 0, ' · '.join(x for x in (det, need) if x)] if det or need else [item_id, 0])
def last(c): return c[max(c, key=int)]
hm_rows = False
for r, c in GUIDE['TM & HM'][1:]:
    if c.get('0') == 'No.': hm_rows = True; continue
    label = ('HM' if hm_rows else 'TM') + ('%02d' % int(c['0']))
    iid = guide_item(label)
    if iid: found(iid, last(c), label)
    else: note('Location Guide rows with no match in the pack (left out)', label)
for tab in ('Megastone', 'Z-Crystal'):
    for r, c in GUIDE[tab][1:]:
        iid = guide_item(c.get('2', ''))
        if iid: found(iid, last(c), c['2'])
        else: note('Location Guide rows with no match in the pack (left out)', c.get('2', '?'))
for pl, its in places.items(): npc({'k': 'f', 'pl': pl, 'it': its})
STARTERS = {'Kanto Starters': 'Bulbasaur/Charmander/Squirtle', 'Sinnoh Starters': 'Turtwig/Chimchar/Piplup', 'Unova Starters': 'Snivy/Tepig/Oshawott',
            'Kalos Starters': 'Chespin/Fennekin/Froakie', 'Alola Starters': 'Rowlet/Litten/Popplio'}
def mons(text):
    """'Voltorb/Electrode (Daily)' -> ids, note; None when a name isn't a Pokémon of the pack"""
    m = re.match(r'^(.*?)\s*(?:\((.*)\))?$', text); names, extra = m.group(1), m.group(2) or ''
    egg = names.endswith(' Egg'); names = names[:-4] if egg else names
    shiny = names.startswith('Shiny '); names = names[6:] if shiny else names
    names = STARTERS.get(names, names)
    ids = [POKE_N.get(nk(x)) for x in names.split('/')]
    return (None if None in ids else ids), ' · '.join(x for x in ('Shiny' if shiny else '', extra) if x), egg
for r, c in GUIDE['Gift & Static Encounters'][2:]:
    kind, text = c.get('0', ''), c.get('4') or c.get('5') or c.get('6') or ''
    if not kind or '2' not in c: continue
    ids, extra, egg = mons(text)
    if not ids: note('Location Guide rows with no match in the pack (left out)', f'{kind}: {text} ({c["2"]})'); continue
    pl, det, need = where(c['2']); req = c.get('7', ''); req = '' if req in ('None', '') else req
    npc({'k': 'g', 'pl': pl, **({'sp': det} if det else {}), 'p': ids, **({'egg': 1} if egg else {}),
         **({'need': ' · '.join(x for x in (need, req) if x)} if need or req else {}),
         **({'note': ' · '.join(x for x in ({'Static': 'Static encounter', 'Mission Reward': 'Mission reward'}.get(kind, ''), extra) if x)} if kind != 'Gift' or extra else {})})
T = {r: c for r, c in GUIDE['In-game trades & Game Corner']}
for col, pl in T[4].items():
    for r in (6, 7):
        send, get = T.get(r, {}).get(col), T.get(r, {}).get(str(int(col) + 2))
        if not send: continue
        a, b = (POKE_N.get(nk(x)) or POKE_N.get(nk(x) + 's') for x in (send, get))  # the sheet writes "Amoongus"
        if a and b: npc({'k': 'x', 'pl': pl, 'p': [b], 'w': [a]})
        else: note('Location Guide rows with no match in the pack (left out)', f'Trade: {send} for {get} ({pl})')
for col, price in T[11].items():
    p = POKE_N.get(nk(T[12][col]))
    if p: npc({'k': 'g', 'pl': 'Dehara City', 'sp': 'Game Corner', 'p': [p], '$': int(float(price)), 'cur': 'Coins'})
# Legendary and mythical Pokémon and Ultra Beasts: blocks of a name row, a "Requires | Location" row, then lines of each.
LG = GUIDE['LegendMythical & Ultra Beasts']
for k, (r, c) in enumerate(LG):
    if k + 1 >= len(LG) or LG[k + 1][1].get('0') != 'Requires': continue
    body = []
    for r2, c2 in LG[k + 2:]:
        if r2 > r + 12 or (len(c2) == 1 and '0' in c2 and c2['0'].endswith(('Pokémon', 'Beasts'))): break
        if any(LG[j][0] == r2 + 1 and LG[j][1].get('0') == 'Requires' for j in range(len(LG))): break
        body.append(c2)
    for col, name in c.items():
        ids = [POKE_N.get(nk(x)) for x in re.split(r',\s*|/|\s*\+\s*', {'Swords of Justice': 'Cobalion, Terrakion, Virizion'}.get(name, name))]
        req = [b[col] for b in body if col in b]; loc = [b[str(int(col) + 1)] for b in body if str(int(col) + 1) in b]
        if None in ids or not loc: note('Location Guide rows with no match in the pack (left out)', f'Legendary: {name}'); continue
        pl, det, need = where(loc[0])
        npc({'k': 'g', 'pl': pl, **({'sp': ' · '.join(x for x in [det] + loc[1:] if x)} if det or loc[1:] else {}), 'p': ids,
             **({'need': ' · '.join(x for x in [need] + req if x)} if need or req else {}), 'note': 'Static encounter'})
files['npcs.json'] = npcs
files['index.json'] = index
files['meta.json'] = meta
files['moves.json'] = moves_out
files['chains.json'] = {str(k): v for k, v in chains.items()}
files['avail.json'] = avail
files['hm.json'] = hm
# Showdown's id for each Pokémon, for the damage calculator; one without an entry is given its own stats and types there
files['sd.json'] = {str(e['i']): D_SD[str(e['i'])] for e in index if str(e['i']) in D_SD}
files['breed.json'] = {'g': D_BREED['g'], 's': {str(k): v for k, v in sorted(breed_s.items())}}
files['learn.json'] = {str(m): [[p, 1 << (GEN - 1)] for p in sorted(d)] for m, d in sorted(learn.items())}
files[f'l{VG}.json'] = lfile
if items_file: files['items.json'] = items_file
for sh, d in sorted(shards.items()):
    files[f'p{sh}.json'] = {'p': {str(k): v for k, v in d['p'].items()}, 's': {str(k): v for k, v in d['s'].items()}}

CREDITS = [
    {'what': 'Species data: base stats, types, abilities, learnsets, TM and tutor compatibility, egg moves, evolutions',
     'who': 'Skeli789 and contributors, Dynamic Pokémon Expansion (branch Unbound)', 'url': f'https://github.com/Skeli789/Dynamic-Pokemon-Expansion/tree/{sha(DPE)}',
     'terms': 'WTFPL'},
    {'what': 'Where TMs, HMs, Mega Stones and Z-Crystals are; gift and static Pokémon; trades; the Game Corner',
     'who': 'The Pokémon Unbound community Location Guide', 'url': 'https://docs.google.com/spreadsheets/d/1PyGm-yrit5Ow6cns2tBA9VEMwLVMzn3YhDRipABjLUM',
     'terms': 'No licence stated; © its authors. Five tabs copied 2026-12-30, used with credit, removed on request.'},
    {'what': 'Moves, abilities and their text; constants', 'who': 'Skeli789 and contributors, Complete Fire Red Upgrade',
     'url': f'https://github.com/Skeli789/Complete-Fire-Red-Upgrade/tree/{sha(CFRU)}', 'terms': 'No licence file; the README asks that it never be used commercially. Used with credit, non-commercially.'},
    {'what': 'Wild encounter table, tutor groups, per-species ability names', 'who': 'ydarissep, Unbound Pokédex',
     'url': 'https://github.com/ydarissep/Unbound-Pokedex', 'terms': 'No licence; © its author. Copied with credit; will be removed on request.'},
    {'what': 'Pokémon, move, ability and item ids and names, sprite slots, effect summaries, FireRed / LeafGreen wording, type chart, natures',
     'who': 'PokéAPI and Pokémon Showdown, by way of Dexter', 'url': 'https://github.com/dexter-db/dexter-db.github.io',
     'terms': 'PokéAPI data: BSD 3-Clause. Pokémon Showdown: MIT. Dexter build: ' + json.dumps(D_META.get('src', {}), sort_keys=True)},
    {'what': 'Pokémon Unbound itself', 'who': 'Skeli789 and the Unbound team', 'url': 'https://www.pokecommunity.com/threads/pok%C3%A9mon-unbound-completed.382178/',
     'terms': 'This pack is unofficial and not endorsed by them.'},
    {'what': 'Pokémon', 'who': 'Nintendo, Creatures Inc., GAME FREAK inc.', 'url': '', 'terms': 'Pokémon and all related names are trademarks of their owners. Unofficial, non-commercial fan work.'},
]
pack = collections.OrderedDict([
    ('dexpack', 1), ('id', PACK_ID), ('name', PACK_NAME), ('short', PACK_SHORT), ('version', VERSION), ('built', meta['src']['built']),
    ('vg', VG), ('gen', GEN), ('calc', True), ('mech', ['z', 'max']), ('catch', 'cfru'), ('credits', CREDITS), ('files', files)])

os.makedirs(args.out, exist_ok=True)
raw = json.dumps(pack, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
path = os.path.join(args.out, f'{PACK_ID}.dexpack')
with open(path, 'wb') as fh:
    with gzip.GzipFile(filename='', mode='wb', fileobj=fh, compresslevel=9, mtime=0) as gz:  # mtime 0: the same input gives the same bytes
        gz.write(raw)
if args.unpacked:
    ud = os.path.join(args.out, PACK_ID)
    os.makedirs(ud, exist_ok=True)
    for old in os.listdir(ud): os.remove(os.path.join(ud, old))
    for name, val in files.items():
        with open(os.path.join(ud, name), 'w', encoding='utf-8') as fh: json.dump(val, fh, separators=(',', ':'), ensure_ascii=False)
    with open(os.path.join(ud, 'manifest.json'), 'w', encoding='utf-8') as fh:
        json.dump({k: v for k, v in pack.items() if k != 'files'}, fh, indent=1, ensure_ascii=False)
if len(IDS) != ids_before:
    with open(IDS_PATH, 'w', encoding='utf-8') as fh:
        json.dump(IDS, fh, indent=1); fh.write('\n')

# ---------------------------------------------------------------- report
print(f'{PACK_NAME}: {path}  ({os.path.getsize(path):,} bytes gzipped, {len(raw):,} raw)')
print(f'  Pokémon {len(index)} ({len(by_species)} species, {sum(1 for e in index if e.get("d") == 0)} other forms, {len(custom_species)} custom; '
      f'{len(FOLDED)} engine forms folded into their base)')
print(f'  moves {len(moves_out)} ({sum(1 for m in moves_out if m["i"] >= CUSTOM_FROM)} custom)   abilities {len(abil_out)} ({sum(1 for a in abil_out if a["i"] >= CUSTOM_FROM)} custom)'
      f'   items {len(items_file["list"]) if items_file else 0}   TMs {N_TM} + HMs {N_HM}   tutor moves {len(TUTOR)}')
print(f'  evolution chains {len(chains)}   encounter tables {enc_tables} used, {enc_skipped} unnamed skipped; {sum(len(v) for v in enc.values())} Pokémon-place-method rows for {len(enc)} Pokémon')
print(f'  ids.json: {len(IDS)} custom ids ({len(IDS) - ids_before} new)')
print('  files: ' + ', '.join(f'{n} {len(json.dumps(v, separators=(",", ":"), ensure_ascii=False).encode()):,}' for n, v in files.items() if not re.match(r'p\d+\.json', n))
      + f', p*.json ×{len(shards)} {sum(len(json.dumps(v, separators=(",", ":"), ensure_ascii=False).encode()) for n, v in files.items() if re.match(r"p\d+\.json", n)):,}')
print()
for section, items in REPORT.items():
    print(f'{section} [{len(items)}]')
    shown = items if len(items) <= 40 else items[:40] + [f'… and {len(items) - 40} more']
    for it in shown: print('   ' + it)
