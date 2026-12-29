"""Synthetic checks for judgment_check.py source resolution (no network, nothing written). Run: python3 test_judgment_check.py
2026-11-16 bug: `src N` whose sources entry had no http URL (an uploaded broker digest) fell through to sources[N] and returned the
NEXT source's link; SPCX 11-15 card cited src 13 (Morgan Stanley digest) and showed the Hund-Monk-Tice paper, and the check passed."""
import os, sys
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import same  # RULES 54
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judgment_check as jc

ok = 0
def check(cond, msg):
    global ok
    if not cond: sys.exit(f'FAIL: {msg}')
    ok += 1

D = dict(sources=[
    dict(title='Q3 8-K', url='https://sec.gov/q3'),                                   # src 1
    dict(title='Morgan Stanley digest', url='valuation/broker/digests/upload_x.json'),  # src 2: upload, no public link
    dict(title='Hund-Monk-Tice', url='https://cfr.example/hmt.pdf'),                  # src 3
    dict(title='No link at all', url=''),                                             # src 4
    dict(title='Abs path', url='/mnt/project-files/valuation/runs/x/peers.md'),       # src 5
    dict(title='Path key', path='valuation/notes/y.md'),                              # src 6
    dict(title='file URL', url='file:///mnt/project-files/valuation/notes/t.pdf'),    # src 7 (AMAT src 125 shape)
    dict(title='Next public', url='https://fool.example/old'),                        # src 8
])

u = jc._urls(['src 2'], D)
check(not any('hmt' in x for x in u), f'src 2 must not borrow src 3 link: {u}')
check(len(u) == 1 and u[0].startswith('/mnt/project-files/valuation/broker/digests/upload_x.json') and 'no public link' in u[0], f'upload shown as project file: {u}')
check(jc._urls(['src 1'], D) == ['https://sec.gov/q3'], 'src 1 = sources[0]')
check(jc._urls(['src 3'], D) == ['https://cfr.example/hmt.pdf'], 'src 3 = sources[2]')
check(jc._urls(['src 4'], D) == [], f"src 4 has nothing, must not borrow src 5: {jc._urls(['src 4'], D)}")
check(jc._urls(['src 19'], D) == [] and jc._urls(['src 0'], D) == [], 'out of range resolves to nothing')
check(jc._urls(['src 5'], D)[0].startswith('/mnt/project-files/valuation/runs/x/peers.md'), 'absolute project path kept')
check(jc._urls(['src 6'], D)[0].startswith('/mnt/project-files/valuation/notes/y.md'), 'path key used')
u7 = jc._urls(['src 7'], D)
check(len(u7) == 1 and u7[0].startswith('/mnt/project-files/valuation/notes/t.pdf') and 'fool' not in u7[0], f'file:// URL is a project file, not src 8: {u7}')
check(jc._urls([3], D) == ['https://cfr.example/hmt.pdf'], 'bare int = src id')
check(jc._urls(['src 1, 3'], D) == ['https://sec.gov/q3', 'https://cfr.example/hmt.pdf'], 'list of ids')
check(len(jc._urls(['src 1-3'], D)) == 3, 'range of ids')
check(jc._urls(['https://x.example/a src 3 slide 9'], D) == ['https://x.example/a', 'https://cfr.example/hmt.pdf'], 'url + src id')

def card(srcs):
    return dict(item='x', question='q', context='c' * 130, options=[
        dict(label='A', reasoning='r' * 50, pick_if='demand holds', sources=srcs), dict(label='B', reasoning='r' * 50, pick_if='supply slips', sources=['src 1'])])
rules = lambda srcs: [v['rule'] for v in jc.card_problems(0, card(srcs), D)]
check(rules(['src 2']) == [], f'upload-only option passes as a real source: {rules(["src 2"])}')
check(rules(['src 4']) == ['card-option-bad-src', 'card-option-no-link'], f'src with no link flagged: {rules(["src 4"])}')
check(rules(['src 1', 'src 19']) == ['card-option-bad-src'], f'bad id flagged even beside a good one: {rules(["src 1", "src 19"])}')

# Plausibility screen (Kilian 2026-11-18, NVDA supply floor at the history ratio: FY28 EPS $39.0 vs consensus $15.63; line 2.0x)
SD = {'model': {'reconciled_inputs': {
    'reference': {'consensus': [dict(metric='revenue', fy='FY2028', value=680.0, as_of='2026-11-05'),
                                dict(metric='revenue', fy='FY2028', value=678.6, as_of='2026-11-17'),
                                dict(metric='EPS', fy='FY2028', value=15.63, as_of='2026-11-17'),
                                dict(metric='whisper EPS (Street + usual beat)', fy='FY2028', value=99.0, as_of='2026-11-17')]},
    'guidance_check': [dict(metric='revenue growth', fy='FY2028', guide_low=0.75, guide_high=0.75)]}}}
base = dict(revenue={2027: 423.0, 2028: 725.0}, eps={2028: 16.62})
A = jc.anchors(SD, base)
check(('consensus', 678.6) in A['revenue'][2028], f'latest consensus used: {A["revenue"]}')
check(any(n == 'guide' and same.same_rounded(v, '740.25') for n, v in A['revenue'][2028]), f'growth guide on booked prior year: {A["revenue"]}')
check(A['eps'][2028] == [('consensus', 15.63)], f'whisper EPS is not an anchor: {A["eps"]}')
pl = jc.plausibility(dict(revenue={2028: 1620.8}, eps={2028: 39.0}), base, A)
check(pl['over'] and pl['metric'] == 'eps' and same.same_rounded(39.0 / 16.62, repr(float(pl['distance']))), f'NVDA ratio option screened: {pl}')
pl = jc.plausibility(dict(revenue={2028: 1418.2}, eps={2028: 33.0}), base, A)
check(not pl['over'] and pl['distance'] < 2.0, f'1.99x stays an alternative: {pl}')
pl = jc.plausibility(dict(revenue={2028: 330.0}, eps={2028: 10.0}), base, A)
check(pl['over'] and pl['distance'] > 2.0, f'below half the lowest anchor screened: {pl}')
pl = jc.plausibility(dict(revenue={2028: 700.0}), base, A)
check(pl['distance'] == 1.0 and not pl['over'], f'inside band = 1.0: {pl}')
A2 = jc.anchors(SD, base, dict(anchors=[dict(metric='revenue', fy='FY2028', value=1700.0, source='src 9', what='buyer build')]))
pl = jc.plausibility(dict(revenue={2028: 1620.8}), base, A2)
check(pl['distance'] == 1.0, f'a named anchor widens the band: {pl}')
A3 = jc.anchors(SD, base, dict(anchors=[dict(metric='revenue', fy='FY2028', value=1700.0, source='', what='unsourced')]))
check(A3 == A, 'an unsourced named anchor is ignored')
pl = jc.plausibility(dict(revenue={2030: 9999.0}), base, A)
check(pl['distance'] is None and not pl['over'], f'no outside anchor = screen does not apply: {pl}')
check(jc._metric('Net sales') == 'revenue' and jc._metric('EPS diluted') == 'eps' and jc._metric('AI semiconductor revenue') is None, 'metric names')

# ---- one card status (Kilian 2026-11-30 "figure it out"): every answer field counts, open is explicit, no record is refused ----
cs = jc.card_state
check(cs(dict(decided=dict(by='Kilian', card='cmsg_x', chose='Keep'))) == 'decided' and not jc._card_open(dict(decided='Kilian 2026-11-10 keep booked')), 'a `decided` record is an answer')
check(all(cs({k: 'x'}) == 'decided' for k in ('decision', 'decided_by', 'answered', 'answer', 'chosen', 'kilian_pick', 'superseded')), 'every answer field counts')
check(cs(dict(status='pre-split view (withdrawn 2026-11-18)', decided='x')) == 'withdrawn' and cs(dict(status='withdrawn: under 0.5%')) == 'withdrawn', 'withdrawn')
check(cs(dict(status='open', posted=dict(card='cmsg_y'))) == 'open' and cs(dict(status='draft (gate round 2)')) == 'open' and cs(dict(status='not posted: under 5%')) == 'open', 'open is explicit')
check(cs(dict(status='Re-opened 2026-11-24', decided='Kilian 11-10 keep booked')) == 'open', 'a re-opened card is open whatever older answer it carries')
check(cs(dict(question='q')) == 'unknown' and cs(dict(status='sizes re-shown 2026-11-18')) == 'unknown' and jc._card_open(dict(question='q')), 'no record = unknown, checked as live')
check(cs(dict(status='sizes re-shown 2026-11-18', decided='Kilian card')) == 'decided', 'a note in status does not hide the answer')

# Kilian 2026-12-02 "i never asked for that fix it": context and reasoning must be there, with no character floor
_r = lambda c: {v['rule'] for v in jc.card_problems(0, c, {})} & {'card-no-context', 'card-option-no-reasoning'}
_o = lambda r: dict(label='A', reasoning=r, pick_if='peers re-rate', sources=['https://x.com'])
check(not _r(dict(question='q', context='Exit P/E for TT; the set books 22x.', options=[_o('Peers trade there.'), _o('History: 18x.')])), 'short context and reasoning pass')
check(_r(dict(question='q', context='', options=[_o(''), _o('History: 18x.')])) == {'card-no-context', 'card-option-no-reasoning'}, 'missing context or reasoning refused')

# Kilian 2026-12-09 (INTC): "why do card numbers start at 14?" and "too much information for each card": only open cards,
# numbered from 1, short form (brief context, one line per option, booked marked, one link, no Street block)
import forecast_lint
_set = dict(sources=D['sources'], judgment_calls_for_kilian=[
    dict(question=f'old {k}', decided=dict(by='Kilian', card='cmsg_x', chose='A'), context='c', options=[]) for k in range(13)] + [
    dict(item='ccpg_rev', question='PC units FY2027?', context='Client revenue; booked IDC -11.2%.', status='open', recommendation='Blend',
         options=[dict(label='Blend', reasoning='Mean of the two post-Q3 forecasts.', sources=['src 1', 'src 3'], research_target=77.54, fv_effect_pct=0.48),
                  dict(label='IDC', booked=True, reasoning='Newest forecast.', pick_if='the Q4 cut is the better read.', sources=['src 3'], research_target=77.17, fv_effect_pct=0.0)]),
    dict(item='dcai_rev', question='DCAI FY2028?', context='Data-center revenue.', status='open', recommendation='Keep', options=[])])
_j0, _g0 = jc._j, forecast_lint.round_guide_uses
jc._j = lambda p, d=None: _set
forecast_lint.round_guide_uses = lambda D_, s_: []
try:
    md = jc.cards('2026-12-09', 'TEST', gate=False)
finally:
    jc._j, forecast_lint.round_guide_uses = _j0, _g0
check([c['question'] for c in jc.open_cards(_set)] == ['PC units FY2027?', 'DCAI FY2028?'], 'open_cards: answered cards left out')
check('**TEST card 1: PC units FY2027?**' in md and '**TEST card 2: DCAI FY2028?**' in md and 'card 14' not in md, f'numbered from 1: {md[:200]}')
check('- **IDC** (booked) $77.17 (+0.0%): Newest forecast. Pick if: the Q4 cut is the better read. [source](https://cfr.example/hmt.pdf)' in md, f'booked marked, pick_if, one link: {md}')
_pk = lambda c: [v['rule'] for v in jc.card_problems(0, c, D) if v['rule'] == 'card-option-no-pick-if']
check(len(_pk(_set['judgment_calls_for_kilian'][13])) == 1, 'open card: option without pick_if refused (Kilian 2026-12-09, reconcilable options)')
check(_pk(dict(_set['judgment_calls_for_kilian'][13], status=None, decided=dict(by='Kilian', card='cmsg_x', chose='IDC'))) == [], 'answered card: no pick_if needed')
check(md.count('[source]') == 2 and 'sec.gov' in md and 'Street' not in md and 'Recommended: Blend' in md, f'one link per option, no Street block: {md}')

# RULES 51 / 55 (Kilian 2026-12-14 CRDO card 2): a wrong-product source is rejected with its `mismatch`, never listed, sized or carded
import copy as _copy, json as _json, importlib as _il
jc = _il.reload(jc)  # undo the _j stub above: these checks read the real CRDO 2026-12-11 set
_crdo = _json.load(open(os.path.join(jc.RUNS, '2026-12-11', 'CRDO', 'supervisor.json')))
_ji = next(i for i, x in enumerate(_crdo['judgment_alternatives']) if x.get('item') == 'xai_content')
_bad = _json.loads('{"build": "1.6T AEC at ~3.5x the 800G price, the optical-module ratio in a low-weight teardown (800G modules \'now priced at around US$400\', 1.6T \'roughly US$1,300-1,500\': 1,400 / 400 = 3.5x [src 74]), against TrendForce\'s \'more than twice\' [src 145] and the booked 2x: Q3 FY27 (160k GB300 + 240k Rubin in Q1 CY2027, as booked [src 141, 143]) x (0.4 + 0.6 x 3.5) / (0.4 + 0.6 x 2) = x1.5625, the all-1.6T quarters Q4 FY27-Q4 FY29 x 3.5 / 2 = x1.75, the 25% a year erosion and MaxLinear share as booked. Weakness: the ratio is for optical modules, not AECs, and the teardown cites no data", "source": "src 74 | src 145", "patch": [{"path": "drivers[id=xai_content].quarters[6:7]", "scale": 1.5625}, {"path": "drivers[id=xai_content].quarters[7:16]", "scale": 1.75}], "aid": "a8", "research_target": 185.68, "fv_effect_pct": 17.79, "plausibility": {"distance": 1.23, "metric": "eps", "fy": 2027, "value": 7.04, "anchors": [["consensus", 5.02], ["booked", 5.72]], "over": false}, "outputs": {"revenue": {"FY2027": 2783.15, "FY2028": 3611.32, "FY2029": 3403.54}, "eps": {"FY2027": 7.04245, "FY2028": 7.09639, "FY2029": 6.45155}}, "sized": {"by": "judgment_check.py", "set_hash": "d7b0fb61279eda3cff0ed42813ebea33", "base_target": 157.63, "utc": "2026-12-14T16:14Z"}, "dropped": "dropped 2026-12-14 (RULES 51(b), Kilian): 3.5x is the optical-module 1.6T/800G price ratio (src 74), another product than the copper AEC the row prices"}')  # CRDO's dropped teardown-ratio alternative, kept here since alt_trim removes set-aside lists
_c1 = _copy.deepcopy(_crdo); _c1['judgment_alternatives'][_ji]['alternatives'].append(_copy.deepcopy(_bad))
_v1 = [v for v in jc.check('2026-12-11', 'CRDO', _c1) if v['rule'] == 'wrong-source-listed']
check(len(_v1) == 1 and 'optical-module ratio' in _v1[0]['why'], f'CRDO teardown ratio listed on the copper row is refused: {_v1}')
_c2 = _copy.deepcopy(_crdo); _r = _copy.deepcopy(_bad)
_r.update(rejected='an optical-module BOM teardown price ratio, a different product from the copper AEC row; no AEC source gives 3.5x',
          mismatch={'source': '800G vs 1.6T optical module BOM teardown', 'row': 'Credo AEC (copper cable) revenue per GPU'})
_c2['judgment_alternatives'][_ji].setdefault('rejected_alternatives', []).append(_r)
_v2 = [v for v in jc.check('2026-12-11', 'CRDO', _c2) if v['rule'].startswith('rejected') and '3.5x' in v['where']]
check(_v2 == [], f'a mismatch rejection needs no plausibility screen and no sizing: {_v2}')
_r['mismatch'] = {'source': 'teardown', 'row': ''}
_v3 = [v['rule'] for v in jc.check('2026-12-11', 'CRDO', _c2) if '3.5x' in v['where']]
check(_v3 == ['rejected-mismatch-incomplete'], f'a half-filled mismatch is refused: {_v3}')
_c4 = _copy.deepcopy(_crdo); _a = _copy.deepcopy(_bad); _a['mismatch'] = _r['mismatch']
_c4['judgment_alternatives'][_ji]['alternatives'].append(_a)
check(any(v['rule'] == 'mismatch-listed' for v in jc.check('2026-12-11', 'CRDO', _c4)), 'an alternative carrying a mismatch cannot stay listed')

print(f'OK {ok} checks')

# 2026-12-14 (Kilian, CRDO exempt share sized and pick-checked before finish refused its fit): size and check run the whole forecast check
import forecast_lint as _fl, scoped_finish as _sf, tempfile as _tf, os as _os
_orig = _fl.round_fail
_fl.round_fail = lambda D, s, **k: [dict(rule='trend-only', where='drivers.hs_exempt', why='fit to past shares', key='trend-only|x')]
try:
    with _tf.TemporaryDirectory() as _d:  # its own copy: a size that gets past the stop must not write to the real round
        _os.makedirs(f'{_d}/2026-12-11/CRDO'); _json.dump(_crdo, open(f'{_d}/2026-12-11/CRDO/supervisor.json', 'w'))
        _r0 = (jc.RUNS, _sf.RUNS); jc.RUNS = _sf.RUNS = _d
        try: _e = jc.size('2026-12-11', 'CRDO')
        finally: jc.RUNS, _sf.RUNS = _r0
    check(_e and 'forecast check' in _e[0], f'size refuses at once on a forecast failure: {_e}')
    check(any(v['rule'] == 'forecast-lint' for v in jc.check('2026-12-11', 'CRDO', _c4)), 'check carries forecast failures')
    check(not any(v['rule'] == 'forecast-lint' for v in jc.check('2026-12-11', 'CRDO', _c4, lint=False)), 'scoped_finish check skips (it runs the lint itself)')
finally: _fl.round_fail = _orig
print(f'OK {ok} checks (with forecast check)')

# 2026-12-22 (AVGO optics card, option 2: the forecast check would refuse it once picked): a card with such an option is not written, the
# others keep their place, and an option already marked bad on an older set is read again
_opt = lambda q, aid, **k: dict(item='gm', question=q, context='c', status='open', recommendation='A', options=[
    dict(label='A', alt=aid, reasoning='r', pick_if='p', sources=['src 1'], research_target=1.0, fv_effect_pct=1.0)])
_s3 = dict(sources=D['sources'], model=dict(reconciled_inputs={}), judgment_alternatives=[dict(item='gm', alternatives=[dict(aid='a1', build='x', patch=[dict(path='p', value=1)]), dict(aid='a2', build='y', patch=[dict(path='p', value=2)])])],
           judgment_calls_for_kilian=[_opt('Bad one?', 'a1'), _opt('Good one?', 'a2')])
import option_read as _or  # 2026-12-22: a card needs an independent reading of every option (test_option_read.py tests that itself)
for _a in _s3['judgment_alternatives'][0]['alternatives']: _a['reading'] = dict(verdict='holds', why='w', of=_or.key(_s3, _a), facts=_or._sha([_or._figures(_a), _or._known(_s3)]), rests={}, patch=_a['patch'], steps=[], others=[], view='good', view_why='w', beside=_or._fixed(_s3, ['p']))
_s3['judgment_alternatives'][0]['next'] = dict(build='costs', none='no more data', of=_or._marks(_s3, _s3['judgment_alternatives'][0]))
def _wf(D_, s_, S_, alts):
    for a in alts: a['would_fail'] = ['[quarter-seam] jumps'] if a['aid'] == 'a1' else []
_k = (jc._j, forecast_lint.round_guide_uses, _sf.would_fail); jc._j = lambda p, d=None: _s3
forecast_lint.round_guide_uses = lambda D_, s_: []; _fl.round_guide_uses = forecast_lint.round_guide_uses; _sf.would_fail = _wf
try: _md = jc.cards('2026-12-09', 'TEST', gate=False)
finally: jc._j, forecast_lint.round_guide_uses, _sf.would_fail = _k
check('Bad one?' not in _md and '**TEST card 1: not ready**' in _md and '**TEST card 2: Good one?**' in _md, f'only the card with a bad option is held: {_md}')
# Kilian 2026-12-24 (Broadcom's November build): an option read before readers held each cut against its source's words goes back to one, unless its card is already in front of him
for _c, _r in ((_s3['judgment_calls_for_kilian'][1], _s3['judgment_alternatives'][0]['alternatives'][1]['reading']),):
    _x = _r.pop('steps'); _w = _sf.would_fail; _sf.would_fail = lambda *a: None; _p = _or.posted
    try:
        _or.posted = lambda *a: False; check('held each cut and raise' in ' '.join(jc._unbookable('2026-12-09', 'TEST', _s3, _c)), 'an old reading goes back')
        _or.posted = lambda *a: True; check('held each cut and raise' not in ' '.join(jc._unbookable('2026-12-09', 'TEST', _s3, _c)), 'a posted card stands')
    finally: _r['steps'], _sf.would_fail, _or.posted = _x, _w, _p
check(jc.HELD_CARDS.get(('2026-12-09', 'TEST')) == [1] and jc.CARD_MDS[('2026-12-09', 'TEST')][1].startswith('**TEST card 2'), 'the held card is recorded and the next keeps its place')
# a live figure that already fails: the card is held until a plain sentence tells it, then carries that sentence (RULES 51 h, META 2026-12-22)
_kf = _sf.known_failures
def _cards(said):
    jc._j, forecast_lint.round_guide_uses, _sf.would_fail = lambda p, d=None: _s3, lambda D_, s_: [], _wf
    _sf.known_failures = lambda U, s, S, c: [('quarter-seam|gm', 'falls 6.9%', said)]
    try: return jc.cards('2026-12-09', 'TEST', gate=False)
    finally: (jc._j, forecast_lint.round_guide_uses, _sf.would_fail), _sf.known_failures = _k, _kf
check('**TEST card 2: not ready**' in _cards(''), 'a card that hides a failing live figure is held')
check('Margin drops in one quarter with no source.' in _cards('Margin drops in one quarter with no source.') , 'the sentence is on the card')
print(f'OK {ok} checks (with options that would be refused)')

# 2026-12-23 (RULES 4, 51 i): a big call goes to Kilian with good options: a good or unjudged one over 5% needs a card, two good ones over 5% apart too, weak ones alone a good one built
def _over(views, card=None, none='', effs=(9.0,), booked='weak', read=None):
    d_ = _json.loads(_json.dumps(_s3)); d_['model']['reconciled_inputs']['note'] = 'x'; it_ = d_['judgment_alternatives'][0]; it_['alternatives'] = it_['alternatives'][:len(views)]
    for a_, v_, e_ in zip(it_['alternatives'], views, effs):
        a_.update(source='https://x.y/z', fv_effect_pct=e_, research_target=109, sized=dict(by='judgment_check.py', set_hash='h')); a_['reading'].update(view=v_, utc=read)
    it_['booked_reading'] = dict(view=booked, why='b', known=_or._sha(_or._known(d_)), at=_or._fixed(d_, ['p'])); it_['next'] = dict(build='wafers and cost', none=none, of=_or._marks(d_, it_))
    d_['judgment_calls_for_kilian'] = [dict(item='gm', question='q', options=[dict(label='A', alt='a1')], **card)] if card else []
    k_ = (jc.minor_drivers, _or.set_problems); jc.minor_drivers = lambda s: set(); _or.set_problems = lambda *k: []
    import model_engine as _me; mh = _me.set_hash; _me.set_hash = lambda *k: 'h'
    try: V_ = [v for v in jc.check('2026-12-09', 'TEST', d_, lint=False) if v['rule'] in ('uncarded-over-5', 'no-good-option')]
    finally: jc.minor_drivers, _or.set_problems = k_; _me.set_hash = mh
    check(all('wafers and cost' in v['why'] for v in V_ if v['rule'] == 'no-good-option'), V_); return {v['rule'] for v in V_}
OPEN, DONE, GONE = dict(status='open'), dict(status='decided', decided=dict(utc='2026-12-01T00:00Z', option='A')), dict(status='withdrawn: x')
for a_, want_ in ((dict(views=[None]), {'uncarded-over-5'}), (dict(views=['good']), {'uncarded-over-5'}), (dict(views=['good'], card=DONE), set()), (dict(views=['weak']), {'no-good-option'}), (dict(views=['weak'], none='no data'), set()),
                  (dict(views=['weak'], card=OPEN), {'no-good-option'}), (dict(views=['weak'], card=dict(OPEN, posted=dict(card='cmsg_1', utc='2026-12-01T00:00Z'))), set()), (dict(views=['weak'], card=DONE, read='2026-11-30T00:00Z'), set()), (dict(views=['weak'], card=DONE, read='2026-12-02T00:00Z'), {'no-good-option'}), (dict(views=['weak', 'weak'], effs=(9.0, 8.0), card=DONE, read='2026-11-30T00:00Z'), {'no-good-option'}), (dict(views=['weak'], card=GONE), {'no-good-option'}), (dict(views=['weak'], effs=(3.0,)), set()),
                  (dict(views=['good', 'good'], effs=(3.0, -3.0)), {'uncarded-over-5'}), (dict(views=['good', 'good'], effs=(3.0, -1.0)), set()), (dict(views=['good', 'weak'], effs=(3.0, -3.0)), set()),
                  (dict(views=['good', 'weak'], effs=(2.0, 9.0)), {'no-good-option'}), (dict(views=['good', 'weak'], effs=(2.0, 9.0), booked='good'), set())):
    _g = _over(**a_); check(_g == want_, f'{a_}: {_g}')
print(f'OK {ok} checks (with the 5% line)')

# 2026-12-23 (RULES 4): the statement he reads says nothing of weak options over 5%, and never "none over 5%" when there are some
def _say(views, effs, booked='good', none=''):
    d_ = _json.loads(_json.dumps(_s3)); it_ = d_['judgment_alternatives'][0]; it_['alternatives'] = it_['alternatives'][:len(views)]
    for a_, v_, e_ in zip(it_['alternatives'], views, effs): a_.update(fv_effect_pct=e_, build=f'path {v_}'); a_['reading'].update(view=v_, of=_or.key(d_, a_))
    it_['booked_reading'] = dict(view=booked, why='thin', known=_or._sha(_or._known(d_)), at=_or._fixed(d_, ['p'])); it_['next'] = dict(build='wafers', none=none, reopens='x', of=_or._marks(d_, it_))
    k_ = (jc._j, forecast_lint.round_guide_uses); jc._j = lambda p, d=None: d_; forecast_lint.round_guide_uses = lambda D_, s_: []
    try: return jc.statement('2026-12-09', 'TEST'), jc.building('2026-12-09', 'TEST')
    finally: jc._j, forecast_lint.round_guide_uses = k_
s_, b_ = _say(['weak'], (9.0,), 'weak'); check(s_ == 'gm: the booked figures are weak: thin.' and b_ == ['gm: no good option yet (still to build)'], (s_, b_))
s_, b_ = _say(['weak'], (9.0,), none='no data'); check(s_ == '' and b_ == ['gm: no good option yet (waits for new evidence)'], (s_, b_))
s_, b_ = _say(['good', 'weak'], (8.0, 9.0)); check(s_.startswith('1 evidence-based alternative(s) move the target >5%, all carded') and 'path weak' not in s_ and '+8.0%' in s_ and b_ == [], (s_, b_))
s_, b_ = _say(['weak'], (3.0,)); check(s_.startswith('None of the') and b_ == [], (s_, b_))
print(f'OK {ok} checks (with the statement)')
