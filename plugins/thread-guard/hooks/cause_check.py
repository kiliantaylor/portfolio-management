#!/usr/bin/env python3
"""A stated cause must come from what the session saw (Kilian 2026-12-18, after a session explained a tool refusal from a guess,
"That card was posted from the chat itself, so it can't be reshown", when the tool had said "this names a message that is not a
thread's decision card": "i asked you to not lie; why did this still happen", "fix", "be general for the umpteenth time";
standing rule NEVER AN INCORRECT NUMBER OR FACT, 12-17).

Any sentence in a post, card, checklist, doc, hand-off or relay that gives the cause of something (why it failed, was refused,
can't be done, or happened: "because", "due to", "caused by", "the reason was", ", so it can't", "that's why", "X refused:
it ...") passes only when its cause is backed by this session's own record:
  - FAILURES (the effect is a refusal, failure, error, block, or a can't / won't / couldn't): the cause matches the text of an
    error or refusal this session actually got back (an is_error tool result, or a result that reports an error), or the
    sentence (or the one next to it) quotes three or more words of a tool result verbatim. A diagnosis beyond the error's own
    words ("because I passed the chat copy's id") passes when the error is quoted beside it.
  - ANYTHING ELSE THAT HAPPENED: the cause's words appear together (within a short span) in some tool result or wake
    (Kilian's messages, relays) of this session, or the sentence quotes one verbatim, or cites a link.
"Matches" means most of the cause's content words (all of them for a short cause) occur within WINDOW words of each other in
one source. Not checked: Kilian's cited words, quoted text and code, questions, conditionals, forward-looking reasons ("I'd
keep X because ...", "pick if"), a reason for a choice the session made ("I used X because ..."), a cause that is Kilian's own
request ("because you asked"), sentences that talk about causes or this rule, and a cause with no content words ("because of
that"). Results of the thread-reading tools are not sources (a session's own earlier post can't back itself). With no session
record at all (a replayed server answer) nothing is judged. Saying the cause isn't known ("the error didn't say why") is never
refused. Its own PreToolUse hook (hooks.json) on posts, cards, checklists, docs, hand-offs, relays and PR descriptions, so
no other check's override lifts it. No override.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_cause_check.py
"""
import bisect, json, math, os, re

I = re.I
WINDOW = 40          # words: a cause's words must sit within this many words of one anchor in one source
QUOTE_MIN = 3        # words in a quote that counts as quoting a tool result

# ---- what a sentence is explaining --------------------------------------------------------------------------------------
FAIL = re.compile(r"\b(?:refus\w*|reject\w*|denied|deny|denies|block(?:ed|s)?|fail\w*|error\w*|broke|broken|crash\w*|timed?\s+out|"
                  r"wouldn't|won't|couldn't|(?:can't|cannot|can\s+not)\s+be|wasn't\s+able|unable|not\s+(?:allowed|permitted|possible)|"
                  r"didn't\s+(?:work|go\s+through|run|load|open|post|send|save|show|land|pass)|went\s+wrong)\b", I)
PAST = re.compile(r"\b(?:\w{3,}ed|was|were|went|came|fell|rose|got|made|took|broke|ran|left|sent|hit|did|didn't|happened|became|"
                  r"began|grew|led|lost|paid|sold|won|saw|said|told|wrote|kept|held|cut|set|put|moved|dropped|slipped|jumped)\b"
                  r"|\b(?:is|are)\s+(?:now\s+)?(?:down|up|higher|lower|gone|missing|wrong|different|stale|off|empty|late)\b", I)
FORWARD = re.compile(r"\b(?:should|would|will|recommend\w*|suggest\w*|prefer\w*|pick\s+if|i'd|we'd|let's|plan\w*|going\s+to|"
                     r"keep|keeps|worth)\b", I)
OWN_CHOICE = re.compile(r"\b(?:i|we)\s+(?:\w+\s+)?(?:chose|choose|picked|pick|went\s+with|used|use|kept|set|decided|left|"
                        r"skipped|dropped|added|made|wrote|put|built|took|named|moved|split|capped|limited)\b", I)
COND = re.compile(r"(?:^|\W)(?:if|unless|whether|when(?:ever)?|in\s+case)\b", I)
META = re.compile(r"\b(?:explanations?|explain\w*|stated\s+causes?|causes?\s+(?:of|for|in|it\s+gives)|this\s+(?:check|rule)|"
                  r"cause_check|grounded|backed\s+by|unverified)\b", I)
KILIAN_ASK = re.compile(r"^\W*(?:you|kilian|he)\s+(?:\w+\s+)?(?:asked|said|wanted|want|picked|chose|told|requested|approved|"
                        r"answered|tapped)\b", I)

# ---- where the cause sits ------------------------------------------------------------------------------------------------
AFTER = re.compile(r"\b(?:because(?:\s+of)?|due\s+to|owing\s+to|caused\s+by|as\s+a\s+result\s+of|thanks\s+to|"
                   r"the\s+reason\s+(?:is|was|being)(?:\s+that)?|since)\b", I)
SINCE_TIME = re.compile(r"\s*(?:then|\d|last|early|late|yesterday|today|tonight|this|that\s+(?:day|time|point)|launch|"
                        r"the\s+(?:start|open|close|print|morning|evening|week|day|last|first|launch|update|fix|change|merge)|"
                        r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*|(?:mon|tues|wednes|thurs|fri|satur|sun)day)", I)
BEFORE = re.compile(r"(?:,|;|\u2014|\s-)\s*(?:and\s+)?(?:so|which\s+is\s+why|that's\s+why|that\s+is\s+why|this\s+is\s+why|hence|"
                    r"therefore)\b", I)
LEAD = re.compile(r"^\W*(?:that's|that\s+is|this\s+is|which\s+is)\s+why\b", I)
# ", so it can't be reshown": after "so", a subject and a failure verb (a design consequence like ", so a check-in can't carry
# found work" or ", so one lost tick leaves prices stale" is not an explanation of a failure that happened)
SO_FAIL = re.compile(r"\s*(?:it|that|this|they|he|the\s+(?:\w+\s+){0,3}?\w+|its\s+\w+|my\s+\w+)\s+(?:\w+\s+)?"
                     r"(?:(?:can't|cannot)\s+be|couldn't|won't|wouldn't|wasn't|weren't|didn't|was\s+(?:refused|rejected|blocked|denied)|"
                     r"were\s+(?:refused|rejected|blocked|denied)|failed|refused|rejected|errored|broke)\b", I)
# a reason for a choice ("X instead of Y, because ...", own-choice notes) and a "Tried:" part (cant_check's, with its reviewer)
# are not explanations of something that happened (12-18 replay of saved posts: 14 of 37 detected sentences were these)
CHOICE_NOTE = re.compile(r"\binstead\s+of\b|^\W*(?:on\s+my\s+own|own\s+choices?|tried)\s*:", I)
# how a system behaves in general ("Repeats are still blocked, because ...", "every start comes from ...") is not an event
STANDING = re.compile(r"\b(?:still|always|every|any|only|never|whenever|each|from\s+now\s+on)\b", I)
COLON = re.compile(r"\b(?:refused|rejected|failed|errored|blocked|denied|broke)\b[^:.\n]{0,40}:\s*"
                   r"((?:it|the|that|this|they|i|we|its)\b[^.\n]*\b(?:is|was|were|had|has|did|didn't|wasn't|isn't|can't|got|"
                   r"named|passed|came|went|used)\b[^.\n]*)", I)

# ---- words ---------------------------------------------------------------------------------------------------------------
STOP = set("""a about above after again against all also am an and any are aren't as at be because been before being below
between both but by can could did didn't do does doesn't doing don't down during each few for from further had hadn't has
hasn't have haven't having he her here hers herself him himself his how i i'd i'll i'm i've if in into is isn't it it's its
itself just let's me more most my myself no nor not now of off on once only or other ought our ours ourselves out over own
same she should so some such than that that's the their theirs them themselves then there there's these they they'd they're
this those through to too under until up very was wasn't we we'd we're were weren't what what's when where which while who
whom why will with won't would wouldn't you your yours yourself one ones thing things something anything still even already
really actually just get got gets via per yet ago instead rather""".split())
GENERIC = set("""tool tools call calls called message messages thread threads session sessions reason reasons cause caused
due result way time times part step steps work worked working""".split())
WORD = re.compile(r"[a-z0-9][a-z0-9'_.%-]*[a-z0-9%]|[a-z0-9]")
URL = re.compile(r"https?://\S+", I)

ERRORISH = re.compile(r"\b(?:error|errors|refused|refusal|denied|rejected|failed|failure|not\s+allowed|invalid|exception|"
                      r"traceback|forbidden|not\s+found|timed\s+out|exit\s+code\s+[1-9]|blocked|cannot|can't|unable|"
                      r"permission|REFUSED|WAKE\s+LOG)\b", I)
POST_TOOLS = re.compile(r"^mcp__hearthbot__(?:post_message|edit_message|request_decision|post_widget|update_progress_checklist|"
                        r"rename_thread|message_coordinator|message_thread|start_thread|post_thread_card)$|"
                        r"^mcp__claude-code-remote__send_message$|^mcp__Claude_Docs__(?:batch|update)$")
READ_BACK = re.compile(r"^mcp__hearthbot__(?:read_thread|read_project_chat|read_messages_by_id|list_threads|"
                       r"read_original_project_chat)$")


def _norm(t):
    return (t or '').replace('\u2019', "'").replace('\u2018', "'").replace('\u201c', '"').replace('\u201d', '"')


def stem(w):
    w = w.strip("'.-").lower()
    if w.endswith("'s"): w = w[:-2]
    for suf, rep in (('ies', 'y'), ('ing', ''), ('ed', ''), ('es', ''), ('s', '')):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[:-len(suf)] + rep
    return w


def words(t):
    """Content-word stems of a text, in order (numbers kept)."""
    return [stem(w) for w in WORD.findall(_norm(t).lower()) if w not in STOP]


def content(t):
    return {w for w in words(t) if w and w not in GENERIC and (len(w) >= 3 or w[0].isdigit())}


# ---- the session's record ------------------------------------------------------------------------------------------------
def _lines(path):
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                try: yield json.loads(line)
                except ValueError: continue
    except OSError: return


def _text(c):
    if isinstance(c, str):
        try:
            d = json.loads(c)
            if isinstance(d, dict): return '\n'.join(str(v) for v in d.values() if isinstance(v, (str, int, float)))
        except ValueError: pass
        return c
    if isinstance(c, list): return '\n'.join(_text(b.get('text') if isinstance(b, dict) else b) for b in c)
    if isinstance(c, dict): return _text(c.get('text') or json.dumps(c))
    return '' if c is None else str(c)


def sources(path):
    """(all, errors): texts this session saw. all = every tool result (thread-reading tools left out) and every user line (the
    wakes); errors = the results that are errors or report one."""
    if not path: return None, None
    main = path.split('/subagents/')[0]
    main = main if main.endswith('.jsonl') else main + '.jsonl'
    files = [main]
    sub = main[:-len('.jsonl')] + '/subagents'
    if os.path.isdir(sub): files += [os.path.join(sub, f) for f in sorted(os.listdir(sub)) if f.endswith('.jsonl')]
    if not any(os.path.exists(f) for f in files): return None, None
    names, A, E = {}, [], []
    for f in files:
        for d in _lines(f):
            m = d.get('message') or {}
            c = m.get('content')
            if isinstance(c, str):
                if d.get('type') == 'user': A.append(c)
                continue
            for b in c if isinstance(c, list) else []:
                if not isinstance(b, dict): continue
                if b.get('type') == 'tool_use': names[b.get('id')] = b.get('name') or ''
                elif b.get('type') == 'tool_result':
                    n = names.get(b.get('tool_use_id'), '')
                    if READ_BACK.match(n): continue
                    t = _text(b.get('content'))
                    A.append(t)
                    if b.get('is_error') or ERRORISH.search(t): E.append(t)
                elif b.get('type') == 'text' and d.get('type') == 'user': A.append(b.get('text') or '')
    return A, E


class Index:
    def __init__(self, texts):
        self.pos = {}
        for k, t in enumerate(texts or []):
            for i, w in enumerate(words(t)):
                self.pos.setdefault(w, {}).setdefault(k, []).append(i)
        self.flat = None
        self.texts = texts or []

    def covered(self, ws, need):
        """True when `need` of the words ws occur within WINDOW words of one anchor in one source."""
        ws = [w for w in ws if w]
        if not ws or need <= 0: return True
        have = [w for w in ws if w in self.pos]
        if len(have) < need: return False
        have.sort(key=lambda w: sum(len(v) for v in self.pos[w].values()))
        anchors = have[:len(have) - need + 1]   # any window holding `need` of them holds one of these
        seen = 0
        for a in anchors:
            for k, ps in self.pos[a].items():
                for p in ps:
                    seen += 1
                    if seen > 20000: return False
                    n = 0
                    for w in have:
                        q = self.pos[w].get(k)
                        if not q: continue
                        j = bisect.bisect_left(q, p - WINDOW)
                        if j < len(q) and q[j] <= p + WINDOW: n += 1
                    if n >= need: return True
        return False

    def quoted(self, q):
        q = re.sub(r'\s+', ' ', _norm(q).lower()).strip(' .,;:')
        if len(q.split()) < QUOTE_MIN: return False
        if self.flat is None: self.flat = [re.sub(r'\s+', ' ', _norm(t).lower()) for t in self.texts]
        return any(q in t for t in self.flat)


# ---- the claims ----------------------------------------------------------------------------------------------------------
QUOTES = re.compile(r'"([^"\n]{3,})"|(?<![\w])\'([^\'\n]{8,})\'(?![\w])|`([^`\n]{3,})`')


def _strip(raw):
    t = _norm(raw)
    t = re.sub(r'```.*?```', ' ', t, flags=re.S)
    t = re.sub(r'<cited\b.*?</cited>', ' ', t, flags=re.S)
    t = re.sub(r'^\s*>.*$', ' ', t, flags=re.M)          # quoted lines
    t = re.sub(r'`[^`\n]*`', ' QUOTED ', t)
    t = re.sub(r'"[^"\n]{3,}"', ' QUOTED ', t)
    return t


def _sentences(raw):
    """[(stripped sentence, original sentence)] with the quotes kept in the original for the quote route."""
    orig = re.split(r'(?<=[.!?])\s+|\n+', _norm(raw))
    return [(_strip(o), o) for o in orig if o.strip()]


def _quotes(s):
    return [next(g for g in m.groups() if g) for m in QUOTES.finditer(s)]


def _fail(effect):
    return bool(FAIL.search(effect))


def claims(raw):
    """[(sentence, effect, cause, failure?, k)] for each sentence that states a cause (k: its index among the sentences)."""
    out = []
    S = _sentences(raw)
    for k, (s, o) in enumerate(S):
        st = s.strip()
        if not st or st.endswith('?') or META.search(st) or CHOICE_NOTE.search(st): continue
        found = None
        m = LEAD.search(st)
        if m and k:
            found = (st[m.end():], S[k - 1][0])
        if not found:
            m = AFTER.search(st)
            if m:
                eff, cau = st[:m.start()], st[m.end():]
                if m.group(0).lower() == 'since' and (SINCE_TIME.match(cau) or not _fail(eff)): m = None
                else: found = (eff, cau)
        if not found:
            m = BEFORE.search(st)
            if m and SO_FAIL.match(st[m.end():]): found = (st[m.end():], st[:m.start()])
        if not found:
            m = COLON.search(st)
            if m: found = (st[:m.start(1)], m.group(1))
        if not found: continue
        eff, cau = found
        cau = re.split(r'\s+(?:but|while|whereas|and\s+(?:then|now|so))\s+', cau, maxsplit=1)[0]
        if COND.search(eff) or COND.match(cau): continue
        if STANDING.search(eff): continue
        fail = _fail(eff)
        if not fail:
            if not PAST.search(eff): continue
            if FORWARD.search(eff) or OWN_CHOICE.search(eff): continue
        if FORWARD.search(eff) and not fail: continue
        if OWN_CHOICE.search(eff) and not fail: continue
        if KILIAN_ASK.search(cau): continue
        if not content(cau.replace('QUOTED', ' ')): continue
        out.append((st, eff.strip(), cau.strip(), fail, k))
    return out


def problems(raw, path=None):
    cs = claims(raw)
    if not cs: return []
    A, E = sources(path)
    if A is None: return []
    S = _sentences(raw)
    ia, ie = Index(A), Index(E)
    has_kilian = any('author="Kilian"' in t or "author='Kilian'" in t for t in A)
    out = []
    for st, eff, cau, fail, k in cs:
        near = ' '.join(o for _, o in S[max(0, k - 1):k + 2])
        if any(ia.quoted(q) for q in _quotes(near)) or URL.search(S[k][1]): continue
        ws = sorted(content(cau.replace('QUOTED', ' ')))
        n = len(ws)
        if fail:
            need = n if n <= 3 else math.ceil(0.7 * n)
            if ie.covered(ws, need): continue
            out.append(f'{st[:160]!r}: the cause ("{cau[:90]}") is not in any error or refusal this session got back')
        else:
            if has_kilian and re.search(r'\b(?:you|kilian)\b', cau, I) and ia.covered(ws, max(1, n - 1)): continue
            need = n if n <= 2 else math.ceil(0.6 * n)
            if ia.covered(ws, need): continue
            out.append(f'{st[:160]!r}: the cause ("{cau[:90]}") is not in anything this session read (tool results, wakes)')
    return out


HOW = ('Before giving a cause, check it: read the actual error or refusal text, the log, the data or the source, and either quote '
       'its own words (three or more, in quotes) beside your explanation or state the cause in the words it uses. If you have '
       'not found the cause yet, say so plainly ("the tool refused with \\"...\\"; I don\'t know why yet") and go find it. A '
       'guess, even marked "probably", is not a cause.')


STATE_HOW = ('Read each one first, in this turn (gh api repos/<owner>/<repo>/pulls/N for a PR, read_thread for a thread), and '
             'state what that read shows; a status label in a thread list is not a read. No override.')


def message(raw, path=None):
    sp = state_problems(raw, path)
    sm = ('UNREAD STATE (Kilian 2026-12-18 "yo this seriously cannot keep happening", after threads were called ready to merge '
          'from their list labels alone): ' + '; '.join(sp[:3]) + '. ' + STATE_HOW) if sp else ''
    p = problems(raw, path)
    if not p: return sm or None
    return (sm + ' ' if sm else '') + ('UNVERIFIED CAUSE (Kilian 2026-12-18, after a refusal was explained from a guess: "i asked you to not lie; why did '
            'this still happen", "fix", "be general for the umpteenth time"; standing rule never an incorrect number or fact, '
            '12-17): ' + '; '.join(p[:3]) + '. ' + HOW + ' No override.')


# ---- claims about the state of work (Kilian 2026-12-18 "yo this seriously cannot keep happening", after three threads were
# called ready with "merging each is one short step" from their list labels alone: two had nothing to merge, one was paused)
STATE = re.compile(r"\b(?:ready|merged|mergeable|fixed|done|finished|complete[d]?|passing|passes|passed|green|failing|landed|"
                   r"resolved|closed|paused|held|blocked|stuck|waiting\s+(?:on|for)|nothing\s+(?:to\s+\w+|left|needs?\s+you)|"
                   r"one\s+(?:short\s+|quick\s+|small\s+)?step|(?:only|just)\s+needs?|needs?\s+you|up\s+to\s+date)\b", I)
PR_REF = re.compile(r"\b(?:PR|pull\s+request)\s*#?(\d+)\b|(?<![\w/])#(\d{1,5})\b(?!\w)|/pull/(\d+)\b", I)
THREAD_REF = re.compile(r"\(#(cmsg_\w+)")
SINGULAR = re.compile(r"\b(?:the|that|your|my|its|their)\s+(?:\w+\s+)?(PR|pull\s+request|thread)\b(?!s)", I)
PLURAL = re.compile(r"\b(?:(\d+|two|three|four|five|six|seven|eight|nine|ten|both|all|these|those|the|each|every)\s+)?"
                    r"(?:\w+\s+){0,2}?(threads|PRs|pull\s+requests)\b", I)
NUM = {'two': 2, 'both': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10}
STATE_SKIP = re.compile(r"\b(?:will|i'll|we'll|once|after|until|unless|if|should|would|could|i'm|we're|let\s+me|about\s+to|"
                        r"this\s+thread|claims?\s+about|state\s+claims?)\b|\?\s*$", I)


def reads(path):
    """(PR numbers, thread ids) this session read since its last logged wake: a gh call naming pulls/N or a result listing
    pull numbers, read_thread / read_messages_by_id. A thread list's status labels are not a read of the thread."""
    if not path: return None
    main = path.split('/subagents/')[0]
    main = main if main.endswith('.jsonl') else main + '.jsonl'
    rows = list(_lines(main))
    if not rows: return None
    last = max((k for k, d in enumerate(rows) if d.get('type') == 'user' and isinstance((d.get('message') or {}).get('content'), str)
                and '<wake' in d['message']['content']), default=0)
    prs, threads, uses = set(), set(), {}
    for d in rows[last:]:
        for b in (d.get('message') or {}).get('content') or [] if not isinstance((d.get('message') or {}).get('content'), str) else []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use':
                n, inp = b.get('name') or '', b.get('input') or {}
                if POST_TOOLS.match(n): continue
                uses[b.get('id')] = n
                j = json.dumps(inp)
                prs.update(re.findall(r"pulls?/(\d+)\b", j))
                if n in ('mcp__hearthbot__read_thread',) and inp.get('thread_id'): threads.add(inp['thread_id'])
                if n == 'mcp__hearthbot__read_messages_by_id': threads.update(inp.get('message_ids') or [])
            elif b.get('type') == 'tool_result' and uses.get(b.get('tool_use_id')) == 'Bash':
                t = _text(b.get('content'))
                prs.update(a or c for a, c in re.findall(r'"number":\s*(\d+)|/pull/(\d+)', t))
    return prs, threads


def state_problems(raw, path=None):
    R = reads(path)
    if R is None: return []
    prs, threads = R
    out = []
    for s, o in _sentences(raw):
        st = s.strip()
        if not st or not STATE.search(st) or STATE_SKIP.search(st) or CHOICE_NOTE.search(st) or META.search(st): continue
        miss = []
        nums = {a or b or c for a, b, c in PR_REF.findall(o)}
        miss += [f'PR {n}' for n in sorted(nums - prs)]
        ids = set(THREAD_REF.findall(o))
        miss += [f'the linked thread {i[:14]}...' for i in sorted(ids) if not any(i.startswith(t) or t.startswith(i) for t in threads)]
        if not nums and not ids:
            for m in PLURAL.finditer(st):
                w = (m.group(1) or '').lower()
                need = int(w) if w.isdigit() else NUM.get(w, 1)
                kind = m.group(2).lower()
                have = len(threads) if kind == 'threads' else len(prs)
                if have < need: miss.append(f'{need} {kind} (read this turn: {have})')
            for m in SINGULAR.finditer(st):
                kind = 'thread' if m.group(1).lower() == 'thread' else 'PR'
                if not (threads if kind == 'thread' else prs): miss.append(f'the {kind} (none read this turn)')
        if miss: out.append(f'{st[:160]!r}: states where {", ".join(miss)} stand without reading them this turn')
    return out


HANDOFF_KEYS = ('text', 'message', 'prompt', 'brief', 'instructions', 'note')


def text_of(tool, inp):
    """The words of a checked call that people or other sessions read ('' for any other call)."""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if tool == 'Bash':
        import weak_spot_check as WS
        return WS.pr_body(str(inp.get('command') or ''))
    if POST_TOOLS.match(tool or '') and not re.search(r'message_coordinator|message_thread|send_message|start_thread', tool):
        import wording_check as W
        return '\n'.join(W.strings(inp))
    if re.search(r'message_coordinator|message_thread|send_message|start_thread|create_thread|new_thread|spawn_thread', tool or ''):
        return '\n'.join(str(inp.get(k) or '') for k in HANDOFF_KEYS)
    return ''


def hook():
    import sys
    try: ev = json.load(sys.stdin)
    except ValueError: return
    tool, inp = ev.get('tool_name') or '', ev.get('tool_input') or {}
    text = text_of(tool, inp)
    if not text.strip(): return
    r = message(text, ev.get('transcript_path'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                   'permissionDecisionReason': r}}))


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 1:
        try: hook()
        except Exception as e: sys.stderr.write(f'cause_check error: {e}\n')
    elif len(sys.argv) > 2 and sys.argv[1] == 'draft':
        txt = open(sys.argv[2], encoding='utf-8').read()
        path = sys.argv[3] if len(sys.argv) > 3 else None
        print(message(txt, path) or 'OK')
    else: print(__doc__)
