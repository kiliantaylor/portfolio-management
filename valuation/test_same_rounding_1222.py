"""A forecast quarter that repeats a past ratio is refused whatever rounding it is written in (Kilian 2026-12-21: "why? just keep
same rounding"). Run: python3 valuation/test_same_rounding_1222.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forecast_lint as F

L = [f'Q{q} FY{y}' for y in (2025, 2026, 2027) for q in (1, 2, 3, 4)]
H = [4801, 4950, 5071, 5002, 5287, 5512, 5703, 5611]  # Q1 FY2027 carried at the last actual y/y or a past q/q


def hits(f, **row):
    return [h['value'] for h in F.numeric_carry(dict(quarters=dict(labels=L, actual=len(H)), drivers=[dict(id='d', quarters=H + f, **row)]))]


exact = H[7] * H[4] / H[3]  # the past Q4 to Q1 step on the last actual
one, ten, hundred = round(exact), round(exact, -1), round(exact, -2)
assert len({one, ten, hundred}) == 3, 'the case must round differently at each unit'
rest = [6217, 6391, 6458]  # finer-written neighbours do not hide a coarse quarter
for v in (one, ten, hundred): assert hits([v] + rest), v
assert hits([float(ten)] + rest), 'a whole float'
assert not hits([ten - 10] + rest) and not hits([one + 7] + rest), 'a different figure'
for row in (dict(kilian_picked=dict(where='cmsg_x', quote='fix')), dict(calc='23720/4'), dict(derivation='a stated reason')):
    assert hits([ten] + rest, **row) and hits([one] + rest, **row), 'nothing in the row clears it'
assert "reported quarters' rounding" in F.numeric_carry(dict(quarters=dict(labels=L, actual=len(H)), drivers=[dict(id='d', quarters=H + [ten] + rest)]))[0]['why']
assert not hits([0] + rest), 'zero has no rounding'

# a figure whose last decimal rounded to zero: the file drops the zero, so it is read as coarser. One more digit from its build tells it from the repeat
P = [60.1034, 61.2207, 59.0481, 62.0075, 61.4406, 62.9951, 63.7158, 64.1112]; Y = 1.0790288; P[3] = 64.1112 / Y
past = P[6] * (P[7] / P[3])  # the third forecast quarter carried at the last actual y/y
def price(v): return F.numeric_carry(dict(quarters=dict(labels=L, actual=len(P)), drivers=[dict(id='p', quarters=P + [66.0912, 67.1138, v, 69.2217])]))
assert round(past, 5) == 68.75118 and not price(68.75103), 'its own figure, 68.7510 at four decimals'
for v in (68.75118, 68.7512, 68.751, 68.75): assert price(v), v
for x in (P[6] * P[7] / P[3], P[6] * (P[7] / P[3]), P[7] * (P[6] / P[3])): assert price(round(x, 5)), 'the repeat, whatever order it was worked out in'
assert 'further digits, rounded half-up' in price(68.751)[0]['why']
print('test_same_rounding_1222: ok')
