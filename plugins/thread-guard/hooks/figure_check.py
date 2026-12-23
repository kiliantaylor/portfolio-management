#!/usr/bin/env python3
"""PreToolUse hook: no figure in a message to Kilian that no tool printed, and no explained gap without a reconciliation
(RULES 45; Kilian 2026-12-09 "don't ever give me flatly incorrect numbers why did that happen").

The case: the AVGO pre-print thread quoted the guide-implied EPS on our basis as $3.33 and our margin as 67.5%, both wrong.
It took the engine's cash-flow SBC line ($2.76B) where our EBIT charges $2.10B, worked the figures out by hand, and then
explained the gap to our 3.425 instead of rebuilding it.

Two checks on post_message / edit_message / request_decision / post_widget and messages to other sessions:
1. UNSOURCED FIGURE. Every figure in the message (a $ amount, a %, bps, a multiple like 21.5x, an amount in B/M/K/T, or
   any number with a decimal point) must match, at the rounding shown, a number that a tool printed in this session or
   that came in a wake (Kilian's own messages, relays). Scale is allowed for the unit (66.2% matches 0.662; $2.76B matches
   2,759.68 in millions). A figure worked out in your head has no match and is refused: compute it with code that reads
   its source fields and quote the printed result. Numbers typed into a command count only if each typed decimal
   (3+ significant digits) was itself printed earlier, so `python3 -c "print(3.33)"` proves nothing. Refusals (is_error
   results) are never a source. Not checked: plain integers (counts, dates, rule and PR numbers), times, versions,
   code spans and links. Approximate figures (~, about, roughly) get 3% leeway.
   Earlier messages (read_thread, read_messages_by_id, read_project_chat): Kilian's count; Claude's only when sent after
   this check began vetting them (ROLLOUT_MSG), relays between sessions after ROLLOUT_RELAY, and unparseable reads not at
   all, so a wrong figure can't be re-quoted from an old message. Wakes: Kilian's messages and GitHub events count;
   coordinator/thread notes only after ROLLOUT_RELAY. message_thread / message_coordinator / send_message are checked too.
2. UNRECONCILED GAP. A sentence that explains why ours differs from another figure (ours/our EPS/we sit/the model ...
   above/below/gap/vs ... because/due to/driven by/the reason/accounts for) needs a RECONCILED run of
   valuation/reconcile.py in this session (since Kilian's last message, or one whose output holds a figure the sentence
   quotes). It rebuilds both figures from the same lines, each to its stated value, and bridges the gap line by line.
   Sentences comparing a target with the price are not gaps of this kind and pass.
Fails open. Long outputs: the PostToolUse half indexes numbers from results over the session log's 30,000-character cap.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_figure_check.py
"""
import bisect, glob, json, os, re, sys

MSG = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__request_decision',
       'mcp__hearthbot__post_widget', 'mcp__hearthbot__message_thread', 'mcp__hearthbot__message_coordinator',
       'mcp__claude-code-remote__send_message')
# Claude's own earlier messages are a source only once this check vetted them (0.2.33 merged 16:20Z; relays between
# sessions checked from 0.2.34, merged before ROLLOUT_RELAY). Kilian's own words always count.
ROLLOUT_MSG = '2026-12-09T16:20:00Z'
ROLLOUT_RELAY = '2026-12-09T17:00:00Z'
READ_TOOLS = re.compile(r'^mcp__hearthbot__(?:read_thread|read_messages_by_id|read_project_chat|read_original_project_chat|'
                        r'list_threads|list_original_project)$')
SKIP_KEYS = {'id', 'opId', 'ref', 'url', 'container', 'kind', 'message_id', 'thread_id', 'engine', 'version', 'object',
             'answering', 'attached_outputs', 'emoji', 'user', 'type', 'recommended', 'widget', 'draft'}
INDEX_DIR = os.environ.get('FIGURE_CHECK_DIR', '/tmp/thread-guard-figs')
CAP = 30000
I = re.I

# ---------- figures in a message ----------
STRIP = [re.compile(r'```.*?```', re.S), re.compile(r'`[^`\n]*`'), re.compile(r'\]\([^)]*\)'),
         re.compile(r'https?://\S+'), re.compile(r'\bv?\d+\.\d+\.\d+(?:\.\d+)*\b'), re.compile(r'#cmsg_\w+'),
         re.compile(r'\b\d{1,2}:\d{2}(?::\d{2})?\b')]
# An AI model's version, written as one ("Opus 5.6"); a score ("Opus 0.21"), a figure with its unit, or any number in a line about scores is not (2026-12-22)
VERSION = re.compile(r'\b(?:Claude|Opus|Sonnet|Haiku|Fable|GPT|Gemini|Grok|Llama)[ -][1-9]\.\d(?!\d|\.\d|\s?(?:%|percent\b|bps?\b|basis\b|points?\b|pts?\b|pp\b|[x×BMKT](?!\w)|bn\b|mn\b|[mbtr]*illion\b))', I)
SCORED = re.compile(r'\b(?:errors?|scores?|scored|accura\w+|brier|mape|mae|rmse|calibrat\w+|hit rate|rank ic|bias|beats?|median|mean|average|points?)\b|%', I)
FIG = re.compile(r'(?<![\w.:/#@])(?P<cur>[$€£])?(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\d,]\d)(?!\.\d)'
                 r'(?P<unit>\s?%|\s?percent\b|\s?bps?\b|\s?basis points?\b|[x×](?![\w])|(?:bn|B)(?![\w])|\s?billion\b|'
                 r'(?:mn|M)(?![\w])|\s?million\b|T(?![\w])|\s?trillion\b|[Kk](?![\w])|\s?thousand\b)?')
TIME_AFTER = re.compile(r'\s*(?:s|sec|secs|seconds?|min|mins|minutes?|h|hrs?|hours?|days?|d|weeks?|wks?|months?|mo|years?|'
                        r'yrs?|y|am|pm|ET|UTC|GB|MB|KB|chars?|characters?|tokens?|ieq)\b', I)
APPROX = re.compile(r'(?:~|≈|\babout|\baround|\broughly|\bapproximately|\bapprox\.?|\bnearly|\balmost|\bclose to|\bsome|'
                    r'\bunder|\bover|\bjust)\s*[+\-−]?[$€£]?\s*$', I)
FACTORS = {'': (1.0,), 'lit': (1.0, 1e3, 1e-3, 100.0, 0.01), '%': (1.0, 0.01), 'bps': (1.0, 0.01, 1e-4), 'x': (1.0,),
           'B': (1.0, 1e3, 1e6, 1e9), 'M': (1.0, 1e-3, 1e3, 1e6), 'K': (1.0, 1e-3, 1e3), 'T': (1.0, 1e3, 1e6, 1e12)}


def _unit(u):
    u = (u or '').strip().lower()
    if not u: return ''
    if u in ('%', 'percent'): return '%'
    if u.startswith('bp') or u.startswith('basis'): return 'bps'
    if u in ('x', '×'): return 'x'
    if u in ('b', 'bn', 'billion'): return 'B'
    if u in ('m', 'mn', 'million'): return 'M'
    if u in ('k', 'thousand'): return 'K'
    if u in ('t', 'trillion'): return 'T'
    return ''


def plain(inp):
    out = []
    def walk(x, k=None):
        if k in SKIP_KEYS: return
        if isinstance(x, str): out.append(x)
        elif isinstance(x, dict): [walk(v, kk) for kk, v in x.items()]
        elif isinstance(x, list): [walk(v, k) for v in x]
    walk(inp); return '\n'.join(out)


def clean(text):
    for rx in STRIP: text = rx.sub(' ', text)
    return text


# A sentence that labels its figures as our own judgment ("Our rough split is 50% the chip report, 30% China") states a view, not
# a sourced figure: no tool can print it, so it is not checked (12-17 false block on a move-attribution post). The label must be
# explicit and in the same sentence; a figure merely called "about" is still checked.
OWN_ESTIMATE = re.compile(r"\b(?:our|my)\s+(?:own\s+)?(?:rough|judgment|judgement|best)\s+(?:split|estimate|guess|weighting|read|call)\b|"
                          r"\b(?:our|my)\s+(?:own\s+)?(?:guess|judgment|judgement)\b|\bwe\s+(?:roughly\s+)?(?:guess|judge)\b|"
                          r"\b(?:rough|judgment|judgement)[- ]call\b|\bby\s+(?:our|my)\s+(?:own\s+)?judge?ment\b", re.I)
# A counterfactual ("If a tool had printed 8.39%, the rounded 8.4% would have passed") gives no figure as fact (12-17 replay).
COUNTERFACTUAL = re.compile(r"^\W*if\b[^\n]*?\bhad\b[^\n]*?\bwould(?:n't| not)?\s+have\b", re.I)  # one sentence at a time
SENT = re.compile(r'(?<=[.!?])\s+(?=[A-Z(*"])|\n+')


def figures(text):
    """[(shown text, value, decimals, unit, approx)] for each checked figure."""
    text = '\n'.join(x if SCORED.search(x) else VERSION.sub(' ', x) for x in SENT.split(clean(text)) if not OWN_ESTIMATE.search(x) and not COUNTERFACTUAL.search(x))
    out = []
    for m in FIG.finditer(text):
        num, unit, cur = m.group('num'), _unit(m.group('unit')), m.group('cur')
        if not (cur or unit or '.' in num): continue
        if not unit and TIME_AFTER.match(text, m.end()): continue
        v = float(num.replace(',', ''))
        if v == 0: continue
        d = len(num.split('.')[1]) if '.' in num else 0
        out.append((m.group(0).strip(), v, d, unit, bool(APPROX.search(text[max(0, m.start() - 16):m.start()]))))
    return out


# ---------- numbers tools printed ----------
SRC_NUM = re.compile(r'\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?')
TOTALS = re.compile(r'--[ab]-total[= ]\S+')  # reconcile.py's stated figures are the claim under test, not inputs
LITERAL = re.compile(r'(?<![\w.])\d+\.\d+(?![\w.])')


def numbers(text):
    out = set()
    for t in SRC_NUM.findall(text or ''):
        try: out.add(abs(float(t.replace(',', ''))))
        except ValueError: pass
        if ',' in t:
            for p in t.split(','):
                try: out.add(float(p))
                except ValueError: pass
    out.discard(0.0)
    return out


def sig(lit):
    return len(lit.replace('.', '').lstrip('0'))


class Sources:
    def __init__(self): self.v = []

    def add(self, nums): self.v.extend(nums)

    def done(self): self.v = sorted(set(self.v)); return self

    def has(self, m, d, unit, approx=False):
        h = 0.5 * 10 ** -d + 1e-9 * m
        if approx: h = max(h, 0.03 * m)
        for f in FACTORS.get(unit, (1.0,)):
            lo, hi = (m - h) * f, (m + h) * f
            i = bisect.bisect_left(self.v, lo - 1e-12 * abs(lo))
            if i < len(self.v) and self.v[i] <= hi + 1e-12 * abs(hi): return True
        return False


def _entries(path):
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                try: yield json.loads(line)
                except ValueError: continue
    except (OSError, TypeError):
        return


def _text(c):
    if isinstance(c, str): return c
    if isinstance(c, list): return '\n'.join(_text(b.get('text') if isinstance(b, dict) and 'text' in b else
                                                    b.get('content') if isinstance(b, dict) else b) for b in c)
    return '' if c is None else json.dumps(c)


KILIAN = re.compile(r'<message\b[^>]*\bfrom="human"[^>]*>(.*?)</message>|<cited\b[^>]*\bauthor="user"[^>]*>(.*?)</cited>', re.S)
RELAY = re.compile(r'<relay\b([^>]*)>')
RELAY_TIME = re.compile(r'\bcurrent-time="([^"]+)"')
WAKE_TIME = re.compile(r'<wake\b[^>]*\bcurrent-time="([^"]+)"')
AGENT_MSG = re.compile(r'<message\b(?![^>]*\bfrom="human")[^>]*>(.*?)</message>', re.S)
NOTE = re.compile(r'<note>(.*?)</note>', re.S)
EVENT = re.compile(r'<event\b[^>]*>(.*?)</event>', re.S)


def wake_numbers(text, logged_at=''):
    """Numbers a wake can source: Kilian's own messages, external events (GitHub), and relays from other sessions (whose
    figures this check vetted when those sessions sent them) once those were checked too. A relay's time is its
    current-time, or, when the session logged the wake without it, the time the wake was logged (a relay is never logged
    before it arrived); its text is its note, or the relay's own text when the log kept no note element (12-17 replay: a
    thread's figures relayed to the coordinator were refused as unsourced). A plain prompt with no wake markup is the
    person's own text."""
    if not re.search(r'<(?:wake|message|relay|cited|event)\b', text): return numbers(text)
    out = set()
    for m in KILIAN.finditer(text): out |= numbers(m.group(1) or m.group(2))
    for m in EVENT.finditer(text): out |= numbers(m.group(1))
    w = WAKE_TIME.search(text)
    if (w.group(1) if w else logged_at or '') >= ROLLOUT_MSG:   # another session's posts in the wake: vetted when sent
        for m in AGENT_MSG.finditer(text): out |= numbers(m.group(1))
    R = list(RELAY.finditer(text))
    for i, m in enumerate(R):
        t = RELAY_TIME.search(m.group(1))
        if (t.group(1) if t else logged_at or '') < ROLLOUT_RELAY: continue
        seg = text[m.end():R[i + 1].start() if i + 1 < len(R) else len(text)]
        seg = seg.split('</relay>')[0]
        notes = NOTE.findall(seg)
        for n in notes or [re.sub(r'<[^>]+>', ' ', seg)]: out |= numbers(n)
    return out


def _json_in(out):
    dec = json.JSONDecoder()
    for m in re.finditer(r'\{\s*"', out):
        try:
            x, _ = dec.raw_decode(out, m.start())
        except ValueError:
            continue
        if isinstance(x, dict) and 'messages' in x: return x
    return None


def message_numbers(out):
    """Numbers from read messages: Kilian's always; Claude's (and other sessions') only when sent after the check began
    vetting them; anything that can't be parsed or dated counts for nothing."""
    x = _json_in(out)
    res = set()
    for msg in (x or {}).get('messages') or []:
        if not isinstance(msg, dict): continue
        body, when, who = str(msg.get('body') or ''), str(msg.get('created_at') or ''), msg.get('author')
        if who == 'user': res |= numbers(body); continue
        try: act = json.loads(body) if body.startswith('{') else None
        except ValueError: act = None
        if isinstance(act, dict) and act.get('kind') == 'activity':
            if when >= ROLLOUT_RELAY: res |= numbers(str(act.get('content') or ''))
        elif when >= ROLLOUT_MSG:
            res |= numbers(body)
    return res


TRIAL = re.compile(r'^(?:\s*\d+\t)?UNREVIEWED TRIAL RUN \(approach_gate\.py try\)', re.M)


def trial(cmd, out):
    """Is this output a trial's of unreviewed code: by the line the trial prints, or, where the output was cut, by the command?"""
    if TRIAL.search(out) or '/approach_briefs/texts/trial-' in cmd: return True
    if 'approach_gate' not in cmd: return False
    import approach_gate
    return approach_gate.tries(cmd)


def session(path, sid=None):
    """(Sources, reconciled runs [(after_last_wake, output)])."""
    S, uses, runs, wake_i, k = Sources(), {}, [], -1, 0
    for e in _entries(path):
        msg = e.get('message') or {}
        c = msg.get('content')
        if e.get('type') == 'assistant':
            for b in c if isinstance(c, list) else []:
                if isinstance(b, dict) and b.get('type') == 'tool_use':
                    uses[b.get('id')] = (b.get('name') or '', b.get('input') or {})
            continue
        if e.get('type') != 'user': continue
        if isinstance(c, str):
            S.add(wake_numbers(c, str(e.get('timestamp') or '')))
            if 'from="human"' in c or 'author="user"' in c or '<wake' in c: wake_i = k
            k += 1; continue
        for b in c if isinstance(c, list) else []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'text':
                S.add(wake_numbers(str(b.get('text') or ''), str(e.get('timestamp') or ''))); wake_i = k; k += 1; continue
            if b.get('type') != 'tool_result' or b.get('is_error'): continue
            out = _text(b.get('content'))
            name, inp = uses.get(b.get('tool_use_id'), ('', {}))
            cmd = str(inp.get('command') or '') if name == 'Bash' else ''
            if trial(cmd or str(inp.get('file_path') or inp.get('path') or ''), out): k += 1; continue  # a trial of unreviewed code is no source (approach_gate.py try, 2026-12-23)
            lits = [x for x in LITERAL.findall(TOTALS.sub(' ', cmd)) if sig(x) >= 3]
            if lits:
                S.done()
                if not all(S.has(float(x), len(x.split('.')[1]), 'lit', False) for x in lits):
                    k += 1; continue
            if READ_TOOLS.match(name):
                S.add(message_numbers(out)); k += 1; continue
            S.add(numbers(out))
            if 'reconcile.py' in cmd and re.search(r'^RECONCILED\s*$', out, re.M) and 'NOT RECONCILED' not in out:
                runs.append((k, out))
            k += 1
    if sid:
        try: S.add(float(x) for x in open(os.path.join(INDEX_DIR, re.sub(r'[^\w.-]', '_', sid) + '.txt')).read().split())
        except (OSError, ValueError): pass
    return S.done(), [(i > wake_i, o) for i, o in runs]


# ---------- gaps ----------
SENT = re.compile(r'(?<=[.!?])\s+(?=[A-Z*(\-])|\n+')
EXPLAIN = re.compile(r"\b(?:because|due to|driven by|the (?:real |main |whole |only )?reasons?\b|explains?|explained by|"
                     r"accounts? for|comes? from|stems? from|is down to|owing to|attributable to|caused by)\b", I)
COMPARE = re.compile(r"\b(?:gap|difference|differs?|above|below|higher than|lower than|ahead of|short of|vs\.?|versus|"
                     r"exceeds?|trails?|over|under|more than|less than)\b", I)
OURS = re.compile(r"\b(?:ours|on our basis|our (?:[\w-]+ ){0,3}(?:eps|figure|number|estimate|margin|model|build|forecast|"
                  r"revenue|ebit|ebitda|income|view|call|fcf|sbc|guide|figures|numbers|estimates)|we(?:'re| are| sit| land| come in| came in| were| sat)|"
                  r"the model(?:'s)?|model's|the engine)\b", I)
PRICE_SIDE = re.compile(r"\b(?:price|spot|last close|close|quote|share price|stock)\b", I)


def gap_sentences(text):
    return [s.strip() for s in SENT.split(clean(text)) if s.strip() and EXPLAIN.search(s) and COMPARE.search(s)
            and OURS.search(s) and not PRICE_SIDE.search(s)]


def reconciled(sentence, runs):
    if any(after for after, _ in runs): return True
    figs = figures(sentence)
    for _, out in runs:
        R = Sources(); R.add(numbers(out)); R.done()
        if any(R.has(v, d, u, a) for _, v, d, u, a in figs): return True
    return False


# ---------- figures vetted in hand-offs, shared across sessions ----------
# A figure a session sent to another session (a hand-off or relay) passed this check when it was sent, so it is sourced for the
# receiving session too, whether or not the receiver logged that wake verbatim (12-17: the coordinator was refused for posting
# Nvidia's move figures that the daily routines thread had computed with its tools and relayed to it; the coordinator's wake log
# did not hold the relay). Kept per UTC day under the project's shared thread-guard folder.
HANDOFF_TOOLS = ('mcp__hearthbot__message_coordinator', 'mcp__hearthbot__message_thread', 'mcp__claude-code-remote__send_message',
                 'mcp__hearthbot__start_thread')


def _shared():
    return os.environ.get('THREAD_GUARD_SHARED') or (os.path.join(os.environ['THREAD_GUARD_LOG_DIR'], 'shared')
                                                     if 'THREAD_GUARD_LOG_DIR' in os.environ else '/mnt/project-files/thread-guard')


def record_vetted(text, now=None):
    vals = sorted({repr(v) for _, v, d, u, a in figures(text)})
    if not vals: return
    import datetime as dt
    t = now or dt.datetime.now(dt.timezone.utc)
    d = os.path.join(_shared(), 'vetted_figures')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, t.strftime('%Y-%m-%d') + '.txt'), 'a') as f:
        f.write(' '.join(vals) + '\n')


def vetted_numbers():
    out = []
    for fn in sorted(glob.glob(os.path.join(_shared(), 'vetted_figures', '*.txt'))):
        if os.path.basename(fn)[:10] < ROLLOUT_RELAY[:10]: continue
        try:
            for line in open(fn):
                for x in line.split():
                    try: out.append(float(x))
                    except ValueError: pass
        except OSError: pass
    return out


# ---------- hook ----------
def check(tool, inp, path, sid=None):
    if tool not in MSG: return None
    text = plain(inp)
    figs = figures(text)
    gaps = gap_sentences(text)
    if not figs and not gaps: return None
    S, runs = session(path, sid)
    bad = []
    if any(not S.has(v, d, u, a) for _, v, d, u, a in figs):
        S.add(vetted_numbers()); S.done()
    for shown, v, d, u, a in figs:
        if not S.has(v, d, u, a) and shown not in bad: bad.append(shown)
    gaps = [g for g in gaps if not reconciled(g, runs)]
    if not bad and not gaps:
        if tool in HANDOFF_TOOLS and figs:
            try: record_vetted(text)
            except OSError: pass
        return None
    parts = []
    if bad:
        parts.append(f'UNSOURCED FIGURE (RULES 45): {", ".join(bad[:8])}{" ..." if len(bad) > 8 else ""} '
                     'matches no number a tool printed in this session or Kilian wrote. Compute each from its source fields '
                     'with code that reads them (the JSON field, secfacts.py, preprint_figures.py, book.load()); numbers typed '
                     'into the command must themselves have been printed by a tool. Then quote the printed result at its '
                     'rounding.')
    if gaps:
        parts.append('UNRECONCILED GAP (RULES 45): "' + gaps[0][:160] + '" explains why ours differs from another figure, '
                     'and no RECONCILED valuation/reconcile.py run backs it. Rebuild both figures from the same lines, each '
                     'line read from the field that feeds that figure: python3 /mnt/project-files/valuation/reconcile.py '
                     '--expr "EXPR" --a LINE=FILE.json:path ... --b LINE=... --a-total OURS --b-total OTHER. Explain the gap '
                     'only by the lines its bridge shows; NOT RECONCILED means an input is wrong.')
    return ' '.join(parts)


def index(ev):
    """PostToolUse: keep the numbers of results longer than the session log keeps."""
    r = ev.get('tool_response')
    t = r if isinstance(r, str) else json.dumps(r) if r is not None else ''
    if len(t) <= CAP or ev.get('hook_event_name') != 'PostToolUse': return
    inp = ev.get('tool_input') or {}
    cmd = str(inp.get('command') or '') if ev.get('tool_name') == 'Bash' else ''
    if any(sig(x) >= 3 for x in LITERAL.findall(cmd)): return
    os.makedirs(INDEX_DIR, exist_ok=True)
    with open(os.path.join(INDEX_DIR, re.sub(r'[^\w.-]', '_', str(ev.get('session_id') or 'session')) + '.txt'), 'a') as f:
        f.write('\n'.join(repr(x) for x in numbers(t[CAP - 200:])) + '\n')


if __name__ == '__main__':
    try: ev = json.load(sys.stdin)
    except ValueError: sys.exit(0)
    try:
        if ev.get('hook_event_name') == 'PostToolUse':
            index(ev); sys.exit(0)
        reason = check(ev.get('tool_name', ''), ev.get('tool_input') or {}, ev.get('transcript_path'), ev.get('session_id'))
    except Exception as e:  # fail open
        sys.stderr.write(f'figure_check: {e!r}\n'); sys.exit(0)
    if reason:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': reason}}))
