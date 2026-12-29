"""relative_dates.py (RULES 47, Kilian 2026-12-10, INTC Oregon Intel 3). python3 test_relative_dates.py"""
import copy, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import relative_dates as R

LAB = [f'Q{q} FY{y}' for y in (2025, 2026, 2027, 2028) for q in (1, 2, 3, 4)]
INTC = dict(quarters=dict(labels=LAB, ends=[f'{y}-{m}' for y in (2025, 2026, 2027, 2028) for m in ('03-29', '06-28', '09-27', '12-27')]))
NV_LAB = [f'Q{q} FY{y}' for y in (2026, 2027, 2028) for q in (1, 2, 3, 4)]
NVDA = dict(quarters=dict(labels=NV_LAB, ends=['2025-04-27', '2025-07-27', '2025-10-26', '2026-01-25', '2026-04-26', '2026-07-26',
                                                '2026-10-25', '2027-01-31', '2027-05-02', '2027-08-01', '2027-10-31', '2028-01-30']))


def rules(t, RI=INTC, src=None):
    return [p[0] for r in R.scan(t, R.Cal(RI), src) for p in r['problems']]


Q = "Lip-Bu Tan (CEO) plans 'in the second half of next year to be in the production'"
assert rules(Q + " (said 2026-10-29, so H2 2027).") == [], 'the correct resolution passes'
assert rules(Q + " (said 2026-10-29: H2 2028).") == ['relative-date-wrong'], 'a wrong year is refused'
assert rules(Q + " (said 2026-10-29).") == ['relative-date-unresolved'], 'no period written'
assert rules(Q + " (no date given).") == ['relative-date-deleted'], 'gatefix_1209 deleted the date'
assert rules(Q + ".") == ['relative-date-undated']
assert rules(Q + " [src 1].", src=[dict(title='Intel Q3 2026 call', date='2026-10-29')]) == ['relative-date-unresolved'], 'src date used'
assert rules(Q + " (said 2026-10-29: H2 2027), so the step lands in Q3 FY2028.") == ['relative-date-placement'], 'the INTC miss'
assert rules(Q + " (said 2026-10-29: H2 2027); the wafer-to-product cycle takes one to two quarters, so the step lands in Q1 FY2028.") == [], 'stated lag'
assert rules(Q + " (said 2026-10-29: H2 2027); the wafer-to-product cycle takes one to two quarters, so the step lands in Q3 FY2028.") == ['relative-date-placement']
assert rules(Q + ", next year being 2027 (2026-10-29).") == [], 'year-level resolution of the phrase'
# the CFO's implicit year: Oct-2026 'back half of the year' = H2 2027 (H2 2026 was under way)
B = "'a lot of that doesn't hit until the back half of the year' (Zinsner, CFO, 2026-10-29: H2 {})"
assert rules(B.format(2027)) == [] and rules(B.format(2026)) == ['relative-date-wrong']
assert rules("capacity in H2 2027 ('a lot of that doesn't hit until the back half of the year', Zinsner, CFO, 2026-10-29)") == [], 'period before the quote'
# fiscal calendar: NVDA FY2028 = Feb 2027 - Jan 2028; 'next year' on 2026-11-19 is 2027 or FY2028, never FY2029
for ann, ok in (('FY2028', True), ('2027', True), ('FY2029', False), ('2028', False)):
    assert (rules(f"Rubin 'next year' (said 2026-11-19: {ann}).", NVDA) == []) == ok, ann
# earnings-call quarters: on an Aug-20 call 'this quarter' is the reported or the current quarter, 'next quarter' the guided one
assert rules("'we added people this quarter' (said 2026-08-20: Q2 FY2027)", NVDA) == []
assert rules("'next quarter' (said 2026-08-20: Q3 FY2027)", NVDA) == []
assert rules("'next quarter' (said 2026-08-20: Q1 FY2028)", NVDA) == ['relative-date-wrong']
# not a relative date: the quote names the year; a period naming a source is not an annotation
assert rules("'about 10GW by year-end 2027' [src 1]", src=[dict(date='2026-10-13')]) == []
assert rules("'roughly a quarter of our business next year' (Kress, CFO, Q2 FY27 call, 2026-08-26)", NVDA) == ['relative-date-unresolved']
# history text is not checked
assert rules("BEFORE: 'next year' (said 2026-10-29: 2031)") == []
# fix step: a resolved date dropped or changed
S0 = dict(model=dict(reconciled_inputs=dict(INTC, drivers=[dict(id='d', derivation=Q + " (said 2026-10-29: H2 2027).")])), sources=[])
S1 = copy.deepcopy(S0); S1['model']['reconciled_inputs']['drivers'][0]['derivation'] = Q + " (no date given)."
assert R.fix_findings(S0, S1) and not R.fix_findings(S0, copy.deepcopy(S0))
assert R.model_problems(S1['model']['reconciled_inputs'])[0]['rule'] == 'relative-date-deleted'
# annotate: a quote repeated in one text, the first copy already resolved, gets its period on the unresolved copy, once
Q2 = "'the second half of next year'"
S2 = dict(model=dict(reconciled_inputs=dict(INTC, drivers=[dict(id='d', derivation=f"Tan: {Q2} (said 2026-10-29: H2 2027); again {Q2}; end.")])), sources=[])
assert R.annotate(S2, [('second half of next year', 'said 2026-10-29: H2 2027')]) == 1
d2 = S2['model']['reconciled_inputs']['drivers'][0]['derivation']
assert d2.count('(said 2026-10-29: H2 2027)') == 2 and '(said 2026-10-29: H2 2027) (said' not in d2, d2
# a year followed by a comma or a full stop is read (AVGO 10-29 round '~20 GW in 2028,', GOOGL 10-06 round 'lands mostly in 2027,'
# were skipped); a figure is not a year
per = lambda t: [m.group(0).strip() for m in R.PER.finditer(t) if R.period(m, R.Cal(INTC))]
for end in (',', '.', ', 9 sites', '. Then', ';', ')', ''):
    for p in ('2028', 'FY2028', 'H2 2028', 'Q4 2028', 'late 2028', "Q4'28", 'second half of 2028', '2028 H2'):
        assert per(f'~20 GW in {p}{end}') == [p], (p, end)
for t in ('2028.5 MW', '2,028 units', '2028,500', '$2028,', '2028-03-01,', '20281,'):
    assert per(t) == [], t
assert rules(Q + " (said 2026-10-29: H2 2027), so the step lands in 2029, after the ramp.") == ['relative-date-placement'], 'a wrong year before a comma'
assert rules(Q + " (said 2026-10-29: H2 2027), so the step lands in 2027, before the ramp.") == [], 'the right year before a comma'
import pick_check
D0, D1 = [dict(model=dict(reconciled_inputs=dict(INTC, drivers=[dict(id='d', derivation=x)])))
          for x in ('The new capacity lands mostly in 2027, with the rest later.', 'The new capacity lands mostly, with the rest later.')]
assert [h['rule'] for h in pick_check.dropped(D0, D1)] == ['pick-date-dropped'], 'a deleted year before a comma'
# a hyphen between the part and its year, a figure after a quarter, and the quarter after its year (coordinator 2026-12-21, every
# form taken from saved models): (text, periods read)
for t, want in (("on the Q4-2026 outlook", ['Q4 FY2026']), ('its H2-2026 ratio', ['H2 2026']), ('by end-2026.', ['end 2026']), ('Q3-26 ran', ['Q3 FY2026']),
                ('moves from Q3-27..Q2-28', ['Q3 FY2027', 'Q2 FY2028']), ('Q1/Q2/Q3-2026 releases', ['Q1-Q3 FY2026']),
                ('(https://x.com/transcripts/709642-q3-2026/)', []), ('https://x.com/META-Q3-2026-Earnings-Call', []),
                ('Q3 36.2%', []), ('Q1 16,074, H1 35,041', []), ('Q2 36-39%', []), ('the mid-60% range', []), ('H1 24% overstated', []),
                ('Q4 26.38%', []), ('Q3 10-Q', []), ('Q1-Q3 10-Qs', []), ('H100 rent', []), ("nearly 30%'", []),
                ('FY2028 Q3,', ['Q3 FY2028']), ('fiscal 2028 Q3', ['Q3 FY2028']), ('2026 Q1-Q3 filed', ['Q1-Q3 FY2026']), ('Q2-Q4 FY27', ['Q2-Q4 FY2027']), ('Q3 through Q4 2027', ['Q3-Q4 FY2027']), ('slipped from Q2 to Q4 2026', ['Q4 FY2026']),
                ('Q4-Q1 FY27', ['Q1 FY2027']), ('the 2025 Q4/Q3 ratio', ['Q3-Q4 FY2025']), ('Q3/Q4 FY2026 step', ['Q3-Q4 FY2026']), ('Q1, Q2, Q3 2026', ['Q1-Q3 FY2026']),
                ('Q2 and Q3 2026', ['Q2-Q3 FY2026']), ('Q4 and Q1 FY27', ['Q1 FY2027']), ('Q2: Q3 FY27', ['Q3 FY2027']), ('FY2025 Q3:Q4 ratio', ['Q3-Q4 FY2025']), ('FY2026 Q4, Q1 FY2027', ['FY2026', 'Q1 FY2027']), ('mid-Q3-26', ['Q3 FY2026']), ('exit-Q4-2026', ['Q4 FY2026']), ('FY26 Q1 11.95% less', ['Q1 FY2026']),
                ('FY28 Q4E', ['Q4 FY2028']), ('CY26 Q1/Q2', ['Q1-Q2 2026']), ('FY2026 Q3 2027', ['FY2026', 'Q3 FY2027']), ('Q4 26', ['Q4 FY2026']), ("late '27", ['late 2027'])):
    assert [R.period(m, R.Cal(INTC))[0] for m in R.PER.finditer(t) if R.period(m, R.Cal(INTC))] == want, t
assert rules(Q + " (said 2026-10-29: H2-2027).") == [] and rules(Q + " (said 2026-10-29: H2-2028).") == ['relative-date-wrong']
assert rules("'next quarter' (said 2026-10-29: Q4 26.4% margin)") == ['relative-date-unresolved'], 'a rate is not a period'
# year ranges, quarter lists with a gap, spans across years and moves (Kilian 2026-12-21 "?" on '2027-28', 'Q1, Q3, Q4 FY26' and
# 'Q2 to Q4 2026'; forms from saved models): (text, periods named)
C = R.Cal(INTC); sp = lambda t: [p[0] for _, _, p, _ in R.spans(t, C)]
for t, want in (('sees 2027-28 digestion', ['2027-2028']), ('FY2028-29 +11.07%', ['FY2028-2029']), ('CAGR 4.38% 2026-2034', ['2026-2034']), ('on FY27-29)', ['FY2027-2029']),
                ('4.61-4.63% for 2027-2028 [32]', ['2027-2028']), ('CY2026-27 keep', ['2026-2027']), ('2027\u201328 growth', ['2027-2028']),
                ('2027-12', []), ('2028-03-01', []), ('0000-26-000004', []), ('2026-28%', []), ('2025-26 10-Qs', []), ('2028-27', []),
                ('Q1, Q3, Q4 FY26 keep 0.74', ['Q1, Q3-Q4 FY2026']), ('Q1/Q3 2026', ['Q1, Q3 FY2026']), ('Q1-Q3 FY26', ['Q1-Q3 FY2026']), ('Q1 and Q3 2026', ['Q1, Q3 FY2026']),
                ('between Q1 and Q3 2026', ['Q1-Q3 FY2026']), ('Q2 to Q4 2026', ['Q2-Q4 FY2026']), ('ramps from Q2 to Q4 2026', ['Q2-Q4 FY2026']), ('the FY2026 Q2 to Q4 step', ['Q2-Q4 FY2026']),
                ('slipped from Q2 to Q4 2026', ['Q4 FY2026']), ('the anchor rolls from Q1 to Q2 FY27', ['Q2 FY2027']), ('moves $44.35B from Q1 to Q3 FY27', ['Q3 FY2027']),
                ('was pushed out from Q2 to Q4 2026', ['Q4 FY2026']), ('slipped from Q4 2026 to Q2 2027', ['Q2 FY2027']),
                ('rolls out Q2 to Q4 2026', ['Q2-Q4 FY2026']), ('we delayed the fab, so revenue ramps Q2 to Q4 2026', ['Q2-Q4 FY2026']), ('pulled in from Q1 2028 to Q3 2027', ['Q3 FY2027']), ('moved from FY2026 Q2 to Q4', ['Q4 FY2026']), ('between FY2026 Q1 and Q3', ['Q1-Q3 FY2026']), ('FY2026 Q1 and Q3', ['Q1, Q3 FY2026']),
                ('pushed the ramp from Q2 to Q4 2026', ['Q4 FY2026']), ('delayed production from Q2 to Q4 2026', ['Q4 FY2026']), ('slipped the start from Q1 2027 to Q3 2027', ['Q3 FY2027']),
                ('moved its starts from Q2 to Q4 2026', ['Q4 FY2026']), ('the delayed fab ramps from Q2 to Q4 2026', ['Q2-Q4 FY2026']), ('the delayed product landed from Q2 to Q4 2026', ['Q2-Q4 FY2026']),
                ('the delayed fab will ramp from Q2 to Q4 2026', ['Q2-Q4 FY2026']), ('delayed fabs ramp from Q2 to Q4 2026', ['Q2-Q4 FY2026']), ('the delayed product should start from Q1 2027 to Q3 2027', ['Q1 FY2027 to Q3 FY2027']), ('moved from FY2028 to FY2027', ['FY2027']), ("'27-'28 orders", ['2027-2028']), ("FY'27-'28", ['FY2027-2028']),
                ('delayed H2 2027-H1 2028', ['H2 2027 to H1 2028']),
                ('Q3 FY27-Q4 FY29', ['Q3 FY2027 to Q4 FY2029']), ('Q2 FY27 through Q4 FY29', ['Q2 FY2027 to Q4 FY2029']), ('from 2025 to 2030', ['2025 to 2030']),
                ('Q4 FY26 - Q4 FY25', ['Q4 FY2026', 'Q4 FY2025']), ('Q4 and Q1 FY27', ['Q1 FY2027']), ('FY2026, FY2027', ['FY2026', 'FY2027'])):
    assert sp(t) == want, (t, sp(t))
w = R.spans('Q1, Q3, Q4 FY26', C)[0][2][1]
assert [R.touches(C.fq(2026, q), w) for q in (1, 2, 3, 4)] == [True, False, True, True] and not R._overlap(C.fq(2026, 2), w) and not R._in(C.fq(2026, 2), w)
assert R.spans('2027-28', C)[0][2][1] == (R._cy(2027)[0], R._cy(2028)[1])
st = lambda t: [(s, l, w) for s, l, w, _ in pick_check.statements([t], C)]
assert st('Orders decline in 2027-28.') == [] and [w for _, _, w in st('Orders ramp in Q3 FY27-Q1 FY28.')] == [(C.fq(2027, 3)[0], C.fq(2028, 1)[1])]
assert [w for _, _, w in st('Orders ramp from Q1 2027 to Q4 2027.')] == [R.spans('Q1 2027 to Q4 2027', C)[0][2][1]], 'a long ramp covers its middle quarters'
assert [x[:2] for x in st('Q1 2027 to Q4 2027 will decline 3% a quarter.')] == [(-1, 'Q1 FY2027 to Q4 FY2027')], 'the word after the span'
for t, d in (('Orders ramp steeply from Q3 FY27 to Q1 FY28.', 1), ('Orders decline sharply from Q3 FY27 to Q1 FY28.', -1), ('Revenue from the contract lands in full Q3 FY27 through Q2 FY28.', 1),
             ('Q1 2027 to Q4 2027 revenue will decline.', -1), ('Orders ramp (Q3 FY27 through Q4 FY29).', 1), ('Q3 FY27-Q4 FY29: shipments decline.', -1)): assert [x[0] for x in st(t)] == [d], t
assert st('OpenAI buys custom accelerators H2 2026.') == [], 'a chip is no direction'
print('test_relative_dates: ok')
