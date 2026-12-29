"""Standard valuation model (Option 1, Kilian 2026-10-13): every forecaster hands over one assumption set in a fixed
format (`model_inputs`), this script runs the same DCF + horizon-multiple (+ optional sum-of-the-parts and custom
methods) on each, and the supervisor's reconciled set gives the model's 12-month target. Runs beside the current
target (trial) until Kilian decides how much weight it gets.

Usage:
  python3 model_engine.py check FILE.json            -> validates and values the `model_inputs` in an agent/supervisor
                                                         file (or a bare model_inputs file); prints the result
  python3 model_engine.py run DATE SYM               -> values every agent set and the supervisor's reconciled set,
                                                         writes runs/DATE/SYM/model_engine.json

Model (all money in the set's `unit`, e.g. $M; rates as fractions):
  Years i = 1..N follow the base fiscal year (base.fy_end). For each: revenue = prior x (1 + revenue_growth);
  EBIT = revenue x ebit_margin (GAAP, after stock comp, unless ebit_basis = "adjusted");
  NOPAT = EBIT x (1 - tax_rate); FCFF = NOPAT + D&A - capex - nwc_pct_incr_rev x (revenue - prior revenue)
  [- SBC x (1 - tax) when ebit_basis = "adjusted" and sbc_treatment = "cost"].
  Value at the horizon date H (as_of + 1 year):
   DCF leg: FCFF after H (the year straddling H pro rata) discounted at the WACC to H, plus terminal value at year N
     (Gordon: FCFF_N x (1+g) / (WACC - g); or exit: terminal EV/EBITDA x EBITDA_N), discounted to H.
   Multiple legs: each horizon multiple x its metric at H (EV/EBITDA, EV/EBIT, EV/sales, EV/gross profit, P/E or FCF yield), next or
     last twelve months (`basis`), interpolated between fiscal years; EV/FCF = plain unlevered FCF (FCFF + stock comp where `sbc_expensed`) x multiple, bridged like the EV legs (Kilian 2026-11-17); P/E and FCF yield can take a stated EPS / FCF
     per share. Diagnostic: the WACC at which the DCF equals the multiples (reverse DCF).
     EV/gross profit (Kilian card 2026-11-16 'B': loss-makers and near-zero earners, in place of EV/sales): gross profit =
     revenue x years[].gross_margin (a year inherits it; driver_build.years gross_profit / gross_margin, or a quarter build's
     gross_profit, set it); the leg refuses a set without it. Scenario `gross_margin` deltas move it (EBIT margin deltas do
     not); a `multiple` delta moves it in full turns (EV/sales takes a tenth). LTM, like EBIT, has no base-year term.
   SOTP leg (optional): sum of segment NTM metric x multiple.
   Equity = EV - net debt at H - minorities + adjustments (probability-weighted); per share = / shares at H.
   Net debt at H = net debt now - FCFF earned between the balance date and H x (1 - interest drag) + shareholder
   returns paid (dividends + buybacks); shares at H = shares now x (1 + shares.annual_change) ^ years, or a shares
   driver read on date H (shares.path). A researched point value (balance.net_debt_horizon, shares.horizon) is stated for
   one date (its *_horizon_date / horizon_date) and rolls to H on the model's own path (2026-11-02): net debt + the
   change in the cash roll between the two dates; shares x the share path's ratio between them.
   Custom methods: any other per-share value with its own weight and explanation (allowance for creative modeling).
  Horizon value = weighted mean of the legs (weights normalised). Scenarios (bear/base/bull) shift growth, margins,
  the multiple and the WACC; the 12-month distribution is a probability-weighted mix of lognormals around the
  scenario values (scenario_vol, default 0.15), and the model target is its median.

No DCF where it cannot be accurate (Kilian 2026-10-21 07:23Z): dcf_weight defaults to 0 and is forced to 0 for any name
not in data/review_settings.json dcf_policy.allowed; with no DCF leg the set needs no discount_rate and takes 3 projected
years (2 detailed years plus the year the horizon multiple reads). Sets written before keep their years, flagged.

Deep-modeling legs (Kilian 2026-10-19 20:31Z: "modeling work you would expect from a high-quality analysis rather than just
slapping multiples on stuff"); all optional, a set without them values exactly as before:
  segment_build: per-segment revenue growth and EBIT margin by year; total revenue and EBIT are the sums (plus any
     corporate_ebit per year), and every other driver (tax, D&A, capex, NWC, SBC) still applies to the total.
  rnpv: risk-adjusted NPV of programmes (peak sales, launch, ramp, loss of exclusivity, margin, probability of
     success, probability-weighted development costs), at the horizon; mode "leg" (own weight) or "adjustment".
  nav: reserve-life net asset value (production x (price deck x (1 - royalty) - unit cost) - capex, taxed, owned share,
     discounted at a real rate), less corporate G&A, x a P/NAV multiple; an EV-level leg.
  reit: P/AFFO (AFFO per share at the horizon, stated or built from the rows) and NAV (forward NOI / cap rate + other
     assets), each its own leg.
  sotp: explicit sum of the parts with a method per part (multiple, value, cash_flows, fixed_dcf, rnpv, nav), EV- or
     equity-level, an optional holding-company discount; its own leg. fixed_dcf (Kilian 2026-10-22 05:07Z: value SpaceX's
     compute segment like the neoclouds): the part states its own segment base, 3 years and signed contracts; the engine
     runs the neoclouds' fixed DCF on them (script rate for the whole name, fade to year 10, steady-state terminal,
     contracts to full term at their credit rate) and blends it with the part's EV/EBITDA multiple at dcf_policy
     segment_dcf.weight (0.6, the neocloud weight).
  stakes: probability-weighted equity stakes (scenario values x probabilities x ownership, less tax on the gain and a
     liquidity discount), added to equity on every leg like adjustments.
  financing_events: probable equity raises, convertibles and large debt deals not yet done (Kilian 2026-10-28): each states
     probability, probability_basis and its effect by the horizon (shares_added, net_debt_change, preferred_added,
     annual_cost after tax); shares, net debt and the preferred claim at H take probability x each, and earnings-based legs
     the after-tax interest on the expected net-debt change plus probability x annual_cost. Events after H add nothing.
  shares.stock_price {ref, date, symbol, build, lines}: the share price that stock pay turns into shares at. stock_price.py works the name's build out
     again at every close and stores net debt, share growth, share count and the interest lines under reprice; extract and value use them, for options too (Kilian 2026-12-23).
  shares.buyback (Kilian 2026-11-05, "only when it moves target by more than say 1%"): the research's buyback share path
     priced at one stock price (ref_price) re-priced at a later close. retired = [{from, to, shares}] are the shares the
     research retires (net of any price-scaled issuance) over each span at ref_price, spread evenly. With reprice {price,
     date} the engine adds k x the retired shares up to each date, k = 1 - ref_price / price (fewer shares when the stock
     is higher; the dollars spent and the cash roll are unchanged): to the forecast values of the shares.path driver
     (so every per-share term built on it follows), else to the shares at H after the stated-EPS count (a stated EPS or
     FCF per share is diluted by the same shares). buyback_reprice.py re-marks reprice to every close (nightly; Kilian
     2026-11-24 dropped the 1% bar). A rising research price path (e.g. scaled by EPS) scales by the same price / ref_price; a span with its own
     ref_price (a price the research assumed, not tied to the stock) is re-priced flat at the close.
  Extra scenario deltas: peak_sales_pct, pos_pct (rNPV), price_pct (NAV commodity deck), cap_rate (REIT NAV),
  stake_pct (stakes), segment-level growth/margin deltas follow revenue_growth / ebit_margin."""
import json, math, os, sys, datetime as dt, fastcopy
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import same, model_freeze  # RULES 54 exact matches; RULES 31 freeze
N_ = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
def Ninv_(p):
    lo, hi = -10.0, 10.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if N_(mid) < p: lo = mid
        else: hi = mid
    return (lo + hi) / 2
Z90 = Ninv_(0.90)  # 1.2816: downside = P10, upside = P90
# SD_MIN (2% side-vol floor) removed 2026-11-30 (Kilian 'fix 5-8'): a case on or across the base is a ModelError; a narrow side keeps its own vol and the width floor applies
SCEN_ALIAS = {'bear': 'downside', 'bull': 'upside'}  # Kilian 2026-10-30: "rename these to upside/downside going forward everywhere"
SCEN_PCTL = {'downside': 10, 'base': 50, 'upside': 90}
TRAIL_VOL_DOWN = 1.0  # downside floor = max(multiple-miss floor, this x trailing 12m daily vol); Kilian 2026-12-02 card 'Trailing 12m vol x1.0'
TAIL_DF_DOWN = 5.9  # split Student-t df, downside (P10..P0) tail; Kilian 2026-12-03 card 'Split-t, recent tails'
TAIL_DF_UP = 8.1    # split Student-t df, upside (P90..P100) tail; same card. Estimated: wrds/results/fat_tails_1203
TAIL_GRID = 2000    # mean = average of exp(log move) over this many midpoint quantiles (cuts the t's infinite lognormal mean at P0.025 / P99.975)


def _betacf(a, b, x):
    qab, qap, qam = a + b, a + 1, a - 1; c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > 1e-300 else 1e-300); h = d
    for m in range(1, 300):
        m2 = 2 * m; aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d; d = 1 / (d if abs(d) > 1e-300 else 1e-300); c = 1 + aa / c if abs(1 + aa / c) > 1e-300 else 1e-300; h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d; d = 1 / (d if abs(d) > 1e-300 else 1e-300); c = 1 + aa / c if abs(1 + aa / c) > 1e-300 else 1e-300
        de = d * c; h *= de
        if abs(de - 1) < 1e-14: break  # tol-ok: solver continued-fraction convergence stop for the incomplete beta
    return h


def _betai(a, b, x):  # regularized incomplete beta I_x(a, b)
    if x <= 0: return 0.0
    if x >= 1: return 1.0
    lb = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2): return math.exp(lb) * _betacf(a, b, x) / a
    return 1 - math.exp(lb) * _betacf(b, a, 1 - x) / b


def T_(x, nu):  # Student-t CDF
    p = 0.5 * _betai(nu / 2, 0.5, nu / (nu + x * x))
    return 1 - p if x > 0 else p


def Tinv_(p, nu):
    lo, hi = -1e3, 1e3
    for _ in range(120):
        mid = (lo + hi) / 2; was = lo, hi
        if T_(mid, nu) < p: lo = mid
        else: hi = mid
        if (lo, hi) == was: break  # no float left between the two: every further round gives the same pair
    return (lo + hi) / 2


# The grid below is 2,000 inverse-t solves: 3 s at the start of every program that values a model, 80% of a valuation (2026-12-28). It depends on
# nothing but the three constants and the solver above, so it is worked out once and read back to the last bit (test_tail_grid.py writes it); a change to any of them works it out again.
TAIL_FILE = f'{HERE}/tail_grid.json'
def _tail_grid(key, q):
    at = lambda i: q((i + 0.5) / key[2])  # source: the middle of step i, the same points the solve below uses
    try:
        with open(TAIL_FILE) as f: d = json.load(f)
        g = d['g']
        if d['made'] == list(key) and len(g) == key[2] and all(g[i] == at(i) for i in range(0, key[2], key[2] // 8)): return g  # source: own choice: eight points solved afresh, both tails, so a changed solver is seen
    except (OSError, ValueError, KeyError, TypeError): pass
    return [at(i) for i in range(key[2])]


_TG = {}
def tail_shape():
    """Split Student-t in log price (Kilian 2026-12-03 card 'Split-t, recent tails'): log(price / median) = side vol x g(U),
    g(u) = Tinv(u, df_side) x Z90 / Tinv(0.9, df_side), so P10 / median / P90 sit where the split lognormal put them and only
    the tails beyond (and the 25/75 band inside) change. Returns (cdf(z), quantile(u), grid of g at TAIL_GRID midpoints)."""
    key = (TAIL_DF_DOWN, TAIL_DF_UP, TAIL_GRID)
    if key not in _TG:
        kd, ku = Tinv_(0.9, TAIL_DF_DOWN) / Z90, Tinv_(0.9, TAIL_DF_UP) / Z90
        cdf = lambda z: T_(z * kd, TAIL_DF_DOWN) if z < 0 else T_(z * ku, TAIL_DF_UP)
        q = lambda u: Tinv_(u, TAIL_DF_DOWN) / kd if u < 0.5 else Tinv_(u, TAIL_DF_UP) / ku
        _TG[key] = (cdf, q, _tail_grid(key, q))
    return _TG[key]


def split_t(b, down, up):
    """The research leg's 12-month distribution around median b with side vols down / up: P(K) = P(price >= K), mean, quantiles."""
    cdf, q, g = tail_shape()
    P = lambda K: 1 - cdf(math.log(K / b) / (down if K < b else up))
    mean = b * sum(math.exp((down if x < 0 else up) * x) for x in g) / len(g)
    qs = {f'q{int(qq*100)}': b * math.exp(q(qq) * (down if qq < 0.5 else up)) for qq in (0.10, 0.25, 0.75, 0.90)}
    return P, mean, qs
MV_FILE = f'{HERE}/data/multiple_vol.json'  # multiple_vol.py: each name's own 5y multiple variability + the floor table
_MV = {}
def width_floor(sym):
    """Downside/upside width floor (Kilian 2026-11-01 10:53pm ET: "floor both sides with flags for cases like $t"): a side's
    vol may not be narrower than the 12-month exit-multiple miss alone for names whose own multiple swings as much (WRDS
    2005-24, k = 0.9 forecast since 2026-12-02 (was 0.8), P10/P90 by decile of the 5y sd of own log NTM P/E, linear between decile medians).
    Returns dict(down, up, sd, source, flags); a missing file is a ModelError (Kilian 2026-11-30 'fix 5-8')."""
    if 'd' not in _MV:
        try: _MV['d'] = json.load(open(MV_FILE))
        except (OSError, ValueError) as e: raise ModelError(f'width floor file {MV_FILE} missing or unreadable ({e}); run multiple_vol.py (no silent unfloored width since 2026-11-30)')
    d = _MV['d']
    e = d['names'].get(str(sym or '').upper()); fl = list((e or {}).get('flags') or [])
    if e and e.get('sd') is not None: sd, src = e['sd'], e['source']
    else: sd, src = d['panel_median_sd'], 'panel median (name not in data/multiple_vol.json)'; fl.append('no multiple history on file: panel median used')
    T = d['floor_table']
    def interp(key):
        if sd <= T[0]['sd']: return T[0][key]
        for a, b in zip(T, T[1:]):
            if sd <= b['sd']: return a[key] + (b[key] - a[key]) * (sd - a['sd']) / (b['sd'] - a['sd'])
        return T[-1][key]
    down = -interp('miss_p10') / Z90; out = dict(down=down, up=interp('miss_p90') / Z90, sd=sd, source=src, flags=fl, as_of_panel=d.get('as_of_panel'),
                                                  down_multiple=down)
    # Downside also at least TRAIL_VOL_DOWN x the name's trailing 12m daily vol (Kilian 2026-12-02 card 'Trailing 12m vol x1.0',
    # thread 'Widen driver-model downside cases'): the multiple-only floor left the earnings miss out (WRDS 2010-24 walk-forward:
    # 15.3% of outcomes below its P10; trailing vol x1.0 10.9%, IT/Comm names with vol >= 0.28 10.4%;
    # wrds/results/downside_floor_1202/README.md). Same statistic as the backtest: sd of 252 daily log returns x sqrt(252).
    if not sym: return out  # preload call (expected_miss.build): shared files only
    import market_dist
    tv = market_dist.realized_vol(str(sym or '').upper())
    if not tv: raise ModelError(f'trailing 12m vol for {sym}: no data/daily_{sym}.csv or portfolio daily file (downside floor since 2026-12-02; no silent multiple-only floor)')
    out['trailing_vol_1y'] = tv
    if TRAIL_VOL_DOWN * tv > down: out['down'] = TRAIL_VOL_DOWN * tv; out['down_source'] = f'trailing 12m daily vol {tv:.3f} x {TRAIL_VOL_DOWN:g}'
    else: out['down_source'] = 'exit-multiple miss floor'
    return out

def _ir(bal):
    """Kilian 2026-11-30 'fix 5-8': the set must state balance.interest_rate (was a silent 5% of net debt)."""
    if bal.get('interest_rate') is None: raise ModelError('balance.interest_rate missing: state the filed rate on net debt (no 5% default since 2026-11-30)')
    return bal['interest_rate']

def yfrac(a, b): return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days / 365.25

class ModelError(Exception): pass
class FrozenError(ModelError): pass
def _fz(what, **k):
    """No model work on a frozen name, whoever calls and whether or not the name is given (Kilian 2026-12-23 "that has to be a hard block"; model_freeze.guard, RULES 31)."""
    model_freeze.guard(what, err=FrozenError, **k)
MAX_YEARS = 5  # Kilian 2026-10-13 16:43Z: "don't try and model out to fy36 that's crazy"
MAX_YEARS_NO_DCF = 3  # Kilian 2026-10-21 07:23Z: "models should generally be 2-3 years of detailed multiples-based analysis"

# Fixed DCF (card dcf_v2_reenable; Kilian chose "Turn it on, tested weights" 2026-10-21 08:05Z). Agents no longer set the rate,
# the horizon past their detailed years, the terminal value or the DCF weight; the script does, from data/review_settings.json
# dcf_policy and data/erp/erp.json (erp_update.py). Evidence: wrds/results/dcf_bias/damodaran_erp.csv, damodaran_weights.csv.
_POL = {}
def dcf_policy():
    if 'p' not in _POL:
        try: _POL['p'] = (json.load(open(os.path.join(HERE, 'data', 'review_settings.json'))).get('dcf_policy') or {})
        except Exception: _POL['p'] = {}
    return _POL['p']

def erp_inputs():
    try: return json.load(open(os.path.join(HERE, 'data', 'erp', 'erp.json')))
    except Exception: return {}

def dcf_allowed(sym):
    """True when the name gets a DCF leg with weight under dcf_policy (mode v2: every name except the exclusions and the
    segments weighted 0; before 2026-10-21 08:05Z only names listed in `allowed`)."""
    pol = dcf_policy()
    if pol.get('mode') != 'v2': return sym in set(pol.get('allowed', []))
    return dcf_weight_for(sym)[0] > 0

def dcf_weight_for(sym, cap_usd_m=None):
    """(weight, why): the DCF weight for a name. Since 2026-10-21 13:50Z the default is 0 and only names in name_weights (the
    neoclouds) get a leg; otherwise a segment listed in segment_weights lowers the default; exclusions get 0."""
    pol = dcf_policy(); ex = pol.get('excluded') or {}
    if sym in ex: return 0.0, f'excluded: {ex[sym]}'
    nw = (pol.get('name_weights') or {}).get(sym)  # Kilian 2026-10-21 13:50Z: only the neoclouds keep the DCF leg
    if nw: return float(nw['weight']), f"named: {nw.get('why', '')}"
    w = pol.get('weight_default', 0.0); why = [f"default {w:.2f}"]
    segs = []
    try: sec = json.load(open(os.path.join(HERE, 'data', 'sectors.json'))).get(sym)
    except Exception: sec = None
    if sec: segs.append('sector:' + sec)
    for g, names in (pol.get('gics_groups') or {}).items():
        if sym in names: segs.append(g)
    if cap_usd_m and cap_usd_m > pol.get('mega_cap_usd_m', 2e5): segs.append('mega_200B')
    sw = pol.get('segment_weights') or {}
    for sg in segs:
        if sg in sw and sw[sg] < w: w = sw[sg]; why.append(f'{sg} {sw[sg]:.2f}')
    return w, '; '.join(why) + (f" (segments: {', '.join(segs)})" if segs else '')

def script_rate(mi, sym, spot, beta):
    """WACC = E/(E+D) x (rf + ERP x (c0 + c1 x beta)) + D/(E+D) x kd x (1 - t): rf = latest 10-year Treasury, ERP = the
    month's Damodaran implied premium, beta = the name's 2-year beta (priors), E = spot x diluted shares, D = positive net
    debt, kd = the set's argued pre-tax marginal cost of debt or rf + the policy spread, t = 21% unless argued."""
    pol = dcf_policy(); e = erp_inputs()
    if e.get('erp') is None or e.get('rf') is None: raise ModelError('data/erp/erp.json has no erp / rf: run erp_update.py')
    if spot is None or beta is None: raise ModelError('the fixed DCF needs the run\'s spot and beta (priors/DATE/SYM.json)')
    c0, c1 = pol.get('beta_line', [0.768, 0.232]); dr = mi.get('discount_rate') or {}
    ke = e['rf'] + e['erp'] * (c0 + c1 * beta)
    sh = mi['shares']; E = spot * need(sh, 'diluted_now', 'shares') * (1e-6 if mi.get('unit') == '$' else 1)
    if mi.get('unit') not in (None, '$M', '$'): raise ModelError(f"unit {mi.get('unit')}: the fixed DCF needs $M or $")
    D = max(need(mi['balance'], 'net_debt', 'balance'), 0) * (1e-6 if mi.get('unit') == '$' else 1)
    kd = dr.get('pre_tax_cost_of_debt') or e['rf'] + pol.get('kd_spread', 0.01); t = dr.get('debt_tax_rate', 0.21)
    w = (ke * E + kd * (1 - t) * D) / (E + D)
    return dict(wacc=w, ke=ke, kd=kd, debt_tax=t, rf=e['rf'], rf_date=e.get('rf_date'), erp=e['erp'], erp_month=e.get('erp_month'),
                beta=beta, equity_weight=E / (E + D), basis=f"rf {e['rf']:.4f} ({e.get('rf_date')}) + ERP {e['erp']:.4f} ({e.get('erp_month')}) x ({c0} + {c1} x beta {beta:.3f}) = ke {ke:.4f}; kd {kd:.4f} x (1 - {t:.2f}); equity weight {E / (E + D):.3f} -> WACC {w:.4f}")

def apply_dcf_policy(mi, sym, spot=None, beta=None):
    """(set, note). Mode v2: the DCF weight and rate are set by script (agents' dcf_weight and discount_rate.wacc are ignored for
    the DCF leg); weight 0 for exclusions, pre-profit names, segments weighted 0, or when spot / beta are missing.
    Before v2: the DCF weight set to 0 when the name is not allowed a DCF."""
    _fz('its model engine', mi=mi, sym=sym)
    pol = dcf_policy(); w0 = mi.get('dcf_weight', 0.0) or 0.0
    if pol.get('mode') == 'v2' and any(p.get('method') == 'fixed_dcf' for p in ((mi.get('sotp') or {}).get('parts') or [])):
        # segment neocloud DCF (Kilian 2026-10-22 05:07Z, SpaceX compute segment): the script sets the rate, fade and weight
        if spot is None or beta is None: raise ModelError('a fixed_dcf SOTP part needs the run\'s spot and beta (priors/DATE/SYM.json)')
        r_ = script_rate(mi, sym, spot, beta); sw_ = pol.get('segment_dcf', {})
        mi = dict(mi, _seg_dcf=dict(r_, weight=sw_.get('weight', 0.6), weight_why=sw_.get('why', ''), fade_to_year=pol.get('fade_to_year', 10),
                                    g=pol.get('terminal_growth', 0.03), ronic_default=pol.get('ronic_default', 0.15)))
    if pol.get('mode') != 'v2':
        if w0 > 0 and not dcf_allowed(sym): return dict(mi, dcf_weight=0.0), f'DCF weight {w0:.2f} -> 0 (dcf_policy, Kilian 2026-10-21)'
        return mi, None
    cap = spot * mi['shares']['diluted_now'] * (1e-6 if mi.get('unit') == '$' else 1) if spot and (mi.get('shares') or {}).get('diluted_now') else None
    w, why = dcf_weight_for(sym, cap)
    if w > 0 and (spot is None or beta is None): w, why = 0.0, 'no spot / beta for the script rate'
    if w > 0:
        try:
            rows = project(dict(mi, dcf_weight=0.0, _allow_long=True))
            if rows[-1]['nopat'] <= 0: w, why = 0.0, f"pre-profit: NOPAT in the last detailed year {rows[-1]['nopat']:.0f} <= 0"
        except ModelError: pass
    if w <= 0: return dict(mi, dcf_weight=0.0, _dcf=None), f'DCF weight {w0:.2f} -> 0 ({why})'
    r = script_rate(mi, sym, spot, beta)
    ctx = dict(r, weight=w, weight_why=why, fade_to_year=pol.get('fade_to_year', 10), g=pol.get('terminal_growth', 0.03),
               ronic=(mi.get('terminal') or {}).get('ronic') or pol.get('ronic_default', 0.15))
    return dict(mi, dcf_weight=w, _dcf=ctx), f"DCF v2: weight {w0:.2f} -> {w:.2f} ({why}); {r['basis']}"

def need(d, k, where):
    if d.get(k) is None: raise ModelError(f'{where}.{k} is missing')
    return d[k]

def n_forward(mi):
    """Projected years counted against the 3-year cap. 2026-11-02 (Kilian: "a three year model goes out to 2029"): in a quarterly set
    the first model year once it has reported quarters is the current year, so the cap counts the years after it."""
    n = len(mi.get('years') or []); q = mi.get('quarters') or {}
    if q: return n - 1 if (q.get('actual') or 0) > 4 else n
    # 2026-11-02 (annual sets rolled to FY2029): an annual set whose balance sheet date is past the base fiscal year end is
    # inside its first model year, so that year is the current one and the cap counts the years after it
    b0 = (mi.get('base') or {}).get('fy_end'); ba = (mi.get('balance') or {}).get('as_of')
    return n - 1 if b0 and ba and str(ba) > str(b0) and n > 3 else n

def project(mi):
    _fz('its model engine', mi=mi)
    b = need(mi, 'base', 'model_inputs'); yrs = need(mi, 'years', 'model_inputs')
    if len(yrs) < 3: raise ModelError('give at least 3 projected years')
    cap = MAX_YEARS_NO_DCF if dcf_policy().get('mode') == 'v2' or not (mi.get('dcf_weight', 0.0) or 0) > 0 else MAX_YEARS  # v2: the engine extends to year 10
    if n_forward(mi) > cap and not mi.get('_allow_long'): raise ModelError(f'{len(yrs)} projected years: use 3' + (f' to {cap}' if cap > 3 else '') + ' (Kilian 2026-10-21: 2-3 detailed years, the third is the year the horizon multiple reads; the engine itself fades the DCF to year 10)')
    rev = need(b, 'revenue', 'base'); end0 = need(b, 'fy_end', 'base'); out = []
    prev = dict(revenue=rev); last = {}
    sb = seg_build(mi, len(yrs))  # 2026-10-19: per-segment driver build (None when the set has no segment_build)
    for i, y in enumerate(yrs, 1):
        y = {**{k: v for k, v in last.items() if k != 'label'}, **y}  # a year inherits drivers it does not restate
        last = y
        if sb:
            r = sb['revenue'][i - 1]; ebit = sb['ebit'][i - 1] + y.get('corporate_ebit', 0)
        else:
            r = prev['revenue'] * (1 + need(y, 'revenue_growth', f'years[{i}]'))
            ebit = r * need(y, 'ebit_margin', f'years[{i}]')
        tax = need(y, 'tax_rate', f'years[{i}]')
        da = r * y.get('da_pct_rev', 0); capex = r * y.get('capex_pct_rev', 0); sbc = r * y.get('sbc_pct_rev', 0)
        dnwc = y.get('nwc_pct_incr_rev', 0) * (r - prev['revenue'])
        fcff = ebit * (1 - tax) + da - capex - dnwc
        if mi.get('ebit_basis') == 'adjusted' and mi.get('sbc_treatment', 'cost') == 'cost': fcff -= sbc * (1 - tax)
        end = (dt.date.fromisoformat(end0) + dt.timedelta(days=round(365.25 * i))).isoformat()
        row = dict(i=i, label=y.get('label', f'Y{i}'), end=end, revenue=r, ebit=ebit, ebitda=ebit + da, nopat=ebit * (1 - tax),
                   da=da, capex=capex, dnwc=dnwc, sbc=sbc, fcff=fcff, tax=tax,
                   returns=r * y.get('shareholder_returns_pct_rev', 0) + y.get('shareholder_returns', 0) + y.get('other_uses', 0), other_uses=y.get('other_uses', 0),
                   adj_ebitda=ebit + da + r * y.get('adj_ebitda_addback_pct_rev', 0))
        if y.get('gross_margin') is not None: row['gross_profit'] = r * y['gross_margin']  # 2026-11-16: EV/gross profit leg (optional row)
        if sb: row['segments'] = {k: dict(revenue=round(v['revenue'][i - 1], 2), ebit=round(v['ebit'][i - 1], 2)) for k, v in sb['by'].items()}
        out.append(row); prev = row
    return out

def extend_rows(mi, rows, ctx):
    """Fixed DCF horizon (card dcf_v2_reenable): years N+1 .. T (T = 10) follow the last detailed year. Revenue growth fades
    linearly from year N's rate to the terminal g by year T; EBIT margin, tax, D&A, SBC and the NWC ratio stay at year N's;
    capex moves linearly to the steady state by year T, where net reinvestment (capex - D&A + NWC) = g / RONIC x NOPAT."""
    T = ctx['fade_to_year']; g = ctx['g']; ron = max(ctx['ronic'], ctx['wacc']); last, prev = rows[-1], rows[-2]
    N = last['i']; out = [dict(r) for r in rows]
    if N >= T: return out
    rev = last['revenue']; gN = rev / prev['revenue'] - 1; m = last['ebit'] / rev; tax = last['tax']
    da_p = last['da'] / rev; cap0 = last['capex'] / rev; sbc_p = last['sbc'] / rev
    nwc = last['dnwc'] / (rev - prev['revenue']) if rev != prev['revenue'] else 0.0
    cost_sbc = mi.get('ebit_basis') == 'adjusted' and mi.get('sbc_treatment', 'cost') == 'cost'
    nopat_p = m * (1 - tax) - (sbc_p * (1 - tax) if cost_sbc else 0)
    steady = da_p + g / ron * nopat_p - nwc * g / (1 + g)
    for k in range(N + 1, T + 1):
        f = (k - N) / (T - N); gk = gN + (g - gN) * f; r = rev * (1 + gk); ebit = r * m
        da = r * da_p; capex = r * (cap0 + (steady - cap0) * f); dnwc = nwc * (r - rev); sbc = r * sbc_p
        fcff = ebit * (1 - tax) + da - capex - dnwc - (sbc * (1 - tax) if cost_sbc else 0)
        end = (dt.date.fromisoformat(mi['base']['fy_end']) + dt.timedelta(days=round(365.25 * k))).isoformat()
        out.append(dict(i=k, label=f'fade Y{k}', end=end, revenue=r, ebit=ebit, ebitda=ebit + da, nopat=ebit * (1 - tax), da=da, capex=capex,
                        dnwc=dnwc, sbc=sbc, fcff=fcff, tax=tax, growth=gk, returns=0.0, adj_ebitda=ebit + da, extended=True))
        rev = r
    return out

def contracts_value(mi, H, tH, d):
    """Signed contracts (lease, PPA, offtake) to their full term at the counterparty's credit rate: `contracts` = [{name,
    cash_flows: after-tax cash flow per fiscal year from year 1, credit_rate, source}]. Returns (PV at H, cash flow by year)."""
    tot, by = 0.0, {}
    for c in mi.get('contracts') or []:
        cr = need(c, 'credit_rate', 'contracts') + d.get('wacc', 0)
        for k, cf in enumerate(need(c, 'cash_flows', 'contracts'), 1):
            by[k] = by.get(k, 0.0) + cf
            if k <= tH: continue
            tot += cf * (k - max(k - 1, tH)) / (1 + cr) ** (k - tH)  # the year straddling H pro rata, end-of-year discounting as the DCF
    return tot, by

def ntm(rows, base_end, at, key):
    """Next-twelve-months value of `key` starting at date `at`, from fiscal-year rows (linear by time)."""
    t0 = yfrac(base_end, at); tot = 0.0
    for r in rows:
        a, b = r['i'] - 1, r['i']  # fiscal year r spans [a, b] in years after base_end
        ov = max(0.0, min(b, t0 + 1) - max(a, t0))
        tot += ov * r[key]
    if t0 + 1 > rows[-1]['i']: raise ModelError('projection too short for the horizon NTM: add years')
    return tot

def stock_pay_charged(mi, tax):
    """The part of a quarter's stock pay the set's cash flow is after (None: none of it, the EBIT is before stock pay): after tax where the engine
    takes it off, all of it where EBIT already is after it."""
    if mi.get('ebit_basis') == 'adjusted' and mi.get('sbc_treatment', 'cost') == 'cost': return 1 - tax
    return 1.0 if str(mi.get('ebit_basis') or 'gaap').startswith('gaap') or any(h.get('sbc_expensed') is True for h in mi.get('horizon_multiples') or [] if isinstance(h, dict)) else None

def quarter_rows(mi, rows):
    """Quarterly sets (model_drivers, Kilian 2026-10-29): the quarter rows scaled to their fiscal year's row, so scenario and
    segment deltas applied to the years reach the quarters. Forecast quarters take the year's change (actual quarters stay as
    reported) unless the forecast sum would flip sign; D&A, capex and SBC the set does not build by quarter and NWC change
    follow the quarter's revenue share (NWC change: nwc below, where the set states what filed quarters used or a seasonal pattern); tax, NOPAT, EBITDA and FCFF are derived as in project(). Returns: what a filed quarter
    paid stays in it and the forecast quarters share only the rest of the year's total by revenue (payouts below)."""
    _fz('its model engine', mi=mi)
    Q = mi.get('_quarters')
    if not Q: return None
    cost_sbc = mi.get('ebit_basis') == 'adjusted' and mi.get('sbc_treatment', 'cost') == 'cost'; out = []; start = Q['start']
    def fit(qs, key, tot):
        a = sum(x[key] for x in qs if x['actual']); f = sum(x[key] for x in qs if not x['actual'])
        if abs(f) > 1e-9 and (tot - a) / f > 0: return [x[key] * ((tot - a) / f if not x['actual'] else 1.0) for x in qs]
        s_ = sum(x[key] for x in qs)
        return [x[key] * tot / s_ for x in qs] if abs(s_) > 1e-9 else [tot / len(qs)] * len(qs)
    def payouts(qs, key, tot, w):  # 2026-12-29: the year's total was spread over all four quarters by revenue, so part of what filed quarters had already paid was charged again after the balance date (ABT $378M). A filed quarter with no stated payout keeps the spread
        f = [0.0 if x['actual'] else v for x, v in zip(qs, w)]
        if not any(f) or not any(x['actual'] for x in qs) or any(x['actual'] and key not in x for x in qs): return [tot * v for v in w]
        rest = tot - sum(x[key] for x in qs if x['actual'])
        return [x[key] if x['actual'] else rest * v / sum(f) for x, v in zip(qs, f)]
    def nwc(qs, tot, w, rev):  # 2026-12-29 (DY: filed quarters used 650.3, the year's 446.1 was still spread over all four): a filed quarter keeps the working capital it used and the forecast quarters share only the rest of the year's. A year with none filed takes the name's seasonal pattern (quarters.nwc_season: each quarter's use beyond its revenue share, as a share of the year's revenue; it sums to 0), so what the last quarter releases is built up again in the next year
        z = Q.get('nwc_season')
        if z and not any(x['actual'] for x in qs): return [tot * v + s_ * rev for v, s_ in zip(w, z)]
        return payouts(qs, 'nwc_change', tot, w)
    _nl = any(k_ in x for x in Q['rows'] for k_ in ('interest', 'other_income', 'preferred'))  # set carries its own non-operating lines
    _ct = any('cash_tax' in x or 'cash_tax_share' in x for x in Q['rows'])  # 2026-11-30: set carries cash_tax lines (levered FCF on cash taxes; 0 deferral where a quarter has none)
    _fo = any('fcf_other' in x for x in Q['rows'])  # 2026-11-30 (T, Kilian "yes": FCF ties to filed FCF): other cash items of the company's FCF
    def _ctx(x, bt):  # book tax bt -> cash_tax and tax_deferral (book less cash); cash_tax_share (NVDA 2026-11-30): cash = share x book tax
        if 'cash_tax_share' in x: c_ = x['cash_tax_share'] * bt
        elif 'cash_tax' in x: c_ = x['cash_tax']
        else: return dict(tax_deferral=0.0)
        return dict(cash_tax=c_, tax_deferral=bt - c_)
    for i, r in enumerate(rows):
        qs = Q['rows'][4 * i:4 * i + 4]
        if len(qs) < 4: break
        rv = fit(qs, 'revenue', r['revenue']); eb = fit(qs, 'ebit', r['ebit']); sh_ = [v / r['revenue'] if r['revenue'] else 0.25 for v in rv]
        part = {k: (fit(qs, k, r[k]) if all(k in x for x in qs) else [r[k] * w for w in sh_]) for k in ('da', 'capex', 'sbc') + (('gross_profit',) if 'gross_profit' in r else ())}
        nw = nwc(qs, r['dnwc'], sh_, r['revenue'])
        rt = [a_ + o_ for a_, o_ in zip(payouts(qs, 'shareholder_returns', r['returns'] - r['other_uses'], sh_), payouts(qs, 'other_uses', r['other_uses'], sh_))]
        for j, x in enumerate(qs):
            t = x.get('tax_rate', r['tax']); da, capex, sbc = part['da'][j], part['capex'][j], part['sbc'][j]; dnwc = nw[j]
            fc = eb[j] * (1 - t) + da - capex - dnwc - (sbc * (1 - t) if cost_sbc else 0)
            out.append(dict(label=x['label'], start=start, end=x['end'], actual=x['actual'], fy=r['label'], revenue=rv[j], ebit=eb[j],
                            ebitda=eb[j] + da, nopat=eb[j] * (1 - t), da=da, capex=capex, dnwc=dnwc, sbc=sbc, fcff=fc, tax=t,
                            **({'eps_reported': x['eps']} if 'eps' in x else {}), **{k: x[k] for k in ('interest', 'preferred', 'other_income') if k in x}, **(_ctx(x, t * (eb[j] - (sbc if cost_sbc else 0.0) - (x.get('interest') or 0.0) + (x.get('other_income') or 0.0))) if _ct else {}), **({'fcf_other': x.get('fcf_other', 0.0)} if _fo else {}), **({'nonop_after': ((x.get('other_income') or 0.0) - (x.get('interest') or 0.0)) * (1 - t) - (x.get('preferred') or 0.0)} if _nl else {}), **({'gross_profit': part['gross_profit'][j]} if 'gross_profit' in part else {}), returns=rt[j], adj_ebitda=eb[j] + da + (r['adj_ebitda'] - r['ebitda']) * sh_[j],
                            segments={k: dict(revenue=v['revenue'], ebit=v['ebit']) for k, v in (x.get('segments') or {}).items()}))  # 2026-12-16 unrounded: a P/E ex_segments leg subtracts these, and the Sheet's live cells carry full floats (was round(v, 2): META Sheet vs engine 9e-10)
            # shares.stock_pay_in_count (2026-12-29): true where the share count already carries the shares given to staff (buybacks net of stock pay, or
            # grants counted). No cash leaves for them, so every roll of the set's cash adds kept_pay back; charging both took it twice (NVDA, AVGO, APP, DY).
            if (mi.get('shares') or {}).get('stock_pay_in_count'): out[-1]['kept_pay'] = sbc * (stock_pay_charged(mi, t) or 0.0)
            if Q.get('nwc_season') and not x['actual']: out[-1]['season'] = Q['nwc_season'][j] * r['revenue']  # the seasonal part of dnwc: cash that leaves and returns within the year, so it repays no term debt (DY nonop_1123)
            start = x['end']
    return out

def cal_gap(d, fy_days):
    """The calendar difference at date d between a calendar year (365 or 366 days, ending on d) and a fiscal year of fy_days
    (52/53 weeks): how far a 365-day window can run past the set's own fiscal periods with no period missing. None or a fiscal
    year at least a calendar year long: 0 days."""
    if not fy_days: return dt.timedelta(0)
    try: y0 = d.replace(year=d.year - 1)
    except ValueError: y0 = d.replace(year=d.year - 1, day=28)  # 29 February
    return dt.timedelta(days=max(0, (d - y0).days - fy_days))


def qsum(qrows, a, b, key):
    """Sum of `key` over [a, b] (dates) from quarter rows, pro rata by days within a quarter. 2026-11-02 (Kilian card 'Roll forward
    to FY27-FY29'): days outside the quarters never count as zero. A gap of up to 3 days at either end (fiscal calendars vs 365-day
    windows) is pro-rated from the covered days; a longer gap raises (roll the set forward). The gap allowed is the calendar
    difference alone: a calendar year's days minus the set's own fiscal year's days at that end (cal_gap; was a picked 3 days,
    Kilian 2026-12-21 "GET RID OF THEM")."""
    if not qrows: return None
    D = dt.date.fromisoformat; a, b = D(a) if isinstance(a, str) else a, D(b) if isinstance(b, str) else b
    q0, q1 = D(qrows[0]['start']), D(qrows[-1]['end'])
    fy = lambda rs: (D(rs[-1]['end']) - D(rs[0]['start'])).days if len(rs) == 4 else None  # source: standard (a fiscal year is four quarters)
    if a < q0 - cal_gap(a, fy(qrows[:4])) or b > q1 + cal_gap(b, fy(qrows[-4:])):  # source: standard (the first and last four quarters span a fiscal year each)
        raise ModelError(f'quarters cover {q0}..{q1} but {key} is wanted over {a}..{b}: roll the set forward (3 projected years after the current fiscal year)')
    tot = 0.0
    for q in qrows:
        s, e = D(q['start']), D(q['end']); ov = (min(e, b) - max(s, a)).days
        if ov > 0: tot += q[key] * ov / (e - s).days
    cov = (min(b, q1) - max(a, q0)).days
    return tot * (b - a).days / cov if 0 < cov < (b - a).days else tot

def ntm_q(qrows, at, key):
    a = dt.date.fromisoformat(at); return qsum(qrows, a, a + dt.timedelta(days=365), key)

def ltm_q(qrows, at, key):
    b = dt.date.fromisoformat(at); return qsum(qrows, b - dt.timedelta(days=365), b, key)

def ltm(rows, base_end, at, key, base_val=None):
    """Trailing-twelve-months value of `key` ending at `at` (the base year counts as year 0)."""
    t1 = yfrac(base_end, at); tot = 0.0
    for r in [dict(i=0, **{key: base_val})] + rows if base_val is not None else rows:
        a, b = r['i'] - 1, r['i']; ov = max(0.0, min(b, t1) - max(a, t1 - 1))
        tot += ov * r[key]
    return tot

def _foot_known(bs, br):
    """True for a forecaster set filed before the exact footing rule (data/segment_foot_known.json, a closed list)."""
    try: K = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'segment_foot_known.json')))['sets']
    except (OSError, ValueError, KeyError): return False
    return any(k['segments'] == list(bs) and k['base_revenue'] == br for k in K)


def seg_build(mi, n):
    """Segment driver build (2026-10-19): each segment carries base_revenue and per-year revenue_growth / ebit_margin (a year
    inherits what it leaves out); returns per-year totals and the per-segment detail, or None without a segment_build."""
    sbs = mi.get('segment_build')
    if not sbs: return None
    _fz('its model engine', mi=mi)
    segs = sbs['segments'] if isinstance(sbs, dict) else sbs
    tot_r, tot_e, by = [0.0] * n, [0.0] * n, {}
    for s in segs:
        nm = need(s, 'name', 'segment_build'); rv = need(s, 'base_revenue', f'segment_build[{nm}]'); last = {}
        ys = s.get('years') or []
        if len(ys) < n and not ys: raise ModelError(f'segment_build[{nm}] has no years')
        R, E = [], []
        for i in range(n):
            y = {**last, **(ys[i] if i < len(ys) else {})}; last = y
            rv = rv * (1 + need(y, 'revenue_growth', f'segment_build[{nm}].years[{i+1}]'))
            R.append(rv); E.append(rv * need(y, 'ebit_margin', f'segment_build[{nm}].years[{i+1}]'))
        by[nm] = dict(revenue=R, ebit=E)
        tot_r = [a + b for a, b in zip(tot_r, R)]; tot_e = [a + b for a, b in zip(tot_e, E)]
    base_sum = sum(s['base_revenue'] for s in segs); br = mi['base']['revenue']
    if br and same.exact_sum([s['base_revenue'] for s in segs]) != same.exact(br) and not _foot_known([s['base_revenue'] for s in segs], br):
        # segments foot to the total exactly (RULES 54, 19); only the forecaster sets filed before 2026-12-14 are valued as filed
        raise ModelError(f'segment_build base revenues sum to {base_sum:,.1f}, not base.revenue {br:,.1f} (add an "other" segment)')
    return dict(revenue=tot_r, ebit=tot_e, by=by)

def apply_seg_deltas(mi, d):
    """Scenario growth / margin deltas reach every segment-year of a segment build."""
    sbs = mi.get('segment_build')
    if not sbs or not (d.get('revenue_growth') or d.get('ebit_margin')): return
    for s in (sbs['segments'] if isinstance(sbs, dict) else sbs):
        ys = s.get('years') or []
        for y in ys:
            if 'revenue_growth' in y: y['revenue_growth'] += d.get('revenue_growth', 0)
            if 'ebit_margin' in y: y['ebit_margin'] += d.get('ebit_margin', 0)

def forecast_share(mi):
    """Per fiscal year of a quarterly set: the share of the year's revenue in its forecast quarters (1 for a fully forecast
    year, 0 for a fully reported one), on the case's own year revenue; None without quarter rows."""
    Q = mi.get('_quarters')
    if not Q: return None
    out = []
    for i, r in enumerate(project(mi)):
        qs = Q['rows'][4 * i:4 * i + 4]; a = sum(x['revenue'] for x in qs if x['actual'])
        out.append(1.0 - a / r['revenue'] if len(qs) == 4 and r['revenue'] else 1.0)
    return out

def margin_delta_share(mi, d):
    """A case's annual EBIT / gross margin delta moves the forecast quarters' margin by the delta, not the year's: on a partly
    reported year the year takes delta x its forecast-quarter revenue share (2026-12-01, ABT: a -1.2pt FY26 delta with three
    quarters reported put the whole year's EBIT change in Q4, -4.6pt there). quarter_rows fits the year to the forecast
    quarters, so the forecast quarters then move by the delta. Gross margin only where the quarters build gross profit
    (otherwise every quarter takes the year's gross profit by revenue share). Fully forecast years are unchanged."""
    dm, dg = d.get('ebit_margin', 0) or 0, d.get('gross_margin', 0) or 0
    Q = mi.get('_quarters')
    if not Q or not (dm or dg): return
    dg = dg if all('gross_profit' in x for x in Q['rows']) else 0
    fs = forecast_share(mi)
    for i, y in enumerate(mi['years'][:len(fs)]):
        if 'ebit_margin' in y: y['ebit_margin'] += dm * (fs[i] - 1)
        if 'gross_margin' in y: y['gross_margin'] += dg * (fs[i] - 1)
    sbs = mi.get('segment_build')
    for s in ((sbs['segments'] if isinstance(sbs, dict) else sbs) or []) if dm else []:
        for i, y in enumerate((s.get('years') or [])[:len(fs)]):
            if 'ebit_margin' in y: y['ebit_margin'] += dm * (fs[i] - 1)

def rnpv_value(cfg, H, wacc_default, d):
    """Risk-adjusted NPV at the horizon H of a list of programmes (2026-10-19). Per programme: sales ramp linearly from
    launch to peak_sales over ramp_years, hold to loe, then fall by loe_erosion in the first year and tail_decline a year
    after; cash flow = sales x share x margin x (1 - tax); x probability of success (p_success, or the product of
    phases[].p); minus development costs x the probability they are spent; discounted mid-year at the programme's rate."""
    progs = need(cfg, 'programs', 'rnpv'); out = {}; tot = 0.0
    for p in progs:
        nm = need(p, 'name', 'rnpv.programs'); r = p.get('discount_rate', cfg.get('discount_rate', wacc_default))
        if r is None: raise ModelError(f'rnpv[{nm}] needs a discount_rate (no DCF WACC to fall back on since 2026-10-21)')
        r += d.get('wacc', 0)
        pos = p.get('p_success')
        if pos is None: pos = math.prod(ph['p'] for ph in need(p, 'phases', f'rnpv[{nm}]'))
        pos = min(1.0, pos * (1 + d.get('pos_pct', 0)))
        peak = need(p, 'peak_sales', f'rnpv[{nm}]') * (1 + d.get('peak_sales_pct', 0))
        t_l = yfrac(H, need(p, 'launch', f'rnpv[{nm}]')); ramp = max(p.get('ramp_years', 5), 0.25)
        t_loe = yfrac(H, p['loe']) if p.get('loe') else t_l + p.get('life_years', 15)
        ero = p.get('loe_erosion', 0.8); tail = p.get('tail_decline', 0.3)
        m = need(p, 'margin', f'rnpv[{nm}]'); tax = p.get('tax_rate', cfg.get('tax_rate', 0.18)); share = p.get('share', 1.0)
        pv_cf = 0.0; horizon_years = int(p.get('max_years', cfg.get('max_years', 30)))
        for k in range(horizon_years):
            t = k + 0.5
            if t < t_l: s = 0.0
            elif t < t_loe: s = peak * min(1.0, (t - t_l) / ramp)
            else: s = peak * min(1.0, (t_loe - t_l) / ramp) * (1 - ero) * (1 - tail) ** (t - t_loe)
            pv_cf += s * share * m * (1 - tax) / (1 + r) ** t
        pv_cost = sum(c['amount'] * c.get('probability', 1.0) / (1 + r) ** max(yfrac(H, c['date']), 0) for c in p.get('dev_costs', []))
        v = pos * pv_cf - pv_cost + p.get('milestones_pv', 0)
        out[nm] = dict(rnpv=v, p_success=pos, unrisked_npv=pv_cf, pv_dev_costs=pv_cost, discount_rate=r)
        tot += v
    return tot, out

def nav_value(cfg, H, d):
    """Reserve-life NAV at the horizon (2026-10-19): per asset and year (from max(start, H)), owned share x
    (production x (price x (1 - royalty) - unit_cost) - capex) less tax on the operating margin, discounted at the real
    rate; price decks and production may be per-year lists (the last value repeats) or flat numbers."""
    r = cfg.get('discount_rate', 0.08) + d.get('wacc', 0); assets = need(cfg, 'assets', 'nav'); out = {}; tot = 0.0
    at = lambda x, k: (x[min(k, len(x) - 1)] if isinstance(x, list) else x)
    for a in assets:
        nm = need(a, 'name', 'nav.assets'); start = max(yfrac(H, a.get('start', H)), 0.0); life = need(a, 'life_years', f'nav[{nm}]')
        own = a.get('ownership', 1.0); roy = a.get('royalty_pct', 0.0); tax = a.get('tax_rate', cfg.get('tax_rate', 0.25))
        prod = need(a, 'production', f'nav[{nm}]'); price = need(a, 'price', f'nav[{nm}]'); cost = need(a, 'unit_cost', f'nav[{nm}]')
        capex = a.get('capex', 0.0); pv = 0.0
        for k in range(int(math.ceil(life))):
            frac = min(1.0, life - k); t = start + k + 0.5 * frac
            pr = at(price, k) * (1 + d.get('price_pct', 0)); q = at(prod, k) * frac
            op = q * (pr * (1 - roy) - at(cost, k)); cx = at(capex, k) * frac
            cf = own * (op - max(op, 0) * tax - cx)
            pv += cf / (1 + r) ** t
        pv -= own * sum(c['amount'] / (1 + r) ** max(yfrac(H, c['date']), 0) for c in a.get('initial_capex', []))
        pv += own * a.get('closure_cost_pv', 0)  # negative number: reclamation
        out[nm] = dict(npv=pv, ownership=own); tot += pv
    ga = cfg.get('corporate_ga', 0.0)
    if ga:
        yrs_ga = cfg.get('corporate_years', 10)
        tot -= sum(ga / (1 + r) ** (k + 0.5) for k in range(int(yrs_ga)))
    return tot, out

def stakes_value(stakes, d):
    """Probability-weighted equity stakes (2026-10-19), equity-level: ownership x sum(prob x equity value) [or value],
    less tax on the gain over cost_basis, x (1 - liquidity_discount), x probability the stake is realised at all."""
    tot = 0.0; out = {}
    for s in stakes or []:
        nm = need(s, 'name', 'stakes')
        if s.get('scenarios'):
            ps = sum(x['prob'] for x in s['scenarios'])
            if same.exact_sum([x['prob'] for x in s['scenarios']]) != 1: raise ModelError(f'stakes[{nm}] scenario probabilities sum to {ps:.2f}, not 1')
            ev = sum(x['prob'] * x['equity_value'] for x in s['scenarios']) / ps
        else: ev = need(s, 'equity_value', f'stakes[{nm}]')
        gross = s.get('ownership', 1.0) * ev * (1 + d.get('stake_pct', 0))
        tax = s.get('tax_rate', 0.0) * max(gross - s.get('cost_basis', 0.0), 0)
        v = (gross - tax) * (1 - s.get('liquidity_discount', 0.0)) * s.get('probability', 1.0)
        out[nm] = dict(value=v, gross=gross, tax=tax); tot += v
    return tot, out

def segment_dcf_value(mi, p, as_of, H, d):
    """EV at H of a fixed_dcf SOTP part: w x fixed DCF of the segment's own rows (the neoclouds' v2 machinery: script rate,
    fade to year 10, steady-state terminal, the part's signed contracts to full term at their credit rate) + (1 - w) x the
    part's horizon-NTM EV/EBITDA multiple on the same rows. Part keys: name, base {revenue, fy_end}, years (3, the usual
    driver keys), multiple (ebitda: 'adjusted' to read adj. EBITDA), optional contracts [{name, cash_flows, credit_rate,
    source}], optional ronic."""
    ctx = mi.get('_seg_dcf'); nm = p.get('name')
    if not ctx: raise ModelError(f"sotp[{nm}] fixed_dcf needs the script rate: run through apply_dcf_policy (spot and beta)")
    sub = dict(base=need(p, 'base', f'sotp[{nm}]'), years=fastcopy.dup(need(p, 'years', f'sotp[{nm}]')),
               ebit_basis=mi.get('ebit_basis'), sbc_treatment=mi.get('sbc_treatment'), contracts=p.get('contracts') or [], dcf_weight=0.0)
    for y in sub['years']:
        if 'revenue_growth' in y: y['revenue_growth'] += d.get('revenue_growth', 0)
        if 'ebit_margin' in y: y['ebit_margin'] += d.get('ebit_margin', 0)
    rows = project(sub); b = sub['base']; tH = yfrac(b['fy_end'], H)
    if tH >= rows[-1]['i'] - 1: raise ModelError(f'sotp[{nm}] fixed_dcf: the segment years must run a full year past the horizon')
    wacc = ctx['wacc'] + d.get('wacc', 0); g = ctx['g']; ron = max(p.get('ronic') or ctx['ronic_default'], wacc)
    if wacc <= g: raise ModelError(f'WACC {wacc:.3f} must exceed terminal growth {g:.3f} (Gordon: WACC - g > 0)')  # no picked margin (Kilian 2026-12-21 "GET RID OF THEM")
    drows = extend_rows(sub, rows, dict(fade_to_year=ctx['fade_to_year'], g=g, ronic=ron, wacc=wacc)); tN = drows[-1]['i']
    c_pv, c_by = contracts_value(sub, H, tH, d) if sub['contracts'] else (0.0, {})
    pv = 0.0
    for r in drows:
        a, e = r['i'] - 1, r['i']
        if e <= tH: continue
        pv += (r['fcff'] - c_by.get(r['i'], 0.0)) * (e - max(a, tH)) / (e - a) / (1 + wacc) ** (e - tH)
    L = drows[-1]; cost_sbc = sub.get('ebit_basis') == 'adjusted' and sub.get('sbc_treatment', 'cost') == 'cost'
    base_n = (L['nopat'] - (L['sbc'] * (1 - L['tax']) if cost_sbc else 0)) * (1 + g) - c_by.get(tN + 1, 0.0)
    tv = base_n * (1 - g / ron) / (wacc - g); ev_dcf = pv + tv / (1 + wacc) ** (tN - tH) + c_pv
    ebitda = ntm(rows, b['fy_end'], H, 'adj_ebitda' if p.get('ebitda') == 'adjusted' else 'ebitda'); ev_mult = need(p, 'multiple', f'sotp[{nm}]') * ebitda * (1 + d.get('multiple_pct', 0))
    w = ctx['weight'] if rows[-1]['nopat'] > 0 else 0.0  # pre-profit segment: no DCF weight, as for the neoclouds
    return w * ev_dcf + (1 - w) * ev_mult, dict(dcf_weight=w, ev_dcf=ev_dcf, ev_multiple=ev_mult, contracts_pv=c_pv, wacc=wacc, ronic=ron,
                                                tv_share=(tv / (1 + wacc) ** (tN - tH)) / ev_dcf if ev_dcf else None, ntm_ebitda=ebitda,
                                                fade_rows=[{k: round(v, 2) if isinstance(v, float) else v for k, v in r.items() if k in ('i', 'revenue', 'nopat', 'capex', 'da', 'fcff')} for r in drows if r.get('extended')])

def resolve_drivers(mi, dd=None, report=None, horizon=None):
    """Driver-led sets (Kilian 2026-10-22): 4-6 cited drivers compute the line items; see model_drivers.py. With a horizon
    (readers outside value(), e.g. model_sheet), driver_build.ntm numbers are also set over the NTM window at that horizon."""
    _fz('its model engine', mi=mi)
    import model_drivers as MD
    MD.me.ModelError = ModelError
    out = MD.resolve(mi, dd, report)
    if horizon and out.get('_ntm_set'):
        try:
            rows = project(dict(out, _allow_long=True)); ntm_set(out, rows, quarter_rows(out, rows), horizon)
        except ModelError: pass
    return out

def path_at(mi, did, t, dd=None):
    """Driver `did` read on date t (2026-11-02 horizon roll, e.g. shares.path): quarterly drivers as points at the quarter end
    (agg end) or the quarter's midpoint (agg mean), annual drivers at the fiscal year ends or mid-years; linear in between,
    with the scenario's move on the forecast values. A date outside the points by more than the calendar gap (cal_gap; quarterly sets only) raises (roll the set forward)."""
    x = next((y for y in mi.get('drivers') or [] if y.get('id') == did), None)
    if x is None: raise ModelError(f'shares.path: no driver {did!r}')
    how = x.get('agg', 'mean'); Dd = dt.date.fromisoformat; m = (dd or {}).get(did) or {}
    if how not in ('end', 'mean'): raise ModelError(f'shares.path {did}: agg {how!r}, wanted end or mean')
    mv = lambda v: v * (1 + m.get('pct', 0)) + m.get('add', 0)
    Q = mi.get('quarters')
    if x.get('quarters') and Q:
        na = int(Q.get('actual', 4)); q = [float(v) for v in x['quarters']]; q = q[:na] + [mv(v) for v in q[na:]]
        ends = [Dd(e) for e in Q['ends']]; starts = [ends[0] - dt.timedelta(days=91)] + ends[:-1]
        pts = [(e if how == 'end' else s + (e - s) / 2, v) for s, e, v in zip(starts, ends, q)]
    else:
        vals = [float(x['base'])] + [mv(float(v)) for v in x['years']]; e0 = Dd(mi['base']['fy_end'])
        pts = [(e0 + dt.timedelta(days=round(365.25 * i)) - (dt.timedelta(days=182) if how == 'mean' else dt.timedelta(0)), v) for i, v in enumerate(vals)]
    t = Dd(t) if isinstance(t, str) else t
    fyd = (ends[-1] - ends[-5]).days if x.get('quarters') and Q and len(ends) >= 5 else None  # annual points: no fiscal calendar gap; source: standard (five quarter ends bound four quarters, one fiscal year)
    if t < pts[0][0] - cal_gap(t, (ends[4] - ends[0]).days if fyd else None) or t > pts[-1][0] + cal_gap(t, fyd): raise ModelError(f'shares.path {did}: points cover {pts[0][0]}..{pts[-1][0]}, {t} wanted: roll the set forward')
    if t <= pts[0][0]: return pts[0][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if t <= b: return va + (vb - va) * (t - a).days / max((b - a).days, 1)
    return pts[-1][1]

def buyback_extra(bb, t):
    """Extra shares on date t from re-pricing the research's buybacks (shares.buyback; None/0 when no reprice is set)."""
    rp = (bb or {}).get('reprice') or {}
    if not rp.get('price'): return 0.0
    need(bb, 'ref_price', 'shares.buyback'); D = dt.date.fromisoformat
    t = D(t) if isinstance(t, str) else t; n = 0.0
    for r in need(bb, 'retired', 'shares.buyback'):
        a, b = D(r['from']), D(r['to']); k = 1 - r.get('ref_price', bb['ref_price']) / rp['price']  # a span's own research price
        n += k * r['shares'] * min(max((t - a).days / max((b - a).days, 1), 0.0), 1.0)
    return n

def apply_buyback_reprice(mi):
    """shares.buyback with a reprice and a shares.path driver: the driver's forecast values move by buyback_extra at their
    own dates (quarter end or midpoint by agg, as path_at reads them). Returns (mi, detail); mi is a copy when changed."""
    _fz('its model engine', mi=mi)
    sh = mi.get('shares') or {}; bb = sh.get('buyback')  # a dict spec; older sets may carry buyback notes as text (SNOW)
    if not isinstance(bb, dict) or not (bb.get('reprice') or {}).get('price'): return mi, None
    det = dict(ref_price=bb['ref_price'], price=bb['reprice']['price'], date=bb['reprice'].get('date'), k=1 - bb['ref_price'] / bb['reprice']['price'])
    if not sh.get('path'): det['applied_to'] = 'shares at H'; return mi, det
    mi = fastcopy.dup(mi); x = next((y for y in mi.get('drivers') or [] if y.get('id') == sh['path']), None)
    if x is None: raise ModelError(f"shares.path: no driver {sh['path']!r}")
    how = x.get('agg', 'mean'); Dd = dt.date.fromisoformat; Q = mi.get('quarters'); moved = []
    if x.get('quarters') and Q:
        na = int(Q.get('actual', 4)); ends = [Dd(e) for e in Q['ends']]; starts = [ends[0] - dt.timedelta(days=91)] + ends[:-1]
        for j in range(na, len(x['quarters'])):
            e = buyback_extra(bb, ends[j] if how == 'end' else starts[j] + (ends[j] - starts[j]) / 2)
            x['quarters'][j] = float(x['quarters'][j]) + e; moved.append(round(e, 3))
    else:
        e0 = Dd(mi['base']['fy_end']); ys = list(x['years'])
        for i in range(len(ys)):
            e = buyback_extra(bb, e0 + dt.timedelta(days=round(365.25 * (i + 1))) - (dt.timedelta(days=182) if how == 'mean' else dt.timedelta(0)))
            ys[i] = float(ys[i]) + e; moved.append(round(e, 3))
        x['years'] = ys
    det.update(applied_to=f"driver {sh['path']} forecast values", moved=moved); return mi, det

def financing_expected(evs, H):
    """Probable financing events at expected value (Kilian 2026-10-28 16:33Z "yes"): an equity raise, convertible or large
    debt deal that has not happened yet but has a cited, sizeable probability. Each event states what it does by the
    horizon if it happens (shares_added, net_debt_change, preferred_added, annual_cost after tax to common holders, e.g.
    preferred dividends or coupon above the set's interest rate); the engine adds probability x each to the bridge at H.
    Events expected after H add nothing. Returns the expected totals and the per-event detail."""
    tot = dict(shares=0.0, net_debt=0.0, preferred=0.0, annual_cost=0.0); det = []
    for e in evs or []:
        nm = need(e, 'name', 'financing_events'); p = need(e, 'probability', f'financing_events[{nm}]')
        if not 0 < p <= 1: raise ModelError(f'financing_events[{nm}] probability {p} must be in (0, 1]')
        if not (e.get('probability_basis') or '').strip(): raise ModelError(f'financing_events[{nm}] needs probability_basis (the evidence and derivation)')
        if not any(e.get(k) for k in ('shares_added', 'net_debt_change', 'preferred_added', 'annual_cost')):
            raise ModelError(f'financing_events[{nm}] states no effect (shares_added, net_debt_change, preferred_added, annual_cost)')
        live = not e.get('expected_date') or str(e['expected_date'])[:10] <= str(H)[:10]
        x = {k: (e.get(k) or 0.0) * p if live else 0.0 for k in ('shares_added', 'net_debt_change', 'preferred_added', 'annual_cost')}
        tot['shares'] += x['shares_added']; tot['net_debt'] += x['net_debt_change']
        tot['preferred'] += x['preferred_added']; tot['annual_cost'] += x['annual_cost']
        det.append(dict(name=nm, kind=e.get('kind', ''), probability=p, by_horizon=live, **{'expected_' + k: v for k, v in x.items()}))
    return tot, det

def ntm_set(mi, rows, qrows, H):
    """driver_build.ntm (2026-11-02; model_drivers.py): numbers read over the NTM window at the horizon, [H, H + 365 days],
    the window ntm_q / ntm read. Each model year i has a term EXPR_i; PATH = sum of w_i x EXPR_i. weight 'time': w_i = the
    share of the window's days in fiscal year i (fiscal years from the quarter ends, else base fy_end + i years as in project());
    weight KEY (quarterly sets): w_i = the share of fiscal year i's KEY (quarter rows, pro rata by days within a quarter) inside
    the window. As qsum: a gap up to the calendar gap (cal_gap) past the last fiscal year is pro-rated, a longer one raises (roll the set forward);
    a year with weight and no term raises. Returns {PATH: {value, weight, weights by fiscal year}}."""
    S = mi.get('_ntm_set')
    if not S: return None
    import model_drivers as MD
    MD.me.ModelError = ModelError
    D = dt.date.fromisoformat; a = D(H); b = a + dt.timedelta(days=365); spans = []
    if qrows:
        for r in rows:
            qs = [q for q in qrows if q['fy'] == r['label']]
            if qs: spans.append((r['label'], D(qs[0]['start']), D(qs[-1]['end']), qs, r['i'] - 1))
    else:
        e0 = D(mi['base']['fy_end'])
        for r in rows: spans.append((r['label'], e0 + dt.timedelta(days=round(365.25 * (r['i'] - 1))), D(r['end']), None, r['i'] - 1))
    if b > spans[-1][2] + cal_gap(b, (spans[-1][2] - spans[-1][1]).days if qrows else None) or a < spans[0][1] - cal_gap(a, (spans[0][2] - spans[0][1]).days if qrows else None):
        raise ModelError(f'driver_build.ntm: model years cover {spans[0][1]}..{spans[-1][2]} but the NTM window at the horizon is {a}..{b}: roll the set forward (3 projected years after the current fiscal year)')
    cov = (min(b, spans[-1][2]) - max(a, spans[0][1])).days; scale = 365 / cov if 0 < cov < 365 else 1.0
    ov = lambda s, e: max(0, (min(e, b) - max(s, a)).days)
    out = {}
    for p, sp in S.items():
        key = sp['weight']; W = {}
        for lab, s, e, qs, _ in spans:
            if key == 'point': W[lab] = 1.0 if s < a <= e else 0.0  # 2026-11-02: the fiscal year that holds H (e.g. a run-rate DPS at H)
            elif key == 'time' or not qs: W[lab] = ov(s, e) / 365 * scale
            else:
                tot = sum(q[key] for q in qs)
                if abs(tot) < 1e-12: raise ModelError(f'driver_build.ntm {p}: weight {key} sums to zero in {lab}')
                W[lab] = sum(q[key] * ov(D(q['start']), D(q['end'])) / (D(q['end']) - D(q['start'])).days for q in qs) / tot * scale
        v = 0.0
        for lab, *_, i in spans:
            x = sp['vals'][i] if i < len(sp['vals']) else None
            if W[lab] <= 1e-6: continue
            if x is None: raise ModelError(f'driver_build.ntm {p}: {lab} has weight {W[lab]:.4f} in the NTM window {a}..{b} but no term: add the year (roll the set forward)')
            v += W[lab] * x
        MD._path_set(mi, p, v); out[p] = dict(value=v, weight=key, weights={k: round(w, 4) for k, w in W.items() if w > 1e-6})
    return out

def value(mi, as_of, horizon=None, deltas=None):
    _fz('its model engine', mi=mi)
    import linked_inputs; linked_inputs.at_engine(mi)  # a thread's own script that values a changed set first sees the inputs tied to the change; prints only
    d = dict(deltas or {}); dd_ = d.pop('drivers', None); mi, bb_det = apply_buyback_reprice(apply_stock_price(mi)); mi = resolve_drivers(mi, dd_); mi = fastcopy.dup(mi)
    for y in mi['years']:
        if 'revenue_growth' in y: y['revenue_growth'] += d.get('revenue_growth', 0)
        if 'ebit_margin' in y: y['ebit_margin'] += d.get('ebit_margin', 0)
        if 'gross_margin' in y: y['gross_margin'] += d.get('gross_margin', 0)  # 2026-11-16: own delta; EBIT margin deltas leave it
    apply_seg_deltas(mi, d)
    margin_delta_share(mi, d)
    tm = mi.get('terminal', {}); w_dcf = mi.get('dcf_weight', 0.0) or 0.0  # default 0 since Kilian 2026-10-21 (was 0.5)
    ctx = mi.get('_dcf')
    # 2026-11-30 (no silent defaults, Kilian 'fix 5-8'): under the v2 policy a DCF leg exists only through apply_dcf_policy (ctx);
    # a set valued without it (pre-print log, eps_path, sens.py, consensus_gap) used to value the agents' old dcf_weight with a
    # silent 2% terminal growth, a leg production never had (GOOGL, AMZN 0.15). It now gets no DCF leg, as production.
    if w_dcf > 0 and not ctx and dcf_policy().get('mode') == 'v2': w_dcf = 0.0
    if w_dcf > 0 and ctx:  # fixed DCF (v2): the script's rate
        wacc = ctx['wacc'] + d.get('wacc', 0)
    elif w_dcf > 0:
        dr = need(mi, 'discount_rate', 'model_inputs'); wacc = need(dr, 'wacc', 'discount_rate') + d.get('wacc', 0)
    else:  # no DCF leg: a discount rate is only needed by rNPV / NAV / cash-flow parts that state their own
        wacc = (mi.get('discount_rate') or {}).get('wacc'); wacc = None if wacc is None else wacc + d.get('wacc', 0)
    rows = project(mi); b = mi['base']; H = horizon or (dt.date.fromisoformat(as_of) + dt.timedelta(days=365)).isoformat()
    qrows = quarter_rows(mi, rows)  # quarterly sets (2026-10-29): NTM / LTM at H and the cash roll read the quarters
    ntm_det = ntm_set(mi, rows, qrows, H)  # driver_build.ntm numbers (e.g. P/E eps) over the same NTM window at H
    tH = yfrac(b['fy_end'], H); tN = rows[-1]['i']
    if tH >= tN - 1: raise ModelError('projection must run at least one full year past the horizon')
    # DCF at H (only when the DCF leg has weight); v2 discounts the extended rows (to year 10) less signed contracts
    pv = 0.0; drows = rows; c_pv, c_by = 0.0, {}
    if w_dcf > 0 and ctx:
        drows = extend_rows(mi, rows, dict(ctx, wacc=wacc)); tN = drows[-1]['i']
        if mi.get('contracts'): c_pv, c_by = contracts_value(mi, H, tH, d)
    for r in (drows if w_dcf > 0 else []):
        a, e = r['i'] - 1, r['i']
        if e <= tH: continue
        share = (e - max(a, tH)) / (e - a)
        pv += (r['fcff'] - c_by.get(r['i'], 0.0)) * share / (1 + wacc) ** (e - tH)
    g = ctx['g'] if (w_dcf > 0 and ctx) else (need(tm, 'growth', 'terminal (DCF weighted; no 2% default since 2026-11-30)') if w_dcf > 0 else None)
    if w_dcf <= 0: tv = ev_dcf = None
    elif ctx:  # steady state: TV = NOPAT_{T+1} x (1 - g / RONIC) / (WACC - g), RONIC argued (default 15%), never below the WACC
        if wacc <= g: raise ModelError(f'WACC {wacc:.3f} must exceed terminal growth {g:.3f} (Gordon: WACC - g > 0)')  # no picked margin (Kilian 2026-12-21 "GET RID OF THEM")
        ron = max(ctx['ronic'], wacc); L = drows[-1]
        cost_sbc = mi.get('ebit_basis') == 'adjusted' and mi.get('sbc_treatment', 'cost') == 'cost'
        base_n = (L['nopat'] - (L['sbc'] * (1 - L['tax']) if cost_sbc else 0)) * (1 + g) - c_by.get(tN + 1, 0.0)
        tv = base_n * (1 - g / ron) / (wacc - g)
    elif tm.get('method', 'gordon') == 'exit_multiple':
        tv = need(tm, 'exit_ev_ebitda', 'terminal') * rows[-1]['ebitda']
    else:
        if wacc <= g: raise ModelError(f'WACC {wacc:.3f} must exceed terminal growth {g:.3f} (Gordon: WACC - g > 0)')  # no picked margin (Kilian 2026-12-21 "GET RID OF THEM")
        tv = rows[-1]['fcff'] * (1 + g) / (wacc - g)
    if w_dcf > 0: ev_dcf = pv + tv / (1 + wacc) ** (tN - tH) + c_pv
    # bridge to equity at H
    bal = need(mi, 'balance', 'model_inputs'); sh = need(mi, 'shares', 'model_inputs')
    bal_date = bal.get('as_of', as_of); tb = yfrac(b['fy_end'], bal_date)
    net_debt_now = need(bal, 'net_debt', 'balance')
    # 2026-12-29: a set with its own interest / other income lines rolls on them, after tax, plus the book tax its cash_tax lines say is
    # not paid in cash and its other cash items (fcf_other). The roll used to ignore all three: net cash earned nothing and tax was paid at the
    # book rate, while EPS and the cash flow leg read the lines. balance.net_debt_holds_interest: true where the set's net_debt already carries them to the horizon.
    own_lines = bool(qrows) and all('nonop_after' in q for q in qrows) and not bal.get('net_debt_holds_interest')
    if own_lines:
        for q in qrows: q['roll_cash'] = ((q.get('other_income') or 0.0) - (q.get('interest') or 0.0)) * (1 - q['tax']) + q.get('tax_deferral', 0.0) + q.get('fcf_other', 0.0) + q.get('kept_pay', 0.0)
    if sh.get('stock_pay_in_count') and (not own_lines or stock_pay_charged(mi, 0.0) is None or any('fcf_other' in q for q in qrows)):  # it would do nothing, add cash that never left, or add stock pay back twice
        raise ModelError("shares.stock_pay_in_count: needs quarters with the set's own interest and other income lines, a cash flow after stock comp, and no fcf_other (which holds stock comp itself)")
    def nd_path(t):  # net debt on date t: the balance plus the model's own cash roll (FCFF earned, returns paid, net interest)
        tt = yfrac(b['fy_end'], t); earned = 0.0; paid = 0.0
        qe = qsum(qrows, bal_date, t, 'fcff') if qrows and bal_date < t else None
        if qe is not None: earned, paid = qe, qsum(qrows, bal_date, t, 'returns')
        else:
            for r in rows:
                a, e = r['i'] - 1, r['i']; ov = max(0.0, min(e, tt) - max(a, tb))
                earned += ov * r['fcff']; paid += ov * r['returns']
        int_drag = -qsum(qrows, bal_date, t, 'roll_cash') if own_lines and qe is not None else 0.0 if own_lines else _ir(bal) * (1 - rows[0]['tax']) * max(net_debt_now, 0) * max(tt - tb, 0)
        return net_debt_now - earned + int_drag + paid
    nd_H = nd_path(H); bridge = {}
    if bal.get('net_debt_horizon') is not None:
        # 2026-11-02 (horizon roll): a researched net debt is a point value for its own date; it rolls to H on the cash path
        H0 = bal.get('net_debt_horizon_date')
        if H0: rl = nd_path(H) - nd_path(H0); nd_H = bal['net_debt_horizon'] + rl; bridge['net_debt'] = dict(stated=bal['net_debt_horizon'], stated_date=H0, roll=rl, at_H=nd_H)
        else: nd_H = bal['net_debt_horizon']; bridge['net_debt'] = dict(stated=nd_H, stated_date=None, roll=0.0, at_H=nd_H, flag='no net_debt_horizon_date: held at the stated value on every date')
        # 2026-11-04 (Kilian: "the next two quarters should literally matter the most for valuation"): a stated net debt was
        # built on some earnings path (a company guide, consensus or the set's own drivers at the time) between the balance date
        # and its own date. balance.net_debt_horizon_link terms move it with OUR model over that span: net debt +=
        # conversion x (basis - model), model = the rows' KEY (ebit, ebitda, adj_ebitda, da, capex, fcff ...) summed over
        # [from, to] (quarter rows pro rata by days, else years pro rata). conversion: 1 - tax for earnings, -1 for capex.
        lk = 0.0; lk_det = []
        for L in bal.get('net_debt_horizon_link') or []:
            a_, b2 = L.get('from', bal_date), L.get('to', H0)
            if not b2: raise ModelError('balance.net_debt_horizon_link needs net_debt_horizon_date or its own "to" date')
            if qrows: mv = qsum(qrows, a_, b2, L['key'])
            else:
                ta, tb2 = yfrac(b['fy_end'], a_), yfrac(b['fy_end'], b2)
                mv = sum(max(0.0, min(r['i'], tb2) - max(r['i'] - 1, ta)) * r[L['key']] for r in rows)
            c_ = L.get('conversion', 1 - rows[0]['tax']); x_ = c_ * (L['basis'] - mv); lk += x_
            lk_det.append(dict(key=L['key'], span=f'{a_}..{b2}', basis=L['basis'], model=round(mv, 1), conversion=c_, effect=round(x_, 1)))
        if lk_det:
            nd_H += lk; bridge['net_debt'].update(link=lk, link_terms=lk_det, at_H=nd_H)
            bridge['net_debt']['roll'] = bridge['net_debt'].get('roll', 0.0) + lk  # model_sheet adds the roll (incl. the link) as a constant
    adj = sum(x.get('value', 0) * x.get('probability', 1) for x in mi.get('adjustments', []))
    st_tot, st_detail = stakes_value(mi.get('stakes'), d) if mi.get('stakes') else (0.0, None)
    adj += st_tot  # 2026-10-19: probability-weighted equity stakes, equity-level like adjustments
    minor = bal.get('minorities', 0) + bal.get('preferred', 0)  # 2026-10-14: optional preferred stock claim (default 0), deducted like minorities on the EV legs
    ts = yfrac(b['fy_end'], sh.get('as_of', bal_date))
    def sh_path(t):  # the share path: a shares driver on date t (shares.path), else shares now x (1 + annual_change) ^ years
        if sh.get('path'): return path_at(mi, sh['path'], t, dd_)
        return need(sh, 'diluted_now', 'shares') * (1 + need(sh, 'annual_change', 'shares (no shares.path; no flat-share default since 2026-11-30)')) ** max(yfrac(b['fy_end'], t) - ts, 0)
    sh_H = sh_path(H) if not sh.get('horizon') else None  # a stated count without a date never needs the path (old sets)
    if sh.get('horizon'):
        H0 = sh.get('horizon_date')
        if H0: f_ = sh_path(H) / sh_path(H0); sh_H = sh['horizon'] * f_; bridge['shares'] = dict(stated=sh['horizon'], stated_date=H0, ratio=f_, at_H=sh_H, path=sh.get('path') or 'annual_change')
        else: sh_H = sh['horizon']; bridge['shares'] = dict(stated=sh_H, stated_date=None, ratio=1.0, at_H=sh_H, flag='no shares.horizon_date: held at the stated value on every date')
    elif sh.get('path'): bridge['shares'] = dict(path=sh['path'], at_H=sh_H)
    fin, fin_det = financing_expected(mi.get('financing_events'), H)  # 2026-10-29: probable financing at expected value
    sh_pre = sh_H; sh_H += fin['shares']; nd_H += fin['net_debt']; minor += fin['preferred']
    if bb_det and not sh.get('path'):  # 2026-11-05: re-priced buybacks on a set without a shares driver: after sh_pre, so a stated EPS is diluted too
        bb_det['extra_at_H'] = buyback_extra(sh['buyback'], H); sh_H += bb_det['extra_at_H']
    fin_eps = _ir(bal) * (1 - rows[0]['tax']) * fin['net_debt'] + fin['annual_cost']  # earnings cost of the expected events
    per = lambda ev: (ev - nd_H - minor + adj) / sh_H
    if qrows:  # ONE EPS (Kilian 2026-11-30: "there frankly should not even be two versions"): the model quarter EPS is the only EPS;
        # the P/E leg reads its next-12-month sum (below), and the tie-out, pre-print log, scoring and Sheet read the same quarters.
        # Shares: the target's share path (shares.path driver, else diluted_now x (1 + annual_change) ^ years) at the quarter's mid-point; a
        # stated horizon count phases in linearly from shares.as_of to its date (then holds the ratio), so the quarters reach the
        # count the target divides by. Was diluted_now x (1 + annual_change) ^ years in every set, and the P/E leg divided NTM
        # earnings by the point count at H, a second EPS (BKNG 12.35 vs its quarter EPS 12.99).
        k_sh, s0_sh, h0_sh = 1.0, sh.get('as_of', bal_date), None
        if sh.get('horizon'): h0_sh = sh.get('horizon_date') or H; k_sh = sh['horizon'] / sh_path(h0_sh)
        def sh_q(t):
            if h0_sh is None: return sh_path(t)
            span = yfrac(s0_sh, h0_sh); ph = 1.0 if span <= 0 else min(1.0, max(0.0, yfrac(s0_sh, t) / span))
            return sh_path(t) * (1 + (k_sh - 1) * ph)
        for q in qrows:  # model quarter EPS on the set's ebit_basis: (EBIT - interest on net debt, net cash earning it) x (1 - tax) / shares; other income and
            # claims are left out unless the set carries the lines (the pre-print log adds them from the filings); actual quarters show reported EPS when given
            qs_, qe_ = dt.date.fromisoformat(q['start']), dt.date.fromisoformat(q['end']); mid_ = (qs_ + (qe_ - qs_) / 2).isoformat()
            shq = q['shares'] = sh_q(mid_)  # the quarter's average count: its mid-point on the path
            # 2026-11-20 (VST): a quarter with its own interest / preferred lines (driver_build.quarters.interest / .preferred) uses them;
            # a set without lines: the rate on the net debt rolled to the quarter's mid-point on the model's cash path (nd_path), so cash
            # earned before the target date still earns interest in the EPS the P/E leg reads (2026-11-30; was net debt now in every quarter)
            nq = ((q['ebit'] - q.get('interest', 0.0) + q.get('other_income', 0.0)) * (1 - q['tax']) - q.get('preferred', 0.0)) / shq if ('interest' in q or 'other_income' in q) \
                else ((q['ebit'] - _ir(bal) * nd_path(mid_) / 4) * (1 - q['tax'])) / shq
            q['eps'] = q['eps_reported'] if q['actual'] and 'eps_reported' in q else nq
    legs = {}
    # 2026-12-03 (AMZN gate): a case's deltas.eps_pct moves every EPS a leg values (P/E on a stated EPS, on the model quarter EPS or
    # on NOPAT less interest; a stated FCF / AFFO per share). The quarter-EPS P/E leg used to drop it, so the AMZN downside/upside
    # re-mark riding in eps_pct never reached the case value. A set whose eps_pct no leg reads is refused below.
    eps_f = 1 + d.get('eps_pct', 0); eps_read = False
    if w_dcf > 0:
        legs['dcf'] = dict(value=per(ev_dcf), weight=w_dcf, ev=ev_dcf, tv_share=(tv / (1 + wacc) ** (tN - tH)) / ev_dcf)
        if ctx: legs['dcf'].update(v2=True, contracts_pv=c_pv, years_discounted=tN, terminal_growth=g, ronic=max(ctx['ronic'], wacc),
                                   fade_rows=[{k: round(v, 4) if isinstance(v, float) else v for k, v in r.items() if k in ('i', 'revenue', 'growth', 'ebit', 'nopat', 'capex', 'da', 'fcff')} for r in drows if r.get('extended')])
    hms = mi.get('horizon_multiples') or ([mi['horizon_multiple']] if mi.get('horizon_multiple') else [])
    nonop_lines = bool(qrows) and all('nonop_after' in q for q in qrows)  # 2026-11-23: set carries its own non-operating lines
    for j, hm in enumerate(hms):
        k = hm['metric']; m = hm['value'] + (d.get('multiple', 0) if k not in ('FCF yield', 'EV/FCF') else 0) * (1 if k != 'EV/sales' else 0.1)
        if k == 'FCF yield': m = hm['value'] * (1 - d.get('multiple_pct', 0))
        if k == 'EV/FCF': m = hm['value'] * (1 + d.get('multiple_pct', 0))  # a case moves the cash flow legs by a percent; `multiple` is in P/E turns
        basis = hm.get('basis', 'ntm')
        def M(key, bv=None, basis=basis):
            qv = (ntm_q if basis == 'ntm' else ltm_q)(qrows, H, key) if qrows else None
            if qv is not None: return qv
            return ntm(rows, b['fy_end'], H, key) if basis == 'ntm' else ltm(rows, b['fy_end'], H, key, bv)
        # quarterly sets (2026-10-29): net cash earns the same rate, so EPS keeps its interest income (consensus EPS carries it)
        interest = _ir(bal) * (1 - rows[0]['tax']) * (nd_H if qrows else max(nd_H, 0)) + fin['annual_cost']
        if nonop_lines:  # 2026-11-23: the set's own non-operating lines (driver_build.quarters.interest / .other_income / .preferred), NTM after tax,
            # replace rate x net debt; the expected financing's net-debt change still costs the rate (Kilian: APP/BKNG other income missed)
            interest = -M('nonop_after', basis='ntm') + _ir(bal) * (1 - rows[0]['tax']) * fin['net_debt'] + fin['annual_cost']
        if k == 'EV/EBITDA': v = per(m * M('adj_ebitda' if hm.get('ebitda') == 'adjusted' else 'ebitda'))
        elif k == 'EV/sales': v = per(m * M('revenue', b['revenue']))
        elif k == 'EV/gross profit':  # Kilian card 2026-11-16 'B': loss-makers and near-zero earners (METHOD.md 'Peer comparables')
            if not all('gross_profit' in r_ for r_ in rows) or (qrows and not all('gross_profit' in q_ for q_ in qrows)):
                raise ModelError('EV/gross profit needs years[].gross_margin (or driver_build gross_profit) in every projected year')
            v = per(m * M('gross_profit'))
        elif k == 'EV/EBIT': v = per(m * M('ebit'))
        elif k == 'P/E':
            eps_read = True
            if hm.get('eps') is not None:  # annual sets only (a quarterly set refuses a stated EPS: one_eps.py, Kilian 2026-11-30)
                v = m * (hm['eps'] * sh_pre - fin_eps) / sh_H * eps_f + adj / sh_H  # stated EPS is before the expected financing
            elif qrows:  # ONE EPS (2026-11-30): the model quarter EPS summed over the window, before the expected financing like a stated EPS
                exs = hm.get('ex_segments') or []  # 2026-11-30 (Kilian card, META): a P/E on the same quarter EPS less named segments' after-tax EBIT
                if exs:
                    for q in qrows:
                        miss = [n_ for n_ in exs if n_ not in (q.get('segments') or {})]
                        if miss: raise ModelError(f'horizon multiple ex_segments {miss}: not a quarter segment (driver_build.quarters.segments)')
                        q['_eps_x'] = q['eps'] - (0.0 if (q['actual'] and 'eps_reported' in q) else sum(q['segments'][n_]['ebit'] for n_ in exs) * (1 - q['tax']) / q['shares'])
                    eq_ = (ntm_q if basis == 'ntm' else ltm_q)(qrows, H, '_eps_x')
                    for q in qrows: q.pop('_eps_x', None)
                else: eq_ = (ntm_q if basis == 'ntm' else ltm_q)(qrows, H, 'eps')
                v = m * (eq_ * sh_pre - fin_eps) / sh_H * eps_f + adj / sh_H
            else: v = m * (M('nopat') - interest) / sh_H * eps_f + adj / sh_H
        elif k == 'FCF yield':
            if hm.get('fcf_per_share') is not None: eps_read = True; v = (hm['fcf_per_share'] * sh_pre - fin_eps) / sh_H * eps_f / m + adj / sh_H
            else:
                # 2026-11-30 (T, Kilian card "P/E now, fix FCF cash tax first"): a set with its own cash_tax quarter lines takes
                # pre-tax cash flow less cash taxes paid in the levered FCF: each quarter adds back book tax less cash_tax
                # ('tax_deferral'); quarters without the line keep the book tax. EPS keeps the book tax.
                lev = hm.get('levered', True); ct_ = lev and bool(qrows) and any('cash_tax' in q_ for q_ in qrows)
                dtx = M('tax_deferral') if ct_ else 0.0
                if ct_ and basis == 'ntm' and not all('cash_tax' in q_ for q_ in qrows if not q_['actual'] and q_['end'] > H and q_['start'] < (dt.date.fromisoformat(H) + dt.timedelta(days=365)).isoformat()):
                    raise ModelError('FCF yield: driver_build.quarters.cash_tax must cover every forecast quarter of the NTM window at the horizon')
                # 2026-11-30 (T, Kilian "yes" to FCF that ties to the filings): a set with fcf_other quarter lines values the company's
                # own FCF (operating cash flow - capital investment): stock comp is non-cash, so it is added back, and fcf_other adds
                # the filed / sourced cash items the lines above miss (pension credit, retiree claims, working capital, separation...)
                fo_ = lev and bool(qrows) and any('fcf_other' in q_ for q_ in qrows)
                if fo_ and not ct_: raise ModelError('FCF yield: fcf_other needs cash_tax lines (the company FCF is after cash taxes)')
                dfo = (M('fcf_other') + (M('sbc') if (mi.get('ebit_basis') == 'adjusted' and mi.get('sbc_treatment', 'cost') == 'cost') else 0.0)) if fo_ else 0.0
                v = (M('fcff') + dtx + dfo - (interest if lev else 0)) / m / sh_H + adj / sh_H  # levered by default
        elif k == 'EV/FCF':  # Kilian 2026-11-17 'yes apply it to tech and software as suggested' (a 0.4 EV/FCF leg next to P/E): peers' EV / (operating cash
            # flow - capex + after-tax net interest) x the set's own cash flow on that basis: FCFF is before interest; stock comp is added back
            # where the set's EBIT is after it (peers' filed cash flow is before it); cash taxes and other cash items as in the FCF yield leg
            if hm.get('sbc_expensed') not in (True, False): raise ModelError("EV/FCF: state sbc_expensed (true = the set's EBIT is after stock comp)")
            if hm.get('fcf_per_share') is not None: raise ModelError('EV/FCF: reads the model cash flow; no stated fcf_per_share')
            ct_ = bool(qrows) and any('cash_tax' in q_ for q_ in qrows); fo_ = bool(qrows) and any('fcf_other' in q_ for q_ in qrows)
            if ct_ and basis == 'ntm' and not all('cash_tax' in q_ for q_ in qrows if not q_['actual'] and q_['end'] > H and q_['start'] < (dt.date.fromisoformat(H) + dt.timedelta(days=365)).isoformat()):
                raise ModelError('EV/FCF: driver_build.quarters.cash_tax must cover every forecast quarter of the NTM window at the horizon')
            if fo_: raise ModelError('EV/FCF: fcf_other lines are not wired to this leg')
            v = per(m * (M('fcff') + (M('sbc') if hm['sbc_expensed'] else 0.0) + (M('tax_deferral') if ct_ else 0.0)))
        else: raise ModelError(f'horizon multiple metric {k} not one of EV/EBITDA, EV/sales, EV/gross profit, EV/EBIT, EV/FCF, P/E, FCF yield')
        legs[f'multiple: {k} ({basis})' + (f' #{j+1}' if len(hms) > 1 and sum(1 for x in hms if x['metric'] == k) > 1 else '')] = \
            dict(value=v, weight=hm.get('weight', (1 - w_dcf) / max(len(hms), 1)), metric=k, multiple=m, basis=basis)
    if mi.get('segments'):
        ev = sum(s['ntm_metric'] * (s['multiple'] + d.get('multiple_pct', 0) * s['multiple']) for s in mi['segments'])
        legs['sotp'] = dict(value=per(ev), weight=mi.get('sotp_weight', 0), ev=ev)
    for c in mi.get('custom', []):
        legs['custom: ' + c['name']] = dict(value=c['value_per_share'] * (1 + d.get('custom_pct', 0)), weight=c.get('weight', 0))
    # --- deep-modeling legs (Kilian 2026-10-19 20:31Z); absent keys leave the value unchanged ---
    extra = {}
    if mi.get('rnpv'):
        rv, rdet = rnpv_value(mi['rnpv'], H, wacc, d); extra['rnpv'] = dict(total=rv, programs=rdet)
        if mi['rnpv'].get('mode', 'leg') == 'adjustment':
            adj += rv  # pipeline on top of a core business valued by the other legs
            for k in legs:
                if not k.startswith('custom'): legs[k]['value'] += rv / sh_H
        else: legs['rnpv'] = dict(value=per(rv), weight=mi['rnpv'].get('weight', 0), ev=rv)
    if mi.get('nav'):
        nv, ndet = nav_value(mi['nav'], H, d); pm = mi['nav'].get('p_nav_multiple', 1.0) * (1 + d.get('multiple_pct', 0))
        extra['nav'] = dict(total=nv, assets=ndet, p_nav=pm)
        legs['nav'] = dict(value=per(nv) * pm, weight=mi['nav'].get('weight', 0), ev=nv, p_nav=pm)
    if mi.get('reit'):
        rc = mi['reit']; interest = _ir(bal) * max(nd_H, 0) + fin['annual_cost']
        if rc.get('p_affo'):
            pa = rc['p_affo']; mult = pa['value'] + d.get('multiple', 0)
            if pa.get('affo_per_share') is not None: eps_read = True; aps = (pa['affo_per_share'] * eps_f * sh_pre - fin_eps) / sh_H
            else:  # AFFO = NTM EBITDA - interest - maintenance capex - cash taxes, per share at H
                ek = 'adj_ebitda' if pa.get('ebitda') == 'adjusted' else 'ebitda'
                ebd = (ntm_q(qrows, H, ek) if qrows else None) or ntm(rows, b['fy_end'], H, ek)
                rv_ = (ntm_q(qrows, H, 'revenue') if qrows else None) or ntm(rows, b['fy_end'], H, 'revenue')
                aps = (ebd - interest - pa.get('maint_capex_pct_rev', 0) * rv_ - pa.get('cash_taxes', 0)) / sh_H
            legs['p_affo'] = dict(value=mult * aps + adj / sh_H, weight=pa.get('weight', 0), multiple=mult, affo_per_share=aps)
        if rc.get('nav'):
            na = rc['nav']; cap = na['cap_rate'] + d.get('cap_rate', 0)
            gav = na['noi_ntm'] / cap + na.get('development_cip', 0) + na.get('land_other', 0)
            legs['reit_nav'] = dict(value=per(gav) * na.get('p_nav_multiple', 1.0), weight=na.get('weight', 0), gav=gav, cap_rate=cap)
    if mi.get('sotp'):
        so = mi['sotp']; ev_p = 0.0; eq_p = 0.0; parts = {}; parts_info = {}
        for p in need(so, 'parts', 'sotp'):
            nm = need(p, 'name', 'sotp.parts'); mth = p.get('method', 'multiple')
            if mth == 'multiple': v = need(p, 'metric_value', f'sotp[{nm}]') * need(p, 'multiple', f'sotp[{nm}]') * (1 + d.get('multiple_pct', 0))
            elif mth == 'value': v = need(p, 'value', f'sotp[{nm}]') * (1 + d.get('multiple_pct', 0) if p.get('scale_with_multiple') else 1)
            elif mth == 'cash_flows':  # stated yearly cash flows after H plus a Gordon terminal
                r_ = p.get('discount_rate', wacc)
                if r_ is None: raise ModelError(f'sotp[{nm}] cash_flows needs a discount_rate')
                r_ += d.get('wacc', 0); cfs = need(p, 'cash_flows', f'sotp[{nm}]'); g_ = p.get('terminal_growth', 0.02)
                if r_ <= g_ + 0.01: raise ModelError(f'sotp[{nm}] discount rate must exceed terminal growth by 1 point')
                # 2026-11-02: cash_flows_start (date) = the start of the first flow's year; the flows then keep their own dates, so a
                # later horizon drops the part of each flow before H and discounts the rest from H (at the start date: unchanged)
                tau = yfrac(p['cash_flows_start'], H) if p.get('cash_flows_start') else 0.0
                if tau >= len(cfs): raise ModelError(f'sotp[{nm}] cash_flows end before the horizon: roll the part forward')
                v = sum(c * (k + 1 - max(k, tau)) / (1 + r_) ** ((max(k, tau) + k + 1) / 2 - tau) for k, c in enumerate(cfs) if k + 1 > tau) \
                    + cfs[-1] * (1 + g_) / (r_ - g_) / (1 + r_) ** (len(cfs) - tau)
            elif mth == 'fixed_dcf': v, parts_info[nm] = segment_dcf_value(mi, p, as_of, H, d)
            elif mth == 'rnpv': v = rnpv_value(p, H, wacc, d)[0]
            elif mth == 'nav': v = nav_value(p, H, d)[0] * p.get('p_nav_multiple', 1.0)
            else: raise ModelError(f'sotp[{nm}] method {mth} not one of multiple, value, cash_flows, fixed_dcf, rnpv, nav')
            v *= p.get('ownership', 1.0)
            if p.get('level', 'ev') == 'equity': eq_p += v
            else: ev_p += v
            parts[nm] = dict(value=v, method=mth, level=p.get('level', 'ev'), **({'segment_dcf': parts_info[nm]} if nm in parts_info else {}))
        hd = so.get('holdco_discount', 0.0)
        legs['sotp_parts'] = dict(value=(per(ev_p * (1 - hd)) + eq_p * (1 - hd) / sh_H), weight=so.get('weight', 0), ev=ev_p, equity_parts=eq_p, parts=parts)
    if ctx and 'dcf' in legs:  # v2: the DCF takes its tested weight, the set's other legs share the rest in their own proportions
        Wo = sum(l['weight'] for k, l in legs.items() if k != 'dcf')
        if Wo > 0:
            for k, l in legs.items():
                if k != 'dcf': l['weight'] = l['weight'] * (1 - w_dcf) / Wo
    if d.get('eps_pct') and not eps_read:
        raise ModelError(f"deltas.eps_pct {d['eps_pct']:+.4f}: no leg of this set values an EPS (P/E, stated FCF or AFFO per share), so the case would drop it; move it into the drivers or a leg that reads it")
    W = sum(l['weight'] for l in legs.values())
    if W <= 0: raise ModelError('leg weights sum to zero')
    hv = sum(l['value'] * l['weight'] for l in legs.values()) / W
    out = dict(horizon=H, horizon_value=hv, legs=legs, wacc=wacc, net_debt_H=nd_H, shares_H=sh_H,
                rows=[{k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()} for r in rows])
    if qrows:
        # ONE EPS (Kilian 2026-12-02 'have the same calculation write to both places'): the quarter rows go out unrounded, so the
        # P/E leg, the tie-out, the pre-print log, scoring and the Sheet all read the very floats the leg summed (was round(v, 4))
        out['quarters'] = [dict(q) for q in qrows]
    if ntm_det: out['ntm_set'] = ntm_det
    if bridge: out['bridge'] = bridge
    if bb_det: out['buyback_reprice'] = bb_det
    if st_detail is not None: extra['stakes'] = dict(total=st_tot, detail=st_detail)
    if fin_det: extra['financing'] = dict(total=fin, detail=fin_det)
    if extra: out['deep'] = extra
    return out

def _qkey(lbl):
    import re as _re
    m = _re.search(r'Q([1-4])\D*?((?:19|20)\d\d)', str(lbl or ''))
    return (m.group(1), m.group(2)) if m else None

def guided_guide(mi):
    """The guide for the guided quarter (the first forecast quarter of a quarterly set) and the company's own record against
    its first guides (guidance_check track_record: actual / guide midpoint - 1 per period). Revenue first (total, not a
    segment line), else EPS. None when the set has no such guide or fewer than 2 scored periods."""
    Q = mi.get('quarters')
    if not Q or not Q.get('labels'): return None
    na = int(Q.get('actual', 4))
    if na >= len(Q['labels']): return None
    lbl = Q['labels'][na]; key = _qkey(lbl)
    gc = mi.get('guidance_check') or []; gc = gc if isinstance(gc, list) else [gc]
    pick = {}
    for g in gc:
        if not isinstance(g, dict) or _qkey(g.get('fy')) != key or key is None: continue
        mt = str(g.get('metric') or '').lower().strip()
        kind = 'revenue' if mt.startswith(('revenue', 'net sales', 'total revenue', 'product revenue')) else 'eps' if 'eps' in mt else None
        lo, hi = g.get('guide_low'), g.get('guide_high'); hi = lo if hi is None else hi
        if kind is None or not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)) or lo + hi <= 0: continue
        ours = g.get('our_value')
        try: ours = float(ours)
        except (TypeError, ValueError): continue
        rec = []
        for p_ in (g.get('track_record') or {}).get('periods') or []:
            a, l_, h_ = p_.get('actual'), p_.get('first_guide_low'), p_.get('first_guide_high')
            h_ = l_ if h_ is None else h_
            if all(isinstance(v, (int, float)) for v in (a, l_, h_)) and l_ + h_ > 0: rec.append(a / ((l_ + h_) / 2) - 1)
        if len(rec) < 2: continue
        pick.setdefault(kind, dict(label=lbl, metric=g.get('metric'), kind=kind, guide_mid=(lo + hi) / 2, ours=ours,
                                   record_beat=max(rec), worst_miss=min(rec), n=len(rec), periods=[round(r, 4) for r in rec]))
    return pick.get('revenue') or pick.get('eps')

def guided_cap(mi, as_of, deltas, base=None):
    """A case keeps the guided quarter inside the company's own record against its guide (Kilian 2026-12-01: the CRDO upside
    put Q2 FY27 20% over the top of a guide it had already given; the case drivers belong to the quarters after it): the
    case's quarter metric is ours x case / base; when it lands beyond guide mid x (1 + record beat) on the upside, or guide
    mid x (1 + worst miss) on the downside (each widened to include our base), the guided quarter takes only the share of the
    case's driver moves that puts it on that bound (bisection on the share), and every later quarter takes the full move.
    Returns (deltas to value, detail or None)."""
    gd = guided_guide(mi)
    dr = dict((deltas or {}).get('drivers') or {})
    if not gd or not dr: return deltas, None
    base = base or value(mi, as_of)
    ix = next((i for i, q in enumerate(base.get('quarters') or []) if q.get('label') == gd['label']), None)
    if ix is None: return deltas, None
    fld = 'revenue' if gd['kind'] == 'revenue' else 'eps'
    b0 = base['quarters'][ix].get(fld)
    if not b0: return deltas, None
    m_of = lambda r: gd['ours'] * r['quarters'][ix][fld] / b0
    lo = min(gd['guide_mid'] * (1 + gd['worst_miss']), gd['ours']); hi = max(gd['guide_mid'] * (1 + gd['record_beat']), gd['ours'])
    mk = lambda lam: dict(deltas, drivers=dict(dr, _guided_scale=lam))
    full = m_of(value(mi, as_of, deltas=deltas))
    det = dict(gd, bound_low=lo, bound_high=hi, case_before=full, scale=1.0)
    det.pop('periods', None)
    if lo - 1e-9 <= full <= hi + 1e-9: det['case_after'] = full; return deltas, det
    tgt = hi if full > hi else lo; a, b = 0.0, 1.0
    for _ in range(40):
        mid = (a + b) / 2; v = m_of(value(mi, as_of, deltas=mk(mid)))
        if (v > tgt) == (full > hi): b = mid
        else: a = mid
    det['scale'] = a; det['case_after'] = m_of(value(mi, as_of, deltas=mk(a)))
    return mk(a), det

def run_set(mi, as_of, spot=None, sym=None):
    _fz('its model engine', mi=mi, sym=sym)
    base = value(mi, as_of)
    sc = mi.get('scenarios') or {}
    out = dict(base=base, scenarios={})
    for k, s in sc.items():  # probabilities no longer weight anything (2026-10-30); older sets' bear/bull read as downside/upside
        k = SCEN_ALIAS.get(k, k)
        if k not in SCEN_PCTL: raise ModelError(f'scenario {k!r}: use downside, base and upside')
        if k == 'base':  # the base case is the reconciled set itself, the research target (12m); base deltas are not used
            if s.get('deltas'): out.setdefault('scenario_flags', []).append(f"base scenario deltas {s['deltas']} ignored: the base case is the reconciled set")
            continue
        dl_, gq_ = guided_cap(mi, as_of, s.get('deltas', {}), base)
        out['scenarios'][k] = dict(percentile=SCEN_PCTL[k], value=value(mi, as_of, deltas=dl_)['horizon_value'],
                                   deltas=s.get('deltas', {}), story=s.get('story', ''))
        if gq_: out['scenarios'][k]['guided_quarter'] = gq_
    out['scenarios'].setdefault('base', dict(percentile=50, value=base['horizon_value'], deltas={}))
    # reverse DCF diagnostic: the WACC at which the DCF leg equals the multiple legs' weighted value
    ml = [(l['value'], l['weight']) for k, l in base['legs'].items() if k.startswith('multiple')]
    if 'dcf' in base['legs'] and ml and sum(w for _, w in ml) > 0:
        target = sum(v * w for v, w in ml) / sum(w for _, w in ml)
        lo, hi = 0.03, 0.30; g = (mi['_dcf'] or {}).get('g', 0.03) if mi.get('_dcf') else (mi.get('terminal') or {}).get('growth', 0.02)
        try:
            for _ in range(60):
                mid = (lo + hi) / 2; t = fastcopy.dup(mi)
                if t.get('_dcf'): t['_dcf'] = dict(t['_dcf'], wacc=mid)
                else: t['discount_rate'] = dict(t['discount_rate'], wacc=mid)
                if mid <= g + 0.0105: lo = mid; continue
                if value(t, as_of)['legs']['dcf']['value'] > target: lo = mid
                else: hi = mid
            out['implied_wacc_for_multiples'] = (lo + hi) / 2
        except ModelError: pass
    # DCF check (Kilian 2026-10-14 20:37Z, "undervaluation on some of the dcf models"): the DCF vs the other legs, information
    # only; the 20% / 3-point flags had no source (Kilian 2026-12-21 "GET RID OF THEM")
    dl = base['legs'].get('dcf'); nd = [(l['value'], l['weight']) for k, l in base['legs'].items() if k != 'dcf' and l.get('weight')]
    if dl and nd and sum(w for _, w in nd) > 0:
        ref = sum(v * w for v, w in nd) / sum(w for _, w in nd)
        out['dcf_check'] = dict(dcf=dl['value'], other_legs=ref, ratio=dl['value'] / ref if ref else None, flags=[])
    # Base case with downside and upside (Kilian 2026-10-30: "just go base case and use [downside/upside] to determine
    # risk/return"): the base value is the median, the downside the 10th and the upside the 90th percentile of the 12-month
    # price, so each side of a split lognormal takes its own vol; a set without one side uses scenario_vol (0.15) there
    sv = mi.get('scenario_vol'); V = {k: s['value'] for k, s in out['scenarios'].items()}
    for side_ in ('downside', 'upside'):  # Kilian 2026-11-30 'fix 5-8': no silent 15% side vol
        if side_ not in V and sv is None: raise ModelError(f'no {side_} case and no scenario_vol: add the case (no 15% default since 2026-11-30)')
    if any(v <= 0 for v in V.values()): raise ModelError('a scenario values the equity at or below zero; check the inputs')
    b = V['base']; out.setdefault('scenario_flags', [])
    sd = dict(down=math.log(b / V['downside']) / Z90 if 'downside' in V else sv, up=math.log(V['upside'] / b) / Z90 if 'upside' in V else sv)
    for side in ('down', 'up'):
        if sd[side] <= 0: raise ModelError(f"{'downside' if side == 'down' else 'upside'} case at or {'above' if side == 'down' else 'below'} the base case: fix the case (no 2% floor since 2026-11-30)")
    wf = width_floor(sym) if sym else None
    if wf:  # each side at least the multiple-only miss for the name's multiple variability; the case values (stories) stay
        out['side_vol_model'] = dict(sd); widened = []
        for side in ('down', 'up'):
            if sd[side] < wf[side]: widened.append(side); sd[side] = wf[side]
        out['width_floor'] = dict(down=round(wf['down'], 4), up=round(wf['up'], 4), multiple_variability=wf['sd'], source=wf['source'],
                                  down_source=wf.get('down_source'), down_multiple=round(wf['down_multiple'], 4), trailing_vol_1y=round(wf['trailing_vol_1y'], 4),
                                  as_of_panel=wf['as_of_panel'], widened=widened, flags=wf['flags'])
        if widened: out['scenario_flags'].append('; '.join(f"{'downside (P10)' if s_ == 'down' else 'upside (P90)'} widened to the {wf['down_source'] if s_ == 'down' else 'multiple-variability'} floor ({wf[s_]:.0%} vol, model {out['side_vol_model'][s_]:.0%})" for s_ in widened))
        out['scenario_flags'] += [f'width floor: {f}' for f in wf['flags']]
    out['side_vol'] = dict(sd)
    out['p10_p90'] = dict(p10=b * math.exp(-Z90 * sd['down']), p90=b * math.exp(Z90 * sd['up']))
    P, out['mean'], q = split_t(b, sd['down'], sd['up'])  # split Student-t since Kilian 2026-12-03 card 'Split-t, recent tails' (was split lognormal)
    out['median'] = b; out['shape'] = dict(kind='split Student-t', df_down=TAIL_DF_DOWN, df_up=TAIL_DF_UP)
    out['quantiles'] = q
    out['P'] = P
    dl = deal_mix(mi.get('deal_events'), out)
    if dl: out['deal'] = dl
    if spot: out['upside'] = out['median'] / spot - 1
    return out

def _deal_odds():
    """valuation/deal_odds.py loaded by path (2026-11-10: a same-named module elsewhere on sys.path once shadowed a helper)."""
    import importlib.util
    m = sys.modules.get('deal_odds')
    if m is not None and os.path.dirname(os.path.abspath(getattr(m, '__file__', '') or '')) == HERE: return m
    sp = importlib.util.spec_from_file_location('deal_odds', os.path.join(HERE, 'deal_odds.py')); m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m); sys.modules['deal_odds'] = m; return m

def deal_mix(evs, out):
    """Deals at expected value (Kilian card 2026-11-13, MOD 'Deal-weighted, market odds: 147.3'; special situations playbook
    cards 2026-11-16: odds rule, stock-deal targets; math in deal_odds.py).
    deal_events = [one event]: name, probability, probability_basis, sources, and since 2026-11-16 type (T1-T5),
    consideration (cash | stock | mixed), price_per_share (cash) or cash_per_share + ratio + acquirer + acquirer_target +
    acquirer_sd_down/up (stock, mixed), undisturbed (U), break_price (B = U x (1 + 0.15 x cash share), the odds rule),
    spot_at_entry, entry_date, acquirer_spot, announced, expected_close, discount_rate, probability_source (market |
    base_rate | judgment), provisional. An event without a type is the 2026-11-13 form (cash, no odds checks).
    A failed deal leaves the standalone fundamentals, so the research target (12m) = p x deal value + (1 - p) x the standalone
    base value, and the 12-month distribution is the mixture p x deal leg + (1 - p) x the standalone split lognormal. Deal
    leg: cash -> lognormal(D, deal_sd_log); stock / mixed -> cash x df + ratio x the acquirer's split lognormal around its
    research target (12m) (the acquirer's width, playbook rule 7). Cash closing after the horizon is discounted from the
    close to the horizon at discount_rate (rule 7). The standalone figures stay under deal.standalone; median/mean/
    quantiles/P become the mixture's (median key = the deal-weighted target, as the research leg reads it). Delete the
    event when talks end or a deal breaks (T6); a signing changes the type."""
    if not evs: return None
    if len(evs) != 1: raise ModelError('deal_events: one event only')
    DO = _deal_odds()
    e = evs[0]; nm = need(e, 'name', 'deal_events'); p = need(e, 'probability', f'deal_events[{nm}]'); W = f'deal_events[{nm}]'
    if not 0 < p < 1: raise ModelError(f'{W} probability {p} must be in (0, 1)')
    if not (e.get('probability_basis') or '').strip(): raise ModelError(f'{W} needs probability_basis (the evidence and derivation)')
    typ = e.get('type'); cons = e.get('consideration') or 'cash'; H = out['base']['horizon']; flags = []
    if typ is not None and typ not in DO.TYPES: raise ModelError(f"{W} type {typ} must be one of {sorted(DO.TYPES)} (T6: delete the event; T7: the buyer's drivers; T8: sum of parts)")
    if cons not in DO.CONSID: raise ModelError(f'{W} consideration {cons} must be one of {DO.CONSID}')
    if cons == 'cash': need(e, 'price_per_share', W)
    else:
        for k in ('ratio', 'acquirer', 'acquirer_target', 'acquirer_sd_down', 'acquirer_sd_up', 'acquirer_basis'): need(e, k, W)
        if cons == 'mixed': need(e, 'cash_per_share', W)
        if not e['ratio'] > 0: raise ModelError(f'{W} ratio must be positive')
    try:
        c, r = DO.legs(e); dfh = DO.df(e, H); D = DO.deal_value(e, H)
    except (ValueError, KeyError) as x: raise ModelError(f'{W}: {x}')
    if not D > 0: raise ModelError(f'{W} deal value must be positive')
    pm = None
    if typ is not None:  # 2026-11-16 odds rule: B by consideration, p_mkt from the event's own fields
        for k in ('undisturbed', 'break_price', 'spot_at_entry', 'entry_date'): need(e, k, W)
        try: Bx = DO.break_price(e); pm = DO.p_mkt_of(e)
        except (ValueError, KeyError) as x: raise ModelError(f'{W}: {x}')
        if not same.same_printed(Bx, e['break_price'], max(2, same.decimals(e['break_price']))) and not (e.get('break_rule_override') or '').strip():
            raise ModelError(f"{W} break_price {e['break_price']} is not U x (1 + 0.15 x cash share) = {Bx:.2f} (odds rule, Kilian 2026-11-16); set break_rule_override with the evidence to depart from it")
        src = need(e, 'probability_source', W)
        if src not in ('market', 'base_rate', 'judgment'): raise ModelError(f'{W} probability_source must be market, base_rate or judgment')
        if src == 'market' and (pm is None or not same.same_printed(pm, p, max(2, same.decimals(p)))):  # p IS p_mkt as written (RULES 54)
            raise ModelError(f'{W} probability {p} is labelled market but p_mkt from its fields is {pm}')
        if src != 'market': flags.append(f'p {p} is {src}, not the market-implied {pm if pm is None else round(pm, 4)}: a card unless no evidence-based alternative moves the target >5%')
    if e.get('provisional'): flags.append('provisional (fast-lane) entry: exits only until the formal round replaces it')
    b = out['median']; Psa = out['P']
    sa = dict(median=b, mean=out['mean'], quantiles=dict(out['quantiles']), p10_p90=dict(out['p10_p90']))
    if r:  # stock or mixed: cash x df + ratio x acquirer split lognormal
        ch = c * dfh; At = float(e['acquirer_target']); sdD, sdU = float(e['acquirer_sd_down']), float(e['acquirer_sd_up'])
        if not (sdD > 0 and sdU > 0 and At > 0): raise ModelError(f'{W} acquirer_target and acquirer_sd_down/up must be positive')
        Pd = lambda K: 1.0 if K <= ch else 1 - N_(math.log((K - ch) / (r * At)) / (sdD if K - ch < r * At else sdU))
        mean_d = ch + r * At * (math.exp(sdD ** 2 / 2) * N_(-sdD) + math.exp(sdU ** 2 / 2) * N_(sdU)); sdd = None
    else:
        sdd = e.get('deal_sd_log', 0.03)
        Pd = lambda K: 1 - N_(math.log(K / D) / sdd)
        mean_d = D * math.exp(sdd ** 2 / 2)
    P = lambda K: p * Pd(K) + (1 - p) * Psa(K)
    def qf(qq):  # P(close >= K) = 1 - qq, by bisection (60 steps, the Sheet runs the same steps)
        lo, hi = min(D, b) * 0.05, max(D, b) * 20
        for _ in range(60):
            m = (lo + hi) / 2
            if 1 - P(m) < qq: lo = m
            else: hi = m
        return (lo + hi) / 2
    out['median'] = p * D + (1 - p) * b
    out['mean'] = p * mean_d + (1 - p) * sa['mean']
    out['quantiles'] = {f'q{int(qq*100)}': qf(qq) for qq in (0.10, 0.25, 0.75, 0.90)}
    out['P'] = P
    keep = ('type', 'consideration', 'ratio', 'acquirer', 'cash_per_share', 'acquirer_target', 'acquirer_spot', 'acquirer_sd_down', 'acquirer_sd_up',
            'undisturbed', 'break_price', 'spot_at_entry', 'entry_date', 'announced', 'expected_close', 'discount_rate', 'probability_source', 'provisional')
    return dict(name=nm, probability=p, price_per_share=D, deal_sd_log=sdd, probability_basis=e.get('probability_basis'),
                sources=e.get('sources'), standalone=sa, target=out['median'],
                fair_value=p * D + (1 - p) * out['base']['horizon_value'], median_mixture=qf(0.5),
                **{k: e.get(k) for k in keep if e.get(k) is not None},
                **(dict(p_mkt=round(pm, 6), price_per_share_mkt=DO.deal_value_mkt(e), cash_df_to_horizon=dfh) if pm is not None else {}),
                standalone_above_deal=b > D, flags=flags, event=fastcopy.dup(e))

def set_P(st):
    """P(price >= K) of a stored set (model_engine.json sets[NAME]) rebuilt from its own parameters, for combine.py's exact
    research leg (Kilian 2026-12-07 card 'Exact, off the grid'): the split Student-t around the standalone median with its side
    vols (a set written before 2026-12-03 without `shape` is the split lognormal it was valued with), then the deal mixture
    (deal_mix on the stored event) when the set has one. None when the set's shape cannot be rebuilt (other df, no side_vol)."""
    dl = st.get('deal'); sv = st.get('side_vol') or {}
    b = (dl.get('standalone') or {}).get('median') if dl else st.get('median')
    if not (isinstance(b, (int, float)) and b > 0 and (sv.get('down') or 0) > 0 and (sv.get('up') or 0) > 0): return None
    sh = st.get('shape')
    if sh is None: P = lambda K, b=b, d=sv['down'], u=sv['up']: 1 - N_(math.log(K / b) / (d if K < b else u))
    elif sh.get('kind') == 'split Student-t' and sh.get('df_down') == TAIL_DF_DOWN and sh.get('df_up') == TAIL_DF_UP: P = split_t(b, sv['down'], sv['up'])[0]
    else: return None
    if not dl: return P
    sa = dl['standalone']
    out = dict(median=b, mean=sa['mean'], quantiles=dict(sa['quantiles']), p10_p90=dict(sa['p10_p90']), P=P, base=st['base'])
    deal_mix([dl['event']], out)
    return out['P']

def prior_spot_beta(date, sym):
    """(spot, beta) from priors/DATE/SYM.json (market_dist.py: the 2-year daily beta vs SPY); (None, None) when missing."""
    try: p = json.load(open(f'{HERE}/priors/{date}/{sym}.json')); return p.get('spot'), p.get('beta')
    except Exception: return None, None

def strip(o):
    o = {k: v for k, v in o.items() if k != 'P'}
    return json.loads(json.dumps(o, default=lambda x: round(x, 4) if isinstance(x, float) else str(x)))

def load(path):  # Kilian 2026-10-14 04:03Z: runs from before Option 1 get their sets from model_backfill/ (agents/model_backfill.md)
    d = json.load(open(path))
    _fz('loading its model', path=path, d=d, reads=True)
    bf = os.path.join(os.path.dirname(path), 'model_backfill', os.path.basename(path))
    if os.path.exists(bf) and 'model_inputs' not in d and not (isinstance(d.get('model'), dict) and 'reconciled_inputs' in d['model']):
        b = json.load(open(bf))
        for k in ('model_inputs', 'model'):
            if k in b: d[k] = b[k]
        d['_model_backfill'] = True
    return d

def set_hash(path):
    """md5 of only what extract() reads from a set file (model_inputs and model.reconciled_inputs), so a text-only edit elsewhere
    in supervisor.json (reasons, sizing notes, news) does not make model_engine.json look stale (Kilian 2026-10-30 'yes fix this')."""
    import hashlib
    try: d = json.load(open(path))
    except Exception: return None
    m = d.get('model') if isinstance(d.get('model'), dict) else {}
    return hashlib.md5(json.dumps(dict(model_inputs=d.get('model_inputs'), reconciled_inputs=m.get('reconciled_inputs')),
                                  sort_keys=True).encode()).hexdigest()

def stock_price_base(mi):
    """The booked figures a nightly share-price mark was worked out on: net debt, share growth and count, and the forecast quarters of the marked lines."""
    n = mi['quarters']['actual']; c = mi['driver_build']['quarters']['constants']; sh = mi['shares']
    return [mi['balance']['net_debt'], sh.get('annual_change'), sh.get('horizon'), {k: c[k][n:] for k in sh['stock_price']['lines']}]

def stock_price_of(mi):
    """What a mark rests on that no option changes: the reported quarters and the booked share price. A new quarter or a new booked price ends the mark until stock_price.py runs again."""
    return [mi['quarters']['actual'], mi['shares']['stock_price']['ref']]

def apply_stock_price(mi):
    """shares.stock_price (Kilian 2026-12-23, "no plan for if spot deviates"): stock pay becomes shares, and the tax on them cash, at the market price. stock_price.py works the
    name's build out again at every close and stores the figures under `reprice`; they are used here in place of the booked ones, which stay as written. Run by extract and by
    value, so the target and every option are on the same close, and once only (the copy drops the mark). An option whose figures come from the same build has its own mark
    (`options`); on any other set of figures the mark moves them by as much as it moves the booked ones."""
    sp = (mi.get('shares') or {}).get('stock_price'); rp = sp.get('reprice') if isinstance(sp, dict) else None
    if not rp or rp['of'] != stock_price_of(mi): return mi
    now = stock_price_base(mi); m = next((x for x in [rp, *rp.get('options', [])] if x['on'] == now), rp); nd, g, hz, ls = m['on']
    mi = fastcopy.dup(mi); n = mi['quarters']['actual']; c = mi['driver_build']['quarters']['constants']; sh = mi['shares']; del sh['stock_price']['reprice']
    mi['balance']['net_debt'] = round(now[0] + m['net_debt'] - nd, 1); sh.update(annual_change=round(now[1] + m['annual_change'] - g, 4), horizon=round(now[2] + m['horizon'] - hz, 1))
    for k, v in m['lines'].items(): c[k][n:] = [round(x + y - z, 2) for x, y, z in zip(now[3][k], v, ls[k])]
    return mi

def extract(d):
    _fz('reading its model inputs', d=d, mi=d, reads=True)
    if 'model_inputs' in d: return d['model_inputs']
    if 'model' in d and isinstance(d['model'], dict) and 'reconciled_inputs' in d['model']: return apply_stock_price(d['model']['reconciled_inputs'])
    if 'base' in d and 'years' in d: return d
    raise ModelError('no model_inputs found')

def guidance_note(mi):
    """Kilian 2026-10-21 18:38Z ("stop taking management at face value on guidance"): flags a set with no guidance_check, a
    check without a position against the guide, or an input labelled "guidance" (the agent's own forecast is an estimate)."""
    gc = mi.get('guidance_check'); fl = []
    if not gc: fl.append('no guidance_check (agents/model_inputs.md: score past guides vs actuals and state above/inside/below)')
    for g in gc or []:
        if str(g.get('metric', '')).lower().startswith('none'): continue
        if not ((g.get('track_record') or {}).get('periods')): fl.append(f"guidance_check {g.get('metric')} {g.get('fy')}: no track-record periods")
        if g.get('position') not in ('above', 'inside', 'below'): fl.append(f"guidance_check {g.get('metric')} {g.get('fy')}: position must be above | inside | below")
    lab = [i.get('input') for i in mi.get('inputs_detail') or [] if str(i.get('basis', '')).strip().lower() == 'guidance']
    if lab: fl.append(f"inputs labelled basis 'guidance' (a forecast set from the guide is an 'estimate' citing guidance_check): {', '.join(str(x)[:40] for x in lab[:5])}")
    fl += peer_note(mi) + unpaid_flags(mi) + stock_pay_flags(mi)
    return '; '.join(fl) or None

def stock_pay_flags(mi):
    """A set whose cash flow is after stock pay and whose share count is built from buybacks or grants, without a word on whether that count
    already carries the shares given to staff (shares.stock_pay_in_count, 2026-12-29)."""
    sh, bal = mi.get('shares') or {}, mi.get('balance') or {}
    qb = (mi.get('driver_build') or {}).get('quarters') or {}; other = 'fcf_other' in qb or 'fcf_other' in (qb.get('constants') or {})  # that line adds stock pay back itself
    if other or stock_pay_charged(mi, 0.0) is None or not (isinstance(sh.get('buyback'), dict) or sh.get('count_build')) or 'stock_pay_in_count' in sh or bal.get('net_debt_horizon') is not None: return []
    return ["shares.stock_pay_in_count is not stated: cash flow is after stock pay; true if the share count is also net of shares given to staff (the cash roll then adds stock pay back), false if it leaves them out"]

def unpaid_flags(mi):
    """A partly reported year whose payouts the cash roll charges, without the payouts its filed quarters already made: the engine would
    spread the year's total by revenue and charge part of them again (model_engine.quarter_rows payouts, 2026-12-29)."""
    if not isinstance(mi.get('quarters'), dict): return []
    Q = mi['quarters']; rep = ((mi.get('driver_build') or {}).get('quarters') or {}).get('reported') or {}; na = Q.get('actual', 4); bal = mi.get('balance') or {}; fl = []; y = {}
    for i, z in enumerate(mi['years']):
        y = {**y, **z}; done = [l for j, l in enumerate(Q.get('labels') or []) if j // 4 == i + 1 and j < na]
        if not done or len(done) == 4 or (bal.get('net_debt_horizon') is not None and bal.get('net_debt_horizon_date')): continue  # source: standard (four quarters a year)
        for k, on in (('shareholder_returns', y.get('shareholder_returns') or y.get('shareholder_returns_pct_rev')), ('other_uses', y.get('other_uses'))):
            miss = [l for l in done if (rep.get(l) or {}).get(k) is None]; paid = sum((rep.get(l) or {}).get(k) or 0.0 for l in done)
            if on and miss and (bal.get('payouts_unfiled') or {}).get(k): continue  # the set says why no filing states it (META other_uses)
            if on and miss: fl.append(f"{k} {z.get('label')}: driver_build.quarters.reported has no {k} for {', '.join(miss)}; state what each filed quarter paid, or part of it is charged again after the balance date")
            elif on and not y.get('shareholder_returns_pct_rev') and (y.get(k) or 0.0) < paid: fl.append(f"{k} {z.get('label')}: the year's total {y.get(k)} is below the {paid} its filed quarters already paid")
    return fl

PEER_MIN_SHARE = 0.25  # Kilian 2026-10-30 17:04Z ("fix this so it doesn't happen anymore", after AVGO was padded with QCOM/ADI/TXN)

def peer_note(mi):
    """Peer quality before count (Kilian 2026-10-26 04:59Z: "10-12 good peers ... less than that was fine ... just flag it").
    Quarterly (new or rebuilt) sets only: every peer in the whole-company set needs `fit` = {segment, revenue_share} (the part
    of the subject it matches and that part's share of the subject's revenue in the year the multiple reads); a peer that
    matches less than PEER_MIN_SHARE of revenue is segment-only and stays out of the whole-company median; fewer than 10
    peers needs comps_summary.peer_count_flag. Never pad the set to reach 10."""
    if not mi.get('quarters'): return []
    cs = mi.get('comps_summary') or {}; rows = cs.get('rows') or mi.get('comps') or []
    peers = cs.get('peers') or [r.get('peer') or r.get('ticker') for r in rows]
    fl = []
    if not peers: return ['no comps_summary peers (agents/model_inputs.md "Peers")'] if mi.get('horizon_multiples') else []
    if len(peers) < 10 and not cs.get('peer_count_flag'): fl.append(f'{len(peers)} peers and no comps_summary.peer_count_flag (say how many and why no more; never pad)')
    for r in rows:
        nm = r.get('peer') or r.get('ticker')
        if nm not in peers: continue
        fit = r.get('fit') or {}
        if not fit.get('segment') or not isinstance(fit.get('revenue_share'), (int, float)): fl.append(f'peer {nm}: no fit {{segment, revenue_share}}')
        elif fit['revenue_share'] < PEER_MIN_SHARE: fl.append(f"peer {nm} matches {fit['segment']} = {fit['revenue_share']:.0%} of revenue: segment-only, keep it out of the whole-company median")
    return fl

def summary(name, r):
    b = r['base']
    legs = ', '.join(f"{k} {v['value']:.2f} (w {v['weight']:.2f})" for k, v in b['legs'].items())
    sc = ', '.join(f"{k} {v['value']:.2f} (P{v['percentile']})" for k, v in r['scenarios'].items())
    iw = r.get('implied_wacc_for_multiples')
    return (f"{name}: base horizon value {b['horizon_value']:.2f} [{legs}]; scenarios {sc}; median {r['median']:.2f}, q25-q75 "
            f"{r['quantiles']['q25']:.2f}-{r['quantiles']['q75']:.2f}" + (f"; WACC {b['wacc']:.3f}, TV share of DCF {b['legs']['dcf']['tv_share']:.0%}" if 'dcf' in b['legs'] else '; no DCF leg')
            + (f"; the multiples imply a WACC of {iw:.3f} (reverse DCF)" if iw else '')
            + ((('; DCF gap (information, the tested weight stands): ' if r['base']['legs']['dcf'].get('v2') else '; DCF CHECK: ') + '; '.join(r['dcf_check']['flags'])
                + ('' if r['base']['legs']['dcf'].get('v2') else ' -> fix or argue in dcf_check before weighting the DCF'))
               if r.get('dcf_check', {}).get('flags') else ''))

def fcf_leg_note(mi, sym, r):
    """Kilian 2026-11-17 (data/fcf_leg_policy.json, METHOD.md 'Which multiple leg' (5)): tech names whose main leg is P/E carry
    an EV/FCF leg at 40% of the P/E weight where the forward FCF margin is >= 2% in every projected year. P/E-led = P/E plus
    EV/FCF (or FCF yield) weight above every other metric's weight; other sets are out of scope (no note). Returns a note when
    the set departs from that (information for the gate and the supervisor; the leg is added at the name's next update)."""
    try: pol = json.load(open(os.path.join(HERE, 'data', 'fcf_leg_policy.json')))
    except (OSError, ValueError): return None
    try: sec = json.load(open(os.path.join(HERE, 'data', 'sectors.json'))).get(sym)
    except (OSError, ValueError): sec = None
    if sec not in pol.get('sectors', []) and sym not in pol.get('extra_names', []): return None
    hms = mi.get('horizon_multiples') or []
    CF = ('EV/FCF', 'FCF yield')  # the rule is EV/FCF; FCF yield (price over cash flow) was the 2026-11-17 build's own substitution
    pe = sum(h.get('weight', 0) or 0 for h in hms if h.get('metric') == 'P/E')
    fy = sum(h.get('weight', 0) or 0 for h in hms if h.get('metric') in CF)
    other = {}
    for h in hms:
        if h.get('metric') not in ('P/E',) + CF: other[h.get('metric')] = other.get(h.get('metric'), 0) + (h.get('weight', 0) or 0)
    # policy scope is P/E-led names only: P/E (with its FCF yield share) must outweigh every other metric, so an
    # EV/sales- or EV/gross-profit-led set with a minor P/E leg (e.g. SNOW EV/sales 0.8, P/E 0.2) gets no note
    if pe + fy <= 0 or pe + fy <= max(other.values(), default=0): return None
    rows = (r or {}).get('base', {}).get('rows') or []
    margins = [x['fcff'] / x['revenue'] for x in rows if x.get('revenue') and x.get('fcff') is not None]
    ok = bool(margins) and min(margins) >= pol.get('min_fcf_margin', 0.02)
    share = fy / (pe + fy); want = pol.get('fcf_share_of_pe_weight', 0.4)
    if ok and same.exact(fy) / (same.exact(pe) + same.exact(fy)) != same.exact(want):  # the rule's weight exactly (RULES 54)
        return f"tech FCF-leg rule: EV/FCF is {share:.0%} of the P/E + EV/FCF weight, rule {want:.0%} (forward FCF margin min {min(margins):.1%}); add or re-weight at the next update"
    if ok and any(h.get('metric') == 'FCF yield' and h.get('weight') for h in hms):
        return "tech FCF-leg rule: the cash flow leg is a FCF yield (price over cash flow); Kilian approved EV/FCF (2026-11-17): switch the metric"
    if not ok and fy > 0:
        return (f"tech FCF-leg rule: forward FCF margin {min(margins):.1%} in a projected year, below {pol.get('min_fcf_margin', 0.02):.0%}: no FCF yield leg"
                if margins else "tech FCF-leg rule: no FCF rows to check the margin")
    return None

if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == 'check':
        d = json.load(open(a[1])); as_of = d.get('as_of') or a[2] if len(a) > 2 else d.get('as_of')
        try:
            sym_ = str(d.get('symbol', '')).upper(); spot_, beta_ = prior_spot_beta(d.get('as_of') or as_of, sym_)
            mi_, note = apply_dcf_policy(extract(d), sym_, spot_, beta_)
            if note: print('NOTE:', note)
            if n_forward(mi_) > MAX_YEARS_NO_DCF and dcf_policy().get('mode') == 'v2': mi_ = dict(mi_, _allow_long=True); print('NOTE: more than 3 projected years; use 3 (the engine fades the DCF to year 10)')
            r = run_set(mi_, as_of, sym=sym_)
            gn = guidance_note(mi_)
            if gn: print('GUIDANCE:', gn)
            fn_ = fcf_leg_note(mi_, sym_, r)
            if fn_: print('FCF LEG:', fn_)
            print('OK', summary(os.path.basename(a[1]), r))
        except (ModelError, KeyError, TypeError, ValueError) as e:
            print('MODEL ERROR:', e); sys.exit(2)
    elif a[0] == 'run':
        import cli_words; cli_words.only('run D SYM')
        date, sym = a[1], a[2].upper(); rd = f'{HERE}/runs/{date}/{sym}'
        import model_freeze; model_freeze.check(sym, 'model_engine.py run')
        import glob
        spot, beta = prior_spot_beta(date, sym)
        res = dict(symbol=sym, date=date, spot=spot, beta=beta, sets={}, errors={})
        if dcf_policy().get('mode') == 'v2': res['dcf_inputs'] = {k: v for k, v in erp_inputs().items()}
        for f in sorted(glob.glob(f'{rd}/agent_*.json')) + [f'{rd}/supervisor.json']:
            if not os.path.exists(f): continue
            nm = os.path.basename(f)[:-5]
            try:
                d = load(f); mi_ = extract(d)
                mi_, note = apply_dcf_policy(mi_, sym, spot, beta)
                if note: res.setdefault('dcf_policy', {})[nm] = note
                v2 = dcf_policy().get('mode') == 'v2'
                cap = MAX_YEARS_NO_DCF if v2 or not (mi_.get('dcf_weight', 0.0) or 0) > 0 else MAX_YEARS
                if n_forward(mi_) > cap and (v2 or nm != 'supervisor' or note or len(mi_['years']) <= MAX_YEARS):  # sets written before the cap: valued, flagged
                    mi_ = dict(mi_, _allow_long=True); res.setdefault('warnings', {})[nm] = f"{len(mi_['years'])} projected years (over the {cap}-year cap)"
                r = run_set(mi_, d.get('as_of', date), spot, sym=sym)
                gn = guidance_note(mi_)
                if gn: res.setdefault('guidance_notes', {})[nm] = gn
                fn_ = fcf_leg_note(mi_, sym, r)
                if fn_: res.setdefault('fcf_leg_notes', {})[nm] = fn_
                res['sets'][nm] = strip(r); print(summary(nm, r))
                if nm == 'supervisor':  # prep for model-first rounds (Kilian 2026-10-21 18:38Z "do any easy prep work"): the engine's
                    # own 12-month distribution on the research ladder's strikes, logged at weight 0 for scoring beside the agents' ladders
                    Ks = [x['K'] for x in (d.get('ladder') or []) if isinstance(x.get('K'), (int, float)) and x['K'] > 0]
                    if not Ks:
                        a1 = f'{rd}/agent_1.json'
                        if os.path.exists(a1): Ks = [x['K'] for x in (json.load(open(a1)).get('ladder') or []) if isinstance(x.get('K'), (int, float)) and x['K'] > 0]
                    if not Ks:  # 2026-10-30 (Kilian card "Drop 12-month, keep 1-month"): ladderless rounds take the market leg's strikes, else a grid on spot
                        try: Ks = [x['K'] for x in (json.load(open(f'{HERE}/priors/{date}/{sym}.json')).get('ladder') or []) if isinstance(x.get('K'), (int, float)) and x['K'] > 0]
                        except (OSError, ValueError): Ks = []
                        if not Ks and spot: Ks = [round(m * spot, 2) for m in (0.25, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.35, 1.5, 1.75, 2.0, 2.5, 3.0)]
                    if Ks: res['model_ladder'] = dict(weight=0, horizon=str(r['base']['horizon']), note='P(close on the horizon >= K) from the base case and its downside (P10) / upside (P90); information only',
                                                      ladder=[dict(K=K, p=round(r['P'](K), 4)) for K in sorted(Ks)])
            except (ModelError, KeyError, TypeError, ValueError) as e:
                res['errors'][nm] = str(e); print(nm, 'MODEL ERROR:', e)
        if 'supervisor' in res['sets']:
            s = res['sets']['supervisor']
            res['model_target'] = s['median']; res['model_quantiles'] = s['quantiles']
            res['model_fair_value'] = (s.get('deal') or {}).get('fair_value') or s['base']['horizon_value']  # 2026-11-13: deal-weighted when deal_events
            print(f"MODEL TARGET (trial) {sym}: {s['median']:.2f}" + (f" vs spot {spot:.2f} ({s['median']/spot-1:+.1%})" if spot else ''))
            # 2026-12-16 one target per name (one_target.py): the set's stored fair_value.value follows every engine run (re-marks,
            # fixes, Sheet rebuilds), byte-level, before the set is hashed below; it is not part of set_hash, so nothing goes stale
            import one_target
            _old = one_target.set_fair_value(f'{rd}/supervisor.json', res['model_fair_value'])
            if _old is not None: print(f"STORED TARGET {sym}: supervisor.json fair_value.value {_old} -> {res['model_fair_value']:.2f} (engine)")
        # 2026-10-19: content hashes of the inputs, so combine.py's freshness test does not depend on network-mount mtimes
        import hashlib
        res['inputs_md5'] = {os.path.relpath(f, rd): hashlib.md5(open(f, 'rb').read()).hexdigest()
                             for f in [f'{rd}/supervisor.json', f'{rd}/model_backfill/supervisor.json'] if os.path.exists(f)}
        res['inputs_set_hash'] = {os.path.relpath(f, rd): set_hash(f)
                                  for f in [f'{rd}/supervisor.json', f'{rd}/model_backfill/supervisor.json'] if os.path.exists(f)}
        json.dump(res, open(f'{rd}/model_engine.json', 'w'), indent=1)
        # 2026-12-16 (thread "Keep every Sheet in step with its model"): every engine run rebuilds and verifies the round's
        # driver-model Sheet, so re-marks and fixes never leave driver_model_SYM.xlsx behind the engine (sheet_sync.py)
        import sheet_sync
        _sv = sheet_sync.rebuild(date, sym)
        if _sv is not None: print(f"SHEET {sym}: driver_model_{sym}.xlsx rebuilt, " + ('verified against the engine' if _sv else 'VERIFY FAILED (runs/' + date + '/' + sym + '/sheet_sync.json)'))
    else: print(__doc__); sys.exit(1)
