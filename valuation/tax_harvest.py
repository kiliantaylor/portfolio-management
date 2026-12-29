"""Tax-loss harvest by swap (tax-loss harvest (tax_harvest.py); Kilian 2026-12-01 05:30Z card 'Harvest by swap (build later)', thread 'Backtest
tax-loss harvesting for stops'; evidence audit/tax_harvest_1201/report.md, commit 1f12ccd: vs the live book, tax version B
+1.02 pt/yr (t 4.0), C +0.06 (t 1.5)).

The rule
  Harvest  A held lot below its cost is sold on its harvest day: the last NYSE session at least lead_days (7) calendar days
           before its one-year date (hold_from + 365 days, the last short-term day; book.live counts a lot long-term once it
           is held more than 365 days), so the loss is short-term. hold_from is the lot's carried holding start (a washed
           replacement share keeps the sold share's start). The sale is the whole position, in one order, not paced: FIFO
           (book.live) cannot sell a later lot alone, and any share left behind that was bought in the 30 days before the
           sale would wash the loss. It fires only while the whole sale is a net loss, i.e. the price is below both the
           lot's cost and the position's average cost (else selling would realize a net gain, not harvest a loss). Due from
           the harvest day through the one-year date, so a missed day is caught up while the loss is still short-term.
  Swap     The money goes into a covered name with a driver model (RULES 3) through the swap test (swap_test.py): the
           harvested name is the swapped-out holding (one for one, so the 8-name cap holds), and the best eligible
           candidate is bought if it beats leaving the money in the book without the harvested name.
  Wash     No buy of the name (new buy, add, vol-target resize or buy-back, swap-in) from wash_days (30) before its harvest
           day until wash_days after the sale (IRC 1091: a purchase of the same stock within 30 days before or after a loss
           sale disallows the loss). Before the sale the block applies while the lot is below cost at the current price.
           A buy evaluated on a day is blocked when that day or the next session is inside a window (a nightly run's trades
           go to the next session).

Settings: data/review_settings.json tax.harvest {on, lead_days, wash_days}. Off when taxes are ignored or the account is
not taxable. Read by review.py (exits and add/buy-back blocks), allocate.py (new-buy gate tax_harvest_block),
swap_test.py (harvested name swapped out; blocked names are no swap-in) and the nightly audit (check()).

  python3 tax_harvest.py [DATE]      the book's harvest schedule and open blocks as JSON
"""
import home_guard; home_guard.check(__file__)  # RULES 37: no sizing run from a copy of the project folder (dry runs: sizing_dry.py)
import datetime as dt, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
SETTINGS = os.path.join(HERE, 'data', 'review_settings.json')


def settings(cfg=None):
    cfg = cfg if cfg is not None else json.load(open(SETTINGS))
    t = cfg.get('tax') or {}; h = t.get('harvest')
    if not isinstance(h, dict): raise KeyError('data/review_settings.json tax.harvest is missing (tax-loss harvest (tax_harvest.py))')
    on = bool(h.get('on')) and not t.get('ignore_taxes') and t.get('account', 'taxable') == 'taxable'
    return dict(on=on, lead_days=int(h['lead_days']), wash_days=int(h['wash_days']))


def _d(x):
    return x if isinstance(x, dt.date) else dt.date.fromisoformat(str(x)[:10])


def _holidays():
    try:
        from staged_dates import HOLIDAYS
        return {str(x)[:10] for x in HOLIDAYS} if isinstance(HOLIDAYS, (set, list, tuple, frozenset)) else set()
    except Exception: return set()


def is_session(d):
    d = _d(d); return d.weekday() < 5 and d.isoformat() not in _holidays()


def _step(d, k):  # move day by day (k = +1 / -1) to a session; bounded: never more than 10 days (weekday fallback)
    d0 = d
    for _ in range(10):
        if is_session(d): return d
        d += dt.timedelta(days=k)
    d = d0
    while d.weekday() >= 5: d += dt.timedelta(days=k)
    return d


def next_session(d):
    d = _d(d)
    if d >= dt.date.max - dt.timedelta(days=30): return d  # a sentinel far date: no overflow
    return _step(d + dt.timedelta(days=1), 1)


def one_year(hold_from):
    """The last short-term day: book.live counts a sale long-term when held more than 365 days."""
    return _d(hold_from) + dt.timedelta(days=365)


def harvest_day(hold_from, lead_days):
    """The last NYSE session at least lead_days calendar days before the one-year date."""
    return _step(one_year(hold_from) - dt.timedelta(days=lead_days), -1)


def position_test(p, price, day, st):
    """The harvest test for one holding (book.load() position) at `price` on `day`: None, or the earliest qualifying lot with
    status 'due' (harvest day <= day <= one-year date), 'pre' (inside the wash_days before the harvest day) or 'later'."""
    day = _d(day); n = p.get('shares') or 0; basis = p.get('cost_basis')
    if not n or price is None or basis is None or price * n >= basis: return None  # selling everything must be a net loss
    best = None
    for l in p.get('lots') or []:
        hf = l.get('hold_from') or l['date']; oy = one_year(hf)
        if day > oy or price >= l['price']: continue  # already long-term, or this lot is not at a loss
        hd = harvest_day(hf, st['lead_days'])
        if best is None or hd < best['harvest_day']:
            best = dict(lot_date=l['date'], hold_from=hf, lot_shares=l['shares'], lot_cost=round(l['price'], 4), harvest_day=hd, one_year=oy)
    if best is None: return None
    hd, oy = best['harvest_day'], best['one_year']
    status = 'due' if hd <= day <= oy else 'pre' if hd - dt.timedelta(days=st['wash_days']) <= day < hd else 'later'
    below = min(best['lot_cost'], basis / n)
    return dict(best, harvest_day=hd.isoformat(), one_year=oy.isoformat(), status=status, shares=n, price=round(price, 4),
                below=round(below, 4), loss=round(price * n - basis, 2), cost_basis=round(basis, 2))


def schedule(day, positions, prices=None, cfg=None):
    """{sym: position_test(...)} for every holding with a lot below cost that is still short-term (any status)."""
    st = settings(cfg)
    if not st['on']: return {}
    prices = prices or {}; out = {}
    for p in positions:
        s = p['symbol']; P = prices.get(s, p.get('price'))
        t = position_test(p, P, day, st)
        if t: out[s] = t
    return out


def due(day, positions, prices=None, cfg=None):
    """Holdings whose harvest is due on `day` (the session the trade executes in), with the page reason."""
    out = {}
    for s, t in schedule(day, positions, prices, cfg).items():
        if t['status'] != 'due': continue
        t['why'] = (f"tax-loss harvest (tax-loss harvest (tax_harvest.py)): the {t['hold_from']} lot ({t['lot_shares']:g} sh at {t['lot_cost']:.2f}) turns long-term after "
                    f"{t['one_year']}; selling all {t['shares']:g} sh now books a {-t['loss']:,.2f} short-term loss, and the money goes to a covered "
                    f"name with a driver model (swap test). No buy of {s} until 30 days after the sale (wash sale)")
        out[s] = t
    return out


def post_blocks(day, realized, cfg=None):
    """{sym: dict(sale_date, until, loss)} for harvest sales (a loss sale of a lot inside its harvest window, from book.live
    realized rows, which carry hold_from) whose wash window (sale + wash_days) is still open on `day`."""
    st = settings(cfg); day = _d(day); out = {}
    if not st['on']: return out
    for r in realized or []:
        g = r.get('gain_before_wash', r.get('gain'))
        if g is None or g >= 0 or not r.get('hold_from'): continue
        sd = _d(r['date'])
        if not (harvest_day(r['hold_from'], st['lead_days']) <= sd <= one_year(r['hold_from'])): continue
        until = sd + dt.timedelta(days=st['wash_days'])
        if day > until: continue
        x = out.setdefault(r['symbol'], dict(sale_date=sd.isoformat(), until=until.isoformat(), loss=0.0))
        x['loss'] = round(x['loss'] + g, 2)
        if until.isoformat() > x['until']: x.update(sale_date=sd.isoformat(), until=until.isoformat())
    return out


def blocks(day, H, prices=None, cfg=None):
    """{sym: dict(kind, until, why)}: names no buy may touch when evaluated on `day` (that day or the next session inside a
    window). kind 'pre' (held, harvest within wash_days), 'due' (being harvested) or 'post' (sold, wash window open).
    H: book.load() (positions, and realized in live mode)."""
    if not settings(cfg)['on']: return {}
    out = {}
    for d in (_d(day), next_session(day)):
        for s, t in schedule(d, H.get('positions') or [], prices, cfg).items():
            if t['status'] in ('pre', 'due') and s not in out:
                out[s] = dict(kind=t['status'], until=t['harvest_day'] if t['status'] == 'pre' else t['one_year'], harvest_day=t['harvest_day'],
                              why=f"no buy: {s}'s {t['hold_from']} lot is below cost and is harvested on {t['harvest_day']}; a buy within 30 days before the sale washes the loss (tax-loss harvest (tax_harvest.py))")
        for s, b in post_blocks(d, H.get('realized'), cfg).items():
            if s not in out or out[s]['kind'] != 'post':
                out[s] = dict(kind='post', until=b['until'], sale_date=b['sale_date'],
                              why=f"no buy until after {b['until']}: {s} was sold for a tax-loss harvest on {b['sale_date']}; a buy within 30 days washes the loss (tax-loss harvest (tax_harvest.py))")
    return out


def check(day=None):
    """Nightly audit / tax-loss harvest (tax_harvest.py) check: the settings are readable, and no buy in today's plan or the live swap touches a blocked
    name. Returns dict(ok, problems, schedule, blocks)."""
    import book
    day = day or dt.date.today().isoformat(); P = []
    try: st = settings()
    except Exception as e: return dict(ok=False, problems=[f'tax.harvest settings: {e}'])
    H = book.load(); B = blocks(day, H) if st['on'] else {}
    runs = sorted(d for d in os.listdir(os.path.join(HERE, 'runs')) if d[:2] == '20' and os.path.exists(os.path.join(HERE, 'runs', d, 'review_summary.json')))
    if runs:
        D = runs[-1]
        try: rs = json.load(open(os.path.join(HERE, 'runs', D, 'review_summary.json')))
        except Exception: rs = {}
        th = rs.get('tax_harvest')
        if st['on'] and B and th is None and D >= '2026-12-01': P.append(f'{D}: review_summary.json has no tax_harvest block record (review.py did not apply tax-loss harvest (tax_harvest.py))')
        for s, k in ((th or {}).get('buys_in_block') or {}).items(): P.append(f'{D}: review buys {k} {s} inside its wash-sale block')
        try: sw = (json.load(open(os.path.join(HERE, 'runs', D, 'swap_test.json'))).get('swap') or {})
        except Exception: sw = {}
        if sw.get('buy') in B: P.append(f"{D}: the swap buys {sw['buy']} inside its wash-sale block")
        for f in __import__('glob').glob(os.path.join(HERE, 'runs', D, '*', 'allocation.json')):
            s = f.split(os.sep)[-2]
            try: a = json.load(open(f))
            except Exception: continue
            if a.get('shares') and s in B: P.append(f'{D}: allocate buys {a["shares"]} {s} inside its wash-sale block')
    return dict(ok=not P, problems=P, on=st['on'], schedule={s: {k: t[k] for k in ('status', 'harvest_day', 'one_year', 'hold_from', 'below', 'loss')}
                                                         for s, t in schedule(day, H.get('positions') or []).items()}, blocks=B)


if __name__ == '__main__':
    sys.path.insert(0, HERE)
    r = check(sys.argv[1] if len(sys.argv) > 1 else None)
    print(json.dumps(r, indent=1)); sys.exit(0 if r['ok'] else 1)
