"""RULES 7 source trace (Kilian 2026-12-08 "why did you not fix arpu from the start"): the T fix cited AT&T's 12-07 release for
internet and phone adds; the release's fiber ARPU figure bore on hi_arpu, which nobody traced. These tests rebuild that case."""
import copy, json, sys, types
import source_trace as ST, scoped_finish as SF

URL = 'https://www.prnewswire.com/att-1207.html'
REL = dict(title='AT&T press release 2026-12-07 (2026 adjusted EBITDA growth 4% or better; Q4 2026 ~400k postpaid phone, 500k+ internet '
                 'incl. 250k+ fiber net adds; fiber ARPU down y/y similar to Q3 -4.3%)', url=URL, date='2026-12-07')


def _set():
    D = [('pp_subs', 'Average postpaid phone subscribers (AT&T, Advanced Connectivity)', 'Postpaid phone net adds 2022-25'),
         ('ws_arpu', 'AC wireless service revenue per average postpaid phone', 'service revenue / phones'),
         ('hi_subs', 'Average consumer AT&T Fiber + Internet Air connections', 'fiber adds 5.5% of unconnected locations'),
         ('hi_arpu', 'Advanced home internet revenue per average connection', 'CFO: fiber ARPU -4% y/y in Q3 and Q4 2026'),
         ('ac_m', 'Advanced Connectivity EBITDA margin', 'AC EBITDA / service revenue'),
         ('cap_inv', 'Capital investment (capex + vendor financing payments)', 'capex guide')]
    Q = {'hi_arpu': [71.0, 71.2, 71.4, 71.58, 69.6, 69.3, 68.66, 68.06]}  # Q4 2026 68.06 = -4.92% y/y
    return dict(symbol='T', sources=[dict(title='10-Q', url='u1')],
                model=dict(reconciled_inputs=dict(drivers=[dict(id=i, label=l, source=s, quarters=list(Q.get(i, [1.0, 1.0, 1.0]))) for i, l, s in D],
                                                  inputs_detail=[dict(input='tax rate', value='21%')],
                                                  driver_build=dict(quarters=dict(constants=dict(eqs=[1, 1]))))))


def _fix(S, drivers=('hi_subs', 'pp_subs', 'ac_m')):
    A = copy.deepcopy(S); A['sources'].append(REL)
    for d in A['model']['reconciled_inputs']['drivers']:
        if d['id'] in drivers: d['quarters'][2] = 0.9
    return A


def _trace(A, *entries):
    A['source_trace'] = [dict(src=URL, figure=f, drivers=d) for f, d in entries]
    return A


ADDS = [('2026 adjusted EBITDA growth 4% or better', {'ac_m': 'changed'}), ('Q4 ~400k postpaid phone net adds', {'pp_subs': 'changed'}),
        ('Q4 500k+ internet incl. 250k+ fiber net adds', {'hi_subs': 'changed'})]
ARPU_OK = {'hi_arpu': 'Q4 2026 $68.06 = -4.9% y/y already books it'}


def _problems(S, A, build=None):
    new, ch, q = ST.scope_fix(S, A, SF.touched(S, A), build)
    return ST.problems(A, new, ch, q)


def test_keys_one_figure_many_spellings():
    assert ST.keys_of('~400k') == ST.keys_of('400,000') == ['400000']
    assert ST.keys_of('-4.3%') == ST.keys_of('4.3% decline') == ['4.3%']
    assert ST.keys_of('FY2026 Q4 2026-12-07 [78] Ex.99.2 8-K 12-04 11/24/2026') == []


def test_release_figures_map_to_their_drivers():
    S = _set(); co = ST.company_words('T'); T = ST.targets(S['model']['reconciled_inputs'], co)
    hits = {k: ST.bears_on(cl, sg, T, co) for k, cl, sg in ST.figures(REL['title'], co)}
    assert hits == {'4%': ['ac_m'], '400000': ['pp_subs'], '500000': ['hi_subs'], '250000': ['hi_subs'], '4.3%': ['hi_arpu']}


def test_untraced_release_refuses_every_figure():
    S = _set(); bad = _problems(S, _fix(S))
    assert len(bad) == 5 and any('4.3%' in b and 'hi_arpu' in b for b in bad)


def test_the_t_miss_refuses():
    """Adds traced, ARPU not: the 12-08 build. Refused on hi_arpu alone."""
    S = _set(); bad = _problems(S, _trace(_fix(S), *ADDS))
    assert len(bad) == 1 and '4.3%' in bad[0] and 'hi_arpu' in bad[0]


def test_figure_traced_but_driver_left_out_refuses():
    S = _set(); A = _trace(_fix(S), *ADDS, ('Q4 fiber ARPU -4.3% y/y', {'hi_subs': 'connections are counts: Q4 avg 14.05M unchanged'}))
    assert any('bears on hi_arpu' in b for b in _problems(S, A))


def test_changed_must_be_true_and_reason_needs_a_number():
    S = _set()
    assert any('marked changed but did not change' in b for b in _problems(S, _trace(_fix(S), *ADDS, ('fiber ARPU -4.3%', {'hi_arpu': 'changed'}))))
    assert any('own model value' in b for b in _problems(S, _trace(_fix(S), *ADDS, ('fiber ARPU -4.3%', {'hi_arpu': 'already in'}))))
    assert any('not a driver' in b for b in _problems(S, _trace(_fix(S), *ADDS, ('fiber ARPU -4.3%', {'arpu_x': 'changed'}))))


def test_any_text_with_a_digit_does_not_pass():
    """Kilian 2026-12-08 "can putting any text get past this?": the reason must quote hi_arpu's own value or change as the set holds it."""
    S = _set()
    for why in ('checked 2026 release, no change needed', 'Q4 ARPU looks fine, 12.34 reviewed', 'fiber ARPU -4.3% is already in the model',
                'Q4 2026 $70.12 already books the decline'):
        bad = _problems(S, _trace(_fix(S), *ADDS, ('fiber ARPU -4.3%', {'hi_arpu': why})))
        assert any("own model value" in b for b in bad), why
    for why in ('Q4 2026 $68.06 already books it', 'Q4 2026 -4.9% y/y already books it', 'Q3 2026 68.66, Q4 68.06 (-0.9% q/q)'):
        assert _problems(S, _trace(_fix(S), *ADDS, ('fiber ARPU -4.3%', {'hi_arpu': why}))) == [], why


def test_traced_passes_changed_or_reasoned():
    S = _set()
    assert _problems(S, _trace(_fix(S, ('hi_subs', 'pp_subs', 'ac_m', 'hi_arpu')), *ADDS, ('fiber ARPU -4.3%', {'hi_arpu': 'changed'}))) == []
    assert _problems(S, _trace(_fix(S), *ADDS, ('fiber ARPU -4.3%', ARPU_OK))) == []


def test_build_docstring_quotes_are_traced(tmp_path):
    S = _set(); A = _trace(_fix(S), *ADDS, ('fiber ARPU -4.3%', ARPU_OK))
    b = tmp_path / 'build.py'
    b.write_text('"""Release: "the Company expects postpaid phone churn of 0.9% in Q4"."""\n')
    assert any('build quote' in x and '0.9%' in x for x in _problems(S, A, str(b)))


def test_scoped_finish_refuses_and_undoes(tmp_path, monkeypatch):
    """name_update.py fix: the untraced ARPU figure refuses inside scoped_finish.run, so the build is undone."""
    rd = tmp_path / 'runs' / 'U' / 'T'; rd.mkdir(parents=True)
    (rd / 'citation_audit.json').write_text(json.dumps(dict(clean=True)))
    S = _set(); (rd / 'supervisor.json').write_text(json.dumps(S))
    A = _trace(_fix(S), *ADDS)
    build = tmp_path / 'build.py'
    build.write_text('import json\njson.dump(%r, open(%r, "w"))\n' % (A, str(rd / 'supervisor.json')))
    monkeypatch.setattr(SF, 'RUNS', str(tmp_path / 'runs')); monkeypatch.setattr(ST, 'RUNS', str(tmp_path / 'runs')); monkeypatch.setattr(ST, 'CK', str(tmp_path / 'ck'))
    monkeypatch.setattr(SF, 'findings', lambda U, s: [])
    monkeypatch.setitem(sys.modules, 'judgment_check', types.SimpleNamespace(size=lambda U, s: None))
    try:
        SF.run('U', 'T', str(build)); raise AssertionError('not refused')
    except SystemExit as e:
        assert 'source_trace (RULES 7)' in str(e.code) and 'hi_arpu' in str(e.code)
    assert json.loads((rd / 'supervisor.json').read_text()) == S


def test_full_update_scope_is_sources_new_since_base(tmp_path, monkeypatch):
    base = tmp_path / 'runs' / 'B' / 'T'; base.mkdir(parents=True); u = tmp_path / 'runs' / 'U' / 'T'; u.mkdir(parents=True)
    S = _set(); (base / 'supervisor.json').write_text(json.dumps(S))
    (u / 'update.json').write_text(json.dumps(dict(base='B'))); (u / 'supervisor.json').write_text(json.dumps(_trace(_fix(S), *ADDS)))
    monkeypatch.setattr(ST, 'RUNS', str(tmp_path / 'runs'))
    try:
        ST.refuse('U', 'T', 'gate'); raise AssertionError('not refused')
    except SystemExit as e:
        assert 'hi_arpu' in str(e.code) and 'src 1 ' not in str(e.code)


def test_every_reason_needs_the_independent_checker(tmp_path, monkeypatch):
    """Kilian 2026-12-08 "no i need you to guarantee an actual reason is given": a reason that passes the number floor still refuses
    until an independent checker answers ok; a no_reason answer refuses with its note; a rewritten reason is asked again."""
    monkeypatch.setattr(ST, 'CK', str(tmp_path / 'ck'))
    S = _set(); A = _trace(_fix(S), *ADDS, ('fiber ARPU -4.3%', ARPU_OK))
    scope = [(2, REL)]
    assert _problems(S, A) == []
    bad = ST.reason_check('U', 'T', A, scope)
    assert len(bad) == 1 and 'not yet checked' in bad[0] and (tmp_path / 'ck' / 'brief_U_T.md').exists()
    brief = (tmp_path / 'ck' / 'brief_U_T.md').read_text(); rid = ST.reasons('U', 'T', A, scope)[0]['id']
    assert rid in brief and 'hi_arpu' in brief and 'must not be the agent that wrote' in brief
    (tmp_path / 'ck' / 'U_T_result_1.json').write_text(json.dumps(dict(results=[dict(id=rid, result='no_reason', note='quotes a level, not why -4.3% is in it')])))
    bad = ST.reason_check('U', 'T', A, scope)
    assert len(bad) == 1 and 'REJECTED' in bad[0] and 'not why -4.3%' in bad[0]
    A2 = _trace(_fix(S), *ADDS, ('fiber ARPU -4.3%', {'hi_arpu': 'Q4 2026 $68.06 = -4.9% y/y: the fiber price cut is in Q4 already, plus Internet Air mix'}))
    rid2 = ST.reasons('U', 'T', A2, scope)[0]['id']; assert rid2 != rid
    assert ST.reason_check('U', 'T', A2, scope) == [], 'rewritten after the one round: nobody reads it again (Kilian 2026-12-29: "i told you one round and done what is this")'
    import step_check; monkeypatch.setattr(step_check, 'since', lambda U, s: '2099'); assert 'not yet checked' in ST.reason_check('U', 'T', A2, scope)[0], 'the next build has a round of its own'
    (tmp_path / 'ck' / 'U_T_result_1.json').write_text(json.dumps(dict(results=[dict(id=rid2, result='ok', note='mechanism and value match'), dict(id='zzz', result='ok')])))
    assert ST.reason_check('U', 'T', A2, scope) == []
    assert 'zzz' not in json.loads((tmp_path / 'ck' / 'U_T.json').read_text())['checked']


def test_a_reason_brought_up_to_date_is_not_checked_again(tmp_path, monkeypatch):
    """Vistra 2026-12-29: small fixes moved a driver, each reason that quotes it was written anew, and all of them went to a checker again."""
    import step_check
    monkeypatch.setattr(ST, 'CK', str(tmp_path / 'ck')); S = _set(); scope = [(2, REL)]; seen = []
    set_ = lambda why: _trace(_fix(S), *ADDS, ('fiber ARPU -4.3%', {'hi_arpu': why})); W = 'Q4 2026 $%s = -4.9%% y/y: the fiber price cut is in Q4 already'
    ST.reason_check('U', 'T', set_(W % '68.06'), scope); (tmp_path / 'ck' / 'U_T_result_1.json').write_text(json.dumps(dict(results=[dict(id=ST.reasons('U', 'T', set_(W % '68.06'), scope)[0]['id'], result='ok', note='n')])))
    assert ST.reason_check('U', 'T', set_(W % '68.06'), scope) == []
    monkeypatch.setattr(step_check, 'stands', lambda U, s, S1, was: seen.append(was) or set(was)); assert ST.reason_check('U', 'T', set_(W % '68.10'), scope) == [] and list(seen[0]) == ['driver hi_arpu']
    monkeypatch.setattr(step_check, 'since', lambda U, s: '2099')  # in a later build:
    assert 'not yet checked' in ST.reason_check('U', 'T', set_('Q4 2026 $68.10: another reason'), scope)[0], 'other words are another reason'
    monkeypatch.setattr(step_check, 'stands', lambda *a: set()); assert 'not yet checked' in ST.reason_check('U', 'T', set_(W % '71.00'), scope)[0], 'a driver that moved more is checked again'


def test_all_changed_needs_no_checker(tmp_path, monkeypatch):
    monkeypatch.setattr(ST, 'CK', str(tmp_path / 'ck'))
    S = _set(); A = _trace(_fix(S, ('hi_subs', 'pp_subs', 'ac_m', 'hi_arpu')), *ADDS, ('fiber ARPU -4.3%', {'hi_arpu': 'changed'}))
    assert ST.reason_check('U', 'T', A, [(2, REL)]) == []


def test_figures_are_read_by_how_they_are_written():
    """Kilian 2026-12-21 on unsourced cutoffs ("GET RID OF THEM"): no figure is skipped for its size, and none is lost to the date reader."""
    K = ST.keys_of
    for t, want in {
            '4 GW': ['4gw'], 'rose 3 points': ['3'], 'Note 3': [], 'Week 1': [], 'Top 4': [], '9 months ended': [], '(12 est.)': [], '24 months': ['24'],
            '3-5 points': ['3', '5'], '10-12 percent': ['10%', '12%'], '120-130 thousand': ['120000', '130000'], '135-145': ['135', '145'],
            '$2,365-2,395M': ['2.365e+09', '2.395e+09'], '11-24': [], '12-04 card': [], '2027-28': [], 'src 4-7': [], 'Nov 3-5': [],
            'gross margin 46.59%': ['46.59%'], 'declined 10%': ['10%'], 'August 37%': ['37%'], 'May 6.76M': ['6.76e+06'], 'May 12': [],
            'Dec. 8, 2026': [], 'May 1,250': ['1250'], '2.35-2.45': ['2.35', '2.45'], '602.5/622.1': ['602.5', '622.1'], '$3.09/sh': ['3.09'],
            '$1.2T': ['1.2e+12'], '1.6T optics': [], '36.5 percent': ['36.5%'], '$400-500 million': ['4e+08', '5e+08'], '1.5-2 GW': ['1.5gw', '2gw'], 'no 2027-28 MW': [], '2026-2028': [],
            '2000-2500 MW': ['2000mw', '2500mw'], '1950-2000 thousand': ['1.95e+06', '2e+06'], 'revenue of 105, 31 analysts': ['105'], 'to order 5000 GPUs': ['5000'],
            'vs 445 estimate': ['445'], '(1 estimate each)': [], 'beat the 445 est.': ['445'], 'Street at 700 est.': ['700'], '$5.52 (11 est.)': ['5.52'], '$0.10, 2 est., basis': ['0.1'],
            '0.50 from 7 estimates': ['0.5'], '12.35, 16 / 16 / 8 estimates': ['12.35'], '$9.30 (25 analysts)': ['9.3'], '12-18-month lead time': ['12', '18'], '40-50-basis-point cut': ['40bp', '50bp'], '11-24-2026': [], 'vs 700 est.': ['700'], 'target 185 and 40 analysts': ['185'], 'the June 30 quarter': [], '10-12 month lead time': ['10', '12'], '10-12 basis points': ['10bp', '12bp']}.items():
        assert K(t) == want, (t, K(t))
    for t in ('gross margin stays 64.5 percent', '64.5 pct', '64.5%'): assert ST.quotes_model(t, ([0.645], [], [0.645])), t
    assert [k for k, _, _ in ST.figures('EPS: FY ending $9.48 (15 est.), FY27 $11.52, 10 est.; deliveries: 445 est.')] == ['9.48', '11.52', '445']


def test_a_build_whose_readers_have_answered_is_sent_to_no_other(tmp_path, monkeypatch):
    """Amazon 2026-12-29: six readers had answered, and the fix still asked for a seventh on the source reasons."""
    import step_check
    monkeypatch.setattr(ST, 'CK', str(tmp_path / 'ck')); scope = [(2, REL)]; monkeypatch.setattr(step_check, 'since', lambda U, s: ''); done = [False]; monkeypatch.setattr(step_check, 'round_done', lambda U, s: done[0])
    A = _trace(_fix(_set()), *ADDS, ('fiber ARPU -4.3%', {'hi_arpu': 'Q4 2026 $68.06 = -4.9% y/y: the fiber price cut is in Q4 already'}))
    assert 'not yet checked' in ST.reason_check('U', 'T', A, scope)[0]
    done[0] = True; assert ST.reason_check('U', 'T', A, scope) == [], 'asked only after the round: nobody reads it'
    done[0] = False; assert 'not yet checked' in ST.reason_check('U', 'T', A, scope, batch=True)[0]
    done[0] = True; assert 'not yet checked' in ST.reason_check('U', 'T', A, scope)[0], 'sent with the first batch and not back yet: its answer is waited for'


def test_a_reason_the_set_in_use_gives_is_not_asked_again_for_a_nudge(tmp_path, monkeypatch):
    """Nvidia 2026-12-29: readings older than the small-change rule kept no figures, so a tiny change asked for readers."""
    import copy, step_check
    monkeypatch.setattr(ST, 'CK', str(tmp_path / 'ck')); scope = [(2, REL)]; monkeypatch.setattr(step_check, 'since', lambda U, s: ''); monkeypatch.setattr(step_check, 'round_done', lambda U, s: False); monkeypatch.setattr(step_check, 'finished', lambda U, s: True)
    why = 'Q4 2026 $68.06 = -4.9% y/y: the fiber price cut is in Q4 already'; A = _trace(_fix(_set()), *ADDS, ('fiber ARPU -4.3%', {'hi_arpu': why})); L = copy.deepcopy(A); ok = [True]
    for e in L['source_trace']: e['drivers'] = {n: str(v).replace('68.06', '68.05') for n, v in e['drivers'].items()}
    monkeypatch.setattr(step_check, '_saved', lambda U, s: L); monkeypatch.setattr(step_check, 'stands', lambda U, s, S, was: set(was) if ok[0] else set())
    assert ST.reason_check('U', 'T', A, scope) == []
    ok[0] = False; assert 'not yet checked' in ST.reason_check('U', 'T', A, scope)[0], 'the driver really moved'
