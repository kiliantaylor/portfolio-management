"""live/verify.py --chains: red only for a name with no chain quoted in the session; not before the open, not for a
name still holding a leg pulled earlier in the session. python3 live/test_verify_chains.py"""
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
STALE = dict(code='stale_chain', detail='chain quoted 2026-12-02, not 2026-12-03', nasdaq='SystemExit: X: no usable expiries')


def run(version, failed, **parts):
    f = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False)
    json.dump(dict(version=version, remark_failed=failed, remark_nasdaq={}, **parts), f); f.close()
    r = subprocess.run([sys.executable, f'{HERE}/verify.py', '--chains', f.name], capture_output=True, text=True)
    os.remove(f.name)
    return r.returncode, json.loads(r.stdout.strip().splitlines()[-1])


def test():
    # 9:25am ET run (14:25Z in December): chains still quote the prior close; not a failure, names listed
    rc, out = run('2026-12-03T14:26:13Z', {'ABT': dict(STALE)})
    assert rc == 0 and out['pre_open_not_checked'] == ['ABT'], out
    # in session, a name holding a leg pulled earlier in the session
    rc, out = run('2026-12-02T21:42:00Z', {'BKNG': dict(STALE, kept_leg_utc='2026-12-02T20:56:47Z')})
    assert rc == 0 and out['kept_session_leg'] == ['BKNG'], out
    # refusal: in session, no chain from either source and no session leg
    rc, out = run('2026-12-03T15:26:00Z', {'ABT': dict(STALE), 'BKNG': dict(STALE, kept_leg_utc='2026-12-03T14:56:00Z')})
    assert rc == 1 and out['live_verify'] == 'FAIL' and list(out['stale']) == ['ABT'], out
    # refusal: a fetch failure on a combine retry with no session leg
    rc, out = run('2026-12-03T18:00:00Z', {'T': dict(code='combine', detail='x', pull=dict(STALE))})
    assert rc == 1 and list(out['stale']) == ['T'], out
    # refusal: a part of the run failed, before the open too; both named; a stale name beside it is still listed
    rc, out = run('2026-12-23T18:24:00Z', {'ABT': dict(STALE)}, swap_failed='beats_check: cannot patch', scorecard_live=dict(as_of='x'))
    assert rc == 1 and list(out['failed_parts']) == ['swap test'] and list(out['stale']) == ['ABT'], out
    rc, out = run('2026-12-23T13:53:00Z', {}, swap_failed='x', scorecard_live=dict(failed="No module named 'step_ok'"))
    assert rc == 1 and list(out['failed_parts']) == ['swap test', 'Scorecard'], out
    rc, out = run('2026-12-23T18:24:00Z', {}, swap_failed=None, scorecard_live=dict(as_of='x', fetch_failed={}))
    assert rc == 0 and out['live_verify'] == 'ok', out
    print('ok')


if __name__ == '__main__':
    test()
