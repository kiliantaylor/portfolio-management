"""Pack the project repository's loose objects, so git reads one file instead of thousands over the network mount.

Why (2026-12-22, Kilian: "if something runs slow, figure it out and speed it up"): the shared folder is a network mount and
its repository had not been packed since 11-14. Reading the folder trees of HEAD (git read-tree, part of a project save) took
302 s, because each of 12,865 loose objects is its own network read.

ADDS ONLY, apart from git's commit index (below). It deletes, moves and prunes nothing: every loose object, old pack, ref and unreachable object stays. So nothing is
swapped, another thread's save at the same moment is unaffected, and a run that dies leaves the repository as it was.
  1. list the loose objects that no pack holds (reachable or not);
  2. copy those to local disk and pack exactly them there (git pack-objects);
  3. check the pack: git verify-pack, and it holds every listed object;
  4. copy .pack, .rev, then .idx into objects/pack under temporary names, compare the bytes, and rename, .idx last (git sees a
     pack only once its .idx is there).
Then it writes git's index of the commits again (objects/info/commit-graph, with the paths each commit changed), the same way: made and
verified in a local repository, compared, renamed. It was from 11-14, and `git log -- PATH` opened every newer commit over the mount:
11.3 s, 2.8 with a fresh one (2026-12-23). It replaces that one file, which git can make again at any time; commits not in it are read as before.
A later run packs only objects written since, so no copies pile up. Nightly step in routines/NIGHTLY.md.
    python3 valuation/pack_repo.py [--root /mnt/project-files]
Tests: python3 valuation/test_pack_repo.py
"""
import argparse, filecmp, json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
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


def pack(root):
    t = time.time()
    gd = os.path.join(root, '.git')
    todo = sorted(loose(gd) - packed(gd))
    if not todo: return dict(ok=True, packed=0, seconds=round(time.time() - t, 1), note='every loose object is already in a pack')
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
            part = os.path.join(dst, f'tmp_pack_repo_{h}{ext}')
            shutil.copyfile(src, part)
            if not filecmp.cmp(src, part, shallow=False):
                os.remove(part); raise RuntimeError(f'{ext} did not copy whole')
            os.replace(part, os.path.join(dst, f'pack-{h}{ext}'))
        return dict(ok=True, packed=len(todo), pack=f'pack-{h}', seconds=round(time.time() - t, 1))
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
        src = os.path.join(lg, 'objects', 'info', 'commit-graph'); dst = os.path.join(gd, 'objects', 'info'); part = os.path.join(dst, 'tmp_pack_repo_graph')
        os.makedirs(dst, exist_ok=True); shutil.copyfile(src, part)
        if not filecmp.cmp(src, part, shallow=False): os.remove(part); raise RuntimeError('the commit index did not copy whole')
        os.replace(part, os.path.join(dst, 'commit-graph'))
        return dict(ok=True, seconds=round(time.time() - t, 1))
    finally: shutil.rmtree(tmp, ignore_errors=True)  # the local copy only


def main(argv=None):
    a = argparse.ArgumentParser(); a.add_argument('--root', default=os.path.dirname(HERE)); o = a.parse_args(argv)
    r = pack(o.root); r['commit_index'] = graph(o.root); print(json.dumps(r))
    return 0


if __name__ == '__main__': sys.exit(main())
