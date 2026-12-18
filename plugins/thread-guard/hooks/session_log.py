#!/usr/bin/env python3
"""thread-guard's own session log, for sessions with no transcript on disk (2026-12-08).

Cloud threads now run Claude Code as a tool server (`claude mcp serve --session-tunnel`): the model loop runs elsewhere, no
session .jsonl is written, and every hook gets an empty transcript_path. Hooks still fire on every tool call (PreToolUse,
PostToolUse) with session_id and prompt_id (one per turn), but never see the wake (Kilian's message) that started the turn.
Every check that read the transcript (thread_guard, answer_first, open_cards_stop, model_work_check, stop_check,
wording_check allowances, forecaster_check, card_check, usage_log) therefore saw an empty session.

This module writes a stand-in transcript, in the transcript's own line format so every check reads it unchanged:
    LOG_DIR/<session>.jsonl                          main thread
    LOG_DIR/<session>/subagents/agent-<id>.jsonl     each subagent (hook input carries agent_id)
  - PostToolUse / PostToolUseFailure: the call (assistant tool_use) and its result (user tool_result, `chars` = full size).
  - refusals: run.py logs a check's deny as an is_error result ("PreToolUse:<tool> hook error: <reason>").
  - the wake: hooks cannot see it, so the session logs it itself as its first call of each turn:
        python3 <hooks>/session_log.py wake <<'WAKE_END'
        <the wake's <message>, <relay>, <cited> lines, verbatim>
        WAKE_END
    PreToolUse writes it as a user line (the text the checks parse for Kilian's messages, taps and stops) stamped with the
    wake's current-time. run.py lets that exact command through every other check. WAKE LOG: in a project session with no
    transcript, the first other call of a turn (new prompt_id) is refused once with the command to run; the second goes
    through, so a session that cannot run it is never stuck; after GIVE_UP asked turns with no wake ever logged (a session
    with no Bash) it stops asking.
run.py points each check's transcript_path at this log when the real transcript is missing or empty; a transcript on disk
is always read first. The log lives in /tmp: a new container starts a fresh log (the checks then see a fresh session).
Also refreshes the usage summary (usage_log.py) at most every USAGE_EVERY_S, since Stop may not fire in this mode.
Fails open: any error lets the call through.
Tests: python3 plugins/thread-guard/hooks/test_session_log.py
"""
import datetime as dt, json, os, re, sys, time, uuid

LOG_DIR = os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log')
CAP = 30000                     # characters kept per string field (sizes are kept in `chars`)
GIVE_UP = 2                     # turns asked with no wake ever logged -> stop asking this session
USAGE_EVERY_S = int(os.environ.get('THREAD_GUARD_USAGE_EVERY_S', '120'))
HERE = os.path.dirname(os.path.abspath(__file__))
WAKE_CMD = re.compile(r"\A\s*python3\s+\S*session_log\.py\s+wake\s*<<-?\s*(['\"]?)(\w+)\1[ \t]*\n(.*)\n[ \t]*\2\s*\Z", re.S)
# the wake log as the start of a longer command (the turn's other first calls chained after it, as the startup note invites);
# 12-17: 8 such wake logs were refused as "no wake logged" though they were the wake log
WAKE_LEAD = re.compile(r"\A\s*python3\s+\S*session_log\.py\s+wake\s*<<-?\s*(['\"]?)(\w+)\1[ \t]*\n(.*?)\n[ \t]*\2[ \t]*(?:\n|\Z)(.*)\Z", re.S)
CUR = re.compile(r'current-time="([^"]+)"')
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
SERVER_READS = ('mcp__hearthbot__list_threads', 'mcp__hearthbot__read_project_chat', 'mcp__hearthbot__read_thread')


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


def record_wake(ev, body):
    t = _now()
    m = CUR.search(body)
    if m:
        try:
            w = dt.datetime.fromisoformat(m.group(1).replace('Z', '+00:00'))
            if abs((t - w).total_seconds()) < 1800: t = w
        except ValueError:
            pass
    text = body if '<wake' in body else '<wake source="thread-guard-log">\n' + body + '\n</wake>'
    _append(main_log(ev), [dict(_base(ev, 'user', t), message={'role': 'user', 'content': text})])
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
        time.sleep(0.2)
        e = _turns(ev)
        if e['wake'] or e['asked']:
            return None
    _turns(ev, asked=True)
    return ('WAKE LOG (thread-guard 0.2.46, the checks need to see each wake). This session has no transcript on disk, so the checks cannot see the wake that '
            'started this turn (Kilian\'s message, a tap, a stop). Next time make it the FIRST call of the turn\'s first batch (other calls may follow it in the same batch; a wake with no message from Kilian may be logged as one line, e.g. its reason). Log it now, then make this call again:\n'
            + WAKE_HELP + '\nAsked once per turn; the next call goes through either way.')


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
    kind = ev.get('hook_event_name')
    if kind == 'PreToolUse':
        lead = wake_lead(name, inp)
        if lead is not None:
            return record_wake(ev, lead[0])
        r = wake_needed(ev)
        if r:
            record_refusal(ev, 'session_log.py', r)
            print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                     'permissionDecisionReason': r}}))
    elif kind in ('PostToolUse', 'PostToolUseFailure'):
        if has_transcript(ev): return
        lead = wake_lead(name, inp)
        if lead is not None: ev = dict(ev, tool_input={'command': ('session_log.py wake\n' + lead[1]).strip()})
        record_call(ev)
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


def cli(argv):
    if 'wake' in argv:  # a glob that matched two synced copies passes the second path first
        print('Wake logged.' + unconfirmed_note(sys.stdin.read()))
    else:
        print(__doc__)


if __name__ == '__main__':
    if len(sys.argv) > 1:
        cli(sys.argv[1:])
    else:
        try: hook(json.load(sys.stdin))
        except Exception as e:  # fail open
            sys.stderr.write(f'session_log error: {e}\n')
