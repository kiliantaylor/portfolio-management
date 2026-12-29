"""A case's annual EBIT margin delta moves the forecast quarters by the delta itself (model_engine.margin_delta_share): ABT's
2026-11-27 downside (-1.2pt) on FY2026, with three quarters reported, used to land the whole year's EBIT change in Q4
(-4.6pt there, EPS 1.485 -> 1.194). Reported quarters stay as filed; fully forecast years take the delta on the full year,
as before. python3 test_margin_delta_share.py"""
import sys, os, io, contextlib
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_engine as ME

d = ME.load(os.path.join(ME.HERE, 'runs/2026-11-27/ABT/supervisor.json')); mi = ME.extract(d); a = d['as_of']
m = lambda q: q['ebit'] / q['revenue']
for dm in (-0.012, 0.007):
    with contextlib.redirect_stdout(io.StringIO()):
        b = ME.value(mi, a); r = ME.value(mi, a, deltas={'ebit_margin': dm})
    qb, qr = b['quarters'], r['quarters']
    q4 = next(i for i, q in enumerate(qb) if q['label'] == 'Q4 FY2026')
    for i in range(q4): assert qb[i]['actual'] and same.float_eq(qr[i]['ebit'], qb[i]['ebit'])  # reported quarters as filed
    assert not qb[q4]['actual'] and same.float_eq(m(qr[q4]), (m(qb[q4]) + dm)), (dm, m(qr[q4]) - m(qb[q4]))  # the old code: -4.6pt / +2.8pt
    for yb, yr in zip(b['rows'][1:3], r['rows'][1:3]):  # fully forecast years: the year moves by the delta on its full revenue
        # rows are stored rounded: some true values that print as the stored EBIT and revenue give the stored moved EBIT (exact ranges, RULES 54)
        (bl, bh), (rl, rh), (yl, yh) = same.printed_range(yb['ebit']), same.printed_range(yb['revenue']), same.printed_range(yr['ebit'])
        d_ = same.exact(dm); assert yl <= bh + max(d_ * rl, d_ * rh) and bl + min(d_ * rl, d_ * rh) <= yh, (yr['ebit'], yb['ebit'], dm)
fs = ME.forecast_share(ME.resolve_drivers(mi))
assert 0 < fs[0] < 0.4 and all(same.float_eq(x, 1) for x in fs[1:])  # FY2026: one quarter left
print('test_margin_delta_share: ok')
