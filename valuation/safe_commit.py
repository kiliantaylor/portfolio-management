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
  5. the shared index is moved to the new commit for the committed paths only, so `git status` stays honest.
Commits carry the trailer `Committed-By: safe_commit`; precommit.py --since flags any commit after ROLLOUT without it.

CLI (also reached through `sh valuation/vgit.sh commit -m MSG -- PATHS`):
  python3 valuation/safe_commit.py -m "what changed and why" PATH [PATH ...] [--rm PATH ...] [--dry-run]
PATH may be a file, a folder or a git pathspec (':(glob)valuation/runs/*/*/result.json'); one that holds no file fails the commit. Prints {ok, sha, changed, problems}.
Tests: python3 valuation/test_safe_commit.py
"""
import json, os, random, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
TRAILER = 'Committed-By: safe_commit'
ROLLOUT = '2026-12-03T05:10:00Z'  # commits after this without TRAILER were made around this module (precommit.py --since)
STALE_TMP_S = 3600  # private index files older than this were left by a killed process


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
                for k in range(0, len(names), 200):  # shared index follows the new commit for these paths only
                    for _ in range(5):
                        if _git(root, 'reset', '--no-refresh', '-q', new, '--', *names[k:k + 200]).returncode == 0:  # source: the batch size of the loop above, unchanged
                            _git(root, 'add', '--refresh', '--', *names[k:k + 200])  # source: the same batch; only the saved files' disk times
                            break
                        time.sleep(0.5 + random.random())
                return dict(ok=True, sha=new, changed=ch, problems=[], attempts=attempt + 1)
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


def main(argv):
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
    r = commit(paths, msg, deletes=rms, dry=dry, named=True)
    print(json.dumps(r, indent=1))
    if not r['ok']: print('COMMIT REFUSED (valuation/safe_commit.py):', *r['problems'], sep='\n  ', file=sys.stderr)
    return 0 if r['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
