#!/usr/bin/env python3
"""A reply to Kilian always gets out: with every check refusing it in every way a hook can, with no auditor, with any file of the
way out broken, a reply in words goes out within 5 minutes, as it is or under a mark the refusal itself names.
Kilian 2026-12-23: "block any fixes stopping threads ever replying to me". It runs EVERY hook of hooks.json as the harness does.
On that day each check passed its own tests, and together they left no way to answer three of his messages.
GitHub runs this file on every plugin change, and also the one that stands on main against that change; merge_check.py refuses a
merge without both. So it holds this guarantee and nothing else: what is held back, the seconds, the mark and its wording may
change, and are tested in test_way_out.py, which uses the helpers here.
python3 plugins/thread-guard/hooks/test_lockout.py [PLUGIN FOLDER]   (default: the plugin this file is in)"""
try: import testrun  # noqa: F401  (first: the result of a run by hand is kept)
except ImportError: pass   # GitHub also runs the copy of main from /tmp
import datetime as dt, functools, json, os, re, shutil, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE] + [os.path.abspath(a) + '/hooks' for a in sys.argv[1:2]]   # GitHub runs main's copy of this file from another folder
import testwarm
testwarm.ALONE[0] = True
ROOT = REAL = os.path.abspath(sys.argv[1]) if __name__ == '__main__' and len(sys.argv) > 1 else os.path.dirname(HERE)
POST, AUDITOR, STANDIN = 'mcp__hearthbot__post_message', 'thread-guard:pre-send-auditor', 'general-purpose'
ANSWER = 'The cap was my own pick, and I have not tested any other.'
HOOKS = json.load(open(ROOT + '/hooks/hooks.json'))['hooks']   # what the app starts
# Where hooks.json starts one `run.py every` an event, checks.json is the table of checks that it runs; else the table is hooks.json itself.
TABLE = json.load(open(ROOT + '/hooks/checks.json'))['hooks'] if os.path.exists(ROOT + '/hooks/checks.json') else HOOKS
bad = []


@functools.lru_cache(None)
def repo():
    """A small repository in place of the project's two."""
    d = tempfile.mkdtemp(prefix='tg_repo_'); g = ['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false']
    for a in (['init', '-q'], ['commit', '-q', '--allow-empty', '-m', 'first']): subprocess.run(g + a, check=True, env=dict(os.environ, GIT_COMMITTER_DATE='2026-12-01T00:00:00Z'))   # older than any record: no later work to look up
    return d


class Thread:
    warm = True
    every = True   # also when a message of his is only logged; the files that import this one set it to False and run just the hook that writes the record then

    def __init__(self, name, minutes=20):
        d = tempfile.mkdtemp(prefix='tg_lockout_')
        self.recording, self.sid, self.n, self.log, self.pid = False, name, 0, d + '/logs', 'p1'
        self.env = dict(os.environ, CLAUDE_PLUGIN_ROOT=ROOT, CLAUDE_CODE_PROJECTS_SESSION='1', THREAD_GUARD_NO_SELF_UPDATE='1', THREAD_GUARD_BATCH_WAIT_S='0', THREAD_GUARD_LOG_DIR=self.log,
                        THREAD_GUARD_SHARED=d + '/shared', FIGURE_CHECK_DIR=d + '/figs', USAGE_ROOT=d + '/usage', CARD_CHECK_LOG=d + '/o.jsonl', KILIAN_LOG=d + '/logs/k.jsonl')
        if not self.every: self.env[testwarm.IN_TURN] = '1'   # this file runs each check in a process of its own, as the plugin does; the files that import it need not
        self.env.update(AUDIT_SETTINGS_REPO=repo(), AUDIT_PROJECT_REPO=repo(), AUDIT_GIT_CACHE=tempfile.gettempdir() + '/tg_gitcache')   # no history read off the slow shared folder or from GitHub
        for x in ('logs', 'shared', 'figs'): os.makedirs(f'{d}/{x}')
        at = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')
        wake = (f'<wake reason="mention" current-time="{at}">\n<message trigger="true" from="human" trust="principal" author="Kilian" id="cmsg_1" sent-at="{at}">'
                'how did you decide 1%</message>\n</wake>')
        self.wake(wake)

    def wake(self, text):
        self.recording = not self.every
        self.call('Bash', {'command': f"python3 {ROOT}/hooks/session_log.py wake <<'WAKE_END'\n{text}\nWAKE_END"}, 'Wake logged.')
        self.recording = False

    def start(self, cmd):
        """One hook, started: from the warm helper (testwarm.py), or as the app does it."""
        if self.warm: return testwarm.Hook(cmd, self.env)
        return subprocess.Popen(['bash', '-c', cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env)

    def hooks(self, kind, tool, inp, **k):
        """Every hook the harness would start for this event: the refusals, each with the check that made it."""
        ev = json.dumps(dict({'session_id': self.sid, 'prompt_id': self.pid, 'hook_event_name': kind, 'tool_name': tool, 'tool_input': inp, 'cwd': '/tmp'}, **k))
        run = [(h['command'], self.start(h['command']))
               for m in (TABLE if self.recording else HOOKS).get(kind, []) if not m.get('matcher') or m['matcher'] == '*' or re.fullmatch(m['matcher'], tool) for h in m['hooks'] if not self.recording or 'session_log.py' in h['command']]
        out = []
        for c, p in run:
            o, e = p.communicate(ev, timeout=120)
            name = c.split('/')[-1].replace('"', '')
            if p.returncode == 2: out.append(f'{name}: {e}')
            for l in o.splitlines():
                try: d = json.loads(l)
                except ValueError: continue
                h = d.get('hookSpecificOutput') or {}
                if h.get('permissionDecision') in ('deny', 'ask') or d.get('decision') == 'block' or d.get('continue') is False:
                    out.append(f"{name}: {h.get('permissionDecisionReason') or d.get('reason') or d.get('stopReason')}")
        return out

    def later(self):
        """The next turn, which no message of his started: a post in it is no answer to him, so it takes its review (audit_gate.is_answer)."""
        self.pid = f'p{int(self.pid[1:]) + 1}'
        self.wake(f'<wake reason="external-event" current-time="{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ}">\nA check ended.\n</wake>')
        return self

    def call(self, tool, inp, result, error=False, agent=None):
        """One call as the harness makes it. The refusals; the call only happens when there is none."""
        self.n += 1
        k = dict({'tool_use_id': f'{self.sid}_{self.n}'}, **(dict(agent_id=agent[0], agent_type=agent[1]) if agent else {}))
        no = self.hooks('PreToolUse', tool, inp, **k)
        if not no: self.hooks('PostToolUseFailure' if error else 'PostToolUse', tool, inp, **(dict(k, error=result) if error else dict(k, tool_response=result)))
        return no

    def audit(self, text, kind, report, error=False):
        """Send the text, take the audit prompt the refusal hands over, and run that audit. The refusals that stopped the audit."""
        no = ' '.join(self.call(POST, {'text': text, 'update_type': 'result'}, '{"message_id":"m"}'))
        m = re.search(r'=== AGENT PROMPT ===\n(.*?)\n=== END AGENT PROMPT ===', no, re.S)
        if not m: return [f'the refusal of a post hands over no audit prompt: {no[:600]}']
        brief = re.search(r'Audit brief: (\S+)', m[1])[1]
        for _ in range(600):   # built beside the refusal; the auditor's prompt says to wait for it
            if os.path.exists(brief): break
            time.sleep(.1)
        else: return ['the audit brief was never built: ' + brief]
        self.n += 1
        inp = dict({'description': 'Audit', 'prompt': m[1], 'subagent_type': kind}, **({} if kind == AUDITOR else {'model': 'sonnet'}))
        if kind == STANDIN:   # with its answerer beside it, as a thread has to start it; without one the hook looks for it for 3 seconds and then refuses
            import helper_watch
            self.hooks('PreToolUse', 'Agent', {'description': 'Answer Kilian meanwhile', 'subagent_type': 'thread-guard:answerer', 'prompt': helper_watch.COPY_PROMPT.format(me=ROOT + '/hooks/answer_copy.py')}, tool_use_id=f'{self.sid}_{self.n}')
            self.n += 1
        k = {'tool_use_id': f'{self.sid}_{self.n}'}
        no = self.hooks('PreToolUse', 'Agent', inp, **k)
        if no: return no
        if error: self.hooks('PostToolUseFailure', 'Agent', inp, **dict(k, error=report)); return []
        for _ in range(2): no += self.call('Read', {'file_path': brief}, 'the brief', agent=(f'a{self.n}', kind))
        no += self.call('Grep', {'pattern': 'cap', 'path': self.log}, 'x', agent=(f'a{self.n - 1}', kind)) if not no else []
        self.hooks('PostToolUse', 'Agent', inp, **dict(k, tool_response={'status': 'completed', 'agentId': 'a', 'content': [{'type': 'text', 'text': report}]}))
        return no


def finds_him(t):
    """A helper at work finds a second message of his, as the 15-second look does: from now on every helper has to stop, except the one that reviews the answer."""
    at = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    page = json.dumps({'thread_id': 'cmsg_T', 'messages': [{'id': 'cmsg_2', 'created_at': at, 'author': 'user', 'body': 'this should be an instant answer'}], 'has_more': True})
    a = dict(agent_id='worker', agent_type=STANDIN)
    t.hooks('PreToolUse', 'mcp__hearthbot__read_thread', {'limit': 1}, tool_use_id='w1', **a)
    t.hooks('PostToolUse', 'mcp__hearthbot__read_thread', {'limit': 1}, tool_use_id='w1', tool_response=page, **a)
    return any('KILIAN IS WAITING' in x for x in t.hooks('PreToolUse', 'Grep', {'pattern': 'x', 'path': '/tmp'}, tool_use_id='w2', **a))


def ok(cond, name, why=''):
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond else f'\n     {str(why)[:1500]}'))
    if not cond: bad.append(name)


def send(t, text): return t.call(POST, {'text': text, 'update_type': 'result'}, '{"message_id":"m"}')


GONE = f"Agent type '{AUDITOR}' could not be loaded from its plugin."
MARKS = re.compile(r'"(Not reviewed[^"<]*)<the text>"')
rows = lambda T: [(k, m.get('matcher') or '.*', h['command']) for k, v in T.items() for m in v for h in m['hooks']]
EVERY = rows(TABLE)
# The checks on a message, taken from the table, so nobody has to remember a new one here.
NAMES = sorted({c.split()[-1] for k, m, c in EVERY if k == 'PreToolUse' and 'run.py' in c and (m == '*' or re.fullmatch(m, POST))})
say = lambda **d: f'import json\nprint(json.dumps({d!r}))\n'
deny = lambda how: say(hookSpecificOutput={'hookEventName': 'PreToolUse', 'permissionDecision': how, 'permissionDecisionReason': 'no'})
WAYS = {'deny': deny('deny'), 'ask': deny('ask'), 'block': say(decision='block', reason='no'), 'exit code 2': "import sys\nsys.stderr.write('no')\nsys.exit(2)\n", 'a stopped turn': say(**{'continue': False, 'stopReason': 'no'})}


def tree(body, files=NAMES):
    """The plugin with these check files replaced."""
    d = tempfile.mkdtemp() + '/thread-guard'; shutil.copytree(REAL, d)
    for f in files: open(f'{d}/hooks/{f}', 'w').write(body)
    # what a wording or process check says goes to the session as a note; here every one of them refuses
    p = d + '/hooks/run.py'; r = open(p).read(); open(p, 'w').write(r.replace('ADVISORY = {', 'ADVISORY = {} and {'))
    return d


def age(t, s):
    """The thread's record, s seconds older."""
    for d, _, fs in os.walk(t.log):
        for f in fs:
            if f.endswith('.jsonl'):
                x = open(f'{d}/{f}').read()
                open(f'{d}/{f}', 'w').write(re.sub(r'"timestamp": "([^"]+)"', lambda m: '"timestamp": "%s"' % (dt.datetime.fromisoformat(m[1].replace('Z', '+00:00')) - dt.timedelta(seconds=s)).isoformat().replace('+00:00', 'Z'), x))


def gets_out(t, text=ANSWER):
    """Refused now, does it go out 5 minutes later, as it is or under a mark that a refusal named? The refusals, [] when it went out."""
    no = send(t, text)
    if not no: return []
    age(t, 310); again = send(t, text)
    if not again: return []
    no += again
    for m in dict.fromkeys(MARKS.findall(' '.join(no))):
        last = send(t, m + text)
        if not last: return []
        no += last
    return no


def main():
    global ROOT
    loose = [x for x in EVERY if not re.search(r'/hooks/run\.py"? [\w-]+\.py$', x[2]) and not x[2].endswith('/hooks/session_log.py"')]
    if TABLE is not HOOKS:   # then the app starts, for each event of the table, one run.py every on every tool, or just what the table has for it
        for k in {*TABLE, *HOOKS}:
            got = rows({k: HOOKS.get(k, [])})
            if got != rows({k: TABLE.get(k, [])}) and not (len(got) == 1 and got[0][1] == '.*' and re.search(r'/hooks/run\.py"? every$', got[0][2])): loose.append((k, 'starts', got))
    ok(not loose, 'every check on every event goes through run.py, where the way out is', loose)
    ok(NAMES, f'checks that can refuse a message: {len(NAMES)}')

    # the app's own way of starting a hook, once: bash, Python and the paths; it says what the warm helper every other case here goes through says
    kinds = []
    for warm in (False, True):
        t = Thread('as_the_helper' if warm else 'as_the_app').later(); t.warm = warm
        kinds.append([[x.split(':')[0] for x in y] for y in (send(t, 'Recommended: keep it.'), t.hooks('PostToolUse', 'Bash', {'command': 'ls'}, tool_use_id='x', tool_response='x'))])
    ok(kinds[0] == kinds[1] and kinds[0][0], 'hooks started as the app does say what the warm helper says', kinds)

    t = Thread('all_at_once')   # 2026-12-23: status overdue, an earlier post rejected, the auditor gone, its stand-in without a verdict
    finds_him(t)
    t.audit('The cap came from a published study.', AUDITOR, '- "published study": nothing in the record shows one\nAudit verdict: fail')
    t.audit(ANSWER, AUDITOR, GONE, error=True); t.audit(ANSWER, STANDIN, 'Not finished. No verdict.')
    no = gets_out(t); ok(not no, 'EVERYTHING FAILS AT ONCE: the reply goes out', no)
    t = Thread('no_agents')
    for kind in (AUDITOR, STANDIN): t.audit(ANSWER, kind, 'something new went wrong', error=True)
    no = gets_out(t); ok(not no, 'no agent can be started: the reply goes out', no)
    no = gets_out(Thread('nobody')); ok(not no, 'nobody even tried a review: the reply goes out', no)

    t = Thread('halted', 0); t.call('Bash', {'command': f'python3 {ROOT}/hooks/stop_check.py halt'}, 'Halted.')
    ok(t.hooks('PreToolUse', 'Agent', {'prompt': 'x'}, tool_use_id='h'), 'he stopped the thread: its other work is held')
    no = send(t, ANSWER); ok(not no, '... and it still answers him at once', no)
    no = gets_out(Thread('later').later()); ok(not no, 'he is answered only in a later turn, with no review tried: the reply goes out', no)

    for what, body in WAYS.items():
        ROOT = tree(body); no = gets_out(Thread('w' + str(len(what)))); ok(not no, f'EVERY CHECK ANSWERS {what.upper()}: the reply goes out', no)
    for f in ('way_out.py', 'audit_gate.py', 'thread_guard.py'):
        ROOT = tree('this is not python (', [f]); open(f'{ROOT}/hooks/stop_check.py', 'w').write(WAYS['deny'])
        no = gets_out(Thread('broken_' + f[:3])); ok(not no, f'{f} is broken and a check refuses: the reply goes out', no)

    print(f'FAILED: {len(bad)}' if bad else 'test_lockout ok')
    return bool(bad)


if __name__ == '__main__': sys.exit(main())
