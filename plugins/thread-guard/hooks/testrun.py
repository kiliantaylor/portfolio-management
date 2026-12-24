"""Every test file loads this first (testenv.py does it for most), so that a test started by hand is run by run_tests.py, which saves its result
(Kilian 2026-12-24: "make all runs follow a protocol that keeps a record"). On GitHub the log of the check is the record."""
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass
import os, sys


def by_hand(main, env, args=()):
    """The name run_tests.py knows this test by, when it was started without it; else ''. With arguments a test does only a part of its cases,
    or another copy of the plugin: that is no result of this test."""
    d, f = os.path.split(os.path.abspath(main or ''))
    same = d and os.path.realpath(d) == os.path.dirname(os.path.realpath(__file__))
    return f[5:-3] if same and not args and f.startswith('test_') and f.endswith('.py') and not env.get('TG_STARTS') and not env.get('GITHUB_ACTIONS') else ''


_n = by_hand(getattr(sys.modules.get('__main__'), '__file__', ''), os.environ, sys.argv[1:])
if _n:
    sys.stdout.flush()
    os.execv(sys.executable, [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'run_tests.py'), _n])
