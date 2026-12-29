"""Judgment calls sized against the evidence-based alternatives (Kilian 2026-11-09, VST thread: "why was this not originally
flagged as a >5% decision" -> "yes make that rule change").

What went wrong: the old rule carded a judgment call only when its departure from the guide midpoint moved the research
target (12m) by more than 5%, sized against options the modeler listed itself. VST FY2027 sat at midpoint x 1.019 (2.9% off
the guide), so it was never carded, but building FY2027 from the hedge book moves the target about -7%; the 2028 hedge
prices alone span 131 to 158 a share.

The rule now: every forecast driver (and every reconciled input) whose level rests on judgment lists the evidence-based
ways to build it (filings, hedge books and forward curves, contracts, peer data, outside forecasts found by web search),
each with its source and a machine-readable patch; this script values each alternative with the engine; any alternative
that moves the research target (12m) by more than 5% must be a card in judgment_calls_for_kilian. Sized against the
evidence, never against the guide and never only against the modeler's own shortlist.

Schema (supervisor.json, top level, beside judgment_calls_for_kilian):
  "judgment_alternatives": [
    {"item": "gen_price",                       # a driver id, an inputs_detail `input`, or another named input
     "booked": "what the set uses now and its evidence",
     "alternatives": [
        {"build": "FY2027-28 from the Q3 hedge book: 2027 98% hedged at $X, 2028 at the deck's $Y",
         "source": "src 56 slide 9 | https://...",            # required: a src id or URL
         "patch": [{"path": "drivers[id=gen_price].years", "value": [61.2, 63.0, 64.1, 64.1]}],
         # written by this script (`size`), never by hand:
         "research_target": 141.9, "fv_effect_pct": -6.9, "sized": {"by": "judgment_check.py", "set_hash": "...", "utc": "..."}}],
     "why_none": ""}]                                         # only when no evidence-based alternative exists: say why
  A patch is {path, value} (replace), {path, scale} (x factor) or {path, add} (+ amount); scale/add work element-wise on
  a list or slice. Paths are dotted keys with [n] indices, [a:b] slices or [key=value] selectors, e.g.
  drivers[id=gen_price].quarters[8:12], horizon_multiples[0].multiple, balance.net_debt, adjustments[name=Moratorium].value.
  A quarterly driver is patched on its forecast quarters (its years are their sums; a .years patch or a reported quarter is
  refused). Each patch applies to a copy of model.reconciled_inputs; the set on disk is never changed.
  Each judgment_calls_for_kilian entry carries `item` (the same name) and an fv_effect_pct equal to one of that item's
  engine-sized alternatives (within 0.15 points), so every card's number is engine-sized.
  Card content (short form, Kilian 2026-12-09: "i only need brief context for what the item is and justification for the
  logic behind each option"): {item, question, context, options: [{label, reasoning, sources: ["https://..." | "src N"],
  research_target, fv_effect_pct}], recommendation, why, fv_effect_pct}. `context` briefly says what the item is and what the
  set books; each option has one line of reasoning on its logic and at least one source link (a URL, or a
  src id that resolves to a URL in supervisor.json `sources`, or to a project-file path for an upload with no public link;
  `src N` = sources[N-1] only, never a neighbor). Bare string options are refused.

Plausibility screen (Kilian 2026-11-18 22:11Z, NVDA supply floor at the history ratio, FY28 ~$1.6T: "why is this even
suggested if it's not remotely plausible"; line 2.0x picked on his card 22:19Z): `size` also writes each alternative's
`plausibility` {distance, metric, fy, value, anchors, over}: its revenue / EPS per forecast year against the band of the
company guide, the latest consensus, the booked build and any `anchors` the item names ([{metric, fy, value, source, what}],
e.g. a buyer build). distance > 2.0x against all of them (and at least one outside anchor) = implausible: it must sit in
`rejected_alternatives` with `rejected` (its reason) and is never carded. A rejection the screen does not confirm (inside
2.0x, or no outside anchor) is refused: an evidence-based alternative is never cut only because it is large (rule 4).
Wrong source (Kilian 2026-12-14 CRDO card 2, RULES 51): an alternative built on another product or basis than the row (a borrowed
other-product ratio, a self-admitted 'wrong basis') is refused listed (wrong-source-listed); it sits in `rejected_alternatives`
with `rejected` and `mismatch` {source, row}, needs no plausibility screen and is never carded.

Small flagged paths (the small-flag rule (small_flag.py), Kilian 2026-11-18 22:21Z "Skip under 0.5%, note it"): `check` refuses a draft card on a
gate-flagged row (gate_rN_row) whose options all move the target < 0.5% (rule small-flag-card): small_flag.py runs the
feeds-forward check, then the row is noted in the reply and closed on the standing card instead.

Which items must be listed: every driver in reconciled_inputs.drivers whose basis is not "reported", and every
inputs_detail row with basis "judgment". A driver pinned by a signed contract or the company's own stated plan may give
`why_none` instead of alternatives, but the reason must name that evidence.

    python3 judgment_check.py size D SYM       value every alternative of runs/D/SYM/supervisor.json with the engine and
                                               write research_target / fv_effect_pct / sized back into the file
    python3 judgment_check.py check D SYM      print problems (exit 1 if any): unlisted judgment items, alternatives without
                                               a source or patch, unsized or stale (set changed since sizing), an
                                               alternative over 5% with no card (or two good ones over 5% apart), one whose alternatives over 5% are all weak while a good one can still be built (RULES 4), a card whose fv_effect_pct is not engine-sized,
                                               a looser claim in the text ("no departure from the guide moves ... 5%"),
                                               a card without context, or an option without reasoning or a source link
    python3 judgment_check.py cards D SYM      each card as Markdown (context, options with reasoning and links, recommendation):
                                               the thread posts it beside the decision card, whose options hold one line each
    python3 judgment_check.py card-gate D SYM  the card_check hook's own checks, run by hand (gate status of runs/D/SYM + the form of each
                                               card's message); `cards` prints the same to stderr and exits 1 when it fails
                                               (Kilian 2026-11-18, NVDA: cards went out ungated and unexplained where hooks did not load)
    python3 judgment_check.py screen D SYM [PATCH_JSON] [--item ITEM]
                                               the plausibility screen (Kilian 2026-11-18, line PLAUSIBLE_X = 2.0x): every
                                               alternative's revenue / EPS against its anchors, or one candidate patch (a gate
                                               checker's missing_alternative before it is listed); IMPLAUSIBLE = record under
                                               rejected_alternatives with a reason, never card
    python3 judgment_check.py brief D SYM [ITEM]
                                               the independent reader's brief (option_read.py, RULES 51 i): the options that need a
                                               reading, those on open cards, or every option of ITEM; `size` writes it by itself
    python3 judgment_check.py read D SYM FILE  records the reader's answer; a failed option moves to rejected_alternatives
    python3 judgment_check.py withdraw D SYM N closes card N because its options failed, never as Kilian's decision
    python3 judgment_check.py statement D SYM  the one sentence the update reply uses: what was sized and the largest effect

Code-written fields (Kilian 2026-11-25, NVDA / DY out of gate rounds; the gate-round cap (gate_rounds.py) d, f): `size` gives every alternative a stable
`aid` and, where the set has rule drivers (rule_drivers.py), `derived` {driver id: the factor the rule gives for this build};
a patch never stores such a factor outside the rule driver's own item (rule-hardcoded), and the booked factor must equal its
rule (rule-stale). Card options link to their alternative with `alt_build` (start of the build text; resolved to `alt` = the
aid) or `booked: true`; `size` writes their research_target / fv_effect_pct, the card's own fv_effect_pct (`alt`) and
`sizing` {base_target, current: [labels], as_answered: [labels]}, and removes hand-written base notes from the context.
check: card-base-note, card-rec-prior (RULES 53), card-option-link, card-option-stale, card-option-unlinked (a typed figure on an open card), card-status
(card_state: decided | withdrawn | open | unknown; unknown is refused; every check and pregate_diff read this one status).
`size` also keeps each alternative's earlier rule factors (`derived_was`); a build text that still quotes one is refused
(derived-text, Kilian 2026-11-30 'is this handled now': NVDA round 1 failed on 'Floor with inventory ... = 1.5586', now 1.5910).

Wired into name_update.py gate (refuses to start the gate) and finish (refuses); no override (Kilian 2026-11-25).
"""
import copy, datetime as dt, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
sys.path.insert(0, HERE)
import same, settings_repo
CARD_PCT = 5.0      # Kilian's line: any evidence-based alternative moving the research target (12m) by more than 5%
WORDS = re.compile(r'[A-Za-z]{2,}')  # Kilian 2026-11-10: every valuation card gives context and each option's reasoning + linked sources; presence only, no character floor (Kilian 2026-12-02: "i never asked for that fix it")
SMALL_FLAG_PCT = 0.5  # the small-flag rule (small_flag.py): a gate-flagged path whose options all move the target less than this is noted, not carded (small_flag.py)
CITE = re.compile(r'\bsrcs?\.?\s*#?\d|https?://|\bsource_ids?\b|\b10-[KQ]\b|\b8-K\b', re.I)
LOOSE = re.compile(r"(depart\w*|away|off|distance)\s+(?:\w+\s+){0,3}(?:from\s+)?(?:the\s+)?guid\w*(?:\s+midpoint)?[^.;]{0,120}?(?:5\s?%|5 percent|five percent)"
                   r"|(?:no|none of the)\s+judg\w*\s+calls?[^.;]{0,80}?(?:5\s?%|5 percent|five percent)", re.I)


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _path(rd): return os.path.join(RUNS, rd[0], rd[1], 'supervisor.json')


def _seg(s):
    m = re.fullmatch(r'([^\[\]]+)((?:\[[^\]]+\])*)', s)
    if not m: raise ValueError(f'bad path segment {s!r}')
    return m.group(1), re.findall(r'\[([^\]]+)\]', m.group(2))


def _op(old, pt):
    """New value at a path: `value` (replace), `scale` (x factor) or `add` (+ amount), element-wise on lists."""
    if 'value' in pt: return pt['value']
    f = lambda v: v * pt['scale'] if 'scale' in pt else v + pt['add']
    if 'scale' not in pt and 'add' not in pt: raise ValueError(f"{pt.get('path')}: give value, scale or add")
    return [f(float(v)) for v in old] if isinstance(old, list) else f(float(old))


def _apply(RI, pt):
    """Apply one patch {path, value | scale | add} to RI. Path: dotted keys, [n] indices, [a:b] slices, [key=value] selectors."""
    path = pt['path']; parts = []
    for s in path.split('.'):
        k, sel = _seg(s); parts.append(('key', k)); parts += [('sel', x) for x in sel]
    m = re.match(r'drivers\[id=([^\]]+)\]\.(years|quarters)(?:\[(\d*):?(\d*)\])?', path)
    if m:  # guard the two traps: years of a quarterly driver (the quarters win) and reported quarters
        x = next((y for y in RI.get('drivers') or [] if str(y.get('id')) == m.group(1)), None)
        if x is not None and m.group(2) == 'years' and x.get('quarters') and RI.get('quarters'):
            raise ValueError(f'{path}: driver {m.group(1)} has quarters, so its years are their sums: patch .quarters[a:b] (forecast quarters)')
        if m.group(2) == 'quarters' and RI.get('quarters'):
            na = int(RI['quarters'].get('actual', 4)); lo = int(m.group(3)) if m.group(3) else 0
            if lo < na: raise ValueError(f'{path}: starts at quarter {lo}, but the first {na} quarters are reported; patch [{na}:...] or later')
    cur = RI
    for i, (t, x) in enumerate(parts):
        last = i == len(parts) - 1
        if t == 'key':
            if not isinstance(cur, dict) or (x not in cur and not last): raise ValueError(f'{path}: no key {x!r}')
            if last: cur[x] = _op(cur.get(x), pt); return
            cur = cur[x]
        else:
            if not isinstance(cur, list): raise ValueError(f'{path}: [{x}] on a non-list')
            if ':' in x:
                a, b = x.split(':', 1); a = int(a) if a else 0; b = int(b) if b else len(cur)
                if not last: raise ValueError(f'{path}: a slice must be last')
                nv = _op(cur[a:b], pt)
                if not isinstance(nv, list) or len(nv) != b - a: raise ValueError(f'{path}: slice of {b - a} needs {b - a} values')
                cur[a:b] = nv; return
            if '=' in x:
                k, v = x.split('=', 1); hit = [j for j, y in enumerate(cur) if isinstance(y, dict) and str(y.get(k)) == v]
                if len(hit) != 1: raise ValueError(f'{path}: [{x}] matches {len(hit)} entries')
                j = hit[0]
            else:
                j = int(x)
                if not -len(cur) <= j < len(cur): raise ValueError(f'{path}: index {j} out of range')
            if last: cur[j] = _op(cur[j], pt); return
            cur = cur[j]


def apply_patches(RI, patches):
    """Apply an alternative's patches to RI (in place), then every rule driver's rule on the patched build (rule_drivers.py,
    Kilian 2026-11-25): a factor a rule defines (NVDA supply_floor k) is computed for the alternative's own build, never stored
    in its patch. Returns {driver id: value} for the factors the rules set."""
    for pt in patches: _apply(RI, pt)
    import rule_drivers
    return rule_drivers.apply(RI, patches) if rule_drivers.rule_drivers(RI) else {}


def _value(mi, as_of, sym, spot, beta, out=None):
    """Research target (12m) of a set. out (a dict): also filled with the key outputs the plausibility screen reads."""
    import model_engine as ME
    m, _ = ME.apply_dcf_policy(copy.deepcopy(mi), sym, spot, beta)
    v = ME.value(dict(m, _allow_long=True), as_of); hv = v['horizon_value']
    if out is not None: out.update(_key_outputs(v)); out['all'] = _all_outputs(v)
    ev = (m.get('deal_events') or [None])[0]  # 2026-11-13: deal events, target = p x deal value + (1 - p) x standalone (model_engine.deal_mix)
    if not ev: return hv
    D = ME._deal_odds().deal_value(ev, v['horizon'])  # 2026-11-16: stock / mixed = cash x df + ratio x acquirer research target (12m)
    return ev['probability'] * D + (1 - ev['probability']) * hv


# ---- Plausibility screen (Kilian 2026-11-18 22:11Z, NVDA: "why is this even suggested if it's not remotely plausible") ----
# A supply-floor history ratio put NVDA FY28 revenue at ~$1.6T (EPS $39.0 vs consensus $15.63, booked $16.62) and reached a
# card through the >5% rule. An alternative whose revenue or EPS sits more than PLAUSIBLE_X outside the band of EVERY
# independent anchor for a forecast year (company guide, latest consensus, the set's own booked build, and any buyer build the
# item names in `anchors`) goes under rejected_alternatives with a written `rejected` reason and is never carded. The screen
# never cuts an alternative only because it is large (rule 4): a rejection inside PLAUSIBLE_X, or with no outside anchor for
# the year, is refused. Threshold from the 11-18 survey of 1,736 past alternatives (notes/plausibility_screen_1118/survey.md):
# above 2.0x only the two NVDA ratio options; next SPCX's signed-book floor at 1.82x (evidence-based, stays carded).
PLAUSIBLE_X = 2.0
_REV = re.compile(r'(total |net )?(revenue|sales|net sales)( \(\$?m\))?$', re.I)
_EPS = re.compile(r'(adj\.? |adjusted |non-gaap |diluted |gaap )?eps\b', re.I)
_FY = re.compile(r'(?:FY|CY)\s?(\d{4})$', re.I)


def _key_outputs(v):
    """Revenue by fiscal year (row end year) for the first three forecast years, and EPS by fiscal year where the set has
    all four quarters of that year."""
    rows = [r for r in v.get('rows') or [] if not str(r.get('label', '')).startswith('fade')][:3]
    rev = {int(str(r['end'])[:4]): r['revenue'] for r in rows if r.get('end') and isinstance(r.get('revenue'), (int, float))}
    lab = {r.get('label'): int(str(r['end'])[:4]) for r in rows if r.get('end')}; q = {}
    for x in v.get('quarters') or []:
        y = lab.get(x.get('fy'))
        if y is not None and isinstance(x.get('eps'), (int, float)): q.setdefault(y, []).append(x['eps'])
    return dict(revenue=rev, eps={y: sum(e) for y, e in q.items() if len(e) == 4})


def _all_outputs(v):
    """{'revenue': {'FY2027': v}, 'eps': {...}} for every fiscal-year row (fade rows excluded), EPS where all four quarters are in
    the set: which years an alternative moves, so its card shows the Street figure for each (RULES.md 25, Kilian 2026-11-24)."""
    rows = [r for r in v.get('rows') or [] if not str(r.get('label', '')).lower().startswith('fade')]
    def yr(r):
        m = _FY.match(str(r.get('label') or '').strip())
        return int(m.group(1)) if m else (int(str(r['end'])[:4]) if r.get('end') else None)
    lab = {r.get('label'): yr(r) for r in rows}; q = {}
    for x in v.get('quarters') or []:
        y = lab.get(x.get('fy'))
        if y is not None and isinstance(x.get('eps'), (int, float)): q.setdefault(y, []).append(x['eps'])
    rev = {f'FY{yr(r)}': round(r['revenue'], 3) for r in rows if yr(r) and isinstance(r.get('revenue'), (int, float))}
    eps = {f'FY{y}': round(sum(e), 5) for y, e in q.items() if len(e) == 4}
    if not q: eps = {f'FY{yr(r)}': r['eps'] for r in rows if yr(r) and isinstance(r.get('eps'), (int, float))}
    return dict(revenue=rev, eps=eps)


_REVEPS = re.compile(r'\brevenues?\b|\bsales\b|\beps\b', re.I)


# ---- One card status, read by every check (Kilian 2026-11-30 "figure it out": the open-card test read only `status`, `answered`,
# `answer`, `chosen`, `kilian_pick`, while most sets record his answer under `decided` (INTC 13 of 13, ABT 10 of 10); answered
# cards were treated as open, so their text was checked as live and explained away by hand, and nothing could be required of the
# cards that really are open). ----
ANSWER_KEYS = ('decided', 'decision', 'decided_by', 'answered', 'answer', 'chosen', 'kilian_pick', 'superseded', 'withdrawn')
ST_DECIDED = ('decided', 'answered', 'superseded')
ST_WITHDRAWN = ('withdrawn', 'pre-split')
ST_OPEN = ('open', 're-open', 'reopen', 'draft', 'posted', 'awaiting', 'not posted', 'to post')


CARD_ANSWERS = os.path.join(HERE, 'data', 'card_answers.json')
_CA = {}


def card_answer(c):
    """Kilian's answer to this card as traced from the project threads (data/card_answers.json, keyed on the exact question text):
    {sym, question, chose, card (cmsg id of the decision card), utc, thread}. For cards whose set never recorded the answer; finished
    rounds are not edited, so the record lives here and every check reads it through card_state. Entries are added only from the
    thread's own decision record (card id + the option he tapped), never from a recommendation or from prose. A card the
    threads show was never put to him is entered with `status`: 'not posted: <what the thread shows>' and stays open."""
    try: m = os.path.getmtime(CARD_ANSWERS)
    except OSError: return None
    if _CA.get('m') != m:
        try: rows = json.load(open(CARD_ANSWERS)).get('answers') or []
        except Exception: rows = []
        _CA.update(m=m, q={str(r.get('question')): r for r in rows if isinstance(r, dict) and r.get('question') and (r.get('status') or (r.get('chose') and re.search(r'cmsg_[A-Za-z0-9]{20,}', str(r.get('card')))))})
    return _CA['q'].get(str(c.get('question')))


def card_state(c):
    """decided | withdrawn | open | unknown.
    open: `status` says so (open / re-opened / draft / posted / awaiting / not posted: reason), whatever older answer fields remain.
    decided / withdrawn: `status` says so, or the card carries a record of Kilian's answer (ANSWER_KEYS).
    unknown: no record either way: refused at gate and finish (card-status) until the round records which it is."""
    st = str(c.get('status') or '').strip().lower()
    if st.startswith(ST_OPEN): return 'open'
    if st.startswith(ST_WITHDRAWN) or c.get('withdrawn'): return 'withdrawn'
    if st.startswith(ST_DECIDED) or any(c.get(k) for k in ANSWER_KEYS): return 'decided'
    r = card_answer(c)  # traced from the threads (data/card_answers.json): his pick, or a status such as 'not posted: ...'
    if r and r.get('status'): return 'open' if str(r['status']).strip().lower().startswith(ST_OPEN) else 'unknown'
    if r: return 'decided'
    return 'unknown'


def _card_open(c):
    """A card still to be posted or answered (not decided, answered, superseded or withdrawn). A card with no record either way
    counts as open here (its text is checked as live) and is refused by `check` (card-status) until its status is recorded."""
    return card_state(c) in ('open', 'unknown')


def rec_prior(c):
    """RULES 53 (Kilian 2026-12-14): an open card's recommendation that rests on an earlier pick -> [(field, phrase)]. Only open
    cards: an answered card's record ("answer stands: ... your pick", written by code) is his answer, not a recommendation."""
    if not isinstance(c, dict) or not _card_open(c): return []
    try: import rec_check
    except ImportError: return []
    return [(f, ph) for f in ('why', 'recommendation') for ph in rec_check.prior_pick(c.get(f) if isinstance(c.get(f), str) else '')]


def open_cards(d):
    """The cards Kilian still has to answer, in set order: the ones `cards` prints, numbered from 1 (Kilian 2026-12-09, INTC:
    "why do card numbers start at 14?" -- the 13 answered cards of earlier rounds were counted)."""
    return [c for c in d.get('judgment_calls_for_kilian') or [] if isinstance(c, dict) and _card_open(c)]




def covered(d, c):
    """(metric, 'FYyyyy') pairs a card's item moves (revenue or EPS), from the engine outputs `size` stores per alternative;
    None when the item's alternatives were sized before outputs were stored (re-run size)."""
    it = _items(d).get(str(c.get('item') or '')) or {}; bo = (d.get('judgment_alternatives_sized') or {}).get('booked_outputs')
    al = [a for a in it.get('alternatives') or [] if a.get('sized')]
    if not al: return set()
    if not isinstance(bo, dict) or any(not isinstance(a.get('outputs'), dict) for a in al): return None
    out = set()
    for a in al:
        for k in ('revenue', 'eps'):
            for y, v in (a['outputs'].get(k) or {}).items():
                b = (bo.get(k) or {}).get(y)
                if isinstance(b, (int, float)) and isinstance(v, (int, float)) and v != b: out.add((k, y))  # the engine moved that year at all (RULES 54)
    return out


def street_table(D, s, d=None):
    """consensus_gap.table for the set (RULES.md 25), or None when it cannot be built."""
    try:
        import consensus_gap
        return consensus_gap.table(D, s, d)
    except Exception as e:
        return dict(rows=[], error=f'{type(e).__name__}: {str(e)[:160]}')


def _metric(m):
    m = str(m or '').strip()
    return 'revenue' if _REV.match(m) else 'eps' if _EPS.match(m) and 'whisper' not in m.lower() else None


def anchors(d, base, it=None):
    """{metric: {year: [(name, value)]}} of independent anchors: latest consensus per year (reference.consensus,
    guidance_check consensus as a level), the company's annual guide (a level, or a growth guide on the booked prior year),
    the booked build itself, and the item's own `anchors` [{metric, fy, value, source, what}] (e.g. a buyer build).
    Anchors only widen the band, so naming more can never screen more out."""
    RI = (d.get('model') or {}).get('reconciled_inputs') or {}; A = {'revenue': {}, 'eps': {}}; best = {}
    for c in (RI.get('reference') or {}).get('consensus') or []:
        if not isinstance(c, dict) or not isinstance(c.get('value'), (int, float)): continue
        k = _metric(c.get('metric')); y = _FY.match(str(c.get('fy') or '').strip())
        if not k or not y: continue
        key = (k, int(y.group(1))); a = str(c.get('as_of') or '')
        if key not in best or a >= best[key][0]: best[key] = (a, c['value'])
    for (k, y), (_, v) in best.items(): A[k].setdefault(y, []).append(('consensus', v))
    for g in RI.get('guidance_check') or []:
        if not isinstance(g, dict): continue
        y = _FY.match(str(g.get('fy') or '').strip()); lo, hi = g.get('guide_low'), g.get('guide_high')
        if not y or not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)): continue
        y = int(y.group(1)); mid = (lo + hi) / 2; m = str(g.get('metric') or '').strip().lower(); k = _metric(m)
        # units as the set stores them ($M revenue, $/share EPS, growth as a fraction), no size guess (Kilian 2026-12-21 on
        # unsourced cutoffs: "GET RID OF THEM")
        if k == 'revenue': A['revenue'].setdefault(y, []).append(('guide', mid))
        elif k == 'eps': A['eps'].setdefault(y, []).append(('guide', mid))
        elif re.fullmatch(r'(total |net )?(revenue|sales) growth', m) and (y - 1) in (base.get('revenue') or {}):
            A['revenue'].setdefault(y, []).append(('guide', base['revenue'][y - 1] * (1 + mid)))
        c = g.get('consensus')
        if isinstance(c, (int, float)) and k == 'revenue' and ('revenue', y) not in best: A['revenue'].setdefault(y, []).append(('consensus', c))
    for x in (it or {}).get('anchors') or []:
        if not isinstance(x, dict) or not isinstance(x.get('value'), (int, float)) or not CITE.search(str(x.get('source') or '')): continue
        k = _metric(x.get('metric')); y = _FY.match(str(x.get('fy') or '').strip())
        if k and y: A[k].setdefault(int(y.group(1)), []).append((str(x.get('what') or 'named anchor')[:40], x['value']))
    return A


def plausibility(out, base, A):
    """How far an alternative's key outputs sit outside its anchor band. Per metric and forecast year that has an OUTSIDE
    anchor (not only the booked build): 1.0 inside [lowest, highest]; value / highest above; lowest / value below.
    Returns the worst year: {distance, metric, fy, value, anchors, over}; distance None when nothing outside anchors it."""
    worst = None
    for k in ('revenue', 'eps'):
        for y, v in (out.get(k) or {}).items():
            outside = [(n, a) for n, a in A[k].get(y, []) if a and a > 0]
            if not outside or not isinstance(v, (int, float)): continue
            band = outside + ([('booked', base[k][y])] if (base.get(k) or {}).get(y, 0) > 0 else [])
            lo, hi = min(a for _, a in band), max(a for _, a in band)
            dist = float('inf') if v <= 0 else v / hi if v > hi else lo / v if v < lo else 1.0
            if worst is None or dist > worst['distance']:
                worst = dict(distance=round(dist, 3) if dist != float('inf') else 999.0, metric=k, fy=y, value=round(v, 2),
                             anchors=[[n, round(a, 2)] for n, a in band])
    if worst is None: return dict(distance=None, over=False, why='no guide, consensus or named anchor for any forecast year: the screen does not apply')
    worst['over'] = worst['distance'] > PLAUSIBLE_X
    return worst


def _ctx(D, s):
    import model_engine as ME
    p = _path((D, s)); d = _j(p, {}) or {}
    RI = (d.get('model') or {}).get('reconciled_inputs')
    if not isinstance(RI, dict): sys.exit(f'{s} {D}: no model.reconciled_inputs in {p}')
    spot, beta = ME.prior_spot_beta(D, s)
    return p, d, RI, d.get('as_of') or D, spot, beta, ME.set_hash(p)


def _valued(D, s, d, as_of, spot, beta, alts):
    """{id(option): (rule factors, lines of figures that could not be brought up to date, value, its outputs, error or None)}: each option on a copy
    of the set, several copies at once (2026-12-24: one after the other they took 12 of a check's 27 s)."""
    import base64, pickle, pick_write, scoped_finish
    def one(i):
        dv, lines, v, o, wrong = None, [], None, {}, None
        try:
            t, w = pick_write.sized(d, D, s, alts[i])  # the one step that also books it (2026-12-22)
            dv, lines = w['rules'], pick_write.stuck(w['lines'])
            v = _value(t['model']['reconciled_inputs'], as_of, s, spot, beta, o)
        except Exception as e: wrong = str(e)
        return base64.b64encode(pickle.dumps((dv, lines, v, o, wrong))).decode()
    return {id(a): pickle.loads(base64.b64decode(r)) for a, r in zip(alts, scoped_finish._side_by_side(one, len(alts)))}


def size(D, s):
    # RULES 7 (Kilian 2026-12-14, CRDO exempt share: a past-share fit was sized and pick-checked before finish refused it): no
    # sizing on a forecast failure this edit adds or touches; before the gate, on none at all (scoped_finish.for_sizing). scoped_finish.run sets SCOPED_FINISH_ROUND for its build,
    # because it runs the same forecast check itself and lets failures open before a narrow fix stand as info (RULES 28).
    if os.environ.get('SCOPED_FINISH_ROUND') != f'{D}/{s}':
        import forecast_lint, scoped_finish
        F, was_open = scoped_finish.for_sizing(D, s, _j(_path((D, s)), {}) or {})
        for f in was_open: print(f"open before this edit, not a stop: [{f['rule']}] {f['where']}: {str(f['why'])[:200]}", file=sys.stderr)
        if F:
            print(forecast_lint.refusal(D, s, 'judgment_check size', F), file=sys.stderr)
            return [f"forecast check: [{f['rule']}] {f['where']}: {f['why'][:200]}" for f in F]
    p, d, RI, as_of, spot, beta, h = _ctx(D, s)
    import alt_trim  # Kilian card 2026-12-17 'Delete them': an item whose cards are all answered keeps no alternatives (not re-sized)
    alt_trim.trim(d)
    import alt_base  # Kilian 2026-11-25: a typed series patch follows the booked values it copied; one built on moved values is refused
    ab = alt_base.follow(d, D, s)
    import multiple_remark  # 2026-12-02 (COHR f82cf2d): an alternative typed on a re-marked exit multiple rides the same re-mark, or it sizes the re-mark
    multiple_remark.follow_alts(d, s)
    bo = {}; base = _value(RI, as_of, s, spot, beta, bo); utc = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'); n = 0; errs = []
    import pick_write; late = []  # options with a figure that could not be brought up to date
    was = {}  # each alternative's size before this run: card figures copied from it are found by these numbers (link_cards)
    for it in d.get('judgment_alternatives') or []:
        _aids(it)
        for a in it.get('alternatives') or []: was[(str(it.get('item')), a['aid'])] = (a.get('research_target'), a.get('fv_effect_pct'))
    import option_read  # RULES 51 i (Kilian 2026-12-22, INTC foundry card): no target for an option until an independent reader has judged whether it can be true
    for l in option_read.keep_read(D, s, d): print('AFTER ITS ONE READING, tell Kilian in one line: ' + l, file=sys.stderr)
    unread = {id(a) for _, a in option_read.to_read(s, d, option_read.saved(D, s))}
    order = [(a, list(a)) for it in d.get('judgment_alternatives') or [] for kind in ('alternatives', 'rejected_alternatives') for a in it.get(kind) or [] if isinstance(a, dict)]
    was_base = (d.get('judgment_alternatives_sized') or {}).get('base_target')
    mn = minor_drivers(s)  # cut 4: minor drivers' alternatives are not sized (no engine runs)
    valued = _valued(D, s, d, as_of, spot, beta, [a for it in d.get('judgment_alternatives') or [] if str(it.get('item')) not in mn for kind in ('alternatives', 'rejected_alternatives') for a in it.get(kind) or []
                                                  if a.get('patch') and id(a) not in unread and not a.get('rebuild') and not (kind == 'rejected_alternatives' and option_read.state(d, a) == 'fails')])
    for it in d.get('judgment_alternatives') or []:
        if str(it.get('item')) in mn: continue
        A = anchors(d, bo, it)
        for kind in ('alternatives', 'rejected_alternatives'):  # rejected ones are sized too: the screen must confirm them
            for a in it.get(kind) or []:
                for k in ('research_target', 'fv_effect_pct', 'sized', 'size_error', 'plausibility', 'outputs'): a.pop(k, None)
                if not a.get('patch'):
                    a['size_error'] = 'no patch'
                    if kind == 'alternatives': errs.append(f"{it.get('item')}: {a.get('build', '')[:60]}: no patch")
                    continue
                if id(a) in unread:
                    a['size_error'] = 'not read yet: no independent reader has judged whether it can be true, so it gets no target'
                    errs.append(f"{it.get('item')}: {a.get('build', '')[:60]}: {a['size_error']}"); continue
                if kind == 'rejected_alternatives' and option_read.state(d, a) == 'fails': continue  # the reader's reason stands: never valued
                if a.get('rebuild'): a['size_error'] = a['rebuild']; errs.append(f"{it.get('item')}: {a.get('build', '')[:60]}: {a['rebuild']}"); continue  # pick_write.outdate
                dprev = a.pop('derived', None) or {}; dwas = a.pop('derived_was', None) or {}
                try:
                    dv, lines, v, o, wrong = valued[id(a)]  # worked out above, side by side
                    late += [f"{it.get('item')}: {a.get('build', '')[:60]}: {l}" for l in lines]
                    if dv: a['derived'] = dv  # rule-driver factors as computed for this build (quote these, never a hand figure)
                    # the factor's earlier values for this build: text that still quotes one is refused (derived-text, NVDA 2026-11-30)
                    # 2026-12-09 (DY): its own name; reusing `was` replaced the size map link_cards reads, so cards never linked by figures
                    dw = {k: sorted(set((dwas.get(k) or []) + ([dprev[k]] if k in dprev and dprev[k] != v_ else [])) - {v_}) for k, v_ in (dv or {}).items()}
                    if any(dw.values()): a['derived_was'] = {k: x[-8:] for k, x in dw.items() if x}
                    if wrong: raise ValueError(wrong)
                except Exception as e:
                    a['size_error'] = str(e)[:300]; errs.append(f"{it.get('item')}: {a.get('build', '')[:60]}: {str(e)[:200]}"); continue
                a.update(research_target=round(v, 2), fv_effect_pct=round((v / base - 1) * 100, 2), plausibility=plausibility(o, bo, A), outputs=o.get('all'),
                         sized=dict(by='judgment_check.py', set_hash=h, base_target=round(base, 2), utc=utc)); n += 1
    import scoped_finish  # what the forecast check would refuse if an option were booked: marked here, and its card is not written (cards)
    scoped_finish.would_fail(D, s, d, [a for it in d.get('judgment_alternatives') or [] if str(it.get('item')) not in mn for a in it.get('alternatives') or [] if not a.get('size_error')])
    d['judgment_alternatives_sized'] = dict(set_hash=h, base_target=round(base, 2), utc=utc, alternatives=n, booked_outputs=bo.get('all'))
    cl = link_cards(d, was, was_base, round(base, 2), h, utc)  # Kilian 2026-11-25: card figures are copied by code, never by hand
    import card_refresh  # Kilian 2026-12-02 (CRDO: 13 answered cards kept pre-print prose; "it shouldn't take 30-45 minutes"): answered cards' text from the booked set
    cl['answered_cards'] = card_refresh.refresh(d, h, utc) if card_refresh.applies(D, s, RUNS) else f'not rendered: round created before {card_refresh.RENDER_FROM}'
    for a, ks in order:  # keys stay where they were: a second size moved `would_fail` ahead of the figures and the commit was refused (RULES 58, 2026-12-22)
        for k in [k for k in ks if k in a] + [k for k in a if k not in ks]: a[k] = a.pop(k)
    json.dump(d, open(p, 'w'), indent=1)
    if unread: print(to_reader(D, s, d, cards=True), file=sys.stderr)
    print(json.dumps(dict(symbol=s, round=D, base_target=round(base, 2), sized=n, errors=errs, **({'not_up_to_date': late} if late else {}), cards=cl, alt_base=alt_base.lines(ab),
                          cannot_be_booked=[f"{it.get('item')}: {a.get('build', '')[:60]}: {x}" for it in d.get('judgment_alternatives') or [] for a in it.get('alternatives') or [] for x in a.get('would_fail') or []], statement=statement(D, s)), indent=1))
    return errs


def to_reader(D, s, d, names=(), cards=False):
    """How to have the options read that need it, or what to fix in them first."""
    import option_read
    option_read.keep_read(D, s, d); T = option_read.to_read(s, d, option_read.saved(D, s), names, cards)
    late = [f"- {it['item']}: {str(a.get('build'))[:80]}" for it, a in T if option_read.read_here(D, s, d, it) and option_read.state(d, a) in ('unread', 'changed')]
    if late: print('NOT READ AGAIN: these options were written or rewritten after the one reading of this build (Kilian 2026-12-29: "i told you one round and done what is this"). Put each back as it was read, build it as the reader named it (reader_view), or leave it out:\n' + '\n'.join(late), file=sys.stderr)
    U = option_read.unready(D, s, d, names, cards)
    if U: return 'NO BRIEF YET: fix these first; there is one reading a build:\n- ' + '\n- '.join(U)
    B = option_read.briefs(D, s, d, names, cards=cards); return read_first(D, s, B) if B else 'nothing is left to read: one reading a build'


def read_first(D, s, B):
    """B: [(brief, the name of its answer's file)], one a reader."""
    who = 'one fresh agent' if len(B) == 1 else f'{len(B)} fresh agents in one message, one a brief'
    return (f'NOT SIZED: option(s) no independent reader has judged yet. Start {who} (never the thread that wrote them; tell it nothing of what you expect) with: '
            + '; '.join(f'"Read {p} in full and carry it out exactly; it is your whole task."' for p, _ in B)
            + (' Then: ' if len(B) == 1 else ' When all are back: ') + '; '.join(f'python3 {HERE}/judgment_check.py read {D} {s} {RUNS}/{D}/{s}/gate/{f}' for _, f in B) + ', and size again.')


# ---- Card figures copied by code (Kilian 2026-11-25, NVDA rounds 2-3: "why are you still running out of gate rounds") ----
# 15 of NVDA's round 2-3 failures were card option figures and "[re-sized option(s) show the current set (base $X)]" notes kept
# by hand: a note said base $284.11 while the options still sat on $283.88, or the other way round. Now `size` owns them:
#   - every alternative gets a stable id (`aid`); a card option links to its alternative with `alt` (the aid), `alt_build` (the
#     start of the alternative's build text, resolved to `alt` here) or `booked: true` (the booked build, 0.00%);
#   - an option with no link whose figures equal an alternative's size from the last run (or the last base, for the booked
#     option) is linked here once; any other unlinked option keeps the figures Kilian answered on;
#   - linked options and the card's own fv_effect_pct get the engine's figures on every `size`; `sizing` on the card records the
#     base and which options are current / as answered; hand-written base notes are removed from the context (kept under
#     base_notes_removed) and refused by `check` (card-base-note) if written again.
BASE_NOTE = re.compile(r"\s*\[(?:\d{4}-\d\d-\d\d: )?(?:the )?re-sized option\(s\)[^\[\]]*\]|\s*\[Base \$[^\[\]]*\]", re.I)
BASE_CLAIM = re.compile(r"re-sized option\(s\)|\[Base \$|options? (?:are |were )?(?:re-)?sized on (?:the )?base \$", re.I)


def _aids(it):
    """Give every alternative of an item a stable id (aid), kept across re-sizes and re-ordering; one a rejected alternative holds is never given again."""
    al = it.get('alternatives') or []
    used = {str(a.get('aid')) for a in al + [r for r in it.get('rejected_alternatives') or [] if isinstance(r, dict)] if a.get('aid')}
    n = max([int(x[1:]) for x in used if re.fullmatch(r'a\d+', x)] + [0])
    for a in al:
        if not a.get('aid'):
            n += 1; a['aid'] = f'a{n}'
    return {a['aid']: a for a in al}


def _words(t): return set(re.findall(r'[a-z0-9.]+', str(t or '').lower()))


def _same(x, y): return isinstance(x, (int, float)) and isinstance(y, (int, float)) and same.same_printed(x, y)  # as size writes them, == (RULES 54)


def link_cards(d, was, was_base, base, h, utc):
    """Copy the engine's figures onto every card (see the block comment above). Returns a short report."""
    I = _items(d); rep = dict(linked=0, updated=0, as_answered=0, base_notes_removed=0)
    for c in d.get('judgment_calls_for_kilian') or []:
        k = str(c.get('item') or ''); it = I.get(k)
        if it is None: continue
        A = _aids(it); cur, asw = [], []
        for o in c.get('options') or []:
            if not isinstance(o, dict): continue
            if o.get('alt_build') and not o.get('alt'):
                hit = [a for a in A.values() if str(a.get('build') or '').startswith(str(o['alt_build']))]
                if len(hit) == 1: o['alt'] = hit[0]['aid']
            if not o.get('alt') and not o.get('booked') and isinstance(o.get('research_target'), (int, float)):
                hit = [aid for aid in A if _same(was.get((k, aid), (None, None))[0], o['research_target']) and _same(was.get((k, aid), (None, None))[1], o.get('fv_effect_pct'))]
                if len(hit) > 1:  # the same figures on two alternatives: the one whose build shares most words with the option
                    lw = _words(o.get('label')); sc = sorted(((len(lw & _words(A[x].get('build'))), x) for x in hit), reverse=True)
                    hit = [sc[0][1]] if sc[0][0] > sc[1][0] else []
                if len(hit) == 1: o['alt'] = hit[0]; rep['linked'] += 1
                elif _same(o['research_target'], was_base) and _same(o.get('fv_effect_pct'), 0.0): o['booked'] = True; rep['linked'] += 1
            a = A.get(str(o.get('alt'))) if o.get('alt') else None
            if a is not None and isinstance(a.get('fv_effect_pct'), (int, float)):
                if not (_same(o.get('research_target'), a['research_target']) and _same(o.get('fv_effect_pct'), a['fv_effect_pct'])): rep['updated'] += 1
                o['research_target'], o['fv_effect_pct'] = a['research_target'], a['fv_effect_pct']; cur.append(o.get('label'))
            elif a is not None and a.get('rebuild') and not c.get('decided') and str(c.get('status') or 'open').startswith('open'): o.pop('research_target', None); o.pop('fv_effect_pct', None)  # no figure until it is typed again
            elif o.get('booked') is True:
                if not (_same(o.get('research_target'), base) and _same(o.get('fv_effect_pct'), 0.0)): rep['updated'] += 1
                o['research_target'], o['fv_effect_pct'] = base, 0.0; cur.append(o.get('label'))
            elif isinstance(o.get('research_target'), (int, float)) or isinstance(o.get('fv_effect_pct'), (int, float)):
                asw.append(o.get('label')); rep['as_answered'] += 1
        fe = c.get('fv_effect_pct'); a = A.get(str(c.get('alt'))) if c.get('alt') else None
        if a is None and isinstance(fe, (int, float)):  # the card's own number: the alternative it was sized on (its effect printed as the card prints it, RULES 54)
            near = [aid for aid in A if isinstance(was.get((k, aid), (None, None))[1], (int, float)) and same.same_rounded(was[(k, aid)][1], repr(float(fe)))]
            if near: c['alt'] = sorted(near)[0]; a = A[c['alt']]  # two alternatives with the same effect: the first id
        if a is not None and isinstance(a.get('fv_effect_pct'), (int, float)): c['fv_effect_pct'] = a['fv_effect_pct']
        for f in ('context',):
            t = c.get(f)
            if isinstance(t, str) and BASE_NOTE.search(t):
                c.setdefault('base_notes_removed', []).extend(m.group(0).strip() for m in BASE_NOTE.finditer(t))
                c[f] = BASE_NOTE.sub('', t).strip(); rep['base_notes_removed'] += 1
        c['sizing'] = dict(by='judgment_check.py', base_target=base, set_hash=h, utc=utc, current=cur, as_answered=asw)
    return rep


KEY_MOVE_PCT = 5.0  # Kilian's card line: an alternative that moves the research target (12m) by more than 5% is carded


def minor_drivers(s):
    """Cut 4 (Kilian card 2026-12-15 'All three (4, 5, 6)', usage): drivers whose whole forecast path, moved across its measured
    historical range (driver_sensitivity/sens.py, data/driver_sensitivity.json move_pct), moves the research target (12m) by 5% or less
    cannot produce a card, so they need no evidence-based alternatives and their alternatives are not sized or checked.
    A driver with no measured range is not minor (alternatives still required)."""
    try: rows = (__import__('shared_json').load(os.path.join(HERE, 'data', 'driver_sensitivity.json')).get('names') or {}).get(s, {}).get('rows') or []
    except Exception: return set()
    return {r['driver'] for r in rows if isinstance(r, dict) and r.get('driver') and isinstance(r.get('move_pct'), (int, float))
            and abs(r['move_pct']) <= KEY_MOVE_PCT}


def _items(d):
    return {str(it.get('item')): it for it in d.get('judgment_alternatives') or [] if it.get('item')}


def _texts(d):
    m = d.get('model') or {}; RI = m.get('reconciled_inputs') or {}
    out = [('model.reasoning', m.get('reasoning')), ('fair_value.reason', (d.get('fair_value') or {}).get('reason')),
           ('summary', d.get('summary'))]
    out += [(f"guidance_check {g.get('metric', '')} {g.get('period', '')}", g.get('why')) for g in RI.get('guidance_check') or [] if isinstance(g, dict)]
    out += [(f"judgment call {i}", c.get('why')) for i, c in enumerate(d.get('judgment_calls_for_kilian') or [])]
    return [(w, t) for w, t in out if isinstance(t, str)]


def _small_bigger(D, s, d, RI, item, row):
    """small_flag.bigger for one card row (the small-flag rule (small_flag.py)): same-period alternatives of `item` moving >= 0.5%; [] when none or
    when the row names no period."""
    import model_engine as ME, small_flag as SF
    it = _items(d).get(str(item)) or {}; al = it.get('alternatives') or []
    if not al or SF.row_periods(RI, row) is None: return []
    spot, beta = ME.prior_spot_beta(D, s); ctx = (d.get('as_of') or D, s, spot, beta)
    return SF.bigger(RI, al, set(), row, ctx, None, (d, D)) or []


def _small_route(D, s, row):
    """True when small_flag.py can note this gate row (a row flagged unsupported / trend_only / back_solved). A small card on any
    other row (a date only Kilian can state, an engine finding fixed in code) has no note route, so refusing it dead-ends the round
    (AMZN 12-02: no card and no note for three rows)."""
    try:
        import small_flag as SF
        SF.RUNS = RUNS
        return any(SF._row_match(row, f) for f in SF.flagged_rows(D, s))
    except Exception: return True  # unknown: keep the refusal (the stricter side)


def check(D, s, d=None, lint=True):
    import model_engine as ME
    p = _path((D, s)); d = d or _j(p, {}) or {}
    RI = (d.get('model') or {}).get('reconciled_inputs') or {}
    if not RI: return [dict(rule='no-set', where=p, why='no model.reconciled_inputs')]
    h = ME.set_hash(p); I = _items(d); V = []
    if lint:  # RULES 7 (Kilian 2026-12-14): the whole forecast check, not only its guide-use part (scoped_finish runs it itself: lint=False)
        import forecast_lint
        V += [dict(rule='forecast-lint', where=f['where'], why=f"[{f['rule']}] {f['why']} (key {f['key']})") for f in forecast_lint.round_fail(D, s)]
    import rule_drivers  # Kilian 2026-11-25: a factor a rule defines is computed by code, in the booked set and under every alternative
    V += rule_drivers.problems(d)
    import alt_base  # Kilian 2026-11-25 (NVDA acie alternatives kept a copy of the 11-17 booked series through three rounds)
    V += alt_base.problems(d, D, s)
    import multiple_remark  # 2026-12-02 (COHR f82cf2d): a typed alternative on a re-marked leg not on tonight's re-mark sizes the re-mark itself
    V += multiple_remark.alt_problems(d, s)
    import estimate_check  # RULES 46 (Kilian 2026-12-09 NFLX card B): no alternative or card option drops a known item for lack of a source
    V += estimate_check.card_problems(d)
    import relative_dates  # RULES 47 (Kilian 2026-12-10, INTC): a quoted relative date resolved on its call date, written beside the quote, placed there
    V += relative_dates.card_problems(d)
    import share_check  # RULES 50 (Kilian 2026-12-10, NVDA TPU-vs-ACIE card): no alternative or card option sized by an unsourced round share or one-period ratio
    V += share_check.card_problems(d)
    import zero_move  # RULES 51 (Kilian 2026-12-10, META 0.00% card / T company-wide option / DY margin card): zero-move cards traced and decided, no wrong option, each option's quantity
    V += zero_move.problems(D, s, d)
    need = [x['id'] for x in RI.get('drivers') or [] if x.get('id') and (x.get('basis') or 'estimate') != 'reported']
    need += [r['input'] for r in RI.get('inputs_detail') or [] if r.get('input') and r.get('basis') == 'judgment']
    mn = minor_drivers(s)  # cut 4: no alternatives needed on drivers that cannot move the target past the card line
    for k in need:
        if k in mn: continue
        if k not in I: V.append(dict(rule='unlisted', where=k, why='judgment-based driver/input with no judgment_alternatives entry (list the evidence-based ways to build it, or why_none)'))
    import option_read  # RULES 51 i
    V += [dict(rule='option-reading', where=k, why=w) for k, w in option_read.set_problems(D, s, d)]
    over, weak = {}, {}  # RULES 4: a big call is Kilian's, with good options: one over 5% that is good, or that nobody has judged, needs a card; weak ones alone need a good one built
    for k, it in I.items():
        if k in mn: continue  # cut 4: a minor driver's alternatives are neither required nor checked
        al = it.get('alternatives') or []
        if not al and not it.get('settled'):  # settled: every card on it answered, alternatives removed and rejected builds kept as one-line notes by alt_trim (Kilian 2026-12-17)
            w = (it.get('why_none') or '').strip()
            if not w: V.append(dict(rule='no-alternatives', where=k, why='no alternatives and no why_none naming the evidence that pins it'))
            continue
        rsc = zero_move.row_scope(zero_move._row_def(d, k))  # the basis / product the row books (RULES 51)
        for a in al:
            b = (a.get('build') or '')[:70]
            # Kilian 2026-12-14 CRDO card 2: an optical-module teardown multiple, cited in the set, was listed as an alternative on the
            # copper-cable row, sized past 5% and so forced onto a card. A source on another product or basis supports no build of
            # this row: it goes under rejected_alternatives with its `mismatch` and is never sized for a card (RULES 51, 55).
            if a.get('mismatch'):
                V.append(dict(rule='mismatch-listed', where=f'{k}: {b}', why='an alternative with a `mismatch` (source on another product or basis) '
                              'is listed: move it to rejected_alternatives; it is never carded (RULES 51)')); continue
            bt = str(a.get('build') or ''); tr = zero_move.transferred(rsc, bt)
            wr = (zero_move.wrong_options({'product': rsc['product']}, [('', bt)]) if rsc.get('product') else []) + \
                ([('', f'the build takes "{tr}" from another product than the row ({rsc["product"]}):')] if tr else []) + \
                zero_move.self_wrong([('', f"{bt} {a.get('why') or ''}")])
            if wr:
                V.append(dict(rule='wrong-source-listed', where=f'{k}: {b}', why=wr[0][1].replace('convert it to the row basis or drop it', '')
                              + ' -> convert it to the row\'s basis, or move it to rejected_alternatives with `mismatch` {source, row} and a '
                              '`rejected` reason; a wrong-source alternative is never sized onto a card (RULES 51, Kilian 2026-12-14 CRDO)')); continue
            for did, olds in (a.get('derived_was') or {}).items():  # Kilian 2026-11-30 (NVDA 'Floor with inventory' text kept k = 1.5586 after the build moved it to 1.5910)
                cur = (a.get('derived') or {}).get(did); txt = str(a.get('build') or '')
                for old in olds if isinstance(cur, (int, float)) else []:
                    for dp in (6, 5, 4):
                        f = f'{old:.{dp}f}'
                        if f != f'{cur:.{dp}f}' and re.search(r'(?<![\d.])' + re.escape(f) + r'(?!\d)', txt):
                            V.append(dict(rule='derived-text', where=f'{k}: {b}', why=f"the build text quotes {did} = {f}, an earlier value of the factor the rule computes for this build; it is now {cur:.{dp}f} (`derived`): quote that, or leave the figure out")); break
                    else: continue
                    break
            if not CITE.search(str(a.get('source') or '')): V.append(dict(rule='no-source', where=f'{k}: {b}', why='alternative has no src id or URL in `source`'))
            if a.get('size_error'): V.append(dict(rule='size-error', where=f'{k}: {b}', why=a['size_error'])); continue
            sz = a.get('sized') or {}
            if sz.get('by') != 'judgment_check.py' or not isinstance(a.get('fv_effect_pct'), (int, float)):
                V.append(dict(rule='unsized', where=f'{k}: {b}', why=f'not engine-sized: run python3 {HERE}/judgment_check.py size {D} {s}')); continue
            if sz.get('set_hash') != h:
                V.append(dict(rule='stale', where=f'{k}: {b}', why=f'set changed since sizing: re-run python3 {HERE}/judgment_check.py size {D} {s}')); continue
            pl = a.get('plausibility') or {}
            if pl.get('over'):
                V.append(dict(rule='implausible-listed', where=f'{k}: {b}', why=f"{pl['metric']} FY{pl['fy']} {pl['value']} sits {pl['distance']:.2f}x outside every anchor "
                              f"({', '.join(f'{n} {v}' for n, v in pl['anchors'])}), past the {PLAUSIBLE_X}x line (Kilian 2026-11-18): move it to "
                              f"rejected_alternatives with a `rejected` reason; it is never carded"))
                continue
            if abs(a['fv_effect_pct']) > CARD_PCT:
                (weak if (option_read.grade(d, a) or {}).get('view') == 'weak' else over).setdefault(k, []).append(a)
        for a in it.get('rejected_alternatives') or []:  # rule 2: never cut an evidence-based alternative only because it is large
            b = (a.get('build') or '')[:70]; pl = a.get('plausibility') or {}; sz = a.get('sized') or {}
            if not (a.get('rejected') or '').strip():  # Kilian 2026-12-21 "GET RID OF THEM": no minimum length
                V.append(dict(rule='rejected-no-reason', where=f'{k}: {b}', why='`rejected` missing: name the anchors, how far outside, and why the build does not fit'))
            if a.get('mismatch') is not None:  # rejected for its source's product / basis, not its size: no plausibility screen (RULES 51)
                mm = a['mismatch'] if isinstance(a['mismatch'], dict) else {}
                src_, row_ = (' '.join(str(mm.get(x) or '').lower().split()) for x in ('source', 'row'))
                if not src_ or not row_ or src_ == row_:
                    V.append(dict(rule='rejected-mismatch-incomplete', where=f'{k}: {b}', why='`mismatch` needs {source: what the source covers, '
                                  'row: what the row books}, two different descriptions (e.g. "800G optical module BOM" vs "copper AEC revenue")'))
                continue
            if a.get('reading') and option_read.state(d, a) in ('fails', 'changed'): continue  # judged on whether it can be true, not its size (a changed one: option-reading above)
            if sz.get('by') != 'judgment_check.py' or sz.get('set_hash') != h:
                V.append(dict(rule='rejected-unscreened', where=f'{k}: {b}', why=f'not screened on this set (needs a patch): run python3 {HERE}/judgment_check.py size {D} {s}')); continue
            if not pl.get('over'):
                d_ = pl.get('distance')
                V.append(dict(rule='rejected-plausible', where=f'{k}: {b}', why=(f'{d_:.2f}x outside its anchors, inside the {PLAUSIBLE_X}x line' if d_ else pl.get('why', 'no outside anchor'))
                              + ': an evidence-based alternative cannot be rejected for its size (rule 4); list it under alternatives and size it'))
    cards = d.get('judgment_calls_for_kilian') or []
    for i, c in enumerate(cards):
        k = str(c.get('item') or ''); q = (c.get('question') or '')[:70]
        if k not in I: V.append(dict(rule='card-no-item', where=f'card {i}: {q}', why='card has no `item` matching a judgment_alternatives entry')); continue
        if I[k].get('settled') and not _card_open(c): continue  # answered card on a settled item keeps the figures Kilian answered on (alt_trim)
        eff = [a['fv_effect_pct'] for a in I[k].get('alternatives') or [] if isinstance(a.get('fv_effect_pct'), (int, float))]
        fe = c.get('fv_effect_pct')
        if not isinstance(fe, (int, float)) or not any(same.same_rounded(e, repr(float(fe))) for e in eff):  # the card's figure IS a sized effect at its printed decimals (RULES 54)
            V.append(dict(rule='card-not-sized', where=f'card {i}: {q}', why=f'fv_effect_pct {fe} is not one of the engine-sized effects for {k}: {eff}'))
    u_ = _j(os.path.join(RUNS, D, s, 'update.json'), {}) or {}  # cards carried from the base round keep their typed legacy figures
    carried_q = {str(x.get('question')) for x in ((_j(_path((u_['base'], s)), {}) or {}).get('judgment_calls_for_kilian') or [])} if u_.get('base') else set()
    base_state = {str(x.get('question')): card_state(x) for x in ((_j(_path((u_['base'], s)), {}) or {}).get('judgment_calls_for_kilian') or []) if isinstance(x, dict)} if u_.get('base') else {}
    for i, c in enumerate(cards):  # Kilian 2026-11-25: card figures and base notes are written by `size`, never by hand
        k = str(c.get('item') or ''); q = (c.get('question') or '')[:70]
        if k not in I: continue
        A = {str(a.get('aid')): a for a in I[k].get('alternatives') or [] if a.get('aid')}; z = c.get('sizing') or {}
        for f in ('context', 'why', 'recommendation'):
            m = BASE_CLAIM.search(c.get(f) or '') if isinstance(c.get(f), str) else None
            if m: V.append(dict(rule='card-base-note', where=f'card {i} {f}: {q}', why=f'"{m.group(0)}": a note on which base the options are sized on is written by code '
                                f'(the card\'s `sizing`), never by hand: delete it and run python3 {HERE}/judgment_check.py size {D} {s}'))
        for f, ph in rec_prior(c):  # RULES 53
            V.append(dict(rule='card-rec-prior', where=f'card {i} {f}: {q}', why=f'"{ph}": a recommendation rests on the evidence '
                          f'and the sizing that make the option win, never on an earlier pick or on deferring to one (RULES 53)'))
        for j, o in enumerate(c.get('options') or []):
            if not isinstance(o, dict): continue
            lb = (o.get('label') or '')[:50]; a = A.get(str(o.get('alt'))) if o.get('alt') else None
            m = BASE_CLAIM.search(o.get('reasoning') or '') if isinstance(o.get('reasoning'), str) else None
            if m: V.append(dict(rule='card-base-note', where=f'card {i} option {j} {lb}', why=f'"{m.group(0)}": base notes are written by code (`sizing`); delete it and re-run size'))
            if o.get('alt') and a is None and not _card_open(c) and any(x.get('aid') == o['alt'] and x.get('reading') for x in I[k].get('rejected_alternatives') or []): continue  # a reader failed it and the card is closed
            if o.get('alt') and a is None:
                V.append(dict(rule='card-option-link', where=f'card {i} option {j} {lb}', why=f"`alt` {o.get('alt')!r} is not an alternative id of {k} (ids: {', '.join(sorted(A)) or 'none: run size'})"))
            elif a is not None and isinstance(a.get('fv_effect_pct'), (int, float)) and not (_same(o.get('research_target'), a.get('research_target')) and _same(o.get('fv_effect_pct'), a['fv_effect_pct'])):
                V.append(dict(rule='card-option-stale', where=f'card {i} option {j} {lb}', why=f"shows {o.get('research_target')} / {o.get('fv_effect_pct')}% but its alternative {o['alt']} is sized "
                              f"{a.get('research_target')} / {a['fv_effect_pct']}%: run python3 {HERE}/judgment_check.py size {D} {s} (it copies the figures; never type them)"))
            elif o.get('booked') is True and z.get('base_target') is not None and not (_same(o.get('research_target'), z['base_target']) and _same(o.get('fv_effect_pct'), 0.0)):
                V.append(dict(rule='card-option-stale', where=f'card {i} option {j} {lb}', why=f"the booked option shows {o.get('research_target')} / {o.get('fv_effect_pct')}% but the base is {z['base_target']}: re-run size"))
            elif _card_open(c) and a is None and o.get('booked') is not True and (isinstance(o.get('research_target'), (int, float)) or isinstance(o.get('fv_effect_pct'), (int, float))):
                V.append(dict(rule='card-option-unlinked', where=f'card {i} option {j} {lb}', why='an option of an open card shows a figure that no code wrote (answered cards keep the figures Kilian answered on; this card has no answer on record): link it to its alternative '
                              f'(`alt_build`: the start of that alternative\'s build text, or `alt`: its aid) or mark the booked build `booked: true`, drop the typed research_target / '
                              f'fv_effect_pct, and run python3 {HERE}/judgment_check.py size {D} {s}'))
    for i, c in enumerate(cards):  # Kilian 2026-11-30: every card says whether he answered it; code never guesses
        if isinstance(c, dict) and card_state(c) == 'unknown':
            V.append(dict(rule='card-status', where=f"card {i}: {str(c.get('question'))[:70]}",
                          why="no record of whether Kilian answered this card. Find it in the thread and record it: answered -> `decided`: {by: 'Kilian', card: '<cmsg id of "
                              "the card or his message>', chose: '<the option label he picked>', utc}; withdrawn -> `status`: 'withdrawn: <why>'; still waiting on him -> "
                              "`status`: 'open' with `posted`: {card: '<cmsg id>', utc}; listed but never posted -> `status`: 'not posted: <why>' (its options must then be "
                              "linked and current like any open card). Never mark a card decided without the card id and the label he chose"))
        d_ = c.get('decided') if isinstance(c, dict) else None
        if isinstance(c, dict) and not d_ and card_state(c) == 'decided' and (card_answer(c) or {}).get('chose') and not any(c.get(k) for k in ANSWER_KEYS) and not str(c.get('status') or '').strip():
            d_ = card_answer(c)  # a traced answer is held to the same form: the pick must be one of this card's option labels
            if not any(str(d_.get('chose')).lower()[:25] in str(o.get('label') or '').lower() or str(o.get('label') or 'zz').lower()[:25] in str(d_.get('chose')).lower() for o in c.get('options') or [] if isinstance(o, dict)):
                V.append(dict(rule='card-status', where=f"card {i}: {str(c.get('question'))[:70]}", why=f"data/card_answers.json pick {str(d_.get('chose'))[:50]!r} is not one of this card's option labels (the options changed since he answered: re-ask, or record `status`)"))
            d_ = None
        if isinstance(d_, dict) and base_state.get(str(c.get('question'))) != 'decided':  # an answer first recorded in this round names the card and the pick
            lab = [str(o.get('label') or '') for o in c.get('options') or [] if isinstance(o, dict)]
            ch = str(next((d_[k] for k in ('chose', 'chosen', 'choice', 'option', 'pick', 'picked') if d_.get(k)), '')).strip()
            if not ch or not any(ch.lower()[:25] in x.lower() or x.lower()[:25] in ch.lower() for x in lab if x):
                V.append(dict(rule='card-status', where=f"card {i}: {str(c.get('question'))[:70]}", why=f'`decided.chose` ({ch[:50]!r}) must be one of the card\'s option labels (the label he picked)'))
    import decision_proof  # Kilian 2026-12-21 ("you started lying anyways"): a new record that he decided is proven from the server's copy of his tap, and the set books what he tapped
    for i_, why in decision_proof.record_problems(D, s, d, decision_proof.new_indexes(D, s, d)):
        V.append(dict(rule='decision-proof', where=f"card {i_}: {str((cards[i_] if isinstance(i_, int) and 0 <= i_ < len(cards) else {}).get('question') or '')[:70]}", why=why))
    for why in decision_proof.card_answer_problems_for_set(s, d): V.append(dict(rule='decision-proof', where='data/card_answers.json', why=why))
    import card_refresh  # Kilian 2026-12-02: an answered card's text is the code's render of the booked set, never typed
    if card_refresh.applies(D, s, RUNS): V += card_refresh.problems(d)
    T = street_table(D, s, d) if cards else None  # RULES.md 25 (Kilian 2026-11-24): revenue / EPS cards show the Street figure per year
    for i, c in enumerate(cards): V += card_problems(i, c, d, T)
    for i, c in enumerate(cards):  # the small-flag rule (small_flag.py) (Kilian 2026-11-18 "Skip under 0.5%, note it"): no card for a tiny gate-flagged path
        row = next((v for k, v in c.items() if re.fullmatch(r'gate_r\d+_row', str(k))), None)
        fe = [o.get('fv_effect_pct') for o in c.get('options') or [] if isinstance(o, dict)]
        if row and fe and not str(c.get('status') or '').lower().startswith('decided') and all(isinstance(e, (int, float)) and abs(e) < SMALL_FLAG_PCT for e in fe) \
                and _small_route(D, s, row):  # 2026-12-03 (AMZN 12-02): only a row small_flag.py can note; any other row keeps its card
            # 11-19 (AVGO "non_ai_rev FY28-FY29"): if an alternative for the row's own period moves >= 0.5% (small_flag.bigger, same
            # test the note check uses), it is no note; that alternative is no option for being there (RULES 4)
            if _small_bigger(D, s, d, RI, c.get('item'), row): continue
            V.append(dict(rule='small-flag-card', where=f"card {i}: {(c.get('question') or '')[:70]}",
                          why=f'every option moves the target < {SMALL_FLAG_PCT}% on a gate-flagged row ({str(row)[:80]}): run python3 {HERE}/small_flag.py '
                              f'suggest {D} {s}; fix the model if it does not feed forward, else note it (small_flag_notes + small_flag.py accept), no card'))
    carded = {str(c.get('item')) for c in cards}
    say = lambda al: '; '.join(f"{a.get('build', '')[:60]} -> {a['fv_effect_pct']:+.1f}% ({a['research_target']})" for a in al)
    for k, it in I.items():
        if k in over or k in mn: continue
        g = [a for a in option_read.good(d, it) if isinstance(a.get('fv_effect_pct'), (int, float)) and (a.get('sized') or {}).get('set_hash') == h]
        e = [1 + a['fv_effect_pct'] / 100 for a in g]
        if e and (max(e) / min(e) - 1) * 100 > CARD_PCT: over[k] = g
    for k, al in over.items():
        if k not in carded:
            V.append(dict(rule='uncarded-over-5', where=k, why=say(al) + ': a big call is Kilian\'s: card it with good options and one recommended (judgment_calls_for_kilian, RULES 4)'))
    asked = {str(c.get('item')) for c in cards if _card_open(c) and isinstance(c.get('posted'), dict) and c['posted'].get('card')}  # in front of him; one only typed here offers him nothing yet
    for k, al in weak.items():
        if k in over or k in asked or not option_read.no_good(d, I[k]): continue  # two good ones close together: no big call
        if all(any(option_read.answered(d, a, c) for c in cards if str(c.get('item')) == k) for a in al): continue  # his answer covers what he was shown, as it was shown
        w = option_read.build_next(D, s, d, I[k])
        if w: V.append(dict(rule='no-good-option', where=k, why=f'{say(al)}: a big call, and the reader finds every option over {CARD_PCT}% weak. {w[:1].upper()}{w[1:]}'))
    for w, t in _texts(d):
        m = LOOSE.search(t)
        if m: V.append(dict(rule='loose-claim', where=w, why=f'"{m.group(0)[:160]}": the claim must be about the sized evidence-based alternatives (use `judgment_check.py statement`)'))
    return V


SRC_IDS = re.compile(r'\bsrcs?\.?\s*#?((?:\d+\s*(?:[-\u2013]\s*\d+)?\s*(?:,\s*|and\s+)?)+)', re.I)  # as run_digest.SRC_REF


def _src_ids(r):
    """`src 13`, `src 1, 12-16`, `srcs 4 and 7` -> [13], [1, 12, 13, 14, 15, 16], [4, 7]."""
    out = []
    for g in SRC_IDS.findall(r):
        for a, b in re.findall(r'(\d+)(?:\s*[-\u2013]\s*(\d+))?', g):
            a = int(a); out += list(range(a, int(b) + 1)) if b and int(b) >= a else [a]
    return out


def _resolve(refs, d):
    """Each source behind an option: ('url', link), ('file', project-file path, no public link) or ('bad', why).
    `src N` is 1-based (src 1 = sources[0], as run_digest numbers them) and resolves to sources[N-1] ONLY. Before 2026-11-16 a
    src whose entry had no http URL fell through to sources[N] and returned the next source's link (SPCX 11-15: src 13, the
    uploaded Morgan Stanley digest, showed the Hund-Monk-Tice paper)."""
    S = d.get('sources') or []; out = []
    for r in refs if isinstance(refs, list) else [refs]:
        ids = [r] if isinstance(r, int) and not isinstance(r, bool) else None
        r = str(r or '')
        out += [('url', u) for u in re.findall(r'https?://\S+', r)] if ids is None else []
        for j in ids if ids is not None else _src_ids(r):
            x = S[j - 1] if 0 < j <= len(S) else None
            if not isinstance(x, dict): out.append(('bad', f'src {j}: no such entry in `sources` ({len(S)} listed)')); continue
            u = str(x.get('url') or x.get('path') or '').strip()
            if u.startswith('file://'): u = u[len('file://'):]
            if u.startswith(('http://', 'https://')): out.append(('url', u))
            elif u and not re.match(r'\w+://', u):
                fp = u if u.startswith('/') else '/mnt/project-files/' + u.lstrip('./')
                out.append(('file', f"{fp} (src {j}, {str(x.get('title') or 'project file')[:80]}: no public link)"))
            else: out.append(('bad', f"src {j} ({str(x.get('title') or '')[:60]}): no URL or project-file path in `sources`"))
    return out


def _urls(refs, d):
    """Links behind an option's `sources`: URLs as given, `src N` resolved to sources[N-1] only, and project-file paths
    (uploads with no public link) marked as such. Never a neighboring source's link."""
    return [v for k, v in _resolve(refs, d) if k != 'bad']


FIT_WORDS = re.compile(r"\b(?:slope|OLS|regression|through the origin|drift term|fitted|fit over|y/y pairs)\b", re.I)


def _alt_of(d, c, o):
    """The judgment alternative an option is sized on (its alt_build prefix inside the card's item), or None."""
    pre = o.get('alt_build')
    if not pre: return None
    it = next((j for j in d.get('judgment_alternatives') or [] if j.get('item') == c.get('item')), None) or {}
    return next((a for a in it.get('alternatives') or [] if str(a.get('build', '')).startswith(pre)), None)


def fit_problems(c, d, w):
    """Options built from a statistical fit (Kilian 2026-12-15, INTC client-margin card: "identify what is wrong with your cards, fix it,
    permanently"). That card had (1) one option on an OLS-with-drift slope and another on a through-origin slope, so the options differed
    by method, not evidence (RULES 54: computed the same way); (2) the fitted 0.59 booked as 60% (RULES 50: no picked number); (3) the 60%
    option sized on a different build (the CFO's high end) than the fit its text described; (4) the recommendation on the mixed 2025-26
    window while the context said 2027 is a revenue-down year, which the decline quarters measure. Each option whose text describes a fit
    carries `fit` {method, sample, regime, n, value, booked_value}; its alternative carries the same `fit`; every fit option on a card uses
    one method; booked_value == value; a percent in the label is the value; a card with `forecast_regime` recommends the fit option of
    that regime when it has one."""
    V = []; F = []
    for j, o in enumerate(c.get('options') or []):
        if not isinstance(o, dict): continue
        lb = str(o.get('label') or '')[:50]; f = o.get('fit')
        if not isinstance(f, dict):
            if FIT_WORDS.search(str(o.get('reasoning') or '')) and not o.get('booked'):
                V.append(dict(rule='card-fit-missing', where=f'{w} option {j} {lb}', why='the option describes a fit but carries no `fit` {method, sample, regime, n, value, booked_value}: '
                              'record it so the card is checked for one method and an unrounded booked value'))
            continue
        F.append((j, o, f))
        miss = [k for k in ('method', 'sample', 'regime', 'value', 'booked_value') if f.get(k) in (None, '')]
        if miss: V.append(dict(rule='card-fit-incomplete', where=f'{w} option {j} {lb}', why=f'`fit` lacks {", ".join(miss)}'))
        if f.get('booked_value') != f.get('value'):
            V.append(dict(rule='card-fit-rounded', where=f'{w} option {j} {lb}', why=f"booked {f.get('booked_value')} is not the fitted {f.get('value')}: book the fit itself (RULES 50, no picked number)"))
        m = re.match(r'\s*(\d+(?:\.\d+)?)%', str(o.get('label') or ''))
        if m and isinstance(f.get('value'), (int, float)):
            dec = len(m.group(1).split('.')[1]) if '.' in m.group(1) else 0
            if m.group(1) != f"{f['value'] * 100:.{dec}f}":
                V.append(dict(rule='card-fit-label', where=f'{w} option {j} {lb}', why=f"label says {m.group(1)}% but the fit is {f['value'] * 100:.4g}%"))
        a = _alt_of(d, c, o)
        if a is None or a.get('fit') != f:
            V.append(dict(rule='card-fit-alt', where=f'{w} option {j} {lb}', why='the alternative this option is sized on does not carry the same `fit`: the research target must come from the build the text describes'))
    meth = {str(f.get('method')) for _, _, f in F}
    if len(meth) > 1:
        V.append(dict(rule='card-fit-methods', where=w, why=f"options use different estimators ({', '.join(sorted(meth))}): compute every fit option the same way so they differ by evidence, not method (RULES 54)"))
    rg = c.get('forecast_regime'); rec = str(c.get('recommendation') or '')
    if rg and any(f.get('regime') == rg for _, _, f in F):
        ro = next((o for _, o, _ in F if str(o.get('label')) == rec), None)
        if ro is None or ro['fit'].get('regime') != rg:
            V.append(dict(rule='card-fit-regime', where=w, why=f"the forecast is a {rg} regime and a fit option measures that regime, but the recommendation is not it: recommend on the evidence for the regime the forecast is in"))
    return V


def card_problems(i, c, d, T=None):
    """Kilian 2026-11-10: "when you give me cards relevant to valuations i need you to give full context as well as the sources +
    reasoning supporting each". A card needs `context` (what the input is, what the set books and why it is a call) and options
    as {label, reasoning, sources}: each option's own case and at least one link (a URL, or a src id that resolves to one)."""
    q = (c.get('question') or '')[:70]; w = f'card {i}: {q}'; V = []
    if not WORDS.search(c.get('context') or ''):
        V.append(dict(rule='card-no-context', where=w, why=f'`context` missing: say what the input is, what the set books and on what evidence, and why it is a call'))
    ops = c.get('options') or []
    if len(ops) < 2: V.append(dict(rule='card-options', where=w, why='a card needs at least two options'))
    for j, o in enumerate(ops):
        if not isinstance(o, dict):
            V.append(dict(rule='card-option-bare', where=f'{w} option {j}', why=f'bare option "{str(o)[:60]}": write {{label, reasoning, sources, research_target, fv_effect_pct}}')); continue
        lb = (o.get('label') or '')[:50]
        if not WORDS.search(o.get('reasoning') or ''):
            V.append(dict(rule='card-option-no-reasoning', where=f'{w} option {j} {lb}', why=f'`reasoning` missing: the case for this option'))
        if _card_open(c) and not WORDS.search(str(o.get('pick_if') or '')):  # Kilian 2026-12-09 (INTC DCAI): options reconcilable with each other
            V.append(dict(rule='card-option-no-pick-if', where=f'{w} option {j} {lb}', why='`pick_if` missing: the catalyst or evidence that would make a '
                          'rational forecaster choose this option over the others; interpret any vague source phrase it rests on ("take a while" = how long, could it be a delay)'))
        R = _resolve(o.get('sources'), d)
        for k, why in R:
            if k == 'bad': V.append(dict(rule='card-option-bad-src', where=f'{w} option {j} {lb}', why=why + ': fix the id or the `sources` entry'))
        if not any(k != 'bad' for k, _ in R):
            V.append(dict(rule='card-option-no-link', where=f'{w} option {j} {lb}', why='no source link: give a URL, a src id that resolves to one in `sources`, or a project-file path for an upload'))
    V += fit_problems(c, d, w) if _card_open(c) else []
    if T is not None and _card_open(c):  # RULES.md 25 (Kilian 2026-11-24, APP: no card showed the Street figure)
        cv = covered(d, c)
        if cv is None:
            V.append(dict(rule='card-street-unsized', where=w, why='alternatives sized before engine outputs were stored: re-run judgment_check.py size so the card knows which years it covers'))
        elif cv:
            have = {(r['metric'], r['fy']): r for r in T.get('rows') or []}
            miss = sorted(f'{k} {y}' for k, y in cv if (k, y) in have and have[(k, y)]['status'] == 'missing')
            if miss: V.append(dict(rule='card-no-street', where=w, why=f"the card moves {', '.join(miss)} but the set has no consensus row for it: add reference.consensus "
                                   '(or a none_found row when no one publishes that year) so the card shows the Street figure (consensus_gap.py)'))
            if T.get('error'): V.append(dict(rule='card-no-street', where=w, why=f"Street table failed ({T['error']}): fix it before the card goes out"))
    return V


def _unbookable(D, s, d, c):
    """Why the card can't go to Kilian: ['label: why'] of options the project refuses (the forecast check would refuse them once picked, or no independent
    reader holds them), and what makes it no choice between good options (option_read.choice_problems)."""
    import option_read, scoped_finish
    option_read.keep_read(D, s, d); it = _items(d).get(str(c.get('item'))) or {}; A = {x.get('aid'): x for x in option_read._alts(it)}
    on = [(o.get('label', ''), A[o['alt']]) for o in c.get('options') or [] if isinstance(o, dict) and A.get(o.get('alt'), {}).get('patch')]
    scoped_finish.would_fail(D, s, d, [a for _, a in on])
    old = [] if option_read.posted(D, s, c) or it and option_read.read_here(D, s, d, it) else [f"{lb}: read before readers held each cut and raise against its source's words (judgment_check.py brief {D} {s} {json.dumps(str(c.get('item')))})"
                                                  for lb, a in on if option_read.state(d, a) == 'holds' and 'steps' not in a['reading']]
    return old + [f'{lb}: {x}' for lb, a in on for x in option_read.problems(d, it, a) + ([a['rebuild']] if a.get('rebuild') else []) + (a.get('would_fail') or [])] + (option_read.choice_problems(D, s, d, it, c) if on else [])


def _known(D, s, d, c):
    import scoped_finish
    return scoped_finish.known_failures(D, s, d, c)


def cards(D, s, gate=True):
    """Markdown for each card, posted in the thread beside the decision card (the card itself holds one line per option).
    SHORT FORM (Kilian 2026-12-09, INTC: "this is too much information for each card, i only need brief context for what the
    item is and justification for the logic behind each option unless you think there is important extra information";
    "why do card numbers start at 14?"): only the round's open cards, numbered from 1; each prints its context, one line per
    option (label, engine-sized research target (12m) and % effect, "(booked)" on the booked option, its reasoning, one short
    link) and the recommended option. No Street-per-year block or source list: the set's consensus rows and every option's
    sources are still checked (card_problems: card-no-street, card-option-no-link). Several cards may be posted as one message.
    gate: also print the card gate (card_gate) to stderr first; main() exits 1 when it is not OK."""
    d = _j(_path((D, s)), {}) or {}; out = []; HELD_CARDS.pop((D, s), None)
    for n, c in enumerate(open_cards(d), 1):
        bad = _unbookable(D, s, d, c)
        if bad:  # Kilian 2026-12-20: "the worst things for me are when you ... present me with bad options based on inaccurate information"
            HELD_CARDS.setdefault((D, s), []).append(n); out.append(f'**{s} card {n}: not ready**')
            print(f'CARD {n} NOT WRITTEN. An option refused once picked: rebuild it from what drives the figure, or drop it (one that moves the target over 5% goes to rejected_alternatives with this as its reason). A weak option is no option: build a good one from what is said below:', *bad, sep='\n  ', file=sys.stderr)
            continue
        known = _known(D, s, d, c)  # keeping what is live stays possible, but the card says what is wrong with it
        if any(not x for _, _, x in known):
            HELD_CARDS.setdefault((D, s), []).append(n); out.append(f'**{s} card {n}: not ready**')
            print(f'CARD {n} NOT WRITTEN: the live figures it is about already fail the forecast check. Give each a plain sentence in the card\'s `known_failures` {{key: sentence}}:', *(f'{k}: {t[:300]}' for k, t, x in known if not x), sep='\n  ', file=sys.stderr)
            continue
        import option_read
        it = _items(d).get(str(c.get('item'))) or {}; on, kept = option_read.paths(d, it, c)
        L = [f"**{s} card {n}: {c.get('question', '')}**", ' '.join([str(c.get('context', '(missing)')), *(x for _, _, x in known)])]
        for o in c.get('options') or []:
            if not isinstance(o, dict): L.append(f'- {o} (no reasoning)'); continue
            lb = str(o.get('label', ''))
            v = (f" ${o['research_target']:.2f}" if isinstance(o.get('research_target'), (int, float)) else '') + \
                (f" ({o['fv_effect_pct']:+.1f}%)" if isinstance(o.get('fv_effect_pct'), (int, float)) else '')
            bk = ' (booked)' if o.get('booked') is True and 'booked' not in lb.lower() else ''
            u = next(iter(_urls(o.get('sources'), d)), None)
            pk = f" Pick if: {o['pick_if']}" if o.get('pick_if') else ''  # Kilian 2026-12-09: why a rational forecaster picks it over the others
            pv = path_vs_booked(d, c, o)  # Kilian 2026-12-15: the card states the path the engine sizes, computed here, not only the builder's prose
            b = option_read.booked_grade(d, it) if o.get('booked') is True or lb in [l for l, _ in kept] else None; doubt = f" An independent reader finds these figures weak: {b['why']}" if b and b['view'] == 'weak' else ''
            L.append(f"- **{lb}**{bk}{v}: {o.get('reasoning', '')}{doubt}" + (f" Engine path vs booked: {pv}." if pv else '') + f"{pk}" + (f" [source]({u})" if u else ''))
        g = option_read.gap(d, it) if on else None
        if g: L.append(f"What makes the gap: {g['cause']} {g['why']}")
        L.append(f"Recommended: {c.get('recommendation', '')}")
        out.append('\n'.join(L))
    CARD_MDS[(D, s)] = list(out)
    try:  # the card_check hook accepts only these texts as this name's card messages (Kilian 2026-12-15: no hand-written card text)
        os.makedirs(os.path.join(RUNS, D, s, 'gate'), exist_ok=True)
        json.dump(dict(round=D, symbol=s, cards=list(out)), open(os.path.join(RUNS, D, s, 'gate', 'cards_rendered.json'), 'w'), indent=1)
    except Exception as e: print(f'cards_rendered.json not written: {e}', file=sys.stderr)
    if gate and out:
        ok, G = card_gate(D, s, list(out))
        CARDS_GATE[(D, s)] = ok
        print('\n'.join(G), file=sys.stderr)
    import forecast_lint  # Kilian 2026-11-17: any use of the guide (or guide x usual beat) is flagged to him with its explanation
    if forecast_lint.round_guide_uses(D, s): out.append(forecast_lint.guide_uses_md(D, s))
    return '\n\n'.join(out) or f'No cards for {s} {D}.'


CARDS_GATE, CARD_MDS, HELD_CARDS = {}, {}, {}


def path_vs_booked(d, c, o):
    """The option's quarters against the booked quarters, from its alternative's patch (value lists on drivers[id=X].quarters[a:b]):
    percent change for levels, points for ratios; only quarters that move, inside the set's first 20 quarters, at most 8."""
    a = _alt_of(d, c, o)
    if a is None: return ''
    RI = (d.get('model') or {}).get('reconciled_inputs') or {}; lab = (RI.get('quarters') or {}).get('labels') or []
    out = []
    for pt in a.get('patch') or []:
        m = re.match(r'drivers\[id=(\w+)\]\.quarters\[(\d+):(\d+)\]$', str(pt.get('path', '')))
        if not m or not isinstance(pt.get('value'), list): continue
        dv = next((x for x in RI.get('drivers') or [] if x.get('id') == m.group(1)), None)
        if not dv: continue
        lo = int(m.group(2)); bq = dv.get('quarters') or []
        for k, v in enumerate(pt['value']):
            i = lo + k
            if i >= min(len(bq), len(lab), 20) or not isinstance(v, (int, float)) or not isinstance(bq[i], (int, float)) or v == bq[i]: continue
            if abs(bq[i]) < 1.5 and abs(v) < 1.5: out.append(f"{lab[i]} {(v - bq[i]) * 100:+.1f}pt")
            elif bq[i]: out.append(f"{lab[i]} {v / bq[i] - 1:+.1%}")
    return ', '.join(out[:8])


def _card_check():
    """The settings repo's card_check.py (the PreToolUse hook on request_decision), loaded by path."""
    import importlib.util
    import glob  # 2026-12-03: the hook lives in the thread-guard plugin now; the old .claude/hooks paths are gone, so card_gate always refused
    for p in [os.environ.get('CARD_CHECK_PATH', ''), *sorted(glob.glob('/root/.claude/plugins/synced/*/thread-guard/hooks/card_check.py')),
              *[f'{d}/plugins/thread-guard/hooks/card_check.py' for d in settings_repo.folders()],
              '/home/user/.claude/hooks/card_check.py']:
        if p and os.path.exists(p):
            sp = importlib.util.spec_from_file_location('card_check_hook', p); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
            return m
    return None


def card_gate(D, s, md=None):
    """(ok, lines): the same checks the card_check hook runs on a decision card, run here so a thread sees them before it posts
    (Kilian 2026-11-18, NVDA: cards went out before the gate checked the new rows and without their reasoning laid out, in a
    session whose hooks never loaded). Gate status of runs/D/SYM, and the form of each card's message (context, a section per
    option with reasoning, a link and a sized number)."""
    cc = _card_check()
    if cc is None: return False, ['CARD GATE: card_check.py not found (settings repo .claude/hooks): do not post cards until it is']
    st, det = cc.gate_status(('run', D, s))
    L = [f'CARD GATE: {st.upper()}: {det}']
    ok = st == 'clean'
    if not ok: L.append('  -> do NOT post these cards: the citation gate has not cleared this round (RULES.md 4, card_check.py gate rule)')
    try:  # Kilian 2026-11-23 (MRVL): "do not present me with info that will later get blocked": the finish-time stale-source check runs before cards
        import timeliness
        TR = timeliness.gate_check(f'{HERE}/runs/{D}/{s}')
    except Exception as e: TR = [dict(result='error', item=f'timeliness.gate_check failed: {e}', value='', page_shows='')]
    if TR:
        ok = False; L.append(f'CARD GATE: STALE SOURCES: {len(TR)} forecast source(s) that finish would refuse (RULES.md 14); cite a newer source in the set first (forecaster files: the set\'s own sources carry the current copy; never rerun without Kilian\'s yes):')
        L += [f"  [{r['result']}] {r.get('origin', '')}: {str(r['item'])[:110]}" for r in TR]
    d = _j(_path((D, s)), {}) or {}
    for i, c in enumerate(open_cards(d)):  # same open cards, same numbers as cards() prints (from 1, Kilian 2026-12-09)
        labels = [o.get('label', '') for o in c.get('options') or [] if isinstance(o, dict)]
        P = cc.problems(md[i] if md and i < len(md) else '', labels, valuation=True) if labels else ['no option labels']
        # plain English (RULES 52): internal ids in the rendered card would be refused at posting (Kilian 2026-12-15: catch it here)
        ids = sorted(set(re.findall(r'(?<![\w/.:-])[a-z][a-z0-9]*_[a-z0-9_]+\b', re.sub(r'https?://\S+|\]\([^)]*\)', '', md[i] if md and i < len(md) else ''))))
        if ids: P.append('internal ids in the card text (' + ', '.join(ids) + '): say what each thing is in plain English')
        if P:
            ok = False; L.append(f'CARD {i + 1} FORM: ' + '; '.join(P))
    if ok: L.append(f'CARD GATE OK: post each card\'s message below in the thread FIRST, then the card in a later step (labels exactly as written)')
    return ok, L


def statement(D, s):
    d = _j(_path((D, s)), {}) or {}; I = _items(d)
    al = [(k, a) for k, it in I.items() for a in it.get('alternatives') or [] if isinstance(a.get('fv_effect_pct'), (int, float))]
    if not al: return f'No evidence-based alternatives sized for {s} {D}.'
    import option_read
    weak = [x for x in al if abs(x[1]['fv_effect_pct']) > CARD_PCT and (option_read.grade(d, x[1]) or {}).get('view') == 'weak']  # still being built: nothing goes to him of these (RULES 4)
    al = [x for x in al if not any(x[1] is w for _, w in weak)]
    big = [x for x in al if abs(x[1]['fv_effect_pct']) > CARD_PCT]
    head = f"{len(big)} evidence-based alternative(s) move the target >5%, all carded" if big else "None of the evidence-based alternatives moves the target >5%"
    import forecast_lint
    G = forecast_lint.round_guide_uses(D, s)
    gu = (f" Guide used as a last resort on {len(G)} item(s), flagged with why nothing better exists: "
          + '; '.join(g['where'] for g in G) + '.') if G else ''
    if weak and not big: out = ''  # 'none over 5%' would be false
    else:
        k, a = max(al, key=lambda x: abs(x[1]['fv_effect_pct']))
        out = (f"{head} ({len(al)} alternatives sized by the engine on {len(I)} judgment items; largest {a['fv_effect_pct']:+.1f}% "
               f"on {k}: {a.get('build', '')[:90]}).")
    return (out + gu + ''.join(' ' + x for x in option_read.told(d))).strip()


def building(D, s):
    """For the thread, never for Kilian: the big calls with no good option yet."""
    import option_read
    d = _j(_path((D, s)), {}) or {}; w = {n for n, _ in option_read.waiting(d)}
    return [f"{k}: no good option yet ({'waits for new evidence' if k in w else 'still to build'})" for k, it in _items(d).items() if option_read.no_good(d, it)]


def screen(D, s, patch=None, item=None):
    """The plausibility screen on its own. With patch (a JSON list of {path, value|scale|add}): one candidate build, e.g. a
    gate checker's missing_alternative before it is listed. Without: every listed and rejected alternative of the set."""
    p, d, RI, as_of, spot, beta, h = _ctx(D, s)
    import alt_base  # Kilian 2026-11-25: a typed series patch follows the booked values it copied; one built on moved values is refused
    ab = alt_base.follow(d, D, s)
    import multiple_remark; multiple_remark.follow_alts(d, s)  # typed exit-multiple alternatives on tonight's re-mark (2026-12-02)
    bo = {}; base = _value(RI, as_of, s, spot, beta, bo); I = _items(d)
    import pick_write
    def one(pts, it, a=None):
        o = {}; t = pick_write.sized(d, D, s, a or dict(patch=pts))[0]['model']['reconciled_inputs']
        v = _value(t, as_of, s, spot, beta, o); pl = plausibility(o, bo, anchors(d, bo, it))
        return dict(research_target=round(v, 2), fv_effect_pct=round((v / base - 1) * 100, 2), plausibility=pl,
                    verdict=('IMPLAUSIBLE: record under rejected_alternatives with a reason, do not card' if pl.get('over') else
                             'PLAUSIBLE: an evidence-based alternative; list and size it; over 5% it is a big call for Kilian, with good options (RULES 4)'))
    if patch is not None:
        pts = json.loads(patch); pts = pts if isinstance(pts, list) else [pts]
        r = one(pts, I.get(item) if item else None); del r['research_target'], r['fv_effect_pct']  # not an option yet: nobody has judged whether it can be true (RULES 51 i)
        return dict(symbol=s, round=D, line=PLAUSIBLE_X, base_target=round(base, 2), **r)
    out = []
    for k, it in I.items():
        for kind in ('alternatives', 'rejected_alternatives'):
            for a in it.get(kind) or []:
                if not a.get('patch'): continue
                try: r = one(a['patch'], it, a)
                except Exception as e: r = dict(error=str(e)[:200])
                out.append(dict(item=k, list=kind, build=(a.get('build') or '')[:100], **r))
    return dict(symbol=s, round=D, line=PLAUSIBLE_X, base_target=round(base, 2), alternatives=out)


def refuse(D, s, step):
    v = check(D, s)
    if not v: return
    lines = '\n'.join(f"  [{x['rule']}] {x['where']}: {x['why']}" for x in v)
    msg = (f"judgment-alternatives, {step} {s} {D}: {len(v)} problem(s) (Kilian 2026-11-09: size every judgment input against its "
           f"evidence-based alternatives; a call over 5% is his, with good options, RULES 4).\n{lines}\nAdd the alternatives to supervisor.json judgment_alternatives, "
           f"run python3 {HERE}/judgment_check.py size {D} {s}. " + 'No override exists (Kilian 2026-11-25: "there is absolutely no bypass permitted"); if a fix seems impossible, tell Kilian the reason and ask.')
    sys.exit(f'REFUSED (judgment-alternatives): {msg}')


if __name__ == '__main__':
    import cli_words; cli_words.only('size|check|statement|cards|card-gate D SYM', 'screen D SYM [TEXT] [--item TEXT]', 'brief D SYM [TEXT]', 'read D SYM TEXT [--try]', 'withdraw D SYM TEXT')
    a = sys.argv[1:]
    if len(a) < 3: print(__doc__); sys.exit(1)
    D, s = a[1], a[2].upper()
    import linked_inputs  # size and screen stop once, before the engine, to list the inputs tied to a change never sized (2026-12-22, Credo)
    if a[0] == 'size': linked_inputs.stop_once(D, s); sys.exit(1 if size(D, s) else 0)
    elif a[0] == 'check':
        v = check(D, s); print(json.dumps(dict(ok=not v, problems=v), indent=1)); sys.exit(1 if v else 0)
    elif a[0] == 'statement':
        print(statement(D, s)); B_ = building(D, s)
        if B_: print('For the thread only, not for Kilian (RULES 4): ' + '; '.join(B_), file=sys.stderr)
    elif a[0] == 'brief':
        import option_read; d = _j(_path((D, s)), {}) or {}; miss = [x for x in a[3:] if x not in _items(d)]
        if miss: sys.exit(f'no such item: {miss}; the set has {list(_items(d))}')
        print(to_reader(D, s, d, a[3:], cards=not a[3:]))
    elif a[0] == 'read':
        import option_read; dry = '--try' in a; L, E = option_read.record(D, s, a[3], save=not dry); L = ['OK'] if dry and not E else L; print('\n'.join(L or ['NOT RECORDED:'] + E)); sys.exit(1 if E else 0)
    elif a[0] == 'withdraw':
        import option_read; print(option_read.withdraw(D, s, int(a[3])))
    elif a[0] == 'screen':
        it = a[a.index('--item') + 1] if '--item' in a else None; rest = [x for x in a[3:] if x not in ('--item', it)]
        if rest: pts = json.loads(rest[0]); linked_inputs.stop_once(D, s, pts if isinstance(pts, list) else [pts])
        r = screen(D, s, rest[0] if rest else None, it); print(json.dumps(r, indent=1))
    elif a[0] == 'cards':
        print(cards(D, s)); sys.exit(0 if CARDS_GATE.get((D, s), True) and not HELD_CARDS.get((D, s)) else 1)
    elif a[0] == 'card-gate':
        cards(D, s, gate=False); ok, G = card_gate(D, s, CARD_MDS.get((D, s))); print('\n'.join(G)); sys.exit(0 if ok and not HELD_CARDS.get((D, s)) else 1)
    else: print(__doc__); sys.exit(1)
