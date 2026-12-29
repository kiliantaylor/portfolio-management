"""Our quarterly (Q+1, Q+2; the main score since Kilian 2026-11-16 'we should be doing this on a quarterly basis not a yearly
one') and FY1/FY2 EPS (and FCF) calls against consensus, scored on direction when the year is reported (Kilian 2026-11-16, "yes"
to item 3 of the relative-peer-scoring apply plan: the valuation edge comes from beating consensus on forward EPS/FCF, so
score whether we do).

Usage (from the valuation folder):
  python3 scoring/consensus_calls.py D                     log tonight's calls + consensus, merge new actuals, score -> scoring/consensus_calls.json
  python3 scoring/consensus_calls.py --file-fcf SYM FYEND VALUE "URL"   hand-file an FCF/share consensus (no free feed)

What is logged, per driver-model name (routines/preprint_log.driver_model_names; newest research round with a reconciled set,
preprint_log.model_set, the same set the pre-print log uses):
  slot       Q+1 / Q+2 = the next two unreported quarters that have a Zacks quarterly consensus (the feed gives two): ours = the
             model quarter (+ bridge), cons = Zacks quarter consensus; scored at the print against Zacks' reported EPS (a report
             >50% off consensus is left out as off-basis). ONE EPS PATH (2026-11-17, Kilian "there should be no disagreement
             whatsoever"): every slot is valuation/eps_path.py, the engine's own quarter EPS (the model Sheet's) + the shared Zacks
             bridge; the pre-print log files the same number, so the old 'EPS build unsettled' check (two builds) is gone. Each
             quarter call also logs the buy-side whisper (valuation/whisper.py, the
             pre-print log's: Street x (1 + 1/2 own median beat + 1/2 sector beat)) and is scored against it too (vs_whisper).
             FY1 = the first fiscal year in the Zacks yearly forecast (current, not yet fully reported), FY2 = the next one.
  ours_eps   on the Zacks basis: valuation/eps_path.py (the engine's quarter EPS, (EBIT - rate x max(net debt, 0) / 4) x (1 - tax) /
             shares at the quarter end, the Sheet's, + the Zacks bridge measured on the model's reported quarters at each forecast
             quarter's own tax, reported rows first on the forecast basis; see that file).
             FY1 = Zacks reported EPS for the year's reported quarters + model quarters (+ gap) for the rest, so FY1 is on the
             consensus' own footing; FY2 = model quarters (+ gap). Sets without quarters are skipped (reason logged).
  ours_fcf   levered FCF per share, (FCFF - rate x net debt) / shares, same quarters. No free FCF consensus: compared only
             when a consensus is hand-filed (--file-fcf); otherwise logged and scored against actuals only later.
  cons_eps   Zacks consensus (Nasdaq.com feed, data/estimates/SYM.json, refreshed here when older than 6 days) on the night the
             call is first logged; cons_path keeps one point per night afterwards (consensus drift).
  bridge     eps_path.bridge: the MEDIAN per-quarter gap of the last 3 (one-off quarters do not move it). basis_check (calls kept, scored apart): fewer than
             2 matched quarters, or an unstable bridge (per-quarter gaps spread more than 25% of the mean reported quarter EPS,
             min 0.05; with 3+ quarters the one farthest from the median is left out of the test, as the median ignores it): the basis is then not a steady offset and the call's sign depends on the quarter used; or a perimeter
             change (PERIMETER, e.g. MOD's spin: FY1 skipped, FY2 gap 0 on the adjusted set). An adjusted set with no actual
             quarter yet takes gap 0, as preprint_log does; a GAAP set then skips. stale_table (info): the model holds a reported
             quarter that Zacks' reported-EPS table does not yet.
  FY1 consensus  the Zacks FY1 record is checked against its own reported quarters plus quarter consensus; more than 5% apart
             -> the quarter sum is used (cons_note). (2026-11-16 basis check, Kilian "check basis for the seven": NFLX's FY1
             record 3.59 vs 3.04 from its quarters; the old 'FY1 >15% off' flag also caught real remaining-quarter calls, INTC.)
ONE BASIS PER CALL (2026-12-22): eps_basis is the basis our number was on when it was recorded: 'zacks', or 'company' for a name with
score='company' in data/zacks_basis.json (AVGO, CRDO, SNOW). Its actual, consensus and whisper are on that basis too. Zacks calls: Zacks'
rows only, from both stores (earnings_miss.past_reports; Yahoo's stand-in only says the quarter has printed). Company calls: the company
EPS in data/earnings_history_company.json and the LSEG mean (Yahoo earningsTrend). Nothing on the other basis stands in: the call stays
unscored, with the reason in 'unscored'. Old Zacks calls of a company-scored name are scored for quarters reported by the day Zacks tracking stopped for it (eps_path.zacks_stop) only.
A call is one (name, fiscal year, slot, model date): a new research round logs a new call. Units for the hit rate are
(name, fiscal year, slot), averaging that unit's calls, so a name re-modeled often does not count more.

Scoring, when all four quarters of the fiscal year are reported in Zacks' table (accumulated here night by night):
  hit          sign(ours - cons) == sign(actual - cons) (ties left out).
  error_cut    1 - median|ours - actual| / median|cons - actual|.
  capture f    sum(o x a) / sum(a^2), o = (ours - cons)/|cons|, a = (actual - cons)/|cons|: the share of the consensus miss we call
               (f in wrds/results/surprise_needed: forecast = cons + f x (actual - cons)).
Pass marks (wrds/results/surprise_needed/README.md, 2026-11-16): rank IC 0.05 on a P/E leg needs f ~0.20 broad (~0.35 growth
names); in EPS terms about a 16% cut in median |FY2 error| vs consensus with the direction right ~80% of the time; t of 2
needs ~0.22 broad / ~0.40 growth. Growth name here = consensus FY2 revenue (else EPS) growth over FY1 >= 20% (stand-in for
the study's top fifth of growth).
Early read, before any year is reported: consensus drift. A call is 'joined' when consensus has since moved toward ours
(sign(cons_now - cons_at_call) == sign(ours - cons_at_call)); share_closed = (cons_now - cons_at_call) / (ours - cons_at_call).
Drift is information only: consensus moving our way is not the same as being right.
Research only: nothing here changes valuation."""
import copy, datetime as dt, json, math, os, sys, urllib.error
H = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
V = os.path.join(H, '..'); ROUT = os.path.join(V, '..', 'routines')
sys.path.insert(0, V); sys.path.insert(0, ROUT); sys.path.append(H); import step_ok
OUT = os.path.join(H, 'consensus_calls.json')
EST = os.path.join(V, 'data', 'estimates')
CAL = os.path.join(V, 'data', 'preprint_calendar.json'); MISS = os.path.join(V, 'data', 'earnings_miss.json')
FCFC = os.path.join(V, 'data', 'fcf_consensus.json')
BRIDGE_TOL, CONS_TOL, GROWTH_CUT, EST_MAX_AGE, BUILD_TOL = 0.25, 0.05, 0.20, 6, 0.05
APART = {  # basis checked by hand 2026-11-16 (Kilian "check basis for the seven"): bridge steady but the call mostly measures the bridge
    'SNOW': 'Zacks EPS is GAAP, the model non-GAAP; the bridge (~-$0.93 to -1.05 a quarter) is stock comp per share held flat, so the FY2 gap mostly measures that assumption',
    'AMBQ': 'Zacks EPS is GAAP, the model adjusted; the bridge narrows each quarter (-0.23, -0.17, -0.12), and with the latest one the FY2 call flips sign'}
import eps_path; from eps_path import PERIMETER  # one list, shared with the pre-print log (2026-11-17)
PASS = dict(f_all=0.20, f_growth=0.35, error_cut=0.16, hit=0.80, f_t2_all=0.22, f_t2_growth=0.40,
            source='wrds/results/surprise_needed/README.md (2026-11-16)')
NO_CONSENSUS = {'SPCX'}   # names with no public consensus feed (newly listed; nothing to beat)


def jl(p, d):
    try: return json.load(open(p))
    except Exception: return d  # caught: a saved download: fetched again, and the fetch is noted when it fails


def d_(s): return dt.date.fromisoformat(s[:10])
def near(a, b, tol=20): return abs((d_(a) - d_(b)).days) <= tol  # tol-ok: period one fiscal period's end on a 52/53-week calendar
def sg(x): return (x > 0) - (x < 0)


def fq_end(fq):
    """'Sep 2026' -> last day of that month (iso)."""
    import calendar as c_
    m = dt.datetime.strptime(fq.strip(), '%b %Y'); return dt.date(m.year, m.month, c_.monthrange(m.year, m.month)[1]).isoformat()


ZACKS_OLD = {}  # Zacks-scored name -> the day of its last Zacks figures, when Nasdaq gave none tonight
_FETCH = {}  # name -> its refresh, started by refresh_ahead
_TREND = {}  # name -> its Yahoo rows, asked by refresh_ahead: one answer (or one failure) for the run
def stale(e, D): return ((d_(D) - d_(e['retrieved_utc'])).days if e and e.get('retrieved_utc') else 999) > EST_MAX_AGE


def refresh_ahead(names, D):
    """Start the refresh of every old consensus file now, side by side, so a feed that does not answer is waited for once, not once per name."""
    import concurrent.futures as cf, nasdaq_est, eps_checks
    ex = cf.ThreadPoolExecutor()
    for s in names:
        _TREND[s] = ex.submit(eps_checks.company_trend, s)  # every name's since 2026-12-29: yahoo_path
        if not eps_path.company_scored(s) and stale(jl(os.path.join(EST, f'{s}.json'), None), D): _FETCH[s] = ex.submit(nasdaq_est.save, s)
    ex.shutdown(wait=False)


def company(sym):
    return eps_path.yahoo_scored(sym)


def both(sym):
    """New calls on Yahoo, saved ones on Zacks to their end (Kilian card 2026-12-29 'Yahoo for all 14')."""
    return company(sym) and not eps_path.company_scored(sym)


def match(c, fys, qrs):
    """The consensus record of call c's own period: a quarter's for a quarter call, a year's for a year call (both can end on one date)."""
    return next((x for x in (qrs if c['slot'].startswith('Q+') else fys) if near(x['date'], c['fy_end'])), None)


def on_company(sym, fys, qrs):
    """The next two years and quarters on the company's own EPS basis: Yahoo's LSEG means, its own periods. fys, qrs: the estimates file's
    records, read for S&P's sales only."""
    import eps_checks as ec
    try: T = _TREND[sym].result() if sym in _TREND else ec.company_trend(sym)
    except Exception as ex: step_ok.note(f'{sym}: consensus via Yahoo', ex); return [], []
    def put(rows, u):
        got = [(t['endDate'], ec._yahoo(sym, d_(t['endDate']), u == 'y', T)) for t in T if t.get('period') in ('0' + u, '+1' + u) and t.get('endDate')]
        sales = lambda e: next((r.get('revenue_estimate_average') for r in rows if near(r['date'], e)), None)
        return [dict(date=e, eps_estimate_average=y['mean'], eps_estimate_analyst_count=y['n'], revenue_estimate_average=sales(e)) for e, y in sorted(got, key=lambda x: x[0]) if y]
    return put(fys, 'y'), put(qrs, 'q')


def beside(S, sym, D, fys, qrs):
    """Yahoo's figure for every open call of a Zacks-scored name, in its own field yahoo_path {day: EPS}. No score reads it (2026-12-29: which
    figure future calls are scored on is Kilian's choice)."""
    yf, yq = on_company(sym, fys, qrs)
    if sym in ZACKS_OLD:
        if yf or yq: step_ok.recovered(f'https://api.nasdaq.com/api/analyst/{sym}/earnings-forecast')
        else: step_ok.note(f'{sym}: consensus', f'Zacks is from {ZACKS_OLD[sym]} and Yahoo gave none')
    for c in S['calls'].values():
        y = match(c, yf, yq) if c['symbol'] == sym and c.get('actual_eps') is None and c.get('eps_basis', 'zacks') == 'zacks' else None
        if y: c.setdefault('yahoo_path', {})[D] = y['eps_estimate_average']; c['yahoo_basis'] = "company (what analysts forecast; not Zacks's)"


def consensus(sym, D, refresh=True, zacks=False):
    """(day read, years, quarters) on the basis of the name's new calls; zacks: its Zacks rows, for calls saved on them."""
    p = os.path.join(EST, f'{sym}.json'); e = jl(p, None); co = eps_path.company_scored(sym)  # no Zacks request for a company-scored name (Kilian 2026-12-21)
    if refresh and not co and stale(e, D):
        import nasdaq_est
        try:
            f = _FETCH.pop(sym, None)
            try: f.result() if f else nasdaq_est.save(sym)
            except urllib.error.HTTPError:  # the feed answered no: ask once more alone, in case it was the asking together
                if not f: raise
                for x in _FETCH.values(): x.exception()
                nasdaq_est.save(sym); step_ok.recovered(f'https://api.nasdaq.com/api/analyst/{sym}/earnings-forecast')
            e = jl(p, e)
        except nasdaq_est.StaleEPS as ex:  # Nasdaq gave no EPS: the last Zacks figures stand, no point is added for tonight, and run() keeps Yahoo's beside them
            e = jl(p, e)
            if (e or {}).get('revenue_error') or 'revenue refreshed' not in str(ex): step_ok.note(f'{sym}: consensus refresh', ex)
            else: ZACKS_OLD[sym] = str(e.get('retrieved_utc'))[:10]
        except Exception as ex:  # NoRevenue still wrote the snapshot (fresh EPS): read it, and say so
            step_ok.note(f'{sym}: consensus refresh', ex); e = jl(p, e)
    if not e and not co: return None, [], []
    e = e or {}
    qrs = sorted([r for r in e.get('records') or [] if r.get('horizon') == 'fiscal quarter' and r.get('eps_estimate_average') not in (None, 'None', '')],
                 key=lambda r: r['date'])
    fys = sorted([r for r in e.get('records') or [] if r.get('horizon') == 'fiscal year' and r.get('eps_estimate_average') not in (None, 'None', '')],
                 key=lambda r: r['date'])
    if co or (company(sym) and not zacks): return (D, *on_company(sym, fys, qrs))
    return e.get('retrieved_utc'), fys, qrs


def spot_of(sym):
    """Last close on file (scorecard.closes: portfolio/data, data/, analyst history), for the whisper's price-unit beat."""
    import importlib.util
    sp = importlib.util.spec_from_file_location('scorecard_cc', os.path.join(H, 'scorecard.py')); m = importlib.util.module_from_spec(sp)
    a = sys.argv; sys.argv = [a[0]]
    try: sp.loader.exec_module(m)
    finally: sys.argv = a
    c = m.closes(sym); return c[max(c)] if c else None


def fnum(x):
    try: return float(x)
    except Exception: return None  # caught: not a number is no figure


def build(sym, D, hist, zhist=None):
    """Our quarter and FY1/FY2 EPS (and FCF per share) on the Zacks basis: one EPS path (valuation/eps_path.py, Kilian 2026-11-17 "there
    should be no disagreement whatsoever"): the engine's own quarter EPS, the model Sheet's, + the shared Zacks bridge. Returns (calls, reason)."""
    import preprint_log as pl, model_engine as me, eps_path as ep
    two = both(sym)  # hist holds Yahoo's reports; the model's own checks stay on Zacks' (zhist)
    try: P = ep.path(sym, zhist if two else hist)
    except ep.NoCall as e: return None, str(e)  # caught: no quarter EPS by design; any other path error goes to build_failed
    R, src, mi, Q = P.R, P.src, P.mi, P.Q
    bal = mi.get('balance') or {}
    nd, rate = bal.get('net_debt') or 0.0, bal.get('interest_rate', 0.05)
    def fcf_q(q): return ((q.get('fcff') or 0.0) - rate * nd / 4 * (1 - q['tax'])) / P.shares(q['end'])
    retrieved, fys, qrs = consensus(sym, D)
    co = company(sym)
    if len(fys) < 2: return None, 'no FY1/FY2 consensus on file' + (" on the company's EPS basis (Yahoo's rows missing, or still dated for the year that has printed)" if co else '')
    rep = {fq_end(h['fiscal_quarter']): h for h in hist if h.get('fiscal_quarter') and h.get('eps') is not None} if two else P.rep; printed = [fq_end(h['fiscal_quarter']) for h in hist if h.get('fiscal_quarter')]
    fwd = [q for q in Q if not q.get('actual')]
    t1 = fwd[0]['tax'] if fwd else None   # the first forecast quarter's tax: the bridge logged and tested at it
    b1 = P.bridge(fwd[0]) if fwd else dict(gap=None, quarters=[], flags=[], how='no forecast quarter')   # first forecast quarter's conversion (data/zacks_basis.json, 2026-11-19)
    if b1['gap'] is None: return None, f'model {R}: {b1["how"]}'
    def our(q, base, items): return ep.yahoo_eps(sym, dict(q, eps=base), items)[0]
    gap, gaps = our(fwd[0], fwd[0]['eps'], b1['items']) - fwd[0]['eps'] if two else b1['gap'], [r['gap'] for r in b1['quarters']]
    notes = []
    if sym in PERIMETER: notes.append(f'perimeter: {PERIMETER[sym]}; reported quarters not used for the bridge (gap 0), FY1 not scored')
    if 'model_gap' in b1['flags']:
        notes.append(f"model gap: reported quarters sit {', '.join(f'{g:+.2f}' for g in gaps)} from the engine formula + the Zacks conversion, all one side; an item the engine leaves out (fix the model, not added)")
    if 'basis_open' in b1['flags'] and not two: notes.append(f"Zacks basis partly unexplained: {(P.B or {}).get('open')}")
    if sym in APART and not co: notes.append(f'scored apart: {APART[sym]}')
    last_act = max((q['end'] for q in Q if q.get('actual')), default=None)
    if last_act and not any(near(e, last_act) for e in rep) and sym not in PERIMETER:
        notes.append(f'stale Zacks table: the model has the quarter to {last_act} as reported, the Zacks reported-EPS table does not yet')
    def ours_q(q): return our(q, q['eps'], P.bridge(q)['items']) if two else q['eps'] + P.bridge(q)['gap']   # the one path: engine quarter EPS + that quarter's named Zacks conversion
    out = []
    for slot, fr in (('FY1', fys[0]), ('FY2', fys[1])):
        fe = fr['date']; fs = (d_(fe) - dt.timedelta(days=365 - 20)).isoformat()
        qs = [q for q in Q if fs < q['end'] <= (d_(fe) + dt.timedelta(days=20)).isoformat()]
        if len(qs) != 4: out.append(dict(slot=slot, fy_end=fe, skipped=f'model has {len(qs)} quarters in the fiscal year to {fe}')); continue
        if slot == 'FY1' and sym in PERIMETER: out.append(dict(slot=slot, fy_end=fe, skipped=f'perimeter change inside FY1: {PERIMETER[sym]}')); continue
        parts, n_rep, cq = [], 0, []
        for q in qs:
            r_ = next((rep[e] for e in rep if near(e, q['end'])), None)
            if slot == 'FY1' and r_ is not None: parts.append(r_['eps']); n_rep += 1; cq.append(r_['eps'])   # reported, as consensus carries it
            else:   # forecast quarters (and a quarter the model has as reported before Zacks' table does: its formula + bridge, as before)
                parts.append(ours_q(q) if not q.get('actual') else our(q, P.formula(q), P.conversion(q, P.formula(q))[1]) if two else P.formula(q) + P.conversion(q, P.formula(q))[0])
                qc = next((fnum(x['eps_estimate_average']) for x in qrs if near(x['date'], q['end'])), None); cq.append(qc)
        fcf = sum(fcf_q(q) for q in qs)
        cons, cons_note = fnum(fr['eps_estimate_average']), None
        if slot == 'FY1' and all(x is not None for x in cq) and cons is not None:   # FY1 record vs reported + quarter consensus
            qsum = sum(cq)
            if abs(qsum - cons) > CONS_TOL * max(abs(cons), 0.05):  # tol-ok: threshold flags two outside consensus sources far apart
                cons_note = f'Zacks FY1 record {cons:.2f} disagrees with its reported quarters plus quarter consensus ({qsum:.2f}); quarter sum used'
                cons = round(qsum, 4)
        out.append(dict(slot=slot, fy_end=fe, fy_label=qs[-1].get('fy'), ours_eps=round(sum(parts), 4), quarters_reported=n_rep,
                        ours_fcf_ps=round(fcf, 4), cons_eps=cons, cons_fy_record=fnum(fr['eps_estimate_average']), cons_note=cons_note, cons_n=fnum(fr.get('eps_estimate_analyst_count')),
                        cons_rev=fnum(fr.get('revenue_estimate_average')), cons_retrieved=retrieved))
    # quarterly calls (Kilian 2026-11-16 "we should be doing this on a quarterly basis not a yearly one"): every unreported model
    # quarter that has a Zacks quarterly consensus (the feed gives the next two): Q+1 and Q+2, the same path as the pre-print log
    k = 0
    for x in qrs:
        e = x['date']
        if any(near(e, r) for r in printed): continue
        q = next((q for q in Q if not q.get('actual') and near(q['end'], e)), None)
        if q is None: continue
        k += 1
        if k > 2: break
        qp = P.quarter(q['end'])
        ours, build_note = qp['eps'], qp['how'][:500]
        if two: ours, how = ep.yahoo_eps(sym, q, qp['bridge']['items']); build_note = f'scored on Yahoo: {how}'[:500]
        wsp = None
        try:
            import whisper as wh_
            w_ = (wh_.filed(sym, None, spot_of(sym), D, company_street=fnum(x['eps_estimate_average']), basis='company') if co else
                  wh_.whisper(sym, fnum(x['eps_estimate_average']), spot_of(sym), D)); wsp = dict(eps=w_.get('whisper_eps'), basis=w_.get('basis'))
        except Exception as ex: step_ok.note(f'{sym}: whisper', ex); wsp = dict(eps=None, basis=f'whisper failed: {str(ex)[:80]}')
        out.append(dict(slot=f'Q+{k}', fy_end=e, fy_label=q.get('label'), ours_eps=ours, engine_eps=q['eps'], bridge=round(ours - q['eps'], 4) if two else qp['bridge']['gap'], build=build_note, whisper_eps=wsp['eps'], whisper_basis=wsp['basis'], quarters_reported=0,
                        ours_fcf_ps=round(fcf_q(q), 4), cons_eps=fnum(x['eps_estimate_average']), cons_fy_record=None, cons_note=None,
                        cons_n=fnum(x.get('eps_estimate_analyst_count')), cons_rev=fnum(x.get('revenue_estimate_average')), cons_retrieved=retrieved))
    ok = [c for c in out if 'skipped' not in c]
    f1 = next((c for c in ok if c['slot'] == 'FY1'), None); f2 = next((c for c in ok if c['slot'] == 'FY2'), None)
    flag = '; '.join(n for n in notes if not n.startswith('stale')) or None
    stale = next((n for n in notes if n.startswith('stale')), None)
    growth = None
    if f1 and f2:
        if f1.get('cons_rev') and f2.get('cons_rev'): growth = f2['cons_rev'] / f1['cons_rev'] - 1
        elif f1['cons_eps'] and f1['cons_eps'] > 0 and f2['cons_eps']: growth = f2['cons_eps'] / f1['cons_eps'] - 1
    for c in out:
        c.update(eps_basis='company' if co else 'zacks', model_date=R, model_file=src, ebit_basis=mi.get('ebit_basis'), gap_per_quarter=round(gap, 4), gap_tax=t1, gap_quarters=len(b1['quarters']),
                 reported_restated=P.restated, bridge_flags=b1['flags'],
                 basis_check=flag, stale_table=stale, gap_quarter_values=[round(g, 4) for g in gaps], growth=round(growth, 4) if growth is not None else None,
                 growth_name=bool(growth is not None and growth >= GROWTH_CUT))
    return out, None


def fy_actual(qs, fe):
    """FY EPS from one basis's rows: the four reported quarters ending in (fe - 1y, fe]. None until all four are in."""
    fs = (d_(fe) - dt.timedelta(days=365 - 20)).isoformat(); hi = (d_(fe) + dt.timedelta(days=20)).isoformat()
    xs = [v for e, v in qs.items() if fs < e <= hi and v.get('eps') is not None]
    if len(xs) != 4: return None
    return dict(eps=round(sum(x['eps'] for x in xs), 4), off_basis=[x['fiscal_quarter'] for x in xs if (x.get('consensus') or 0) > 0 and abs(x['eps'] / x['consensus'] - 1) > 0.5],  # tol-ok: threshold flags an off-basis report (EPS half off the consensus basis)
                reported=max(x['date_reported'] for x in xs))


def binom_p(k, n):
    """One-sided P(X >= k | n, 0.5)."""
    return sum(math.comb(n, j) for j in range(k, n + 1)) / 2 ** n if n else None


def stats(units):
    """units: list of dicts with o, a (normalized), hit (0..1), ours, cons, act."""
    if not units: return dict(n=0)
    n = len(units); hits = sum(u['hit'] for u in units)
    eo = sorted(abs(u['ours'] - u['act']) for u in units); ec = sorted(abs(u['cons'] - u['act']) for u in units)
    med = lambda x: x[len(x) // 2] if len(x) % 2 else (x[len(x) // 2 - 1] + x[len(x) // 2]) / 2
    saa = sum(u['a'] ** 2 for u in units)
    return dict(n=n, hit_rate=round(hits / n, 3), p_vs_coin=round(binom_p(round(hits), n), 4),
                error_cut=round(1 - med(eo) / med(ec), 3) if med(ec) else None,
                capture_f=round(sum(u['o'] * u['a'] for u in units) / saa, 3) if saa else None)


def need_n(p, alpha_z=1.645, power_z=0.842):
    """Calls needed to show a hit rate p beats a coin (one-sided 5%, 80% power), independent calls."""
    return math.ceil(((alpha_z * 0.5 + power_z * math.sqrt(p * (1 - p))) / (p - 0.5)) ** 2)


def flagged(c):
    """Left out of every score: a basis check, or a consensus on another basis than the number."""
    return c.get('basis_check') or c.get('eps_basis', 'zacks') != c.get('cons_basis', 'zacks')


def on_file(S, s): return any(c['symbol'] == s and c.get('eps_basis') == 'company' for c in S['calls'].values())  # its calls keep their basis if the setting changes


def file_quarters(S, s, rows, chist):
    """Adds the name's reports to S['quarters'] (Zacks) and S['quarters_company']. A row with no eps says the quarter has printed; it never
    replaces a Zacks figure. Returns the history on the basis the name's numbers are on now."""
    co = company(s); Z = S['quarters'].setdefault(s, {}); held = co or on_file(S, s)
    for h in rows:
        if not h.get('fiscal_quarter'): continue
        e = fq_end(h['fiscal_quarter']); v = {k: h.get(k) for k in ('fiscal_quarter', 'date_reported', 'eps', 'consensus', 'source')}
        if eps_path.zacks_stopped(s, h['date_reported']): v.update(eps=None, consensus=None)
        if v['eps'] is not None or (Z.get(e) or {}).get('eps') is None or not str(Z[e].get('source') or '').startswith('Nasdaq'): Z[e] = v
    if not held: return rows
    C = S.setdefault('quarters_company', {}).setdefault(s, {})
    for h in rows:
        if not h.get('fiscal_quarter'): continue
        e = fq_end(h['fiscal_quarter']); y = next((v for k, v in (chist.get(s) or {}).items() if near(k, e)), {})
        C[e] = dict(fiscal_quarter=h['fiscal_quarter'], date_reported=h['date_reported'], eps=y.get('eps'), consensus=y.get('consensus'), source=y.get('source'))
    return sorted(C.values(), key=lambda h: h['date_reported']) if co else rows


HOLD = {'AVGO'}  # its saved calls made against Zacks's consensus stay there, unscored: a saved forecast keeps the source it was made on (Kilian card 2026-12-29 'Yahoo for all 14')


def held(c): return c['symbol'] in HOLD and c.get('eps_basis') == 'company' and c.get('cons_basis', 'zacks') == 'zacks'


def rebase(c, r, D):
    """An open call re-logged on the company basis takes that basis's consensus and whisper; the Zacks ones are kept beside them."""
    for k in ('cons_at_call', 'whisper_at_call', 'cons_path'): c[k.replace('_', '_zacks_', 1)] = c.get(k)
    c.update(cons_at_call=fnum(r['eps_estimate_average']), cons_basis='company', cons_date=D, cons_path={}, whisper_at_call=None)
    if c['slot'].startswith('Q+'):
        import whisper as wh
        try: c['whisper_at_call'] = wh.filed(c['symbol'], None, spot_of(c['symbol']), D, company_street=c['cons_at_call'], basis='company')['whisper_eps']
        except Exception as ex: step_ok.note(f"{c['symbol']}: whisper", ex)


def score_actuals(S):
    """Every call's actual on its own basis, worked out again each run, so one from another basis never stays."""
    S['unscored'] = {}
    for key, c in S['calls'].items():
        b = c.get('eps_basis', 'zacks'); Q = S['quarters'].get(c['symbol'], {}); src = S.get('quarters_company', {}).get(c['symbol'], {}) if b == 'company' else Q
        if c['slot'].startswith('Q+'):
            h = next((v for e, v in src.items() if near(e, c['fy_end']) and v.get('eps') is not None), None); done = any(near(e, c['fy_end']) for e in Q)
            a = h and dict(eps=h['eps'], reported=h['date_reported'],
                           off_basis=[h['fiscal_quarter']] if (h.get('consensus') or 0) > 0 and abs(h['eps'] / h['consensus'] - 1) > 0.5 else [])  # tol-ok: threshold flags an off-basis report (EPS half off the consensus basis); source: this line's own rule before 2026-12-22, re-indented only
        else:
            a = fy_actual(src, c['fy_end']); done = any(near(e, c['fy_end']) for e in Q)  # the year's last quarter is out
        new = dict(actual_eps=a['eps'], actual_reported=a['reported'], actual_off_basis=a['off_basis']) if a else {}
        if done and not a:
            new['unscored'] = S['unscored'][key] = (f"Zacks tracking stopped {eps_path.zacks_stop(c['symbol'])}" if b == 'zacks' and eps_path.zacks_stop(c['symbol']) else
                                                  f"no actual on file on the basis it was filed on ({b})")
        for k in ('actual_eps', 'actual_reported', 'actual_off_basis', 'unscored'):
            if k in new: c[k] = new[k]  # in place: the saved key order stays
            else: c.pop(k, None)


def run(D):
    import preprint_log as pl, earnings_miss as em, whisper as wh
    S = step_ok.read(OUT, {}); S.setdefault('calls', {}); S.setdefault('quarters', {}); S.setdefault('skipped', {})
    Cal = step_ok.read(CAL, {}); Mis = step_ok.read(MISS, {}); FC = step_ok.read(FCFC, {})
    names = sorted(n for n in pl.driver_model_names() if n not in NO_CONSENSUS)
    refresh_ahead([s for s in names if company(s) or s not in S.get('skipped', {})], D)  # a name skipped last time may never ask for it
    # 1. accumulate reported quarters, Zacks' and the company-basis ones (the feeds only hold the last few)
    chist = wh.refresh_company([s for s in names if company(s) or on_file(S, s)], stated=True)
    past = {s: em.past_reports(Cal.get(s), Mis.get(s)) for s in names}; hists = {s: file_quarters(S, s, past[s], chist) for s in names}
    # 2. log new calls; 3. consensus path for every open call
    S['skipped'] = {}; S['build_failed'] = {}; logged = []
    for s in names:
        try: cs, why = build(s, D, hists[s], past[s])
        except Exception as e: cs, why = None, f'build failed: {str(e)[:100]}'; S['build_failed'][s] = f'{type(e).__name__}: {str(e)[:100]}'  # caught: in build_failed, which attribution names
        if cs is None: S['skipped'][s] = why; continue
        for c in cs:
            if 'skipped' in c: S['skipped'][f"{s} {c['slot']}"] = c['skipped']; continue
            key = f"{s}|{c['fy_end']}|{c['slot']}|{c['model_date']}"
            if both(s) and S['calls'].get(key, {}).get('eps_basis', 'company') != 'company': key += '|yahoo'  # the one saved on Zacks stays as it is
            last = max((h['date_reported'] for h in hists[s] if h.get('date_reported')), default='')
            if key not in S['calls'] and c['eps_basis'] == 'zacks' and str(c.get('cons_retrieved'))[:10] <= last:
                S['skipped'][f"{s} {c['slot']}"] = f"no call filed: the Zacks figures are from {str(c.get('cons_retrieved'))[:10]}, before the report of {last}"; continue
            if key not in S['calls']:
                S['calls'][key] = dict(symbol=s, logged=D, cons_basis=c['eps_basis'], cons_date=D, cons_at_call=c['cons_eps'], whisper_at_call=c.get('whisper_eps'), cons_path={}, **c); logged.append(key)
            else:
                # a model finished in place on the same model date (later fixes/picks written into that round): re-log the finished
                # number while the quarter is still unreported (Kilian 2026-11-23 "just make the call whatever is on the eps surprise
                # artifact"); first number kept in ours_eps_first; a printed quarter's call never moves
                o = S['calls'][key]
                printed = any(near(e, c['fy_end']) for e in S['quarters'].get(s, {})) if c['slot'].startswith('Q+') else c.get('quarters_reported') != o.get('quarters_reported')
                if o.get('actual_eps') is None and not printed and (c.get('ours_eps') or 0) != (o.get('ours_eps') or 0):
                    o.setdefault('ours_eps_first', o['ours_eps'])
                    o.setdefault('relog_finish', []).append(dict(date=D, was=o['ours_eps'], now=c['ours_eps'], engine_was=o.get('engine_eps'), bridge_was=o.get('bridge')))
                    o.update({k: v for k, v in c.items() if k not in ('cons_eps', 'whisper_eps', 'whisper_basis', 'cons_retrieved', 'cons_n', 'cons_rev', 'cons_fy_record', 'cons_note')})
                    logged.append(key + ' (re-logged: model finished in place)')
        co, two = company(s), both(s); _, fys, qrs = consensus(s, D, refresh=False, zacks=two); yah = on_company(s, fys, qrs) if two else None; old = (two or not co) and stale(jl(os.path.join(EST, f'{s}.json'), None), D)  # its refresh failed or was not asked: no point for tonight
        if two or not co: beside(S, s, D, fys, qrs)
        for k, c in S['calls'].items():
            if c['symbol'] != s: continue
            b = c.get('eps_basis', 'zacks'); r = match(c, *(yah if two and b == 'company' else (fys, qrs)))
            if r and held(c): c.setdefault('yahoo_path', {})[D] = fnum(r['eps_estimate_average'])  # kept beside; no score reads it
            elif r and co and c.get('eps_basis') == 'company' and c.get('cons_basis', 'zacks') == 'zacks' and not any(near(e, c['fy_end']) for e in S['quarters'].get(s, {})): rebase(c, r, D)
            if r and not (old and b == 'zacks') and not held(c) and (two or b == ('company' if co else 'zacks')) and fnum(r['eps_estimate_average']) is not None: c['cons_path'][D] = fnum(r['eps_estimate_average'])
            f = (FC.get(s) or {}).get(c['fy_end'])
            if f and c.get('cons_fcf_ps') is None and f.get('date', '') <= c['logged']: c['cons_fcf_ps'] = f['value']; c['cons_fcf_src'] = f.get('url')
    for f in _FETCH.values(): f.exception()  # a refresh nobody asked for finishes before the next step reads the files
    # 4. actuals and scoring
    score_actuals(S)
    S['zacks_not_answering'] = dict(ZACKS_OLD); S['summary'] = summarize(S, D); S['as_of'] = D; S['method'] = __doc__; S['pass_marks'] = PASS
    S['generated'] = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    json.dump(S, open(OUT, 'w'), indent=1)
    return S, logged


def summarize(S, D):
    calls = list(S['calls'].values()); out = dict(calls=len(calls), names=len({c['symbol'] for c in calls}))
    for slot in ('Q+1', 'Q+2', 'FY1', 'FY2'):
        cs = [c for c in calls if c['slot'] == slot]
        blk = dict(calls=len(cs), basis_flagged=sorted({c['symbol'] for c in cs if c.get('basis_check')}))
        # scored (year reported)
        U = {}
        for c in cs:
            if c.get('actual_eps') is None or flagged(c) or not c.get('cons_at_call') or c.get('actual_off_basis'): continue
            o, a, cc = c['ours_eps'], c['actual_eps'], c['cons_at_call']
            if sg(o - cc) == 0 or sg(a - cc) == 0: continue
            U.setdefault((c['symbol'], c['fy_end']), []).append(dict(ours=o, act=a, cons=cc, o=(o - cc) / abs(cc), a=(a - cc) / abs(cc),
                                                                     hit=float(sg(o - cc) == sg(a - cc)), growth=c.get('growth_name')))
        units = [dict({k: sum(x[k] for x in v) / len(v) for k in ('ours', 'act', 'cons', 'o', 'a', 'hit')}, growth=v[0]['growth']) for v in U.values()]
        blk['scored'] = dict(all=stats(units), growth=stats([u for u in units if u['growth']]))
        # early read: consensus drift since the call (newest call per name-year)
        newest = {}
        for c in cs:
            if flagged(c) or not c.get('cons_at_call'): continue
            k = (c['symbol'], c['fy_end'])
            if k not in newest or c['logged'] > newest[k]['logged']: newest[k] = c
        dr = []
        for c in newest.values():
            pts = [v for d, v in sorted(c['cons_path'].items()) if d > c['logged']]
            if not pts: continue
            gap = c['ours_eps'] - c['cons_at_call']; mv = pts[-1] - c['cons_at_call']
            if abs(gap) < 1e-9: continue
            dr.append(dict(symbol=c['symbol'], fy_end=c['fy_end'], logged=c['logged'], ours=c['ours_eps'], cons_at_call=c['cons_at_call'],
                           cons_now=pts[-1], joined=None if mv == 0 else sg(mv) == sg(gap), share_closed=round(mv / gap, 3)))
        moved = [x for x in dr if x['joined'] is not None]
        blk['drift'] = dict(n=len(dr), moved=len(moved), joined=sum(x['joined'] for x in moved),
                            median_share_closed=round(sorted(x['share_closed'] for x in dr)[len(dr) // 2], 3) if dr else None)
        # tonight's book of calls: how far we are from consensus, by name (newest call)
        lat = {}
        for c in cs:
            if c['symbol'] not in lat or c['logged'] >= lat[c['symbol']]['logged']: lat[c['symbol']] = c
        blk['latest'] = [dict(symbol=c['symbol'], fy_end=c['fy_end'], model_date=c['model_date'], ours=c['ours_eps'], cons=c['cons_at_call'],
                              diff=round((c['ours_eps'] - c['cons_at_call']) / abs(c['cons_at_call']), 4) if c.get('cons_at_call') else None,  # / |cons|: right sign for loss-makers
                              whisper=c.get('whisper_at_call'), build=(c.get('build') or '')[:60],
                              ours_fcf_ps=c.get('ours_fcf_ps'), cons_fcf_ps=c.get('cons_fcf_ps'), growth=c.get('growth_name'),
                              basis_check=c.get('basis_check'), actual=c.get('actual_eps'))
                         for c in sorted(lat.values(), key=lambda c: c['symbol'])]
        nxt = sorted({c['fy_end'] for c in cs if c.get('actual_eps') is None})
        blk['first_scoreable_year_end'] = nxt[0] if nxt else None
        out[slot] = blk
    pool = []
    for slot in ('Q+1', 'Q+2'):
        for c in calls:
            if c['slot'] != slot or c.get('actual_eps') is None or flagged(c) or not c.get('cons_at_call') or c.get('actual_off_basis'): continue
            o, a, cc = c['ours_eps'], c['actual_eps'], c['cons_at_call']
            if sg(o - cc) and sg(a - cc): pool.append(((c['symbol'], c['fy_end']), dict(ours=o, act=a, cons=cc, o=(o - cc) / abs(cc), a=(a - cc) / abs(cc), hit=float(sg(o - cc) == sg(a - cc)), growth=c.get('growth_name'))))
    U = {}
    for k, v in pool: U.setdefault(k, []).append(v)
    units = [dict({kk: sum(x[kk] for x in v) / len(v) for kk in ('ours', 'act', 'cons', 'o', 'a', 'hit')}, growth=v[0]['growth']) for v in U.values()]
    W = {}
    for c in calls:   # the same quarters against the buy-side whisper (valuation/whisper.py: 1/2 own median beat + 1/2 sector beat on the Street)
        if not c['slot'].startswith('Q+') or c.get('actual_eps') is None or flagged(c) or c.get('actual_off_basis') or c.get('whisper_at_call') is None: continue
        o, a, w = c['ours_eps'], c['actual_eps'], c['whisper_at_call']
        if sg(o - w) and sg(a - w): W.setdefault((c['symbol'], c['fy_end']), []).append(dict(ours=o, act=a, cons=w, o=(o - w) / abs(w), a=(a - w) / abs(w), hit=float(sg(o - w) == sg(a - w))))
    wunits = [{kk: sum(x[kk] for x in v) / len(v) for kk in ('ours', 'act', 'cons', 'o', 'a', 'hit')} for v in W.values()]
    out['quarters'] = dict(scored=dict(all=stats(units), growth=stats([u for u in units if u['growth']])), vs_whisper=stats(wunits),
                           next_print=min((c['fy_end'] for c in calls if c['slot'] == 'Q+1' and c.get('actual_eps') is None), default=None),
                           meaning='each name-quarter once (its Q+1 and Q+2 calls averaged); a call is right if we were on the side of consensus the report landed')
    out['calls_needed'] = {f'{p:.2f}': need_n(p) for p in (0.80, 0.70, 0.65, 0.60)}
    out['calls_needed_meaning'] = ('independent name-quarters (or name-years) needed to show the hit rate beats a coin (one-sided 5%, 80% power) if the true '
                                   'rate is the key; ~25 names give ~100 name-quarters a year (~25 FY2 name-years), fewer in effect because names in one '
                                   'theme (AI capex) miss together')
    return out


if __name__ == '__main__':
    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import cli_words; cli_words.only('[D]', '--file-fcf SYM TEXT X TEXT')
    if len(sys.argv) > 1 and sys.argv[1] == '--file-fcf':
        sym, fe, v, url = sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5]
        F = step_ok.read(FCFC, {}); F.setdefault(sym, {})[fe] = dict(value=v, url=url, date=dt.date.today().isoformat())
        json.dump(F, open(FCFC, 'w'), indent=1); print('filed', sym, fe, v); sys.exit()
    step_ok.watch()
    D = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat()
    S, logged = run(D)
    print(f"consensus calls {D}: {len(logged)} new, {S['summary']['calls']} on file, {S['summary']['names']} names; skipped {S['skipped']}")
    print('quarters pooled', S['summary']['quarters'])
    if S['unscored']: print('printed but not scored:', S['unscored'])
    for slot in ('Q+1', 'Q+2', 'FY1', 'FY2'):
        b = S['summary'][slot]
        print(f"\n{slot}: scored {b['scored']['all']}; drift {b['drift']}; basis flagged {b['basis_flagged']}")
        for x in b['latest']:
            print(f"  {x['symbol']:6s} {x['fy_end']} ours {x['ours']:>8.2f} cons {x['cons'] if x['cons'] is not None else float('nan'):>8.2f} "
                  f"diff {x['diff'] if x['diff'] is not None else float('nan'):+.1%} fcf/sh {x['ours_fcf_ps']:.2f} {'growth' if x['growth'] else ''} {'BASIS' if x['basis_check'] else ''}")
