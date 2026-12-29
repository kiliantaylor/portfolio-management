"""saved_run.py: a full nightly of the same day on the same programs is refused, in a copy too; changed programs, an unfinished run and the parts of a run go on.
python3 test_saved_run.py"""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import saved_run as S
T = tempfile.mkdtemp(prefix='test_saved_run_')
try:
    P = f'{T}/live'; V = f'{P}/valuation'; D = '2026-12-24'
    for d in ('runs/' + D, 'scoring'): os.makedirs(f'{V}/{d}')
    os.makedirs(f'{P}/routines')
    put = lambda p, s: open(p, 'w').write(s)
    put(f'{V}/nightly.py', "import json, book\nrun(['python3', 'combine.py']); run(['python3', '../routines/flags.py'])\n    import late; late.x()\n")
    for f in ('book.py', 'late.py', 'unused.py', '../routines/flags.py', 'scoring/deep.py', 'scoring/other.py'): put(f'{V}/{f}', '')
    put(f'{V}/combine.py', "run('scoring/deep.py')\n")
    code = S.code_of(V)
    assert set(code) == {'valuation/' + f for f in ('nightly.py', 'book.py', 'combine.py', 'late.py', 'scoring/deep.py')} | {'routines/flags.py'}, code
    summ = lambda **k: put(f'{V}/runs/{D}/nightly_summary.json', json.dumps(dict(dict(D=D, mode='all', names_remarked=17, steps=[dict(step='1 market_dist', seconds=363.7), dict(step='x')]), **k)))
    assert S.refusal(D, V) is None                      # nothing saved
    S.keep(D, code, V); assert S.refusal(D, V) is None  # cut off before its summary
    summ(); r = S.refusal(D, V); assert r and f'{V}/runs/{D}/' in r and '1 market_dist 364 s' in r and '--retry-stale' in r and 'nightly_log.txt' in r, r
    assert S.refusal('2026-12-23', V) is None
    summ(names_remarked=0); assert S.refusal(D, V) is None                                     # it priced nothing
    summ(mode='after-targets', names_remarked=1); assert S.refusal(D, V) is None              # only a part ran that day
    summ(mode='after-targets', names_remarked=1, first_run_mode='all'); assert S.refusal(D, V)
    summ(); put(f'{V}/unused.py', 'x = 1'); assert S.refusal(D, V)                              # a program the nightly does not use
    shutil.copytree(P, f'{T}/copy'); C = f'{T}/copy/valuation'; assert S.refusal(D, C)         # tonight's case: the old programs on a copy
    put(f'{C}/book.py', 'x = 1'); assert S.refusal(D, C) is None and S.refusal(D, V)           # changed programs on a copy run
finally: shutil.rmtree(T, ignore_errors=True)

# nightly.py itself asks, for a full run and for nothing else; the run lock is never reached
import nightly, guards
seen = []
class Went(Exception): pass
def lock(run, what): raise Went
def ask(D, *a, **k): seen.append(D); return 'NOT RUN: saved'
nightly.take_lock, nightly.latest_close, S.refusal, S.code_of = lock, lambda: '2026-12-24', ask, lambda *a, **k: {}
guards.session_open = lambda *a, **k: False
def go(*a):
    sys.argv = ['nightly.py', *a]; seen.clear()
    try: nightly.main()
    except Went: return 'went on'
    except SystemExit as e: return str(e.code)
assert go('2026-12-24', '--all', '--force').startswith('NOT RUN') and go('2026-12-24').startswith('NOT RUN')
for part in (['--retry-stale'], ['--after-targets', 'NVDA']): assert go('2026-12-24', *part) == 'went on' and not seen, part
S.refusal = lambda *a, **k: None; assert go('2026-12-24', '--all', '--force') == 'went on'
print('ok')
