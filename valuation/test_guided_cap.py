"""A case keeps the guided quarter inside the company's own record against its guide (model_engine.guided_cap): CRDO's
2026-11-23 upside put Q2 FY27 at 639.3 on a 525-535 guide (+20.6% on the midpoint; record +19.7%), and every downside put the
guided quarter below the company's worst miss. Later quarters keep the full case move."""
import sys, os, io, contextlib
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_engine as ME

d = ME.load(os.path.join(ME.HERE, 'runs/2026-11-23/CRDO/supervisor.json')); mi = ME.extract(d); a = d['as_of']
with contextlib.redirect_stdout(io.StringIO()):
    r = ME.run_set(mi, a)
    gd = ME.guided_guide(mi)
    up_full = ME.value(mi, a, deltas=mi['scenarios']['bull']['deltas'])
ix = next(i for i, q in enumerate(up_full['quarters']) if q['label'] == 'Q2 FY2027')
assert gd['label'] == 'Q2 FY2027' and gd['kind'] == 'revenue' and same.float_eq(gd['guide_mid'], 530) and same.float_eq(gd['record_beat'], (407 / 340 - 1))
up, dn = r['scenarios']['upside']['guided_quarter'], r['scenarios']['downside']['guided_quarter']
hi = 530 * (1 + gd['record_beat'])
assert up_full['quarters'][ix]['revenue'] > hi + 1, 'uncapped upside overshoots the record (the bug this guards)'
# tol-ok: solver the cap is a 40-step bisection on the share
assert up['case_before'] > hi and abs(up['case_after'] - hi) < 1e-3 and 0 < up['scale'] < 1
assert dn['case_before'] < 531.6 and dn['case_after'] == 531.6 and dn['scale'] == 0.0  # base already under the worst miss bound
with contextlib.redirect_stdout(io.StringIO()):
    capped = ME.value(mi, a, deltas=ME.guided_cap(mi, a, mi['scenarios']['bull']['deltas'])[0])
# tol-ok: solver the cap is a 40-step bisection on the share
assert abs(gd['ours'] * capped['quarters'][ix]['revenue'] / r['base']['quarters'][ix]['revenue'] - hi) < 1e-3
for j in range(ix + 1, len(capped['quarters'])): assert same.float_eq(capped['quarters'][j]['revenue'], up_full['quarters'][j]['revenue'])  # later quarters: full move
# no guide for the quarter -> no cap
mi2 = dict(mi, guidance_check=[]); assert ME.guided_cap(mi2, a, mi['scenarios']['bull']['deltas'])[1] is None
print('ok')
