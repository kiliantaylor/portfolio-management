#!/usr/bin/env python3
"""The way out: no check, and no mix of checks, can keep a thread from answering Kilian.

Kilian 2026-12-23, after checks that each worked alone together left three of his messages without an answer: "block any fixes
stopping threads ever replying to me", "NEVER LET THIS HAPPEN AGAIN". run.py runs every check and asks this file before it lets
a refusal of a message through, so a check written later is covered without anyone thinking of it.
A plain message (post_message) that starts with LABEL goes out whatever any check says, once its wait (opens()) is over: at his 5
minutes, or when a review of it that is running has had its time. It goes in words: no digit and no number word of run.py's list
goes out this way (numbers()): "references to the live book absolutely must be correct", and no pattern can tell a wrong number,
or one about his book, from another. The very draft a reviewer rejected stays held. A rejected claim said in other words cannot be
told from a true sentence by a pattern either (seven ways past one were found in its reviews, and two that held true ones), so
while a rejection is open the reply starts with OPEN, and he reads that himself.
It reads the session record itself; when that, or what a reviewer said, cannot be read, the message goes out.
Tests: python3 plugins/thread-guard/hooks/test_lockout.py (a reply always gets out) and test_way_out.py (the rest)
"""
import contextlib, datetime as dt, hashlib, io, json, re, time

from run import NUMBER_WORDS

REVIEW_S = 150   # the longest review measured 12-23 took 148 s: a running one has ended by then
START_S = 60     # REPLY FIRST's minute: long enough to call the review the refusal hands over
ANSWER_S = 300   # RULES 57: he hears something within 5 minutes
LABEL = 'Not reviewed, a check was holding this reply. '
OPEN = 'Not reviewed, a check was holding this reply, and a reviewer rejected an earlier draft here. '
POST = 'mcp__hearthbot__post_message'
REPLIES = (POST, 'mcp__hearthbot__request_decision', 'mcp__hearthbot__ask_decision', 'mcp__hearthbot__post_widget')
CITED = re.compile(r'(?:never-send|items?)\b[^.;)]*?\d[^.;)]*', re.I)   # the rules of the never-send list a problem line names
FREE = {5, 6, 7, 8, 13, 14}   # the ones that say nothing is false: an obvious question, an ask with no card, deferred work, unclear words, padding, missing work


def when(s):
    try: return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00')).timestamp()
    except ValueError: return None


def squash(s): return ' '.join(str(s or '').split())


def key(s): return hashlib.sha256(squash(s).encode()).hexdigest()[:12]   # audit_gate.key


def read(path, keys):
    """(first refusal of a message since the last one that went out, or of this very text if that is earlier; when a review of this
    text was last called; has it ended)."""
    sent, first, own, called, asked, ended = {}, None, None, None, None, False
    with open(path, encoding='utf-8') as f:
        for l in f:
            try: e = json.loads(l)
            except ValueError: continue
            c = (e.get('message') or {}).get('content') if isinstance(e, dict) and not e.get('isSidechain') else None
            for x in c if isinstance(c, list) else []:
                if not isinstance(x, dict): continue
                if x.get('type') == 'tool_use' and x.get('name') in REPLIES:
                    t = str((x.get('input') or {}).get('text') or '') if isinstance(x.get('input'), dict) else ''
                    sent[x.get('id')] = key(next((t[len(m):] for m in (LABEL, OPEN) if t.startswith(m)), t)) in keys
                elif x.get('type') == 'tool_use' and x.get('name') in ('Agent', 'Task'):
                    p = json.dumps(x.get('input'))
                    if any(f'Audit key: {k}' in p for k in keys): asked, called, ended = x.get('id'), when(e.get('timestamp')), False
                elif x.get('type') == 'tool_result' and x.get('tool_use_id') in sent:
                    mine = sent.pop(x['tool_use_id'])
                    if not x.get('is_error'): first, own = None, None if mine else own; continue
                    first = first or when(e.get('timestamp'))
                    if mine: own = own or first
                elif x.get('type') == 'tool_result' and asked and x.get('tool_use_id') == asked: ended = not re.search('async_launched|Async agent launched', json.dumps(x)[:600])
    return own or first, called, ended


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


def opens(first, called, ended, asked_at):
    """When a message first refused at `first` may go out marked: at his 5 minutes, with START_S left to call its review; or, while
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
NUMBER = re.compile(rf"[$€£]?\s?\d[\d,.]*%?|\b(?:{NUMBER_WORDS})\b", re.I)


def numbers(body):
    """Every digit and listed number word in the message, but dates and times. A list of words is never complete; digits are."""
    text = DATE.sub(' ', body)
    return [m[0].strip(' ,.') for m in NUMBER.finditer(text)] + [c for c in text if c.isnumeric() and not re.match(r'\d', c)]   # ½ and the like


def message(ev): return ev.get('hook_event_name') == 'PreToolUse' and ev.get('tool_name') == POST and not ev.get('agent_id')


def judge(ev, check='', reason='', now=None):
    """(does this message go out although this check refuses it, what its refusal adds)."""
    if not message(ev): return False, ''
    text = str((ev.get('tool_input') or {}).get('text') or '')
    mark = next((x for x in (LABEL, OPEN) if text.startswith(x)), '')
    body, drafts = squash(text[len(mark):]), rejected(ev.get('transcript_path'))
    label = OPEN if drafts else LABEL
    now, path = now or time.time(), ev.get('transcript_path')
    try: first, called, ended = read(path, (key(body), key(text)))
    except Exception: first, called, ended = 0, None, False
    left = int(opens(now if first is None else first, called, ended, owed(path)) - now + 0.999) if first != 0 else 0
    bad = ([body] if body in drafts else list(dict.fromkeys(numbers(body)))) if mark else []
    if mark == label and body and left <= 0 and first is not None and not bad: return True, ''
    if bad and left <= 0: return False, f'\nNO CHECK KEEPS HIM WAITING (Kilian 2026-12-23): post the same reply as "{label}<the text>" in words, without these, and say that they follow once they are checked (what he holds, a target or a price: stored_answer.py answers that with its numbers and no review): ' + '; '.join(bad)[:1500]
    wait = f'if this is still held {left} s from now, ' if left > 0 else 'if this cannot be cleared at once, '
    return False, f'\nNO CHECK KEEPS HIM WAITING (Kilian 2026-12-23): {wait}post it as "{label}<the text>" and it goes out whatever any check says, in words: no numbers but dates and times (say that they follow), and never the draft a reviewer rejected.'
