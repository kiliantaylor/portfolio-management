"""Tests for pick_write.py: one step writes an option for sizing, the check and booking. python3 test_pick_write.py"""
import copy, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import model_engine as me, multiple_remark as MR, exit_growth as G, pick_write as PW, decision_proof as DP, shared_drivers as SD
me.project = lambda mi: [dict(i=i + 1, nopat=v, label=f'FY{2026 + i}') for i, v in enumerate(next(x for x in mi['drivers'] if x['id'] == 'np')['years'])]
me.resolve_drivers = lambda mi: mi
me.apply_buyback_reprice = lambda mi: (mi, None)
U, S_ = '2026-12-02', 'ZZ'
LEO = dict(target='Leo', kind='adjustment', fixed=0.0, terms=[dict(leg='P/E#0', coef=100.0)])
SPEC = dict(names={}, coupled={S_: [LEO]})
G._spec = lambda: copy.deepcopy(SPEC); DP._spec_coupled = lambda sym: copy.deepcopy(SPEC['coupled'].get(sym) or [])
near = lambda a, b, n=6: round(a, n) == round(b, n)
ri = lambda S: S['model']['reconciled_inputs']
NP = [100.0, 120.0, 150.0, 165.0, 170.0]
F0 = round(G.term((150 / 120 - 1) - (120 / 100 - 1), -0.1), 4)


def leg(metric, pre, m=1.1, y=False):
    b = round(pre / F0 if y else pre * F0, 6)
    return dict(metric=metric, value=MR.remark_value(b, m, yield_leg=y), weight=0.5, remark=dict(booked_value=b, value=MR.remark_value(b, m, yield_leg=y), multiplier=m, by='multiple_remark.py', date='2026-12-21'))


def mk(*alts):
    L = [leg('P/E', 20.0), leg('FCF yield', 0.05, y=True)]; b = [h['remark']['booked_value'] for h in L]
    RI = dict(base=dict(fy_end='2025-12-31'), drivers=[dict(id='np', years=list(NP)), dict(id='rev', years=[1.0, 2.0])], horizon_multiples=L, events=[],
              adjustments=[dict(name='Leo add-back', value=round(100 * b[0], 1)), dict(name='Cash', value=7.0)],
              comps_summary=dict(growth_term=dict(factor=F0, dG_ours=0.05, dG_cons=-0.1, fy1='2026-12', carried={'P/E#0': dict(pre=20.0, booked=b[0]), 'FCF yield#0': dict(pre=0.05, booked=b[1])}, not_carried={'adj:Cash': 'cash'})))
    MR.remark_coupled(RI, LEO, '2026-12-21')
    return dict(model=dict(reconciled_inputs=RI), judgment_alternatives=[dict(item=f'i{n}', alternatives=[dict(aid='a1', patch=p if isinstance(p, list) else [p])]) for n, p in enumerate(alts)])


def alt(d, i): return d['judgment_alternatives'][i]['alternatives'][0]


def snap(d, i):
    c = dict(item=f'i{i}', question='q', options=[dict(label='x', alt='a1'), dict(label='keep', booked=True)])
    return DP.snapshot(U, S_, 0, d, c, 'card', '2026-01-01T00:00:00Z')


def booked(d, post, others=()):
    """decision_proof.book's steps, in memory: the set, with the proof checked before and after the figures that follow."""
    d = copy.deepcopy(d); then = DP.at_post(d, U, S_, post); assert not DP.moved_under(then, S_, post, list(others))
    state, der, P = DP.replay(then, S_, [(post, 'x', '2026-01-02T00:00:00Z'), *others]); assert not P, P
    was = copy.deepcopy(ri(d)); a = PW.current(d, U, S_, post['item'], post['options']['x']['alt'])
    _, specs, ch = PW.place(d, U, S_, a); PW.outdate(d, U, S_, post['item'], a, specs, ch, was)
    hold = lambda: DP.set_problems(DP.at_post(d, U, S_, post, specs), S_, state, der, DP.masks_of([post]))
    assert not hold(), hold(); L = PW.settle(d, U, S_, specs); assert not PW.stuck(L), L; assert not hold(), hold()
    return d, specs


def same(d, i):
    """Sized == booked == what a second run of the derived step leaves."""
    A, w = PW.sized(d, U, S_, alt(d, i)); assert not PW.stuck(w['lines']), w['lines']
    post, P = snap(d, i); assert not P, P
    B, specs = booked(d, post); assert ri(A) == ri(B), [(k, ri(A)[k], ri(B)[k]) for k in ri(A) if ri(A)[k] != ri(B)[k]]
    C = copy.deepcopy(B); assert PW.settle(C, U, S_, specs) == [] and ri(C) == ri(B); return B


pt = lambda i, v, pre=None, **k: dict(path=f'horizon_multiples[{i}].value', value=v, struck_value=v, struck_on=None, **({'growth': {'pre': pre}} if pre else {}), **k)
def typed(d, i, pre, n=0, y=False):  # a typed multiple stamped as size stamps it
    p = alt(d, i)['patch'][n]; on = ri(d)['horizon_multiples'][1 if y else 0]['remark']['booked_value']
    p.update(struck_value=round(pre / F0 if y else pre * F0, 6), struck_on=on, growth=dict(pre=pre)); MR.follow_alts(d, S_, SPEC); return d


UP = dict(path='drivers[id=np].years[2:3]', value=[140.0])
# 1. a driver that leaves profit alone; one that moves the factor: the multiple, the yield and the item on the multiple all follow
assert PW.sized(mk(UP), U, S_, dict(patch=[dict(path='drivers[id=rev].years[0:1]', value=[3.0])]))[1]['lines'] == []
d = mk(UP); B = same(d, 0); g = G.booked(B); h = ri(B)['horizon_multiples']; f1 = g['factor']
assert f1 != F0 and near(h[0]['remark']['booked_value'], 20 * f1) and near(h[1]['remark']['booked_value'], 0.05 / f1) and near(h[0]['value'], round(20 * f1, 6) * 1.1)
assert near(ri(B)['adjustments'][0]['value'], 100 * h[0]['value'], 3) and not G.problems(U, S_, dict(B, judgment_alternatives=[]), SPEC)
# 2. a pick that replaces a whole list is booked (2026-12-22: it was recorded as decided and the old list stayed)
d = mk(dict(path='events', value=[dict(name='ATM', p=0.8)])); assert ri(same(d, 0))['events'] == [dict(name='ATM', p=0.8)]
# 3. a re-marked multiple: typed, scaled, and a yield; the live figure is the re-mark of the pick
B = same(typed(mk(pt(0, 1.0)), 0, 24.0), 0); h = ri(B)['horizon_multiples'][0]; assert near(h['remark']['booked_value'], 24 * F0) and h['value'] == MR.remark_value(round(24 * F0, 6), 1.1)
assert G.booked(B)['carried']['P/E#0']['pre'] == 24.0 and near(ri(B)['adjustments'][0]['value'], 100 * h['value'], 3)  # the item on it moves too
B = same(mk(dict(path='horizon_multiples[metric=P/E].value', scale=1.2)), 0); assert near(ri(B)['horizon_multiples'][0]['remark']['booked_value'], 24 * F0)
B = same(typed(mk(pt(1, 1.0)), 0, 0.06, y=True), 0); assert near(ri(B)['horizon_multiples'][1]['value'], round(0.06 / F0, 6) / 1.1)
# 4. the item on a multiple, by list index and by name: the pick changes its dollar amount, and keeps the nightly re-mark
for path in ('adjustments[0].value', 'adjustments[name=Leo add-back].value'):
    d = mk(dict(path=path, value=1.0)); on = MR.booked_of(ri(d)['adjustments'][0], 'value'); p = alt(d, 0)['patch'][0]
    p.update(struck_value=on * 0.6, struck_on=on, growth=dict(pre=1200.0)); MR.follow_alts(d, S_, SPEC); B = same(d, 0)
    assert near(ri(B)['adjustments'][0]['value'], 60 * ri(B)['horizon_multiples'][0]['value'], 2), path
fx = dict(SPEC, coupled={S_: [dict(LEO, fixed=50.0)]}); inp, P = PW.coupled_inputs(ri(mk()), fx['coupled'][S_], dict(patch=[dict(path='adjustments[0].value', value=9.0)])); assert P and not inp  # which input moved is not known
assert PW.coupled_inputs(ri(mk()), fx['coupled'][S_], dict(patch=[dict(path='adjustments[0].value', value=9.0)], coupled=dict(Leo=dict(fixed=9.0)))) == (dict(Leo=dict(fixed=9.0)), [])
inp, P = PW.coupled_inputs(ri(mk()), [LEO], dict(patch=[dict(path='horizon_multiples[0].value', value=18.0), dict(path='adjustments[0].value', value=1800.0)])); assert P and not inp  # both moved: the item's own part is not known
# 5. the growth record: taken off the factor; typed at the factor of its own path; typed with no record; an option on the factor itself
d = mk([UP, pt(0, 30.0)]); alt(d, 0)['patch'][1].update(growth=dict(not_carried='card'), struck_on=ri(d)['horizon_multiples'][0]['remark']['booked_value']); MR.follow_alts(d, S_, SPEC); B = same(d, 0)
assert 'P/E#0' not in G.booked(B)['carried'] and G.booked(B)['not_carried']['P/E#0'] == 'card' and ri(B)['horizon_multiples'][0]['remark']['booked_value'] == 30.0
on = [h['remark']['booked_value'] for h in ri(mk())['horizon_multiples']]
own = [UP, dict(pt(0, round(20 * f1, 4)), struck_on=on[0]), dict(pt(1, round(0.05 / f1, 6)), struck_on=on[1])]
A = mk(); PW.place(A, U, S_, dict(patch=copy.deepcopy(own))); assert G.booked(A)['factor'] == f1 and PW.settle(A, U, S_, [LEO]) == [] and near(ri(A)['horizon_multiples'][0]['remark']['booked_value'], 20 * f1, 4)
d = mk(copy.deepcopy(own)); post, P = snap(d, 0); assert post is None and 'without saying what it was before it' in str(P)  # no new card goes out on such an option
nog = mk(copy.deepcopy(own)); G.booked(nog).pop('carried'); post, P = snap(nog, 0); post.pop('growth_factor'); B, _ = booked(d, post)  # posted before the record existed (Credo): booked as typed
assert [h['remark']['booked_value'] for h in ri(B)['horizon_multiples']] == [p['value'] for p in own[1:]] and G.booked(B)['factor'] == f1
A, w = PW.sized(mk(), U, S_, dict(patch=[UP, dict(pt(0, 25.0), struck_on=on[0])])); assert PW.stuck(w['lines'])  # nobody said whether 25x carries it
try: PW.sized(mk(), U, S_, dict(patch=[dict(path='horizon_multiples[0].value', scale=0.9, growth=dict(factor=1.0))])); assert 0
except ValueError as e: assert 'is a fix, not a pick' in str(e)
A = mk(); PW.place(A, U, S_, dict(patch=[dict(path='horizon_multiples[0].value', add=1.0)])); assert PW.undeclared(mk(), dict(patch=[dict(path='horizon_multiples[0].value', add=1.0)])) == ['horizon_multiples[0].value']
# 6. two picks in a row: the first moves the factor under a card already posted; its option is booked at the figure it is sized at now
d = typed(mk(UP, pt(0, 1.0), dict(path='adjustments[0].value', value=1.0)), 1, 24.0); it = ri(d)['adjustments'][0]; on = MR.booked_of(it, 'value')
alt(d, 2)['patch'][0].update(struck_value=round(1200 * F0, 1), struck_on=on, growth=dict(pre=1200.0)); MR.follow_alts(d, S_, SPEC)
posts = [snap(d, i)[0] for i in range(3)]; B, _ = booked(d, posts[0]); assert G.booked(B)['factor'] == f1
for i in (1, 2):
    A, _ = PW.sized(B, U, S_, alt(B, i)); C, _ = booked(B, posts[i]); a, c = ri(A), ri(C)
    assert a['horizon_multiples'] == c['horizon_multiples'] and near(a['adjustments'][0]['value'], c['adjustments'][0]['value'], 1), i
    old = {k: v for k, v in posts[i].items() if k != 'growth_factor'}; assert DP.at_post(B, U, S_, old) is B  # a card from before the factor was kept: as before
    assert near(PW.coupled_inputs(ri(d), [LEO], alt(d, 2))[0]['Leo']['terms'][0]['coef'], PW.coupled_inputs(ri(B), [LEO], alt(B, 2))[0]['Leo']['terms'][0]['coef'], 1)  # its dollar amount is untouched
# an option off the factor on such an item keeps its dollar amount as well
d = mk(dict(path='adjustments[0].value', value=1.0)); on = MR.booked_of(ri(d)['adjustments'][0], 'value'); alt(d, 0)['patch'][0].update(struck_value=on / 2, struck_on=on, growth=dict(not_carried='x')); ri(d)['drivers'][0]['years'][2] = 140.0
MR.follow_alts(d, S_, SPEC); assert G.sync(d, U, S_, SPEC); p = alt(d, 0)['patch'][0]; assert near(p['struck_value'] / p['struck_on'], 0.5, 4)
# two picks on one figure: a card posted before the first is refused, the other judgment's option has to be typed again, a sibling stands
for up in ([], [UP]):
    d = mk(up + [dict(path='adjustments[0].value', value=1.0)], dict(path='adjustments[0].value', value=1.0), dict(path='adjustments[1].value', value=9.0), dict(path='adjustments[1].value', value=5.0)); on = MR.booked_of(ri(d)['adjustments'][0], 'value')
    d['judgment_alternatives'][0]['alternatives'].append(dict(aid='a2', patch=[dict(path='adjustments[0].value', value=1.0)])); al = [*d['judgment_alternatives'][0]['alternatives'], alt(d, 1)]
    for a, pre in zip(al, (1800.0, 1000.0, 4000.0)): a['patch'][-1].update(struck_value=round(pre * F0, 1), struck_on=on, growth=dict(pre=pre))
    MR.follow_alts(d, S_, SPEC); posts = [snap(d, i)[0] for i in range(4)]; B, sp = booked(d, posts[0]); SPEC['coupled'][S_] = sp
    assert near(sp[0]['terms'][0]['coef'], 90.0, 1) and near(PW.coupled_inputs(ri(B), sp, B['judgment_alternatives'][0]['alternatives'][1])[0]['Leo']['terms'][0]['coef'], 50.0, 1)
    assert 'i0' in alt(B, 1)['rebuild'] and not any('rebuild' in alt(B, i) for i in (0, 2, 3))
    assert DP.overtaken(DP.at_post(B, U, S_, posts[1]), B, S_, posts[1], 'x') == ['Leo'] and not DP.overtaken(DP.at_post(B, U, S_, posts[2]), B, S_, posts[2], 'x')
    post, P = snap(B, 1); assert post is None and 'type it again' in str(P)  # no new card goes out on it either
    import judgment_check as JC, scoped_finish as SF
    wf, SF.would_fail = SF.would_fail, lambda *a: None; c = dict(item='i1', question='q', status='open', options=[dict(label='x', alt='a1', research_target=9.0, fv_effect_pct=1.0)]); assert any('type it again' in x for x in JC._unbookable(U, S_, B, c)); SF.would_fail = wf
    JC.link_cards(dict(B, judgment_calls_for_kilian=[c]), {}, 1.0, 1.0, 'h', 'u'); assert 'research_target' not in c['options'][0]
    SPEC['coupled'][S_] = [LEO]
B, _ = booked(d, posts[2]); assert DP.overtaken(B, B, S_, posts[3], 'x') == ['adjustments[1].value'] and 'rebuild' in alt(B, 3)  # a plain figure two cards type
# the same on one year of a series (typed as [2:3] and as [2]) and on a whole list against one entry; other years and an amount on top are free
yr = lambda p, **o: dict(path=f'drivers[id=np].years{p}', **o)
d = mk(yr('[2:3]', value=[155.0]), yr('[2]', value=160.0), yr('[3]', value=170.0), yr('[2]', add=4.0), dict(path='adjustments[1].value', value=3.0)); posts = [snap(d, i)[0] for i in range(5)]
B, _ = booked(d, posts[0]); assert [('rebuild' in alt(B, i)) for i in range(5)] == [False, True, False, False, False]
assert [bool(DP.overtaken(DP.at_post(B, U, S_, p), B, S_, p, 'x')) for p in posts[1:]] == [True, False, False, False]
assert PW.meets(PW.writes(ri(d), 'adjustments'), PW.writes(ri(d), 'adjustments[name=Cash].value')) and not PW.meets(PW.writes(ri(d), 'adjustments[0].value'), PW.writes(ri(d), 'adjustments[name=Cash].value'))
# a series that copies the figure another pick changed is carried, one that changed it itself is refused; a pick that only restates a figure outdates nothing
import alt_base
d = mk(yr('[2]', value=160.0), yr('[1:5]', value=[120.0, 150.0, 180.0, 190.0]), yr('[1:5]', value=[120.0, 155.0, 165.0, 170.0]), yr('[1]', value=121.0)); alt_base.follow(d, U, S_); posts = [snap(d, i)[0] for i in range(4)]
B, _ = booked(d, posts[0]); at = DP.at_post(B, U, S_, posts[1]); assert [('rebuild' in alt(B, i)) for i in range(4)] == [False, False, True, False]; assert not DP.overtaken(at, B, S_, posts[1], 'x') and DP.overtaken(at, B, S_, posts[2], 'x')
C, _ = booked(B, posts[1], [(posts[0], 'x', '2026-01-01T12:00:00Z')]); assert ri(C)['drivers'][0]['years'] == [100.0, 120.0, 160.0, 180.0, 190.0]
B, _ = booked(d, posts[1]); assert 'rebuild' not in alt(B, 3)  # year 1 was copied, not changed
# 7. the name's own self-funded share goes to the shared file: a path, one number, a round not live yet, nothing to do
T = tempfile.mkdtemp(); SD.SHARED = T; F = os.path.join(T, 'dc_mor.json'); q = ['Q1 FY2027', 'Q2 FY2027']
def share(v, U_, live, **o):
    json.dump(dict(id='dc_mor', names=[S_], name_overrides={S_: dict(dict(self_funded=0.4, self_funded_source='s'), **o)}), open(F, 'w'), indent=1); SD.current_round = lambda s, D=None: live
    r = SD.book_self_funded(U_, S_, dict(model=dict(reconciled_inputs=dict(quarters=dict(labels=q), drivers=[dict(id='hs_self_funded', quarters=v)]))), 'his pick'); return r, json.load(open(F))['name_overrides'][S_]
r, o = share([0.4, 0.4], U, U); assert r is None and o['self_funded'] == 0.4
r, o = share([0.5, 0.3], U, U); assert r and o['self_funded'] == {'Q1 FY2027': 0.5, 'Q2 FY2027': 0.3, 'default': 0.3} and 'his pick' in o['self_funded_source'] and o['self_funded_source'].endswith('PREVIOUS: s')
r, o = share([0.6, 0.6], U, '2026-11-01'); assert o['self_funded'] == 0.4 and o['self_funded_pending'] == 0.6 and o['self_funded_source'] == 's'
print('test_pick_write: all passed')
