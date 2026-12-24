"""Tests for gate_accept.auto_owner (Kilian 2026-11-30: a finding on a figure his decided card states is closed by the card)."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['VAL_OVERRIDES_LOG'] = os.devnull
import gate_accept as GA
with tempfile.TemporaryDirectory() as td:
    json.dump(dict(judgment_calls_for_kilian=[dict(item='hs_capex', status='decided', card_id='cmsg_X', decided='Per-company drivers (booked)',
                   context='Alphabet 277.5 (backlog converting = +38.7% a year)', options=[dict(label='Keep', reasoning='booked')]),
                   dict(item='gm', status='open', card_id='cmsg_Y', context='gm 0.72')]), open(f'{td}/supervisor.json', 'w'))
    F = [dict(result='back_solved', origin='supervisor driver hs_capex derivation', item='claim', value='ALPHABET 277.5 in 2027 at 38.7% a year'),
         dict(result='wrong', origin='supervisor driver hs_capex derivation', item='claim', value='ALPHABET 277.5 at 38.7%'),
         dict(result='back_solved', origin='supervisor driver hs_capex derivation', item='claim', value='Amazon 431.2 at 40%'),
         dict(result='back_solved', origin='supervisor driver gm derivation', item='claim', value='gm 0.72')]
    k, c = GA.auto_owner(td, 'SYM', 'D', F)
    assert len(c) == 1 and c[0]['owner_override']['card'] == 'cmsg_X' and c[0]['owner_override']['figures'] == ['277.5', '38.7'], c
    assert [x['value'][:10] for x in k] == ['ALPHABET 2', 'Amazon 431', 'gm 0.72'], 'wrong-source, unshown figure and open-card rows stay open'
print('test_gate_accept: ok')
