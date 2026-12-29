"""The one way to commit in the shared project folder (/mnt/project-files), where many threads and the nightly commit at once.

Why (2026-12-03): every thread shared one .git/index. A commit written from it took whatever that index held, so a stale or
half-staged index dropped or reverted other threads' files (12-03: a COHR commit dropped the 7 audit/preprint_matrix_1203
files 7b5ee5a had added; 11-30: ade16d7 re-committed old text), and the nightly data commit refused when a commit landed
between its read of HEAD and its own commit.

How every commit is built here:
  1. a private index (GIT_INDEX_FILE under .git/, removed after) set to exactly HEAD's tree, checked clean against HEAD;
  2. only the caller's own paths are staged from disk (`add --ignore-removal`, so a file that is off disk is never a deletion;
     runs_archive.py takes old run files off disk on purpose and runs_store.py reads them from git);
  3. refused when the staged change touches any path outside the caller's paths, deletes a path the caller did not name in
     `deletes`, or fails routines/precommit.py (RULES 21/31/34/35/36 checks), judged against the same base;
  4. commit-tree on that base, then a compare-and-swap of HEAD (update-ref NEW BASE); if another commit landed meanwhile the
     whole build is redone on the new HEAD (retries), so no commit ever writes a tree from an older HEAD;
  5. the shared index is moved to the new commit for the committed paths only, so `git status` stays honest;
  6. step 4 holds only on one machine: two machines each see their own copy of HEAD for 2 to 11 s and longer, both swaps succeed and the later one drops the
     earlier save (2026-12-29 16:32Z: Nvidia's 4269d0c9 dropped Vistra's 12ad75ae, whose save had answered ok). No lock holds across machines on this folder
     (thread-guard/overlap_saves_1222/FIX.md). So each machine lists its saves in a file only it writes (.git/saves/), and rejoin() joins every listed save the
     history lacks: before each save, and in the background SETTLE seconds after one. A dropped save comes back as itself, with its own id; where both
     changed a file, the later save's version stands. Nobody waits and nothing can be left locked: a machine that dies leaves its list for the next save.
Commits carry the trailer `Committed-By: safe_commit`; precommit.py --since flags any commit after ROLLOUT without it.

CLI (also reached through `sh valuation/vgit.sh commit -m MSG -- PATHS`):
  python3 valuation/safe_commit.py -m "what changed and why" PATH [PATH ...] [--rm PATH ...] [--dry-run]
PATH may be a file, a folder or a git pathspec (':(glob)valuation/runs/*/*/result.json'); one that holds no file fails the commit. Prints {ok, sha, changed, problems}.
A script with a test_NAME.py beside it is saved from the command line only when that test passes (test_problems).
A save that leaves a live output older than the code that writes it names that output and its rebuild command (older_outputs, live_outputs.py, RULES 33).
  python3 valuation/safe_commit.py --rejoin [SHA ...]    join what is missing now, and these older dropped saves; prints what came back
Tests: python3 valuation/test_safe_commit.py
"""
import json, os, random, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
TRAILER = 'Committed-By: safe_commit'
ROLLOUT = '2026-12-03T05:10:00Z'  # commits after this without TRAILER were made around this module (precommit.py --since)
STALE_TMP_S = 3600  # private index files older than this were left by a killed process


KEEP_S = 2 * 86400  # source: own choice; how long a save stays on its machine's list, far longer than any copy of HEAD was seen to stay old (over 180 s, FIX.md)
SETTLE = (12, 45)  # source: another machine's new file was seen after 11.4 s at most (FIX.md), and runlock.py's SETTLE; the background looks, seconds apart


def _git(root, *a, env=None, inp=None, timeout=900):
    g = ['git', '-C', root, '-c', 'safe.directory=*', '-c', f"user.name={os.environ.get('GIT_AUTHOR_NAME') or 'Claude'}",
         '-c', 'user.email=noreply@anthropic.com', '-c', 'core.fileMode=false']
    return subprocess.run(g + list(a), capture_output=True, text=True, env=env, input=inp, timeout=timeout)


def _ok(r, what):
    if r.returncode: raise RuntimeError(f'git {what} failed: {(r.stderr or r.stdout).strip()[:400]}')
    return r.stdout


def _sweep(gd):
    """Remove private index files a killed commit left behind (ours only: safe_commit.*.index, data_commit.index,
    book_sync.*.index, next-index-*.lock older than an hour). Git temp files, never data."""
    now = time.time()
    for f in os.listdir(gd):
        if (f.startswith('safe_commit.') and f.endswith('.index')) or f == 'data_commit.index' or \
                (f.startswith('book_sync.') and f.endswith('.index')) or (f.startswith('next-index-') and f.endswith('.lock')):
            p = os.path.join(gd, f)
            try:
                if now - os.path.getmtime(p) > STALE_TMP_S: os.remove(p)
            except OSError: pass


def _changes(root, env, base):
    out = []
    for ln in _ok(_git(root, 'diff', '--cached', '--name-status', '--no-renames', base, env=env), 'diff').splitlines():
        p = ln.split('\t')
        if len(p) >= 2: out.append((p[0][0], p[-1]))
    return out


def _inside(root, env, base, paths):
    """Changed paths that match the caller's pathspecs."""
    if not paths: return set()
    return set(_ok(_git(root, 'diff', '--cached', '--name-only', '--no-renames', base, '--', *paths, env=env), 'diff').split('\n')) - {''}


def build(root, paths, deletes, env, base):
    """Fill the private index (env) with base's tree plus the caller's paths from disk. Returns [(status, path)]."""
    gd = env['GIT_INDEX_FILE']
    shared = os.path.join(os.path.dirname(gd), 'index')
    try:  # start from the shared index only for its stat cache (add then re-reads changed files only); its entries are reset
        with open(shared, 'rb') as s, open(gd, 'wb') as d: st = os.fstat(s.fileno()); d.write(s.read())
        # keep the shared index's mtime: git trusts a cached stat only when the file is older than the index; a fresh mtime on
        # the copy hid a same-second, same-size rewrite and the change was dropped as "nothing to commit" (12-09)
        os.utime(gd, ns=(st.st_atime_ns, st.st_mtime_ns))
        # -m: base's entries, keeping the disk times of those the shared index holds with the same content; -i: no file is looked at (a reset
        # that refreshes looks up every tracked file on the network mount, 20-27 s of a 24-32 s save, 2026-12-22); add checks the named files itself.
        # Refused when the shared index holds an unfinished merge: then base is read plain, below.
        if _git(root, 'read-tree', '-i', '-m', base, env=env).returncode: raise OSError('read-tree -m failed')
    except OSError:
        _ok(_git(root, 'read-tree', base, env=env), 'read-tree')
    if _git(root, 'diff', '--cached', '--quiet', base, env=env).returncode:  # must equal base exactly before anything is staged
        _ok(_git(root, 'read-tree', base, env=env), 'read-tree')
        if _git(root, 'diff', '--cached', '--quiet', base, env=env).returncode: raise RuntimeError('private index does not match HEAD')
    # ':(exclude)X' entries only narrow the other paths (nightly leaves out unproven round sets, decision_proof.unproven_sets):
    # sent with every add of a spec, never added alone (a lone exclude would stage the whole tree), and they drop named files
    excl = [p for p in paths if p.startswith(':(exclude)')]
    gone_ = {os.path.normpath(p[len(':(exclude)'):]) for p in excl}
    paths = [p for p in paths if p not in excl and os.path.normpath(p) not in gone_]
    files = [p for p in paths if not p.startswith(':') and os.path.isfile(os.path.join(root, p))]
    specs = [p for p in paths if p not in files]
    specs = [p for p in specs if p.startswith(':') or os.path.exists(os.path.join(root, p))]  # gone from disk: nothing to add
    r = _git(root, 'add', '--ignore-removal', '--', *specs, *excl, env=env) if specs else None
    if r is not None and r.returncode:
        if 'did not match any files' not in r.stderr: _ok(r, 'add')
        for p in specs:  # one spec matched nothing (a glob with no files yet): add the others one by one
            r = _git(root, 'add', '--ignore-removal', '--', p, *excl, env=env)
            if r.returncode and 'did not match any files' not in r.stderr: _ok(r, 'add')
    if files: _ok(_git(root, 'add', '-f', '--', *files, env=env), 'add')  # a named file is staged even if .gitignore skips it
    if deletes: _ok(_git(root, 'rm', '-q', '--cached', '--ignore-unmatch', '--', *deletes, env=env), 'rm --cached')
    return _changes(root, env, base)


def check(root, ch, paths, deletes, env, base, verify=True):
    """Refusals for a built change: foreign paths, unnamed deletes, precommit problems."""
    P = []
    own = _inside(root, env, base, list(paths) + list(deletes))
    foreign = sorted(p for _, p in ch if p not in own)
    if foreign:
        P.append(f'the commit would change {len(foreign)} paths you did not name, e.g. {foreign[:5]}; another thread\'s work is never '
                 'committed or reverted from here')
    dels = sorted(p for s, p in ch if s == 'D')
    named = _inside(root, env, base, list(deletes)) if deletes else set()
    bad = [p for p in dels if p not in named]
    if bad: P.append(f'the commit would delete {len(bad)} paths you did not pass with --rm, e.g. {bad[:5]}')
    if verify and ch:
        e = dict(env, SAFE_COMMIT_BASE=base, SAFE_COMMIT_ROOT=root)
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'routines', 'precommit.py')], capture_output=True, text=True, env=e,
                           timeout=900)
        if r.returncode: P.append((r.stderr or r.stdout).strip() or 'routines/precommit.py refused')
    return P


def not_saved(root, paths, deletes, env, base):
    """Named paths this commit saves nothing of because they hold no file (2026-12-22: a commit of paths that matched no file
    answered ok, "nothing to commit", so the work looked saved). A path already saved as it stands is not one of them."""
    P, held = [], lambda p: bool(_ok(_git(root, 'ls-tree', '-r', '--name-only', base, '--', p), 'ls-tree').strip())
    for p in paths:
        if p.startswith(':(exclude)') or p in deletes: continue
        if not p.startswith(':') and not os.path.lexists(os.path.join(root, p)) and not any(c in p for c in '*?['):
            P.append(f"'{p}' is not on disk but git still holds it: to record a deletion pass it with --rm" if held(p) else f"'{p}': no such file or folder under {root}")
        elif not _ok(_git(root, 'ls-files', '--cached', '--', p, env=env), 'ls-files').strip():
            P.append(f"'{p}' holds no file git saves (no match, or all skipped by .gitignore; name an ignored file itself to save it)")
    for p in deletes:
        if not _inside(root, env, base, [p]): P.append(f"--rm '{p}': git holds no such file")
    return [f'nothing was saved: {x}' for x in P]


def _pack_later(root):
    """Pack the files git has gathered since the last pack, in the background, once there are enough of them (pack_repo.py AT_LEAST). Packed only at
    night, they made `git log -- PATH` take 7 to 20 s by the afternoon and 0.1 to 0.7 s once packed (2026-12-24). Never in the way of the save."""
    if os.path.realpath(root) != os.path.realpath(ROOT): return
    try:
        subprocess.Popen([sys.executable, os.path.join(HERE, 'pack_repo.py'), '--at-least'], cwd=root, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError: pass


# ---------- saves another machine's save dropped (step 6 at the top)
def _me():
    """This machine's name for its list; None from runlock means the machine can't be told, and this process keeps a list of its own."""
    import hashlib
    try: import runlock; m = runlock._machine()
    except Exception: m = None
    return hashlib.md5(str(m or f'{os.getpid()} {time.time()} {random.random()}').encode()).hexdigest()[:16]


def _listed(gd, name=None):
    """[(time, sha)] of the saves on the machines' lists (on one list with `name`). A line cut short by a write in progress is read at the next look."""
    d, out = os.path.join(gd, 'saves'), []
    try: F = [name] if name else os.listdir(d)
    except OSError: return []
    for f in F:
        try:
            with open(os.path.join(d, f)) as h: out += [(int(m[1]), m[2]) for m in map(re.compile(r'(\d+) ([0-9a-f]{40})\n').fullmatch, h) if m]
        except OSError: pass
    return out


def _list(gd, *shas):
    """Put saves on this machine's list. Only this machine writes the file, one process at a time (a lock on its own disk, which does hold)."""
    import fcntl, tempfile
    me, now = _me(), int(time.time()); os.makedirs(os.path.join(gd, 'saves'), exist_ok=True)
    with open(os.path.join(tempfile.gettempdir(), f'safe_commit.{me}.lock'), 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        L = [e for e in _listed(gd, me) if now - e[0] < KEEP_S] + [(now, s) for s in shas]
        with open(os.path.join(gd, 'saves', me), 'w') as h: h.write(''.join(f'{t} {s}\n' for t, s in L))   # in place: a full project folder takes changes to a file it has, but no new one


def _raw(root, a, b):
    """{path: (mode, blob)} of what changed from a to b; a removed file has mode 000000."""
    q = _ok(_git(root, 'diff-tree', '-r', '-z', '--no-renames', '--no-abbrev', a, b), 'diff-tree').split('\0')
    return {p: (m.split()[1], m.split()[3]) for m, p in zip(q[::2], q[1::2])}


def _join(root, gd, a, b):
    """One commit holding both saves, and [the files it brings into the later one, the files both changed]. The same two saves give the same commit id on
    every machine, so two machines joining at once can't drop each other again."""
    x, y = sorted((a, b), key=lambda c: (int(_ok(_git(root, 'show', '-s', '--format=%ct', c), 'show')), c))   # y is the later save
    base = sorted(_ok(_git(root, 'merge-base', '--all', x, y), 'merge-base').split())[0]
    dx, dy = _raw(root, base, x), _raw(root, base, y)
    back, both = sorted(p for p in dx if p not in dy), sorted(p for p in dx if p in dy and dx[p] != dy[p])
    idx = os.path.join(gd, f'safe_commit.{os.getpid()}.{random.randrange(1 << 30)}.index')  # source: commit()'s own name for a private index; any random name will do
    t = _ok(_git(root, 'show', '-s', '--format=%ct', y), 'show').strip()
    env = dict(os.environ, GIT_INDEX_FILE=idx, **{f'GIT_{w}_{k}': v for w in ('AUTHOR', 'COMMITTER') for k, v in (('NAME', 'Claude'), ('EMAIL', 'noreply@anthropic.com'), ('DATE', f'{t} +0000'))})
    try:
        _ok(_git(root, 'read-tree', y, env=env), 'read-tree')
        if back: _ok(_git(root, 'update-index', '-z', '--index-info', env=env, inp=''.join(f'{dx[p][0]} {dx[p][1]}\t{p}\0' for p in back)), 'update-index')
        tree = _ok(_git(root, 'write-tree', env=env), 'write-tree').strip()
        name = lambda c: _ok(_git(root, 'show', '-s', '--format=%h %s', c), 'show').strip()[:90]
        few = lambda P: ''.join(f'\n  {p}' for p in P[:20]) + (f'\n  and {len(P) - 20} more' if len(P) > 20 else '')   # source: display only
        msg = f'Two saves made at once, joined: {name(x)}\n\nThe later save: {name(y)}\nBack in the history: {len(back)}{few(back)}\nChanged by both, the later version stands: {len(both)}{few(both)}\n\n{TRAILER}\n'
        return _ok(_git(root, 'commit-tree', tree, '-p', y, '-p', x, env=env, inp=msg), 'commit-tree').strip(), back, both
    finally:
        try: os.remove(idx)
        except OSError: pass


def rejoin(root=ROOT, also=(), rounds=6):
    """Bring every listed save HEAD lacks back into the history. Returns [{sha, back, both}], one per join; files on disk are never touched.
    A listed save whose files have not all reached this machine yet is left for the next look."""
    gd = _ok(_git(root, 'rev-parse', '--absolute-git-dir'), 'rev-parse').strip(); did = []
    if also: _list(gd, *[_ok(_git(root, 'rev-parse', '--verify', s + '^{commit}'), 'rev-parse').strip() for s in also])
    for _ in range(rounds):   # source: own choice; each round takes in what other machines joined meanwhile, and a round with nothing missing ends it
        head = _ok(_git(root, 'rev-parse', '--verify', 'HEAD'), 'rev-parse HEAD').strip()
        L = sorted({s for _, s in _listed(gd)} - {head})
        L = [l.split()[0] for l in _git(root, 'cat-file', '--batch-check', inp=''.join(s + '\n' for s in L)).stdout.splitlines() if l.split()[1:2] == ['commit']] if L else []
        if not L or not _ok(_git(root, 'rev-list', '-n', '1', *L, '--not', head), 'rev-list').strip(): return did
        T = sorted(_ok(_git(root, 'merge-base', '--independent', head, *L), 'merge-base').split()); new, back, both = T[0], [], []
        for t in T[1:]: new, b, c = _join(root, gd, new, t); back += b; both += c
        if _git(root, 'update-ref', '-m', 'safe_commit: saves made at once, joined', 'HEAD', new, head).returncode: time.sleep(random.random()); continue
        _list(gd, new); _follow(root, new, sorted(_raw(root, head, new)))
        if len(T) > 1: did.append(dict(sha=new, back=back, both=both))
    return did


def _rejoin_quietly(root):
    """rejoin() where a save must go on whatever happens in here: the next save, on any machine, looks again."""
    try:
        did = rejoin(root)
        for j in did:
            if j['both']: print(f"safe_commit: two saves made at once changed the same file; the later save's version stands in {j['sha'][:8]}, the other is its second parent: {', '.join(j['both'][:20])}", file=sys.stderr)   # source: display only
        return did
    except Exception as e: print(f'safe_commit: looking for dropped saves failed, the next save looks again: {e!r}'[:300], file=sys.stderr); return []


def _rejoin_later(root):
    """Look again once the other machines' saves can be seen here, in the background: the save itself never waits."""
    if os.path.realpath(root) != os.path.realpath(ROOT): return
    try: subprocess.Popen([sys.executable, os.path.join(HERE, 'safe_commit.py'), '--settle'], cwd='/', stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError: pass


def _follow(root, new, names):
    """The shared index follows the new commit for these paths only."""
    for k in range(0, len(names), 200):
        for _ in range(5):
            if _git(root, 'reset', '--no-refresh', '-q', new, '--', *names[k:k + 200]).returncode == 0:  # source: 200 paths in one git command, as before; speed only
                _git(root, 'add', '--refresh', '--', *names[k:k + 200])  # source: the same batch; only the saved files' disk times
                break
            time.sleep(0.5 + random.random())


def older_outputs(root, new, base, names):
    """One line per live output this save leaves older than its code. The save stands whatever happens in here."""
    try: import live_outputs as lo; return [lo.line(e) for e in lo.saved(new, base, names, root)]
    except Exception as e: return [f'live_outputs.py failed, so whether a live output is now older than its code was not checked: {e!r}']


def commit(paths, msg, deletes=(), root=ROOT, verify=True, dry=False, retries=12, _between=None, named=False):
    """Commit `paths` (and `deletes`) on top of the current HEAD. Returns {ok, sha, changed, problems}; never raises on a refusal.
    named: every path was typed by the caller (the command line), so one that holds no file refuses the commit; the nightly's globs may be empty.
    _between(attempt) runs after the build and before the HEAD swap (tests use it to land a racing commit)."""
    paths, deletes = [p for p in paths if p], [p for p in deletes if p]
    if not paths and not deletes: return dict(ok=False, sha=None, changed=[], problems=['name the paths to commit'])
    if not (msg or '').strip(): return dict(ok=False, sha=None, changed=[], problems=['a commit message is required'])
    gd = _ok(_git(root, 'rev-parse', '--absolute-git-dir'), 'rev-parse').strip()
    _sweep(gd)
    body = msg.rstrip() + ('\n' if '\n\n' in msg.strip() else '\n\n') + TRAILER + '\n'
    for attempt in range(retries):
        if not dry: _rejoin_quietly(root)
        base = _ok(_git(root, 'rev-parse', '--verify', 'HEAD'), 'rev-parse HEAD').strip()
        idx = os.path.join(gd, f'safe_commit.{os.getpid()}.{random.randrange(1 << 30)}.index')
        env = dict(os.environ, GIT_INDEX_FILE=idx)
        try:
            ch = build(root, paths, deletes, env, base)
            gone = not_saved(root, paths, deletes, env, base) if named else []
            if gone: return dict(ok=False, sha=None, changed=[], problems=gone)
            if not ch: return dict(ok=True, sha=base, changed=[], problems=[], note='nothing to commit')
            P = check(root, ch, paths, deletes, env, base, verify)
            if P: return dict(ok=False, sha=None, changed=ch, problems=P)
            if dry: return dict(ok=True, sha=None, changed=ch, problems=[], note='dry run')
            tree = _ok(_git(root, 'write-tree', env=env), 'write-tree').strip()
            new = _ok(_git(root, 'commit-tree', tree, '-p', base, inp=body), 'commit-tree').strip()
            if _between: _between(attempt)
            if _git(root, 'update-ref', '-m', 'safe_commit: ' + msg.splitlines()[0][:80], 'HEAD', new, base).returncode == 0:
                names = sorted({p for _, p in ch})
                try: _list(gd, new)
                except OSError as e: print(f'safe_commit: this save could not be put on the list of saves, so another machine\'s save could drop it unseen: {e!r}', file=sys.stderr)
                _follow(root, new, names); _rejoin_later(root)
                _pack_later(root); old = older_outputs(root, new, base, names)
                return dict(ok=True, sha=new, changed=ch, problems=[], attempts=attempt + 1, **({'live_output_older_than_code': old} if old else {}))
        finally:
            try: os.remove(idx)
            except OSError: pass
        time.sleep(min(8, 0.3 * 2 ** attempt) * (0.5 + random.random()))  # HEAD moved: rebuild on the new HEAD
    return dict(ok=False, sha=None, changed=[], problems=[f'HEAD kept moving; gave up after {retries} attempts (nothing committed)'])


def own_choices_problems(msg, paths, root=ROOT):
    """The command-line commit (vgit.sh) needs an "Own choices:" section; "none" is refused when the change adds uncited
    specifics (routines/own_choices.py). Scripted data commits call commit() directly and are not judged here."""
    sys.path.insert(0, os.path.join(ROOT, 'routines'))  # the checker is this tool's code, not the target repo's
    import own_choices as oc
    def head(p):
        r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', root, 'show', f'HEAD:{p}'], capture_output=True)
        return r.stdout.decode('utf-8', 'replace') if r.returncode == 0 else ''  # bytes: a binary file (xlsx) must not crash
    def disk(p):
        try: return open(os.path.join(root, p), encoding='utf-8', errors='replace').read()
        except OSError: return ''
    return oc.commit_problems(msg, oc.staged_specifics([p for p in paths if not p.startswith(':')], head, disk))


TEST_S = 300  # source: own choice; a test still going after five minutes counts as failed (the slowest passing one took 2 on 2026-12-29)


def users(paths, root=ROOT):
    """The tests of the scripts beside a saved one that import it. pick_check.py passed its own test on 2026-12-29 while decision_proof.py, which swaps one of its functions, broke. A script or test
    someone is changing right now is left out: its failure would be theirs."""
    out = []
    for p in paths:
        d, b = os.path.split(p); at = os.path.join(root, d)
        if not b.endswith('.py') or b.startswith('test_') or p.startswith(':') or not os.path.isfile(os.path.join(root, p)): continue
        F = _git(root, 'grep', '-lE', rf'^[^#]*\bimport\b[^#]*\b{re.escape(os.path.splitext(b)[0])}\b', '--', ':(glob)' + os.path.join(d, '*.py')).stdout.split()
        for f in F:
            q = os.path.join(d, 'test_' + os.path.basename(f)) if not os.path.basename(f).startswith('test_') else f
            if os.path.isfile(os.path.join(root, q)) and q not in out and not _git(root, 'diff', '--name-only', 'HEAD', '--', *({f, q} - set(paths))).stdout.strip(): out.append(q)
    return out


def test_problems(paths, root=ROOT):
    """A script is saved only when its own test passes on the files as they are now: NAME.py and test_NAME.py both run test_NAME.py beside them. keep.py went live on 2026-12-29 with its last test run
    failing, because running a test and saving were two steps (Claude's own mistake; Kilian the same day on progress told as done: "i think this is a lie"). One failed run is enough: a test that
    fails now and then hides real failures and is mended first."""
    from concurrent.futures import ThreadPoolExecutor
    T = []
    for p in paths:
        d, b = os.path.split(p); q = os.path.join(d, b if b.startswith('test_') else 'test_' + b)
        if b.endswith('.py') and not p.startswith(':') and os.path.isfile(os.path.join(root, q)) and q not in T: T.append(q)
    own = list(T); T += [q for q in users(paths, root) if q not in T]
    def one(q):
        with open(os.path.join(root, q), encoding='utf-8', errors='replace') as f: x = f.read()
        how = ['-m', 'pytest', '-q', '-p', 'no:cacheprovider'] if re.search(r'^def test_', x, re.M) and '__main__' not in x else []  # as a plain script such a file defines its tests and runs none
        try: r = subprocess.run([sys.executable, *how, os.path.basename(q)], cwd=os.path.join(root, os.path.dirname(q)), capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, timeout=TEST_S)
        except subprocess.TimeoutExpired: return f'{q} was still running after {TEST_S} s'
        return None if r.returncode == 0 else f"{q}{'' if q in own else ', the test of a script that uses this one,'} fails, so nothing is saved." + f' Mend the script or the test, and put the live file back meanwhile if it is broken. Its last lines:\n    ' + '\n    '.join((r.stdout + r.stderr).strip().splitlines()[-12:])  # source: the last lines hold the failing case; display only
    with ThreadPoolExecutor(4) as ex: return [x for x in ex.map(one, T) if x]  # source: this container's 4 cores


def main(argv):
    if argv[:1] == ['--settle']:
        for s in SETTLE: time.sleep(s); _rejoin_quietly(ROOT)
        return 0
    if argv[:1] == ['--rejoin']: print(json.dumps(rejoin(ROOT, argv[1:]), indent=1)); return 0
    msg, paths, rms, dry, it = None, [], [], False, iter(argv)
    for a in it:
        if a in ('-m', '--message'): msg = next(it, None)
        elif a.startswith('-m') and len(a) > 2 and not a.startswith('--'): msg = a[2:]
        elif a == '--rm': rms.append(next(it, ''))
        elif a == '--dry-run': dry = True
        elif a in ('-a', '--all', '-am') or (a.startswith('-a') and 'm' in a and not a.startswith('--')):
            print('COMMIT REFUSED (valuation/safe_commit.py): `commit -a` would take every changed file, including other threads\' '
                  'work. Name your paths: -m "MSG" -- PATH ...', file=sys.stderr); return 2
        elif a == '--': continue
        elif a.startswith('-'): print(json.dumps(dict(ok=False, problems=[f'unknown option {a}'])), file=sys.stderr); return 2
        else: paths.append(a)
    root = ROOT
    cwd = os.path.realpath(os.getcwd())
    if cwd.startswith(os.path.realpath(root) + os.sep):  # paths given relative to a subfolder
        rel = os.path.relpath(cwd, os.path.realpath(root))
        fix = lambda p: p if p.startswith(':') or os.path.isabs(p) else os.path.normpath(os.path.join(rel, p))
        paths, rms = [fix(p) for p in paths], [fix(p) for p in rms]
    strip = lambda p: os.path.relpath(os.path.realpath(p), os.path.realpath(root)) if os.path.isabs(p) else p
    paths, rms = [strip(p) for p in paths], [strip(p) for p in rms]
    oc_problems = own_choices_problems(msg, paths, root)  # Kilian 2026-12-16: every session's own choices are declared and posted to him
    if oc_problems:
        print(json.dumps(dict(ok=False, problems=oc_problems), indent=1))
        print('COMMIT REFUSED (valuation/safe_commit.py):', *oc_problems, sep='\n  ', file=sys.stderr); return 1
    bad = [] if dry else test_problems(paths, root)
    if bad:
        print(json.dumps(dict(ok=False, problems=bad), indent=1)); print('COMMIT REFUSED (valuation/safe_commit.py):', *bad, sep='\n  ', file=sys.stderr); return 1
    r = commit(paths, msg, deletes=rms, dry=dry, named=True)
    print(json.dumps(r, indent=1))
    if not r['ok']: print('COMMIT REFUSED (valuation/safe_commit.py):', *r['problems'], sep='\n  ', file=sys.stderr)
    if r.get('live_output_older_than_code'):
        import live_outputs; print('SAVED, BUT THE FIX IS NOT DONE (RULES 33): the old wrong output is still in use.', *r['live_output_older_than_code'], live_outputs.NEXT, sep='\n  ', file=sys.stderr)
    return 0 if r['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
