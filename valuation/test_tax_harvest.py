"""Tests for tax_harvest.py (tax-loss harvest (tax_harvest.py) tax-loss harvest by swap).  python3 test_tax_harvest.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tax_harvest as th

CFG = {'tax': {'account': 'taxable', 'ignore_taxes': False, 'harvest': {'on': True, 'lead_days': 7, 'wash_days': 30}}}
OFF = {'tax': {'account': 'taxable', 'ignore_taxes': False, 'harvest': {'on': False, 'lead_days': 7, 'wash_days': 30}}}


def pos(sym, lots, price):
    n = sum(l['shares'] for l in lots)
    return dict(symbol=sym, shares=n, cost_basis=sum(l['shares'] * l['price'] for l in lots), price=price,
                lots=[dict(l, hold_from=l.get('hold_from', l['date'])) for l in lots])


def test_harvest_day():
    # one-year date 2027-10-01 (Fri); 7 days before = 2027-09-24 (Fri, a session)
    assert th.one_year('2026-10-01').isoformat() == '2027-10-01'
    assert th.harvest_day('2026-10-01', 7).isoformat() == '2027-09-24'
    # 2026-09-14 lot: one-year 2027-09-14, minus 7 = 2027-09-07 (Tue; Mon 09-06 is Labor Day) -> 09-07
    assert th.harvest_day('2026-09-14', 7).isoformat() == '2027-09-07'
    # minus 7 lands on a Sunday -> the Friday before
    assert th.harvest_day('2026-10-10', 7).isoformat() == '2027-10-01'


def test_statuses():
    p = pos('X', [dict(date='2026-10-01', shares=10, price=100.0)], 90.0)
    assert th.schedule('2027-08-01', [p], cfg=CFG)['X']['status'] == 'later'
    assert th.schedule('2027-08-25', [p], cfg=CFG)['X']['status'] == 'pre'   # 30 days before 09-24
    assert th.schedule('2027-08-24', [p], cfg=CFG)['X']['status'] == 'later'
    assert th.schedule('2027-09-24', [p], cfg=CFG)['X']['status'] == 'due'
    assert th.schedule('2027-10-01', [p], cfg=CFG)['X']['status'] == 'due'   # last short-term day: still caught up
    assert th.schedule('2027-10-02', [p], cfg=CFG) == {}                      # long-term now: no harvest
    d = th.due('2027-09-24', [p], cfg=CFG)['X']
    assert d['shares'] == 10 and d['loss'] == -100.0 and d['below'] == 100.0
    assert 'tax-loss harvest (tax_harvest.py)' in d['why']


def test_gain_or_net_gain_no_harvest():
    assert th.schedule('2027-09-24', [pos('X', [dict(date='2026-10-01', shares=10, price=100.0)], 101.0)], cfg=CFG) == {}
    # the old lot is at a loss but the whole sale is a net gain (a cheap later lot): no harvest
    p = pos('X', [dict(date='2026-10-01', shares=1, price=100.0), dict(date='2027-03-01', shares=9, price=50.0)], 90.0)
    assert th.schedule('2027-09-24', [p], cfg=CFG) == {}


def test_washed_lot_uses_hold_from():
    # a washed replacement bought 2026-11-17 carries hold_from 2026-09-14: its harvest day follows hold_from
    p = pos('N', [dict(date='2026-11-17', hold_from='2026-09-14', shares=9, price=69.81)], 61.58)
    t = th.schedule('2027-09-07', [p], cfg=CFG)['N']
    assert t['status'] == 'due' and t['harvest_day'] == '2027-09-07'


def test_off():
    p = pos('X', [dict(date='2026-10-01', shares=10, price=100.0)], 90.0)
    assert th.schedule('2027-09-24', [p], cfg=OFF) == {} and th.blocks('2027-09-24', dict(positions=[p]), cfg=OFF) == {}


def test_blocks():
    p = pos('X', [dict(date='2026-10-01', shares=10, price=100.0)], 90.0)
    H = dict(positions=[p], realized=[])
    assert th.blocks('2027-08-20', H, cfg=CFG) == {}
    b = th.blocks('2027-08-24', H, cfg=CFG)  # the next session (08-25) is inside the pre-window
    assert b['X']['kind'] == 'pre'
    assert th.blocks('2027-09-24', H, cfg=CFG)['X']['kind'] == 'due'
    # after the sale: a harvest-window loss row blocks buys through sale + 30 days
    sold = dict(positions=[], realized=[dict(date='2027-09-24', symbol='X', shares=10, gain=-100.0, gain_before_wash=-100.0,
                                             long_term=False, hold_from='2026-10-01')])
    assert th.blocks('2027-10-24', sold, cfg=CFG)['X']['kind'] == 'post'
    assert th.blocks('2027-10-24', sold, cfg=CFG)['X']['until'] == '2027-10-24'
    assert th.blocks('2027-10-25', sold, cfg=CFG) == {}
    # an ordinary loss trim outside the harvest window is not a harvest (no block from this rule)
    trim = dict(positions=[], realized=[dict(date='2027-03-01', symbol='Y', shares=1, gain=-5.0, long_term=False, hold_from='2026-10-01')])
    assert th.blocks('2027-03-02', trim, cfg=CFG) == {}


if __name__ == '__main__':
    fails = 0
    for k, f in list(globals().items()):
        if k.startswith('test_'):
            try: f(); print('ok  ', k)
            except AssertionError as e: fails += 1; print('FAIL', k, e)
    sys.exit(1 if fails else 0)
