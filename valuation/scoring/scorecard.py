"""Scorecard: do the research and the trades add value? Usage (from the valuation folder): python3 scoring/scorecard.py D

Writes scoring/scorecard.json for market date D and prints a short summary. Two parts:

forecasts  From scoring/live_scores.json (score_live.py is run first if that file is not for D). 12-month forecasts
           whose research leg was a driver model only (runs/<as_of>/<SYM>/result.json research_leg.source ==
           'driver_model', or an older file's 'standard_model' label whose set has drivers; the deprecated line-item standard
           model of the 2026-10-13..10-25 rounds is left out; Kilian 2026-11-04, 2026-11-14; the 1-month row was dropped): mean CRPS (log-price units, lower is better) of the options market alone
           (p_market), the agents alone after Platt scaling (p_llm_platt) and the published blend (p_final), and the
           agents-minus-market CRPS difference with a standard error over forecast dates (names forecast on the same date move
           together) that allows for the overlap of daily re-marks' 12-month windows (Newey-West, scores.overlap_mean_se;
           2026-11-30 math audit: re-marks are not independent dates).

live_book  The real book rebuilt day by day from data/trades.json (the owner's fills) and data/book.json, from the
           close before the first fill to D. Stocks are marked at the daily close; cash (in the account and the outside
           cash in book.json external_cash) earns the 3M T-bill (../portfolio/data/tbill_3m_weekly.csv, notional,
           calendar days / 365); dividends (../portfolio/data/dividends.json) are credited on the ex-date. Outside money
           (book.json external_cash and lots bought outside the project, funding "external") enters as a cash flow at
           the start of the day it joined the book, valued at the prior close; returns are time-weighted (each day's
           return = value at close / (prior close value + flow at the open) - 1), so added money is not counted as return.
           Two returns:
             whole_book   time-weighted, the whole account, cash included: r = V_close / (V_prior + outside money at the open) - 1.
           invested_cash  return on invested cash, dollar-weighted (Kilian 2026-11-04): the stock sleeve's dollar gain
                          over the period / its average capital, capital_t = S_prior + purchases (own buys at the fill
                          price, outside lots at the prior close, at the open; sales leave at the close). SPY and equal
                          weight are put on the same capital_t on the same days, so the gaps compare the same dollars.
           Whole book is compared with:
             spy              SPY close-to-close plus distributions reinvested on the ex-date (no adjusted closes in the
                              data; dividends.json supplies SPY distributions). Fully invested, so flows do not matter.
             equal_weight     equal weight in the names the real book holds; rebalanced to equal weight at the close on
                              any day the set of names changes and on the first trading day of each month, drifting
                              otherwise; holds T-bill cash while the book holds no stock. Fully invested otherwise.
           A few weeks of daily returns cannot separate skill from luck: the numbers say what happened, not whether it
           will happen again.

(2026-11-04, Kilian: the standard-model trial row (std_model_log.py) and the 1-month forecast row are no longer shown or written.)"""
import concurrent.futures as cf, csv, datetime as dt, functools, json, math, os, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__)); V = os.path.join(H, '..'); PORT = os.path.join(V, '..', 'portfolio')
sys.path.append(H); import step_ok
if __name__ == '__main__': sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import cli_words; cli_words.only('[D]')
if __name__ == '__main__': step_ok.watch()
D = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat()
# book.json _external_cash_note: outside cash first set 2026-10-07 01:23Z, revised 2026-10-08 to "$24k total" as of the
# 2026-10-07 close; trades.json _external_note: the 2020 PANW/ADT/TJX lots were added 2026-10-07 00:53Z (after the 10-06
# close). book.json "external_cash_date" / a trade's "added_to_book" override these defaults if present.
DEFAULT_EXTERNAL_DATE = '2026-10-07'




@functools.cache
def _col(p, col, stamp):  # stamp: a file that changed is read again
    with open(p) as f: return {r.get('date') or r.get('Date'): float(r[col]) for r in csv.DictReader(f) if r.get(col) not in ('', None)}


def closes(s):
    """Daily closes from whichever source runs latest: ../portfolio/data, data/, analyst_weights/history/px_<SYM>.csv."""
    best = {}
    for p, col in ((f'{PORT}/data/daily_{s}.csv', 'close'), (f'{V}/data/daily_{s}.csv', 'close'), (f'{V}/analyst_weights/history/px_{s}.csv', 'Close')):
        if not os.path.exists(p): continue
        try: st = os.stat(p); c = _col(p, col, (st.st_mtime_ns, st.st_size))
        except Exception as e: step_ok.note(f'price file {p}', e); continue
        if c and (not best or max(c) > max(best)): best = c
    return dict(best)


def closes_of(syms):
    """{symbol: closes(symbol)}, the files read side by side."""
    syms = list(syms)
    with cf.ThreadPoolExecutor(16) as ex: return dict(zip(syms, ex.map(closes, syms)))  # source: 16 readers, as in absence_search.py


def mean_se(by_date):
    """Mean over forecast dates of each date's mean, and its standard error. 2026-11-30 math audit: daily re-marks of 12-month
    forecasts overlap, so dates are NOT independent; Newey-West over the overlap (scores.overlap_mean_se). Was s.d. / sqrt(dates),
    which shrank with every re-mark."""
    sys.path.insert(0, H); from scores import overlap_mean_se
    mu, se, _, _ = overlap_mean_se(by_date)
    return mu, se


# ---------------------------------------------------------------- forecasts
def forecasts():
    LS = os.path.join(H, 'live_scores.json')
    ls = step_ok.read(LS, {})
    if ls.get('as_of') != D:
        r = subprocess.run([sys.executable, os.path.join(H, 'score_live.py'), D], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        ls = step_ok.read(LS, {}); why = (r.stderr.strip().splitlines() or ['no message'])[-1]
        if ls.get('as_of') != D: raise RuntimeError(f'score_live.py wrote no scores for {D}: {why[:200]}')
        if r.returncode: step_ok.note('score_live.py', why)  # it wrote what it had
    groups = {}
    for r in csv.DictReader(open(os.path.join(V, 'forecast_log.csv'))):
        groups[(r['as_of'], r['horizon'], r['symbol'])] = 1
    out = {}
    # 2026-11-04 Kilian card 'Keep, driver models only': score only 12-month forecasts whose research leg was the driver
    # model: research_leg.source == 'driver_model' (since 2026-11-14), or 'standard_model' (every model leg before the rename)
    # whose reconciled set has drivers; a line-item set (the deprecated standard model) is not a driver model (Kilian 2026-11-14)
    # Cached in scoring/driver_forecasts.json for past dates (a past run's result.json no longer changes; ~2,500 reads
    # on the shared folder otherwise take minutes).
    CF = os.path.join(H, 'driver_forecasts.json')
    _dm = step_ok.read(CF, {})
    if _dm.get('_v') != 2: _dm = {'_v': 2}  # 2026-11-14: v1 counted line-item (standard model) legs as driver models
    n0 = len(_dm)
    _rs = {'__file__': os.path.join(V, 'runs_store.py')}; exec(open(_rs['__file__']).read(), _rs)  # loaded by path (helper names clash in Actions)
    def driver(as_of, sym):
        k = f'{as_of}|{sym}'
        if k not in _dm:
            try:  # runs_store: loose file, else the monthly archive (Kilian card 2026-11-14 '45-day window + monthly archive')
                _r = _rs['load_json'](as_of, sym, 'result.json')
                if _r is None: raise ValueError('result.json not found or not readable')
                rl = _r.get('research_leg') or {}
                v = rl.get('source') == 'driver_model'
                if rl.get('source') == 'standard_model' and str(rl.get('set_file') or '').startswith('runs/'):
                    _p = rl['set_file'].split('/', 3)  # runs/<date>/<SYM>/<file>
                    _st = _rs['load_json'](_p[1], _p[2], _p[3])
                    if _st is None: raise ValueError(f"{rl['set_file']} not found or not readable")
                    _ri = (_st.get('model') or {}).get('reconciled_inputs') if isinstance(_st.get('model'), dict) else None
                    _ri = _ri or _st.get('reconciled_inputs') or _st.get('model_inputs') or {}
                    v = bool(isinstance(_ri, dict) and _ri.get('drivers'))
            except Exception as e: step_ok.note(f'{sym} {as_of}: whether its forecast used the driver model', e); return False  # not cached: read again next time
            if as_of >= D: return v
            _dm[k] = v
        return _dm[k]
    todo = sorted({(k[0], k[2]) for k in groups if f'{k[0]}|{k[2]}' not in _dm and (dt.date.fromisoformat(k[1]) - dt.date.fromisoformat(k[0])).days > 60})
    if todo:  # read the missing result.json files in parallel (the shared folder is slow one file at a time)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(32) as ex: list(ex.map(lambda a: driver(*a), todo))
    for b, label in (('12m', '12-month driver-model'),):  # 1-month row dropped 2026-11-04 (agent ranges, not driver models)
        keys = [k for k in groups if (dt.date.fromisoformat(k[1]) - dt.date.fromisoformat(k[0])).days > 60 and driver(k[0], k[2])]
        hs = sorted({k[1] for k in keys}); g = ls.get(b) or {}
        pf = [p for p in g.get('per_forecast') or [] if driver(p['as_of'], p['symbol'])]
        first = hs[0] if hs else None; due = sum(1 for k in keys if k[1] <= D)
        o = dict(n_ladders_logged=len(keys), n_forecast_dates_logged=len({k[0] for k in keys}), first_maturity=first,
                 first_maturity_from=min((k[0] for k in keys if k[1] == first), default=None), n_matured=due,
                 n_forecast_dates=len({p['as_of'] for p in pf}), n_ladders=len(pf))
        xb = [e for e in ls.get('basis_excluded') or [] if (dt.date.fromisoformat(e['horizon']) - dt.date.fromisoformat(e['as_of'])).days > 60 and driver(e['as_of'], e.get('symbol'))]
        o.update(excluded_split_basis=len(xb), pending=len(keys) - len(pf) - len(xb))  # excluded: price basis unexplained (see live_scores.json basis_excluded)
        if pf:
            m = lambda k: sum(p[k] for p in pf) / len(pf)
            o['mean_crps'] = dict(market=round(m('crps_market'), 5), agents=round(m('crps_agents'), 5), blend=round(m('crps_final'), 5))
            by = {}
            for p in pf: by.setdefault(p['as_of'], []).append(p['crps_agents'] - p['crps_market'])
            mu, se = mean_se(by); o['agents_minus_market'] = dict(mean=round(mu, 5), se=se and round(se, 5), t=round(mu / se, 2) if se else None)
            by = {}
            for p in pf: by.setdefault(p['as_of'], []).append(p['crps_final'] - p['crps_market'])
            mu2, se2 = mean_se(by); o['blend_minus_market'] = dict(mean=round(mu2, 5), se=se2 and round(se2, 5))
            word = 'better' if mu < 0 else 'worse'
            band = f' ± {se:.4f}' if se else ' (one date, no error band)'
            sys.path.insert(0, H); from scores import overlap_mean_se
            o['independent_windows'] = overlap_mean_se(by)[3]  # 12-month windows the scored dates span (2026-11-30: dates overlap)
            verdict = 'too few independent 12-month windows to judge (no error band until the dates span two)' if not se else (
                'significant at ~2 s.e.' if se and abs(mu) > 2 * se else 'not distinguishable from zero')
            o['status'] = (f"{label}: {o['n_forecast_dates']} forecast dates ({len(pf)} ladders) scored; driver model minus market CRPS "
                           f"{mu:+.4f}{band} (driver model {word}); {verdict}.")
        elif first and first > D:
            o['status'] = f'First {label} forecasts mature {first}; nothing scored yet.'
        elif first:
            o['status'] = f'{label} forecasts from {o["first_maturity_from"]} matured {first}, but no close on or after that date is in the data yet; nothing scored.'
        else:
            o['status'] = f'No {label} forecasts logged.'
        out[b] = o
    if len(_dm) != n0: json.dump(_dm, open(CF, 'w'))
    return out


# ---------------------------------------------------------------- live book
def tbill():
    rows = sorted((r['date'], float(r['yield_pct']) / 100) for r in csv.DictReader(open(f'{PORT}/data/tbill_3m_weekly.csv')) if r.get('yield_pct'))
    def y(d):
        ks = [v for k, v in rows if k <= d]
        return ks[-1] if ks else rows[0][1]
    return y


def live_book():
    B = json.load(open(os.path.join(V, 'data', 'book.json'))); sys.path.insert(0, V); T = __import__('book_sync').trades()  # RULES 32
    DIV = step_ok.read(f'{PORT}/data/dividends.json', {})  # damaged raises: returns without dividends would be wrong
    ext_date = B.get('external_cash_date') or DEFAULT_EXTERNAL_DATE
    own = sorted([t for t in T if t.get('funding') != 'external'], key=lambda t: t['date'])
    if not own: return dict(status='No fills in data/trades.json yet.')
    first_fill = own[0]['date']
    spy = closes('SPY'); cal = sorted(d for d in spy if d <= D)
    pre = [d for d in cal if d < first_fill]; days = [d for d in cal if d >= first_fill]
    if not pre or not days: return dict(status='No SPY closes around the first fill.')
    base = pre[-1]; y = tbill()
    syms = {t['symbol'] for t in T}; px = closes_of(syms)
    missing_px = sorted(s for s in syms if not px[s])
    def price(s, d):
        c = px.get(s) or {}; ks = [k for k in c if k <= d]
        return c[max(ks)] if ks else None
    def tday(d):  # trades and flows dated on a non-trading day land on the next trading day
        return next((x for x in days if x >= d), None)
    trades = {}
    for t in own: trades.setdefault(tday(t['date']), []).append(t)
    flows_lots, flows_cash = {}, {}
    for t in T:
        if t.get('funding') == 'external' and t['side'] == 'buy':
            d = tday(max(t.get('added_to_book') or ext_date, first_fill)); flows_lots.setdefault(d, []).append(t)
    ext = float(B.get('external_cash') or 0)
    if ext: flows_cash[tday(max(ext_date, first_fill))] = ext
    for d, a in __import__('book').flow_days(B, tday, lambda x: next((y for y in days if y > x), None)).items():  # dated flows (book.json external_flows)
        flows_cash[d] = flows_cash.get(d, 0.0) + a
    def divs(s, a, b):  # dividends per share with ex-date in (a, b]
        return sum(float(x[2]) for x in DIV.get(s, []) if a < x[0] <= b and x[2] is not None)
    no_div = sorted(s for s in syms if s not in DIV)

    def run():  # yields (date, value at close, flow at the open, names held, stock value, stock buys, stock sales, stock dividends)
        pos, cash = {}, float(B['starting_cash'])
        prev = base
        for d in days:
            gap = (dt.date.fromisoformat(d) - dt.date.fromisoformat(prev)).days
            cash *= 1 + y(prev) * gap / 365
            dv = sum(n * divs(s, prev, d) for s, n in pos.items()); cash += dv
            F = buys = sales = 0.0
            for t in flows_lots.get(d, []):
                pos[t['symbol']] = pos.get(t['symbol'], 0) + t['shares']; v0 = t['shares'] * price(t['symbol'], prev); F += v0; buys += v0
            if d in flows_cash: cash += flows_cash[d]; F += flows_cash[d]
            for t in trades.get(d, []):
                n = t['shares'] if t['side'] == 'buy' else -t['shares']
                pos[t['symbol']] = pos.get(t['symbol'], 0) + n; cash -= n * t['price'] + t.get('fees', 0)
                if n > 0: buys += n * t['price'] + t.get('fees', 0)
                else: sales += -n * t['price'] - t.get('fees', 0)
            pos = {s: n for s, n in pos.items() if n}
            stocks = sum(n * price(s, d) for s, n in pos.items())
            v = cash + stocks; prev = d
            yield d, v, F, set(pos), stocks, buys, sales, dv
    def series(gen):
        out = list(gen); vals = [o[1] for o in out]; prevs = [float(B['starting_cash'])] + vals[:-1]
        r = [o[1] / (p + o[2]) - 1 for o, p in zip(out, prevs)]
        return out, r
    real, r_real = series(run())
    # invested sleeve: stock value only; purchases enter at the open, sales and dividends leave at the close
    # 2026-11-04 Kilian: dollar-weighted (the time-weighted rate read -2.6% while the sleeve made money)
    r_inv, cap, s_prev = [], [], 0.0
    for (_, _, _, _, st, buys, sales, dv) in real:
        den = s_prev + buys; cap.append(den)
        r_inv.append((st + sales + dv) / den - 1 if den > 0 else 0.0); s_prev = st
    # SPY total return
    r_spy, prev = [], base
    for d in days:
        r_spy.append((spy[d] + divs('SPY', prev, d)) / spy[prev] - 1); prev = d
    # equal weight in the names the real book holds (set at each close), rebalanced on set changes and month starts
    r_ew, w, cur, month, prev = [], {}, set(), None, base
    for (d, _, _, names, *_) in real:
        if w:
            rs = {s: (price(s, d) + divs(s, prev, d)) / price(s, prev) - 1 for s in w}
            r = sum(w[s] * rs[s] for s in w); w = {s: w[s] * (1 + rs[s]) / (1 + r) for s in w}
        else:
            r = y(prev) * (dt.date.fromisoformat(d) - dt.date.fromisoformat(prev)).days / 365
        r_ew.append(r)
        if names != cur or d[:7] != month:
            w = {s: 1 / len(names) for s in names} if names else {}; cur = set(names); month = d[:7]
        prev = d
    cum = lambda rs: math.prod(1 + x for x in rs) - 1
    def gap(ra, rb):
        dd = [a - b for a, b in zip(ra, rb)]; n = len(dd); mu = sum(dd) / n
        sd = math.sqrt(sum((x - mu) ** 2 for x in dd) / (n - 1)) if n > 1 else None
        return dict(cum_return_gap=round(cum(ra) - cum(rb), 5), rough_se=sd and round(sd * math.sqrt(n), 5))
    avg_cap = sum(cap) / len(cap)
    def dw(rs): return sum(c * r for c, r in zip(cap, rs)) / avg_cap if avg_cap else 0.0
    def dw_gap(rs):
        dd = [c * (a - b) / avg_cap for c, a, b in zip(cap, r_inv, rs)]; n = len(dd); mu = sum(dd) / n
        sd = math.sqrt(sum((x - mu) ** 2 for x in dd) / (n - 1)) if n > 1 else None
        return dict(return_gap=round(sum(dd), 5), rough_se=sd and round(sd * math.sqrt(n), 5))
    out = dict(start_close=base, first_fill=first_fill, end=days[-1], n_days=len(days), months=len({d[:7] for d in days}),
               starting_wealth=float(B['starting_cash']), end_value=round(real[-1][1], 2),
               external_flows=[dict(date=o[0], amount=round(o[2], 2)) for o in real if o[2]],
               net_added=round(sum(o[2] for o in real), 2),
               end_invested_share=round(real[-1][4] / real[-1][1], 4), avg_invested_share=round(sum(o[4] / o[1] for o in real) / len(real), 4),
               holdings_end=sorted(real[-1][3]),
               cum_return=dict(whole_book=round(cum(r_real), 5), spy=round(cum(r_spy), 5), equal_weight=round(cum(r_ew), 5)),
               gap_vs=dict(whole_book=dict(spy=gap(r_real, r_spy), equal_weight=gap(r_real, r_ew))),
               invested_cash=dict(return_pct=round(dw(r_inv), 5), dollars=round(sum(c * r for c, r in zip(cap, r_inv)), 2), avg_capital=round(avg_cap, 2),
                                  spy=round(dw(r_spy), 5), equal_weight=round(dw(r_ew), 5),
                                  gap_vs=dict(spy=dw_gap(r_spy), equal_weight=dw_gap(r_ew)),
                                  meaning='dollar gain on stocks (price, dividends, realized and unrealized) / average dollars in stocks; '
                                          'SPY and equal weight = the same dollars on the same days in them instead'),
               daily=[dict(date=o[0], value=round(o[1], 2), flow=round(o[2], 2), invested=round(o[4] / o[1], 4), r_whole=round(a, 6), r_invested=round(b, 6),
                           r_spy=round(c, 6), r_ew=round(e, 6)) for o, a, b, c, e in zip(real, r_real, r_inv, r_spy, r_ew)],
               spy_basis='price plus distributions reinvested on the ex-date (dividends.json); no adjusted closes in the data' if 'SPY' in DIV else 'price only (no SPY distributions in dividends.json)',
               dividends_missing_for=no_div, dividends_missing_note='names not in dividends.json are treated as paying nothing', prices_missing_for=missing_px,
               note=(f'{len(days)} trading days of returns cannot show skill: daily stock returns swing by about 1-2%, so a gap of a few '
                     'percent over a few weeks is well within luck. rough_se treats days as independent; read the gaps as what happened, '
                     'not as evidence, until there are many months. Whole book: time-weighted, cash at the T-bill, vs fully invested SPY and equal weight. '
                     'Invested cash: dollar-weighted on the stock sleeve, vs the same dollars in SPY and equal weight.'))
    return out


if __name__ == '__main__':
    def safe(f, empty):
        try: return f()
        except Exception as e:  # one broken section must not stop the nightly run or the other section # caught: the section's 'error': finish names it
            print(f'scorecard: {f.__name__} failed: {e!r}', file=sys.stderr); return dict(empty, status=f'error: {e!r}', error=repr(e))
    out = dict(as_of=D, generated=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), method=__doc__,
               forecasts=safe(forecasts, {'1m': dict(status='error'), '12m': dict(status='error')}), live_book=safe(live_book, {}))
    # 2026-11-04 Kilian: Standard model trial row and 1-month forecast row dropped from the scorecard
    json.dump(out, open(os.path.join(H, 'scorecard.json'), 'w'), indent=1)
    f, L = out['forecasts'], out['live_book']
    print(f'scorecard {D}')
    print(' ', f.get('12m', {}).get('status'))
    if 'cum_return' in L:
        c, g = L['cum_return'], L['gap_vs']
        print(f"  live book {L['start_close']} close -> {L['end']} ({L['n_days']} trading days, time-weighted): whole book {c['whole_book']:+.2%}; SPY {c['spy']:+.2%}, equal weight {c['equal_weight']:+.2%}")
        I = L['invested_cash']
        print(f"  whole book gaps: vs SPY {g['whole_book']['spy']['cum_return_gap']:+.2%}, vs equal weight {g['whole_book']['equal_weight']['cum_return_gap']:+.2%}")
        print(f"  invested cash (dollar-weighted): {I['return_pct']:+.2%} (${I['dollars']:+,.2f} on ${I['avg_capital']:,.0f} average); same dollars in SPY {I['spy']:+.2%}, equal weight {I['equal_weight']:+.2%}")
        print(f"  invested {L['end_invested_share']:.0%} of ${L['end_value']:,.2f} at the close ({L['avg_invested_share']:.0%} on average)")
        print('  ' + L['note'].split(':')[0] + '.')
    else: print('  live book:', L.get('status'))
    step_ok.finish('scorecard', out)
