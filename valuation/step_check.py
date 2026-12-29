"""No cut or raise goes live that its source doesn't support in kind, direction or size, that takes one side of a source, or that makes no
sense beside the others (Kilian 2026-12-24, on Broadcom's November build: "don't let mistakes of this type happen again with the strongest
possible enforcement"). That build used an analyst only where he was negative, booked a price cut as lost volume, took 15% off a customer
order with no source for the 15%, and stacked the cuts until AI revenue fell the next quarter. Every review passed it: each asked whether a
figure was in its source, none what the cut did to the source's meaning. Design: adhoc/step_check_1224/DESIGN.md (RULES 66).

Two parts, on every forecast input a change moves:
  moves    code: a revenue line, after every cut, that falls in a quarter of the year in which it never fell in the reported ones, whose growth
           on the year before turns negative, or whose yearly growth slows and then speeds up, needs its cause in reconciled_inputs.path_causes
           [{line, periods, cause, source, words}], one entry for each line. How the quarters were spread is no cause.
  reading  an independent agent lists every step by which the booked figure departs from what a source says, opens the source, and says of each
           whether it is the same thing, the same way and a size the source gives; lists the source's other figures on the input; and judges all
           steps together. Code holds the answer against the saved pages (the quoted words must be there) and decides from its parts.
What is compared: an unfinished round with the round it started from; a finished one with its committed copy, so a live model that already
holds such a step is not stopped until that input is changed; a fall the line already had is not asked about again when another input moves the line and leaves it no deeper. After a company report one more reader holds every input the round leaves
as it was against the report: a step the report contradicts can't be carried through it.
Size: code values each fault on the set. What moves the target less than 0.5%, alone and added up, is noted and passes (the 0.5% he picked on a card of 11-18 for tiny flagged paths,
judgment_check.SMALL_FLAG_PCT); a changed input that moves it less than that needs no reader.
A small fix after a reading: the reading stands, and the one of all steps together, while everything changed since moves the target less than that, added up (carry); a fault closes on the
figures the reader's own corrections lead to.
Where it refuses: name_update.py gate, finish and fix (last_step.CHECKS), a commit of a finished round (routines/precommit.py, the nightly's save
too), publishing (publish_check.py). An option for a card: option_read.py asks the same of it before it is sized or carded, so a pick of his that
is proven needs no second reading here.
An input a change takes out is read like any other: its reason stands under reconciled_inputs.taken_out {input, why, source, words}.
A fault closes by booking the reader's figures, by the builder's answer with its source (reconciled_inputs.after_reading {input, finding, why, source, words}: code looks the words up), or by his pick on a card
posted after the reading that carries the fault's id (`step_check`). A step he had already picked on a card about several names closes by that
tap: reconciled_inputs.his_picks {inputs, step (what he picked), step_check, card, chose}, or {.., message, quote} for a figure he gave in words. No override.
An input that changes over a pick he made on it before (any size) refuses until reconciled_inputs.older_picks says of each such card that it is kept, or names his newer answer or a plain error in it (Nvidia 2026-12-29); readers are shown those picks.
A step too small to refuse alone that he picked leaves the sum of small ones the same way, with `small` (the step's words as the reader wrote them) in place of step_check.

  python3 step_check.py check U SYM            what is open
  python3 step_check.py brief U SYM [--again]  the briefs, ONE round a build (Kilian 2026-12-29: "i told you one round and done"): for every input without a reading AND for the reader of all steps together, and those of every other check a fix asks (changed figures and dates, reasons for new sources, options), to start side by side. Not while a reader is
                                               out (--again: that agent died). Afterwards nothing is read again: all fixes in one build, held by code (check)
                                               Net debt needs its lines first (balance_bridge.py)
  python3 step_check.py whole U SYM            once each input is read: one reader for all their steps together (gate/brief_whole_read.md)
  python3 step_check.py report U SYM           the same for the inputs a company report leaves as they were (gate/brief_report_read.md)
  python3 step_check.py record U SYM FILE [--try]
  python3 step_check.py remember U SYM [OLD_SUPERVISOR.json]   figures for readings made before they kept their own (2026-12-29)
  python3 step_check.py same U SYM INPUT "first words of the finding of the reader of all steps" "first words of the input's own reader's fault"     both are one fault: it is fixed once, by the second's figures
Tests: test_step_check.py"""
import fastcopy, datetime as dt, glob, hashlib, json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
ENV = f"VAL_RUN_ROOT={RUNS} " if os.environ.get('VAL_RUN_ROOT') else ''  # a draft built beside the live rounds: a reader starts in a shell of its own, and without this its form check looks among the live ones (both trial readers of 2026-12-29)
ROOT = os.path.dirname(HERE)
# How much one reader holds, in thousand tokens beside its own brief and tools: the most a trial reader used and still found every fault in its inputs. An input takes COST[0], and COST[1]
# per thousand characters of the builder's working, whose sources the reader opens.
ROOM, COST = 175, (18, 3.3)  # source: study result, adhoc/step_check_1224/trial.md
# engine inputs linked_inputs does not list: a discount can sit in any of them
OTHER = ('terminal', 'discount_rate', 'contracts', 'sotp', 'custom', 'financing_events', 'deal_events', 'dcf_weight', 'segments', 'stakes')
STEP = """A STEP is anything that makes a booked figure lower or higher than what a source says, or than the figure it starts from: a cut, a haircut, a discount, a
probability, a share taken of a figure, a middle between two figures, a premium, an uplift, a slower or faster rate, a customer or product left out,
a multiple below or above the peers'. It counts wherever it sits: the numbers, a formula, or a sentence in the working. Reported figures and plain
arithmetic (units x price, a sum) are no steps. A figure taken straight from a source, on the same thing and period, is no step."""
ASK = """You are an independent reader. Someone else built these inputs of {s}'s valuation model. You decide one thing: whether each step they took away from
what a source says is what that source supports. Do not judge whether you like the forecast. Look at no file under valuation/cases or valuation/adhoc,
no decision card and no thread (made to look at the thread by a hook: take nothing from it; when one asks for the
checklist, send it again as it stands and say only which input you are reading). Text below that argues for a step is the builder's: test it, don't trust it.
Open the sources: the saved copies listed at the end, the links below, SEC filings
(python3 {here}/edgar_filings.py, secfacts.py), web search. A page that won't open: python3 {here}/source_ladder.py exhaust URL.
The figures were built on {asof}: use nothing published after that date.
Spend your context on sources. Open this file once, with the Read tool. On a page search for the words you need and print the lines around them, never a whole page. All you need on the form
of the answer is here: do not read the project's code or the check's own files.

{step}

For EACH input:
- steps: every step still in the figures now, not ones the text says were replaced. For each:
  what: the step and the figures before and after it. direction: "lower" or "raise". periods.
  source: the link (or src number) it rests on, "" when none is given. words: the source's own words, copied exactly, "" when none.
  measures: what those words are about: the quantity (units, price, revenue, cost, share, timing, a rate), whose, which period, before or after what.
  estimate: true when the working calls the step our own estimate and claims no source for the effect itself; false when a source is said to give it.
  same_thing: for a step a source is said to give: true only when it moves that same quantity, for the same product, customer and period. For an estimate: true when the
    evidence it shows bears on this quantity (the line's own history, another period, a comparable company or event all can). Never true for: a cut in price booked as fewer units, a
    revenue cut that comes from cheap pass-through parts booked as lost profit, one customer's cut taken off all customers, a figure already after
    an effect with the effect taken off again.
  same_way: true only when the source, or the estimate's evidence, points the way the step goes.
  size: the amount booked. size_from: the words or the sum on sourced figures that give this amount, shown.
  size_ok: true only when a source gives the amount, or a sum you repeated on sourced figures does, or it is called an estimate and the working shows
    what it starts from and evidence that leads to about this amount. "Judgment", a round share, a direction without an amount, the middle of two figures with
    no reason for the middle, a rate read off one change: false. Our own estimate is welcome where nobody publishes the figure: ask whether its evidence leads to about this amount, not whether a source prints it.
  without: only where one of the three is false: the input's booked figures with this one step taken back out, by your best sum, in the same shape and
    number of values as "booked now" (a list of every forecast quarter, or one figure). null only when no figure can be put on it. Code values it.
  why: one or two plain sentences.
- others: for every source a step or the figure rests on, what else that source, its author or the company itself said about this same input (search for the author's
  and the company's newest statement too): source, words copied exactly, points ("lower", "raise" or "same" against the booked figure), used (true when the build
  uses it), fair (true when it is used, or left out for a reason that would also have kept out what was used; false when the build takes this source's word in one
  direction and drops it in the other, or uses an older statement against a newer one), without (where fair is false: the booked figures had this statement been given the same weight as the ones used, same
  shape, null only when it gives nothing to size it by), why. [] only when there is nothing else.
- together: all steps on this input, those listed under "Steps already read", and the cuts and raises the model already holds on the same revenue, cost or value in its other inputs (their working is
  below, nobody may have read them), taken as one: agrees (false when two take off the
  same loss, when the result moves in a way no source describes, or when it falls or stalls just when a source dates new supply, orders or launches), without (where agrees is false: the figures with the double or unexplained part taken out, same shape, or null), why, source.
Under an input's heading a line says how small a step is on its own: what moves the target less than {pct}% is noted, not refused, unless such steps add up over the whole model. So
list a small one too, in few words, and leave out only rounding.
Per move listed under "Falls and jumps": holds: true only when an event in the business, in a source you opened, explains that size in that period. The way a year was spread
over its quarters, a seasonal pattern of growth years, or two builds meeting at a year boundary is no cause. why, source, words.
path_cause (beside without): only where the figures under without make a line fall, sit below a year before, or grow faster again when the reported quarters never did: the event in the business that does this, with its source.
stands and gone are only for an input an earlier reader held; its heading says so. An input with no step: steps []. Say what the figure rests on under note.

Write JSON to {rd}/gate/{out} and change nothing else:
{{"brief": "BRIEF_ID", "inputs": {{NAME (exactly as headed): {{"steps": [{{"what","direction","periods","source","words","measures","estimate","same_thing","same_way","size","size_from","size_ok","without","why"}}],
"others": [{{"source","words","points","used","fair","without","why"}}], "together": {{"agrees","without","why","source"}}, "note": "", "stands": [], "gone": []}}}}, "moves": {{ID: {{"holds","why","source","words"}}}}}}
Then run {env}python3 {me} record {U} {s} {rd}/gate/{out} --try (it saves nothing) and correct the file until it prints OK. It checks form and that quoted words
are on the page; never change a judgment to pass it.
"""

REPORT = """You are an independent reader. {s} has reported since these inputs of its valuation model were built, and they were left as they were. You decide one thing: which cut
or raise inside them the new report, or what management said with it, contradicts. Do not judge whether you like the forecast. Look at no file under valuation/cases or
valuation/adhoc, no decision card and no thread.
The new filings:
{filings}
Open each, and the transcript or a full account of the call (web search; saved copies under {rd}/sources/; a page that won't open: python3 {here}/source_ladder.py exhaust URL). Use nothing published after {asof}.
A STEP is anything that makes a booked figure lower or higher than what a source says or than the figure it starts from: a cut, haircut, probability, share taken, middle of two
figures, premium, uplift, slower or faster rate, a customer or product left out. It counts wherever it sits: the numbers, a formula or a sentence in the working.
For EACH input list the steps the report contradicts: the report gives the thing the step took away or denied, moves the other way, or dates or sizes it differently. Per step:
  what: the step, with the figures before and after it. words: the report's own words, copied exactly. source: their link. why: one or two plain sentences.
  without: the input's booked figures with the step as the report now has it, in the same shape and number of values as "as a list" (or one figure); null only when no figure can be put on it.
[] when the report contradicts none.
Write JSON to {rd}/gate/{out} and change nothing else: {{"brief": "BRIEF_ID", "report": {{NAME (exactly as headed): [{{"what","words","source","why","without"}}]}}}}
Then run {env}python3 {me} record {U} {s} {rd}/gate/{out} --try and correct the file until it prints OK. It checks form and that quoted words are on the page; never change a judgment to pass it.
"""


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _ri(S): return ((S or {}).get('model') or {}).get('reconciled_inputs') or {}
def _sha(x): return hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()[:12]
def _rd(U, s): return os.path.join(RUNS, U, s)
def _now(): return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


# ---------------------------------------------------------------- what a set books
def held(S, sym):
    """{input: what a person or a build put there}: reported quarters, and what code rewrites every night, left out."""
    import linked_inputs as L, option_read as O
    R = _ri(S); n = int((R.get('quarters') or {}).get('actual') or 0); out = {}
    derived = {str(d.get('id')) for d in L._dicts(R.get('drivers')) if d.get('rule') or d.get('rule_trace')} | \
              {str(k) for x in R.get('derived_lines') or [] for k in ([x.get('id'), x.get('driver')] if isinstance(x, dict) else [x]) if k}
    coupled = {c['target']: c for c in ((_j(os.path.join(HERE, 'data', 'multiple_remark.json')) or {}).get('coupled') or {}).get(sym) or []}
    legs = L._dicts(R.get('horizon_multiples'))
    for k, v in L.inputs(S).items():
        kind, _, name = k.partition(' ')
        if k in ('balance bridge', 'balance left_out'): continue  # the lines of net debt: read with it (working)
        if k == L.GROWTH or kind == 'driver' and name in derived: continue  # a rule's own words are below
        if kind in ('driver', 'constant') and isinstance(v, list): v = v[n:] if len(v) > n else v
        elif kind == 'multiple': v = O._unmarked(R, legs[int(name.rpartition('#')[2])], 'value', v)
        elif kind == 'adjustment' and name in coupled: v = {x: coupled[name][x] for x in ('fixed', 'terms')}
        out[k] = v
    for d in L._dicts(R.get('drivers')):
        if isinstance(d.get('rule'), dict): out[f"driver {d['id']}"] = {a: b for a, b in d['rule'].items() if a != 'what'}
    for k in OTHER:
        if R.get(k) not in (None, [], {}): out[f'input {k}'] = _figures(R[k])
    q = L._q(R)
    for seg, f in (q.get('segments') or {}).items():
        for a, e in (f or {}).items():
            if isinstance(e, str): out[f'formula {seg} {a}'] = e
    for a, e in q.items():
        if isinstance(e, str) and a not in ('note', 'constants_note'): out[f'formula {a}'] = e
    return out


def _figures(x):
    """The figures of a block without its words, and without what the nightly re-mark writes: a re-marked multiple counts as the one booked."""
    if isinstance(x, dict) and x.get('remark'):  # Alphabet's segment multiples, 2026-12-29: their nightly move read as a cut without a source, and its save was refused
        import multiple_remark as MR
        x = {a: rm['booked_value'] if (rm := MR.live_remark(x, a)) else b for a, b in x.items()}
    if isinstance(x, dict): return {a: v for a, b in x.items() if a != 'remark' and (v := _figures(b)) not in (None, {}, [])}
    if isinstance(x, list): return [v for b in x if (v := _figures(b)) is not None]
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _there(S, name):
    import linked_inputs as L
    R = _ri(S); kind, _, n = name.partition(' '); seg, _, f = n.rpartition(' '); q = L._q(R)
    return name in L.inputs(S) or kind == 'input' and R.get(n) not in (None, [], {}) or kind == 'formula' and isinstance(((q.get('segments') or {}).get(seg) or {}).get(f) if seg else q.get(f), str)


def working(S, name):
    import linked_inputs as L
    R = _ri(S); t = L.workings(S).get(name); out = [L._text(x) for x in L._dicts(R.get('taken_out')) if x.get('input') == name]
    if not _there(S, name): return ' '.join(out)  # why the build took it out
    if t is None: t = L._text(R.get(name.partition(' ')[2])) if name.startswith('input ') else L._text(L._q(R).get('note'))
    if name.startswith('constant '):  # one shared note: the sentences that name it, with the sentence on each side
        n = L._q(R).get('constants_note'); k = name[9:]
        if isinstance(n, str):
            p = re.split(r'(?<=[.;|])\s+', n); w = re.compile(rf'(?<!\w){re.escape(k)}(?!\w)')
            at = sorted({j for i, x in enumerate(p) if w.search(x) for j in (i - 1, i, i + 1) if 0 <= j < len(p)}); t = ' '.join([t or ''] + [p[i] for i in at])
        t = ' \n '.join([t or ''] + [L._text(r) for r in L._dicts(R.get('inputs_detail')) if str(r.get('input')) in (name, f'constant:{k}')])
    if name == 'balance net_debt': t = ' \n '.join([t or ''] + [L._text(r) for r in L._dicts(R.get('inputs_detail')) if re.match(r'net (debt|cash)', str(r.get('input')), re.I)] + [json.dumps({k: (R.get('balance') or {})[k]}) for k in ('bridge', 'left_out') if (R.get('balance') or {}).get(k)])
    return re.sub(r'[ \t]+', ' ', t or '').strip()


# ---------------------------------------------------------------- what is compared
_SHOWN = {}  # {(commit, path): its bytes, None where it held no such file}: a commit never changes, so each is asked of git once (2026-12-24)


def _head():
    """The commit HEAD is at, read from git's own two small files; None where they don't say (a packed ref, a linked worktree)."""
    try:
        with open(os.path.join(ROOT, '.git', 'HEAD')) as f: h = f.read().strip()
        if h.startswith('ref: '):
            with open(os.path.join(ROOT, '.git', h[5:])) as f: h = f.read().strip()
        return h if re.fullmatch(r'[0-9a-f]{40}', h) else None
    except OSError: return None


def _git(rel):
    """A saved file as HEAD holds it. One publish check asked for the same two files 26 times (2026-12-25)."""
    h = _head(); k = (h, rel)
    if h is None or k not in _SHOWN:
        r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', ROOT, 'show', f'{h or "HEAD"}:{rel}'], capture_output=True); got = r.stdout if r.returncode == 0 else None
        if h is None: return None if got is None else json.loads(got)
        _SHOWN[k] = got
    return None if _SHOWN[k] is None else json.loads(_SHOWN[k])


def _versions(rel):
    """Every committed version of a set, the oldest first."""
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', ROOT, 'log', '--reverse', '--format=%H', '--', rel], capture_output=True, text=True); out = []
    for h in r.stdout.split():
        if (h, rel) not in _SHOWN:
            x = subprocess.run(['git', '-c', 'safe.directory=*', '-C', ROOT, 'show', f'{h}:{rel}'], capture_output=True); _SHOWN[h, rel] = x.stdout if x.returncode == 0 else None
        if _SHOWN[h, rel] is not None: out.append(json.loads(_SHOWN[h, rel]))
    return out


def _changed(P):
    """Those of the paths P whose copy on disk is not the committed one. `git diff HEAD` answers the same, but looks at every file of the project first whenever
    the shared index is behind on one of P: 15 s before a publish (2026-12-24). A path no commit holds is none of them, as there."""
    g = ['git', '-c', 'safe.directory=*', '-C', ROOT]
    at = {l.split('\t', 1)[1]: l.split()[2] for l in subprocess.run(g + ['-c', 'core.quotePath=false', 'ls-tree', '--full-tree', 'HEAD', '--'] + P, capture_output=True, text=True, check=True).stdout.splitlines()}
    on = [p for p in P if p in at and os.path.isfile(os.path.join(ROOT, p))]
    now = subprocess.run(g + ['hash-object', '--'] + [os.path.join(ROOT, p) for p in on], capture_output=True, text=True, check=True).stdout.split() if on else []
    return [p for p, h in zip(on, now) if h != at[p]]


def _record():
    """The project's update record as it stands: name_update.py writes a new round's pending entry there at once and commits it later."""
    import shared_json
    return shared_json.load(os.path.join(HERE, 'data', 'name_updates.json'))


def _stage(U, s, N):
    """What an update record says of this folder: 'building' (a new round pending), 'done' (done, older, or a live set being changed in its own folder), None (nothing)."""
    e = ((N or {}).get('names') or {}).get(s) or {}; day = str(e.get('update_date') or '')
    return None if U > day else 'building' if U == day and e.get('status') == 'pending' and e.get('base') != U else 'done'


def finished(U, s):
    """The set in this folder is in use, or may be from now on: by the update record; for a folder that record doesn't know (a full run, a new name) by the test the
    research target itself goes by, its citation audit."""
    g = _stage(U, s, _record())
    if g: return g == 'done'
    import combine
    return combine.citation_gate(U, s) is not None


def _saved(U, s): return _git(f'valuation/runs/{U}/{s}/supervisor.json') if _stage(U, s, _git('valuation/data/name_updates.json')) == 'done' else None  # an earlier save of an unfinished round is no base


def base(U, s):
    """(the set this one is compared with, whether a company report came since): the committed copy of a set in use, else the round it started from."""
    if finished(U, s) and (S0 := _saved(U, s)): return S0, False
    u = _j(os.path.join(_rd(U, s), 'update.json')) or {}
    printed = any(re.match(r'(10-[QK]|20-F|6-K|40-F)', str(f.get('form'))) or '2.02' in str(f.get('items')) for f in u.get('filings_since_base') or [])
    return None if u.get('base') == U else _j(os.path.join(RUNS, str(u.get('base')), s, 'supervisor.json')), printed


def scope(S0, S1, s, H=None):
    """The inputs to read: what differs from the set compared with, what it held and this one leaves out too. With no such set (a full run of a new name) all of them. H: both()."""
    b = H if H is not None else both('', s, S0, S1); a = _was(S0, s, b)
    return [k for k, v in b.items() if a.get(k, KeyError) != v] + list(b.gone)


class _Held(dict):
    """What a set holds; gone: {an input it leaves out: the set that last held it}."""


def _was(S0, s, b):
    """What the compared set held. A multiple goes by its metric when each set has one leg on it: another leg before it only renumbers it."""
    a = held(S0, s) if S0 else {}; leg = lambda k: k.rpartition('#')[0]; one = lambda x: {leg(k): k for k in x if k.startswith('multiple ') and sum(leg(j) == leg(k) for j in x) == 1}; A, B = one(a), one(b)
    return {B[leg(k)] if A.get(leg(k)) == k and leg(k) in B else k: v for k, v in a.items()}


def both(U, s, S0, S1):
    """What the set holds and what it leaves out. With no set to compare with (a new name's full run), the last figure any saved version of it held (Kilian 2026-12-24: "i made you save
    version histories"): every commit of it and every set a reader read. Each is read, a figure a reader found wrong too: the whole of it may go where only a cut in it was wrong."""
    H = _Held(held(S1, s)); H.gone = {}
    if S0: H.gone = {k: S0 for k in _was(S0, s, H) if k not in H}; return H
    if not U: return H
    for X in _versions(f'valuation/runs/{U}/{s}/supervisor.json') + [_j(f) for f in sorted(glob.glob(os.path.join(_rd(U, s), 'gate', 'set_*.json')), key=os.path.getmtime)]:
        if X: H.gone.update({k: X for k in _was(X, s, H) if k not in H})
    return H


# ---------------------------------------------------------------- falls and jumps
def lines(S):
    """{revenue line: values by quarter}: the engine's segments (the total where there are none) after every cut, and each driver a revenue formula is made of. The base
    year's quarters, which the engine leaves out, come from the same formulas on the reported drivers."""
    import linked_inputs as L, model_drivers as MD
    R = _ri(S); Q = R.get('quarters') or {}; lab = Q.get('labels') or []; B = L._lines(R, S.get('as_of')); b = L._q(R); segs = b.get('segments') or {}
    out = {k: [v.get(l) for l in lab] for k, v in B.items() if k == 'revenue' or k.endswith(' revenue')}
    D = {str(d['id']): d for d in L._dicts(R.get('drivers')) if isinstance(d.get('quarters'), list)}
    for j in range(min(4, len(lab))):
        ns = {k: d['quarters'][j] for k, d in D.items()}; ns.update({k: v[j] for k, v in (b.get('constants') or {}).items() if isinstance(v, list) and len(v) > j}); got = []
        if j: ns.update({f'p_{k}': d['quarters'][j - 1] for k, d in D.items()})
        for k, f in segs.items():
            try: got.append(MD._ev(f['revenue'], ns, k))
            except Exception: got.append(None)
            if out.get(f'{k} revenue') and out[f'{k} revenue'][j] is None: out[f'{k} revenue'][j] = got[-1]
        if isinstance(b.get('revenue'), str):
            try: got = [MD._ev(b['revenue'], ns, 'revenue')]
            except Exception: got = []
        if out.get('revenue') and out['revenue'][j] is None and len(got) == 1: out['revenue'][j] = got[0]
    if segs: out.pop('revenue', None)  # their sum: it falls only where one of them does
    F = ' '.join(str(f.get('revenue')) for f in segs.values() if isinstance(f, dict)) + ' ' + str(b.get('revenue'))
    for k, d in D.items():
        if d.get('agg') == 'sum' and re.search(rf"\b{re.escape(k)}\b", F): out[f'driver {k}'] = d['quarters']
    segs_ = [v for k, v in out.items() if k.endswith(' revenue')] or [out['revenue']] if segs or 'revenue' in out else []
    whole = [sum(x) if None not in x else None for x in zip(*segs_)] or [None] * len(lab)
    return out, lab, int(Q.get('actual') or 0), whole


def moves_of(v, lab, a, whole=None):
    """[(kind, index, change)]: what the forecast does that the reported quarters never did, or that turns round inside the forecast. A move worth
    less than _pct() of the company's revenue of that quarter or year (of the line itself where it is no revenue) is noise: the line of judgment_check.SMALL_FLAG_PCT, used here by Claude's choice."""
    g = lambda i, j: (v[i] - v[j]) / abs(v[j]) if j >= 0 and v[i] is not None and v[j] else None
    ch = [g(i, i - 1) for i in range(len(v))]; yy = [g(i, i - 4) for i in range(len(v))]; q = [str(l).split()[0] for l in lab]  # source: standard, four quarters to a fiscal year
    rep = [c for c in ch[:a] if c is not None]; fall, below = [], []
    for i in range(max(a, 1), len(v)):
        same = [ch[j] for j in range(a) if q[j] == q[i] and ch[j] is not None] or rep  # that quarter of the year; none on record: any quarter
        if ch[i] is not None and ch[i] < 0 and same and min(same) >= 0: fall.append(i)
        if yy[i] is not None and yy[i] < 0 and (yy[i - 1] is None or yy[i - 1] >= 0): below.append(i)
    n = len(v) // 4; Y = [sum(v[4 * k:4 * k + 4]) if None not in v[4 * k:4 * k + 4] else None for k in range(n)]  # source: standard, four quarters to a fiscal year
    G = [None] + [(Y[k] - Y[k - 1]) / abs(Y[k - 1]) if Y[k] is not None and Y[k - 1] else None for k in range(1, n)]
    up = [k for k in range(2, n) if None not in (G[k], G[k - 1]) and G[k] > G[k - 1] and 4 * k + 3 >= a and 4 * k > a - 1 and k > 2 and G[k - 2] is not None and G[k - 1] < G[k - 2]]  # source: standard, four quarters to a fiscal year
    W = whole or v; p = _pct() / 100; big = lambda amount, base: base is None or not base or abs(amount / base) >= p
    fall = [i for i in fall if big(v[i] - v[i - 1], W[i])]; below = [i for i in below if big(v[i] - v[i - 4], W[i])]  # source: standard, four quarters to a fiscal year
    up = [k for k in up if big((G[k] - G[k - 1]) * Y[k - 1], None if None in W[4 * k:4 * k + 4] else sum(W[4 * k:4 * k + 4]))]  # source: standard, four quarters to a fiscal year
    return [('falls', i, ch[i]) for i in fall] + [('is below a year before', i, yy[i]) for i in below] + [('grows faster again', 4 * k + 3, G[k]) for k in up]  # source: standard, four quarters to a fiscal year


def _added(S):
    """The drivers a revenue formula adds up as they stand: revenue of their own."""
    import ast, linked_inputs as L
    b = L._q(_ri(S)); names = lambda n: {n.id} if isinstance(n, ast.Name) else names(n.left) | names(n.right) if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add) else set()
    return set().union(*(names(ast.parse(x, mode='eval').body) for x in [f.get('revenue') for f in (b.get('segments') or {}).values() if isinstance(f, dict)] + [b.get('revenue')] if isinstance(x, str)))


def moves(S0, S1):
    """{id: dict(line, periods, text, cause)}: one entry for each line this change makes move so, or move differently. A period is named on the
    segment first, and on a driver only for what no segment shows."""
    V, lab, a, whole = lines(S1)
    try: W, lab0, a0, whole0 = lines(S0) if S0 else ({}, [], 0, [])
    except (Exception, SystemExit): W, lab0, a0, whole0 = {}, [], 0, []
    dollars = _added(S1); out, said, C = {}, set(), [c for c in _ri(S1).get('path_causes') or [] if isinstance(c, dict)]
    for k in sorted(V, key=lambda k: k.startswith('driver ')):
        v, old, new = V[k], dict(zip(lab0, W.get(k) or [])), []
        seg = not k.startswith('driver ') or k[7:] in dollars  # another driver counts in its own unit
        # what the set it started from already did on this line, in the same quarter or year: that isn't this change's, unless the change deepens it by _pct() of the line or more
        had = {(kd, lab0[i].split()[-1] if kd.startswith('grows') else lab0[i]): c for kd, i, c in moves_of(W[k], lab0, a0, whole0 if seg else None)} if W.get(k) and len(W[k]) == len(lab0) else {}
        for kind, i, c in moves_of(v, lab, a, whole if seg else None):
            year = kind.startswith('grows'); at = range(i - 7, i + 1) if year else (i - (4 if kind.startswith('is') else 1), i); per = lab[i].split()[-1] if year else lab[i]  # source: standard, four quarters to a fiscal year
            if (kind, per) in said or all(old.get(lab[j]) == v[j] for j in at): continue
            if (kind, per) in had and (had[kind, per] - c) * (-1 if year else 1) < _pct() / 100: continue
            new.append((kind, per, f"{kind} in {per} (" + (f"{c:+.1%} for the year)" if year else f"{v[i]:,.1f} against {v[at[0]]:,.1f} in {lab[at[0]]}, {c:+.1%})"), [v[j] for j in at]))
        said |= {x[:2] for x in new}
        if new: out[_sha([k, [x[1:4:2] for x in new]])] = dict(line=k, periods=[x[1] for x in new], text=f"{k} " + ', '.join(x[2] for x in new), cause=[c for c in C if c.get('line') == k], seen=[[kd, per, next(c for kd1, i, c in moves_of(v, lab, a, whole if seg else None) if kd1 == kd and (lab[i].split()[-1] if kd1.startswith('grows') else lab[i]) == per)] for kd, per, *_ in new])
    return out


def _uncaused(m):
    """The periods of a move no complete cause names."""
    ok = {p for c in m['cause'] if all(str(c.get(k) or '').strip() for k in ('cause', 'source', 'words')) for p in c.get('periods') or []}
    return [p for p in m['periods'] if p not in ok]


def _move_read(P, m):
    """The reading of this same line and cause, where a small fix since left no fall or jump deeper by _pct() of the line and added none."""
    c = _sha(m['cause'])
    for r in reversed(list(P['moves'].values())):
        had = {(a, b): x for a, b, x in r.get('seen') or []}
        if r.get('line') == m['line'] and r.get('cause') == c and m['seen'] and all((a, b) in had and (had[a, b] - x) * (-1 if a.startswith('grows') else 1) < _pct() / 100 for a, b, x in m['seen']): return r


CORRECTED = 'as the reader of all steps corrected it'


def _points(M): return {(kd, per) for m in M.values() for kd, per, _ in m['seen']}  # whatever the line: moves() names a period once, on the line that shows it first


def _shape(S0, S1, k, x, H):
    """The moves a reader's correction makes that the figures he read did not: he says why in the same answer, so that nobody reads it a third time (Netflix replay 2026-12-29: figures a reader asked for sped up FY2029). Sets x['shape'], returns what is missing."""
    raw = _raw(S1, k, H); T = _lay(S1, k, _corrected([('step', '', x['effect'], x)], raw), H) if raw is not None else None
    if T is None: return []
    N = sorted(_points(M := moves(S0, T)) - _points(moves(S0, S1)))
    if N and not str(x.get('path_cause') or '').strip(): return [f"{k}: with your figures, {' and '.join(m['text'] for m in M.values() if _points({0: m}) & set(N))}, and the reported quarters show no such move. Say in path_cause which event in the business does this, with its source, or spread the figures so that they don't"]
    if N: x['shape'] = [list(p) for p in N]
    return []


def _explained(U, s, S0, S1):
    """The moves that come from a reader's own correction, booked as he gave it, and that he gave the cause of."""
    P = store(U, s); H = both(U, s, S0, S1); Q = carry(U, s, S0, S1, P, H, [k for k in scope(S0, S1, s, H) if k not in picked(U, s, S0, S1)])[0]; w = _wrong(_whole_reading(P.get('whole') or {}))
    return {tuple(p) for k, r in Q['inputs'].items() if r.get('of') == mark(S1, s, k, H) and (r.get('before') or r.get('note') == CORRECTED) for *_, x in _wrong(r.get('before') or {}) + [y for y in w if y[-1].get('input') == k] for p in (x.get('stack') or x).get('shape') or []}


def _open_moves(U, s, S0, S1):
    M = moves(S0, S1); X = _explained(U, s, S0, S1) if M else set()
    return {i: m for i, m in M.items() if not _points({i: m}) <= X}


def move_problems(U, s, S1=None, S0=None):
    """[(text, line)] for the moves whose cause nobody has written down. The reader judges the causes."""
    import balance_bridge as BB
    S0 = S0 or base(U, s)[0]; S1 = S1 or _j(os.path.join(_rd(U, s), 'supervisor.json'))
    return [(t, 'balance net_debt') for t in BB.problems(U, s, S1, S0, not finished(U, s))] + [(f"{m['text']}: the reported quarters show no such move, or it turns round inside the forecast, and the set gives no cause for {', '.join(_uncaused(m))}. If the business does this, add "
             f"reconciled_inputs.path_causes {{line: {json.dumps(m['line'])}, periods: [...], cause, source, words (the source's own)}}; if it comes from how the year was spread or from cuts on top of each "
             'other, rebuild the path', m['line']) for m in _open_moves(U, s, S0, S1).values() if _uncaused(m)]


# ---------------------------------------------------------------- size
def _pct():
    import judgment_check as JC
    return JC.SMALL_FLAG_PCT  # he picked 0.5% on a card of 2026-11-18 ("Skip under 0.5%, note it") for tiny flagged paths; using it for which readings stand is Claude's own choice


def _numbers(v): return isinstance(v, list) and bool(v) and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v)
def _ruled(S, k): return next((d for d in _ri(S).get('drivers') or [] if isinstance(d, dict) and k == f"driver {d.get('id')}" and isinstance(d.get('rule'), dict) and isinstance(d.get('quarters'), list)), None)


ND, HZ = 'balance net_debt', 'balance net_debt_horizon'


def sizer(U, s, S, gone={}):
    """f(input, other figures) -> % move of the research target (12m), by the code that sizes every option; None when it can't be put on the set."""
    import contextlib, io, linked_inputs as L, judgment_check as JC, model_engine as ME, pick_write as PW
    R = _ri(S); n = int((R.get('quarters') or {}).get('actual') or 0); H = held(S, s); C = {}; day = S.get('as_of') or U
    spot, beta = ME.prior_spot_beta(U if re.match(r'\d{4}-\d\d-\d\d$', U) else day, s)
    value = lambda x: JC._value(_ri(x), day, s, spot, beta)
    def patch(k, new):
        kind, _, name = k.partition(' '); now = H.get(k)
        if isinstance(now, list) and (not isinstance(new, list) or len(new) != len(now)): return None
        if kind == 'driver' and isinstance(now, list): return dict(path=f'drivers[id={name}].quarters[{n}:{n + len(now)}]', value=new)
        if kind == 'constant' and isinstance(now, list):
            m = len(L._q(R)['constants'][name]); return dict(path=f'driver_build.quarters.constants.{name}[{m - len(now)}:{m}]', value=new)
        if isinstance(now, (int, float)) and isinstance(new, (int, float)):
            if kind == 'constant': return dict(path=f'driver_build.quarters.constants.{name}', value=new)
            if kind in ('shares', 'balance'): return dict(path=f'{kind}.{name}', value=new)
            if kind == 'multiple' and now: return dict(path=f"horizon_multiples[{name.rpartition('#')[2]}].value", scale=new / now)
            if kind == 'adjustment':
                i = next((i for i, h in enumerate(L._dicts(R.get('adjustments'))) if str(h.get('name') or i) == name), None)
                return None if i is None else dict(path=f'adjustments[{i}].value', value=new)
        return None
    def f(k, new):
        if k in gone:  # taken out: put back as it was
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): T = _restore(S, k, gone[k]); return None if T is None or new is None else round((value(T) / value(S) - 1) * 100, 2)
            except (Exception, SystemExit): return None
        T = S; d = _ruled(S, k)
        if d is not None and _numbers(new) and len(new) == len(d['quarters']) - n:  # a factor a rule works out: its figures typed instead
            T = fastcopy.dup(S); x = _ruled(T, k); del x['rule']; x['quarters'] = x['quarters'][:n] + new; p = []
        else: p = patch(k, new) if new is not None else None; p = p and [p]
        if p is None: return None
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                put = (_ri(S).get('driver_build') or {}).get('set') or {}; at = k.replace(' ', '.', 1)
                if at in put and isinstance(H.get(k), (int, float)):  # the engine works this figure out itself: the difference goes into its formula, or nothing would move (2026-12-29, Vistra's horizon debt)
                    T = fastcopy.dup(S); _ri(T)['driver_build']['set'][at] = f'({put[at]}) + ({new - H[k]!r})'; return round((value(T) / value(S) - 1) * 100, 2)
                if 'base' not in C: C['base'] = value(PW.sized(S, U, s, dict(patch=[]))[0])  # worked through the same as the changed one: a draft whose worked-out lines are a step behind its drivers put 0.38% on every size (2026-12-29)
                V = PW.sized(T, U, s, dict(patch=p))[0]
                if k.startswith('adjustment ') and isinstance(x := held(V, s).get(k), (int, float)) and abs(x - new) > abs(new - H[k]) / 100:  # worked out again over the figure asked about: both figures laid on the set as they are; source: a hundredth is rounding
                    A, B = fastcopy.dup(S), fastcopy.dup(S); [next(h for i, h in enumerate(L._dicts(_ri(Z).get('adjustments'))) if str(h.get('name') or i) == k[11:]).update(value=y) for Z, y in ((A, new), (B, H[k]))]
                    return round((value(A) / value(B) - 1) * 100, 2)
                return round((value(V) / C['base'] - 1) * 100, 2)
        except (Exception, SystemExit): return None
    def g(k, new):
        """Debt missing today is missing at the horizon too, and the target rests on the horizon's figure: a difference in today's that moves nothing by itself is sized there (Vistra's missing 622 of 2026-12-28 read as 0.00%)."""
        e = f(k, new); z = H.get(HZ)
        return f(HZ, z + new - H[k]) if e == 0 and k == ND and k not in gone and isinstance(z, (int, float)) and isinstance(H.get(k), (int, float)) and new != H[k] else e
    return g


def _put_back(S1, k, a, b, S0):
    """A copy of the set with one input as it was (a) instead of as it is (b), or None. Only the figure moves, so this takes a second a set."""
    import judgment_check as JC, linked_inputs as L
    T = fastcopy.dup(S1); R, R0 = _ri(T), _ri(S0); kind, _, name = k.partition(' '); n = int((R.get('quarters') or {}).get('actual') or 0); num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    if isinstance(a, list) and isinstance(b, list) and kind in ('driver', 'constant'):
        q0, q1 = _tail(S0), _tail(S1)
        if len(a) == len(q0) and len(b) == len(q1): old = dict(zip(q0, a)); a = [old.get(l, v) for l, v in zip(q1, b)]
        if len(a) != len(b): return None
        if kind == 'driver': next(d for d in R['drivers'] if str(d.get('id')) == name)['quarters'][n:] = a
        else: c = L._q(R)['constants']; c[name] = c[name][:len(c[name]) - len(b)] + a
    elif kind == 'multiple' and num(a) and num(b) and b: h = R['horizon_multiples'][int(name.rpartition('#')[2])]; h['value'] = h['value'] * a / b
    elif kind == 'adjustment' and (num(a) or a is None) and num(b): next(h for i, h in enumerate(L._dicts(R.get('adjustments'))) if str(h.get('name') or i) == name)['value'] = a or 0.0  # a new one: without it
    elif kind == 'constant' and num(a) and num(b): L._q(R)['constants'][name] = a
    elif kind in ('balance', 'shares') and name in (R0.get(kind) or {}): R[kind][name] = fastcopy.dup(R0[kind][name])
    elif kind == 'input' and name in R0: R[name] = fastcopy.dup(R0[name])
    elif kind == 'formula' and isinstance(a, str):
        q = L._q(R); seg, _, f = name.rpartition(' ')
        if seg: q['segments'][seg][f] = a
        else: q[f] = a
    else: return None
    JC.apply_patches(R, []); return T  # the factors a rule works out follow


def _restore(S1, k, S0):
    """A copy of the set with an input it left out put back as the set before had it, and with it each formula that used it, or None where one figure can't simply be put back."""
    import judgment_check as JC, linked_inputs as L
    T = fastcopy.dup(S1); R, R0 = _ri(T), fastcopy.dup(_ri(S0)); kind, _, name = k.partition(' '); lab = lambda x: (x.get('quarters') or {}).get('labels') or []
    if kind == 'adjustment': R['adjustments'] = L._dicts(R.get('adjustments')) + [next(h for i, h in enumerate(L._dicts(R0.get('adjustments'))) if str(h.get('name') or i) == name)]
    elif kind == 'driver':
        d = next(d for d in L._dicts(R0['drivers']) if str(d.get('id')) == name); old = dict(zip(lab(R0), d.get('quarters') or []))
        if old: d['quarters'] = [old.get(l, d['quarters'][-1]) for l in lab(R)]
        R['drivers'] = [x for x in R['drivers'] if str(x.get('id')) != name] + [d]  # a rule may work it out now
    elif kind == 'constant':
        c, v = L._q(R).setdefault('constants', {}), L._q(R0)['constants'][name]; m = max([len(x) for x in c.values() if isinstance(x, list)] or [len(lab(R))]); old = dict(zip(lab(R0)[-len(v):], v)) if isinstance(v, list) and v else {}
        c[name] = [old.get(l, v[-1]) for l in lab(R)[-m:]] if old else v
    elif kind in ('balance', 'shares'): R.setdefault(kind, {})[name] = R0[kind][name]
    elif kind == 'input': R[name] = R0[name]
    elif kind == 'formula':
        seg, _, f = name.rpartition(' ')
        if seg: L._q(R).setdefault('segments', {}).setdefault(seg, {})[f] = L._q(R0)['segments'][seg][f]
        else: L._q(R)[f] = L._q(R0)[f]
    else: return None
    f = name.rpartition(' ')[2]; q, q0 = L._q(R), L._q(R0)
    for a, b in [(q, q0)] + [(q.setdefault('segments', {}).setdefault(x, {}), y) for x, y in (q0.get('segments') or {}).items() if isinstance(y, dict)]:
        for x, e in b.items():
            if isinstance(e, str) and x not in ('note', 'constants_note') and re.search(rf'(?<!\w){re.escape(f)}(?!\w)', e) and kind in ('driver', 'constant', 'formula'): a[x] = e
    JC.apply_patches(R, []); return T


def moved_little(U, s, S0, S1, ks):
    """The changed inputs that need no reader: put back to what they were, the target moves less than _pct(), each alone and all of them added up."""
    return _least(_live_moves(U, s, S0, S1, ks))


def _live_moves(U, s, S0, S1, ks):
    """{changed input: % the target moves when it is put back to what the compared set held}."""
    if not S0 or not ks: return {}
    import contextlib, io
    B = both('', s, S0, S1); A = _was(S0, s, B); val = _valuer(U, s, S1); out = {}
    for k in ks:
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): T = _put_back(S1, k, A.get(k), B[k], S0) if k in B else _restore(S1, k, S0)
        except (Exception, SystemExit): T = None
        e = val(T)
        if e is not None: out[k] = round(e, 2)
    return out


def _tail(S):
    q = _ri(S).get('quarters') or {}; return (q.get('labels') or [])[int(q.get('actual') or 0):]


# ---------------------------------------------------------------- readings
def store(U, s): return _j(os.path.join(_rd(U, s), 'gate', 'step_check.json')) or dict(inputs={}, moves={})


def mark(S, s, k, H=None):
    H = held(S, s) if H is None else H; X = getattr(H, 'gone', {}).get(k)
    return _sha([k, H.get(k)] if X is None else [k, 'taken out', held(X, s).get(k)])


def _found(r): return [x[:3] for x in _wrong(r)]


def _wrong(r):
    """[(kind, text, effect, the part of the reading)] of what is wrong, from the parts of a reading; its own opinion of the whole is not asked."""
    F = []
    for x in r.get('steps') or []:
        bad = [w for k, w in (('same_thing', 'the source is about something else'), ('same_way', 'the source points the other way'), ('size_ok', 'nothing gives its size')) if x.get(k) is not True]
        if bad and not str(x.get('source') or '').strip(): bad = ['it has no source'] + [b for b in bad if b == 'nothing gives its size']
        if bad: F.append(('step', f"{x['what']} ({'; '.join(bad)}): {x['why']}", x.get('effect'), x))
    F += [('other', f"one side of a source is used: \"{str(x['words'])[:200]}\" ({x['source']}) is left out: {x['why']}", x.get('effect'), x) for x in r.get('others') or [] if x.get('fair') is not True]
    F += [('step', f"the new report contradicts it: {x['what']}: \"{str(x['words'])[:200]}\" ({x['source']}): {x['why']}", x.get('effect'), x) for x in r.get('against') or []]
    t = r.get('together') or {}
    if t.get('agrees') is not True: F.append(('together', f"the steps don't make sense together: {t.get('why')} ({t.get('source')})", t.get('effect'), t))
    return F


def _small(r):
    """(what its small faults take off, what they add) in % of the target, one correction counted once: a step, the statement against it and the view of
    all steps together often are the same one, so the largest of the three kinds counts."""
    out = []
    for sign in (1, -1):
        out.append(max(sum(e for k, _, e in _found(r) if k == kind and e is not None and abs(e) < _pct() and e * sign > 0) * sign for kind in ('step', 'other', 'together')))
    return out


def _counts(r, all_=False):
    """The wrong parts that count."""
    add = all_ or max(_small(r)) >= _pct()
    return [x for x in _wrong(r) if x[2] is None or abs(x[2]) >= _pct() or add and x[2]]


def faults(r, all_=False):
    """The faults that count: one that moves the target _pct() or more, one nobody can size, and small ones that reach it added up. all_: the small ones whatever they add up to."""
    return [f"{x} [without it the target moves {'by an amount no one can size' if e is None else f'{e:+.2f}%'}]" for _, x, e, _p in _counts(r, all_)]


def lacks(o):
    """What an option's answer lacks of its steps and others (option_read.py)."""
    said = lambda x, *ks: all(str(x.get(k) if x.get(k) is not None else '').strip() for k in ks); P = []
    if not isinstance(o.get('steps'), list) or not all(isinstance(x, dict) and said(x, 'input', 'what', 'why') and all(isinstance(x.get(b), bool) for b in ('same_thing', 'same_way', 'size_ok')) and (not (x['same_thing'] and x['same_way']) or said(x, 'source', 'words') or x.get('estimate') is True and said(x, 'size_from')) for x in o['steps']):
        P.append('steps (a list of {input, what, direction, source, words, estimate, same_thing, same_way, size_ok, size_from, without, why})')
    if not isinstance(o.get('others'), list) or not all(isinstance(x, dict) and said(x, 'input', 'source', 'words', 'why') and all(isinstance(x.get(b), bool) for b in ('used', 'fair')) for x in o['others']):
        P.append('others (a list of {input, source, words, points, used, fair, without, why})')
    if not isinstance(o.get('together'), dict) or not isinstance(o['together'].get('agrees'), bool) or not said(o['together'], 'why'): P.append('together ({agrees, input, without, why, source})')
    return P


def fault_id(k, r): return f"{k}|{_sha([r.get('read_of') or r.get('of'), faults(r)])}"  # read_of: a small fix since the reading leaves the fault, and his answer to it, the same


def _card_closes(s, S, ks, r, fid=None):
    """His pick, proven from the server's copy of his tap, on a card posted after this reading that carries the fault's id and is about this input (one of them, for a fault of several)."""
    ks = {ks} if isinstance(ks, str) else ks; fid = fid or fault_id(*ks, r); H_ = held(S, s)  # an input taken out has no path in the set: the fault's id names it
    import decision_proof as DP, judgment_check as JC, linked_inputs as L
    for p in _ri(S).get('his_picks') or []:  # he had picked this very step already, on a card about several names or in words: he isn't asked twice, and no reader outranks him (RULES 68). Tied to the fault's id, so a new fault opens it again
        if not isinstance(p, dict) or p.get('step_check') != fid or {str(x) for x in p.get('inputs') or []} != ks or not str(p.get('step') or '').strip(): continue
        try: DP.cite_proof(dict(cite={k: p.get(k) for k in (('card', 'chose') if p.get('card') else ('message', 'quote'))}))
        except DP.Unproven: continue
        return True
    for c in S.get('judgment_calls_for_kilian') or []:
        if not isinstance(c, dict) or c.get('step_check') != fid or JC.card_state(c) != 'decided': continue
        it = JC._items(S).get(str(c.get('item'))) or {}
        if ks <= set(H_) and not ks & {L.of_path(S, str(p.get('path'))) for a in it.get('alternatives') or [] for p in a.get('patch') or []}: continue
        _, chose, card = DP._rec(c); post = DP.posts().get(card)
        if not post or str(post.get('at')) < str(r.get('utc')): continue
        try: DP.pick_proof(S, s, c, chose, card)
        except DP.Unproven: continue
        return True
    return False


def _less_his(S, k, r):
    """The reading without the small steps his pick settles: proven like any pick of his, for this one input, and only while the reader's words for the step stand."""
    import decision_proof as DP; his = set()
    for p in _ri(S).get('his_picks') or []:
        if not isinstance(p, dict) or not p.get('small') or [str(x) for x in p.get('inputs') or []] != [k] or not str(p.get('step') or '').strip(): continue
        try: DP.cite_proof(dict(cite={c: p.get(c) for c in (('card', 'chose') if p.get('card') else ('message', 'quote'))}))
        except DP.Unproven: continue
        his.add(p['small'])
    return dict(r, steps=[x for x in r.get('steps') or [] if not (x.get('what') in his and x.get('effect') is not None and abs(x['effect']) < _pct())]) if his else r


def picked(U, s, S0, S1):
    """The inputs that hold what a pick of his set, since the set compared with: the pick is proven from the server's copy of his tap, the option he tapped was held to
    these same questions before he saw it (option_read.py), and the input stands exactly as that option makes it from the set compared with. Anything else on the item is read like any change."""
    import contextlib, io, decision_proof as DP, judgment_check as JC, linked_inputs as L, pick_write as PW
    was = {json.dumps([c.get('item'), DP._rec(c)[2]]) for c in (S0 or {}).get('judgment_calls_for_kilian') or [] if isinstance(c, dict) and JC.card_state(c) == 'decided'}; out = set(); now = None
    for c in S1.get('judgment_calls_for_kilian') or []:
        if not isinstance(c, dict) or JC.card_state(c) != 'decided': continue
        _, chose, card = DP._rec(c)
        if not card or json.dumps([c.get('item'), card]) in was: continue
        aid = next((o.get('alt') for o in c.get('options') or [] if isinstance(o, dict) and o.get('alt') and DP.norm(o.get('label')) == DP.norm(chose)), None)
        it = JC._items(S1).get(str(c.get('item'))) or {}; a = next((a for a in (it.get('alternatives') or []) + (it.get('rejected_alternatives') or []) if isinstance(a, dict) and aid and a.get('aid') == aid), None)
        if not a or (a.get('reading') or {}).get('verdict') != 'holds' or 'steps' not in a['reading']: continue
        try: DP.pick_proof(S1, s, c, chose, card)
        except DP.Unproven: continue
        now = now or held(S1, s)
        for k in {L.of_path(S1, str(p.get('path'))) for p in a.get('patch') or []} & set(now):
            B0, r = S0, store(U, s)['inputs'].get(k) or {}
            if not S0: B0 = _j(os.path.join(_rd(U, s), 'gate', f"set_{r['read_in']}.json")) if r.get('read_in') and not faults(r) else None  # nothing to compare with: the set a reader passed this input in, before he changed it
            if not B0: continue
            try:  # his option laid on it: any other change to the input, in quarters the option does not name too, breaks the match
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): T = held(PW.sized(B0, U, s, fastcopy.dup(a))[0], s)
            except (Exception, SystemExit): continue
            if T.get(k) == now[k]: out.add(k)
    return out


# ---------------------------------------------------------------- his older picks on a changed input
# Nvidia 2026-12-29: a fix took a reader's rough sum ($22.0B of fiscal 2029 enterprise revenue) over the $16.0B he had picked on a card of November 18. The card stood in the set; nothing compared an input that
# changes with the picks already made on it. Small moves count too: they cost one line each, and a pick is his whatever it moves.
def _nums(w): return sorted({x.rstrip('.,').replace(',', '') for x in re.findall(r'\d[\d,.]*', str(w or '')) if not re.fullmatch(r'20\d\d[.,]*', x)})  # a year is no figure


def _wide(S, H):
    """H and what his cards also decide that no reader is asked about: the legs' weights, the tax rates, and the figures an item of the set says are booked."""
    R = _ri(S)
    return {**H, 'weights': {str(h.get('metric')): h.get('weight') for h in R.get('horizon_multiples') or [] if isinstance(h, dict)}, 'tax rate': [y.get('tax_rate') for y in R.get('years') or [] if isinstance(y, dict)],
            **{f"item {x['item']}": _nums(x.get('booked')) for x in S.get('judgment_alternatives') or [] if isinstance(x, dict) and x.get('item')}}


def _on(H, item):
    """The inputs (names of H) a card's item is about, by its name; an item that names none is held by the figures its own text says are booked."""
    if item in ('growth_term', 'consensus_gap'): return set()  # results of the other inputs, not inputs
    leg = re.match(r'horizon_multiples\[([^\]]+)\]', item); name = item.replace('constant:', '').strip(); bare = lambda k: k.partition(' ')[2].partition('#')[0].lower()
    if re.search(r'\bweights?$', item, re.I): return {'weights'}
    if 'tax_rate' in item: return {'tax rate'}
    for w in [leg[1]] if leg else [name, name.partition(':')[0].strip(), name.partition(' ')[0], name.rpartition('.')[2]]:
        if hit := {k for k in H if bare(k) == w.lower() and not k.startswith('item ')}: return hit
    if re.search(r'horizon|multiple', item, re.I) and (hit := {k for k in H if k.startswith('multiple ') and re.search(rf'(?<![\w/]){re.escape(bare(k))}(?![\w/])', item, re.I)}): return hit
    return {f'item {item}'}


def _text_of(S, k):
    """The words that say what is booked: an input's working, else those of the items about it."""
    import judgment_check as JC
    return working(S, k) if k in held(S, '') else ' \n '.join(str(x.get('booked') or '') for n, x in JC._items(S).items() if k in _on(_wide(S, held(S, '')), n) or k == f'item {n}')


def his_cards(S, H):
    """[dict(id, key, inputs, question, chose, text)] of the cards he answered that still stand: not a thread's own decision, not one closed or marked with his later pick."""
    import decision_proof as DP, judgment_check as JC; out = []
    for c in (S or {}).get('judgment_calls_for_kilian') or []:
        if not isinstance(c, dict) or JC.card_state(c) != 'decided' or c.get('later_pick') or DP._closed(c) or DP.kind_of(c) in ('zero_move', 'pick_check'): continue
        said = ' '.join(str(c.get(f) or '') for f in ('decided', 'by', 'decided_by', 'status')); _, chose, card = DP._rec(c); ans = JC.card_answer(c) or {}; ids = [x for x in (c.get('card'), card, ans.get('card')) if x] + re.findall(r'cmsg_\w+', said)
        key = str(ids[0]) if ids else _sha([c.get('item'), c.get('question')]); n = sum(x['id'] == key for x in out)  # one message of his can answer several cards
        out.append(dict(id=key, key=f'{key}#{n + 1}' if n else key, inputs=_on(H, str(c.get('item') or '')), question=str(c.get('question') or c.get('item')), chose=_flat(re.sub(r'\(?\bcmsg_\w+\)?', '', str(chose or c.get('chose') or c.get('quote') or ans.get('chose') or said)))))
    return out


def _now_part(w): return re.split(r'\bBEFORE:', w)[0]  # what a working says of the figures as they stand; what follows is its history
def _flat(w): return re.sub(r'\s+', ' ', str(w or '')).strip()


def pick_answer(S1, k, c, a):
    """What is wrong with the build's answer a on his pick c of input k; None when it settles it."""
    import decision_proof as DP
    a = a if isinstance(a, dict) else {}
    if a.get('kept'): return None if _flat(a['kept']) in _flat(_now_part(_text_of(S1, k))) else f'"{_flat(a["kept"])[:120]}" is not in the working of {k} as it stands now (what follows BEFORE: is history)'
    if isinstance(a.get('newer'), dict):
        try:
            at = DP.cite_proof(dict(cite=a['newer']))['at']; S = DP.server(); t = DP.tap_of(c['id'], S) if c['id'] in S['cards'] else None
        except DP.Unproven as e: return str(e)
        if c['id'] in (a['newer'].get('card'), a['newer'].get('message')): return 'that is this same card, not a newer answer'
        return 'that answer is older than this pick' if t and not DP._after(at, t[1]) else None
    if a.get('error'): return None if str(a.get('tell') or '').strip() else 'an error inside his pick also needs tell: the one line that tells him'
    return 'no answer yet'


def older_picks(U, s, S0, S1, H=None, his=None):
    """[(input, id, [(his card, what is wrong with the answer or None, the answer)])] of every input the change moves that he had decided something on. The id holds the figures before the change, so an answer
    is good for this change alone. An input that stands exactly as his new, proven pick makes it is his already."""
    if not S0: return []
    H = both(U, s, S0, S1) if H is None else H; his = picked(U, s, S0, S1) if his is None else his; A = _wide(S0, _was(S0, s, H)); C = his_cards(S0, A); N = _wide(S1, H); out = []
    for k in [k for k in {**N, **A} if N.get(k) != A.get(k)]:
        mine = [c for c in C if k in c['inputs'] and (not k.startswith('item ') or set(_nums(c['chose'])) & set(A.get(k) or []) - set(N.get(k) or []))]  # an item's text is brought up to date at every change: only a figure he picked that leaves it counts
        if k in his or not mine: continue
        i = _sha([k, A.get(k), sorted(c['key'] for c in mine)]); E = {}
        for e in _ri(S1).get('older_picks') or []:
            if isinstance(e, dict) and e.get('id') == i and isinstance(e.get('picks'), dict): E.update(e['picks'])
        out.append((k, i, [(c, pick_answer(S1, k, c, E.get(c['key'])), E.get(c['key'])) for c in mine]))
    return out


def pick_problems(U, s, S0, S1, H=None, his=None):
    """One line for each input that changes over his older picks without a word on them: which cards, and what to write."""
    out = []
    for k, i, L in older_picks(U, s, S0, S1, H, his):
        bad = [(c, w) for c, w, _ in L if w]
        if bad: out.append((f'his pick|{k}', f"{k} changes, and Kilian had decided {len(bad)} thing(s) on it (RULES 68: a fix never replaces his pick; no reader is needed for this): "
            + '; '.join(f"[{c['key']}] \"{c['question']}\" he chose \"{c['chose'][:200]}\"" + ('' if w == 'no answer yet' else f' (your answer: {w})') for c, w in bad)
            + f'. Check that the new figures still hold each pick and put back any they don\'t, then add to reconciled_inputs.older_picks {{"input": "{k}", "id": "{i}", "picks": {{CARD: ANSWER}}}} with CARD as in brackets and ANSWER one of: '
            '{"kept": "words of the input\'s working, copied, that show his pick in the figures"}; {"newer": {"card": id, "chose": label} or {"message": id, "quote": his words}} for his later answer; '
            '{"error": "what is counted wrong inside the pick", "tell": "one line for him"} for a plain mistake such as a double count. A reader\'s or your own other figure is no error: keep his, or put it to him on a card.'))
    return out


def pick_notes(U, s):
    """What a build corrected inside his picks: the lines that tell him, for the result of a fix."""
    S0, S1 = base(U, s)[0], _j(os.path.join(_rd(U, s), 'supervisor.json'))
    return [f"TELL KILIAN, an error inside his pick was corrected ({k}, \"{c['question']}\"): {a['tell']}" for k, _, L in older_picks(U, s, S0, S1) for c, w, a in L if not w and not a.get('kept') and a.get('error')]


def _decided_on(S, k, H):
    """For a reader: what he decided on an input, which no reader's figure replaces."""
    L = [c for c in his_cards(S, H) if k in c['inputs']]
    return '' if not L else ('DECIDED BY THE OWNER, not yours to judge. List no step that only books one of these, and let no figures you give under without change one. A plain mistake inside one (the same thing counted twice, a wrong unit) is still a step:\n'
                             + ''.join(f"- {c['question']} Decided: {c['chose'][:200]}\n" for c in L))


# ---------------------------------------------------------------- a small fix after a reading (RULES 28, 68)
# Kilian 2026-12-29, on Vistra: "YOU ARE CLEARLY NOT USING THE NARROW FIX EXEMPTION". A reading was tied to the exact figures it read, so every fix, however small, voided it and the reading of all
# steps together with it: 16 rounds of readers in one evening. A reading now holds the figures it was made on and stands while everything changed since moves the target less than _pct(), all of it
# added up. It is always measured from what was read, so small fixes can't creep past it one by one. A fault closes when the figures booked are the ones the reader's own corrections lead to.
def _raw(S, k, H=None):
    """What lays an input back on a set as it stood; None where nothing in the set does."""
    R = _ri(S); kind, _, name = k.partition(' '); n = int((R.get('quarters') or {}).get('actual') or 0)
    if kind == 'driver':
        d = next((d for d in R.get('drivers') or [] if isinstance(d, dict) and str(d.get('id')) == name), None)
        return None if not d or not isinstance(d.get('quarters'), list) else dict(quarters=d['quarters'][n:], rule=d.get('rule'))
    if kind in ('balance', 'shares'): return (R.get(kind) or {}).get(name)
    if kind == 'input': return R.get(name)
    v = (held(S, '') if H is None else H).get(k); return v if kind in ('constant', 'multiple', 'formula') or isinstance(v, (int, float)) else None


def _lay(S1, k, raw, H1):
    """A copy of the set with this input as `raw` says, every other as it is; None where it can't be laid on it."""
    import judgment_check as JC, linked_inputs as L
    if raw is None or k not in H1: return None
    T = fastcopy.dup(S1); R = _ri(T); kind, _, name = k.partition(' '); n = int((R.get('quarters') or {}).get('actual') or 0); num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool); now = H1[k]
    if kind == 'driver':
        d = next((d for d in R['drivers'] if isinstance(d, dict) and str(d.get('id')) == name), None)
        if not d or not isinstance(d.get('quarters'), list) or len(d['quarters']) - n != len(raw['quarters']): return None
        d['quarters'][n:] = raw['quarters']; d.pop('rule', None)
        if raw.get('rule') is not None: d['rule'] = fastcopy.dup(raw['rule'])
    elif kind == 'constant':
        c = L._q(R)['constants']
        if isinstance(now, list) and isinstance(raw, list) and len(now) == len(raw): c[name] = c[name][:len(c[name]) - len(now)] + raw
        elif num(now) and num(raw): c[name] = raw
        else: return None
    elif kind == 'multiple' and num(raw) and num(now) and now: h = R['horizon_multiples'][int(name.rpartition('#')[2])]; h['value'] = h['value'] * raw / now
    elif kind == 'adjustment' and num(raw) and num(now): next(h for i, h in enumerate(L._dicts(R.get('adjustments'))) if str(h.get('name') or i) == name)['value'] = raw
    elif kind in ('balance', 'shares'): R[kind][name] = fastcopy.dup(raw)
    elif kind == 'input': R[name] = fastcopy.dup(raw)
    elif kind == 'formula' and isinstance(raw, str):
        q = L._q(R); seg, _, f = name.rpartition(' ')
        if seg: q['segments'][seg][f] = raw
        else: q[f] = raw
    else: return None
    JC.apply_patches(R, []); return T


def _corrected(parts, raw):
    """The figures the reader's corrections lead to from those he read, or None: where one has no figures, or where two kinds of fault ask for different ones. The same correction often stands under
    a step, a statement left out and the steps together: it is taken once."""
    if raw is None: return None
    was = raw['quarters'] if isinstance(raw, dict) and 'quarters' in raw else raw; L_ = was if isinstance(was, list) else [was]
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
    if not parts or not all(num(x) for x in L_): return None
    by = {}
    for kind, _, e, x in parts:
        w = x.get('without'); w = w if isinstance(w, list) else [w]
        if e is None or len(w) != len(L_) or not all(num(v) for v in w): return None
        by.setdefault(kind, []).append((e, w))
    if len(by) > 1:
        T = [sum(e for e, _ in X) for X in by.values()]
        if max(T) - min(T) >= _pct() or min(T) * max(T) < 0: return None
        by = {'x': max(by.values(), key=len)}
    new = [o + sum(w[i] - o for _, w in next(iter(by.values()))) for i, o in enumerate(L_)]
    new = new if isinstance(was, list) else new[0]; return dict(quarters=new, rule=None) if isinstance(raw, dict) and 'quarters' in raw else new


def _plus(a, b, raw):
    """Two corrections of the same figures, both made; None where one is missing."""
    if a is None or b is None or raw is None: return None
    if isinstance(raw, dict): return dict(a, quarters=_plus(a['quarters'], b['quarters'], raw['quarters']))
    return [x + y - o for x, y, o in zip(a, b, raw)] if isinstance(raw, list) else a + b - raw


def same(U, s, k, stack, step):
    """The reader of all steps and the input's own read side by side, so both can find one fault and give it two sizes (Netflix's price rises, replayed 2026-12-29: +4.1% and +7.0%). Said to be one, it is fixed once, as the input's reader sized it. Returns what is wrong, or None."""
    P = store(U, s); w = P.get('whole') or {}; r = P['inputs'].get(k) or {}; A = [x for x in w.get('stacks') or [] if x.get('input') == k and str(x['what']).startswith(stack)]; B = [x for x in _wrong(r) if str(x[3].get('what') or x[3].get('words') or '').startswith(step)]
    if len(A) != 1 or len(B) != 1 or not stack or not step: return f'{len(A)} finding(s) on {k} by the reader of all steps start with the first words and {len(B)} fault(s) by its own reader with the second: each must be one'
    if (w.get('marks') or {}).get(k) != r.get('of'): return f'{k}: the two readers did not read the same figures'
    if A[0].get('effect') is None or B[0][2] is None or A[0]['effect'] * B[0][2] <= 0: return f'{k}: one moves the target up and the other down, or has no size: they are not one fault'  # source: the sign of a move
    A[0]['same_as'] = str(B[0][3].get('what') or B[0][3].get('words')); json.dump(P, open(os.path.join(_rd(U, s), 'gate', 'step_check.json'), 'w'), indent=1)  # source: layout of the file


def _settled(r, parts):
    """The reading once its counted faults are corrected: those parts hold now, the small ones stay on its record."""
    ids = {id(x) for *_, x in parts}
    fix = lambda x: dict(x, same_thing=True, same_way=True, size_ok=True, fair=True, corrected=True) if id(x) in ids else x
    t = r.get('together') or {}
    return dict(r, before=r.get('before') or r, steps=[fix(x) for x in r.get('steps') or []], others=[fix(x) for x in r.get('others') or []], together=dict(t, agrees=True, corrected=True) if id(t) in ids else t)


def _valuer(U, s, S1):
    """effect(set) -> % by which the target of S1 is off that set's; one value of S1 for all."""
    import contextlib, io, judgment_check as JC, model_engine as ME
    C = {}; day = S1.get('as_of') or U
    def f(T):
        if T is None: return None
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                if not C: C['at'] = ME.prior_spot_beta(U if re.match(r'\d{4}-\d\d-\d\d$', U) else day, s); C['now'] = JC._value(fastcopy.dup(_ri(S1)), day, s, *C['at'])
                return (JC._value(_ri(T), day, s, *C['at']) / C['now'] - 1) * 100
        except (Exception, SystemExit): return None
    return f


def _least(E):
    """Those of {name: % it moves the target} that move it less than _pct() all together, taken from the smallest up."""
    out, total = {}, 0.0
    for k, e in sorted(E.items(), key=lambda x: abs(x[1])):
        total += abs(e)
        if total >= _pct(): break
        out[k] = round(e, 2)
    return out


def _together(E, back, S1, val, H):
    """The same where inputs move with each other: output and price of a plant whose profit stays, each put back alone, look like two changes that add up. Each is under _pct() by itself, and all put back at
    once ({input: its figures as read}) move the target less than that too: then all of E, else what _least takes (2026-12-29: a fix worth 0.00% on Vistra asked for four readings)."""
    ok = _least(E)
    if len(ok) == len(E) or any(abs(e) >= _pct() for e in E.values()) or any(back.get(k) is None for k in E): return ok
    T = S1
    for k in E:
        T = _lay(T, k, back[k], held(T, '')) if k in held(T, '') else None
        if T is None: return ok
    e = val(T); return {k: round(x, 2) for k, x in E.items()} if e is not None and abs(e) < _pct() else ok


def _then(w, k, S0, H0):
    """(mark, figures) of an input when all steps were read together: one not in that reading stood as it is live."""
    if k in (w.get('marks') or {}): return w['marks'][k], (w.get('held') or {}).get(k)
    return (_sha([k, H0[k]]), _raw(S0, k, H0)) if w.get('marks') and k in H0 else (None, None)


def carry(U, s, S0, S1, P, H, ks):
    """(the readings as they stand on this set, {changed input too small to need one}). Two pools: what no reader has read may move the target less than _pct() together, and so may what moved since it was read (one pool until 2026-12-29: many tiny unread changes on Vistra left no room for a small fix to an input just read)."""
    need = [k for k in ks if (P['inputs'].get(k) or {}).get('of') != mark(S1, s, k, H)]
    if not need: return P, {}
    small = _live_moves(U, s, S0, S1, need); val = _valuer(U, s, S1); how, E, back = {}, dict(small), {}; w = P.get('whole') or {}; H0 = held(S0, s) if S0 else {}; b0 = since(U, s) if any(faults(P['inputs'].get(k) or {}) for k in need) else ''
    for k in need:
        r = P['inputs'].get(k) or {}
        if k not in H: continue
        if abs(small.get(k, _pct())) < _pct() and faults(r) and str(r.get('utc') or '') < b0: continue  # found in an earlier build, which ended with it: a nudge of the set in use doesn't open it again (Netflix 2026-12-29)
        ways = [] if r.get('held') is None else [(r['held'], r)] + [(c, _settled(r, F)) for F in (_counts(r), _wrong(r)) if F and (c := _corrected(F, r['held'])) is not None]
        # corrected as the reader of all steps said, from a figure that was live or that a reader had passed
        by = [x for x in _wrong(_whole_reading(w)) if x[3].get('input') == k]; at, was = _then(w, k, S0, H0); own = r if at == r.get('of') and r and not faults(r) else dict(of=at, steps=[], others=[], together=dict(agrees=True), utc=w.get('utc'), note=CORRECTED)
        if by and (own is r or k in H0 and at == _sha([k, H0[k]])) and (c := _corrected(by, was)) is not None: ways.append((c, own))
        if by and at == r.get('of') and (c := _corrected(by, was)) is not None: ways += [(c1, _settled(r, F)) for F in (_counts(r), _wrong(r)) if F and (c1 := _plus(_corrected(F, was), c, was)) is not None]  # both readers' corrections of the same figures, together
        d = P['inputs'].get(ND) or {}; z = r.get('held') if r else _raw(S0, k, H0) if S0 and k in H0 else None
        if k == HZ and isinstance(z, (int, float)) and not faults(r):  # a correction of today's debt carries over to the horizon's
            ways += [(z + c - d['held'], r or dict(of=None, steps=[], others=[], together=dict(agrees=True), utc=d.get('utc'), note=CORRECTED)) for F in (_counts(d), _wrong(d)) if F and (c := _corrected(F, d.get('held'))) is not None]
        for raw, r1 in ways:
            e = val(_lay(S1, k, raw, H))
            if e is not None and (k not in how or abs(e) < abs(E[k])) and (k not in small or abs(e) <= abs(small[k])): E[k], how[k], back[k] = e, r1, raw
    ok = {**_least({k: e for k, e in E.items() if k not in how}), **_together({k: e for k, e in E.items() if k in how}, back, S1, val, H)}  # what nobody has read, and what moved since it was read, each have their own
    Q = dict(P, inputs=dict(P['inputs']))
    for k in ok:
        if k in how: Q['inputs'][k] = dict(how[k], of=mark(S1, s, k, H), read_of=how[k].get('read_of') or how[k]['of'], moved_since=ok[k])
    return Q, {k: e for k, e in ok.items() if k not in how}


def stands(U, s, S1, was):
    """Of the inputs in was {input: its figures when another check ruled on it (_raw)}, those that moved so little since that together they move the target less than _pct() (pick_check.py, source_trace.py)."""
    H = held(S1, s); val = _valuer(U, s, S1); E = {}
    for k, raw in was.items():
        if raw is None or k not in H: continue
        e = 0.0 if _raw(S1, k, H) == raw else val(_lay(S1, k, raw, H))
        if e is not None: E[k] = e
    return set(_least(E))


def carry_whole(U, s, S0, S1, P, H, ks):
    """The reading of all steps together as it stands on this set: whole while what changed since, inputs new to it included, moves the target less than _pct() in all."""
    w = P.get('whole') or {}
    if not w.get('held') or w.get('of') == _of_whole(S1, s, H, ks): return w
    val = _valuer(U, s, S1); at = w.get('marks') or {}; new = [k for k in ks if at.get(k) != mark(S1, s, k, H)]; E = {}; parts = _wrong(_whole_reading(w)); by = {}
    H0 = held(S0, s) if S0 else {}; E.update(_live_moves(U, s, S0, S1, [k for k in new if k not in w['held']]))
    for *x, p in parts: by.setdefault(str(p.get('input')), []).append((*x, p))
    fixed, back = set(), {}
    for k in new:
        was = _then(w, k, S0, H0)[1]; e = val(_lay(S1, k, was, H)) if k in w['held'] else E.get(k); F = by.get(k); c = _corrected(F, was) if F else None; e1 = val(_lay(S1, k, c, H)) if c is not None else None
        back[k] = was if k in w['held'] else None
        if e1 is not None and (e is None or abs(e1) < abs(e)): e = e1; back[k] = c; fixed |= {id(p['stack']) for *_, p in F}
        r = (P.get('inputs') or {}).get(k) or {}; r = r.get('before') or r  # its own reader's correction of the figures this reader saw takes a step out and adds none: nothing new to hold against the others
        if k in w['held'] and r.get('held') == was:
            for G in (_counts(r), _wrong(r)):
                own = _corrected(G, was) if G else None
                for c1, done in ((own, set()), (_plus(own, c, was), {id(p['stack']) for *_, p in F or []})):
                    e2 = val(_lay(S1, k, c1, H)) if c1 is not None else None
                    if e2 is not None and (e is None or abs(e2) < abs(e)): e = e2; back[k] = c1; fixed = fixed - {id(p['stack']) for *_, p in F or []} | done
        if e is not None: E[k] = e
    if len(_together(E, back, S1, val, H)) != len(new): return w
    return dict(w, of=_of_whole(S1, s, H, ks), read_of=w.get('read_of') or w['of'], stacks=[x for x in w['stacks'] if id(x) not in fixed], moved_since=round(sum(map(abs, E.values())), 2))


def past(U, s):
    """Every set of this round still on record: the saved versions, then the copies in its gate folder."""
    return [X for X in _versions(f'valuation/runs/{U}/{s}/supervisor.json') + [_j(f) for p in ('supervisor_r*', 'set_*') for f in sorted(glob.glob(os.path.join(_rd(U, s), 'gate', p + '.json')))] if X]


def remember(U, s, f=None):
    """Readings made before they kept their figures get them from a copy of the set they were made on, or else from the briefs the readers were given: only figures that are exactly the ones read."""
    d = _rd(U, s); g = os.path.join(d, 'gate', 'step_check.json'); P = _j(g)
    if not P: return []
    S = _j(f) if f else _j(os.path.join(d, 'supervisor.json')); H = both(U, s, base(U, s)[0], S); out = []; R = {}
    if f: R = {k: [(mark(S, s, k, H), _raw(S, k, H))] for k in H}
    else:
        for X in past(U, s):
            for k in (HX := held(X, s)): R.setdefault(k, []).append((mark(X, s, k, HX), _raw(X, k, HX)))
    for p in [] if f else glob.glob(os.path.join(d, 'gate', 'brief_*.md')):
        for k, x in re.findall(r'^## (.+)\n[\s\S]*?^(?:as a list|booked now): (.+)$(?![\s\S]{0,9}as a list)', open(p, errors='replace').read(), re.M):
            try: v = json.loads(x)
            except ValueError: continue
            R.setdefault(k, []).append((_sha([k, v]), dict(quarters=v, rule=None) if k.startswith('driver ') else _figures_back(S, k, v)))
    for k, r in P['inputs'].items():
        x = next((x for m, x in R.get(k, []) if m == r.get('of') and x is not None), None)
        if r.get('held') is None and x is not None: r['held'] = x; out.append(k)
    w = P.get('whole') or {}; B = next((b for b in (_j(os.path.join(d, 'gate', 'brief_steps.json')) or {}).values() if b.get('whole') and b['whole'] == w.get('of')), None)
    if B and not w.get('held'):
        ks = B['ks']; now = {k: [(mark(S, s, k, H), _raw(S, k, H))] if k in H else [] for k in ks}; kept = {k: [(r['of'], r.get('held'))] for k, r in P['inputs'].items()}
        many = {k: list({m: (m, x) for m, x in now[k] + kept.get(k, []) + R.get(k, []) if x is not None}.values()) for k in ks}; pick = _match(many, w['of'])
        if pick: w.update(held={k: x for k, (m, x) in pick.items() if x is not None}, marks={k: m for k, (m, x) in pick.items()}); out.append('all steps together')
    if out: json.dump(P, open(g, 'w'), indent=1)
    return out


def _figures_back(S, k, v):
    """A brief shows a block's figures without its words: only a plain figure, list or formula can be laid back from it."""
    return v if k.startswith(('constant ', 'multiple ', 'formula ')) or isinstance(v, (int, float)) else None


def _match(many, want, most=20000):
    """The one choice of figures for every input whose marks give the hash of the reading, tried in turn; None when no choice does."""
    import itertools, math
    ks = sorted(many)
    if not all(many.values()) or math.prod(len(v) for v in many.values()) > most: return None
    return next((dict(zip(ks, c)) for c in itertools.product(*(many[k] for k in ks)) if _sha({k: x[0] for k, x in zip(ks, c)}) == want), None)


def _whole_held(S, s, H, ks): return dict(held={k: x for k in ks if k in H and (x := _raw(S, k, H)) is not None}, marks={k: mark(S, s, k, H) for k in ks})


# ---------------------------------------------------------------- the whole set
WHOLE = """You are an independent reader. Other readers each hold a few inputs of {s}'s valuation model against their sources (beside you, or before you: then their steps are listed). Nobody but you sees them all
together: that is your one question. Do not judge whether the source of a single step is right. Look at no file under valuation/cases or valuation/adhoc, no decision card and no thread (made to look at the thread by a hook: take nothing from it).
First the ledger. List every plant, business, stake, contract, order, deal (closed, signed, or sold), new debt or share issue, tax credit and policy risk that the working, the formulas or an adjustment names.
For each say where the model holds its revenue, its running cost, its spending and depreciation, its debt or price paid, its tax, and any value or cut outside the forecast lines, over the same period and share owned. Work each one out from the
booked figures and the formulas, not from what the text says is in there. Then look for: revenue without its cost, or cost without its revenue; something sold or closed that still earns, costs, or is owed; a figure given for the whole company (capacity income, hedges, tax credits, taxes, users or members lost) that still holds the part sold, or already holds what another line takes off again; something bought whose debt, price or
preferred is missing, or that starts before it is owned; the same megawatts, units, contract, tax benefit or risk in two lines, in a line and an adjustment, or in a forecast line and the multiple; a part year booked as a full one; a share of a
business booked at 100%; a risk taken off again after the year it ends; cash paid or received between the balance date and the horizon that sits in no line (closing costs, taxes, credits sold, a deal's fees, project loans repaid).
Then work out for each line of revenue, cost and value what all the steps on it do together, whichever input they sit in, a multiple, a discount rate, a scenario weight and a separate adjustment included. Then:
- ledger: one row for each thing: thing, held_in (the inputs and lines that hold it, with the figure for one year in each), finding ("" when it is whole and counted once, else what is missing, left in or counted twice, with the figure).
  A finding that moves the value has its stack below; small ones too: code sizes them.
- stacks: each case where two or more steps take off (or add) the same loss, risk or gain; where a line stalls, falls or jumps through steps that each looked small, though the sources date new supply, orders, launches or demand there; or where a cut in one input and
  the figure it was cut from sit in another so it counts twice; and each finding of the ledger. For each: inputs (names as headed), what (the steps, and what they count twice or do together, with figures), why (one or two plain sentences), source (the link that shows it),
  input and without: the one input to change and its figures with the double part taken out, in the shape and number of its "as a list" (null only when no figure can be put on it); path_cause: only where the figures under without make a line fall, sit below a year before, or grow faster again when the reported quarters never did: the event in the business that does this, with its source. [] when there is none.
- looked: one or two sentences on the lines you worked through.
Open a source where you need it (saved copies under {rd}/sources/; python3 {here}/edgar_filings.py, secfacts.py; web search); use nothing published after {asof}.

Write JSON to {rd}/gate/{out} and change nothing else: {{"brief": "BRIEF_ID", "whole": {{"ledger": [{{"thing","held_in","finding"}}], "stacks": [{{"inputs","what","why","source","input","without"}}], "looked": ""}}}}
Then run {env}python3 {me} record {U} {s} {rd}/gate/{out} --try and correct the file until it prints OK. It checks form; never change a judgment to pass it.
"""


def _of_whole(S1, s, H, ks): return _sha({k: mark(S1, s, k, H) for k in sorted(ks)})  # the figures alone: other words are no reason to read again
def _stepped(P, ks, fresh=()): return [k for k in ks if k in fresh or (P['inputs'].get(k) or {}).get('steps')]  # fresh: no reader has listed its steps yet


def whole_problems(U, s, S1, P, H, ks, late=None, S0=None):
    """Every input is read; now all their steps as one: the small faults of the set added up, a new report's with them (late), and one reader for what stacks across inputs."""
    out = []; R = [(k, _less_his(S1, k, r)) for k, r in [(k, P['inputs'][k]) for k in ks if k in P['inputs']] + list((late or {}).items())]
    for i, way in enumerate(('raise', 'lower')):
        X = {}
        for k, r in R: X[k] = max(X.get(k, 0), _small(r)[i])
        X = {k: x for k, x in X.items() if 0 < x < _pct()}  # an input whose own small ones reach it is refused, or closed, by itself
        if sum(X.values()) >= _pct():
            r = dict(of=_sha(X), utc=max(str(r.get('utc')) for k, r in R if k in X)); T = [f"{k}: {x}" for k, r1 in R if k in X and _small(r1)[i] for x in faults(r1, True)]; n = f"small|{_sha([r['of'], T])}"
            if not _card_closes(s, S1, set(X), r, n): out.append((n, f"steps their sources don't support, each small, together move the target {sum(X.values()):.2f}% (without them it would {way}): " + ' | '.join(T)))
    if len(_stepped(P, ks)) < 2: return out  # the steps of one input were read together, beside what the model already held
    w = carry_whole(U, s, S0, S1, P, H, ks)
    if w.get('of') != _of_whole(S1, s, H, ks): return out + [('unread|whole', f"no reader has looked at the steps of all changed inputs together: {ENV}python3 {HERE}/step_check.py whole {U} {s}")]
    r = _whole_reading(w)
    if not faults(r) or _card_closes(s, S1, {k for x in w['stacks'] for k in x['inputs']}, r, fault_id('whole', r)): return out
    return out + [(fault_id('whole', r), 'the steps stack: ' + ' | '.join(faults(r)))]


def whole_due(U, s, S0, S1):
    """The brief for the reader of all steps together where no reading of them stands, else None. Asked for beside the first readers: Vistra's double counts of 12-28 came out last because this reader came last."""
    P = store(U, s); H = both(U, s, S0, S1); his = picked(U, s, S0, S1); P, little = carry(U, s, S0, S1, P, H, [k for k in scope(S0, S1, s, H) if k not in his]); ks = [k for k in scope(S0, S1, s, H) if k not in his and k not in little]
    return None if (carry_whole(U, s, S0, S1, P, H, ks) or {}).get('of') == _of_whole(S1, s, H, ks) else whole_brief(U, s)


def _whole_reading(w): return dict(of=w.get('of'), read_of=w.get('read_of'), utc=w.get('utc'), contested=w.get('contested'), steps=[dict(what=x['what'], why=x['why'], source=x.get('source') or 'the model', same_thing=True, same_way=bool(x.get('same_as')), size_ok=True, effect=x.get('effect'), input=x.get('input'), without=x.get('without'), stack=x) for x in w.get('stacks') or []], others=[], together=dict(agrees=True))


def whole_brief(U, s, rd=None, S1=None, ks=None, out='whole_read.json'):
    import linked_inputs as L, option_read as O
    given = S1 is not None; rd = rd or _rd(U, s); P = _j(os.path.join(rd, 'gate', 'step_check.json')) or dict(inputs={}, moves={})
    if not given: S1 = _j(os.path.join(rd, 'supervisor.json')); S0, _ = base(U, s); P = carry(U, s, S0, S1, P, both(U, s, S0, S1), [k for k in scope(S0, S1, s) if k not in picked(U, s, S0, S1)])[0]; ks = to_judge(U, s, S0, S1, P)
    H = both(U, s, base(U, s)[0], S1); R = _ri(S1); lab = (R.get('quarters') or {}).get('labels') or []; na = int((R.get('quarters') or {}).get('actual') or 0)
    fresh = [k for k in ks if (P['inputs'].get(k) or {}).get('of') != mark(S1, s, k, H)]
    if len(_stepped(P, ks, fresh)) < 2: return None
    B = [WHOLE.format(s=s, U=U, rd=rd, here=HERE, env=ENV, me=os.path.abspath(__file__), asof=S1.get('as_of'), out=out)]
    w0 = faults(_whole_reading(P.get('whole') or {}))
    if w0: B.append('\nBefore the figures were changed a reader found this; judge of each whether it still stands:\n' + ''.join(f'- {x}\n' for x in w0))
    w1 = P.get('whole') or {}
    if w1.get('ledger') and w1.get('marks'):
        ch = [k for k in ks if w1['marks'].get(k) != mark(S1, s, k, H)]
        B.append('\nAN EARLIER READER MADE THIS LEDGER on the figures then. Since changed: ' + ', '.join(ch) + '. Copy a row that none of these touches as it stands; work out afresh each row they touch, and add what is new. A copied row you can prove wrong is a finding too:\n' + ''.join(f"- {json.dumps(x)}\n" for x in w1['ledger']))
    for k in ks:
        r = P['inputs'].get(k) or {}; v = _ruled(S1, k)['quarters'][na:] if _ruled(S1, k) else H.get(k, 'taken out')
        B.append(f"\n## {k}\n{O._name(S1, k)}\nas a list: {json.dumps(v)}\n" + ''.join(f"- {x['what']} ({x['direction']}, {x.get('periods')}). {x['why']} Source: {x.get('source')}\n" for x in r.get('steps') or []) + (f"Rests on: {r.get('note')}\n" if r.get('note') else '') + (f"The builder's working: {working(S1, k) or 'none'}\n" if k in fresh else '') + _decided_on(S1, k, H))
    V, l, a, _ = lines(S1); B.append('\n# The lines after every step\n' + ''.join(f'- {k}: {O._show(v, l, 0)}\n' for k, v in V.items()))
    B.append('\n# How the inputs combine\n' + json.dumps(L._q(R).get('segments') or {k: v for k, v in L._q(R).items() if isinstance(v, str) and 'note' not in k}, default=str)[:6000])
    B.append("\n\n# The model's other inputs, not changed\n" + O._model(S1, {k: v for k, v in L.inputs(S1).items() if k not in ks}, lab) + _others(S1, s, H, ks, rd, out))
    return _write_brief(rd, B, out, dict(whole=_of_whole(S1, s, H, ks), ks=ks, ledger=True, shape=True, **_whole_held(S1, s, H, ks)))


def _write_brief(rd, B, out, row):
    text = ''.join(B); bid = hashlib.sha256(text.encode()).hexdigest()[:12]; g = os.path.join(rd, 'gate'); os.makedirs(g, exist_ok=True)
    f = os.path.join(g, 'brief_' + out.replace('.json', '.md')); open(f, 'w').write(text.replace('BRIEF_ID', bid))
    p = os.path.join(g, 'brief_steps.json'); X = _j(p) or {}; X.pop(bid, None); X[bid] = dict(row, at=_now()); json.dump(X, open(p, 'w'), indent=1); return f


def _answered(rd, bid):
    p = os.path.join(rd, 'gate', 'brief_steps.json'); X = _j(p) or {}
    if bid in X: X[bid]['answered'] = _now(); json.dump(X, open(p, 'w'), indent=1)


def _first(U, s):
    """What stands in the way of asking for a reading now: readers still out, and faults already found that nobody has fixed (Kilian 2026-12-29, after sixteen rounds on Vistra, each
    started after one or two small fixes: "FIX!!!!!! THEM!!!!!! ALLLLL!!!!!"). A fault on a card of his waits for him and holds nothing up."""
    S1 = _j(os.path.join(_rd(U, s), 'supervisor.json')); P = problems(U, s, S1); X = _j(os.path.join(_rd(U, s), 'gate', 'brief_steps.json')) or {}; H = both(U, s, base(U, s)[0], S1)
    un = {i.partition('|')[2] for i, _ in P if i.startswith('unread|')}; card = {c.get('step_check') for c in S1.get('judgment_calls_for_kilian') or [] if isinstance(c, dict)}
    out = [(b, [k for k in r.get('inputs') or {} if k in un and r['inputs'][k]['of'] == mark(S1, s, k, H)]) for b, r in X.items() if r.get('at') and not r.get('answered')]; out = [(b, k) for b, k in out if k]
    T = [f"a reader is still out on {', '.join(k)} (brief {b}): record the answer first; if that agent died, run brief again with --again" for b, k in out]
    return T, [t for i, t in P if not i.startswith('unread|') and i not in card]


def _record_whole(U, s, A, B, save, rd, S1):
    W = A.get('whole'); S1, laid = _as_read(S1, s, {k: dict(held=(B.get('held') or {}).get(k), of=(B.get('marks') or {}).get(k)) for k in B['ks']}); H = both(U, s, base(U, s)[0], S1); sp = os.path.join(rd, 'gate', 'step_check.json'); P = _j(sp) or dict(inputs={}, moves={})
    if not isinstance(W, dict) or not isinstance(W.get('stacks'), list) or not str(W.get('looked') or '').strip(): return [], ['whole: needs ledger and stacks (lists) and looked']
    if B.get('ledger') and (not isinstance(W.get('ledger'), list) or not W['ledger'] or any(not isinstance(x, dict) or not str(x.get('thing') or '').strip() or not x.get('held_in') or not isinstance(x.get('finding'), str) for x in W['ledger'])): return [], ['whole: ledger needs a row for each thing: thing, held_in, finding ("" when it is whole and counted once)']
    E = [] if _of_whole(S1, s, H, B['ks']) == B['whole'] or laid and all(k in laid or B['marks'].get(k) == mark(S1, s, k, H) for k in B['ks']) else ['an input or its reading changed since the brief was written; write the brief again']; size = sizer(U, s, S1, H.gone); w0 = P.get('whole') or {}
    if w0.get('of') == B['whole'] and w0.get('stacks'): E.append('a reader has judged these steps together already')
    for n, x in enumerate(W['stacks'], 1):
        if not isinstance(x, dict) or not all(str(x.get(k) or '').strip() for k in ('what', 'why')) or not isinstance(x.get('inputs'), list) or not x['inputs'] or any(k not in H and k not in B['ks'] for k in x['inputs']): E.append(f'stack {n}: needs what, why and inputs, named as headed'); continue
        x['effect'] = size(str(x.get('input')), x.get('without'))
        if x['effect'] is None and x.get('without') is not None: E.append(f"stack {n}: without can't be put on {x.get('input')}: give it in the shape of that input's own list")
        elif x.get('without') is not None and x['without'] == H.get(x.get('input')): E.append(f'stack {n}: without is the booked figures themselves')
        elif B.get('shape') and x['effect'] and x.get('input') in H: E += _shape(base(U, s)[0], S1, x['input'], x, H)
    if E: return [], E
    P['whole'] = dict(of=B['whole'], stacks=W['stacks'], ledger=W.get('ledger') or [], looked=W['looked'], utc=_now(), **{k: B[k] for k in ('held', 'marks') if k in B})
    if save: json.dump(P, open(sp, 'w'), indent=1); _answered(rd, A['brief'])
    return ['all steps together: ' + (' | '.join(faults(_whole_reading(P['whole']))) or 'nothing that counts')], []


def to_judge(U, s, S0, S1, P):
    """The changed inputs a reader holds: not his proven picks, and not what moves the target too little to need one unless it was read all the same."""
    H = both(U, s, S0, S1); his = picked(U, s, S0, S1); ks = [k for k in scope(S0, S1, s, H) if k not in his]; little = carry(U, s, S0, S1, P, H, ks)[1]
    return [k for k in ks if k not in little]


def figures_mark(S, k):
    """What an input holds, for no_reading, so an order counts for these figures alone: a driver's years and quarters, any other input as a reader would be given it (mark)."""
    if not k.startswith('driver '): H = held(S, S.get('symbol')); return mark(S, S.get('symbol'), k, H) if k in H else None
    x = next((x for x in _ri(S).get('drivers') or [] if k == f"driver {x.get('id')}"), None)
    return _sha([x.get('years'), x.get('quarters')]) if x else None


def unread_by_order(S):
    """The inputs Kilian ordered live without a review (2026-12-29: "no fucking review or whatever other bullshit"): reconciled_inputs.no_reading {inputs: {"driver X": figures_mark}, message, quote}.
    His words are proven from the server's copy; other figures, other inputs and every other refusal stay as they are. {input: the message}."""
    import decision_proof as DP; out = {}
    for e in _ri(S).get('no_reading') or []:
        if not isinstance(e, dict) or not isinstance(e.get('inputs'), dict): continue
        try: DP.cite_proof(dict(cite=dict(message=e.get('message'), quote=e.get('quote'))))
        except DP.Unproven: continue
        out.update({k: e['message'] for k, h in e['inputs'].items() if h and h == figures_mark(S, k)})
    return out


def problems(U, s, S1=None, S0=None, raw=False):
    """[(id, text)] of the changed inputs and moves without a clean reading, less what he ordered live without one (unread_by_order; raw: with it)."""
    S1 = S1 or _j(os.path.join(_rd(U, s), 'supervisor.json')); out = _problems(U, s, S1, S0, raw); free = {} if raw else unread_by_order(S1)
    if not free or any(i.startswith('unread|driver ') and i[7:] not in free for i, _ in out): return [x for x in out if not (x[0].startswith('unread|') and x[0][7:] in free)]
    return [x for x in out if not (x[0].startswith('unread|') and (x[0][7:] in free or x[0] == 'unread|whole' or x[0].startswith('unread|move ')))]


def _problems(U, s, S1=None, S0=None, raw=False):
    S1 = S1 or _j(os.path.join(_rd(U, s), 'supervisor.json')); S0, whole = (S0, False) if S0 else base(U, s); P = store(U, s); H = both(U, s, S0, S1); out = []; his = picked(U, s, S0, S1)
    todo = f'{ENV}python3 {HERE}/step_check.py brief {U} {s}'
    ks = [k for k in scope(S0, S1, s, H) if k not in his]; P, little = carry(U, s, S0, S1, P, H, ks)  # also held against a new report, like what was not touched
    late = {}
    if whole: out, late = report_problems(U, s, S1, P, H, _moved(U, s, S0, S1))
    for k in ks:
        r = P['inputs'].get(k)
        if k in little: continue
        if not r or r.get('of') != mark(S1, s, k, H): out.append((f'unread|{k}', f"{k}: no independent reader has held {'its cuts and raises' if k in H else 'taking it out'} against their sources as it stands: {todo}" + ('' if k in H else ' (say why under reconciled_inputs.taken_out: input, why, source, words)'))); continue
        F = faults(r)
        if F and not _card_closes(s, S1, k, r):
            if _rewritten(r, S1, k): out.append((f'unread|{k}', f'{k}: its working was rewritten after a reader found it wrong; have it read again: {todo}'))
            else: out.append((fault_id(k, r), f"{k}: " + ' | '.join(F)))
    read = [k for k in ks if k not in little]
    out += [x for x in whole_problems(U, s, S1, P, H, read, late, S0) if x[0] != 'unread|whole' or not any(i.startswith('unread|') for i, _ in out)]  # `brief` asks for it beside the others from the first round on, so what it found shows at once
    for i, m in _open_moves(U, s, S0, S1).items():
        r = P['moves'].get(i) or _move_read(P, m)
        if _uncaused(m): continue  # move_problems
        if not r or r.get('cause') != _sha(m['cause']): out.append((f'unread|move {i}', f"{m['text']}: no reader has judged its cause: {todo}"))
        elif r.get('holds') is not True: out.append((f'move|{i}', f"{m['text']}: the cause given does not explain it: {r.get('why')}"))
    return pick_problems(U, s, S0, S1, H, his) + (out if raw or not round_done(U, s) else _after(U, s, S1, S0, H, out, True)[0])


def since(U, s):
    """When this build began: a set in use was last saved then (the nightly's own saves aside); an unfinished round has one build."""
    if not finished(U, s) or not _saved(U, s): return ''
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', ROOT, 'log', '-1', '--format=%ct', '--invert-grep', '--grep=^data: ', '--', f'valuation/runs/{U}/{s}/supervisor.json'], capture_output=True, text=True).stdout.strip()
    return dt.datetime.fromtimestamp(int(r), dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') if r else ''


def round_done(U, s):
    """One round of readers, then done (Kilian 2026-12-29: "i told you one round and done what is this"; 2026-12-24 of reviews: "one review, all cases [...] all fixes are to be made in one go"). True once every
    brief of this build's first round is answered: from then on nothing is read again, and code holds the fixes (_after)."""
    b0 = since(U, s); X = [x for x in (_j(os.path.join(_rd(U, s), 'gate', 'brief_steps.json')) or {}).values() if x.get('at') and str(x['at']) > b0 and not x.get('report')]
    A = [x for x in X if x.get('answered')]; ks = lambda x: set(x.get('inputs') or {}) | ({'whole'} if x.get('whole') else set())
    if not A: return False
    end = min(x['answered'] for x in A); return set().union(*(ks(x) for x in X if x['at'] <= end)) <= set().union(*map(ks, A))


def _says(U, s, S1):
    """[(input, first words of a finding)] the builder answers instead of booking the reader's figures: reconciled_inputs.after_reading {input, finding, why, source, words}, the words on the page it names."""
    out, bad = [], []
    for x in _ri(S1).get('after_reading') or []:
        if not isinstance(x, dict) or any(not str(x.get(f) or '').strip() for f in ('input', 'finding', 'why', 'source', 'words')): bad.append('an entry of after_reading needs input, finding (the first words of what the reader found), why, source and words'); continue
        if on_page(_rd(U, s), S1, x['source'], x['words']) is False: bad.append(f"after_reading, {x['input']}: \"{x['words'][:120]}\" is not on {x['source']}"); continue
        out.append((x['input'], x['finding']))
    return out, bad


def _after(U, s, S1, S0, H, out, whole_ok):
    """The one round is over: (what of it is still open, what changed since that no reader saw). A finding closes on the readers' own figures, by arithmetic, or on the builder's answer with its source."""
    P = store(U, s); w = P.get('whole') or {}; said, bad = _says(U, s, S1); val = _valuer(U, s, S1); keep, new = [(i, t) for i, t in out if not i.startswith(('unread|', 'whole|'))], []; card = {i for i, _ in out}
    name = lambda x: str(x.get('what') or x.get('words') or 'together'); left = lambda F, k: [p for p in F if not any(a == k and name(p[3]).startswith(b) for a, b in said)]
    byin = {}
    for p in _counts(_whole_reading(w)): byin.setdefault(str(p[3].get('input')), []).append(p)
    def booked(k, was, F, more):
        """The figures of k are what the corrections F lead to, alone or with what the other reader asked for."""
        c = _corrected(F, was)
        for G in (c, *(_plus(c, _corrected(M, was), was) for M in more if M)):
            e = val(_lay(S1, k, G, H)) if G is not None and k in H else None
            if e is not None and abs(e) < _pct(): return True
        return False
    how = f"book the reader's figures (code checks the sum), or answer it under reconciled_inputs.after_reading {{input, finding: its first words, why, source, words}}. The one round of readers is over: nobody reads it again"
    for i, t in out:
        k = i.partition('|')[2]
        if not i.startswith('unread|') or k == 'whole' or k.startswith('move '): continue
        q = P['inputs'].get(k) or {}; F = left(_counts(q), k)
        if not q: new.append(k)
        elif not F: new.append(k) if not _counts(q) else None
        elif not booked(k, q.get('held'), F, [left(byin.get(k, []), k)]): keep.append((f'after|{k}', f"{k}: {' | '.join(x[1] for x in F)}: {how}"))
    keep = [(i, t) for i, t in keep if not (i.partition('|')[0] in H and (F := _counts(P['inputs'].get(i.partition('|')[0]) or {}) or _counts(dict(against=((P.get('report') or {}).get('found') or {}).get(i.partition('|')[0]) or [], together=dict(agrees=True)))) and not left(F, i.partition('|')[0]))]  # answered with its source
    if whole_ok and any(i.startswith(('unread|', 'whole|')) for i in card):
        r = _whole_reading(w)
        if not _card_closes(s, S1, {k for x in w.get('stacks') or [] for k in x['inputs']}, r, fault_id('whole', r)):
            for k, F0 in byin.items():
                F = [p for p in F0 if not any(a in p[3]['stack']['inputs'] and name(p[3]).startswith(b) for a, b in said)]; was = _then(w, k, S0, held(S0, s) if S0 else {})[1]
                if F and not booked(k, was, F, [left(_counts(P['inputs'].get(k) or {}), k)]): keep.append((f'after|whole {k}', f"the steps stack, {k}: {' | '.join(x[1] for x in F)}: {how}"))
    return [('after|entry', x) for x in bad] + keep, new


def unread_since(U, s):
    """The inputs that changed after the one round and that no reader saw: for the message to Kilian."""
    S1 = _j(os.path.join(_rd(U, s), 'supervisor.json')); S0 = base(U, s)[0]; return _after(U, s, S1, S0, both(U, s, S0, S1), problems(U, s, S1, raw=True), False)[1] if round_done(U, s) else []


def _moved(U, s, S0, S1): ks = scope(S0, S1, s); return set(ks) - set(moved_little(U, s, S0, S1, ks))  # the others are held against a new report as if untouched
def _forecast(k, v):
    """An input that says something about the future: a balance sheet figure and a formula are as filed and as built."""
    return not k.startswith(('balance ', 'shares ', 'formula ')) and v not in (0, 0.0, None, []) and not (isinstance(v, list) and not any(v))


def _kept(S1, s, H, changed): return [k for k, v in H.items() if k not in changed and _forecast(k, v)]
def _filings(U, s): return (_j(os.path.join(_rd(U, s), 'update.json')) or {}).get('filings_since_base') or []


def report_problems(U, s, S1, P, H, changed):
    """A round a company report started: each input it leaves as it was has been held against the report. (problems, {input: what the report says against it})."""
    R, out, got = P.get('report') or {}, [], {}; read = R.get('read') or {} if R.get('of') == _sha(_filings(U, s)) else {}
    late = [k for k in _kept(S1, s, H, changed) if read.get(k) != mark(S1, s, k, H)]
    if late: out.append(('unread|report', f"{len(late)} input(s) left as they were have not been held against the new company report ({', '.join(late)[:300]}): {ENV}python3 {HERE}/step_check.py report {U} {s}"))
    for k in _kept(S1, s, H, changed):
        if k in late: continue
        r = got[k] = dict(steps=[], others=[], together=dict(agrees=True), of=read.get(k), utc=(R.get('at') or {}).get(k), against=(R.get('found') or {}).get(k) or []); F = faults(r); c = P['inputs'].get(k) or {}
        if faults(r, True) and c.get('contested') and c.get('of') == mark(S1, s, k, H) and str(c.get('utc')) >= str(r['utc']): r = got[k] = c; F = faults(c)  # a second reader has judged it, the report included
        if F and not _card_closes(s, S1, k, r): out.append((fault_id(k, r), f"{k}: " + ' | '.join(F)))
    return out, got


def report_brief(U, s, rd=None, S1=None, filings=None, out='report_read.json'):
    """One brief for every input the round leaves as it was; its path, or None."""
    import linked_inputs as L, option_read as O
    if S1 is None:
        S1 = _j(os.path.join(_rd(U, s), 'supervisor.json')); S0, whole = base(U, s)
        if not whole: return None
        changed = _moved(U, s, S0, S1)
    else: changed = set()
    rd = rd or _rd(U, s); filings = filings or _filings(U, s); H = held(S1, s); R0 = (_j(os.path.join(rd, 'gate', 'step_check.json')) or {}).get('report') or {}; had = R0.get('read') or {} if R0.get('of') == _sha(filings) else {}
    ks = [k for k in _kept(S1, s, H, changed) if had.get(k) != mark(S1, s, k, H)]  # what a reader has held against this report stays judged
    q = _ri(S1).get('quarters') or {}; lab, na = q.get('labels') or [], int(q.get('actual') or 0)
    if not ks: return None
    size = sizer(U, s, S1)
    B = [REPORT.format(s=s, U=U, rd=rd, here=HERE, env=ENV, me=os.path.abspath(__file__), asof=S1.get('as_of'), out=out, filings='\n'.join('- ' + json.dumps(f) for f in filings))]
    B += [_input(S1, k, H, lab, na, size) for k in ks]
    return _write_brief(rd, B, out, dict(report={k: mark(S1, s, k, H) for k in ks}, filings=_sha(filings)))


def _sents(w): return [x for x in re.split(r'(?<=[.;|])\s+', w) if x.strip()]


def _earlier(P, k, S1, H):
    """What an earlier reader passed on this input before its figures or words changed: (reading, the working that is new since), or None: it is read whole."""
    r = P['inputs'].get(k) or {}
    if not r.get('sents') or r.get('held') is None or k not in H: return None
    old = set(r['sents']); return r, [x for x in _sents(working(S1, k)) if _sha(x) not in old]


def _sound(r): return [x for x in r.get('steps') or [] if all(x.get(b) is True for b in ('same_thing', 'same_way', 'size_ok'))]


def _since(k, r, S1, H, sh):
    """The part of a brief that keeps a second reader to what changed since the first."""
    T = _lay(S1, k, r['held'], H); v = held(T, '') if T is not None else {}; ok = _sound(r); bad = [x for x in faults(r, True)]
    return (f"\nAN EARLIER READER HELD THIS INPUT. The figures then: {json.dumps(v.get(k, r['held']))}\nSteps that reader found sound, by number:\n" + (''.join(f"  {n}. {x['what']} ({x['direction']}, {x.get('periods')}): {x.get('why')} Source: {x.get('source')}\n" for n, x in enumerate(ok, 1)) or '  none\n')
            + ('Found wrong then (say of each whether the figures still hold it; a step if they do):\n' + ''.join(f'  - {x}\n' for x in bad) if bad else '')
            + "Judge what is new or changed: under steps only new steps, steps whose figures moved for another reason than plain arithmetic, and a sound one you can now prove wrong with a source's words. Put the number of each sound step that still stands "
              'under "stands" and of each no longer in the figures, or judged again under steps, under "gone": every number in one of the two. Judge "together" on all of them. Leave "others" to sources the new part rests on.\n')


def _input(S1, k, H, lab, na, size, v0=None, S0=None, since=None, full=''):
    """One input as a brief shows it: its figures, how large a step must be to count, and the builder's words (since: (earlier reading, new words); the rest then stands in the file full)."""
    import linked_inputs as L, option_read as O
    if k not in H:
        e = size(k, v0); reason = working(S1, k) or 'no reason given under taken_out'
        return (f"\n## {k}\n{O._name(S0, k)}\n{'NO LONGER TYPED: the model works it out now' if _there(S1, k) else 'TAKEN OUT by this change'}. It held: {json.dumps(v0)[:3000]}\n" + ('' if e is None else f'Put back as it was, it moves the target {e:+.2f}%\n')
                + f"Why the build took it out: {reason}\nWhat stood behind it: {working(S0, k) or 'none'}\n"
                + "The step to judge is taking it out: what source or event says it no longer holds, or where the figure went. Where a part is false, give under without the figures it held.\n")
    v = H[k]; full = L.inputs(S1).get(k); sh = lambda x: O._show(x, lab, na) if isinstance(x, list) and len(x) == len(lab) - na else json.dumps(x)
    rep = full[:na] if k.startswith(('driver', 'constant')) and isinstance(full, list) and len(full) == len(lab) else None
    d = _ruled(S1, k); v = d['quarters'][na:] if d else v
    up = [x * 1.01 for x in v] if _numbers(v) else v * 1.01 if isinstance(v, (int, float)) else None; e = size(k, up)  # source: the definition of per cent, the unit the line below shows; it decides nothing
    return (f"\n## {k}\n{O._name(S1, k)}\n" + (f'reported: {O._show(rep, lab)}\n' if rep else '') + (f'before this change: {sh(v0)}\n' if v0 is not None and v0 != v else '') + (f'the rule: {json.dumps(H[k])}\n' if d else '') + f'booked now: {sh(v)}\n'
            + (f'as a list: {json.dumps(v)}\n' if isinstance(v, list) else '')
            + ('' if e is None else f'1% on every figure of this input moves the target {abs(e):.2f}%' + (f', so a step under about {_pct() / abs(e):.1f}% of it is small' if e else '') + '\n')
            + (f"The builder's working: {working(S1, k) or 'none'}\n" if not since else f"The builder's working, new or changed since an earlier reading: {' '.join(since[1]) or 'none'}\nAll of it, for a word you need: {full}, under ## {k}\n" + _since(k, since[0], S1, H, sh)))


def _others(S1, s, H, ks, rd, out, more=()):
    """What the build says about the inputs left alone: their names in the brief, all of it in a file beside it."""
    W = {k: w for k in _kept(S1, s, H, set(ks)) if (w := working(S1, k))}; f = os.path.join(rd, 'gate', 'workings_' + out.replace('.json', '.md')); os.makedirs(os.path.dirname(f), exist_ok=True)
    open(f, 'w').write(''.join(f'## {k}\n{w}\n\n' for k, w in {**W, **{k: working(S1, k) for k in more}}.items()))
    return (f"\n# The builder's working for the inputs not changed\n{f} holds it: read there in full each one that bears on a revenue, cost or value line you judge. It has: {', '.join(W)}\n\n")


PAGES_S, QUIET_S = 15, 3   # source: a brief's 53 unsaved pages took 14.5 s side by side, all but two of them under 4 s (2026-12-24), so when none has come in for QUIET_S only pages that hang are left


def _fetch(rd, urls):
    """Save the pages no reader has a copy of, side by side, beside the round's own sources (gate/pages: the citation gate's record stays as it was). A page not in by PAGES_S is left to the reader and not asked for again."""
    import source_snap as N, threading
    have = N.load(rd); todo = [u for u in urls if u not in have]
    if not todo or os.environ.get('NO_PAGE_FETCH'): return have
    left, end, last = iter(todo), time.time() + PAGES_S, [time.time()]; lock, open_ = threading.Lock(), set()
    def work():
        while time.time() < end:
            with lock:
                u = next(left, None)
                if u is None: return
                open_.add(u)
            try: N.snap(rd, u)
            except Exception: pass   # the reader opens it, as before
            with lock: open_.discard(u); last[0] = time.time()
    T = [threading.Thread(target=work, daemon=True) for _ in range(min(16, len(todo)))]
    for t in T: t.start()
    while any(t.is_alive() for t in T) and time.time() < min(end, last[0] + QUIET_S): time.sleep(.05)
    end = 0
    with lock: late = set(open_)
    for u in late: N._save(rd, u, dict(url=u, status='late'))
    return N.load(rd)


def copies(rd, text):
    """Where the saved copy of each link in a brief lies, so that no reader has to look for it or fetch it (2026-12-22 and 23: up to half of a run went to that)."""
    import source_snap as N
    U = list(dict.fromkeys(x.rstrip('.,;') for x in re.findall(r'https?://[^\s|)\]"\'<>]+', text))); I, out, none = N.load(rd), [], []
    def at(folder, r): return os.path.join(folder, 'sources', os.path.basename(str((r or {}).get('file') or '-')))
    more = os.path.join(rd, 'gate', 'pages'); J = _fetch(more, [u for u in U if not N.is_filing(u) and not os.path.isfile(at(rd, I.get(u)))])
    for u in U:
        f = next((f for f in ([os.path.join(rd, 'gate', 'filings', _sha(u) + '.txt')] if N.is_filing(u) else [at(rd, I.get(u)), at(more, J.get(u))]) if os.path.isfile(f)), None)
        if f: out.append(f'{u}: {f} ({os.path.getsize(f):,} characters)')
        elif not N.is_filing(u): none.append(u)
    return ('\n# Saved copies\nRead and search these files; fetch a link only when it has none here or its copy lacks what you need.\n' + ('\n'.join(out) or 'none') + ('\nNo copy, open the link: ' + ' '.join(none) if none else '')
            + f'\nEvery other saved page of this round: {rd}/sources/index.json maps links to files.\n')


def groups(ks, S1, gone={}, new={}):
    """The inputs dealt out to as few readers as can hold them without crowding their context (ROOM), the heaviest first. new: {input: the only words of it a second reader is given}."""
    cost = {k: COST[0] + COST[1] * (len(new[k] if k in new else working(S1, k)) + (len(working(gone[k], k)) if k in gone else 0)) / 1000 for k in ks}; G = []  # source: study result, adhoc/step_check_1224/trial.md; COST[1] is per thousand characters
    for k in sorted(ks, key=lambda k: -cost[k]):
        g = next((g for g in G if sum(cost[x] for x in g) + cost[k] <= ROOM), None)
        if g is None: G.append([k])
        else: g.append(k)
    return G


def _known_steps(P, H, S, s, but):
    out = []
    for k, r in P['inputs'].items():
        if k in but or k not in H or r.get('of') != mark(S, s, k, H): continue
        out += [f"- {k}: {x['what']} ({x['direction']}, {x.get('periods')}): {x.get('why')}" for x in r.get('steps') or []]
    return '\n'.join(out)


def brief(U, s, only=None, S0=None, S1=None, rd=None, out='steps_read.json', mv=None, plan=False):
    """Writes the brief for what needs a reading; its path, or None. only: these inputs. S1, rd, mv: a set that is not a round's own (tests, trials)."""
    import linked_inputs as L, option_read as O
    if S1 is None: S1 = _j(os.path.join(_rd(U, s), 'supervisor.json')); S0, _ = base(U, s)
    rd = rd or _rd(U, s); P = _j(os.path.join(rd, 'gate', 'step_check.json')) or dict(inputs={}, moves={})
    H = both(U, s, S0, S1); P0 = P; P, little = (P, {}) if only else carry(U, s, S0, S1, P, H, [k for k in scope(S0, S1, s, H)]); A = _was(S0, s, H); R = _ri(S1); q = R.get('quarters') or {}; lab, na = q.get('labels') or [], int(q.get('actual') or 0)
    def open_(k):
        r = P['inputs'].get(k) or {}
        return r.get('of') != mark(S1, s, k, H) or bool(faults(r)) and _rewritten(r, S1, k)
    ks = only or [k for k in scope(S0, S1, s, H) if open_(k) and k not in picked(U, s, S0, S1)]
    ks = [k for k in ks if only or k not in little]
    M = mv if mv is not None else {} if only else {i: m for i, m in _open_moves(U, s, S0, S1).items() if (P['moves'].get(i) or _move_read(P, m) or {}).get('cause') != _sha(m['cause'])}
    if plan: return ks, M
    if not ks and not M: return None
    I = L.inputs(S1); cited = set(); size = sizer(U, s, S1, H.gone)
    B = [ASK.format(step=STEP, pct=_pct(), s=s, U=U, rd=rd, here=HERE, env=ENV, me=os.path.abspath(__file__), asof=S1.get('as_of'), out=out)]
    again = {}
    for k in ks:
        w = working(S1, k); X = H.gone.get(k); v0 = held(X, s).get(k) if X else A.get(k); cited |= {int(i) for g in re.findall(r'(?:src|ids?)\s*#?((?:\d{1,3}(?:\s*(?:,|and|-)\s*)?)+)', w) + re.findall(r'(?<!\w)\[((?:\d{1,3}[,; ]*)+)\]', w) for i in re.findall(r'\d+', g)}
        e = None if X else _earlier(P, k, S1, H)
        if e: again[k] = e[0]
        B.append(_input(S1, k, H, lab, na, size, v0, X, e, os.path.join(rd, 'gate', 'workings_' + out.replace('.json', '.md')))); B.append(_decided_on(S1, k, H)); r0 = P['inputs'].get(k) or {}
        if r0.get('of') == mark(S1, s, k, H) and faults(r0): B.append('Before its working was rewritten a reader found this wrong with the same figures; judge whether the new working answers it:\n' + ''.join(f'- {x}\n' for x in faults(r0)))
    if M: B.append('\n# Falls and jumps\n' + ''.join(f"{i}: {m['text']}. Cause given: {json.dumps(m['cause']) if m['cause'] else 'none'}\n" for i, m in M.items()))
    old = _known_steps(P, H, S1, s, ks)
    if old: B.append(f'\n# Steps already read\n{old}\n')
    B.append("\n# How the inputs combine\n" + json.dumps({a: {b: c for b, c in (f or {}).items() if isinstance(c, str)} for a, f in (L._q(R).get('segments') or {}).items()}) + "\n\n# The model's other inputs\n" + O._model(S1, {k: v for k, v in I.items() if k not in ks}, lab))
    B.append(_others(S1, s, H, ks, rd, out, again)); B.append(O._cited(S1, cited)); B.append(copies(rd, ''.join(B)))
    return _write_brief(rd, B, out, dict(shape=True, inputs={k: dict(of=mark(S1, s, k, H), text=_sha(working(S1, k)), words=_words(S1, k), held=_raw(S1, k, H), sents=[_sha(x) for x in _sents(working(S1, k))]) for k in ks}, earlier={k: dict(steps=_sound(r), others=[x for x in r.get('others') or [] if x.get('fair') is True]) for k, r in again.items()}, moves={i: _sha(m['cause']) for i, m in M.items()}, seen={i: dict(line=m['line'], seen=m['seen']) for i, m in M.items()}))


# ---------------------------------------------------------------- the answer
def _plain(t):
    for a, b in (('\u2019', "'"), ('\u2018', "'"), ('\u201c', '"'), ('\u201d', '"'), ('\u2013', '-'), ('\u2014', '-'), ('\u00a0', ' ')): t = t.replace(a, b)
    return re.sub(r'\W+', ' ', t).lower().strip()


def on_page(rd, S, source, words):
    """True: the words are on the saved page. False: the page is there and they are not. None: no copy a script can read."""
    import source_snap as N
    src = S.get('sources') or []; m = re.search(r'https?://[^\s|)\]]+', source or ''); n = re.search(r'(?:src|id)?\s*#?(\d{1,3})\b', source or '')
    url = m.group(0) if m else (src[int(n[1]) - 1].get('url') if n and 0 < int(n[1]) <= len(src) else None)
    parts = [p for p in (_plain(x) for x in re.split(r'\.\.\.|\u2026|\[[^\]]*\]', words)) if p]
    if not parts or not url and '/mnt/' not in str(source): return None
    f = re.search(r'/mnt/(?:attach/)?project-files/[^\s)]+', source or '') or re.fullmatch(r'/mnt/(?:attach/)?project-files/\S+', url or '')
    if f or not re.match(r'https?://', url or ''):  # a file of the project: a transcript, a saved report
        f = f.group(0) if f else os.path.join(HERE, url)
        if not os.path.isfile(f): return None
        try: t = N.pdf_text(open(f, 'rb').read())[0] if f.endswith('.pdf') else open(f, errors='replace').read()
        except Exception: t = ''
    elif N.is_filing(url):  # read here; source_snap only registers a filing for the citation gate
        f = os.path.join(rd, 'gate', 'filings', _sha(url) + '.txt'); t = open(f).read() if os.path.exists(f) else ''
        if not t:
            import edgar_filings as F  # the project's own route to sec.gov
            st, body = F.http_get(url)
            if st == 200 and body and not body.startswith('%PDF-'): t = N.html_text(body); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, 'w').write(t)  # source: HTTP standard, 200 is a page served
    else:
        rec = N.load(rd).get(url)
        if not rec:  # a page that refused once is not asked again
            try: rec = N.snap(rd, url)
            except Exception: rec = None
        f = str((rec or {}).get('file') or ''); f = next((x for x in (f, os.path.join(rd, f), os.path.join(rd, 'sources', os.path.basename(f))) if os.path.isfile(x)), '')
        t = open(f, errors='replace').read() if f and rec.get('status') == 'ok' else ''
    if not t: return None
    t = _plain(t); return all(p in t for p in parts)


def _as_read(S1, s, row):
    """(the set, the inputs laid back) with the inputs of a brief as they stood when it was written: a fix made while the reader read doesn't void the answer; what it moved is measured after (carry)."""
    laid = set()
    for k, x in row.items():
        H = held(S1, s)
        if x.get('held') is None or k not in H or x['of'] == mark(S1, s, k, H): continue
        T = _lay(S1, k, x['held'], H)
        if T is not None: S1 = T; laid.add(k)
    return S1, laid


def record(U, s, f, save=True, rd=None, S1=None):
    """The reader's answer onto the round: (lines, errors); on an error nothing is written."""
    rd = rd or _rd(U, s); A = _j(f); S1 = S1 or _j(os.path.join(rd, 'supervisor.json')); E, seen = [], []
    if not isinstance(A, dict): return [], [f'{f}: no JSON answer']
    B = (_j(os.path.join(rd, 'gate', 'brief_steps.json')) or {}).get(str(A.get('brief')))
    if not B: return [], [f"brief {A.get('brief')}: not one written for this round"]
    if B.get('whole'): return _record_whole(U, s, A, B, save, rd, S1)
    if B.get('report'): return _record_report(U, s, A, B, save, rd, S1)
    P0 = _j(os.path.join(rd, 'gate', 'step_check.json')) or dict(inputs={}); S0 = base(U, s)[0]; S1, laid = _as_read(S1, s, B['inputs']); H = both(U, s, S0, S1); got = A.get('inputs') if isinstance(A.get('inputs'), dict) else {}; mv = A.get('moves') if isinstance(A.get('moves'), dict) else {}
    E += [f'{k}: not answered' for k in B['inputs'] if k not in got] + [f'{k}: not an input of this brief' for k in got if k not in B['inputs']] + [f'move {i}: not answered' for i in B['moves'] if i not in mv]
    said = lambda x, *ks: all(str(x.get(k) if x.get(k) is not None else '').strip() for k in ks)
    def quote(where, x):
        w = str(x.get('words') or '').strip()
        if not w: return
        ok = on_page(rd, S1, str(x.get('source')), w)
        if ok is False: E.append(f'{where}: these words are not on the page of {x.get("source")}: "{w[:120]}"')
        elif ok is None: seen.append(f'{where}: no script can open {x.get("source")}; the words rest on the reader')
    for k, r in got.items():
        if k not in B['inputs']: continue
        if not isinstance(r, dict) or not isinstance(r.get('steps'), list) or not isinstance(r.get('others'), list) or not isinstance(r.get('together'), dict): E.append(f'{k}: needs steps, others (lists) and together'); continue
        if k not in laid and B['inputs'][k]['of'] != mark(S1, s, k, H): E.append(f'{k}: changed since the brief was written; write the brief again')
        r0 = P0['inputs'].get(k) or {}; e0 = (B.get('earlier') or {}).get(k)
        if e0:
            st, gn = r.get('stands') or [], r.get('gone') or []; want = list(range(1, len(e0['steps']) + 1))
            if not isinstance(st, list) or not isinstance(gn, list) or sorted(map(str, st + gn)) != sorted(map(str, want)): E.append(f"{k}: every sound step of the earlier reading ({', '.join(map(str, want)) or 'none'}) belongs under stands or under gone, once"); continue
        if r0.get('of') == B['inputs'][k]['of'] and r0.get('text') == B['inputs'][k]['text'] and faults(r0, True): E.append(f'{k}: a reader has judged it as it stands')
        for n, x in enumerate(r['steps'], 1):
            w = f'{k}, step {n}'
            if not isinstance(x, dict) or not said(x, 'what', 'periods', 'size', 'why') or x.get('direction') not in ('lower', 'raise') or any(not isinstance(x.get(b), bool) for b in ('same_thing', 'same_way', 'size_ok')):
                E.append(f'{w}: needs what, direction, periods, size, why, and true or false for same_thing, same_way, size_ok'); continue
            if x.get('estimate') is True and x['same_thing'] and x['same_way'] and not said(x, 'size_from'): E.append(f'{w}: an estimate that holds needs its evidence and the sum under size_from')
            if x.get('estimate') is not True and x['same_thing'] and x['same_way'] and not said(x, 'source', 'words', 'measures'): E.append(f'{w}: said to agree with a source, without its link, exact words and what they measure')
            if x['size_ok'] and not said(x, 'size_from'): E.append(f'{w}: size_ok without size_from')
            quote(w, x)
        for n, x in enumerate(r['others'], 1):
            w = f'{k}, other {n}'
            if not isinstance(x, dict) or not said(x, 'source', 'words', 'why') or x.get('points') not in ('lower', 'raise', 'same') or any(not isinstance(x.get(b), bool) for b in ('used', 'fair')): E.append(f'{w}: needs source, words, points, used, fair and why'); continue
            quote(w, x)
        if not isinstance(r['together'].get('agrees'), bool) or not said(r['together'], 'why'): E.append(f'{k}: together needs agrees and why')
        if r['steps'] and not r['others'] and not (e0 and e0['others']) and not said(r, 'note'): E.append(f'{k}: no other statement found: say under note where you looked')
    for i in B['moves']:
        r = mv.get(i)
        if isinstance(r, dict) and isinstance(r.get('holds'), bool) and said(r, 'why') and (not r['holds'] or said(r, 'source', 'words')): quote(f'move {i}', r)
        elif r is not None: E.append(f'move {i}: needs holds and why, and source and words when it holds')
    if E: return [], E
    size = sizer(U, s, S1, H.gone)
    for k, e0 in (B.get('earlier') or {}).items():  # one reading again: what still stands of the first, and this one's
        got[k]['steps'] = [x for n, x in enumerate(e0['steps'], 1) if str(n) in map(str, got[k].get('stands') or [])] + got[k]['steps']; got[k]['others'] = e0['others'] + [x for x in got[k]['others'] if x.get('words') not in [y.get('words') for y in e0['others']]]
    for k in B['inputs']:
        for x, ok in [(x, all(x.get(b) is True for b in ('same_thing', 'same_way', 'size_ok'))) for x in got[k]['steps']] + [(x, x['fair']) for x in got[k]['others']] + [(got[k]['together'], got[k]['together']['agrees'])]:
            if ok: continue
            x['effect'] = size(k, x.get('without'))
            if x.get('without') is not None and x['without'] == H.get(k): E.append(f"{k}: \"{str(x.get('what') or x.get('words') or 'together')[:60]}\": without is the booked figures themselves: take the step out")
            if x['effect'] is None and x.get('without') is not None: E.append(f"{k}: \"{str(x.get('what') or x.get('words') or 'together')[:60]}\": without can't be put on the set: give it in the shape of the input's own list, {json.dumps(H.get(k))[:200]}")
            elif B.get('shape') and x['effect'] and k in H: E += _shape(base(U, s)[0], S1, k, x, H)
    if E: return [], E
    sp = os.path.join(rd, 'gate', 'step_check.json'); P = _j(sp) or dict(inputs={}, moves={}); L_ = []
    alone = not S0
    if alone and save: json.dump(S1, open(os.path.join(rd, 'gate', f"set_{A['brief']}.json"), 'w'))  # a pick of his is recognised on the set as read (picked)
    for k in B['inputs']:
        r = dict({x: got[k].get(x) for x in ('steps', 'others', 'together', 'note')}, **B['inputs'][k], utc=_now(), **(dict(read_in=A['brief']) if alone else {}), by_reader_only=[x for x in seen if x.startswith(k + ',')])
        P['inputs'][k] = r; F = faults(r); L_.append(f"{k}: {len(r['steps'])} steps, " + ('clean' if not F else f'{len(F)} FAULTS') + ''.join(f'\n    - {x}' for x in F))
    for i in B['moves']: P['moves'][i] = dict(mv[i], cause=B['moves'][i], utc=_now(), **((B.get('seen') or {}).get(i) or {})); L_.append(f"move {i}: {'explained' if mv[i]['holds'] else 'NOT EXPLAINED'}: {mv[i]['why']}")
    if save: json.dump(P, open(sp, 'w'), indent=1); _answered(rd, A['brief'])
    return L_ + seen, []


def _record_report(U, s, A, B, save, rd, S1):
    G = A.get('report') if isinstance(A.get('report'), dict) else {}; H = held(S1, s); size = sizer(U, s, S1); seen = []
    E = [f'{k}: not answered (an empty list when nothing contradicts it)' for k in B['report'] if not isinstance(G.get(k), list)] + [f'{k}: not an input of this brief' for k in G if k not in B['report']]
    E += [f'{k}: changed since the brief was written; write the brief again' for k in B['report'] if B['report'][k] != mark(S1, s, k, H)]
    for k, X in G.items():
        for n, x in enumerate(X if isinstance(X, list) and k in B['report'] else [], 1):
            if not isinstance(x, dict) or any(not str(x.get(a) or '').strip() for a in ('what', 'words', 'source', 'why')): E.append(f'{k}, {n}: needs what, words, source and why'); continue
            ok = on_page(rd, S1, x['source'], x['words'])
            if ok is False: E.append(f"{k}, {n}: these words are not on the page of {x['source']}: \"{x['words'][:120]}\"")
            elif ok is None: seen.append(f"{k}, {n}: no script can open {x['source']}; the words rest on the reader")
            x['effect'] = size(k, x.get('without'))
            if x['effect'] is None and x.get('without') is not None: E.append(f"{k}, {n}: without can't be put on the set: give it in the shape of the input's own list, {json.dumps(H[k])[:200]}")
    sp = os.path.join(rd, 'gate', 'step_check.json'); P = _j(sp) or dict(inputs={}, moves={}); R0 = P.get('report') or {}; R0 = R0 if R0.get('of') == B['filings'] else {}
    E += [f'{k}: a reader has held it against the report already' for k in B['report'] if (R0.get('read') or {}).get(k) == B['report'][k] and (R0.get('found') or {}).get(k)]
    if E: return [], E
    now = _now(); keep = lambda f: {k: x for k, x in (R0.get(f) or {}).items() if k not in B['report']}
    P['report'] = dict(of=B['filings'], read=dict(keep('read'), **B['report']), at=dict(keep('at'), **{k: now for k in B['report']}), found=dict(keep('found'), **{k: x for k, x in G.items() if x}), by_reader_only=(R0.get('by_reader_only') or []) + seen)
    if save: json.dump(P, open(sp, 'w'), indent=1)
    return [f"{k}: " + ' | '.join(faults(dict(against=x, together=dict(agrees=True))) or ['nothing that counts']) for k, x in G.items() if x] + seen, []


HOW = ("Book what the readers found with their own figures, all in one build, or answer a finding under reconciled_inputs.after_reading {input, finding, why, source, words}. One round of readers, then done: nothing is read twice. A real choice between "
       'readings of the evidence: a card for Kilian with "step_check": the id step_check.py check prints. No override.')


def _words(S, k): return _sha(re.sub(r'[\d.,%]+', '#', working(S, k)))


def _rewritten(r, S1, k):
    """The builder's case for a faulted input is another one now: a figure brought up to date in the same words is none."""
    return r.get('text') != _sha(working(S1, k)) and r.get('words') != _words(S1, k)


def open_texts(U, s, S1=None, S0=None):
    import model_engine as ME
    if not _ri(S1 or _j(os.path.join(_rd(U, s), 'supervisor.json'))).get('years'): return []  # no model the engine can value: no target comes from it
    try: return [t for t, _ in move_problems(U, s, S1, S0)] + [t for _, t in problems(U, s, S1, S0)]
    except ME.FrozenError: return []  # model_freeze.py (Kilian 2026-11-30): its engine does not run, so nothing of it can go live


def commit_problems(changes, read, old):
    """routines/precommit.py: a set in use is saved only when every input the change moves has a clean reading. A
    round still being built is saved as it is: name_update.py gate and finish hold it. The commit that finishes it is held too."""
    P = []
    for st, p in changes:
        m = re.fullmatch(r'valuation/runs/([^/]+)/([^/]+)/supervisor\.json', p)
        if st == 'D' or not m: continue
        if not finished(*m.groups()): continue
        try: S1, S0 = json.loads(read(p)), json.loads(o) if _saved(*m.groups()) and (o := old(p)) else None  # none: against the round it started from
        except (TypeError, ValueError): continue  # format and existence are other checks' work
        P += [f'{m[2]} {m[1]}: {t}. {HOW}' for t in open_texts(m[1], m[2], S1, S0)]
    return P


def refuse(U, s, step):
    """RULES 68. Kilian 2026-12-24: "ok don't let mistakes of this type happen again with the strongest possible enforcement"."""
    P = open_texts(U, s)
    if P: sys.exit(f"REFUSED (step_check.py, {step} {s} {U}): {len(P)} cut(s), raise(s) or jump(s) that their sources don't support or that nobody has read:\n- " + '\n- '.join(P) + '\n' + HOW)


def unread_live(D):
    """[(path, texts)] of the sets the run of day D values whose copy on disk moves an input of the committed one, or that no round stands behind, without a clean reading."""
    P = sorted({'valuation/' + f for r in glob.glob(os.path.join(RUNS, D, '*', 'result.json')) for f in [str(((_j(r) or {}).get('research_leg') or {}).get('set_file') or '')] if f.startswith('runs/')})
    if not P: return []
    out = []
    N = _record(); new = [p for p in P if _stage(*p.split('/')[2:4], N) is None]  # a new name's first model: read before its first target goes out, whenever it was saved
    for p in dict.fromkeys(_changed(P) + new):
        U, s = p.split('/')[2:4]
        if os.path.exists(os.path.join(ROOT, p)) and finished(U, s):
            T = open_texts(U, s)
            if T: out.append((p, T))
    return out


def save_first(U, s, root=ROOT):
    """What the save would refuse of this build, asked while it is still a draft: its scripts touched since the set was last saved, and the draft's layout against the saved set.
    Vistra 2026-12-29: 68 numbers without a source and a changed key order came out only after the model was live."""
    import safe_commit as SC, format_check as FC
    rel = f'valuation/runs/{U}/{s}'; g = lambda *a: SC._git(root, *a).stdout; since = int((g('log', '-1', '--format=%ct', '--', f'{rel}/supervisor.json') or '0').strip() or 0)
    F = [x[3:].strip('"') for x in g('status', '--porcelain', '-uall', '--', f'valuation/driver_models/{s}', f'{rel}/fixes').splitlines() if 'D' not in x[:2]]  # source: git's two status letters, a space, the path
    F = [x for x in F if os.path.isfile(os.path.join(root, x)) and os.path.getmtime(os.path.join(root, x)) > since]
    P = SC.commit(F, 'draft', root=root, dry=True)['problems'] + [x for x in SC.own_choices_problems('draft', F, root) if x.startswith('MADE-UP')] if F else []; f = os.path.join(_rd(U, s), 'supervisor.json')
    if os.path.exists(f) and os.path.realpath(f) != os.path.realpath(os.path.join(root, rel, 'supervisor.json')): P += FC.problems(f'{rel}/supervisor.json', subprocess.run(['git', '-c', 'safe.directory=*', '-C', root, 'show', f'HEAD:{rel}/supervisor.json'], capture_output=True).stdout, open(f, 'rb').read())
    return P


ASKS = re.compile(r'no independent reader has |have it read again|no reader has (?:looked at|judged)|have not been held against the new company report|not yet checked: launch|was rejected on a reading made before')  # a line a reader settles, as against one the build has to mend


def reader_line(U, s, check, text):
    """Is this refusal of a fix one a reader settles (scoped_finish.preview)?"""
    import pick_check as PC
    if check.startswith('pick re-check'): return bool(PC.asks(U, s, [(text[1:].split(']')[0], text)]))
    return bool(ASKS.search(text)) and 'one reading a build' not in text


def others(U, s, S0, S1, write=True):
    """The readers the other checks of a fix ask for, so that they start with this check's own (Kilian 2026-12-29: one round; Nvidia that day: the changed figures and dates went out as a second batch).
    (what to mend before any reader starts, [(brief, how its answer is recorded)]); write=False: (the same, the lines of what still waits for a reader)."""
    import contextlib, io, option_read as O, pick_check as PC
    d = fastcopy.dup(S1); O.keep_read(U, s, d); T = O.due(U, s, d, S0); py = f'{ENV}python3 {HERE}/'
    if not write: return [], [t for _, t in PC.asks(U, s)] + [f"{it['item']}: \"{str(a.get('build'))[:80]}\": no independent reader has judged whether it can be true" for it, a in T]
    if bad := O.unready(U, s, d, T=T): return bad, []
    out = []; b = io.StringIO()
    if PC.asks(U, s):
        try:
            with contextlib.redirect_stdout(b): out += [(p, f'{py}pick_check.py record {U} {s} {_rd(U, s)}/gate/{os.path.basename(f)}') for p, f in PC.brief(U, s) or []]
        except SystemExit as e: return [str(e.code)], []
    return [], out + [(p, f'{py}judgment_check.py read {U} {s} {_rd(U, s)}/gate/{f}') for p, f in (O.briefs(U, s, d, T=T) if T else [])]


OVER = ("the one round of readings is over and nothing is read again (Kilian 2026-12-29: \"i told you one round and done\"). Fix all they found in one build with their own figures, or answer a finding under reconciled_inputs.after_reading "
        '{input, finding, why, source, words}. step_check.py check holds the fixes by arithmetic; then go live.')


def main(a):
    if len(a) < 3 or a[0] not in ('check', 'brief', 'whole', 'report', 'record', 'same', 'remember'): print(__doc__); return 2  # source: the usage text, a command, a round and a symbol
    U, s = a[1], a[2].upper()
    if a[0] in ('check', 'brief'):
        import pick_check
        pick_check.draft_base(U, s)
    if a[0] == 'check':
        P = [t for t, _ in move_problems(U, s)] + [f'[{i}] {t}' for i, t in problems(U, s)]
        S0, S1 = base(U, s)[0], _j(os.path.join(_rd(U, s), 'supervisor.json'))
        if S0:
            import source_trace
            T, asks = source_trace.first_batch(U, s, S0, S1); P += T + [asks] * bool(asks)
        P += others(U, s, S0, S1, write=False)[1]
        V = save_first(U, s)
        print('\n'.join('- ' + t for t in P) or f'{s} {U}: every changed input is read, and what the readers found is mended' + ('' if V or finished(U, s) else '. Make it live. What turns up later goes in as a small fix of the live set, not before it.'))
        w = store(U, s).get('whole') or {}; K = sorted({x[3]['input'] for x in _counts(_whole_reading(w)) if x[3].get('input') and faults(store(U, s)['inputs'].get(x[3]['input']) or {}, True)}) if any(' the steps stack: ' in t for t in P) else []
        if K: print(f'Both readers found something on {", ".join(K)}. Where it is one fault at two sizes, say so before the fixes go in, so it is fixed once: {ENV}python3 {HERE}/step_check.py same {U} {s} INPUT "first words of the finding under the steps stack" "first words of the fault of the input"')
        if N := unread_since(U, s): print('Changed after the readers, read by nobody; tell Kilian in one line what and why: ' + ', '.join(N))
        if V: print('THE SAVE WOULD REFUSE THIS BUILD. Mend it before the model goes live:\n- ' + '\n- '.join(V))
        return 1 if P or V else 0
    if a[0] == 'brief':
        if round_done(U, s): print(f'{s} {U}: ' + OVER); return 1
        P = move_problems(U, s); out = _first(U, s)[0] if not P and '--again' not in a else []
        if out: print('No new reading yet.' + ''.join('\n- ' + t for t in out)); return 1
        if P: print('First give each of these its cause or rebuild it (no reader is asked before):\n- ' + '\n- '.join(t for t, _ in P)); return 1
        import source_trace
        S0 = base(U, s)[0]; S1 = _j(os.path.join(_rd(U, s), 'supervisor.json'))
        if P := pick_problems(U, s, S0, S1): print('First settle his older picks, so that no reader is asked about a figure that goes back:\n- ' + '\n- '.join(t for _, t in P)); return 1
        T, asks = source_trace.first_batch(U, s, S0, S1) if S0 else ([], None)
        if T: print('First trace each figure of a new source to every driver it bears on (source_trace.py, RULES 7), so its reasons are read in this round:\n- ' + '\n- '.join(T)); return 1
        bad, more = others(U, s, S0, S1)
        if bad: print('First mend these; every reader starts in one batch, once:\n- ' + '\n- '.join(bad)); return 1
        ks, M = brief(U, s, plan=True); H = both(U, s, S0, S1); P = store(U, s); G = groups(ks, S1, H.gone, {k: ' '.join(e[1]) for k in ks if k not in H.gone and (e := _earlier(P, k, S1, H))}) or ([[]] if M else [])
        for i, g in enumerate(G, 1):
            f = f'steps_read_{i}.json'; p = brief(U, s, g or None, S0, S1, out=f, mv=M if i == 1 else {}) if g or M else None
            print(f'{p}\nStart one fresh agent with exactly: "Read {p} with the Read tool in full and carry it out exactly; it is your whole task." Then: {ENV}python3 {HERE}/step_check.py record {U} {s} {_rd(U, s)}/gate/{f}')
        W = whole_due(U, s, S0, S1)
        if W: print(f'{W}\nStart one more fresh agent beside them with exactly: "Read {W} with the Read tool in full and carry it out exactly; it is your whole task." Then: {ENV}python3 {HERE}/step_check.py record {U} {s} {_rd(U, s)}/gate/whole_read.json')
        for p, how in more: print(f'{p}\nStart one more fresh agent beside them with exactly: "Read {p} with the Read tool in full and carry it out exactly; it is your whole task." Then: {how}')
        if asks: print('Beside them, the reasons for the new sources: ' + asks)
        if (n := len(G) + bool(W) + bool(asks) + len(more)) > 1: print(f'{n} briefs: start their agents in one message. This is the only round: when all have answered, fix everything they found in one build, run check, go live.')
        if not n: print(f'{s} {U}: nothing to read')
        if V := save_first(U, s): print('While they read, mend what the save would refuse (no figure changes):\n- ' + '\n- '.join(V))
        return 0
    if a[0] == 'whole' and round_done(U, s): print(f'{s} {U}: ' + OVER); return 1
    if a[0] == 'whole':
        p = whole_brief(U, s); print(f'{p}\nStart one fresh agent with exactly: "Read {p} with the Read tool in full and carry it out exactly; it is your whole task." Then: {ENV}python3 {HERE}/step_check.py record {U} {s} {_rd(U, s)}/gate/whole_read.json' if p else f'{s} {U}: fewer than two changed inputs hold a step'); return 0
    if a[0] == 'report':
        p = report_brief(U, s); print(f'{p}\nStart one fresh agent with exactly: "Read {p} with the Read tool in full and carry it out exactly; it is your whole task." Then: {ENV}python3 {HERE}/step_check.py record {U} {s} {_rd(U, s)}/gate/report_read.json' if p else f'{s} {U}: no new company report, or nothing left as it was'); return 0
    if a[0] == 'remember':
        import pick_check, source_trace
        print('kept the figures read of: ' + (', '.join(remember(U, s, *a[3:4]) + (pick_check.remember(U, s) + source_trace.remember(U, s) if not a[3:] else [])) or 'nothing: no copy holds exactly the figures read')); return 0
    if a[0] == 'record':
        L_, E = record(U, s, a[3], save='--try' not in a); print('\n'.join(['NOT RECORDED:'] + E if E else ['OK'] if '--try' in a else L_)); return 1 if E else 0
    E = same(U, s, *a[3:6]) if len(a) == 6 else __doc__; print(E or 'Taken as one fault.'); return 1 if E else 0  # source: the words of the command


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
