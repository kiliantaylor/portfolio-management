#!/usr/bin/env python3
"""Runs the thread-guard checks. `python3 run.py every`, which hooks.json starts once per event, runs every check that checks.json
names for the event and tool, each in a fork of this one process, and gives one merged answer (every() below).
`python3 run.py CHECK.py` runs one check, as sessions that loaded an older hooks.json still ask for.

Cloud threads have no transcript on disk (2026-12-08, see session_log.py). For each hook call this wrapper:
  1. when transcript_path is missing or empty, points it at session_log's stand-in transcript for this session (or the
     subagent's own log), so the check reads the same line format it always did;
  2. runs the check in this process (same stdin, argv, exit code) and copies its output;
  3. logs a PreToolUse deny into the session log as an is_error result, as the transcript would hold it, so checks that
     count refusals (wording allowances) and the token log (usage_log) still see them.
  4. writes when the check started and ended (session_log.clock), so a slow check shows in the nightly list of slow steps.
A failure in these steps never changes what the check decides.
Tests: python3 plugins/thread-guard/hooks/test_session_log.py
"""
import contextlib, hashlib, io, json, os, re, sys, time, types

T0 = time.time()

HERE = os.path.dirname(os.path.abspath(__file__))

# CHECK REBUILD (Kilian card 2026-12-20, scope he set 12-18: "forecasts, book, live numbers only"). A check may refuse only
# when it compares a figure or a file with the data. These checks judge wording or process, so their refusals reach the
# session as a note and the call goes through. The rules themselves stay in RULES.md.
ADVISORY = {
    'answer_first.py', 'artifact_watch.py', 'backtest_cost_check.py', 'card_check.py', 'card_number_check.py', 'class_check.py',
    'comment_resolve_check.py', 'comment_wake_check.py', 'fetch_fail_nudge.py',
    'filing_route_check.py', 'format_guard.py', 'found_work_check.py', 'kilian_log.py', 'memory_size_check.py',
    'own_choices_check.py', 'plugin_desc_check.py', 'rec_guard.py', 'relay_choices_check.py',
    'rule_check.py', 'sizing_copy_check.py', 'study_design_check.py', 'thread_guard.py', 'token_check.py',
    'update_speed_check.py', 'weak_spot_check.py', 'wording_check.py',
}
# Parts of a kept check that judged a post by what it names rather than by its figures.
ADVISORY_REASONS = {'book_check.py': ('BOOK-STALE',)}
NOTE = 'thread-guard note (not a refusal; Kilian card 2026-12-20 check rebuild): '
# Refusals an advisory check still makes: exact-word wording rules (Kilian 2026-12-21 "why are you allowed to ignore the
# notes, that defeats the exercise!!!"). A deny whose reason carries the mark stays a deny.
BINDING_MARKS = {
    # 5 minutes without an update refuse (Kilian 2026-12-23: "you shouldn't be able to not update me, what happened to the enforcement of that
    # rule?"): one changed checklist line, sent beside the next call, clears it.
    # Kilian 2026-12-21 "i need the blended research target impact quoted for each option always"; "if you do not have one ready
    # this is a process failure": an option without its research target, and a recommendation without its full case, stop the card.
    # An option the project refuses once he picks it (Broadcom optics card 2026-12-22) stops the card too.
    'card_check.py': ('CARD REFUSED (RULES 65', 'CARD REFUSED (OPTION CHECK'), 'rec_guard.py': ('FULL CASE', 'NO TEST BEHIND IT', 'REJECTED TEST'),   # the last two: Kilian 2026-12-25
    'thread_guard.py': ('KILIAN IS WAITING', 'LOOK FOR KILIAN', 'UPDATE KILIAN', 'LONG COMMAND', 'KILIAN IS OWED', 'ANSWERER'), 'answer_first.py': 'POST A STATUS',
    'wording_check.py': 'EXACT-WORD RULE'}
# HIS ORDERS GO THROUGH BY THEMSELVES (Kilian 2026-12-25, cmsg_01HdhANNPxz1f5xqDwR22cfLMH6tzUCy3xtRY12ukzDxFQ: "MAKE MY SHIT AUTOMATIC JUST TIE IT TO
# THE MESSAGES IMMEDIATELY PRECEDING YOU STARTING A NEW THREAD"). his_order.py finds those messages in the server's answers. In a thread that has them no check
# refuses a step, one written later included; its text comes along as a note. A thread with none is refused as before; messages not read yet count as his.
# Claude's own exceptions, not his words: what deletes data, changes a forecast or a frozen model, puts false figures or an unapproved Price Targets
# page live, or goes on after his stop order. {check: how its refusals that stay begin, () for all}
# What is sent to him or to another thread (mcp__hearthbot__) keeps its checks, so that nothing false reaches him.
STILL_REFUSE = {
    'data_delete_check.py': (), 'git_commit_check.py': ('SHARED GIT INDEX',),   # a commit there takes out other threads' files
    'forecaster_check.py': (), 'model_work_check.py': (), 'pick_check_guard.py': (), 'trace_check_guard.py': (), 'live_publish_gate.py': (),
    'audit_gate.py': (),   # outside messages: a session writing its own review verdict
    'stop_check.py': (),
    'deny_rule_check.py': ()}   # the app refuses these by itself, so as a note the step would still be refused, without its reason
STEP = 'thread-guard note (not a refusal, the step went through: {why}). Never stop or redo work for this; where it is quick and helps, do it from here on: '


def his_step(name, ev, reason=''):
    """The note that goes with a refusal of a step Kilian ordered, which goes through; '' when the refusal stands."""
    tool = str(ev.get('tool_name') or '')
    if ev.get('hook_event_name') != 'PreToolUse' or not tool or tool.startswith('mcp__hearthbot__'): return ''
    if name in STILL_REFUSE and (not STILL_REFUSE[name] or reason.startswith(STILL_REFUSE[name])): return ''
    import his_order
    got, ids = his_order.of(ev)
    if got == 'none': return ''
    return STEP.format(why='this thread works on his order, ' + ', '.join(ids[:3]) if got == 'his' else "his messages have not been read here yet, so it counts as his order. Next, " + his_order.READ)


def _marks(name):
    m = BINDING_MARKS.get(name) or ()
    return (m,) if isinstance(m, str) else tuple(m)


def soften(script, text, event='PreToolUse', ev=None):
    """The check's output with any refusal turned into a note, when the check (or that reason) is advisory."""
    name = os.path.basename(script)
    keys = ADVISORY_REASONS.get(name)
    out = []
    for line in text.splitlines():
        try: d = json.loads(line)
        except ValueError:
            out.append(line); continue
        if not isinstance(d, dict):
            out.append(line); continue
        h = d.get('hookSpecificOutput') or {}
        reason = None
        if h.get('permissionDecision') in ('deny', 'ask'):
            reason = str(h.get('permissionDecisionReason') or '')
        elif d.get('decision') == 'block':
            reason = str(d.get('reason') or '')
        step = his_step(name, ev or {}, reason) if reason is not None else ''
        if not step and name not in ADVISORY and not keys:
            out.append(line); continue
        if not step and reason is not None and BINDING_MARKS.get(name) and reason.startswith(_marks(name)):
            out.append(line); continue
        if reason is None or (not step and keys and name not in ADVISORY and not any(k in reason for k in keys)):
            out.append(line); continue
        kind = h.get('hookEventName') or event
        prior = h.get('additionalContext')
        note = (step or NOTE) + reason + (('\n' + prior) if prior else '')
        out.append(json.dumps({'hookSpecificOutput': {'hookEventName': kind, 'additionalContext': note}}))
    return '\n'.join(out) + ('\n' if text.endswith('\n') else '')


# NO CHECK KEEPS KILIAN WAITING (12-23, see way_out.py): decided here because every check runs through here, a later one too.
def _lines(text, change):
    out = []
    for line in text.splitlines():
        try: d = json.loads(line)
        except ValueError: d = None
        out.append(json.dumps(change(d)) if isinstance(d, dict) else line)
    return '\n'.join(out) + ('\n' if text.endswith('\n') else '')


def no_words(name):
    """What a refusal says when its check said nothing (Kilian 2026-12-28: "never write permissions that block without giving claude a reason so it knows what exactly to fix")."""
    return (f'{name} refused this and gave no reason, which is a fault in that check, not in your step. Read what it refuses in {os.path.join(HERE, name)}, change that part of the step, '
            'and tell the coordinator that the check needs a reason.')


def _refusal(d):
    h = d.get('hookSpecificOutput') or {}
    if h.get('permissionDecision') in ('deny', 'ask'): return str(h.get('permissionDecisionReason') or '') or 'refused'
    return (str(d.get('reason') or '') or 'refused') if d.get('decision') == 'block' else None


def with_words(path, text):
    def change(d):
        h, w = d.get('hookSpecificOutput') or {}, no_words(os.path.basename(path))
        if h.get('permissionDecision') in ('deny', 'ask') and not str(h.get('permissionDecisionReason') or '').strip(): h['permissionDecisionReason'] = w
        if d.get('decision') == 'block' and not str(d.get('reason') or '').strip(): d['reason'] = w
        return d
    return _lines(text, change)


def refusals(text):
    out = []
    for line in text.splitlines():
        try: d = json.loads(line)
        except ValueError: continue
        if isinstance(d, dict) and _refusal(d) is not None: out.append(_refusal(d))
    return out


def refuses(text): return bool(refusals(text))


def keep_going(text):
    """No check may end the turn: a thread that is stopped cannot answer him. The reason stays, as a note."""
    def change(d):
        if d.get('continue') is not False: return d
        d = {k: v for k, v in d.items() if k not in ('continue', 'stopReason')}
        return dict(d, systemMessage=' '.join(x for x in (d.get('systemMessage'), 'a check asked to stop the turn; it goes on') if x))
    return _lines(text, change) if '"continue"' in text else text


# The number words way_out.py keeps out of an unreviewed reply; here, so that they are kept out when that file is broken.
_UNITS, _TENS = 'one two three four five six seven eight nine', 'twenty thirty forty fifty sixty seventy eighty ninety'
NUMBER_WORDS = f"(?:{_TENS.replace(' ', '|')})(?:[- ](?:{_UNITS.replace(' ', '|')}))?|" + '|'.join((
    f'{_UNITS} ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen zero nil dozen dozens hundred hundreds thousand thousands million millions billion billions trillion trillions '
    'single singles pair pairs couple half halves halve halved halving third thirds quarter quarters fourth fourths fifth fifths sixth sixths seventh sevenths eighth eighths ninth ninths tenth tenths hundredth thousandth '
    'twice thrice double doubled doubles doubling twofold triple tripled triples threefold tenfold treble quadruple quadrupled quadruples quintuple quintupled').split())


EXIT_WORDS = []


def refused_before(ev, tried):
    """Does the record hold this refusal? A record that cannot be read holds no message."""
    try:
        with open(ev.get('transcript_path') or '', encoding='utf-8') as f: return any(tried in l for l in f)
    except (OSError, ValueError): return True


def answer_gets_out(ev, path, text, code):
    """(output, exit code) of a check that refuses: nothing when way_out lets the message go, else its refusal with the way out added."""
    tail = ''
    try:   # a card, or the message it goes out with, is held only by what its thread can clear itself (card_pair.py, 2026-12-24)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):   # a broken one's words are no check's answer
            import card_pair
            goes, tail = card_pair.release(ev, os.path.basename(path), refusals(text))
        if goes: return '', 0
    except BaseException: tail = ''
    try:
        import way_out
        goes, more = way_out.judge(ev, os.path.basename(path), ' '.join(refusals(text)))
        if goes: return '', 0
    except BaseException:
        # way_out.py cannot be loaded: a reply in words goes out on its second try, which the key in the first refusal tells
        said = str((ev.get('tool_input') or {}).get('text') or '') if ev.get('tool_name') == 'mcp__hearthbot__post_message' else ''
        tried = 'Reply ' + hashlib.sha256(' '.join(said.split()).encode()).hexdigest()[:12]
        if said and not re.search(rf'\d|\b(?:{NUMBER_WORDS})\b', said, re.I) and refused_before(ev, tried): return '', 0
        more = f'\nNO CHECK KEEPS HIM WAITING (Kilian 2026-12-23): send it again word for word and it goes out, if it is in words, with no numbers. ({tried})'
    more += tail
    def change(d):
        h = d.get('hookSpecificOutput') or {}
        if _refusal(d) is None: return d
        if h.get('permissionDecision') in ('deny', 'ask'): h['permissionDecisionReason'] = _refusal(d) + more
        else: d['reason'] = _refusal(d) + more
        return d
    if code == 2 and more:   # goes to the session on this way, so the record gets it from here (way_out.given reads it there)
        sys.stderr.write(more + '\n'); EXIT_WORDS.append(more)
    return (_lines(text, change) if more else text), code


def run_file(path):
    """The check as a program of its own. Its compiled code is kept in __pycache__ (runpy compiled the whole file at every call)."""
    from importlib.machinery import SourceFileLoader
    m = types.ModuleType('__main__')
    m.__dict__.update(__file__=path, __builtins__=__builtins__)
    keep, sys.modules['__main__'] = sys.modules.get('__main__'), m
    try: exec(SourceFileLoader('__main__', path).get_code('__main__'), m.__dict__)
    finally: sys.modules['__main__'] = keep


# ONE PROCESS PER EVENT (Kilian 2026-12-24, told that tests "start Python from scratch thousands of times, once for every check on
# every step": "ok so never do that"). The app started 27 Pythons for each Bash call, 6 for each Read, 19 for each post.
SHARED = ('session_log', 'shell_writes', 'audit_gate', 'kilian_log', 'way_out')   # loaded once, before the forks; source: the modules several checks import
OUTPUT_S = 60   # source: the app's own limit for a hook that names none


def matches(matcher, tool):
    """As the app reads a matcher: a plain name or a|b list is compared whole, anything else is a regular expression."""
    if matcher in (None, '', '*'): return True
    if re.fullmatch(r'[\w|]+', matcher): return tool in matcher.split('|')
    return bool(re.search(matcher, tool))


def checks_for(ev):
    """[(file, seconds it may take)] for this event and tool, in checks.json's order, each file once."""
    with open(os.path.join(HERE, 'checks.json'), encoding='utf-8') as f: groups = json.load(f)['hooks'].get(ev.get('hook_event_name')) or []
    out = {}
    for g in groups:
        if not matches(g.get('matcher'), str(ev.get('tool_name') or '')): continue
        for h in g['hooks']:
            name = os.path.basename(h['command'].split()[-1].strip('"'))
            out[name] = max(out.get(name, 0), h.get('timeout') or OUTPUT_S)
    return list(out.items())


def _child(path, raw, out, err, bare=False, env=None):
    """In the fork: run one check as its own process would, then leave without this process's clean-up."""
    global T0
    code = 1
    try:
        if env: os.environ.update(env)
        os.dup2(out, 1); os.dup2(err, 2)
        sys.stdout, sys.stderr = open(1, 'w', encoding='utf-8', closefd=False), open(2, 'w', encoding='utf-8', closefd=False)
        T0 = time.time(); sys.stdin = io.StringIO(raw); name = os.path.basename(path)
        if bare or name == 'session_log.py':   # session_log keeps the record the others read, and never went through the steps of main()
            sys.argv = [path]; run_file(path); code = 0
        else:
            sys.argv = ['run.py', name]; code = main()
    except SystemExit as e: code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except BaseException:
        import traceback; traceback.print_exc()
    finally:
        try: sys.stdout.flush(); sys.stderr.flush()
        except Exception: pass
        os._exit(code & 255)


def side_by_side(todo, raw, bare=False, env=None, here=None):
    """[(name, exit code or None when killed, output, error output)] of the checks in todo, [(file, seconds)], run at once and all waited for. One
    past its time is killed and says nothing, as the app would have it. bare: the check alone, without the steps of main() (audit_gate.prechecks).
    A check in todo may bring its own event and settings: (file, seconds, raw, env)."""
    import signal
    if HERE not in sys.path: sys.path.insert(0, HERE)
    if len(todo) > 1:
        for m in SHARED:
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): __import__(m)   # what it prints as it loads is no check's answer
            except BaseException: sys.modules.pop(m, None)   # a broken one fails in the checks that use it, and only there
    runs = []
    for name, limit, *own in todo:
        out, err = os.memfd_create('out'), os.memfd_create('err')   # files, not pipes: a check's own background work must not hold up the answer
        pid = os.fork()
        if not pid:
            os.setpgid(0, 0); _child(os.path.join(here or HERE, name), *(own[:1] or [raw]), out, err, bare, own[1] if own else env)
        runs.append(dict(name=name, pid=pid, out=out, err=err, end=time.time() + limit, code=None))
    left = {r['pid']: r for r in runs}
    while left:
        for pid in list(left):
            done, status = os.waitpid(pid, os.WNOHANG)
            if done: left.pop(pid)['code'] = os.waitstatus_to_exitcode(status)
            elif time.time() > left[pid]['end']:
                for kill in (os.killpg, os.kill):
                    try: kill(pid, signal.SIGKILL)
                    except OSError: pass
                os.waitpid(pid, 0); left.pop(pid)
        if left: time.sleep(0.002)
    def read(fd):
        try: return os.pread(fd, os.fstat(fd).st_size, 0).decode('utf-8', 'replace')
        finally: os.close(fd)
    return [(r['name'], r['code'], read(r['out']), read(r['err'])) for r in runs]


# A REMOVED CHECK STOPS NOBODY (Kilian 2026-12-24, on a thread still refused by the check he had removed: "WHAT FUCKING OLDER CHECK WHY IS
# IT NOT GONE AFTER I EXPLICITLY SAID TO REMOVE IT"). A thread keeps the copy it had when its turn began, so before a refusal counts
# the copy is brought up to the main branch, and when that was newer its answer is the one given.
FRESH = 'THREAD_GUARD_FRESH'
SETTLED = 'settled_check.py'


def asked_newest(raw):
    """The answer of the newest merged checks, as every() gives it, when this copy was older; else None."""
    import subprocess
    try:
        import session_log
        if not session_log.update_from_main(HERE): return None
        r = subprocess.run([sys.executable, os.path.join(HERE, 'run.py'), 'every'], input=raw, capture_output=True, text=True, env=dict(os.environ, **{FRESH: '1'}))
        return (r.stdout.rstrip('\n'), r.stderr.rstrip('\n')) if r.returncode == 0 else None
    except Exception as e:
        sys.stderr.write(f'thread-guard newest checks: {e}\n'); return None


def settled(ev):
    """Does this call ask Kilian what he has settled, as settled_check.py itself reads it? False when that file is broken: then every way out stays open."""
    if ev.get('hook_event_name') != 'PreToolUse' or ev.get('agent_id'): return False
    try:
        if HERE not in sys.path: sys.path.insert(0, HERE)
        with contextlib.redirect_stdout(io.StringIO()): import session_log, settled_check   # what a broken one prints as it loads is no answer
        e = session_log.same_tool(ev)
        return bool(settled_check.refusal(str(e.get('tool_name') or ''), e.get('tool_input')))
    except BaseException as x: sys.stderr.write(f'thread-guard settled_check: {x!r}\n'); return False


def unsettled(ev, todo):
    """The checks to run: only settled_check.py (and the record) for a card that asks what he has settled, so that nothing about it is reviewed and no
    other check hands over the words that a choice is coming (Kilian 2026-12-29: "why the fuck are you asking me")."""
    return [t for t in todo if t[0] in ('session_log.py', SETTLED)] if SETTLED in [n for n, _ in todo] and settled(ev) else todo


def every(raw):
    ev = json.loads(raw)
    kind = str(ev.get('hook_event_name') or '')
    said, wrong = merge(kind, side_by_side(unsettled(ev, checks_for(ev)), raw))
    if kind == 'PreToolUse' and refuses(said) and not os.environ.get(FRESH):
        newest = asked_newest(raw)
        if newest: return newest
    if kind == 'PreToolUse' and refuses(said): said = kept(ev, said)
    return said, wrong


def kept(ev, said):
    """The refusal, with where the file text of the refused call now lies (kept_call.py)."""
    try:
        import kept_call
        more, d = kept_call.keep(ev), json.loads(said)
        h = d['hookSpecificOutput']
        if more and h.get('permissionDecision') == 'deny':
            h['permissionDecisionReason'] += more
            return json.dumps(d)
    except Exception as e: sys.stderr.write(f'thread-guard kept_call: {e}\n')
    return said


def merge(kind, results):
    """(output, error output) of all checks as one answer: a refusal by one is a refusal, with every refusing check's reason; notes are
    all kept. results: [(name, exit code or None when killed, output, error output)]."""
    whys, block, notes, says, stop, plain, errors, changed = dict(deny=[], ask=[], allow=[]), [], [], [], None, [], [], None
    for name, code, out, err in results:
        if code is None: errors.append(f'{name}: ran out of its time, no answer from it'); continue
        if code == 2: (whys['deny'] if kind == 'PreToolUse' else block).append(err.strip() or no_words(name)); continue   # as the app reads exit code 2: the error output is the reason
        if err.strip(): errors.append(err.strip())
        try: ds = [json.loads(out)]   # one answer, on any number of lines
        except ValueError:
            ds = []
            for l in out.splitlines():
                try: ds.append(json.loads(l))
                except ValueError: plain.append(l)
        for d in ds:
            if not isinstance(d, dict): plain.append(json.dumps(d)); continue
            h = d.get('hookSpecificOutput') or {}
            if h.get('permissionDecision') in whys: whys[h['permissionDecision']].append(str(h.get('permissionDecisionReason') or '').strip() or (no_words(name) if h['permissionDecision'] != 'allow' else ''))
            if d.get('decision') == 'block': (whys['deny'] if kind == 'PreToolUse' else block).append(str(d.get('reason') or '').strip() or no_words(name))
            if h.get('additionalContext'): notes.append(str(h['additionalContext']))
            if h.get('updatedInput') is not None: changed = h['updatedInput']
            if d.get('systemMessage'): says.append(str(d['systemMessage']))
            if d.get('continue') is False: stop = str(d.get('stopReason') or '')
    one = lambda xs, by='\n\n': by.join(dict.fromkeys(x for x in xs if x))
    a, h = {}, {}
    p = next((p for p in whys if whys[p]), None)
    if p: h.update(permissionDecision=p, permissionDecisionReason=one(whys[p]))
    if notes: h['additionalContext'] = one(notes, '\n')
    if changed is not None and p != 'deny': h['updatedInput'] = changed
    if block: a.update(decision='block', reason=one(block))
    if says: a['systemMessage'] = one(says, '\n')
    if stop is not None: a.update({'continue': False, 'stopReason': stop})
    if h: a['hookSpecificOutput'] = {'hookEventName': kind, **h}
    return (json.dumps(a) if a else '\n'.join(plain)), '\n'.join(errors)


def main():
    script = sys.argv[1] if len(sys.argv) > 1 else ''
    path = os.path.join(HERE, os.path.basename(script))
    raw = sys.stdin.read()
    ev, sl, began, dry = None, None, None, bool(os.environ.get('THREAD_GUARD_DRY'))   # dry: card_pair.py asks what a check would say; nothing is recorded
    try:
        ev = json.loads(raw)
        sys.path.insert(0, HERE)
        import session_log as sl
        if sl.same_tool(ev) is not ev:   # the project chat's card tool: every check reads it as the thread's
            ev = sl.same_tool(ev)
            raw = json.dumps(ev)
        if not sl.has_transcript(ev):
            ev['transcript_path'] = sl.transcript(ev)
            raw = json.dumps(ev)
        began = None if dry else sl.clock(ev, os.path.basename(path), t=T0)
    except Exception as e:
        sys.stderr.write(f'thread-guard run.py: {e}\n')
    out, code = io.StringIO(), 0
    sys.argv = [path]
    sys.stdin = io.StringIO(raw)
    try:
        with contextlib.redirect_stdout(out):
            run_file(path)
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        if not isinstance(e.code, (int, type(None))): sys.stderr.write(str(e.code) + '\n')
    except BaseException:
        if began: sl.clock(ev, os.path.basename(path), began)  # it failed, it wasn't killed
        raise
    text = out.getvalue()
    if '"deny"' in text or '"block"' in text or '"ask"' in text: text = with_words(path, text)
    try:
        soft = soften(path, text, (ev or {}).get('hook_event_name') or 'PreToolUse', ev)
        if code == 2 and his_step(os.path.basename(path), ev or {}): code = 0
        kind = (ev or {}).get('hook_event_name')
        soft = keep_going(soft)
        if kind == 'UserPromptSubmit' and (refuses(soft) or code == 2): soft, code = '', 0   # his own message always comes in
        if (refuses(soft) or code == 2) and not dry and not (os.path.basename(path) == SETTLED and settled(ev or {})): soft, code = answer_gets_out(ev or {}, path, soft, code)
        if soft != text and code == 2: code = 0
        text = soft
    except Exception as e:
        sys.stderr.write(f'thread-guard run.py soften: {e}\n')
    sys.stdout.write(text)
    sys.stdout.flush()
    try:
        if ev is not None and sl is not None and not dry and ev.get('hook_event_name') == 'PreToolUse' and (refuses(text) or code == 2):
            for why in refusals(text) or ['refused with exit code 2' + ''.join(EXIT_WORDS)]:
                if str(ev.get('transcript_path', '')).startswith(sl.LOG_DIR): sl.record_refusal(ev, os.path.basename(path), why)
    except Exception as e:
        sys.stderr.write(f'thread-guard run.py log: {e}\n')
    if began: sl.clock(ev, os.path.basename(path), began)
    return code


if __name__ == '__main__':
    if sys.argv[1:2] == ['every']:
        said, wrong = every(sys.stdin.read())
        if wrong: sys.stderr.write(wrong + '\n')
        if said: print(said)
        sys.exit(0)
    sys.exit(main())
