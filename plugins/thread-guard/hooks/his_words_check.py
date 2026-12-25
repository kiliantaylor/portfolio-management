#!/usr/bin/env python3
"""PreToolUse: Kilian's words travel with what he was answering (Kilian 2026-12-22 "I WROTE THAT ABOUT COMPUTING BACKWARDS
LOOKING STATS NOT FOR VALUATION", "why did that happen stop it"). His remark about scoring data was quoted in a hand-off
without the line he had replied to, which ended "not any price target", and was then used as a reason for a valuation option.

Checked: hand-offs between sessions, scheduled prompts, and project memory writes. Posts and cards to him are the auditor's
(valuation/complaints_digest.md, item 2c).
A double-quoted string is a quote of his when the sentence names him and either
  - it is presented as his, found or not: he is named right before it ('He also said "', 'Kilian 12-21 "', 'his words: "',
    'which Kilian rejected ("'); or
  - his own words (not the "> " lines he quotes back) hold it, in a message this session was sent or read or in the project's
    hourly server copy (message_search/messages.json): in one message, or as a whole clause of any of several. A thread title,
    or a common word that several of his messages merely contain, is not a quote of him.
A quote of his passes when a message of his that holds it is attached (context_message_ids: the receiver gets the server's
copy, his "> " line included), or the text carries that message's id and what he was answering: for a reply, the whole
"> " line (a part could leave out the words that matter); for any other message, a line 'He was answering: ...'.
Otherwise REFUSED, with his whole message and both ways through printed. Whether the subject is the same is for the readers:
the sender, who is shown the line, and the receiver, who now has it. Code does not judge it.
In a memory write a sentence that says what he said, asked, ordered or wants with no quote of his is refused too (Kilian 2026-12-24).
The same goes for an Edit or Write of the project's rule texts. Elsewhere, one that says he said or chose something with no quote only gets a NOTE: on real hand-offs that wording is mostly a
passing mention, so refusing on it would be wrong.
In a memory write only what is new counts: a quote already in the document passes.
Tests: python3 plugins/thread-guard/hooks/test_his_words_check.py
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kilian_log
from kilian_log import norm
from found_work_check import brief, whole_clauses

COPY = os.environ.get('HIS_WORDS_COPY', '/mnt/project-files/message_search/messages.json')
MEMORY = ('mcp__memory__memory_write', 'mcp__memory__memory_str_replace', 'mcp__memory__memory_append')
HANDOFF = re.compile(r'^(?:mcp__hearthbot__(?:message_coordinator|message_thread|start_thread|create_thread|new_thread|spawn_thread)|'
                     r'mcp__claude-code-remote__(?:send_message|create_trigger|update_trigger|send_later|fire_trigger))$')
HIM = re.compile(r'\b(?:kilian|he|his|him)\b', re.I)
QUOTE = re.compile(r'"([^"\n]+)"')
ADV = r"(?:\s+(?:has|had|also|already|just|since|then|now|once|explicitly|plainly))*"
SAID = re.compile(r"\b(?:Kilian|he)" + ADV + r"\s+(?:said|says|wrote|writes|answered|replied|told (?:us|me|you)|agreed|approved|chose|picked|"
                  r"decided|confirmed|rejected|asked|ordered|wants|wanted)\b", re.I)
# What he told a Claude to do. A choice he tapped on a card (approved, chose, picked) has no words of his to carry.
ORDER = re.compile(r"(?<!until )(?<!unless )(?<!once )(?<!if )(?<!when )(?<!whenever )\b(?:Kilian|he)" + ADV + r"\s+(?:said|says|told (?:us|me|you)|ordered|asked|wants|wanted)\b", re.I)
# He is named, and nothing but a verb of saying, a date, or a phrase ending ":" or "(" stands between him and the quote.
LEAD = re.compile(r"\b(?:(?:Kilian|he)" + ADV + r"\s+(?:said|says|wrote|writes|answered|replied|added|asked|asks)(?:\s+that)?[\s:,]*"
                  r"|\b(?:Kilian|he)\b[^\".!?]*\band (?:said|wrote|answered|replied|added|asked)[\s:,]*"
                  r"|\bper Kilian[\s:,]*|Kilian[\s\d:()/,-]*(?:[AP]M|ET|Z)?[\s:)]*|(?:Kilian|he|his)\b[^\".!?]*(?:\(|:[*_]*)\s*)$", re.I)
WAS_TOLD = re.compile(r'\b(?:was|were|been|is) told\b[^"]*$', re.I)
WAKE = re.compile(r'<(message|cited)\b([^>]*)>(.*?)</\1>', re.S)
ANSWERING = re.compile(r'\bhe was (?:answering|replying to)\s*:\s*\S', re.I)


def flat(t): return re.sub(r'[\u201c\u201d]', '"', re.sub(r'[\u2018\u2019]', "'", t or ''))


def _lines(body):
    b = re.sub(r'<!--.*?-->', ' ', (body or '').replace('&lt;', '<').replace('&gt;', '>'), flags=re.S)
    return [l.strip() for l in b.split('\n')]


def own_words(body): return norm(' '.join(l for l in _lines(body) if not l.startswith('>')))


def replied_to(body): return re.sub(r'\s+', ' ', ' '.join(l[1:].strip() for l in _lines(body) if l.startswith('>'))).strip()


def from_wakes(path):
    """Kilian's messages delivered to this session, from the wake lines in its record (user lines with text, not tool results)."""
    out = {}
    try: f = open(path, encoding='utf-8')
    except (OSError, TypeError): return out
    with f:
        for l in f:
            if 'cmsg_' not in l or '"tool_result"' in l or '"tool_use"' in l: continue
            try: c = (json.loads(l).get('message') or {}).get('content')
            except (ValueError, AttributeError): continue
            t = c if isinstance(c, str) else '\n'.join(b.get('text') or '' for b in c or [] if isinstance(b, dict))
            for _, attrs, body in WAKE.findall(t):
                i = re.search(r'\bid="(cmsg_\w+)"', attrs)
                if i and re.search(r'author="user"|from="human"', attrs): out[i.group(1)] = body
    return out


def his_messages(path=None):
    out = {}
    try: out.update({m['id']: m.get('body') or '' for m in json.load(open(COPY, encoding='utf-8')) if m.get('id')})
    except (OSError, ValueError, TypeError): pass
    out.update(from_wakes(path))
    out.update({i: m.get('body') or '' for i, m in kilian_log.load().items()})
    return out


FILES = ('Edit', 'Write', 'MultiEdit')
RULE_TEXT = re.compile(r'/valuation/(?:RULES\.md|already_answered\.md|rules_detail/[^/]+\.md)$')


def in_rules(tool, inp):
    """For an edit of the project's rule texts: the sentence that says what he ordered without his words, or None. Only what is new counts."""
    if tool not in FILES or not RULE_TEXT.search(str(inp.get('file_path') or '')): return None
    if tool == 'Write':
        try:
            with open(inp['file_path'], encoding='utf-8') as f: old = f.read()
        except OSError: old = ''
        pairs = [(old, str(inp.get('content') or ''))]
    else: pairs = [(str(e.get('old_string') or ''), str(e.get('new_string') or '')) for e in inp.get('edits') or [inp]]
    for old, new in pairs:
        for s, spans in sentences(flat(new)):
            if ORDER.search(s) and not spans and norm(s) not in norm(flat(old)): return s.strip()
    return None


def paraphrase(s):
    return ('HIS ORDER IN CLAUDE\'S WORDS (Kilian 2026-12-24 "YOU CANNOT BE TRUSTED TO FAITHFULLY REPRESENT MY WORDS"): "' + s[:200] + '" says what he '
            'ordered and carries none of his words. Quote them exactly, with every condition he set, the message id and what he was answering, and write '
            'what Claude adds to them as Claude\'s.')


def old_text(tool, inp):
    if tool == 'mcp__memory__memory_str_replace': return inp.get('old_str') or ''
    try:
        import rule_check
        return rule_check.cached(str(inp.get('path') or '')) or ''
    except Exception: return ''


def text_of(tool, inp):
    if tool in MEMORY: return inp.get('new_str') if tool.endswith('str_replace') else inp.get('content')
    return brief(inp)


BREAK = re.compile(r'(?<=[.!?])"?\s+(?=[A-Z0-9"*-])')
OPENS = re.compile(r'^[\s>*+-]*(?:\d+[.)]\s*)?"')


def layout(t):
    """The text's lines as a reader takes them: a quote that runs over line ends (within its paragraph) is one line, and quotes or
    quoted bullets under a line ending ":" carry that line, so 'His words:' above a list introduces every quote in it."""
    ls, out, i = t.split('\n'), [], 0
    while i < len(ls):
        l = ls[i]
        if l.count('"') % 2:
            j = i + 1
            while j < len(ls) and ls[j].strip() and ls[j].count('"') % 2 == 0: j += 1
            if j < len(ls) and ls[j].strip(): l, i = ' '.join(x.strip() for x in ls[i:j + 1]), j
        out.append(l); i += 1
    lead, res = '', []
    for l in out:
        if OPENS.match(l): res.append(f'{lead} ' + l[l.index('"'):] if lead else l)
        else:
            res.append(l)
            if l.strip(): lead = l.strip() if re.search(r':[*_\s]*$', l) else ''
    return res


def sentences(t):
    """[(sentence, [(start, end) of each quote in it])]. Quotes are found on the whole line first and never split, so a quote of
    several sentences stays one quote."""
    out = []
    for line in layout(t):
        qs = [m.span() for m in QUOTE.finditer(line)]
        mask = line
        for a, b in qs: mask = mask[:a + 1] + 'x' * (b - a - 3) + mask[b - 2:]  # inside a quote: only its last character, so a break after it still shows
        start = 0
        for e in [m.end() for m in BREAK.finditer(mask)] + [len(line)]:
            if line[start:e].strip(): out.append((line[start:e], [(a - start, b - start) for a, b in qs if start <= a < e]))
            start = e
    return out


MARK = r'(\bhe was (?:answering|replying to)\s*:\s*)'
ANSWERED = r'(\b(?:he|Kilian) (?:was|is) (?:answering|replying to)\b(?:(?!\b(?:said|says|wrote|answered|replied|added|asked)\b)[^".!?\n])*)'


def without_answered(text, msgs):
    """The text with what follows 'He was replying to:' / 'He was answering:' cut out: Claude's line or the sender's, not his words."""
    for r in {replied_to(b) for b in msgs.values()} - {''}:
        line = r'\s+'.join(map(re.escape, flat(r).split()))
        text = re.sub(MARK + r'"?' + line + r'"?', r'\1', text, flags=re.I)
        text = re.sub(ANSWERED + '"' + line + '"', r'\1', text, flags=re.I)  # the known line, whole, in whatever words he is said to answer it
    return re.sub(MARK + r'"[^"\n]*"', r'\1', text, flags=re.I)


def holds(q, own): return re.search(r'(?<!\w)' + re.escape(q) + r'(?!\w)', own) is not None


def titles(path):
    """The titles of the project's threads, as a server listing in this session's record shows them."""
    out, asked = set(), set()
    try: f = open(path, encoding='utf-8')
    except (OSError, TypeError): return out
    with f:
        for l in f:
            if 'list_threads' not in l and not any(i in l for i in asked): continue
            try: c = (json.loads(l).get('message') or {}).get('content')
            except (ValueError, AttributeError): continue
            for b in c if isinstance(c, list) else []:
                if not isinstance(b, dict): continue
                if b.get('type') == 'tool_use' and b.get('name') == 'mcp__hearthbot__list_threads': asked.add(str(b.get('id')))
                if b.get('type') != 'tool_result' or b.get('tool_use_id') not in asked: continue
                x = b.get('content'); x = x if isinstance(x, str) else ' '.join(str(y.get('text') or '') for y in x or [] if isinstance(y, dict))
                for t in re.findall(r'"title":\s*("(?:[^"\\]|\\.)*")', x): out.add(norm(flat(json.loads(t))).strip(' .!?;,:'))
    return out - {''}


NAMED = re.compile(r'\b(?:threads?|chat) ?$', re.I)
NAMED_AFTER = re.compile(r' ?(?:threads?\b|chat\b|\(?<?(?:#|https?://\S*)?cmsg_\w+)', re.I)


def names_thread(q, before, after, known):
    """Is this quote the name of a thread: the exact title of one, called a thread or given with its id right beside it?"""
    return q in known and bool(NAMED.search(before) or NAMED_AFTER.match(after))


def find(tool, inp, msgs, known=()):
    """(quotes of his that travel without what he answered: [(quote, {id: body})], sentences that credit him with no quote)"""
    text = flat(text_of(tool, inp))
    whole, old = norm(text), norm(flat(old_text(tool, inp))) if tool in MEMORY else ''
    att = inp.get('context_message_ids') or []
    att = set(([att] if isinstance(att, str) else list(att)) + [str(inp.get('message_id') or '')])
    own = {i: own_words(b) for i, b in msgs.items()}
    bare, credit, any_quote = [], [], False
    each = tool in MEMORY   # a note keeps for good: a quote in one sentence does not carry the next one's claim
    for s, spans in sentences(without_answered(text, msgs)):
        if not HIM.search(s): continue
        quoted = False
        for a, b in spans:
            q = norm(s[a + 1:b - 1]).strip(' .!?;,:')
            if not q or (old and q in old): continue
            before = s[:a]
            said = bool(LEAD.search(before) or re.match(r'\s*\(Kilian\b', s[b:])) and not WAS_TOLD.search(before)
            hit = {i: msgs[i] for i, o in own.items() if holds(q, o)}
            if not said and len(hit) != 1 and not any(whole_clauses(q, b) for b in hit.values()): continue
            if not hit and names_thread(q, before, s[b:], known): continue
            any_quote = quoted = True
            if att & set(hit) or any(a and a not in msgs for a in att): continue  # attached; or attached and not known here: the server shows it
            if any(i in text and (norm(replied_to(b)) in whole if replied_to(b) else ANSWERING.search(text)) for i, b in hit.items()): continue
            if q not in [x for x, _ in bare]: bare.append((q, hit))
        if SAID.search(s) and not (each and quoted) and not (old and norm(s) in old): credit.append(s.strip())
    return bare, (credit if each else [] if any_quote or att - {''} else credit)


def refusal(tool, bare, known=()):
    out = ['HIS WORDS WITHOUT WHAT HE WAS ANSWERING (Kilian 2026-12-22 "I WROTE THAT ABOUT COMPUTING BACKWARDS LOOKING STATS NOT FOR '
           'VALUATION"): this quotes him, and the reader cannot see what he was talking about.']
    for q, hit in bare:
        if not hit:
            out.append(f'- "{q}": in no message of his that this session holds. Read the message (read_messages_by_id or read_thread) and quote it exactly. If these are not his words, take the quote marks off.')
            if q in known: out.append(f'  If you mean the thread of that name, write it so: the thread "{q}".')
            continue
        for i, b in sorted(hit.items()):
            r = replied_to(b)
            out.append(f'- "{q}" is in {i}. ' + (f'He was replying to: "{r}"' if r else 'It is not marked as a reply: look at what came before it in its thread.'))
    out.append('First read whether he was talking about the subject you use it for. If not, take it out or say what it was about. Then '
               + ('' if tool in MEMORY else 'attach the message that holds these words (context_message_ids), or, where it cannot be attached, ')
               + 'write its message id and the line \'He was replying to: "..."\' in full (for a message that is no reply: '
                 '\'He was answering: <the question or post>\').')
    return '\n'.join(out)


def check(tool, inp, path=None, msgs=None):
    """(refusal or None, note or None)"""
    if tool in FILES:
        s = in_rules(tool, inp)
        return (paraphrase(s) if s else None), None
    if tool not in MEMORY and not HANDOFF.match(tool): return None, None
    text = text_of(tool, inp) or ''
    if not HIM.search(text): return None, None
    msgs = his_messages(path) if msgs is None else msgs
    known = titles(path) if path else ()
    bare, credit = find(tool, inp, msgs, known)
    if bare: return refusal(tool, bare, known), None
    told = [c for c in credit if ORDER.search(c)] if tool in MEMORY else []
    if told: return paraphrase(told[0]), None
    if credit:
        return None, ('thread-guard note: this says Kilian said, chose or wants something and carries none of his words: "' + credit[0][:200] +
                      '". If the reader will act on it, quote him and attach the message, so they see what he was answering.')
    return None, None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r, n = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))
    elif n: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': n}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'his_words_check error: {e}\n')
