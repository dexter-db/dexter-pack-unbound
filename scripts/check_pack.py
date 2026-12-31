#!/usr/bin/env python3
"""Check a Dexter data pack (.dexpack).

    python3 -I scripts/check_pack.py dist/unbound.dexpack [--dexter ../Dexter/site/data]

Checks the manifest, that the files the app needs are there, that every id a record refers to exists in
the pack, that the fields the app prints without escaping are numbers, and that no string holds a "<".
With --dexter it also compares each file's shape with Dexter's own file of the same name, so a change in
Dexter's format shows up here. Works for any pack; nothing in it is specific to one game.
Exit status 1 when there are errors. Standard library only.
"""
import argparse, gzip, json, os, re, sys

ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
ap.add_argument('pack')
ap.add_argument('--dexter', help="Dexter's built site/data folder, to compare shapes with")
ap.add_argument('--max', type=int, default=12, help='how many examples of each problem to print')
args = ap.parse_args()

errors, warnings = {}, {}
def err(kind, what=''): errors.setdefault(kind, []).append(str(what))
def warn(kind, what=''): warnings.setdefault(kind, []).append(str(what))
def is_int(v): return isinstance(v, int) and not isinstance(v, bool)
def is_num(v): return isinstance(v, (int, float)) and not isinstance(v, bool)

try:
    with gzip.open(args.pack, 'rb') as f:
        pack = json.loads(f.read().decode('utf-8'))
except Exception as e:
    sys.exit(f'{args.pack}: not gzip of UTF-8 JSON ({e})')
if not isinstance(pack, dict): sys.exit('top level is not an object')

# ---- manifest
MAN = {'dexpack': int, 'id': str, 'name': str, 'short': str, 'version': str, 'built': str, 'vg': int, 'gen': int, 'calc': bool, 'catch': (bool, str),
       'credits': list, 'files': dict}
for k, t in MAN.items():
    if k not in pack: err('manifest: missing field', k)
    elif not isinstance(pack[k], t) or (t is int and isinstance(pack[k], bool)): err('manifest: wrong type', f'{k} should be {getattr(t, "__name__", "true, false or a rule set")}')
# catch: false (no calculator), true (the official rules of `gen`) or the name of a rule set the app has
CATCH_RULES = {'cfru'}
if isinstance(pack.get('catch'), str) and pack['catch'] not in CATCH_RULES: err('manifest: unknown catch rule set', f"{pack['catch']} (known: {', '.join(sorted(CATCH_RULES))})")
if errors:
    for k, v in errors.items(): print('ERROR', k + ':', ', '.join(v))
    sys.exit(1)
if pack['dexpack'] != 1: err('manifest', f"dexpack is {pack['dexpack']}, this checker knows version 1")
if not re.fullmatch(r'[a-z0-9-]+', pack['id']): err('manifest', 'id must match [a-z0-9-]+')
if not re.fullmatch(r'\d{4}-\d\d-\d\d', pack['built']): err('manifest', 'built must be YYYY-MM-DD')
if len(pack['short']) > 5: warn('manifest', f"short is {len(pack['short'])} characters; the game button fits about 5")
if pack['vg'] < 1000: err('manifest', 'vg must be 1000 or more')
if not 1 <= pack['gen'] <= 9: err('manifest', 'gen must be 1 to 9')
for c in pack['credits']:
    if not isinstance(c, dict) or not all(isinstance(c.get(k), str) for k in ('what', 'who', 'url', 'terms')): err('manifest', 'each credit needs what, who, url, terms (strings)')
VG, GEN, F = pack['vg'], pack['gen'], pack['files']
SVG = str(VG)

# ---- strings
def walk(v, where):
    if isinstance(v, str):
        if '<' in v: err('string with "<" (the app shows text as written; no HTML)', f'{where}: {v[:60]}')
    elif isinstance(v, list):
        for x in v: walk(x, where)
    elif isinstance(v, dict):
        for k, x in v.items():
            if '<' in str(k): err('key with "<"', where)
            walk(x, where)
walk({k: v for k, v in pack.items() if k != 'files'}, 'manifest')
for name, val in F.items():
    if not re.fullmatch(r'[a-z0-9]+\.json', name): err('file name', name)
    walk(val, name)

# ---- required files
for name in ('index.json', 'meta.json', 'moves.json', 'chains.json'):
    if name not in F: err('missing file the app cannot start without', name)
if 'missing file the app cannot start without' in errors:
    for k, v in errors.items(): print('ERROR', k + ':', ', '.join(v[:args.max]))
    sys.exit(1)
for name in ('learn.json', 'avail.json', 'breed.json'):
    if name not in F: warn('missing file', {'learn.json': 'learn.json (a move page waits for it forever)', 'avail.json': 'avail.json (game filters fall back to generation)',
                                              'breed.json': 'breed.json (no egg-move parents)'}[name])
# npcs.json: every entry's game, id, kind and the Pokémon, moves and items it names
if isinstance(F.get('npcs.json'), list) and isinstance(F.get('index.json'), list):
    _p = {e.get('i') for e in F['index.json']}; _m = {m.get('i') for m in F.get('moves.json', [])}
    _it = {x.get('i') for x in (F.get('items.json') or {}).get('list', [])}; _seen = set()
    for n in F['npcs.json']:
        w = f"npcs.json: {n.get('i')}"
        if n.get('g') != pack.get('vg') or not isinstance(n.get('i'), int) or n['i'] // 1000 != pack.get('vg') or n['i'] in _seen: err('NPC id or game wrong (id = game × 1000 + 1…999, each once)', w)
        _seen.add(n.get('i'))
        if n.get('k') not in ('t', 'x', 'g', 's', 'i', 'f') or not n.get('pl'): err('NPC needs a kind (t x g s i f) and a place', w)
        for p in (n.get('p') or []) + (n.get('w') or []):
            if p not in _p: err('NPC names a Pokémon the pack does not have', f'{w}: {p}')
        for m in n.get('m') or []:
            if m[0] not in _m: err('NPC names a move the pack does not have', f'{w}: {m[0]}')
        for x in (n.get('it') if isinstance(n.get('it'), list) else []):
            if x[0] not in _it: err('NPC names an item the pack does not have', f'{w}: {x[0]}')
for name in ('npcs.json', 'text.json', 'sd.json', 'items.json', 'hm.json'):
    if name not in F: warn('optional file not in the pack', name)

index, meta, moves, chains = F['index.json'], F['meta.json'], F['moves.json'], F['chains.json']

# ---- meta
for k, t in (('types', dict), ('vgs', list), ('vers', dict), ('methods', dict), ('eff', dict), ('effp', list), ('nat', dict), ('abil', list), ('exp', dict), ('shard', int)):
    if not isinstance(meta.get(k), t): err('meta.json: missing or wrong type', k)
if errors:
    for k, v in errors.items(): print('ERROR', k + ':', ', '.join(v[:args.max]))
    sys.exit(1)
vgs = meta['vgs']
if len(vgs) != 1 or vgs[0].get('i') != VG: err('meta.vgs', f'must hold exactly the pack game {VG}')
else:
    g = vgs[0]
    if g.get('g') != GEN: err('meta.vgs', 'g differs from the manifest gen')
    if not isinstance(g.get('n'), str) or not is_int(g.get('o')) or not isinstance(g.get('v'), list): err('meta.vgs', 'needs n, o, v')
    for v in g.get('v', []):
        if str(v) not in meta['vers'] or meta['vers'][str(v)].get('vg') != VG: err('meta.vers', f'version {v} missing or not in game {VG}')
VERS = set(meta['vers'])
for k, v in meta['vers'].items():
    if not isinstance(v.get('n'), str) or v.get('vg') != VG: err('meta.vers', k)
types = set(meta['types'])
for a in types:
    for d in types:
        if not is_num(meta['eff'].get(a, {}).get(d)): err('meta.eff: no factor for a type pair', f'{a}->{d}')
if meta['effp']: warn('meta.effp', 'not empty: rows whose last generation is >= the pack gen override meta.eff')
for m in ('1', '2', '3', '4'):
    if m not in meta['methods']: err('meta.methods', f'missing learn method {m}')
if meta.get('lg') not in ([VG], [], None): err('meta.lg', f'should be [{VG}] or []')
abil = {}
for a in meta['abil']:
    if not is_int(a.get('i')) or not isinstance(a.get('n'), str): err('meta.abil: needs i, n', a.get('i')); continue
    if a['i'] in abil: err('meta.abil: id twice', a['i'])
    abil[a['i']] = a
    if not is_int(a.get('g')) or not 1 <= a['g'] <= GEN: err('meta.abil: g must be 1..gen (else it is hidden)', a['n'])
    if 'h' in a: err('meta.abil: history field h would be applied to the pack game', a['n'])
    if not (a.get('f') or a.get('e')): warn('ability with no text', a['n'])
if not is_int(meta['shard']) or meta['shard'] < 1: err('meta.shard')
SH = meta['shard']

# ---- moves
mv = {}
for m in moves:
    if not is_int(m.get('i')) or not isinstance(m.get('n'), str): err('moves.json: needs i, n', m.get('i')); continue
    if m['i'] in mv: err('moves.json: id twice', m['i'])
    mv[m['i']] = m
    if str(m.get('t')) not in types: err('move with an unknown type', m['n'])
    if m.get('c') not in (1, 2, 3): err('move category must be 1, 2 or 3', m['n'])
    if not is_int(m.get('g')) or not 1 <= m['g'] <= GEN: err('moves.json: g must be 1..gen (else it is hidden)', m['n'])
    for k in ('p', 'a', 'ec'):
        if m.get(k) is not None and not is_int(m[k]): err(f'move {k} must be a number or null', m['n'])
    for k in ('pp', 'pr'):
        if not is_int(m.get(k)): err(f'move {k} must be a number', m['n'])
    for k in ('h', 'x', 'crh', 'sch'):
        if k in m: err(f'moves.json: history field {k} would be applied to the pack game', m['n'])
    for k in ('tg', 'e', 'f'):
        if not isinstance(m.get(k, ''), str): err(f'move {k} must be text', m['n'])
    if not m.get('e'): warn('move with no effect line (lists show a blank)', m['n'])

# ---- index
by_id, by_sp, default = {}, {}, {}
for k, e in enumerate(index):
    if not is_int(e.get('i')) or not is_int(e.get('s')) or not isinstance(e.get('n'), str): err('index.json: needs i, s, n', k); continue
    if e['i'] in by_id: err('index.json: id twice', e['i'])
    by_id[e['i']] = e; by_sp.setdefault(e['s'], []).append(e)
    if e.get('d') != 0:
        if e['s'] in default: err('species with two default rows', e['s'])
        default[e['s']] = e
    if not isinstance(e.get('t'), list) or not 1 <= len(e['t']) <= 2 or any(str(t) not in types for t in e['t']): err('Pokémon types', e['n'])
    if not isinstance(e.get('b'), list) or len(e['b']) != 6 or not all(is_int(x) for x in e['b']): err('Pokémon base stats must be six numbers', e['n'])
    if not isinstance(e.get('a'), list): err('Pokémon abilities', e['n'])
    else:
        for a in e['a']:
            if abs(a) not in abil: err('Pokémon ability not in meta.abil', f"{e['n']}: {a}")
    if not is_int(e.get('g')) or not 1 <= e['g'] <= GEN: err('index.json: g must be 1..gen', e['n'])
    if 'x' in e and e['x'] is not None and not is_int(e['x']): err('sprite slot x must be a number', e['n'])
    if e.get('x', -1) is None or e.get('x', -1) < 0: warn('Pokémon with no sprite', e['n'])
    for k2 in ('tp', 'ap', 'bp'):
        if k2 in e: err(f'index.json: history field {k2} would be applied to the pack game', e['n'])
for s in by_sp:
    if s not in default: err('species with no default row (every row has d: 0)', s)

# ---- chains
def chain(n, key, seen):
    if not isinstance(n, dict) or not is_int(n.get('s')): err('chains.json: node needs s', key); return
    if n['s'] not in default: err('chains.json: species with no default row in index.json', f"{key}: {n['s']}")
    if n['s'] in seen: err('chains.json: species twice in one chain', f"{key}: {n['s']}")
    seen.add(n['s'])
    if 'c' in n and not isinstance(n['c'], str): err('chains.json: c must be text', key)
    for k in n.get('e', []): chain(k, key, seen)
in_chain = {}
for key, n in chains.items():
    seen = set(); chain(n, key, seen)
    for s in seen: in_chain[s] = key

# ---- shards
shard_names = {f'p{(s - 1) // SH}.json' for s in by_sp}
for name in sorted(shard_names):
    if name not in F: err('missing shard', name)
have_p, have_s = set(), set()
enc_pids = set()
for name, val in F.items():
    if not re.fullmatch(r'p\d+\.json', name): continue
    if name not in shard_names: warn('shard no species points at', name)
    if not isinstance(val.get('p'), dict) or not isinstance(val.get('s'), dict): err('shard needs p and s', name); continue
    for sid, s in val['s'].items():
        sid = int(sid); have_s.add(sid)
        if f'p{(sid - 1) // SH}.json' != name: err('species in the wrong shard', f'{sid} in {name}')
        if sid not in by_sp: err('shard species not in index.json', sid); continue
        if sorted(s.get('fm', [])) != sorted(e['i'] for e in by_sp[sid]): err('s.fm must list every Pokémon of the species', sid)
        for k, t in (('fl', dict), ('dx', list), ('eg', list)):
            if not isinstance(s.get(k), t): err(f'shard s.{k} missing (the page throws)', sid)
        for k in s.get('fl', {}) if isinstance(s.get('fl'), dict) else ():
            if k not in VERS: err('s.fl key is not a version of the pack', f'{sid}: {k}')
        for d in s.get('dx', []) if isinstance(s.get('dx'), list) else ():
            if not (isinstance(d, list) and len(d) == 2 and is_int(d[1])): err('s.dx rows are [name, number]', sid)
        for k in ('gr', 'cr'):
            if not is_int(s.get(k)): err(f's.{k} must be a number', sid)
        for k in ('hp', 'hc'):
            if s.get(k) is not None and not is_int(s[k]): err(f's.{k} must be a number or null', sid)
        if s.get('gw') not in meta['exp']: err('s.gw is not a growth rate in meta.exp', f"{sid}: {s.get('gw')}")
        if 'ch' in s and str(s['ch']) not in chains: err('s.ch is not a chain', sid)
        if 'ch' in s and in_chain.get(sid) != str(s['ch']): err('s.ch names a chain the species is not in', sid)
        if 'ch' not in s and sid in in_chain: err('species in a chain but s.ch missing', sid)
    for pid, p in val['p'].items():
        pid = int(pid); have_p.add(pid)
        if pid not in by_id: err('shard Pokémon not in index.json', pid); continue
        e = by_id[pid]
        if f'p{(e["s"] - 1) // SH}.json' != name: err('Pokémon in the wrong shard', pid)
        for k, t in (('mv', dict), ('en', dict), ('it', dict), ('ev', list), ('ab', list)):
            if not isinstance(p.get(k), t): err(f'shard p.{k} missing (the page throws)', e['n'])
        if errors.get(f'shard p.mv missing (the page throws)'): continue
        if SVG not in p.get('mv', {}): err(f'p.mv has no "{VG}" key (the page cannot pick a game)', e['n'])
        for k in p.get('mv', {}):
            if k != SVG: err('p.mv key is not the pack game', f"{e['n']}: {k}")
        for r in p.get('mv', {}).get(SVG, []):
            if not (isinstance(r, list) and len(r) in (3, 4) and all(is_int(x) for x in r[:3]) and (len(r) == 3 or isinstance(r[3], str))):
                err('p.mv rows are [move, method, level, label?]', e['n']); continue
            if r[0] not in mv: err('learnset move not in moves.json', f"{e['n']}: {r[0]}")
            if str(r[1]) not in meta['methods']: err('learnset method not in meta.methods', f"{e['n']}: {r[1]}")
        for k in ('en', 'it'):
            for v in p.get(k, {}):
                if v not in VERS: err(f'p.{k} key is not a version of the pack', f"{e['n']}: {v}")
        for v, rows in p.get('en', {}).items():
            seen = set()
            if rows: enc_pids.add(pid)
            for r in rows:
                if not (isinstance(r, list) and len(r) == 5 and isinstance(r[0], str) and isinstance(r[1], str) and all(is_int(x) for x in r[2:])):
                    err('p.en rows are [place, method, min, max, rate]', e['n']); continue
                if (r[0], r[1]) in seen: err('p.en: same place and method twice (the app keeps only the first)', f"{e['n']}: {r[0]} / {r[1]}")
                seen.add((r[0], r[1]))
        for v, rows in p.get('it', {}).items():
            for r in rows:
                if not (isinstance(r, list) and len(r) in (2, 3) and isinstance(r[0], str) and all(is_int(x) for x in r[1:])): err('p.it rows are [name, percent, item?]', e['n'])
        if isinstance(p.get('ev'), list) and (len(p['ev']) != 6 or not all(is_int(x) for x in p['ev'])): err('p.ev must be six numbers', e['n'])
        ab = [[a, h] for a, h in p.get('ab', [])] if isinstance(p.get('ab'), list) else []
        if [(-a if h else a) for a, h in ab] != e.get('a'): err('p.ab differs from the index row’s a', e['n'])
        for k in ('h', 'w', 'bx'):
            if p.get(k) is not None and not is_num(p[k]): err(f'p.{k} must be a number or null', e['n'])
            elif p.get(k) is None and k != 'bx': warn(f'Pokémon with no {"height" if k == "h" else "weight"}', e['n'])
for pid in by_id:
    if pid not in have_p: err('Pokémon with no shard entry', by_id[pid]['n'])
for sid in by_sp:
    if sid not in have_s: err('species with no shard entry', sid)

# ---- learn files
row_ids = [e.get('i') for e in index]
def decode(lst):
    out, k = {}, 0
    while k < len(lst):
        bits, rs, row = lst[k], lst[k + 1], -1
        for j in range(0, len(rs), 2):
            s = row + 1 + rs[j]; row = s + rs[j + 1]
            for r in range(s, row + 1): out[row_ids[r]] = bits
        k += 2
    return out
want = {}
for name, val in F.items():
    if re.fullmatch(r'p\d+\.json', name):
        for pid, p in val.get('p', {}).items():
            for r in p.get('mv', {}).get(SVG, []):
                if isinstance(r, list) and len(r) >= 2 and is_int(r[1]) and r[1] >= 1: want.setdefault(r[0], {}).setdefault(int(pid), 0); want[r[0]][int(pid)] |= 1 << (r[1] - 1)
if 'learn.json' in F:
    L = F['learn.json']
    for m, lst in L.items():
        if int(m) not in mv: err('learn.json: move not in moves.json', m)
        for r in lst:
            if not (isinstance(r, list) and len(r) == 2 and r[0] in by_id): err('learn.json rows are [Pokémon, generation bits]', m); break
            if r[1] != 1 << (GEN - 1): err(f'learn.json: generation bits should be {1 << (GEN - 1)} (the pack gen only)', m); break
    if {int(m): {r[0] for r in lst} for m, lst in L.items()} != {m: set(d) for m, d in want.items()}: err('learn.json disagrees with the shards’ move lists')
lname = f'l{VG}.json'
if meta.get('lg') == [VG]:
    if lname not in F: err('meta.lg names the game but its learn file is missing', lname)
    else:
        try:
            got = {int(m): decode(lst) for m, lst in F[lname].items()}
            if got != want: err(f'{lname} disagrees with the shards’ move lists (it must be built from the final index.json order)')
        except Exception as ex:
            err(f'{lname} cannot be decoded', ex)
elif lname in F: warn(f'{lname} is in the pack but meta.lg does not name the game')
for name in F:
    if re.fullmatch(r'l\d+\.json', name) and name != lname: err('learn file for a game that is not the pack’s', name)

# ---- avail, hm, breed
def unrun(r, what):
    if not isinstance(r, list) or len(r) % 2 or not all(is_int(x) for x in r): err('avail.json: runs are [from, to, ...]', what); return set()
    return {i for a, b in zip(r[::2], r[1::2]) for i in range(a, b + 1)}
if 'avail.json' in F:
    av = F['avail.json']
    for k in ('wild', 'gift', 'in', 'lg', 'my', 'bb'):
        if k not in av: err('avail.json: missing key (the app then drops the whole file)', k)
    if not errors.get('avail.json: missing key (the app then drops the whole file)'):
        for k, keys in (('wild', VERS), ('gift', VERS), ('in', {SVG})):
            for kk, r in av[k].items():
                if kk not in keys: err(f'avail.{k} key is not the pack’s', kk)
                for pid in unrun(r, k):
                    if pid not in by_id: err(f'avail.{k}: Pokémon not in index.json', pid)
        if SVG not in av['in']: warn('avail.in has no list for the game (falls back to generation)')
        elif unrun(av['in'][SVG], 'in') != set(by_id): err('avail.in should be exactly the Pokémon in index.json')
        wild = set().union(*[unrun(r, 'wild') for r in av['wild'].values()]) if av['wild'] else set()
        if wild != enc_pids: err('avail.wild disagrees with the shards’ encounters', f'{len(wild ^ enc_pids)} Pokémon')
        for k in ('lg', 'my', 'bb'):
            for sid in unrun(av[k], k):
                if sid not in by_sp: err(f'avail.{k}: species not in index.json', sid)
if 'hm.json' in F:
    for k, rows in F['hm.json'].items():
        if k != SVG: err('hm.json key is not the pack game', k)
        for r in rows:
            if not (isinstance(r, list) and len(r) == 2 and is_int(r[0]) and r[1] in mv): err('hm.json rows are [number, move]', r)
if 'breed.json' in F:
    b = F['breed.json']
    if not isinstance(b.get('g'), dict) or not isinstance(b.get('s'), dict): err('breed.json needs g and s')
    else:
        for sid, v in b['s'].items():
            if int(sid) not in by_sp: err('breed.json: species not in index.json', sid)
            if not (isinstance(v, list) and len(v) == 2 and isinstance(v[0], list) and is_int(v[1]) and all(str(g) in b['g'] for g in v[0])): err('breed.json rows are [[egg groups], gender rate]', sid)
        for sid in by_sp:
            if str(sid) not in b['s']: warn('species not in breed.json (counts as unable to breed)', default[sid]['n'])

# ---- items
if 'items.json' in F:
    it = F['items.json']
    if not isinstance(it.get('list'), list) or not isinstance(it.get('cat'), dict) or not isinstance(it.get('pk'), dict): err('items.json needs list, cat, pk')
    else:
        vgs_i = it.get('vgs', [])
        seen = set()
        for x in it['list']:
            if not is_int(x.get('i')) or not isinstance(x.get('n'), str): err('items.json: needs i, n', x.get('i')); continue
            if x['i'] in seen: err('items.json: id twice', x['i'])
            seen.add(x['i'])
            if str(x.get('c')) not in it['cat']: err('item category not in cat (the Items list throws)', x['n'])
            if not is_int(x.get('g')) or not 1 <= x['g'] <= GEN: err('items.json: g must be 1..gen', x['n'])
            if 'x' in x and x['x'] is not None and not is_int(x['x']): err('item icon slot must be a number', x['n'])
            for k in ('$', 'fp'):
                if k in x and not is_int(x[k]): err(f'item {k} must be a number', x['n'])
            if VG in vgs_i and 'tm' not in x and 'v' not in x: err('items.vgs names the game but the item has no v bit (hidden)', x['n'])
            if 'tm' in x:
                if not any(isinstance(t, list) and VG in t[1:] for t in x['tm']): err('machine with no move for the pack game (hidden)', x['n'])
                for t in x['tm']:
                    if t[0] not in mv: err('machine move not in moves.json', x['n'])
                    if any(v != VG for v in t[1:]): err('machine lists a game that is not the pack’s', x['n'])
            for k, rows in x.get('h', {}).items():
                if k != SVG: err('item h key is not the pack game', x['n'])
                for r in rows:
                    if not (isinstance(r, list) and len(r) == 2 and r[0] in by_id and is_int(r[1])): err('item h rows are [Pokémon, percent]', x['n'])
            for r in x.get('ev', []):
                if not (isinstance(r, list) and len(r) == 2 and r[0] in default and r[1] in default): err('item ev rows are [from species, to species]', x['n'])
        for c, v in it['cat'].items():
            if not (isinstance(v, list) and len(v) == 2 and str(v[1]) in it['pk']): err('items.cat rows are [name, pocket]', c)
        for name, val in F.items():
            if re.fullmatch(r'p\d+\.json', name):
                for pid, p in val.get('p', {}).items():
                    for rows in p.get('it', {}).values():
                        for r in rows:
                            if len(r) > 2 and r[2] not in seen: err('held item not in items.json', f'{by_id[int(pid)]["n"]}: {r[0]}')

# ---- shape against Dexter's own files
def shape(v, depth=0):
    if isinstance(v, dict): return 'object'
    if isinstance(v, list): return 'array'
    return 'value'
NEED = {  # keys the app reads from each kind of record; a pack record must not lack the ones Dexter always has
    'index.json': lambda d: d, 'moves.json': lambda d: d, 'meta.abil': None}
if args.dexter:
    def dload(n):
        p = os.path.join(args.dexter, n)
        if not os.path.exists(p): return None
        with open(p, encoding='utf-8') as f: return json.load(f)
    def always(recs):
        ks = None
        for r in recs: ks = set(r) if ks is None else ks & set(r)
        return ks or set()
    def cmp_records(what, ours, theirs, ignore=()):
        need = always(theirs) - set(ignore)
        for r in ours:
            miss = need - set(r)
            if miss: err(f'{what}: record lacks keys every Dexter record has', f"{r.get('n', r.get('i'))}: {sorted(miss)}")
        extra = set().union(*[set(r) for r in ours]) - set().union(*[set(r) for r in theirs]) if ours and theirs else set()
        if extra: warn(f'{what}: keys Dexter does not have', sorted(extra))
    compared = 0
    for name, val in F.items():
        dn = name
        if re.fullmatch(r'l\d+\.json', name): dn = next((f for f in sorted(os.listdir(args.dexter)) if re.fullmatch(r'l\d+\.json', f)), name)
        if re.fullmatch(r'p\d+\.json', name): dn = 'p0.json'
        d = dload(dn)
        if d is None: warn('no Dexter file to compare with', name); continue
        compared += 1
        if shape(d) != shape(val): err('top-level type differs from Dexter’s', f'{name}: {shape(val)} vs {shape(d)}'); continue
        if isinstance(d, dict) and not re.fullmatch(r'(l\d+|learn|chains|hm|sd)\.json', name):
            for k in d:
                if k not in val: err('top-level key Dexter has is missing', f'{name}: {k}')
                elif shape(d[k]) != shape(val[k]): err('type of a top-level key differs from Dexter’s', f'{name}: {k}')
            for k in val:
                if k not in d: warn('top-level key Dexter does not have', f'{name}: {k}')
        if name == 'index.json': cmp_records(name, val, d, ignore=('j',))  # j (a second name to search by) is optional
        elif name == 'moves.json': cmp_records(name, val, d)
        elif name == 'meta.json':
            cmp_records('meta.abil', val['abil'], d['abil'])
            cmp_records('meta.vgs', val['vgs'], d['vgs'])
            if set(val['types']) != set(d['types']): warn('meta.types differ from Dexter’s (a new type has no colour in the app)')
            if set(val['exp']) != set(d['exp']): warn('meta.exp growth rates differ from Dexter’s')
        elif name == 'items.json': cmp_records('items.list', val['list'], d['list'])
        elif name == 'chains.json':
            if set(always(val.values())) < {'s'}: err('chains.json nodes need s')
        elif re.fullmatch(r'p\d+\.json', name):
            cmp_records('shard s', [dict(v, n=f'species {k}') for k, v in val['s'].items()], [dict(v, n='') for v in d['s'].values()])
            cmp_records('shard p', [dict(v, n=by_id[int(k)]['n'] if int(k) in by_id else k) for k, v in val['p'].items()], [dict(v, n='') for v in d['p'].values()])
    print(f'compared {compared} files with Dexter’s at {args.dexter}')

# ---- report
size = os.path.getsize(args.pack)
print(f"{pack['name']} ({pack['id']}), game {VG}, gen {GEN}, built {pack['built']}: {len(F)} files, {size:,} bytes")
print(f'  {len(index)} Pokémon, {len(by_sp)} species, {len(moves)} moves, {len(abil)} abilities, {len(chains)} chains, '
      f"{len(F['items.json']['list']) if 'items.json' in F else 0} items")
for label, d in (('WARNING', warnings), ('ERROR', errors)):
    for k, v in d.items():
        v = [x for x in v if x]
        print(f'{label} {k}' + (f' [{len(v)}]: ' + '; '.join(v[:args.max]) + (' …' if len(v) > args.max else '') if v else ''))
print('OK' if not errors else f'{sum(len(v) for v in errors.values())} errors')
sys.exit(1 if errors else 0)
