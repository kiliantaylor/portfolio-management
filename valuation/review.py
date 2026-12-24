"""Trim, hold or add for names already held: risk-parity targets with a tax no-trade band (SIZING, Kilian 2026-10-19; target rule 2026-12-09).

Target rule since 2026-12-09 (Kilian card 'Risk parity, no ceiling', thread 'Rethink the Kelly sizing rules'; evidence
audit/kelly_sizing_1209/report.md; allocate.HELD_TARGET_RULE = 'erc', 'tangency' rolls back): each held name's target is its
equal-risk-contribution weight (erc.py) on the model covariance of the held names plus today's new buys, the held names'
shares scaled to the same B as below, each clipped at its caps (stop budget, supervisor, vol target; no 15% ceiling,
allocate.CEILING = 1), capped weight left in cash as the study did, then the turnover soft threshold toward today's
holding. The tax band, ladder, flip prices and whole-book add test run on the implied return mu_impl = rf + gamma* Sigma T
(T the targets), the return at which the risk-parity book is the mean-variance optimum at gamma*, so every price level
agrees with the target. Take-profit, the beta bar and new-name entry (beta bar + Sharpe test) keep the true mu_eff.
The tangency text below is the rule this replaced.

Sizing since Kilian 2026-10-19 15:21Z ("Switch book sizing to Sharpe-optimal allocation given among held names based on
our expected return"): allocate.SIZING = 'max_sharpe' (the environment variable SIZING overrides it for one run;
'mean_variance' rolls back to the rule described below). Each held name's target weight is the long-only maximum-Sharpe
(tangency) portfolio of the held names,

    w  proportional to  Sigma^-1 (mu - rf),   w >= 0,

with mu the conviction-adjusted mu_eff (the expected return the page shows: no half-Kelly scaling of the options part)
and the same Sigma and rf, scaled so the held names add up to B, the total that the mean-variance rule below would hold
in them with the timing gates (staged tranches, big-miss block) switched off. Equivalently: the long-only mean-variance
solve on mu_eff at the single gamma* whose solution sums to B. A name whose stop-out would cost more than the stop budget
is clipped at its cap and gamma* is re-solved so the total stays B. A name whose excess return is too small for its
correlation with the others gets weight 0. Today's trade moves each name toward its own target, with the other held names
at their targets (so a staged name still below target does not swell the rest), through the same tax no-trade band,
entry gate, caps, staged and big-miss timing and cash. Adds keep the Sharpe test and the one-share-a-day pace of the
next-share table. A trim toward a lower target (including 0) sells at most allocate.TRIM_PACE_SHARES (1) share a day;
exits at the stop-loss are not paced. The decider schedule, next-share levels, take-profit and trigger prices use the
same mu_eff price curve and gamma* around today's plan. review_summary.json 'sizing' carries B, gamma*, the targets,
the uncapped tangency weights and the Sharpe ratios of the current, mean-variance and Sharpe-optimal books.

The mean-variance rule (SIZING = 'mean_variance'; also used above to set B).
A tax-aware mean-variance rebalance with a no-trade band.

The problem. Choose portfolio weights w (share of total wealth: account + cash to deploy; the rest earns the T-bill
rate rf) to maximize the yearly certainty-equivalent return

    U(w) = sum_i w_i (mu_i - rf)  -  (gamma / 2) w' Sigma w,         gamma from data/review_settings.json (4 = quarter Kelly),

minus the one-off cost of getting there. mu_i is the 12-month expected return from today's blended distribution
(result.json), which re-prices the next 12 months from TODAY every close: the options market moves with the price, the
agents' and analysts' views stay in dollars. So a fast run toward the target lowers mu_i, and what is left must be
earned over a whole new year. That is how time enters. Sigma_ij = rho_ij sigma_i sigma_j: sigma_i from the same
distribution, rho_ij from the Risk Prism factor model recalibrated to the option market (riskcal.py; 2Y realized where it has no
coverage), as in allocate.py.
gamma = 4 is the same risk aversion allocate.py uses to size new names, so held and new names follow one rule.

The marginal value of one more dollar in name i, per year, is the gradient

    g_i = (mu_i - rf) - gamma * (Sigma w)_i.

Costs. Selling $1 of name i realizes a gain fraction q_i = 1 - basis / price (negative for a loss). Paying that tax now
rather than when you would otherwise sell, T years from now, costs the growth the tax money would have earned:
PV cost = tau * q_i * (1 - (1 + d)^-T), with tau the long- or short-term rate + state + NIIT (data/review_settings.json) and d the
discount rate. A loss gives the same formula with the sign flipped: harvesting it now is worth that much. Plus a bid-ask
spread. The better allocation pays off every year for those same T years, so the one-off cost is spread over T:

    sell band  c_sell_i = (tau q_i (1 - (1+d)^-T) + spread) / T,      buy band  c_buy = spread / T.

The rule (Constantinides / Davis-Norman no-trade region with proportional costs):
    trim  when g_i < -c_sell_i: sell until g_i = -c_sell_i (w_i falls by (g_i + c_sell_i) / (gamma Sigma_ii));
    add   when g_i > c_buy and the NTM target is above the last price (the entry gate): buy until g_i = c_buy, capped
          like a new name (2% stop budget, supervisor cap, 20%) and by the cash left after the suggested new buys;
    hold  in between. Exit is forced at or below the stop-loss.
All names are solved together (coordinate descent), with allocate.py's suggested buys counted in the book.
Trigger prices ("trim above", "add below") are the prices at which a name leaves the band with everything else fixed;
"at 90% of the way to the target in one month" re-solves the name at that price. The pace flag (75%+ of the way to the
target within the first quarter of the horizon) asks the supervisor to re-underwrite the target at the next research round.
The implied gamma is the risk aversion at which the current book (before trades) would be optimal, as a sanity check.

AI cap (Kilian 2026-11-05 cards 'Named list plus a rule', '50% of stocks, buys only'; ai_cap.py): an add to a held AI
name is held back when it would lift AI names above 50% of the money in stocks (held at market value plus today's new
buys and adds); it never forces a trim. The joint plan clips AI adds at the room left, and the next-share table's 'now'
add keeps only the shares that fit (none: held, 'the AI cap'). runs/DATE/ai_cap.json carries the post-trade share.

Usage: python3 review.py DATE  -> runs/DATE/SYM/review.json for every held name, runs/DATE/review_summary.json,
runs/DATE/sizing_breakdown.json (why each trim and add rung sits where it does: held vs target, lot and what set it, the rule
that set each price, the tests that refused adds above it, holds, vol-target x, turnover lambda).
Scenarios without touching live files: python3 sizing_dry.py DATE [--set KEY=VALUE] [--x X] [--allocate] [--live] [--diff]."""
import home_guard; home_guard.check(__file__)  # RULES 37: no sizing run from a copy of the project folder (dry runs: sizing_dry.py)
import divs
import csv, datetime as dt, glob, json, math, os, sys
import allocate as A

def A_load(name):
    """A valuation helper loaded by path (2026-11-10 Actions import clash)."""
    import importlib.util
    m = sys.modules.get(name)
    if m is not None and os.path.dirname(os.path.abspath(getattr(m, '__file__', '') or '')) == A.HERE: return m
    sp = importlib.util.spec_from_file_location(name, os.path.join(A.HERE, name + '.py')); m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m); sys.modules[name] = m; return m



def mu_curve(res):
    """mu as a function of the price S': the market part scales with S', the agents' and analysts' parts stay in dollars."""
    S, m = res['spot'], res['method']
    import combine as _cmb  # 2026-11-30 math audit: exact leg means (combine mean_parts), k = e^tilt; older files: calibrated ladder integrals
    E_m, E_l, E_a, w_an, k = _cmb.leg_means(res)
    wm, wl = m['w_market'], m['w_llm']
    D = divs.dps(res.get('symbol', ''))  # Kilian 2026-10-12: the year's dividends in $, a yield of D/S' at price S'
    return lambda S_: k * ((1 - w_an) * (wm * E_m * S_ / S + wl * E_l) + w_an * E_a) / S_ - 1 + D / S_


def at_last(h, size, cost, lot0, out_t, out_a, mg, chain, penalty_on):
    """Where today's orders leave a held name against its risk-parity size, and the next order toward it (Kilian 2026-12-23 'the
    sizing math on $t looks absurd': T showed a size of 154 with 98 held and no add at any price). Everything is read from
    main()'s scan, the one place that tests an order; no test is repeated here. chain(side, n, cost, penalty) is that scan from n
    shares: (rungs, why the chain ended). unreachable: no price the scan walks brings the count within one lot of the size."""
    staged = mg.get('staged_after')
    sold = sum(x['shares'] for x in out_t if x.get('now'))
    due_a = [] if staged else [x for x in out_a if x.get('now')]  # a staged add is not due: the page's due list leaves it out too
    n = n0 = h - sold + sum(x['shares'] for x in due_a); gap = size - n0; side = 'buy' if gap > 0 else 'sell'
    short = lambda k: (size - k if side == 'buy' else k - size) >= lot0
    out = dict(size=round(size, 2), n0=n0, gap=round(gap, 2), lot=lot0, side=side, next_price=None, next_shares=None, next_now=False,
               waits_for=None, reach=n0, unreachable=False, without_penalty=None)
    if n0 <= 0 or not short(n0): return out  # every share is sold today, or the gap is under one lot
    cb = cost * (h - sold) / h + sum(x['shares'] * x['price'] for x in due_a)
    rungs, end = chain(side, n, cb, None)
    if rungs:
        out.update(next_price=rungs[0]['price'], next_shares=rungs[0]['shares'], next_now=rungs[0]['pct_from_last'] == 0)
        if out['next_now']: out['waits_for'] = waits_for(out_a if side == 'buy' else out_t, mg, side)
    while rungs:  # past the three rungs a chain shows, until the gap is under one lot or the chain ends for another reason
        m = rungs[-1]['total_after']
        cb = cb + sum(x['shares'] * x['price'] for x in rungs) if side == 'buy' else cb * m / n
        n = m
        if n <= 0 or not short(n) or end != 'three rungs shown': break
        rungs, end = chain(side, n, cb, None)
    out['reach'] = n; out['unreachable'] = n > 0 and short(n)
    if out['unreachable'] and penalty_on:
        free, _ = chain(side, n, cb, 0.0)
        if free: out['without_penalty'] = dict(price=free[0]['price'], shares=free[0]['shares'])
    return out


def waits_for(rungs, mg, side):
    """Why an order at today's price is not due, read from what the holds and cuts did to that rung; None when none touched it."""
    day = lambda d: f"{dt.date.fromisoformat(d):%b %-d}"
    if side == 'buy' and mg.get('staged_after'): return f"{day(mg['staged_after'])}, after {mg.get('staged_event')}"
    x = next((x for x in rungs if x['pct_from_last'] == 0 and not x.get('now')), {}); hu = x.get('held_until')
    why = x.get('held_for_rerun') or x.get('held_for_decision') or (f"{day(hu['until'])}: {hu['reason']}" if hu else None)
    if why: return why
    cut = (mg.get('ai_cap') or {}).get('held_back') if side == 'buy' else None
    if cut:
        k = sum(x['shares'] for x in rungs if x.get('ai_cap_cut')) + sum(d['shares'] for d in mg.get('sub_lot_dropped') or [] if d['side'] == 'add')
        return f'the AI cap, which leaves room for {k} of {k + cut} today'


def main(date, VT_X=None, VT_PASS1=None, PROBE_BOOK=None, PROBE_ALLOC=None, VT_ROW=None):
    """VT_X: book vol target exposure for a scaled pass (vol_target.py); VT_PASS1: pass 1's vol row and trades.
    PROBE_BOOK (swap_size.py, 2026-11-25): size this hypothetical book (book.load() shape) instead of the real one and return
    the held-name targets at the x in force (vol_target.current_x) right after they are set; nothing is written.
    PROBE_ALLOC (allocate.py, 2026-11-30): with PROBE_BOOK, today's new buys {sym: allocation dict} in place of the
    runs/D/*/allocation.json files ({} = none beyond the probe book's own positions)."""
    cfg = json.load(open(os.path.join(A.HERE, 'data', 'review_settings.json'))); tax = cfg['tax']
    import vol_target  # 2026-11-24 book vol target: pass 1 runs at the x in force (the last close's, or D's own row in a LIVE_QUOTES run)
    VTS0 = vol_target.settings(cfg)
    if VT_X is None and VT_PASS1 is None and VTS0['mode'] == 'live':
        _r = vol_target.row_for(date) if os.environ.get('LIVE_QUOTES') else None
        if _r and _r.get('mode') != 'live': _r = None
        VT_X = float(_r['x']) if _r else float(vol_target.prev_x(date, 'live')[0])
    if VT_ROW is None and VT_X is not None and VTS0['mode'] == 'live' and not (VT_PASS1 is not None):
        VT_ROW = vol_target.row_in_force(date, cfg)  # 2026-11-30 'Cut by risk': the per-name scales in force (None: pro rata at VT_X)
    # Kilian 2026-10-20 19:16Z ('yea' to holding trims a pending method change might reverse; VST was trimmed at 11:11 ET while
    # the ABT card was open, then the re-solve raised its target): while any open card in data/decisions.json is marked
    # affects_sizing, trims toward a lower target wait (stop exits do not); adds are unaffected
    try: _dj = json.load(open(os.path.join(A.HERE, 'data', 'decisions.json')))
    except Exception: _dj = {}
    PENDING = [e for e in (_dj.get('decisions', []) if isinstance(_dj, dict) else []) if isinstance(e, dict) and e.get('status') == 'open' and e.get('affects_sizing')]
    # Kilian 2026-10-21 16:19Z ('yes'): after a held name's earnings print, adds and trims wait until its post-earnings rerun
    # is done (data/earnings_reruns.json, written by routines/earnings_rerun_check.py); stop exits do not wait
    try: _er = __import__('shared_json').load(os.path.join(A.HERE, 'data', 'earnings_reruns.json')).get('reruns') or {}
    except Exception: _er = {}
    RERUN = {k: v for k, v in _er.items() if isinstance(v, dict) and v.get('status') == 'pending_rerun'}
    # The agents' thesis-break price and its page flag were retired 2026-11-05 (Kilian card 'Downside-case level (q10)'): the
    # agents name fundamental triggers instead, the nightly news check treats a verified one as material news, and material
    # news already holds adds and queues a model update. The stop is set independently in combine.py.
    try:  # correlations from the factor model recalibrated to the option market (riskcal.py), as in allocate.py
        import riskcal; A.RM = riskcal.load(date)
    except Exception as e: print('recalibrated risk model unavailable, using the raw one:', e)
    GAMMA = float(os.environ.get('REVIEW_GAMMA') or cfg.get('risk_aversion_gamma') or 1 / A.KELLY_FRAC)
    T, d, spread = tax['years_until_you_would_otherwise_sell'], tax['discount_rate'], tax['spread_cost']

    v_later = 0.0 if tax.get('ignore_taxes') else tax.get('future_rate_on_deferred_gains', 0.21) * (1 + d) ** -T  # PV per $ of gain of the tax you'd pay later

    def lt_of(sym):
        lot = tax.get('lots', {}).get(sym)
        return not lot or (dt.date.fromisoformat(date) - dt.date.fromisoformat(lot)).days > 365

    def prog(x, brackets):
        t, lo = 0.0, 0.0
        for top, r in brackets:
            if x > lo: t += (min(x, top) - lo) * r
            lo = top
        return t

    def year_tax(g_lt, g_st=0.0):
        """Federal + state + NIIT for the year, given net long- and short-term gains realized this year. With the kiddie
        tax, unearned income above the threshold is taxed at the parent's marginal rates (Form 8615, FTB 3800)."""
        if tax.get('ignore_taxes') or tax.get('account', 'taxable') != 'taxable': return 0.0
        g_lt += tax.get('realized_gains_ytd', 0)
        if tax.get('mode') == 'flat':  # Kilian 2026-10-01: kiddie tax at the parent's flat marginal rates (review_settings tax._flat_note)
            r_st, r_lt = tax['flat_short_term_rate'], tax['flat_long_term_rate']; g_st += tax.get('realized_short_term_ytd', 0)
            if g_st < 0 < g_lt: g_lt, g_st = max(g_lt + g_st, 0), min(g_lt + g_st, 0)
            elif g_lt < 0 < g_st: g_st, g_lt = max(g_st + g_lt, 0), min(g_st + g_lt, 0)
            c_st, c_lt = tax.get('flat_child_short_term_rate', r_st), tax.get('flat_child_long_term_rate', r_lt)
            if g_st + g_lt < 0: return max(g_st + g_lt, -tax.get('capital_loss_limit', 3000)) * c_st
            st, lt = max(g_st, 0), max(g_lt, 0); gains = st + lt
            # kiddie tax: unearned income up to the threshold at his own rates, the rest at the parent's (Form 8615);
            # dividends use the threshold first, the gains share what is left in proportion
            room = max(tax.get('kiddie_threshold', 2700) - tax.get('other_unearned_income', 0), 0) if tax.get('kiddie_tax', True) else 1e18
            own = min(gains, room); f = own / gains if gains else 0
            return st * (f * c_st + (1 - f) * r_st) + lt * (f * c_lt + (1 - f) * r_lt)
        if g_st < 0 < g_lt: g_lt, g_st = max(g_lt + g_st, 0), min(g_lt + g_st, 0)
        elif g_lt < 0 < g_st: g_st, g_lt = max(g_st + g_lt, 0), min(g_st + g_lt, 0)
        net = g_lt + g_st; lim = tax.get('capital_loss_limit', 3000)
        wages, other = tax['wages'], tax.get('other_unearned_income', 0)
        if net < 0: g_lt, g_st = 0.0, max(net, -lim)
        unearned = max(other + g_lt + g_st, 0)
        nui = max(unearned - tax.get('kiddie_threshold', 2700), 0) if tax.get('kiddie_tax') else 0.0
        nui_lt = min(nui, max(g_lt, 0)); nui_st = nui - nui_lt  # parent's rate hits gains first (conservative)
        ordinary = wages + other + g_st; ltcg = max(g_lt, 0)
        # federal: the child's own tax on everything except the NUI, plus the parent's rate on the NUI
        sd = tax['federal_standard_deduction']
        ti = max(ordinary + ltcg - sd, 0); ti_ord = max(ordinary - nui_st - sd, 0)
        ti_own = max(ti - nui, 0); lt_own = max(ti_own - ti_ord, 0); ti_ord = ti_own - lt_own
        fed = prog(ti_ord, tax['federal_ordinary_brackets'])
        z, f = tax['ltcg_0pct_top_taxable_income'], tax['ltcg_15pct_top_taxable_income']
        in0 = max(min(ti_own, z) - ti_ord, 0); in15 = max(min(ti_own, f) - max(ti_ord, z), 0)
        fed += 0.15 * in15 + 0.20 * max(lt_own - in0 - in15, 0)
        fed += nui_lt * tax.get('parent_federal_ltcg_rate', 0.15) + nui_st * tax.get('parent_federal_ordinary_rate', 0.24)
        agi = ordinary + ltcg
        fed += 0.038 * max(min(unearned, agi - tax.get('niit_threshold', 200000)), 0)
        # state (CA taxes gains as ordinary income; the NUI at the parent's rate)
        st_ti = max(agi - tax.get('state_standard_deduction', 0), 0)
        st = prog(max(st_ti - nui, 0), tax.get('state_brackets', [])) + min(nui, st_ti) * tax.get('parent_state_rate', 0.093)
        return fed + st

    def tax_of(gains):
        """Extra tax this year from realizing {sym: gain $}."""
        lt = sum(g for s_, g in gains.items() if lt_of(s_)); st = sum(g for s_, g in gains.items() if not lt_of(s_))
        return year_tax(lt, st) - year_tax(0.0)

    plan = {}  # realized gains of the current plan, {sym: $}; the marginal rate depends on it (iterated below)

    def marginal(sym, sign, extra=None):
        base = dict(plan, **(extra or {})); b = tax_of(base); base[sym] = base.get(sym, 0) + 100 * sign
        return (tax_of(base) - b) / (100 * sign)

    import conviction; CONV = conviction.fractions(date)  # agents' view scaled by conviction: mu_eff = m + mult * (mu - m)
    import earnings_miss; BM = earnings_miss.blocks(date)  # Kilian 2026-10-19 card 'Add flag': no adds for 6 months after a big earnings miss
    import tape_hold  # Kilian 2026-11-05 card 'Tape-triggered news hold': set below, once the live session is known (TAPE)
    GI = lambda s: SZ['gamma']  # gamma (mean_variance) or gamma* (max_sharpe), set below
    import book; H = PROBE_BOOK if PROBE_BOOK is not None else book.load(); held = {p['symbol']: p for p in H['positions']}  # data/book.json
    cash0 = H.get('cash_to_deploy_external', 0) + H['cash_in_account']
    if H.get('mode') == 'live':  # realized gains so far this year come from the trade log (book.py), not the settings file
        yr = date[:4]; rz = [x for x in H.get('realized', []) if x['date'][:4] == yr]
        tax['realized_gains_ytd'] = sum(x['gain'] for x in rz if x['long_term']); tax['realized_short_term_ytd'] = sum(x['gain'] for x in rz if not x['long_term'])
        tax.setdefault('lots', {}).update({p['symbol']: p['first_bought'] for p in H['positions']})
    res, alloc = {}, {}
    for p in glob.glob(os.path.join(A.HERE, 'runs', date, '*', 'result.json')):
        s = p.split(os.sep)[-2]; res[s] = json.load(open(p))
        ap = os.path.join(os.path.dirname(p), 'allocation.json')
        if PROBE_ALLOC is not None:  # 2026-11-30 (allocate.py held-name target buys): the probe gives today's new buys itself;
            if s not in held and (PROBE_ALLOC.get(s) or {}).get('shares'): alloc[s] = PROBE_ALLOC[s]  # allocation.json may be a stale run
        elif s not in held and os.path.exists(ap):
            a = json.load(open(ap))
            if a.get('shares'): alloc[s] = a
    # 2026-12-18: a held name with no re-mark for DATE (stale option quotes, NIGHTLY 3b) is sized from its latest earlier
    # re-mark (the same 10-run look-back build_report.py uses for the page row), tagged stale_as_of. Dropping it took the
    # holding out of wealth and sizing: on 12-17 ABT AMAT CRDO T had no target or trim/add levels and the rest were re-sized.
    # The earlier day's files are only read, never rewritten; this name's decider/review for DATE go in runs/DATE/SYM.
    CARRY = {}
    _prev = sorted((d for d in os.listdir(os.path.join(A.HERE, 'runs')) if len(d) == 10 and d < date), reverse=True)[:10]  # source: build_report.py's stale-carry look-back (_prev, 10 run dates, 2026-10-19)
    for s in sorted(set(held) - set(res)):
        for _d in _prev:  # not d: main() uses d further down (sell_cost's discount rate)
            _p = os.path.join(A.HERE, 'runs', _d, s, 'result.json')
            if os.path.exists(_p):
                res[s] = json.load(open(_p)); res[s]['stale_as_of'] = CARRY[s] = _d
                os.makedirs(os.path.join(A.HERE, 'runs', date, s), exist_ok=True); break
    if CARRY: print('stale held names sized from their last re-mark:', CARRY)
    held = {s: v for s, v in held.items() if s in res}
    names = list(held) + list(alloc)
    S = {s: res[s]['spot'] for s in names}
    W = sum(held[s]['shares'] * S[s] for s in held) + cash0
    mom = {s: A.moments(res[s]) for s in names}
    mu_raw = {s: mom[s][0] for s in names}; sig = {s: mom[s][1] for s in names}
    cv = {s: CONV.get(s) or {} for s in names}
    mu = {s: cv[s].get('mu_eff', mu_raw[s]) for s in names}

    def eff_curve(s):
        f = mu_curve(res[s]); c = cv[s]
        if not c: return f
        m, k, t = c['mu_market'], c['multiplier'], c.get('tilt', 0.0)  # the options part keeps its return as the price moves; alpha is rescaled
        F = (cfg.get('market_kelly_fraction') or 1 / GAMMA) * GAMMA  # half Kelly on the options part (Kilian 2026-09-29)
        return lambda P: rf + F * (m - rf) + t + k * (f(P) - m - t)  # revision tilt at quarter Kelly, not scaled by conviction (2026-10-08)
    mu_at = {s: eff_curve(s) for s in held}
    def true_curve(s):  # the expected return itself (no half-Kelly scaling of the options part), for Sharpe tests
        f = mu_curve(res[s]); c = cv[s]
        if not c: return f
        m, k, t = c['mu_market'], c['multiplier'], c.get('tilt', 0.0)
        return lambda P: m + t + k * (f(P) - m - t)
    mu_true_at = {s: true_curve(s) for s in held}
    # Kilian 2026-11-11 (card 'price-consistent exit', thread 'Check if market leg swings too much'; replaces the 2026-10-29
    # 'Expected value vs cash' rule S0 (1 + mu(S0)) / (1 + rf), which re-marked to ~3-5% above each close so a full exit only
    # fired on a one-session jump): a held name's take-profit is the price P where its true expected return mu_true(P)
    # (research fixed in dollars, options leg moving with the price, a year of dividends) falls to the 4% cash rate. It no
    # longer moves with the close, so a slow rally walks down the same trim ladder as a one-day jump. Bisection on
    # [0.3 S, 3 S]; if mu stays above rf at 3 S the exit is capped at 3 S (the trims reach 0 shares long before). The decider
    # holds zero shares at or above it, so it is also the full exit; trims below are unchanged.
    _rf0 = A.rf()
    def _pcx(s):
        f = mu_true_at[s]; lo, hi = res[s]['spot'] * 0.3, res[s]['spot'] * 3
        if f(hi) > _rf0: return round(hi, 2)
        if f(lo) <= _rf0: return round(lo, 2)
        for _ in range(60):
            mid = (lo + hi) / 2
            if f(mid) > _rf0: lo = mid
            else: hi = mid
        return round(lo, 2)
    TPX = {s: _pcx(s) for s in held}
    # Kilian 2026-10-22 00:47Z: an add, like a new name, must expect more than the beta-adjusted return (allocate.beta_bar,
    # T-bill + 7.69% x (0.768 + 0.232 beta)); tested on the true expected return at the add price
    BAR = {s: A.beta_bar(s, date) for s in held}
    def bar_ok(s, P): return BAR.get(s) is None or s not in mu_true_at or A.bar_return(s, mu_true_at[s](P), res[s]['target'], P) > BAR[s]
    # Kilian 2026-10-22 18:39Z ("i never even said to only make trades due at close"): LIVE_QUOTES=1 re-prices the held names
    # at data/live_quotes.json (quotes from a session after D): research fixed in dollars, the options leg on its price curve,
    # the rule the page's price levels already use. The close run's files are kept once as *_close.json.
    # 2026-12-18: a stale held name (CARRY above) is priced at DATE's official close (RULES 54: the page spot is the official
    # close; data/daily_SYM.csv, as rules_check.close_on reads it) the way LIVE_QUOTES below re-prices held names: research
    # fixed in dollars, the options leg on its price curve. No close on file: it stays at its last re-mark's spot.
    for x in CARRY:
        try: P = next((float(r_['close']) for r_ in csv.DictReader(open(os.path.join(A.HERE, 'data', f'daily_{x}.csv'))) if r_['date'] == date), None)
        except (OSError, ValueError, KeyError): P = None
        if P: S[x] = P; mu[x] = mu_true_at[x](P)
    if CARRY: W = sum(held[x]['shares'] * S[x] for x in held) + cash0
    LIVE_AS_OF, today = None, date  # today: the session the staged dates and holds are checked against (the quote's date in live mode)
    if os.environ.get('LIVE_QUOTES'):
        import shutil
        lq = json.load(open(os.path.join(A.HERE, 'data', 'live_quotes.json'))); LIVE_AS_OF = lq.get('as_of')
        live = {x: q['price'] for x, q in (lq.get('quotes') or {}).items() if x in held and q.get('price') and (q.get('date') or '') > date}
        for x, P in live.items(): S[x] = P; mu[x] = mu_true_at[x](P)
        today = max([q.get('date') or date for q in (lq.get('quotes') or {}).values()] + [date])
        W = sum(held[x]['shares'] * S[x] for x in held) + cash0
        for f in [os.path.join(A.HERE, 'runs', date, 'review_summary.json')] + [os.path.join(A.HERE, 'runs', date, x, n) for x in held for n in ('review.json', 'decider.json')]:
            if PROBE_BOOK is None and os.path.exists(f) and not os.path.exists(f[:-5] + '_close.json'): shutil.copy(f, f[:-5] + '_close.json')
        print('live prices', LIVE_AS_OF, live)
    TAPE = tape_hold.active(today)  # {SYM: {event, why}}: held adds wait (trims, exits, stops unchanged)
    # tax-loss harvest (tax_harvest.py) tax-loss harvest by swap (Kilian 2026-12-01 card 'Harvest by swap (build later)'; tax_harvest.py): a held lot below
    # cost is sold (the whole position, one order, not paced) on the last session at least 7 days before its one-year date, while
    # the whole sale is a net loss; the swap test moves the money into a covered name with a driver model. HB: no buy of the name
    # (adds, vol-target resizes and buy-backs) from 30 days before the harvest day to 30 days after the sale (wash sale).
    import tax_harvest
    from staged_dates import next_session as _ns_hv
    HV = tax_harvest.due(today if LIVE_AS_OF else _ns_hv(date), H['positions'], S, cfg)
    HB = tax_harvest.blocks(today, H, S, cfg)
    def hv_exit(s, P): return HV[s]['why'] if s in HV and P < HV[s]['below'] else None
    # Special situations (playbook https://claude.ai/artifact/Q5a8R1N1oMAHWpWa3X8gk9, Kilian cards 2026-11-16; deal_odds.py):
    # (1) cap case: standalone above the deal value and the deal-weighted research target (12m) returns less than the T-bill
    # rate -> exit, due in the session, not paced (fast lane; the take-profit moves down to that price); (2) a stock or mixed
    # deal is held only while the acquirer passes our buy rules (driver model, target above its price, beta-adjusted
    # return), else exit; (3) no spread-only adds: a deal name adds only if it clears Entry below with the research leg at
    # the market-implied p, never on a provisional entry. The T1/T2 news hold stays as it is.
    DO = A_load('deal_odds')
    DEALS = {x: DO.deal_of(res[x]) for x in names}; DEALS = {x: v for x, v in DEALS.items() if v}
    DINFO, ACQX, CAPP = {}, {}, {}
    import last_print as _lpd
    for x, dl in DEALS.items():
        DINFO[x] = dict(type=dl.get('type'), consideration=dl.get('consideration') or 'cash', probability=dl.get('probability'), price_per_share=dl.get('price_per_share'),
                        break_price=dl.get('break_price'), standalone=(dl.get('standalone') or {}).get('median'), research_target=dl.get('target'),
                        provisional=bool(dl.get('provisional')), acquirer=dl.get('acquirer'))
        sa_, D_, T_ = (dl.get('standalone') or {}).get('median'), dl.get('price_per_share'), dl.get('target')
        if x in held and sa_ is not None and D_ and T_ and sa_ > D_: CAPP[x] = round((T_ + divs.dps(x)) / (1 + _rf0), 2)  # cap case fires at or above
        if x in held and (dl.get('consideration') or 'cash') != 'cash':
            q_ = dl.get('acquirer'); fa = os.path.join(A.HERE, 'runs', date, str(q_), 'result.json'); why_ = None
            ra = res.get(q_) or (json.load(open(fa)) if q_ and os.path.exists(fa) else None)
            if not ra: why_ = f'we have no research run on the acquirer {q_} today'
            elif not _lpd.driver_model(q_, ra.get('research_as_of')): why_ = f'the acquirer {q_} has no driver model'
            elif ra['target'] <= ra['spot']: why_ = f"the acquirer {q_}'s target {ra['target']:.2f} is not above its price {ra['spot']:.2f}"
            else:
                bq = A.beta_bar(q_, date); rq = A.bar_return(q_, None, ra['target'], ra['spot'])
                if bq is not None and rq <= bq: why_ = f"the acquirer {q_}'s target return {rq:.1%} is not above its beta-adjusted {bq:.1%}"
            DINFO[x]['acquirer_test'] = dict(passes=why_ is None, why=why_ or f"the acquirer {q_} passes our buy rules")
            if why_: ACQX[x] = f'stock deal: holding {x} is holding {dl.get("ratio")} {q_} shares plus a break option, and {why_}, so it fails our buy rules: exit (Kilian 2026-11-16)'
    for x, cp_ in CAPP.items():
        if x in TPX and cp_ < TPX[x]: TPX[x] = cp_
        DINFO[x]['cap_exit_at'] = cp_
    def deal_exit(s, P):  # also the tax-loss harvest (tax_harvest.py) harvest exit (same fast lane: every share today, not paced)
        hx = hv_exit(s, P)
        if hx: return hx
        if s in ACQX: return ACQX[s]
        return DO.cap_exit(DEALS.get(s), P, _rf0, divs.dps(s)) if s in held else None
    def deal_add_block(s, P):
        dl = DEALS.get(s)
        if not dl: return None
        q_ = dl.get('acquirer'); r_ = res[s]
        t = DO.spread_test(dl, P, r_['target'], (r_.get('method') or {}).get('w_llm', 0.5), BAR.get(s) if s in BAR else A.beta_bar(s, date),
                           divs.dps(s), (res.get(q_) or {}).get('spot') if q_ else None, today)
        return t.get('block')
    # Kilian 2026-11-11 'yes' (wash-sale warning on adds): a buy within 30 days after a loss sale of the same name washes that
    # loss (IRC 1091): disallowed now, moved into the new shares' basis. A warning only: the buy, its size and taxes are unchanged.
    WASH = {}  # Kilian 2026-11-16 'yeah remove it' (page comment): no wash-sale notes on adds or the page; book.live() still moves washed losses into basis. Was: book.wash_open(today) if H.get('mode') == 'live' else {}

    def wash_note(s):
        x = WASH.get(s)
        if not x: return None
        sold = ' and '.join(f"{v['shares']:g} sh on {dt.date.fromisoformat(v['date']):%b %-d}" for v in x['sales'])
        return (f"wash sale: a buy through {dt.date.fromisoformat(x['window_end']):%b %-d} washes the ${x['loss']:,.2f} loss from selling "
                f"{sold} (up to {x['shares']:g} sh bought): disallowed now, moved into the new shares' basis")
    import ai_cap; AIC = ai_cap.load(); AI = ai_cap.members(names, A.RM, AIC); AI_CAP = float(AIC['cap'])  # Kilian 2026-11-05: AI <= 50% of stocks, buys only
    pool = list(held) if len(held) > 1 else names
    pairs = [A.corr(A.closes(a), A.closes(b))[0] for i, a in enumerate(pool) for b in pool[i + 1:]]
    rho_bar, rf = sum(pairs) / len(pairs), A.rf()
    # Kilian 2026-10-15 'Fix all': the held-name plan sizes the options part at half Kelly too, as allocate.py does for
    # new buys (was quarter Kelly on the whole return). Sizing return only; Sharpe tests and reports keep the true mu.
    F_MK = (cfg.get('market_kelly_fraction') or 1 / GAMMA) * GAMMA
    mu_solve = {s: mu[s] + (F_MK - 1) * (cv[s]['mu_market'] - rf) if cv[s] else mu[s] for s in names}
    # Kilian 2026-10-19 15:21Z: Sharpe-optimal sizing among held names (allocate.SIZING; env SIZING overrides; 'mean_variance' rolls back)
    SIZING = os.environ.get('SIZING') or getattr(A, 'SIZING', 'mean_variance'); MS = SIZING == 'max_sharpe'
    LAMB = float(cfg.get('turnover_lambda') or 0.0) if MS else 0.0  # turnover penalty in the trade band (solve_one_), as in ms_weights
    TRIM_PACE = getattr(A, 'TRIM_PACE_SHARES', 1)  # None since 2026-10-20 ('Buy to size'): trims go to target in one order
    SZ = dict(gamma=GAMMA, mu=mu_solve, fixed=None)  # what grad() sizes with; max_sharpe swaps in gamma*, mu_eff and the targets

    def rho(a, b):
        if a == b: return 1.0
        if A.RM and A.RM.covered(a) and A.RM.covered(b): return A.RM.corr(a, b)
        r, n = A.corr(A.closes(a), A.closes(b)); k = min(n / 504, 1); return k * r + (1 - k) * rho_bar
    R = {(a, b): rho(a, b) for a in names for b in names}
    cov = lambda a, b: R[(a, b)] * sig[a] * sig[b]
    w0 = {s: held[s]['shares'] * S[s] / W for s in held}
    w0.update({s: alloc[s]['dollars'] / W for s in alloc})
    cash_left = cash0 - sum(alloc[s]['dollars'] for s in alloc)

    def grad(s, w, mu_s=None):
        m_ = SZ['mu'][s] if mu_s is None else mu_s
        if SZ['fixed'] is not None: w = dict(SZ['fixed'], **{s: w[s]})  # max_sharpe: the rest of the book at its targets
        return (m_ - rf) - GI(s) * sum(w[j] * cov(s, j) for j in w)

    def sell_cost(s, price):
        """Per-year cost of selling $1: tax paid now at this year's marginal rate instead of later at the future rate
        (floored at zero: when realizing now is cheaper, the gain-harvest suggestion captures it without moving the
        weights), plus the spread, spread over T years."""
        q = 1 - held[s]['cost_basis'] / (held[s]['shares'] * price); lt = lt_of(s)
        tau = marginal(s, 1 if q >= 0 else -1, {s: plan.get(s, 0)})
        if tax.get('assume_short_term_all') and not tax.get('ignore_taxes'):
            # Kilian 2026-10-28 card 'Assume short-term on all': every holding is sold within the year at the short-term rate
            # either way, so trimming now only pays the same tax H years sooner (H = short_term_hold_years, 1): the band is
            # the time value of that tax, q tau (1 - (1+d)^-H) / H, plus spread / T
            H = tax.get('short_term_hold_years', 1.0)
            return max(q * tau * (1 - (1 + d) ** -H), 0) / H + spread / T, q, tau, lt
        if not lt and tax.get('lot_aware_horizon') and not tax.get('ignore_taxes') and tax.get('lots', {}).get(s):
            # Kilian 2026-10-20 card 'Lot-aware': the alternative to trimming a short-term lot now is holding it to its
            # one-year date and selling long-term, so the saving is spread over the X years until then (FIFO: oldest lot)
            X = max(366 - (dt.date.fromisoformat(date) - dt.date.fromisoformat(tax['lots'][s])).days, 1) / 365
            v_lt = tax.get('flat_long_term_rate', tax.get('future_rate_on_deferred_gains', 0.21)) * (1 + d) ** -X
            return max(q * (tau - v_lt), 0) / X + spread / T, q, tau, lt
        return (max(q * (tau - v_later), 0) + spread) / T, q, tau, lt

    # Kilian 2026-10-21 card 'Drop forced exit' (Assumption audit; audit/stop_test: the nightly re-centred stop fired on 3.2% of
    # one-year holds, cost 0.19%/yr, t -2.7, no tail help): no exit at the stop. The stop stays for the stop-budget cap, taken
    # as today's gap fraction (S - SL)/S at any price, since the stop re-centres on each close.
    VT = {'x': 1.0, 'row': None}  # book vol target exposure (vol_target.py, Kilian 2026-11-24 card 'Build 20% vol target instead'); set after the base plan
    _SXC = {}
    def sx(s):  # 2026-11-30 card 'Cut by risk, keep 20%': the name's own vol-target scale (x for a pro-rata row; 1 when x is 1)
        if VT['x'] == 1: return 1.0
        if VT['x'] > 1: return VT['x']  # 2026-12-01 'Step 0.10, up to 90%': above 1 every name at x
        if VT['row'] is None or VT['row'].get('scales') is None: return VT['x']
        if s not in _SXC: _SXC[s] = vol_target.name_scale(s, VT['row'], A.closes(s) or {}, date)
        return _SXC[s]
    WTN = {}  # normal-sizing target weights of the held names (the vol-target cap is s times these)

    def caps(s, price):
        r = res[s]; c = {'ceiling': A.CEILING}
        gap = (S[s] - r['stop_loss']) / S[s]
        if gap > 0: c['stop_budget'] = A.STOP_BUDGET / gap
        if VT['x'] < 1:  # 2026-11-24 vol target: caps x s (the name's scale; was x for every name before 2026-11-30 'Cut by risk')
            _s = sx(s); c = {k: v * _s for k, v in c.items()}
            if s in WTN and _s < 1 - 1e-9: c['vol_target'] = WTN[s] * _s  # s times its normal-sizing target
        return c

    def loss_note(s, price):
        """Kilian 2026-10-26 18:33Z: a loss sale is never credited with a harvest (sell_cost floors at zero), so say so, and
        flag the wash-sale rule (IRC 1091) when shares were bought within 30 days before the sale: the loss is disallowed now
        and moves to the newer shares' basis, so the trim rests on sizing alone."""
        lots = held[s].get('lots') or []; first = min((l['date'] for l in lots), default=None)  # FIFO sells the oldest lot first
        recent = [l for l in lots if l['date'] > first and 0 <= (dt.date.fromisoformat(today) - dt.date.fromisoformat(l['date'])).days <= 30]
        if recent:
            return (f"a loss sale: no tax saving counted; wash sale, {sum(l['shares'] for l in recent):g} sh bought since "
                    f"{min(l['date'] for l in recent)}, so the loss moves to those shares' basis")
        return 'a loss sale: no tax now, and no harvest value is counted'

    RCEIL = {}  # 2026-12-09 risk ceilings that trim past the tax/turnover band: {SYM: (weight, shares, why)}; set before the plan
    def solve_one(s, w, price=None, mu_s=None):
        """solve_one_ below, plus the risk trims, which never wait on the tax/turnover band (2026-12-09, thread 'Stop the band
        blocking vol-target trims'; audit/band_lambda_1209: a band that also holds risk trims left the replay book at ~2% cash):
        a held name above its cap (ceiling, stop budget, supervisor; with x < 1 the book vol target's s times normal, 2026-11-24)
        trims to it in full at any x, and a name above its RCEIL (vol-target step-down owed, cash reserve) trims to that."""
        out = solve_one_(s, w, price, mu_s)
        if out[1] == 'exit': return out
        c_ = caps(s, price or S[s]); cx = min(c_.values())
        if out[0] > cx + 1e-12:
            if VT['x'] < 1:
                _s = sx(s); _rc = VT['row'] is not None and VT['row'].get('scales') is not None
                why = (f"the book vol target cuts by risk: this name is held at {_s:.0%} of normal sizing (its own 21-day vol against the book's 20% target), so its cap is {cx:.1%} of the book"
                       if _rc else f"the book vol target holds the stock sleeve at x = {VT['x']:.2f} of normal sizing, so the name's cap is {cx:.1%} of the book (x times normal)")
            else:
                _k = min(c_, key=c_.get)
                why = f"above its {_k.replace('_', ' ')} cap of {cx:.1%} of the book: a risk cap trims in full, not held back by the tax or turnover band"
            return (cx, 'trim', why, out[3], out[4])
        if s in RCEIL and out[0] > RCEIL[s][0] + 1e-12:
            return (RCEIL[s][0], 'trim', RCEIL[s][2], out[3], out[4])
        return out

    def solve_one_(s, w, price=None, mu_s=None):
        """New weight for held name s given the others; returns (weight, action, reason, gradient, band)."""
        price = price or S[s]; r = res[s]
        dx = deal_exit(s, price)  # 2026-11-16 special situations: cap case or failed acquirer test (fast lane, not paced)
        if dx: return 0.0, 'exit', dx, None, None
        g = grad(s, w, mu_s); cs, q, tau, lt = sell_cost(s, price); cb = spread / T
        # 2026-12-01 (Kilian card 2026-11-30 'lambda = 3.5%', applied to held-name sizing; thread 'Fix swap test ignoring
        # freed slots'): the trade band carries the same turnover penalty as the Sharpe-optimal target (ms_weights), so a
        # trade only happens where the target moves too (GOOGL 11-30: target held 2 sh, the band alone sold both on a loss)
        cs, cb = cs + LAMB, cb + LAMB
        band = (-cs, cb)
        if g < -cs:
            nw = max(w[s] + (g + cs) / (GI(s) * sig[s] ** 2), 0.0)
            why = (f'one more dollar here is worth {g:+.1%} a year, below the {-cs:+.1%} a year it costs to sell '
                   f'({loss_note(s, price) if q < 0 else "tax on the gain, spread over the holding period"}'
                   + (f'; incl. the {LAMB:.1%} turnover penalty' if LAMB else '') + ')')
            return nw, 'trim', why, g, band
        if g > cb:
            if r['target'] <= price:
                return w[s], 'hold', f'one more dollar is worth {g:+.1%} a year, but the NTM target is not above the price (entry gate)', g, band
            db = deal_add_block(s, price)  # 2026-11-16: no spread-only adds on deal names
            if db: return w[s], 'hold', f'one more dollar is worth {g:+.1%} a year, but no add: {db}', g, band
            nw = w[s] + (g - cb) / (GI(s) * sig[s] ** 2)
            c = caps(s, price); nw = min(nw, max(min(c.values()), w[s]))
            return nw, 'add', f'one more dollar here is worth {g:+.1%} a year, above the cost of buying', g, band
        return w[s], 'hold', f'one more dollar here is worth {g:+.1%} a year, inside the no-trade band ({-cs:+.1%} to {cb:+.2%})', g, band

    def descend(timing=True):  # timing=False: staged and big-miss holds off (max_sharpe uses it to find B)
        w = dict(w0); act = {}
        for _ in range(50):
            moved = 0.0
            for s in held:
                nw, a, why, g, band = solve_one(s, w)
                if a == 'add':  # cash constraint across adds
                    spent = sum(max(w[j] - w0[j], 0) for j in held if j != s) * W
                    nw = min(nw, w0[s] + max(cash_left - spent, 0) / W)
                    _st = (cfg.get('staged_entries') or {}).get(s)  # 2026-10-05: a staged second tranche is not bought before its print,
                    if timing and _st and today < _st['after']: nw = w0[s]  # so the joint plan must not trim other names to make room for it
                    if timing and s in BM: nw = w0[s]  # 2026-10-19 'Add flag': big earnings miss, no add (trims and exits unchanged)
                    if timing and s in TAPE: nw = w0[s]  # 2026-11-05 tape hold: no add until the day's news is traced
                    if timing and s in HB: nw = w0[s]  # tax-loss harvest (tax_harvest.py) wash-sale block around a tax-loss harvest
                    if timing and s in AI and nw > w0[s]:  # 2026-11-05 AI cap: the add stops where AI reaches 50% of stocks
                        nw = max(min(nw, w0[s] + ai_cap.headroom({j: max(v, 0.0) for j, v in dict(w, **{s: w0[s]}).items()}, AI, AI_CAP)), w0[s])
                if a != 'exit':  # the add gates above reset to w0, never past the cap (2026-11-24 x cap; 2026-12-09 every x) or a risk ceiling
                    nw = min(nw, min(caps(s, S[s]).values()), RCEIL[s][0] if s in RCEIL else 1.0)
                moved = max(moved, abs(nw - w[s])); w[s] = nw; act[s] = (a, why, g, band)
            if moved < 1e-7: break
        return w, act

    def gains_of(w):
        out = {}
        for s in held:
            sold = max(w0[s] - w[s], 0) * W
            if sold > 0: out[s] = sold * (1 - held[s]['cost_basis'] / (held[s]['shares'] * S[s]))
        return out

    # joint solve: coordinate descent over held names (new buys fixed at their suggested size); the tax rate depends on
    # the gains the plan realizes this year, so iterate plan -> marginal rates -> plan until it settles.
    ERC_ = MS and getattr(A, 'HELD_TARGET_RULE', 'tangency') == 'erc'  # Kilian 2026-12-09 card 'Risk parity, no ceiling'
    TLBL = 'risk-parity target' if ERC_ else 'Sharpe-optimal target'
    MU_SZ = mu_true_at; MU_IMPL = {}  # the return curve the band, ladder and add test size on (ERC: the implied return, flat in price)
    sizing = dict(mode=SIZING, target_rule='erc' if ERC_ else 'tangency'); ZHOLD = {}; AI_TGT = {}  # AI_TGT: held AI names whose target the AI cap lowered  # ZHOLD: zero-target names held until their date (allocate.ZERO_TARGET_HOLD)
    if MS:  # Kilian 2026-10-19 15:21Z: targets = long-only tangency of the held names on mu_eff, scaled to B
        # 2026-11-24 vol target: B is found from the book at normal sizing (held / the x it was sized at), so a cut never feeds back into B
        _XH = VT_PASS1['x'] if VT_PASS1 is not None else VT_X  # the x today's holdings were sized at (the last close's)
        _RH = VT_PASS1['row_in_force'] if VT_PASS1 is not None else VT_ROW  # and its per-name scales (2026-11-30 'Cut by risk')
        _sh = lambda j: (vol_target.name_scale(j, _RH, A.closes(j) or {}, date) if _RH is not None and _RH.get('scales') is not None else _XH)
        _w0 = dict(w0); W0N = {j: w0[j] / _sh(j) for j in held} if _XH is not None and _XH != 1 else {j: w0[j] for j in held}
        w0.update(W0N); w_mv, _ = descend(timing=False); w0.clear(); w0.update(_w0)  # B: what the mean-variance rule would hold in the held names, timing gates off
        B = sum(w_mv[s] for s in held)
        RESERVE = float(cfg.get('cash_reserve') or 0)  # Kilian 2026-10-20 card 20:47Z '10% reserve': held names stop at 1 - reserve of the
        SLOT = float(cfg.get('tenth_name_slot') or 0) if len(held) != int(cfg.get('max_positions') or 10) else 0.0  # 2026-11-08 cap 8: also held back while ABOVE the cap (no sizing up names being worked down)  # Kilian 2026-10-22 23:10Z: room held for a
        # 10th name (tbd) until one is bought, so the held names are not sized onto the whole book
        if RESERVE or SLOT: B = min(B, max(1 - RESERVE - SLOT, 0))  # book, so short-term names outside the 10 can be bought from cash without trims
        capw = {s: 0.0 if hv_exit(s, S[s]) else min(caps(s, S[s]).values()) for s in held}  # tax-loss harvest (tax_harvest.py): a harvested name's target is 0
        fixed_new = {s: w0[s] for s in alloc}  # today's suggested new buys stay at their size
        LAM = float(cfg.get('turnover_lambda') or 0.0)  # 2026-11-30 (math audit thread, churn): L1 turnover penalty, a year of CE return per dollar moved
        def ms_weights(g, cap=True, extra=True, pen=True):  # long-only mean-variance on mu_eff at gamma g (coordinate descent)
            ww = {s: 0.0 for s in held}; base_ = fixed_new if extra else {}
            lam = LAM if pen and cap and extra else 0.0  # the uncapped tangency (reporting) is never penalised
            for _ in range(5000):
                mv_ = 0.0
                for s in held:
                    if hv_exit(s, S[s]): continue
                    gr = mu[s] - rf - g * (sum(ww[j] * cov(s, j) for j in held) + sum(base_[j] * cov(s, j) for j in base_))
                    nw = ww[s] + gr / (g * sig[s] ** 2)
                    if lam:  # soft threshold toward the weight held now (normal sizing): move only while the gain beats lambda per dollar
                        a_, t_ = W0N[s] * XUP, lam / (g * sig[s] ** 2)
                        nw = a_ if abs(nw - a_) <= t_ else nw - t_ if nw > a_ else nw + t_  # tol-ok: threshold the lot noise band holds weight moves inside it
                    nw = max(nw, 0.0)
                    if cap: nw = min(nw, capw[s])
                    mv_ = max(mv_, abs(nw - ww[s])); ww[s] = nw
                if mv_ < 1e-12: break
            return ww
        def solve_g(Bx):  # gamma at which the held names' capped mean-variance weights sum to Bx
            lo_g, hi_g = 0.05, 500.0
            if Bx <= 1e-9: return hi_g
            if sum(ms_weights(lo_g).values()) <= Bx: return lo_g  # the caps bind: the held names cannot hold Bx
            for _ in range(60):
                g_ = math.sqrt(lo_g * hi_g)
                lo_g, hi_g = (g_, hi_g) if sum(ms_weights(g_).values()) > Bx else (lo_g, g_)
            return math.sqrt(lo_g * hi_g)
        XUP = 1.0
        GSTAR = solve_g(B)
        def erc_targets(Bx, g=None):
            """Kilian 2026-12-09 card 'Risk parity, no ceiling': ERC (erc.py) on the held names plus today's new buys; the held
            names' shares rescaled to Bx, each clipped at capw (capped weight stays in cash, as audit/kelly_sizing_1209 tested),
            The turnover penalty (turnover_lambda) is not applied to the target itself: the trade band (solve_one_) and the
            ladder (target_shares) carry it, so a trade still has to clear it."""
            act = [s for s in held if not hv_exit(s, S[s])]
            r_ = erc.weights(act + list(fixed_new), cov); th = sum(r_[s] for s in act)
            return {s: min(r_[s] / th * Bx, capw[s]) if s in act and th > 0 else 0.0 for s in held}
        if ERC_: import erc
        wT = (erc_targets(B, GSTAR) if ERC_ else ms_weights(GSTAR)) if B > 1e-9 else {s: 0.0 for s in held}
        # Kilian 2026-11-04 card 'Reserve blocks buys only' (after the BKNG exit made the 10th-name slot squeeze AVGO into a
        # trim right after a buy): the slot caps adds only. A held name's target never goes below the lesser of what it holds
        # and its target without the slot, so the reserve alone never makes a trim.
        if SLOT:
            B_ns = min(sum(w_mv[s] for s in held), max(1 - RESERVE, 0))
            G_NS = solve_g(B_ns); wNS = (erc_targets(B_ns, G_NS) if ERC_ else ms_weights(G_NS)) if B_ns > 1e-9 else {s: 0.0 for s in held}
            raised = {s: min(W0N[s], wNS[s]) for s in held if min(W0N[s], wNS[s]) > wT[s] + 1e-12}
            for s, f_ in raised.items(): wT[s] = f_
            sizing['slot_trim_floor'] = {s: round(f_ * W / S[s], 2) for s, f_ in raised.items()}  # names the slot would have trimmed
        # Kilian 2026-11-05 cards ('50% of stocks, buys only'; ai_cap.py): when the targets (held names plus today's new buys)
        # put AI names above the cap, each held AI name's planned add (target above what it holds) shrinks in proportion
        # until AI is at the cap; a target never goes below the shares held, so the cap alone never trims. The freed weight stays in cash.
        _A, _T, _sh = ai_cap.share(dict(wT, **fixed_new), AI)
        if _sh is not None and _sh > AI_CAP:
            _room = {s: wT[s] - w0[s] for s in held if s in AI and wT[s] > w0[s]}; _tot = sum(_room.values())
            if _tot > 0:
                _f = min((_A - AI_CAP * _T) / (1 - AI_CAP) / _tot, 1.0)
                for s, v in _room.items(): AI_TGT[s] = dict(uncapped=wT[s], capped=wT[s] - _f * v); wT[s] = AI_TGT[s]['capped']
        sizing['ai_cap_targets'] = {s: dict(target_shares_uncapped=round(v['uncapped'] * W / S[s], 2), target_shares=round(v['capped'] * W / S[s], 2),
                                            dollars_cut=round((v['uncapped'] - v['capped']) * W, 2)) for s, v in AI_TGT.items()}
        x_ = ms_weights(1.0, cap=False, extra=False); tx = sum(x_.values())
        tang = {s: x_[s] / tx if tx else 0.0 for s in held}  # the held names' own long-only tangency, no caps
        def sh_of(ww):  # Sharpe of a set of weights (mu_eff, model covariance), on the invested money
            ks = [k for k in ww if ww[k] > 0]; t_ = sum(ww[k] for k in ks)
            if t_ <= 0: return None
            v_ = math.sqrt(sum(ww[a] * ww[b] * cov(a, b) for a in ks for b in ks)) / t_
            return round((sum(ww[k] * mu[k] for k in ks) / t_ - rf) / v_, 4) if v_ else None
        # Kilian 2026-12-01 05:35Z card 'Step 0.10, up to 90%' (vol_target.py; audit/vol_cap_strength_1130/upx_results.txt): with
        # x above 1 (book vol under 20%) every held name's target is x times its normal target (after the slot and AI cap), at
        # most its hard cap (15% ceiling, stop budget), and the held names together at most 1 - reserve - slot (90%); gamma* / x
        # keeps those targets the mean-variance optimum, so the descent neither trims nor adds past them. Idle cash funds it.
        if VT_X is not None and VT_X > 1 + 1e-9 and VTS0['mode'] == 'live':
            XUP = float(VT_X); VT['x'] = XUP; VT['row'] = VT_ROW if VT_ROW is not None else vol_target.row_in_force(date, cfg)
            sizing['target_weight_normal'] = {s: wT[s] for s in held}; sizing['target_shares_normal'] = {s: round(wT[s] * W / S[s], 2) for s in held}
            sizing['gamma_star_normal'] = round(GSTAR, 4)
            up = {s: min(wT[s] * XUP, max(capw[s], wT[s])) for s in held}
            room = max(1 - RESERVE - SLOT, 0); tot_ = sum(up.values())
            if tot_ > room and tot_ > sum(wT.values()):  # never past 90%: shrink the extra in proportion
                f_ = max(room - sum(wT.values()), 0) / (tot_ - sum(wT.values())); up = {s: wT[s] + f_ * (up[s] - wT[s]) for s in held}
            wT = up; GSTAR = GSTAR / XUP
            sizing['vol_target_scale'] = {s: round(XUP, 4) for s in held}
        if ERC_:  # 2026-12-09: the return at which the risk-parity targets are the mean-variance optimum at gamma*, so the tax band,
            # ladder, flips and add test (all gradient-based) centre on the risk-parity target; flat in price (weight held, not dollars)
            _T = dict(wT, **fixed_new)
            MU_IMPL = {s: rf + GSTAR * sum(_T[j] * cov(s, j) for j in _T) for s in held}
            MU_SZ = {s: (lambda P, v=MU_IMPL[s]: v) for s in held}
            sizing['implied_mu'] = {s: round(v, 4) for s, v in MU_IMPL.items()}
        SZ.update(gamma=GSTAR, mu=dict(mu, **MU_IMPL), fixed=dict(wT, **fixed_new))
        if SLOT:  # 11-04 'Reserve blocks buys only': trims size without the slot
            SZ.update(gamma_ns=G_NS, fixed_ns=dict(wNS, **fixed_new))
            if ERC_: SZ['mu_ns'] = {s: rf + G_NS * sum(dict(wNS, **fixed_new)[j] * cov(s, j) for j in dict(wNS, **fixed_new)) for s in held}
        sizing.update(cash_reserve=RESERVE, tenth_name_slot=SLOT, invested_total_mv=round(B, 4), invested_total_target=round(sum(wT.values()), 4), gamma_star=round(GSTAR, 4),
                      target_weight={s: round(wT[s], 4) for s in held}, target_shares={s: round(wT[s] * W / S[s], 2) for s in held},
                      tangency_weight={s: round(tang[s], 4) for s in held}, cap_weight={s: round(capw[s], 4) for s in held},
                      mv_weight={s: round(w_mv[s], 4) for s in held}, mv_shares={s: round(w_mv[s] * W / S[s], 2) for s in held},
                      trim_pace_shares=TRIM_PACE, sharpe_current=sh_of({s: w0[s] for s in held}),
                      sharpe_mv_target=sh_of({s: w_mv[s] for s in held}), sharpe_target=sh_of(wT), sharpe_tangency=sh_of(tang),
                      note='Sharpe ratios on market-value weights of the held names only (mu_eff, model covariance); the page figure is portfolio.json sharpe_combo (held at cost).')
        if getattr(A, 'ZERO_TARGET_HOLD', False):  # 2026-10-19 option (b): a target of 0 waits for the staged date or the next report
            import re
            try: EM = json.load(open(os.path.join(A.HERE, 'data', 'earnings_miss.json')))
            except Exception: EM = {}
            for s in held:
                if wT[s] * W / S[s] >= 0.5 or hv_exit(s, S[s]): continue  # source: ordinary rounding, half a share or more rounds to one
                c_ = []; st_ = (cfg.get('staged_entries') or {}).get(s)
                if isinstance(st_, dict) and st_.get('after') and today < st_['after']: c_.append((st_['after'], st_.get('event') or 'its staged date'))
                nr = (EM.get(s) or {}).get('next_report') if isinstance(EM.get(s), dict) else None
                if isinstance(nr, dict) and nr.get('date'):  # trims resume the day after the report
                    af = (dt.date.fromisoformat(nr['date']) + dt.timedelta(days=1)).isoformat()
                    if today < af: c_.append((af, f"earnings on {nr['date']}" + (f" {nr['timing']}" if nr.get('timing') else '')))
                if c_:
                    u, ev = min(c_, key=lambda x: x[0]); ev = re.sub(r'\s*\(.*$', '', ev)
                    ZHOLD[s] = dict(until=u, event=ev, note=f'held until {u} (target 0 under {"risk parity" if ERC_ else "max-Sharpe"}; review after {ev})')
            sizing['zero_target_hold'] = ZHOLD
    paced = {}
    def pace(w):  # max_sharpe: a trim toward a lower target sells at most TRIM_PACE shares a day (stop exits are not paced)
        if not MS: return
        for s in held:
            if s in ZHOLD:  # option (b): no trim before its date
                if w[s] < w0[s]: w[s] = w0[s]
                continue
            if not TRIM_PACE: continue
            fl = w0[s] - TRIM_PACE * S[s] / W
            if w[s] < fl - 1e-12 and not deal_exit(s, S[s]): paced[s] = w[s]; w[s] = fl  # 2026-11-16: deal exits are not paced
    if PROBE_BOOK is not None:  # swap_size.py: the held-name targets this book would get, at the x in force; nothing written
        if not MS: return None
        X_ = vol_target.current_x(date, cfg) if VTS0['mode'] == 'live' else 1.0
        _r = vol_target.row_in_force(date, cfg) if X_ < 1 else None  # 2026-11-30 'Cut by risk': each name at its own scale
        SC_ = {j: (vol_target.name_scale(j, _r, A.closes(j) or {}, date) if _r is not None and _r.get('scales') is not None else X_) for j in held}
        if X_ > 1: SC_ = {j: 1.0 for j in held}  # 2026-12-01 x above 1: wT was already re-solved at x (MS block)
        return dict(x=X_, scales=SC_, W=round(W, 2), spot={j: S[j] for j in held}, target_weight={j: wT[j] * SC_[j] for j in held},
                    target_shares={j: wT[j] * SC_[j] * W / S[j] for j in held}, ai_cap_targets=sizing.get('ai_cap_targets') or {},
                    cap_weight={j: capw[j] * SC_[j] for j in held})

    def run_plan():
        for it in range(8):
            w, act = descend(); pace(w); new_plan = gains_of(w)
            if all(abs(new_plan.get(k, 0) - plan.get(k, 0)) < 1 for k in set(new_plan) | set(plan)): break  # tol-ok: solver plan iteration stops when no share count moves
            plan.clear(); plan.update(new_plan)
        return w, act
    # 2026-12-09 (thread 'Stop the band blocking vol-target trims'; audit/band_lambda_1209): risk trims never wait on the
    # tax/turnover band (solve_one, target_shares). Besides the caps:
    #  - vol-target step-down at x >= 1 (below 1 the x-scaled caps already trim in full): when x falls (e.g. 1.55 -> 1.14),
    #    each held name sells back to round(held x new / old), never below its new target (ceil), the mirror of the
    #    'Buy back right away' rule; the counts sit on the step's row (vol_target.set_trimback) until filled or the next step;
    #  - cash reserve: when the held names are above 1 - cash_reserve of the book, each sells back in proportion to that line,
    #    never below its target. Below these ceilings the band still governs (discretionary resizes).
    VTT = {}
    if MS and VTS0['mode'] == 'live':
        if VT_PASS1 is not None:
            _xn = max(float(VT_X if VT_X is not None else 1.0), 1.0)
            _so = lambda j: float((VT_PASS1.get('scales') or {}).get(j, VT_PASS1['x'])) or 1.0
            if float(VT_X if VT_X is not None else 1.0) >= 1 - 1e-9:
                VTT = {j: max(int(round(held[j]['shares'] * _xn / _so(j))), int(math.ceil(wT[j] * W / S[j] - 1e-9)))
                       for j in held if _so(j) > _xn + 1e-9}
                VTT = {j: n for j, n in VTT.items() if n < held[j]['shares']}
                if not LIVE_AS_OF: vol_target.set_trimback(date, VTT)
        else:
            VTT = vol_target.trimback_owed(date)[0]
        VTT = {j: max(int(n), int(math.ceil(wT[j] * W / S[j] - 1e-9))) for j, n in VTT.items() if j in held}
        VTT = {j: n for j, n in VTT.items() if n < held[j]['shares']}
        for j, n in VTT.items():
            RCEIL[j] = (n * S[j] / W, n, f"the book vol target stepped down: sells back to {n} sh (held x new x / old x, not below its target), not held back by the tax or turnover band")
        _hw = sum(w0[j] for j in held); _line = 1 - RESERVE
        if RESERVE and _hw > _line + 1e-9:
            for j in held:
                f_ = max(w0[j] * _line / _hw, wT[j])
                if f_ < w0[j] - 1e-12 and f_ < RCEIL.get(j, (9,))[0]:
                    RCEIL[j] = (f_, int(math.ceil(f_ * W / S[j] - 1e-9)), f"the held names are {_hw:.0%} of the book, above the {_line:.0%} line the {RESERVE:.0%} cash reserve sets: each sells back in proportion, not held back by the tax or turnover band")
        sizing['risk_ceilings'] = {j: dict(shares=v[1], why=v[2]) for j, v in RCEIL.items()}
    w, act = run_plan()
    # Book vol target (Kilian 2026-11-24 17:38Z card 'Build 20% vol target instead'; audit/dd_controls_1124 'vt 0.2/21';
    # vol_target.py). Pass 1 sizes normally; at the end the base book (held shares after today's trades plus today's new
    # buys, shares of the sizing book, cash at zero vol) gives the 21-day realized vol and x = min(1, 20% / vol), changed only
    # when it moves 0.10 or more. Mode 'live' with x < 1: main() runs again with VT_X = x, where every held target, the
    # ladder and the caps are x times normal (the same problem at gamma* / x with caps x cap), solved through the same tax
    # band; the freed money stays in the 4% sleeve. Mode 'shadow': x is worked out and shown, nothing is scaled.
    # LIVE_QUOTES runs take the close's x and never write.
    if VT_X is not None and VT_X < 1 - 1e-9:
        X = float(VT_X); VT['x'] = X; VT['row'] = VT_ROW
        if MS:
            # 2026-11-30 card 'Cut by risk, keep 20%' (audit/vol_cap_strength_1130): each held name's target is its own scale
            # s times normal (sx), enforced as a 'vol_target' cap at s x its normal target (caps()); gamma* and the other names'
            # fixed weights stay at normal sizing, so a name with s = 1 (a calm name) keeps its normal target. Rows from before
            # the change carry no scales and size every name at x, as before.
            sizing['target_weight_normal'] = dict(sizing['target_weight']); sizing['target_shares_normal'] = dict(sizing['target_shares'])
            sizing['gamma_star_normal'] = sizing['gamma_star']
            WTN.update({j: wT[j] for j in held})
            for j in held: wT[j] *= sx(j)
            for j in AI_TGT: AI_TGT[j] = {k: v * sx(j) for k, v in AI_TGT[j].items()}
            sizing.update(invested_total_target=round(sum(wT.values()), 4),
                          target_weight={j: round(wT[j], 4) for j in held}, target_shares={j: round(wT[j] * W / S[j], 2) for j in held},
                          cap_weight={j: round(v * sx(j), 4) for j, v in sizing['cap_weight'].items()},
                          vol_target_scale={j: round(sx(j), 4) for j in held})
        else:
            SZ['gamma'] = GAMMA / X
        paced.clear(); w, act = run_plan()
    # Kilian 2026-11-24 card 'Buy back right away' (audit/vt_addrule_1124: the add rules cost 0.6 pt a year vs buying back):
    # when x steps up, each held name buys back to min(held x new / old, x times its target) at once, without Entry below
    # or the add Sharpe test; news, expected-miss, tape, rerun, driver-model, deal and AI-cap holds still apply. The counts
    # sit on the step's row (data/vol_target.json buyback) until filled or the next step, so the hourly runs keep them.
    VTB = {}
    if MS and VTS0['mode'] == 'live':
        _so = lambda j: float((VT_PASS1.get('scales') or {}).get(j, VT_PASS1['x'])) or 1.0  # the scale the holding was sized at
        if VT_PASS1 is not None and any(sx(j) > _so(j) + 1e-9 for j in held):  # 2026-11-30 'Cut by risk': per-name buy-back
            VTB = {j: min(int(round(held[j]['shares'] * sx(j) / _so(j))), int(math.floor(wT[j] * W / S[j] + 1e-9))) for j in held if sx(j) > _so(j) + 1e-9}
            VTB = {j: n for j, n in VTB.items() if n > held[j]['shares']}
            if not LIVE_AS_OF: vol_target.set_buyback(date, VTB)
        else:
            VTB = vol_target.buyback_owed(date)[0]
        VTB = {j: min(n, int(math.floor(wT[j] * W / S[j] + 1e-9))) for j, n in VTB.items() if j in held}
        VTB = {j: n for j, n in VTB.items() if n > held[j]['shares']}
    first = {s: solve_one(s, w0)[1:] for s in held}  # each name's own read at today's book

    # implied gamma: risk aversion at which the current book (before trades) is mean-variance optimal (least squares)
    num = sum(sum(w0[j] * cov(i, j) for j in w0) * (mu_raw[i] - rf) for i in held)
    den = sum(sum(w0[j] * cov(i, j) for j in w0) ** 2 for i in held)
    gamma_impl = num / den if den else None

    summary = []
    plan_final = {}
    FINAL = {}  # today's trade in shares per held name (AI cap picture, runs/DATE/ai_cap.json)
    for s in held:
        a_, *_ = act[s]; sh = -held[s]['shares'] if a_ == 'exit' else max(int(round((w[s] - w0[s]) * W / S[s])), -held[s]['shares'])
        if sh < 0: plan_final[s] = -sh * (S[s] - held[s]['cost_basis'] / held[s]['shares'])
    plan.clear(); plan.update(plan_final)
    # gain harvest: sell and immediately rebuy shares whose gain is cheaper to realize now than later (no wash-sale rule
    # for gains). Take a share when this year's extra tax on it is below the present value of the tax it saves later.
    harvest, hv_gain = {}, dict(plan_final)
    for s in sorted(held, key=lambda k: -(S[k] - held[k]['cost_basis'] / held[k]['shares'])):
        left = held[s]['shares'] + min(int(round((w[s] - w0[s]) * W / S[s])), 0) if act[s][0] != 'exit' else 0
        gps = S[s] - held[s]['cost_basis'] / held[s]['shares']
        if gps <= 0 or left <= 0 or v_later <= 0: continue
        n, tx = 0, 0.0
        for _ in range(int(left)):
            trial = dict(hv_gain); trial[s] = trial.get(s, 0) + gps
            dtax = tax_of(trial) - tax_of(hv_gain)
            if dtax + 2 * spread * S[s] >= gps * v_later: break
            hv_gain = trial; n += 1; tx += dtax
        nb = n * gps * v_later - tx - 2 * spread * S[s] * n
        if n and nb > 0: harvest[s] = dict(shares=n, gain=round(n * gps, 2), tax_now=round(tx, 2),
                                pv_tax_saved_later=round(n * gps * v_later, 2), net_benefit=round(nb, 2))
    # Price-only decider (Kilian 2026-09-29): with the research held fixed in dollars (no fresh catalyst), the
    # quarter-Kelly share count as a function of the name's own price, the rest of the book at today's suggested
    # weights. Acting only when the change is worth at least MIN_TRADE of wealth keeps it from churning.
    MIN_TRADE = cfg.get('min_trade_share_of_wealth', 0.005)
    for s in alloc: mu_at[s] = eff_curve(s)
    cash_w = max(1 - sum(w.values()), 0)
    # Kilian 2026-10-14 20:57Z ("resize them to only be based on the size of the active book (not the uninvested cash)"):
    # the price levels below are measured on the stock book (held stocks at market plus today's suggested buys), not on
    # the $24k sizing book. Today's plan (the joint solve above) and the cash that funds adds stay on the sizing book.
    # On the stock book one share is a bigger slice, so the quarter-Kelly count and the tax no-trade band (in shares)
    # move by a whole share on a smaller price move.
    LEVEL_BOOK = os.environ.get('REVIEW_LEVEL_BOOK') or cfg.get('level_book', 'stock')
    Wd = sum(held[j]['shares'] * S[j] for j in held) + sum(alloc[j]['dollars'] for j in alloc) if LEVEL_BOOK == 'stock' else W
    wd = {j: w[j] * W / Wd for j in w}  # today's planned weights as shares of that book

    MU_D = lambda s: (MU_SZ if MS and s in held else mu_at)[s]  # max_sharpe: held names re-priced on the mu_eff curve (ERC 2026-12-09: the implied return)

    def ms_target(s, P, ns=False):
        """max_sharpe (Kilian 2026-10-19): the Sharpe-optimal target in shares at price P, unrounded and before caps: the
        name re-priced on its mu_eff curve (research fixed in dollars), the other names at their targets, $24k book.
        ns=True: the same without the 10th-name slot (gamma and targets sized to 1 - cash reserve), used for trims only."""
        g_, fx = (SZ['gamma_ns'], SZ['fixed_ns']) if ns and SZ.get('gamma_ns') else (GSTAR, SZ['fixed'])
        W_ = W + held[s]['shares'] * (P - S[s])
        others = sum(v * cov(s, j) for j, v in fx.items() if j != s) * W / W_
        m_ = SZ['mu_ns'][s] if ns and SZ.get('mu_ns') else MU_SZ[s](P)  # 2026-12-09 ERC: the implied return (target held as a weight)
        return (m_ - rf - g_ * others) / (g_ * sig[s] ** 2) * W_ / P, W_

    def raw_shares(s, P):
        """Unrounded quarter-Kelly share count at price P (before caps), the rest of the book at today's weights."""
        own = held[s]['shares'] if s in held else 0
        W_ = Wd + own * (P - S[s])  # the level book moves with the name's own price
        others = sum(wd[j] * cov(s, j) for j in wd if j != s) * Wd / W_
        return (mu_at[s](P) - rf - GAMMA * others) / (GAMMA * sig[s] ** 2) * W_ / P, W_

    def target_shares(s, P, base, penalty=None):  # penalty: the turnover penalty to use, LAMB unless given (0 only for marginal.at_last)
        """Today's suggested size, scaled by how much the Kelly size changes between today's price and P (so the
        decider agrees with today's suggestion at today's price), then capped like a new position."""
        r = res[s]; lamb = LAMB if penalty is None else penalty
        if s in TPX and P >= TPX[s]: return 0  # expected-value take-profit: full exit (Kilian 2026-10-29)
        if s in ACQX: return 0  # 2026-11-16: stock deal whose acquirer fails our buy rules
        if hv_exit(s, P): return 0  # tax-loss harvest (tax_harvest.py) tax-loss harvest: the whole position is sold
        if MS and s in held:  # Kilian 2026-10-19: the Sharpe-optimal target itself at P (not today's plan rescaled), so a
            # name below its target trims only once the target falls below the shares held; same tax band as today's plan
            n, W_ = ms_target(s, P)
            if n < held[s]['shares'] and SZ.get('gamma_ns'):  # 11-04 card 'Reserve blocks buys only': the slot never trims;
                n_ns, _ = ms_target(s, P, ns=True)  # below the shares held, the target is the one without the slot
                n = max(n, min(n_ns, held[s]['shares']))
            if n < held[s]['shares']:  # + the turnover penalty (LAMB, as in ms_weights and solve_one_)
                n = min(n + (sell_cost(s, P)[0] + lamb) / (GSTAR * sig[s] ** 2) * W_ / P, held[s]['shares'])
            elif n > held[s]['shares'] and lamb:  # 2026-12-01: an add, too, only past the turnover penalty (ms_weights soft threshold)
                n = max(n - lamb / (GSTAR * sig[s] ** 2) * W_ / P, held[s]['shares'])
            if s in AI_TGT and n > held[s]['shares']:  # 2026-11-05 AI cap: an add stops at the capped target's dollars (buys only)
                n = min(n, max(held[s]['shares'], AI_TGT[s]['capped'] * W / P))
        else:
            n0, _ = raw_shares(s, S[s]); n1, W_ = raw_shares(s, P)
            # scale today's size by the relative change in the Kelly size (Kilian 2026-10-02: an additive change took the
            # uncapped Kelly slope, several times today's capped size, and trimmed AVGO on a 2% move)
            n = base * n1 / n0 if n0 > 0 and n1 > 0 else (base + (n1 - n0) if n0 > 0 else base)
            if s in held and n < held[s]['shares']:  # a trim must also clear the tax on the gain (sell_cost, per year)
                n = min(n + sell_cost(s, P)[0] / (GAMMA * sig[s] ** 2) * W_ / P, held[s]['shares'])
        c_ = caps(s, P); sb = c_.pop('stop_budget', None)
        lim = min(c_.values()) * W_ / P
        if sb is not None:  # the stop budget stays a share of total wealth (the $24k book), not of the level book
            lim = min(lim, sb * (W + (held[s]['shares'] if s in held else 0) * (P - S[s])) / P)
        n = min(max(n, 0), lim)
        if s in RCEIL: n = min(n, RCEIL[s][1])  # 2026-12-09 risk ceiling (vol-target step-down owed, cash reserve): past the band
        n = int(math.floor(n + 0.5))  # round, not truncate, so a tiny move does not drop a whole share; source: ordinary rounding to the nearest share
        if n > base:
            if r['target'] <= P: return base  # entry gate: no adds unless the target is above the price
            n = min(n, base + int(cash_w * W // P))  # adds limited to the cash left after today's plan
        return n

    dec = {}
    # AI cap (2026-11-05): room for AI adds in dollars, from the held book at today's prices plus today's new buys
    AIH = ai_cap.headroom(dict({j: held[j]['shares'] * S[j] for j in held}, **{j: alloc[j]['dollars'] for j in alloc}), AI, AI_CAP)
    AI_HELD = {}  # {SYM: shares the cap held back from today's 'now' add}
    for s in names:
        if s in cfg.get('decider_exclude', []) or (res[s].get('method') or {}).get('special_situation'): continue  # deal-driven value (GPRO): price action says nothing
        base = int(round(w[s] * W / S[s]))
        grid = sorted({round(S[s] * (1 + x / 100), 2) for x in range(-35, 51)} | {res[s]['stop_loss']})
        sched = [(P, target_shares(s, P, base)) for P in grid]
        step = lambda P: max(1, math.ceil(MIN_TRADE * Wd / P))
        # noise floor (Kilian 2026-10-02): no trigger inside one week's one-sigma implied move, so a normal day or two
        # of drift with no news never flips a signal
        nf = (res[s].get('iv30') or sig[s]) * math.sqrt(cfg.get('noise_floor_days', 5) / 252)
        up = next(((P, n) for P, n in sched if P > S[s] * (1 + nf) and base - n >= step(P)), None)
        dn = next(((P, n) for P, n in reversed(sched) if P < S[s] * (1 - nf) and n - base >= step(P)), None)
        zero_t = MS and s in held and target_shares(s, S[s], base) == 0  # 2026-10-19: Sharpe-optimal target already 0
        if s in ZHOLD: up = None  # option (b): no trim level before the hold date (the page says 'held until')
        ex = next((P for P, n in reversed(sched) if P < S[s] and n == 0 and base > 0), None) if not zero_t else None
        fx = next((P for P, n in sched if P > S[s] and n == 0), None) if base > 0 and not zero_t else None  # full exit above spot (take-profit rule); none when the target is already 0 (trimmed a share a day, TP stays q75)
        pick = [round(S[s] * (1 + x / 100), 2) for x in (-20, -10, 0, 10, 20)]
        m1 = (res[s].get('iv30') or sig[s]) * math.sqrt(21 / 252)  # one-month one-sigma move: beyond it, check for news first
        chk = lambda P: abs(P / S[s] - 1) > m1  # tol-ok: threshold a big price move flags the order for review
        dec[s] = dict(base_shares=base, min_trade_share_of_wealth=MIN_TRADE,
                      next_trim=dict(price=up[0], shares=up[1], news_check=chk(up[0])) if up else None,
                      next_add=dict(price=dn[0], shares=dn[1], news_check=chk(dn[0])) if dn else None,
                      one_month_sigma=round(m1, 4), noise_floor=round(nf, 4),
                      exit_below=ex if ex and dn is None else None,
                      full_exit=fx,
                      ladder=[dict(price=P, shares=target_shares(s, P, base), news_check=chk(P)) for P in pick],
                      schedule=[dict(price=P, shares=n) for P, n in sched],
                      note='Target shares at each price with the research fixed in dollars (no fresh catalyst); '
                           'act only when the change is worth at least MIN_TRADE of wealth.')
        json.dump(dict(symbol=s, as_of=date, spot=S[s], **dec[s]), open(os.path.join(A.HERE, 'runs', date, s, 'decider.json'), 'w'), indent=1)
        print(f"{s:6} decider: size {base} sh, held {held[s]['shares'] if s in held else 0} sh; trim above {up}; add below {dn}; ladder {[(d['price'], d['shares']) for d in dec[s]['ladder']]}")

    # Take-profit for held names (Kilian 2026-10-29 card 'Expected value vs cash', replacing the 2026-10-06 last-share rule
    # with its q75 fallback): TPX, where the 12-month expected value no longer beats the cash sleeve. target_shares is 0 at
    # or above it, so the decider's full exit and the next-share table's last trim sit there. take_profit_q75 and
    # reward_risk (q75-based, used by the conviction rubric) stay.
    import combine as _cb
    for s in held:
        r = res[s]; rp = os.path.join(A.HERE, 'runs', date, s, 'result.json')
        if 'take_profit_q75' not in r: r['take_profit_q75'] = r['take_profit']; r['p_touch_tp_q75'] = r.get('p_touch_tp')
        tp = TPX[s]
        sf = _cb.exact_sf(r)  # exact pool since 2026-12-07 (Kilian card 'Exact, off the grid')
        Th = json.load(open(os.path.join(A.HERE, 'priors', CARRY.get(s, date), f'{s}.json')))['horizon_years']  # not T: sell_cost spreads over T years
        r.update(take_profit=tp, take_profit_basis='expected value: the price where the 12-month expected return (research fixed in dollars, options leg moving with the price) falls to the 4% cash rate (full exit)',
                 p_touch_tp=round(_cb.touch_prob(r['spot'], tp, Th, sf, r['target']), 3) if tp > r['spot'] else 1.0)
        if r.get('position'): r['position']['to_take_profit'] = round(r['position']['shares'] * (r['take_profit'] - r['spot']), 2)
        if s not in CARRY: json.dump(r, open(rp, 'w'), indent=1)  # a stale carry writes no result.json for DATE (it is not a re-mark)

    # Invested-basis book Sharpe, as allocate.py scores new buys (Kilian 2026-10-03): held names at cost, today's suggested
    # and committed buys (portfolio.json sharpe_combo: staged new names, open limit orders) at their dollars; cash left out.
    _pf = os.path.join(A.HERE, 'runs', date, 'portfolio.json')
    _pc = json.load(open(_pf)) if os.path.exists(_pf) else {}
    sdol = {x: held[x]['cost_basis'] for x in held}
    sdol.update({x: alloc[x]['dollars'] for x in alloc})
    for x, c_ in ((_pc.get('sharpe_combo') or {}).get('committed') or {}).items():
        if x in res and x not in sdol: sdol[x] = c_['shares'] * c_['price']
    for x in sdol:
        if x not in mu: mu[x] = (CONV.get(x) or {}).get('mu_eff', A.moments(res[x])[0]); sig[x] = A.moments(res[x])[1]
    def book_sharpe(dol):
        tot = sum(dol.values()); ks = list(dol); w_ = {k: dol[k] / tot for k in ks}
        v_ = math.sqrt(sum(w_[a_] * w_[b_] * rho(a_, b_) * sig[a_] * sig[b_] for a_ in ks for b_ in ks))
        return (sum(w_[k] * mu[k] for k in ks) - rf) / v_ if v_ else -1e9
    def sharpe_add(s, n):
        sh0 = book_sharpe(sdol); best = (0, sh0)
        for k in range(1, n + 1):
            v = book_sharpe(dict(sdol, **{s: sdol[s] + k * S[s]}))
            if v > best[1] + 1e-9: best = (k, v)
        return best[0], best[1], sh0
    sharpe_adds = {}

    # Next marginal share (Kilian 2026-10-08: "i should be able to clearly see when to add/trim the next marginal share
    # for each name"). From the shares actually held, the price at which the decider's target count first drops by one
    # trade lot (trim) or rises by one (add), on a 0.25% grid, research fixed in dollars. No level
    # sits inside a normal week's implied move unless the signal already holds at today's price. An add must also raise
    # the invested-basis book Sharpe at that price (Kilian 2026-10-07 card "Sharpe test"), else the scan keeps going down.
    # The 1%-of-wealth minimum used by next_trim/next_add does not apply here.
    def sharpe_at(s, P, k):
        keep = mu[s]; mu[s] = mu_true_at[s](P)  # Kilian 2026-10-09 'go': was mu_at (sizing return, options part doubled for half Kelly), which passed adds the book test fails
        try: return book_sharpe(dict(sdol, **{s: sdol[s] + k * P})) - book_sharpe(sdol)
        finally: mu[s] = keep
    # Kilian 2026-10-20 card 19:34Z "Whole-book test": with Sharpe-optimal sizing an add is tested on the whole book, as the
    # targets are set: utility w'(mu_eff - rf) - GSTAR/2 w'Sigma w with weights as shares of the $24k book at market value,
    # the 4% sleeve as the rest (allocate.ADD_TEST; 'invested_sharpe' rolls back to the stocks-only Sharpe at cost). The
    # stocks-only test ignored the cash and the 15% cap: at the 10-19 marks it stopped adds at ~39% in stocks because the
    # small ABT-heavy stock mix out-scored the capped target mix. Share counts stay capped by the target (15% ceiling).
    if MS and getattr(A, 'ADD_TEST', 'invested_sharpe') == 'whole_book':
        mdol = {x: held[x]['shares'] * S[x] for x in held}; mdol.update({x: v for x, v in sdol.items() if x not in held})
        MUB = dict(mu, **MU_IMPL) if ERC_ else mu  # 2026-12-09 ERC: adds tested on the implied return, so the test agrees with the risk-parity target
        def book_U(dol, W_=W):
            ks = list(dol)
            return (sum(dol[k] / W_ * (MUB[k] - rf) for k in ks)
                    - GSTAR / 2 * sum(dol[a_] * dol[b_] / W_ ** 2 * rho(a_, b_) * sig[a_] * sig[b_] for a_ in ks for b_ in ks))
        def sharpe_add(s, n):
            u0 = book_U(mdol); best = (0, u0)
            for k in range(1, n + 1):
                v = book_U(dict(mdol, **{s: mdol[s] + k * S[s]}))
                if v > best[1] + 1e-12: best = (k, v)
            return best[0], best[1], u0
        def sharpe_at(s, P, k):
            keep = MUB[s]; MUB[s] = MU_SZ[s](P)
            try:
                W_ = W + held[s]['shares'] * (P - S[s]); b_ = dict(mdol, **{s: held[s]['shares'] * P})
                return book_U(dict(b_, **{s: (held[s]['shares'] + k) * P}), W_) - book_U(b_, W_)
            finally: MUB[s] = keep
    # Kilian 2026-10-29 card 'Per-name noise band': a trim or add rung is at least max(floor, the name's own day-to-day target
    # noise) of total wealth, the noise being the rms daily change of its Sharpe-optimal target weight over the last
    # window_sessions close runs before D (runs/*/review_summary.json sizing.target_weight; measured median across held
    # names 1.0% of book, 10-19 to 10-28). A gap smaller than that is the model's own daily noise, not a signal. The
    # expected-value take-profit, the stop and the first add at Entry below are not bound by it.
    NB = cfg.get('min_trade_noise_band') or {}
    _past = sorted(p for p in glob.glob(os.path.join(A.HERE, 'runs', '*', 'review_summary.json')) if p.split(os.sep)[-2] < date)
    _tw = []
    for p in _past[-(int(NB.get('window_sessions', 10)) + 1):]:
        # Kilian 2026-11-30 card 'Keep 20%, fix the lot widening' (thread 'Evaluate the vol target'): the noise is measured on
        # the targets at normal sizing (each run's target_weight / the vol-target x it was sized at), so a vol-target step is
        # never counted as target noise (the 11-24/11-27 steps had widened T's lot 0.5% -> 1.8% of book).
        try:
            _j = json.load(open(p)); _x = float((_j.get('vol_target') or {}).get('x_applied') or 1.0) or 1.0
            _sc = ((_j.get('sizing') or {}).get('vol_target_scale')) or {}  # 2026-11-30 'Cut by risk': per-name scales
            _tw.append({k: v / (float(_sc.get(k) or _x) or 1.0) for k, v in (((_j.get('sizing') or {}).get('target_weight')) or {}).items()})
        except Exception: pass
    def noise_band(s):
        xs = [t[s] for t in _tw if s in t]
        dv = [b - a for a, b in zip(xs, xs[1:])]
        rms = math.sqrt(sum(v * v for v in dv) / len(dv)) if len(dv) >= int(NB.get('min_changes', 3)) else 0.0
        # 2026-11-30 (thread 'Explain low add-next levels'): the band is measured at normal sizing (above), and the targets the
        # rungs step along are x times normal under the vol target, so the band is applied at x times its normal size too
        # (the same population it was measured on; unscaled it made each lot 1/x too wide, 2.2x at x = 0.46).
        return max(float(NB.get('floor', 0.01)), rms) * XB, rms, len(dv)
    XB = 1.0  # set per name below (the name's vol-target scale, 2026-11-30 'Cut by risk')
    LOT0 = {}  # each held name's lot at the last price (the final sub-lot guard on today's trade below)
    BRK = {}  # runs/D/sizing_breakdown.json: why every held name's trim and add rungs sit where they do (one file per run)
    for s in held:
        if s not in dec: continue
        XB = sx(s)
        h, base = held[s]['shares'], dec[s]['base_shares']
        held_h0 = h  # the real holding (scan() is also run from other counts); the vol-target buy-back applies only to it
        band, band_rms, band_n = noise_band(s) if NB else (0.0, 0.0, 0)
        # Kilian 2026-11-16 card 'Fix sizing + 0.5% lot for capped': a name whose Sharpe-optimal target is pinned at its name
        # cap holds constant dollars, so a 1%-of-book lot needed a ~7-8% move per rung (T 11-13); its floor is capped_floor
        pinned = bool(NB) and MS and s in sizing.get('target_weight', {}) and sizing['target_weight'][s] >= sizing['cap_weight'][s] - 1e-4 > 0
        if pinned and NB.get('capped_floor') is not None: band = max(float(NB['capped_floor']), band_rms) * XB
        nf = dec[s]['noise_floor']; m1 = dec[s]['one_month_sigma']
        # Kilian 2026-11-30 ("why not just use actual vol" / "yes"): the lot is the number of shares the target moves over a
        # one-sigma one-week price move (IV30 x sqrt(5/252), the same move as the rung noise floor), half the gap between the
        # targets at P x (1 - nf) and P x (1 + nf), at today's vol-target sizing; at least one share. It replaces the measured
        # target-noise band, which was mostly the price moves themselves and was unmeasured for new names (INTC 11-30).
        def _tgt(P):  # the target in shares at P, capped like the real target (a capped name's target moves with its cap only)
            n, W_ = ms_target(s, P) if (MS and s in held) else raw_shares(s, P)
            try: n = min(n, min(caps(s, P).values()) * W_ / P)
            except (ValueError, ZeroDivisionError): pass
            return max(n, 0.0)  # 2026-11-30: the vol-target scale is in caps() (s x normal), so no second x here (was n x x)
        def vol_lot(P):
            return max(1, math.ceil(abs(_tgt(P * (1 - nf)) - _tgt(P * (1 + nf))) / 2 - 1e-9))
        lot = vol_lot
        def lot_why(P):  # sizing_breakdown.json: which term set the lot at P
            L_ = vol_lot(P)
            _fl = float(NB.get('capped_floor') if pinned and NB.get('capped_floor') is not None else NB.get('floor', 0.01)) if NB else 0.0
            by = (f'the target\'s move over a one-sigma one-week price move (IV30, {nf:.1%})' + (f' at x = {XB:.2f}' if XB < 1 else '')
                  if L_ > 1 else 'one share')
            return dict(lot=L_, set_by=by)
        _EX = {}  # sizing_breakdown.json: why each rung of the real holding's chains sits where it does (scan of held_h0 only)
        def level(P, n_after, lot_):  # trims step up in price, adds step down
            return dict(price=round(P, 2), shares=lot_, total_after=n_after,
                        pct_from_last=round(P / S[s] - 1, 4), now=P == S[s], big_move=abs(P / S[s] - 1) > m1)  # tol-ok: threshold a big price move flags the order
        _END = {}  # why the last scan's trim ('t') and add ('a') chains ended
        def scan(h, record=None, penalty=None):  # the trim and add chains from a holding of h shares (held[s] is set to h by the caller);
            # record=False writes no rung explanation; penalty replaces the turnover penalty (both only for marginal.at_last)
            rec = h == held_h0 if record is None else record; tgt = lambda P: target_shares(s, P, base, penalty)
            ex_t, ex_a = [], []; end_t = end_a = 'the scan range ends (60% from the last price)'
            def why_t(P, by, **k):  # rung explanation, parallel to out_t (only for the real holding)
                if rec: ex_t.append(dict(by=by, scan_price=round(P, 2), target_at_price=round(tgt(out_t[-1]['price']), 2), **k))
            out_t = []
            need = h
            for i in range(0, 241):  # up to +60%
                P = S[s] * (1 + 0.0025 * i)
                if len(out_t) >= 3 or need <= 0:
                    end_t = 'three rungs shown' if len(out_t) >= 3 else 'every share is sold'; break
                L = lot(P); goal = max(need - L, 0)
                if i == 0 and deal_exit(s, P):  # 2026-11-16 special situations fast lane: every share in one order today, not paced
                    out_t.append(dict(level(P, 0, need), deal_exit=deal_exit(s, P))); need = 0; why_t(P, 'tax-loss harvest: every share today (tax-loss harvest (tax_harvest.py))' if hv_exit(s, P) else 'deal exit: every share today (special situations)'); end_t = 'every share is sold'; break
                if i == 0:  # 2026-10-13 (Kilian 'yes'): every share the model already sells at today's price is one 'now' level
                    # (TJX 5 -> 0 showed 1 now and the rest pushed up to the noise floor); whole lots, never below 0
                    t0 = tgt(P)
                    # 2026-11-04 (Kilian: "why am i not selling nflx anymore if target is 19"): whole lots down to the target, not
                    # past it. ceil() overshot below the target whenever the gap was not a whole number of lots (NFLX 57 -> 22 with
                    # the target at 25), so the check below failed and no trim showed today at all; floor() stops at or above it
                    if t0 <= goal: goal = max(need - L * math.floor((need - max(t0, 0)) / L + 1e-9), 0) if t0 > 0 else 0
                    if s in ZHOLD and max(t0, 0) < need:  # option (b): target 0, the paced trims start on the hold date, none today
                        day = 0
                        while need > max(t0, 0) and len(out_t) < 3:
                            k_ = min(TRIM_PACE or need, need - max(t0, 0)); day += 1
                            out_t.append(dict(level(P, need - k_, k_), now=False, pace_day=day, held_until=dict(until=ZHOLD[s]['until'], reason=ZHOLD[s]['note']))); need -= k_  # 11-04: always {until, reason}; a bare date string blanked the page
                            why_t(P, f"zero-target hold: the target is {max(t0, 0)} sh, trims of {TRIM_PACE or 'all'} sh a day start {ZHOLD[s]['until']}", pace_day=day)
                        continue
                    if MS and TRIM_PACE and need - max(t0, 0) > TRIM_PACE:  # 2026-10-19: toward a lower Sharpe-optimal target, one
                        day = 0  # share a day at today's price ('now' is today's; pace_day 2, 3 are the next days)
                        while need > max(t0, 0) and len(out_t) < 3:
                            k_ = min(TRIM_PACE, need - max(t0, 0)); day += 1
                            out_t.append(dict(level(P, need - k_, k_), now=day == 1, pace_day=day)); need -= k_
                            why_t(P, f'trim pace: the target at today\'s price is {max(t0, 0)} sh, below the {h} held; {TRIM_PACE} sh a day toward it', pace_day=day)
                        continue
                if i and P >= TPX.get(s, float('inf')):  # the expected-value take-profit: every share left goes in one order there
                    out_t.append(level(max(TPX[s], out_t[-1]['price'] if out_t else 0), 0, need)); need = 0
                    why_t(P, f'expected-value take-profit {TPX[s]:.2f}: above it the 12-month expected return is below the cash rate, every share left goes'); end_t = 'every share is sold'; break
                if tgt(P) <= goal:
                    Pq = P if i == 0 else max(P, S[s] * (1 + nf), out_t[-1]['price'] if out_t else 0)
                    out_t.append(level(Pq, goal, need - goal)); need = goal
                    if rec:
                        by = ('now: the target at today\'s price is below the holding by at least one lot' if i == 0
                              else f'the target falls to {goal} sh (held less one lot) at {P:.2f}')
                        if Pq > P: by += (f', lifted to the one-week noise floor (+{nf:.1%})' if Pq == S[s] * (1 + nf) else ', lifted to the rung below it')
                        why_t(P, by)
            out_a = []
            have = h; gate_bound = not bar_ok(s, S[s])
            skip = {}  # prices where the target alone cleared one more lot but a test refused the add (since the last rung)
            def why_a(P, by, **k):
                if rec:
                    ex_a.append(dict(by=by, scan_price=round(P, 2), target_at_price=round(tgt(out_a[-1]['price']), 2),
                                     passed_over={k_: [round(v[0], 2), round(v[1], 2)] for k_, v in skip.items()} or None, **k)); skip.clear()
            for i in range(0, 241):  # down to -60%
                P = S[s] * (1 - 0.0025 * i)
                if len(out_a) >= 3:  # source: the same depth as the trim side above (out_t)
                    end_a = 'three rungs shown'; break
                L = lot(P); goal = have + L
                # Kilian 2026-12-02 card 'Skip buy-backs under one lot' (thread 'Fix T buy below lot size'): a buy-back smaller than
                # one lot is noise like any other add (T 72 -> 75 with a 7 sh lot); it is not shown, the normal add chain runs instead
                if i == 0 and VTB.get(s, 0) - h >= L and h == held_h0:  # 2026-11-24 vol target buy-back: one 'now' order, no Entry below / Sharpe test
                    out_a.append(dict(level(P, VTB[s], VTB[s] - h), vol_buyback=True)); have = VTB[s]
                    why_a(P, f'vol-target buy-back to {VTB[s]} sh after x rose (no Entry below or add test)'); continue
                if i == 0 and not getattr(A, 'ADD_PACE_SHARES', 1):  # Kilian 2026-10-20 card 'Buy to size': every share the model
                    # buys at today's price is one 'now' level, sized to the count with the best book Sharpe (strict test kept)
                    kmax = int(math.floor(tgt(P) + 1e-9)) - h
                    best = max(((sharpe_at(s, P, k), k) for k in range(L, kmax + 1)), default=(0, 0))  # at least one noise-band lot
                    if best[0] > 1e-9 and bar_ok(s, P):
                        out_a.append(level(P, h + best[1], best[1])); have = h + best[1]; why_a(P, f'buy to size now: {best[1]} sh is the count with the best book test (target {kmax + h} sh)')
                    continue
                if rec and tgt(P) >= goal:  # breakdown only: which test refuses an add the target alone would make
                    for k_, ok_ in (('whole-book add test (more shares lower the book utility)', sharpe_at(s, P, goal - h) > 1e-9),
                                    (f'Entry below (return to target not above the beta-adjusted {BAR.get(s) or 0:.1%})', bar_ok(s, P))):
                        if not ok_: skip[k_] = (skip[k_][0], P) if k_ in skip else (P, P)
                if tgt(P) >= goal and sharpe_at(s, P, goal - h) > 1e-9 and bar_ok(s, P):  # source: 1e-9 is floating-point noise around zero
                    Pq = P if i == 0 else min(P, S[s] * (1 - nf), out_a[-1]['price'] if out_a else P)
                    if i and gate_bound and A.BAR_BASIS == 'target' and not out_a:  # Kilian 2026-10-22 20:29Z 'yes': when the beta-return
                        # floor is what holds the add back, the first add sits where the floor opens (the page's Entry below, a fixed price),
                        # not a week's noise lower, and buys the whole gap to the target there in one order (Kilian 20:46Z 'yes');
                        # later rungs keep the noise rule
                        E = round((res[s]['target'] + divs.dps(s)) / (1 + BAR[s]), 2) - 0.01  # 2026-10-27: same Entry below as the page (yield at the entry price)
                        # Kilian 2026-11-16 card 'Fix sizing + 0.5% lot for capped' (thread 'Check T add/sell levels vs volatility'):
                        # the order at E is sized by the target AT E, not at the lower scan price P where the target first cleared
                        # one lot (T 11-13: 13 sh at 21.76 to 181 with the cap target there ~167, then a trim back at 22.18). Lifted
                        # to E only when the target at E clears a lot; otherwise the rung stays at P under the normal noise rule.
                        nE = int(math.floor(tgt(max(P, E)) + 1e-9))
                        if nE >= have + L: Pq = max(P, E); goal = nE; L = goal - have
                    out_a.append(level(Pq, goal, L)); have = goal
                    if rec:
                        if i == 0: by = 'now: the target at today\'s price is above the holding by at least one lot and both add tests pass'
                        elif 'E' in locals() and Pq == max(P, E) and Pq > P: by = f'Entry below {E:.2f}: the first add sits where the beta-adjusted return floor opens and buys the gap to the target there'
                        else:
                            by = f'the target rises to {goal} sh (held plus one lot) at {P:.2f} and both add tests pass'
                            if Pq < P: by += (f', lowered to the one-week noise floor (-{nf:.1%})' if Pq == S[s] * (1 - nf) else ', lowered to the rung above it')
                        why_a(P, by)
            if rec: _EX['t'], _EX['a'], _EX['end_t'], _EX['end_a'], _EX['skip_tail'] = ex_t, ex_a, end_t, end_a, {k_: [round(v[0], 2), round(v[1], 2)] for k_, v in skip.items()}
            _END.update(t=end_t, a=end_a)
            return out_t, out_a
        out_t, out_a = scan(h); stop = res[s]['stop_loss']
        # Kilian 2026-11-04/05 Reg T ("i cannot sell avgo today because of reg t"): a name with a lot bought on session B
        # shows no sell due on B or B+1 (cash account, T+1 settlement); its 'now' trims wait (regt.py). The session checked is
        # today in live mode, the next session in a nightly run (its levels are for that session).
        import regt
        from staged_dates import next_session
        RT = regt.sellable_from(held[s].get('lots'), today if LIVE_AS_OF else next_session(date))
        if RT:
            for x in out_t:
                if x.get('now'): x.update(now=False, held_until=dict(until=RT, reason=regt.reason(RT)))
        # Kilian 2026-11-03 (Fills tab 'buy/sell at or below' to follow the lot sizes): the same chains from the count the
        # next planned trim and the next planned add land on, so the page's next buy and sell are the model's own levels as soon as a planned lot is filled,
        # before the live run recomputes everything. Held shares and cost basis are set to that count for the scan (trims at
        # the average cost, adds at their rung prices), then restored.
        alt, keep = {}, held[s]
        for c in sorted({x[0]['total_after'] for x in (out_t, out_a) if x} - {h, 0}):  # the next lot each way (speed: 2 scans, not 6)
            cb = keep['cost_basis'] * c / h if c < h else keep['cost_basis'] + sum(x['shares'] * x['price'] for x in out_a if x['total_after'] <= c)
            held[s] = dict(keep, shares=c, cost_basis=cb)
            try: t_, a_ = scan(c)
            finally: held[s] = keep
            alt[str(c)] = dict(trim=[[x['price'], x['shares'], x['total_after']] for x in t_], add=[[x['price'], x['shares'], x['total_after']] for x in a_])
        st = (cfg.get('staged_entries') or {}).get(s)
        dec[s]['marginal'] = dict(held=h, trim=out_t, add=out_a, stop=stop, from_counts=alt,
                                  lot_rule=f'the target\'s move over a one-sigma one-week price move (IV30 {nf:.1%}): {lot(S[s])} sh at the last price', pinned_at_cap=pinned,
                                  noise_band=dict(min_trade=round(lot(S[s]) * S[s] / W, 4), week_sigma=round(nf, 4), basis='iv30_week', vol_target_x=round(XB, 4),
                                                  min_shares_at_last=lot(S[s])),
                                  staged_after=st['after'] if st and today < st['after'] else None,
                                  staged_event=st['event'] if st and today < st['after'] else None)
        if s in ZHOLD: dec[s]['marginal']['zero_target_hold'] = ZHOLD[s]  # option (b): page shows 'held until <date> ...'
        TH = (cfg.get('trim_hold_until') or {}).get(s)  # per-name trim hold to a date (Kilian 2026-10-20 card 'Hold to print': GOOGL)
        if TH and today < TH['until']:
            for x in out_t:
                if x.get('now') or x.get('pace_day'): x['now'] = False; x['held_until'] = TH
        if PENDING:  # trims wait for the open sizing card(s); the levels stay for reference
            for x in out_t:
                if x.get('now') or x.get('pace_day'): x['now'] = False; x['held_for_decision'] = PENDING[0].get('question') or PENDING[0]['id']
        if s in RERUN:  # adds and trims wait for the post-earnings rerun; the levels stay for reference
            dec[s]['marginal']['earnings_rerun'] = RERUN[s]
            for x in out_t + out_a:
                if x.get('now') or x.get('pace_day'): x['now'] = False; x['held_for_rerun'] = f"the post-print model update after the {RERUN[s].get('report_date')} earnings print"
        import last_print as _lp
        if not _lp.driver_model(s, res[s].get('research_as_of')):  # Kilian 2026-11-04 "stop recommending buys from names without driver models": adds and tranches wait for one
            dec[s]['marginal']['no_driver_model'] = True
            for x in out_a:
                if x.get('now') or x.get('pace_day'): x['now'] = False; x['held_for_rerun'] = 'a driver model (no buys without one)'
        if s in BM:  # 2026-10-19 'Add flag': the add levels pause until the block ends; the page's 'from <date>, after <event>' shows it
            bm = BM[s]; mg = dec[s]['marginal']
            mg['big_miss_block'] = dict(block_from=bm['block_from'], block_until=bm['block_until'], reason=bm['reason'], source=bm.get('source'))
            if bm['block_until'] is None:  # expected-miss hold with no report date (expected_miss.py 2026-12-21): until the results are
                # out, no resume day; an earlier staged date cannot end it, so it is cleared and the page shows this hold everywhere
                mg['adds_hold'] = "the quarter's results are out (expected-miss hold)"; mg['staged_after'] = None; mg['staged_event'] = None
                for x in out_a: x['now'] = False; x['held_for_rerun'] = mg['adds_hold']
            else:
                if not mg['staged_after'] or bm['block_until'] > mg['staged_after']:
                    mg['staged_after'] = bm['block_until']
                    mg['staged_event'] = f"the big-miss pause ({bm['reason']})"
                for x in out_a: x['paused_until'] = bm['block_until']; x['now'] = False
        if s in DEALS:  # 2026-11-16 special situations: no spread-only adds, none on a provisional entry
            db = deal_add_block(s, S[s]); dec[s]['marginal']['deal'] = dict(DINFO.get(s) or {}, add_block=db)
            for x in out_a:  # each add level is tested at its own price (the market-implied p moves with it)
                dbx = deal_add_block(s, x['price'])
                if dbx: x['now'] = False; x['held_for_rerun'] = dbx; x['deal_block'] = True
        if s in HB:  # tax-loss harvest (tax_harvest.py) wash-sale block around a tax-loss harvest: the add levels (and vol-target buy-backs) stay for reference, none is due
            dec[s]['marginal']['tax_harvest_block'] = HB[s]
            for x in out_a:
                if x.get('now') or x.get('pace_day'): x['now'] = False; x['held_for_rerun'] = f"the wash-sale window ends ({HB[s]['until']}, tax-loss harvest)"
        if s in TAPE:  # Kilian 2026-11-05 card 'Tape-triggered news hold': the add levels stay for reference, none is due
            dec[s]['marginal']['tape_hold'] = TAPE[s]
            for x in out_a:
                if x.get('now') or x.get('pace_day'): x['now'] = False; x['held_for_rerun'] = f"the {dt.date.fromisoformat(TAPE[s]['event']):%b %-d} sell-off news is traced to drivers"
        # 2026-11-25 (Kilian: "the model now wants me to buy more" of NVDA after his fills): the daily news check's material
        # hold (below, Kilian 2026-10-02) set today's trade to 0 but left the ladder's 'now' rungs due, so the page still said
        # "Buy 8 today". The same hold now applies here: adds and trims wait (levels kept), sell-all rungs (exits) do not
        _nj = os.path.join(A.HERE, 'runs', date, s, 'news.json')
        _nw = json.load(open(_nj)) if os.path.exists(_nj) else None
        if _nw and _nw.get('verdict') == 'material' and (res[s].get('research_as_of') or '') < date:
            dec[s]['marginal']['news_hold'] = dict(date=date, summary=str(_nw.get('summary') or '')[:300])
            for x in out_t + out_a:
                if (x.get('now') or x.get('pace_day')) and x.get('total_after') != 0:
                    x['now'] = False; x['held_for_rerun'] = f"the agents re-research the material news of {dt.date.fromisoformat(date):%b %-d}"
        if s in WASH:  # Kilian 2026-11-11: flag every add level while a loss sale's 30-day window is open (warning, no hold)
            dec[s]['marginal']['wash_sale'] = dict(WASH[s], note=wash_note(s))
            for x in out_a:
                if today <= WASH[s]['window_end']: x['wash_sale'] = WASH[s]['window_end']
        if s in AI and s in held:  # Kilian 2026-11-05 cards: the 'now' add keeps only the shares that fit under the AI cap
            for x in out_a:
                if not x.get('now'): continue
                k = min(x['shares'], int((AIH + 1e-6) // x['price']))
                if k < x['shares']:
                    AI_HELD[s] = AI_HELD.get(s, 0) + x['shares'] - k
                    dec[s]['marginal']['ai_cap'] = dict(cap=AI_CAP, held_back=AI_HELD[s], why=AI[s])
                    if k: x.update(shares=k, total_after=x['total_after'] - (x['shares'] - k), ai_cap_cut=x['shares'] - k)
                    else: x.update(now=False, held_for_rerun=f"the AI cap (AI names at most {AI_CAP:.0%} of the money in stocks; buys wait, nothing is trimmed)")
                AIH -= k * x['price']
        # Kilian 2026-12-02 ("you didn't fix lot size i still have buy 1 nvda"; card 'Skip buy-backs under one lot'): no due
        # rung trades less than one lot at its price, whatever cut it after the scan (AI cap NVDA 9 -> 1 sh, Reg T, holds);
        # a sell of every share left (total_after 0) is exempt. Such a rung is dropped (its reason goes to sizing_breakdown.json).
        SUBLOT = []
        for side, lst in (('t', out_t), ('a', out_a)):
            keep = []
            for i_, x in enumerate(lst):
                if (x.get('now') or x.get('pace_day')) and x.get('total_after') != 0 and 0 < x['shares'] < lot(x['price']):
                    SUBLOT.append(dict(side='trim' if side == 't' else 'add', price=x['price'], shares=x['shares'], lot=lot(x['price']),
                                       cut_by=[k for k in ('ai_cap_cut',) if x.get(k)] or None))
                else: keep.append(i_)
            if len(keep) < len(lst):
                if _EX.get(side) and len(_EX[side]) == len(lst): _EX[side] = [_EX[side][i_] for i_ in keep]
                lst[:] = [lst[i_] for i_ in keep]
        if SUBLOT: dec[s]['marginal']['sub_lot_dropped'] = SUBLOT
        LOT0[s] = lot(S[s])
        if MS and sizing.get('target_shares', {}).get(s) is not None:
            def _chain(side, n, cost, penalty):  # held shares and cost basis are set to that count for the scan, then put back
                keep = held[s]; held[s] = dict(keep, shares=n, cost_basis=cost)
                try: t_, a_ = scan(n, record=False, penalty=penalty)
                finally: held[s] = keep
                return (a_, _END['a']) if side == 'buy' else (t_, _END['t'])
            dec[s]['marginal']['at_last'] = at_last(h, sizing['target_shares'][s], held[s]['cost_basis'], LOT0[s], out_t, out_a, dec[s]['marginal'], _chain, bool(LAMB))
        # 2026-11-30 (Kilian 'how could this have been done faster', thread 'Make sizing levels self-explaining'): each rung's
        # breakdown, so 'why is this level low' is one read of runs/D/sizing_breakdown.json with nothing re-run
        _HK = ('held_until', 'held_for_decision', 'held_for_rerun', 'paused_until', 'ai_cap_cut', 'deal_block', 'wash_sale')
        def _rung(x, e):
            return dict(price=x['price'], shares=x['shares'], total_after=x['total_after'], pct_from_last=x['pct_from_last'], due_now=bool(x.get('now')),
                        **e, lot_at_price=lot_why(x['price']), holds={k: x[k] for k in _HK if x.get(k)} or None)
        _tn = sizing.get('target_shares', {}).get(s) if MS else None
        _tnn = (sizing.get('target_shares_normal') or {}).get(s, _tn) if MS else None
        _E = round((res[s]['target'] + divs.dps(s)) / (1 + BAR[s]), 2) - 0.01 if BAR.get(s) is not None else None
        _L0 = lot(S[s])
        _sum = (f"held {h} sh vs target {_tn:.1f} sh" + (f" ({XB:.2f} x {_tnn:.1f} at normal sizing)" if XB < 1 and _tnn is not None else '') if _tn is not None else f'held {h} sh') + \
               f"; lot {_L0} sh; " + (f"first add {out_a[0]['shares']} sh at {out_a[0]['price']:.2f} ({out_a[0]['pct_from_last']:+.1%}): {_EX['a'][0]['by']}" if out_a and _EX.get('a')
                                     else f"no add level: {_EX.get('end_a')}") + \
               (f"; first trim {out_t[0]['shares']} sh at {out_t[0]['price']:.2f} ({out_t[0]['pct_from_last']:+.1%})" if out_t else '; no trim level')
        BRK[s] = dict(summary=_sum, last=S[s], held=h, target_shares=_tn, target_shares_at_normal_sizing=_tnn,
                      held_vs_target=None if _tn is None else round(h - _tn, 2),
                      target_weight=sizing.get('target_weight', {}).get(s) if MS else None, cap_weight=sizing.get('cap_weight', {}).get(s) if MS else None,
                      pinned_at_cap=pinned, vol_target_x=round(XB, 4), turnover_lambda=float(cfg.get('turnover_lambda') or 0.0),
                      gamma_star=sizing.get('gamma_star') if MS else None, book=round(W, 2),
                      lot=dict(lot_why(S[s]), band=round(band, 4), target_noise_normal=round(band_rms, 4), changes=band_n, floor=NB.get('capped_floor' if pinned and NB.get('capped_floor') is not None else 'floor')),
                      noise_floor_one_week=nf, take_profit_ev=TPX.get(s), stop_loss=res[s]['stop_loss'], entry_below=_E,
                      entry_below_open_now=bar_ok(s, S[s]),
                      trim=[_rung(x, e) for x, e in zip(out_t, _EX.get('t', []))], trim_chain_ends=_EX.get('end_t'),
                      add=[_rung(x, e) for x, e in zip(out_a, _EX.get('a', []))], add_chain_ends=_EX.get('end_a'),
                      add_refused_below_last_rung=_EX.get('skip_tail') or None,
                      name_holds={k: v for k, v in dict(zero_target_hold=ZHOLD.get(s), trim_hold=(cfg.get('trim_hold_until') or {}).get(s) if today < ((cfg.get('trim_hold_until') or {}).get(s) or {}).get('until', '') else None,
                                                        open_sizing_card=bool(PENDING) or None, earnings_rerun=RERUN.get(s), big_miss=BM.get(s), tape_hold=TAPE.get(s), tax_harvest_block=HB.get(s),
                                                        news_hold=dec[s]['marginal'].get('news_hold'), no_driver_model=dec[s]['marginal'].get('no_driver_model'),
                                                        reg_t_sellable_from=RT, ai_cap=dec[s]['marginal'].get('ai_cap'), sub_lot_dropped=dec[s]['marginal'].get('sub_lot_dropped')).items() if v} or None)
        json.dump(dict(symbol=s, as_of=date, spot=S[s], **dec[s]), open(os.path.join(A.HERE, 'runs', date, s, 'decider.json'), 'w'), indent=1)
        print(f"{s:6} marginal: held {h}; trim {[(x['price'], x['shares'], x['total_after']) for x in out_t]}; add {[(x['price'], x['shares'], x['total_after']) for x in out_a]}")

    for s in held:
        r = res[s]; a, why, g, band = act[s]
        trade_sh = int(round((w[s] - w0[s]) * W / S[s]))
        if a == 'exit': trade_sh = -held[s]['shares']
        trade_sh = max(trade_sh, -held[s]['shares'])
        if a != 'exit':  # label from the net trade from today's book (the loop's last state sits on the band edge)
            a0, why0, g0, _ = first[s]
            a = 'trim' if trade_sh < 0 else 'add' if trade_sh > 0 else 'hold'
            why = why0 if a0 == a else (why0 + '; after the other trades' + (' it is still worth trimming' if a == 'trim' else ' it is worth adding' if a == 'add' else ' it sits inside the band'))
            g = g0
        nj = os.path.join(A.HERE, 'runs', date, s, 'news.json')  # daily news check (Kilian 2026-10-02, agents/news.md)
        news = json.load(open(nj)) if os.path.exists(nj) else None
        if news and news.get('verdict') == 'material' and a != 'exit' and (res[s].get('research_as_of') or '') < date:
            if trade_sh: why = f"{why}; on hold until the agents re-research a material development from today"
            trade_sh, a = 0, 'hold'
        st = (cfg.get('staged_entries') or {}).get(s)
        if st and trade_sh > 0 and today < st['after']:  # staged entry (Kilian 2026-10-01): the second tranche waits for the print
            trade_sh = 0
            a, why = 'hold', f"second tranche waits for {st['event']}; after it the model sizes the add on the $24k book (Kilian 2026-10-13: re-size, not the Oct 1 share count) if {st['condition']}"
        if trade_sh > 0 and a != 'exit' and not bar_ok(s, S[s]):  # Kilian 2026-10-22 00:47Z: beta-adjusted return floor on adds
            trade_sh, a = 0, 'hold'
            why = f"{why}; but no add: {'target return' if A.BAR_BASIS == 'target' else 'expected return'} {A.bar_return(s, mu_true_at[s](S[s]), res[s]['target'], S[s]):.1%} is not above its beta-adjusted return {BAR[s]:.1%}"
        if s in BM and a not in ('trim', 'exit'):  # Kilian 2026-10-19 card 'Add flag': no adds for 6 months after a big earnings miss
            if trade_sh > 0: trade_sh, why = 0, f"{why}; but no add: {BM[s]['reason']} (staged tranches too; trims and stops unchanged)"
            else: why = f"{why}; adds paused: {BM[s]['reason']}"
            a = 'hold'
        if s in HB and trade_sh > 0 and a != 'exit':  # tax-loss harvest (tax_harvest.py): no buy inside a tax-loss harvest's wash-sale window
            why = f"{why}; but no add: {HB[s]['why']}"; trade_sh, a = 0, 'hold'
        if s in TAPE and trade_sh > 0 and a != 'exit':  # Kilian 2026-11-05 card 'Tape-triggered news hold' (tape_hold.py)
            why = f"{why}; but no add: {TAPE[s]['why']}"; trade_sh, a = 0, 'hold'
        _th = (cfg.get('trim_hold_until') or {}).get(s)
        if _th and today < _th['until'] and trade_sh < 0 and a != 'exit':
            why = f"{why}; trim held until {_th['until']}: {_th['reason']}"; trade_sh, a = 0, 'hold'
        if s in RERUN and trade_sh and a != 'exit':  # Kilian 2026-10-21: adds and trims wait for the post-earnings rerun
            why = f"{why}; {'add' if trade_sh > 0 else 'trim'} on hold until the rerun after the {RERUN[s].get('report_date')} earnings print"; trade_sh, a = 0, 'hold'
        if PENDING and trade_sh < 0 and a != 'exit':  # Kilian 2026-10-20: a trim waits while a sizing card is open
            why = f"{why}; trim on hold until the open card is answered: {PENDING[0].get('question') or PENDING[0]['id']}"; trade_sh, a = 0, 'hold'
        if trade_sh > 0:  # Sharpe test for adds (Kilian 2026-10-07 card "Sharpe test"): an add to a held name must raise the
            # invested-basis book Sharpe, as a new buy must (allocate.py); shares by exhaustive search over 0..trade_sh
            k_best, sh_best, sh0 = sharpe_add(s, trade_sh)
            if k_best < trade_sh:
                why = (f"{why}; the Sharpe test caps it at +{k_best} sh (more shares lower the book's Sharpe)" if k_best
                       else f"{why}; but adding does not raise the book's Sharpe, so hold")
                trade_sh = k_best; a = 'add' if k_best else 'hold'
            sharpe_adds[s] = dict(proposed=int(round((w[s] - w0[s]) * W / S[s])), kept=k_best, base_sharpe=round(sh0, 4), sharpe_after=round(sh_best, 4))
            n_now = sum(x['shares'] for x in ((dec.get(s) or {}).get('marginal') or {}).get('add', []) if x.get('now'))
            if trade_sh > n_now:  # Kilian 2026-10-12 ("should i buy 1 or 2 tjx?"): one answer per name. The add today is capped
                # at what the next-share table says to buy at today's price; further shares wait for its lower levels.
                why = f"{why}; the next-share table buys +{n_now} sh now, the rest at its lower add levels" if n_now else f"{why}; the next-share table has no add at today's price, so hold"
                trade_sh = n_now; a = 'add' if n_now else 'hold'
        if s in AI_HELD and a != 'exit':  # Kilian 2026-11-05 cards: AI cap, buys only
            why = f"{why}; the AI cap holds back {AI_HELD[s]} sh (AI names at most {AI_CAP:.0%} of the money in stocks)"
        if trade_sh > 0 and s in WASH: why = f"{why}; {wash_note(s)}"  # Kilian 2026-11-11 wash-sale warning on adds
        # 2026-11-24 card 'Buy back right away': the vol target's buy-back is today's add when the table still has it due
        _nbb = sum(x['shares'] for x in ((dec.get(s) or {}).get('marginal') or {}).get('add', []) if x.get('now') and x.get('vol_buyback'))
        _blk = (news and news.get('verdict') == 'material' and (res[s].get('research_as_of') or '') < date) or (st and today < st['after']) or s in HB  # tax-loss harvest (tax_harvest.py): no buy-back inside a wash window
        if _nbb and a != 'exit' and not _blk and trade_sh < _nbb:
            trade_sh, a = _nbb, 'add'
            why = f"buy-back after the book vol target rose to x = {VT['x']:.2f}: back to {VTB[s]} sh at once (no Entry below or add Sharpe test; Kilian 2026-11-24 card 'Buy back right away')"
        if a != 'exit' and 0 < abs(trade_sh) < LOT0.get(s, 1) and held[s]['shares'] + trade_sh != 0:  # 2026-12-02 sub-lot guard (above)
            why = f"{why}; but {abs(trade_sh)} sh is under one lot ({LOT0[s]} sh), so hold"; trade_sh, a = 0, 'hold'
        FINAL[s] = trade_sh if a != 'exit' else -held[s]['shares']
        if MS:  # Kilian 2026-10-19: say where the Sharpe-optimal sizing wants the name
            nT = sizing['target_shares'][s]
            why = f"{why}; {TLBL} {nT:.1f} sh" + (f" (a trim sells {TRIM_PACE} sh a day toward it)" if s in paced and trade_sh < 0 else '')
            _bd = LAMB / (GSTAR * sig[s] ** 2) * W / S[s] if LAMB else 0.0  # Kilian 2026-12-09 (AMAT buy 1, target 5): say why the buy stops short
            if a != 'exit' and _bd and round(nT) > held[s]['shares'] + max(trade_sh, 0) and math.floor(nT - _bd + 1e-9) <= held[s]['shares'] + max(trade_sh, 0):  # the band, not another test, is what stops it
                _H = held[s]['shares'] + max(trade_sh, 0)
                why = f"{why}, {nT - _H:.1f} sh above the {_H} sh after today: a further add needs the target less the turnover penalty ({LAMB:.1%} a year per dollar moved, {_bd:.1f} sh here at today's price) to reach {_H + 1} sh, and it is {nT - _bd:.1f} sh"
            if s in ZHOLD: why = f"{first[s][1]}; {TLBL} 0 sh, but {ZHOLD[s]['note']}"
        cs, q, tau, lt = sell_cost(s, S[s])
        basis_ps = held[s]['cost_basis'] / held[s]['shares']
        g_trade = -trade_sh * (S[s] - basis_ps) if trade_sh < 0 else 0.0
        rest = {k: v for k, v in plan_final.items() if k != s}
        tax_now = tax_of(dict(rest, **{s: g_trade})) - tax_of(rest) if trade_sh < 0 else 0.0

        def book_at(P):
            W_ = W + held[s]['shares'] * (P - S[s]); ww = {j: w0[j] * W / W_ for j in w0}
            ww[s] = held[s]['shares'] * P / W_
            return ww, W_

        def flip(direction):
            for i in range(1, 800):
                P = S[s] * (1 + direction * 0.0025 * i)
                if P <= 0: return None
                ww, _ = book_at(P)
                _, a_, *_ = solve_one(s, ww, P, MU_D(s)(P))
                if direction > 0 and a_ in ('trim', 'exit'): return round(P, 2)
                if direction < 0 and a_ in ('add', 'exit'): return (round(P, 2), a_)
            return None

        up = flip(+1) if (a == 'hold' or a == 'add') and s not in ZHOLD else None  # option (b): held, no trigger
        dn = flip(-1) if a == 'hold' else None
        rdate = r.get('research_as_of') or date
        r0p = os.path.join(A.HERE, 'runs', rdate, s, 'result.json'); r0 = json.load(open(r0p)) if os.path.exists(r0p) else r
        S0, T0 = r0['spot'], r0['target']
        elapsed = max((dt.date.fromisoformat(date) - dt.date.fromisoformat(rdate)).days, 0) / 365
        progress = (S[s] - S0) / (T0 - S0) if T0 != S0 else None
        ex90 = None
        if T0 > S0:
            P = S0 + 0.9 * (T0 - S0); ww, W_ = book_at(P)
            nw, a90, why90, g90, _ = solve_one(s, ww, P, MU_D(s)(P))
            sh90 = max(int(round((nw - ww[s]) * W_ / P)), -held[s]['shares']) if a90 != 'hold' else 0
            if a90 == 'exit': sh90 = -held[s]['shares']
            tax90 = tax_of(dict(rest, **{s: -sh90 * (P - basis_ps)})) - tax_of(rest) if sh90 < 0 else 0.0
            ex90 = dict(price=round(P, 2), action=a90, reason=why90, shares=sh90, weight=round(ww[s], 4), new_weight=round(nw, 4),
                        mu=round(MU_D(s)(P), 4), tax=round(tax90, 2))
        out = dict(symbol=s, as_of=date, spot=S[s], shares=held[s]['shares'], cost_basis=held[s]['cost_basis'],
                   gain_fraction=round(q, 4), tax_rate=round(tau, 4), long_term=lt,
                   weight=round(w0[s], 4), suggested_weight=round(w[s], 4), action=a, reason=why, trade_shares=trade_sh,
                   tax_on_trade=round(tax_now, 2), gain_harvest=harvest.get(s), gradient=None if g is None else round(g, 4),
                   band=None if band is None else [round(band[0], 4), round(band[1], 4)],
                   mu=round(mu[s], 4), sigma=round(sig[s], 4), rf=rf, gamma=GAMMA, mu_before_conviction=round(mu_raw[s], 4), conviction=CONV.get(s),
                   staged_entry=st, big_miss_block=BM.get(s), tape_hold=TAPE.get(s), deal=DINFO.get(s) and dict(DINFO[s], exit=deal_exit(s, S[s]), add_block=deal_add_block(s, S[s])), wash_sale=WASH.get(s) and dict(WASH[s], note=wash_note(s)),
                   sizing=dict(mode=SIZING, **({k: sizing[k][s] for k in ('target_shares', 'target_weight', 'tangency_weight', 'cap_weight', 'mv_shares')} if MS else {}),
                               **(dict(gamma_star=sizing['gamma_star'], trim_paced=s in paced, zero_target_hold=ZHOLD.get(s)) if MS else {})), trim_above=up, add_below=dn[0] if dn and dn[1] == 'add' else None, exit_below=dn[0] if dn and dn[1] == 'exit' else None,
                   at_90pct_of_target=ex90, decider=dec.get(s), target=r['target'], take_profit=r['take_profit'], stop_loss=r['stop_loss'],
                   research_as_of=rdate, research_spot=S0, research_target=T0,
                   progress_to_target=None if progress is None else round(progress, 3), horizon_elapsed=round(elapsed, 3),
                   ahead_of_schedule=bool(progress is not None and progress >= 0.75 and elapsed <= 0.25 and T0 > S0),
                   tax_assumptions={k: v for k, v in tax.items() if k != 'lots'},
                   method=__doc__.split('\n\n')[0] if MS else 'Trim, hold or add for names already held: a tax-aware mean-variance rebalance with a no-trade band.')
        json.dump(out, open(os.path.join(A.HERE, 'runs', date, s, 'review.json'), 'w'), indent=1)
        summary.append(out)
        if s in BRK: BRK[s]['today'] = dict(action=a, trade_shares=trade_sh, reason=why)
        print(f"{s:6} {a:5} {trade_sh:+4d} sh  w={w0[s]*100:5.1f}% -> {w[s]*100:5.1f}%  g={g if g is None else round(g, 4)} band={band and [round(b, 4) for b in band]}  "
              f"tax=${tax_now:,.0f}  trim>{up} add<{dn}  90%: {ex90 and (ex90['action'], ex90['shares'], ex90['new_weight'], ex90['tax'])}")
    U = lambda ww: sum(ww[i] * (mu[i] - rf) for i in ww) - GAMMA / 2 * sum(ww[i] * ww[j] * cov(i, j) for i in ww for j in ww)  # reported at the base gamma
    if MS and LAMB:  # Kilian 2026-12-09 ("why buy 1 amat when target is 5 with 3 held"): the turnover penalty in shares at today's
        # price, the amount an add has to clear past the shares held (target_shares: n - LAMB / (GSTAR sig^2) W / P), so the page
        # can say why today's buy stops below the target
        sizing['add_band_shares'] = {s: round(LAMB / (GSTAR * sig[s] ** 2) * W / S[s], 2) for s in held}
        sizing['turnover_lambda'] = LAMB
    tot = dict(as_of=date, gamma=GAMMA, implied_gamma_of_current_book=None if gamma_impl is None else round(gamma_impl, 2),
               ce_before=round(U(w0), 4), ce_after=round(U(w), 4),
               tax_total=round(tax_of(plan_final), 2), realized_gain_total=round(sum(plan_final.values()), 2),
               gain_harvest=harvest, harvest_tax_total=round(sum(h['tax_now'] for h in harvest.values()), 2),
               harvest_net_benefit=round(sum(h['net_benefit'] for h in harvest.values()), 2),
               marginal_rate_after_trades=round(marginal(next(iter(held)), 1), 4) if held else None, book_mode=H.get("mode"), total_wealth=round(W, 2), tax_set_aside=H.get('tax_set_aside', 0), cash_left_for_adds=round(cash_left, 2),
               sharpe_test_adds=sharpe_adds, sizing=sizing, live_quotes_as_of=LIVE_AS_OF, tax_assumptions={k: v for k, v in tax.items() if k != 'lots'})
    # AI cap picture after today's trades (Kilian 2026-11-05 cards; ai_cap.py): read by rules_check.py and build_report.py
    _pf = (lambda p: json.load(open(p)) if os.path.exists(p) else {})(os.path.join(A.HERE, 'runs', date, 'portfolio.json'))
    _now = {j: held[j]['shares'] * S[j] for j in held}
    _aft = dict({j: (held[j]['shares'] + FINAL.get(j, 0)) * S[j] for j in held}, **{j: alloc[j]['dollars'] for j in alloc})
    _a0, _t0, _s0 = ai_cap.share(_now, AI); _a1, _t1, _s1 = ai_cap.share(_aft, AI)
    _new_cut = ((_pf.get('ai_cap') or {}).get('cut')) or []
    tot['ai_cap'] = dict(as_of=date, live_quotes_as_of=LIVE_AS_OF, cap=AI_CAP, basis=AIC.get('basis', 'gross'),
                         members={j: AI[j] for j in sorted(AI)}, ai_dollars_now=round(_a0, 2), stock_dollars_now=round(_t0, 2),
                         share_now=None if _s0 is None else round(_s0, 4), ai_dollars_after=round(_a1, 2), stock_dollars_after=round(_t1, 2),
                         share_after=None if _s1 is None else round(_s1, 4), room_after=round(ai_cap.headroom(_aft, AI, AI_CAP), 2),
                         held_back={j: dict(shares=n) for j, n in AI_HELD.items()}, new_buys_cut=_new_cut,
                         targets_cut=sizing.get('ai_cap_targets') or {}, target_dollars_cut=round(sum(v['dollars_cut'] for v in (sizing.get('ai_cap_targets') or {}).values()), 2))
    ai_cap.write(date, tot['ai_cap'])
    # Kilian 2026-11-11 wash-sale warning on adds: every open window, and whether today's plan buys into it (held adds and new buys)
    tot['tax_harvest'] = dict(rule='tax-loss harvest (tax_harvest.py)', due={j: {k: v[k] for k in ('hold_from', 'harvest_day', 'one_year', 'below', 'loss', 'why')} for j, v in HV.items()},
                              blocks=HB, buys_in_block={j: FINAL.get(j, 0) if j in held else (alloc.get(j) or {}).get('shares', 0) for j in HB
                                                        if (FINAL.get(j, 0) if j in held else (alloc.get(j) or {}).get('shares', 0) or 0) > 0})
    tot['wash_sales'] = {j: dict(WASH[j], note=wash_note(j), held=j in held, plan_buys=(FINAL.get(j, 0) if j in held else (alloc.get(j) or {}).get('shares', 0)) or 0)
                         for j in sorted(WASH)}
    for j, v in tot['wash_sales'].items():
        if v['plan_buys'] > 0: print(f"WASH SALE {j}: plan buys {v['plan_buys']} sh; {v['note']}")
    # Weighted effective bets (Kilian 2026-11-09 card 'Keep caps, show bets on page'; eff_bets.py): a number to watch on the page,
    # not a rule. Nothing reads it for sizing or checks. Computed on the book after today's trades, plus before if it differs.
    try:
        import eff_bets
        _eb = eff_bets.compute(_aft)
        if _eb:
            _e0 = eff_bets.compute(_now)
            for _k in ('last2y', 'stress'):
                if _eb.get(_k) and (_e0 or {}).get(_k): _eb[_k]['bets_now'] = _e0[_k]['bets']
        tot['eff_bets'] = _eb
    except Exception as _e:
        tot['eff_bets'] = dict(error=str(_e)[:200])
    # 2026-11-24 book vol target: decide x on the base book after today's trades (pass 1), or report the re-sized pass.
    # Base book = pass 1's book after today's trades / the x it ran at, i.e. the book at normal sizing (vol scales with x).
    VTS = vol_target.settings(cfg); RERUN_X = None
    if VTS['mode'] != 'off':
        if VT_PASS1 is not None:  # re-sized pass at the new x: same row, plus what the step changed against pass 1
            VTROW = VT_PASS1['row']
            tot['vol_target'] = dict(VTROW, applied=VT['x'] != 1, x_applied=round(VT['x'], 4), x_pass1=VT_PASS1['x'], scales_applied={j: round(sx(j), 4) for j in held}, scales_pass1=VT_PASS1.get('scales'), trades_before_step=VT_PASS1['final'], trades=dict(FINAL),
                                     shares_change_from_step={j: FINAL.get(j, 0) - VT_PASS1['final'].get(j, 0) for j in held},
                                     target_shares_normal=sizing.get('target_shares_normal') or sizing.get('target_shares'), target_shares=sizing.get('target_shares'))
        else:
            VTROW = vol_target.row_for(date) if LIVE_AS_OF else None
            if VTROW is not None and VTROW.get('mode') != VTS['mode']: VTROW = None
            # Kilian 2026-12-09 19:06Z (held-book x, live now, RULES 33): a close row measured on another basis is re-decided
            # on the current basis in a live run (not written; the next close writes its own row)
            _bt = 'held_shares' if VTS.get('basis', 'normal_targets') == 'held' else ('normal_targets' if MS else 'held_over_x')
            _bsw = VTROW is not None and VTROW.get('base_basis') not in (None, _bt)
            if _bsw: VTROW = None
            _fresh = VTROW is None and not _bsw  # a LIVE_QUOTES run with no close row for D shows x but never steps it (the close decides)
            if VTROW is None:
                # 2026-11-30 card 'Cut by risk, keep 20%': the base book is the held names' NORMAL-sizing targets plus today's new
                # buys at normal size (it was held shares after today's trades / x, which read 58% invested on 11-24 while adds
                # were unfilled and 87% on 11-27, so x moved on what had filled, not on vol)
                # Kilian 2026-12-09 19:06Z "yes obviously x should be based on the held book" (thread 'Measure vol target on
                # held shares'): vol_target.basis 'held' measures the shares held now at today's price as shares of the sizing
                # book, so x reads the book's real risk. Per-dollar: the held mix is rescaled to the normal invested total (held
                # names' normal targets plus today's new buys at normal size), so unfilled adds or buys cannot move x by
                # themselves (the 11-24 / 11-27 fill trap, audit/vol_cap_strength_1130); a fully filled book reads as 'normal_targets'
                _vb = VTS.get('basis', 'normal_targets')
                if _vb == 'held':
                    _wn = sizing.get('target_weight_normal') or sizing.get('target_weight') or {}
                    _norm = sum(float(_wn.get(j, 0.0)) for j in held) + sum(alloc[j]['dollars'] / W / sx(j) for j in alloc)
                    _hw = {j: held[j]['shares'] * S[j] / W for j in held}; _hs = sum(_hw.values())
                    base = {j: v * _norm / _hs for j, v in _hw.items()} if _hs > 1e-9 else {}
                elif MS:
                    _wn = sizing.get('target_weight_normal') or sizing.get('target_weight') or {}
                    base = {j: float(_wn.get(j, 0.0)) for j in held}
                else:
                    base = {j: (held[j]['shares'] + FINAL.get(j, 0)) * S[j] / W / VT['x'] for j in held}
                if _vb != 'held': base.update({j: alloc[j]['dollars'] / W / sx(j) for j in alloc})
                base = {j: v for j, v in base.items() if v > 1e-9}
                _cl = {j: A.closes(j) or {} for j in base}
                _vol, _nd = vol_target.realized_vol(base, _cl, date, int(VTS['window']))
                _scl = vol_target.risk_scales(base, _cl, date, int(VTS['window']), float(VTS['target'])) if MS else None
                VTROW = vol_target.decide(date, _vol, _nd, cfg, write=not LIVE_AS_OF, scales=_scl,
                                          extra=dict(base_invested=round(sum(base.values()), 4), base_weights={j: round(v, 4) for j, v in base.items()},
                                                     base_basis='held_shares' if _vb == 'held' else ('normal_targets' if MS else 'held_over_x'), sized_at_x=round(VT['x'], 4)))
            tot['vol_target'] = dict(VTROW, applied=VT['x'] != 1, x_applied=round(VT['x'], 4), trades=dict(FINAL),
                                     target_shares_normal=sizing.get('target_shares_normal') or sizing.get('target_shares'), target_shares=sizing.get('target_shares'))
            _scale_change = float(VTROW['x']) < 1 and (VTROW.get('scales') or None) != ((VT['row'] or {}).get('scales') or None)
            if VTS['mode'] == 'live' and (float(VTROW['x']) != VT['x'] or _scale_change) and not (LIVE_AS_OF and _fresh):
                RERUN_X = (float(VTROW['x']), dict(row=VTROW, final=dict(FINAL), x=round(VT['x'], 4), row_in_force=VT['row'],
                                                   scales={j: round(sx(j), 6) for j in held}))
        print('vol target:', VTROW['reason'], f"(mode {VTS['mode']}, sized at x = {VT['x']:.2f}{'; re-sizing at the new x' if RERUN_X else ''})")
    json.dump(tot, open(os.path.join(A.HERE, 'runs', date, 'review_summary.json'), 'w'), indent=1)
    json.dump(dict(as_of=date, live_quotes_as_of=LIVE_AS_OF, sizing_mode=SIZING, vol_target_x=round(VT['x'], 4), re_sized_pass=VT_PASS1 is not None,
                   turnover_lambda=float(cfg.get('turnover_lambda') or 0.0), gamma_star=sizing.get('gamma_star') if MS else None, book=round(W, 2),
                   dry_run=os.environ.get('SIZING_DRY_RUN') or None,
                   note='Per held name: shares held vs the ' + ('risk-parity' if ERC_ else 'Sharpe-optimal') + ' target (x times normal under the vol target), the lot and what set it, '
                        'and for every trim and add rung the rule that set its price (by), what tests refused adds above it (passed_over: '
                        '[highest, lowest] scan price) and any hold on it. Written by review.py on every run; the last pass of a run wins.',
                   names=BRK), open(os.path.join(A.HERE, 'runs', date, 'sizing_breakdown.json'), 'w'), indent=1)
    print(tot)
    if RERUN_X: return main(date, VT_X=RERUN_X[0], VT_PASS1=RERUN_X[1], VT_ROW=RERUN_X[1]['row'])


if __name__ == '__main__':
    import cli_words; cli_words.only('D')
    import fscache; fscache.install()  # 2026-10-21: read-once cache for the shared network folder (fscache.py; same output)
    main(sys.argv[1])
