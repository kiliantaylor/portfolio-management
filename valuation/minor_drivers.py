"""Minor drivers go on company guidance, guidance x the usual beat, or a light build, never a full build (doc "Key drivers by name",
section "Kilian's decision (Dec 20)"; the list per name was posted to him 2026-12-21). Design: adhoc/minor_drivers_1223/DESIGN3.md (RULES 66).

  python3 minor_drivers.py brief SYM   what the next update does with each minor driver (added to brief_update.md by name_update.py start)
  python3 minor_drivers.py check       every table entry names a driver of the name's newest set, a method and what that method needs

Table data/minor_drivers.json: names.SYM.DRIVER = {method: guide | guide_x_beat | light | shared,
  guided: [metric names in the set's guidance list, reference.guidance], record: metric of the guidance_check row with the beat record,
  less: {text, expr} for a residual (what comes off the guided total; expr on the set's drivers at that quarter),
  source, watch (light / shared: where the stored path comes from and the evidence that moves it), note}.
No period and no formula is stored: the statements for unreported periods are read from the set each time.
book() writes one driver's new forecast quarters into a set for a fix build (runs/U/SYM/fixes/)."""
import functools, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files'); sys.path.insert(0, HERE)
TABLE = os.path.join(HERE, 'data', 'minor_drivers.json')
METHODS = {'guide': 'straight company guidance', 'guide_x_beat': 'company guidance x its usual beat', 'light': 'light build', 'shared': 'shared figure, read from its file'}
DOC = 'https://claude.ai/artifact/PRb9ciAqVF1DK22S4zbrDr'


def table(): return json.load(open(TABLE, encoding='utf-8'))


def ri(d): return d['model']['reconciled_inputs']


@functools.lru_cache(None)
def newest(s):
    """(round, set) the name's live research target comes from: the set_file its newest nightly result names (listing every
    round of 11 names over the network folder took a minute, 2026-12-23)."""
    R = os.path.join(HERE, 'runs')
    for D in sorted((x for x in os.listdir(R) if re.fullmatch(r'\d{4}-\d\d-\d\d', x)), reverse=True):
        try: f = (json.load(open(os.path.join(R, D, s, 'result.json'), encoding='utf-8')).get('research_leg') or {}).get('set_file')
        except FileNotFoundError: continue
        if f: return f.split('/')[1], json.load(open(os.path.join(HERE, f), encoding='utf-8'))
    return None, None


def mid(g):
    """Midpoint of a statement: its point, or low and high; a one-sided 'at least' has none."""
    if g.get('point') is not None: return float(g['point'])
    return (float(g['low']) + float(g['high'])) / 2 if g.get('low') is not None and g.get('high') is not None else None


def quarters_of(RI, fy):
    """Positions on the set's quarter grid of a period ('Q4 FY2026', 'FY2027'; a set may write 'Q4 2026')."""
    m = re.fullmatch(r'\s*(?:Q([1-4])\s+)?(?:FY\s*)?(\d{4})\s*', str(fy or ''))
    if not m: return []
    return [i for i, l in enumerate(RI['quarters']['labels']) if l.endswith(m.group(2)) and (not m.group(1) or l.startswith(f'Q{m.group(1)} '))]


def statements(RI, metrics):
    """The company's statements on these lines for periods with a quarter still to report, in period order."""
    na, out = int(RI['quarters']['actual']), []
    for g in (RI.get('reference') or {}).get('guidance') or []:
        q = quarters_of(RI, g.get('fy'))
        if g.get('metric') in metrics and q and q[-1] >= na: out.append((q, g))
    return [g for _, g in sorted(out, key=lambda x: (x[0][-1], len(x[0])))]


def beat(RI, metric):
    """(median result against the guide midpoint as a fraction, periods in the record) of a guidance_check line; (None, 0) without one."""
    for g in RI.get('guidance_check') or []:
        t = g.get('track_record') or {}; P = t.get('periods') or []
        if g.get('metric') != metric or not P: continue
        v = sorted(float(p['actual_vs_mid_pct']) for p in P if p.get('actual_vs_mid_pct') is not None)
        r = [mid(dict(low=p.get('first_guide_low'), high=p.get('first_guide_high'), point=p.get('first_guide_point'))) for p in P]
        # the rows store the result either in percent or as a fraction: the record's own guide and actual say which
        w = sorted(float(p['actual']) / m - 1 for p, m in zip(P, r) if m and p.get('actual') is not None)
        v = w or v; n = len(v)
        return ((v[n // 2] + v[(n - 1) // 2]) / 2, n) if n else (None, 0)
    return None, 0


def ev(RI, expr, i, **extra):
    """expr on the set's quarterly drivers and constants at quarter i, with the engine's own evaluator."""
    import model_engine, model_drivers  # noqa: F401 (model_drivers needs the engine loaded first)
    ns = {k: v[i] for k, v in (((RI.get('driver_build') or {}).get('quarters') or {}).get('constants') or {}).items()}
    ns.update({x['id']: x['quarters'][i] for x in RI['drivers'] if x.get('quarters')}); ns.update(extra)
    return model_drivers._ev(expr, ns, 'minor driver')


def years_of(RI, drv):
    """The driver's fiscal years from its quarters, as the engine adds them."""
    import model_engine, model_drivers  # noqa: F401
    q, how, w = drv['quarters'], drv.get('agg', 'mean'), None
    if how.startswith('wmean:'): w = [ev(RI, how[6:], i) for i in range(len(q))]
    return [model_drivers._agg(q[i:i + 4], 'mean' if w else how, w[i:i + 4] if w else None) for i in range(0, len(q), 4)]  # source: four quarters a fiscal year


def spread(old, total):
    """total shared over quarters in the proportions of old."""
    return [v * total / sum(old) for v in old]


def book(d, sym, did, path, method, source, text, dp, day, whole=False):
    """Write a driver's forecast quarters ({quarter position: value}) with its years, working and guide_use into set d. whole: text gives the
    basis of every forecast quarter, so the working it replaces is history ("BEFORE:", as forecast_lint reads it)."""
    RI = ri(d); na = int(RI['quarters']['actual']); x = next(x for x in RI['drivers'] if x['id'] == did)
    if min(path) < na: raise SystemExit(f'{sym} {did}: quarter {RI["quarters"]["labels"][min(path)]} is reported')
    old = list(x['years'])
    for i, v in path.items(): x['quarters'][i] = round(v, dp)
    new = years_of(RI, x)[1:]; x['years'] = [round(v, max(dp, 6) if x['agg'].startswith('wmean') else dp) for v in new]
    f = lambda v: ' / '.join(f'{a:,.{4 if abs(a) < 1 else 1}f}' for a in v)
    note = f'UPDATE {day} (minor driver on {METHODS[method]}, Key drivers doc {DOC}): {text} Years {f(old)} -> {f(x["years"])}. || ' + 'BEFORE: ' * whole
    x['derivation'] = note + str(x.get('derivation') or '')
    x['guide_use'] = dict(kind=method, source=source, kilian_picked=dict(where=DOC, quote=(
        "Not his own words: the doc's record of his Dec 20 answer, which reached the project through another chat: every name but Booking, Vistra "
        "and Broadcom 'takes the calls as written below'.")))
    for r in RI['inputs_detail']:
        if r.get('input') != f'driver:{did}': continue
        r['derivation'] = x['derivation']
        g = (lambda v: f'{v:.6f}') if x['agg'].startswith('wmean') else (lambda v: f'{v:,.1f}')
        r['value'], n = re.subn(r'(:\s*\S+ -> )[\d.,/-]+( \()', lambda m: m.group(1) + '/'.join(g(v) for v in x['years']) + m.group(2), r['value'], count=1)
        if n != 1: raise SystemExit(f'{sym} {did}: inputs_detail value not in the form "base -> years": {r["value"][:120]}')
    return x


def row(d, did, metric, fy, v, why, **more):
    """The guidance_check row a booked driver answers: our value beside the guide, with the driver's guide_use."""
    RI = ri(d); g = next(g for g in RI['guidance_check'] if g['metric'].startswith(metric) and g['fy'] == fy)
    lo, hi = (g['guide_low'], g['guide_high']) if g.get('guide_low') is not None else (g['guide_point'],) * 2
    m, was, old = (lo + hi) / 2, g.get('gap_to_mid_pct'), g.get('our_value')
    if was is not None: g['gap_to_mid_pct'] = round((v / m - 1) * (100 if abs(was - (old / m - 1) * 100) < abs(was - (old / m - 1)) else 1), 4)  # rows hold it as % or as a share: keep the row's own
    g.update(our_value=round(v, 1), position='below' if v < lo else 'above' if v > hi else 'inside', why=why, guide_use=next(x for x in RI['drivers'] if x['id'] == did)['guide_use'], **more)
    if 'drivers_imply' in g: g['drivers_imply'] = round(v, 1)


def lines(s, RI, T):
    out = []
    for did, e in T.items():
        l = [f'- `{did}`: {METHODS[e["method"]]}.']
        if e.get('guided'):
            st = statements(RI, e['guided'])
            for g in st:
                m = mid(g); q = quarters_of(RI, g['fy']); l.append(f'  - {g["metric"]}, {g["fy"]}: ' + (f'{m:,.4g}' if m is not None and abs(m) < 1 else f'{m:,.1f}' if m is not None
                         else f'at least {g.get("low")}' if g.get('low') is not None else str(g.get('note'))) + f' (stated {g.get("as_of")})' + (
                         f'; comes off it: {e["less"]["text"]} = {sum(ev(RI, e["less"]["expr"], i) for i in q):,.1f} in this set' if e.get('less') and len(q) == 1 else ''))
            if not st: l.append('  - no current guide in the set: read it from the new release')
            if e['method'] == 'guide_x_beat':
                b, n = beat(RI, e.get('record')); l.append(f'  - usual beat: {b:+.2%} (median of {n})' if n else '  - no beat record: straight guide')
        if e.get('source'): l.append(f'  - stored path: {e["source"]}')
        if e.get('watch'): l.append(f'  - moves only with: {e["watch"]}')
        if e.get('note'): l.append(f'  - {e["note"]}')
        out += l
    return out


def brief(s, d=None):
    T = table()['names'].get(s)
    if not T: return ''
    if d is None: d = newest(s)[1]
    if d is None: return ''
    return ('\n\n## Minor drivers: no full build (minor_drivers.py; Key drivers doc)\n\nSpend the time on the key drivers. For each driver below: put '
            'the guided periods on the method named, from the newest release and call. A light or shared one: compare the last actual with the stored '
            'path and read what moves it; change it only where one of those changed, with one sourced rate, no bottom-up build and no alternatives. '
            'Periods with no guide keep the stored path. A later pick of Kilian\'s on a driver wins.\n\n' + '\n'.join(lines(s, ri(d), T)) + '\n')


def check():
    P = []
    for s, T in table()['names'].items():
        U, d = newest(s)
        if d is None: P.append(f'{s}: no live set'); continue
        RI = ri(d); ids = {x['id'] for x in RI['drivers']}; rec = {g.get('metric') for g in RI.get('guidance_check') or []}
        for did, e in T.items():
            w = f'{s} {did}'
            if did not in ids: P.append(f'{w}: not a driver of the {U} set')
            if e.get('method') not in METHODS: P.append(f'{w}: method {e.get("method")!r}'); continue
            if e['method'].startswith('guide') and not e.get('guided'): P.append(f'{w}: names no guided line')
            if e['method'] == 'guide_x_beat' and e.get('record') not in rec: P.append(f'{w}: no guidance_check line {e.get("record")!r} in the {U} set')
            if not e['method'].startswith('guide') and not (e.get('source') and e.get('watch')): P.append(f'{w}: needs source and watch')
    return P


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['brief'] and len(a) == 2: print(brief(a[1]))
    elif a == ['check']:
        P = check(); print('\n'.join(P) or 'minor drivers: table matches every newest set'); sys.exit(1 if P else 0)
    else: sys.exit(__doc__)
