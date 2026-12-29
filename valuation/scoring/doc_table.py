"""Self-scoring Claude Doc table (2026-11-19, Kilian on the doc: "you need to be updating this automatically"; "also include a column
for the guide range"). Writes scoring/self_scoring_doc_table.md from scoring/consensus_calls.json (newest Q+1 / Q+2 call per name)
and each name's newest driver-model guidance_check (the company's EPS guide for the Q+1 quarter). NIGHTLY.md step 5c pastes it into
the "Self-scoring: our EPS calls and research targets" Claude Doc, replacing the table under "Quarterly EPS calls vs consensus".

Columns: Sheet EPS = the engine's quarter EPS (the model Sheet's figure, company basis); Ours = Sheet EPS + the Zacks bridge (the one
logged adjustment, consensus_calls.py); Guide = the company's range on its own basis, and on the Zacks basis (+ the same bridge) when
the bridge is not 0, so it compares with consensus and ours.
Usage: python3 scoring/doc_table.py [D]"""
import sys, os, json, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); VAL = os.path.dirname(HERE)
sys.path.insert(0, VAL); sys.path.insert(0, os.path.join(os.path.dirname(VAL), 'routines'))
CC, OUT = os.path.join(HERE, 'consensus_calls.json'), os.path.join(HERE, 'self_scoring_doc_table.md')
MS = lambda x: f'{x:.2f}'.replace('-', '−') if isinstance(x, (int, float)) else '–'
PC = lambda o, b: (f'{(o - b) / abs(b) * 100:+.1f}%').replace('-', '−') if isinstance(o, (int, float)) and b else '–'


def guide(sym, label):
    """(low, high, as_of) of the company's EPS guide for this quarter from the newest driver-model set, else None."""
    try:
        import preprint_log as pl
        R, src, mi = pl.model_set(sym)
    except Exception: return None
    for g in mi.get('guidance_check') or []:
        m = str(g.get('metric', '')).lower()
        if g.get('fy') == label and 'eps' in m and isinstance(g.get('guide_low'), (int, float)):
            return g['guide_low'], g.get('guide_high', g['guide_low']), g.get('guide_as_of')
    return None


def main(D):
    S = json.load(open(CC)); C = {}
    for c in S['calls'].values():
        if c['slot'] in ('Q+1', 'Q+2'):
            k = (c['symbol'], c['slot'])
            if k not in C or c['logged'] >= C[k]['logged']: C[k] = c
    rows = []; names = sorted({k[0] for k in C if k[1] == 'Q+1'})
    try: import preprint_log as pl; pl.warm(names)
    except ImportError: pass  # caught: guide() then finds no guide, as before
    for s in names:
        q1, q2 = C[(s, 'Q+1')], C.get((s, 'Q+2')) or {}
        cons, ours, w, br = q1.get('cons_at_call') or q1.get('cons_eps'), q1['ours_eps'], q1.get('whisper_at_call'), q1.get('bridge') or 0.0
        g = guide(s, q1.get('fy_label'))
        co = q1.get('eps_basis') == 'company'  # its bridge leads to the company's EPS, the guide's own basis
        if g:
            gl, gh, _ = g
            rg = lambda a, b: MS(a) if MS(a) == MS(b) else f'{MS(a)}–{MS(b)}'  # one figure when both print the same
            gtxt = rg(gl, gh) + (f' (Zacks basis {rg(gl + br, gh + br)})' if abs(br) >= 0.005 else '')
            if co: gtxt = rg(gl, gh)
        else: gtxt = 'not on file'
        bc = q1.get('basis_check') or ''
        note = (['apart: build'] if bc.startswith('EPS build unsettled') else ['apart: basis'] if bc else []) + (['growth'] if q1.get('growth_name') else []) + (['company EPS'] if co else [])
        q2c = q2.get('cons_at_call') or q2.get('cons_eps')
        rows.append(((ours - cons) / abs(cons) if cons else 0,
                     f"| {s} | {q1.get('fy_label')} (to {q1['fy_end']}) | {MS(q1.get('engine_eps'))} | {MS(br)} | {MS(ours)} | {MS(cons)} | {gtxt} | "
                     f"{MS(w)} | {PC(ours, cons)} | {PC(ours, w)} | {MS(q2.get('ours_eps'))} | {MS(q2c)} | {PC(q2.get('ours_eps'), q2c)} | {', '.join(note)} |"))
    head = ('| Name | Q+1 quarter | Sheet EPS | Zacks bridge | Ours (Zacks basis) | Consensus | Company guide | Whisper | Gap vs cons. | '
            'Gap vs whisper | Q+2 ours | Q+2 cons. | Q+2 gap | Note |\n|' + '---|' * 14)
    calls_on = max((c['logged'] for c in C.values()), default=D)
    clean = sorted([(d, r.split(' | ')[0][2:]) for d, r in rows if 'apart' not in r], reverse=True)
    up = ', '.join(f"{n} ({PC(1 + d, 1)})" for d, n in clean if d >= 0.05)
    dn = ', '.join(f"{n} ({PC(1 + d, 1)})" for d, n in clean[::-1] if d <= -0.05)
    lead = (f"Updated nightly (last {D}, calls logged through {calls_on}): {len(rows)} names, {len(clean)} clean. Our next-quarter calls are 5% or more "
            f"above consensus on {up or 'none'}, and 5% or more below on {dn or 'none'}. Ours is the model Sheet's quarter EPS plus the one logged "
            f"bridge to Zacks' basis (to the company's own EPS, with the consensus on it too, where the note says company EPS); the company guide is shown on its own basis and, where the bridge is not 0, on Zacks' basis.")
    md = lead + '\n\n' + head + '\n' + '\n'.join(r for _, r in sorted(rows, reverse=True)) + '\n'
    open(OUT, 'w').write(md)
    print(f'doc table {D}: {len(rows)} names, calls as of {calls_on} -> {OUT}')
    return md


PP_OUT = os.path.join(HERE, 'preprint_doc_section.md')

def preprint_section(D):
    """Pre-print record section (2026-11-25, Kilian: "make sure whatever we do here shows up on the eps forecasting artifact"): from
    data/preprint_log.json. Lead + scored prints (our filed number, the last one before the print, vs actual and the Zacks consensus at
    the print) + the numbers on file for the next print of every driver-model name. NIGHTLY 5c pastes it under the heading
    "Pre-print record: filed EPS vs actual and Zacks" (whisper only since 2026-12-01)."""
    import preprint_log as pl
    L = pl.load(); sc = pl.scorecard(L); names = set(pl.forward_names())
    cl = [x for x in sc['rows'] if x['clean']]
    pct = lambda v: '–' if v is None else f'{v * 100:.0f}%'
    F_ = [e for e in (L.get('forward') or {}).values() if e['symbol'] in names and (e.get('date') or '9999') > D
          and not any(r['symbol'] == e['symbol'] and r.get('fiscal_quarter') == e['fiscal_quarter'] for r in L['rows'].values())]
    nn = sum(e.get('ours_eps') is not None for e in F_)
    cal = sc.get('calibrated') or {}
    import calibrate as cb, whisper as wh
    _f = cb.factor(L['rows'], '_', D); cbm, cbn = _f.get('measured'), _f.get('pooled_n')
    rvs = sc.get('real_view') or {}
    lead = (f"Updated nightly (last {D}). Every universe or held name with a model ({len(names)} names) gets its next-quarter EPS filed "
            f"each night on the model's one EPS path, on Zacks' basis; {nn} of {len(F_)} with a next print on the calendar have a number now. "
            f"The number keeps updating with the model and the last one filed before the print is the one scored. The bar is the whisper only "
            f"(the buy-side expectation: Street + the usual beat, valuation/whisper.py). On stock-comp names ({', '.join(sorted(wh.sbc_names()))}) Zacks reports "
            f"EPS less stock comp but its consensus mixes bases, so their whisper is the company-basis (LSEG) Street plus the usual company-basis beat, "
            f"less the same stock comp a share our filed number carries (since 2026-12-01). Our model is moderately conservative by design, so "
            f"'Calibrated' will lift it by our own usual miss (actual vs our filed number, median, 1/2 the name's last 4 + 1/2 all names, prints "
            f"before that date only; valuation/calibrate.py) once {cb.POOL_MIN} clean prints are in; measured so far "
            f"{'–' if cbm is None else f'{cbm:+.1%}'} on {cbn} prints, not applied yet. 'Real view' is our number at the centre of the evidence, beside the moderately conservative base (valuation/real_view.py, "
            f"Kilian card 2026-12-01): on a quarter the company guided, our number x (1 + the company's usual beat of its own guide midpoint, median of "
            f"its last 4 guided quarters; EPS by its EPS-guide beat in $ a share, else with revenue); on other quarters each judgment driver at the median "
            f"of its sourced alternatives. Shown and scored, applied to nothing. Scored so far: {sc['clean']} clean prints of the ~{sc['target']} we want"
            + (f"; we called the right side of the whisper {pct(sc.get('hit_rate'))} of the time ({sc.get('hits_n')} calls), were closer than the whisper "
               f"{pct(sc.get('ours_closer'))} of the time, median miss {MS(sc.get('median_abs_err_ours'))} vs whisper {MS(sc.get('median_abs_err_whisper'))}" if cl else '')
            + (f"; calibrated ({cal['n']} prints with enough history before them): right side {pct(cal.get('hit_rate'))} vs {pct(cal.get('raw_hit_rate_same_rows'))} raw "
               f"on the same prints, median miss {MS(cal.get('median_abs_err_cal'))} vs {MS(cal.get('median_abs_err_raw_same_rows'))} raw and {MS(cal.get('median_abs_err_whisper'))} whisper" if cal else '')
            + (f"; real view ({rvs['n']} prints): right side {pct(rvs.get('hit_rate'))} vs {pct(rvs.get('raw_hit_rate_same_rows'))} for ours on the same prints, "
               f"median miss {MS(rvs.get('median_abs_err_real'))} vs {MS(rvs.get('median_abs_err_raw_same_rows'))} ours and {MS(rvs.get('median_abs_err_whisper'))} whisper" if rvs else '')
            + ". Rows marked apart (filed late or flagged not like-for-like) are shown but not counted.")
    h1 = '| Print | Name | Quarter | Ours (filed) | Real view | Whisper | Actual | Our miss | Whisper miss | Side of whisper (ours / real view) | Closer | Counted |\n|' + '---|' * 12
    r1 = []
    side = lambda h: '–' if h is None else ('right' if h else 'wrong')
    for x in sorted(sc['rows'], key=lambda x: x['key'].split()[1], reverse=True):
        sym, d = x['key'].split()
        r1.append(f"| {d} | {sym} | {x['fq']} | {MS(x['ours'])} | {MS(x['ours_real'])} | {MS(x['whisper'])} | {MS(x['actual'])} | {MS(x['err_ours'])} | {MS(x['err_whisper'])} | "
                  f"{side(x['hit'])} / {side(x['hit_real'])} | {'ours' if x['ours_closer'] else 'whisper'} | {'yes' if x['clean'] else 'apart: ' + str(x['why_not_clean'])} |")
    h2 = '| Next print | Name | Quarter | Ours (latest filed) | Real view | Whisper now | Ours vs whisper | Real view vs whisper | Filed since | Note |\n|' + '---|' * 10
    r2 = []
    for k, e in sorted((L.get('forward') or {}).items(), key=lambda kv: (kv[1].get('date') or '9999', kv[0])):
        if e['symbol'] not in names or (e.get('date') or '9999') <= D: continue
        if any(r['symbol'] == e['symbol'] and r.get('fiscal_quarter') == e['fiscal_quarter'] for r in L['rows'].values()): continue
        note = ('no number: ' + str(e.get('reason'))[:80]) if e.get('ours_eps') is None else (
            ('flagged: ' + (', '.join(e.get('blocking') or []) or 'over 35% off the Street')) if e.get('ours_check') else
            (f"whisper: LSEG {e['street_company_eps']} company basis, {e['sbc_per_share']:+.2f} stock comp" if e.get('street_company_eps') is not None and e.get('sbc_per_share') is not None else
             str(e.get('whisper_note') or '')[:80]))
        dd = (e.get('date') or 'unknown') + (' (est.)' if e.get('date_estimated') else '')
        r2.append(f"| {dd} | {e['symbol']} | {e['fiscal_quarter']} | {MS(e.get('ours_eps'))} | {MS(e.get('ours_real_eps'))} | {MS(e.get('whisper_eps'))} | {PC(e.get('ours_eps'), e.get('whisper_eps'))} | "
                  f"{PC(e.get('ours_real_eps'), e.get('whisper_eps'))} | {((e.get('first') or {}).get('utc') or '')[:10] or '–'} | {note} |")
    md = lead + '\n\n' + h2 + '\n' + '\n'.join(r2) + '\n\n' + h1 + '\n' + '\n'.join(r1) + '\n'
    open(PP_OUT, 'w').write(md); print(f'pre-print section {D}: {len(r2)} filed ahead, {len(r1)} scored -> {PP_OUT}')
    return md


GC_OUT = os.path.join(HERE, 'guide_call_doc_section.md')

def guide_call_section(D):
    """Next-quarter guide calls (Kilian 2026-12-01 "build it" / "add this to the eps surprise doc"): from data/guide_call_log.json. Lead
    + calls on file for upcoming prints (ours vs the Street, and the guide our number implies after the usual beat) + scored prints
    (ours and the Street vs the company guide x usual beat, and the reaction). NIGHTLY 5c pastes it under the heading
    "Next-quarter guide calls: ours vs the Street vs the company guide"."""
    import guide_call_log as gc
    L = gc.load(); sc = gc.scorecard(L); rv = sc.get('revenue') or {}
    M = lambda x: f'{x:,.1f}' if isinstance(x, (int, float)) else '–'
    P = lambda x: (f'{x * 100:+.1f}%').replace('-', '\u2212') if isinstance(x, (int, float)) else '–'
    pct = lambda v: '–' if v is None else f'{v * 100:.0f}%'
    from zoneinfo import ZoneInfo  # RULES 10: times in ET
    ET = lambda u: dt.datetime.strptime(u, '%Y-%m-%dT%H:%MZ').replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo('America/New_York')).strftime('%b %-d %-I:%M %p ET')
    lead = (f"Updated nightly (last {D}). Before each print we file our model's number for the NEXT quarter, the one the company guides "
            f"at that print: revenue and EPS against the Street's next-quarter figures (Yahoo/LSEG, company basis). The last number filed "
            f"before the print is the one scored. Companies usually guide low, so the guide is scored after their usual beat: guide midpoint "
            f"x (1 + the median beat of their own guide over the last 4 guided quarters). "
            + (f"Scored so far: {rv['n']} revenue calls; ours was on the right side of the Street {pct(rv.get('call_hit'))} of the time, "
               f"closer than the Street {pct(rv.get('ours_closer'))}, median miss {P(rv.get('median_abs_err_ours'))} vs the Street "
               f"{P(rv.get('median_abs_err_street'))}; reaction vs SPY {P(rv.get('reaction_x_guide_above_street'))} when the adjusted guide "
               f"beat the Street, {P(rv.get('reaction_x_guide_below_street'))} when it fell short." if rv else 'No print scored yet.'))
    h1 = ('| Print | Name | Guided quarter | Ours revenue ($M) | Street revenue ($M) | Gap | Usual beat | Guide ours implies | Ours EPS | Street EPS | Filed |\n|'
          + '---|' * 11)
    r1 = []
    for k, r in sorted(L['rows'].items(), key=lambda kv: (kv[1]['print_date'], kv[0]), reverse=True):
        if r.get('score') or r['print_date'] < D: continue
        f = gc.scored_filing(r) or (r.get('filings') or [None])[-1]
        if not f: continue
        o, s = f.get('ours') or {}, f.get('street') or {}; b = (r.get('usual_beat') or {}).get('revenue') or {}
        r1.append(f"| {r['print_date']} | {r['symbol']} | {r['guided_quarter']} | {M(o.get('revenue'))} | {M(s.get('revenue'))} | "
                  f"{PC(o.get('revenue'), s.get('revenue'))} | {P(b.get('beat'))} | {M(o.get('implied_guide_revenue'))} | {MS(o.get('eps_company'))} | "
                  f"{MS(s.get('eps_company'))} | {ET(f['utc'])}{' (late)' if f.get('late') else ''} |")
    h2 = ('| Print | Name | Guided quarter | Ours | Street | Guide mid | Usual beat | Guide x beat | Our miss | Street miss | Side of Street | Closer | Reaction vs SPY | Actual | Our miss vs actual | Street miss vs actual |\n|'
          + '---|' * 16)
    r2 = []
    for x in sorted(sc['rows'], key=lambda x: x['key'].split()[1], reverse=True):
        sym, d = x['key'].split()
        r2.append(f"| {d} | {sym} | {x['quarter']} ({x['metric']}) | {M(x['ours'])} | {M(x['street'])} | {M(x['guide_mid'])} | {P(x['usual_beat'])} | "
                  f"{M(x['guide_adj'])} | {P(x['ours_err_adj'])} | {P(x['street_err_adj'])} | "
                  f"{'–' if x.get('call') is None else ('right' if x['call'] else 'wrong')} | {'ours' if x.get('closer') else 'Street'} | {P(x['reaction_x'])} | "
                  + (lambda a: f"{M(a.get('actual'))} | {P(a.get('ours_err'))} | {P(a.get('street_err'))} |")(
                      ((L['rows'][x['key']].get('score') or {}).get('revenue_actual') or {}) if x['metric'] == 'revenue' else {}))
    md = lead + '\n\nFiled for upcoming prints.\n\n' + h1 + '\n' + '\n'.join(r1) + '\n\nScored prints.\n\n' + (h2 + '\n' + '\n'.join(r2) if r2 else 'None yet: a print is scored once its reaction session has closed and the guide is in.') + '\n'
    open(GC_OUT, 'w').write(md); print(f'guide-call section {D}: {len(r1)} filed ahead, {len(r2)} scored -> {GC_OUT}')
    return md


if __name__ == '__main__':
    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import cli_words; cli_words.only('[D]')
    D_ = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat(); main(D_); preprint_section(D_); guide_call_section(D_)
