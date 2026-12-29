"""Scoped finish for a narrow model fix on a finished round (Kilian 2026-11-30: "for narrow fixes like this you shouldn't be blocked
for completing just the relevant work, fix that"; RULES.md 28). NVDA's cash-tax line was refused over three stale sources and 102
outdated alternatives the change never touched; MRVL hit the same with rules 25 and 23.

  python3 name_update.py fix U SYM BUILD.py [build args]

Runs every finish check on the round before the build script and again after it, then sorts each open finding:
  REFUSES when the finding is new (absent before the build), or when it touches the change: it names a touched row, driver or
          judgment item, cites a source the build added or edited, is about a source a touched row cites, sits on a changed path, or
          (consensus) its booked figure moved. A finding that reads the same before and after stays open when the build changed only
          words of the thing it names (2026-12-22: a one-sentence fix was refused over the unchanged quarters of its row).
  INFO    when it was already open before the build and touches none of that: listed in the finish flags, never a stop.
Touched = what the build changed in supervisor.json (sizing fields written by judgment_check.size are not changes):
  rows      inputs_detail rows, drivers, judgment_alternatives items and cards whose content is new or changed;
  paths     the changed leaf paths under model.reconciled_inputs; an alternative whose patch path overlaps one is touched;
  sources   sources added or edited, plus every source the touched rows, items and cards cite. Each touched source is also
            screened for currency (timeliness.screen) whatever the gate's scope.
The whole-set checks (one EPS, EPS tie-out, shared drivers and markets, ...) follow the same rule since 2026-12-22: last_step.py
holds them in one list, and the few reasons that refuse whatever was there before (its ALWAYS). Refused builds are undone in memory (every file of runs/U/SYM restored, new ones
removed); no copy is written. Full updates keep `name_update.py finish`.
Source trace (RULES 7, source_trace.py): every figure in a source the fix adds, or names by URL, or quotes in its docstring is
traced in supervisor.json source_trace to each driver it bears on, changed or with a reason that shows the model's number.
A fix is carried whatever its size, on a finished round too: errors never wait for the next update."""
import functools, json, os, re, signal, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.path.join(HERE, 'runs')
sys.path.insert(0, HERE)
import held
SIZING = {'research_target', 'fv_effect_pct', 'sized', 'size_error', 'plausibility', 'outputs', 'derived', 'aid', 'sizing', 'base_notes_removed', 'would_fail', 'would_fail_of'}
TOP_SKIP = {'judgment_alternatives_sized', 'citation_audit'}
IDK = ('id', 'input', 'item')  # list entries keyed by identity, so a removed-and-appended row diffs as itself


def _strip(x):
    if isinstance(x, dict): return {k: _strip(v) for k, v in x.items() if k not in SIZING}
    if isinstance(x, list): return [_strip(v) for v in x]
    return x


def _ident(v):
    if isinstance(v, dict):
        for k in IDK:
            if v.get(k) is not None: return str(v[k])
    return None


def leaves(x, p=()):
    """{path tuple: leaf value}; list entries with an id / input / item are keyed by it, others by index."""
    out = {}
    if isinstance(x, dict):
        if not x: out[p] = {}
        for k, v in x.items(): out.update(leaves(v, p + (str(k),)))
    elif isinstance(x, list):
        if not x: out[p] = []
        ids = [_ident(v) for v in x]
        keyed = all(ids) and len(set(ids)) == len(ids)
        for j, v in enumerate(x): out.update(leaves(v, p + ((ids[j] if keyed else j),)))
    else: out[p] = x
    return out


def changed_paths(a, b):
    A, B = leaves(a), leaves(b)
    return sorted({k for k in set(A) | set(B) if A.get(k, KeyError) != B.get(k, KeyError)}, key=str)


@functools.lru_cache(None)
def patch_tokens(path):
    """'drivers[id=acie].quarters[8:16]' -> ('drivers', 'acie', 'quarters'); slices cover the whole list (coarse on purpose)."""
    out = []
    for seg in str(path).split('.'):
        m = re.fullmatch(r'([^\[\]]+)((?:\[[^\]]+\])*)', seg)
        if not m: return tuple(out + [seg])
        out.append(m.group(1))
        for s in re.findall(r'\[([^\]]+)\]', m.group(2)):
            if ':' in s: return tuple(out)
            out.append(s.split('=', 1)[1] if '=' in s else int(s) if s.lstrip('-').isdigit() else s)
    return tuple(out)


def _overlap(p, q):
    n = min(len(p), len(q)); return n > 0 and tuple(map(str, p[:n])) == tuple(map(str, q[:n]))


def _prose(p, x, y):
    """Is this change one wording for another? Only the fields the sentence checks read as text count (forecast_lint._texts): a figure, formula or
    period can be stored as text too."""
    return isinstance(x, str) and isinstance(y, str) and (p[-1] in ('derivation', 'quarter_derivation') or p[0] == 'guidance_check' and p[-1] in ('why', 'drivers_note')
                                                      or p[:3] == ('driver_build', 'quarters', 'constants_note'))


def worded(b, a, T):
    """Touched names where the build changed only words: no figure, path, label, list or patch differs."""
    def only(x, y):
        if x is None or y is None: return False
        X, Y = leaves(x), leaves(y)
        return set(X) == set(Y) and all(X[k] == Y[k] or _prose(k, X[k], Y[k]) for k in X)
    RI = lambda S: (S.get('model') or {}).get('reconciled_inputs') or {}
    out, bad = set(), set()
    for lab, L0, L1, key in (('rows', RI(b).get('inputs_detail'), RI(a).get('inputs_detail'), 'input'), ('drivers', RI(b).get('drivers'), RI(a).get('drivers'), 'id'),
                             ('items', b.get('judgment_alternatives'), a.get('judgment_alternatives'), 'item')):
        by = lambda L: {str(x.get(key)): x for x in L or [] if isinstance(x, dict) and x.get(key) is not None}
        o, n = by(L0), by(L1)
        for x in T[lab]:
            if o.get(x) == n.get(x): continue  # touched through another list, judged there
            (out if lab != 'items' and only(o.get(x), n.get(x)) else bad).add(x)  # an edited alternative or card is judged whole
    o, n = b.get('judgment_calls_for_kilian') or [], a.get('judgment_calls_for_kilian') or []
    bad |= {str(n[i].get('item')) for i in T['cards'] if n[i].get('item') and (i >= len(o) or o[i] != n[i])}  # a card is judged whole
    A, B = leaves(RI(b)), leaves(RI(a))
    for p in T['paths']:  # a changed place in the model
        (out if _prose(p, A.get(p), B.get(p)) else bad).update(_place(p))
    return out - bad


def _place(p):
    """What a changed place is called: the start of its path, and for a constant or its note the name its findings carry (2026-12-22: without it
    new numbers under an old flagged sentence of a constant read as untouched)."""
    out = {'.'.join(map(str, p[:3]))}
    if len(p) > 3 and p[:2] == ('driver_build', 'quarters') and p[2] in ('constants', 'constants_note'): out.add(f'constant {p[3]}')  # source: places in the path driver_build.quarters.constants.NAME
    return out


def touched(before, after):
    """What the build changed: dict(paths, rows, items, cards, sources, urls, names)."""
    import timeliness
    b, a = _strip(before), _strip(after)
    RIb = (b.get('model') or {}).get('reconciled_inputs') or {}; RIa = (a.get('model') or {}).get('reconciled_inputs') or {}
    paths = changed_paths(RIb, RIa)
    T = dict(paths=paths, rows=set(), drivers=set(), items=set(), cards=set(), sources=set(), urls=set(), top=set())
    by = lambda L, k: {str(x.get(k)): x for x in L or [] if isinstance(x, dict) and x.get(k) is not None}
    for k, key, lab in (('inputs_detail', 'input', 'rows'), ('drivers', 'id', 'drivers')):
        o, n = by(RIb.get(k), key), by(RIa.get(k), key)
        T[lab] = {x for x in set(o) | set(n) if o.get(x) != n.get(x)}
    o, n = by(b.get('judgment_alternatives'), 'item'), by(a.get('judgment_alternatives'), 'item')
    T['items'] = {x for x in set(o) | set(n) if o.get(x) != n.get(x)}
    for x, it in n.items():  # an alternative on a changed path
        if any(_overlap(patch_tokens(pt.get('path')), p) for al in ('alternatives', 'rejected_alternatives') for alt in it.get(al) or []
               for pt in alt.get('patch') or [] if isinstance(pt, dict) for p in paths): T['items'].add(x)
    T['items'] |= {x for x in n if x in T['rows'] | T['drivers']}
    co, cn = b.get('judgment_calls_for_kilian') or [], a.get('judgment_calls_for_kilian') or []
    T['cards'] = {i for i, c in enumerate(cn) if (co[i] if i < len(co) else None) != c or str(c.get('item')) in T['items']}
    T['items'] |= {str(cn[i].get('item')) for i in T['cards'] if cn[i].get('item')}
    so, sn = b.get('sources') or [], a.get('sources') or []
    T['sources'] = {i + 1 for i, x in enumerate(sn) if (so[i] if i < len(so) else None) != x}
    T['top'] = {k for k in set(a) | set(b) if k not in TOP_SKIP | {'model', 'sources', 'judgment_alternatives', 'judgment_calls_for_kilian'} and a.get(k) != b.get(k)}
    T['top'] |= {k for k in set((a.get('model') or {})) | set((b.get('model') or {})) if k != 'reconciled_inputs'
                 and (a.get('model') or {}).get(k) != (b.get('model') or {}).get(k)}
    cite = [x for x in RIa.get('inputs_detail') or [] if str(x.get('input')) in T['rows']]
    cite += [x for x in RIa.get('drivers') or [] if str(x.get('id')) in T['drivers']]
    cite += [n[x] for x in T['items'] if x in n] + [cn[i] for i in T['cards']]
    LA = leaves(RIa); pre = {p[:3] for p in paths if p and p[0] not in ('inputs_detail', 'drivers')}
    cite += [v for k, v in LA.items() if k[:3] in pre]  # the changed branch only (driver_build.quarters.X), not all of driver_build
    if cite: T['sources'] |= {i for i in timeliness.cited_ids(cite) if 1 <= i <= len(sn)}
    T['urls'] = {sn[i - 1].get('url') for i in T['sources'] if sn[i - 1].get('url')}
    T['edited'] = {i + 1 for i, x in enumerate(sn) if (so[i] if i < len(so) else None) != x}  # added or edited, not only cited
    for k, key, lab in (('inputs_detail', 'input', 'rows'), ('drivers', 'id', 'drivers')):  # or newly relied on by a touched row
        o, n = by(RIb.get(k), key), by(RIa.get(k), key)
        for x in T[lab] & set(n): T['edited'] |= set(timeliness.cited_ids([n[x]])) - set(timeliness.cited_ids([o[x]] if x in o else []))
    T['words'] = worded(b, a, T)
    T['model'] = T['rows'] | T['drivers'] | {n for p in paths for n in _place(p)}
    T['names'] = T['model'] | T['items']
    return T


def summary(T):
    return dict(paths=['.'.join(map(str, p)) for p in T['paths']][:40], n_paths=len(T['paths']), rows=sorted(T['rows']), drivers=sorted(T['drivers']),
                items=sorted(T['items']), cards=sorted(T['cards']), sources=sorted(T['sources']), top=sorted(T['top']))


def _exit_lines(fn, *a):
    """A refuse() that sys.exits -> its finding lines (the indented ones), else []."""
    try: fn(*a)
    except SystemExit as e:
        L = [l.strip() for l in str(e.code or '').splitlines() if l.startswith('  ')]
        return L or [str(e.code)[:300]]
    return []


def lint_findings(L, S):
    """forecast_lint's failures of set S in the form classify reads, in the same order."""
    import forecast_lint, run_digest
    return [dict(check='forecast_lint (RULES 7/7)', key=f"forecast_lint (RULES 7/7)|{f['key']}", text=f"[{f['rule']}] {f['where']}: {f['why']}",  # source: the rule's name in a label, no cutoff
                 hay=f"{f['where']} {f.get('sentence') or ''}", urls=set(), srcs=set(run_digest.src_ids(f.get('sentence') or '')), value=f.get('value'))
            for f in forecast_lint.by_words(L, S)]


# RULES 7 (Kilian 2026-12-14, CRDO exempt share: a fit to past shares was sized before finish refused it) with RULES 28: sizing stops on what the
# edit adds or touches, as a narrow fix does (2026-12-22: Snowflake's and Netflix's sizing stopped on problems that were there before the edit).
def for_sizing(U, s, S):
    """(stop, open before) among the round's forecast failures. Before the round has passed its gate every failure stops. After it, one stops when
    the round's committed copy or the copy its last review saw lacks it, or when it sits on what changed since either. If neither comparison can
    be made, every failure stops."""
    import forecast_lint, pick_check, subprocess
    L = forecast_lint.round_fail(U, s); rd = f'{RUNS}/{U}/{s}'
    if not L: return [], []
    try: passed = json.load(open(f'{rd}/citation_audit.json')).get('clean') is True
    except (OSError, ValueError, AttributeError): passed = False
    if not passed: return L, []
    try:
        old = [json.loads(subprocess.run(['git', '-C', RUNS, '-c', 'safe.directory=*', 'show', f'HEAD:./{U}/{s}/supervisor.json'], capture_output=True, check=True).stdout)]
        n, seen = pick_check.last_gated(rd)
        if n is not None and seen is None: return L, []  # a reviewed copy that cannot be read
        old += [seen] if seen else []
        now, stop = lint_findings(L, S), set()
        for S0 in old:
            stop |= {f['key'] for f in classify(lint_findings(forecast_lint.round_fail(U, s, sup=S0), S0), now, touched(S0, S))[0]}
    except Exception: return L, []
    return [f for f, x in zip(L, now) if x['key'] in stop], [f for f, x in zip(L, now) if x['key'] not in stop]


_CODE = {}


def _code():
    """One mark for the code of the forecast check and everything it imports from this folder."""
    if not _CODE:
        import glob, hashlib
        names = {os.path.basename(p)[:-3] for p in glob.glob(f'{HERE}/*.py')}; todo, seen = ['forecast_lint', 'scoped_finish'], {}  # source: [:-3] takes '.py' off a file name
        while todo:
            m = todo.pop()
            if m in seen: continue
            seen[m] = open(f'{HERE}/{m}.py', encoding='utf-8').read()
            todo += [x for l in re.findall(r'^\s*(?:import|from)\s+([\w, ]+)', seen[m], re.M) for x in re.findall(r'\w+', l) if x in names]
        _CODE['sha'] = hashlib.sha256('\n'.join(f'{k}\n{seen[k]}' for k in sorted(seen)).encode()).hexdigest()
    return _CODE['sha']


def _shared(s):
    """One mark for the figures several names share, and for the other companies' own figures a row of this name is tied to: a changed one
    voids what was judged against the old."""
    import glob, hashlib, shared_inputs
    tied = [shared_inputs.held_values(sym, e['tied_labels']) for e in shared_inputs.load()['entries'].values() if e['owner'] == s for sym in (e.get('tied') or {}).values()]
    L = sorted(glob.glob(f'{HERE}/driver_models/shared/*.json')) + [f'{HERE}/driver_models/shared_markets.json', f'{HERE}/driver_models/shared_inputs.json']
    return hashlib.sha256(b'\n'.join([open(p, 'rb').read() for p in L if os.path.exists(p)] + [json.dumps(tied).encode()])).hexdigest()


def _patches(hay, patch, text):
    """Which patches of an option are on the series a failure names: its texts (text), or its figures."""
    out = []
    for pt in patch:
        k = patch_tokens(pt.get('path')); is_text = k[-1:] in (('derivation',), ('quarter_derivation',))
        nm = {str(k[1])} if len(k) > 1 and k[0] in ('drivers', 'inputs_detail') else _place(k)
        if is_text == text and _hit(nm, hay): out.append(pt)
    return out


def _would(U, s, S, B, alt, nums=None):
    import forecast_lint, last_step, pick_write
    patch = alt['patch']; P, w = pick_write.sized(S, U, s, alt)  # the set as it is once the option is booked
    L = forecast_lint.round_fail(U, s, sup=P); N = lint_findings(L, P); T = touched(S, P)
    out = [x['text'][:300] for x in classify(B, N, T)[0]] + [l for l in pick_write.stuck(w['lines']) if 'NOT synced' in l]
    for f in classify(B, B, T)[0]:  # a series with a failure of its own: replaced, not built on
        fig = _patches(f['hay'], patch, False)
        if any('value' not in pt for pt in fig): out.append(f"scales or adds to a forecast the check rejects ({f['text'][:200]}): give its new values and its own derivation")
        elif fig and not _patches(f['hay'], patch, True): out.append(f"gives new values for a forecast the check rejects ({f['text'][:200]}) with no derivation of its own: patch that series' derivation too")
    out += [x[:300] for x in last_step.option_numbers(U, s, S, P, last_step.numbers(U, s, S) if nums is None else nums, T)]  # source: the length the lines above print
    return list(dict.fromkeys(out))


def known_failures(U, s, S, card):
    """[(key, failure, the card's plain sentence for it)]: what the forecast check already refuses in the live figures the card's options change.
    [] on a card with no option that keeps them. The key holds the rule and the place, so it stays the same while the failure does."""
    import copy, forecast_lint, judgment_check
    on = [o for o in card.get('options') or [] if isinstance(o, dict)]
    if not any(o.get('booked') is True for o in on): return []
    A = {a.get('aid'): a for it in S.get('judgment_alternatives') or [] if str(it.get('item')) == str(card.get('item')) for a in it.get('alternatives') or []}
    B = lint_findings(forecast_lint.round_fail(U, s, sup=S), S); out = {}
    for o in on if B else []:
        patch = (A.get(o.get('alt')) or {}).get('patch')
        if not patch: continue
        P = copy.deepcopy(S); judgment_check.apply_patches(P['model']['reconciled_inputs'], patch)
        for f in classify(B, B, touched(S, P))[0]: out[f['key'].split('|', 1)[1]] = f['text']
    said = card.get('known_failures') or {}
    return [(k, t, str(said.get(k) or '').strip()) for k, t in out.items()]


@held.one_round()  # what no option changes is read once, before _side_by_side starts its copies
def would_fail(U, s, S, alts):
    """Gives each option (an alternative with a patch) would_fail: what the forecast check and the shared-figure checks (last_step.NUMBERS) would
    refuse if it were booked, beyond what they already say of the booked set elsewhere; [] when nothing. One already judged on the same sets and code is not judged again."""
    import forecast_lint, hashlib, last_step
    strip = lambda x: json.dumps(_strip(x), sort_keys=True)
    base = {k: v for k, v in S.items() if k not in TOP_SKIP | {'judgment_alternatives', 'judgment_calls_for_kilian'}}  # what the check reads
    base = hashlib.sha256((_code() + _shared(s) + strip(base) + strip(sorted(forecast_lint.decided_items(S)))).encode()).hexdigest()
    mark = lambda a: hashlib.sha256((base + strip([a['patch'], a.get('coupled')])).encode()).hexdigest()
    todo = [a for a in alts if a.get('patch') and (not isinstance(a.get('would_fail'), list) or a.get('would_fail_of') != mark(a))]
    if not todo: return
    B = lint_findings(forecast_lint.round_fail(U, s, sup=S), S); nums = last_step.numbers(U, s, S)
    def one(i):
        try: return _would(U, s, S, B, todo[i], nums)
        except Exception as e: return [f'the forecast check could not read it ({type(e).__name__}: {str(e)[:160]})']
    for a, r in zip(todo, _side_by_side(one, len(todo))): a['would_fail'], a['would_fail_of'] = r, mark(a)


def _side_by_side(one, n, most=4):
    """[one(0), ..., one(n-1)], in up to `most` copies of this process."""
    k = min(most, n, os.cpu_count() or 1)
    if k < 2: return [one(i) for i in range(n)]
    pipes = []
    for w in range(k):
        r, p = os.pipe(); pid = os.fork()
        if pid == 0:
            code = 1
            try:
                os.close(r)
                with os.fdopen(p, 'w') as f: json.dump({i: one(i) for i in range(w, n, k)}, f)
                code = 0
            finally: os._exit(code)
        os.close(p); pipes.append((r, pid))
    out = {}
    try:
        for r, pid in pipes:
            with os.fdopen(r) as f: t = f.read()
            os.waitpid(pid, 0)
            try: out.update(json.loads(t))
            except ValueError: pass
    except BaseException:  # stopped from outside (a time limit): no copy runs on, holding the caller's output open
        for _, pid in pipes:
            try: os.kill(pid, signal.SIGKILL)
            except OSError: pass
        raise
    return [out[str(i)] if str(i) in out else one(i) for i in range(n)]  # one whose copy died is judged here


def findings(U, s):
    """Every scoped check's open findings: dict(check, key, text, hay, urls, srcs, value)."""
    import timeliness, speaker, judgment_check, consensus_gap, forecast_lint, run_digest
    rd = f'{RUNS}/{U}/{s}'; S = json.load(open(f'{rd}/supervisor.json')); src = S.get('sources') or []
    url = lambda i: (src[i - 1].get('url') if isinstance(i, int) and 1 <= i <= len(src) else None)
    F = []
    def add(check, key, text, hay='', urls=(), srcs=(), value=None):
        F.append(dict(check=check, key=f'{check}|{key}', text=text, hay=str(hay), urls={u for u in urls if u}, srcs=set(srcs), value=value))
    F += lint_findings(forecast_lint.round_fail(U, s), S)
    for f in consensus_gap.round_fail(U, s, step='finish'):
        add('consensus_gap (RULES 25)', f['key'], f"[{f['rule']}] {f['where']}: {f['why']}", f['where'], value=f.get('value'))
    for r in timeliness.gate_check(rd):
        add('timeliness (RULES 14)', f"{r['origin']}|{r['source_url']}", f"[{r['result']}] {r['item']}: {r['value']}; {r['page_shows']}", r['item'], urls=[r['source_url']])
    for f in speaker.check_set(S, src):
        add('speaker (RULES 15)', f"set|{url(f['src'])}|{f.get('where')}|{f.get('figure')}|{f['result']}",
            f"[{f['result']}] src {f['src']} {f['title'][:100]} | {f.get('where') or ''} {f.get('figure') or ''}: {f['why']}", f.get('where') or '',
            urls=[url(f['src'])], srcs=[f['src']])
    for l in _exit_lines(speaker.refuse, U, s, 'finish'):
        add('speaker (RULES 15)', f'gate|{re.sub(r"[0-9.,]+%?", "#", l)}', l, l, urls=re.findall(r'https?://\S+', l), srcs=run_digest.src_ids(l))
    cards = S.get('judgment_calls_for_kilian') or []
    for v in judgment_check.check(U, s, S, lint=False):  # forecast_lint ran above, scoped
        w = str(v['where']); m = re.match(r'card (\d+)', w)
        hay = w + (' ' + str(cards[int(m.group(1))].get('item') or '') if m and int(m.group(1)) < len(cards) else '')
        add('judgment_check (RULES 4/24i)', f"{v['rule']}|{w}", f"[{v['rule']}] {w}: {v['why']}", hay, srcs=run_digest.src_ids(v['why']))
    return F


def _hit(names, hay):
    return any(re.search(r'(?<![\w.])' + re.escape(n) + r'(?![\w])', hay) for n in names if n)


def classify(before, after, T):
    """(refuse, info): new findings and findings on what the change touched refuse; the rest were open before and are info."""
    # The forecast check reads the model's inputs (and which calls Kilian decided), so an edit to an option or a card of a series is no edit of its forecast (NFLX 2026-12-22:
    # five failures of sub_rev and ad_rev stopped sizing although no driver had changed since the review).
    B = {f['key']: f for f in before}; R, I = [], []
    for f in after:
        b = B.get(f['key']); why = None
        if b is None: why = 'new with this change'
        elif f['urls'] & T['urls'] or f['srcs'] & (T['sources'] if f['check'].startswith('speaker') else T['edited']): why = 'cites a touched source'
        elif _hit(T['model' if f['check'].startswith('forecast_lint') else 'names'] - (T['words'] if f['text'] == b['text'] and f['value'] == b['value'] else set()), f['hay']): why = 'on a touched row, driver, item or path'
        elif f['value'] != b['value']: why = 'its figure moved with this change'
        elif f['check'].startswith('consensus_gap') and any(p[:1] == ('reference',) and len(p) > 1 and str(p[1]).startswith('consensus') for p in T['paths']):
            why = 'the change edits the consensus rows'
        (R if why else I).append(dict(f, why=why))
    return R, I


def touched_source_flags(U, s, T):
    """Every touched source screened for currency, whatever the gate's scope (a consensus page added by the fix too)."""
    import timeliness, datetime
    S = json.load(open(f'{RUNS}/{U}/{s}/supervisor.json')); src = S.get('sources') or []; d = datetime.date.today().isoformat(); out = []
    for i in sorted(T['sources']):
        f = timeliness.screen(src[i - 1], d, src)
        if f: out.append(dict(check='timeliness (RULES 14)', key=f'touched|{i}', text=f"[{f['result']}] src {i} {str(f.get('title'))[:100]}: published {f.get('published')}, {f['kind']}",
                              hay='', urls={src[i - 1].get('url')}, srcs={i}, value=None, why='a touched source'))
    return out


def touched_source_notes(U, s, T):
    """Touched sources older than timeliness's unsourced age guide: notes only (Kilian 2026-12-21: the windows were made up)."""
    import timeliness, datetime
    S = json.load(open(f'{RUNS}/{U}/{s}/supervisor.json')); src = S.get('sources') or []; d = datetime.date.today().isoformat(); out = []
    for i in sorted(T['sources']):
        n = timeliness.window_note(src[i - 1], d)
        if n: out.append(dict(check='timeliness (RULES 14)', key=f'note|{i}', text=f"src {i} {str(src[i - 1].get('title'))[:100]}: {n}",
                              hay='', urls={src[i - 1].get('url')}, srcs={i}, value=None, why=None, note=True))
    return out


def _snap(rd):
    from concurrent.futures import ThreadPoolExecutor
    ps = [os.path.join(r, f) for r, _, fs in os.walk(rd) for f in fs]
    def read(p):
        with open(p, 'rb') as h: return h.read()
    with ThreadPoolExecutor(32) as ex: return dict(zip(ps, ex.map(read, ps)))  # source: fscache.py's count for this network folder, speed only: one at a time took 7.5 s for 90 files (2026-12-24)


def _restore(rd, snap):
    for r, _, fs in os.walk(rd):
        for f in fs:
            p = os.path.join(r, f)
            if p not in snap: os.remove(p)
    for p, b in snap.items():
        if not os.path.exists(p) or open(p, 'rb').read() != b:
            os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(b)


_LEN = lambda f: None if 'reconciled_inputs.older_picks' in f['text'] else 400  # source: the length these lines had; one on his older picks names each card and ends with what to write, so it is printed whole


# RULES 28: lists early the refusals the scoped finish of a fix would make; it refuses nothing of its own
def preview(U, s, build, args=()):
    """Every refusal a fix would meet before the engine runs (2026-12-16, INTC 11-24: the pick re-check passed three builds that
    this step then refused 38 times; nothing ran these checks before the fix). Applies the build, classifies like run(), and
    ALWAYS restores the round. Returns (refusal lines, open-before count, pick_check.set_md5 of the set as the build left it, what waits for a reader).
    The last are kept apart: step_check.py brief starts those readers in one batch, and the pick re-check's brief wants the rest clean first."""
    import last_step, pick_check
    bef = last_step.before(U, s)
    import runlock  # what is put back at the end is what stands here once no other run is changing this company (runlock.turn)
    if runlock.sure(): bef = last_step.before(U, s)
    rd = f'{RUNS}/{U}/{s}'; snap = _snap(rd)
    def undo(msg): raise SystemExit(msg)
    try:
        try: R, I, T, S0, S1, v0 = _classified(U, s, build, args, undo, bef, ('set', 'tail'))
        except SystemExit as e: return [f'REFUSED before classifying: {str(e.code)[:1500]}'], 0, None, []
        md5 = pick_check.set_md5(open(f'{rd}/supervisor.json', 'rb').read())
        try:  # 2026-12-22 (Credo: tied inputs were found one at a time, each after a sizing): information, never a refusal
            import linked_inputs
            for l in linked_inputs.for_build(U, s, S0, S1): print(l)
        except (Exception, SystemExit) as e: print(f'inputs tied to the change NOT LISTED ({type(e).__name__}: {str(e)[:200]})')
        import step_check
        line = lambda f: f"{f['check']} ({f.get('why', '')}): {f['text'][:_LEN(f)]}"; W = [f for f in R if step_check.reader_line(U, s, f['check'], f['text'])]
        return [line(f) for f in R if f not in W], len(I), md5, [line(f) for f in W]
    finally:
        _restore(rd, snap)


def run(U, s, build, args=(), bef=None):
    """Snapshot (memory), findings before, run the build, size, findings after, classify. Refusal restores the round and exits.
    bef: last_step.before(U, s), what the whole-set checks found on the live set as committed (None: nothing is already live).
    Returns (touched summary, info lines, before-fix model value, tie-out result)."""
    import runlock
    if runlock.sure() and bef is not None:
        import last_step
        bef = last_step.before(U, s)
    rd = f'{RUNS}/{U}/{s}'; snap = _snap(rd)
    def undo(msg):
        _restore(rd, snap); sys.exit(msg + f'\nThe build was undone: runs/{U}/{s} is as it was before the fix.')
    # with the pick re-check, so a refusal undoes the build before the engine
    R, I, T, S0, S1, v0 = _classified(U, s, build, args, undo, bef, ('set', 'tail'))
    print(json.dumps(dict(touched=summary(T), refused=len(R), info=len(I)), indent=1))
    if R:
        undo(f'REFUSED (scoped finish, RULES.md 28): {s} {U}: {len(R)} problem(s) on what this fix touches or adds:\n'
             + '\n'.join(f"  {f['check']} ({f['why']}): {f['text'][:_LEN(f)]}" for f in R)
             + '\nFix them in the build (they touch the change, so no override exists; Kilian 2026-11-25: "there is absolutely no bypass permitted").')
    import last_step
    tie = last_step.tie(U, s)
    info =[f"{'NOTE (not a refusal)' if f.get('note') else 'OPEN BEFORE THIS FIX (info, untouched by it; RULES 28)'}: {f['check']}: {f['text'][:300]}" for f in I]
    return summary(T), info, v0, tie


def _classified(U, s, build, args, undo, bef=None, when=('set',)):
    """Apply the build and classify every scoped finding: (refused, open before, touched, S0, S1, model value before)."""
    import subprocess, judgment_check, last_step
    rd = f'{RUNS}/{U}/{s}'; sp = f'{rd}/supervisor.json'
    ca = f'{rd}/citation_audit.json'
    if not (os.path.exists(ca) and json.load(open(ca)).get('clean') is True): last_step.always('gate', f'{s}: {ca} missing or not clean: a fix applies to a gated round')
    if not os.path.exists(build): last_step.always('build', f'no build script {build}')
    S0 = json.load(open(sp))
    v0 = (json.load(open(f'{rd}/model_engine.json')) if os.path.exists(f'{rd}/model_engine.json') else {}).get('model_fair_value')
    F0 = findings(U, s)
    r = subprocess.run([sys.executable, os.path.abspath(build), *args], cwd=os.path.dirname(os.path.abspath(build)), capture_output=True, text=True,
                       env=dict(os.environ, SCOPED_FINISH_ROUND=f'{U}/{s}'))  # judgment_check.size: forecast check scoped here, not whole-round
    print(r.stdout[-2000:], r.stderr[-800:], sep='')
    if r.returncode: undo(f'{s}: build {build} failed (exit {r.returncode})')
    import derived_sync  # 2026-12-10 (NVDA fcf_conv): engine-derived drivers follow the fixed set, so a fix that moves revenue carries them
    for l_ in derived_sync.run(U, s): print(l_)
    S1 = json.load(open(sp)); T = touched(S0, S1)
    if not (T['paths'] or T['rows'] or T['drivers'] or T['items'] or T['cards'] or T['sources'] or T['top']): undo(f'{s}: the build changed nothing in {sp}')
    import forecast_lint  # RULES 7 (Kilian 2026-12-14, CRDO exempt share): a build that fits a path passes only on a clean forecast check
    fh = forecast_lint.fit_hits(open(os.path.abspath(build)).read())
    if fh:
        F = forecast_lint.round_fail(U, s)
        if F: undo(f'REFUSED (scoped finish, RULES 7): {s} {U}: build {os.path.basename(build)} fits a path ({", ".join(fh)}) and the round has '
                   f'{len(F)} forecast failure(s); a fitted path passes only when the whole forecast check is clean:\n{forecast_lint._fail_lines(F)}')
    os.environ['SCOPED_FINISH_ROUND'] = f'{U}/{s}'
    try: judgment_check.size(U, s)  # sizes on the fixed set; a size the change pushed over 5% shows as a new finding
    finally: os.environ.pop('SCOPED_FINISH_ROUND', None)
    R, I = classify(F0, findings(U, s), T)
    seen = {u for f in R for u in f['urls']}; R += [f for f in touched_source_flags(U, s, T) if not f['urls'] & seen]
    I += touched_source_notes(U, s, T)  # past the unsourced age guide: a note, never a refusal (Kilian 2026-12-21)
    import source_trace  # RULES 7 (Kilian 2026-12-08, T: release cited for adds, its fiber ARPU figure never traced to hi_arpu)
    R += [dict(check='source_trace (RULES 7)', key=f'trace|{l}', text=l, hay='', urls=set(), srcs=set(), value=None, why='a source this fix adds or cites')
          for l in source_trace.fix_findings(U, s, S0, S1, build, T)]
    import relative_dates  # RULES 47 (Kilian 2026-12-10: INTC gatefix_1209 rewrote 'H2 2027' to '(no date given)'): a fix never drops a resolved date
    R += [dict(check='relative_dates (RULES 47)', key=f'reldate|{l}', text=l, hay='', urls=set(), srcs=set(), value=None, why='a resolved date this fix removed')
          for l in relative_dates.fix_findings(S0, S1)]
    r_, i_ = last_step.judge(U, s, bef, when)  # every whole-set check, before against after
    return R + r_, I + i_, T, S0, S1, v0
