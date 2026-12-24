#!/usr/bin/env python3
"""Runs one thread-guard check: `python3 run.py CHECK.py` (every hooks.json entry but session_log.py goes through this).

Cloud threads have no transcript on disk (2026-12-08, see session_log.py). For each hook call this wrapper:
  1. lets the wake-log command (`session_log.py wake <<'WAKE_END' ...`, nothing else in the command) through without
     running the check, so pasted wake text can never trip a content check;
  2. when transcript_path is missing or empty, points it at session_log's stand-in transcript for this session (or the
     subagent's own log), so the check reads the same line format it always did;
  3. runs the check in this process (same stdin, argv, exit code) and copies its output;
  4. logs a PreToolUse deny into the session log as an is_error result, as the transcript would hold it, so checks that
     count refusals (open_cards_stop, wording allowances) and the token log (usage_log) still see them.
  5. writes when the check started and ended (session_log.clock), so a slow check shows in the nightly list of slow steps.
A failure in steps 1, 2, 4 or 5 never changes what the check decides.
Tests: python3 plugins/thread-guard/hooks/test_session_log.py
"""
import contextlib, hashlib, io, json, os, re, runpy, sys, time

T0 = time.time()

HERE = os.path.dirname(os.path.abspath(__file__))

# CHECK REBUILD (Kilian card 2026-12-20, scope he set 12-18: "forecasts, book, live numbers only"). A check may refuse only
# when it compares a figure or a file with the data. These checks judge wording or process, so their refusals reach the
# session as a note and the call goes through. The rules themselves stay in RULES.md.
ADVISORY = {
    'answer_first.py', 'artifact_watch.py', 'backtest_cost_check.py', 'card_check.py', 'card_number_check.py', 'class_check.py',
    'comment_resolve_check.py', 'comment_wake_check.py', 'fetch_fail_nudge.py',
    'filing_route_check.py', 'format_guard.py', 'found_work_check.py', 'kilian_log.py', 'memory_size_check.py',
    'open_cards_stop.py', 'own_choices_check.py', 'plugin_desc_check.py', 'rec_guard.py', 'relay_choices_check.py',
    'rule_check.py', 'sizing_copy_check.py', 'study_design_check.py', 'thread_guard.py', 'token_check.py',
    'update_speed_check.py', 'weak_spot_check.py', 'wording_check.py',
}
# Parts of a kept check that judged a post by what it names rather than by its figures.
ADVISORY_REASONS = {'book_check.py': ('BOOK-STALE',), 'model_work_check.py': ('SAY IT FIRST',)}
NOTE = 'thread-guard note (not a refusal; Kilian card 2026-12-20 check rebuild): '
# Refusals an advisory check still makes: exact-word wording rules (Kilian 2026-12-21 "why are you allowed to ignore the
# notes, that defeats the exercise!!!"). A deny whose reason carries the mark stays a deny.
BINDING_MARKS = {
    # An unanswered message of Kilian's refuses, and so do 5 minutes without an update (2026-12-23: "you shouldn't be able to not
    # update me, what happened to the enforcement of that rule?"): one changed checklist line, sent beside the next call, clears it.
    # KEEP TALKING and LONG SILENT CALL stay reminders (2026-12-22: "lmfao your solution to slow work is to stop work").
    # Kilian 2026-12-21 "i need the blended research target impact quoted for each option always"; "if you do not have one ready
    # this is a process failure": an option without its research target, and a recommendation without its full case, stop the card.
    # An option the project refuses once he picks it (Broadcom optics card 2026-12-22) stops the card too.
    'card_check.py': ('CARD REFUSED (RULES 65', 'CARD REFUSED (OPTION CHECK'), 'rec_guard.py': 'FULL CASE',
    'thread_guard.py': ('REPLY FIRST', 'KILIAN IS WAITING', 'LOOK FOR KILIAN', 'UPDATE KILIAN', 'LONG COMMAND', 'KILIAN IS OWED', 'ANSWERER'), 'answer_first.py': 'POST A STATUS',
    'wording_check.py': 'EXACT-WORD RULE'}


def _marks(name):
    m = BINDING_MARKS.get(name) or ()
    return (m,) if isinstance(m, str) else tuple(m)


def soften(script, text, event='PreToolUse'):
    """The check's output with any refusal turned into a note, when the check (or that reason) is advisory."""
    name = os.path.basename(script)
    keys = ADVISORY_REASONS.get(name)
    if name not in ADVISORY and not keys: return text
    out = []
    for line in text.splitlines():
        try: d = json.loads(line)
        except ValueError:
            out.append(line); continue
        if not isinstance(d, dict):
            out.append(line); continue
        h = d.get('hookSpecificOutput') or {}
        reason = None
        if h.get('permissionDecision') == 'deny':
            reason = str(h.get('permissionDecisionReason') or '')
        elif d.get('decision') == 'block':
            reason = str(d.get('reason') or '')
        if reason is not None and BINDING_MARKS.get(name) and reason.startswith(_marks(name)):
            out.append(line); continue
        if reason is None or (keys and name not in ADVISORY and not any(k in reason for k in keys)):
            out.append(line); continue
        ev = h.get('hookEventName') or event
        prior = h.get('additionalContext')
        note = NOTE + reason + (('\n' + prior) if prior else '')
        out.append(json.dumps({'hookSpecificOutput': {'hookEventName': ev, 'additionalContext': note}}))
    return '\n'.join(out) + ('\n' if text.endswith('\n') else '')


# NO CHECK KEEPS KILIAN WAITING (12-23, see way_out.py): decided here because every check runs through here, a later one too.
def _lines(text, change):
    out = []
    for line in text.splitlines():
        try: d = json.loads(line)
        except ValueError: d = None
        out.append(json.dumps(change(d)) if isinstance(d, dict) else line)
    return '\n'.join(out) + ('\n' if text.endswith('\n') else '')


def _refusal(d):
    h = d.get('hookSpecificOutput') or {}
    if h.get('permissionDecision') in ('deny', 'ask'): return str(h.get('permissionDecisionReason') or '') or 'refused'
    return (str(d.get('reason') or '') or 'refused') if d.get('decision') == 'block' else None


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


def main():
    script = sys.argv[1] if len(sys.argv) > 1 else ''
    path = os.path.join(HERE, os.path.basename(script))
    raw = sys.stdin.read()
    ev, sl, began, dry = None, None, None, bool(os.environ.get('THREAD_GUARD_DRY'))   # dry: card_pair.py asks what a check would say; nothing is recorded
    try:
        ev = json.loads(raw)
        sys.path.insert(0, HERE)
        import session_log as sl
        if sl.wake_body(str(ev.get('tool_name') or ''), ev.get('tool_input') or {}) is not None:
            return 0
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
            runpy.run_path(path, run_name='__main__')
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        if not isinstance(e.code, (int, type(None))): sys.stderr.write(str(e.code) + '\n')
    except BaseException:
        if began: sl.clock(ev, os.path.basename(path), began)  # it failed, it wasn't killed
        raise
    text = out.getvalue()
    try:
        soft = soften(path, text, (ev or {}).get('hook_event_name') or 'PreToolUse')
        kind = (ev or {}).get('hook_event_name')
        soft = keep_going(soft)
        if kind == 'UserPromptSubmit' and (refuses(soft) or code == 2): soft, code = '', 0   # his own message always comes in
        if (refuses(soft) or code == 2) and not dry: soft, code = answer_gets_out(ev or {}, path, soft, code)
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
    sys.exit(main())
