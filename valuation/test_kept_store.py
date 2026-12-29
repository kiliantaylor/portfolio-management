"""kept_store.py: results in bundles read back under their old names, and nothing goes before its copy is proven. python3 test_kept_store.py"""
import glob, json, os, shutil, sys, tempfile, time, zipfile
T = tempfile.mkdtemp(prefix='test_kept_store_'); os.environ['KEEP_STORE'] = f'{T}/kept'; os.environ.pop('KEEP_SPOOL', None); tempfile.tempdir = T
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kept_store as K
K.AFTER_WRITE_S = 0; S = K.STORE; quiet = lambda *_: None


def put(p, b, age=2 * K.SETTLED): os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(b); os.utime(p, (time.time() - age,) * 2)


try:
    want = {f'f{i % 7}_step/r_{i}_1.{e}': os.urandom(50 + i) for i in range(60) for e in ('json', 'pkl')} | {f'left/a_{i}.pkl': b'x' * i for i in range(20)}
    for r, b in want.items(): put(f'{S}/{r}', b)
    put(f'{S}/f1_step/r_new_1.json', b'new', age=0); put(f'{S}/f1_step/r_big_1.pkl', bytes(K.BIG + 1))
    before = K.folders(); recs = K.records('f1_step/r_1')
    assert K.pack(S, say=quiet) == 0 and all(os.path.exists(f'{S}/{r}') for r in want)                                  # a dry run changes nothing
    # this machine's own bundle removes nothing; the next run, on another machine, removes what it reads back
    assert K.pack(S, True, say=quiet) == 0 and all(os.path.exists(f'{S}/{r}') for r in want); b, = glob.glob(f'{S}/bundles/*.zip'); assert K.pack(S, True, say=quiet) == 0 and glob.glob(f'{S}/bundles/*.zip') == [b]   # and it is not packed twice
    me, K.MACHINE = K.MACHINE, 'other'; whole = open(b, 'rb').read(); open(b, 'r+b').write(whole[:60] + bytes([whole[60] ^ 255])); assert K.settle(S, True, say=quiet) == 0 and all(os.path.exists(f'{S}/{r}') for r in want); open(b, 'wb').write(whole)   # a damaged bundle removes nothing
    put(f'{S}/left/a_3.pkl', b'new', age=0); n = K.pack(S, True, say=quiet); assert n == len(want) - 1 and open(f'{S}/left/a_3.pkl', 'rb').read() == b'new'; os.remove(f'{S}/left/a_3.pkl')   # an original with another content stays, also one of the same size
    K._shelves.clear(); assert all(K.open_(r).read() == b for r, b in want.items()) and K.records('f1_step/r_1') == recs and K.folders() >= {f for f in before if '/' in f or f != 'left'} - {'left/a_3.pkl'}
    assert os.path.exists(f'{S}/f1_step/r_new_1.json') and os.path.exists(f'{S}/f1_step/r_big_1.pkl') and not os.path.exists(f'{S}/f2_step')   # new and large ones stay single; an emptied folder goes
    # a damaged bundle is reported
    b, = glob.glob(f'{S}/bundles/*.zip'); assert K.check(b) == (len(want), []); d = bytearray(open(b, 'rb').read()); d[60] ^= 255; open(f'{T}/bad.zip', 'wb').write(d); assert K.check(f'{T}/bad.zip')[1]
    # a run's own folder: its parts end as one bundle, a killed run's is taken over, and bundles of runs merge
    dead = f'{T}/keep_spool_999999999_x'; put(f'{dead}/{K.STORE_NAME}', S.encode()); put(f'{dead}/g_step/r_9_1.json', b'dead')
    s = K.Spool(S); put(f'{s.dir}/g_step/r_1_1.pkl', b'one'); s.flush(); assert 'g_step/r_1_1.pkl' not in s.done   # no label yet: not finished
    put(f'{s.dir}/g_step/r_1_1.json', b'{}'); s.flush(); put(f'{s.dir}/g_step/r_2_1.json', b'2'); s.flush(); assert len(s.parts) == 3 and s.close() and not os.path.exists(s.dir)
    K.shelf().look(); assert [K.open_(f'g_step/r_{n}_1.{e}').read() for n, e in ((1, 'pkl'), (2, 'json'), (9, 'json'))] == [b'one', b'2', b'dead'] and not os.path.exists(dead)
    # the bundles of runs become one; they go when another machine has read it, never a newer one for an older one
    old = K.shelf(); K._shelves.clear(); [os.utime(p, (1, 1)) for p in glob.glob(f'{S}/bundles/*.zip')]; n = len(glob.glob(f'{S}/bundles/*.zip')); assert n == 4 and K.pack(S, True, say=quiet) == 0 and len(glob.glob(f'{S}/bundles/*.zip')) == 5
    K.MACHINE = 'third'; assert K.settle(S, True, say=quiet) == 4 and len(glob.glob(f'{S}/bundles/*.zip')) == 1; assert all(k.read(r) == b for k in (old, K.shelf()) for r, b in want.items()) and old.read('g_step/r_9_1.json') == b'dead'   # a run that had read the old lists finds everything too
    # the count of a project folder, kept for the guard, and which folder grew since the day before
    P = f'{T}/P'; [put(f'{P}/{r}', b'x') for r in ('a', 'usage/b', 'usage/kept/f/c', 'usage/kept/d')]; assert K.count(P) == (4, 3); r = json.load(open(f'{P}/usage/room.json')); assert r['left'] == K.LIMIT - 7 and K.grew(P) == []
    json.dump(r | dict(day='2026-01-01'), open(f'{P}/usage/room.json', 'w')); [put(f'{P}/usage/kept/f/{i}', b'x') for i in range(9)]; K.count(P); assert K.grew(P)[0] == 'usage/kept (+9)', K.grew(P)
    # the store can't be written: the results stay on this machine
    s = K.Spool(S); put(f'{s.dir}/g_step/r_3_1.json', b'3'); K._single = lambda *_: (_ for _ in ()).throw(OSError(28, 'full')); err, sys.stderr = sys.stderr, open(os.devnull, 'w'); assert not s.close() and os.path.exists(f'{s.dir}/g_step/r_3_1.json'); sys.stderr = err
    print('ok')
finally: shutil.rmtree(T, ignore_errors=True)
