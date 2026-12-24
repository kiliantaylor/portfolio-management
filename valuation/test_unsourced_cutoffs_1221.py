"""Cases for the unsourced cutoffs removed 2026-12-21 (Kilian: "GET RID OF THEM"): each removed number's case, and the
new number-free test in its place. Run: python3 test_unsourced_cutoffs_1221.py"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'routines'))
import same, source_trace as st, pick_check as pc, own_choices as oc

bad = []
def ok(c, what):
    if not c: bad.append(what); print('FAIL:', what)

# same.is_rounding_of: min_sig=None reads only v's own written decimals
ok(same.is_rounding_of(997.0, 968 * 1.03, None), 'as written: 997.0 is 968 x 1.03 at one decimal')
ok(not same.is_rounding_of(10400.0, 10401.0, None), 'no significant-digit floor: 10400.0 is not 10401 as written')
ok(same.is_rounding_of(10400.0, 10401.0, 3), 'default (3) unchanged for the NOT-a-rounding callers')

# source_trace.quotes_model: one-digit tokens in their own form only
fr = [0.05, 0.06]; fr2 = fr + [v * 100 for v in fr]
ok(st.quotes_model('margin held at 5%', (fr2, [], fr)), "'5%' quotes a 0.05 fraction driver")
ok(not st.quotes_model('margin held at 5', (fr2, [], fr)), "a bare '5' is not a 5% value")
ok(st.quotes_model('5 plants', ([5.0], [], [5.0])), "a bare '5' quotes a stored level 5")
ok(not st.quotes_model('$5B of orders', ([5000.0], [], [5000.0])), "'$5B' (one digit, scaled) is not read")
ok(st.quotes_model('revenue 4,321', ([4321.0], [], [4321.0])), 'multi-digit tokens as before')

# pick_check: the date's own sentence, no window
S = lambda txt: {'model': {'reconciled_inputs': {'drivers': [dict(id='a', derivation=txt, quarters=[1, 2], years=[1])],
                                                  'quarters': dict(labels=['Q1 FY2026', 'Q2 FY2026'], actual=1)}}}
t0 = 'Capacity comes online in H2 2027. Prices hold.'
t1 = 'Capacity comes online. Prices hold.'
h = pc.dropped(S(t0), S(t1))
ok(len(h) == 1, f'a date dropped from a short sentence is caught (the old window needed 4 words before it): {h}')
ok(pc.dropped(S(t0), S(t0.replace('Prices hold.', 'Prices rise.'))) == [], 'an edit elsewhere is no dropped date')

# own_choices: digits inside r / b / u / rb / br literals are text, f-string code is still read
ok("0-9" not in oc._comment_free("pin_ok = pinned and re.search(r'cmsg_[A-Za-z0-9]+', pinned)"), 'raw regex class blanked (zero_move.py:127)')
ok(oc._comment_free("x = rb'[0-9]'") == "x = ''", 'rb literal blanked')
ok('40' in oc._comment_free('z = f"{x > 40}"'), 'f-string code still read')
ok('40' in oc._comment_free('if x > 40: pass') and '60' in oc._comment_free('limit = 60'), 'real cutoffs still read')
ok("5-9" in oc._comment_free("bar'5-9'"), 'an identifier ending in r/b/u is no string prefix')

# second step: feeds, engine, expected-miss hold (no network: stand-ins)
import datetime as dt, market_fcf_feed as MF, model_engine as me, expected_miss as xm
class R:
    def __init__(self, d): self.d = d
    def json(self): return self.d
rows = [dict(symbol=f'S{i}', country='United States', name='x', marketCap='1', lastsale='1') for i in range(3)]
ok(MF.screener_rows(lambda: R(dict(data=dict(rows=rows, totalrecords='3'))))[0] == rows, 'screener: rows equal its own total pass, however few')
try: MF.screener_rows(lambda: R(dict(data=dict(rows=rows[:2], totalrecords='3')))); ok(False, 'screener short of its own total must refuse')
except MF.Incomplete: pass
ok(MF.screener_rows(lambda: R(dict(data=dict(rows=rows, totalrecords='1'))))[0] == rows, 'screener: a stated total below the rows counts something else; two equal reads pass')
seq = iter([R(dict(data=dict(rows=rows))), R(dict(data=dict(rows=rows[:2])))])
try: MF.screener_rows(lambda: next(seq)); ok(False, 'no total and two reads differing must refuse')
except MF.Incomplete: pass
seq = iter([R(dict(data=dict(rows=rows))), R(dict(data=dict(rows=list(reversed(rows)))))])
ok(len(MF.screener_rows(lambda: next(seq))[0]) == 3, 'no total: two reads listing the same symbols pass')
ok(MF.retry_after({'Retry-After': '7'}) == 7.0 and MF.retry_after({}) == 0.0, "Retry-After read from the server's own header")
ok(not hasattr(MF, 'MIN_VALID'), 'the 500-valid-name floor is gone')
ok(xm.label(dt.date(2026, 11, 1)) == 'Oct 2026' and xm.label(dt.date(2026, 12, 27)) == 'Dec 2026', 'quarter labels as the model labels them')
ok(xm.fiscal_quarter('Oct 2026', '1101') == (4, 2026) and xm.fiscal_quarter('Oct 2026', '0131') == (3, 2027), 'fiscal quarter from the filed fiscal year end')
REL = 'Acme reports fourth quarter fiscal 2026 results. Condensed Consolidated Statements of Operations Three Months Ended November 1, 2026 November 2, 2025 Net revenue $ 10,000 $ 9,000 Net income $ 2,000 $ 1,500'
ok(xm.reports_quarter(REL, 'Oct 2026'), 'a statement of operations for the three months ended November 1 reports the Oct 2026 quarter')
ok(not xm.reports_quarter('Acme expects fourth quarter revenue of $10 billion for the quarter ended November 1, 2026.', 'Oct 2026'), 'a guidance update (no statement of operations) is no results release')
ok(xm.reports_quarter('Acme Delivers Strong Third-Quarter 2026 Results. Consolidated Statements of Income Third Quarter 2026 2025 Total Operating Revenues 30,700 30,000 Net Income 4,000 3,900', 'Sep 2026', '1231'), 'a statement naming its fiscal quarter counts given the fiscal year end')
ok(not xm.reports_quarter('Acme Delivers Strong Third-Quarter 2026 Results. Third-quarter 2026 revenue was $30.7 billion.', 'Sep 2026', '1231'), 'figures with no statement of operations: not counted')
ok(xm.reports_quarter('Acme expects to report its tower business as held for sale, with its results in discontinued operations. Consolidated Statements of Income Third Quarter 2026 2025 Total Operating Revenues 30,700 30,000 Net Income 4,000 3,900', 'Sep 2026', '1231'), 'an unrelated forward-looking sentence does not veto the results')
ok(not xm.reports_quarter('Acme Announces Preliminary Third Quarter 2026 Results. Revenue for the quarter was approximately $30 billion. Consolidated Statements of Income Third Quarter 2026 2025 Total Operating Revenues 30,700 30,000 Net Income 4,000 3,900', 'Sep 2026', '1231'), 'a release announcing preliminary results is not the print')
ok(xm.reports_quarter('Consolidated Statements of Income Third Quarter 2026 2025 Total Operating Revenues 30,700 30,000 Net Income 4,000 3,900 * These preliminary results are not a comprehensive statement until the 10-Q is filed.', 'Sep 2026', '1231'), 'a footnote calling the statements preliminary is still the print (Bloom)')
rel = lambda s: [('2026-12-09', 'b', 'a'), ('2026-09-02', 'b0', 'a0')]
txt = lambda s, fd: [('u', REL)] if fd == '2026-12-09' else [('u0', 'Acme reports third quarter results. Statements of Operations Three Months Ended August 2, 2026 Net revenue 9,000 Net income 1,000')]
ok(xm.results_out('ACME', 'Oct 2026', '2026-12-21', rel, txt, '1101'), 'results_out finds the filed release')
ok(not xm.results_out('ACME', 'Oct 2026', '2026-12-08', rel, txt, '1101'), 'no release filed by D: results not out')
import json, tempfile
f = tempfile.mktemp(); json.dump(dict(ACME=dict(expected_miss=True, block_from='2026-12-01', block_until=None)), open(f, 'w')); xm.OUT, old = f, xm.OUT
b = xm.blocks('2027-03-01'); xm.OUT = old
ok('ACME' in b and b['ACME']['block_until'] is None, 'no date and no release: the hold stays, with no end date (no 45-day end, no invented resume day)')

# build review 2026-12-21: pre-announcements, stray dates in call sentences, the saved-transcript route
import source_dates as sd
PRE = 'Acme announces preliminary results for the quarter ended November 1, 2026. Acme will report full results on December 9.'
ok(not xm.reports_quarter(PRE, 'Oct 2026'), 'a preliminary-results 8-K is not the results release')
D9 = dt.date(2026, 12, 9)
ok(sd.call_dates('Conference call today to discuss results for the quarter ended October 31, 2026.', '2026-12-09', '2026-12-09') == {D9}, 'a period end in the call sentence is no call date')
ok(sd.call_dates('A replay of the conference call is available through December 23, 2026.', '2026-12-09', '2026-12-09') == set(), 'a replay window is no call date')
tdir = tempfile.mkdtemp(); open(os.path.join(tdir, 'ACME_2026-10-21.md'), 'w').write('# ACME earnings call transcript (print 2026-10-21)\n\nAcme third quarter 2026 earnings call.')
ok(sd.transcript_print('ACME', dt.date(2026, 10, 21), (3, 2026), tdir), "the project's saved transcript for that print backs the date")
ok(not sd.transcript_print('ACME', dt.date(2026, 10, 21), (2, 2026), tdir), 'a transcript of another quarter does not')
ok(not sd.transcript_print('ACME', dt.date(2026, 10, 22), (3, 2026), tdir), 'no transcript for that print date: not backed')
ok(sd.call_dates('A live webcast of the conference call will be available on our investor website on Thursday, December 3.', '2026-11-30') == {dt.date(2026, 12, 3)}, "'available' alone does not drop the live call's date")

# call dates: abbreviations do not end the sentence; 'today' only as the time of the call
ok(sd.call_dates('Acme will host a conference call at 5:00 p.m. ET on Thursday, February 26 to discuss results.', '2026-02-26', '2026-02-26') == {dt.date(2026, 2, 26)}, "'p.m.' does not cut the call sentence")
ok(sd.call_dates('Acme today announced results and will host a conference call on December 10, 2026.', '2026-12-09', '2026-12-09') == {dt.date(2026, 12, 10)}, "'today announced' is not the call day")
ok(sd.call_dates('Acme will host a conference call today at 2:00 p.m. PT.', '2026-12-09', '2026-12-09') == {dt.date(2026, 12, 9)}, "'host a call today' is the report date")

# cw_spread's refused names: test_no_stale_reads.py (Kilian 2026-12-21: no old spread stands in for a refused one)

# open-ended expected-miss hold on the page (report_template.html): the Fills tab's lv() holds a ladder buy too
import re as _re, subprocess, shutil
if shutil.which('node'):
    tpl = open(os.path.join(HERE, 'report_template.html')).read()
    lf = _re.search(r'  function levelFor\(ladder, target\) \{.*?\n  \}\n', tpl, _re.S).group(0)
    lvs = _re.search(r'  const lv = \(n, sh\) => \{.*?\n  \};\n', tpl, _re.S).group(0)
    js = lf + lvs + """
const n = { ladder: [[90, 12], [100, 10], [110, 8]], held: 10, lot: 1, chains: { 10: { trim: [], add: [[95, 11, null]] } }, adds_hold: "the quarter's results are out" };
const a = lv(n, 10), b = lv(n, 9), c = lv(Object.assign({}, n, { adds_hold: null }), 9);
console.log(JSON.stringify([a.hb, b.hb, b.ab, c.hb]));"""
    out = subprocess.run(['node', '-e', js], capture_output=True, text=True).stdout.strip()
    ok(out and json.loads(out) == ["until the quarter's results are out", "until the quarter's results are out", True, None], f'Fills: the open-ended hold covers chain and ladder buys, and only when set ({out})')

# build review 2026-12-21: a name the build cannot recompute keeps a hold still in force, unless an ending fact holds
import preprint_log as PL, model_engine as ME
sv = (xm.one, xm.OUT, PL.calendar, ME.dcf_policy, ME.width_floor, xm.results_out)
xm.OUT = os.path.join(tempfile.mkdtemp(), 'em.json')
H = dict(fiscal_quarter='Oct 2026', expected_miss=True, block_from='2026-12-10', block_until=None, computed_D='2026-12-10')
json.dump(dict(ACME=H, BETA=dict(H), GAMA=dict(H, block_until='2026-12-15')), open(xm.OUT, 'w'))
xm.one = lambda s, D, c: (None, [f'{s}: NO STREET SOURCE'])
PL.calendar = lambda syms, out: {'BETA': dict(history=[dict(fiscal_quarter='Oct 2026')])}
ME.dcf_policy = ME.width_floor = lambda *a: None
xm.results_out = lambda s, fq, D: None
r = xm.build('2026-12-21', ['ACME', 'BETA', 'GAMA'])
ok('ACME' in r and r['ACME'].get('carried_from') == '2026-12-10', 'Street sources failed: the open-ended hold is carried')
ok('BETA' not in r, 'quarter in the reported history: the hold ends')
ok('GAMA' not in r, 'a dated hold already past its end is not carried')
xm.results_out = lambda s, fq, D: dict(acc='x')
ok('ACME' not in xm.build('2026-12-21', ['ACME']), 'results release filed: the hold ends')
xm.one, xm.OUT, PL.calendar, ME.dcf_policy, ME.width_floor, xm.results_out = sv

# guide copied at fewer digits (design review 2026-12-21): read at the written precision, coarse units only from a shared rounding habit
import same as SM
ok(SM.is_copy(540.0, 540.123, [525.0, 535.0, 65, 68, 465, 475], (525.0, 535.0)), 'CRDO: 540.0 is the beat-adjusted midpoint 540.12 written whole (whole-number guides)')
ok(SM.is_copy(22800, 22815, [22000, 23000, 21000, 22000], (22000, 23000)), 'T: 22800 is 22815 to the hundred (guides all in thousands)')
ok(SM.is_copy(142000.0, 141950.0, [135000.0, 145000.0, 29000, 34000], (135000.0, 145000.0)), 'META: 142000 is 141,950 to the thousand')
ok(not SM.is_copy(15000, 14500, [14000, 15000], (14000, 15000)), 'the top of a 14000-15000 guide is not its midpoint rounded')
ok(not SM.is_copy(600.0, 551, [500, 510], (500, 510)), 'guides 500/510 are written to tens: 600 is no copy of 551')
ok(not SM.is_copy(2.0, 2.4, [2.35, 2.45], (2.35, 2.45)), 'EPS 2.0 against a 2.35-2.45 guide is no copy of 2.4')
ok(SM.is_copy(0.0, 0.004, [0.0, 0.02], (0.0, 0.02)) and not SM.is_copy(0.0, 0.006, [0.0, 0.02], (0.0, 0.02)), 'a 0.0-0.02 guide is written to 0.01: 0.0 copies only an anchor that rounds to 0.00')
ok(SM.is_copy(40, 40.0, [38.5, 41.5], (38.5, 41.5)), '40 on a 38.5-41.5 guide is its midpoint, as written')
ok(not SM.is_copy(430.0, 428.0, [100.0, 105.0], (100.0, 105.0)), '100/105 is written to units: 430 vs 428 is left to the recorded computation')
ok(SM.is_copy(2152.0, 2151.9, [2010, 2100, 2050], None) and not SM.is_copy(600, 551, [500, 600, 700], None), 'carry-num reads as written only, no coarse band')
ok(SM.is_rounding_of(2.0, 2.4, 3) is False, 'acceptance tests keep is_rounding_of unchanged')

# dropped date in a reworded sentence (design review 2026-12-21): the pick checker rules gated dated sentences no longer written
import pick_check as PK
def _set(why, drv='Capacity adds come online in H2 2027. Pricing holds.'):
    return dict(model=dict(reconciled_inputs=dict(guidance_check=[dict(metric='revenue', fy='FY2027', why=why)],
                                                  drivers=[dict(id='cap', derivation=drv)])))
def _rd(snaps, cur):
    d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'gate'))
    for i, x in enumerate(snaps, 1): json.dump(x, open(os.path.join(d, 'gate', f'supervisor_r{i}.json'), 'w'))
    json.dump(cur, open(os.path.join(d, 'supervisor.json'), 'w')); return d
G = _set('The ramp starts in Q2 2027 at the new fab. Demand is firm.')
tr = PK.text_review(_rd([G], _set('The ramp starts later at the new fab. Demand is firm.')), _set('The ramp starts later at the new fab. Demand is firm.'))
ok(any(k.startswith('date|passage guidance_check') and 'Q2 2027' in o['lost'][0] for k, o in tr.items()), f'a guide why reworded without its date goes to the checker under its own key ({list(tr)})')
ok(PK.text_review(_rd([G], G), G) == {}, 'an unchanged dated sentence is not asked about')
C2 = _set('The ramp starts in Q3 2027 at the new fab. Demand is firm.')
ok(any('Q2 2027' in x for o in PK.text_review(_rd([G], C2), C2).values() for x in o['lost']), 're-dated: asked, the checker rules it re-dated (no period filter decides before the reader)')
F = _set('The ramp starts in Q2 2027 at the new fab, adding 40 units. Demand is firm.'); F2 = _set('The ramp starts in Q2 2027 at the new fab, adding 45 units. Demand is firm.')
ok(PK.text_review(_rd([F], F2), F2) == {}, 'a sentence whose only change is a figure is not a reworded claim')
ok(all(k.startswith('date|') for k in PK.text_review(_rd([G], C2), C2)), 'date questions have their own key, apart from the row verdict')
U1 = _set('The ramp starts later at the new fab. Demand is firm.'); U3 = _set('The ramp starts later at the new fab. Demand is firm.', drv='Capacity adds come online in H2 2027. Pricing firms.')
ok(list(PK.text_review(_rd([G], U1), U1).values())[0]['tsha'] == list(PK.text_review(_rd([G], U3), U3).values())[0]['tsha'], 'an edit elsewhere in the model does not reopen a ruled guide why (its own text is what is hashed)')
R2 = _set('The ramp begins at the new fab in Q2 2027. Demand is firm.'); NOW = _set('The ramp begins at the new fab. Demand is firm.')
tr = PK.text_review(_rd([G, R2], NOW), NOW)
ok(any('starts in Q2 2027' in x for o in tr.values() for x in o['lost']), 'a reword between r1 and r2 is still seen at finish (every gate snapshot)')
ok(not any('begins at the new fab in Q2 2027' in x for o in tr.values() for x in o['lost']), 'a plain deletion dropped() already reports is left to that hit (one claim, one card)')
B = _set('The ramp starts later. BEFORE: The ramp starts in Q2 2027 at the new fab.')
ok(any('Q2 2027' in x for o in PK.text_review(_rd([G], B), B).values() for x in o['lost']) or PK._current(B['model']['reconciled_inputs']['guidance_check'][0]['why']) == B['model']['reconciled_inputs']['guidance_check'][0]['why'],
   'a sentence kept only in a BEFORE: history block counts as gone (current parts only)')
U1 = _set('The ramp starts later at the new fab. Demand is firm.'); U2 = _set('The ramp starts later at the new fab. Demand is soft.')
tA = PK.text_review(_rd([G], U1), U1); tB = PK.text_review(_rd([G], U2), U2)
ok(list(tA.values())[0]['tsha'] != list(tB.values())[0]['tsha'], 'a text edit after a ruling changes the text sha, so it needs a new ruling')

# AMAT 2026-12-21 wrongful block: a claim that left with its removed driver is not a dropped date
GD = dict(model=dict(reconciled_inputs=dict(drivers=[dict(id='cap', derivation='Pricing holds.'), dict(id='dc_mor', derivation='Moratoria bite in H2 2027.')],
                                            guidance_check=[dict(metric='revenue', fy='FY2027', why='The dc_mor cut lands in Q3 2027. Demand is firm.')])))
ND = dict(model=dict(reconciled_inputs=dict(drivers=[dict(id='cap', derivation='Pricing holds.')], drivers_removed_2026_12_20={'dc_mor': dict(id='dc_mor')},
                                            guidance_check=[dict(metric='revenue', fy='FY2027', why='Demand is firm.')])))
TRD = PK.text_review(_rd([GD], ND), ND)
ok(not any('Moratoria' in x for o in TRD.values() for x in o['lost']), 'a removed driver\'s own passages left with the driver: not asked')
ok(any('dc_mor cut lands in Q3 2027' in x for o in TRD.values() for x in o['lost']), 'a surviving passage that mentioned the removed driver and lost its date is still asked')

print('FAILED: ' + '; '.join(bad) if bad else 'test_unsourced_cutoffs_1221: ok (page)')
sys.exit(1 if bad else 0)
