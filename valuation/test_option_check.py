"""Tests for option_check.py on toy model sets in a temporary folder (no network, nothing in the project is written).
Run: python3 -m pytest -q test_option_check.py"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judgment_check as JC, model_engine as ME, option_check as OC, scoped_finish as SF
import pytest


class TL:
    """What option_check uses of thread-guard's target_label_check, on the one form the cards use."""
    import re
    NAMES = {'AVGO': 'Broadcom', 'MU': 'Micron'}
    NO_MODEL_CHANGE = re.compile('no model change', re.I)

    @staticmethod
    def options(t):
        return [dict(shown=m[2], pct=float(m[3]), unchanged='stays' in m[0], round=bool(m[1]))
                for m in TL.re.finditer(r'(round )?research target \(12m\) (?:stays |would be |of )?\$([\d.,]+?)[, (]+([+-]?[\d.]+)%', t, TL.re.I)]

    @staticmethod
    def names_in(t, known): return [s for s in known if s in t or known[s] in t]


KEEP, UP, BAD = ('Keep the current path', 'Research target (12m) stays $100.00, 0.00%.'), ('Grow with networking', 'Research target (12m) would be $110.00 (+10.00%).'), ('Fall first', 'Research target (12m) would be $90.00 (-10.00%).')
Q = 'How fast do optics grow?'


@pytest.fixture
def W(tmp_path, monkeypatch):
    """put(sym, day, ...) writes a round; ask(options, ...) posts a card; W.fails / W.known: what the model checks answer."""
    monkeypatch.setattr(OC, 'RUNS', str(tmp_path))
    class S: fails, known = {}, []
    monkeypatch.setattr(JC, '_unbookable', lambda D, s, d, c: [f"{o['label']}: {x}" for o in c['options'] for x in S.fails.get(o['label'], [])])
    monkeypatch.setattr(SF, 'known_failures', lambda D, s, d, c: S.known)

    def put(sym='AVGO', day='2026-11-20', rt=(100, 110, 90), card=True, stale=False):
        p = tmp_path / day / sym / 'supervisor.json'; p.parent.mkdir(parents=True, exist_ok=True)
        d = dict(model=dict(reconciled_inputs=dict(drivers=[dict(id='optics', quarters=[1, 2])], day=day)))
        p.write_text(json.dumps(d)); h = 'old' if stale else ME.set_hash(str(p))
        d['judgment_alternatives_sized'] = dict(set_hash=h, base_target=rt[0])
        d['judgment_alternatives'] = [dict(item='optics', alternatives=[dict(aid=f'a{i}', build='b', patch=[dict(path='drivers[id=optics].quarters', value=[i, i])], research_target=v, sized=dict(set_hash=h)) for i, v in enumerate(rt[1:], 1)])]
        d['judgment_calls_for_kilian'] = [dict(item='optics', question=Q, options=[dict(label=KEEP[0], booked=True), dict(label=UP[0], alt='a1'), dict(label=BAD[0], alt='a2')])] if card else []
        p.write_text(json.dumps(d))
    S.put = staticmethod(put)
    S.ask = staticmethod(lambda opts=(KEEP, UP, BAD), q=f'1. AVGO: {Q}', ctx='', reason='': OC.check(dict(question=q, reason=reason, options=[dict(label=l, consequence=c) for l, c in opts]), ctx, TL))
    return S


def test_a_sound_card_goes_out(W):
    W.put(); assert W.ask() == []


def test_an_option_the_model_checks_refuse_stops_the_card(W):
    """AVGO optics card 2026-12-22."""
    W.put(); W.fails = {UP[0]: ['[quarter-seam] falls 9.2%']}; r = W.ask()
    assert len(r) == 1 and 'AVGO: Grow with networking' in r[0] and '9.2%' in r[0]


def test_a_hand_written_card_that_moves_a_target_is_refused_with_the_way_to_post_it(W):
    W.put(card=False); r = W.ask(); assert len(r) == 1 and 'in no model set' in r[0] and 'decision_proof.py render' in r[0]
    W.put(); assert 'in no model set' in W.ask((KEEP, ('Another option', UP[1])))[0], 'one changed label is another card'


def test_a_card_that_moves_no_target_is_left_alone(W):
    assert W.ask((('Sell a third', 'No model change.'), ('Hold', 'No model change.'))) == []
    assert W.ask((KEEP, ('Do it later', 'Research target (12m) stays $100.00, 0.00%.'))) == []


def test_a_figure_must_be_its_own_options(W):
    W.put(); r = W.ask((KEEP, (UP[0], BAD[1]), (BAD[0], UP[1])))
    assert len(r) == 2 and all('is not what this option is sized at' in x for x in r)


def test_a_model_changed_after_sizing_is_sized_again_first(W):
    W.put(stale=True); r = W.ask(); assert len(r) == 1 and 'was sized' in r[0] and 'judgment_check.py size 2026-11-20 AVGO' in r[0]


def test_keeping_a_live_figure_that_fails_is_offered_with_its_problem_told(W):
    W.put(); say = 'Revenue falls 6.9% in one quarter with no source for it.'
    W.known = [('seam|optics', 'falls -6.9%', '')]; assert 'known_failures' in W.ask()[0]
    W.known = [('seam|optics', 'falls -6.9%', say)]; assert 'leaves out the known problem' in W.ask(ctx='Optics is the open call.')[0]
    assert W.ask(ctx=f'Optics is the open call. {say}') == []


def test_the_newest_round_that_holds_the_card_is_judged(W):
    W.put(); W.put(day='2026-12-11', rt=(100, 111, 90)); r = W.ask(); assert len(r) == 1 and '$110.00' in r[0]
    W.put(day='2026-12-11', card=False); assert W.ask() == []


def test_a_finished_round_is_judged_on_its_own_set(W, monkeypatch):
    import forecast_lint
    W.put(card=False); bad = []; monkeypatch.setattr(forecast_lint, 'round_fail', lambda D, s, sup=None: bad)
    go = lambda v: W.ask((('Leave it', 'Research target (12m) stays $95.00, 0.00%.'), ('Put it live', f'Round research target (12m) ${v} (+5.26%).')), q='1. AVGO: put the round live?')
    assert go('100.00') == []
    bad.append(dict(rule='seam', where='optics', why='falls')); assert 'round itself fails' in go('100.00')[0]
    assert 'in no model set' in go('101.00')[0]


def test_a_finished_round_changed_after_sizing_is_sized_again_first(W):
    W.put(card=False, stale=True); r = W.ask((('Leave it', 'Research target (12m) stays $95.00, 0.00%.'), ('Put it live', 'Round research target (12m) $100.00 (+5.26%).')), q='1. AVGO: put the round live?')
    assert len(r) == 1 and 'changed after it was sized' in r[0]


def test_two_companies_figures_may_not_trade_places(W):
    W.put(); W.put(sym='MU', rt=(50, 55, 45))
    t = lambda a, b: f'Broadcom research target (12m) would be ${a}; Micron research target (12m) would be ${b}.'
    go = lambda up: W.ask(((KEEP[0], t('100.00 (+0.00%)', '50.00 (+0.00%)')), (UP[0], up), (BAD[0], t('90.00 (-10.00%)', '45.00 (-10.00%)'))), q=f'1. {Q}')
    assert go(t('110.00 (+10.00%)', '55.00 (+10.00%)')) == []
    r = go(t('55.00 (+10.00%)', '110.00 (+10.00%)')); assert len(r) == 2 and 'stands for AVGO' in r[0]


def test_an_error_or_a_run_too_long_refuses(W, monkeypatch):
    W.put(); monkeypatch.setattr(JC, '_unbookable', lambda *a: 1 / 0); assert 'could not be checked (ZeroDivisionError' in W.ask()[0]
    def slow(*a):
        try: time.sleep(5)
        except Exception: pass  # as last_step.collect does with a check that fails
        return []
    monkeypatch.setattr(OC, 'LIMIT', 1); monkeypatch.setattr(JC, '_unbookable', slow); assert 'not finished in 1 seconds' in W.ask()[0]


def test_the_limit_is_under_the_hooks_own():
    import glob
    for p in glob.glob('/root/.claude/plugins/synced/*/thread-guard/hooks/hooks.json'):
        for g in json.load(open(p))['hooks']['PreToolUse']:
            for h in g['hooks']:
                if h['command'].endswith(' card_check.py') and os.path.exists(os.path.join(os.path.dirname(p), 'card_check.py')) and 'import option_check' in open(os.path.join(os.path.dirname(p), 'card_check.py')).read():
                    assert h['timeout'] > OC.LIMIT


def test_a_list_of_options_that_is_no_choice_stops_the_card(monkeypatch):
    """Meta's ad growth card 2026-12-23: what the reader's grades say of a card reaches the sending check through judgment_check._unbookable."""
    import option_read
    d = dict(judgment_alternatives=[dict(item='x', alternatives=[dict(aid='a1', patch=[dict(path='p', value=1)])])]); c = dict(item='x', options=[dict(label='WARC', alt='a1')])
    monkeypatch.setattr(option_read, 'problems', lambda *k: []); monkeypatch.setattr(SF, 'would_fail', lambda *k: None); monkeypatch.setattr(option_read, 'choice_problems', lambda *k: ['WARC: no option: it is weak'])
    assert JC._unbookable('D', 'T', d, c) == ['WARC: no option: it is weak']
