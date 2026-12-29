"""option_read.py: no option gets a target, a card or a booking until an independent reader holds it (RULES 51 i, 49). Run: python3 test_option_read.py"""
import copy, json, os, re, sys, tempfile
os.environ.setdefault('PYTHONDONTWRITEBYTECODE', '1'); os.environ['NO_PAGE_FETCH'] = '1'   # made-up links
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import option_read as O, judgment_check as JC, decision_proof as DP, pick_check as PC
ok = 0


def check(c, what):
    global ok
    if not c: sys.exit(f'FAIL: {what}')
    ok += 1


Q = 'drivers[id=x].quarters[1:3]'; HIT = 'pick-recheck-failed|driver x|abc'
def S():
    alt = lambda i, v, b: dict(aid=i, build=b, source='src 1', patch=[dict(path=Q, value=v)])
    return dict(sources=[dict(title='10-Q', url='https://www.sec.gov/a')], model=dict(reconciled_inputs=dict(quarters=dict(labels=['Q1', 'Q2', 'Q3'], actual=1),
        drivers=[dict(id='x', unit='$M', quarters=[1, 2, 3])], guidance_check=[dict(metric='revenue', fy='Q2', guide_low=1, guide_high=2, consensus=5)])),
        judgment_alternatives=[dict(item='x', alternatives=[alt('a1', [2, 3], 'keeps its pace'), alt('a2', [9, 9], 'breakeven at once'), alt('a3', [8, 8], 'breakeven later')])],
        judgment_calls_for_kilian=[dict(item='x', question='q?', status='open', options=[dict(label=l, alt=a) for l, a in (('Pace', 'a1'), ('Now', 'a2'), ('Later', 'a3'))])])


ev = [dict(what='w', source='10-Q https://www.sec.gov/a')]
USE = [dict(figure='x', needs='3', model='3', inputs=['driver x'], gap='none')]
ans = lambda k, v, **o: {**dict(option=k, needs='n', against=ev, steps=[], others=[], together=dict(agrees=True, why='w'), tied_wrong=[], uses=USE, doubts=[], view='good', view_why='w', ruled_out=[dict(claim='it was never signed', source='8-K')] if v == 'fails' else [], verdict=v, why=f'{v} because'), 'for': ev, **o}
def B(d, hit=True, ids=('a1', 'a2', 'a3')):
    A = {a['aid']: a for a in O._alts(d['judgment_alternatives'][0])}
    return dict(options={f'x / {i}': O.key(d, A[i]) for i in ids}, statements={HIT: dict(item='x', words='by the end', source='call')} if hit else {})
def A(v=('holds', 'fails', 'fails'), missing=(), ruling='stands', path='', weighed=ev, ids=('a1', 'a2', 'a3')):
    return dict(booked=dict(x=dict(view='good', why='b')), gap=dict(x=dict(cause='c', open=True, why='w')), next=dict(x=dict(build='n', none='')), options=[ans(f'x / {i}', k) for i, k in zip(ids, v)], missing=dict(x=list(missing)), model_wrong=dict(x=[]), statements=[dict(id=HIT, ruling=ruling, path=path, why='y', weighed=weighed)])
MISS = [dict(build='slower', cause='orders', source='s')]
def read(d=None, **k):
    d = d or S(); L, E = O.put(d, A(**k), B(d), 'now'); check(not E, E); return d, d['judgment_alternatives'][0]


# recorded: the failed ones leave the alternatives with the reader's reason and no target; the one that holds stays
d, it = read()
check([a['aid'] for a in it['alternatives']] == ['a1'] and [a['rejected'] for a in it['rejected_alternatives']] == ['fails because'] * 2, it)
check(O.problems(d, it, it['alternatives'][0]) == [] and 'cannot be true' in O.problems(d, it, it['rejected_alternatives'][0])[0], 'card')
check('no independent reader' in O.problems(S(), {}, S()['judgment_alternatives'][0]['alternatives'][0])[0], 'unread')
# a small fix since the reading leaves it, one of half a per cent or more does not, and small ones are measured from what was read (Kilian 2026-12-29, the narrow fix exemption)
def fixed(eff, *vals):
    d = S(); d.update(symbol='T', as_of='2026-12-01'); d['model']['reconciled_inputs'].update(years=[1]); d['model']['reconciled_inputs']['drivers'].append(dict(id='y', unit='$M', quarters=[1, 5, 5])); a = A()
    a['options'][0]['uses'] = [dict(USE[0], inputs=['driver y'])]; O.put(d, a, B(d), 'now'); it = d['judgment_alternatives'][0]; seen = []
    import step_check as SC; was = SC._valuer; SC._valuer = lambda U, s, S1: lambda T: seen.append([x['quarters'] for x in T['model']['reconciled_inputs']['drivers']]) or eff; O._NEAR.clear()
    try:
        for v in vals: d['model']['reconciled_inputs']['drivers'][1]['quarters'] = [1, v, v]; st = O.state(d, it['alternatives'][0])
        return st, seen
    finally: SC._valuer = was; O._NEAR.clear()
check(fixed(0.2, 5.1) == ('holds', [[[1, 2, 3], [1, 5, 5]]]), fixed(0.2, 5.1)); check(fixed(0.5, 5.1)[0] == 'changed' and fixed(None, 5.1)[0] == 'changed', 'a change that counts'); check(fixed(0.2, 5.1, 5.2)[1][-1] == [[1, 2, 3], [1, 5, 5]], 'from what was read')
check(O._pair([1, 2, 3], [1, 2, 4], ['Q1', 'Q2', 'Q3'], 1, True).endswith('Q3: 3 to 4') and 'this option Q2: 2, Q3: 4' in O._pair([1, 2, 3], [1, 2, 4], ['Q1', 'Q2', 'Q3'], 1), 'a brief writes only what an option changes')
# a cut its source doesn't carry fails the option whatever the reader's verdict; one that moves the target less than his 0.5% does not (Kilian 2026-12-24)
import step_check as SC
STEP = dict(input='driver x', what='half', direction='lower', source='src 1', words='signed in full', same_thing=True, same_way=False, size_ok=False, without=[4, 6], why='the contract is whole')
for effect, v in ((3.0, 'fails'), (None, 'fails'), (0.4, 'holds')):
    d = S(); a = A(); a['options'][0]['steps'] = [copy.deepcopy(STEP)]; was = SC.sizer; SC.sizer = lambda D, s, S1: lambda k, new: effect if (k, new) == ('driver x', [4, 6]) else 1 / 0
    try: L, E = O.put(d, a, B(d), 'now', ('2026-12-01', 'T'))
    finally: SC.sizer = was
    x = next(x for x in O._alts(d['judgment_alternatives'][0]) if x['aid'] == 'a1'); check(not E and O.state(d, x) == v and (v == 'holds' or 'signed' in str(x['reading']['steps']) and 'half' in x['rejected']), (effect, E, x))
d = S(); a = A(); a['options'][0]['together'] = dict(agrees=False, input='driver x', without=[4, 6], why='the pause is taken off twice'); was = SC.sizer; SC.sizer = lambda D, s, S1: lambda k, new: 2.0
try: O.put(d, a, B(d), 'now', ('2026-12-01', 'T'))
finally: SC.sizer = was
check('taken off twice' in str(d['judgment_alternatives'][0]['rejected_alternatives']), 'an option that stacks on what the model holds fails')
d = S(); a = A(); a['options'][0]['steps'] = [dict(STEP, size_ok='no')]; check('no steps (' in str(O.put(d, a, B(d), 'now')[1]), 'a step without its answers')
# answers that are not whole are refused and write nothing
for what, f in (('not answered', lambda a: a['options'].pop()), ('no against', lambda a: a['options'][0].update(against=[])), ('no against', lambda a: a['options'][0].update(against=[dict(what='w', source='')])),
                ('tied_wrong (', lambda a: a['options'][0].update(tied_wrong=['driver y'])), ('no verdict', lambda a: a['options'][0].update(verdict='maybe')), ('missing: say', lambda a: a.update(missing={})), ('needs build, cause', lambda a: a.update(missing=dict(x=[dict(build='b')]))),
                ('no SEC filing', lambda a: a['statements'][0].update(weighed=[dict(what='w', source='a blog')])), ('ruling, why', lambda a: a['statements'][0].update(ruling='')),
                ('"moves" but', lambda a: a['statements'][0].update(ruling='moves')), ('not an option', lambda a: a['options'].append(ans('x / zz', 'holds')))):
    d = S(); a = A(); f(a); L, E = O.put(d, a, B(d), 'now'); check(any(what in e for e in E) and d == S(), (what, E))
d = S(); b = B(d); d['judgment_alternatives'][0]['alternatives'][0]['build'] += ' and more'; check('changed since the brief' in O.put(d, A(), b, 'now')[1][0], 'changed after the brief')
d = S(); b = A(); b['options'][0]['option'] = 'a1'; check(not O.put(d, b, B(d), 'now')[1], 'a short id that can only be one option')
for what, f in (('uses (', lambda o: o.update(uses=[])), ('uses (', lambda o: o.update(uses=[dict(USE[0], gap='')])), ('uses (', lambda o: o.update(uses=[dict(USE[0], inputs=[])])), ('uses (', lambda o: o.update(uses=[dict(USE[0], inputs=['driver nope'])])), ('doubts', lambda o: o.pop('doubts')),
                ('tied_wrong (', lambda o: o.update(tied_wrong=[dict(input='driver x', why='w')])), ('ruled_out', lambda o: o.update(verdict='fails'))):
    d = S(); a = A(); f(a['options'][0]); L, E = O.put(d, a, B(d), 'now'); check(any(what in e for e in E) and d == S(), (what, E))
d = S(); a = A(); a.pop('model_wrong'); check('model_wrong' in O.put(d, a, B(d), 'now')[1][0], 'model_wrong not said')
d = S(); a = A(); a['model_wrong']['x'] = [dict(input='driver y', why='under the guide', source='8-K')]; L, E = O.put(d, a, B(d), 'now'); check(not E and len(d['judgment_alternatives'][0]['alternatives']) == 1 and any('whichever option' in l for l in L), 'a fault of the model refuses no option')
# a tied input that would be wrong fails the option
d = S(); d['model']['reconciled_inputs']['drivers'].append(dict(id='y', quarters=[1, 1, 1])); a = A(); a['options'][0]['tied_wrong'] = [dict(input='driver y', needs='9', why='w')]; O.put(d, a, B(d), 'now'); check(not d['judgment_alternatives'][0]['alternatives'], 'tied')


d = S(); a = A(); a['options'][1]['ruled_out'] = [dict(what='never signed', source='8-K')]; check(not O.put(d, a, B(d), 'now')[1] and d['judgment_alternatives'][0]['rejected_alternatives'][0]['reading']['ruled_out'][0]['claim'] == 'never signed', 'the field name of the evidence lists')
# an input the option moves itself is left behind only in quarters it does not set; what it sets is judged under ruled_out or doubts, never by a flag
def own(v='holds', new=[4], path='drivers[id=x].quarters[2:3]', **t):
    d = S(); d['model']['reconciled_inputs']['quarters']['labels'] = ['Q1 FY2026', 'Q2 FY2026', 'Q3 FY2026']; a = A(); a['options'][0].update(verdict=v, ruled_out=[], tied_wrong=[dict(dict(input='driver x', needs='3 in Q3 FY26', why='w'), **t)])
    d['judgment_alternatives'][0]['alternatives'][0]['patch'][0].update(path=path, value=new); L, E = O.put(d, a, B(d), 'now'); return E[0] if E else next(x for x in O._alts(d['judgment_alternatives'][0]) if x['aid'] == 'a1')['reading']
check('sets itself' in own() and 'in Q3 FY26' in own(quarters=['Q3 FY2026']) and 'sets itself' in own(quarters=['Q2 FY26', 'Q3 FY26']) and 'sets itself' in own(quarters=['later']), own())
r = own(quarters=['Q2 FY26']); check(r['verdict'] == own(quarters=['Q2 FY2026'])['verdict'] == 'fails' and 'is left alone in Q2 FY26' in r['why'], ('a quarter it leaves as the model has it', r))
for v, u in (('holds', dict(tied_wrong=[], uses=[dict(USE[0], inputs=['driver x'])])), ('fails', dict(tied_wrong=[dict(input='driver x', needs='3 in Q2', why='w', quarters=['Q2'])]))):  # an option that types the last quarter rests on the one before it
    d = S(); a = d['judgment_alternatives'][0]['alternatives'][0]; a['patch'][0].update(path='drivers[id=x].quarters[2:3]', value=[4]); P = A(); P['options'][0].update(u); b = dict(B(d), held=O._held(d, {}, ['driver x'])); L, E = O.put(d, P, b, 'n'); check(not E and O.state(d, a) == v, (v, E))
    q = d['model']['reconciled_inputs']['drivers'][0]['quarters']; q[2] = 4; check(O.state(d, a) == v, 'its own quarter booked'); q[1] = 9; check(O.state(d, a) == 'changed', ('a quarter it leaves to the model moved', v))
    d = S(); d['judgment_alternatives'][0]['alternatives'][0]['patch'][0].update(path='drivers[id=x].quarters[2:3]', value=[4]); d['model']['reconciled_inputs']['drivers'][0]['quarters'][1] = 9; b['options'] = B(d)['options']; check('it has moved' in O.put(d, P, b, 'n')[0][0], 'moved while the reader was out')
for w, u in (('drivers[id=x].quarters[2:3]', dict(scale=1.1)), ('drivers[id=x].quarters[2]', dict(add=1)), ('drivers[id=x].quarters[-1]', dict(value=9))):  # the same for a scaled, added or single quarter
    d = S(); a = d['judgment_alternatives'][0]['alternatives'][0]; a['patch'] = [dict(path=w, **u)]; h = O._held(d, a, ['driver x']); check(h == {'driver x': [1, 2, None]}, (w, h))
check(O._held(S(), dict(patch=[dict(path='drivers[id=x].quarters', scale=2)]), ['driver x']) in ({}, {'driver x': [None] * 3}), 'all of it')
check('sets itself' in own(new=[3]) and 'in Q3 FY26' in own(new=[3], quarters=['Q3 FY26']), 'booked already: still its own figure')
# what makes a reading stale, for one that holds and one that fails; what does not
def moved(f):
    d, it = read(); f(d['model']['reconciled_inputs'], it); return [O.state(d, a) for a in it['alternatives'] + it['rejected_alternatives']]
check(moved(lambda R, i: None) == ['holds', 'fails', 'fails'], 'stands')
check(moved(lambda R, i: R['quarters'].update(actual=2)) == ['changed'] * 3, 'a new print')
check(moved(lambda R, i: R['guidance_check'][0].update(guide_low=1.5)) == ['changed'] * 3, 'a new guide')
check(moved(lambda R, i: R['guidance_check'][0].update(consensus=9)) == ['holds', 'fails', 'fails'], 'consensus moves daily')
check(moved(lambda R, i: i['alternatives'][0]['patch'][0].update(value=[5, 5]))[0] == 'changed', 'other figures')
check(moved(lambda R, i: i['alternatives'][0].update(build='z'))[0] == 'changed', 'other build')
d = S(); a = d['judgment_alternatives'][0]['alternatives'][0]; a['patch'][0].update(value=20); k = O.key(d, a); a['patch'][0].update(value=21, struck_value=20); check(O.key(d, a) == k, 'its first nightly re-mark'); a['patch'][0]['value'] = 22; check(O.key(d, a) == k, 'the next one'); a['patch'][0].update(struck_value=20.4, growth=dict(pre=20)); check(O.key(d, a) == k, 'the growth factor')
d, it = read(); it['alternatives'].append(dict(build='new', patch=[])); JC._aids(it); check(it['alternatives'][1]['aid'] == 'a4', 'a rejected id is never given again')
# a booked figure that moves takes an option's copied quarter with it: the same option, still read. A typed quarter rescaled with it, or edited, is another
import alt_base
def two(v, new):
    d = S(); a = d['judgment_alternatives'][0]['alternatives'][0]; a['patch'][0]['value'] = v; alt_base.follow(d); O.put(d, A(), B(d), 'now'); d['model']['reconciled_inputs']['drivers'][0]['quarters'] = new
    alt_base.follow(d); return d, a
d, a = two([2, 7], [1, 2.5, 3]); check(a['patch'][0]['value'] == [2.5, 7] and O.state(d, a) == 'holds', ('a copy follows', a))
a['patch'][0]['value'][1] = 8; check(O.state(d, a) == 'changed', 'edited')
d, a = two([2, 7], [1, 2, 6]); check(a['patch'][0]['value'][1] == 14 and O.state(d, a) == 'changed', ('a typed one rescaled', a))
# two readings on the same facts that differ: neither hides nor books the option until the named fact is tested
def S2():
    d = S(); d['model']['reconciled_inputs']['drivers'] += [dict(id='y', unit='$M', quarters=[1, 5, 6]), dict(id='z', unit='$M', quarters=[1, 1, 1])]; d['model']['reconciled_inputs']['shares'] = dict(diluted_now=10); return d
def twice(v1, v2, between=lambda d, a: None, claim='it was never signed'):
    d = S2(); out = []
    for n, v in enumerate((v1, v2)):
        a = O._alts(d['judgment_alternatives'][0]); a = next(x for x in a if x['aid'] == 'a1')
        if n: between(d, a)
        P = A(v=(v, 'fails', 'fails')); P['options'][0]['uses'] = [dict(figure='y less shares', needs='9', model='5', inputs=['driver y', 'shares diluted_now'], gap='it does not matter: w')]
        if v == 'fails': P['options'][0]['ruled_out'] = [dict(claim=claim, source='8-K')]
        L, E = O.put(d, P, B(d), f'2026-12-2{n}T00:00Z'); check(not E, E)
    return d, d['judgment_alternatives'][0], next(x for x in O._alts(d['judgment_alternatives'][0]) if x['aid'] == 'a1')
R_ = lambda d: d['model']['reconciled_inputs']
for v in (('holds', 'fails'), ('fails', 'holds')):  # a later build's reader decides: no third agent settles it
    d, it, a = twice(*v); check(O.state(d, a) == v[1] and (a in it['alternatives']) == (v[1] == 'holds') and ('rejected' in a) == (v[1] == 'fails'), v)
check(O.state(*[twice('holds', 'holds')[i] for i in (0, 2)]) == 'holds', 'agreed')
d, it, a = twice('holds', 'holds'); R_(d)['drivers'][1]['quarters'] = [1, 9, 9]; check(O.state(d, a) == 'changed', 'an input it rests on moved: read again')
# an input it rests on moved between the brief and the answer: recorded, and said; no second brief
d = S2(); b = dict(B(d), held=O._held(d, {}, ['driver y', 'driver z'])); P = A(); P['options'][0]['uses'] = [dict(USE[0], inputs=['driver y'])]
R_(d)['drivers'][2]['quarters'] = [1, 2, 2]; check(not O.put(copy.deepcopy(d), P, b, 'n')[1], 'one it does not rest on'); R_(d)['drivers'][1]['quarters'] = [1, 9, 9]; L, E = O.put(d, P, b, 'n'); check(not E and 'it has moved' in L[0], (L, E))
# what code re-marks every night, a multiple or an adjustment tied to one, is compared as it was typed
d = S2(); R_(d)['adjustments'] = [dict(name='stake', value=11.0, remark=dict(by='multiple_remark.py', booked_value=10.0, value=11.0))]; h = O._held(d, {}, ['adjustment stake']); R_(d)['adjustments'][0].update(value=12.0); R_(d)['adjustments'][0]['remark']['value'] = 12.0
check(h == {'adjustment stake': 10.0} == O._held(d, {}, ['adjustment stake']), h); R_(d)['adjustments'][0].update(value=20.0, remark=None); check(O._held(d, {}, ['adjustment stake']) != h, 'booked anew')
# what is read next
JC.minor_drivers = lambda s: set(); new = lambda d, old=(), **k: [a['aid'] for _, a in O.to_read('T', d, old, **k)]
sized = S(); [a.update(sized=dict(by='x')) for a in sized['judgment_alternatives'][0]['alternatives'][:2]]
check(new(S()) == ['a1', 'a2', 'a3'] and new(S(), [sized]) == ['a3'] and new(S(), [sized], cards=True) == ['a1', 'a2', 'a3'], 'new ones; a card asks for all of its own')
d, it = read(); check(new(d) == [] and new(d, names=('x',)) == ['a1', 'a2', 'a3'], 'read'); d['model']['reconciled_inputs']['quarters']['actual'] = 2
check(new(d) == ['a1', 'a2', 'a3'], 'a failed one is read again after a print')
O.saved = lambda D, s: [S()]; O.gated = lambda D, s: S(); check('read it again' in O.set_problems('D', 'T', d)[0][1], 'a rejection on an old reading')
O.put(d, A(v=('holds', 'holds', 'fails')), B(d), 'now'); check([a['aid'] for a in it['alternatives']] == ['a1', 'a2'] and 'rejected' not in it['alternatives'][1], 'one that now holds comes back')
r = copy.deepcopy(sized); r['judgment_alternatives'][0]['alternatives'][0]['build'] += ' ' + 'z' * 80; check(new(r, [sized]) == ['a1', 'a3'], 'rewritten under its old id')
r = copy.deepcopy(sized); r['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'] = [2, 4]; check(new(r, [sized]) == ['a1', 'a3'], 'other figures under its old id')
r = copy.deepcopy(sized); O.put(r, A(), B(r), 'now'); r['model']['reconciled_inputs']['quarters']['actual'] = 2; check(new(r, [sized, r]) == ['a1', 'a2', 'a3'], 'one that holds is read again after a print, sized before or not')
# a named option left out: no card, no booking; a later reading clears it
d, it = read(missing=MISS); check('names a good view' in O.problems(d, it, it['alternatives'][0])[0] and O.set_problems('D', 'T', d) == [], 'named, not booked')
d['model']['reconciled_inputs']['drivers'][0]['quarters'] = [9, 2, 3]; check('booked while' not in str(O.set_problems('D', 'T', d)), 'a reported quarter')
d['model']['reconciled_inputs']['drivers'][0]['quarters'] = [1, 2, 3.1]; check('booked while' in O.set_problems('D', 'T', d)[0][1], 'booked')
O.saved = lambda D, s: [copy.deepcopy(d)]; check('booked while' in O.set_problems('D', 'T', d)[0][1], 'a commit does not clear it'); O.saved = lambda D, s: [S()]
O.put(d, A(), B(d), 'now'); check('reader_missing' not in it and O.set_problems('D', 'T', d) == [], 'cleared')


O.gated = lambda D, s: None; it['reader_missing'] = MISS; check('booked while' in O.set_problems('D', 'T', d)[0][1], 'no reviewed copy anywhere: refused until nothing is missing'); O.gated = lambda D, s: S()
O.gated = lambda D, s: S()
# a row's description is no figure; a formula is
d, it = read(); d['model']['reconciled_inputs']['drivers'][0].update(derivation='old'); it['alternatives'][0]['patch'].append(dict(path='drivers[id=x].derivation', value='new')); check(O._applied(d, it, it['alternatives'][0]), 'booked, whatever its description says')
for path, want in (('drivers[id=x].quarter_derivation', 'holds'), ('drivers[id=x].derivation', 'holds'), ('drivers[id=x].formula', 'changed')):
    d, it = read(); a = it['alternatives'][0]; a['patch'].append(dict(path=path, value='new words')); check(O.state(d, a) == want and (want == 'changed' or O._typed(d, a)['driver x'] == {1, 2}), (path, O.state(d, a)))
# a big call is Kilian's, between good options (RULES 4, 51 i)
G_, W_ = dict(view='good', view_why='good because'), dict(view='weak', view_why='weak because')
def rated(*g, booked='good', eff=9.0, open=True, none='', **k):
    """x with one option per view, each moving the target by eff, on an open card; the booked figures judged."""
    d = S(); it = d['judgment_alternatives'][0]; it['alternatives'][0]['patch'][0]['value'] = [7, 7]; it['alternatives'][1]['patch'][0]['value'] = [8, 8]; ids = ('a1', 'a2')[:len(g)]
    it['alternatives'] = it['alternatives'][:len(g)]; c = d['judgment_calls_for_kilian'][0]; c['options'] = c['options'][:len(g)]; c.update(recommendation='Pace', **k)
    P = A(ids=ids, v=('holds',) * len(g)); [o.update(x) for o, x in zip(P['options'], g)]
    P.update(booked=dict(x=dict(view=booked, why='booked because')), gap=dict(x=dict(cause='costs', open=open, why='gap why')), next=dict(x=dict(build='wafers and cost', none=none, reopens='the 10-K in February' if none else '')))
    L, E = O.put(d, P, B(d, ids=ids), '2026-12-23T00:00Z'); check(not E, E)
    for a in it['alternatives']: a.update(research_target=109, fv_effect_pct=eff)
    return d, it, c
CP = lambda d, it, c: ' | '.join(O.choice_problems('D', 'T', d, it, c))
KEEP = dict(label='Keep', booked=True)
def on(d, it, c, rec='Pace'): c['options'].append(dict(KEEP)); c['recommendation'] = rec; return CP(d, it, c)
d, it, c = rated(G_, G_); check(CP(d, it, c) == '' and on(d, it, c) == '', 'two good ones')
d, it, c = rated(G_, G_, open=False); check('how they were built, not from an open question (costs: gap why)' in CP(d, it, c), 'the gap is a fault')
d, it, c = rated(G_, G_); it.pop('gap'); check('what makes the gap' in CP(d, it, c), 'nobody said'); 
d, it, c = rated(G_, G_); it['alternatives'].append(dict(it['alternatives'][0], aid='a7')); check(O.gap(d, it) is None and 'what makes the gap' in CP(d, it, c), 'said of other options')
for g in ((G_, W_), (W_, G_), (W_, W_)): d, it, c = rated(*g); check('no option: it is weak (weak because)' in CP(d, it, c) and 'weak because' in on(d, it, c), g)
d, it, c = rated(G_, G_, booked='weak'); check(on(d, it, c) == '' and 'finds weak (booked because)' in CP(d, it, dict(c, recommendation='Keep')), 'weak booked figures stay on offer beside two good ones, never as the recommendation')
d, it, c = rated(G_); check(on(d, it, c) == '' and on(d, it, c, 'Keep') == '', 'one good beside good booked figures')
for none, want in (('', 'a choice takes two good options, and this has 1: build one from this, then have it read: wafers and cost'), ('yields are not published', '')): d, it, c = rated(G_, booked='weak', none=none); w = on(d, it, c); check(want in w if want else w == '', (none, w))
for b in ('good', 'weak'): d, it, c = rated(W_, booked=b, none='nothing left'); check('no option: it is weak' in on(d, it, c), 'a weak one never goes alone')
d, it, c = rated(G_); c['options'][0]['label'] = 'Pace'; c['options'] += [dict(label='Pace of last year')]; check(O.recommended(dict(c, recommendation='Pace of last year, for its record')) == 'Pace of last year' and O.recommended(dict(c, recommendation='none')) is None, 'the longest label it starts with')
d, it, c = rated(G_); c['options'].append(dict(label='Now', alt='a5')); it['alternatives'].append(dict(aid='a5', build='now', patch=[dict(path='drivers[id=x].quarters[1:]', value=[2, 3])])); check('Now: no reader' not in CP(d, it, c) and O.paths(d, it, c)[1][0][0] == 'Now' and len(O.good(d, it)) == 1, 'the booked figures as an option of their own')
# a view ends with what it was given on: the option, the facts, the booked figures; an answer about the whole item too
for w, f in (('the option', lambda d, it: it['alternatives'][0].update(build='z')), ('a print', lambda d, it: R_(d)['quarters'].update(actual=2)), ('the booked figures', lambda d, it: R_(d)['drivers'][0].update(quarters=[1, 2, 9]))):
    d, it, c = rated(G_); x = it['alternatives'][0]; check(O.grade(d, x)['view'] == 'good' and O.booked_grade(d, it)['view'] == 'good' and O.more(d, it), 'as judged'); f(d, it); check(O.grade(d, x) is None and O.more(d, it) is None and (w == 'the option' or O.booked_grade(d, it) is None), w)
d, it, c = rated(G_); it['alternatives'][0]['reading'].pop('view'); check('no reader has said whether it is a good view' in CP(d, it, c) and [a['aid'] for _, a in O.to_read('T', d, [], cards=True)] == ['a1'] and O.to_read('T', d, []) == [], 'read before this was asked: a card asks for it')
# what is left to build
d, it, c = rated(W_); check(O.build_next('D', 'T', d, it).startswith('build one from this') and 'wafers' in O.build_next('D', 'T', d, it), 'more to build'); it['next']['none'] = 'no data'; check(O.build_next('D', 'T', d, it) == '', 'nothing further'); it['alternatives'][0]['build'] += ' z'; check('no reader has said' in O.build_next('D', 'T', d, it), 'said of another option')
# what he is told: which booked figures are weak; never a call still being built, what was tried, or that nothing more can be built (Kilian 2026-12-23)
for g, none in (((W_,), ''), ((W_,), 'no yields'), ((W_, G_), 'no yields')):
    d, it, c = rated(*g, booked='weak', none=none); check(O.told(d) == ['x: the booked figures are weak: booked because.'], (none, O.told(d)))
    d, it, c = rated(*g, none=none); check(O.told(d) == [], 'good booked figures: nothing')
d, it, c = rated(W_, G_, booked='weak', none='no yields'); it['alternatives'][1]['fv_effect_pct'] = 2.0; check(len(O.no_good(d, it)) == 1, 'one good one under 5% does not hide the big call')
d, it, c = rated(W_, G_); it['alternatives'][1]['fv_effect_pct'] = 2.0; check(O.no_good(d, it) == [], 'two good ones, the booked figures and one near them: no big call')
d, it, c = rated(W_, booked='weak'); it['alternatives'][0]['reading'].pop('view'); check(O.no_good(d, it) == [], 'one nobody judged is not called weak')
# a call that waits names what reopens it; it stands when the facts or the booked figures move, and only a new reading ends it
d, it, c = rated(W_, none='no yields'); w_ = O.waiting_brief(d); check(len(O.waiting(d)) == 1 and 'waits for the 10-K in February' in w_ and 'no yields' in w_ and 'wafers and cost' in w_, w_)
R_(d)['quarters'].update(actual=2); R_(d)['drivers'][0].update(quarters=[1, 2, 9]); check(O.more(d, it) is None and O.waiting_brief(d) == w_, 'a print does not drop what it waits for')
d, it, c = rated(W_); check(O.waiting(d) == [] and O.waiting_brief(d) == '' == O.waiting_brief(None), 'still to build: nothing waits')
d = S(); P = A(); P['options'][0]['view'] = 'weak'; P['booked']['x']['view'] = 'weak'; P['next'] = dict(x=dict(build='b', none='no data')); L, E = O.put(d, P, B(d), 'n'); check(any('what new evidence reopens it' in e for e in E), E); P['next']['x']['reopens'] = 'the 10-K'; check(not O.put(d, P, B(d), 'n')[1], 'with it the answer is whole')
# how the booked figures are built is shown for any input an option sets, not only a driver
d = S(); R_(d).update(horizon_multiples=[dict(metric='P/E', value=20, peer_basis='five peers at 20x')], adjustments=[dict(name='Lease', value=-3, note='from the 10-K')], inputs_detail=[dict(input='Exit P/E multiple', derivation='growth of 9%'), dict(input='Tax rate', derivation='filed 19%')], years=[dict(label='FY2027', tax_rate=.19)])
R_(d).setdefault('driver_build', {}).setdefault('quarters', {}).update(constants=dict(int_q=[1, 2]), constants_note=dict(int_q=dict(source='the notes due')))
it = d['judgment_alternatives'][0]; it['alternatives'] = [dict(aid='a1', build='b', patch=[dict(path=p, value=1) for p in ('horizon_multiples[0].value', 'adjustments[0].value', 'years[0].tax_rate', 'driver_build.quarters.constants.int_q[1:]', 'shares.annual_change')])]; b_ = dict(O._built(d, it))
check('five peers at 20x' in b_['P/E'] and 'growth of 9%' in b_['P/E'] and 'from the 10-K' in b_['Lease'] and b_['tax_rate FY2027'] == 'filed 19%' and 'the notes due' in b_['int_q'] and b_['annual_change'] == 'the model has no note on it', b_)
# an answer without it is not whole; a failed option needs none
for w, f in (('view (', lambda P: P['options'][0].pop('view')), ('view (', lambda P: P['options'][0].update(view='strong')), ('view (', lambda P: P['options'][0].update(view_why='')), ('booked: judge', lambda P: P.pop('booked')), ('booked: judge', lambda P: P['booked']['x'].update(why='')), ('gap: item', lambda P: P.pop('gap')), ('gap: item', lambda P: P['gap']['x'].update(open='yes')), ('next: item', lambda P: (P.pop('next'), P['options'][0].update(view='weak'))), ('next: item', lambda P: (P['next']['x'].update(none=None), P['booked']['x'].update(view='weak')))):
    d = S(); P = A(); P['options'][0]['view'] = 'good'; d['judgment_alternatives'][0]['alternatives'][0]['patch'][0]['value'] = [7, 7]; e_ = json.dumps(d); f(P); L, E = O.put(d, P, B(d), 'n'); check(any(w in e for e in E) and json.dumps(d) == e_, (w, E))
d = S(); P = A(); P['options'][1].pop('view'); check(not O.put(d, P, B(d), 'n')[1], 'a failed one')
# his picks on other inputs are given, the one on the item is not
d = S(); d['judgment_calls_for_kilian'] += [dict(item='costs', question='costs?', decided=dict(option='slow', by='Kilian')), dict(item='x', question='x?', decided=dict(option='fast', by='Kilian')), dict(item='z', question='z?', decided=dict(option='mine', by='the session'))]
g = O._given(d, 'x'); check('costs? He chose: slow' in g and 'fast' not in g and 'mine' not in g and O._given(S(), 'x') == '', g)
# a good view the reader names is listed, or answered from a page
d, it = read(missing=MISS); it.pop('booked_reading'); check(O.problems(d, it, it['alternatives'][0]) == [], 'named when only possible was asked: in nobody\'s way')
d, it = read(missing=MISS); a = it['alternatives'][0]; check(O.problems(d, it, a) and O.to_read('T', d, []) == [], 'named'); it['reader_missing'][0]['against'] = 'orders fell (10-Q)'; check(O.problems(d, it, a) and O.to_read('T', d, []) == [], 'words without a page close nothing, and nothing is read again')
O.put(d, A(missing=[dict(MISS[0], against='own')]), B(d), 'n'); check(len(it['reader_missing']) == 1 and 'against' not in it['reader_missing'][0] and O.problems(d, it, it['alternatives'][0]), 'named again: open again'); O.put(d, A(), B(d), 'n'); check('reader_missing' not in it, 'not named again: gone')
for g, w in ((None, 'suggested S1'), ({'S1': ''}, 'suggested S1'), ({'S1': 'missing'}, 'nothing is named'), ({'S1': 'x / a2'}, ''), ({'S1': 'less supported than a1'}, '')):
    d, it = read(missing=MISS); x = A(ids=('a1',), v=('holds',)); x.update(suggested=g) if g is not None else None
    L_, E = O.put(d, x, dict(B(d, ids=('a1',)), suggested={'S1': 'x'}), 'now'); check(w in ' '.join(E) if w else E == [] and any('S1' in l for l in L_), (g, E))
# the brief: the question, what is given, what was ruled out
import pick_write; was_ = pick_write.sized; pick_write.sized = lambda d, D, s, a: (lambda t: (JC.apply_patches(t['model']['reconciled_inputs'], copy.deepcopy(a['patch'])), (t, {}))[1])(copy.deepcopy(d))
with tempfile.TemporaryDirectory() as t:
    O.RUNS, was = t, O.RUNS; d = S(); d['judgment_calls_for_kilian'] += [dict(item='costs', question='costs?', decided=dict(option='slow', by='Kilian'))]; d['judgment_alternatives'][0]['reader_missing'] = [dict(MISS[0], against='orders fell'), dict(MISS[0], build='faster')]
    x = open(O.brief('D', 'T', d, old=[])).read(); b_ = list(json.load(open(f'{t}/D/T/gate/brief_options.json')).values())[0]; O.RUNS = was
    check('view_why' in x and 'He chose: slow' in x and 'Said against it: orders fell. Check that.' in x and 'Suggested S2' in x and '"faster"' in x and 'How the model builds x now: ' in x and b_['suggested'] == {'S1': 'x', 'S2': 'x'} and 'same_as' not in x and '{{' not in x, x[-3000:])
pick_write.sized = was_
# one reading of an item a build, then done (Kilian 2026-12-29: "i told you one round and done what is this")
with tempfile.TemporaryDirectory() as t:
    was, O.RUNS = O.RUNS, t; os.makedirs(f'{t}/D/T/gate'); bf = f'{t}/D/T/gate/brief_options.json'; o_since, o_page = SC.since, SC.on_page; SC.since = lambda D, s: '2026-12-29T01:00:00Z'; T2 = '2026-12-29T02:00Z'
    def one(**k):
        d = S(); L, E = O.put(d, A(**k), B(d), T2); check(not E, E); json.dump({'b': B(d)}, open(bf, 'w')); return d, d['judgment_alternatives'][0]
    d, it = one(v=('holds', 'holds', 'fails')); a, b = it['alternatives']; f = it['rejected_alternatives'][0]
    a['patch'][0]['value'] = [2, 5]; f['patch'][0]['value'] = [7, 7]; R_(d)['drivers'][0]['quarters'] = [1, 2, 9]; check(O.state(d, a) == 'changed', 'before')
    L = O.keep_read('D', 'T', d); check((O.state(d, a), O.state(d, b), O.state(d, f)) == ('holds', 'holds', 'fails') and O.grade(d, a)['view'] == O.grade(d, b)['view'] == 'good' and O.gap(d, it) and len(L) == 2 and 'moved after it was read' in L[0], L)
    check(O.keep_read('D', 'T', d) == [] and O.briefs('D', 'T', d, names=('x',)) == [] and O.problems(d, it, a) == [], 'said once, and asked by name it is still not read again')
    a['build'] = 'another way altogether'; it['alternatives'].append(dict(aid='a9', build='new', source='s', patch=[dict(path=Q, value=[3, 3])]))
    check(O.keep_read('D', 'T', d) == [] and O.state(d, a) == 'changed' and O.briefs('D', 'T', d) == [] and O.problems(d, it, a) and O.problems(d, it, it['alternatives'][-1]), 'rewritten or new: not read, and never on a card')
    SC.since = lambda D, s: '2026-12-29T03:00:00Z'; check(not O.read_here('D', 'T', d, it) and O.state(d, a) == 'changed', 'the next build has a round of its own'); SC.since = lambda D, s: '2026-12-29T01:00:00Z'
    d, it = one(missing=MISS); check(O.keep_read('D', 'T', d) == [] and O.problems(d, it, it['alternatives'][0]), 'named: open')
    it['alternatives'].append(dict(aid='a9', build='slower by two quarters', reader_view='Slower', source='s', patch=[dict(path=Q, value=[2, 2.5])])); L = O.keep_read('D', 'T', d); y = it['alternatives'][-1]
    check(O.state(d, y) == 'holds' and O.grade(d, y)['view'] == 'good' and O.problems(d, it, y) == [] and 'nobody read its figures' in L[0], (L, O.problems(d, it, y)))
    SC.since = lambda D, s: '2026-12-29T03:00:00Z'; check(O.keep_read('D', 'T', d) == [] and O.problems(d, it, y) == [], 'listed and read: a later save by another thread leaves it closed')  # NVDA 2026-12-29
    it['alternatives'].pop(); O.keep_read('D', 'T', d); check(O.problems(d, it, it['alternatives'][0]), 'no longer listed: open again'); SC.since = lambda D, s: '2026-12-29T01:00:00Z'
    for page, open_ in ((False, True), (True, False)):
        d, it = one(missing=MISS); it['reader_missing'][0].update(against='orders fell', against_source='10-Q https://www.sec.gov/a', against_words='orders declined'); SC.on_page = lambda *a: page; O.keep_read('D', 'T', d); check(bool(O.problems(d, it, it['alternatives'][0])) == open_, ('answered from a page', page))
    R_(d)['quarters']['actual'] = 2; check(not O.read_here('D', 'T', d, it), 'a print is a new build'); os.remove(bf); check(not O.read_here('D', 'T', *(lambda x: (x[0], x[1]))(read())), 'a reading brought along from an earlier round is not this one\'s')
    O.RUNS, SC.since, SC.on_page = was, o_since, o_page
# more options than one reader takes: one brief and one answer file a reader, an item never split
T_ = [(i_, dict(aid=k)) for i_, n_ in (({'item': 'p'}, 9), ({'item': 'q'}, 5), ({'item': 'r'}, 3), ({'item': 'z'}, 14)) for k in range(n_)]; G_ = O.parts(T_)
check([[i['item'] for i, _ in g] for g in G_] == [['z'] * 14, ['p'] * 9 + ['r'] * 3, ['q'] * 5] and O.parts([]) == [], [len(g) for g in G_])
with tempfile.TemporaryDirectory() as t:
    O.RUNS, was, PART_ = t, O.RUNS, O.PART; d = S(); import pick_write; sz = pick_write.sized; pick_write.sized = lambda *a: 1 / 0
    i2 = copy.deepcopy(d['judgment_alternatives'][0]); i2['item'] = 'second'; d['judgment_alternatives'].append(i2); C_, O.counted = O.counted, lambda: True; one = O.briefs('D', 'T', d, old=[]); O.PART = 1; two = O.briefs('D', 'T', d, old=[])
    X_ = [open(p).read() for p, _ in two]; J_ = json.load(open(f'{t}/D/T/gate/brief_options.json')); O.RUNS, O.PART, pick_write.sized = was, PART_, sz
    O.counted, O.RUNS, O.PART = lambda: False, t, 1; old_ = O.briefs('D', 'T', d, old=[]); O.counted, O.RUNS, O.PART = C_, was, PART_; check([f for _, f in old_] == ['option_read.json'], 'an older plugin: one reader')
    check(len(one) == 1 and [(os.path.basename(p), f) for p, f in two] == [('brief_options.md', 'option_read.json'), ('brief_options_2.md', 'option_read_2.json')], (one, two))
    ids = [re.search(r'"brief": "(\w+)"', x)[1] for x in X_]; check(X_[1].count('gate/option_read_2.json') == 2 and 'gate/option_read.json' not in X_[1] and 'Item second' in X_[1] and 'Item second' not in X_[0] and
          {k for i in ids for k in J_[i]['options']} == {f"{i['item']} / {a['aid']}" for i in d['judgment_alternatives'] for a in i['alternatives']}, ids)
# the last reviewed set has no such input: the move isn't measured, no crash
d, it = read(); g_ = S(); g_['model']['reconciled_inputs']['drivers'][0]['id'] = 'old'; O.gated = lambda D, s: g_; check(O._lacks(g_, d, it) and O._move('D', 'T', d, it) is None, 'one set only')
it['alternatives'][0]['patch'].append(dict(path='driver_build.constants.new_x', value=5)); check('driver_build.constants.new_x' in O._paths(it) and O._lacks(S(), d, it) == [], 'an input neither set holds is no part of the move'); O.gated = lambda D, s: S()


# closing a re-check hit as the only option left (RULES 49)
O._move = lambda D, s, d, it: MOVE
def why(f=None, move=-2.7, **k):
    global MOVE
    MOVE = move; d, it = read(**k); f and f(d, it); return O.closable('D', 'T', d, HIT, {HIT})[0]
R_ = lambda d: d['model']['reconciled_inputs']
check(why() == '' and why(move=5.0) == '', 'closes')
for what, w in (('more than 5', why(move=-5.1)), ('2 options', why(v=('holds', 'holds', 'fails'))), ('0 options', why(v=('fails',) * 3)), ('names a good view that is not listed', why(missing=MISS)), ('another path', why(ruling='moves', path='p', missing=MISS)),
                ('figures changed after', why(lambda d, it: R_(d)['quarters'].update(actual=2))), ('figures changed after', why(lambda d, it: R_(d)['drivers'][0].update(quarters=[1, 2, 4]))),
                ('no independent reader', why(lambda d, it: it.pop('hit_rulings'))), ('method choice', why(lambda d, it: it['alternatives'][0].update(method_change=True))),
                ('without a reading', why(lambda d, it: it['rejected_alternatives'][0].pop('reading'))), ('gone from the set', why(lambda d, it: it['rejected_alternatives'].pop())), ('not those of the option', why(lambda d, it: (it['alternatives'][0]['patch'][0].update(value=[7, 7]), it['alternatives'][0]['reading'].update(of=O.key(d, it['alternatives'][0]), facts=O._sha([O._figures(it['alternatives'][0]), O._known(d)]), patch=copy.deepcopy(it['alternatives'][0]['patch'])))))):
    check(what in w, (what, w))
MOVE = None; O.gated = lambda D, s: g_; check('is in only one of' in why(move=None), why(move=None)); O.gated = lambda D, s: None; check('no reviewed copy' in why(move=None), 'no copy'); O.gated = lambda D, s: S()
check('not an open' in O.closable('D', 'T', read()[0], HIT, set())[0], 'not a hit')
MOVE = -2.7; d, it = read(); it['hit_rulings'][HIT]['closed'] = dict(by='x'); check(O.closed('D', 'T', d) == {HIT} and HIT in PC._done('D', 'T', d), 'closed')
it['reader_missing'] = MISS; O.saved = lambda D, s: [copy.deepcopy(d)]; check(O.closed('D', 'T', d) == set(), 'a typed close is worked out again, saved or not')
it['alternatives'] = []; check(O.closed('D', 'T', d) == {HIT}, 'a saved close stands once the settled options are dropped'); O.saved = lambda D, s: [S()]; check(O.closed('D', 'T', d) == set(), 'an unsaved one does not')


# a card closed as "options failed", never as his decision
c = lambda d: d['judgment_calls_for_kilian'][0]
d, it = read(); check(O.withdrawn_problems(d, c(d), False) == '', 'closes'); check('answered this card' in O.withdrawn_problems(d, c(d), True), 'he tapped')
check('still a choice' in O.withdrawn_problems(*(lambda d: (d, c(d)))(read(v=('holds', 'holds', 'fails'))[0]), False), 'two left'); check('read and failed' in O.withdrawn_problems(S(), c(S()), False), 'unread')
d, it = read(); it['alternatives'][0].pop('reading'); check('has not been read' in O.withdrawn_problems(d, c(d), False), 'one left, unread')
d, it = read(); c(d).update(status=O.WITHDRAWN, withdrawn_utc='2026-12-22T20:00Z', withdrawn_options={o['label']: O._alts(it)[[a['aid'] for a in O._alts(it)].index(o['alt'])]['reading']['why'] for o in c(d)['options'] if next(a for a in O._alts(it) if a['aid'] == o['alt'])['reading']['verdict'] == 'fails'})
for a in O._alts(it): a['reading']['utc'] = '2026-12-22T19:00Z'
for v in ('fails', 'holds'):  # read again after the close, in other words or the other way: the closed card stands on the readings it was closed on
    e = copy.deepcopy(d); i = O._items(e)[0]
    for a in O._alts(i): a['read_before'] = [{k: a['reading'][k] for k in ('verdict', 'why', 'utc')}]; a['reading'].update(verdict=v, why='other words', utc='2026-12-22T21:00Z')
    check(O.withdrawn_problems(e, c(e), False) == '', ('read again after the close', v))
    c(e)['withdrawn_options'] = {k: 'made up' for k in c(e)['withdrawn_options']}; check('not the ones' in O.withdrawn_problems(e, c(e), False), 'reasons no reader gave')
d, it = read(); c(d)['decided_by'] = 'Kilian'; check('claim' in O.withdrawn_problems(d, c(d), False), 'a claim of his')
with tempfile.TemporaryDirectory() as t:
    O.RUNS = t; os.makedirs(f'{t}/D/T'); p = f'{t}/D/T/supervisor.json'; d, _ = read()
    for a in O._alts(d['judgment_alternatives'][0]): a['reading']['utc'] = '2026-12-22T00:00Z'
    open(p, 'w').write(json.dumps(d, indent=1)); DP.tapped = lambda *a: False
    O.withdraw('D', 'T', 0); d = json.load(open(p)); x = c(d); import alt_trim; alt_trim.trim(d)
    check([a['aid'] for a in d['judgment_alternatives'][0]['alternatives']] == ['a1'] and len(d['judgment_alternatives'][0]['rejected_alternatives']) == 2 and x['options'][0]['alt'] == 'a1', 'a sizing after it keeps the options and their readings')
    y = copy.deepcopy(d); y['judgment_calls_for_kilian'].append(dict(item='x', status='decided')); alt_trim.trim(y); check(y['judgment_alternatives'][0]['alternatives'] == [], 'his later answer settles it')
    for cards, keep in (([dict(item='x', status='decided', options=[dict(alt='old')])], True), ([dict(item='x', status='open', options=[dict(alt='a1')])], True), ([dict(item='x', status='decided', options=[dict(alt='a1')])], False)):
        for at in ('2026-12-01T00:00Z', '2026-12-31T00:00Z'):  # an item settled before: options read since then stay until he answers a card that lists them
            y, i = read(); i['settled'] = dict(utc='2026-12-22T00:00Z'); y['judgment_calls_for_kilian'] = copy.deepcopy(cards)
            for a in O._alts(i): a['reading']['utc'] = at
            alt_trim.trim(y); check(('rejected_alternatives' in i) == (keep and at > '2026-12-22'), (cards, at, list(i)))
    check(x['status'] == O.WITHDRAWN and x['withdrawn_options'] == dict(Now='fails because', Later='fails because') and JC.card_state(x) == 'withdrawn' and DP.kind_of(x) == 'close', x)
    E = dict(cards={}, taps={}, members=[]); check(DP.record_problems('D', 'T', d, [0], E, {}) == [], 'accepted without his word')
    x['withdrawn_options']['Now'] = 'Kilian said no'; check('not the ones the reader gave' in DP.record_problems('D', 'T', d, [0], E, {})[0][1], 'reasons by hand')
    x['withdrawn_options'].pop('Now'); check(DP.record_problems('D', 'T', d, [0], E, {}), 'one reason left out')
    DP._set_path = lambda D, s: p; DP._log_refusal = lambda *a, **k: None
    try: DP.book('D', 'T', 0, 'cmsg_x'); check(False, 'booked')
    except SystemExit as e: check('is closed' in str(e), e)
print(f'{ok} checks passed')
