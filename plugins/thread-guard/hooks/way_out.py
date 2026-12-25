#!/usr/bin/env python3
"""The way out: no check, and no mix of checks, can keep a thread from answering Kilian.

Kilian 2026-12-23, after checks that each worked alone together left three of his messages without an answer: "block any fixes
stopping threads ever replying to me", "NEVER LET THIS HAPPEN AGAIN"; 2026-12-24, on a first version that could take 5 minutes:
"wtf no, speeding up work is NOT permission to not do what I ask". run.py runs every check and asks this file before it lets a
refusal of a message through, so a check written later is covered without anyone thinking of it.
1. READY TO SEND. A refusal hands over a text (READY), and that text, word for word, goes out in the next call whatever any check says,
   while nothing has reached him since his newest message. After that a reply takes its review; the text handed over still goes out
   once its wait (opens()) is over, or as soon as its own review ended with no verdict or could not start. given() reads in the record
   what was handed over; nothing in the text itself says that no reviewer read it (Kilian 2026-12-24, on the line that did, "Not reviewed
   yet, and a reviewer rejected an earlier draft here": "why do you keep saying this just answer my questions!!", "stop doing that").
2. WHAT IS IN IT. The reply without promises that nothing backs (unpromised()) and with each figure replaced by
   HELD (blank()). "references to the live book absolutely must be correct", and no pattern can tell a wrong number, or one about his
   book, from another. The very draft a reviewer rejected stays held: SORRY goes out in its place. A rejected claim said in other
   words cannot be told from a true sentence by a pattern, so while a rejection is open the refusal tells the thread to leave it out.
3. CARDS never go out unreviewed, nor does the context message that sets out a card's options: with the figures blank he would pick
   blind ("i need the blended research target impact quoted for each option always"). COMING goes out in their place.
4. WHAT IS OWED (debts()). After COMING he is owed that very card: thread_guard.py sends the end of the turn back once and refuses
   no_reply_needed and set_thread_resolved until it has reached him, or a post told him there is no such choice and `way_out.py settle
   NAME gone` followed. No reviewed repeat of an answer is owed (Kilian 2026-12-24: "you have rewritten this message 3 times to give me
   the same information").
Since 2026-12-24 a chat message needs no review (audit_gate.is_chat), so for one this is only the way past the checks that still refuse it.
It reads the session record itself; when that, or what a reviewer said, cannot be read, the message goes out.
Tests: python3 plugins/thread-guard/hooks/test_lockout.py (a reply always gets out) and test_way_out.py (the rest)
"""
import contextlib, datetime as dt, hashlib, io, json, re, sys, time

try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass
from run import NUMBER_WORDS

REVIEW_S = 150   # the longest review measured 12-23 took 148 s: a running one has ended by then
START_S = 60     # REPLY FIRST's minute: long enough to call the review the refusal hands over
ANSWER_S = 300   # RULES 57: he hears something within 5 minutes
HELD = '[figure not checked yet]'
SORRY = 'Part of what I wrote for you may be wrong, so I am holding it back.'
BLANK = 'I have an answer, but its figures are not checked yet.'   # when no figure can be taken out of it cleanly
COMING = 'A choice for you{about} is coming. Its options and figures are being checked. The card follows, so there is nothing to pick yet.'
POST, CARD, WIDGET = 'mcp__hearthbot__post_message', 'mcp__hearthbot__request_decision', 'mcp__hearthbot__post_widget'
REPLIES = (POST, CARD, 'mcp__hearthbot__ask_decision', WIDGET)
ENDS = ('mcp__hearthbot__no_reply_needed', 'mcp__hearthbot__set_thread_resolved')
CONTEXT = re.compile(r'\bPick if:|^\W*Recommended:', re.M)   # a message that sets out a card's options (audit_gate.CHOICE)
CITED = re.compile(r'(?:never-send|items?)\b[^.;)]*?\d[^.;)]*', re.I)   # the rules of the never-send list a problem line names
FREE = {5, 6, 7, 8, 13, 14}   # the ones that say nothing is false: an obvious question, an ask with no card, deferred work, unclear words, padding, missing work


def when(s):
    try: return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00')).timestamp()
    except ValueError: return None


def squash(s): return ' '.join(str(s or '').split())


def key(s): return hashlib.sha256(squash(s).encode()).hexdigest()[:12]   # audit_gate.key


def unmark(t):
    """The text without the line on reviews that older versions put before it."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import audit_gate as A
            return A.undown(t)
    except BaseException: return t


def rows(path):
    """The record's content blocks in order: (time, block)."""
    with open(path, encoding='utf-8') as f:
        for l in f:
            try: e = json.loads(l)
            except ValueError: continue
            c = (e.get('message') or {}).get('content') if isinstance(e, dict) and not e.get('isSidechain') else None
            for x in c if isinstance(c, list) else []:
                if isinstance(x, dict): yield when(e.get('timestamp')), x


def read(path, body):
    """(first refusal of a message since the last one that went out, or of this very text if that is earlier; when a review of this
    text was last called; has it ended; the keys this text goes by). A text handed over with its figures replaced is the text it
    was made from."""
    blocks, k = list(rows(path)), key(body)
    said = lambda x: unmark(str((x.get('input') or {}).get('text') or '')) if isinstance(x.get('input'), dict) else ''
    texts = {t for _, x in blocks if x.get('type') == 'tool_use' and x.get('name') == POST for t in [said(x)] if t}
    keys = {k} | {key(t) for t in texts if key(blank(t)) == k}
    sent, first, own, called, asked, ended = {}, None, None, None, None, False
    for at, x in blocks:
        if x.get('type') == 'tool_use' and x.get('name') in REPLIES: sent[x.get('id')] = key(said(x)) in keys
        elif x.get('type') == 'tool_use' and x.get('name') in ('Agent', 'Task'):
            p = json.dumps(x.get('input'))
            if any(f'Audit key: {j}' in p for j in keys): asked, called, ended = x.get('id'), at, False
        elif x.get('type') == 'tool_result' and x.get('tool_use_id') in sent:
            mine = sent.pop(x['tool_use_id'])
            if not x.get('is_error'): first, own = None, None if mine else own; continue
            first = first or at
            if mine: own = own or first
        elif x.get('type') == 'tool_result' and asked and x.get('tool_use_id') == asked and x.get('is_error') and 'REPLY FIRST (' in flat(x.get('content')): asked = called = None   # held until he had something: it can start now, so it has not failed
        elif x.get('type') == 'tool_result' and asked and x.get('tool_use_id') == asked: ended = not re.search('async_launched|Async agent launched', json.dumps(x)[:600])
    return own or first, called, ended, keys


def judged(path, keys):
    """Did a review of one of these texts give a verdict? Unknown counts as none: a message is never held by a broken file."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import audit_gate as A
            return any(inp is not None and A.KEY_LINE.search(A.prompt_of(inp)).group(1) in keys for _, inp, _ in A.events(A.main_log(path)))
    except BaseException: return False


def owed(path):
    """When he wrote the oldest message nothing has answered yet; None when there is none."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import thread_guard as T
            _, events, refused = T._events(path)
        oldest = last = None
        for e in events:
            if e[0] == 'h':   # answered already when the reply went out after he wrote and only the wake was logged late (T.state)
                if not (e[3] and last and last > max(e[1], e[4] or e[1])): oldest = oldest or e[2]
            elif e[0] == 'line' and e[3] and e[1] not in refused: oldest, last = None, e[2]
        return oldest.timestamp() if oldest else None
    except BaseException: return None


def waiting(path):
    """Has nothing reached him since his newest message? Unknown counts as yes, so that his answer goes out."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import thread_guard as T
            wake, last_h, replied = T.state(path)[:3]
        return last_h is not None and not replied
    except BaseException: return True


def opens(first, called, ended, asked_at):
    """When a message first refused at `first` may go out unreviewed: at his 5 minutes, with START_S left to call its review; or, while
    its own review runs, once that has had REVIEW_S; never more than ANSWER_S after the first refusal. Its own review over and the
    text still refused: REVIEW_S after the first refusal, if his 5 minutes are not up before."""
    last = first + ANSWER_S
    if called and not ended: return min(last, max(first, called) + REVIEW_S)
    his = min(last, max(asked_at + ANSWER_S, first + START_S)) if asked_at else last
    return min(his, first + REVIEW_S) if called else his


def says_false(report):
    """Does this failed review say that something is wrong or not shown? Not when each problem line (one that starts with the draft's
    words) names only rules of FREE; a line that names no rule counts."""
    lines = [CITED.findall(p) for p in re.split(r'\n\s*(?:[-*] |\n)', '\n' + report) if re.match(r'[\s*]*["“]', p)]
    return not lines or any(not rules or not {int(n) for r in rules for n in re.findall(r'\d+', r)} <= FREE for rules in lines)


def rejected(path):
    """The drafts whose failed review said that something in them is wrong and is not settled."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):   # whatever a broken file prints or raises when it loads says nothing here
            import audit_gate as A
            return [squash(r[1]) for r in A.open_rejections(A.main_log(path)).values() if says_false(str(r[2]))]
    except BaseException: return []


MONTH = r'(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\.?'
DATE = re.compile(rf'\b{MONTH}\s+\d{{1,2}}(?!\s?%|[\d.,]*\d)\b(?:,\s+20\d\d\b)?|\b{MONTH}\s+20\d\d\b|\b20\d\d-\d\d-\d\d\b|\b\d{{1,2}}:\d\d(?:\s?[AaPp][Mm])?\b|\b(?:1[0-2]|[1-9])\s?[AP]M\b')
# no figures: names with a digit in them, and "one" that stands for a thing at the end of a clause ("that's the one.")
NAME = re.compile(r"\bS&P 500\b|\b10-[KQ]\b|\b8-K\b|\(12m\)|\b(?:the|this|that|another|which|each|every|no|any|other) one\b(?=\s*(?:[.,;:!?)]|$))|\bthe one (?:I|you|we|they|that|which)\b|\bno one\b|\bone of (?:the|these|those|them)\b", re.I)
NUMBER = re.compile(rf"[$€£]?\s?\d[\d,.]*%?|\b(?:{NUMBER_WORDS})\b", re.I)


def numbers(body):
    """Every digit and listed number word in the message, but dates, times and names. A list of words is never complete; digits are."""
    text = NAME.sub(' ', DATE.sub(' ', body))
    return [m[0].strip(' ,.') for m in NUMBER.finditer(text)] + [c for c in text if c.isnumeric() and not re.match(r'\d', c)]   # ½ and the like


FIGURE = re.compile(rf"[$€£~]?\s?(?:{NUMBER.pattern})(?:\s?(?:bn|mn|bps|pp|[kmbx])\b)?", re.I)


def blank(text):
    """The text with each figure replaced by HELD, until numbers() finds none in it."""
    for _ in range(4):
        if not numbers(text): return text
        out, at = [], 0
        for m in sorted([*DATE.finditer(text), *NAME.finditer(text)], key=lambda m: m.start()):
            if m.start() < at: continue
            out += [_cut(text[at:m.start()]), m[0]]; at = m.end()
        text = ''.join(out + [_cut(text[at:])])
    return text if not numbers(text) else BLANK


def _cut(part):
    part = FIGURE.sub(lambda m: (' ' if m[0][:1].isspace() else '') + HELD + re.search(r'[,.]*$', m[0])[0], part)
    part = ''.join(HELD if c.isnumeric() else c for c in part)
    return re.sub(rf'{re.escape(HELD)}(?:[\s-]*{re.escape(HELD)})+', HELD, part)


def text_of(tool, inp):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import audit_gate as A
            return A.text_of(tool, inp)
    except BaseException: return str((inp or {}).get('text') or json.dumps(inp, sort_keys=True))


def pair_of(path, text):
    """The saved pair whose context this text is (card_pair.py): {'context', 'cards', 'replaced'}; None when there is none."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import card_pair as P
            return next((p for p in P.saved(path) if squash(p.get('context')) == squash(text)), None)
    except BaseException: return None


def flat(c): return ' '.join(str(x.get('text') or '') if isinstance(x, dict) else str(x) for x in c) if isinstance(c, list) else str(c or '')


def given(path):
    """The texts refusals in this record handed over, squashed. None when the record cannot be read: then nothing is held for it."""
    try: return {squash(unmark(t)) for _, x in rows(path) if x.get('type') == 'tool_result' and x.get('is_error') for t in HANDED.findall(flat(x.get('content')))}
    except (OSError, TypeError, ValueError): return None


def is_choice(tool, text, path=None): return tool.endswith('_decision') or tool == POST and (bool(CONTEXT.search(text)) or pair_of(path, text) is not None)


def coming(inp):
    """The words that go out in place of a card: nothing of the card but the companies its question (a context: its text) names."""
    q = str(inp.get('question') or inp.get('text') or '')
    try:
        with contextlib.redirect_stdout(io.StringIO()): from stored_answer import COMPANY
        at = {n: m.start() for s, n in COMPANY.items() for m in [re.search(rf'\b(?:{re.escape(s)}|{re.escape(n)})\b', q)] if m}
        names = sorted(at, key=at.get)
    except BaseException: names = []
    return COMING.format(about=' about ' + (', '.join(names[:-1]) + ' and ' + names[-1] if len(names) > 1 else names[0]) if names else '')


READY = '=== GOES OUT AS IT STANDS ===\n{}\n=== END ==='
HANDED = re.compile(re.escape(READY).replace(r'\{\}', '(.*?)'), re.S)
ENTRY = re.compile(r'Entry ([0-9a-f]{6}): open until this choice reaches him')
WAY = 'NO CHECK KEEPS HIM WAITING (Kilian 2026-12-23)'


def unpromised(raw, path):
    """The reply without its unbacked promises (promise_check.py, Kilian 2026-12-24). It is cut here and not left to that check's refusal,
    so neither a broken check nor one that always refuses can hold a reply: then this is the reply as it was."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import promise_check as P
            return P.cut(raw, path=path)
    except BaseException: return raw


def untested(raw, path):
    """The reply without a recommendation to change a method that nothing supports (rec_guard.py, Kilian 2026-12-25): with its figures blanked
    it would still tell him to do it. A broken check holds no reply."""
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import rec_guard as G
            return G.cut(raw, path)
    except BaseException: return raw


def log_first(reason):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import audit_gate as A
            return reason.strip() == A.LOG_FIRST.strip()
    except BaseException: return False


def judge(ev, check='', reason='', now=None):
    """(does this message go out although this check refuses it, what its refusal adds)."""
    tool, inp = str(ev.get('tool_name') or ''), ev.get('tool_input') if isinstance(ev.get('tool_input'), dict) else {}
    if ev.get('hook_event_name') != 'PreToolUse' or tool not in REPLIES or ev.get('agent_id'): return False, ''
    path, now = ev.get('transcript_path'), now or time.time()
    text = text_of(tool, inp)
    raw = unmark(text) if tool == POST else ''
    if check == 'audit_gate.py' and reason and log_first(reason): return False, ''   # it says to log his message and send this same text
    kept = unpromised(untested(raw, path), path) if raw else raw
    choice = is_choice(tool, raw or text, path)
    drafts = rejected(path)
    body, held = squash(raw), drafts + [squash(blank(d)) for d in drafts]
    if choice: ready = coming(inp)
    elif tool != POST: ready = 'What I have for you is being checked. It follows.'
    else: ready = SORRY if body in held else blank(kept)
    if waiting(path): left = 0
    else:
        try:
            first, called, ended, keys = read(path, body)
            if first is None: left = int(opens(now, called, ended, owed(path)) - now + 0.999)   # not refused since something reached him: no way round a review
            elif called and ended and not judged(path, keys): left = 0
            else: left = int(opens(first, called, ended, owed(path)) - now + 0.999)
        except Exception: left = 0
    if body and raw == text and left <= 0 and not choice and body not in held and not numbers(raw) and kept == raw:
        ok = given(path)
        if ok is None or body in ok: return True, ''
    if (check == 'promise_check.py' or check == 'rec_guard.py' and reason.startswith(('NO TEST BEHIND IT', 'REJECTED TEST'))) and kept != raw and not choice: return False, ''   # its own refusal holds the text that goes out
    more = f'\nEntry {key(text)[:6]}: open until this choice reaches him.' if choice else ''
    bad = list(dict.fromkeys(numbers(raw))) if tool == POST and not choice else []
    how = 'Send the text below now, before any review starts' if left <= 0 else f'If this is still held {left} s from now, send the text below'
    if not choice:
        how = ('Correct only what this refusal names and keep every other word. He can see refused drafts, so never send him the same answer '
               'reworded. If it cannot be corrected: ' + how[0].lower() + how[1:].replace(', before any review starts', ''))
    if drafts and not choice: how += '. A reviewer rejected an earlier draft here, so first take out anything it found wrong'
    more += (f'\n{WAY}: {how}. Word for word it goes out, whatever any check says; another text gets its own refusal, which hands over what goes. '
             'It holds no numbers but dates and times and no promise that nothing backs' + (f' (not checked: {"; ".join(bad)[:600]}; what he holds, a target or a price: stored_answer.py answers that '
             'with its numbers and no review)' if bad else '') + f'.{" The reviewed card is still owed after it." if choice else ""}\n' + READY.format(ready))
    return False, more


# ---- what he is still owed after a text that was handed over ----
SETTLED = re.compile(r'^\W*Owed choice settled\b(.*)$', re.I | re.M)   # counts when what went out is a card: options told again in a post are no card
GONE = re.compile(r'^\W*Choice gone\b(.*)$', re.I | re.M)
PROMISED = re.compile(r'^\W*Choice (not )?promised\b(.*)$', re.I | re.M)
LISTED = re.compile(r'^Entry ([0-9a-f]{6})[ :(]', re.M)
OWED_HEAD = '=== CHOICES HE WAS TOLD ABOUT ==='
NOTHING = re.compile(r'^\W*SEND NOTHING\b', re.M)


SETTLE = re.compile(r'\s*python3 \S*way_out\.py settle ([0-9a-f]{6}) (gone|not-promised)\s*$')   # the command alone; debts() reads it in the record


def named(line): return re.findall(r'\b[0-9a-f]{6}\b', line)


def debts(path):
    """{'entries': {name: entry}}. An entry is a refused card, or a context
    that sets out one: text, state (open: he was told nothing; waits: a text handed over by a refusal went out after it and a reviewer has to say
    whether that promised it; owed), said (that message), told (an ordinary post reached him since)."""
    import audit_gate as A
    main = A.main_log(path)
    reviews = {}
    for n, inp, rep in A.events(main):
        if inp is None: continue
        prompt = A.prompt_of(inp)
        reviews.setdefault(n, []).append((A.KEY_LINE.search(prompt).group(1), prompt, inp, rep, A.CORRECTED.sub('', rep), A.fix_of(rep)))
    calls, settles, entries, handed, past, out_ = {}, {}, {}, {}, [], set()   # out_: every text a refusal handed over so far
    end = lambda names: [entries.pop(k, None) for k in names]
    for n, e in enumerate(A._lines(main), 1):
        c = (e.get('message') or {}).get('content')
        for k, prompt, inp, rep, plain, fix in reviews.get(n, []):
            past.append((k, prompt, rep, plain, fix))
            nothing = bool(NOTHING.search(rep))
            if not (nothing or PROMISED.search(plain)): continue
            if A.qualified(inp, A.draft_in(prompt) or '', main): continue
            for m in PROMISED.finditer(plain):
                for x in named(m[2]):
                    if x not in entries or entries[x]['state'] != 'waits': continue
                    if m[1]: end([x])
                    else: entries[x]['state'] = 'owed'
            if nothing:
                end([x for m in SETTLED.finditer(plain) for x in named(m[1]) if entries.get(x, {}).get('state') in ('open', 'waits')])
                if entries.get(k[:6], {}).get('state') == 'open': end([k[:6]])
        for x in c if isinstance(c, list) else []:
            if not isinstance(x, dict): continue
            if x.get('type') == 'tool_use' and x.get('name') in REPLIES: calls[x.get('id')] = (x['name'], A.text_of(CARD if x['name'].endswith('_decision') else x['name'], x.get('input')))
            m = SETTLE.match(str((x.get('input') or {}).get('command') or '')) if x.get('type') == 'tool_use' and x.get('name') == 'Bash' else None
            if m: settles[x.get('id')] = m.groups()
            if x.get('type') == 'tool_result' and x.get('tool_use_id') in settles:
                k, how = settles.pop(x['tool_use_id']); v = entries.get(k, {})
                if not x.get('is_error') and (v.get('told') if how == 'gone' else v.get('state') == 'waits'): end([k])
            if x.get('type') != 'tool_result' or x.get('tool_use_id') not in calls: continue
            tool, text = calls.pop(x['tool_use_id']); out = A._flat(x.get('content'))
            if x.get('is_error') or out.startswith('refused by '):
                out_ |= {squash(unmark(w)) for w in HANDED.findall(out)}
                m = ENTRY.search(out)
                if m:
                    entries.setdefault(m[1], {'state': 'open', 'said': ''})['text'] = text
                    w = HANDED.search(out)
                    if w: handed.pop(m[1], None); handed[m[1]] = squash(unmark(w[1]))   # the last one that handed over these words stands last
                continue
            if tool == POST and (unmark(text) != text or squash(text) in out_ and not any(k == A.key(text) and A.VERDICT_LINE.findall(rep)[-1].lower() == 'pass' for k, _, rep, _, _ in past)):
                words = squash(unmark(text))
                last = next((k for k in reversed(list(handed)) if handed[k] == words and k in entries), None)
                for k, v in entries.items():
                    if k == last: v['state'] = 'owed'
                    elif v['state'] == 'open': v.update(state='waits', said=text)
                continue
            k, t = A.key(text), A.norm(text)
            if tool == POST:
                for v in entries.values(): v['told'] = v['state'] != 'open'
            end([k[:6], A.key(A.undown(text))[:6]])
            pair = pair_of(path, A.undown(text)) if tool == POST else None
            if pair:   # the context is out: each of its cards is owed until it has reached him, whatever he writes meanwhile
                end([y for y, v in entries.items() if squash(v['text']) in (pair.get('replaced') or [])])
                for card in pair['cards']: entries[A.key(A.text_of(CARD, card))[:6]] = {'state': 'owed', 'said': '', 'text': A.text_of(CARD, card)}
            for rk, prompt, rep, plain, fix in past:
                drafts, fixes = A.pair_parts(A.draft_in(prompt)), A.pair_parts(fix)   # a card and its context, reviewed as one (card_pair.py)
                corrected = bool(fix) and t in (fix, *fixes)
                if corrected: end([rk[:6]] + [A.key(d)[:6] for d, f in zip(drafts, fixes) if f == t and len(drafts) == len(fixes)])
                if not corrected and (rk != k and t not in drafts or A.VERDICT_LINE.findall(rep)[-1].lower() == 'fail'): continue
                if t in (drafts[:-1] if not corrected else fixes[:-1]): continue   # what the review names has reached him with the last card
                end([y for line in ([GONE] if tool == POST else [GONE, SETTLED]) for m in line.finditer(plain) for y in named(m[1])])
                body = prompt.partition(OWED_HEAD)[2].partition('\n=== ')[0]
                end([y for y in LISTED.findall(body) if entries.get(y, {}).get('state') == 'open'])
    return {'entries': entries}


def section(path, own):
    """The part of a live brief on the choices he was told about; '' when there is none. own: the draft's audit key."""
    try: open_ = debts(path)['entries']
    except Exception: return ''
    open_ = {k: v for k, v in open_.items() if k != own[:6] or v['state'] == 'waits'}
    if not open_: return ''
    flat = lambda t: t.replace('===', '==').replace('\nEntry ', '\n Entry ')
    p = (OWED_HEAD + '\nCards, or messages that set out a card\'s options, that were held in this thread and have not reached him. This section asks for lines above '
         'the verdict; it never decides the verdict. For each entry that a card in what he will get (the draft if it passes, else your corrected text) puts '
         'to him, reworded or renumbered, write the line "Owed choice settled: <name>". A message that only sets out the options again is no card and settles nothing. '
         'For each entry of which the text says why there is no such choice any more, or which card already sent to him asks it, write "Choice gone: <name>". '
         'A card and its context, or two wordings of one card, are named together. If you say SEND NOTHING, name each entry that is the same choice as the draft. '
         'For an entry marked TOLD HIM?, also say whether the message shown there promised him that choice: "Choice promised: <name>" or "Choice not promised: <name>".\n')
    for k, v in open_.items():
        p += f'\nEntry {k}{" (TOLD HIM?)" if v["state"] == "waits" else ""}:\n{flat(v["text"][:3000])}\n'
        if v['state'] == 'waits': p += f'The message he got after it was held:\n{flat(v["said"][:1500])}\n'
    return p + '\n'


def still_owed(path):
    """What holds the end of the turn, in words; '' when nothing does."""
    d = debts(path); P = []
    head = lambda v: ' '.join(v['text'].split())[:160]
    for k, v in d['entries'].items():
        if v['state'] == 'owed': P.append(f'he was told of a choice, and its card has not reached him (entry {k}: "{head(v)}"). Send that card, in any wording or number. If there is no choice for him after all, or another card already '
                                          f'asked it: tell him so in one plain line if he has not been told, then run python3 {__file__} settle {k} gone')
        elif v['state'] == 'waits': P.append(f'nobody has said whether your unreviewed message promised him the choice you had ready (entry {k}: "{head(v)}"). If it did not: python3 {__file__} settle {k} not-promised. If it did, send the card, or tell him why there is none and settle it as gone')
    return '\n- '.join([''] + P).strip('\n') if P else ''


def hold(ev):
    """The refusal of a turn's end, of no_reply_needed and of resolving the thread while something is owed; None else. Never a reply."""
    kind, tool = ev.get('hook_event_name'), ev.get('tool_name')
    if ev.get('agent_id') or not (kind == 'Stop' and not ev.get('stop_hook_active') or kind == 'PreToolUse' and tool in ENDS): return None
    if tool == ENDS[1] and (ev.get('tool_input') or {}).get('resolved') is False: return None
    why = still_owed(ev.get('transcript_path') or '')
    return f'KILIAN IS OWED (Kilian 2026-12-24: "speeding up work is NOT permission to not do what I ask"):\n{why}' if why else None


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) != 3 or a[0] != 'settle' or not re.fullmatch('[0-9a-f]{6}', a[1]) or a[2] not in ('gone', 'not-promised'): sys.exit('Usage: way_out.py settle NAME gone|not-promised')
    print('Noted. "gone" counts only when a plain post reached him after he was told of the choice.')
