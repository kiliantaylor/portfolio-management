"""Tests for home_guard.py (RULES 37): sizing scripts refuse to run from a copy of the project folder."""
import os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); import home_guard

SIZING = ('allocate', 'review', 'vol_target', 'swap_test', 'fill_intake', 'tax_harvest', 'optimize', 'build_report')


def test_project_copy_ok():
    for s in SIZING: assert home_guard.ok(os.path.join(home_guard.HOME, s + '.py')), s
    assert home_guard.ok('/mnt/attach/project-files/valuation/review.py') or not os.path.exists('/mnt/attach/project-files')


def test_every_sizing_script_calls_it():
    for s in SIZING:
        assert 'home_guard.check(__file__)' in open(os.path.join(HERE, s + '.py')).read(), s


def test_copy_refused():
    d = tempfile.mkdtemp()
    try:
        for f in ('home_guard.py', 'optimize.py'): shutil.copy(os.path.join(HERE, f), d)
        r = subprocess.run([sys.executable, '-c', 'import optimize'], cwd=d, capture_output=True, text=True)
        assert r.returncode != 0 and 'RULES 37' in r.stderr, r.stderr
        assert not home_guard.ok(os.path.join(d, 'optimize.py'))
    finally: shutil.rmtree(d)


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('ok', n)
