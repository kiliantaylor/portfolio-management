"""Round shares and one-point ratios need a source (RULES 50). Kilian 2026-12-10, NVDA TPU-vs-ACIE card: the thread recommended
"Half of TPU growth off ACIE" on a 50% it had assumed, then switched to "Quarter of TPU growth off ACIE" on no better source ->
"this can't happen it can't take me having to ask a simple question for you to realize your own errors like this".
The same round's audit found three more: gm FY29 "memory relief +1.5 pt = half of the 3.0 pt memory step", taxes payable "held at"
the 0.485 ratio of one quarter (Q3 FY2027), and edge_rev's RTX Spark step "taken at the size of Q3's gain" that the CFO credits
to other products.

An estimate's key parameter is never a round share picked by hand nor a ratio lifted from a single period. It is sourced (the
share itself, in the same text, with a src id or URL), fitted on several periods, or swept over its range with the result shown.

What this script refuses:
  round-share     "half of X", "a quarter of X", "a third / two-thirds / three-quarters of X", "50% / 25% / 75% / 33% of X",
                  "0.5 / 0.25 / 0.75 of X", "x 0.5", "a 50% share / split", "50/50", "split evenly", and option labels such as
                  "Half of TPU growth off ACIE" / "Quarter of TPU growth off ACIE"
                  ... unless the same text sources that share: a clause holding the same share value with a src id or URL, the
                  share inside a quoted source phrase, or a sweep / sensitivity of the share in the same text.
                  Time and unit uses are skipped: first / second / back half, "half the year reported", "half a cent", "a
                  quarter of FY2027", "half now, half after" (tranches).
  one-point-ratio a ratio, share, scale or step held / applied / taken at the value of one period ("held at that ratio" with a
                  one-quarter basis, "taken at the size of Q3's gain", "Q3 FY2027 alone") with no fit, average or sweep over
                  more periods in the same text.
  Negated wording ("rather than half of", "not at Q3's ratio"), quoted text and a derivation's history after "BEFORE:" are skipped.

Where it runs (no override: source the share, fit it on more periods or sweep it; never reword around it):
  model text      forecast_lint.lint() -> name_update.py gate / finish refuse, run_digest.py gate-merge, rules_check.py buys.
  alternatives and cards  judgment_check.check() (gate, finish).
  posted cards    thread-guard card_check.py hook (the decision card and its context message) via text_problems().
  nightly         routines/nightly_audit.py: every current set swept (all_()); a hit is a morning-audit FAIL.

    python3 share_check.py round D SYM     problems for runs/D/SYM/supervisor.json; exit 1 if any
    python3 share_check.py all [D]         every name's current set -> data/share_check.json and a summary; exit 1 if any
    python3 share_check.py text "..."      the check on one string"""
import functools, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
if HERE not in sys.path: sys.path.insert(0, HERE)
import estimate_check as E

SINCE = '2026-12-10'
WHY = ('a round share or a one-period ratio is a number picked, not a forecast: source the share itself (src id or URL in the same '
       'clause), fit it on several periods, or sweep its range and show the result (RULES 50, Kilian 2026-12-10)')

TIME = (r"(?:the |a |an |this |that |next |last |each |every |its |our |their )?(?:fiscal |calendar |financial |trading |reporting )?"
        r"(?:year|years|quarter|quarters|month|months|week|weeks|decade|period|cent|penny|point|pt|percentage point|day|days|session|"
        r"(?:FY\s?'?\d{0,4}|CY\s?'?\d{0,4}|H[12]|Q[1-4]|20\d\d)(?=\s*(?:[.,;:)\]]|$|and\b|to\b|through\b|or\b|is\b|was\b|were\b|are\b))|time|hour|the way|dozen|century|mile|life)\b")
ORD = r"(?:full|whole|entire|first|second|third|fourth|1st|2nd|3rd|4th|back|front|other|latter|later|earlier|bottom|top|upper|lower|next|last|this|each|every|prior|same|latest|current|that|the|fiscal|calendar|per|a single|one)"
PREV_ORD = re.compile(r"\b" + ORD + r"\s+$", re.I)  # "first half of", "the quarter of": a period, not a share
# "one quarter of the +30% a year path": the quarterly step of an annual rate, a time use (APP 2026-12-10)
# (value, pattern) - value groups matches that share a share
SHARE = [
    (0.5, re.compile(r"(?<![\w-])half\s+(?!(?:of\s+)?(?:" + TIME + r")|(?:now|later|after|at|then|before|on|in|rate|weight)\b|(?:a |one )?(?:year|period)(?:'s)? convention\b|(?:already|the year|a cent)\b)(?=[\w$(])", re.I)),
    (0.5, re.compile(r"(?<![\w.,-])(?:50\s*%|0?\.50?)\s+of\s+(?!" + TIME + r")", re.I)),
    (0.5, re.compile(r"(?<![\w.,])(?:[x×*]\s*0?\.5(?![\d.])|0?\.5\s*x\b)(?!\s*(?:the )?(?:FY|CY|fiscal|calendar|Jun|Dec|Mar|Sep))", re.I)),
    (0.5, re.compile(r"\b50\s*/\s*50\b|\b(?:split|shared|divided|allocated) (?:evenly|equally)\b|\beven split\b|\ba 50\s*%\s*(?:share|split|cut|take|capture|displacement)\b", re.I)),
    (0.25, re.compile(r"(?:(?<=^)|(?<=[\s(\"'“:]))(?:(?:a|one|one-)\s*)?quarter\s+of\s+(?!" + TIME + r"|(?:the|a|its|each|this|that|next|last) (?:year|fiscal|calendar|quarter)\b|(?:the |an? |its )?[+-]?\d+(?:\.\d+)?\s*%\s*(?:a|per|each) year\b|(?:the |an? |its )?(?:annual|yearly|annualized|y/y|year-on-year|a-year)\b)(?=[\w$(])", re.I)),
    (0.25, re.compile(r"(?<![\w.,-])(?:25\s*%|0?\.25)\s+of\s+(?!" + TIME + r")", re.I)),
    (0.75, re.compile(r"\bthree[- ]quarters\s+of\s+(?!" + TIME + r")|(?<![\w.,-])(?:75\s*%|0?\.75)\s+of\s+(?!" + TIME + r")", re.I)),
    (0.333, re.compile(r"\b(?:a|one|one-)\s*third\s+of\s+(?!" + TIME + r")|(?<![\w.,-])(?:33(?:\.3+)?\s*%|0?\.33+)\s+of\s+(?!" + TIME + r")", re.I)),
    (0.667, re.compile(r"\btwo[- ]thirds\s+of\s+(?!" + TIME + r")|(?<![\w.,-])(?:66\.?6*\s*%|67\s*%|0?\.66+7?|0?\.67)\s+of\s+(?!" + TIME + r")", re.I)),
]
SWEEP = re.compile(r"\bswe(?:ep|pt|eping)\b|\bsensitivity (?:of|to|across|over|run|table)\b|\b(?:tested|tried|ran|run) (?:at |across |over |with )?(?:shares?|ratios?|values?|each of)\b|\bacross (?:the |a )?range\b|\bgrid of\b", re.I)
FIT = re.compile(r"\b(?:fit(?:ted|s)? (?:on|over|to|across)|regress(?:ion|ed)?\b|averag(?:e|ed|ing) (?:of|over|across)|median (?:of|over|across)|mean (?:of|over|across)|\d+[- ]quarter (?:average|median|mean|fit|regression)|over (?:the last )?\d+ (?:quarters|years))", re.I)
CLAUSE = re.compile(r"[;:]|\s[-–—]\s|,?\s+\b(?:because|since|as|while|given|whereas|so|but)\b", re.I)
PASTN = re.compile(r"(?:\(|\b)(?:was|were|had been|previously|formerly|earlier|first pass|before)\s*:?\s*(?:\S+\s+){0,4}$|\b(?:took|booked|carried) $", re.I)  # history, not the path
NEG = re.compile(r"\b(?:never|not|no|rather than|instead of|don't|do not|isn't|aren't|nor|rejects?|rejected|drops?|dropped|replac(?:es|ed|ing))\b(?:\s+\S+){0,3}\s*$", re.I)
QUOTE = E.QUOTE
CITE = re.compile(E.CITE.pattern + r"|\b(?:owner|Kilian)(?:'s)? (?:card|pick|decision)\b|\bcard (?:pick|decision|\d{4}-\d\d-\d\d)\b|\bKilian(?:'s)? (?:[\w-]+ ){0,3}card\b|\bKilian(?:'s)? (?:\d{4}-\d\d-\d\d|\d\d?-\d\d)\b", re.I)  # a share Kilian chose on a card is his decision (RULES 12)
ONE = re.compile(r"\b(?:of|in|from|at|on|for) (?:the )?Q[1-4](?:\s?FY\s?'?\d{2,4})?(?!\s?[-–/]\s?Q)(?:'s)?\b(?! ?(?:-|–|and|to|through|through|\+))"
                 r"|\bQ[1-4](?:\s?FY\s?'?\d{2,4})?'s\b|\bQ[1-4](?:\s?FY\s?'?\d{2,4})? (?:alone|only)\b"
                 r"|\b(?:one|a single|the latest|the last|last|that) (?:quarter|data point|observation|print|period)(?:'s)?\b", re.I)
HELD = re.compile(r"\b(?:held|kept|carried|applied|taken|holds?|stays?|fixed|frozen|pegged|set|sized|put|scaled) (?:at|to|from|off|on) "
                  r"(?:that|this|the same|its|the|Q[1-4](?:\s?FY\s?'?\d{2,4})?'s) (?:ratio|share|rate|proportion|multiple|scale|size|level|pace|gain|step|jump|rise|beat|magnitude)\b", re.I)
ALONE = re.compile(r"\b(?:from|on|off) Q[1-4](?:\s?FY\s?'?\d{2,4})? (?:alone|only)\b|\bQ[1-4](?:\s?FY\s?'?\d{2,4})?(?:'s)? (?:ratio|share|gain|step) (?:held|applied|carried|kept)\b", re.I)
REJECT_AFTER = re.compile(r"^[^.;]{0,40}?(?::\s*)?(?:no (?:established )?trend|not (?:a trend|used|taken|held|carried)|rejected|is noise)", re.I)


def _blank(rx, s): return rx.sub(lambda m: ' ' * len(m.group(0)), s)


def _clauses(s):
    out, i = [], 0
    for m in CLAUSE.finditer(s):
        out.append((i, m.start())); i = m.end()
    out.append((i, len(s)))
    return out


def _shares(s):
    """[(value, start, end)] of round-share uses in s (quotes already blanked), negated uses skipped."""
    out = []
    for v, rx in SHARE:
        for m in rx.finditer(s):
            if NEG.search(s[:m.start()]) or PREV_ORD.search(s[:m.start()]) or PASTN.search(s[:m.start()]): continue
            out.append((v, m.start(), m.end()))
    return sorted(set(out), key=lambda x: x[1])


LOOSE = [(0.5, re.compile(r"(?<![\w.+-])(?:0?\.50?|50\s*%)(?![\d+])")), (0.25, re.compile(r"(?<![\w.+-])(?:0?\.25|25\s*%)(?![\d+])")),
         (0.75, re.compile(r"(?<![\w.+-])(?:0?\.75|75\s*%)(?![\d+])")), (0.333, re.compile(r"(?<![\w.+-])(?:0?\.33+|33\s*%)(?![\d+])")),
         (0.667, re.compile(r"(?<![\w.+-])(?:0?\.67|0?\.66+7?|67\s*%)(?![\d+])"))]  # a bare share value right beside its source
NEAR = 60


def _sourced_values(text):
    """share values that a clause of text sources: the same share with a src id / URL in the clause, or inside a quoted phrase."""
    got = set()
    for s in E._sentences(text):
        for q in QUOTE.finditer(s):
            for v, rx in SHARE:
                if rx.search(q.group(0)[1:-1] + ' x'): got.add(v)
        sq = _blank(QUOTE, s)
        for a, b in _clauses(sq):
            c = sq[a:b]
            if not CITE.search(c): continue
            cs = [m.start() for m in CITE.finditer(c)]
            for v, a_, b_ in _shares(c):
                if any(abs(x - a_) <= NEAR for x in cs): got.add(v)  # tol-ok: threshold text proximity window in characters, not a figure
            for v, rx in LOOSE:
                if any(abs(x - m.start()) <= NEAR for m in rx.finditer(c) for x in cs): got.add(v)  # tol-ok: threshold text proximity window in characters
    return got


def text_problems(t):
    """[(kind, phrase, sentence)] for t: round shares no clause of t sources and one-period ratios with no fit or sweep in t."""
    return list(_text_problems(t)) if isinstance(t, str) and t.strip() else []


@functools.lru_cache(None)  # the options of a round leave most texts as they are: each is read once
def _text_problems(t):
    cur = E._current(t)
    swept = bool(SWEEP.search(cur)); fitted = bool(FIT.search(cur))
    src = _sourced_values(cur)
    out = []
    for s in E._sentences(cur):
        sq = _blank(QUOTE, s)
        if not swept:
            for v, a, b in _shares(sq):
                if v in src: continue
                out.append(('round-share', s[a:b].strip(), s)); break
        if not (swept or fitted):
            m = None
            for rx in (HELD, ALONE):
                for h in rx.finditer(sq):
                    if NEG.search(sq[:h.start()]) or REJECT_AFTER.search(sq[h.end():]): continue
                    if rx is ALONE or ONE.search(sq): m = h; break
                if m: break
            if m: out.append(('one-point-ratio', m.group(0), s))
    return out


def _flags(texts):
    out = []
    for where, x in texts:
        for n, (k, ph, s) in enumerate(text_problems(x)):
            out.append(dict(rule=k, key=f'{k}:{where}:{n}', where=where, phrase=ph, sentence=s[:400], since=SINCE, why=WHY))
    return out


def model_problems(RI):
    """forecast_lint.lint() hook."""
    return _flags(E._model_texts(RI)) if isinstance(RI, dict) else []


def card_problems(d):
    """judgment_check.check() hook: alternatives and open cards (options carry their label)."""
    return _flags(E._card_texts(d or {}))


def round_problems(D, s):
    d = E._j(os.path.join(E.RUNS, D, s, 'supervisor.json'), {}) or {}
    return model_problems((d.get('model') or {}).get('reconciled_inputs')) + card_problems(d)


def all_(D=None):
    import forecast_lint
    rep = {s: dict(round=ra, problems=round_problems(ra, s)) for s, ra in sorted(forecast_lint.fixable_sets(D).items())}
    try: json.dump(rep, open(os.path.join(HERE, 'data', 'share_check.json'), 'w'), indent=1)
    except OSError: pass
    return rep


def summary(rep):
    return [f"{s} ({r['round']}) [{p['rule']}] {p['where']}: \"{p['phrase']}\" in \"{p['sentence'][:220]}\"" for s, r in rep.items() for p in r['problems']]


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == 'round':
        p = round_problems(a[1], a[2].upper()); print(json.dumps(p, indent=1)); sys.exit(1 if p else 0)
    elif a[0] == 'all':
        L = summary(all_(a[1] if len(a) > 1 else None)); print('\n'.join(L) or 'clean: no unsourced round share or one-period ratio'); sys.exit(1 if L else 0)
    elif a[0] == 'text':
        p = text_problems(' '.join(a[1:])); print(json.dumps(p, indent=1)); sys.exit(1 if p else 0)
    else: print(__doc__); sys.exit(1)
