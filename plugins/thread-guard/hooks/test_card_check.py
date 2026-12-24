#!/usr/bin/env python3
"""Tests for card_check.py (run: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_card_check.py). Builds fake transcripts and runs the hook."""
import testenv  # first: a test never touches the live thread-guard record
import json, os, re, shutil, subprocess, sys, tempfile, time

# The live research target (12m) the card lines tie to (target_label_check.live): AMAT only, so a fixture about another name needs none.
PATH0 = list(sys.path)  # as Python started this test: what a new program in this folder would have
LIVE = tempfile.mkdtemp(prefix='cardcheck_live_'); os.environ['TARGET_CHECK_VAL'] = LIVE
os.environ['TARGET_CHECK_PATCH'] = os.path.join(LIVE, 'patch.json')


def live(**rt):
    """Write the published run the target checks read: live(AMAT=426.37)."""
    shutil.rmtree(LIVE, ignore_errors=True); os.makedirs(os.path.join(LIVE, 'data'))
    json.dump({'run_date': '2026-12-18'}, open(os.path.join(LIVE, 'data', 'hourly_publish_state.json'), 'w'))
    json.dump({}, open(os.environ['TARGET_CHECK_PATCH'], 'w'))  # no live re-mark: the test reads no network
    for s, v in rt.items():
        d = os.path.join(LIVE, 'runs', '2026-12-18', s); os.makedirs(d)
        json.dump({'symbol': s, 'target': round(v * 0.8, 2), 'fair_value_median': v, 'spot': round(v * 0.7, 2),
                   'research_leg': {'model_target': v}}, open(os.path.join(d, 'result.json'), 'w'))


live(AMAT=426.37)
HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'card_check.py')

GOOD = """AMAT 2027 WFE growth is the main driver of semis-systems revenue: the set books +12% from the customer capex build \
(TSMC, Samsung, Micron capex guides), which is why it is a judgment call and why it moves the research target (12m) the most.

**Keep +12%**: built company by company from the three largest customers' stated 2027 capex plans; downside is that Samsung \
has not guided 2027 yet. Pick if: Samsung's 2027 plan lands near its 2026 level. Research target 426.37 (0.0%). Source: https://investor.tsmc.com/english/quarterly-results
**WFE >30%**: follows SEMI's Dec outlook and Lam's call comments on a 2027 step-up; it leans on one industry forecast that \
has overshot before. Pick if: you trust SEMI's step-up over the customer plans. Research target 457.26 (+7.2%). Sources: https://www.semi.org/en/news and https://investor.lamresearch.com
"""
LABELS = ['Keep +12%', 'WFE >30%']
NOLINKS = GOOD.replace('Source: https://investor.tsmc.com/english/quarterly-results', '').replace(
    'Sources: https://www.semi.org/en/news and https://investor.lamresearch.com', '')
# Kilian 2026-12-09 (INTC cards): brief context on what the item is, one line per option on its logic
SHORT = """AMAT 2027 WFE growth drives semis-systems revenue; booked +12% from the top customers' capex plans.

**Keep +12%**: built from TSMC, Samsung and Micron capex plans. Pick if: customer plans hold. 426.37 (0.0%). https://investor.tsmc.com
**WFE >30%**: SEMI's Dec outlook sees a step-up; one forecast that has overshot before. Pick if: SEMI is right this time. 457.26 (+7.2%)
"""
SHORT2 = SHORT + """
**Keep 18x**: the five-year median multiple. Pick if: the cycle is mid-way. 426.37 (0.0%)
**Peer 15x**: the median of the closest peers. Pick if: AMAT trades like peers. 380.10 (-10.9%)
"""


# each option's own card line, measured from the live 426.37
LINES = ['Research target (12m) stays $426.37, 0.00%.', 'Research target (12m) would be $457.26 (+7.2%).', 'Research target (12m) would be $380.10 (-10.9%).']
WF = ['x', 'x', 'x']  # a workflow card's lines carry no target


def card(labels=LABELS, q='Pick the 2027 WFE growth for AMAT', uid='c1', lines=None):
    return {'type': 'tool_use', 'id': uid, 'name': 'mcp__hearthbot__request_decision',
            'input': {'question': q, 'options': [{'label': l, 'consequence': c} for l, c in
                                                  zip(labels, lines or LINES)], 'recommended': 0}}


def msg(text, uid='m1'):
    return {'type': 'tool_use', 'id': uid, 'name': 'mcp__hearthbot__post_message', 'input': {'text': text}}


def res(uid, err=False):
    return {'type': 'tool_result', 'tool_use_id': uid, 'content': 'ok', 'is_error': err}


VAL = tempfile.mkdtemp(prefix='cardcheck_val_')  # fake valuation folder: the hook never reads the real one in tests


def live_code():
    """The project's own checks, as the hook loads them, on local disk: loading them and listing the run folders over the shared folder for each of 118 cases took
    most of this file's time. The run folders hold only what the calendar check reads."""
    src, d = '/mnt/project-files/valuation', tempfile.mkdtemp(prefix='cardcheck_live_')
    if not os.path.isdir(src): return src
    for f in os.listdir(src):
        if f in ('estimate_check.py', 'share_check.py', 'zero_move.py', 'relative_dates.py'): shutil.copy(os.path.join(src, f), d)
        elif f not in ('runs', '__pycache__'): os.symlink(os.path.join(src, f), os.path.join(d, f))
    from concurrent.futures import ThreadPoolExecutor
    with open(__file__, encoding='utf-8') as h: names = set(re.findall(r'\b[A-Z]{1,5}\b', h.read()))   # the companies whose reporting calendar a case can need
    def one(r):
        for n in [n for n in os.listdir(f'{src}/runs/{r}') if '.' not in n]:
            os.makedirs(f'{d}/runs/{r}/{n}')
            if n in names and os.path.exists(f'{src}/runs/{r}/{n}/supervisor.json'): shutil.copy(f'{src}/runs/{r}/{n}/supervisor.json', f'{d}/runs/{r}/{n}')
    with ThreadPoolExecutor(8) as ex: list(ex.map(one, [r for r in sorted(os.listdir(src + '/runs'))[-20:] if r[:2] == '20' and '.' not in r]))
    return d


os.environ.setdefault('ESTIMATE_CHECK_DIR', live_code())


def bash(cmd, uid):
    return {'type': 'tool_use', 'id': uid, 'name': 'Bash', 'input': {'command': cmd}}


def put(rel, obj, age=0):
    p = os.path.join(VAL, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(obj, open(p, 'w'))
    t = time.time() - age; os.utime(p, (t, t))


def fresh(ev, env, warm=[]):
    """The hook's output for one event, run as its own process: a fork of this one, which holds no project module but has the patterns
    compiled. Compiling them again was most of each run's time (2026-12-22: 118 runs one after another took 42 s)."""
    import io, runpy
    def go():
        sys.argv, sys.stdin = [HOOK], io.StringIO(json.dumps(ev))
        sys.path[:] = PATH0  # a folder this test added would hide a missing one in the check
        try: runpy.run_path(HOOK, run_name='__main__')
        except SystemExit: pass
        sys.stdout.flush()
    if not warm:
        warm.append(1); keep = (sys.argv, sys.stdin, sys.stdout, list(sys.path), dict(os.environ), set(sys.modules))
        os.environ.clear(); os.environ.update(env); sys.stdout = io.StringIO()
        try: go()  # once here, for the patterns alone
        finally:
            sys.argv, sys.stdin, sys.stdout, sys.path[:] = keep[:4]
            os.environ.clear(); os.environ.update(keep[4])
            for m in set(sys.modules) - keep[5]:
                if not (getattr(sys.modules[m], '__file__', None) or sys.prefix).startswith(sys.base_prefix): del sys.modules[m]
    r, w = os.pipe(); sys.stdout.flush(); pid = os.fork()
    if not pid:
        try:
            os.close(r); os.dup2(w, 1); os.environ.clear(); os.environ.update(env)
            for m in list(sys.modules):  # a project module this test imported itself is read afresh, as a new process would
                if m not in ('__main__', 'testenv') and not (getattr(sys.modules[m], '__file__', None) or sys.base_prefix).startswith(sys.base_prefix): del sys.modules[m]
            sys.stdout = open(1, 'w', closefd=False); go()
        finally: os._exit(0)
    os.close(w)
    with open(r) as fh: out = fh.read()
    os.waitpid(pid, 0)
    return out


def run(blocks, pending):
    with tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False) as f:
        for b in blocks + [pending]:
            role = 'user' if b['type'] == 'tool_result' else 'assistant'
            f.write(json.dumps({'type': role, 'message': {'role': role, 'content': [b]}}) + '\n')
    ev = {'tool_name': pending['name'], 'tool_input': pending['input'], 'transcript_path': f.name}
    env = dict(os.environ, CARD_CHECK_VAL_DIR=VAL, CARD_CHECK_LOG=os.path.join(VAL, 'overrides.jsonl'))
    out = fresh(ev, env)
    os.unlink(f.name)
    return refusal_or_note(out)


def check(name, got_deny, want_deny, needle=None, reason=''):
    ok = (got_deny is not None) == want_deny and (needle is None or (reason and needle in reason))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'\n    {reason}'))
    return ok


def main():
    R = []
    # 12-17: "the Reg T check" in a workflow card's message made it a valuation card (T is a covered ticker)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import card_check as C
    old, C.tickers = C.tickers, (lambda: {'T', 'INTC'})
    try:
        R.append(check('Reg T is not the ticker T', True if C.is_valuation('the momentum tilt input, the Reg T check, an unused exit-growth helper; card below') else None, False))
        R.append(check('the ticker T still makes a valuation card', True if C.is_valuation('T exit multiple for the card below') else None, True))
    finally:
        C.tickers = old
    r = run([msg(GOOD), res('m1')], card()); R.append(check('good message passes', r, False, reason=r))
    r = run([], card()); R.append(check('no message refused', r, True, 'No context message', r))
    r = run([msg(GOOD), res('m1'), card(uid='c0'), res('c0')], card())
    R.append(check('message used by an earlier card does not count', r, True, 'No context message', r))
    r = run([msg(GOOD), res('m1'), card(uid='c0'), res('c0', err=True)], card())
    R.append(check('a refused earlier card does not use up the message', r, False, reason=r))
    r = run([msg(GOOD.replace('https://investor.tsmc.com/english/quarterly-results', 'the TSMC deck')), res('m1')], card())
    R.append(check('short form: an option without its own link passes (Kilian 12-09)', r, False, reason=r))
    r = run([msg(NOLINKS), res('m1')], card())
    R.append(check('valuation message with no link at all refused', r, True, 'no source link anywhere', r))
    r = run([msg(GOOD.replace('**WFE >30%**', 'WFE above thirty')), res('m1')], card())
    R.append(check('option without its own section refused', r, True, 'option 2 "WFE >30%" has no section', r))
    r = run([msg(GOOD.split('\n\n', 1)[1]), res('m1')], card()); R.append(check('no context refused', r, True, 'context before', r))
    r = run([msg(GOOD.replace('Research target 426.37 (0.0%). ', '')), res('m1')], card())
    R.append(check('valuation option without sized number refused', r, True, 'no sized number', r))
    short = GOOD.split('**WFE')[0] + '**WFE >30%**: SEMI says so. Pick if: SEMI. https://www.semi.org +7.2%\n'
    r = run([msg(short), res('m1')], card()); R.append(check('short reasoning allowed (no length floor, Kilian 2026-12-02)', r, False, None, r))
    empty = GOOD.split('**WFE')[0] + '**WFE >30%**: https://www.semi.org +7.2%\n'
    r = run([msg(empty), res('m1')], card()); R.append(check('no reasoning refused', r, True, 'option 2 "WFE >30%": no reasoning', r))
    wf = ('Kilian asked whether the AVGO share-gain read-through should be its own study or folded into the Nov 18 MOD update; '
          'the two touch the same hyperscaler orders so the choice is about thread size, not the model.\n\n'
          '1. Own thread - keeps this thread short per the project rule and lets the study run on its own schedule without '
          'blocking anything here. No source: a workflow choice with nothing outside to cite.\n'
          '2. Fold in - fewer threads to follow, but it makes the Nov 18 update longer and mixes two questions in one place. '
          'No source: a workflow choice with nothing outside to cite.\n')
    r = run([msg(wf), res('m1')], card(['Own thread', 'Fold in'], q='Run the study in its own thread?', lines=WF))
    R.append(check('workflow card with "No source:" passes', r, False, reason=r))
    allow = {'type': 'tool_use', 'id': 'b1', 'name': 'Bash',
             'input': {'command': 'python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/card_check.py allow-next --why "Kilian 11-13 3:10am ET: just give me a bare yes/no card"'}}
    r = run([allow, res('b1')], card()); R.append(check('a logged allow-next no longer lets a bare card through (removed 12-17)', r, True, 'No context', r))
    r = run([allow, res('b1'), card(uid='c0'), res('c0')], card()); R.append(check('allow-next is used up by one card', r, True, 'No context', r))
    r = run([msg(GOOD)], card()); R.append(check('message without result yet (same batch) still counts', r, False, reason=r))
    R += cloud_tests()
    R += process_tests()
    R += gate_tests()
    R += street_tests()
    R += short_form_tests()
    R += named_round_tests()
    R += dollar_label_tests()
    R += target_tests()
    shutil.rmtree(VAL, ignore_errors=True)
    # approval card on a blocked step (Kilian 2026-12-14): process form, no sized number / Pick if / source line
    STEP = ("Auto mode blocked the git commit of NVDA's floor build and its 12-04 round file, so the research target change is not "
            "recorded yet.\n\n**Commit now**: commits the build and the round file through safe_commit.py, as approved.\n\n"
            "**Hold the commit**: leaves the files uncommitted on disk.")
    r = run([msg(STEP), res('m1')], card(['Commit now', 'Hold the commit'], q='1. Commit NVDA floor build?'))
    R.append(check('approval card on a blocked commit passes as a process card', r, False, reason=r))
    r = run([msg(STEP.replace('Commit now', 'Commit at 241.00').replace('Hold the commit', 'Hold at 249.16')), res('m1')],
            card(['Commit at 241.00', 'Hold at 249.16'], q='1. Commit NVDA floor build?'))
    R.append(check('a step card whose options carry valuation numbers keeps valuation form', r, True, 'Pick if', r))
    r = run([msg(GOOD + '\n\nAuto mode blocked nothing here.'), res('m1')], card())
    R.append(check('a valuation card mentioning auto mode keeps valuation form', r, False, reason=r))
    r = run([msg(GOOD.replace('Research target 426.37 (0.0%). ', '') + '\n\nAuto mode blocked a step.'), res('m1')], card())
    R.append(check('valuation labels in a blocked-step message still need sized numbers', r, True, 'no sized number', r))
    DY = ("Auto mode blocked the git commit of DY's build scripts and its round file; the research target is unchanged (0.0%)."
          "\n\n**Commit DY build**: commits the scripts through safe_commit.py, as you approved.\n\n**Not now**: leaves them uncommitted.")
    r = run([msg(DY), res('m1')], card(['Commit DY build', 'Not now'], q='1. Commit DY build scripts?'))
    R.append(check('git card with a "Not now" option is a process card, no zero-move refusal (DY 12-14)', r, False, reason=r))
    # a card's context message posts once: refused until `draft` passed that exact text (Kilian 2026-12-14)
    D = tempfile.mkdtemp(); env = dict(os.environ, CARD_CHECK_DRAFTS=os.path.join(D, 'drafts.json'))
    HK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'card_check.py')
    post = lambda txt: subprocess.run([sys.executable, HK], input=json.dumps(dict(tool_name='mcp__hearthbot__post_message',
                                      tool_input=dict(text=txt))), capture_output=True, text=True, env=env).stdout
    R.append(check('context message before draft refused', post(STEP) or None, True, 'CARD CONTEXT NOT CHECKED', post(STEP)))
    f = os.path.join(D, 'm.md'); open(f, 'w').write(STEP)
    dr = subprocess.run([sys.executable, HK, 'draft', f, 'Commit now', 'Hold the commit'], capture_output=True, text=True, env=env)
    R.append(check('draft passes the context', None if dr.returncode == 0 else 'x', False, reason=dr.stdout))
    R.append(check('the exact drafted text then posts', post(STEP) or None, False, reason=post(STEP)))
    R.append(check('an edited text after the draft is refused again', post(STEP + ' More.') or None, True, 'CARD CONTEXT', post(STEP + ' More.')))
    R.append(check('a plain message with one bold lead posts', post('**Done**: both tests pass.') or None, False, reason=''))
    print(f'{sum(R)}/{len(R)} passed')
    sys.exit(0 if all(R) else 1)


def refusal_or_note(out):
    """The check's finding: a refusal reason, or (check rebuild, Kilian card 2026-12-20) the note run.py turned it into."""
    if not out.strip(): return None
    h = json.loads(out)['hookSpecificOutput']
    if 'permissionDecisionReason' in h: return h['permissionDecisionReason']
    sys.path.insert(0, os.path.dirname(HOOK))
    import run
    note = h.get('additionalContext') or ''
    return note[len(run.NOTE):] if note.startswith(run.NOTE) else None


def hook_ev(ev, state, script=None):
    """Run the hook as hooks.json does: PreToolUse through run.py, PostToolUse through session_log.py (logs in `state`)."""
    env = dict(os.environ, CARD_CHECK_VAL_DIR=VAL, CARD_CHECK_LOG=os.path.join(VAL, 'overrides.jsonl'), THREAD_GUARD_LOG_DIR=state)
    env.pop('CLAUDE_CODE_PROJECTS_SESSION', None)
    d = os.path.dirname(HOOK)
    cmd = [sys.executable, os.path.join(d, 'session_log.py')] if ev.get('hook_event_name') != 'PreToolUse' else \
          [sys.executable, os.path.join(d, 'run.py'), 'card_check.py']
    out = subprocess.run(cmd, input=json.dumps(ev), capture_output=True, text=True, env=env).stdout
    return refusal_or_note(out)


def cloud_tests():
    """2026-12-08: cloud threads write no transcript (transcript_path names a missing file); session_log.py's
    PostToolUse log stands in for it (0.2.26; 0.2.25 had a card-only log)."""
    R, state = [], tempfile.mkdtemp(prefix='cardcheck_state_')
    gone = os.path.join(state, 'no-such-transcript.jsonl')

    def post(name, inp, sid='s1', resp='ok', uid=None):
        ev = {'hook_event_name': 'PostToolUse', 'session_id': sid, 'transcript_path': gone, 'tool_name': name,
              'tool_input': inp, 'tool_response': resp}
        if uid: ev['tool_use_id'] = uid
        return hook_ev(ev, state)

    def pre(c, sid='s1'):
        return hook_ev({'hook_event_name': 'PreToolUse', 'session_id': sid, 'transcript_path': gone,
                        'tool_name': c['name'], 'tool_input': c['input']}, state)

    r = pre(card()); R.append(check('cloud: no transcript, nothing logged -> refused', r, True, 'No context message', r))
    post('mcp__hearthbot__post_message', {'text': GOOD}, uid='m1')
    r = pre(card()); R.append(check('cloud: logged context message lets the card through (the 12-08 refusal)', r, False, reason=r))
    r = pre(card(), sid='s2'); R.append(check('cloud: another session\'s message does not count', r, True, 'No context message', r))
    post('mcp__hearthbot__request_decision', card()['input'], resp='{"message_id": "cmsg_01AAAAAAAAAAAAAAAA"}')
    r = pre(card(['Other', 'Labels'])); R.append(check('cloud: message used by a card that went out', r, True, 'No context message', r))
    post('mcp__hearthbot__close_decision', {'message_id': 'cmsg_01AAAAAAAAAAAAAAAA'})
    post('mcp__hearthbot__post_message', {'text': GOOD})
    r = pre(card()); R.append(check('cloud: re-post of a withdrawn card refused', r, True, 'repeats one you withdrew', r))
    post('Bash', {'command': 'ls /tmp'}); post('Read', {'file_path': '/x/README.md'})
    n = sum(1 for _ in open(os.path.join(state, 's1.jsonl')))
    post('Bash', {'command': 'python3 card_check.py allow-next --why "Kilian 12-08 asked for a bare card in words"'})
    m = sum(1 for _ in open(os.path.join(state, 's1.jsonl')))
    r = pre(card(['Alpha bravo', 'Charlie delta'], q='Bare?')); R.append(check('cloud: allow-next no longer lets a bare card through', r, True, 'no section', r))
    R.append(check('cloud: each call logs one tool_use + result pair', 'x' if m != n + 2 else None, False, reason=f'{n} -> {m} lines'))
    tp = os.path.join(state, 'real.jsonl')
    with open(tp, 'w') as f:
        f.write(json.dumps({'type': 'assistant', 'message': {'content': [card(uid='cx')]}}) + '\n')
        f.write(json.dumps({'type': 'user', 'message': {'content': [res('cx')]}}) + '\n')
    r = hook_ev({'hook_event_name': 'PreToolUse', 'session_id': 's1', 'transcript_path': tp, 'tool_name': CARD,
                 'tool_input': card(['E f', 'G h'], q='Real?')['input']}, state)
    R.append(check('a transcript on disk is still read first', r, True, 'No context message', r))
    shutil.rmtree(state, ignore_errors=True)
    return R


CARD = 'mcp__hearthbot__request_decision'


def gate_tests():
    R = []
    rd = 'runs/2026-11-13/AMAT'
    touch = [bash(f'cat /mnt/project-files/valuation/{rd}/supervisor.json | head', 'b0'), res('b0')]
    good = [msg(GOOD), res('m1')]
    put(f'{rd}/supervisor.json', {}, age=100)
    r = run(touch + good, card()); R.append(check('gate: round with no gate refused', r, True, 'no citation gate has run', r))
    put(f'{rd}/gate/checklist.json', {}, age=50)
    r = run(touch + good, card()); R.append(check('gate: running gate refused', r, True, 'gate is running', r))
    put(f'{rd}/gate/merged.json', {'failures': [{'item': 'x'}] * 3}, age=40)
    r = run(touch + good, card()); R.append(check('gate: failed merge refused', r, True, 'merged with 3 failures', r))
    r = run(touch, card()); R.append(check('gate: refusal lists gate and reasoning problems together', r, True, 'No context message', r)
                                     and 'merged with 3 failures' in r)
    put(f'{rd}/citation_audit.json', {'clean': True, 'checked': 9, 'open_failures': []}, age=30)
    r = run(touch + good, card()); R.append(check('gate: clean audit after the fix passes', r, False, reason=r))
    put(f'{rd}/gate/merged.json', {'failures': [{'item': 'y'}]}, age=10)
    r = run(touch + good, card()); R.append(check('gate: re-merge with failures after a clean audit refused', r, True, 'merged with 1 failures', r))
    put(f'{rd}/citation_audit.json', {'clean': True, 'checked': 9, 'open_failures': []}, age=5)
    r = run([bash('python3 name_update.py gate 2026-11-13 AMAT', 'b0'), res('b0')] + good, card())
    R.append(check('gate: "script DATE SYM" form found; clean passes', r, False, reason=r))
    put('runs/2026-11-15/AMAT/supervisor.json', {}, age=1)
    r = run(touch + [bash('ls runs/2026-11-15/AMAT/', 'b2'), res('b2')] + good, card())
    R.append(check('gate: newest round of the symbol is the one checked', r, True, 'runs/2026-11-15/AMAT', r))
    r = run(touch + [bash('ls runs/2026-11-15/AMAT/', 'b2'), res('b2')] + good,
            card(['Keep +12%', 'WFE >30%'], q='Pick the 2027 WFE growth for MOD'))
    R.append(check('gate: other symbol named in card -> AMAT still checked via message', r, True, 'runs/2026-11-15/AMAT', r))
    wf = ('Kilian asked whether the follow-up study should be its own thread or folded into this one; '
          'the choice is about thread size and scheduling only, nothing in it moves a number anywhere.\n\n'
          '1. Own thread - keeps this thread short per the project rule and lets the study run on its own schedule without '
          'blocking anything here. No source: a workflow choice with nothing outside to cite.\n'
          '2. Fold in - fewer threads to follow, but it makes this thread longer and mixes two questions in one place. '
          'No source: a workflow choice with nothing outside to cite.\n')
    r = run(touch + [bash('ls runs/2026-11-15/AMAT/', 'b2'), res('b2'), msg(wf), res('m1')],
            card(['Own thread', 'Fold in'], q='Run the study in its own thread?', lines=WF))
    R.append(check('gate: workflow card naming no symbol is not gate-checked', r, False, reason=r))
    ung = bash('python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/card_check.py allow-ungated --why "AMAT driver-set approval before the build; no gate yet"', 'b3')
    base = touch + [bash('ls runs/2026-11-15/AMAT/', 'b2'), res('b2')]
    r = run(base + [ung, res('b3')] + good, card()); R.append(check('gate: allow-ungated lets one card past the gate', r, False, reason=r))
    r = run(base + [ung, res('b3'), card(uid='c0'), res('c0')] + [msg(GOOD, 'm2'), res('m2')], card())
    R.append(check('gate: allow-ungated is used up by one card', r, True, 'runs/2026-11-15/AMAT', r))
    r = run(base + [ung, res('b3')], card()); R.append(check('gate: allow-ungated does not skip the reasoning check', r, True, 'No context message', r))
    allow = bash('python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/card_check.py allow-next --why "Kilian 11-13 3:10am ET: just give me a bare yes/no card"', 'b4')
    r = run(base + [allow, res('b4')], card()); R.append(check('gate: allow-next does not skip the gate', r, True, 'runs/2026-11-15/AMAT', r))
    # 2026-12-03 (AMZN 12-02): rows only Kilian can close go on the set's own cards from gate round 2 on
    rd3 = 'runs/2026-11-20/CRDO'; t3 = [bash(f'ls /mnt/project-files/valuation/{rd3}/', 'e0'), res('e0')]
    q3 = 'Pick the CRDO commerce report date'
    rows3 = [{'item': 'publication date of this forecast', 'value': 'published date', 'result': 'not_found'},
             {'item': 'Q4 FY2026 stores ex-ads $169,460M = guide midpoint less AWS and ads', 'value': '$169,460M', 'result': 'back_solved'}]
    put(f'{rd3}/supervisor.json', {'judgment_calls_for_kilian': []}, age=100)
    put(f'{rd3}/update.json', {'gate_rounds': [{}, {}, {}]}, age=100)
    put(f'{rd3}/gate/checklist.json', {}, age=60); put(f'{rd3}/gate/merged.json', {'failures': rows3}, age=50)
    put(f'{rd3}/citation_audit.json', {'clean': False, 'open_failures': rows3}, age=40)
    r = run(t3 + good, card(q=q3)); R.append(check('gate r3: a row no card names refuses, and says how to card it', r, True, 'gate_rN_row', r))
    put(f'{rd3}/supervisor.json', {'judgment_calls_for_kilian': [{'item': 'src 83 date', 'status': 'open', 'gate_r3_row': 'publication date of this forecast'}]}, age=100)
    r = run(t3 + good, card(q=q3)); R.append(check('gate r3: every open row is must-card or named by a card -> cards go out', r, False, reason=r))
    put(f'{rd3}/citation_audit.json', {'clean': False, 'open_failures': rows3 + [{'item': 'Scenario bear', 'result': 'arithmetic'}]}, age=40)
    r = run(t3 + good, card(q=q3)); R.append(check('gate r3: an extra open row no card names still refuses', r, True, 'not clean', r))
    put(f'{rd3}/citation_audit.json', {'clean': False, 'open_failures': rows3}, age=40)
    put(f'{rd3}/update.json', {'gate_rounds': [{}]}, age=100)
    r = run(t3 + good, card(q=q3)); R.append(check('gate r1: carded rows do not open the gate in round 1', r, True, 'not clean', r))
    put(f'{rd3}/update.json', {'gate_rounds': [{}, {}, {}]}, age=100)
    put(f'{rd3}/gate/merged.json', {'failures': rows3}, age=20)
    r = run(t3 + good, card(q=q3)); R.append(check('gate r3: before the fix pass (merge newer than the audit) still refused', r, True, 'merged with 2 failures', r))
    # driver sets
    put('driver_models/MOD/set.json', {}, age=20)
    dtouch = [bash('python3 drv.py run MOD --no-combine', 'd0'), res('d0')]
    q = 'Pick the MOD data-center margin path'
    r = run(dtouch + good, card(q=q)); R.append(check('gate: driver set without gate.json refused', r, True, 'no gate.json', r))
    put('driver_models/MOD/gate.json', {'clean': False, 'open': ['dc_margin FY28']}, age=10)
    r = run(dtouch + good, card(q=q)); R.append(check('gate: driver gate not clean refused', r, True, 'dc_margin FY28', r))
    put('driver_models/MOD/gate.json', {'clean': True, 'open': []}, age=10)
    r = run(dtouch + good, card(q=q)); R.append(check('gate: driver gate clean passes', r, False, reason=r))
    put('driver_models/MOD/set.json', {}, age=1)
    r = run(dtouch + good, card(q=q)); R.append(check('gate: set.json edited after gate refused', r, True, 'changed after gate.json', r))
    return R


PROC = """Rule 23 says never run the nightly in market hours, but on a past close the nightly's market-hours stop still \
accepts --why. The intraday publish of a finished target (nightly.py with --after-targets and --why, rule 33's go-live path) \
also runs through it. The stop is at valuation/nightly.py lines 327-331.

**Remove it, keep go-live publishes**: drop --why and refuse every past-close run in market hours, except --after-targets, \
which only re-runs the names whose targets just finished so they go live now. Satisfies rules 23 and 33 with no override.
**Remove it entirely**: no run on a past close in market hours at all. Rule 23 holds literally, but finished targets wait \
for tonight, which goes against rule 33's never left for the nightly.
**Keep the override**: it stays as chosen on 11-25. Each use is logged to data/rule_overrides.jsonl and listed to Kilian \
so he sees every time the stop was stepped over.
"""
PLAB = ['Remove it, keep go-live publishes', 'Remove it entirely', 'Keep the override']


def process_tests():
    """2026-12-01: a code-process card was held to valuation form (sources and target-effect lines)."""
    R = []
    os.makedirs(os.path.join(VAL, 'driver_models', 'NVDA'), exist_ok=True)
    pq = 'Remove the --why override from the nightly market-hours stop?'
    r = run([msg(PROC), res('m1')], card(PLAB, q=pq, lines=WF)); R.append(check('process: code card with reasoning, no sources or sizes, passes', r, False, reason=r))
    r = run([msg(PROC.split('\n\n', 1)[1]), res('m1')], card(PLAB, q=pq, lines=WF)); R.append(check('process: still needs context', r, True, 'context before', r))
    thin = PROC.split('**Keep')[0] + '**Keep the override**:\n'
    r = run([msg(thin), res('m1')], card(PLAB, q=pq, lines=WF)); R.append(check('process: still needs reasoning per option', r, True, 'option 3 "Keep the override": no reasoning', r))
    # 2026-12-02: a 78-char context was refused by a 120-char floor Kilian never asked for ("i never asked for that fix it")
    brief = 'The merge of PR #71 was stopped by the safety check, so it needs your tap:\n\n' + PROC.split('\n\n', 1)[1]
    r = run([msg(brief), res('m1')], card(PLAB, q=pq, lines=WF)); R.append(check('process: short context passes (no length floor)', r, False, reason=r))
    r = run([msg(PROC.replace('**Remove it entirely**', 'Or drop all of it')), res('m1')], card(PLAB, q=pq, lines=WF))
    R.append(check('process: still needs a section per option', r, True, 'option 2 "Remove it entirely" has no section', r))
    r = run([], card(PLAB, q=pq, lines=WF)); R.append(check('process: still needs a context message', r, True, 'No context message', r))
    # valuation cards that use process words stay valuation cards
    for name, t in [('strong word (research target)', PROC.replace('finished target', 'research target')),
                    ('covered ticker named', PROC.replace('--after-targets and', '--after-targets NVDA and')),
                    ('$ price named', PROC.replace('rule 33\'s go-live path', 'a $412 target'))]:
        r = run([msg(t), res('m1')], card(PLAB, q=pq, lines=WF)); R.append(check(f'process: {name} -> valuation form required', r, True, 'no sized number', r))
    r = run([msg(NOLINKS + '\nThe nightly check runs it.\n'), res('m1')], card())
    R.append(check('process: a valuation card naming the nightly still needs a source', r, True, 'no source link anywhere', r))
    w = ('Pick the NVDA position weight after the trim: the book holds it at the cap and the trim rule fires on the next print, so '
         'this is a sizing call that changes live trades tomorrow and the page.\n\n**Hold 6%**: keeps the cap. ' + 'x' * 90 +
         '\n**Cut to 4%**: matches the vol target. ' + 'y' * 90 + '\n')
    r = run([msg(w), res('m1')], card(['Hold 6%', 'Cut to 4%'], q='Set NVDA weight')); R.append(check('process: weight card naming a ticker is valuation', r, True, 'no sized number', r))
    return R


def target_tests():
    """RULES 65 (Kilian 2026-12-21 "i need the blended research target impact quoted for each option always"; "THE RESEARCH TARGET IS
    THE BLENDED VALUE"): every option's own card line gives the research target (12m) and its % change, or says "no model change"."""
    R = []
    live(NVDA=236.21, APP=624.18, AVGO=374.53)
    def one(name, bad, q, opts, ctx='', needle='RULES 65'):
        sec = '\n'.join(f'**{l}**: the filed figures support it. Pick if: they hold. Research target (12m) sized on the card, +1.0%. https://www.sec.gov/x' for l, _ in opts)
        r = run([msg((ctx or 'The choice moves the exit multiple and the revenue path.') + '\n\n' + sec), res('m1')],
                card([l for l, _ in opts], q=q, lines=[c for _, c in opts]))
        R.append(check('target: ' + name, r, bad, needle if bad else None, r or ''))
    NV, AP = '1. NVDA China revenue?', '1. APP: book the Criteo deal?'
    one('the Nvidia China card as posted is refused', True, NV, [('Keep China at $0', '0.00%.'), ('Cut both years', 'Down 6.28% (driver model value $221.38).')])
    one('the same card in the asked form passes', False, NV, [('Keep the floor', 'Research target (12m) stays $236.21, 0.00%.'),
                                                              ('Cut both years', 'Research target (12m) would be $221.38 (-6.28%).')])
    one('a driver figure with no target is refused', True, NV, [('Book $8B', 'China revenue $8B in FY27.'), ('Book none', 'China revenue $0.')])
    one('options with no figure at all are refused', True, '1. Broadcom deal timing?', [('Book the deal', 'Book the Broadcom deal on its delivery schedule.'), ('Leave it out', 'Leave it out.')])
    one('one unsized option among sized ones is refused', True, NV, [('Add the deal', 'Add the OpenAI deal: $5B in FY27.'), ('Leave it', 'Research target (12m) stays $236.21, 0.00%.')], needle='"Add the deal"')
    one('"no model change" options pass', False, '1. NVDA check: change it?', [('Change the check', 'No model change.'), ('Leave it', 'No model change.')], 'The check reads the NVDA research target.')
    one('a trade option says "no model change" too', True, '1. Trim NVDA after the move?', [('Trim', 'Sell part of the NVDA position.'), ('Hold', 'No model change.')], needle='"Trim"')
    one('a round card without the live figure is refused', True, AP, [('Book', 'Round research target (12m) $655.00 (+2.3%).'), ('Leave out', 'Round research target (12m) $640.03, unchanged.')], needle='gives the live one')
    one('a round card whose context gives the live figure passes', False, AP, [('Book', 'Round research target (12m) $655.00 (+2.3%).'), ('Leave out', 'Round research target (12m) $640.03, unchanged.')],
        'APP update round, not live yet. The live research target (12m) is $624.18.')
    one('a method card naming no covered company needs no target', False, '1. Which exit multiple window?', [('Five years', '5-year median, 18x.'), ('Three years', '3-year median, 21x.')])
    nm = ('The check reads the NVDA research target; two cards were refused wrongly.\n\n**Change the check**: no model change; it stops refusing them. '
          'Pick if: false refusals cost more. https://www.sec.gov/x\n**Leave it**: no model change; both stay refused. Pick if: they were right.')
    r = run([msg(nm), res('m1')], card(['Change the check', 'Leave it'], q='1. NVDA check: change it?', lines=['No model change.'] * 2))
    R.append(check('target: a message whose options say "no model change" needs no size either', r, False, reason=r or ''))
    one('a draft figure is refused when only the context names the company', True, '1. Which ad-revenue path?', [('Faster', 'Research target (12m) would be $700.00 (+9.37%).'), ('Slower', 'Research target (12m) would be $600.00 (-6.25%).')],
        'AppLovin ad revenue is the open call.', needle='is not measured from the live one')
    one('tied figures pass when only the context names the company', False, '1. Which ad-revenue path?', [('Faster', 'Ads +30%. Research target (12m) would be $639.78 (+2.5%).'), ('Slower', 'Ads +20%. Research target (12m) would be $608.58 (-2.5%).')],
        'AppLovin ad revenue is the open call.')
    live(NVDA=239.33)  # Dec 14, as those cards were posted
    one('the Dec 14 Nvidia pause card passes as posted', False, '1. NVDA pause quarter?', [('One quarter', 'Research target (12m) 242.64 (+1.38%).'), ('Two quarters', 'Research target (12m) 228.93 (-4.35%).'), ('Keep', 'Research target (12m) stays 239.33.')])
    # through run.py, as in a session: a missing target stops the card, also while an open gate only notes (12-21: it only warned)
    def runner(lines):
        import subprocess as sp
        with tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False) as f:
            for b in [bash('ls runs/2026-12-21/NVDA/', 'z0'), res('z0'), msg(GOOD.replace('AMAT', 'NVDA')), res('m1')]:
                role = 'user' if b['type'] == 'tool_result' else 'assistant'
                f.write(json.dumps({'type': role, 'message': {'role': role, 'content': [b]}}) + '\n')
        c = card(q='1. NVDA WFE growth?', lines=lines)
        ev = {'hook_event_name': 'PreToolUse', 'tool_name': c['name'], 'tool_input': c['input'], 'transcript_path': f.name}
        env = dict(os.environ, CARD_CHECK_VAL_DIR=VAL)
        return sp.run([sys.executable, os.path.join(os.path.dirname(HOOK), 'run.py'), 'card_check.py'], input=json.dumps(ev), capture_output=True, text=True, env=env).stdout
    put('runs/2026-12-21/NVDA/supervisor.json', {}, age=5)
    o1, o2 = runner(['0.00%.', 'Down 6.28% (driver model value $221.38).']), runner(['Research target (12m) stays $239.33.', 'Research target (12m) would be $242.64 (+1.38%).'])
    R.append(check('target: a missing target is a real refusal through the runner, open gate or not', None if '"deny"' in o1 else 'x', False, reason=o1[:600]))
    R.append(check('target: an open gate alone still only notes', 'x' if '"deny"' in o2 or 'citation gate' not in o2 else None, False, reason=o2[:600]))
    # RULES 51 (h), 2026-12-22 (Broadcom optics card): the project folder's option check stops the card through the runner, a broken one too
    oc, two = os.path.join(VAL, 'option_check.py'), ['Research target (12m) stays $239.33, 0.00%.', 'Research target (12m) would be $242.64 (+1.38%).']
    for name, code, stopped, needle in (
            ('an option the project refuses once picked', "check = lambda i, m, T: ['NVDA: option \"' + i['options'][1]['label'] + '\" falls 9.2%' + ' seen' * ('WFE' in m) + ' ' + str(T.options('Research target (12m) $5.00')[0]['shown'])]", True, 'falls 9.2% seen 5.00'),
            ('nothing found', 'check = lambda i, m, T: []', False, ''), ('a check that cannot be loaded', 'import no_such_module_x', True, 'could not be loaded')):
        with open(oc, 'w') as f: f.write(code)
        o = runner(two); os.unlink(oc)
        R.append(check(f'options: {name}', 'x' if ('"deny"' in o and 'OPTION CHECK' in o) == stopped and needle in o else None, True, reason=o[:600]))
    live()  # no live targets to read: not a pass
    one('unreadable live targets are not a pass', True, NV, [('Keep', '0.00%.'), ('Cut', 'Down 6.28%.')], needle='could not be read')
    one('a figure is not taken on trust when the live targets are unreadable', True, NV, [('Keep', 'Research target (12m) stays $236.21, 0.00%.'), ('Cut', 'Research target (12m) would be $221.38 (-6.28%).')], needle='could not be read')
    live(AMAT=426.37)
    import card_check as C
    R.append(check('target: process words on a trim card do not excuse it', 'x' if C.recommends(['Trim', 'Hold'], 'Trim Nvidia before the print? Trim: sell a third ahead of the run-up. Hold: check again after.', '') else None, True))
    R.append(check('target: "customers committed" is not a step of ours', 'x' if C.recommends(['Hold', 'Trim'], 'Nvidia after the China news?', 'Beijing blocked the sale; customers committed to more.') else None, True))
    R.append(check('target: "push shipments" in the context does not excuse it', 'x' if C.recommends(['Hold', 'Size China in'], 'Nvidia China?', 'Beijing blocked the sale; a delay would push shipments into FY28.') else None, True))
    R.append(check('target: "Beijing blocked" with a Hold option is no step card', 'x' if C.recommends(['Hold', 'Trim'], 'Nvidia after the China news?', 'Beijing blocked the sale.') else None, True))
    R.append(check('target: a trim card owes both', 'x' if C.recommends(['Trim', 'Hold'], 'Trim Nvidia before the print?', '') else None, True))
    return R


def short_form_tests():
    """Kilian 2026-12-09 (INTC cards): brief context + one line per option; several short cards may share one message."""
    R = []
    r = run([msg(SHORT), res('m1')], card()); R.append(check('short: brief context + one line per option passes', r, False, reason=r))
    ML = ['Keep 18x', 'Peer 15x']
    r = run([msg(SHORT2), res('m1'), card(uid='c0'), res('c0')], card(ML, q='Pick the AMAT exit multiple'))
    R.append(check('short: a second card shares the first card\'s message', r, False, reason=r))
    r = run([msg(SHORT2), res('m1'), card(uid='c0'), res('c0'), card(ML, uid='c1'), res('c1')], card(ML, uid='c2', q='Pick the AMAT exit multiple'))
    R.append(check('short: the same card again on a shared message refused', r, True, 'No context message', r))
    r = run([msg(SHORT), res('m1'), card(uid='c0'), res('c0')], card(ML, q='Pick the AMAT exit multiple'))
    R.append(check('short: shared message without this card\'s options refused', r, True, 'No context message', r))
    r = run([msg(SHORT2.replace('380.10 (-10.9%)', 'lower')), res('m1'), card(uid='c0'), res('c0')], card(ML, q='Pick the AMAT exit multiple'))
    R.append(check('short: shared message still needs sized options', r, True, 'No context message', r))
    # Kilian 2026-12-09 (INTC DCAI card): reconcilable options, vague source phrases interpreted
    r = run([msg(SHORT.replace('Pick if: SEMI is right this time. ', '')), res('m1')], card())
    R.append(check('reconcile: an option with no "Pick if" refused', r, True, 'option 2 "WFE >30%": no "Pick if', r))
    vg = SHORT.replace('a step-up;', 'a step-up, though Oregon will "take a while";')
    r = run([msg(vg), res('m1')], card()); R.append(check('reconcile: vague quoted phrase left bare refused', r, True, 'vague source phrase "take a while"', r))
    vg2 = SHORT.replace('a step-up;', 'a step-up, though Oregon will "take a while" (means about two quarters, so a delay into Q4 is possible);')
    r = run([msg(vg2), res('m1')], card()); R.append(check('reconcile: vague phrase with its meaning passes', r, False, reason=r))
    r = run([msg(SHORT.replace('top customers', "Intel's 'customers' later")), res('m1')], card())
    R.append(check('reconcile: apostrophes and unquoted words are not vague quotes', r, False, reason=r))
    return R


def street_tests():
    """RULES.md 25: the Street-per-year block on the message was retired 2026-12-09 (Kilian, INTC cards: "too much
    information for each card"); the set's consensus rows are still checked by judgment_check.py (card-no-street)."""
    R = []
    rev = GOOD.replace('semis-systems revenue', 'semis-systems revenue for FY2027-28')
    r = run([msg(rev), res('m1')], card()); R.append(check('street: revenue card naming FY2027-28 needs no Street block now', r, False, reason=r))
    part = rev.replace('\n\n**Keep', '\n- Street FY2027 revenue ($M): 31,200 (Zacks, 2026-11-24); booked 32,100 (+2.9% vs Street)\n\n**Keep')
    full = part.replace('(+2.9% vs Street)', '(+2.9% vs Street)\n- Street FY2028 revenue ($M): no consensus published (checked 2026-11-24: Zacks, Nasdaq)')
    r = run([msg(full), res('m1')], card()); R.append(check('street: every year shown passes', r, False, reason=r))
    past = GOOD.replace('semis-systems revenue', 'semis-systems revenue (FY2024 actual 27,180)')
    r = run([msg(past), res('m1')], card()); R.append(check('street: a past fiscal year needs no Street line', r, False, reason=r))
    pe = GOOD.replace('semis-systems revenue', 'the FY2027 P/E multiple')
    r = run([msg(pe), res('m1')], card()); R.append(check('street: a card without revenue/EPS words is not checked', r, False, reason=r))
    return R


def named_round_tests():
    """2026-12-02, CRDO xAI line: every card for the clean, gated runs/2026-12-02/CRDO round was refused because the
    session had earlier listed the old October driver_models/CRDO folder (set.json, no gate.json). The hook checks only
    the round the card is about; a genuinely ungated round is still refused."""
    R = []
    put('driver_models/CRDO/set.json', {}, age=3000)  # old October driver set, never gated
    rd = 'runs/2026-12-02/CRDO'
    put(f'{rd}/supervisor.json', {}, age=300); put(f'{rd}/update.json', {}, age=300)
    put(f'{rd}/gate/checklist.json', {}, age=200); put(f'{rd}/gate/merged.json', {'failures': []}, age=150)
    put(f'{rd}/citation_audit.json', {'clean': True, 'checked': 411, 'open_failures': []}, age=100)
    ctx = GOOD.replace('AMAT', 'CRDO')
    q = 'Pick the 2027 WFE growth for CRDO'
    listed = [bash('ls /mnt/project-files/valuation/driver_models/CRDO/', 'l0'), res('l0')]
    work = [bash('python3 name_update.py gate 2026-12-02 CRDO', 'g0'), res('g0')]
    r = run(listed + work + [msg(ctx), res('m1')], card(q=q))
    R.append(check('named: CRDO case: old ungated driver folder listed earlier, clean 12-02 round carded -> passes', r, False, reason=r))
    r = run(work + listed + [msg(ctx.replace('CRDO 2027', 'CRDO (runs/2026-12-02/CRDO) 2027', 1)), res('m1')], card(q=q))
    R.append(check('named: old driver folder listed after the round, message names the round -> passes', r, False, reason=r))
    r = run(listed + [msg(ctx.replace('CRDO 2027', 'CRDO round 2026-12-02: 2027', 1)), res('m1')], card(q=q))
    R.append(check('named: "SYM round DATE" in the message picks that round over the listed driver folder', r, False, reason=r))
    # refusals kept
    r = run(listed + work + [msg(ctx.replace('CRDO 2027', 'CRDO (driver_models/CRDO) 2027', 1)), res('m1')], card(q=q))
    R.append(check('named: message naming the ungated driver set outright is refused', r, True, 'driver_models/CRDO: set.json has no gate.json', r))
    put('driver_models/CRDO/set.json', {}, age=50)  # a driver set built after the round, not gated
    r = run(work + listed + [msg(ctx), res('m1')], card(q=q))
    R.append(check('named: driver set built after the round and not gated is refused', r, True, 'driver_models/CRDO: set.json has no gate.json', r))
    put('driver_models/CRDO/set.json', {}, age=3000)
    put(f'{rd}/citation_audit.json', {'clean': False, 'checked': 411, 'open_failures': [{'item': 'x'}]}, age=100)
    r = run(listed + work + [msg(ctx), res('m1')], card(q=q))
    R.append(check('named: the carded round itself without a clean audit is refused', r, True, 'runs/2026-12-02/CRDO', r))
    put('runs/2026-12-03/CRDO/supervisor.json', {}, age=10)
    put(f'{rd}/citation_audit.json', {'clean': True, 'checked': 411, 'open_failures': []}, age=5)
    r = run([msg(ctx.replace('CRDO 2027', 'CRDO (runs/2026-12-03/CRDO) 2027', 1)), res('m1')], card(q=q))
    R.append(check('named: an ungated round the message names is refused even if the session never touched it', r, True, 'runs/2026-12-03/CRDO: no citation gate', r))
    r = run(work + [bash('ls runs/2026-12-03/CRDO', 'l1'), res('l1'), msg(ctx.replace('CRDO 2027', 'CRDO (runs/2026-12-02/CRDO) 2027', 1)), res('m1')], card(q=q))
    R.append(check('named: naming an older round does not hide a newer ungated round of the same name', r, True, 'runs/2026-12-03/CRDO', r))
    return R


def dollar_label_tests():
    """2026-12-03 (SNOW post-print round): a label starting with "$" could never match its section ("$" was dropped from the
    label but the line prefix allowed no "$"), so the card was refused however the message was written."""
    R = []
    labs = ['$1M-customer growth', '+5% capex']
    ctx = ('SNOW product revenue for FY2028 rests on how fast customers above $1M of trailing product revenue grow; the set books '
           'the count from the last four quarters of filed customer adds, which is why it is a judgment call. '
           'Street FY2028 revenue ($M): 6,100 (Zacks, 2026-12-02); booked 6,180 (+1.3% vs Street).\n\n')
    sec = ('**$1M-customer growth**: builds revenue from the filed count of $1M+ customers and their net revenue retention. '
           'Pick if: retention holds. Research target 210.00 (+1.2%). Source: https://investors.snowflake.com\n'
           '**+5% capex**: adds hyperscaler capex read-through to consumption. Pick if: capex keeps rising. Research target 214.00 (+3.1%). '
           'Source: https://investors.snowflake.com/financials\n')
    q = 'Pick the SNOW FY2028 product revenue driver'
    r = run([msg(ctx + sec), res('m1')], card(labs, q=q)); R.append(check('$ label: section starting "$1M-customer growth" matches', r, False, reason=r))
    r = run([msg(ctx + sec.replace('**$1M-customer', '**1M-customer')), res('m1')], card(labs, q=q))
    R.append(check('$ label: section written without the "$" still matches', r, False, reason=r))
    r = run([msg(ctx + sec.replace('**$1M-customer growth**', 'Customer growth')), res('m1')], card(labs, q=q))
    R.append(check('$ label: no section of its own is still refused', r, True, 'option 1 "$1M-customer growth" has no section', r))
    r = run([msg(ctx + sec.replace('**+5% capex**', '**5% capex**')), res('m1')], card(labs, q=q))
    R.append(check('+ label: section without the "+" still matches', r, False, reason=r))
    # RULES 46 (Kilian 2026-12-09, NFLX card B): an option that drops a known item for lack of a source is refused, allow-next or not
    r = run([msg(ctx + sec.replace('consumption.', 'consumption; no 2027 live-rights growth is counted because none is sized by a source.')), res('m1')], card(labs, q=q))
    R.append(check('RULES 46: option leaving an item out for lack of a source is refused', r, True, 'RULES 46', r))
    # RULES 47 (Kilian 2026-12-10, INTC Oregon Intel 3): a quoted relative date resolved wrongly or not at all is refused
    q47 = " The CEO plans Oregon 'in the second half of next year to be in the production' (said 2026-10-29: {})."
    r = run([msg(ctx + sec.replace('consumption.', 'consumption.' + q47.format('H2 2028'))), res('m1')], card(labs, q=q))
    R.append(check('RULES 47: Oct-2026 "second half of next year" written H2 2028 is refused', r, True, 'RULES 47', r))
    r = run([msg(ctx + sec.replace('consumption.', 'consumption.' + q47.format('H2 2027'))), res('m1')], card(labs, q=q))
    R.append(check('RULES 47: resolved to H2 2027 passes', r, False, reason=r))
    # RULES 50 (Kilian 2026-12-10, NVDA "Half of TPU growth off ACIE" on an assumed 50%): an unsourced round share is refused
    r = run([msg(ctx + sec.replace('consumption.', 'consumption, with half of the capex growth passed through.')), res('m1')], card(labs, q=q))
    R.append(check('RULES 50: an unsourced "half of" in an option is refused', r, True, 'RULES 50', r))
    r = run([msg(ctx + sec.replace('consumption.', 'consumption, with half of the capex growth passed through (src 12 sizes it at 0.5).')), res('m1')], card(labs, q=q))
    R.append(check('RULES 50: the share sourced beside it passes', r, False, reason=r))
    # RULES 50, unsourced readings (Kilian 2026-12-14 CRDO: two unnamed 12% customers in the 10-Q "read as Big-4" with no source)
    crdo = ' "Big-4" here means the two unnamed end customers at 12% each in the Q2 FY27 10-Q table, read as Big-4.'
    for name, add, bad in [
            ('CRDO "read as Big-4" on a 10-Q table with no source for the reading is refused', crdo, True),
            ('a customer share with no source beside it is refused', ' Two customers take 12% each of the capex.', True),
            ('an assumption with no source is refused', ' Hyperscalers are assumed to keep their share.', True),
            ('a customer share named in its filing passes', ' Two customers took 12% each of revenue in the Q2 FY27 10-Q.', False),
            ('a reading linked beside it passes', ' The 12% customers are read as AWS and Microsoft per https://example.com/supplier-survey.', False),
            ('a swept assumption passes', ' The customer share is assumed and swept from 5% to 15% with each value sized.', False),
            ('a negated assumption passes', ' The set does not assume any new customers.', False),
            ('a mid-year convention is a method, not a reading', ' Cash flows use a mid-year convention.', False)]:
        r = run([msg(ctx + sec.replace('consumption.', 'consumption.' + add)), res('m1')], card(labs, q=q))
        R.append(check('RULES 50 readings: ' + name, r, bad, 'unsourced reading' if 'assum' in add or 'read as' in add else ('share with no source' if bad else None), r)
                 if bad else check('RULES 50 readings: ' + name, r, False, reason=r))
    R += rules51()
    return R


def card51(q, opts):
    return {'type': 'tool_use', 'id': 'c51', 'name': 'mcp__hearthbot__request_decision',
            'input': {'question': q, 'options': [{'label': l, 'consequence': c} for l, c in opts], 'recommended': 0}}


def ctx51(head, opts):
    return head + ' Source: https://example.com/q3-call\n\n' + '\n'.join(f'**{l}**: {c}' for l, c in opts)


def rules51():
    """RULES 51 (Kilian 2026-12-10): the five cards he sent back that day, verbatim where the thread posted them, and fixed forms."""
    R = []
    cases = [  # (name, question, context head, options, refused?, text the refusal names)
        ('META Meta One card: every option 0.00%', '1. Meta One Q4-26 paying share: which RevenueCat trial-to-paid median?',
         'Q4-26 Meta One revenue = 15M subscriptions x paying share x $4 x 3; RevenueCat medians by trial length (src 51).',
         [('5-9 day median 37.4% (set)', 'Meta One Q4-26 $67.32M, target $524.63. Pick if: no trial length is known.'),
          ('4-day-or-less median 25.5%', 'Meta One Q4-26 $45.9M, target $524.62. Pick if: the trial lasts a few days.'),
          ('17-32 day median 42.5%', 'Meta One Q4-26 $76.5M, target $524.63. Pick if: the trial runs about a month.')], True, 'zero-move'),
        ('ABT EP shape card: -0.01% vs 0.00%', '1. Which FY2027 quarter shape for ABT\'s EP sales?',
         'The EP FY2027 total stays 4,086.4 either way; the pick re-check found the template shape against the dated launches.',
         [('Reshape to H1 +5.1pt / H2 +3pt', '-0.01% ($118.15). Y/y +19.4% in H1, +17.3% in H2. Pick if: you accept the CEO\'s dating.'),
          ('Keep template shape', '0.00% ($118.16). Y/y 17.8 / 19.3 / 17.7 / 18.5%. Pick if: Q4 FY2027 speeds up.')], True, 'zero-move'),
        ('T card: company-wide option on a consumer-only row', '1. Book Q4 2026 home internet adds company-wide or consumer-only? '
         'The release\'s 500k internet and 250k fiber adds are company-wide, and the row is consumer-only.',
         'T consumer broadband adds row for Q4 2026.',
         [('Consumer-only Q4 adds', '$23.57 (-0.2%), 440k adds: business share 7.0% of fiber, leaving 233k consumer fiber. Pick if: the row stays consumer.'),
          ('Keep company-wide 500k', '$31.62 (booked), 500k adds. Pick if: you read the release lines as consumer adds.')], True, 'flatly wrong'),
        ('DY margin card: options without the margin they book', '1. Keep no Communications margin recovery in FY2028-30 against the CEO\'s FY2028 expansion?',
         'DY Communications margin, FY2028-30.',
         [('Keep no recovery (booked)', 'target $223.89 (+0.0%). Pick if: the FTTH slowdown deleverages crews.'),
          ('Last full year less fuel', 'target $235.87 (+5.35%). Pick if: ramp costs lap in FY2028.')], True, 'level of that figure'),
        ('DY margin card fixed: each option says its margin', '1. Keep no Communications margin recovery in FY2028-30 against the CEO\'s FY2028 expansion?',
         'DY Communications margin, FY2028-30.',
         [('Keep no recovery (booked)', 'FY2028 margin 11.2%, target $223.89 (+0.0%). Pick if: the FTTH slowdown deleverages crews.'),
          ('Last full year less fuel', 'FY2028 margin 12.4%, target $235.87 (+5.35%). Pick if: ramp costs lap in FY2028.')], False, ''),
        ('AMZN Leo card: 40% against the CFO\'s "majority"', '1. How much of Leo cost should AMZN capitalize from Q1 2027?',
         'The CFO said they would "continue to expense the majority of Leo-related costs in Q4" (said 2026-10-30: Q4 FY2026) and capitalize from Q1 FY2027 (src 3).',
         [('Keep 60% (booked)', '$296.51, +0.00%, 60% of Leo cost capitalized; fits the CFO\'s majority line. Pick if: production and launch are most of the cost.'),
          ('40% capitalized', '$290.47, -2.04%, 40% of Leo cost capitalized. Pick if: expensed development is the larger part.')], True, 'management'),
        ('CRDO card 2: targets printed without $, -0.37% to +0.39%', '2. Keep CRDO xAI GPU adds at 153k a quarter in H1 CY2029?',
         'CRDO xAI GPU adds; the pick re-check flagged Q3 FY2029.',
         [('Booked midpoint, 153k', 'Keeps 153k a quarter in Q3-Q4 FY29, research target (12m) 168.29, 0.00%; closes the pick_check hit.'),
          ('Held at 306k', '306k a quarter in Q3-Q4 FY29, research target (12m) 168.94, +0.39%.'),
          ('Zero terrestrial adds', 'No new xAI ground GPUs in Q3-Q4 FY29, research target (12m) 167.66, -0.37%.'),
          ('Straight-line wind-down', '229.5k then 153k in Q3-Q4 FY29, research target (12m) 168.80, +0.31%.')], True, 'zero-move'),
        ('AMZN fixed: both options fit the CFO', '1. How much of Leo cost should AMZN capitalize from Q1 2027?',
         'The CFO said they would "continue to expense the majority of Leo-related costs in Q4" (said 2026-10-30: Q4 FY2026) and capitalize from Q1 FY2027 (src 3).',
         [('Keep 60% (booked)', '$296.51, +0.00%, 60% of Leo cost capitalized; fits the CFO\'s majority line. Pick if: production and launch are most of the cost.'),
          ('90% capitalized', '$302.70, +2.09%, 90% of Leo cost capitalized; fits the CFO\'s majority line. Pick if: satellites and launches are nearly all spend.')], False, ''),
    ]
    # DY card 1 (2026-12-10): withdrawn to add each option's margin as RULES 51 requires; the corrected re-post goes through, a plain re-post does not
    q = '1. Keep no Communications margin recovery in FY2028-30 against the CEO\'s FY2028 expansion?'
    o_old = [('Keep no recovery (booked)', 'target $223.89 (+0.0%). Pick if: the FTTH slowdown deleverages crews.'),
             ('Last full year less fuel', 'target $235.87 (+5.35%). Pick if: ramp costs lap in FY2028.')]
    o_new = [('Keep no recovery (booked)', 'FY2028 margin 11.2%, target $223.89 (+0.0%). Pick if: the FTTH slowdown deleverages crews.'),
             ('Last full year less fuel', 'FY2028 margin 12.4%, target $235.87 (+5.35%). Pick if: ramp costs lap in FY2028.')]
    cm = 'cmsg_01DYDYDYDYDYDYDYDYDY'
    old_card = card51(q, o_old); new_card = card51(q, o_new); new_card['id'] = 'c52'
    hist = [msg(ctx51('DY Communications margin, FY2028-30.', o_old)), res('m1'), old_card,
            {'type': 'tool_result', 'tool_use_id': 'c51', 'content': '{"message_id": "%s"}' % cm},
            {'type': 'tool_use', 'id': 'x1', 'name': 'mcp__hearthbot__close_decision', 'input': {'message_id': cm}}, res('x1'),
            msg(ctx51('DY Communications margin, FY2028-30.', o_new), uid='m2'), res('m2')]
    r = run(hist, new_card)
    R.append(check('RULES 51: DY re-post that adds each option\'s margin passes the no-re-post rule', r, False, reason=r))
    same = card51(q, o_old); same['id'] = 'c53'
    r = run(hist, same)
    R.append(check('RULES 51: re-posting the same withdrawn card unchanged is still refused', r, True, 'repeats one you withdrew', r))
    for name, q, head, opts, bad, word in cases:
        r = run([msg(ctx51(head, opts)), res('m1')], card51(q, opts))
        R.append(check('RULES 51: ' + name, r, bad, word if bad else None, r) if bad else check('RULES 51: ' + name, r, False, reason=r))
    return R


def stable_cases():
    """12-18: card_check's refusal commands name the running copy's own path, not the settings repo's."""
    import glob
    import card_check as C
    assert glob.glob(C._stable('card_check.py')) and C._stable('card_check.py').endswith('/card_check.py')   # allow
    assert not glob.glob(C._stable('missing_check.py'))                                                     # refuse
    import subprocess, tempfile, os, sys
    d = tempfile.mkdtemp(); p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'card_check.py')
    env = dict(os.environ, CARD_CHECK_LOG=os.path.join(d, 'ov.jsonl'), THREAD_GUARD_NO_SELF_UPDATE='1')
    r = subprocess.run([sys.executable, p, p, 'allow-ungated', '--why', 'workflow card with no gate for this test'],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0 and 'Logged' in r.stdout, r.stdout[-200:]      # allow: a glob over two copies still works
    r = subprocess.run([sys.executable, p, p, 'allow-ungated', '--why', 'x'], capture_output=True, text=True, env=env)
    assert r.returncode != 0                                                # refuse: --why too short
    print('OK card stable paths')


def pick_if_opens():
    import card_check as K  # 12-22: "a company ..." was refused, since the condition had to open with two letters
    for t in ('Pick if: a company files its own split', 'Pick if: an order lands', 'Pick if: 1.6T ships', 'Pick if: a 1.6T order lands'): assert K.PICK_IF.search(t), t
    for t in ('Pick if: x', 'Pick if: a', 'Pick if:'): assert not K.PICK_IF.search(t), t


if __name__ == '__main__':
    pick_if_opens()
    stable_cases()
    main()
