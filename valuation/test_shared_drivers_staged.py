"""shared_drivers.staged_spec: a round is checked against the staged state share only when its driver carries that staged_basis."""
import copy
import shared_drivers as sd

SP = {'us_share': 0.693, 'early_stage': 0.7, 'scenarios': {'none': 0.25, 'texas': 0.45, 'spread': 0.3},
      'states': {'PJM': {'share': 0.2585, 'in': ['spread'], 'from': '2027-08', 'to': '2028-05'}},
      'staged': {'state': 'PJM', 'share': 0.2491}}


def test_unmarked_round_uses_live_share():
    assert sd.staged_spec(SP, {'id': 'dc_mor'})['states']['PJM']['share'] == 0.2585


def test_marked_round_uses_staged_share():
    assert sd.staged_spec(SP, {'id': 'dc_mor', 'staged_basis': 0.2491})['states']['PJM']['share'] == 0.2491


def test_other_marker_uses_live_share():
    assert sd.staged_spec(SP, {'id': 'dc_mor', 'staged_basis': 0.25})['states']['PJM']['share'] == 0.2585


def test_no_staged_block():
    sp = copy.deepcopy(SP); sp.pop('staged')
    assert sd.staged_spec(sp, {'id': 'dc_mor', 'staged_basis': 0.2491}) is sp


def test_spec_not_mutated():
    sd.staged_spec(SP, {'id': 'dc_mor', 'staged_basis': 0.2491}); assert SP['states']['PJM']['share'] == 0.2585


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f()
    print('ok')
