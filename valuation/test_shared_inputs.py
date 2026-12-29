"""python3 test_shared_inputs.py: owner publish, consumer take (declared and by text), stale, brief, on a temp registry and runs."""
import json, os, tempfile
import shared_inputs as si

T = tempfile.mkdtemp(); si.RUNS = os.path.join(T, 'runs'); si.REG = os.path.join(T, 'reg.json')


def mk(U, s, drivers, extra=None):
    d = os.path.join(si.RUNS, U, s); os.makedirs(d, exist_ok=True)
    ri = dict(drivers=drivers, **(extra or {}))
    json.dump(dict(model=dict(reconciled_inputs=ri)), open(os.path.join(d, 'supervisor.json'), 'w'))


old = {'CY2026': 750.7, 'CY2027': 1013.88, 'CY2028': 1359.36}
json.dump(dict(entries=dict(hs_capex=dict(id='hs_capex', owner='NVDA', row='hs_capex', field='years', labels=list(old), values=old,
     round='2026-11-09', consumers=dict(CRDO=dict(rows=['copper_tam'], taken_values=old, taken_round='2026-11-09'),
                                        COHR=dict(rows=['mkt'], taken_values=old, taken_round='2026-11-09'))))), open(si.REG, 'w'))
mk('2026-11-17', 'NVDA', [dict(id='hs_capex', years=[750.6998, 1009.450128, 1305.264852])])
f = si.publish('2026-11-17', 'NVDA')
assert f and 'CRDO, COHR' in f[0], f
assert si.load()['entries']['hs_capex']['values']['CY2027'] == 1009.45
assert sorted(x['symbol'] for x in si.stale()) == ['COHR', 'CRDO']
assert 'OLDER' in si.brief('CRDO') and si.brief('AVGO') == ''
assert si.publish('2026-11-17', 'NVDA') == []  # same path: nothing new
mk('2026-11-23', 'CRDO', [dict(id='copper_tam', derivation='Big-4 capex 1,009.45 (CY2027) / 1,305.26 (CY2028), CY2026 750.70')])
assert si.take('2026-11-23', 'CRDO') == []
mk('2026-11-23', 'COHR', [dict(id='mkt', derivation='capex 1,080 -> 1,330')])
assert si.take('2026-11-23', 'COHR')  # older path: a flag line
mk('2026-11-24', 'COHR', [dict(id='mkt')], dict(shared_inputs=dict(hs_capex=dict(owner='NVDA', round='2026-11-17'))))
assert si.take('2026-11-24', 'COHR') == []  # declared
assert si.stale() == []
mk('2026-11-20', 'NVDA', [dict(id='gm', years=[0.7])])
assert 'no row' in si.publish('2026-11-20', 'NVDA')[0]
print('test_shared_inputs: ok')

# one company, one number (RULES 54, 2026-12-15): a tied company's part of the owner's row must equal its own model, compared ==
R = si.shared_json.load(si.REG, depth=4); R['entries']['hs_capex'].update(tied={'Meta': 'META'}, tied_labels=['CY2027', 'CY2028']); si.shared_json.save(R)
own = {'CY2027': 241.3, 'CY2028': 250.0}
si.own_values = lambda s, labels, D=None: ('2026-11-24', dict(own))
mk('2026-12-04', 'NVDA', [dict(id='hs_capex', years=[750.7, 1058.35, 1315.96],
                               components=dict(Meta=dict(symbol='META', round='2026-11-24', values={'CY2027': 227.7116, 'CY2028': 227.7116})))])
assert si.tie_problems('2026-12-04', 'NVDA') and 'one company, one number' in si.tie_problems('2026-12-04', 'NVDA')[0]
mk('2026-12-05', 'NVDA', [dict(id='hs_capex', years=[750.7, 1072.0, 1338.3], components=dict(Meta=dict(symbol='META', round='2026-11-24', values=dict(own))))])
assert si.tie_problems('2026-12-05', 'NVDA') == []
own['CY2028'] = 250.0000001  # the company's model moved: refused with no tolerance, and the owner is asked for an update
assert si.tie_problems('2026-12-05', 'NVDA')
R = si.shared_json.load(si.REG, depth=4); R['entries']['hs_capex']['round'] = '2026-12-05'; si.shared_json.save(R)
ts = si.tie_stale(); assert [x['symbol'] for x in ts] == ['NVDA'] and ts[0]['requested_for'] is None
si.mark_requested('hs_capex', 'NVDA', ts[0]['round']); assert si.tie_stale()[0]['requested_for'] == ts[0]['round']
print('test_shared_inputs tie OK')

# replaced path values still quoted as current (2026-12-16, NVDA 12-04 "+22.7% on the booked 997.16" after the path moved)
R = si.shared_json.load(si.REG, depth=4); e = R['entries']['hs_capex']
e['history'] = [dict(round='2026-12-04', values={'CY2026': 750.7, 'CY2027': 997.16, 'CY2028': 1275.19})]
e['values'] = {'CY2026': 750.7, 'CY2027': 1067.46, 'CY2028': 1246.19}; si.shared_json.save(R)
d = os.path.join(si.RUNS, '2026-12-16', 'NVDA'); os.makedirs(d, exist_ok=True)
json.dump(dict(thesis_triggers=[dict(check='guides against hs_capex CY2027 997.16')],
               judgment_alternatives=[dict(alternatives=[dict(build='The booking before 2026-12-14: CY2027 997.16, CY2028 1,275.19'),
                                                         dict(build='was 997.16, now 1,067.46'), dict(build='CY2027 1997.16 elsewhere')])],
               source_trace=[dict(figure='997.16')], judgment_calls_for_kilian=[dict(answered=True, context='997.16')]),
          open(os.path.join(d, 'supervisor.json'), 'w'))
h = si.stale_text('2026-12-16', 'NVDA')
assert [(x[1], x[2]) for x in h] == [('997.16', 'thesis_triggers[0].check')], h  # history, current-value and answered texts pass
assert si.stale_text('2026-12-16', 'AVGO') == []
print('test_shared_inputs stale_text: ok')
