"""Synthetic checks for the 2026-12-15 usage cuts (Kilian card 'All three (4, 5, 6)'). Run: python3 test_usage_cuts.py
cut 4/5: judgment_check.minor_drivers reads driver_sensitivity move_pct (<= 5% minor; no measured range = not minor).
cut 6: forecast_lint.round_fail turns a finding whose rule `since` is after the round date into a flag (deferred), not a failure."""
import os, sys, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judgment_check as jc, forecast_lint as fl

ok = 0
def check(cond, msg):
    global ok
    if not cond: sys.exit(f'FAIL: {msg}')
    ok += 1

# cut 4/5: minor drivers from a synthetic sensitivity file
tmp = tempfile.mkdtemp(); os.makedirs(f'{tmp}/data')
json.dump({'names': {'ZZZ': {'rows': [dict(driver='a', move_pct=4.9), dict(driver='b', move_pct=-5.0), dict(driver='c', move_pct=5.01),
                                      dict(driver='d', move_pct=None), dict(driver='e')]}}}, open(f'{tmp}/data/driver_sensitivity.json', 'w'))
_h = jc.HERE; jc.HERE = tmp
try:
    m = jc.minor_drivers('ZZZ')
    check(m == {'a', 'b'}, f'minor drivers {m} != a, b')
    check(jc.minor_drivers('NONE') == set(), 'a name with no rows has no minor drivers')
finally: jc.HERE = _h

# cut 6: a newer rule is deferred to a flag on an older round
_lint, _ct, _ov = fl.lint, None, fl.overrides
import carry_trace; _ct = carry_trace.trace
fl.lint = lambda RI, dec: [dict(rule='quarter-seam', key='k1', where='w1', why='seam', since='2026-12-15'),
                           dict(rule='trend-only', key='k2', where='w2', why='trend')]
carry_trace.trace = lambda D, s, RI=None, sup=None: []; fl.overrides = lambda D, s: {}
try:
    sup = {'model': {'reconciled_inputs': {'drivers': []}}}
    df = []; f = fl.round_fail('2026-12-14', 'ZZZ', sup=sup, deferred=df)
    check([x['key'] for x in f] == ['k2'] and [x['key'] for x in df] == ['k1'], f'older round: fails {f}, deferred {df}')
    df = []; f = fl.round_fail('2026-12-15', 'ZZZ', sup=sup, deferred=df)
    check(sorted(x['key'] for x in f) == ['k1', 'k2'] and not df, 'a round on or after the rule date is enforced')
    check(len(fl.round_fail('2026-12-14', 'ZZZ', sup=sup, all_=True)) == 2, 'all_ still lists every finding')
finally: fl.lint, carry_trace.trace, fl.overrides = _lint, _ct, _ov
print(f'ok {ok} checks')
