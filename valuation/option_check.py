"""No decision card offers Kilian an option the project itself refuses once he picks it (RULES 51; coordinator's ask 2026-12-22: Broadcom's
second optics option fell 9.2% at a year's turn, which the forecast check refuses; design reviewed, RULES 66).

A posted card carries only words, so what a pick would book is read from the model set, never guessed from the words: the set card whose
rendering is the posted card (decision_proof.render: same question, same labels) links every option to its build. posted() then asks:
  - does every quoted research target (12m) belong to that option, sized on the set as it stands now;
  - does any option carry a number the forecast check or a shared-figure check refuses (scoped_finish.would_fail);
  - has an independent reader held every option on the figures as they stand (option_read.problems, RULES 51 i),
    and is it a choice for him at all (option_read.choice_problems);
  - when the card is about live figures that already fail, does the card say so. Keeping what is live is never refused for it.
A card that moves a research target (12m) and has no set card is refused: nobody can say what a pick on it would book.
A finished round put live against what is live now is judged on that round's own set.

How each problem reads (thread-guard card_pair.py sorts by it, 2026-12-24: no check may leave a card stuck): "WRONG FIGURE: ..." is a figure
that can't go, and every other one starts with "[id] " and one line of what was found, then an indented line of what to do about it. The
figures are compared first and always, whatever else is wrong with the card.

thread-guard card_check.py calls posted() from this folder at every decision card. Nothing is written, no model is re-run.
Tests: test_option_check.py
"""
import concurrent.futures as cf, json, os, re, signal, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
LIMIT = 100  # seconds, under the hook's own limit of 120 in hooks.json: it ends in a refusal that names the command, never in a pass
SIZE = f'python3 {HERE}/judgment_check.py size'
ROUTE = (f'Put the choice in the name\'s model set (each name\'s, when it covers several): an item in judgment_alternatives whose alternatives '
         f'each carry their patch, and a card in judgment_calls_for_kilian linking each option to one (`alt`) or marking it `booked: true`. '
         f'Run {SIZE} D SYM, then post what python3 {HERE}/decision_proof.py render D SYM N prints')


class Late(BaseException):
    """The time is up. No Exception: the checks inside catch those as one check's failure and would run on past the hook's limit."""


def _sets(sym):
    def read(p):
        try:
            with open(p) as f: return json.load(f)
        except (OSError, ValueError): return None
    try: days = sorted((d for d in os.listdir(RUNS) if d.startswith('20')), reverse=True)  # newest round first
    except OSError: return
    n = 16  # rounds read side by side; source: the shared folder answers one at a time in 0.02 to 0.07 s, and 200 days took 3.5 s (2026-12-25)
    with cf.ThreadPoolExecutor(n) as ex:
        for i in range(0, len(days), n):
            P = [os.path.join(RUNS, d, sym, 'supervisor.json') for d in days[i:i + n]]
            yield from ((d, p, j) for d, p, j in zip(days[i:i + n], P, ex.map(read, P)) if j is not None)


def set_card(sym, question, labels):
    """(D, path, set, card) of the set card this posted card renders, newest round first, or None. decision_proof.match_post's rule; the
    words are compared before the builds are read, so a card with no set card is told so at once."""
    import decision_proof as DP
    q = DP.qnorm(f'{sym}: {question}'); want = sorted(map(DP.norm, labels))
    for D, p, d in _sets(sym):
        for c in d.get('judgment_calls_for_kilian') or []:
            if not isinstance(c, dict) or sorted(DP.norm(o.get('label')) for o in c.get('options') or [] if isinstance(o, dict)) != want: continue
            q_, _, P = DP.render(d, sym, c)
            if DP.qnorm(q_) == q: return D, p, d, c, P
    return None


def _named(question, texts, TL):
    """(names, the question without its number and "SYM:")."""
    import decision_proof as DP
    q = DP.qnorm(question); m = re.match(r'([A-Z][A-Z.]{0,5}):\s*', q)
    if m and m.group(1) in TL.NAMES: return [m.group(1)], q[m.end():]
    return TL.names_in(q + '\n' + '\n'.join(texts), TL.NAMES), q


def _sized(sym, D, p, d, c, figs, size):
    """Compares the quoted figures {label: [figure]} with what this set card's options are sized at: a figure that is its option's is taken off
    the list. size {label: {name: research target (12m)}} takes those. Returns the problem of the quoted options sized on an older set, [] or one."""
    import decision_proof as DP, judgment_check as JC, model_engine as ME
    h = ME.set_hash(p); base = d.get('judgment_alternatives_sized') or {}; stale = []
    A = {a.get('aid'): a for a in (JC._items(d).get(str(c.get('item'))) or {}).get('alternatives') or []}
    for o in c.get('options') or []:
        if not isinstance(o, dict) or DP.norm(o.get('label')) not in figs: continue
        lab = DP.norm(o.get('label')); keep = o.get('booked') is True and not o.get('alt'); a = None if keep else A.get(o.get('alt'))
        if not keep and a is None: continue   # linked to no build: a figure quoted on it stands for nothing, and stays on the list
        v, of = (a.get('research_target'), (a.get('sized') or {}).get('set_hash')) if a else (base.get('base_target'), base.get('set_hash'))
        if of != h:
            if figs[lab]: stale.append(str(o.get('label'))); figs[lab] = []
            continue
        size.setdefault(lab, {})[sym] = v
        figs[lab] = [f for f in figs[lab] if not (isinstance(v, (int, float)) and _shown(f, v))]
    return [f'WRONG FIGURE: {sym}: the model changed after {", ".join(map(repr, stale))} was sized: run {SIZE} {D} {sym}, then take the card\'s figures from the new rendering, or take the figure off the card. If it stays unsized, its driver is a minor one now and needs no card'] if stale else []


def _line(x): return ' '.join(str(x).split())


def _model(sym, D, d, c, context):
    """What the model checks have against one set card."""
    import decision_proof as DP, judgment_check as JC, scoped_finish as SF
    labels = [str(o.get('label') or '') for o in c.get('options') or [] if isinstance(o, dict)]; P = []
    for x in map(_line, JC._unbookable(D, sym, d, c)):
        lab = max((l for l in labels if x.startswith(f'{_line(l)}: ')), key=len, default=None)
        P.append(f'[refused{":" + lab if lab else ""}] {sym}: {x}\n    Rebuild the option from what drives the figure, or drop it.')
    for k, t, s in SF.known_failures(D, sym, d, c):
        if not s: P.append(f'[live-fails] {sym}: {_line(k)}: {_line(t)}\n    The live figures this card is about already fail and the card hides it. Write a plain sentence for it in the set card\'s `known_failures` under that key and put the same sentence in the context message.')
        elif DP.norm(s).lower() not in DP.norm(context).lower():
            P.append(f'[live-fails] {sym}: {_line(k)}: {_line(t)}\n    {sym}: the context message leaves out the known problem of the live figures. Put this sentence in the context message: "{_line(s)}"')
    return P


def _same_question(sym, q, labels):
    """(D, path, set, card) of the card in the name's newest round that asks this question with other options, or None."""
    import decision_proof as DP
    for D, p, d in _sets(sym):
        for c in d.get('judgment_calls_for_kilian') or []:
            if not isinstance(c, dict) or DP.qnorm(f'{sym}: {c.get("question") or ""}') != DP.qnorm(f'{sym}: {q}'): continue
            if {DP.norm(o.get('label')) for o in c.get('options') or [] if isinstance(o, dict)} & {DP.norm(l) for l in labels}: return D, p, d, c
        return None


def _shown(f, v):
    """The quoted figure is v at the decimals it is printed with."""
    n = f['shown'].replace(',', ''); return f"{v:.{len(n.partition('.')[2])}f}" == n


def _swapped(text, fs, size, TL):
    """On an option that names each of its companies once and quotes one figure for each: the figures in the names' order, or why not."""
    at = {s: [m.start() for m in re.finditer(r'(?<![\w&])(?:' + re.escape(s) + '|' + TL.NAMES.get(s, re.escape(s)) + r')(?![\w&])', text)] for s in size}
    if len(size) < 2 or len(fs) != len(size) or any(len(x) != 1 for x in at.values()): return []
    return [f'${f["shown"]} stands for {s}, whose own figure on this option is ${size[s]:.2f}' for s, f in zip(sorted(at, key=at.get), fs)
            if isinstance(size[s], (int, float)) and not _shown(f, size[s])]


def _round_live(names, fig, label):
    """A finished round put live: (True, problems) when the quoted figure is the newest round's own sized target of one of the names."""
    import forecast_lint, model_engine as ME
    for s in names:
        for D, p, d in _sets(s):
            b = d.get('judgment_alternatives_sized') or {}
            if not isinstance(b.get('base_target'), (int, float)) or not _shown(fig, b['base_target']): break
            if b.get('set_hash') != ME.set_hash(p): return True, [f'WRONG FIGURE: {s}: the {D} round changed after it was sized: run {SIZE} {D} {s}, then take the figure from it']
            return True, [f"[refused:{label}] {s}: the {D} round itself fails the forecast check: [{f['rule']}] {f['where']}: {_line(f['why'])}" for f in forecast_lint.round_fail(D, s, sup=d)]
    return False, []


class Found(list):
    """The problems so far. compared: were the quoted figures held against the model set? posted() fills it as it goes, so a check that
    then fails or runs out of time loses nothing that was found."""
    compared = False


def posted(inp, context, TL, P=None):
    """Why this decision card cannot go out as it is, [] when it can. TL: thread-guard's target_label_check, whose reader finds the quoted targets."""
    import decision_proof as DP
    P = Found() if P is None else P
    opts = [o for o in inp.get('options') or [] if isinstance(o, dict)]; labels = [str(o.get('label') or '') for o in opts]
    texts = [f"{o.get('label') or ''}: {o.get('consequence') or ''}" for o in opts]
    F = [[] if TL.NO_MODEL_CHANGE.search(t) else [f for f in TL.options(t) if f] for t in texts]
    keeps = lambda f: f['unchanged'] or f['pct'] == 0
    if all(keeps(f) for fs in F for f in fs): return P  # no option moves a research target (12m)
    names, q = _named(str(inp.get('question') or ''), texts, TL)
    found = [(s, *m) for s in names for m in [set_card(s, q, labels)] if m]
    other = [(s, *m) for s in names for m in [_same_question(s, q, labels)] if m] if not found else []
    if not found and not other:
        moves = [(f, l) for fs, l in zip(F, labels) for f in fs if not keeps(f)]
        if len(moves) == 1 and moves[0][0]['round']:
            ok, R = _round_live(names, *moves[0])
            if ok: P += R; return P
        P.append(f'[no-model-set] this card is in no model set, so nobody can say what a pick would book.\n    {ROUTE}.'); return P
    figs = {DP.norm(l): list(fs) for l, fs in zip(labels, F)}; size = {}; stale = []
    for s, D, p, d, c, *_ in found or other: stale += _sized(s, D, p, d, c, figs, size)
    P.compared = True; P += stale
    held = {DP.norm(o.get('label')) for x in found or other for o in x[4].get('options') or [] if isinstance(o, dict)}
    wrong = [f'WRONG FIGURE: option "{l}": ${f["shown"]} is not what this option is sized at in the set of {", ".join(x[0] for x in found or other)}: take the figure from the rendering, or take it off the card' for l, fs in figs.items() if l in held for f in fs]
    if not stale and not wrong: wrong = [f'WRONG FIGURE: option "{l}": {x}' for l, t, fs in zip(labels, texts, F) for x in _swapped(t, fs, size.get(DP.norm(l)) or {}, TL)]
    P += wrong
    has = [{DP.norm(o.get('label')): str(o.get('label')) for o in x[4].get('options') or [] if isinstance(o, dict)} for x in other]
    unknown = [l for l in labels if any(DP.norm(l) not in h for h in has)]   # each name's set has to hold it
    left = dict.fromkeys(v for h in has for k, v in h.items() if k not in map(DP.norm, labels))
    if other and unknown: P.append(f'[other-options] the set card of {", ".join(x[0] for x in other)} that asks this question has other options than: {"; ".join(unknown)}\n    {ROUTE}.')
    elif left:   # every option here is the set's own, compared and checked below
        P.append(f'[fewer-options] this card leaves out: {"; ".join(left)}\n    Put the option back, or take it off the set card too, then post its rendering.')
    said = '\n'.join([context or '', str(inp.get('question') or ''), str(inp.get('reason') or ''), *texts])
    for s, D, p, d, c, *broken in found or other:   # an option of the set that isn't on this card needs no check
        P += [f'[set-card] {s}: {_line(x)}\n    Put the set card right, then post its rendering.' for x in (broken or [[]])[0]]
        P += [x for x in _model(s, D, d, c, said) for lab in [re.match(r'\[refused:(.*?)\] ', x)] if not lab or DP.norm(lab[1]) in map(DP.norm, labels)]
    return P


def check(inp, context, TL):
    """posted(), where an error or a run past LIMIT refuses too: a check that could not run is no pass."""
    def late(*_): raise Late(f'not finished in {LIMIT} seconds')
    old = signal.signal(signal.SIGALRM, late); signal.alarm(LIMIT); P = Found()
    try: posted(inp, context, TL, P)
    except (Exception, SystemExit, Late) as e:
        P.append(f'[{"checks-unfinished" if P.compared else "not-compared"}] the options could not be checked ({type(e).__name__}: {_line(e)})\n    Run {SIZE} D SYM, which stores the result, then send the card again.')
    finally: signal.alarm(0); signal.signal(signal.SIGALRM, old)
    return list(P)
