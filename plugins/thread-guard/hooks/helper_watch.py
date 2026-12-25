#!/usr/bin/env python3
"""Part of the thread_guard.py hook (before and after every call): a thread waiting on a helper still answers Kilian and keeps him updated (RULES 57;
Kilian 2026-12-23, after one helper left two of his messages unanswered for over 20 minutes: "that shouldn't happen", "you
shouldn't be able to not update me, what happened to the enforcement of that rule?").

What decides it (tried 2026-12-23): a thread reads his message only between its own calls. The harness ends a foreground command
when he writes; it never ends the wait for an Agent call, whatever run_in_background says. The only hooks that run in that wait
are those on the helper's own calls, and only the helper itself can read the thread. So, for every helper (agent_id):
1. LOOK, every 15 seconds (Kilian 12-23, after a separate session per helper and a look with every step: "okay just do the 15
   second thing i guess"): read_thread with no thread_id (project chat: read_project_chat from cursor "newest_first:"), limit 1,
   beside its other calls. A note asks for it once it is due; the next batch without one is refused. The hook isn't told which
   calls were sent together, so a batch begins at a call that starts PAUSE_S or more after the last event, and a call is refused
   only at the second such pause since the look came due: a look sent beside a call but started after it then never counts
   against that call (live test 12-23, when it did: 7 of 7 refused).
   A look is done only when its page shows a message of his or the thread's own answer, or reaches back to a row already seen: a
   hand-off row can cover his message. Until then a page LONGER times as long is owed, and a shorter one is refused.
2. WAITING. His messages with no answer after them, and sent after the thread's last step before the helper (an earlier one the
   thread has seen itself), or handed on by the coordinator as an order to stop (STOP NOW:) when the
   row names his message (relay_message_ids: so for one from the project chat; a row for one from another thread names none). The OLDEST is saved as this session's marker until the
   thread answers, so writing again never makes him wait longer, and is written into the record as the server gave it.
3. AN ANSWERER REPLIES, THE HELPER WORKS ON (Kilian 2026-12-24, after a review of 144,000 tokens was cut off with no verdict because he wrote: "WHAT????? WHY",
   "THATS DUCKING STUPID FIGURE IT OUT!!!!"). Agent calls of one batch run side by side, so the thread starts each helper together with an answerer
   (agents/answerer.md), which sleeps in answer_copy.py. The marker wakes it; it reads the thread and its record, answers him and sleeps on; its post goes into
   the thread's record as the thread's own (live tests 12-24: two agents of one batch ran undisturbed side by side; an agent's new post was accepted). A fork, which holds the whole conversation,
   was tried first: every call of it costs the thread's full context (258,000 tokens in one thread) whether he writes or not. An Agent call with
   no answerer beside it is refused (copy_first), except the two reviewers of a single item (SHORT): they run to their end, and he is answered right after.
   HAND BACK, for every helper as before 12-24, only when he orders it (the answerer runs `answer_copy.py stop`; the coordinator writes STOP NOW:), no answerer is
   running, or he has waited STATUS_S - NUDGE_S with no answer. A call already running ends by itself. A stopped helper can't be resumed, so its report
   carries everything it found.
   A helper's own command that may run past LONG_S in the foreground is refused: it can't look meanwhile (the harness doesn't end
   a helper's command for a message, 12-23), so it goes in the background and is waited for in short steps.
4. If nobody answered him, after the Agent call the thread gets his words and what to do: a short answer first, then a helper with what is left.
5. UPDATES. From STATUS_S - NUDGE_S since the last post or changed checklist a note gives the helper the checklist to update; at
   STATUS_S its next call is refused until a change has gone through (one held by a wording rule doesn't count: reword it).
The hand-back is never dropped: every helper can do it. A look or a checklist change can be impossible (a type without the
tool): that ask is dropped (the look for good, the change for its period) after MAX_REFUSED batches refused without a try (calls of
one batch count once: the helper has read no refusal between them).
6. SIDE BY SIDE (2026-12-24: a helper read about 107 threads one after another, 104 minutes). When a thread, or a session's events, is
   the third in a row read on its own, a note says to put all that are left into one batch. For the thread itself too.
Only in a project session. thread_guard.py calls it, so chats already running get it with the next
script update (they don't reload hooks.json). Fails open on any error.
Tests: python3 plugins/thread-guard/hooks/test_helper_watch.py
"""
import datetime as dt, glob, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import session_log as SL
import thread_guard as TG
import kept_call

REPLY_S, NUDGE_S = TG.REPLY_S, TG.NUDGE_S
STATUS_S = int(os.environ.get('ANSWER_FIRST_SECONDS', '300'))   # RULES 57, as in answer_first.py
LOOK_S = 15     # Kilian 2026-12-23
PAUSE_S = 1     # 12-23, 95 helpers: 51 calls began under 0.05 s after the last one ended, 910 of 1,373 a second or more after it
LONGER = 4      # his busiest two minutes that day brought three rows
LONG_S = LOOK_S   # a look can't come before the command it waits for ends (2026-12-24)
MAX_REFUSED = 3
THREAD, CHAT, CHECKLIST = 'mcp__hearthbot__read_thread', 'mcp__hearthbot__read_project_chat', 'mcp__hearthbot__update_progress_checklist'
LOOKS = (THREAD, CHAT)
NEWEST = 'newest_first:'
ONE_EACH = {THREAD: 'thread_id', 'mcp__claude-code-remote__list_events': 'session_id'}   # reads of one whole thread each
SHORT = ('pre-send-auditor', 'new-work-reader')   # each reads one brief on one item: an audit's median is 38 s, a reading on 12-24 took 7 s
WAIT_CMD = re.compile(r'\s*python3\s+(?:\S*/)?answer_copy\.py\s+wait\s*')
COPY_MAY = ('Bash', 'Read', 'Grep', 'Glob', 'ToolSearch')   # and the reads of the thread and of memory
COPY_POSTS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__react', 'mcp__hearthbot__request_decision', 'mcp__hearthbot__post_widget')
COPY_READS = re.compile(r'mcp__(?:hearthbot__(?:read|list)_|memory__memory_(?:read|list|search)$)')
NO_ANSWER = ('status', 'activity')   # rows the server writes for checklists, hand-offs and taps: they answer nobody


def folder(ev): return os.path.join(SL.LOG_DIR, SL._sid(ev), 'watch')


def load(p):
    try: return json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError): return {}


def save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f'{p}.{os.getpid()}.{time.time_ns()}'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(d, f)
    os.replace(tmp, p)


def when(s):
    try: return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00')).timestamp()
    except ValueError: return None


def exempt(ev):
    """The reviewers of one item (SHORT): they run to their end, so they neither look nor hand back."""
    return str(ev.get('agent_type') or '').endswith(SHORT)


def wrote(ev):
    """Is this a session in which Kilian can write? Its record then marks where each turn began (session_log.mark_turn)."""
    return TG._events(SL.main_log(ev))[0]


# ---- who is waiting ----
def is_answer(m):
    """A row of the thread's that reached him as words: a post, a card or a widget. Not a checklist or a hand-off row."""
    b = m.get('body') or ''
    if b.startswith('{'):
        try: return json.loads(b).get('kind') not in NO_ANSWER
        except (ValueError, AttributeError): return not re.match(r'\{"kind":\s*"(?:%s)"' % '|'.join(NO_ANSWER), b)
    return True


STOP = 'STOP NOW:'   # the coordinator's mark on such an order; the senders have it from project memory (helper-answer-1223.md)


def his(m):
    """(id, words) when the row is a message of his, or an order of his to stop that the coordinator hands on: with his message attached and its
    words opening with STOP. Any other note stops no helper: he wrote it in another chat, which answers him there (18 reviewer runs lost, 12-24)."""
    if m.get('author') == 'user': return m['id'], m['body']
    try: b = json.loads(m['body']) if m['body'].startswith('{') else {}
    except ValueError: return None
    if isinstance(b, dict) and b.get('direction') == 'received' and b.get('text') == 'From coordinator' and b.get('relay_message_ids') and str(b.get('content') or '').lstrip().startswith(STOP):
        return b['relay_message_ids'][-1], 'The coordinator hands on a message of his: ' + str(b.get('content') or '')
    return None


def waiting(msgs, seen, since=0):
    """His oldest message nobody has answered, from the server's rows: {id, at, body}; None when there is none. One of `seen`, or from before the
    thread's last step ahead of its helpers (since), has reached the thread itself."""
    w = None
    for m in sorted(msgs, key=lambda m: when(m.get('created_at')) or 0, reverse=True):
        h = his(m)
        if h:
            if h[0] in seen or (when(m.get('created_at')) or since) < since: break
            w = dict({'stop': True} if m.get('author') != 'user' or w and w.get('stop') else {}, id=h[0], at=m.get('created_at') or '', body=h[1])   # stop: handed on, here or later
        elif is_answer(m): break
    return w


def mark_path(ev): return os.path.join(folder(ev), 'waiting.json')


def open_mark(ev):
    """The message he is waiting on, until a reply that reached him has gone out since it was found."""
    w = load(mark_path(ev))
    if not w: return None
    _, evs, refused = TG._events(SL.main_log(ev))
    if any(e[0] == 'line' and e[3] and e[1] not in refused and e[2].timestamp() > w['found'] for e in evs): return None
    return w


def stop_path(ev): return os.path.join(folder(ev), 'stop.json')


# ---- the answerer ----
ANSWERERS = ('answerer', 'general-purpose')   # the second where a chat that began before 0.3.97 can't load the first


def is_copy_call(inp): return str(inp.get('subagent_type') or '').endswith(ANSWERERS) and 'answer_copy.py wait' in str(inp.get('prompt') or '')


def results(ev):
    """(ids of the thread's Agent calls that ended or were refused, ids of the agents that ended)."""
    calls, over = set(), set()
    try: f = open(SL.main_log(ev), encoding='utf-8')
    except OSError: return calls, over
    with f:
        for l in f:
            if 'tool_' not in l: continue
            try: e = json.loads(l)
            except ValueError: continue
            c = (e.get('message') or {}).get('content')
            for x in c if isinstance(c, list) else []:
                if not isinstance(x, dict): continue
                if x.get('type') == 'tool_use' and x.get('name') in ('Agent', 'Task'):
                    calls.add(x.get('id'))   # written when the call ends or is refused, never while it runs (session_log.record_call)
                if x.get('type') == 'tool_result' and x.get('tool_use_id') in calls:
                    t = x['content'] if isinstance(x.get('content'), str) else json.dumps(x.get('content'))
                    over.update(re.findall(r'"agentId":\s*"(\w+)"', t))
    return calls, over


def started(ev):
    """Every Agent call of the thread as its own hook saw it start: {call id: {id, at, copy}}."""
    return {d['id']: d for d in (load(p) for p in glob.glob(os.path.join(glob.escape(folder(ev)), 'call-*.json'))) if d.get('id')}


def agents(ev):
    """{agent id: its state} of the helpers and copies that have made a call."""
    return {os.path.basename(p)[len('agent-'):-len('.json')]: load(p) for p in glob.glob(os.path.join(glob.escape(folder(ev)), 'agent-*.json'))}


def helpers_left(ev, now):
    """Does a helper still run beside the copy? A call neither ended nor refused and, once it is REPLY_S old, a helper that has shown
    itself: a call stopped outside the hooks leaves no result, and must not keep the copy, and so the thread, waiting."""
    calls, over = results(ev)
    left = [d['at'] for i, d in started(ev).items() if i not in calls and not d.get('copy')]
    if not left: return False
    return now - max(left) < REPLY_S or any(i not in over and not st.get('copy') and st.get('start', 0) >= min(left) for i, st in agents(ev).items())


def copy_runs(ev):
    over = results(ev)[1]
    return any(st.get('copy') and not st.get('handed') and i not in over for i, st in agents(ev).items())


COPY_PROMPT = ('A helper of this thread works beside you; your only job is to answer Kilian if he writes while it runs. Run this now with timeout 300000, and do '
               'what it prints until it says the helpers are done: python3 {me} wait\n'
               "Do none of the thread's work, and change no file.")


def copy_first(ev, now, tries=30, pause=SL.BATCH_WAIT_S / 2):
    """The thread starts an agent: noted, and refused when it is a helper with no answerer started beside it."""
    inp, i = ev.get('tool_input') or {}, str(ev.get('tool_use_id') or time.time_ns())
    copy = is_copy_call(inp)
    save(os.path.join(folder(ev), f'call-{SL._clean(i)}.json'), {'id': i, 'at': now, 'copy': copy})
    if copy or str(inp.get('subagent_type') or '').endswith(SHORT) or not wrote(ev): return None
    for n in range(tries):   # the hooks of one batch run at the same time: the copy's note may come a moment later
        calls = results(ev)[0]
        if any(d.get('copy') and k not in calls and now - d['at'] < REPLY_S for k, d in started(ev).items()): return None
        if n + 1 < tries: time.sleep(pause)
    return out('PreToolUse', deny=(
        'ANSWERER MISSING (RULES 57; Kilian 2026-12-24, on helpers cut off because he wrote: "FIGURE IT OUT"). You can\'t read him while an agent runs, so '
        'send this agent again in ONE batch with an answerer, the answerer FIRST. One serves every agent of the batch. It is an Agent call with subagent_type '
        '"thread-guard:answerer" (if that type cannot be loaded: "general-purpose"), description "Answer Kilian meanwhile" and exactly this prompt:\n'
        + COPY_PROMPT.format(me=os.path.join(SL.HERE, 'answer_copy.py'))))


def copy_call(ev, now, kind, tool, st):
    """One call of the copy: it only answers, and what it posts is the thread's own line."""
    if tool == 'SubagentHandback': st['handed'] = now; return None
    if kind == 'PreToolUse':
        if tool in COPY_MAY + COPY_POSTS or COPY_READS.match(tool): return None
        return out(kind, deny='ANSWERER: you only answer Kilian. Leave this to the thread: name it in your report, and go on with answer_copy.py wait.')
    if kind == 'PostToolUse' and own_look(tool, ev.get('tool_input') or {}): copy_read(ev, now)
    if kind == 'PostToolUse' and tool in COPY_POSTS: SL.record_call({k: v for k, v in ev.items() if k != 'agent_id'})
    return None


def newest_path(ev): return os.path.join(folder(ev), 'newest.json')   # his newest message put on record while a helper ran


def found(ev, m, now):
    w = dict(m, found=now)
    save(mark_path(ev), w); record(ev, w, now)
    return w


def record(ev, m, now):
    """His message as the server gave it, into the thread's record, as one that arrived in this turn: a later post answers it, with no review (0.3.82)."""
    save(newest_path(ev), m)
    body = m['body'].replace('<', '&lt;')
    text = (f'<wake reason="found by a helper">\n<message trigger="true" from="human" trust="principal" id="{m["id"]}" '
            f'sent-at="{m["at"]}">{body}</message>\n</wake>')
    SL._append(SL.main_log(ev), [{'type': 'user', 'timestamp': SL._iso(dt.datetime.fromtimestamp(now, dt.timezone.utc)),
                                  'sessionId': ev.get('session_id'), 'promptId': ev.get('prompt_id'), 'source': 'thread-guard-log',
                                  'message': {'role': 'user', 'content': text}}])


def copy_read(ev, now):
    """The copy read the thread: whatever he wrote since the message that woke it goes on record too, so the copy's post answers it for good."""
    import kilian_log
    mark, seen = load(mark_path(ev)), ids(ev)
    for m in sorted(kilian_log.parse(ev.get('tool_response')), key=lambda m: when(m.get('created_at')) or 0):
        h = his(m)
        if not h or h[0] in seen or not mark or (when(m.get('created_at')) or 0) < (when(mark['at']) or 0): continue
        w = dict({'stop': True} if m.get('author') != 'user' else {}, id=h[0], at=m.get('created_at') or '', body=h[1])
        if not open_mark(ev): found(ev, w, now)
        else:
            record(ev, w, now)
            if w.get('stop'): save(mark_path(ev), dict(load(mark_path(ev)), stop=True))


# ---- updates ----
def last_status(ev):
    """(time of the last post or changed checklist by the thread or a helper, or of the turn's start; the checklist now)."""
    main = SL.main_log(ev)
    _, evs, refused = TG._events(main)
    times = [e[2].timestamp() for e in evs if e[0] == 'line' and e[1] not in refused]
    lists = []
    for p in [main] + glob.glob(os.path.join(glob.escape(main[:-len('.jsonl')]), 'subagents', '*.jsonl')):
        try: f = open(p, encoding='utf-8')
        except OSError: continue
        held, mine = set(), []
        with f:
            for l in f:
                turn = p == main and '<wake' in l
                if CHECKLIST not in l and not turn and '"is_error": true' not in l: continue
                try: e = json.loads(l)
                except ValueError: continue
                c, at = (e.get('message') or {}).get('content'), when(e.get('timestamp'))
                if at is None: continue
                if turn and e.get('type') == 'user' and '<wake' in TG.text_of(c): times.append(at)   # a turn began
                for x in c if isinstance(c, list) else []:
                    if not isinstance(x, dict): continue
                    if x.get('type') == 'tool_result' and x.get('is_error'): held.add(x.get('tool_use_id'))
                    if x.get('type') == 'tool_use' and x.get('name') == CHECKLIST:
                        mine.append((at, x.get('id'), str((x.get('input') or {}).get('text') or '')))
        lists += [(at, s) for at, i, s in mine if i not in held]   # one held by a wording rule reached nobody
    lists.sort()
    text = ''
    for at, s in lists:
        if s != text: times.append(at); text = s
    return (max(times) if times else None), text


# ---- what the helper is told ----
def handback_text(w):
    return (f'KILIAN IS WAITING (RULES 57). He wrote at {w["at"]}: "{w["body"][:600]}" The thread that started you can\'t read it '
            'until you hand back, so hand back NOW; every other call is refused. You can\'t be resumed, so the report must hold '
            'everything: first ONE plain sentence on what is being done right now (the thread answers him with it); then every finding '
            'or conclusion so far with its source; what was checked and holds; files changed; what is half done; what is left. A review or '
            'a check gives NO verdict, pass or fail line, whatever its brief says: only "Not finished" and what it had covered. Don\'t '
            'answer him yourself.')


def look_text(n=1):
    how = (f'mcp__hearthbot__read_thread with only limit {n} (no thread_id; if you work for the project chat: '
           f'mcp__hearthbot__read_project_chat with cursor "newest_first:" and limit {n})')
    if n > 1: return ('LOOK FOR KILIAN (RULES 57): every row on that page is new and none is his, so a message of his can be under them. '
                      f'Put {how} first in your next batch, then go back to limit 1.')
    return ('LOOK FOR KILIAN (RULES 57): the thread that started you can\'t read his messages while you run. Put ' + how
            + ' first in your next batch, beside your other calls, and go on working.')


def status_text(quiet, text):
    cur = f'The checklist now:\n{text}\n' if text else 'There is no checklist yet: a short header, a blank line, then one step a line.\n'
    return (f'UPDATE KILIAN (RULES 57): nothing has changed for him in {int(quiet // 60)} min. Put mcp__hearthbot__update_progress_checklist '
            'first in your next batch, beside your other calls: the same list, with only the step in progress (✱) changed to say in plain '
            'words what you are doing right now. Then go on working. If you have no such tool (the project chat has none), carry on: this stops after a few steps.\n' + cur)


def out(kind, text=None, deny=None):
    h = {'hookEventName': kind}
    if deny: h.update(permissionDecision='deny', permissionDecisionReason=deny)
    else: h['additionalContext'] = text
    return {'hookSpecificOutput': h}


def refuse(st, what, text):
    """The refusal of a look or a checklist change that is due; None once MAX_REFUSED batches in a row were refused it."""
    n, last = st.setdefault('refused', {}).get(what, [0, None])
    if st['batch'] != last: n += 1
    st['refused'][what] = [n, st['batch']]
    return text if n <= MAX_REFUSED else None


def limit(inp):
    try: return int(inp.get('limit') or 50)   # none given: the server's default
    except (TypeError, ValueError): return 50


def before_agent(ev):
    """When the thread's last step before its newest Agent call ended: a message sent while it was starting the helper is new."""
    prev = at = None
    try: f = open(SL.main_log(ev), encoding='utf-8')
    except OSError: return None
    with f:
        for l in f:
            try: e = json.loads(l)
            except ValueError: continue
            c = (e.get('message') or {}).get('content')
            if any(isinstance(x, dict) and x.get('type') == 'tool_use' and x.get('name') in ('Agent', 'Task')
                   for x in (c if isinstance(c, list) else [])): at = prev
            else: prev = when(e.get('timestamp')) or prev
    return at


def due(st, now): return now - st['look'] >= LOOK_S or st.get('need', 1) > 1


def own_look(tool, inp):
    if tool == THREAD: return not inp.get('thread_id')
    return tool == CHAT and str(inp.get('cursor') or '').startswith(NEWEST)


def helper(ev, now):
    kind, tool, inp = ev.get('hook_event_name'), str(ev.get('tool_name') or ''), ev.get('tool_input') or {}
    p = os.path.join(folder(ev), 'agent-' + SL._clean(ev['agent_id']) + '.json')
    st = load(p)
    if not st: st = {'start': now, 'look': now, 'pauses': 0, 'batch': 0, 'last': now, 'on': wrote(ev), 'seen_to': before_agent(ev) or now}
    if not st['on']:
        save(p, st); return None
    if kind == 'PreToolUse' and now - st['last'] >= PAUSE_S:
        st['batch'] += 1
        if due(st, now): st['pauses'] += 1   # batches begun since the look came due
    st['last'] = now
    if kind == 'PreToolUse' and tool == 'Bash' and WAIT_CMD.fullmatch(str(inp.get('command') or '')): st['copy'] = True
    try: return copy_call(ev, now, kind, tool, st) if st.get('copy') else _helper(ev, now, kind, tool, inp, st)
    finally: save(p, st)


def _helper(ev, now, kind, tool, inp, st):
    pre = kind == 'PreToolUse'
    w = open_mark(ev)
    if tool == 'SubagentHandback': return None
    s = load(stop_path(ev))
    if not s or st['start'] >= s['stopped']: s = None   # a helper started after his order is none of it
    if not pre and own_look(tool, inp):
        import kilian_log
        msgs = kilian_log.parse(ev.get('tool_response')) if kind == 'PostToolUse' else []
        if msgs:
            m = None if w else waiting(msgs, ids(ev), before_agent(ev) or 0)
            if m: w = found(ev, m, now)
            times = [when(x.get('created_at')) or 0 for x in msgs]
            if min(times) <= st['seen_to'] or any(his(x) or is_mine(x) for x in msgs):
                st['seen_to'], st['need'] = max(times + [st['seen_to']]), 1
            elif not w:   # nothing settled: the look is still owed, on a longer page
                st['need'], st['pauses'], st['asked_look'] = LONGER * len(msgs), 0, True
                return out(kind, look_text(st['need']))
    if w and not w.get('stop') and now - w['found'] <= STATUS_S - NUDGE_S and copy_runs(ev): w = None   # the copy answers him, the work goes on
    w = s or w
    if w:
        if pre: return out(kind, deny=handback_text(w))
        if st.get('told') == w['id']: return None
        st['told'] = w['id']
        return out(kind, handback_text(w))
    if pre:
        if tool == 'Bash' and not inp.get('run_in_background') and long_run(inp) > LONG_S:
            return out(kind, deny=f'LONG COMMAND (RULES 57): this may run {int(long_run(inp))} s, and you can\'t look for a message of Kilian\'s '
                                  f'meanwhile. Give a short one a timeout of {LONG_S * 1000}. Send a longer one with run_in_background: true, then wait '
                                  f'for it in steps (sleep 10 with that timeout, then read its output file).')
        if own_look(tool, inp):
            if limit(inp) < st.get('need', 1): return out(kind, deny=look_text(st['need']))
            st['look'], st['pauses'], st['asked_look'] = now, 0, False; st.get('refused', {}).pop('look', None); return None
        if tool == CHECKLIST: st['trying'] = st['batch']; return None   # the other calls of this batch go on beside it
        if tool == 'ToolSearch': return None   # it may be loading the very tool it is asked for
        if st['pauses'] > 1 and st.get('asked_look'):
            r = refuse(st, 'look', look_text(st.get('need', 1)))
            if r: return out(kind, deny=r)
            st['no_look'], st['asked_look'] = True, False   # it can't look: not asked again
        q, text = quiet(ev, st, now)
        if q > STATUS_S and st.get('trying') != st['batch'] and not kept_call.saves_file(tool, inp):   # a call that only saves a file is never held for a status
            r = refuse(st, 'status', status_text(q, text))
            if r: return out(kind, deny=r)
            st['status'] = now; st['refused'].pop('status')
        return None
    if tool == CHECKLIST: st['fresh'] = 0; st.get('refused', {}).pop('status', None); return None   # read again: the same list is no news
    notes = []
    if due(st, now) and not st.get('asked_look') and not st.get('no_look'):
        st['asked_look'] = True; notes.append(look_text(st.get('need', 1)))
    q, text = quiet(ev, st, now)
    if q > STATUS_S - NUDGE_S and now - st.get('noted', 0) > NUDGE_S: st['noted'] = now; notes.append(status_text(q, text))
    return out(kind, '\n'.join(notes)) if notes else None


def long_run(inp):
    try: return float(inp.get('timeout') or 120000) / 1000   # none given: the harness's 120 s
    except (TypeError, ValueError): return 120


def is_mine(m): return m.get('author') != 'user' and is_answer(m)


def ids(ev):
    """The ids of his messages that a helper found and put on record: those are known."""
    out = set()
    try: f = open(SL.main_log(ev), encoding='utf-8')
    except OSError: return out
    with f:
        for l in f:
            if 'cmsg_' not in l: continue
            try: e = json.loads(l)
            except ValueError: continue
            if e.get('type') == 'user': out.update(re.findall(r'\bcmsg_\w+', TG.text_of((e.get('message') or {}).get('content'))))
    return out


def quiet(ev, st, now):
    """(seconds since the last status, the checklist now). The records are read only when a status can be due."""
    if now - max(st.get('status', 0), st.get('fresh', 0)) <= STATUS_S - NUDGE_S: return 0, ''
    t, text = last_status(ev)
    st['fresh'] = t or st['start']
    return now - max(st['fresh'], st.get('status', 0)), text


def one_by_one(ev):
    """The note when the last two reads before this one each ran alone, all on different threads; None otherwise. A later page of a thread
    needs the one before it, so it neither counts nor breaks the row."""
    what = lambda name, inp: '' if (inp or {}).get('cursor') else str((inp or {}).get(ONE_EACH.get(name)) or '')   # its first page
    if ev.get('hook_event_name') != 'PostToolUse' or not what(ev.get('tool_name'), ev.get('tool_input')): return None
    runs, ends, began = {}, {}, time.time() - float(ev.get('duration_ms') or 0) / 1000
    try: f = open(SL.log_path(ev), encoding='utf-8')
    except OSError: return None
    with f:
        for l in f:
            if 'tool_result' not in l and not any(k in l for k in ONE_EACH): continue
            try: e = json.loads(l)
            except ValueError: continue
            c, at = (e.get('message') or {}).get('content'), when(e.get('timestamp'))
            for x in c if isinstance(c, list) and at is not None else []:
                if not isinstance(x, dict): continue
                if x.get('type') == 'tool_use' and what(x.get('name'), x.get('input')): runs[x.get('id')] = (at, what(x['name'], x['input']))
                if x.get('type') == 'tool_result': ends[x.get('tool_use_id')] = at
    R = sorted((at, ends[i], w) for i, (at, w) in runs.items() if i in ends and at < began and i != ev.get('tool_use_id'))[-3:]
    R.append((began, 0, what(ev['tool_name'], ev['tool_input'])))   # its own batch is not known yet, so only the two before it are judged
    if len(R) < 3 or len({r[2] for r in R[-3:]}) < 3 or any(b[0] < a[1] for a, b in zip(R, R[1:])): return None
    return ('ONE AT A TIME: the last reads each ran alone, on different threads. If more are left, send them together, several '
            'calls in one batch with a small page size, not one after another.')


def after_agent(ev):
    """The thread after its Agent call: his words, and what to do first."""
    w = open_mark(ev)
    if not w: return None
    return out(ev.get('hook_event_name'), (
        f'ANSWER KILIAN FIRST (RULES 57). He wrote at {w["at"]}, while the helper ran: "{w["body"][:2000]}" Post one or two sentences now '
        'that answer him, with what the helper says is being done; a short answer passes its review fastest. The full account, if '
        'he needs one, is the next post. Then start a helper with what its report says is left.'))


def answer(ev):
    """The hook output for one call of a helper, or of the thread after its helper; None when there is nothing to say."""
    try:
        if os.environ.get('CLAUDE_CODE_PROJECTS_SESSION') != '1': return None
        side = one_by_one(ev)
        if ev.get('agent_id'):
            r = None if exempt(ev) else helper(ev, time.time())
            return r or (out(ev['hook_event_name'], side) if side else None)   # his message, a look or an update comes first
        if side: return out(ev['hook_event_name'], side)
        if ev.get('tool_name') in ('Agent', 'Task'):
            return copy_first(ev, time.time()) if ev.get('hook_event_name') == 'PreToolUse' else after_agent(ev)
    except Exception as e:   # fail open
        sys.stderr.write(f'helper_watch: {type(e).__name__}: {e}\n')
    return None
