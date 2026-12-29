"""Every whole-set check of name_update.py finish and fix, in one list, judged by one rule (RULES 28; Kilian 2026-11-30: "for narrow
fixes like this you shouldn't be blocked for completing just the relevant work"; 2026-12-22: "you said specifically that you had
fixed narrow-fix refusals so clearly that was incorrect").

Why it broke: the narrow-fix step was built 2026-11-30, and the checks added to it later (12-02 multiple re-mark spec, 12-10 pick
re-check, 12-15 tied companies and note tokens, 12-16 shared markets) looked only at the set after the fix. Broadcom's EV/FCF fix
was refused over its optics forecast, which it did not touch.

The rule:
  finish   refuses every finding.
  fix      runs each check before the build, on everything as committed in git, and again on the set after it. A finding that was
           there before, word for word, on nothing the fix touched, is carried: printed and flagged, never refused. Every other one
           refuses. On a round the page does not run on yet nothing is "already live", so every finding refuses.
  pick re-check  is judged by the row itself: unchanged by the fix is carried, whatever a checker now says of it (CHECKS `subject`).
Before = a process of its own in which every read of a tracked project file returns the content of git HEAD, whatever the file.
Untracked files and files outside the project are read as they are (it runs ahead of the build); a file a check writes goes to a
folder of that run's own. Only a check that raised, moved or deleted project files, or started a program other than curl has no
before; its findings then refuse and say why.

A new check goes into CHECKS: a function (U, s) -> [(text, hay)]. one finding for the smallest thing
that can be wrong on its own, text exactly the facts that decide it (one that grows is new, and no other change alters it); hay names the rows, drivers or legs it is about. test_last_step.py fails on any other way to refuse in the step.

    python3 last_step.py run U SYM [--head]     what each check finds (--head: on the committed state)
Tests: python3 test_last_step.py
"""
import collections, contextlib, datetime as dt, io, json, os, re, subprocess, sys, threading
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
ROOT = os.path.dirname(HERE)
RUNS = os.path.join(HERE, 'runs')
sys.path.insert(0, HERE)


def _set(U, s): return json.load(open(os.path.join(RUNS, U, s, 'supervisor.json')))
def _ri(S): return (S.get('model') or {}).get('reconciled_inputs') or {}
def _j(p): return json.load(open(p)) if os.path.exists(p) else {}


# ---------------------------------------------------------------- the checks: (U, s) -> [(text, hay)]
def note_tokens(U, s):
    import note_fill
    S = _set(U, s); out = []
    for w, p in note_fill.problems(S):
        x, ids = S, []  # the rows the text sits in, by name; list positions are left out, so a row added above does not make it new
        for k, i in re.findall(r'([^.\[\]]+)|\[(\d+)\]', w):
            try: x = x[int(i)] if i else x[k]
            except (KeyError, IndexError, TypeError, ValueError): break
            if isinstance(x, dict): ids += [str(x[n]) for n in ('id', 'input', 'item', 'name') if x.get(n)]
        out.append((f"{re.sub(r'\[\d+\]', '[]', w)} ({', '.join(ids)}): {p} names no number in the set", ' '.join(ids)))
    return out


def tied_companies(U, s):
    import shared_inputs
    rows = ' '.join(e['row'] for e in shared_inputs.load()['entries'].values() if e['owner'] == s and e.get('tied'))
    return [(t, rows) for t in shared_inputs.tie_problems(U, s)]


def shared_markets(U, s):
    import shared_markets as M
    ri = _ri(_set(U, s)); out = []
    for mid, m in M.load()['markets'].items():
        c = (m.get('consumers') or {}).get(s) or {}
        hay = ' '.join([mid, *(c.get('uses') or []), str(c.get('row') or '')])
        out += [(t, hay) for t in M.market_problems(ri, s, mid, m, U)]
    return out


def remark_spec(U, s):
    import multiple_remark as R
    legs = (_j(R.SPEC).get('names') or {}).get(s) or []; out = []
    for t in R.spec_problems(U, s, _ri(_set(U, s))) + R.pick_problems(_set(U, s), s, _j(R.SPEC)):
        m = re.match(r"peer (\S+) ", t)  # a peer's problem is about the legs that use that peer
        out.append((t, t + ' ' + ' '.join(R.legkey(l) for l in legs if m and m.group(1) in (l.get('peers') or []))))
    return out


def growth_factor(U, s):
    import exit_growth as G
    S = _set(U, s)  # due(): no subject words, so on a live round it stays an older problem whatever a fix touches; a new round's finish refuses it
    return [(t, 'growth_term horizon_multiples ' + t) for t in G.problems(U, s, S)] + [(t, '') for t in G.due(U, s, S)]


def one_eps(U, s):
    import one_eps as O
    legs = list(_legs(_ri(_set(U, s))))
    def about(t):  # the same thing under the name touched_names gives it
        m = re.search(r'horizon_multiples\[(\d+)\]', t); d = re.match(r'driver_build\.(\w+) sets (\S+):', t); c = re.match(r'scenario (.+?) patches ', t)
        return ' '.join([t] + ([legs[int(m[1])]] if m and int(m[1]) < len(legs) else []) + ([f'driver_build.{d[1]}.{d[2]}'] if d else [])
                        + ([f'scenarios.{c[1]}.deltas'] if c else []))
    return [(t, about(t)) for t in O.check_round(U, s) + O.alternatives_problems(U, s)]


def eps_tieout(U, s):
    import eps_tieout as E
    try: TIE[(U, s)] = E.refuse(U, s)  # prints every historical quarter's walk
    except SystemExit as e:
        if not getattr(e, 'fails', None): raise  # the set could not be read or computed: not checked
        TIE[(U, s)] = dict(excluded=E.excluded(_ri(_set(U, s)))[0])  # the report still lists every excluded quarter
        return e.fails
    return []


def shared_drivers(U, s):
    import shared_drivers as D, scoped_finish as F
    p = os.path.join(RUNS, U, s, 'supervisor.json'); ri = _ri(_set(U, s)); out = []
    Q = ri.get('quarters') or {}; rows = {x.get('id'): x for x in ri.get('drivers') or []}
    for b in D.diff(p, s):
        if b[1] == 'not applied':  # each formula in full: diff names only the first, cut short
            cut = tuple(D._uses_without_hs(ri))
            for k, v in F.leaves(ri.get('driver_build') or {}).items():
                w = '.'.join(['driver_build', *map(str, k)])
                if isinstance(v, str) and v.startswith(cut): out.append((f'{b[0]} not applied in {w}: {v}', '.'.join(w.split('.')[:3])))
            continue
        x, sp = rows.get(b[0]) or {}, D._spec(s, b[0])
        want = D.quarters(D.staged_spec(sp, x), Q['ends']) if sp and x.get('quarters') else None
        out.append((f"{b} differs from driver_models/shared/: set {x.get('quarters')}, file {want}", str(b[0])))  # every quarter, not the worst
    return out


def pick_recheck(U, s):
    import pick_check
    return [(f'[{i}] {t}', i) for i, t in pick_check.problems(U, s)]


def pick_subject(U, s, S, i):
    """What the pick finding with id i is about, in the set S. A checker may rule a row again while a fix is made, so what counts
    is whether the fix changed the row, never whether the finding or its words were there before (2026-12-22)."""
    import pick_check as P
    rule, rest = i.split('|', 1); RI = _ri(S); rows = P._rows(RI)
    if rule == 'pick-date-dropped':  # the periods the passage writes, and whether it says it has none: not its other words
        import relative_dates as R
        t = dict(P._passages(RI)).get(rest.split('|')[0]); C = R.Cal(RI)
        return None if t is None else [[m.group(0).strip() for m in R.PER.finditer(t) if R.period(m, C)], bool(R.NODATE.search(t))]
    if rest.startswith('date|'):  # a dated sentence no longer written: |text|hash at the end
        k = rest.rsplit('|', 2)[0]; o = P.text_review(os.path.join(RUNS, U, s), S).get(k) or {}
        return [o.get('lost'), sorted((w, t) for w, t in P._passages(RI) if 'date|' + P._owner(w, rows) == k)]
    k = rest.split('|')[0]; r = rows.get(k); src = S.get('sources') or []
    if r is None: return None
    n = [int(x) for x in r['source_ids'] if str(x).isdigit()] + [int(nm.split()[1]) for nm, _ in P._cites(list(r['texts'].values()), r['source_ids'], src)]
    return [r['values'], r['labels'], r['texts'], r['source_ids'], [src[j - 1] for j in sorted(set(n)) if 0 < j <= len(src)]]


def changed_inputs(U, s):
    u = _j(os.path.join(RUNS, U, s, 'update.json'))
    return [('update.json changed_inputs is empty', '')] if u.get('mode') == 'update' and not u.get('changed_inputs') else []


def provisional_deal(U, s):
    d = ((_j(os.path.join(RUNS, U, s, 'model_engine.json')).get('sets') or {}).get('supervisor') or {}).get('deal') or {}
    return [('deal_events is still marked provisional; the formal round sets provisional false (terms, odds and sources checked '
             'through the gate)', 'deal_events')] if d.get('provisional') else []


def post_print(U, s):
    import post_print_check
    return [(t, '') for t in post_print_check.problems(U, s, _j(os.path.join(RUNS, U, s, 'update.json')))]


TIE = {}  # {(U, s): the EPS tie-out's result, for the lines finish quotes}
# when: 'set' = on the set as the build left it (inside scoped_finish, so fixcheck shows it and a refusal undoes the build);
# 'tail' = after that, because the pick re-check reads a checker's result made after fixcheck; 'end' = reads the engine's output.
def steps(U, s):
    """step_check.py compares the set with the committed one itself, so on the committed state it has nothing to say."""
    if '--head' in sys.argv: return []
    import step_check
    return [(t, l) for t, l in step_check.move_problems(U, s)] + [(t, i.split('|')[1]) for i, t in step_check.problems(U, s)]


CHECKS = [
    dict(name='note tokens', when='set', fn=note_tokens, hint='fix the path (python3 note_fill.py show U SYM)'),
    dict(name='one EPS (RULES 27)', when='set', fn=one_eps, hint='remove the typed number; what the quarter path misses goes into the quarter lines'),
    dict(name='EPS tie-out (RULES 19)', when='set', fn=eps_tieout, hint='fix the set, or name the quarter in balance.nonop_excluded with reason and source'),
    dict(name='shared drivers', when='set', fn=shared_drivers, hint='change the shared file if the parameters moved, then python3 shared_drivers.py fill U SYM'),
    dict(name='one company, one number (RULES 54)', when='set', fn=tied_companies, hint='re-take the company values into the row'),
    dict(name='one market, one number (RULES 54)', when='set', fn=shared_markets, hint='use the figures in driver_models/shared_markets.json, or change that file with its source'),
    dict(name='multiple re-mark spec', when='set', fn=remark_spec, hint='edit data/multiple_remark.json'),
    dict(name='growth factor', when='set', fn=growth_factor, hint='python3 exit_growth.py sync U SYM; record the figures built with it in growth_term.carried'),
    dict(name='pick re-check (RULES 49)', when='tail', fn=pick_recheck, subject=pick_subject, hint='have the changed rows re-checked; card a contradiction, never fix it silently (python3 pick_check.py)'),
    dict(name='cuts, raises and jumps', when='tail', fn=steps, hint='rebuild the input from what its source says (python3 step_check.py check U SYM)'),
    dict(name='changed inputs', when='tail', fn=changed_inputs, hint='write what changed in update.json changed_inputs'),
    dict(name='provisional deal', when='end', fn=provisional_deal, hint='finish the formal round of the deal'),
    dict(name='post-print report (RULES 8)', when='end', fn=post_print, hint='write it in update.json what_changed'),
]
# The only other reasons the step may refuse, and why each is not about an old problem of the set.
ALWAYS = {
    'frozen': 'Kilian froze the name: no change to it at all',
    'forecasters': 'forecasters may not be rerun without his yes (RULES 21)',
    'backups': 'a backup copy in this round\'s own folder (RULES 34)',
    'gate': 'the round does not exist or its gate is not clean: a fix applies to a checked round',
    'build': 'the build script is missing, failed or changed nothing',
    'fit': 'the build fits a path while the forecast check is not clean (RULES 7, Kilian 2026-12-14, for the whole check)',
    'scoped': 'findings that are new, or on what the fix touched',
    'engine': 'the engine or the target calculation failed, so there is no new figure',
    'sheet': 'the model Sheet does not equal the engine: this fix\'s own output (RULES 11)',
}


# Every way the step could refuse besides CHECKS (test_last_step.py --sites lists them from the code), and why it cannot refuse over an old problem.
# test_last_step.py fails on a site that is not here. A new check does not belong here: put it in CHECKS.
_CMP = 'findings compared before and after by scoped_finish.classify'
_OWN = 'looks only at what this fix added, removed or cites'
_SAY = 'refuses nothing: figures or lines for the report'
SITES = {
    'findings: forecast_lint.round_fail': _CMP, 'findings: consensus_gap.round_fail': _CMP, 'findings: timeliness.gate_check': _CMP,
    'lint_findings: forecast_lint.by_words': 'names the findings of round_fail by their sentence, adds none',
    'findings: speaker.check_set': _CMP, 'findings: speaker.refuse': _CMP + ' (its exit is caught by _exit_lines)', 'findings: judgment_check.check': _CMP,
    'findings: run_digest.src_ids': _SAY, 'lint_findings: run_digest.src_ids': _SAY, 'touched: timeliness.cited_ids': _SAY,
    'touched_source_flags: timeliness.screen': _OWN, 'touched_source_notes: timeliness.window_note': _OWN,
    '_classified: source_trace.fix_findings': _OWN, '_classified: relative_dates.fix_findings': _OWN,
    '_classified: derived_sync.run': 'rewrites derived rows, refuses nothing', '_classified: judgment_check.size': 'sizes the set; its forecast check is scoped to the fix (SCOPED_FINISH_ROUND)',
    '_classified: forecast_lint.fit_hits': ALWAYS['fit'], '_classified: forecast_lint.round_fail': ALWAYS['fit'], '_classified: forecast_lint._fail_lines': ALWAYS['fit'],
    '_classified: undo REFUSED (scoped finish, RULES 7): : build fits a path ( ) an': ALWAYS['fit'],
    '_classified: undo : build failed (exit )': ALWAYS['build'], '_classified: undo : the build changed nothing in': ALWAYS['build'], '_batch_build: exit no build script': ALWAYS['build'],
    'run: undo Fix them in the build (they touch the change, so no override': ALWAYS['scoped'], 'run: exit The build was undone: runs/ / is as it was before the fix.': 'the exit undo() makes; each undo is listed itself',
    'preview: SystemExit': 'undo of fixcheck: the message becomes a line of its report', 'preview: raise': 'undo of fixcheck: the message becomes a line of its report',
    **{f'{x}: runlock.sure': 'waits while another run changes this company\'s model and says which; it ends by itself' for x in ('preview', 'run')},
    '_finish_tail: step_check.pick_notes': _SAY, 'preview: pick_check.set_md5': _SAY, 'preview: step_check.reader_line': _SAY, 'preview: linked_inputs.for_build': _SAY,
    'fix: model_freeze.check': ALWAYS['frozen'], 'sheet: model_freeze.check': ALWAYS['frozen'], 'fix: forecaster_guard.refuse': ALWAYS['forecasters'],
    'rounds: combine.citation_gate': 'reads whether other rounds are finished; refuses nothing', 'sheet: sheet_sync.record': 'writes the Sheet record, refuses nothing',
    '_finish_tail: shared_inputs.publish': 'passes a moved path on to its users, refuses nothing', '_finish_tail: shared_inputs.take': 'marks a taken path, refuses nothing',
    **{x: 'reads or saves a shared record, judges nothing in it' for x in ('_save: shared_json.save', '_state: shared_json.load', 'current_sheet: shared_json.load')},
    '_finish_tail: pregate_self.sync_engine_fields': 'writes engine fields into the set, refuses nothing',
    **{f'_finish_tail: {x}': _SAY for x in ('book.load', 'consensus_gap.flag_lines', 'eps_tieout.kilian_lines', 'forecast_lint.flag_lines', 'forecast_lint.guide_uses_md',
       'guards.bypass_lines', 'judgment_check.CARD_MDS', 'judgment_check.card_gate', 'judgment_check.cards', 'judgment_check.statement', 'settings_repo.url', 'shared_markets.unregistered',
       'timeliness.forecaster_stale_info')},
}


def unlisted(sites):
    """Sites (test_last_step.sites()) that are neither an ALWAYS reason nor explained in SITES."""
    return [s for s, key in sites if not (key in ALWAYS if key is not None else s in SITES)]


# ---------------------------------------------------------------- running them
class Voided(RuntimeError): pass


@contextlib.contextmanager
def head_reads(root=ROOT):
    """Inside: reading a file git tracks under root returns its content at HEAD. A file written under root (a lookup saving its
    answer) goes to a folder of this run's own, which its later reads see; the project's copy is never touched. Which files exist is as on
    disk: old rounds archived off disk stay in git by the hundred, and counting them as there would make old problems look different. Yields a dict: 'void' (why this run cannot count
    as the committed state) and 'unsaved' (files read whose copy on disk differs from HEAD)."""
    import builtins
    import shutil, tempfile
    real, real_io, popen, replace, rename, remove, unlink = builtins.open, io.open, subprocess.Popen.__init__, os.replace, os.rename, os.remove, os.unlink
    own = tempfile.mkdtemp(prefix='last_step_own_')
    git = ['git', '-C', root, '-c', 'safe.directory=*']
    sha = subprocess.run(git + ['rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()
    def ask():
        now, subprocess.Popen.__init__ = subprocess.Popen.__init__, popen
        try: return subprocess.Popen(git + ['cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        finally: subprocess.Popen.__init__ = now

    def end(c):  # its output first: git stuck on an answer nobody reads never ends by itself (a check of Netflix hung for good, 2026-12-29)
        for f in (c.stdout, c.stdin):
            with contextlib.suppress(OSError): f.close()
        c.wait()
    cat, one = ask(), threading.RLock()
    st, tops = dict(void=[], unsaved=set()), tuple(os.path.normpath(r) + os.sep for r in {root, root.replace('/mnt/project-files', '/mnt/attach/project-files')})

    def blob(rel):
        nonlocal cat
        with one:  # one question at a time; one broken off halfway leaves its answer in the pipe, so the next asks a fresh git
            try:
                cat.stdin.write(f'{sha}:{rel}\n'.encode()); cat.stdin.flush()
                h = cat.stdout.readline().split()
                if h[-1] == b'missing': return None
                b = cat.stdout.read(int(h[2])); cat.stdout.read(1); return b
            except BaseException: end(cat); cat = ask(); raise

    def under(p):
        """(path below root, this run's own copy of it), or (None, None) outside the project."""
        p = os.path.abspath(os.fspath(p)) if isinstance(p, (str, os.PathLike)) else ''
        t = next((t for t in tops if p.startswith(t)), None)
        return (p[len(t):], os.path.join(own, p[len(t):])) if t else (None, None)

    def void(why): st['void'].append(why); raise Voided(why)

    def moved(src, dst, **k):
        (a, A), (b, B) = under(src), under(dst)
        if a is None and b is None: return replace(src, dst, **k)
        if a is None or b is None or not os.path.exists(A): void(f'moves {a or src} to {b or dst}')
        os.makedirs(os.path.dirname(B), exist_ok=True); return replace(A, B)

    def removed(p, **k):
        a, A = under(p)
        if a is None: return remove(p, **k)
        if not os.path.exists(A): void(f'deletes {a}')
        return remove(A)

    def opened(file, mode='r', buffering=-1, encoding=None, errors=None, newline=None, *a, **k):
        rel, mine = under(file)
        if rel:
            if set(mode) & set('wax+'):
                if not os.path.exists(mine):
                    os.makedirs(os.path.dirname(mine), exist_ok=True)
                    if set(mode) & set('ar'):  # adds to what is there
                        was = blob(rel)
                        if was is None and os.path.exists(file): was = real(file, 'rb').read()
                        if was is not None:
                            with real(mine, 'wb') as f: f.write(was)
                return real(mine, mode, buffering, encoding, errors, newline, *a, **k)
            if os.path.exists(mine): return real(mine, mode, buffering, encoding, errors, newline, *a, **k)
            b = blob(rel)
            if b is not None:
                try:
                    with real(file, 'rb') as f: same = f.read() == b
                except OSError: same = False
                if not same: st['unsaved'].add(rel)
                return io.BytesIO(b) if 'b' in mode else io.TextIOWrapper(io.BytesIO(b), encoding=encoding or 'utf-8', errors=errors, newline=newline)
        return real(file, mode, buffering, encoding, errors, newline, *a, **k)

    def started(self, args, *a, **k):
        prog = os.path.basename(str(args if isinstance(args, str) else args[0]).split()[0])
        if prog != 'curl': void(f'starts {prog}')
        return popen(self, args, *a, **k)
    import shared_json; plain, shared_json.PLAIN = shared_json.PLAIN, True  # a shared record is read as committed, without the changes kept beside it
    builtins.open = io.open = opened; subprocess.Popen.__init__ = started; os.replace = os.rename = moved; os.remove = os.unlink = removed
    import keep
    try:
        with keep.aside(): yield st  # once.py stopping its look at a function halfway through a read here left git's answer unread, and the end waited for ever (2026-12-29)
    finally:
        shared_json.PLAIN = plain
        builtins.open, io.open, subprocess.Popen.__init__ = real, real_io, popen; os.replace, os.rename, os.remove, os.unlink = replace, rename, remove, unlink
        end(cat); shutil.rmtree(own, ignore_errors=True)


# the checks that judge a number of the set itself; the others ask for a text, a source or a settings line, which booking a pick writes
NUMBERS = ('one EPS (RULES 27)', 'EPS tie-out (RULES 19)', 'growth factor', 'shared drivers', 'one company, one number (RULES 54)', 'one market, one number (RULES 54)')


@contextlib.contextmanager
def set_reads(U, s, S):
    """Inside: reading this round's supervisor.json returns S. The file itself is not touched."""
    import builtins
    real, real_io = builtins.open, io.open; text = json.dumps(S, indent=1)
    mine = {os.path.abspath(os.path.join(r, U, s, 'supervisor.json')) for r in (RUNS, RUNS.replace('/mnt/project-files', '/mnt/attach/project-files'))}

    def opened(file, mode='r', *a, **k):
        if isinstance(file, (str, os.PathLike)) and os.path.abspath(os.fspath(file)) in mine:
            if set(mode) & set('wax+'): raise Voided(f'a check writes the set of {U} {s}')
            return io.BytesIO(text.encode()) if 'b' in mode else io.StringIO(text)
        return real(file, mode, *a, **k)
    builtins.open = io.open = opened
    try: yield
    finally: builtins.open, io.open = real, real_io


def numbers(U, s, S):
    """What the NUMBERS checks find on S as if it were the round's set. A name's own self-funded share is left out: no other name reads that
    entry of driver_models/shared/dc_mor.json, and booking the pick writes it there (shared_drivers.book_self_funded)."""
    kept = dict(TIE)
    try:
        with set_reads(U, s, S), contextlib.redirect_stdout(io.StringIO()): out = collect(U, s, ('set',), names=NUMBERS)
    finally: TIE.clear(); TIE.update(kept)
    sd = out['shared drivers']; sd['found'] = [x for x in sd['found'] if not (x[1] == 'hs_self_funded' and 'vs file self_funded' in x[0])]
    return out


def option_numbers(U, s, S, P, bef, T=None):
    """The refusals of the NUMBERS checks for an option: P = the set with it, S = the set as it stands, bef = numbers(U, s, S),
    T = scoped_finish.touched(S, P) where the caller has it."""
    return [f"{f['check']}: {f['text']}" for f in sort_out(numbers(U, s, P), bef, touched_names(S, P, T))[0]]


def collect(U, s, when, st=None, names=None):
    """{check name: dict(found=[[text, hay]], void=why or None, unsaved=[files])} for the checks of `when`, in this process."""
    out = {}
    for c in CHECKS:
        if c['when'] not in when or names and c['name'] not in names: continue
        if st is not None: st['void'], st['unsaved'] = [], set()
        try: found, void = [list(x) for x in c['fn'](U, s)], None
        except (Exception, SystemExit) as e:
            void = f'{type(e).__name__}: {str(e)[:300]}'; found = [[f'the check could not run ({void}): an unchecked set is not a pass', '']]
        if st is not None and st['void']: void = '; '.join(dict.fromkeys(st['void']))
        out[c['name']] = dict(found=found, void=void, unsaved=sorted(st['unsaved']) if st is not None else [])
    return out


def _run(U, s, when, head=False):
    """collect() in a fresh process: no file a module read earlier is reused."""
    r = subprocess.run([sys.executable, os.path.abspath(__file__), 'json', U, s, ','.join(when)] + (['--head'] if head else []),
                       cwd=HERE, capture_output=True, text=True)
    L = r.stdout.splitlines()
    if r.returncode or not L: raise RuntimeError(f'last_step {U} {s}: {r.stderr or r.stdout}')
    if not head and len(L) > 1: print('\n'.join(L[:-1]))
    d = json.loads(L[-1])
    if not head and d.get('tie') is not None: TIE[(U, s)] = d['tie']
    return d['checks']


def before(U, s):
    """What every check finds on the live set as committed, and that set; None when U is not the round the page runs on."""
    import shared_drivers as D
    if D.current_round(s, dt.date.today().isoformat()) != U: return None
    p = os.path.relpath(os.path.join(RUNS, U, s, 'supervisor.json'), ROOT)
    r = subprocess.run(['git', '-C', ROOT, '-c', 'safe.directory=*', 'show', f'HEAD:{p}'], capture_output=True)
    if r.returncode: return None
    return dict(set=json.loads(r.stdout), checks=_run(U, s, ('set', 'tail', 'end'), head=True))


def _legs(ri):
    out, seen = {}, collections.Counter()  # the leg keys multiple_remark.set_legs uses
    for h in ri.get('horizon_multiples') or ([ri['horizon_multiple']] if ri.get('horizon_multiple') else []):
        out[f"{h.get('metric')}#{seen[h.get('metric')]}"] = h; seen[h.get('metric')] += 1
    out.update({str(g.get('name')): g for g in ri.get('segments') or []})
    out.update({'sotp:' + str(p.get('name')): p for p in (ri.get('sotp') or {}).get('parts') or []})
    return out


def touched_names(S0, S1, T=None):
    """Rows, drivers, items, changed paths (scoped_finish.touched; not where only sentences changed: the same words of a finding say its facts are
    the same), and the multiple legs, markets and blocks that changed."""
    import scoped_finish as F
    T = T or F.touched(S0, S1); a, b = _legs(_ri(S0)), _legs(_ri(S1))
    return T['names'] - T['words'] | {k for k in set(a) | set(b) if a.get(k) != b.get(k)} | \
        {str(p[1]) for p in T['paths'] if len(p) > 1 and p[0] == 'shared_markets'} | {str(p[0]) for p in T['paths'] if p and p[0] == 'deal_events'}


def sort_out(after, bef, names, about=None):
    """(refused, carried) findings, by the rule at the top. about(check, hay): did the fix leave the thing alone; None when the check has no subject."""
    import scoped_finish as F
    hint = {c['name']: c['hint'] for c in CHECKS}; R, I = [], []
    for name, res in after.items():
        b = (bef or {}).get(name) or {}
        was = collections.Counter(t for t, _ in b.get('found') or []) if bef and not b.get('void') else collections.Counter()
        for t, hay in res['found']:
            if bef is None: why = None
            elif res.get('void'): why = 'not checked'  # an old message of the same words does not say what this fix left
            elif about and (same := about(name, hay)) is not None: why = 'carried' if same else 'on something this fix changed'
            elif b.get('void'): why = f"what was live before could not be read ({b['void']})"
            elif was[t] < 1: why = 'new or changed with this fix'
            elif F._hit(names, hay): why = 'on something this fix touched'
            else: why = 'carried'
            was[t] -= 1
            if why != 'carried' and b.get('unsaved'): why = (why or '') + f"; the check reads files with unsaved edits: {', '.join(b['unsaved'][:6])}"
            f = dict(check=name, key=f'{name}|{t}', text=t if why == 'carried' else f'{t}. To fix: {hint.get(name, "")}', hay=hay, urls=set(), srcs=set(), value=None, why=why)
            (I if why == 'carried' else R).append(f)
    return R, I


def judge(U, s, bef, when):
    """(refused, carried) for the checks of `when` on the set on disk; bef = before(U, s) for a fix, None for a finish."""
    after = _run(U, s, when)
    if not bef: return sort_out(after, None, set())
    S0, S1, fns = bef['set'], _set(U, s), {c['name']: c['subject'] for c in CHECKS if c.get('subject')}
    def about(name, hay):
        if name not in fns: return None
        was = fns[name](U, s, S0, hay); return was is not None and was == fns[name](U, s, S1, hay)
    return sort_out(after, bef['checks'], touched_names(S0, S1), about)


def refuse(U, s, bef, when):
    """Exits on any refused finding; returns the carried ones as flag lines (printed too)."""
    R, I = judge(U, s, bef, when)
    if R: sys.exit(f'REFUSED: {s} {U}: {len(R)} problem(s):\n' + '\n'.join(f"  {f['check']}{' (' + f['why'] + ')' if f['why'] else ''}: {f['text']}" for f in R)
                   + '\nFix them, then run it again. No override (Kilian 2026-11-25: "there is absolutely no bypass permitted").')
    L = [f"OPEN BEFORE THIS FIX (info, untouched by it; RULES 28): {f['check']}: {f['text'][:600]}" for f in I]
    for l in L: print(l)
    return L


def tie(U, s):
    """The EPS tie-out's result from the last judge() of U SYM ({} when it was carried)."""
    return TIE.get((U, s)) or {}


def always(key, msg):
    """The one other way to refuse in the step: a reason listed in ALWAYS."""
    if key not in ALWAYS: raise KeyError(f'{key} is not in last_step.ALWAYS')
    sys.exit(msg)


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=('run', 'json')); ap.add_argument('round'); ap.add_argument('sym', type=str.upper)
    ap.add_argument('when', nargs='?', default='set,tail,end'); ap.add_argument('--head', action='store_true')
    a = ap.parse_args(); sys.modules['last_step'] = sys.modules['__main__']; when = tuple(a.when.split(','))
    if a.head:
        with head_reads() as st: res = collect(a.round, a.sym, when, st)
    else: res = collect(a.round, a.sym, when)
    if a.cmd == 'json': print(json.dumps(dict(checks=res, tie=TIE.get((a.round, a.sym)))))
    else:
        for n, r in res.items(): print(f"{n}: {len(r['found'])} finding(s)" + (f"; no usable result: {r['void']}" if r['void'] else '') + ''.join(f'\n  {t}' for t, _ in r['found']))
