"""Synthetic checks for note_fill.py (usage cut 1): tokens render from the model, are invisible to the old-figure check, unresolved
tokens are found, and tokenize edits only the note. Run: python3 test_note_fill.py"""
import os, sys, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import note_fill as NF, pregate_diff as PD

ok = 0
def check(cond, msg):
    global ok
    if not cond: sys.exit(f'FAIL: {msg}')
    ok += 1

S = {'model': {'reconciled_inputs': {'inputs_detail': [
    {'input': 'pe', 'value': 19.6773, 'derivation': 'own 19.85x x factor 0.9913 = 19.68x'},
    {'input': 'g', 'value': 0.9913, 'derivation': 'growth factor {=model.reconciled_inputs.inputs_detail[input=pe].value|.2f}x, '
                                                  'bad {=model.reconciled_inputs.nope}'}]}}}
N = PD.leaves(S)[0]
check('model.reconciled_inputs.inputs_detail[input=pe].value' in N, 'leaf path for a keyed row')
R = NF.render_all(S)
check(R['model']['reconciled_inputs']['inputs_detail'][1]['derivation'].startswith('growth factor 19.68x'), 'token renders with its format')
check('[missing: model.reconciled_inputs.nope]' in R['model']['reconciled_inputs']['inputs_detail'][1]['derivation'], 'missing token shown')
check(NF.problems(S) == [('model.reconciled_inputs.inputs_detail[1].derivation', 'model.reconciled_inputs.nope')], f'problems {NF.problems(S)}')
t = S['model']['reconciled_inputs']['inputs_detail'][1]['derivation']
_sp = [(m.start(), m.end()) for m in NF.TOKEN.finditer(t)]
check(not any(a <= x['start'] < b for x in PD.tokens(t) for a, b in _sp), 'figures inside tokens are not read')
check(len(NF.strip(t)) == len(t), 'strip keeps positions')

d = tempfile.mkdtemp(); p = f'{d}/supervisor.json'
S2 = {'model': {'reconciled_inputs': {'inputs_detail': [{'input': 'pe', 'value': 19.68, 'derivation': 'own 19.85x x 0.9913 = 19.68x'}]}}}
open(p, 'w').write(json.dumps(S2, indent=1))
before = open(p).read()
out = NF.tokenize(p, 'model.reconciled_inputs.inputs_detail[input=pe].derivation', '19.68', 'model.reconciled_inputs.inputs_detail[input=pe].value', '.2f')
after = open(p).read()
check(out == 'own 19.85x x 0.9913 = 19.68x', f'tokenized note renders the same today: {out}')
check(len([l for l in after.splitlines() if l not in before.splitlines()]) == 1, 'only the note line changed')
print(f'ok {ok} checks')
