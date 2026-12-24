"""RULES 57: wait_notice passes on a wait or stall of a running process once, and nothing of a process that has ended.
python3 test_wait_notice.py"""
import testenv  # first: a test never touches the live thread-guard record
import contextlib, io, json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wait_notice as W
W.WAITS = tempfile.mkdtemp()


def run(ev='{}'):
    o = io.StringIO(); sys.stdin = io.StringIO(ev)
    with contextlib.redirect_stdout(o): W.main()
    t = o.getvalue().strip(); return json.loads(t)['hookSpecificOutput']['additionalContext'] if t else ''


def note(name, **k):
    with open(f'{W.WAITS}/{name}.json', 'w') as f: json.dump(k, f)


me = os.getpid(); start = open(f'/proc/{me}/stat').read().rsplit(')', 1)[1].split()[19]
assert run() == ''
note('a-wait', pid=me, pid_start=start, at=1, text='WAITING for "rebuild"')
assert run('{"agent_id": "h"}') == ''  # a helper neither sees it nor uses it up
assert 'WAITING for "rebuild"' in run() and run() == ''             # once
note('a-7', pid=me, pid_start=start, at=2, text='STALLED STEP 3'); m = run(); assert 'STALLED STEP 3' in m and 'rebuild' not in m
note('a-wait', pid=me, pid_start=start, at=3, text='WAITING for "publish"'); assert 'publish' in run()  # a new wait of the same run
p = subprocess.Popen(['true']); p.wait(); note('b', pid=p.pid, pid_start=1, at=1, text='gone'); assert run() == ''
note('c', pid=me, pid_start=5, at=1, text='number used again'); assert run() == ''
open(f'{W.WAITS}/d.json', 'w').write('{'); assert run() == ''
# the shape valuation/runlock.py writes, when the project folder is here
V = os.environ.get('PT_VALUATION_DIR', '/mnt/project-files/valuation')
if os.path.exists(f'{V}/runlock.py'):
    sys.path.insert(0, V); import runlock
    if hasattr(runlock, 'notice'): runlock.NOTICES = W.WAITS; runlock.notice('REAL'); assert 'REAL' in run(); runlock.notice(None); assert run() == ''
print('test_wait_notice: ok')
