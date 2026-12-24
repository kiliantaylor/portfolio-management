"""Held-name target for a swap-in (Kilian 2026-11-25 card 'Swap buys the full target'; "is there any reason to not size at
full immediately ... i mean generally"). Before this, swap_test.py bought the incoming name at its own best book-Sharpe share
count (beats_check.py swap_full), and review.py then sized the same name at its max-Sharpe held-name target the next day, so
the page topped up after every swap (INTC 11-24: bought 16, held-name target 25).

targets(D, pairs, quotes) runs review.py's own sizing (main(..., PROBE_BOOK=...)) on the book as it would stand after each
trade: the held name sold (all shares, at its price) and the incoming name held at 1 share bought at its price, cash moved
to match; with sell None it is a plain buy from cash (a slot free). review.py returns its held-name targets at the x in force
(vol_target.current_x), with the AI cap, the stop budget / ceiling / supervisor caps and the cash reserve and tenth-name slot
already applied as it applies them to every held name; nothing is written. One share is the placeholder because the target
does not depend on what is held below it (review.py's B comes from the add band, the same from any holding under target).

    python3 swap_size.py D BUY [SELL]       -> prints the target (shares, unrounded) and x
joint_targets(D, {sym: price}) does the same for several new names bought from cash together (allocate.py, 2026-11-30).
"""
import contextlib, copy, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))


def hypo_book(H, buy, P, sell=None, P_sell=None, session=None):
    """The book after selling all of `sell` at P_sell (if given) and buying 1 share of `buy` at P."""
    H = copy.deepcopy(H); cash = float(H.get('cash_in_account') or 0)
    if sell:
        p = next(p for p in H['positions'] if p['symbol'] == sell)
        cash += p['shares'] * P_sell
        H['positions'] = [q for q in H['positions'] if q['symbol'] != sell]
    d = session or ''
    H['positions'].append(dict(symbol=buy, shares=1, cost_basis=float(P), lots=[dict(date=d, shares=1, price=float(P), free=1, hold_from=d)],
                               price=float(P), first_bought=d, hold_from=d))
    H['cash_in_account'] = cash - P
    return H


def targets(D, pairs, prices, session=None, live=False):
    """pairs: [(buy, sell or None)]; prices: {sym: price} for every buy and sell. Returns {(buy, sell): dict(shares, x) or
    dict(error)}. live=True runs review.py's LIVE_QUOTES repricing (the live job), as the live review does."""
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import book, review
    H0 = book.load(); out = {}
    env0 = os.environ.get('LIVE_QUOTES')
    if live: os.environ['LIVE_QUOTES'] = '1'
    try:
        for buy, sell in pairs:
            try:
                Hx = hypo_book(H0, buy, prices[buy], sell, prices.get(sell) if sell else None, session or D)
                with contextlib.redirect_stdout(sys.stderr): r = review.main(D, PROBE_BOOK=Hx)
                if not r: out[(buy, sell)] = dict(error='review.py is not in max_sharpe sizing'); continue
                out[(buy, sell)] = dict(shares=round(r['target_shares'][buy], 4), x=r['x'],
                                        ai_cap_cut=buy in (r.get('ai_cap_targets') or {}), cap_weight=round(r['cap_weight'][buy], 4),
                                        target_weight=round(r['target_weight'][buy], 4))
            except Exception as e:
                out[(buy, sell)] = dict(error=f'{type(e).__name__}: {e}'[:300])
    finally:
        if live:
            if env0 is None: os.environ.pop('LIVE_QUOTES', None)
            else: os.environ['LIVE_QUOTES'] = env0
    return out


def joint_targets(D, buys, session=None):
    """New names bought from cash together (allocate.py, Kilian 2026-11-25 card 'Swap buys the full target': "is there any
    reason to not size at full immediately ... i mean generally"; audit 2026-11-30). buys: {sym: price}. Every name is put in
    the book at 1 share at its price (cash moved to match), no other new buy (PROBE_ALLOC={}), and review.py's sizing gives
    each its held-name target at the x in force, as targets() does for one. Returns dict(shares={sym: unrounded}, x, ...) or
    dict(error)."""
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import book, review
    try:
        Hx = book.load()
        for b, P in buys.items(): Hx = hypo_book(Hx, b, P, session=session or D)
        with contextlib.redirect_stdout(sys.stderr): r = review.main(D, PROBE_BOOK=Hx, PROBE_ALLOC={})
        if not r: return dict(error='review.py is not in max_sharpe sizing')
        return dict(shares={b: round(r['target_shares'][b], 4) for b in buys}, x=r['x'],
                    target_weight={b: round(r['target_weight'][b], 4) for b in buys}, cap_weight={b: round(r['cap_weight'][b], 4) for b in buys},
                    ai_cap_cut=[b for b in buys if b in (r.get('ai_cap_targets') or {})])
    except Exception as e:
        return dict(error=f'{type(e).__name__}: {e}'[:300])


if __name__ == '__main__':
    os.chdir(HERE); sys.path.insert(0, HERE)
    import fscache; fscache.install()
    D, buy = sys.argv[1], sys.argv[2]; sell = sys.argv[3] if len(sys.argv) > 3 else None
    spot = lambda s: json.load(open(f'{HERE}/runs/{D}/{s}/result.json'))['spot']
    px = {buy: spot(buy), **({sell: spot(sell)} if sell else {})}
    print(json.dumps({f'{buy}<-{sell}': v for (b, s_), v in targets(D, [(buy, sell)], px).items()}, indent=1))
