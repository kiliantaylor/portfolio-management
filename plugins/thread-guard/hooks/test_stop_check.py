"""Tests for stop_check.py (RULES 41).  python3 plugins/thread-guard/hooks/test_stop_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = ''  # each case below is its own thread; new_machine() names one
import session_log, stop_check as S

CHANGES = [('Bash', {'command': 'python3 build.py'}), ('Bash', {'command': 'ls; rm b'}), ('Bash', {'command': 'cat a > b'}), ('Edit', {}), ('Write', {}),
           ('Agent', {}), ('Agent', {'subagent_type': 'thread-guard:approach-reviewer'}), ('mcp__memory__memory_write', {}), ('mcp__claude-artifacts__publish_version', {}), ('mcp__hearthbot__start_remote_control', {})]
FREE = [('mcp__hearthbot__post_message', {}), ('Agent', {'subagent_type': 'thread-guard:pre-send-auditor'}), ('Read', {}), ('Grep', {}), ('TaskStop', {}), ('SubagentHandback', {}), ('mcp__memory__memory_read', {}),
        ('Bash', {'command': 'git log -3'}), ('Bash', {'command': S.HOW + ' resume'}), ('Bash', {'command': S.HOW + ' halt'})]


class Log:
    def __init__(self): self.p = os.path.join(tempfile.mkdtemp(), 's.jsonl')

    def add(self, role, c):
        with open(self.p, 'a') as f: f.write(json.dumps({'type': role, 'message': {'role': role, 'content': c}}) + '\n')
        return self

    def him(self, t): return self.add('user', f'<message trigger="true" from="human" trust="principal" author="Kilian" id="c">{t}</message>')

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
    b = Log(); b.p = a.p; b.add('user', 'status'); assert b.held() and S.wake_note(b.p) == S.STANDS
    b.run('resume'); assert go('resume').startswith('The halt stands') and b.held() and os.path.exists(f)
    b.him('go on').run('resume'); assert go('resume') == 'Resumed.\n' and not os.path.exists(f) and not b.held()
    os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = 'cse_y'; assert not Log().held()  # another thread's halt is not this one's
    os.environ['CLAUDE_CODE_REMOTE_SESSION_ID'] = ''


def test():
    new_machine(); assert f'`{S.HOW} halt`' in S.NOTE and '{' not in S.NOTE
    for said in ('stop', 'why did that happen stop it', 'THERE IS NO STOPPING WORK', 'size Micron for me'):  # no word halts anything
        assert not Log().him(said).held(), said
    L = Log().him('stop').run('halt'); assert L.held()
    assert L.held(L.p[:-6] + '/subagents/agent-1.jsonl')  # its subagents too
    L.run('resume'); assert L.held()  # no new message of his: the halt stands
    L.him('did you already push?'); assert L.held() and S.wake_note(L.p) == S.STANDS
    L.him('go on').run('resume'); assert not L.held() and S.wake_note(L.p) == S.NOTE
    L.run('halt'); assert L.held()  # and again
    L.add('user', '<message trigger="true" from="agent" trust="relay" id="a">go on</message>').run('resume'); assert L.held()  # not him
    for c in (f'{S.HOW} halt && pkill -f run.py', f'cd /x && {S.HOW} halt', f"python3 session_log.py wake <<'W'\nx\nW\n{S.HOW} halt"):
        assert (S.check('Bash', {'command': c}, Log().him('stop').p) or '').startswith('RUN IT ALONE'), c  # never "set" and not read back
    assert not S.check('Bash', {'command': 'x'}, '/nonexistent.jsonl') and not S.check('Bash', {'command': 'x'}, '')
    ev = {'hook_event_name': 'PreToolUse', 'tool_name': 'Edit', 'tool_input': {}, 'transcript_path': L.p, 'session_id': 's'}
    out = subprocess.run([sys.executable, os.path.join(HERE, 'run.py'), 'stop_check.py'], input=json.dumps(ev), capture_output=True, text=True).stdout
    assert '"deny"' in out and 'STOP (RULES 41' in out, out
    H = json.load(open(os.path.join(HERE, 'checks.json')))['hooks']
    assert [g['matcher'] for g in H['PreToolUse'] if 'stop_check.py' in json.dumps(g)] == ['.*']
    print('stop_check tests passed')


if __name__ == '__main__': test()
