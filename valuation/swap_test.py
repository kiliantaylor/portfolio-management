"""Whole-book swap test, shared by the nightly and the live job (Kilian 2026-11-02: "why the swap doesn't just go there",
the trim/hold/add table). Same rules at the close (nightly, step 3b2s, right after review.py) and at live prices
(live/swaps.py, every live run), so both give the same answer on the same prices.

    python3 swap_test.py D [--out PATH]      -> runs/D/swap_test.json (the page's DATA.swap_test)

Candidates: unheld names with citation-audited research (result.json citation_gate 'clean') dated on or after their last
earnings report (last_print.py: earnings_miss.json dates, a passed next-report date, SEC 8-K 2.02), priced at or below their Entry below,
(target + a year of dividends) / (1 + rf + beta premium). Nightly: the close and the close mark. Live: the live price
and the mark live/remark.py re-made on a fresh option chain.
Score: market_color/beats_check.py, the whole-book utility test (Kilian 2026-11-30: allocate.fast_U, market value, cash at 4%, gamma*; allocate.py's own code up to its test; the
name cap, 15% name cap and stop budget bound the shares). Each holding is tried against its full planned position: sell
it and drop its planned add, put the money into the candidate, keep every other planned add; the best is kept.
Size (Kilian 2026-11-25 card 'Swap buys the full target'): the candidate buys its held-name target in one order, the
target review.py would give it on the book after the trade (swap_size.py), cut only by the stop budget / caps and the
cash, and the swap is scored at that size; a pair whose target can't be worked out is not scored (held_targets error).
SWAP_OUT_HOLDS keeps a holding out of the pool until the day after its next print. Planned adds on an expected-miss or
big-miss hold, priced above their Entry below (2026-11-16), or staged for a later date, are left out of the comparison
(they cannot be bought today).
Winner: the trade's whole-book utility beats doing the planned adds instead; a swap (10-name cap full) must also beat them by MIN_EDGE book
Sharpe at market value; with a slot free, the plain buy (the adds' dollars, nothing sold) needs only the utility gain. The best winner goes into the next-share table as the trade to make
(report_template.html nextShareTable); trades happen in regular market hours only."""
import home_guard; home_guard.check(__file__)  # RULES 37: no sizing run from a copy of the project folder (dry runs: sizing_dry.py)
import contextlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
# Kilian 2026-10-30 19:55Z: "our thesis on nflx has not played out yet in one direction or another so i'd like to wait and see on
# that before liquidating the position (especially for a loss)". Held out until the day after its next print (data/earnings_miss.json
# next_report; while that date is unknown the hold stands). Remove the entry to lift it. Not a ban: it lifts on its own.
# 2026-11-02 (Kilian card 'Require +0.01 book Sharpe'): a swap sells a whole position, so it must beat
# doing the planned adds by at least this much book Sharpe; set 0 for any edge
MIN_EDGE = 0.0  # 2026-11-30 Kilian card 'lambda = 3.5%': the 0.01 bar is dropped; the turnover penalty in allocate.fast_U decides
# Kilian 2026-11-30 card 'Hold swaps, test churn first' (math audit thread): the test reversed a sale 3 sessions old (AVGO sold
# 11-24, buy back / sell CRDO 11-27) on a +0.0011 utility edge. Swaps are scored and shown but none is put in the table until the
# churn test reports and Kilian picks a rule. Set to None to lift.
SWAPS_HELD = None  # lifted 2026-11-30: Kilian card 'lambda = 3.5%' (turnover penalty replaces the hold)
SWAP_OUT_HOLDS = {'NFLX': "thesis not played out yet; Kilian waits for its next print"}


def _j(p):
    return json.load(open(p))


def entry_below(D, s, r=None):
    import divs
    r = r or _j(f'{HERE}/runs/{D}/{s}/result.json'); pr = _j(f'{HERE}/priors/{D}/{s}.json')
    return (r['target'] + divs.dps(s)) / (1 + pr['rf'] + pr['premium'])


def eligible(D, s, r, em, held):
    """Unheld, citation-audited research dated on or after the last print (Kilian 2026-10-30 19:40Z)."""
    if s in held or not os.path.exists(f'{HERE}/priors/{D}/{s}.json'): return None
    import last_print; last = last_print.last(D, s, em)  # 2026-11-04: earnings_miss last_report_date alone was stale for unheld names (MTRN)
    if (r.get('citation_gate') or {}).get('status') != 'clean' or not last or (r.get('research_as_of') or '') < last: return None
    if not last_print.driver_model(s, r.get('research_as_of')): return None  # Kilian 2026-11-04: no swap-in without a driver model
    import tape_hold
    if s in tape_hold.active(D): return None  # Kilian 2026-11-05: no swap-in while a tape-triggered news hold is open on the name
    return last


def full_exits(D, held):
    """Held names whose review today sells every share (runs/D/SYM/review.json trade_shares = -shares): {sym: reason}."""
    out = {}
    for h in held:
        try: rv = _j(f'{HERE}/runs/{D}/{h}/review.json')
        except Exception: continue
        if rv.get('shares') and (rv.get('trade_shares') or 0) <= -rv['shares']: out[h] = rv.get('reason') or rv.get('action')
    return out


def held_names():
    import book
    return sorted(p['symbol'] for p in book.load()['positions'] if p.get('shares'))


def close_candidates(D):
    """Nightly: the same filter live/remark.py uses, on the close and the close mark (already fresh, so remarked=True)."""
    import glob
    held, em, cands = set(held_names()), _j(f'{HERE}/data/earnings_miss.json'), {}
    for f in sorted(glob.glob(f'{HERE}/runs/{D}/*/result.json')):
        s = f.split('/')[-2]
        try: r = _j(f)
        except Exception: continue
        last = eligible(D, s, r, em, held)
        if not last or not r.get('spot') or not r.get('target'): continue
        E = entry_below(D, s, r)
        if r['spot'] <= E: cands[s] = dict(price=r['spot'], entry_below_close=round(E, 2), target_close=r['target'],
                                           research=r.get('research_as_of'), last_report=last, remarked=True)
    return cands


def run(D, cands, quotes=None, session=None):
    """cands: {sym: {price, entry_below_close, target_close, research, last_report, remarked}} (live/remark.py or
    close_candidates). quotes: live quotes {sym: {price}} or None at the close. session: the trading date the trades are for."""
    quotes, session = quotes or {}, session or D
    held = held_names()
    import last_print  # 2026-11-04: the same gates on every caller (the live job's own filter in live/remark.py may lag)
    em0 = _j(f'{HERE}/data/earnings_miss.json')
    def _ok(s):
        r = _j(f'{HERE}/runs/{D}/{s}/result.json'); lp = last_print.last(D, s, em0)
        return last_print.driver_model(s, r.get('research_as_of')) and lp and (r.get('research_as_of') or '') >= lp
    import tape_hold; TAPE = tape_hold.active(session)  # Kilian 2026-11-05: no swap-in during a tape-triggered news hold
    cands = {s: c for s, c in cands.items() if _ok(s) and s not in TAPE}
    import universe  # 2026-11-24 (KEYS dropped, Kilian): a defense, financials or removed name is never a swap-in (rule 20)
    cands = {s: c for s, c in cands.items() if not universe.reason(s)}
    cands = {s: c for s, c in cands.items() if not last_print.awaiting_driver_model(s)}  # Kilian 2026-11-30: BE, TT not a buy candidate until he okays a driver model
    # tax-loss harvest (tax_harvest.py) tax-loss harvest by swap (tax_harvest.py): a name inside a harvest's wash-sale window is no swap-in; a holding
    # whose harvest is due is the swapped-out side (sold whatever the test says, by review.py)
    import book as _bk, tax_harvest
    _H = _bk.load(); _px = {s_: (quotes.get(s_) or {}).get('price') for s_ in held}; _px = {k: v for k, v in _px.items() if v}
    from staged_dates import next_session as _ns
    HB = tax_harvest.blocks(session, _H, _px); HV = tax_harvest.due(session if quotes else _ns(D), _H['positions'], _px)
    cands = {s: c for s, c in cands.items() if s not in HB}
    cap = _j(f'{HERE}/data/review_settings.json').get('max_positions')
    rows, passed = {}, []
    for s, c in sorted(cands.items()):
        r = _j(f'{HERE}/runs/{D}/{s}/result.json')
        P = (quotes.get(s) or {}).get('price') or c['price']
        E = entry_below(D, s, r)
        rows[s] = dict(c, price=P, spot=r['spot'], target=r['target'], entry_below=round(E, 2), floor_ok=P <= E)
        if P <= E and rows[s]['remarked']: passed.append(s)
    out = dict(as_of=D, session=session, slot_free=bool(cap) and len(held) < cap, checked=rows, winners=[], swap=None)
    if HB: out['tax_harvest_blocks'] = HB
    if HV: out['tax_harvest'] = {h: {k: v[k] for k in ('hold_from', 'harvest_day', 'one_year', 'below', 'loss', 'why')} for h, v in HV.items()}
    if not passed: return out
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'market_color'))
    import beats_check, earnings_miss, expected_miss
    em = _j(f'{HERE}/data/earnings_miss.json')
    def hold_on(h):
        nx = ((em.get(h) or {}).get('next_report') or {}).get('date')
        return h in SWAP_OUT_HOLDS and not (nx and session > nx)
    out['swap_holds'] = {h: SWAP_OUT_HOLDS[h] for h in held if hold_on(h)}
    # Kilian 2026-11-04/05 Reg T: a name with a lot bought this session or the one before can't be sold (swapped out)
    # until its cash settles (regt.py); a nightly run (no quotes) checks the next session
    import book, regt
    from staged_dates import next_session
    chk = session if quotes else next_session(D)
    for p_ in book.load()['positions']:
        u = regt.sellable_from(p_.get('lots'), chk) if p_['symbol'] in held else None
        if u: out['swap_holds'][p_['symbol']] = regt.reason(u)
    out['add_blocks'] = sorted((set(expected_miss.blocks(session)) | set(earnings_miss.blocks(session)) | set(TAPE) | set(HB)) & set(held))
    # Kilian 2026-11-16 card 'Book the fix' (thread 'Find why NFLX adds aren't suggested'): a held name priced above its Entry
    # below can't be added to today (review.py bar_ok, Kilian 2026-10-22 cards), so its add is not one of the planned adds a
    # candidate is compared with (before this, NFLX +29 at $62.15 sat in the comparison while its Entry below was $61.33)
    out['entry_floor_blocks'] = {}
    for h in held:
        try:
            rh = _j(f'{HERE}/runs/{D}/{h}/result.json'); Eh = entry_below(D, h, rh)
        except Exception: continue
        Ph = (quotes.get(h) or {}).get('price') or rh.get('spot')
        if Ph and Ph > Eh: out['entry_floor_blocks'][h] = dict(price=round(Ph, 2), entry_below=round(Eh, 2))
    out['add_blocks'] = sorted(set(out['add_blocks']) | set(out['entry_floor_blocks']))
    # 2026-11-25: a held name on the daily news check's material hold (review.py: adds wait until the agents re-research) can't
    # be added to today either, so its add leaves the comparison too (NVDA's 5-share add sat in it while the page held it)
    out['news_holds'] = []
    for h in held:
        try:
            nw = _j(f'{HERE}/runs/{D}/{h}/news.json'); rh = _j(f'{HERE}/runs/{D}/{h}/result.json')
        except Exception: continue
        if nw.get('verdict') == 'material' and (rh.get('research_as_of') or '') < D: out['news_holds'].append(h)
    out['add_blocks'] = sorted(set(out['add_blocks']) | set(out['news_holds']))
    # Kilian 2026-11-25 card 'Swap buys the full target' ("is there any reason to not size at full immediately"): the
    # incoming name is bought at its held-name target, review.py's own sizing on the book after the trade (swap_size.py:
    # AI cap, caps, stop budget, reserve and slot, at the x in force), in one order, and the swap is scored at that size, so
    # the page no longer tops it up the next day. beats_check.py further cuts it to the stop budget / caps and the cash.
    pool = [h for h in held if h not in out['swap_holds']]
    HP = [h for h in HV if h in held and out['swap_holds'].get(h) in (None, SWAP_OUT_HOLDS.get(h))]  # Reg T still applies; the NFLX wait does not
    # 2026-12-01 (thread 'Fix swap test ignoring freed slots', GOOGL 11-30: sold 2 of 2, no candidate tested): a holding the
    # review sells in full today frees its slot, so it is the swapped-out side like a harvest: the swap-in only has to beat
    # the book with that name sold
    FX = full_exits(D, held)
    if FX: out['full_exits'] = FX
    HP += [h for h in FX if h not in HP and out['swap_holds'].get(h) in (None, SWAP_OUT_HOLDS.get(h))]
    if HP: pool = HP  # tax-loss harvest (tax_harvest.py): the harvested holding is the one swapped out (one for one: the name cap holds)
    import swap_size
    px = {s: rows[s]['price'] for s in passed}
    for h in pool:
        try: px[h] = (quotes.get(h) or {}).get('price') or _j(f'{HERE}/runs/{D}/{h}/result.json')['spot']
        except Exception: pass
    pairs = [(s, None) for s in passed] if out['slot_free'] and not HP else [(s, h) for s in passed for h in pool if h in px]
    tg = swap_size.targets(D, pairs, px, session=session, live=bool(quotes))
    out['held_targets'] = {f"{b}|{h or ''}": v for (b, h), v in tg.items()}
    f = f'/tmp/swap_test_{os.getpid()}.json'
    env0 = {k: os.environ.get(k) for k in ('BEATS_SWAP_POOL', 'BEATS_ADD_BLOCKS', 'BEATS_SWAP_TARGETS', 'BEATS_FORCED_OUT')}
    os.environ['BEATS_FORCED_OUT'] = ','.join(HP)
    os.environ['BEATS_SWAP_POOL'] = ','.join(pool)
    os.environ['BEATS_ADD_BLOCKS'] = ','.join(out['add_blocks'])
    os.environ['BEATS_SWAP_TARGETS'] = json.dumps({k: v['shares'] for k, v in out['held_targets'].items() if 'shares' in v})
    try:
        with contextlib.redirect_stdout(sys.stderr): beats_check.main(D, passed, f)  # its summary lines go to the log
    finally:
        for k, v in env0.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
    t = _j(f); os.remove(f)
    out.update({k: t[k] for k in ('base_sharpe', 'base_utility', 'planned_adds', 'planned_budget', 'sharpe_all_planned', 'utility_all_planned', 'test')}, min_edge=MIN_EDGE)
    if HP: out['utility_harvest_sold'] = t.get('utility_forced_out') or {}  # tax-loss harvest (tax_harvest.py): the book with the harvested name sold and the money left in it
    for c in t['candidates']:
        x = rows[c['sym']]
        x.update({k: c.get(k) for k in ('shares', 'sharpe', 'utility', 'swap_out', 'swap_shares', 'swap_sharpe', 'swap_utility', 'beats_all_planned')}, scored_spot=c.get('spot'), note=c.get('note'))
        # Kilian 2026-11-30 card 'Whole book, cash at 4%': a trade must raise the whole-book utility (the objective sizing and adds
        # use) above doing the planned adds. Kilian 2026-11-16 card 'Swaps only': a swap must also beat them by MIN_EDGE book Sharpe
        # (now at market value); a plain buy from cash with a slot free needs only the utility gain
        u_ = c.get('utility') if out['slot_free'] and not HP else c.get('swap_utility'); s_ = c.get('sharpe') if out['slot_free'] else c.get('swap_sharpe')
        if HP:  # tax-loss harvest (tax_harvest.py): the harvest sale happens anyway, so the swap-in only has to beat the book with that name sold
            u0 = (t.get('utility_forced_out') or {}).get(c.get('swap_out'))
            x['wins'] = u_ is not None and u0 is not None and u_ > u0 + 1e-12
            if c.get('swap_out') in HV: x['harvest_swap'] = True
            elif c.get('swap_out') in FX: x['full_exit_swap'] = True
        else:
            x['wins'] = u_ is not None and u_ > t['utility_all_planned'] + 1e-12 and (out['slot_free'] or (s_ or -9) >= t['sharpe_all_planned'] + MIN_EDGE)
    for s in t['gated_out']:
        if s in rows: rows[s]['note'] = 'held back by a buy gate'
    if SWAPS_HELD:
        out['swaps_held'] = SWAPS_HELD
        for x in rows.values():
            if x.get('wins'): x.update(wins=False, would_win=True, note=SWAPS_HELD['why'])
    key = (lambda s: -(rows[s].get('utility') or 0)) if out['slot_free'] and not HP else (lambda s: -(rows[s].get('swap_utility') or 0))
    out['winners'] = sorted((s for s, x in rows.items() if x.get('wins')), key=key)
    if out['winners']:  # the one trade the next-share table carries: the best winner (one swap at a time)
        s = out['winners'][0]; x = rows[s]
        if out['slot_free'] and not HP:
            out['swap'] = dict(buy=s, buy_shares=x['shares'], price=x['price'], sharpe=x['sharpe'])
        else:
            h = x['swap_out']; hs = next((p['shares'] for p in __import__('book').load()['positions'] if p['symbol'] == h), None)
            out['swap'] = dict(buy=s, buy_shares=x['swap_shares'], price=x['price'], sell=h, sell_shares=hs,
                               skip_add=(out['planned_adds'] or {}).get(h), sharpe=x['swap_sharpe'])
        out['swap']['vs_planned_adds'] = out['sharpe_all_planned']
        out['swap']['held_target'] = (out['held_targets'].get(f"{s}|{out['swap'].get('sell') or ''}") or {}).get('shares')
        if out['swap'].get('sell') in HV: out['swap']['tax_harvest'] = HV[out['swap']['sell']]['why']
        elif out['swap'].get('sell') in FX: out['swap']['full_exit'] = FX[out['swap']['sell']]
    return out


if __name__ == '__main__':
    import cli_words; cli_words.only('D [--out PATH]')
    os.chdir(HERE); sys.path.insert(0, HERE)
    D = sys.argv[1]
    o = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else f'{HERE}/runs/{D}/swap_test.json'
    res = run(D, close_candidates(D))
    json.dump(res, open(o, 'w'), indent=1)
    sw = res.get('swap')
    print(json.dumps(dict(out=o, candidates=sorted(res['checked']), winners=res['winners'], swap=sw)))
