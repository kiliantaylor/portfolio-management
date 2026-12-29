"""fscache.wide_glob answers what glob.glob answers, in its order: python3 valuation/test_fscache.py"""
import glob, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fscache

real = glob.glob
T = os.path.realpath(tempfile.mkdtemp()); fscache.ALIASES = (T,)
for p in ('runs/2026-12-01/A/x.json', 'runs/2026-12-02/A/x.json', 'runs/2026-12-02/B/x.json', 'runs/2026-12-02/B/sub/x.json', 'runs/2026-12-03/A/other.json', 'runs/.hidden/A/x.json', 'runs/file', 'data/a.json', 'data/.b.json', 'data/w[1]/x.json'):
    os.makedirs(os.path.dirname(os.path.join(T, p)), exist_ok=True); open(os.path.join(T, p), 'w').close()
os.symlink(os.path.join(T, 'nowhere'), os.path.join(T, 'runs/2026-12-01/A/gone.json')); os.symlink(os.path.join(T, 'runs/2026-12-02/B'), os.path.join(T, 'runs/2026-12-03/C'))
fscache.wide_glob(); assert glob.glob is not real and glob.glob.wide is real; now = glob.glob; fscache.wide_glob(); assert glob.glob is now   # once
n = 0
for q in ('runs/*/A/x.json', 'runs/*/*/x.json', 'runs/20*/*', 'runs/*/A', 'runs/*/A/', 'runs/*/*/', 'runs/*/A/*.json', 'runs/*/A/gone.json', 'runs/*/C/x.json', 'runs/*/C/*/x.json', 'runs/2026-12-0[12]/?/x.json', 'runs/.*/A/x.json', 'data/*.json', 'data/*',
          'runs/*/no/x.json', 'nosuch/*/x', 'data/a.json', 'runs/**/x.json', 'data/*/x.json', '*/*/*/x.json', 'runs/*/*/sub/*'):
    p = os.path.join(T, q); assert glob.glob(p) == real(p), (q, glob.glob(p), real(p)); n += 1
    assert glob.glob(p, recursive=True) == real(p, recursive=True), q
os.chdir(T); assert glob.glob('runs/*/A/x.json') == real('runs/*/A/x.json') != []   # a path from here
open(os.path.join(T, 'runs/2026-12-03/A/x.json'), 'w').close(); assert len(glob.glob(os.path.join(T, 'runs/*/A/x.json'))) == 3   # nothing is remembered
print(f'test_fscache: {n} patterns ok')
