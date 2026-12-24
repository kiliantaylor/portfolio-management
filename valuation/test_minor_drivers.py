"""python3 test_minor_drivers.py: the table fits every newest set; statements for unreported periods only, all years; the beat record read in
percent or as a fraction; a residual names what comes off; book() writes quarters, years, working and refuses a reported quarter."""
import copy, minor_drivers as M

L = [f'Q{q} FY{y}' for y in (2025, 2026, 2027) for q in (1, 2, 3, 4)]
G = lambda fy, lo, hi, m='capital investment', **k: dict(metric=m, fy=fy, low=lo, high=hi, as_of='2026-10-21', **k)
S = dict(model=dict(reconciled_inputs=dict(
    quarters=dict(labels=L, actual=7), driver_build=dict(quarters=dict(constants=dict(c=[2.0] * 12))),
    drivers=[dict(id='cap', agg='sum', quarters=[10.0] * 12, base=40, years=[40, 40], derivation='old'),
             dict(id='m', agg='wmean:cap', quarters=[0.1] * 12, base=.1, years=[.1, .1], derivation='old')],
    inputs_detail=[dict(input='driver:cap', value='Capital (x): 40 -> 40/40 (estimate; quarterly, sum)', derivation='old'),
                   dict(input='driver:m', value='Margin: -1.2e-05 -> 0.1/0.1 (estimate)', derivation='old')],
    reference=dict(guidance=[G('FY2025', 1, 1), G('Q3 FY2026', 1, 1), G('FY2027', 44, 52), G('FY2026', 40, 44), G('Q4 2026', None, None, point=12), G('FY2026', 9, 9, 'revenue')]),
    guidance_check=[dict(metric='pct', track_record=dict(periods=[dict(actual_vs_mid_pct=2.0), dict(actual_vs_mid_pct=4.0)])),
                    dict(metric='frac', track_record=dict(periods=[dict(first_guide_low=99, first_guide_high=101, actual=103, actual_vs_mid_pct=.03)])), dict(metric='none')])))
RI = M.ri(S)
assert [g['fy'] for g in M.statements(RI, ['capital investment'])] == ['Q4 2026', 'FY2026', 'FY2027'], 'reported periods out, later years in'
assert [M.mid(g) for g in M.statements(RI, ['capital investment'])] == [12, 42, 48]
assert M.mid(dict(low=5, high=None)) is None, 'an at-least statement has no midpoint'
assert M.beat(RI, 'frac') == (103 / 100 - 1, 1)
assert M.beat(RI, 'none') == (None, 0) and M.beat(RI, 'absent') == (None, 0)
assert M.ev(RI, 'cap*c', 8) == 20
assert M.spread([1, 3], 8) == [2, 6]
d = copy.deepcopy(S); x = M.book(d, 'X', 'cap', {7: 12, 8: 14.04}, 'guide', 'src 1', 'why.', 1, '2026-12-23')
assert x['quarters'][6:9] == [10, 12, 14] and x['years'] == [42, 44] and x['derivation'].endswith('old') and x['guide_use']['kind'] == 'guide'
assert M.ri(d)['inputs_detail'][0]['value'] == 'Capital (x): 40 -> 42.0/44.0 (estimate; quarterly, sum)'
x = M.book(d, 'X', 'm', {7: .3}, 'guide_x_beat', 'src 1', 'why.', 6, '2026-12-23')
assert x['years'][0] == round((3 + 12 * .3) / 42, 6), 'a margin is weighted as the engine weighs it'
try: M.book(d, 'X', 'cap', {6: 1}, 'guide', 'src 1', '', 1, 'd'); raise AssertionError('a reported quarter was changed')
except SystemExit: pass
import forecast_lint
assert forecast_lint.guide_use_problems(x['guide_use'], 'guide_x_beat') == [], forecast_lint.guide_use_problems(x['guide_use'])
P = M.check(); assert not P, P
for s, T in M.table()['names'].items():
    t = M.brief(s); assert all(f'`{k}`' in t for k in T), s
assert M.brief('ZZZZ') == ''
print('test_minor_drivers: ok')
