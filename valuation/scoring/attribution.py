"""Monthly return attribution for the real book, the way a fundamental long-only PM reads it (Kilian 2026-11-11).
Usage (from the valuation folder): python3 scoring/attribution.py D   -> scoring/attribution.json, prints a summary.

The book is replayed day by day from data/trades.json and data/book.json exactly as scoring/scorecard.py live_book does
(same closes, T-bill cash, dividends on the ex-date, outside money as a flow at the open), and each day's dollar P&L is
split into:
  market       the Risk Prism market factor plus the beta style factor (how much the name moves with the market)
  sector       the 30 Fama-French industry factors
  ai_chips     the two semis factors from valuation/riskcal.py (AI chips and chip equipment; analog chips)
  style        the other 8 style factors (size, value, growth, momentum, volatility, liquidity, quality, leverage)
  selection    what is left: the stock's own move (specific return), dividends included
  trade_days   fills vs the close on the day of a trade (a buy at 100 that closes at 101 makes +1 here)
  cash         T-bill interest on cash
Positions held at the prior close carry the day's factor split; shares traded that day count only from the fill to the
close (trade_days). Exposures are point in time: day d uses the newest weekly Risk Prism model dated before d, and its
semis loadings come from riskcal.load on that model's date (same code as the live risk model). Factor returns come from
the newest model. Days after the newest model's last factor return are left in 'pending' until the next weekly model.

Active vs SPY: the same dollars (prior-close book value incl. cash) put in SPY. Active P&L = book P&L - that, split by
factor group with SPY's look-through exposures (Risk Prism spy.x; SPY's semis loadings from a regression of its daily
residual on the two semis factors over the prior 252 days). Cash shows up as a shortfall in active market exposure.
spy_unexplained is SPY's move the factors miss (tracking noise in the model).

Hit rate and win/loss, per name-month on selection dollars (the part a stock picker owns): hit rate = share of
name-months with selection > 0; win/loss = mean win / mean loss (dollars). Also on total dollars. Trades: each own buy is a
hit if the name's specific return over the next 21 trading days (from the trade-day close; fewer if not yet available,
at least 5) is > 0; each sell is a hit if it is < 0 (the shares sold went on to lag).
A month or two of daily data cannot show skill; read the numbers as what happened.

self_scoring (2026-11-16): FY1/FY2 EPS calls vs consensus (scoring/consensus_calls.py) and research-target rank IC vs
industry-relative returns (scoring/target_ic.py); see those files. Research only, nothing live changes."""
import bisect, csv, datetime as dt, glob, json, math, os, sys
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); V = os.path.join(H, '..'); R = os.path.join(V, '..', 'risk')
sys.path.insert(0, V); sys.path.insert(0, R); sys.path.insert(0, H)
def zacks_old(scoring):
    """The line that names the calls whose Zacks figures were not refreshed, '' when all were."""
    old = (scoring.get('calls') or {}).get('zacks_not_answering') or {}
    return old and f"Zacks EPS not refreshed (Nasdaq does not answer): {', '.join(f'{s} from {d}' for s, d in sorted(old.items()))}; Yahoo's is kept beside it"


if __name__ == '__main__': sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import cli_words; cli_words.only('[D]')
D = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat()
sys.argv = [sys.argv[0], D]
import step_ok
if __name__ == '__main__': step_ok.watch()
import riskcalc, scorecard as SC
import importlib.util
_spec = importlib.util.spec_from_file_location('riskcal_live', os.path.join(V, 'riskcal.py'))  # by path (name clash gotcha)
riskcal = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(riskcal)

GROUPS = ['market', 'sector', 'ai_chips', 'style', 'selection', 'trade_days', 'cash', 'other', 'pending']
LABEL = dict(market='Market (beta)', sector='Sector', ai_chips='AI chips factor', style='Style', selection='Stock selection',
             trade_days='Trade-day timing (fill vs close)', cash='Cash interest', other='Other', pending='Not yet split (awaiting factor returns)')
BASKETS = riskcal.BASKETS; NB = len(BASKETS)
TRADE_H, TRADE_MIN = 21, 5


def group_of(f):
    if f in ('market', 'beta'): return 'market'
    if f.startswith('ind_'): return 'sector'
    return 'style'


def main():
    B = json.load(open(os.path.join(V, 'data', 'book.json'))); sys.path.insert(0, V); T = __import__('book_sync').trades()  # RULES 32
    DIV = step_ok.read(os.path.join(SC.PORT, 'data', 'dividends.json'), {})  # damaged raises: returns without dividends would be wrong
    models = sorted(glob.glob(os.path.join(R, 'model', 'riskprism_model-*.json')))
    tags = [os.path.basename(p)[len('riskprism_model-'):-5] for p in models]
    newest = json.load(open(models[-1])); factors = newest['factors']; K = len(factors)
    fr = newest['factor_returns']; fidx = {d: i for i, d in enumerate(fr['dates'])}
    FR = np.array([fr[f] for f in factors]).T                       # daily factor returns, newest model
    last_factor_day = fr['dates'][-1]

    # ---- replay (same conventions as scorecard.live_book)
    ext_date = B.get('external_cash_date') or SC.DEFAULT_EXTERNAL_DATE
    spy = SC.closes('SPY'); cal = sorted(d for d in spy if d <= D)
    T = [t for t in T if t['date'] <= cal[-1]]  # a fill after the last close in range (run as of an earlier day, or before today's close) has no trading day yet; it enters on the run that has its close
    own = sorted([t for t in T if t.get('funding') != 'external'], key=lambda t: t['date'])
    first_fill = own[0]['date']
    base = [d for d in cal if d < first_fill][-1]; days = [d for d in cal if d >= first_fill]
    y = SC.tbill(); syms = sorted({t['symbol'] for t in T}); px = {s: SC.closes(s) for s in syms}
    pool = list(dict.fromkeys(syms + [s for _, bk in BASKETS for s in bk]))
    px['SPY'] = spy
    for s in pool:
        if s not in px: px[s] = SC.closes(s)
    def price(s, d):
        c = px.get(s) or {}; ks = [k for k in c if k <= d]
        return c[max(ks)] if ks else None
    def ret(s, a, b):
        pa, pb = (px.get(s) or {}).get(a), (px.get(s) or {}).get(b)
        return (pb + divs(s, a, b)) / pa - 1 if pa and pb else None
    def tday(d): return next((x for x in days if x >= d), None)
    def divs(s, a, b): return sum(float(x[2]) for x in DIV.get(s, []) if a < x[0] <= b and x[2] is not None)
    trades = {}
    for t in own: trades.setdefault(tday(t['date']), []).append(t)
    flows_lots, flows_cash = {}, {}
    for t in T:
        if t.get('funding') == 'external' and t['side'] == 'buy':
            flows_lots.setdefault(tday(max(t.get('added_to_book') or ext_date, first_fill)), []).append(t)
    ext = float(B.get('external_cash') or 0)
    if ext: flows_cash[tday(max(ext_date, first_fill))] = ext
    for d, a in __import__('book').flow_days(B, tday, lambda x: next((y for y in days if y > x), None)).items():  # dated flows (book.json external_flows)
        flows_cash[d] = flows_cash.get(d, 0.0) + a

    # ---- point-in-time exposures (Risk Prism + semis loadings) per weekly model
    cache = {}
    def pit(d):
        i = bisect.bisect_left(tags, d) - 1                          # newest model dated before d
        tag = tags[max(i, 0)]
        if tag not in cache:
            m = json.load(open(models[tags.index(tag)]))
            riskcal.riskcalc.load = lambda path=None, _m=m: riskcalc.Model(json.loads(json.dumps(_m)))
            M = riskcal.load(tag, syms)
            X = {s: np.array(m['exposures'][s] + list(M.m['exposures'][s][K:K + NB])) for s in syms if s in m['exposures']}
            P = dict(m=m, X=X, spy=np.array(m['spy']['x'])); cache[tag] = P
            P['xs'] = np.concatenate([P['spy'], spy_semis(tag, P)])     # SPY look-through + its semis loadings
            Fm = np.array(M.m['cov']); vs = P['xs'] @ Fm @ P['xs']
            P['beta'] = {s: float(x @ Fm @ P['xs'] / vs) for s, x in X.items()}  # beta to SPY from the factor model
        return tag, cache[tag]
    riskcalc_load_orig = riskcalc.load

    # daily semis factor returns: equal-weight residual vs Risk Prism factors (point-in-time exposures), leave-one-out for members
    def fret(prev, d):  # factor returns compounded over every factor date in (prev, d] (a missing close spans two days)
        ix = [fidx[x] for x in fr['dates'] if prev < x <= d]
        return np.prod(1 + FR[ix], axis=0) - 1
    def basket_day(d, prev, P):
        out, own_out = [], {}
        f = fret(prev, d)
        for name, bk in BASKETS:
            res = {}
            for s in bk:
                r = ret(s, prev, d); x = P['m']['exposures'].get(s)
                if r is not None and x is not None: res[s] = r - float(np.dot(x, f))
            tot, n = sum(res.values()), len(res)
            out.append(tot / n if n else 0.0)
            for s in syms:
                if s in res and n > 1: own_out.setdefault(s, [None] * NB)[len(out) - 1] = (tot - res[s]) / (n - 1)
        return np.array(out), own_out

    # SPY semis loadings: daily SPY residual on the two basket factors over the prior 252 days (per model)
    spy_b = {}
    def spy_semis(tag, P):
        if tag in spy_b: return spy_b[tag]
        ds = [x for x in fr['dates'] if x <= tag][-253:]; Ys, Gs = [], []
        for a, b in zip(ds, ds[1:]):
            r = ret('SPY', a, b)
            if r is None: continue
            g, _ = basket_day(b, a, P); Ys.append(r - float(np.dot(P['spy'], fret(a, b)))); Gs.append(g)
        G, Yv = np.array(Gs), np.array(Ys)
        spy_b[tag] = np.linalg.lstsq(G, Yv, rcond=None)[0] if len(Yv) > 30 else np.zeros(NB)
        return spy_b[tag]

    pos, cash, prev = {}, float(B['starting_cash']), base
    V_prev = float(B['starting_cash'])
    daily, name_day, spec = [], [], {}                               # spec[s][d] = specific return of s on day d
    for d in days:
        gap = (dt.date.fromisoformat(d) - dt.date.fromisoformat(prev)).days
        interest = cash * y(prev) * gap / 365; cash += interest
        dv = sum(n * divs(s, prev, d) for s, n in pos.items()); cash += dv
        F = 0.0
        for t in flows_lots.get(d, []):
            pos[t['symbol']] = pos.get(t['symbol'], 0) + t['shares']; F += t['shares'] * price(t['symbol'], prev)
        if d in flows_cash: cash += flows_cash[d]; F += flows_cash[d]
        held = {s: n for s, n in pos.items() if n}                   # shares carried from the prior close (incl. lots added at the open)
        tr, fee_by = {}, {}
        for t in trades.get(d, []):
            n = t['shares'] if t['side'] == 'buy' else -t['shares']
            pos[t['symbol']] = pos.get(t['symbol'], 0) + n; cash -= n * t['price'] + t.get('fees', 0)
            tr[t['symbol']] = tr.get(t['symbol'], 0.0) + n * (price(t['symbol'], d) - t['price'])
            fee_by[t['symbol']] = fee_by.get(t['symbol'], 0.0) + t.get('fees', 0)
        fees_d = sum(fee_by.values())
        pos = {s: n for s, n in pos.items() if n}
        V_d = cash + sum(n * price(s, d) for s, n in pos.items())
        pnl_total = V_d - V_prev - F
        g = dict.fromkeys(GROUPS, 0.0); g['cash'] = interest; g['trade_days'] = sum(tr.values()); g['other'] = -fees_d
        act = dict.fromkeys(GROUPS + ['spy_unexplained'], 0.0)
        base_val = V_prev + F; r_spy = ret('SPY', prev, d); spy_pnl = base_val * r_spy
        have_f = d <= last_factor_day
        if have_f:
            tag, P = pit(d); f = fret(prev, d); gfac, own_g = basket_day(d, prev, P)
            fall = np.concatenate([f, gfac]); xs = P['xs']; mkt_move = float(xs @ fall); beta_dollars = 0.0
        for s in sorted(set(held) | set(tr)):
            n0 = held.get(s, 0); p0 = price(s, prev); r = ret(s, prev, d) if n0 else 0.0
            dollars = n0 * p0 if n0 else 0.0; hold_pnl = dollars * r if n0 else 0.0
            row = dict(date=d, symbol=s, dollars=round(dollars, 2), hold_pnl=hold_pnl, trade_days=tr.get(s, 0.0), other=-fee_by.get(s, 0.0))
            if n0 and have_f and s in P['X']:
                x = P['X'][s]; fs = fall.copy(); beta = P['beta'][s]
                if s in own_g:                                       # leave-one-out basket factor for basket members
                    for k, v in enumerate(own_g[s]):
                        if v is not None: fs[K + k] = v
                tilt = x * fs - beta * xs * fall                     # factor return beyond beta x the market's move, per factor
                parts = dict(market=beta * mkt_move, sector=0.0, style=0.0, ai_chips=float(tilt[K:].sum()))
                for k in range(K): parts[group_of(factors[k])] += float(tilt[k])
                sr = r - sum(parts.values())
                for k2, v in parts.items(): row[k2] = dollars * v; g[k2] += dollars * v
                row['selection'] = dollars * sr; g['selection'] += dollars * sr; spec.setdefault(s, {})[d] = sr
                beta_dollars += dollars * beta
            elif n0:
                row['pending'] = hold_pnl; g['pending'] += hold_pnl
            name_day.append(row)
        chk = pnl_total - sum(g.values())
        g['selection' if have_f else 'pending'] += chk               # dividends on shares bought that day etc. (tiny)
        # active vs SPY on the same dollars: only the market row differs (beta dollars vs the whole book in SPY)
        if have_f:
            for k in GROUPS: act[k] = g[k]
            act['market'] = (beta_dollars - base_val) * mkt_move
            act['spy_unexplained'] = -base_val * (r_spy - mkt_move)
        else:
            act['pending'] = pnl_total - spy_pnl
        daily.append(dict(date=d, value=V_d, base=base_val, pnl=pnl_total, spy_pnl=spy_pnl, groups=g, active=act, attributed=have_f, check=chk))
        V_prev = V_d; prev = d
    riskcalc.load = riskcalc_load_orig

    # ---- months
    months = []
    for mo in sorted({x['date'][:7] for x in daily}):
        dd = [x for x in daily if x['date'][:7] == mo]; avg = sum(x['base'] for x in dd) / len(dd)
        G = {k: sum(x['groups'][k] for x in dd) for k in GROUPS}; A = {k: sum(x['active'][k] for x in dd) for k in GROUPS + ['spy_unexplained']}
        pnl = sum(x['pnl'] for x in dd); spy_pnl = sum(x['spy_pnl'] for x in dd)
        nd = [r for r in name_day if r['date'][:7] == mo]; per = {}
        for r in nd:
            p = per.setdefault(r['symbol'], dict(symbol=r['symbol'], days=0, avg_dollars=0.0, total=0.0, **{k: 0.0 for k in GROUPS if k != 'cash'}))
            p['days'] += 1 if r['dollars'] else 0; p['avg_dollars'] += r['dollars']
            p['total'] += r['hold_pnl'] + r['trade_days']
            for k in GROUPS:
                if k in r and k != 'cash': p[k] += r[k]
        for p in per.values():
            p['avg_dollars'] = p['avg_dollars'] / len(dd)
            for k in list(p):
                if isinstance(p[k], float): p[k] = round(p[k], 2)
        held_names = [p for p in per.values() if p['days'] > 0]
        def hr(key):
            xs = [p[key] for p in held_names if p['days'] >= 3 and (key != 'selection' or p['pending'] == 0 or p['selection'])]
            w = [v for v in xs if v > 0]; l = [v for v in xs if v < 0]
            return dict(n=len(xs), hit_rate=round(len(w) / len(xs), 3) if xs else None, avg_win=round(sum(w) / len(w), 2) if w else None,
                        avg_loss=round(sum(l) / len(l), 2) if l else None,
                        win_loss=round((sum(w) / len(w)) / (-sum(l) / len(l)), 2) if w and l else None)
        months.append(dict(month=mo, first=dd[0]['date'], last=dd[-1]['date'], days=len(dd), attributed_through=max([x['date'] for x in dd if x['attributed']], default=None),
                           avg_book=round(avg, 2), pnl=round(pnl, 2), return_pct=round(pnl / avg, 5), spy_same_dollars=round(spy_pnl, 2),
                           active_pnl=round(pnl - spy_pnl, 2), active_return=round((pnl - spy_pnl) / avg, 5),
                           groups={k: round(v, 2) for k, v in G.items()}, groups_pct={k: round(v / avg, 5) for k, v in G.items()},
                           active={k: round(v, 2) for k, v in A.items()}, active_pct={k: round(v / avg, 5) for k, v in A.items()},
                           names=sorted(per.values(), key=lambda p: -abs(p['total'])),
                           hit_selection=hr('selection'), hit_total=hr('total')))

    # ---- trade decisions
    tdec = []
    for t in own:
        d0 = tday(t['date']); s = t['symbol']; sp = spec.get(s, {})
        after = [x for x in days if x > d0][:TRADE_H]; vals = [sp[x] for x in after if x in sp]
        if len(vals) < TRADE_MIN: tdec.append(dict(date=t['date'], symbol=s, side=t['side'], shares=t['shares'], days=len(vals), specific=None, hit=None)); continue
        cr = math.prod(1 + v for v in vals) - 1
        tdec.append(dict(date=t['date'], symbol=s, side=t['side'], shares=t['shares'], days=len(vals), specific=round(cr, 4),
                         hit=(cr > 0) if t['side'] == 'buy' else (cr < 0)))
    scored = [x for x in tdec if x['hit'] is not None]
    def side_stats(xs):
        if not xs: return dict(n=0)
        w = [abs(x['specific']) for x in xs if x['hit']]; l = [abs(x['specific']) for x in xs if not x['hit']]
        return dict(n=len(xs), hit_rate=round(len(w) / len(xs), 3), avg_win=round(sum(w) / len(w), 4) if w else None,
                    avg_loss=round(sum(l) / len(l), 4) if l else None, win_loss=round((sum(w) / len(w)) / (sum(l) / len(l)), 2) if w and l else None)
    trades_out = dict(all=side_stats(scored), buys=side_stats([x for x in scored if x['side'] == 'buy']),
                      sells=side_stats([x for x in scored if x['side'] == 'sell']), list=tdec,
                      meaning=f'buy = hit if the name beat its factors over the next {TRADE_H} trading days (from the trade-day close, at least {TRADE_MIN} days); '
                              'sell = hit if it then lagged them; win/loss in specific return, not dollars')
    worst = max(abs(x['check']) for x in daily)
    out = dict(as_of=D, generated=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), method=__doc__, labels=LABEL,
               factor_returns_through=last_factor_day, models_used=sorted(cache), months=months, trades=trades_out,
               reconcile=dict(book_pnl=round(sum(x['pnl'] for x in daily), 2), end_value=round(daily[-1]['value'], 2), max_daily_fold=round(worst, 2)),
               daily=[dict(date=x['date'], pnl=round(x['pnl'], 2), spy_pnl=round(x['spy_pnl'], 2), attributed=x['attributed'],
                           groups={k: round(v, 2) for k, v in x['groups'].items()}) for x in daily])
    out['self_scoring'] = self_scoring(D)
    json.dump(out, open(os.path.join(H, 'attribution.json'), 'w'), indent=1)
    return out


def self_scoring(D):
    """2026-11-16 (Kilian 'yes' to apply-plan item 3): are our calls right? (a) FY1/FY2 EPS (and FCF) vs consensus, direction
    hit rate when the year is reported, with the surprise-study pass mark (scoring/consensus_calls.py); (b) rank IC of research
    targets (12m) vs GICS-industry-relative 12m returns across driver-model names (scoring/target_ic.py). Research only."""
    import importlib.util
    def load(name):
        sp = importlib.util.spec_from_file_location(f'{name}_live', os.path.join(H, f'{name}.py'))  # by path (Actions name clash gotcha)
        m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
    def rank():
        M = load('target_ic'); T = M.run(D); return T, M.not_read(T)
    import concurrent.futures as cf
    ex = cf.ThreadPoolExecutor(1); ranked = ex.submit(rank)  # (b) beside (a): neither reads what the other writes, and both mostly wait for outside feeds
    res = {}
    try:
        S, _ = load('consensus_calls').run(D)
        res['calls'] = dict(as_of=S['as_of'], summary=S['summary'], pass_marks=S['pass_marks'], skipped=S['skipped'], zacks_not_answering=S['zacks_not_answering'])
        if S['build_failed']: res['calls']['error'] = 'calls not built: ' + '; '.join(f'{s}: {why}' for s, why in S['build_failed'].items())
    except Exception as e: res['calls'] = dict(error=str(e)[:200])  # caught: the section's 'error', named at the end
    try:
        T, bad = ranked.result()
        res['target_ic'] = {k: v for k, v in T.items() if k not in ('method', 'dates')}
        res['target_ic']['dates'] = [{k: v for k, v in r.items() if k != 'names'} for r in T['dates']]
        if bad: res['target_ic']['error'] = '; '.join(bad)
    except Exception as e: res['target_ic'] = dict(error=str(e)[:200])  # caught: the section's 'error', named at the end
    return res


if __name__ == '__main__':
    o = main()
    print(f"attribution {o['as_of']} (factor returns through {o['factor_returns_through']}; models {', '.join(o['models_used'])})")
    for m in o['months']:
        print(f"\n{m['month']} {m['first']}..{m['last']} ({m['days']} days, split through {m['attributed_through']}): book P&L ${m['pnl']:+,.2f} "
              f"({m['return_pct']:+.2%} of ${m['avg_book']:,.0f}); SPY same dollars ${m['spy_same_dollars']:+,.2f}; active ${m['active_pnl']:+,.2f} ({m['active_return']:+.2%})")
        print(f"  {'':40s} {'book $':>10s} {'active $':>10s}")
        for k in GROUPS + ['spy_unexplained']:
            print(f"  {LABEL.get(k, 'SPY move the factors miss'):40s} {m['groups'].get(k, 0):>+10.2f} {m['active'][k]:>+10.2f}")
        hs, ht = m['hit_selection'], m['hit_total']
        print(f"  hit rate (selection) {hs['hit_rate']} of {hs['n']}, win/loss {hs['win_loss']} (avg win {hs['avg_win']}, loss {hs['avg_loss']}); total {ht['hit_rate']}, w/l {ht['win_loss']}")
        for p in m['names']:
            print(f"    {p['symbol']:6s} ${p['avg_dollars']:>8,.0f} total {p['total']:>+8.2f} mkt {p['market']:>+7.2f} sec {p['sector']:>+7.2f} ai {p['ai_chips']:>+7.2f} sty {p['style']:>+7.2f} sel {p['selection']:>+8.2f} trd {p['trade_days']:>+7.2f} pend {p['pending']:>+7.2f}")
    t = o['trades']; print('\ntrades', t['all'], '\n buys', t['buys'], '\n sells', t['sells'])
    print('reconcile', o['reconcile'])
    if zacks_old(o['self_scoring']): print(zacks_old(o['self_scoring']))
    bad = {k: v['error'] for k, v in o['self_scoring'].items() if 'error' in v}
    step_ok.finish('attribution', extra=[f'{k}: {e}' for k, e in bad.items()])  # Kilian 2026-12-21 "fix": the step used to report ok
