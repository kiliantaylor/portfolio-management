"""Inputs one name's model sets and other names' models use (Kilian 2026-11-23, CRDO update thread: "this needs to be handled
automatically"). NVDA's Nov 17 round lowered the Big-4 capex path (hs_capex) and CRDO, COHR, KEYS and AMZN sat on older paths for
a week: hs_capex is a row of NVDA's own set, not a driver_models/shared/ parameter file, so shared_drivers.py and finish never
saw it. This file closes that loop; it adds no gate and no size threshold.

Registry: driver_models/shared_inputs.json. Each entry: id, owner (the name whose gate-clean set defines it), row (the owner's
driver id), labels (calendar years for the owner's `years` list), values (the owner's last finished round), round, history,
consumers {SYM: rows (where the name uses it), how, taken_round, taken_values, requested_for}.

Automatic, nothing to run by hand:
  - name_update.py finish OWNER: `publish` reads the row from the finished set; when a value moved, the registry takes the new
    path and every consumer on an older path is listed in the finish flags.
  - routines/driver_news.py check D (nightly 4e0): `stale` consumers that have not been asked for this owner round become
    update requests (no news needed, no 5% trigger), or carry lines when an update for that name is already open.
  - name_update.py start SYM: `brief` appends the current path and the rows that use it to the update brief.
  - name_update.py finish SYM (consumer): `take` records the path the finished set uses (reconciled_inputs.shared_inputs.<id>
    .round, else the owner's values found in the set's text). Still on an older path: one flag line, nothing refused.

    python3 shared_inputs.py show                  registry, with each consumer's state
    python3 shared_inputs.py stale                 consumers on an older path than the owner's last finished round
    python3 shared_inputs.py publish U SYM         (finish does this) owner round U -> registry
    python3 shared_inputs.py take U SYM            (finish does this) consumer round U -> taken
    python3 shared_inputs.py text U SYM            replaced path values still quoted as current in SYM's round U
    python3 shared_inputs.py brief SYM             the brief section for SYM's next update
    python3 shared_inputs.py add ID OWNER ROW LABEL1,LABEL2,..   register a new shared input (then add consumers in the file)
"""
import datetime as dt, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE); import held, shared_json
REG = os.path.join(HERE, 'driver_models', 'shared_inputs.json')
RUNS = os.path.join(HERE, 'runs')
DP = 2  # values compare at the precision the sets quote them (750.70 / 1,009.45); no size threshold


def now(): return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def load():
    return shared_json.load(REG, dict(entries={}), depth=4)


def update(change): return shared_json.update(load, change)


def _set(U, s):
    p = os.path.join(RUNS, U, s, 'supervisor.json')
    S = json.load(open(p)); return S, ((S.get('model') or {}).get('reconciled_inputs') or {}), p


def owner_values(U, s, e):
    """The owner's row values in round U, keyed by e['labels'] (None when the set has no such row)."""
    _, ri, _ = _set(U, s)
    x = next((d for d in ri.get('drivers') or [] if d.get('id') == e['row']), None)
    if not x or not x.get(e.get('field', 'years')): return None
    v = x[e.get('field', 'years')]
    return {l: round(float(a), DP) for l, a in zip(e['labels'], v)}


def _same(a, b):
    return bool(a) and bool(b) and set(a) == set(b) and all(round(float(a[k]), DP) == round(float(b[k]), DP) for k in a)


def publish(U, s):
    """Owner finished round U: take its path into the registry. Returns flag lines (consumers now on an older path)."""
    vals = {i: owner_values(U, s, e) for i, e in load()['entries'].items() if e['owner'] == s}
    return update(lambda R: _publish(R, U, s, vals))


def _publish(R, U, s, vals):
    out = []
    for i, e in R['entries'].items():
        if e['owner'] != s: continue
        v = vals[i] if i in vals else owner_values(U, s, e)
        if v is None: out.append(f"shared input {i}: {s} {U} has no row '{e['row']}'; registry kept at {e['round']}"); continue
        if _same(v, e.get('values')):
            e['round'] = U if U > (e.get('round') or '') else e['round']
            for c in (e.get('consumers') or {}).values():  # a consumer on the unchanged path stays current
                if _same(c.get('taken_values'), v): c['taken_round'] = e['round']
            continue
        e.setdefault('history', []).append(dict(round=e.get('round'), values=e.get('values'), replaced_utc=now()))
        e['history'] = e['history'][-20:]
        e.update(values=v, round=U, published_utc=now())
        old = [c for c, x in (e.get('consumers') or {}).items() if not _same(x.get('taken_values'), v)]
        out.append(f"shared input {i} moved ({s} {U}: {', '.join(f'{k} {v[k]:,.2f}' for k in e['labels'])}): "
                   f"{', '.join(old) or 'no consumer'} on an older path; tonight's driver_news check requests their updates")
    return out


def _in_text(t, v):
    """Every value of the path appears in the set's text (as 1,009.45 / 1009.45 / 1,009.5 / 1009.5)."""
    def forms(x):
        return {f'{x:,.2f}', f'{x:.2f}', f'{x:,.1f}', f'{x:.1f}'}
    return all(any(f in t for f in forms(float(x))) for x in v.values())


def take(U, s):
    """Consumer finished round U: record which path its set uses. Returns flag lines."""
    _, ri, p = _set(U, s); t = open(p).read(); decl = ri.get('shared_inputs') or {}
    return update(lambda R: _take(R, U, s, t, decl))


def _take(R, U, s, t, decl):
    out = []
    for i, e in R['entries'].items():
        c = (e.get('consumers') or {}).get(s)
        if c is None: continue
        d = decl.get(i) or {}
        if d.get('round') == e['round'] or _in_text(t, e['values']):
            c.update(taken_round=e['round'], taken_values=dict(e['values']), taken_by=U, taken_utc=now())
        else:
            path = ', '.join(f"{k} {e['values'][k]:,.2f}" for k in e['labels'])
            out.append(f"shared input {i}: {s} {U} does not use {e['owner']}'s {e['round']} path ({path}); still on {c.get('taken_round')}")
    return out


def stale():
    """[{id, symbol, owner, round, taken_round, rows, how, values, requested_for}] for consumers on an older path."""
    R = load(); out = []
    for i, e in R['entries'].items():
        for s, c in (e.get('consumers') or {}).items():
            if not _same(c.get('taken_values'), e.get('values')):
                out.append(dict(id=i, symbol=s, owner=e['owner'], round=e['round'], taken_round=c.get('taken_round'),
                                taken_values=c.get('taken_values'), values=e['values'], rows=c.get('rows'), how=c.get('how'),
                                requested_for=c.get('requested_for')))
    return out


def mark_requested(i, s, rnd):
    def put(R):
        e = R['entries'][i]
        if s in (e.get('consumers') or {}): e['consumers'][s]['requested_for'] = rnd
        else: e.setdefault('tied_requested_for', {})[rnd] = s  # tie_stale(): the owner asked to re-take a company's own capex
    update(put)


# ---------------------------------------------------------------- one company, one number (2026-12-15)
# Kilian RULES 54, thread "Reconcile Meta and Amazon capex across models": the Big-4 path carried Meta 227.7 / 227.7 and Amazon
# 308.0 / 431.2 while META's and AMZN's own models had other numbers. An entry's `tied` map ({company: SYM}) names companies whose
# part of the owner's row must be that name's own model value: the owner's set stores them in the row's `components`
# ({company: {symbol, round, values}}), written from own_values() and compared with == (no tolerance).

def own_values(s, labels, D=None):
    """(round, {label: $B}) for name s's own model capex in its research round (the round its page is on), valued by
    model_engine on that round's supervisor set. Labels are calendar years (CY2027); the name's fiscal year must be the calendar year."""
    import shared_drivers, model_engine
    U = shared_drivers.current_round(s, D or dt.date.today().isoformat())
    if not U: raise ValueError(f'{s}: no research round found')
    S, ri, _ = _set(U, s)
    if not str((ri.get('base') or {}).get('fy_end', '')).endswith('-12-31'): raise ValueError(f'{s} {U}: fiscal year is not the calendar year')
    rows = model_engine.run_set(ri, S.get('as_of') or U)['base']['rows']
    v = {'CY' + r['label'][2:]: r['capex'] / 1000 for r in rows if str(r.get('label', '')).startswith('FY') and 'CY' + r['label'][2:] in labels}
    if set(v) != set(labels): raise ValueError(f'{s} {U}: capex rows missing for {sorted(set(labels) - set(v))}')
    return U, v


def held_values(s, labels, D=None):
    """own_values of a company other than the one being judged: worked out once while its options are (held.one_round)."""
    return held.get(('own_values', s, tuple(labels), D), lambda: own_values(s, labels, D))


def tie_problems(U, s, D=None):
    """Problems with owner s's round U against the tied companies' own models ([] when every tied part == the company's own)."""
    out = []
    for i, e in load()['entries'].items():
        if e['owner'] != s or not e.get('tied'): continue
        _, ri, _ = _set(U, s)
        row = next((d for d in ri.get('drivers') or [] if d.get('id') == e['row']), None) or {}
        comp = row.get('components') or {}
        for co, sym in e['tied'].items():
            r, v = held_values(sym, e['tied_labels'], D) if sym != s else own_values(sym, e['tied_labels'], D)
            c = comp.get(co) or {}
            if c.get('symbol') != sym or c.get('values') != v:
                out.append(f"{i}: {s} {U} carries {co} {c.get('values')} ({c.get('round')}), but {sym}'s own model "
                           f"(research round {r}) has {v}: one company, one number (RULES 54)")
    return out


def tie_stale(D=None):
    """Owners whose last finished round no longer carries a tied company's own model value, shaped like stale() items."""
    out = []
    for i, e in load()['entries'].items():
        if not e.get('tied') or not e.get('round'): continue
        p = tie_problems(e['round'], e['owner'], D)
        if p:
            import hashlib
            k = 'tied-' + hashlib.sha1('; '.join(p).encode()).hexdigest()[:10]  # one request per distinct mismatch
            out.append(dict(id=i, symbol=e['owner'], owner=', '.join(e['tied'].values()), round=k, taken_round=e['round'],
                            taken_values={}, values={}, rows=[e['row']], how='; '.join(p),
                            requested_for=k if k in (e.get('tied_requested_for') or {}) else None))
    return out


# ---------------------------------------------------------------- old path figures left in text (2026-12-16)
# Found by the Big-4 capex check: NVDA's 2026-12-04 round still said "hs_capex CY2027 997.16" in a thesis-trigger check and
# "+22.7% on the booked 997.16" in alternatives after the path moved twice (12-14, 12-15). gate_rounds.sweep only searched
# citation_audit corrections, and a path move by a fix build writes none. This compares every string of the owner's and each
# consumer's set with the entry's replaced paths (history) and flags a replaced value still quoted as if current. A string that
# also quotes the current value for that year, or says it describes an earlier booking ("before 2026-", "previous booking",
# "was booked"), is history and passes.
HIST_MARK = re.compile(r'booking before|booked before|before 20\d\d-\d\d-\d\d|previous booking|previously booked|was booked|'
                       r'path of the time|UPDATE 20\d\d-\d\d-\d\d', re.I)
TEXT_SKIP = {'citation_audit', 'judgment_calls_history', 'judgment_calls_resolved', 'changes', 'sources', 'set_review', 'gate',
             'corrections', 'text_frozen', 'rendered', 'source_trace'}  # source_trace records what each source said, not the path
DATED_LOG = re.compile(r'^(update_|booked_20\d\d|rebased_20\d\d|dropped)')  # dated logs of an earlier step


def _forms(x):
    return {f'{x:,.2f}', f'{x:.2f}'}


def stale_text(U, s):
    """[(id, old figure, json path, snippet)]: replaced values of a shared path still quoted as current in s's round U."""
    p = os.path.join(RUNS, U, s, 'supervisor.json')
    if not os.path.exists(p): return []
    S = json.load(open(p)); out = []
    for i, e in load()['entries'].items():
        if s != e['owner'] and s not in (e.get('consumers') or {}): continue
        cur = e.get('values') or {}
        old = {}
        for h in e.get('history') or []:
            for k, v in (h.get('values') or {}).items():
                if k in cur and round(float(v), DP) != round(float(cur[k]), DP): old.setdefault(k, set()).update(_forms(float(v)))
        if not old: continue
        strings = []
        def walk(x, path):
            if isinstance(x, dict):
                if x.get('answered') or x.get('answer') or x.get('decision') or x.get('decided') or str(x.get('status', '')).startswith('withdrawn'): return   # answered cards are rendered by code
                for k, v in x.items():
                    if k in TEXT_SKIP or 'history' in k or k.endswith('_before') or DATED_LOG.match(k): continue
                    walk(v, f'{path}.{k}' if path else k)
            elif isinstance(x, list):
                for j, v in enumerate(x): walk(v, f'{path}[{j}]')
            elif isinstance(x, str): strings.append((path, x))
        walk(S, '')
        for path, t in strings:
            if HIST_MARK.search(t): continue
            for k, fs in old.items():
                if any(f in t for f in _forms(float(cur[k]))): continue
                for f in fs:
                    m = re.search(r'(?<![\d.,])' + re.escape(f) + r'(?![\d])', t)
                    if m: out.append((i, f, path, t[max(0, m.start() - 60):m.end() + 60].replace('\n', ' ')))  # source: gate_rounds.sweep's snippet width
    return out


def brief(s):
    """Markdown section for SYM's update brief ('' when it uses no shared input)."""
    R = load(); ls = []
    for i, e in R['entries'].items():
        c = (e.get('consumers') or {}).get(s)
        if c is None: continue
        path = ', '.join(f"{k} {e['values'][k]:,.2f}" for k in e['labels'])
        st = ('current' if _same(c.get('taken_values'), e['values']) else
              f"OLDER: the base uses {', '.join(f'{k} {v:,.2f}' for k, v in (c.get('taken_values') or {}).items()) or 'an unrecorded path'} "
              f"({c.get('taken_round') or 'round unknown'})")
        ls.append(f"- `{i}` ({e.get('label', i)}), owner {e['owner']} gate-clean round {e['round']}: {path}. Used in this set by "
                  f"{', '.join(c.get('rows') or []) or 'see how'}: {c.get('how') or ''}. Base: {st}.")
    if not ls: return ''
    return ('\n\n## Shared inputs from other names\' models (shared_inputs.py; Kilian 2026-11-23: picked up automatically)\n\n'
            'These paths come from another name\'s gate-clean model. Use the owner\'s current path below wherever this set uses it '
            '(re-derive every figure built on it; cite the owner\'s round as runs/<round>/<owner>/supervisor.json) and write '
            '`reconciled_inputs.shared_inputs.<id> = {"owner": ..., "round": ...}` in the set. Do not re-research the path itself: '
            'a change to it belongs in the owner\'s model.\n\n' + '\n'.join(ls) + '\n')


def add(i, owner, row, labels):
    def put(R):
        if i in R['entries']: sys.exit(f'{i}: already registered')
        R['entries'][i] = dict(id=i, owner=owner, row=row, field='years', labels=labels, values=None, round=None, consumers={})
    update(put); print(f'{i}: registered; publish runs at {owner}\'s next finish (or `publish U {owner}` on its last finished round)')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['show']: print(json.dumps(load(), indent=1))
    elif a[:1] == ['stale']: print(json.dumps(stale(), indent=1))
    elif a[:1] == ['publish'] and len(a) == 3: print(json.dumps(publish(a[1], a[2].upper()), indent=1))
    elif a[:1] == ['take'] and len(a) == 3: print(json.dumps(take(a[1], a[2].upper()), indent=1))
    elif a[:1] == ['text'] and len(a) == 3:  # source: the command's own arguments (text U SYM)
        h = stale_text(a[1], a[2].upper()); [print(f'- {x[1]} ({x[0]}) at {x[2]}: ...{x[3]}...') for x in h]; sys.exit(1 if h else 0)
    elif a[:1] == ['brief'] and len(a) == 2: print(brief(a[1].upper()) or '(no shared inputs)')
    elif a[:1] == ['add'] and len(a) == 5: add(a[1], a[2].upper(), a[3], a[4].split(','))
    else: print(__doc__); sys.exit(1)
