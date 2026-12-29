"""Hit rate of our research targets (12m) by upside, against the Street's at the same upside (Kilian 2026-12-08 "do all of
these", item 2 of the analyst-target study: audit/pt_phack_1208/report.md finding 3). Research only: nothing here changes
valuation or sizing.

Our side: every row of scoring/llm_view_log.json (one write-once row per name and research round: up_model = research target
(12m) with booked legs / research-day close - 1). A row's target is "reached" at h months (1, 3, 6, 12) when the name's
adjusted-close (total return) log return from the research date to research date + h days (30/91/182/365, last close on or
before) is at least log(1 + up_model). Prices: target_ic.yahoo (adjusted closes).

Street side: wrds/results/pt_hit_horizons/street_hit_by_upside.csv (wrds/code/analyze_pt_hit_horizons.py): I/B/E/S median 12m
target vs month-end price, US $1B+ stocks with 3+ brokers, 2005-01..2024-11, same reached test at the same horizons, in the
study's 12m upside deciles (the study's 12m table exactly). Two Street universes: all ($1B+) and the top fifth by market cap.

Score per horizon, per universe: our hit rate vs the Street's expected hit rate for our rows (each row gets the Street hit rate of
its upside band at that horizon, averaged). Gap = ours - Street expected; se = sqrt(sum p(1-p)) / n treats rows as independent,
which they are not (rows of one name overlap in time), so read the names count beside n. A positive gap means our targets are
reached more often than Street targets the same distance above price: our upside is less overstated. At 12m a central target
should be reached about half the time; the Street's overall 12m rate is 43% ($1B+).
Splits: all rows, and driver-model rounds (from llm_view.DRIVER_FROM), which are what llm_view scores.

Usage (from the valuation folder): python3 scoring/target_calibration.py D  -> scoring/target_calibration.json (nightly 3a0)"""
import csv, datetime as dt, json, math, os, sys
H = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
V = os.path.dirname(H); sys.path.insert(0, V); sys.path.insert(0, H); import step_ok
LOG = os.path.join(H, 'llm_view_log.json'); OUT = os.path.join(H, 'target_calibration.json')
STREET = os.path.join(os.path.dirname(V), 'wrds', 'results', 'pt_hit_horizons', 'street_hit_by_upside.csv')
HORIZONS = {'1m': 30, '3m': 91, '6m': 182, '12m': 365}


def street():
    S = {}
    for r in csv.DictReader(open(STREET)):
        if int(r['band']) < 0: continue
        lo = -math.inf if r['lo'] in ('', '-inf') else float(r['lo']); hi = math.inf if r['hi'] in ('', 'inf') else float(r['hi'])
        S.setdefault((r['universe'], r['horizon']), []).append((lo, hi, float(r['hit']), int(r['band'])))
    return S


def band_of(bands, x):
    for lo, hi, p, b in bands:
        if lo < x <= hi: return b, p
    return None, None


def unread(o):
    """Names whose price request got no answer tonight (target_ic.price_notes)."""
    return [f'price request failed: {t}' for t, why in (o.get('no_close') or {}).items() if why == 'request failed']


def score(D):
    import target_ic as T
    from llm_view import DRIVER_FROM
    L = list(step_ok.read(LOG, {}).values()); S = street()
    syms = sorted({r['symbol'] for r in L}); start = min(r['research'] for r in L)
    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(4) as ex: PX = dict(zip(syms, ex.map(lambda t: T.yahoo(t, start), syms)))
    cal, last = T.calendar(D, start)
    out = dict(as_of=D, prices_through=last, **T.price_notes(PX, last), generated=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), method=__doc__,
               street_source=os.path.relpath(STREET, os.path.dirname(V)), rows=len(L), names=len(syms), horizons={}, row_hits={})
    for hn, days in HORIZONS.items():
        pts = []
        for r in L:
            end = (dt.date.fromisoformat(r['research']) + dt.timedelta(days=days)).isoformat()
            if not T.reached(end, D, last) or not isinstance(r.get('up_model'), (int, float)) or r['up_model'] <= -1: continue
            p0, p1 = T.start_on(PX.get(r['symbol']), r['research'], cal), T.close_on(PX.get(r['symbol']), end, cal)
            if not (p0 and p1): continue
            u = math.log1p(r['up_model']); ret = math.log(p1 / p0)
            pts.append(dict(symbol=r['symbol'], research=r['research'], up_model=r['up_model'], ret=round(math.expm1(ret), 5),
                            hit=ret >= u, driver=r['research'] >= DRIVER_FROM))
        out['row_hits'][hn] = pts
        res = {}
        for split, q in (('all_rounds', pts), ('driver_rounds', [p for p in pts if p['driver']])):
            d = dict(n=len(q), names=len({p['symbol'] for p in q}))
            if q:
                d['our_hit'] = round(sum(p['hit'] for p in q) / len(q), 4)
                d['mean_upside'] = round(sum(p['up_model'] for p in q) / len(q), 4)
                for univ in ('all', 'large_cap_top_fifth'):
                    bands = S.get((univ, hn)) or []; ps = [band_of(bands, math.log1p(p['up_model'])) for p in q]
                    exp = [x[1] for x in ps if x[1] is not None]
                    if len(exp) != len(q): d[univ] = dict(note='row outside the Street bands'); continue
                    e = sum(exp) / len(exp); se = math.sqrt(sum(x * (1 - x) for x in exp)) / len(exp)
                    by = {}
                    for p, (b, x) in zip(q, ps):
                        g = by.setdefault(b, dict(n=0, hits=0, street_hit=x)); g['n'] += 1; g['hits'] += p['hit']
                    for b, g in by.items(): g['our_hit'] = round(g['hits'] / g['n'], 4)
                    lo_hi = {b: (lo, hi) for lo, hi, _, b in bands}
                    d[univ] = dict(street_expected_hit=round(e, 4), gap=round(d['our_hit'] - e, 4), se=round(se, 4),
                                   z=round((d['our_hit'] - e) / se, 2) if se else None,
                                   by_band=[dict(band=b, upside_lo=round(math.expm1(lo_hi[b][0]), 4) if lo_hi[b][0] > -math.inf else None,
                                                 upside_hi=round(math.expm1(lo_hi[b][1]), 4) if lo_hi[b][1] < math.inf else None,
                                                 n=g['n'], our_hit=g['our_hit'], street_hit=g['street_hit']) for b, g in sorted(by.items())])
            res[split] = d
        out['horizons'][hn] = res
    json.dump(out, open(OUT, 'w'), indent=1); return out


if __name__ == '__main__':
    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import cli_words; cli_words.only('[D]')
    step_ok.watch()
    D = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat()
    o = score(D); print(json.dumps({k: v for k, v in o.items() if k not in ('method', 'row_hits')}, indent=1))
    step_ok.finish('target_calibration', o, unread(o))
