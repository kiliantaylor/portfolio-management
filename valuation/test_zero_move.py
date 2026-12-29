"""Definition tests for zero_move.py (RULES 51: zero-move cards traced and decided by the thread, no flatly wrong option, each option's
quantity on a figure card, no option against management's stated figure without a disputing source). Cases are Kilian's 2026-12-10 cards."""
import zero_move as Z, small_flag

R = []


def ok(name, cond):
    R.append(bool(cond)); print(('PASS ' if cond else 'FAIL ') + name)


ok('line is Kilian\'s 11-18 "Skip under 0.5%" (small_flag.SKIP_PCT)', Z.SKIP_PCT == small_flag.SKIP_PCT == 0.5)

# zero move, from the printed card text
ok('META: targets $524.63 / $524.62 / $524.63 is zero-move', Z.text_zero_move([
    '5-9 day median 37.4% (set) Meta One Q4-26 $67.32M, target $524.63. Pick if: no trial length is known.',
    '4-day-or-less median 25.5% Meta One Q4-26 $45.9M, target $524.62. Pick if: a few days.',
    '17-32 day median 42.5% Meta One Q4-26 $76.5M, target $524.63. Pick if: about a month.']))
ok('ABT: "-0.01% ($118.15)" vs "0.00% ($118.16)" is zero-move', Z.text_zero_move([
    'Reshape to H1 +5.1pt / H2 +3pt -0.01% ($118.15). Pick if: the CEO\'s dating.',
    'Keep template shape 0.00% ($118.16). Pick if: Q4 FY2027 speeds up.']))
ok('T: $23.57 (-0.2%) vs $23.62 (booked) is zero-move', Z.text_zero_move(['$23.57 (-0.2%) consumer', '$23.62 (booked) company']))
ok('DY: +5.35% option is not zero-move', not Z.text_zero_move(['target $223.89 (+0.0%)', 'target $235.87 (+5.35%)']))
ok('AMZN: -0.69% / +0.69% options are not zero-move', not Z.text_zero_move(['$296.51, +0.00% (booked)', '$294.47 (-0.69%)', '$298.55 (+0.69%)']))
ok('revenue amounts ($67.32M) are not read as targets', Z.option_moves(['Meta One $67.32M'])[0] == (None, None))
ok('one option is never a zero-move card', not Z.text_zero_move(['target $10.00']))

# flatly wrong option (row basis)
q = ('1. Book Q4 2026 home internet adds company-wide or consumer-only? The release\'s 500k internet and 250k fiber adds are '
     'company-wide, and the row is consumer-only.')
W = Z.text_wrong(q, [('Consumer-only Q4 adds', '$23.57 (-0.2%): business share 7.0% of fiber, leaving 233k consumer fiber.'),
                     ('Keep company-wide 500k', '$23.62 (booked). Pick if: you read the release lines as consumer adds.')])
ok('T: "Keep company-wide 500k" on a consumer-only row is wrong; the converted consumer option is not', [w[0] for w in W] == ['Keep company-wide 500k'])
ok('row scope from the driver label', Z.row_scope('cons_bb_adds Consumer broadband net adds (k)').get('segment') == 'consumer')
ok('no row basis stated: nothing flagged', not Z.text_wrong('Pick the 2027 WFE growth', [('Company-wide', 'x'), ('Other', 'y')]))

# quantity on a figure card
dy = '1. Keep no Communications margin recovery in FY2028-30 against the CEO\'s FY2028 expansion?'
ok('DY: options with only target effects are refused', Z.quantity_missing(dy, [('Keep no recovery (booked)', 'target $223.89 (+0.0%). Pick if: FY2028 slows.'),
                                                                              ('Last full year less fuel', 'target $235.87 (+5.35%). src 89')]) == ['Keep no recovery (booked)', 'Last full year less fuel'])
ok('DY fixed: each option names its margin', not Z.quantity_missing(dy, [('Keep no recovery (booked)', 'FY2028 margin 11.2%, target $223.89'),
                                                                        ('Last full year less fuel', 'FY2028 margin 12.4%, target $235.87 (+5.35%)')]))
ok('periods and src ids are not quantities', Z.quantity_missing('margin?', [('Keep', 'Q4 FY2027 2028 src 12 target $5.00 (+1.0%)')]) == ['Keep'])

# management's stated figure
amzn = ('The CFO said "we expect to begin capitalizing certain costs in Q1 of next year" and would "continue to expense the majority '
        'of Leo-related costs in Q4" (src 3).')
M = Z.mgmt_problems(amzn, [('Keep 60% (booked)', 'fits the CFO\'s majority line'), ('40% capitalized', '$294.47, -0.69%. Pick if: development is larger.')])
ok('AMZN: 40% with no stance on the CFO\'s "majority" is refused', [m[0] for m in M] == ['40% capitalized'] and 'majority' in M[0][1])
ok('a timing-only quote is not a figure', Z.mgmt_statements('The CFO said "we begin in Q1 of next year".') == [])
ok('departing with a disputing source passes', not Z.mgmt_problems(amzn, [('35%', 'departs from the CFO: an analyst teardown puts it at 35% (src 14)')]))
ok('departing with no source is refused', Z.mgmt_problems(amzn, [('35%', 'departs from the CFO; no figure')]))

# supervisor cards (judgment_check.check rows), no engine trace
d = {'model': {'reconciled_inputs': {'drivers': [{'id': 'cons_adds', 'label': 'Consumer broadband adds (k)'}]}},
     'judgment_calls_for_kilian': [
         {'item': 'x', 'question': 'Paying share?', 'options': [{'label': 'A', 'reasoning': 'a', 'fv_effect_pct': 0.0},
                                                                 {'label': 'B', 'reasoning': 'b', 'fv_effect_pct': -0.01}]},
         {'item': 'cons_adds', 'question': 'Q4 adds?', 'options': [{'label': 'Company-wide 500k', 'reasoning': 'release figure', 'fv_effect_pct': 0.0},
                                                                    {'label': 'Consumer 440k', 'reasoning': 'consumer series', 'fv_effect_pct': -1.2}]},
         {'item': 'x', 'status': 'decided', 'question': 'done', 'options': [{'label': 'A', 'fv_effect_pct': 0.0}, {'label': 'B', 'fv_effect_pct': 0.0}],
          'zero_move': {'by': 'zero_move.py', 'verdict': 'wiring'}}]}
P = Z.problems('2026-01-01', 'TST', d, trace_it=False)
rules = sorted({p['rule'] for p in P})
ok('open 0.00% card -> zero-move-card', any(p['rule'] == 'zero-move-card' and p['where'].startswith('card 0') for p in P))
ok('company-wide option on the consumer driver -> wrong-option', any(p['rule'] == 'wrong-option' and 'Company-wide' in p['where'] for p in P))
ok('a thread decision on a wiring trace -> zero-move-decided', any(p['rule'] == 'zero-move-decided' for p in P))
ok('a 1.2% card is not zero-move', not any(p['rule'] == 'zero-move-card' and p['where'].startswith('card 1') for p in P))

# pick_check route (ABT 2026-12-10, "again why are you carding me this"): false dated-contradiction hits and the checker's refutation
import pick_check as PC
ABTL = [f'Q{q} FY{y}' for y in (2025, 2026, 2027) for q in (1, 2, 3, 4)]
ok('ABT: Q4->Q1 rise with y/y growth falling, filed Q4->Q1 rise: seasonal, no direction',
   PC._sdir([675, 755, 705, 730, 788, 861, 873, 931.5, 941.6], 8, ABTL, 8) == 0)
ok('INTC: Q1 fall with no filed Q4->Q1 transition keeps its raw direction',
   PC._sdir([5052, 6262, 7318, 8415.7, 8100, 8500, 9300, 10100, 9688.8], 8, [f'Q{q} FY{y}' for y in (2026, 2027, 2028) for q in (1, 2, 3, 4)], 4) == -1)
ok('a q/q rise with y/y growth rising is a rise', PC._sdir([100, 100, 100, 100, 100, 110, 110, 110, 110, 125], 9, ABTL, 8) == 1)
ok('short history: raw q/q direction', PC._sdir([100, 90], 1) == -1)
ok('CRDO card 2: "research target (12m) 168.29" with no $ is read, -0.37% to +0.39% is zero-move', Z.text_zero_move([
    'Booked midpoint, 153k research target (12m) 168.29, 0.00%', 'Held at 306k research target (12m) 168.94, +0.39%.',
    'Zero terrestrial adds research target (12m) 167.66, -0.37%.', 'Straight-line wind-down research target (12m) 168.80, +0.31%.']))
ok('"~80% of US AF ablation revenue by mid-2026" dates a share, not a step',
   PC.SHARE_BY.search('PFA (~80% of US AF ablation revenue by ') is not None and PC.SHARE_BY.search('revenue falls in ') is None)
rows = {'driver ep': {'values': [1.0, 2.0]}}
h = PC._h([1.0, 2.0]); hit = {'row': 'driver ep'}; hid = f'pick-dated-contradiction|driver ep|Q1 FY2028|{h}'
why = 'the statement is the y/y share gap falling; the path keeps that gap and the Q1 rise is filed seasonality (Q4 730 -> Q1 788)'
ok('checker refutation on current values closes the hit', PC.refuted({'driver ep': {'hash': h, 'verdict': 'supported', 'refutes': [{'hit': hid, 'why': why}]}}, hit, hid, rows))
ok('refutation on old values does not', not PC.refuted({'driver ep': {'hash': 'old', 'verdict': 'supported', 'refutes': [{'hit': hid, 'why': why}]}}, hit, hid, rows))
ok('refutation without a supported verdict does not', not PC.refuted({'driver ep': {'hash': h, 'verdict': 'unsupported', 'refutes': [{'hit': hid, 'why': why}]}}, hit, hid, rows))
ok('refutation of another hit id does not', not PC.refuted({'driver ep': {'hash': h, 'verdict': 'supported', 'refutes': [{'hit': hid + 'x', 'why': why}]}}, hit, hid, rows))

# RULES 51 (2026-12-14): scenario options and options that move the target exactly as the booked one
def _hp(opts): return Z.hook_problems('', [l for l, _ in opts], dict(question='', options=[dict(label=l, consequence=c) for l, c in opts]), True)
H = _hp([('Keep 18x', 'booked; research target (12m) 160.00'), ('Downside: 15x', 'research target (12m) 140.00 (-12.5%)')])
ok('a downside-scenario option is refused (CRDO 12-14)', any('is a scenario, not a pick' in x for x in H))
H = _hp([('Keep FY2029 at 12%', 'booked; research target (12m) 160.00'), ('FY2029 at 15%', 'research target (12m) 160.00'), ('FY2027 at 14%', 'research target (12m) 163.20 (+2.0%)')])
ok('an option at the booked target exactly is refused (COHR 12-14)', any('"FY2029 at 15%" moves the research target' in x for x in H))
ok('an option that moves the target is not', not any('"FY2027 at 14%" moves the research target' in x for x in H))
# RULES 51 (Kilian 2026-12-14 CRDO card 2): product scope, a borrowed other-product factor, an option that admits a wrong basis
ok('product group: an optical label on the copper row is wrong', Z.wrong_options({'product': 'copper'}, [('Optical-module teardown 3.5x', '')]))
ok('product group: an AEC label on the copper row is not', not Z.wrong_options({'product': 'copper'}, [('1.6T AEC at 2.5x (TrendForce)', '')]))
ok('row scope reads copper from the AEC row label', Z.row_scope('xai_content Credo AEC revenue per xAI GPU brought online').get('product') == 'copper')
T35 = ("1.6T AEC at ~3.5x the 800G price, the optical-module ratio in a low-weight teardown (800G modules 'now priced at around US$400', "
       "1.6T 'roughly US$1,300-1,500': 1,400 / 400 = 3.5x [src 74]), against TrendForce's 'more than twice' [src 145]")
ok('CRDO 3.5x build borrows the optical-module ratio', Z.transferred({'product': 'copper'}, T35) == 'the optical-module ratio')
ok('CRDO 2.5x build that only quotes optical prices as context does not', not Z.transferred({'product': 'copper'},
   "1.6T AEC at 2.5x the 800G price ('more than twice', TrendForce [src 145]; 1.6T optical modules 'roughly US$1,300-1,500' vs 800G 'around US$400' [src 74], ~3.5x)"))
ok('an optical-row build citing optical ratios is fine', not Z.transferred({'product': 'optical'}, T35.replace('AEC', 'module')))
ok('an option whose text says "wrong basis" is refused (CRDO a12)', Z.self_wrong([('Copper market at $9B', 'the copper market on the wrong basis')]))
ok('"a different basis from" in passing is not', not Z.self_wrong([('HBM3E at $15.60/GB', 'a different basis from the $12.2 per-stack blend')]))
H = _hp([('Keep 2x', 'booked; research target (12m) 160.00'), ('Teardown 3.5x', 'research target (12m) 175.00 (+9.4%); the optical-module ratio, on the wrong basis')])
ok('hook refuses the self-admitted wrong-basis option', any('"Teardown 3.5x" is flatly wrong' in x for x in H))
H = _hp([('Keep 18x', 'booked; research target (12m) 160.00'), ('Capex cut', 'research target (12m) 140.00 (-12.5%); the downside case if capex is cut')])
ok('hook refuses an option whose text calls it the downside case (CRDO card 1)', any('"Capex cut" is a scenario' in x for x in H))
H = _hp([('Keep 18x', 'booked; research target (12m) 160.00'), ('16x on peers', 'research target (12m) 142.22 (-11.1%). Pick if: downside risk from peers re-rating')])
ok('a "Pick if: downside risk" line is not a scenario', not any('is a scenario' in x for x in H))
d_ = {'judgment_calls_for_kilian': [{'item': 'x', 'question': 'Pick the 2027 multiple', 'options': [
    {'label': 'Keep 18x', 'why': 'booked'}, {'label': 'Stress: 12x', 'why': 'bear multiple'}, {'label': 'Peer 15x', 'why': 'the downside scenario on peers'}]}]}
P_ = [v for v in Z.problems('2026-12-14', 'ZZTEST', d_, trace_it=False) if v['rule'] == 'scenario-option']
ok('supervisor cards: scenario label and scenario text both refused', len(P_) == 2)
# RULES 46 + 51 (Kilian 2026-12-14 CRDO MaxLinear card): no zero option for lack of a report against a company's guidance
ML = [("Keep MaxLinear's share loss", "the loss reaches 14.18% of non-xAI copper by FY29, since MaxLinear guides 1.6T cable revenue in 2027 and a bigger 2028. 157.63 (0%). Pick if: MaxLinear books its first 1.6T cable win."),
      ("No MaxLinear loss", "0% loss, since no MaxLinear win is reported yet. 165.63 (+5.07%). Pick if: MaxLinear's 2027 cable revenue doesn't show up.")]
H = _hp(ML)
ok('CRDO MaxLinear: the zero option against the guide is refused', any('"No MaxLinear loss" zeroes the driver' in x for x in H))
ok('CRDO MaxLinear: the guided option is not', not any("\"Keep MaxLinear's share loss\" zeroes" in x for x in H))
ok('a zero option with no guide on the card is not refused here', not Z.guide_zero('', [('No loss', '0% loss, since no win is reported yet')]))
ok('a sourced lower case is not refused', not Z.guide_zero('MaxLinear guides 2027', [('Half the loss', '7.09% loss: the 10-Q shows one qualification, src 12')]))
d_ = {'judgment_calls_for_kilian': [{'item': 'x', 'question': 'MaxLinear share of 1.6T AECs', 'context': 'MaxLinear guides 1.6T cable revenue in 2027',
      'options': [{'label': ML[0][0], 'why': ML[0][1]}, {'label': ML[1][0], 'why': ML[1][1]}]}]}
ok('supervisor cards: guide-zero option refused', [v['rule'] for v in Z.problems('2026-12-14', 'ZZTEST', d_, trace_it=False) if v['rule'] == 'guide-zero-option'] == ['guide-zero-option'])
# RULES 4 + 52 (Kilian 2026-12-14 CRDO card 4: "what are d or e?"): no bare letter or letter-number id a card does not define in words
ok('bare d / e refused', Z.undefined_symbols('Book d or e for the FY2028 ratio?') == ['d', 'e'])
ok('an alternative id (a12) refused', Z.undefined_symbols('Copper market a12 sized at 157.63') == ['a12'])
ok('defined in words is fine', not Z.undefined_symbols('d is the 1.6T price ratio and e is the 800G ratio; book d or e?'))
ok('12-17: Reg T / Form D and a covered ticker (T) are names, not undefined letters', not Z.undefined_symbols('the Reg T check, Form D filings and T rose 3%') and Z.undefined_symbols('T rose and d fell') == ['d'])
ok('a letter introduced in brackets after its words is fine', not Z.undefined_symbols('the 1.6T price ratio (d) at 2.5x; d moves the target +5%'))
ok('ordinary tokens pass', not Z.undefined_symbols('Q4 FY27 revenue $1.2B at 3.5x, Option B, H2 2027, x 1.2, 10-K, S&P, U.S., P/E, y/y, a or I'))
H = _hp([('Ratio d', 'research target (12m) 160.00 (booked)'), ('Ratio e', 'research target (12m) 168.00 (+5.0%)')])
ok('hook refuses a card whose options lean on bare d / e', any("names 'd', 'e'" in x for x in H))
d_ = {'judgment_calls_for_kilian': [{'item': 'x', 'question': 'Which ratio?', 'context': 'a5 or a6 for 1.6T', 'options': [{'aid': 'a5', 'label': 'Keep 2x', 'why': 'booked'}, {'aid': 'a6', 'label': '2.5x', 'why': 'TrendForce'}]}]}
ok('supervisor cards: undefined ids in shown text refused, aid fields ignored', [v['why'][:12] for v in Z.problems('2026-12-14', 'ZZTEST', d_, trace_it=False) if v['rule'] == 'card-undefined-symbol'] == ['names a5, a6'])
print(f'{sum(R)}/{len(R)} passed')
raise SystemExit(0 if all(R) else 1)
