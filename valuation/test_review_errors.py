"""Tests for review_errors.py: a listed error is re-checked and flagged once fixed (run on a temp registry, never the live one)."""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import review_errors as r


def _setup():
    d = tempfile.mkdtemp()
    p, flag = os.path.join(d, 'reg.json'), os.path.join(d, 'still_wrong')
    open(flag, 'w').close()
    return p, flag


def test_add_refuses_error_its_check_does_not_see():
    p, flag = _setup()
    os.remove(flag)
    try: r.add('x', 'Review A', 'thing is wrong', f'test ! -e {flag}', path=p); assert False, 'should refuse'
    except SystemExit as e: assert 'exits 0' in str(e)
    assert not os.path.exists(p)


def test_add_refuses_broken_check():
    p, _ = _setup()
    try: r.add('x', 'Review A', 'thing is wrong', 'exit 3', path=p); assert False
    except SystemExit as e: assert 'broken' in str(e)


def test_fixed_error_is_flagged_and_left_out_of_list():
    p, flag = _setup()
    cmd = f'test ! -e {flag}'  # exits 1 while the flag file (the error) exists
    r.add('e1', 'Review A', 'thing is wrong', cmd, path=p)
    assert r.problems(path=p) == []
    assert 'thing is wrong' in r.listing(path=p).split('Already fixed')[0]
    os.remove(flag)  # the error gets fixed
    P = r.problems(path=p)
    assert len(P) == 1 and 'thing is wrong' in P[0] and 'strike e1' in P[0]
    txt = r.listing(path=p)
    assert 'Still open:\n- none' in txt and 'Already fixed' in txt
    assert json.load(open(p))['errors']['e1']['fixed_on']
    r.strike('e1', path=p)
    assert r.problems(path=p) == [] and json.load(open(p))['errors']['e1']['struck']


def test_broken_check_is_flagged_not_fixed():
    p, flag = _setup()
    r.add('e2', 'Review B', 'other thing', f'test ! -e {flag}', path=p)
    R = r.load(p); R['errors']['e2']['recheck'] = 'exit 2'; r.shared_json.save(R)  # as review_errors.py saves; a change by hand is held (shared_json.py)
    P = r.problems(path=p)
    assert len(P) == 1 and 'broken' in P[0]
    assert 'Still open:\n- none' in r.listing(path=p) and 'Check broken' in r.listing(path=p)


def test_cli_check_exit_codes():
    p, flag = _setup()
    r.add('e3', 'Review C', 'third thing', f'test ! -e {flag}', path=p)
    env = dict(os.environ, REVIEW_ERRORS_PATH=p)
    run = lambda: subprocess.run([sys.executable, os.path.join(HERE, 'review_errors.py'), 'check'], env=env, capture_output=True, text=True)
    assert run().returncode == 0
    os.remove(flag)
    o = run(); assert o.returncode == 1 and 'third thing' in o.stdout


def test_nightly_wires_the_recheck():
    s = open(os.path.join(HERE, 'nightly.py')).read()
    assert 'review_errors.problems()' in s and "summary.get('review_errors')" in s


if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('ok', k)
