"""Last check on a build before Price Targets is published (Kilian 2026-11-05: rules in scripts, not text). It re-checks the
page's due trades against the rules that broke recently, whatever code path produced them:
  - Reg T (11-04/05): no 'now' sell, trim or swap-out of a name with a lot bought on the session or the one before (regt.py).
  - Buy gates (11-02/04): no 'now' add, new-name buy or swap-in without a driver model, or on research dated before the last print;
    (RULES 3, checked from 2026-11-30) no new-name buy or swap-in without its pitch memo and the memo's doc (memo_ok).
  - Tape hold (11-05): no 'now' add, new-name buy or swap-in in a name on a tape-triggered news hold (tape_hold.py).
  - AI cap (11-05 cards '50% of stocks, buys only'; ai_cap.py): no 'now' buy, add or swap-in of an AI name when AI names
    would end above the cap of the money in stocks after the due trades (held at the page's spot, due buys and sells applied).
  - Official close (11-04 MOD 94.44 vs 98.56): each held name's spot within 1% of D's official close in data/daily_SYM.csv.
  - Shared drivers (11-05 dc_mor): every name in driver_models/shared/*.json on the shared values.
  - Forecast lint (2026-11-09, VST FY2027 = guide midpoint x usual beat): no 'now' buy, add or swap-in on a research set that
    forecast_lint.py fails (a year at the guide / guide x beat with no guide_use declaration, a back-solved driver, a trend-only path;
    since 2026-11-17 a period carried forward from past periods, on rounds dated from forecast_lint.BUY_BLOCK_FROM) without a logged override.
  - position cap (2026-11-08): a due buy of a name not held may not take the names held above max_positions (8),
    unless it is a swap (count does not rise); never forces sells.
  - Universe (2026-11-16, universe.py): no due buy of a defense, financials or removed name.

    python3 rules_check.py D      prints {"ok": bool, "violations": [...], "flags": [...]}; exit 1 on any violation (do NOT publish).
    flags (size_flags): held names whose size no order can reach. They do not block; a session traces them before publishing.
nightly.py runs it after build_report and lists violations as errors; publish_check.py D refuses to publish while it fails."""
import csv, glob, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import same


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def close_on(s, D):
    for d in (os.path.join(HERE, 'data'), os.path.join(HERE, '..', 'portfolio', 'data')):
        try:
            for r in csv.DictReader(open(os.path.join(d, f'daily_{s}.csv'))):
                if r['date'] == D: return float(r['close'])
        except (OSError, ValueError, KeyError): pass


def memo_ok(s, ra, D):
    """RULES 3: a new-name buy needs a pitch memo from its research round or later (runs/R/SYM/memo.json, ra <= R <= D) and that
    memo's doc in data/memo_gdocs.json (same test as routines/pitch_assets_check.py memo_missing)."""
    mems = sorted(f.split('/')[-3] for f in glob.glob(os.path.join(HERE, 'runs', '*', s, 'memo.json')) if (ra or '') <= f.split('/')[-3] <= D)
    return bool(mems) and s in ((_j(os.path.join(HERE, 'data', 'memo_gdocs.json'), {}) or {}).get(mems[-1]) or {})


def check(D):
    import book, regt, last_print, shared_drivers
    from staged_dates import next_session
    session = next_session(D)  # a nightly build's levels are for the next session
    pos = {p['symbol']: p for p in book.load().get('positions') or [] if p.get('shares')}
    rev = {f.split('/')[-2]: _j(f, {}) for f in glob.glob(os.path.join(HERE, 'runs', D, '*', 'review.json'))}
    res = lambda s: _j(os.path.join(HERE, 'runs', D, s, 'result.json'), {}) or {}
    V = []
    buys, sells = {}, {}
    for s, r in rev.items():
        m = (r.get('decider') or {}).get('marginal') or {}
        for x in m.get('trim') or []:
            if x.get('now'): sells[s] = sells.get(s, 0) + x.get('shares', 0)
        for x in m.get('add') or []:
            if x.get('now'): buys[s] = buys.get(s, 0) + x.get('shares', 0)
    P = _j(os.path.join(HERE, 'runs', D, 'portfolio.json'), {}) or {}
    sw = (_j(os.path.join(HERE, 'runs', D, 'swap_test.json'), {}) or {}).get('swap') or {}
    # Kilian 2026-11-17 (the position cap (rules_check.py)): same cut as the page's next-share table. The swap winner takes a free slot first, then the
    # sizing's new names by dollars; a new name past the free slots waits (not due), so it is not a buy here. The page shows
    # the swap winner's shares when it is also a sizing new name, so that name is counted once.
    cap0 = int((_j(os.path.join(HERE, 'data', 'review_settings.json'), {}) or {}).get('max_positions') or 0)
    slots = (cap0 - len([s for s in pos if s != sw.get('sell')]) - (1 if sw.get('buy') and not sw.get('sell') else 0)) if cap0 else 10**9
    px0 = lambda s: (_j(os.path.join(HERE, 'runs', D, s, 'result.json'), {}) or {}).get('spot') or 0
    cut = []
    for s, n in sorted(((s, n) for s, n in (P.get('shares') or {}).items() if n and s not in pos and s != sw.get('buy')), key=lambda t: -t[1] * px0(t[0])):
        if slots <= 0: cut.append(s); continue
        slots -= 1; buys[s] = buys.get(s, 0) + n
    if cut: print(f'position cap {cap0}: new name(s) wait for a free slot (not due): {", ".join(cut)}', file=sys.stderr)
    if sw.get('buy'): buys[sw['buy']] = buys.get(sw['buy'], 0) + (sw.get('buy_shares') or 0)
    if sw.get('sell'): sells[sw['sell']] = sells.get(sw['sell'], 0) + (sw.get('sell_shares') or 0)
    for s, n in sorted(sells.items()):
        if s in pos:
            u = regt.sellable_from(pos[s].get('lots'), session)
            if u: V.append(dict(rule='reg-t', symbol=s, shares=n, why=f'sell due on {session} but {regt.reason(u)}'))
    if buys:
        lp = last_print.last_all(D, sorted(buys))
        import tape_hold, forecast_lint; tape = tape_hold.active(session)
        import universe
        for s, n in sorted(buys.items()):
            if n and universe.reason(s): V.append(dict(rule='universe', symbol=s, shares=n, why=universe.reason(s)))
            ra = (rev.get(s) or {}).get('research_as_of') or res(s).get('research_as_of')
            if s in tape: V.append(dict(rule='tape-hold', symbol=s, shares=n, why=tape[s]['why']))
            lf = forecast_lint.round_fail(ra, s, for_buys=True) if ra else []
            if lf: V.append(dict(rule='forecast-lint', symbol=s, shares=n, why=f"research {ra}: {len(lf)} forecast-lint hit(s): set to the guide, back-solved, trend-only or carried forward ({'; '.join(sorted({x['where'] for x in lf}))[:300]})"))
            import consensus_gap  # Kilian 2026-11-24: rounds dated from consensus_gap.BUY_BLOCK_FROM
            cg = consensus_gap.round_fail(ra, s, for_buys=True) if ra else []
            if cg: V.append(dict(rule='consensus-gap', symbol=s, shares=n, why=f"research {ra}: {len(cg)} consensus hit(s): missing Street row or >5% gap with no outside explanation ({'; '.join(sorted({x['where'] for x in cg}))[:300]})"))
            if not last_print.driver_model(s, ra): V.append(dict(rule='no-buy-without-driver-model', symbol=s, shares=n, why=f'research {ra} has no driver model'))
            elif s not in pos and not memo_ok(s, ra, D):  # RULES 3 (Kilian 2026-11-02 "im not buying anything without one + a memo")
                V.append(dict(rule='no-buy-without-memo', symbol=s, shares=n, why=f'no pitch memo (runs/R/{s}/memo.json with R from research {ra} to {D}) '
                              'with its doc in data/memo_gdocs.json; write it (REFRESH 2b, 2c; routines/pitch_assets_check.py lists it)'))
            elif not lp.get(s): V.append(dict(rule='research-after-print', symbol=s, shares=n, why='last print unknown'))
            elif ra < lp[s]: V.append(dict(rule='research-after-print', symbol=s, shares=n, why=f'research {ra} is before the {lp[s]} print'))
    if buys:  # Kilian 2026-11-08 15:41Z position cap: no new name opens while held names (after due sells) are at or above
        # max_positions; a swap (one out, one in) is fine even above the cap; never forces a sale
        cap_n = int((_j(os.path.join(HERE, 'data', 'review_settings.json'), {}) or {}).get('max_positions') or 0)
        new_ = sorted(s for s, n in buys.items() if n and s not in pos)
        left = {s for s, p_ in pos.items() if p_['shares'] - sells.get(s, 0) > 0}
        after = len(left) + len(new_)
        if cap_n and new_ and after > cap_n and after > len(pos):
            for s in new_: V.append(dict(rule='position-cap', symbol=s, shares=buys[s], why=f'{len(left)} names held after due sells, cap {cap_n}: no new name until below the cap (swaps OK)'))
    if buys:  # AI cap (Kilian 2026-11-05 cards): due AI buys may not leave AI names above the cap of the money in stocks
        import ai_cap
        AIC = ai_cap.load(); cap_ = float(AIC['cap']); syms_ = sorted(set(pos) | set(buys))
        mem = (ai_cap.read(D) or {}).get('members') or {}
        if any(s not in mem for s in syms_):
            try: import riskcal; RM_ = riskcal.load(D, syms_)
            except Exception: RM_ = None
            mem = dict(mem, **ai_cap.members(syms_, RM_, AIC))
        px_ = lambda s: (rev.get(s) or {}).get('spot') or res(s).get('spot') or 0
        aft = {s: (pos[s]['shares'] if s in pos else 0) * px_(s) for s in syms_}
        for s, n in buys.items(): aft[s] = aft.get(s, 0) + n * px_(s)
        for s, n in sells.items():
            if s in aft: aft[s] = max(aft[s] - n * px_(s), 0)
        A_, T_, sh_ = ai_cap.share(aft, mem)
        ai_buys = {s: n for s, n in buys.items() if s in mem and n}
        if ai_buys and sh_ is not None and sh_ > cap_ + 0.005:  # half a point of slack for rounding between spot sources
            for s, n in sorted(ai_buys.items()):
                V.append(dict(rule='ai-cap', symbol=s, shares=n, why=f'AI names {sh_:.1%} of stocks after the due trades, cap {cap_:.0%} ({mem[s]})'))
    for s in sorted(pos):
        sp, oc = (rev.get(s) or {}).get('spot') or res(s).get('spot'), close_on(s, D)
        if sp and oc and same.printed(sp, 2) != same.printed(oc, 2):  # the page spot IS the official close, both quoted in cents (RULES 54; feeds store 297.27 as 297.26999)
            V.append(dict(rule='official-close', symbol=s, why=f'page spot {sp} vs official close {oc} on {D} ({sp / oc - 1:+.1%})'))
    for p in shared_drivers.check(D) if D >= min((x.get('as_of') or '') for x in shared_drivers.specs().values()) else []:
        V.append(dict(rule='shared-driver', symbol=p['symbol'], why=f"{p['driver']}: {p['problem']}"))
    return V


def size_flags(D):
    """Kilian 2026-12-23 ('issues like this are stuff you need to notice immediately, not me randomly'): held names whose risk-parity
    size no order reaches at any price review.py scans (decider.marginal.at_last), with what stops it. A name swapped out today is skipped."""
    out = []; sw = (_j(os.path.join(HERE, 'runs', D, 'swap_test.json'), {}) or {}).get('swap') or {}
    for f in sorted(glob.glob(os.path.join(HERE, 'runs', D, '*', 'review.json'))):
        s = f.split('/')[-2]
        if s != sw.get('sell'): out += _size_flag(s, (_j(f, {}) or {}).get('decider'))
    return out


def page_sizes(data, selling=()):
    """What a version of the page says about each size: {symbol: a flag as in size_flags (no order reaches it), 'reached', or 'selling'}, so a
    price update (live/patch.py) is checked and not only the nightly's files (2026-12-23: Nvidia's size was out of reach on a price update
    only). data: the page's results, a price update already applied; selling: names that version sells in full (a swap), which are not judged.
    A name with no at_last (not held, or not sized) is absent."""
    dec = lambda r: r.get('decider') or (r.get('review') or {}).get('decider') or {}  # the page's own fallback (report_template.html nextShareTable)
    F = {r['symbol']: _size_flag(r['symbol'], dec(r)) for r in data['results'] if (dec(r).get('marginal') or {}).get('at_last')}
    return {s: 'selling' if s in selling else x[0] if x else 'reached' for s, x in F.items()}


def _size_flag(s, decider):
    L = ((decider or {}).get('marginal') or {}).get('at_last') or {}
    if not L.get('unreachable'): return []
    x = L.get('without_penalty')
    why = f"the trading penalty blocks it (without it: {L['side']} {x['shares']} at {x['price']})" if x else 'cause not known: no price within 60% allows it even without the trading penalty'
    return [dict(rule='size-out-of-reach', symbol=s, why=f"size {L['size']:g} sh, orders stop at {L['reach']}, {why}")]


if __name__ == '__main__':
    if len(sys.argv) < 2: print(__doc__); sys.exit(1)
    v = check(sys.argv[1]); print(json.dumps(dict(ok=not v, violations=v, flags=size_flags(sys.argv[1])), indent=1)); sys.exit(1 if v else 0)
