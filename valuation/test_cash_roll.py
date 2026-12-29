"""model_engine's cash roll to the target date (2026-12-29): a filed quarter keeps the payouts it made and the forecast quarters share only the
rest of the year; the set's own net interest, deferred tax and other cash lines are in the roll, unless its net debt row already holds them;
a partly filed year with no payouts stated by quarter is flagged. python3 test_cash_roll.py"""
import copy, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_engine as me

ENDS = ['2025-12-31', '2026-03-31', '2026-06-30', '2026-09-30', '2026-12-31', '2027-03-31', '2027-06-30', '2027-09-30', '2027-12-31', '2028-03-31', '2028-06-30', '2028-09-30', '2028-12-31']
def rows(paid=None, **line):
    out = []
    for i, e in enumerate(ENDS[1:]):
        x = dict(label=f'Q{i % 4 + 1} FY{2026 + i // 4}', end=e, actual=i < 3, revenue=100.0, ebit=20.0, segments={}, interest=0.0, other_income=0.0, **line)
        if paid and i < 3: x.update({k: v[i] for k, v in paid.items()})
        out.append(x)
    return dict(rows=out, start=ENDS[0])
def mi(paid=None, bal=None, year=None, **line):
    y = [dict(label=f'FY{2026 + i}', revenue_growth=0.0, ebit_margin=0.2, tax_rate=0.25, shareholder_returns=40.0, **(year or {})) for i in range(3)]
    return dict(base=dict(fy_end=ENDS[0], revenue=400.0), years=y, _quarters=rows(paid, **line), balance=dict(as_of='2026-09-30', net_debt=100.0, interest_rate=0.04, **(bal or {})), shares=dict(diluted_now=10.0, annual_change=0.0),
                horizon_multiples=[dict(metric='EV/EBITDA', value=10.0, weight=1.0)])
nd = lambda m, H='2026-12-31': me.value(m, '2026-09-30', horizon=H)['net_debt_H']
near = lambda a, b: a == b

Q = lambda m: [round(q['returns'], 9) for q in me.quarter_rows(m, me.project(m))]
assert Q(mi())[:4] == [10.0] * 4                                                     # nothing stated: spread by revenue, as before
assert Q(mi(dict(shareholder_returns=[12.0, 15.0, 9.0])))[:5] == [12.0, 15.0, 9.0, 4.0, 10.0]  # filed 36 of 40: only 4 left for Q4, next year untouched
assert Q(mi(dict(other_uses=[0.0, 0.0, 0.0]), year=dict(other_uses=8.0)))[:4] == [10.0, 10.0, 10.0, 18.0]  # the two parts are kept apart
assert near(nd(mi()) - nd(mi(dict(shareholder_returns=[12.0, 15.0, 9.0]))), 6.0)     # and the double charge leaves net debt

b = nd(mi())                                                                         # own lines at zero: the flat rate is not used on top
m = mi(); [q.update(interest=8.0) for q in m['_quarters']['rows']]; assert near(nd(m) - b, 6.0)          # 8 of interest less 25% tax
m = mi(); [q.update(other_income=8.0) for q in m['_quarters']['rows']]; assert near(b - nd(m), 6.0)      # income on cash comes in
m = mi(cash_tax=2.0); assert near(b - nd(m), 3.0)                                    # book tax 5, paid 2
m = mi(cash_tax=5.0, fcf_other=-7.0); assert near(nd(m) - b, 7.0)                    # other cash items
m = mi(bal=dict(net_debt_holds_interest=True)); [q.update(interest=8.0) for q in m['_quarters']['rows']]
old = mi(); [[q.pop(k) for k in ('interest', 'other_income')] for q in old['_quarters']['rows']]; assert near(nd(m), nd(old))  # held in the row: the old flat rate, nothing twice

# working capital (2026-12-29): 20% of a rise from 300 to 400 is 20 for the year
W = lambda paid=None, z=None: (lambda m: (m['base'].update(revenue=300.0), [y.update(nwc_pct_incr_rev=0.2, revenue_growth=g) for y, g in zip(m['years'], (1 / 3, 0.0, 0.0))], z and m['_quarters'].update(nwc_season=z), m)[-1])(mi(paid))
N = lambda m: [round(q['dnwc'], 9) for q in me.quarter_rows(m, me.project(m))]
assert N(W())[:5] == [5.0, 5.0, 5.0, 5.0, 0.0]                                       # nothing stated: spread by revenue, as before
assert N(W(dict(nwc_change=[10.0, 12.0, 14.0])))[:5] == [10.0, 12.0, 14.0, -16.0, 0.0]  # filed 36 of 20: Q4 gives 16 back
assert N(W(dict(nwc_change=[10.0, 12.0, 14.0]), [0.02, 0.01, 0.01, -0.04]))[:8] == [10.0, 12.0, 14.0, -16.0, 8.0, 4.0, 4.0, -16.0]  # the season is built up again next year
assert near(round(nd(W()) - nd(W(dict(nwc_change=[10.0, 12.0, 14.0]))), 9), 21.0)    # and it reaches net debt

F = lambda rep, **k: me.unpaid_flags(dict(quarters=dict(labels=[f'Q{i} FY2025' for i in range(1, 5)] + [q['label'] for q in rows()['rows']], actual=7), years=mi(**k)['years'], balance={}, driver_build=dict(quarters=dict(reported=rep))))
L = ['Q1 FY2026', 'Q2 FY2026', 'Q3 FY2026']
assert any('Q1 FY2026, Q2 FY2026, Q3 FY2026' in x for x in F({}))
assert F({l: dict(shareholder_returns=9.0) for l in L}) == []
assert any('below' in x for x in F({l: dict(shareholder_returns=20.0) for l in L}))
print('test_cash_roll: ok')
