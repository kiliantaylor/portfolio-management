"""How much should the analyst consensus move the 12-month forecast? Backtest on 67 stocks, targets 2016-2025.

Data: ../analyst_weights/scored_targets.csv (Yahoo rating history: each day's flat consensus fc = median ln(target/spot),
the realised 12-month log return, and trailing vol). One observation per stock per month (the first scored day), so the
12-month windows overlap less. Baseline forecast: normal in log price, centred at ln(1.07) - vol^2/2 (a stock that earns
the T-bill plus a 5% equity premium, roughly what the options-market leg does) with sd = vol. Candidate: the centre moved
a share w of the way to the consensus, m = (1-w) m0 + w fc. Score each w by CRPS and log score; standard errors from
calendar-year blocks (the market's year dominates). Also checks a flat vol scale. Writes analyst_backtest.json.
Caveat: the options leg's spread is proxied by trailing realized vol (no 12M implied history for 67 names); the question
here is only the centre."""
import csv, json, math, os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); from scores import crps_normal, log_normal
rows, seen = [], set()
for r in csv.DictReader(open(os.path.join(H, '..', 'analyst_weights', 'scored_targets.csv'))):
    k = (r['sym'], r['date'][:7])
    if k in seen: continue
    seen.add(k); rows.append(dict(sym=r['sym'], year=r['date'][:4], month=r['date'][:7], fc=float(r['fc']), x=float(r['realised']), vol=float(r['vol'])))
# Survivorship: the 67 names are today's large caps, so their past returns are high (mean 16%/yr in log terms) and any
# optimistic forecast looks good on level alone. Remove that: demean the outcome and the consensus within each month, so
# the test asks only whether names the analysts like more than their peers then did better than their peers.
if os.environ.get('LEVEL') != '1':
    by = {}
    for r in rows: by.setdefault(r['month'], []).append(r)
    for g in by.values():
        mx = sum(r['x'] for r in g) / len(g); mf = sum(r['fc'] for r in g) / len(g)
        for r in g: r['x'] -= mx; r['fc'] -= mf; r['relative'] = True
    rows = [r for g in by.values() if len(g) >= 10 for r in g]
WS = [i / 20 for i in range(21)]
def score(w, k=1.0):
    cr, lg, yr = [], [], []
    for r in rows:
        s = k * r['vol']; m0 = 0.0 if r.get('relative') else math.log(1.07) - s * s / 2; m = (1 - w) * m0 + w * r['fc']
        cr.append(crps_normal(m, s, r['x'])); lg.append(log_normal(m, s, r['x'])); yr.append(r['year'])
    return cr, lg, yr
base, _, yrs = score(0.0)
curve = []
for w in WS:
    cr, lg, _ = score(w); d = [a - b for a, b in zip(cr, base)]
    by = {}
    for v, y in zip(d, yrs): by.setdefault(y, []).append(v)
    m = [sum(v) / len(v) for v in by.values()]; mu = sum(d) / len(d); se = math.sqrt(sum((a - sum(m) / len(m)) ** 2 for a in m) / (len(m) - 1) / len(m))
    curve.append(dict(w_analyst=w, crps=round(sum(cr) / len(cr), 5), log=round(sum(lg) / len(lg), 4), crps_vs_no_analyst=round(mu, 5), se=round(se, 5),
                      by_year={y: round(sum(v) / len(v), 5) for y, v in sorted(by.items())}))
bc = min(curve, key=lambda c: c['crps']); bl = max(curve, key=lambda c: c['log'])
scale = min(((sum(score(bc['w_analyst'], k)[0]) / len(rows), k) for k in [0.5 + 0.05 * j for j in range(15)]))
out = dict(method=__doc__, relative=bool(rows and rows[0].get('relative')), n=len(rows), stocks=len({r['sym'] for r in rows}), years=sorted({r['year'] for r in rows}),
           best_w_crps=bc['w_analyst'], best_w_log=bl['w_analyst'], best_vol_scale=round(scale[1], 2), curve=curve)
json.dump(out, open(os.path.join(H, 'analyst_backtest%s.json' % ('_level' if os.environ.get('LEVEL') == '1' else '')), 'w'), indent=1)
print('n', out['n'], 'stocks', out['stocks'], out['years'][0], out['years'][-1], 'best w crps', bc['w_analyst'], 'best w log', bl['w_analyst'], 'vol scale', out['best_vol_scale'])
for c in curve[::2]: print(c['w_analyst'], c['crps'], c['log'], c['crps_vs_no_analyst'], c['se'])
print('by year at w=0.1', curve[2]['by_year']); print('by year at best', bc['by_year'])
