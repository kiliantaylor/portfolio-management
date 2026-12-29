"""Tests of shared_json.py. Two machines are two folders; go(a, b) carries files over, as the mount does, late and in any order.
  python3 test_shared_json.py"""
import contextlib, glob, io, json, os, random, shutil, subprocess, sys, tempfile
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import shared_json as J, side_by_side

ALL = tempfile.mkdtemp(); T = ALL; N = [0]; J.SETTLE = 0  # no waiting here; test_settle sets it


def pair(doc, name='name_updates.json', raw=None):
    """The same record on machines a and b."""
    N[0] += 1; out = []
    for m in 'ab':
        d = f'{T}/{N[0]}{m}'; os.makedirs(d); p = f'{d}/{name}'; out.append(p)
        with open(p, 'wb') as f: f.write(raw if raw is not None else json.dumps(doc, indent=1).encode())
    return out


def go(a, b, plain=False, pick=lambda n: True):
    """What a wrote reaches b: its kept files (pick chooses which), and the plain file when plain."""
    os.makedirs(b + '.d', exist_ok=True)
    for n in os.listdir(a + '.d') if os.path.isdir(a + '.d') else []:
        if not n.endswith('.tmp') and pick(n) and not os.path.exists(f'{b}.d/{n}'): shutil.copy(f'{a}.d/{n}', f'{b}.d/{n}')
    if plain: shutil.copy2(a, b)


def quiet(fn, *a, **k):
    e = io.StringIO(); J._SAID.clear()
    with contextlib.redirect_stderr(e): r = fn(*a, **k)
    return r, e.getvalue()


def plain(d): return json.loads(json.dumps(d))
def disk(p): return json.load(open(p))


def test_incident():
    a, b = pair(dict(names=dict(X=dict(s=0), Y=dict(s=0)), history=[dict(n=0)]))
    A, B = J.load(a), J.load(b)
    A['names']['X'] = dict(s='A'); A['history'].append(dict(n='A')); B['names']['Y'] = dict(s='B'); B['history'].append(dict(n='B'))
    assert J.save(A) == [] and J.save(B) == []
    go(a, b); go(b, a)  # the plain files stay different, as measured
    want = dict(names=dict(X=dict(s='A'), Y=dict(s='B')), history=[dict(n=0), dict(n='A'), dict(n='B')])
    assert disk(a) != disk(b) and plain(J.load(a)) == plain(J.load(b)) == want, (J.load(a), J.load(b))
    shutil.copy(a, b); assert plain(J.load(b)) == want  # the other's whole file wins on disk: still nothing lost
    C = J.load(b); C['names']['Z'] = dict(s=1); J.save(C); assert disk(b) == dict(want, names=dict(want['names'], Z=dict(s=1)))


def random_orders(seeds):
    for seed in seeds:
        R = random.Random(seed); a, b = pair(dict(names={f'S{i}': dict(v=0) for i in range(4)}, history=[])); P = dict(a=a, b=b); held = {}; rows = set(); wrote = {}
        day = [0]; J._today = lambda: f'2026-01-{1 + day[0]:02d}'
        for step in range(30):
            m = R.choice('ab'); o = 'ba'[m == 'b']; act = R.choice(['load', 'save', 'save', 'go', 'plain', 'fold'])
            if act == 'load': held[m] = quiet(J.load, P[m])[0]
            elif act == 'save':
                D = held.pop(m, None) or quiet(J.load, P[m])[0]; k = f"{m}{R.randrange(2)}"; D['names'][k] = dict(v=step); D['history'].append(dict(by=m, n=step))
                assert quiet(J.save, D)[0] == []; wrote[k] = step; rows.add((m, step))  # each machine has entries of its own
            elif act == 'go': go(P[m], P[o], pick=lambda n: R.random() < .6)
            elif act == 'plain': shutil.copy2(P[m], P[o])
            else:
                go(P[m], P[o]); go(P[o], P[m]); quiet(J.fold, P[m]); day[0] += 1  # a day passes after a fold, so everything has arrived
                go(P[m], P[o]); go(P[o], P[m])
        go(a, b); go(b, a)
        for m in 'ab':
            D = quiet(J.load, P[m])[0]
            for k, v in wrote.items(): assert D['names'][k] == dict(v=v), (seed, m, k, v, D['names'].get(k))
            H = [(r['by'], r['n']) for r in D['history']]; assert len(H) == len(set(H)) and set(H) == rows, (seed, m, rows - set(H))
    J._today = TODAY


def test_same_entry():
    a, b = pair(dict(names=dict(X=dict(s=0)), history=[]))
    A, B = J.load(a), J.load(b); A['names']['X'] = dict(s='A', t=1); B['names']['X'] = dict(s='B'); J.save(A); J.save(B); go(a, b); go(b, a)
    (x, e), (y, _) = quiet(J.load, a), quiet(J.load, b); assert plain(x) == plain(y) and x['names']['X'] == dict(s='B'), x  # later one, whole
    assert 'names / X' in e and len(J._State(a, 2).overlaps) == 1
    a, _ = pair(dict(names=dict(X='a')));
    for v in 'bab': D = J.load(a); D['names']['X'] = v; J.save(D); assert disk(a)['names']['X'] == J.load(a)['names']['X'] == v
    D = J.load(a); del D['names']['X']; J.save(D); assert J.load(a) == dict(names={}) == disk(a), J.load(a)
    D = J.load(a); D['names']['X'] = 'a'; J.save(D); assert J.load(a) == dict(names=dict(X='a'))


def test_changed_meanwhile():
    # the earnings check opens a new print's rerun while a thread marks the old one done and sets a date by hand
    p, _ = pair(dict(watch=dict(CRDO=dict(date='2027-03-02')), reruns=dict(CRDO=dict(report_date='2026-12-01', status='pending_rerun'), T=dict(status='pending_rerun'))), 'earnings_reruns.json')
    job = J.load(p); t = J.load(p); t['reruns']['CRDO'].update(status='done', done_run='2026-12-05'); t['watch']['CRDO'] = dict(date='2027-03-04', manual=True); assert J.save(t, strict=True) == []
    job['reruns']['CRDO'] = dict(report_date='2027-03-02', status='pending_rerun'); job['watch']['CRDO'] = dict(date='2027-03-03'); job['reruns']['T']['status'] = 'done'
    lost, e = quiet(J.save, job); D = J.load(p)
    assert sorted(lost) == ['reruns / CRDO', 'watch / CRDO'] and 'reruns / CRDO' in e
    assert D['reruns'] == dict(CRDO=dict(report_date='2026-12-01', status='done', done_run='2026-12-05'), T=dict(status='done')) and D['watch']['CRDO']['manual']
    s1, s2 = J.load(p), J.load(p); s1['reruns']['T'] = 1; J.save(s1); s2['reruns']['T'] = 2; s2['watch']['Q'] = 1; before = sorted(os.listdir(p + '.d'))
    try: J.save(s2, strict=True); assert 0
    except SystemExit as x: assert 'reruns / T' in str(x) and 'run the command again' in str(x)
    assert sorted(os.listdir(p + '.d')) == before and 'Q' not in J.load(p)['watch']  # nothing at all was written


def later(p):
    """The file was written after every save so far, and before the next one."""
    import time; time.sleep(.02); os.utime(p); time.sleep(.02)


def held(p): return J._state(p, J._depth(p, None)).items()


def hand(p, fn):
    d = disk(p); fn(d)
    with open(p, 'w') as f: json.dump(d, f, indent=1)


def test_outside_untouched():
    p, q = pair(dict(names=dict(X=1, Y=1, Z=1), history=[dict(n=0)])); D = J.load(p); D['names']['X'] = 2; J.save(D)
    def e(d): d['names']['Y'] = 'hand'; del d['names']['Z']; d['history'].append(dict(n='hand'))
    hand(p, e); H = disk(p); assert plain(J.load(p)) == H and not held(p)
    D = J.load(p); D['names']['X'] = 3; J.save(D); H['names']['X'] = 3; assert plain(J.load(p)) == H == disk(p)  # and it outlives the next save
    hand(p, lambda d: d['names'].update(Y=1)); later(p); D, e_ = quiet(J.load, p); assert D['names']['Y'] == 'hand' and 'HELD' in e_  # an edit taken up counts as a change


def test_deal_row():
    # a deal row saved here gets "ended" by hand while an unrelated row is saved: held, one copy of the row at every moment
    p, q = pair(dict(deals=[dict(s='OLD', c='target')], cik={}), 'deal_targets.json'); D = J.load(p); D['deals'].append(dict(s='X', c='target')); J.save(D); D['deals'].append(dict(s='Y', c='buyer')); J.save(D)
    hand(p, lambda d: d['deals'][1].update(ended='2026-12-01')); raw = open(p, 'rb').read(); later(p)
    D, e = quiet(J.load, p); X = [r for r in D['deals'] if r['s'] == 'X']; assert X == [dict(s='X', c='target')] and 'HELD' in e and open(p, 'rb').read() == raw
    D['deals'].append(dict(s='Z', c='neither')); quiet(J.save, D); assert open(p, 'rb').read() == raw  # the save is kept, the file waits
    (c, (_, text)), = held(p).items(); assert 'edited by hand' in text and 'ended' in text
    left, _ = quiet(J.settle, p, [c], True); D = J.load(p)
    assert not left and [r['s'] for r in D['deals']] == ['OLD', 'X', 'Y', 'Z'] and D['deals'][1]['ended'] and disk(p) == D
    hand(p, lambda d: (d['deals'].pop(1), d['deals'].pop(1))); later(p); assert len(quiet(held, p)[0]) == 2  # two rows deleted: each asked
    codes = quiet(held, p)[0]; keep = next(c for c, (_, t) in codes.items() if '"Y"' in t); drop = next(c for c in codes if c != keep)
    assert len(quiet(J.settle, p, [keep], False)[0]) == 1; quiet(J.settle, p, [drop], True); assert [r['s'] for r in J.load(p)['deals']] == ['OLD', 'Y', 'Z'] and disk(p) == J.load(p)


def test_edit_on_a_copy_without_the_others_save():
    a, b = pair(dict(names=dict(X=dict(status='pending'), Q=1), history=[])); D = J.load(b); D['names']['X'] = dict(status='done'); D['names']['NEW'] = 1; J.save(D)
    D = J.load(a); D['names']['Q'] = 2; J.save(D)  # a has saved too, without seeing b
    hand(a, lambda d: d['names']['X'].update(date='hand')); later(a); go(b, a)
    D, e = quiet(J.load, a); assert D['names'] == dict(X=dict(status='done'), Q=2, NEW=1) and e.count('HELD') == 2, (D, e)  # the date, and NEW missing
    I = quiet(held, a)[0]; date = next(c for c, (_, t) in I.items() if 'hand' in t); new = next(c for c in I if c != date)
    quiet(J.settle, a, [new], False); D = J.load(b); D['names']['X'] = dict(status='done', more=1); J.save(D); go(b, a)
    try: quiet(J.settle, a, [date], True); assert 0
    except SystemExit as x: assert 'nothing held under' in str(x)  # the record moved on: the old code no longer answers
    (c, _), = quiet(held, a)[0].items(); assert not quiet(J.settle, a, [c], True)[0]; assert J.load(a)['names'] == dict(X=dict(status='pending', date='hand'), Q=2, NEW=1) == disk(a)['names']


def test_edit_just_before_a_save():
    # a edits an entry by hand; b, not seeing it, saves the same entry seconds later: a's edit is asked about, not dropped
    a, b = pair(dict(names=dict(X=0), history=[])); D = J.load(a); D['names']['X'] = 1; J.save(D); go(a, b, plain=True); hand(a, lambda d: d['names'].update(X='hand')); later(a)
    D = J.load(b); D['names']['X'] = 2; J.save(D); go(b, a); D, e = quiet(J.load, a); assert D['names']['X'] == 2 and 'HELD' in e
    shutil.copy2(b, a); assert 'hand' in str(quiet(held, a)[0])  # even when the edited copy is gone


def test_old_view_is_silent():
    a, b = pair(dict(names=dict(X=0), history=[])); D = J.load(a); D['names']['X'] = 1; D['history'].append(1); J.save(D); v = open(a, 'rb').read(); later(a); mid = os.path.getmtime(a); D['names']['X'] = 2; D['history'].append(2); J.save(D)
    want = plain(J.load(a)); open(a, 'wb').write(v); later(a); D, e = quiet(J.load, a); assert D == want and not e  # a version written here, by its hash
    t = json.loads(v); t['names']['H'] = 'hand'; json.dump(t, open(a, 'w')); os.utime(a, (mid,) * 2); D, e = quiet(J.load, a); assert D['names'] == dict(X=2, H='hand') and D['history'] == [1, 2] and not e, (D, e)


def test_settle():
    # b's plain file arrives before its change file: a waits, then sees a change and not an edit by hand
    import threading, time
    a, b = pair(dict(names=dict(X=1, Y=1), history=[])); A, B = J.load(a), J.load(b); A['history'].append('a'); J.save(A); B['history'].append('b'); J.save(B); shutil.copy(b, a)
    J.SETTLE = 45; t = time.time(); threading.Timer(1.5, go, (b, a)).start()
    try: s = J._state(a, 2)
    finally: J.SETTLE = 0
    assert not s.outside and s.doc['history'] == ['a', 'b'] and time.time() - t < 10, (s.outside, s.doc)


def late(a, b):
    """b saves twice; a gets b's plain file under an old time and no change file, as the mount did on 2026-12-22."""
    for v in ('b1', 'b2'): D = J.load(b); D['names']['X'] = v; J.save(D)
    shutil.copy(b, a); os.utime(a, (1e9, 1e9))


def test_late_save_is_not_an_edit():
    import threading, time
    a, b = pair(dict(names=dict(X=0), history=[])); D = J.load(a); D['names']['X'] = 1; J.save(D); go(a, b, plain=True); late(a, b)
    J.SETTLE = 45; t = time.time(); threading.Timer(1.5, go, (b, a)).start()
    try: s, e = quiet(J._state, a, 2)
    finally: J.SETTLE = 0
    assert not s.held and s.doc['names']['X'] == 'b2' and time.time() - t < 10 and not glob.glob(a + '.d/held-*'), (s.held, s.doc)


def test_held_save_clears_itself():
    # the change files come after the judging, for a new value and for one that goes back to an earlier value
    for back in (False, True):
        a, b = pair(dict(names=dict(X='b2' if back else 0), history=[])); D = J.load(a); D['names']['X'] = 1; J.save(D); go(a, b, plain=True); D = J.load(b); D['history'].append('b'); J.save(D); late(a, b); later(a)
        assert 'HELD' in quiet(J.load, a)[1], back
        D = J.load(b); D['names']['X'] = 'b3'; J.save(D); go(b, a); D, e = quiet(J.load, a); assert D['names']['X'] == 'b3' and not e and not D.held, (back, D, e)
        assert not J.fold(a)['held'] and disk(a) == D


def test_real_edit_stays_held():
    # an old value put back, and a new value a later save happens to reach and leave: asked about until answered
    for v, saves in ((0, (2, 3)), ('hand', ('hand', 3))):
        a, b = pair(dict(names=dict(X=0), history=[])); D = J.load(a); D['names']['X'] = 1; J.save(D); go(a, b, plain=True); hand(a, lambda d: d['names'].update(X=v, H='hand')); later(a)
        assert 'HELD' in quiet(J.load, a)[1]
        for w in saves: D = J.load(b); D['names']['X'] = w; J.save(D)
        go(b, a); D, e = quiet(J.load, a); assert D['names']['X'] == 3 and 'HELD' in e, (v, D, e)
        J._SAID.clear(); assert quiet(J.fold, a)[0]['held']; (c, _), = quiet(held, a)[0].items(); assert not quiet(J.settle, a, [c], True)[0] and J.load(a)['names']['X'] == v == disk(a)['names']['X']


def test_overwritten_edit_stays_held():
    # b, with a later save a has not seen and without a's held file, reads the edited file as an old view and writes over it
    a, b = pair(dict(names=dict(X=0, Y=0), history=[])); D = J.load(a); D['names']['X'] = 1; J.save(D); go(a, b, plain=True)
    hand(a, lambda d: d['names'].update(X=0, H='hand')); later(a); assert 'HELD' in quiet(J.load, a)[1]
    D = J.load(b); D['names']['X'] = 2; J.save(D); shutil.copy2(a, b); D = J.load(b); D['names']['Y'] = 5; J.save(D)
    assert disk(b)['names'] == dict(X=2, Y=5, H='hand'); go(b, a); D, e = quiet(J.load, a); assert D['names'] == dict(X=2, Y=5, H='hand') and 'HELD' in e, (D, e)


def test_edit_taken_up_is_not_made_here():
    # fold takes up an edit and writes the same bytes back: they stay the person's
    p, _ = pair(dict(names=dict(X=0, Y=0), history=[])); D = J.load(p); D['names']['X'] = 1; J.save(D); hand(p, lambda d: d['names'].update(Y='hand')); later(p); h = J._hb(open(p, 'rb').read())
    J.fold(p); s = J._state(p, 2); assert J._hb(open(p, 'rb').read()) == h and h in s.wrote and h not in s.made and s.doc['names']['Y'] == 'hand'


def test_damaged():
    p, q = pair(None, raw=b'{"names": {}}{"x"')
    try: J.load(p); assert 0
    except J.Unreadable as e: assert p in str(e)
    assert open(p, 'rb').read() == b'{"names": {}}{"x"'
    p, q = pair(dict(names=dict(X=1))); D = J.load(p); D['names']['X'] = 2; J.save(D); open(p, 'ab').write(b'left over')
    D, e = quiet(J.load, p); assert D['names']['X'] == 2 and 'does not parse' in e
    open(p + '.d/change-20200101T000000.000000-1-x.json', 'w').write('{"ch'); assert quiet(J.load, p)[0]['names']['X'] == 2
    assert J.load(f'{T}/none/bench.json') == {} and J.load(f'{T}/none/bench.json', dict(names=[1]))['names'] == [1]


def test_plain():
    p, _ = pair(dict(names=dict(X=1))); D = J.load(p); D['names']['X'] = 2; J.save(D); n = os.listdir(p + '.d'); json.dump(dict(names=dict(X=1)), open(p, 'w')); J.PLAIN = True
    try: D = J.load(p); assert D['names']['X'] == 1; D['names']['X'] = 7; J.save(D); assert disk(p)['names']['X'] == 7 and os.listdir(p + '.d') == n
    finally: J.PLAIN = False


def test_rows():
    f = lambda a, b: J._rows(a, J._row_ops(a, b))
    R = random.Random(1)
    for _ in range(3000):
        a = R.sample(range(12), R.randrange(8)); b = [x for x in a if R.random() < .8]
        for x in R.sample(range(12, 20), R.randrange(4)): b.insert(R.randrange(len(b) + 1), x)
        assert f(a, b) == b
    assert J._row_ops([1, 1], [1]) is None and J._row_ops([1, 2], [2, 1]) is None
    p, q = pair(dict(log=[1, 2, 3], names=['A', 'B']), 'bench.json'); A, B = J.load(p), J.load(q); A['log'] = [2, 3, 4]; A['names'].remove('A'); B['log'].append(5); B['names'].append('C')
    J.save(A); J.save(B); go(p, q); go(q, p); assert plain(J.load(p)) == plain(J.load(q)) == dict(log=[2, 3, 4, 5], names=['B', 'C'])


def test_late_change_after_fold():
    a, b = pair(dict(names=dict(X=0), history=[])); A, B = J.load(a), J.load(b); A['names']['X'] = 'early'; A['history'].append('early'); J.save(A); B['names']['X'] = 'late'; B['history'].append('late'); J.save(B)
    J.fold(b); go(a, b); D, _ = quiet(J.load, b); assert D['names']['X'] == 'late' and set(D['history']) == {'early', 'late'}


def test_view_stays_old():
    # b goes on reading a plain file from before two folds, then saves: nothing of a's is undone
    a, b = pair(dict(names=dict(X=0, Y=0), history=[])); old = open(b, 'rb').read()
    for i in range(3):
        J._today = lambda: f'2026-01-0{i + 1}'; D = J.load(a); D['names']['X'] = i + 1; D['history'].append(i); J.save(D); r = J.fold(a)
    J._today = TODAY; assert r['removed'] and len(glob.glob(a + '.d/*')) == 3, os.listdir(a + '.d')  # yesterday's snapshot, today's, today's change
    go(a, b); assert open(b, 'rb').read() == old
    D = J.load(b); assert D['names'] == dict(X=3, Y=0) and D['history'] == [0, 1, 2]; D['names']['Y'] = 1; J.save(D); assert disk(b) == dict(names=dict(X=3, Y=1), history=[0, 1, 2])


def test_fold_quiet():
    p, _ = pair(dict(names=dict(X=1))); assert J.fold(p) is None and not os.path.exists(p + '.d')
    D = J.load(p); D['names']['X'] = 2; J.save(D); J.fold(p); n = sorted(os.listdir(p + '.d')); b = open(p, 'rb').read(); J.fold(p); assert sorted(os.listdir(p + '.d')) == n and open(p, 'rb').read() == b


def test_layout():
    for name in J.DEPTH:
        f = f"{HERE}/{'driver_models' if name == 'shared_inputs.json' else 'data'}/{name}"
        if name == 'multiple_remark.json': f = sorted(glob.glob(f'{HERE}/runs/2026-1*/{name}'))[-1]
        if not os.path.exists(f): continue
        raw = open(f, 'rb').read(); p, _ = pair(None, name, raw); D = J.load(p); assert plain(D) == json.loads(raw), name
        J.save(D); assert open(p, 'rb').read() == raw and not os.path.exists(p + '.d'), name  # nothing changed, nothing written
        D['zz_new'] = 1; J.save(D); D = J.load(p); del D['zz_new']; J.save(D); assert open(p, 'rb').read() == raw, name
    p, _ = pair(None, raw=json.dumps(dict(b=1, a=1), indent=1).encode()); D = J.load(p); D['c'] = dict(x=1); J.save(D, order=lambda d: dict(sorted(d.items()))); assert list(disk(p)) == ['a', 'b', 'c']


def test_empty_and_nested():
    p, _ = pair(dict(names={}, history=[])); D = J.load(p); D['names']['X'] = dict(a={}); J.save(D); assert disk(p)['names'] == dict(X=dict(a={}))
    e = dict(entries=dict(h=dict(owner='NVDA', values=dict(a=1), consumers=dict(A=dict(t=1), B=dict(t=1)), history=[]))); a, b = pair(e, 'shared_inputs.json')
    A, B = J.load(a), J.load(b); A['entries']['h']['consumers']['A'] = dict(t=2); B['entries']['h'].update(values=dict(a=2)); B['entries']['h']['history'].append(dict(v=1)); B['entries']['h']['consumers']['B']['t'] = 3
    J.save(A); J.save(B); go(a, b); go(b, a); D = J.load(a)['entries']['h']; assert D['consumers'] == dict(A=dict(t=2), B=dict(t=3)) and D['values'] == dict(a=2) and len(D['history']) == 1


def ended(code, name, **env):
    """(exit status, stderr, the record) of a program run on a record with three changes no program here has read yet."""
    p, _ = pair(dict(A=dict(logged_utc='2026-01-01T00:00Z')), name)
    for i in range(3): D = J.load(p); D[f'N{i}'] = dict(logged_utc='2026-01-01T00:00Z'); J.save(D)
    pre = f"import atexit, os, sys; sys.path[:0] = [{HERE!r}, {HERE + '/scoring'!r}]; P = {p!r}; import shared_json as J; J.SETTLE = 0\n"
    r = subprocess.run([sys.executable, '-c', pre + code], env=dict(os.environ, EPS_BRIDGE_LOG=p, **env), capture_output=True, text=True)
    try: d = plain(J.load(p))
    except ValueError: d = None
    return r.returncode, r.stderr, d


def test_save_at_exit():
    """2026-12-28: a save in an exit handler with two or more unread change files was lost, and the program ended with 0."""
    put = "\n@atexit.register\ndef end(): D = J.load(P); D['new'] = 1; J.save(D)\n"
    for first in ('', 'from concurrent.futures import ThreadPoolExecutor\nwith ThreadPoolExecutor(2) as ex: list(ex.map(str, [1, 2]))\n'):  # the pool module not loaded yet, and used before
        c, e, d = ended(first + put, 'eps_bridge.json'); assert c == 0 and not e and d['new'] == 1 and len(d) == 5, (c, e, d)


def test_bridge_log():
    """eps_path's entries: saved at exit; a save that fails fails the program, whichever way it ends."""
    log = "import eps_path as E; E._TO_LOG['X'] = dict(logged_utc='2026-01-02T00:00Z')\n"; broken = "E.LOG = P + '.damaged'\nwith open(E.LOG, 'x') as f: f.write('{')\n"
    c, e, d = ended(log, 'eps_bridge.json'); assert c == 0 and not e and 'X' in d and len(d) == 5, (c, e, d)
    c, e, d = ended("atexit.register(lambda: print('LAST', file=sys.stderr))\n" + log + broken + "print('out')", 'eps_bridge.json'); assert c and 'not saved for X' in e and 'LAST' in e, (c, e)  # and the handlers after it still run
    c, e, d = ended(log + broken + "import step_ok; step_ok.finish('a step')", 'eps_bridge.json'); assert c and 'a step: failed section(s)' in e and 'not saved for X' in e, (c, e)
    c, e, d = ended(log + "import step_ok; step_ok.finish('a step'); assert 'X' in J.load(P) and not E._TO_LOG", 'eps_bridge.json'); assert c == 0 and not e, (c, e)
    c, e, d = ended("import eps_path as E; x = E.Path.__new__(E.Path); x.sym = 'X'; x.log()", 'eps_bridge.json'); assert c and 'X' in e and 'X' not in d, (c, e)  # an entry that could not be built
    other = """real = J.save; at = []
def save(D, **k):
    if not at: at.append(1); O = J.load(P); O['X'] = dict(logged_utc=%r, by='other'); real(O)
    return real(D, **k)
J.save = save
"""  # another program saves the same name between this one's load and save: the newer entry is kept, whoever made it
    for when, by in (('2026-01-01T00:00Z', None), ('2026-01-03T00:00Z', 'other')):
        c, e, d = ended(log + other % when, 'eps_bridge.json'); assert c == 0 and d['X'].get('by') == by, (when, c, e, d)


if __name__ == '__main__':
    TODAY = J._today
    def own(k, f):  # each case in its own process and folder
        def go_():
            global T
            T = f'{ALL}/{k}'; os.makedirs(T); f(); print('ok', k)
        return k, go_
    seeds = [own(f'random_orders_{i}', lambda i=i: random_orders(range(i, 300, 4))) for i in range(4)]  # the longest, so first; all 300 orders
    try: side_by_side.run(seeds + [own(k, f) for k, f in list(globals().items()) if k.startswith('test_')])
    finally: shutil.rmtree(ALL)
