"""Tests for target_label_check.py: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_target_label_check.py"""
import testenv  # first: a test never touches the live thread-guard record
import datetime as dt, json, os, sys, tempfile
V = tempfile.mkdtemp(); os.environ['TARGET_CHECK_VAL'] = V
os.environ['TARGET_CHECK_PATCH'] = os.path.join(tempfile.mkdtemp(), 'patch.json')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import target_label_check as m


def result(D, sym, target, rt, spot):
    d = os.path.join(V, 'runs', D, sym); os.makedirs(d, exist_ok=True)
    json.dump({'symbol': sym, 'target': target, 'fair_value_median': rt, 'spot': spot,
               'research_leg': {'model_target': rt}}, open(os.path.join(d, 'result.json'), 'w'))


os.makedirs(os.path.join(V, 'data'))
json.dump({'run_date': '2026-12-18'}, open(os.path.join(V, 'data', 'hourly_publish_state.json'), 'w'))
# Dec 18 nightly as published (APP 12-18 figures from runs/2026-12-18/APP/result.json); Booking republished in place.
result('2026-12-18', 'APP', 517.3603, 624.1801, 491.71)
result('2026-12-18', 'BKNG', 161.4023, 170.0956, 153.22)
result('2026-12-18', 'AVGO', 390.7857, 374.5283, 391.05)
result('2026-12-17', 'APP', 510.0, 624.1801, 480.0)
SAT = dt.datetime(2026, 12, 19, 18, 0, tzinfo=dt.timezone.utc)      # weekend: no re-mark, nightly 12-month target holds
MON = dt.datetime(2026, 12, 21, 16, 0, tzinfo=dt.timezone.utc)      # 11 AM ET, in session
POST, CARD = 'mcp__hearthbot__post_message', 'mcp__hearthbot__request_decision'
c = lambda text, tool=POST, **k: m.check(tool, {'text': text} if tool != CARD else text, now=k.get('now', SAT), patch=k.get('patch', {}))
refused = lambda r, *bits: r and r.startswith('TARGET LABEL') and all(b in r for b in bits)

# 1. the AppLovin case: a draft driver-model value called the research target
r = c('AppLovin: research target (12m) $640.03.'); assert refused(r, '$640.03', 'APP $624.18'), r
assert c("AppLovin's live research target (12m) is $624.18.") is None
assert c('APP research target (12m) $624.18 vs the $491.71 close.') is None
r = c('The live research target (12m) for APP is $517.36.'); assert refused(r, 'is the live 12-month target'), r
assert c('APP 12-month target $517.36.') is None
r = c('APP 12-month target $624.18.'); assert refused(r, 'live research target (12m)'), r
assert c('$624.18 research target (12m) for AppLovin.') is None
r = c('$640 research target for AppLovin.'); assert refused(r), r
# whole dollars and rounding
assert c("AppLovin's research target is $624.") is None and c('APP research target (12m) $624.2.') is None
# 2. qualified figures are other values (round, draft, conditional, move, option, past)
for t in ('APP round research target (12m) $640.03.', "The update round's research target (12m) is $640.03 for APP.",
          'For APP the research target (12m) would be $640.03 if the deal closes.',
          'APP: the research target (12m) moves to $640.03 from $624.18.',
          'On the round, the research target (12m) moves from $624.18 to $640.03 for APP.',
          'APP draft research target $640.03.'):
    assert c(t) is None, t
# 3. a dated figure is held to that night's run
r = c('On Dec 18 the APP research target (12m) was $517.36.'); assert refused(r, 'Dec 18', 'APP $624.18'), r
assert c('On Dec 18 the APP research target (12m) was $624.18.') is None
assert c('On Nov 3 the APP research target (12m) was $300.00.') is None   # no run that day: not checked
# 4. Booking's republish rewrote the published run in place
assert c("Booking's live research target (12m) is now $170.10.") is None and c("BKNG research target $170.") is None
r = c('BKNG research target (12m) $161.40.'); assert refused(r, 'live 12-month target'), r
# 5. names: nearest earlier sentence, else every name; no name means it must be someone's live figure
r = c('Broadcom is next. Its research target (12m) stays at $380.75.'); assert refused(r, 'AVGO $374.53'), r
assert c('Broadcom is next. Its research target (12m) stays at $374.53.') is None
r = c('The live research target (12m) is still $517.36 from the Dec 18 nightly.'); assert refused(r, 'Dec 18'), r
r = c('The live research target (12m) is still $517.36.'); assert refused(r, "no covered name"), r
assert c('The live research target (12m) is still $624.18.') is None
# 6. upside against a target
assert c('APP research target (12m) $624.18, 26.9% upside vs the $491.71 close.') is None
r = c('APP has 40% upside to the research target (12m).'); assert refused(r, '40% upside'), r
assert c('APP has 26.9% upside to the research target (12m).') is None
assert c('APP has 5.2% upside to its 12-month target.') is None
# 7. in session: the 12-month target re-marks live; without a patch for the run it is not checked, with one it is
assert c('APP 12-month target $530.00.', now=MON) is None
P = {'base': '2026-12-18|x', 'set': [[['results', '@APP'], {'target': 530.0, 'spot': 505.0}]]}
assert c('APP 12-month target $530.00.', now=MON, patch=P) is None
r = c('APP 12-month target $560.00.', now=MON, patch=P); assert refused(r), r
r = c('APP research target (12m) $640.03.', now=MON); assert refused(r), r   # the research target never moves in session
r = c('APP 12-month target $530.00.', now=MON, patch={'base': '2026-12-17|x', 'set': [[['results', '@APP', 'target'], 530.0]]})
assert r is None, r   # a patch built on another run is not used; in session with none, the 12-month target is not checked
r = c('APP 12-month target $530.00.', patch={'base': '2026-12-17|x', 'set': [[['results', '@APP', 'target'], 530.0]]})
assert refused(r), r  # out of session the nightly figure holds
# 8. cards: every per-share dollar figure labelled; bare "target" refused; amounts and other labels pass
ok = {'question': '1. Book the Criteo deal in APP at 91% odds?', 'options': [
    {'label': 'Book at 91%', 'consequence': 'Research target (12m) would be $639.78 (+2.5%).'},
    {'label': 'Book at 70%', 'consequence': 'Round research target (12m) $639.63; stop $202.68, take-profit $737.73, Street target $600.'},
    {'label': 'Leave out', 'consequence': 'Criteo revenue $2.43B stays out; last price $491.71; deal at $27.50 a share.'}]}
assert c(ok, CARD) is None, c(ok, CARD)
bad = {'question': '1. Book the Criteo deal?', 'options': [{'label': 'Book', 'consequence': 'Moves it to $640.03 (+2.5%).'},
                                                         {'label': 'Leave', 'consequence': 'Target stays $624.18.'}]}
r = c(bad, CARD); assert refused(r, '$640.03 on a card has no label', '"target $624.18"'), r
# a card's context message (it has "Pick if:"), and a blanket label for every figure
r = c('Context.\n- **Book**: -> $640.03 (+2.5%). Pick if: the deal holds.'); assert refused(r, 'no label'), r
assert c('Every dollar figure below is the **round research target (12m)** in this draft.\n- **Book**: -> $640.03. Pick if: it holds.') is None
# option lines are measured from the live research target; a round's or a draft's figure says so
o = lambda *t, q='1. APP: book it?': c({'question': q, 'options': [{'label': f'Pick {i}', 'consequence': x} for i, x in enumerate(t)]}, CARD)
ON = "is not measured from the live one"
assert c('Intro for APP.\n- **Book**: research target (12m) $639.78 (+2.5%). Pick if: the deal holds.') is None
r = c('Intro for APP.\n- **Book**: research target (12m) $700.00 (+9.37%). Pick if: the deal holds.'); assert refused(r, ON), r
for t in ('Research target (12m) $639.78 (+2.5%).', 'research target (12m) would be $639.78 (+2.5%)', 'Research target (12m) 639.78 (+2.5%)',
          'Research target (12m) stays $624.18, 0.00%.', 'research target (12m) stays $624.18', 'blended target would be $639.78 (+2.5%)',
          'Research target (12m) $608.58 (down 2.5%).', 'research target (12m) down 2.5% to $608.58', 'research target (12m) would fall 2.5% to $608.58',
          'research target (12m) moves from $624.18 to $639.78 (+2.5%)', 'research target (12m) is now $624.18, would be $639.78 (+2.5%)',
          'research target (12m) $624.18 -> $639.78 (+2.5%)', 'research target (12m) $608.58 (2.5% lower)', 'research target (12m) $608.58 (-2.5%) from $624.18',
          'Research target (12m) would be $639.78 (+2.5%), moves to 2027 delivery', 'Research target (12m) would be $639.78 (+2.5%); moves 2027 sales into 2028',
          'Research target (12m) stays $624.18, moves 2027 sales into 2028', 'Research target (12m) stays $624.18; Street target goes to $700.00',
          'Round research target (12m) moves from $640.03 to $655.00 (+2.3%); live research target (12m) stays $624.18.',
          'Round research target (12m) $640.03, unchanged.', 'Research target (12m): $639.78, +2.5%', 'research target (12m) **$639.78** (+2.5%)'):
    assert o(t) is None, (t, o(t))
for t in ('Research target (12m) $640.03.', 'Research target (12m) $640.03, unchanged.', 'Research target (12m) $700.00 (+9.37%).',
          'Research target (12m) $600.00 (-6.25%).', 'research target (12m) would be $700.00 (+9.37%)', 'Research target (12m) 700.00 (+9.37%)',
          'research target (12m) $639.78 (-2.5%)', 'blended target would be $700.00 (+9.37%)'):
    r = o(t); assert refused(r, ON), (t, r)
for t in ('research target (12m) moves from $624.18 to $700.00', 'research target (12m) is now $624.18, would be $700.00',
          'research target (12m) moves from $624.18 to $700.00 (+9.37%)'):
    r = o(t); assert refused(r, '700.00', ON), (t, r)
r = o('research target (12m) moves from $640.03 to $700.00 (+12.15%)'); assert refused(r, 'starts from', '640.03'), r
r = o('research target (12m) moves up from $624.18 on the deal'); assert refused(r, "can't be read"), r
r = o('research target (12m) under the slower advertising path and the lower margin that the new contract brings with it ends at $700.00'); assert refused(r, "can't be read"), r
assert c('**Booked now**: APP research target (12m) was $600.00 on Dec 1.\n**Book**: research target (12m) $639.78 (+2.5%). Pick if: it holds.') is None
r = c('**Today**: APP research target (12m) is $640.03.\n**Book**: research target (12m) $639.78 (+2.5%). Pick if: it holds.'); assert refused(r, '$640.03 is called'), r
r = c('Intro for APP.\n- **Book**: research target (12m) $700.00 (+9.37%).\n  Pick if: it holds.'); assert refused(r, ON), r
assert c('Intro for APP.\n- **Book**: research target (12m) $639.78 (+2.5%).\n  Pick if: it holds.\n- **Leave**: stays.\n  Pick if: not.') is None
r = o('research target (12m) $624.18 (0.00%), would be $700.00'); assert refused(r, '700.00', ON), r
x = '**A**: one\nmore\n**B**: two\nPick if: b\ntail\n**C**: three. Pick if: c'  # every line lands in exactly one of the two
assert m.split_options(x) == (['**B**: two\nPick if: b', '**C**: three. Pick if: c'], '**A**: one\nmore\ntail'), m.split_options(x)
# the figure needs its change beside it, or words bound to it that say it is unchanged
L = m.live(patch={}); miss = lambda t: m.option_missing({'options': [{'label': 'A', 'consequence': t}]}, 'APP', L)
for t in ('research target (12m) would be $624.18', 'round research target (12m) $640.03; P/E stays 30x', 'round research target (12m) $700.00, booked', 'China revenue $8B'): assert miss(t) == ['A'], t
for t in ('research target (12m) stays $624.18', 'round research target (12m) $640.03, unchanged', 'research target (12m) $639.78 (+2.5%)', 'No model change.'): assert miss(t) == [], t
r = o('Research target (12m) $624.18.', q='1. APP: book it? Research target (12m) $640.03 today.'); assert refused(r, '$640.03 is called'), r
# "driver model value" never names the figure; his "blended" is the research target (12m)
for t in ('APP: driver model value $640.03.', 'APP $640.03 driver model value.', 'APP driver model value per share: $221.38.', 'APP driver model value would be $221.38.'):
    r = c(t); assert refused(r, 'would be $X (+Y%)'), (t, r)
for t in ('The old card said "driver model value $221.38" for APP.', '> driver model value $221.38', 'APP driver model value of China revenue $8B.',
          'APP blended target $624.18.', 'APP blended research target (12m) $624.18.'):
    assert c(t) is None, (t, c(t))
r = c('APP blended target $517.36.'); assert refused(r, 'is the live 12-month target'), r
r = c('Intro for APP.\n- **Book**: round research target (12m) $655.00 (+2.3%). Pick if: it holds.'); assert refused(r, 'also gives the live one'), r
assert c('APP live research target (12m) $624.18.\n- **Book**: round research target (12m) $655.00 (+2.3%). Pick if: it holds.') is None
# 9. not checked: other tools, posts with no target label, no data
assert m.check('Bash', {'command': 'echo research target (12m) $1'}) is None
assert c('APP closed at $491.71.') is None and c('Plain text, no figures.') is None
os.environ_saved = m.VAL; m.VAL = tempfile.mkdtemp()
assert c('AppLovin: research target (12m) $640.03.') is None   # no runs: fails open
m.VAL = os.environ_saved
# 10. replay reads a saved activity body
f = os.path.join(tempfile.mkdtemp(), 'p.jsonl')
open(f, 'w').write(json.dumps({'at': '2026-12-19T12:00:00Z', 'text': json.dumps({'kind': 'status', 'text': 'APP research target (12m) $640.03.'})}) + '\n')
import contextlib, io
out = io.StringIO()
with contextlib.redirect_stdout(out): m.replay(f)
assert '1 of 1 refused' in out.getvalue(), out.getvalue()
print('target_label_check tests passed')
