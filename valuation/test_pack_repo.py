"""Tests for pack_repo.py: python3 valuation/test_pack_repo.py (temporary repositories only)"""
import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pack_repo as P

root = tempfile.mkdtemp()
def g(*a, inp=None): return subprocess.run(['git', '-C', root, '-c', 'user.name=t', '-c', 'user.email=t@t', *a], input=inp, capture_output=True, text=True, check=True).stdout.strip()
def put(n, t):
    os.makedirs(os.path.dirname(os.path.join(root, n)), exist_ok=True); open(os.path.join(root, n), 'w').write(t)
g('init', '-q')
put('a/x.txt', 'one'); put('b/y.txt', 'two'); g('add', '.'); g('commit', '-qm', 'c1')
orphan = g('hash-object', '-w', '--stdin', inp='no branch points here')
gd = os.path.join(root, '.git')
before, head, log = P.loose(gd), g('rev-parse', 'HEAD'), g('log', '--format=%H')
r = P.pack(root)
assert r['ok'] and r['packed'] == len(before) and orphan in P.packed(gd), r
assert not P.loose(gd) and r['dropped'] == len(before), 'a packed object is still stored twice'
assert all(g('cat-file', '-t', n) for n in before), 'every object is still readable'
assert os.path.exists(os.path.join(gd, 'objects', 'pack', 'multi-pack-index')); g('multi-pack-index', 'verify')
assert (g('rev-parse', 'HEAD'), g('log', '--format=%H')) == (head, log)
g('fsck', '--full', '--strict')
packs = set(os.listdir(os.path.join(gd, 'objects', 'pack')))
assert not [f for f in packs if f.startswith('tmp')]
assert P.pack(root)['packed'] == 0 and set(os.listdir(os.path.join(gd, 'objects', 'pack'))) == packs, 'a second run adds nothing'
put('a/x.txt', 'three'); g('commit', '-qam', 'c2')          # only what is new is packed next time
new = P.loose(gd) - before
r = P.pack(root); assert r['packed'] == len(new) and packs < set(os.listdir(os.path.join(gd, 'objects', 'pack'))), r
# a save landing between the listing and the pack stays loose and readable
put('b/y.txt', 'four'); g('commit', '-qam', 'c3'); listed = P.loose(gd) - P.packed(gd)
real = P.packed
def racing(d):
    out = real(d); P.packed = real; put('b/y.txt', 'five'); g('commit', '-qam', 'c4'); return out
P.packed = racing
r = P.pack(root); assert r['packed'] == len(listed), r
assert P.loose(gd) and not P.loose(gd) & P.packed(gd), 'only the save that came in between is still loose'
assert g('show', 'HEAD:b/y.txt') == 'five'; g('fsck', '--full')
# the commit index: every commit is in it, a path log gives the same, a second run is fine, a failed one leaves the old file
want = g('log', '--format=%H', '--', 'b/y.txt'); info = os.path.join(gd, 'objects', 'info'); ci = os.path.join(info, 'commit-graph')
assert P.graph(root)['ok'] and g('log', '--format=%H', '--', 'b/y.txt') == want and os.path.exists(ci); g('commit-graph', 'verify'); P.graph(root)
was, cmp_ = open(ci, 'rb').read(), P.filecmp.cmp; P.filecmp.cmp = lambda *a, **k: False
try: P.graph(root); raise SystemExit('a bad copy was accepted')
except RuntimeError: pass
P.filecmp.cmp = cmp_; assert open(ci, 'rb').read() == was and not [f for f in os.listdir(info) if f.startswith('tmp')]
# after a save: too few to be worth it are left alone, and an index entry a save left behind is HEAD's again
assert P.pack(root, 200)['packed'] == 0 and P.pack(root, 1)['packed'] > 0
tree = g('rev-parse', 'HEAD~1:b/y.txt'); g('update-index', '--cacheinfo', f'100644,{tree},b/y.txt'); assert g('diff', '--cached', '--name-only') == 'b/y.txt'
r = P.catch_up(root); assert r == dict(ok=True, behind=1) and g('diff', '--cached', '--name-only') == '' and g('status', '--porcelain') == '' and P.catch_up(root)['behind'] == 0, r
# a damaged object: nothing is added
put('b/y.txt', 'six'); g('commit', '-qam', 'c5'); bad = sorted(P.loose(gd) - P.packed(gd))[0]
p = os.path.join(gd, 'objects', bad[:2], bad[2:]); os.chmod(p, 0o644); data = open(p, 'rb').read(); open(p, 'wb').write(data[:4] + b'zz')
packs = set(os.listdir(os.path.join(gd, 'objects', 'pack')))
try: P.pack(root); raise SystemExit('a damaged object was packed')
except RuntimeError: pass
assert set(os.listdir(os.path.join(gd, 'objects', 'pack'))) == packs and bad in P.loose(gd), 'and nothing is removed'
print('pack_repo tests passed')
