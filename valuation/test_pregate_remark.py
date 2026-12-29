"""RULES 16 (2026-12-03, AMZN 12-02 used all three gate rounds): pregate_diff refuses (1) prose that still quotes a leg's or
stake's booked figure after the nightly re-mark moved it (multiple_remark.py remark / stake_marks.py mark), and (2) a copy of a
figure that a text edit replaced in one line but left in another. Scratch run folder.
python3 test_pregate_remark.py"""
import json, os, sys, tempfile
T = tempfile.mkdtemp(); os.environ['VAL_RUN_ROOT'] = f'{T}/runs'
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pregate_diff as P
F = 0
def ok(c, m):
    global F; print(('ok   ' if c else 'FAIL ') + m); F += 0 if c else 1

os.makedirs(f'{T}/runs/B/XYZ'); os.makedirs(f'{T}/runs/U/XYZ/gate')
RI = dict(horizon_multiples=[dict(metric='P/E', value=23.847236, peer_basis='k-rule exit 22.83x x 0.9964 = 22.75x.',
                                  remark=dict(booked_value=22.75, value=23.847236, date='2026-12-01', by='multiple_remark.py'))],
          adjustments=[dict(name='Leo add-back', value=45667.4569, note='$2.5B x 0.766 x 22.75 = +$43,566.2M.',
                            remark=dict(booked_value=43566.2, value=45667.4569, by='multiple_remark.py', coupled=True)),
                       dict(name='Stake X', value=1300.0, note='Stake X after tax $1,190.0M at the 11-23 close.',
                            mark=dict(booked_value=1190.0, value=1300.0, by='stake_marks.py', date='2026-12-01'))],
          inputs_detail=[dict(input='P/E multiple', value='23.85', derivation='Exit P/E 23.85x (re-marked 12-01).')])
S = dict(fair_value=dict(value=300.0, reason='Target $300.00.'), summary='Booked on P/E 22.75x.', model=dict(reconciled_inputs=RI))
json.dump(S, open(f'{T}/runs/B/XYZ/supervisor.json', 'w')); json.dump(S, open(f'{T}/runs/U/XYZ/supervisor.json', 'w'))
json.dump(dict(base='B'), open(f'{T}/runs/U/XYZ/update.json', 'w'))

m = {x['path']: x['old'] for x in P.remark_moves(S)}
ok(m.get('model.reconciled_inputs.horizon_multiples[metric=P/E ].value') == 22.75, f'remark_moves: leg booked 22.75 -> now 23.85 ({m})')
ok(m.get('model.reconciled_inputs.adjustments[name=Leo add-back].value') == 43566.2, 'remark_moves: coupled item booked value')
ok(m.get('model.reconciled_inputs.adjustments[name=Stake X].value') == 1190.0, 'remark_moves: stake_marks mark.booked_value')
d, op = P.open_hits('U', 'XYZ', drop=False); figs = sorted(h['figure'] for h in op)
ok(figs.count('22.75x') == 1, f'stale 22.75x refused in its own row (peer_basis) only; the summary writes model figures as tokens ({figs})')  # 2026-12-16 'be general'
ok('$43,566.2M' in figs and '$1,190.0M' in figs, 'stale coupled item and stake figures refused')
ok('23.85x' not in figs, 'the current figure is not flagged')
try: P.main(['U', 'XYZ', '--no-drop']); rc = 0
except SystemExit as e: rc = e.code
ok(rc == 1, 'pregate_diff exits 1 (gate refuses) while re-marked figures stand in the prose')
ok(not any('remark' in h['path'] for h in op), 'remark blocks themselves are not prose Kilian sees')

# (2) copies of a replaced figure: no re-mark involved. Gate round 1 saw "capex $733B" in two lines; the fix edited one only.
T2 = dict(summary='Big-4 capex $733B in 2027.', key_drivers=['Capex $733B underpins AWS.'], fair_value=dict(value=1.0, reason='x'),
          model=dict(reconciled_inputs=dict(inputs_detail=[dict(input='capex', value='780', derivation='Big-4 capex $733B (src 4 lists it).')])))
os.makedirs(f'{T}/runs/U2/ABC/gate'); json.dump(T2, open(f'{T}/runs/U2/ABC/gate/supervisor_r1.json', 'w'))
T3 = json.loads(json.dumps(T2)); T3['summary'] = 'Big-4 capex $780B in 2027.'
json.dump(T3, open(f'{T}/runs/U2/ABC/supervisor.json', 'w')); json.dump(dict(), open(f'{T}/runs/U2/ABC/update.json', 'w'))
d, op = P.open_hits('U2', 'ABC', drop=False)
cp = [h for h in op if h['kind'] == 'copy']
ok(not cp, f'a copy in another row is not compared (2026-12-16: same row only; elsewhere a token) ({[(h["path"], h["figure"]) for h in op]})')
ok(not any(h['path'].startswith('model.reconciled_inputs.inputs_detail') for h in cp), 'a sourced line (src N) is not a copy')
T3['key_drivers'] = ['Capex $780B underpins AWS.']; json.dump(T3, open(f'{T}/runs/U2/ABC/supervisor.json', 'w'))
ok(not P.open_hits('U2', 'ABC', drop=False)[1], 'every copy fixed: passes')
print('test_pregate_remark:', 'ok' if not F else f'{F} FAILED'); sys.exit(1 if F else 0)
