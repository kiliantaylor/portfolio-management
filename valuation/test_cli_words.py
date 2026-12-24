"""Tests of cli_words.py and of every script that calls it. No case here gets past the command-line check into real work."""
import concurrent.futures as cf, glob, hashlib, os, re, subprocess, sys, tempfile
import cli_words as C
HERE = C.HERE; D = '2026-12-21'
known = lambda s: s in ('AVGO', 'NVDA')
RM = dict(flags=('--dry-run', '--no-refresh'), symbol=known)
for a in ([D], [D, 'AVGO'], [D, 'AVGO', 'NVDA', '--dry-run'], [D, '--no-refresh', 'AVGO', '--dry-run']): assert C.problem(a, **RM) is None, a
for w in ('--dry', '-n', '--dryrun', '--dry-ru', 'avgo', 'dry', 'AVGOO', D): assert C.problem([D, w], **RM), w
assert C.problem([], **RM) and C.problem(['AVGO'], **RM) and C.problem(['20261221'], **RM)
assert C.problem([D], flags=('--dry-run',)) is None and C.problem([D, 'AVGO'], flags=('--dry-run',))
N = dict(flags=('--all', '--dry-run', '--force', '--retry-stale', '--archived-too'), names_after='--after-targets', symbol=known, date_optional=True)
for a in ([], [D], [D, '--all'], ['--all', '--archived-too'], [D, '--retry-stale'], [D, '--after-targets', 'AVGO', 'nvda'], [D, '--after-targets', 'AVGO', '--dry-run'], [D, '--dry-run', '--force']): assert C.problem(a, **N) is None, a
for a in ([D, '--dry'], [D, 'dry'], [D, 'AVGO'], [D, '--after-targets'], [D, '--after-targets', 'AVGO', 'dry'], [D, '--after-targets', 'AVGO', '--dryrun']): assert C.problem(a, **N), a
assert C.researched('AVGO') and C.researched('TT') and not C.researched('DRY') and not C.researched('..')
F = os.path.join(HERE, 'runs', '2026-11-20', 'AVGO', 'supervisor.json'); h = lambda: hashlib.sha1(open(F, 'rb').read()).hexdigest(); h0 = h()
P = [(s, w, subprocess.Popen([sys.executable, s, D, w], cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
     for s in ('nightly.py', 'multiple_remark.py', 'buyback_reprice.py', 'stake_marks.py') for w in ('--dry', '-n', '--dryrun', 'avgo', 'dry', 'AVGOO')]
P.append(('nightly.py', '--after-targets DRYY', subprocess.Popen([sys.executable, 'nightly.py', D, '--after-targets', 'DRYY'], cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)))
for s, w, p in P:
    o, e = p.communicate(timeout=120); assert p.returncode == 1 and e.startswith('REFUSED:') and not o, (s, w, p.returncode, o[-200:], e[-300:])
assert h() == h0

# only(): the forms
M = C.misfit; CB = 'D [SYM ...] [--research D] [--dry-run] [--jobs N]'
for a in ([D], [D, 'AVGO', 'nvda', '--dry-run'], ['--jobs', '3', D, 'BRK-B', '2330.TW', '--research', D], ['--dry-run', D, 'MU']): assert M(a, CB) is None, a
for a in ([], ['AVGO'], [D, 'AVGO', '--dry'], [D, '-n'], [D, 'dry'], [D, D], [D, '--research'], [D, '--jobs', 'x'], ['2026-13-01']): assert M(a, CB), a
PL = ('D', '--ours SYM D X TEXT TEXT ...', '--forward [D]', '--restate-nonop [--dry]')
for a in ([D], ['--ours', 'NVDA', D, '-0.35', 'zacks', 'from the model', 'run'], ['--forward'], ['--restate-nonop', '--dry']): assert M(a, *PL) is None, a
for a in (['--ours', 'NVDA', D, '1.2', 'zacks', 'why', '--dry'], ['--ours', 'NVDA', D, '1.2', 'why'], ['--restate-nonop', '--dry-run'], ['--sumary'], [D, '--dry'], ['--dry', D]): assert M(a, *PL), a
assert M([], '') is None and M(['--dry'], '') and M([], 'run [SYM ...]')
ST = ('[D]', '--backfill', '[D] <--score>')
for a in ([], [D], ['--backfill'], ['--score', D], [D, '--score']): assert M(a, *ST) is None, a
for a in (['--backfill', '--score'], [D, '--backfill']): assert M(a, *ST), a
# handed_on(): words for a one-off build script (name_update.py fix)
def handed(words, *src):
    with tempfile.TemporaryDirectory() as t:
        P = [os.path.join(t, f'b{i}.py') for i in range(len(src))]
        for p, x in zip(P, src): open(p, 'w').write(x)
        try: C.handed_on(words, P)
        except SystemExit as e: return str(e)
READS = "import sys\nA = sys.argv[1:]\nDRY = '--dry' in A\nR = A[A.index('--root') + 1] if '--root' in A else None\n"
PRINTS = "import subprocess, sys\nprint('dry')\ndef run(*a):\n    o = subprocess.run(['x', *a]).stdout\n    return o[o.index('{'):]\nrun('--no-consensus')\n"  # both real shapes: a word only printed, a flag only passed on
for w in (['--dry'], ['--root', 'elsewhere'], [D], ['AVGO'], []): assert handed(w, READS) is None, w
for w in (['--dry-run'], ['dry'], ['--dry', '--zz']): assert handed(w, READS).startswith('INPUT ERROR'), w
for w in (['--no-consensus'], ['dry']): assert handed(w, PRINTS).startswith('INPUT ERROR'), w
assert handed(['--dry'], READS, PRINTS).startswith('INPUT ERROR')  # every build of a batch must read it
# every script that calls only(): a mistyped trial flag stops it before anything is read or saved
ROOT = os.path.dirname(HERE); D1 = [D, 'AVGO']
BRANCH = {'valuation/name_update.py': ['fixcheck', *D1, 'no_build'], 'valuation/model_engine.py': ['run', *D1], 'valuation/deal_odds.py': ['event', 'none.json'], 'valuation/xbrl_actuals.py': ['roll', *D1],
          'valuation/forecast_lint.py': ['override', *D1, 'key'], 'valuation/secfacts.py': ['pack', *D1], 'valuation/consensus_gap.py': ['scan']}  # checked in the branch that saves
FILES = [p for g in ('valuation/*.py', 'valuation/driver_models/*.py', 'valuation/scoring/*.py', 'valuation/analyst_weights/*.py', 'valuation/driver_sensitivity/*.py', 'valuation/calendar/*.py', 'valuation/assumption_grades/*.py',
                             'routines/*.py', 'portfolio/*.py', 'revisions_sleeve/*.py') for p in glob.glob(g, root_dir=ROOT)]
def calls(p):
    with open(os.path.join(ROOT, p), encoding='utf-8', errors='replace') as f: return 'cli_words.only(' in f.read()
with cf.ThreadPoolExecutor(8) as ex: S = [p for p, y in zip(FILES, ex.map(calls, FILES)) if y and not os.path.basename(p).startswith('test_')]
assert {'valuation/' + x for x in ('combine.py', 'deal_filings.py', 'driver_models/install.py', 'pregate_self.py')} | {'routines/preprint_log.py'} <= set(S) and set(BRANCH) <= set(S)
KEEP = [os.path.join(HERE, x) for x in ('data/trades.json', 'data/review_settings.json', 'forecast_log.csv', 'runs/2026-11-20/AVGO/supervisor.json')]
digest = lambda: [hashlib.sha1(open(p, 'rb').read()).hexdigest() for p in KEEP]; k0 = digest()
def refused(p):
    r = subprocess.run([sys.executable, os.path.basename(p), *BRANCH.get(p, []), '--dryrun'], cwd=os.path.join(ROOT, os.path.dirname(p)), capture_output=True, text=True, timeout=120)
    return None if r.returncode == 1 and r.stderr.strip().splitlines()[-1:] and r.stderr.strip().splitlines()[-1].startswith(('REFUSED:', 'INPUT ERROR:')) and 'dryrun' in r.stderr else (p, r.returncode, r.stdout[-200:], r.stderr[-300:])
with cf.ThreadPoolExecutor(8) as ex: BAD = [x for x in ex.map(refused, S) if x]
assert not BAD, BAD
assert digest() == k0
print(f'{len(S)} scripts refuse a mistyped trial flag')
print('test_cli_words: ok')
