#!/usr/bin/env python3
"""PreToolUse hook: a figure called the research target (12m) or the 12-month target, or an upside against one, must be that
name's live figure, and every per-share dollar figure on a card says what it is (Kilian 2026-12-21, after the AppLovin card
put a $640.03 driver-model value from an update draft on a card as the research target: "that can simply never happen and
yet it will so what the hell am i supposed to do because sometimes i won't be able to tell").

Labels follow the Price Targets page (valuation/report_template.html: "Research target (12m)" prints fair_value_median, the
model's own mix of its valuation methods; "12-month target" prints `target`, the options market and the research target
combined, which the live job re-marks in session; the research target does not move in session, live/README.md).
Kilian's "blended target" / "blended research target" is the research target (12m), never the 12-month target (2026-12-21 "THE
RESEARCH TARGET IS THE BLENDED VALUE"). "Driver model value" is not a label for it: this check used to offer that label, options
were renamed to it, and he lost the figure he reads ("you were doing this before what broke").

Live figures per name (live()):
  research target (12m)  fair_value_median (else research_leg.model_target) of runs/D/SYM/result.json, for D = the run the
                         page was last published from (data/hourly_publish_state.json run_date; a publish after the nightly,
                         such as Booking's on 12-21, rewrites that run's result.json in place) and the newest run folder.
  12-month target        `target` of the same files, plus the live-out branch's patch.json re-mark of that run in session.
                         In market hours with no patch for that run, the 12-month target is not checked (it may have moved).
  last price             `spot` of the same files, the live patch's spot, and any price the same sentence labels last/close.
Checks on post_message / edit_message / request_decision / post_widget and messages to other sessions:
  1. WRONG TARGET. A $ figure bound to a research target (12m) label ("research target (12m) $X", "research target is $X",
     "Booking's live research target is now $X", "$X research target") that is not the name's live research target at the
     rounding shown; same for "12-month target". Not checked when the label is qualified as another value: a round, draft,
     update, new, proposed, option or side-test target, a conditional (would/could/if), a past value (was, on Dec 11, at the
     Nov 23 close, before/after/previous), or a move ("moves to $X from $Y", "from $Y"). A figure equal to the OTHER live
     target gets a message naming the mix-up.
  2. WRONG UPSIDE. "N% upside/downside" in a sentence that ties it to the research target (12m) (or the 12-month target)
     must match that live target against a live or stated last price (0.6 point leeway for rounding and quotes).
  3. UNLABELLED CARD DOLLAR. On a card (request_decision, and a card's context message: a post with "Pick if:") every
     per-share $ figure (no B/M/K/T unit) has a label in its clause: a qualified target (research target (12m), 12-month
     target, round/draft/new target, Street/analyst/consensus target), last price/close/spot, stop,
     take-profit, entry/add/trim/buy/sell levels, EPS/dividend/per share, deal/offer/bid, strike, and the like (LABEL).
     A bare "target $X" on a card is refused as ambiguous.
  4. DRIVER MODEL VALUE. "driver model value" with a per-share $ figure is refused in every message (double-quoted text skipped).
  5. OPTIONS. On a card's options, and the option lines of its context message, every "research target (12m) $X" ties to the live
     one: X / live - 1 prints as the % beside it, or X is the live figure when no % is given. Otherwise it is a round's or a
     draft's figure and says "round research target (12m)", with the live one given in the context (options(), read by
     card_check.py too, which also requires the figure on every option).
The name of a figure comes from a ticker or company name before it in its sentence, else the nearest earlier sentence that
names one, else every name in the message; with no name at all, the figure must be some covered name's live figure. Fails open (no data, unreadable file, any error).
Tests: python3 plugins/thread-guard/hooks/test_target_label_check.py
Replay: python3 target_label_check.py --replay POSTS.jsonl  (one {"at","text","kind"} per line; live figures as of each post)
"""
import concurrent.futures as cf, datetime as dt, glob, json, os, re, subprocess, sys, tempfile, time
sys.path.append(os.path.dirname(os.path.abspath(__file__)))   # also when a project script loads this file by its path
import settings_repo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass

MSG = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__request_decision',
       'mcp__hearthbot__post_widget', 'mcp__hearthbot__message_thread', 'mcp__hearthbot__message_coordinator',
       'mcp__claude-code-remote__send_message')
CARD_TOOLS = ('mcp__hearthbot__request_decision',)
VAL = os.environ.get('TARGET_CHECK_VAL', '/mnt/project-files/valuation')
PATCH_CACHE = os.environ.get('TARGET_CHECK_PATCH', '/tmp/thread-guard-live-patch.json')
PATCH_TTL = 300
LIVE_REPO = settings_repo.url()
I = re.I

NAMES = {'APP': r'AppLovin', 'BKNG': r'Booking(?:\s+Holdings)?', 'AVGO': r'Broadcom', 'NVDA': r'Nvidia|NVIDIA',
         'AMAT': r'Applied(?:\s+Materials)?', 'INTC': r'Intel', 'META': r'Meta(?:\s+Platforms)?', 'NFLX': r'Netflix',
         'GOOGL': r'Alphabet|Google', 'AMZN': r'Amazon', 'ABT': r'Abbott', 'T': r'AT&T', 'CRDO': r'Credo',
         'COHR': r'Coherent', 'SNOW': r'Snowflake', 'DY': r'Dycom', 'VST': r'Vistra', 'TT': r'Trane(?:\s+Technologies)?',
         'BE': r'Bloom(?:\s+Energy)?'}
RT = r"(?:(?:blended\s+)?research[- ]target|blended\s+target)(?:\s*\(12m\))?"
T12 = r"(?:12|twelve)[- ]month\s+(?:price\s+)?target(?:\s*\(12m\))?"
DOLLAR = r"\$\s?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?!\s?(?:bn|B|mn|M|K|k|T|billion|million|thousand|trillion)\b)(?![\d.,]*\d)"
# Between a label and its figure: linking words only, no other figure, no other label, no clause break.
LINK = r"(?:\s*(?:\(12m\)|for\s+[A-Z][\w&'’]*(?:\s+[A-Z][\w&'’]*)?|'s|’s|of|is|was|at|to|now|still|stays|stay|stayed|remains|sits|stands|unchanged|=|:|,|—|-|–|\*\*|is now|of about|about|around|~)\s*){0,6}\s*"
# Qualifiers that make the figure another value (round, draft, conditional, past, a move), read in the clause before it.
QUAL = re.compile(r"\b(?:round(?:'s|’s)?|draft|update(?:'s|’s|d)?|new|proposed|option|side[- ]test|alternative|would|could|"
                  r"might|if|if\s+\w+|was|were|had|previous(?:ly)?|prior|old|earlier|before|after|then|last\s+(?:week|night|"
                  r"month)|from|moves?|moved|moving|rises?|rose|falls?|fell|goes|went|drops?|dropped|lifts?|cuts?|"
                  r"implied|implies|target\s+range|case|scenario|pick|picked|booked|sized|with|without|under|on\s+(?:its|the)\s+"
                  r"(?:own|round)|(?:on|at|as\s+of)\s+(?:the\s+)?(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d)\b", I)
CLAUSE_BREAK = re.compile(r"[.;!?\n]|\band\b|\bbut\b|\bwhile\b|\bwhereas\b|\bvs\.?\b|\bversus\b|\bagainst\b", I)
SENT = re.compile(r'(?<=[.!?])\s+(?=[A-Z(*"$])|\n+')
STRIP = [re.compile(r'```.*?```', re.S), re.compile(r'`[^`\n]*`'), re.compile(r'\]\([^)]*\)'), re.compile(r'https?://\S+')]
UPSIDE = re.compile(r"([+\-−]?\d+(?:\.\d+)?)\s?%\s+(upside|downside)|(upside|downside)\s+(?:of\s+)?([+\-−]?\d+(?:\.\d+)?)\s?%", I)
PRICE_LBL = re.compile(r"\b(?:last(?:\s+price)?|close|closing\s+price|spot|price|quote|trades?\s+at|trading\s+at)\b" + LINK + DOLLAR, I)
LABEL = re.compile(r"\b(?:research[- ]target|(?:12|twelve)[- ]month\s+target|(?:round|draft|update|new|old|prior|previous|"
                   r"proposed|model|option|page|blended|live|street|analyst|consensus|median|mean|high|low|price|deal|"
                   r"offer)(?:'s|’s)?\s+(?:research\s+)?targets?|model(?:'s|’s)?\s+(?:value|base|case|"
                   r"target|price)|value|last(?:\s+price)?|close|closing|spot|quote|price|stop(?:[- ]loss)?|take[- ]profit|"
                   r"entry|add(?:s)?\s+(?:below|at)|trim(?:s)?\s+(?:above|at)|buy|sell|limit|bid|ask|offer|deal|"
                   r"tender|strike|premium|EPS|earnings|per\s+share|a\s+share|/share|/sh|dividend|DPS|FCF|book\s+value|"
                   r"cash|NAV|floor|ceiling|cap|level|low|high|range|P10|P50|P90|q\d\d|percentile|median|mean|"
                   r"upside|downside|base\s+case|bull|bear|support|resistance|52[- ]week|all[- ]time|cost|basis|"
                   r"fill(?:ed)?|paid|sold|bought|guide|guidance|Street|round(?:'s|’s)?(?:\s+\w+){0,2})\b", I)
# A message that labels all its figures at once ("Every dollar figure below is the round research target (12m)") labels each of them.
BLANKET = re.compile(r"\b(?:every|each|all(?:\s+the)?)\s+(?:dollar\s+)?(?:figures?|prices?|values?|\$\s*figures?)\s+(?:below|here|"
                     r"above|in\s+this\s+(?:message|card|post))\s+(?:is|are)\s+(?:the\s+|a\s+)?[*_]*(?:round|"
                     r"draft|research[- ]target|12-month|Street|last)", I)
LABEL_LINE = re.compile(r"^\s*(?:[-*•]\s*\*\*|\*\*[^*\n]{1,80}\*\*\s*[:\-–—]|\d+\.\s*\*\*)", I)
OPTION_LINE = re.compile(LABEL_LINE.pattern + r"|\bPick if\b", I)
# The word before a "target" that says which one (Street target, round target, the model's target ...).
TARGET_QUAL = re.compile(r"(?:research|month|\(12m\)|round|draft|update|new|old|prior|previous|proposed|model|option|page|"
                         r"blended|live|street|analyst|analysts'|consensus|median|mean|high|low|price|deal|offer|firm's|"
                         r"firms'|[A-Z][a-z]+'s|[A-Z][a-z]+’s)(?:'s|’s)?\s*$", I)
BARE_TARGET = re.compile(r"(?<![\w-])targets?\b(?:\s*(?:of|is|at|:|=|now|to|stays?|remains?|moves?|goes|would\s+be|"
                         r"becomes?|unchanged|still|falls?|rises?|from|then)\b\s*|\s*[:=]\s*){0,3}\s*$", I)

QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”')
# An option's own reader: the label, linking words of any tense or mood, the figure with or without "$", the % beside it.
OLINK = (r"(?:\s*(?:\(12m\)|\(booked\)|for\s+[A-Z][\w&]*|would|could|might|be|is|was|at|to|of|from|now|still|then|stays?|stayed|"
         r"remains?|unchanged|if\s+picked|becomes?|moves?|goes|falls?|drops?|rises?|down|up|cut|live|booked|about|around|=|:|,|->|→|—|–|-(?!\d)|"
         r"\*\*|\((?!\s*[+\-−]?\d+(?:\.\d+)?\s?%)))*\s*")
DMV = re.compile(r"\bdriver[- ]model(?:'s|’s)?\s+values?\b(?:\s+(?:per|a)\s+share\b)?" + OLINK + r"(?:(?:on|in|for)\s+this\s+\w+" + OLINK + r")?" + DOLLAR +
                 r"|" + DOLLAR + r"\s+driver[- ]model(?:'s|’s)?\s+value\b", I)
FIG = (r"\$?\s?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\d.,]*\d)(?!\s?(?:%|bn|B|mn|M|K|k|T|billion|million|thousand|trillion|x|bps?|"
       r"pts?|points?|shares?|sh)(?!\w))")
OPCT = r"([+\-−]?)(\d+(?:\.\d+)?)\s?%"
OPT_FIG = re.compile(OLINK + r"(?:(?:by\s+)?" + OPCT + r"[\s,)]*(?:to|at)\s+)?" + FIG + r"(?:[\s,*]*(?:\(|,|:)?\s*(down|up|a\s+change\s+of)?\s*" + OPCT + r")?", I)
OPT_LOOSE = re.compile(r"[^;\n]*?(?:\$\s?\d|(?<![\d.])\d+\.\d\d(?!\d|\s?%))", I)
ROUND = re.compile(r"\b(?:round|draft)(?:'s|’s)?\s+$", I)
OUTCOME = re.compile(r"\b(?:to|would|could|might|becomes?|moves?|goes|falls?|drops?|rises?)\b|->|→", I)
FALL = r"\b(?:down|falls?|drops?|cut|lower|below|less)\b"
UNCHANGED = re.compile(r"\b(?:stays?|unchanged|no\s+change)\b", I)
NO_MODEL_CHANGE = re.compile(r"\bno\s+model\s+(?:or\s+trade\s+)?change\b", I)
FORM = 'research target (12m) would be $X (+Y%)'


# ---------- live figures ----------
def _json(p):
    try: return json.load(open(p))
    except (OSError, ValueError): return None


def run_dates(upto=None):
    ds = sorted(os.path.basename(p) for p in glob.glob(os.path.join(VAL, 'runs', '20??-??-??')))
    return [d for d in ds if upto is None or d <= upto]


def results(D):
    """(path, result) of every name of a run. The paths are not looked up first: on the shared folder each lookup takes as long as the reading."""
    at = os.path.join(VAL, 'runs', D)
    try: names = sorted(os.listdir(at))
    except OSError: return
    P = [os.path.join(at, n, 'result.json') for n in names if not n.startswith('.')]
    with cf.ThreadPoolExecutor(16) as ex: R = list(ex.map(_json, P))   # side by side: one at a time took 1.8 s of a card's check (2026-12-25)
    yield from ((p, r) for p, r in zip(P, R) if isinstance(r, dict))


def _patch():
    """The live-out branch's patch.json, cached for PATCH_TTL seconds; {} when it can't be had."""
    try:
        if time.time() - os.path.getmtime(PATCH_CACHE) < PATCH_TTL: return _json(PATCH_CACHE) or {}
    except OSError: pass
    w = tempfile.mkdtemp()
    try:
        subprocess.run(['git', 'clone', '-q', '--depth', '1', '-b', 'live-out', LIVE_REPO, w + '/o'], capture_output=True,
                       timeout=6, cwd=w)
        p = _json(w + '/o/patch.json') or {}
    except Exception: p = {}
    finally: subprocess.run(['rm', '-rf', w], cwd='/')
    try:
        with open(PATCH_CACHE, 'w') as f: json.dump(p, f)
    except OSError: pass
    return p


def _patch_values(p, run):
    """{SYM: {'target': [...], 'spot': [...]}} from a patch built on run D."""
    out = {}
    if not p or not str(p.get('base', '')).startswith(run or '\0'): return out
    for path, v in p.get('set') or []:
        if not (isinstance(path, list) and len(path) >= 2 and path[0] == 'results' and str(path[1]).startswith('@')): continue
        s, rest = path[1][1:], path[2:]
        d = out.setdefault(s, {'target': [], 'spot': []})
        if not rest and isinstance(v, dict):
            for k in ('target', 'spot'):
                if isinstance(v.get(k), (int, float)): d[k].append(float(v[k]))
        elif rest in (['target'], ['spot']) and isinstance(v, (int, float)): d[rest[0]].append(float(v))
    return out


def in_session(now=None):
    try:
        from zoneinfo import ZoneInfo
        t = (now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo('America/New_York'))
    except Exception: return True
    return t.weekday() < 5 and (9, 30) <= (t.hour, t.minute) < (16, 5)


MONTHS = {m: i for i, m in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'), 1)}
DATED = re.compile(r"\b(?:on|at|as\s+of|for|from|in)\s+(?:the\s+)?(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})\b", I)
# Another value even when dated: a round, draft, option or conditional figure.
NOT_LIVE = re.compile(r"\b(?:round(?:'s|’s)?|draft|update(?:'s|’s)?|new|proposed|option|side[- ]test|alternative|would|could|"
                      r"might|if|implied|implies|case|scenario|moves?|moved|from)\b", I)


def day_values(month, day, today=None):
    """{SYM: {'rt': [...], 't12': [...]}} from that day's nightly (runs/YYYY-MM-DD), or None when there is no such run."""
    today = today or dt.date.today()
    y = today.year - (1 if MONTHS[month[:3].lower()] > today.month else 0)
    try: D = dt.date(y, MONTHS[month[:3].lower()], int(day)).isoformat()
    except ValueError: return None
    if not os.path.isdir(os.path.join(VAL, 'runs', D)): return None
    out = {}
    for p, r in results(D):
        s = r.get('symbol') or os.path.basename(os.path.dirname(p))
        rt = r.get('fair_value_median')
        if not isinstance(rt, (int, float)): rt = (r.get('research_leg') or {}).get('model_target')
        out[s] = {'rt': [float(rt)] if isinstance(rt, (int, float)) else [],
                  't12': [float(r['target'])] if isinstance(r.get('target'), (int, float)) else []}
    return out


def live(asof=None, patch=None, now=None):
    """{SYM: {'rt': [...], 't12': [...] or None (not checkable), 'spot': [...]}}. asof (YYYY-MM-DD) = replay: the two newest
    run folders on or before that day, no patch, every value counted."""
    if asof:
        day, late = asof[:10], asof[11:13] >= '21'
        runs = [d for d in run_dates(day) if d < day or late][-2:]
    else:
        st = _json(os.path.join(VAL, 'data', 'hourly_publish_state.json')) or {}
        runs = sorted({d for d in [st.get('run_date')] + run_dates()[-1:] if d})
    out = {}
    for D in runs:
        for p, r in results(D):
            s = r.get('symbol') or os.path.basename(os.path.dirname(p))
            d = out.setdefault(s, {'rt': [], 't12': [], 'spot': []})
            rt = r.get('fair_value_median')
            if not isinstance(rt, (int, float)): rt = (r.get('research_leg') or {}).get('model_target')
            if isinstance(rt, (int, float)): d['rt'].append(float(rt))
            for k, kk in (('target', 't12'), ('spot', 'spot')):
                if isinstance(r.get(k), (int, float)): d[kk].append(float(r[k]))
    if not asof and runs:
        pv = _patch_values(patch if patch is not None else _patch(), (_json(os.path.join(VAL, 'data', 'hourly_publish_state.json')) or {}).get('run_date') or runs[-1])
        for s, v in pv.items():
            if s in out:
                out[s]['t12'] += v['target']; out[s]['spot'] += v['spot']
        if in_session(now):
            for s, d in out.items():
                if not pv.get(s, {}).get('target'): d['t12'] = None
        if patch is None: page_values(out, now)
    return out


def page_values(out, now=None):
    """Adds what Price Targets shows now, read by the function the stored-value lookup uses (stored_answer.page_state), so a
    figure the page shows is never refused from an older cached patch or an unpublished rebuild. Nothing is stored; a failed
    read adds nothing."""
    try:
        import stored_answer
        if os.path.realpath(stored_answer.VAL) != os.path.realpath(VAL): return
        names, _, _, stale = stored_answer.page_state(now, closes=True)
    except Exception: return
    for s, r in names.items():
        d = out.setdefault(s, {'rt': [], 't12': [], 'spot': []})
        for k, kk in (('fair_value_median', 'rt'), ('target', 't12'), ('spot', 'spot')):
            if stale and kk != 'rt': continue   # these move in session and today's move could not be read
            if isinstance(r.get(k), (int, float)): d[kk] = (d[kk] or []) + [float(r[k])]


# ---------- reading the message ----------
def _clean(t):
    for rx in STRIP: t = rx.sub(' ', t)
    return t


def plain(inp):
    out = []
    def walk(x, k=None):
        if k in ('id', 'message_id', 'thread_id', 'attached_outputs', 'emoji', 'recommended', 'url', 'widget', 'draft'): return
        if isinstance(x, str): out.append(x)
        elif isinstance(x, dict): [walk(v, kk) for kk, v in x.items()]
        elif isinstance(x, list): [walk(v, k) for v in x]
    walk(inp); return '\n'.join(out)


def names_in(text, known):
    """Covered names a text mentions: by ticker (not T or BE, which are ordinary letters and words) or company name."""
    found = []
    for s in known:
        tick = s not in ('T', 'BE') and re.search(r'(?<![\w$&/.])' + re.escape(s) + r'(?![\w&])', text)
        if tick or (s in NAMES and re.search(r'(?<![\w&])(?:' + NAMES[s] + r')(?![\w&])', text)): found.append(s)
    return found


def _num(s): return float(s.replace(',', ''))


def _dec(s): return len(s.split('.')[1]) if '.' in s else 0


def matches(shown, vals):
    """shown (the figure's text) equals a value at the rounding shown; whole dollars allow rounding either way."""
    v, d = _num(shown), _dec(shown)
    for x in vals or []:
        if abs(round(x, d) - v) < 1e-9 or (d == 0 and abs(x - v) < 1.0) or abs(x - v) <= 0.5 * 10 ** -d + 1e-9: return True
    return False


def qualified(before):
    """The clause before a figure (and its label) marks it as another value than the live one."""
    seg = CLAUSE_BREAK.split(before)[-1] if before else ''
    return bool(QUAL.search(seg))


def bound(sent, label_rx):
    """(figure text, text before the label, label start) for each $ figure bound to a label in the sentence."""
    out = []
    for m in re.finditer(r'(?:\b(?:live|current|page)\s+)?' + label_rx, sent, I):
        a = re.match(LINK + DOLLAR, sent[m.end():], I)
        if a and '$' in a.group(0): out.append((a.group(len(a.groups())), sent[:m.start()], sent[m.end():m.end() + a.end()]))
        head = re.sub(r"(?:\s|\b(?:live|current|page)\b)*$", '', sent[:m.start()])
        b = re.search(DOLLAR + r"$", head)
        if b: out.append((b.group(1), head[:b.start()], ''))
    return out


def options(text):
    """Every research target (12m) an option's text gives: [{'shown', 'pct' (signed, None when not given), 'pdec', 'round',
    'unchanged', 'base'}], or None in the list for a label whose figure can't be read. 'shown' is the figure the pick leads to; in
    "moves from $A to $B" and "now $A, would be $B" that is B, and A is its 'base', which must be the live figure."""
    out, text = [], _clean(text)
    for m in re.finditer(RT, text, I):
        rnd = bool(ROUND.search(text[:m.start()])); rest = text[m.end():]
        a = OPT_FIG.match(rest)
        if not a:
            if OPT_LOOSE.match(re.split(r'(?<=[a-z)%])\.\s|;|\n', rest)[0]): out.append(None)
            continue
        more = rest[a.end():]
        skip = re.match(r'[\s,;)*]*(?:(?:and|but)\b)?', more).end()
        b = OPT_FIG.match(more[skip:])
        start = re.search(r'\bfrom\b', rest[:a.start(3)], I)
        price = b and re.search(r'\$\s?$', more[skip:skip + b.start(3)]) or b and re.search(r'\.\d\d$', b.group(3))
        # a second figure of the same target: a price in the same clause after a word of movement; a year or a count is not one
        second = b and (start or price) and ';' not in more[:skip] and OUTCOME.search(more[skip:skip + b.start(3)])
        if start and not second:  # a starting figure with no figure it leads to
            out.append(None); continue
        if second and (start or not (a.group(2) or a.group(5))): read = [(b, more[skip:], a.group(3))]  # "from $A to $B"
        elif second: read = [(a, rest, None), (b, more[skip:], None)]  # each has its own %: each is held to the live one
        else: read = [(a, rest, None)]
        for a, rest, base in read:
            frm = re.match(r'[\s,)*(]*from\s+' + FIG, rest[a.end():], I)
            if frm and base is None: base = frm.group(1)  # "$B (+Y%) from $A"
            s1, p1, shown, word, s2, p2 = a.groups(); lead, tail = rest[:a.start(3)], rest[a.end():]
            p, s = (p2, s2) if p2 else (p1, s1)
            pct = None
            if p:
                fall = re.search(FALL, (word or '') if p2 else lead, I) or (p2 and re.match(r'\s*(?:' + FALL + ')', tail, I))
                pct = -float(p) if s in ('-', '−') or (not s and fall) else float(p)
            out.append(dict(shown=shown, pct=pct, pdec=_dec(p) if p else 0, round=rnd, base=base,
                            unchanged=bool(UNCHANGED.search(lead) or re.match(r'[\s,(*:;—–-]*' + UNCHANGED.pattern, tail, I))))
    return out


def ties(o, live_vals):
    """An option's figure is measured from the live research target: figure / live - 1 prints as its %, or, with no %, it is the live figure."""
    x, h = _num(o['shown']), 0.5 * 10 ** -_dec(o['shown'])
    for v in live_vals:
        if o['pct'] is None:
            if abs(x - v) <= h + 1e-9: return True
            continue
        hp = 0.5 * 10 ** -o['pdec'] + 1e-9
        if ((x - h) / v - 1) * 100 <= o['pct'] + hp and ((x + h) / v - 1) * 100 >= o['pct'] - hp: return True
    return False


def split_options(text):
    """(options, rest) of a message: an option is the lines from a bold label (OPTION_LINE) through its "Pick if", wherever that
    stands before the next label. Every other line, a bold background line included, is in rest, so each line is read by exactly
    one of the two checks: options by option_problems, rest against the live figures."""
    opts, rest, cur = [], [], []
    for l in text.split('\n') + [None]:
        pick = l is not None and re.search(r'\bPick if\b', l, I)
        if cur and not pick and (l is None or OPTION_LINE.search(l)): rest += cur; cur = []  # a label with no "Pick if" of its own
        if l is None: break
        if cur and pick and LABEL_LINE.search(l): rest += cur; cur = []
        if pick: opts.append('\n'.join(cur + [l])); cur = []
        elif cur or OPTION_LINE.search(l): cur.append(l)
        else: rest.append(l)
    return opts, '\n'.join(rest)


def option_texts(tool, inp):
    """The option texts of a card, or the option lines of a card's context message ("Pick if")."""
    if tool in CARD_TOOLS:
        return [f"{o.get('label', '')}: {o.get('consequence', '')}" for o in inp.get('options') or [] if isinstance(o, dict)]
    return split_options(plain(inp))[0]


def option_problems(texts, whole, L):
    """Check 5: options whose research target (12m) does not tie to a live one of the names the card is about."""
    names = names_in(whole, L); vals = [v for s in names for v in L[s].get('rt') or []]
    if not vals: return []
    live_s = ', '.join(f"{s} ${L[s]['rt'][-1]:,.2f}" for s in names[:4] if L[s].get('rt')); P = []
    for t in texts:
        for o in options(t):
            if o is None: P.append(f'an option\'s research target (12m) can\'t be read in "{_clean(t).strip()[:90]}": write "{FORM}"')
            elif not o['round'] and o['base'] and not ties(dict(shown=o['base'], pct=None), vals):
                P.append(f"an option starts from a research target (12m) of {o['base']}, which is not the live one ({live_s})")
            elif not o['round'] and not ties(o, vals):
                pc = f" ({o['pct']:+.{o['pdec']}f}%)" if o['pct'] is not None else ''
                P.append(f"an option's research target (12m) {o['shown']}{pc} is not measured from the live one ({live_s}): size it from the "
                         'live figure, or, if the card is sized on a round or draft that is not live, call it "round research target '
                         '(12m)" on every option and give the live research target (12m) in the context')
    return P


def round_without_live(texts, whole, L):
    """The names whose live research target (12m) is missing although an option uses a round's or a draft's figure ('' = fine)."""
    if not any(o and o['round'] for t in texts for o in options(t)): return ''
    names = [s for s in names_in(whole, L) if L[s].get('rt')]
    shown = [m.group(1) for m in re.finditer(DOLLAR, _clean(whole))]
    if not names or any(matches(x, L[s]['rt']) for x in shown for s in names): return ''
    return ', '.join(f"{s} ${L[s]['rt'][-1]:,.2f}" for s in names[:4])


def option_missing(inp, whole, L):
    """Labels of a card's options that give neither a research target (12m) with its change nor "no model change" (Kilian 2026-12-21
    "i need the blended research target impact quoted for each option always"). [] when the card is about no covered name."""
    if not any(L[s].get('rt') for s in names_in(whole, L)): return []
    out = []
    for o in inp.get('options') or []:
        if not isinstance(o, dict): continue
        t = f"{o.get('label', '')}: {o.get('consequence', '')}"
        if NO_MODEL_CHANGE.search(t) or any(f and (f['pct'] is not None or f['unchanged']) for f in options(t)): continue
        out.append(str(o.get('label', '')))
    return out


def check(tool, inp, asof=None, data=None, now=None, patch=None):
    if tool not in MSG: return None
    text = _clean(plain(inp))
    ot = option_texts(tool, inp)
    if '$' not in text and '%' not in text and not any(options(t) for t in ot): return None
    # Option text describes what a pick would do ("research target (12m) $68.99 (+1.7%)", RULES 53), so it is held to the
    # label rule only: the card's options, and option lines of a context message ("- **Label**: ...", "Pick if:").
    opts = inp.get('options') if isinstance(inp, dict) and tool in CARD_TOOLS else None
    live_text = _clean(plain({k: v for k, v in inp.items() if k != 'options'})) if opts is not None else text
    live_text = split_options(live_text)[1]
    L = data if data is not None else live(asof, patch, now)
    if not L: return None
    all_names = names_in(text, L)
    problems, last_named = [], []
    for m in DMV.finditer(QUOTED.sub(' ', '\n'.join(l for l in text.split('\n') if not l.lstrip().startswith('>')))):
        problems.append(f'"{re.sub(chr(10), " ", m.group(0)).strip()}": Kilian\'s name for this figure is the research target (12m) '
                        f'(his "blended" value): write "{FORM}", or "round research target (12m) $X" for a round\'s or a draft\'s')
    problems += option_problems(ot, text, L)
    miss = round_without_live(ot, text, L) if tool not in CARD_TOOLS else ''  # a card's own is read with its context by card_check.py
    if miss: problems.append(f'the options use a round research target (12m), so the message also gives the live one ({miss})')
    for sent in SENT.split(live_text):
        if not sent.strip(): continue
        here = names_in(sent, L)
        prev, last_named = last_named, (here or last_named)
        cands = here or prev or all_names or sorted(L)  # no name at all: it must be some name's live figure
        for lbl, key, other, oname in ((RT, 'rt', 't12', '12-month target'), (T12, 't12', 'rt', 'research target (12m)')):
            for shown, before, link in bound(sent, lbl):
                named = names_in(before + link, L) or prev or here or all_names
                cands = named or sorted(L)
                seg = CLAUSE_BREAK.split(before)[-1] + ' ' + link
                dm = DATED.search(seg) or DATED.search(sent[sent.find(link) + len(link):] if link else '')
                if dm:  # a dated figure is held to that day's nightly, when there is one
                    if NOT_LIVE.search(seg): continue
                    today = dt.date.fromisoformat(asof[:10]) if asof else None
                    DV = day_values(dm.group(1), dm.group(2), today)
                    if not DV: continue
                    vals = [v for s in cands for v in (DV.get(s, {}).get(key) or [])]
                    if vals and not matches(shown, vals):
                        which = 'research target (12m)' if key == 'rt' else '12-month target'
                        problems.append(f'${shown} is called the {which} on {dm.group(1)} {dm.group(2)}, but that night\'s '
                                        f'{which} was ' + ', '.join(f'{s} ${DV[s][key][0]:,.2f}' for s in cands if DV.get(s, {}).get(key)))
                    continue
                if qualified(before) or QUAL.search(link): continue
                vals = [v for s in cands for v in (L[s].get(key) or [])]
                if any(L[s].get(key) is None for s in cands): continue  # 12-month target in session with no patch
                if not vals or matches(shown, vals): continue
                which = 'research target (12m)' if key == 'rt' else '12-month target'
                if not named:
                    problems.append(f'${shown} is called the {"research target (12m)" if key == "rt" else "12-month target"} '
                                    'but is no covered name\'s live figure (the message names no company)')
                    continue
                if len(cands) > 4: live_s = 'not that of any name the message mentions'
                else: live_s = ', '.join(f'{s} ${max(L[s][key]):,.2f}' if len(set(round(x, 2) for x in L[s][key])) == 1 else
                                   f'{s} ' + ' or '.join(f'${x:,.2f}' for x in sorted(set(round(x, 2) for x in L[s][key])))
                                   for s in cands if L[s].get(key))
                mix = [s for s in cands if matches(shown, L[s].get(other) or [])]
                problems.append(f'${shown} is called the {which} but the live {which} is {live_s}' +
                                (f' (${shown} is the live {oname})' if mix else ''))
        if re.search(RT + '|' + T12, sent, I):
            key = 'rt' if re.search(RT, sent, I) else 't12'
            for m in UPSIDE.finditer(sent):
                if qualified(sent[:m.start()]): continue
                u = _num((m.group(1) or m.group(4)).replace('−', '-')) / 100
                if (m.group(2) or m.group(3)).lower() == 'downside' and u > 0: u = -u
                if any(L[s].get(key) is None for s in cands): continue
                stated = [_num(x.group(len(x.groups()))) for x in PRICE_LBL.finditer(sent)]
                ok, any_pair = False, False
                for s in cands:
                    spots = stated or (L[s].get('spot') or [])
                    if in_session(now) and not stated and not asof and len(L[s].get('spot') or []) < 2: continue
                    for t in L[s].get(key) or []:
                        for p in spots:
                            any_pair = True
                            if p and abs((t / p - 1) - u) <= 0.006 + 0.5 * 10 ** -_dec(m.group(1) or m.group(4)) / 100: ok = True
                if any_pair and not ok:
                    problems.append(f'{m.group(0).strip()} against the {"research target (12m)" if key == "rt" else "12-month target"} '
                                    f'does not match the live figure against the last price')
    card = tool in CARD_TOOLS or re.search(r'\bPick if\b', text, I)
    if card and not BLANKET.search(text):
        read = {x for t in ot for f in options(t) if f for x in (f['shown'], f['base'])}  # both figures of "moves from $A to $B"
        for sent in SENT.split(text):
            for clause in re.split(r';\s|\s[—–]\s|,\s(?=\D)', sent):
                prev_end = 0
                for m in re.finditer(DOLLAR, clause):
                    pre, post = clause[prev_end:m.start()], clause[m.end():m.end() + 30]
                    prev_end = m.end()
                    if m.group(1) in read: continue
                    bt = BARE_TARGET.search(pre[-40:])
                    if bt and not TARGET_QUAL.search(pre[-40:][:bt.start()]):
                        problems.append(f'"target ${m.group(1)}" on a card: say which target (research target (12m), '
                                        '12-month target, round research target, Street target ...)')
                    elif not (LABEL.search(pre[-60:]) or LABEL.search(post)):
                        problems.append(f'${m.group(1)} on a card has no label saying what it is')
    if not problems: return None
    seen = []
    for p in problems:
        if p not in seen: seen.append(p)
    return ('TARGET LABEL (Kilian 2026-12-20, AppLovin card: an update draft\'s value shown as the live research target, '
            '"sometimes i won\'t be able to tell"; 2026-12-21 "THE RESEARCH TARGET IS THE BLENDED VALUE"): ' + '; '.join(seen[:6]) + ('; ...' if len(seen) > 6 else '') +
            '. Labels follow the Price Targets page: research target (12m) = fair_value_median of the published run\'s '
            'result.json (Kilian\'s "blended" target), 12-month target = its `target`, half options market (re-marked live in '
            'session). Quote the live figure from that file, or label the figure for what it is: round research target (12m), '
            'last price, Street target, stop, take-profit.')


def replay(path):
    n = bad = 0
    for line in open(path):
        try: d = json.loads(line)
        except ValueError: continue
        n += 1
        try:  # a saved server answer: the body is the activity JSON (status text, card)
            b = json.loads(d.get('text', ''))
            d['text'] = json.dumps(b.get('decision'), ensure_ascii=False) if b.get('decision') else b.get('text', d['text'])
            if b.get('decision'): d['kind'] = 'card'
        except (ValueError, AttributeError): pass
        tool = 'mcp__hearthbot__request_decision' if d.get('kind') == 'card' else 'mcp__hearthbot__post_message'
        r = check(tool, {'text': d.get('text', '')}, asof=d.get('at') or None)
        if r:
            bad += 1
            print(f"--- {d.get('at')} {d.get('thread_title', '')[:40]} {d.get('message_id', '')}\n{r[:900]}")
    print(f'{bad} of {n} refused')


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--replay':
        replay(sys.argv[2]); sys.exit(0)
    try: ev = json.load(sys.stdin)
    except ValueError: sys.exit(0)
    try: reason = check(ev.get('tool_name', ''), ev.get('tool_input') or {})
    except Exception as e:  # fail open
        sys.stderr.write(f'target_label_check: {e!r}\n'); sys.exit(0)
    if reason:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': reason}}))
