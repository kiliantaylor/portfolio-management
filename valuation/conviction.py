"""Conviction scaling of the agents' view (Kilian chose conviction-scaled Kelly 2026-09-29, then this form the same day).

Each name's expected return mu is split into what the options market already implies (m, the real-world options-only
mean: risk-neutral forward plus the beta-decile equity premium, market_dist.premium()) and what the research adds (alpha = mu - m, from the agents'
curve and the analysts). The market part is sized at the base quarter Kelly for every name; that is the market's normal
risk premium, not a forecast. Only alpha is scaled by conviction:

    mu_eff = m + multiplier * (mu - m).

Conviction is how large the agents' view is relative to its uncertainty:
    view = |ln(agents' NTM target / options-market NTM target)|,
    se   = sqrt(disp^2 + FLOOR^2), disp = s.d. of ln of the five agents' round-one fair values, FLOOR = 10% for the
           model error agents share (same sources, same methods), so agreement among them cannot look precise,
    t    = view / se;  multiplier = clip(t / median(t), LO, HI) across the run's names (0.5, 1 since Kilian 2026-10-20 card "Cap at 1x"; was 0.5, 2).
    OFF since Kilian 2026-11-13 card "50% share, drop conviction": LO = HI = 1, so multiplier = 1 for every name.
EPS-revision tilt (Kilian 2026-10-08 15:20Z and 15:42Z "go ahead"; spec ../revisions_sleeve/SPEC.md): combine.py shifts the
whole blended distribution by log_shift t, so res['expected'] and the calibrated market mean both carry it. Here the
options part m is the untilted one, tilt = (1 + m)(e^t - 1) in return terms, and
    mu_eff = m + tilt + multiplier * (mu - m - tilt),
so conviction never scales the tilt, and allocate.py/review.py size it at quarter Kelly like research alpha (only m gets
the half-Kelly options treatment).
Short-interest days-to-cover tilt (Kilian 2026-10-19 card "Add short-interest days-to-cover as a 12-month return tilt"):
combine.py adds its log shift to the EPS one, so t above is the sum of both (res['revision'] and res['short_interest']
log_shift) and the days-to-cover tilt gets exactly the same treatment: quarter Kelly, never scaled by conviction.
Call-put IV spread tilt for $1-5B names (Kilian 2026-11-12 card "Add it for $1-5B"): res['cw_spread'] log_shift is added
to t the same way (quarter Kelly, never scaled by conviction).
12-1 momentum tilt (Kilian 2026-10-30): res['momentum'] log_shift is added to t the same way (2026-11-30 math audit: it had
been left in the options part m, which allocate.py / review.py size at half Kelly, so its -3% counted twice in sizing).
conviction.TILT_KEYS is combine.TILT_KEYS; test_math_definitions.py checks combine applies exactly those shifts.
Noise since 2026-11-10 (Kilian card 'Agents plus driver spread'): for names with a driver model, se = sqrt(disp^2 +
sigma_target^2), sigma_target from data/driver_sensitivity.json (spread of the research target across the approved driver
ranges), and t is compared with the median t of the driver-model names; names without a model keep FLOOR and the all-name median.
So a name with no view of its own stays at quarter Kelly whatever the agents' agreement, and a strong, well-separated
view gets up to 2x on its alpha (1/8 to 1/2 Kelly on that part). Weak signal until the forecasts have a track record.

Usage: python3 conviction.py DATE -> runs/DATE/conviction.json. allocate.py and review.py call fractions(date)."""
import divs
import glob, json, math, os, statistics as st, sys
import combine
TILT_KEYS = combine.TILT_KEYS  # every combine.py log shift goes in the tilt (quarter Kelly), none in the options part (2026-11-30 math audit)
HERE = os.path.dirname(os.path.abspath(__file__))
BASE, LO, HI, FLOOR = 0.25, 1.0, 1.0, 0.10  # LO 0.5 -> 1.0: Kilian 2026-11-13 14:37Z card "50% share, drop conviction" (multiplier off: every name x1, alpha at full quarter Kelly; t, se and median_t are still computed and logged; rollback LO = 0.5, conviction.py.bak-spot50_1113). HI 2.0 -> 1.0: Kilian 2026-10-20 card 'Cap at 1x' (no doubling until ~20 scored 1-month dates show research skill); LO, HI, FLOOR are untested Claude defaults (2026-09-29)


def _fv(a):
    x = a.get('fair_value'); x = x.get('value') if isinstance(x, dict) else x
    return x if isinstance(x, (int, float)) and x > 0 else None


def market_mu(res):
    """Options-only real-world mean return, tilt included (the tilt is split out in fractions()). 2026-11-30 math audit: the exact
    options mean forward x (1 + premium)^T from combine's mean_parts (combine.leg_means); older files: the calibrated ladder integral."""
    E_m, _, _, _, k = combine.leg_means(res)
    return k * E_m / res['spot'] - 1


def _read(date, p):
    s = p.split(os.sep)[-2]; r = json.load(open(p))
    rd = os.path.join(HERE, 'runs', r.get('research_as_of') or date, s)
    files = sorted(glob.glob(os.path.join(rd, 'round1', 'agent_*.json'))) or sorted(glob.glob(os.path.join(rd, 'agent_*.json')))
    return s, r, [v for v in (_fv(json.load(open(f))) for f in files) if v]


def fractions(date):
    rows = {}
    import concurrent.futures as cf  # 2026-10-21: the files are read 12 names at a time (shared-folder round trips); same rows, same order
    with cf.ThreadPoolExecutor(12) as ex:
        got = list(ex.map(lambda p: _read(date, p), sorted(glob.glob(os.path.join(HERE, 'runs', date, '*', 'result.json')))))
    for s, r, fv in got:
        disp = st.pstdev([math.log(v) for v in fv]) if len(fv) > 1 else 0.0
        lt, mt = (r.get('llm_only') or {}).get('target'), (r.get('market_only') or {}).get('target')
        if not (lt and mt): continue
        view = math.log(lt / mt); se = math.hypot(disp, FLOOR)
        mu = r['expected'] / r['spot'] - 1; m_t = market_mu(r)  # calibrated to res['expected'], so it carries the tilt
        lt_rev = (r.get('revision') or {}).get('log_shift') or 0.0
        lt_si = (r.get('short_interest') or {}).get('log_shift') or 0.0  # days-to-cover tilt, 2026-10-19
        lt_cw = (r.get('cw_spread') or {}).get('log_shift') or 0.0  # call-put IV spread tilt, $1-5B names, 2026-11-12
        lt_mo = (r.get('momentum') or {}).get('log_shift') or 0.0  # 12-1 momentum tilt (2026-10-30); 2026-11-30 math audit: was left in the options part, so sizing ran it at half Kelly (2x)
        lt = sum(((r.get(k) or {}).get('log_shift') or 0.0) for k in TILT_KEYS)  # every combine.py shift (= lt_rev + lt_si + lt_cw + lt_mo)
        m = (1 + m_t) / math.exp(lt) - 1; tilt = m_t - m  # untilted options part; tilt in return terms
        d = divs.dy(s, r['spot']); mu += d; m += d  # Kilian 2026-10-12: dividends collected over the year count in the return
        rows[s] = dict(view=view, disp=disp, se=se, t=abs(view) / se, mu=mu, mu_market=m, tilt=tilt, alpha=mu - m - tilt, n_agents=len(fv),
                       tilt_log=dict(revision=round(lt_rev, 5), short_interest=round(lt_si, 5), cw_spread=round(lt_cw, 5), momentum=round(lt_mo, 5)))
    if not rows: return {}
    med = st.median(r['t'] for r in rows.values()) or 1e-9  # agent-only t (10% floor), all names: used for names without a driver model
    # 2026-11-10 (Kilian card 'Agents plus driver spread'): for driver-model names the noise is the agents' disagreement combined
    # with the measured spread of the research target across the approved driver ranges (data/driver_sensitivity.json
    # sigma_target_pct, root-sum-square of the rows' half-ranges), replacing the fixed 10% floor; their median is taken among them.
    try: SENS = __import__('shared_json').load(os.path.join(HERE, 'data', 'driver_sensitivity.json'))['names']
    except Exception: SENS = {}
    for s, r in rows.items():
        sg = (SENS.get(s) or {}).get('sigma_target_pct')
        if sg: r['driver_spread'] = sg / 100; r['t_agents_only'] = r['t']; r['se'] = math.hypot(r['disp'], sg / 100); r['t'] = abs(r['view']) / r['se']
    dm = [r['t'] for r in rows.values() if 'driver_spread' in r]
    med_dm = (st.median(dm) or 1e-9) if dm else med
    for s, r in rows.items():
        m_ = med_dm if 'driver_spread' in r else med
        mult = min(max(r['t'] / m_, LO), HI); r['noise'] = 'agents+driver_spread' if 'driver_spread' in r else 'agents+10%floor'
        r.update(multiplier=round(mult, 3), alpha_fraction=round(BASE * mult, 4), mu_eff=round(r['mu_market'] + r['tilt'] + mult * r['alpha'], 4),
                 median_t=round(m_, 3), **{k: round(r[k], 4) for k in ('view', 'disp', 'se', 't', 'mu', 'mu_market', 'tilt', 'alpha')})
    return rows


if __name__ == '__main__':
    import cli_words; cli_words.only('D')
    import fscache; fscache.install()  # 2026-10-21: read-once cache for the shared network folder (fscache.py; same output)
    d = sys.argv[1]; out = fractions(d)
    json.dump(dict(as_of=d, base=BASE, floor=FLOOR, alpha_range=[BASE * LO, BASE * HI], method=__doc__.split('\n\n')[1], names=out),
              open(os.path.join(HERE, 'runs', d, 'conviction.json'), 'w'), indent=1)
    for s, r in sorted(out.items(), key=lambda kv: -kv[1]['multiplier']):
        print(f"{s:6} view={r['view']:+.3f} disp={r['disp']:.3f} t={r['t']:.2f} x{r['multiplier']:.2f}  mu={r['mu']:+.3f} = mkt {r['mu_market']:+.3f} + alpha {r['alpha']:+.3f} -> mu_eff {r['mu_eff']:+.3f}")
