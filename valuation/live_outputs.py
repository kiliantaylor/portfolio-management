"""A fixed script never leaves the old live output in use until a scheduled run (RULES 33; Kilian 2026-12-29, on scores left for the Dec 31 run: "just do it now").

  python3 live_outputs.py                      what is older than the code that writes it, and the command that rebuilds it; exit 1 when there is any
  python3 live_outputs.py rebuild OUTPUT       runs that command and clears the entry when it worked
  python3 live_outputs.py audit D              outputs whose code changed in a save after they were last written, looking back to D; reads only
  python3 live_outputs.py later OUTPUT "YYYY-MM-DD HH:MM" MESSAGE_ID "his words"     Kilian named a later time (New York time)

safe_commit.py calls saved() after each save. It compares every function and constant of the changed scripts before and after (comments, docstrings, layout and tests
don't count) and follows the calls from each script in OUTPUTS: only code that script really uses counts. The rest is recorded in
thread-guard/owed_outputs/, one file per save and output (no lock works on this folder). An entry goes away once the output was made whole after the script's last edit: by `rebuild`,
by a full nightly on the code as it is now, or, where the script has no run for some names only, by any run of it. A run for one name never clears it.
Readers: routines/go_live_check.py (hourly and nightly_audit.py) fails on each entry; the thread-guard plugin refuses a "done" from the session that made it.
Not here: the target, sizing and page builds, which go_live_check.py compares with the published page and which wait for Kilian's okay (sizing_gate.py), and
forecast and scoring logs, which are frozen once written. test_live_outputs.py fails when nightly.py runs a script that is neither in OUTPUTS nor in NOT_HERE.
Tests: python3 test_live_outputs.py"""
import ast, collections, concurrent.futures as cf, datetime as dt, glob, hashlib, json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
ROOT = os.path.dirname(HERE)
OWED = os.path.join('thread-guard', 'owed_outputs')
MSGS = os.path.join(os.environ.get('THREAD_GUARD_LOG_DIR') or '/tmp/thread-guard-log', 'kilian_messages.jsonl')  # the server's copy of his messages, kept by the plugin
DIRS = ['valuation', 'valuation/analyst_weights', 'valuation/scoring', 'valuation/calendar', 'valuation/driver_models', 'valuation/driver_sensitivity', 'routines', 'revisions_sleeve']
V = 'cd /mnt/project-files/valuation && python3 '
# name: (scripts that write it, the file or files it is saved in, the command that rebuilds it whole ({D} = the newest night), is every run of the script a whole one)
OUTPUTS = {
    'analyst-revision scores': (['revisions_sleeve/live_scores.py'], 'revisions_sleeve/snapshots/20*.csv', 'cd /mnt/project-files/revisions_sleeve && python3 live_scores.py', True),
    'weighted analyst targets': (['valuation/analyst_weights/' + f for f in ('fetch_history.py', 'fetch_current.py', 'build_current.py')], 'valuation/data/analyst_weighted.json',
                                 'cd /mnt/project-files/valuation/analyst_weights && python3 fetch_history.py {SYMS} && python3 fetch_current.py && python3 build_current.py', False),
    'short interest': (['valuation/short_interest.py'], 'valuation/data/short_interest.json', V + 'short_interest.py --force', True),
    'listed stakes': (['valuation/stake_marks.py'], 'valuation/runs/20*/stake_marks.json', V + 'stake_marks.py {D}', True),
    'buyback prices': (['valuation/buyback_reprice.py'], 'valuation/runs/20*/buyback_reprice.json', V + 'buyback_reprice.py {D}', False),
    'stock-pay share prices': (['valuation/stock_price.py'], 'valuation/runs/20*/stock_price.json', V + 'stock_price.py {D}', False),
    'market cash-flow yield': (['valuation/market_fcf_feed.py'], 'valuation/data/market_fcf/median.json', V + 'market_fcf_feed.py {D} && python3 multiple_remark.py {D}', True),
    'exit multiples': (['valuation/multiple_remark.py'], 'valuation/runs/20*/multiple_remark.json', V + 'multiple_remark.py {D}', False),
    'deal filings': (['valuation/deal_filings.py'], 'valuation/data/deal_filings.json', V + 'deal_filings.py {D}', True),
    'call-put spreads': (['valuation/cw_spread.py'], 'valuation/data/cw_spread.json', V + 'cw_spread.py {D} --force', False),
    'momentum': (['valuation/momentum.py'], 'valuation/data/momentum.json', V + 'momentum.py {D}', False),
    'driver sensitivity': (['valuation/driver_sensitivity/sens.py'], 'valuation/data/driver_sensitivity.json', V + 'driver_sensitivity/sens.py run', False),
    'dividends': (['valuation/divs.py'], 'valuation/data/dividends.json', V + 'divs.py {SYMS}', False),
    'earnings misses': (['valuation/earnings_miss.py'], 'valuation/data/earnings_miss.json', V + 'earnings_miss.py {D}', False),
    'expected misses': (['valuation/expected_miss.py'], 'valuation/data/expected_miss.json', V + 'expected_miss.py {D}', False),
    'balance sheet flags': (['valuation/bs_flags.py'], 'valuation/data/bs_flags.json', V + 'bs_flags.py {D}', True),
    'pre-print figures': (['valuation/preprint_figures.py'], 'valuation/data/preprint_figures.json', V + 'preprint_figures.py --build {D}', True),
    'earnings and event dates': (['routines/event_flags.py'], 'valuation/data/event_calendar.json', 'cd /mnt/project-files/routines && python3 event_flags.py --build-only {D}', True),
}
PAGE, LOG, CHECK = 'target, sizing or page build: go_live_check.py', 'a log frozen once written', 'checks or reads, writes no live number'
NOT_HERE = {**dict.fromkeys(['market_dist.py', 'runner_chain.py', 'combine.py', 'explain.py', 'conviction.py', 'allocate.py', 'review.py', 'swap_test.py', 'silent_defaults.py', 'build_report.py', 'news_page.py',
                             'build_calendar.py', 'sync_fills.py', 'staged_dates.py', 'tape_hold.py'], PAGE),
            **dict.fromkeys(['score.py', 'std_model_log.py', 'llm_view.py', 'target_calibration.py', 'score_live.py', 'scorecard.py', 'attribution.py', 'preprint_log.py', 'guide_call_log.py', 'rec_log.py'], LOG),
            **dict.fromkeys(['rules_check.py', 'rule_coverage.py', 'one_target.py', 'sheet_sync.py'], CHECK)}
# Not followed (Claude's choice): files that read the command line, store files, list the names or check a build change no figure of these outputs by themselves, and a change of
# the engine is a new target build, which go_live_check.py compares with the published page.
PLUMBING = {'model_engine.py', 'model_freeze.py', 'name_update.py', 'judgment_check.py', 'holdings_stats.py', 'same.py', 'fastcopy.py', 'cli_words.py', 'shared_json.py', 'shared_log.py', 'fscache.py', 'runlock.py', 'write_log.py', 'runs_store.py', 'book.py', 'book_sync.py', 'safe_commit.py', 'active_names.py', 'universe.py', 'home_guard.py'}
# A script's own code counts, and what it calls directly in another file. Followed further, the model code leads to nearly every script (129 of them, counted 2026-12-29), so any edit
# would ask for a rebuild of nine outputs. The files that fetch and read figures are followed all the way (Claude's choice).
HOPS = 1
FEEDS = {'edgar_filings.py', 'secfacts.py', 'nasdaq_est.py', 'yahoo_est.py', 'yahoo_chain.py', 'yahoo_day.py', 'peer_fcf_feed.py', 'market_fcf_feed.py', 'us_list.py', 'xbrl_actuals.py', 'zacks_basis_io.py'}
BODY = '<top level>'


def _norm(node):
    for n in ast.walk(node):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Module)) and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant) and isinstance(n.body[0].value.value, str):
            n.body = n.body[1:] or [ast.Pass()]
    return node


def parts(text):
    """{name: its statements} of a script's top level; what binds no name is under BODY. None when it doesn't parse."""
    try: tree = _norm(ast.parse(text or ''))
    except (SyntaxError, ValueError): return None
    out = {}
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)): names = [n.name]
        elif isinstance(n, (ast.Assign, ast.AnnAssign)): names = [t.id for x in (n.targets if isinstance(n, ast.Assign) else [n.target]) for t in ast.walk(x) if isinstance(t, ast.Name)] or [BODY]
        else: names = [BODY]
        for k in names: out.setdefault(k, []).append(n)
    return out


def changed(old, new):
    """Names whose code differs between two texts of a script. A text that doesn't parse counts as all changed."""
    a, b = parts(old), parts(new)
    if a is None or b is None: return {'*'}
    d = lambda P, k: [ast.dump(n) for n in P.get(k, [])]
    return {k for k in {*a, *b} if d(a, k) != d(b, k)}


class Code:
    """The project's scripts as read(path) gives them, each read and parsed once."""
    def __init__(self, root=ROOT, over=None):
        self.over, self.root, self.text, self.P, self.A, self.have = over or {}, root, {}, {}, {}, {}
        for d in DIRS:
            try: ls = os.listdir(os.path.join(root, d))
            except OSError: ls = []
            for f in ls:
                if f.endswith('.py') and not f.startswith('test_'): self.have.setdefault(f, []).append(f'{d}/{f}')

    def read(self, p):
        if p not in self.text:
            if p in self.over: self.text[p] = self.over[p]
            else:
                try:
                    with open(os.path.join(self.root, p), encoding='utf-8', errors='replace') as f: self.text[p] = f.read()
                except OSError: self.text[p] = ''
        return self.text[p]

    def near(self, base, frm):
        c = self.have.get(base) or []
        own = [p for p in c if os.path.dirname(p) == os.path.dirname(frm)]
        return own or c

    def mod(self, p):
        """(parts, {alias: [files]}, {name: ([files], their name)}) of a script."""
        if p not in self.P:
            P = parts(self.read(p)) or {}; al, fr = {}, {}
            for ns in P.values():
                for top in ns:
                    for n in ast.walk(top):
                        if isinstance(n, ast.Import):
                            for a in n.names:
                                f = self.near(a.name.split('.')[-1] + '.py', p)
                                if f: al.setdefault(a.asname or a.name.split('.')[0], []).extend(f)
                        elif isinstance(n, ast.ImportFrom) and n.module:
                            f = self.near(n.module.split('.')[-1] + '.py', p)
                            for a in n.names:
                                if f: fr[a.asname or a.name] = (f, a.name)
            self.P[p] = P, al, fr
        return self.P[p]

    def warm(self, starts):
        """Read the scripts the starts lead to, side by side: the shared folder answers one file at a time slowly."""
        seen, todo = set(), list(starts)
        with cf.ThreadPoolExecutor(32) as ex:   # source: saved_run.py's count on this folder
            hop = -1
            while todo:   # past HOPS only the feeds; what is missed here is read one by one in used()
                hop += 1; seen |= set(todo); list(ex.map(self.read, todo)); nxt = set()
                for p in todo:
                    for w in set(re.findall(r'[A-Za-z_]\w*', self.read(p))): nxt.update(self.near(w + '.py', p) if w + '.py' in self.have else [])
                todo = [p for p in nxt - seen if os.path.basename(p) not in PLUMBING and (hop < HOPS or os.path.basename(p) in FEEDS)]

    def used(self, starts):
        """{(file, name)} the starts can run: all of a start, and of another script only what is called from there."""
        out, todo, far = {}, collections.deque(), 0
        def want(p, k, frm=None):
            if os.path.basename(p) in PLUMBING: return
            n = far + (frm is not None and p != frm and os.path.basename(p) not in FEEDS)
            if n > HOPS: return
            for q in ([*self.mod(p)[0], BODY] if k == '*' else [k, BODY]):
                if out.get((p, q), HOPS + 1) > n: out[p, q] = n; todo.append((p, q))
        for s in starts: want(s, '*')
        while todo:
            p, k = todo.popleft(); far = out[p, k]; P, al, fr = self.mod(p)
            for top in P.get(k, []):
                bases = set()
                for n in ast.walk(top):
                    if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
                        bases.add(id(n.value))
                        if n.value.id in P: want(p, n.value.id, p)
                        for f in al.get(n.value.id, []): want(f, n.attr, p)
                    elif isinstance(n, ast.Name) and id(n) not in bases:
                        if n.id in P: want(p, n.id, p)
                        elif n.id in fr:
                            for f in fr[n.id][0]: want(f, fr[n.id][1], p)
                        else:
                            for f in al.get(n.id, []): want(f, '*', p)   # the module itself is handed on: anything in it may run
                    elif isinstance(n, ast.Constant) and isinstance(n.value, str) and re.fullmatch(r'(?:[\w.-]+/)*[\w-]+\.py', n.value):
                        for f in self.near(os.path.basename(n.value), p): want(f, '*', p)   # started as a program of its own
        return out


def touched(diffs, root=ROOT, outputs=None):
    """{output: {changed file it uses: [what changed in it]}} for {path: (old text, new text)}."""
    ch = {p: changed(a, b) for p, (a, b) in diffs.items()}; ch = {p: k for p, k in ch.items() if k}
    if not ch: return {}
    C = Code(root, {p: b for p, (a, b) in diffs.items()}); O = outputs or OUTPUTS; out = {}
    C.warm(s for v in O.values() for s in v[0])
    for name, (starts, *_) in O.items():
        U = C.used([s for s in starts if C.read(s)])
        F = {p: sorted(n for q, n in U if q == p and ('*' in k or n in k)) for p, k in ch.items()}; F = {p: n for p, n in sorted(F.items()) if n}
        if F: out[name] = F
    return out


def _json(p):
    try:
        with open(p) as f: return json.load(f)
    except (OSError, ValueError): return None


def _slug(name): return re.sub(r'[^a-z]+', '-', name.lower())


def nights(root):
    """The nights' folders, newest first."""
    d = os.path.join(root, 'valuation', 'runs')
    return [os.path.join(d, x) for x in sorted(os.listdir(d), reverse=True) if x[:2] == '20'] if os.path.isdir(d) else []


def written(name, root=ROOT, outputs=None):
    """When the output's newest file was written (seconds), 0 when there is none."""
    pat = (outputs or OUTPUTS)[name][1]
    if '/20*/' in pat:   # a night's folder: from the newest one back, never all of them (each look asks the network)
        for d in nights(root):
            try: return os.path.getmtime(os.path.join(d, pat.split('20*/')[1]))
            except OSError: continue
        return 0
    F = sorted(glob.glob(os.path.join(root, pat)))
    return os.path.getmtime(F[-1]) if F else 0


def fresh(name, files, since, root=ROOT, outputs=None):
    """Was the output made whole by the code as it stands since `since`?"""
    if ((_json(os.path.join(root, OWED, 'rebuilt', _slug(name) + '.json')) or {}).get('started') or 0) > since: return True
    if (outputs or OUTPUTS)[name][3] and written(name, root, outputs) > since: return True
    ran = next((c for d in nights(root) if (c := _json(os.path.join(d, 'nightly_code.json')))), {})   # the programs of the newest full nightly (saved_run.py)
    def sha(p):
        try:
            with open(os.path.join(root, p), 'rb') as f: return hashlib.sha256(f.read()).hexdigest()
        except OSError: return None
    return all(ran.get(p) and ran[p] == sha(p) for p in files)


def _command(name, root=ROOT, outputs=None):
    c = (outputs or OUTPUTS)[name][2]
    D = next((os.path.basename(d) for d in nights(root) if os.path.exists(os.path.join(d, 'portfolio.json'))), 'D') if '{' in c else ''
    if '{SYMS}' in c:
        try: sys.path.insert(0, HERE); import active_names; c = c.replace('{SYMS}', ' '.join(active_names.active_names(D)))
        except Exception: c = c.replace('{SYMS}', 'SYM ...')
    return c.replace('{D}', D)


def blobs(names, root):
    """The texts of ['REV:PATH', ...], asked of git in one call; '' for one it doesn't hold."""
    names = list(names); b = subprocess.run(['git', '-c', 'safe.directory=*', '-C', root, 'cat-file', '--batch'], input='\n'.join(names).encode() + b'\n', capture_output=True).stdout; out, i = {}, 0
    for n in names:
        j = b.index(b'\n', i); head = b[i:j].split(); i = j + 1
        if head[-1] == b'missing': out[n] = ''; continue
        size = int(head[-1]); out[n] = b[i:i + size].decode('utf-8', 'replace'); i += size + 1
    return out


def session(): return os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID') or os.environ.get('CLAUDE_CODE_SESSION_ID') or ''


def owed(root=ROOT, now=None, outputs=None, mine=None):
    """What still waits: [{output, files, commit, session, command}]. An entry whose output was written after the script's last edit is removed."""
    d, out, now = os.path.join(root, OWED), [], now or dt.datetime.now(dt.timezone.utc)
    try: F = sorted(f for f in os.listdir(d) if f.endswith('.json'))
    except OSError: return []
    for f in F:
        p = os.path.join(d, f)
        try:
            with open(p) as h: e = json.load(h)
        except FileNotFoundError: continue
        if e['output'] not in (outputs or OUTPUTS) or fresh(e['output'], e['files'], e['since'], root, outputs):
            try: os.remove(p)
            except OSError: pass
            continue
        if e.get('until') and now < dt.datetime.fromisoformat(e['until']): continue
        if mine is None or e['session'] == mine: out.append(dict(e, command=_command(e['output'], root, outputs)))
    return out


def saved(sha, base, paths, root=ROOT, outputs=None):
    """After a save: record and return the outputs that are now older than the code that writes them."""
    paths = [p for p in paths if p.endswith('.py') and not os.path.basename(p).startswith('test_') and os.path.dirname(p) in DIRS]
    if not paths: return []
    B = blobs([f'{r}:{p}' for p in paths for r in (base, sha)], root); diffs = {p: (B[f'{base}:{p}'], B[f'{sha}:{p}']) for p in paths}
    T, new = touched(diffs, root, outputs), []
    for name, F in T.items():
        since = max((os.path.getmtime(os.path.join(root, p)) for p in F if os.path.exists(os.path.join(root, p))), default=dt.datetime.now().timestamp())
        if fresh(name, list(F), since, root, outputs): continue
        e = dict(output=name, files=list(F), changed=F, commit=sha, since=since, session=session())
        d = os.path.join(root, OWED); os.makedirs(d, exist_ok=True); p = os.path.join(d, f'{_slug(name)}.{sha[:10]}.json')
        with open(p + '.tmp', 'w') as h: json.dump(e, h, indent=1)
        os.replace(p + '.tmp', p); new.append(dict(e, command=_command(name, root, outputs)))
    return new


def line(e):
    return (f"{e['output']}: the live copy is older than the code that writes it ({', '.join(e['files'])}, save {e['commit'][:8]}). Rebuild it now, not at the next scheduled run: "
            f"python3 /mnt/project-files/valuation/live_outputs.py rebuild \"{e['output']}\" (it runs: {e['command']})")


NEXT = ('Then save the output, and where a figure moved rebuild those names: nightly.py D --after-targets SYM ... (Price Targets goes up only with his okay). '
        'If Kilian named a later time: python3 /mnt/project-files/valuation/live_outputs.py later "OUTPUT" "YYYY-MM-DD HH:MM" MESSAGE_ID "his words".')


def rebuild(output, root=ROOT, outputs=None):
    t, was = time.time(), written(output, root, outputs); r = subprocess.run(_command(output, root, outputs), shell=True)
    if r.returncode or written(output, root, outputs) == was: return f'"{output}" is still the old copy: its command ended with code {r.returncode}' + ('' if r.returncode else ' and wrote nothing')
    d = os.path.join(root, OWED, 'rebuilt'); os.makedirs(d, exist_ok=True); p = os.path.join(d, _slug(output) + '.json')
    with open(p + '.tmp', 'w') as h: json.dump(dict(output=output, started=t), h)
    os.replace(p + '.tmp', p); return None


def later(output, when, mid, words, root=ROOT, msgs=None, outputs=None):
    """Kilian named a later time: his words are looked up in the server's copy of that message."""
    from zoneinfo import ZoneInfo
    until = dt.datetime.strptime(when, '%Y-%m-%d %H:%M').replace(tzinfo=ZoneInfo('America/New_York')); n = lambda s: ' '.join(str(s).replace('\u2019', "'").split()).lower()
    body = None
    try:
        with open(msgs or MSGS, encoding='utf-8') as f:
            for l in f:
                r = json.loads(l) if l.strip() else {}
                if r.get('id') == mid: body = r.get('body')
    except OSError: pass
    if body is None: return f'no message {mid} of his in this thread\'s record: read it with read_messages_by_id first'
    if not n(words) or n(words) not in n(body): return f'those words are not in message {mid}'
    E = [e for e in owed(root, outputs=outputs) if e['output'] == output]
    if not E: return f'nothing waits for "{output}"'
    for e in E:
        p = os.path.join(root, OWED, f"{_slug(output)}.{e['commit'][:10]}.json"); e.pop('command')
        with open(p + '.tmp', 'w') as h: json.dump(dict(e, until=until.isoformat(), his_message=mid, his_words=words), h, indent=1)
        os.replace(p + '.tmp', p)
    return None


def audit(since, root=ROOT):
    """Outputs whose own code changed in a commit made after the output was last written; looks back to SINCE."""
    git = lambda *a: subprocess.run(['git', '-c', 'safe.directory=*', '-C', root, *a], capture_output=True, text=True, errors='replace').stdout
    log = [l.split() for l in git('log', f'--since={since}', '--format=%H %ct').splitlines()]; out, seen = [], {}
    if not log: return out
    for name in OUTPUTS:
        t = written(name, root); after = [h for h, ct in log if int(ct) > t]
        if not after: continue
        base = after[-1] + '^'
        if base not in seen:   # outputs of one night share their first later save
            F = [p for p in git('diff', '--name-only', base, 'HEAD', '--', *[f':(glob){d}/*.py' for d in DIRS]).split() if not os.path.basename(p).startswith('test_')]
            B = blobs([f'{r}:{p}' for p in F for r in (base, 'HEAD')], root); seen[base] = touched({p: (B[f'{base}:{p}'], B[f'HEAD:{p}']) for p in F}, root)
        T = seen[base]
        if name in T: out.append(dict(output=name, files=list(T[name]), changed=T[name], written=dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()[:16], command=_command(name, root)))
    return out


if __name__ == '__main__':
    import cli_words; cli_words.only('', 'rebuild TEXT', 'audit D', 'later TEXT TEXT TEXT TEXT')
    a = sys.argv[1:]
    if a[:1] in (['later'], ['rebuild']) and a[1] not in OUTPUTS: sys.exit('no such output; one of: ' + '; '.join(OUTPUTS))
    if a[:1] == ['rebuild']:
        why = rebuild(a[1]); print(why or 'rebuilt'); sys.exit(1 if why else 0)
    if a[:1] == ['later']:
        why = later(*a[1:5]); print(why or 'recorded'); sys.exit(1 if why else 0)
    E = audit(a[1]) if a[:1] == ['audit'] else owed()
    print(json.dumps(E, indent=1)); sys.exit(1 if E else 0)
