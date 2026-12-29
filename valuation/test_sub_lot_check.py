"""sub_lot_check refuses a due rung or today trade under one lot (the NVDA 12-02 case: AI cap cut a 9 sh rung to 1 sh with a
2 sh lot); a sell of every share left passes. python3 test_sub_lot_check.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sub_lot_check import problems

lot = lambda n: dict(lot=n)
nvda = dict(held=12, lot=lot(2), add=[dict(price=151.5, shares=1, total_after=13, due_now=True, lot_at_price=lot(2))], trim=[],
            today=dict(action='add', trade_shares=1))
assert len(problems(dict(names=dict(NVDA=nvda)))) == 2                                    # rung and today trade refused
t = dict(held=72, lot=lot(7), add=[dict(price=22.77, shares=3, total_after=75, due_now=True, lot_at_price=lot(7))], trim=[], today=dict(action='hold', trade_shares=0))
assert len(problems(dict(names=dict(T=t)))) == 1                                          # vol-target buy-back under a lot
ok = dict(held=3, lot=lot(5), trim=[dict(price=10, shares=3, total_after=0, due_now=True)], add=[dict(price=9, shares=1, total_after=4, due_now=False)],
          today=dict(action='trim', trade_shares=-3))
assert problems(dict(names=dict(X=ok))) == []                                             # sell-all and not-due rungs pass
big = dict(held=10, lot=lot(2), add=[dict(price=5, shares=2, total_after=12, due_now=True)], trim=[], today=dict(action='add', trade_shares=2))
assert problems(dict(names=dict(Y=big))) == []                                            # one full lot passes
print('ok')
