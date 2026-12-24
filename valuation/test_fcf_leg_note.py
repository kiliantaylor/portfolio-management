"""Tech FCF-leg note (data/fcf_leg_policy.json) fires only on P/E-led sets in scope: an EV/sales-led name with a minor P/E leg
(SNOW 2026-12-02: EV/sales 0.8, P/E 0.2) gets no note; a P/E-led name off the 40% split still does. python3 test_fcf_leg_note.py"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import model_engine as me
n = 0
def ok(c, m):
    global n
    assert c, m; n += 1; print('ok ', m)
sec = json.load(open(os.path.join(HERE, 'data', 'sectors.json')))
sym = 'SNOW' if sec.get('SNOW') == 'Information Technology' else next(s for s, v in sec.items() if v == 'Information Technology')
r = dict(base=dict(rows=[dict(revenue=100.0, fcff=20.0), dict(revenue=120.0, fcff=26.0)]))
hm = lambda *w: dict(horizon_multiples=[dict(metric=m, weight=x) for m, x in w])
ok(me.fcf_leg_note(hm(('EV/sales', 0.8), ('P/E', 0.2), ('FCF yield', 0.0)), sym, r) is None, 'EV/sales-led set with a minor P/E leg: no FCF LEG note')
ok(me.fcf_leg_note(hm(('EV/sales', 0.5), ('P/E', 0.3), ('FCF yield', 0.2)), sym, r) is None, 'P/E + FCF tied with EV/sales: not P/E-led, no note')
ok(me.fcf_leg_note(hm(('P/E', 1.0)), sym, r) is not None, 'P/E-led set without the FCF leg still gets the note')
ok(me.fcf_leg_note(hm(('P/E', 0.6), ('EV/FCF', 0.4)), sym, r) is None, 'P/E-led set on the 60/40 split: no note')
ok('EV/FCF' in (me.fcf_leg_note(hm(('P/E', 0.6), ('FCF yield', 0.4)), sym, r) or ''), 'the leg on price over cash flow, not EV/FCF as approved: note')
ok(me.fcf_leg_note(hm(('P/E', 0.48), ('EV/EBITDA', 0.2), ('EV/FCF', 0.32)), sym, r) is None, 'P/E-led with a minor EV/EBITDA leg on the split: no note')
ok(me.fcf_leg_note(hm(('P/E', 0.7), ('EV/EBITDA', 0.3)), sym, r) is not None, 'P/E-led with a minor EV/EBITDA leg, no FCF leg: note')
print(f'{n} passed')
