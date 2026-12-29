"""Rows changed after the citation gate are re-checked against their sources before finish (RULES 49). Kilian 2026-12-10, INTC:
"you cannot make mistakes like getting something as basic as what next year is wrong. identify why this happened and don't let
it happen again"; "why has this only come up now? this information was all available at the last run".

Why it happened: Kilian's card picks are applied after the last gate round (name_update.py: picks never trigger a round), and
finish checked only that citation_audit.json was clean. INTC 11-24: the pick "Median of revised five 36.0B / 41.0B" set the DCAI
FY2027/FY2028 totals; FY2028 was spread on a template quarter shape, so Q1 FY2028 fell to 9,688.8 from Q4 FY2027's 10,100 while
the gated text dated the +40% substrate capacity and Oregon Intel 3 to H2 2027 (gate/values_r3.json held the gated ramp, 11,330.4).
Nothing compared the picked path with those dated statements until the 12-09 gate flagged the shape.

What it checks, for every driver / constant series whose forecast quarters differ from the set the LAST gate round saw
(gate/supervisor_rN.json, saved by name_update.py gate): picks, gate-fix edits after the last round, any hand edit.
  pick-dated-contradiction  a dated statement in the row's gated or current text, or in the title of a source the row cites
                            (period written absolutely: "H2 2027", "back half of 2027", "Q1 FY28", "2027"), says the row steps up
                            (capacity, ramp, lands, production, launch, adds, growth ...) or down (hit, headwind, decline, roll-off,
                            expiry ...) in that period, and the changed path now moves the other way in a quarter from the
                            period's start to two quarters after its end (the usual output lag), where the gated path did not.
  pick-date-dropped         a period written in the gated text of any model row is gone from the same passage now, or the
                            passage now says "no date given" / "undated" (RULES 47: a fix never deletes a resolved date).
  pick-recheck-missing      a changed row has no checker result for its current values: run `brief`, give
                            each file it wrote to its own checker agent, both at once, then `record` each answer.
                            One round of checkers a build, then done (Kilian 2026-12-29): what changes afterwards is read by nobody.
  pick-recheck-failed       the checker found the changed row contradicts or is not supported by its sources.
A hit is never fixed silently: it goes to Kilian as a decision card (RULES 4) in supervisor.json judgment_calls_for_kilian with
`"pick_check": "<hit id>"`; once he decides it (status decided, card_id cmsg_...) that hit is closed. A hit id carries the row's
values hash, so a path changed again is checked again. No override.
Not a choice for Kilian (2026-12-14 CRDO, "WHY IS IT A CARD THEN STOP DOING THIS"): when the fix is rebuilt from filed data (the pick
is the booked option citing a 10-Q/10-K/8-K source) or is a sized sweep booking its middle option, and no option moves the research target (12m) by more
than 5% (judgment_check.CARD_PCT) and none is a method change, the thread closes the hit itself with `close` and tells Kilian in
one plain-English line what it booked and why. Bigger moves and method changes stay cards.

Where it runs: name_update.py finish and fix (_finish_tail) refuse; name_update.py gate round >= 2 refuses pick-date-dropped
against the previous round's snapshot (a gate fix cannot answer a not_found by deleting a date); routines/nightly_audit.py sweeps
every name's newest gated round (`sweep`); thread-guard pick_check_guard.py refuses gate_accept.py accept / name_update.py
finish|fix in a thread while `check` fails.

    python3 pick_check.py check U SYM      problems (exit 1 if any)
    python3 pick_check.py brief U SYM      writes what still needs a ruling, for up to two checker agents started together:
                                           gate/brief_pick_check.md (changed figures) and gate/brief_pick_check_dates.md (dated
                                           sentences). A row ruled on exactly what it says now is left out, a text is printed once
                                           (2026-12-22: Credo's file repeated 121,000 characters into 588,000, over eight re-checks)
    python3 pick_check.py record U SYM FILE  checker output {"rows": [{"row", "verdict": supported|contradicts|unsupported,
                                           "statement", "source", "period", "why", "refutes": [{"hit": "<id>", "why"}]}]}
                                           -> gate/pick_check.json; a supported row that refutes a pick-dated-contradiction id
                                           by name closes that hit without a card (RULES 51, Kilian 2026-12-10 ABT)
    python3 pick_check.py close U SYM N --basis filed|sweep --pick LABEL --why EVIDENCE
    python3 pick_check.py close U SYM HIT_ID --basis only --why EVIDENCE   (one option left: option_read.closable)
                                           thread closes card N's re-check hit (no card) and prints Kilian's one line
    python3 pick_check.py sweep [--json]   every name's live and newest gated round -> data/pick_check_sweep.json"""
import contextlib, datetime as dt, fcntl, hashlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
# Kilian 2026-12-21 "GET RID OF THEM": no flat band and no lag after the dated period (both were unsourced); flat = equal stored values
VERDICTS = ('supported', 'contradicts', 'unsupported')
TEXT_KEYS = ('source', 'derivation', 'quarter_derivation', 'why', 'flag')
UP = re.compile(r"\b(?:capacity|ramp\w*|steps?\s+up|stepping\s+up|step|adds?|added|adding|lands?|landing|comes?\s+online|online|in\s+(?:the\s+)?production|"
                r"production|launch\w*|start\w*|begins?|expan\w*|grow\w*|growth|higher|increase\w*|accelerat(?!ors?\b)\w*|recover\w*|rebound\w*|"
                r"new\s+(?:fab|plant|line|capacity|contract|product)|constraints?\s+(?:end|ease)\w*|supply\s+(?:eases|improves|loosens))\b", re.I)  # an accelerator is a chip, not a direction
DOWN = re.compile(r"\b(?:hit|headwinds?|declin\w*|loss|lost|roll(?:s|ing)?[- ]off|expir\w*|cut\w*|shut\w*|moratorium|lower|decreas\w*|drops?|"
                  r"falls?|falling|weak\w*|slow\w*|wind[- ]?down|exit\w*|destock\w*)\b", re.I)
SRCNAME = re.compile(r"\s*(?:earnings\s+)?(?:call|earnings|results|transcript|release|letter|10-[KQ]|conference|presentation|report|guid)", re.I)
PREP = {'in', 'from', 'by', 'until', 'through', 'of', 'the', 'during', 'into', 'at', 'for', 'to', 'since', 'before', 'after', 'end', 'early', 'late', 'mid'}
SHARE_BY = re.compile(r"\d+(?:\.\d+)?\s?%\s+of\s+[^.;,()]{0,60}?\b(?:by|in|from|through)\s+$", re.I)
CONSTR_END = re.compile(r"\bconstraints?\s+(?:end|ease)\w*", re.I)


NOCOPY, UNREAD = 'pick-recheck-nocopy (RULES 49)', 'pick-recheck-unread (RULES 49)'  # the sweep's own lines: work for a thread, no card


def J(p): return json.load(open(p))


def _RI(S): return ((S or {}).get('model') or {}).get('reconciled_inputs') or {}


def _h(v): return hashlib.sha1(json.dumps([round(float(x), 6) for x in v]).encode()).hexdigest()[:10]


def draft_base(U, s):
    """A draft in a folder of its own (VAL_RUN_ROOT) is compared with the live round's reviewed copies and rulings: without them this check found nothing to ask, and the fix did."""
    import glob, shutil
    a, b = os.path.join(HERE, 'runs', U, s, 'gate'), os.path.join(RUNS, U, s, 'gate')
    if os.path.realpath(a) == os.path.realpath(b) or not os.path.isdir(os.path.dirname(b)) or glob.glob(os.path.join(b, 'supervisor_r*.json')): return
    os.makedirs(b, exist_ok=True)
    for p in glob.glob(os.path.join(a, 'supervisor_r*.json')) + glob.glob(os.path.join(a, 'pick_check*.json')):
        if not os.path.exists(q := os.path.join(b, os.path.basename(p))): shutil.copy(p, q)


def asks(U, s, P=None):
    """The open findings a reader settles, as against those the build has to mend: [(id, text)]."""
    return [] if round_done(U, s) else [(i, t) for i, t in (problems(U, s) if P is None else P) if i.startswith(('pick-recheck-missing|', 'pick-dated-contradiction|'))]


def last_gated(rd):
    """(n, supervisor dict) of the newest gate/supervisor_rN.json, or (None, None)."""
    gd = os.path.join(rd, 'gate'); ns = []
    for f in (os.listdir(gd) if os.path.isdir(gd) else []):
        m = re.fullmatch(r'supervisor_r(\d+)\.json', f)
        if m: ns.append(int(m.group(1)))
    if not ns: return None, None
    n = max(ns)
    try: return n, J(os.path.join(gd, f'supervisor_r{n}.json'))
    except (OSError, ValueError): return n, None


def failed_id(k, hv, got, S0):
    """A failed row's name on a card. In a full reading it carries what the checker was shown, so a card answers that text only."""
    return f"pick-recheck-failed|{k}|{hv}" + (f"|{got.get('shown')}" if S0.get('unread') else '')


def reading(k, r0, r1, C, src, rws):
    """What a reader of this row is shown, its values, texts, sources and findings, as one mark (row_sha)."""
    lines = [f"{nm}: {ti[:200]} | {src[int(nm.split()[1]) - 1].get('url')} | {src[int(nm.split()[1]) - 1].get('date') or src[int(nm.split()[1]) - 1].get('published') or ''}\n"
             for nm, ti in _cites(list(r1['texts'].values()), r1['source_ids'], src)]
    return row_sha(r1, lines, [hit_id(x, rws) for x in contradictions(k, r0, r1, C, src)])


def base(rd):
    """last_gated, or for a round whose reviewed copy is gone (0, a set that holds nothing): every estimate row then has to be read (2026-12-22)."""
    n, S0 = last_gated(rd)
    return (n, S0) if n is not None else (0, dict(unread=True))


def _rows(RI):
    """{key: dict(id, labels, values, actual, texts)} for driver and constant series with a numeric quarter path."""
    import carry_trace as CT
    S = CT.series(RI); out = {}
    ds = RI.get('drivers') or []; byid = {str(d.get('id')): d for d in (ds.values() if isinstance(ds, dict) else ds) if isinstance(d, dict)}
    cn = ((RI.get('driver_build') or {}).get('constants_note') or {})
    for k, v in S.items():
        if v['kind'] not in ('driver', 'constant'): continue
        src = byid.get(v['id']) if v['kind'] == 'driver' else (cn.get(v['id']) if isinstance(cn, dict) else None)
        tx = {t: src.get(t) for t in TEXT_KEYS if isinstance(src, dict) and isinstance(src.get(t), str)}
        ids = [str(x) for x in (src or {}).get('source_ids') or []] if isinstance(src, dict) else []
        out[k] = dict(id=v['id'], labels=list(v['labels']), values=list(v['values']), actual=int(v['actual']), texts=tx, source_ids=ids)
    return out


def changed(S0, S1):
    """[(key, row0, row1)]: rows whose forecast quarters (index >= actual) differ between the gated and the current set."""
    R0, R1 = _rows(_RI(S0)), _rows(_RI(S1)); out = []
    for k, r1 in R1.items():
        r0 = R0.get(k)
        if r0 is None:
            if not S0.get('unread') or r1['values'][r1['actual']:]: out.append((k, None, r1))
            continue
        a = r1['actual']; v0, v1 = r0['values'], r1['values']
        if len(v0) != len(v1) or r0['labels'] != r1['labels'] or any(x != y for x, y in zip(v0[a:], v1[a:])):
            out.append((k, r0, r1))
    return out


def _current(t):
    import relative_dates as R
    return R._current(t or '')


def _clauses(t):
    """Clauses of t: split at ; and at ', ' / ' and ' / ' but ' joins, so one dated event reads with its own verbs."""
    for s in re.split(r';|\.\s+(?=[A-Z(\[])', t):
        for c in re.split(r',\s+(?:but|while|whereas)\s+|\s+but\s+|\s+while\s+', s):
            if c.strip(): yield c.strip()


def _cites(texts, ids, sources):
    """Titles of the sources the row cites ([src N], source_ids)."""
    import relative_dates as R
    n = set()
    for t in texts:
        for g in R.SRC_RE.findall(t or ''):
            for a, b in re.findall(r'(\d+)(?:\s*[-–]\s*(\d+))?', g):
                n |= set(range(int(a), int(b) + 1)) if b and int(b) >= int(a) and int(b) - int(a) < 20 else {int(a)}
    for x in ids:
        if str(x).isdigit(): n.add(int(x))
    return [(f'src {j}', str(sources[j - 1].get('title') or '')) for j in sorted(n) if sources and 0 < j <= len(sources) and isinstance(sources[j - 1], dict)]


def statements(texts, C):
    """[(direction +1/-1, period label, (start, end), clause)] dated directional statements in texts (history parts skipped)."""
    import relative_dates as R
    out = []
    for t in texts:
        for c in _clauses(_current(t)):
            ps = []
            for m, end, p, whole in R.spans(c, C):
                if SRCNAME.match(c[end:]): continue  # 'Q3 2026 call', 'Q2 FY27 results': names a source, not an event's period
                if SHARE_BY.search(c[max(0, m.start() - 80):m.start()]): continue  # '~80% of US AF ablation revenue by mid-2026' dates a mix share, not a step (ABT 2026-12-10)
                if not whole: ps.append(p)  # a whole year (FY/CY/plain year) states a level, not quarter timing
            if not ps: continue
            if CONSTR_END.search(c): up, dn = True, False
            else: up, dn = bool(UP.search(c)), bool(DOWN.search(c))
            if up == dn: continue  # no verb, or both ways: not a direction
            for lab, w in ps: out.append((1 if up else -1, lab, w, c[:240]))
    return out


def _qwin(C, label):
    m = re.match(r'Q([1-4])\s*FY\s*(\d{4})', str(label))
    return C.fq(int(m.group(2)), int(m.group(1))) if m else None


def _f(x): return f'{x:,.1f}' if abs(x) >= 100 else f'{x:.4g}'


def _dir(a, b):
    if a is None or b is None or a == 0: return 0
    g = b / a - 1
    return 1 if g > 0 else (-1 if g < 0 else 0)


def _sdir(v, i, L=None, a=0):
    """Direction of quarter i net of the row's FILED seasonality (ABT 2026-12-10: filed EP rises every Q4 -> Q1, Q4 FY2025 730 to Q1
    FY2026 788, so a raw Q1 rise against a dated slowdown was flagged though y/y growth slowed). The raw q/q direction is dropped
    only when a reported transition into the same fiscal quarter moved the same way AND y/y growth does not move with it; with no
    filed transition of that kind (INTC 11-24: four reported quarters, no Q4 -> Q1), the raw direction stands."""
    raw = _dir(v[i - 1], v[i])
    if not raw or i < 5 or not L or not all(isinstance(v[j], (int, float)) and v[j] for j in (i - 5, i - 4)): return raw
    qn = lambda k: (re.match(r'Q([1-4])', str(L[k])) or [None, None])[1]
    filed = [k for k in range(1, min(a, len(v))) if qn(k) == qn(i) and _dir(v[k - 1], v[k]) == raw]
    if not filed: return raw
    g1, g0 = v[i] / v[i - 4], v[i - 1] / v[i - 5]
    yoy = 1 if g1 > g0 else (-1 if g1 < g0 else 0)
    return raw if yoy == raw else 0


def contradictions(key, r0, r1, C, sources):
    """pick-dated-contradiction hits for one changed row."""
    if r0 is None: return []
    import relative_dates
    tx = [t for r in (r0, r1) for t in r['texts'].values()]
    st = statements(tx + [t for _, t in _cites(tx, r1['source_ids'], sources)], C)
    if not st: return []
    a, L, v0, v1 = r1['actual'], r1['labels'], r0['values'], r1['values']
    hits, seen = [], set()
    for i in range(max(a, 1), len(L)):
        w = _qwin(C, L[i])
        if not w: continue
        r0, r1 = _dir(v0[i - 1], v0[i]), _dir(v1[i - 1], v1[i])
        if r1 == r0: continue  # the raw move did not change (COHR dc_capture 2026-12-10: seasonality may only drop hits, never add one)
        d0, d1 = r0, _sdir(v1, i, L, a)
        if d1 == d0: continue
        for sgn, lab, pw, cl in st:
            if not relative_dates.touches(w, pw): continue
            if d1 == -sgn and d0 != -sgn:
                if i in seen: continue  # one hit per quarter: its first dated statement is named
                seen.add(i)
                hits.append(dict(rule='pick-dated-contradiction', row=key, quarter=L[i], period=lab, statement=cl,
                                 gated=[round(v0[i - 1], 4), round(v0[i], 4)], now=[round(v1[i - 1], 4), round(v1[i], 4)],
                                 detail=f"{key} {L[i]}: {'falls' if d1 < 0 else 'rises'} {_f(v1[i - 1])} -> {_f(v1[i])} (gated "
                                        f"{_f(v0[i - 1])} -> {_f(v0[i])}) against a dated {'step up' if sgn > 0 else 'step down'} in "
                                        f"{lab}: \"{cl[:160]}\""))
    return hits


def _passages(RI):
    """[(where, text)] every model text, plus driver source fields, current parts only."""
    import relative_dates as R
    t = list(R._model_texts(RI))
    ds = RI.get('drivers') or []
    for d in (ds.values() if isinstance(ds, dict) else ds):
        if isinstance(d, dict) and isinstance(d.get('source'), str): t.append((f"driver {d.get('id')} source", d['source']))
    return [(w, _current(x)) for w, x in t]


def _norm(s): return re.sub(r'\s+', ' ', re.sub(r'[^\w%$.]+', ' ', s.lower())).strip()


SENT_END = re.compile(r'[.!?](?=\s|$)|\|')  # a sentence ends at . ! or ? before a space or the end, or at ' | '


def _sents(t):
    """The text's sentences, each normalized (_norm) without its closing mark."""
    out, a = [], 0
    for x in list(SENT_END.finditer(t)) + [None]:
        e = x.start() if x else len(t)
        s = _norm(t[a:e])
        if s: out.append(s)
        a = x.end() if x else a
    return out


def dropped(S0, S1):
    """pick-date-dropped hits: a period in a gated passage is gone from the same passage now (the words before it are still there
    and no period follows them), or the passage newly says 'no date given' / 'undated'."""
    import relative_dates as R
    P0, P1 = dict(_passages(_RI(S0))), dict(_passages(_RI(S1))); hits = []; seen = set()
    for w, t0 in P0.items():
        t1 = P1.get(w)
        if not t1 or t1 == t0: continue
        n1 = _norm(t1)
        if R.NODATE.search(t1) and not R.NODATE.search(t0):
            m = R.NODATE.search(t1)
            hits.append(dict(rule='pick-date-dropped', row=w, detail=f"{w}: now says '{m.group(0)}' where the gated text had none: "
                                                                     f"\"...{t1[max(0, m.start() - 120):m.end() + 20]}...\""))
            continue
        for m in R.PER.finditer(t0):
            if not R.period(m, R.Cal(_RI(S0))): continue
            # the date's own sentence, no character or word window (Kilian 2026-12-21 on unsourced cutoffs: "GET RID OF THEM")
            a = max([x.end() for x in SENT_END.finditer(t0, 0, m.start())] or [0])
            e = next((x.start() for x in SENT_END.finditer(t0, m.end())), len(t0))
            pre = [x for x in _norm(t0[a:m.start()]).split(' ') if x]
            while pre and pre[-1] in PREP: pre.pop()  # 'mostly in H2 2027' -> 'mostly': the preposition goes with the date
            post = [x for x in _norm(t0[m.end():e]).split(' ') if x]
            if not pre and not post: continue  # the sentence is only the date: nothing left to recognise it by
            ctx, undated, dated_s = ' '.join(pre), ' '.join(pre + post), _norm(t0[a:e])
            s0, s1 = _sents(t0), _sents(t1)  # a deletion: the dated sentence lost an occurrence, the same one without the date gained one
            if not (s1.count(undated) > s0.count(undated) and s1.count(dated_s) < s0.count(dated_s)): continue
            key = (m.group(0).strip(), ctx)
            if key in seen: continue  # the same passage mirrored (driver derivation and inputs_detail)
            seen.add(key)
            hits.append(dict(rule='pick-date-dropped', row=w, old_sentence=t0[a:e], detail=f"{w}: '{m.group(0).strip()}' between \"{ctx}\" and \"{' '.join(post)}\" in the gated text is gone now"))
    return hits


def _snapshots(rd):
    """[(n, supervisor dict)] every gate/supervisor_rN.json, oldest first."""
    gd = os.path.join(rd, 'gate'); out = []
    for f in (os.listdir(gd) if os.path.isdir(gd) else []):
        m = re.fullmatch(r'supervisor_r(\d+)\.json', f)
        if m:
            try: out.append((int(m.group(1)), J(os.path.join(gd, f))))
            except (OSError, ValueError): pass
    return sorted(out, key=lambda x: x[0])


def _owner(w, rows):
    """The row a passage belongs to ('driver X ...', 'inputs_detail X derivation', 'driver_build constant X derivation'), else
    the passage itself."""
    m = re.match(r'(?:driver|inputs_detail(?: driver:)?) ?(\S+) ', w)
    if m and f'driver {m.group(1)}' in rows: return f'driver {m.group(1)}'
    m = re.match(r'inputs_detail constant: (\S+) ', w)
    if m and f'constant {m.group(1)}' in rows: return f'constant {m.group(1)}'
    m = re.match(r'driver_build constant (\S+) derivation$', w)
    if m and f'constant {m.group(1)}' in rows: return f'constant {m.group(1)}'
    return f'passage {w}'


def text_review(rd, S1):
    """{key: dict(lost=[old dated sentences], shown={where: current text}, tsha)}: gated dated sentences no longer written as gated,
    for the pick checker to rule (design review 2026-12-21: a reworded sentence that lost its date is told from a removal or a
    re-dating by a reader, not a similarity cutoff; Kilian 2026-12-21 "GET RID OF THEM"). Every gate snapshot against the current
    set; sentences dropped() already reports against the last snapshot are left to that hit (one claim, one card)."""
    import relative_dates as R
    snaps = _snapshots(rd)
    if not snaps: return {}
    RI1 = _RI(S1); P1 = dict(_passages(RI1)); rows = _rows(RI1); C = R.Cal(RI1)
    cur = {w: _norm(t) for w, t in P1.items()}; masked = {}
    # rows removed on purpose (a drivers_removed_* record, e.g. AMAT 2026-12-20 zero-effect drop): a claim about them left with them
    gone_ids = sorted({str(k) for kk, v in RI1.items() if kk.startswith('drivers_removed') and isinstance(v, dict) for k in v}
                      | {str(d.get('id')) for kk, v in RI1.items() if kk.startswith('drivers_removed') and isinstance(v, list) for d in v if isinstance(d, dict)})
    dh = dropped(snaps[-1][1], S1)
    exact = {_norm(x) for h in dh for x in [h.get('old_sentence') or '']} - {''}
    nodate = {h['row'] for h in dh if not h.get('old_sentence')}  # 'no date given' written into the passage: already its hit
    out = {}
    for n, S0 in snaps:
        for w, t0 in _passages(_RI(S0)):
            if w in nodate: continue
            for a, e in _sent_spans(t0):
                x = t0[a:e]
                if not any(R.period(m, C) for m in R.PER.finditer(x)): continue
                nx = _norm(x)
                if not nx or nx in cur.get(w, '') or nx in exact: continue
                # a passage of a row removed on purpose (its id in a drivers_removed_* record, e.g. AMAT 2026-12-20 zero-effect drop)
                # left with that row: removed, not reworded undated (wrongful block 2026-12-21); any other missing passage is asked
                m_ = re.match(r'(?:driver|inputs_detail(?: driver:| constant:)?|driver_build constant) ?(\S+)', w)
                if w not in P1 and m_ and m_.group(1) in gone_ids: continue
                k = 'date|' + _owner(w, rows)  # its own key: one verdict per question (build review 2026-12-21); a passage deleted or renamed keeps its owner by name, else it is shown everything
                # only its figures changed (same words, same periods, other numbers): not a reworded claim (build review 2026-12-21)
                if _masked(x, R, C) in masked.setdefault(w, {_masked(t1[a1:e1], R, C) for a1, e1 in _sent_spans(P1.get(w, ''))}
                                                         if (t1 := P1.get(w, '')) else set()): continue
                o = out.setdefault(k, dict(lost=[], shown={}))
                if x.strip() not in o['lost']: o['lost'].append(x.strip())
    for k, o in out.items():
        own = {w: t for w, t in P1.items() if 'date|' + _owner(w, rows) == k}  # a passage key's own passage, a row's every text
        o['shown'] = own or dict(P1)  # owner or passage gone: every current passage, so a claim that moved can be found
        o['tsha'] = hashlib.sha1(json.dumps(sorted(o['shown'].items())).encode()).hexdigest()[:10]
    return out


def _sha(x): return hashlib.sha1(x.encode()).hexdigest()[:10]


AMOUNT = re.compile(r'(?<![\w.])\$?\d[\d,]*\.\d+(?:x|%|[BbMmKk]n?)?(?![\w.]*\w)|(?<![\w.])\d[\d,]*%|(?<![\w.])\d{1,3}(?:,\d{3})+(?![\w.]*\w)|\$\d[\d,]*(?:[BbMmKk]n?)?(?![\w.]*\w)')  # 12.5, 8.4x, $1,019.2, 1,108, $153, 57.5%, 40%: never part of a date or a quarter (1Q28)


def _plain(t):
    """t normalized, with only what is surely an amount left out: a changed quarter, year or whole number is another sentence."""
    return _norm(AMOUNT.sub(' amt ', t))


def _said(texts):
    """The sentences of these texts (_plain), as hashes."""
    return {_sha(_plain(t[a:e])) for t in texts for a, e in _sent_spans(t)}


def _quotes(q): return [x for x in (q if isinstance(q, list) else [q]) if str(x or '').strip()]


def _quoted(q, texts):
    """Are the quoted sentences all among these texts (amounts aside)?"""
    return all(any(_plain(str(x)) in _plain(t) for t in texts) for x in _quotes(q))


def date_state(got, o):
    """'' when a date ruling still holds; 'new' when only sentences no reader of this row was shown were added; 'all' when it must be
    read in full. A supported ruling holds while every lost sentence was asked about, every current sentence was shown to a reader of
    this row, and each sentence it rests on is still there. Any other ruling holds only for exactly the same texts."""
    if not got: return 'all'
    if got.get('tsha') == o['tsha'] and {_sha(_norm(x)) for x in o['lost']} <= set(got.get('asked') or [_sha(_norm(x)) for x in o['lost']]): return ''
    if got.get('verdict') != 'supported' or 'seen' not in got: return 'all'
    if not {_sha(_norm(x)) for x in o['lost']} <= set(got['asked']) or not _quoted(got.get('statement'), o['shown'].values()): return 'all'
    return '' if _said(o['shown'].values()) <= set(got['seen']) else 'new'


def row_sha(r1, cites, hits):
    """What a figure row's reader is shown besides the values: its texts, cited sources and script findings."""
    return _sha(json.dumps([sorted((t, _current(v)) for t, v in r1['texts'].items()), cites, sorted(hits)]))


@contextlib.contextmanager
def _locked(rd):
    """One writer at a time for the rulings and the list of what each brief showed (two readers may finish together)."""
    with open(os.path.join(rd, 'gate', '.pick_check.lock'), 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _save(p, d):
    q = f'{p}.{os.getpid()}.tmp'
    with open(q, 'w') as f: json.dump(d, f, indent=1)
    os.replace(q, p)


def _load(rd, name):
    p = os.path.join(rd, 'gate', name)
    return J(p) if os.path.exists(p) else {}


def _masked(x, R, C):
    """x normalized with every figure outside its periods written as '#': two sentences equal here differ only in figures."""
    out, a = [], 0
    for m in R.PER.finditer(x):
        if not R.period(m, C): continue
        out.append(re.sub(r'\d[\d,.]*', '#', x[a:m.start()])); out.append(m.group(0)); a = m.end()
    out.append(re.sub(r'\d[\d,.]*', '#', x[a:]))
    return _norm(''.join(out))


def _sent_spans(t):
    out, a = [], 0
    for x in list(SENT_END.finditer(t)) + [None]:
        e = x.start() if x else len(t)
        if t[a:e].strip(): out.append((a, e))
        a = x.end() if x else a
    return out


def hit_id(h, rows):
    r = rows.get(h['row']); v = _h(r['values']) if r else 'text'
    return f"{h['rule']}|{h['row']}|{h.get('quarter') or ''}|{v}"


def _calls(S): return [c for c in (S or {}).get('judgment_calls_for_kilian') or [] if isinstance(c, dict) and c.get('status') == 'decided' and str(c.get('card_id') or '').startswith('cmsg_')]


def _decided(S1, S0=None):
    """The hits his decisions close. S0, the set this one is compared with: a call already decided there closes the hits it named there; another id written on it since was not in front of him
    (found 2026-12-21: writing a new hit's id on an old decision cleared the hit unread)."""
    at = lambda c: (c.get('card_id'), str(c.get('item'))); was = {}
    for c in _calls(S0): was.setdefault(at(c), set()).add(str(c.get('pick_check')))
    return {str(c['pick_check']) for c in _calls(S1) if c.get('pick_check') and str(c['pick_check']) in was.get(at(c), {str(c['pick_check'])})}


def _done(U, s, S1):
    """_decided, and the hits the thread closed as the only option an independent reader holds (option_read.closed works them out again)."""
    import option_read, step_check
    return _decided(S1, step_check.base(U, s)[0]) | option_read.closed(U, s, S1)




def _read_id(PR, h, i):
    """The hit's id on the figures its row was read on, or held in use: a nudge makes no new hit."""
    g = PR.get(h['row']) or {}
    return i.rpartition('|')[0] + '|' + g['read_hash'] if g.get('read_hash') and not i.endswith('|text') else i


def refuted(PR, h, i, rows):
    """RULES 51 (Kilian 2026-12-10, ABT "again why are you carding me this"): a code hit closes without a card when the one checker,
    ruling the row's CURRENT values supported, refuted this hit id by name with its reason (record: "refutes": [{"hit", "why"}])."""
    g = PR.get(h['row']) or {}; r = rows.get(h['row'])
    if not r or g.get('hash') != _h(r['values']) or g.get('verdict') != 'supported': return False
    return any(isinstance(x, dict) and x.get('hit') == i and str(x.get('why') or '').strip() for x in g.get('refutes') or [])


def _batch(rd, bid, kind=None):
    """gate/pick_check_round.json: when each brief was written (kind given) and answered."""
    X = _load(rd, 'pick_check_round.json'); X[bid] = dict(X.get(bid) or {}, **(dict(at=_utc(), kind=kind, answered=None) if kind else dict(answered=_utc())))
    if kind or X[bid].get('at'): _save(os.path.join(rd, 'gate', 'pick_check_round.json'), X)


def _utc(): return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def round_done(U, s):
    """One round of readers a build, then done, as in step_check.round_done (Kilian 2026-12-29: "i told you one round and done what is this"): every brief of the first batch is answered, or one of its kind written after it."""
    import step_check
    b0 = step_check.since(U, s); X = [x for x in _load(os.path.join(RUNS, U, s), 'pick_check_round.json').values() if x.get('at') and x['at'] > b0]; A = [x for x in X if x.get('answered')]
    if not X: return step_check.round_done(U, s)  # the others have answered and step_check.py brief had nothing to ask here: what changed after them is read by nobody
    return bool(A) and {x['kind'] for x in X if x['at'] <= min(a['answered'] for a in A)} <= {x['kind'] for x in A}


def _over(U, s, S1, out, PR, ch):
    """What stays open once the round is over. The script's own findings and a row the reader ruled against do: the row until its figures have moved the target by more than the small line, or the builder's answer with
    its source stands under reconciled_inputs.after_reading (step_check.py). A row or a sentence that changed after the round is read by nobody."""
    import step_check
    said, bad = step_check._says(U, s, S1); mine = lambda k: any(a == k for a, _ in said); keep = [('after|entry', x) for x in bad]
    was = {k: g['held'] for k, g in PR.items() if g.get('held') is not None and g.get('verdict') != 'supported'}; same = step_check.stands(U, s, S1, was) if was else set(); now = {k: r1 for k, _, r1 in ch}; seen = set()
    for i, m in out:
        rule, _, k = i.partition('|'); row = k.partition('|')[0]
        if rule == 'pick-recheck-missing':
            if row in same and not mine(row): keep.append((failed_id(row, _h(now[row]['values']), PR[row], {}), f"pick-recheck-failed (RULES 49): the checker ruled against {row} and its figures hardly moved since: {PR[row].get('why', '')[:300]}"))
        elif rule == 'pick-recheck-failed' and mine(row): continue
        elif rule == 'pick-dated-contradiction' and (mine(row) or any(str(x.get('hit') or '').rpartition('|')[0] == i.rpartition('|')[0] for x in (PR.get(row) or {}).get('refutes') or [] if isinstance(x, dict))): continue  # its reader refuted this very finding
        else: keep.append((i, m))
    return keep


def _carried(U, s, S1, P, ch, S0=None):
    """The rulings as they stand now: a supported one holds while the figures moved since, all rows together, move the target less than the line of step_check.py (Kilian 2026-12-29: the narrow
    fix exemption). The script's own findings are worked out on the new figures every time."""
    import step_check
    was = {k: P[k]['held'] for k, _, r1 in ch if (P.get(k) or {}).get('held') is not None and P[k].get('verdict') == 'supported' and P[k].get('hash') != _h(r1['values'])}
    ok = step_check.stands(U, s, S1, was) if was else set(); now = {k: r1 for k, _, r1 in ch}
    out = {k: dict(g, hash=_h(now[k]['values']), read_hash=g.get('read_hash') or g['hash']) if k in ok else g for k, g in P.items()}
    if not S0: return out
    live, at = _in_use(U, s), {}
    for k in _near_use(U, s, S1, live, [k for k in now if (out.get(k) or {}).get('hash') != _h(now[k]['values'])]):
        g = P.get(k) or {}; at[k] = _h(_rows(_RI(live))[k]['values'])  # the set in use passed its own build: what it holds is not asked about again for a nudge, and what was found wrong with it stays found
        out[k] = dict(g if g.get('hash') == at[k] else dict(verdict='supported', why='as in the set in use'), hash=_h(now[k]['values']), read_hash=at[k])
    return out


def remember(U, s):
    """Rulings made before they kept their figures get them from a saved set that holds exactly those (step_check.py remember)."""
    import step_check
    rd = os.path.join(RUNS, U, s); lack = lambda P: {k for k, g in (P.get('rows') or {}).items() if g.get('hash') and g.get('held') is None}; ks = lack(_load(rd, 'pick_check.json')); at = {}
    if not ks: return []
    for X in step_check.past(U, s):
        R = _rows(_RI(X)); H = step_check.held(X, s)
        for k in ks & set(R): at.setdefault((k, _h(R[k]['values'])), step_check._raw(X, k, H))
    with _locked(rd):
        P = _load(rd, 'pick_check.json'); out = [k for k in sorted(lack(P)) if at.get((k, P['rows'][k]['hash'])) is not None]
        for k in out: P['rows'][k]['held'] = at[k, P['rows'][k]['hash']]
        if out: _save(os.path.join(rd, 'gate', 'pick_check.json'), P)
    return out


def _in_use(U, s):
    """The set in use as last saved, None for an unfinished round."""
    import step_check
    return step_check._saved(U, s) if step_check.finished(U, s) else None


def _near_use(U, s, S1, live, ks):
    """Of the rows ks, those that moved so little from the set in use that together they move the target less than the line of step_check.py. It needs no reading that kept its figures (Nvidia
    2026-12-29: two readers for a 0.07% change, its readings being older than that). A row code works out from others moves by what they moved."""
    import step_check
    if not live or not ks: return set()
    R = _rows(_RI(live)); H1, H0 = step_check.held(S1, s), step_check.held(live, s); same = {k for k in ks if k in R and R[k]['values'] == _rows(_RI(S1)).get(k, {}).get('values')}
    new = step_check.scope(live, S1, s); was = {k: step_check._raw(live, k, H0) for k in new if k in H0 and k in H1}; ok = step_check.stands(U, s, S1, was) if was else set()
    return same | {k for k in ks if k in R and (k in ok or k not in new and len(ok) == len(new))}


RERUN = re.compile(r'UPDATE \d{4}-\d\d-\d\d: re-worked on the current lines of this set.*?is the calculation before the re-run\.(?: \|\| )?', re.S)  # the line derived_lines.py puts on top


def _texts(U, s, rd, S1, P):
    """text_review without what the set in use already says in the same words, other figures aside, and no reader ruled on: its own build ended with it."""
    import relative_dates as R
    T = text_review(rd, S1); live = _in_use(U, s) if any(date_state(P.get(k), o) for k, o in T.items()) else None
    if not live: return T
    C = R.Cal(_RI(S1)); L = text_review(rd, live); m = lambda o: ({w: _masked(RERUN.sub('', t), R, C) for w, t in o['shown'].items()}, {_masked(x, R, C) for x in o['lost']})
    return {k: o for k, o in T.items() if not (date_state(P.get(k), o) and k in L and m(L[k]) == m(o))}


def problems(U, s, recheck=True, whole=False):
    """[(hit id, message)] open problems for runs/U/SYM; [] when no gate round snapshot exists (nothing gated yet; whole: every row then)."""
    import relative_dates as R
    rd = os.path.join(RUNS, U, s); n, S0 = base(rd) if whole else last_gated(rd)
    if S0 is None: return []
    S1 = J(os.path.join(rd, 'supervisor.json')); C = R.Cal(_RI(S1)); src = S1.get('sources') or []
    ch = changed(S0, S1); rows = _rows(_RI(S1)); done = _done(U, s, S1); out = []
    hits = dropped(S0, S1)
    for k, r0, r1 in ch: hits += contradictions(k, r0, r1, C, src)
    pc0 = os.path.join(rd, 'gate', 'pick_check.json'); PR = _carried(U, s, S1, (J(pc0).get('rows') or {}) if os.path.exists(pc0) else {}, ch, not whole and not S0.get('unread'))
    for h in hits:
        i = _read_id(PR, h, hit_id(h, rows))
        if i in done or hit_id(h, rows) in done or refuted(PR, h, i, rows): continue
        out.append((i, f"{h['rule']} (RULES 49): {h['detail']}"))
    if recheck and ch:
        P = PR
        for k, r0, r1 in ch:
            got = P.get(k); hv = _h(r1['values'])
            if not got or got.get('hash') != hv or S0.get('unread') and got.get('shown') != reading(k, r0, r1, C, src, rows):
                i = f'pick-recheck-missing|{k}|{hv}'
                out.append((i, f"pick-recheck-missing (RULES 49): {k} changed after gate round {n} and has no checker result for its "
                               f"current values: python3 {HERE}/pick_check.py brief {U} {s}, a checker agent on each file it writes (both at once), "
                               f"then python3 {HERE}/pick_check.py record {U} {s} FILE for each answer"))
            elif got.get('verdict') != 'supported':
                i = failed_id(k, got.get('read_hash') or hv, got, S0)
                if i not in done and failed_id(k, hv, got, S0) not in done:
                    out.append((i, f"pick-recheck-failed (RULES 49): the checker found {k} {got.get('verdict')}: {got.get('why', '')[:300]} "
                                   f"(statement: \"{str(got.get('statement') or '')[:160]}\", {got.get('source') or ''})"))
    if recheck:  # gated dated sentences no longer written as gated: the checker rules them (text_review); a text edit needs a new ruling
        pc = os.path.join(rd, 'gate', 'pick_check.json'); P = J(pc).get('rows', {}) if os.path.exists(pc) else {}
        for k, o in (_texts(U, s, rd, S1, P) if not whole and not S0.get('unread') else text_review(rd, S1)).items():
            got = P.get(k)
            if date_state(got, o):
                out.append((f'pick-recheck-missing|{k}|text|{o["tsha"]}', f"pick-recheck-missing (RULES 47, 49): {k} no longer writes a dated sentence "
                            f"as gated (\"{o['lost'][0][:160]}\"): python3 {HERE}/pick_check.py brief {U} {s}, a checker agent on "
                            f"each file it writes (both at once), then python3 {HERE}/pick_check.py record {U} {s} FILE for each answer"))
            elif got.get('verdict') != 'supported':
                i_ = f'pick-recheck-failed|{k}|text|{o["tsha"]}'
                if i_ not in done:
                    out.append((i_, f"pick-recheck-failed (RULES 47): the checker found {k} still makes a dated claim without its date: "
                                    f"{str(got.get('why', ''))[:300]} (gated: \"{o['lost'][0][:160]}\")"))
    if out and recheck and _RI(S1).get('no_reading'):  # Kilian ordered these figures live without a review (step_check.unread_by_order: his words, proven, for these figures alone)
        import step_check
        free = step_check.unread_by_order(S1); out = [x for x in out if not (x[0].startswith('pick-recheck-missing|') and re.sub(r'^date\|', '', x[0][len('pick-recheck-missing|'):]).split('|')[0] in free)]
    return _over(U, s, S1, out, PR, ch) if out and recheck and not whole and not S0.get('unread') and round_done(U, s) else out


def refuse(U, s, step):
    P = problems(U, s)
    if not P: return
    sys.exit(f'REFUSED (RULES 49, pick_check.py) {s} {U} {step}: {len(P)} row(s) changed after the last gate round are not re-checked '
             'against their sources, or contradict them:\n- ' + '\n- '.join(m for _, m in P) +
             '\nNever fix a contradiction silently: card it to Kilian (RULES 4) as a judgment_calls_for_kilian entry with '
             '"pick_check": "<id>" (ids: python3 ' + f'{HERE}/pick_check.py check {U} {s}); his decision closes it, unless it is no choice for him: a '
             f'fix rebuilt from filed data, or a sized sweep booking its middle, with no option over 5% and no method change, is closed by the '
             f'thread (python3 {HERE}/pick_check.py close {U} {s} N --basis filed|sweep --pick LABEL --why EVIDENCE) and Kilian gets its one '
             f'plain-English line, no card (Kilian 2026-12-14). When an independent reader fails every other option, names no good view that is not listed and rules the booked path stands (option_read.py, RULES 51 i), the thread closes it with close {U} {s} HIT_ID --basis only --why EVIDENCE, if what is booked moves the target by 5% or less. A card whose options all move '
             f'the research target (12m) under 0.5% is not carded (RULES 51): python3 {HERE}/zero_move.py trace {U} {s}, fix the model if the '
             f'change does not carry through, else zero_move.py decide closes the hit. No override.')



# ------------------------------------------------------------------------------------------------ thread-closed hits
# Kilian 2026-12-14, CRDO exempt-share card rebuilt from three filed 10-Q quarters: "WHY IS IT A CARD THEN STOP DOING THIS".
# A re-check hit the thread fixed on filed data, or sized as a sweep that books its evidence-based middle, is not a choice for
# Kilian: the thread closes it and tells him in one plain-English line what was booked and why. Real choices stay cards: an option
# moving the research target (12m) by more than judgment_check.CARD_PCT (his 5% line), a method change, a hit not re-checked.
STANDING_1214 = 'cmsg_01HdhANNPxz1f5xqDwR22cfLEDGpcsS7hRh7ysePB1dZ6u'  # Kilian 2026-12-14 "WHY IS IT A CARD THEN STOP DOING THIS"
FILED = re.compile(r'\b(?:10-[KQ]|8-K|20-F|6-K|40-F|S-1|DEF 14A)\b|sec\.gov/', re.I)
METHOD = re.compile(r'\bmethod\b|\bmethodology\b', re.I)
SRC = re.compile(r'\bsrcs?\.?\s*#?(\d+)', re.I)


def _src_ids(o):
    t = ' '.join(str(x) for x in (o.get('sources') or [])) + ' ' + str(o.get('reasoning') or '')
    return sorted({int(m) for m in SRC.findall(t)})


def filed_sources(o, sources):
    """1-based source numbers an option cites that are SEC filings (form named in the title, kind filing, or a sec.gov url)."""
    out = []
    for n in _src_ids(o):
        if 1 <= n <= len(sources):
            x = sources[n - 1] or {}
            if str(x.get('kind') or '').lower() == 'filing' or FILED.search(f"{x.get('title') or ''} {x.get('url') or ''}"): out.append(n)
    return out


def closable(c, basis, pick, sources, open_ids):
    """'' when the thread may close card c on `basis` booking `pick`, else the reason it stays a card."""
    try: import judgment_check as JC; card_pct = JC.CARD_PCT
    except Exception: card_pct = 5.0
    if basis not in ('filed', 'sweep'): return f'--basis must be filed or sweep, not {basis}'
    if not c.get('pick_check'): return 'the card names no pick_check hit'
    if c['pick_check'] not in open_ids:
        return f"its pick_check {c['pick_check']} is not an open re-check hit of the current values (python3 {HERE}/pick_check.py check U SYM lists them)"
    if str(c['pick_check']).startswith('pick-recheck-missing|'): return 'the row has not been re-checked yet: run the checker first'
    try: import zero_move as ZM; is_open = ZM._open(c)
    except Exception: is_open = not str(c.get('status') or '').lower().startswith(('decided', 'withdrawn'))
    if not is_open and not str(c.get('status') or '').lower().startswith('withdrawn'): return f"the card is already {c.get('status')}"
    O = [o for o in c.get('options') or [] if isinstance(o, dict)]
    labs = [str(o.get('label') or '') for o in O]
    if pick not in labs: return f'--pick must be one of the option labels: {labs}'
    fe = [o.get('fv_effect_pct') for o in O]
    if len(O) < 2 or not all(isinstance(e, (int, float)) for e in fe): return 'every option must be engine-sized (judgment_check.py size) first'
    big = [f'{l} {e:+.2f}%' for l, e in zip(labs, fe) if abs(e) > card_pct]
    if big: return f"an option moves the research target (12m) by more than {card_pct}% ({', '.join(big)}): that is Kilian's choice"
    txt = ' '.join([str(c.get('question') or ''), str(c.get('context') or '')] + [f"{o.get('label')} {o.get('reasoning') or ''}" for o in O])
    if c.get('method_change') or any(o.get('method_change') for o in O) or METHOD.search(txt): return 'it is a method choice: that is Kilian\'s choice'
    o = O[labs.index(pick)]
    if basis == 'filed':
        if o.get('booked') is not True: return f'a filed-data close books the fix as built: the pick "{pick}" is not the booked option'
        if not filed_sources(o, sources): return f'the pick "{pick}" cites no SEC filing among its sources (src N pointing at a 10-Q/10-K/8-K or sec.gov entry)'
    else:
        if len(O) < 3 or len(O) % 2 == 0: return 'a sweep needs an odd number (3+) of sized options so it has one middle'
        mid = sorted(range(len(O)), key=lambda i: fe[i])[len(O) // 2]
        if labs[mid] != pick: return f'the pick is not the sweep\'s middle option ("{labs[mid]}", {fe[mid]:+.2f}%)'
        if not _src_ids(o): return f'the pick "{pick}" cites no source'
    return ''


def closable_pick(c, sources, open_ids):
    """(basis, pick) when the thread can close card c itself, else None (zero_move.problems flags such a card: RULES 49)."""
    O = [o for o in (c or {}).get('options') or [] if isinstance(o, dict)]
    fe = [o.get('fv_effect_pct') for o in O]
    cand = [('filed', str(o.get('label') or '')) for o in O if o.get('booked') is True]
    if len(O) >= 3 and len(O) % 2 and all(isinstance(e, (int, float)) for e in fe):
        cand.append(('sweep', str(O[sorted(range(len(O)), key=lambda i: fe[i])[len(O) // 2]].get('label') or '')))
    for b, l in cand:
        if not closable(c, b, l, sources, open_ids): return b, l
    return None


def close(U, s, n, basis, pick, why):
    """Thread closes a re-check hit card itself (filed-data fix or sweep middle); prints the one line for Kilian."""
    rd = os.path.join(RUNS, U, s); p = os.path.join(rd, 'supervisor.json'); d = J(p)
    cards = d.get('judgment_calls_for_kilian') or []
    if not (0 <= n < len(cards)): sys.exit(f'REFUSED: no card {n} in {p}')
    if not (why or '').strip(): sys.exit('REFUSED: --why must give the evidence for what is booked (plain English)')
    c = cards[n]; open_ids = {i for i, _ in problems(U, s, whole=True)}
    r = closable(c, basis, pick, d.get('sources') or [], open_ids)
    if r: sys.exit(f'REFUSED (RULES 49): card {n} stays a card for Kilian (RULES 4): {r}.')
    O = [o for o in c['options'] if isinstance(o, dict)]; fe = [o['fv_effect_pct'] for o in O]
    o = next(o for o in O if str(o.get('label')) == pick)
    utc = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    c['status'] = 'decided'; c['card_id'] = STANDING_1214
    c['decided'] = dict(chose=pick, by='thread under Kilian 2026-12-14 (pick_check.py close, RULES 49)', card=STANDING_1214, basis=basis,
                        filed_sources=filed_sources(o, d.get('sources') or []) if basis == 'filed' else None,
                        range_pct=[min(fe), max(fe)], why=why.strip(), utc=utc)
    json.dump(d, open(p, 'w'), indent=1)
    booked = next((str(x.get('label')) for x in O if x.get('booked') is True), None)
    print(f'CLOSED card {n} ({c.get("item")}): {pick}, basis {basis}. Range {min(fe):+.2f}% to {max(fe):+.2f}%.')
    if booked != pick: print(f'The pick is not the booked option ({booked}): apply it to the set now (name_update.py fix U SYM BUILD.py) and finish.')
    how = 'rebuilt from the filed figures' if basis == 'filed' else 'the middle of the sized range'
    print(f'Reply line (plain English, no ids, RULES 52): "Booked {pick} myself, {how}: {why.strip()} '
          f'(the alternatives moved the research target (12m) {min(fe):+.2f}% to {max(fe):+.2f}%)."')

# the blocks judgment_check.py size and card_refresh.py stamp with the minute they ran
STAMPED = ('sized', 'sizing', 'rendered', 'text_frozen', 'judgment_alternatives_sized')


def set_md5(raw):
    """Hash of a set's content. Only the run time in the STAMPED blocks is left out: a build checked clean at 11:04 and applied at
    11:06 is the same set (2026-12-22). Every other field counts, other times included."""
    def strip(o, k=''):
        if isinstance(o, dict): return {a: strip(b, a) for a, b in o.items() if not (a == 'utc' and k in STAMPED)}
        return [strip(x) for x in o] if isinstance(o, list) else o
    return hashlib.md5(json.dumps(strip(json.loads(raw)), sort_keys=True).encode()).hexdigest()


def fixcheck_problem(rd):
    """2026-12-16 (INTC 11-24: this re-check passed three builds that the fix then refused 38 times): a re-check of a build applied
    to the round (supervisor.json differs from the committed copy) needs `name_update.py fixcheck` clean for exactly this state."""
    import subprocess
    sp = os.path.join(rd, 'supervisor.json'); cur = open(sp, 'rb').read()
    r = subprocess.run(['git', '-c', 'safe.directory=*', 'show', f'HEAD:./{os.path.basename(sp)}'], cwd=rd, capture_output=True)
    if r.returncode != 0 or r.stdout == cur: return None  # not committed (a new round, a test) or nothing applied: fix/finish still check
    fp = os.path.join(rd, 'gate', 'fixcheck.json'); fc = (J(fp) or {}) if os.path.exists(fp) else {}
    if fc.get('clean') is True and fc.get('supervisor_md5') == set_md5(cur): return None
    return ('the round holds an applied build that name_update.py fixcheck has not passed clean for this exact state '
            f"({'last fixcheck: ' + str(len(fc.get('refused') or [])) + ' refusal(s)' if fc else 'no fixcheck yet'}). Restore the round, run "
            'python3 name_update.py fixcheck U SYM BUILD[,BUILD], fix the builds until it is clean, re-apply them, then brief')


def brief(U, s):
    import relative_dates as R
    import step_check
    rd = os.path.join(RUNS, U, s); n, S0 = base(rd)
    _fp = fixcheck_problem(rd)
    if _fp: sys.exit(f'REFUSED (pick_check brief) {s} {U}: {_fp}.')
    if S0 is None: sys.exit(f'{s} {U}: the copy of gate round {n} cannot be read')
    os.makedirs(os.path.join(rd, 'gate'), exist_ok=True)
    S1 = J(os.path.join(rd, 'supervisor.json')); src = S1.get('sources') or []; C = R.Cal(_RI(S1)); ch = changed(S0, S1)
    import copy, derived_sync
    D1 = copy.deepcopy(S1); derived_sync.apply(D1, U, s); late = [k for k, _, _ in changed(S1, D1)]
    if late: sys.exit(f'REFUSED (pick_check brief) {s} {U}: {", ".join(late)[:300]} still hold what they held before this fix; code works them out from other lines. Run python3 {HERE}/derived_sync.py sync {U} {s}, then write the brief: a checker of '
                      'the older figures would have to read them again (one was lost that way on 2026-12-23).')
    TR = _texts(U, s, rd, S1, _load(rd, 'pick_check.json').get('rows', {})) if not S0.get('unread') else text_review(rd, S1); at_ = rd if os.environ.get('VAL_RUN_ROOT') else f'runs/{U}/{s}'  # a draft in a folder of its own: its checker reads and answers there, not in the live round
    if not ch and not TR: print(f'{s} {U}: no row changed after gate round {n}'); return
    if not S0.get('unread') and round_done(U, s): print(f'{s} {U}: ' + step_check.OVER.replace('step_check.py check', 'pick_check.py check')); return
    P = _carried(U, s, S1, _load(rd, 'pick_check.json').get('rows', {}), ch, not S0.get('unread')); done = _done(U, s, S1); rws = _rows(_RI(S1)); left = 0; made = []

    def once():
        """A printer that writes each text once in its file and afterwards says where it stands."""
        at = {}
        def say(text, where):
            if text in at and len(at[text]) + 24 < len(text): return f'[same text as under {at[text]}]'  # source: 24 is the length of the words around the place
            at.setdefault(text, where); return text
        return say

    def out(name, answer, L, shown):
        """Write one brief. Its id, and what it showed for each row, are kept for `record`."""
        text = ''.join(L); bid = _sha(text); p = os.path.join(rd, 'gate', name)
        text = text.replace('BRIEF_ID', bid)
        with _locked(rd):
            _batch(rd, bid, 'dates' if 'dates' in name else 'figures'); B = _load(rd, 'pick_check_briefs.json'); B[bid] = shown; _save(os.path.join(rd, 'gate', 'pick_check_briefs.json'), B)
            with open(p, 'w') as f: f.write(text)
        made.append((p, f'{at_}/gate/{answer}', len(shown), len(text)))

    L, shown, say = [f"# Pick re-check: {s} {U} (RULES 49)\n",
         f"You are an independent citation checker. These rows of {at_}/supervisor.json {'have no reviewed copy left to compare with' if S0.get('unread') else f'changed AFTER gate round {n} (a card pick or an edit after the gate)'}, "
         "so no checker is known to have seen what they say now. For EACH row: open every source it cites (the saved copy "
         f"under {at_}/sources/ or the URL; use valuation/source_ladder.py exhaust URL before saying one will not open), find every "
         "dated statement about this row's business (capacity, launches, contracts, roll-offs, hits, guided timing), resolve any relative "
         "time phrase against the day it was said on the fiscal calendar (RULES 47), and test whether the NEW quarter path agrees with each, "
         "quarter by quarter (a step, a ramp, a drop, its timing). The old path passed the gate: say what the change breaks.\n",
         "verdict: supported (every dated statement agrees with the new path, and the new figures are sourced or are Kilian's stated pick "
         "applied with a sourced quarter shape) | contradicts (a dated statement says the path moves differently in a quarter: quote it) "
         "| unsupported (a new figure or quarter shape has no source, e.g. a total spread on a template shape).\n",
         f'Write JSON to {at_}/gate/pick_check_agent.json: {{"brief": "BRIEF_ID", "rows": [{{"row": KEY, "verdict": ..., "statement": "exact quote", '
         '"source": "src N URL", "period": "absolute period", "why": "one or two sentences, quarter by quarter", '
         '"refutes": [{"hit": "<finding id>", "why": "reason"}]}]}. "refutes" only on a supported row, one entry per script finding '
         'listed under that row that the evidence refutes, its id copied exactly; a finding you confirm is not refuted: rule the row contradicts. '
         'Change nothing else.\n'], {}, once()
    for k, r0, r1 in ch:
        h = contradictions(k, r0, r1, C, src); ids = [hit_id(x, rws) for x in h]; cs = _cites(list(r1['texts'].values()), r1['source_ids'], src)
        lines = [f"{nm}: {ti[:200]} | {src[int(nm.split()[1]) - 1].get('url')} | {src[int(nm.split()[1]) - 1].get('date') or src[int(nm.split()[1]) - 1].get('published') or ''}\n" for nm, ti in cs]
        hv, xs = _h(r1['values']), row_sha(r1, lines, ids); got = P.get(k) or {}
        closed = got.get('verdict') == 'supported' or failed_id(k, hv, got, S0) in done
        waiting = [i for x, i in zip(h, ids) if not {i, j := _read_id(P, x, i)} & done and not refuted(P, x, j, rws)]
        if got.get('hash') == hv and (got.get('shown') == xs or not S0.get('unread')) and closed and not waiting: left += 1; continue  # as problems() asks it: other words round the same figures are no reason to read again (Vistra 2026-12-29: gen_price read twice in 13 minutes on the same path; the dated sentences have their own reader below)
        shown[k] = dict(hash=hv, shown=xs, held=step_check._raw(S1, k))
        a = r1['actual']
        L.append(f"\n## {k}\nlabels: {r1['labels'][a:]}\ngated: {[round(x, 2) for x in (r0 or {}).get('values', [])[a:]]}\nnow:   {[round(x, 2) for x in r1['values'][a:]]}\n")
        for t, v in r1['texts'].items(): L.append(f"{t} (now): {say(_current(v)[:3000], f'{k}, {t} (now)')}\n")
        for t, v in (r0 or {}).get('texts', {}).items():
            if _current(v) != _current(r1['texts'].get(t, '')): L.append(f"{t} (gated): {say(_current(v)[:2000], f'{k}, {t} (gated)')}\n")
        L += lines
        if h:  # each with the id the recorder reads in "refutes" (2026-12-14 T hi_arpu: ids missing, so no checker could close a hit)
            L.append('script findings to confirm or refute (id: finding):\n' + ''.join(f"- {i}: {x['detail']}\n" for x, i in zip(h, ids)))
    if shown:
        import step_check   # 2026-12-22 and 23: readers spent up to half their run looking for pages that lay in the round's folder; after row_sha, so a ruled row stays ruled
        out('brief_pick_check.md', 'pick_check_agent.json', L + [step_check.copies(rd, ''.join(L))], shown)
    # design review 2026-12-21 (Kilian 2026-12-21 "GET RID OF THEM"): only the date question for these, not the figure verdicts
    L, shown, say = [f"# Dated sentences no longer written as gated: {s} {U} (RULES 47: a fix never deletes a resolved date)\n"
         f"You are an independent checker of {at_}/supervisor.json. For EACH key below: the gated text dated a claim; the current text no "
         "longer has that sentence. Read the current texts shown. Rule \"contradicts\" when the claim is still made without saying when (quote it "
         "in why); \"supported\" when the claim was removed, or now states another period. For each claim that now states another period, copy that "
         "current sentence exactly into the \"statement\" list; a claim that was removed adds nothing to it. Do not judge the figures here and open no "
         "source. A key marked as ruled before shows only what is new since: does a new sentence make one of the claims without saying when? "
         "Use the key as \"row\".\n"
         f'Write JSON to {at_}/gate/pick_check_agent_dates.json: {{"brief": "BRIEF_ID", "rows": [{{"row": KEY, "verdict": ..., '
         '"statement": [], "why": "one sentence"}]}. Change nothing else.\n'], {}, once()
    for k, o in TR.items():
        got = P.get(k) or {}; st = date_state(got, o)
        if not st and (got.get('verdict') == 'supported' or f'pick-recheck-failed|{k}|text|{o["tsha"]}' in done): left += 1; continue
        known = set(got['seen']) if st == 'new' else set(); see = o['shown']
        L.append(f"\n## {k}\ngated dated sentences no longer written:\n" + ''.join(f'- {x}\n' for x in o['lost']))
        if st == 'new':
            see = {w: t for w, t in o['shown'].items() if _said([t]) - known}
            L.append(f"ruled before: {got.get('verdict')}: {got.get('why')}\nnew sentences since:\n"
                     + ''.join(f'- {t[a:e].strip()}\n' for t in see.values() for a, e in _sent_spans(t) if _sha(_plain(t[a:e])) not in known))
        L.append(('the texts they stand in:\n' if st == 'new' else 'current texts:\n') + ''.join(f"{w}: {say(t, f'{k}, {w}')}\n" for w, t in see.items()))
        shown[k] = dict(tsha=o['tsha'], seen=sorted(_said(see.values()) | known), asked=sorted({_sha(_norm(x)) for x in o['lost']} | (set(got['asked']) if st == 'new' else set())),
                        **({'before': _quotes(got.get('statement'))} if st == 'new' else {}))
    if shown: out('brief_pick_check_dates.md', 'pick_check_agent_dates.json', L, shown)
    if not made: print(f'{s} {U}: every row changed after gate round {n} is ruled on what it says now ({left})'); return []
    for p, answer, k, c in made: print(p); print(f'  {k} rows, {c} characters; its checker writes {answer}, then: python3 {HERE}/pick_check.py record {U} {s} {answer}')
    print(f'{left} rows already ruled on what they say now are left out.' + (' Start both checkers together.' if len(made) > 1 else ''))
    return [(p, answer) for p, answer, _, _ in made]


def record(U, s, f):
    rd = os.path.join(RUNS, U, s); n, S0 = base(rd)
    S1 = J(os.path.join(rd, 'supervisor.json')); ch = {k: r1 for k, _, r1 in changed(S0, S1)} if S0 else {}
    TR = text_review(rd, S1)
    A = J(f); rows = A.get('rows') if isinstance(A, dict) else None
    if not isinstance(rows, list): sys.exit('REFUSED: the checker file needs {"rows": [...]}')
    briefs = _load(rd, 'pick_check_briefs.json'); was = briefs.get(str(A.get('brief')))
    if briefs and was is None: sys.exit('REFUSED: the checker file needs "brief": the id written in the brief it answers')
    import relative_dates as R
    C = R.Cal(_RI(S1)); src = S1.get('sources') or []; rws = _rows(_RI(S1)); gated = {k: r0 for k, r0, _ in changed(S0, S1)} if S0 else {}
    now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'); bad, new, stale = [], {}, []
    for r in rows:
        k = r.get('row')
        if k not in ch and k not in TR: bad.append(f'{k}: not a row changed after gate round {n} nor one listed for a dated sentence'); continue
        if was is not None and k not in was: bad.append(f'{k}: not a row of the brief this file answers'); continue
        if r.get('verdict') not in VERDICTS: bad.append(f'{k}: verdict must be one of {VERDICTS}'); continue
        if not str(r.get('why') or '').strip(): bad.append(f'{k}: why is empty'); continue
        if any(not isinstance(x, dict) or not str(x.get('hit') or '').startswith('pick-dated-contradiction|' + k + '|') or not str(x.get('why') or '').strip()
               for x in r.get('refutes') or []):
            bad.append(f'{k}: each refutes entry needs "hit" (a pick-dated-contradiction id of this row) and "why" (the reason)'); continue
        if r.get('refutes') and r.get('verdict') != 'supported': bad.append(f'{k}: only a supported verdict can refute a hit'); continue
        w = (was or {}).get(k) or {}
        if k in ch:
            r1 = ch[k]; keep = dict(hash=_h(r1['values']))
            if w:
                cs = _cites(list(r1['texts'].values()), r1['source_ids'], src)
                lines = [f"{nm}: {ti[:200]} | {src[int(nm.split()[1]) - 1].get('url')} | {src[int(nm.split()[1]) - 1].get('date') or src[int(nm.split()[1]) - 1].get('published') or ''}\n" for nm, ti in cs]
                keep['shown'] = row_sha(r1, lines, [hit_id(x, rws) for x in contradictions(k, gated[k], r1, C, src)])
        else:
            keep = dict(tsha=TR[k]['tsha'])
            if w:
                keep.update(seen=w['seen'], asked=w['asked'])
                if r['verdict'] == 'supported' and not _quoted(r.get('statement'), TR[k]['shown'].values()) and w['tsha'] == TR[k]['tsha']:
                    bad.append(f'{k}: "statement" is not a sentence of the current texts; copy it exactly, or leave it empty when the claim was removed'); continue
                r = dict(r, statement=list(dict.fromkeys((w.get('before') or []) + [str(x) for x in _quotes(r.get('statement'))])))  # after a reading of only the new sentences the ruling still rests on the earlier ones too
        if k in ch and w and w.get('held') is not None and not S0.get('unread'):
            keep = dict(keep, hash=w['hash'], shown=w['shown'])  # a fix made while the checker read: the ruling is on what it was shown, and problems() measures what moved since
            keep['held'] = w['held']
        elif k in ch and w and w.get('held') is not None: keep['held'] = w['held']
        if w and any(w.get(x) != keep.get(x) for x in ('hash', 'shown', 'tsha')): stale.append(k); continue
        new[k] = dict(r, utc=now, after_round=n, **keep)
    miss = [k for k in list(ch) + list(TR) if k not in {r.get('row') for r in rows}]
    if bad: sys.exit('REFUSED: ' + '; '.join(bad))
    with _locked(rd):  # the read, the merge and the write: two answers recorded together both stay
        _batch(rd, str(A.get('brief'))); P = _load(rd, 'pick_check.json') or dict(rows={}); P['rows'].update(new); _save(os.path.join(rd, 'gate', 'pick_check.json'), P)
        if (S0 or {}).get('unread') and not problems(U, s, whole=True):
            _save(os.path.join(rd, 'gate', 'supervisor_r0.json'), S1)  # read in full: what later edits are compared with
    print(json.dumps(dict(symbol=s, round=U, recorded=len(new), not_in_file=miss)))
    if stale: sys.exit(f'NOT RECORDED ({len(stale)}): changed since the brief was written, so the checker did not see what they say now; run brief again: ' + '; '.join(stale))


def _live():
    """{name: round its newest result reads} (research_leg.set_file)."""
    out, dates = {}, sorted((x for x in os.listdir(RUNS) if re.fullmatch(r'20\d\d-\d\d-\d\d', x)), reverse=True)
    names = {s for d in dates for s in os.listdir(os.path.join(RUNS, d))}
    for s in names:
        p = next((q for q in (os.path.join(RUNS, d, s, 'result.json') for d in dates) if os.path.exists(q)), None)
        try: m = p and re.fullmatch(r'runs/(20\d\d-\d\d-\d\d)/.+', str((J(p).get('research_leg') or {}).get('set_file')))
        except (OSError, ValueError): m = None
        if m: out[s] = m.group(1)
    return out


def _newest_gated():
    out = {}
    for d in sorted((x for x in os.listdir(RUNS) if re.fullmatch(r'20\d\d-\d\d-\d\d', x)), reverse=True):
        for s in os.listdir(os.path.join(RUNS, d)):
            if s in out or not os.path.exists(os.path.join(RUNS, d, s, 'supervisor.json')): continue
            if last_gated(os.path.join(RUNS, d, s))[0] is not None: out[s] = d
    return out


def sweep(write=True):
    """Every name's live round and its newest gated round: script hits, one line for the rows no checker has read since the last review, and
    a live round whose reviewed copy is gone (2026-12-22: unread rows were left out, and a missing copy read as clean)."""
    import scoped_finish
    R = {}; W = sorted(set(_newest_gated().items()) | set(_live().items()))
    def one(k):
        s, d = W[k]
        try:
            if last_gated(os.path.join(RUNS, d, s))[1] is None:
                P = problems(d, s, whole=True); un = [i for i, _ in P if i.startswith('pick-recheck-missing|')]; P = [(i, m) for i, m in P if i not in un]
                gone = f'{NOCOPY}: the copy the last review of this live round saw is gone, '
                if un: P.append((f'pick-recheck-nocopy|{s}', gone + f'so {len(un)} estimate row(s) are still to be read (pick_check.py brief {d} {s})'))
                elif not changed(dict(unread=True), J(os.path.join(RUNS, d, s, 'supervisor.json'))): P.append((f'pick-recheck-nocopy|{s}', gone + 'and its forecasts are not in the form this check reads: later edits to it are not listed'))
            else:
                P = problems(d, s); un = [i for i, _ in P if i.startswith('pick-recheck-missing|')]
                P = [(i, m) for i, m in P if i not in un]
                if un: P.append((f'pick-recheck-unread|{s}', f'{UNREAD}: {len(un)} row(s) edited after the last review and read by no checker since: ' + ', '.join(dict.fromkeys(re.sub(r'(?:\|text)?\|[^|]*$', '', i[len('pick-recheck-missing|'):]) for i in un))))
        except Exception as e: P = [(f'error|{s}', f'error: {type(e).__name__}: {str(e)[:200]}')]
        return [[i, m] for i, m in P]
    for (s, d), P in zip(W, scoped_finish._side_by_side(one, len(W))):  # each name in a copy of this process: one after another they took 46 s (2026-12-24)
        if P: R[s if s not in R else f'{s} {d}'] = dict(round=d, hits=[dict(id=i, msg=m) for i, m in P])
    if write: json.dump(dict(utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), names=R), open(os.path.join(HERE, 'data', 'pick_check_sweep.json'), 'w'), indent=1)
    return R


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(2)
    if a[0] == 'check':
        P = problems(a[1], a[2].upper())
        for i, m in P: print(f'[{i}]\n  {m}')
        print(f'{len(P)} problem(s)'); sys.exit(1 if P else 0)
    if a[0] == 'brief': brief(a[1], a[2].upper())
    elif a[0] == 'close':
        import argparse
        ap = argparse.ArgumentParser(prog='pick_check.py close U SYM N'); ap.add_argument('--basis', required=True)
        ap.add_argument('--pick'); ap.add_argument('--why', required=True); o = ap.parse_args(a[4:])
        if o.basis == 'only':  # N is the hit id: no card exists when one option is left
            import option_read; U, s = a[1], a[2].upper(); print(option_read.close(U, s, a[3], o.why, {i for i, _ in problems(U, s, whole=True)})); sys.exit(0)
        if not o.pick: ap.error('--pick is needed')
        close(a[1], a[2].upper(), int(a[3]), o.basis, o.pick, o.why)
    elif a[0] == 'record': record(a[1], a[2].upper(), a[3])
    elif a[0] == 'sweep':
        R = sweep()
        for s, v in R.items():
            print(f"{s} {v['round']}: {len(v['hits'])} hit(s)")
            for h in v['hits']: print('  -', h['msg'][:400])
        print(f'{len(R)} name(s) with hits'); sys.exit(1 if R else 0)
    else: print(__doc__); sys.exit(2)
