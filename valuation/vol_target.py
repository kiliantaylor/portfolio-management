"""Book volatility target (Kilian 2026-11-24 17:38Z card 'Build 20% vol target instead', thread 'Test long-only drawdown
controls'; backtest audit/dd_controls_1124/report.md, dd_controls_test.py x_paths 'vt 0.2/21').

Each close: measure the realized vol of the base book (what normal sizing would hold after today's trades: held names
plus today's new buys, as shares of the sizing book, cash in the 4% sleeve at zero vol) over the last WINDOW (21) trading
days, weights fixed at today's, then

    x_raw = min(XMAX, TARGET / vol)         TARGET 20%; XMAX = max(1, INVEST_CAP / base invested share), INVEST_CAP 0.90
    x     = x_raw if |x_raw - x_prev| >= STEP (0.10) else x_prev      x_prev = the last close before D (1.0 at the start)

Kilian 2026-12-01 05:35Z card 'Step 0.10, up to 90%' (audit/vol_cap_strength_1130/upx_results.txt, after tax at RULES 36
rates: +0.45 pt/yr vs x <= 1, t 8.4, Sharpe 0.484 vs 0.463, p95 DD 28.1% vs 25.9%): when book vol is below 20%, x rises
above 1 from idle cash (never borrowing) until the held names reach 90% of the book (1 - cash_reserve). Above 1 every
name's scale is x; review.py re-solves the held names' targets at x times the normal invested share (the 15% ceiling, the
stop budget and the AI cap stay hard). Step 0.04 (12-01 00:11Z) was undone by the same card (after tax the steps tie).

x is the trigger and the book-level measure. Kilian 2026-11-30 card 'Cut by risk, keep 20%' (thread 'Stop the vol target
forcing sells into strength', audit/vol_cap_strength_1130: same drawdown cut as pro rata, +0.05 pt/yr t 2.2, 18% less
turnover): when x steps, each name gets its own scale s_i = min(1, c / sigma_i), sigma_i its own 21d realized vol, c set so
the base book scaled name by name has 21d vol = TARGET (risk_scales). The most volatile names are cut first; calm names keep
s = 1. A name's target and caps are s_i times normal (review.py: a 'vol_target' cap at s_i x its normal target; allocate.py:
new names at min(1, c / their own 21d vol)). Scales stay fixed until the next step. The base book is the held names'
NORMAL-sizing targets plus today's new buys at normal size (not held shares / x, which depended on what had filled).
Kilian 2026-12-09 19:06Z "x should be based on the held book": review_settings vol_target.basis 'held' measures x on the
mix of shares held now at today's price, rescaled to the normal invested total so unfilled trades cannot move x by themselves; 'normal_targets' is the 11-30
measure above (review.py). The freed money stays in the 4% cash sleeve. review_settings.json vol_target {mode, target, window, step}:
  mode 'off'    nothing computed;
  mode 'shadow' x computed, recorded in data/vol_target.json and shown on the page, nothing scaled (dry run);
  mode 'live'   x scales sizing.
data/vol_target.json {history: [{date, vol, x_raw, x, x_prev, moved, mode, n_days, reason}]}: one row per close date
(a re-run of the same date replaces its row; LIVE_QUOTES runs read the row and never write).

Usage: python3 vol_target.py show            the latest rows
       python3 vol_target.py vol D SYM=w ...  realized vol of a weight set to D's close (check)"""
import home_guard; home_guard.check(__file__)  # RULES 37: no sizing run from a copy of the project folder (dry runs: sizing_dry.py)
import json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, 'data', 'vol_target.json')
DEFAULTS = dict(mode='off', target=0.20, window=21, step=0.10, invest_cap=0.90)


def settings(cfg=None):
    if cfg is None:
        try: cfg = json.load(open(os.path.join(HERE, 'data', 'review_settings.json')))
        except Exception: cfg = {}
    return dict(DEFAULTS, **{k: v for k, v in (cfg.get('vol_target') or {}).items() if not k.startswith('_')})


def load():
    try: return json.load(open(STATE))
    except Exception: return {'history': []}


def row_for(date):
    """The stored row for close date D, if any."""
    return next((r for r in load().get('history', []) if r['date'] == date), None)


def prev_x(date, mode=None):
    """x at the last close before D (1.0 when there is none: the book starts at full sizing). In mode 'live' a shadow row
    does not count (the book was never sized at it), so the first live close steps from 1.0."""
    rows = [r for r in load().get('history', []) if r['date'] < date]
    if not rows: return 1.0, None
    r = max(rows, key=lambda r: r['date'])
    if mode == 'live' and r.get('mode') != 'live': return 1.0, None
    return float(r['x']), r['date']


def current_x(date, cfg=None):
    """x to size with on D: the row for D if it exists, else the last close before D; 1.0 unless mode is 'live'."""
    st = settings(cfg)
    if st['mode'] != 'live': return 1.0
    r = row_for(date)
    return float(r['x']) if r and r.get('mode') == 'live' else float(prev_x(date, 'live')[0])


_EXCL = None
def excluded():
    """review_settings vol_target.exclude_returns {SYM: [date, ...]}: daily returns (ending on that date) left out of the vol
    measures (Kilian 2026-11-30 'exclude the two shock days from nvda': NVDA 11-20 -14%, 11-23 +31.5%). Cached per process."""
    global _EXCL
    if _EXCL is None: _EXCL = {k: set(v) for k, v in (settings().get('exclude_returns') or {}).items()}
    return _EXCL


def realized_vol(weights, closes, date, n, excl=None):
    """Annualized realized vol of sum_i w_i r_i,t over the last n daily returns to D's close (population sd, as the
    backtest). closes: {SYM: {date: close}}. Names lacking a close on a day are left out of that day (weight at 0).
    excl {SYM: {date}} (default: excluded()): that name's return ending on that date is left out (weight 0 that day);
    a day on which every name is left out is dropped, so a single excluded name's own vol skips those days."""
    if excl is None: excl = excluded()
    w = {s: v for s, v in weights.items() if v != 0 and closes.get(s)}
    if not w: return 0.0, 0
    days = sorted({d for s in w for d in closes[s] if d <= date})
    days = [d for d in days if not all(d in excl.get(s, ()) for s in w)]  # whole day out only if every name is excluded
    days = days[-(n + 1):]
    r = []
    for a, b in zip(days[:-1], days[1:]):
        t = 0.0
        for s, v in w.items():
            c = closes[s]
            if b in excl.get(s, ()): continue
            if a in c and b in c and c[a] > 0: t += v * (c[b] / c[a] - 1)
        r.append(t)
    if len(r) < 2: return 0.0, len(r)
    m = sum(r) / len(r)
    return math.sqrt(max(sum((x - m) ** 2 for x in r) / len(r), 0.0) * 252), len(r)


def risk_scales(weights, closes, date, n, target):
    """Kilian 2026-11-30 'Cut by risk': per-name scales s_i = min(1, c / sigma_i) with c such that the book sum s_i w_i r_i
    has realized vol `target` over the last n returns (bisection; vol is monotone in c). Returns ({SYM: s}, c, {SYM: sigma})."""
    w = {s: v for s, v in weights.items() if v != 0 and closes.get(s)}
    sig = {s: realized_vol({s: 1.0}, closes, date, n)[0] for s in w}
    if not w or realized_vol(w, closes, date, n)[0] <= target: return {s: 1.0 for s in w}, None, sig
    lo, hi = 0.0, max(sig.values()) + 1.0
    for _ in range(60):
        c = (lo + hi) / 2
        v = realized_vol({s: v_ * min(1.0, c / sig[s]) if sig[s] > 0 else v_ for s, v_ in w.items()}, closes, date, n)[0]
        lo, hi = (c, hi) if v <= target else (lo, c)
    return {s: (min(1.0, lo / sig[s]) if sig[s] > 0 else 1.0) for s in w}, lo, sig


def name_scale(sym, row, closes=None, date=None, window=21):
    """The scale for SYM under a stored row: its own scale if the row has one, else min(1, c / its 21d vol) for a name the
    row did not size (a new buy), else the row's x (rows written before 2026-11-30 were pro rata). 1.0 when x is 1; x for
    every name when x is above 1 (2026-12-01 'up to 90%')."""
    if not row or float(row.get('x', 1.0)) == 1.0: return 1.0
    if float(row['x']) > 1.0: return float(row['x'])
    sc = row.get('scales') or {}
    if sym in sc: return float(sc[sym])
    if row.get('c') is not None and closes is not None:
        v = realized_vol({sym: 1.0}, {sym: closes}, date or row['date'], int(row.get('window') or window))[0]
        if v > 0: return min(1.0, float(row['c']) / v)
    return float(row['x'])


def row_in_force(date, cfg=None, live=None):
    """The live row sizing D: D's own row in a LIVE_QUOTES run (live None: read from the environment), else the last live
    close before D (a close run sizes pass 1 at the last close's x and scales, so a re-run of D gives the same result);
    None if none / not live."""
    st = settings(cfg)
    if st['mode'] != 'live': return None
    if live is None: live = bool(os.environ.get('LIVE_QUOTES'))
    r = row_for(date) if live else None
    if r and r.get('mode') == 'live': return r
    rows = [r for r in load().get('history', []) if r['date'] < date]
    if not rows: return None
    r = max(rows, key=lambda r: r['date'])
    return r if r.get('mode') == 'live' else None


def decide(date, vol, n_days, cfg=None, write=True, extra=None, scales=None):
    """Apply the step rule for close D and record it. Returns the row. scales: (risk_scales output) used when x moves;
    otherwise the previous row's scales are carried."""
    st = settings(cfg)
    binv = float((extra or {}).get('base_invested') or 0)
    xmax = max(1.0, float(st.get('invest_cap') or 0) / binv) if binv > 1e-9 and st.get('invest_cap') else 1.0
    x_raw = min(xmax, st['target'] / vol) if vol > 1e-9 else xmax
    xp, xp_date = prev_x(date, st['mode'])
    moved = abs(x_raw - xp) >= st['step']  # tol-ok: threshold the exposure moves only by a full step
    x = x_raw if moved else xp
    if x > 1.0 + 1e-12:
        reason = (f"book vol {vol:.1%} over the last {n_days} days is below the {st['target']:.0%} target: x = {x:.2f} from idle cash "
                  f"(at most {xmax:.2f}, {st.get('invest_cap', 0.9):.0%} invested)" + ("" if moved else f"; would be {x_raw:.2f}, less than {st['step']:.2f} from {xp:.2f}, so x stays"))
    elif x == 1.0:
        reason = f"book vol {vol:.1%} over the last {n_days} days is at or below the {st['target']:.0%} target: full sizing"
        if not moved and x_raw < 1: reason = f"book vol {vol:.1%} over the last {n_days} days would set x to {x_raw:.2f}, less than {st['step']:.2f} from {xp:.2f}: no change (full sizing)"
    elif moved:
        reason = f"book vol {vol:.1%} over the last {n_days} days, above the {st['target']:.0%} target: x = {st['target']:.0%} / {vol:.1%} = {x:.2f} (was {xp:.2f})"
    else:
        reason = f"book vol {vol:.1%} over the last {n_days} days would set x to {x_raw:.2f}, less than {st['step']:.2f} from {xp:.2f}: x stays {x:.2f}"
    row = dict(date=date, vol=round(vol, 4), n_days=n_days, x_raw=round(x_raw, 4), x_prev=round(xp, 4), x_prev_date=xp_date,
               x=round(x, 4), moved=bool(moved and x != xp), mode=st['mode'], target=st['target'], window=st['window'],
               step=st['step'], x_max=round(xmax, 4), reason=reason, **(extra or {}))
    if row['moved'] and scales is not None:
        row['scales'] = {k: round(v, 4) for k, v in scales[0].items()} if x < 1 - 1e-12 else {k: round(max(x, 1.0), 4) for k in scales[0]}
        row['c'] = round(scales[1], 5) if scales[1] is not None and x < 1 - 1e-12 else None
        row['name_vol'] = {k: round(v, 4) for k, v in scales[2].items()}
        row['cut'] = 'risk'
    elif not row['moved']:
        prev = next((r for r in load().get('history', []) if r['date'] == xp_date), None) if xp_date else None
        if prev and prev.get('scales') is not None and x != 1:
            row['scales'], row['c'], row['cut'] = prev['scales'], prev.get('c'), prev.get('cut', 'risk')
            row['scales_from'] = prev.get('scales_from') or prev['date']
        elif scales is not None and x < 1 - 1e-12:  # in-force step was pro rata (before 2026-11-30): convert at the target now
            row['scales'] = {k: round(v, 4) for k, v in scales[0].items()}; row['c'] = round(scales[1], 5) if scales[1] is not None else None
            row['name_vol'] = {k: round(v, 4) for k, v in scales[2].items()}; row['cut'] = 'risk'; row['scales_from'] = date
    if write:
        s = load(); h = [r for r in s.get('history', []) if r['date'] != date] + [row]
        s['history'] = sorted(h, key=lambda r: r['date'])
        s['note'] = __doc__.split('\n\n')[0]
        tmp = STATE + '.tmp'; json.dump(s, open(tmp, 'w'), indent=1); os.replace(tmp, STATE)
    return row


def set_buyback(date, totals):
    """Record on D's row the share counts a step up restores (Kilian 2026-11-24 card 'Buy back right away')."""
    st = load(); r = next((r for r in st.get('history', []) if r['date'] == date), None)
    if r is None: return
    r['buyback'] = {k: int(v) for k, v in totals.items()}
    tmp = STATE + '.tmp'; json.dump(st, open(tmp, 'w'), indent=1); os.replace(tmp, STATE)


def buyback_owed(date):
    """Buy-back share counts still in force on D: the last step's row (on or before D) if it was a step up. A later step
    (either way) replaces it. Returns ({SYM: total_after}, step date)."""
    rows = [r for r in load().get('history', []) if r['date'] <= date and r.get('moved') and r.get('mode') == 'live']
    if not rows: return {}, None
    r = max(rows, key=lambda r: r['date'])
    return (dict(r.get('buyback') or {}), r['date']) if r['x'] > r['x_prev'] else ({}, None)



def set_trimback(date, totals):
    """Record on D's row the share counts a step down (x falling, new x >= 1) sells back to: held x new / old, not below the
    new target (review.py; 2026-12-09 thread 'Stop the band blocking vol-target trims': risk trims never wait on the band)."""
    st = load(); r = next((r for r in st.get('history', []) if r['date'] == date), None)
    if r is None: return
    r['trimback'] = {k: int(v) for k, v in totals.items()}
    tmp = STATE + '.tmp'; json.dump(st, open(tmp, 'w'), indent=1); os.replace(tmp, STATE)


def trimback_owed(date):
    """Trim-back share counts still in force on D: the last step's row (on or before D) if it was a step down. A later step
    (either way) replaces it. Returns ({SYM: total_after}, step date)."""
    rows = [r for r in load().get('history', []) if r['date'] <= date and r.get('moved') and r.get('mode') == 'live']
    if not rows: return {}, None
    r = max(rows, key=lambda r: r['date'])
    return (dict(r.get('trimback') or {}), r['date']) if r['x'] < r['x_prev'] else ({}, None)

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'vol':
        sys.path.insert(0, HERE); import allocate as A
        D = sys.argv[2]; w = {a.split('=')[0]: float(a.split('=')[1]) for a in sys.argv[3:]}
        print(realized_vol(w, {s: A.closes(s) for s in w}, D, settings()['window']))
    else:
        for r in load().get('history', [])[-10:]: print(json.dumps(r))
