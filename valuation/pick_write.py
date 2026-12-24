"""The one step that writes a card's option into a model set: sizing, the forecast check and booking all call it, so the research target
(12m) a card prints for an option is what is booked when it is picked (2026-12-22: sizing and booking each had a route of their own; 137
options printed a target that the growth factor's next re-run moved, a pick that replaced a whole list booked nothing, and a pick on an
item capitalised at an exit multiple lost the nightly re-mark). Design: adhoc/pick_write_1222/DESIGN.md (RULES 66).

write(d, U, s, alt) puts the alternative's patch on the whole set d in place, in this order, each step by the function that owns it:
  1. judgment_check.apply_patches: the patch, then the rule drivers;
  2. a re-marked exit multiple: the pick is its booked figure, the live one is multiple_remark.remark_value of it;
  3. an item capitalised at an exit multiple (data/multiple_remark.json `coupled`): fixed + sum(coef x multiple) on the option's own inputs;
  4. growth_term.carried: what the picked multiple was before the growth factor;
  5. derived_sync.apply: derived drivers, then the growth factor on the option's own profit path.
place() is steps 1 to 4 (decision_proof.book checks the set against his tap after it). Sizing passes a copy of the set.
Tests: test_pick_write.py
"""
import copy, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)


def _RI(d): return d['model']['reconciled_inputs']


def _node(RI, path):
    """(node, field) of a patch path that ends in one figure, or (None, None)."""
    import multiple_remark as MR
    pk = MR._parent(str(path)); n = MR._node(RI, pk[0]) if pk else None
    return (n, pk[1]) if isinstance(n, dict) else (None, None)


def number(v): return isinstance(v, (int, float)) and not isinstance(v, bool)


def coupled_of(RI, specs, path):
    """The coupled spec whose item the path writes, by the node it resolves to (a name or a list index), or None."""
    import multiple_remark as MR
    n, k = _node(RI, path)
    for c in specs or []:
        cn, cf = MR.coupled_node(RI, c)
        if n is not None and cn is n and cf == k: return c
    return None


def coupled_inputs(RI, specs, alt):
    """({target: the option's inputs}, problems). Its own `coupled` where it carries them; else, for an item with no fixed part, the
    coefficients x (what the option types / the booked item it was typed against): the item is a dollar amount x a multiple, so that ratio
    is the option's change in the dollar amount. With a fixed part, or when the option moves the multiple under the item as well, nobody can
    tell what part of the figure is its own input."""
    import multiple_remark as MR
    out, P = copy.deepcopy(alt.get('coupled') or {}), []
    for pt in alt.get('patch') or []:
        c = coupled_of(RI, specs, pt.get('path'))
        if c is None or c['target'] in out: continue
        n, k = _node(RI, pt['path']); b = MR.booked_of(n, k)
        if 'scale' in pt: r = float(pt['scale'])
        elif 'struck_value' in pt and pt.get('struck_on'): r = float(pt['struck_value']) / float(pt['struck_on'])
        elif number(pt.get('value')) and b: r = float(pt['value']) / b
        else: r = None
        under = [MR.leg_node(RI, t['leg'])[0] for t in c['terms']]; both = any(_node(RI, q.get('path'))[0] is not None and any(_node(RI, q['path'])[0] is x for x in under) for q in alt['patch'])
        if c.get('fixed') or r is None or both:
            P.append(f"patches the coupled item {n.get('name')!r} without carrying its own inputs (alternative `coupled`: "
                     f'{{"{c["target"]}": {{"fixed": ..., "terms": [{{"leg": ..., "coef": ...}}]}}}}, only the inputs it changes)')
        else: out[c['target']] = dict(terms=[dict(leg=t['leg'], coef=float(t['coef']) * r) for t in c['terms']])
    return out, P


def undeclared(d, alt):
    """Paths of the option that type a figure carrying the growth factor without saying what it was before it (growth {pre} / {not_carried})."""
    import exit_growth as EG
    g = EG.booked(d)
    if g is None or g.get('applied') is False: return []
    P = [EG._place(_RI(d), k)[:2] for k in g.get('carried') or {}]
    return [pt['path'] for pt in alt.get('patch') or [] if (number(pt.get('value')) or 'add' in pt) and not {'pre', 'not_carried'} & set(pt.get('growth') or {})
            and any(n is not None and (n, k) == (m, f) and n is m for m, f in [_node(_RI(d), pt['path'])] for n, k in P)]


def with_inputs(c, inp):
    """The coupled spec c with an option's own inputs."""
    c = copy.deepcopy(c); inp = inp or {}
    if 'fixed' in inp: c['fixed'] = inp['fixed']
    for t in inp.get('terms') or []:
        for x in c['terms']:
            if x['leg'] == t.get('leg') and 'coef' in t: x['coef'] = t['coef']
    return c


def current(d, U, s, item, alt, spec=None):
    """A posted option on today's basis (a copy): its coupled inputs as posted, a figure with growth {pre} at today's factor, copied quarters
    and typed multiples carried by the functions that carry the set's own options at every sizing."""
    import alt_base, exit_growth as EG, multiple_remark as MR
    a = copy.deepcopy(alt); RI = _RI(d); spec = spec or EG._spec(); specs = (spec.get('coupled') or {}).get(s) or []
    inp, P = coupled_inputs(RI, specs, a)  # from the pair as posted, before either side of it moves
    if P: raise ValueError(f'his pick {P[0]}')
    if inp: a['coupled'] = inp
    g = EG.booked(d)
    for pt in a.get('patch') or []:
        r = pt.get('growth') or {}; n, k = _node(RI, pt.get('path'))
        if n is None or 'value' not in pt or not number(pt['value']): continue
        if g and g.get('applied') is not False and 'pre' in r:
            v = EG._with(r, g['factor'], 'm' if coupled_of(RI, specs, pt['path']) or 'metric' not in n and k == 'value' else 'y' if n.get('metric') in MR.YIELD else 'x')
            pt['struck_value' if 'struck_value' in pt else 'value'] = v
            if 'struck_on' in pt: pt['struck_on'] = MR.booked_of(n, k)
    w = dict(model=d['model'], judgment_alternatives=[dict(item=item, alternatives=[a])])
    alt_base.follow(w); MR.follow_alts(w, s, spec)
    return a


def _record(d, U, s, touched):
    """growth_term.carried / not_carried after a pick on a figure that carries the growth factor. A figure whose basis nobody recorded is left:
    the growth factor check then names it (exit_growth.problems)."""
    import exit_growth as EG, multiple_remark as MR
    g = EG.booked(d); RI = _RI(d)
    if g is None or g.get('applied') is False or not g.get('carried'): return
    own, typed = None, {}
    for key, c in list(g['carried'].items()):
        node, k, kind = EG._place(RI, key)
        pt = next((pt for n, f, pt in touched if n is node and f == k), None)
        if pt is None: continue
        r = pt.get('growth') or {}
        if 'factor' in r: raise ValueError(f"{pt['path']}: an option that sets the growth factor itself is a fix, not a pick: its re-run would undo it")
        if 'pre' in r: new = {k_: r[k_] for k_ in ('pre', 'fixed') if k_ in r}
        elif 'not_carried' in r:
            g['carried'].pop(key); g.setdefault('not_carried', {})[key] = r['not_carried']; continue
        elif 'scale' in pt: new = dict(c, pre=c['pre'] * pt['scale'], **({'fixed': c['fixed'] * pt['scale']} if c.get('fixed') else {}))
        elif 'value' in pt:
            if own is None: own = EG.refreshed(d, U, s)['factor']
            v = float(pt.get('struck_value', pt['value']))
            if kind != 'm' and round(c['pre'] / v if kind == 'y' else v / c['pre'], 4) == own:  # source: factors are booked at 4 places (exit_growth.refreshed)
                typed[key] = dict(pre=v * own if kind == 'y' else v / own, booked=v)
            continue
        else: continue
        b = EG._with(new, g['factor'], kind); rm = MR.live_remark(node, k)
        g['carried'][key] = dict(new, booked=b)
        if rm: rm['booked_value'] = b; node[k] = rm['value'] = _live(rm, b, kind == 'y')
        else: node[k] = b
    # an option that types every such figure at the factor of its own path (Credo's 2026-12-22 card) already did the re-run: the set takes that
    # factor and the figures as typed
    if typed and set(typed) == set(g['carried']): g['carried'] = typed; g['factor'] = own


def _live(rm, b, yld):
    import multiple_remark as MR
    return MR.remark_value(float(b), rm['multiplier'], rm.get('offset', 0.0), rm.get('growth', 1.0), yld)


def place(d, U, s, alt, spec=None):
    """Steps 1 to 4 on d in place. Returns (rule-driver values, the coupled specs of s with the option's inputs, {target} it changed)."""
    import judgment_check as JC, exit_growth as EG, multiple_remark as MR
    RI = _RI(d); spec = spec or EG._spec(); specs = copy.deepcopy((spec.get('coupled') or {}).get(s) or []); patch = alt.get('patch') or []
    inp, P = coupled_inputs(RI, specs, alt)
    if P: raise ValueError(f'this option {P[0]}')
    held = []  # single figures the patch writes, with the re-mark that was live on them
    for pt in patch:
        n, k = _node(RI, pt.get('path'))
        if n is not None and number(n.get(k)): held.append((n, k, pt, MR.live_remark(n, k), MR.booked_of(n, k)))
    basis = lambda leg: (lambda n, f: (MR.booked_of(n, f), (n.get('remark') or {}).get('multiplier')))(*MR.leg_node(RI, leg))
    legs0 = {t['leg']: basis(t['leg']) for c in specs for t in c['terms'] if MR.leg_node(RI, t['leg'])[0] is not None}
    rules = JC.apply_patches(RI, patch)
    if alt.get('k') is not None:  # an option that decides the k: the leg it writes and the legs that follow it move at that k (multiple_remark.option_mark)
        for leg in MR.k_legs(spec, d, s, alt):
            n, k = MR.locate(RI, leg); rm = next((h[3] for h in held if h[0] is n), None)
            if rm and 'multiplier' in rm: new = MR.option_mark(rm, alt['k']); rm.clear(); rm.update(new); n['remark'] = rm; MR.move_followers(RI, s, spec, leg)
    for n, k, pt, rm, b0 in held:
        if not rm or 'multiplier' not in rm: continue
        b = float(pt['struck_value']) if 'struck_value' in pt else JC._op(b0, pt)
        yld = n.get('metric') in MR.YIELD
        if 'struck_value' not in pt and 'value' in pt: continue  # typed on the live figure with no booked one: alt_problems names it
        rm['booked_value'] = b; n[k] = rm['value'] = _live(rm, b, yld)
    _record(d, U, s, [(n, k, pt) for n, k, pt, _, _ in held])
    changed = set()
    for i, c in enumerate(specs):
        node, fld = MR.coupled_node(RI, c)
        if node is None: continue
        if c['target'] in inp: specs[i] = c = with_inputs(c, inp[c['target']]); changed.add(c['target'])
        elif not any(MR.leg_node(RI, t['leg'])[0] is not None and basis(t['leg']) != legs0.get(t['leg']) for t in c['terms']): continue
        old = node.pop('remark', None) or {}
        node[fld] = round(float(c.get('fixed', 0.0)) + sum(float(t['coef']) * MR.booked_of(*MR.leg_node(RI, t['leg'])) for t in c['terms']), 4)
        if old.get('date'):
            x = MR.remark_coupled(RI, c, old['date'])
            if x.get('error'): raise ValueError(x['error'])
    return rules, specs, changed


def writes(RI, path):
    """The places a patch path writes, as key and index steps from the top: a slice gives one per element. Two paths overlap (meets) when one
    place starts with the other: a whole list and one of its elements do."""
    import judgment_check as JC
    P, cur = [()], RI
    for s in str(path).split('.'):
        k, sel = JC._seg(s); P = [p + (k,) for p in P]; cur = cur.get(k) if isinstance(cur, dict) else None
        for x in sel:
            n = len(cur) if isinstance(cur, list) else 0
            if '=' in x:
                a, v = x.split('=', 1); ix = [i for i, y in enumerate(cur or []) if isinstance(y, dict) and str(y.get(a)) == v][:1]
            elif ':' in x: a, v = x.split(':'); ix = range(n)[int(a) if a else None:int(v) if v else None]
            else: ix = [int(x) % n if n else int(x)]
            P = [p + (i,) for p in P for i in ix]; cur = cur[ix[0]] if len(ix) == 1 and 0 <= ix[0] < n else None
    return P


def meets(A, B): return any(a[:len(b)] == b[:len(a)] for a in A for b in B)


def moved(a, b, at=()):
    """The places where two versions of one figure, list or table differ (the whole of it where its shape changed)."""
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys(): return [p for k in a for p in moved(a[k], b[k], at + (k,))]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b): return [p for i, (x, y) in enumerate(zip(a, b)) for p in moved(x, y, at + (i,))]
    return [] if a == b else [at]


def outdate(d, U, s, item, alt, specs, changed, was):
    """After a booked pick, before the figures that follow it: the set's other options that type a figure the pick changed. was: the model
    inputs before the pick; a figure the pick only restates is not changed. An option of another judgment was typed beside the old figure, and nothing says whether the two changes multiply (a tax rate
    on a loss) or add up (two losses in one item): it gets `rebuild` and size refuses it until it is typed again (a stamped series
    counts only where the option set an element away from the booked one it was typed beside; alt_base carries the elements it copied). An option of the same judgment
    replaces the pick: its figure stands, so an item on a multiple is stamped on today's. Returns the outdated options. For booking only."""
    import multiple_remark as MR
    RI, L = _RI(d), []
    mine = [w for pt in alt.get('patch') or [] for w in writes(RI, pt['path'])]
    mine = [p for p in moved(was, RI) if any(p[:len(w)] == w or w[:len(p)] == p for w in mine)]
    on = {c['target']: MR.booked_of(*MR.coupled_node(was, c)) for c in specs or [] if c['target'] in changed}
    for it in d.get('judgment_alternatives') or []:
        for a in (it.get('alternatives') or []) + (it.get('rejected_alternatives') or []):
            for pt in a.get('patch') or []:
                if 'value' not in pt: continue
                W, v, b = writes(RI, pt['path']), pt['value'], ((a.get('base_at') or {}).get(pt['path']) or {}).get('booked')
                if isinstance(v, list) and isinstance(b, list) and len(v) == len(b):
                    if len(W) == 1: W = [W[0] + (i,) for i in range(len(v))]  # the whole series by its name
                    W = [w for w, x, y in zip(W, v, b) if x != y]
                if not meets(W, mine): continue
                if it.get('item') != item:
                    a['rebuild'] = f"typed before his pick on {item} changed {pt['path']}: type it again on today's figure and delete this mark"
                    L.append(f"{it.get('item')} {a.get('aid')}"); break
                c = coupled_of(RI, specs, pt['path']); n, k = _node(RI, pt['path'])
                if c and c['target'] in changed and pt.get('struck_on') == on.get(c['target']): pt['struck_on'] = MR.booked_of(n, k)
    return L


STUCK = re.compile(r'NOT synced|not refreshed')


def settle(d, U, s, specs, spec=None):
    """Step 5 on d in place: the printed lines. stuck(lines) are those that say a figure could not be brought up to date."""
    import derived_sync, exit_growth as EG
    spec = dict(spec or EG._spec()); spec['coupled'] = dict(spec.get('coupled') or {}, **({s: specs} if specs else {}))
    return derived_sync.apply(d, U, s, spec)


def stuck(lines): return [l for l in lines if STUCK.search(l)]


def write(d, U, s, alt, spec=None):
    """The option on the set d, in place. Returns dict(rules, specs, changed, lines)."""
    rules, specs, changed = place(d, U, s, alt, spec)
    return dict(rules=rules, specs=specs, changed=changed, lines=settle(d, U, s, specs, spec))


def sized(d, U, s, alt, spec=None):
    """(a copy of the set with the option in it, write's result): what every sizing values."""
    t = copy.deepcopy(d); return t, write(t, U, s, alt, spec)
