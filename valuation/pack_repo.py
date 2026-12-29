"""Pack the project repository's loose objects, so git reads one file instead of thousands over the network mount.

Why (2026-12-22, Kilian: "if something runs slow, figure it out and speed it up"): the shared folder is a network mount and
its repository had not been packed since 11-14. Reading the folder trees of HEAD (git read-tree, part of a project save) took
302 s, because each of 12,865 loose objects is its own network read.

Each object is kept once: a loose copy goes only when a pack in the repository holds the same object (step 5). Old packs, refs and unreachable
objects all stay, another thread's save at the same moment is unaffected, and a run that dies loses nothing.
  1. list the loose objects that no pack holds (reachable or not);
  2. copy those to local disk and pack exactly them there (git pack-objects);
  3. check the pack: git verify-pack, and it holds every listed object;
  4. copy .pack, .rev, then .idx into objects/pack under temporary names, compare the bytes, and rename, .idx last (git sees a
     pack only once its .idx is there);
  5. remove the loose copies of the objects the repository's packs hold (git's own prune-packed rule, side by side). Until 2026-12-24 they
     stayed, and 18,178 of them took 380 MB (Kilian: "so you can delete the unpacked ones yes?").
Then it writes git's index of the commits again (objects/info/commit-graph, with the paths each commit changed), the same way: made and
verified in a local repository, compared, renamed. It was from 11-14, and `git log -- PATH` opened every newer commit over the mount:
11.3 s, 2.8 with a fresh one (2026-12-23). It replaces that one file, which git can make again at any time; commits not in it are read as before.
A later run packs only objects written since, so no copies pile up. Nightly step in routines/NIGHTLY.md, and after a save once AT_LEAST loose
objects are in no pack (safe_commit.py starts it in the background): packed only at night, 715 had piled up by midday of 2026-12-24 and one
`git log -- PATH` took 8 to 20 s, 0.1 to 0.7 after a pack.
    python3 valuation/pack_repo.py [--root /mnt/project-files] [--at-least N]
    python3 valuation/pack_repo.py status [PATH ...]      the project's unsaved files (vgit.sh status); with no path, rounds older than RECENT days are left out and it says so
Tests: python3 valuation/test_pack_repo.py, test_git_status.py (status)
"""
import argparse, datetime as dt, filecmp, json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
AT_LEAST = 200  # after a save; source: 715 loose objects cost a lookup about 8 s (2026-12-24), so 200 cost about 2; a pack takes 10 s in the background
RECENT = 14  # days of rounds a status with no path looks at; source: the 56 rounds are 935 of the 1,550 folders and the shared folder lists about 100 a second (2026-12-25)
READERS = 64  # parallel network reads, speed only; source: timed run 2026-12-22, 12,862 objects copied, packed and added in 40 s


def _git(gd, *a, inp=None):
    r = subprocess.run(['git', '-c', 'safe.directory=*', '--git-dir', gd, *a], input=inp, capture_output=True)
    if r.returncode: raise RuntimeError(f'git {a[0]} failed: {r.stderr.decode("utf-8", "replace").strip()[:400]}')
    return r.stdout


def packed(gd):
    """Names of every object the packs of repository gd hold."""
    d, out = os.path.join(gd, 'objects', 'pack'), set()
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.endswith('.idx') and os.path.exists(os.path.join(d, f.removesuffix('.idx') + '.pack')):
            with open(os.path.join(d, f), 'rb') as h: rows = _git(gd, 'show-index', inp=h.read()).decode().splitlines()
            out |= {r.split()[1] for r in rows}
    return out


def loose(gd):
    o = os.path.join(gd, 'objects')
    dirs = [d for d in os.listdir(o) if re.fullmatch(r'[0-9a-f]{2}', d)]
    with ThreadPoolExecutor(READERS) as ex:
        got = list(ex.map(lambda d: [d + f for f in os.listdir(os.path.join(o, d)) if re.fullmatch(r'[0-9a-f]{38}', f)], dirs))
    return {n for g in got for n in g}


def drop(gd):
    """Remove the loose copy of every object a pack of the repository holds; the number removed."""
    def rm(n):
        try: os.unlink(os.path.join(gd, 'objects', n[:2], n[2:])); return 1
        except FileNotFoundError: return 0   # another run was first
    with ThreadPoolExecutor(READERS) as ex: return sum(ex.map(rm, sorted(loose(gd) & packed(gd))))


def pack(root, at_least=1):
    t = time.time()
    gd = os.path.join(root, '.git')
    todo = sorted(loose(gd) - packed(gd))
    if not todo: return dict(ok=True, packed=0, dropped=drop(gd), seconds=round(time.time() - t, 1), note='every loose object is already in a pack')
    if len(todo) < at_least: return dict(ok=True, packed=0, seconds=round(time.time() - t, 1), note=f'{len(todo)} loose objects, under {at_least}')
    tmp = tempfile.mkdtemp(prefix='pack_repo_')
    try:
        lg = os.path.join(tmp, 'g')
        subprocess.run(['git', 'init', '-q', '--bare', lg], check=True, capture_output=True)
        for d in {n[:2] for n in todo}: os.makedirs(os.path.join(lg, 'objects', d), exist_ok=True)
        path = lambda g, n: os.path.join(g, 'objects', n[:2], n[2:])
        with ThreadPoolExecutor(READERS) as ex: list(ex.map(lambda n: shutil.copyfile(path(gd, n), path(lg, n)), todo))
        out = os.path.join(tmp, 'pack')
        h = _git(lg, 'pack-objects', '-q', out, inp=('\n'.join(todo) + '\n').encode()).decode().strip()
        _git(lg, 'verify-pack', f'{out}-{h}.idx')
        with open(f'{out}-{h}.idx', 'rb') as f: have = {r.split()[1] for r in _git(lg, 'show-index', inp=f.read()).decode().splitlines()}
        if have != set(todo): raise RuntimeError(f'the new pack holds {len(have)} objects, not the {len(todo)} listed')
        dst = os.path.join(gd, 'objects', 'pack')
        os.makedirs(dst, exist_ok=True)
        for ext in ('.pack', '.rev', '.idx'):  # .idx last
            src = f'{out}-{h}{ext}'
            if not os.path.exists(src): continue
            part = os.path.join(dst, f'tmp_pack_repo_{h}{ext}.{os.path.basename(tmp)}')   # this run's own name: two runs may pack the same objects at once
            shutil.copyfile(src, part)
            if not filecmp.cmp(src, part, shallow=False):
                os.remove(part); raise RuntimeError(f'{ext} did not copy whole')
            os.replace(part, os.path.join(dst, f'pack-{h}{ext}'))
        _git(gd, 'multi-pack-index', 'write')   # one list of what every pack holds, so more packs are not more files to open; git makes it again at any time
        return dict(ok=True, packed=len(todo), dropped=drop(gd), pack=f'pack-{h}', seconds=round(time.time() - t, 1))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)  # the local copy only


def graph(root):
    """A fresh commit index for HEAD and every ref; see the top."""
    t = time.time(); gd = os.path.join(root, '.git'); tmp = tempfile.mkdtemp(prefix='pack_repo_')
    try:
        tips = sorted({_git(gd, 'rev-parse', 'HEAD').decode().strip(), *_git(gd, 'for-each-ref', '--format=%(objectname)').decode().split()})
        lg = os.path.join(tmp, 'g'); subprocess.run(['git', 'init', '-q', '--bare', lg], check=True, capture_output=True)
        with open(os.path.join(lg, 'objects', 'info', 'alternates'), 'w') as f: f.write(os.path.abspath(os.path.join(gd, 'objects')) + '\n')
        _git(lg, 'commit-graph', 'write', '--stdin-commits', '--changed-paths', inp=('\n'.join(tips) + '\n').encode())
        _git(lg, 'commit-graph', 'verify')
        src = os.path.join(lg, 'objects', 'info', 'commit-graph'); dst = os.path.join(gd, 'objects', 'info'); part = os.path.join(dst, f'tmp_pack_repo_graph.{os.path.basename(tmp)}')
        os.makedirs(dst, exist_ok=True); shutil.copyfile(src, part)
        if not filecmp.cmp(src, part, shallow=False): os.remove(part); raise RuntimeError('the commit index did not copy whole')
        os.replace(part, os.path.join(dst, 'commit-graph'))
        return dict(ok=True, seconds=round(time.time() - t, 1))
    finally: shutil.rmtree(tmp, ignore_errors=True)  # the local copy only


def catch_up(root):
    """The files whose entry in the shared index is not HEAD's, put right: a save whose last step found the index locked leaves them behind, and then every
    `git diff HEAD` that names one looks at every file of the project (15 s, 2026-12-24). Nobody stages here by hand (vgit.sh), so HEAD's entry is the right one."""
    g = ['git', '-c', 'safe.directory=*', '-c', 'core.fileMode=false', '-C', root]; run = lambda *a: subprocess.run(g + list(a), capture_output=True, text=True)
    P = [p for p in run('diff-index', '--cached', '--name-only', '--no-renames', '-z', 'HEAD').stdout.split('\0') if p]
    for i in range(0, len(P), 200):  # source: safe_commit.py's batch for the same commands
        if run('reset', '--no-refresh', '-q', 'HEAD', '--', *P[i:i + 200]).returncode: return dict(ok=False, behind=len(P))  # source: speed only, paths in one git command; the same answer at any width
        run('add', '--refresh', '--', *P[i:i + 200])  # source: as the line above
    return dict(ok=True, behind=len(P))


# ---------- the unsaved files: what `sh valuation/vgit.sh status` prints ----------
# In the format of `git status --short -uall`. Git asks the network folder for one file at a time: a status took 60 s and more, and plain `git status` and
# vgit.sh status together held threads up for three hours in a week (2026-12-24; git_commit_check.py now sends the first to the second). Listing a folder returns the sizes and times of all its files at once, so this lists the folders
# side by side and hands git only the files whose size or time differs from its index. git still decides what changed. An option other than --short, -s, --porcelain and -uall goes to git as it is.


def git(root, *a, inp=None):
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-c', 'core.fileMode=false', '-c', 'core.quotePath=false', '-C', root, *a], input=inp, capture_output=True)
    if r.returncode and not (a[0] == 'check-ignore' and r.returncode == 1): raise RuntimeError(f'git {a[0]} failed: {r.stderr.decode("utf-8", "replace").strip()[:400]}')
    return r.stdout.decode('utf-8', 'surrogateescape')


def index(root):
    """{path: (seconds, size)} git holds for every tracked file."""
    out, path = {}, None
    for l in git(root, 'ls-files', '-z', '--debug').replace('\0', '\n').split('\n'):
        if l.startswith('  mtime: '): sec = int(l.split()[1].split(':')[0])
        elif l.startswith('  size: '): out[path] = (sec, int(l.split()[1]))
        elif l and not l.startswith('  '): path = l
    return out


def under(p, tops): return any(not t or p == t or p.startswith(t + '/') for t in tops)


def status(root, tops=(), before=''):
    """[(two letters, path)], sorted by path. before: leave out the rounds (valuation/runs/DAY) of earlier days."""
    tops = [os.path.normpath(t) for t in tops]; tops = ['' if t == '.' else t for t in tops]
    tops = tops or ['']; day = re.compile(r'valuation/runs/(\d{4}-\d\d-\d\d)(?:/|$)')
    want = lambda p: under(p, tops) and not (before and (m := day.match(p)) and m[1] < before)
    every = index(root); held = {p: v for p, v in every.items() if want(p)}
    gd = git(root, 'rev-parse', '--absolute-git-dir').strip()
    rules = Rules(root, gd, every)
    try: return _status(root, tops, want, held, gd, rules)
    finally: rules.close()


def _status(root, tops, want, held, gd, rules):
    fresh = int(os.path.getmtime(os.path.join(gd, 'index')))   # a file as new as the index may have changed in the same second: git looks at it
    known = {os.path.dirname(p) for p in held}
    known |= {'/'.join(d.split('/')[:n]) for d in known for n in range(len(d.split('/')))}
    known = {d for d in known if under(d, tops)} | {t for t in tops if os.path.isdir(os.path.join(root, t))}
    known = {d for d in known if want(d)}; seen, new, todo, done = {}, [], sorted(known), set(known)
    def look(d):
        try:
            with os.scandir(os.path.join(root, d)) as it:
                return [(f'{d}/{e.name}' if d else e.name, e.is_dir(follow_symlinks=False), None if e.is_dir(follow_symlinks=False) else e.stat(follow_symlinks=False)) for e in it]
        except (FileNotFoundError, NotADirectoryError): return []
    with ThreadPoolExecutor(READERS) as ex:
        cached = ex.submit(git, root, 'diff', '--cached', '--name-only', '--no-renames', '-z')   # 0.8 s, beside the listing
        while todo:
            folders = []
            for rows in ex.map(look, todo):
                for p, is_dir, st in rows:
                    if p == '.git' or not want(p): continue
                    if is_dir: folders.append(p); continue
                    if p not in held and os.path.basename(p) == '.gitignore': rules.take(os.path.join(root, p), p)
                    seen[p] = (int(st.st_mtime), st.st_size)
                    if p not in held: new.append(p)
            folders = [d for d in folders if d not in done]
            shut = rules.skipped([d + '/' for d in folders]); todo = [d for d in folders if d + '/' not in shut]; done |= set(todo)
    for t in tops:   # a single file was named
        if t and t not in seen and os.path.isfile(os.path.join(root, t)):
            st = os.lstat(os.path.join(root, t)); seen[t] = (int(st.st_mtime), st.st_size)
            if t not in held: new.append(t)
    look_at = {p for p, v in held.items() if seen.get(p) != v or v[0] >= fresh}
    look_at |= {p for p in cached.result().split('\0') if p and want(p)}   # saved to the index, not to HEAD
    out = []
    if look_at:
        out = [(l[:2], l[3:]) for l in asked(root, sorted(look_at)) if l]
    gone = rules.skipped(new)
    return sorted(out + [('??', p) for p in new if p not in gone], key=lambda x: x[1])


def asked(root, paths, at_once=130):   # source: 511 files in 4 parts at once; one command line stays far under the system's 2 MB limit
    ask = lambda k: git(root, '--no-optional-locks', '--literal-pathspecs', 'status', '--porcelain', '-uno', '--no-renames', '-z', '--', *paths[k:k + at_once]).split('\0')
    with ThreadPoolExecutor(4) as ex: return [l for ls in ex.map(ask, range(0, len(paths), at_once)) for l in ls]   # source: 4 processors


class Rules:
    """git's ignore rules, asked in an empty repository on local disk that holds the folder's .gitignore files: asked in the folder itself,
    git looks for one in every directory over the network (26 s of a 34 s listing, 2026-12-24)."""
    def __init__(self, root, gd, held):
        self.root, self.tmp = root, tempfile.mkdtemp(prefix='pack_repo_')
        subprocess.run(['git', 'init', '-q', self.tmp], check=True, capture_output=True)
        self.take(os.path.join(gd, 'info', 'exclude'), '.git/info/exclude')
        for p in {'.gitignore'} | {p for p in held if os.path.basename(p) == '.gitignore'}: self.take(os.path.join(root, p), p)

    def take(self, src, p):
        dst = os.path.join(self.tmp, p); os.makedirs(os.path.dirname(dst), exist_ok=True)
        try: shutil.copyfile(src, dst)
        except FileNotFoundError: pass

    def skipped(self, paths):
        return set(git(self.tmp, 'check-ignore', '--no-index', '-z', '--stdin', inp=('\0'.join(paths) + '\0').encode('utf-8', 'surrogateescape')).split('\0')) if paths else set()

    def close(self): shutil.rmtree(self.tmp, ignore_errors=True)


def status_main(argv):
    root = os.path.dirname(HERE)
    opts = [a for a in argv if a.startswith('-') and a != '--']
    paths = [a for a in argv if not a.startswith('-')]
    if any(o not in ('--short', '-s', '--porcelain', '-uall') for o in opts) or any(c in p for p in paths for c in '*?[:'):
        return subprocess.run(['git', '-c', 'safe.directory=*', '-c', 'core.fileMode=false', '-C', root, 'status', *argv]).returncode
    rel = [os.path.relpath(os.path.realpath(p), os.path.realpath(root)) if os.path.isabs(p) else p for p in paths]
    before = '' if rel else (dt.date.today() - dt.timedelta(days=RECENT)).isoformat()
    for s, p in status(root, rel, before): print(s, p)
    if before: print(f'Rounds before {before} were not looked at; for those: vgit.sh status valuation/runs', file=sys.stderr)
    return 0


def main(argv=None):
    if (sys.argv[1:] if argv is None else argv)[:1] == ['status']: return status_main((sys.argv[1:] if argv is None else argv)[1:])
    a = argparse.ArgumentParser(); a.add_argument('--root', default=os.path.dirname(HERE)); a.add_argument('--at-least', type=int, nargs='?', const=AT_LEAST, default=1); o = a.parse_args(argv)
    r = pack(o.root, o.at_least)
    if r['packed'] or o.at_least < 2: r['commit_index'] = graph(o.root)
    r['index'] = catch_up(o.root)
    print(json.dumps(r))
    return 0


if __name__ == '__main__': sys.exit(main())
