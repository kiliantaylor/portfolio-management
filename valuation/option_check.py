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

thread-guard card_check.py calls posted() from this folder at every decision card. Nothing is written, no model is re-run.
Tests: test_option_check.py
"""
import glob, json, os, re, signal, sys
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
    for p in sorted(glob.glob(os.path.join(RUNS, '20*', sym, 'supervisor.json')), reverse=True):  # newest round first
        try: yield p.split(os.sep)[-3], p, json.load(open(p))  # source: the folder layout, runs/<day>/<name>/supervisor.json
        except (OSError, ValueError): continue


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


def _judge(sym, D, p, d, c, figs, context, size):
    """Problems of one set card; figs {label: [quoted figure]} of its options; a figure that is this card's is taken off the list.
    size {label: {name: research target (12m)}} takes what each option is sized at."""
    import decision_proof as DP, judgment_check as JC, model_engine as ME, scoped_finish as SF
    h = ME.set_hash(p); P = []; base = d.get('judgment_alternatives_sized') or {}; stale = []
    A = {a.get('aid'): a for a in (JC._items(d).get(str(c.get('item'))) or {}).get('alternatives') or []}
    for o in c.get('options') or []:
        lab = DP.norm(o.get('label')); a = None if o.get('booked') is True and not o.get('alt') else A.get(o.get('alt'))
        v, of = (a.get('research_target'), (a.get('sized') or {}).get('set_hash')) if a else (base.get('base_target'), base.get('set_hash'))
        if of != h: stale.append(str(o.get('label'))); continue
        size.setdefault(lab, {})[sym] = v
        figs[lab] = [f for f in figs.get(lab) or [] if not (isinstance(v, (int, float)) and _shown(f, v))]
    if stale: return [f'{sym}: the model changed after {", ".join(map(repr, stale))} was sized: run {SIZE} {D} {sym}, then take the card\'s figures from the new rendering. If it stays unsized, its driver is a minor one now and needs no card']
    P += [f'{sym}: {x}' for x in JC._unbookable(D, sym, d, c)]
    P += [f'{sym}: the live figures this card is about already fail ({k}: {t[:300]}) and the card hides it. Write a plain sentence for it in the set '
          f'card\'s `known_failures` under that key and put the same sentence in the context message' if not s else
          f'{sym}: the context message leaves out the known problem of the live figures: "{s}"'
          for k, t, s in SF.known_failures(D, sym, d, c) if not s or DP.norm(s).lower() not in DP.norm(context).lower()]
    return P


def _shown(f, v):
    """The quoted figure is v at the decimals it is printed with."""
    n = f['shown'].replace(',', ''); return f"{v:.{len(n.partition('.')[2])}f}" == n


def _swapped(text, fs, size, TL):
    """On an option that names each of its companies once and quotes one figure for each: the figures in the names' order, or why not."""
    at = {s: [m.start() for m in re.finditer(r'(?<![\w&])(?:' + re.escape(s) + '|' + TL.NAMES.get(s, re.escape(s)) + r')(?![\w&])', text)] for s in size}
    if len(size) < 2 or len(fs) != len(size) or any(len(x) != 1 for x in at.values()): return []
    return [f'${f["shown"]} stands for {s}, whose own figure on this option is ${size[s]:.2f}' for s, f in zip(sorted(at, key=at.get), fs)
            if isinstance(size[s], (int, float)) and not _shown(f, size[s])]


def _round_live(names, fig, TL):
    """A finished round put live: (True, problems) when the quoted figure is the newest round's own sized target of one of the names."""
    import forecast_lint, model_engine as ME
    for s in names:
        for D, p, d in _sets(s):
            b = d.get('judgment_alternatives_sized') or {}
            if not isinstance(b.get('base_target'), (int, float)) or not _shown(fig, b['base_target']): break
            if b.get('set_hash') != ME.set_hash(p): return True, [f'{s}: the {D} round changed after it was sized: run {SIZE} {D} {s}, then take the figure from it']
            return True, [f"{s}: the {D} round itself fails the forecast check: [{f['rule']}] {f['where']}: {str(f['why'])[:300]}" for f in forecast_lint.round_fail(D, s, sup=d)]
    return False, []


def posted(inp, context, TL):
    """Why this decision card cannot go out, [] when it can. TL: thread-guard's target_label_check, whose reader finds the quoted targets."""
    import decision_proof as DP
    opts = [o for o in inp.get('options') or [] if isinstance(o, dict)]; labels = [str(o.get('label') or '') for o in opts]
    texts = [f"{o.get('label') or ''}: {o.get('consequence') or ''}" for o in opts]
    F = [[] if TL.NO_MODEL_CHANGE.search(t) else [f for f in TL.options(t) if f] for t in texts]
    keeps = lambda f: f['unchanged'] or f['pct'] == 0
    if all(keeps(f) for fs in F for f in fs): return []  # no option moves a research target (12m)
    names, q = _named(str(inp.get('question') or ''), texts, TL)
    found = [(s, *m) for s in names for m in [set_card(s, q, labels)] if m]
    if not found:
        moves = [f for fs in F for f in fs if not keeps(f)]
        if len(moves) == 1 and moves[0]['round']:
            ok, P = _round_live(names, moves[0], TL)
            if ok: return P
        return [f'this card is in no model set, so nobody can say what a pick would book. {ROUTE}']
    figs = {DP.norm(l): list(fs) for l, fs in zip(labels, F)}; P = []; size = {}
    for s, D, p, d, c, broken in found:
        P += [f'{s}: {x}' for x in broken] or _judge(s, D, p, d, c, figs, '\n'.join([context or '', str(inp.get('question') or ''), str(inp.get('reason') or ''), *texts]), size)
    if not P: P = [f'option "{l}": ${f["shown"]} is not what this option is sized at in the set of {", ".join(x[0] for x in found)}: take the figure from the rendering' for l, fs in figs.items() for f in fs]
    if not P: P = [f'option "{l}": {x}' for l, t, fs in zip(labels, texts, F) for x in _swapped(t, fs, size.get(DP.norm(l)) or {}, TL)]
    return P


def check(inp, context, TL):
    """posted(), where an error or a run past LIMIT refuses too: a check that could not run is no pass."""
    def late(*_): raise Late(f'not finished in {LIMIT} seconds')
    old = signal.signal(signal.SIGALRM, late); signal.alarm(LIMIT)
    try: return posted(inp, context, TL)
    except (Exception, SystemExit, Late) as e:
        return [f'the options could not be checked ({type(e).__name__}: {str(e)[:300]}). Run {SIZE} D SYM, which stores the result, then send the card again']
    finally: signal.alarm(0); signal.signal(signal.SIGALRM, old)
