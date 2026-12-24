"""Suggested allocation from the cash to deploy: one joint solve over every name (optimize.py), run after combine.py.

Since 2026-09-29 (Kilian: "solve as one portfolio against the factor model") all candidates are sized together:
    maximize sum_i w_i (mu_i - rf) - (gamma/2) w' Sigma w,   gamma = 4 (quarter Kelly),
with w the share of total wealth (current account + new cash), mu_i the conviction-adjusted 1Y expected return
(conviction.py; the options market's part at quarter Kelly, the research part scaled 0.5x-2x), and
Sigma_ij = rho_ij s_i s_j: s_i the s.d. of the name's final blended 1Y distribution (result.json, the same one that sets
target, TP and SL), rho_ij from the Risk Prism factor model recalibrated to the option market (riskcal.py), else 2Y
realized correlation shrunk toward the pool average. Constraints per name, the smallest binding:
  - Entry condition (Kilian 2026-10-22, BAR_BASIS 'target'): a buy needs the target's 12-month return plus dividend yield
    above the beta-adjusted return, T-bill + 7.69% x (0.768 + 0.232 beta) (beta_bar(), gate 'below_beta_return'), and must
    then raise the whole-book utility in the Sharpe test below. 'target_above_last' is only a backstop for a name with no
    priors (no bar); with a bar it never binds on its own.
  - Stop budget: a stop-out at the SL may cost at most stop_budget_share_of_wealth of total wealth (data/review_settings.json;
    5% since Kilian 2026-09-29, was 2%): w <= budget / ((spot - SL) / spot).
  - No single-name ceiling since 2026-12-09 (CEILING = 1; Kilian card
    'Risk parity, no ceiling'; was 15%, card 'Flat 15%' 2026-10-20).
  - Kelly split (Kilian 2026-09-29): the options-implied part of each expected return is sized at market_kelly_fraction
    (half Kelly), the research part at quarter Kelly; done by solving with mu_solve = rf + MKF*gamma*(m - rf) + alpha.
    Reported expected returns are the true mu, not mu_solve.
  - Conviction rubric: removed 2026-11-09 (Kilian "get rid of conviction rubric"; its gate was off since 2026-10-21).
    No conviction label, no book dP, no conviction gate; the Sharpe tests and the gates below decide buys.
  - Driver model (Kilian 2026-11-02 "im not buying anything without one + a memo", 2026-11-04): no buy and no staged
    new-name tranche unless the research round behind the target has a driver-led set (gate 'no_driver_model').
  - Research after the print (2026-11-04): no buy unless the research is dated on or after the name's last earnings print
    (last_print.py: earnings_miss.json dates, a passed next-report date, the newest SEC 8-K Item 2.02); unknown = no buy
    (gate 'research_before_print').
  - Big-miss block (Kilian 2026-10-19 card 'Add flag'): no buy, and a staged new name's buy pauses, for 6 months after a
    big earnings miss (earnings_miss.py -> data/earnings_miss.json; gate 'big_miss_block').
  - Held names (Kilian 2026-10-19 15:21Z, SIZING = 'max_sharpe'; target rule HELD_TARGET_RULE = 'erc' since Kilian
    2026-12-09 card 'Risk parity, no ceiling'): review.py sizes them to equal-risk-contribution targets (erc.py) on the
    model covariance, scaled to the total the mean-variance rule would hold; here they stay fixed and a new name must still
    pass the beta bar and raise the book's utility (Sharpe test below). A picked new name buys its held-name target
    (HELD_TARGET_BUYS: review.py with it in the book), i.e. ERC on held plus new.
  - AI cap (Kilian 2026-11-05 cards 'Named list plus a rule' and '50% of stocks, buys only'; ai_cap.py): AI names (named
    list, watchlist semis, semis_ai loading >= 0.3 or AI/DC revenue >= 25%) at most 50% of the money in stocks, held at
    market value plus today's buys. One linear group constraint in the joint solve, sum_AI w <= 0.5 sum w, through its
    Lagrange multiplier (ai_cap.solve_capped); the whole-share and Sharpe-test steps keep it. Freed weight goes to the
    next-best non-AI name or cash. If the held book is already over, new AI names get no buy; nothing is trimmed (gate 'ai_cap').
Across the book: total buys <= cash. Held names (holdings mode) stay fixed at
their current weight; review.py decides trims and adds for those. Whole shares: rounded down, then single shares added
back while they raise the objective and fit the cash and limits. The rest stays in cash.
runs/DATE/portfolio.json carries the book's expected return, volatility (recalibrated model, plus the raw model and the
option market's own view), Sharpe, beta, factor and industry risk shares.

Usage: python3 allocate.py DATE [SYM ...]   (default: every runs/DATE/<SYM>/result.json for a symbol not held)
Writes runs/DATE/SYM/allocation.json and runs/DATE/portfolio.json, prints one line per name."""
import home_guard; home_guard.check(__file__)  # RULES 37: no sizing run from a copy of the project folder (dry runs: sizing_dry.py)
import glob, csv, glob, json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); PORT = os.path.join(HERE, '..', 'portfolio')
# Kilian 2026-10-19 15:21Z ("Switch book sizing to Sharpe-optimal allocation given among held names based on our expected
# return"): review.py sizes held names to the long-only tangency portfolio of the held names on mu_eff, scaled to the total
# the mean-variance rule would hold in them. 'mean_variance' rolls back. New names here are unchanged (gates, Sharpe test).
SIZING = 'max_sharpe'  # 'max_sharpe' | 'mean_variance'; the environment variable SIZING overrides it for one run
TRIM_PACE_SHARES = None  # max_sharpe: a trim toward a lower target sells at most this many shares a day (None: no pace).
# Kilian 2026-10-20 14:34Z card 'Buy to size': no pace on either side (no evidence for pacing). Was 1 (Claude 10-19).
ADD_PACE_SHARES = None  # None: the next-share table buys the whole Sharpe-best count at today's price in one order; 1: one share a day (old)
BAR_BASIS = 'target'  # Kilian 2026-10-22 19:39Z card 'Use Entry below': the beta-adjusted floor tests the target's 12-month return plus dividend yield (price below the page's Entry below); 'mean' = mu_eff (00:47Z-19:39Z)
ADD_TEST = 'whole_book'  # Kilian 2026-10-22 18:42Z card 'Whole-book test + target Sharpe': held-name adds tested on the same whole-book objective the targets are solved on (cash at rf), so add levels agree with the Sharpe-optimal targets; the stock-only test blocked adds that only looked lopsided between staged dates (AMAT target 6.8 sh, first add 353.73 at 10-21 marks). Earlier: Kilian 2026-10-21 08:17Z card 'Use book Sharpe for adds too': held-name adds (and staged tranches) must raise the page's invested-basis book Sharpe, the test new buys use. Was 'whole_book' from Kilian 2026-10-20 card 19:34Z 'Whole-book test': adds to held names tested on whole-book utility (cash sleeve + 15% cap) under max_sharpe; 'invested_sharpe' = old stocks-only Sharpe at cost
HELD_TARGET_BUYS = True  # 2026-11-30 (Kilian 2026-11-25 card 'Swap buys the full target', "i mean generally"; 'yes' to the audit): new names the Sharpe test picks buy their held-name target (swap_size.joint_targets) in one order; False = the combo's best count
ZERO_TARGET_HOLD = True  # max_sharpe: a held name whose target is 0 is held (no trim) until its staged date or the day after
                         # its next earnings report (data/earnings_miss.json next_report), whichever is first; then it trims at
                         # TRIM_PACE_SHARES a day (None: all at once) if the target is still 0. False: trim from today (coordinator 2026-10-19, option b)
# Kilian 2026-12-09 card 'Risk parity, no ceiling' (thread 'Rethink the Kelly sizing rules'; audit/kelly_sizing_1209/report.md:
# ERC no ceiling + vol target +0.65 pt/yr after tax vs tangency, t 1.5; with the 15% ceiling +0.13): held-name targets are ERC
# weights scaled to B; 'tangency' rolls back to the long-only max-Sharpe targets. The ceiling is gone (1 = 100% of the book);
# the stop budget, supervisor cap, AI cap, cash reserve and vol target still bind.
HELD_TARGET_RULE = 'erc'  # 'erc' | 'tangency'
KELLY_FRAC, CEILING = 0.25, 1.0  # 2026-12-09 no ceiling (was 0.15: Kilian 2026-10-20 card 16:44Z 'Flat 15%': no name above 15% of the $24k sizing book (cap test sizing_backtest/results/cap_test_README.md: ~1.5/N best with a no-skill research tilt; 10 names -> 15%). History: 20% until 10-13, none 10-13..10-20 (ABT then came out 27% under the stop budget alone); the 5% stop-out budget still applies
# Kilian 2026-11-30 'fix 5-8': settings are read, never defaulted (was a silent lambda 0 and a 2% stop budget, his old number, when the file failed)
_RS = json.load(open(os.path.join(HERE, 'data', 'review_settings.json')))
TURNOVER_LAMBDA = float(_RS['turnover_lambda'])  # 2026-11-30 churn (math audit thread): per dollar traded
STOP_BUDGET = float(_RS['stop_budget_share_of_wealth'])
sys.path.insert(0, os.path.join(HERE, '..', 'risk'))
import riskcalc; RM = riskcalc.load()  # Kilian 2026-11-30 'fix 5-8': a risk-model failure stops the run (was: realized correlations shrunk by n/504, silently)

def closes(s):
    for d in (os.path.join(HERE, 'data'), os.path.join(PORT, 'data')):
        p = f'{d}/daily_{s}.csv'
        if os.path.exists(p): return {r['date']: float(r['close']) for r in csv.DictReader(open(p))}
    return None

def corr(a, b):
    ds = sorted(set(a) & set(b))[-505:]
    x = [math.log(a[ds[i]]/a[ds[i-1]]) for i in range(1, len(ds))]; y = [math.log(b[ds[i]]/b[ds[i-1]]) for i in range(1, len(ds))]
    mx, my = sum(x)/len(x), sum(y)/len(y)
    c = sum((u-mx)*(v-my) for u, v in zip(x, y)); vx = sum((u-mx)**2 for u in x); vy = sum((v-my)**2 for v in y)
    return c / math.sqrt(vx*vy), len(x)

def vol(s, date):
    p = os.path.join(HERE, 'priors', date, f'{s}.json')
    if os.path.exists(p):
        m = json.load(open(p))
        if m.get('atm_iv_1y'): return m['atm_iv_1y']
    c = closes(s); v = list(c.values())[-253:]; r = [math.log(v[i]/v[i-1]) for i in range(1, len(v))]; mu = sum(r)/len(r)
    return math.sqrt(sum((x-mu)**2 for x in r)/(len(r)-1)*252)

def rf():
    # Kilian 2026-10-20 04:31Z: "model a risk-free sleeve yielding 4% apy and resolve for the sharpe-optimal allocations from
    # there". Cash outside stocks sits in that sleeve, so its yield is the hurdle every excess return and Sharpe is measured
    # against (data/review_settings.json cash_sleeve_apy; drop the key to go back to the 3M T-bill).
    try:
        v = json.load(open(os.path.join(HERE, 'data', 'review_settings.json'))).get('cash_sleeve_apy')
        if v is not None: return float(v)
    except Exception: pass
    return float(next(csv.DictReader(open(f'{PORT}/data/tbill_3m_weekly.csv')))['yield_pct']) / 100  # no silent 4% (Kilian 2026-11-30 'fix 5-8')

def beta_bar(s, date):
    """Kilian 2026-10-22 00:47Z ("let's use the adjusted expected return by beta as a threshold"; NEE passed the Sharpe test on
    low volatility alone, 00:37Z "not good enough return for me to add to the book"): a buy must expect more than the market
    pays for its beta, T-bill + 7.69% x (0.768 + 0.232 beta) (French beta deciles), = priors rf + premium (market_dist.py).
    Total return, like mu_eff. None when the name has no priors for the date (no bar applied)."""
    try: p = json.load(open(os.path.join(HERE, 'priors', date, s + '.json'))); return p['rf'] + p['premium']
    except Exception: return None

def _deal_odds():
    """valuation/deal_odds.py by path (2026-11-10 import clash)."""
    import importlib.util
    m = sys.modules.get('deal_odds')
    if m is not None and os.path.dirname(os.path.abspath(getattr(m, '__file__', '') or '')) == HERE: return m
    sp = importlib.util.spec_from_file_location('deal_odds', os.path.join(HERE, 'deal_odds.py')); m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m); sys.modules['deal_odds'] = m; return m

def bar_return(s, mu_s, target, P):
    """The return the beta-adjusted floor tests (BAR_BASIS): the target's 12-month return at price P plus the dividend yield, or mu_eff ('mean')."""
    if BAR_BASIS == 'target':
        import divs; return target / P - 1 + divs.dy(s, P)
    return mu_s

def moments(res):
    """Arithmetic 1Y return mean and s.d. from the blended distribution (lognormal fit to q10/q50/q90, mean from result)."""
    q, S = res['quantiles'], res['spot']
    s = (math.log(q['q90']) - math.log(q['q10'])) / (2*1.2816)
    mu = res['expected']/S - 1
    import divs  # Kilian 2026-10-12: total return = price return + trailing dividend yield (targets stay ex-dividend prices)
    return mu + divs.dy(res.get('symbol', ''), S), (1 + mu) * math.sqrt(math.exp(s*s) - 1)

if __name__ == '__main__':
    import cli_words; cli_words.only('D [SYM ...]')
    import fscache; fscache.install()  # 2026-10-21: read-once cache for the shared network folder (fscache.py; same output)
    date, syms = sys.argv[1], [s.upper() for s in sys.argv[2:]]
    import book, riskcal, optimize; H = book.load(); held = {p['symbol']: p['shares'] for p in H['positions']}  # data/book.json
    if not syms:
        syms = [os.path.basename(os.path.dirname(p)) for p in sorted(glob.glob(os.path.join(HERE, 'runs', date, '*', 'result.json')))]
        syms = [s for s in syms if s not in held]
        import last_print; syms = [s for s in syms if not last_print.awaiting_driver_model(s)]  # Kilian 2026-11-30: BE, TT stay out of buy sizing until he okays a driver model (data/driver_model_wait.json)
    cfg = json.load(open(os.path.join(HERE, 'data', 'review_settings.json')))
    GAMMA = float(cfg.get('risk_aversion_gamma') or 1 / KELLY_FRAC)
    cash = H.get('cash_to_deploy_external', 0) + H['cash_in_account']
    last = {s: list(closes(s).items())[-1][1] for s in held}
    mv = {s: held[s]*last[s] for s in held}; W = sum(mv.values()) + cash
    w_h = {s: mv[s]/W for s in held}
    try: RM = riskcal.load(date, syms + list(held))
    except Exception as e: print('recalibrated risk model unavailable:', e)
    names = list(held) + syms
    pool = list(held) if len(held) > 1 else syms  # from scratch: average realized correlation among the candidates
    rho_pairs = [corr(closes(a), closes(b))[0] for i, a in enumerate(pool) for b in pool[i+1:]]
    rho_bar = sum(rho_pairs)/len(rho_pairs); r_f = rf()
    import conviction; CONV = conviction.fractions(date)  # agents' view scaled by conviction (conviction.py)
    import earnings_miss; BM = earnings_miss.blocks(date)  # Kilian 2026-10-19 card 'Add flag': no adds for 6 months after a big earnings miss
    import tape_hold; TAPE = tape_hold.active(date)  # Kilian 2026-11-05: tape-triggered news hold (QQQ -4% / SMH -7% day), exposed names wait for the read-through
    import tax_harvest; HBK = tax_harvest.blocks(date, H, None, cfg)  # tax-loss harvest (tax_harvest.py) wash-sale windows around tax-loss harvests (this day or the next session)
    if BM: print('big-miss add block:', {x: v['block_until'] for x, v in BM.items()})
    # 2026-11-04 (MTRN: 11-share buy on Oct 2 research the morning it printed and fell 16.75%): a new name is bought only on
    # research dated on or after its last print, the swap rule (Kilian 2026-10-30 19:40Z) applied to every new buy (last_print.py)
    import last_print; LP = last_print.last_all(date, syms)
    res, mu, mu_raw, sig, caps, sizing, BAR = {}, {}, {}, {}, {}, {}, {}
    for s in names:
        rp = os.path.join(HERE, 'runs', date, s, 'result.json')
        if os.path.exists(rp):
            res[s] = json.load(open(rp)); m_, sig[s] = moments(res[s])
            mu_raw[s] = m_; mu[s] = (CONV.get(s) or {}).get('mu_eff', m_)
        else:  # a holding with no run today: carries risk, expected to earn rf
            sig[s] = vol(s, date); mu[s] = mu_raw[s] = r_f
    DEAL_BLOCK = {}
    for s in syms:
        r = res[s]; sup_p = os.path.join(HERE, 'runs', r.get('research_as_of') or date, s, 'supervisor.json')  # research may predate a re-mark
        sizing[s] = (json.load(open(sup_p)).get('sizing') if os.path.exists(sup_p) else None) or {}
        sp2 = os.path.join(os.path.dirname(sup_p), 'sizing_pass.json')  # sizing-only pass for names researched while held
        if not sizing[s] and os.path.exists(sp2): sizing[s] = dict(json.load(open(sp2)), source='sizing pass 2026-09-29')
        import sup_confidence; sizing[s] = sup_confidence.annotate(sizing[s])  # Platt-scaled 0-1 Sharpe confidence, shown as information
        S, SL = r['spot'], r['stop_loss']
        c = {'stop_budget': STOP_BUDGET / ((S - SL)/S), 'ceiling': CEILING}
        if r['target'] <= S: c['target_above_last'] = 0.0  # gate (Kilian, 2026-09-27)
        if s in (cfg.get('excluded_names') or []): c['excluded'] = 0.0  # Kilian 2026-10-01: MCHP out (moves too much with AVGO)
        if s in HBK: c['tax_harvest_block'] = 0.0  # tax-loss harvest (tax_harvest.py): no buy inside a tax-loss harvest's wash-sale window (tax_harvest.py)
        if s in TAPE: c['tape_hold'] = 0.0  # Kilian 2026-11-05 card 'Tape-triggered news hold': a QQQ -4% / SMH -7% day holds exposed names' buys until its news is traced (tape_hold.py)
        if s in (cfg.get('news_holds') or {}): c['news_hold'] = 0.0  # 2026-10-09: verified news outside the research holds a new buy until a gate-clean re-run (same rule as held names' trims/adds)
        if s in (cfg.get('saved_for_later') or []): c['saved_for_later'] = 0.0  # Kilian 2026-09-30: medium names parked, not bought
        _st = (cfg.get('staged_entries') or {}).get(s)  # Kilian 2026-10-03: a new name staged for after its print (APP after Q3)
        if _st and _st.get('new_name') and date < _st['after']: c['staged_wait'] = 0.0
        if s in BM: c['big_miss_block'] = 0.0  # 2026-10-19 'Add flag': big earnings miss, no buy until BM[s]['block_until'] (earnings_miss.py)
        if not LP.get(s) or (r.get('research_as_of') or '') < LP[s]: c['research_before_print'] = 0.0  # research predates the last print (or print date unknown)
        if not last_print.driver_model(s, r.get('research_as_of')): c['no_driver_model'] = 0.0  # Kilian 2026-11-02 / 11-04: no buy without a driver model
        if s in (cfg.get('limit_orders') or {}) and s not in w_h: c['limit_order'] = 0.0  # Kilian 2026-10-03: AMZN GTC limit at $230
        BAR[s] = beta_bar(s, date)  # Kilian 2026-10-22 00:47Z: expected return (mu_eff, the Sharpe test's) must beat the beta-adjusted return
        if BAR[s] is not None and bar_return(s, mu[s], r['target'], S) <= BAR[s]: c['below_beta_return'] = 0.0
        _dl = _deal_odds().deal_of(r)  # 2026-11-16 special situations: no spread-only buys of a deal target, none on a provisional entry
        if _dl:
            import divs as _dv
            _db = _deal_odds().spread_test(_dl, S, r['target'], (r.get('method') or {}).get('w_llm', 0.5), BAR[s], _dv.dps(s), (res.get(_dl.get('acquirer')) or {}).get('spot'), date).get('block')
            if _db: c['deal_spread_only'] = 0.0; DEAL_BLOCK[s] = _db
        caps[s] = c
    # Book vol target (Kilian 2026-11-24 card 'Build 20% vol target instead'; vol_target.py): in mode 'live' a new name's caps
    # are x times normal, x from the last close's row (review.py sets D's row after this runs); held names are scaled in review.py
    import vol_target; VTX = vol_target.current_x(date, cfg)
    if VTX < 1:  # 2026-11-30 card 'Cut by risk, keep 20%': a new name's caps x its own scale min(1, c / its 21d vol)
        _vr = vol_target.row_in_force(date, cfg)
        for s in syms:
            if s not in w_h:
                _s = vol_target.name_scale(s, _vr, closes(s) or {}, date) if _vr is not None and _vr.get('scales') is not None else VTX
                caps[s] = {k: v * _s for k, v in caps[s].items()}
                print(f'vol target: {s} new-name caps x {_s:.2f}')
    rho, src = {}, {}
    for a in names:
        for b in names:
            if a == b: rho[a, b] = 1.0; continue
            if RM and RM.covered(a) and RM.covered(b): rho[a, b], src[a, b] = RM.corr(a, b), 'model'
            else:
                r_, n = corr(closes(a), closes(b)); k = min(n/504, 1); rho[a, b], src[a, b] = k*r_ + (1-k)*rho_bar, 'realized'
    C = [[rho[a, b]*sig[a]*sig[b] for b in names] for a in names]
    # 2026-11-09 (Kilian: "get rid of conviction rubric"): the rubric label (rubric.py) and its book dP (book_dp.py) are
    # gone; the gate had been off since 2026-10-21. Backup: allocate.py.bak-norubric1109.
    ind = {}
    for s in names:
        if RM and RM.covered(s):
            k = max((k for k, f in enumerate(RM.factors) if f.startswith('ind_')), key=lambda k: RM.X[s][k])
            ind[s] = RM.factors[k][4:]
        else: ind[s] = 'unmodelled:' + s
    groups = {}
    for i, s in enumerate(names): groups.setdefault(ind[s], []).append(i)
    # Kilian 2026-11-05 cards ('Named list plus a rule', '50% of stocks, buys only'): AI names <= 50% of the money in stocks (ai_cap.py)
    import ai_cap; AIC = ai_cap.load(); AI = ai_cap.members(names, RM, AIC); AI_CAP = float(AIC['cap'])
    _ai0 = ai_cap.share(mv, AI)  # held book at the close, before today's buys
    if _ai0[2] is not None and _ai0[2] > AI_CAP:  # over the cap already: no new AI buy (nothing is trimmed)
        for s in syms:
            if s in AI: caps[s]['ai_cap'] = 0.0
    lo = [w_h.get(s, 0.0) for s in names]; hi = [w_h[s] if s in held else min(caps[s].values()) for s in names]
    a_ai = ai_cap.constraint(names, AI, AI_CAP)
    def solve_(mu_list, lo_, hi_):  # the joint solve with the AI cap (a group constraint through its multiplier)
        return ai_cap.solve_capped(lambda m: optimize.solve(m, r_f, C, GAMMA, lo_, hi_, budget), mu_list, a_ai)
    budget = sum(w_h.values()) + cash / W
    # Kilian 2026-09-29: half Kelly on the options-implied part of each return, quarter Kelly on the research part.
    # With one gamma that is the same as scaling the market excess by MKF * GAMMA before solving.
    MKF = cfg.get('market_kelly_fraction') or 1 / GAMMA
    def mu_mkt(s): return (CONV.get(s) or {}).get('mu_market', mu_raw[s])
    mu_solve = {s: r_f + MKF*GAMMA*(mu_mkt(s) - r_f) + (mu[s] - mu_mkt(s)) for s in names}
    wopt, info = solve_([mu_solve[s] for s in names], lo, hi)
    # Kilian 2026-09-30: at most max_positions single stocks open at once While the solve
    # holds more, drop the name whose removal costs the least utility (each candidate re-solved without it), then re-solve.
    MAX_POS = cfg.get('max_positions'); dropped = []
    def u_of(w): return sum(w[i]*(mu_solve[s] - r_f) for i, s in enumerate(names)) - GAMMA/2*sum(w[i]*C[i][j]*w[j] for i in range(len(names)) for j in range(len(names)))
    # 2026-10-21 (Kilian 14:14Z 'yes'): when held names plus committed buys (the same staged new names and open limits the
    # Sharpe test counts below) already fill max_positions, that test has no free slot and every new name ends at 0 shares,
    # so drop them all in one step instead of one at a time. With the rubric gate off ~70 names pass the gates, and the
    # one-at-a-time loop below re-solved the ~110-name book ~2,400 times (48 minutes).
    n_comm = len({x for x, st_ in (cfg.get('staged_entries') or {}).items() if isinstance(st_, dict) and st_.get('new_name') and not st_.get('model_sized')
                  and x in syms and x not in w_h and x not in BM and 'no_driver_model' not in caps.get(x, {})} | {x for x in (cfg.get('limit_orders') or {}) if x in syms and x not in w_h})
    # Repeat until no new name holds a share: dropping some names moves their weight to others (2026-10-21: one pass left
    # ~15 names on, and the one-at-a-time loop below then re-solved the book a few hundred times, ~40 minutes).
    while MAX_POS and len(held) + n_comm >= MAX_POS:
        full = [s for i, s in enumerate(names) if s in syms and s not in held and wopt[i]*W >= res[s]['spot']]
        if not full: break
        for s in full: hi[names.index(s)] = 0.0; caps[s]['position_limit'] = 0.0; dropped.append(s)
        wopt, info = solve_([mu_solve[x] for x in names], lo, hi)
    while MAX_POS and not os.environ.get('BEATS_OUT'):  # it only sizes this script's own buys, which the swap test's probe below does not use, and re-solves once per candidate per drop (48 min on 10-20)
        on = [s for i, s in enumerate(names) if s in syms and wopt[i]*W >= res[s]['spot']]  # at least one share
        if on and len(on) + len(held) > MAX_POS: cand = on  # 2026-11-08: held alone can exceed the cap (9 held, cap 8); never drop held names
        else: break
        best = None
        for s in cand:
            h2 = list(hi); h2[names.index(s)] = 0.0
            w2, i2 = solve_([mu_solve[x] for x in names], lo, h2)
            if best is None or u_of(w2) > best[1]: best = (s, u_of(w2), w2, i2)
        s = best[0]; hi[names.index(s)] = 0.0; caps[s]['position_limit'] = 0.0; dropped.append(s); wopt, info = best[2], best[3]
    if dropped: print('position limit', MAX_POS, 'dropped (least utility lost first):', dropped)
    wo = dict(zip(names, wopt))
    # whole shares: round down, then add single shares back while they help and fit
    sh = {s: int(wo[s]*W // res[s]['spot']) for s in syms}
    def book_w(sh_): return dict(w_h, **{s: sh_[s]*res[s]['spot']/W for s in syms})
    def util(w):
        v = [w.get(s, 0) for s in names]
        return sum(v[i]*(mu_solve[s] - r_f) for i, s in enumerate(names)) - GAMMA/2*sum(v[i]*C[i][j]*v[j] for i in range(len(names)) for j in range(len(names)))
    def ind_share(w):
        v = [w.get(s, 0) for s in names]; cw = [sum(C[i][j]*v[j] for j in range(len(names))) for i in range(len(names))]
        tv = sum(a*b for a, b in zip(v, cw)); return {g: sum(v[i]*cw[i] for i in idx)/tv for g, idx in groups.items()} if tv else {}, tv
    ai_cut = set()  # AI names the cap kept from a share they would otherwise get
    def mv_after(sh_): return dict(mv, **{x: sh_[x]*res[x]['spot'] for x in syms if sh_.get(x)})  # market value incl. today's buys
    while True:
        base = util(book_w(sh)); spent = sum(sh[s]*res[s]['spot'] for s in syms); best = None
        for s in syms:
            if hi[names.index(s)] <= 0: continue
            t = dict(sh); t[s] += 1; wt = book_w(t)
            if spent + res[s]['spot'] > cash or wt[s] > hi[names.index(s)] + 1e-9: continue
            if not ai_cap.fits(mv_after(sh), AI, AI_CAP, s, res[s]['spot']):
                if util(wt) > base: ai_cut.add(s)
                continue
            gain = util(wt) - base
            if gain > 0 and (best is None or gain > best[1]): best = (s, gain)
        if not best: break
        sh[best[0]] += 1
    # Whole-book test (Kilian 2026-11-30 card 'Whole book, cash at 4%', math audit; was Kilian 2026-10-03 'Sharpe on the invested
    # money only' read as held names AT COST with cash left out). New buys and swaps are now judged on the objective held-name
    # targets and adds are solved on (review.py ADD_TEST 'whole_book'): book utility w'(mu_eff - rf) - G/2 w'Sigma w with weights
    # = market value / total wealth W, the rest in the 4% sleeve, G = review.py's gamma* (sizing.gamma_star, the x in force) from
    # the newest review_summary.json on or before D (else GAMMA). The reported Sharpe is the same book at market value; with cash
    # at rf it equals the stocks-only Sharpe at market weights (cash scales excess and vol alike). swap_test.MIN_EDGE stays in Sharpe.
    _GS = GAMMA
    for _p in sorted(glob.glob(os.path.join(HERE, 'runs', '*', 'review_summary.json')), reverse=True):
        if _p.split(os.sep)[-2] > date: continue
        try: _GS = float(json.load(open(_p))['sizing']['gamma_star']); break
        except Exception: continue
    def inv_stats(sh_):
        dol = {s: mv[s] for s in held}
        dol.update({s: sh_[s]*res[s]['spot'] for s in syms if sh_.get(s)})
        tot = sum(dol.values()); wc = {s: v/tot for s, v in dol.items()} if tot else {}
        if not wc: return None, None, None, None, {}, 0.0
        r_ = sum(wc[s]*mu[s] for s in wc); m_ = sum(wc[s]*((CONV.get(s) or {}).get('mu_market', mu_raw[s])) for s in wc)
        v_ = math.sqrt(ind_share(wc)[1]); return r_, m_, v_, (r_ - r_f)/v_ if v_ else None, wc, tot
    # Sharpe test (Kilian 2026-10-03: "the test is raising the book's Sharpe"; 19:57Z "check every combo"). Held names stay
    # fixed. Every eligible new name (passes GATES: beta-adjusted bar, driver model, research after print, not excluded or saved) gets 0..max
    # whole shares under its caps; every combination within cash and the name cap is scored on the whole-book utility (fast_U,
    # 2026-11-30) and the best one is kept (no buys if nothing beats the current book). Industry limit checked on the winner.
    GATES = ('target_above_last', 'excluded', 'saved_for_later', 'staged_wait', 'limit_order', 'big_miss_block', 'below_beta_return', 'no_driver_model', 'research_before_print', 'deal_spread_only', 'tax_harvest_block')
    # Committed buys (Kilian 2026-10-05: the page should count APP after Q3 and the AMZN limit): staged new names and open
    # limit orders are treated as already in the book for the Sharpe test, at full_shares x spot and shares x limit price.
    committed = {x: (st_['full_shares'], res[x]['spot']) for x, st_ in (cfg.get('staged_entries') or {}).items()
                 if isinstance(st_, dict) and st_.get('new_name') and not st_.get('model_sized') and x in syms and x not in w_h and x not in BM
                and 'no_driver_model' not in caps.get(x, {})}  # big-miss block pauses it  # model_sized (Kilian 10-22 23:09Z): sized, not committed
    committed.update({x: (lo['shares'], lo['limit']) for x, lo in (cfg.get('limit_orders') or {}).items() if x in syms and x not in w_h})
    elig = [x for x in syms if x not in w_h and not any(g in caps[x] for g in GATES)]
    ub = {x: int(min(v for k, v in caps[x].items() if k != 'position_limit')*W // res[x]['spot']) for x in elig}
    elig = [x for x in elig if ub[x] >= 1]
    sharpe_cut, combo_info, HT = {}, {}, {}  # HT: new names sized at their held-name target (2026-11-30)
    if held:
        import itertools
        ix = {x: names.index(x) for x in list(held) + list(committed) + elig}
        hdol = {x: mv[x] for x in held}  # market value (2026-11-30; was cost)
        hdol.update({x: n*px for x, (n, px) in committed.items()})
        _HD0 = dict(hdol)  # the book as it stands (held at market value + committed buys): turnover is measured from it
        def fast_U(cnt):  # whole-book utility at gamma*, cash at rf (the held-name add test's objective), less the turnover charge
            dol = dict(hdol); dol.update({x: n*res[x]['spot'] for x, n in cnt.items() if n})
            ks = list(dol); ii = [ix[k] for k in ks]
            # turnover penalty (data/review_settings.json turnover_lambda, same lambda as review.py's held-name sizing): every dollar
            # moved, bought or sold, costs lambda a year of certainty-equivalent return; 0 = off
            to_ = sum(abs(dol.get(k, 0.0) - _HD0.get(k, 0.0)) for k in set(dol) | set(_HD0)) / W
            return (sum(dol[k] / W * (mu[k] - r_f) for k in ks)
                    - _GS / 2 * sum(dol[ks[a]] * dol[ks[b_]] / W ** 2 * C[ii[a]][ii[b_]] for a in range(len(ks)) for b_ in range(len(ks)))
                    - TURNOVER_LAMBDA * to_)
        def fast_sharpe(cnt):
            dol = dict(hdol); dol.update({x: n*res[x]['spot'] for x, n in cnt.items() if n})
            tot = sum(dol.values()); ks = list(dol); w_ = [dol[k]/tot for k in ks]; ii = [ix[k] for k in ks]
            r_ = sum(w_[a]*mu[ks[a]] for a in range(len(ks)))
            v_ = math.sqrt(sum(w_[a]*w_[b_]*C[ii[a]][ii[b_]] for a in range(len(ks)) for b_ in range(len(ks))))
            return (r_ - r_f)/v_ if v_ else -1e9
        slots = max(MAX_POS - len(held) - len(committed), 0) if MAX_POS else len(elig)
        cash_c = cash - sum(n*px for n, px in committed.values())
        scored = []
        # 2026-10-15: enumerate only name subsets that fit the free slots (a full product over 6+ eligible names never ends)
        for k_ in range(0, min(slots, len(elig)) + 1):
            for sub in itertools.combinations(elig, k_):
                for combo in itertools.product(*[range(1, ub[x] + 1) for x in sub]):
                    cnt = dict(zip(sub, combo))
                    if sum(n*res[x]['spot'] for x, n in cnt.items()) > cash_c: continue
                    scored.append((fast_U(cnt), cnt))
        scored.sort(key=lambda t: -t[0])
        best = None
        mv_c = dict(mv, **{x: n*px for x, (n, px) in committed.items()})  # AI cap on market value: held + committed buys + the combo
        for sc, cnt in scored:
            _mvx = dict(mv_c, **{x: n*res[x]['spot'] for x, n in cnt.items() if n})
            if any(n and x in AI for x, n in cnt.items()) and (ai_cap.share(_mvx, AI)[2] or 0) > AI_CAP + 1e-9:
                if best is None: ai_cut.update(x for x, n in cnt.items() if n and x in AI)
                continue
            best = (sc, cnt); break
        base_U = fast_U({}); base_sh = fast_sharpe({})
        combo_info = dict(committed={x: dict(shares=n, price=px) for x, (n, px) in committed.items()}, candidates={x: ub[x] for x in elig}, combos_checked=len(scored), base_sharpe=round(base_sh, 4),
                          best_sharpe=round(fast_sharpe(best[1]), 4) if best else None, test='whole-book utility at gamma*, market value, cash at rf',
                          gamma_star=round(_GS, 4), base_utility=round(base_U, 6), best_utility=round(best[0], 6) if best else None)
        for x in syms:
            new_n = (best[1].get(x, 0) if best and best[0] > base_U + 1e-12 else 0) if x in elig else (0 if x not in w_h else sh[x])
            if x in elig and new_n != sh[x]: sharpe_cut[x] = sh[x] - new_n
            if x not in w_h: sh[x] = new_n
        print(f"Whole-book test: {len(scored)} combos of {elig} (max shares {ub}); base U {base_U:.5f}, best {best[0] if best else float('nan'):.5f} ->",
              {x: n for x, n in sh.items() if n and x not in w_h})
        # Kilian 2026-11-25 card 'Swap buys the full target' ("is there any reason to not size at full immediately ... i mean
        # generally"; audit thread 'Audit buys held below target', Kilian 'yes' 2026-11-30): the Sharpe test above picks WHICH
        # new names to buy; each is then bought at its held-name target in one order, review.py's own sizing on the book with
        # all of today's picks held (caps, stop budget, AI cap, cash reserve and slot, at the x in force; swap_size.joint_targets),
        # not at the combo's stocks-only best count, which review.py topped up the next close (MOD 10-15: 4 sh bought, held-name
        # target 6.6 sh the next close). Capped by this script's caps and the cash; scored at that size as a swap is: it must
        # still raise the whole-book utility (2026-11-30), else no buy. HELD_TARGET_BUYS = False rolls back.
        picks = {x: sh[x] for x in syms if x in elig and sh.get(x)}
        if HELD_TARGET_BUYS and picks and (os.environ.get('SIZING') or SIZING) == 'max_sharpe' and not os.environ.get('BEATS_OUT'):  # beats_check.py's probe runs this code too; it sizes at held-name targets itself
            import swap_size
            tj = swap_size.joint_targets(date, {x: res[x]['spot'] for x in picks})
            combo_info['combo_shares'] = dict(picks)
            if tj.get('error'):
                combo_info['held_targets'] = dict(error=tj['error'])
                print('held-name targets unavailable, buying the combo count:', tj['error'])
            else:
                tgt = {x: max(min(int(math.floor(tj['shares'][x] + 1e-9)), ub[x]), 0) for x in picks}
                left = cash_c
                for x in sorted(tgt, key=lambda x: -tgt[x] * res[x]['spot']):  # by dollars, as the page orders new names
                    tgt[x] = max(min(tgt[x], int(left // res[x]['spot'])), 0); left -= tgt[x] * res[x]['spot']
                def _ai_over(c_):
                    _m = dict(mv_c, **{x: n * res[x]['spot'] for x, n in c_.items() if n})
                    return any(n and x in AI for x, n in c_.items()) and (ai_cap.share(_m, AI)[2] or 0) > AI_CAP + 1e-9
                while _ai_over(tgt):  # AI cap on market value (held + committed + today's buys): a share at a time off the largest AI buy
                    x = max((x for x in tgt if x in AI and tgt[x]), key=lambda x: tgt[x] * res[x]['spot']); tgt[x] -= 1; ai_cut.add(x)
                cnt = {x: n for x, n in tgt.items() if n}
                sc_t = fast_sharpe(cnt) if cnt else None; u_t = fast_U(cnt) if cnt else None
                ok = bool(cnt) and u_t > base_U + 1e-12  # 2026-11-30: must raise the whole-book utility, as an add must
                combo_info['held_targets'] = dict(targets=tj['shares'], x=tj['x'], capped=tgt, bought=tgt if ok else {},
                                                  sharpe_at_targets=None if sc_t is None else round(sc_t, 4), utility_at_targets=None if u_t is None else round(u_t, 6), beats_book=ok)
                for x in picks:
                    n = tgt[x] if ok else 0
                    HT[x] = ('held_target' if n else 'held_target_zero' if int(math.floor(tj['shares'][x] + 1e-9)) <= 0
                             else 'sharpe_at_target' if tgt[x] else 'ai_cap' if x in ai_cut else 'cash')
                    sharpe_cut.pop(x, None); sh[x] = n
                print('held-name targets:', {x: tj['shares'][x] for x in picks}, '-> buy', {x: sh[x] for x in picks},
                      f"(Sharpe at that size {sc_t if sc_t is None else round(sc_t, 3)} vs book {base_sh:.3f})")
    if os.environ.get('BEATS_OUT'):  # market_color/beats_check.py (the swap test) runs this script up to here and scores its candidates on the test above; nothing below is run or written
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'market_color')); import beats_check
        beats_check.probe(HERE=HERE, GATES=GATES, W=W, caps=caps, cash_c=cash_c, cfg=cfg, committed=committed, date=date, fast_U=fast_U,
                          fast_sharpe=fast_sharpe, hdol=hdol, held=held, ix=ix, names=names, res=res, syms=syms, w_h=w_h)
        sys.exit(0)
    # a new name must raise the book's utility at its whole-share size
    for s in syms:
        if sh[s] and s not in w_h and util(book_w(sh)) - util(book_w(dict(sh, **{s: 0}))) < 0:
            print(f'{s}: {sh[s]} sh dropped, lowers the book\'s utility'); sh[s] = 0
    wf = book_w(sh); shares_ind, tv = ind_share(wf)
    exp_ret = sum(wf[s]*mu[s] for s in names) + (1 - sum(wf.values()))*r_f
    exp_mkt = sum(wf[s]*((CONV.get(s) or {}).get('mu_market', mu_raw[s])) for s in names) + (1 - sum(wf.values()))*r_f
    vol_p = math.sqrt(tv) if tv > 0 else 0.0
    inv_w = sum(wf.values())
    inv_ret, inv_mkt, inv_vol, _, wc, tot = inv_stats(sh)
    cw = {s: sum(C[i][j]*wf.get(names[j], 0) for j in range(len(names))) for i, s in enumerate(names)}
    risk_share = {s: round(wf[s]*cw[s]/tv, 4) for s in names if wf.get(s)} if tv else {}
    port = dict(as_of=date, sizing=os.environ.get('SIZING') or SIZING, total_wealth=round(W, 2), cash_available=round(cash, 2), rf=r_f, gamma=GAMMA, max_positions=MAX_POS, dropped_for_position_limit=dropped, sharpe_trims=sharpe_cut, sharpe_combo=combo_info,
                invested=round(sum(wf.values()), 4), tbills=round(1 - sum(wf.values()), 4),
                expected_return=round(exp_ret, 4), expected_return_market_only=round(exp_mkt, 4), volatility=round(vol_p, 4),
                # Sharpe of the stocks at market value (2026-11-30; was at cost). Cash at rf leaves the Sharpe unchanged
                invested_expected_return=round(inv_ret, 4) if inv_ret is not None else None,
                invested_expected_return_market_only=round(inv_mkt, 4) if inv_mkt is not None else None,
                invested_volatility=round(inv_vol, 4) if inv_vol else None, invested_dollars_market=round(tot, 2),
                sharpe=round((inv_ret - r_f)/inv_vol, 3) if inv_vol else None,
                risk_share=risk_share, industry_risk_share={g: round(v, 4) for g, v in shares_ind.items() if v > 1e-6},
                industry_of=ind, solver=dict(penalty=info['penalty'], iterations=info['iterations']),
                weights_continuous={s: round(wo[s], 4) for s in syms}, shares=sh,
                ai_cap=dict(cap=AI_CAP, basis=AIC.get('basis', 'gross'), members=AI, held_share=round(_ai0[2], 4) if _ai0[2] is not None else None,
                            share_after_buys=(lambda t: round(t[2], 4) if t[2] is not None else None)(ai_cap.share(mv_after(sh), AI)),
                            multiplier=round(info.get('ai_cap_nu', 0.0), 6), cut=sorted(ai_cut | {x for x in syms if 'ai_cap' in caps.get(x, {})})),
                method=__doc__.split('\n\n')[1])
    if RM:
        rk = RM.risk(wf); rr = RM.raw.risk(wf)
        port.update(volatility_option_market=round(rk['total_vol'], 4), volatility_raw_model=round(rr['total_vol'], 4),
                    beta=round(RM.beta_spy(wf), 3), invested_beta=round(RM.beta_spy(wc), 3) if wc else None, factor_share=round(rk['factor_share'], 4),
                    # Kilian 2026-10-09 "the beta figures between kilian's holdings and price targets disagree": the book beta shown on
                    # both pages = Risk Prism forecast on the names held, at market value (the dashboard's Risk tab definition)
                    held_beta_mv=(lambda mv: round(RM.beta_spy({x: v / sum(mv.values()) for x, v in mv.items()}), 3) if mv else None)(
                        {x: n * res[x]['spot'] for x, n in held.items() if n > 0 and x in res and RM.covered(x)}),
                    factor_var_share={f: round(v/rk['total_vol']**2, 4) for f, v in sorted(rk['factor_var_contrib'].items(), key=lambda x: -abs(x[1]))[:8]},
                    model=RM.m['tag'], calibration={k: v for k, v in RM.calib.items() if k != 'method'}, calibration_method=RM.calib['method'])
    json.dump(port, open(os.path.join(HERE, 'runs', date, 'portfolio.json'), 'w'), indent=1)
    rmod = dict(model=RM.m['tag'], model_as_of=RM.m['as_of'], vol_before=round(RM.risk(w_h)['total_vol'], 4) if w_h else 0.0,
                vol_after=round(vol_p, 4), share_of_risk_after=risk_share,
                note='Annualized vol of the whole account (holdings + all suggested buys, rest in cash): blended vols, recalibrated factor-model correlations.') if RM else None
    for s in syms:
        r = res[s]; S = r['spot']; c = caps[s]; w_ = wf[s]; hs = hi[names.index(s)]
        if 'target_above_last' in c: bind = 'target_above_last'
        elif 'saved_for_later' in c: bind = 'saved_for_later'
        elif 'excluded' in c: bind = 'excluded'
        elif 'no_driver_model' in c: bind = 'no_driver_model'
        elif 'research_before_print' in c: bind = 'research_before_print'
        elif 'big_miss_block' in c: bind = 'big_miss_block'
        elif 'deal_spread_only' in c: bind = 'deal_spread_only'
        elif 'tape_hold' in c: bind = 'tape_hold'
        elif 'below_beta_return' in c: bind = 'below_beta_return'
        elif 'ai_cap' in c: bind = 'ai_cap'
        elif 'position_limit' in c: bind = 'position_limit'
        elif s in HT: bind = HT[s]  # 2026-11-30: bought at its held-name target / target rounds to 0 / not a Sharpe gain at it
        elif s in AI and (s in ai_cut or info.get('ai_cap_nu', 0) > 0) and (s in sharpe_cut or hs - wo[s] >= 1e-4): bind = 'ai_cap'
        elif s in sharpe_cut: bind = 'sharpe_gate'
        elif hs - wo[s] < 1e-4: bind = min(c, key=c.get)
        elif cash - sum(sh[o]*res[o]['spot'] for o in syms) < max(res[o]['spot'] for o in syms) and sum(wopt) >= budget - 1e-4: bind = 'cash'
        else: bind = 'joint'
        o = dict(symbol=s, as_of=date, spot=S, total_wealth=round(W, 2), cash_available=round(cash, 2), rf=r_f,
                 mu=round(mu[s], 4), mu_for_sizing=round(mu_solve[s], 4), market_kelly_fraction=MKF, sigma=round(sig[s], 4), full_kelly=round((mu[s] - r_f)/sig[s]**2, 4), mu_before_conviction=round(mu_raw[s], 4),
                 conviction=CONV.get(s), industry=ind[s], rho_to_holdings={h: round(rho[s, h], 3) for h in held},
                 rho_to_candidates={h: round(rho[s, h], 3) for h in syms if h != s}, rho_source={h: src[s, h] for h in names if h != s},
                 caps={k: round(v, 4) for k, v in c.items()}, binding=bind, last_print=LP.get(s), research_as_of=r.get('research_as_of'), weight_continuous=round(wo[s], 4), weight=round(w_, 4),
                 target=r['target'], gate_passed=r['target'] > S, supervisor_sizing=sizing[s], method=__doc__.split('\n\n')[0],
                 risk_model=rmod, portfolio={k: port[k] for k in ('expected_return', 'volatility', 'sharpe', 'beta') if k in port},
                 shares=sh[s], dollars=round(sh[s]*S, 2), pct_of_new_cash=round(sh[s]*S/cash, 4) if cash else 0,
                 risk_share=risk_share.get(s, 0.0), loss_at_stop=round(sh[s]*(S - r['stop_loss']), 2) if r.get('stop_loss') is not None else None,
                 big_miss_block=BM.get(s), beta_bar=None if BAR.get(s) is None else round(BAR[s], 4), ai_name=AI.get(s), deal_block=DEAL_BLOCK.get(s))
        os.makedirs(os.path.join(HERE, 'runs', date, s), exist_ok=True)
        json.dump(o, open(os.path.join(HERE, 'runs', date, s, 'allocation.json'), 'w'), indent=1)
        print(f"{s:6} buy {sh[s]:3d} sh = ${o['dollars']:7,.0f} ({o['dollars']/W*100:4.1f}% of wealth, {o['risk_share']*100:4.1f}% of risk)  {ind[s]:6} "
              f"binding={bind:17} mu={mu[s]:+.3f} sigma={sig[s]:.3f} cap={hs:.3f} w*={wo[s]:.3f}")
    print(f"book: expected {exp_ret:+.1%} (options market alone {exp_mkt:+.1%}), vol {vol_p:.1%} (option market {port.get('volatility_option_market', 0):.1%}, raw model {port.get('volatility_raw_model', 0):.1%}), "
          f"Sharpe {port['sharpe']}, beta {port.get('beta')}, invested {port['invested']:.0%}, industries {port['industry_risk_share']}")
