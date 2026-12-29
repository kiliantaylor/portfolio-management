"""Expected-miss add hold (Kilian 2026-10-30 01:45Z card 'Hold adds before expected misses', AMZN Q3 thread): when OUR model's EPS for
a name's next unreported quarter is 5% or more below the Street (Zacks consensus), adds wait until after that print. Applies to every
name (held adds, staged tranches, new buys). Never sells: trims, exits and stops are unchanged.

  python3 expected_miss.py D [SYM ...]    nightly (step 3b0, after earnings_miss.py): writes data/expected_miss.json; with names, only
                                          their records change
  python3 expected_miss.py --show         prints the current records

Per name:
  quarter  = the model's first unreported quarter (quarterly sets: quarters.actual), else the next-report text's fiscal quarter
  ours     = routines/preprint_log.our_quarter (the same number the pre-print log files and scoring scores: valuation/eps_path.py,
             the engine's quarter EPS + the Zacks bridge, 2026-11-17); none -> no record
  street   = Nasdaq.com analyst earnings forecast (Zacks consensus) for that quarter, else the next-report text's consensus
  gap      = ours / street - 1 (street > 0); hold when gap <= -GAP, however big (Kilian 2026-12-25 took out the 35% limit: a big gap "almost certainly
             indicates your build is wrong", so buys wait, and the session judges each gap itself: unread()); never when routines/eps_checks.py finds a blocking basis mismatch (perimeter: spin, deal,
             segment-only model; discontinued ops; 2026-11-03 after MOD)
  basis    names whose Zacks bridge deducts stock comp (CRDO COHR SNOW AMBQ...): the Zacks consensus mixes bases, so ours and the
             Street are both on the company basis (sbc_basis: ours less the bridge's SBC rows vs the LSEG mean); no LSEG number -> no
             hold (2026-12-01; the Zacks-basis pair stays in the record as zacks_*)
  block    = from D until the day after the next report date; with no date announced, block_until is None and adds wait until the
             quarter's results are out: the quarter shows in the reported history, or an 8-K Item 2.02 filed after the quarter end
             carries its results release (results_out), or the report date has passed (re-checked every build; the old provisional
             quarter end + 45 days went, Kilian 2026-12-21 "GET RID OF THEM")
A hold never outlives its inputs (2026-12-24, AVGO: a December 21 hold on analysts' April quarter was carried after that figure was
dropped, against an EPS of ours from an unfinished round): every run works each one out again from our EPS now. The Street's source
answered without a valid figure for the quarter, or we have no EPS by design (no live model, none filed for a frozen name) -> no
comparison, no hold. A failure ends nothing: the source did not answer -> the last figure read for that quarter (street_as_of) stands
in for it; our EPS could not be worked out -> the last one stands in while its model round (ours_model) is still the live one.
earnings_miss.blocks(D) adds these records to the big-miss blocks, so review.py and allocate.py hold adds the same way.
"""
import datetime as dt, json, os, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'routines'))
OUT = os.path.join(HERE, 'data', 'expected_miss.json')
READS = os.path.join(os.path.dirname(OUT), 'eps_gap_reads.json')  # the session's judgement of each gap
GAP = 0.05


def _note(what, e):
    """Names the failure when a scoring step is running (scoring/step_ok.py); otherwise nothing."""
    if 'step_ok' in sys.modules: sys.modules['step_ok'].note(what, e)


def street_q(sym, fq):
    """Zacks consensus EPS for fiscal quarter fq ('Dec 2026') from Nasdaq.com's earnings forecast, else None."""
    u = f'https://api.nasdaq.com/api/analyst/{sym}/earnings-forecast'
    try:
        import source_gate  # bounded, skips a host that stopped answering (2026-12-21)
        d = source_gate.get_json(u)['data']
        for r in ((d or {}).get('quarterlyForecast') or {}).get('rows') or []:
            if str(r.get('fiscalEnd', '')).strip() == fq: return float(r['consensusEPSForecast']), u
    except Exception as e_: _note(f'{sym}: Zacks consensus for {fq}', e_)
    return None, u


def model_quarter(sym):
    """('Dec 2026', end) of the model's first unreported quarter for quarterly sets, else (None, None)."""
    import preprint_log as pl
    ms = pl.model_set(sym)
    if not ms: return None, None
    q = (ms[2].get('quarters') or {})
    try:
        e = dt.date.fromisoformat(q['ends'][int(q['actual'])])
        return label(e), e.isoformat()
    except Exception: return None, None


def label(e):
    """'Oct 2026' for a quarter ending e (2026-12-01 AVGO: a 52/53-week quarter ending 2026-11-01 is Zacks' 'Oct 2026')."""
    m = e - dt.timedelta(days=e.day) if e.day < 15 else e  # source: 26 CFR 1.441-2 (a 52/53-week year ends within 7 days of a month end, so an end before the 15th is the month before)
    return m.strftime('%b %Y')


SBC_ITEMS = ('sbc', 'basic_shares')  # bridge rows taking the company's non-GAAP EPS to Zacks' "less stock comp" measure
COMPANY_STREET = 'Yahoo'               # eps_checks.street source on the company's own non-GAAP basis (LSEG; matches stockanalysis.com)


def company_add(s):
    """What takes the engine's EPS to the company's own measure for s (zacks_basis.json 'company.add', the list guide_call_log.company_eps uses)."""
    import eps_path
    return ((eps_path.basis(s) or {}).get('company') or {}).get('add') or []


def read_of(s, fq, model):
    """The session's own judgement of this quarter's gap on this model (data/eps_gap_reads.json: 'our model is probably wrong', 'our view' or
    'unclear', with why), or None when nobody has judged it since the model or the quarter changed."""
    try: x = (json.load(open(READS)) or {}).get(s) or {}
    except FileNotFoundError: return None
    return x if x.get('fiscal_quarter') == fq and x.get('ours_model') == model else None


def unread(recs):
    """['SYM gap', ...] of the gaps of GAP or more, either way, that wait for a judgement (nightly.py lists them for the session)."""
    return [f"{s} {r['gap_pct']:+.1f}%" for s, r in sorted(recs.items()) if not s.startswith('_') and r.get('gap_pct') is not None
            and abs(r['gap_pct']) >= 100 * GAP and not read_of(s, r['fiscal_quarter'], r.get('ours_model'))]


def sbc_basis(det, ours, add=()):
    """ONE consistent basis (RULES 27; 2026-12-01 CRDO, from the bull-trap thread): where the Zacks bridge deducts stock comp
    (data/zacks_basis.json item 'sbc', and the loss-on-basic-shares step after it), Zacks' REPORTED actual is 'non-GAAP less SBC' but
    its CONSENSUS mixes analysts on both bases (CRDO Oct 2026: Zacks 1.03 vs company-basis 1.28 on LSEG and stockanalysis.com, a 0.25
    gap against a real SBC of 0.37 a share). Ours on the Zacks measure against that consensus showed a -10% 'miss' that was only the
    basis. These names compare on the company basis on both sides: ours = our Zacks-basis EPS less the bridge's SBC rows (= the
    engine's own quarter EPS plus any non-SBC item, e.g. AMBQ D&A), Street = the LSEG mean eps_checks.street already fetches.
    add: company_add(s). With 'sbc' in it the engine's EPS is after stock comp while the company's measure is before it, so the after-tax stock
    comp goes back on (2026-12-25 INTC: 0.188 after stock comp was read as a 24% miss against 0.249 before it).
    None when the bridge has no SBC row (Zacks' measure is the model's basis); else (ours_company, (street, source) or None)."""
    rows = ((det or {}).get('bridge') or {}).get('items') or []
    if not any(r.get('item') == 'sbc' for r in rows): return None
    oc = ours - sum(r.get('per_share') or 0.0 for r in rows if r.get('item') in SBC_ITEMS)
    if 'sbc' in add: oc += sum(float(r['amount']) for r in rows if r.get('item') == 'sbc') * (1 - float(det['tax'])) / float(det['shares'])
    y = next((x for x in ((det or {}).get('checks') or {}).get('street') or [] if str(x.get('source', '')).startswith(COMPANY_STREET) and x.get('mean') is not None), None)
    return oc, ((float(y['mean']), y['source']) if y and float(y['mean']) > 0 else None)


WORKERS = 12  # names run at once (the Nasdaq fetch and the mount stats are waits, not CPU); records and warnings keep name order


def last_read(o, fq, failed):
    """(figure, source, date read) of the Street figure in the name's last record o, when the source that gave it did not answer this
    time (failed: 'Zacks', 'Yahoo'): the same quarter, read by a run that checked the figure's quarter label (street_as_of, kept since
    2026-12-24). Else None."""
    if not isinstance(o, dict) or o.get('fiscal_quarter') != fq or o.get('street_eps') is None or not o.get('street_as_of'): return None
    gave = 'Yahoo' if str(o['street_source']).startswith(COMPANY_STREET) else 'Zacks'
    return (o['street_eps'], o['street_source'], o['street_as_of']) if gave in failed else None


def lseg(s, fq):
    """((mean, source) or None, the sources that did not answer) of the company-basis Street figure for the quarter."""
    import eps_checks as ec, preprint_log as pl
    y = next((x for x in ec.street(s, fq, pl.mend(pl.mkey(fq))) or [] if str(x.get('source', '')).startswith(COMPANY_STREET) and x.get('mean') is not None), None)
    return ((float(y['mean']), y['source']) if y and float(y['mean']) > 0 else None), ec.street_failed(s, fq)


def last_ours(s, o, fq):
    """Our EPS in the name's last record o, when working it out failed this time: the same quarter, worked out from the model round that
    is live now (ours_model, kept since 2026-12-24), and like-for-like with the Street then. Else None."""
    import preprint_log as pl
    if not isinstance(o, dict) or o.get('fiscal_quarter') != fq or o.get('ours_eps') is None or not o.get('ours_model'): return None
    if str(o.get('basis_check', '')).startswith('basis checks'): return None
    ms = pl.model_set(s)
    return o['ours_eps'] if ms and ms[0] == o['ours_model'] else None


def one(s, D, c, o=None):
    """(record or None, warnings) for one name; o: its record from the run before."""
    import preprint_log as pl
    warns = []
    nr = c.get('next_report') or {}; hist = c.get('history') or []
    fq, _ = model_quarter(s)
    fq = fq or pl.fq_of(nr, hist)
    if not fq: return None, warns
    if any(h.get('fiscal_quarter') == fq for h in hist): return None, warns  # already reported; the model update has not rolled yet
    try:  # 2026-12-21 Kilian ("why are you still tracking it if they are on a diff basis ... why are you wasting my compute"): a
        import eps_path; co = eps_path.company_scored(s)  # company-scored name compares on the company basis only, no Zacks fetch or pair
    except Exception as e:
        _note(f'{s}: which EPS basis it is scored on', e)
        if not isinstance(o, dict) or o.get('fiscal_quarter') != fq: warns.append(f'{s}: its EPS basis could not be read ({str(e)[:80]}): expected-miss check not run'); return None, warns
        co = o.get('basis') == 'company' and 'zacks_ours_eps' not in o; warns.append(f'{s}: its EPS basis could not be read ({str(e)[:80]}); the one in its last record is used')
    lr, failed = None, []; as_of = D  # the day the Street figure was read; None for the stored next-report text, which gives no day
    st, src = (None, None) if co else street_q(s, fq)
    if st is None and not co and pl.fq_of(nr, hist) == fq and pl.street_eps(nr) is not None:
        st, src, as_of = pl.street_eps(nr), 'Nasdaq.com next-report text (Zacks consensus)', None
        warns.append(f'{s}: live Zacks forecast did not answer; Street {st} is from the stored Nasdaq next-report text')
    if st is None:  # 2026-12-21: Nasdaq stopped answering and names dropped out silently; the LSEG mean eps_checks already fetches
        try:
            y, failed = lseg(s, fq)
            if y:
                st, src = y[0], y[1] + ('' if co else ' (Zacks consensus unavailable)')
                if not co: warns.append(f'{s}: Zacks consensus unavailable; Street {st} is {y[1]}')
        except Exception as e: failed = ['Zacks', 'Yahoo']; warns.append(f'{s}: LSEG fallback failed: {str(e)[:100]}')
    if st is None:
        lr = last_read(o, fq, failed)
        if lr and co and o.get('basis') != 'company': lr = None  # it was read on the other basis
        if lr is None:
            warns.append(f'{s}: NO VALID STREET FIGURE for {fq} ({", ".join(failed) + " did not answer and no earlier figure is kept" if failed else "the source answered without one"}): no comparison, no hold'); return None, warns
        st, src, as_of = lr; warns.append(f'{s}: Street source did not answer; {st} is the last figure read ({as_of})')
    det, crash = {}, False
    try: ours, note, det = pl.our_quarter(s, dict(fiscal_quarter=fq, date=nr.get('date') if pl.fq_of(nr, hist) == fq else None), hist)
    except Exception as e: ours, note, crash = None, f'derivation failed: {str(e)[:100]}', True
    blocking = ((det or {}).get('checks') or {}).get('blocking') or []
    kept = last_ours(s, o, fq) if ours is None and (crash or (det or {}).get('model_date')) else None  # a live model whose number failed
    if kept is not None:
        warns.append(f'{s}: our EPS for {fq} could not be worked out ({str(note)[:120]}); {kept} from the same live model (computed {o.get("computed_D")}) is used')
        ours, note, det = kept, o.get('ours_note') or '', {}
        if o.get('basis') == 'company' and not co:  # it is on the company basis: the Street has to be too
            try: y, failed = lseg(s, fq)
            except Exception as e: y, failed = None, ['Yahoo']; warns.append(f'{s}: LSEG fetch failed: {str(e)[:100]}')
            if y: st, src, as_of, lr = y[0], y[1], D, None
            else:
                lr = last_read(o, fq, failed)
                if lr is None: warns.append(f'{s}: no company-basis Street for {fq}: no comparison, no hold'); return None, warns
                st, src, as_of = lr
    if ours is None:  # one EPS path (2026-11-17, valuation/eps_path.py): no second number when it gives none
        warns.append(f'{s}: no own EPS for {fq} ({str(note)[:120]}): no hold'); return None, warns
    if blocking:  # a like-for-like number filed by hand in the pre-print log for this quarter replaces the flagged auto number
        try:
            h = next(x for x in pl.load()['rows'].values() if x['symbol'] == s and x.get('fiscal_quarter') == fq and x.get('ours_source') == 'hand' and x.get('ours_eps') is not None)
            ours, note, blocking = h['ours_eps'], f"hand-filed like-for-like number (preprint_log {h['date']}): {h.get('ours_note', '')}", []
        except StopIteration: pass
    zacks_ours, zacks_st = ours, st
    zg = round(100 * (zacks_ours / zacks_st - 1), 1) if zacks_st > 0 else None
    sb = None if blocking or co or kept is not None else sbc_basis(det, ours, company_add(s))  # a blocking perimeter check already rules the comparison out; a company-scored
    # name's ours (the bridge to the company basis) and its LSEG Street are already on one basis
    if lr and sb is None and not co and not blocking and kept is None and o.get('basis') == 'company':  # the last figure read is on a basis ours has left
        warns.append(f'{s}: NO VALID STREET FIGURE for {fq} (none answered, and the last one read is on the company basis): no comparison, no hold'); return None, warns
    if sb is not None:  # 2026-12-01 CRDO: the Zacks consensus mixes bases on stock-comp names; both sides go on the company basis
        ours, cst = sb
        if cst is None:  # not among the basis checks' figures (they can fail after the fetch): asked for itself
            try: cst, failed = lseg(s, fq)
            except Exception as e: failed = ['Yahoo']; warns.append(f'{s}: LSEG fetch failed: {str(e)[:100]}')
            as_of = D
        else: as_of = D
        if cst is None:
            lr = last_read(o, fq, failed) if o and o.get('basis') == 'company' else None
            if lr: cst, as_of = lr[:2], lr[2]; warns.append(f'{s}: company-basis Street did not answer; {lr[0]} is the last figure read ({lr[2]})')
        if cst is None:
            r = dict(fiscal_quarter=fq, ours_eps=round(ours, 4), street_eps=None, gap_pct=None, basis='company', zacks_ours_eps=round(zacks_ours, 4),
                     zacks_street_eps=zacks_st, zacks_gap_pct=zg, ours_note=note[:300], next_report=nr.get('date'), computed_D=D,
                     basis_check='no company-basis Street (LSEG) for the quarter; the Zacks consensus mixes bases on stock-comp names (2026-12-01): no hold')
            warns.append(f'{s}: {r["basis_check"]}'); return r, warns
        st, src = cst
    if st <= 0: return None, warns
    gap = ours / st - 1
    r = dict(fiscal_quarter=fq, ours_eps=round(ours, 4), street_eps=st, gap_pct=round(100 * gap, 1), ours_note=note[:300],
             street_source=src, next_report=nr.get('date'), computed_D=D,
             basis_flags=[f['flag'] for f in ((det or {}).get('checks') or {}).get('flags') or []])
    if as_of: r['street_as_of'] = as_of
    md = o['ours_model'] if kept is not None else (det or {}).get('model_date')
    if md: r['ours_model'] = md
    if co or kept is not None and o.get('basis') == 'company': r['basis'] = 'company'
    if kept is not None and 'zacks_ours_eps' in o: r['zacks_ours_eps'] = o['zacks_ours_eps']  # marks a name whose company basis is a conversion
    if sb is not None:
        r.update(basis='company', zacks_ours_eps=round(zacks_ours, 4), zacks_street_eps=zacks_st, zacks_gap_pct=zg,
                 basis_note=(f"the Zacks measure deducts stock comp but its consensus mixes bases (CRDO 2026-12-01: Zacks 1.03 vs company 1.28 "
                             f"against a real SBC of 0.37/sh), so both sides are on the company basis: ours {ours:.3f} = Zacks-basis "
                             f"{zacks_ours:.3f} less the bridge's SBC rows{' plus the stock comp our model deducts' if 'sbc' in company_add(s) else ''}, Street = {src} {st}"))
    if blocking:  # not like-for-like with the Street (routines/eps_checks.py, 2026-11-03): no hold on it
        r['basis_check'] = f"basis checks {', '.join(blocking)}: ours is not like-for-like with the Street, no hold"; warns.append(f'{s}: {r["basis_check"]}')
    elif gap <= -GAP:
        # Kilian 2026-10-30 card: adds wait until after that print. The print ends the hold, not a made-up day count (Kilian
        # 2026-12-21 "GET RID OF THEM": the unannounced-date hold used to end at quarter end + 45 days). Announced date ahead:
        # until the day after it. The quarter's results release filed: the print is out, no hold. No date ahead (none, or one
        # that has passed: a stale or postponed date is no proof of the print) and no release: held with no end date until the
        # quarter shows in the reported history or its release is filed (re-checked every build).
        nd = nr.get('date')
        try: ro = results_out(s, fq, D)  # the filed release first: an announced date can be stale
        except Exception as e: ro = None; warns.append(f'{s}: results-release check failed ({str(e)[:100]}); hold stays until the results are out')
        if ro: r['results_out'] = ro; return r, warns
        until = (dt.date.fromisoformat(nd) + dt.timedelta(days=1)).isoformat() if nd and nd >= D else None
        r.update(block_from=D, block_until=until, expected_miss=True,
                 reason=f"our {fq} EPS {ours:.2f} is {-gap:.0%} below the Street {st:.2f}: adds wait until after that print"
                        + (f" ({nd})" if until else " (date not announced: held until the quarter's results are out, re-checked nightly)"),
                 source='expected_miss.py (Kilian 2026-10-30 card)')
        x = read_of(s, fq, md)
        if x: r['reason'] += f". Judged {x['date']}: {x['verdict']}. {x['why']}"
    return r, warns


MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December')


def fiscal_quarter(fq, fye):
    """(n, fiscal year) of the quarter labelled fq ('Oct 2026') for a company whose filed fiscal year ends on fye (SEC submissions
    fiscalYearEnd 'MMDD'; a year end before the 15th belongs to the month before, as label() does): AVGO '1101' -> Oct 2026 is
    (4, 2026); NVDA '0131' -> Oct 2026 is (3, 2027)."""
    if not fye or len(str(fye)) != 4: return None  # source: SEC submissions API (fiscalYearEnd is MMDD, four digits)
    fm = label(dt.date(2001, int(str(fye)[:2]), int(str(fye)[2:]))).split()[0]
    fm = MONTHS.index(next(x for x in MONTHS if x.startswith(fm))) + 1
    lm, ly = dt.datetime.strptime(fq.strip(), '%b %Y').month, dt.datetime.strptime(fq.strip(), '%b %Y').year
    return (lm - fm - 1) % 12 // 3 + 1, ly if lm <= fm else ly + 1


def reports_quarter(text, fq, fye=None):
    """The release reports quarter fq ('Oct 2026'): it names that quarter, either by a quarter end carrying the same label as the
    model's quarters (label(): 'three months ended November 1, 2026' is 'Oct 2026') or, given the filed fiscal year end, by its
    fiscal quarter ('Third-Quarter 2026', source_dates.names_quarter), in a passage that gives its reported revenue, income or EPS
    (source_dates.reports_actuals). A guidance update or pre-announcement gives no reported actuals and does not count."""
    import source_dates as sd
    m = dt.datetime.strptime(fq.strip(), '%b %Y'); q = fiscal_quarter(fq, fye) if fye else None
    return sd.reports_actuals(text, lambda x: sd.names_period(x, (m.year, m.month)) or bool(q and sd.names_quarter(x, q)))  # text: one exhibit or the filing's list


def results_filing(sym, fq, D):
    """Whether quarter fq's results release is filed with SEC by D: ('out', {accepted: New York time, url}); ('no', None): nothing filed since
    the quarter ended; ('cannot tell', why): the company never files results under 8-K item 2.02, or it filed one since the quarter
    ended that is not recognised as the release (a preliminary result, or one reports_quarter misses). Raises when SEC does not answer."""
    import preprint_log as pl, sales_metrics as sm, guide_call_log as gcl, zoneinfo
    qe = pl.mend(pl.mkey(fq)).isoformat(); R = sm.releases(sym, max_age=600)  # source: how long tonight's answer is used again; both logs ask within one nightly step
    if not R: return 'cannot tell', f'{sym} files no results under 8-K item 2.02'
    S = json.load(open(f'{sm.CACHE}/sub_{sm._cik(sym):010d}.json')); F = S['filings']['recent']  # source: SEC CIK, ten digits
    acc = {a.replace('-', ''): t for a, t in zip(F['accessionNumber'], F['acceptanceDateTime'])}; other = []
    for fd, base, a in sorted(R):
        if not (qe < fd <= D): continue
        ex = gcl.exhibits(base, a)
        if ex and reports_quarter([t for u, t in ex], fq, S.get('fiscalYearEnd')):
            return 'out', dict(accepted=dt.datetime.fromisoformat(acc[a].replace('Z', '+00:00')).astimezone(zoneinfo.ZoneInfo('America/New_York')), url=ex[0][0])
        other.append(f'{fd} {base}')
    return ('cannot tell', f'8-K item 2.02 filed since the quarter ended, not recognised as the {fq} release: {other}') if other else ('no', None)


def results_out(sym, fq, D, releases=None, text=None, fye=None):
    """'8-K filed DATE (URL)' when an 8-K Item 2.02 filed after the quarter's end and by D carries that quarter's results release
    (reports_quarter on any of its exhibits: the release is not always named ex99.1), else None. releases / text: stand-ins for
    tests (sales_metrics.releases; text(sym, filing date) -> [(url, text)], guide_call_log.release_texts)."""
    import preprint_log as pl
    qe = pl.mend(pl.mkey(fq))
    if releases is None or text is None:
        import sales_metrics as sm, guide_call_log as gcl
        releases = releases or sm.releases
        text = text or (lambda sym_, fd_: (gcl.release_texts(sym_, fd_, fd_) or (None, []))[1])
        if fye is None:
            try:
                c = sm._cik(sym); fye = sm._curl(f'https://data.sec.gov/submissions/CIK{c:010d}.json', f'{sm.CACHE}/sub_{c:010d}.json', max_age=3 * 3600).get('fiscalYearEnd')  # source: SEC submissions API (CIK zero-padded to ten digits in the file name)
            except Exception: fye = None
    for fd in sorted({f[0] for f in releases(sym)}):
        if not (qe.isoformat() < fd <= D): continue
        ex = text(sym, fd)
        if ex and reports_quarter([t for u, t in ex], fq, fye): return f'8-K Item 2.02 filed {fd} ({ex[0][0]}) reports the {fq} quarter'
    return None


def build(D, syms=None):
    import concurrent.futures as cf, preprint_log as pl, model_engine as me
    out = dict(warnings=[])
    part = bool(syms)
    try: old = json.load(open(OUT))
    except FileNotFoundError: old = {}
    except ValueError:
        if part: raise  # a run for some names cannot keep records it cannot read; a full run writes them all again
        old = {}
    if not syms:
        syms, _ = pl.names(D, out)
        part = bool(out.get('failed'))  # the list of names could not be read in full: the ones it misses keep their records
    C = pl.calendar(syms, out)
    me.dcf_policy(); me.width_floor(None)  # load the engine's shared files once, before the threads
    recs = {s: r for s, r in old.items() if not s.startswith('_') and s not in syms} if part else {}
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for s, (r, warns) in zip(syms, ex.map(lambda s: one(s, D, C.get(s) or {}, old.get(s)), syms)):
            out['warnings'] += warns
            if r is not None: recs[s] = r
            elif (old.get(s) or {}).get('expected_miss'): out['warnings'].insert(0, f"{s}: the {old[s].get('fiscal_quarter')} hold from {old[s].get('block_from')} ends")
    if part: out['warnings'] = out['warnings'] + [w for w in (old.get('_meta') or {}).get('warnings') or [] if w.split(':')[0] not in syms]  # this run's first: the list is cut below
    recs['_meta'] = dict(D=D, gap=GAP, computed_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), warnings=out['warnings'][:30])
    if part: recs['_meta']['only'] = list(syms)  # the other names' records are from the run before (each has its computed_D)
    tmp = OUT + '.tmp'; json.dump(recs, open(tmp, 'w'), indent=1); os.replace(tmp, OUT)
    return recs


def blocks(D):
    """{SYM: record} holding adds at market date D. Never raises."""
    try:
        d = json.load(open(OUT)); out = {}
        for s, r in d.items():
            if s.startswith('_') or not isinstance(r, dict) or not r.get('expected_miss'): continue
            if r['block_from'] <= D and (r['block_until'] is None or D < r['block_until']): out[s] = r  # None: until the results are out
        return out
    except Exception as e:
        print('expected_miss.blocks failed, no expected-miss holds applied:', e, file=sys.stderr); return {}


if __name__ == '__main__':
    import cli_words; cli_words.only('D [SYM ...]', '--show')
    a = sys.argv[1:]
    if not a: raise SystemExit(__doc__)
    if a[0] == '--show': print(json.dumps(json.load(open(OUT)), indent=1)); raise SystemExit
    R = build(a[0], [x.upper() for x in a[1:]] or None)
    for w in R['_meta']['warnings']: print('WARNING', w)
    for s, r in R.items():
        if not s.startswith('_'): print(f"{s:6} {r['fiscal_quarter']} ours {r['ours_eps']} street {r['street_eps']} gap " + ('n/a' if r['gap_pct'] is None else f"{r['gap_pct']:+.1f}%")
                                      + (f" [{r['basis']} basis" + (f"; Zacks basis {r['zacks_gap_pct']}%" if r.get('zacks_gap_pct') is not None else '') + "]" if r.get('basis') else '') + ('  HOLD ADDS' if r.get('expected_miss') else ''))
