"""python3 test_shared_markets.py: shared market figures refuse a consumer on another number (row, quarters, declared, text), pass the
shared figure exactly (no tolerance), and the commit check refuses only a changed market figure."""
import json, os, tempfile
import shared_markets as sm

T = tempfile.mkdtemp(); sm.RUNS = os.path.join(T, 'runs'); sm.REG = os.path.join(T, 'reg.json')
json.dump(dict(markets=dict(
    opt=dict(label='optics', measure='level', dp=2, values={'CY2026': 36.3, 'CY2027': 54.45, 'CY2028': 65.0023}, detect='LightCounting',
             consumers=dict(CO=dict(kind='constant', row='mkt', field='quarters', holds='level', scale=1000),
                            CR=dict(kind='driver', row='tam', field='years', map={'FY2027': 'CY2026', 'FY2028': 'CY2027', 'FY2029': 'CY2028'}),
                            AV=dict(kind='declared', uses=['orev'], compare='growth', labels=['CY2027', 'CY2028']))),
    pc=dict(label='pc', measure='growth', values={'CY2027': -0.103, 'CY2028': 0.031},
            consumers=dict(IN=dict(kind='declared', uses=['ccpg'], holds='growth', labels=['CY2028']))))), open(sm.REG, 'w'))


def mk(U, s, ri):
    d = os.path.join(sm.RUNS, U, s); os.makedirs(d, exist_ok=True)
    json.dump(dict(model=dict(reconciled_inputs=ri)), open(os.path.join(d, 'supervisor.json'), 'w'))
    return json.dumps(dict(model=dict(reconciled_inputs=ri)))


Y = [dict(label='FY2027'), dict(label='FY2028'), dict(label='FY2029')]
mk('u1', 'CR', dict(years=Y, drivers=[dict(id='tam', years=[36.3, 54.45, 64.7955])]))
p = sm.problems('u1', 'CR'); assert p and 'CY2028 64.80' in p[0] and '65.00' in p[0], p  # CRDO's +19% read vs the shared 77 / 64.5
mk('u2', 'CR', dict(years=Y, drivers=[dict(id='tam', years=[36.3, 54.45, 65.0023])]))
assert sm.problems('u2', 'CR') == []
mk('u3', 'CR', dict(years=Y, drivers=[dict(id='tam', years=[36.3, 54.45, 65.006])]))
assert sm.problems('u3', 'CR'), 'no tolerance: 65.01 is not 65.00'
mk('u4', 'CR', dict(years=Y, drivers=[]))
assert 'no driver row' in sm.problems('u4', 'CR')[0]

ends = ['2026-03-31', '2026-06-30', '2026-09-30', '2026-12-31', '2027-03-31', '2027-06-30', '2027-09-30', '2027-12-31']
mk('u1', 'CO', dict(quarters=dict(ends=ends), driver_build=dict(quarters=dict(constants=dict(mkt=[6821.1, 8307.3, 9839.0, 11332.6, 11782.4, 13039.4, 14250.0, 15378.2])))))
assert sm.problems('u1', 'CO') == []
mk('u2', 'CO', dict(quarters=dict(ends=[e[:8] + '01' for e in ends]), driver_build=dict(quarters=dict(constants=dict(mkt=[1] * 8)))))
assert 'not calendar quarters' in sm.problems('u2', 'CO')[0]

mk('u1', 'AV', dict(drivers=[dict(id='orev', derivation='grown +76% FY27, +62% / +48% FY28-29')]))
p = sm.problems('u1', 'AV'); assert p and '+50.00%' in p[0] and 'CY2027' in p[0], p  # AVGO's upside path
mk('u2', 'AV', dict(drivers=[dict(id='orev', derivation='market +50% FY27 then +19.38% FY28')]))
assert sm.problems('u2', 'AV') == []  # text fallback, no declaration
mk('u3', 'AV', dict(drivers=[dict(id='orev', derivation='+50% +19.38%')], shared_markets=dict(opt=dict(values={'CY2026': 36.3, 'CY2027': 54.45, 'CY2028': 64.7955}))))
assert sm.problems('u3', 'AV'), 'a declaration is held to the shared number even when the text matches'

mk('u1', 'IN', dict(drivers=[dict(id='ccpg', derivation="IDC 2027 -3.1%, 2028 units +2.0%")]))
assert sm.problems('u1', 'IN'), "'-3.1%' must not pass for +3.1%"
mk('u2', 'IN', dict(drivers=[dict(id='ccpg', derivation="IDC 2028 units +3.1%")]))
assert sm.problems('u2', 'IN') == []

mk('u9', 'ZZ', dict(drivers=[dict(id='x', source='LightCounting base case')]))
assert sm.unregistered('u9', 'ZZ') and sm.problems('u9', 'ZZ') == []

# commit: a changed market figure off the registry is refused; an unchanged old mismatch (nightly re-mark) is not
old = json.dumps(dict(model=dict(reconciled_inputs=dict(years=Y, drivers=[dict(id='tam', years=[36.3, 54.45, 64.7955])]))))
same_bad = json.dumps(dict(model=dict(reconciled_inputs=dict(years=Y, horizon=1, drivers=[dict(id='tam', years=[36.3, 54.45, 64.7955])]))))
new_bad = json.dumps(dict(model=dict(reconciled_inputs=dict(years=Y, drivers=[dict(id='tam', years=[36.3, 60.0, 70.0])]))))
good = json.dumps(dict(model=dict(reconciled_inputs=dict(years=Y, drivers=[dict(id='tam', years=[36.3, 54.45, 65.0023])]))))
ch = [('M', 'valuation/runs/u1/CR/supervisor.json')]
assert sm.commit_problems(ch, lambda p: same_bad, lambda p: old) == []
assert sm.commit_problems(ch, lambda p: new_bad, lambda p: old)
assert sm.commit_problems(ch, lambda p: good, lambda p: old) == []
assert sm.commit_problems([('A', 'valuation/runs/u1/CR/supervisor.json')], lambda p: old, lambda p: '')  # a new set off the registry
assert sm.commit_problems([('M', 'valuation/runs/u1/NVDA/result.json')], lambda p: new_bad, lambda p: old) == []
assert 'Shared market figures' in sm.brief('CR') and sm.brief('NOPE') == ''
print('test_shared_markets: ok')
