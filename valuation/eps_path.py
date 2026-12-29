"""One EPS path (Kilian 2026-11-17: "why would they disagree at all this is the same as the model disagreeing with what you put on
the sheet there should be no disagreement whatsoever").

Every quarter EPS we score, log or act on (routines/preprint_log.our_quarter, so the pre-print log and expected_miss.py, and
scoring/consensus_calls.py Q+1, Q+2, FY1, FY2) is

    ours = the engine's own quarter EPS (model_engine.value quarters[i]['eps'], the figure the model Sheet shows)
         + the Zacks bridge for that quarter (bridge() below, the ONLY place the basis changes to Zacks'; logged to data/eps_bridge.json)

and nothing else. There is no second build. Where the engine's EPS is wrong (a tax rate, interest, shares), it is fixed in the model,
so the Sheet changes too (rule 11; a change that moves a live target needs Kilian's OK). The filings build in preprint_log
(quarter_build) is kept only as a cross-check on the model's inputs (ours_detail.filings_check), never as our number.

Zacks bridge = an explicit conversion, per name, from the model's EPS basis to the EPS measure Zacks reports (Kilian 2026-11-19 on the
Self-scoring doc: "this is not how you should do it; i suspect zacks is reporting adj. eps for some companies, you need to go find out
what non-gaap measure they are using"). The median of past gaps is gone. data/zacks_basis.json holds, per name:
  zacks        the measure Zacks reports, found by matching Zacks' reported EPS to GAAP diluted EPS (SEC XBRL) and to the company's own
               non-GAAP EPS (earnings release) quarter by quarter, with the sources (e.g. MRVL: company non-GAAP less stock comp after tax)
  items        the named conversion items, each computed from the engine's OWN forecast quarter (the model Sheet's lines):
               sbc  -stock comp x (1 - tax) / shares   (tax = the quarter's own rate, or a number with its filed source)
               da   +D&A x (1 - tax) / shares          (AMBQ: Ambiq's non-GAAP, and so Zacks, adds back D&A)
               marks +unrealized derivative marks x (1 - tax) / shares (VST, 2026-11-23: Zacks reports GAAP incl. hedge marks; forecast
                    quarters = the item's 'schedule', the expected reversal of marks already booked on positions settling in the quarter,
                    from the 10-Q maturity table, new marks 0; reported quarters = the filed total unrealized marks)
               other named GAAP items (VST: asset_closure, decommissioning, transition, purchase_accounting, insurance, other,
                    impairment): pretax GAAP effect per quarter from the item's 'pretax' (or 'schedule'), x (1 - tax) / shares;
                    reported quarters = the filed amount from the company's GAAP reconciliation
               per_share basic_if_loss: a loss quarter on basic shares (diluted / basic from the set's own share fields)
               no items: Zacks' measure is the model's basis (one-offs, marks and other items the model does not forecast are left out
               by both), the bridge is 0 and ours = the engine's EPS
  quarters     the filed evidence per reported quarter (Zacks, GAAP, company non-GAAP, the items, the check arithmetic)
Reported quarters are checked, never averaged: Zacks - (the engine formula at the quarter's own filed tax + the items, filed SBC/D&A where
the basis file has them) is a MODEL gap (an item the engine leaves out: interest income on net cash, other income). Reported quarters are
measured at their own filed diluted shares (Path._filed_shares, 2026-11-23), so share timing is no longer part of it.
It is shown per quarter and flagged (model_gap when every checked quarter sits on the same side by more than 3% of Zacks), never added
(rules 7/5: no past quarter's gap carried forward; the model is fixed instead). Flags: basis_open (the basis file names an unexplained
part, e.g. AVGO), perimeter (MOD: reported quarters are whole-company), marks (GOOGL/AMZN/VST: score against Zacks ex marks).
A name missing from data/zacks_basis.json gets no number (gap None): its Zacks measure has to be found first.
Research only: nothing here changes valuation."""
import atexit, copy, datetime as dt, json, os, statistics, sys, threading
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'routines'))
LOG = os.environ.get('EPS_BRIDGE_LOG', os.path.join(HERE, 'data', 'eps_bridge.json'))  # one entry per name (latest), overwritten: no growth
BASIS_FILE = os.path.join(HERE, 'data', 'zacks_basis.json')  # write it ONLY through zacks_basis_io.update(sym, fn): per-name merge
CHECK_N, GAP_TOL, OFF = 4, 0.03, 0.5   # reported quarters checked; model_gap when all sit > GAP_TOL x |Zacks| on one side; off-basis report
PERIMETER = {'MOD': 'Performance Technologies spin closed 2026-10-01; reported quarters and FY1 consensus are whole-company, the model is Climate only'}
# Replaced 2026-11-19 by data/zacks_basis.json: MARKS_ONLY (GOOGL AMZN VST) and NOISE_ZERO (NFLX META T INTC) were zero bridges set by
# hand; their Zacks measures are now in the basis file with the filed evidence (no conversion items), so the same 0 comes from there.


CENT = 0.005 + 1e-9  # 2026-12-09 (Kilian "don't allow any gap to just sit there ever again"): a reported quarter's Zacks - formula - items
# must be split into named filed pieces to within half a cent (Zacks reports to the cent; same tolerance as eps_tieout.CENT, Kilian
# 2026-11-23 "it shouldn't miss at all"). basis_gap_check.py FAILs the morning audit on any quarter that is not.


def unexplained(B, rows):
    """[(end, zacks, residual, named_sum, left)] for reported-quarter rows (Path.checks) whose residual is not split into named
    pieces to within CENT. Named pieces: the basis file's quarter row 'named' = [{item, per_share, src}] (per share, + = Zacks above
    our formula), each a filed item with its source; the model is still fixed where the item is one it should forecast (rule 19)."""
    filed = {r['end']: r for r in (B or {}).get('quarters') or []}
    out = []
    for r in rows or []:
        if r.get('flag') in ('no_basis_row', 'shares_unread'):  # 2026-12-21: a quarter that could not be checked is reported, never
            out.append((r['end'], r.get('zacks'), r.get('residual'), 0.0, r['flag'])); continue  # skipped or measured on wrong shares
        if r.get('zacks') is None or r.get('residual') is None: continue
        fr = next((filed[e] for e in filed if _near(e, r['end'])), None) or {}
        named = sum(float(n.get('per_share') or 0) for n in fr.get('named') or [])
        left = r['residual'] - named
        if abs(left) > CENT: out.append((r['end'], r['zacks'], r['residual'], round(named, 4), round(left, 4)))
    return out


_BASIS = {}  # (file, its change time and size) -> the record: one attribution asked 273 times, each with a folder listing on the shared folder (2026-12-28)


def basis(sym):
    try:
        st = os.stat(BASIS_FILE); k = BASIS_FILE, st.st_mtime_ns, st.st_size
        B = _BASIS.get(k)
        if B is None: B = __import__('shared_json').load(BASIS_FILE, depth=1); _BASIS.clear(); _BASIS[k] = B
        return copy.deepcopy(B.get(sym))  # a caller may change what it gets
    except FileNotFoundError: return None  # a damaged file raises: read as empty, a company-scored name would be compared on Zacks' basis


def company_scored(sym, B=None):
    """True when the name is scored on the company's own non-GAAP EPS, not Zacks' (zacks_basis.json 'score': 'company'; AVGO, Kilian
    card 2026-12-09 'Score on Broadcom's non-GAAP': Zacks' AVGO actuals rebuild from no combination of filed items). Then ours = the
    company basis (the items convert to it), reported quarters are checked against the filed company EPS (quarter row 'company'),
    the pre-print Street is the LSEG (Yahoo) consensus and the actual is the company-basis actual (data/earnings_history_company.json)."""
    B = basis(sym) if B is None else B
    return (B or {}).get('score') == 'company'


def yahoo_scored(sym):
    """True when a NEW forecast of the name is scored on Yahoo's estimate and Yahoo's reported EPS: a company-scored name, or one with
    'new_forecasts': 'yahoo' in zacks_basis.json (Kilian card 2026-12-29 'Yahoo for all 14', while Nasdaq is down). A forecast already saved
    keeps the source it was made on, and the model checks and buy holds stay on company_scored: the card changes no model."""
    return company_scored(sym) or (basis(sym) or {}).get('new_forecasts') == 'yahoo'


def yahoo_eps(sym, q, items):
    """(engine quarter q's EPS on the measure Yahoo's analysts forecast, how), for a name yahoo_scored but not company_scored: the items its
    'company.add' names, from the engine quarter or the bridge rows `items` (guide_call_log.company_eps, the guidance log's own number)."""
    r = os.path.join(os.path.dirname(HERE), 'routines')
    if r not in sys.path: sys.path.append(r)
    import guide_call_log
    e, how = guide_call_log.company_eps(sym, q, dict(items=items), {sym: basis(sym)}); return round(e, 4), how


def zacks_stop(sym):
    """The day Zacks tracking stopped for this name, or None (zacks_basis.json 'zacks_stopped'; a name moved to the company basis later gets
    its own day there, so what it reported before the move stays scored)."""
    return (basis(sym) or {}).get('zacks_stopped') if company_scored(sym) else None


def zacks_stopped(sym, reported):
    """True when a Zacks figure reported on this date is not used: it came after the day tracking stopped for the name. One answer for
    every scorer (consensus_calls, preprint_log)."""
    d = zacks_stop(sym); return bool(d) and str(reported) > d


class PathError(Exception): pass
class NoCall(PathError): """There is no quarter EPS to give, by design: nothing broke."""
class NoModel(NoCall): """No reconciled driver-model set."""
class NoQuarters(NoCall): """The model is an annual set."""


def _d(s): return dt.date.fromisoformat(str(s)[:10])
def _near(a, b, tol=20): return abs((_d(a) - _d(b)).days) <= tol  # tol-ok: period one fiscal period's end on a 52/53-week calendar


def _fq_end(fq):
    """'Dec 2026' -> the month's last day (iso)."""
    import calendar
    m = dt.datetime.strptime(fq.strip(), '%b %Y'); return dt.date(m.year, m.month, calendar.monthrange(m.year, m.month)[1]).isoformat()


def base_year_rows(mi, val):
    """The base year's reported quarters as actual rows (2026-11-25, Kilian "if any models cannot accurately model the business fix it",
    AMAT): after a roll the newest fiscal year is the base year, and its four filed quarters sit in driver_build.quarters.reported, but
    the engine builds rows only for the model years, so the reported-quarter checks (eps_tieout, the Zacks bridge) saw no quarter at
    all and passed on nothing. Each base quarter the set reports, and the engine does not already carry, comes back on the engine's
    actual-row shape: EBIT and revenue as reported, the quarter's reported tax_rate (else the first model year's, as the engine does
    for actual quarters), reported EPS, and the filed non-operating lines (interest / other_income / preferred). Read only."""
    Q = mi.get('quarters') or {}; rep = (((mi.get('driver_build') or {}).get('quarters') or {}).get('reported')) or {}
    if not isinstance(Q, dict) or not rep: return []
    have = [q['end'] for q in val.get('quarters') or []]
    t0 = ((val.get('rows') or [{}])[0] or {}).get('tax')
    out = []
    for lab, end in list(zip(Q.get('labels') or [], Q.get('ends') or []))[:4]:
        r = rep.get(lab)
        if not isinstance(r, dict) or r.get('ebit') is None or r.get('revenue') is None or any(_near(end, e, 5) for e in have): continue
        t = r.get('tax_rate', t0)
        if t is None: continue
        q = dict(label=lab, end=end, actual=True, base_year=True, revenue=float(r['revenue']), ebit=float(r['ebit']), tax=float(t))
        if r.get('eps') is not None: q['eps'] = q['eps_reported'] = float(r['eps'])
        for k in ('interest', 'other_income', 'preferred', 'sbc', 'da'):
            if r.get(k) is not None: q[k] = float(r[k])
        out.append(q)
    return out


class Path:
    """The engine's quarters for one model set plus the Zacks bridge. Build with path(sym, R, mi, hist)."""
    def __init__(self, sym, R, mi, val, hist):
        import model_engine as me, preprint_log as pl
        self.sym, self.R, self.mi, self.val = sym, R, mi, val
        self.Q = base_year_rows(mi, val) + (val.get('quarters') or [])
        bal = mi.get('balance') or {}; sh = mi.get('shares') or {}
        self.rate, self.nd = bal.get('interest_rate', 0.05), bal.get('net_debt') or 0.0
        self.sh0, self.chg = sh.get('diluted_now'), sh.get('annual_change', 0)
        self.t0 = sh.get('as_of', bal.get('as_of', R))
        if not self.sh0: raise PathError('model has no diluted share count')
        self._yf = me.yfrac
        self.adjusted = pl.is_adjusted(sym, mi)
        # forecast quarters: our EPS is the engine's own quarters[i]['eps'] (exactly the Sheet's), never recomputed here; the
        # formula below is used only on reported quarters to measure the bridge (the engine's shares can differ in forecast
        # quarters, e.g. buyback_reprice.py re-pricing APP's retired shares, so they are read off the engine's EPS where needed)
        self._sh_fwd = {}
        for q in self.Q:
            if q.get('actual'): continue
            num = self._num(q, q['tax'])
            if abs(q.get('eps') or 0) > 1e-9 and abs(num) > 1e-9: self._sh_fwd[q['end']] = num / q['eps']
        self._sh_rep, self._sh_src = self._filed_shares(mi)  # reported quarters: that quarter's filed diluted shares (2026-11-23)
        self.rep = {}
        for h in hist or []:
            if h.get('fiscal_quarter') and h.get('eps') is not None:
                try:
                    k_ = _fq_end(h['fiscal_quarter'])
                    # 2026-12-21: a Yahoo (LSEG) fallback row never stands in for a Zacks row of the same quarter (VST Jun 2026 read 0.76)
                    if k_ in self.rep and str(h.get('source', '')).startswith('Yahoo') and not str(self.rep[k_].get('source', '')).startswith('Yahoo'): continue
                    self.rep[k_] = h
                except Exception: pass
        aq = [q for q in self.Q if q.get('actual')]
        self.aq, self.restated = pl.sbc_restate(sym, mi, aq)
        self.pairs = sorted(((self.rep[e], q) for q in self.aq for e in self.rep if _near(e, q['end'])), key=lambda p: p[1]['end'], reverse=True)[:CHECK_N]
        self.B = basis(sym)
        self.perimeter = PERIMETER.get(sym)
        self._basic_ratio = None
        if self.B and self.B.get('per_share') == 'basic_if_loss':
            bs = (mi.get('shares') or {}).get(self.B.get('basic_key') or '')
            if bs: self._basic_ratio = self.sh0 / bs
        self._cache = {}

    def _filed_shares(self, mi):
        """({model reported-quarter end: filed diluted weighted-average shares, model units}, {end: source}) (2026-11-23, Kilian "fix it"
        on the Zacks-bridge share-timing gap): a reported quarter is measured at the share count its own EPS was filed on, not today's
        diluted_now (buybacks / issuance since then showed up as a 0.01-0.09 a quarter 'share timing' residual: BKNG, NFLX, APP, AVGO).
        Source: SEC XBRL WeightedAverageNumberOfDilutedSharesOutstanding (preprint_log.filings_q 'dil', the count eps_tieout ties
        filed EPS with). A fiscal Q4 the filer tags only inside the year is the year's diluted average x 4 less Q1-Q3 (a weighted
        average over the year is the mean of its quarters'). A quarter with no filed count keeps diluted now, and says so."""
        aq = [q['end'] for q in self.Q if q.get('actual')]
        if not aq: return {}, {}
        try:
            import preprint_log as pl, secfacts
            F, cf = pl.filings_q(self.sym)
            sc = pl.SCALE.get(mi.get('unit', '$M'), 1e6); u = 1e6 if sc == 1e6 else (1e3 if sc == 1e3 else 1e9 if sc == 1e9 else 1.0)
            qd = dict(F.get('dil') or {}); dil, q4 = dict(qd), set()
            self._basic_rep = {x: v / (1e6 if sc == 1e6 else (1e3 if sc == 1e3 else 1e9 if sc == 1e9 else 1.0)) for x, v in (F.get('basic') or {}).items()}
            s_ = secfacts._series(cf, pl.QC['dil'])
            for y in secfacts._dedupe([e for e in s_[2] if e.get('start')]) if s_ else []:   # fiscal Q4 = 4 x year average - Q1-Q3
                if not 350 <= (_d(y['end']) - _d(y['start'])).days <= 380 or any(_near(e, y['end']) for e in qd): continue
                qs = [v for e, v in qd.items() if _d(y['start']) < _d(e) < _d(y['end'])]
                if len(qs) == 3: dil[y['end']] = 4 * y['val'] - sum(qs); q4.add(y['end'])
        except Exception as e:
            # 2026-12-21: an unread filed count (SEC not answering) used to leave today's diluted count on reported quarters, a false
            # residual (BKNG's 12-21 log read 743.7M shares for quarters filed on 794/770/753M); the check rows now say so instead
            self._sh_err = str(e)[:60] or type(e).__name__
            return {}, {x: f'diluted now (filed shares not read: {str(e)[:60]})' for x in aq}
        out, src = {}, {}
        for x in aq:
            k = next((e for e in dil if _near(e, x)), None)
            if k is None: src[x] = 'diluted now (no filed diluted count for the quarter)'; continue
            out[x] = dil[k] / u
            src[x] = (f"filed diluted {out[x]:,.1f} ({'year x 4 less Q1-Q3' if k in q4 else '10-Q/10-K quarter'}, {k})"
                      + ('' if 0.67 <= out[x] / self.sh0 <= 1.5 else f'; {out[x] / self.sh0:.2f}x diluted now: check for a split/IPO'))
        return out, src

    def shares(self, end):
        """Diluted shares at a quarter end: forecast quarters read off the engine's EPS (the Sheet's); reported quarters the quarter's
        filed diluted weighted average (_filed_shares, 2026-11-23); else diluted now x (1 + annual change)^years after the share date."""
        if end in self._sh_fwd: return self._sh_fwd[end]
        if end in self._sh_rep: return self._sh_rep[end]
        return self.sh0 * (1 + self.chg) ** max(self._yf(self.t0, end), 0)

    def _num(self, q, t):
        """Quarter earnings to common as the engine builds them: a quarter with its own interest / preferred lines (2026-11-20, VST:
        driver_build.quarters.interest / .preferred; filed figures in reported quarters) uses them, else interest on net debt (net cash earns it, 2026-11-23)."""
        if 'interest' in q or 'other_income' in q: return (q['ebit'] - q.get('interest', 0.0) + q.get('other_income', 0.0)) * (1 - t) - q.get('preferred', 0.0)
        return (q['ebit'] - self.rate * self.nd / 4) * (1 - t)  # 2026-11-23: net cash earns the rate (engine quarter line = P/E leg)

    def formula(self, q, tax=None):
        """The engine's quarter EPS (model_engine.value, quarters 'eps'): (EBIT - interest) x (1 - tax) - preferred, over shares."""
        t = q['tax'] if tax is None else tax
        return self._num(q, t) / self.shares(q['end'])

    def _use(self, h, m):
        off = (h.get('consensus') or 0) > 0 and abs(h['eps'] / h['consensus'] - 1) > OFF  # tol-ok: threshold flags an off-basis report (OFF, line 45) and picks the nearer basis
        return h['consensus'] if off and abs(m - h['consensus']) < abs(m - h['eps']) else h['eps']

    def conversion(self, q, eps, filed=None):
        """(gap per share, [item rows]) converting the model-basis EPS `eps` of quarter q to Zacks' measure with the basis file's named
        items. `filed` = the basis file's row for a reported quarter (its filed SBC / D&A replace the engine's where given)."""
        rows, adj = [], 0.0
        sh = self.shares(q['end'])
        for it in (self.B or {}).get('items') or []:
            k = it['item']
            if it.get('kind') == 'prorata_tax':  # 2026-11-25 SNOW (Kilian "if any models cannot accurately model the business fix it"):
                # Zacks = company non-GAAP NI - SBC x (1 - tau), tau = the company's own "income tax effect of adjustments" spread pro rata
                # over its adjustments; that line = non-GAAP tax (model rate x model pre-tax) - GAAP tax, so the SBC shield is
                # SBC / (SBC + other adjustments) x (t x pre-tax - GAAP tax), not a fixed rate (14.7% fit Q2 FY27 only; Q1 FY27 implied ~10%).
                # Forecast GAAP tax and other adjustments from the item ('gaap_tax_pct_rev', 'other_adj' schedule {end: $M}); reported
                # quarters from the basis file's filed row (sbc, gaap_tax, other_adj).
                fr_ = filed or {}
                sbc = fr_.get('sbc'); src_ = 'filed' if sbc is not None else 'model'
                if sbc is None: sbc = q.get('sbc') or 0.0
                pt = q['ebit'] + (q.get('other_income', 0.0) - q.get('interest', 0.0) if ('interest' in q or 'other_income' in q) else -self.rate * self.nd / 4)
                gt = fr_.get('gaap_tax')
                if gt is None: gt = float(it.get('gaap_tax_pct_rev', 0.0)) * (q.get('revenue') or 0.0)
                oa = fr_.get('other_adj')
                if oa is None: oa = next((v for e, v in (it.get('other_adj') or {}).items() if _near(e, q['end'])), 0.0)
                shield = sbc / (sbc + oa) * (q['tax'] * pt - gt) if sbc + oa else 0.0
                v = (-sbc + shield) / sh
                rows.append(dict(item=k, amount=round(sbc, 2), tax=round(shield / sbc, 4) if sbc else 0.0, per_share=round(v, 4), source=src_,
                                 how=f"-sbc {sbc:,.1f} + shield {sbc:,.1f} / ({sbc:,.1f} + other adj {oa:,.1f}) x ({q['tax']:.0%} x pre-tax {pt:,.1f} - GAAP tax {gt:,.1f}) = {shield:,.1f}; / {sh:,.1f} = {v:+.3f}"))
                adj += v; continue
            t = q['tax'] if it.get('tax', 'quarter') == 'quarter' else float(it['tax'])
            raw = (filed or {}).get(k); src_ = 'filed' if raw is not None else 'model'
            if raw is None and k not in ('sbc', 'da'):  # 2026-11-23 VST: named GAAP items (pretax $M, sign = effect on GAAP earnings):
                # 'schedule' per quarter end (marks: expected reversal of booked hedge marks, new marks 0) or a per-quarter 'pretax'
                sch = it.get('schedule') or {}
                raw = next((v for e, v in sch.items() if _near(e, q['end'])), None) if sch else None
                if raw is None: raw = float(it.get('pretax', 0.0))
                src_ = 'schedule' if sch else 'basis'
            if raw is None: raw = q.get(k) or 0.0
            sign = int(it.get('sign', -1 if k == 'sbc' else 1))  # 'sign': +1 adds the item back (company-scored names: + SBC)
            v = sign * raw * (1 - t) / sh
            rows.append(dict(item=k, amount=round(raw, 2), tax=t, per_share=round(v, 4), source=src_,
                             how=f"{'-' if sign < 0 else '+'}{k} {raw:,.1f} x (1 - {t:.1%}) / {sh:,.1f} = {v:+.3f}")); adj += v
        if self._basic_ratio and eps + adj < 0:
            # 2026-11-25 (SNOW +0.054 Q2 FY27 residual): a reported quarter is already on its FILED diluted count (_filed_shares), which in a
            # GAAP loss quarter is the basic count; the step is then filed diluted / filed basic (1.0 in a loss quarter), never diluted now /
            # basic, which moved the loss to basic shares a second time. Forecast quarters (engine diluted shares) keep diluted now / basic.
            ratio, lab = self._basic_ratio, 'diluted / basic'
            if q['end'] in self._sh_rep:
                fb = next((v for e, v in (getattr(self, '_basic_rep', None) or {}).items() if _near(e, q['end'])), None)
                ratio, lab = (self._sh_rep[q['end']] / fb, 'filed diluted / filed basic') if fb else (1.0, 'filed diluted count, no filed basic: none')
            z = (eps + adj) * ratio; v = z - (eps + adj)
            if abs(v) > 1e-12 or ratio != 1.0:
                rows.append(dict(item='basic_shares', per_share=round(v, 4), how=f"loss on basic shares: x {ratio:.3f} ({lab}) = {v:+.3f}")); adj += v
        return adj, rows

    def checks(self):
        """Per reported quarter: Zacks vs the engine formula (at the quarter's own tax) + the named items. The residual is a model gap,
        shown, never added."""
        out = []
        filed = {r['end']: r for r in (self.B or {}).get('quarters') or []}
        for h, q in self.pairs:
            m = self.formula(q); fr = next((filed[e] for e in filed if _near(e, q['end'])), None)
            adj, items = self.conversion(q, m, fr)
            # 2026-12-09 (Kilian "don't allow any gap to just sit there"): a quarter whose basis row names its filed pieces is checked
            # against Zacks' REPORTED EPS; the consensus swap (_use) made GOOGL's marks quarters a consensus-vs-formula gap no filing explains
            z = h['eps'] if fr and fr.get('named') else self._use(h, m + adj)
            if company_scored(self.sym, self.B): z = (fr or {}).get('company')  # 2026-12-09 AVGO card: checked against the filed company EPS
            # 2026-12-21: a company-scored quarter with no basis row (AVGO Q4 FY26) crashed here, so the nightly logged no AVGO bridge
            # from 12-16 on; it now logs with residual None and flag 'no_basis_row', which basis_gap_check reports (RULES 19)
            res = None if z is None else round(z - m - adj, 4)
            fl = 'no_basis_row' if z is None else 'shares_unread' if getattr(self, '_sh_err', None) else None
            out.append(dict(end=q['end'], zacks=z, zacks_reported=h['eps'], engine_formula=round(m, 4), conversion=round(adj, 4),
                            residual=res, gap=res, **({'flag': fl} if fl else {}), ebit=round(q['ebit'], 2), tax=q['tax'], items=items,
                            **({k: fr[k] for k in ('gaap', 'company', 'check') if fr and k in fr}),
                            **({'ebit_as_reported': q['ebit_as_reported']} if 'ebit_as_reported' in q else {})))
        return out

    def zacks_gap(self, q):
        """Per-share conversion of forecast quarter q to Zacks' measure for a company-scored name whose model is already on the company
        basis (2026-12-09 CRDO/SNOW card 'Score on company non-GAAP'): its basis 'items' are empty (company = engine) and Zacks' measure
        is kept as 'zacks_items' for the RULES 25 rows. Names without 'zacks_items' (AVGO: engine already on Zacks' basis): 0."""
        zi = (self.B or {}).get('zacks_items')
        if not zi: return 0.0
        B0 = self.B; self.B = dict(B0, items=zi)
        try: g, _ = self.conversion(q, q['eps'])
        finally: self.B = B0
        return g

    def bridge(self, q):
        """dict(gap, items, quarters, flags, how, zacks_measure) for forecast quarter q (a quarter dict; a bare tax rate picks the first
        forecast quarter at that rate, for old callers). gap None when the name's Zacks measure is not in the basis file."""
        if not isinstance(q, dict):
            q = next((x for x in self.Q if not x.get('actual') and x['tax'] == q), None) or next((x for x in self.Q if not x.get('actual')), None)
            if q is None: return dict(gap=None, items=[], quarters=[], flags=['no_forecast_quarter'], how='no forecast quarter')
        key = q['end']
        if key in self._cache: return self._cache[key]
        if not self.B:
            b = dict(gap=None, items=[], quarters=[], flags=['basis_unchecked'], zacks_measure=None,
                     how=f'Zacks EPS measure for {self.sym} not checked yet (data/zacks_basis.json): no Zacks-basis number')
            self._cache[key] = b; return b
        gap, items = self.conversion(q, q['eps'])
        rows = [] if self.perimeter else self.checks()
        flags = []
        if self.perimeter: flags.append('perimeter')
        if self.B.get('marks'): flags.append('marks')
        if self.B.get('open'): flags.append('basis_open')
        if not self.perimeter and unexplained(self.B, rows): flags.append('basis_gap')  # 2026-12-09: any unnamed reported residual
        rs = [r for r in rows if r['zacks'] is not None and r['residual'] is not None]
        if len(rs) >= 2 and all(abs(r['residual']) > max(GAP_TOL * abs(r['zacks']), 0.01) for r in rs) and len({r['residual'] > 0 for r in rs}) == 1:
            flags.append('model_gap')
        how = (f"Zacks measure: {self.B['zacks']} (model: {self.B.get('model')}); "
               + ('conversion ' + ', '.join(i['how'] for i in items) + f' = {gap:+.3f}' if items else 'no conversion items: Zacks measure = model basis, bridge 0')
               + (f"; reported check (Zacks - formula - items): " + ', '.join(f"{r['end'][:7]} {r['residual']:+.3f}" if r['residual'] is not None else f"{r['end'][:7]} no basis row" for r in rows) if rows else '')
               + (f"; {self.perimeter}" if self.perimeter else '') + (f"; open: {self.B['open']}" if self.B.get('open') else '')
               + (f" [{', '.join(flags)}]" if flags else ''))
        b = dict(gap=round(gap, 4), items=items, quarters=rows, flags=flags, how=how, zacks_measure=self.B['zacks'])
        self._cache[key] = b
        return b

    def quarter(self, end):
        """Our EPS for the model quarter ending near `end`: dict(eps, engine_eps, bridge, tax, label, how, flags), or None."""
        q = next((q for q in self.Q if not q.get('actual') and _near(q['end'], end)), None)
        if q is None: return None
        b = self.bridge(q)
        if b['gap'] is None: return dict(eps=None, engine_eps=q['eps'], bridge=b, tax=q['tax'], label=q['label'], end=q['end'], how=b['how'], flags=b['flags'])
        eps = round(q['eps'] + b['gap'], 4)
        return dict(eps=eps, engine_eps=q['eps'], ebit=q['ebit'], bridge=b, tax=q['tax'], label=q['label'], end=q['end'], flags=b['flags'],
                    how=f"engine {q['label']} EPS {q['eps']:.3f} (the model Sheet's; EBIT {q['ebit']:,.0f}, tax {q['tax']:.1%}) + {b['how']} -> {eps:.3f}")

    def log(self):
        """Writes this name's bridge (at each forecast quarter's tax) to data/eps_bridge.json, one entry per name, replaced each run."""
        try:
            ent = dict(model_date=self.R, logged_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), restated=self.restated, zacks_measure=(self.B or {}).get('zacks'),
                       quarters={q['end']: dict(label=q['label'], engine_eps=q['eps'], tax=q['tax'], **{k: v for k, v in self.bridge(q).items() if k not in ('how', 'zacks_measure')})
                                 for q in self.Q if not q.get('actual')})
        except Exception as e:  # the name's number still goes out; save_log fails the program for the entry
            with _LOG_LOCK: _NOT_BUILT[self.sym] = f'{type(e).__name__}: {str(e)[:100]}'
        else:
            with _LOG_LOCK: _TO_LOG[self.sym] = ent
        if os.getpid() != _MAIN: save_log()  # a forked worker ends without the save below


_TO_LOG, _NOT_BUILT, _LOG_LOCK, _MAIN = {}, {}, threading.Lock(), os.getpid()  # what log() has collected and not saved; names whose entry could not be built


class NotSaved(RuntimeError): """Bridge entries that did not reach LOG."""


def save_log():
    """One save for every name logged: one a name took 2 s each on the shared folder, 36 of the attribution's 44 s (2026-12-28). Raises NotSaved naming
    every name that is not in the file; its entry stays collected, so a later call tries it again. step_ok.finish calls this, so a scoring step names the
    failure and fails; a program that ends without finish saves in _at_exit; a program that reads LOG back itself calls it first."""
    with _LOG_LOCK: new = dict(_TO_LOG); _TO_LOG.clear(); bad = dict(_NOT_BUILT); _NOT_BUILT.clear()
    if new:
        try:
            import shared_json
            while True:  # several processes and threads log at once (2026-11-17, 2026-12-22): again on the newer file when another one saved a name in between
                L = shared_json.load(LOG, depth=1); L.update({s: e for s, e in new.items() if (L.get(s) or {}).get('logged_utc', '') <= e['logged_utc']})
                if not shared_json.save(L): break
        except Exception as e:
            bad.update({s: f'{type(e).__name__}: {str(e)[:100]}' for s in new})
            with _LOG_LOCK: [_TO_LOG.setdefault(s, e_) for s, e_ in new.items()]
    if bad: raise NotSaved('earnings bridge not saved for ' + '; '.join(f"{', '.join(s for s in bad if bad[s] == w)}: {w}" for w in dict.fromkeys(bad.values())))


class _Failed:
    """Stands in for sys.stdout once a save at exit has failed. An exception in an exit handler leaves the exit status at 0; output that can't be flushed makes
    Python end with 120 (docs.python.org, sys.exit), and every other exit handler still runs."""
    closed = False
    def __init__(self, to): self._to = to
    def __getattr__(self, k): return getattr(self._to, k)
    def flush(self): self._to.flush(); raise NotSaved('the program fails because its earnings bridge was not saved')


@atexit.register
def _at_exit():
    try: save_log()
    except Exception as e: print(f'eps_path: {e}', file=sys.stderr); sys.stdout = _Failed(sys.stdout)


def path(sym, hist, ms=None, log=True):
    """Path for sym's newest reconciled driver-model set (preprint_log.model_set), or raises PathError."""
    import preprint_log as pl, model_engine as me
    ms = ms or pl.model_set(sym)
    if not ms: raise NoModel('no reconciled driver-model set')
    R, src, mi = ms
    try: val = me.value(dict(copy.deepcopy(mi), _allow_long=True), R)
    except Exception as e: raise PathError(f'model {R} did not value: {str(e)[:80]}')
    if not val.get('quarters'): raise NoQuarters(f'model {R} has no quarters (annual set): no engine quarter EPS')
    p = Path(sym, R, mi, val, hist); p.src = src
    if log: p.log()
    return p
