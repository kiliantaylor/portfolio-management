"""Tests for RULES.md 16-18 (Kilian 2026-11-20): pregate_diff.py, guards.bypasses. Run: python3 test_speed_rules.py"""
import json, os, sys, tempfile
T = tempfile.mkdtemp(); os.environ['VAL_RUN_ROOT'] = f'{T}/runs'; os.environ['VAL_SHEET_LINKS'] = f'{T}/links.json'
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pregate_diff as P, guards
fails = 0
def check(name, got, want):
    global fails
    if got != want: fails += 1; print('FAIL', name, repr(got), repr(want))

# ---- pregate_diff
os.makedirs(f'{T}/runs/B/XYZ'); os.makedirs(f'{T}/runs/U/XYZ')
# a typed figure is compared with the number in its own row only (general design, Kilian 2026-12-16), so each note sits in its number's row
base = dict(fair_value=dict(reason='Net debt 20,478.5 and minorities 1,488 give $136.54; tax at 20% on the excess.'),
            model=dict(reconciled_inputs=dict(balance=dict(net_debt=20478.5, minorities=1488), years=[dict(tax_rate=0.2)],
                                              inputs_detail=[dict(input='Net debt', value='20,478.5', derivation='stated 20,478.5'),
                                                             dict(input='Net debt, note', value=20478.5, derivation='Net debt 20,478.5 at the quarter end.'),
                                                             dict(input='Minorities', value=1488, derivation='Minorities 1,488 at book.'),
                                                             dict(input='Tax rate', value=0.2, derivation='Tax at 20% on the excess.')])),
            summary='DCF within 20% of the legs.', sources=[dict(id=55)])
cur = json.loads(json.dumps(base))
cur['model']['reconciled_inputs']['balance'].update(net_debt=21507.0, minorities=488)
cur['model']['reconciled_inputs']['years'][0]['tax_rate'] = 0.241
ID = cur['model']['reconciled_inputs']['inputs_detail']
ID[0].update(value='21,507', derivation='20,478.5 + 1,000 + 28.5 = 21,507')
ID[1]['value'], ID[2]['value'], ID[3]['value'] = 21507.0, 488, 0.241  # the numbers move, their notes stay as they were
json.dump(base, open(f'{T}/runs/B/XYZ/supervisor.json', 'w')); json.dump(cur, open(f'{T}/runs/U/XYZ/supervisor.json', 'w'))
json.dump(dict(base='B'), open(f'{T}/runs/U/XYZ/update.json', 'w'))
d, op = P.open_hits('U', 'XYZ')
figs = sorted(h['figure'] for h in op)
check('moved count', len(d['moved']), 7)
check('stale figures', figs, ['1,488', '20%', '20,478.5'])
check('before->after sentence not stale', any(h['path'].endswith('[input=Net debt].derivation') for h in op), False)
check('a figure outside its number\'s row not compared', any(h['path'] == 'fair_value.reason' for h in op), False)
check('unrelated 20% (no tax nearby) not stale', any(h['path'] == 'summary' for h in op), False)
P.explain('U', 'XYZ', [h['id'] for h in op if h['figure'] == '20%'], 'the old rate is quoted on purpose')
d, op = P.open_hits('U', 'XYZ'); check('explained drops out', sorted(h['figure'] for h in op), ['1,488', '20,478.5'])
ID[1]['derivation'], ID[2]['derivation'] = 'Net debt 21,507 at the quarter end.', 'Minorities 488 at book.'
json.dump(cur, open(f'{T}/runs/U/XYZ/supervisor.json', 'w'))
d, op = P.open_hits('U', 'XYZ'); check('fixed prose clean', op, [])

# ---- bypass list
guards.LOG = f'{T}/rule_overrides.jsonl'
guards.log('pregate-diff', 'r1', symbol='XYZ', update='U'); guards.log('sec-tagged-fetch', 'r2', symbol='XYZ', update=None, item='pref')
guards.log('pregate-diff', 'other', symbol='ABC', update='U'); guards.log('one-gate-round', 'n/a', symbol='XYZ', update='U')
check('bypass lines', [l.split(': ', 1)[1].split(' [')[0] for l in guards.bypass_lines('XYZ', 'U', '2000-01-01')], ['r1', 'r2'])
guards.log('eps-tieout', 'r3', symbol='XYZ', update='U')
guards.RECHECK['eps-tieout'] = lambda U, s: dict(ok=True, how='passes')
guards.clear('eps-tieout', 'XYZ', 'U')
check('cleared bypass drops out', [l.split(': ', 1)[1].split(' [')[0] for l in guards.bypass_lines('XYZ', 'U', '2000-01-01')], ['r1', 'r2'])
guards.RECHECK['eps-tieout'] = lambda U, s: sys.exit('REFUSED (eps-tieout)')
guards.log('eps-tieout', 'r4', symbol='XYZ', update='V')
try: guards.clear('eps-tieout', 'XYZ', 'V'); check('failing re-check refuses', 0, 1)
except SystemExit: pass
check('failing re-check keeps the bypass', 'r4' in ' '.join(guards.bypass_lines('XYZ', 'V')), True)
# sec-tagged-fetch: rows with no round (update null) are re-checked row by row and cleared; a failing row keeps them
guards.ROW_RECHECK['sec-tagged-fetch'] = lambda rows: dict(how=f'{len(rows)} row(s) untagged')
guards.clear('sec-tagged-fetch', 'XYZ', 'U')
check('null-round sec-tagged-fetch cleared', [l.split(': ', 1)[1].split(' [')[0] for l in guards.bypass_lines('XYZ', 'U', '2000-01-01')], ['r1'])
try: guards.clear('sec-tagged-fetch', 'XYZ', 'U'); check('nothing open to clear refuses', 0, 1)
except SystemExit: pass
guards.log('sec-tagged-fetch', 'r5', symbol='XYZ', update=None, item='interest expense')
guards.ROW_RECHECK['sec-tagged-fetch'] = lambda rows: sys.exit('REFUSED (bypass-clear): still tagged')
try: guards.clear('sec-tagged-fetch', 'XYZ', 'U'); check('tagged row refuses clear', 0, 1)
except SystemExit: pass
check('later bypass shows again', 'r5' in ' '.join(guards.bypass_lines('XYZ', 'U', '2000-01-01')), True)
print('ok' if not fails else f'{fails} failed'); sys.exit(1 if fails else 0)
