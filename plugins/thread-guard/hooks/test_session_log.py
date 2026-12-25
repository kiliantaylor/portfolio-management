#!/usr/bin/env python3
"""Tests for session_log.py + run.py: the stand-in transcript for cloud threads with no transcript on disk (2026-12-08)."""
import testenv  # first: a test never touches the live thread-guard record
import glob, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
R = []


def check(name, ok, detail=''):
    R.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {detail}'))


def env(log, projects=True, **kw):
    e = dict(os.environ, THREAD_GUARD_LOG_DIR=log, HOME=log, **kw)
    for k in ('CLAUDE_CODE_PROJECTS_SESSION',): e.pop(k, None)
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


def rows(path):
    try: return [json.loads(l) for l in open(path)]
    except OSError: return []


def main():
    log = tempfile.mkdtemp(prefix='tglog_')
    e = env(log)

    # --- the first call of a turn writes where it began, once, with nothing he wrote in it, and nobody is asked for anything ---
    r = [call('Bash', {'command': 'ls'}, e) for _ in range(3)]
    marks = lambda sid='s1', d=log: [x for x in rows(os.path.join(d, sid + '.jsonl')) if x['type'] == 'user' and isinstance(x['message']['content'], str)]
    check('a turn: marked once, its calls go with no note', r == [None] * 3 and len(marks()) == 1 and re.fullmatch(r'<wake source="thread-guard-log" current-time="[^"]+"></wake>', marks()[0]['message']['content']), (r, marks()))
    call('Bash', {'command': 'ls'}, e, pid='p2', agent_id='a1'); check('a helper marks no turn', len(marks()) == 1)
    call('mcp__hearthbot__post_message', {'text': 'x'}, e, pid='p2'); check('the next turn: a second mark, before its first call', len(marks()) == 2 and rows(os.path.join(log, 's1.jsonl'))[-3] == marks()[-1], marks())
    ps = [subprocess.Popen([sys.executable, os.path.join(HERE, 'session_log.py')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=e) for _ in range(3)]
    [p.communicate(json.dumps(ev('PreToolUse', 'Read', {'file_path': '/x'}, 'p2b'))) for p in ps]; check('calls of one batch: one mark', len(marks()) == 3, marks())
    call('Bash', {'command': 'ls'}, env(log, projects=False), sid='s0'); check('outside a project session: none', not marks('s0'))
    old = subprocess.run([sys.executable, os.path.join(HERE, 'session_log.py'), 'wake'], input='<wake>his words</wake>', capture_output=True, text=True, env=e).stdout
    check('a session that still runs the old command is told to leave it out, and nothing is kept', 'Not needed any more' in old and 'his words' not in open(os.path.join(log, 's1.jsonl')).read(), old)
    tp = os.path.join(log, 'real.jsonl'); open(tp, 'w').write(json.dumps({'type': 'user', 'message': {'content': 'hi'}}) + '\n')
    n = len(rows(os.path.join(log, 's1.jsonl'))); call('Bash', {'command': 'ls'}, e, pid='p5', transcript_path=tp)
    check('a transcript on disk: nothing is logged for it', len(rows(os.path.join(log, 's1.jsonl'))) == n)
    check('subagent calls go to <session>/subagents/agent-<id>.jsonl', len(rows(os.path.join(log, 's1', 'subagents', 'agent-a1.jsonl'))) == 2)

    # --- server answers listing threads and messages are kept whole (the merge gate replays them); other results are cut ---
    big, log2 = 'x' * 40000, tempfile.mkdtemp(prefix='tglog_')
    e2 = env(log2)
    call('mcp__hearthbot__read_thread', {'thread_id': 'cmsg_A'}, e2, sid='s9', resp=big)
    call('Bash', {'command': 'cat big'}, e2, sid='s9', resp=big)
    L = rows(os.path.join(log2, 's9.jsonl'))
    res = [b for x in L if x['type'] == 'user' and isinstance(x['message']['content'], list) for b in x['message']['content'] if b.get('type') == 'tool_result']
    check('log: a read_thread answer is kept whole', len(res[-2]['content']) == 40000, len(res[-2]['content']))
    check('log: other results are still cut', len(res[-1]['content']) < 40000 and 'chars cut' in res[-1]['content'], len(res[-1]['content']))

    # --- a refused attempt is also kept in the shared folder, for the merge gate's project-wide replay ---
    shared = tempfile.mkdtemp(prefix='tgshared_')
    e3 = env(tempfile.mkdtemp(prefix='tglog_'), THREAD_GUARD_SHARED=shared)
    card = lambda t: {'question': t, 'options': [{'label': 'Yes', 'consequence': 'It runs.'}, {'label': 'No', 'consequence': 'Nothing changes.'}], 'reason': 'It passed.'}
    kept_ = lambda sid: glob.glob(os.path.join(shared, 'refusals', '*', sid + '.jsonl'))
    C_ = 'mcp__hearthbot__request_decision'
    r = call(C_, card('1. I wrote it to multiple_remark.json?'), e3, sid='s8', checks=('wording_check.py',))
    check('a fuzzy wording refusal of a card reaches the session as a note', bool(r) and r.startswith('CONTEXT thread-guard note') and not kept_('s8'), r)
    r = call(C_, card('1. The figure is close enough?'), e3, sid='s9', checks=('wording_check.py',))   # Kilian 2026-12-21 "why are you allowed to ignore the notes"
    check('an exact-word rule on a card: refused, and the attempt is kept as refused', bool(r) and 'EXACT-WORD RULE' in r and not r.startswith('CONTEXT') and bool(kept_('s9')), r)
    r = call('mcp__hearthbot__post_message', {'text': 'The figure is close enough.'}, e3, sid='s6', checks=('wording_check.py',))
    check('the same in a chat message goes', r is None, r)
    r = call('Bash', {'command': 'rm -rf /mnt/project-files/valuation/runs/NVDA'}, e3, sid='s7', checks=('data_delete_check.py',))
    files = kept_('s7')
    kept = rows(files[0]) if files else []
    check('shared refusals: a refused attempt is kept with its input and marked refused',
          bool(r) and kept and kept[0]['message']['content'][0]['input'] == {'command': 'rm -rf /mnt/project-files/valuation/runs/NVDA'} and kept[1]['message']['content'][0]['is_error'], (r, kept))
    e2 = env(log)
    call('mcp__hearthbot__post_message', {'text': 'Checking the logs now.'}, e2, sid='s2', pid='q1')
    r = call('Bash', {'command': 'rm -rf /mnt/project-files/valuation/runs/NVDA'}, e2, sid='s2', pid='q1', checks=('data_delete_check.py',))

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
    check('usage_log: a refusal is counted', sum(u.get('refusals', {}).values()) == 1, u.get('refusals'))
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


if __name__ == '__main__':
    sys.path.insert(0, HERE)
    stable_cases()
    self_update_cases()
    main()
