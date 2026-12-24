#!/usr/bin/env python3
"""PreToolUse hook on mcp__hearthbot__request_decision: no decision card without its reasoning laid out first.

Rule (Kilian 2026-11-10, "when you give me cards relevant to valuations i need you to give full context as well as the
sources + reasoning supporting each"; 2026-11-13 "enforce the every card needs reasoning laid out rule in code"):
every decision card follows a message in the thread that gives the context, and for EACH option its reasoning (and, for
a valuation card, its engine-sized effect). A card holds one short line per option, so the message is where the reasoning lives.
RECONCILABLE OPTIONS (Kilian 2026-12-09, INTC DCAI card: "you give me outcomes which are not reconcilable with each other
absent some catalyst you don't state"): each valuation option has "Pick if: <catalyst or evidence>" saying what would make a
rational forecaster choose it over the others, and a vague source phrase in quotes ("take a while") is followed in the same
sentence by what it means ("means ~2 quarters", "read as", "i.e."). Refused otherwise (PICK_IF, vague_uninterpreted()).
SHORT FORM (Kilian 2026-12-09, INTC cards: "this is too much information for each card, i only need brief context for what
the item is and justification for the logic behind each option unless you think there is important extra information"):
brief context on what the item is, then one line per option justifying its logic. No Street-per-year block and no source
list per option are required; one short source link per option is fine, and extra detail goes in only when it matters.
Several short cards may share one context message: a message an earlier card already used still counts for a later card
when it has a section for each of the later card's options (and the later card is not the same card again).

What this hook refuses (the card is never posted; the session gets the list of problems):
  1. no context message: none since the last card that went out, and the last one (shared with earlier cards) has no
     section for this card's options (the message must come FIRST, in an earlier step, not in the same batch as the card),
  2. no context part (no words before the first option). No length floor: Kilian never set one (2026-12-02: a 120-char
     floor refused a full context message; "i never asked for that fix it"),
  3. an option of the card with no section of its own in the message. A section starts on its own line with the
     option's label, e.g. "**Keep 0.33**: ...", "1. Keep 0.33 - ...", "### Option A: Keep 0.33", "- Keep 0.33: ...",
  4. a section with no reasoning (no words besides links and the label); no length floor,
  5. a valuation message with no source link at all (http/https URL, or a Markdown link to a project file), unless it
     says "No source: <why>"; since 2026-12-09 a link per option is no longer required (short form),
  6. on a valuation card (is_valuation(): a STRONG valuation word, or a weaker one like target/weight/exit with no
     PROCESS word, or with a covered ticker or $ price named), a section with no sized number (a % or a price).
     A code/process card (about a hook, check, override, nightly, PR, thread, workflow... and not a valuation card) still
     needs 1-4, but no source line (5) and no sized number, since neither exists for it (2026-12-01).
  8. RULES 51 (2026-12-10, zero_move_card(), no override): every option's printed research target (12m) or % effect under 0.5%
     (zero-move: trace it, fix the model or decide it yourself), an option that books another basis than the row the card says it
     is (consumer vs company-wide ...), or, on a card about a figure, an option line with no level of that figure.
  7. (retired 2026-12-09, short form) the Street-per-fiscal-year block on the message. The set must still carry a
     consensus row for each year a card moves (judgment_check.py card-no-street, RULES.md 25); street_missing() stays
     for callers that want it.
The text is checked for form only; whether the reasoning is right and the links show what it says is still on the
session (and the gate text agent for model cards).

GATE RULE (Kilian 2026-11-15, SPCX: five cards went out while the citation gate ran, then the gate failed an invented
claim, wrong numbers and missing options in them): no card while the round it is about has a citation gate that is not
clean. The rounds a session works on are found in its transcript (runs/DATE/SYM paths or "script.py ... DATE SYM", and
driver_models/SYM[/quarterly] paths or "drv.py/qdrv.py ... SYM"). Checked: a round the card or its context message names
outright (runs/DATE/SYM, "DATE SYM", "SYM round DATE", driver_models/SYM) is added to the session's; per symbol the
newest research round is checked, plus a driver set only when named outright or built after that round (2026-12-02: an old
driver folder listed earlier in the session is not the round being carded); if the card names no symbol and is a
valuation card: the symbol touched last.
  round runs/DATE/SYM (has supervisor.json): clean = citation_audit.json with clean true and no open_failures, written
     after gate/merged.json and gate/checklist.json (a later merge or re-prep means the gate is running again);
  driver set driver_models/SYM[/quarterly]: clean = gate.json with clean true, written after set.json.
Exception (the gate-round cap (gate_rounds.py), Kilian 2026-11-18): after gate round 2, when every row still open is a must-card row
(gate/must_card.json: unsupported / trend_only / back_solved), the round counts as clean for cards: those rows are carded now.
Also from gate round 2 on, after the fix pass (citation_audit.json newer than the merge), a round whose every open row is a
must-card row or is named by one of the set's open cards (judgment_calls_for_kilian gate_rN_row / gate_row) counts as clean
for cards (2026-12-03, AMZN 12-02: rows only Kilian's answer could close, and no card allowed while they were open).
Open (no gate yet or still running) or failed -> refused. A card that is not gated (e.g. a driver-set approval before
the build) needs a logged override:
    python3 /root/.claude/plugins/synced/*/thread-guard*/hooks/card_check.py allow-ungated --why "<what the card is and why no gate applies>"
which lets exactly the next card past the gate check (the reasoning check still applies).
Status of a round: python3 /root/.claude/plugins/synced/*/thread-guard*/hooks/card_check.py gate-status DATE SYM | drv SYM [quarterly]

No override of the reasoning check (the bare-card pass was removed 2026-12-17: nothing a session holds can prove Kilian
asked for one).

Test a draft before posting:
    python3 /root/.claude/plugins/synced/*/thread-guard*/hooks/card_check.py draft MSG.md "Label 1" "Label 2" [--valuation]
Model cards from supervisor.json: `python3 valuation/judgment_check.py cards D SYM` prints a message in this form.
CLOUD THREADS (2026-12-08, "Enforce tracing releases to every driver": three cards refused with "No context message" after a
correct one went out): a cloud thread runs Claude Code as a tool server (`claude mcp serve --session-tunnel`) and writes
no session transcript, so transcript_path names a file that does not exist and every card looked message-less.
0.2.25 kept a card-only log here; since 0.2.26 session_log.py keeps one stand-in transcript for every check (all calls,
refusals, and the wake the session logs itself), and run.py points transcript_path at it when the transcript is missing.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_card_check.py
"""
import datetime as dt, glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass  # a copy of this one file alone (tests)

CARD_TOOL = 'mcp__hearthbot__request_decision'
MSG_TOOLS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message')
WORDS = re.compile(r'[A-Za-z]{2,}')  # presence only: no character floors (Kilian 2026-12-02)
VALUATION = re.compile(r'research target|price target|\btarget\b|valuation|driver|multiple|forecast|\beps\b|margin|'
                       r'revenue|capex|guid(?:e|ance)|exit|weight|sizing|position|\bRT\b', re.I)
# Words that mean a valuation call whatever else the card is about. The rest of VALUATION (target, exit, weight, sizing,
# position, driver, multiple, guide, RT) also name code and process things ("the go-live publish of a finished target",
# "the nightly market-hours stop"), so on their own they make a valuation card only when no PROCESS word is there or a
# covered ticker or a $ price is named (2026-12-01: a card on removing a nightly --why override was held to valuation form).
STRONG = re.compile(r'research target|price target|valuation|forecast|\beps\b|margin|revenue|capex|guidance|\bP/E\b|'
                    r'EV/EBITDA|\bFCF\b|\bstop[- ]loss|take[- ]profit|\$\s?\d', re.I)
PROCESS = re.compile(r'\b(?:code|hook|script|check|test|override|nightly|cron|job|plugin|PR|pull request|commit|merge|branch|'
                     r'repo|thread|workflow|card|rule|refus\w*|flag|log|file|folder|run|publish|schedule|market[- ]hours)\b', re.I)
SIZED = re.compile(r'[+\-−]?\d+(?:\.\d+)?\s?%|\$\s?\d|\b\d+\.\d+\b|\bbp\b|\b\d+\s?bps?\b', re.I)
URL = re.compile(r'https?://[^\s)\]>]+')
MDLINK = re.compile(r'\[[^\]]+\]\(([^)\s]+)\)')
REVEPS = re.compile(r'\brevenues?\b|\bsales\b|\beps\b', re.I)
FYR = re.compile(r'\bFY\s?(20\d\d|\d\d)(?:\s?[-\u2013]\s?(?:FY\s?)?(20\d\d|\d\d))?\b', re.I)
STREET = re.compile(r'\bstreet\b|\bconsensus\b', re.I)
STREET_OK = re.compile(r'\d|none published|no consensus', re.I)
NOSRC = re.compile(r'no (?:outside )?sources?\s*[:\-–—]\s*(.+)', re.I)
# Kilian 2026-12-09 (INTC DCAI card: "you give me outcomes which are not reconcilable with each other absent some catalyst
# you don't state ... explain why a rational actor would go with option 2 over option 1"; "what does 'take a while' mean and
# could it actually mean a delay?"): each valuation option states the catalyst or evidence that would make it the pick, and
# a vague quoted source phrase is followed by what it means.
PICK_IF = re.compile(r'\b(?:pick|choose)(?: this| it)? (?:if|when)\b\s*[:\-–—]?\s*(?:[A-Za-z]{2,}|an?\s+(?:[A-Za-z]{2,}|[\d$][^\n]{2,})|[\d$"“(+\-−][^\n]{2,})', re.I)  # a condition may open with a figure ("1.6T ships ...", CRDO 2026-12-14)
VAGUE = re.compile(r'take (?:a )?(?:while|time)|over time|in time|soon|shortly|eventually|gradual(?:ly)?|near[- ]term|'
                   r'long(?:er)?[- ]term|ramp(?:ing)?(?: up)?|later|in the coming (?:quarters|years|months)|at some point|'
                   r'down the road|in due course|over the next few', re.I)
QUOTED = re.compile(r'["“]([^"”\n]{2,200})["”]|(?<![A-Za-z])[\'‘]([^\'’\n]{2,200})[\'’](?![A-Za-z])')
INTERP = re.compile(r'\bmeans?\b|\bread (?:it )?as\b|\bi\.e\.|\binterpret|\bwhich we take as\b|=\s*\S', re.I)


def vague_uninterpreted(text):
    """Vague phrases inside a quote with no interpretation in the same sentence after the quote (Kilian 2026-12-09)."""
    out = []
    for m in QUOTED.finditer(text or ''):
        v = VAGUE.search(m.group(1) or m.group(2))
        if not v: continue
        rest = re.split(r'(?<=[.!?])\s|\n', (text or '')[m.end():], maxsplit=1)[0]
        if not INTERP.search(rest): out.append(v.group(0))
    return list(dict.fromkeys(out))
ALLOW_CMD = re.compile(r'card_check\.py\s+allow-next\b')
UNGATED_CMD = re.compile(r'card_check\.py\s+allow-ungated\b')
VAL = os.environ.get('CARD_CHECK_VAL_DIR', '/mnt/project-files/valuation')
SYM = r'[A-Z][A-Z0-9]{0,6}(?:\.[A-Z])?'
ROUND_REF = re.compile(r'\b(20\d\d-\d\d-\d\d)(?:/|[ \t]+)(' + SYM + r')\b')
DRV_REF = re.compile(r'driver_models/(' + SYM + r')(/quarterly)?\b|\b(q?)drv\.py[ \t]+[\w-]+[ \t]+(' + SYM + r')\b')
LOG = os.environ.get('CARD_CHECK_LOG', '/mnt/project-files/valuation/data/rule_overrides.jsonl')
# a line that opens an option section: optional quote/bullet/number/heading/bold/"Option X:", then the label
PREFIX = (r'^[ \t>]*(?:[-*+•]|\d+[.)])?[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*|__|\*)?[ \t]*'
          r'(?:option[ \t]*\w{0,2}[ \t]*[:.)\-–—]?[ \t]*(?:\*\*|__)?[ \t]*)?[(\[\"“\']?[ \t]*')


def _label_re(label):
    words = re.findall(r'\w+|[^\w\s]', label)
    words = [re.escape(w) for w in words if re.match(r'\w', w)] or [re.escape(label.strip())]
    # leading punctuation of the label ("$1M-customer growth", "+5% capex", "~30x") is matched as written, or left out
    lead = re.match(r'[^\w\s]+', label.strip())
    lead = r'(?:' + re.escape(lead.group(0)) + r'[ \t]*)?' if lead else ''
    return re.compile(PREFIX + lead + r'[\W_]*'.join(words), re.I | re.M)


def fiscal_years(text):
    """FY2027 / FY27 / FY2027-29 / FY27-FY29 -> {2027, 2028, 2029}."""
    out = set()
    for a, b in FYR.findall(text or ''):
        a = int(a) + (2000 if len(a) == 2 else 0); b = (int(b) + (2000 if len(b) == 2 else 0)) if b else a
        out |= set(range(a, b + 1)) if 0 <= b - a <= 10 else {a}
    return out


def street_missing(text):
    """Fiscal years a revenue / EPS message names with no Street line (RULES.md 25) -> sorted list ([] = fine)."""
    text = text or ''
    if not REVEPS.search(text): return []
    named = {y for y in fiscal_years(text) if y >= dt.date.today().year}  # past fiscal years are actuals: no Street line needed
    if not named: return []
    have = set()
    for line in text.splitlines():
        if STREET.search(line) and STREET_OK.search(FYR.sub('', line)): have |= fiscal_years(line)
    return sorted(named - have)


FILEPATH = re.compile(r'[\w.\-]*(?:/[\w.\-]+)+\.(?:py|jsonl?|md|html|csv|xlsx|sh|txt)\b|\bvaluation/')


def tickers():
    """Names with a driver model or a research round (folder names under driver_models/ and runs/DATE/)."""
    out = set()
    for d in [os.path.join(VAL, 'driver_models')] + sorted(glob.glob(os.path.join(VAL, 'runs', '20*')))[-3:]:
        try: out |= {n for n in os.listdir(d) if re.fullmatch(r'[A-Z][A-Z0-9]{0,6}(?:\.[A-Z])?', n)}
        except OSError: pass
    return out


# An approval card for a step already chosen (Kilian 2026-12-14: "why isn't there a card for this ... why are you not doing work
# i have already given permission for"): auto mode or a permission prompt blocked a git commit, a file restore, a re-run, and
# the card asks only whether to carry it out. It names the round or its target as context, which made it a valuation card that
# needed a sized % and "Pick if:" per option, so the card could not go out. Such a card is a process card when the text is about
# the blocked step (STEP_CTX) and every option label is a do / don't of a step (STEP_ACT) with no valuation word or number.
STEP_CTX = re.compile(r'auto[- ]?mode|permission|\bgit\b|safe_commit|vgit|uncommitted|\bblocked\b', re.I)
STEP_ACT = re.compile(r'\b(?:commit\w*|restore|reset|revert|undo|retry|re-?run|re-?apply|apply|push|merge|approve|allow|proceed|'
                      r'go ahead|skip|stop|wait|hold|leave)\b', re.I)


def step_card(labels, text):
    """True for an approval card on a blocked step (see STEP_CTX / STEP_ACT): checked as a process card."""
    labels = [str(l) for l in labels or [] if str(l).strip()]
    # one step label is enough: the other is often "Not now" / "Later" (DY commit card 2026-12-14 was still refused); no label
    # may carry a valuation word or number, so a valuation choice never passes as a step
    return bool(labels) and bool(STEP_CTX.search(FILEPATH.sub(' ', text or ''))) and \
        any(STEP_ACT.search(l) for l in labels) and not any(STRONG.search(l) or SIZED.search(l) for l in labels)


def is_valuation(text):
    """A valuation card (sources, sized numbers and Street lines required) or a code/process card (context and
    reasoning per option required). Strong valuation words always make it a valuation card; weak ones (target, weight,
    exit, ...) do unless the text is about process and names no covered ticker and no $ price."""
    text = FILEPATH.sub(' ', text or '')  # "valuation/nightly.py" names a folder, not a valuation
    if STRONG.search(text): return True
    if not VALUATION.search(text): return False
    if not PROCESS.search(text): return True
    return any(ticker_named(t, text) for t in tickers())


# "Reg T", "Form D", "Rule S", "Class A": the letter names a thing, not a ticker (12-17: "the Reg T check" made a workflow card a
# valuation card and asked it for sizing)
NAMED_THING = re.compile(r'(?:reg(?:ulation)?|form|schedule|exhibit|section|rule|item|class|series|tier|option|plan|part|step|'
                         r'phase|note|grade|card)\.?\s+$', re.I)


def ticker_named(t, text):
    for m in re.finditer(r'(?<![A-Za-z0-9$])' + re.escape(t) + r'(?![A-Za-z0-9])', text or ''):
        if len(t) == 1 and NAMED_THING.search(text[max(0, m.start() - 12):m.start()]): continue
        return True
    return False


def problems(text, labels, valuation=None, process=False):
    """Form problems of a context message for a card with these option labels ([] = fine)."""
    text = text or ''
    P = []
    starts = []
    for i, lab in enumerate(labels):
        m = _label_re(lab).search(text)
        if not m:
            P.append(f'option {i + 1} "{lab}" has no section of its own: start a line with the label, '
                     f'e.g. "**{lab}**: <one line on its logic>"')
        else:
            starts.append((m.start(), m.end(), i))
    starts.sort()
    first = starts[0][0] if starts else len(text)
    ctx = URL.sub('', text[:first]).strip()
    if not WORDS.search(ctx):
        P.append('no context before the first option: say briefly what the item is and what is booked now')
    if valuation is None:
        valuation = is_valuation(text) and not step_card(labels, text)
    process = process or not valuation and bool(PROCESS.search(text))
    for k, (s, e, i) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(text)
        sec, lab = text[e:end], labels[i]
        prose = MDLINK.sub(lambda m: m.group(0).split('](')[0], sec)
        prose = re.sub(r'\s+', ' ', URL.sub('', prose)).strip()
        if not WORDS.search(prose[len(lab):] if prose.lower().startswith(lab.lower()) else prose):
            P.append(f'option {i + 1} "{lab}": no reasoning: one line on the logic behind it')
        if valuation and not SIZED.search(sec) and not re.search(r'\bno\s+model\s+(?:or\s+trade\s+)?change\b', sec, re.I):  # RULES 65: such a pick has no target to give
            P.append(f'option {i + 1} "{lab}": valuation card but no sized number (the research target (12m) it leads to and its % change)')
        if valuation and not process and not PICK_IF.search(sec):
            P.append(f'option {i + 1} "{lab}": no "Pick if: <catalyst or evidence>": say what would make a rational forecaster '
                     f'choose this option over the others (Kilian 2026-12-09: options must be reconcilable with each other)')
    if valuation and not process:
        P += [f'vague source phrase "{q}" not interpreted: follow it with what it means and whether it could mean a delay, '
              f'e.g. "{q}" (means ~2 quarters, so ...)' for q in vague_uninterpreted(text)]
    if valuation and not process and starts and not (URL.search(text) or MDLINK.search(text)):
        nos = NOSRC.search(text)  # short form (2026-12-09): one link for the evidence, not one per option
        if not nos or not WORDS.search(nos.group(1)):
            P.append('no source link anywhere in the message: give one short link for the evidence (or "No source: <why none can exist>")')
    return P


def no_estimate(msg, labels, inp=None):
    """RULES 46 (Kilian 2026-12-09, NFLX card B: "never leave an item like this unsized because there is no source for it yet, this
    should fail loudly"): an option that leaves a known item out, at zero or flat because no source sizes it. Reads each option's
    section of the context message and each option's consequence on the card, with valuation/estimate_check.py's phrases()."""
    try:
        ed = os.environ.get('ESTIMATE_CHECK_DIR', '/mnt/project-files/valuation')  # the live code, also when VAL is a test folder
        if ed not in sys.path: sys.path.insert(0, ed)
        import estimate_check
    except Exception: return []
    secs = [(str(o.get('label', '')), str(o.get('consequence', ''))) for o in (inp or {}).get('options') or [] if isinstance(o, dict)]
    text = msg or ''
    starts = sorted((m.start(), m.end(), i) for i, lab in enumerate(labels) for m in [_label_re(lab).search(text)] if m)
    for k, (s, e, i) in enumerate(starts):
        secs.append((labels[i], text[e:starts[k + 1][0] if k + 1 < len(starts) else len(text)]))
    P = []
    for lab, sec in secs:
        for ph, s in estimate_check.phrases(sec):
            P.append(f'option "{lab}" leaves an item out for lack of a source ("{ph}": {s[:160]}): estimate it with a reasoned, cited figure (RULES 46, no override)')
    return list(dict.fromkeys(P))


def round_share(msg, labels, inp=None):
    """RULES 50 (Kilian 2026-12-10, NVDA card "Half of TPU growth off ACIE" on an assumed 50%, then "Quarter" on no better source:
    "it can't take me having to ask a simple question for you to realize your own errors like this"): an option or recommendation
    sized by a round share or a one-period ratio that the same text does not source, fit or sweep. Reads each option's section of
    the context message and the card's question, reason and options, with valuation/share_check.py's text_problems()."""
    try:
        ed = os.environ.get('ESTIMATE_CHECK_DIR', '/mnt/project-files/valuation')
        if ed not in sys.path: sys.path.insert(0, ed)
        import share_check
    except Exception: return []
    card = '\n'.join([str((inp or {}).get(k, '')) for k in ('question', 'reason')] +
                      [f"{o.get('label', '')}: {o.get('consequence', '')}" for o in (inp or {}).get('options') or [] if isinstance(o, dict)])
    full = (msg or '') + '\n' + card  # a source or sweep for the share anywhere in the message or card covers it
    P = []
    for kind, ph, s in share_check.text_problems(full):
        what = 'a round share' if kind == 'round-share' else 'a ratio or step taken from one period'
        P.append(f'"{ph}" is {what} with no source beside it, no fit on several periods and no sweep ({s[:160]}): '
                 f'source that share (src id or link right beside it), fit it, or sweep its range and size each value (RULES 50, no override)')
    return list(dict.fromkeys(P))


# RULES 50, unsourced readings (Kilian 2026-12-14, CRDO card: two unnamed 12% customers in the 10-Q "read as Big-4" with no source; "do you have
# good reason to believe this is the case? ... ask yourself these obvious questions before you start work"): a card that rests on
# an unsourced reading or assumption, or on a customer / revenue share with no source beside it, is refused.
CONV = re.compile(r"\bread (?:(?:it|them|this|these|that|those) )?as\b|\b(?:taken|treated|counted|presumed) (?:to be|as)\b|"
                  r"\b(?:by|per|under) (?:the |our |a |usual |standard |market |street )?convention\b|\bconventionally\b|"
                  r"(?<!naming )(?<!file )(?<!mid-year )(?<!half-year )(?<!year )(?<!period )(?<!sign )\bconvention\b|\bassum(?:e|es|ed|ing|ptions?)\b|\bpresum(?:e|es|ed|ably)\b", re.I)
CONV_NEG = re.compile(r"\b(?:no|not|never|without|rather than|instead of|don't|do not|isn't|aren't|nor|drops?|dropped|replac\w*)\b"
                      r"(?:\s+\S+){0,2}\s*$", re.I)
SHARE_PCT = re.compile(r"\b\d+(?:\.\d+)?\s?%\s+(?:each|apiece|share\b|stake\b|of (?:(?:the|its|their|total|net|[\w-]+'s) )?"
                       r"(?:[\w-]+ ){0,2}(?:revenue|revenues|sales|customers?|demand|capex|spend|market|units|shipments|volume|"
                       r"bookings|backlog|orders|mix|purchases|receivables|business)\b)|"
                       r"\b(?:customers?|clients?|buyers?) (?:at|of|with|making up|accounting for) (?:about |roughly |~)?\d+(?:\.\d+)?\s?%", re.I)
# a source beside it: a link, a src id, a named filing or transcript, or Kilian's own card pick (RULES 12)
SRC_NEAR = re.compile(r"https?://|\]\([^)\s]+\)|\bsrcs?\.?\s*#?\d|\bsource_ids?\b|\b(?:10-[QK]|8-K|20-F|6-K|S-1|10-K405|DEF ?14A|"
                      r"proxy|annual report|transcript|press release|investor (?:day|deck|presentation))\b|"
                      r"\bKilian(?:'s)? (?:[\w-]+ ){0,3}(?:card|pick|decision)\b", re.I)
SRC_LINK = re.compile(r"https?://|\]\([^)\s]+\)|\bsrcs?\.?\s*#?\d|\bsource_ids?\b", re.I)
SWEPT = re.compile(r"\bswe(?:ep|pt|eping)\b|\bsensitivity\b|\bacross (?:the |a )?range\b|\bgrid of\b", re.I)
SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z*\"“(\[])|\n+")


def unsourced_reading(msg, inp=None, valuation=True):
    """RULES 50, unsourced readings (Kilian 2026-12-14, CRDO). In a valuation card's context message and the card's question, reason and options, each
    sentence that (1) rests on a reading or assumption ("read as", "treated as", "by convention", "assumed") with no link or src id
    and no sweep in the same sentence, or (2) gives a customer / revenue share as a percentage ("12% each", "30% of revenue") with no
    source beside it (link, src id, named filing or transcript), is refused. A named filing sources the figure but not a reading of
    it: an inference from a filing ("the two 12% customers in the 10-Q, read as Big-4") still needs its own link."""
    if not valuation: return []
    card = '\n'.join([str((inp or {}).get(k, '')) for k in ('question', 'reason')] +
                     [f"{o.get('label', '')}: {o.get('consequence', '')}" for o in (inp or {}).get('options') or [] if isinstance(o, dict)])
    P = []
    for s in SENT.split((msg or '') + '\n' + card):
        s = s.strip()
        if not s: continue
        for m in CONV.finditer(s):
            if CONV_NEG.search(s[:m.start()]) or SRC_LINK.search(s) or SWEPT.search(s): continue
            P.append(f'"{m.group(0)}" rests the card on an unsourced reading or assumption ({s[:160]}): source it (a link or src id in '
                     'the same sentence), sweep it and size each value, or drop it; a filing that does not name it does not source it (RULES 50, no override)')
            break
        for m in SHARE_PCT.finditer(s):
            if SRC_NEAR.search(s): continue
            P.append(f'"{m.group(0)}" is a share with no source beside it ({s[:160]}): name the filing or give the link or src id in the '
                     'same sentence (RULES 50, no override)')
            break
    return list(dict.fromkeys(P))


def relative_date(msg, inp=None):
    """RULES 47 (Kilian 2026-12-10, INTC: Oregon Intel 3 'in the second half of next year' said 2026-10-29, booked Q3 FY2028; "don't
    let any more mistakes of this type get past the citation gate"): every quoted relative time phrase in the context message and the
    card is resolved on the day it was said, written beside the quote and placed there. valuation/relative_dates.py text_problems(),
    on the fiscal calendar of the covered ticker the text names."""
    try:
        ed = os.environ.get('ESTIMATE_CHECK_DIR', '/mnt/project-files/valuation')
        if ed not in sys.path: sys.path.insert(0, ed)
        import relative_dates
    except Exception: return []
    text = '\n'.join([msg or ''] + [str((inp or {}).get(k, '')) for k in ('question', 'reason')] +
                     [f"{o.get('label', '')}: {o.get('consequence', '')}" for o in (inp or {}).get('options') or [] if isinstance(o, dict)])
    sym = None
    try:
        runs = os.path.join(ed, 'runs'); have = {n for d in sorted(os.listdir(runs))[-20:] if d[:2] == '20' for n in os.listdir(os.path.join(runs, d))}
        sym = next((t for t in re.findall(r'\b[A-Z]{1,5}\b', text) if t in have), None)
    except Exception: pass
    try: return list(dict.fromkeys(relative_dates.text_problems(text, sym)))
    except Exception: return []


def zero_move_card(msg, labels, inp=None, valuation=True):
    """RULES 51 (Kilian 2026-12-10): (1) META Meta One card, every option 0.00%: "build a check if something doesn't move the target at
    all so you can either check if something is wrong ... or decide it yourself as a small item"; (2) T card "Keep company-wide 500k" on
    a consumer-only row: "please stop giving me options that are flatly wrong"; (3) DY card 1: "if you bring me a card with a figure
    (revenue, margin, ebit, etc.), you must tell me explicitly the quantity each option you provide corresponds to". Reads each option's
    line on the card (then its section of the context message) with valuation/zero_move.py."""
    try:
        ed = os.environ.get('ESTIMATE_CHECK_DIR', '/mnt/project-files/valuation')
        if ed not in sys.path: sys.path.insert(0, ed)
        import zero_move as Z
    except Exception: return []
    if hasattr(Z, 'hook_problems'):  # the live copy (CRDO card 2, 2026-12-10): a fix there reaches threads whose plugin is older
        try: return Z.hook_problems(msg, labels, inp, valuation, _label_re)
        except Exception: pass
    return []

# ---------- transcript ----------

def _entries(path):
    try:
        for line in open(path, encoding='utf-8'):
            try: yield json.loads(line)
            except ValueError: continue
    except OSError:
        return


def _blocks(e):
    c = (e.get('message') or {}).get('content')
    return c if isinstance(c, list) else []


def _why(cmd):
    m = re.search(r'--why[ =](["\'])(.+?)\1', cmd, re.S)
    return m.group(2) if m else ''


def scan(path):
    """Since the last card that went out: the last context message text and whether an allow-next ran (and its why)."""
    uses, results = [], {}
    for e in _entries(path):
        for b in _blocks(e):
            if b.get('type') == 'tool_use':
                uses.append(b)
            elif b.get('type') == 'tool_result':
                results[b.get('tool_use_id')] = b
    ok = lambda u: u.get('id') in results and not results[u['id']].get('is_error')
    # the card being checked has no result yet; earlier cards count only if they went out
    last_card = max((k for k, u in enumerate(uses) if u.get('name') == CARD_TOOL and ok(u)), default=-1)
    msg, allow = None, None
    for u in uses[last_card + 1:]:
        n, inp = u.get('name'), u.get('input') or {}
        if n in MSG_TOOLS and (u.get('id') not in results or ok(u)) and inp.get('text'):
            msg = inp['text']
        elif n == 'Bash' and ALLOW_CMD.search(inp.get('command', '')) and ok(u):
            allow = _why(inp.get('command', ''))
    return os.environ.get('CARD_CONTEXT') or msg, allow   # set by card_pair.py: the context this card goes out with


def scan_shared(path):
    """No message since the last card: the last context message before it (several short cards may share one, Kilian
    2026-12-09) and the label sets of the cards that already went out on it -> (text, [frozenset(labels)]) or (None, [])."""
    uses, results = [], {}
    for e in _entries(path):
        for b in _blocks(e):
            if b.get('type') == 'tool_use': uses.append(b)
            elif b.get('type') == 'tool_result': results[b.get('tool_use_id')] = b
    ok = lambda u: u.get('id') in results and not results[u['id']].get('is_error')
    k = max((j for j, u in enumerate(uses) if u.get('name') in MSG_TOOLS and ok(u) and (u.get('input') or {}).get('text')), default=-1)
    if k < 0: return None, []
    used = [_labelset((u.get('input') or {}).get('options') or []) for u in uses[k + 1:] if u.get('name') == CARD_TOOL and ok(u)]
    return uses[k]['input']['text'], used


def _labelset(options):
    return frozenset(str(o.get('label', '')).strip().lower() for o in options if isinstance(o, dict))


def scan_gate(path):
    """Rounds this session touched, in order of last mention: [('run', DATE, SYM) | ('drv', SYM, quarterly)], and the
    why of an allow-ungated that ran since the last card that went out (None if none)."""
    uses, results = [], {}
    for e in _entries(path):
        for b in _blocks(e):
            if b.get('type') == 'tool_use': uses.append(b)
            elif b.get('type') == 'tool_result': results[b.get('tool_use_id')] = b
    ok = lambda u: u.get('id') in results and not results[u['id']].get('is_error')
    last_card = max((k for k, u in enumerate(uses) if u.get('name') == CARD_TOOL and ok(u)), default=-1)
    seen, allow = {}, None
    for k, u in enumerate(uses):
        if u.get('name') == CARD_TOOL: continue
        t = json.dumps(u.get('input') or {}).replace('\\/', '/')
        for m in ROUND_REF.finditer(t):
            key = ('run', m.group(1), m.group(2))
            if os.path.exists(f'{VAL}/runs/{key[1]}/{key[2]}/supervisor.json'):
                seen.pop(key, None); seen[key] = k
        for m in DRV_REF.finditer(t):
            key = ('drv', m.group(1), bool(m.group(2))) if m.group(1) else ('drv', m.group(4), m.group(3) == 'q')
            if os.path.isdir(f'{VAL}/driver_models/{key[1]}'):
                seen.pop(key, None); seen[key] = k
        if k > last_card and u.get('name') == 'Bash' and UNGATED_CMD.search((u.get('input') or {}).get('command', '')) and ok(u):
            allow = _why(u['input']['command'])
    return list(seen), allow


def _mt(p):
    try: return os.path.getmtime(p)
    except OSError: return None


def _load(p):
    try: return json.load(open(p))
    except (OSError, ValueError): return None


def gate_status(key):
    """(state, detail) for one round: state is 'clean', 'open' or 'failed'."""
    if key[0] == 'run':
        _, d, s = key
        rd = f'{VAL}/runs/{d}/{s}'; gd = f'{rd}/gate'; name = f'runs/{d}/{s}'
        a, ta = _load(f'{rd}/citation_audit.json'), _mt(f'{rd}/citation_audit.json')
        merged, tm, tc = _load(f'{gd}/merged.json'), _mt(f'{gd}/merged.json'), _mt(f'{gd}/checklist.json')
        if a and a.get('clean') is True and not a.get('open_failures') and all(t is None or ta >= t for t in (tm, tc)):
            return 'clean', f'{name}: citation_audit.json clean ({a.get("checked")} checked)'
        # the gate-round cap (gate_rounds.py) (Kilian 2026-11-18): after gate round 2, unsupported / trend_only / back_solved rows are must-card items
        # (gate/must_card.json). They are the blockers, so a card for them goes out now instead of waiting for a clean gate.
        mc = _load(f'{gd}/must_card.json'); MUST = ('unsupported', 'trend_only', 'back_solved')
        if mc and mc.get('items') and merged is not None and (tc is None or tm >= tc):
            if a and ta and (tm is None or ta >= tm): left = [f for f in (a.get('open_failures') or []) if f.get('status') != 'accepted_by_kilian']
            else: left = merged.get('failures') or []
            if left and all(f.get('result') in MUST for f in left):
                return 'clean', f'{name}: only must-card rows open ({len(left)}, gate round {mc.get("round")}; the gate-round cap (gate_rounds.py)): card them now'
        # 2026-12-03 (AMZN 12-02: after round 3 the open rows were a back-solved guide use, a report date only Kilian could state and
        # an engine finding fixed in code; each could close only on his answer, and no card could go out while they were open): from
        # gate round 2 on, once the fix pass has run (citation_audit.json written after the merge), a round whose every open row is a
        # must-card row or is named by one of the set's own cards (judgment_calls_for_kilian gate_rN_row / gate_row) counts as clean
        # for cards. Those cards are the only route left; any open row no card names still refuses.
        if a and ta and (tm is None or ta >= tm) and (tc is None or (tm or 0) >= tc) and _gate_round(rd) >= 2:
            left = [f for f in (a.get('open_failures') or []) if f.get('status') != 'accepted_by_kilian']
            rows = _card_rows(_load(f'{rd}/supervisor.json') or {})
            if left and all(f.get('result') in MUST or any(_row_match(r, f) for r in rows) for f in left):
                return 'clean', (f'{name}: every open row ({len(left)}, gate round {_gate_round(rd)}) is a must-card row or is named by '
                                 f'one of the set\'s cards: card them now')
        if a and ta and (a.get('clean') is False or a.get('open_failures')) and (tm is None or ta >= tm):
            n_ = len(a.get("open_failures") or a.get("failures") or [])
            return 'failed', (f'{name}: citation_audit.json not clean ({n_} open failures)' + (
                '; from gate round 2 on, a row only Kilian can close goes on a card: add one to judgment_calls_for_kilian with '
                'gate_rN_row = the row\'s item text, and the card can go out' if _gate_round(rd) >= 2 else ''))
        if merged is not None and (ta is None or tm > ta):
            nf = len(merged.get('failures') or [])
            if nf: return 'failed', (f'{name}: gate merged with {nf} failures and no clean citation_audit.json since '
                                     f'(fix agent on gate/brief_fix.md, then a clean citation_audit.json)')
            return 'open', f'{name}: gate merged clean but citation_audit.json was not written'
        if tc is not None:
            return 'open', f'{name}: gate is running (gate/checklist.json prepared, not merged yet)'
        return 'open', f'{name}: no citation gate has run on this round'
    _, s, q = key
    base = f'{VAL}/driver_models/{s}' + ('/quarterly' if q else ''); name = base.split('valuation/')[-1]
    g, tg, ts = _load(f'{base}/gate.json'), _mt(f'{base}/gate.json'), _mt(f'{base}/set.json')
    if ts is None and g is None:
        return 'clean', f'{name}: no set.json (nothing to gate)'
    if g is None:
        return 'open', f'{name}: set.json has no gate.json (driver-set gate not run)'
    if ts is not None and ts > tg:
        return 'open', f'{name}: set.json changed after gate.json (re-run the driver-set gate)'
    if g.get('clean') is not True:
        return 'failed', f'{name}: gate.json clean={g.get("clean")}, open: {"; ".join(map(str, g.get("open") or []))[:300]}'
    return 'clean', f'{name}: gate.json clean'


def _gate_round(rd):
    """Gate rounds logged for a round folder (update.json gate_rounds), or the round in gate/must_card.json."""
    u = _load(f'{rd}/update.json') or {}; mc = _load(f'{rd}/gate/must_card.json') or {}
    return max(len(u.get('gate_rounds') or []), int(mc.get('round') or 0))


def _norm(t): return re.sub(r'[^a-z0-9.%$]+', ' ', str(t or '').lower()).strip()


def _row_match(row, f):
    """A card's gate row names this open gate row (same test as small_flag._row_match)."""
    a, b = _norm(row), _norm(f.get('item'))
    if not a or not b: return False
    return a == b or a in b or b in a or a == _norm(f"{f.get('item')} = {f.get('value')}")


def _card_rows(S):
    """Gate rows the set's open cards are about: judgment_calls_for_kilian[].gate_rN_row / gate_row."""
    out = []
    for c in S.get('judgment_calls_for_kilian') or []:
        if not isinstance(c, dict) or str(c.get('status') or '').lower().startswith(('decided', 'withdrawn')): continue
        out += [v for k, v in c.items() if (re.fullmatch(r'gate_r\d+_row', str(k)) or k == 'gate_row') and isinstance(v, str) and v.strip()]
    return out


SYM_DATE = re.compile(r'\b(' + SYM + r')[ \t]+(?:update[ \t]+)?(?:round[ \t]+)?(?:(?:dated|of|from|on)[ \t]+)?(20\d\d-\d\d-\d\d)\b')


def named_rounds(text):
    """Rounds the card or its context message names outright (runs/DATE/SYM, "DATE SYM", "SYM round DATE",
    driver_models/SYM[/quarterly]) that exist on disk -> [key]."""
    out = []
    def add(k):
        if k not in out: out.append(k)
    for m in ROUND_REF.finditer(text):
        if os.path.exists(f'{VAL}/runs/{m.group(1)}/{m.group(2)}/supervisor.json'): add(('run', m.group(1), m.group(2)))
    for m in SYM_DATE.finditer(text):
        if os.path.exists(f'{VAL}/runs/{m.group(2)}/{m.group(1)}/supervisor.json'): add(('run', m.group(2), m.group(1)))
    for m in DRV_REF.finditer(text):
        k = ('drv', m.group(1), bool(m.group(2))) if m.group(1) else ('drv', m.group(4), m.group(3) == 'q')
        if os.path.isdir(f'{VAL}/driver_models/{k[1]}'): add(k)
    return out


def _sym(k):
    return k[2] if k[0] == 'run' else k[1]


def _built(k):
    """When a round was last built: update.json / supervisor.json of a run, set.json of a driver set (None if absent)."""
    if k[0] == 'run':
        ts = [_mt(f'{VAL}/runs/{k[1]}/{k[2]}/{f}') for f in ('update.json', 'supervisor.json')]
    else:
        ts = [_mt(f'{VAL}/driver_models/{k[1]}' + ('/quarterly' if k[2] else '') + '/set.json')]
    ts = [t for t in ts if t is not None]
    return max(ts) if ts else None


def gate_problems(rounds, text, valuation):
    """Rounds the card is about whose gate is not clean -> list of details ([] = fine).
    2026-12-02 (CRDO xAI cards refused because the session had listed the old October driver_models/CRDO folder, which
    has no gate.json): the card checks only the round it is about. Per symbol the card or its context message names:
    the newest research round among those the session touched and those the text names outright; a driver set only when
    the text names it or it was built after that research round (an older driver set is not the work being carded).
    A genuinely ungated round the card is about is still refused."""
    explicit = named_rounds(text)
    syms = {_sym(k) for k in rounds}
    named = {s for s in syms if re.search(r'(?<![A-Za-z0-9])' + re.escape(s) + r'(?![A-Za-z0-9])', text)}
    pick = [k for k in rounds if _sym(k) in named]
    if not pick and not explicit and valuation and rounds:
        ls = _sym(rounds[-1])
        pick = [k for k in rounds if _sym(k) == ls]
    newest = {}
    for k in pick + explicit:  # one research round per symbol: the newest
        if k[0] == 'run' and k[1] >= newest.get(k[2], ('run', '', ''))[1]: newest[k[2]] = k
    drv = [k for k in explicit if k[0] == 'drv']
    for k in pick:
        if k[0] != 'drv' or k in drv: continue
        r = newest.get(k[1]); tr, td = (_built(r) if r else None), _built(k)
        if r is None or tr is None or (td is not None and td > tr): drv.append(k)
    return [d for st, d in map(gate_status, list(newest.values()) + drv) if st != 'clean']


CLOSE_TOOL = 'mcp__hearthbot__close_decision'
CMSG = re.compile(r'cmsg_[A-Za-z0-9]{10,}')


def _card_key(inp):
    return (str(inp.get('question', '')).strip(),
            tuple(str(o.get('label', '')).strip() for o in inp.get('options') or [] if isinstance(o, dict)))


def is_repost(path, inp):
    """True when this card repeats (same question and labels) a card that already went out and whose old copy was
    withdrawn with close_decision (no `chose`). Kilian 11-19 (rule 5): never close and reopen cards, so such a re-post
    is refused (it was allowed 11-18 for the old open_cards_stop.py re-post instruction)."""
    uses, results = [], {}
    for e in _entries(path):
        for b in _blocks(e):
            if b.get('type') == 'tool_use': uses.append(b)
            elif b.get('type') == 'tool_result': results[b.get('tool_use_id')] = b
    ok = lambda u: u.get('id') in results and not results[u['id']].get('is_error')
    key, ids, withdrawn, olds = _card_key(inp), set(), set(), {}
    for u in uses:
        i = u.get('input') or {}
        if u.get('name') == CARD_TOOL and ok(u) and _card_key(i) == key:
            c = results[u['id']].get('content')
            for m in CMSG.findall(c if isinstance(c, str) else json.dumps(c)): ids.add(m); olds[m] = i
        elif u.get('name') == CLOSE_TOOL and ok(u) and i.get('chose') is None and i.get('message_id'):
            withdrawn.add(i['message_id'])
    hit = ids & withdrawn
    if hit and all(rules51_fix(olds[m], inp) for m in hit):
        return False  # RULES 51 correction (DY card 1, 2026-12-10): the withdrawn copy failed RULES 51 on its own card text, this one fixes it
    return bool(hit)


def rules51_fix(old, new):
    """True when the withdrawn card `old` fails RULES 51 on its own card text (option quantities, a flatly wrong option, management's
    figure) and `new`, the same question and labels, fails none of those: the re-post only adds what RULES 51 requires."""
    try:
        ed = os.environ.get('ESTIMATE_CHECK_DIR', '/mnt/project-files/valuation')
        if ed not in sys.path: sys.path.insert(0, ed)
        import zero_move as Z
        labs = lambda x: [str(o.get('label', '')) for o in x.get('options') or [] if isinstance(o, dict)]
        P = lambda x: [p for p in Z.hook_problems('', labs(x), x, valuation=False, label_re=_label_re)]
        return bool(P(old)) and not P(new)
    except Exception:
        return False


# ---------- cloud threads: no transcript on disk ----------

def _stable(name):
    import session_log
    return session_log.stable(name)


def transcript(ev):
    """The session transcript when it is on disk and not empty, else session_log.py's stand-in for it."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import session_log
    return session_log.transcript(ev)


def deny(reason):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                             'permissionDecisionReason': reason}}))


# A card's context message posts once (Kilian 2026-12-14: "why did you repost the information 3 times before you got cards"):
# threads posted the context, card_check then refused the card for the message's form, and the context went out again. Now
# `draft` records the exact text it passed, and a post_message / edit_message whose text is a card context (two or more option
# sections "**Label**: ...") is refused unless that exact text passed `draft` first. No override: run draft, fix, then post.
DRAFTS = os.environ.get('CARD_CHECK_DRAFTS', os.path.expanduser('~/.claude/thread-guard-card-drafts.json'))
CTX_SECTION = re.compile(r'^\s*\*\*([^*\n]{1,60})\*\*\s*:', re.M)
POST_TOOLS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message')


def recommends(labels, card_text, msg):
    """A card that asks Kilian to choose on a valuation or on a covered name: it owes each option's research target (RULES 65)
    and the full case behind its recommendation (RULES 53, rec_guard.py). No kind of card is excused by its words: one that asks for
    no such choice (a commit, which thread does a job) says "no model or trade change" on every option, and that settles both."""
    if is_valuation(card_text + ' ' + (msg or '')): return True
    import target_label_check as TL
    return bool(TL.names_in(card_text, TL.NAMES))


def refused_options(inp, msg):
    """RULES 51 (h): an option the project itself refuses once picked, read from the model set by valuation/option_check.py."""
    if not os.path.exists(os.path.join(VAL, 'option_check.py')): return []  # no project folder here, so no model a pick could change
    import target_label_check as TL
    if VAL not in sys.path: sys.path.append(VAL)
    try: import option_check
    except Exception as e: return [f'[not-compared] valuation/option_check.py could not be loaded ({type(e).__name__}: {" ".join(str(e).split())})\n    Repair it, then send the card.']
    return option_check.check(inp, msg, TL)


def target_missing(inp, msg, valuation):
    """RULES 65 (Kilian 2026-12-21 "i need the blended research target impact quoted for each option always"): on a valuation card
    about a covered name every option's own card line gives the research target (12m) it leads to and its % change, or says "no
    model change"; options on a round's figure come with the live one. Read by target_label_check.py, which owns the labels."""
    if not valuation: return []
    try:
        import target_label_check as TL
        L = TL.live()  # the same live figures target_label_check holds the card to
        if not L and TL.names_in(TL.plain(inp) + ' ' + (msg or ''), TL.NAMES):  # nothing to measure an option from: not a pass
            left = [o for o in TL.option_texts(CARD_TOOL, inp) if not TL.NO_MODEL_CHANGE.search(o)]
            return [f'[not-compared] the live research targets could not be read, so the options can\'t be checked against them.\n    Restore the '
                    f'read of {TL.VAL}/runs, then send the card'] if left else []
        whole = TL._clean(TL.plain(inp) + '\n' + (msg or ''))
        P = [f'[target:{l}] option "{l}": its card line gives no research target (12m) with its % change.\n    Write "{TL.FORM}" (unchanged: "research '
             'target (12m) stays $X, 0.00%"; a round that is not live: "round research target (12m) $X (+Y%)"). A pick that changes no '
             'model, a share trade included, says "no model change"' for l in TL.option_missing(inp, whole, L)]
        miss = TL.round_without_live(TL.option_texts(CARD_TOOL, inp), whole, L)
        P += [f'WRONG FIGURE: {x}' for x in TL.option_problems(TL.option_texts(CARD_TOOL, inp), whole, L)]  # the name may stand only in the context message
        return P + ([f'WRONG FIGURE: the options use a round research target (12m) and neither the card nor its context gives the live one ({miss})'] if miss else [])
    except Exception as e:  # a failed read is not a pass (Kilian: "for each option always")
        return [f'[not-compared] the options could not be checked against the live research target ({type(e).__name__}: {" ".join(str(e).split())}).\n    Fix the read, then send the card']


def _draft_key(text):
    import hashlib
    return hashlib.sha256(re.sub(r'\s+', ' ', text or '').strip().encode('utf-8')).hexdigest()


def _drafts():
    try: return json.load(open(DRAFTS))
    except (OSError, ValueError): return []


def record_draft(text):
    d = [k for k in _drafts() if k != _draft_key(text)][-199:] + [_draft_key(text)]
    os.makedirs(os.path.dirname(DRAFTS) or '.', exist_ok=True)
    json.dump(d, open(DRAFTS, 'w'))


def context_problem(text):
    """Refusal text when `text` is a card context message that has not passed `draft` as is, else None."""
    labels = CTX_SECTION.findall(text or '')
    if len(labels) < 2 or _draft_key(text) in _drafts(): return None
    return ('CARD CONTEXT NOT CHECKED (Kilian 2026-12-14: "why did you repost the information 3 times before you got cards"). '
            'This message is a card\'s context (option sections ' + ', '.join(f'"{l.strip()}"' for l in labels) + '). Check it '
            'BEFORE posting, so it goes out once: write the exact text to a file, run python3 ' + os.path.abspath(__file__) +
            ' draft MSG.md ' + ' '.join(f'"{l.strip()}"' for l in labels) + ', fix what it reports, then post that exact text.')


def hook():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    if ev.get('tool_name') in POST_TOOLS:
        why = context_problem(str((ev.get('tool_input') or {}).get('text') or ''))
        if why: deny(why)
        return
    if ev.get('tool_name') != CARD_TOOL: return
    inp = ev.get('tool_input') or {}
    path = transcript(ev)
    labels = [str(o.get('label', '')) for o in inp.get('options') or [] if isinstance(o, dict)]
    card_text = ' '.join([str(inp.get('question', '')), str(inp.get('reason', ''))] + labels +
                         [str(o.get('consequence', '')) for o in inp.get('options') or [] if isinstance(o, dict)])
    msg, allow = scan(path)
    # RULES 65 and the option check stop the card (run.py BINDING_MARKS); every other refusal here reaches the session as a note. These two are
    # read first and together, so that one never hides the other's wrong figure (2026-12-24). card_pair.py sorts their lines.
    seen = msg if msg is not None else (scan_shared(path)[0] or '')
    TM = target_missing(inp, seen, recommends(labels, card_text, seen))
    OP = refused_options(inp, seen)
    if TM or OP:
        deny('\n'.join((['CARD REFUSED (RULES 65, Kilian 2026-12-21: "i need the blended research target impact quoted for each option '
             'always"; "THE RESEARCH TARGET IS THE BLENDED VALUE"):\n- ' + '\n- '.join(TM)] if TM else []) +
             (['CARD REFUSED (OPTION CHECK, RULES 51: no option may be one the project refuses once Kilian picks it, and a live figure '
             'that already fails is told on the card):\n- ' + '\n- '.join(OP)] if OP else [])))
        return
    if is_repost(path, inp):
        deny('CARD REFUSED (project rule 5, Kilian 11-19: "why are you closing and reopening every card" ... "if '
             'there are multiple cards just wait until i respond to all of them"). This card repeats one you withdrew. '
             'Do not re-post cards: leave the set as first posted and wait until Kilian has answered all of them.')
        return
    _kind = lambda x: is_valuation(x) and not step_card(labels, x)  # approval card on a blocked step: process form
    rounds, ungated = scan_gate(path)
    if msg is None:  # several short cards may share one context message (Kilian 2026-12-09); gate and RULES 46 read it too
        shared, used = scan_shared(path)
        if shared is not None and _labelset(inp.get('options') or []) not in used and \
                not problems(shared, labels, valuation=_kind(card_text + ' ' + shared)):
            msg = shared
    G = [] if ungated is not None and len(ungated.strip()) >= 20 else \
        gate_problems(rounds, card_text + ' ' + (msg or ''), _kind(card_text + ' ' + (msg or '')))
    gate_txt = ('' if not G else
                'CARD REFUSED (project rule, Kilian 11-15: no card while its round\'s citation gate is open or flagged). '
                'Not clean:\n- ' + '\n- '.join(G) + '\nFix: wait for the gate, run the fix agent until citation_audit.json '
                '(or driver_models gate.json) is clean, re-check the card\'s numbers and options against the fixed set, '
                'then post the context message and the card. Only for a card no gate covers (e.g. a driver-set approval '
                'before the build): python3 ' + _stable('card_check.py') + ' allow-ungated --why "<what the card is, why no gate>"\n')
    NE = no_estimate(msg, labels, inp)  # RULES 46: no override, so it is checked before allow-next
    if NE:
        deny(gate_txt + 'CARD REFUSED (RULES 46, Kilian 2026-12-09 "you should be estimating ... this is the llm forecasting part"):\n- '
             + '\n- '.join(NE) + '\nFix: estimate the item (deals and schedules, filed history, peers, management statements, outside '
             'forecasts), size the option with judgment_check.py, then post the context message and the card again.')
        return
    RS = round_share(msg, labels, inp)  # RULES 50: no override, so it is checked before allow-next
    if RS:
        deny(gate_txt + 'CARD REFUSED (RULES 50, Kilian 2026-12-10 NVDA "Half of TPU growth off ACIE" on an assumed 50%):\n- '
             + '\n- '.join(RS) + '\nFix: replace the picked share with one a source gives (cited beside it), a fit on several periods, '
             'or a sweep of its range with each value sized (judgment_check.py), then post the context message and the card again.')
        return
    UR = unsourced_reading(msg, inp, _kind(card_text + ' ' + (msg or '')))  # RULES 50: no override, so it is checked before allow-next
    if UR:
        deny(gate_txt + 'CARD REFUSED (RULES 50, Kilian 2026-12-14 CRDO: two unnamed 12% customers in the 10-Q "read as Big-4" with no '
             'source; "do you have good reason to believe this is the case?"):\n- ' + '\n- '.join(UR) + '\nFix: before building, ask '
             'whether each reading is actually sourced; a filing will not name what it does not disclose, so find the outside source '
             '(link it in the same sentence), or sweep the reading and size each value, then post the context message and the card again.')
        return
    ZM = zero_move_card(msg, labels, inp, _kind(card_text + ' ' + (msg or '')))  # RULES 51: no override, so it is checked before allow-next
    zm_txt = ('Also RULES 51:\n- ' + '\n- '.join(ZM) + '\n') if ZM else ''
    if ZM and msg is not None:
        deny(gate_txt + 'CARD REFUSED (RULES 51, Kilian 2026-12-10: zero-move cards, flatly wrong options, options without their quantity):\n- '
             + '\n- '.join(ZM) + '\nFix: trace a zero-move card through the model path and fix it or decide it yourself; convert or drop a '
             'wrong option (one valid option left: book it, no card); give each option the level of the figure it books. Then post the '
             'context message and the card again. No override.')
        return
    RD = relative_date(msg, inp)  # RULES 47: no override, so it is checked before allow-next
    if RD:
        deny(gate_txt + 'CARD REFUSED (RULES 47, Kilian 2026-12-10 INTC: Oct-2026 "second half of next year" = H2 2027, booked Q3 FY2028):\n- '
             + '\n- '.join(RD) + '\nFix: after each quoted relative phrase write when it was said and the absolute period it means on the '
             "company's fiscal calendar, e.g. 'in the second half of next year' (said 2026-10-29: H2 2027), place the option's event in "
             'that period (later only by a lag the sentence states), then post the context message and the card again.')
        return
    head = ('CARD REFUSED (project rule, Kilian 11-10/11-13: every card comes with its reasoning laid out). ')
    how = ('\nFix: write the message that goes out right before the card (card_pair.py pair checks and audits the two together), with brief context on what the item '
           'is, then one line per option starting with the option label, giving the logic behind it and, for a valuation '
           'card, the research target (12m) it leads to with its % change and "Pick if: <the catalyst or evidence that makes it the '
           'rational pick over the others>"; a quoted vague source phrase is followed by what it means (a short source '
           'link is fine). Several cards may share one '
           'message. '
           'Check a draft with: python3 ' + _stable('card_check.py') + ' draft MSG.md "' + '" "'.join(labels) + '"')
    if msg is None:
        deny(gate_txt + head + 'No context message was posted since the last card (an earlier card\'s message counts '
             'only when it has a section for each option of this card).' + how + ('\n' + zm_txt if zm_txt else ''))
        return
    P = problems(msg, labels, valuation=_kind(card_text + ' ' + msg))
    if P:
        deny(gate_txt + head + 'The last message posted has these problems:\n- ' + '\n- '.join(P) + how)
    elif gate_txt:
        deny(gate_txt)


# ---------- CLI ----------

def allow_next(why, rule='card-reasoning'):
    if len(why.strip()) < 20:
        sys.exit('REFUSED: --why must say ' + ('what Kilian asked for and when' if rule == 'card-reasoning' else
                                              'what the card is and why no citation gate covers it') + ' (20+ chars).')
    if rule == 'card-reasoning':
        # Removed 2026-12-17: the bare-card pass rested on "Kilian asked", and no server check can prove that on a card (cards
        # carry no attached messages), while a session could forge anything it holds (Kilian "fix"). The override log shows it
        # was never used. A card he asks for is posted with its normal context message.
        sys.exit('REFUSED: the bare-card pass is gone. Post the card with its context message (card_check.py draft MSG.md '
                 'LABELS first); a card Kilian asked for passes the reasoning check like any other.')
    row = dict(utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), rule=rule, why=why,
               session=os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID', ''))
    try:
        import override_log; override_log.append(LOG, row)
    except OSError as e:
        sys.exit(f'REFUSED: could not log the override to {LOG} ({e}).')
    print('Logged. The next decision card in this session goes through without the ' +
          ('reasoning check' if rule == 'card-reasoning' else 'citation-gate check') + '; the one after is checked again.')


def draft_problems(txt, labels, valuation=None):
    """Every check the card hook runs on a context message, for `draft` (Kilian 2026-12-14 CRDO card: the context went out three
    times because draft ran only the form check; the management-figure fit and option levels (RULES 51), the source link and
    Pick if, RULES 46 / 47 / 50 and the recommendation's evidence (RULES 53) refused it after posting)."""
    kind = (is_valuation(txt) and not step_card(labels, txt)) if valuation is None else valuation
    inp = dict(question='', reason='', options=[dict(label=l, consequence='') for l in labels])
    P = problems(txt, labels, valuation=kind)
    P += no_estimate(txt, labels, inp) + round_share(txt, labels, inp) + unsourced_reading(txt, inp, kind) + zero_move_card(txt, labels, inp, kind) + relative_date(txt, inp)
    try:
        import rec_guard as RG; R = RG._R()
        for s in R.rec_sentences(txt):
            P += [f'"{x}": a recommendation rests on the evidence and the sizing, never on an earlier pick or on deferring to one' for x in R.prior_pick(s)]
    except Exception: pass
    return list(dict.fromkeys(P))


def main(a):
    if not a:
        return hook()
    if a[0] == 'allow-next':
        why = a[a.index('--why') + 1] if '--why' in a and a.index('--why') + 1 < len(a) else ''
        return allow_next(why)
    if a[0] == 'allow-ungated':
        why = a[a.index('--why') + 1] if '--why' in a and a.index('--why') + 1 < len(a) else ''
        return allow_next(why, 'card-gate')
    if a[0] == 'gate-status' and len(a) >= 3:
        key = ('drv', a[2].upper(), len(a) > 3 and a[3] == 'quarterly') if a[1] == 'drv' else ('run', a[1], a[2].upper())
        st, d = gate_status(key); print(st.upper() + ': ' + d); sys.exit(0 if st == 'clean' else 1)
    if a[0] == 'draft' and len(a) >= 3:
        val = '--valuation' in a
        labels = [x for x in a[2:] if x != '--valuation']
        txt = open(a[1], encoding='utf-8').read(); P = draft_problems(txt, labels, True if val else None)
        if not P: record_draft(txt)  # the context message may now post, once, as this exact text
        print('OK: the card can go out after this message. On a covered name each option\'s card line gives "research target (12m) would be '
              '$X (+Y%)" or says "no model change".' if not P else 'PROBLEMS:\n- ' + '\n- '.join(P))
        sys.exit(1 if P else 0)
    sys.exit(__doc__)


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import session_log   # 12-18: a glob matching two synced copies passes the other copy's path first
    main(session_log.cli_args(sys.argv[1:], 'card_check.py'))
