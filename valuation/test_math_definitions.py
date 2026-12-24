"""Definition tests (RULES.md 29; 2026-11-30 math audit). Each test checks a number against the DEFINITION of the statistic its
name claims (a median has P = 0.5, a mean is the integral, a tilt moves the centre by exactly its log shift, a floor compares
like with like, an overlapping-window standard error does not shrink with re-marks). Synthetic cases always run; live cases
read the newest runs/D (D = latest folder with portfolio.json) and check every name.

Known violations (data/method_factors.json known_violations) are reported, not failed; a NEW violation fails, and so does a
listed one that no longer happens (take it off the list).   python3 test_math_definitions.py"""
import glob, json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, 'scoring'))
import same
import combine as C
N, Ninv = C.N, C.Ninv
KNOWN = set((json.load(open(os.path.join(HERE, 'data', 'method_factors.json'))).get('known_violations') or {}))
found, fails = set(), []


def ok(cond, msg):
    if not cond: fails.append(msg)


def violation(key, cond, msg):
    """cond True = the definition is violated. Known keys are recorded; unknown ones fail."""
    if cond:
        found.add(key)
        if key not in KNOWN: fails.append(f'NEW VIOLATION {key}: {msg}')


def page_date():
    ds = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(HERE, 'runs', '*', 'portfolio.json')))
    return ds[-1] if ds else None


# ---------------------------------------------------------------- synthetic
def synthetic():
    # split lognormal (model_engine.run_set): median, quantiles and mean by their definitions
    b, sd, su = 100.0, 0.25, 0.40; Z90 = Ninv(0.9)
    P = lambda K: 1 - N(math.log(K / b) / (sd if K < b else su))
    ok(same.float_eq(P(b), 0.5), 'split lognormal: P(median) != 0.5')
    ok(same.float_eq(P(b * math.exp(-Z90 * sd)), 0.9) and same.float_eq(P(b * math.exp(Z90 * su)), 0.1), 'split lognormal: q10/q90')
    mean_formula = b * (math.exp(sd ** 2 / 2) * N(-sd) + math.exp(su ** 2 / 2) * N(su))
    g = [b * math.exp(-8 + 16 * i / 40000) for i in range(40001)]
    mean_num = g[0] + sum((P(g[i]) + P(g[i - 1])) / 2 * (g[i] - g[i - 1]) for i in range(1, len(g)))
    # tol-ok: solver numerical integration or quantile search approximates the closed form
    ok(abs(mean_formula / mean_num - 1) < 1e-4, f'split lognormal mean formula {mean_formula:.4f} vs integral {mean_num:.4f}')
    # split Student-t (model_engine.split_t, Kilian 2026-12-03 card 'Split-t, recent tails'): P10 / median / P90 at the split
    # lognormal's points, tails beyond fatter, mean = the TAIL_GRID midpoint-quantile average of the price
    import model_engine as E
    Pt, mt, qt = E.split_t(b, sd, su)
    ok(same.float_eq(Pt(b), 0.5), 'split t: P(median) != 0.5')
    ok(same.float_eq(Pt(b * math.exp(-Z90 * sd)), 0.9) and same.float_eq(Pt(b * math.exp(Z90 * su)), 0.1), 'split t: q10/q90 off the lognormal anchors')
    ok(same.float_eq(qt['q10'] / (b * math.exp(-Z90 * sd)), 1) and same.float_eq(qt['q90'] / (b * math.exp(Z90 * su)), 1), 'split t: quantiles q10/q90')
    ok(Pt(b * math.exp(-3 * sd)) < P(b * math.exp(-3 * sd)) and Pt(b * math.exp(3 * su)) > P(b * math.exp(3 * su)), 'split t: tails not fatter than the lognormal')
    for k in ('q25', 'q75'): ok(same.float_eq(Pt(qt[k]), (1 - int(k[1:]) / 100)), f'split t: {k} not the quantile of its own P')
    cdf, qf, grid = E.tail_shape(); n = len(grid)
    lo_, hi_ = qf(0.5 / n), qf(1 - 0.5 / n)
    gg = [lo_ + (hi_ - lo_) * i / 200000 for i in range(200001)]  # mean of the price over the same quantile range by its CDF
    ex = lambda z: b * math.exp((sd if z < 0 else su) * z)
    m_num = sum((ex(gg[i]) + ex(gg[i - 1])) / 2 * (cdf(gg[i]) - cdf(gg[i - 1])) for i in range(1, len(gg))) / (1 - 1 / n)
    # tol-ok: solver numerical integration or quantile search approximates the closed form
    ok(abs(mt / m_num - 1) < 2e-3, f'split t mean {mt:.4f} vs integral over P{50 / n:.3f}..P{100 - 50 / n:.3f} {m_num:.4f}')
    # allocate.moments: lognormal mean / s.d. identity
    import allocate as A
    s = 0.35; S = 100.0; med = 110.0; mean = med * math.exp(s * s / 2)
    res = dict(symbol='ZZZZ', spot=S, expected=mean, quantiles=dict(q10=med * math.exp(-1.2816 * s), q90=med * math.exp(1.2816 * s)))
    mu, sig = A.moments(res)
    true_sd = mean * math.sqrt(math.exp(s * s) - 1) / S
    # tol-ok: solver numerical integration or quantile search approximates the closed form
    ok(same.float_eq(mu, (mean / S - 1)) and abs(sig / true_sd - 1) < 1e-3, f'allocate.moments: sd {sig:.4f} vs lognormal {true_sd:.4f}')
    # combine.touch_prob: zero drift, reflection principle P(touch) = 2 P(end beyond)
    T = 1.0; v = 0.3; sf = lambda K: 1 - N(math.log(K / S) / (v * math.sqrt(T)))
    L = 80.0; p_end = 1 - sf(L)
    # tol-ok: solver numerical integration or quantile search approximates the closed form
    ok(abs(C.touch_prob(S, L, T, sf, S) - 2 * p_end) < 1e-3, 'touch_prob: zero-drift reflection 2 x P(end below)')
    # The buy floor is an ODDS rule (Kilian card 2026-11-30 'Keep median, relabel as odds'): bought at Entry below, the median
    # 12-month outcome (target + dividends) earns exactly the bar, so P(return > bar) = 50%. A zero-edge name (mean = bar) fails
    # it by about s^2/2 by design (margin of safety at entry; fewer marginal buys and swaps).
    bar = 0.12; s = 0.40; target = S * (1 + bar)
    old_basis = A.BAR_BASIS
    try:
        A.BAR_BASIS = 'target'; import divs; dy0 = divs.dy; divs.dy = lambda *a: 0.0
        r_tested = A.bar_return('ZZZZ', None, target, S)
    finally:
        A.BAR_BASIS = old_basis; divs.dy = dy0
    p_beat = 1 - N(math.log(S * (1 + bar) / target) / s)
    ok(same.float_eq(r_tested, bar) and same.float_eq(p_beat, 0.5),
       f'buy floor = 50% odds of beating the bar: median return tested {r_tested:.4f} vs bar {bar:.4f}, P(beat) {p_beat:.3f}')
    # scoring: 500 daily re-marks of two 12-month outcomes are 2 observations, not 500
    import datetime as dt
    from scores import overlap_mean_se
    by = {(dt.date(2025, 1, 2) + dt.timedelta(days=i * 365 // 250)).isoformat(): [1.0 if i < 250 else -1.0] for i in range(500)}
    mu_, se, n, w = overlap_mean_se(by)
    ok(se is not None and se > 0.3, f'overlapping 12m scoring s.e. {se} (two independent outcomes give ~0.5; s.d./sqrt(500) gives 0.045)')
    # model_engine.deal_mix: the key named median must be the mixture's median
    import model_engine as ME
    import types
    out = dict(median=100.0, mean=105.0, quantiles={}, p10_p90={}, P=lambda K: 1 - N(math.log(K / 100.0) / 0.3), base=dict(horizon='2027-11-30', horizon_value=100.0))
    ev = [dict(name='x', probability=0.7, probability_basis='test', price_per_share=130.0, deal_sd_log=0.03)]
    try:
        d = ME.deal_mix(ev, out)
        # tol-ok: solver numerical integration or quantile search approximates the closed form
        violation('deal_mix_median_is_weighted_average', abs(out['P'](out['median']) - 0.5) > 0.01,
                  f"deal_mix median {out['median']:.2f} has P = {out['P'](out['median']):.3f}; the mixture median is {d['median_mixture']:.2f}")
    except Exception as e: fails.append(f'deal_mix synthetic case failed to run: {e}')
    # model_engine.set_P (Kilian 2026-12-07 card 'Exact, off the grid'): a stored set rebuilds the engine's own P exactly, the
    # split t alone and with a deal mixture (stored as model_engine.json writes it: JSON, horizon a string)
    st = dict(median=100.0, side_vol=dict(down=sd, up=su), shape=dict(kind='split Student-t', df_down=ME.TAIL_DF_DOWN, df_up=ME.TAIL_DF_UP),
              base=dict(horizon='2027-11-30', horizon_value=100.0))
    Kt = [40.0, 70.0, 99.0, 100.0, 101.0, 130.0, 131.0, 200.0, 400.0]
    ok(max(abs(ME.set_P(st)(K) - Pt(K)) for K in Kt) < 1e-12, 'set_P: split t set does not rebuild split_t')
    o2 = dict(median=100.0, mean=mt, quantiles=dict(qt), p10_p90=dict(p10=1.0, p90=1.0), P=Pt, base=dict(horizon='2027-11-30', horizon_value=100.0))
    d2 = ME.deal_mix([dict(name='x', probability=0.7, probability_basis='test', price_per_share=130.0, deal_sd_log=0.03)], o2)
    st2 = json.loads(json.dumps(dict(st, median=o2['median'], deal=d2), default=str))
    ok(max(abs(ME.set_P(st2)(K) - o2['P'](K)) for K in Kt) < 1e-12, 'set_P: deal set does not rebuild the deal mixture')
    # combine.pool_sf: the blended P is the weighted pool of the exact legs; the median has P = 0.5 exactly; a tilt moves every
    # quantile by exactly e^tilt; the options leg is the lognormal with mean forward x (1 + premium)^T
    Kl = [S * m_ for m_ in (0.5, 0.7, 0.9, 1.0, 1.1, 1.3, 1.6, 2.0)]
    x = dict(market=dict(kind='lognormal', mean=108.0, vol=0.4, T=1.0), research=dict(kind='engine_set', set=st, log_shift=0.01),
             analysts=None, w_market=0.5, w_llm=0.5, w_analyst=0.0, tilt_log=-0.02)
    fm = C.leg_sf(x['market']); fl = C.leg_sf(x['research']); f0 = C.pool_sf(x, tilt=False); f1 = C.pool_sf(x)
    ok(max(abs(f0(K) - 0.5 * fm(K) - 0.5 * Pt(K * math.exp(-0.01))) for K in Kl) < 1e-12, 'pool_sf: not the 50/50 pool of the legs')
    g_ = [108.0 * math.exp(-6 + 12 * i / 40000) for i in range(40001)]
    m_num = g_[0] + sum((fm(g_[i]) + fm(g_[i - 1])) / 2 * (g_[i] - g_[i - 1]) for i in range(1, len(g_)))
    # tol-ok: solver numerical integration or quantile search approximates the closed form
    ok(abs(m_num / 108.0 - 1) < 1e-4, f'options leg lognormal mean {m_num:.4f} is not its mean parameter 108')
    for q_ in (0.1, 0.25, 0.5, 0.75, 0.9):
        a_, b_ = C.quantile(f0, q_, 1.0, 2000.0), C.quantile(f1, q_, 1.0, 2000.0)
        ok(same.float_eq(f0(a_), (1 - q_)), f'pool_sf: q{q_:.2f} has P {f0(a_):.6f}')
        # tol-ok: solver both quantiles come from a root search on the pool
        ok(abs(math.log(b_ / a_) + 0.02) < 1e-9, f'pool_sf: tilt moves q{q_:.2f} by {math.log(b_ / a_):+.6f} log, not -0.02')

    # equal risk contribution (erc.py; held-name targets since Kilian 2026-12-09 card 'Risk parity, no ceiling'): weights
    # sum to 1, are positive, every name's share of the book variance w_i (Sigma w)_i / w'Sigma w is 1/n, two uncorrelated
    # names sit at inverse vol, and the weights do not depend on any expected return (only Sigma enters)
    import erc
    sd_ = {'a': 0.25, 'b': 0.40, 'c': 0.60, 'd': 0.32}; rh_ = {('a', 'b'): 0.5, ('a', 'c'): 0.3, ('a', 'd'): -0.1, ('b', 'c'): 0.6, ('b', 'd'): 0.2, ('c', 'd'): 0.4}
    cv_ = lambda x, y: sd_[x] * sd_[y] * (1.0 if x == y else rh_.get((x, y), rh_.get((y, x))))
    we = erc.weights(list(sd_), cv_); rc = erc.risk_contributions(we, cv_)
    ok(same.float_eq(sum(we.values()), 1) and min(we.values()) > 0, 'erc: weights not positive or not summing to 1')
    ok(max(abs(v - 0.25) for v in rc.values()) < 1e-9, f'erc: risk contributions {rc} not all 1/4')
    w2 = erc.weights(['a', 'c'], lambda x, y: sd_[x] ** 2 if x == y else 0.0)
    ok(same.float_eq(w2['a'] / w2['c'], sd_['c'] / sd_['a']), 'erc: uncorrelated names not at inverse vol')


# ---------------------------------------------------------------- live
def engine_rerun(D, rl, mf):
    """True when model_engine.json mf changed after the D nightly read it: research_leg.engine_md5 (combine.py, 2026-12-16) is the
    file combine read; older results fall back to mf being over 10 min newer than D's last nightly engine step (multiple_remark.json,
    step 2h3; portfolio.json is rewritten in the day)."""
    import hashlib
    if rl.get('engine_md5'): return rl['engine_md5'] != hashlib.md5(open(mf, 'rb').read()).hexdigest()
    pf = os.path.join(HERE, 'runs', D, 'multiple_remark.json')
    return os.path.exists(pf) and os.path.getmtime(mf) > os.path.getmtime(pf) + 600


def live(D):
    import conviction as CV
    rows = CV.fractions(D)
    for f in sorted(glob.glob(os.path.join(HERE, 'runs', D, '*', 'result.json'))):
        r = json.load(open(f)); s = r['symbol']; Ks = [l['K'] for l in r['ladder']]; S = r['spot']
        lo, hi = S * 0.01, S * 20
        q = lambda col: C.quantile(C.survival_fn(Ks, [C.clip(l[col]) for l in r['ladder']]), .5, lo, hi)
        x = r.get('exact')
        if x:  # Kilian 2026-12-07 card 'Exact, off the grid': every level is read off the exact pool of the legs (combine.exact_sf)
            sf = C.exact_sf(r)
            for k, v in r['quantiles'].items():  # stored to 4 decimals: equal to the exact quantile within that rounding
                qx = C.quantile(sf, int(k[1:]) / 100, lo, hi)
                ok(same.same_rounded(qx, repr(float(v))), f'{s}: {k} {v} is not the exact pool quantile {qx:.6f} (P(close >= it) {sf(v):.6f})')
            ok(r['target'] == r['quantiles']['q50'], f'{s}: target is not the exact pool median')
            ok(same.same_rounded(sf(S), repr(float(r['p_gain']))), f"{s}: p_gain {r['p_gain']} is not the exact pool P(close >= spot) {sf(S):.4f}")
            ok(abs(min(r['quantiles'][C.STOP_Q], S * math.exp(-C.STOP_FLOOR_SD * r['iv30'] * math.sqrt(21 / 252))) / r['stop_loss'] - 1) < 1e-4, f'{s}: stop is not min({C.STOP_Q}, noise floor)')
            ok(not [l['K'] for l in r['ladder'] if not same.same_rounded(sf(l['K']), repr(float(l['final'])))], f'{s}: ladder final is not the exact pool at its strikes')
            if x['market']['kind'] == 'lognormal':
                pr = json.load(open(os.path.join(HERE, 'priors', D, f'{s}.json')))
                ok(same.float_eq(x['market']['mean'] / (pr['forward'] * (1 + pr['premium']) ** pr['horizon_years']), 1) and x['market']['vol'] == pr['atm_iv_1y'],
                   f'{s}: exact options leg is not the prior lognormal (forward x (1 + premium)^T, ATM IV)')
                fm = C.leg_sf(x['market']); bad = [l['K'] for l in pr['ladder'] if abs(fm(l['K']) - l['p_p']) > 1.5e-4]  # tol-ok: solver grid interpolation of the options leg approximates the prior ladder
                ok(not bad, f"{s}: exact options leg off the prior's ladder at K {bad} (more than its grid and rounding, 1.5e-4)")
        # tol-ok: solver numerical integration or quantile search approximates the closed form
        else: ok(abs(q('final') / r['target'] - 1) < 2e-3, f'{s}: target {r["target"]} is not the median of the final ladder ({q("final"):.4f})')
        # every log shift on result.json is a registered tilt (or Platt), and the target moved by exactly their sum
        shifts = {k for k, v in r.items() if isinstance(v, dict) and 'log_shift' in v and k != 'platt'}
        ok(shifts <= set(C.TILT_KEYS), f'{s}: result.json carries shifts {sorted(shifts - set(C.TILT_KEYS))} that combine.TILT_KEYS does not list')
        lt = sum(((r.get(k) or {}).get('log_shift') or 0.0) for k in C.TILT_KEYS)
        wm = r['method']['w_market']
        blend = [wm * l['market'] + (1 - wm) * l['llm_platt'] for l in r['ladder']]
        med0 = C.quantile(C.pool_sf(x, tilt=False), .5, lo, hi) if x else C.quantile(C.survival_fn(Ks, [C.clip(p) for p in C.monotone(blend)]), .5, lo, hi)
        # tol-ok: solver numerical integration or quantile search approximates the closed form
        ok(abs(math.log(r['target'] / med0) - lt) < (5.1e-5 / r['target'] + 1e-9 if x else 0.006), f'{s}: target / untilted median = {math.log(r["target"] / med0):+.4f} log, tilts sum {lt:+.4f}')
        # model research leg: its median sits on the engine model target (no centring shift; the engine target is a median)
        rl = r.get('research_leg') or {}
        if rl.get('source') in C.MODEL_SOURCES and rl.get('model_target'):
            # Read the leg's median from the leg's own distribution (model_engine.json model_ladder, moved by recentre_log), never
            # from the 15-strike result ladder: re-reading it there through a kinked scenario mix put CRDO 12-04 at 165.13 vs
            # 171.37 (3.6% between the 153 and 179 strikes) while the blended median moved 0.001% (audit 2026-12-07). The
            # stored ladder must equal the leg at every strike (rounding 5e-5, plus the frozen Platt shift).
            mf = os.path.join(HERE, rl.get('file') or '')
            ml = ((json.load(open(mf)).get('model_ladder') or {}).get('ladder')) if rl.get('file') and os.path.exists(mf) else None
            if x and x['research']['kind'] == 'engine_set':  # exact leg: the engine's own set, rebuilt (model_engine.set_P)
                import model_engine as ME
                eng = json.load(open(mf)); est = C.engine_set_spec(eng['sets']['supervisor'])
                # 2026-12-16: an engine run after the nightly (a re-mark, fix or Sheet rebuild) rewrites the file the nightly read, so
                # the equality is a combine check only while that file is unchanged: research_leg.engine_md5 (combine.py) is the file
                # combine read; results written before it carried the hash fall back to the engine file being newer than the
                # nightly's last engine step (multiple_remark.json, step 2h3; portfolio.json is rewritten in the day) by over 10 min. A re-run's figures reach the page at the next nightly;
                # one_target.py check still fails any research target (12m) the page and the engine disagree on.
                rerun = engine_rerun(D, rl, mf)
                same_set = json.dumps(est, sort_keys=True, default=str) == json.dumps(x['research']['set'], sort_keys=True, default=str)
                if rerun and not same_set: print(f'note {s}: {rl["file"]} re-run after the {D} nightly changed its set; the page takes it at the next nightly')
                elif not rerun: ok(same_set, f'{s}: exact research set is not the engine file set')
                P0 = ME.set_P(est); badm = [z['K'] for z in (ml or []) if not same.same_rounded(P0(z['K']), repr(float(z['p'])))]
                ok(not badm, f"{s}: engine set rebuilt off its own model_ladder at K {badm}")
                leg = C.leg_sf(x['research']); sh = (r.get('platt') or {}).get('log_shift') or 0.0
                ok(same.parts_add_up(x['research']['log_shift'], [rl['recentre_log'], sh]), f'{s}: exact research shift is not recentre + Platt')
                med = C.quantile(leg, .5, lo, hi); want = rl['model_target'] * math.exp((rl.get('mean_centre_log') or 0.0) + sh)
                ok(same.float_eq(med / want, 1), f"{s}: research-leg median {med:.2f} is not the engine model target {want:.2f}")
                bad = [l['K'] for l in r['ladder'] if not same.same_rounded(leg(l['K']), repr(float(l['llm_platt'])))]
                ok(not bad, f"{s}: result ladder llm_platt is not the research leg at K {bad}")
            elif ml and rl.get('distribution', '').startswith('model base case') and rl.get('recentre_log') is not None:
                sf0 = C.survival_fn([x['K'] for x in ml], [C.clip(x['p']) for x in ml])
                sh = (r.get('platt') or {}).get('log_shift') or 0.0
                leg = lambda K: sf0(K * math.exp(-rl['recentre_log'] - sh))
                med = C.quantile(leg, .5, lo, hi); want = rl['model_target'] * math.exp((rl.get('mean_centre_log') or 0.0) + sh)
                ok(same.float_eq(med / want, 1), f"{s}: research-leg median {med:.2f} is not the engine model target {want:.2f}")
                bad = [l['K'] for l in r['ladder'] if not same.same_rounded(leg(l['K']), repr(float(l['llm_platt'])))]
                ok(not bad, f"{s}: result ladder llm_platt is not the research leg at K {bad}")
            else:  # forecasters' ladder leg: it lives on these strikes, so the ladder median is the leg median
                # tol-ok: solver numerical integration or quantile search approximates the closed form
                ok(abs(q('llm_platt') / rl['model_target'] - 1) < 2e-3, f"{s}: research-leg median {q('llm_platt'):.2f} is not the engine model target {rl['model_target']:.2f}")
            me = os.path.join(HERE, 'runs', r['research_as_of'], s, 'model_engine.json')
            if os.path.exists(me):
                st = json.load(open(me))['sets'].get('supervisor') or {}
                # tol-ok: solver numerical integration or quantile search approximates the closed form
                if st.get('deal'): violation('deal_mix_median_is_weighted_average', abs(st['deal']['median_mixture'] / st['median'] - 1) > 1e-3, f'{s}: deal median')
                elif st.get('median'):  # after an engine re-run the page's figure is the nightly's (one_target.py checks it at cents)
                    mt = json.load(open(me))['model_target'] if engine_rerun(D, rl, me) else rl['model_target']
                    ok(same.float_eq(st['median'] / mt, 1), f'{s}: model_target is not the engine set median')
        # means are exact (2026-11-30, Kilian "fix the options mean too"): options leg = forward x (1 + premium)^T, the pool mean is
        # the weighted mean of the legs, scaled by e^tilt; never a 15-strike ladder integral (its tail overstated wide names up to 6%)
        mp = r.get('mean_parts')
        if mp:
            pr = json.load(open(os.path.join(HERE, 'priors', D, f'{s}.json')))
            ok(same.same_rounded(pr['forward'] * (1 + pr['premium']) ** pr['horizon_years'], repr(float(mp['market']))), f'{s}: options-leg mean is not forward x (1 + premium)^T')
            e_ = ((1 - mp['w_analyst']) * (wm * mp['market'] + (1 - wm) * mp['research']) + mp['w_analyst'] * mp['analysts']) * math.exp(mp['tilt_log'])
            # the parts are stored at 4 places: the formula over their exact printed ranges (weights >= 0, e^t rising) meets the stored expected (RULES 54)
            _rg = lambda k: same.printed_range(mp[k]) if k != 'tilt_log' else (same.exact(mp[k]), same.exact(mp[k]))
            _f = lambda i: ((1 - same.exact(mp['w_analyst'])) * (same.exact(wm) * _rg('market')[i] + (1 - same.exact(wm)) * _rg('research')[i]) + same.exact(mp['w_analyst']) * _rg('analysts')[i])
            _lo, _hi = float(_f(0)) * math.exp(mp['tilt_log']), float(_f(1)) * math.exp(mp['tilt_log']); _el, _eh = same.printed_range(r['expected'])
            ok(_el <= same.exact(repr(_hi)) and same.exact(repr(_lo)) <= _eh, f"{s}: expected {r['expected']} is not the pool of the exact leg means ({e_:.4f})")
            ok(same.float_eq(mp['tilt_log'], lt), f'{s}: mean_parts tilt is not the sum of combine.TILT_KEYS')
        # conviction: the options part carries no tilt, and the parts add up to mu
        c = rows.get(s)
        if c:
            ok(same.parts_add_up(c['mu'], [c['mu_market'], c['tilt'], c['alpha']]), f'{s}: conviction parts do not add to mu')
            m_untilted = c['mu_market'] - __import__('divs').dy(s, S)
            ok(same.same_rounded((1 + m_untilted) * (math.exp(lt) - 1), repr(float(c['tilt']))), f"{s}: conviction tilt {c['tilt']} is not (1 + m)(e^t - 1) over all of combine.TILT_KEYS (t {lt:+.4f})")


if __name__ == '__main__':
    synthetic()
    D = sys.argv[1] if len(sys.argv) > 1 else page_date()
    if D: live(D)
    stale = KNOWN - found - {k for k in KNOWN if k.startswith('_')}
    for k in stale: fails.append(f'known violation {k} no longer happens: take it off data/method_factors.json known_violations')
    for k in sorted(found & KNOWN): print('KNOWN VIOLATION (open, see data/method_factors.json):', k)
    if fails:
        print('FAIL'); [print(' -', x) for x in fails]; sys.exit(1)
    print(f'test_math_definitions ok ({D or "synthetic only"})')
