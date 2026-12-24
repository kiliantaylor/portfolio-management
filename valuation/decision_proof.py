"""Prove "Kilian decided this" from records no session writes, and that the set books exactly what he tapped.

Why (Kilian 2026-12-21, after a zero-move stop was "pinned" to him on any text holding a message id: "no, this didn't work
because you started lying anyways", "why are you trying stuff that already failed"): every check that accepted "Kilian decided
this" trusted an id the session wrote. Longer reasons, id formats and reviewers reading the session's reason all trusted session
text, so none of them is used here. Design reviewed by the approach reviewer (RULES 66), 18 rounds, verdict sound.

Sources (never a file a session writes by hand; the thread-guard hook kilian_log.py writes them and refuses hand writes):
  - his messages, the decision cards and his taps, as the SERVER returned them to a read tool in this container:
    /tmp/thread-guard-log/kilian_messages.jsonl and kilian_cards.jsonl. Fixed paths: KILIAN_LOG / THREAD_GUARD_LOG_DIR in the
    caller's environment are ignored (the session sets that environment; the hook runs in the harness's), and so is the shared
    thread-guard/kilian_messages.jsonl (a session wrote it on 12-17).
  - the build snapshot of each model card, taken by the hook when the card was posted (request_decision), from the set as it
    was then: thread-guard/card_posts.jsonl in the project folder (shared, because his tap is usually recorded by a later
    session). First row per card id wins.

1. render D SYM N: the one way a set card is posted. question "SYM: " + card_question (or question); labels = the option labels
   unchanged. Refused: a label over request_decision's 40-byte limit (its schema), two equal labels, an option with no build
   (no linked alternative and not booked), an option that patches a coupled item without carrying its own inputs.
2. pick_proof: the server's card under that id has the snapshot's question and labels, the set card still renders to them, and
   his latest tap (chosen_by = the author_id the server gives his own messages) is the option `chose`. No typed route: a typed
   answer gets a one-tap card.
3. replay: from the snapshot's `before` (the booked figures he saw, on the booked basis: a re-marked leg's booked_value, so a close
   never matters), apply the proven picks in the order of his taps (server times): copied elements follow the replayed booked
   series (alt_base's copy rule), re-marked patches use their struck_value, picked coupled inputs first, then coupled items whose
   leg or inputs moved are derived as fixed + sum(coef x booked leg). Chained cards: a later card's `before` must equal the state
   with or without the earlier picks on each shared element; a third value is an outside edit, and an earlier pick on it can no
   longer be recorded as his (re-post the card, or mark it superseded with cite_proof).
4. book D SYM N --card ID: the option as posted goes into the set through pick_write.py, the step that sized it; the result must hold
   what replay derives, or nothing is saved; then the figures that follow it (growth factor, derived drivers, the name's self-funded
   share), the record, and size. The check trusts none of it.
5. record_problems: run by judgment_check at gate/finish (cards decided now but not in the base round) and by routines/precommit.py
   (records added vs HEAD). Kilian-pick records need pick_proof and set == replay; superseded / withdrawn records
   need cite_proof (his tapped card or his message in the server record; a quote, if given, is whole clauses of it); zero_move
   self-decisions are accepted on recomputation (zero_move.py). Every refusal is logged to thread-guard/decision_proof_refusals.jsonl.
CLI:
  python3 decision_proof.py render D SYM N
  python3 decision_proof.py book D SYM N --card CARD_ID
  python3 decision_proof.py check D SYM            (the round's new records against its base round)
Tests: python3 valuation/test_decision_proof.py
"""
import copy, datetime as dt, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path: sys.path.insert(0, HERE)
RUNS = os.path.join(HERE, 'runs')
HOOK_DIR = '/tmp/thread-guard-log'  # fixed on purpose: see the docstring
MSGS = os.path.join(HOOK_DIR, 'kilian_messages.jsonl')
CARDS = os.path.join(HOOK_DIR, 'kilian_cards.jsonl')
POSTS = os.path.join(ROOT, 'thread-guard', 'card_posts.jsonl')
REFUSALS = os.path.join(ROOT, 'thread-guard', 'decision_proof_refusals.jsonl')
LABEL_BYTES = 40  # source: the request_decision tool schema, "a label of at most 40 bytes"
READ_FIX = ('read the card\'s thread with mcp__hearthbot__read_thread (newest first) so the server\'s copy of the card and his tap '
            'is captured in this container, then run this again')
SRC = dict(msgs=MSGS, cards=CARDS, posts=POSTS)  # tests point these at fixtures through set_sources(), never the environment


def set_sources(**kw): SRC.update(kw)


def _jsonl(p):
    out = []
    try:
        for l in open(p, encoding='utf-8'):
            try: out.append(json.loads(l))
            except ValueError: pass
    except OSError: pass
    return out


# the card number every request_decision question must open with (thread-guard card_number_check.py LEAD, RULES 48): not part of
# a card's identity, so "1. TST: Revenue path?" is the card "TST: Revenue path?"
NUM_LEAD = re.compile(r'^\s*(?:\*\*)?(?:[Cc]ard\s*)?#?\d{1,2}\s*(?:\*\*)?\s*(?:[.:)\-\u2013]|\s+-)\s*(?=\S)')


def qnorm(t):
    return norm(NUM_LEAD.sub('', norm(t), count=1))


def norm(t):
    t = re.sub(r'[\u2018\u2019]', "'", re.sub(r'[\u201c\u201d]', '"', str(t or '')))
    return re.sub(r'\s+', ' ', t).strip()


def server():
    """What the server returned in this container: {msgs: {id: row}, cards: {id: row}, taps: {card id: [rows]}, members: set}."""
    msgs = {r['id']: r for r in _jsonl(SRC['msgs']) if r.get('id')}
    members = {r['author_id'] for r in msgs.values() if r.get('author_id')}
    cards, taps = {}, {}
    for r in _jsonl(SRC['cards']):
        if r.get('kind') == 'card' and r.get('id'): cards.setdefault(r['id'], r)
        elif r.get('kind') == 'tap' and r.get('decision_id'): taps.setdefault(r['decision_id'], {})[r.get('id') or r.get('at')] = r
    return dict(msgs=msgs, cards=cards, taps={k: sorted(v.values(), key=lambda r: str(r.get('at'))) for k, v in taps.items()}, members=members)


def posts():
    """{card id: snapshot row}: the first row for each card wins (a later row cannot replace it)."""
    out = {}
    for r in _jsonl(SRC['posts']):
        if r.get('matched') is False: continue  # a posted card that rendered no set card: never a snapshot
        if r.get('card') and r['card'] not in out: out[r['card']] = r
    return out


def unmatched_posts(sym):
    """Cards posted that rendered no set card, recorded against sym (or unattributed, SYM null, when sym is None): recorded so a
    close cannot read 'never put to him' from a missing snapshot."""
    return [r for r in _jsonl(SRC['posts']) if r.get('matched') is False and r.get('SYM') == sym]


# ------------------------------------------------------------------------------------------------ set helpers
def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def _set_path(D, s): return os.path.join(RUNS, D, s, 'supervisor.json')
def _RI(d): return ((d or {}).get('model') or {}).get('reconciled_inputs') or {}
def _cards(d): return [c for c in (d or {}).get('judgment_calls_for_kilian') or []]


def _alt(d, item, aid):
    for it in (d or {}).get('judgment_alternatives') or []:
        if str(it.get('item')) == str(item):
            for a in it.get('alternatives') or []:
                if str(a.get('aid')) == str(aid): return a
    return None


def _spec_coupled(sym):
    try: return (json.load(open(os.path.join(HERE, 'data', 'multiple_remark.json'))).get('coupled') or {}).get(sym) or []
    except (OSError, ValueError): return []


def _parent(path):
    if '.' not in path: return None
    a, k = path.rsplit('.', 1)
    return (a, k) if k and '[' not in k else None


def _get(RI, path):
    import alt_base
    return alt_base._get(RI, path)


def booked_get(RI, path):
    """The booked figure at a patch path: a re-marked field reads its re-mark block's booked_value (a close never changes it)."""
    pk = _parent(path)
    if pk:
        node = _get(RI, pk[0])
        if isinstance(node, dict) and isinstance(node.get(pk[1]), (int, float)):
            import multiple_remark as MR
            return MR.booked_of(node, pk[1])
    v = _get(RI, path)
    return copy.deepcopy(v)


def _coupled_targets(RI, sym):
    """{patch-path parent: coupled spec} for the coupled items of SYM present in this set."""
    import multiple_remark as MR
    out = {}
    for c in _spec_coupled(sym):
        node, fld = MR.coupled_node(RI, c)
        if node is None: continue
        coll = 'adjustments' if c.get('kind', 'adjustment') == 'adjustment' else 'segments'
        out[(coll, node.get('name'), fld)] = c
    return out


def k_unsaid(d, sym, label, alt):
    """An option that writes a re-marked multiple says what it decides about the multiple's k before its card is posted (2026-12-23)."""
    import multiple_remark as MR
    spec = _j(MR.SPEC, {}); return [x for l in MR.k_legs(spec, d, sym, alt) for x in [MR.k_says(spec, sym, l, label, alt.get('k'))] if x]


def builds(d, sym, c):
    """{label: {'keep': True} | {'alt': whole alternative}}, problems."""
    out, P = {}, []
    import pick_write
    for o in c.get('options') or []:
        if not isinstance(o, dict): continue
        lab = str(o.get('label') or '')
        a = _alt(d, c.get('item'), o.get('alt')) if o.get('alt') else None
        if a and a.get('patch'):
            if a.get('rebuild'): P.append(f"option {lab!r} was {a['rebuild']}")  # pick_write.outdate
            inp, cp = pick_write.coupled_inputs(_RI(d), _spec_coupled(sym), a); P += [f'option {lab!r} {x}' for x in cp]
            P += [f'option {lab!r} types {x}, which carries the growth factor, without saying what it was before it: growth = {{pre}} or {{not_carried: why}} on that patch' for x in pick_write.undeclared(d, a)]
            P += k_unsaid(d, sym, lab, a)
            if inp: a = dict(a, coupled=inp)  # what the pick changes in the item, on the snapshot, so its proof derives the same item
            try:
                import judgment_check as JC
                W = copy.deepcopy(_RI(d)); JC.apply_patches(W, copy.deepcopy(a['patch']))
                if all(booked_get(W, pt['path']) == booked_get(_RI(d), pt['path']) for pt in a['patch']):
                    P.append(f'option {lab!r} changes nothing on the set (its build equals the booked one): drop it or fix its build')
            except Exception as e: P.append(f'option {lab!r}: its build cannot be applied ({str(e)[:120]})')
            out[lab] = dict(alt=copy.deepcopy(a))
        elif o.get('booked') is True and not o.get('alt'): out[lab] = dict(keep=True)
        else: P.append(f'option {lab!r} has no build (no linked alternative with a patch, and not the booked option): link it first')
    return out, P


def render(d, sym, c):
    """(question, labels, problems): the one rendering of a set card as a decision card."""
    q = f"{sym}: {norm(c.get('card_question') or c.get('question'))}"
    labs = [str(o.get('label') or '') for o in c.get('options') or [] if isinstance(o, dict)]
    P = [f'label {l!r} is {len(l.encode())} bytes; request_decision allows {LABEL_BYTES}: shorten the set label (never cut)'
         for l in labs if len(l.encode()) > LABEL_BYTES]
    if len(set(map(norm, labs))) != len(labs): P.append('two options share a label')
    if not labs: P.append('the card has no options')
    P += builds(d, sym, c)[1]
    return q, labs, P


def series_key(path):
    """The series a patch path sets: a slice ([a:b]) or one element ([n]) of a series is keyed on the whole series, so options
    patching overlapping slices or single elements of one series (AMAT gm [4:8] / [8:12]; AMZN quarters[7]) compare and write
    the same figures; which elements count is the card's mask (_mask), never the whole series."""
    return re.sub(r'\[\d*:\d*\]$|\[-?\d+\]$', '', str(path))


def _path_idx(path, n):
    """The element indexes a patch path sets in a series of length n, or None for the whole figure."""
    m = re.search(r'\[(\d*):(\d*)\]$', str(path))
    if m: return set(range(int(m.group(1) or 0), int(m.group(2)) if m.group(2) else n))
    m = re.search(r'\[(-?\d+)\]$', str(path))
    if m: j = int(m.group(1)); return {j % n if n else j}
    return None


def _mask(post, key):
    """The elements of series `key` that any option of the card patches (per element, design 4): None = the whole figure."""
    v = (post.get('before') or {}).get(key); n = len(v) if isinstance(v, list) else 0
    out = set()
    for b in (post.get('options') or {}).values():
        for pt in (b.get('alt') or {}).get('patch') or []:
            if series_key(pt.get('path')) != key: continue
            ix = _path_idx(pt['path'], n) if isinstance(v, list) else None
            if ix is None: return None
            out |= ix
    return out if isinstance(v, list) else None


def masks_of(posts_):
    """{key: union of the cards' masks} (None where any card covers the whole figure)."""
    M = {}
    for post in posts_:
        for k in post.get('before') or {}:
            m = _mask(post, k)
            M[k] = None if (k in M and M[k] is None) or m is None else (M.get(k) or set()) | m
    return M


def _eq(a, b, m):
    """== on the masked elements (all of the figure when m is None)."""
    if m is None or not isinstance(a, list) or not isinstance(b, list): return a == b
    try: return all(a[i] == b[i] for i in m)
    except IndexError: return False


def _elements(d, bl):
    """Every underlying figure (series_key) any option's alternative sets, plus nothing else."""
    out = []
    for b in bl.values():
        for pt in (b.get('alt') or {}).get('patch') or []:
            k = series_key(pt.get('path')) if pt.get('path') else None
            if k and k not in out: out.append(k)
    return out


def _factor(d):
    """The growth factor in the set's exit multiples, or None."""
    import exit_growth as EG
    g = EG.booked(d or {}); return g['factor'] if g and g.get('applied') is not False else None


def at_post(d, D, sym, post, specs=None):
    """The set as the card saw its exit multiples: a copy put back to the growth factor of the posting. A pick that moves profit moves that
    factor under every other open card, which is no more new evidence on a multiple than a nightly re-mark. A card posted before the
    factor was kept (2026-12-22) compares with the set as it is. specs: the coupled inputs of a pick that is not saved yet."""
    f = post.get('growth_factor')
    if f is None or f == _factor(d) or _factor(d) is None: return d
    import exit_growth as EG
    d = copy.deepcopy(d); d['judgment_alternatives'] = []; spec = EG._spec()
    if specs is not None: spec['coupled'] = dict(spec.get('coupled') or {}, **{sym: specs})
    EG.sync(d, D, sym, spec, to=f); return d


def snapshot(D, sym, idx, d, c, card_id, at):
    bl, P = builds(d, sym, c)
    if P: return None, P
    q, labs, _ = render(d, sym, c)
    RI = _RI(d)
    ct = _coupled_targets(RI, sym)
    coupled = {}
    for b in bl.values():
        for t in (b.get('alt') or {}).get('coupled') or {}:
            spec = next((x for x in ct.values() if x['target'] == t), None)
            if spec: coupled[t] = copy.deepcopy(spec)
    return dict(card=card_id, at=at, D=D, SYM=sym, idx=idx, item=c.get('item'), question=q, labels=labs, options=bl,
                before={p: booked_get(RI, p) for p in _elements(d, bl)}, coupled=coupled, growth_factor=_factor(d), by='thread-guard kilian_log (request_decision)'), []


def match_post(question, labels, runs=None):
    """The open set card whose rendering is this posted card: (D, SYM, idx, d, c) or None. Newest round first."""
    import glob
    runs = runs or RUNS
    m = re.match(r'([A-Z][A-Z.]{0,5}):\s', qnorm(question))
    if not m: return None
    sym = m.group(1)
    for p in sorted(glob.glob(os.path.join(runs, '*', sym, 'supervisor.json')), reverse=True):
        d = _j(p, {}) or {}
        for i, c in enumerate(_cards(d)):
            if not isinstance(c, dict): continue
            q, labs, P = render(d, sym, c)
            if not P and qnorm(q) == qnorm(question) and sorted(map(norm, labs)) == sorted(map(norm, labels)):
                return os.path.basename(os.path.dirname(os.path.dirname(p))), sym, i, d, c  # the round date: runs/D/SYM/supervisor.json
    return None


def record_post(question, labels, card_id, runs=None, syms=None):
    """Called by the hook after request_decision: append the build snapshot once per card, stamped with the clock now (a snapshot
    written after his tap never proves it: pick_proof requires the snapshot before the tap). Returns the row or None.
    A card that renders no set card is recorded whatever its words or prefix (Kilian 2026-12-21 "you started lying anyways": a
    hand-worded card must never read as never shown): one unmatched row per covered name the hook found, syms = [(SYM, where)]
    with where 'prefix' | 'question' | 'options', or one unattributed row (SYM null) when it names none."""
    at = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    if not card_id or card_id in posts(): return None
    m = match_post(question, labels, runs)
    row, P = snapshot(*m, card_id, at) if m else (None, [])
    if not row:
        if any(r.get('card') == card_id for r in _jsonl(SRC['posts'])): return None
        if syms is None:  # an older hook: the prefix only
            sm = re.match(r'([A-Z][A-Z.]{0,5}):\s', qnorm(question))
            syms = [(sm.group(1), 'prefix')] if sm else []
        rows = [dict(card=card_id, at=at, SYM=s_, where=w_, question=qnorm(question), labels=labels, matched=False,
                     by='thread-guard kilian_log (request_decision)') for s_, w_ in syms] or \
               [dict(card=card_id, at=at, SYM=None, where=None, question=qnorm(question), labels=labels, matched=False,
                     by='thread-guard kilian_log (request_decision)')]
        os.makedirs(os.path.dirname(SRC['posts']), exist_ok=True)
        with open(SRC['posts'], 'a', encoding='utf-8') as f:
            for r_ in rows: f.write(json.dumps(r_) + '\n')
        return None
    os.makedirs(os.path.dirname(SRC['posts']), exist_ok=True)
    with open(SRC['posts'], 'a', encoding='utf-8') as f: f.write(json.dumps(row) + '\n')
    return row


# ------------------------------------------------------------------------------------------------ proofs
class Unproven(Exception):
    pass


def _log_refusal(kind, why, **kw):
    try:
        os.makedirs(os.path.dirname(REFUSALS), exist_ok=True)
        with open(REFUSALS, 'a', encoding='utf-8') as f:
            f.write(json.dumps(dict(at=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), kind=kind, why=why, **kw)) + '\n')
    except OSError: pass


def tap_of(card_id, S=None):
    """His latest tap on the card as the server recorded it: (label, at) or None."""
    S = S or server()
    card = S['cards'].get(card_id)
    if not card: return None
    mine = [t for t in S['taps'].get(card_id) or [] if t.get('chosen_by') in S['members']]
    if not mine: return None
    t = mine[-1]
    labs = card.get('labels') or []
    i = t.get('option_index')
    if not isinstance(i, int) or not 0 <= i < len(labs): return None
    return labs[i], t.get('at')


def pick_proof(d, sym, c, chose, card_id, S=None, PS=None):
    """{card, question, label, tap_at, post} or raise Unproven(why)."""
    S = S or server(); PS = PS if PS is not None else posts()
    if not card_id: raise Unproven('the record names no card: a pick is proven only by his tap on a card')
    card = S['cards'].get(card_id)
    if not card: raise Unproven(f'the server\'s copy of card {card_id} is not in this container: {READ_FIX}')
    P = PS.get(card_id)
    if not P: raise Unproven('no build snapshot for this card (posted before this check, or not posted as its rendering): re-post the '
                             f'rendering (python3 {HERE}/decision_proof.py render D SYM N) and record his tap on it')
    if qnorm(card.get('question')) != qnorm(P['question']) or sorted(map(norm, card.get('labels') or [])) != sorted(map(norm, P['labels'])):
        raise Unproven('the server\'s card does not match the snapshot taken when it was posted')
    q, labs, _ = render(d, sym, c)
    if qnorm(q) != qnorm(P['question']) or sorted(map(norm, labs)) != sorted(map(norm, P['labels'])):
        raise Unproven('the set card no longer renders to the card he tapped (question or options changed since): re-post its rendering')
    t = tap_of(card_id, S)
    if not t: raise Unproven(f'no tap by Kilian on card {card_id} in the server\'s copy: {READ_FIX}')
    if norm(t[0]) != norm(chose): raise Unproven(f'he tapped {t[0]!r}, not {chose!r}')
    if not str(P.get('at') or '') or str(P['at'])[:19] > str(t[1] or '')[:19]:
        raise Unproven('the build snapshot was taken after his tap, so it is not what he saw: re-post the rendering for a fresh tap')
    return dict(card=card_id, question=P['question'], label=t[0], tap_at=t[1], post=P)


def whole_clauses(q, body):
    """q is one or more whole sentences or clauses of body (RULES 62; found_work_check.whole_clauses, same rule)."""
    nq, nb = norm(q).lower().strip(' .,;:!?'), norm(body).lower()
    if not nq: return False
    i = nb.find(nq)
    while i >= 0:
        before = nb[:i].rstrip(); after = nb[i + len(nq):].lstrip()
        if (not before or before[-1] in '.!?;:,\n>"(') and (not after or after[0] in '.!?;:,\n")'): return True
        i = nb.find(nq, i + 1)
    return False


def cite_proof(rec, S=None):
    """A superseded / withdrawn record cites his tapped card or his message, which the server record holds."""
    S = S or server()
    cite = rec.get('cite') if isinstance(rec.get('cite'), dict) else {}
    cid = cite.get('card') or cite.get('message')
    if not cid: raise Unproven('a superseded or withdrawn record must cite his card or message: `cite`: {card: id, chose: his tapped label} or {message: id, quote}')
    if cid in S['cards']:
        t = tap_of(cid, S)
        if not t: raise Unproven(f'card {cid} has no tap by Kilian in the server\'s copy: {READ_FIX}')
        # bound to what he tapped, not only that a card exists
        if norm(str(cite.get('chose') or '')) != norm(str(t[0])): raise Unproven(f'the cite must name the option he tapped on card {cid} (`chose`)')
        return dict(card=cid, at=t[1])
    m = S['msgs'].get(cid)
    if not m: raise Unproven(f'his message {cid} is not in the server\'s copy in this container: read it with mcp__hearthbot__read_messages_by_id first')
    if not (cite.get('quote') or '').strip(): raise Unproven('a cite of his message must quote whole sentences or clauses of it (`quote`): the words that close the card')
    if not whole_clauses(cite['quote'], m.get('body')):
        raise Unproven('the quote is not one or more whole sentences or clauses of his message')
    return dict(message=cid, at=m.get('at'))


# ------------------------------------------------------------------------------------------------ replay
def _set_plain(RI, path, v):
    """Write a booked-basis figure at path on a working copy (a re-mark block on that field is dropped: the copy is booked basis)."""
    pk = _parent(path)
    if pk:
        node = _get(RI, pk[0])
        if isinstance(node, dict) and isinstance(node.get('remark'), dict) and node['remark'].get('by') == 'multiple_remark.py': node.pop('remark')
    _assign(RI, path, copy.deepcopy(v))


def _assign(RI, path, v):
    """Direct assignment of a booked figure at a series path (no forecast-patch guard: a booked quarterly series includes its
    reported quarters, which are the set's own and unchanged by this write)."""
    import judgment_check as JC
    parts = []
    for s in path.split('.'):
        k, sel = JC._seg(s); parts.append(('key', k)); parts += [('sel', x) for x in sel]
    cur = RI
    for i, (t, x) in enumerate(parts):
        last = i == len(parts) - 1
        if t == 'key':
            if not isinstance(cur, dict) or (x not in cur and not last): raise ValueError(f'{path}: no key {x!r}')
            if last: cur[x] = v; return
            cur = cur[x]; continue
        if not isinstance(cur, list): raise ValueError(f'{path}: [{x}] on a non-list')
        if ':' in x:
            a, b = x.split(':', 1); a = int(a) if a else 0; b = int(b) if b else len(cur)
            if not last or not isinstance(v, list) or len(v) != b - a: raise ValueError(f'{path}: bad slice write')
            cur[a:b] = v; return
        if '=' in x:
            k, val = x.split('=', 1); hit = [j for j, y in enumerate(cur) if isinstance(y, dict) and str(y.get(k)) == val]
            if len(hit) != 1: raise ValueError(f'{path}: [{x}] matches {len(hit)} entries')
            j = hit[0]
        else:
            j = int(x)
            if not -len(cur) <= j < len(cur): raise ValueError(f'{path}: index {j} out of range')
        if last: cur[j] = v; return
        cur = cur[j]


def _follow_patch(alt, W, item, before=None):
    """The alternative's patch on the replayed booked series W, by alt_base's OWN follow (its copy rule and its ratio rebase of
    typed elements, from the snapshot's base_at stamps), on a working copy; a re-marked figure uses its struck_value (the
    booked basis the replay compares on)."""
    import alt_base
    a = copy.deepcopy(alt)
    for pt in a.get('patch') or []:
        if 'struck_value' in pt and 'value' in pt:
            seen = (before or {}).get(series_key(pt['path']))
            if 'struck_on' in pt and isinstance(seen, (int, float)) and float(pt['struck_on']) != float(seen):
                # multiple_remark.follow_alts refuses the same: typed against another booked figure than the one he saw
                raise ValueError(f"{pt['path']}: typed against a booked {pt['struck_on']}, but the card showed {seen}")
            pt['value'] = pt['struck_value']
        for k in ('struck_value', 'struck_on'): pt.pop(k, None)
    dw = dict(model=dict(reconciled_inputs=W), judgment_alternatives=[dict(item=item, alternatives=[a])])
    alt_base.follow(dw, write=True)
    return dw['judgment_alternatives'][0]['alternatives'][0].get('patch') or []


def _els(post, p):
    """The elements of figure p this card covers: [(p, i)] per patched index of a series, [(p, None)] for a whole figure."""
    m = _mask(post, p)
    return [(p, None)] if m is None else [(p, i) for i in sorted(m)]


def _ev(v, i):
    if i is None: return v
    return v[i] if isinstance(v, list) and -len(v) <= i < len(v) else None


def replay(d, sym, picks):
    """picks: [(post row, chosen label, tap_at)] proven. Returns (state {path: booked figure}, coupled {target: (spec, derived)},
    problems [(card, why)]). Order: his taps (server times). Every figure is tracked PER ELEMENT a card patches (design 4): its
    value, the values it held before each pick, and the cards that showed it since its last pick."""
    import judgment_check as JC, multiple_remark as MR
    picks = sorted(picks, key=lambda x: str(x[2]))
    E, prev, holders, P, lastd = {}, {}, {}, [], {}
    at_of = {x[0]['card']: str(x[0].get('at')) for x in picks}
    for post, _, _ in sorted(picks, key=lambda x: str(x[0].get('at'))):  # the anchor: per element, the EARLIEST posted card's `before`
        for p, v in (post.get('before') or {}).items():
            for e in _els(post, p): E.setdefault(e, copy.deepcopy(_ev(v, e[1])))
    specs = {c['target']: copy.deepcopy(c) for c in _spec_coupled(sym)}
    # today's coupled spec (it holds every booked pick's inputs and any later evidence), with each proven pick's own inputs
    # applied in tap order below; a card whose own coupled inputs moved since posting is refused at booking (book, moved_c)
    moved = set()
    RI0 = _RI(d)
    keys = {p for x in picks for p in (x[0].get('before') or {})}

    def working():
        W = copy.deepcopy(RI0)
        for p in keys:
            cur = booked_get(W, p)
            if (p, None) not in E and isinstance(cur, list):  # by element; a pick that replaces the whole list is the branch below
                nv = copy.deepcopy(cur)
                for (q, i), v in E.items():
                    if q == p and i is not None and -len(nv) <= i < len(nv) and v is not None: nv[i] = copy.deepcopy(v)
                _set_plain(W, p, nv)
            elif (p, None) in E and E[(p, None)] is not None: _set_plain(W, p, E[(p, None)])
            elif (p, None) in E:  # absent when the card showed it: absent in the replay, so a key added since fails the compare
                pk = _parent(p); node = _get(W, pk[0]) if pk else None
                if isinstance(node, dict): node.pop(pk[1], None)
        return W

    def settle(e, v, card):  # a pick (or a derived coupled figure) sets element e
        if v != E.get(e): prev.setdefault(e, []).append(copy.deepcopy(E.get(e))); E[e] = copy.deepcopy(v); holders[e] = [card]
        elif card not in holders.setdefault(e, []): holders[e].append(card)

    def derive(W, card, shown):  # coupled items moved so far, derived on the replayed legs; the figure replaces the item's own element
        for t in sorted(moved):
            spec = specs[t]; tot = float(spec.get('fixed', 0.0)); ok_ = True
            for x in spec['terms']:
                ln, lf = MR.leg_node(W, x['leg'])
                if ln is None: ok_ = False; break
                # a leg this card neither showed nor set stands as the set holds it now (an older pick's value is not carried
                # over a later legitimate update of it)
                if not any(_parent(p) and _get(W, _parent(p)[0]) is ln and _parent(p)[1] == lf for p in shown):
                    l0, f0 = MR.leg_node(RI0, x['leg'])
                    if l0 is not None: ln, lf = l0, f0
                tot += float(x['coef']) * MR.booked_of(ln, lf)
            if not ok_: continue
            lastd[t] = tot
            node, fld = MR.coupled_node(W, spec)
            for p in keys:
                pk = _parent(p)
                if pk and node is not None and _get(W, pk[0]) is node and pk[1] == fld:
                    settle((p, None), round(tot, 4), card); _set_plain(W, p, round(tot, 4))

    for post, lab, _ in picks:
        stale = False
        for p, v in (post.get('before') or {}).items():
            for e in _els(post, p):
                ve = _ev(v, e[1])
                if ve == E.get(e) or ve in prev.get(e, []): 
                    if post['card'] not in holders.setdefault(e, []): holders[e].append(post['card'])
                    continue
                H = holders.get(e, [])
                if H and all(str(post.get('at')) < at_of.get(h, '') for h in H):
                    # this card was posted BEFORE the cards that hold the element: it showed figures since replaced; it is the
                    # stale one (refused when its record is new), the chain stays
                    P.append((post['card'], f'{p} moved after that card was posted, before his tap')); stale = True; continue
                # an earlier pick's element was changed by something other than a proven pick: those records are named (refused
                # only when NEW, record_problems) and the element restarts at this card's value
                for h in H: P.append((h, f'{p} was changed after that pick by something other than a proven pick'))
                prev[e] = []; holders[e] = [post['card']]; E[e] = copy.deepcopy(ve)
        b = (post.get('options') or {}).get(lab) or {}
        if stale or b.get('keep'): continue
        alt = b.get('alt') or {}
        W = working()
        for t, inp in (alt.get('coupled') or {}).items():
            if t in specs:
                # the third-value rule for coupled inputs: the spec as posted (pick not booked yet) or with this pick's inputs
                # (booked) takes them; any other spec was moved by later evidence, which stands
                clean = {k: v for k, v in specs[t].items() if not k.startswith('_')}
                seen = (post.get('coupled') or {}).get(t)
                if seen is not None and clean not in _spec_states(seen, t, picks):  # what he saw, then each proven pick's inputs in tap order
                    # the inputs moved since his card was posted: later evidence stands for the set, and this pick's record cannot
                    # claim the inputs he tapped (refused when it is new, as book refuses it: moved_c)
                    P.append((post['card'], f'the inputs of {t} changed since that card was posted, so the set does not book what he tapped'))
                    moved.add(t); continue
                specs[t].setdefault('_moved_by', []).append(post['card'])
                if 'fixed' in inp: specs[t]['fixed'] = inp['fixed']
                for term in inp.get('terms') or []:
                    for x in specs[t]['terms']:
                        if x['leg'] == term.get('leg') and 'coef' in term: x['coef'] = term['coef']
                moved.add(t)
        try: JC.apply_patches(W, _follow_patch(alt, W, post.get('item'), post.get('before') or {}))
        except Exception as e_:
            P.append((post['card'], f'his pick cannot be applied to the set: {str(e_)[:200]}')); continue
        for p in post.get('before') or {}:
            nv = booked_get(W, p)
            for e in _els(post, p): settle(e, _ev(nv, e[1]), post['card'])
        for pt in alt.get('patch') or []:
            p = series_key(pt['path']); pk = _parent(p); pnode = _get(W, pk[0]) if pk else None
            for t, spec in specs.items():  # a pick on one of a coupled item's legs moves the item
                for x in spec['terms']:
                    ln, lf = MR.leg_node(W, x['leg'])
                    if ln is not None and pnode is ln and pk[1] == lf: moved.add(t); spec.setdefault('_moved_by', []).append(post['card'])
        derive(W, post['card'], set(post.get('before') or {}) | {series_key(pt['path']) for pt in alt.get('patch') or []})
    W = working()
    state = {p: booked_get(W, p) for p in keys}
    derived = {t: (specs[t], lastd[t]) for t in moved if t in lastd}  # the figure each pick derived: one value with `state`
    for t in moved:
        if t not in lastd: P.append((None, f'coupled {t!r}: a leg is not in the set'))
    return state, derived, P


def leg_yield(RI, sym, node):
    """True when the re-marked leg at node is a yield leg (re-marks divide)."""
    import multiple_remark as MR
    return node.get('metric') in MR.YIELD


def _remark_holds(MR, RI, sym, node, fld, rm):
    """The live figure is the re-mark of the booked one. Exact (==), except that re-mark blocks written before 2026-12-21 stored
    the multiplier rounded to 6 places (multiple_remark.py then): for such a block the live figure may differ only by what that
    rounding can move it, half a unit in the 6th place of the multiplier, computed from the formula itself."""
    args = (float(rm['booked_value']), rm.get('offset', 0.0), rm.get('growth', 1.0), leg_yield(RI, sym, node))
    m = float(rm['multiplier']); live = float(node[fld])
    rv = MR.remark_value(args[0], m, *args[1:])
    if live == rv: return True
    if round(m, 6) != m: return False  # an unrounded multiplier (written by this change): exact only
    lo, hi = sorted((MR.remark_value(args[0], m - 5e-7, *args[1:]), MR.remark_value(args[0], m + 5e-7, *args[1:])))
    return lo <= live <= hi


def _as_carried(d, path, v):
    """A replayed figure as the growth factor's record writes it (exit_growth._with: 6 places, 1 for $M); any other figure as it is."""
    import exit_growth as EG
    g = EG.booked(d); pk = _parent(path); n = _get(_RI(d), pk[0]) if pk else None
    if not isinstance(n, dict) or not g or not isinstance(v, (int, float)): return v
    kind = next((k for node, f, k in (EG._place(_RI(d), key) for key in g.get('carried') or {}) if node is n and f == pk[1]), None)
    return v if kind is None else round(v, 1 if kind == 'm' else 6)


def set_problems(d, sym, state, derived, masks=None):
    """Where the set does not hold the replayed booked figures (== on the booked basis, on the elements the cards patch). A coupled item is
    stored at 4 places by a pick or a re-mark and at 1 by a re-run of the growth factor: either is the derived figure."""
    import multiple_remark as MR
    RI, P = _RI(d), []
    own = [MR.coupled_node(RI, spec) for spec, _ in derived.values()]  # (item, its derived field): judged below, on what the pick derives
    for p, v in state.items():
        if _parent(p) and any(n is not None and f == _parent(p)[1] and n is _get(RI, _parent(p)[0]) for n, f in own): continue
        if not _eq(booked_get(RI, p), _as_carried(d, p, v), (masks or {}).get(p)): P.append(f'{p}: the set books {str(booked_get(RI, p))[:80]}, his pick replays to {str(v)[:80]}')
        pk = _parent(p)
        if pk:
            node = _get(RI, pk[0]); rm = MR.live_remark(node, pk[1]) if isinstance(node, dict) else None
            if rm and 'multiplier' in rm and not _remark_holds(MR, RI, sym, node, pk[1], rm):
                P.append(f'{p}: the live figure is not the re-mark of the booked pick')
    for t, (spec, tot) in derived.items():
        node, fld = MR.coupled_node(RI, spec)
        if node is None: P.append(f'coupled {t!r} is not in the set'); continue
        b = MR.booked_of(node, fld)
        if b not in (round(tot, 4), round(tot, 1)): P.append(f'coupled {t!r}: the set books {b:,.1f}, his pick derives {tot:,.1f}')
    return P


# ------------------------------------------------------------------------------------------------ records
PICK_KEYS = ('answered', 'answer', 'chosen', 'kilian_pick', 'decision')


def was_posted(D, sym, d, c, S=None):
    """The card was put to him: a post-time snapshot of it (its rendering, or this round's card index), its card id in the
    snapshots or the server's copy, a server card asking its question, or a card id on it here, in HEAD or in the base round."""
    S = S or server(); PS = posts()
    q = qnorm(render(d, sym, c)[0]); raw = qnorm(str(c.get('question') or ''))  # both sides without a leading card number
    def post_ids(x):  # every posting record on a card: card_id, posted.card (judgment_check asks threads to write it), decided.card
        return {str(x.get('card_id') or ''), str((x.get('posted') or {}).get('card') or '') if isinstance(x.get('posted'), dict) else '',
                str((x.get('decided') or {}).get('card') or '') if isinstance(x.get('decided'), dict) else ''}
    ids = post_ids(c)
    u = _j(os.path.join(RUNS, D, sym, 'update.json'), {}) or {}
    for b in (_head_set(D, sym), (_j(_set_path(u['base'], sym), {}) or {}) if u.get('base') else None):
        bc = next((x for x in _cards(b or {}) if isinstance(x, dict) and str(x.get('question')) == str(c.get('question'))), None)
        if bc is not None: ids |= post_ids(bc)
    import zero_move as ZM
    ids.discard(''); ids.discard(ZM.STANDING)
    if ids: return True
    # a hand-worded post of THIS card (no snapshot): an unmatched post of the name, not accounted for by another set card, that
    # asks this card's question or offers exactly its option labels (a Yes/No process question of the name ties to no card)
    known = set()
    for x in _cards(d):
        if isinstance(x, dict) and x is not c: known |= post_ids(x)
    labs = sorted(norm(str(o.get('label') or '')).lower() for o in c.get('options') or [] if isinstance(o, dict))
    for r in unmatched_posts(sym):
        if r.get('card') in known: continue
        if (raw and raw.lower() in qnorm(str(r.get('question'))).lower()) or (labs and sorted(norm(str(l)).lower() for l in r.get('labels') or []) == labs): return True
    for r in unmatched_posts(None):  # unattributed: the question tie only (labels like "Keep" recur across names)
        if raw and raw.lower() in qnorm(str(r.get('question'))).lower(): return True
    # a hand-worded card on this name, posted while this card was in its rounds, when this card has no rendering snapshot of its own
    if not any(r.get('D') == D and r.get('SYM') == sym and r.get('idx') == next((i for i, x in enumerate(_cards(d)) if x is c), None)
               for r in PS.values()):
        lo, hi = card_window(D, sym, c)
        for r in unmatched_posts(sym):
            if r.get('card') in known or not _counts_for(r, sym): continue
            day = str(r.get('at') or '')[:10]
            if day and day >= lo and (hi is None or day <= hi): return True
    idx = next((i for i, x in enumerate(_cards(d)) if x is c), None)
    if any(qnorm(str(r.get('question'))) == q or (r.get('D') == D and r.get('SYM') == sym and r.get('idx') == idx) for r in PS.values()): return True
    return any(raw and raw in qnorm(str(r.get('question'))) for r in S['cards'].values())


def tapped(D, sym, d, c, S=None):
    """He tapped this card: on any card id its records, its snapshots or a server card asking its question hold."""
    S = S or server(); raw = qnorm(str(c.get('question') or '')); i = next((i for i, x in enumerate(_cards(d)) if x is c), None)
    ids = {str(x) for x in (c.get('card_id'), (c.get('posted') or {}).get('card') if isinstance(c.get('posted'), dict) else None) if x}
    ids |= {k for k, r in posts().items() if r.get('SYM') == sym and (r.get('D') == D and r.get('idx') == i or raw and raw in qnorm(str(r.get('question'))))}
    ids |= {k for k, r in S['cards'].items() if raw and raw in qnorm(str(r.get('question')))}
    return any(tap_of(k, S) for k in ids)


def _counts_for(r, sym):
    """A row found sym in the prefix or question; or only in the options of a card whose prefix and question name no covered
    name (then the options name its subject). A peer named only in the options of another name's card does not count."""
    if r.get('where') in ('prefix', 'question', None): return True
    return not any(x.get('card') == r.get('card') and x.get('where') in ('prefix', 'question') for x in _jsonl(SRC['posts']) if x.get('matched') is False)


def card_window(D, sym, c):
    """(first day, last day or None) of the rounds that carry this card: the first round follows update.json base back while a
    card with the same question is present; the window ends on the day of the first later round of sym whose set exists and
    no longer carries the question (inclusive; a round with no set yet ends nothing). Fixed when later rounds appear."""
    qs = qnorm(str(c.get('question')))  # without the card number: carried cards are renumbered
    first = D; seen = {D}
    while True:
        u = _j(os.path.join(RUNS, first, sym, 'update.json'), {}) or {}
        b = u.get('base')
        if not b or b in seen: break
        bd = _j(_set_path(b, sym), {}) or {}
        if not any(isinstance(x, dict) and qnorm(str(x.get('question'))) == qs for x in _cards(bd)): break
        seen.add(b); first = b
    end = None
    for r in sorted(os.listdir(RUNS)) if os.path.isdir(RUNS) else []:
        if r <= D: continue
        sd = _j(_set_path(r, sym))
        if not isinstance(sd, dict): continue
        if not any(isinstance(x, dict) and qnorm(str(x.get('question'))) == qs for x in _cards(sd)): end = r; break
    return first[:10], (end[:10] if end else None)


ZM_BY = 'thread under Kilian 2026-12-10 (zero_move.py, RULES 51)'  # zero_move.decide writes exactly this
PC_BY = 'thread under Kilian 2026-12-14 (pick_check.py close, RULES 49)'  # pick_check.close writes exactly this


def _zm():
    import zero_move; return zero_move


def _pc():
    import pick_check; return pick_check


def _or():
    import option_read; return option_read


def kind_of(c):
    """'pick' (claims Kilian picked an option), 'close' (superseded / withdrawn), 'zero_move' / 'pick_check' (the thread's own,
    re-run), or None (no record)."""
    st = str(c.get('status') or '').strip().lower()
    import judgment_check as JC
    if st.startswith(JC.ST_OPEN): return None  # judgment_check.card_state's order: an open card claims no pick, whatever older answer fields remain
    dd = c.get('decided') if isinstance(c.get('decided'), dict) else None
    # a thread's own decision only in the one form its tool writes (zero_move.decide, pick_check.close: exact `by` and standing
    # card, no claim key of his beside it); every other decided record, however worded or whatever fields it adds, is his pick
    thread_form = dd and not dd.get('proof') and not any(c.get(k) for k in PICK_KEYS + ('decided_by',))
    if thread_form and dd.get('by') == ZM_BY and dd.get('card') == _zm().STANDING: return 'zero_move'
    if thread_form and dd.get('by') == PC_BY and dd.get('card') == _pc().STANDING_1214: return 'pick_check'  # re-run, never his pick
    # every key judgment_check.card_state counts as an answer (ANSWER_KEYS: decided in any form, decided_by, ...) is a claim of
    # his pick, WHATEVER flags sit beside it: a superseded/withdrawn flag never turns a claim of his pick into a close
    if dd or st.startswith(('decided', 'answered')) or any(c.get(k) for k in PICK_KEYS + ('decided', 'decided_by')): return 'pick'
    if _closed(c):
        # never decided by wording: a close needs his cite when the card was put to him (was_posted) or the record carries a
        # cite (checked when given); a card never put to him closes on the thread's own evidence (record_problems)
        return 'close'
    return None


def _closed(c):
    import judgment_check as JC  # every status card_state reads as closed: superseded, withdrawn, pre-split
    st = str(c.get('status') or '').strip().lower()
    return st.startswith(('superseded',) + tuple(JC.ST_WITHDRAWN)) or bool(c.get('withdrawn')) or bool(c.get('superseded'))


def _rec(c):
    dd = c.get('decided') if isinstance(c.get('decided'), dict) else {}
    ch = next((dd[k] for k in ('chose', 'chosen', 'choice', 'option', 'pick', 'picked') if dd.get(k)), None)
    return dd, ch, dd.get('card') or c.get('card_id')


def record_problems(D, sym, d, new_idx, S=None, PS=None):
    """Problems for the set's cards at indexes new_idx (records new vs the base round / HEAD). Kilian-pick records: pick_proof
    each, then the whole set of proven picks replayed and compared (so picks booked together compose)."""
    S = S or server(); PS = PS if PS is not None else posts()
    cards = _cards(d); out, picks, skipped = [], [], []
    for i, c in enumerate(cards):
        if not isinstance(c, dict): continue
        k = kind_of(c)
        if k != 'pick': continue
        dd, ch, cid = _rec(c)
        try: pr = pick_proof(d, sym, c, ch, cid, S, PS)
        except Unproven as e:
            if i in new_idx:
                out.append((i, str(e))); _log_refusal('pick', str(e), D=D, sym=sym, card=cid)
            else: skipped.append((i, cid))
            continue
        if _closed(c):
            # his real pick, later closed: the close must cite him too, and the set is no longer held to that pick
            # a cite releases his pick only when it is his LATER word (server time after this tap) and not this card
            try:
                cp = cite_proof(c.get('decided') if isinstance(c.get('decided'), dict) and c['decided'].get('cite') else c, S)
                if cp.get('card') == cid or not _after(cp.get('at'), pr['tap_at']):
                    raise Unproven('the cite that closes his pick must be his own later word (after his tap, on another card or a message)')
                continue
            except Unproven as e:
                if i in new_idx: out.append((i, 'a pick record also marked superseded or withdrawn: ' + str(e)))  # and it stays a pick
        picks.append((pr['post'], pr['label'], pr['tap_at'], i))
    for i, why in overlap_problems([p for p in picks if p[3] in new_idx], skipped, PS): out.append((i, why))  # only NEW picks' figures
    for i in new_idx:
        c = cards[i] if 0 <= i < len(cards) else None
        if not isinstance(c, dict): continue
        k_ = kind_of(c)
        has_cite = isinstance(c.get('cite'), dict) or (isinstance(c.get('decided'), dict) and isinstance(c['decided'].get('cite'), dict))
        if k_ == 'close' and c.get('status') == _or().WITHDRAWN:  # the session's own close: worked out again from the readings, never his word
            why = _or().withdrawn_problems(d, c, tapped(D, sym, d, c, S))
            if why: out.append((i, 'closed by the session as "options failed": ' + why))
            continue
        if k_ == 'close' and not has_cite and not was_posted(D, sym, d, c, S): continue  # never put to him: the thread's own evidence
        if k_ in ('cite', 'close'):
            dd_ = c.get('decided') if isinstance(c.get('decided'), dict) else {}
            try: cite_proof(dd_ if dd_.get('cite') else c, S)
            except Unproven as e: out.append((i, str(e))); _log_refusal('cite', str(e), D=D, sym=sym)
        elif kind_of(c) == 'zero_move':
            why = zero_move_recheck(D, sym, d, c)
            if why: out.append((i, why))
        elif kind_of(c) == 'pick_check':
            why = pick_check_recheck(D, sym, d, c)
            if why: out.append((i, why))
    if any(p[3] in new_idx for p in picks):
        d = at_post(d, D, sym, max((p for p in picks if p[3] in new_idx), key=lambda p: str(p[0].get('at')))[0])
        state, derived, RP = replay(d, sym, [p[:3] for p in picks])
        idx_of = {p[0]['card']: p[3] for p in picks}
        for card, why in RP:
            if card is not None and idx_of.get(card) in new_idx: _log_refusal('repost', why, D=D, sym=sym, card=card); out.append((idx_of.get(card), why + ': re-post the card for a fresh tap, or mark the record superseded with cite_proof'))
        # only the figures of the NEW records' own cards: an older pick composes those figures but is never re-checked elsewhere
        mine = set()
        for p in picks:
            if p[3] in new_idx: mine |= set(p[0].get('before') or {})
        own_t = set()
        for p in picks:
            if p[3] in new_idx:
                for b in (p[0].get('options') or {}).values(): own_t |= set((b.get('alt') or {}).get('coupled') or {})
        state = {k: v for k, v in state.items() if k in mine}
        new_cards = {p[0]['card'] for p in picks if p[3] in new_idx}
        # the committed copy (HEAD), when committed AFTER a new pick's card was posted, must hold what that card showed (or that
        # with proven picks): else evidence moved under his card and a hand-written replay would revert it (book refuses the same)
        H = _head_set(D, sym) if any(p[3] in new_idx for p in picks) else None
        ht = _head_time(D, sym) if H is not None else ''
        if H is not None and ht:
            for p in picks:
                if p[3] not in new_idx or not _after(ht, p[0].get('at')): continue
                mv = moved_under(at_post(H, D, sym, p[0]), sym, p[0], [q[:3] for q in picks if q is not p] + [p[:3]])
                if mv: _log_refusal('repost', 'committed set moved: ' + ', '.join(mv)[:200], D=D, sym=sym, card=p[0]['card'])
                if mv: out.append((p[3], 'the committed set moved under his card after it was posted (' + ', '.join(mv)[:200] + '): re-post the card for a fresh tap'))
        derived = {k: v for k, v in derived.items() if k in own_t or new_cards & set(v[0].get('_moved_by') or [])}
        for why in set_problems(d, sym, state, derived, masks_of([p[0] for p in picks if p[3] in new_idx])):
            out.append((None, why + ' (book his pick with decision_proof.py book; a set edited after his tap needs a fresh card)'))
            _log_refusal('replay', why, D=D, sym=sym)
    return out


def _pre_pick(D, sym, c):
    """The set before the pick was applied, from a record the session cannot rewrite after the fact: the round's committed copy
    (HEAD), else its base round, holding this card still open. (set, card) or (None, None)."""
    import zero_move as ZM
    u = _j(os.path.join(RUNS, D, sym, 'update.json'), {}) or {}
    for b in (_head_set(D, sym), (_j(_set_path(u['base'], sym), {}) or {}) if u.get('base') else None):
        bc = next((x for x in _cards(b or {}) if isinstance(x, dict) and str(x.get('question')) == str(c.get('question'))), None)
        if bc is not None and ZM._open(bc): return b, bc
    return None, None


def overlap_problems(picks, skipped, PS):
    """An earlier recorded pick that cannot be proven in this container but has a snapshot on the same figures as a proven pick
    is never silently left out of the replay (it would be overwritten): name the card whose thread to read."""
    M = masks_of([p[0] for p in picks])
    out = []
    for i, cid in skipped:
        post = PS.get(cid) if cid else None
        if post and any(k in M and (M[k] is None or _mask(post, k) is None or M[k] & _mask(post, k)) for k in post.get('before') or {}):
            out.append((i, f'his earlier pick on card {cid} sets the same figures but its tap is not in this container: {READ_FIX}'))
    return out


def pick_check_recheck(D, sym, d, c):
    """A thread's own close of a re-check hit card (pick_check.py close, RULES 49; Kilian 2026-12-14 standing message): accepted
    on pick_check's own conditions re-run on the card as it stood before the close (the committed copy or base round holding it
    open), never on the record's text, and never counted as his pick."""
    import pick_check as PC
    dd = c.get('decided') or {}
    if dd.get('card') != PC.STANDING_1214: return 'a pick_check close must name the standing instruction it runs under (pick_check.py close writes it)'
    basis, pick = dd.get('basis'), dd.get('chose')
    _, bc = _pre_pick(D, sym, c)
    if bc is None and basis != 'filed':
        return 'a sweep close needs the card as it stood before the close on record: commit the round with the card open, then close it again'
    pre = copy.deepcopy(bc if bc is not None else c)
    for k in ('status', 'decided', 'card_id'): pre.pop(k, None)
    pid = str(c.get('pick_check') or pre.get('pick_check') or '')
    # pick_check's OWN hit list, recomputed on the set as it stood before the close (a sweep close applies its pick, which moves
    # the row's values and so the hit id): its supervisor.json read is given the pre-pick set; gate snapshots and checker
    # results are the round's own
    S_pre = _pre_pick(D, sym, c)[0] if bc is not None else d
    target = os.path.join(PC.RUNS, D, sym, 'supervisor.json')
    origJ, origD = PC.J, PC._decided
    PC.J = lambda p_: copy.deepcopy(S_pre) if os.path.normpath(p_) == os.path.normpath(target) else origJ(p_)
    PC._decided = lambda S1: origD(S1) - {pid}  # the hit as it was before this close settled it
    try: open_ids = {i for i, _ in PC.problems(D, sym)}
    except Exception as e: return f'pick_check could not re-run its hit list: {str(e)[:200]}'
    finally: PC.J, PC._decided = origJ, origD
    why = PC.closable(pre, basis, pick, d.get('sources') or [], open_ids)
    return f'the close fails pick_check\'s own conditions re-run on the card before it was closed: {why}' if why else None


def zero_move_recheck(D, sym, d, c):
    """A self-decision under the standing instruction is delegated, not his pick: recomputed, not read from the record. The trace
    runs on the build BEFORE the pick (tracing a picked option on a set that already holds it reads as no effect)."""
    import zero_move as ZM, small_flag as SF
    picked = str((c.get('decided') or {}).get('chose') or '')
    booked = next((str(o.get('label')) for o in c.get('options') or [] if isinstance(o, dict) and o.get('booked') is True), None)
    bd, bc = _pre_pick(D, sym, c)
    if bc is None:
        if picked != booked:
            return ('a zero-move decision on a non-booked option needs the pre-pick build on record: commit the round before deciding, '
                    'so the trace runs on the set as it was before the pick')
        bd, bc = d, c
    if not ZM.is_zero_move(bc): return 'decided by zero_move.py but it is not a zero-move card'
    try:
        ctx = SF._ctx(D, sym)[3]
        t = ZM.trace(D, sym, bc, bd, ctx)
    except Exception as e: return f'zero-move trace failed: {str(e)[:200]}'
    if t['verdict'] == 'carries': return None
    if t['verdict'] == 'wiring':
        zm = c.get('zero_move') or {}
        return pin_problem(D, sym, d, c, zm.get('pinned'), t, alt_set=(bd, bc))
    return f'zero-move trace verdict {t["verdict"]}'


def pin_problem(D, sym, d, c, pinned, t, S=None, PS=None, alt_set=None):
    """A no_feed_forward stop passes only when ANOTHER card of this set that he tapped sets the later periods of the same driver.
    alt_set: (set, card) the stopped options' alternatives are read from (the pre-pick build; default d, c)."""
    import small_flag as SF
    bad = [x for x in t['options'] if x['status'] in ('no_effect', 'no_feed_forward', 'error')]
    if any(x['status'] != 'no_feed_forward' for x in bad): return 'the change does not reach the model (no_effect / error): fix the model'
    m = re.search(r'cmsg_[A-Za-z0-9]+', str(pinned or ''))
    if not m: return 'a no_feed_forward stop needs --pinned naming his tapped card that sets the periods after it'
    cid = m.group(0)
    other = next((x for x in _cards(d) if isinstance(x, dict) and x is not c and _rec(x)[2] == cid), None)
    if other is None: return f'card {cid} is not a card of this set'
    S = S or server(); PS = PS if PS is not None else posts()
    try: pr = pick_proof(d, sym, other, _rec(other)[1], cid, S, PS)
    except Unproven as e: return str(e)
    # the set must still hold his pick on the figures the pin relies on: the proven picks replayed and compared
    picks = []
    for x in _cards(d):
        if isinstance(x, dict) and kind_of(x) == 'pick':
            try: q = pick_proof(d, sym, x, _rec(x)[1], _rec(x)[2], S, PS); picks.append((q['post'], q['label'], q['tap_at']))
            except Unproven: pass
    state, derived, RP = replay(d, sym, picks)
    mine = set(pr['post'].get('before') or {})
    bad_set = [w for w in set_problems(d, sym, {p: v for p, v in state.items() if p in mine}, {}, masks_of([pr['post']])) ] + [w for cc, w in RP if cc == cid]
    if bad_set: return f'the set no longer holds his pick on card {cid}: ' + '; '.join(bad_set)[:400]
    alt = ((pr['post'].get('options') or {}).get(pr['label']) or {}).get('alt') or {}
    before = pr['post'].get('before') or {}
    RI = _RI(d)
    for x in bad:
        ad, ac = alt_set or (d, c)
        o = next((o for o in ac.get('options') or [] if isinstance(o, dict) and str(o.get('label')) == x['label']), {})
        a = _alt(ad, ac.get('item'), o.get('alt')) or {}
        drv = {re.match(r'drivers\[id=([^\]]+)\]', str(pt.get('path'))).group(1) for pt in a.get('patch') or [] if re.match(r'drivers\[id=([^\]]+)\]', str(pt.get('path')))}
        per = SF._periods(RI, a.get('patch') or [])
        if not drv or not per: return f'option {x["label"]!r}: no driver period to pin'
        if not all(_sets_later(alt, before, dv, per, RI) for dv in drv):
            return f'his pick on card {cid} does not set the periods of the same driver after the stop ({x.get("period")}): the stop is a wiring error'
    return None


def _sets_later(alt, before, drv, per, RI):
    """The picked build changes an element of driver drv after the stop period (only elements it changes count)."""
    import judgment_check as JC
    kind, hi = per
    for pt in alt.get('patch') or []:
        m = re.match(r'drivers\[id=' + re.escape(drv) + r'\]\.(years|quarters)(?:\[(\d*):?(\d*)\])?$', str(pt.get('path')))
        if not m: continue
        lo = int(m.group(2)) if m.group(2) else 0
        whole = before.get(series_key(pt['path']))
        lo_, hi_ = (int(m.group(2)) if m.group(2) else 0), None
        mm = re.search(r'\[(\d*):(\d*)\]$', pt['path']); one = re.search(r'\[(\d+)\]$', pt['path'])
        if mm and isinstance(whole, list): hi_ = int(mm.group(2)) if mm.group(2) else len(whole)
        if one and isinstance(whole, list): old = whole[int(one.group(1))] if int(one.group(1)) < len(whole) else None
        else: old = whole[lo_:hi_] if isinstance(whole, list) and mm else whole
        try: new = JC._op(copy.deepcopy(old), {k: v for k, v in pt.items() if k in ('value', 'scale', 'add')})
        except Exception: continue
        old_l, new_l = (old if isinstance(old, list) else [old]), (new if isinstance(new, list) else [new])
        for j, (a, b) in enumerate(zip(old_l, new_l)):
            # same driver, same period kind, a later index. A quarterly driver's years are the sums of its quarters (its years
            # cannot be patched, judgment_check._apply), so a quarter stop is pinned only by later quarters of that driver.
            if a != b and m.group(1) == ('quarters' if kind == 'q' else 'years') and lo + j > hi: return True
    return False


# ------------------------------------------------------------------------------------------------ booking
def moved_under(d, sym, post, others):
    """Figures of this card that moved since it was posted by anything but the other proven picks (a print, new evidence, an
    edit): each must equal the post-time `before`, or that with the earlier proven picks replayed, on the booked basis."""
    # anchored on THIS card's post-time figures; only picks he tapped after it was posted adjust them (the chain rule): a pick
    # booked before this card was posted, and anything that moved before it, is already in what he saw
    B = post.get('before') or {}
    anchor = (dict(post, options={'\x00keep': dict(keep=True)}), '\x00keep', str(post.get('at')))
    rebased = [(dict(o, before={p: B.get(p, v) for p, v in (o.get('before') or {}).items()}, at=post.get('at')), lab, ta) for o, lab, ta in others]
    rebased.sort(key=lambda x: str(x[2]))
    # what he saw, then that with the other proven picks applied one by one in tap order: a pick tapped before this card was
    # posted may or may not have been booked yet when it was posted, so each prefix is a state the set may rightly hold
    states = [dict(B)] + [replay(d, sym, [anchor] + rebased[:k])[0] for k in range(1, len(rebased) + 1)]
    RI = _RI(d)  # callers pass at_post(d, ...)
    import pick_write
    r1 = lambda v: round(v, 1) if isinstance(v, (int, float)) else v  # source: exit_growth.sync writes an item on a multiple at 1 place
    on = {p for p in B if _parent(p) and pick_write.coupled_of(RI, _spec_coupled(sym), p)}
    eq = lambda p, a, b: _eq(r1(a), r1(b), None) if p in on else _eq(a, b, _mask(post, p))
    return [p for p, v in B.items() if not any(eq(p, booked_get(RI, p), s.get(p, v)) for s in states)]


def _spec_states(sp, t, others):
    """The coupled spec he saw, then that with each earlier proven pick's own inputs for item t applied in tap order (the
    chain rule for figures, moved_under): each is a spec the set may rightly hold."""
    cur = {k: v for k, v in copy.deepcopy(sp).items() if not k.startswith('_')}; out = [copy.deepcopy(cur)]
    for o, lab, _ in sorted(others, key=lambda x: str(x[2])):
        inp = ((((o.get('options') or {}).get(lab) or {}).get('alt') or {}).get('coupled') or {}).get(t)
        if not inp: continue
        if 'fixed' in inp: cur['fixed'] = inp['fixed']
        for term in inp.get('terms') or []:
            for x in cur.get('terms') or []:
                if x.get('leg') == term.get('leg') and 'coef' in term: x['coef'] = term['coef']
        out.append(copy.deepcopy(cur))
    return out


def overtaken(then, d, sym, post, label):
    """What this pick states outright that another card's pick has changed since it was posted. Booking it would erase that pick (two options
    on one Amazon loss, build review 2026-12-22). then: the set at the posting factor. An item on a multiple is judged on its own inputs."""
    import pick_write
    alt = ((post.get('options') or {}).get(label) or {}).get('alt') or {}; RI = _RI(then); specs = _spec_coupled(sym)
    w = dict(alt, patch=[pt for pt in alt.get('patch') or [] if 'value' in pt and not pick_write.coupled_of(RI, specs, pt.get('path'))])
    for pt in list(w['patch']):  # a series: only the elements it changed from what the card showed; alt_base carries the ones it copied
        k = series_key(pt['path']); b = (post.get('before') or {}).get(k); ix = sorted(_path_idx(pt['path'], len(b)) or range(len(b))) if isinstance(b, list) else []
        if pt['path'] in (alt.get('base_at') or {}) and isinstance(pt['value'], list) and len(ix) == len(pt['value']):
            w['patch'].remove(pt); w['patch'] += [dict(path=f'{k}[{i}]', value=v) for i, v in zip(ix, pt['value']) if v != b[i]]
    mine = {label: dict(alt=w)}; own = _elements(d, mine)  # a scale or an amount on top composes with the other pick
    P = [p for p in moved_under(then, sym, dict(post, options=mine), []) if p in own]
    now = {c['target']: c for c in specs}
    for t, inp in (alt.get('coupled') or {}).items():
        sp, cur = (post.get('coupled') or {}).get(t), now.get(t)
        if not sp or not cur: continue
        co = lambda c, leg: next((x.get('coef') for x in c.get('terms') or [] if x.get('leg') == leg), None)
        if 'fixed' in inp and cur.get('fixed', 0.0) != sp.get('fixed', 0.0) or any('coef' in x and co(cur, x.get('leg')) != co(sp, x.get('leg')) for x in inp.get('terms') or []): P.append(t)
    return P


def _refuse_exit(D, sym, card, msg):
    """Every booking refusal is logged (kind 'repost': the card must be re-posted for a fresh tap), so how often he is asked
    to tap again can be counted, then the run stops."""
    _log_refusal('repost', msg, D=D, sym=sym, card=card)
    sys.exit(msg)


def book(D, sym, n, card_id):
    import judgment_check as JC, multiple_remark as MR
    p = _set_path(D, sym); d = _j(p)
    if not d: _refuse_exit(D, sym, card_id, f'REFUSED: no set {p}')
    cards = _cards(d)
    if not 0 <= n < len(cards): _refuse_exit(D, sym, card_id, f'REFUSED: no card {n}')
    c = cards[n]
    if _closed(c): _refuse_exit(D, sym, card_id, f"REFUSED: card {n} is closed ({c.get('status')}); nothing on it can be booked")
    t = tap_of(card_id)
    if not t: _refuse_exit(D, sym, card_id, f'REFUSED: no tap by Kilian on {card_id} in the server\'s copy: {READ_FIX}')
    try: pr = pick_proof(d, sym, c, t[0], card_id)
    except Unproven as e: _refuse_exit(D, sym, card_id, f'REFUSED: {e}')
    picks = [(pr['post'], pr['label'], pr['tap_at'])]
    S, PS = server(), posts(); skipped = []
    for i, x in enumerate(cards):
        if i == n or not isinstance(x, dict) or kind_of(x) != 'pick': continue
        dd, ch, cid = _rec(x)
        try: q = pick_proof(d, sym, x, ch, cid, S, PS); picks.append((q['post'], q['label'], q['tap_at']))
        except Unproven: skipped.append((i, cid))
    OP = overlap_problems(picks[:1], skipped, PS)  # this card's own figures
    if OP: _refuse_exit(D, sym, card_id, 'REFUSED: ' + '; '.join(w for _, w in OP))
    # nothing moved under his card since it was posted: each of its figures is the post-time `before`, or that plus the earlier
    # proven picks, on the booked basis; otherwise the set he saw is gone and the card is re-posted (no re-book)
    then = at_post(d, D, sym, pr['post'])
    moved_ = moved_under(then, sym, pr['post'], picks[1:])
    if moved_: _refuse_exit(D, sym, card_id, 'REFUSED: the set moved under his card since it was posted (' + ', '.join(moved_)[:300] + '): re-post the card for a fresh tap')
    cur_specs = {x['target']: {k: v for k, v in x.items() if not k.startswith('_')} for x in _spec_coupled(sym)}
    moved_c = [t for t, sp in (pr['post'].get('coupled') or {}).items() if t in cur_specs and cur_specs[t] not in _spec_states(sp, t, picks[1:])]
    if moved_c: _refuse_exit(D, sym, card_id, 'REFUSED: the inputs of ' + ', '.join(moved_c) + ' changed since his card was posted (no re-book): re-post the card for a fresh tap')
    o_ = (pr['post'].get('options') or {}).get(pr['label']) or {}
    old = (_alt(d, pr['post'].get('item'), (o_.get('alt') or {}).get('aid')) or {}).get('rebuild')
    if old: _refuse_exit(D, sym, card_id, f'REFUSED: the option he tapped was {old}, then size and re-post the card')
    over = overtaken(then, d, sym, pr['post'], pr['label'])
    if over: _refuse_exit(D, sym, card_id, 'REFUSED: another of his picks changed ' + ', '.join(over)[:300] + ' since this card was posted, and this one would erase it: size again and re-post the card')
    state, derived, P = replay(then, sym, picks)
    P = [(c_, w) for c_, w in P if c_ == card_id]  # an older pick's mismatch is judged on its own record, never blocks this one
    if P: _refuse_exit(D, sym, card_id, 'REFUSED: ' + '; '.join(w for _, w in P))
    mine = set(pr['post'].get('before') or {})
    state = {k: v for k, v in state.items() if k in mine}  # only this card's figures are written
    derived = {k: v for k, v in derived.items() if card_id in (v[0].get('_moved_by') or [])}
    opt = (pr['post'].get('options') or {}).get(pr['label']) or {}; spec = raw_spec = share = sized = None; lines = []; outdated = []; legs = []
    if not opt.get('keep'):
        import alt_trim, pick_write as PW, shared_drivers as SD
        hs = lambda: next((list(x.get('quarters') or []) for x in _RI(d).get('drivers') or [] if x.get('id') == SD.HS), None)
        a_ = _alt(d, pr['post'].get('item'), (opt.get('alt') or {}).get('aid')) or {}; sized = a_.get('research_target')
        hs0 = hs()
        try:
            was = copy.deepcopy(_RI(d))
            alt = PW.current(d, D, sym, pr['post'].get('item'), opt['alt']); _, specs, changed = PW.place(d, D, sym, alt)
            outdated = PW.outdate(d, D, sym, pr['post'].get('item'), alt, specs, changed, was)  # the other options that type what he just changed
            # the proof: what the one writer placed is what his tap replays to, on the figures his card showed
            bad = set_problems(at_post(d, D, sym, pr['post'], specs), sym, state, derived, masks_of([pr['post']]))
            if bad: _refuse_exit(D, sym, card_id, 'REFUSED: the model would not hold what he tapped: ' + '; '.join(bad)[:600])
            lines = PW.settle(d, D, sym, specs)
        except (ValueError, KeyError, IndexError) as e: _refuse_exit(D, sym, card_id, f'REFUSED: his pick cannot be applied to the set: {str(e)[:300]}')
        if PW.stuck(lines): _refuse_exit(D, sym, card_id, 'REFUSED: a figure that follows his pick could not be brought up to date, nothing is booked: ' + '; '.join(PW.stuck(lines))[:600])
        raw_spec = open(MR.SPEC, 'rb').read(); spec = json.loads(raw_spec); legs = MR.k_legs(spec, d, sym, opt['alt'])
        try: [MR.book_pick(spec, sym, leg, pr['label'], opt['alt'].get('k'), card_id, pr['tap_at']) for leg in legs]
        except ValueError as e: _refuse_exit(D, sym, card_id, f'REFUSED: {e}')
        if changed: spec['coupled'][sym] = specs
        elif not legs: spec = None
        if hs() != hs0: share = lambda w: SD.book_self_funded(D, sym, d, f"his pick '{pr['label']}' on card {card_id}", write=w)
        try: share and share(False)
        except ValueError as e: _refuse_exit(D, sym, card_id, f'REFUSED: {e}')
    c['status'] = 'decided'
    c['decided'] = dict(by='Kilian (card tap)', card=card_id, chose=pr['label'], utc=pr['tap_at'],
                        proof=dict(question=pr['question'], label=pr['label'], tap_at=pr['tap_at'], by='decision_proof.py'))
    if spec: open(MR.SPEC, 'wb').write(alt_trim.dump(spec, raw_spec))
    if share: lines += [x for x in [share(True)] if x]
    json.dump(d, open(p, 'w'), indent=1)
    JC.size(D, sym)
    now = ((_j(p) or {}).get('judgment_alternatives_sized') or {}).get('base_target')
    print(json.dumps(dict(booked=pr['label'], card=card_id, elements=len(state), coupled=sorted(derived), carried=lines, type_again=outdated, option_was_sized_at=sized, research_target_booked=now)))


def _head_set(D, sym):
    import subprocess
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', ROOT, 'show', f'HEAD:valuation/runs/{D}/{sym}/supervisor.json'], capture_output=True, text=True)
    try: return json.loads(r.stdout) if r.returncode == 0 else None
    except ValueError: return None


def _head_time(D, sym):
    import subprocess
    # only asked when HEAD holds the file (the caller checks), so the walk stops at the last commit that touched it
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', ROOT, 'log', '-1', '--format=%cI', 'HEAD', '--', f'valuation/runs/{D}/{sym}/supervisor.json'], capture_output=True, text=True, timeout=60)
    return r.stdout.strip() if r.returncode == 0 else ''


def _after(a, b):
    try:
        ta = dt.datetime.fromisoformat(str(a).replace('Z', '+00:00')); tb = dt.datetime.fromisoformat(str(b).replace('Z', '+00:00'))
        return ta > tb
    except ValueError: return False


def _sig(x):  # every key that can claim his decision: a change to any of them is a new record
    return json.dumps({k: x.get(k) for k in ('decided', 'status', 'decided_by', 'withdrawn', 'superseded') + PICK_KEYS}, sort_keys=True, default=str) + '|' + str((x.get('zero_move') or {}).get('pinned'))


def new_indexes(D, sym, d, base=None):
    """Cards of d whose decision record is NEW: not the same record in the base round (update.json base) and not already in
    the round's own committed copy (HEAD), so committed history is never re-judged by a container that never saw the server's
    answers (a commit was judged when it was made, routines/precommit.py). With base given (the commit check), only base counts."""
    def sigs(x): return {str(c.get('question')): _sig(c) for c in _cards(x or {}) if isinstance(c, dict) and kind_of(c)}
    u = _j(os.path.join(RUNS, D, sym, 'update.json'), {}) or {}
    bround = [sigs(_j(_set_path(u['base'], sym), {}) or {})] if u.get('base') else []  # carried from the base round: not new, gate and commit alike
    olds = ([sigs(base)] if base is not None else [sigs(_head_set(D, sym))]) + bround
    return [i for i, c in enumerate(_cards(d)) if isinstance(c, dict) and kind_of(c)
            and all(o.get(str(c.get('question'))) != _sig(c) for o in olds)]


def check(D, sym, d=None):
    d = d if d is not None else (_j(_set_path(D, sym), {}) or {})
    return record_problems(D, sym, d, new_indexes(D, sym, d))


CA_PATH = 'valuation/data/card_answers.json'


def _loads(t):
    try: return json.loads(t) if t else None
    except (ValueError, TypeError): return None


def unproven_sets(root=None):
    """Changed round sets (vs HEAD) whose new decision records cannot be proven in this container. The nightly's data save leaves
    them out (they stay on disk for the thread that owns them), so an unproven record is never committed and one such file never
    stops the whole save. Kilian 2026-12-21: "no, this didn't work because you started lying anyways"."""
    import subprocess
    root = root or ROOT
    g = ['git', '-c', 'safe.directory=*', '-C', root]
    r = subprocess.run(g + ['status', '--porcelain', '-z', '--untracked-files=all', '--', ':(glob)valuation/runs/*/*/supervisor.json'],
                       capture_output=True, text=True, timeout=300)
    if r.returncode: raise RuntimeError('git status failed: ' + r.stderr[:200])
    paths = [e[3:] for e in r.stdout.split('\0') if len(e) > 3 and not e.startswith('D')]  # source: git-status(1) porcelain v1 "XY PATH", path from column 3
    def read(p_):
        try: return open(os.path.join(root, p_), encoding='utf-8').read()
        except OSError: return ''
    def old(p_):
        x = subprocess.run(g + ['show', f'HEAD:{p_}'], capture_output=True, text=True, timeout=120)
        return x.stdout if x.returncode == 0 else ''
    return [p_ for p_ in paths if commit_problems([('M', p_)], read, old)]


def commit_problems(changes, read, old):
    """routines/precommit.py: records of his decision ADDED by the staged change (vs HEAD) must be proven.
    Kilian 2026-12-21: "no, this didn't work because you started lying anyways". Not run when old
    commits are re-judged (the nightly's container never saw the server's answers)."""
    P = []
    for st, path in changes:
        if st == 'D': continue
        m = re.fullmatch(r'valuation/runs/([^/]+)/([^/]+)/supervisor\.json', path)
        if m:
            d = _loads(read(path))
            if not isinstance(d, dict): continue
            D, s = m.groups()
            was = _loads(old(path))  # a round new to git is judged against its base round (update.json), as at gate
            for i, why in record_problems(D, s, d, new_indexes(D, s, d, base=was if isinstance(was, dict) else None)):
                P.append(f'{s} {D} card {i}: {why}')
        elif path == CA_PATH:
            now = (_loads(read(path)) or {}).get('answers') or []
            was = {json.dumps(r, sort_keys=True) for r in (_loads(old(path)) or {}).get('answers') or []}
            for r in now:
                if not isinstance(r, dict) or json.dumps(r, sort_keys=True) in was or r.get('status'): continue  # every row card_state reads as answered
                why = card_answer_problem(r)
                if why: P.append(f"card_answers row {r.get('sym')} {str(r.get('question'))[:60]!r}: {why}")
    return P


def card_answer_problems_for_set(sym, d):
    """Gate and finish: card_answers.json rows new against HEAD that close a card of this set are proven like the commit does."""
    import subprocess
    try: now = (json.load(open(os.path.join(HERE, 'data', 'card_answers.json'))) or {}).get('answers') or []
    except (OSError, ValueError): return []
    r_ = subprocess.run(['git', '-c', 'safe.directory=*', '-C', ROOT, 'show', 'HEAD:' + CA_PATH], capture_output=True, text=True)
    was = {json.dumps(r, sort_keys=True) for r in ((_loads(r_.stdout) or {}).get('answers') or [])}
    qs = {str(c.get('question')) for c in _cards(d) if isinstance(c, dict)}
    out = []
    for r in now:
        if isinstance(r, dict) and not r.get('status') and str(r.get('sym')) == sym and str(r.get('question')) in qs and json.dumps(r, sort_keys=True) not in was:
            why = card_answer_problem(r)
            if why: out.append(f"card_answers row {str(r.get('question'))[:60]!r}: {why}")
    return out


def card_answer_problem(r):
    """A traced answer row binds through the SET card with that question in the name's newest round holding it, never through
    text in the row: his tap on that card's rendering, with the row's pick."""
    import glob
    if not r.get('chose'): return 'a row that closes a card as answered must name his pick (`chose`), proven from his tap'
    sym = str(r.get('sym') or '')
    for p in sorted(glob.glob(os.path.join(RUNS, '*', sym, 'supervisor.json')), reverse=True):
        d = _j(p, {}) or {}
        c = next((x for x in _cards(d) if isinstance(x, dict) and str(x.get('question')) == str(r.get('question'))), None)
        if c is None: continue
        try: pick_proof(d, sym, c, r.get('chose'), r.get('card'))
        except Unproven as e:
            _log_refusal('card_answers', str(e), sym=sym, card=r.get('card')); return str(e)
        if kind_of(c) is not None: return None  # the set's own record is judged by record_problems
        # the row closes a card that has no record on the set: it is his pick, so the set must book it like a decided record
        D = os.path.basename(os.path.dirname(os.path.dirname(p)))
        dc = copy.deepcopy(d); i = next(j for j, x in enumerate(_cards(dc)) if isinstance(x, dict) and str(x.get('question')) == str(r.get('question')))
        _cards(dc)[i].update(status='decided', decided=dict(by='Kilian (card_answers row)', chose=r.get('chose'), card=r.get('card')))
        P = record_problems(D, sym, dc, [i])
        return '; '.join(w for _, w in P) if P else None
    return 'no round of this name has a card with that question'


def main(a):
    if not a: print(__doc__); return 1
    if a[0] == 'render':
        D, s, n = a[1], a[2], int(a[3]); d = _j(_set_path(D, s), {}) or {}
        q, labs, P = render(d, s, _cards(d)[n])
        print(json.dumps(dict(question=q, labels=labs, problems=P, post_as='N. ' + q + '  (open with the card number, RULES 48; the number is not part of the card)'), indent=1)); return 1 if P else 0
    if a[0] == 'book':
        book(a[1], a[2], int(a[3]), a[a.index('--card') + 1]); return 0
    if a[0] == 'check':
        P = check(a[1], a[2]); print(json.dumps(P, indent=1)); return 1 if P else 0
    print(__doc__); return 1


if __name__ == '__main__':
    import cli_words; cli_words.only('render D SYM N', 'book D SYM N [--card TEXT]', 'check D SYM')
    sys.exit(main(sys.argv[1:]))
