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
    with no one looking; it passes without a live-impact line only when it carries Kilian's own words (a quote attributed to
    him, e.g. Kilian 12-16 "can happen after sunday at 6p").
Not checked (Kilian 2026-12-17 "don't let this happen then": no false blocks on his asks or on check-ins):
  - Kilian's ask, tied to one specific message of his (Kilian 2026-12-17 "fix", on a person's-request marker passing in any
    session he wrote in): the hand-off attaches his message (context_message_ids / attachments, which the server verifies),
    names the id of a message of his, or quotes words that appear in one; his messages are the ones this session received and
    the project-wide record the server's answers write (kilian_log.py), so a message he wrote anywhere counts once any
    session has read it.
    A self-set marker (initiation human_request), a bare "Kilian asked" or a quote that matches none of his messages does
    not count. His messages are read from the transcript or thread-guard's session log;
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

VAL = os.environ.get('FOUND_WORK_VAL_DIR', '/mnt/project-files/valuation')
I = re.I
STARTS = re.compile(r'^mcp__hearthbot__(?:start_thread|create_thread|new_thread|spawn_thread)$')
ASK_THREAD = re.compile(r'\b(?:new|separate|own|another|fresh|dedicated)\s+thread\b|\b(?:start|open|spin up|kick off|create)\s+(?:a\s+)?'
                        r'(?:new\s+)?thread\b|\bthread\s+(?:for|to)\s+(?:fix|investigat|look|chas|handl|dig)', I)
HANDOVER = re.compile(r'\b(?:new|separate|own)\s+(?:thread|task|piece of work)\b|\btake\s+(?:this|it|that)\s+on\b|\bpick\s+(?:this|it|that)\s+up\b'
                      r'|\bsubtask\b|\b(?:i|we)\s+found\b|\bfound\s+(?:a|an|that|this|by|in)\b|\bturned up\b|\b(?:audit|nightly|check|test|review)\s+(?:found|showed|caught|spotted)\b|\b(?:test|check|audit|nightly)\s+'
                      r'(?:failure|failed|fails|flagged|turned)\b|\bflagged by\s+(?:the\s+)?(?:nightly|audit|check|test|morning)', I)
LIVE_LINE = re.compile(r'^[\s*_>-]*live impact\s*[:\-]\s*(.+)$', I | re.M)
LIVE_THING = re.compile(r'\b(?:research target|target|price target|live book|book|trades?|sizing|sized|weights?|position|buy|sell|'
                        r'page|price targets page|sheet|nightly|live job|live run|live process|publish\w*|re-?mark|engine|'
                        r'live round|current round|round in progress|unfinished round|open round|update round|card|every '
                        r'(?:session|thread|update|round|name)|all (?:sessions|threads|names)|hooks?|checks?|gate|memory)\b', I)
WHY = re.compile(r'\bbecause\b|\bsince\b|\bso\b|\bas\b|\bwhich\b|\bthat\b|\bfeeds?\b|\bmoves?\b|\bchanges?\b|\bblocks?\b|\bwould\b|'
                 r'\bcould\b|\bcan\b|\bdrives?\b|\bsets?\b|\bgoes into\b|\bread by\b|\bused by\b|\brefus\w+|\bstops?\b|->|\u2192|=>', I)
NOTHING = re.compile(r'^\s*(?:none|n/?a|nothing|no)\b|\b(?:nothing|none of it|no)\s+(?:is\s+)?live\b|\bnot live\b|\bno live\b|'
                     r"\b(?:doesn't|does not|won't|will not|can't|cannot)\s+(?:touch|change|move|affect)\b|\bsuperseded\b|"
                     r'\b(?:old|older|finished|closed|past|replaced|earlier|previous|historical)\s+(?:round|run|update|work|thread)s?\b', I)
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
QUOTE = re.compile(r'["\u201c]([^"\u201d\n]{8,})["\u201d]')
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


def kilian_msgs(path):
    """[(id, normalised text)] of Kilian's messages this session received (his own wake messages and ones the coordinator
    cites), from the transcript or thread-guard's stand-in log; [] when it cannot be read."""
    try: raw = open(path, encoding='utf-8').read()
    except (OSError, TypeError): return []
    raw = raw.replace('\\"', '"').replace('\\n', '\n').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"').replace('&#39;', "'")
    out = []
    for m in BODY.finditer(raw):
        t = m.group(1)
        if ('from="human"' in t and 'trust="principal"' in t) or (t.startswith('<cited') and 'author="user"' in t):
            i = re.search(r'\bid="([^"]+)"', t)
            if i: out.append((i.group(1), _norm(m.group(2))))
    return out


def kilian_ids(path): return [i for i, _ in kilian_msgs(path)]


def kilians_ask(inp, text='', path=None):
    """Tied to one specific message of Kilian's: attached, its id named, or words quoted from it."""
    if inp.get('context_message_ids') or inp.get('attachments') or inp.get('slack_message_ts'): return True
    quotes = [_norm(q) for q in QUOTE.findall(text or '') if len(_norm(q).split()) >= 3]
    if not text or not (quotes or re.search(r'cmsg_\w+', text)): return False
    try:  # only the project-wide record of his messages, written from the server's answers (kilian_log.py); the session
        # log's wake lines are written by the session itself, so a pasted one proves nothing (independent reviewer, 2026-12-17)
        import kilian_log
        msgs = [(i, kilian_log.norm(e.get('body'))) for i, e in kilian_log.load().items()]
    except Exception: msgs = []
    if any(i in text for i, _ in msgs): return True
    return any(q in body for q in quotes for _, body in msgs)


PR_CI = re.compile(r'\bPR\s*#?\d+|\bpull request\b|\bCI\b|\bchecks? (?:on|for) (?:the|this|my) (?:PR|branch)\b', I)
CI_FIX = re.compile(r'^(?:fix|re-?run|repair|patch|debug|try)', I)


def check_in(text):
    """Hands over nothing found and names no new work; the one exception is a PR / CI follow-up that may fix or re-run what
    fails there ("re-check CI on PR 143, fix it if red"). "Continue" or "resume" in front of new work does not make it a check-in."""
    if HANDOVER.search(text) or ASK_THREAD.search(text): return False
    work = [m.group(0) for m in NEW_WORK.finditer(text)]
    if not work: return True
    return bool(PR_CI.search(text)) and all(CI_FIX.match(w) for w in work)


def is_handoff(tool, text):
    if STARTS.match(tool): return True
    if SCHEDULES.match(tool):
        if tool == 'mcp__claude-code-remote__fire_trigger': return bool(ASK_THREAD.search(text) or HANDOVER.search(text))
        return bool(text.strip()) and not check_in(text)
    if tool == 'mcp__hearthbot__message_coordinator': return bool(ASK_THREAD.search(text))
    if tool in ('mcp__hearthbot__message_thread', 'mcp__claude-code-remote__send_message'):
        return bool(ASK_THREAD.search(text) or HANDOVER.search(text))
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
       'not work. If this is Kilian\'s own ask, attach his message, or name its id or quote it; his message counts once the server has '
       'confirmed it: read it with mcp__hearthbot__read_messages_by_id (its answer records it for every session; a wake line '
       'alone does not count). No override.')


def check(tool, inp, val=VAL, path=None):
    text = brief(inp)
    if not is_handoff(tool, text) or kilians_ask(inp, text, path): return None
    head = 'FOUND WORK, LIVE IMPACT FIRST (Kilian 2026-12-16 "reason for like five seconds", "CODE"): '
    lines = [m.group(1).strip() for m in LIVE_LINE.finditer(text)]
    if not lines:
        return head + 'this hands on found work but does not say which live number, page, book or process it can change, or why. ' + HOW
    line = ' '.join(lines)
    if NOTHING.search(line):
        return head + f'the live-impact line says it touches nothing live, or only superseded, old or finished work ("{line[:120]}"). ' + HOW
    if not LIVE_THING.search(line) or not WHY.search(line):
        miss = 'a live thing' if not LIVE_THING.search(line) else 'why the work can change it'
        return head + f'the live-impact line ("{line[:120]}") does not name {miss}. ' + HOW
    rs = named_rounds(text, val)
    if rs and all(st == 'superseded' for _, _, st in rs):
        names = ', '.join(f'{s} {d} (live round {live_round(s, val)})' for s, d, _ in rs)
        return head + f'every round this names is superseded by a later live round: {names}. Work on a replaced round changes ' \
                      'nothing live. Name the live round it affects, or drop it. No override.'
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, VAL, d.get('transcript_path'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'found_work_check error: {e}\n')
