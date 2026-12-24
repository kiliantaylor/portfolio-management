"""Is the options market a good forecast of how much a stock moves? 1-month backtest, 2018-2026.

For every trading day: forecast the 21-trading-day-ahead log return as normal, centred at 0 (drift is tiny over a
month), with vol from (a) the 30-day implied vol (Cboe VXAPL / VXGOG / VIX for SPY; VIX-method from DoltHub chains for
META, TSLA, EL), (b) 21-day or (c) 63-day realized vol, or (d) a variance blend w*IV^2 + (1-w)*RV63^2. Score each with
CRPS and log score against what happened, and find the blend weight w with the best average CRPS. Standard errors use
calendar-year blocks because consecutive days overlap. Writes options_backtest.json."""
import csv, json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from scores import crps_normal, log_normal
P = '/mnt/project-files/portfolio/data'
def closes(s): return [(r['date'], float(r['close'])) for r in csv.DictReader(open(f'{P}/daily_{s}.csv'))]
def ivs(s):
    if s in ('AAPL', 'GOOGL', 'SPY'):
        f = {'AAPL': 'VXAPL', 'GOOGL': 'VXGOG', 'SPY': 'VIX'}[s]
        return {r['date']: float(r['close']) / 100 for r in csv.DictReader(open(f'{P}/volindex_{f}.csv'))}
    return {r['date']: float(r['iv30']) for r in csv.DictReader(open(f'{P}/iv_history_vix_dolthub.csv')) if r['symbol'] == s}
H = 21; WS = [i / 10 for i in range(11)]
out = {}; allrows = []
for s in ('SPY', 'AAPL', 'GOOGL', 'META', 'TSLA', 'EL'):
    c = closes(s); iv = ivs(s); d = [x for x, _ in c]; p = [v for _, v in c]
    lr = [math.log(p[i] / p[i - 1]) for i in range(1, len(p))]
    rows = []
    for i in range(64, len(p) - H):
        if d[i] not in iv: continue
        r21 = lr[i - 21:i]; r63 = lr[i - 63:i]
        rv21 = math.sqrt(sum(x * x for x in r21) / 21 * 252); rv63 = math.sqrt(sum(x * x for x in r63) / 63 * 252)
        x = math.log(p[i + H] / p[i]); t = H / 252
        rows.append(dict(sym=s, date=d[i], year=d[i][:4], x=x, iv=iv[d[i]], rv21=rv21, rv63=rv63, t=t))
    allrows += rows
def evaluate(rows, sigf):
    cr = [crps_normal(0, sigf(r) * math.sqrt(r['t']), r['x']) for r in rows]
    lg = [log_normal(0, sigf(r) * math.sqrt(r['t']), r['x']) for r in rows]
    return cr, lg
def block_se(diffs, rows):
    by = {}
    for v, r in zip(diffs, rows): by.setdefault(r['year'], []).append(v)
    m = [sum(v) / len(v) for v in by.values()]; mu = sum(diffs) / len(diffs)
    return mu, (math.sqrt(sum((a - mu) ** 2 for a in m) / (len(m) - 1) / len(m)) if len(m) > 1 else float('nan')), len(m)
models = {'implied': lambda r: r['iv'], 'realized_21d': lambda r: r['rv21'], 'realized_63d': lambda r: r['rv63']}
res = {}
for grp, rows in [('all', allrows)] + [(s, [r for r in allrows if r['sym'] == s]) for s in ('SPY', 'AAPL', 'GOOGL', 'META', 'TSLA', 'EL')]:
    g = dict(n=len(rows), start=min(r['date'] for r in rows), end=max(r['date'] for r in rows))
    base_c, base_l = evaluate(rows, models['implied'])
    for k, f in models.items():
        cr, lg = evaluate(rows, f)
        dc = [a - b for a, b in zip(cr, base_c)]; mu, se, ny = block_se(dc, rows)
        g[k] = dict(crps=round(sum(cr) / len(cr), 5), log=round(sum(lg) / len(lg), 4), crps_minus_implied=round(mu, 5), se=round(se, 5) if se == se else None)
    best = []
    for w in WS:
        cr, lg = evaluate(rows, lambda r: math.sqrt(w * r['iv'] ** 2 + (1 - w) * r['rv63'] ** 2))
        best.append((sum(cr) / len(cr), w, sum(lg) / len(lg)))
    g['blend_curve'] = [dict(w_implied=w, crps=round(c, 5), log=round(l, 4)) for c, w, l in best]
    g['best_w_implied_crps'] = min(best)[1]; g['best_w_implied_log'] = max(best, key=lambda z: z[2])[1]
    # calibration: is IV too high? best scale k on IV
    sc = [(sum(evaluate(rows, lambda r, k=k: k * r['iv'])[0]) / len(rows), k) for k in [0.7 + 0.05 * j for j in range(9)]]
    g['best_iv_scale_crps'] = round(min(sc)[1], 2)
    res[grp] = g
json.dump(dict(method=__doc__, horizon_days=H, results=res), open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'options_backtest.json'), 'w'), indent=1)
for k, g in res.items():
    print(k, g['n'], g['start'], g['end'], {m: (g[m]['crps'], g[m]['log'], g[m]['crps_minus_implied'], g[m]['se']) for m in models}, 'best w', g['best_w_implied_crps'], g['best_w_implied_log'], 'iv scale', g['best_iv_scale_crps'])
