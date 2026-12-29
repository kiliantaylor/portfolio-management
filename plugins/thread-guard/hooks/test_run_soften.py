#!/usr/bin/env python3
"""Check rebuild (Kilian card 2026-12-20): wording and process checks note, data checks still refuse.

Run: python3 plugins/thread-guard/hooks/test_run_soften.py
"""
import testenv  # first: a test never touches the live thread-guard record
import os; os.environ.pop('THREAD_GUARD_NO_ORDER', None)  # his orders are what this one tests
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run

DENY = lambda r: json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                    'permissionDecisionReason': r}})

BASH = {'hook_event_name': 'PreToolUse', 'tool_name': 'Bash', 'session_id': 'test-unread'}


def decision(text):
    for line in text.splitlines():
        try: d = json.loads(line)
        except ValueError: continue
        h = d.get('hookSpecificOutput') or {}
        if h.get('permissionDecision') == 'deny' or d.get('decision') == 'block': return 'deny', h, d
        if h.get('additionalContext'): return 'note', h, d
    return 'none', {}, {}


def test_wording_refusal_becomes_note():
    # The 12-20 plan message: fix-known-false-blocks refused it for naming the checks it would change.
    k, h, _ = decision(run.soften('wording_check.py', DENY('fix-known-false-blocks: found "- Everything else becomes a note"')))
    assert k == 'note' and 'not a refusal' in h['additionalContext'] and 'fix-known-false-blocks' in h['additionalContext']


def test_card_valuation_classing_becomes_note():
    k, _, _ = decision(run.soften('card_check.py', DENY('option 1: valuation card but no sized number')))
    assert k == 'note'


def test_missing_target_and_missing_case_stop_the_card():
    # Kilian 2026-12-21: "for each option always"; notes are ignored, so these two are refusals; the rest of both files stay notes
    for n, r in (('card_check.py', 'CARD REFUSED (RULES 65, x)'), ('card_check.py', 'CARD REFUSED (OPTION CHECK, RULES 51, x)'), ('rec_guard.py', 'FULL CASE (RULES 53, x)')):
        assert decision(run.soften(n, DENY(r)))[0] == 'deny', r
    for n, r in (('card_check.py', 'CARD REFUSED (RULES 51, x)'), ('rec_guard.py', 'REFUSED (RULES 53, x)')):
        assert decision(run.soften(n, DENY(r)))[0] == 'note', r


def test_every_listed_false_block_check_is_advisory():
    # memory CHECK FREEZE cases: format, no-defer/no-park and absence (wording), card valuation classing, live-impact
    for name in ('format_guard.py', 'wording_check.py', 'card_check.py', 'found_work_check.py'):
        assert name in run.ADVISORY, name


def test_book_stale_is_note_but_other_book_refusals_stay():
    assert decision(run.soften('book_check.py', DENY('BOOK-STALE: book_sync.py failed')))[0] == 'note'
    assert decision(run.soften('book_check.py', DENY('LIVE BOOK: 120 shares of DY is not what the book holds')))[0] == 'deny'


def test_data_checks_keep_refusing():
    for name in ('data_delete_check.py', 'stop_check.py', 'figure_check.py', 'forecaster_check.py', 'live_publish_gate.py',
                 'trace_check_guard.py', 'pick_check_guard.py', 'git_commit_check.py', 'model_work_check.py'):
        assert name not in run.ADVISORY, name
        r = 'SHARED GIT INDEX: x' if name == 'git_commit_check.py' else 'x'
        assert decision(run.soften(name, DENY(r)))[0] == 'deny' and (name == 'figure_check.py' or decision(run.soften(name, DENY(r), 'PreToolUse', BASH))[0] == 'deny'), name


def test_no_check_refuses_a_step_he_ordered():
    # Kilian 2026-12-25 "MAKE MY SHIT AUTOMATIC": every other check, one written later included, only notes; what is sent to him keeps its checks
    for name in ('approach_gate.py', 'once_check.py', 'merge_check.py', 'code_copy.py', 'his_words_check.py', 'answer_first.py', 'a_check_written_later.py'):
        assert decision(run.soften(name, DENY('POST A STATUS'), 'PreToolUse', BASH))[0] == 'note', name
    assert decision(run.soften('git_commit_check.py', DENY('SLOW GIT STATUS: x'), 'PreToolUse', BASH))[0] == 'note'
    assert decision(run.soften('figure_check.py', DENY('UNSOURCED FIGURE'), 'PreToolUse', dict(BASH, tool_name='mcp__hearthbot__post_message')))[0] == 'deny'


def msg(i, at, author, body='x', start=False): return dict(id='cmsg_' + i, created_at=at, author=author, body=body, **({'thread_id': 'cmsg_' + i} if start else {}))


def both_runs(show=False):
    """2026-12-25 1:06 AM ET: one command that writes a script and runs it. Through every check, then, when none refuses, run."""
    chat = [msg('a', '2026-12-25T01:00', 'user', 'fix it'), msg('b', '2026-12-25T01:01', 'agent', 'Done, it is live.'), msg('own', '2026-12-25T02:00', 'agent', 'Nightly follow-up', True)]
    after = [msg('a', '2026-12-25T01:00', 'user', 'fix it'), msg('own', '2026-12-25T01:01', 'agent', 'Starting on it', True)]
    started = lambda who: {'thread_id': 'cmsg_own', 'messages': [msg('own', '2026-12-25T02:00' if who == 'agent' else '2026-12-25T01:01', 'user' if who == 'user' else 'agent')]}
    out = {}
    for case, thread, c in (('started on his message', started('user'), None), ('started by Claude right after his message', started('after'), after), ('no message of his', started('agent'), chat), ('messages not read', None, None)):
        d = tempfile.mkdtemp(prefix='step_', dir='/tmp'); log = os.path.join(d, 'log'); env = dict(os.environ, HOME=d, THREAD_GUARD_LOG_DIR=log)
        hook = lambda ev: subprocess.run(['bash', '-c', f'python3 {HERE}/run.py every'], input=json.dumps(dict(ev, session_id='s1', cwd='/tmp')), capture_output=True, text=True, env=env).stdout   # through bash: started afresh, as the app does
        for tool, a in (('read_thread', thread), ('read_project_chat', c)):
            if a: hook({'hook_event_name': 'PostToolUse', 'tool_name': 'mcp__hearthbot__' + tool, 'tool_input': {}, 'tool_response': json.dumps(a if tool == 'read_thread' else {'messages': a})})
        cmd = f"cat > {d}/uc.py <<'E'\nimport os, sys\nprint('ran', sys.argv[1:], 'through once.py:', 'ONCE_TRACE' in os.environ)\nE\ncd {d} && python3 uc.py 5"
        said = hook({'hook_event_name': 'PreToolUse', 'tool_name': 'Bash', 'tool_input': {'command': cmd}})
        ran = '' if decision(said)[0] == 'deny' else subprocess.run(['bash', '-c', cmd + '; true'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env).stdout
        out[case] = (decision(said)[0], ran)
        if show: print(f'=== {case}\n--- the checks answered:\n{said.strip() or "(nothing)"}\n--- the command printed:\n{ran.strip() or "(not run)"}\n')
    return out


def test_tonights_case():
    if not os.path.exists('/mnt/project-files/valuation/once.py'): return
    out = both_runs()
    for case in ('started on his message', 'started by Claude right after his message', 'messages not read'): assert out[case][0] != 'deny' and out[case][1] == "ran ['5'] through once.py: True\n", (case, out)
    assert out['no message of his'] == ('deny', ''), out


def test_post_tool_block_becomes_post_note():
    k, h, _ = decision(run.soften('format_guard.py', json.dumps({'decision': 'block', 'reason': 'r'}), 'PostToolUse'))
    assert k == 'note' and h['hookEventName'] == 'PostToolUse'


def test_non_json_and_allow_pass_through():
    assert run.soften('wording_check.py', 'plain text\n') == 'plain text\n'
    ok = json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': 'hint'}})
    assert run.soften('wording_check.py', ok) == ok


def test_end_to_end_delete_still_refused():
    ev = {'hook_event_name': 'PreToolUse', 'tool_name': 'Bash', 'session_id': 'test-soften',
          'tool_input': {'command': 'rm -rf /mnt/project-files/valuation/runs/2026-12-01'}}
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ, HOME=d)
        r = subprocess.run([sys.executable, os.path.join(HERE, 'run.py'), 'data_delete_check.py'], input=json.dumps(ev),
                           capture_output=True, text=True, env=env, timeout=30)
    assert decision(r.stdout)[0] == 'deny', (r.stdout, r.stderr)


def test_judged_wrongful_refusals_no_longer_refuse():
    """Every refusal a reviewer judged wrongful (thread-guard/replay_verdicts.jsonl) came from a check that now only notes,
    or from a kept check whose case is a test of its own (figure_check: relayed figures, test_figure_check.py 12-17 replay;
    book_check: BOOK-STALE, a note now)."""
    import glob
    root = os.environ.get('THREAD_GUARD_SHARED', '/mnt/project-files/thread-guard')
    vf = os.path.join(root, 'replay_verdicts.jsonl')
    if not os.path.exists(vf): return
    wrong = set()
    for l in open(vf):
        try: r = json.loads(l)
        except ValueError: continue
        if r.get('verdict') == 'wrongful': wrong.add(r.get('key'))
    names = {'wording': 'wording_check.py', 'weak-spot': 'weak_spot_check.py', 'found-work': 'found_work_check.py',
             'kilian-log': 'kilian_log.py', 'figure': 'figure_check.py'}
    found, bad = 0, []
    for f in glob.glob(os.path.join(root, 'refusal_review', '*.json')) + glob.glob(os.path.join(root, 'replay_review', '*.json')):
        try: d = json.load(open(f))
        except ValueError: continue
        stack = [d]
        while stack:
            o = stack.pop()
            if isinstance(o, dict):
                if o.get('key') in wrong and 'check' in o:
                    found += 1
                    c = o['check']; n = names.get(c, c if c.endswith('.py') else c + '.py')
                    reason = str(o.get('refusal') or '')
                    if n in ('session_log.py', 'figure_check.py', 'check-change.py'): pass  # merge gate deleted (Kilian 2026-12-20)
                    elif decision(run.soften(n, DENY(reason)))[0] != 'note': bad.append((o['key'], c))
                stack += list(o.values())
            elif isinstance(o, list): stack += o
    assert found and not bad, (found, bad[:5])


def test_what_refuses_for_a_missing_word_to_him():
    # 2026-12-23 "you shouldn't be able to not update me": 5 minutes without an update does, until one checklist line changes
    for r in ('KILIAN IS WAITING (x)', 'LOOK FOR KILIAN (x)', 'UPDATE KILIAN (x)', 'LONG COMMAND (x)'):
        assert decision(run.soften('thread_guard.py', DENY(r)))[0] == 'deny', r
    assert decision(run.soften('answer_first.py', DENY('POST A STATUS (x)')))[0] == 'deny'
    assert decision(run.soften('answer_first.py', DENY('STATUS REMINDER (x)')))[0] == 'note'
    assert decision(run.soften('thread_guard.py', DENY('something else')))[0] == 'note'
    for other in sorted(run.ADVISORY - {'thread_guard.py'}):   # the marks count for this check only
        assert decision(run.soften(other, DENY('KILIAN IS WAITING (x)')))[0] == 'note', other


def test_times_are_written():
    """Each check run leaves a start and an end line, refusals and failures too, and answers the same when they can't be written."""
    import json, os, subprocess, sys, tempfile
    here = os.path.dirname(os.path.abspath(__file__)); d = tempfile.mkdtemp(); f = os.path.join(d, 'file'); open(f, 'w').close()
    ev = {'session_id': 's1', 'prompt_id': 'p1', 'hook_event_name': 'PreToolUse', 'tool_use_id': 'u1', 'tool_name': 'Bash', 'tool_input': {'command': 'rm -rf /mnt/project-files/valuation/runs/2026-12-11'}}
    go = lambda check, log: subprocess.run([sys.executable, os.path.join(here, 'run.py'), check], input=json.dumps(ev), capture_output=True, text=True, env=dict(os.environ, THREAD_GUARD_LOG_DIR=log))
    a, b = go('data_delete_check.py', os.path.join(d, 'log')), go('data_delete_check.py', os.path.join(f, 'log'))  # a file is no folder
    assert 'deny' in a.stdout and a.stdout == b.stdout and a.returncode == b.returncode, (a, b)
    L = [json.loads(l) for l in open(os.path.join(d, 'log', 's1.times'))]
    assert [(l[1], *l[3:]) for l in L] == [(w, 'data_delete_check.py', 'PreToolUse', 'p1', False, 'u1') for w in ('start', 'end')], L
    assert L[0][2] == L[1][2] and L[0][0] <= L[1][0], L
    go('no_such_check.py', os.path.join(d, 'log'))  # it fails: over, not killed
    assert [json.loads(l)[1] for l in open(os.path.join(d, 'log', 's1.times'))] == ['start', 'end'] * 2


if __name__ == '__main__':
    fails = 0
    for n, f in list(globals().items()):
        if n.startswith('test_') and callable(f):
            try: f(); print('ok  ', n)
            except Exception as e: fails += 1; print('FAIL', n, repr(e)[:300])
    sys.exit(1 if fails else 0)
