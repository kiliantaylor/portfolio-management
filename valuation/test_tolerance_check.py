"""Tests for valuation/tolerance_check.py and valuation/same.py (RULES 54: no tolerance matches; compute both sides the same
way and compare with ==). python3 valuation/test_tolerance_check.py"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import tolerance_check as tc, same

n = 0
def ok(c, m):
    global n
    if not c: print('FAIL', m); sys.exit(1)
    n += 1

# refused: every tolerance form, on a changed line
for line in ["if abs(a - b) <= 0.01: pass", "ok = math.isclose(x, y, rel_tol=1e-6)", "assert x == pytest.approx(y)",
             "self.assertAlmostEqual(a, b)", "if abs(q / r - 1) > TOL: bad.append(q)", "same = np.allclose(u, v)",
             "if abs(shares_now - shares_path[i]) < 0.01: continue  # matches within 0.01M",
             "if gap <= SHARE_TOL: return True", "if d < tolerance: ok = True"]:
    ok(tc.problems('valuation/x.py', line, added=line), f'refused: {line}')
# refused: a mark that is not one of the four kinds, a threshold that describes a match, a float mark outside same.py,
# a period mark with no dates, a mark with no reason
for line in ["if abs(a - b) < 0.01: pass  # tol-ok: close enough",
             "if abs(a - b) < 0.01: pass  # tol-ok: threshold the two figures match within a cent",
             "if abs(a - b) < 1e-12: pass  # tol-ok: float two engines rounding order",
             "if abs(a - b) < 20: pass  # tol-ok: period one fiscal quarter end",
             "if abs(a - b) < 0.2: pass  # tol-ok: threshold"]:
    ok(tc.problems('valuation/x.py', line, added=line), f'bad mark refused: {line}')
# passes: exact forms and valid marks
for line in ["if a == b: pass", "if same.same_printed(ours, filed, 2): pass", "x = abs(a) + 1", "q = v[i - 1]",
             "if abs(a - b) < abs(a - c): pick = b",
             "if abs(hi - lo) < 1e-9: break  # tol-ok: solver bisection stop on the price",
             "if abs(p / s - 1) > 0.2: flag()  # tol-ok: threshold flags a large price move for review",
             "if abs((d1 - d2).days) <= 20: return k  # tol-ok: period one fiscal period's end on a 52/53-week calendar"]:
    ok(not tc.problems('valuation/x.py', line, added=line), f'allowed: {line}')
ok(not tc.problems('valuation/x.py', "if abs(a - b) < 0.01: pass", added="x = 1"), 'only added lines are judged')
ok(not tc.problems('valuation/x.md', "abs(a - b) < 0.01", added="abs(a - b) < 0.01"), 'only .py files')
# the live code carries no unmarked tolerance comparison
f = tc.scan()
ok(not f, f'unmarked tolerance comparisons in current code: {f[:3]}')

# same.py: exact equality of printed figures, no band
ok(same.same_printed(64282.8, 64282.75) and not same.same_printed(64282.8, 64283.0) and same.same_printed(55192, 55192.0), 'printed equality')
ok(same.same_rounded(2.2952, '2.30') and not same.same_rounded(2.2949, '2.30'), 'ours printed as the source prints it')
ok(same.exact_sum([0.1, 0.2, 0.7]) == 1 and same.exact_sum([0.33, 0.33, 0.33]) != 1, 'exact sums of written figures')
ok(same.is_rounding_of(7344, 7343.7, 3) and not same.is_rounding_of(7350, 7343.7, 4), 'a rounded copy is exact at its own rounding')
ok(same.rounds_to_parts(2.0, [1.0, 1.0], 1) and not same.rounds_to_parts(2.2, [1.0, 1.0], 1), 'a sum of printed parts: its exact interval only')
ok(same.parts_add_up(3.0, [1.0, 2.0]) and not same.parts_add_up(3.2, [1.0, 2.0]), 'stored parts add up exactly as printed')
ok(same.float_eq(0.1 + 0.2, 0.3) and not same.float_eq(0.3, 0.3000001), 'two engines: 64 units in the last place, nothing more')

# the T share path that started this (Kilian 2026-12-14): a recomputed path within 0.01M is refused; the same function, == , passes
ok(tc.problems('valuation/carry_trace.py', "if all(abs(a - b) <= 0.01 for a, b in zip(path, recomputed)): exempt = True",
               added="if all(abs(a - b) <= 0.01 for a, b in zip(path, recomputed)): exempt = True"), 'T share path within 0.01M refused')
ok(not tc.problems('valuation/carry_trace.py', "if path == share_schedule.path_quarters(R): exempt = True",
                   added="if path == share_schedule.path_quarters(R): exempt = True"), 'same function, exact: passes')

# the closed list of forecaster sets filed before footing had to be exact: it never grows
K = json.load(open(os.path.join(HERE, 'data', 'segment_foot_known.json')))['sets']
ok(len(K) == 6 and sum(len(k['files']) for k in K) == 18 and all(min(f.split('/')[1] for f in k['files']) < '2026-12-14' for k in K),
   'segment footing list is closed: 6 sets in 18 forecaster files, all filed before 2026-12-14')
print(f'test_tolerance_check: {n} checks ok')
