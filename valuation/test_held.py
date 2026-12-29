"""held.py: facts no option changes are read once for all options of a round, and again for the next round."""
import copy, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import carry_trace, held, shared_inputs, share_check, solve_check


def test_read_once_inside_and_every_time_outside():
    n = []; read = lambda: n.append(1) or len(n)
    assert (held.get('k', read), held.get('k', read)) == (1, 2)
    with held.one_round(): assert (held.get('k', read), held.get('k', read)) == (3, 3)
    with held.one_round(): assert held.get('k', read) == 4  # nothing outlives the call


def test_an_error_is_not_held():
    def bad(): raise ValueError('x')
    with held.one_round():
        try: held.get('k', bad)
        except ValueError: pass
        assert held.get('k', lambda: 1) == 1


def test_a_tied_company_is_valued_once_a_round_but_the_option_is_always_read(monkeypatch):
    n = []; E = dict(entries=dict(i=dict(owner='X', row='r', tied=dict(Co='C'), tied_labels=['CY2027'])))
    monkeypatch.setattr(shared_inputs, 'load', lambda: E)
    monkeypatch.setattr(shared_inputs, 'own_values', lambda sym, labels, D=None: n.append(sym) or ('r', dict(CY2027=1.0)))
    at = {'v': 1.0}
    monkeypatch.setattr(shared_inputs, '_set', lambda U, s: ({}, dict(drivers=[dict(id='r', components=dict(Co=dict(symbol='C', values=dict(CY2027=at['v']))))]), ''))
    with held.one_round():
        assert shared_inputs.tie_problems('U', 'X') == []; at['v'] = 2.0
        assert len(shared_inputs.tie_problems('U', 'X')) == 1 and n == ['C']


def test_a_caller_that_changes_its_answer_leaves_the_next_one_alone():
    t = 'We assume half of the growth is lost.'; a = share_check.text_problems(t); b = copy.deepcopy(a); a.append('x')
    assert share_check.text_problems(t) == b
    s = 'Management guided to revenue of $2.5B in FY2031.'; a = solve_check.amounts(s, 1e6); assert a; b = list(a); a.clear()
    assert solve_check.amounts(s, 1e6) == b


def test_reasons_follow_the_value():
    s = 'AWS $49,663M on new capacity; ads $24,941M on more video'
    assert len(carry_trace.reasons(s, 49663.0)) == 1 and carry_trace.reasons(s, 49663.0) != carry_trace.reasons(s, 24941.0)
