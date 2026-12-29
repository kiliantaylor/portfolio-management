"""Nightly mark of the share price that stock pay is turned into shares at (Kilian 2026-12-23: "described no plan for if spot deviates significantly").

Usage: python3 stock_price.py D [SYM ...] [--dry-run]
       python3 stock_price.py moves SYM      the research target (12m) with the stock 50% lower to 50% higher, alone and with every stock moving together, through the nightly re-mark's own code;
                                         estimates are held. The share count's own part is printed apart and is never the target's move (Kilian 2026-12-23: "that's simply not true"). Writes nothing
A set opts in with model.reconciled_inputs.shares.stock_price {ref, date, symbol, build, lines}: ref = the close the booked figures were worked out at,
symbol = the share class awards settle in, build = the name's build script, whose at_price(set file, price) gives {net_debt, annual_change, horizon,
lines}. The builds carry that price forward on the Treasury curve; the newest one is read from home.treasury.gov in the same run, handed to at_price and kept in
data/treasury_par.json, which is used, with a note, when the page does not answer (Kilian 2026-12-23: "will this updated as well"). For the set each name's research leg uses, the build is run at D's close and its figures are stored under shares.stock_price.reprice with the
booked figures they rest on, and the same for each option built with the build's --alt; model_engine.apply_stock_price uses them wherever a set is
valued, so a target and its options are on one close. Booked figures, their notes and options are never changed; a mark changes the set's hash, as the
nightly multiple and buyback marks do, so an option is sized again (judgment_check.py size) before a card can show it. A set whose name
update is in progress is skipped. Writes runs/D/stock_price.json. Tests: test_stock_price.py."""
import copy, csv, io, json, os, re, subprocess, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
import derived_lines as DL, fastcopy, judgment_check as JC, model_engine as me
from buyback_reprice import target
import stake_marks as SM
from stake_marks import close_on, set_file


def spec(d): return (((d.get('model') or {}).get('reconciled_inputs') or {}).get('shares') or {}).get('stock_price')


CURVE = 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv'
SAVED = os.path.join(HERE, 'data', 'treasury_par.json')
TENORS = ('3 Mo', '6 Mo', '1 Yr', '2 Yr', '3 Yr', '5 Yr', '7 Yr', '10 Yr', '20 Yr', '30 Yr')  # source: the columns the builds read


def treasury(D, get=lambda u: urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read().decode()):
    """{date, day, yields {tenor: percent}} of the newest Treasury par curve on or before D, and a note when it had to be the saved one."""
    try:
        rows = []
        for y in (int(D[:4]), int(D[:4]) - 1):  # source: a date starts with its year; early January has no curve of its own year yet
            rows += [(f'{m[6:]}-{m[:2]}-{m[3:5]}', r) for r in csv.DictReader(io.StringIO(get(CURVE.format(y=y)))) for m in [r['Date']]]; rows = [r for r in rows if r[0] <= D]  # source: the file's dates are MM/DD/YYYY
            rows = [r for r in rows if all(r[1].get(k) for k in TENORS)]  # a day with a blank yield is passed over
            if rows: break
        date, r = max(rows, key=lambda x: x[0]); return dict(date=date, day=D, yields={k: float(v) for k, v in r.items() if k != 'Date' and v}), None
    except Exception as e:
        c = json.load(open(SAVED)) if os.path.exists(SAVED) else None; c = c if c and c['date'] <= D else None  # a run for a past day never takes a later curve
        return (dict(c, day=D) if c else None), f'Treasury page not read ({str(e)[:200]}): ' + (f"curve of {c['date']} kept" if c else 'the booked curve is used')  # source: how much of an error is shown


def marked(d, sf, price, date, source, curve=None):
    """A copy of the set marked to `price` and the Treasury `curve` (at the booked price and curve date: no mark)."""
    d = copy.deepcopy(d); mi = d['model']['reconciled_inputs']; sp = mi['shares']['stock_price']; sp.pop('reprice', None)
    if price == sp['ref'] and (not curve or curve['date'] == sp['date']): return d
    c = dict(curve=curve) if curve else {}
    b = DL._mod(sp['build']); sp['reprice'] = dict(price=price, date=date, price_source=source, by='stock_price.py', of=me.stock_price_of(mi), on=me.stock_price_base(mi), **c, **b.at_price(sf, price, **c)); opts = []
    for a in (a for i in d.get('judgment_alternatives') or [] for k in ('alternatives', 'rejected_alternatives') for a in i.get(k) or []):
        k = re.search(re.escape(os.path.basename(sp['build'])) + r' --alt (\w+)', str(a.get('build')))
        if k: m2 = copy.deepcopy(mi); JC.apply_patches(m2, a['patch']); opts.append(dict(alt=k[1], on=me.stock_price_base(m2), **b.at_price(sf, price, k[1], **c)))
    if opts: sp['reprice']['options'] = opts
    return d


def one(sym, D, dry, curve=None):
    sf, why = set_file(sym, D)
    if not sf: return dict(skipped=why)
    raw = open(sf).read(); d = json.loads(raw); sp = spec(d)
    if not isinstance(sp, dict): return None
    U = os.path.basename(os.path.dirname(os.path.dirname(sf))); rep = dict(set=os.path.relpath(sf, HERE), booked_at=sp['ref'], stored=(sp.get('reprice') or {}).get('price'))
    try: price, src = close_on(sp['symbol'], D)
    except Exception as e: return dict(rep, error=f'no close: {str(e)[:200]}')  # the last mark stays; source: how much of an error is shown
    price = round(price, 2)  # source: closes are quoted in cents
    try: new = marked(d, sf, price, D, src, curve); was, now = target(d, U, sym), target(new, U, sym)
    except (me.ModelError, SystemExit) as e: return dict(rep, error=f'model: {str(e)[:300]}')
    rep.update(close=price, target_before=round(was, 2), target_after=round(now, 2), changed=new != d)
    if rep['changed'] and not dry:
        ind = len(raw.split('\n', 2)[1]) - len(raw.split('\n', 2)[1].lstrip()) if raw.count('\n') > 1 else 1
        open(sf, 'w').write(json.dumps(new, indent=ind or 1, ensure_ascii=raw.isascii()) + ('\n' if raw.endswith('\n') else ''))
        r = subprocess.run([sys.executable, os.path.join(HERE, 'model_engine.py'), 'run', U, sym], cwd=HERE, capture_output=True, text=True)
        rep['model_engine'] = 'ok' if r.returncode == 0 else f'failed: {(r.stdout + r.stderr)[-300:]}'  # source: how much of an error is shown
    return rep


def multiples(d, sym, r, everyone=False):
    """The set as the nightly re-mark itself (multiple_remark's remark_set, with its followers, offsets and tied amounts) sets it on the day of the set's last mark, with the stock's close of that day (everyone: every close, and the listed stakes it owns) times r; estimates and private stakes held."""
    import multiple_remark as M
    d = copy.deepcopy(d); mi = d['model']['reconciled_inputs']; S = json.load(open(M.SPEC)); legs = S['names'].get(sym)
    if not legs: raise SystemExit(f'{sym}: no exit multiple is marked nightly, so moves has nothing to run')
    if everyone and any(l['mode'] == 'market' for l in legs): raise SystemExit(f'{sym}: a multiple follows the market median, which moves does not move')
    rm = [x['remark'] for x in (mi.get('horizon_multiples') or []) + (mi.get('segments') or []) if x.get('remark')]; day = max((m['date'] for m in rm), default=None)
    if not day: raise SystemExit(f'{sym}: the set has no nightly mark yet')
    px = {t: v['price'] for m in rm if m['date'] == day for t, v in (m.get('now') or {}).items()}; real = M.close_day, M.close
    def close_day(t, D, exact=True):
        c, on = (px[t], D) if D == day and t in px else real[0](t, D, exact)
        return (c * r if D == day and (everyone or t == sym) else c), on
    M.close_day, M.close = close_day, lambda t, D, exact=True: close_day(t, D, exact)[0]
    try: rep = M.remark_set(sym, day, legs, mi, S['exit_k'], (S.get('coupled') or {}).get(sym))
    finally: M.close_day, M.close = real
    bad = {k: v['error'] for k, v in rep.items() if 'error' in v}
    if bad: raise SystemExit(f'{sym}: not re-marked: {bad}')
    st = json.load(open(os.path.join(HERE, 'data', 'listed_stakes.json'))).get(sym)
    if everyone and st:  # the listed stakes it owns, through their own nightly mark, each from the close of its last one
        got, _ = SM.mark(d, sym, st, day, lambda s, a: (a['mark']['close'] * r, 'moves')); bad = [x for x in got['stakes'] if 'error' in x]
        if bad: raise SystemExit(f'{sym}: a listed stake has no nightly mark yet: {bad}')
    return d


def moves(sym, D='9999-12-31'):
    """{move: [research target (12m), its change]}: the stock alone, every stock together, and the share count's part alone."""
    sf, why = set_file(sym, D); d = json.load(open(sf)); sp = spec(d); m = sp.get('reprice') or {}; p, c, U = m.get('price', sp['ref']), m.get('curve'), os.path.basename(os.path.dirname(os.path.dirname(sf)))
    if d['model']['reconciled_inputs']['shares'].get('buyback'): raise SystemExit('this set also re-prices a buyback at the close: moves does not work that out')
    seen = {}
    def at(r):  # the set at each price is worked out once and handed out as a copy (2026-12-25: three tables worked out all of it again)
        if r not in seen: seen[r] = marked(d, sf, round(p * r, 2), D, 'test', c)
        return fastcopy.dup(seen[r])
    grid = (.5, .7, .9, 1.0, 1.1, 1.3, 1.5)  # source: a display grid of price moves, no rule reads it
    row = lambda f: {f'{r - 1:+.0%}': [round(t, 2), f'{t / b - 1:+.1%}'] for b in [target(f(1.0), U, sym)] for r in grid for t in [target(f(r), U, sym)]}  # source: r is the price over today's, so r less 1 is the move
    return {'research target (12m) if the stock alone moves': row(lambda r: multiples(at(r), sym, r)), 'if every stock moves together': row(lambda r: multiples(at(r), sym, r, True)), 'held': 'earnings estimates, private stakes, interest rates, and in the first line every other stock',
            'share count, tax and borrowing only (exit multiples held: not the target)': row(at)}


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == 'moves': print(json.dumps(moves(a[1]))); sys.exit()
    import cli_words
    cli_words.check(a, 'python3 stock_price.py D [SYM ...] [--dry-run]', flags=('--dry-run',), symbol=lambda s: s.isupper() and os.path.isdir(os.path.join(HERE, 'driver_models', s)))
    D, dry = a[0], '--dry-run' in a; syms = [x for x in a[1:] if x.isupper()] or sorted(s for s in os.listdir(os.path.join(HERE, 'driver_models')) if s.isupper())
    curve, note = treasury(D); out = dict(date=D, treasury=curve, treasury_note=note, names={s: r for s in syms if (r := one(s, D, dry, curve)) is not None})
    if not dry and curve and not note and not (os.path.exists(SAVED) and json.load(open(SAVED))['date'] > curve['date']): json.dump(dict(date=curve['date'], yields=curve['yields']), open(SAVED, 'w'))
    if not dry: os.makedirs(os.path.join(HERE, 'runs', D), exist_ok=True); json.dump(out, open(os.path.join(HERE, 'runs', D, 'stock_price.json'), 'w'), indent=1)
    print(json.dumps(out, indent=1)); sys.exit(1 if any('error' in r or r.get('model_engine', 'ok') != 'ok' for r in out['names'].values()) else 0)
