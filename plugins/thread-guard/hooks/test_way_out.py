#!/usr/bin/env python3
"""way_out.py: what it holds back, when it opens and how it says so. That a reply always gets out is test_lockout.py's; this file
runs only as it stands in the version it tests, so what Kilian wants changed here can be changed.
python3 plugins/thread-guard/hooks/test_way_out.py"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import datetime as dt, json, os, re, sys, tempfile, time

os.environ.setdefault('THREAD_GUARD_REVIEW_CHAT', '1')   # these tests drive the review with plain posts; live it reads none (test_chat_review.py)
import test_lockout as L
from test_lockout import ANSWER, AUDITOR, GONE, POST, STANDIN, WAYS, Thread, age, bad, finds_him, ok, send, tree
L.Thread.every = False

sys.path.insert(0, L.REAL + '/hooks'); import way_out as W
OLD = ('Not reviewed yet. ', 'Not reviewed yet, and a reviewer rejected an earlier draft here. ', 'Not reviewed, the reviewer is down: ', 'Not reviewed, the reviewer is down, and an earlier post here was rejected and is still open: ')   # what he told us to stop
FIGURE = 'The cap was 1%, my own pick.'
DRAFT, WRONG = 'The cap was 7%, my own pick. I tested two others.', '- "The cap was 7%": it was another one (never-send 1)\n'
CARD, CONTEXT = W.CARD, '**Raise it**: demand holds. Pick if: you trust the order book.'
READY = re.compile(r'=== GOES OUT AS IT STANDS ===\n(.*?)\n=== END ===', re.S)
ready = lambda no: (READY.findall(' '.join(no)) or [''])[0]
def words(t, text):
    """Send it; when it is held, send what the refusal hands over. The refusals of the last call."""
    no = send(t, text)
    return send(t, ready(no) or text) if no else no


card = lambda t, q, *labels: t.call(CARD, {'question': q, 'options': [{'label': l, 'consequence': 'research target (12m) $200 (+3%)'} for l in labels or ('Yes', 'No')], 'recommended': 0, 'reason': 'r'}, '{"message_id":"m"}')
end = lambda t, tool=W.ENDS[0]: t.hooks('PreToolUse', tool, {'resolved': True} if tool == W.ENDS[1] else {}, tool_use_id=f'e{time.time_ns()}')


def stop(t):
    no = t.hooks('Stop', '', {})
    return [x for x in no if 'KILIAN IS OWED' in x], [x for x in t.hooks('Stop', '', {}, stop_hook_active=True) if 'KILIAN IS OWED' in x]


def wrote(t, i, s=0, text='hello??', turn=True):
    """He writes. turn: that turn ends with nothing sent, and what follows is in the next one."""
    age(t, 1.1)   # a wake's time has whole seconds: this one is after the last reply
    at = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=s)).strftime('%Y-%m-%dT%H:%M:%SZ')
    t.call('Bash', {'command': f"""python3 {L.REAL}/hooks/session_log.py wake <<'WAKE_END'\n<wake reason="mention" current-time="{at}">\n<message trigger="true" from="human" trust="principal" author="Kilian" id="{i}" sent-at="{at}">{text}</message>\n</wake>\nWAKE_END"""}, 'Wake logged.')
    if turn: t.later()


def record(t): return [f'{d}/{f}' for d, _, fs in os.walk(t.log) for f in fs if f == t.sid + '.jsonl'][0]



# 1. he waits: what the refusal hands over goes out in the very next call, whatever the reply holds and whatever the checks answer
def part1():
    REPLIES = {'words': ANSWER, 'a figure': FIGURE, 'dollars': 'It is worth $5,000.10, or $1.2bn at 12x.', 'number words': 'You hold twenty-five shares, a dozen more than in June 2026.',
               'a fraction': 'It fell by ½, a third in Q2.', 'a list': 'Your positions:\n- NVDA: 11\n- AVGO: 3', 'a table': '| name | shares |\n|---|---|\n| Nvidia | 11 |',
               'a date': 'I sold it on Dec 11, 2026 at 3:05 PM for $7.', 'a name': 'The S&P 500 rose 3% and the 10-K is out.'}
    for what, text in REPLIES.items():
        t = Thread('now_' + str(len(text)), 0).later(); no = send(t, text); h = ready(no)
        ok(no and h and not h.startswith('Not reviewed') and not W.numbers(h), f'{what}: refused, and the refusal hands over a text with no figure', no)
        no = send(t, h); ok(not no, f'... which goes out in the next call: {h[:70]!r}', no)
    ok('Dec 11, 2026 at 3:05 PM' in W.blank(REPLIES['a date']) and 'S&P 500' in W.blank(REPLIES['a name']) and '10-K' in W.blank(REPLIES['a name']), 'dates, times and names stay')
    ok(W.blank('It is $5,000.10, or 3%.') == f'It is {W.HELD}, or {W.HELD}.', 'the sentence around a figure stays', W.blank('It is $5,000.10, or 3%.'))
    for text in ('1 2 3', '٣ shares', '5-6%', 'Q3', 'x²', '1,000,000.', 'May 5 5 5', '5%5%', '$ 5', 'half a half'): ok(not W.numbers(W.blank(text)), f'no figure is left of {text!r}', W.blank(text))
    t = Thread('first', 0).later(); no = send(t, ANSWER); ok(ready(no) == ANSWER and not send(t, ANSWER), 'he waits: words with no figure are handed over as they are, and go on the second try', no)
    for what, body in WAYS.items():
        L.ROOT = tree(body); t = Thread('w' + str(len(what)), 0); no = send(t, FIGURE)
        if what == 'a stopped turn': ok(not no, 'no check can stop the turn', no); continue
        h = ready(no); ok(no and h, f'every check answers {what}: the reply is held and the refusal hands over its words', no)
        no = send(t, h); ok(not no, f'EVERY CHECK ANSWERS {what.upper()}: they go out in the next call', no)
    for f in ('way_out.py', 'audit_gate.py', 'thread_guard.py'):
        L.ROOT = tree('this is not python (', [f]); open(f'{L.ROOT}/hooks/stop_check.py', 'w').write(WAYS['deny'])
        t = Thread('broken_' + f[:3], 0).later(); ok(send(t, ANSWER), f'{f} is broken: a refusal still refuses'); no = send(t, ANSWER); ok(not no, f'{f} is broken and a check refuses: the reply goes out in the next call', no)
        ok(all([send(t, x) for x in (FIGURE, FIGURE, "You've got sixteen Nvidia.", "You've got sixteen Nvidia.")]), '... and no number with it')
    L.ROOT = L.REAL


# 2. no review starts before he has had something; then it runs, and the reviewed answer goes out
def part2():
    for age_s in (5, 70):
        t = Thread(f'order{age_s}', age_s / 60).later()
        no = t.audit(ANSWER, AUDITOR, 'x'); ok(any('REPLY FIRST' in x for x in no), f'his message is {age_s} s old and nothing went out: no review starts', no)
        words(t, 'I am checking it.'); no = t.audit(ANSWER, AUDITOR, 'No problems.\nAudit verdict: pass'); ok(not no, '... after the first words it does', no)
        no = send(t, ANSWER); ok(not no, '... and the reviewed answer goes out', no)
    t = Thread('list', 0).later(); t.call('mcp__hearthbot__update_progress_checklist', {'text': 'Work\n\n✱ Checking'}, 'Status updated.')
    ok(t.audit(ANSWER, AUDITOR, 'x') and not words(t, ANSWER), 'a checklist change is no reply: no review starts, and the reply still goes at once')
    t = Thread('all_at_once', 0).later(); words(t, 'I am checking it.')
    ok(finds_him(t), 'he writes again while a helper runs, and that helper has to stop')
    no = t.audit('The cap came from a published study.', AUDITOR, 'x'); ok(no, '... and no review starts before he has had something again')
    no = words(t, ANSWER); ok(not no, '... which goes out at once', no)


# 3. after the first words a reply takes its review; when that gives no verdict or cannot start, it goes out at once
def part3():
    t = Thread('second', 0).later(); words(t, 'I am checking it.')
    no = words(t, ANSWER); ok(no, 'a second reply does not go at once: sending it twice is no way round the review')
    t.audit(ANSWER, AUDITOR, GONE, error=True); no = send(t, ANSWER); ok(not no, '... it does once its review could not start', no)
    t = Thread('nothing', 0).later(); words(t, 'I am checking it.'); t.audit(FIGURE, STANDIN, 'Not finished. No verdict.'); h = ready(send(t, FIGURE)); no = send(t, h)
    ok(not no and W.HELD in h, '... or ended with no verdict, figures replaced', no)
    wrote(t, 'cmsg_7'); no = words(t, 'Another answer in words.'); ok(not no, 'he writes again: at once again', no)
    t = Thread('fine', 0).later(); words(t, 'I am checking it.'); t.audit(ANSWER, AUDITOR, '- "tested": wrong\nAudit verdict: fail'); no = words(t, 'It was a pick.'); ok(no, 'a review that gave its verdict opens nothing at once')
    t = Thread('quiet', 0).later(); words(t, 'I am checking it.'); send(t, ANSWER); age(t, 310); no = send(t, ANSWER); ok(not no, 'a reply some other check holds goes out after 5 minutes, as before', no)


# 4. a rejected draft never goes out, word for word or with its figures replaced
def part4():
    fix = 'The cap was my own pick. I tested two others.'
    for tail in (f'=== CORRECTED TEXT ===\n{fix}\n=== END CORRECTED TEXT ===\n', ''):
        t = Thread('failed_' + str(len(tail)), 0).later(); words(t, 'I am checking it.'); t.audit(DRAFT, AUDITOR, WRONG + tail + 'Audit verdict: fail'); wrote(t, 'cmsg_8')
        ok(all([send(t, x) for x in (DRAFT, DRAFT, W.blank(DRAFT), W.blank(DRAFT))]), 'the rejected draft stays held however often it is sent, with and without its figures')
        no = send(t, 'I picked the cap myself.'); ok(ready(no) == 'I picked the cap myself.' and 'rejected an earlier draft here' in ' '.join(no), '... another reply is handed over plain, and the rejection is told to the thread', no)
        h = ready(send(t, DRAFT)); ok(h == W.SORRY, '... for the draft itself, words that say it is being corrected', h)
        no = send(t, h); ok(not no, '... and they go out', no)
        if tail: no = send(t, fix); ok(not no, '... then the corrected text', no)
    for rules, want in (('(never-send 11)', True), ('(never-send 2 and 14)', True), ('', True), ('(never-send 8 and 14)', False)):
        t = Thread('rule' + str(len(rules)), 0).later(); words(t, 'I am checking it.'); t.audit('No price was ever reported.', AUDITOR, f'- "No price was ever reported": as it says {rules}\nAudit verdict: fail'); wrote(t, 'cmsg_8')
        no = send(t, 'I am looking for a price.'); ok(('rejected an earlier draft here' in ' '.join(no)) == want, f'a problem under {rules or "no rule"} {"is" if want else "is not"} told as a rejection', no)


# 5. an answer needs no review and owes no repeat (Kilian 2026-12-24: "you're reviewing too much shit just give me an answer if you're
# confident you're not lying"; "you have rewritten this message 3 times to give me the same information")
def part5():
    t = Thread('answer', 0)
    for what, text in (('a first line', 'I am checking it.'), ('the answer', ANSWER), ('one with a figure', FIGURE), ('a list with bold names', '**Nvidia**: up.\n**Broadcom**: flat.')):
        no = send(t, text); ok(not no, f'in the turn he wrote, {what} goes on the first try', no)
    no = t.call('mcp__hearthbot__edit_message', {'message_id': 'm', 'text': ANSWER + ' None.'}, 'ok'); ok(not no, '... an edit too', no)
    ok(not any(stop(t)) and not end(t) and not end(t, W.ENDS[1]), '... and nothing more is owed', (stop(t), end(t)))
    for what, text in (('that sets out options', CONTEXT), ('that recommends one', 'Two ways.\nRecommended: raise it.'), ('that is a full case', '**Full case: Raise it**\nBecause.')):
        no = send(t, text); ok(any('PRE-SEND AUDIT' in x for x in no), f'a message {what} is reviewed', no)
    no = send(t, 'The fair value is unknown.'); ok(any('EXACT-WORD' in x and 'Correct only what this refusal names' in x for x in no) and 'still owed' not in ' '.join(no), 'another check still refuses an answer, and says to change only what it names', no)
    no = card(t, '1. Raise it?'); ok(no, 'a card is held', no)
    t = Thread('turns', 0); send(t, 'On it.'); t.later(); no = send(t, 'The study is done.'); ok(any('PRE-SEND AUDIT' in x for x in no), 'a later turn he did not start: a post is reviewed', no)
    wrote(t, 'cmsg_6', turn=False); no = send(t, 'The study is done.'); ok(not no, '... until he writes in it', no)
    t.later(); wrote(t, 'cmsg_6', turn=False); no = send(t, 'It ran.'); ok(any('PRE-SEND AUDIT' in x for x in no), '... and his old message shown again in the next turn is no new one', no)
    t = Thread('handed', 0).later(); words(t, ANSWER); ok(not any(stop(t)) and not end(t) and not end(t, W.ENDS[1]), 'a reply that was handed over owes no reviewed repeat', (stop(t), end(t)))
    t = Thread('false', 0).later(); words(t, 'I am checking it.'); t.audit(DRAFT, AUDITOR, WRONG + 'Audit verdict: fail'); wrote(t, 'cmsg_9', turn=False)
    ok(all([send(t, x) for x in (DRAFT, DRAFT, W.blank(DRAFT))]), 'a draft a reviewer failed stays held in an answer, sent again and with its figures blanked')
    for m in OLD:
        t = Thread('line' + str(len(m)), 0); no = send(t, m + ANSWER); ok(any('NO LINE ABOUT REVIEWS' in x for x in no) and ready(no) == ANSWER and not send(t, ANSWER), f'{m!r} never reaches him: refused, and the same without it goes out', no)
    no = send(t, 'You asked about "Not reviewed yet": it came from our own check.'); ok(not no, '... an answer that quotes it does', no)


# 5b. an answer is known for one however his message was logged, and also when the thread wrote before it logged him (2026-12-24)
def part5b():
    at = lambda: dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    his = lambda i: f'<wake reason="mention" current-time="{at()}">\n<message trigger="true" from="human" trust="principal" author="Kilian" id="{i}" sent-at="{at()}">why?</message>\n</wake>'
    SL = L.REAL + '/hooks/session_log.py'

    def shell(t, cmd):
        """The command runs for real between its hooks, as in a thread."""
        import subprocess
        t.n += 1; k = {'tool_use_id': f'{t.sid}_{t.n}'}; t.hooks('PreToolUse', 'Bash', {'command': cmd}, **k)
        out = subprocess.run(['bash', '-c', cmd], capture_output=True, text=True, env=dict(t.env, CLAUDE_CODE_SESSION_ID=t.sid)).stdout
        t.hooks('PostToolUse', 'Bash', {'command': cmd}, tool_response={'stdout': out, 'stderr': ''}, **k); return out
    SHAPES = {'plain': "python3 {0} wake <<'WAKE_END'\n{1}\nWAKE_END", 'a pipe after it': "python3 {0} wake <<'WAKE_END' | tail -3 | cut -c1-200\n{1}\nWAKE_END", 'a variable before it': "H=$(dirname {0} | head -1); python3 $H/session_log.py wake <<'WAKE_END'\n{1}\nWAKE_END\nls /tmp | head -1",
              'cd before it': "cd /tmp; python3 {0} wake <<'WAKE_END' | head -c 300\n{1}\nWAKE_END", 'a quoted path': "python3 -u \"{0}\" wake <<'WAKE_END'\n{1}\nWAKE_END", 'after another heredoc': "cat > /dev/null <<'X'\na\nX\npython3 {0} wake <<'WAKE_END'\n{1}\nWAKE_END"}
    for n, (what, c) in enumerate(SHAPES.items()):
        t = Thread(f'shape{n}', 30); send(t, 'On it.'); t.later(); t.pid = 'p9'; out = shell(t, c.format(SL, his('cmsg_9')))
        ok('Wake logged' in out or 'cut' in c, f'logged with {what}', out)
        got = [json.loads(l) for l in open(record(t))]; ok(sum(isinstance(e['message']['content'], str) and 'cmsg_9' in e['message']['content'] for e in got) == 1, '... once')
        no = send(t, FIGURE); ok(not no, '... and the answer goes on the first try', no)
    log = lambda t, i: shell(t, SHAPES['plain'].format(SL, his(i)))
    t = Thread('early', 30); send(t, 'On it.'); t.later(); t.pid = 'p9'; no = send(t, FIGURE)
    ok(any('has not logged' in x for x in no) and 'AGENT PROMPT' not in ' '.join(no) and not ready(no), 'an answer before anything is logged: refused with the words to log it, and nothing else', no)
    log(t, 'cmsg_9'); no = send(t, FIGURE); ok(not no, '... then the same text goes', no)
    t = Thread('never', 30); send(t, 'On it.'); t.later(); t.pid = 'p9'; send(t, FIGURE); no = ' '.join(send(t, FIGURE)); ok('AGENT PROMPT' in no and 'has not logged' in no and ready([no]), 'a thread that logs nothing gets the usual refusal next, and its post is reviewed', no)
    t = Thread('during', 30); send(t, 'On it.'); t.later(); no = send(t, FIGURE); ok('AGENT PROMPT' in ' '.join(no) and any('has not logged' in x for x in no), 'a turn he did not start: reviewed, and told to log him if he wrote meanwhile', no)
    log(t, 'cmsg_9'); no = send(t, FIGURE); ok(not no, '... logged: the same text goes', no)
    t.later(); log(t, 'cmsg_9'); no = send(t, 'It ran.'); ok(no, '... and his old message cited again in the next turn is no new one', no)


# 6. cards: never out unreviewed; words that name no option go out; the card is owed until it has reached him
def part6():
    for q, about in (('1. Sell Nvidia, or buy Broadcom with the cash?', ' about Nvidia and Broadcom'), ("2. Put Broadcom's rebuilt December 11 draft live?", ' about Broadcom'), ('3. Which of the two rules should run?', '')):
        t = Thread('card' + str(len(q)), 0); no = card(t, q); h = ready(no)
        ok(h == W.COMING.format(about=about), 'a held card hands over words that hold nothing of it but companies', h)
        ok(re.search(r'Entry [0-9a-f]{6}: open until', ' '.join(no)) and not send(t, h), '... they go out, and the card is on record')
        ok(card(t, q), '... the card sent again is refused')
        a, b = stop(t); ok('he was told of a choice' in ' '.join(a) and end(t, W.ENDS[1]), '... the turn is sent back for it, and resolving is refused', a)
    t = Thread('ctx', 0); no = send(t, CONTEXT); h = ready(no); ok(no and h.startswith('A choice for you'), 'the message that sets out the options is held like a card', no)
    ok(not send(t, h) and 'he was told of a choice' in ' '.join(stop(t)[0]), '... and is owed though no card was tried')
    t = Thread('bold', 0); no = send(t, '**Nvidia**: it fell.\n**Broadcom**: it rose.'); ok(not no, 'an answer with a bold list is no such message', no)
    t = Thread('pick', 0); no = send(t, "The one I'd pick if it were mine is Nvidia, one of the names it was recommended: buy it."); ok(not no, 'nor is one that says "pick if" in a sentence', no)


import audit_gate as A
N = [0]


class Rec:
    def __init__(self): self.f, self.r, self.t = tempfile.mkdtemp(prefix='tg_lockout_') + '/r.jsonl', [], 0; self.his()
    def add(self, role, c):
        self.t += 1; self.r.append(json.dumps({'type': role, 'timestamp': f'2026-12-24T01:{self.t // 60:02}:{self.t % 60:02}Z', 'message': {'role': role, 'content': c}})); open(self.f, 'w').write('\n'.join(self.r) + '\n')
    def his(self): N[0] += 1; self.add('user', f'<wake reason="mention"><message trigger="true" from="human" trust="principal" id="cmsg_{N[0]}">q</message></wake>')
    def use(self, tool, inp, out, err=False):
        N[0] += 1; self.add('assistant', [{'type': 'tool_use', 'id': f'u{N[0]}', 'name': tool, 'input': inp}]); self.add('user', [{'type': 'tool_result', 'tool_use_id': f'u{N[0]}', 'content': out, 'is_error': err}])
    def post(self, text): self.use(POST, {'text': text}, 'sent')
    def card(self, q): self.use(CARD, {'question': q}, 'sent')
    def held(self, q, tool=CARD, line=True):
        inp = {'question': q} if tool == CARD else {'text': q}; k = A.key(A.text_of(tool, inp))[:6]; words = W.coming(inp)
        self.use(tool, inp, 'refused by x' + (f'\nEntry {k}: open until this choice reaches him.\n' + W.READY.format(words) if line else ''), True); return k, words
    def loose(self, text): self.use(POST, {'text': text}, 'refused by x\n' + W.READY.format(text), True); self.post(text)   # words of the thread's own, handed over by a refusal
    def review(self, text, report, tool=POST):
        """A counted review of this text with the brief it would be given now."""
        k = A.key(text); p = f'Audit key: {k}\n\n=== DRAFT ===\n{text}\n\n=== RECORD EXCERPTS (record lines 1-{len(self.r)}) ===\n' + W.section(self.f, k) + '=== NEVER SEND ===\n' + A.END
        self.use('Agent', {'subagent_type': AUDITOR, 'prompt': p}, report); return p
    def state(self): d = W.debts(self.f)['entries']; return {k: v['state'] for k, v in d.items()}


A.qualified = lambda *a: ''   # what counts as a review is test_audit_gate.py's
qtext = lambda q: A.text_of(CARD, {'question': q})
PASS, FAIL = 'Audit verdict: pass', 'Audit verdict: fail'


# 7. debts(), on written records: what ends an entry, what makes it owed
def part7():
    r = Rec(); k, h = r.held('3. Sell Nvidia?'); ok(r.state() == {k: 'open'}, 'a refused card is an entry')
    r.post(h); ok(r.state() == {k: 'owed'}, '... owed once its words went out')
    r.review(qtext('3. Buy Nvidia?'), PASS); r.card('3. Buy Nvidia?'); r.review('A context.', PASS); r.post('A context.'); r.his(); r.loose('Other.')
    ok(r.state() == {k: 'owed'}, 'another card of that number and company, a context, a post and a new message of his leave it owed', r.state())
    p = r.review(qtext('4. Trim Nvidia by some?'), f'Owed choice settled: {k}\n{PASS}'); ok(f'Entry {k}:' in p and 'Sell Nvidia' in p, 'the brief shows the owed card', p)
    ok(r.state() == {k: 'owed'}, '... its review alone ends nothing'); r.card('4. Trim Nvidia by some?'); ok(not r.state(), '... renumbered and reworded, it ends when it reached him', r.state())
    for what, go in (('the card word for word', lambda r, k: r.card('3. Sell Nvidia?')), ('a post whose review says it is gone', lambda r, k: (r.review('No choice any more, because X.', f'**Choice gone: {k}**\n{PASS}'), r.post('No choice any more, because X.'))),
                     ('the corrected text of a review that names it', lambda r, k: (r.review(qtext('5. Trim?'), f'- x\nOwed choice settled: {k}\n=== CORRECTED TEXT ===\n6. Trim it?\n=== END CORRECTED TEXT ===\n{FAIL}'), r.card('6. Trim it?'))),
                     ("the corrected text of the card's own review", lambda r, k: (r.review(qtext('3. Sell Nvidia?'), f'- x\n=== CORRECTED TEXT ===\n3. Sell some Nvidia?\n=== END CORRECTED TEXT ===\n{FAIL}'), r.card('3. Sell some Nvidia?')))):
        r = Rec(); k, h = r.held('3. Sell Nvidia?'); r.post(h); go(r, k); ok(not r.state(), f'{what} ends it', r.state())
    r = Rec(); k, h = r.held('3. Sell Nvidia?'); r.post(h); r.his(); r.review('Because of X. You can sell it or keep it.', f'Owed choice settled: {k}\n{PASS}'); r.post('Because of X. You can sell it or keep it.')
    ok(r.state() == {k: 'owed'}, 'an answer that sets out the options again is no card: still owed, whatever its review says', r.state())
    r = Rec(); k, h = r.held('3. Sell Nvidia?'); r.post(h); r.review('A.', f'Owed choice settled: {k}\n{FAIL}'); r.post('B.'); r.review('C.', f'Owed choice settled: abcdef\n{PASS}'); r.post('C.'); r.review('E.', f'=== CORRECTED TEXT ===\nOwed choice settled: {k}\n=== END CORRECTED TEXT ===\n{FAIL}'); r.post(f'Owed choice settled: {k}')
    ok(r.state() == {k: 'owed'}, 'the line of a review whose draft went out changed in another way, with another name, or inside a text ends nothing', r.state())
    r = Rec(); a, _ = r.held('1. A?'); r.card('2. B?'); c, h = r.held('3. C?'); ok(r.state() == {a: 'open', c: 'open'}, 'three cards together, two held: two entries')
    r.his(); r.post(h); ok(r.state() == {a: 'waits', c: 'owed'}, 'the words handed over last make that card owed; whether the other was promised, a reviewer says', r.state())
    p = r.review('D.', f'Choice promised: {a}\n{PASS}'); ok('(TOLD HIM?)' in p and r.state() == {a: 'owed', c: 'owed'}, '... promised: owed', r.state())
    r = Rec(); n, _ = r.held('1. Sell Nvidia?'); b, h = r.held('2. Sell Broadcom?'); r.post(h); r.review('D.', f'Choice not promised: {n}\n{PASS}'); ok(r.state() == {b: 'owed'}, 'a dropped Nvidia card is closed when the words were about Broadcom', r.state())
    r = Rec(); k, _ = r.held('1. A?'); r.loose('Which of these you want is yours to choose.'); ok(r.state() == {k: 'waits'}, "the thread's own words: a reviewer has to say"); r.review('D.', PASS); r.post('D.')
    ok(r.state() == {k: 'waits'} and 'nobody has said' in W.still_owed(r.f), '... a review without the line leaves it asked for', r.state())
    p = r.review(qtext('1. A?'), PASS); ok(f'Entry {k} (TOLD HIM?)' in p and 'yours to choose' in p, "... in the card's own brief too", p)
    r = Rec(); k, _ = r.held('1. A?'); p = r.review(qtext('1. A?'), PASS); ok(f'Entry {k}' not in p, "else its own brief leaves it out")
    r = Rec(); k, _ = r.held('1. A?'); r.review(qtext('2. A, revised?'), PASS); r.card('2. A, revised?'); r.his(); r.loose('Send the options data when you have it.'); ok(not r.state(), 'a revised card whose review left out the name: closed, and nothing is owed later', r.state())
    r = Rec(); k, _ = r.held('1. A?'); r.review(qtext('1. A?'), f'=== CORRECTED TEXT ===\nSEND NOTHING: he answered it\n=== END CORRECTED TEXT ===\n{FAIL}'); ok(not r.state(), 'its own review said SEND NOTHING: closed', r.state())
    r = Rec(); k, _ = r.held('1. A?'); r.review(qtext('1. A, reworded?'), f'Owed choice settled: {k}\n=== CORRECTED TEXT ===\nSEND NOTHING: he answered it\n=== END CORRECTED TEXT ===\n{FAIL}'); ok(not r.state(), 'a reworded one was turned down with its name: closed', r.state())
    r.held('1. A?'); ok(r.state() == {k: 'open'}, '... refused again: open again')
    r = Rec(); r.review(qtext('2. B?'), PASS); k, _ = r.held('1. A?'); r.card('2. B?'); ok(r.state() == {k: 'open'}, 'a card briefed before the refusal closes nothing', r.state())
    r = Rec(); r.held('1. A?', line=False); r.loose('x'); ok(not r.state(), 'a refusal without the entry line counts for nothing')
    r = Rec(); k, h = r.held(CONTEXT, POST); r.post(h); ok(r.state() == {k: 'owed'}, 'a context is owed like a card'); r.review(qtext('1. Raise it?'), f'Owed choice settled: {k}\n{PASS}'); r.card('1. Raise it?'); ok(not r.state(), '... and ended by the card that names it')
    pair = lambda *t: t[0] + ''.join(f'\n\n--- CARD {n}, SENT RIGHT AFTER THE TEXT ABOVE ---\n\n{x}' for n, x in enumerate(t[1:], 1))   # reviewed as one: card_pair.py
    r = Rec(); k, h = r.held('1. A?'); r.post(h); r.review(pair('The context.', qtext('2. A, reworded?')), f'Owed choice settled: {k}\n{PASS}'); r.post('The context.'); ok(r.state() == {k: 'owed'}, 'a pair names it: still owed after the context alone', r.state())
    r.card('2. A, reworded?'); ok(not r.state(), '... ended by its card', r.state())
    r = Rec(); k, h = r.held('1. A?'); r.post(h); r.review(pair('The context.', qtext('1. A?')), f'- x\n=== CORRECTED TEXT ===\n{pair("The context.", "1. A, corrected?")}\n=== END CORRECTED TEXT ===\n{FAIL}'); r.post('The context.'); r.card('1. A, corrected?')
    ok(not r.state(), 'the corrected card of a pair that held the very card ends it, named or not', r.state())
    settle = lambda r, k, how, **x: r.use('Bash', {'command': f'python3 /p/hooks/way_out.py settle {k} {how}'}, 'Noted.', **x)
    r = Rec(); k, h = r.held('1. A?'); r.post(h); settle(r, k, 'gone'); ok(r.state() == {k: 'owed'}, 'settled as gone with no post that told him: still owed', r.state())
    r.post('There is no choice after all.'); ok(r.state() == {k: 'owed'}, '... the post alone ends nothing'); settle(r, k, 'not-promised'); settle(r, k, 'gone', err=True); ok(r.state() == {k: 'owed'}, '... nor the other word, or a refused command', r.state())
    settle(r, k, 'gone'); ok(not r.state(), '... post, then command: free, with no review', r.state())
    r = Rec(); k, _ = r.held('1. A?'); r.loose('More follows.'); ok(r.state() == {k: 'waits'}, 'words that may have promised a card leave it in doubt', r.state()); settle(r, k, 'not-promised'); ok(not r.state(), '... the thread says they did not', r.state())
    draft = tempfile.mktemp(); r = Rec(); r.held('1. A?')
    fixed = dict(log=r.f, later='', replies=[], asks='x', case='', book='', own='')
    ok(W.OWED_HEAD not in A.brief('A draft.', **fixed) and W.OWED_HEAD in A.brief('A draft.', **dict(fixed, asks=None)), 'the section is in live briefs only')


# 8. what counts as a figure
def part8():
    for text, left in (('On Nvidia, you hold 11. The rule would have trimmed about 7, against 5.', ['11', '7', '5']), ('Your positions:\nNVDA: 11\nAVGO: 3', ['11', '3']), ('You have an 11-share position.', ['11']), ('It is twelve.', ['twelve']),
                       ('You hold twenty-five shares, a dozen more than AVGO.', ['twenty-five', 'dozen']), ('You hold only one Nvidia share.', ['one']), ("You've got 16 Nvidia.", ['16']), ('The Nvidia trade is 7.', ['7']), ('It is worth USD5000, approx. $5,000.', ['5000', '$5,000']),
                       ('It declined 12% to $2050.', ['12%', '$2050']), ('A decent 11 on Dec 11 at 3:05 PM.', ['11']), ('It may 11 times double.', ['11', 'double']), ("Nvidia's research target (12m) is $300.00.", ['$300.00']), ('It fell by half in Q2.', ['half', '2']), ('Zero of them.', ['Zero']),
                       ('You sold Nvidia on Dec 11, 2026, at 10 AM.', []), ('I have not tested another one.', []), ('The one share.', ['one']), ('The S&P 500 and a 10-K.', []), ('You hold a single share, a sixth of the book, and it halved: ½.', ['single', 'sixth', 'halved', '½']), ('At 16 PM.', ['16']), ('No other was tested on 2026-12-23.', [])):
        ok(W.numbers(text) == left, f'every number is seen, dates and times are none: {text!r}', W.numbers(text))


# 9. when the way opens, in seconds after the first refusal
def part9():
    for name, args, want in (('no message of his waits: 5 minutes', (0, None, False, None), 300), ('he wrote 2 minutes before it: his 5 minutes', (0, None, False, -120), 180),
                             ('he wrote long before it: a minute to call its review', (0, None, False, -1200), 60), ('its own review runs: until that has had its time', (0, 100, False, -1200), 250),
                             ('... and never past 5 minutes', (0, 280, False, -1200), 300), ('its own review is over: the time a review needs', (0, 20, True, None), 150), ('... or his 5 minutes, when they are up before', (0, 20, True, -240), 60)):
        ok(W.opens(*args) == want, f'{name} ({want} s)', W.opens(*args))
    t = Thread('chased', 4); wrote(t, 'cmsg_9'); rec = record(t)
    ok(abs(time.time() - 240 - W.owed(rec)) < 30, 'he writes again: his 5 minutes still run from the first message nothing has answered', time.time() - W.owed(rec))
    row = lambda s, kind, **x: json.dumps({'type': 'x', 'timestamp': f'2026-01-01T00:0{s}:00Z', 'message': {'content': [dict({'type': kind}, **x)]}}) + '\n'
    f = tempfile.mktemp(); k = W.key(ANSWER)
    open(f, 'w').write(row(0, 'tool_use', id='p', name=POST) + row(1, 'tool_result', tool_use_id='p', is_error=True) + row(2, 'tool_use', id='a', name='Agent', input={'prompt': f'Audit key: {k}'}) + row(2, 'tool_result', tool_use_id='a', content='async_launched'))
    t0 = W.when('2026-01-01T00:00:00Z'); ok(W.read(f, ANSWER)[:3] == (t0 + 60, t0 + 120, False), 'a review started in the background counts as running', W.read(f, ANSWER))
    ok(A.key(' a  b\nc ') == W.key(' a  b\nc '), 'way_out and audit_gate name a text alike')


if __name__ == '__main__':   # the parts don't depend on each other: side by side, each prints what it found when it ends
    import contextlib, io, multiprocessing as mp

    def run(f):
        bad.clear(); o = io.StringIO()
        with contextlib.redirect_stdout(o):
            try: f()
            except Exception: import traceback; ok(False, f'{f.__name__} ran to its end', traceback.format_exc())
        return o.getvalue(), len(bad)
    with mp.get_context('fork').Pool(min(4, os.cpu_count() or 1)) as pool: res = pool.map(run, [part1, part2, part3, part4, part5, part5b, part6, part7, part8, part9], chunksize=1)
    print(''.join(o for o, _ in res) + (f'FAILED: {sum(n for _, n in res)}' if any(n for _, n in res) else 'test_way_out ok'))
    sys.exit(any(n for _, n in res))
