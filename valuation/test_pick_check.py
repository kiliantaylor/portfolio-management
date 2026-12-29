"""pick_check.py (RULES 49, Kilian 2026-12-10, INTC 11-24 pick). python3 test_pick_check.py"""
import copy, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
T = tempfile.mkdtemp(); os.environ['VAL_RUN_ROOT'] = os.path.join(T, 'runs'); os.environ['NO_PAGE_FETCH'] = '1'   # made-up links
sys.path.insert(0, HERE)
import pick_check as P
ROUND_DONE, P.round_done = P.round_done, lambda U, s: False   # the cases below are of one round's own mechanics; the last part tests what ends it

LAB = [f'Q{q} FY{y}' for y in (2026, 2027, 2028) for q in (1, 2, 3, 4)]
ENDS = [f'{y}-{m}' for y in (2026, 2027, 2028) for m in ('03-28', '06-27', '09-26', '12-26')]
GATED = [5052, 6262, 7318, 8415.7, 8415.7, 8715.7, 9587.3, 10458.8, 11330.4, 12202.0, 12202.0, 12202.0]
PICKED = [5052, 6262, 7318, 8415.7, 8100, 8500, 9300, 10100, 9688.8, 10434.1, 10434.1, 10434.1]
DER = ("the +40% substrate capacity phased in from Q3 FY27; Intel 3 constraint and the +40% substrate capacity mostly in H2 2027 [src 1].")


def S(q, der=DER, cards=()):
    return dict(sources=[dict(title='Intel Q3 2026 earnings call transcript', url='https://x', date='2026-10-30')],
                judgment_calls_for_kilian=list(cards),
                model=dict(reconciled_inputs=dict(quarters=dict(labels=LAB, ends=ENDS, actual=4),
                                                  drivers=[dict(id='dcai_rev', quarters=list(q), basis='estimate', derivation=der, source='[src 1]'),
                                                           dict(id='other', quarters=[1.0] * 12, basis='estimate', derivation='flat')])))


def put(U, s, S0, S1):
    rd = os.path.join(T, 'runs', U, s); os.makedirs(os.path.join(rd, 'gate'), exist_ok=True)
    json.dump(S0, open(os.path.join(rd, 'gate', 'supervisor_r1.json'), 'w')); json.dump(S1, open(os.path.join(rd, 'supervisor.json'), 'w'))
    return rd


def rules(U, s, recheck=True): return [i.split('|')[0] for i, _ in P.problems(U, s, recheck)]


# 1. the INTC 11-24 pick: FY2028 spread on a template shape, Q1 FY28 falls against the dated H2 2027 capacity
put('D1', 'INTC', S(GATED), S(PICKED))
r = rules('D1', 'INTC')
assert r.count('pick-dated-contradiction') == 1 and 'pick-recheck-missing' in r, r
assert [i for i, _ in P.problems('D1', 'INTC') if 'Q1 FY2028' in i], 'names the quarter'
# only the changed row needs a checker
assert sum(1 for i, _ in P.problems('D1', 'INTC') if i.startswith('pick-recheck-missing|driver dcai_rev')) == 1
assert not [i for i, _ in P.problems('D1', 'INTC') if 'driver other' in i]
# 2. a picked path that keeps the dated ramp passes the script (the checker still has to see it)
OK = [5052, 6262, 7318, 8415.7, 8100, 8500, 9300, 10100, 10400, 10600, 10800, 11000]
put('D2', 'INTC', S(GATED), S(OK))
assert rules('D2', 'INTC') == ['pick-recheck-missing'], rules('D2', 'INTC')
# 3. checker result recorded for the current values -> clean; a later change re-opens it
f = os.path.join(T, 'agent.json'); json.dump(dict(rows=[dict(row='driver dcai_rev', verdict='supported', statement='s', source='src 1', period='H2 2027', why='ramp kept')]), open(f, 'w'))
P.record('D2', 'INTC', f)
assert rules('D2', 'INTC') == [], rules('D2', 'INTC')
put('D2', 'INTC', S(GATED), S(OK[:-1] + [11100]))
assert rules('D2', 'INTC') == ['pick-recheck-missing']
# 4. checker says contradicts -> refused until a decided card names the hit
put('D3', 'INTC', S(GATED), S(OK))
json.dump(dict(rows=[dict(row='driver dcai_rev', verdict='contradicts', statement='s', source='src 1', period='H2 2027', why='x')]), open(f, 'w'))
P.record('D3', 'INTC', f)
(i, _), = P.problems('D3', 'INTC'); assert i.startswith('pick-recheck-failed'), i
put('D3', 'INTC', S(GATED), S(OK, cards=[dict(item='dcai_rev', pick_check=i, status='decided', card_id='cmsg_x')]))
assert rules('D3', 'INTC') == []
# an undecided card does not close it
put('D3', 'INTC', S(GATED), S(OK, cards=[dict(item='dcai_rev', pick_check=i, status='open', card_id='cmsg_x')]))
assert rules('D3', 'INTC') == ['pick-recheck-failed']
# 5. the script hit is closed only by a card naming its id (values hash included)
put('D4', 'INTC', S(GATED), S(PICKED))
hid = [i for i, _ in P.problems('D4', 'INTC') if i.startswith('pick-dated')][0]
put('D4', 'INTC', S(GATED), S(PICKED, cards=[dict(pick_check=hid, status='decided', card_id='cmsg_y')]))
assert 'pick-dated-contradiction' not in rules('D4', 'INTC')
# 6. a gate fix that deletes a date (INTC 12-09: 'H2 2027' -> '(no date given)'), with the path unchanged
put('D5', 'INTC', S(GATED), S(GATED, der=DER.replace('mostly in H2 2027', 'mostly (no date given)')))
assert rules('D5', 'INTC') == ['pick-date-dropped'], rules('D5', 'INTC')
put('D6', 'INTC', S(GATED), S(GATED, der=DER.replace(' in H2 2027', '')))
assert rules('D6', 'INTC') == ['pick-date-dropped'], rules('D6', 'INTC')
# a date changed to another period is not a drop (relative_dates.py judges whether it is right)
put('D7', 'INTC', S(GATED), S(GATED, der=DER.replace('H2 2027', 'H1 2028')))
assert rules('D7', 'INTC') == ['pick-recheck-missing'], rules('D7', 'INTC')  # the reworded dated sentence goes to the checker (build review 2026-12-21)
assert rules('D7', 'INTC', recheck=False) == [], rules('D7', 'INTC', False)
# 7. whole-year and source-name periods are not quarter timing; a step down placed in a half is honoured both ways
put('D8', 'INTC', S(GATED, der='server CPU units +30% in 2027; Q3 2026 call growth.'), S(PICKED, der='server CPU units +30% in 2027; Q3 2026 call growth.'))
assert rules('D8', 'INTC', recheck=False) == [], rules('D8', 'INTC', False)
DN = 'the Fab 28 hit ends: revenue headwind in H1 2027 from the moratorium.'
G2 = [5052, 6262, 7318, 8415.7, 8000, 7900, 8500, 9000, 9500, 10000, 10500, 11000]
P2 = [5052, 6262, 7318, 8415.7, 8600, 8700, 8800, 9000, 9500, 10000, 10500, 11000]
put('D9', 'INTC', S(G2, der=DN), S(P2, der=DN))
assert 'pick-dated-contradiction' in rules('D9', 'INTC', False), rules('D9', 'INTC', False)
# 8. no gate snapshot: nothing to compare (a round not gated yet is refused by the clean-audit check instead)
os.makedirs(os.path.join(T, 'runs', 'D0', 'X'), exist_ok=True); json.dump(S(GATED), open(os.path.join(T, 'runs', 'D0', 'X', 'supervisor.json'), 'w'))
assert P.problems('D0', 'X') == []
# 9. refuse exits with the RULES 49 message
try: P.refuse('D1', 'INTC', 'finish'); raise AssertionError('not refused')
except SystemExit as e: assert 'RULES 49' in str(e) and 'pick_check' in str(e)
# 10. record refuses a row that did not change or a bad verdict
json.dump(dict(rows=[dict(row='driver other', verdict='supported', why='x')]), open(f, 'w'))
try: P.record('D1', 'INTC', f); raise AssertionError('not refused')
except SystemExit as e: assert 'not a row changed' in str(e)
# 11. name_update.py wires it into finish/fix and gate rounds >= 2
src = open(os.path.join(HERE, 'name_update.py')).read()
assert "last_step.refuse(U, s, bef, ('tail',))" in src.split('def _finish_tail')[1], '_finish_tail (finish and fix) judges it'
import last_step; assert any(c['fn'] is last_step.pick_recheck and c['when'] == 'tail' for c in last_step.CHECKS)
assert 'pick_check.dropped' in src.split('def gate(')[1].split('def sheet_host')[0], 'gate round >= 2 refuses a deleted date'
# 12. RULES 51 seasonality (ABT / COHR 2026-12-10): the seasonal reading only drops hits. Filed Q2 and Q4 fall; at Q4 FY2027 the gated
# path falls with y/y growth rising (seasonal) and the new path falls with y/y growth falling: the raw move is unchanged, so no hit
G12 = [100, 90, 100, 90, 110, 100, 112, 110, 120, 125, 130, 135]
N12 = [100, 90, 100, 90, 110, 100, 112, 99, 120, 125, 130, 135]
put('D12', 'COHR', S(G12), S(N12))
assert 'pick-dated-contradiction' not in rules('D12', 'COHR', recheck=False), rules('D12', 'COHR', recheck=False)
# the ABT form: filed Q4 -> Q1 rises; a new Q1 rise with y/y growth falling has no direction, so it does not reverse a gated fall
assert P._sdir([675, 755, 705, 730, 788, 861, 873, 931.5, 941.6], 8, [f'Q{q} FY{y}' for y in (2025, 2026, 2027) for q in (1, 2, 3, 4)], 8) == 0
# the brief names each script finding by the id the recorder reads, and gives the "refutes" format (2026-12-14 T hi_arpu)
put('DB', 'INTC', S(GATED), S(PICKED))
_ids = [i for i, _ in P.problems('DB', 'INTC', recheck=False) if i.startswith('pick-dated-contradiction|')]
assert _ids, 'fixture must carry a dated hit'
P.brief('DB', 'INTC')
_b = open(os.path.join(T, 'runs', 'DB', 'INTC', 'gate', 'brief_pick_check.md')).read()
assert all(i in _b for i in _ids), 'brief must list every dated hit by id'
assert '"refutes": [{"hit"' in _b, 'brief must give the refutes format'
# 13. Kilian 2026-12-14 CRDO "WHY IS IT A CARD THEN STOP DOING THIS": a hit fixed on filed data, or a sweep booking its middle, is
# closed by the thread (no card) unless an option moves the target over 5% or it is a method change
def SC(cards):
    x = S(OK, cards=cards); x['sources'].append(dict(title='Credo Form 10-Q for the quarter ended 2026-10-31', url='https://www.sec.gov/x', date='2026-12-02'))
    return x
def CARD(i, fe=(-0.39, -1.43, 0.64), src=('src 2',), q='How much of the rest counts?', booked='Low'):
    return dict(item='dcai_rev', pick_check=i, status='open', question=q,
                options=[dict(label=l, fv_effect_pct=e, sources=list(src), reasoning='r', booked=(l == booked) or None) for l, e in zip(('Mid', 'Low', 'High', 'Extra'), fe)])
json.dump(dict(rows=[dict(row='driver dcai_rev', verdict='contradicts', statement='s', source='src 1', period='H2 2027', why='x')]), open(f, 'w'))
def setup(card):
    put('D13', 'INTC', S(GATED), S(OK)); P.record('D13', 'INTC', f)
    (i, _), = P.problems('D13', 'INTC'); put('D13', 'INTC', S(GATED), SC([card(i)])); return i
def refused(basis, pick, card, why='rebuilt from the three filed 10-Q quarters of customer share', want=''):
    setup(card)
    try: P.close('D13', 'INTC', 0, basis, pick, why); return ''
    except SystemExit as e: assert 'stays a card' in str(e) or 'REFUSED' in str(e), e; assert want in str(e), (want, str(e)); return str(e)
assert refused('filed', 'Low', CARD) == '' and rules('D13', 'INTC') == [], 'filed-data fix closes the hit'
_c = json.load(open(os.path.join(T, 'runs', 'D13', 'INTC', 'supervisor.json')))['judgment_calls_for_kilian'][0]
assert _c['status'] == 'decided' and _c['card_id'] == P.STANDING_1214 and _c['decided']['basis'] == 'filed'
assert refused('sweep', 'Mid', CARD) == '' and rules('D13', 'INTC') == [], 'sweep middle closes the hit'
refused('filed', 'High', CARD, want='booked option')                              # filed basis books the fix as built, no cherry-pick
# a card the thread could close is flagged by judgment_check (zero_move.problems) with the close command
setup(CARD); import zero_move as ZM
_v = [v for v in ZM.problems('D13', 'INTC', trace_it=False) if v['rule'] == 'closable-pick-card']
assert _v and 'pick_check.py close' in _v[0]['why'], _v
setup(lambda i: CARD(i, fe=(-0.39, -6.2, 0.64)))
assert not [v for v in ZM.problems('D13', 'INTC', trace_it=False) if v['rule'] == 'closable-pick-card'], 'a 5%+ option stays a card'
refused('sweep', 'Low', CARD, want='middle')                                        # not the middle
refused('sweep', 'Mid', lambda i: CARD(i, fe=(-0.39, -1.43, 0.64, 1.0)), want='odd')  # no single middle
refused('filed', 'Low', lambda i: CARD(i, src=('src 1',)), want='SEC filing')         # src 1 is a call transcript
refused('filed', 'Low', lambda i: CARD(i, fe=(-0.39, -6.2, 0.64)), want='5.0%')       # a big move is Kilian's
refused('sweep', 'Mid', lambda i: CARD(i, q='Which valuation method for the leg?'), want='method')
refused('filed', 'Low', lambda i: CARD(i), why='short', want='--why')
refused('filed', 'Low', lambda i: CARD('pick-recheck-failed|driver dcai_rev|0000000000'), want='not an open')
assert rules('D13', 'INTC') == ['pick-recheck-failed'], 'a refused close leaves the hit open'
try: P.refuse('D13', 'INTC', 'finish'); raise AssertionError('not refused')
except SystemExit as e: assert 'pick_check.py close' in str(e), 'refuse names the close route'
# 14. what a brief asks (2026-12-22, Credo: eight re-checks of a 577 KB file, 36 minutes): only rows with no ruling on what they say now
def G(U, n): return os.path.join(T, 'runs', U, 'INTC', 'gate', n)
def gone(U, *names):
    for x in names:
        if os.path.exists(G(U, x)): os.remove(G(U, x))
    P.brief(U, 'INTC'); return [os.path.exists(G(U, x)) for x in names]
FIG, DAT = 'brief_pick_check.md', 'brief_pick_check_dates.md'
def ans(U, name, verdict='supported', statement='', refutes=()):
    t = open(G(U, name)).read(); bid = t.split('"brief": "')[1].split('"')[0]; rows = json.load(open(G(U, 'pick_check_briefs.json')))[bid]
    json.dump(dict(brief=bid, rows=[dict(row=k, verdict=verdict, statement=statement, why='w', refutes=[dict(hit=h, why='y') for h in refutes]) for k in rows]), open(f, 'w'))
    P.record(U, 'INTC', f); return list(rows)
def wrong(fn, want):
    try: fn(); raise AssertionError('not refused: ' + want)
    except SystemExit as e: assert want in str(e), (want, str(e))
LOST = 'Oregon ramps in H1 2028. Fab costs are 12.5 a unit.'
put('E1', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER + ' Fab costs are 12.5 a unit.'))
assert gone('E1', FIG, DAT) == [True, True], 'figures and dates go to two readers'
assert ans('E1', FIG) == ['driver dcai_rev'] and ans('E1', DAT) == ['date|driver dcai_rev'] and rules('E1', 'INTC') == []
assert gone('E1', FIG, DAT) == [False, False], 'nothing open: no file'
put('E1', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER + ' Fab costs are 14.0 a unit.'))   # another figure, same sentence
assert rules('E1', 'INTC') == [] and gone('E1', FIG, DAT) == [False, False], 'other words round the same figures: neither reads again (Vistra 2026-12-29)'
put('E1', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER))                                  # an unrelated sentence removed
assert rules('E1', 'INTC') == [], rules('E1', 'INTC')
put('E1', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER + ' Oregon ramps soon.'))          # a new sentence
assert rules('E1', 'INTC') == ['pick-recheck-missing'] and gone('E1', FIG, DAT) == [False, True]
_t = open(G('E1', DAT)).read(); assert 'ruled before: supported: w' in _t and '- Oregon ramps soon\n' in _t, _t
wrong(lambda: ans('E1', DAT, statement='Oregon ramps in H2 2029'), 'not a sentence of the current texts')
ans('E1', DAT, 'contradicts'); assert rules('E1', 'INTC') == ['pick-recheck-failed'] and gone('E1', DAT) == [True], 'an open failure stays listed'
put('E1', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER)); assert rules('E1', 'INTC') == ['pick-recheck-missing'], 'a ruling that is not supported holds only for the same text'
# the sentence a ruling rests on: gone, the row is read in full again; a later short reading keeps it, and the sentences of every round count
NOW = ' Oregon ramps in H1 2029.'
put('E2', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER + NOW)); P.brief('E2', 'INTC'); ans('E2', FIG); ans('E2', DAT, statement='Oregon ramps in H1 2029.')
put('E2', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER + NOW + ' More fabs later.')); P.brief('E2', 'INTC'); ans('E2', DAT)
put('E2', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER + NOW + ' Two more.')); P.brief('E2', 'INTC')
_t = open(G('E2', DAT)).read(); assert _t.split('new sentences since:')[1].split('the texts')[0].strip() == '- Two more', 'round three knows the sentences of round one'
ans('E2', DAT); put('E2', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER + ' Two more.')); assert rules('E2', 'INTC') == ['pick-recheck-missing']
P.brief('E2', 'INTC'); assert 'ruled before' not in open(G('E2', DAT)).read().split('## date|')[1], 'read in full'
# a quarter in a form the date reader does not know, or a whole number, is another sentence (AVGO "shipments 1Q28")
put('E9', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER + ' Oregon shipments 1Q28. It costs $1,019.2 or 40%. Two lines at H2.')); P.brief('E9', 'INTC'); ans('E9', FIG); ans('E9', DAT, statement=['Oregon shipments 1Q28', 'Two lines at H2'])
for a, z, want in (('1Q28', '4Q28', 1), ('Two lines', '3 lines', 1), ('$1,019.2 or 40%', '$998.4 or 41.5%', 0), (' Two lines at H2.', '', 1), (' It costs $1,019.2 or 40%.', '', 0)):
    put('E9', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=(DER + ' Oregon shipments 1Q28. It costs $1,019.2 or 40%. Two lines at H2.').replace(a, z)))
    assert rules('E9', 'INTC') == ['pick-recheck-missing'] * want, (a, z, rules('E9', 'INTC'))
# another dated sentence lost: in full, even with no new sentence
put('E3', 'INTC', S(GATED, der=DER + ' ' + LOST + ' Arizona opens in Q3 FY28.'), S(OK, der=DER + ' Arizona opens in Q3 FY28.')); P.brief('E3', 'INTC'); ans('E3', FIG); ans('E3', DAT)
put('E3', 'INTC', S(GATED, der=DER + ' ' + LOST + ' Arizona opens in Q3 FY28.'), S(OK, der=DER)); assert rules('E3', 'INTC') == ['pick-recheck-missing']
P.brief('E3', 'INTC'); _t = open(G('E3', DAT)).read().split('## date|')[1]; assert 'Arizona opens in Q3 FY28' in _t and 'ruled before' not in _t
# a figure row: text or source title changed is not read again; an unrefuted finding keeps it listed
put('E4', 'INTC', S(GATED), S(OK)); P.brief('E4', 'INTC'); ans('E4', FIG); X = S(OK); X['sources'][0]['title'] = 'Intel 10-Q'; put('E4', 'INTC', S(GATED), X)
assert rules('E4', 'INTC') == [] and gone('E4', FIG) == [False]
put('E5', 'INTC', S(GATED), S(PICKED)); P.brief('E5', 'INTC'); ans('E5', FIG); assert rules('E5', 'INTC') == ['pick-dated-contradiction'] and gone('E5', FIG) == [True]
ans('E5', FIG, refutes=[i for i, _ in P.problems('E5', 'INTC')]); assert rules('E5', 'INTC') == [] and gone('E5', FIG) == [False]
# an answer is kept for the figures the checker was shown; the row is open again when they moved since by more than the small line. A file that names no brief is refused
put('E6', 'INTC', S(GATED), S(OK)); P.brief('E6', 'INTC'); put('E6', 'INTC', S(GATED), S(OK[:-1] + [11100]))
assert ans('E6', FIG) and rules('E6', 'INTC') == ['pick-recheck-missing']
import step_check as _SC; _st, _asked = _SC.stands, []   # a small fix after the ruling (Kilian 2026-12-29, the narrow fix exemption): step_check.stands measures it, tested there
_SC.stands = lambda U, s, S1, was: _asked.append(was) or set(was)
assert rules('E6', 'INTC') == [] and gone('E6', FIG) == [False] and list(_asked[0]) == ['driver dcai_rev'] and _asked[0]['driver dcai_rev']['quarters'][-1] == OK[-1], (_asked, 'measured from what the checker saw')
put('E6', 'INTC', S(GATED), S(PICKED)); assert 'pick-dated-contradiction' in rules('E6', 'INTC'), "the script's own findings are worked out on the new figures all the same"
_SC.stands = _st; put('E6', 'INTC', S(GATED), S(OK[:-1] + [10777])); P.brief('E6', 'INTC'); ans('E6', FIG, 'contradicts'); put('E6', 'INTC', S(GATED), S(OK[:-1] + [11100])); _SC.stands = lambda U, s, S1, was: set(was); assert rules('E6', 'INTC') == ['pick-recheck-missing'], 'only a supported one is carried'; _SC.stands = _st
_p = P._plain; assert _p('at 8.4x and $153 on 1,108 MW') == _p('at 8.6x and $155 on 1,120 MW') and _p('in 2027') != _p('in 2028') and _p('Q1 FY28') != _p('Q2 FY28') and _p('3 lines') != _p('4 lines'), 'a multiple or an amount is no other sentence, a date or a count is (Vistra, 12-29)'
json.dump(dict(rows=[dict(row='driver dcai_rev', verdict='supported', why='w')]), open(f, 'w')); wrong(lambda: P.record('E6', 'INTC', f), 'needs "brief"')
# a text shown under two rows is printed once, and never cut
LONG = 'Fab costs are flat. ' * 200 + 'The last words.'
def two(q, der, last=''):
    x = S(q, der=der); x['model']['reconciled_inputs']['drivers'][1].update(quarters=[1.0] * 4 + [q[4]] * 8, derivation=der + last); return x
put('E7', 'INTC', two(GATED, LONG + ' Oregon ramps in H1 2028.'), two(OK, LONG)); P.brief('E7', 'INTC')
_t = open(G('E7', DAT)).read(); assert _t.count('The last words') == 1 and '[same text as under date|driver dcai_rev, driver dcai_rev derivation]' in _t, _t[-600:]
# the nightly list: rows nobody has read since the last review, a live round whose reviewed copy is gone; a read row is not listed (2026-12-22)
def live(U, s, at=None): p = os.path.join(P.RUNS, U, s, 'result.json'); os.makedirs(os.path.dirname(p), exist_ok=True); json.dump(dict(research_leg=dict(set_file=f'runs/{at or U}/{s}/supervisor.json')), open(p, 'w'))
_ids = lambda n: [h['id'] for k, v in P.sweep(write=False).items() if k.split()[0] == n for h in v['hits']]
put('2026-11-20', 'ZZA', S(GATED), S(OK)); live('2026-11-20', 'ZZA'); assert _ids('ZZA') == ['pick-recheck-unread|ZZA'], _ids('ZZA')
assert 'driver dcai_rev' in P.sweep(write=False)['ZZA']['hits'][-1]['msg']
P.brief('2026-11-20', 'ZZA'); t = open(os.path.join(P.RUNS, '2026-11-20', 'ZZA', 'gate', FIG)).read(); bid = t.split('"brief": "')[1].split('"')[0]
json.dump(dict(brief=bid, rows=[dict(row='driver dcai_rev', verdict='supported', why='w')]), open(f, 'w')); P.record('2026-11-20', 'ZZA', f); assert _ids('ZZA') == [], _ids('ZZA')
os.makedirs(os.path.join(P.RUNS, '2026-11-20', 'ZZB')); json.dump(S(OK), open(os.path.join(P.RUNS, '2026-11-20', 'ZZB', 'supervisor.json'), 'w')); live('2026-12-21', 'ZZB', '2026-11-20')
assert _ids('ZZB') == ['pick-recheck-nocopy|ZZB']  # the newest result reads the older round
P.brief('2026-11-20', 'ZZB'); g = lambda n: os.path.join(P.RUNS, '2026-11-20', 'ZZB', 'gate', n); t = open(g(FIG)).read(); bid = t.split('"brief": "')[1].split('"')[0]
assert '## driver other' in t and '## driver dcai_rev' in t and 'no reviewed copy left' in t  # every estimate row, not only a changed one
both = [dict(row=k, verdict='supported', why='w') for k in ('driver dcai_rev', 'driver other')]
bad = [dict(both[0], verdict='contradicts', why='the call says otherwise')]
for rows, left in ((bad, ['pick-recheck-failed|driver dcai_rev', 'pick-recheck-nocopy|ZZB']), (both[1:], ['pick-recheck-failed|driver dcai_rev']), (both[:1], [])):  # a failed row stays named, and no copy is saved over it
    assert not os.path.exists(g('supervisor_r0.json')); json.dump(dict(brief=bid, rows=rows), open(f, 'w')); P.record('2026-11-20', 'ZZB', f); assert ['|'.join(i.split('|')[:2]) for i in _ids('ZZB')] == left, _ids('ZZB')
X = S(OK[:-1] + [11111]); json.dump(X, open(os.path.join(P.RUNS, '2026-11-20', 'ZZB', 'supervisor.json'), 'w')); assert _ids('ZZB') == ['pick-recheck-unread|ZZB']  # compared with what was read
put('2026-11-20', 'ZZC', S(GATED), S(OK)); os.remove(os.path.join(T, 'runs', '2026-11-20', 'ZZC', 'gate', 'supervisor_r1.json')); live('2026-11-20', 'ZZC'); P.brief('2026-11-20', 'ZZC')
g = lambda n: os.path.join(P.RUNS, '2026-11-20', 'ZZC', n); bid = open(g('gate/' + FIG)).read().split('"brief": "')[1].split('"')[0]
json.dump(dict(brief=bid, rows=both[:1]), open(f, 'w')); P.record('2026-11-20', 'ZZC', f)
X = S(OK, der=DER + ' A sentence nobody read.'); json.dump(X, open(g('supervisor.json'), 'w')); json.dump(dict(brief=bid, rows=both[1:]), open(f, 'w')); P.record('2026-11-20', 'ZZC', f)
assert _ids('ZZC') == ['pick-recheck-nocopy|ZZC'] and not os.path.exists(g('gate/supervisor_r0.json'))  # its text changed after its ruling: read again before the copy is saved
X['judgment_calls_for_kilian'] = [dict(item='DCAI', options=[dict(label='a', booked=True, fv_effect_pct=0.0)])]; json.dump(X, open(g('supervisor.json'), 'w')); json.dump(dict(brief=bid, rows=[dict(both[0], verdict='contradicts', why='the call says otherwise')]), open(f, 'w'))
_seen = []; _c = P.closable; P.closable = lambda c, b, p, src, ids: _seen.append(ids) or 'stop here'
try: P.close('2026-11-20', 'ZZC', 0, 'filed', 'a', 'x')
except SystemExit: pass
P.closable = _c; assert any(i.startswith('pick-recheck') for i in _seen[0]), _seen  # its rows can be settled by a card, copy or not
json.dump(dict(model=dict(reconciled_inputs=dict(note='old form'))), open(g('supervisor.json'), 'w')); assert _ids('ZZC') == ['pick-recheck-nocopy|ZZC']  # a form not read here stays listed (BE)
# two answers recorded at the same moment both stay
import multiprocessing as mp
put('E8', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER)); P.brief('E8', 'INTC'); _n = 0
for name in (FIG, DAT):
    t = open(G('E8', name)).read(); bid = t.split('"brief": "')[1].split('"')[0]; _n += 1
    json.dump(dict(brief=bid, rows=[dict(row=k, verdict='supported', statement='', why='w') for k in json.load(open(G('E8', 'pick_check_briefs.json')))[bid]]), open(f'{f}{_n}', 'w'))
_l = P._load
def slow(rd, n):
    d = _l(rd, n)
    if n == 'pick_check.json': import time; time.sleep(0.5)  # source: only widens the gap between read and write in this test
    return d
P._load = slow; ps = [mp.get_context('fork').Process(target=P.record, args=('E8', 'INTC', f'{f}{i}')) for i in (1, 2)]; [x.start() for x in ps]; [x.join() for x in ps]; P._load = _l
assert rules('E8', 'INTC') == [], rules('E8', 'INTC')
# an old decision with a new hit's id written on it closes nothing; one decided since, or left as it was, does
_c = lambda i, st='decided': dict(judgment_calls_for_kilian=[dict(item='x', card_id='cmsg_1', status=st, pick_check=i)])
assert P._decided(_c('b'), _c('a')) == set() and P._decided(_c('a'), _c('a')) == {'a'} and P._decided(_c('b'), _c('a', 'open')) == {'b'} and P._decided(_c('b')) == {'b'}
# one round of checkers, then done (Kilian 2026-12-29: "i told you one round and done what is this")
import step_check as SC; P.round_done = ROUND_DONE; SC.since = lambda U, s: '2026-12-01'; SC.stands = lambda U, s, S1, was: set(); SC.on_page = lambda *a: True
put('O1', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK, der=DER)); P.brief('O1', 'INTC'); ans('O1', FIG); assert not P.round_done('O1', 'INTC'), 'the dates are still out'
ans('O1', DAT); assert P.round_done('O1', 'INTC') and rules('O1', 'INTC') == []
put('O1', 'INTC', S(GATED, der=DER + ' ' + LOST), S(OK[:-1] + [15000], der=DER + ' Oregon ramps soon.')); assert rules('O1', 'INTC') == [] and gone('O1', FIG, DAT) == [False, False], 'other figures and a new sentence: no second round'
put('O1', 'INTC', S(GATED), S(PICKED)); assert 'pick-dated-contradiction' in rules('O1', 'INTC'), "the script's own findings stay"
SC.since = lambda U, s: '2099'; assert not P.round_done('O1', 'INTC'), 'the next build has its own round'; SC.since = lambda U, s: '2026-12-01'
put('O2', 'INTC', S(GATED), S(OK)); P.brief('O2', 'INTC'); ans('O2', FIG, 'contradicts'); assert rules('O2', 'INTC') == ['pick-recheck-failed'], 'what it found stays open'
put('O2', 'INTC', S(GATED), S(OK[:-1] + [15000])); assert rules('O2', 'INTC') == [], 'mended: nobody reads it again'; SC.stands = lambda U, s, S1, was: set(was); assert rules('O2', 'INTC') == ['pick-recheck-failed'], 'a nudge is no mend'
_x = S(OK); _x['model']['reconciled_inputs']['after_reading'] = [dict(input='driver dcai_rev', finding='w', why='y', source='https://x', words='w')]; put('O2', 'INTC', S(GATED), _x); assert rules('O2', 'INTC') == [], 'answered with its source'
put('O3', 'INTC', S(GATED), S(PICKED)); P.brief('O3', 'INTC'); ans('O3', FIG, refutes=[i for i, _ in P.problems('O3', 'INTC') if 'contradiction' in i]); put('O3', 'INTC', S(GATED), S(PICKED[:-1] + [10500])); assert rules('O3', 'INTC') == [], 'a finding its reader refuted stays refuted'
print('test_pick_check: ok')
# 27. a nudge of the set in use asks for nobody, whatever its older rulings kept (Nvidia 2026-12-29: two readers for a 0.07% change)
U5 = '2026-01-05'; LIVE = S(GATED[:-1] + [15000], der=DER); P._in_use = lambda U, s: LIVE; SC.since = lambda U, s: '2099'; SC.held = lambda S, s, *a: {f"driver {d['id']}": d['quarters'] for d in S['model']['reconciled_inputs']['drivers']}
SC.scope = lambda a, b, s, H=None: [k for k, v in SC.held(b, s).items() if SC.held(a, s)[k] != v]; SC._raw = lambda S, k, H=None: SC.held(S, '')[k]; small = [True]; SC.stands = lambda U, s, S1, was: set(was) if small[0] else set()
N = lambda x: S(GATED[:-1] + [x], der=DER)
put(U5, 'INTC', S(GATED), LIVE); assert rules(U5, 'INTC') == [], 'what the set in use holds is not asked about again'
put(U5, 'INTC', S(GATED), N(15001)); assert rules(U5, 'INTC') == [], 'nor for a nudge of it'
small[0] = False; assert rules(U5, 'INTC') == ['pick-recheck-missing'], 'a real change is read'; small[0] = True
P._save(os.path.join(T, 'runs', U5, 'INTC', 'gate', 'pick_check.json'), dict(rows={'driver dcai_rev': dict(verdict='contradicts', why='x', hash=P._h(LIVE['model']['reconciled_inputs']['drivers'][0]['quarters']))}))
i1 = [i for i, _ in P.problems(U5, 'INTC')]; put(U5, 'INTC', S(GATED), LIVE); assert i1 == [i for i, _ in P.problems(U5, 'INTC')] and len(i1) == 1, 'what was found wrong stays found, under the same name'
SC.past = lambda U, s: [S(GATED), LIVE]; assert P.remember(U5, 'INTC') == ['driver dcai_rev'] and P._load(os.path.join(T, 'runs', U5, 'INTC'), 'pick_check.json')['rows']['driver dcai_rev']['held'] == LIVE['model']['reconciled_inputs']['drivers'][0]['quarters'] and P.remember(U5, 'INTC') == []
print('test_pick_check: the set in use ok')
# 28. every reader a fix asks for starts in the first batch (Nvidia 2026-12-29: the changed figures and dates went out as a second one)
SC.since = lambda U, s: '2026-12-01'; over = [False]; SC.round_done = lambda U, s: over[0]; P._in_use = lambda U, s: None; SC._raw = lambda *a: None
put('Z1', 'INTC', S(GATED), S(OK)); assert [i.split('|')[0] for i, _ in P.asks('Z1', 'INTC')] == ['pick-recheck-missing']
over[0] = True; assert P.round_done('Z1', 'INTC') and P.asks('Z1', 'INTC') == [] and rules('Z1', 'INTC') == [], 'the others have answered and nothing was asked here: no second batch'
over[0] = False; assert len(P.brief('Z1', 'INTC')) == 1; over[0] = True; assert not P.round_done('Z1', 'INTC') and P.asks('Z1', 'INTC'), 'a reader sent out is waited for'
live = os.path.join(T, 'live'); P.HERE, here = live, P.HERE; os.makedirs(os.path.join(live, 'runs', 'Z2', 'INTC', 'gate')); json.dump(S(GATED), open(os.path.join(live, 'runs', 'Z2', 'INTC', 'gate', 'supervisor_r1.json'), 'w'))
os.makedirs(os.path.join(T, 'runs', 'Z2', 'INTC')); json.dump(S(OK), open(os.path.join(T, 'runs', 'Z2', 'INTC', 'supervisor.json'), 'w')); over[0] = False
assert P.asks('Z2', 'INTC') == []; P.draft_base('Z2', 'INTC'); assert len(P.asks('Z2', 'INTC')) == 1, 'a draft without the reviewed copy is compared with the live one'; P.HERE = here
print('test_pick_check: the first batch ok')
