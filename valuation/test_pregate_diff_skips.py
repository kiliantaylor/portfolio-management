"""pregate_diff.py skips (2026-11-30): decided-card text and clear unit clashes are not old figures; everything else still is.
Run: python3 test_pregate_diff_skips.py"""
import json, os, sys, tempfile
T = tempfile.mkdtemp(); os.environ['VAL_RUN_ROOT'] = f'{T}/runs'
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pregate_diff as P
fails = 0
def check(name, got, want):
    global fails
    if got != want: fails += 1; print('FAIL', name, repr(got), repr(want))

os.makedirs(f'{T}/runs/B/XYZ'); os.makedirs(f'{T}/runs/U/XYZ')
card = lambda item, status, text: dict(item=item, status=status, question=text, options=[dict(label='a', reasoning=text)])
base = dict(fair_value=dict(value=136.54, reason='Target $136.54.'),
            model=dict(reconciled_inputs=dict(terminal=dict(exit_ev_ebitda=10.5), balance=dict(net_debt=20478.5), inputs_detail=[])),
            judgment_calls_for_kilian=[card('a', 'decided 2026-11-18', 'x'), card('b', None, 'x')], key_drivers=['k'])
cur = json.loads(json.dumps(base))
cur['fair_value'].update(value=150.12, reason='Target $150.12.')
cur['model']['reconciled_inputs']['terminal']['exit_ev_ebitda'] = 11.2
cur['model']['reconciled_inputs']['balance']['net_debt'] = 21507.0
cur['judgment_calls_for_kilian'] = [card('a', 'decided 2026-11-18', 'You answered on net debt 20,478.5 and $136.54.'),
                                    card('b', None, 'Net debt 20,478.5 still here.')]
cur['key_drivers'] = ['Pay rises 10.5% a year (opex).', 'Exit multiple 10.5x on EBITDA.', 'Exit multiple 10.5 on EBITDA.',
                      'The target was set at 136.54 dollars a share (target).', 'Site of 136.54 MW (target capacity).',
                      'A $136.54B program (target).']
json.dump(base, open(f'{T}/runs/B/XYZ/supervisor.json', 'w')); json.dump(cur, open(f'{T}/runs/U/XYZ/supervisor.json', 'w'))
json.dump(dict(base='B'), open(f'{T}/runs/U/XYZ/update.json', 'w'))
d, op = P.open_hits('U', 'XYZ', drop=False)
got = sorted((h['path'], h['figure']) for h in op)
check('open card not compared outside its row (2026-12-16)', ('judgment_calls_for_kilian[item=b].question', '20,478.5') in got, False)
check('decided card not flagged', any('item=a' in p for p, _ in got), False)
check('percent vs a multiple skipped', ('key_drivers[0]', '10.5%') in got, False)
check('multiple written as x not compared outside its row (2026-12-16)', ('key_drivers[1]', '10.5x') in got, False)
check('bare number not compared outside its row (2026-12-16)', ('key_drivers[2]', '10.5') in got, False)
check('per-share target as bare number not compared outside its row (2026-12-16)', ('key_drivers[3]', '136.54') in got, False)
check('capacity (MW) vs a target skipped', ('key_drivers[4]', '136.54') in got, False)
check('$B total vs a per-share target skipped', any(p == 'key_drivers[5]' for p, _ in got), False)
check('skips counted', d['skipped']['decided_card_texts'] >= 1 and d['skipped']['unit'] >= 3, True)
print('ok' if not fails else f'{fails} failed'); sys.exit(1 if fails else 0)
