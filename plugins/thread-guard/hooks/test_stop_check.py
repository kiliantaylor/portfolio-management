"""Tests for stop_check.py (RULES 41).  python3 plugins/thread-guard/hooks/test_stop_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import datetime as dt, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = ''  # each case below is its own thread; new_machine() names one
import session_log, stop_check as S

CHANGES = [('Bash', {'command': 'python3 build.py'}), ('Bash', {'command': 'ls; rm b'}), ('Bash', {'command': 'cat a > b'}), ('Edit', {}), ('Write', {}),
           ('Agent', {}), ('Agent', {'subagent_type': 'thread-guard:approach-reviewer'}), ('mcp__memory__memory_write', {}), ('mcp__claude-artifacts__publish_version', {}), ('mcp__hearthbot__start_remote_control', {})]
FREE = [('mcp__hearthbot__post_message', {}), ('Agent', {'subagent_type': 'thread-guard:pre-send-auditor'}), ('Read', {}), ('Grep', {}), ('TaskStop', {}), ('SubagentHandback', {}), ('mcp__memory__memory_read', {}),
        ('Bash', {'command': 'git log -3'}), ('Bash', {'command': S.HOW + ' resume'}), ('Bash', {'command': S.HOW + ' halt'})]


class Log:
    t = -600   # each row is a second after the one before; his messages are what the server returned

    def __init__(self): self.p = os.path.join(tempfile.mkdtemp(), 's.jsonl')

    def add(self, role, c):
        Log.t += 2; self.at = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=Log.t)).strftime('%Y-%m-%dT%H:%M:%S.000Z')
        with open(self.p, 'a') as f: f.write(json.dumps({'type': role, 'timestamp': self.at, 'message': {'role': role, 'content': c}}) + '\n')
        return self

    def him(self, t):
        self.add('assistant', [])
        with open(os.environ['KILIAN_LOG'], 'a') as f: f.write(json.dumps({'id': f'cmsg_{Log.t}', 'at': self.at, 'body': t}) + '\n')
        return self

    def run(self, w): return self.add('assistant', [{'type': 'tool_use', 'id': 'u', 'name': 'Bash', 'input': {'command': f'{S.HOW} {w}'}}])

    def held(self, path=None):
        r = [bool(S.check(t, i, path or self.p)) for t, i in CHANGES]
        assert len(set(r)) == 1, r
        for t, i in FREE: assert not S.check(t, i, self.p), (t, i)
        return r[0]


def new_machine():
    """The halt outlives the record it was set in, through the real commands."""
    os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = 'cse_x'; os.environ['CLAUDE_CODE_SESSION_ID'] = 'm1'
    f = S.held_file(); assert f.startswith(os.environ['THREAD_GUARD_SHARED']), f
    go = lambda w: subprocess.run([sys.executable, os.path.join(HERE, 'stop_check.py'), w], capture_output=True, text=True).stdout
    a = Log(); a.p = session_log.main_log({}); a.him('stop').run('halt'); assert go('halt').startswith('Halt set') and os.path.exists(f) and a.held()
    os.remove(a.p)  # a new machine: the record is gone, the thread and the shared folder are the same
    b = Log(); b.p = a.p; b.add('user', 'status'); assert b.held()
    b.run('resume'); assert go('resume').startswith('The halt stands') and b.held() and os.path.exists(f)
    Log.t = 60; b.him('go on').run('resume'); assert go('resume') == 'Resumed.\n' and not os.path.exists(f) and not b.held()
    os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = 'cse_y'; assert not Log().held()  # another thread's halt is not this one's
    os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = ''


def timed():
    """Kilian 2026-12-28 9:31 AM Pacific: "pause until 11am"; at 11:00 the lock still refused every step."""
    real, him = S.now, lambda d, h, m=0, s=0: dt.datetime(2026, *d, h, m, s, tzinfo=S.ZoneInfo('America/Los_Angeles')).astimezone(dt.timezone.utc)
    def at(L, t, w):   # a halt or resume run at this time
        L.run(w); rows = open(L.p).read().splitlines(); r = json.loads(rows[-1]); r['timestamp'] = t.strftime('%Y-%m-%dT%H:%M:%S.000Z')
        open(L.p, 'w').write('\n'.join(rows[:-1] + [json.dumps(r)]) + '\n'); return L
    def held(L, t): S.now = lambda: t; return L.held()
    D, E = (12, 28), (12, 29)
    try:
        for w in ('halt --until "2026-12-28 11:00"', "halt --until '2026-12-28T11:00'", 'halt --until=2026-12-28T11:00'):
            L = at(Log(), him(D, 9, 31), w)
            assert held(L, him(D, 9, 32)) and held(L, him(D, 10, 59, 59)) and not held(L, him(D, 11)) and not held(L, him(E, 9)), w
        L = at(Log(), him(D, 9, 31), 'halt --until "2026-12-28 11:00"'); S.now = lambda: him(D, 10)
        assert 'Dec 28, 11:00 AM PST' in S.check('Edit', {}, L.p)
        at(L, him(D, 10), 'halt'); assert held(L, him(D, 11)) and held(L, him(E, 9))  # a later stop with no end wins
        L = at(at(Log(), him(D, 9, 31), 'halt --until "2026-12-28 11:00"'), him(D, 10), 'halt --until "2026-12-28 13:00"')
        assert held(L, him(D, 11)) and not held(L, him(D, 13))  # and one with a later end
        at(L, him(D, 14), 'halt'); assert held(L, him(D, 14, 1))  # a new stop after the first has ended
        for w in ('halt', 'halt --until', 'halt --until 11am', 'halt --until 11:00', 'halt --until "2026-12-28"', 'halt --until "2026-13-40 11:00"', 'halt --until "2026-12-28 09:00"'):
            assert held(at(Log(), him(D, 9, 31), w), him(E, 23)), w  # no end, an unclear one, one already past: it holds until he writes
        L = at(Log(), him((7, 1), 9), 'halt --until "2026-07-01 11:00"'); assert held(L, him((7, 1), 10, 59)) and not held(L, him((7, 1), 11))  # summer time
        L = at(Log(), him((10, 31), 20), 'halt --until "2026-11-01 01:30"')  # 1:30 comes twice that night: the later one
        t = dt.datetime(2026, 11, 1, 9, 30, tzinfo=dt.timezone.utc); assert held(L, t - dt.timedelta(minutes=1)) and not held(L, t)
        assert S.check('Bash', {'command': S.HOW + ' halt --until "2026-12-28 11:00" && ls'}, L.p).startswith('RUN IT ALONE')
    finally: S.now = real
    # through the real commands, on a new machine: only the file is left
    os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = 'cse_z'; f = S.held_file()
    go = lambda *w: subprocess.run([sys.executable, os.path.join(HERE, 'stop_check.py'), *w], capture_output=True, text=True).stdout
    end = (dt.datetime.now(S.ZoneInfo(S.HIS_ZONE)) + dt.timedelta(days=1)).replace(second=0, microsecond=0)
    try:
        out = go('halt', '--until', end.strftime('%Y-%m-%d %H:%M')); assert 'opens by itself' in out, out
        assert held(Log(), end - dt.timedelta(seconds=1)) and not held(Log(), end)
        assert 'NO END TIME SET' in go('halt', '--until', '11am') and held(Log(), end)
        go('halt', '--until', end.strftime('%Y-%m-%d %H:%M')); assert 'NO END' not in go('halt') and held(Log(), end)  # the later stop clears the file's end
    finally: S.now = real; os.remove(f); os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = ''


def test():
    new_machine(); timed()
    for said in ('stop', 'why did that happen stop it', 'THERE IS NO STOPPING WORK', 'size Micron for me'):  # no word halts anything
        assert not Log().him(said).held(), said
    L = Log().him('stop').run('halt'); assert L.held()
    assert L.held(L.p[:-6] + '/subagents/agent-1.jsonl')  # its subagents too
    L.run('resume'); assert L.held()  # no new message of his: the halt stands
    L.him('did you already push?'); assert L.held()
    L.him('go on').run('resume'); assert not L.held()
    L.run('halt'); assert L.held()  # and again
    L.add('user', '<message trigger="true" from="agent" trust="relay" id="a">go on</message>').run('resume'); assert L.held()  # not him
    for c in (f'{S.HOW} halt && pkill -f run.py', f'cd /x && {S.HOW} halt'):
        assert (S.check('Bash', {'command': c}, Log().him('stop').p) or '').startswith('RUN IT ALONE'), c  # never "set" and not read back
    assert not S.check('Bash', {'command': 'x'}, '/nonexistent.jsonl') and not S.check('Bash', {'command': 'x'}, '')
    ev = {'hook_event_name': 'PreToolUse', 'tool_name': 'Edit', 'tool_input': {}, 'transcript_path': L.p, 'session_id': 's'}
    out = subprocess.run([sys.executable, os.path.join(HERE, 'run.py'), 'stop_check.py'], input=json.dumps(ev), capture_output=True, text=True).stdout
    assert '"deny"' in out and 'STOP (RULES 41' in out, out
    H = json.load(open(os.path.join(HERE, 'checks.json')))['hooks']
    assert [g['matcher'] for g in H['PreToolUse'] if 'stop_check.py' in json.dumps(g)] == ['.*']
    print('stop_check tests passed')


if __name__ == '__main__': test()
