"""Restarts a study or scratch script that a thread starts by hand through valuation/once.py, so its slow results are saved with nothing to retype
(Kilian 2026-12-25: "MAKE MY SHIT AUTOMATIC"; "THE THING THAT STOPS YOU THROWING STUFF AWAY"). A hook cannot change a command here, so once_check.py
puts a two-line usercustomize.py into the user's Python folders, which every Python runs as it starts, and that calls go(). Same arguments, input and output.
Tests: python3 plugins/thread-guard/hooks/test_once_check.py"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ONCE = '/mnt/project-files/valuation/once.py'
LINES = ('# written by thread-guard once_check.py: study and scratch scripts run through valuation/once.py by themselves\n'
         'import os, sys\n'
         'if "ONCE_TRACE" not in os.environ and any(a.endswith(".py") for a in sys.orig_argv[1:]) and os.path.isfile({f!r}):\n'
         '    try:\n'
         '        import importlib.util as u; s = u.spec_from_file_location("once_start", {f!r}); m = u.module_from_spec(s); s.loader.exec_module(m); m.go()\n'
         '    except Exception: pass   # the script then simply starts as it was written\n')


def script(argv):
    """The place of the script in the command, or None: python3 [-u -B ...] SCRIPT.py ARGS"""
    k = next((k for k, a in enumerate(argv) if k and not a.startswith('-')), None)
    return k if k and argv[k].endswith('.py') and not any(a.startswith(('-c', '-m', '-I', '-s', '-E')) for a in argv[1:k]) else None


def by_program():
    """Was this started by another Python program, such as a check or a test? Those start their own scripts as they mean to."""
    try:
        with open(f'/proc/{os.getppid()}/comm') as f: return f.read().startswith('python')
    except OSError: return True


def go():
    a = sys.orig_argv; k = script(a)
    if not k or sys.version_info < (3, 11) or by_program(): return
    p = os.path.abspath(a[k])
    if not (p.startswith('/tmp/') or 'analyze_' in p or p.startswith('/mnt/')): return   # quick: most scripts are none of these
    sys.path.insert(0, HERE); had = getattr(sys, 'argv', None); sys.argv = ['']   # the checks read it as they load
    try:
        import once_check
        mine = once_check.sent(p, os.path.basename(p)[:-3], os.getcwd())
    finally:
        sys.path.remove(HERE)
        if had is None: del sys.argv
        else: sys.argv = had
    if mine and os.path.isfile(p) and os.path.isfile(ONCE): os.execv(sys.executable, [sys.executable, ONCE, sys.executable, *a[1:]])


def install():
    """True when every Python here that once.py can run under has the start-up lines."""
    import glob, re
    names = {m[1] for f in glob.glob('/usr/bin/python3.*') + glob.glob('/usr/local/bin/python3.*') if (m := re.fullmatch(r'.*/python(3\.\d+)', f)) and int(m[1][2:]) >= 11}
    names.add('%d.%d' % sys.version_info[:2]); text = LINES.format(f=os.path.join(HERE, 'once_start.py')); ok = True
    for v in names:
        f = os.path.join(os.path.expanduser('~'), '.local', 'lib', 'python' + v, 'site-packages', 'usercustomize.py')
        try:
            with open(f, encoding='utf-8') as h: old = h.read()
        except OSError: old = None
        if old == text: continue
        if old is not None and 'thread-guard once_check.py' not in old: ok = False; continue   # someone else's: left alone
        try:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f'{f}.{os.getpid()}', 'w', encoding='utf-8') as h: h.write(text)
            os.replace(f'{f}.{os.getpid()}', f)
        except OSError: ok = False
    return ok
