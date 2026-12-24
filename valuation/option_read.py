"""An independent reader judges whether each new option can be true, before it gets a research target (12m) (RULES 51 i; Kilian 2026-12-22,
Intel's foundry card: "HOW MANY TIMES DO I NEED TO TELL YOU TO EVALUATE THE VALIDITY OF OPTIONS BEFORE YOU PRESENT THEM TO ME OR EVEN
WRITE THEM"), and whether it is a good view: plausible, and built from what drives the line (RULES 4, 51 i). Designs:
adhoc/option_valid_1222/DESIGN.md, adhoc/option_defend_1223/DESIGN.md (RULES 66).

Whether an option can be true is a judgment on evidence, so no figure here decides it: code writes the brief, keeps the answer beside the
option and refuses what was not read or fails. judgment_check.py calls this; the reader is a fresh agent that did not write the options.

  brief(D, s, d, names)  gate/brief_options.md: each option that still needs a reading, as built, without the case made for it
  record(D, s, file)     the reader's answer onto the options: a failed one moves to rejected_alternatives with the reader's reason, a rejected
                         one that now holds moves back
  state(d, a)            'holds' | 'fails' | 'disputed' (two readings on the same facts differ, settle_brief) | 'unread' | 'changed' (another build, figure, reported quarter or guide than the one read)
  problems(d, it, a)     why the option cannot be on a card, [] when it can
  grade(d, a)            whether the reader finds it a good view or a weak one, and why; None when not said as things stand
  gap(d, it), more(d, it) what the reader says makes the gap between the good ones; what a good one would be built from, and whether anything is left to build
  choice_problems(...)   why a card is no choice for Kilian: a weak option, fewer than two good ones with more to build, a gap that comes from how they were built
  told(d)                what the message to him says of weak booked figures
  waiting(d)             the calls where nothing further can be built today, each with the new evidence that reopens it (waiting_brief: for an update's modeler)
  set_problems(...)      for judgment_check.check: a rejection on a reading that no longer stands, an item booked with a good view left out
  closable(D, s, d, i)   why the thread may not close re-check hit i itself as the only option left (RULES 49; pick_check.py close --basis only)
  withdraw(D, s, n)      closes a card whose options failed, never as Kilian's decision
Tests: test_option_read.py"""
import copy, hashlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
GUIDE = ('metric', 'fy', 'guide_low', 'guide_high', 'guide_basis', 'guide_as_of')  # the company's own guidance; not consensus, which moves daily
WITHDRAWN = 'withdrawn by the session: options failed'
KINDS = ('alternatives', 'rejected_alternatives')
GROUNDS = """they contradict something
  reported, contracted, guided for a period nearly closed, or physically limited; a premise the figures rest on (a contract, a date, a quoted figure)
  is false or not in the source it cites; they do not add up with the model's own figures; they need a pace beyond anything this or comparable
  companies reported and no cause in evidence gives it; or a multiple is on different earnings than those it is put on."""  # one standard for the reader and for the test of a dispute
ASK = """You are an independent reader. Someone else wrote these options for {s}'s valuation model; you decide whether each one can be true. You are
given how each is built, not the case made for it, and you must not look for that case (no file under valuation/cases, no decision card, no thread).
Open the sources yourself: the saved copies under runs/{D}/{s}/sources/, the links below, SEC filings (python3 {here}/edgar_filings.py, secfacts.py)
and web search. Use sources the option does not cite as well. A page that will not open: python3 {here}/source_ladder.py exhaust URL.

For EACH option:
- needs: what must be true in the business for these figures (volume, price, cost, capacity, customers, timing), in numbers you work out yourself; show the arithmetic.
- for / against: the evidence that it happens and the evidence that it does not, each with its source and the figure or exact words. Reported
  results over enough periods to show their usual spread, capacity, contracts, orders, cost actions, prices, what comparable companies did.
  A target date or a quoted aim shows intent, not that it can be reached: say what would get it there, and whether the same aim was given and missed before.
  A search that found nothing is stated as that.
- basis, only for a multiple: the earnings definition, one-off items and period of every figure the multiple is made from, read from the filing or
  data source, against the earnings the model puts it on. Different earnings on the two sides is a failure whatever the size.
- uses: every figure of the model your arithmetic rests on, a sum, ratio or other derived figure included: what it is, the level this option needs,
  the level the model holds (for an input the option moves, the level the option gives it), and inputs, the names from "The model's own figures" below it is computed from, exactly as written there. At least one. gap: "none" when the two levels agree; when they
  differ, either the input had to move with the option (say so, and list it under tied_wrong) or why the difference does not matter.
- tied_wrong: an input that is right beside the model as it stands and would be wrong beside this option, so it had to move with it: its name from
  the list, the level it would need, and why; [] when none. An input the option moves itself belongs here
  only for quarters it leaves as the model has them: name those under quarters. A level the option sets is one of its figures: a fact against it goes
  under ruled_out, else it is a doubt. An input that is wrong with or without the option goes under model_wrong instead.
- verdict: "fails" only when a fact or a sum rules the figures out. Name each under ruled_out, with its source and figures: {grounds} Otherwise "holds": less likely than another path, resting on
  judgment or on management's word, or drawn from one period is a doubt, not a failure. Put each doubt under doubts ([] when none). Going beyond
  anything done before is no failure when a cause in evidence gets it there. How far or which way it moves the figures is never the reason.
  why: what decides it, in one to three plain sentences. Judge each option alone: several may hold, or none.
- view, for one that holds: "good" or "weak". Good is a view of how the business plays out that a careful forecaster could put to an investor and defend. That it could be true is no answer. All six must hold:
  1. cause: what happens in the business or the market to make these figures, and does it agree with what the company's own filings say moved the line? Look it up.
  2. build: are the figures that move profit built from what drives the line (volume, price, unit cost, how full capacity is, yield, customers, contracts, spending already made)? A slope, a flat line or an even line to a date is a shape,
     and so is a figure that exists only because a source or method was switched. A rate or share carried on from the past is a shape too, unless it held over several years or many quarters, the filings say what produced it, and that cause goes on in the
     periods forecast. One the forecast sets from a cause (a contract, a law, capacity, mix, a comparable) is judged on the evidence for that cause and for it being at work in those periods. A forecast of ours set to the analysts' average, or copied from
     one outside forecast (a broker, a market researcher) or from its growth rate carried onto the company, is not a view of our own and fails: it may be a comparison or one sourced input of a build, never the driver's own forecast. Still fine: company guidance
     where the project's rules allow it, a pick of his already booked, consensus earnings in the growth adjustment of an exit P/E, peers' multiples, and scoring EPS against consensus. For a multiple: is it built from what the business is worth on that measure (growth, margin, risk, comparable companies), with the same earnings definition on both sides?
  3. support: does each of those figures have a source, or is it labelled as an estimate with its basis shown (what it starts from and what moves it, with evidence for the direction; the exact size may be judgment)? "Published" is not enough by itself, and evidence outweighed by the evidence against it does not count.
  4. plausible: what has to happen, step by step and by when, and has this company or a comparable one done that at that pace, how often? If not, which cause in evidence gets it there? How likely is it beside the other options and the figures booked now?
     "Nothing rules it out" and "pick if you believe it" fail, and so does a middle picked between two other options with no cause or build of its own, or an option that is remote next to the others. Being only less likely is no fault, and neither is being an estimate.
  5. critic: what would an analyst who covers the name say is wrong with it, and does the evidence shown answer that? An older statement does not answer newer evidence that points the other way, nor a total over years a gap in one of them.
  6. linked: did the inputs that move with it move? The investor's own picks on other inputs, listed under Given, are taken as they are.
  "weak": one of the six has no answer that holds for what carries the option: the figures that make its result differ from the other options and from what the model holds now. A fault elsewhere, or one whose repair would leave the option's result and its story as they are,
  is a doubt: write it under doubts and leave the view as it is. Every forecast has an estimate in it that an analyst could argue with; that is a doubt too, unless evidence you can name contradicts it. All may be weak, several may be good.
  view_why: which of the six fails, or what carries it, with the figure and the evidence that decide it, in one or two plain sentences.
  Keeping what the model holds now is an option like the others. What the investor chose earlier for this item itself gets no credit for that.
  A doubt about one of his picks on other inputs goes under model_wrong.
Per item, booked: the model's booked figures for the inputs its options set ("model now", built as shown), judged the same way: {{"view", "why"}}.
Per item, gap, when two or more options are good (those already listed and judged, and the booked figures, count): cause: what makes their results differ, in the figures; open: true when it is a real open question about the business that the evidence leaves open, or a choice of method or basis that is itself what
the item asks, each applied consistently; false when nobody meant to ask it (a tied input held fixed in one, mixed periods or earnings definitions, a shared input treated differently, a fault in the model); why: one or two plain sentences. Else null.
Per item, next, when fewer than two options are good: build: what a good view of this item would be built from: the drivers of the line and the data for each that can be had (filings, calls, prices, capacity, comparable companies), without saying where it comes out. none: "" unless an option
listed is already built from those data as far as they go and nothing further can be built; then say which one that is and which data are missing. reopens: "" while none is empty; else the new evidence that would let a good one be built: which filing, figure, event or date, from whom, and when it is due if known. More detail that would not change the result is no reason to ask for another build. That the listed ones are beyond repair is not "nothing further". Else null.
Per item, missing: another view that is not listed and that you would call good on all six, as {{"build", "cause", "source"}}, where cause is what in evidence would produce it, with its figures as far as the evidence takes you.
[] when none: one that merely can be true, or that you only know how to build, is not named (the second goes under next).
Per item, model_wrong: an input the model holds that is wrong whichever option is taken, as {{"input", "why", "source"}}; it refuses no option. [] when none.
Per statement listed under an item, if any: the model as it stands now books the figures shown; open the source of the statement and rule on it.
"stands": with these exact words in front of them a careful forecaster still holds the booked figures. "moves": the words support another path; say
which under path, and put it under missing. weighed: the reported results you weighed the words against, each with its source; at least one an SEC filing.

Write JSON to runs/{D}/{s}/gate/option_read.json (folder {root}) and change nothing else:
{{"brief": "BRIEF_ID", "options": [{{"option": KEY (the whole heading after "Option "), "needs": "...", "for": [{{"what", "source"}}], "against": [{{"what", "source"}}], "basis": "...", "uses": [{{"figure", "needs", "model", "inputs": [NAME], "gap"}}], "tied_wrong": [{{"input", "needs", "why", "quarters": [LABEL] (only for an input the option moves)}}], "verdict": "holds|fails", "ruled_out": [{{"claim", "source"}}], "doubts": ["..."], "why": "...", "view": "good|weak", "view_why": "..."}}], "booked": {{ITEM: {{"view": "good|weak", "why": "..."}}}}, "gap": {{ITEM: null or {{"cause": "...", "open": true|false, "why": "..."}}}}, "next": {{ITEM: null or {{"build": "...", "none": "...", "reopens": "..."}}}}, "missing": {{ITEM: [{{"build", "cause", "source"}}]}}, "suggested": {{"S1": "missing, or the KEY of the option that is this build, or the fact that rules it out"}} (one per suggestion above, {{}} when none), "model_wrong": {{ITEM: []}}, "statements": [{{"id": ID, "ruling": "stands|moves", "path": "", "why": "...", "weighed": [{{"what", "source"}}]}}]}}
"""

TRY = """
Then run python3 {here}/judgment_check.py read {D} {s} {runs}/{D}/{s}/gate/option_read.json --try (it records nothing) and correct your file until it prints OK.
A refusal is about form or a sentence, never a reason to change a verdict.
"""

SETTLE = """You test claims about figures in {s}'s valuation model. For each option below you get how it is built, its figures, one or more claims, the figures
each claim's arithmetic rests on, and evidence that was collected on it. Look for no file under valuation/cases, no decision card and no thread,
and do not open the model's own files (supervisor.json, gate/): what you need from them is below. Open the
sources yourself (saved copies under runs/{D}/{s}/sources/, the links, SEC filings through python3 {here}/edgar_filings.py and secfacts.py, web
search; a page that will not open: python3 {here}/source_ladder.py exhaust URL) and redo the sums.

For EACH claim:
- correct: is the fact or the sum right?
- rules_out: does it establish one of these against the option's figures, given everything listed and whatever else you find: {grounds}
  A correct claim that is none of these (a reason to prefer another path, say) does not. One that is does not when something lifts it (a cause, a contract, capacity, another line that covers the gap; for a false premise or a mismatched
  multiple only the real premise or match itself), or when its sum rests on an assumption that is judgment and that reported results do not bound. A claim worded as a
  question on an input the option leaves alone rules out when the option can only be true with that input at another level (correct: is what is said for that right).
- lifted_by: what lifts a claim that would otherwise rule out, with the source, or the assumption that is judgment; else "". why: one to three plain sentences. weighed: what you weighed, each with its source.

Write JSON to runs/{D}/{s}/gate/option_settle.json (folder {root}) and change nothing else:
{{"brief": "BRIEF_ID", "claims": [{{"id": ID, "correct": true|false, "rules_out": true|false, "lifted_by": "", "why": "...", "weighed": [{{"what", "source"}}]}}]}}
"""


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _items(d): return [it for it in d.get('judgment_alternatives') or [] if isinstance(it, dict) and it.get('item')]
def _alts(it, kinds=KINDS): return [a for k in kinds for a in it.get(k) or [] if isinstance(a, dict)]


TEXT = re.compile(r'\.(?:quarter_)?derivation$')  # a row's own description: the forecast check reads it, the engine does not (scoped_finish._patches)


def _numbers(a): return [p for p in a.get('patch') or [] if not TEXT.search(str(p.get('path')))]


def _figures(a):
    """The figures as the writer typed them: a multiple before the growth factor (`growth.pre`) and the nightly re-mark (`struck_value`) code puts on it."""
    typed = lambda p: (p.get('growth') or {}).get('pre', p.get('struck_value', p.get('value')))
    return [[p.get('path'), typed(p), p.get('scale'), p.get('add')] for p in _numbers(a)]


def key(d, a):
    """What the reader judged: the construction and the figures as the option typed them, on the name's reported quarters and guidance as they
    stood. What code does to a multiple afterwards (_figures) leaves a reading standing."""
    return _sha([' '.join(str(a.get('build') or '').split()), _figures(a), _known(d)])


def _sha(x): return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()[:16]


def _known(d):
    RI = d['model']['reconciled_inputs']; q = RI.get('quarters') or {}; n = int(q.get('actual') or 0)
    g = [[x.get(k) for k in GUIDE] for x in RI.get('guidance_check') or [] if isinstance(x, dict)]
    return [(q.get('labels') or [])[:n], [[x.get('id'), (x.get('quarters') or [])[:n]] for x in RI.get('drivers') or []], g]


def _typed(d, a):
    """{input the option's patch writes: the places in its series it writes, whatever the operation (typed, scaled, added)}; empty for a single figure."""
    import linked_inputs as L, pick_write
    out = {}; I = L.inputs(d)
    for p in _numbers(a):
        n = L.of_path(d, str(p.get('path'))); s = I.get(n); w = [x[-1] for x in pick_write.writes(L._ri(d), str(p.get('path'))) if x]
        out.setdefault(n, set()).update([i for i in w if isinstance(i, int)] or range(len(s)) if isinstance(s, list) else ())
    return out


def _held(d, a, names):
    """{input: the level the model holds} for the inputs a reading rests on, a multiple or adjustment before what code puts on it nightly. Of an input the option types, only the quarters it leaves to the model."""
    import linked_inputs as L
    I = L.inputs(d); own = _typed(d, a); RI = L._ri(d)
    N = {f"{L.MULT}{h.get('metric')}#{i}": h for i, h in enumerate(L._dicts(RI.get('horizon_multiples')))} | {f"adjustment {h.get('name') or i}": h for i, h in enumerate(L._dicts(RI.get('adjustments')))}
    rest = lambda n: [None if i in own[n] else x for i, x in enumerate(I[n])] if own.get(n) and isinstance(I.get(n), list) else copy.deepcopy(I.get(n))
    return {n: _unmarked(RI, N[n], 'value', I[n]) if n in N else rest(n) for n in sorted(set(names)) if n != L.GROWTH and (n not in own or own[n])}


def _moved_since(d, a, B, names):
    """Inputs a judgment rests on that no longer stand as its brief printed them."""
    H = B.get('held', {}); own = _typed(d, a)
    was = lambda n, v: [None if i in own[n] else x for i, x in enumerate(H[n])] if own.get(n) and isinstance(H.get(n), list) else H.get(n, v)
    return [n for n, v in _held(d, a, names).items() if json.dumps(v) != json.dumps(was(n, v))]


def _name_on(d, n):
    """The listed input an answer means: as written, or by its id where only one input has it."""
    import linked_inputs as L
    I = L.inputs(d); n = str(n or '').strip()
    return n if n in I else next(iter(m), None) if len(m := [k for k in I if k.partition(' ')[2] == n]) == 1 else None


def _at(d, a):
    """The figures booked where the option types its own."""
    import alt_base
    return {p['path']: alt_base._get(d['model']['reconciled_inputs'], p['path']) for p in a.get('patch') or [] if isinstance(p.get('value'), list)}


def _copied(d, a):
    """_at as read, without the quarters the build text states: a stated level equal to the booked figure is no copy of it."""
    import alt_base
    B = _at(d, a); lab = (d['model']['reconciled_inputs'].get('quarters') or {}).get('labels') or []
    return {p['path']: [None if i in alt_base.levels(a, p, lab) else b for i, b in enumerate(B[p['path']])] for p in a['patch'] if isinstance(B.get(p.get('path')), list)}


def _binds(d, a, r, build=True):
    """Reading r still speaks for option a: the same typed figures, reported quarters, guides and model inputs it rests on (and, with build, wording).
    A booked figure that moves takes an option's copies of it along (alt_base.follow): the same option. A typed figure code rescaled with it is another."""
    if not r.get('patch') or not isinstance(r.get('rests'), dict): return False  # read before a reading kept what it rests on
    b = dict(a, patch=r['patch'])
    if r.get('facts') != _sha([_figures(b), _known(d)]) or build and r.get('of') != key(d, b) or _held(d, a, r['rests']) != r['rests']: return False
    was, now, then, cur = _figures(dict(patch=r['patch'])), _figures(a), r.get('booked') or {}, _at(d, a)
    copies = lambda x, y: x[0] == y[0] and x[2:] == y[2:] and all(isinstance(v, list) for v in (x[1], y[1], then.get(x[0]), cur.get(x[0]))) and len(x[1]) == len(y[1]) == len(then[x[0]]) == len(cur[x[0]]) \
        and all(u == v or u == b and v == c for u, v, b, c in zip(x[1], y[1], then[x[0]], cur[x[0]]))
    return len(was) == len(now) and all(x == y or copies(x, y) for x, y in zip(was, now))


def _split(d, a):
    """The readings of this option that rest on the same facts, when they do not agree: a dispute; else []."""
    R = [r for r in [a.get('reading') or {}] + (a.get('read_before') or []) if not r.get('settled') and _binds(d, a, r, build=False)]
    return R if len({r['verdict'] for r in R}) > 1 else []


def _open_claims(d, a):
    """[(claim, the reading that makes it)] of a dispute nobody has tested on the option as it reads now."""
    T = [c for c in a.get('settled_claims') or [] if _binds(d, a, c)]; done = {c['id'] for c in T}
    if any(c['rules_out'] for c in T): return []  # one tested fact against it is enough
    return list({c['id']: (c, r) for r in _split(d, a) for c in r.get('claims') or [] if c['id'] not in done}.values())


def state(d, a):
    r = a.get('reading')
    if not isinstance(r, dict): return 'unread'
    if not _binds(d, a, r): return 'changed'
    return r['verdict'] if r.get('settled') or not _split(d, a) else 'disputed'


def problems(d, it, a):
    r = a.get('reading') or {}
    P = {'unread': ['no independent reader has judged whether it can be true'], 'changed': ['its build, its figures, the reported quarters, the guidance or a model input it rests on changed after it was read (or it was read before readings kept what they rest on)'],
         'disputed': ['two readers disagree on whether it can be true: judgment_check.py settle first'],
         'fails': [f"it cannot be true: {r.get('why')}"]}.get(state(d, a), [])
    return P + [f'the reader names a good view that is not listed: {m.get("build") if isinstance(m, dict) else m}. Build and list it, or write what speaks against it as `against` on its entry in the item\'s reader_missing and have the item read again' for m in _missing(it)]


def _missing(it):
    """The good views a reader names that are not listed. The thread can't dismiss one: what it writes against it (`against`) goes to the next reader, and it
    goes when that one does not name it again (brief, put). One named before readers judged views was only said to be possible: in nobody's way."""
    return list(it.get('reader_missing') or []) if (it.get('booked_reading') or {}).get('view') else []


def _fixed(d, paths):
    """What the set books at these places, without what code or a report writes there: what a grade was given against."""
    return _own(d, dict(alternatives=[dict(patch=[dict(path=p) for p in paths])]))


def grade(d, a):
    """Whether the reader finds this option a good view or a weak one; None when it has not said so on the option, the facts and the booked figures as they stand."""
    r = a.get('reading') or {}
    if state(d, a) != 'holds' or not r.get('view') or r.get('beside') != _fixed(d, [p['path'] for p in _numbers(a)]): return None
    return {k: r.get(k) for k in ('view', 'view_why')}


def booked_grade(d, it):
    """The same for the figures the item books; None when not judged as they stand."""
    r = it.get('booked_reading') or {}
    return r if r.get('view') and r['known'] == _sha(_known(d)) and r['at'] == _fixed(d, r['at']) else None


def _listed(it): return [a for a in it.get('alternatives') or [] if isinstance(a, dict) and a.get('patch')]


def _marks(d, it):
    """The item as an answer about the whole of it was given: its options, the facts and the booked figures."""
    return dict(paths={str(a.get('aid')): key(d, a) for a in _listed(it)}, known=_sha(_known(d)), at=_fixed(d, _paths(it)))


def _kept(d, it, a):
    """This option's figures are the booked ones. One written on a quarter reported since can't be put on the model, so they are not."""
    try: return _applied(d, it, a)
    except ValueError: return False


def good(d, it):
    """The item's good options whose figures are not the booked ones."""
    return [a for a in _listed(it) if (grade(d, a) or {}).get('view') == 'good' and not _kept(d, it, a)]


def _whole(d, it, k):
    """The reader's answer about the whole item, `gap` or `next`, while the item is as it was then."""
    x = it.get(k)
    return x if isinstance(x, dict) and x.get('of') == _marks(d, it) else None


def gap(d, it): return _whole(d, it, 'gap')
def more(d, it): return _whole(d, it, 'next')


def build_next(D, s, d, it):
    """What a good option of this item would be built from, or how to have that said; '' when the reader says nothing further can be built."""
    x = more(d, it)
    if x is None: return f"no reader has said, on the options as they stand, what a good one would be built from: judgment_check.py brief {D} {s} {json.dumps(str(it['item']))}"
    return '' if str(x.get('none') or '').strip() else f"build one from this, then have it read: {x['build']}"


def paths(d, it, c):
    """(paths, booked): the card's linked options [(label, option)] whose figures are not the booked ones, and those whose are."""
    A = {a.get('aid'): a for a in _alts(it)}; L = [(o, A[o['alt']]) for o in c.get('options') or [] if isinstance(o, dict) and (A.get(o.get('alt')) or {}).get('patch')]
    b = [o.get('booked') is True or _applied(d, it, a) for o, a in L]
    return [(str(o.get('label')), a) for (o, a), x in zip(L, b) if not x], [(str(o.get('label')), a) for (o, a), x in zip(L, b) if x]


def recommended(c):
    """The label of the option the card recommends."""
    r = ' '.join(str(c.get('recommendation') or '').split()).lower(); L = [str(o.get('label')) for o in c.get('options') or [] if isinstance(o, dict)]
    return max((l for l in L if r.startswith(' '.join(l.split()).lower())), key=len, default=None)


def choice_problems(D, s, d, it, c):
    """Why this card is no choice for Kilian (RULES 51 i): a big call is his, between good options, one of them recommended."""
    P, B = paths(d, it, c); no = [l for l, a in P + B if state(d, a) == 'holds' and not grade(d, a)]
    if no: return [f"{', '.join(no)}: no reader has said whether it is a good view on the figures as they stand (judgment_check.py brief {D} {s})"]
    if not P: return []
    V = [f"{l}: no option: it is weak ({g['view_why']})" for l, g in ((l, grade(d, a)) for l, a in P) if g and g['view'] == 'weak']
    kept = [l for l, a in B] + [str(o.get('label')) for o in c['options'] if isinstance(o, dict) and o.get('booked') is True and not o.get('alt')]
    b = next((dict(view=g['view'], why=g['view_why']) for g in (grade(d, a) for l, a in B) if g), None) or booked_grade(d, it) if kept else None
    if kept and b and b['view'] == 'weak' and recommended(c) in kept: V.append(f"it recommends keeping the booked figures, which the reader finds weak ({b['why']})")
    n = sum((grade(d, a) or {}).get('view') == 'good' for _, a in P) + bool(b and b['view'] == 'good')
    if n < 2:
        w = build_next(D, s, d, it)
        if w: V.append(f"a choice takes two good options, and this has {n or 'none'}: {w}")
    else:
        g = gap(d, it)
        if g is None: V.append(f"no reader has said what makes the gap between these options as they stand (judgment_check.py brief {D} {s} {json.dumps(str(it['item']))})")
        elif g['open'] is not True: V.append(f"the gap between the options comes from how they were built, not from an open question ({g['cause']}: {g['why']}): build them on the same basis first")
    return V


def no_good(d, it):
    """The item's options over the big-call line when every one of them is weak and it has fewer than two good views, the booked figures counted; else []."""
    import judgment_check as JC
    big = [a for a in _listed(it) if isinstance(a.get('fv_effect_pct'), (int, float)) and abs(a['fv_effect_pct']) > JC.CARD_PCT and not _kept(d, it, a)]
    if not all((grade(d, a) or {}).get('view') == 'weak' for a in big): return []
    return big if len(good(d, it)) + ((booked_grade(d, it) or {}).get('view') == 'good') < 2 else []


def answered(d, a, c):
    """Kilian answered card c with this option on it as it still stands: an independent reading from before his answer has the same build, figures and facts."""
    import judgment_check as JC
    if JC.card_state(c) != 'decided' or not any(isinstance(o, dict) and o.get('alt') == a.get('aid') for o in c.get('options') or []): return False
    t = str((c.get('decided') if isinstance(c.get('decided'), dict) else JC.card_answer(c) or {}).get('utc') or '')
    return any(r.get('of') == key(d, a) and str(r.get('utc') or '~') <= t for r in [a.get('reading') or {}] + (a.get('read_before') or []))


def told(d):
    """What the message to Kilian says of the readings (judgment_check.statement): which booked figures are weak and why, never a call still being built (he turned that down, 2026-12-23)."""
    return [f"{it['item']}: the booked figures are weak: {str(b['why']).strip().rstrip('.')}." for it in _items(d) for b in [booked_grade(d, it)] if b and b['view'] == 'weak']


def waiting(d):
    """[(item, the reader's last answer that nothing further can be built)]: what new evidence reopens each call. The stored answer, also when the
    facts or the booked figures have moved since; only a new reading replaces it."""
    return [(str(it['item']), it['next']) for it in _items(d) if isinstance(it.get('next'), dict) and str(it['next'].get('none') or '').strip()]


def waiting_brief(d):
    """The waiting calls for the modeler's brief of an update (name_update.start); '' when none."""
    L = [f"- {n}: waits for {x.get('reopens') or 'evidence the reader did not name'}. Missing so far: {x['none']} To build from it: {x['build']}\n" for n, x in waiting(d or {})]
    return ('\n\n## Model calls that wait for new evidence (option_read.py, RULES 51 i)\n\nFor each, look whether the evidence is out. If it is, build the option from it, list it under '
            'the item in judgment_alternatives and have it read; if not, leave the item as it is.\n\n' + ''.join(L)) if L else ''


def _given(d, n):
    """Kilian's answered cards on the model's other inputs, oldest first: given for a judgment, never a mark against an option."""
    import judgment_check as JC
    out_ = []
    for c in d.get('judgment_calls_for_kilian') or []:
        if not isinstance(c, dict) or str(c.get('item')) == n or JC.card_state(c) != 'decided': continue
        x = c.get('decided') if isinstance(c.get('decided'), dict) else JC.card_answer(c) or {}
        pick = x.get('option') or x.get('chose')
        if pick and str(x.get('by') or 'Kilian') == 'Kilian': out_.append(f"- {c.get('item')}: {c.get('question')} He chose: {pick}\n")
    return 'Given, his picks on other inputs, oldest first (where two are about the same thing, the later one holds):\n' + ''.join(out_) if out_ else ''


def _worded(d, it, a):
    """What the checks of an option's text say of this one."""
    import estimate_check, relative_dates, share_check
    one = dict(d, judgment_calls_for_kilian=[], judgment_alternatives=[dict(item=it['item'], alternatives=[a])])
    return [v['why'] for v in relative_dates.card_problems(one) + estimate_check.card_problems(one) + share_check.card_problems(one)]


def unready(D, s, d, names=(), cards=False):
    """What would send an option's text or figures back after it was read: the checks an option must pass anyway, run on those about to be read."""
    import scoped_finish
    T = to_read(s, d, saved(D, s), names, cards); P = []
    for it, a in T:
        P += [f"{it['item']} / {a.get('aid')}: {w}" for w in _worded(d, it, a)]
        if not any(a is x for x in it.get('alternatives') or []): continue
        b = copy.deepcopy(a); scoped_finish.would_fail(D, s, d, [b]); P += [f"{it['item']} / {a.get('aid')}: {w}" for w in b.get('would_fail') or []]
    return list(dict.fromkeys(P))


def _as_typed(it, a):
    """The option as its writer typed it: item, id, build and figures (before any nightly re-mark), without what was known at the time."""
    b = re.sub(r'\s*\[re-?based.*$', '', str(a.get('build') or ''), flags=re.I | re.S)  # code's own note, alt_base
    return (str(it.get('item')), a.get('aid'), ' '.join(b.split()), json.dumps(_figures(a), sort_keys=True))


def was_sized(old, d):
    """Options that had a target in a saved set and stand unchanged: as saved, or as code moved them with today's booked figures (alt_base.follow)."""
    import alt_base
    T = dict(model=d.get('model'), judgment_alternatives=copy.deepcopy((old or {}).get('judgment_alternatives') or [])); alt_base.follow(T)
    return {_as_typed(it, a) for S in (old or {}, T) for it in _items(S) for a in _alts(it, KINDS[:1]) if a.get('sized') and a.get('aid')}


def _carded(d):
    import judgment_check as JC
    return {(str(c.get('item')), o.get('alt')) for c in d.get('judgment_calls_for_kilian') or [] if isinstance(c, dict) and JC._card_open(c) for o in c.get('options') or [] if isinstance(o, dict) and o.get('alt')}


def to_read(s, d, old, names=(), cards=False):
    """[(item, option)] that need a reading now: new ones, those whose reading no longer stands, every option of the items
    named, and with `cards` those on an open card, sized before or not. A sizing leaves the last ones alone (the nightly re-size of a live round
    goes on); their card stays unwritten until they are read (problems)."""
    import judgment_check as JC
    minor, card = JC.minor_drivers(s), _carded(d) if cards else set(); seen = set().union(*(was_sized(o, d) for o in old)); out = []
    for it in _items(d):
        n = str(it['item']); JC._aids(it)
        if n in minor and n not in names: continue
        again = any(isinstance(m, dict) and str(m.get('against') or '').strip() for m in _missing(it))  # the thread wrote something against a view a reader named: the next reader decides
        for kind in KINDS:
            for a in it.get(kind) or []:
                if not isinstance(a, dict) or not a.get('patch'): continue
                k = (n, a.get('aid')); st = state(d, a)
                if kind == KINDS[1]: need = isinstance(a.get('reading'), dict) and (st == 'changed' or n in names)
                else: need = n in names or again or st == 'changed' or st == 'unread' and (_as_typed(it, a) not in seen or k in card) or k in card and st == 'holds' and not grade(d, a)
                if need: out.append((it, a))
    return out


def saved(D, s):
    """The sets whose options were valued before this rule or this edit: the round's saved copy and its base round."""
    import linked_inputs as L
    b = (_j(os.path.join(RUNS, D, s, 'update.json')) or {}).get('base'); out = []
    for r in [D] + [b] * bool(b):
        try: out.append(json.loads(L._git('show', f'HEAD:./runs/{r}/{s}/supervisor.json')))
        except Exception: continue  # not saved yet: nothing of it was sized before
    return out


def statements(D, s, d):
    """{item: [open re-check hit]}: what a source says against the figures booked now, for the reader to rule on (pick_check.py)."""
    import pick_check as PC
    got = (_j(os.path.join(RUNS, D, s, 'gate', 'pick_check.json')) or {}).get('rows') or {}; names = {str(it['item']) for it in _items(d)}; out = {}
    for i, m in PC.problems(D, s):
        row = (i.split('|') + [''])[1]; n = row.partition(' ')[2]
        if i.startswith('pick-recheck-missing|') or n not in names: continue
        g = got.get(row) if i.startswith('pick-recheck-failed|') else None
        out.setdefault(n, []).append(dict(id=i, words=(g or {}).get('statement') or m, source=(g or {}).get('source') or '', period=(g or {}).get('period') or ''))
    return out


def _show(v, labels, a=0):
    if isinstance(v, list) and all(isinstance(x, (int, float)) for x in v):
        lab = labels[a:a + len(v)] if len(labels) >= a + len(v) else [str(i + a) for i in range(len(v))]
        return ', '.join(f'{l}: {x:g}' for l, x in zip(lab, v))
    return json.dumps(v)


def _name(d, k):
    """The input's label and unit; never the text that argues for it."""
    import linked_inputs as L
    kind, _, n = k.partition(' '); x = next((x for x in L._ri(d).get('drivers') or [] if kind == 'driver' and str(x.get('id')) == n), None)
    return k + (f" ({x.get('label')}, {x.get('unit')})" if x else '')


def _pair(old, new, labels, na):
    """What an input shows now and in the option: the reported quarters, then the rest."""
    if isinstance(new, list) and isinstance(old, list): return f"reported {_show(new[:na], labels) or 'none'}\n  model now {_show(old[na:], labels, na)}\n  this option {_show(new[na:], labels, na)}"
    return f"model now {'not there' if old is None else _show(old, labels)}\n  this option {_show(new, labels)}"


def _leg(d, a):
    """The model's own fields for a multiple the option types: what it is put on."""
    import judgment_check as JC, multiple_remark as MR
    RI = d['model']['reconciled_inputs']; out = []
    for p in a.get('patch') or []:
        pk = MR._parent(str(p.get('path')))
        try: n = MR._node(RI, pk[0]) if pk else None
        except Exception: n = None
        if isinstance(n, dict) and ('metric' in n or pk[1] == 'multiple'):
            out.append(', '.join(f'{k}: {json.dumps(n[k])}' for k in ('name', 'metric', 'basis', 'ebitda', 'levered', 'ex_segments') if n.get(k) is not None))
    return list(dict.fromkeys(out))


def _built(d, it):
    """[(input, the model's own words on how it is built)] for every input the item's options set: a driver, a constant, a multiple, an adjustment."""
    import multiple_remark as MR
    RI = d['model']['reconciled_inputs']; q = (RI.get('driver_build') or {}).get('quarters') or {}; cn = q.get('constants_note'); out = {}
    rows = lambda *w: [str(x.get('derivation')) for x in RI.get('inputs_detail') or [] if isinstance(x, dict) and x.get('derivation')
                       and any(re.search(r'(?<![\w/])' + re.escape(str(v)) + r'(?![\w/])', str(x.get('input')), re.I) for v in w if v)]
    for p in _paths(it):
        m = re.search(r'drivers\[id=([^\]]+)\]', p); c = re.search(r'\.constants\.(\w+)', p)
        if m: n = m[1]; T = [x.get('derivation') for x in RI.get('drivers') or [] if isinstance(x, dict) and x.get('id') == n]
        elif c: n = c[1]; v = cn.get(n) if isinstance(cn, dict) else None; T = [json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v] + rows(n) + ([] if v or not isinstance(cn, str) else [cn])
        else:
            pk = MR._parent(p); x = None
            try: x = MR._node(RI, pk[0]) if pk else None
            except Exception: pass
            x = x if isinstance(x, dict) else {}; k = pk[1] if pk else p; n = str(x.get('name') or x.get('metric') or (f"{k} {x['label']}" if x.get('label') else k))
            T = [f'{f}: {x[f]}' for f in ('peer_basis', 'multiple_basis', 'derivation', 'note', 'source') if isinstance(x.get(f), str) and x[f].strip()] + rows(x.get('name'), x.get('metric'), *(() if k in ('value', 'multiple') else (k, k.replace('_', ' '))))
        out.setdefault(n, []).extend(str(v) for v in T if v)
    return [(n, ' | '.join(dict.fromkeys(T))[:3000] or 'the model has no note on it') for n, T in out.items()]


def _cited(d, ids):
    src = d.get('sources') or []
    return '\n# Sources cited\n' + ''.join(f"src {i}: {src[i - 1].get('title')} | {src[i - 1].get('url')} | {src[i - 1].get('date') or src[i - 1].get('published') or ''}\n" for i in sorted(ids) if 0 < i <= len(src))


def _model(d, I, labels): return ''.join(f"- {n}{'' if _name(d, n) == n else ': ' + _name(d, n)[len(n):].strip()}: {_show(v, labels)}\n" for n, v in I.items())


def brief(D, s, d, names=(), old=None, cards=False):
    """Writes the brief for what needs a reading; its path, or None."""
    import linked_inputs as L, pick_write
    T = to_read(s, d, saved(D, s) if old is None else old, names, cards)
    if not T: return None
    RI = L._ri(d); q = RI.get('quarters') or {}; labels = q.get('labels') or []; na = int(q.get('actual') or 0); src = d.get('sources') or []
    X = L._open(D, s, d); B = [ASK.format(grounds=GROUNDS, s=s, D=D, here=HERE, root=os.path.dirname(RUNS))]; O = {}; Q_ = {}; H = {}; cited = set(); old_ = L.inputs(d); hits = statements(D, s, d)
    for it in _items(d):
        mine = [a for i, a in T if i is it]; n = str(it['item'])
        if not mine: continue
        B.append(f'\n# Item {n}\n{_given(d, n)}')
        for w, k in zip(('listed', 'rejected'), KINDS):
            for b in it.get(k) or []:
                if not isinstance(b, dict) or any(b is a for a in mine): continue
                st = dict(holds='holds', fails='cannot be true', disputed='two readers disagree').get(state(d, b), 'not judged on the figures as they stand')
                g = grade(d, b); B.append(f"Already {w}, {st}{f', judged ' + g['view'] if g else ''}: {b.get('build')}\n")
        for m in it.get('reader_missing') or []:
          Q_[f'S{len(Q_) + 1}'] = n; no = str(m.get('against') or '').strip() if isinstance(m, dict) else ''
          B.append(f'Suggested S{len(Q_)}, not listed: {json.dumps({k: v for k, v in m.items() if k in ("build", "cause", "source")} if isinstance(m, dict) else m)}.{f" Said against it: {no}. Check that." if no else ""} Put it under missing only if you would call it good. Answer it under suggested either way.\n')
        B += [f'How the model builds {w} now: {t}\n' for w, t in _built(d, it)]
        tied = {}
        for a in mine:
            try: S1 = pick_write.sized(d, D, s, a)[0]
            except Exception: S1 = copy.deepcopy(d); import judgment_check as JC; JC.apply_patches(L._ri(S1), copy.deepcopy(a['patch']))
            ch = sum(L.moves(d, S1), []); new_ = L.inputs(S1); K = f"{n} / {a.get('aid')}"; O[K] = key(d, a)
            B.append(f"\n## Option {K}\nHow it is built: {a.get('build')}\nSources it cites: {a.get('source')}\nInputs it sets: {', '.join(n_ for n_ in _typed(d, a) if n_) or 'none of those listed below'}\n")
            B += [f'{_name(S1, k)}:\n  {_pair(old_.get(k), new_.get(k), labels, na)}\n' for k in ch] + [f'The multiple is put on: {l}\n' for l in _leg(d, a)]
            held = [k for k in dict.fromkeys(L.of_path(d, p['path']) for p in a['patch']) if k and k not in ch]
            for k in held:
                B.append(f'{_name(d, k)}, which the model already holds as this option has it: {_show(old_.get(k), labels)}\n')
            left = {b: w for b, w in X.tied(ch + held).items() if b not in ch + held}; tied |= {b: w for b, w in left.items() if b not in tied}
            B.append(f"Tied inputs it leaves alone: {', '.join(left) or 'none listed'}\n")
            cited |= {int(i) for i in re.findall(r'src\s*#?(\d+)', f"{a.get('source')} {a.get('build')}")}
        if tied: B.append('\nWhy they are tied:\n' + ''.join(f"- {b}: {'; '.join(dict.fromkeys(t for v in w.values() for _, t in v))[:300]}\n" for b, w in tied.items()))
        for h in hits.get(n) or []:
            H[h['id']] = dict(item=n, words=h['words'], source=h['source']); p = next((k for k in (f'driver {n}', f'constant {n}', n) if k in old_), n)
            B.append(f"\nStatement {h['id']}\nWords: \"{h['words']}\"\nSource: {h['source']}\nPeriod: {h['period']}\nBooked now: {_show(old_.get(p), labels)}\n")
            cited |= {int(i) for i in re.findall(r'src\s*#?(\d+)', h['source'])}
    B.append("\n# The model's own figures\n" + _model(d, old_, labels))
    B.append(_cited(d, cited)); B.append(TRY.format(s=s, D=D, here=HERE, runs=RUNS))
    text = ''.join(B); bid = hashlib.sha256(text.encode()).hexdigest()[:12]; g = os.path.join(RUNS, D, s, 'gate'); os.makedirs(g, exist_ok=True)
    p = os.path.join(g, 'brief_options.md'); open(p, 'w').write(text.replace('BRIEF_ID', bid))
    P = os.path.join(g, 'brief_options.json'); R = _j(P) or {}; R[bid] = dict(options=O, suggested=Q_, statements=H, held=_held(d, {}, L.inputs(d))); json.dump(R, open(P, 'w'), indent=1)
    return p


def _ev(v): return isinstance(v, list) and bool(v) and all(isinstance(e, dict) and str(e.get('what') or '').strip() and str(e.get('source') or '').strip() for e in v)


def _full(d, o):
    """What an answer lacks."""
    return [k for k in ('needs', 'why') if not str(o.get(k) or '').strip()] + [k for k in ('for', 'against') if not _ev(o.get(k))] + ([] if o.get('verdict') in ('holds', 'fails') else ['verdict']) + \
        ([] if isinstance(o.get('tied_wrong'), list) and all(isinstance(t, dict) and _name_on(d, t.get('input')) and _said(t, 'needs', 'why') for t in o['tied_wrong']) else ['tied_wrong (a list of {input, needs, why}, the input named as the brief lists it)']) + \
        ([] if isinstance(o.get('uses'), list) and o['uses'] and all(isinstance(u, dict) and _said(u, 'figure', 'needs', 'model', 'gap') and isinstance(u.get('inputs'), list) and u['inputs'] and all(_name_on(d, n) for n in u['inputs']) for u in o['uses'])
         else ['uses (at least one {figure, needs, model, inputs, gap}, each input named as the brief lists it)']) + \
        (['ruled_out (the fact or sum that rules it out, {claim, source})'] if o.get('verdict') == 'fails' and not o.get('tied_wrong') and not o.get('ruled_out') or not all(isinstance(c, dict) and _said(c, 'claim', 'source') for c in o.get('ruled_out') or []) else []) + \
        ([] if o.get('verdict') != 'holds' or isinstance(o.get('doubts'), list) else ['doubts ([] when none)']) + \
        ([] if o.get('verdict') != 'holds' or o.get('view') in ('good', 'weak') and _said(o, 'view_why') else ['view (good or weak) or view_why'])


def _said(x, *ks): return all(str(x.get(k) if x.get(k) is not None else '').strip() for k in ks)


def _claims(d, it, a, o):
    """What a refusal rests on, each a claim another agent can test. One on a tied input is written here from the reader's entry."""
    I = __import__('linked_inputs').inputs(d); lab = (d['model']['reconciled_inputs'].get('quarters') or {}).get('labels') or []; C = [dict(claim=c['claim'], source=c['source']) for c in o.get('ruled_out') or []] if o['verdict'] == 'fails' else []
    for t in o['tied_wrong']:
        n = _name_on(d, t['input'])
        qs = [str(q) for q in t.get('quarters') or []]
        C.append(dict(claim=f"The option {'moves ' + n + ' in other quarters and leaves it in ' + ', '.join(qs) if qs else 'leaves ' + n} at what the model holds{' there' if qs else ''}, {_show(I[n], lab)}. Can it be true with that, or only with {n} at {t['needs']}? Said for the second: {t['why']}", source='the model'))
    return [dict(c, id=_sha([str(it['item']), a.get('aid'), c['claim'], c['source']])[:8]) for c in C]


def _place(it, a, v, why):
    """Where an option goes: a failed one leaves the alternatives with its reason; one that is disputed waits there without a target."""
    kind = next(k for k in KINDS if any(x is a for x in it.get(k) or [])); to = KINDS[v == 'fails']
    if v != 'holds':
        for k in ('research_target', 'fv_effect_pct', 'sized', 'plausibility', 'outputs', 'size_error', 'would_fail', 'would_fail_of'): a.pop(k, None)
    if v == 'fails': a['rejected'] = why
    elif kind == KINDS[1]: a.pop('rejected', None)
    if to != kind: it[kind] = [x for x in it[kind] if x is not a]; it.setdefault(to, []).append(a)


def _settled(d, it, a, now):
    """Closes a dispute whose every claim has been tested: a reading that rests on the tests. Its line, or None while one is open."""
    R = _split(d, a)
    if not R or _open_claims(d, a): return None
    T = {c['id']: c for c in a.get('settled_claims') or [] if _binds(d, a, c)}; C = [T[c['id']] for r in R for c in r.get('claims') or [] if c['id'] in T]; bad = [c for c in C if c['rules_out']]
    r0 = next((r for r in R if r['verdict'] == ('fails' if bad else 'holds')), R[0])
    a.setdefault('read_before', []).append(a['reading'])
    a['reading'] = dict(copy.deepcopy(r0), settled=True, verdict='fails' if bad else 'holds', why=' '.join(dict.fromkeys(f"{c['claim'].rstrip('.')}. {c['why']}" for c in bad)) or r0['why'],
                        rests=_held(d, a, [n for r in R for n in r['rests']]), patch=copy.deepcopy(a['patch']), booked=_copied(d, a), of=key(d, a), facts=_sha([_figures(a), _known(d)]), utc=now)
    if not bad: a['reading']['doubts'] = list(dict.fromkeys((r0.get('doubts') or []) + [f"{c['claim'].rstrip('.')}. {c['why']}" for c in C if c['correct']]))
    _place(it, a, a['reading']['verdict'], a['reading']['why'])
    return f"{it['item']}: {str(a.get('build'))[:80]}: {a['reading']['verdict']}, settled. {a['reading']['why']}"


def settle_brief(D, s, d):
    """The brief that has the claims of every dispute tested; its path, or None."""
    import linked_inputs as L
    I = L.inputs(d); q = L._ri(d).get('quarters') or {}; lab = q.get('labels') or []; na = int(q.get('actual') or 0); X = [(it, a, C) for it in _items(d) for a in _alts(it) for C in [_open_claims(d, a)] if C]
    if not X: return None
    B = [SETTLE.format(grounds=GROUNDS, s=s, D=D, here=HERE, root=os.path.dirname(RUNS))]; K = {}
    for it, a, C in X:
        import pick_write
        try: S1 = pick_write.sized(d, D, s, a)[0]
        except Exception: S1 = copy.deepcopy(d); import judgment_check as JC; JC.apply_patches(L._ri(S1), copy.deepcopy(a['patch']))
        new = L.inputs(S1)
        B.append(f"\n# Option on {it['item']}\nHow it is built: {a.get('build')}\nSources it cites: {a.get('source')}\n")
        B += [f'{_name(d, k)}:\n  {_pair(I.get(k), new.get(k), lab, na)}\n' for k in dict.fromkeys([L.of_path(d, p['path']) for p in a['patch']] + sum(L.moves(d, S1), [])) if k]
        B += [f'The multiple is put on: {l}\n' for l in _leg(d, a)]
        rests = sorted({n for r in _split(d, a) for n in r['rests']})  # a claim is tested against the evidence of every reading in the dispute
        for c, r in C:
            K[c['id']] = dict(item=str(it['item']), aid=a['aid'], of=key(d, a), rests=rests)
            B.append(f"\n## Claim {c['id']}\n{c['claim']}\nSource given: {c['source']}\nFigures its arithmetic rests on:\n" + ''.join(f"- {u['figure']}: this option needs {u['needs']}; the model holds {u['model']} (from {', '.join(u['inputs'])}); difference: {u['gap']}\n" for u in r['uses']))
        ev = {(str(e['source']).strip(), str(e['what']).strip()) for r in _split(d, a) for e in r['for'] + r['against']}
        B.append('\n## Evidence collected\n' + ''.join(f'- {w} | {src}\n' for src, w in sorted(ev)))
    B.append("\n# The model's own figures\n" + _model(d, I, lab)); B.append(_cited(d, {int(i) for i in re.findall(r'src\s*#?(\d+)', ' '.join(B[1:]))}))
    text = ''.join(B); bid = hashlib.sha256(text.encode()).hexdigest()[:12]; g = os.path.join(RUNS, D, s, 'gate'); p = os.path.join(g, 'brief_settle.md')
    open(p, 'w').write(text.replace('BRIEF_ID', bid)); P = os.path.join(g, 'brief_options.json'); R = _j(P) or {}; R[bid] = dict(claims=K, held=_held(d, {}, I)); json.dump(R, open(P, 'w'), indent=1)
    return p


def put_settled(d, A, K, now, B={}):
    """The answer to a settle brief onto the set, in place. (lines, errors); on an error nothing is written."""
    C = {str(c.get('id')): c for c in A.get('claims') or [] if isinstance(c, dict)}; E = [f'{i}: not a claim of this brief' for i in C if i not in K] + [f'{i}: not answered' for i in K if i not in C]; todo = []
    for i, k in K.items():
        c = C.get(i); it, a = next(((it, a) for it in _items(d) if str(it['item']) == k['item'] for a in _alts(it) if a.get('aid') == k['aid']), (None, None))
        if a is None or key(d, a) != k['of']: E.append(f'{i}: its option changed since the brief was written; write it again'); continue
        late = _moved_since(d, a, B, k['rests'])
        if late: E.append(f"{i}: tested on {', '.join(late)} as it was when the brief was written; it has moved: write the brief again"); continue
        if c is None: continue
        if not all(isinstance(c.get(x), bool) for x in ('correct', 'rules_out')) or not _said(c, 'why') or not _ev(c.get('weighed')): E.append(f'{i}: correct, rules_out, why or weighed is missing')
        elif c['rules_out'] and (not c['correct'] or str(c.get('lifted_by') or '').strip()): E.append(f'{i}: a claim rules an option out only when it is correct and nothing lifts it')
        else: todo.append((it, a, k, c, next((x for x, _ in _open_claims(d, a) if x['id'] == i), None)))
        if todo and todo[-1][4] is None: E.append(f'{i}: no longer open; write the brief again'); todo.pop()
    if E: return [], E
    L = []; seen = []
    for it, a, k, c, q in todo:
        a.setdefault('settled_claims', []).append(dict(q, correct=c['correct'], rules_out=c['rules_out'], lifted_by=c.get('lifted_by') or '', why=c['why'], weighed=c['weighed'], of=key(d, a), facts=_sha([_figures(a), _known(d)]), rests=_held(d, a, k['rests']), patch=copy.deepcopy(a['patch']), booked=_copied(d, a), utc=now))
        if not any(x is a for _, x in seen): seen.append((it, a))
    for it, a in seen: L.append(_settled(d, it, a, now) or f"{it['item']}: {str(a.get('build'))[:80]}: still disputed: another claim is untested")
    return L, []


def _with(d, a, at=()):
    """The set with the option's figures in it, as a sizing puts them (at: round and name), else the typed figures alone."""
    import linked_inputs as L, judgment_check as JC, pick_write
    try: return pick_write.sized(d, *at, a)[0]
    except Exception: S1 = copy.deepcopy(d); JC.apply_patches(L._ri(S1), copy.deepcopy(a['patch'])); return S1


def _own_moves(d, a, tied, at):
    """Why entries on an input this option itself moves cannot stand as "left alone": one that names no quarter, or a quarter the option sets. What it
    sets is judged like any figure of it (ruled_out or doubts); a quarter it leaves as the model has it is left behind like any other input."""
    import linked_inputs as L
    I = L.inputs(d); S1 = _with(d, a, at); typed = _typed(d, a)  # quarters its patch types, booked already or not
    mv = set(sum(L.moves(d, S1), [])) | set(typed); new = L.inputs(S1); lab = (L._ri(d).get('quarters') or {}).get('labels') or []; out = []
    short = lambda q: re.sub(r'FY20(\d\d)$', r'FY\1', ' '.join(str(q).split()))
    for t in tied:
        n = _name_on(d, t['input'])
        if n not in mv: continue
        u, v = I.get(n), new.get(n); left = {short(q) for i, (q, x, y) in enumerate(zip(lab, u, v)) if x == y and i not in typed.get(n, ())} if isinstance(u, list) and isinstance(v, list) else set()
        q = [short(x) for x in t.get('quarters') or []] if isinstance(t.get('quarters'), list) else []
        if not q or set(q) - left: out.append(f"tied_wrong names {n}, which this option sets itself{', in ' + ', '.join(sorted(set(q) - left)) if q else ''} (to {_show(v, lab)}). A level the option sets goes under ruled_out if a fact rules it out, "
                                             'else under doubts; only quarters it leaves as the model has them belong here, named under "quarters"')
    return out


def put(d, A, B, now, at=()):
    """The answer A to the brief B ({options, statements}) onto the set d, in place. (lines, errors); on an error nothing is written."""
    import pick_check as PC
    keys, hits = B['options'], B.get('statements') or {}
    O = {o.get('option'): dict(o, ruled_out=[dict(c, claim=c.get('claim') or c.get('what')) if isinstance(c, dict) else c for c in o['ruled_out']]) if isinstance(o.get('ruled_out'), list) else o for o in A.get('options') or [] if isinstance(o, dict)}; R = {r.get('id'): r for r in A.get('statements') or [] if isinstance(r, dict)}
    for K in keys:  # an answer that names the option by its short id alone, where that can only be this one
        n, _, a = K.rpartition(' / ')
        if K not in O and a in O and sum(k.endswith(' / ' + a) for k in keys) == 1: O[K] = O.pop(a)
    E, L, todo = [], [], []
    for what, got, want in (('option', O, keys), ('statement', R, hits)):
        E += [f'{k}: not an {what} of this brief' if what == 'option' else f'{k}: not a statement of this brief' for k in got if k not in want] + [f'{k}: not answered' for k in want if k not in got]
    M = A.get('missing') if isinstance(A.get('missing'), dict) else {}; W = A.get('model_wrong') if isinstance(A.get('model_wrong'), dict) else {}; K_ = A.get('booked') if isinstance(A.get('booked'), dict) else {}; W_ = {k: A.get(k) if isinstance(A.get(k), dict) else {} for k in ('gap', 'next')}; items = {k.rpartition(' / ')[0] for k in keys}
    for n in sorted(items):
        if not isinstance(M.get(n), list): E.append(f'missing: say for item {n} what is not listed, or []')
        elif not all(isinstance(m, dict) and all(str(m.get(k) or '').strip() for k in ('build', 'cause', 'source')) for m in M[n]): E.append(f'missing, item {n}: each needs build, cause and source')
        if not isinstance(K_.get(n), dict) or K_[n].get('view') not in ('good', 'weak') or not _said(K_[n], 'why'): E.append(f'booked: judge the figures booked for item {n}: view (good or weak) and why')
        if not isinstance(W.get(n), list) or not all(isinstance(m, dict) and _said(m, 'input', 'why', 'source') for m in W[n]): E.append(f'model_wrong: say for item {n} which inputs are wrong whichever option is taken (input, why, source), or []')
    for i, r in R.items():
        if i not in hits: continue
        if r.get('ruling') not in ('stands', 'moves') or not str(r.get('why') or '').strip() or not _ev(r.get('weighed')): E.append(f'{i}: ruling, why or weighed is missing')
        elif not any(PC.FILED.search(str(e['source'])) for e in r['weighed']): E.append(f'{i}: no SEC filing among what was weighed')
        elif r['ruling'] == 'moves' and not (M.get(hits[i]['item']) and str(r.get('path') or '').strip()): E.append(f'{i}: ruled "moves" but the path it supports is not named under path and missing')
    found = set()
    for it in _items(d):
        for kind in KINDS:
            for a in it.get(kind) or []:
                K = f"{it['item']} / {a.get('aid')}" if isinstance(a, dict) else None
                if K not in keys: continue
                found.add(K)
                if key(d, a) != keys[K]: E.append(f'{K}: changed since the brief was written; write the brief again'); continue
                if K not in O: continue
                lack = _full(d, O[K])
                if _leg(d, a) and not str(O[K].get('basis') or '').strip(): lack.append('basis')
                if lack: E.append(f"{K}: no {', '.join(lack)}"); continue
                odd = _own_moves(d, a, O[K]['tied_wrong'], at) if O[K]['tied_wrong'] else []
                if odd: E += [f'{K}: {w}' for w in odd]; continue
                late = _moved_since(d, a, B, [_name_on(d, n) for u in O[K]['uses'] for n in u['inputs']] + [_name_on(d, t['input']) for t in O[K]['tied_wrong']])
                if late: E.append(f"{K}: judged on {', '.join(late)} as it was when the brief was written; it has moved: write the brief again"); continue
                todo.append((it, kind, a, O[K]))
    G = A.get('suggested') if isinstance(A.get('suggested'), dict) else {}  # none is dropped without a word
    for i, n in (B.get('suggested') or {}).items():
        if not str(G.get(i) or '').strip(): E.append(f'suggested {i} (item {n}): say missing, the option that is this build, or the fact that rules it out')
        elif str(G[i]).strip().lower() == 'missing' and not M.get(n): E.append(f'suggested {i}: said to be missing, but nothing is named under missing for item {n}')
        else: L.append(f'{n}: suggested {i}: {G[i]}')
    E += [f'{K}: no longer in the set; write the brief again' for K in keys if K not in found]
    for it in _items(d) if not E else []:  # the answer about the whole item fits what the reader found
        n = str(it['item']); mine = {id(a): o for i_, _, a, o in todo if i_ is it}
        if n not in items: continue
        v = [(mine[id(a)]['view'] if mine[id(a)]['verdict'] == 'holds' and not mine[id(a)]['tied_wrong'] else '') if id(a) in mine else (grade(d, a) or {}).get('view') for a in _alts(it) if a.get('patch') and not _kept(d, it, a) and (id(a) in mine or a in _listed(it))]
        two = v.count('good') + (K_[n]['view'] == 'good') > 1; g, x = W_['gap'].get(n), W_['next'].get(n)
        if two and not (isinstance(g, dict) and _said(g, 'cause', 'why') and isinstance(g.get('open'), bool)): E.append(f'gap: item {n} has two or more good ones (the booked figures count): say what makes the gap: cause, open (true or false), why')
        if not two and not (isinstance(x, dict) and _said(x, 'build') and isinstance(x.get('none'), str)): E.append(f'next: item {n} has fewer than two good ones: say what a good one would be built from (build), and none ("" unless nothing further can be built)')
        elif not two and x['none'].strip() and not _said(x, 'reopens'): E.append(f'next: item {n}: nothing further can be built today: say what new evidence reopens it (reopens)')
    if E: return [], E
    for it, kind, a, o in todo:
        bad = [f"{t['input']} would be wrong and is left alone{' in ' + ', '.join(map(str, t['quarters'])) if t.get('quarters') else ''}: it needs {t['needs']} ({t['why']})" for t in o['tied_wrong']]
        v = 'fails' if o['verdict'] == 'fails' or bad else 'holds'; why = ' '.join([str(o['why']).strip()] + (['Left behind: ' + '; '.join(bad) + '.'] if bad else []))
        if a.get('reading'): a.setdefault('read_before', []).append(a['reading'])
        uses = [dict(u, inputs=[_name_on(d, n) for n in u['inputs']]) for u in o['uses']]; names = [n for u in uses for n in u['inputs']] + [_name_on(d, t['input']) for t in o['tied_wrong']]
        a['reading'] = dict({k: o.get(k) for k in ('needs', 'for', 'against', 'basis', 'tied_wrong', 'doubts')}, uses=uses, claims=_claims(d, it, a, o), verdict=v, why=why, of=key(d, a), facts=_sha([_figures(a), _known(d)]),
                            rests=_held(d, a, names), patch=copy.deepcopy(a['patch']), booked=_copied(d, a), utc=now)
        if v == 'holds': a['reading'].update({k: o[k] for k in ('view', 'view_why')}, beside=_fixed(d, [p['path'] for p in _numbers(a)]))
        end = _settled(d, it, a, now)
        if end: L.append(end); continue
        v = state(d, a); _place(it, a, v, why)
        L.append(f"{it['item']}: {str(a.get('build'))[:80]}: {v}. {why}" + (' An earlier reader on the same facts said the opposite: judgment_check.py settle.' if v == 'disputed' else '') + (f" Doubts to weigh in the recommendation: {'; '.join(map(str, o['doubts']))}" if v == 'holds' and o.get('doubts') else '') + (f" As a view: {o['view']}. {o['view_why']}" if v == 'holds' else ''))
    for it in _items(d):
        n = str(it['item'])
        if n not in items: continue
        it.pop('reader_missing', None); it.pop('reader_model_wrong', None)
        M[n] = [{k: m[k] for k in ('build', 'cause', 'source')} for m in M[n]]  # `against` is the thread's to write
        it['booked_reading'] = dict(view=K_[n]['view'], why=K_[n]['why'], at=_fixed(d, _paths(it)), known=_sha(_known(d)), utc=now)
        L.append(f"{n}: the booked figures: {K_[n]['view']}. {K_[n]['why']}")
        for k in ('gap', 'next'):
            x = W_[k].get(n); it.pop(k, None)
            if isinstance(x, dict): it[k] = dict(x, of=_marks(d, it), utc=now); L.append(f"{n}: " + (f"what makes the gap: {x.get('cause')} ({'an open question' if x.get('open') is True else 'how they were built'}). {x.get('why')}" if k == 'gap' else f"a good one would be built from: {x.get('build')}" + (f" Nothing further can be built today: {x['none']} It waits for: {x['reopens']}" if str(x.get('none') or '').strip() else '')))
        if W[n]: it['reader_model_wrong'] = W[n]; L += [f"{n}: wrong in the model whichever option is taken, for the thread that owns it: {m['input']}: {m['why']} ({m['source']})" for m in W[n]]
        if M[n]: it['reader_missing'] = M[n]
        L += [f"{n}: a good view that is not listed, the reader says: {m['build']} (cause: {m['cause']}). Build and list it, or write what speaks against it as `against` on its entry under reader_missing and have the item read again" for m in M[n]]
        for i, h in hits.items():
            if h['item'] != n: continue
            r = R[i]; it.setdefault('hit_rulings', {})[i] = dict(words=h['words'], source=h['source'], ruling=r['ruling'], path=r.get('path') or '', why=r['why'], weighed=r['weighed'], at=_own(d, it), utc=now)
            L.append(f"{n}: \"{str(h['words'])[:120]}\": {'the booked path stands' if r['ruling'] == 'stands' else 'supports another path: ' + r['path']}. {r['why']}")
    return L, []


def _save(p, d, raw):
    """In the file's own layout (RULES 58)."""
    import alt_trim
    open(p, 'wb').write(alt_trim.dump(d, raw))


def _now():
    import datetime as dt
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')


def record(D, s, f, save=True):
    p = os.path.join(RUNS, D, s, 'supervisor.json'); raw = open(p, 'rb').read(); d = json.loads(raw); A = _j(f)
    if not isinstance(A, dict): return [], [f'{f}: no JSON answer']
    B = (_j(os.path.join(RUNS, D, s, 'gate', 'brief_options.json')) or {}).get(str(A.get('brief')))
    if not B: return [], [f"brief {A.get('brief')}: not one written for this round"]
    import judgment_check as JC
    for it in _items(d): JC._aids(it)
    L, E = put_settled(d, A, B['claims'], _now(), B) if 'claims' in B else put(d, A, B, _now(), (D, s))
    if not E and save: _save(p, d, raw)
    return L, E


def _paths(it): return sorted({str(p.get('path')) for a in _alts(it) for p in _numbers(a) if p.get('path')})


def _booked(d, it):
    """The figures the set books where this item's options type theirs."""
    import alt_base
    out = {}
    for p in _paths(it):
        try: out[p] = alt_base._get(d['model']['reconciled_inputs'], p)
        except Exception: out[p] = None
    return out


def _reported(d): return int((d['model']['reconciled_inputs'].get('quarters') or {}).get('actual') or 0)


def _own(d, it, na=None):
    """_booked without what code or a report writes there: reported quarters left out, a multiple before its nightly re-mark and growth factor."""
    import multiple_remark as MR
    RI = d['model']['reconciled_inputs']; na = _reported(d) if na is None else na; out = _booked(d, it)
    for p, v in out.items():
        if isinstance(v, list): m = re.search(r'\[(\d*):\d*\]$', p); out[p] = v[max(0, na - int((m and m[1]) or 0)):]; continue
        pk = MR._parent(p); n = MR._node(RI, pk[0]) if pk else None
        if isinstance(n, dict): out[p] = _unmarked(RI, n, pk[1], v)
    return out


def _unmarked(RI, n, field, v):
    """A multiple the model holds at node n, before its nightly re-mark and growth factor."""
    import exit_growth, multiple_remark as MR
    rm = MR.live_remark(n, field); v = rm['booked_value'] if rm else v; C = ((RI.get('comps_summary') or {}).get('growth_term') or {}).get('carried') or {}
    return next((c['pre'] for k, c in C.items() if c.get('booked') == v and exit_growth._place(RI, k)[0] is n), v)


def _applied(d, it, a):
    """The set books this option's figures."""
    import judgment_check as JC
    T = copy.deepcopy(d['model']['reconciled_inputs']); JC.apply_patches(T, copy.deepcopy(a['patch']))
    return _booked(dict(model=dict(reconciled_inputs=T)), it) == _booked(d, it)


def set_problems(D, s, d):
    """For judgment_check.check: [(item, why)]."""
    V = []; old = None
    for it in _items(d):
        n = str(it['item'])
        for a in it.get('rejected_alternatives') or []:
            if isinstance(a, dict) and isinstance(a.get('reading'), dict) and state(d, a) == 'changed':
                V.append((n, f"\"{str(a.get('build'))[:70]}\" was rejected on a reading made before its figures, the reported quarters or the guidance changed: read it again (judgment_check.py brief {D} {s})"))
        for a in it.get('alternatives') or []:
            if isinstance(a, dict) and state(d, a) == 'disputed' and _applied(d, it, a):
                if old is None: old = gated(D, s) or {}
                if not old or _own(old, it, _reported(d)) != _own(d, it): V.append((n, f"\"{str(a.get('build'))[:70]}\" is booked while two readers disagree on whether it can be true: judgment_check.py settle {D} {s}"))
        X = _missing(it)
        if X:
            if old is None: old = gated(D, s) or {}
            if not old or _own(old, it, _reported(d)) != _own(d, it): V.append((n, 'booked while the reader names a good view that is not listed: ' + '; '.join(str(m.get('build') if isinstance(m, dict) else m) for m in X) + '. Build and list it, or write what speaks against it as `against` on its entry in reader_missing and have the item read again'))
    return V


def gated(D, s):
    """The set as the last review saw it: what a change is measured from. The round's saved copy would move with every commit."""
    import pick_check as PC
    b = (_j(os.path.join(RUNS, D, s, 'update.json')) or {}).get('base')
    for r in [D] + [b] * bool(b):  # a round whose reviewed copy is gone is measured from its base round, never from its own saved copy
        S0 = PC.last_gated(os.path.join(RUNS, r, s))[1] or (_j(os.path.join(RUNS, r, s, 'supervisor.json')) if r == b else None)
        if isinstance(S0, dict) and (S0.get('model') or {}).get('reconciled_inputs'): return S0
    return None


def _lacks(o, d, it):
    """The inputs of this item that only one of the last reviewed set and this one holds: with no figure to put back, the move can't be measured
    (RULES 51 i). One that neither holds, an option's own new input, is no part of the move."""
    return [p for p, v in _booked(o, it).items() if (v is None) != (_booked(d, it)[p] is None)]


def _move(D, s, d, it):
    """How far this item's booked figures alone move the research target (12m) from the last reviewed set, in %, by the engine; None when that can't be measured."""
    import judgment_check as JC, model_engine as ME, pick_write
    o = gated(D, s)
    lab = lambda X: (X['model']['reconciled_inputs'].get('quarters') or {}).get('labels')
    if not o or lab(o) != lab(d) or _lacks(o, d, it): return None  # a copy on other quarters would put the figures in the wrong ones
    spot, beta = ME.prior_spot_beta(D, s); as_of = o.get('as_of') or D
    raw = _booked(o, it)
    def at(X):  # the reviewed set with the item's own figures of X; reported quarters as reviewed
        own = {p: (raw[p][:len(raw[p]) - len(v)] + v if isinstance(v, list) and isinstance(raw[p], list) else v) for p, v in _own(X, it, _reported(d)).items()}
        return JC._value(pick_write.sized(o, D, s, dict(patch=[dict(path=p, value=v) for p, v in own.items() if v is not None]))[0]['model']['reconciled_inputs'], as_of, s, spot, beta, {})
    v0, v1 = at(o), at(d)
    return (v1 / v0 - 1) * 100


def closable(D, s, d, hit, open_ids):
    """('', item, option, move %) when the thread may close the hit itself because one option is left, else (why it stays a card, ...)."""
    import judgment_check as JC, pick_check as PC
    no = lambda w: (w, None, None, None)
    if hit not in open_ids: return no('it is not an open re-check hit of the current values')
    it = next((x for x in _items(d) if hit in (x.get('hit_rulings') or {})), None)
    if it is None: return no(f'no independent reader has ruled on this statement (judgment_check.py brief {D} {s} ITEM)')
    r = it['hit_rulings'][hit]
    if r['ruling'] != 'stands': return no(f"the reader says the statement supports another path: {r['path']}")
    if r['at'] != _own(d, it): return no('the booked figures changed after the reader ruled on the statement')
    if _missing(it): return no('the reader names a good view that is not listed')
    al = [a for a in it.get('alternatives') or [] if isinstance(a, dict)]; rej = [a for a in it.get('rejected_alternatives') or [] if isinstance(a, dict)]
    if len(al) != 1 or state(d, al[0]) != 'holds': return no(f'{len(al)} options are listed; it takes exactly one, held by the reader on the figures as they stand')
    if any(state(d, a) == 'changed' for a in rej if a.get('reading')): return no('a rejected option was read before the figures, results or guidance changed')
    if not any(state(d, a) == 'fails' for a in rej): return no('no other option was read and failed')
    a = al[0]; on = {o.get('alt') for c in d.get('judgment_calls_for_kilian') or [] if isinstance(c, dict) and str(c.get('item')) == str(it['item']) for o in c.get('options') or [] if isinstance(o, dict) and o.get('alt')}
    if on - {a.get('aid')} - {x.get('aid') for x in rej if state(d, x) == 'fails'}: return no('an option that was on a card is rejected, or gone from the set, without a reading that fails it')
    if not _applied(d, it, a): return no('the figures booked are not those of the option that holds')
    if a.get('method_change') or PC.METHOD.search(f"{a.get('build')} {a.get('why') or ''}"): return no("it is a method choice: that is Kilian's choice")
    m = _move(D, s, d, it)
    if m is None:
        g = gated(D, s); w = _lacks(g, d, it) if g else []
        return no((f"{', '.join(w)} is in only one of the last reviewed set and this one" if w else 'no reviewed copy of the round on the same quarters is kept') + ', so the move of the research target (12m) cannot be measured')
    if abs(m) > JC.CARD_PCT: return no(f"it moves the research target (12m) by {m:+.2f}%, more than {JC.CARD_PCT}%: that is Kilian's choice, this option against keeping the live figure")
    return '', it, a, m


def closed(D, s, d):
    """Hits closed as the only option left, worked out again each time, never taken from the record; a saved one stands on it only once its options
    are gone from the set (alt_trim drops those of a settled item)."""
    C = {i: r for it in _items(d) for i, r in (it.get('hit_rulings') or {}).items() if r.get('closed') and r.get('ruling') == 'stands' and r.get('at') == _own(d, it)}
    if not C: return set()
    was = {i for o in saved(D, s) for it in _items(o) for i, r in (it.get('hit_rulings') or {}).items() if r.get('closed')}
    bare = {i for it in _items(d) if not it.get('alternatives') for i in it.get('hit_rulings') or {}}
    return {i for i in C if i in was & bare or not closable(D, s, d, i, {i})[0]}


def close(D, s, hit, why, open_ids):
    p = os.path.join(RUNS, D, s, 'supervisor.json'); raw = open(p, 'rb').read(); d = json.loads(raw)
    no, it, a, m = closable(D, s, d, hit, open_ids)
    if no: sys.exit(f'REFUSED (RULES 49): the hit stays a card for Kilian (RULES 4): {no}.')
    r = it['hit_rulings'][hit]; r['closed'] = dict(by='the session: the only option an independent reader holds (RULES 49, 51)', build=a.get('build'), move_pct=round(m, 2), why=why.strip(), utc=_now())
    _save(p, d, raw)
    return (f"CLOSED {it['item']}. Reply line (plain English, no ids, RULES 52): \"Booked {str(a.get('build')).split(':')[0]} myself, against the statement "
            f"'{r['words']}': {why.strip()} The other options failed.\" Add the research target (12m) before and after from the fix itself: the {m:+.2f}% checked here is measured on the last reviewed copy, not on the live one.")


def withdrawn_problems(d, c, tapped):
    """Why card c cannot stand closed as "options failed", worked out from the readings, or ''. A closed card is a record of its day: it stands on the
    readings it was closed on (read_before keeps each one a later reading replaced), not on the newest."""
    if tapped: return 'Kilian answered this card: only his own later word closes it'
    if any(c.get(k) for k in ('decided', 'decided_by', 'decision', 'answered', 'answer', 'chosen', 'kilian_pick', 'cite')): return 'it carries a claim of his answer: a card the session closes carries none'
    it = next((x for x in _items(d) if str(x['item']) == str(c.get('item'))), {}); A = {a.get('aid'): a for a in _alts(it)}
    on = [(str(o.get('label')), A.get(o['alt'])) for o in c.get('options') or [] if isinstance(o, dict) and o.get('alt')]
    w = c.get('withdrawn_options'); at = str(c.get('withdrawn_utc') or '~')
    R = {l: next((r for r in [a['reading']] + a.get('read_before', [])[::-1] if w is None or str(r.get('utc')) <= at), {}) for l, a in on if a and a.get('reading')}
    fail = {l: r['why'] for l, r in R.items() if r.get('verdict') == 'fails'}
    if not fail: return 'no option on it was read and failed'
    left = [l for l, _ in on if l not in fail]
    if len(left) > 1: return f"{len(left)} options have not failed ({', '.join(left)}): it is still a choice"
    if any(not R.get(l) for l in left): return f'"{left[0]}" has not been read'
    return '' if w is None or w == fail else 'its reasons are not the ones the reader gave'


def withdraw(D, s, n):
    import decision_proof as DP, judgment_check as JC
    p = os.path.join(RUNS, D, s, 'supervisor.json'); raw = open(p, 'rb').read(); d = json.loads(raw); C = d.get('judgment_calls_for_kilian') or []
    if not 0 <= n < len(C): sys.exit(f'REFUSED: no card {n} in {p}')
    c = C[n]
    if not JC._card_open(c) and not (JC.card_state(c) == 'withdrawn' and c.get('status') != WITHDRAWN): sys.exit(f"REFUSED: the card is already {c.get('status')}")
    c.pop('withdrawn_options', None); why = withdrawn_problems(d, c, DP.tapped(D, s, d, c))
    if not why and any(state(d, a) == 'changed' for it in _items(d) if str(it['item']) == str(c.get('item')) for a in _alts(it) if a.get('aid') in {o.get('alt') for o in c['options'] if isinstance(o, dict)}):
        why = f'an option on it was read before its figures, the reported quarters or the guidance changed: read it again (judgment_check.py brief {D} {s})'
    if not why and any(state(d, a) == 'disputed' for it in _items(d) if str(it['item']) == str(c.get('item')) for a in _alts(it) if a.get('aid') in {o.get('alt') for o in c['options'] if isinstance(o, dict)}):
        why = f'two readers disagree on an option on it: settle it first (judgment_check.py settle {D} {s})'
    if why: sys.exit(f'REFUSED (RULES 51): {why}.')
    A = {a.get('aid'): a for it in _items(d) if str(it['item']) == str(c.get('item')) for a in _alts(it)}
    c['status'] = WITHDRAWN; c['withdrawn_options'] = {str(o.get('label')): A[o['alt']]['reading']['why'] for o in c['options'] if isinstance(o, dict) and (A.get(o.get('alt'), {}).get('reading') or {}).get('verdict') == 'fails'}
    c['withdrawn_utc'] = _now(); _save(p, d, raw)
    return f"CLOSED card {n} ({c.get('item')}): {WITHDRAWN}.\n" + '\n'.join(f'- {l}: {w}' for l, w in c['withdrawn_options'].items())
