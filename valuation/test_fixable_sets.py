"""forecast_lint.fixable_sets = current_sets minus model-freeze names (2026-12-21: TT's frozen set failed the morning audit
nightly on a text problem no session may fix). Run: python3 valuation/test_fixable_sets.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forecast_lint as fl, model_freeze
real = fl.current_sets
fl.current_sets = lambda D=None: {'TT': '2026-10-30', 'BE': '2026-10-30', 'AMAT': '2026-11-24'}
model_freeze.frozen = lambda: {'TT', 'BE'}
assert fl.fixable_sets() == {'AMAT': '2026-11-24'}, fl.fixable_sets()
model_freeze.frozen = lambda: set()
assert set(fl.fixable_sets()) == {'TT', 'BE', 'AMAT'}
fl.current_sets = real
# every nightly sweep over current sets reads fixable_sets, never current_sets directly
here = os.path.dirname(os.path.abspath(__file__))
for f in ('consensus_gap.py', 'estimate_check.py', 'relative_dates.py', 'share_check.py', 'zero_move.py'):
    src = open(os.path.join(here, f)).read()
    assert 'fixable_sets(' in src and 'current_sets(' not in src.replace('fixable_sets(', ''), f
print('test_fixable_sets: ok')
