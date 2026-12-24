#!/usr/bin/env python3
"""PreToolUse hook (account plugin): never leave Kilian waiting in silence (Kilian 2026-12-01: "this is still taking too long
and you're not telling me what you're doing", "you were supposed to enforce it in code", "find a workaround").

Repo hooks in .claude/settings.json do not run in project threads, so this ships as an account plugin, which does load.
It only acts in thread sessions (a <wake> in the transcript) and never blocks the thread tools (mcp__hearthbot__*).

1. REPLY FIRST. Once Kilian's newest message is REPLY_S (60 s) old with no reply (post_message, request_decision,
   post_widget) since it, every other tool is refused until one goes out. A reaction or checklist update does not count.
   An Agent call is refused at once: it blocks the thread for minutes (2026-12-23). A message he sends while a helper runs is
   found by the helper (helper_watch.py), which also writes it into the record read here.
REMINDERS ONLY (Kilian 2026-12-22, asked what should count as the status this check waited for: "lmfao your solution to slow
work is to stop work are you kidding me"): parts 2 and 3 never refuse a call. run.py turns them into notes, and each kind
comes once per BEAT_S of quiet (first_time), not on every call.
2. KEEP TALKING. While Kilian is around (his newest message is under ACTIVE_S, 30 min, old), a chat line should go out at
   least every BEAT_S (3 min). A reminder comes once the last line (or his message, if later) is older than that.
3. NO LONG SILENT CALLS (look ahead, 12-21). While Kilian is around, a call brings a reminder when the quiet so far plus
   the call's longest run (Bash: its timeout, default 120 s) goes past BEAT_S. An Agent/Task blocks for an unknown time and
   the hook cannot see run_in_background on it here (12-21), so it brings one unless it starts right after a line that
   reached him, with only reads or its brief in between.
A chat line counts only when it reached him: a post a hook refused (held for the pre-send audit, say) is no line (12-21).
LOCKOUT GUARD (2026-12-22, every post is audited now): once a post is held, the steps that review that post (its draft file,
its brief, the auditor called on its own key) pass all three parts whatever the post holds, so the send check and REPLY FIRST
can never wait on each other and no filler line is needed before a review. Only the post that then reaches him counts.
BINDING: run.py keeps REPLY FIRST a refusal (BINDING_MARKS).
Whose messages count: Kilian's own (from="human", trust="principal", trigger="true") and his messages the COORDINATOR
forwards (<cited author="user"> inside <relay from="coordinator">), since he is waiting on this thread for those. A cited
message inside a relay from another thread does not count: that thread already answered him (2026-12-01: a relayed
thread message restarted the reply clock and kept KEEP TALKING on for 30 min). For "around", a forwarded message is aged
from when he wrote it (its at="..."), not from when it arrived; so is his own message (its sent-at="...", 2026-12-14: a
thread spawned on a 3 h old message was made to post status every 3 min).
SUBAGENTS: helper_watch.py is their part (it finds his messages while they run, and an answerer replies). None of the three parts applies to a subagent's
own tool calls (hook input carries agent_id). A subagent cannot
post in the thread, so only the parent's lines count, and the parent may have ended its turn while background agents run;
2026-12-02 the CRDO citation-gate checkers were refused every read, fetch and their shard write after 3 min. The parent
thread stays bound: its own calls are still checked against its own lines.
OPEN CARDS: while open_cards_stop.py would refuse a chat line (cards went out earlier in this turn, or this turn is a tap
on one card while others of the set are still open; RULES 5), none of the three parts applies, so the two hooks never
demand and refuse the same line.
EARLY NUDGE (Kilian 2026-12-07, token log: every refused call is a full round trip at the session's context size): the same
script runs as a PostToolUse hook and, once a reply is owed or the quiet time is within NUDGE_S (60 s) of BEAT_S, adds a
one-line reminder to the tool result so the status line goes out in the next batch. Once per quiet
spell (a marker file in the temp folder keyed by session and the last line's time).
Fails open on any error (a broken check must not stop all work).
Tests: python3 plugins/thread-guard/hooks/test_thread_guard.py
"""
import json, os, re, sys, datetime as dt

REPLY_S = int(os.environ.get('THREAD_GUARD_REPLY_S', '60'))
BEAT_S = int(os.environ.get('THREAD_GUARD_BEAT_S', '180'))
ACTIVE_S = int(os.environ.get('THREAD_GUARD_ACTIVE_S', '1800'))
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
    a = re.search(r'\b(?:sent-)?at="([^"]+)"', tag)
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


OPENED = re.compile(r'<wake\b[^>]*\bcurrent-time="')   # a wake logged with its opening line: its time is when the turn began


def _events(path):
    """(is thread, events in order, refused ids): ('h', arrival, when he wrote it, arrival is the wake's own time, his
    message's own time) per new message of Kilian's, ('line', id,
    time, is a reply) per chat line. 12-21: a status line refused by the pre-send audit still counted as a line, so KEEP
    TALKING stayed quiet while Kilian saw nothing ("what happened to posting status updates"); a line counts only when no
    is_error tool_result carries its id (run.py logs every refusal so in sessions with no transcript; a transcript on disk
    holds the same pair)."""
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


def his_turn(path, turn=None):
    """Did a new message of Kilian's start this turn, or arrive in it? A turn is the lines with one promptId, wherever they stand; with
    no id given it is the newest one. A message already seen in an earlier turn is not new."""
    return turn_of(path, turn)[0]


def turn_of(path, want=None):
    """(his: see his_turn(), does the record hold a wake of this turn)."""
    seen, turn, his, woke = set(), None, {}, set()
    with open(path, encoding='utf-8') as f:
        for l in f:
            try: e = json.loads(l)
            except ValueError: continue
            if e.get('isSidechain'): continue
            if e.get('promptId'): turn = e['promptId']
            if e.get('type') != 'user': continue
            new = set(human_ids(text_of((e.get('message') or {}).get('content')))) - seen
            seen |= new; his[turn] = his.get(turn) or bool(new)
            if '<wake' in text_of((e.get('message') or {}).get('content')): woke.add(turn)
    t = want or turn
    return bool(his.get(t)), t in woke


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


def cards_hold_lines(path):
    """True while open_cards_stop.py refuses chat lines (RULES 5): then this hook must not demand one."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import open_cards_stop as ocs
        return ocs.verdict(ocs.scan(path)) is not None
    except Exception:
        return False


# agents called in one batch run at the same time, an agent followed by another tool does not (session records, 12-22)
ALONGSIDE = ('An answer goes out at once; a post that waits for a review: call its reviewer in the same batch as another agent the work needs, or after '
             'starting a command in the background.')
AGENT = -1   # an agent blocks for an unknown time and nothing can post while it runs


def longest_run(tool, inp):
    """How long the call can keep Kilian waiting: Bash its timeout (default 120 s); an Agent/Task AGENT unless a visible
    run_in_background is true. 12-21: in these sessions the hook never sees run_in_background on Agent calls and every
    agent blocks until done (results with duration_ms), so an agent's silence cannot be bounded, only announced."""
    if tool == 'Bash':
        if inp.get('run_in_background'): return 0
        try: return min(float(inp.get('timeout') or 120000), 600000) / 1000
        except (TypeError, ValueError): return 120
    if tool in ('Agent', 'Task') and inp.get('run_in_background') is not True: return AGENT
    return 0


BRIEF = re.compile(r'(?:audit|approach)_gate\.py["\']?\s+brief\b')
AUDIT_BRIEF = re.compile(r'audit_gate\.py["\']?\s+brief\b')
READS = {'Read', 'Grep', 'Glob'}


def announced(since):
    """True when every call since the last line that reached Kilian only prepares the agent's prompt: a read, or the gate
    script that builds an audit or approach brief. Then the agent's run is the only silence, and it was announced."""
    for name, inp in since:
        if name.startswith('mcp__hearthbot__') or name in READS: continue
        if name == 'Bash' and BRIEF.search(str(inp.get('command') or '')): continue
        return False
    return True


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


def check(tool, inp, path, now=None, sub=False):
    if not tool or tool.startswith('mcp__hearthbot__') or sub: return None
    wake, last_h, replied, last_line, wrote, hold, since_calls = state(path, held=True)
    if not wake or last_h is None: return None
    if cards_hold_lines(path): return None
    # a review of the held post runs, but never while he has had nothing: the text a refusal hands over can always go first (way_out.py)
    if hold is not None and releases_line(tool, inp, hold) and (replied or tool not in ('Agent', 'Task')): return None
    now = now or dt.datetime.now(dt.timezone.utc)
    h_age = (now - last_h).total_seconds()
    # an agent blocks for minutes, so with an answer owed none starts, not even in the first minute (12-23, Broadcom)
    if not replied and (h_age > REPLY_S or tool in ('Agent', 'Task')):
        return (f'REPLY FIRST (Kilian 2026-12-01: "you\'re not telling me what you\'re doing"). His newest message is '
                f'{int(h_age)} s old and has no reply that reached him. Post one now with mcp__hearthbot__post_message: what you '
                'already know, and what you are doing next. An answer in the turn his message came in goes out as you write it, with no review; say only '
                'what you saw a source for. If it is refused, its refusal says what goes out at once. No review starts before he has had something. Every other tool is refused until then.')
    if (now - (wrote or last_h)).total_seconds() > ACTIVE_S: return None
    since = max(x for x in (last_line, last_h) if x is not None)
    quiet = (now - since).total_seconds()
    if quiet > BEAT_S:
        return (f'KEEP TALKING (Kilian 2026-12-01: "this is still taking too long and you\'re not telling me what you\'re '
                f'doing"; 12-21: "THIS WAS A GLOBAL (!!) RULE"). Kilian wrote {int((now - (wrote or last_h)).total_seconds() // 60)} '
                f'min ago and your last chat line that reached him was {int(quiet)} s ago. Reminder, nothing is held: when '
                'there is something to tell him, post one line (what is running, what it found, what is next). ' + ALONGSIDE)
    run = longest_run(tool, inp)
    if run == AGENT:
        if hold is None and announced(since_calls) and last_line is not None and last_line >= last_h: return None
        return ('LONG SILENT CALL (Kilian 2026-12-01; 12-21: "what happened to posting status updates"). An agent call blocks '
                'until it is done and nothing can post while it runs. Reminder, nothing is held: a line saying what it does, '
                'sent before it starts, keeps him posted. ' + ALONGSIDE)
    if run and quiet + run > BEAT_S:
        return (f'LONG SILENT CALL (Kilian 2026-12-01; 12-21: "what happened to posting status updates"). This foreground '
                f'{tool} call may run {int(run)} s, and your last chat line that reached Kilian was {int(quiet)} s ago, so he '
                f'could wait over {BEAT_S // 60} min with no word. Reminder, nothing is held: run long commands with '
                'run_in_background: true, so the work and a status line both go on.')
    return None


def nudge(path, now=None, sub=False):
    """(marker key, reminder) when a refusal is close: a reply is owed, or the quiet time is within NUDGE_S of BEAT_S."""
    if sub: return None
    wake, last_h, replied, last_line, wrote = state(path)
    if not wake or last_h is None or cards_hold_lines(path): return None
    now = now or dt.datetime.now(dt.timezone.utc)
    if not replied:
        return (f'reply-{last_h.isoformat()}', 'thread-guard: Kilian\'s message has no reply yet. Put a post_message (what you know, '
                'what is next) in your NEXT call batch; REPLY FIRST refuses every other tool once it is over '
                f'{REPLY_S} s old.')
    if (now - (wrote or last_h)).total_seconds() > ACTIVE_S: return None
    since = max(x for x in (last_line, last_h) if x is not None)
    quiet = (now - since).total_seconds()
    if quiet >= BEAT_S - NUDGE_S:
        return (f'beat-{since.isoformat()}', f'thread-guard: your last chat line was {int(quiet)} s ago. Reminder, nothing is '
                'held: before a long command or an agent, post a line saying what it does, or run the command with '
                'run_in_background: true. ' + ALONGSIDE)
    return None


def first_time(d, key):
    """True once per session and key (a marker file in the temp folder)."""
    import tempfile, hashlib
    mark = os.path.join(tempfile.gettempdir(), 'thread_guard_nudge_' +
                        hashlib.sha1(f"{d.get('session_id')}|{key}".encode()).hexdigest()[:16])
    try: os.close(os.open(mark, os.O_CREAT | os.O_EXCL))   # two calls at once: one of them gets it
    except FileExistsError: return False
    return True


def reminder_key(kind, path, now=None):
    """One reminder of a kind per BEAT_S of quiet: the last line (or his message, if later) and how many BEAT_S since."""
    _, last_h, _, last_line, _ = state(path)
    since = max(x for x in (last_line, last_h) if x is not None)
    quiet = ((now or dt.datetime.now(dt.timezone.utc)) - since).total_seconds()
    return f'{kind}-{since.isoformat()}-{int(quiet // BEAT_S)}'


def post_main(d):
    r = nudge(d.get('transcript_path') or '', sub=is_subagent(d))
    if not r or not first_time(d, r[0]): return
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': r[1]}}))


def main():
    try:
        d = json.load(sys.stdin)
        if is_subagent(d) or d.get('hook_event_name') != 'PreToolUse' or d.get('tool_name') in ('Agent', 'Task'):
            import helper_watch
            h = helper_watch.answer(d)
            if h: return print(json.dumps(h))
        if d.get('hook_event_name') == 'PostToolUse': return post_main(d)
        import way_out
        w = way_out.hold(d)
        if w and d.get('hook_event_name') == 'Stop': return print(json.dumps({'decision': 'block', 'reason': w}))
        if w: return print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': w}}))
        if d.get('hook_event_name') == 'Stop': return
        r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path') or '', sub=is_subagent(d))
        kind = next((k for k in ('KEEP TALKING', 'LONG SILENT CALL') if r and r.startswith(k)), None)
        if kind and not first_time(d, reminder_key(kind, d.get('transcript_path') or '')): r = None
    except Exception as e:  # fail open
        sys.stderr.write(f'thread_guard error: {e}\n'); return
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    main()
