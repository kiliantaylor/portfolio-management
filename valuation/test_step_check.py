"""step_check.py on the real cases it was made for: both November Broadcom builds, the 12 faults found in other live models on 2026-12-24
(adhoc/broadcom_fault_class_1224/FINDINGS.md) and sound inputs read in the same briefs, which must pass (RULES 63). The readings are the ones
independent agents wrote without knowing the answers (adhoc/step_check_1224/readings.jsonl), the sets come from git. Run: python3 test_step_check.py"""
import copy, json, os, subprocess, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
os.environ.setdefault('PYTHONDONTWRITEBYTECODE', '1'); os.environ['NO_PAGE_FETCH'] = '1'
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import step_check as C


def saved_copies():
    """A brief names each page's saved copy, and saves the ones the round lacks; a page that will not open, or not in time, is left to the reader."""
    import source_snap as N, time
    rd = tempfile.mkdtemp(); os.makedirs(rd + '/sources'); open(rd + '/sources/a.txt', 'w').write('kept'); json.dump({'https://x.com/kept': dict(file='/elsewhere/a.txt', status='ok')}, open(rd + '/sources/index.json', 'w'))
    asked, real, wait = [], (N.http_get, C.QUIET_S), {'https://x.com/slow': 9}
    def get(u, timeout=40): asked.append(u); time.sleep(wait.get(u, 0)); return (200, 'text/html', b'<p>' + b'words ' * 99, u) if 'new' in u or 'slow' in u else (404, '', b'', u)
    N.http_get, C.QUIET_S, text = get, 1, 'see https://x.com/kept, https://x.com/new and https://x.com/gone (https://x.com/slow) https://www.sec.gov/Archives/edgar/data/1/a.htm'
    N.archived = lambda *a, **k: None
    os.environ.pop('NO_PAGE_FETCH'); t = time.time(); s = C.copies(rd, text); took = time.time() - t
    f = f'{rd}/gate/pages/sources/{N.sid("https://x.com/new")}.txt'
    assert f'https://x.com/kept: {rd}/sources/a.txt (4 characters)' in s and f'https://x.com/new: {f} (' in s and 'words' in open(f).read(), s
    assert 'No copy, open the link: https://x.com/gone https://x.com/slow\n' in s and 'sec.gov' not in s and took < 4, (s, took)
    assert list(json.load(open(rd + '/sources/index.json'))) == ['https://x.com/kept'], "the citation gate's own record is untouched"
    asked.clear(); C.copies(rd, 'https://x.com/new https://x.com/gone https://x.com/slow'); assert not asked, 'asked once, not at every brief'
    os.environ['NO_PAGE_FETCH'] = '1'; N.http_get, C.QUIET_S = real


saved_copies()
READ = {r['name']: r for r in map(json.loads, open(os.path.join(HERE, 'adhoc', 'step_check_1224', 'readings.jsonl')))}
BASE = C.base
n_ok = 0


def check(c, what):
    global n_ok
    if not c: sys.exit(f'FAIL: {str(what)[:1500]}')
    n_ok += 1


def git_set(r):
    x = subprocess.run(['git', '-c', 'safe.directory=*', '-C', C.ROOT, 'show', f"{r['commit']}:valuation/runs/{r['round']}/{r['sym']}/supervisor.json"], capture_output=True)
    return json.loads(x.stdout)


ROUND_DONE, C.round_done = C.round_done, lambda U, s: False  # the cases below are of one round's own mechanics; one_round() tests what ends it


def replay(name):
    """(faults by input as code decides them, errors) for one saved reading."""
    r = copy.deepcopy(READ[name]); S = git_set(r); s, U = r['sym'], r['round']; H = C.held(S, s)
    C.on_page = lambda *a: None  # no web in a test; the words were held against their pages when read
    if r['sized']:
        with tempfile.TemporaryDirectory() as rd:
            os.mkdir(os.path.join(rd, 'gate')); json.dump({'b': dict(inputs={k: dict(of=C.mark(S, s, k, H), text='') for k in r['inputs']}, moves={})}, open(os.path.join(rd, 'gate', 'brief_steps.json'), 'w'))
            json.dump(dict(brief='b', inputs=r['inputs']), open(os.path.join(rd, 'a.json'), 'w'))
            L, E = C.record(U, s, os.path.join(rd, 'a.json'), rd=rd, S1=S)
            return name, {k: C.faults(x) for k, x in C._j(os.path.join(rd, 'gate', 'step_check.json'), dict(inputs={}))['inputs'].items()}, E, [m['text'] for m in C.moves(None, S).values()]
    return name, {k: C.faults(x) for k, x in r['inputs'].items()}, [], [m['text'] for m in C.moves(None, S).values()]


# name: (input, words of the fault that must be among those that count), inputs that must pass
CASES = {
    'AVGO1117': (('driver ai_rev', ('SemiAnalysis cut', 'gigawatts', 'quarter shares', '$350 billion')), ()),
    'AVGO1120': (('driver ai_rev', ('gigawatts cut', 'SemiAnalysis', 'quarter shares', 'on non-TPU XPU')), ()),
    'INTC': (('driver dcai_rev', ('Arm and AMD',)), ()), 'COHR': (('constant lta_real', ('Only half',)), ()),
    'APP': (('driver ad_rev', ('bottom of', '30% year-over-year')), ()), 'VST': (('multiple EV/EBITDA#0', ('1.1x taken off',)), ('driver retail_twh',)),
    'NVDA': (('driver supply_floor', ('multiplied by 1.2407',)), ('driver edge_rev',)), 'BKNG': (('driver rn', ('x0.633',)), ('constant coupon_interest',)),
    'NFLX': (('driver sub_rev', ('No new price rise',)), ()), 'CRDO': (('driver xai_gpus', ('middle between 432',)), ()), 'GOOGL': (('driver cloud_share', ('0.45',)), ()),
    'AMZN': (('driver aws_turn', ('north of 40%',)), ()), 'AMAT': (('driver cx_fl', ('AI volume cut',)), ()), 'SNOW': (('driver new_cust', ('taken to zero in one quarter',)), ('constant int_inc', 'constant int_exp', 'multiple EV/sales#0', 'multiple P/E#1', 'multiple FCF yield#2', 'shares annual_change', 'shares gaap_basic_q3_fy27',
                                                                                         'driver opex_pct', 'formula other_income', 'formula interest')),
    'ABT': (('driver epd', ('Currency loss',)), ('driver cancer_dx',))}
FALLS = {'AVGO1117': 'Semiconductor solutions revenue falls in Q1 FY2027', 'AVGO1120': 'Semiconductor solutions revenue falls in Q1 FY2027', 'INTC': '(DCAI) revenue falls in Q3 FY2027'}


def cases():
    with ProcessPoolExecutor(4) as ex:
        for name, F, E, M in ex.map(replay, CASES):
            (k, words), sound = CASES[name]
            check(not E, (name, E))
            for w in words: check(any(w in x for x in F[k]), (name, w, F[k]))
            for x in sound: check(F[x] == [], (name, x, F[x]))
            if name in FALLS: check(any(FALLS[name] in m for m in M), (name, M))


def small():
    """A round in a folder of its own, on Vistra's live set as committed: one input changed, then read."""
    r = copy.deepcopy(READ['VST']); S = git_set(r); U, s, k = r['round'], 'VST', 'driver retail_twh'; d = tempfile.mkdtemp(); C.RUNS = d; os.makedirs(os.path.join(d, U, s, 'gate')); p = os.path.join(d, U, s, 'supervisor.json')
    put = lambda x: json.dump(x, open(p, 'w')); C.finished = lambda U, s: True; C._git = lambda rel: S if rel.endswith('supervisor.json') else dict(names=dict(VST=dict(status='done', update_date=U, base='x'))); C.on_page = lambda *a: None
    def moved(f):
        import pick_write
        return pick_write.sized(S, U, s, dict(patch=[dict(path='horizon_multiples[0].value', scale=f)]))[0]  # the step that books a changed figure
    C._versions = lambda p: [S]  # the live set's later saves are no part of this case: Vistra's of 2026-12-29 failed it
    put(S); check(C.open_texts(U, s) == [], 'a live set nobody touched is stopped by nothing, though its multiple holds case 3')
    M = 'multiple EV/EBITDA#0'
    put(moved(1.0005)); check(C.problems(U, s) == [], ('a change under his 0.5% needs no reader', C.problems(U, s)))
    put(moved(1.05)); P = C.problems(U, s); check([i for i, _ in P] == [f'unread|{M}'], P)
    check(C.commit_problems([('M', f'valuation/runs/{U}/{s}/supervisor.json')], lambda q: json.dumps(moved(1.05)), lambda q: json.dumps(S)), 'the commit is refused too')
    C.finished = lambda U, s: False; check(C.commit_problems([('M', f'valuation/runs/{U}/{s}/supervisor.json')], lambda q: json.dumps(moved(1.05)), lambda q: json.dumps(S)) == [], 'a round still being built is saved')
    sv = C._saved; C.finished = lambda U, s: True; C._saved = lambda U, s: None; C.base = lambda U, s, _b=C.base: (S, 'b'); check(C.commit_problems([('M', f'valuation/runs/{U}/{s}/supervisor.json')], lambda q: json.dumps(moved(1.05)), lambda q: json.dumps(S)), 'the commit that finishes a round is held'); C.base = BASE; C._saved = sv; C.finished = lambda U, s: True
    def read(ans, k=M):
        b = C.brief(U, s, [k], S); bid = json.load(open(os.path.join(d, U, s, 'gate', 'brief_steps.json'))); f = os.path.join(d, 'a.json')
        check(k in open(b).read() and 'moves the target' in open(b).read(), 'brief'); json.dump(dict(brief=list(bid)[-1], inputs={k: ans}), open(f, 'w')); return C.record(U, s, f)
    good = dict(steps=[], others=[], together=dict(agrees=True, why='w'), note='looked'); bad = copy.deepcopy(r['inputs'][M])
    check(read(dict(good, steps=[dict(what='x')]))[1] and C.store(U, s)['inputs'] == {}, 'an answer that is not whole writes nothing')
    L, E = read(good); check(not E and C.problems(U, s) == [], ('a clean reading passes', E, C.problems(U, s)))
    L, E = read(bad); P = C.problems(U, s); check(not E and P and P[0][0].startswith(M + '|') and '1.1x taken off' in P[0][1], (E, P))
    check('REFUSED' in str(_exit(lambda: C.refuse(U, s, 'gate'))), 'gate')
    x = moved(1.05); C._ri(x)['horizon_multiples'][0]['reason'] = 'better words for the same figure'; put(x); check(C.problems(U, s)[0][0] == f'unread|{M}', 'new words do not clear a fault, they send it back to a reader'); put(moved(1.05))
    # his pick, proven from the server's copy of his tap, books the option readers held before he saw it
    import decision_proof as DP
    def pick(scale=1.05, reading=dict(verdict='holds', steps=[]), chose='A'):
        y = moved(1.05); y['judgment_alternatives'] = [dict(item='m', alternatives=[dict(aid='a', reading=reading, patch=[dict(path='horizon_multiples[0].value', scale=scale)])])]
        y.setdefault('judgment_calls_for_kilian', []).append(dict(item='m', status='decided', options=[dict(label='A', alt='a'), dict(label='Keep', alt=None)], decided=dict(chose=chose, card='cmsg_x'))); put(y)
    was = DP.pick_proof; pick()
    try:
        DP.pick_proof = lambda *a, **k: {}; check(C.problems(U, s) == [], ('his proven pick', C.problems(U, s)))
        pick(chose='Keep'); check(C.problems(U, s) != [], 'keep the model as it is excuses nothing'); pick(scale=1.02); check(C.problems(U, s) != [], 'another figure than the one he picked')
        import pick_write as PW; k2 = 'driver retail_twh'; n9 = len(C._ri(S)['quarters']['labels']); a0 = C._ri(S)['quarters']['actual']; alt = dict(aid='a', reading=dict(verdict='holds', steps=[]), patch=[dict(path=f'drivers[id=retail_twh].quarters[{a0}:{a0 + 4}]', scale=0.9)])
        for more, n in ((None, 0), (dict(path=f'drivers[id=retail_twh].quarters[{a0 + 4}:]', scale=0.8), 1)):
            y = PW.sized(S, U, s, dict(patch=alt['patch'] + ([more] if more else [])))[0]; y['judgment_alternatives'] = [dict(item='m', alternatives=[alt])]; y.setdefault('judgment_calls_for_kilian', []).append(dict(item='m', status='decided', options=[dict(label='A', alt='a')], decided=dict(chose='A', card='cmsg_x'))); put(y)
            check([i for i, _ in C.problems(U, s) if i == f'unread|{k2}'] == [f'unread|{k2}'] * n, ('a cut in quarters his option does not name is read', n, C.problems(U, s)))
        pick(reading=dict(verdict='holds')); check(C.problems(U, s) != [], 'an option never held to these questions'); pick(reading=dict(verdict='fails', steps=[])); check(C.problems(U, s) != [], 'an option that failed'); pick()
        def no(*a, **k): raise DP.Unproven('no tap')
        DP.pick_proof = no; check(C.problems(U, s) != [], 'a pick nobody can prove')
    finally: DP.pick_proof = was
    # a full run of a new name: no record, no round it started from; its committed copy still shows what changed since
    b0, C.base = C.base, lambda U, s: (None, False); put(S); H = C.held(S, s); full = C.scope(None, S, s); check(set(full) == set(H) and any(x.startswith('formula ') for x in full), 'its first reading: every input')
    y = copy.deepcopy(S); q = C._ri(y)['driver_build']['quarters']; f9 = next(x for x in H if x.startswith('formula ') and x.count(' ') == 1); q[f9[8:]] = q[f9[8:]] + ' * 0.9'; z9 = next(x for x in full if x.startswith('driver ') and x != 'driver gen_twh'); next(e for e in C._ri(y)['drivers'] if f"driver {e['id']}" == z9)['quarters'][C._ri(y)['quarters']['actual']:] = [0] * len(H[z9])
    C.finished = lambda U, s: True; put(S); json.dump(dict(inputs={x: dict(of=C.mark(S, s, x), steps=[], others=[], together=dict(agrees=True)) for x in full}, moves={}), open(os.path.join(d, U, s, 'gate', 'step_check.json'), 'w')); check(not [i for i, _ in C.problems(U, s) if i.startswith('unread|') and 'move' not in i], ('all read', C.problems(U, s)))
    put(y); check({i for i, _ in C.problems(U, s)} >= {f'unread|{f9}', f'unread|{z9}'}, 'a formula rewritten and a driver set to zero later are read'); os.remove(os.path.join(d, U, s, 'gate', 'step_check.json')); y = pick(); st9 = C.store; json.dump(S, open(os.path.join(d, U, s, 'gate', 'set_b9.json'), 'w')); v9 = dict(of=C.mark(S, s, M), read_in='b9', steps=[], others=[], together=dict(agrees=True)); g9 = C._git; new9 = C._j(p)
    try:
        DP.pick_proof = lambda *a, **k: {}; C.store = lambda U, s: dict(inputs={M: v9}, moves={}); check(C.picked(U, s, None, new9) == {M}, 'his pick there, on an input read before it')
        C._git = lambda f: new9 if f.endswith('supervisor.json') else g9(f); check(C.picked(U, s, None, new9) == {M} and not any(i == f'unread|{M}' for i, _ in C.problems(U, s)), 'and after that pick is committed'); C._git = g9
        C.store = lambda U, s: dict(inputs={M: dict(v9, together=dict(agrees=False, why='w', effect=3.0))}, moves={}); check(C.picked(U, s, None, new9) == set(), 'not on an input a reader found wrong')
        C.store = lambda U, s: dict(inputs={}, moves={}); check(C.picked(U, s, None, C._j(p)) == set(), 'not on one nobody has read')
    finally: DP.pick_proof = was; C.store = st9; C._git = g9; put(S)
    b8 = C.brief(U, s, [M], None, S); i8 = list(C._j(os.path.join(d, U, s, 'gate', 'brief_steps.json')))[-1]; json.dump(dict(brief=i8, inputs={M: dict(steps=[], others=[], together=dict(agrees=True, why='w'), note='n')}), open(os.path.join(d, 'a8.json'), 'w')); q8 = C.store(U, s); L8, E8 = C.record(U, s, os.path.join(d, 'a8.json'))
    check(not E8 and C.store(U, s)['inputs'][M]['read_in'] == i8 and C._j(os.path.join(d, U, s, 'gate', f'set_{i8}.json')) == S, ('a first reading keeps the set it was made on', E8)); json.dump(q8, open(os.path.join(d, U, s, 'gate', 'step_check.json'), 'w')); C.base = b0
    # a company report: what the round leaves as it was is held against it
    json.dump(dict(base='b', filings_since_base=[dict(form='8-K', items='2.02', url='https://x.y')]), open(os.path.join(d, U, s, 'update.json'), 'w')); os.makedirs(os.path.join(d, 'b', s)); json.dump(S, open(os.path.join(d, 'b', s, 'supervisor.json'), 'w')); C.finished = lambda U, s: False; put(S)
    P = C.problems(U, s); check([i for i, _ in P] == ['unread|report'], P)
    b = C.report_brief(U, s); K = C._j(os.path.join(d, U, s, 'gate', 'brief_steps.json')); bid = list(K)[-1]; f = os.path.join(d, 'a.json'); H = C.held(S, s)
    ST = os.path.join(d, U, s, 'gate', 'step_check.json')
    def rep(X, fresh=True):
        if fresh: P0 = C._j(ST) or {}; P0.pop('report', None); json.dump(dict(dict(inputs={}, moves={}), **P0), open(ST, 'w'))
        json.dump(dict(brief=bid, report={k: X.get(k, []) for k in K[bid]['report']}), open(f, 'w')); return C.record(U, s, f)
    L, E = rep({}); check(not E and C.problems(U, s) == [], ('a report that contradicts nothing', E, C.problems(U, s)))
    hit = lambda g: {k: [dict(what='2% fewer customers', words='volumes rose 9%', source='https://x.y', why='w', without=[v * g for v in H[k]])]}
    L, E = rep(hit(1.3)); P = C.problems(U, s); check(not E and P and P[0][0].startswith(k + '|') and 'the new report contradicts it' in P[0][1], (E, P))
    P0 = C._j(ST); P0['report']['read'][list(K[bid]['report'])[-1]] = 'old'; json.dump(P0, open(ST, 'w')); check([i for i, _ in C.problems(U, s) if i == 'unread|report'], 'one input changed after'); C.report_brief(U, s); K2 = C._j(os.path.join(d, U, s, 'gate', 'brief_steps.json')); b2 = list(K2)[-1]; check(list(K2[b2]['report']) == list(K[bid]['report'])[-1:], 'only that one goes back')
    json.dump(dict(brief=b2, report={x: [] for x in K2[b2]['report']}), open(f, 'w')); L, E = C.record(U, s, f); P = C.problems(U, s); check(not E and [i.split('|')[0] for i, _ in P] == [k], ('and the rest stays judged', E, P))
    check(rep({}, False)[1], 'the report is not read again until a reader finds nothing')
    L, E = rep(hit(1.0001)); check(not E and C.problems(U, s) == [], 'a contradiction under his 0.5%')
    check(rep({k: [dict(what='x')]})[1], 'a contradiction without its words')
    # an input nudged by next to nothing is held against the report like one left alone
    import pick_write
    put(pick_write.sized(S, U, s, dict(patch=[dict(path=f"drivers[id=retail_twh].quarters[{len(C._ri(S)['quarters']['labels']) - 1}:]", scale=1.001)]))[0]); S1 = C._j(p); H = C.held(S1, s)
    b = C.report_brief(U, s); K = C._j(os.path.join(d, U, s, 'gate', 'brief_steps.json')); bid = list(K)[-1]; check(k in K[bid]['report'], 'the nudged input is asked about')
    L, E = rep({k: [dict(what='2% fewer customers', words='volumes rose 9%', source='https://x.y', why='w', without=[v * 1.3 for v in H[k]])]}); P = C.problems(U, s); check(not E and any(i.startswith(k + '|') for i, _ in P), ('a nudge does not hide a contradiction', E, P))
    whole(S, U, s, C.held(S, s))


def whole(S1, U, s, H):
    """Steps that pass one by one, taken together."""
    ks = ['multiple EV/EBITDA#0', 'driver retail_twh']; st = lambda ok, e: dict(what='cut', direction='down', periods='all', why='w', source='s', same_thing=True, same_way=True, size_ok=ok, effect=e)
    R = lambda ok, *e: dict(inputs={k: dict(steps=[st(ok, x)], others=[], together=dict(agrees=True)) for k, x in zip(ks, e)}, moves={}); ids = lambda P: [i.split('|')[0] for i, _ in C.whole_problems(U, s, S1, P, H, ks)]
    check(ids(R(False, 0.3, 0.3)) == ['small', 'unread'], 'small unsupported cuts on two inputs add up'); check(ids(R(False, 0.3, -0.3)) == ['unread'], 'two that offset do not'); check(ids(R(False, 0.1, 0.1)) == ['unread'], 'two tiny ones do not')
    P = R(True, 0.3, 0.3); P['inputs'][ks[0]]['steps'] = []; check(ids(P) == [], 'the steps of one input need no second look')
    P = R(True, 3.0, 3.0); d = tempfile.mkdtemp(); g = os.path.join(d, 'gate'); os.mkdir(g); json.dump(P, open(os.path.join(g, 'step_check.json'), 'w')); b = C.whole_brief(U, s, d, S1, ks); check(all(k in open(b).read() for k in ks), 'brief')
    bid = list(C._j(os.path.join(g, 'brief_steps.json')))[-1]; f = os.path.join(d, 'a.json')
    def rec(X): json.dump(dict(brief=bid, whole=dict(X, ledger=LED)), open(f, 'w')); L, E = C.record(U, s, f, rd=d, S1=S1); return E, C._j(os.path.join(g, 'step_check.json'))
    E, P = rec(dict(stacks=[], looked='both')); check(not E and ids(P) == [], ('nothing stacks', E, ids(P)))
    x = dict(inputs=ks, what='the same lost customers twice', why='w', source='s', input=ks[1], without=[v * 1.3 for v in H[ks[1]]])
    E, P = rec(dict(stacks=[x], looked='both')); check(len(E) == 1 and 'path_cause' in E[0], ('figures that make a line fall need their cause from the one who gives them', E)); x['path_cause'] = 'c https://x.y'
    E, P = rec(dict(stacks=[x], looked='both')); check(not E and ids(P) == ['whole'], ('a loss taken off twice over two inputs', E, ids(P)))
    check(rec(dict(stacks=[], looked='both'))[0], 'the same steps are not read again until a reader finds nothing')
    cc, C._card_closes = C._card_closes, lambda s, S, k, r, n=None: str(n).startswith('whole|') and set(ks) <= set(k); check(ids(P) == [], 'his card on the stack closes it'); C._card_closes = cc
    # a report's small contradictions count with the changed inputs' small ones
    late = {k: dict(against=[dict(what='w', words='w', source='s', why='w', effect=0.2)], together=dict(agrees=True), utc='1') for k in ('driver a', 'driver b', 'driver c')}
    check([i.split('|')[0] for i, _ in C.whole_problems(U, s, S1, dict(inputs={}, moves={}), H, [], late)] == ['small'], 'three small ones a report contradicts add up')
    big = lambda x: dict(steps=[dict(what='w', why='w', source='s', same_thing=True, same_way=True, size_ok=False, effect=e) for e in x], others=[], together=dict(agrees=True), utc='1')
    X = {'driver a': big([0.3, 0.3]), 'driver b': big([0.4]), 'driver c': big([0.4])}; check(any('driver b' in x and 'driver a' not in x for i, x in C.whole_problems(U, s, S1, dict(inputs={k: dict(r, steps=[]) for k, r in X.items()}, moves={}), H, [], X) if i.startswith('small|')), 'an input refused by itself does not hide the others')
    P = R(True, 3.0, 3.0); json.dump(P, open(os.path.join(g, 'step_check.json'), 'w')); P['whole'] = dict(of=C._of_whole(S1, s, H, ks), stacks=[dict(x, effect=3.0)], looked='b'); P['inputs'][ks[0]]['steps'][0]['why'] = 'other words'; check(ids(P) == ['whole'], 'other words of a reader do not ask for a new reading of the stack')
    json.dump(P, open(os.path.join(g, 'step_check.json'), 'w')); b = open(C.whole_brief(U, s, d, S1, ks)).read(); check('the same lost customers twice' in b, 'the next reader is shown the earlier stack')
    f = os.path.join(g, 'workings_whole_read.md'); L = max((C.working(S1, k) for k in C._kept(S1, s, H, set(ks))), key=len); check(len(L) > 600 and L in open(f).read() and f in b, 'the whole working of what is left alone is there')


def snow():
    """One cut taken off twice in two inputs of Snowflake's live round, seen only by the reader who had all the steps in front of them."""
    C.on_page = lambda *a: None; r = copy.deepcopy(READ['SNOW']); S = git_set(r); s, U = r['sym'], r['round']; H = C.held(S, s); ks = [k for k in H if k in r['inputs']]; d = tempfile.mkdtemp(); g = os.path.join(d, 'gate'); os.mkdir(g); st = os.path.join(g, 'step_check.json')
    json.dump(dict(inputs={k: r['inputs'][k] for k in ks}, moves={}), open(st, 'w')); C.whole_brief(U, s, d, S, ks); bid = list(C._j(os.path.join(g, 'brief_steps.json')))[-1]; f = os.path.join(d, 'a.json'); json.dump(dict(brief=bid, whole=dict(r['whole'], ledger=LED)), open(f, 'w'))
    L, E = C.record(U, s, f, rd=d, S1=S); F = C.faults(C._whole_reading(C._j(st)['whole'])); check(not E and any('taken off product revenue twice' in x for x in F) and not any('Operating income jumps' in x or 'operating income jumps' in x for x in F), (E, F))


def live():
    """Which sets count as in use, on made-up records and on the real one: a live model taken for an unfinished round would be frozen and its commits let through."""
    import combine
    was, wr, cg = C._git, C._record, combine.citation_gate; N = lambda **e: dict(names=dict(X=e)); disk = lambda R: setattr(C, '_record', lambda: R)
    def head(R, S=None): C._git = lambda f: R if f.endswith('name_updates.json') else S
    old = N(status='done', update_date='2026-11-03', base='2026-10-01'); new = N(status='pending', update_date='2026-12-02', base='2026-11-03'); done = N(status='done', update_date='2026-12-02', base='2026-11-03'); own = N(status='pending', update_date='2026-12-02', base='2026-12-02'); F = lambda U, s='X': C.finished(U, s)
    try:
        combine.citation_gate = lambda U, s: None
        disk(done); check(F('2026-12-02') and F('2026-11-03') and not F('2026-12-09') and not F('2026-12-02', 'Y'), 'a done round, an older one; a full run or a new name still being built')
        combine.citation_gate = lambda U, s: 'clean'; check(F('2026-12-09') and F('2026-12-02', 'Y'), 'the same once their audit is clean')
        disk(new); check(not F('2026-12-02') and F('2026-11-03'), 'a new round being built, though its audit is clean; the live one under it')
        disk(own); check(F('2026-12-02'), 'a live set changed in its own folder')
        # a new round, its record on disk first and committed later
        S = dict(model=dict(reconciled_inputs=dict(years=[1]))); P = [('A', 'valuation/runs/2026-12-02/X/supervisor.json')]; put = lambda q: json.dumps(S); ot, C.open_texts = C.open_texts, lambda U, s, S1=None, S0=None: ['read me' if S0 is None else 'against HEAD']
        disk(new); head(old); check(C.commit_problems(P, put, lambda q: None) == [], 'the first save of a new round goes through')
        disk(done); head(new, S); check('read me' in C.commit_problems(P, put, put)[0] and C._saved('2026-12-02', 'X') is None, 'the save that finishes it is held against the round it started from, not against its own earlier saves')
        head(done, S); check('against HEAD' in C.commit_problems(P, put, put)[0] and C.base('2026-12-02', 'X') == (S, False), 'a later change against the committed copy'); C.open_texts = ot
        d = tempfile.mkdtemp(); R0, C.RUNS = C.RUNS, d; os.makedirs(os.path.join(d, '2026-12-02', 'X')); os.makedirs(os.path.join(d, '2026-11-03', 'X')); json.dump(dict(base='2026-11-03', filings_since_base=[dict(form='10-Q')]), open(os.path.join(d, '2026-12-02', 'X', 'update.json'), 'w')); json.dump(dict(b=1), open(os.path.join(d, '2026-11-03', 'X', 'supervisor.json'), 'w'))
        for R, H0 in ((new, old), (done, new)): disk(R); head(H0, S); check(C.base('2026-12-02', 'X') == (dict(b=1), True), 'at gate and finish: the round it started from, with the new company report')
        C.RUNS = R0
    finally: C._git, C._record, combine.citation_gate = was, wr, cg
    import model_engine as ME; mv = C.move_problems
    def ice(*a): raise ME.FrozenError('frozen')
    C.move_problems = ice; check(C.open_texts('U', 'X', dict(model=dict(reconciled_inputs=dict(years=[1]))), {}) == [] and C.open_texts('U', 'X', dict(model={}), {}) == [], 'a frozen name; a set without a model'); C.move_problems = mv
    N = C._record()['names']; done = {s: e['update_date'] for s, e in N.items() if e.get('status') == 'done'}
    check(done and all(C.finished(U, s) for s, U in done.items()), 'every live round of the real record')
    for s, U in [x for x in done.items() if C._git(f'valuation/runs/{x[1]}/{x[0]}/supervisor.json')][:3]: S0 = C.base(U, s)[0]; check(S0 and C.scope(S0, copy.deepcopy(S0), s) == [], (s, U, 'is compared with its committed copy: nothing to read until it changes'))


def taken_out():
    """A number a change leaves out: compared with the saved version, sized, read, closed."""
    r = copy.deepcopy(READ['VST']); S = git_set(r); U, s = r['round'], 'VST'; H = C.held(S, s); adj = [k for k in H if k.startswith('adjustment ')]; Q = lambda x: C._ri(x)['driver_build']['quarters']
    S0 = copy.deepcopy(S); C._ri(S0).setdefault('adjustments', []).append(dict(name='new plant', value=3000.0, note='The plant signed in March adds $3bn.')); Q(S0).setdefault('constants', {})['unused_x'] = [5.0] * len(C._ri(S0)['quarters']['labels']); k = 'adjustment new plant'
    check(set(C.scope(S0, S, s)) == {k, 'constant unused_x'}, ('both are found', C.scope(S0, S, s))); e = C.sizer(U, s, S, {k: S0})(k, 3000.0); check(e and e > 0.5, ('sized by putting it back', e))
    little = C.moved_little(U, s, S0, S, [k, 'constant unused_x']); check(little == {'constant unused_x': 0.0}, ('a figure nothing used needs no reader', little))
    keep = C.RUNS, C.base, C.on_page; C.RUNS = d = tempfile.mkdtemp(); g = os.path.join(d, U, s, 'gate'); os.makedirs(g); C.on_page = lambda *a: None; C.base = lambda U, s: (S0, False); put = lambda x: json.dump(x, open(os.path.join(d, U, s, 'supervisor.json'), 'w')); put(S)
    try:
        P = C.problems(U, s); check([i for i, _ in P] == [f'unread|{k}'] and 'taken_out' in P[0][1], P); b = open(C.brief(U, s)).read(); check('TAKEN OUT by this change' in b and 'no reason given' in b and 'signed in March' in b, 'the reader sees what it held and what stood behind it')
        x = copy.deepcopy(S); C._ri(x)['taken_out'] = [dict(input=k, why='The contract was cancelled.', source='https://x.y', words='cancelled')]; put(x); check('The contract was cancelled' in open(C.brief(U, s)).read(), 'and the reason given')
        def rec(ans): json.dump(dict(brief=list(C._j(os.path.join(g, 'brief_steps.json')))[-1], inputs={k: ans}), open(os.path.join(d, 'a.json'), 'w')); return C.record(U, s, os.path.join(d, 'a.json'))
        st = dict(what='plant taken out', direction='lower', periods='all', source='s', words='w', measures='m', same_thing=False, same_way=True, size='3', size_from='x', size_ok=True, without=3000.0, why='the contract stands')
        L, E = rec(dict(steps=[st], others=[], together=dict(agrees=True, why='w'), note='n')); P = C.problems(U, s); check(not E and len(P) == 1 and P[0][0].startswith(k + '|') and 'the contract stands' in P[0][1], ('taken out with no ground is refused', E, P))
        import decision_proof as DP; pp, po = DP.pick_proof, DP.posts; y = copy.deepcopy(x); y.setdefault('judgment_calls_for_kilian', []).append(dict(item='plant', status='decided', step_check=P[0][0], options=[dict(label='A')], decided=dict(chose='A', card='cmsg_x'))); DP.pick_proof = lambda *a, **q: {}; DP.posts = lambda: dict(cmsg_x=dict(at='9999'))
        try: put(y); check(C.problems(U, s) == [], ('his card on it closes it', C.problems(U, s)))
        finally: DP.pick_proof, DP.posts = pp, po
        put(S0); check(C.problems(U, s) == [], 'put back, nothing is open'); os.remove(os.path.join(g, 'step_check.json')); put(x); C.brief(U, s); L, E = rec(dict(steps=[], others=[], together=dict(agrees=True, why='w'), note='the filing cancels it')); check(not E and C.problems(U, s) == [], ('taken out for a reason that holds', E, C.problems(U, s)))
    finally: C.RUNS, C.base, C.on_page = keep


def picked_before():
    """A step he picked on a card about several names, before the reading (Intel's moratorium cut, 12-28)."""
    import decision_proof as DP; was, said = DP.cite_proof, []
    r = dict(of='a', contested=True, steps=[dict(what='x', why='no source', same_thing=True, same_way=True, size_ok=False, source='s', effect=1.5)], together=dict(agrees=True)); f = C.fault_id('driver m', r)
    S = lambda **o: dict(model=dict(reconciled_inputs=dict(his_picks=[dict(dict(inputs=['driver m'], step='the cut returns in Q2', step_check=f, card='cmsg_x', chose='A'), **o)])))
    def proof(rec):
        said.append(rec['cite'])
        if rec['cite'] not in (dict(card='cmsg_x', chose='A'), dict(message='cmsg_m', quote='use 45.3')): raise DP.Unproven('no tap')
    DP.cite_proof = proof; go = lambda x, r=r, k='driver m': C._card_closes('X', x, k, r, None if k == 'driver m' else f)
    try:
        check(go(S()) and said, 'his tap closes it')
        check(go(S(), dict(r, contested=False)), 'no second reader outranks him (Vistra, 12-29)')
        check(not go(S(chose='B')) and not go(S(card=None)), 'not without his tap on that option')
        check(go(S(card=None, message='cmsg_m', quote='use 45.3')) and not go(S(card=None, message='cmsg_m', quote='other')), 'a figure he gave in words: only on his own words')
        check(not go(S(step_check='driver m|old')) and not go(S(step=' ')) and not go(S(inputs=['driver n'])) and not go(S(), k={'driver m', 'driver n'}), 'not another fault, input or stack, nor one that does not say what he picked')
        both = ['driver m', 'driver n']; check(go(S(inputs=both), k=set(both)) and not go(S(inputs=both)), 'all steps together: the record names every input the reader did')
        check(not go(S(), dict(r, of='b')), 'figures changed since: open again')
    finally: DP.cite_proof = was


def picked_small():
    """A small step he picked leaves the sum; the others stay (Vistra's PJM pause odds, 12-29)."""
    import decision_proof as DP; was = DP.cite_proof
    st = lambda w, e: dict(what=w, why='no source', same_thing=True, same_way=True, size_ok=False, source='s', effect=e); r = dict(of='a', utc='1', steps=[st('odds', -0.3), st('rest', -0.15)], others=[], together=dict(agrees=True)); P = dict(inputs={'driver m': r, 'driver n': dict(r, steps=[st('odds', -0.2)])}, moves={}); ks = list(P['inputs'])
    S = lambda **o: dict(model=dict(reconciled_inputs=dict(his_picks=[dict(dict(inputs=['driver m'], step='the scaled odds', small='odds', message='cmsg_m', quote='that is fine'), **o)])))
    def proof(rec):
        if rec['cite'] != dict(message='cmsg_m', quote='that is fine'): raise DP.Unproven('not his words')
    DP.cite_proof = proof; keep = C._stepped; C._stepped = lambda P, ks: []; n = lambda x: len(C.whole_problems('U', 'X', x, P, {}, ks))
    try:
        check(n(dict(model=dict(reconciled_inputs={}))) == 1, 'without a pick the small ones add up'); check(n(S()) == 0, 'his pick takes that one out, and 0.15 + 0.2 pass')
        check(n(S(quote='other')) == 1 and n(S(inputs=['driver q'])) == 1 and n(S(small='other words')) == 1 and n(S(step='')) == 1, 'not without his words, on another input, for a step worded anew, or unsaid')
        check(C._small(C._less_his(S(), 'driver m', r)) == [0, 0.15] and C._less_his(S(small='big'), 'driver m', dict(r, steps=[st('big', -0.9)]))['steps'], 'the others of the input still count, and one of 0.5% or more is never taken out here')
    finally: DP.cite_proof, C._stepped = was, keep


def taken_out_ways():
    """The review's three ways past the check, 12-24: with its formula, a second time at another figure, out of a new name's first model; and a leg that only moved up."""
    r = copy.deepcopy(READ['VST']); S = git_set(r); U, s = r['round'], 'VST'; q = lambda x: C._ri(x)['driver_build']['quarters']; n = len(C._ri(S)['quarters']['labels']); k = 'constant hair'
    f = next(x for x in C.held(S, s) if x.startswith('formula ') and x.endswith(' revenue')); seg = f[8:-8]; S0 = copy.deepcopy(S); q(S0)['constants']['hair'] = [0.8] * n; q(S0)['segments'][seg]['revenue'] = f"({q(S0)['segments'][seg]['revenue']})*hair"
    H = C.both(U, s, S0, S); e = C.sizer(U, s, S, H.gone)(k, 1); check(set(C.scope(S0, S, s, H)) == {k, f} and e and abs(e) > 0.5 and k not in C.moved_little(U, s, S0, S, [k]), ('a figure deleted with its use in the formula counts', C.scope(S0, S, s, H), e))
    Z = copy.deepcopy(S0); q(Z)['constants']['hair'] = [0.7] * n; check(C.mark(S, s, k, H) != C.mark(S, s, k, C.both(U, s, Z, S)) and C.mark(S, s, f, H) == C.mark(S, s, f), 'taken out again at another figure is read again')
    keep = C.RUNS, C.base, C.on_page, C._versions; C.RUNS = d = tempfile.mkdtemp(); g = os.path.join(d, U, s, 'gate'); os.makedirs(g); C.on_page = lambda *a: None; C.base = lambda U, s: (None, False); C._versions = lambda p: []; bj = os.path.join(g, 'brief_steps.json')
    put = lambda x: json.dump(x, open(os.path.join(d, U, s, 'supervisor.json'), 'w')); still = lambda: [i for i, _ in C.problems(U, s) if k in i]; clean = dict(steps=[], others=[], together=dict(agrees=True, why='w'), note='n')
    bad = dict(clean, steps=[dict(what='x', direction='lower', periods='all', source='s', words='w', measures='m', same_thing=False, same_way=True, size='3', size_from='x', size_ok=True, without=[1.0] * len(H.gone and C.held(S0, s)[k]), why='no ground')])
    def rec(ans): os.path.exists(bj) and os.remove(bj); C.brief(U, s, [k]); json.dump(dict(brief=list(C._j(bj))[-1], inputs={k: ans}), open(os.path.join(d, 'a.json'), 'w')); E = C.record(U, s, os.path.join(d, 'a.json'))[1]; check(not E, E)
    try:  # a new name's first model
        put(S0); rec(clean); put(S); check(still() == [f'unread|{k}'], ('taken out since a reader passed it', still())); rec(bad); check(len(still()) == 1 and still()[0].startswith(k + '|'), ('a refused removal stays open', still()))
        put(Z); put(S); check(len(still()) == 1, 'and after another save'); put(S0); check(not [i for i in still() if 'unread' not in i], 'put back')
        put(S0); rec(dict(bad)); put(S); check(still() == [f'unread|{k}'], ('one a reader found wrong is read too when it goes', still())); rec(clean); check(still() == [], ('and passes where the reason holds', still()))
        for f in os.listdir(g): os.remove(os.path.join(g, f))
        C._versions = lambda p: [S0, S]; check(still() == [f'unread|{k}'], 'in an earlier commit, gone in the last')
    finally: C.RUNS, C.base, C.on_page, C._versions = keep
    S, s = next((X, y) for y, x in READ.items() if len(C._ri(X := git_set(copy.deepcopy(x))).get('horizon_multiples') or []) > 1); A = copy.deepcopy(S); L = C._ri(A)['horizon_multiples']; m = [x for x in C.held(S, s) if x.startswith('multiple ')]
    del L[0]; H = C.both(U, s, S, A); check(list(H.gone) == [m[0]] and C.scope(S, A, s, H) == [m[0]], ('the legs after one taken out are the same', H.gone.keys(), C.scope(S, A, s, H)))


def share_out():
    w = C.working; C.working = lambda S, k: 'x' * k[1]
    try:
        small = [(i, 1000) for i in range(13)]; G = C.groups(small, {}); check(sorted(sum(G, [])) == small and len(G) == 2, ('small inputs share readers', [len(g) for g in G]))
        G = C.groups([(0, 30000), (1, 30000), (2, 100)], {}); check(len(G) == 2, ('two heavy ones do not', G)); check(C.groups([(0, 900000)], {}) == [[(0, 900000)]] and C.groups([], {}) == [], 'one too heavy for any still gets a reader')
    finally: C.working = w


def publishing():
    """A new name's first model, saved in whatever order: read before its first target goes out."""
    keep = C.RUNS, C.ROOT, C._record, C.finished, C.open_texts; d = tempfile.mkdtemp(); C.ROOT, C.RUNS = d, os.path.join(d, 'valuation', 'runs'); D = '2026-12-23'
    try:
        for s in ('NEW', 'OLD'):
            os.makedirs(os.path.join(C.RUNS, D, s)); os.makedirs(os.path.join(C.RUNS, '2026-12-01', s)); json.dump(dict(research_leg=dict(set_file=f'runs/2026-12-01/{s}/supervisor.json')), open(os.path.join(C.RUNS, D, s, 'result.json'), 'w')); json.dump({}, open(os.path.join(C.RUNS, '2026-12-01', s, 'supervisor.json'), 'w'))
        G = ['git', '-c', 'commit.gpgsign=false', '-c', 'user.name=t', '-c', 'user.email=t@t', '-C', d]; [subprocess.run(G + c, check=True, capture_output=True) for c in (['init', '-q'], ['add', '-A'], ['commit', '-qm', 'x'])]
        C._record = lambda: dict(names=dict(OLD=dict(status='done', update_date='2026-12-01', base='2026-11-01'))); C.finished = lambda U, s: True; C.open_texts = lambda U, s, *a: ['read me']
        check(C.unread_live(D) == [('valuation/runs/2026-12-01/NEW/supervisor.json', ['read me'])], ('saved already, still held; a known one unchanged is not', C.unread_live(D)))
    finally: C.RUNS, C.ROOT, C._record, C.finished, C.open_texts = keep


def _exit(f):
    try: f()
    except SystemExit as e: return e.code


LED = [dict(thing='a plant', held_in='driver a: 5 in FY2027', finding='')]


def narrow():
    """A small fix after a reading (Kilian 2026-12-29 on Vistra: "YOU ARE CLEARLY NOT USING THE NARROW FIX EXEMPTION"): on Vistra's live set as committed, the two inputs and all steps read, then changed again."""
    import pick_write as PW
    r = copy.deepcopy(READ['VST']); S = git_set(r); U, s = r['round'], 'VST'; d = tempfile.mkdtemp(); C.RUNS = d; g = os.path.join(d, U, s, 'gate'); os.makedirs(g); p = os.path.join(d, U, s, 'supervisor.json'); n = C._ri(S)['quarters']['actual']
    M, T = 'multiple EV/EBITDA#0', 'driver retail_twh'; put = lambda x: json.dump(x, open(p, 'w')); C.finished = lambda U, s: True; C.on_page = lambda *a: None
    C._git = lambda rel: S if rel.endswith('supervisor.json') else dict(names=dict(VST=dict(status='done', update_date=U, base='x')))
    def at(m, t): return PW.sized(S, U, s, dict(patch=[dict(path='horizon_multiples[0].value', scale=m), dict(path=f'drivers[id=retail_twh].quarters[{n}:]', scale=t)]))[0]
    st = lambda **k: dict(dict(what='step', direction='lower', periods='all', source='https://x.y', words='w', measures='m', estimate=False, same_thing=True, same_way=True, size='s', size_from='f', size_ok=True, why='w'), **k)
    ok = lambda *st_: dict(steps=list(st_) or [st()], others=[], together=dict(agrees=True, why='w'), note='looked'); ids = lambda: [i for i, _ in C.problems(U, s) if 'move' not in i]
    f = os.path.join(d, 'a.json'); last = lambda: list(C._j(os.path.join(g, 'brief_steps.json')))[-1]
    def answer(A, ks=None): json.dump(dict(brief=last(), **A), open(f, 'w')); return C.record(U, s, f)
    put(at(1.05, 1.2)); check(set(ids()) == {f'unread|{M}', f'unread|{T}'}, ids()); C.brief(U, s, [M, T], S); L, E = answer(dict(inputs={M: ok(), T: ok()})); check(not E and ids() == ['unread|whole'], (E, ids()))
    C.whole_brief(U, s); L, E = answer(dict(whole=dict(ledger=LED, stacks=[], looked='l'))); check(not E and ids() == [], (E, ids())); kept = C.store(U, s)
    put(at(1.0515, 1.2)); check(ids() == [], ('a fix of about 0.2% leaves the reading and the one of all steps', ids())); check(C.brief(U, s, plan=True)[0] == [], 'and no brief is written for it')
    put(at(1.05, 1.21)); check(ids() == [], ('on a driver too', ids()))
    put(at(1.08, 1.2)); check(ids() == [f'unread|{M}'], ('a change of over 0.5% is read', ids()))
    for m in (1.0515, 1.053, 1.0545, 1.056, 1.0575): put(at(m, 1.2)); x = ids()
    check(x == [f'unread|{M}'], ('small ones do not creep past it one by one', x))
    e = [C._live_moves(U, s, at(1.05, 1.2), at(m, t), [k])[k] for m, t, k in ((1.0525, 1.2, M), (1.05, 1.21, T))]; check(all(abs(x) < 0.5 for x in e), e)
    check(sum(map(abs, e)) >= 0.5, e); put(at(1.0525, 1.21)); check(ids() == [], ('two small ones, on inputs read, that reach it together: asked again', e)) if sum(map(abs, e)) < 0.5 else check(ids() != [], ('two small ones that reach it together', e))
    E = {'a': 0.3, 'b': -0.35}; X = lambda *v: dict(zip('ab', v)); keep = C._lay, C.held; C.held = lambda T, s: T; C._lay = lambda T, k, raw, H: dict(T, **{k: raw})  # output and price that move against each other
    try: check([len(C._together(dict(e), X(1, 2), X(3, 4), v, None)) for e, v in ((E, lambda T: 0.0 if T == X(1, 2) else 9), (E, lambda T: 0.6), (dict(a=0.3, b=-0.6), lambda T: 0.0), (E, lambda T: None))] == [2, 1, 1, 1], 'two tied inputs are put back as one move, unless one alone counts'); check(len(C._together(E, X(1, None), X(3, 4), lambda T: 0.0, None)) == 1, 'and only when both were read')
    finally: C._lay, C.held = keep
    # a fault closes on the figures the reader's own correction gives, and on no others
    put(at(1.05, 1.2)); H = C.held(C._j(p), s); right = H[M] / 1.05; json.dump(dict(inputs={T: kept['inputs'][T]}, moves=kept['moves']), open(os.path.join(g, 'step_check.json'), 'w'))
    C.brief(U, s, [M], S); L, E = answer(dict(inputs={M: ok(st(size_ok=False, without=right))})); check(not E and ids()[0].startswith(M + '|'), (E, ids())); bad = ids()[0]
    put(at(1.0505, 1.2)); check(ids()[0] == bad, ('a nudge neither closes the fault nor changes its id', ids()))
    put(at(1.02, 1.2)); check(ids()[0] == f'unread|{M}', 'half a correction is read again')
    y = at(1.0, 1.2); keep = C._live_moves; C._live_moves = lambda *a: {}; put(y); check(not [i for i in ids() if M in i], ('the correction itself closes it', ids())); C._live_moves = keep
    two = [('step', '', 1.0, dict(without=[2.0, 1.0])), ('step', '', 1.0, dict(without=[1.0, 3.0]))]; check(C._corrected(two, [1.0, 1.0]) == [2.0, 3.0], 'two steps are both taken out')
    check(C._corrected(two[:1] + [('other', '', 1.1, dict(without=[2.0, 1.0]))], [1.0, 1.0]) == [2.0, 1.0], 'the same correction said twice is taken once'); check(C._corrected(two[:1] + [('other', '', -2.0, dict(without=[0.0, 1.0]))], [1.0, 1.0]) is None and C._corrected([('step', '', None, dict(without=None))], [1.0, 1.0]) is None, 'two that pull apart, or one with no figures: a reader')
    # the second reading of an input holds what changed: the sound steps of the first are named, not judged again; nothing new starts while a reader is out or a fault is booked
    json.dump(dict(inputs={T: kept['inputs'][T]}, moves=kept['moves']), open(os.path.join(g, 'step_check.json'), 'w')); put(at(1.05, 1.2)); one, two_ = st(what='first cut'), st(what='second cut'); C.brief(U, s, [M], S); L, E = answer(dict(inputs={M: ok(one, two_)})); check(not E, E)
    put(at(1.12, 1.2)); check(C._first(U, s) == ([], []), C._first(U, s)); b = open(C.brief(U, s, [M], S)).read(); check('AN EARLIER READER HELD THIS INPUT' in b and '1. first cut' in b and 'new or changed since an earlier reading' in b and C.working(C._j(p), M) not in b, 'the brief names what was passed, and only new words')
    check('a reader is still out' in C._first(U, s)[0][0], 'while it reads no other starts'); new = lambda **k: dict(ok(st(what='third cut', size_ok=False, without=H[M] / 1.05)), **k)
    L, E = answer(dict(inputs={M: new(stands=[1])})); check(E and 'stands or under gone' in E[0], ('each earlier step is accounted for', E)); L, E = answer(dict(inputs={M: new(stands=[1], gone=[2])})); check(not E and [x['what'] for x in C.store(U, s)['inputs'][M]['steps']] == ['first cut', 'third cut'], (E, C.store(U, s)['inputs'][M]['steps']))
    bad2 = C._first(U, s); check(bad2[0] == [] and len(bad2[1]) == 1 and 'third cut' in bad2[1][0], bad2); y = C._j(p); y['judgment_calls_for_kilian'] = [dict(item='x', step_check=ids()[0])]; put(y); check(C._first(U, s) == ([], []), 'a fault on a card of his holds nothing up')
    # two readers side by side find one fault at two sizes, and the second another one: said to be one, both corrections together close everything, and nobody reads again
    json.dump(dict(inputs={T: kept['inputs'][T]}, moves=kept['moves']), open(os.path.join(g, 'step_check.json'), 'w')); put(at(1.05, 1.2)); h = C.held(C._j(p), s)[M]; r1 = h * 1.05
    C.brief(U, s, [M], S); L, E = answer(dict(inputs={M: ok(st(what='slow rises', size_ok=False, without=r1))})); check(not E, E); C.whole_brief(U, s, ks=[M, T]); z = lambda what, w: dict(inputs=[M], what=what, why='w', source='s', input=M, without=w)
    L, E = answer(dict(whole=dict(ledger=LED, stacks=[z('rises again', h * 1.03), z('a gain that ends', h * 0.98)], looked='l'))); check(not E, E); both = lambda: put(at(1.05 * (r1 + h * 0.98 - h) / h, 1.2)); both(); check(ids() != [], 'not yet said to be one'); put(at(1.05, 1.2))
    check('must be one' in C.same(U, s, M, 'nothing', 'slow') and 'not one fault' in C.same(U, s, M, 'a gain', 'slow') and C.same(U, s, M, 'rises', 'slow') is None, 'only one fault each, in one direction'); check([i.split('|')[0] for i in ids()] == [M, 'whole'], ids())
    both(); check(ids() == [], ('both corrections in', ids())); put(at(1.05 * 1.05, 1.2)); check(ids() != [], 'one of them left out is seen')
    # a fix made while a reader reads does not void the answer
    json.dump(dict(inputs={T: kept['inputs'][T]}, moves=kept['moves']), open(os.path.join(g, 'step_check.json'), 'w')); put(at(1.05, 1.2)); C.brief(U, s, [M], S); put(at(1.0515, 1.2)); L, E = answer(dict(inputs={M: ok()})); check(not E and ids() == ['unread|whole'], (E, ids()))
    # a reading made before readings kept their figures gets them from a copy of its set, and from no other
    old = copy.deepcopy(kept); [x.pop('held') for x in old['inputs'].values()]; [old['whole'].pop(x) for x in ('held', 'marks')]; json.dump(old, open(os.path.join(g, 'step_check.json'), 'w')); put(at(1.0515, 1.2)); check(ids() != [], 'without them it is read again')
    json.dump(at(1.04, 1.1), open(f, 'w')); check(C.remember(U, s, f) == [], 'another set gives nothing'); json.dump(at(1.05, 1.2), open(f, 'w')); C.whole_brief(U, s, S1=at(1.05, 1.2), ks=[M, T]); check(len(C.remember(U, s, f)) == 3 and ids() == [], ('the set read does', ids()))
    # the reader of all steps names an input the change had left alone, and gives its figures: booked so, nobody reads again
    A = next(k for k, v in C.held(S, s).items() if k.startswith('adjustment ') and isinstance(v, (int, float)) and v and abs(C._live_moves(U, s, PW.sized(S, U, s, dict(patch=[dict(path=f"adjustments[{[str(a.get('name')) for a in C._ri(S)['adjustments']].index(k[11:])}].value", scale=0.01)]))[0], S, [k]).get(k) or 0) > 0.5)
    def cut(x): return PW.sized(x, U, s, dict(patch=[dict(path=f"adjustments[{[str(a.get('name')) for a in C._ri(S)['adjustments']].index(A[11:])}].value", scale=0.01)]))[0]
    json.dump(kept, open(os.path.join(g, 'step_check.json'), 'w')); put(cut(at(1.05, 1.2))); check(set(ids()) >= {f'unread|{A}'}, ('a cut nobody asked for is read', ids())); v = C.held(C._j(p), s)[A]
    k2 = copy.deepcopy(kept); k2['whole']['stacks'] = [dict(inputs=[M, A], what='counted twice', why='w', source='s', input=A, without=v, effect=-3.0)]; json.dump(k2, open(os.path.join(g, 'step_check.json'), 'w')); check(ids() == [], ('the correction the reader of all steps gave', ids()))
    put(at(1.05, 1.2)); check([i.split('|')[0] for i in ids()] == ['whole'], ('not made: still open', ids()))
    m = dict(line='x', cause=[1], seen=[['falls', 'Q1 FY2027', -0.10]]); P = dict(moves={'a': dict(holds=True, cause=C._sha([1]), line='x', seen=[['falls', 'Q1 FY2027', -0.098]])}); check(C._move_read(P, m) and not C._move_read(P, dict(m, seen=[['falls', 'Q1 FY2027', -0.12]])) and not C._move_read(P, dict(m, cause=[2])) and not C._move_read(P, dict(m, seen=m['seen'] + [['falls', 'Q2 FY2027', -0.01]])), 'a fall read stays read unless deeper, elsewhere or of another cause')


def saved_first():
    """The save's refusals reach the builder while the model is a draft (Vistra 2026-12-29 met them after it was live)."""
    import safe_commit as SC
    root = tempfile.mkdtemp(); sh = lambda *a: subprocess.run(['git', '-C', root, '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True); sh('init', '-q'); rel = 'valuation/runs/2026-01-02/ZZ'
    def w(q, x): f = os.path.join(root, q); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, 'w').write(x)
    w(f'{rel}/supervisor.json', '{"a": 1, "b": 2}'); w('valuation/driver_models/ZZ/old.py', 'x = 0.37\n'); os.utime(os.path.join(root, 'valuation/driver_models/ZZ/old.py'), (1, 1)); sh('add', rel); sh('commit', '-qm', 'x')
    C.RUNS = d = tempfile.mkdtemp(); os.makedirs(f'{d}/2026-01-02/ZZ'); open(f'{d}/2026-01-02/ZZ/supervisor.json', 'w').write('{"a": 1, "b": 3}'); seen = []
    SC.commit = lambda F, m, root=None, dry=False: seen.append((F, dry)) or dict(problems=['no source'])
    check(C.save_first('2026-01-02', 'ZZ', root) == [] and not seen, 'an old leftover is not this build'); w('valuation/driver_models/ZZ/new.py', 'CUTOFF = 0.37\n'); os.utime(os.path.join(root, 'valuation/driver_models/ZZ/new.py'), (2e9, 2e9))
    P = C.save_first('2026-01-02', 'ZZ', root); check(len(P) == 2 and P[0] == 'no source' and 'new.py:1: CUTOFF = 0.37' in P[1] and seen == [(['valuation/driver_models/ZZ/new.py'], True)], (P, seen))
    os.remove(os.path.join(root, 'valuation/driver_models/ZZ/new.py')); open(f'{d}/2026-01-02/ZZ/supervisor.json', 'w').write('{"b": 3, "a": 1}'); P = C.save_first('2026-01-02', 'ZZ', root); check(len(P) == 1 and 'order' in P[0].lower(), P)


def one_round():
    """One round of readers a build, then code holds the fixes (Kilian 2026-12-29: "i told you one round and done what is this")."""
    import pick_write as PW
    C.round_done = ROUND_DONE; r = copy.deepcopy(READ['VST']); S = git_set(r); U, s = r['round'], 'VST'; C.RUNS = d = tempfile.mkdtemp(); g = os.path.join(d, U, s, 'gate'); os.makedirs(g); p = os.path.join(d, U, s, 'supervisor.json'); n = C._ri(S)['quarters']['actual']
    M, T, A = 'multiple EV/EBITDA#0', 'driver retail_twh', 'driver gen_twh'; put = lambda x: json.dump(x, open(p, 'w')); C.finished = lambda U, s: True; C._saved = lambda U, s: S; C.since = lambda U, s: '2026-12-01'; C.on_page = lambda rd, S, src, w: w != 'made up'
    def at(m, t, a=1.0, **say): x = PW.sized(S, U, s, dict(patch=[dict(path='horizon_multiples[0].value', scale=m), dict(path=f'drivers[id=retail_twh].quarters[{n}:]', scale=t), dict(path=f'drivers[id=gen_twh].quarters[{n}:]', scale=a)]))[0]; C._ri(x).update(say); return x
    st = dict(what='step', direction='lower', periods='all', source='https://x.y', words='w', measures='m', estimate=False, same_thing=True, same_way=True, size='s', size_from='f', size_ok=True, why='w'); f = os.path.join(d, 'a.json'); B = lambda: C._j(os.path.join(g, 'brief_steps.json')) or {}
    rd = lambda *x: dict(steps=list(x) or [st], others=[], together=dict(agrees=True, why='w'), note='looked'); ids = lambda: [i for i, _ in C.problems(U, s)]
    def answer(bid, **A_): json.dump(dict(brief=bid, **A_), open(f, 'w')); L, E = C.record(U, s, f); check(not E, E)
    put(at(1.05, 1.2)); H = C.held(C._j(p), s); right = H[M] / 1.05; C.brief(U, s, [M, T], S); C.whole_brief(U, s, ks=[M, T]); b1, b2 = list(B()); check(not C.round_done(U, s), 'nobody has answered')
    answer(b1, inputs={M: rd(dict(st, what='slow rises', size_ok=False, without=right)), T: rd()}); check(not C.round_done(U, s), 'the reader of all steps is still out: the round is not over')
    answer(b2, whole=dict(ledger=LED, stacks=[dict(inputs=[M], what='rises again', why='w', source='s', input=M, without=H[M] * 0.97)], looked='l')); check(C.round_done(U, s), 'all answered: over')
    check(ids()[0].startswith(M + '|') and 'after|whole ' + M in ids(), ('what they found is open', ids())); said = C.main(['brief', U, s]); check(said == 1 and len(B()) == 2, 'no second brief is written'); check(C.main(['contest', U, s, M, 'https://x.y']) == 2 and C.main(['whole', U, s]) == 1 and len(B()) == 2, 'by no other way either')
    put(at(1.03, 1.2)); check(set(ids()) == {f'after|{M}', f'after|whole {M}'}, ('other figures than the reader gave, with no word why', ids()))
    say = lambda fd, w='w': dict(input=M, finding=fd, why='y', source='https://x.y', words=w); put(at(1.03, 1.2, after_reading=[say('slow rises'), say('rises again')])); check(ids() == [], ('answered with a source', ids()))
    put(at(1.05, 1.2, after_reading=[say('slow rises'), say('rises again')])); check(ids() == [], ('a reader wrong on a fact: the figures stay, no second reader', ids())); put(at(1.05, 1.2, after_reading=[say('slow rises', 'made up'), say('rises again')])); check('after|entry' in ids() and len(ids()) == 2, ('words that are not on the page close nothing', ids()))
    C.same(U, s, M, 'rises again', 'slow rises'); put(at(1.0, 1.2)); check(not [i for i in ids() if M in i], ("the reader's own figures close it", ids()))
    put(at(1.0, 1.2, 1.1)); check(not [i for i in ids() if 'unread' in i] and C.unread_since(U, s) == [A], ('an input changed after the round is asked of nobody, and told', ids(), C.unread_since(U, s)))
    C.since = lambda U, s: '2099'; check(not C.round_done(U, s), 'the next build has a round of its own')


def sizes():
    """Vistra's draft of 2026-12-28: a worked-out line one step behind its drivers put 0.38% on every size, and the horizon debt, which a formula holds, moved nothing."""
    import pick_write as PW
    S = git_set(copy.deepcopy(READ['VST'])); U, s = READ['VST']['round'], 'VST'; R = C._ri(S); H = C.held(S, s); k = 'balance net_debt_horizon'; f = C.sizer(U, s, S)
    check('balance.net_debt_horizon' in R['driver_build']['set'], 'the formula holds it'); a, b = f(k, H[k] + 1000), f(k, H[k] - 1000); check(a < -0.5 < 0.5 < b, ('debt moves the target', a, b))
    nd = 'balance net_debt'; check(f(nd, H[nd]) == 0 and f(nd, H[nd] + 1000) == a, ("debt missing today is sized at the horizon, where the target rests on it", f(nd, H[nd] + 1000), a))
    keep = PW.sized
    def behind(d, U, s, alt, spec=None): T, w = keep(d, U, s, alt, spec); C._ri(T)['balance']['minorities'] = (C._ri(T)['balance'].get('minorities') or 0) + 1000; return T, w
    PW.sized = behind
    try: e = C.sizer(U, s, S)('driver retail_twh', H['driver retail_twh'])
    finally: PW.sized = keep
    check(e == 0.0, ('what sizing itself changes is no part of a size', e))


def older_picks():
    """A fix that changes an input he had decided something on names each of those picks first (Nvidia 2026-12-29: a reader's $22.0B went over his $16.0B)."""
    import decision_proof as DP
    g = lambda c: git_set(dict(commit=c, round='2026-12-04', sym='NVDA')); A, B, D0, D = side_by_side_sets(g, '1bbdc4ff~1', '1bbdc4ff', '0290a101~1', '0290a101'); U, s, k = '2026-12-04', 'NVDA', 'driver acie'
    P = dict(C.pick_problems(U, s, A, B)); t = P['his pick|driver acie']
    check(set(P) == {'his pick|driver acie', 'his pick|driver opex'}, ('the fix of that morning is refused on the inputs that hold picks, not on the others it moved', set(P)))
    ENT = 'cmsg_01HdhANNPxz1f5xqDwR22cfL5mDr5GCavM1avzTwM6HGXE'; check(f'[{ENT}]' in t and 'he chose "Hold $16.0B (booked)"' in t and 'older_picks' in t and '"kept"' in t, ('it names the card and what to write', t))
    check(any(i == 'his pick|driver acie' for i, _ in C.problems(U, s, B, A)), 'the check every way into a live model runs holds it')
    def said(S0, S1, words, only=None):
        T = copy.deepcopy(S1); i, L = next((i, L) for x, i, L in C.older_picks(U, s, S0, S1) if x == k); R = C._ri(T); R['older_picks'] = [dict(input=k, id=i, picks={c['key']: words.get(c['key'], dict(kept='ACIE revenue')) for c, _, _ in L if only is None or c['key'] in only})]; return T
    open_ = lambda S0, S1: dict(C.pick_problems(U, s, S0, S1)).get('his pick|driver acie', '')
    pk, C.picked = C.picked, lambda *a: set()  # no new pick in these sets, as the first two lines have just shown; asked once
    kept = {ENT: dict(kept='16,000 in FY29')}
    t = open_(A, said(A, B, kept)); check('decided 1 thing' in t and ENT in t and 'is not in the working' in t, ('"kept" over the figure that replaced it does not pass', t))
    check(open_(D0, said(D0, D, kept)) == '', 'the restored figure passes'); check('decided 5 thing' in open_(D0, said(D0, D, kept, {ENT})), 'each pick needs its own word')
    T = said(D0, D, kept); C._ri(T)['older_picks'][0]['id'] = 'another change'; check('decided 6 thing' in open_(D0, T), 'an answer is good for one change alone')
    T = said(D0, D, kept); next(x for x in C._ri(T)['drivers'] if x['id'] == 'acie')['derivation'] = 'New sum. BEFORE: ACIE revenue, 16,000 in FY29'; C._ri(T)['inputs_detail'] = [x for x in C._ri(T)['inputs_detail'] if 'acie' not in str(x.get('input'))]
    check(ENT in open_(D0, T), 'words that stand only in the history of a working show nothing')
    err = {ENT: dict(error='counted twice')}; check('needs tell' in open_(D0, said(D0, D, err)), 'a corrected error is told'); err[ENT]['tell'] = 'It was counted twice.'; T = said(D0, D, err); check(open_(D0, T) == '', 'a plain error goes through')
    b0, j0, sv = C.base, C._j, DP.server; C.base = lambda *a: (D0, False); C._j = lambda p, d=None: T if p.endswith('supervisor.json') else j0(p, d)
    try: N = C.pick_notes(U, s); check(len(N) == 1 and N[0].endswith('It was counted twice.'), ('and the result of the fix says so', N))
    finally: C.base, C._j = b0, j0
    tap = lambda i, at: [dict(chosen_by='he', option_index=0, at=at)]; day = lambda d: f'2026-{d}T12:00:00Z'
    DP.server = lambda: dict(msgs={}, members={'he'}, cards={ENT: dict(labels=['Hold']), 'late': dict(labels=['Grow it']), 'early': dict(labels=['Grow it'])}, taps={ENT: tap(0, day('11-18')), 'late': tap(0, day('12-20')), 'early': tap(0, day('11-02'))})
    try:
        n = lambda c, ch='Grow it': open_(D0, said(D0, D, {ENT: dict(newer=dict(card=c, chose=ch))}))
        check(n('late') == '' and 'older than this pick' in n('early') and 'same card' in n(ENT, 'Hold') and 'no tap' in n('late', 'Shrink it') + 'no tap' and n('nosuch'), 'a newer answer is proven and newer')
    finally: DP.server = sv
    H = C._wide(D, C.held(D, s)); left = [c['question'] for c in C.his_cards(D, H) if not c['inputs']]; check(all('growth' in q.lower() or 'P/E' in q for q in left), ('every other card is held by something', left))
    check(C._on({'multiple EV/sales#0': 1, 'driver x': 1}, 'horizon_multiples[EV/sales].weight') == {'weights'} and C._on({'multiple EV/EBITDA#0': 1, 'multiple P/E#1': 1}, 'Horizon P/E multiple') == {'multiple P/E#1'} and C._on({'input sotp': 1}, 'SOTP parts') == {'input sotp'}, 'weights, multiples and parts by their plain names')
    item = lambda S: next(i for i in S['judgment_alternatives'] if i['item'] == 'accounting_probe_factor')
    def reword(x, y): T = copy.deepcopy(D); item(T)['booked'] = item(T)['booked'].replace(x, y); return [i for i, _ in C.pick_problems(U, s, D, T)]
    check('0.9232' in item(D)['booked'] and reword('0.9232', '0.95') == ['his pick|item accounting_probe_factor'] and reword('2026', '2027') == [], ('an item no input is named after: the figure he picked leaves its text', reword('0.9232', '0.95')))
    T = copy.deepcopy(D); C._ri(T)['horizon_multiples'][0]['weight'] = 0.123; check(C._wide(T, {})['weights'] != C._wide(D, {})['weights'], 'a weight counts as changed')
    T = copy.deepcopy(D); next(x for x in C._ri(T)['drivers'] if x['id'] == 'acie')['derivation'] += ' Reworded.'; check(C.pick_problems(U, s, D, T) == [], 'new words on the same figures ask nothing')
    with tempfile.TemporaryDirectory() as rd:
        t = open(C.brief(U, s, only=[k], S0=D0, S1=D, rd=rd)).read(); check('DECIDED BY THE OWNER' in t and 'Decided: Hold $16.0B (booked)' in t, 'the reader sees what he decided')


def side_by_side_sets(g, *commits):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex: return list(ex.map(g, commits))


def moves():
    was = C.lines; lab = [f'Q{q} FY{y}' for y in (2026, 2027) for q in (1, 2, 3, 4)]; C.lines = lambda S: ({'driver ps': [54.0, 55, 56, 57, 58, 59, 60, 57]}, lab, 4, [1300.0 + 50 * i for i in range(8)])
    try:
        for f, n in (('prod + ps', 0), ('prod * ps', 1)): check(len(C.moves(None, dict(model=dict(reconciled_inputs=dict(driver_build=dict(quarters=dict(revenue=f))))))) == n, 'a small line added to revenue is measured against the company, another driver in its own unit')
        base = [10.0, 11, 12, 13, 14, 12, 13, 14]  # a fall of 14% in Q2 FY2027
        for what, now, n in (('the same fall on a line another input moved', [10.0, 11, 12, 13, 15, 12.9, 14, 15], 0), ('a fall made smaller', [10.0, 11, 12, 13, 14, 13, 13.5, 14], 0), ('a fall made deeper', [10.0, 11, 12, 13, 14, 11, 13, 14], 1),
                             ('a new fall beside the old one', [10.0, 11, 12, 13, 14, 12, 11, 14], 1), ('a line with no fall before', None, 1)):
            C.lines = lambda S: ({'seg': S['v']}, lab, 4, S['v'])
            check(len(C.moves(dict(v=base) if now else dict(v=[10.0, 11, 12, 13, 14, 15, 16, 17]), dict(v=now or base, model={}))) == n, what)
    finally: C.lines = was
    lab = [f'Q{q} FY{y}' for y in (2026, 2027, 2028) for q in (1, 2, 3, 4)]; kinds = lambda v, a=4: [(k, lab[i]) for k, i, _ in C.moves_of(v, lab, a)]
    check(kinds([10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21]) == [], 'steady growth'); check(kinds([10, 9, 11, 14, 13, 12, 14, 17, 15, 14, 16, 19], 6) == [], 'a season the reported quarters show')
    check(('falls', 'Q1 FY2027') in kinds([10, 11, 12, 13, 12.5, 14, 16, 18, 19, 20, 21, 22]), 'a fall the record never had')
    check(kinds([10, 10, 10, 10, 11, 11, 11, 11, 14, 14, 14, 14]) == [], 'growth that only speeds up')
    lab += [f'Q{q} FY2029' for q in (1, 2, 3, 4)]; check(kinds([10] * 4 + [13] * 4 + [14] * 4 + [18] * 4) == [('grows faster again', 'Q4 FY2029')], 'growth that slows and speeds up again')
    m = dict(cause=[dict(line='x', periods=['Q1'], cause='plant shut', source='s', words='w')], periods=['Q1', 'Q2']); check(C._uncaused(m) == ['Q2'], 'a cause covers the periods it names')
    check(C._uncaused(dict(m, cause=[dict(m['cause'][0], words='')])) == ['Q1', 'Q2'], 'a cause without its source words is none')
    eff = lambda *e: dict(steps=[dict(what=str(i), why='w', source='s', same_thing=True, same_way=True, size_ok=False, effect=x) for i, x in enumerate(e)], others=[], together=dict(agrees=True))
    e = dict(what='x', why='w', estimate=True, source='', same_thing=True, same_way=True, size_ok=True, effect=5.0); F = lambda **k: C.faults(dict(steps=[dict(e, **k)], others=[], together=dict(agrees=True)))
    check(F() == [] and F(size_ok=False) and F(same_thing=False), 'our own estimate stands on its evidence, not on a printed figure')
    check([len(C.faults(eff(*e))) for e in ((0.3,), (0.3, 0.3), (0.3, -0.3), (0.5,), (None,), ())] == [0, 2, 0, 1, 1, 0], 'small faults count once they add up')



def ordered_unread():
    """His order to go live without a review opens the named drivers at their named figures, on his proven words only."""
    import decision_proof as DP; was, old = DP.cite_proof, C._problems
    def proof(r):
        if r['cite'] != dict(message='cmsg_1', quote='no review'): raise DP.Unproven('not his')
        return dict(message='cmsg_1', at='')
    S = lambda years, **e: {'model': {'reconciled_inputs': {'drivers': [{'id': 'm', 'years': years, 'quarters': []}], 'no_reading': [dict(dict(inputs={'driver m': mark}, message='cmsg_1', quote='no review'), **e)]}}}
    mark = None; mark = C.figures_mark(S([1, 2]), 'driver m')
    out = [('unread|driver m', ''), ('unread|whole', ''), ('unread|move 1', ''), ('driver m|fault', ''), ('his pick|driver m', '')]
    DP.cite_proof = proof; C._problems = lambda *a: list(out); n = lambda x, raw=False: [i for i, _ in C.problems('U', 'X', x, {}, raw)]
    try:
        check(n(S([1, 2])) == ['driver m|fault', 'his pick|driver m'], 'only the missing readings open')
        check(n(S([1, 2]), True) == [i for i, _ in out], 'raw: all of it')
        for x, why in ((S([1, 3]), 'other figures'), (S([1, 2], quote='go'), 'words he did not write'), (S([1, 2], message='cmsg_2'), 'another message')): check(len(n(x)) == 5, why)
        T = lambda v: dict(S([1, 2]), symbol='X') | {'model': {'reconciled_inputs': dict(S([1, 2])['model']['reconciled_inputs'], driver_build={'quarters': {'constants': {'c': v}}}, no_reading=[dict(inputs={'constant c': cm}, message='cmsg_1', quote='no review')])}}
        cm = None; cm = C.figures_mark(T(3), 'constant c'); check(bool(cm), 'a constant has its mark'); check(C.figures_mark(T(3), 'constant nosuch') is None, 'no such input')
        check(set(C.unread_by_order(T(3))) == {'constant c'}, 'an input that is no driver opens too'); check(not C.unread_by_order(T(4)), 'not at another figure')
        out.append(('unread|driver k', '')); check('unread|driver k' in n(S([1, 2])) and 'unread|whole' in n(S([1, 2])), 'another input still needs its reader')
    finally: DP.cite_proof, C._problems = was, old


def changed():
    """_changed names what `git diff HEAD` names, also when the shared index is behind on a file."""
    T = tempfile.mkdtemp(); g = lambda *a: subprocess.run(['git', '-C', T, '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True, text=True).stdout.split()
    def put(p, t):
        with open(os.path.join(T, p), 'w') as f: f.write(t)
    g('init', '-q'); [put(p, '1') for p in ('same', 'edited', 'behind', 'gone')]; g('add', '.'); g('commit', '-qm', 'a'); old = g('rev-parse', 'HEAD:behind')[0]
    put('behind', '2'); g('commit', '-qam', 'b'); g('update-index', '--cacheinfo', f'100644,{old},behind'); put('edited', '3'); os.remove(os.path.join(T, 'gone')); put('never saved', '1')
    P = ['same', 'edited', 'behind', 'gone', 'never saved', 'nosuch']; r0, C.ROOT = C.ROOT, T
    try: got = C._changed(P)
    finally: C.ROOT = r0
    check(got == ['edited'] and set(g('diff', '--name-only', 'HEAD', '--', *P)) == {'edited', 'gone'}, ('git names the one off disk too; the caller leaves that one out', got))


def remarked():
    """A segment multiple the nightly re-marks is compared as booked; one typed over the re-mark, or booked anew, is a change."""
    seg = lambda m, v, b=20.0: [{'name': 'Cloud', 'multiple': m, 'ntm_metric': 5.0, 'remark': {'by': 'multiple_remark.py', 'booked_value': b, 'value': v}}]
    f = C._figures; check(f(seg(21.0, 21.0)) == f(seg(19.0, 19.0)) == [{'multiple': 20.0, 'ntm_metric': 5.0}], f(seg(21.0, 21.0)))
    check(f(seg(18.0, 19.0)) != f(seg(19.0, 19.0)) and f(seg(19.0, 19.0, 22.0)) != f(seg(19.0, 19.0)), 'a real change is seen')


if __name__ == '__main__':
    import side_by_side
    def own(f):  # each group in its own process: none reads what another leaves
        def go(): f(); print(f'{f.__name__}: {n_ok} checks passed')
        return f.__name__, go
    side_by_side.run([own(f) for f in (cases, small, live, share_out, publishing, taken_out, taken_out_ways, picked_before, picked_small, narrow, sizes, saved_first, one_round, older_picks, moves, snow, ordered_unread, changed, remarked)]); print('test_step_check ok')
