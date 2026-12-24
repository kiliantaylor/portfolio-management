"""Tests for reconcile.py: python3 valuation/test_reconcile.py"""
import contextlib, io, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reconcile as r

d = tempfile.mkdtemp(); E = os.path.join(d, 'engine.json')
json.dump({'q': [{}, {}, {}, {'ebit_pre_sbc': 22844.0, 'sbc_ebit': 2100.0, 'sbc': 2759.68, 'shares': 6056.0}]}, open(E, 'w'))


def run(*a):
    o = io.StringIO()
    with contextlib.redirect_stdout(o): c = r.run(list(a))
    return c, o.getvalue()

X = ['--expr', '(e - s) / n', '--label-a', 'ours', '--label-b', 'guide']
# the AVGO case: ours rebuilt with the EBIT SBC field reproduces 3.425 and the bridge names SBC
c, o = run(*X, '--a', f'e={E}:q[3].ebit_pre_sbc', '--a', f's={E}:q[3].sbc_ebit', '--a', f'n={E}:q[3].shares',
           '--b', 'e=22,770', '--b', f's={E}:q[3].sbc', '--b', 'n=6056', '--a-total', '3.425', '--b-total', '3.30')
assert c == 0 and o.rstrip().endswith('RECONCILED') and 's ' in o and '<- differs' in o, o
# rebuilt with the cash-flow SBC field, ours no longer reproduces 3.425: NOT RECONCILED
c, o = run(*X, '--a', f'e={E}:q[3].ebit_pre_sbc', '--a', f's={E}:q[3].sbc', '--a', 'n=6056',
           '--b', 'e=22770', '--b', 's=2759.68', '--b', 'n=6056', '--a-total', '3.425', '--b-total', '3.30')
assert c == 1 and 'NOT RECONCILED' in o and 'ours built 3.3164' in o, o
# additive: missing lines count 0; percent totals compare in percent
c, o = run('--a', 'x=7.28', '--a', 'y=2.39', '--b', 'x=7.1', '--b', 'z=1', '--a-total', '9.67', '--b-total', '8.1')
assert c == 0 and 'residual 0' in o, o
c, o = run('--a', 'm=0.662', '--b', 'm=0.675', '--a-total', '66.2%', '--b-total', '67.5%'); assert c == 0, o
c, o = run('--a', 'm=0.662', '--b', 'm=0.675', '--a-total', '67.5%', '--b-total', '67.5%'); assert c == 1, o
# input errors are NOT RECONCILED, never a crash
for a in (['--expr', 'e - s', '--a', 'e=1', '--b', 'e=1', '--b', 's=1', '--a-total', '1', '--b-total', '0'],
          ['--expr', '__import__("os")', '--a', 'e=1', '--b', 'e=1', '--a-total', '1', '--b-total', '1'],
          ['--a', f'e={E}:q[3].missing', '--b', 'e=1', '--a-total', '1', '--b-total', '1'],
          ['--a', 'e=abc', '--b', 'e=1', '--a-total', '1', '--b-total', '1']):
    c, o = run(*a); assert c == 1 and o.startswith('NOT RECONCILED'), (a, o)
# the CLI refuses a figure it cannot rebuild: NOT RECONCILED with exit 1 (RULES 45)
import subprocess
p_ = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'reconcile.py'), '--a', 'm=0.662', '--b', 'm=0.675',
                     '--a-total', '67.5%', '--b-total', '67.5%'], capture_output=True, text=True)
assert p_.returncode == 1 and 'NOT RECONCILED' in p_.stdout, (p_.returncode, p_.stdout[-300:], p_.stderr[-300:])
print('ok')
