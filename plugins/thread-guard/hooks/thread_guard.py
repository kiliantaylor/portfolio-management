#!/usr/bin/env python3
"""Hook on every call: keeps a thread that waits on a helper able to answer Kilian (helper_watch.py), and holds the end of a turn while he is owed
a card he was told about (way_out.py). The rest reads the session's record for other checks: what went out to him, and since when.

The reply timers that stood here (an answer within 60 s, a line every 3 minutes, a line before every long call) and their reminders are gone:
Kilian 2026-12-25, "but i told you to get rid of message checks". What he asked for himself, no silence without an update (2026-12-23:
"you shouldn't be able to not update me, what happened to the enforcement of that rule?"), is answer_first.py's one 5-minute rule.
Fails open on any error (a broken check must not stop all work).
Tests: python3 plugins/thread-guard/hooks/test_thread_guard.py
"""
import json, os, re, sys, datetime as dt

REPLY_S = int(os.environ.get('THREAD_GUARD_REPLY_S', '60'))
NUDGE_S = int(os.environ.get('THREAD_GUARD_NUDGE_S', '60'))
REPLY_TOOLS = {'mcp__hearthbot__post_message', 'mcp__hearthbot__request_decision', 'mcp__hearthbot__post_widget'}
LINE_TOOLS = REPLY_TOOLS | {'mcp__hearthbot__edit_message'}
HUMAN_MSG = re.compile(r'<message\b[^>]*>', re.S)


def ts(e):
    t = e.get('timestamp')
    if not t: return None
    try: return dt.datetime.fromisoformat(str(t).replace('Z', '+00:00'))
    except ValueError: return None


def text_of(c):
    if isinstance(c, str): return c
    out = []
    for x in c or []:
        if isinstance(x, dict) and x.get('type') == 'text': out.append(str(x.get('text') or ''))
    return '\n'.join(out)


CITED = re.compile(r'<cited\b[^>]*\bauthor="user"[^>]*>', re.S)
RELAY = re.compile(r'<relay\b([^>]*)>(.*?)(?:</relay>|$)', re.S)


def _when(tag):
    a = re.search(r'\b(?:sent-at|current-time|at)="([^"]+)"', tag)
    if not a: return None
    try: return dt.datetime.fromisoformat(a.group(1).replace('Z', '+00:00'))
    except ValueError: return None


def human_msgs(text):
    """[(id, time he wrote it or None)] of new messages Kilian wrote in a wake: his own (trigger, from human, principal),
    and his messages the coordinator forwards (<cited author="user"> in a relay from the coordinator). Cited messages in a
    relay from another thread are skipped (that thread answered them); a cited message outside any relay still counts."""
    out = []
    for m in HUMAN_MSG.finditer(text):
        tag = m.group(0)
        if 'from="human"' in tag and 'trust="principal"' in tag and 'trigger="true"' in tag:
            i = re.search(r'\bid="([^"]+)"', tag)
            out.append((i.group(1) if i else tag, _when(tag)))
    spans = [(r.start(), r.end(), 'from="coordinator"' in r.group(1)) for r in RELAY.finditer(text)]
    for m in CITED.finditer(text):
        inside = [coord for a, b, coord in spans if a <= m.start() < b]
        if inside and not inside[-1]: continue
        i = re.search(r'\bid="([^"]+)"', m.group(0))
        out.append((i.group(1) if i else m.group(0), _when(m.group(0))))
    return out


def human_ids(text): return [i for i, _ in human_msgs(text)]


MARK = re.compile(r'<wake source="thread-guard-log" current-time="[^"]*"')   # session_log.mark_turn
OPENED = re.compile(r'<wake\b[^>]*\bcurrent-time="')   # such a line's time is when the turn began


def _events(path):
    """(is thread, events in order, refused ids): ('h', arrival, when it was written, arrival is the turn's own start, the same time) for each
    turn's start and each message of his a helper found, ('line', id, time, is a reply, its text) per chat line. A line counts only when no
    is_error tool_result carries its id (run.py logs every refusal so in sessions with no transcript; a transcript holds the same pair)."""
    wake, seen, ev, refused = False, set(), [], set()
    try: f = open(path, encoding='utf-8')
    except OSError: return wake, ev, refused
    n = 0
    with f:
        for l in f:
            try: e = json.loads(l)
            except ValueError: continue
            if e.get('isSidechain'): continue
            m = e.get('message') or {}
            if e.get('type') == 'user':
                c = m.get('content')
                for x in c if isinstance(c, list) else []:
                    if isinstance(x, dict) and x.get('type') == 'tool_result' and x.get('is_error'):
                        refused.add(x.get('tool_use_id'))
                t = text_of(c)
                if '<wake' in t: wake = True
                m_ = MARK.search(t)   # his words are not in the record, so any turn may be one he waits on
                if m_ and ts(e): ev.append(('h', ts(e), _when(m_[0]) or ts(e), True, _when(m_[0])))
                for i, at in human_msgs(t):
                    if i in seen: continue
                    seen.add(i)
                    if ts(e): ev.append(('h', ts(e), min(x for x in (at, ts(e)) if x is not None), bool(OPENED.search(t)), at))
            elif e.get('type') == 'assistant':
                for x in m.get('content') or []:
                    if not (isinstance(x, dict) and x.get('type') == 'tool_use' and ts(e)): continue
                    n += 1
                    if x.get('name') in LINE_TOOLS:
                        ev.append(('line', x.get('id') or f'_noid{n}', ts(e), x.get('name') in REPLY_TOOLS,
                                   held_text(x.get('name'), x.get('input'))))
                    else:
                        ev.append(('call', x.get('name') or '', x.get('input') if isinstance(x.get('input'), dict) else {}, ts(e)))
    return wake, ev, refused


def held_text(tool, inp):
    """The text the send check keys an audit on for this call (a card's question, options and reason; a post's text)."""
    try:
        import audit_gate
        return audit_gate.text_of(tool, inp)
    except Exception: return str((inp or {}).get('text') or '') if isinstance(inp, dict) else ''


def state(path, held=False):
    """(is thread, arrival of Kilian's newest message, replied since it, time of the last chat line, when he wrote it);
    with held=True three more: the held line's text when the newest line attempt was refused (else None), and the calls
    made since the last line that went out [(name, input)]."""
    wake, ev, refused = _events(path)
    last_h, replied, last_line, wrote, hold, since, last_reply = None, True, None, None, None, [], None
    for e in ev:
        if e[0] == 'h':
            # Answered, then logged (12-22, project chat: answered in 4 s, logged right after, then refused as unanswered). The
            # wake's own time is when the turn carrying his message began, so a reply that went out later had it in view.
            last_h, wrote = e[1], e[2]
            replied = bool(e[3] and last_reply and last_reply > max(e[1], e[4] or e[1]))
        elif e[0] == 'call': since.append((e[1], e[2]))
        elif e[1] in refused: hold = e[4]
        else:
            hold, last_line, since = None, e[2], []
            if e[3]:
                last_reply = e[2]
                if last_h is not None: replied = True
    r = (wake, last_h, replied, last_line, wrote)
    return r + (hold, since) if held else r


AUDIT_BRIEF = re.compile(r'audit_gate\.py["\']?\s+brief\b')


def releases_line(tool, inp, hold):
    """True for a step that reviews the held post: its draft written to a file, the audit brief, or the auditor called on
    this post's own key with a brief path in the guarded brief folder. The brief file need not exist yet: the send check
    builds it in a detached child and the auditor waits for it. Whether the verdict counts is audit_gate.qualified's call."""
    import audit_gate as A
    if tool == 'Bash': return bool(AUDIT_BRIEF.search(str(inp.get('command') or '')))
    if tool == 'Write':   # a post's draft is its text, a card's its input as JSON
        c = str(inp.get('content') or '')
        return bool(A.norm(hold)) and (A.norm(hold) in A.norm(c) or A.norm(hold) == A.norm(A.text_of(*A.tool_and_input(c))))
    if tool in ('Agent', 'Task'):
        st, p, k = str(inp.get('subagent_type') or ''), str(inp.get('prompt') or ''), A.key(hold)
        return (st.endswith(A.AUDITOR) or inp.get('model') == 'sonnet') and st != 'fork' and f'Audit key: {k}' in p and \
            f'Audit brief: {A.BRIEF_DIR}/{k}-' in p
    return False


def is_subagent(d):
    """True when the hook fires for a subagent's tool call: Claude Code puts agent_id in the hook input then."""
    return bool(d.get('agent_id')) or '/subagents/' in str(d.get('transcript_path') or '')


def first_time(d, key):
    """True once per session and key (a marker file in the temp folder)."""
    import tempfile, hashlib
    mark = os.path.join(tempfile.gettempdir(), 'thread_guard_nudge_' +
                        hashlib.sha1(f"{d.get('session_id')}|{key}".encode()).hexdigest()[:16])
    try: os.close(os.open(mark, os.O_CREAT | os.O_EXCL))   # two calls at once: one of them gets it
    except FileExistsError: return False
    return True


def main():
    try:
        d = json.load(sys.stdin)
        if is_subagent(d) or d.get('hook_event_name') != 'PreToolUse' or d.get('tool_name') in ('Agent', 'Task'):
            import helper_watch
            h = helper_watch.answer(d)
            if h: return print(json.dumps(h))
        if d.get('hook_event_name') == 'PostToolUse': return
        import way_out
        w = way_out.hold(d)
        if w and d.get('hook_event_name') == 'Stop': return print(json.dumps({'decision': 'block', 'reason': w}))
        if w: return print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': w}}))
    except Exception as e:  # fail open
        sys.stderr.write(f'thread_guard error: {e}\n')


if __name__ == '__main__':
    main()
