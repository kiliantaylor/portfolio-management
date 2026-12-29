"""An independent reader judges whether each new option can be true, before it gets a research target (12m) (RULES 51 i; Kilian 2026-12-22,
Intel's foundry card: "HOW MANY TIMES DO I NEED TO TELL YOU TO EVALUATE THE VALIDITY OF OPTIONS BEFORE YOU PRESENT THEM TO ME OR EVEN
WRITE THEM"), and whether it is a good view: plausible, and built from what drives the line (RULES 4, 51 i). Designs:
adhoc/option_valid_1222/DESIGN.md, adhoc/option_defend_1223/DESIGN.md (RULES 66).

Whether an option can be true is a judgment on evidence, so no figure here decides it: code writes the brief, keeps the answer beside the
option and refuses what was not read or fails. judgment_check.py calls this; the reader is a fresh agent that did not write the options.

  briefs(D, s, d, names) gate/brief_options.md, and brief_options_2.md and on for more than PART options: each option that still needs a reading, as built,
                         without the case made for it
  record(D, s, file)     the reader's answer onto the options: a failed one moves to rejected_alternatives with the reader's reason, a rejected
                         one that now holds moves back
  state(d, a)            'holds' | 'fails' | 'unread' | 'changed' (another build, figure, reported quarter or guide than the one read)
  keep_read(D, s, d)     one reading of an item a build, then done: what follows from it by code for options changed or added since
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
- steps: {step}
  List every step by which this option's figures (booked now or new, on the inputs it sets) depart so: {{"input": the input's name, "what": the step and the figures before and after it, "direction": "lower" or "raise", "source": its link,
  "words": the source's own words copied exactly, "estimate": true when the build calls it our own estimate and claims no source for the effect itself,
  "same_thing": the step moves the same quantity the words are about, for the same product, customer and period (for an estimate: its evidence bears on this quantity; history, another period or a comparable can), "same_way": the source or evidence points the way the step goes,
  "size_ok": a source gives the amount, or a sum on sourced figures you repeated does, or the estimate shows what it starts from and evidence that leads to about this amount (a round share, "judgment", a direction without an amount or a middle with no reason for the middle: false), "size_from": the words or sum that give it,
  "without": where one of the three is false, the input's forecast figures with this one step taken back out, in the shape and number the list below gives them (null only when no figure can be put on it), "why"}}. [] when there is none.
- others: what each source the option rests on, its author or the company itself also said about the same input, newest statements included: {{"input", "source", "words" copied exactly, "points": "lower", "raise" or "same" against the option, "used": true or false, "fair": false when the option takes this
  source's word in one direction and drops it in the other, or uses an older statement against a newer one, "without": where fair is false, the figures had it been given the same weight, or null, "why"}}. [] when there is nothing else.
- together: the option's steps beside the cuts and raises the model already holds on the same revenue, cost or value ("How the model builds ... now", its adjustments and other inputs): {{"agrees": false when two take off or add the same thing, or the line stalls, falls or jumps in a way no source describes,
  "input" and "without": the input to change and its figures with the double part taken out, "why", "source"}}.
  Code values all three on the option. One that moves the target {pct}% or more, alone or added up, makes the option fail, whatever your verdict; keep small ones short.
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

Write JSON to {root}/{D}/{s}/gate/option_read.json and change nothing else:
{{"brief": "BRIEF_ID", "options": [{{"option": KEY (the whole heading after "Option "), "needs": "...", "for": [{{"what", "source"}}], "against": [{{"what", "source"}}], "steps": [], "others": [], "together": {{}}, "basis": "...", "uses": [{{"figure", "needs", "model", "inputs": [NAME], "gap"}}], "tied_wrong": [{{"input", "needs", "why", "quarters": [LABEL] (only for an input the option moves)}}], "verdict": "holds|fails", "ruled_out": [{{"claim", "source"}}], "doubts": ["..."], "why": "...", "view": "good|weak", "view_why": "..."}}], "booked": {{ITEM: {{"view": "good|weak", "why": "..."}}}}, "gap": {{ITEM: null or {{"cause": "...", "open": true|false, "why": "..."}}}}, "next": {{ITEM: null or {{"build": "...", "none": "...", "reopens": "..."}}}}, "missing": {{ITEM: [{{"build", "cause", "source"}}]}}, "suggested": {{"S1": "missing, or the KEY of the option that is this build, or the fact that rules it out"}} (one per suggestion above, {{}} when none), "model_wrong": {{ITEM: []}}, "statements": [{{"id": ID, "ruling": "stands|moves", "path": "", "why": "...", "weighed": [{{"what", "source"}}]}}]}}
"""

TRY = """
Then run {env}python3 {here}/judgment_check.py read {D} {s} {runs}/{D}/{s}/gate/option_read.json --try (it records nothing) and correct your file until it prints OK.
A refusal is about form or a sentence, never a reason to change a verdict.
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


_NEAR = {}  # {(the set's inputs, what is laid back): does it move the target too little}


def _near(d, put, what):
    """The set stands close enough to the figures a reading was given on: laid back (put(set) -> set or None), they move the research target (12m) by less than the 0.5% line for small items (Claude's choice for readings), all together
    (step_check._pct; RULES 28; Kilian 2026-12-29: "YOU ARE CLEARLY NOT USING THE NARROW FIX EXEMPTION"). Measured from what was read each time, so small ones don't creep."""
    import linked_inputs as L, step_check as C
    if not d.get('symbol') or not d.get('as_of') or not L._ri(d).get('years'): return False
    k = _sha([d['symbol'], d['as_of'], L.inputs(d), what])
    if k not in _NEAR:
        try: T = put(d); e = C._valuer(d['as_of'], d['symbol'], d)(T)
        except (Exception, SystemExit): e = None
        _NEAR[k] = e is not None and abs(e) < C._pct()
    return _NEAR[k]


def _same_rests(d, a, rests):
    """The inputs a reading rests on stand as it was given, or moved by too little to matter."""
    import step_check as C
    now = _held(d, a, rests)
    if now == rests: return True
    ch = {n: v for n, v in rests.items() if now.get(n) != v}
    if any(n not in now or type(now[n]) is not type(v) and not (isinstance(v, (int, float)) and isinstance(now[n], (int, float))) for n, v in ch.items()): return False
    def put(T):
        for n, v in ch.items():
            H = C.held(T, d['symbol']); raw = C._raw(T, n, H)
            if isinstance(v, list):  # None: a quarter the option sets itself
                full = raw['quarters'] if isinstance(raw, dict) else raw; v = v[len(v) - len(full):]; v = [x if x is not None else y for x, y in zip(v, full)]; v = dict(raw, quarters=v) if isinstance(raw, dict) else v
            T = C._lay(T, n, v, H)
            if T is None: return None
        return T
    return _near(d, put, ch)


def _same_booked(d, was):
    """The same for the figures booked where options type theirs (_fixed)."""
    import judgment_check as JC, linked_inputs as L
    now = _fixed(d, was or {})
    if now == was: return True
    ch = {p: v for p, v in (was or {}).items() if now.get(p) != v}
    def put(T):
        T = copy.deepcopy(T); P = []
        for p, v in ch.items():
            x = now[p]; m = re.search(r'\[(\d*):(\d*)\]$', p)
            if isinstance(v, list):
                if not isinstance(x, list) or len(x) != len(v) or not m: return None
                P.append(dict(path=f"{p[:m.start()]}[{max(_reported(d), int(m[1] or 0))}:{m[2]}]", value=v))
            elif not isinstance(v, (int, float)) or not isinstance(x, (int, float)) or not x: return None
            else: P.append(dict(path=p, scale=v / x))
        JC.apply_patches(L._ri(T), P); return T
    return bool(was) and _near(d, put, ch)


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
    return {p['path']: [None if i in alt_base.levels(a, p, lab) else b for i, b in enumerate(B[p['path']])] for p in a['patch'] if isinstance(B.get(p.get('path')), list) and not any(isinstance(x, dict) for x in p['value'])}  # dated rows such as shares.buyback.retired follow the payouts: no typed level in them


def _binds(d, a, r, build=True):
    """Reading r still speaks for option a: the same typed figures, reported quarters, guides and model inputs it rests on (and, with build, wording).
    A booked figure that moves takes an option's copies of it along (alt_base.follow): the same option. A typed figure code rescaled with it is another."""
    if not r.get('patch') or not isinstance(r.get('rests'), dict): return False  # read before a reading kept what it rests on
    b = dict(a, patch=r['patch'])
    if r.get('facts') != _sha([_figures(b), _known(d)]) or build and r.get('of') != key(d, b) or not _same_rests(d, a, r['rests']): return False
    was, now, then, cur = _figures(dict(patch=r['patch'])), _figures(a), r.get('booked') or {}, _at(d, a)
    copies = lambda x, y: x[0] == y[0] and x[2:] == y[2:] and all(isinstance(v, list) for v in (x[1], y[1], then.get(x[0]), cur.get(x[0]))) and len(x[1]) == len(y[1]) == len(then[x[0]]) == len(cur[x[0]]) \
        and all(u == v or u == b and v == c for u, v, b, c in zip(x[1], y[1], then[x[0]], cur[x[0]]))
    return len(was) == len(now) and all(x == y or copies(x, y) for x, y in zip(was, now))


def state(d, a):
    r = a.get('reading')
    if not isinstance(r, dict): return 'unread'
    if not _binds(d, a, r): return 'changed'
    return r['verdict']


CLOSE = "Build it and list it with reader_view: the reader's own words for it, or write against, against_source and against_words (copied from that page) on its entry in the item's reader_missing"


def _wording(b): return ' '.join(re.sub(r'[\d.,%$]+', '#', str(b or '')).split()).lower()


def read_here(D, s, d, it):
    """A reader has answered about this item in this build, on these results and this guidance: nothing on it is read again (Kilian 2026-12-29: "i told you one round and done what is this")."""
    import step_check
    b = it.get('booked_reading') or {}
    return bool(b.get('utc')) and b.get('known') == _sha(_known(d)) and str(b['utc']) > step_check.since(D, s) \
        and any(k.rpartition(' / ')[0] == str(it['item']) for x in (_j(os.path.join(RUNS, D, s, 'gate', 'brief_options.json')) or {}).values() for k in x.get('options') or {})


def keep_read(D, s, d):
    """What follows by code from the one reading of an item, in place: an option built the same way keeps its verdict when only figures moved, a view the reader called good counts as read
    when it is built and listed, and a named view the thread answers from a page is closed. Returns a line for each, for the message to Kilian."""
    import step_check; L = []
    for it in _items(d):
        for m in it.get('reader_missing') or []: m.pop('done', None) if isinstance(m, dict) else None
        here = read_here(D, s, d, it)
        said = {_wording(m['build']): m for m in [it.get('next')] + (it.get('reader_missing') or []) if isinstance(m, dict) and m.get('build')}; moved = False
        for a in _alts(it) if here else []:  # the views below are closed from the set itself, so a later save by another thread can't reopen them (2026-12-29, NVDA)
            if not a.get('patch'): continue
            r, st, m = a.get('reading'), state(d, a), said.get(_wording(a.get('reader_view')))
            if st == 'unread' and m:
                a['reading'] = r = dict(verdict='holds', why=f"The reader's own view: {m['build']}", view='good', view_why=m.get('cause') or m['build'], steps=[], others=[], tied_wrong=[], doubts=[], from_reader=True, utc=it['booked_reading']['utc'], rests={})
                r['for'] = [dict(what=m.get('cause') or m['build'], source=m.get('source') or 'the reader')]
                L.append(f"{it['item']}: \"{str(a.get('build'))[:80]}\" is built from what the reader named; nobody read its figures")
            elif st == 'changed' and r.get('said') == _wording(a.get('build')) and [x[0] for x in _figures(dict(patch=r.get('patch') or []))] == [x[0] for x in _figures(a)]:
                a.setdefault('read_before', []).append(copy.deepcopy(r)); L.append(f"{it['item']}: figures under \"{str(a.get('build'))[:80]}\" moved after it was read; it keeps its verdict ({r['verdict']})")
            elif st in ('holds', 'fails') and (st == 'fails' or not r.get('view') or grade(d, a)): continue
            elif st in ('unread', 'changed'): continue
            moved = True; r.update(patch=copy.deepcopy(a['patch']), of=key(d, a), said=_wording(a.get('build')), facts=_sha([_figures(a), _known(d)]), rests=_held(d, a, list(r['rests'])), booked=_copied(d, a))
            if r.get('view'): r['beside'] = _fixed(d, [p['path'] for p in _numbers(a)])
        have = {_wording(a.get('reader_view')) for a in _listed(it) if a.get('reader_view')}
        for m in it.get('reader_missing') or []:
            if not isinstance(m, dict): continue
            if _wording(m.get('build')) in have: m['done'] = 'listed'
            elif _said(m, 'against', 'against_source', 'against_words') and step_check.on_page(os.path.join(RUNS, D, s), d, m['against_source'], m['against_words']) is not False: m['done'] = 'answered'
        for k in ('gap', 'next') if here else ():
            if isinstance(it.get(k), dict) and not _whole(d, it, k): it[k]['of'] = _marks(d, it)
    return L


def problems(d, it, a):
    r = a.get('reading') or {}
    P = {'unread': ['no independent reader has judged whether it can be true'], 'changed': ['its build, its figures, the reported quarters, the guidance or a model input it rests on changed after it was read (or it was read before readings kept what they rest on)'],
         'fails': [f"it cannot be true: {r.get('why')}"]}.get(state(d, a), [])
    return P + [f'the reader names a good view that is not listed: {m.get("build") if isinstance(m, dict) else m}. {CLOSE}' for m in _missing(it)]


def _missing(it):
    """The good views a reader names that are not listed. One goes when it is listed, or when what the thread writes against it stands on a page (keep_read). One named before readers judged views was only said to be possible: in nobody's way."""
    return [m for m in it.get('reader_missing') or [] if not (isinstance(m, dict) and m.get('done'))] if (it.get('booked_reading') or {}).get('view') else []


def _fixed(d, paths):
    """What the set books at these places, without what code or a report writes there: what a grade was given against."""
    return _own(d, dict(alternatives=[dict(patch=[dict(path=p) for p in paths])]))


def grade(d, a):
    """Whether the reader finds this option a good view or a weak one; None when it has not said so on the option, the facts and the booked figures as they stand."""
    r = a.get('reading') or {}
    if state(d, a) != 'holds' or not r.get('view') or set(r.get('beside') or {}) != {p['path'] for p in _numbers(a)} or not _same_booked(d, r['beside']): return None
    return {k: r.get(k) for k in ('view', 'view_why')}


def booked_grade(d, it):
    """The same for the figures the item books; None when not judged as they stand."""
    r = it.get('booked_reading') or {}
    return r if r.get('view') and r['known'] == _sha(_known(d)) and _same_booked(d, r['at']) else None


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
    o, m = (x.get('of') if isinstance(x, dict) else None) or {}, _marks(d, it)
    return x if o == m or o and {k: o.get(k) for k in ('paths', 'known')} == {k: m[k] for k in ('paths', 'known')} and set(o.get('at') or {}) == set(m['at']) and _same_booked(d, o['at']) else None


def gap(d, it): return _whole(d, it, 'gap')
def more(d, it): return _whole(d, it, 'next')


def build_next(D, s, d, it):
    """What a good option of this item would be built from, or how to have that said; '' when the reader says nothing further can be built."""
    x = more(d, it); here = read_here(D, s, d, it)
    if x is None and here: return ''  # its one reading is over
    if x is None: return f"no reader has said, on the options as they stand, what a good one would be built from: judgment_check.py brief {D} {s} {json.dumps(str(it['item']))}"
    return '' if str(x.get('none') or '').strip() else f"build one from this{', and list it with reader_view: these words' if here else ', then have it read'}: {x['build']}"


def paths(d, it, c):
    """(paths, booked): the card's linked options [(label, option)] whose figures are not the booked ones, and those whose are."""
    A = {a.get('aid'): a for a in _alts(it)}; L = [(o, A[o['alt']]) for o in c.get('options') or [] if isinstance(o, dict) and (A.get(o.get('alt')) or {}).get('patch')]
    b = [o.get('booked') is True or _applied(d, it, a) for o, a in L]
    return [(str(o.get('label')), a) for (o, a), x in zip(L, b) if not x], [(str(o.get('label')), a) for (o, a), x in zip(L, b) if x]


def recommended(c):
    """The label of the option the card recommends."""
    r = ' '.join(str(c.get('recommendation') or '').split()).lower(); L = [str(o.get('label')) for o in c.get('options') or [] if isinstance(o, dict)]
    return max((l for l in L if r.startswith(' '.join(l.split()).lower())), key=len, default=None)


def posted(D, s, c):
    """The card is already in front of him: what readers were asked later does not take it back."""
    import decision_proof as DP
    return any(r.get('D') == D and r.get('SYM') == s and r.get('item') == c.get('item') and DP.qnorm(r.get('question')) == DP.qnorm(c.get('question')) for r in DP.posts().values())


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
        if g is None and read_here(D, s, d, it): pass  # the second good one was built after the one reading
        elif g is None: V.append(f"no reader has said what makes the gap between these options as they stand (judgment_check.py brief {D} {s} {json.dumps(str(it['item']))})")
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


def due(D, s, d, S0=None):
    """[(item, option)] this build's round has to read: what needs a reading and did not need it already in the set it is compared with."""
    old = saved(D, s); was = {_as_typed(it, a) for it, a in to_read(s, S0, old, cards=True)} if S0 else set()
    return [(it, a) for it, a in to_read(s, d, old, cards=True) if not read_here(D, s, d, it) and _as_typed(it, a) not in was]


def unready(D, s, d, names=(), cards=False, T=None):
    """What would send an option's text or figures back after it was read: the checks an option must pass anyway, run on those about to be read."""
    import scoped_finish
    T = [x for x in to_read(s, d, saved(D, s), names, cards) if not read_here(D, s, d, x[0])] if T is None else T; P = []
    B = {id(a): copy.deepcopy(a) for it, a in T if any(a is x for x in it.get('alternatives') or [])}
    if B: scoped_finish.would_fail(D, s, d, list(B.values()))  # all in one call: the booked set is judged once and the options side by side (2026-12-24, VST: 55 calls, 51 s)
    for it, a in T:
        P += [f"{it['item']} / {a.get('aid')}: {w}" for w in _worded(d, it, a) + ((B[id(a)].get('would_fail') or []) if id(a) in B else [])]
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
        for kind in KINDS:
            for a in it.get(kind) or []:
                if not isinstance(a, dict) or not a.get('patch'): continue
                k = (n, a.get('aid')); st = state(d, a)
                if kind == KINDS[1]: need = isinstance(a.get('reading'), dict) and (st == 'changed' or n in names)
                else: need = n in names or st == 'changed' or st == 'unread' and (_as_typed(it, a) not in seen or k in card) or k in card and st == 'holds' and not grade(d, a)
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


def _pair(old, new, labels, na, brief=False):
    """What an input shows now and in the option: the reported quarters, then the rest."""
    if brief and isinstance(new, list) and isinstance(old, list) and len(new) == len(old) and len(labels) >= len(new):  # the model's own list stands once at the end of the brief: only what the option changes is written out (2026-12-29: these lines were half of a brief)
        ch = [i for i in range(len(new)) if new[i] != old[i]]
        return f"model now: its full list is under \"The model's own figures\"\n  this option changes, the rest stays: {', '.join(f'{labels[i]}: {old[i]:g} to {new[i]:g}' for i in ch) or 'nothing'}"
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


PART = 12  # options a reader takes; source: own choice from one timing, 2026-12-28: VST's 37 options took one reader 1,572 s, 42 s each, so 12 take about as long as the step readers started beside it (429 to 613 s)


def counted():
    """Does this thread's plugin count readers side by side as one reading (thread-guard 0.3.147)? With an older one all options go to one reader, as before:
    it would not follow the second, and refuse later what that one asked for."""
    import glob
    F = glob.glob('/root/.claude/plugins/synced/*/thread-guard*/hooks/approach_gate.py')
    return bool(F) and all('brief_(?:options(?:_' in open(f, encoding='utf-8').read() for f in F)


def parts(T):
    """What needs a reading dealt out to readers who work at the same time: an item's options stay with one reader, the longest items first. Each option is
    judged alone and gap, next and missing are asked per item, so no answer needs another part."""
    I = {}
    for it, a in T: I.setdefault(id(it), []).append((it, a))
    G = []
    for x in sorted(I.values(), key=lambda x: -len(x)):
        g = next((g for g in G if len(g) + len(x) <= PART), None)
        if g is None: G.append(list(x))
        else: g += x
    return G


def files(n): return ('brief_options.md', 'option_read.json') if n == 1 else (f'brief_options_{n}.md', f'option_read_{n}.json')


def briefs(D, s, d, names=(), old=None, cards=False, T=None):
    """Writes the briefs for what needs a reading, one a reader: [(its path, the name of the answer's file)]."""
    T = [x for x in to_read(s, d, saved(D, s) if old is None else old, names, cards) if not read_here(D, s, d, x[0])] if T is None else T; G = parts(T) if counted() else [T] if T else []
    return [(brief(D, s, d, T=T, n=n), files(n)[1]) for n, T in enumerate(G, 1)]


def brief(D, s, d, names=(), old=None, cards=False, T=None, n=1):
    """Writes the brief for what needs a reading, or for the options T of it as part n; its path, or None."""
    import linked_inputs as L, pick_write
    T = to_read(s, d, saved(D, s) if old is None else old, names, cards) if T is None else T; no_ = n
    if not T: return None
    RI = L._ri(d); q = RI.get('quarters') or {}; labels = q.get('labels') or []; na = int(q.get('actual') or 0); src = d.get('sources') or []
    import step_check
    X = L._open(D, s, d); B = [ASK.format(step=step_check.STEP, pct=step_check._pct(), grounds=GROUNDS, s=s, D=D, here=HERE, root=RUNS)]; O = {}; Q_ = {}; H = {}; cited = set(); old_ = L.inputs(d); hits = statements(D, s, d)
    for it in _items(d):
        mine = [a for i, a in T if i is it]; n = str(it['item'])
        if not mine: continue
        B.append(f'\n# Item {n}\n{_given(d, n)}')
        for w, k in zip(('listed', 'rejected'), KINDS):
            for b in it.get(k) or []:
                if not isinstance(b, dict) or any(b is a for a in mine): continue
                st = dict(holds='holds', fails='cannot be true').get(state(d, b), 'not judged on the figures as they stand')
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
            B += [f'{_name(S1, k)}:\n  {_pair(old_.get(k), new_.get(k), labels, na, True)}\n' for k in ch] + [f'The multiple is put on: {l}\n' for l in _leg(d, a)]
            held = [k for k in dict.fromkeys(L.of_path(d, p['path']) for p in a['patch']) if k and k not in ch]
            if held: B.append(f"The model already holds these as this option has them: {', '.join(held)}\n")
            left = {b: w for b, w in X.tied(ch + held).items() if b not in ch + held}; tied |= {b: w for b, w in left.items() if b not in tied}
            B.append(f"Tied inputs it leaves alone: {', '.join(left) or 'none listed'}\n")
            cited |= {int(i) for i in re.findall(r'src\s*#?(\d+)', f"{a.get('source')} {a.get('build')}")}
        if tied: B.append('\nWhy they are tied:\n' + ''.join(f"- {b}: {'; '.join(dict.fromkeys(t for v in w.values() for _, t in v))[:300]}\n" for b, w in tied.items()))
        for h in hits.get(n) or []:
            H[h['id']] = dict(item=n, words=h['words'], source=h['source']); p = next((k for k in (f'driver {n}', f'constant {n}', n) if k in old_), n)
            B.append(f"\nStatement {h['id']}\nWords: \"{h['words']}\"\nSource: {h['source']}\nPeriod: {h['period']}\nBooked now: {_show(old_.get(p), labels)}\n")
            cited |= {int(i) for i in re.findall(r'src\s*#?(\d+)', h['source'])}
    B.append("\n# The model's own figures\n" + _model(d, old_, labels))
    B.append(_cited(d, cited)); B.append(step_check.copies(os.path.join(RUNS, D, s), ''.join(B))); B.append(TRY.format(s=s, D=D, here=HERE, runs=RUNS, env=step_check.ENV))
    text = ''.join(B); bid = hashlib.sha256(text.encode()).hexdigest()[:12]; g = os.path.join(RUNS, D, s, 'gate'); os.makedirs(g, exist_ok=True)
    p = os.path.join(g, files(no_)[0]); open(p, 'w').write(text.replace('BRIEF_ID', bid).replace('gate/option_read.json', 'gate/' + files(no_)[1]))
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
        __import__('step_check').lacks(o) + \
        ([] if o.get('verdict') != 'holds' or isinstance(o.get('doubts'), list) else ['doubts ([] when none)']) + \
        ([] if o.get('verdict') != 'holds' or o.get('view') in ('good', 'weak') and _said(o, 'view_why') else ['view (good or weak) or view_why'])


def _said(x, *ks): return all(str(x.get(k) if x.get(k) is not None else '').strip() for k in ks)


def _sourced(D, s, d, a, o, at):
    """What the option takes from its sources that they don't carry (step_check.py; Kilian 2026-12-24, Broadcom's November build), each valued on the option."""
    import step_check as C
    S1 = _with(d, a, at); size = C.sizer(D, s, S1); r = copy.deepcopy(dict(steps=o['steps'], others=o['others'], together=o['together']))
    for x in r['steps'] + r['others'] + [r['together']]: x['effect'] = size(_name_on(d, x.get('input')) or '', x['without']) if x.get('without') is not None else None
    return C.faults(r)


def _place(it, a, v, why):
    """Where an option goes: a failed one leaves the alternatives with its reason; one that is disputed waits there without a target."""
    kind = next(k for k in KINDS if any(x is a for x in it.get(k) or [])); to = KINDS[v == 'fails']
    if v != 'holds':
        for k in ('research_target', 'fv_effect_pct', 'sized', 'plausibility', 'outputs', 'size_error', 'would_fail', 'would_fail_of'): a.pop(k, None)
    if v == 'fails': a['rejected'] = why
    elif kind == KINDS[1]: a.pop('rejected', None)
    if to != kind: it[kind] = [x for x in it[kind] if x is not a]; it.setdefault(to, []).append(a)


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
                if key(d, a) != keys[K]: E.append(f'{K}: changed since the brief was written: put it back as the brief has it, record the answer, then change it'); continue
                if K not in O: continue
                lack = _full(d, O[K])
                if _leg(d, a) and not str(O[K].get('basis') or '').strip(): lack.append('basis')
                if lack: E.append(f"{K}: no {', '.join(lack)}"); continue
                odd = _own_moves(d, a, O[K]['tied_wrong'], at) if O[K]['tied_wrong'] else []
                if odd: E += [f'{K}: {w}' for w in odd]; continue
                late = _moved_since(d, a, B, [_name_on(d, n) for u in O[K]['uses'] for n in u['inputs']] + [_name_on(d, t['input']) for t in O[K]['tied_wrong']])
                if late: L.append(f"{K}: judged on {', '.join(late)} as it was when the brief was written; it has moved since")
                O[K]['unsourced'] = _sourced(at[0], at[1], d, a, O[K], at) if at else []
                todo.append((it, kind, a, O[K]))
    G = A.get('suggested') if isinstance(A.get('suggested'), dict) else {}  # none is dropped without a word
    for i, n in (B.get('suggested') or {}).items():
        if not str(G.get(i) or '').strip(): E.append(f'suggested {i} (item {n}): say missing, the option that is this build, or the fact that rules it out')
        elif str(G[i]).strip().lower() == 'missing' and not M.get(n): E.append(f'suggested {i}: said to be missing, but nothing is named under missing for item {n}')
        else: L.append(f'{n}: suggested {i}: {G[i]}')
    E += [f'{K}: no longer in the set: put it back as the brief has it, record the answer, then drop it' for K in keys if K not in found]
    for it in _items(d) if not E else []:  # the answer about the whole item fits what the reader found
        n = str(it['item']); mine = {id(a): o for i_, _, a, o in todo if i_ is it}
        if n not in items: continue
        v = [(mine[id(a)]['view'] if mine[id(a)]['verdict'] == 'holds' and not mine[id(a)]['tied_wrong'] and not mine[id(a)]['unsourced'] else '') if id(a) in mine else (grade(d, a) or {}).get('view') for a in _alts(it) if a.get('patch') and not _kept(d, it, a) and (id(a) in mine or a in _listed(it))]
        two = v.count('good') + (K_[n]['view'] == 'good') > 1; g, x = W_['gap'].get(n), W_['next'].get(n)
        if two and not (isinstance(g, dict) and _said(g, 'cause', 'why') and isinstance(g.get('open'), bool)): E.append(f'gap: item {n} has two or more good ones (the booked figures count): say what makes the gap: cause, open (true or false), why')
        if not two and not (isinstance(x, dict) and _said(x, 'build') and isinstance(x.get('none'), str)): E.append(f'next: item {n} has fewer than two good ones: say what a good one would be built from (build), and none ("" unless nothing further can be built)')
        elif not two and x['none'].strip() and not _said(x, 'reopens'): E.append(f'next: item {n}: nothing further can be built today: say what new evidence reopens it (reopens)')
    if E: return [], E
    for it, kind, a, o in todo:
        bad = [f"{t['input']} would be wrong and is left alone{' in ' + ', '.join(map(str, t['quarters'])) if t.get('quarters') else ''}: it needs {t['needs']} ({t['why']})" for t in o['tied_wrong']]
        bad += [f"its sources don't carry it: {x}" for x in o['unsourced']]
        v = 'fails' if o['verdict'] == 'fails' or bad else 'holds'; why = ' '.join([str(o['why']).strip()] + (['What fails it: ' + '; '.join(bad) + '.'] if bad else []))
        if a.get('reading'): a.setdefault('read_before', []).append(a['reading'])
        uses = [dict(u, inputs=[_name_on(d, n) for n in u['inputs']]) for u in o['uses']]; names = [n for u in uses for n in u['inputs']] + [_name_on(d, t['input']) for t in o['tied_wrong']]
        a['reading'] = dict({k: o.get(k) for k in ('needs', 'for', 'against', 'basis', 'tied_wrong', 'ruled_out', 'doubts', 'steps', 'others', 'together')}, uses=uses, said=_wording(a.get('build')), verdict=v, why=why, of=key(d, a), facts=_sha([_figures(a), _known(d)]),
                            rests=_held(d, a, names), patch=copy.deepcopy(a['patch']), booked=_copied(d, a), utc=now)
        if v == 'holds': a['reading'].update({k: o[k] for k in ('view', 'view_why')}, beside=_fixed(d, [p['path'] for p in _numbers(a)]))
        v = state(d, a); _place(it, a, v, why)
        L.append(f"{it['item']}: {str(a.get('build'))[:80]}: {v}. {why}" + (f" Doubts to weigh in the recommendation: {'; '.join(map(str, o['doubts']))}" if v == 'holds' and o.get('doubts') else '') + (f" As a view: {o['view']}. {o['view_why']}" if v == 'holds' else ''))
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
        L += [f"{n}: a good view that is not listed, the reader says: {m['build']} (cause: {m['cause']}). {CLOSE}" for m in M[n]]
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
    L, E = put(d, A, B, _now(), (D, s))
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
    V = []; old = None; keep_read(D, s, d)
    for it in _items(d):
        n = str(it['item'])
        for a in it.get('rejected_alternatives') or []:
            if isinstance(a, dict) and isinstance(a.get('reading'), dict) and state(d, a) == 'changed':
                V.append((n, f"\"{str(a.get('build'))[:70]}\" was rejected on a reading made before its figures, the reported quarters or the guidance changed: {f'put it back as it was read, or leave it out: one reading a build' if read_here(D, s, d, it) else f'read it again (judgment_check.py brief {D} {s})'}"))
        X = _missing(it)
        if X:
            if old is None: old = gated(D, s) or {}
            if not old or _own(old, it, _reported(d)) != _own(d, it): V.append((n, 'booked while the reader names a good view that is not listed: ' + '; '.join(str(m.get('build') if isinstance(m, dict) else m) for m in X) + '. ' + CLOSE + ''))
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
    keep_read(D, s, d); it = next((x for x in _items(d) if hit in (x.get('hit_rulings') or {})), None)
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
    if why: sys.exit(f'REFUSED (RULES 51): {why}.')
    A = {a.get('aid'): a for it in _items(d) if str(it['item']) == str(c.get('item')) for a in _alts(it)}
    c['status'] = WITHDRAWN; c['withdrawn_options'] = {str(o.get('label')): A[o['alt']]['reading']['why'] for o in c['options'] if isinstance(o, dict) and (A.get(o.get('alt'), {}).get('reading') or {}).get('verdict') == 'fails'}
    c['withdrawn_utc'] = _now(); _save(p, d, raw)
    return f"CLOSED card {n} ({c.get('item')}): {WITHDRAWN}.\n" + '\n'.join(f'- {l}: {w}' for l, w in c['withdrawn_options'].items())
