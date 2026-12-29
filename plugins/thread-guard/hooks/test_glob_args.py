#!/usr/bin/env python3
"""A command run through a glob that matches two synced plugin copies gets the second copy's path as its first argument;
every hooks script a session runs by hand must drop it, not read it as a subcommand and hang on stdin (12-21: the audit
brief command hung with thread-guard and thread-guard~g2 both synced).
Run: python3 plugins/thread-guard/hooks/test_glob_args.py
"""
import testenv  # first: a test never touches the live thread-guard record
import glob, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
N = [0]


def ok(c, what):
    assert c, what
    N[0] += 1


# (once_start.py runs as Python starts and only sets the list aside and back)
# every script that reads sys.argv imports the fix before it does (the whole class, not one script)
for p in sorted(glob.glob(os.path.join(HERE, '*.py'))):
    name = os.path.basename(p)
    if name.startswith('test_') or name in ('glob_args.py', 'run.py', 'testenv.py', 'once_start.py'): continue
    s = open(p, encoding='utf-8').read()
    if not any('sys.argv' in l and not l.startswith('SWAP = ') for l in s.splitlines()): continue   # kept_call.py's SWAP is the text of a command it hands out, not its own reading
    i, j = s.find('import glob_args'), s.find('sys.argv')
    ok(0 <= i < j, f'{name} reads sys.argv without importing glob_args first')

# the commands themselves, run the way a two-copy glob runs them, with stdin left open (as in a session's shell)
d = tempfile.mkdtemp()
copy2 = os.path.join(d, 'thread-guard~g2', 'hooks')
os.makedirs(copy2)
draft = os.path.join(d, 'DRAFT.md')
open(draft, 'w').write('Starting the fix now.')
for name, args, want in (('audit_gate.py', ['key', draft], r'^[0-9a-f]{12}$'),
                         ('cant_check.py', ['key', 'It cannot be fixed.'], r'^[0-9a-f]+$'),
                         ('wording_check.py', ['draft', draft], r'^OK$')):
    other = os.path.join(copy2, name)
    shutil.copy(os.path.join(HERE, name), other)
    p = subprocess.Popen([sys.executable, os.path.join(HERE, name), other] + args, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=dict(os.environ, THREAD_GUARD_NO_SELF_UPDATE='1'))
    try: out, err = p.communicate(timeout=30)   # stdin stays open until here: a fall-through to hook mode would hang
    except subprocess.TimeoutExpired:
        p.kill(); ok(False, f'{name} hung on a two-copy glob')
    ok(re.search(want, out.strip(), re.M), (name, out[-300:], err[-300:]))

# a hook run by run.py (argv is only the script) and a script imported by a test are left alone
saved = list(sys.argv)
sys.argv = ['/x/test_other.py', '/y/test_other.py', 'keep']
sys.path.insert(0, HERE)
import glob_args, importlib
importlib.reload(glob_args)
ok(sys.argv == ['/x/test_other.py', 'keep'], sys.argv)
sys.argv = ['/x/audit_gate.py', 'brief', 'audit_gate.py']   # a later argument with the same name is kept
importlib.reload(glob_args)
ok(sys.argv == ['/x/audit_gate.py', 'brief', 'audit_gate.py'], sys.argv)
sys.argv = saved
print(f'ok {N[0]} checks')
