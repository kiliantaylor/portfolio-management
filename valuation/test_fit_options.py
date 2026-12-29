"""Tests for fit_options.py (the one way to build a fall-through, Kilian 2026-12-15)."""
from fractions import Fraction as Fr

import fit_options as FO


def test_slope_through_origin():
    f = FO.slope([('a', 1, -100, -80), ('b', 2, -200, -170)])
    assert f['n'] == 2 and f['value'] == (100 * 80 + 200 * 170) / (100 ** 2 + 200 ** 2)


def test_regimes_split_by_sign():
    F = FO.regimes([('a', 1, -100, -80), ('b', 2, 50, 30), ('c', 3, -40, -30), ('d', 4, 20, 10)])
    assert F['decline']['n'] == 2 and F['rise']['n'] == 2


def test_yoy_annual_year_total_and_no_sawtooth():
    rev = [Fr(x) for x in [100, 130, 100, 100, 100, 130, 100, 100] + [90, 90, 90, 90]]   # base year 2 has a Q2 spike
    oi = [Fr(x) for x in [20, 30, 20, 20, 20, 30, 20, 20]]
    o = FO.yoy_annual(rev, oi, 8, 12, Fr(8, 10), Fr(6, 10))                 # exact fractions: compared with ==, RULES 54
    assert sum(o[8:12]) == (90 + Fr(8, 10) * (360 - 430))          # year total = year before + rate x y/y change
    assert o[8] == o[9] == o[10] == o[11]                                 # equal revenue quarters, equal income: no carried spike


def test_estimate_uses_regime_rates():
    pairs = [('a', 1, Fr(-100), Fr(-80)), ('b', 2, Fr(-200), Fr(-170)), ('c', 3, Fr(100), Fr(60)), ('d', 4, Fr(50), Fr(35))]
    rev = [Fr(100)] * 8 + [Fr(90)] * 4; oi = [Fr(20)] * 8
    E = FO.estimate(pairs, rev, oi, 8, 12)
    d = E['fits']['decline']['value']
    assert sum(E['paths']['est'][8:12]) == 80 + d * (360 - 400)
