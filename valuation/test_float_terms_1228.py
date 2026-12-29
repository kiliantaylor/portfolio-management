"""A quarter's free cash flow is compared at the size of the numbers it is summed from (Intel Q4 FY2028, 2026-12-28).
Run: python3 valuation/test_float_terms_1228.py (VAL_BUILD_DIR: the folder of the code under test)"""
import os, sys
sys.path[:0] = [os.environ.get('VAL_BUILD_DIR') or os.path.dirname(os.path.abspath(__file__)), '/mnt/project-files/valuation']
import same, model_sheet as M

q = dict(nopat=3983.23077857522, da=3631.6, capex=6655.7, dnwc=1027.4392018606973, sbc=640.0)  # Intel Q4 FY2028 as the engine printed it
eng, sheet = -68.30842328547669, -68.3084232854787
assert not same.float_eq(eng, sheet), 'the result alone is held to its own last places'
assert same.float_eq(eng, sheet, M.fcff_terms(q)), 'the same sum in another order'
assert not same.float_eq(eng, sheet + 1e-9, M.fcff_terms(q)), 'a real gap, however small, is still refused'
assert not same.float_eq(100.0, 100.0 + 1e-10), 'nothing changes where no terms are given'
print('ok')
