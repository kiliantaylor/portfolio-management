#!/usr/bin/env python3
"""PreToolUse hook (account plugin): never leave Kilian waiting in silence (Kilian 2026-12-01: "this is still taking too long
and you're not telling me what you're doing", "you were supposed to enforce it in code", "find a workaround").

Repo hooks in .claude/settings.json do not run in project threads, so this ships as an account plugin, which does load.
It only acts in thread sessions (a <wake> in the transcript) and never blocks the thread tools (mcp__hearthbot__*).

1. REPLY FIRST. Once Kilian's newest message is REPLY_S (60 s) old with no reply (post_message, request_decision,
   post_widget) since it, every other tool is refused until one goes out. A reaction or checklist update does not count.
2. KEEP TALKING. While Kilian is around (his newest message is under ACTIVE_S, 30 min, old), a chat line must go out at
   least every BEAT_S (3 min). Every other tool is refused once the last line (or his message, if later) is older than that.
3. NO LONG SILENT CALLS. While Kilian is around, a foreground call must end before the silence budget runs out:
   age of the last line + the call's longest run (Bash: its timeout, default 120 s; an Agent with
   run_in_background: false: 10 min) must be under MAX_SILENCE_S (5 min). Run long steps with run_in_background: true, then post status
   while they run.
Whose messages count: Kilian's own (from="human", trust="principal", trigger="true") and his messages the COORDINATOR
forwards (<cited author="user"> inside <relay from="coordinator">), since he is waiting on this thread for those. A cited
message inside a relay from another thread does not count: that thread already answered him (2026-12-01: a relayed
thread message restarted the reply clock and kept KEEP TALKING on for 30 min). For "around", a forwarded message is aged
from when he wrote it (its at="..."), not from when it arrived; so is his own message (its sent-at="...", 2026-12-14: a
thread spawned on a 3 h old message was made to post status every 3 min).
SUBAGENTS: none of the three parts applies to a subagent's own tool calls (hook input carries agent_id). A subagent cannot
post in the thread, so only the parent's lines count, and the parent may have ended its turn while background agents run;
2026-12-02 the CRDO citation-gate checkers were refused every read, fetch and their shard write after 3 min. The parent
thread stays bound: its own calls are still checked against its own lines.
OPEN CARDS: while open_cards_stop.py would refuse a chat line (cards went out earlier in this turn, or this turn is a tap
on one card while others of the set are still open; RULES 5), none of the three parts applies, so the two hooks never
demand and refuse the same line.
EARLY NUDGE (Kilian 2026-12-07, token log: every refused call is a full round trip at the session's context size): the same
script runs as a PostToolUse hook and, once a reply is owed or the quiet time is within NUDGE_S (60 s) of BEAT_S, adds a
one-line reminder to the tool result so the status line goes out in the next batch and no call is refused. Once per quiet
spell (a marker file in the temp folder keyed by session and the last line's time).
Fails open on any error (a broken check must not stop all work).
Tests: python3 plugins/thread-guard/hooks/test_thread_guard.py
"""
import json, os, re, sys, datetime as dt

REPLY_S = int(os.environ.get('THREAD_GUARD_REPLY_S', '60'))
BEAT_S = int(os.environ.get('THREAD_GUARD_BEAT_S', '180'))
ACTIVE_S = int(os.environ.get('THREAD_GUARD_ACTIVE_S', '1800'))
MAX_SILENCE_S = int(os.environ.get('THREAD_GUARD_MAX_SILENCE_S', '300'))
GRACE_S = 15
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


def state(path):
    """(is thread, arrival of Kilian's newest message, replied since it, time of the last chat line, when he wrote it)."""
    wake, seen, last_h, replied, last_line, wrote = False, set(), None, True, None, None
    try: f = open(path, encoding='utf-8')
    except OSError: return wake, last_h, replied, last_line, wrote
    with f:
        for l in f:
            try: e = json.loads(l)
            except ValueError: continue
            if e.get('isSidechain'): continue
            m = e.get('message') or {}
            if e.get('type') == 'user':
                t = text_of(m.get('content'))
                if '<wake' in t: wake = True
                for i, at in human_msgs(t):
                    if i in seen: continue
                    seen.add(i)
                    if ts(e): last_h, replied, wrote = ts(e), False, min(x for x in (at, ts(e)) if x is not None)
            elif e.get('type') == 'assistant':
                for x in m.get('content') or []:
                    if isinstance(x, dict) and x.get('type') == 'tool_use':
                        if x.get('name') in REPLY_TOOLS and last_h is not None: replied = True
                        if x.get('name') in LINE_TOOLS and ts(e): last_line = ts(e)
    return wake, last_h, replied, last_line, wrote


def cards_hold_lines(path):
    """True while open_cards_stop.py refuses chat lines (RULES 5): then this hook must not demand one."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import open_cards_stop as ocs
        return ocs.verdict(ocs.scan(path)) is not None
    except Exception:
        return False


def longest_run(tool, inp):
    if tool == 'Bash':
        if inp.get('run_in_background'): return 0
        try: return min(float(inp.get('timeout') or 120000), 600000) / 1000
        except (TypeError, ValueError): return 120
    if tool in ('Agent', 'Task') and inp.get('run_in_background') is False: return 600  # agents default to background
    return 0


def is_subagent(d):
    """True when the hook fires for a subagent's tool call: Claude Code puts agent_id in the hook input then."""
    return bool(d.get('agent_id')) or '/subagents/' in str(d.get('transcript_path') or '')


def check(tool, inp, path, now=None, sub=False):
    if not tool or tool.startswith('mcp__hearthbot__') or sub: return None
    wake, last_h, replied, last_line, wrote = state(path)
    if not wake or last_h is None: return None
    if cards_hold_lines(path): return None
    now = now or dt.datetime.now(dt.timezone.utc)
    h_age = (now - last_h).total_seconds()
    if not replied and h_age > REPLY_S:
        return (f'REPLY FIRST (Kilian 2026-12-01: "you\'re not telling me what you\'re doing"). His newest message is '
                f'{int(h_age)} s old and has no reply. Post one now with mcp__hearthbot__post_message: what you already know, '
                'and what you are doing next. Every other tool is refused until then.')
    if (now - (wrote or last_h)).total_seconds() > ACTIVE_S: return None
    since = max(x for x in (last_line, last_h) if x is not None)
    quiet = (now - since).total_seconds()
    if quiet > BEAT_S:
        return (f'KEEP TALKING (Kilian 2026-12-01: "this is still taking too long and you\'re not telling me what you\'re '
                f'doing"). Kilian wrote {int((now - (wrote or last_h)).total_seconds() // 60)} min ago and your last chat line was {int(quiet)} s ago. Post a '
                'one-line status with mcp__hearthbot__post_message (what is running, what it found so far, what is next), '
                'then continue.')
    run = longest_run(tool, inp)
    # a call started within GRACE_S of a chat line whose timeout fits the limit could not be helped by one more line
    # (12-17 replay: a 300 s timeout 0-1 s after a status line was refused)
    if run and quiet + run > MAX_SILENCE_S and not (quiet <= GRACE_S and run <= MAX_SILENCE_S):
        return (f'LONG SILENT CALL (Kilian 2026-12-01). This {tool} call may run {int(run)} s in the foreground, and your '
                f'last chat line was {int(quiet)} s ago, so Kilian could wait over {MAX_SILENCE_S // 60} min with no word. '
                'Run it with run_in_background: true and post status while it runs, or post a status line now and use '
                'a shorter timeout.')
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
        return (f'beat-{since.isoformat()}', f'thread-guard: your last chat line was {int(quiet)} s ago. Put a one-line status '
                f'post_message in your NEXT call batch; KEEP TALKING refuses other tools after {BEAT_S} s of quiet.')
    return None


def post_main(d):
    r = nudge(d.get('transcript_path') or '', sub=is_subagent(d))
    if not r: return
    import tempfile, hashlib
    mark = os.path.join(tempfile.gettempdir(), 'thread_guard_nudge_' +
                        hashlib.sha1(f"{d.get('session_id')}|{r[0]}".encode()).hexdigest()[:16])
    if os.path.exists(mark): return
    open(mark, 'w').close()
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': r[1]}}))


def main():
    try:
        d = json.load(sys.stdin)
        if d.get('hook_event_name') == 'PostToolUse': return post_main(d)
        r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path') or '', sub=is_subagent(d))
    except Exception as e:  # fail open
        sys.stderr.write(f'thread_guard error: {e}\n'); return
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    main()
