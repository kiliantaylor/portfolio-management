#!/usr/bin/env python3
"""Tests for session_log.py + run.py: the stand-in transcript for cloud threads with no transcript on disk (2026-12-08)."""
import testenv  # first: a test never touches the live thread-guard record
import datetime as dt, glob, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
R = []


def check(name, ok, detail=''):
    R.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {detail}'))


def env(log, projects=True, **kw):
    e = dict(os.environ, THREAD_GUARD_LOG_DIR=log, HOME=log, **kw)  # HOME: open_cards_stop keeps its block count there
    for k in ('CLAUDE_CODE_PROJECTS_SESSION', 'THREAD_GUARD_WAKE_LOG'): e.pop(k, None)
    if projects: e['CLAUDE_CODE_PROJECTS_SESSION'] = '1'
    return e


def run(cmd, ev, e):
    p = subprocess.run([sys.executable] + cmd, input=json.dumps(ev), capture_output=True, text=True, env=e)
    out = p.stdout.strip()
    if not out: return None
    for line in out.splitlines():
        try: d = json.loads(line)
        except ValueError: continue
        h = d.get('hookSpecificOutput') or {}
        if h.get('permissionDecision') == 'deny': return h['permissionDecisionReason']
        if h.get('additionalContext'): return 'CONTEXT ' + h['additionalContext']
    return None


def sl(ev, e): return run([os.path.join(HERE, 'session_log.py')], ev, e)


def chk(script, ev, e): return run([os.path.join(HERE, 'run.py'), script], ev, e)


def ev(kind, tool, inp, pid='p1', sid='s1', resp='ok', **kw):
    d = {'hook_event_name': kind, 'session_id': sid, 'prompt_id': pid, 'transcript_path': '', 'tool_name': tool,
         'tool_input': inp, 'tool_use_id': 'tu_' + os.urandom(4).hex()}
    if kind != 'PreToolUse': d['tool_response'] = resp
    d.update(kw)
    return d


def call(tool, inp, e, pid='p1', sid='s1', resp='ok', checks=(), **kw):
    """One tool call as hooks.json runs it: session_log + checks (PreToolUse), then session_log (PostToolUse) if allowed."""
    pre = ev('PreToolUse', tool, inp, pid, sid, **kw)
    r = sl(pre, e)
    for c in checks:
        r = r or chk(c, pre, e)
    if not r: sl(dict(pre, hook_event_name='PostToolUse', tool_response=resp), e)
    return r


def wake_cmd(body): return "python3 " + os.path.join(HERE, 'session_log.py') + " wake <<'WAKE_END'\n" + body + "\nWAKE_END"


def iso(sec_ago): return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=sec_ago)).strftime('%Y-%m-%dT%H:%M:%SZ')


def kilian(text, cid='cmsg_01KILIANAAAAAAAAAA', ago=5):
    return (f'<wake reason="mention" current-time="{iso(ago)}"><project><thread ts="cmsg_T">'
            f'<message trigger="true" from="human" trust="principal" author="Kilian" id="{cid}">{text}</message>'
            '</thread></project></wake>')


def ran(cmd, e, pid, sid='s1', **kw):
    """The command between its hooks, as in a thread: what it prints."""
    pre = ev('PreToolUse', 'Bash', {'command': cmd}, pid, sid, **kw); sl(pre, e)
    out = subprocess.run(['bash', '-c', cmd], capture_output=True, text=True, env=dict(e, CLAUDE_CODE_SESSION_ID=sid)).stdout
    sl(dict(pre, hook_event_name='PostToolUse', tool_response={'stdout': out, 'stderr': ''}), e)
    return out


def rows(path):
    try: return [json.loads(l) for l in open(path)]
    except OSError: return []


def main():
    log = tempfile.mkdtemp(prefix='tglog_')
    e = env(log)

    # --- WAKE LOG: first call of a turn refused once, then the wake is logged and parsed ---
    r = call('Bash', {'command': 'ls'}, e)
    check('wake log: first call of a turn without a logged wake gets the note (check rebuild 12-20)', r and r.startswith('CONTEXT WAKE LOG'), r)
    check('wake log: the refusal names the exact command', r and "session_log.py wake <<'WAKE_END'" in r, r)
    r = call('Bash', {'command': 'ls'}, e)
    check('wake log: asked once per turn, the second call goes through', r is None, r)
    r = call('Bash', {'command': wake_cmd(kilian('how is it going?'))}, e, pid='p2')
    check('wake log: the wake-log command itself is never refused', r is None, r)
    L = rows(os.path.join(log, 's1.jsonl'))
    wk = [x for x in L if x['type'] == 'user' and isinstance(x['message']['content'], str)]
    check('wake log: the wake is a user line holding the wake text', wk and '<wake' in wk[-1]['message']['content'], wk)
    logged_cmd = [b['input'] for x in L if x['type'] == 'assistant' for b in x['message']['content']][-1]
    check('wake log: the wake call itself is logged without the pasted text', logged_cmd == {'command': 'session_log.py wake'}, logged_cmd)
    r = call('Bash', {'command': 'ls'}, e, pid='p2')
    check('wake log: after logging, the turn runs free', r is None, r)
    r = call('Bash', {'command': 'ls'}, e, pid='p3', agent_id='a1')
    check('wake log: a subagent is never asked', r is None, r)

    # --- 2026-12-24: the wake counts however the command was written, once, and never as "logged" when nothing was kept ---
    logw = tempfile.mkdtemp(prefix='tglog_'); ew = env(logw)
    held = lambda pid: [x for x in rows(os.path.join(logw, 's1.jsonl')) if x['promptId'] == pid and isinstance(x['message']['content'], str)]
    for n, (what, c) in enumerate({'plain': '{}', 'a variable before it': 'H=1; {}', 'after another heredoc': "cat > /dev/null <<'X'\na\nX\n{}"}.items()):
        out = ran(c.format(wake_cmd(kilian('why?', f'cmsg_W{n}'))), ew, f'w{n}')
        check(f'wake log, {what}: recorded once with its turn', 'Wake logged' in out and len(held(f'w{n}')) == 1, (out, held(f'w{n}')))
    ran('H=1; ' + wake_cmd(kilian('why?', 'cmsg_W9')), ew, 'w9', agent_id='a1'); call('Bash', {'command': 'ls'}, ew, pid='w9')
    check("wake log: a helper's is dropped", not held('w9'), held('w9'))
    def halves(cmd, pid, between=()):   # another call's hooks run while the command has not ended
        pre = ev('PreToolUse', 'Bash', {'command': cmd}, pid); sl(pre, ew)
        subprocess.run(['bash', '-c', cmd], capture_output=True, text=True, env=dict(ew, CLAUDE_CODE_SESSION_ID='s1'))
        for b in between: sl(b, ew)
        return dict(pre, hook_event_name='PostToolUse', tool_response={'stdout': 'Wake logged.', 'stderr': ''})
    other = lambda cmd, pid, **kw: [ev(k, 'Bash', {'command': cmd}, pid, **kw) for k in ('PreToolUse', 'PostToolUse')]
    sl(halves('H=1; ' + wake_cmd(kilian('why?', 'cmsg_W10')), 'w10', other('ls', 'w10', agent_id='a1') + other('grep wake session_log.py; echo wake', 'w10', agent_id='a1')), ew)
    check("wake log: a helper's call that ends first takes nothing", len(held('w10')) == 1, held('w10'))
    halves('H=1; ' + wake_cmd(kilian('why?', 'cmsg_W11')), 'w11')   # its PostToolUse never came
    for b in other('ls', 'w12') + other('grep x session_log.py; echo wake', 'w12'): sl(b, ew)
    check('wake log: what a call left behind is not written under a later turn', not held('w12'), held('w12'))
    p = subprocess.run([sys.executable, os.path.join(HERE, 'session_log.py'), 'wake'], input=kilian('x'), capture_output=True, text=True, env={k: v for k, v in ew.items() if k != 'CLAUDE_CODE_SESSION_ID'}).stdout
    check('wake log: with no session id it says NOT LOGGED', p.startswith('NOT LOGGED'), p)

    # --- server answers listing threads and messages are kept whole (the merge gate replays them); other results are cut ---
    big, log2 = 'x' * 40000, tempfile.mkdtemp(prefix='tglog_')
    e2 = env(log2)
    call('Bash', {'command': wake_cmd(kilian('go'))}, e2, sid='s9')
    call('mcp__hearthbot__read_thread', {'thread_id': 'cmsg_A'}, e2, sid='s9', resp=big)
    call('Bash', {'command': 'cat big'}, e2, sid='s9', resp=big)
    L = rows(os.path.join(log2, 's9.jsonl'))
    res = [b for x in L if x['type'] == 'user' and isinstance(x['message']['content'], list) for b in x['message']['content'] if b.get('type') == 'tool_result']
    check('log: a read_thread answer is kept whole', len(res[-2]['content']) == 40000, len(res[-2]['content']))
    check('log: other results are still cut', len(res[-1]['content']) < 40000 and 'chars cut' in res[-1]['content'], len(res[-1]['content']))

    # --- a refused attempt is also kept in the shared folder, for the merge gate's project-wide replay ---
    shared = tempfile.mkdtemp(prefix='tgshared_')
    e3 = env(tempfile.mkdtemp(prefix='tglog_'), THREAD_GUARD_SHARED=shared)
    call('Bash', {'command': wake_cmd(kilian('go'))}, e3, sid='s8')
    r = call('mcp__hearthbot__post_message', {'text': 'I wrote it to multiple_remark.json.'}, e3, sid='s8', checks=('wording_check.py',))
    import glob as _g
    files = _g.glob(os.path.join(shared, 'refusals', '*', 's8.jsonl'))
    # check rebuild (Kilian card 2026-12-20): a fuzzy wording match is a note here (the pre-send audit holds the post), the
    # call goes through and nothing is kept as refused
    check('check rebuild: a fuzzy wording refusal reaches the session as a note, not a refusal',
          bool(r) and r.startswith('CONTEXT thread-guard note') and not files, (r, files))
    # Kilian 2026-12-21 "why are you allowed to ignore the notes": an exact-word use is refused and kept as refused
    call('Bash', {'command': wake_cmd(kilian('go'))}, e3, sid='s9')
    r = call('mcp__hearthbot__post_message', {'text': 'The figure is close enough.'}, e3, sid='s9', checks=('wording_check.py',))
    files = _g.glob(os.path.join(shared, 'refusals', '*', 's9.jsonl'))
    check('exact-word wording rule: refused, and the attempt is kept as refused',
          bool(r) and 'EXACT-WORD RULE' in r and not r.startswith('CONTEXT') and bool(files), (r, files))
    call('Bash', {'command': wake_cmd(kilian('go on', cid='cmsg_01KILIANSHARED'))}, e3, sid='s7')
    r = call('Bash', {'command': 'rm -rf /mnt/project-files/valuation/runs/NVDA'}, e3, sid='s7', checks=('data_delete_check.py',))
    files = _g.glob(os.path.join(shared, 'refusals', '*', 's7.jsonl'))
    kept = rows(files[0]) if files else []
    check('shared refusals: a refused attempt is kept with its input and marked refused',
          bool(r) and kept and kept[0]['message']['content'][0]['input'] == {'command': 'rm -rf /mnt/project-files/valuation/runs/NVDA'} and kept[1]['message']['content'][0]['is_error'], (r, kept))
    r = call('Bash', {'command': 'ls'}, env(log, projects=False), pid='p4')
    check('wake log: not asked outside a project session', r is None, r)
    tp = os.path.join(log, 'real.jsonl')
    open(tp, 'w').write(json.dumps({'type': 'user', 'message': {'content': 'hi'}}) + '\n')
    r = call('Bash', {'command': 'ls'}, e, pid='p5', transcript_path=tp)
    check('wake log: not asked when a transcript is on disk', r is None, r)
    check('a transcript on disk: nothing is logged for it', len(rows(os.path.join(log, 's1.jsonl'))) == len(L) + 2,
          len(rows(os.path.join(log, 's1.jsonl'))))  # the p2 ls only (the subagent has its own file); since the check rebuild
    # (Kilian card 2026-12-20) the wake-log ask is a note, so no refusal record is written for it
    # false blocks 12-17: the wake log with the turn's other first calls chained after it counts as the wake log
    r = call('Bash', {'command': wake_cmd(kilian('next one')) + '\ncd /tmp && git status | head'}, e, pid='p9',
             checks=('answer_first.py',))
    check('wake log: a wake log followed by more commands is not refused', r is None, r)
    L2 = rows(os.path.join(log, 's1.jsonl'))
    check('wake log: the chained form logs the wake', 'next one' in [x for x in L2 if x['type'] == 'user'
          and isinstance(x['message']['content'], str)][-1]['message']['content'], L2[-3:])
    logged_cmd = [b['input'] for x in L2 if x['type'] == 'assistant' for b in x['message']['content']][-1]
    check('wake log: the chained call is logged as the wake plus its own commands',
          logged_cmd == {'command': 'session_log.py wake\ncd /tmp && git status | head'}, logged_cmd)
    r = call('Bash', {'command': wake_cmd(kilian('find other files')) + '\ncd /mnt/project-files && git status'}, e,
             pid='p9', checks=('answer_first.py',))
    check('wake log: pasted wake text after a chained wake log does not trip the folder-search check', r is None, r)
    r = call('Bash', {'command': wake_cmd(kilian('x')) + '\ncd /mnt/project-files && grep -rn foo .'}, e, pid='p9',
             checks=('answer_first.py',))
    check('run.py: a real search after the wake is still refused', r and 'WHOLE-MOUNT' in r, r)
    check('subagent calls go to <session>/subagents/agent-<id>.jsonl',
          len(rows(os.path.join(log, 's1', 'subagents', 'agent-a1.jsonl'))) == 2)

    e9 = env(log)
    asked = [call('Bash', {'command': 'ls'}, e9, sid='s9', pid=f'n{i}') for i in range(4)]
    check('wake log: a session that never logs a wake is asked twice, then left alone',
          [bool(a) for a in asked] == [True, True, False, False], asked)

    # --- thread_guard REPLY FIRST through run.py, on the log ---
    e2 = env(log)
    w = kilian('where are we?', cid='cmsg_01KILIANBBBBBBBBBB', ago=90)
    call('Bash', {'command': wake_cmd(w)}, e2, sid='s2', pid='q1')
    r = call('Bash', {'command': 'ls'}, e2, sid='s2', pid='q1', checks=('thread_guard.py',))
    check('thread_guard: Kilian 90 s ago, no reply -> REPLY FIRST refuses (binding again 12-21: "THIS WAS A GLOBAL (!!) RULE")',
          r and 'REPLY FIRST' in r and not r.startswith('CONTEXT thread-guard note'), r)
    call('mcp__hearthbot__post_message', {'text': 'Checking the logs now.'}, e2, sid='s2', pid='q1', checks=('thread_guard.py',))
    r = call('Bash', {'command': 'ls'}, e2, sid='s2', pid='q1', checks=('thread_guard.py',))
    check('thread_guard: after a logged reply the call goes through', r is None, r)
    r = call('Bash', {'command': 'ls'}, e2, sid='s2', pid='q1', checks=('answer_first.py',))
    check('answer_first: reads the log too (replied -> allowed)', r is None, r)

    # --- open_cards_stop: a card out earlier this turn holds the status line ---
    e4 = env(log)
    call('Bash', {'command': wake_cmd(kilian('pick one', cid='cmsg_01KILIANEEEEEEEEEE'))}, e4, sid='s4', pid='c1')
    call('mcp__hearthbot__request_decision', {'question': 'Which?', 'options': [{'label': 'A'}, {'label': 'B'}]}, e4,
         sid='s4', pid='c1', resp=[{'type': 'text', 'text': '{"message_id": "cmsg_01CARDAAAAAAAAAAAA"}'}])
    r = call('mcp__hearthbot__post_message', {'text': 'Done.'}, e4, sid='s4', pid='c1', checks=('open_cards_stop.py',))
    check('open_cards_stop: a line after a card in the same turn gets a note (check rebuild 12-20)',
          r and r.startswith('CONTEXT thread-guard note') and 'OPEN CARDS' in r, r)
    call('Bash', {'command': wake_cmd('<wake><message from="human" trust="principal" trigger="true" id="cmsg_01TAP">'
                                      'Kilian picked A on cmsg_01CARDAAAAAAAAAAAA</message></wake>')}, e4, sid='s4', pid='c2')
    r = call('mcp__hearthbot__post_message', {'text': 'Applied A.'}, e4, sid='s4', pid='c2', checks=('open_cards_stop.py',))
    check('open_cards_stop: after the logged tap on the only card, the reply goes out', r is None, r)

    # --- model_work_check sees the thread (a logged wake) ---
    import model_work_check as mw
    check('model_work_check: thread_state finds the logged wake', mw.thread_state(os.path.join(log, 's4.jsonl'))[0])

    # --- usage_log from the log ---
    root = tempfile.mkdtemp(prefix='tgroot_')
    os.makedirs(os.path.join(root, 'valuation'))
    open(os.path.join(root, 'valuation', 'RULES.md'), 'w').write('x')
    big = 'x' * 40000
    call('Read', {'file_path': '/x/big.py'}, e2, sid='s2', pid='q1', resp={'file': {'content': big}})
    env5 = dict(e2, USAGE_ROOT=root, THREAD_GUARD_USAGE_EVERY_S='0')
    sl(ev('PostToolUse', 'Bash', {'command': 'true'}, 'q1', 's2'), env5)
    out = glob.glob(os.path.join(root, 'usage', 'sessions', '*', 's2.json'))
    u = json.load(open(out[0])) if out else {}
    check('usage_log: a summary is written from the log (PostToolUse, throttled)', bool(out), out)
    check('usage_log: a binding refusal is counted (REPLY FIRST, binding again 12-21)', u.get('refusals', {}).get('REPLY FIRST') == 1, u.get('refusals'))
    check('usage_log: big results keep their full size', any(b['chars'] > 40000 for b in u.get('big', [])), u.get('big'))
    check('usage_log: marked as hook log without token counts', u.get('source') == 'thread-guard-log' and not u.get('models'), u.get('source'))
    stop = {'hook_event_name': 'Stop', 'session_id': 's2', 'transcript_path': ''}
    os.remove(out[0])
    run([os.path.join(HERE, 'run.py'), 'usage_log.py'], stop, dict(e2, USAGE_ROOT=root))
    check('usage_log: Stop through run.py writes it too', os.path.exists(out[0]))

    # --- caps ---
    call('Write', {'file_path': '/x/y', 'content': 'y' * 100000}, e2, sid='s2', pid='q1')
    last = rows(os.path.join(log, 's2.jsonl'))[-2]
    check('long inputs are cut in the log', len(json.dumps(last)) < 40000, len(json.dumps(last)))

    # --- hooks.json: every check runs through run.py; session_log.py on Pre, Post and PostFailure ---
    H = json.load(open(os.path.join(HERE, 'checks.json')))['hooks']
    cmds = [(k, x['command']) for k, L in H.items() for m in L for x in m['hooks'] if 'command' in x]
    bad = [c for k, c in cmds if 'session_log.py' not in c and '/hooks/run.py" ' not in c]
    check('hooks.json: every check goes through run.py', not bad, bad)
    miss = [c for k, c in cmds if not os.path.exists(os.path.join(HERE, c.split()[-1].strip('"').split('/')[-1]))]
    check('hooks.json: every script named exists', not miss, miss)
    check('hooks.json: session_log.py on PreToolUse, PostToolUse, PostToolUseFailure',
          {k for k, c in cmds if 'session_log.py' in c} == {'PreToolUse', 'PostToolUse', 'PostToolUseFailure'})
    check('hooks.json: session_log.py runs first on PreToolUse', 'session_log.py' in H['PreToolUse'][0]['hooks'][0]['command'])

    shutil.rmtree(log, ignore_errors=True); shutil.rmtree(root, ignore_errors=True)
    print(f'{sum(R)}/{len(R)} passed')
    sys.exit(0 if all(R) else 1)


def stable_cases():
    """12-18: a refusal's command names the running copy's own script, with sync folder names globbed; a bad name is refused."""
    import session_log as SL
    p = SL.stable('wording_check.py')
    assert glob.glob(p) and p.endswith('/wording_check.py'), p   # allow: an existing script
    assert not glob.glob(SL.stable('no_such_check.py'))          # refuse: a missing one resolves to nothing
    assert SL.re.sub(r'/plugins/synced/[^/]+/thread-guard[^/]*/', '/plugins/synced/*/thread-guard*/',
                     '/root/.claude/plugins/synced/a1/thread-guard~g2/x.py') == '/root/.claude/plugins/synced/*/thread-guard*/x.py'
    print('OK stable paths')


def self_update_cases():
    """12-18: a session's loaded copy is brought up to the newest synced copy beside it; the override and wake commands work
    when a glob matches two copies."""
    import session_log as SL, tempfile, subprocess, shutil
    root = tempfile.mkdtemp()
    def copy(name, ver, body):
        c = os.path.join(root, 'plugins', 'synced', 'org_x', name)
        os.makedirs(os.path.join(c, 'hooks')); os.makedirs(os.path.join(c, '.claude-plugin'))
        open(os.path.join(c, '.claude-plugin', 'plugin.json'), 'w').write(json.dumps({'version': ver}))
        open(os.path.join(c, 'hooks', 'wording_check.py'), 'w').write(body)
        return c
    old, new = copy('thread-guard~g2', '0.2.95', 'OLD'), copy('thread-guard', '0.2.97', 'NEW')
    oh = os.path.join(old, 'hooks')
    assert SL.newest_copy(oh) == new and len(SL.synced_copies(oh)) == 2
    os.environ.pop('THREAD_GUARD_NO_SELF_UPDATE', None)
    assert SL.self_update(oh) == new                                            # allow: older loaded copy is updated
    assert open(os.path.join(oh, 'wording_check.py')).read() == 'NEW'
    assert SL.code_version(old) == (0, 2, 97) and SL.copy_version(old) == (0, 2, 95)
    assert SL.self_update(oh) is None                                           # refuse: already up to date, no second copy
    assert SL.self_update(os.path.join(new, 'hooks')) is None                   # refuse: the newest copy never copies over itself
    assert SL.self_update(HERE) is None                                         # refuse: the settings repo is not a synced copy
    os.environ['THREAD_GUARD_NO_SELF_UPDATE'] = '1'
    open(os.path.join(new, '.claude-plugin', 'plugin.json'), 'w').write(json.dumps({'version': '0.2.100'}))
    assert SL.self_update(oh) is None                                           # refuse: switched off (tests)
    del os.environ['THREAD_GUARD_NO_SELF_UPDATE']
    assert SL._vtuple('0.2.100') > SL._vtuple('0.2.99')                        # versions compare as numbers, not text
    open(os.path.join(new, 'hooks', 'wording_check.py'), 'w').write('NEWER')
    assert SL.sync_all(oh) == [old] and open(os.path.join(oh, 'wording_check.py')).read() == 'NEWER'   # allow: sync by hand
    assert SL.sync_all(oh) == []
    # 12-21: the PreToolUse sync brings an older copy that is NOT the loaded one up too (the glob runs it by name order)
    open(os.path.join(new, 'hooks', 'probe.txt'), 'w').write('NEW')
    open(os.path.join(old, 'hooks', 'probe.txt'), 'w').write('OLD')
    os.remove(os.path.join(old, 'hooks', SL.SYNC_MARK))
    env = os.environ.pop('THREAD_GUARD_NO_SELF_UPDATE', None)
    try: assert SL.sync_all_quiet(os.path.join(new, 'hooks')) == [old]
    finally:
        if env is not None: os.environ['THREAD_GUARD_NO_SELF_UPDATE'] = env
    assert open(os.path.join(old, 'hooks', 'probe.txt')).read() == 'NEW'                    # allow: unloaded older copy synced
    os.environ['THREAD_GUARD_NO_SELF_UPDATE'] = '1'
    try: assert SL.sync_all_quiet(oh) == []                                                   # refuse: switched off (tests)
    finally:
        if env is None: os.environ.pop('THREAD_GUARD_NO_SELF_UPDATE', None)
        else: os.environ['THREAD_GUARD_NO_SELF_UPDATE'] = env
    lock = os.path.join(oh, '.sync_lock'); open(lock, 'w').close()
    open(os.path.join(new, '.claude-plugin', 'plugin.json'), 'w').write(json.dumps({'version': '0.2.101'}))
    assert SL.self_update(oh) is None and os.path.exists(lock)                 # refuse: another process is copying
    os.utime(lock, (0, 0)); SL.self_update(oh)
    assert not os.path.exists(lock)                                             # a stale lock is cleared
    shutil.rmtree(root)
    # a glob over two copies passes the second copy's path first
    assert SL.cli_args(['/a/thread-guard~g2/hooks/wording_check.py', 'allow-next', '--why', 'x'], 'wording_check.py') == ['allow-next', '--why', 'x']
    assert SL.cli_args(['allow-next', 'wording_check.py'], 'wording_check.py') == ['allow-next', 'wording_check.py']
    d = tempfile.mkdtemp()
    env = dict(os.environ, CARD_CHECK_LOG=os.path.join(d, 'ov.jsonl'), THREAD_GUARD_LOG_DIR=d, THREAD_GUARD_NO_SELF_UPDATE='1')
    for script, sub in (('wording_check.py', 'allow-next'), ('card_check.py', 'allow-ungated')):
        p = os.path.join(HERE, script)
        r = subprocess.run([sys.executable, p, p, sub, '--why', 'quoting Kilian verbatim for this test case'],
                           capture_output=True, text=True, env=env)
        assert r.returncode == 0 and 'Logged' in r.stdout, (script, r.stdout[-200:], r.stderr[-200:])
    r = subprocess.run([sys.executable, os.path.join(HERE, 'session_log.py'), os.path.join(HERE, 'session_log.py'), 'sync'],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0 and 'newest' in r.stdout, r.stdout[-200:]
    # 12-18: sync lists each copy's synced version and the code it holds, so a stale-looking version file is explained
    root2 = tempfile.mkdtemp()
    for n_, v_, mk_ in (('thread-guard~g3', '0.2.99', None), ('thread-guard', '0.2.97', '0.2.98')):
        c_ = os.path.join(root2, 'plugins', 'synced', 'o', n_); os.makedirs(c_ + '/hooks'); os.makedirs(c_ + '/.claude-plugin')
        json.dump({'version': v_}, open(c_ + '/.claude-plugin/plugin.json', 'w'))
        shutil.copy(os.path.join(HERE, 'session_log.py'), c_ + '/hooks/session_log.py')
        if mk_: open(c_ + '/hooks/.synced_version', 'w').write(mk_)
    r = subprocess.run([sys.executable, os.path.join(root2, 'plugins/synced/o/thread-guard~g3/hooks/session_log.py'), 'sync'],
                       capture_output=True, text=True, env=env)
    assert 'Brought 1' in r.stdout and 'thread-guard: synced as 0.2.97, code 0.2.99' in r.stdout, r.stdout   # allow: stale copy updated
    assert open(os.path.join(root2, 'plugins/synced/o/thread-guard/hooks/.synced_version')).read() == '0.2.99'
    shutil.rmtree(root2)
    print('OK self-update and two-copy globs')


def kilian_note_cases():
    """Kilian 2026-12-21 "why are you not LISTENING TO ME": every wake with his message prompts undoing steps taken on a reading
    he corrects; a message quoting no line also gets the which-post prompt. No word matching, so unseen phrasings act alike."""
    d = tempfile.mkdtemp()
    e = env(d)
    def wake(body):
        r = subprocess.run([sys.executable, os.path.join(HERE, 'session_log.py'), 'wake'], input=body, capture_output=True,
                           text=True, env=e)
        return r.stdout
    msg = lambda b, i='cmsg_X1': f'<wake><message trigger="true" from="human" trust="principal" id="{i}">{b}</message></wake>'
    quoted = msg('<!-- reply 1 -->\n> The interest build is already done and checked, so dropping it now saves nothing.\n\nno that was in reply to this')
    o = wake(quoted)
    check('quoted correction: correction note only', o.startswith('Wake logged.') and 'undo it in this turn' in o and 'quotes no line' not in o, o)
    call('Bash', {'command': wake_cmd(msg('stop', 'cmsg_READ1'))}, e, sid='rd1')
    r = subprocess.run([sys.executable, os.path.join(HERE, 'session_log.py'), 'wake'], input=msg('stop', 'cmsg_READ1'), capture_output=True,
                       text=True, env=dict(e, CLAUDE_CODE_SESSION_ID='rd1')).stdout
    check('a wake with his message asks whether he ordered a stop', 'STOP ORDER? (RULES 41)' in r, r)
    H = f'python3 {HERE}/stop_check.py '
    call('Bash', {'command': H + 'halt'}, e, sid='rd1', checks=('stop_check.py',))
    r = call('Bash', {'command': 'python3 x.py'}, e, sid='rd1', checks=('stop_check.py',))
    check('a halt the session set refuses the next change', r and r.startswith('STOP'), r)
    call('Bash', {'command': wake_cmd(msg('go on', 'cmsg_READ2'))}, e, sid='rd1', checks=('stop_check.py',))
    call('Bash', {'command': H + 'resume'}, e, sid='rd1', checks=('stop_check.py',))
    r = call('Bash', {'command': 'python3 x.py'}, e, sid='rd1', checks=('stop_check.py',))
    check('his go on lifts it', not r, r)
    o = wake(msg("no because you're wasting my time and making unfounded assumptions"))
    check('unquoted pushback: both notes', 'undo it in this turn' in o and 'quotes no line' in o, o)
    for b in ("wait, you got that wrong", "you're misreading me", "why did you withdraw it?", "I never asked for that",
              "no need, go ahead"):
        o = wake(msg(b))
        check('unseen phrasing gets both notes: ' + b, 'undo it in this turn' in o and 'quotes no line' in o, o)
    o = wake('<relay from="coordinator"><cited id="cmsg_Y" author="user" name="Kilian">&gt; a line\n\nfix</cited><note>do it</note></relay>')
    check('cited Kilian message in a relay counts (escaped quote)', 'undo it in this turn' in o and 'quotes no line' not in o, o)
    o = wake('<relay from="coordinator"><cited id="cmsg_Y2" author="user" name="Kilian">nah man i need a solution</cited></relay>')
    check('cited unquoted copy: correction note, no which-post note', 'undo it in this turn' in o and 'quotes no line' not in o, o)
    for b in ('<wake><relay from="coordinator"><note>no, start the thread</note></relay></wake>', 'pr event: checks passed',
              '<wake><message from="agent" trust="relay">no reply needed</message></wake>'):
        o = wake(b)
        check('no Kilian message: no note', 'undo it' not in o and 'quotes no line' not in o, o)
    o = wake(msg('ok', 'cmsg_Z9'))
    check('unconfirmed-id note still comes first', o.index('cmsg_Z9') < o.index('Kilian wrote.'), o)
    shutil.rmtree(d)


if __name__ == '__main__':
    sys.path.insert(0, HERE)
    stable_cases()
    self_update_cases()
    kilian_note_cases()
    main()
