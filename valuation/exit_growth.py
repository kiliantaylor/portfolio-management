"""Growth term of the exit multiple (Kilian 2026-11-10, thread "Adjust exit multiples for slowing growth": "yes use the split").

The k = 0.8 rule (peer median x (own NTM / median)^0.8) holds the multiple's growth context fixed. When forward growth slows
(or speeds up) between now and the horizon, the horizon multiple is scaled by

    factor = exp(0.193 x (dG_cons + 0.00165) + 0.097 x (dG_ours - dG_cons))

  G(t)    forward EPS growth FY2/FY1 - 1 as I/B/E/S maps it at date t (FY1 = first fiscal year not yet reported; a year is
          treated as reported 50 days after its end).
  dG      G(horizon) - G(as_of). dG_ours from the set's own NOPAT path; dG_cons from consensus EPS (data/estimates/SYM.json,
          nasdaq_est.py, Zacks via Nasdaq.com), years matched by fiscal year end.
  0.193   slope of the k-rule miss on the slowdown expected at t (WRDS 2005-24 walk-forward; t 3.6; 2000-02 bust 0.26).
  0.097   surprise slope 0.457 x forecaster hit rate 0.212 (share of an analyst's growth gap to consensus that comes true,
          I/B/E/S 2000-23): the part of our path that differs from consensus counts for less.
  0.00165 pooled mean expected dG (centres the term).
Evidence: wrds/results/exit_multiple_growth/README.md. A PEG rule and the cross-sectional slope were tested and rejected.
The factor multiplies every horizon multiple (P/E, EV/EBITDA, EV/sales, EV/EBIT, SOTP segment multiples; FCF yield is divided);
the P/E test is applied to EV multiples as a stated extension. If consensus lacks a year or is distorted (one-off gains in
FY1, e.g. GOOGL's stake marks), pass --no-consensus: the whole of dG_ours then takes 0.193 (flag it).
Record in the set as comps_summary.growth_term {factor, dG_ours, dG_cons, consensus_source, retrieved_utc} and apply it to the
multiple values; a factor that moves the research target (12m) by more than 5% is a card (judgment_check.py).

  python3 exit_growth.py SYM [ROUND] [--no-consensus]     prints the factor and the engine-sized effect on the live set
  python3 exit_growth.py sync U SYM                       re-runs the booked factor on the set's profit path as it stands and
                                                          carries it into the multiples; the consensus change stays as booked
  python3 exit_growth.py book U SYM                       books the newest consensus read when the booked one is older than the round;
                                                          run `exit_growth.py SYM U` first, it prints without writing. A distorted year:
                                                          --no-consensus by hand. On a live round: name_update.py fix U SYM exit_growth.py book U SYM

Kept current by code (2026-12-22: AVGO booked 0.9882 on a profit path that later fixes changed; COHR, DY, SNOW, AMZN, VST, T and
NFLX the same). derived_sync.py runs sync after every fix's build and before each gate round; finish and fix refuse a stale factor (last_step.py 'growth factor').
The set records which figures were built with the factor (growth_term.carried, not_carried); a held round: data/multiple_remark.json growth_held.
FY1 at the horizon is the fiscal year after today's FY1, always: the horizon is one year on. Mapping each date by the 50 days
alone put both on the same year when the set's base year had just been reported (AMAT 2026-11-24: dG 0, factor 1.0003).
growth_term.fy1 = the fiscal year end the booked consensus change starts from; only a consensus run writes it.
"""
import sys, json, math, copy, datetime as dt, os, re
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
B_EXP, B_DIFF, MEAN, REP = 0.193, 0.457 * 0.212, -0.00165, 50  # source: wrds/results/exit_multiple_growth/README.md


def _fy1(ends, t):
    for j, e in enumerate(ends):
        if e + dt.timedelta(days=REP) > t: return j


def term(dO, dC):
    """The factor from our growth change and consensus's (None: the whole of ours takes the consensus slope)."""
    return math.exp(B_EXP * ((dC if dC is not None else dO) - MEAN) + (B_DIFF * (dO - dC) if dC is not None else 0))


def factor(mi, as_of, sym, use_consensus=True):
    import model_engine as me
    rows = me.project(me.resolve_drivers(me.apply_buyback_reprice(mi)[0]))
    fy0 = dt.date.fromisoformat(mi['base']['fy_end'])
    ends = [fy0 + dt.timedelta(days=round(365.25 * r['i'])) for r in rows]
    j0 = _fy1(ends, dt.date.fromisoformat(as_of)); jH = None if j0 is None else j0 + 1  # the horizon is one year on
    if j0 is None or jH + 1 >= len(rows): raise ValueError(f'{sym}: projection too short for G at the horizon')
    e = [r['nopat'] for r in rows]
    if min(e[j0:jH + 2]) <= 0: raise ValueError(f'{sym}: our profit is not positive in a year the growth rates read: no factor can be worked out; put it to Kilian')
    G = lambda j: e[j + 1] / e[j] - 1
    dO = G(jH) - G(j0); out = dict(G_now_ours=G(j0), G_H_ours=G(jH), dG_ours=dO, fy1=ends[j0].isoformat()[:7], years=[r.get('label') for r in rows])
    dC = None
    if use_consensus:
        f = os.path.join(HERE, 'data', 'estimates', f'{sym}.json')
        d = json.load(open(f)); recs = [r for r in d['records'] if r.get('horizon') == 'fiscal year' and r.get('eps_estimate_average')]
        def cons(endd):
            best = min(recs, key=lambda r: abs((dt.date.fromisoformat(r['date']) - endd).days), default=None)
            return float(best['eps_estimate_average']) if best and abs((dt.date.fromisoformat(best['date']) - endd).days) <= 40 else None  # source: fiscal-period date window (RULES 54)
        c = [cons(x) for x in ends]
        need = [j0, jH, jH + 1]
        if all(c[j] is not None and c[j] > 0 for j in need):
            dC = (c[jH + 1] / c[jH] - 1) - (c[j0 + 1] / c[j0] - 1)
            out.update(G_now_cons=c[j0 + 1] / c[j0] - 1, G_H_cons=c[jH + 1] / c[jH] - 1, dG_cons=dC,
                       consensus_source=d.get('source', ''), retrieved_utc=d.get('retrieved_utc'))
        else: out['flag'] = 'consensus missing a year: whole dG_ours at 0.193'
    else: out['flag'] = 'consensus not used (--no-consensus): whole dG_ours at 0.193'
    out['factor'] = term(dO, dC)
    return out


def scaled(mi, f):
    mi = copy.deepcopy(mi)
    hms = (mi.get('horizon_multiples') or []) + ([mi['horizon_multiple']] if mi.get('horizon_multiple') else [])
    for h in hms: h['value'] = h['value'] / f if h['metric'] == 'FCF yield' else h['value'] * f
    for s in mi.get('segments') or []: s['multiple'] *= f
    return mi


def booked(S):
    """The set's growth_term record (its model inputs, or the top level as NFLX keeps it), or None."""
    for o in ((S.get('model') or {}).get('reconciled_inputs') or {}, S):
        g = (o.get('comps_summary') or {}).get('growth_term')
        if isinstance(g, dict) and g.get('factor') is not None: return g
    return None


def _spec():
    import multiple_remark as MR
    return json.load(open(MR.SPEC))


def _hold(spec, U, sym):
    h = ((spec or _spec()).get('growth_held') or {}).get(sym) or {}
    return h if h.get('round') == U else None


def refreshed(S, U, sym):
    """The booked term on the set's profit path as it stands: dict(factor, dG_ours, G_now_ours, G_H_ours, fy1), rounded as booked."""
    o = factor(S['model']['reconciled_inputs'], U, sym, False); g = booked(S)
    return dict(factor=round(term(o['dG_ours'], g.get('dG_cons')), 4), dG_ours=round(o['dG_ours'], 4), G_now_ours=round(o['G_now_ours'], 4),
                G_H_ours=round(o['G_H_ours'], 4), fy1=o['fy1'])


# growth_term.carried = {figure: {pre, fixed, booked}}: every figure built with the factor, and what it was before it. A figure is an exit
# leg, segment or SOTP part (multiple_remark's leg key) or 'adj:' + the start of an adjustment's name. growth_term.not_carried = {figure: why}.
def _place(mi, key):
    """(node, field, kind) of a figure; kind 'x' multiple, 'y' yield, 'm' $M."""
    import multiple_remark as MR
    if key.startswith('adj:'):
        a = next((a for a in mi.get('adjustments') or [] if a['name'].startswith(key[4:])), None)
        return (a, 'value', 'm') if a else (None, None, None)
    n, k = MR.locate(mi, dict(sotp=key[5:])) if key.startswith('sotp:') else MR.leg_node(mi, key)
    return n, k, 'y' if n is not None and n.get('metric') in MR.YIELD else 'x'


def _with(c, f, kind):
    """A figure's booked value from its record: pre x factor, a yield pre / factor, an adjustment fixed + pre x factor."""
    v = c['pre'] / f if kind == 'y' else float(c.get('fixed') or 0.0) + c['pre'] * f
    return round(v, 1 if kind == 'm' else 6)


def _figures(mi):
    import multiple_remark as MR
    return MR.set_legs(mi) + ['adj:' + a['name'] for a in mi.get('adjustments') or []]


def _alts(S, g, coupled):
    """Every alternative's patch on a figure that carries the factor: (item, alternative, patch, kind, node, field, adjustment)."""
    import multiple_remark as MR
    mi = S['model']['reconciled_inputs']; P = [_place(mi, k) for k in g.get('carried') or {}] + [(*MR.coupled_node(mi, c), 'm') for c in coupled]
    for it, a, pt in MR._alt_patches(S):
        pk = MR._parent(pt.get('path', '')); n = MR._node(mi, pk[0]) if pk else None
        for node, k, kind in P:
            if n is not None and n is node and pk[1] == k: yield it, a, pt, kind, node, k


def _utc(t): return dt.datetime.fromisoformat(str(t).replace('Z', '+00:00'))


def due(U, sym, S, spec=None, created=None, snap=None):
    """[] when the factor was worked out at this round, else one line. A new round starts from the last one's set and would otherwise finish
    with no factor (APP, BKNG and GOOGL 2026-11) or with one on an older consensus. An older read stands only when a fetch after the round
    started is on record as giving no EPS (nasdaq_est.save: eps_error, at revenue_retrieved_utc). created, snap: given by the tests."""
    import multiple_remark as MR
    mi = (S.get('model') or {}).get('reconciled_inputs') or {}; g = booked(S); spec = spec or _spec()
    if not MR.set_legs(mi) or _hold(spec, U, sym) or (g or {}).get('applied') is False: return []
    if g is None: return ['no growth_term: METHOD.md applies the growth factor to the exit multiples at every update round']
    if g.get('dG_cons') is None: return []  # its whole input is our own path, which problems() checks
    created = created or json.load(open(os.path.join(HERE, 'runs', U, sym, 'update.json')))['created_utc']; read = g.get('retrieved_utc')
    if read and _utc(read) >= _utc(created): return []
    if snap is None:
        p = os.path.join(HERE, 'data', 'estimates', f'{sym}.json'); snap = json.load(open(p)) if os.path.exists(p) else {}
    tried = snap.get('revenue_retrieved_utc')
    if read and snap.get('eps_error') and tried and _utc(tried) >= _utc(created) and snap.get('retrieved_utc') == read:
        print(f'{sym}: growth factor on the consensus of {read[:10]}: the EPS source gave nothing on {tried[:10]}'); return []
    return [f"the growth factor's consensus was read {read or '(time not recorded)'}, before this round started ({created}): run nasdaq_est.py {sym}, then exit_growth.py {sym} {U} to read it and exit_growth.py book {U} {sym} to book it"]


def _about(it): return re.search(r'growth[ _](?:term|factor)', str(it.get('item')), re.I)  # an item about the factor itself: its patches record {factor}


def problems(U, sym, S, spec=None):
    """Why the booked factor cannot stand on this round, [] when it can. A held round is not a problem: its own update settles it."""
    import multiple_remark as MR
    g = booked(S); spec = spec or _spec()
    if g is None or g.get('applied') is False or _hold(spec, U, sym): return []
    P = []; n = refreshed(S, U, sym); mi = S['model']['reconciled_inputs']; f = g['factor']; C = g.get('carried'); cp = (spec.get('coupled') or {}).get(sym) or []
    if g.get('dG_cons') is not None and g.get('fy1') != n['fy1']:
        P.append(f"the booked consensus growth change starts from fiscal year {g.get('fy1') or '(not recorded)'}, today's FY1 is {n['fy1']}: run exit_growth.py {sym} {U} on consensus and book it")
    elif n['factor'] != f: P.append(f"growth factor booked {f}, on the set's profit path it is {n['factor']}")
    if not C: return P + ['growth_term.carried does not say which figures were built with the factor']
    P += [f'growth_term.not_carried {k!r} names no one figure' for k in g.get('not_carried') or {} if sum(x.startswith(k) for x in _figures(mi)) != 1]
    said = list(C) + list(g.get('not_carried') or {}) + ['adj:' + c['target'] for c in cp if c.get('kind', 'adjustment') == 'adjustment']
    P += [f'{x} is neither in growth_term.carried nor in growth_term.not_carried' for x in _figures(mi) if not any(x.startswith(k) for k in said)]
    for key, c in C.items():
        node, k, kind = _place(mi, key)
        if node is None: P.append(f'growth_term.carried {key} is not in the set'); continue
        b = MR.booked_of(node, k)
        if not b == c['booked'] == _with(c, f, kind): P.append(f"{key} is booked at {b}, its record says {c['booked']} and pre {c['pre']} x {f} is {_with(c, f, kind)}: record it again as built, or move it to not_carried")
    for it, a, pt, kind, node, k in _alts(S, g, cp):
        r = pt.get('growth') or {}; at = f"{it.get('item')}: {a.get('aid')}: {pt['path']}"
        if 'value' not in pt:
            if 'scale' in pt and (_about(it) or 'factor' in r) and ('factor' not in r or pt['scale'] != r['factor'] / f): P.append(f'{at}: a scale about the growth factor records {{factor}} and is factor / {f}')
        elif not ('pre' in r or r.get('not_carried')): P.append(f'{at}: growth = {{pre}} or {{not_carried: why}} is missing')
        elif 'pre' in r and pt.get('struck_value', pt['value']) != _with(r, f, kind): P.append(f"{at}: struck at {pt.get('struck_value', pt['value'])}, pre {r['pre']} with {f} is {_with(r, f, kind)}")
    return P


_QUOTE = re.compile(r"(?<!\w)'[^']{1,160}'(?!\w)")


def _swap(text, pairs):
    """Old printed figures -> new ones, never inside a quotation. A bare number only in a text about growth; elsewhere a multiple needs
    its x, so a price, or a segment's name inside a path, with the same digits stays."""
    pairs = {a: b for a, b in pairs.items() if a.endswith('x') or 'growth' in text.lower()}
    if not pairs: return text
    q = [m.span() for m in _QUOTE.finditer(text)]
    pat = re.compile('|'.join(rf'(?<![\d.,]){re.escape(a)}(?!\d|\.\d)' for a in sorted(pairs, key=len, reverse=True)))
    return pat.sub(lambda m: m[0] if any(a <= m.start() < b for a, b in q) else pairs[m[0]], text)


_LEAD = re.compile(r'UPDATE \d{4}-\d\d-\d\d: growth factor (?:re-run|put on)')


def _lead(text, line):
    """`line` in front of the text. The text stays word for word: its peers and rule still stand, and its sums are those of their date.
    An earlier line of this kind goes behind PREVIOUS:, where replaced text belongs."""
    import relative_dates as R
    if not _LEAD.match(text): return f'{line} || {text}'
    old, _, rest = text.partition(' || '); cur = R._current(rest); hist = rest[len(cur):]
    return f"{line} || {cur.removesuffix(' || ')} || PREVIOUS: {old}" + (f" || {hist.partition(':')[2].strip()}" if hist else '')


def sync(S, U, sym, spec=None, today=None, to=None, prior=None):
    """Rebuild every figure that carries the factor from its own pre-growth figure and the refreshed factor (in place), with the typed
    alternatives and the text. Returns printed lines, [] when nothing moved. The consensus change and the nightly multiplier stay.
    to: on a copy only, puts the figures back to a factor the set had before (decision_proof compares with what a card showed).
    prior: {dG_cons, retrieved_utc} the consensus change replaced (book_consensus), for the text and growth_term.previous."""
    import multiple_remark as MR
    g = booked(S)
    if g is None or g.get('applied') is False: return []
    spec = spec or _spec(); today = today or dt.date.today().isoformat(); n = refreshed(S, U, sym) if to is None else dict(factor=to, **{k: g.get(k) or 0.0 for k in ('dG_ours', 'G_now_ours', 'G_H_ours')}); f0, f1 = g['factor'], n['factor']; h = None if to is not None else _hold(spec, U, sym)
    if h: return [f"{sym}: growth factor held at {f0}, the profit path gives {f1} ({h['why']})"] if f1 != f0 else []
    rec = {k: n[k] for k in ('dG_ours', 'G_now_ours', 'G_H_ours')}
    first = g.get('first', False)  # the factor goes on for the first time: the figures were built without it, so f0 is 1
    if f1 == f0:
        g.pop('first', None)
        if g.get('dG_ours') != n['dG_ours']: g.update(rec)
        return []
    bad = [p for p in problems(U, sym, S, spec) if not p.startswith('growth factor booked')]
    if bad: return [f'{sym}: growth factor not refreshed: {p}' for p in bad]
    mi = S['model']['reconciled_inputs']; cp = (spec.get('coupled') or {}).get(sym) or []; L = [f"{sym}: growth factor {f0} -> {f1} (our growth change {n['dG_ours']:+.4f})"]
    on = f"the consensus of {g['retrieved_utc'][:10]}" if prior else "the set's current profit path"; old = f", was {prior['dG_cons']:+.4f} on the consensus of {(prior['retrieved_utc'] or '')[:10] or 'a time not recorded'}" if prior else ''
    head = ((f"UPDATE {today}: growth factor put on, this round was built without it (METHOD.md 'Growth term', exit_growth.py): x{f1:.4f} (our growth change {n['dG_ours']:+.4f}; " if first else
             f"UPDATE {today}: growth factor re-run on {on} (exit_growth.py): x{f1:.4f} in place of x{f0:g} (our growth change {n['dG_ours']:+.4f}, was "
             + (f"{g['dG_ours']:+.4f}" if g.get('dG_ours') is not None else 'not recorded') + '; ')
            + (f"consensus change {g['dG_cons']:+.4f}{old})" if g.get('dG_cons') is not None else 'no consensus used)'))
    alts = list(_alts(S, g, cp)); was = {}; moved = {}; pairs = {} if first else {f'{f0:.4f}': f'{f1:.4f}', f'{f0:g}': f'{f1:.4f}'}  # an old factor of 1 would match any 1 in a text
    rows = mi.get('inputs_detail') or []; front = lambda o, k, line: o.__setitem__(k, _lead(str(o.get(k) or ''), line))
    g.pop('first', None)
    if not first: g['previous'] = dict(factor=f0, dG_ours=g.get('dG_ours'), until=today, **(prior or {}))
    g.update(rec, factor=f1, refreshed=today)
    for key, c in g['carried'].items():
        node, k, kind = _place(mi, key); b0, b1 = c['booked'], _with(c, f1, kind); rm = MR.live_remark(node, k); was[id(node)] = b0; c['booked'] = b1
        if rm:
            if rm.get('offset'): rm['growth'] = f1
            rm['booked_value'] = b1; node[k] = rm['value'] = MR.remark_value(b1, rm['multiplier'], rm.get('offset', 0.0), rm.get('growth', 1.0), kind == 'y')
        else: node[k] = b1
        pr = dict(x=lambda v: f'{v:.4f}x', y=lambda v: f'{100 * v:.4f}%', m=lambda v: f'{v:,.1f}')[kind]
        line = f'{head}. Booked {pr(b0)} -> {pr(b1)}' + (f', live {pr(node[k])}.' if rm else '.') + (' The text after this line is the calculation before the factor.' if first else ' The text after this line is the calculation before the re-run.'); L.append(f'{sym}: {key} booked {pr(b0)} -> {pr(b1)}, live {pr(node[k])}')
        front(node, 'peer_basis' if 'metric' in node else 'note', line)
        for row in rows:
            v = row.get('value')
            if kind == 'm': hit = str(row.get('input')).startswith(key[4:])
            else: hit = v == b0 if isinstance(v, (int, float)) else isinstance(v, str) and kind == 'x' and _swap(v, {f'{b0:g}x': '#', f'{b0:.2f}x': '#'}) != v
            if not hit: continue
            if not isinstance(v, str): row['value'] = b1
            elif kind == 'm': row['value'] = v.replace(f'{b0:,.1f}', f'{b1:,.1f}')
            front(row, 'derivation', line)
        if kind == 'x': pairs.update({f'{b0:g}{e}': f'{b1:.2f}{e}' for e in ('', 'x')} | {f'{b0:.2f}{e}': f'{b1:.2f}{e}' for e in ('', 'x')})
        if kind == 'y': pairs[f'{100 * b0:.2f}%'] = f'{100 * b1:.2f}%'
        if kind == 'm':
            for it in S.get('judgment_alternatives') or []:
                if str(it.get('item')).startswith(key[4:]) and isinstance(it.get('booked'), str): front(it, 'booked', line)
    for c in cp:
        node, k = MR.coupled_node(mi, c); b0 = MR.booked_of(node, k); day = (node.get('remark') or {}).get('date')
        b1 = round(float(c.get('fixed', 0.0)) + sum(float(t['coef']) * MR.booked_of(*MR.leg_node(mi, t['leg'])) for t in c['terms']), 1)
        if b1 == b0: continue
        was[id(node)] = b0; moved[id(node)] = (float(c.get('fixed', 0.0)), b0, b1); node[k] = b1; ks = list(node); node.pop('remark', None); x = MR.remark_coupled(mi, c, day) if day else {}; [node.__setitem__(f, node.pop(f)) for f in ks if f in node]  # keys stay in the saved order: the save refused Abbott's set for it (2026-12-29)
        if x.get('error'): raise ValueError(x['error'])
        L.append(f"{sym}: {c['target']} booked {b0:,.1f} -> {b1:,.1f}, live {node[k]:,.1f}")
    for it, a, pt, kind, node, k in alts:
        r = pt.get('growth') or {}
        if 'factor' in r: pt['scale'] = r['factor'] / f1
        elif 'value' in pt and id(node) in was:
            if 'pre' in r:
                w = 'struck_value' if 'struck_value' in pt else 'value'; v0 = pt[w]; pt[w] = _with(r, f1, kind)
                if kind == 'x': pairs[f'{v0:.4f}'] = f'{pt[w]:.4f}'
            elif id(node) in moved and pt[('struck_value' if 'struck_value' in pt else 'value')] is not None and moved[id(node)][1] != moved[id(node)][0]:
                w = 'struck_value' if 'struck_value' in pt else 'value'; own = (a.get('coupled') or {}); fx, x0, x1 = moved[id(node)]  # its dollar amount stays, the multiple under it moved
                fx_ = next((float(v['fixed']) for t, v in own.items() if 'fixed' in v and str(node.get('name')).startswith(t)), fx); pt[w] = round(fx_ + (pt[w] - fx_) * (x1 - fx) / (x0 - fx), 1)
            if 'struck_on' in pt: pt['struck_on'] = MR.booked_of(node, k)
    own = [k[4:] for k in g['carried'] if k.startswith('adj:')]
    for o, k, name in [(x, 'value', x.get('input')) for x in rows] + [(x, 'booked', x.get('item')) for x in S.get('judgment_alternatives') or []]:
        if isinstance(o.get(k), str) and not any(str(name).startswith(x) for x in own): o[k] = _swap(o[k], pairs)
    MR.follow_alts(S, sym, spec)
    return L


CARD = 0.05  # source: METHOD.md 'Growth term': a factor that moves the research target (12m) by more than 5% goes to Kilian


def book_consensus(S, U, sym, spec=None, today=None, created=None, snap=None):
    """Book the newest consensus read (data/estimates/SYM.json) in a set whose booked read is older than its round, in place, through sync.
    Returns printed lines; ValueError with the set untouched when it cannot or must not be booked. created, snap: given by the tests."""
    import model_engine as me
    g = booked(S); spec = spec or _spec(); today = today or dt.date.today().isoformat()
    if g is None: raise ValueError(f'{sym}: no growth_term to book a consensus in: METHOD.md applies it at every update round')
    if g.get('applied') is False: raise ValueError(f"{sym}: the growth factor is not applied, by Kilian's card")
    if _hold(spec, U, sym): raise ValueError(f"{sym}: growth factor held ({_hold(spec, U, sym)['why']})")
    if g.get('dG_cons') is None: raise ValueError(f'{sym}: the booked factor uses no consensus; whether it should is a choice to make by hand')
    o = factor(S['model']['reconciled_inputs'], U, sym)
    if o.get('dG_cons') is None: raise ValueError(f"{sym}: {o['flag']}")
    if g.get('fy1') == o['fy1'] and not due(U, sym, S, spec, created, snap): return [f"{sym}: the booked consensus read {str(g.get('retrieved_utc'))[:10]} belongs to this round, nothing to book"]
    if g.get('retrieved_utc') and _utc(o['retrieved_utc']) <= _utc(g['retrieved_utc']) and g.get('fy1') == o['fy1']: return [f"{sym}: no consensus read newer than the booked {g['retrieved_utc'][:10]}: run nasdaq_est.py {sym}"]
    with open(os.path.join(HERE, 'data', 'estimates', f'{sym}.json')) as f:
        eps = {r['date']: float(r['eps_estimate_average']) for r in json.load(f)['records'] if r.get('horizon') == 'fiscal year' and r.get('eps_estimate_average')}
    was = {k: g.get(k) for k in ('dG_cons', 'retrieved_utc')}; f0 = g['factor']; T = copy.deepcopy(S); n = booked(T); show = ' / '.join(f'{v:g}' for v in eps.values())
    n.update({k: round(o[k], 4) for k in ('dG_cons', 'G_now_cons', 'G_H_cons')}, fy1=o['fy1'], consensus_source=o['consensus_source'], retrieved_utc=o['retrieved_utc'], consensus_eps=eps)
    if n.get('note'): n['note'] = f"UPDATE {today}: consensus change {n['dG_cons']:+.4f} on the consensus of {o['retrieved_utc'][:10]}, EPS {show}; was {was['dG_cons']:+.4f}. || PREVIOUS: {n['note']}"
    L = sync(T, U, sym, spec, today, prior=was); bad = problems(U, sym, T, spec)
    if bad: raise ValueError(f'{sym}: not booked: ' + '; '.join(bad))
    if n['factor'] == f0: n['previous'] = dict(factor=f0, dG_ours=g.get('dG_ours'), until=today, **was)
    bare = copy.deepcopy(T); sync(bare, U, sym, spec, today, to=1.0)
    v, v0 = (me.value(copy.deepcopy(x['model']['reconciled_inputs']), U)['horizon_value'] for x in (T, bare)); e = v / v0 - 1
    whole = f'{sym}: research target (12m) {v:.2f} with the factor {n["factor"]}, {v0:.2f} without it: {100 * e:+.2f}%'
    if abs(e) > CARD: raise ValueError(f"{whole}. Over 5% goes to Kilian as a card (METHOD.md 'Growth term'); nothing was booked")
    S.clear(); S.update(T)
    return [f"{sym}: consensus of {o['retrieved_utc'][:10]}, EPS {show}: growth now {o['G_now_cons']:+.4f}, at the horizon {o['G_H_cons']:+.4f} (booked before: {g.get('G_now_cons')}, {g.get('G_H_cons')}, read {str(was['retrieved_utc'])[:10]}). "
            'A year distorted by a one-off belongs on --no-consensus instead'] + (L or [f'{sym}: growth factor {f0}, unchanged']) + [whole]


def run(U, sym, how=None):
    """sync the round's supervisor.json on disk; the printed lines."""
    import alt_trim
    p = os.path.join(HERE, 'runs', U, sym, 'supervisor.json'); raw = open(p, 'rb').read(); S = json.loads(raw); L = (how or sync)(S, U, sym)
    if S != json.loads(raw): open(p, 'wb').write(alt_trim.dump(S, raw))
    return L


if __name__ == '__main__':
    import cli_words; cli_words.only('SYM [D] [--no-consensus]', 'sync D SYM', 'book D SYM')
    import name_update as nu, model_engine as me
    if sys.argv[1:2] == ['sync']:
        import model_freeze; model_freeze.check(sys.argv[3], 'exit_growth.py sync')
        print('\n'.join(run(sys.argv[2], sys.argv[3])) or 'growth factor current'); sys.exit()
    if sys.argv[1:2] == ['book']:
        import model_freeze; model_freeze.check(sys.argv[3], 'exit_growth.py book')
        try: print('\n'.join(run(sys.argv[2], sys.argv[3], book_consensus)))
        except ValueError as e: sys.exit(f'REFUSED: {e}')
        sys.exit()
    a = [x for x in sys.argv[1:] if not x.startswith('--')]; sym = a[0]
    rd = a[1] if len(a) > 1 else nu.rounds(sym)[-1]; mi = nu._set_of(rd, sym)
    o = factor(mi, rd, sym, '--no-consensus' not in sys.argv)
    base = me.value(mi, rd)['horizon_value']; v = me.value(scaled(mi, o['factor']), rd)['horizon_value']
    o.update(round=rd, live=round(base, 2), adjusted=round(v, 2), effect_pct=round(100 * (v / base - 1), 2))
    print(json.dumps({k: (round(x, 4) if isinstance(x, float) else x) for k, x in o.items()}, indent=1))
