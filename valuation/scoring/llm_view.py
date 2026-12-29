"""The LLM's own forecasts, frozen at each research round and scored apart from price (Kilian 2026-12-07: "this effectively
allows for no evaluation of llm forecasting abilities, figure something out"; thread "Give the target a view independent of
price", audit/target_price_follow_1207/report.md). Research only: nothing here changes valuation or sizing.

Why: since 12-01 the model target is re-marked every close at k 0.9 (multiple_remark.py), and the published target is half the
options leg, so the daily records the other scorers read (target_ic.py model series, std_model_log.csv, scorecard CRPS) follow
price and cannot tell whether the LLM saw anything. This log keeps one write-once row per (name, research round):

  research_close  the name's close on the round's date (multiple_remark.close)
  model_target    the round's model target with every re-marked leg put back at its booked value (remark.booked_value), valued
                  in memory (buyback_reprice.target); before 12-01 this equals the round's own target
  up_model        model_target / research_close - 1: the LLM's 12m price view, fixed on the research day
  eps_gap_fy1/2   (our FY EPS - consensus at the call) / |consensus| from scoring/consensus_calls.json calls of that model_date:
                  the LLM's earnings view vs the Street, free of price and of the exit-multiple rule
Rows are never rewritten (append only). Backfill (--backfill): rounds before the log existed, from the first std_model_log.csv
row of each round (written before the re-mark existed for rounds before 12-01), spot = research-day close.

Score (--score D): for each horizon h in 1, 3, 6, 12 months, the industry-relative log return of every row from its research
close to research date + h (target_ic.py peers and prices); Spearman IC of each signal over all rows whose horizon has passed,
pooled across rounds, and the hit rate of sign(signal) vs sign(relative return). Rows of one name overlap; n is rows, not
independent draws, so the output gives names too. The fundamentals side (our EPS vs actuals, against consensus) is
consensus_calls.py; this file adds the price side of the same frozen view.

Street gap (Kilian 2026-12-08 "do all of these", item 1 of the analyst-target study audit/pt_phack_1208/report.md): the signal
that held up across 45 brokers is a target's departure from the other brokers' consensus, not its raw upside
(wrds/code/analyze_pt_broker_ic.py IC_dev). gap_street = log(model_target / Street median), the Street median built as that
study built it: each firm's latest target announced in the 365 days before the research day (analyst_weights/history/
ratings_SYM.csv, Yahoo Finance rating history, split-adjusted to the research day), median, at least 3 firms. Computed at
score time from dated rows only (nothing after the day before research is used), so a later history refresh adds no look-ahead.
Benchmark: the IC_dev column of wrds/results/pt_phack/broker_ic.csv (Spearman of a broker's dev with the 12m return minus the
CRSP VW index, 2005-24). Ours is scored against the industry-relative return at 1/3/6/12m; only 12m matches the broker
horizon, and the broker outcome is market- not industry-relative.

Usage (from the valuation folder):
  python3 scoring/llm_view.py log D        add rows for rounds not yet logged (nightly)
  python3 scoring/llm_view.py --backfill   rows for older rounds from std_model_log.csv
  python3 scoring/llm_view.py --score D    -> scoring/llm_view_score.json"""
import copy, csv, datetime as dt, json, math, os, sys
H = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
V = os.path.dirname(H); sys.path.insert(0, V); sys.path.insert(0, H); import step_ok
LOG = os.path.join(H, 'llm_view_log.json'); OUT = os.path.join(H, 'llm_view_score.json')
DRIVER_FROM = '2026-10-26'  # driver models the default from this round (combine.py MODEL_SOURCES note); older rows are kept, not scored
HORIZONS = {'1m': 30, '3m': 91, '6m': 182, '12m': 365}


def eps_gaps(sym, U):
    C = (step_ok.read(os.path.join(H, 'consensus_calls.json'), {}) or {}).get('calls') or {}
    out = {}
    for k, c in C.items():
        if c.get('symbol') != sym or c.get('model_date') != U or c.get('slot') not in ('FY1', 'FY2'): continue
        o, s = c.get('ours_eps'), c.get('cons_at_call')
        if isinstance(o, (int, float)) and isinstance(s, (int, float)) and s:
            out['eps_gap_' + c['slot'].lower()] = round((o - s) / abs(s), 5)
            if c.get('basis_check'): out['eps_basis_flag'] = str(c['basis_check'])[:200]
    return out


def booked_target(sym, sf, U):
    """The round's model target with re-marked legs at their booked values (no re-mark), valued in memory."""
    from buyback_reprice import target
    d = json.load(open(sf)); d2 = copy.deepcopy(d); mi = d2['model']['reconciled_inputs']; n = 0
    for h in mi.get('horizon_multiples') or []:
        rm = h.get('remark') or {}
        if 'booked_value' in rm: h['value'] = rm['booked_value']; n += 1
    for s in mi.get('segments') or []:
        rm = s.get('remark') or {}
        if 'booked_value' in rm: s['multiple'] = rm['booked_value']; n += 1
    return target(d2, U, sym), n


STREET_DAYS, STREET_MIN = 365, 3  # analyze_pt_phack.py panel: latest target per firm in the prior 365 days; nb >= 3 (analyze_pt_broker_ic.py)
_RH = {}


def street_at(sym, U):
    """Street consensus as of the day before research day U, from Yahoo per-firm rating history (point in time)."""
    import pandas as pd
    if sym not in _RH:
        A = os.path.join(V, 'analyst_weights', 'history'); r = p = None
        try:
            r = pd.read_csv(os.path.join(A, f'ratings_{sym}.csv')); r['d'] = r.GradeDate.astype(str).str[:10]
            r = r[pd.to_numeric(r.currentPriceTarget, errors='coerce') > 0]
        except FileNotFoundError: r = None  # caught: no rating history for this name, so no Street comparison
        except Exception as e: r = None; step_ok.note(f'{sym}: rating history', e)
        if r is not None:
            try: p = pd.read_csv(os.path.join(A, f'px_{sym}.csv')); p = p[p['Stock Splits'] > 0]
            except Exception as e: r = p = None; step_ok.note(f'{sym}: split history, no Street comparison', e)
        _RH[sym] = (r, p)
    r, p = _RH[sym]
    if r is None: return None
    lo = (dt.date.fromisoformat(U) - dt.timedelta(days=STREET_DAYS)).isoformat()
    w = r[(r.d < U) & (r.d >= lo)].sort_values('d').groupby('Firm').tail(1)
    if len(w) < STREET_MIN: return dict(street_n=len(w), note=f'fewer than {STREET_MIN} firms')
    sp = p if p is not None else None
    def adj(d):  # split factor for splits after the target date up to the research day
        f = 1.0
        if sp is not None:
            for _, x in sp[(sp.Date > d) & (sp.Date <= U)].iterrows(): f *= float(x['Stock Splits'])
        return f
    t = sorted(float(x.currentPriceTarget) / adj(x.d) for _, x in w.iterrows())
    m = len(t) // 2; med = t[m] if len(t) % 2 else (t[m - 1] + t[m]) / 2
    return dict(street_median=round(med, 4), street_n=len(t), street_oldest=w.d.min(), street_newest=w.d.max())


def broker_bench():
    """The 45-broker IC_dev distribution (analyze_pt_broker_ic.py) to set our gap IC against."""
    try:
        rows = list(csv.DictReader(open(os.path.join(os.path.dirname(V), 'wrds', 'results', 'pt_phack', 'broker_ic.csv'))))
        x = sorted(float(r['IC_dev']) for r in rows if r.get('IC_dev') not in (None, '', 'nan'))
    except Exception as e: return dict(error=str(e)[:150])  # caught: an 'error' part of the score: finish names it
    if not x: return dict(error='no IC_dev values')
    q = lambda a: x[min(len(x) - 1, int(a * (len(x) - 1) + 0.5))]
    top = sorted(((float(r['IC_dev']), r['firm']) for r in rows if r.get('IC_dev') not in (None, '', 'nan')), reverse=True)[:5]
    return dict(source='wrds/results/pt_phack/broker_ic.csv IC_dev (Spearman of dev with 12m return minus CRSP VW, 2005-24)',
                brokers=len(x), positive=sum(v > 0 for v in x), mean=round(sum(x) / len(x), 4), median=round(q(0.5), 4),
                p10=round(q(0.1), 4), p90=round(q(0.9), 4), max=round(x[-1], 4), min=round(x[0], 4),
                top=[dict(firm=f, ic_dev=round(v, 4)) for v, f in top])


def ic_rank(ic):
    """Where an IC would sit among the brokers: how many of them it beats."""
    try:
        rows = list(csv.DictReader(open(os.path.join(os.path.dirname(V), 'wrds', 'results', 'pt_phack', 'broker_ic.csv'))))
        x = [float(r['IC_dev']) for r in rows if r.get('IC_dev') not in (None, '', 'nan')]
        return f'above {sum(v < ic for v in x)} of {len(x)} brokers'
    except Exception as e_: step_ok.note('broker IC file', e_); return None


def log(D):
    import multiple_remark as MR
    from stake_marks import set_file
    sys.path.insert(0, os.path.join(os.path.dirname(V), 'routines'))
    import preprint_log as PL
    L = step_ok.read(LOG, {}); added = []; bad = []
    for sym in sorted(PL.driver_model_names()):
        try: sf, why = set_file(sym, D)
        except Exception as e: sf = None; bad.append(f'{sym}: live set not read ({type(e).__name__}: {str(e)[:100]})')  # caught: listed in bad, named at the end
        if not sf: continue
        U = sf.split('/')[-3]; key = f'{sym}|{U}'
        if key in L: continue
        try:
            mt, n = booked_target(sym, sf, U); px = MR.close(sym, U, True)
        except Exception as e:  # caught: listed in bad, named at the end
            bad.append(f'{sym} {U}: {type(e).__name__}: {str(e)[:150]}'); continue
        if not px: bad.append(f'{sym} {U}: no research-day close'); continue
        L[key] = dict(symbol=sym, research=U, research_close=round(px, 4), model_target=round(mt, 4), up_model=round(mt / px - 1, 5),
                      legs_unmarked=n, source='set at log time, re-marked legs at booked value (coupled items as set)', logged=D, **eps_gaps(sym, U))
        added.append(key)
    json.dump(L, open(LOG, 'w'), indent=1, sort_keys=True); return added, bad


def backfill():
    import multiple_remark as MR
    L = step_ok.read(LOG, {}); first = {}
    for r in csv.DictReader(open(os.path.join(H, 'std_model_log.csv'))):
        k = (r['symbol'], r['std_research_as_of'])
        if r['std_target'] and (k not in first or r['run_date'] < first[k]['run_date']): first[k] = r
    added = []
    for (sym, U), r in sorted(first.items()):
        key = f'{sym}|{U}'
        if key in L: continue
        try: px = MR.close(sym, U, True)
        except Exception as e_: step_ok.note(f'{sym} {U}: research-day close', e_); px = None
        if not px: continue
        mt = float(r['std_target'])
        L[key] = dict(symbol=sym, research=U, research_close=round(px, 4), model_target=round(mt, 4), up_model=round(mt / px - 1, 5),
                      source=f"std_model_log.csv first row ({r['run_date']}){' after the 12-01 re-mark start' if r['run_date'] >= '2026-12-01' else ''}",
                      logged=dt.date.today().isoformat(), backfilled=True, **eps_gaps(sym, U))
        added.append(key)
    json.dump(L, open(LOG, 'w'), indent=1, sort_keys=True); return added


def score(D):
    import target_ic as T
    L = [r for r in step_ok.read(LOG, {}).values() if r['research'] >= DRIVER_FROM]  # driver-model rounds only (standard model before)
    M = T.members(); syms = sorted({r['symbol'] for r in L}); start = min((r['research'] for r in L), default=D)
    ind = {s: T.peers_of(s, M) for s in syms}
    allt = sorted(set(syms) | {t for g in ind.values() for t in g[2]})
    import concurrent.futures as cf
    E = T.events()
    with cf.ThreadPoolExecutor(4) as ex: PX = dict(zip(allt, ex.map(lambda t: T.yahoo(T.traded_as(t, E), start), allt)))
    cal, last = T.calendar(D, start)
    def lr(t, a, b):
        p, q = T.start_on(PX.get(t), a, cal), T.close_on(PX.get(t), b, cal)
        return math.log(q / p) if p and q else None
    out = dict(as_of=D, prices_through=last, **T.price_notes(PX, last), generated=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), method=__doc__, rows=len(L), names=len(syms), horizons={})
    for hn, days in HORIZONS.items():
        pts = []
        for r in L:
            end = (dt.date.fromisoformat(r['research']) + dt.timedelta(days=days)).isoformat()
            if not T.reached(end, D, last): continue
            g, lvl, peers = ind[r['symbol']]
            x = lr(r['symbol'], r['research'], end); pr = T.peer_moves(PX, peers, r['research'], end, cal, E)
            if x is None or len(pr) < T.MIN_PEERS: continue
            med = T._mid(pr)
            pts.append(dict(r, rel=x - med))
        for p in pts:
            st = street_at(p['symbol'], p['research']) or {}
            p.update(st)
            if st.get('street_median'):
                p['gap_street'] = math.log(p['model_target'] / st['street_median'])
                p['up_street'] = math.log(st['street_median'] / p['research_close'])  # the Street's own upside, same rows, for context
        res = dict(rows=len(pts), names=len({p['symbol'] for p in pts}))
        for sig in ('up_model', 'gap_street', 'up_street', 'eps_gap_fy1', 'eps_gap_fy2'):
            q = [p for p in pts if isinstance(p.get(sig), (int, float)) and (sig in ('up_model', 'gap_street', 'up_street') or not p.get('eps_basis_flag'))]
            if len(q) >= 5:
                ic = T.spearman([p[sig] for p in q], [p['rel'] for p in q])
                hit = sum((p[sig] > 0) == (p['rel'] > 0) for p in q) / len(q)
                res[sig] = dict(n=len(q), names=len({p['symbol'] for p in q}), ic=round(ic, 4) if ic is not None else None, hit_rate=round(hit, 3))
                if sig == 'gap_street':
                    res[sig].update(median_gap=round(sorted(p[sig] for p in q)[len(q) // 2], 4), share_below_street=round(sum(p[sig] < 0 for p in q) / len(q), 3),
                                    vs_brokers=ic_rank(ic) if ic is not None else None)
            else: res[sig] = dict(n=len(q), note='fewer than 5 rows')
        res['street_rows'] = [dict(symbol=p['symbol'], research=p['research'], gap_street=round(p['gap_street'], 4), street_median=p['street_median'], street_n=p['street_n'], rel=round(p['rel'], 4)) for p in pts if 'gap_street' in p]
        out['horizons'][hn] = res
    out['broker_bench'] = broker_bench()
    out['street_missing'] = sorted({r['symbol'] for r in L if not (street_at(r['symbol'], r['research']) or {}).get('street_median')})
    json.dump(out, open(OUT, 'w'), indent=1); return out


if __name__ == '__main__':
    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import cli_words; cli_words.only('log D', '--backfill', '--score [D]')
    import fscache; fscache.install(); step_ok.watch()  # read-once cache for the shared network folder (fscache.py; same output)
    a = sys.argv[1:]
    if a[:1] == ['log']: added, bad = log(a[1]); print('added', added); step_ok.finish('llm_view log', extra=bad)
    elif a[:1] == ['--backfill']: print('added', backfill())
    elif a[:1] == ['--score']:
        o = score(a[1] if len(a) > 1 else dt.date.today().isoformat()); print(json.dumps({k: v for k, v in o.items() if k != 'method'}, indent=1))
        from target_calibration import unread
        step_ok.finish('llm_view score', o, unread(o))
    else: print(__doc__)
