#!/usr/bin/env python3
"""thread-guard's own session log, for sessions with no transcript on disk (2026-12-08).

Cloud threads now run Claude Code as a tool server (`claude mcp serve --session-tunnel`): the model loop runs elsewhere, no
session .jsonl is written, and every hook gets an empty transcript_path. Hooks still fire on every tool call (PreToolUse,
PostToolUse) with session_id and prompt_id (one per turn), but never see the wake (Kilian's message) that started the turn.
Every check that read the transcript (thread_guard, answer_first, open_cards_stop, model_work_check,
wording_check allowances, forecaster_check, card_check, usage_log) therefore saw an empty session.

This module writes a stand-in transcript, in the transcript's own line format so every check reads it unchanged:
    LOG_DIR/<session>.jsonl                          main thread
    LOG_DIR/<session>/subagents/agent-<id>.jsonl     each subagent (hook input carries agent_id)
  - PostToolUse / PostToolUseFailure: the call (assistant tool_use) and its result (user tool_result, `chars` = full size).
  - refusals: run.py logs a check's deny as an is_error result ("PreToolUse:<tool> hook error: <reason>").
  - the wake: hooks cannot see it, so the session logs it itself as its first call of each turn:
        python3 <hooks>/session_log.py wake <<'WAKE_END'
        <the wake's opening <wake> line and its <message>, <relay>, <cited> lines, verbatim>
        WAKE_END
    It becomes a user line (the text the checks parse for Kilian's messages, taps and stops) stamped with the wake's
    current-time. The command saves what it read (save_wake) and the PostToolUse hook of that call writes the line (take_wake), so
    it counts however the command was written (2026-12-24: a pipe after it or a variable before it was not recognised, nothing was
    recorded, and his messages were answered as if nobody had asked). PreToolUse already writes it for a command it recognises.
    run.py lets that exact command through every other check. WAKE LOG: in a project session with no
    transcript, the first other call of a turn (new prompt_id) is refused once with the command to run; the second goes
    through, so a session that cannot run it is never stuck; after GIVE_UP asked turns with no wake ever logged (a session
    with no Bash) it stops asking.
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
GIVE_UP = 2                     # turns asked with no wake ever logged -> stop asking this session
USAGE_EVERY_S = int(os.environ.get('THREAD_GUARD_USAGE_EVERY_S', '120'))
BATCH_WAIT_S = float(os.environ.get('THREAD_GUARD_BATCH_WAIT_S', '0.2'))   # wake_needed waits up to 8 times this for a call beside it; the tests have none
HERE = os.path.dirname(os.path.abspath(__file__))
WAKE_CMD = re.compile(r"\A\s*python3\s+\S*session_log\.py\s+wake\s*<<-?\s*(['\"]?)(\w+)\1[ \t]*\n(.*)\n[ \t]*\2\s*\Z", re.S)
# the wake log as the start of a longer command (the turn's other first calls chained after it, as the startup note invites);
# 12-17: 8 such wake logs were refused as "no wake logged" though they were the wake log
WAKE_LEAD = re.compile(r"\A\s*python3\s+\S*session_log\.py\s+wake\s*<<-?\s*(['\"]?)(\w+)\1[ \t]*\n(.*?)\n[ \t]*\2[ \t]*(?:\n|\Z)(.*)\Z", re.S)
CUR = re.compile(r'current-time="([^"]+)"')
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


WAKE_HELP = ("python3 " + stable_path() + " wake <<'WAKE_END'\n"
             "<paste this turn's wake: its <message ...>...</message>, <relay ...>, <cited ...>...</cited> lines verbatim>\n"
             "WAKE_END")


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


def wake_body(tool, inp):
    """The pasted wake text when this call is exactly the wake-log command, else None."""
    if tool != 'Bash' or not isinstance(inp, dict): return None
    m = WAKE_CMD.match(str(inp.get('command') or ''))
    return m.group(3) if m else None


def wake_lead(tool, inp):
    """(pasted wake text, rest of the command) when the command starts with the wake-log heredoc, else None. The rest is
    what the other checks judge; an empty rest is the bare wake-log command."""
    if tool != 'Bash' or not isinstance(inp, dict): return None
    c = str(inp.get('command') or '')
    m = WAKE_CMD.match(c)
    if m: return m.group(3), ''
    m = WAKE_LEAD.match(c)
    return (m.group(3), m.group(4).strip()) if m else None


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


def pending_wake(sid): return os.path.join(LOG_DIR, sid + '.wake')


def save_wake(body):
    """What `session_log.py wake` read, kept for the PostToolUse hook of its call; False when it could not be kept."""
    sid = os.environ.get('CLAUDE_CODE_SESSION_ID')
    if not sid or not body.strip(): return False
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(pending_wake(_clean(sid)), 'w', encoding='utf-8') as f: f.write(body)
        return True
    except OSError: return False


RUNS_WAKE = re.compile(r'session_log.*?\bwake\b', re.S)


def own_wake(ev):
    """Is this a call of the session itself whose command may run `session_log.py wake`? Helpers share its session id: none of their
    calls may touch what it saved, and no other command of its own may write it down under a later turn."""
    return ev.get('tool_name') == 'Bash' and not ev.get('agent_id') and bool(RUNS_WAKE.search(str((ev.get('tool_input') or {}).get('command') or '')))


def drop_wake(ev):
    """Before such a call: what an earlier command left behind is not this call's."""
    try: os.remove(pending_wake(_sid(ev)))
    except OSError: pass


def take_wake(ev):
    """After it: write down the wake the command has read, unless PreToolUse did."""
    p = pending_wake(_sid(ev))
    try:
        with open(p, encoding='utf-8') as f: body = f.read()
        os.remove(p)
    except OSError: return
    if not _recorded(ev, body): record_wake(ev, body)


def _recorded(ev, body):
    want = _wake_text(body)
    try:
        with open(main_log(ev), encoding='utf-8') as f:
            for l in f:
                if '"type": "user"' not in l[:40]: continue
                try: e = json.loads(l)
                except ValueError: continue
                if str(e.get('promptId') or '') == str(ev.get('prompt_id') or '') and isinstance(e['message']['content'], str) and e['message']['content'].split() == want.split(): return True
    except (OSError, KeyError, TypeError): pass
    return False


def _wake_text(body): return body if '<wake' in body else '<wake source="thread-guard-log">\n' + body + '\n</wake>'


def record_wake(ev, body):
    t = _now()
    m = CUR.search(body)
    if m:
        try:
            w = dt.datetime.fromisoformat(m.group(1).replace('Z', '+00:00'))
            if abs((t - w).total_seconds()) < 1800: t = w
        except ValueError:
            pass
    _append(main_log(ev), [dict(_base(ev, 'user', t), message={'role': 'user', 'content': _wake_text(body)})])
    _turns(ev, logged=True)


def _turns(ev, logged=False, asked=False):
    """Per-turn state {prompt_id: {"wake": bool, "asked": bool}}; returns the entry for this prompt_id (after the update)."""
    p = os.path.join(LOG_DIR, _sid(ev) + '.turns.json')
    pid = str(ev.get('prompt_id') or '')
    try: st = json.load(open(p))
    except (OSError, ValueError): st = {}
    e = st.get(pid) or {'wake': False, 'asked': False}
    if logged or asked:
        e = {'wake': e['wake'] or logged, 'asked': e['asked'] or asked}
        st[pid] = e
        st = dict(list(st.items())[-60:])
        os.makedirs(LOG_DIR, exist_ok=True)
        tmp = p + '.' + uuid.uuid4().hex[:6]
        with open(tmp, 'w') as f: json.dump(st, f)
        os.replace(tmp, p)
    return e


def _gave_up(ev):
    """True once GIVE_UP turns were asked and no wake was ever logged: the session cannot run the command (e.g. no Bash)."""
    try: st = json.load(open(os.path.join(LOG_DIR, _sid(ev) + '.turns.json')))
    except (OSError, ValueError): return False
    return not any(v.get('wake') for v in st.values()) and sum(bool(v.get('asked')) for v in st.values()) >= GIVE_UP


def wake_needed(ev):
    """WAKE LOG refusal text for the first non-logging call of a turn, or None."""
    if (has_transcript(ev) or ev.get('agent_id') or not ev.get('prompt_id')
            or os.environ.get('CLAUDE_CODE_PROJECTS_SESSION') != '1' or os.environ.get('THREAD_GUARD_WAKE_LOG') == '0'):
        return None
    e = _turns(ev)
    if e['wake'] or e['asked'] or _gave_up(ev):
        return None
    for _ in range(8):  # a wake-log call earlier in the same batch may be writing its line now (up to ~1.6 s)
        time.sleep(BATCH_WAIT_S)
        e = _turns(ev)
        if e['wake'] or e['asked']:
            return None
    _turns(ev, asked=True)
    return ('WAKE LOG (thread-guard 0.2.46, the checks need to see each wake). This session has no transcript on disk, so the checks cannot see the wake that '
            'started this turn (Kilian\'s message, a tap, a stop). Next time make it the FIRST call of the turn\'s first batch (other calls may follow it in the same batch; a wake with no message from Kilian and no note may be logged as one line, e.g. its reason; a coordinator or thread note goes in verbatim, also one that arrives mid-turn, since the audit needs it). Log it now (this call goes through):\n'
            + WAKE_HELP + '\nAsked once per turn; the next call goes through either way.')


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
    name, inp = str(ev.get('tool_name') or ''), ev.get('tool_input') or {}
    ev = same_tool(ev)
    kind = ev.get('hook_event_name')
    if kind == 'PreToolUse':
        sync_all_quiet()
        if own_wake(ev): drop_wake(ev)
        lead = wake_lead(name, inp)
        if lead is not None:
            return record_wake(ev, lead[0])
        r = wake_needed(ev)
        if r:  # a note, not a refusal (check rebuild, Kilian card 2026-12-20: wording and process checks never refuse)
            print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': r}}))
    elif kind in ('PostToolUse', 'PostToolUseFailure'):
        if has_transcript(ev): return
        if own_wake(ev): take_wake(ev)
        lead = wake_lead(name, inp)
        if lead is not None: ev = dict(ev, tool_input={'command': ('session_log.py wake\n' + lead[1]).strip()})
        record_call(ev)
        if ev.get('tool_name') in SERVER_READS + ('mcp__hearthbot__read_messages_by_id',) + tuple(SAME_TOOL.values()): save_answers(ev)
        maybe_usage(ev)


def unconfirmed_note(text):
    """Kilian's message ids in this wake that the server has not confirmed yet (not in the record kilian_log.py writes from
    the server's answers). A hand-off counts as his ask only when it attaches his message and quotes it, and the quote is
    matched to the server's copy, so the session reads these first."""
    import re
    ids = re.findall(r'<message\b[^>]*\bfrom="human"[^>]*\bid="(cmsg_\w+)"', text or '')
    ids += re.findall(r'<message\b[^>]*\bid="(cmsg_\w+)"[^>]*\bfrom="human"', text or '')
    ids += re.findall(r'<cited\b[^>]*\bid="(cmsg_\w+)"', text or '')
    if not ids: return ''
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import kilian_log; known = kilian_log.load()
    except Exception: known = {}
    new = [i for i in dict.fromkeys(ids) if i not in known]
    if not new: return ''
    return (' Kilian\'s messages this session has not read from the server yet: ' + ', '.join(new) + '. To hand on work as '
            'his ask, read the message with mcp__hearthbot__read_messages_by_id first, then attach it (context_message_ids) and '
            'quote the sentence or clause of it that asks for this.')


KILIAN_MSG = re.compile(r'<message\b[^>]*\bfrom="human"[^>]*>(.*?)</message>|<cited\b[^>]*\bauthor="user"[^>]*>(.*?)</cited>', re.S)
CORRECTION_NOTE = (' Kilian wrote. Did he correct or push back on something you said or did (a claim, your reading of one of his '
                   'messages, a step), in this turn or earlier? If so, undo it in this turn: list every step you took on the old '
                   'reading or claim (a hand-off sent or withdrawn, a plan dropped, a change made or undone, a card), reverse or '
                   'redo each, then say in one line what you put back. Fixing only the wording is not enough. If he rejected a test or study, '
                   'record it now, so that no thread cites it to him again: rec_guard.py reject --help (beside this file).')
UNQUOTED_NOTE = (' A message of his quotes no line, so it may answer any of your recent posts. Work out which post it most likely '
                 'answers and act only on what holds under every reading. A step that cannot be justified under every reading '
                 '(above all, undoing work he asked for) stays as it was, or ask him in one line which post he meant.')


def kilian_note(text):
    """Kilian 2026-12-21 "but i just told you what it was about why are you not LISTENING TO ME": a thread withdrew a hand-off on
    a guess about which post his quote-less "no because ... unfounded assumptions" answered, then fixed only its wording after
    he said which line he meant. Whether a message corrects something is a question of meaning, so there is no word matching:
    every wake with his message gets the correction prompt, and a message with no reply marker and no quoted line gets the
    ambiguity prompt too (design review 2026-12-21: cue words miss new phrasings). A note, never a refusal."""
    found = KILIAN_MSG.findall(text or '')
    if not found: return ''
    # Only his own messages in this thread: a cited copy in a relay answers a post in another thread, so it is never ambiguous here.
    unquoted = any(a and not re.search(r'(?:<|&lt;)!-- reply', a) and not re.search(r'^\s*(?:>|&gt;)', a, re.M) for a, _ in found)
    return CORRECTION_NOTE + (UNQUOTED_NOTE if unquoted else '')


def cli(argv):
    argv = cli_args(argv, 'session_log.py')
    if 'wake' in argv:  # a glob that matched two synced copies passes the second path first
        body = sys.stdin.read()
        note = ''
        if KILIAN_MSG.search(body):  # the session decides whether he ordered a stop; the note asks (RULES 41)
            import stop_check
            note = stop_check.wake_note(main_log({}))
        print(('Wake logged.' if save_wake(body) else 'NOT LOGGED unless this command stood alone, as the startup note shows it: this shell has no session id, or the record cannot be written.') + unconfirmed_note(body) + kilian_note(body) + note)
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
