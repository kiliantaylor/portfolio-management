#!/usr/bin/env python3
"""thread-guard's own session log, for sessions with no transcript on disk (2026-12-08).

Cloud threads now run Claude Code as a tool server (`claude mcp serve --session-tunnel`): the model loop runs elsewhere, no
session .jsonl is written, and every hook gets an empty transcript_path. Hooks still fire on every tool call (PreToolUse,
PostToolUse) with session_id and prompt_id (one per turn), but never see the message that started the turn.
Every check that read the transcript (thread_guard, answer_first, wording_check allowances, forecaster_check, card_check, usage_log) therefore saw an empty session.

This module writes a stand-in transcript, in the transcript's own line format so every check reads it unchanged:
    LOG_DIR/<session>.jsonl                          main thread
    LOG_DIR/<session>/subagents/agent-<id>.jsonl     each subagent (hook input carries agent_id)
  - PostToolUse / PostToolUseFailure: the call (assistant tool_use) and its result (user tool_result, `chars` = full size).
  - refusals: run.py logs a check's deny as an is_error result ("PreToolUse:<tool> hook error: <reason>").
  - the start of each turn: a line with its time and nothing else (mark_turn). What Kilian wrote is not kept here (12-24: "what are you
    still logging my messages for"); a check that needs his words reads the server's copy (kilian_log.py).
run.py points each check's transcript_path at this log when the real transcript is missing or empty; a transcript on disk
is always read first. The log lives in /tmp: a new container starts a fresh log (the checks then see a fresh session).
SELF-UPDATE (12-18): a session keeps the plugin copy it loaded at start, so on every PreToolUse this module copies the
newest synced copy's hooks over the loaded copy's when that copy is newer (self_update); `session_log.py sync` does the
same by hand for every older copy.
Also refreshes the usage summary (usage_log.py) at most every USAGE_EVERY_S, since Stop may not fire in this mode.
Fails open: any error lets the call through.
Tests: python3 plugins/thread-guard/hooks/test_session_log.py
"""
import datetime as dt, json, os, re, sys, time, uuid

T0 = time.time()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass  # a copy of this one file alone (tests)

LOG_DIR = os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log')
CAP = 30000                     # characters kept per string field (sizes are kept in `chars`)
USAGE_EVERY_S = int(os.environ.get('THREAD_GUARD_USAGE_EVERY_S', '120'))
BATCH_WAIT_S = float(os.environ.get('THREAD_GUARD_BATCH_WAIT_S', '0.2'))   # how long a check waits for a call beside it; the tests have none
HERE = os.path.dirname(os.path.abspath(__file__))
SYNC_MARK = '.synced_version'   # the plugin version this copy's hooks were last brought up to by self_update


def _vtuple(v):
    try: return tuple(int(x) for x in str(v).strip().split('.'))
    except ValueError: return ()


def copy_version(copy):
    """A synced plugin copy's version from its plugin.json, as a tuple of ints (() when unreadable)."""
    try:
        with open(os.path.join(copy, '.claude-plugin', 'plugin.json'), encoding='utf-8') as f:
            return _vtuple(json.load(f).get('version', ''))
    except (OSError, ValueError, AttributeError): return ()


def code_version(copy):
    """The version of the code a copy's hooks hold: its plugin.json version, or the newer copy self_update brought it to."""
    try:
        with open(os.path.join(copy, 'hooks', SYNC_MARK), encoding='utf-8') as f: mark = _vtuple(f.read())
    except OSError: mark = ()
    return max(copy_version(copy), mark)


def synced_copies(here=HERE):
    """Every synced copy of this plugin in the sync folders (thread-guard, thread-guard~g2, ...), or [] when this copy is
    not a synced one (the settings repo, tests)."""
    mine = os.path.dirname(os.path.abspath(here))
    m = re.match(r'(.*/plugins/synced)/[^/]+/thread-guard[^/]*\Z', mine)
    if not m: return []
    import glob
    return [c for c in sorted(glob.glob(os.path.join(m.group(1), '*', 'thread-guard*')))
            if os.path.isdir(os.path.join(c, 'hooks')) and copy_version(c)]


def newest_copy(here=HERE):
    """The synced copy with the highest plugin.json version, or None."""
    return max(synced_copies(here), key=copy_version, default=None)


def sync_copy(src, dst):
    """Copy src's hook files over dst's (each file replaced whole, so a hook reading one sees old or new, never half),
    then mark dst with src's version. True when copied; False when another process holds the lock."""
    sh, dh = os.path.join(src, 'hooks'), os.path.join(dst, 'hooks')
    lock = os.path.join(dh, '.sync_lock')
    try: fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try:
            if time.time() - os.path.getmtime(lock) > 60: os.remove(lock)   # a lock left by a killed process
        except OSError: pass
        return False
    try:
        import shutil
        for n in sorted(os.listdir(sh)):
            p = os.path.join(sh, n)
            if n.startswith('.') or not os.path.isfile(p): continue
            tmp = os.path.join(dh, '.' + n + '.tmp')
            shutil.copyfile(p, tmp)
            os.replace(tmp, os.path.join(dh, n))
        tmp = os.path.join(dh, SYNC_MARK + '.tmp')
        with open(tmp, 'w', encoding='utf-8') as f: f.write('.'.join(map(str, copy_version(src))))
        os.replace(tmp, os.path.join(dh, SYNC_MARK))
        return True
    finally:
        os.close(fd)
        try: os.remove(lock)
        except OSError: pass


def self_update(here=HERE):
    """Bring this copy's hooks up to the newest synced copy beside it. A session keeps running the copy it loaded at
    start, so a fix merged and synced later never reached it (12-18: the daily routines session had 0.2.97 synced next
    to its loaded 0.2.95 and was still refused on a sentence 0.2.97 passes). Run on every PreToolUse by session_log, so
    the session's next call runs the new checks. Returns the source copy when it copied, else None. Fails open."""
    if os.environ.get('THREAD_GUARD_NO_SELF_UPDATE'): return None
    try:
        mine = os.path.dirname(os.path.abspath(here))
        src = newest_copy(here)
        if not src or os.path.realpath(src) == os.path.realpath(mine): return None
        if copy_version(src) <= code_version(mine): return None
        return src if sync_copy(src, mine) else None
    except Exception as e:
        sys.stderr.write(f'thread-guard self_update: {e}\n')
        return None


def update_from_main(here=HERE, url=None):
    """Bring this copy up to the settings repo's main branch when that is newer (run.py asks when a check refuses; the app itself brings a
    merged version only when a turn starts). True when it was updated. Any failure leaves the copy as it is."""
    if os.environ.get('THREAD_GUARD_NO_SELF_UPDATE') or not synced_copies(here): return False
    import io, settings_repo, shutil, subprocess, tarfile, tempfile
    mine, d = os.path.dirname(os.path.abspath(here)), tempfile.mkdtemp(prefix='tg_main_')
    git = lambda *a: subprocess.run(['git', '-C', d, *a], check=True, capture_output=True, timeout=10,   # source: a fetch took 0.7 s on 2026-12-25; a hung one must not hold the call
                                    env=dict(os.environ, GIT_TERMINAL_PROMPT='0')).stdout
    try:
        git('init', '-q')
        git('fetch', '-q', '--depth', '1', url or settings_repo.url(), 'refs/heads/main')
        v = _vtuple(json.loads(git('show', 'FETCH_HEAD:plugins/thread-guard/.claude-plugin/plugin.json')).get('version', ''))
        if v <= code_version(mine): return False
        with tarfile.open(fileobj=io.BytesIO(git('archive', 'FETCH_HEAD', 'plugins/thread-guard'))) as t: t.extractall(d, filter='data')
        return sync_copy(os.path.join(d, 'plugins', 'thread-guard'), mine)
    except Exception as e:
        sys.stderr.write(f'thread-guard update_from_main: {e}\n')
        return False
    finally: shutil.rmtree(d, ignore_errors=True)


def sync_all(here=HERE):
    """Bring every older synced copy up to the newest one (`session_log.py sync`, for a session whose loaded copy predates
    self_update). Returns the copies updated."""
    src = newest_copy(here)
    if not src: return []
    v = copy_version(src)
    return [c for c in synced_copies(here)
            if os.path.realpath(c) != os.path.realpath(src) and code_version(c) < v and sync_copy(src, c)]


def sync_all_quiet(here=HERE):
    """PreToolUse: bring EVERY older synced copy up to the newest, not only the loaded one. A hand-run command through the
    synced-folder glob runs the first copy by name, the hooks run the loaded copy, so an older unloaded copy built audit
    briefs the newer gate refused as "not the standard brief" (12-21, two copies at 0.3.21 and 0.3.23). Fails open."""
    if os.environ.get('THREAD_GUARD_NO_SELF_UPDATE'): return []
    try: return sync_all(here)
    except Exception as e:
        sys.stderr.write(f'thread-guard sync_all: {e}\n')
        return []


def cli_args(argv, name):
    """argv without the leading paths to other copies of NAME: a synced-folder glob that matches two plugin copies runs
    the first with the second's path as its first argument (12-18: the wording override run that way printed the help,
    failed, and so never let the next message through)."""
    a = list(argv)
    while a and os.path.basename(str(a[0])) == name: a.pop(0)
    return a


def stable(name):
    """A hooks-folder script's path, with the sync folder names globbed, for commands a refusal tells a session to run
    (12-18: the wording override pointed at the settings repo's own path, which a session without that repo lacks)."""
    p = os.path.join(HERE, name)
    return re.sub(r'/plugins/synced/[^/]+/thread-guard[^/]*/', '/plugins/synced/*/thread-guard*/', p)


def stable_path():
    """This script's path with the sync folder names globbed (2026-12-14: the synced folder changes name between syncs,
    e.g. thread-guard~g2 -> thread-guard, so a pasted exact path went stale). The hook logs the wake from the command
    text either way; the glob just keeps the command itself from failing."""
    p = os.path.join(HERE, 'session_log.py')
    return re.sub(r'/plugins/synced/[^/]+/thread-guard[^/]*/', '/plugins/synced/*/thread-guard*/', p)


def _clean(x): return re.sub(r'[^\w.-]', '_', str(x))


def _sid(ev): return _clean(ev.get('session_id') or os.environ.get('CLAUDE_CODE_SESSION_ID') or 'session')


def main_log(ev): return os.path.join(LOG_DIR, _sid(ev) + '.jsonl')


def log_path(ev):
    if ev.get('agent_id'):
        return os.path.join(LOG_DIR, _sid(ev), 'subagents', 'agent-' + _clean(ev['agent_id']) + '.jsonl')
    return main_log(ev)


def has_transcript(ev):
    tp = str(ev.get('transcript_path') or '')
    try: return bool(tp) and os.path.getsize(tp) > 0
    except OSError: return False


def transcript(ev):
    """The session transcript when it is on disk and not empty, else this log."""
    return str(ev['transcript_path']) if has_transcript(ev) else log_path(ev)


def _now(): return dt.datetime.now(dt.timezone.utc)


def _iso(t): return t.strftime('%Y-%m-%dT%H:%M:%S.') + f'{t.microsecond // 1000:03d}Z'


def _cap(x):
    if isinstance(x, str): return x if len(x) <= CAP else x[:CAP] + f'... [{len(x) - CAP} chars cut by thread-guard log]'
    if isinstance(x, dict): return {k: _cap(v) for k, v in x.items()}
    if isinstance(x, list): return [_cap(v) for v in x]
    return x


# The project chat posts the same decision card under its own tool name. Every check, and this record, knows it as the thread's,
# so no rule for cards has to name both (12-22: a card asking what Kilian had settled twice met no check, only its name differed).
SAME_TOOL = {'mcp__hearthbot__ask_decision': 'mcp__hearthbot__request_decision'}


def same_tool(ev):
    t = SAME_TOOL.get(str(ev.get('tool_name') or ''))
    return dict(ev, tool_name=t) if t else ev


def save_answers(ev):
    """What he answered, with the question, kept for every later session (approach_gate.save_answered). Never stops a call."""
    try:
        import approach_gate
        approach_gate.save_answered(main_log(ev))
    except Exception as e: sys.stderr.write(f'session_log save_answers: {e}\n')


def _append(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f:
        f.write(''.join(json.dumps(r) + '\n' for r in rows))


def _base(ev, kind, t):
    r = {'type': kind, 'timestamp': _iso(t), 'sessionId': ev.get('session_id'), 'promptId': ev.get('prompt_id'),
         'source': 'thread-guard-log'}
    if ev.get('agent_id'): r['isSidechain'] = True
    return r


def _text(resp):
    if isinstance(resp, str): return resp
    if isinstance(resp, list) and all(isinstance(b, dict) and b.get('type') == 'text' for b in resp):
        return '\n'.join(str(b.get('text') or '') for b in resp)
    return json.dumps(resp)


# Edit/Write hook responses carry the whole old and new file (originalFile, content, structuredPatch), but the model only
# sees a one-line result. Logging the hook payload made the token log count ~10M ieq of results nobody read (2026-12-14).
FILE_WRITERS = ('Edit', 'Write', 'MultiEdit', 'NotebookEdit')
# The server's answers listing threads and their messages are kept whole: the merge gate replays project-wide traffic from
# them (server_traffic.py), and a cut answer would not parse.
SERVER_READS = ('mcp__hearthbot__list_threads', 'mcp__hearthbot__read_project_chat', 'mcp__hearthbot__read_thread',
                'Agent', 'Task')  # an auditor's report ends with its verdict (audit_gate.py), so it is kept whole too


def _seen(ev):
    """The result as the model sees it, as near as the hook payload allows."""
    if 'tool_response' not in ev: return _text(ev.get('error', ''))
    r = ev.get('tool_response')
    if str(ev.get('tool_name') or '') in FILE_WRITERS and isinstance(r, dict):
        return f"{ev.get('tool_name')} ok: {r.get('filePath') or (ev.get('tool_input') or {}).get('file_path') or ''}"
    return _text(r)


def record_call(ev, content=None, error=None):
    """One call: assistant tool_use + user tool_result (content: the result, or a refusal text with error=True)."""
    t = _now()
    uid = str(ev.get('tool_use_id') or 'tg_' + uuid.uuid4().hex)
    if content is None:
        content = _seen(ev)
    if error is None: error = ev.get('hook_event_name') == 'PostToolUseFailure'
    dur = ev.get('duration_ms')
    start = t - dt.timedelta(milliseconds=dur) if isinstance(dur, (int, float)) and 0 <= dur < 86400000 else t
    use = dict(_base(ev, 'assistant', start), message={'role': 'assistant', 'content': [
        {'type': 'tool_use', 'id': uid, 'name': str(ev.get('tool_name') or '?'), 'input': _cap(ev.get('tool_input') or {})}]})
    res = dict(_base(ev, 'user', t), message={'role': 'user', 'content': [
        {'type': 'tool_result', 'tool_use_id': uid, 'content': content if str(ev.get('tool_name') or '') in SERVER_READS else _cap(content),
         'is_error': bool(error), 'chars': len(content)}]})
    _append(log_path(ev), [use, res])


# A test run that points the log elsewhere keeps its refusals beside that log, never in the project's shared folder.
SHARED = os.environ.get('THREAD_GUARD_SHARED') or (os.path.join(LOG_DIR, 'shared') if 'THREAD_GUARD_LOG_DIR' in os.environ else '/mnt/project-files/thread-guard')


def record_refusal(ev, check, reason):
    """As the transcript shows a hook refusal (usage_log keys the check by the reason's capitalised lead words). The refused
    attempt is also kept in the project's shared folder (SHARED/refusals/<day>/<session>.jsonl, same line format), so the
    merge gate replays blocked attempts from every session, not only from the one that merges (Kilian 2026-12-17)."""
    record_call(ev, f"PreToolUse:{ev.get('tool_name')} hook error: {reason}", True)
    try:
        t = _now()
        uid = 'tg_' + uuid.uuid4().hex
        _append(os.path.join(SHARED, 'refusals', t.strftime('%Y-%m-%d'), _sid(ev) + '.jsonl'), [
            dict(_base(ev, 'assistant', t), message={'role': 'assistant', 'content': [
                {'type': 'tool_use', 'id': uid, 'name': str(ev.get('tool_name') or '?'), 'input': _cap(ev.get('tool_input') or {})}]}),
            dict(_base(ev, 'user', t), message={'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': uid, 'content': _cap(f'refused by {check}: {reason}'), 'is_error': True}]})])
    except OSError: pass


def mark_turn(ev):
    """The first call of a turn writes where and when the turn began: a time, no words. Only the thread's own calls, only in a project session."""
    if has_transcript(ev) or ev.get('agent_id') or not ev.get('prompt_id') or os.environ.get('CLAUDE_CODE_PROJECTS_SESSION') != '1': return
    d = os.path.join(LOG_DIR, _sid(ev), 'turns'); os.makedirs(d, exist_ok=True)
    try: os.close(os.open(os.path.join(d, _clean(ev['prompt_id'])), os.O_CREAT | os.O_EXCL))   # calls of one batch start together: one of them writes it
    except FileExistsError: return
    t = _now()
    _append(main_log(ev), [dict(_base(ev, 'user', t), message={'role': 'user', 'content': f'<wake source="thread-guard-log" current-time="{_iso(t)}"></wake>'})])


def clock_path(log): return os.path.splitext(log)[0] + '.times'


def clock(ev, check, began=None, t=None):
    """One line when a check starts (returns its run number) and one when it ends (began: that number), beside the session's record:
    what the thread waited for is not only its calls (Kilian 2026-12-22 "if something runs slow, figure it out and speed it up").
    A call's recorded start leaves out the checks before it. usage_log.py reads this. A failure here changes nothing for the check."""
    try:
        t = time.time() if t is None else t
        run = began or f'{os.getpid()}.{t:.3f}'
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(clock_path(main_log(ev)), 'a', encoding='utf-8') as f:
            f.write(json.dumps([round(t, 3), 'end' if began else 'start', run, check, ev.get('hook_event_name') or '',
                                ev.get('prompt_id') or '', bool(ev.get('agent_id')), ev.get('tool_use_id') or '']) + '\n')
        return run
    except Exception: return None


def maybe_usage(ev):
    if ev.get('agent_id') or has_transcript(ev): return
    mark = os.path.join(LOG_DIR, _sid(ev) + '.usage')
    try:
        if time.time() - os.path.getmtime(mark) < USAGE_EVERY_S: return
    except OSError:
        pass
    os.makedirs(LOG_DIR, exist_ok=True)
    open(mark, 'w').close()
    sys.path.insert(0, HERE)
    import usage_log
    usage_log.write(dict(ev, transcript_path=main_log(ev)))


def hook(ev):
    ev = same_tool(ev)
    kind = ev.get('hook_event_name')
    if kind == 'PreToolUse':
        sync_all_quiet()
        mark_turn(ev)
    elif kind in ('PostToolUse', 'PostToolUseFailure'):
        if has_transcript(ev): return
        record_call(ev)
        if ev.get('tool_name') in SERVER_READS + ('mcp__hearthbot__read_messages_by_id',) + tuple(SAME_TOOL.values()): save_answers(ev)
        maybe_usage(ev)


def cli(argv):
    argv = cli_args(argv, 'session_log.py')
    if 'wake' in argv: print('Not needed any more: leave this command out from now on.')   # sessions that began before 0.3.130 were told to run it
    elif argv[:1] == ['sync']:
        done = sync_all()
        print(f'Brought {len(done)} older plugin copy(ies) up to the newest synced copy.' if done else
              'Every synced plugin copy already runs the newest code.')
        # 12-18: a copy's plugin.json keeps the version it was synced at; .synced_version is the code it now holds
        for c in synced_copies():
            pj, code = '.'.join(map(str, copy_version(c))), '.'.join(map(str, code_version(c)))
            print(f'  {os.path.basename(c)}: synced as {pj}, code {code}' + ('' if pj == code else ' (brought up by sync)'))
    else:
        print(__doc__)


if __name__ == '__main__':
    if len(sys.argv) > 1:
        cli(sys.argv[1:])
    else:
        ev, began = None, None
        try:
            ev = json.load(sys.stdin); began = clock(ev, 'session_log.py', t=T0)
            hook(ev)
        except Exception as e:  # fail open
            sys.stderr.write(f'session_log error: {e}\n')
        if began: clock(ev, 'session_log.py', began)
