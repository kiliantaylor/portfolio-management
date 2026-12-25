#!/usr/bin/env python3
"""card_pair.py: a card and its context go out together, and no ordinary answer waits for it. Every hook of hooks.json runs as the
harness runs it (test_lockout.py's Thread). python3 plugins/thread-guard/hooks/test_card_pair.py"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import json, os, re, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault('THREAD_GUARD_REVIEW_CHAT', '1')   # these tests drive the review with plain posts; live it reads none (test_chat_review.py)
import audit_gate as A, card_pair as P, helper_watch as W, test_lockout as L, testwarm
from test_lockout import AUDITOR, POST, Thread, age, bad, ok, tree
L.Thread.every = False

CARD, ASK = 'mcp__hearthbot__request_decision', 'mcp__hearthbot__ask_decision'
CTX = 'The thread that cleans old files is ready to start.\n\n**Start now**: it runs tonight.\n**Wait**: nothing changes until you say so.'
def card(q='1. Start the clean-up thread?', why='The files are backed up.', labels=('Start now', 'Wait')):
    return {'question': q, 'options': [{'label': l, 'consequence': f'{l}: the clean-up thread follows it.'} for l in labels], 'recommended': 0, 'reason': why, 'update_type': 'needs_you'}
OURS = 'CARD AND CONTEXT TOGETHER'
ours = lambda no: [x for x in no if OURS in x]
SLOW = {'THREAD_GUARD_REPLY_S': '3600'}   # on a busy machine a part takes over a minute, and then the check that he is answered within one refused its steps (12-24)


class T(Thread):
    def __init__(self, name):
        """A thread that has just answered him."""
        super().__init__(name)
        self.env.update(SLOW)
        import datetime as dt
        f = [f'{d}/{f}' for d, _, fs in os.walk(self.log) for f in fs if f == name + '.jsonl'][0]
        at = dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00', 'Z')
        with open(f, 'a') as h:
            h.write(json.dumps({'type': 'assistant', 'timestamp': at, 'message': {'content': [{'type': 'tool_use', 'id': 'first', 'name': POST, 'input': {'text': 'I am on it.'}}]}}) + '\n')
            h.write(json.dumps({'type': 'user', 'timestamp': at, 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'first', 'content': 'm'}]}}) + '\n')
        self.later()   # in the turn he wrote, a post that is no pair's context needs no review

    def pair(self, ctx, *cards, more=()):
        """The pair command as the thread runs it: its printout."""
        d = tempfile.mkdtemp(); open(d + '/c.md', 'w').write(ctx); fs = []
        for n, c in enumerate(cards): fs.append(f'{d}/{n}.json'); json.dump(c, open(fs[-1], 'w'))
        p = testwarm.run([sys.executable, self.env['CLAUDE_PLUGIN_ROOT'] + '/hooks/card_pair.py', 'pair', d + '/c.md', *fs, *more], capture_output=True, text=True, env=dict(self.env, CLAUDE_CODE_SESSION_ID=self.sid))
        return p.stdout + p.stderr

    def review(self, prompt, report):
        self.n += 1
        inp, k = {'description': 'Audit', 'prompt': prompt[prompt.index('Audit key:'):].strip(), 'subagent_type': AUDITOR}, {'tool_use_id': f'{self.sid}_{self.n}'}
        no = self.hooks('PreToolUse', 'Agent', inp, **k)
        if not no: self.hooks('PostToolUse', 'Agent', inp, **dict(k, tool_response={'status': 'completed', 'agentId': 'a', 'content': [{'type': 'text', 'text': report}]}))
        return no

    def say(self, text, **k): return self.call(POST, dict({'text': text, 'update_type': 'needs_you'}, **k), '{"message_id":"m"}')
    def card(self, c, tool=CARD): return self.call(tool, c, '{"message_id":"c"}')
    def bash(self): return self.call('Bash', {'command': 'ls /tmp'}, 'x')
    def writes(self):
        import datetime as dt
        at = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'); self.n += 1
        no = self.call('Bash', {'command': f"python3 {L.ROOT}/hooks/session_log.py wake <<'WAKE_END'\n<wake reason=\"mention\" current-time=\"{at}\">\n<message trigger=\"true\" from=\"human\" trust=\"principal\" author=\"Kilian\" id=\"cmsg_x{self.n}\" sent-at=\"{at}\">wait what</message>\n</wake>\nWAKE_END"}, 'Wake logged.')
        time.sleep(1.01 - time.time() % 1)   # his times have whole seconds: what follows is in a later one
        return no

    def ready(self, ctx, *cards, more=()):
        """A pair that passed its audit."""
        out = self.pair(ctx, *cards, more=more)
        return ([out] if 'Audit key:' not in out else self.review(out, 'No problems.\nAudit verdict: pass'))


def brief_of(prompt): return open(re.search(r'Audit brief: (\S+)', prompt)[1]).read()


def part1():
    # 1. Broadcom: the card and the context wait for each other
    t = T('both'); c = card()
    ok(ours(t.card(c)), 'a card with no pair is refused')
    out = t.pair(CTX, c); ok('Audit key:' in out, 'the pair is built with one prompt', out)
    b = brief_of(out) if 'Audit key:' in out else ''
    ok('=== A CARD AND ITS CONTEXT ===' in b and '--- CARD 1, SENT RIGHT AFTER THE TEXT ABOVE ---' in b and 'The files are backed up.' in b and '=== NO CARD WITH IT ===' not in b, 'its brief holds both texts and says what they are')
    ok(ours(t.say(CTX)), 'the context waits while the pair has not passed'); ok(ours(t.card(c)), '... and so does the card')
    ok(not t.review(out, 'No problems.\nAudit verdict: pass'), 'one audit')
    ok(ours(t.card(c)), 'the card does not go before its context')
    ok(ours(t.say(CTX, last_message=True)), 'a context that would end the turn is refused')
    no = t.say(CTX[:CTX.index('**Wait')]); ok(no, 'a piece of the context does not pass', no)
    no = t.say(CTX); ok(not no, 'the context goes out', no)
    ok(ours(t.bash()), 'then a command waits'); ok(ours(t.say('Something else.')), '... and any other post')
    ok(ours(t.hooks('Stop', '', {})), '... and the end of the turn'); ok(not t.hooks('Stop', '', {}, stop_hook_active=True), '... once')
    no = ours(t.call('mcp__hearthbot__update_progress_checklist', {'text': 'Clean up\n\n✱ Ask'}, 'ok')); ok(not no, '... a checklist does not', no)
    no = t.card(c); ok(not no, 'the card goes out with no audit of its own', no)
    ok(not ours(t.bash()) and not ours(t.hooks('Stop', '', {})) and not ours(t.say('Something else.')), 'then everything is free')


def part2():
    # 2. AT&T: one of the two had a fault; the corrected pair goes out with no second audit
    t = T('fault'); c = card(why='It was tested on 7 names.'); fixed = card(why='It was tested.')
    out = t.pair(CTX, c)
    whole = P.text({'context': CTX, 'cards': [fixed]})
    t.review(out, f'- "7 names": nothing shows it (never-send 1)\n=== CORRECTED TEXT ===\n{whole}\n=== END CORRECTED TEXT ===\nAudit verdict: fail')
    ok(ours(t.say(CTX)), 'a failed pair does not pass its context'); out = t.pair(CTX, fixed)
    ok('PASSED' in out, 'the corrected pair counts as passed', out)
    no = t.say(CTX); ok(not no, '... its context goes out', no); no = t.card(fixed); ok(not no, '... and its card', no)
    no = t.say('Something else.'); ok(no and 'was rejected since' not in ' '.join(no) and 'an earlier post here was rejected' not in ' '.join(no), 'the rejection is settled once the card is out', no)


def part3():
    # 3. a context failed alone for having no card, then paired as it is
    for wrong, name in ((False, 'only the missing card'), (True, 'a wrong figure too')):
        t = T('lone' + str(int(wrong))); c = card()
        first = ' '.join(t.say(CTX)); m = re.search(r'=== AGENT PROMPT ===\n(.*?)\n=== END', first, re.S)[1]
        f = re.search(r'Audit brief: (\S+)', m)[1]
        for _ in range(300):
            if os.path.exists(f): break
            time.sleep(.1)
        ok('=== NO CARD WITH IT ===' in open(f).read(), 'the brief of a lone message asks whether a card should come with it') if not wrong else None
        t.review(m, '- "Start now": no card came with it (never-send 14)\n=== CORRECTED TEXT ===\nFINISH FIRST: run card_pair.py pair\n=== END CORRECTED TEXT ===\nAudit verdict: fail')
        k = A.key(CTX); out = t.pair(CTX, c)
        ok(k in brief_of(out), 'the pair\'s brief carries that rejection') if not wrong else None
        t.review(out, ('' if wrong else f'Open rejection {k}: answered\n') + 'Audit verdict: pass')
        no = t.say(CTX); ok(bool(no) == wrong, f'failed alone for {name}: ' + ('the same context stays held' if wrong else 'the same context goes out in its pair'), no)
        if not wrong: no = t.card(c); ok(not no, '... and its card', no)


def part4():
    # 4. a context that another check refuses does not let its card go
    t = T('held'); c = card(); t.ready(CTX, c)
    was = t.env; t.env = dict(was, CLAUDE_PLUGIN_ROOT=tree(L.WAYS['deny'], ['stop_check.py'])); ok(t.say(CTX), 'another check refuses the context'); t.env = was
    ok(ours(t.card(c)), '... its card is refused too')


def part5():
    # 5. the card must change after its context went out
    t = T('changed'); a, b2 = card(), card('2. Keep the logs?', labels=('Keep', 'Drop'))
    EARLY = 'Another matter is ready.'; no = t.ready(EARLY, card('3. Rename it?')); ok(not no, 'a pair built before', no); t.ready(CTX, a, b2)
    ok(not t.say(CTX), 'one context, two cards'); new = card(why='The files are backed up twice.')
    ok(ours(t.card(new)), 'a card with another reason is not the one in the pair')
    ok(not ours(t.bash()), '... that try frees the tools'); ok(ours(t.say('Something else.')) and ours(t.hooks('Stop', '', {})), '... but not a post or the end of the turn')
    ok('already with him' in t.pair(CTX, new, b2), 'the old context takes no other card')
    SHORT = 'The first card changed: the files are now backed up twice.'
    ok(ours(t.say(EARLY)), 'the pair built before does not go past the cards owed')
    out = t.pair(SHORT, new); ok('--replaces 1:' in out and '--replaces 2:' in out, 'a new pair accounts for every card still owed', out)
    out = t.pair(SHORT, new, more=('--replaces', '1:1')); ok('--replaces 2:' in out and '--replaces 1:' not in out, '... one is not enough', out)
    out = t.pair(SHORT, b2, more=('--replaces', '1:1')); ok('--replaces 1:' in out, '... a carried-over card replaces none', out)
    out = t.pair(SHORT, new, more=('--replaces', '1:1', '--replaces', '2:1')); ok('NOT BUILT' in out, '... one new card replaces one', out)
    no = t.ready(SHORT, new, b2, more=('--replaces', '1:1')); ok(not no, '... each in it or replaced', no)
    no = t.say(SHORT); ok(not no, 'its short context goes out while a card is owed', no)
    why = ' '.join(t.hooks('Stop', '', {})); key = lambda c: 'entry ' + A.key(A.text_of(CARD, c))[:6]; ok(key(new) in why and key(b2) in why and key(a) not in why and why.count('entry ') == 2, 'the new card is owed at the end of the turn, the one it replaces is not', why)
    ok(ours(t.card(a)), 'the replaced card no longer goes'); no = t.card(new); ok(not no, 'the new card goes', no)
    ok(ours(t.say('Something else.')), 'the second is still owed'); no = t.card(b2); ok(not no, '... and goes', no); ok(not ours(t.bash()), 'nothing is owed any more')


def part6():
    # 6. he writes, or 5 minutes go by
    t = T('writes'); c = card(); t.ready(CTX, c); t.say(CTX); ok(not t.writes(), 'he writes')
    no = ours(t.say('Here is your answer.')); ok(not no, 'an answer to him is not held by this', no)
    owes = lambda: any('KILIAN IS OWED' in x for x in t.hooks('Stop', '', {}))
    ok(owes(), '... but the card is still owed at the end of the turn')
    ok(ours(t.card(c)), 'the card waits for its pair to be run again'); ok('PASSED' in t.pair(CTX, c), '... which needs no audit'); no = ours(t.card(c)); ok(not no, '... and it goes', no); ok(not owes(), '... and then nothing is owed')
    t = T('late'); c = card(); t.ready(CTX, c); t.say(CTX); age(t, 310); no = ours(t.bash()); ok(not no, 'after 5 minutes nothing is held', no); ok(owes(), '... but the card is still owed at the end of the turn')


def part7():
    # 7. the project chat's card tool; ordinary answers; a broken file
    t = T('chat'); c = card(); ok(ours(t.card(c, ASK)), 'the project chat: a card with no pair is refused'); t.ready(CTX, c); t.say(CTX); ok(ours(t.bash()), '... the card is owed'); no = t.card(c, ASK); ok(not no, '... and goes', no)
    for text, name in (('The cap was my own pick.', 'no options'), (CTX, 'two option lines')):
        t = T('plain' + str(len(name))); no = ours(t.say(text)); ok(not no, f'an ordinary answer with {name} is not held by this', no)
    t = T('replay'); t.say('x'); lg = [f'{d}/{f}' for d, _, fs in os.walk(t.log) for f in fs if f == t.sid + '.jsonl'][0]
    ok('NO CARD WITH IT' not in A.brief('Hello there.', log=lg, digest=os.devnull, asks=''), 'the brief of a saved case is unchanged')
    t = T('broken'); t.env['CLAUDE_PLUGIN_ROOT'] = tree('this is not python (', ['card_pair.py']); no = t.card(card()); ok(no and 'AGENT PROMPT' in ' '.join(no) and not ours(no), 'card_pair.py is broken: a card needs its own audit, as before', no)
    no = t.bash(); ok(not no, '... and nothing else is held', no)


def part8():
    # 8. no note on a card that puts a draft live
    import kilian_log as K
    val = lambda labels: K.render_note({'question': "Put Broadcom's rebuilt draft live?", 'options': [{'label': l, 'consequence': 'research target (12m) would be $1.00 (+1%)'} for l in labels]})
    ok(val(['Put the draft live', 'Keep the live model']) is None, 'a go-live card gets no note about a set card')
    if os.path.isdir('/mnt/project-files/valuation'): ok(val(['Cut it by half', 'Leave it']), 'a card with a set\'s options still does')



def part9():
    # 9. he waits and the card is not ready: he hears that a choice is coming, and the pair then settles it
    t = Thread('waits', 0); t.env.update(SLOW); t.pair, t.review, t.ready = (lambda *a, **k: T.pair(t, *a, **k)), (lambda *a: T.review(t, *a)), None
    time.sleep(1.01 - time.time() % 1)   # his first message has a whole second: a card sent within it reads as sent before he wrote, and this part failed 5 of 7 runs
    c = card('1. Start the clean-up thread?'); no = ' '.join(t.call(CARD, c, 'x')); m = re.search(r'=== GOES OUT AS IT STANDS ===\n(.*?)\n=== END ===', no, re.S); k = re.search(r'Entry ([0-9a-f]{6}): open', no)
    ok(m and k and OURS in no, 'he waits: a card with no pair is refused, and the refusal hands over words for now', no)
    no = T.say(t, m[1]) if m else ['']; ok(not no, '... they go out', no)
    ok(any('KILIAN IS OWED' in x for x in t.hooks('Stop', '', {})), '... and the card is owed')
    c2 = card('1. Start the clean-up thread now?'); out = t.pair(CTX, c2); ok(f'Entry {k[1]}' in brief_of(out), "the pair's brief shows it", out)
    t.review(out, f'Owed choice settled: {k[1]}\nAudit verdict: pass'); no = T.say(t, CTX) + T.card(t, c2); ok(not no, 'context and card go out', no)
    ok(not t.hooks('Stop', '', {}), '... and nothing is owed any more', t.hooks('Stop', '', {}))
    # the context of a pair is a choice whatever words it uses, and his next message does not make the thread forget its card
    t = Thread('short', 0); t.env.update(SLOW); t.pair, t.review = (lambda *a, **k: T.pair(t, *a, **k)), (lambda *a: T.review(t, *a)); c = card(); out = t.pair(CTX, c)
    due = lambda: any('Start the clean-up' in x for x in t.hooks('Stop', '', {}))
    no = T.say(t, CTX); m = re.search(r'=== GOES OUT AS IT STANDS ===\n(.*?)\n=== END ===', ' '.join(no), re.S); ok(m and 'A choice for you' in m[1], "he waits: a pair's context with neither \"Pick if:\" nor \"Recommended:\" hands over the coming words", no)
    no = T.say(t, m[1]) if m else ['']; ok(not no, '... they go out', no)
    t.review(out, 'Audit verdict: pass'); no = T.say(t, CTX); ok(not no, 'the pair passed: the context goes', no); T.writes(t); ok(due(), '... he writes before the card: it is still owed')
    ok('PASSED' in t.pair(CTX, c), '... it needs no new audit'); no = T.card(t, c); ok(not no, '... it goes', no); ok(not due(), '... and is not owed any more')


def part10():
    # 10. a card changes after he wrote: the old one is accounted for, and running the pair again forgets nothing
    t = T('changed'); a = card(); b = card(why='The files are backed up twice.'); SHORT = 'The first card changed: the files are now backed up twice.'
    key = lambda c: 'entry ' + A.key(A.text_of(CARD, c))[:6]; why = lambda: ' '.join(x for x in t.hooks('Stop', '', {}) if 'KILIAN IS OWED' in x)
    old = 'A pair built before.\n\n**Keep**: a.\n**Drop**: b.'; no = t.ready(old, card('3. Keep the index?', labels=('Keep', 'Drop'))); ok(not no, 'another pair is ready', no)
    t.ready(CTX, a); t.say(CTX); t.writes(); ok(key(a) in why(), 'he writes before the card')
    ok('still owed to him' in ' '.join(t.say(old)), 'a pair built before does not go past that card, though he wrote')
    out = t.pair(SHORT, b); ok('--replaces 1:' in out, 'a changed card says which one it replaces, though he wrote', out)
    no = t.ready(SHORT, b, more=('--replaces', '1:1')) + t.say(SHORT); ok(not no, '... its short context goes', no)
    ok(key(b) in why() and key(a) not in why(), '... the new card is owed, not the old one', why())
    t.writes(); ok('PASSED' in t.pair(SHORT, b), '... he writes, and the pair is run again')
    ok(key(b) in why() and key(a) not in why(), '... which does not bring the old card back', why()); ok(ours(t.card(a)), '... nor lets it go')
    t.pair(CTX, a); ok(ours(t.card(a)), '... not even with its own pair run again')
    no = t.card(b); ok(not no, '... and the new card goes', no); ok(not why(), '... then nothing is owed', why())
    BACK = 'The first version was right after all.'; no = t.ready(BACK, a) + t.say(BACK) + t.card(a); ok(not no, 'a later pair may bring the first card back', no); ok(not why(), '... and nothing is owed', why())


def part11():
    # 11. nobody can review: the pair goes out as it is
    def fails(t, prompt):
        t.n += 1; inp, k = {'description': 'Audit', 'prompt': prompt[prompt.index('Audit key:'):].strip(), 'subagent_type': AUDITOR}, {'tool_use_id': f'{t.sid}_{t.n}'}
        return t.hooks('PreToolUse', 'Agent', inp, **k) or t.hooks('PostToolUseFailure', 'Agent', inp, **dict(k, error='API Error: 529 overloaded_error'))
    t = T('down'); c = card(); out = t.pair(CTX, c)
    ok(ours(t.say(CTX)), 'no audit has failed to run: the context does not go out unreviewed'); no = fails(t, out); ok(not no, 'the reviewer is down', no)
    ok('COULD NOT RUN' in t.pair(CTX, c), 'then the pair command says how the context goes out'); ok(ours(t.card(c)), '... the card still waits for its context')
    ok(ours(t.say(CTX, last_message=True)), '... which may not end the turn'); no = t.say(CTX); ok(not no, '... the context goes out', no)
    ok(ours(t.bash()), '... its card is next'); no = t.card(c); ok(not no, '... and goes', no); ok(not any('KILIAN IS OWED' in x for x in t.hooks('Stop', '', {})), '... then nothing is owed')
    # 2026-12-23: the auditor could not be loaded and a check of ours stopped its stand-in
    def dead(t, prompt, kind, why):
        if kind == A.STANDIN:   # with its answerer beside it, as a thread has to start it; without one the hook looks for it for 3 seconds
            t.n += 1; t.hooks('PreToolUse', 'Agent', {'description': 'Answer Kilian meanwhile', 'subagent_type': 'thread-guard:answerer', 'prompt': W.COPY_PROMPT.format(me=t.env['CLAUDE_PLUGIN_ROOT'] + '/hooks/answer_copy.py')}, tool_use_id=f'{t.sid}_{t.n}')
        t.n += 1; k = {'tool_use_id': f'{t.sid}_{t.n}'}; inp = {'description': 'Audit', 'prompt': prompt[prompt.index('Audit key:'):].strip(), 'subagent_type': kind, **({'model': 'sonnet'} if kind == A.STANDIN else {})}
        t.hooks('PreToolUse', 'Agent', inp, **k); t.hooks('PostToolUseFailure', 'Agent', inp, **dict(k, error=why))
    t = T('unloaded'); out = t.pair(CTX, c); LOST, STOP = f"Agent type '{AUDITOR}' could not be loaded from its plugin.", 'PreToolUse:Agent hook error: some check'
    dead(t, out, AUDITOR, LOST); ok(ours(t.say(CTX)), 'one auditor could not be loaded: its stand-in has to be tried'); dead(t, out, A.STANDIN, STOP)
    no = t.say(CTX); ok(not no, '... a check stopped the stand-in after the context was held: it goes out', no); no = t.card(c); ok(not no, '... and so does its card', no)
    t = T('early'); out = t.pair(CTX, c); dead(t, out, AUDITOR, LOST); dead(t, out, A.STANDIN, STOP); ok(ours(t.say(CTX)), 'a stop before anything of the pair was held counts for nothing')
    dead(t, out, A.STANDIN, STOP); no = t.say(CTX); ok(not no, '... tried once more after that, it does', no)
    t = T('crash'); d = tempfile.mkdtemp(); open(d + '/c.md', 'w').write(CTX); json.dump(c, open(d + '/0.json', 'w')); H = t.env['CLAUDE_PLUGIN_ROOT'] + '/hooks'
    p = subprocess.run([sys.executable, '-c', f"import sys; sys.path.insert(0, {H!r})\nimport audit_gate as A, card_pair as P\ndef no(*a, **k): raise ValueError('x')\nA.brief = no; sys.exit(P.main(['pair', {d + '/c.md'!r}, {d + '/0.json'!r}]))"], capture_output=True, text=True, env=dict(t.env, CLAUDE_CODE_SESSION_ID=t.sid))
    ok('could not be built' in p.stdout, 'the brief of a pair cannot be built', p.stdout + p.stderr); no = t.say(CTX) + t.card(c); ok(not no, '... context and card go out all the same', no)
    t = T('chat'); no = t.ready(CTX, c) + t.say(CTX) + t.card(c, ASK); ok(not no, "the project chat's card tool", no); ok(not any('KILIAN IS OWED' in x for x in t.hooks('Stop', '', {})), '... settles it too')

if __name__ == '__main__':
    with ThreadPoolExecutor(4) as ex:
        for f in [ex.submit(p) for p in (part1, part2, part3, part4, part5, part6, part7, part8, part9, part10, part11)]: f.result()   # each part has its own threads and files
    print(f'FAILED: {len(bad)}' if bad else 'test_card_pair ok')
    sys.exit(1 if bad else 0)
