"""Every record several threads write: when another thread saves the same entry between this one's load and save, the change still reaches the file, or the
command stops with a failure that names the entry (2026-12-29: ten of them printed a warning and ended as if saved). python3 test_refused_saves.py. No network."""
import contextlib, io, json, os, runpy, sys, tempfile, types
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'routines'), os.path.join(HERE, 'driver_sensitivity')]
import shared_json as J
T = tempfile.mkdtemp(); J.SETTLE = 0; REAL = J.save; D = '2026-12-21'


def rec(name, doc):
    p = os.path.join(tempfile.mkdtemp(dir=T), name)
    with open(p, 'w') as f: json.dump(doc, f)
    return p


def raced(p, other, fn, *a, **k):
    """fn(*a) with other(record) saved by somebody else just before fn's first save of p. Returns (result, the record afterwards)."""
    did = []
    def save(doc, *x, **y):
        if doc.path == p and not did: did.append(1); O = J.load(p); other(O); assert REAL(O) == []
        return REAL(doc, *x, **y)
    J.save = save
    try: r = fn(*a, **k)
    finally: J.save = REAL
    assert did, f'{p}: never saved'
    return r, json.loads(json.dumps(J.load(p)))


def test_update():
    p = rec('bench.json', dict(a=1, b=1)); n = []
    def change(d): n.append(1); d.update(a=d['a'] + 1, b=5); return d['a']
    r, d = raced(p, lambda o: o.update(a=10), J.update, lambda: J.load(p), change); assert r == 11 and d == dict(a=11, b=5) and len(n) == 2, (r, d)
    x = J.load(p); x.update(a=0, b=0); o = J.load(p); o['a'] = 7; REAL(o)
    assert REAL(x, whole=True) == ['a'] and J.load(p)['b'] == 5  # whole: nothing of it is written, not even the entry nobody else touched


def test_deal_filings():
    import deal_filings as DF
    DF.HERE = tempfile.mkdtemp(dir=T); os.makedirs(DF.HERE + '/data'); json.dump({'USP': {'cik': 5}}, open(DF.HERE + '/data/cik_map.json', 'w'))
    DF.OUT = p = rec('deal_filings.json', dict(as_of='2026-12-18', first_look={}, seen={}, peer_candidates=[dict(symbol='OLD', key='o1')])); DF.TARGETS = rec('deal_targets.json', dict(deals=[], news_names={}))
    DF.peers = lambda: {'USP': ['ZZZ'], 'OLD': ['ZZZ']}; DF.names = lambda extra, watch=None: (['USP'], {'USP': 'peer'})
    DF.curl = lambda u, q, max_age=0: json.dumps(dict(filings=dict(recent=dict(form=['DEFM14A'], filingDate=['2026-12-20'], accessionNumber=['k1'], primaryDocument=['a'], items=[''])))).encode()
    def other(o): o['as_of'] = '2026-12-20'; o['first_look'] = {'USP': '2026-12-20'}; o['watch'] = {'WWW': 'why'}; o['peer_candidates'] = [dict(symbol='OLD', key='o2')]
    r, d = raced(p, other, DF.scan, D, [], 7, False)
    assert d['as_of'] == D and d['first_look'] == {'USP': D} and d['watch'] == {'WWW': 'why'} and d['seen'] == {'k1': '2026-12-20'} and [c['key'] for c in d['peer_candidates']] == ['o2', 'k1'], d
    assert r['as_of'] == D and [c['key'] for c in r['peer_candidates']] == ['o2', 'k1'], r
    _, d = raced(p, lambda o: o['peer_candidates'].append(dict(symbol='OLD', key='o3')), DF.classify, 'OLD', 'neither', 'read', D, 1); assert [c['key'] for c in d['peer_candidates']] == ['k1', 'o3'], d  # not read, so not classed


def test_tape_hold():
    import tape_hold as th
    p = rec('tape_hold.json', dict(triggers={'QQQ': -0.04}, exposed=['AAA', 'BBB'], events={}))
    hit = lambda s, D: dict(move_low=-0.05, move_last=-0.05)
    _, d = raced(p, lambda o: o['events'].update({D: dict(names=['AAA', 'BBB'], trigger={'SMH': dict(move_low=-.08, move_last=-.08)}, cleared={})}), th.check, D, p, fetch=hit)
    assert set(d['events'][D]['trigger']) == {'SMH', 'QQQ'}, d
    th.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(returncode=0))
    rt = rec('rt.json', dict(event=D, names={'AAA': dict(verdict='no_move')}))
    with contextlib.redirect_stdout(io.StringIO()): _, d = raced(p, lambda o: o['events'][D]['cleared'].update(BBB=dict(verdict='no_move')), th.clear, D, ['AAA'], rt, p)
    assert set(d['events'][D]['cleared']) == {'AAA', 'BBB'} and th.active(D, p) == {}, d


def test_bench():
    import bench as B
    sys.modules['last_print'] = types.SimpleNamespace(driver_model=lambda *a: True)
    B.PATH = p = rec('bench.json', dict(names=['A', 'B'], max_size=2, log=[])); B.mark = lambda s, D: dict(gap=ord(s[0]))
    r, d = raced(p, lambda o: (o['names'].remove('B'), o['names'].append('C')), B.add, 'N', D, 'why')
    assert d['names'] == ['A', 'N'] and [x['replaced'] for x in d['log']] == ['C'] and 'replacing the weakest, C' in r, (r, d)
    r, d = raced(p, lambda o: o.update(max_size=3), B.remove, 'N', 'why'); assert d['names'] == ['A'] and d['max_size'] == 3 and len(d['log']) == 2, d


def test_book():
    sys.modules['home_guard'] = types.SimpleNamespace(check=lambda f: None)  # the scratch book below is the only one written
    import book_sync as S
    row = lambda i, **k: dict(date='2026-12-01', symbol='T', side='buy', shares=5, price=20.0, fees=0.0, fill_id=i, **k)
    S.TRADES = p = rec('trades.json', dict(trades=[row('a'), row('b', folded_by=S.TAG)])); S.commit = lambda m: None; asked = []
    S.removed_on_page = lambda i: bool(asked.append(i))
    def price(o): o['trades'][1]['price'] = 21.0
    r, d = raced(p, price, S.fold, {}, {'b'}); assert d['trades'][1]['price'] == 21.0 and 'kept by the nightly' in d['trades'][1]['folded_by'] and asked == ['b'], d
    # a fill added while the book holds one fill twice stands where the second copy went; another run that dropped the copy first made that fill go missing
    S.TRADES = p = rec('trades.json', dict(trades=[row('a'), row('a', folded_by=S.TAG)])); f = rec('new.json', dict(id='n', data=dict(row('n'), status='new'))); out = io.StringIO(); argv = sys.argv
    sys.argv = ['fill_intake.py', f]
    try:
        with contextlib.redirect_stdout(out): _, d = raced(p, lambda o: o['trades'].pop(), runpy.run_path, os.path.join(HERE, 'fill_intake.py'), run_name='__main__')
    finally: sys.argv = argv
    assert json.loads(out.getvalue())['logged'] == ['n'] and [t['fill_id'] for t in d['trades']] == ['a', 'n'], (out.getvalue(), d)


def test_review_errors():
    import review_errors as R
    e = dict(review='r', listed='x', error='e', recheck='exit 1', status='open', checked='2026-01-01T00:00Z', fixed_on=None, struck=False)
    p = rec('review_errors.json', dict(errors=dict(e1=dict(e), e2=dict(e))))
    _, d = raced(p, lambda o: o['errors']['e1'].update(note='n'), R.strike, 'e1', p); assert d['errors']['e1']['struck'] is True and d['errors']['e1']['note'] == 'n', d
    _, d = raced(p, lambda o: o['errors']['e2'].update(note='n'), R.check, p); assert d['errors']['e2']['checked'] > '2026-01-02' and d['errors']['e2']['note'] == 'n', d
    _, d = raced(p, lambda o: o['errors']['e2'].update(recheck='exit 0', last_output='new'), R.check, p); assert d['errors']['e2']['last_output'] == 'new', d  # the result of a command that was replaced meanwhile is not filed


def test_shared_inputs():
    import shared_inputs as I
    v = {'CY2027': 1.0}; I.RUNS = tempfile.mkdtemp(dir=T); os.makedirs(I.RUNS + '/2026-12-20/OWN')
    I.REG = p = rec('shared_inputs.json', dict(entries=dict(x=dict(id='x', owner='OWN', row='r', labels=['CY2027'], values=v, round='2026-12-01', consumers=dict(AAA=dict(taken_values=v), BBB=dict(taken_values=v))))))
    _, d = raced(p, lambda o: o['entries']['x']['consumers']['AAA'].update(taken_by='u'), I.mark_requested, 'x', 'AAA', '2026-12-01'); assert d['entries']['x']['consumers']['AAA'] == dict(taken_values=v, taken_by='u', requested_for='2026-12-01'), d
    def put(y): json.dump(dict(model=dict(reconciled_inputs=dict(drivers=[dict(id='r', years=[y])]))), open(I.RUNS + '/2026-12-20/OWN/supervisor.json', 'w'))
    put(1.0); _, d = raced(p, lambda o: o['entries']['x']['consumers']['AAA'].update(taken_by='w'), I.publish, '2026-12-20', 'OWN')
    assert d['entries']['x']['round'] == d['entries']['x']['consumers']['AAA']['taken_round'] == '2026-12-20', d  # an unchanged path: its new round is recorded too
    put(2.0); r, d = raced(p, lambda o: o['entries']['x'].update(published_utc='z'), I.publish, '2026-12-20', 'OWN'); assert d['entries']['x']['values'] == {'CY2027': 2.0} and d['entries']['x']['published_utc'] != 'z' and 'moved' in r[0], (r, d)


def _one(s, r, H): return dict(symbol=s, round=r, research_target=1, rows=[], by='ours')  # out here so the worker processes find it


def test_sensitivity():
    import sens, name_update, model_freeze
    sens.V = tempfile.mkdtemp(dir=T); os.makedirs(sens.V + '/assumption_grades'); json.dump(dict(_rounds=dict(AAA='2026-12-01', BBB='2026-12-01', FFF='2026-12-01')), open(sens.V + '/assumption_grades/classes_1.json', 'w'))
    name_update.driver_model = lambda s: None; model_freeze.frozen = lambda: {'FFF'}; sens.history = lambda: {}; sens._one = _one
    old = lambda **k: dict(round='2026-11-01', rows=[], research_target=1, **k); sens.OUT = p = rec('driver_sensitivity.json', dict(as_of='2026-12-01', names=dict(AAA=old(), BBB=old(), FFF=old())))
    def other(o): o['names']['AAA'] = old(by='theirs'); o['names']['BBB'] = dict(old(by='theirs'), round='2026-12-09'); o['names']['FFF'] = old(by='theirs')
    _, d = raced(p, other, sens.run); assert {s: n.get('by') for s, n in d['names'].items()} == dict(AAA='ours', BBB='theirs', FFF='theirs'), d  # a newer round's ranges stay


def test_driver_news():
    import driver_news as N, driver_names, shared_inputs
    V = tempfile.mkdtemp(dir=T); os.makedirs(f'{V}/data'); os.makedirs(f'{V}/runs/{D}/AAA')
    for f in ('name_updates', 'earnings_reruns'): json.dump({}, open(f'{V}/data/{f}.json', 'w'))
    json.dump(dict(verdict='material', trigger_hit='CEO exit'), open(f'{V}/runs/{D}/AAA/news.json', 'w'))
    N.VAL, N.ST = V, rec('driver_news.json', dict(names=dict(AAA=dict(round='2026-12-01', moves=[], total_pct=0.0)), history=[])); shared_inputs.REG = V + '/shared_inputs.json'
    N.sens = lambda: {}; N.rows_of = lambda s, S=None: {}; driver_names.names = lambda D=None: {'AAA': '2026-12-01'}; out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out): raced(N.ST, lambda o: o['names']['AAA'].update(note='n'), N.check, D)
        raise AssertionError('ended as if saved')
    except SystemExit as e: assert 'names / AAA' in str(e.code) and not out.getvalue(), (e.code, out.getvalue())  # and no request is printed that isn't on file
    with contextlib.redirect_stdout(out): N.check(D)
    d = J.load(N.ST, depth=2)['names']['AAA']; assert d['note'] == 'n' and d['requested']['D'] == D and [r['symbol'] for r in json.loads(out.getvalue())['request']] == ['AAA'], d


def test_event_post():
    import event_flags as E, book_sync
    V = tempfile.mkdtemp(dir=T); os.makedirs(V + '/data'); p = V + '/data/event_post.json'; json.dump({}, open(p, 'w'))
    E.paused = lambda D: None; E.build = lambda *a, **k: dict(built_utc='now'); E.post_text = lambda *a: 'ours'; book_sync.sync = lambda force=False: None
    r, d = raced(p, lambda o: o.update({D: dict(text='theirs', posted_utc='t')}), E.make, D, V); assert r['posted'] is True and r['post'] is None and d[D]['text'] == 'theirs', (r, d)  # already out: not posted twice
    r, d = raced(p, lambda o: o.update({'2026-12-22': dict(text='theirs', posted_utc=None)}), E.make, '2026-12-22', V); assert r['post'] == d['2026-12-22']['text'] == 'ours', (r, d)


if __name__ == '__main__':
    bad = 0
    for n, f in [(n, f) for n, f in list(globals().items()) if n.startswith('test_') and (len(sys.argv) < 2 or n in sys.argv[1:])]:
        try: f(); print('ok', n)
        except BaseException as e: bad += 1; print('FAIL', n, type(e).__name__, str(e)[:300].replace('\n', ' '))
    sys.exit(1 if bad else 0)
