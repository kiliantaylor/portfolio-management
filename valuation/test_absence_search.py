"""Tests for absence_search.py (RULES.md 43). Run: python3 valuation/test_absence_search.py"""
import json, os, sys, tempfile
D = tempfile.mkdtemp()
os.environ['ABSENCE_LOG'] = os.path.join(D, 'absence.jsonl')
os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = 'sess_test'
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import absence_search as A

R = lambda rc=0, out='', err='': (lambda cmd, **k: type('R', (), dict(returncode=rc, stdout=out, stderr=err))())


def main():
    n = 0
    val = os.path.join(D, 'valuation'); os.makedirs(os.path.join(val, 'data')); os.makedirs(os.path.join(val, 'runs', '2026-11-05', 'MOD'))
    json.dump({'MOD': {'round': '2026-11-05', 'research_target': 183.43}}, open(os.path.join(val, 'data', 'assumption_grades.json'), 'w'))
    open(os.path.join(val, 'data', 'preprint_log.jsonl'), 'w').write('{"sym": "MODG"}\n')        # MODG is not MOD
    json.dump({'peers': ['AMOD']}, open(os.path.join(val, 'runs', '2026-11-05', 'conviction.json'), 'w'))
    assert A.refusal('MOD') and 'no store search' in A.refusal('MOD'); n += 1
    row, hits = A.search('mod', 'Modine', val=val, root=D, run=R(out='9a70f37 2026-11-30 dc_mor: drop MOD\n1234567 2026-11-01 mode tweak\n'))
    assert [h['file'] for h in hits['data']] == ['data/assumption_grades.json'], hits['data']; n += 1
    assert 'research_target' in hits['data'][0]['first']; n += 1
    assert [h['file'] for h in hits['runs']] == ['runs/2026-11-05/MOD'], hits['runs']; n += 1          # run folder counts; AMOD does not
    assert hits['git'] == ['9a70f37 2026-11-30 dc_mor: drop MOD'], hits['git']; n += 1                 # "mode" (from -i) dropped
    assert row['covered'] == ['data', 'runs', 'git'] and not row['errors']; n += 1
    why = A.refusal('MOD'); assert why and 'found 3 hits' in why and 'assumption_grades' in why, why; n += 1
    A.search('ZZZ', val=val, root=D, run=R(rc=128, err='fatal: detected dubious ownership in repository'))
    why = A.refusal('ZZZ'); assert why and 'git' in why and 'dubious' in why, why; n += 1
    A.search('ZZZ', val=val, root=D, run=R())
    assert A.refusal('ZZZ') is None; n += 1
    why = A.refusal('ZZZ', deal=True); assert 'figure' in why and 'language' in why, why; n += 1
    r = A.log_press('ZZZ', 'Samsung ZZZ takeover $8 billion', 'en', 'none'); assert r['amount']; n += 1
    assert not A.log_press('ZZZ', 'Samsung ZZZ talks', 'ko', 'none')['amount']; n += 1
    assert A.refusal('ZZZ', deal=True) is None; n += 1
    assert A.refusal('ZZZ', deal=True, seen=lambda q: False) is not None; n += 1                     # not in this thread's searches
    assert A.refusal('ZZZ', sess='other') is not None; n += 1                                           # another session's rows don't count
    try: A.clear('MOD', '  '); raise AssertionError  # empty; any length of real reason passes (Kilian 2026-12-21)
    except ValueError: n += 1
    A.clear('MOD', 'read assumption_grades.json and the run folder: the Nov 5 round set 183.43')
    assert A.refusal('MOD') is None; n += 1
    try: A.log_press('ZZZ', '', 'en', ''); raise AssertionError
    except ValueError: n += 1
    print(f'OK {n} checks')


if __name__ == '__main__':
    main()
