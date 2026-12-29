"""RULES 29: factor_check refuses a factor whose code value drifted from the register, an unregistered module constant in a
scanned file, and a population gap Kilian has not accepted; an accepted gap and an exempt constant pass. Scratch folder.
python3 test_factor_check.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import factor_check as F
T = tempfile.mkdtemp(); os.makedirs(f'{T}/data'); F.HERE, F.REG, F.SCAN = T, f'{T}/data/method_factors.json', ['combine.py']
open(f'{T}/combine.py', 'w').write('SHIFT = 0.75\nLAG = 3\nimport math\nVOL = math.sqrt(4)\n')
F_ = lambda **k: dict(dict(id='shift', where='combine.py:SHIFT', value=0.75, population_match='same'), **k)
W = lambda factors, exempt=None: json.dump(dict(factors=factors, exempt={'combine.py': exempt or []}), open(F.REG, 'w'))

W([F_(), F_(id='vol', where='combine.py:VOL', value=2.0)], ['LAG']); assert F.check()['ok'], F.check()
W([F_(value=0.5), F_(id='vol', where='combine.py:VOL', value=2.0)], ['LAG'])
assert any('shift' in p and 'in the register' in p for p in F.check()['problems'])                     # drift
W([F_(), F_(id='vol', where='combine.py:VOL', value=2.0)])
assert any('combine.py:LAG = 3 is not in' in p for p in F.check()['problems'])                           # unregistered
gap = F_(population_match='different (Street targets, applied to models)')
W([gap, F_(id='vol', where='combine.py:VOL', value=2.0)], ['LAG'])
assert any('not accepted by Kilian' in p for p in F.check()['problems'])                                 # gap refused
W([dict(gap, accepted_mismatch={'by': 'Claude'}), F_(id='vol', where='combine.py:VOL', value=2.0)], ['LAG'])
assert not F.check()['ok']                                                                                # only Kilian accepts
W([dict(gap, accepted_mismatch={'by': 'Kilian', 'card': 'cmsg_x'}), F_(id='vol', where='combine.py:VOL', value=2.0)], ['LAG'])
assert F.check()['ok']
W([F_(where='combine.py:GONE'), F_(id='vol', where='combine.py:VOL', value=2.0)], ['LAG', 'SHIFT'])
assert any('not found' in p for p in F.check()['problems'])                                               # renamed factor
print('test_factor_check: ok')
