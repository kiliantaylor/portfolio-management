"""One market figure per market, shared by every name that uses it (Kilian 2026-12-16, "Credo grows the AI optical market +50% in
2027, while Broadcom grows it +76%. how did this happen"). Cause: CRDO and COHR moved to LightCounting's base case on Kilian's 12-02
card, AVGO's optics line (rebuilt 12-10) kept the upside figure, and nothing tied the names together; only the Big-4 capex path had
a cross-name check (shared_inputs.py). This file is that check for every market size or growth figure that more than one name uses.

Registry: driver_models/shared_markets.json. Each market: label, unit, measure ('level' or 'growth'), dp, values {CY: v}, source,
decisions, history, detect (a pattern that marks a set as using the market), consumers {SYM: spec}. A consumer spec says where the
name's set keeps the figure:
  kind 'driver' (reconciled_inputs.drivers[id=row]) or 'constant' (driver_build.quarters.constants[row]);
       field 'years' (+ map {set year label: CY label}) or 'quarters' (calendar-quarter ends, summed by calendar year);
  kind 'declared': reconciled_inputs.shared_markets[<market>].values {CY: v}, with `uses` = the drivers built on it; a set with no
       declaration passes only when every value it needs appears in the text of those drivers (as +3.1% / 3.1% / 65.00 / 65.0);
  holds 'level' or 'growth' (what the row's numbers are), scale (row units per registry unit, levels only), labels (the calendar
  years the name uses; default every year both sides have).
Values compare with == at the registry's precision (dp for levels, 4 places for growth fractions); no tolerance (RULES 54).

Enforced (no override):
  - name_update.py finish SYM: a consumer whose set differs from the shared figure is refused (problems()).
  - name_update.py fix SYM: the same, but one already live that the fix leaves alone is flagged instead (last_step.py, RULES 28).
  - routines/precommit.py: a staged runs/U/SYM/supervisor.json that changes a consumer's market figure to anything but the shared
    figure is refused (commit_problems()). An unchanged old mismatch does not block nightly re-mark commits; finish refuses it.
  - name_update.py start SYM: the brief carries the shared figures the set must use (brief()).
  - A finished set whose text matches a market's `detect` pattern but is not a registered consumer gets a finish flag (unregistered()).

    python3 shared_markets.py show                  registry
    python3 shared_markets.py check [D]             every consumer's research round (on D, default today) against the registry
    python3 shared_markets.py problems U SYM        what finish would refuse for SYM's round U
    python3 shared_markets.py brief SYM             the brief section for SYM's next update
Tests: python3 test_shared_markets.py
"""
import datetime as dt, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
REG = os.path.join(HERE, 'driver_models', 'shared_markets.json')
RUNS = os.path.join(HERE, 'runs')
GDP = 4  # growth fractions compare at 4 places (0.1938 = +19.38%)


def load():
    try: return json.load(open(REG))
    except (OSError, ValueError): return dict(markets={})


def _ri(U, s):
    S = json.load(open(os.path.join(RUNS, U, s, 'supervisor.json')))
    return (S.get('model') or {}).get('reconciled_inputs') or {}


def _cy_quarters(vals, ends):
    """{CY: sum} over calendar years with all four calendar quarters in the set (ends on Mar/Jun/Sep/Dec month-ends)."""
    if any(int(e[5:7]) % 3 or int(e[8:10]) < 28 for e in ends): return None
    by = {}
    for v, e in zip(vals, ends): by.setdefault('CY' + e[:4], []).append(float(v))
    return {k: sum(x) for k, x in by.items() if len(x) == 4}


def _growth(lv):
    return {k: lv[k] / lv[p] - 1 for k in lv for p in ['CY%d' % (int(k[2:]) - 1)] if p in lv and lv[p]}


def _r(m, v, measure): return round(float(v), GDP if measure == 'growth' else m.get('dp', 2))


def shared(m, measure):
    """The registry's figure in `measure` ({CY: rounded v})."""
    v = {k: float(x) for k, x in (m.get('values') or {}).items()}
    if measure == 'growth' and m['measure'] == 'level': v = _growth(v)
    return {k: _r(m, x, measure) for k, x in v.items()}


def _forms(v, measure):
    if measure == 'growth':
        p = v * 100; f = {f'{p:+.1f}%', f'{p:+.2f}%'}  # signed only: '3.1%' would also match a '-3.1%' elsewhere in the text
        if round(p, 1) == round(p): f.add(f'{p:+.0f}%')
        return f
    return {f'{v:,.2f}', f'{v:.2f}', f'{v:,.1f}', f'{v:.1f}'}


def consumer_values(ri, c, mid):
    """(values {CY: v} in the consumer's compare measure, problem or None). None values = no row (see the problem)."""
    hold = c.get('holds', 'level'); meas = c.get('compare', hold); sc = float(c.get('scale', 1))
    if c['kind'] == 'declared':
        d = ((ri.get('shared_markets') or {}).get(mid) or {}).get('values')
        if d is None: return None, None
        raw = {k: float(x) for k, x in d.items()}
    else:
        if c['kind'] == 'driver':
            row = next((x for x in ri.get('drivers') or [] if x.get('id') == c['row']), None)
            vals = None if row is None else row.get(c.get('field', 'years'))
        else:
            vals = (((ri.get('driver_build') or {}).get('quarters') or {}).get('constants') or {}).get(c['row'])
        if vals is None: return None, f"no {c['kind']} row '{c['row']}'"
        if c.get('field', 'years') == 'quarters':
            raw = _cy_quarters(vals, (ri.get('quarters') or {}).get('ends') or [])
            if raw is None: return None, f"'{c['row']}' quarters are not calendar quarters; keep the market in a years row (map) instead"
        else:
            labs = [y.get('label') for y in ri.get('years') or []]
            if len(labs) != len(vals): return None, f"'{c['row']}' has {len(vals)} years for {len(labs)} year labels"
            raw = {c['map'][l]: float(v) for l, v in zip(labs, vals) if l in (c.get('map') or {})}
    if hold == 'level':
        raw = {k: v / sc for k, v in raw.items()}
        if meas == 'growth': raw = _growth(raw)
    return {k: (round(v, GDP) if meas == 'growth' else round(v, 2)) for k, v in raw.items()}, None


def _text(ri, ids):
    out = [json.dumps(x) for x in ri.get('drivers') or [] if x.get('id') in ids]
    out += [json.dumps(x) for x in ri.get('inputs_detail') or [] if str(x.get('input', '')).split(':')[-1] in ids]
    return ' '.join(out)


def market_problems(ri, s, mid, m, where):
    c = (m.get('consumers') or {}).get(s)
    if c is None: return []
    meas = c.get('compare', c.get('holds', 'level'))
    want = shared(m, meas)
    got, prob = consumer_values(ri, c, mid)
    labs = c.get('labels') or (sorted(k for k in want if k in got) if got else sorted(want))  # no labels: every year both sides have
    want = {k: want[k] for k in labs if k in want}
    fmt = (lambda v: f'{v * 100:+.2f}%') if meas == 'growth' else (lambda v: f'{v:,.2f}')
    path = ', '.join(f'{k} {fmt(v)}' for k, v in want.items())
    if got is None and prob is None:  # declared kind, no declaration: the figures must be in the drivers built on it
        t = _text(ri, set(c.get('uses') or []))
        miss = [k for k, v in want.items() if not any(f in t for f in _forms(v, meas))]
        if not miss: return []
        return [f"{mid} ({m.get('label', mid)}): {s} {where} does not use the shared figure for {', '.join(miss)} ({path}) in "
                f"{', '.join(c.get('uses') or [])}; declare reconciled_inputs.shared_markets.{mid}.values and build on them"]
    if prob: return [f"{mid} ({m.get('label', mid)}): {s} {where}: {prob}; the shared figure is {path}"]
    if not want: return [f"{mid} ({m.get('label', mid)}): {s} {where} shares no calendar year with the registry"]
    bad = [k for k in want if got.get(k) != want[k]]
    if not bad: return []
    return [f"{mid} ({m.get('label', mid)}): {s} {where} has " + ', '.join(f"{k} {fmt(got[k]) if k in got else 'missing'}" for k in bad)
            + f" where the shared figure is {', '.join(f'{k} {fmt(want[k])}' for k in bad)} (one market, one number; RULES 54)"]


def problems(U, s):
    """Refusal lines for SYM's round U ([] when every shared market it uses equals the registry)."""
    ri = _ri(U, s); out = []
    for mid, m in load()['markets'].items(): out += market_problems(ri, s, mid, m, U)
    return out


def unregistered(U, s):
    """Flag lines: the set's text names a market's detect pattern but SYM is not one of its consumers."""
    ri = _ri(U, s); t = json.dumps(ri.get('drivers') or []); out = []
    for mid, m in load()['markets'].items():
        if s not in (m.get('consumers') or {}) and m.get('detect') and re.search(m['detect'], t):
            out.append(f"shared market {mid}: {s} {U} cites it ({m['detect']}) but is not a consumer in driver_models/shared_markets.json; "
                       f"if the model uses the figure, register {s} there so it is held to the shared number")
    return out


SUP = re.compile(r'^valuation/runs/([^/]+)/([A-Z.]+)/supervisor\.json$')


def commit_problems(changes, read, old):
    """precommit: a staged consumer set whose market figure changed and differs from the registry."""
    P = []; R = load()['markets']
    for st, p in changes:
        mt = SUP.match(p)
        if st == 'D' or not mt: continue
        U, s = mt.groups()
        if not any(s in (m.get('consumers') or {}) for m in R.values()): continue
        try: new = ((json.loads(read(p)).get('model') or {}).get('reconciled_inputs') or {})
        except ValueError: continue
        try: was = ((json.loads(old(p) or '{}').get('model') or {}).get('reconciled_inputs') or {})
        except ValueError: was = {}
        for mid, m in R.items():
            c = (m.get('consumers') or {}).get(s)
            if c is None: continue
            pr = market_problems(new, s, mid, m, U)
            if pr and (consumer_values(new, c, mid) != consumer_values(was, c, mid) or not was):
                P += [f'one market, one number (shared_markets.py): {x}. Take the shared figure into the set, or change '
                      'driver_models/shared_markets.json first if the market moved (then every consumer follows)' for x in pr]
    return P


def brief(s):
    ls = []
    for mid, m in load()['markets'].items():
        c = (m.get('consumers') or {}).get(s)
        if c is None: continue
        meas = c.get('compare', c.get('holds', 'level')); w = shared(m, meas)
        fmt = (lambda v: f'{v * 100:+.2f}%') if meas == 'growth' else (lambda v: f'{v:,.2f}')
        where = (f"reconciled_inputs.shared_markets.{mid}.values (drivers built on it: {', '.join(c.get('uses') or [])})" if c['kind'] == 'declared'
                 else f"{c['kind']} {c['row']} ({c.get('field', 'years')})")
        ls.append(f"- `{mid}` ({m.get('label', mid)}, {m.get('unit', '')}): {', '.join(f'{k} {fmt(v)}' for k, v in w.items())}. "
                  f"Source: {m.get('source', '')}. Kept in this set at {where}.")
    if not ls: return ''
    return ('\n\n## Shared market figures (shared_markets.py; Kilian 2026-12-16: one market, one number across names)\n\n'
            'Use exactly these figures wherever this set uses the market; finish and commit refuse any other value. A new forecast '
            'for the market changes driver_models/shared_markets.json (with its source), not this set alone.\n\n' + '\n'.join(ls) + '\n')


def check(D=None):
    import shared_drivers
    out = []
    for mid, m in load()['markets'].items():
        for s in m.get('consumers') or {}:
            U = shared_drivers.current_round(s, D or dt.date.today().isoformat())
            if not U: out.append(f'{mid}: {s}: no research round'); continue
            out += market_problems(_ri(U, s), s, mid, m, U)
    return out


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['show']: print(json.dumps(load(), indent=1))
    elif a[:1] == ['check']: print('\n'.join(check(a[1] if len(a) > 1 else None)) or 'all consumers on the shared figures')
    elif a[:1] == ['problems'] and len(a) == 3: print('\n'.join(problems(a[1], a[2].upper())) or 'none')
    elif a[:1] == ['brief'] and len(a) == 2: print(brief(a[1].upper()) or '(no shared markets)')
    else: print(__doc__); sys.exit(1)
