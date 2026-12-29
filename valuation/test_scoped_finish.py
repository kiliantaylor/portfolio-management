"""RULES.md 28: the scoped finish refuses new findings and findings on what the change touches; older untouched ones are info."""
import copy, scoped_finish as SF


def _set():
    return dict(sources=[dict(title='old consensus', url='u1'), dict(title='filing', url='u2'), dict(title='IDC', url='u3')],
                model=dict(reconciled_inputs=dict(
                    drivers=[dict(id='acie', quarters=[1, 2, 3], note='src 3'), dict(id='gm', quarters=[0.7, 0.7, 0.7])],
                    inputs_detail=[dict(input='rev', value='x', source_ids=[1]), dict(input='tax', value='21%', source_ids=[2])],
                    driver_build=dict(quarters=dict(constants=dict(oth_inc=[1, 1]))))),
                judgment_alternatives=[dict(item='acie', alternatives=[dict(build='lower', patch=[dict(path='drivers[id=acie].quarters[1:3]', scale=0.9)], fv_effect_pct=-2)]),
                                       dict(item='gm', alternatives=[dict(build='gm 0.68', patch=[dict(path='drivers[id=gm].quarters[1:3]', value=[0.68, 0.68])])])],
                judgment_calls_for_kilian=[])


def _fix(S):
    T = copy.deepcopy(S); RI = T['model']['reconciled_inputs']
    RI['driver_build']['quarters']['cash_tax_share'] = {'Q1': 0.93}
    RI['inputs_detail'] = [r for r in RI['inputs_detail'] if r['input'] != 'tax'] + [dict(input='tax', value='21%', source_ids=[2]), dict(input='cash taxes', value='0.93', source_ids=[2])]
    T['judgment_alternatives'].append(dict(item='cash taxes', alternatives=[dict(build='1.0', patch=[dict(path='driver_build.quarters.cash_tax_share', value={'Q1': 1.0})])]))
    T['judgment_alternatives'][0]['alternatives'][0]['fv_effect_pct'] = -2.5  # a re-size is not a change
    return T


def test_patch_tokens():
    assert SF.patch_tokens('drivers[id=acie].quarters[8:16]') == ('drivers', 'acie', 'quarters')
    assert SF.patch_tokens('horizon_multiples[0].value') == ('horizon_multiples', 0, 'value')


def test_his_older_picks_are_printed_whole():
    assert SF._LEN(dict(text='x' * 900)) == 400 and SF._LEN(dict(text='a card, then add to reconciled_inputs.older_picks')) is None  # source: the length of the other lines


def test_touched_is_the_change_only():
    S = _set(); T = SF.touched(S, _fix(S))
    assert T['rows'] == {'cash taxes'}  # the re-appended 'tax' row is unchanged
    assert T['items'] == {'cash taxes'}  # acie re-size and gm untouched
    assert T['sources'] == {2} and T['urls'] == {'u2'}
    assert not T['drivers']


def test_alternative_on_changed_path_is_touched():
    S = _set(); A = copy.deepcopy(S); A['model']['reconciled_inputs']['drivers'][1]['quarters'][2] = 0.71
    T = SF.touched(S, A)
    assert 'gm' in T['items'] and 'acie' not in T['items'] and T['drivers'] == {'gm'}


def _f(check, key, hay='', urls=(), srcs=(), value=None):
    return dict(check=check, key=f'{check}|{key}', text=key, hay=hay, urls=set(urls), srcs=set(srcs), value=value)


def _words(S, extra=False):
    """NFLX 2026-12-22: one sentence of one row changes; both rows cite the same source."""
    S = copy.deepcopy(S); A = copy.deepcopy(S)
    for X, t in ((S, 'the 10-Q names no cause'), (A, 'the 10-Q names a one-off cost')):
        X['model']['reconciled_inputs']['inputs_detail'] += [dict(input='int_exp', value='x', derivation=t, source_ids=[2]), dict(input='oth_inc', value='y', source_ids=[2])]
    if extra: A['model']['reconciled_inputs']['inputs_detail'][-2]['quarters'] = [1, 2]
    return S, A


def test_a_sentence_edit_is_not_held_for_what_was_open():
    S, A = _words(_set()); T = SF.touched(S, A)
    other = _f('forecast_lint', 'oth_inc share', 'oth_inc derivation', srcs=[2])  # another row, same source
    step = _f('forecast_lint', 'int_exp step', 'int_exp quarters', value=1.0)  # the row's own figures, unchanged
    page = _f('timeliness', 'u2', 'src 2', urls=['u2'])  # about the source the edited sentence rests on
    call = _f('speaker (RULES 15)', 'speaker', srcs=[2])
    assert SF.classify([other, step, page, call], [other, step, page, call], T) == ([dict(page, why='cites a touched source'), dict(call, why='cites a touched source')], [dict(other, why=None), dict(step, why=None)])
    R, _ = SF.classify([step], [dict(step, text='int_exp step, now called flat'), _f('forecast_lint', 'new one', 'int_exp')], T)
    assert len(R) == 2, 'a finding the words changed, or a new one, refuses'
    for B in (_words(_set(), True)[1], dict(A, sources=A['sources'][:1] + [dict(title='filing, amended', url='u2')] + A['sources'][2:])):  # a figure too, or the source itself
        assert SF.classify([step, other], [step, other], SF.touched(S, B))[0]


def test_a_newly_cited_source_holds_the_fix():
    S, A = _words(_set()); row = lambda X: X['model']['reconciled_inputs']['inputs_detail'][-2]
    row(S)['derivation'] = 'the 10-Q names no cause'; row(A)['derivation'] = 'the IDC table names a cause [src 3]'
    f = _f('forecast_lint', 'acie overtaken', 'acie', srcs=[3]); assert [x['why'] for x in SF.classify([f], [f], SF.touched(S, A))[0]] == ['cites a touched source']


def test_a_figure_stored_as_text_is_a_figure():
    """AMZN's rows hold values such as "4.611% on net debt now": changing one is no wording change."""
    S, A = _words(_set()); row = lambda X: X['model']['reconciled_inputs']['inputs_detail'][-2]
    row(S)['value'], row(A)['value'] = '4.611% on net debt now', '4.2% on net debt now'
    f = _f('forecast_lint', 'int_exp step', 'int_exp quarters', value=1.0); assert SF.classify([f], [f], SF.touched(S, A))[0]
    S, A = _words(_set())
    for X, t in ((S, 'units * price'), (A, 'units * list_price')): X['model']['reconciled_inputs'].setdefault('driver_build', {}).setdefault('quarters', {})['segments'] = {'int_exp': t}
    assert not any('segments' in n for n in SF.touched(S, A)['words'])
    S, A = _words(_set()); rows = lambda X: X['model']['reconciled_inputs']['inputs_detail']
    rows(A)[-1]['source_ids'] = [2, 3]; rows(A)[-1]['derivation'] = rows(S)[-1]['derivation'] = 'x [src 2]'; rows(S)[-2]['source_ids'] = rows(A)[-2]['source_ids'] = [2, 3]
    f = _f('forecast_lint', 'acie overtaken', 'acie', srcs=[3]); assert SF.classify([f], [f], SF.touched(S, A))[0], 'one touched row newly cites what another already did'


def test_an_edited_alternative_is_judged_whole():
    S, A = _words(_set()); A['judgment_alternatives'][1]['note'] = 'two words'; S['judgment_alternatives'][1]['note'] = 'other words'
    f = _f('judgment_check', 'gm: no reason', 'gm: gm 0.68'); assert SF.classify([f], [f], SF.touched(S, A))[0]


def test_a_sentence_finding_is_known_by_its_words():
    import forecast_lint, timeliness, speaker, judgment_check, consensus_gap, json, os, tempfile
    keep = [(m, k, getattr(m, k)) for m, k in ((SF, 'RUNS'), (consensus_gap, 'round_fail'), (timeliness, 'gate_check'), (speaker, 'check_set'), (speaker, 'refuse'), (judgment_check, 'check'), (forecast_lint, 'round_fail'))]
    d = tempfile.mkdtemp(); os.makedirs(f'{d}/D/S')
    try:
        SF.RUNS = d; none = lambda *a, **k: []
        for m, k, _ in keep[1:-1]: setattr(m, k, none)
        def keys(*says):
            S = _set(); S['model']['reconciled_inputs']['drivers'][0]['derivation'] = ' '.join(says); json.dump(S, open(f'{d}/D/S/supervisor.json', 'w'))
            forecast_lint.round_fail = lambda *a, **k: [x for x in forecast_lint.wording(S['model']['reconciled_inputs'])]
            return {f['key'] for f in SF.findings('D', 'S') if f['check'].startswith('forecast_lint')}
        bad, bad2 = 'Revenue is back-solved to the FY2027 guide.', 'Volume is back-solved to the FY2027 guide.'
        a = keys(bad); assert a, 'the example is a finding'
        assert keys('Orders rose in May.', bad) == a, 'a sentence added before it does not make it new'
        assert keys(bad2) and not keys(bad2) & a, 'one bad sentence rewritten into another is new'
        assert len(keys(bad, bad)) == 2 * len(a)
    finally:
        for m, k, v in keep: setattr(m, k, v)


def test_a_figure_elsewhere_does_not_hold_the_sentence_row():
    S, A = _words(_set()); A['model']['reconciled_inputs']['drivers'][1]['quarters'][2] = 0.71
    step, gm = _f('forecast_lint', 'int_exp step', 'int_exp quarters'), _f('forecast_lint', 'gm step', 'gm quarters')
    R, I = SF.classify([step, gm], [step, gm], SF.touched(S, A))
    assert [f['key'] for f in R] == [gm['key']] and [f['key'] for f in I] == [step['key']]


def test_classify():
    S = _set(); T = SF.touched(S, _fix(S))
    old_stale = _f('timeliness', 'u3', 'src 3 IDC', urls=['u3'])  # NVDA's IDC row: open before, untouched
    old_alt = _f('judgment_check', 'alt-base-moved|acie: lower', 'acie: lower')
    old_on_src = _f('timeliness', 'u2', 'src 2', urls=['u2'])  # open before, but the change cites src 2
    cons = _f('consensus_gap', 'consensus-gap:eps:2027', 'consensus eps 2027', value=10.0)
    before = [old_stale, old_alt, old_on_src, cons]
    new_card = _f('judgment_check', 'unlisted|cash taxes', 'cash taxes')
    after = [old_stale, old_alt, old_on_src, dict(cons, value=10.4), new_card]
    R, I = SF.classify(before, after, T)
    assert {f['key'] for f in I} == {old_stale['key'], old_alt['key']}
    assert {f['key'] for f in R} == {old_on_src['key'], cons['key'], new_card['key']}


def _round(tmp_path, monkeypatch, v_after):
    """A finished gated round under a temp RUNS, a fake engine that writes model_fair_value v_after, checks stubbed out."""
    import json, sys, types
    rd = tmp_path / 'runs' / 'U' / 'X'; rd.mkdir(parents=True)
    (rd / 'citation_audit.json').write_text(json.dumps(dict(clean=True)))
    (rd / 'model_engine.json').write_text(json.dumps(dict(model_fair_value=100.0)))
    S = _set(); (rd / 'supervisor.json').write_text(json.dumps(S))
    (tmp_path / 'model_engine.py').write_text(
        'import json,sys\njson.dump(dict(model_fair_value=%r), open("runs/%%s/%%s/model_engine.json" %% (sys.argv[2], sys.argv[3]), "w"))\n' % v_after)
    build = tmp_path / 'build.py'
    build.write_text('import json\np=%r\nS=json.load(open(p))\nS["model"]["reconciled_inputs"]["drivers"][1]["quarters"][2]=0.71\n'
                     'json.dump(S,open(p,"w"))\n' % str(rd / 'supervisor.json'))
    monkeypatch.setattr(SF, 'RUNS', str(tmp_path / 'runs')); monkeypatch.setattr(SF, 'HERE', str(tmp_path))
    monkeypatch.setattr(SF, 'findings', lambda U, s: [])
    monkeypatch.setitem(sys.modules, 'judgment_check', types.SimpleNamespace(size=lambda U, s: None))
    monkeypatch.setitem(sys.modules, 'last_step', types.SimpleNamespace(judge=lambda *a: ([], []), tie=lambda *a: {}))
    return rd, S, str(build)


def test_pick_recheck_refusal_undoes_the_build(tmp_path, monkeypatch):
    """The pick re-check is judged with the other checks, before the engine: a refusal leaves the round byte for byte as it was."""
    import sys, types, pytest
    rd, S, build = _round(tmp_path, monkeypatch, 100.5); was = (rd / 'supervisor.json').read_bytes(); asked = []
    f = dict(check='pick re-check', key='k', text='t', hay='', urls=set(), srcs=set(), value=None, why='on something this fix changed')
    monkeypatch.setitem(sys.modules, 'last_step', types.SimpleNamespace(judge=lambda U, s, bef, when: asked.append(when) or ([f] if 'tail' in when else [], []),
                        tie=lambda *a: {}, before=lambda U, s: None, always=None))
    with pytest.raises(SystemExit) as e: SF.run('U', 'X', build)
    assert 'The build was undone' in str(e.value) and (rd / 'supervisor.json').read_bytes() == was
    lines, _, _, waits = SF.preview('U', 'X', build)
    assert len(lines) == 1 and waits == [] and asked == [('set', 'tail')] * 2, 'the check before a fix asks all the fix asks (Nvidia 2026-12-29)'
    f['text'] = 'driver gm: no independent reader has held its cuts and raises against their sources as it stands'; f['check'] = 'cuts, raises and jumps'
    lines, _, _, waits = SF.preview('U', 'X', build); assert lines == [] and len(waits) == 1, 'what a reader settles is listed apart'


def test_run_carries_small_fix(tmp_path, monkeypatch):
    """A fix of any size is carried: no minimum target move."""
    import json
    rd, S, build = _round(tmp_path, monkeypatch, 100.5)  # +0.5%: carried
    T, info, v0, tie = SF.run('U', 'X', build)
    assert v0 == 100.0 and T['drivers'] == ['gm']
    assert json.loads((rd / 'supervisor.json').read_text()) != S


def _lint(monkeypatch, tmp_path, *rules):
    """forecast_lint reads the set it is given (sup) or the round's file. rules: (key, where, test on the reconciled inputs)."""
    import forecast_lint, json
    def fail(U, s, sup=None, **k):
        S = sup if sup is not None else json.load(open(tmp_path / U / s / 'supervisor.json')); RI = S['model']['reconciled_inputs']
        return [dict(rule='r', key=key, where=where, why=key, value=None) for key, where, on in rules if on(RI)]
    monkeypatch.setattr(forecast_lint, 'round_fail', fail); monkeypatch.setattr(SF, 'RUNS', str(tmp_path))


def _sized(tmp_path, S, now, reviewed=None, commit=True, passed=True):
    """A round whose committed copy is S, whose last review saw `reviewed`, and whose file now holds `now`."""
    import json, subprocess
    rd = tmp_path / 'U' / 'X'; (rd / 'gate').mkdir(parents=True)
    g = lambda *a: subprocess.run(['git', '-C', str(tmp_path), '-c', 'user.name=t', '-c', 'user.email=t@t', *a], check=True, capture_output=True)
    if passed: (rd / 'citation_audit.json').write_text('{"clean": true}')
    if reviewed is not None: (rd / 'gate' / 'supervisor_r1.json').write_text(reviewed if isinstance(reviewed, str) else json.dumps(reviewed))
    if commit:
        (rd / 'supervisor.json').write_text(json.dumps(S)); g('init'); g('add', '-A'); g('commit', '-m', 'x')
    (rd / 'supervisor.json').write_text(json.dumps(now))
    return [[f['key'] for f in x] for x in SF.for_sizing('U', 'X', now)]


OLD = ('step', 'driver acie quarters', lambda RI: True)  # open whatever the edit does
GM = lambda RI: next(d for d in RI['drivers'] if d['id'] == 'gm')['quarters'][2]


def _gm(S, v):
    A = copy.deepcopy(S); A['model']['reconciled_inputs']['drivers'][1]['quarters'][2] = v; return A


def test_sizing_goes_on_past_a_failure_open_elsewhere(tmp_path, monkeypatch):
    """SNOW and NFLX 2026-12-22: sizing stopped on 3 and 6 failures that were there before the edit."""
    S = _set(); _lint(monkeypatch, tmp_path, OLD)
    assert _sized(tmp_path, S, _gm(S, 0.71), reviewed=S) == [[], ['step']]


def test_sizing_stops_on_a_failure_the_edit_adds(tmp_path, monkeypatch):
    """CRDO 2026-12-14: a fit to past shares was sized before finish refused it."""
    S = _set(); _lint(monkeypatch, tmp_path, OLD, ('fit', 'driver gm quarters', lambda RI: GM(RI) == 0.71))
    assert _sized(tmp_path, S, _gm(S, 0.71), reviewed=S) == [['fit'], ['step']]


def test_sizing_stops_on_an_older_failure_of_the_series_the_edit_changes(tmp_path, monkeypatch):
    S = _set(); _lint(monkeypatch, tmp_path, ('gm step', 'driver gm quarters', lambda RI: True))
    assert _sized(tmp_path, S, _gm(S, 0.71), reviewed=S) == [['gm step'], []]


def test_a_failure_committed_after_the_last_review_still_stops_sizing(tmp_path, monkeypatch):
    S = _set(); A = _gm(S, 0.71); _lint(monkeypatch, tmp_path, ('fit', 'driver gm quarters', lambda RI: GM(RI) == 0.71))
    assert _sized(tmp_path, A, A, reviewed=S) == [['fit'], []]


def test_every_failure_stops_sizing_when_nothing_can_be_compared(tmp_path, monkeypatch):
    S = _set(); _lint(monkeypatch, tmp_path, OLD)
    for i, k in enumerate((dict(passed=False, reviewed=S), dict(reviewed='{broken'), dict(commit=False, reviewed=S))):
        d = tmp_path / str(i); d.mkdir(); monkeypatch.setattr(SF, 'RUNS', str(d)); _lint(monkeypatch, d, OLD)
        assert _sized(d, S, _gm(S, 0.71), **k) == [['step'], []], k


def test_a_constant_goes_by_the_name_its_findings_carry():
    S = _set(); A = copy.deepcopy(S); A['model']['reconciled_inputs']['driver_build']['quarters']['constants']['oth_inc'] = [2, 2]
    f = _f('forecast_lint', 'oth_inc guess', 'driver_build constant oth_inc'); g = _f('forecast_lint', 'other', 'driver_build constant tax')
    R, I = SF.classify([f, g], [f, g], SF.touched(S, A)); assert R and R[0]['key'] == f['key'] and [x['key'] for x in I] == [g['key']]


def test_an_edited_option_is_no_edit_of_the_forecast(tmp_path, monkeypatch):
    """NFLX 2026-12-22: options and a card on sub_rev had changed since the review, its forecast had not; its older failures stopped sizing."""
    S = _set(); A = copy.deepcopy(S); A['judgment_alternatives'][1]['alternatives'][0]['patch'][0]['value'] = [0.6, 0.6]
    _lint(monkeypatch, tmp_path, ('gm step', 'driver gm quarters', lambda RI: True))
    assert _sized(tmp_path, S, A, reviewed=S) == [[], ['gm step']]
    f = _f('judgment_check', 'gm: no reason', 'gm: gm 0.68'); assert SF.classify([f], [f], SF.touched(S, A))[0], 'the option check still counts it'


def _opt(monkeypatch, tmp_path, patch, *rules):
    import last_step
    monkeypatch.setattr(last_step, 'numbers', lambda U, s, S: {})  # this toy set has no model to tie; test_last_step.py tests these checks
    S = _set(); _lint(monkeypatch, tmp_path, *rules); a = dict(build='o', patch=patch); S['judgment_alternatives'][1]['alternatives'] = [a]
    SF.would_fail('U', 'X', S, [a]); return S, a


def test_an_option_that_adds_a_failure_is_marked(tmp_path, monkeypatch):
    """AVGO optics card 2026-12-22: its second option jumped by a quarter's step the check refuses; the booked set did not."""
    P = [dict(path='drivers[id=gm].quarters[1:3]', value=[0.68, 0.9])]; bad = ('seam', 'driver gm quarters', lambda RI: GM(RI) == 0.9)
    assert len(_opt(monkeypatch, tmp_path, P, OLD, bad)[1]['would_fail']) == 1
    assert _opt(monkeypatch, tmp_path, [dict(P[0], value=[0.68, 0.68])], OLD, bad)[1]['would_fail'] == []  # OLD is elsewhere: no mark


def test_an_option_cannot_be_built_on_a_rejected_forecast(tmp_path, monkeypatch):
    bad = ('gm copied', 'driver gm quarters', lambda RI: GM(RI) == 0.7 and 'derivation' not in RI['drivers'][1])
    fig, own = dict(path='drivers[id=gm].quarters[1:3]', value=[0.68, 0.68]), dict(path='drivers[id=gm].derivation', value='plant costs, src 2')
    W = lambda p: _opt(monkeypatch, tmp_path, p, bad)[1]['would_fail']
    assert any('scales or adds' in x for x in W([dict(path='drivers[id=gm].quarters[1:3]', scale=0.9)]))
    assert any('no derivation of its own' in x for x in W([fig]))
    assert W([fig, own]) == []


def test_a_judged_option_is_judged_again_only_when_something_changed(tmp_path, monkeypatch):
    import forecast_lint
    S, a = _opt(monkeypatch, tmp_path, [dict(path='drivers[id=gm].quarters[1:3]', value=[0.68, 0.68])], OLD); n = []
    f = forecast_lint.round_fail; monkeypatch.setattr(forecast_lint, 'round_fail', lambda *x, **k: n.append(1) or f(*x, **k))
    a['fv_effect_pct'] = 3; SF.would_fail('U', 'X', S, [a]); assert not n
    S['model']['reconciled_inputs']['drivers'][0]['quarters'][0] = 9; SF.would_fail('U', 'X', S, [a]); assert n


def test_a_time_limit_leaves_no_copy_running(tmp_path):
    import os, signal, time, pytest
    class Late(BaseException): pass
    def late(*_): raise Late
    def one(i): (tmp_path / str(os.getpid())).touch(); time.sleep(30)
    old = signal.signal(signal.SIGALRM, late); signal.alarm(1)
    try:
        with pytest.raises(Late): SF._side_by_side(one, 2)
    finally: signal.alarm(0); signal.signal(signal.SIGALRM, old)
    pids = [int(p.name) for p in tmp_path.iterdir()]; assert pids
    for p in pids: assert os.waitpid(p, 0)[1] == signal.SIGKILL


def test_an_option_a_shared_figure_check_refuses_is_marked(tmp_path, monkeypatch):
    """COHR dc_mor 2026-12-22: an option on a figure several names share would be refused when booked; the live set was not."""
    import last_step
    S, a = _opt(monkeypatch, tmp_path, [dict(path='drivers[id=gm].quarters[1:3]', value=[0.68, 0.68])], OLD); assert a['would_fail'] == []
    monkeypatch.setattr(last_step, 'numbers', lambda U, s, S: {'shared drivers': dict(found=[['gm differs', 'gm']] if GM(S['model']['reconciled_inputs']) == 0.68 else [], void=None, unsaved=[])})
    monkeypatch.setattr(SF, '_shared', lambda s: 'the shared file changed'); SF.would_fail('U', 'X', S, [a])
    assert len(a['would_fail']) == 1 and a['would_fail'][0].startswith('shared drivers: gm differs')


def test_a_tied_companys_new_figure_voids_the_stored_answer(monkeypatch):
    import shared_inputs
    v = [1]; monkeypatch.setattr(shared_inputs, 'own_values', lambda sym, labels, D=None: ('r', v)); a, b = SF._shared('NVDA'), SF._shared('CRDO')
    v[0] = 2; assert SF._shared('NVDA') != a and SF._shared('CRDO') == b


def test_known_failures_are_those_on_what_the_card_changes(tmp_path, monkeypatch):
    S = _set(); _lint(monkeypatch, tmp_path, OLD, ('gm step', 'driver gm quarters', lambda RI: True))
    S['judgment_alternatives'][1]['alternatives'][0]['aid'] = 'a1'
    card = dict(item='gm', options=[dict(label='keep', booked=True), dict(label='cut', alt='a1')])
    K = SF.known_failures('U', 'X', S, card); assert len(K) == 1 and 'gm step' in K[0][1] and K[0][2] == '', K  # OLD is on another figure
    assert SF.known_failures('U', 'X', S, dict(card, known_failures={K[0][0]: 'Margin steps with no source.'}))[0][2] == 'Margin steps with no source.'
    assert SF.known_failures('U', 'X', S, dict(card, options=card['options'][1:])) == []  # nothing is kept


def test_side_by_side_keeps_the_order_and_judges_a_lost_one_again():
    import os
    me = os.getpid(); assert SF._side_by_side(lambda i: i * i, 9) == [i * i for i in range(9)]
    def dies(i):
        if i == 2 and os.getpid() != me: os._exit(3)
        return i
    assert SF._side_by_side(dies, 5) == list(range(5))


def test_an_unreadable_option_is_marked(tmp_path, monkeypatch):
    assert 'could not read it' in _opt(monkeypatch, tmp_path, [dict(path='drivers[id=none].quarters[1:3]', value=[1, 2])], OLD)[1]['would_fail'][0]


def test_marks_hold_after_a_sizing_and_fall_when_a_call_is_decided(tmp_path, monkeypatch):
    """Sizing writes its own summary after the marks: it must not void them, or every option is checked again at the card."""
    import forecast_lint
    S, a = _opt(monkeypatch, tmp_path, [dict(path='drivers[id=gm].quarters[1:3]', value=[0.68, 0.68])], OLD); n = []
    f = forecast_lint.round_fail; monkeypatch.setattr(forecast_lint, 'round_fail', lambda *x, **k: n.append(1) or f(*x, **k))
    S['judgment_alternatives_sized'] = dict(utc='now', alternatives=1); S['citation_audit'] = dict(clean=True)
    SF.would_fail('U', 'X', S, [a]); assert not n
    S['judgment_calls_for_kilian'] = [dict(item='gm', status='decided', card_id='cmsg_1')]; SF.would_fail('U', 'X', S, [a]); assert n


def test_an_option_carries_the_drivers_derived_from_it(tmp_path, monkeypatch):
    import derived_sync
    def sync(d, U, s):
        q = d['model']['reconciled_inputs']['drivers']; q[0]['quarters'][2] = q[1]['quarters'][2] * 10; return []
    monkeypatch.setattr(derived_sync, 'apply', sync); bad = ('derived', 'driver acie quarters', lambda RI: RI['drivers'][0]['quarters'][2] == 9)
    assert _opt(monkeypatch, tmp_path, [dict(path='drivers[id=gm].quarters[1:3]', value=[0.68, 0.9])], bad)[1]['would_fail']


def test_a_reworded_note_of_a_constant_is_words_only():
    S = _set(); q = S['model']['reconciled_inputs']['driver_build']['quarters']; q['constants_note'] = dict(oth_inc='held, src 1')
    A = copy.deepcopy(S); A['model']['reconciled_inputs']['driver_build']['quarters']['constants_note']['oth_inc'] = 'kept, src 1'
    f = _f('forecast_lint', 'oth_inc guess', 'driver_build constant oth_inc'); assert SF.classify([f], [f], SF.touched(S, A))[0] == []
