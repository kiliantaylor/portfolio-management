"""Definition tests for decision_proof.py (Kilian 2026-12-21: a record that he decided is proven from the server's copy of his tap,
and the set books exactly what he tapped). Fixtures only: never the live server records, posts or sets."""
import copy, importlib, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['KILIAN_LOG'] = '/tmp/should-be-ignored.jsonl'; os.environ['THREAD_GUARD_LOG_DIR'] = '/tmp/should-be-ignored'
import decision_proof as DP
import judgment_check as JC

R = []
def ok(cond, name):
    R.append((bool(cond), name))
    if not cond: print('FAIL', name)

# the caller's environment never moves the sources
ok(DP.MSGS == '/tmp/thread-guard-log/kilian_messages.jsonl' and DP.CARDS == '/tmp/thread-guard-log/kilian_cards.jsonl', 'env overrides ignored')
ok('thread-guard/kilian_messages.jsonl' not in DP.POSTS, 'the shared session-written message copy is never a source')

T = tempfile.mkdtemp()
F = dict(msgs=os.path.join(T, 'm.jsonl'), cards=os.path.join(T, 'c.jsonl'), posts=os.path.join(T, 'p.jsonl'))
DP.set_sources(**F)
DP.REFUSALS = os.path.join(T, 'refusals.jsonl')
RUNS = os.path.join(T, 'runs')
SPEC = dict(target='Venture', kind='adjustment', fixed=5.0, terms=[dict(leg='Stores', coef=2.0), dict(leg='Other', coef=1.0)])
DP._spec_coupled = lambda sym: [copy.deepcopy(SPEC)]


def base_set():
    RI = dict(drivers=[dict(id='rev', years=[100.0, 110.0, 120.0])],
              segments=[dict(name='Stores', multiple=10.0), dict(name='Other', multiple=20.0)],
              adjustments=[dict(name='Venture add-back', value=45.0)])
    alts = [dict(item='rev path', alternatives=[dict(aid='A1', build='x1.10', patch=[dict(path='drivers[id=rev].years[1:3]', scale=1.1)]),
                                                 dict(aid='A2', build='x1.05', patch=[dict(path='drivers[id=rev].years[1:3]', scale=1.05)])]),
            dict(item='stores mult', alternatives=[dict(aid='S1', build='12x', patch=[dict(path='segments[name=Stores].multiple', value=12.0)])])]
    cards = [dict(question='Revenue path?', item='rev path', options=[dict(label='Keep', booked=True), dict(label='Higher x1.10', alt='A1'), dict(label='Mid x1.05', alt='A2')]),
             dict(question='Stores multiple?', item='stores mult', options=[dict(label='Keep 10x', booked=True), dict(label='Stores 12x', alt='S1')])]
    return dict(model=dict(reconciled_inputs=RI), judgment_alternatives=alts, judgment_calls_for_kilian=cards)


def save(d, D='2026-12-20'):
    p = os.path.join(RUNS, D, 'TST', 'supervisor.json'); os.makedirs(os.path.dirname(p), exist_ok=True); json.dump(d, open(p, 'w'))


def server(cards=(), taps=(), member='u1'):
    open(F['msgs'], 'w').write(json.dumps(dict(id='cmsg_M1', at='2026-12-20T10:00:00Z', body='No, keep it. Decide the rest yourself.', author_id=member)) + '\n')
    with open(F['cards'], 'w') as f:
        for r in cards: f.write(json.dumps(r) + '\n')
        for r in taps: f.write(json.dumps(r) + '\n')


def card_row(cid, d, n):
    q, labs, _ = DP.render(d, 'TST', d['judgment_calls_for_kilian'][n])
    return dict(kind='card', id=cid, question=q, labels=labs, at='2026-12-20T09:00:00Z', thread='t')


def tap(cid, i, at='2099-01-01T00:00:00Z', by='u1', tid=None):
    return dict(kind='tap', id=tid or f'tap_{cid}_{i}_{at}', decision_id=cid, option_index=i, chosen_by=by, at=at)


# ---- render
d = base_set()
q, labs, P = DP.render(d, 'TST', d['judgment_calls_for_kilian'][0])
ok(q == 'TST: Revenue path?' and labs == ['Keep', 'Higher x1.10', 'Mid x1.05'] and not P, 'render: question and labels, no figures')
d2 = base_set(); d2['judgment_calls_for_kilian'][0]['options'][1]['label'] = 'x' * 41
ok(any('bytes' in x for x in DP.render(d2, 'TST', d2['judgment_calls_for_kilian'][0])[2]), 'a label over 40 bytes is refused, never cut')
d2 = base_set(); d2['judgment_calls_for_kilian'][0]['options'].append(dict(label='Unbuilt'))
ok(any('no build' in x for x in DP.render(d2, 'TST', d2['judgment_calls_for_kilian'][0])[2]), 'an option with no build is refused')
d2 = base_set(); d2['judgment_alternatives'][1]['alternatives'].append(dict(aid='S2', patch=[dict(path='adjustments[name=Venture add-back].value', value=60.0)]))
d2['judgment_calls_for_kilian'][1]['options'].append(dict(label='Venture 60', alt='S2'))
ok(any('coupled item' in x for x in DP.render(d2, 'TST', d2['judgment_calls_for_kilian'][1])[2]), 'a coupled item patched without its own inputs is refused')

# ---- snapshot at post time, first row wins
save(base_set())
row = DP.record_post('TST: Revenue path?', ['Keep', 'Higher x1.10', 'Mid x1.05'], 'cmsg_C1', runs=RUNS)
ok(row and row['before']['drivers[id=rev].years'] == [100.0, 110.0, 120.0] and row['options']['Higher x1.10']['alt']['aid'] == 'A1', 'snapshot holds the build and what he saw')
ok(DP.record_post('TST: Revenue path?', ['Keep', 'Higher x1.10', 'Mid x1.05'], 'cmsg_C1', runs=RUNS) is None, 'a second snapshot row for a card is never written')
with open(F['posts'], 'a') as f: f.write(json.dumps(dict(row, options={})) + '\n')
ok(DP.posts()['cmsg_C1']['options'], 'a later planted row for the same card is ignored')
ok(DP.record_post('TST: Something else?', ['Yes', 'No'], 'cmsg_X', runs=RUNS) is None, 'a card that renders no set card gets no snapshot')
row2 = DP.record_post('TST: Stores multiple?', ['Keep 10x', 'Stores 12x'], 'cmsg_C2', runs=RUNS)

# ---- pick_proof
d = base_set(); c0 = d['judgment_calls_for_kilian'][0]
server()
try: DP.pick_proof(d, 'TST', c0, 'Higher x1.10', 'cmsg_C1'); ok(False, 'no server copy refused')
except DP.Unproven as e: ok('read the card' in str(e), 'no server copy of the card: refused with the read fix')
server([card_row('cmsg_C1', d, 0)], [tap('cmsg_C1', 1)])
pr = DP.pick_proof(d, 'TST', c0, 'Higher x1.10', 'cmsg_C1'); ok(pr['label'] == 'Higher x1.10', 'his tap on the rendered card proves the pick')
for chose, why in (('Mid x1.05', 'he tapped'), ):
    try: DP.pick_proof(d, 'TST', c0, chose, 'cmsg_C1'); ok(False, 'other label')
    except DP.Unproven as e: ok(why in str(e), 'a record whose pick is not the tapped label is refused')
server([card_row('cmsg_C1', d, 0)], [tap('cmsg_C1', 1, by='agent_session')])
try: DP.pick_proof(d, 'TST', c0, 'Higher x1.10', 'cmsg_C1'); ok(False, 'non-member')
except DP.Unproven: ok(True, 'a tap by anyone but the member who writes his messages does not count')
server([card_row('cmsg_C1', d, 0)], [tap('cmsg_C1', 1, at='2000-01-01T00:00:00Z')])
try: DP.pick_proof(d, 'TST', c0, 'Higher x1.10', 'cmsg_C1'); ok(False, 'late snapshot')
except DP.Unproven as e: ok('after his tap' in str(e), 'a snapshot taken after his tap is not what he saw')
server([card_row('cmsg_C1', d, 0)], [tap('cmsg_C1', 1)])
d3 = base_set(); d3['judgment_calls_for_kilian'][0]['options'][2]['label'] = 'Mid x1.06'
try: DP.pick_proof(d3, 'TST', d3['judgment_calls_for_kilian'][0], 'Higher x1.10', 'cmsg_C1'); ok(False, 'relabelled')
except DP.Unproven as e: ok('no longer renders' in str(e), 'a card relabelled after he tapped is re-asked')
yesno = dict(kind='card', id='cmsg_YN', question='TST: Ship it?', labels=['Yes', 'No'], at='x')
server([card_row('cmsg_C1', d, 0), yesno], [tap('cmsg_YN', 0)])
try: DP.pick_proof(d, 'TST', c0, 'Keep', 'cmsg_YN'); ok(False, 'yes card')
except DP.Unproven: ok(True, 'a tap on another card (a Yes/No card) cannot stand in')
server([card_row('cmsg_C1', d, 0)], [tap('cmsg_C1', 2, at='2099-01-01T00:00:00Z'), tap('cmsg_C1', 1, at='2099-01-02T00:00:00Z')])
ok(DP.pick_proof(d, 'TST', c0, 'Higher x1.10', 'cmsg_C1')['label'] == 'Higher x1.10', 'a re-tapped card uses his latest tap')

# ---- replay and the set
server([card_row('cmsg_C1', d, 0), card_row('cmsg_C2', d, 1)], [tap('cmsg_C1', 1)])
post = DP.posts()['cmsg_C1']
state, der, P = DP.replay(d, 'TST', [(post, 'Higher x1.10', '2099')])
booked = base_set(); JC._apply(booked['model']['reconciled_inputs'], dict(path='drivers[id=rev].years[1:3]', scale=1.1))
ok(not P and not DP.set_problems(booked, 'TST', state, der), 'a x1.10 pick booked as tapped passes')
wrong = base_set(); JC._apply(wrong['model']['reconciled_inputs'], dict(path='drivers[id=rev].years[1:3]', scale=1.05))
ok(DP.set_problems(wrong, 'TST', state, der), 'x1.05 booked after a x1.10 tap is refused')
state_k, der_k, _ = DP.replay(d, 'TST', [(post, 'Keep', '2099')])
ok(not DP.set_problems(base_set(), 'TST', state_k, der_k) and DP.set_problems(wrong, 'TST', state_k, der_k), 'KEEP: untouched passes, an edited series is refused')
# a second card on the same driver posted together: picks compose in the order of his taps
post_b = dict(post, card='cmsg_C1b')
state2, _, P2 = DP.replay(d, 'TST', [(post, 'Higher x1.10', '2099-01-01'), (post_b, 'Mid x1.05', '2099-01-02')])
both = base_set(); JC._apply(both['model']['reconciled_inputs'], dict(path='drivers[id=rev].years[1:3]', scale=1.1)); JC._apply(both['model']['reconciled_inputs'], dict(path='drivers[id=rev].years[1:3]', scale=1.05))
ok(not P2 and not DP.set_problems(both, 'TST', state2, {}), 'two picks on one driver replay in tap order, scale never applied twice')
# a later card posted after the first pick was booked: its before is the replayed state, accepted
post_c = dict(post, card='cmsg_C1c', before={'drivers[id=rev].years': state['drivers[id=rev].years']})
_, _, P3 = DP.replay(d, 'TST', [(post, 'Higher x1.10', '2099-01-01'), (post_c, 'Keep', '2099-01-02')])
ok(not P3, 'a later card posted on the booked pick chains')
post_e = dict(post, card='cmsg_C1e', before={'drivers[id=rev].years': [100.0, 999.0, 999.0]})
_, _, P4 = DP.replay(d, 'TST', [(post, 'Higher x1.10', '2099-01-01'), (post_e, 'Keep', '2099-01-02')])
ok(P4 and P4[0][0] == 'cmsg_C1', 'a third value between two cards is an outside edit: the earlier pick is refused')
# coupled item: a pick on its leg derives it from the replayed legs
post2 = DP.posts()['cmsg_C2']
st, der, P5 = DP.replay(d, 'TST', [(post2, 'Stores 12x', '2099')])
ok(not P5 and der['Venture'][1] == (5.0 + 2.0 * 12.0) + 1.0 * 20.0, 'a coupled item is derived from the replayed legs (5 + 2 x 12 + 1 x 20)')
s_ok = base_set(); s_ok['model']['reconciled_inputs']['segments'][0]['multiple'] = 12.0; s_ok['model']['reconciled_inputs']['adjustments'][0]['value'] = 49.0
s_bad = copy.deepcopy(s_ok); s_bad['model']['reconciled_inputs']['adjustments'][0]['value'] = 45.0
ok(not DP.set_problems(s_ok, 'TST', st, der) and DP.set_problems(s_bad, 'TST', st, der), 'a coupled item left at its old figure is refused')

# ---- records: new ones only, hand-written ones refused
hand = base_set(); hand['judgment_calls_for_kilian'][0].update(status='decided', decided=dict(by='Kilian', chose='Higher x1.10'))
ok(DP.new_indexes('2026-12-20', 'TST', hand, base=base_set()) == [0], 'a record not in the base round is new')
ok(DP.new_indexes('2026-12-20', 'TST', hand, base=copy.deepcopy(hand)) == [], 'a record carried from the base round is not re-judged')
P6 = DP.record_problems('2026-12-20', 'TST', hand, [0])
ok(P6 and 'names no card' in P6[0][1], 'a decided record with no card is refused')
good = copy.deepcopy(booked); good['judgment_calls_for_kilian'][0].update(status='decided', decided=dict(by='Kilian (card tap)', card='cmsg_C1', chose='Higher x1.10'))
ok(not DP.record_problems('2026-12-20', 'TST', good, [0]), 'a proven pick booked as tapped passes the record check')
# the committed copy moved after his card was posted (evidence): a hand-written replay over it is refused
_hs, _ht = DP._head_set, DP._head_time
ev = base_set(); ev['model']['reconciled_inputs']['drivers'][0]['years'][2] = 130.0
DP._head_set = lambda D, s_: copy.deepcopy(ev); DP._head_time = lambda D, s_: '2099-06-01T00:00:00+00:00'
ok(DP.record_problems('2026-12-20', 'TST', good, [0]), 'evidence committed after posting, overwritten by the replay, is refused')
DP._head_set = lambda D, s_: base_set()
ok(not DP.record_problems('2026-12-20', 'TST', good, [0]), 'a committed copy that still shows what he saw passes')
DP._head_set = lambda D, s_: copy.deepcopy(booked)
ok(not DP.record_problems('2026-12-20', 'TST', good, [0]), 'a committed copy already holding his pick passes')
DP._head_set = lambda D, s_: copy.deepcopy(ev); DP._head_time = lambda D, s_: '2026-01-01T00:00:00+00:00'
ok(not DP.record_problems('2026-12-20', 'TST', good, [0]), 'a commit older than the card is what he saw, not a move')
DP._head_set, DP._head_time = _hs, _ht
lied = copy.deepcopy(wrong); lied['judgment_calls_for_kilian'][0].update(status='decided', decided=dict(by='Kilian (card tap)', card='cmsg_C1', chose='Higher x1.10'))
ok(DP.record_problems('2026-12-20', 'TST', lied, [0]), 'his real tap does not vouch for a different booked build')

# ---- cite_proof (superseded / withdrawn / delegated)
server([card_row('cmsg_C1', d, 0)], [tap('cmsg_C1', 1)])
ok(DP.cite_proof(dict(cite=dict(message='cmsg_M1', quote='keep it'))), 'a whole clause of his message passes')
for bad in (dict(cite=dict(message='cmsg_M1', quote='eep it')), dict(cite=dict(message='cmsg_FAKE')), dict(status='superseded')):
    try: DP.cite_proof(bad); ok(False, f'cite {bad}')
    except DP.Unproven: ok(True, f'cite refused: {list(bad)}')
sup = base_set(); sup['judgment_calls_for_kilian'][0]['status'] = 'superseded: Kilian said to drop it'
ok(DP.kind_of(sup['judgment_calls_for_kilian'][0]) == 'close' and DP.record_problems('2026-12-20', 'TST', sup, [0]), 'a close of a card put to him must cite him')
for bad in (dict(cite=dict(message='cmsg_M1')), dict(cite=dict(card='cmsg_C1')), dict(cite=dict(card='cmsg_C1', chose='Keep'))):
    try: DP.cite_proof(bad); ok(False, f'cite {bad}')
    except DP.Unproven: ok(True, f'cite refused: no quote, or not the label he tapped: {bad}')
ok(DP.cite_proof(dict(cite=dict(card='cmsg_C1', chose='Higher x1.10'))), 'a card cite naming the option he tapped passes')
he = base_set(); he['judgment_calls_for_kilian'][0]['status'] = 'withdrawn: the CEO said he expects the same, so no longer a judgment'
_hs = DP._head_set; DP._head_set = lambda D, s_: None
DP.set_sources(**dict(F, posts=os.path.join(T, 'none.jsonl'))); server()
ok(not DP.record_problems('2026-12-20', 'TST', he, [0]), 'an unposted card closed on evidence passes whatever its wording')
he['judgment_calls_for_kilian'][0]['cite'] = dict(message='cmsg_FAKE')
ok(DP.record_problems('2026-12-20', 'TST', he, [0]), '... but a cite it carries is checked')
DP.set_sources(**F); DP._head_set = _hs; server([card_row('cmsg_C1', d, 0)], [tap('cmsg_C1', 1)])
own = base_set(); own['judgment_calls_for_kilian'][0]['status'] = 'withdrawn: never posted; the options move the target alike'
ok(DP.kind_of(own['judgment_calls_for_kilian'][0]) == 'close', 'a withdrawal is a close record')
_hs = DP._head_set; DP._head_set = lambda D, s_: None
DP.set_sources(**dict(F, posts=os.path.join(T, 'none.jsonl'))); server()
ok(not DP.record_problems('2026-12-20', 'TST', own, [0]), 'a card never put to him closes on the thread\'s own evidence')
DP.set_sources(**F); server([card_row('cmsg_C1', d, 0)], [])
own2 = base_set(); own2['judgment_calls_for_kilian'][0]['status'] = 'superseded: the user said to skip it'
ok(DP.record_problems('2026-12-20', 'TST', own2, [0]), 'a card that was put to him needs his cite to close, whatever the wording')
own3 = copy.deepcopy(own); own3['judgment_calls_for_kilian'][0]['card_id'] = 'cmsg_ANY'
DP.set_sources(**dict(F, posts=os.path.join(T, 'none.jsonl'))); server()
ok(DP.record_problems('2026-12-20', 'TST', own3, [0]), 'a card carrying a card id was posted: its close needs his cite')
DP.set_sources(**F); DP._head_set = _hs

# ---- the commit check
def rd(p): return json.dumps(hand)
ok(DP.commit_problems([('M', 'valuation/runs/2026-12-20/TST/supervisor.json')], rd, lambda p: json.dumps(base_set())), 'precommit refuses an added unproven record')
ok(not DP.commit_problems([('M', 'valuation/runs/2026-12-20/TST/supervisor.json')], rd, rd), 'precommit passes a record already committed')

# ---- whole clauses
ok(DP.whole_clauses('keep it', 'No, keep it. Thanks') and not DP.whole_clauses('eep it', 'No, keep it.'), 'quotes are whole clauses only')

# ---- the one re-mark formula
import multiple_remark as MR
for b, m, o, g, y in ((20.0, 1.07, 0.0, 1.0, False), (0.05, 1.07, 0.0, 1.0, True), (13.3, 0.98, 1.1, 0.9782, False)):
    old = ((b / g + o) * m - o) * g if o else (b / m if y else b * m)
    ok(MR.remark_value(b, m, o, g, y) == round(old, 6), f'remark_value equals the inline formula it replaced ({b}, {o}, {y})')

# ---- build review fixes (2026-12-21)
# a typed-level card posted together with a x1.10 card follows the replayed series by alt_base's own rule
typed = dict(aid='B1', build='levels', patch=[dict(path='drivers[id=rev].years[1:3]', value=[115.0, 125.0])],
             base_at={'drivers[id=rev].years[1:3]': dict(booked=[110.0, 120.0], patch=[115.0, 125.0], labels=[])})
post_t = dict(post, card='cmsg_T', options={'Levels': dict(alt=typed)})
stT, _, PT = DP.replay(d, 'TST', [(post, 'Higher x1.10', '2099-01-01'), (post_t, 'Levels', '2099-01-02')])
ok(not PT and stT['drivers[id=rev].years'][1:] != [115.0, 125.0], 'typed levels built on the old booked series follow the earlier pick (alt_base.follow), never overwrite it')
# a quarter stop is never pinned by a year patch
ok(not DP._sets_later(dict(patch=[dict(path='drivers[id=x].years[0:2]', value=[1.0, 2.0])]), {'drivers[id=x].years': [0.0, 0.0]}, 'x', ('q', 5), {}),
   'a quarter stop is not pinned by a change to the driver\'s years')
ok(DP._sets_later(dict(patch=[dict(path='drivers[id=x].quarters[4:8]', value=[1.0, 2.0, 3.0, 4.0])]), {'drivers[id=x].quarters': [9.0, 9.0, 9.0, 9.0, 1.0, 2.0, 0.0, 0.0]}, 'x', ('q', 5), {}),
   'a later quarter of the same driver that the pick changes pins it')
ok(not DP._sets_later(dict(patch=[dict(path='drivers[id=x].quarters[4:8]', value=[1.0, 2.0, 3.0, 4.0])]), {'drivers[id=x].quarters': [9.0, 9.0, 9.0, 9.0, 0.0, 0.0, 3.0, 4.0]}, 'x', ('q', 5), {}),
   'a whole-series patch that only restates later quarters does not pin them')
# an earlier pick that cannot be proven here but sets the same figures is never silently left out
ok(DP.overlap_problems([(post, 'Higher x1.10', 't', 0)], [(1, 'cmsg_C1')], {'cmsg_C1': post}), 'an unprovable earlier pick on the same figures is named, not dropped')
ok(not DP.overlap_problems([(post, 'Higher x1.10', 't', 0)], [(1, 'cmsg_C2')], {'cmsg_C2': row2}), 'one on other figures is not')
# a zero-move decision on a non-booked option with no pre-pick build on record is refused with the fix
zm = base_set()['judgment_calls_for_kilian'][0]; zm.update(status='decided', decided=dict(by='thread under Kilian 2026-12-10 (zero_move.py, RULES 51)', chose='Mid x1.05'))
_h = DP._head_set; DP._head_set = lambda D, s: None
ok('pre-pick build' in (DP.zero_move_recheck('2026-12-20', 'TST', base_set(), zm) or ''), 'zero-move: no pre-pick build on record, non-booked pick refused')
DP._head_set = _h

# ---- build review 2 fixes
for rec in (dict(decided=True), dict(decided='Kilian picked Higher (cmsg_C1)'), dict(decided_by='Kilian')):
    cc = dict(base_set()['judgment_calls_for_kilian'][0], **rec)
    ok(DP.kind_of(cc) == 'pick', f'every answer key closes a card only as a claim of his pick: {list(rec)}')
    dd = base_set(); dd['judgment_calls_for_kilian'][0] = cc
    ok(DP.record_problems('2026-12-20', 'TST', dd, [0]), f'... and is refused without his tap: {list(rec)}')
ok(DP.commit_problems([('A', 'valuation/runs/2099-01-01/TST/supervisor.json')], lambda p: json.dumps(base_set()), lambda p: '') == [],
   'a new round with no decision records commits')

# ---- build review 3 fixes
printed = base_set(); printed['model']['reconciled_inputs']['drivers'][0]['years'][2] = 125.0  # a print moved a figure after posting
ok(DP.moved_under(printed, 'TST', post, []) == ['drivers[id=rev].years'] and not DP.moved_under(base_set(), 'TST', post, []),
   'booking refuses when the set moved under his card since it was posted (no re-book)')
ok(not DP.moved_under(booked, 'TST', dict(post_c, at='2099-06-01T00:00:00Z'), [(post, 'Higher x1.10', '2099-01-01')]), 'a card posted after an earlier pick was booked: not a move')
ok(not DP.moved_under(booked, 'TST', dict(post, card='cmsg_D'), [(post, 'Higher x1.10', '2099-01-01')]), 'a card posted together with an earlier pick tapped later: that pick is not a move')
# only the new record's own figures are checked: an older pick elsewhere is never re-applied
older = dict(post2, card='cmsg_OLD')
mixed = copy.deepcopy(booked); mixed['model']['reconciled_inputs']['segments'][0]['multiple'] = 11.0  # evidence moved the older pick's figure
mixed['judgment_calls_for_kilian'][0].update(status='decided', decided=dict(by='Kilian (card tap)', card='cmsg_C1', chose='Higher x1.10'))
mixed['judgment_calls_for_kilian'][1].update(status='decided', decided=dict(by='Kilian (card tap)', card='cmsg_C2', chose='Stores 12x'))
server([card_row('cmsg_C1', d, 0), card_row('cmsg_C2', d, 1)], [tap('cmsg_C1', 1), tap('cmsg_C2', 1)])
ok(not DP.record_problems('2026-12-20', 'TST', mixed, [0]), 'a new pick is judged on its own figures; an older pick moved by evidence is not re-checked')
d5 = base_set(); d5['judgment_alternatives'][0]['alternatives'].append(dict(aid='A0', patch=[dict(path='drivers[id=rev].years[1:3]', scale=1.0)]))
d5['judgment_calls_for_kilian'][0]['options'].append(dict(label='Same', alt='A0'))
ok(any('changes nothing' in x for x in DP.render(d5, 'TST', d5['judgment_calls_for_kilian'][0])[2]), 'an option whose build changes nothing is refused at render')

# ---- build review 4: pick A booked, evidence then moved the figure, card B posted on the current value and tapped
moved_set = copy.deepcopy(booked); moved_set['model']['reconciled_inputs']['drivers'][0]['years'][2] = 140.0
post_B = dict(post, card='cmsg_B', at='2099-02-01T00:00:00Z', before={'drivers[id=rev].years': DP.booked_get(moved_set['model']['reconciled_inputs'], 'drivers[id=rev].years')})
ok(not DP.moved_under(moved_set, 'TST', post_B, [(post, 'Higher x1.10', '2099-01-01')]), 'B is judged against what B showed, not against an older pick that evidence moved')
ok(DP.moved_under(base_set(), 'TST', post_B, [(post, 'Higher x1.10', '2099-01-01')]), 'a figure that moved after B was posted is still refused')

# ---- build review 5: options on overlapping slices of one series; out-of-order booking
d6 = base_set(); d6['judgment_alternatives'][0]['alternatives'].append(dict(aid='A3', patch=[dict(path='drivers[id=rev].years[2:3]', scale=1.2)]))
d6['judgment_calls_for_kilian'][0]['options'].append(dict(label='Last year x1.20', alt='A3'))
save(d6, '2026-12-19'); r6 = DP.snapshot('2026-12-19', 'TST', 0, d6, d6['judgment_calls_for_kilian'][0], 'cmsg_S6', '2026-12-19T00:00:00Z')[0]
ok(list(r6['before']) == ['drivers[id=rev].years'], 'overlapping slices of one series are one figure')
st6, _, _ = DP.replay(d6, 'TST', [(r6, 'Higher x1.10', '2099')])
b6 = copy.deepcopy(d6); JC._apply(b6['model']['reconciled_inputs'], dict(path='drivers[id=rev].years[1:3]', scale=1.1))
ok(not DP.set_problems(b6, 'TST', st6, {}), 'a pick on the wide slice is checked on the whole series, the narrow option\'s path never holds an old value')
# tapped A, card C posted before A was booked, then A booked, then C
ok(not DP.moved_under(booked, 'TST', dict(post, card='cmsg_C', at='2099-01-02T00:00:00Z'), [(post, 'Higher x1.10', '2099-01-01T00:00:00Z')]),
   'a card posted after an earlier tap but before its booking is not a move')

# ---- build review 7: a KEEP pick, then evidence revises the series, then a later card on it is tapped
post_k = dict(post, card='cmsg_K1', at='2026-12-20T09:00:00Z')
post_l = dict(post, card='cmsg_L1', at='2099-03-01T00:00:00Z', before={'drivers[id=rev].years': [100.0, 112.0, 125.0]})
_, _, PK = DP.replay(d, 'TST', [(post_k, 'Keep', '2099-01-01'), (post_l, 'Higher x1.10', '2099-03-02')])
ok(PK and all(c == 'cmsg_K1' for c, _ in PK), 'after a KEEP, an outside revision names the KEEP card, never no card')
ok(not [x for x in PK if x[0] is None], 'no problem is ever reported without a card')
_, _, PB = DP.replay(d, 'TST', [(post_k, 'Keep', '2099-01-01'), (dict(post, card='cmsg_P1', at='2099-01-05T00:00:00Z'), 'Higher x1.10', '2099-01-06'),
                                 (dict(post_l, card='cmsg_L2'), 'Keep', '2099-03-02')])
ok({c for c, _ in PB} == {'cmsg_P1'}, 'an outside edit after a later pick names that pick, not a KEEP its pick already replaced')
# an older committed pick whose tap is missing here does not block a new pick on other figures, and a new pick with no overlap passes
ok(not DP.overlap_problems([], [(0, 'cmsg_C1')], {'cmsg_C1': post}), 'overlap is judged on new picks only')

# ---- build review 7 notes: re-mark blocks written before the change stored the multiplier rounded to 6 places
import multiple_remark as MR
node_ = dict(multiple=MR.remark_value(10.0, 1.23456789), remark=dict(by='multiple_remark.py', booked_value=10.0, multiplier=round(1.23456789, 6)))
ok(DP._remark_holds(MR, {}, 'TST', node_, 'multiple', node_['remark']), 'an old block with a rounded multiplier holds within that rounding only')
node_['multiple'] += 0.001
ok(not DP._remark_holds(MR, {}, 'TST', node_, 'multiple', node_['remark']), 'a live figure off by more than the rounding is refused')
node_ = dict(multiple=MR.remark_value(10.0, 1.23456789) + 1e-6, remark=dict(by='multiple_remark.py', booked_value=10.0, multiplier=1.23456789))
ok(not DP._remark_holds(MR, {}, 'TST', node_, 'multiple', node_['remark']), 'an unrounded multiplier is exact only')

# ---- build review 8: a card_answers row with his real tap binds the set like a decided record
_runs = DP.RUNS; DP.RUNS = RUNS
try:
    da = base_set(); save(da, '2026-12-31')
    qa, la, _ = DP.render(da, 'TST', da['judgment_calls_for_kilian'][0])
    server([dict(kind='card', id='cmsg_CA', question=qa, labels=la, at='2026-12-16T09:00:00Z', thread='t')], [tap('cmsg_CA', 1)])
    DP.record_post(qa, la, 'cmsg_CA', runs=RUNS)
    row_ = dict(sym='TST', question='Revenue path?', chose='Higher x1.10', card='cmsg_CA')
    ok(DP.card_answer_problem(row_), 'a card_answers row with his tap but the set not booked is refused')
    wrong_a = base_set(); JC._apply(wrong_a['model']['reconciled_inputs'], dict(path='drivers[id=rev].years[1:3]', scale=1.05)); save(wrong_a, '2026-12-31')
    ok(DP.card_answer_problem(row_), '... and so is the set booked on another option')
    good_a = base_set(); JC._apply(good_a['model']['reconciled_inputs'], dict(path='drivers[id=rev].years[1:3]', scale=1.1)); save(good_a, '2026-12-31')
    ok(not DP.card_answer_problem(row_), 'a row whose pick the set books passes')
finally:
    DP.RUNS = _runs; os.remove(os.path.join(RUNS, '2026-12-31', 'TST', 'supervisor.json'))

# ---- build review 6: a quarterly driver (its first 4 quarters reported) replays, checks and books
def q_set():
    d = base_set(); RI = d['model']['reconciled_inputs']
    RI['quarters'] = dict(labels=[f'Q{i}' for i in range(8)], actual=4)
    RI['drivers'].append(dict(id='qrev', quarters=[10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0]))
    d['judgment_alternatives'].append(dict(item='q path', alternatives=[dict(aid='Q1', build='q x1.10', patch=[dict(path='drivers[id=qrev].quarters[4:8]', scale=1.1)])]))
    d['judgment_calls_for_kilian'].append(dict(question='Quarter path?', item='q path', options=[dict(label='Keep', booked=True), dict(label='Quarters x1.10', alt='Q1')]))
    return d
dq = q_set(); save(dq, '2026-12-18')
rq = DP.snapshot('2026-12-18', 'TST', 2, dq, dq['judgment_calls_for_kilian'][2], 'cmsg_Q', '2026-12-18T00:00:00Z')[0]
ok(rq and list(rq['before']) == ['drivers[id=qrev].quarters'], 'a quarterly driver\'s series is one figure')
try:
    stq, _, Pq = DP.replay(dq, 'TST', [(rq, 'Quarters x1.10', '2099')])
    bq = q_set(); JC._apply(bq['model']['reconciled_inputs'], dict(path='drivers[id=qrev].quarters[4:8]', scale=1.1))
    ok(not Pq and not DP.set_problems(bq, 'TST', stq, {}) and DP.set_problems(q_set(), 'TST', stq, {}), 'a quarterly pick replays and is checked on its whole series')
    stk, _, Pk = DP.replay(dq, 'TST', [(rq, 'Quarters x1.10', '2099-01-01'), (dict(post2, at='2026-12-18T01:00:00Z'), 'Stores 12x', '2099-01-02')])
    ok(not [x for x in Pk if x[0] == 'cmsg_Q'], 'a later pick on another card writes the replayed quarterly series back without a crash')
    ok(not DP.moved_under(q_set(), 'TST', rq, []) and DP.moved_under(bq, 'TST', dict(rq, card='cmsg_Q2'), []) == ['drivers[id=qrev].quarters'], 'moved_under on a quarterly series')
except Exception as e:
    ok(False, f'quarterly driver crashed: {e}')
# book() on the quarterly set: the reported quarters are never rewritten, the forecast quarters hold his pick
_runs, _size = DP.RUNS, JC.size
DP.RUNS = RUNS; JC.size = lambda D, s: None
try:
    save(q_set(), '2026-12-17')
    q_, labs_, _ = DP.render(q_set(), 'TST', q_set()['judgment_calls_for_kilian'][2])
    server([dict(kind='card', id='cmsg_QB', question=q_, labels=labs_, at='2026-12-17T09:00:00Z', thread='t')], [tap('cmsg_QB', 1)])
    DP.record_post(q_, labs_, 'cmsg_QB', runs=RUNS)
    try: DP.book('2026-12-17', 'TST', 2, 'cmsg_QB'); err = None
    except SystemExit as e: err = str(e)
    after = json.load(open(os.path.join(RUNS, '2026-12-17', 'TST', 'supervisor.json')))
    qv = after['model']['reconciled_inputs']['drivers'][1]['quarters']
    ok(err is None and qv[:4] == [10.0, 11.0, 12.0, 13.0] and len(qv) == 8 and qv[4:] == [b * 1.1 for b in (14.0, 15.0, 16.0, 17.0)],
       f'book on a quarterly pick writes the forecast quarters only ({err})')
    ok(not DP.record_problems('2026-12-17', 'TST', after, [2]), 'the booked quarterly record passes the record check')
    # the shared file takes a name's self-funded share only from a pick that changed it (2026-12-22)
    import shared_drivers as SD
    _sf, wrote = SD.book_self_funded, []; SD.book_self_funded = lambda U, s, S, why, write=True: wrote.append(write)
    try:
        for hs_, D_ in ((False, '2026-12-14'), (True, '2026-12-15')):
            sq = q_set(); sq['model']['reconciled_inputs']['drivers'].append(dict(id=SD.HS, quarters=[0.5] * 8))
            if hs_: sq['judgment_alternatives'][-1]['alternatives'][0]['patch'].append(dict(path=f'drivers[id={SD.HS}].quarters[4:8]', value=[0.6] * 4))
            save(sq, D_); post_ = DP.snapshot(D_, 'TST', 2, sq, sq['judgment_calls_for_kilian'][2], f'cmsg_H{hs_}', '2026-12-13T00:00:00Z')[0]
            open(F['posts'], 'a').write(json.dumps(post_) + '\n'); server([dict(kind='card', id=f'cmsg_H{hs_}', question=q_, labels=labs_, at='2026-12-13T00:00:00Z', thread='t')], [tap(f'cmsg_H{hs_}', 1)])
            wrote.clear(); DP.book(D_, 'TST', 2, f'cmsg_H{hs_}'); ok(wrote == ([False, True] if hs_ else []), f'self-funded share written: {hs_} ({wrote})')
    except SystemExit as e: ok(False, f'book refused: {e}')
    finally: SD.book_self_funded = _sf
finally:
    DP.RUNS, JC.size = _runs, _size

# ---- build review 9: figures are judged per element a card patches
def m_set():
    d = q_set(); RI = d['model']['reconciled_inputs']; RI['quarters']['labels'] = [f'Q{i}' for i in range(14)]
    RI['drivers'][1]['quarters'] = [float(10 + i) for i in range(14)]
    d['judgment_alternatives'].append(dict(item='q7', alternatives=[dict(aid='Q7', build='Q7 20', patch=[dict(path='drivers[id=qrev].quarters[7]', value=20.0)])]))
    d['judgment_calls_for_kilian'].append(dict(question='Q7 level?', item='q7', options=[dict(label='Keep', booked=True), dict(label='Q7 at 20', alt='Q7')]))
    d['judgment_alternatives'].append(dict(item='q8', alternatives=[dict(aid='Q8', build='later x1.1', patch=[dict(path='drivers[id=qrev].quarters[8:12]', scale=1.1)])]))
    d['judgment_calls_for_kilian'].append(dict(question='Later quarters?', item='q8', options=[dict(label='Keep', booked=True), dict(label='Later x1.10', alt='Q8')]))
    return d
dm = m_set(); save(dm, '2026-12-15')
r7 = DP.snapshot('2026-12-15', 'TST', 3, dm, dm['judgment_calls_for_kilian'][3], 'cmsg_R7', '2026-12-15T00:00:00Z')[0]
r8 = DP.snapshot('2026-12-15', 'TST', 4, dm, dm['judgment_calls_for_kilian'][4], 'cmsg_R8', '2026-12-15T00:00:01Z')[0]
ok(DP._mask(r7, 'drivers[id=qrev].quarters') == {7} and DP._mask(r8, 'drivers[id=qrev].quarters') == {8, 9, 10, 11}, 'a card\'s mask is the elements its options patch')
stm, _, Pm = DP.replay(dm, 'TST', [(r7, 'Q7 at 20', '2099-01-01'), (r8, 'Later x1.10', '2099-01-02')])
bm = m_set(); RIm = bm['model']['reconciled_inputs']
JC._apply(RIm, dict(path='drivers[id=qrev].quarters[7]', value=20.0)); JC._apply(RIm, dict(path='drivers[id=qrev].quarters[8:12]', scale=1.1))
ok(not Pm and not DP.set_problems(bm, 'TST', stm, {}, DP.masks_of([r7, r8])), 'a single-quarter pick and a slice pick of one driver both book and pass')
RIm['drivers'][1]['quarters'][12] = 99.0  # a model fix on a quarter no option touches
ok(not DP.set_problems(bm, 'TST', stm, {}, DP.masks_of([r7, r8])) and not DP.moved_under(bm, 'TST', r8, [(r7, 'Q7 at 20', '2099-01-01')]),
   'an element no option patches may move without a re-post')
RIm['drivers'][1]['quarters'][9] = 1.0
ok(DP.set_problems(bm, 'TST', stm, {}, DP.masks_of([r7, r8])), 'an element his pick set, edited afterwards, is refused')

# ---- build review 10: a coupled item typed on its own card books its derived figure; per-element chains
dv = base_set(); dv['judgment_alternatives'][1]['alternatives'].append(dict(aid='S3', patch=[dict(path='adjustments[name=Venture add-back].value', value=60.0)], coupled={'Venture': dict(fixed=19.96)}))
dv['judgment_calls_for_kilian'][1]['options'].append(dict(label='Venture 60', alt='S3'))
save(dv, '2026-12-14'); rv_, Pv_ = DP.snapshot('2026-12-14', 'TST', 1, dv, dv['judgment_calls_for_kilian'][1], 'cmsg_V', '2026-12-14T00:00:00Z')
ok(rv_ is not None, f'a coupled item with its own inputs posts ({Pv_})')
if rv_:
    stv, dvv, Pv = DP.replay(dv, 'TST', [(rv_, 'Venture 60', '2099')])
    kv = 'adjustments[name=Venture add-back].value'
    ok(not Pv and stv.get(kv) == 59.96 and dvv['Venture'][1] == (19.96 + 2.0 * 10.0) + 1.0 * 20.0, 'the typed figure is replaced by the figure its inputs derive')
    bv = base_set(); bv['model']['reconciled_inputs']['adjustments'][0]['value'] = 59.96
    ok(not DP.set_problems(bv, 'TST', stv, dvv), 'the set booking the derived figure passes (one value for every comparison)')
# A on quarter 7, B on quarters 8-11; evidence edits quarter 9 between the two posts: A is not touched
r8e = dict(r8, card='cmsg_R8e', before={'drivers[id=qrev].quarters': [float(10 + i) if i != 9 else 50.0 for i in range(14)]})
_, _, Pe = DP.replay(dm, 'TST', [(r7, 'Q7 at 20', '2099-01-01'), (r8e, 'Later x1.10', '2099-01-02')])
ok(not [x for x in Pe if x[0] == 'cmsg_R7'], 'an edit to elements only the later card covers never names the earlier pick')
# B posted later (after an edit on A's element) and tapped first; A tapped after: A is the stale card, B's pick stands
r7b = dict(r7, card='cmsg_R7b', at='2026-12-15T05:00:00Z', options={'Keep': dict(keep=True), 'Q7 at 20': r7['options']['Q7 at 20']},
           before={'drivers[id=qrev].quarters': [float(10 + i) if i != 7 else 30.0 for i in range(14)]})
_, _, Ps = DP.replay(dm, 'TST', [(r7b, 'Keep', '2099-01-01'), (r7, 'Q7 at 20', '2099-01-02')])
ok({c for c, _ in Ps} == {'cmsg_R7'}, 'a card posted before an edit and tapped after a later card is the stale one')
# a re-marked typed patch struck on another booked figure than the card showed is refused
try: DP._follow_patch(dict(patch=[dict(path='segments[name=Stores].multiple', value=1.0, struck_value=12.0, struck_on=9.0)]), base_set()['model']['reconciled_inputs'], 'x', {'segments[name=Stores].multiple': 10.0}); ok(False, 'struck_on')
except ValueError: ok(True, 'a patch struck on another booked figure is refused')

# ---- build review 12: a superseded flag never turns a claim of his pick into a close
server([card_row('cmsg_C1', d, 0)], [tap('cmsg_C1', 1)])
for flag in (dict(superseded=True), dict(status='withdrawn: moot')):
    cl = copy.deepcopy(wrong); cc_ = cl['judgment_calls_for_kilian'][0]
    cc_.update(decided=dict(by='Kilian', card='cmsg_FAKE', chose='Mid x1.05'), **flag)
    if 'status' not in flag: cc_['status'] = 'decided'
    ok(DP.kind_of(cc_) == 'pick' and DP.record_problems('2026-12-20', 'TST', cl, [0]), f'a pick claim beside {list(flag)} still needs his tap')
real = copy.deepcopy(wrong); rc_ = real['judgment_calls_for_kilian'][0]
rc_.update(status='decided', decided=dict(by='Kilian (card tap)', card='cmsg_C1', chose='Higher x1.10'), superseded=True)
ok(DP.record_problems('2026-12-20', 'TST', real, [0]), 'his real pick later marked superseded needs his cite for the close')
rc_['cite'] = dict(message='cmsg_M1', quote='No, keep it.')
ok(DP.record_problems('2026-12-20', 'TST', real, [0]), 'a message of his from BEFORE the tap never releases it')
with open(F['msgs'], 'a') as f_: f_.write(json.dumps(dict(id='cmsg_M2', at='2099-02-01T00:00:00Z', body='Drop the revenue card.', author_id='u1')) + '\n')
rc_['cite'] = dict(message='cmsg_M2', quote='Drop the revenue card.')
ok(not DP.record_problems('2026-12-20', 'TST', real, [0]), 'his later message releases it: no longer held to the old pick')
rc_['cite'] = dict(card='cmsg_C1', chose='Higher x1.10')
ok(DP.record_problems('2026-12-20', 'TST', real, [0]), 'citing the same tap never releases it')
# delegation is a structured field, never a word in `by`
dl = copy.deepcopy(wrong); dc_ = dl['judgment_calls_for_kilian'][0]
dc_.update(status='decided', decided=dict(by='Kilian (card tap, not delegated)', chose='Mid x1.05', cite=dict(message='cmsg_M2', quote='Drop the revenue card.')))
ok(DP.kind_of(dc_) == 'pick' and DP.record_problems('2026-12-20', 'TST', dl, [0]), 'the word delegated in `by` does not skip his tap')
dc_['decided'] = dict(by='thread', chose='Mid x1.05', delegated=dict(message='cmsg_M1', quote='Decide the rest yourself.'))
ok(DP.kind_of(dc_) == 'pick' and DP.record_problems('2026-12-20', 'TST', dl, [0]), 'an added delegation field never routes a decided record past his tap')
dc_['decided'] = dict(chose='Mid x1.05', by=DP.ZM_BY + ' (Kilian card tap)', card='cmsg_01HdhANNPxz1f5xqDwR22cfL6aheHb9u7anjituVeAwXP1')
ok(DP.kind_of(dc_) == 'pick', 'a zero-move form with other words in `by` is a claim of his pick')
# a posted card that rendered no set card leaves a close needing his cite; pre-split is a close
_hs = DP._head_set; DP._head_set = lambda D, s_: None
DP.set_sources(**dict(F, posts=os.path.join(T, 'p_un.jsonl'))); server()
ps_ = base_set(); ps_['judgment_calls_for_kilian'][0]['status'] = 'pre-split: replaced'
ok(DP.kind_of(ps_['judgment_calls_for_kilian'][0]) == 'close' and not DP.record_problems('2026-12-20', 'TST', ps_, [0]), 'pre-split is a close; unposted passes')
DP.record_post('TST: Ship the process change?', ['Yes', 'No'], 'cmsg_YN2', runs=RUNS)
ok(DP.unmatched_posts('TST') and 'cmsg_YN2' not in DP.posts(), 'a card that renders no set card is recorded, never as a snapshot')
ok(DP.record_problems('2026-12-20', 'TST', ps_, [0]), 'any unmatched card of the name posted while this unsnapshotted card is in its rounds makes the close cite him (review v9: no word list decides)')
DP.set_sources(**dict(F, posts=os.path.join(T, 'p_un0.jsonl')))
DP.record_post('TST: Ship the process change?', ['Yes', 'No'], 'cmsg_YN3', runs=RUNS)
_cw = DP.card_window; DP.card_window = lambda D, s_, c: ('2026-12-20', '2026-12-20')
ok(not DP.record_problems('2026-12-20', 'TST', ps_, [0]), 'a row posted after the card left its rounds ties to nothing: the close passes')
DP.card_window = _cw
DP.set_sources(**dict(F, posts=os.path.join(T, 'p_un.jsonl')))
DP.record_post('TST: Which revenue path do you want?', ['Keep', 'Higher x1.10', 'Mid x1.05'], 'cmsg_UN', runs=RUNS)
ok(DP.record_problems('2026-12-20', 'TST', ps_, [0]), 'a hand-worded post of this card (its labels) makes a close need his cite')
DP.set_sources(**dict(F, posts=os.path.join(T, 'p_un2.jsonl')))
DP.record_post('TST: Which revenue path do you want?', ['Keep', 'Higher x1.10', 'Mid x1.05'], 'cmsg_UN', runs=RUNS)
ps2 = copy.deepcopy(ps_); ps2['judgment_calls_for_kilian'][1]['posted'] = dict(card='cmsg_UN')
ok(not DP.record_problems('2026-12-20', 'TST', ps2, [0]), 'a post another set card records as its own is accounted for')
DP.set_sources(**F); DP._head_set = _hs

# ---- build review 13: a coupled spec moved by an earlier proven pick's own inputs is not a move
sp0 = dict(target='Venture', kind='adjustment', fixed=5.0, terms=[dict(leg='Stores', coef=2.0), dict(leg='Other', coef=1.0)])
oA = dict(card='cmsg_A', options={'Venture 60': dict(alt=dict(coupled={'Venture': dict(fixed=19.96)}))})
sts = DP._spec_states(sp0, 'Venture', [(oA, 'Venture 60', '2099')])
ok(dict(sp0, fixed=19.96) in sts and sp0 in sts and dict(sp0, fixed=7.0) not in sts, 'the spec he saw, or that with an earlier proven pick\'s inputs; nothing else')

# ---- build review 14: a thread's own pick_check close is re-run on pick_check's conditions, never treated as his pick
import pick_check as PC
def pc_card(status=None, fe=(0.5, -0.4, 1.0)):
    c = dict(question='Row fix?', item='rev path', pick_check='dropped|rev|Q4|abc',
             options=[dict(label='Filed fix', booked=True, fv_effect_pct=fe[0], sources=['src 1']), dict(label='Old', alt='A1', fv_effect_pct=fe[1]), dict(label='Other', alt='A2', fv_effect_pct=fe[2])])
    if status: c.update(status='decided', card_id=PC.STANDING_1214, decided=dict(chose='Filed fix', by='thread under Kilian 2026-12-14 (pick_check.py close, RULES 49)', card=PC.STANDING_1214, basis='filed'))
    return c
pcs = base_set(); pcs['sources'] = [dict(title='10-Q for the quarter', url='https://www.sec.gov/x')]; pcs['judgment_calls_for_kilian'] = [pc_card(True)]
_pp, _hs = PC.problems, DP._head_set
PC.problems = lambda U, s_, recheck=True: [('dropped|rev|Q4|abc', 'x')]
DP._head_set = lambda D, s_: dict(pcs, judgment_calls_for_kilian=[pc_card()])
ok(DP.kind_of(pcs['judgment_calls_for_kilian'][0]) == 'pick_check' and not DP.record_problems('2026-12-20', 'TST', pcs, [0]), 'a pick_check close meeting its own conditions passes, with no tap')
_real = PC.problems; PC.problems = lambda D, s, *k: [(i, '') for i in PC._done(D, s, pcs)]  # the hit list asks pick_check which hits are decided, by the name this script swaps: its call has to fit (2026-12-29)
ok('could not re-run' not in str(DP.pick_check_recheck('2026-12-20', 'TST', pcs, pcs['judgment_calls_for_kilian'][0])), 'the swapped reader of decisions takes what pick_check gives it'); PC.problems = _real
DP._head_set = lambda D, s_: dict(pcs, judgment_calls_for_kilian=[pc_card(fe=(0.5, -9.0, 1.0))])
ok(DP.record_problems('2026-12-20', 'TST', pcs, [0]), 'one whose card, before the close, moved the target past the card line is refused')
PC.problems = lambda U, s_, recheck=True: []
DP._head_set = lambda D, s_: dict(pcs, judgment_calls_for_kilian=[pc_card()])
ok(DP.record_problems('2026-12-20', 'TST', pcs, [0]), 'one with no open re-check hit is refused')
bad_pc = copy.deepcopy(pcs); bad_pc['judgment_calls_for_kilian'][0]['decided']['card'] = 'cmsg_OTHER'
PC.problems = lambda U, s_, recheck=True: [('dropped|rev|Q4|abc', 'x')]
ok(DP.record_problems('2026-12-20', 'TST', bad_pc, [0]), 'one not under the standing instruction is refused')
PC.problems, DP._head_set = _pp, _hs

# ---- build review 16
server([card_row('cmsg_C1', d, 0)], [tap('cmsg_C1', 1)])
dg = copy.deepcopy(wrong); dg_ = dg['judgment_calls_for_kilian'][0]
dg_.update(status='decided', decided=dict(by='Kilian (card tap)', chose='Mid x1.05', delegated=dict(message='cmsg_M1', quote='No, keep it.')))
ok(DP.kind_of(dg_) == 'pick' and DP.record_problems('2026-12-20', 'TST', dg, [0]), 'a delegation field beside a pick attributed to him is still his pick')
ok(DP.card_answer_problem(dict(sym='TST', question='Revenue path?')), 'a card_answers row with no pick is refused')
_hs = DP._head_set
DP._head_set = lambda D, s_: dict(base_set(), judgment_calls_for_kilian=[dict(base_set()['judgment_calls_for_kilian'][0], posted=dict(card='cmsg_OLDPOST'))])
DP.set_sources(**dict(F, posts=os.path.join(T, 'none2.jsonl'))); server()
wp = base_set(); wp['judgment_calls_for_kilian'][0]['status'] = 'withdrawn: moot'
ok(DP.record_problems('2026-12-20', 'TST', wp, [0]), 'a card whose committed copy records it posted needs his cite to close')
DP.set_sources(**F); DP._head_set = _hs

# ---- build review 18: the card number every posted question opens with (RULES 48) is not part of the card
DP.set_sources(**dict(F, posts=os.path.join(T, 'p_num.jsonl')))
dn = base_set(); save(dn, '2026-12-13')
_runs = DP.RUNS; DP.RUNS = RUNS
try:
    rn = DP.record_post('1. TST: Revenue path?', ['Keep', 'Higher x1.10', 'Mid x1.05'], 'cmsg_N1', runs=RUNS)
    ok(rn is not None, 'a numbered post of the rendering gets its snapshot')
    server([dict(kind='card', id='cmsg_N1', question='1. TST: Revenue path?', labels=['Keep', 'Higher x1.10', 'Mid x1.05'], at='2026-12-13T09:00:00Z', thread='t')], [tap('cmsg_N1', 1)])
    if rn: ok(DP.pick_proof(dn, 'TST', dn['judgment_calls_for_kilian'][0], 'Higher x1.10', 'cmsg_N1')['label'] == 'Higher x1.10', 'his tap on the numbered card proves the pick')
    DP.record_post('Card 2: TST: Which path?', ['Yes', 'No'], 'cmsg_N2', runs=RUNS)
    ok([r for r in DP.unmatched_posts('TST') if r['card'] == 'cmsg_N2'], 'a numbered card that renders no set card is still recorded as posted')
finally:
    DP.RUNS = _runs; DP.set_sources(**F)
ok(DP.qnorm('12) TST: X?') == 'TST: X?' and DP.qnorm('TST: 3. X?') == 'TST: 3. X?', 'only a leading card number is stripped')

# ---- pre-commit review: coupled inputs and legs moved by later evidence stand
if rv_:
    _sc = DP._spec_coupled
    DP._spec_coupled = lambda sym: [dict(copy.deepcopy(SPEC), fixed=30.0)]  # evidence restated `fixed` after the older pick
    st_e, dv_e, P_e = DP.replay(dv, 'TST', [(rv_, 'Venture 60', '2099-01-01'), (dict(post2, at='2099-01-01T05:00:00Z'), 'Stores 12x', '2099-01-02')])
    ok(dv_e['Venture'][1] == (30.0 + 2.0 * 12.0) + 1.0 * 20.0, 'a coupled input restated by later evidence is not reverted by an older pick')
    ok(any(c_ == 'cmsg_V' for c_, _ in P_e) and not any(c_ == 'cmsg_C2' for c_, _ in P_e), '... and that pick is named (its record refused when new), the later pick is not')
    DP._spec_coupled = _sc
lg = base_set(); lg['model']['reconciled_inputs']['segments'][1]['multiple'] = 25.0  # the Other leg updated after the older pick
st_l, dv_l, _ = DP.replay(lg, 'TST', [(dict(post2, at='2099-01-01T05:00:00Z'), 'Stores 12x', '2099-01-02')])
ok(dv_l['Venture'][1] == (5.0 + 2.0 * 12.0) + 1.0 * 25.0, 'a leg the card did not show stands as the set holds it now')
cb = copy.deepcopy(good); save(cb, '2026-12-12')
os.makedirs(os.path.join(RUNS, '2026-12-22', 'TST'), exist_ok=True)
json.dump(dict(base='2026-12-12'), open(os.path.join(RUNS, '2026-12-22', 'TST', 'update.json'), 'w'))
_runs = DP.RUNS; DP.RUNS = RUNS
ok(DP.new_indexes('2026-12-22', 'TST', copy.deepcopy(good), base=base_set()) == [], 'a record carried from the base round is not new at commit either')
DP.RUNS = _runs

# ---- pre-commit review 2/6: a sweep close whose pick was applied is judged on pick_check's own hit list for the pre-pick set
_pp, _hs = PC.problems, DP._head_set
_tgt = os.path.join(PC.RUNS, '2026-12-20', 'TST', 'supervisor.json')
PC.problems = lambda U, s_, recheck=True: [(f"pick-recheck-failed|rev|{PC.J(_tgt).get('marker', 'disk')}", 'x')]  # hit ids depend on the values read
sw = copy.deepcopy(pcs); sw['marker'] = 'post'; sc_ = sw['judgment_calls_for_kilian'][0]
sc_['pick_check'] = 'pick-recheck-failed|rev|pre'; sc_['decided'].update(basis='sweep', chose='Filed fix')
sc_['options'][0]['booked'] = False; sc_['options'][1]['booked'] = True
pre_c = copy.deepcopy(sc_); [pre_c.pop(k) for k in ('status', 'decided', 'card_id')]
DP._head_set = lambda D, s_: dict(pcs, marker='pre', judgment_calls_for_kilian=[pre_c])
ok(not DP.record_problems('2026-12-20', 'TST', sw, [0]), 'an applied sweep middle passes on the hit pick_check raises for the pre-pick set')
sc_['pick_check'] = pre_c['pick_check'] = 'x|rev||pre'
ok(DP.record_problems('2026-12-20', 'TST', sw, [0]), 'a hit id pick_check never raised is refused')
PC.problems, DP._head_set = _pp, _hs

# ---- final review: a re-opened card claims no pick, whatever older answer fields remain (judgment_check.card_state's order)
ro = base_set(); ro['judgment_calls_for_kilian'][0].update(status='Re-opened 2026-11-24', decided='Kilian 11-10 keep booked')
ok(DP.kind_of(ro['judgment_calls_for_kilian'][0]) is None and not DP.record_problems('2026-12-20', 'TST', ro, [0]), 'a re-opened card is not a pick record')

# ---- final review 3: two cards changing inputs of one coupled item, booked in turn, then judged together
cA = dict(card='cmsg_IA', at='2026-12-14T00:00:00Z', before={}, coupled={'Venture': copy.deepcopy(SPEC)},
          options={'Keep': dict(keep=True), 'Fix 19.96': dict(alt=dict(patch=[], coupled={'Venture': dict(fixed=19.96)}))})
cB = dict(card='cmsg_IB', at='2026-12-14T00:00:01Z', before={}, coupled={'Venture': copy.deepcopy(SPEC)},
          options={'Keep': dict(keep=True), 'Stores coef 3': dict(alt=dict(patch=[], coupled={'Venture': dict(terms=[dict(leg='Stores', coef=3.0)])}))})
_sc = DP._spec_coupled
for today, name in ((dict(copy.deepcopy(SPEC), fixed=19.96), 'after A booked'), (dict(copy.deepcopy(SPEC), fixed=19.96, terms=[dict(leg='Stores', coef=3.0), dict(leg='Other', coef=1.0)]), 'after both booked')):
    DP._spec_coupled = lambda sym, t_=today: [copy.deepcopy(t_)]
    _, _, Pab = DP.replay(base_set(), 'TST', [(cA, 'Fix 19.96', '2099-01-01'), (cB, 'Stores coef 3', '2099-01-02')])
    ok(not [x for x in Pab if 'inputs' in x[1]], f'two proven picks on one coupled item are not an outside edit ({name})')
DP._spec_coupled = _sc

# ---- final review 4: a figure absent when the card was posted stays absent in the replay (a KEEP never vouches for an added key)
ab_post = dict(card='cmsg_AB', at='2026-12-14T00:00:00Z', before={'segments[name=Stores].floor': None},
               options={'Keep': dict(keep=True), 'Add floor': dict(alt=dict(patch=[dict(path='segments[name=Stores].floor', value=8.0)]))})
st_ab, _, _ = DP.replay(base_set(), 'TST', [(ab_post, 'Keep', '2099')])
added = base_set(); added['model']['reconciled_inputs']['segments'][0]['floor'] = 8.0
ok(DP.set_problems(added, 'TST', st_ab, {}) and not DP.set_problems(base_set(), 'TST', st_ab, {}), 'KEEP with the other option\'s added key booked is refused; without it passes')
ok(DP.qnorm('1. How much weight?') == 'How much weight?', 'a set question\'s own number is stripped like the posted one')

# ---- final review 5: every booking refusal is logged as a re-post, so re-asks can be counted
_n0 = sum(1 for _ in open(DP.REFUSALS)) if os.path.exists(DP.REFUSALS) else 0
try: DP._refuse_exit('2026-12-20', 'TST', 'cmsg_X', 'REFUSED: test')
except SystemExit: pass
rows_ = [json.loads(x) for x in open(DP.REFUSALS)][_n0:]
ok(rows_ and rows_[-1]['kind'] == 'repost' and rows_[-1]['card'] == 'cmsg_X', 'a booking refusal is logged as a re-post')

# ---- reworded cards (addendum v9): recorded whatever the words or prefix, against the names the hook found, within the card's rounds
_hs = DP._head_set; DP._head_set = lambda D, s_: None
_runs = DP.RUNS; DP.RUNS = RUNS
try:
    server(); cl = base_set(); cl['judgment_calls_for_kilian'][0]['status'] = 'withdrawn: not needed'
    save(cl, '2026-12-20')
    def fresh(n): DP.set_sources(**dict(F, posts=os.path.join(T, f'p_rw{n}.jsonl')))
    fresh(1); DP.record_post("1. Book Applied's non-operating estimates?", ['Book both estimates', 'Interest residual only'], 'cmsg_RW1', runs=RUNS, syms=[('TST', 'options')])
    ok(DP.record_problems('2026-12-20', 'TST', cl, [0]), 'a no-prefix card naming the name only in its options marks its unsnapshotted card shown: the close cites him')
    fresh(2); DP.record_post('OTH: Keep the margin?', ['Keep', 'Lower'], 'cmsg_RW2', runs=RUNS, syms=[('OTH', 'prefix'), ('TST', 'options')])
    ok(not DP.record_problems('2026-12-20', 'TST', cl, [0]), 'a peer named only in the options of another name\'s card does not count')
    fresh(3); DP.record_post('ALL: Which leg weights?', ['A', 'B'], 'cmsg_RW3', runs=RUNS, syms=[])
    ok(DP.unmatched_posts(None) and not DP.record_problems('2026-12-20', 'TST', cl, [0]), 'a card naming nothing is kept unattributed and ties only by question')
    fresh(4); DP.record_post('Is the revenue path? question right', ['A', 'B'], 'cmsg_RW4', runs=RUNS, syms=[])
    ok(DP.record_problems('2026-12-20', 'TST', cl, [0]), 'an unattributed card asking this card\'s question ties it')
    fresh(5); DP.record_post('TST: buyback as booked?', ['Keep', 'Add it back'], 'cmsg_RW5', runs=RUNS, syms=[('TST', 'prefix')])
    ok(DP.record_problems('2026-12-20', 'TST', cl, [0]), 'a prefixed card with no valuation word counts (no word gate)')
    # windows: carried from a base round; ended by a later round that dropped the card; a later round with no set ends nothing
    save(cl, '2026-12-10'); os.makedirs(os.path.join(RUNS, '2026-12-20', 'TST'), exist_ok=True)
    json.dump(dict(base='2026-12-10'), open(os.path.join(RUNS, '2026-12-20', 'TST', 'update.json'), 'w'))
    c0 = cl['judgment_calls_for_kilian'][0]
    ok(DP.card_window('2026-12-20', 'TST', c0) == ('2026-12-10', None), 'a carried card\'s window starts at its first round')
    ren = copy.deepcopy(cl); ren['judgment_calls_for_kilian'][0]['question'] = '2. Revenue path?'; save(ren, '2026-12-10')
    ok(DP.card_window('2026-12-20', 'TST', dict(c0, question='1. Revenue path?')) == ('2026-12-10', None), 'a renumbered carried card keeps its first round')
    save(cl, '2026-12-10')
    os.makedirs(os.path.join(RUNS, '2099-12-22', 'TST'), exist_ok=True)
    ok(DP.card_window('2026-12-10', 'TST', c0)[1] is None, 'a later round with no set yet ends nothing')
    dropped = base_set(); dropped['judgment_calls_for_kilian'] = dropped['judgment_calls_for_kilian'][1:]; save(dropped, '2099-12-22')
    ok(DP.card_window('2026-12-20', 'TST', c0) == ('2026-12-10', '2099-12-22'), 'the window ends (inclusive) on the round that dropped the card, fixed once it exists')
    fresh(6); DP.record_post('TST: buyback as booked?', ['Keep', 'Add it back'], 'cmsg_RW6', runs=RUNS, syms=[('TST', 'prefix')])
    ok(DP.record_problems('2026-12-20', 'TST', cl, [0]), 'a row inside the window still counts after a later round exists')
finally:
    DP.RUNS = _runs; DP._head_set = _hs; DP.set_sources(**F)

# ---- nightly: changed round sets with unproven new records are listed (and left out of the save); proven or unchanged ones are not
import subprocess as _sp
GR = tempfile.mkdtemp(); _g = lambda *a: _sp.run(['git', '-C', GR, '-c', 'safe.directory=*', '-c', 'user.name=t', '-c', 'user.email=t@t', *a], capture_output=True, text=True)
_g('init', '-q')
for sym_ in ('AAA', 'BBB'):
    pth = os.path.join(GR, 'valuation', 'runs', '2026-12-20', sym_, 'supervisor.json'); os.makedirs(os.path.dirname(pth), exist_ok=True)
    json.dump(base_set(), open(pth, 'w'))
_g('add', '-A'); _g('commit', '-qm', 'init')
un = base_set(); un['judgment_calls_for_kilian'][0].update(status='decided', decided=dict(by='Kilian (card tap)', card='cmsg_NOPE', chose='Mid x1.05'))
json.dump(un, open(os.path.join(GR, 'valuation', 'runs', '2026-12-20', 'AAA', 'supervisor.json'), 'w'))
fine = base_set(); fine['note'] = 'edited'
json.dump(fine, open(os.path.join(GR, 'valuation', 'runs', '2026-12-20', 'BBB', 'supervisor.json'), 'w'))
DP.set_sources(**dict(F, posts=os.path.join(T, 'none2.jsonl'))); server()
ok(DP.unproven_sets(GR) == ['valuation/runs/2026-12-20/AAA/supervisor.json'], 'nightly leaves out exactly the set with an unproven new record')
pth = os.path.join(GR, 'valuation', 'runs', '2026-12-21', 'CCC', 'supervisor.json'); os.makedirs(os.path.dirname(pth), exist_ok=True); json.dump(un, open(pth, 'w'))
ok(sorted(DP.unproven_sets(GR)) == ['valuation/runs/2026-12-20/AAA/supervisor.json', 'valuation/runs/2026-12-21/CCC/supervisor.json'], 'a set in a new, untracked round folder is listed too')
DP.set_sources(**F)

bad = [n for c, n in R if not c]
print(f'{len(R) - len(bad)}/{len(R)} passed'); sys.exit(1 if bad else 0)
