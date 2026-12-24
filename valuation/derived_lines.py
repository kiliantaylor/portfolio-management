"""Inputs worked out from the set's own lines, re-worked by code whenever those lines move (2026-12-22, INTC: the foundry loss stayed at the
figure its formula gave on a data-center revenue path that was cut afterwards; the target stood 2.5% too high). Design, reviewed (RULES 66):
adhoc/derived_lines_1222/DESIGN.md.

The record sits in the set: model.reconciled_inputs.derived_lines = {input: {recipe, args, booked, row?, agg?, metric?, held?}}
  input   'driver foundry_oi', 'constant int_inc', 'balance net_debt', 'adjustment <name, or its start>' (linked_inputs.py's names)
  recipe  a function of RECIPES below; args: its figures for this name (their source is in the input's own row)
  booked  {quarter label: figure last written} (an adjustment: {'fixed', 'pre'}, as in growth_term.carried; a balance figure: {'value'})
  row     start of the inputs_detail row that prints it, where that is not 'driver:<id>'
  agg     'mean' for a constant that is a rate (a driver says its own)
  metric  start of the driver_build.ntm entry that prints the input's yearly sums
  held    a reason: what the formula gives is printed, nothing moves
A set with no record is untouched. A new round starts as a copy of its base, so it is followed from its first save.

sync(d, options=True) re-works them in place and returns printed lines ([] when current):
  - an input whose figure is not the booked one was typed since, by a card or a build. If one of its own options has that figure and carries
    `derived`, the option was picked: its args become the record's. Otherwise it stays as typed, and is no longer followed until recorded again.
  - all recipes run until nothing moves (interest earned on cash that itself holds interest), then year sums, the row's printed figures and
    one dated sentence are rewritten; older text stays behind '||'.
  - options: a patch entry with `derived` = {args} is the same recipe with those args and is re-run; every other option stays as typed.
derived_sync.apply calls it before the growth factor: after every fix's build, before each gate round, and when an option is priced.

    python3 derived_lines.py show D SYM     what would change (no write)
Tests: test_derived_lines.py
"""
import copy, datetime as dt, functools, importlib.util, itertools, json, math, os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
RECIPES = {}


def recipe(f): RECIPES[f.__name__] = f; return f


# ------------------------------------------------------------------ the set
def _RI(d): return d['model']['reconciled_inputs']


def _q(R): return R['driver_build']['quarters']


def _node(R, key):
    """The object that holds the input's quarter list, and the field."""
    kind, _, n = key.partition(' ')
    if kind == 'driver': return next(x for x in R['drivers'] if x['id'] == n), 'quarters'
    if kind == 'constant': return _q(R)['constants'], n
    raise KeyError(key)


def _single(key): return key.startswith(('adjustment', 'balance'))  # one figure, not a list of quarters


def _ahead(R):
    """{label: index} of the quarters not reported yet."""
    Q = R['quarters']; return {l: i for i, l in enumerate(Q['labels']) if i >= Q['actual']}


def _adj(R, key):
    """(adjustment, its growth_term.carried record)."""
    n = key.partition(' ')[2]; c = ((R.get('comps_summary') or {}).get('growth_term') or {}).get('carried') or {}
    return next(a for a in R['adjustments'] if a['name'].startswith(n)), next(v for k, v in c.items() if k.startswith('adj:') and (k[4:].startswith(n) or n.startswith(k[4:])))


def current(R, key, labels=None):
    if key.startswith('adjustment'):
        a, c = _adj(R, key); return {'fixed': c.get('fixed') or 0.0, 'pre': c['pre']}
    if key.startswith('balance'): return {'value': R['balance'][key.partition(' ')[2]]}
    n, f = _node(R, key); A = _ahead(R); return {l: n[f][i] for l, i in A.items() if labels is None or l in labels}


def same(a, b): return set(a) == set(b) and all(isinstance(a[k], (int, float)) and isinstance(b[k], (int, float)) and a[k] == b[k] for k in a)  # both come from one recipe, and JSON keeps a float whole


def _put(R, key, v):
    if key.startswith('adjustment'):
        import exit_growth as EG
        a, c = _adj(R, key); c.update(v); c['booked'] = a['value'] = EG._with(c, R['comps_summary']['growth_term']['factor'], 'm'); return
    if key.startswith('balance'): R['balance'][key.partition(' ')[2]] = v['value']; return
    n, f = _node(R, key); A = _ahead(R)
    for l, x in v.items(): n[f][A[l]] = x


def _rows(R):
    """The engine's forecast quarters on this set."""
    import model_engine as me
    m, _ = me.apply_buyback_reprice(copy.deepcopy(R)); m = copy.deepcopy(me.resolve_drivers(m))
    return [q for q in me.quarter_rows(m, me.project(m)) if not q['actual']]


@functools.lru_cache(None)
def _mod(rel):
    sp = importlib.util.spec_from_file_location('dl_' + re.sub(r'\W', '_', rel), os.path.join(HERE, rel)); m = importlib.util.module_from_spec(sp)
    a, sys.argv = sys.argv, ['x']
    try: sp.loader.exec_module(m)
    finally: sys.argv = a
    return m


def _file(d, f):
    """f(path) on the set written to a scratch file, for the builds that take a file."""
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, 'supervisor.json')
        with open(p, 'w') as h: json.dump(d, h)
        return f(p)


# ------------------------------------------------------------------ the recipes: fn(d, keys, **args) -> {key: {label: figure}}
@recipe
def foundry_loadings(d, keys, base, foundry_per_dollar, incremental, start):
    """INTC Foundry loss: the base quarter's loss + foundry_per_dollar x incremental x (Products revenue - the base quarter's), Products = client + data center after
    the pause. Kilian's card 2026-11-19 (Card B), 'Loadings build from FY2027'."""
    R = _RI(d); g = {x['id']: x['quarters'] for x in R['drivers']}; L = R['quarters']['labels']; b = L.index(base)
    P = [c + r * (1 - (1 - h) * m) for c, r, h, m in zip(g['ccpg_rev'], g['dcai_rev'], g['hs_self_funded'], g['dc_mor'])]
    return {keys[0]: {l: round(g['foundry_oi'][b] + foundry_per_dollar * incremental * (P[i] - P[b])) for l, i in _ahead(R).items() if i >= L.index(start)}}


@recipe
def fixed_cost_margin(d, keys, revenue, incremental, fixed, deduct, start, digits=4):
    """Margin = incremental - fixed cost of a 13-week quarter x weeks / 13 / revenue - deduct[year]."""
    R = _RI(d); Q = R['quarters']; rev = next(x for x in R['drivers'] if x['id'] == revenue)['quarters']; D = dt.date.fromisoformat
    wk = lambda i: (D(Q['ends'][i]) - D(Q['ends'][i - 1])).days / 7  # source: calendar, 7 days a week
    return {keys[0]: {l: round(incremental - fixed * wk(i) / 13 / rev[i] - deduct[l[-6:]], digits) for l, i in _ahead(R).items() if i >= Q['labels'].index(start)}}  # source: calendar, 13 weeks in a quarter; the figures come from the record


@recipe
def fall_through(d, keys, revenue, margin, incremental, base, digits=4):
    """Margin after the base quarter: the base quarter's operating income at `margin` plus incremental x the revenue added since, over revenue."""
    R = _RI(d); L = R['quarters']['labels']; b = L.index(base); r = next(x for x in R['drivers'] if x['id'] == revenue)['quarters']
    return {keys[0]: {l: round((margin * r[b] + incremental * (r[i] - r[b])) / r[i], digits) for l, i in _ahead(R).items() if i > b}}


@recipe
def yield_on_cash(d, keys, opening, quarter_yield, repaid, tax=None, digits=1, other=0.0):
    """Income = yield x the quarter's average cash on the set's own cash roll: FCFF - returns - debt repaid - interest after tax + the income
    itself after tax (solved inside the quarter). repaid: {label: $M}. tax: a flat rate, else the engine's. quarter_yield: one yield, or {label: yield}.
    other: $M a quarter that does not follow cash (AVGO's other expense, below zero)."""
    c, out = float(opening), {}
    for q in _rows(_RI(d)):
        k = 1 - (q['tax'] if tax is None else tax); f = q['fcff'] - q['returns'] - repaid.get(q['label'], 0.0) - q['interest'] * k
        y = quarter_yield[q['label']] if isinstance(quarter_yield, dict) else quarter_yield; i = (y * (c + f / 2) + other) / (1 - y * k / 2); out[q['label']] = round(i, digits); c += f + i * k
    return {keys[0]: out}


@recipe
def interest_on_debt(d, keys, opening, rate, repaid, digits=1):
    """Interest expense = a yearly rate x the quarter's average debt / 4; debt falls by the filed maturities. repaid: {label: $M}, spread inside each quarter."""
    c, out = float(opening), {}
    for l in _ahead(_RI(d)): r = repaid.get(l, 0.0); out[l] = round(rate / 4 * (c - r / 2), digits); c -= r  # source: calendar, four quarters a year
    return {keys[0]: out}


@recipe
def cohr_lines(d, keys, cap, nci_loss=0.0, **kw):
    """COHR interest and other income: driver_models/COHR/interest_rate/cohr_lines.py on the set's net debt, less the rate-cap benefit {label: $M}.
    nci_loss: the minority owners' share of the subsidiary's losses, $M a quarter after tax, which non-GAAP EPS adds back; grossed up for tax into other income."""
    C = _mod('driver_models/COHR/interest_rate/cohr_lines.py'); R = _RI(d); b = R['balance']; nd = b['net_debt']; drag = b['interest_rate'] * nd / 4; P = []  # source: driver_models/COHR/interest_rate/cohr_lines.py, called here
    for q in _rows(R):  # the engine's own net debt path: free cash flow less returns less balance.interest_rate after tax
        nd -= q['fcff'] - q['returns'] - drag * (1 - q['tax']); P.append((q['label'], q['end'], q['fcff'], q['returns'], nd))
    tax = {q['label']: q['tax'] for q in _rows(R)}; v = C.lines(P, **kw); get = {'constant int_exp': lambda x: round(x['interest'] - cap.get(x['label'], 0.0), 2), 'constant oth_inc': lambda x: round(x['other_income'] + nci_loss / (1 - tax[x['label']]), 2)}
    return {k: {x['label']: get[k](x) for x in v} for k in keys}


@recipe
def build_apply(d, keys, build, alt=None, given=None, reported=None):
    """A build.py whose apply(inputs, alt) writes the lines into a set (DY, SNOW). given: {name: figure} newer than the build's own, from the
    last filing; reported: {label: [interest, other income]} of the quarters filed since."""
    m = _mod(build); keep = {k: getattr(m, k) for k in (given or {})}; rep = dict(getattr(m, 'REPORTED', {})); R = copy.deepcopy(_RI(d))
    try:
        for k, v in (given or {}).items(): setattr(m, k, v)
        if reported: m.REPORTED.update({l: tuple(v) for l, v in reported.items()})
        m.apply(R, alt)
    finally:
        for k, v in keep.items(): setattr(m, k, v)
        if reported: m.REPORTED.clear(); m.REPORTED.update(rep)
    return {k: current(R, k) for k in keys}


@recipe
def build_bridge(d, keys, build):
    """balance.net_debt from a build.py whose bridge(inputs, target date) works it out on the set's own lines (AMZN): the balance sheet figure plus the
    cash between its date and the target date that the engine's cash flow leaves out, less the costs it charges that take no cash."""
    return {keys[0]: {'value': _mod(build).bridge(_RI(d), d['horizon'])[0]}}


LINE = {'constant int_exp': 'interest', 'constant net_interest_q': 'interest', 'constant int_inc': 'other_income', 'constant oth_inc': 'other_income'}


@recipe
def build_lines(d, keys, build, alt=None, form='file'):
    """A build.py whose build() returns {label: {interest, other_income}}. form: 'file' build(path, alt) (T, GOOGL, META); 'rows' build(quarters,
    engine_quarters(path), alt) (ABT)."""
    m = _mod(build); r = _file(d, (lambda p: m.build(p, alt)) if form == 'file' else (lambda p: m.build(_RI(d)['quarters'], m.engine_quarters(p), alt)))
    v = next(x for x in r if isinstance(x, dict) and any(isinstance(y, dict) and 'kind' in y for y in x.values()))
    return {k: {l: x[LINE[k]] for l, x in v.items() if x['kind'] == 'forecast'} for k in keys}


@recipe
def alphabet_costs(d, keys, base, people, depreciation, operations, growth, operations_with='compute'):
    """GOOGL Alphabet-level costs: people grow {year: rate} a year, depreciation with revenue, operations with internal compute in service
    ((1 - cloud_share) x srv_stock), or with revenue."""
    R = _RI(d); L = R['quarters']['labels']; b = L.index(base); g = {x['id']: x['quarters'] for x in R['drivers']}; rev = {q['label']: q['revenue'] for q in _rows(R)}
    r0 = _q(R)['reported'][base]['revenue']; ic = lambda i: (1 - g['cloud_share'][i]) * g['srv_stock'][i]; h, out = 1.0, {}
    for i in range(b + 1, len(L)):
        h *= (1 + growth[L[i][-6:]]) ** .25  # source: a yearly rate spread over four quarters
        if L[i] in rev: x = rev[L[i]] / r0; out[L[i]] = round(-(people * h + depreciation * x + operations * (ic(i) / ic(b) if operations_with == 'compute' else x)), 1)
    return {keys[0]: out}


@recipe
def vst_pause(d, keys, build, pjm=None):
    """VST data-center pause past the horizon: moratorium() run from the text of the script that wrote it, so there is one calculation.
    pjm: {year: $M}, eastern terms worked out again after that script (driver_models/VST/aws_1223), in place of its own for those years."""
    import subprocess, model_engine as me
    R = copy.deepcopy(_RI(d)); src = open(os.path.join(HERE, build)).read()
    def rows(r): m = me.resolve_drivers(me.apply_buyback_reprice(r)[0]); y = me.project(m); return y, me.quarter_rows(m, y)
    lab = [q['label'] for q in rows(copy.deepcopy(R))[1]]
    ns = dict(json=json, copy=copy, dt=dt, subprocess=subprocess, sys=sys, me=me, engine_rows=rows, RB=os.path.join(HERE, 'driver_models/VST/rebuild_1109'), DRV={x['id']: x for x in R['drivers']},
              Y28=[i for i, l in enumerate(lab) if l.endswith('FY2028')], Y29=[i for i, l in enumerate(lab) if l.endswith('FY2029')])
    exec(src[src.index('H = dt.date(2027, 11, 5)'):src.index('adj = next(a for a in RI')], ns); ns['PJM'].update({int(y): v for y, v in (pjm or {}).items()}); m = ns['moratorium'](R)
    return {keys[0]: {'fixed': round(m['psum'], 1), 'pre': round(m['term'], 4)}}


# ------------------------------------------------------------------ running them
def _run(d, recs):
    """{key: what its recipe gives} on d as it stands; inputs with one recipe and one set of args are one call."""
    G, out = {}, {}
    for k, r in recs.items(): G.setdefault(r['recipe'] + json.dumps(r['args'], sort_keys=True), []).append(k)
    for ks in G.values(): r = recs[ks[0]]; out.update(RECIPES[r['recipe']](d, ks, **copy.deepcopy(r['args'])))
    return out


def settle(d, recs):
    """Write every recipe's figures until none moves."""
    R = _RI(d)
    n = len(R['quarters']['labels'])  # each round fixes at least the next quarter of a roll, so more rounds than quarters means it never settles
    for _ in range(n):
        v = {k: x for k, x in _run(d, recs).items() if not same(current(R, k, x), x)}
        if not v: return
        for k, x in v.items(): _put(R, k, x)
    raise ValueError(f"{', '.join(v)}: still moving after {n} passes")


def _path(key):
    kind, _, n = key.partition(' ')
    if kind == 'balance': return re.compile(rf'(?:.*\.)?balance\.{re.escape(n)}')
    return re.compile(rf'(?:.*\.)?drivers\[id={re.escape(n)}\]\.quarters\[(\d+):(\d+)\]' if kind == 'driver' else rf'(?:.*\.)?driver_build\.quarters\.constants\.{re.escape(n)}\[(\d+):(\d+)\]')


def options(d, key):
    """(item, option, patch entry, {label: typed figure}) of every option that is the input's own recipe with other args."""
    R = _RI(d); L = R['quarters']['labels']; P = _path(key)
    for it in d.get('judgment_alternatives') or []:
        for o in it.get('alternatives') or []:
            for pt in o.get('patch') or []:
                m = P.fullmatch(str(pt.get('path')))
                if m and 'derived' in pt and key.startswith('balance'): yield it, o, pt, {'value': pt.get('value')}
                elif m and 'derived' in pt and isinstance(pt.get('value'), list): yield it, o, pt, {l: v for l, v in zip(L[int(m[1]):int(m[2])], pt['value'])}


def _args(r, pt): return dict(r, args=dict(r['args'], **pt['derived']))


def sync(d, options_too=True, today=None):
    R = _RI(d); D = R.get('derived_lines') or {}; today = today or dt.date.today().isoformat(); L, live, old = [], {}, {}
    if not D: return []
    for k, r in D.items():
        if r['recipe'] not in RECIPES: raise ValueError(f"{k}: no recipe {r['recipe']}")
        ahead = _ahead(R); bk = {l: v for l, v in r['booked'].items() if l in ahead or _single(k)}; cur = current(R, k, bk)
        if r.get('held'):
            v = _run(d, {k: r})[k]
            if not same(current(R, k, v), v): L.append(f"{k}: held ({r['held']}); its formula gives {_show(v)}")
            continue
        if not same(cur, bk):
            hit = next((pt for _, _, pt, v in options(d, k) if same({l: v.get(l) for l in bk}, cur)), None) if not k.startswith('adjustment') else None
            if hit is None: L.append(f'{k}: typed since it was last worked out, left as typed'); continue
            r['args'] = _args(r, hit)['args']; r['booked'] = dict(cur)
        live[k] = r; old[k] = current(R, k)
    if not live: return L
    y0 = {k: _years(R, k) for k in live}; settle(d, live); moved = [k for k in live if not same(old[k], current(R, k))]
    for k in live: r = live[k]; r['booked'] = current(R, k, r['booked'])
    if moved: L += _write(d, live, moved, old, y0, today)
    if options_too: L += _options(d, live)
    return L


def _options(d, live):
    """Re-run the options that are a followed input's recipe with other args, each on the set with the rest of its own patch in it."""
    import judgment_check as JC
    R = _RI(d); jobs, n = {}, []
    for k in live:
        for it, o, pt, v in options(d, k): jobs.setdefault(id(o), (it, o, []))[2].append((k, pt, v))
    for it, o, P in jobs.values():
        for _, pt, _ in P: (o.get('base_at') or {}).pop(pt['path'], None)  # alt_base.py shifts a typed path with the booked one it was stamped on; this path is re-worked here, so it is stamped anew
        t = copy.deepcopy(d); mine = [pt for _, pt, _ in P]; JC.apply_patches(_RI(t), copy.deepcopy([pt for pt in o['patch'] if pt not in mine]))
        typed = lambda k: any(_path(k).fullmatch(str(pt.get('path')) + s) for s in ('', '[0:0]') for pt in o['patch'] if pt not in mine)
        # typed: a path to some quarters, or to the whole list (no [a:b] at its end)
        settle(t, dict({k: r for k, r in live.items() if not typed(k)}, **{k: _args(live[k], pt) for k, pt, _ in P}))
        pairs, met = {}, {}
        for k, pt, v in P:
            w = dict(v, **{l: x for l, x in current(_RI(t), k, v).items()})
            if same(v, w): continue
            y1 = _years(_RI(t), k); pt['value'] = w['value'] if k.startswith('balance') else list(w.values()); n.append(f"{it.get('item')}: {str(o.get('build'))[:60]}"); pairs.update(_pairs(v, w))
            if live[k].get('metric'): met[live[k]['metric']] = y1
        for pt in o['patch']:
            if pt.get('path') == 'driver_build.ntm':
                for a, y1 in met.items(): _metric(pt['value'], a, y1)
        if pairs: o['build'] = swap(str(o.get('build') or ''), pairs)
    return [f'{len(dict.fromkeys(n))} option(s) re-run on the same formula: ' + '; '.join(dict.fromkeys(n))] if n else []


# ------------------------------------------------------------------ year sums, printed figures, text
def _years(R, key):
    """{year: figure} over all its quarters: the sum, the mean, or the mean weighted by the driver named in agg 'wmean:<id>'."""
    if _single(key): return {}
    n, f = _node(R, key); L = R['quarters']['labels']; q = n[f]; agg = str(n.get('agg') if key.startswith('driver') else (R.get('derived_lines') or {}).get(key, {}).get('agg') or 'sum'); Y = {}
    w = next(x for x in R['drivers'] if x['id'] == agg[6:])['quarters'] if agg.startswith('wmean:') else None
    for l, i in zip(L, range(len(L))): Y.setdefault(l[-6:], []).append(i)  # source: the last six characters of a quarter label are its year ('Q1 FY2027')
    return {y: (sum(q[i] * w[i] for i in ix) / sum(w[i] for i in ix) if w else sum(q[i] for i in ix) / (len(ix) if agg == 'mean' else 1)) for y, ix in Y.items() if all(isinstance(q[i], (int, float)) for i in ix)}


FORMS = [(1, 0, ',', ''), (1, 1, ',', ''), (1, 2, ',', ''), (1, 0, '', ''), (1, 4, '', ''), (100, 1, '', '%'), (100, 2, '', '%')]  # scale, decimals, thousands, unit


def _form(v, f, e=0): return f'{f[0] * v + e * 10 ** -f[1]:{f[2]}.{f[1]}f}{f[3]}'  # source: print format only


def _pairs(a, b, ya=None, yb=None, single=False):
    """{old printed run: new one} for the year sums and for each year's quarters, in every form a text prints them; single: lone figures too."""
    out, bad = {}, set(); G = [(list(a.values()), list(b.values()))]
    for y in dict.fromkeys(l[-6:] for l in a): ls = [l for l in a if l.endswith(y)]; G.append(([a[l] for l in ls], [b[l] for l in ls]))  # source: the last six characters of a quarter label are its year ('Q1 FY2027')
    if ya is None: ya, yb = ({y: sum(x[l] for l in x if l.endswith(y)) for y in dict.fromkeys(l[-6:] for l in x)} for x in (a, b))  # source: the last six characters of a quarter label are its year ('Q1 FY2027')
    ys = list(ya); G += [([ya[y] for y in s], [yb[y] for y in s]) for i in range(len(ys)) for j in range(i + 2, len(ys) + 1) for s in [ys[i:j]]]
    if single:  # a lone figure: a quarter, a year, or the sum of four quarters in a row (the year to the horizon)
        s4 = [(sum(list(a.values())[i:i + 4]), sum(list(b.values())[i:i + 4])) for i in range(len(a) - 3)]  # source: four quarters make a year
        G += [([a[l]], [b[l]]) for l in a] + [([ya[y]], [yb[y]]) for y in ya] + [([x], [z]) for x, z in s4]
    for o, n in G:
        for f in FORMS:
            fn = [_form(v, f) for v in n]; olds = list(itertools.product(*({_form(v, f), _form(v, f, .06), _form(v, f, -.06)} for v in o))) if len(o) < 6 else [[_form(v, f) for v in o]]  # source: print format: rounding of the last digit
            for fo in olds:  # .06 of the last digit: a sum the text took from unrounded quarters may round the other way
                for sep in (' / ', '/', ', ') if len(o) > 1 else ('',):
                    x, z = sep.join(fo), sep.join(fn)
                    if len(o) == 1 and len(re.sub(r'\D', '', x)) < 3: continue  # '0' or '12' alone could be anything; source: print format: figures too short to be told apart
                    if out.get(x, z) != z: bad.add(x)
                    out[x] = z
    return {x: z for x, z in out.items() if x not in bad and x != z}


def swap(text, pairs):
    """Old printed figures -> new ones in one go, never inside a quotation, and never a part of a longer run (it would end half old)."""
    import exit_growth as EG
    if not pairs or not text: return text
    q = [m.span() for m in EG._QUOTE.finditer(text)]; pat = re.compile('|'.join(rf'(?<![\d.,])(?<!\d / )(?<!\d/){re.escape(a)}(?![\d%]|[.,]\d| ?/ ?-?\d)' for a in sorted(pairs, key=len, reverse=True)))
    return pat.sub(lambda m: m[0] if any(a <= m.start() < b for a, b in q) else pairs[m[0]], text)


def _show(v):
    ls = list(v); return (f'{ls[0]} to {ls[-1]} ' if len(ls) > 1 and 'fixed' not in v else '') + _num(v.values())


_LEAD = re.compile(r'UPDATE \d{4}-\d\d-\d\d: re-worked on the current lines of this set')


def lead(text, line):
    """`line` in front of the text, which stays word for word; an earlier line of this kind goes behind PREVIOUS:."""
    import relative_dates as RD
    if not _LEAD.match(text): return f'{line} || {text}'
    old, _, rest = text.partition(' || '); cur = RD._current(rest); hist = rest[len(cur):]
    return f"{line} || {cur.removesuffix(' || ')} || PREVIOUS: {old}" + (f" || {hist.partition(':')[2].strip()}" if hist else '')


def _metric(ntm, start, years):
    """The yearly sums a segment formula prints as its first figure ('-37447.5*(1-0.17)')."""
    k = next(x for x in ntm if x.partition('name=')[2].startswith(start)); Y = ntm[k]['years']; ys = list(years)[-len(Y):]
    for i, y in enumerate(ys):
        if Y[i] is not None: Y[i] = re.sub(r'^-?[\d.]+(?=\*)', f'{years[y]:.1f}', Y[i])


def _write(d, live, moved, old, y0, today):
    R = _RI(d); L, T = [], {}; rows = R.get('inputs_detail') or []; cn = _q(R).get('constants_note')
    def at(o, f, key): T.setdefault((id(o), f), (o, f, []))[2].append(key)
    for k in live:
        n = k.partition(' ')[2]; r = live[k]
        rw = [x for x in rows if (str(x.get('input')) == f'driver:{n}' if k.startswith('driver') else str(x.get('input')).startswith(r.get('row') or n) if r.get('row') or k.startswith('adj') else False)]
        for x in rw: at(x, 'derivation', k)
        if k.startswith('driver'): at(_node(R, k)[0], 'derivation', k)
        elif k.startswith('adjustment'): at(_adj(R, k)[0], 'note', k)
        elif isinstance(cn, dict) and isinstance(cn.get(n), dict): at(cn[n], 'derivation' if 'derivation' in cn[n] else 'source', k)
        elif isinstance(cn, str): at(_q(R), 'constants_note', k)
        if k not in moved: continue
        new = current(R, k); y1 = _years(R, k)
        if k.startswith('adjustment'):
            a, _ = _adj(R, k); g = R['comps_summary']['growth_term']['factor']; o_ = round(old[k]['fixed'] + old[k]['pre'] * g, 1)
            P = {f'{o_:,.1f}': f"{a['value']:,.1f}"}; L.append(f"{k}: {o_:,.1f} -> {a['value']:,.1f}")
        else:
            P = _pairs(old[k], new, y0[k], y1, single=True); L.append(f'{k}: {_show(old[k])} -> {_show(new)}')
            if k.startswith('driver') and isinstance(_node(R, k)[0].get('years'), list):
                nd = _node(R, k)[0]; nd['years'] = [round(y1[y]) if isinstance(o, int) else y1[y] for o, y in zip(nd['years'], list(y1)[-len(nd['years']):])]
            if r.get('metric'): _metric(R['driver_build']['ntm'], r['metric'], y1)
        ex = {x: z for x, z in P.items() if re.search(r'\d( / |/|, )-?\d', x)}
        if k.startswith('driver'):  # '<label>: <base> -> <year>/<year>/... (': every year from the driver itself, so a line that was already old is put right too
            nd = _node(R, k)[0]; tail = lambda x: re.sub(r'(-> )(-?[\d.,]+)((?:/-?[\d.,]+)+)', lambda m: m[1] + '/'.join(_form(y1[y], (1, len(m[2].partition('.')[2]), ',', '')) for y in list(y1)[-(m[3].count('/') + 1):]), x, count=1)
            for x in rw: x['value'] = tail(x['value']) if isinstance(x.get('value'), str) else x.get('value')
            if isinstance(d.get('key_drivers'), list): d['key_drivers'] = [tail(x) if isinstance(x, str) and x.startswith(str(nd.get('label'))) else x for x in d['key_drivers']]
        for x in rw:
            v = x.get('value')
            if isinstance(v, str): x['value'] = swap(v, P)
            elif isinstance(v, float): x['value'] = float(P.get(str(v), v))
        d['key_drivers'] = [swap(x, ex) if isinstance(x, str) else x for x in d['key_drivers']] if isinstance(d.get('key_drivers'), list) else d.get('key_drivers')
        for it in d.get('judgment_alternatives') or []:
            os_ = it.get('alternatives') or []; hit = [o for o in os_ if any(not k.startswith('adj') and _path(k).fullmatch(str(pt.get('path'))) for pt in o.get('patch') or [])]
            if r.get('metric'):
                for o in os_:
                    for pt in o.get('patch') or []:
                        if pt.get('path') == 'driver_build.ntm' and o not in hit: _metric(pt['value'], r['metric'], y1)
            if hit and isinstance(it.get('booked'), str): it['booked'] = swap(it['booked'], ex)
            for o in hit:
                if isinstance(o.get('build'), str): o['build'] = swap(o['build'], ex)
    for o, f, ks in T.values():
        if not set(ks) & set(moved): continue
        def one(k):
            nm = k.partition(' ')[2]
            if k.startswith('adjustment'): return f"{_adj(R, k)[0]['value']:,.1f} $M"
            if k.startswith('balance'): return f"{nm} {current(R, k)['value']:,.1f} $M" + (f" (was {old[k]['value']:,.1f})" if k in moved else ', unchanged')
            y = {a: b for a, b in _years(R, k).items() if a in {l[-6:] for l in old[k]}}; z = {a: y0[k][a] for a in y}  # source: the last six characters of a quarter label are its year ('Q1 FY2027')
            return f'{nm} {_show(current(R, k))}; {", ".join(y)} {_num(y.values())}' + (f' (was {_num(z.values())})' if k in moved else ', unchanged')
        line = f"UPDATE {today}: re-worked on the current lines of this set (derived_lines.py, the formula below): " + '; '.join(one(k) for k in ks) + '. The text after this line is the calculation before the re-run.'
        o[f] = lead(str(o.get(f) or ''), line)
    return L


def _num(v): big = max(map(abs, v)); return ' / '.join(f'{x:.6f}' if big < .01 else f'{x:.4f}' if big < 2 else f'{x:,.0f}' if big >= 1000 else f'{x:,.1f}' for x in v)  # source: print format only


def record(d, key, recipe, args, **kw):
    """Follow an input from here on: the record with its figures as they stand (a build that books a worked-out input calls this)."""
    R = _RI(d); r = dict(recipe=recipe, args=args, **kw); v = _run(d, {key: r})[key]
    r['booked'] = current(R, key, v); R.setdefault('derived_lines', {})[key] = r; return v


def followed(R): return {k: r for k, r in (R.get('derived_lines') or {}).items() if not r.get('held')}


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) != 3 or a[0] != 'show': sys.exit(__doc__)  # source: the command line above
    for l in sync(json.load(open(os.path.join(os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs')), a[1], a[2], 'supervisor.json')))) or ['nothing to change']: print(l)
