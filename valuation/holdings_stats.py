"""Realized stats of Kilian's real holdings, any chat, a few seconds (Kilian 2026-12-21: "i also want to be able to pull stats
from kilian's holdings quickly in chat, e.g. what is my trailing sharpe since project inception on invested cash").

    python3 holdings_stats.py                          since the first fill: invested cash, SPY, whole book, by name
    python3 holdings_stats.py --from D --to D          any range (sessions D..D; default first fill .. last close)
    python3 holdings_stats.py --sym NVDA [--sym T]     only these names
    python3 holdings_stats.py --daily                  adds the day-by-day rows;  --json  everything as JSON

Built on scoring/scorecard.py live_book() (fills from book_sync.trades(), closes, ex-date dividends, outside money never a
return). INVESTED CASH = the money in stocks, idle cash left out, dollar-weighted (Kilian 2026-11-04). With c = capital in
stocks that day (prior close value + buys), r = that day's return on it, x = r - T-bill since the prior close:
  m = sum(c x)/sum(c);  s^2 = sum(c (x-m)^2)/sum(c) / (1 - sum(c^2)/sum(c)^2);  Sharpe = m/s x sqrt(252)
so a change in the amount invested is not counted as risk. Volatility is the same spread of r. Return = dollar gain / average
capital (the scorecard's figure). Drawdown = largest fall in cumulative dollar gain. Beta = c-weighted slope on SPY. SPY is the
same dollars on the same days. Error = sqrt((1 + S_d^2/2)/n_eff) x sqrt(252), n_eff = sum(c)^2/sum(c^2) (Lo 2002).
This is REALIZED. The Sharpe on the Price Targets page is PREDICTED: 12-month expected return over expected volatility of the
stocks. The predicted block is like for like (Kilian 2026-12-21 "i need a like for like comparison"): every session, each stock's
newest forecast dated before it on the dollars actually in that stock (predicted() and forecasts() below).
FOLLOWED BOOK (Kilian 2026-12-21 "also include the stats including sharpe from ALL recommended buys and sells, since I don't
always do them"): the same stats for a book that made every trade the page recommended, beside the real book: rec_log.py.
--sym and --quick skip it; other rules that would change the answer are printed with it, --variants prints all of them.
STOPS (never prints a figure) on: a missing session or close, a split while a name was held (or Yahoo's split feed unreadable),
by-name dollars that do not add to the scorecard's. Design reviewed 2026-12-21 (RULES 66). Tests: python3 test_holdings_stats.py"""
import argparse, concurrent.futures as cf, datetime as dt, json, math, os, sys, time, urllib.request, zoneinfo
HERE = os.path.dirname(os.path.abspath(__file__)); NY = zoneinfo.ZoneInfo('America/New_York')
# NYSE full-day holidays (nyse.com holiday calendar)
HOL = {'2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07', '2026-11-26', '2026-12-25',
       '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18', '2027-07-05', '2027-09-06', '2027-11-25', '2027-12-24'}
YR = 252  # source: trading days in a year, the standard Sharpe annualization


class Stop(RuntimeError):
    pass


def sessions(a, b):
    if b > '2027-12-31': raise Stop('exchange calendar ends 2027-12-31: add the next year to HOL')
    d, e, out = dt.date.fromisoformat(a), dt.date.fromisoformat(b), []
    while d <= e:
        if d.weekday() < 5 and d.isoformat() not in HOL: out.append(d.isoformat())  # source: NYSE trades Monday to Friday
        d += dt.timedelta(days=1)
    return out


def wstats(c, r, rf, b=None):
    """Capital-weighted stats of daily returns r on capital c; rf = T-bill per day; b = SPY's returns (for beta)."""
    k = [i for i, v in enumerate(c) if v > 0]
    if not k: return None
    c, r, rf = [c[i] for i in k], [r[i] for i in k], [rf[i] for i in k]; C = sum(c); n = len(c)
    def ms(x):
        m = sum(a * y for a, y in zip(c, x)) / C; f = 1 - sum(a * a for a in c) / C ** 2
        return m, math.sqrt(sum(a * (y - m) ** 2 for a, y in zip(c, x)) / C / f) if f > 1e-12 else 0.0  # source: floating-point zero (one day of capital has no spread)
    x = [a - z for a, z in zip(r, rf)]; m, s = ms(x); neff = C ** 2 / sum(a * a for a in c)
    cum = peak = dd = 0.0; g = [a * y for a, y in zip(c, r)]
    for v in g: cum += v; peak = max(peak, cum); dd = min(dd, cum - peak)
    o = dict(days=n, first=k[0], last=k[-1], gain=cum, avg_capital=C / n, ret=cum / (C / n), vol=ms(r)[1] * math.sqrt(YR), vol_excess=s * math.sqrt(YR), drawdown=dd, drawdown_pct=dd / (C / n))
    o['sharpe'] = m / s * math.sqrt(YR) if n > 1 and s else None
    o['sharpe_se'] = math.sqrt((1 + (m / s) ** 2 / 2) / neff * YR) if n > 1 and s else None
    if b:
        y = [b[i] - z for i, z in zip(k, rf)]; my = ms(y)[0]; v = sum(a * (q - my) ** 2 for a, q in zip(c, y))
        o['beta'] = sum(a * (p - m) * (q - my) for a, p, q in zip(c, x, y)) / v if v else None
    return o


PRED = os.path.join(HERE, 'data', 'predicted_inputs.json')  # {night: {rf, names: {SYM: [log expected return, log vol]}, corr: {'A|B': r}}}


def forecasts(nights, syms, closes):
    """Each night's own 12-month forecast per name, put on the basis of the realized figures (daily mean x 252, daily s.d. x
    sqrt(252)). Expected return: ln(1 + conviction.json mu_eff), the yearly rate whose compounding gives that 12-month mean.
    Vol: the log vol of that night's blended distribution (allocate.moments before it is turned into a 12-month simple s.d.),
    else the same from the sigma that night's review printed, else allocate.vol's fallback (1-year option vol in priors, then
    the last 252 daily returns up to that night). Correlations = riskcal.load(that night), among every name forecast by then.
    Read once per night and name, then kept in PRED ("tried": the names looked up, so a name first bought later is filled in)."""
    try: P = json.load(open(PRED))
    except (OSError, ValueError): P = {}
    todo = [d for d in nights if d not in P or (P[d] and set(syms) - set(P[d]['tried']))]
    if todo:
        sys.path.insert(0, os.path.join(HERE, '..', 'risk')); import riskcal, runs_store as R
        def vol(d, s):
            r = R.load_json(d, s, 'result.json')
            if r:
                q = r['quantiles']; return (math.log(q['q90']) - math.log(q['q10'])) / (2 * 1.2816), 'result'  # source: allocate.moments, 1.2816 = normal 90th percentile
            for f in ('review.json', 'review_close.json'):
                j = R.load_json(d, s, f) or {}
                if j.get('sigma'): return math.sqrt(math.log(1 + (j['sigma'] / (1 + j['mu'])) ** 2)), f  # undoes the simple-s.d. step of allocate.moments
            v = (R.prior_json(d, s) or {}).get('atm_iv_1y')
            if v: return v, 'option vol'
            c = closes(s); k = [x for x in sorted(c) if x <= d][-YR - 1:]; g = [math.log(c[y] / c[x]) for x, y in zip(k, k[1:])]; m = sum(g) / len(g)
            return math.sqrt(sum((x - m) ** 2 for x in g) / (len(g) - 1) * YR), 'daily returns'
        for d in todo:
            book, cv = R.load_json(d, '', 'portfolio.json'), (R.load_json(d, '', 'conviction.json') or {}).get('names') or {}
            if not (book and cv):  # no nightly run that date: remembered, so git is not searched for it on every run (the newest night may still come)
                if d != max(nights) and d not in P: P[d] = None
                continue
            old = P.get(d) or dict(rf=book['rf'], names={}, vol_from={}, tried=[])
            k = [s for s in syms if s not in old['tried'] and (cv.get(s) or {}).get('mu_eff') is not None]
            with cf.ThreadPoolExecutor(8) as ex: v = list(ex.map(lambda s: vol(d, s), k))
            old['names'].update({s: [math.log(1 + cv[s]['mu_eff']), x[0]] for s, x in zip(k, v)}); old['vol_from'].update({s: x[1] for s, x in zip(k, v)})
            P[d] = dict(old, tried=sorted(set(old['tried']) | set(syms)))
            if k:
                for x in P:  # a name added to this night needs its pairs here and on every later night
                    if x >= d and P[x]: P[x].pop('corr', None)
        for d in sorted(P):  # every name forecast by then, so an older forecast still in use has its pairs
            if P[d] and 'corr' not in P[d]:
                k = sorted({s for x in P if x <= d and P[x] for s in P[x]['names']}); M = riskcal.load(d, k); bad = [s for s in k if not M.covered(s)]
                if bad: raise Stop(f'the risk model does not cover {bad}')
                P[d]['corr'] = {f'{x}|{y}': round(float(M.corr(x, y)), 6) for i, x in enumerate(k) for y in k[i + 1:]}
        t = f'{PRED}.{os.getpid()}.tmp'
        with open(t, 'w') as f: json.dump({d: P[d] for d in sorted(P)}, f)
        os.replace(t, PRED)
    return {d: v for d, v in P.items() if v}


def predicted(days, R, rf, tb, P):
    """Predicted against realized, like for like: the same stocks, the same dollars in each, every session. R: per name [(capital,
    gain)] per session. A session's prediction puts each stock's newest forecast dated before that session on the dollars
    actually in it that session. A stock that never had a forecast by then is left out of BOTH sides on those days (listed
    with its gain). tb: the T-bill yearly yield at each
    session, taken off both sides. Pooled the same way: mean excess over the root of the mean variance, weighted by the dollars."""
    c, r, ex, var, k, out = [], [], [], [], [], {}
    for i, d in enumerate(days):
        f = {}
        for s in R:
            if not R[s][i][0] > 0: continue
            e = [x for x in P if x < d and s in P[x]['names']]
            if e: f[s] = max(e)
            else: o = out.setdefault(s, dict(days=0, gain=0.0)); o['days'] += 1; o['gain'] += R[s][i][1]
        if not f: continue
        C = sum(R[s][i][0] for s in f); w = {s: R[s][i][0] / C for s in f}; v = 0.0
        for x in f:
            for y in f:
                q = P[max(f[x], f[y])]['corr']; rho = 1.0 if x == y else q.get('|'.join(sorted((x, y))))
                if rho is None: raise Stop(f'no correlation on file for {x} and {y} before {d}')
                v += w[x] * w[y] * P[f[x]]['names'][x][1] * P[f[y]]['names'][y][1] * rho
        k.append(i); c.append(C); r.append(sum(R[s][i][1] for s in f) / C); var.append(v)
        ex.append(sum(w[s] * P[f[s]]['names'][s][0] for s in f) - tb[i])
    w = wstats(c, r, [rf[i] for i in k])
    if not w or not w['sharpe_se']: return None
    C = sum(c); e = sum(a * b for a, b in zip(c, ex)) / C; vol = math.sqrt(sum(a * b for a, b in zip(c, var)) / C)
    return dict(first=days[k[0]], last=days[k[-1]], days=len(k), of=len(days), left_out=out, sharpe=e / vol, excess=e, vol=vol,
                realized=dict(sharpe=w['sharpe'], sharpe_se=w['sharpe_se'], excess=w['sharpe'] * w['vol_excess'], vol=w['vol'], gain=w['gain']),
                gap_in_se=(w['sharpe'] - e / vol) / w['sharpe_se'])


def replay(T, B, days, base, px, divs, ext_date):
    """Per name, per day: (capital, gain), same conventions as scorecard.live_book. Also the (name, date) closes it needs."""
    tday = lambda d: next((x for x in days if x >= d), None)
    buys, sells, lots = {}, {}, {}
    for t in T:
        s = t['symbol']
        if t.get('funding') == 'external': lots.setdefault((tday(max(t.get('added_to_book') or ext_date, days[0])), s), []).append(t)
        else: (buys if t['side'] == 'buy' else sells).setdefault((tday(t['date']), s), []).append(t)
    out, need = {}, set()
    for s in sorted({t['symbol'] for t in T}):
        n, prev, rows = 0, base, []
        for d in days:
            L, bu, se = lots.get((d, s), []), buys.get((d, s), []), sells.get((d, s), [])
            if not (n or L or bu or se): rows.append((0.0, 0.0)); prev = d; continue
            if n or L: need.add((s, prev))
            need.add((s, d)); p0, p1 = px[s].get(prev), px[s].get(d)
            if p1 is None or ((n or L) and p0 is None): rows.append((0.0, 0.0)); prev = d; continue  # check() stops on need
            dv = n * divs(s, prev, d); add = sum(t['shares'] for t in L)
            cap = (n + add) * (p0 or 0) + sum(t['shares'] * t['price'] + t.get('fees', 0) for t in bu)
            n += add + sum(t['shares'] for t in bu) - sum(t['shares'] for t in se)
            sale = sum(t['shares'] * t['price'] - t.get('fees', 0) for t in se)
            rows.append((cap, n * p1 + sale + dv - cap)); prev = d
        out[s] = rows
    return out, need


def splits(sym, since):
    """[(date, ratio)] from Yahoo's chart feed since a date."""
    t0 = int(dt.datetime.fromisoformat(since).replace(tzinfo=NY).timestamp()); err = None
    for h in ('query1', 'query2', 'query1'):
        try:
            u = f'https://{h}.finance.yahoo.com/v8/finance/chart/{sym}?period1={t0}&period2={int(time.time())}&interval=1d&events=split'
            r = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=10).read())['chart']['result'][0]
            return [(dt.datetime.fromtimestamp(v['date'], NY).strftime('%Y-%m-%d'), v.get('splitRatio')) for v in ((r.get('events') or {}).get('splits') or {}).values()]
        except Exception as e: err = e; time.sleep(0.5)
    raise Stop(f"cannot read {sym}'s split history from Yahoo ({err}); run again")


def check(need, px, cal, spy, base, held, get_splits):
    miss = sorted(f'SPY {d}' for d in [base] + cal if d not in spy) + sorted(f'{s} {d}' for s, d in need if d not in px[s])
    if miss: raise Stop('missing closes (fill with ../portfolio/backfill_days.py): ' + ', '.join(miss[:40]))
    names = sorted(held)
    with cf.ThreadPoolExecutor(8) as ex: S = dict(zip(names, ex.map(lambda s: get_splits(s, held[s][0]), names)))
    bad = [f'{s} {r} on {d}' for s in names for d, r in S[s] if held[s][0] < d <= held[s][1]]
    if bad: raise Stop('split while held, share counts in the fills are not adjusted: ' + ', '.join(bad))


def build(a):
    sys.path[:0] = [HERE, os.path.join(HERE, 'scoring')]; argv, sys.argv = sys.argv, ['scorecard', a.to or dt.datetime.now(NY).strftime('%Y-%m-%d')]
    try: import scorecard as SC
    finally: sys.argv = argv
    import book_sync
    L = SC.live_book()
    if 'daily' not in L: raise Stop(L.get('status'))
    T = book_sync.trades(); B = json.load(open(os.path.join(HERE, 'data', 'book.json')))
    DIV = json.load(open(f'{SC.PORT}/data/dividends.json')); spy = SC.closes('SPY')
    divs = lambda s, x, y: sum(float(v[2]) for v in DIV.get(s, []) if x < v[0] <= y and v[2] is not None)
    base, days = L['start_close'], [d['date'] for d in L['daily']]; late = [t for t in T if t['date'] > days[-1]]
    T = [t for t in T if t['date'] <= days[-1]]; px = {s: SC.closes(s) for s in {t['symbol'] for t in T}}
    cal = sessions(L['first_fill'], days[-1])
    if set(days) - set(cal): raise Stop(f'closes on days the exchange was shut: {sorted(set(days) - set(cal))}')
    R, need = replay(T, B, days, base, px, divs, B.get('external_cash_date') or SC.DEFAULT_EXTERNAL_DATE)
    held = {}
    for s, d in need: h = held.setdefault(s, [d, d]); h[0], h[1] = min(h[0], d), max(h[1], d)
    check(need, px, cal, spy, base, held, splits)
    cap = [sum(R[s][i][0] for s in R) for i in range(len(days))]; gain = [sum(R[s][i][1] for s in R) for i in range(len(days))]
    for i, d in enumerate(L['daily']):  # the scorecard prints r to 6 decimals
        if round(gain[i] / cap[i] if cap[i] else 0, 6) != d['r_invested']: raise Stop(f"by-name gain does not add to the scorecard on {d['date']}")  # source: scorecard.py stores daily returns to 6 decimals
    I = L['invested_cash']
    if round(sum(gain), 2) != I['dollars'] or round(sum(cap) / len(cap), 2) != I['avg_capital']: raise Stop('by-name dollars do not add to the scorecard total')  # source: scorecard.py stores dollars to the cent
    y = SC.tbill(); pv = [base] + days[:-1]
    rf = [y(p) * (dt.date.fromisoformat(d) - dt.date.fromisoformat(p)).days / 365 for p, d in zip(pv, days)]  # source: calendar days / 365, as scorecard.py accrues the T-bill
    k = [i for i, d in enumerate(days) if (a.frm or '') <= d]
    if a.to and a.to < L['first_fill'] or not k: raise Stop(f"no invested cash in that range: first fill {L['first_fill']}, last close {days[-1]}")
    cut = lambda v: [v[i] for i in k]
    D, cap, gain, rf = cut(L['daily']), cut(cap), cut(gain), cut(rf); r = [g / c if c else 0.0 for g, c in zip(gain, cap)]; rs = [d['r_spy'] for d in D]
    one = [1.0] * len(k); on = [1.0 if c > 0 else 0.0 for c in cap]
    out = dict(start_close=pv[k[0]], first=D[0]['date'], last=D[-1]['date'], first_fill=L['first_fill'], invested=wstats(cap, r, rf, rs), spy_same_dollars=wstats(cap, rs, rf),
               each_day_equal=wstats(on, r, rf), book_end=D[-1]['value'], in_stocks_end=round(D[-1]['value'] * D[-1]['invested'], 2), held=L['holdings_end'],
               fills_after_last_close=[f"{t['date']} {t['side']} {t['shares']} {t['symbol']}" for t in late])
    def whole(rr):
        w = wstats(one, rr, rf, rs); v = pk = 1.0; dd = 0.0
        for z in rr: v *= 1 + z; pk = max(pk, v); dd = min(dd, v / pk - 1)
        return dict(ret=v - 1, vol=w['vol'], sharpe=w['sharpe'], sharpe_se=w['sharpe_se'], beta=w['beta'], drawdown_pct=dd)
    out['whole_book'], out['spy'] = whole([d['r_whole'] for d in D]), whole(rs)
    out['names'] = {}
    for s in R:
        c, g = cut([v[0] for v in R[s]]), cut([v[1] for v in R[s]]); w = wstats(c, [u / v if v else 0.0 for u, v in zip(g, c)], rf, rs)
        if w: w.update(first=D[w['first']]['date'], last=D[w['last']]['date'], held=s in L['holdings_end']); out['names'][s] = w
    held_syms = sorted(R); nights = sessions(base, days[-1])
    try: out['predicted'] = predicted([d['date'] for d in D], {s: cut(R[s]) for s in R}, rf, cut([y(p) for p in pv]), forecasts([d for d in nights if d < days[-1]], held_syms, SC.closes))
    except Exception as e: out['predicted'] = None; out['predicted_failed'] = str(e)  # the realized figures stand on their own
    out['daily'] = [dict(date=d['date'], capital=round(c, 2), gain=round(g, 2), ret=round(x, 6), spy=d['r_spy']) for d, c, g, x in zip(D, cap, gain, r)]
    return out


def show(o, syms, daily):
    p = lambda v: 'n/a' if v is None else f'{v:+.2%}'
    f = lambda v: 'n/a' if v is None else f'{v:+.2f}'
    n = lambda v: 'n/a' if v is None else f'{v:.2f}'
    I, S = o['invested'], o['spy_same_dollars']
    print(f"Realized, {o['start_close']} close to {o['last']} close" + (' (first fill ' + o['first_fill'] + ')' if o['first'] == o['first_fill'] else ''))
    if not I: print('No invested cash in this range.'); return
    if not syms:
        print(f"\nINVESTED CASH (money in stocks, idle cash left out, dollar-weighted), {I['days']} trading days")
        print(f"  Sharpe {f(I['sharpe'])}, standard error {n(I['sharpe_se'])}; same dollars in SPY {f(S['sharpe'])}")
        print(f"  return {p(I['ret'])} (${I['gain']:+,.2f} on ${I['avg_capital']:,.2f} average in stocks); same dollars in SPY {p(S['ret'])}; gap {(I['ret'] - S['ret']) * 100:+.2f} points")
        print(f"  volatility {I['vol']:.2%} a year; SPY {S['vol']:.2%}; beta to SPY {n(I['beta'])}")
        print(f"  largest drawdown ${I['drawdown']:,.2f} ({p(I['drawdown_pct'])} of average money in stocks)")
        print(f"  each day counted equally instead of by dollars: Sharpe {f(o['each_day_equal']['sharpe'])}")
        q = o['predicted']
        if o.get('predicted_failed'): print(f"\nPREDICTED VS REALIZED STOPPED, no figure given: {o['predicted_failed']}")
        if q:
            z = q['realized']; print(f"\nPREDICTED VS REALIZED, like for like (same stocks, same dollars in each, both on daily returns), {q['first']} to {q['last']}, {q['days']} of {q['of']} trading days")
            print(f"  Sharpe: predicted {f(q['sharpe'])}, realized {f(z['sharpe'])}, standard error {n(z['sharpe_se'])}; gap is {f(q['gap_in_se'])} standard errors")
            print(f"  return over T-bills, a year: predicted {p(q['excess'])}, realized pace {p(z['excess'])}")
            print(f"  volatility, a year: predicted {q['vol']:.2%}, realized {z['vol']:.2%}; realized gain ${z['gain']:+,.2f}")
            print('  left out of both sides, no forecast by then: ' + ('; '.join(f"{s} ({v['days']} days, ${v['gain']:+,.2f})" for s, v in sorted(q['left_out'].items())) or 'none'))
        for k, t in (('whole_book', 'WHOLE BOOK (cash included, time-weighted)'), ('spy', 'SPY, fully invested')):
            w = o[k]; print(f"\n{t}\n  Sharpe {f(w['sharpe'])}; return {p(w['ret'])}; volatility {w['vol']:.2%}; largest drawdown {p(w['drawdown_pct'])}" + (f"; beta {n(w['beta'])}" if k == 'whole_book' else ''))
        print(f"\nBook ${o['book_end']:,.2f} at the last close, ${o['in_stocks_end']:,.2f} in stocks: {', '.join(o['held'])}")
    N = {s: w for s, w in o['names'].items() if not syms or s in syms}
    print('\nBY NAME (dollars include dividends; Sharpe on the days it was held)')
    print('  name   gain       avg money   return    Sharpe   vol       days  from        to')
    for s, w in sorted(N.items(), key=lambda z: -z[1]['gain']):
        print(f"  {s:<6} {'$' + format(w['gain'], '+,.2f'):<10} {'$' + format(w['avg_capital'], ',.2f'):<11} {p(w['ret']):<9} {f(w['sharpe']):<8} {w['vol']:<9.2%} {w['days']:<5} {w['first']}  {'still held' if w['held'] else w['last']}")  # source: column widths of the printout
    for s in set(syms) - set(N): print(f'  {s}: not held in this range')
    if o['fills_after_last_close']: print('\nFills after the last close, not counted yet: ' + '; '.join(o['fills_after_last_close']))
    if daily:
        print('\ndate        capital      gain       return    SPY')
        for d in o['daily']: print(f"{d['date']}  {d['capital']:>10,.2f}  {d['gain']:>+9,.2f}  {p(d['ret'])}  {p(d['spy'])}")  # source: column widths of the printout


if __name__ == '__main__':
    P = argparse.ArgumentParser(description='Realized stats of the real holdings'); P.add_argument('--from', dest='frm'); P.add_argument('--to')
    P.add_argument('--sym', action='append', default=[], type=str.upper); P.add_argument('--daily', action='store_true'); P.add_argument('--json', action='store_true')
    P.add_argument('--quick', action='store_true', help='real book only'); P.add_argument('--variants', action='store_true')
    A = P.parse_args()
    try:
        O = build(A)
    except Exception as e: print(f'STOPPED, no figure given: {e}', file=sys.stderr); sys.exit(1)
    if not A.sym and not A.quick and O['last'] > '2026-10-28':
        try: import rec_log; O['followed'] = rec_log.followed(A, O)
        except Exception as e: O['followed_failed'] = str(e)  # the real book's figures stand on their own
    if A.json: print(json.dumps(O, indent=1)); sys.exit()
    show(O, A.sym, A.daily)
    if O.get('followed_failed'): print(f"\nFOLLOWED BOOK STOPPED, no figure given: {O['followed_failed']}", file=sys.stderr)
    if O.get('followed'): rec_log.show(O['followed'], A.variants)
