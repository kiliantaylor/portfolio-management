#!/usr/bin/env python3
"""No check leaves a card stuck (card_pair.py). Kilian 2026-12-24: "blocking cards is the same class of error as not being allowed to
respond to me, there should be no case where you don't know why you can't finish a card". The hooks of hooks.json run as the app runs
them; a check's answer is put in its place where the project's model sets would be needed (valuation/test_option_check.py has those).
python3 plugins/thread-guard/hooks/test_card_out.py [part or way ...]"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

import audit_gate as A, card_pair as P, test_lockout as L, testwarm
from test_card_pair import CARD, CTX, T, card
from test_lockout import AUDITOR, POST, STANDIN, WAYS, ok
L.Thread.every = False

ALL = sorted({c.split()[-1] for k, m, c in L.EVERY if k == 'PreToolUse' and 'run.py' in c and any(m == '*' or re.fullmatch(m, t) for t in (POST, CARD, 'Bash', 'Agent'))})
OURS = ('audit_gate.py', 'card_pair.py')   # the review and the pair themselves; a broken pair is part 6
FROM = {'card_check': 'card_check.py', 'rec_guard': 'rec_guard.py', 'stop_check': 'stop_check.py', 'book_check': 'book_check.py'}


def answers(bodies, all_refuse=False):
    """The plugin in which each of these files, run as a hook, gives this answer; what other files load from it stays."""
    d = tempfile.mkdtemp() + '/thread-guard'; shutil.copytree(L.REAL, d)
    for f, body in bodies.items():
        p = f'{d}/hooks/{FROM.get(f, f)}'; s = open(p).read()
        open(p, 'w').write('if __name__ == "__main__":\n' + ''.join('    ' + l + '\n' for l in body.splitlines()) + '    import sys; sys.exit(0)\n' + s)
    if all_refuse: p = d + '/hooks/run.py'; r = open(p).read(); open(p, 'w').write(r.replace('ADVISORY = {', 'ADVISORY = {} and {'))   # notes refuse too
    return d


def says(reason, only=CARD):
    """A check that refuses this tool with this reason."""
    return ('import json, sys\nif json.load(sys.stdin).get("tool_name") == %r: print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": %r}}))' % (only, reason))


class Out(T):
    first = True

    def use(self, root): self.first = True; self.env = dict(self.env, CLAUDE_PLUGIN_ROOT=root); return self

    def run(self, ctx, *cards, gaps=None):
        """The pair command through the hooks on Bash, the pair as JSON on stdin: (refusals of the command, its printout)."""
        whole = json.dumps({'context': ctx, 'cards': list(cards), 'gaps': gaps or {}})
        cmd = f"python3 {self.env['CLAUDE_PLUGIN_ROOT']}/hooks/card_pair.py pair - <<'PAIR'\n{whole}\nPAIR"
        no = self.hooks('PreToolUse', 'Bash', {'command': cmd}, tool_use_id=f'b{time.time_ns()}') if self.first else []   # once for each thread: the checks of Bash say the same of the same command
        self.first = False
        if no: return no, ''
        p = testwarm.run([sys.executable, f"{self.env['CLAUDE_PLUGIN_ROOT']}/hooks/card_pair.py", 'pair', '-'], input=whole + '\n', capture_output=True, text=True, env=dict(self.env, CLAUDE_CODE_SESSION_ID=self.sid))
        return [], p.stdout + p.stderr


ids = lambda out: list(dict.fromkeys(re.findall(r'--gap "([^"]+)" "<why', out)))
new_context = lambda out, ctx: (re.findall(r'=== CONTEXT ===\n(.*?)\n=== END CONTEXT ===', out, re.S) or [ctx])[0]
prompt = lambda out: out[out.index('Audit key:'):] if 'Audit key:' in out else ''


def build(t, ctx, c, why='It could not be had today.'):
    """The pair with every gap its printout names told: (its context, the printout)."""
    no, out = t.run(ctx, c)
    if no: return ctx, 'THE COMMAND IS HELD: ' + ' '.join(no)
    told = {}
    while set(ids(out)) - set(told): told.update({i: why for i in ids(out)}); no, out = t.run(ctx, c, gaps=told)   # a told gap can bring up another
    return new_context(out, ctx), out


def go(t, ctx, c):
    """Context, then card: the refusals of both."""
    return t.say(ctx) or t.card(c)


PASS = 'No problems.\nAudit verdict: pass'


def part1(reviewer):
    # 1. every check refuses at once, side by side in all the ways a hook can and with no reason: the card still gets out
    ways, c = list(WAYS), card(); shift, how = reviewer == 'cannot run', 'in all ways'
    root = answers({f: WAYS[ways[(n + shift) % len(ways)]] for n, f in enumerate(ALL) if f not in OURS}, True)
    t = Out(f'all_{reviewer}'.replace(' ', '')).use(root); ctx, out = build(t, CTX, c)
    ok(prompt(out) and 'Not checked: ' in ctx, f'every check answers {how}: the pair is built, and tells it', out)
    if not prompt(out): return
    if reviewer == 'passes':
        t.n += 1; inp = {'description': 'Audit', 'prompt': prompt(out).strip(), 'subagent_type': AUDITOR}
        t.hooks('PostToolUse', 'Agent', inp, tool_use_id=f'{t.sid}_{t.n}', tool_response={'status': 'completed', 'agentId': 'a', 'content': [{'type': 'text', 'text': PASS}]})
    else:
        t.say(ctx)
        for kind in (AUDITOR, STANDIN):
            t.n += 1; t.hooks('PostToolUseFailure', 'Agent', {'description': 'Audit', 'prompt': prompt(out).strip(), 'subagent_type': kind, **({'model': 'sonnet'} if kind == STANDIN else {})}, tool_use_id=f'{t.sid}_{t.n}', error=L.GONE)
    no = go(t, ctx, c); ok(not no, f'EVERY CHECK ANSWERS {how.upper()}, the reviewer {reviewer}: the card gets out after its context', no)


TARGET, SET = '[target:Wait] option "Wait": its card line gives no research target (12m) with its % change.\n    Write it.', '[no-model-set] this card is in no model set, so nobody can say what a pick would book.\n    Put it there.'
CARDCHECK = 'CARD REFUSED (RULES 65, x):\n- ' + TARGET + '\nCARD REFUSED (OPTION CHECK, y):\n- '
OPTIONS = 'CARD REFUSED (OPTION CHECK, y):\n- '
CASE = 'FULL CASE (RULES 53, z). No override.\n- {}\nFix: write it.'


def part2():
    # 2. what is missing is told, each with the thread's reason
    c = card(); root = answers({'card_check': says(CARDCHECK + SET), 'rec_guard': says(CASE.format('no case is written for this question'))})
    t = Out('missing').use(root); no, out = t.run(CTX, c)
    ok(set(ids(out)) == {'target:Wait', 'no-model-set', 'full-case'} and 'NOT BUILT' in out and all(x in out for x in (FROM['card_check'], FROM['rec_guard'], 'TO CLEAR IT')), 'each refusal names its check, its id and what clears it', out)
    no, out = t.run(CTX, c, gaps={'target:Wait': 'No build.', 'full-case': 'Not written.'}); ok('NOT BUILT' in out and ids(out) == ['no-model-set'], 'one without a reason holds the pair', out)
    no, out = t.run(CTX, c, gaps={'nonsense': 'x', 'target:Wait': 'x', 'full-case': 'x', 'no-model-set': 'x'}); ok('NOT BUILT' in out and 'nonsense' in out, 'an id no check gave is refused', out)
    ctx, out = build(t, CTX, c); last = ctx.split('\n\n')[-1]
    ok(all(x in last for x in ('"Wait" has no research target (12m).', "This choice isn't saved there", 'no full written case that passed our review', 'no case is written for this question')), 'the context tells all three', ctx + out)
    if not prompt(out): return
    b = open(re.search(r'Audit brief: (\S+)', out)[1]).read(); ok('=== WHAT THE PAIR TELLS HIM IS NOT CHECKED ===' in b and 'this card is in no model set' in b, 'the reviewer sees the refusals themselves')
    t.review(prompt(out), PASS); no = go(t, ctx, c); ok(not no, 'and the card goes out', no)
    no = t.card(card(why='Another reason.')); ok(any('HELD BY ' + FROM['card_check'] + '. TO CLEAR IT' in x for x in no), 'a card no pair told of stays held, and says by what', no)
    # a corrected text keeps the paragraph
    t = Out('fixed').use(root); ctx, out = build(t, CTX, c); fixed = ctx.replace('It could not be had today', 'Nobody could size it'); whole = P.text({'context': fixed, 'cards': [c]})
    t.review(prompt(out), f'- "It could not be had today": not shown (never-send 1)\n=== CORRECTED TEXT ===\n{whole}\n=== END CORRECTED TEXT ===\nAudit verdict: fail')
    no, out = t.run(fixed, c); ok('PASSED' in out, 'a reviewer\'s corrected paragraph counts', out)
    no = go(t, fixed, c); ok(not no, '... and goes out', no)
    t = Out('closed').use(root); ctx, out = build(t, CTX, c); fixed = ctx
    t.use(answers({'rec_guard': says(CASE.format('no case is written for this question'))})); no, out = t.run(fixed, c)
    ok('NOT BUILT' in out and ids(out) == ['full-case'], 'the gap was closed since: the old paragraph no longer stands', out)
    no, out = t.run(fixed, c, gaps={'full-case': 'Not written.'}); last = new_context(out, '').split('\n\n')[-1]; ok('full written case' in last and 'research target' not in last and 'saved there' not in last, '... and he is told only what is still missing', out)
    t = Out('added').use(root); ctx, out = build(t, CTX, c); no, out = t.run(ctx, c, gaps={**{i: 'x' for i in ('target:Wait', 'no-model-set', 'full-case')}, 'app': 'the save | It is not sized'}); ok('The app refused this step: the save.' in new_context(out, ''), 'a gap added later is told', out)


def part3():
    # 3. a wrong figure never goes, whatever is told; beside a gap it isn't hidden
    c = card(); wrong = 'WRONG FIGURE: option "Wait": $90.00 is not what this option is sized at'
    t = Out('wrong').use(answers({'card_check': says(CARDCHECK + wrong)})); no, out = t.run(CTX, c, gaps={'target:Wait': 'No build.'})
    ok('NOT BUILT' in out and '$90.00' in out and 'take it out' in out and ids(out) == [], 'a wrong figure holds the pair with the gap told', out)
    KINDS = (('figure_check.py', 'UNSOURCED FIGURE (RULES 45): 7', P.FIGURE), (FROM['book_check'], 'The fills could not be read (RULES 32). x', P.FIGURE), ('wording_check.py', 'EXACT-WORD RULE (x)', P.WORD),
             (FROM['stop_check'], 'STOP (RULES 41; x', P.STEP), ('thread_guard.py', 'KILIAN IS WAITING (x', P.STEP), ('figure_check.py', 'no', P.GAP), (FROM['stop_check'], '', P.GAP), ('later_check.py', 'x', P.GAP))
    ok(all(P.sort(f, r)[0]['kind'] == k for f, r, k in KINDS), 'the kind is read from what a check says; an unlisted one is a gap')
    t = Out('unsourced').use(L.REAL); no, out = t.run(CTX + ' It adds 41.73% to it.', c); ok('NOT BUILT' in out and 'UNSOURCED FIGURE' in out, 'the real figure check still holds an unsourced figure', out)
    t.use(answers({'card_check': says(CARDCHECK + SET)})); no, out = t.run(CTX, c, gaps={'target:Wait': 'It adds 41.73%.', 'no-model-set': 'x'}); ok('NOT BUILT' in out and '41.73%' in out, '... in the thread\'s own words on a gap too', out)
    t = Out('stopped').use(answers({'stop_check': says('STOP (RULES 41; x): he ordered this work to stop', 'Bash')})); ok(t.run(CTX, c)[0], 'his order to stop holds the way out too')


def part4():
    # 4. what a check found is quoted; when our checks refuse its words, it is left out and that is said
    c = card()
    for name, found, quoted in (('plain words', 'the level falls at the turn of the year', True), ('a figure', 'it falls 41.73% there', False), ('a wording rule of the cards', 'the bull case fails', True), ('a figure in quotes', 'the reader said "it falls 41.73%"', False)):
        t = Out('finding_' + name.replace(' ', '')).use(answers({'card_check': says(OPTIONS + f'[refused:Wait] X: Wait: {found}\n    Drop it.')})); ctx, out = build(t, CTX, c)
        ok(prompt(out) and 'Our model checks refuse "Wait" as it stands.' in ctx and (found in ctx) == quoted and ("can't be quoted" in ctx) != quoted and '41.73' not in ctx, f'a finding with {name}: ' + ('quoted' if quoted else 'told without its words'), ctx + out)
    said = 'Revenue falls in one quarter with no source for it.'
    body = says(OPTIONS + f'[live-fails] X: seam: falls\n    X: the context message leaves out the known problem of the live figures. Put this sentence in the context message: "{said}"')
    t = Out('live').use(answers({'card_check': f'import os, sys\nif {said!r} in os.environ.get("CARD_CONTEXT", ""): sys.exit(0)\n' + body}))
    ctx, out = build(t, CTX, c); ok(prompt(out) and said in ctx, 'the set\'s own sentence on a failing live figure is put in by itself', out)
    bad = said.replace('one quarter', 'one quarter by 41.73%'); t = Out('livebad').use(answers({'card_check': body.replace(said, bad)}))
    no, out = t.run(CTX, c); ok('NOT BUILT' in out and '41.73%' in out, '... but not with a figure nobody can source', out)
    no, out = t.run(CTX, c, gaps={'live-fails': 'Its sentence has no source.'}); ctx = new_context(out, CTX); ok(prompt(out) and '41.73' not in ctx and 'already fail one of our checks' in ctx, '... then the check\'s own finding takes its place', out)
    two = says(OPTIONS + f'[live-fails] X: seam: falls\n    Put this sentence in the context message: "{said}"\n- [live-fails] X: cash: runs dry\n    Write a plain sentence for it.')
    t = Out('livetwo').use(answers({'card_check': two})); ctx, out = build(t, CTX, c); ok(prompt(out) and said in ctx and 'cash: runs dry' in ctx, 'two failing figures, one with a sentence: both told', ctx + out)
    t = Out('case').use(answers({'rec_guard': says(CASE.format('it.md: the audit failed this text'))})); ctx, out = build(t, CTX, c); ok('no full written case that passed our review' in ctx and ('the audit failed this text' in ctx or "can't be quoted" in ctx), 'a full case that failed is not told as missing', ctx + out)
    t = Out('app').use(L.REAL); no, out = t.run(CTX, c, gaps={'app': 'saving the sizing script'}); ok('needs both' in out, 'a step the app refused needs the call and what is lacking', out)
    no, out = t.run(CTX, c, gaps={'app': 'saving the sizing script | The options are not sized again'}); ok(prompt(out) and 'The app refused this step: saving the sizing script. The options are not sized again.' in out, '... and is told', out)


def part5():
    # 5. a gap that comes up after the context is out: held with its id, then told in a new short context
    c = card(); t = Out('late').use(L.REAL); t.ready(CTX, c); no = t.say(CTX); ok(not no, 'a context with nothing missing goes out as it is', no)
    t.use(answers({'card_check': says(OPTIONS + SET)})); no = t.card(c)
    ok(any('HELD BY ' + FROM['card_check'] in x and '--gap "no-model-set"' in x and 'new short context' in x for x in no), 'a new gap holds the card and names its id', no)
    ctx, out = build(t, 'The model set changed since the message above.', c); no = [out]
    if prompt(out): t.review(prompt(out), PASS); no = go(t, ctx, c)
    ok(not no, 'a new short context that tells it lets the card go', no)
    # one that only the sending shows (its dry run says nothing)
    t = Out('sending').use(answers({'book_check': 'import os, sys\nif os.environ.get("THREAD_GUARD_DRY"): sys.exit(0)\n' + says('odd')})); t.ready(CTX, c); no = t.say(CTX) or t.card(c)
    i = re.findall(r'--gap "([^"]+)"', ' '.join(no)); ok(bool(i), 'a refusal only the sending meets names its id', no)
    no, out = t.run('Again, with what was not checked.', c, gaps={i[0]: 'It gave no more.'}) if i else ([], ''); ok(prompt(out), '... which the pair command takes from the record', out)


def part7():
    # 7. what he reads of each gap: no internal words, nothing that denies a dry run told beside it, no error names
    gap = lambda i, says: P.opening({'id': i, 'says': says})
    found = {'other-options': 'the set card of AMAT that asks this question has other options than: Wait', 'set-card': 'AMAT: the set card has no pick', 'not-compared': 'the options could not be checked (KeyError: x)', 'checks-unfinished': 'the options could not be checked (Late: x)'}
    for i in P.OPENINGS:
        t = gap(i + (':Wait' if i in ('target', 'refused') else ''), found.get(i, 'a finding'))
        ok(not re.search(r"model set|set card|supervisor|KeyError|Late:|weren't compared with a", t), f'{i}: told in plain words', t)
    ok('Wait' in gap('other-options', found["other-options"]), 'the options the model lacks are still named')
    c = card(); t = Out('unfinished').use(answers({'card_check': says(OPTIONS + '[not-compared] the options could not be checked (KeyError: x)\n    Size it.')})); ctx, out = build(t, CTX, c)
    ok(prompt(out) and 'KeyError' not in ctx and 'failed before it could compare' in ctx, 'an error is told without its name', ctx + out)
    if prompt(out): ok('KeyError' in open(re.search(r'Audit brief: (\S+)', out)[1]).read(), '... and the reviewer still sees it')


def part6():
    # 6. nothing wrong: nothing added; only the pair command gets past a gap; a broken pair file changes no refusal
    c = card(); t = Out('clean').use(L.REAL); no, out = t.run(CTX, c); ok(prompt(out) and 'Not checked' not in out, 'a clean card goes as today', out)
    lone = lambda cmd: P.lone('Bash', {'command': cmd}); run = 'python3 /a/card_pair.py pair '
    ok(lone(run + 'c.md d.json --gap "x" "y z"') and not lone(run + 'c.md d.json; rm -rf /tmp/x') and not lone(run + 'c.md "$(rm x)"') and not lone(run + '"a\'" ; rm -r runs #\'') and not lone(run + '\\" ; rm x "') and not lone('python3 x;rm/card_pair.py pair a') and not lone(run + "# '\nrm -r x\n'") and lone(run + 'c.md d.json --gap "x" "Kilian\'s own"') and not lone(run + "- <<'P'\n{}\nP\nrm x") and not lone(run + "- <<'P'\n{}\nP\nrm x\nP"), 'only the pair command alone gets past a gap')
    root = answers({'book_check': says('no')}); open(f'{root}/hooks/{OURS[1]}', 'w').write('this is not python ('); t = Out('broken').use(root); ok(t.card(c), 'the pair file broken: the refusal stands')


if __name__ == '__main__':
    jobs = [(part1, r) for r in ('passes', 'cannot run')] + [(p,) for p in (part2, part3, part4, part5, part6, part7)]
    want = sys.argv[1:]
    with ThreadPoolExecutor(4) as ex:
        for f in [ex.submit(j[0], *j[1:]) for j in jobs if not want or any(w in (j[0].__name__, *j[1:]) for w in want)]: f.result()
    print('\ntest_card_out ' + ('ok' if not L.bad else 'FAILED: ' + '; '.join(L.bad))); sys.exit(bool(L.bad))
