"""RULES 3: rules_check.check refuses a new-name buy without a driver model, and without its pitch memo + the memo's doc.
Runs rules_check's own gate code on a scratch folder; the book, prints, holds, lint and AI cap are stubbed to neutral.
python3 test_rules_check.py"""
import json, os, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import rules_check as rc

D, R, S = '2026-12-01', '2026-11-28', 'ZZZ'
HAS_MODEL = {'v': False}


def stub(name, **kw):
    m = types.ModuleType(name); m.__dict__.update(kw); sys.modules[name] = m


stub('book', load=lambda: {'positions': []})
stub('regt', sellable_from=lambda *a: None, reason=lambda u: '')
stub('last_print', last_all=lambda D, s: {x: '2026-11-01' for x in s}, driver_model=lambda s, ra: HAS_MODEL['v'])
stub('staged_dates', next_session=lambda D: D)
stub('tape_hold', active=lambda d: {})
stub('forecast_lint', round_fail=lambda *a, **k: [])
stub('consensus_gap', round_fail=lambda *a, **k: [])
stub('universe', reason=lambda s: None)
stub('ai_cap', load=lambda: {'cap': 1.0}, read=lambda D: {'members': {S: None}}, members=lambda *a: {}, share=lambda a, m: (0, 0, 0.0))
stub('shared_drivers', check=lambda D: [], specs=lambda: {'x': {'as_of': '9999'}})


def setup():
    T = tempfile.mkdtemp(); rc.HERE = T
    os.makedirs(f'{T}/runs/{D}/{S}'); os.makedirs(f'{T}/data')
    json.dump({'research_as_of': R, 'decider': {'marginal': {'add': [{'now': True, 'shares': 10}]}}}, open(f'{T}/runs/{D}/{S}/review.json', 'w'))
    return T


rules = lambda: [v['rule'] for v in rc.check(D)]

T = setup()
assert 'no-buy-without-driver-model' in rules(), rules()                 # no driver model: refused
HAS_MODEL['v'] = True
assert 'no-buy-without-memo' in rules(), rules()                         # model, no memo: refused
os.makedirs(f'{T}/runs/{R}/{S}'); open(f'{T}/runs/{R}/{S}/memo.json', 'w').write('{}')
assert 'no-buy-without-memo' in rules(), rules()                         # memo without its doc: refused
json.dump({R: {S: 'doc-id'}}, open(f'{T}/data/memo_gdocs.json', 'w'))
assert rules() == [], rules()                                            # model + memo + doc: passes
json.dump({'2026-11-01': {S: 'doc-id'}}, open(f'{T}/data/memo_gdocs.json', 'w'))
assert 'no-buy-without-memo' in rules()                                  # doc filed for another round: refused
print('test_rules_check: ok')
