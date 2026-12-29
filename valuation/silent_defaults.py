"""Silent defaults in use (Kilian 2026-11-30 card 'Keep defaults, show on page', thread 'Audit unapproved method choices').

The code keeps its fallbacks (a constant where data or an input is missing), but every one in use on a run is listed here,
in runs/D/silent_defaults.json, and the page shows them on the Holdings tab. An empty list means none is in use.

Since Kilian's 'fix 5-8' (2026-11-30) the engine, tilt, allocate and beta fallbacks below stop the run instead; this check
stays as a second line. What still falls back by rule: the vol target's first x (1.0) and the width floor's panel median.
What is checked:
  model sets (the research leg's reconciled inputs, model_engine.py):
    - a downside or upside case missing and no scenario_vol: that side gets 15% vol
    - a side vol floored at SD_MIN (2%), from the engine's own scenario_flags
    - balance.interest_rate missing: 5% of net debt
    - shares.annual_change missing and no shares.path: share count held flat
    - terminal.growth missing with a DCF weight above 0: 2%
  tilts (combine.py): short interest older than 50 days, momentum or call-put spread older than 10 days or missing: tilt 0
  beta (market_dist.py): no price file: beta 1.0
  allocate.py: review_settings.json stop_budget_share_of_wealth missing or unreadable: 2%; risk model not loaded:
    realized correlations shrunk to the average by n/504; T-bill file missing or unreadable: rf 4%
  vol_target.py: no earlier close row: x starts at 1.0

    python3 silent_defaults.py D        writes runs/D/silent_defaults.json and prints it
"""
import csv, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')


def _j(p):
    try: return json.load(open(p))
    except Exception: return None


def check(D):
    out = []
    add = lambda sym, where, what: out.append(dict(symbol=sym, where=where, what=what))
    for p in sorted(glob.glob(f'{HERE}/runs/{D}/*/result.json')):
        s = p.split(os.sep)[-2]; r = _j(p) or {}; rl = r.get('research_leg') or {}
        for k, lab, why in (('short_interest', 'short-interest tilt', ('days old', 'no short-interest')),
                            ('momentum', 'momentum tilt', ('days old', 'MISSING')),
                            ('cw_spread', 'call-put spread tilt', ('days old', 'unreadable'))):
            reason = str((r.get(k) or {}).get('reason') or '')
            if any(w in reason for w in why): add(s, f'combine.py {k}', f'{lab} set to 0: {reason}')
        if rl.get('source') not in ('driver_model', 'standard_model'): continue
        st = _j(os.path.join(HERE, '..', rl['set_file'])) if rl.get('set_file') else None
        mi = ((st or {}).get('model') or {}).get('reconciled_inputs') or {}
        if mi:
            sc = mi.get('scenarios') or {}
            sides = {('downside' if k == 'bear' else 'upside' if k == 'bull' else k) for k in sc}
            for side in ('downside', 'upside'):
                if side not in sides and 'scenario_vol' not in mi: add(s, 'model_engine.py scenario_vol', f'no {side} case: that side uses the 15% default vol')
            bal = mi.get('balance') or {}; sh = mi.get('shares') or {}
            if 'interest_rate' not in bal: add(s, 'model_engine.py balance.interest_rate', 'no interest rate in the set: 5% of net debt used')
            if 'annual_change' not in sh and not sh.get('path'): add(s, 'model_engine.py shares.annual_change', 'no share path: share count held flat')
            if (mi.get('dcf_weight') or 0) > 0 and 'growth' not in (mi.get('terminal') or {}):
                add(s, 'model_engine.py terminal.growth', 'DCF weighted with no terminal growth: 2% used')
        me = _j(os.path.join(HERE, '..', rl['file'])) if rl.get('file') else None
        sets = (me or {}).get('sets')
        z = sets[0] if isinstance(sets, list) and sets else (next(iter(sets.values()), {}) if isinstance(sets, dict) else {})
        for f in (z or {}).get('scenario_flags') or []:
            if 'side vol floored' in f: add(s, 'model_engine.py SD_MIN', f)
    for p in sorted(glob.glob(f'{HERE}/priors/{D}/*.json')):
        b = _j(p) or {}
        if str(b.get('beta_source', '')).startswith('default'): add(os.path.basename(p)[:-5], 'market_dist.py beta', 'no price file: beta 1.0')
    cfg = _j(f'{HERE}/data/review_settings.json')
    if not cfg or cfg.get('stop_budget_share_of_wealth') is None: add(None, 'allocate.py STOP_BUDGET', 'stop budget setting missing or unreadable: 2% used (setting is 5%)')
    pf = _j(f'{HERE}/runs/{D}/portfolio.json')
    if pf is not None and not pf.get('model'): add(None, 'allocate.py risk model', 'risk model not loaded: realized correlations shrunk to the average by n/504')
    try: float(next(csv.DictReader(open(f'{HERE}/../portfolio/data/tbill_3m_weekly.csv')))['yield_pct'])
    except Exception: add(None, 'allocate.py / market_dist.py rf', 'T-bill file missing or unreadable: rf 4% used')
    vt = (_j(f'{HERE}/runs/{D}/review_summary.json') or {}).get('vol_target') or {}
    if vt.get('mode') == 'live' and not vt.get('x_prev_date'): add(None, 'vol_target.py', 'no earlier close row: x started at 1.0')
    return out


if __name__ == '__main__':
    import cli_words; cli_words.only('D')
    D = sys.argv[1]
    res = dict(as_of=D, note="Fallbacks in use on this run (Kilian 2026-11-30 card 'Keep defaults, show on page'); empty = none",
               items=check(D))
    json.dump(res, open(f'{HERE}/runs/{D}/silent_defaults.json', 'w'), indent=1)
    print(json.dumps(res, indent=1))
