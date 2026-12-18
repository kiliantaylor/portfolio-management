#!/usr/bin/env python3
"""Found work names what live thing it can change before any session hands it on (Kilian 2026-12-16 9:17 PM ET, after a thread
was started on a test failure in Credo's Dec 1 round, which the Dec 11 round had replaced and which touched nothing live: "I need
you to reason for like five seconds", then "CODE").

PreToolUse, no override. A hand-off of found work (work a thread, check, audit or nightly turned up, not Kilian's own ask) is:
  - the coordinator starting a thread: mcp__hearthbot__start_thread (and create_/new_/spawn_thread);
  - a thread asking the coordinator for a new thread: mcp__hearthbot__message_coordinator whose text asks for a thread;
  - work passed to another thread or session: mcp__hearthbot__message_thread / mcp__claude-code-remote__send_message whose text
    hands over work (new thread, take this on, found, turned up, failed, flagged by a check ...).
  - work set up for later (Kilian 2026-12-17 "why" on scheduled tasks being left out): a scheduled task or reminder
    (create_trigger, update_trigger with a new prompt, send_later, fire_trigger with text that hands over work, and the
    CronCreate / ScheduleWakeup / RemoteTrigger tools). Its prompt is checked the same way, since it starts that work later
    with no one looking.
Not checked (Kilian 2026-12-17 "don't let this happen then": no false blocks on his asks or on check-ins):
  - Kilian's ask, proven by the project server, never by anything a session holds (Kilian 2026-12-17 "fix" on a session being
    able to forge a record it keeps, since it can edit its own checks): a hand-off on a tool whose server checks attached
    messages (message_coordinator, message_thread, a thread-start tool: context_message_ids, "if any id is refused, nothing is
    sent") attaches his message AND quotes one or more of its whole sentences or clauses in quotation marks, so the receiver, outside this session,
    gets the server's copy of his words beside the quote (an unrelated message of his does not count: the quote must be in
    the attached message's text as the server returned it to this session). A scheduled task (no tool there checks
    attachments) counts as his ask only when its prompt carries a quote this session already sent, server-checked that way,
    to the coordinator or a thread. Nothing else counts: no file record, named ids, wake lines, quotes alone or markers.
  - a check-in: a scheduled task, reminder or message that names no new work (status, resume, "check whether it finished")
    and hands over nothing found (no "found", "turned up", "flagged by the nightly", "new thread" ...); a PR / CI follow-up
    may also fix or re-run what fails there. "Continue" or "resume" in front of new work is not a check-in.
Every other hand-off is refused unless:
  1. it carries a line "Live impact: ..." that names a live thing (a research target, the live book, trades or sizing, the
     Price Targets page or another live page, a Sheet, the nightly or another live job, a round in progress, the checks every
     session runs) and why the work can change it (because / so / feeds / moves / blocks ...);
  2. that line does not say nothing live is touched, or point only at superseded, old or finished work;
  3. the rounds it names (SYM or company name + a date, e.g. "Credo's Dec 1 round", "CRDO 12-01") are not all superseded: a
     round dated before the name's live round (newest runs/<date>/SYM/result.json research_as_of) is superseded; the live round
     and rounds after it (in progress) are not. Names come from valuation/data/cik_map.json (ticker, or the company name's
     first word); only the named rounds' files are read. Skipped when the project folder cannot be read.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_found_work_check.py
"""
import glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stop_order

VAL = os.environ.get('FOUND_WORK_VAL_DIR', '/mnt/project-files/valuation')
I = re.I
STARTS = re.compile(r'^mcp__hearthbot__(?:start_thread|create_thread|new_thread|spawn_thread)$')
ASK_THREAD = re.compile(r'\b(?:new|separate|own|another|fresh|dedicated)\s+thread\b|\b(?:start|open|spin up|kick off|create)\s+(?:a\s+)?'
                        r'(?:new\s+)?thread\b|\bthread\s+(?:for|to)\s+(?:fix|investigat|look|chas|handl|dig)', I)
HANDOVER = re.compile(r'\b(?:new|separate|own)\s+(?:thread|task|piece of work)\b|\btake\s+(?:this|it|that)\s+on\b|\bpick\s+(?:this|it|that)\s+up\b'
                      r'|\bsubtask\b|\b(?:i|we)\s+found\b|\bfound\s+(?:a|an|that|this|by|in)\b|\bturned up\b|\b(?:audit|nightly|check|test|review)\s+(?:found|showed|caught|spotted)\b|\b(?:test|check|audit|nightly)\s+'
                      r'(?:failure|failed|fails|flagged|turned)\b|\bflagged by\s+(?:the\s+)?(?:nightly|audit|check|test|morning)', I)
LIVE_LINE = re.compile(r'^[\s*_>-]*live impact\s*[:\-]\s*(.+)$'
                       # or as its own sentence inside a paragraph, up to that sentence's end (12-17 replay: a scheduled task's
                       # "... at 6p\". Live impact: a new page Kilian uses because ..." was read as having no line)
                       r'|(?<=[.!?"\u201d])[ \t]+live impact\s*:\s*([^\n]+?[.!?])(?=\s|$)', I | re.M)
LIVE_THING = re.compile(r'\b(?:research target|target|price target|live book|book|trades?|sizing|sized|weights?|position|buy|sell|'
                        r'page|price targets page|sheet|nightly|live job|live run|live process|publish\w*|re-?mark|engine|'
                        r'live round|current round|round in progress|unfinished round|open round|update round|card|every '
                        r'(?:session|thread|update|round|name)|all (?:sessions|threads|names)|hooks?|checks?|gate|memory|'
                        r'scor\w*|accuracy|hit rate|calibrat\w*|forecast errors?)\b', I)
SCORING = re.compile(r'\b(?:scor\w*|accuracy|hit rate|calibrat\w*|forecast errors?|backtest\w*|post-?mortem)\b', I)  # reads old rounds on purpose
WHY = re.compile(r'\bbecause\b|\bsince\b|\bso\b|\bas\b|\bwhich\b|\bthat\b|\bfeeds?\b|\bmoves?\b|\bchanges?\b|\bblocks?\b|\bwould\b|'
                 r'\bcould\b|\bcan\b|\bdrives?\b|\bsets?\b|\bgoes into\b|\bread by\b|\bused by\b|\brefus\w+|\bstops?\b|->|\u2192|=>', I)
NOTHING = re.compile(r'^\s*(?:none|n/?a|nothing|no)\b|\b(?:nothing|none of it|no)\s+(?:is\s+)?live\b|\bnot live\b|\bno live\b|'
                     r"\b(?:doesn't|does not|won't|will not|can't|cannot)\s+(?:touch|change|move|affect)\b|\bsuperseded\b|"
                     r'\b(?:old|older|finished|closed|past|replaced|earlier|previous|historical)\s+(?:round|run|update|work|thread)s?\b', I)
SCORED_ROUNDS = re.compile(r'\b(?:old|older|finished|closed|past|replaced|earlier|previous|historical)\s+(?:round|run|update)s?\b', I)
MONTHS = {m: i + 1 for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'])}
DATE = re.compile(r'\b(?:(20\d\d)-(\d\d)-(\d\d)|(\d{1,2})[-/](\d{1,2})(?![-/]\d)|(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)'
                  r'[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?)\b', I)


def _texts(v):
    if isinstance(v, str): return [v]
    if isinstance(v, dict): return [t for k, x in v.items() if not re.search(r'(?:^|_)ids?$|uuid|session|cron|run_once|^at$|environment|model|'
                                                                             r'connectors|initiation|notifications', str(k)) for t in _texts(x)]
    if isinstance(v, list): return [t for x in v for t in _texts(x)]
    return []


def brief(inp): return '\n'.join(_texts(inp)).replace('\u2019', "'")


SCHEDULES = re.compile(r'^(?:mcp__claude-code-remote__(?:create_trigger|update_trigger|send_later|fire_trigger)|CronCreate|ScheduleWakeup|'
                       r'RemoteTrigger)$')
QUOTE = re.compile(r'["\u201c]([^"\u201d\n]+)["\u201d]')  # any length: whole_clauses decides, no length cutoff
BODY = re.compile(r'(<(?:message|cited)\b[^>]*>)(.*?)</(?:message|cited)>', re.S)


TAG = re.compile(r'<(?:message|cited)\b[^>]*>')
NEW_WORK = re.compile(r'\b(?:fix|investigat|look(?:ing)? into|dig|build|research|audit|stud(?:y|ies)|chase|trace|rework|rewrite|redo|'
                      r're-?run|implement|add(?:ing)? (?:a|an|the) (?:check|rule|test|driver)|model|debug|repair|patch|clean ?up|'
                      r'figure out|work out|explore|test (?:whether|if)|try|start|begin|kick off|launch|'
                      r'(?:new|another|fresh) (?:round|update|study|test|model|thread|build|run)|update (?:the |a |its |their )?(?:model|round|'
                      r'target|sheet|driver)|write (?:a|the) )\w*', I)
IN_FLIGHT = re.compile(r'\bPR\s*#?\d+|\bpull request\b|\bCI\b|\bchecks? (?:on|for) (?:the|this|my) (?:PR|branch)|\bthis (?:thread|session|task|'
                       r'round|run|job|update)\b|\bthe (?:round|run|job|update|merge) (?:in progress|underway|already running)\b|'
                       r'\b(?:resume|continue|carry on|pick up where|follow up on|status of|whether .{0,40} (?:merged|finished|landed|passed))\b', I)


def _norm(t): return re.sub(r'\s+', ' ', re.sub(r'[\u2018\u2019]', "'", t or '')).strip().lower()


VERIFIED = {  # tools whose server checks attached messages, and the fields it checks (coordinator, 2026-12-17: start_thread
    # takes message_id, the user message the thread starts on, and context_message_ids; the record holds only author "user"
    # messages, so a coordinator message attached there never counts)
    'mcp__hearthbot__message_coordinator': ('context_message_ids',), 'mcp__hearthbot__message_thread': ('context_message_ids',),
    'mcp__hearthbot__start_thread': ('message_id', 'context_message_ids'), 'mcp__hearthbot__create_thread': ('message_id', 'context_message_ids'),
    'mcp__hearthbot__new_thread': ('message_id', 'context_message_ids'), 'mcp__hearthbot__spawn_thread': ('message_id', 'context_message_ids')}
ASKS = os.path.join(os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log'), 'kilian_asks.jsonl')


def quotes(text):
    return [_norm(q).strip(' .!?;,:') for q in QUOTE.findall(text or '') if _norm(q).strip(' .!?;,:')]


# A quote ties a hand-off to his message when it is one or more of that message's own whole sentences or clauses, in his own
# words (not the lines he quotes back with ">"), and is not only an acknowledgement. No word-count cutoff (coordinator
# 2026-12-17: a made-up minimum is a self-made threshold, RULES 29).
ACK = {'ok', 'okay', 'k', 'kk', 'thanks', 'thank you', 'thx', 'ty', 'yes', 'yep', 'yeah', 'sure', 'cool', 'great', 'nice',
       'got it', 'sounds good', 'perfect', 'fine', 'np', 'no problem', 'lol', 'haha', 'wow', '\U0001f44d'}
EDGE = re.compile(r'[.!?;,:\n]')


def his_words(body):
    """His own lines of a message: without the lines he quotes back (">") and without HTML comments."""
    body = re.sub(r'<!--.*?-->', ' ', (body or '').replace('&lt;', '<').replace('&gt;', '>'), flags=re.S)
    return '\n'.join(l for l in body.split('\n') if not l.lstrip().startswith('>'))


def whole_clauses(q, body):
    """q is one or more whole sentences or clauses of body (starts and ends at a clause edge), and not only an acknowledgement."""
    t = re.sub(r'[ \t]+', ' ', re.sub(r'[\u2018\u2019]', "'", re.sub(r'[\u201c\u201d]', '"', his_words(body)))).lower()
    if not q or q in ACK: return False
    for m in re.finditer(re.escape(q), t):
        before, after = t[:m.start()].rstrip(' '), t[m.end():].lstrip(' ')
        if (not before or EDGE.match(before[-1])) and (not after or EDGE.match(after[0])): return True
    return False


def _bodies(ids):
    try:
        import kilian_log
        known = kilian_log.load()
    except Exception: known = {}
    return [known[i].get('body') or '' for i in ids if i in known]


def attached_quote(tool, inp, text):
    """The quote of his attached message this hand-off carries, '' if none: the field the server checks is set and a
    quote in the text is whole sentences or clauses of one attached message's text as the server returned it to this session."""
    ids = []
    for f in VERIFIED.get(tool, ()):
        v = inp.get(f)
        ids += [v] if isinstance(v, str) else list(v or [])
    if not ids: return ''
    bodies = _bodies(ids)
    return next((q for q in quotes(text) for b in bodies if whole_clauses(q, b)), '')


def _attached_ids(tool, inp):
    ids = []
    for f in VERIFIED.get(tool, ()):
        v = inp.get(f)
        ids += [v] if isinstance(v, str) else list(v or [])
    return [i for i in ids if i]


def _known():
    try:
        import kilian_log
        return kilian_log.load()
    except Exception: return {}


def unread_quote(tool, inp, text):
    """The quotes of a hand-off whose attached message this session has no server copy of yet ([] if none): it attached his
    message on a tool the server checks and quotes something in quotation marks, but at least one attached id was never read,
    so the quote cannot be matched now. It goes through and is matched once the session reads that message (verify_pending);
    a quote found in none of the attached messages is then refused until corrected (12-18 replay review: a hand-off quoting
    his "fix" was refused only because the coordinator had his message from its wake, not from a read)."""
    ids = _attached_ids(tool, inp)
    if not ids or all(i in _known() for i in ids): return []
    return [q for q in quotes(text) if q not in ACK]


PENDING = os.path.join(os.path.dirname(ASKS), 'kilian_asks_pending.jsonl')


def _pending():
    out = []
    try:
        for l in open(PENDING, encoding='utf-8'):
            try: out.append(json.loads(l))
            except ValueError: pass
    except OSError: pass
    return out


def verify_pending():
    """Refusal for a hand-off sent on a quote not yet matched to his message: the message is still unread, or now read and the
    quote is not whole sentences or clauses of it. Matched entries are dropped. '' when nothing is pending."""
    known, keep, why = _known(), [], ''
    for e in _pending():
        ids, qs = e.get('ids') or [], e.get('quotes') or []
        bodies = [known[i].get('body') or '' for i in ids if i in known]
        if any(whole_clauses(q, b) for q in qs for b in bodies): continue   # matched: proven like any other quote
        keep.append(e)
        missing = [i for i in ids if i not in known]
        if missing and not why:
            why = (f'an earlier hand-off quoted Kilian ({"; ".join(qs)[:120]!r}) from a message this session has not read: read '
                   f'{", ".join(missing)} with mcp__hearthbot__read_messages_by_id first, so the check can match the quote.')
        elif not missing and not why:
            why = (f'an earlier hand-off quoted Kilian ({"; ".join(qs)[:120]!r}), and those words are not whole sentences or clauses '
                   f'of the message it attached. Send the receiver a correction quoting his actual words, attaching the same message.')
            keep.pop()   # one refusal per misquote: the correction is the next hand-off
    try:
        if keep or _pending():
            os.makedirs(os.path.dirname(PENDING), exist_ok=True)
            with open(PENDING, 'w', encoding='utf-8') as f: f.writelines(json.dumps(e) + '\n' for e in keep)
    except OSError: pass
    return why



def sent_quotes():
    out = set()
    try:
        for l in open(ASKS, encoding='utf-8'):
            try: out.add(json.loads(l).get('quote'))
            except ValueError: pass
    except OSError: pass
    return out


def kilians_ask(tool, inp, text=''):
    """His ask, proven by the server: an attached message (checked by the server) that the text quotes; or, for a scheduled
    task, a quote this session already sent that way."""
    if attached_quote(tool, inp, text) or unread_quote(tool, inp, text): return True
    if SCHEDULES.match(tool):
        sent = sent_quotes()
        return any(q in sent for q in quotes(text))
    return False


def remember(d):
    """PostToolUse on a hand-off the server accepted: keep the quote of his attached message for scheduled tasks."""
    tool, inp = d.get('tool_name') or '', d.get('tool_input') or {}
    q = attached_quote(tool, inp, brief(inp))
    if not q:
        qs = unread_quote(tool, inp, brief(inp))
        if qs:
            os.makedirs(os.path.dirname(PENDING), exist_ok=True)
            with open(PENDING, 'a', encoding='utf-8') as f:
                f.write(json.dumps({'tool': tool, 'ids': _attached_ids(tool, inp), 'quotes': qs}) + '\n')
        return
    os.makedirs(os.path.dirname(ASKS), exist_ok=True)
    with open(ASKS, 'a', encoding='utf-8') as f: f.write(json.dumps({'tool': tool, 'quote': q}) + '\n')


PR_CI = re.compile(r'\bPR\s*#?\d+|\bpull request\b|\bCI\b|\bchecks? (?:on|for) (?:the|this|my) (?:PR|branch)\b', I)
CI_FIX = re.compile(r'^(?:fix|re-?run|repair|patch|debug|try)', I)


def check_in(text):
    """Hands over nothing found and names no new work; the one exception is a PR / CI follow-up that may fix or re-run what
    fails there ("re-check CI on PR 143, fix it if red"). "Continue" or "resume" in front of new work does not make it a check-in."""
    if hands_over(text) or asks_thread(text): return False
    work = [m.group(0) for m in NEW_WORK.finditer(text)]
    if not work: return True
    return bool(PR_CI.search(text)) and all(CI_FIX.match(w) for w in work)


MENTION = re.compile(r'\b(?:when|whenever|if|how|whether|once)\s+(?:you|we|i|a session|the coordinator|sessions?)\s+(?:\w+\s+){0,2}$', I)


THREAD_STATUS = re.compile(r"^'s\b|^\s*(?:,\s*\"[^\"\n]{1,80}\",?)?\s*(?:is|was|has|had|already|now)\b", I)  # "a new thread, "X", is now fixing it"
THREAD_REF = re.compile(r'\b(?:which|by|from|of|in|on)\s+(?:a\s+|an\s+|the\s+)?$', I)                      # "edited by another thread"


def asks_thread(text):
    """An ask for a thread, not a mention of one: not conditional ("when you start a thread, what is ..."), not a report on a
    thread that already exists ("a new thread, X, is now fixing that"), not a reference ("which thread", "by another thread").
    Replayed on real hand-offs 2026-12-17 (Kilian: "avoid false positives as much as false negatives")."""
    for m in ASK_THREAD.finditer(text):
        before, after = text[max(0, m.start() - 40):m.start()], text[m.end():m.end() + 90]
        if MENTION.search(before) or THREAD_STATUS.match(after): continue
        if m.group(0).lower().startswith('another') and THREAD_REF.search(before): continue
        return True
    return False


def hands_over(text):
    """HANDOVER wording, with the same exclusions for a thread that is only mentioned (asks_thread)."""
    for m in HANDOVER.finditer(text):
        if re.search(r'thread$', m.group(0), I):
            before, after = text[max(0, m.start() - 40):m.start()], text[m.end():m.end() + 90]
            if MENTION.search(before) or THREAD_STATUS.match(after) or THREAD_REF.search(before): continue
        return True
    return False


def is_handoff(tool, text):
    if STARTS.match(tool): return True
    if SCHEDULES.match(tool):
        if tool == 'mcp__claude-code-remote__fire_trigger': return bool(asks_thread(text) or hands_over(text))
        return bool(text.strip()) and not check_in(text)
    if tool == 'mcp__hearthbot__message_coordinator': return bool(asks_thread(text))
    if tool in ('mcp__hearthbot__message_thread', 'mcp__claude-code-remote__send_message'):
        return bool(asks_thread(text) or hands_over(text))
    return False


# ---------- rounds ----------
# The project folder is a slow network mount (~50ms a file): only the named SYM's files are read, never a full scan.
_LIVE = {}


def live_round(s, val=VAL):
    """research_as_of of the newest runs/<date>/SYM/result.json, or None."""
    if s not in _LIVE:
        _LIVE[s] = None
        try: ds = sorted((d for d in os.listdir(os.path.join(val, 'runs')) if d[:2] == '20'), reverse=True)
        except OSError: ds = []
        for d in ds[:40]:
            try: _LIVE[s] = json.load(open(os.path.join(val, 'runs', d, s, 'result.json'))).get('research_as_of'); break
            except (OSError, ValueError): continue
    return _LIVE[s]


def is_round(s, d, val=VAL): return os.path.exists(os.path.join(val, 'runs', d, s, 'supervisor.json'))


def _names(val):
    """({SYM}, {lowercase first word of company name: SYM}) from data/cik_map.json (ambiguous words dropped)."""
    try: m = json.load(open(os.path.join(val, 'data', 'cik_map.json')))
    except (OSError, ValueError): return set(), {}
    out, dup = {}, set()
    for s, v in m.items():
        w = re.split(r'[\s,.]+', str((v or {}).get('name') or '').strip())[0].lower()
        if len(w) < 4: continue
        if w in out: dup.add(w)
        out[w] = s
    return set(m), {k: v for k, v in out.items() if k not in dup}


def _iso(m, year):
    if m.group(1): return f'{m.group(1)}-{m.group(2)}-{m.group(3)}'
    if m.group(4): mo, dd = int(m.group(4)), int(m.group(5))
    else: mo, dd = MONTHS[m.group(6).lower()[:3]], int(m.group(7))
    if not (1 <= mo <= 12 and 1 <= dd <= 31): return None
    return f'{year}-{mo:02d}-{dd:02d}'


def named_rounds(text, val=VAL, today=None):
    """[(SYM, date, status)] for each 'name + date' in a sentence that is one of the name's rounds; status live / later / superseded.
    A date with no year is read in the current year, else the one before."""
    syms, names = _names(val)
    if not syms: return []
    import datetime as dt
    y = (today or dt.date.today()).year
    out = []
    for sent in re.split(r'(?<=[.!?;\n])\s*', text):
        refs = [(mm.start(), mm.group(0)) for mm in re.finditer(r'\b[A-Z]{2,5}\b', sent) if mm.group(0) in syms]
        refs += [(mm.start(), names[mm.group(1).lower()]) for mm in re.finditer(r"\b([A-Za-z]{4,})(?:'s)?\b", sent) if mm.group(1).lower() in names]
        if not refs: continue
        for dm in DATE.finditer(sent):
            s = min(refs, key=lambda r: abs(r[0] - dm.start()))[1]
            for yy in ([dm.group(1)] if dm.group(1) else [str(y), str(y - 1)]):
                d = _iso(dm, yy)
                if d and is_round(s, d, val):
                    live = live_round(s, val)
                    out.append((s, d, 'live' if d == live else ('superseded' if live and d < live else 'later'))); break
    return list(dict.fromkeys(out))


# ---------- check ----------
HOW = ('Add a line "Live impact: <the live research target, book, trades, page, Sheet, nightly or live job, round in progress, or the '
       'checks every session runs> because <how this work can change it>". If it can change nothing live, do not hand it on: it is '
       'not work. If this is Kilian\'s own ask, send it with his message attached (context_message_ids on message_coordinator, '
       'message_thread or a thread start) and quote, in quotation marks, the sentence or clause of it that asks for this; read the message '
       'first with mcp__hearthbot__read_messages_by_id so the check has the server\'s copy. A scheduled task he asked for '
       'carries a quote you already sent that way. Scoring or reporting on old rounds names it in the line ("Live impact: '
       'forecast scoring because ..."). No override.')


def check(tool, inp, val=VAL, path=None):
    text = brief(inp)
    if stop_order.is_stop_order(text): return None   # stop means stop (RULES 41): never held up, not even by a pending quote
    pend = verify_pending()
    if pend: return 'UNMATCHED QUOTE (RULES 62: his ask counts only when quoted from his attached message as whole sentences or ' \
                    'clauses of his own words): ' + pend + ' No override.'
    if not is_handoff(tool, text) or kilians_ask(tool, inp, text): return None
    head = 'FOUND WORK, LIVE IMPACT FIRST (Kilian 2026-12-16 "reason for like five seconds", "CODE"): '
    lines = [(m.group(1) or m.group(2)).strip() for m in LIVE_LINE.finditer(text)]
    if not lines:
        return head + 'this hands on found work but does not say which live number, page, book or process it can change, or why. ' + HOW
    line = ' '.join(lines)
    if NOTHING.search(SCORED_ROUNDS.sub(' ', line) if SCORING.search(line) else line):
        return head + f'the live-impact line says it touches nothing live, or only superseded, old or finished work ("{line[:120]}"). ' + HOW
    if not LIVE_THING.search(line) or not WHY.search(line):
        miss = 'a live thing' if not LIVE_THING.search(line) else 'why the work can change it'
        return head + f'the live-impact line ("{line[:120]}") does not name {miss}. ' + HOW
    rs = [] if SCORING.search(line) else named_rounds(text, val)  # scoring an old round is the point, not a replaced round's work
    if rs and all(st == 'superseded' for _, _, st in rs):
        names = ', '.join(f'{s} {d} (live round {live_round(s, val)})' for s, d, _ in rs)
        return head + f'every round this names is superseded by a later live round: {names}. Work on a replaced round changes ' \
                      'nothing live. Name the live round it affects, or drop it. No override.'
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    if d.get('hook_event_name') == 'PostToolUse':
        return remember(d)
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, VAL, d.get('transcript_path'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'found_work_check error: {e}\n')
