"""Hard stop on two forecast failures (Kilian 2026-11-09, VST FY2027 = guide midpoint 8,100 x 1.019 with gen_price back-solved,
and retail_twh / ercot_dc_gw set from trend fits, all passed by the gate: "how is this still happening ... how do I hard stop
this from happening?"). Memory and brief text alone did not stop it, so the script checks every reconciled set:

  guide-anchor   a projected guidance_check year whose our_value / drivers_imply IS (exactly, at its own rounding: same.is_rounding_of) the guide midpoint,
                 the record-adjusted guide, or midpoint x (1 + a past period's beat, the median or the mean beat): the year was
                 set to the guide (or guide x usual beat), not built bottom-up. A closed period (actual in the track record)
                 is skipped.
  back-solve     derivation / guidance why wording that sets a driver to reach a total: "back-solved", "set so the build",
                 "to hit", "absorbs the gap", "calibrated to the guide", "solved for", "plug", "midpoint x 1.0x" ...
                 (actual quarters reconciled to filed totals are fine and are skipped).
  trend-only     a sentence that uses a past trend or fit as the path ("extend the observed trend", "trend is extended",
                 "least-squares slope", "trend fit", "/yr fit", "extrapolate"), cited or not: the source shows the past, not the
                 forecast year. A past-years "CAGR" fails only with no cited source, target, guide or consensus beside it.
                 Filling a past quarter between observations ("interpolated", "back-extrapolated") is skipped.
  carry-forward  (Kilian 2026-11-17, AMZN Q4 FY2026 capex = Q3 $77.3B x 1.013, "the lowest Q4/Q3 ratio of 2022-2025": "you
                 must project economic reality, not just blindly project forward past data ... if you need code to force you
                 to stop doing this write it"). Wording that sets a forecast period from a past period: last quarter x a
                 historical ratio ("Q3 x 1.013", "the lowest Q4/Q3 ratio", "average seasonal uplift"), a level held at or
                 rolled from a past period ("held at Q3's 58.7%", "held at the FY2028 level", "at the Q3 level", "rolled
                 forward"), a past step or growth rate reused ("the live +$0.9B q/q step", "repeat last year's growth").
                 Numbers too (carry-num): a forecast quarter of a driver or driver_build constant whose q/q ratio equals a
                 past same-quarter ratio in the set (or their min / max / mean / median), whose y/y ratio equals the last
                 actual y/y or the mean past y/y, or whose whole forecast is the last actual held flat.
                 Splitting a year built from its own drivers into quarters by a multi-year shape (rule 8) is not a carry.
  carry-step / carry-held / carry-base  (Kilian 2026-11-18, AMZN Q4 FY2026 AWS revenue $49,663M = the 10-29 "Q3 x 1.08" view,
                 passed by gate rounds 1-2 while aws_ppe moved and aws_turn was re-solved to hold the product): carry_trace.py.
                 The quarter lines the engine builds (segment revenue / EBIT, totals, D&A, capex) are traced too: a first
                 forecast quarter = last actual x a round factor (carry-step); a built line held exactly at its base-round or
                 earlier-gate-round value while its inputs moved (carry-held); a value unchanged from those rounds whose quoting
                 text now gives a different reason (carry-base). Earlier gate rounds = gate/values_rN.json (name_update.py gate).
  guide-residual wording that takes a period as the guide less what is already reported ("$220B guide - 9M", "plan less H1"):
                 a guide use, as guide-anchor.
  year-residual / compound-target  (Kilian 2026-11-23, MRVL comms_rev: Q4 FY27 = a haircut of the CEO's FY27 growth statement less
                 Q1-Q3, FY28-29 at +2.5% "the rate that reaches" his ~$2.5B FY31 figure): solve_check.py, on the VALUES. A year with
                 reported quarters whose total is a stated figure (guide, consensus, a percentage of the prior year or a $ amount
                 written in the driver's text), and forecast years at one constant rate that compounds to a stated later figure.
                 Only the company guide for that year with a complete guide_use is allowed (a flag); nothing else has a way out.
                 The wording check bars the same paths ("the rate that reaches", "FY27 less Q1-Q3", "consistent with reaching",
                 "to land at", "closes the gap", "needed to reach", "the rest of the year" ...): a year less its reported
                 quarters passes only when the sentence names the guide and the driver declares guide_use (guide-residual).
  pick-spread    (Kilian 2026-12-10, APP ad_rev) a flag, not a failure: a driver's quarter_derivation that spreads quarters on a
                 seasonal pattern to the annual total of a judgment_calls_for_kilian entry Kilian decided on a posted card for that same
                 driver (RULES 12), naming no other target, with no plug / carry / residual wording left. Everything else fails as above.
Negated or superseded wording ("not back-solved", "never extend the trend", "was $78.3B on a Q4/Q3 ratio", "why not Q3's run
rate") is skipped, and so is a derivation's history after "BEFORE:" / "PREVIOUS:" (it describes a replaced path).

GUIDE USE, LAST RESORT (Kilian 2026-11-17: "you are allowed to use guidance or guidance * usual beat if you don't have anything
better but it must be flagged to me with a satisfactory explanation"). A guide-anchor or guide-residual hit passes only when
the guidance_check row (guide-anchor) or the driver / constant (guide-residual) carries a complete declaration:
  "guide_use": {"kind": "guide" | "guide_x_beat",          # must match what the value sits on
                "why_nothing_better": "why no bottom-up build from real drivers is possible for this period",
                "tried": [{"build": "the evidence-based build tried (backlog, capacity, customers, peers, outside forecasts)",
                           "why_not": "why it cannot set the level"}],      # at least one
                "source": "src N | https://... (the guide itself)"}
KILIAN PICKED (Kilian card 2026-12-20): where Kilian chose the guide himself, "kilian_picked": {"where": "cmsg_... | https://claude.ai/...",
"quote": "his words"} replaces why_nothing_better and tried; source may be "no guide: <why>". Still a flag.
An incomplete declaration is a failure (guide-use-unexplained). A complete one is not a failure but a FLAG: every use is
listed by `forecast_lint.py guide-uses D SYM`, by judgment_check.py cards / statement (posted beside the decision cards and in
the update reply), in name_update.py finish flags, and in the pitch memo (agents/memo.md).

A failure can only be passed with a logged reason, one key at a time:
  python3 forecast_lint.py check SET.json            print failures (exit 1 if any are not overridden)
  python3 forecast_lint.py round D SYM               the same for runs/D/SYM/supervisor.json, with that round's overrides
  python3 forecast_lint.py override D SYM KEY --why "<reason>"
                                                     writes runs/D/SYM/lint_overrides.json and logs to data/rule_overrides.jsonl
  python3 forecast_lint.py guide-uses D SYM | runs/D/SYM   Markdown list of the round's declared guide uses (what Kilian sees)
  python3 forecast_lint.py all [D]                   every name's current research set (newest result.json research_as_of
                                                     on or before D) -> data/forecast_lint.json and a summary
Wired into: name_update.py gate (refuses to start the gate) and finish (refuses), run_digest.py gate-merge (each failure is a
gate failure, so no clean citation_audit.json), rules_check.py (no due buy / add / swap-in on a failing set)."""
import glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
sys.path.insert(0, HERE)
import same as _same  # RULES 54: a forecast copies an anchor or a ratio when it IS that figure rounded, exactly; no band

NEG = re.compile(r"\b(not|never|no|nor|without|instead of|rather than|isn't|wasn't|don't|avoid\w*|against|would|need|needs)\b[^.;]{0,40}$", re.I)
BACK = [
    r'back[- ]?solv\w*', r'reverse[- ]engineer\w*', r'\bsolv(?:e|ed|es|ing) (?:for|to|so)\b',
    r'\bset so (?:that )?(?:the )?(?:build|total|year|sum|ebitda|revenue|eps|segment|fy)', r'\bso (?:that )?the (?:build|total) (?:hits|reaches|matches|lands)',
    r'\bto hit\b', r'\babsorbs? (?:the )?(?:gap|residual|difference|rest|balance|remainder)', r'\bcalibrated to (?:the )?(?:guide|guidance|midpoint|range)',
    r'\bto (?:reach|match|land on|tie to|tie out to|equal) (?:the )?(?:guide|guidance|midpoint|mid\b|record[- ]adjusted)',
    r'\bplug(?:ged)?\b', r'\b(?:guide |guided |narrowed |the )?mid(?:point)?\s*(?:[\d,.]+\s*)?(?:x|×|\*|times)\s*(?:\(1\s*\+|1\.\d)',
    r'\bimplied by (?:the )?(?:guide|guidance|midpoint)\b',
]
BACK_1123 = [
    # Kilian 2026-11-23 (MRVL comms_rev: FY28-29 at +2.5% a year, "the rate that reaches" the ~$2.5B FY31 figure; "phrases like
    # this also should be barred. you know how you write so figure it out"): how a path solved to a stated figure gets written
    r'\b(?:rate|growth|pace|CAGR|step|path|slope|trajectory)s?\s+(?:that|which)\s+(?:would\s+|just\s+)?(?:reach|hit|get|land|arriv|bring|take|deliver|close|lead)\w*',
    r'\b(?:needed|required|necessary)\s+to\s+(?:reach|hit|get to|land|arrive at|deliver|achieve|meet|make)\b',
    r'\breach(?:es|ed|ing)?\b[^.;]{0,60}?\bat\s+(?:~|about |roughly |approximately |around )?[-+]?\d[\d.]*\s*%',
    r"\b(?:reach(?:es|ing)?|get(?:s|ting)? to|lands? (?:on|at)|landing (?:on|at)|arriv(?:e|es|ing) at|hit(?:s|ting)?|meet(?:s|ing)?|achiev(?:e|es|ing)|deliver(?:s|ing)?)\s+(?:the\s+|its\s+|their\s+|his\s+|her\s+|management.s\s+|the company.s\s+)?(?:[\w$.,~'-]+\s+){0,4}?(?:target|goal|ambition|aspiration|framework|guide|guidance|outlook|commitment|long[- ]term (?:figure|model|view))\b",
    r'\bconsistent with (?:reaching|hitting|getting to|delivering|achieving|meeting|landing)\b',
    r'\b(?:to|so (?:that )?(?:it|the year|the total|FY\s?\S+))\s+lands?\s+(?:at|on)\b',
    r'\b(?:clos(?:e|es|ing)|fill(?:s|ing)?|bridg(?:e|es|ing)|mak(?:e|es|ing) up)\s+(?:the\s+)?(?:gap|difference|shortfall|remainder)\b',
    r'\b(?:=|is|as|equals?|set (?:to|at|as)|takes?|gets?)\s+(?:the\s+)?(?:rest|remainder|balance) of the (?:fiscal )?year\b',
    r"\bwhat(?:'s| is) left (?:of|for) the year\b",
    r'\bon (?:track|pace|course) (?:to|for) (?:reach|hit|meet|deliver|achiev)\w*',
]
# a period set as a year figure less the quarters already reported ("Q4 = FY27 less Q1-Q3"): a guide use when the year is the
# guide (guide-residual, guide_use allowed), else solved to a target (back-solve, no guide_use way out). Kilian 2026-11-23.
YEAR_RESID = re.compile(r"\b(?:FY\s?'?\d{2,4}|full[- ]year|year|annual(?: total)?)(?:\s+(?:total|figure|statement|view|estimate|growth))?\s*(?:\(?~?\$?[\d,.]+\s*[BMK]?\)?\s*)?"
                        r"(?:less|minus|net of|\s[-−–])\s*(?:the\s+)?(?:Q1\s*[-–]\s*Q[23]|Q1\s*(?:\+|and)\s*Q2(?:\s*(?:\+|and)\s*Q3)?|H1|1H|9M|YTD|year[- ]to[- ]date|"
                        r"first (?:three|two|nine|3|2|9)\b|nine months|three quarters|(?:the\s+)?(?:reported|actual|filed) (?:quarters|months)|reported\b)", re.I)
FILED_YEAR = re.compile(r'\b(?:10-K|10-Q|accn|XBRL|TTM|LTM|trailing|filed|filing|actuals?|reported|engine|cross-?checks?)\b', re.I)  # a reported year's Q4, TTM arithmetic, or a year our own drivers build
HIST_SUBJ = re.compile(r'\b(?:record|history|historically|past|actuals?|reported|landed|has|have|had)\b', re.I)  # describes what happened
XCHECK_S = re.compile(r'\bcross-?checks?\b', re.I)
YTD_BEFORE = re.compile(r'\b(?:9M|H1|1H|YTD|6M)\s*$')  # "9M FY27 $3,378M - 9M FY26": year-to-date arithmetic
GUIDE_WORD = re.compile(r'\b(?:guide|guidance|guided|outlook)\b', re.I)
TREND = [  # strong: fail even when the sentence cites the history it was fitted to (the source must be for the forecast, not the past)
    r'\bextend(?:s|ed|ing)? (?:the |its |a )?(?:observed |past |historical |recent |reported |pre-\w+ |\d+[- ]\w+ )*(?:trend|slope|pace|run[- ]rate|decline|growth rate)',
    r'\btrend (?:is |was |gets )?extended', r'\bobserved (?:[\w-]+ ){0,3}trend', r'\btrend[- ](?:fit|line|extrapolation)',
    r'\bfitted (?:trend|slope|line|path|growth|rate|decline)', r'\b(?:linear|log|exponential|ols) (?:fit|regression|trend)', r'\bleast[- ]squares\b',
    r'/\s*(?:yr|year) fit\b', r'\bfit (?:to|of|on) (?:the )?(?:\d+|past|history|reported|actuals|observations)',
    r'(?<!back-)\bextrapolat(?!\w*\s+(?:back|method))\w*', r'\bcontinu(?:e|es|ing) (?:the |its )?(?:observed |past |historical |recent )?(?:trend|pace|decline|slope)',
    r'\bregression (?:line|fit|slope)', r'\bslope of (?:the )?(?:\w+ ){0,4}(?:observations|actuals|history|points)',
]
_PAST = r"(?:Q[1-4](?:\s*(?:FY)?\s*'?\d{2,4})?|last quarter|prior quarter|previous quarter|latest quarter|the prior year|last year|prior[- ]year|TTM|LTM)"
CARRY = [  # Kilian 2026-11-17 (AMZN Q4 capex = Q3 x the lowest past Q4/Q3 ratio): a forecast period set from a past period
    r'\bQ[1-4]\s*/\s*Q[1-4]\s+(?:ratios?|steps?|uplifts?|multiples?|factors?|of (?:FY)?\d{4}|in (?:FY)?\d{4})',  # a seasonal quarter-to-quarter ratio ("Q2/Q3 carry" = both quarters, skipped)
    r'\b(?:lowest|highest|smallest|largest|median|average|mean|typical|usual|normal|historical|past|prior|trailing|\d{4}\s*[-–]\s*\d{4})\s+(?:[\w/-]+\s+){0,3}?(?:seasonal\w*\s+)?(?:ratio|uplift|step[- ]?up|multiplier|factor|q/q|sequential (?:step|change|growth|increase)|y/y|yoy)\b',
    r'\bseasonal (?:ratio|uplift|factor|multiplier|step)',
    r"\b(?:the\s+)?(?:FY\s?20\d\d(?:\s*[-–]\s*\d\d)?|20\d\d|Q[1-4]|last|prior|previous|latest|trailing|TTM|LTM)(?:'s)?(?:\s+\w+)?\s+(?:rate|growth|margin|ratio|step|pace|level|mix|share)s?\s+(?:is\s+|was\s+)?(?:held|kept|carried|repeated|continued)\b",  # "the FY2028 rate held"
    r"\b(?:held|kept|keeps?|hold|holds|holding|flat|unchanged|carried(?: forward)?|rolled(?: forward)?|repeated)\s+(?:at|from|on|with)\s+(?:the\s+)?(?:Q[1-4]\b|FY\s?20\d\d|FY\d\d\b|20\d\d\b|last\b|latest\b|prior\b|previous\b|current\b|trailing\b|TTM\b|LTM\b|reported\b|actual\b|recent\b|year[- ]end\b|base (?:year|quarter)\b|its (?:last|latest|current|reported))",
    r"\bat (?:the )?(?:Q[1-4]|TTM|LTM|last|latest|prior|previous|trailing|current|last actual)(?:'s)? (?:[\w-]+ ){0,2}?(?:level|run[- ]rate|rate|pace|value)\b",
    r"\bat Q[1-4]'s\b",
    r"\b(?:trailing|current|latest|last|TTM|LTM|Q[1-4]'s) run[- ]rate\b",
    r'\broll(?:s|ed|ing)? (?:it |them |the \w+ )?forward\b', r'\bcarr(?:y|ies|ied) (?:it |them |the \w+ )?forward\b',
    r'\b(?:live|old|prior|previous|same|last|recent)\b[^.;]{0,25}\b(?:q/q|y/y|sequential|quarterly|yearly|annual)\s+(?:step|increase|rise|growth|change|add)',
    r"\b(?:repeat\w*|carr\w*|appl\w*|keep\w*|kept|reus\w*|uses?|used)\s+(?:the\s+)?(?:last|prior|previous|latest|trailing|FY\s?20\d\d|20\d\d|Q[1-4])(?:'s| year's| quarter's)?\s+(?:[\w-]+\s+){0,2}(?:growth|margin|ratio|rate|share|mix|step|seasonal\w*|pattern|shape)\b",
    r'\bsame (?:as|growth as|rate as|ratio as) (?:the )?(?:last|prior|previous) (?:year|quarter)',
]
CARRY_RE = [re.compile(p, re.I) for p in CARRY]
# a past period x a multiplier ("Q3 $77.3B x 1.013") is a carry when the sentence shows the multiplier is history (a past ratio,
# pace, q/q or y/y); a past quarter x a growth rate built from its own drivers is not
CARRY_MULT = re.compile(_PAST + r"(?:'s)?\s*(?:actual\s*)?(?:\(?\$?[\d,.]+\s*[BMK]?\)?\s*)?(?:x|×|\*|times)\s*\(?(?:1\s*\+\s*)?\d*\.\d+", re.I)
MULT_HIST = re.compile(r"\b(pace|ratio|run[- ]rate|q/q|y/y|yoy|seasonal\w*|past|historical|observed|average|mean|median|lowest|highest|typical|usual|same as|last year's|trailing)\b", re.I)
SKIP_ALT = re.compile(r'^\s*(?:variants?|alternatives?|options?)\b|\b(?:judgment_alternatives|evidence-based alternatives?|cross-check only|alternatives? (?:sized|considered))\b', re.I)
ROLL_LABEL = re.compile(r'\(?\broll forward \d{4}-\d\d-\d\d[^)]*\)?:?', re.I)
GUIDE_XCHECK = re.compile(r'\b(?:sits|inside|within|above|below|versus|vs\.?|compared?|cross-check\w*|top of|bottom of|low end|high end)\b', re.I)
CARRY_NEG = re.compile(r"\b(was|were|replac\w*|dropped|superseded|retired|no longer|why not|old|before|previously|live)\b(?:[^.;]|(?<=\d)\.(?=\d)){0,60}$", re.I)


def _quoted(pre):
    """True when the match sits inside a quotation (an odd count of quote marks before it): a quote is evidence, not our method."""
    return (pre.count("'") - len(re.findall(r"\w'\w|s'\s", pre))) % 2 == 1 or pre.count('"') % 2 == 1 or pre.count('\u2018') > pre.count('\u2019')
GUIDE_RESID = re.compile(r"\b(?:guide|guidance|outlook|guided)\b[^.;]{0,30}?(?:\s[-−–]\s|\sminus\s|\sless\s)\s*(?:the\s+)?(?:\$?[\d,.]+\s*[BMK]?\s*)?\(?(?:9M|H1|1H|YTD|year[- ]to[- ]date|first (?:three|two|nine|3|2|9)|Q1\s*[-–]\s*Q3|Q1\s*[-–]\s*Q2|9 months|nine months|reported)\b", re.I)
HISTORY = re.compile(r'(?:\|\s*|\b)(?:BEFORE|PREVIOUS|PRIOR VERSION)\s*:')
SOFT = [r'\bCAGR\b']  # soft: a past-years CAGR used as the path; fine beside a target, guide, consensus or cited outside source
BACK_RE = [re.compile(p, re.I) for p in BACK]; BACK_1123_RE = [re.compile(p, re.I) for p in BACK_1123]; TREND_RE = [re.compile(p, re.I) for p in TREND]; SOFT_RE = [re.compile(p) for p in SOFT]
SOFT_OK = re.compile(r'\b(target|guide|guidance|framework|outlook|consensus|plan|deck|slide|management|market (?:report|data|forecast))\b', re.I)
HIST_FILL = re.compile(r'(back-extrapolat|extrapolated back|interpolat)', re.I)
QUARTER_SPLIT = re.compile(r'\bquarter', re.I)
YEAR_TOTAL = re.compile(r"\b(?:so the year|so the years|each year's total|the live year|the year's total|equal the (?:live )?year)", re.I)
# Kilian 2026-12-10 (APP ad_rev, card 1 rejected: "these options are not good fix them"): quarters spread on a seasonal pattern
# so they sum to an annual total that Kilian decided on a card (RULES 12: his decision overrides) are the build, not a back-solve
# or a carry. Accepted only when all hold: (1) the text is that driver's quarter_derivation; (2) the driver id is the item of a
# judgment_calls_for_kilian entry with status decided on a posted card (decided_items); (3) the sentence fits the quarters to the
# year's total (PICK_SPREAD) and names no other target (PICK_OTHER: guide, consensus, an old or prior value, a later-year figure);
# (4) with the spread wording and the seasonal-pattern wording taken out, no back-solve, carry or residual phrase is left (a plug,
# "to hit", "held at Q3", a year less its reported quarters all still fail). Each accepted sentence is a pick-spread flag, not silent.
PICK_SPREAD = re.compile(r"\b(?:solved|fitted|fit|scaled|set)\s+to\s+(?:the|each|its)\s+(?:(?:picked|decided|year'?s?|annual|fiscal[- ]year)\s+){0,2}totals?\b"
                         r"|\bsums? to (?:the|each|its) (?:(?:picked|decided|year'?s?|annual)\s+){0,2}totals?\b", re.I)
PICK_OTHER = re.compile(r"\b(?:guide|guidance|guided|outlook|midpoint|consensus|street|prior|previous|old|base[- ]round|last round|"
                        r"long[- ]term|target|statement)\b", re.I)
SEASONAL = re.compile(r"\bseasonal(?:ity)?(?: (?:factors?|pattern|shape|profile|weights?|index|indices))?\b|\bquarter(?:ly)? (?:pattern|shape|profile|weights?)\b", re.I)
NOT_USED = re.compile(r'\b(not used|shown only|cross-check only|but not used|for reference only)\b', re.I)
ACTUAL_OK = re.compile(r'\b(actual|reported|filed|10-[KQ]|reconcil\w*|base quarters|base year)\b', re.I)
FWD = re.compile(r'\b(guide|guidance|midpoint|forecast|FY20(?:2[6-9]|3\d)E?|projected|target)\b', re.I)
CITE = re.compile(r'\bsrcs?\.?\s*#?\d|https?://|\bsource_ids?\b', re.I)


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _sentences(t):
    import run_digest
    return run_digest.sentences(t)


def _hit(rx, s):
    for r in rx:
        for m in r.finditer(s):
            if not NEG.search(s[:m.start()]): return m.group(0)


def _num(x): return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _pct_unit(tr):
    """Units of a track record's actual_vs_mid_pct / median_vs_mid_pct: 'pct' (3.4 = +3.4%), 'frac' (0.034) or None (unclear).
    Sets are mixed (AMAT writes percent, MOD and SPCX fractions), so read it off periods whose actual and first guide give the
    beat directly; with none, a value over 1 in size is percent (a >100% beat is not plausible); else unclear."""
    votes = {'pct': 0, 'frac': 0}; vals = []
    for p in tr.get('periods') or []:
        b, a = _num(p.get('actual_vs_mid_pct')), _num(p.get('actual'))
        lo, hi = _num(p.get('first_guide_low')), _num(p.get('first_guide_high'))
        if b is None: continue
        vals.append(b)
        if a is None or lo is None or hi is None or not (lo + hi): continue
        d = a / ((lo + hi) / 2) - 1
        if abs(d) < 1e-6: continue
        ep, ef = abs(b / 100 - d), abs(b - d)
        if min(ep, ef) <= 0.1 * abs(d) + 1e-4: votes['pct' if ep < ef else 'frac'] += 1
    if votes['pct'] != votes['frac']: return 'pct' if votes['pct'] > votes['frac'] else 'frac'
    m = _num(tr.get('median_vs_mid_pct'))
    if any(abs(v) > 1 for v in vals + ([m] if m is not None else [])): return 'pct'
    return None


def _beats(tr):
    """[(label, beat as a fraction)] for each past period, the stored median and the mean; both readings when units are unclear."""
    u = _pct_unit(tr)
    scale = {'pct': [(100, '')], 'frac': [(1, '')], None: [(100, ' if percent'), (1, ' if fraction')]}[u]
    per = [(p.get('period'), _num(p.get('actual_vs_mid_pct'))) for p in tr.get('periods') or []]
    per = [(k, b) for k, b in per if b is not None]
    out = []
    for k, sfx in scale:
        out += [(f"{per_k} beat{sfx}", b / k) for per_k, b in per]
        m = _num(tr.get('median_vs_mid_pct'))
        if m is not None: out.append((f"median beat{sfx}", m / k))
        if len(per) > 1: out.append((f"mean beat{sfx}", sum(b for _, b in per) / len(per) / k))
    return out


def guide_anchor(RI):
    out = []
    for g in RI.get('guidance_check') or []:
        lo, hi = _num(g.get('guide_low')), _num(g.get('guide_high'))
        if lo is None or hi is None or (lo == 0 and hi == 0): continue
        fy = str(g.get('fy') or ''); tr = g.get('track_record') or {}
        per = tr.get('periods') or []
        if any(str(p.get('period')) == fy and _num(p.get('actual')) is not None for p in per): continue  # closed period
        mid = (lo + hi) / 2
        GF = [_num(g.get('guide_low')), _num(g.get('guide_high'))] + [_num(p.get(k)) for p in per for k in ('first_guide_low', 'first_guide_high')]  # the guide's own figures
        anchors = [('guide midpoint', mid)]
        if _num(g.get('record_adjusted_guide')): anchors.append(('record-adjusted guide', g['record_adjusted_guide']))
        for name, b in _beats(tr): anchors.append((f"midpoint x (1 + {name} {b:+.2%})", mid * (1 + b)))
        seen = set()
        for k in ('our_value', 'drivers_imply'):
            v = _num(g.get(k))
            if v is None or v in seen: continue
            seen.add(v)
            for name, a in anchors:
                if a and _same.is_copy(v, a, GF, (lo, hi)):  # at v's written precision, a whole float at its guide's (Kilian 2026-12-21 "GET RID OF THEM")
                    key = f"guide-anchor:{g.get('metric')}:{fy}"
                    kind = 'guide_x_beat' if name.startswith(('midpoint x', 'record-adjusted')) else 'guide'
                    bad = guide_use_problems(g.get('guide_use'), kind)
                    if not bad:  # Kilian 2026-11-17: last resort, allowed when flagged with a satisfactory explanation
                        out.append(dict(rule='guide-use', key=f"guide-use:{g.get('metric')}:{fy}", where=f"guidance_check {g.get('metric')} {fy}",
                                        value=v, anchor=name, kind=kind, decl=g['guide_use'], flag_only=True,
                                        why=f"{k} {v:,.6g} sits on the {name} {a:,.6g}: declared guide use ({kind}), flagged to Kilian"))
                        break
                    if g.get('guide_use') is not None:
                        out.append(dict(rule='guide-use-unexplained', key=f"guide-use-unexplained:{g.get('metric')}:{fy}", where=f"guidance_check {g.get('metric')} {fy}",
                                        value=v, why=f"{k} {v:,.6g} sits on the {name} {a:,.6g} and the guide_use declaration is incomplete: " + '; '.join(bad)))
                        break
                    out.append(dict(rule='guide-anchor', key=key, where=f"guidance_check {g.get('metric')} {fy}", value=v,
                                    why=f"{k} {v:,.6g} is the {name} {a:,.6g} rounded (guide {lo:,.6g}-{hi:,.6g}): "
                                        'build the year from its drivers; if nothing better exists, declare guidance_check guide_use '
                                        '(kind, why_nothing_better, tried, source) and it is flagged to Kilian instead (Kilian 2026-11-17)'))
                    break
            else: continue
            break
    return out


KILIAN_PICK_WHERE = re.compile(r'\bcmsg_[0-9A-Za-z]+\b|https://claude\.ai/\S+')
KILIAN_MESSAGES = os.environ.get('KILIAN_MESSAGES', '/mnt/project-files/thread-guard/kilian_messages.jsonl')


def kilian_pick_problems(kp):
    """KILIAN PICKED STRAIGHT GUIDE (check rebuild, Kilian card 2026-12-20; his Key drivers doc answer 2026-12-20): a driver
    where Kilian himself chose the guide (or guide x usual beat) needs no why_nothing_better / tried, only where he chose it
    (a card or message id he wrote, or the doc's claude.ai link) and his words. A message id must be one of his logged
    messages. [] = complete."""
    if not isinstance(kp, dict): return ['kilian_picked must be {"where": "cmsg_... or https://claude.ai/... link", "quote": "his words"}']
    P, where = [], str(kp.get('where') or '').strip()
    m = KILIAN_PICK_WHERE.search(where)
    if not m: P.append('kilian_picked.where must be the card or message id (cmsg_...) or the claude.ai link where Kilian chose it')
    elif m.group(0).startswith('cmsg_'):
        try:
            with open(KILIAN_MESSAGES, encoding='utf-8') as f:
                if not any(m.group(0) in line for line in f): P.append(f'kilian_picked.where {m.group(0)} is not one of Kilian\'s logged messages')
        except OSError: pass  # no log to check against: the use is still listed to Kilian as a flag
    if not str(kp.get('quote') or '').strip(): P.append('kilian_picked.quote must give his words')
    return P


def guide_use_problems(gu, kind=None):
    """What a guide_use declaration lacks ([] = complete). kind: what the value sits on ('guide' / 'guide_x_beat'), or None."""
    if not isinstance(gu, dict): return ['no guide_use declaration']
    P = []
    if gu.get('kind') not in ('guide', 'guide_x_beat'): P.append('kind must be "guide" or "guide_x_beat"')
    elif kind and gu['kind'] != kind: P.append(f'kind is {gu["kind"]} but the value sits on the {kind.replace("_", " x ")}')
    if 'kilian_picked' in gu:
        P += kilian_pick_problems(gu.get('kilian_picked'))
        if not CITE.search(str(gu.get('source') or '')) and not re.match(r'\s*no guide\s*:\s*\S', str(gu.get('source') or ''), re.I):
            P.append('source (src N or URL of the guide, or "no guide: <why>") missing')
        return P
    w = str(gu.get('why_nothing_better') or '').strip()
    if not w: P.append('why_nothing_better missing: say why no bottom-up build from real drivers can set this period')
    elif _hit(TREND_RE, w) or _hit(CARRY_RE, w): P.append('why_nothing_better itself rests on a past trend or carry-forward')
    tr = [x for x in gu.get('tried') or [] if isinstance(x, dict) and str(x.get('build') or '').strip()
          and str(x.get('why_not') or '').strip()]  # Kilian 2026-12-21 "GET RID OF THEM": no minimum lengths
    if not tr: P.append('tried needs at least one {build, why_not}: the evidence-based build tried and why it cannot set the level')
    if not CITE.search(str(gu.get('source') or '')): P.append('source (src N or URL of the guide) missing')
    return P


def _dbq(RI, key):
    """driver_build.quarters[key] (or driver_build[key]) as a dict, {} when absent or not a dict."""
    db = RI.get('driver_build') if isinstance(RI.get('driver_build'), dict) else {}
    q = db.get('quarters') if isinstance(db.get('quarters'), dict) else db
    v = q.get(key)
    return v if isinstance(v, dict) else {}


def _current(x):
    """A derivation's current text: what precedes its history ("BEFORE:" / "PREVIOUS:" describe replaced paths)."""
    m = HISTORY.search(x) if isinstance(x, str) else None
    return x[:m.start()] if m else x


def _texts(RI, owners=False):
    t = []
    for g in RI.get('guidance_check') or []:
        t += [(f"guidance_check {g.get('metric')} {g.get('fy')} {k}", g.get(k)) for k in ('why', 'drivers_note')]
    ds = RI.get('drivers') or []
    for d in (ds.values() if isinstance(ds, dict) else ds):
        if not isinstance(d, dict): continue
        for k in ('derivation', 'quarter_derivation', 'variant', 'flag'):
            if k in ('variant', 'flag'): continue  # variants describe alternatives; flags describe weaknesses
            t.append((f"driver {d.get('id')} {k}", d.get(k)))
    for i in RI.get('inputs_detail') or []:
        if isinstance(i, dict) and not re.search(r'scenario[ _]vol', str(i.get('input')), re.I): t.append((f"inputs_detail {i.get('input')} derivation", i.get('derivation')))
    for k, n in _dbq(RI, 'constants_note').items():  # 2026-11-17: AMZN capex_q lived here, unchecked
        if isinstance(n, dict): t.append((f"driver_build constant {k} derivation", n.get('derivation')))
    return [(w, _current(x)) for w, x in t if isinstance(x, str) and x.strip()]


def _owner_decl(RI, where):
    """The guide_use declaration of the driver / constant / guidance row a text belongs to."""
    m = re.match(r'driver (\S+) ', where)
    if m:
        ds = RI.get('drivers') or []
        for d in (ds.values() if isinstance(ds, dict) else ds):
            if isinstance(d, dict) and str(d.get('id')) == m.group(1): return d.get('guide_use')
    m = re.match(r'driver_build constant (\S+) ', where)
    if m:
        n = _dbq(RI, 'constants_note').get(m.group(1))
        return n.get('guide_use') if isinstance(n, dict) else None
    for g in RI.get('guidance_check') or []:
        if where.startswith(f"guidance_check {g.get('metric')} {g.get('fy')} "): return g.get('guide_use')


def _fy_reported(RI, phrase):
    """True when the fiscal year a phrase names ("FY25", "FY2025") has every quarter reported: a filed year's Q4, not a forecast."""
    m = re.search(r"FY\s?'?(\d{4}|\d{2})\b", phrase or '', re.I)
    Q = RI.get('quarters') or {}; L = Q.get('labels') or []; A = Q.get('actual')
    if not m or not isinstance(A, int): return False
    n = int(m.group(1)); n = n + 2000 if n < 100 else n
    idx = [i for i, l in enumerate(L) if re.search(rf'(?:FY\s?)?{n}\b', str(l))]
    first = re.search(r'(\d{4})', str(L[0])) if L else None
    return (bool(idx) and max(idx) < A) or bool(not idx and first and n < int(first.group(1)))


PEER_PROXY = [re.compile(p, re.I) for p in (  # RULES 6 (Kilian): drivers built ground-up, never peer-growth proxies (2026-11-30)
    r"\b(?:grow|grows|grew|growing|growth|rises?|rising|declines?|scal(?:e|es|ing))\s+(?:in line|in step|in lockstep|at (?:the )?(?:same )?(?:rate|pace))\s+(?:with|as|of)\s+(?:the\s+)?(?:\w+\s+)?(?:peers?|peer (?:group|set|median|average)|comps?|comparables?)\b",
    r"\b(?:uses?|used|using|appl(?:y|ies|ied)|assum(?:e|es|ed)|tak(?:e|es|en)|set (?:to|at))\s+(?:the\s+)?(?:peers?|peer (?:group|set)|comps?|comparables?)'?s?\s+(?:median\s+|average\s+|mean\s+)?(?:revenue\s+|sales\s+)?(?:growth|CAGR|growth rate)\b",
    r"\b(?:peer|comps?|comparables?)[- ](?:median |average )?(?:growth|CAGR) (?:as (?:a |the )?)?proxy\b", r"\bproxied by (?:the\s+)?(?:peers?|comps?|comparables?)\b",
    r"\b(?:peers?|peer (?:group|set)|comps?|comparables?)'?s?\s+(?:median|average|mean)\s+(?:revenue\s+|sales\s+)?(?:growth|CAGR)\s+(?:is |was )?(?:used|applied|assumed)\b")]


def decided_items(sup):
    """Items (driver ids) of judgment_calls_for_kilian entries Kilian decided on a posted card (RULES 12)."""
    out = set()
    for c in (sup or {}).get('judgment_calls_for_kilian') or []:
        if not isinstance(c, dict) or c.get('status') != 'decided' or not c.get('item'): continue
        dec = c.get('decided') if isinstance(c.get('decided'), dict) else {}
        if dec.get('by') not in (None, 'Kilian'): continue
        if str(c.get('card_id') or dec.get('card') or '').startswith('cmsg_'): out.add(str(c['item']))
    return out


def _back_any(s):
    b = _hit(BACK_RE, s)
    return b or next((m.group(0) for r in BACK_1123_RE for m in r.finditer(s) if not NEG.search(s[:m.start()]) and not _quoted(s[:m.start()])
                      and not CARRY_NEG.search(s[:m.start()]) and not HIST_SUBJ.search(s[max(0, m.start() - 40):m.start()])), None)


def pick_spread(where, s, picks):
    """True when sentence s of `where` spreads a decided pick's annual total over quarters and nothing else (see PICK_SPREAD)."""
    m = re.match(r'driver (\S+) quarter_derivation$', where)
    if not m or m.group(1) not in (picks or ()) or not PICK_SPREAD.search(s) or PICK_OTHER.search(s): return False
    rest = SEASONAL.sub(' ', PICK_SPREAD.sub(' ', s))
    return not _back_any(rest) and not _carry_hit(rest) and not YEAR_RESID.search(rest) and not GUIDE_RESID.search(rest)


def wording(RI, picks=frozenset()):
    out = []
    for where, t in _texts(RI):
        for n, s in enumerate(_sentences(t)):
            if pick_spread(where, s, picks):
                out.append(dict(rule='pick-spread', key=f'pick-spread:{where}:{n}', where=where, sentence=s[:400], flag_only=True, since='2026-12-10',
                                why="quarters spread on a seasonal pattern to the annual total of Kilian's decided card on this driver (RULES 12)"))
                continue
            b = _hit(BACK_RE, s); new1123 = {}
            if not b: new1123 = dict(since='2026-11-23')
            b = b or (None if where.startswith('guidance_check') else  # guidance_check text sets our value beside the guide
                next((m.group(0) for r in BACK_1123_RE for m in r.finditer(s) if not NEG.search(s[:m.start()]) and not _quoted(s[:m.start()])
                      and not CARRY_NEG.search(s[:m.start()]) and not HIST_SUBJ.search(s[max(0, m.start() - 40):m.start()])), None))
            if b and ACTUAL_OK.search(s) and not FWD.search(s): b = None  # actual quarters reconciled to filed totals
            if b and QUARTER_SPLIT.search(s) and YEAR_TOTAL.search(s): b = None  # quarters shaped to sum to their own year
            if b and NOT_USED.search(s): b = None  # a record-adjusted figure shown as a cross-check
            if b:
                out.append(dict(rule='back-solve', key=f'back-solve:{where}:{n}', where=where, phrase=b, sentence=s[:400], **new1123,
                                why='a driver or total set so it reaches a target (the guide, the guide x usual beat, an old value); build it from its own evidence'))
            tr = _hit(TREND_RE, s)
            if tr and HIST_FILL.search(s) and not FWD.search(s): tr = None  # filling a past quarter between observations
            if not tr:
                tr = _hit(SOFT_RE, s)
                if tr and (CITE.search(s) or SOFT_OK.search(s)): tr = None
            if tr:
                out.append(dict(rule='trend-only', key=f'trend-only:{where}:{n}', where=where, phrase=tr, sentence=s[:400],
                                why='a past trend or fit used as the forecast path; build the real-world case (market, share, capacity, contracts) with its own source'))
            pp = _hit(PEER_PROXY, s)
            if pp:
                out.append(dict(rule='peer-proxy', key=f'peer-proxy:{where}:{n}', where=where, phrase=pp, sentence=s[:400], since='2026-11-30',
                                why='a driver path set to peer growth (RULES 6): build it from the company\'s own customers, end markets, '
                                    'orders and capacity, with sources'))
            c = _carry_hit(s)
            if c:
                out.append(dict(rule='carry-forward', key=f'carry-forward:{where}:{n}', where=where, phrase=c, sentence=s[:400],
                                why='a forecast period set from a past period (last quarter x a past ratio, a level held or rolled from a past period, '
                                    'a past step reused): project the economic drivers (orders, capacity, contracts, customers, prices, outside forecasts) '
                                    'with their own sources (Kilian 2026-11-17)'))
            gr = GUIDE_RESID.search(s)
            if gr and (NEG.search(s[:gr.start()]) or GUIDE_XCHECK.search(s)): gr = None  # a cross-check against the guide is fine
            yr = None if gr else YEAR_RESID.search(s)
            if yr and (NEG.search(s[:yr.start()]) or CARRY_NEG.search(s[:yr.start()]) or _quoted(s[:yr.start()]) or NOT_USED.search(s)
                       or FILED_YEAR.search(s[max(0, yr.start() - 60):yr.end() + 40]) or XCHECK_S.search(s) or YTD_BEFORE.search(s[:yr.start()])
                       or _fy_reported(RI, yr.group(0))): yr = None
            if yr and GUIDE_WORD.search(s): gr = yr  # the year is the guide: a guide use (guide_use allowed)
            elif yr and not b:
                out.append(dict(rule='back-solve', key=f'year-resid:{where}:{n}', where=where, phrase=yr.group(0), sentence=s[:400], since='2026-11-23',
                                why='a period set as a year figure less the quarters already reported, with the year not the company guide: solved to a '
                                    'target (rule 7, Kilian 2026-11-23); build the quarters from their drivers'))
            if gr:
                decl = _owner_decl(RI, where); bad = guide_use_problems(decl)
                if not bad:
                    out.append(dict(rule='guide-use', key=f'guide-use:{where}:{n}', where=where, phrase=gr.group(0), sentence=s[:400], kind=decl.get('kind'),
                                    decl=decl, flag_only=True, why='the period is the guide less what is reported: declared guide use, flagged to Kilian'))
                else:
                    out.append(dict(rule='guide-residual', key=f'guide-residual:{where}:{n}', where=where, phrase=gr.group(0), sentence=s[:400],
                                    why='the period is the guide less what is already reported (a guide use): build it from its drivers, or declare guide_use '
                                        'on this driver / constant (' + '; '.join(bad) + ')'))
    return out


def _carry_hit(s):
    s = ROLL_LABEL.sub(' ', s)  # the "(roll forward 2026-11-02)" horizon-extension label is not itself a method
    if SKIP_ALT.search(s): return None  # alternatives / variants describe options, not the booked path
    if ACTUAL_OK.search(s) and not FWD.search(s) and not re.search(r'\b(?:view|est\w*|projected|next)\b', s, re.I): return None  # reported periods
    if QUARTER_SPLIT.search(s) and YEAR_TOTAL.search(s): return None  # a year built from its drivers split by a multi-year shape (rule 8)
    if HIST_FILL.search(s) and not FWD.search(s): return None
    for r in CARRY_RE:
        for m in r.finditer(s):
            pre = s[:m.start()]
            if NEG.search(pre) or CARRY_NEG.search(pre) or _quoted(pre): continue
            return m.group(0)
    for m in CARRY_MULT.finditer(s):
        pre = s[:m.start()]
        if NEG.search(pre) or CARRY_NEG.search(pre) or _quoted(pre): continue
        if MULT_HIST.search(s): return m.group(0)


def _qseries(RI):
    """[(where, quarters list, n actual)] for drivers and driver_build constants on the set's quarter grid."""
    Q = RI.get('quarters') or {}; A = Q.get('actual'); L = Q.get('labels') or []
    if not isinstance(A, int) or not L: return []
    out = []
    ds = RI.get('drivers') or []
    for d in (ds.values() if isinstance(ds, dict) else ds):
        if isinstance(d, dict) and (d.get('basis') or 'estimate') != 'reported' and isinstance(d.get('quarters'), list):
            out.append((f"driver {d.get('id')} quarters", d['quarters'], A))
    for k, v in _dbq(RI, 'constants').items():
        if isinstance(v, list): out.append((f"driver_build constant {k}", v, A))
    return [(w, q, a) for w, q, a in out if len(q) == len(L) and a >= 2 and len(q) > a and all(_num(x) is not None for x in q)]


def numeric_carry(RI):
    """carry-num: forecast quarters that repeat a past ratio of the set's own history (q/q same quarter, y/y) or hold the last
    actual flat. One failure per series (the first hit)."""
    import statistics as st
    L = (RI.get('quarters') or {}).get('labels') or []; out = []
    def coarse(i, b, x):  # the same past figure written at a coarser rounding (5,746.6 as 5,750), at q[i]'s own last nonzero digit
        # (Kilian 2026-12-21: "why? just keep same rounding"); nothing written in the row clears it (design review 2026-12-22)
        if not q[i] or not x or x == 1: return False
        return _same._d(q[b] * x).quantize(_same.Decimal(1).scaleb(_same._unit_exp(q[i])), rounding=_same.ROUND_HALF_UP) == _same._d(q[i])
    def same(i, b, x):  # q[i] IS q[b] x the ratio, printed at q[i]'s own written decimals (RULES 54); no significant-digit
        # floor and no rounded-ratio search (Kilian 2026-12-21 on unsourced cutoffs: "GET RID OF THEM")
        return bool(x) and x != 1 and (_same.is_copy(q[i], q[b] * x, q[:A]) or coarse(i, b, x))  # as written (a whole float at the reported quarters' precision), no coarse units: a refusal (design review 2026-12-21)
    import share_schedule  # Kilian 2026-12-14 (T share path): a shares.path driver equal to share_schedule.path_quarters, computed
    # by the same function the build used, is subtraction on the cited buyback schedule, not a past ratio; exact equality, no tolerance
    for where, q, A in _qseries(RI):
        if where.startswith('driver ') and share_schedule.is_path(RI, where[len('driver '):-len(' quarters')]): continue
        h, f = q[:A], q[A:]
        hit = None
        if len(set(f)) == 1 and f[0] == h[-1] and len(set(h)) > 1:
            hit = f'every forecast quarter = the last actual {h[-1]:.6g} held flat'
        for i in range(A, len(q)):
            if hit: break
            if i == A and q[i - 1]:  # the next quarter off the last actual (later quarters repeat q/q under any uniform y/y split)
                R = [q[j] / q[j - 1] for j in range(1, A) if (j - i) % 4 == 0 and q[j - 1]]
                r = q[i] / q[i - 1]
                if R:
                    for nm, x in [*((f'{L[j]} q/q' , q[j] / q[j - 1]) for j in range(1, A) if (j - i) % 4 == 0 and q[j - 1]),
                                  ('min past same-quarter q/q', min(R)), ('max past same-quarter q/q', max(R)),
                                  ('mean past same-quarter q/q', sum(R) / len(R)), ('median past same-quarter q/q', st.median(R))]:
                        if same(i, i - 1, x): hit = f'{L[i]} = {L[i - 1]} x {r:.4f}, the {nm}'; break
            if not hit and i >= 4 and q[i - 4]:
                Y = [q[j] / q[j - 4] for j in range(4, A) if q[j - 4]]
                r = q[i] / q[i - 4]
                if Y:
                    for nm, x in (('last actual y/y', Y[-1]), ('mean past y/y', sum(Y) / len(Y))):
                        if same(i, i - 4, x): hit = f'{L[i]} = {L[i - 4]} x {r:.4f}, the {nm}'; break
        if hit:
            out.append(dict(rule='carry-num', key=f'carry-num:{where}', where=where, value=hit,
                            why=f'{hit}: the forecast repeats the past in numbers; set it from its economic drivers with their own sources (Kilian 2026-11-17), '
                                f"written at the reported quarters' rounding (Kilian 2026-12-21). A figure that is not this repeat, only one whose last decimal rounded to zero (a file drops that zero), "
                                f"is stored with its build's further digits, rounded half-up at the first that is not zero; a typed level has none and stays refused"))
    return out


def declared_guide_uses(RI):
    """Every guide_use declared on a driver, a driver_build constant or a guidance_check row, as a flag row. A declaration
    is listed even when no value check hit it (Kilian-picked guides with no guide figure, RULES 7: still flagged)."""
    out = []
    ds = RI.get('drivers') or []
    for d in (ds.values() if isinstance(ds, dict) else ds):
        if isinstance(d, dict) and isinstance(d.get('guide_use'), dict):
            out.append(dict(rule='guide-declared', key=f"guide-declared|driver|{d.get('id')}", where=f"driver {d.get('id')} ",
                            decl=d['guide_use'], flag_only=True))
    for k, n in (_dbq(RI, 'constants_note') or {}).items():
        if isinstance(n, dict) and isinstance(n.get('guide_use'), dict):
            out.append(dict(rule='guide-declared', key=f'guide-declared|constant|{k}', where=f'driver_build constant {k} ',
                            decl=n['guide_use'], flag_only=True))
    for g in RI.get('guidance_check') or []:
        if isinstance(g, dict) and isinstance(g.get('guide_use'), dict):
            out.append(dict(rule='guide-declared', key=f"guide-declared|guidance|{g.get('metric')}|{g.get('fy')}",
                            where=f"guidance_check {g.get('metric')} {g.get('fy')} ", decl=g['guide_use'], flag_only=True))
    return out


def guide_uses(RI):
    """Declared guide uses (flag-only rows) of a set: what Kilian is shown. Value-check hits first, then every declaration
    no hit covered."""
    hits = [f for f in guide_anchor(RI) + wording(RI) + solved(RI) if f.get('flag_only') and f.get('rule') != 'pick-spread']
    seen = {id(f.get('decl')) for f in hits if isinstance(f.get('decl'), dict)}
    seen |= {id(_owner_decl(RI, str(f.get('where') or ''))) for f in hits}
    return hits + [f for f in declared_guide_uses(RI) if id(f['decl']) not in seen]


def _gu_why(d):
    """The explanation shown for a guide use: Kilian's own pick (where, his words) or why nothing better exists."""
    kp = d.get('kilian_picked') if isinstance(d, dict) else None
    if isinstance(kp, dict): return f"Kilian picked it ({kp.get('where')}): \"{kp.get('quote')}\""
    return (d or {}).get('why_nothing_better', '')


def solved(RI):
    """solve_check.py: year-residual / compound-target on the values (Kilian 2026-11-23), with guide-use flags."""
    import solve_check
    try: return solve_check.check(RI, sys.modules[__name__])
    except Exception as e:
        return [dict(rule='year-residual', key='solve-check-error', where='solve_check.py', value=str(e)[:200],
                     why=f'solve_check.py could not read this set ({type(e).__name__}: {str(e)[:160]}); fix the set or the script')]


def lint(RI, picks=frozenset()):
    import estimate_check  # RULES 46 (Kilian 2026-12-09, NFLX live rights): a known item left out, at zero or flat for lack of a source
    return [f for f in guide_anchor(RI) + wording(RI, picks) + numeric_carry(RI) + solved(RI) + estimate_check.model_problems(RI) if not f.get('flag_only')]


def overrides(D, s): return (_j(os.path.join(RUNS, D, s, 'lint_overrides.json'), {}) or {}).get('overrides') or {}


NEW_1117 = ('carry-forward', 'carry-num', 'guide-residual', 'guide-use-unexplained')
# Kilian 2026-11-18 (AMZN Q4 AWS $49,663M carried through gate rounds 1-2 while its reason changed): carry_trace.py hits.
# Gate/finish enforce now; buys only on rounds dated on or after BUY_BLOCK_FROM_1118 (same grandfather as 11-17).
NEW_1118 = ('carry-step', 'carry-held', 'carry-base')
BUY_BLOCK_FROM_1118 = '2026-11-19'
# Kilian 2026-11-23 (MRVL comms_rev solved to a year statement and a long-term figure): solve_check.py value checks and the widened
# wording. Gate/finish enforce now; buys only on rounds dated on or after BUY_BLOCK_FROM_1123 (same grandfather as 11-17 / 11-18).
NEW_1123 = ('year-residual', 'compound-target')
BUY_BLOCK_FROM_1123 = '2026-11-24'
# Buys on rounds gated before the 2026-11-17 rules: the new carry checks block gate/finish of every update from today, and
# block buys only on rounds dated on or after BUY_BLOCK_FROM (older rounds get them at their next update; Kilian's card).
BUY_BLOCK_FROM = '2026-11-18'


def round_fail(D, s, all_=False, for_buys=False, sup=None, deferred=None):
    """Failures for runs/D/SYM/supervisor.json not passed by a logged override (all_=True: every failure, override noted).
    for_buys (rules_check.py): the 2026-11-17 rules count only on rounds dated on or after BUY_BLOCK_FROM.
    sup: judge this copy of the round's supervisor.json instead of the file (commit_problems: the committed copy)."""
    sup = sup if isinstance(sup, dict) else (_j(os.path.join(RUNS, D, s, 'supervisor.json'), {}) or {})
    RI = (sup.get('model') or {}).get('reconciled_inputs')
    if not isinstance(RI, dict): return []
    ov = overrides(D, s); out = []
    import carry_trace  # numbers the model books traced to past periods and to the base / earlier gate rounds (2026-11-18)
    try: ct = carry_trace.trace(D, s, RI, sup)
    except Exception as e: ct = [dict(rule='carry-base', key='carry-trace-error', where='carry_trace.py', value=str(e)[:200],
                                      why=f'carry_trace.py could not read this set ({type(e).__name__}: {str(e)[:160]}); fix the set or the script')]
    for f in lint(RI, decided_items(sup)) + ct:
        if for_buys and f['rule'] in NEW_1117 and str(D) < BUY_BLOCK_FROM: continue
        if for_buys and f['rule'] in NEW_1118 and str(D) < BUY_BLOCK_FROM_1118: continue
        if for_buys and (f['rule'] in NEW_1123 or f.get('since') == '2026-11-23') and str(D) < BUY_BLOCK_FROM_1123: continue
        if for_buys and f.get('since') == '2026-11-30' and str(D) < '2026-11-30': continue  # RULES 6 peer-proxy: rounds from 2026-11-30
        if for_buys and f.get('since') == '2026-12-09' and str(D) < '2026-12-10': continue  # RULES 46 no-estimate: buys on rounds from 2026-12-10 (live sets swept and fixed 12-09)
        if not all_ and f.get('since') and str(D) < str(f['since']):  # cut 6 (Kilian card 2026-12-15 'All three (4, 5, 6)'): a check
            if deferred is not None: deferred.append(f)  # newer than the round is a flag on it, enforced from the name's next round
            continue
        if f['key'] in ov:
            if all_: out.append(dict(f, overridden=ov[f['key']]))
        else: out.append(f)
    import relative_dates  # RULES 47 (Kilian 2026-12-10, INTC Oregon Intel 3 'second half of next year' said 2026-10-29 = H2 2027, booked Q3 FY2028): no override
    try: rd_ = relative_dates.model_problems(RI, sup.get('sources'))
    except Exception as e: rd_ = [dict(rule='relative-date-error', key='relative-date-error', where='relative_dates.py', value=str(e)[:200],
                                        why=f'relative_dates.py could not read this set ({type(e).__name__}: {str(e)[:160]}); fix the set or the script')]
    out += [f for f in rd_ if not (for_buys and str(D) < relative_dates.SINCE)]
    import share_check  # RULES 50 (Kilian 2026-12-10, NVDA 'Half of TPU growth off ACIE' on an assumed 50%): a round share or one-period ratio needs a source, fit or sweep; no override
    try: sc_ = share_check.model_problems(RI)
    except Exception as e: sc_ = [dict(rule='share-check-error', key='share-check-error', where='share_check.py', value=str(e)[:200],
                                        why=f'share_check.py could not read this set ({type(e).__name__}: {str(e)[:160]}); fix the set or the script')]
    out += [f for f in sc_ if not (for_buys and str(D) < share_check.SINCE)]
    import quarter_seam  # RULES 8 (2026-12-15, AVGO AI revenue Q4 FY28 -> Q1 FY29 -50.8% from fixed year shares): no unsourced year-boundary step; no override
    try: qs_ = quarter_seam.model_problems(RI)
    except Exception as e: qs_ = [dict(rule='quarter-seam-error', key='quarter-seam-error', where='quarter_seam.py', value=str(e)[:200],
                                        why=f'quarter_seam.py could not read this set ({type(e).__name__}: {str(e)[:160]}); fix the set or the script')]
    out += [f for f in qs_ if not (for_buys and str(D) < quarter_seam.SINCE)]
    return out


def round_guide_uses(D, s):
    sup = _j(os.path.join(RUNS, D, s, 'supervisor.json'), {}) or {}
    RI = (sup.get('model') or {}).get('reconciled_inputs')
    return guide_uses(RI) if isinstance(RI, dict) else []


def guide_uses_md(D, s):
    """Markdown for Kilian: each declared guide use with its explanation (cards, update reply, finish flags, memo)."""
    G = round_guide_uses(D, s)
    if not G: return f'No guide used as a level in {s} {D}.'
    L = [f'**{s}: guide used as a last resort ({len(G)})** (Kilian 2026-11-17: allowed only when nothing better exists, flagged)']
    for g in G:
        d = g.get('decl') or {}
        L.append(f"- {g['where']} ({'guide x usual beat' if d.get('kind') == 'guide_x_beat' else 'guide'}): {_gu_why(d)}")
        L += [f"  - tried: {x.get('build')}: {x.get('why_not')}" for x in d.get('tried') or [] if isinstance(x, dict)]
        L.append(f"  - guide source: {d.get('source')}")
    return '\n'.join(L)


def flag_lines(D, s):
    """One line per declared guide use for name_update.py finish flags, plus checks newer than the round (cut 6)."""
    _df = []; round_fail(D, s, deferred=_df)
    return [f"NEWER CHECK (rule from {x['since']}, after this round; enforced at the name's next round) {x['where']}: {str(x['why'])[:200]}" for x in _df] + [f"GUIDE USED (last resort, {(g.get('decl') or {}).get('kind')}) {g['where'].strip()}: {str(_gu_why(g.get('decl') or {}))[:220]}"
            for g in round_guide_uses(D, s)]


def gate_rows(D, s):
    """Rows for run_digest.py gate-merge (result back_solved / trend_only fail the gate)."""
    res = {'guide-anchor': 'back_solved', 'back-solve': 'back_solved', 'trend-only': 'trend_only', 'guide-residual': 'back_solved',
           'guide-use-unexplained': 'back_solved', 'carry-forward': 'trend_only', 'carry-num': 'trend_only',
           'carry-step': 'trend_only', 'carry-held': 'back_solved', 'carry-base': 'trend_only',
           'year-residual': 'back_solved', 'compound-target': 'back_solved',
           'no-estimate': 'unsupported', 'no-estimate-zero': 'unsupported', 'no-estimate-flat': 'unsupported',  # RULES 46
           'relative-date-undated': 'unsupported', 'relative-date-unresolved': 'unsupported', 'relative-date-deleted': 'unsupported',
           'relative-date-wrong': 'unsupported', 'relative-date-placement': 'unsupported', 'relative-date-error': 'unsupported',  # RULES 47
           'round-share': 'unsupported', 'one-point-ratio': 'unsupported', 'share-check-error': 'unsupported',  # RULES 50 (share_check.py, added to round_fail 2026-12-10)
           'quarter-seam': 'unsupported'}  # RULES 8 (quarter_seam.py, added to round_fail 2026-12-15; missing here made gate-merge crash)
    return [dict(origin='forecast_lint.py (script)', item=f['where'], value=f.get('value', f.get('phrase')), basis='', source_url='',
                 result=res.get(f['rule'], 'unsupported'), page_shows='', note=f"{f['why']} | key {f['key']}" + (f" | {f['sentence']}" if f.get('sentence') else ''),
                 checked_by='forecast_lint.py (script)') for f in round_fail(D, s)]


def _fail_lines(f):
    return '\n'.join(f"  [{x['rule']}] {x['where']}: {x['why']}" + (f"\n      \"{x['sentence'][:220]}\"" if x.get('sentence') else '') + f"\n      key {x['key']}" for x in f)


def refuse(D, s, step):
    f = round_fail(D, s)
    if not f: return
    sys.exit(refusal(D, s, step, f))


def refusal(D, s, step, f):
    lines = _fail_lines(f)
    return (f"REFUSED (forecast-lint, {step} {s} {D}): {len(f)} forecast(s) set to the guide without a declared guide_use, back-solved, "
             f"trend-only, carried forward from past periods, or with a known item left out, at zero or flat because no source sizes it (RULES 46: estimate it, no override) (Kilian 2026-11-09, 2026-11-17, 2026-12-09).\n{lines}\n"
             'Rebuild those periods from their economic drivers (orders, capacity, contracts, customers, prices, outside forecasts). '
             'The guide or guide x usual beat is a last resort: declare guide_use (see the docstring) and it is flagged to Kilian. '
             'Only if a hit is wrong (a bottom-up build that happens to land on the guide, quoted wording, a carry with its own sourced '
             f'economic case): python3 {HERE}/forecast_lint.py override {D} {s} KEY --why "<reason>" (logged; a carry key needs a src id or URL in the reason).')


# 2026-12-14 (Kilian, after CRDO's exempt share: "is there any way to force you to stop making errors like this in the first place"):
# a 3- then 4-point exponential fit of filed customer shares went through two commits and a pick re-check before finish refused it,
# because round_fail ran only at gate and finish. The same round_fail now runs when a round is saved: every commit that writes
# runs/D/SYM/supervisor.json (routines/precommit.py via safe_commit.py and vgit.sh), judgment_check.py size and check, and any fix
# script (under driver_models/ or runs/) whose added lines fit a path (polyfit, curve_fit, lstsq, linregress, a log/exp pair, a
# hand-rolled least-squares sum) refuses at once unless round_fail is clean for the round it writes. No override beyond the
# existing per-key lint_overrides.json.
SUP_RX = re.compile(r'^valuation/runs/(\d{4}-\d\d-\d\d)/([A-Z][A-Z.]*)/supervisor\.json$')
FIT_RX = [('polyfit', re.compile(r'\bpoly(?:fit|val)\b|\bPolynomial\.fit\b')), ('curve_fit', re.compile(r'\bcurve_fit\b')),
          ('least squares', re.compile(r'\blstsq\b|\bleast_squares\b|\blinregress\b|\bLinearRegression\b|\bsm\.OLS\b|\btheilslopes\b')),
          ('log-linear fit', (re.compile(r'\b(?:math|np|numpy)\.log(?:1p|10|2)?\s*\('), re.compile(r'\b(?:math|np|numpy)\.exp\s*\('))),
          ('hand-rolled regression', re.compile(r'\bsum\(\s*\(\s*\w+\s*-\s*\w+\s*\)\s*\*\s*\('))]
FIX_SCRIPT = re.compile(r'^valuation/(?:driver_models|runs)/.+\.py$')


def fit_hits(text):
    """Names of the path-fitting techniques the text uses ([] when none)."""
    text = re.sub(r'\b(?:math|np|numpy)\.(?:exp\s*\(\s*-|log\s*\(\s*1(?:\.0*)?\s*\+)', '', text or '')  # exp(-rate x years) and log(1 + rate) discount a value; a fitted path takes the log of a series and grows by exp(a + b x k)
    return [n for n, rx in FIT_RX if all(r.search(text) for r in (rx if isinstance(rx, tuple) else (rx,)))]


def script_rounds(path, text):
    """{(D, SYM)} a fix script writes: runs/D/SYM in its path or text, else its U/D = 'date' and SYM = 'X' assignments."""
    R = set(re.findall(r'runs/(\d{4}-\d\d-\d\d)/([A-Z][A-Z.]*)\b', path + '\n' + (text or '')))
    if R: return R
    m = re.match(r'^valuation/driver_models/([A-Z][A-Z.]*)/', path)
    syms = set(re.findall(r'^\s*(?:SYM|SYMBOL|sym|S|s)\s*=\s*[\'"]([A-Z][A-Z.]{0,5})[\'"]', text or '', re.M)) or ({m.group(1)} if m else set())
    dates = set(re.findall(r'^\s*(?:U|D|ROUND|RD|round_)\s*=\s*[\'"](\d{4}-\d\d-\d\d)[\'"]', text or '', re.M))
    return {(d, s) for d in dates for s in syms}


def by_words(F, S):
    """Findings that quote a sentence, known by the rule, the place and that whole sentence instead of its position (2026-12-22): a sentence
    added before it does not make it new, and one bad sentence rewritten into another is new. A second copy of it is a second finding."""
    RI = ((S or {}).get('model') or {}).get('reconciled_inputs') or {}; said, n, out = None, {}, []
    for f in F:
        q = f.get('sentence')
        if q and re.search(r':\d+$', f['key']):
            if said is None: said = [(w, t) for w, x in _texts(RI) for t in _sentences(x)]
            q = next((t for w, t in said if w == f['where'] and t.startswith(q)), q); k = f['key'].rsplit(':', 1)[0] + '|' + q  # the finding keeps the first 400 characters only
            n[k] = n.get(k, 0) + 1; f = dict(f, key=f'{k}#{n[k]}')
        out.append(f)
    return out


def commit_problems(changes, read, added=None, fail=None, old=None):
    """routines/precommit.py hook: refusals for a commit that saves a round with forecast failures, or adds a path fit to a fix
    script while its round has any. changes [(status, path)]; read(path) the staged text; added(path) its added lines;
    old(path) the committed text. Saving a supervisor.json refuses the failures it adds over the committed copy (a narrow fix on
    a round with findings open from rules added after its gate still saves, RULES 28; gate and finish still refuse those); a
    fit script refuses on any failure in its round."""
    fail = fail or round_fail; P = []; rounds = {}; known = {}
    for st, p in changes:
        m = SUP_RX.match(p)
        if st == 'D' or not m: continue
        r = (m.group(1), m.group(2)); rounds.setdefault(r, f'{p} is saved')
        try: o = json.loads(old(p) or 'null') if old else None
        except ValueError: o = None
        if isinstance(o, dict):
            try: known[r] = {f['key'] for f in by_words(fail(*r, sup=o), o)}
            except Exception: known[r] = set()  # the committed copy cannot be judged: every failure counts
    for st, p in changes:
        if st == 'D' or not FIX_SCRIPT.match(p) or os.path.basename(p).startswith('test_'): continue
        txt = read(p) or ''; h = fit_hits(added(p) if added else txt)
        if not h: continue
        R = script_rounds(p, txt)
        if not R:
            P.append(f'RULES 7 (forecast check at save): {p} fits a path ({", ".join(h)}) and names no round (runs/D/SYM, or U = \'D\' and '
                     'SYM = \'X\'), so its forecast check cannot run. Name the round it writes.')
        for r in R: rounds[r] = f'{p} fits a path ({", ".join(h)})'; known.pop(r, None)
    for (D, s), why in sorted(rounds.items()):
        try: F = [f for f in by_words(fail(D, s), _j(os.path.join(RUNS, D, s, 'supervisor.json'), {})) if f['key'] not in known.get((D, s), set())]
        except Exception as e:  # fail closed
            P.append(f'RULES 7 (forecast check at save): forecast_lint.round_fail {D} {s} could not run ({e!r}); fix it before committing'); continue
        if F:
            P.append(f'RULES 7 (forecast check at save, Kilian 2026-12-14): {why}, and runs/{D}/{s} has {len(F)} forecast failure(s) that gate and '
                     f'finish would refuse (a past-trend fit, carry-forward, back-solve, guide anchor or unestimated item). Rebuild them from '
                     f'economic drivers before saving:\n{_fail_lines(F)}')
    return P


def override(D, s, key, why):
    import guards
    keys = {f['key'] for f in round_fail(D, s, all_=True)}
    if key not in keys: sys.exit(f'no such failure key for {s} {D}: {key}')
    if key.startswith('no-estimate'): sys.exit('no override for RULES 46 (Kilian 2026-12-09): estimate the item with a reasoned, cited figure and say how')
    if key.startswith('carry') and not (CITE.search(why or '')):
        sys.exit('a carry-forward override needs the economic case in --why with its src id or URL (Kilian 2026-11-17)')
    guards.need_why('forecast-lint', why, f'{s} {D} {key}', symbol=s, round=D, key=key)
    p = os.path.join(RUNS, D, s, 'lint_overrides.json'); o = _j(p, {}) or {}
    import datetime as dt
    o.setdefault('overrides', {})[key] = dict(why=why, utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'))
    json.dump(o, open(p, 'w'), indent=1); print(f'override logged: {s} {D} {key}')


def current_sets(D=None):
    """{SYM: research_as_of} from the newest run folder on or before D that has the name's result.json."""
    import datetime as dt
    D = D or dt.date.today().isoformat()
    dates = sorted(x for x in os.listdir(RUNS) if len(x) == 10 and x[4] == '-' and x <= D)[-15:]
    out = {}
    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(32) as ex:  # source: fscache.py's count for this network folder, speed only: one file after another took 30 s (2026-12-24); the order below is the old one
        R = [f for l in ex.map(lambda d: glob.glob(os.path.join(RUNS, d, '*', 'result.json')), dates) for f in l]
        U = [f for l in ex.map(lambda d: glob.glob(os.path.join(RUNS, d, '*', 'update.json')), dates) for f in l]
        for f, r in zip(R, ex.map(lambda f: _j(f, {}) or {}, R)):
            if r.get('research_as_of'): out[f.split('/')[-2]] = r['research_as_of']
        audited = list(ex.map(lambda f: os.path.exists(os.path.join(os.path.dirname(f), 'citation_audit.json')), U))
    for f, a in zip(U, audited):  # research folders newer than the last re-mark (an update round not re-marked yet)
        d, s = f.split('/')[-3:-1]  # source: the folder layout runs/D/SYM/supervisor.json
        if a and d > out.get(s, ''): out[s] = d
    return out


def fixable_sets(D=None):
    """current_sets minus the model-freeze names (model_freeze.frozen(): RULES 31/50, no model work on them until Kilian says).
    The nightly sweeps read these: a problem on a frozen name cannot be fixed, and the commit check refuses the edit (TT
    2026-10-30 'next year', 12-18 audit), so it failed the morning audit every night. basis_gap_check skips them the same way.
    A frozen name's set is checked again by its own round checks when Kilian lifts the freeze."""
    import model_freeze
    fz = model_freeze.frozen()
    return {s: ra for s, ra in current_sets(D).items() if s.upper() not in fz}


def all_(D=None):
    import concurrent.futures as cf
    cs = fixable_sets(D)
    def one(it):
        s, ra = it
        sup = _j(os.path.join(RUNS, ra, s, 'supervisor.json'), {}) or {}
        RI = (sup.get('model') or {}).get('reconciled_inputs')
        if not isinstance(RI, dict) or not RI.get('drivers'): return s, ra, None
        return s, ra, round_fail(ra, s, all_=True)
    with cf.ThreadPoolExecutor(16) as ex: rows = list(ex.map(one, sorted(cs.items())))
    rep = {s: dict(round=ra, failures=f) for s, ra, f in rows if f is not None}
    json.dump(rep, open(os.path.join(HERE, 'data', 'forecast_lint.json'), 'w'), indent=1)
    for s, r in rep.items():
        c = {}
        for f in r['failures']:
            if not f.get('overridden'): c[f['rule']] = c.get(f['rule'], 0) + 1
        print(f"{s:6} {r['round']}  " + (', '.join(f'{k} {v}' for k, v in sorted(c.items())) or 'clean'))
    return rep


if __name__ == '__main__':
    a = sys.argv[1:]
    def opt(k):
        if k in a: i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
    why = opt('--why')
    if not a: print(__doc__); sys.exit(1)
    if a[0] == 'check':
        RI = (_j(a[1], {}).get('model') or {}).get('reconciled_inputs') or _j(a[1], {})
        f = lint(RI, decided_items(_j(a[1], {}))); print(json.dumps(f, indent=1)); sys.exit(1 if f else 0)
    elif a[0] == 'round':
        f = round_fail(a[1], a[2].upper(), all_=True); print(json.dumps(f, indent=1)); sys.exit(1 if any(not x.get('overridden') for x in f) else 0)
    elif a[0] == 'override':
        import cli_words; cli_words.only('override D SYM TEXT [--why TEXT]')
        override(a[1], a[2].upper(), a[3], why or '')
    elif a[0] == 'guide-uses':
        if len(a) == 2: a = [a[0], *a[1].rstrip('/').split('/')[-2:]]  # runs/D/SYM form (memo brief)
        print(guide_uses_md(a[1], a[2].upper()))
    elif a[0] == 'all': all_(a[1] if len(a) > 1 else None)
    else: print(__doc__); sys.exit(1)
