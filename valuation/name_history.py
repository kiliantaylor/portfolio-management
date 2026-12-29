"""What happened on a name since a date, from our own records, in one table: run this before stating our target, the Street,
a trade or the sizing call on SYM for any past day, and before claiming any of it is absent (RULES 43, absence_search.py).

  python3 valuation/name_history.py SYM [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--forms 8-K,SC 13D] [--no-filings] [--all-days]
        [--filings-wait SECONDS (default 15)]

Speed (2026-12-21, Kilian "you need to be able to give me this info immediately"): reads only our own nightly files (loose,
zip, git HEAD by exact path through runs_store._git_has; the old recursive git listing took 30-110 s on the shared folder).
EDGAR runs in a thread from the start and is waited on at most --filings-wait seconds, after the local answer has printed.
"Why the 12-month target changed": per pair of nightlies, the options leg, the research target (12m) (with its cause: new
round, exit-multiple re-mark from that day's multiple_remark.json, or engine file change), weights and tilts, each with
its contribution along the path from one night to the next, adding to the change (path_split, checked against the stored target).

--since defaults to 7 days before SYM's newest trade (or 30 days back when it has none). The table's target is that night's close; a trade was made against the prior nightly's target, which
the Book section prints next to each trade as 'target in force'. Rows print only on days where a
trade, the target, a leg, the Street or the sizing call changed, unless --all-days.

Columns (each night's valuation/runs/D/nightly_log.txt, read loose, from runs_archive zips or git through runs_store):
  spot       the close the nightly used                      target   12-month target (blended legs): the traded target
  mkt / llm  market leg (options q50) / research-agent leg    model    research leg = research target (12m) on the page
  agents     median of the supervised agent targets           street   analyst-weighted median and firm count
  sizing     the optimizer line: buy N sh / BLOCKED and the binding reason
data/assumption_grades.json research_target is one input to the research leg, never "our target".
Below the table: every book trade (book_sync.trades(), RULES 32), score.json flags when they changed, the pre-print EPS log,
and the SEC filings answer (edgar_filings.check, RULES 42; default 8-K).
A reported deal, bid or price still needs a WebSearch for the figure and one in the bidder's home-market language, logged
with absence_search.py press (RULES 43): this script only covers our own records and EDGAR.
Tests: python3 valuation/test_name_history.py"""
import concurrent.futures as cf, datetime as dt, functools, glob, json, math, os, re, statistics, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import runs_store

NUM = r'(-?[\d.]+)'


def at_once(f, xs):
    """[f(x) of each x], side by side: the shared folder answers one question at a time in 0.07 s."""
    with cf.ThreadPoolExecutor(16) as ex: return list(ex.map(f, xs))  # source: 16 readers, as in fscache.py


def run_days():
    def logged(d): return d if os.path.exists(os.path.join(runs_store.RUNS, d, 'nightly_log.txt')) else ''
    def packed(p):
        try: return {n.split('/')[0] for n in zipfile.ZipFile(p).namelist() if n.endswith('/nightly_log.txt') and n.count('/') == 1}
        except (OSError, zipfile.BadZipFile): return set()
    days = {d for d in at_once(logged, [d for d in os.listdir(runs_store.RUNS) if d[:1] != '.'] if os.path.isdir(runs_store.RUNS) else []) if d}
    days = days.union(*at_once(packed, glob.glob(os.path.join(runs_store.ARCH, '20??-??.zip'))))
    days |= {r.split('/')[0] for r, ok in runs_store._git_has([f'{d}/nightly_log.txt' for d in runs_store._git_days()]).items() if ok}
    return sorted(d for d in days if re.fullmatch(r'\d{4}-\d\d-\d\d', d))


def parse_log(text, sym):
    """The last occurrence of each of SYM's lines in one nightly log (the log repeats sections on reruns)."""
    s = re.escape(sym)
    out = {}
    for line in text.splitlines():
        m = re.match(rf'{s}\s+spot\s+{NUM}\s+target\s+{NUM}\s+\(([-+][\d.]+)%\)(.*)$', line)
        if m:
            rest = m.group(4)
            d = dict(spot=float(m.group(1)), target=float(m.group(2)), upside=float(m.group(3)))
            for k, rx in (('mkt', rf'mkt tgt\s+{NUM}'), ('llm', rf'llm tgt\s+{NUM}'), ('model', rf'research leg:[^\d-]*{NUM}'),
                          ('tp', rf'\bTP\s+{NUM}'), ('sl', rf'\bSL\s+{NUM}')):
                x = re.search(rx, rest)
                if x: d[k] = float(x.group(1))
            a = re.search(r'agents \[([^\]]*)\]', rest)
            if a:
                v = [float(t) for t in re.findall(r'-?[\d.]+', a.group(1))]
                if v: d['agents'] = round(statistics.median(v), 2)
            x = re.search(r'sup=(\w+)', rest)
            if x: d['sup'] = x.group(1)
            out.update(d); continue
        m = re.match(rf'{s}\s+n=\s*(\d+)\s+eff=\s*{NUM}\s+flat=\s*{NUM}\s+weighted=\s*{NUM}', line)
        if m: out.update(street=float(m.group(4)), street_n=int(m.group(1))); continue
        m = re.match(rf'{s}\s+buy\s+(-?\d+) sh .*binding=(\S+)', line)
        if m: out.update(buy=int(m.group(1)), binding=m.group(2)); continue
        m = re.match(rf'{s}\s+score\s+([-+][\d.]+) at (\d+) sh(.*)$', line)
        if m:
            st = re.search(r'\b([A-Z]{3,})\s*$', m.group(3))
            out.update(score=float(m.group(1)), score_sh=int(m.group(2)), status=st.group(1) if st else ''); continue
        m = re.match(rf'{s}\s+(\w{{3}} \d{{4}}) ours {NUM} street {NUM} gap ([-+][\d.]+)%', line)
        if m: out.update(eps_q=m.group(1), eps=float(m.group(2)), eps_street=float(m.group(3)))
    return out


def sizing(d):
    if 'buy' not in d and 'score' not in d: return ''
    s = [f"buy {d['buy']} sh"] if 'buy' in d else []
    if d.get('status'): s.append(f"{d['status']} at {d.get('score_sh')} sh")
    if d.get('binding'): s.append(d['binding'])
    return ' '.join(s)


def score_flags(day, sym):
    s = runs_store.load_json(day, '', 'score.json') or {}
    n = (s.get('names') or {}).get(sym) or {}
    return n.get('flags') or []


def book(sym, trades=None):
    if trades is None:
        import book_sync
        trades = book_sync.trades()
    return sorted((t for t in trades if t.get('symbol') == sym), key=lambda t: t.get('date', ''))


def preprint(sym, path=None):
    try: d = json.load(open(path or os.path.join(HERE, 'data', 'preprint_log.json')))
    except (OSError, ValueError): return []
    out = []
    for k, r in (d.get('rows') or {}).items():
        if k.split(' ')[0] == sym: out.append(('scored', k, r))
    for k, r in (d.get('forward') or {}).items():
        if k.split(' ')[0] == sym: out.append(('forward', k, r))
    return out


def f(x, nd=2): return '' if x is None else f'{x:.{nd}f}'


def history(sym, since, until, read=runs_store.read_bytes, logs=None):
    rows = []
    window = [d for d in (logs if logs is not None else run_days()) if since <= d <= until]
    for day, b in zip(window, at_once(lambda d: read(d, '', 'nightly_log.txt'), window)):
        if b is None: continue
        d = parse_log(b.decode('utf-8', 'replace'), sym)
        if d: rows.append(dict(day=day, **d))
    return rows


KEYS = ('target', 'mkt', 'llm', 'model', 'agents', 'street', 'street_n', 'buy', 'status', 'binding')


def table(rows, trades, all_days=False):
    by_day = {}
    for t in trades: by_day.setdefault(t['date'], []).append(f"{t['side']} {t['shares']}@{t['price']}")
    hdr = f"{'date':10} {'trade':16} {'spot':>8} {'target':>8} {'upside':>7} {'mkt':>8} {'llm':>8} {'model':>8} {'agents':>8} {'street':>10}  sizing"
    L, prev = [hdr], None
    shown = sorted({r['day'] for r in rows} | set(by_day))
    rd = {r['day']: r for r in rows}
    for day in shown:
        r = rd.get(day, {})
        key = tuple(r.get(k) for k in KEYS)
        if not all_days and day not in by_day and r and key == prev and day != shown[-1]: continue
        if r: prev = key
        st = f"{f(r.get('street'))} ({r['street_n']})" if r.get('street') is not None else ''
        up = f"{r['upside']:+.1f}%" if 'upside' in r else ''
        L.append(f"{day:10} {'; '.join(by_day.get(day, [])):16} {f(r.get('spot')):>8} {f(r.get('target')):>8} {up:>7} "
                 f"{f(r.get('mkt')):>8} {f(r.get('llm')):>8} {f(r.get('model')):>8} {f(r.get('agents')):>8} {st:>10}  {sizing(r)}")
    return '\n'.join(L)


TILTS = ('revision', 'short_interest', 'momentum', 'cw')


def _res(r):
    """(research target (12m), source file, engine md5) of a nightly result.json's research leg."""
    rl = r.get('research_leg') or {}
    v = rl.get('model_target', r.get('fair_value_median', (r.get('llm_only') or {}).get('target')))
    return v, rl.get('file') or r.get('research_as_of'), rl.get('engine_md5')


def _remarks(sym, d0, d1, days, read):
    """Exit-multiple re-marks of SYM's research leg on nightlies after d0 up to d1 (the day's multiple_remark.json)."""
    out = []
    for d in days:
        if not (d0 < d <= d1): continue
        b = read(d, '', 'multiple_remark.json')
        try: n = ((json.loads(b) if b else {}).get('names') or {}).get(sym)
        except ValueError: n = None
        if not n or n.get('target_now') is None or n.get('target_at_close') is None: continue
        legs = '; '.join(f"{k.split('#')[0]} {l.get('booked'):.4g} as booked -> {l['value']:.4g} at the close (own multiple x{l.get('own_ratio')}, "
                         f"peer median x{l.get('peer_ratio')} since struck)" for k, l in (n.get('legs') or {}).items() if l.get('value') is not None)
        out.append(f"{d} exit-multiple re-mark {n['target_now']:.2f} -> {n['target_at_close']:.2f}" + (f" ({legs})" if legs else ''))
    return out


STEPS = (('options leg', ('market',)), ('Research target (12m)', ('research',)),
         ('weights/analysts', ('w_market', 'w_llm', 'w_analyst', 'analysts')), ('tilts', ('tilt_log',)))


PATH_STEPS = 20  # source: checked 12-21 against 200 steps on APP/NVDA nightly pairs, same split at cents (test_name_history)


def _lerp(a, b, t): return a + (b - a) * t


def _glerp(a, b, t): return math.exp(_lerp(math.log(a), math.log(b), t))


def _leg_at(a, b, t):
    """One leg's exact spec a fraction t of the way from night a to night b: a lognormal options leg moves its mean
    geometrically and its vol linearly; an engine-set research leg moves its median geometrically and its side vols and
    shift linearly (same shape); any other pair blends the two survival curves (kind 'mix')."""
    if t == 0 or a == b: return a
    if t == 1: return b
    if a.get('kind') == b.get('kind') == 'lognormal':
        return dict(kind='lognormal', mean=_glerp(a['mean'], b['mean'], t), vol=_lerp(a['vol'], b['vol'], t), T=_lerp(a['T'], b['T'], t))
    sa, sb = a.get('set') or {}, b.get('set') or {}
    if (a.get('kind') == b.get('kind') == 'engine_set' and not sa.get('deal') and not sb.get('deal') and sa.get('shape') == sb.get('shape')
            and sa.get('median') and sb.get('median') and set((sa.get('side_vol') or {})) == set((sb.get('side_vol') or {})) == {'down', 'up'}):
        st = dict(sb, median=_glerp(sa['median'], sb['median'], t),
                  side_vol={k: _lerp(sa['side_vol'][k], sb['side_vol'][k], t) for k in ('down', 'up')})
        return dict(kind='engine_set', set=st, log_shift=_lerp(a.get('log_shift') or 0.0, b.get('log_shift') or 0.0, t))
    return dict(kind='mix', a=a, b=b, t=t)


def _leg_sf(spec):
    import combine
    if spec['kind'] == 'mix':
        fa, fb, t = _leg_sf(spec['a']), _leg_sf(spec['b']), spec['t']
        return lambda K: (1 - t) * fa(K) + t * fb(K)
    return combine.leg_sf(spec)


def _pool_at(x0, x1, ts, leg):
    """The blended 12-month median's inputs with each part of STEPS at its own fraction ts[i] of the way to the later night;
    pooled exactly as combine.pool_sf does (linear pool of the legs, analysts leg = options leg moved, prices scaled by e^tilt). leg(name, t): the
    survival curve of one leg a fraction t of the way."""
    tm, tr, tw, tt = ts
    fm, fl = leg('market', tm), leg('research', tr)
    wm, wl = _lerp(x0['w_market'], x1['w_market'], tw), _lerp(x0['w_llm'], x1['w_llm'], tw)
    wa = _lerp(x0.get('w_analyst') or 0.0, x1.get('w_analyst') or 0.0, tw)
    a0, a1 = (x0.get('analysts') or {}).get('log_shift'), (x1.get('analysts') or {}).get('log_shift')
    a0 = a1 if a0 is None else a0; a1 = a0 if a1 is None else a1
    ea = math.exp(-_lerp(a0, a1, tw)) if wa and a0 is not None else 1.0
    et = math.exp(-_lerp(x0.get('tilt_log') or 0.0, x1.get('tilt_log') or 0.0, tt))
    def sf(K):
        k = K * et; v = wm * fm(k) + wl * fl(k)
        return (1 - wa) * v + wa * fm(k * ea) if wa else v
    return sf


def path_split(x0, x1, S0, S1, n=PATH_STEPS):
    """Each part's contribution to the change in the blended 12-month median (Kilian 2026-12-21 "this is not how you do it",
    after a fixed-order split, isolated effects with a leftover, and a shared-out leftover). All parts move together from
    the earlier night to the later one in n small steps; in each step every part is credited with what its own step does
    to the median at that point (both orders averaged, so nothing is left over; source: the path, or Aumann-Shapley,
    attribution for smoothly moving inputs). The contributions add to the change exactly, need no order and leave no
    joint part. Returns ({part: contribution}, median at the earlier night, median at the later night)."""
    import combine
    from itertools import permutations
    S = max(S0, S1)
    moved = [i for i, (_, keys) in enumerate(STEPS) if any(x0.get(k) != x1.get(k) for k in keys)]
    leg = functools.cache(lambda nm, t: _leg_sf(_leg_at(x0[nm], x1[nm], t)))   # each point is asked for by several orders and by the next step: worked out once
    q = functools.cache(lambda ts: combine.quantile(_pool_at(x0, x1, ts, leg), .5, S * 0.01, S * 20))  # source: combine.py combine() search bounds
    w = {nm: 0.0 for nm, _ in STEPS}
    m0 = q((0.0,) * len(STEPS)); m1 = q((1.0,) * len(STEPS))
    if not moved: return w, m0, m1
    orders = list(permutations(moved))
    for k in range(n):
        lo, hi = k / n, (k + 1) / n
        def at(done): return q(tuple(hi if i in done else (lo if i in moved else 0.0) for i in range(len(STEPS))))
        for o in orders:
            done = set()
            for i in o:
                before = at(done); done.add(i); w[STEPS[i][0]] += (at(done) - before) / len(orders)
    return w, m0, m1


def explain(sym, since, until, days, read=runs_store.read_bytes):
    """Change by change, why the 12-month target moved between consecutive nightlies, from each night's SYM result.json.
    The target is the median of the 50/50 pool of the options leg and the research leg, moved by the tilts, so it is not a
    sum of legs: path_split() moves every part together in small steps and credits each part with what its own step does
    to the median, so the parts add up to the whole change exactly with no order and no leftover.
    'check' compares the recomputed medians with the stored targets."""
    res = []
    window = [d for d in days if since <= d <= until]
    for d, b in zip(window, at_once(lambda d: read(d, sym, 'result.json'), window)):
        try: r = json.loads(b) if b else None
        except ValueError: r = None
        if r and r.get('target') is not None and r.get('spot'): res.append((d, r))
    L = []
    for (d0, a), (d1, b) in zip(res, res[1:]):
        t0, t1, S0, S1 = a['target'], b['target'], a['spot'], b['spot']
        if round(t1, 2) == round(t0, 2): continue  # printed in cents
        L.append(f"{d0} -> {d1}: 12-month target {t0:.2f} -> {t1:.2f} ({t1 - t0:+.2f}, {100 * (t1 / t0 - 1):+.1f}%); "
                 f"close {S0:.2f} -> {S1:.2f} ({100 * (S1 / S0 - 1):+.1f}%)")
        r0, f0, m0 = _res(a); r1, f1, m1 = _res(b)
        if f0 != f1: why = f'new research round ({f0} -> {f1})'
        elif r0 != r1 or (m0 and m1 and m0 != m1):
            rm = _remarks(sym, d0, d1, days, read)
            why = 'same round, ' + (' | '.join(rm) if rm else 'no exit-multiple re-mark logged; ' + (
                f'the engine file changed (a fix or Sheet rebuild): project git log -- valuation/{f1}' if m0 != m1 else 'engine file unchanged'))
        else: why = 'unchanged'
        x0, x1, w = a.get('exact'), b.get('exact'), None
        if x0 and x1:
            try:
                w, m0, m1 = path_split(x0, x1, S0, S1)
                base_chk = m0 - t0; chk = m1 - t1
            except Exception as e:
                w = None; L.append(f"   (split not computed: {type(e).__name__}: {e})")

        def leg(nm, u, v, extra):
            dv = f" ({v - u:+.2f})" if u is not None and v is not None else ''
            part = (w or {}).get(nm)
            L.append(f"   {nm}: {f(u)} -> {f(v)}{dv}" + (f", moves the 12-month target {part:+.2f}" if part is not None else '') + f"; {extra}")
        iv0, iv1 = ((x0 or {}).get('market') or {}).get('vol', a.get('atm_iv_1y')), ((x1 or {}).get('market') or {}).get('vol', b.get('atm_iv_1y'))
        leg('options leg', (a.get('market_only') or {}).get('target'), (b.get('market_only') or {}).get('target'),
            f"its median follows the close; 1-year ATM IV {f(iv0, 4)} -> {f(iv1, 4)}")
        sv0 = ((((x0 or {}).get('research') or {}).get('set') or {}).get('side_vol') or {})
        sv1 = ((((x1 or {}).get('research') or {}).get('set') or {}).get('side_vol') or {})
        if sv0 and sv1 and sv0 != sv1:  # the leg's spread also moves the blended median, not just its median
            why += f"; research spread down {f(sv0.get('down'), 4)} -> {f(sv1.get('down'), 4)}, up {f(sv0.get('up'), 4)} -> {f(sv1.get('up'), 4)}"
        leg('Research target (12m)', r0, r1, why)
        if w:
            if round(w['weights/analysts'], 2) != 0:  # printed in cents
                L.append(f"   weights: options {x0.get('w_market')} -> {x1.get('w_market')}, research {x0.get('w_llm')} -> {x1.get('w_llm')}, "
                         f"analysts {x0.get('w_analyst')} -> {x1.get('w_analyst')}, move it {w['weights/analysts']:+.2f}")
            if round(w['tilts'], 2) != 0:  # printed in cents
                tl = ', '.join(f"{k} {(a.get(k) or {}).get('log_shift')} -> {(b.get(k) or {}).get('log_shift')}" for k in TILTS
                               if (a.get(k) or {}).get('log_shift') != (b.get(k) or {}).get('log_shift'))
                L.append(f"   tilts: log shift {x0.get('tilt_log')} -> {x1.get('tilt_log')} ({tl}), move it {w['tilts']:+.2f}")
            L.append(f"   check: parts add to {sum(w.values()):+.2f}; recomputed medians off the stored targets by {base_chk:+.3f} ({d0}) and {chk:+.3f} ({d1})")
        elif not (x0 and x1):
            L.append('   (a file here predates the exact spec of 2026-12-07: legs shown, no split)')
    return res, L


def in_force(rows, day):
    """The target a trade on `day` was made against: the newest nightly strictly before that day (nightlies run after the close)."""
    prior = [r for r in rows if r['day'] < day and 'target' in r]
    return prior[-1] if prior else None


def main(a):
    if not a or a[0].startswith('-'): sys.exit(__doc__)
    sym = a[0].upper()
    def opt(k, d=None): return a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else d
    trades = book(sym)
    today = dt.date.today().isoformat()
    if opt('--since'): since = opt('--since')
    elif trades: since = (dt.date.fromisoformat(trades[-1]['date']) - dt.timedelta(days=7)).isoformat()
    else: since = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    until = opt('--until', today)
    first = min([since] + [t['date'] for t in trades])
    filings = {}
    if '--no-filings' not in a:
        import threading
        def _edgar():
            import edgar_filings
            for form in (opt('--forms') or '8-K').split(','):
                try:
                    # The four sec.gov routes answer in ~3 s; wayback (archive.org) took 47 s on 12-21 and only matters when
                    # sec.gov itself is down, so it runs only if no sec.gov route answered.
                    sec = [r for r in edgar_filings.ROUTES if r != 'wayback']
                    c = edgar_filings.check(sym, form.strip(), since, until, routes=sec)
                    if not any(r.get('ok') for r in (c.get('routes') or [])):
                        c = edgar_filings.check(sym, form.strip(), since, until)
                    filings[form] = '\n' + edgar_filings.report(c)
                except SystemExit as e: filings[form] = f'\nedgar_filings {form}: {e}'
                except Exception as e: filings[form] = f'\nedgar_filings {form} FAILED: {type(e).__name__}: {e}'
        th = threading.Thread(target=_edgar, daemon=True); th.start()
    days = run_days()
    allrows = history(sym, (dt.date.fromisoformat(first) - dt.timedelta(days=10)).isoformat(), until, logs=days)
    rows = [r for r in allrows if r['day'] >= since]
    win = [t for t in trades if since <= t['date'] <= until]
    print(f'{sym} {since} to {until} (nightly logs: {len(rows)} days with {sym} lines; prices = close the nightly used)')
    print(table(rows, win, '--all-days' in a))
    if not rows or rows[-1]['day'] < until:
        print(f"(last nightly with {sym} lines: {rows[-1]['day'] if rows else 'none in window'}; newest nightly on record: {days[-1] if days else 'none'}. "
              "The page's 12-month target is re-marked live in session between nightlies; these are nightly closes.)")
    before = [d for d in days if d < since]
    _, why = explain(sym, before[-1] if before else since, until, days)
    print('\nWhy the 12-month target changed, nightly to nightly (each night\'s result.json; all parts move together in small steps and '
          'each is credited with what its own move does to the blended median; the parts add to the change):')
    print('\n'.join(why) if why else '  no change in the window')
    sys.stdout.flush()
    pos = 0
    print('\nBook (book_sync.trades(), all dates):')
    for t in trades:
        pos += t['shares'] * (1 if t['side'] == 'buy' else -1)
        r = in_force(allrows, t['date'])
        tf = f"target in force {r['target']:.2f} (nightly {r['day']}, spot {r['spot']:.2f})" if r else 'no earlier nightly'
        print(f"  {t['date']} {t['side']:4} {t['shares']:>5} @ {t['price']:<9} -> {pos:>4} sh  {tf}")
    if not trades: print('  no trades on record')
    last = None
    out = []
    for r in rows:
        fl = score_flags(r['day'], sym)
        if fl != last: out.append(f"  {r['day']}: " + ('; '.join(x[:160] for x in fl) or '(no flags)'))
        last = fl
    if out: print('\nscore.json flags (when they changed):'); print('\n'.join(out))
    eps = [r for r in rows if 'eps' in r]
    if eps:
        e = eps[-1]
        print(f"\nModel EPS {e['eps_q']}: ours {e['eps']} vs Street {e['eps_street']} (nightly {e['day']})")
    pp = preprint(sym)
    if pp:
        print('\nPre-print EPS log (data/preprint_log.json):')
        for kind, k, r in pp:
            h = r.get('history') or []
            last_h = h[-1] if h else r
            ours = last_h.get('eps', r.get('ours_eps')); st = last_h.get('street', r.get('street_eps'))
            act = next((r[x] for x in ('actual', 'actual_eps', 'reported_eps') if r.get(x) is not None), '')
            print(f"  {kind} {k} ({r.get('fiscal_quarter', '')}): ours {ours} street {st} actual {act}")
    if '--no-filings' not in a:
        wait = float(opt('--filings-wait', 15))
        th.join(wait)
        for form in (opt('--forms') or '8-K').split(','):
            print(filings.get(form) or f'\nedgar_filings {form}: NOT ANSWERED within {wait:.0f} s (SEC routes slow); run '
                  f'python3 valuation/edgar_filings.py check {sym} --form {form.strip()} --since {since} before stating filed or not (RULES 42)')
    print('\nDeal/bid/price reports: WebSearch the figure, in English and the bidder\'s home-market language, and log each with '
          f'absence_search.py press {sym} (RULES 43). Absence of anything of ours: absence_search.py search {sym}.')


if __name__ == '__main__':
    main(sys.argv[1:])
    sys.stdout.flush(); os._exit(0)  # a slow EDGAR thread never holds the exit
