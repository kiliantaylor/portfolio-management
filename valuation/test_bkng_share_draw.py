"""BKNG share-path solver is idempotent (driver_models/BKNG/cash_tax_1130/build.py, 2026-12-10). python3 test_bkng_share_draw.py
A re-run used to add the program's cash draw to net_debt_horizon and cash_income a second time (-1.08% on the target). Checks, on a
copy of the booked 2026-11-20 round (nothing is written):
 1. the booked supervisor carries the build's cash_draw record and the booked figures equal the ones the draw was recorded on;
 2. solving twice gives the same net debt, cash income, share path and target as solving once;
 3. the solve from the booked round reproduces the booked figures (no second draw in what is booked);
 4. a hand edit of net_debt_horizon (a draw applied outside the build) is refused, not drawn again."""
import copy, importlib.util, json, os, sys
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
_sp = importlib.util.spec_from_file_location('ct1130', os.path.join(HERE, 'driver_models/BKNG/cash_tax_1130/build.py'))
CT = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(CT)
FAIL = []


def ok(c, m):
    print(('ok   ' if c else 'FAIL ') + m)
    if not c: FAIL.append(m)


def figs(s):
    ri = s['model']['reconciled_inputs']
    return (ri['balance']['net_debt_horizon'], list(ri['driver_build']['quarters']['constants']['cash_income']),
            list(next(d for d in ri['drivers'] if d['id'] == 'sh')['quarters']))


def gap(a, b):
    return max([abs(a[0] - b[0])] + [abs(x - y) for x, y in zip(a[1], b[1])] + [abs(x - y) for x, y in zip(a[2], b[2])])


booked = json.load(open(CT.F)); dr = CT.draw_note(booked)
ok(dr is not None, 'booked round carries driver_led.one_eps.fcf_cash_tax.cash_draw')
if dr:
    nd, ci, _ = figs(booked)
    ok(round(nd, 1) == dr['booked_net_debt_horizon'] and [round(v, 2) for v in ci] == dr['booked_cash_income'],
       'booked net_debt_horizon / cash_income equal the values the draw was recorded on')
    sh = CT.shape()
    s1, _, r1 = CT.variant(copy.deepcopy(booked), sh)
    s2, _, r2 = CT.variant(copy.deepcopy(s1), sh)
    ok(gap(figs(s1), figs(s2)) < 1e-6, f'second solve equals the first (max gap {gap(figs(s1), figs(s2)):.2e})')
    ok(same.float_eq(r1['horizon_value'], r2['horizon_value']), f"target unchanged by a re-run ({r1['horizon_value']:.4f} vs {r2['horizon_value']:.4f})")
    ok(gap(figs(booked), figs(s1)) < 1e-6, f'solve reproduces the booked figures (max gap {gap(figs(booked), figs(s1)):.2e})')
    ok(same.float_eq(CT.draw_note(s1)['net_debt_horizon'], dr['net_debt_horizon']), 'recorded draw unchanged by a re-run')
    h = copy.deepcopy(booked); h['model']['reconciled_inputs']['balance']['net_debt_horizon'] += 183.0
    try: CT.draw_base(h); ok(False, 'hand-edited net_debt_horizon is refused')
    except SystemExit: ok(True, 'hand-edited net_debt_horizon is refused')
    n = copy.deepcopy(booked); n['model']['driver_led']['one_eps']['fcf_cash_tax'].pop('cash_draw')
    ok(CT.draw_base(n)[1] == figs(booked)[0], 'with no record (first build) the booked figures are the base')
print('FAIL' if FAIL else 'PASS', len(FAIL))
sys.exit(1 if FAIL else 0)
