"""Every git call project code makes on the project's own repository passes `-c safe.directory=*` (2026-12-21).

Cloud threads run as a user that does not own the shared folder, so plain git refuses it ("dubious ownership") and a call that
swallows the error reads nothing: carry_trace then compared INTC's 12-09 update against today's base round instead of the base
as the update began (test_carry_trace FAIL 10 in the 12-18 nightly), and pick_check's committed-copy read saw no commit.
A git call on a repository the script made itself (a clone or `git init` into a temp folder, runner_chain/sheet_sync work trees that set
user.name=nightly) is exempt. Run: python3 valuation/test_git_safe_directory.py
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CALL = re.compile(r"\[\s*['\"]git['\"]\s*,([^\]]*)\]")
EXEMPT = ('clone', "'init'", 'user.name=nightly')


def offenders(paths):
    out = []
    for p in paths:
        try: src = open(p, encoding='utf-8', errors='replace').read()
        except OSError: continue
        for m in CALL.finditer(src):
            args = m.group(1)
            if 'safe.directory' in args or any(e in args for e in EXEMPT): continue
            out.append(f'{os.path.relpath(p, ROOT)}:{src.count(chr(10), 0, m.start()) + 1}')
    return out


def code_files():
    for d in ('valuation', 'routines', 'calendar'):
        full = os.path.join(ROOT, d)
        if not os.path.isdir(full): continue
        for f in sorted(os.listdir(full)):
            if f.endswith('.py') and not f.startswith('test_'): yield os.path.join(full, f)


# the scanner itself: refuses a bare call, passes the fixed and exempt forms
import tempfile
t = tempfile.mkdtemp(); bad, good = os.path.join(t, 'bad.py'), os.path.join(t, 'good.py')
open(bad, 'w').write("subprocess.run(['git', '-C', top, 'show', 'HEAD:x'])\n")
open(good, 'w').write("subprocess.run(['git', '-c', 'safe.directory=*', '-C', top, 'show', 'HEAD:x'])\n"
                      "subprocess.run(['git', 'clone', '-q', URL, w])\n"
                      "subprocess.run(['git', 'init', '-q', '--bare', w])\n"
                      "git = lambda *c: subprocess.run(['git', '-c', 'user.name=nightly', *c], cwd=w)\n")
assert len(offenders([bad])) == 1, offenders([bad])
assert offenders([good]) == [], offenders([good])

found = offenders(list(code_files()))
if found:
    print('FAIL: git calls on the project repo without -c safe.directory=*: ' + ', '.join(found))
    sys.exit(1)
print('test_git_safe_directory: ok')
