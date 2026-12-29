"""Tests for nightly.Run's steps: one started beside others is recorded where it is finished, and its failure is named all the same.
Usage: python3 valuation/test_nightly_steps.py"""
import contextlib, io, json, os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nightly

PY = sys.executable; T = tempfile.mkdtemp(prefix='nightly_steps_')


def run(dry=False):
    r = nightly.Run('2026-12-21', dry); r.log_path = os.path.join(T, f'log_{time.monotonic_ns()}'); return r


with contextlib.redirect_stderr(io.StringIO()):
    # two that each wait for the other pass only side by side; recorded in the order they are finished
    w = 'import os,sys,time\nopen(sys.argv[1], "w").close()\nwhile not os.path.exists(sys.argv[2]): time.sleep(.01)\nprint("met", sys.argv[1][-1])'
    r = run(); a, b = f'{T}/a', f'{T}/b'
    j = r.begin('late', [PY, '-c', w, a, b], timeout=30); assert r.sh('early', [PY, '-c', w, b, a], timeout=30) == (True, 'met b\n')
    assert [s['step'] for s in r.steps] == ['early'] and [c[0] for c in r.cmds] == ['early'], r.steps
    r.sh('between', [PY, '-c', '1']); assert r.finish(j) == (True, 'met a\n')
    assert [s['step'] for s in r.steps] == [c[0] for c in r.cmds] == ['early', 'between', 'late'] and not r.errors
    log = open(r.log_path).read(); assert log.index('] early:') < log.index('] between:') < log.index('] late:') and 'met a' in log
    # a failure, a time-out and a command that cannot start are each named
    r = run(); j = r.begin('bad', [PY, '-c', 'print("half"); raise SystemExit("why it broke")']); assert r.finish(j) == (False, 'half\n')
    j = r.begin('slow', [PY, '-c', 'import time; time.sleep(30)'], timeout=.5); assert not r.finish(j)[0]
    assert [(e['step'], e['error']) for e in r.errors] == [('bad', 'why it broke'), ('slow', 'timed out after 0.5s')], r.errors
    try: r.finish(r.begin('none', [f'{T}/no_such_program'])); assert False, 'a program that is not there passed'
    except FileNotFoundError: pass
    try: r.sh('stop', [PY, '-c', 'raise SystemExit(3)'], fatal=True); assert False, 'a fatal step went on'
    except SystemExit as e: assert 'stop failed' in str(e)
    # a dry run starts nothing
    r = run(True); assert r.finish(r.begin('dry', [PY, '-c', f'open({T + "/ran"!r}, "w")'])) == (True, '') and not os.path.exists(f'{T}/ran')
    assert r.steps[0]['step'] == 'dry' and not r.cmds
# a held shared record: the list says what is held now, once, and drops a cleared one; an overlap, told once, is carried
r = run(True); r.dry = False; r.cmds = [('shared-record fold', ['shared_json.fold_all()'])]; src = open(nightly.__file__).read()
held = dict(step='shared-record fold', cmd='shared_json.fold_all()', error='old text'); both = dict(step='shared-record fold', cmd='valuation/data/x.json', error='two threads')
assert [e['cmd'] for e in nightly.kept_errors(r, [held, held, both], {'ABT'})] == ['valuation/data/x.json'] and "cmd='shared_json.fold_all()', error=f\"{k} was edited" in src
# 2026-12-23: every failed step is the first line of the to-do list; a later list replaces the line; no failure, no line
r = run()
with contextlib.redirect_stderr(io.StringIO()): r.sh('3b2s swap_test', [PY, '-c', 'raise SystemExit("cannot patch")'])
t = nightly.with_failed(['publish'], r.errors); assert len(t) == 2 and '3b2s swap_test' in t[0] and 'cannot patch' in t[0] and t[1] == 'publish', t
t = nightly.with_failed(t, r.errors + [dict(step='shared-log fold', cmd='x', error='late')]); assert len(t) == 2 and 'swap_test' in t[0] and 'shared-log fold' in t[0], t
assert nightly.with_failed(t, []) == ['publish'] and nightly.with_failed(None, []) == []
os.makedirs(f'{T}/runs/2026-12-21'); keep, nightly.HERE = nightly.HERE, T; f = f'{T}/runs/2026-12-21/nightly_summary.json'
with open(f, 'w') as h: json.dump(dict(errors=[], model_todo=['publish']), h)
assert nightly.final_errors(r, dict(runtime_s=1), False) is None; text = open(f).read(); open(f, 'w').write('{'); assert 'not written' in nightly.final_errors(r, dict(runtime_s=1), False); open(f, 'w').write(text)  # a list that can't be written is returned, and main fails on it
nightly.HERE = keep; d = json.load(open(f)); assert d['errors'] == r.errors and 'swap_test' in d['model_todo'][0] and d['model_todo'][1] == 'publish', d
assert "summary['model_todo'] = with_failed(todo, summary['errors'])" in src, 'work() puts them in the list'
print('test_nightly_steps: ok')
