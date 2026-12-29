"""ONE EPS (Kilian 2026-11-30: "there frankly should not even be two versions").

The model quarter EPS (model_engine.value: each quarter's (EBIT - interest + other income) x (1 - tax) - preferred, over that
quarter's shares on the target's share path) is the only EPS. The P/E leg reads its next-12-month sum, the EPS tie-out, the
pre-print log, scoring and the Sheet read the same quarters. Found 2026-11-30: AMZN, BKNG, META, T (P/E) and NVDA, T, BKNG (FCF
yield) valued their legs from separate hand-typed per-year formulas in driver_build.ntm, and COHR, MRVL from typed "normalised"
EPS; AMZN's sat 13% above its own quarter EPS (13.40 vs 11.86, the Street's EPS/EBIT ratio from 2026-10-06 while the set moved to
23.4% tax and its own non-operating lines), and nothing compared the two.

A set may not carry a second per-share earnings or cash-flow number:
  - horizon_multiples[].eps or .fcf_per_share stated (a number, or set by driver_build.ntm / .set / any patch path)
  - driver_build.ntm or driver_build.set paths ending in .eps / .fcf_per_share
  - horizon_multiples[].eps_interest_adj (the per-share interest cut that went with a typed EPS)
The P/E leg values the engine's quarter EPS; the FCF yield leg values the engine's levered FCF (fcff less the after-tax
non-operating cost). A different earnings concept is a different metric on the same quarter lines (e.g. a P/E on the quarter
EPS ex a named segment, hm.ex_segments), never a typed formula.

Usage: python3 one_eps.py [SYM ...]   checks each name's newest reconciled set (all live names when none given); exit 1 on any.
Library: problems(mi) -> [str]; refuse(U, s, stage) for name_update.py (no override, RULES.md 19 / Kilian 2026-11-25 no bypass)."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
PS_KEYS = ('eps', 'fcf_per_share')


def _ps_path(p):
    p = str(p)
    return p.startswith('horizon_multiple') and (p.rsplit('.', 1)[-1] in PS_KEYS + ('eps_interest_adj',))


def problems(mi):
    out = []
    hms = (mi.get('horizon_multiples') or []) + ([mi['horizon_multiple']] if mi.get('horizon_multiple') else [])
    for j, h in enumerate(hms):
        nm = h.get('name') or h.get('metric')
        for k in PS_KEYS:
            if h.get(k) is not None: out.append(f'horizon_multiples[{j}] ({nm}) states {k} = {h[k]}: the leg must read the engine\'s quarter path')
        if h.get('eps_interest_adj') is not None: out.append(f'horizon_multiples[{j}] ({nm}) carries eps_interest_adj (a typed interest cut that went with a stated EPS)')
    db = mi.get('driver_build') or {}
    for sec in ('ntm', 'set'):
        for p in (db.get(sec) or {}):
            if _ps_path(p): out.append(f'driver_build.{sec} sets {p}: a second EPS / FCF-per-share formula beside the quarter path')
    for nm, sc in (mi.get('scenarios') or {}).items():
        for p in ((sc or {}).get('deltas') or {}).get('paths') or []:
            if _ps_path(p.get('path', '') if isinstance(p, dict) else p): out.append(f'scenario {nm} patches {p}: a second EPS / FCF-per-share number')
    return out


def check_round(U, s):
    import model_engine as me
    f = os.path.join(HERE, 'runs', U, s, 'supervisor.json')
    return problems(me.extract(me.load(f)))


def alternatives_problems(U, s):
    """judgment / rejected alternatives that patch a stated EPS or FCF per share (their sizing would revalue a second EPS)."""
    f = os.path.join(HERE, 'runs', U, s, 'supervisor.json'); d = json.load(open(f)); out = []
    for it in d.get('judgment_alternatives') or []:
        for i, a in enumerate(it.get('alternatives') or []):
            for p in a.get('patch') or []:
                pv = p.get('value') if isinstance(p, dict) else None
                if _ps_path(p.get('path', '')) or (p.get('path') in ('driver_build.ntm', 'driver_build.set') and isinstance(pv, dict) and any(_ps_path(k) for k in pv)):
                    out.append(f"judgment item {it.get('item')} alt {i}: patches {p.get('path')} with a stated EPS / FCF per share")
    return out


def refuse(U, s, stage='finish'):
    P = check_round(U, s) + alternatives_problems(U, s)
    if not P: return
    sys.exit(f'REFUSED (one EPS, {stage} {s} {U}; Kilian 2026-11-30 "there frankly should not even be two versions"): '
             + '\n'.join('  ' + x for x in P)
             + '\nRemove the typed number: the P/E leg reads the quarter EPS, the FCF yield leg the engine\'s levered FCF. If the quarter path '
               'misses something the typed number had, add it to the quarter lines (driver_build.quarters.interest / .other_income / '
               '.preferred, segments). No override.')


def live(syms=None):
    sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'routines')]
    import preprint_log as pl
    removed = set(json.load(open(os.path.join(HERE, 'data', 'review_settings.json'))).get('removed_names') or [])
    out = {}
    for s in syms or sorted(set(pl.driver_model_names()) - removed):
        ms = pl.model_set(s)
        if not ms: continue
        P = problems(ms[2])
        if P: out[s] = dict(round=ms[0], problems=P)
    return out


if __name__ == '__main__':
    L = live([a.upper() for a in sys.argv[1:]] or None)
    for s, v in L.items():
        print(f"{s} ({v['round']}):"); [print('  ' + x) for x in v['problems']]
    print('one EPS:', 'ok' if not L else f'{len(L)} set(s) carry a second EPS')
    sys.exit(1 if L else 0)
