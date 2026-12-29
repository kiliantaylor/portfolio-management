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


Q = {'labels': ['Q3 FY2027', 'Q4 FY2027', 'Q1 FY2028', 'Q2 FY2028'], 'ends': ['2027-09-25', '2027-12-25', '2028-04-01', '2028-07-01']}


def test_supply_limited_quarters_take_no_cut():
    full = sd.wanted(SP, Q); assert full == sd.quarters(SP, Q['ends']) and all(v > 0 for v in full)
    assert sd.wanted(dict(SP, supply_limited_to='Q1 FY2028'), Q) == [0.0, 0.0, 0.0, full[3]]


def test_supply_limited_quarter_must_exist():
    try: sd.wanted(dict(SP, supply_limited_to='Q1 FY2040'), Q)
    except ValueError: return
    raise AssertionError('an unknown quarter passed')


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f()
    print('ok')
