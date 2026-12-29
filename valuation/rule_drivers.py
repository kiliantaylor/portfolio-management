"""Rule drivers: a driver whose forecast value is DEFINED by a rule on the rest of the build is computed by code, never typed
(Kilian 2026-11-25, NVDA and DY used all 3 gate rounds again: "why are you still running out of gate rounds" / "fix this so
it doesn't happen again").

What went wrong: NVDA's supply_floor factor k is a rule (Kilian card 2026-11-18 'Floor as a level (FY28-29)'):
k = max(1, (FY28 floor - FY28 Edge) / FY28 Data Center as built). 65 of the set's judgment alternatives stored a hand-computed k
for their own build in the patch (plus a hand-written supply_floor_note). Every time the Data Center build moved, all of them
went stale: after the 2026-11-24 'Other' region booking about 40 still carried a k re-based from an older booked k (0.9% off),
which is why the Nov 10 card showed +0.94% where the floor makes it 0.00%, and why rounds 1-3 kept finding stale k values in
alternatives, cards and derivations.

Now: the driver carries a `rule`, and code computes the value
  - for the booked set: `sync D SYM` writes the rule's value into the driver's quarters (and base / years) and a code-written
    `rule_trace` sentence; judgment_check.check refuses (rule-stale) while the stored value differs from the rule;
  - for every judgment alternative: judgment_check.apply_patches applies the patch, then the rule on the patched build, so an
    alternative never stores the factor. `size` records the computed value under the alternative's `derived`;
  - an alternative outside the rule driver's own item that still patches the factor is refused (rule-hardcoded): drop that
    patch, or patch the rule itself (drivers[id=ID].rule.expr / .first / .last) for a different rule. The rule driver's own
    item may still patch the factor directly (e.g. "no floor: k = 1.00").
The engine itself is unchanged: it values the stored quarters, and scenario moves keep the booked factor as before.

drivers[].rule = {
  "kind": "fy_floor",
  "segment": "Data Center",        # the segment the factor multiplies (driver_build.quarters.segments)
  "year": "FY2028",                # the fiscal year the rule is measured on (labels, so a year roll does not move it)
  "first": "Q1 FY2028", "last": "Q4 FY2029",   # the quarters that take the value (inclusive)
  "neutral": 1.0,                  # the factor's no-effect value: the build "as built" is measured with it
  "expr": "max(1, (203000/(1-gm) - other)/seg)",
  "what": "the rule in words, with its card / source"}
expr names: seg = the segment's revenue in `year` with the factor at neutral; other = the year's other revenue;
rev = seg + other; every driver id = its aggregate over `year`; min, max, abs, sqrt, log, exp.

Quarter-path kinds (Kilian 2026-12-03, SNOW Q4 FY27 opex card sized ~0%: "near quarters should inform the forward path"): a driver
typed per quarter as a ratio (opex % of revenue, product GM) cut every link from a near quarter to the next year, so a different
Q4 never reached FY28 and the near-quarter card sized to ~0%. These kinds start the path from the quarter before `first` as it
stands (booked or patched), so a near-quarter change carries forward:
  {"kind": "q_level_growth", "first": "Q1 FY2028", "last": "Q4 FY2028", "g": 0.037, "denominator": "revenue", "what": ...}
      the driver is a ratio of a dollar level to the denominator; level$[q] = driver[q] x denominator[q] (the quarter build's
      revenue, or a segment's revenue when denominator names one); for q = first..last
      driver[q] = level$[q-1] x (1 + g) / denominator[q]   (g = the sourced quarterly dollar growth; never a reused q/q step).
      The denominator must not depend on the driver itself (it is read from one resolve of the build as it stands).
  {"kind": "q_glide", "first": "Q1 FY2028", "last": "Q4 FY2028", "to": "Q1 FY2029", "what": ...}
      the driver moves in equal steps from its value in the quarter before `first` to its stored value in `to` (a later
      quarter whose value is set elsewhere, e.g. a decided card): driver[q] = v0 + (v_to - v0) x i / n, i = 1.., n = steps.
`derived` (judgment_check size) for these kinds = the value at `last` (the path's exit). Alternatives patch the rule
(drivers[id=ID].rule.g / .to / .first / .last) or set the quarters directly in the driver's own item (the patch wins).

Registry (driver_models/rule_drivers.json): {SYM: {DRIVER_ID: {rule, convert: [{item, build_starts | build_has, patch | add}]}}}.
`install D SYM` (name_update.py start, and the pre-gate self-check) puts a registered rule on a set that lacks it, strips the
hand factor patches (and supply_floor_note-style notes) from alternatives outside the driver's own item, swaps the listed
own-item alternatives onto rule patches (`patch`), and appends a rule patch (`add`) to a listed build that needs its own rule.
The patch as it was is kept under patch_before_rule. Idempotent.

    python3 rule_drivers.py show D SYM       each rule driver: stored vs rule value, and the trace
    python3 rule_drivers.py sync D SYM       write the rule value into the booked set (then re-size: judgment_check.py size)
    python3 rule_drivers.py install D SYM    install registered rules on this round's set
    python3 rule_drivers.py check D SYM      problems (exit 1 if any)
Tests: test_rule_drivers.py
"""
import copy, json, math, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
sys.path.insert(0, HERE)
REG = os.path.join(HERE, 'driver_models', 'rule_drivers.json')
FUN = dict(min=min, max=max, abs=abs, sqrt=math.sqrt, log=math.log, exp=math.exp)
NEED = ('segment', 'year', 'first', 'last', 'expr')
NEED_BY = {'fy_floor': NEED, 'q_level_growth': ('first', 'last', 'g'), 'q_glide': ('first', 'last', 'to')}
KINDS = tuple(NEED_BY)


def kind(r): return str((r or {}).get('kind') or 'fy_floor')
DP = 6          # stored precision of a rule value (the sets store factors to 6 places)


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _path(D, s): return os.path.join(RUNS, D, s, 'supervisor.json')


def _RI(d): return ((d or {}).get('model') or {}).get('reconciled_inputs') or {}


def rule_drivers(RI):
    return [x for x in RI.get('drivers') or [] if isinstance(x, dict) and isinstance(x.get('rule'), dict)]


def _lab(s): return re.sub(r'\s+', ' ', str(s or '')).strip().upper()


def span(RI, r):
    """(a, b, fy): the quarter slice [a:b) that takes the value and the model-year index the rule is measured on (fy_floor;
    None for the quarter-path kinds)."""
    Q = RI.get('quarters') or {}; L = [_lab(x) for x in Q.get('labels') or []]
    kd = kind(r)
    if kd not in NEED_BY: raise ValueError(f'rule kind {kd!r} is not one of {KINDS}')
    miss = [k for k in NEED_BY[kd] if r.get(k) in (None, '')]
    if miss: raise ValueError(f'rule lacks {miss}')
    if _lab(r['first']) not in L or _lab(r['last']) not in L: raise ValueError(f"rule quarters {r['first']}..{r['last']} are not in quarters.labels")
    a, b = L.index(_lab(r['first'])), L.index(_lab(r['last'])) + 1
    if a >= b: raise ValueError('rule first quarter is after its last')
    if kd != 'fy_floor':
        if a < max(int(Q.get('actual', 4)), 5): raise ValueError(f"rule first quarter {r['first']} is reported (or has no forecast quarter before it): the rule sets forecast quarters only")
        if kd == 'q_level_growth':
            try: float(r['g'])
            except (TypeError, ValueError): raise ValueError(f"rule g {r['g']!r} is not a number")
        if kd == 'q_glide' and (_lab(r['to']) not in L or L.index(_lab(r['to'])) < b): raise ValueError(f"rule to {r['to']!r} is not a quarter after {r['last']}")
        return a, b, None
    ys = [j // 4 for j, l in enumerate(L) if l.endswith(_lab(r['year']))]
    if len(set(ys)) != 1 or len(ys) != 4: raise ValueError(f"rule year {r['year']} is not one fiscal year of quarters.labels")
    if ys[0] < 1: raise ValueError(f"rule year {r['year']} is the base year (all reported): the rule has nothing to set")
    return a, b, ys[0]


def _path_values(RI, x):
    """(values for quarters a:b, trace) for the quarter-path kinds, on the set as it stands."""
    r = x['rule']; a, b, _ = span(RI, r); kd = kind(r); q = [float(v) for v in x['quarters']]; L = RI['quarters']['labels']
    if kd == 'q_glide':
        t = [_lab(l) for l in L].index(_lab(r['to'])); v0, vt = q[a - 1], q[t]; n = t - (a - 1)
        out = [v0 + (vt - v0) * (j - a + 1) / n for j in range(a, b)]
        return out, dict(kind=kd, start=L[a - 1], v0=round(v0, DP), to=L[t], v_to=round(vt, DP), step=round((vt - v0) / n, DP),
                         values=[round(v, DP) for v in out], quarters=f"{r['first']}..{r['last']}")
    import model_drivers as MD
    g = float(r['g']); den = str(r.get('denominator') or 'revenue')
    m = MD.resolve(copy.deepcopy(RI), None, {}); rows = m['_quarters']['rows']  # rows[0] = label index 4
    def D(j):
        z = rows[j - 4]
        if den == 'revenue': return float(z['revenue'])
        if den in (z.get('segments') or {}): return float(z['segments'][den]['revenue'])
        raise ValueError(f'rule denominator {den!r} is not revenue or a segment of the quarter build')
    lv = q[a - 1] * D(a - 1); lv0 = lv; out, lvs = [], []
    for j in range(a, b):
        lv = lv * (1 + g); lvs.append(lv); out.append(lv / D(j))
    return out, dict(kind=kd, start=L[a - 1], level0=round(lv0, 1), g=g, denominator=den, levels=[round(v, 1) for v in lvs],
                     dens=[round(D(j), 1) for j in range(a, b)], values=[round(v, DP) for v in out], quarters=f"{r['first']}..{r['last']}")


def values(RI, x):
    """(the rule's values for the quarters it sets, trace) on the set RI as it stands."""
    if kind(x['rule']) != 'fy_floor': return _path_values(RI, x)
    a, b, fy = span(RI, x['rule']); k, tr = value(RI, x)
    kc = tr.get('value_after_year', k); e = 4 * fy + 4  # label index after the rule year: later quarters take the carry value
    return [k if j < e else kc for j in range(a, b)], tr


def value(RI, x):
    """(k, trace dict) for rule driver x on the set RI as it stands (other drivers as stored / patched)."""
    import model_drivers as MD
    r = x['rule']; a, b, fy = span(RI, r); neutral = float(r.get('neutral', 1.0))
    t = copy.deepcopy(RI); tx = next(y for y in t['drivers'] if y.get('id') == x['id'])
    q = list(tx['quarters']); q[a:b] = [neutral] * (b - a); tx['quarters'] = q
    m = MD.resolve(t, None, {})
    rows = m['_quarters']['rows'][4 * (fy - 1):4 * fy]
    if r['segment'] not in (rows[0].get('segments') or {}): raise ValueError(f"rule segment {r['segment']!r} is not a segment of the quarter build")
    seg = sum(z['segments'][r['segment']]['revenue'] for z in rows); rev = sum(z['revenue'] for z in rows)
    ns = {y['id']: y['years'][fy - 1] for y in m.get('drivers') or [] if y.get('id') and len(y.get('years') or []) >= fy}
    ns.update(seg=seg, other=rev - seg, rev=rev)
    try: k = float(eval(r['expr'], {'__builtins__': {}}, {**FUN, **ns}))
    except Exception as e: raise ValueError(f"rule expr {r['expr']!r}: {e}")
    tr = dict(year=r['year'], segment=r['segment'], seg=round(seg, 1), other=round(rev - seg, 1), expr=r['expr'], value=round(k, DP),
              quarters=f"{r['first']}..{r['last']}")
    # shift_back (Kilian 2026-12-07 "fix", NVDA Noetra card): named demand an alternative moves OUT of the rule year into a later
    # year still counts in the rule year when the factor for the later quarters is measured, so a timing shift re-pins the rule
    # year but never raises the later years' factor (it was counted twice: once moved, once through k).
    # shift_back = {"driver": ID, "add": [one amount per rule-year quarter, in the driver's units]}: the build is resolved again
    # with those amounts put back on that driver's rule-year quarters, so every haircut on the way to the segment applies.
    # carry_neutral (Kilian 2026-12-14, NVDA "I don't believe you on the data center moratorium timing"): a haircut that sits in the
    # rule year (dc_mor) lowered the rule year's build, so k rose to re-pin the floor, and that higher k then carried into FY29
    # after the haircut had ended: a moratorium RAISED FY29 revenue (911,140 vs 899,308 with none). The later quarters' factor
    # is measured with these drivers at their neutral value in the rule year, so the rule year still re-pins to the floor but a
    # rule-year haircut never lifts a later year. carry_neutral = {DRIVER_ID: neutral value, ...}.
    sb = r.get('shift_back'); cn = r.get('carry_neutral') or {}
    if sb or cn:
        t2 = copy.deepcopy(t); y0 = 4 * fy + 4 - 4  # rule-year quarters are label indices 4fy..4fy+3
        if sb:
            d2 = next((y for y in t2['drivers'] if y.get('id') == sb.get('driver')), None)
            add = [float(v) for v in sb.get('add') or []]
            if d2 is None or len(add) != 4: raise ValueError(f"rule shift_back needs a driver of the set and 4 rule-year amounts: {sb!r}")
            q2 = list(d2['quarters'])
            for jj in range(4): q2[y0 + jj] = float(q2[y0 + jj]) + add[jj]
            d2['quarters'] = q2
        for did, nv in cn.items():
            d3 = next((y for y in t2['drivers'] if y.get('id') == did), None)
            if d3 is None: raise ValueError(f"rule carry_neutral names {did!r}, not a driver of the set")
            q3 = list(d3['quarters'])
            for jj in range(4): q3[y0 + jj] = float(nv)
            d3['quarters'] = q3
        m2 = MD.resolve(t2, None, {}); rows2 = m2['_quarters']['rows'][4 * (fy - 1):4 * fy]
        seg2 = sum(z['segments'][r['segment']]['revenue'] for z in rows2); rev2 = sum(z['revenue'] for z in rows2)
        ns2 = {y['id']: y['years'][fy - 1] for y in m2.get('drivers') or [] if y.get('id') and len(y.get('years') or []) >= fy}
        ns2.update(seg=seg2, other=rev2 - seg2, rev=rev2)
        try: kc = float(eval(r['expr'], {'__builtins__': {}}, {**FUN, **ns2}))
        except Exception as e: raise ValueError(f"rule expr {r['expr']!r} (shift_back / carry_neutral): {e}")
        tr.update(value_after_year=round(kc, DP))
        if sb: tr.update(shifted=round(seg2 - seg, 1), shift_driver=sb.get('driver'))
        if cn: tr.update(carry_neutral=dict(cn), seg_neutral=round(seg2, 1))
    return k, tr


def _agg(v, how):
    return sum(v) if how == 'sum' else v[-1] if how == 'end' else sum(v) / len(v)


def _set(RI, x, k):
    """Write the rule's value(s) (a number, or one per rule quarter) into x's quarters; base / years from the quarters
    (a weighted-mean driver's years are set by sync from model_drivers.resolve, which knows the weights)."""
    a, b, _ = span(RI, x['rule']); q = list(x['quarters'])
    vs = list(k) if isinstance(k, (list, tuple)) else [k] * (b - a)
    q[a:b] = [round(float(v), DP) for v in vs]; x['quarters'] = q
    how = x.get('agg', 'mean')
    if not str(how).startswith('wmean:'):
        n = len(q) // 4; ys = [_agg(q[4 * i:4 * i + 4], how) for i in range(n)]
        x['base'], x['years'] = round(ys[0], DP), [round(v, DP) for v in ys[1:]]


def _wmean_years(RI):
    """base / years of the weighted-mean rule drivers from their quarters (model_drivers.resolve applies the weights)."""
    W = [x for x in rule_drivers(RI) if str(x.get('agg', '')).startswith('wmean:')]
    if not W: return
    import model_drivers as MD
    m = MD.resolve(copy.deepcopy(RI), None, {}); R = {y.get('id'): y for y in m.get('drivers') or []}
    for x in W:
        y = R.get(x['id'])
        if y: x['base'], x['years'] = round(float(y['base']), DP), [round(float(v), DP) for v in y['years']]


def _touch(pt, did, RI=None, x=None):
    """What a patch does to rule driver did: 'value' (sets the factor inside the rule's quarters), 'rule' (changes the rule),
    'outside' (quarters outside the rule's range) or None."""
    p = str(pt.get('path') or '')
    if not p.startswith(f'drivers[id={did}].'): return None
    rest = p[len(f'drivers[id={did}].'):]
    if rest.startswith('rule'): return 'rule'
    if rest in ('years', 'base') or rest.startswith('years['): return 'value'
    m = re.match(r'quarters(?:\[(-?\d*)(:?)(-?\d*)\])?$', rest)
    if not m: return None
    if RI is None or x is None or m.group(0) == 'quarters': return 'value'
    try: a, b, _ = span(RI, x['rule'])
    except ValueError: return 'value'
    n = len(x.get('quarters') or [])
    if m.group(2): lo = int(m.group(1)) if m.group(1) else 0; hi = int(m.group(3)) if m.group(3) else n
    else: lo = int(m.group(1)); hi = lo + 1
    return 'value' if lo < b and hi > a else 'outside'


def apply(RI, patches=None):
    """Set every rule driver of RI to its rule's value on the build as it stands. A driver whose factor the patches set
    directly (inside the rule's quarters) keeps the patched value. Returns {id: value} for the drivers the rule set
    (a quarter-path kind: the value at its last quarter)."""
    out = {}
    for x in rule_drivers(RI):
        if any(_touch(pt, x['id'], RI, x) == 'value' for pt in patches or []): continue
        vs, _ = values(RI, x); _set(RI, x, vs); out[x['id']] = round(float(vs[-1]), DP)
    return out


def stale(RI):
    """[(id, stored, rule value(s), trace)] where the stored quarters differ from the rule."""
    out = []
    for x in rule_drivers(RI):
        vs, tr = values(RI, x); a, b, _ = span(RI, x['rule'])
        if any(float(v) != round(float(k), DP) for v, k in zip(x['quarters'][a:b], vs)):  # stored as the writer rounds it, == (RULES 54)
            out.append((x['id'], x['quarters'][a:b], [round(v, DP) for v in vs] if kind(x['rule']) != 'fy_floor' else round(vs[0], DP), tr))
    return out


def trace_text(tr):
    if tr.get('kind') == 'q_level_growth':
        return (f"{tr['quarters']}: level$ at {tr['start']} {tr['level0']:,.1f} (driver x {tr['denominator']}), x (1 + g = {tr['g']:.4%}) a quarter -> "
                + ', '.join(f'{l:,.1f}' for l in tr['levels']) + f" on {tr['denominator']} " + ', '.join(f'{d_:,.1f}' for d_ in tr['dens'])
                + ' = ' + ', '.join(f'{v:.6f}' for v in tr['values']) + ' (computed by rule_drivers.py)')
    if tr.get('kind') == 'q_glide':
        return (f"{tr['quarters']}: equal steps of {tr['step']:+.6f} from {tr['start']} {tr['v0']:.6f} to {tr['to']} {tr['v_to']:.6f} = "
                + ', '.join(f'{v:.6f}' for v in tr['values']) + ' (computed by rule_drivers.py)')
    return (f"{tr['year']}: {tr['segment']} at factor 1 {tr['seg']:,.1f}, other revenue {tr['other']:,.1f}; {tr['expr']} = {tr['value']:.6f} "
            f"on {tr['quarters']}" + (f"; quarters after {tr['year']} take {tr['value_after_year']:.6f}, the same rule with the "
            f"{tr['shifted']:,.1f} moved out of {tr['year']} counted back in" if tr.get('shifted') else '')
            + (f"; quarters after {tr['year']} take {tr['value_after_year']:.6f}, the same rule with "
               + ', '.join(f'{k} at {v}' for k, v in tr['carry_neutral'].items()) + f" in {tr['year']} ({tr['segment']} at factor 1 {tr['seg_neutral']:,.1f})"
               if tr.get('carry_neutral') and not tr.get('shifted') else '') + " (computed by rule_drivers.py)")


def sync(D, s):
    p = _path(D, s); d = _j(p); RI = _RI(d); ch = []
    for x in rule_drivers(RI):
        vs, tr = values(RI, x); a, b, _ = span(RI, x['rule']); old = list(x['quarters'][a:b])
        if any(float(v) != round(float(k), DP) for v, k in zip(old, vs)):
            ch.append(dict(driver=x['id'], was=old[0] if kind(x['rule']) == 'fy_floor' else old,
                           now=round(vs[0], DP) if kind(x['rule']) == 'fy_floor' else [round(v, DP) for v in vs]))
        _set(RI, x, vs); x['rule_trace'] = trace_text(tr)
    _wmean_years(RI)
    json.dump(d, open(p, 'w'), indent=1)
    return ch


def problems(d):
    """judgment_check.check rows: a stored factor off its rule, or an alternative that hard-codes a rule driver's factor."""
    RI = _RI(d); V = []; R = rule_drivers(RI)
    if not R: return V
    for x in R:
        try: span(RI, x['rule'])
        except ValueError as e: V.append(dict(rule='rule-form', where=f"driver {x['id']}", why=str(e))); return V
    try: st = stale(RI)
    except Exception as e: return [dict(rule='rule-form', where='rule drivers', why=str(e)[:300])]
    for did, old, k, tr in st:
        V.append(dict(rule='rule-stale', where=f'driver {did}', why=f'stored {old[0] if not isinstance(k, list) else old} but its rule gives {k if isinstance(k, list) else format(k, ".6f")} on the build as it stands ({trace_text(tr)}): '
                      f'run python3 {HERE}/rule_drivers.py sync <D> <SYM>, then judgment_check.py size; never type the factor'))
    ids = {x['id']: x for x in R}
    for it in d.get('judgment_alternatives') or []:
        for kind in ('alternatives', 'rejected_alternatives'):
            for a in it.get(kind) or []:
                for pt in a.get('patch') or []:
                    for did, x in ids.items():
                        if str(it.get('item')) != did and _touch(pt, did, RI, x) == 'value':
                            V.append(dict(rule='rule-hardcoded', where=f"{it.get('item')}: {(a.get('build') or '')[:70]}",
                                          why=f"the patch sets {did} by hand ({pt.get('path')}), but {did} is computed by its rule under every alternative: drop that "
                                              f"patch (judgment_check.py size computes it and writes `derived`), or patch the rule itself (drivers[id={did}].rule.expr / "
                                              f".first / .last) if this build needs a different rule"))
    return V


def install(D, s):
    """Put the registered rules on runs/D/s/supervisor.json where missing; strip hand factor patches outside the driver's own
    item; convert the listed own-item alternatives. Returns a report dict (empty when nothing to do)."""
    reg = (_j(REG, {}) or {}).get(s) or {}
    if not reg: return {}
    p = _path(D, s); d = _j(p); RI = _RI(d)
    if not RI: return {}
    rep = {}
    for did, spec in reg.items():
        x = next((y for y in RI.get('drivers') or [] if y.get('id') == did), None)
        if x is None or isinstance(x.get('rule'), dict): continue
        x['rule'] = copy.deepcopy(spec['rule'])
        try: span(RI, x['rule'])
        except ValueError as e:
            x.pop('rule'); rep[did] = dict(error=str(e)); continue
        stripped = conv = 0
        for it in d.get('judgment_alternatives') or []:
            own = str(it.get('item')) == did
            for kind in ('alternatives', 'rejected_alternatives'):
                for a in it.get(kind) or []:
                    b = str(a.get('build') or '')
                    c = next((c for c in spec.get('convert') or [] if str(c.get('item')) == str(it.get('item'))
                              and (b.startswith(c['build_starts']) if c.get('build_starts') else c.get('build_has') and c['build_has'] in b)), None)
                    if own:
                        if c and c.get('patch'):
                            a['patch_before_rule'] = a.get('patch'); a['patch'] = copy.deepcopy(c['patch']); a.pop(f'{did}_note', None); conv += 1
                        continue
                    keep = [pt for pt in a.get('patch') or [] if _touch(pt, did, RI, x) != 'value']
                    if len(keep) != len(a.get('patch') or []):
                        if not keep and not (c and c.get('add')): continue  # only sets the factor: rule-hardcoded refuses it (it belongs in the driver's own item)
                        a['patch_before_rule'] = a.get('patch'); a['patch'] = keep; a.pop(f'{did}_note', None); stripped += 1
                    if c and c.get('add'):  # a build that needs its own rule (e.g. the floor re-set at another margin): the rule is patched, never the factor
                        a['patch'] = list(a.get('patch') or []) + copy.deepcopy(c['add']); conv += 1
        rep[did] = dict(installed=True, hand_patches_removed=stripped, converted=conv)
    if rep:
        json.dump(d, open(p, 'w'), indent=1)
        ch = sync(D, s)
        if ch: rep['synced'] = ch
    return rep


def show(D, s):
    RI = _RI(_j(_path(D, s))); out = []
    for x in rule_drivers(RI):
        vs, tr = values(RI, x); a, b, _ = span(RI, x['rule'])
        pl = kind(x['rule']) != 'fy_floor'
        out.append(dict(driver=x['id'], stored=x['quarters'][a:b] if pl else x['quarters'][a:b][0],
                        rule_value=[round(v, DP) for v in vs] if pl else round(vs[0], DP), trace=trace_text(tr)))
    return out


if __name__ == '__main__':
    import cli_words; cli_words.only('show|sync|install|check D SYM')
    a = sys.argv[1:]
    if len(a) < 3: print(__doc__); sys.exit(1)
    D, s = a[1], a[2].upper()
    if a[0] == 'show': print(json.dumps(show(D, s), indent=1))
    elif a[0] == 'sync': print(json.dumps(dict(symbol=s, round=D, changed=sync(D, s), next=f'python3 {HERE}/judgment_check.py size {D} {s}'), indent=1))
    elif a[0] == 'install': print(json.dumps(dict(symbol=s, round=D, installed=install(D, s)), indent=1))
    elif a[0] == 'check':
        v = problems(_j(_path(D, s), {})); print(json.dumps(dict(ok=not v, problems=v), indent=1)); sys.exit(1 if v else 0)
    else: print(__doc__); sys.exit(1)
