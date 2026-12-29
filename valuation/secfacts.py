"""Reported figures straight from SEC XBRL (data.sec.gov companyfacts), so the forecasters stop fetching the same
basics five times and the citation gate can check them by script (token cut, Kilian 2026-10-13).

Usage:
  python3 secfacts.py pack DATE SYM        -> runs/DATE/SYM/facts.json + facts.md (company fact pack, ids F1..)
  python3 secfacts.py peers SYM [SYM ...]  -> prints a filing-based peer table (ids like VZ.ev_ebitda_ttm)
  python3 secfacts.py show SYM             -> prints the fact pack without writing anything
  python3 secfacts.py lookup SYM WORDS... [--period YYYY-MM-DD]
                                           -> every XBRL-tagged concept whose name/label holds all the words (us-gaap, ifrs,
                                              srt, the company's own tags), newest FY / quarter / YTD values with filings
  python3 secfacts.py untagged SYM URL --item "WHAT" [--why "..."] [--update U]
                                           -> registers a filing-document fetch (www.sec.gov/Archives, ix viewer) for text
                                              the tags do not carry; the settings hook refuses those fetches otherwise

XBRL FIRST (Kilian 2026-11-20, VST non-op: interest, preferred dividends and the tax reconciliation were read from filings
by browser/fetch agents at great cost): every filing figure comes from the fact pack or `lookup` first. A filing document
is fetched only for untagged text, after `untagged` (which runs `lookup` on the item): no tagged match -> allowed, logged
in data/sec_text_fetches.jsonl; a tagged match -> refused unless --why says why the tagged figure is not usable, and then it
is a bypass (data/rule_overrides.jsonl, rule "sec-tagged-fetch") listed to Kilian at the update's finish.
A symbol missing from data/cik_map.json can be given as SYM:CIK (checked against the SEC's own ticker list).

Every figure carries the filing it came from (accession + EDGAR folder URL) and the API URL it was read from.
Derived figures (TTM, EBITDA, EV, multiples) say basis "derived" and show the arithmetic.
User-Agents: a script string for data.sec.gov, $SEC_UA for www.sec.gov (edgar_filings.ua_for), a browser string for Yahoo. Cache: /tmp/secfacts_cache (24 h).
Prices for the peer table: Yahoo chart feed (last close)."""
import json, os, re, subprocess, sys, threading, time, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path: sys.path.insert(0, HERE)
from edgar_filings import ua_for  # www.sec.gov refuses a generic User-Agent, so it gets $SEC_UA
import shared_log; from shared_log import append_jsonl  # each row in its own shard file (shared mount, RULES 34)
STALE_BEFORE = (dt.date.today() - dt.timedelta(days=600)).isoformat()
WEB_UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'  # generic browser UA for non-sec.gov hosts (Yahoo)
CACHE = '/tmp/secfacts_cache'
os.makedirs(CACHE, exist_ok=True)

_LOCKS, _LOCKS_GUARD = {}, threading.Lock()
def _get(url, path, max_age=86400):
    with _LOCKS_GUARD: lk = _LOCKS.setdefault(path, threading.Lock())
    with lk: return _get1(url, path, max_age)  # one fetch per cache file at a time (threaded callers, e.g. GOOG and GOOGL share a CIK)

def _get1(url, path, max_age):
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age:
        return json.load(open(path))
    r = subprocess.run(['curl', '-sS', '-A', ua_for(url) if 'sec.gov/' in url else WEB_UA, '-o', path + '.tmp', '-w', '%{http_code}', url], capture_output=True, text=True)
    time.sleep(0.15)
    if r.stdout.strip() != '200':
        if os.path.exists(path + '.tmp'): os.remove(path + '.tmp')
        raise RuntimeError(f'{url} -> HTTP {r.stdout.strip() or r.stderr.strip()}')
    os.replace(path + '.tmp', path)
    return json.load(open(path))

def cik_of(sym):
    if ':' in sym:
        s, c = sym.split(':', 1); c = int(c)
        sub = submissions(c)
        if s.upper() not in [t.upper() for t in sub.get('tickers', [])]:
            raise RuntimeError(f'CIK {c} is {sub.get("name")} with tickers {sub.get("tickers")}, not {s}')
        return s.upper(), c
    m = json.load(open(os.path.join(HERE, 'data', 'cik_map.json')))
    if sym.upper() in m: return sym.upper(), m[sym.upper()]['cik']
    raise RuntimeError(f'{sym}: CIK unknown; pass it as {sym}:CIK (find it on EDGAR company search)')

def submissions(cik): return _get(f'https://data.sec.gov/submissions/CIK{cik:010d}.json', f'{CACHE}/sub_{cik:010d}.json')
def companyfacts(cik): return _get(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json', f'{CACHE}/cf_{cik:010d}.json')

def folder(cik, accn): return f'https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace("-", "")}/'

# concept preference lists (first one with the newest data wins)
C = {
 'revenue': ['RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues', 'SalesRevenueNet',
             'RevenueFromContractWithCustomerIncludingAssessedTax', 'Revenue'],
 'operating_income': ['OperatingIncomeLoss', 'ProfitLossFromOperatingActivities'],
 'net_income': ['NetIncomeLoss', 'ProfitLossAttributableToOwnersOfParent', 'ProfitLoss'],
 'eps_diluted': ['EarningsPerShareDiluted', 'DilutedEarningsLossPerShare'],
 'diluted_shares_wavg': ['WeightedAverageNumberOfDilutedSharesOutstanding', 'WeightedAverageShares'],
 'd_and_a': ['DepreciationDepletionAndAmortization', 'DepreciationAndAmortization', 'DepreciationAmortizationAndAccretionNet',
             'DepreciationAmortizationAndImpairment', 'DepreciationAndAmortisationExpense'],
 'sbc': ['ShareBasedCompensation', 'AllocatedShareBasedCompensationExpense'],
 'cfo': ['NetCashProvidedByUsedInOperatingActivities', 'CashFlowsFromUsedInOperatingActivities'],
 'capex': ['PaymentsToAcquirePropertyPlantAndEquipment', 'PaymentsToAcquireProductiveAssets',
           'PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities'],
 'buybacks': ['PaymentsForRepurchaseOfCommonStock'],
 'dividends_paid': ['PaymentsOfDividendsCommonStock', 'PaymentsOfDividends', 'DividendsPaidClassifiedAsFinancingActivities'],
 'interest_expense': ['InterestExpense', 'InterestExpenseNonoperating', 'InterestExpenseDebt'],
 'income_tax': ['IncomeTaxExpenseBenefit'],
 'pretax_income': ['IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest',
                   'IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments'],
}
NONOP = {  # Kilian 2026-11-20: non-operating lines from XBRL, not from filing text
 'interest_expense_nonop': ['InterestExpenseNonoperating', 'InterestExpenseDebt', 'InterestExpenseOther'],
 'interest_income': ['InvestmentIncomeInterest', 'InterestIncomeOther', 'InvestmentIncomeInterestAndDividend', 'InterestAndOtherIncome'],
 'other_nonop': ['OtherNonoperatingIncomeExpense', 'NonoperatingIncomeExpense'],
 'preferred_dividends': ['PreferredStockDividendsIncomeStatementImpact', 'DividendsPreferredStock', 'PreferredStockDividendsAndOtherAdjustments'],
 'preferred_dividends_paid': ['PaymentsOfDividendsPreferredStockAndPreferenceStock', 'DividendsPreferredStockCash'],
 'net_income_common': ['NetIncomeLossAvailableToCommonStockholdersBasic'],
 'interest_paid': ['InterestPaidNet', 'InterestPaid'],
 'income_tax_paid': ['IncomeTaxesPaidNet', 'IncomeTaxesPaid'],
 'effective_tax_rate': ['EffectiveIncomeTaxRateContinuingOperations'],
}
B = {  # balance-sheet instants
 'cash': ['CashAndCashEquivalentsAtCarryingValue', 'CashAndCashEquivalents', 'CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents'],
 'st_investments': ['ShortTermInvestments', 'MarketableSecuritiesCurrent', 'AvailableForSaleSecuritiesDebtSecuritiesCurrent'],
 'debt_total': ['LongTermDebt', 'DebtLongtermAndShorttermCombinedAmount', 'LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities'],
 'debt_noncurrent': ['LongTermDebtNoncurrent', 'LongTermDebtAndCapitalLeaseObligations'],
 'debt_current': ['LongTermDebtCurrent', 'DebtCurrent', 'LongTermDebtAndCapitalLeaseObligationsCurrent'],
 'st_borrowings': ['ShortTermBorrowings', 'CommercialPaper'],
 'equity': ['StockholdersEquity', 'EquityAttributableToOwnersOfParent'],
}
ANNUAL_FORMS = ('10-K', '10-K/A', '20-F', '20-F/A', '40-F', '10-KT')
Q_FORMS = ('10-Q', '10-Q/A')

def _days(e): return (dt.date.fromisoformat(e['end']) - dt.date.fromisoformat(e['start'])).days if e.get('start') else 0

def _series(cf, names):
    """(concept, unit, entries) for the concept with the newest end date."""
    best = None
    for tax in ('us-gaap', 'ifrs-full', 'dei'):
        for n in names:
            c = cf.get('facts', {}).get(tax, {}).get(n)
            if not c: continue
            for unit, es in c['units'].items():
                es = [e for e in es if e.get('form') in ANNUAL_FORMS + Q_FORMS]
                if not es: continue
                newest = max(e['end'] for e in es)
                if best is None or newest > best[3]: best = (f'{tax}:{n}', unit, es, newest)
    return best and best[:3]

def _dedupe(es):  # one value per (start,end): latest filing wins
    d = {}
    for e in sorted(es, key=lambda e: e['filed']): d[(e.get('start'), e['end'])] = e
    return list(d.values())

def flows(cf, names):
    s = _series(cf, names)
    if not s: return None
    concept, unit, es = s; es = _dedupe(es)
    fy = sorted([e for e in es if 330 <= _days(e) <= 400 and e['form'] in ANNUAL_FORMS], key=lambda e: e['end'])
    if STALE_BEFORE and (not fy or fy[-1]['end'] < STALE_BEFORE): return None  # tag no longer used: say nothing rather than old data
    out = dict(concept=concept, unit=unit, fy=fy[-3:], ytd=None, ytd_prior=None, q=None)
    qs = sorted([e for e in es if e['form'] in Q_FORMS and 80 <= _days(e) <= 100], key=lambda e: e['end'])
    if qs: out['q'] = qs[-1]
    if fy:
        last_fy_end = dt.date.fromisoformat(fy[-1]['end'])
        ytds = [e for e in es if e['form'] in Q_FORMS and e.get('start') and
                abs((dt.date.fromisoformat(e['start']) - last_fy_end).days - 1) <= 7 and _days(e) < 330]  # tol-ok: period one fiscal period's dates on a 52/53-week calendar
        if ytds:
            y = max(ytds, key=lambda e: e['end']); out['ytd'] = y
            ye = dt.date.fromisoformat(y['end']); ys = dt.date.fromisoformat(y['start'])
            pri = [e for e in es if e.get('start') and abs((ye - dt.date.fromisoformat(e['end'])).days - 365) <= 10  # tol-ok: period one fiscal period's dates on a 52/53-week calendar
                   and abs((ys - dt.date.fromisoformat(e['start'])).days - 365) <= 10]  # tol-ok: period one fiscal period's dates on a 52/53-week calendar
            if pri: out['ytd_prior'] = max(pri, key=lambda e: e['filed'])
    return out

def instant(cf, names, at):
    """Value at the latest balance-sheet date `at` only (never mixes dates); first concept tagged at that date wins."""
    for tax in ('us-gaap', 'ifrs-full'):
        for n in names:
            c = cf.get('facts', {}).get(tax, {}).get(n)
            if not c: continue
            for unit, es in c['units'].items():
                es = [e for e in es if not e.get('start') and e['end'] == at and e.get('form') in ANNUAL_FORMS + Q_FORMS]
                if es: return dict(concept=f'{tax}:{n}', unit=unit, e=max(es, key=lambda e: e['filed']))
    return None

_DEBT = re.compile(r'(Debt|NotesPayable|Borrowing|LineOfCredit|ConvertibleNotes|SeniorNotes|LoansPayable|TermLoan|FinanceLeaseLiabilit)', re.I)
_NOT_DEBT = re.compile(r'(Securities|Investment|Receivable|Asset|Available|HeldToMaturity|Repayments|Proceeds|Issuance|Amortization|'
                       r'Extinguishment|Unamortized|Covenant|Percentage|Rate|Maturity|Maximum|Remaining|Capacity)', re.I)
def no_debt_evidence(cf, at):
    """Debt = 0 only on evidence: no debt-like us-gaap/ifrs concept carries a nonzero value at the balance date `at`, and
    interest expense in the latest fiscal year is under $1M. Returns the derivation text, or None (then debt stays missing)."""
    n = 0
    for tax in ('us-gaap', 'ifrs-full'):
        for name, c in cf.get('facts', {}).get(tax, {}).items():
            if not _DEBT.search(name) or _NOT_DEBT.search(name): continue
            n += 1
            for es in c['units'].values():
                if any(not e.get('start') and e['end'] == at and e.get('val') for e in es): return None
    ie = flows(cf, ['InterestExpense', 'InterestExpenseDebt', 'InterestExpenseNonoperating'])
    last = (ie or {}).get('fy') or []
    if last and abs(last[-1]['val']) >= 1e6: return None
    return (f'0: no debt concept with a value at {at} ({n} debt-like XBRL concepts scanned) and latest-FY interest expense '
            f"{'%.1fM' % (last[-1]['val'] / 1e6) if last else 'not tagged'}; debt-free on the filed balance sheet")

def balance_date(cf):
    ends = []
    for tax in ('us-gaap', 'ifrs-full'):
        for n in ('StockholdersEquity', 'EquityAttributableToOwnersOfParent', 'Assets'):
            for es in cf.get('facts', {}).get(tax, {}).get(n, {}).get('units', {}).values():
                ends += [e['end'] for e in es if not e.get('start') and e.get('form') in ANNUAL_FORMS + Q_FORMS]
    return max(ends) if ends else None

def shares_out(cf):
    c = cf.get('facts', {}).get('dei', {}).get('EntityCommonStockSharesOutstanding')
    if not c: return None
    es = c['units'].get('shares', [])
    if not es: return None
    last = max(es, key=lambda e: (e['filed'], e['end']))
    same = [e for e in es if e['accn'] == last['accn'] and e['end'] == last['end']]  # several share classes: sum them
    return dict(value=sum(e['val'] for e in same), e=last, classes=len(same))

def awards(cf):
    """Unvested staff awards in shares, as the latest filed period counts them: diluted less basic weighted shares, without converted debt and
    preferred stock (their claims are in net debt and claims). None when the tags give no count; typed in thousands (Nova): None too."""
    g = cf.get('facts', {}).get('us-gaap', {}); rows = lambda t: [e for e in g.get(t, {}).get('units', {}).get('shares', []) if e.get('start')]
    of = lambda t, p: (lambda es: max(es, key=lambda e: e['filed']) if es else None)([e for e in rows(t) if (e['start'], e['end']) == p])
    D, B = 'WeightedAverageNumberOfDilutedSharesOutstanding', 'WeightedAverageNumberOfSharesOutstandingBasic'
    ps = {(e['start'], e['end']) for e in rows(D)} & {(e['start'], e['end']) for e in rows(B)}
    if not ps: return None
    p = max(ps, key=lambda p: (p[1], p[0])); so = shares_out(cf); b = of(B, p)['val']  # the newest period end, the shortest period on it
    if so and b < so['value'] / 100: return None
    conv = sum((of(t, p) or {}).get('val', 0) for t in ('IncrementalCommonSharesAttributableToConversionOfDebtSecurities', 'IncrementalCommonSharesAttributableToConversionOfPreferredStock'))
    return dict(value=max(of(D, p)['val'] - b - conv, 0), e=of(D, p))

def asof_facts(cf, asof):
    """companyfacts as they stood on date asof: only entries filed on or before it (multiple_remark's peer FCF margin at a struck close)."""
    out = dict(cf, facts={})
    for tax, d in (cf.get('facts') or {}).items():
        out['facts'][tax] = {n: dict(c, units={u: [e for e in es if e.get('filed', '9999') <= asof] for u, es in c['units'].items()}) for n, c in d.items()}
    return out

def build(sym, asof=None):
    sym, cik = cik_of(sym)
    cf = companyfacts(cik)
    if asof: cf = asof_facts(cf, asof)
    api = f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json'
    F = []; ids = {}
    def add(key, label, value, unit, e=None, basis='reported', derivation='', period=''):
        fid = f'F{len(F)+1}'
        row = dict(id=fid, key=key, label=label, value=value, unit=unit, basis=basis, period=period)
        if e: row.update(start=e.get('start'), end=e['end'], form=e['form'], filed=e['filed'], accn=e['accn'],
                         url=folder(cik, e['accn']), api=api)
        if derivation: row['derivation'] = derivation
        F.append(row); ids[key] = row; return row
    for k, names in C.items():
        f = flows(cf, names)
        if not f: continue
        for e in f['fy']:
            add(f'{k}_fy{e["end"][:4]}', f'{k} FY ending {e["end"]} ({f["concept"]})', e['val'], f['unit'], e, period='FY')
        if f['ytd'] and f['ytd_prior'] and f['fy']:
            y, p, last = f['ytd'], f['ytd_prior'], f['fy'][-1]
            add(f'{k}_ytd', f'{k} YTD {y["start"]} to {y["end"]}', y['val'], f['unit'], y, period='YTD')
            add(f'{k}_ytd_prior', f'{k} prior-year YTD {p["start"]} to {p["end"]}', p['val'], f['unit'], p, period='YTD')
            if k != 'eps_diluted' and k != 'diluted_shares_wavg':
                ttm = last['val'] + y['val'] - p['val']
                add(f'{k}_ttm', f'{k} TTM to {y["end"]}', ttm, f['unit'], basis='derived', period='TTM',
                    derivation=f'FY {last["end"]} {last["val"]/1e6:,.1f}M + YTD to {y["end"]} {y["val"]/1e6:,.1f}M - prior-year YTD {p["val"]/1e6:,.1f}M')
        elif f['fy'] and k not in ('eps_diluted', 'diluted_shares_wavg'):
            last = f['fy'][-1]
            if not f['q'] or f['q']['end'] <= last['end']:
                add(f'{k}_ttm', f'{k} TTM to {last["end"]} (latest filing is the annual report)', last['val'], f['unit'],
                    basis='derived', period='TTM', derivation=f'= FY ending {last["end"]}')
        if f['q'] and (not f['fy'] or f['q']['end'] > f['fy'][-1]['end']):
            add(f'{k}_q', f'{k} quarter {f["q"]["start"]} to {f["q"]["end"]}', f['q']['val'], f['unit'], f['q'], period='Q')
    # TTM diluted EPS from quarters is not additive across share counts; use net income TTM / latest diluted wavg as a check only
    at = balance_date(cf)
    for k, names in B.items():
        i = at and instant(cf, names, at)
        if i: add(k, f'{k} at {i["e"]["end"]} ({i["concept"]})', i['e']['val'], i['unit'], i['e'], period='instant')
    so = shares_out(cf)
    if so and at and abs((dt.date.fromisoformat(so['e']['end']) - dt.date.fromisoformat(at)).days) > 150: so = None  # stale cover tag
    if not so and 'diluted_shares_wavg_q' in ids:
        q = ids['diluted_shares_wavg_q']
        add('shares_outstanding', 'shares: latest quarter diluted weighted average (cover-page count not in standard tags)',
            q['value'], 'shares', basis='derived', derivation=f"= {q['id']}")
    if so: add('shares_outstanding', f'shares outstanding (cover page, {so["classes"]} class(es)) as of {so["e"]["end"]}',
               so['value'], 'shares', so['e'], period='instant')
    # derived: debt, net debt, EBITDA, FCF
    debt = None
    if 'debt_total' in ids: debt = (ids['debt_total']['value'], f"{ids['debt_total']['id']}")
    elif 'debt_noncurrent' in ids:
        v = ids['debt_noncurrent']['value'] + (ids['debt_current']['value'] if 'debt_current' in ids else 0)
        debt = (v, ids['debt_noncurrent']['id'] + ('+' + ids['debt_current']['id'] if 'debt_current' in ids else ''))
    if not debt and at:  # 2026-11-04: debt-free filers (CEVA, AMBA) had no EV, so agents hand-built EV and failed the gate
        z = no_debt_evidence(cf, at)
        if z: debt = (0.0, z)
    if not debt:
        add('debt', f'total debt: not in standard XBRL tags at {at} (company-specific tags); read the balance sheet and debt note',
            None, 'USD', basis='missing')
    if debt:
        v, how = debt
        if 'st_borrowings' in ids: v += ids['st_borrowings']['value']; how += '+' + ids['st_borrowings']['id']
        add('debt', 'total debt (XBRL tags; excludes leases unless tagged in; check the balance sheet)', v, 'USD',
            basis='derived', derivation=how)
        cash = (ids['cash']['value'] if 'cash' in ids else 0) + (ids['st_investments']['value'] if 'st_investments' in ids else 0)
        add('net_debt', 'net debt = debt - cash - short-term investments', v - cash, 'USD', basis='derived',
            derivation=f"{ids['debt']['id']} - {ids.get('cash', {}).get('id', '0')} - {ids.get('st_investments', {}).get('id', '0')}")
    if 'operating_income_ttm' in ids and 'd_and_a_ttm' in ids:
        add('ebitda_ttm', 'EBITDA TTM (GAAP operating income + D&A; not the company\'s adjusted EBITDA)',
            ids['operating_income_ttm']['value'] + ids['d_and_a_ttm']['value'], 'USD', basis='derived',
            derivation=f"{ids['operating_income_ttm']['id']} + {ids['d_and_a_ttm']['id']}")
    if 'cfo_ttm' in ids and 'capex_ttm' in ids:
        add('fcf_ttm', 'free cash flow TTM = operating cash flow - capex (before SBC adjustment)',
            ids['cfo_ttm']['value'] - ids['capex_ttm']['value'], 'USD', basis='derived',
            derivation=f"{ids['cfo_ttm']['id']} - {ids['capex_ttm']['id']}")
    if 'net_income_ttm' in ids and 'diluted_shares_wavg_q' in ids:
        add('eps_ttm_approx', 'diluted EPS TTM approx = net income TTM / latest quarter diluted shares',
            ids['net_income_ttm']['value'] / ids['diluted_shares_wavg_q']['value'], 'USD/shares', basis='derived',
            derivation=f"{ids['net_income_ttm']['id']} / {ids['diluted_shares_wavg_q']['id']}")
    # non-operating lines and the tax reconciliation (Kilian 2026-11-20): appended last so earlier ids keep their numbers
    for k, names in NONOP.items():
        f = flows(cf, names)
        if not f: continue
        for e in f['fy'][-2:]:
            add(f'{k}_fy{e["end"][:4]}', f'{k} FY ending {e["end"]} ({f["concept"]})', e['val'], f['unit'], e, period='FY')
        if f['ytd']: add(f'{k}_ytd', f'{k} YTD {f["ytd"]["start"]} to {f["ytd"]["end"]}', f['ytd']['val'], f['unit'], f['ytd'], period='YTD9')
        if f['q'] and (not f['fy'] or f['q']['end'] > f['fy'][-1]['end']):
            add(f'{k}_q', f'{k} quarter {f["q"]["start"]} to {f["q"]["end"]}', f['q']['val'], f['unit'], f['q'], period='Q')
    for tax in ('us-gaap', 'ifrs-full'):
        for n in sorted(cf.get('facts', {}).get(tax, {})):
            if not re.match(r'(IncomeTaxReconciliation|EffectiveIncomeTaxRateReconciliation)', n): continue
            f = flows(cf, [n])
            if f and f['fy']:
                e = f['fy'][-1]
                add(f'taxrec_{n}_fy{e["end"][:4]}', f'tax reconciliation FY ending {e["end"]} ({f["concept"]})', e['val'], f['unit'], e, period='FY')
    sub = submissions(cik)
    r = sub['filings']['recent']; fl = []
    for i in range(len(r['form'])):
        fm = r['form'][i]
        if fm in ('10-K', '10-Q', '20-F', '40-F', '6-K', 'DEF 14A') or (fm == '8-K' and '2.02' in (r.get('items', [''] * 999)[i] or '')):
            fl.append(dict(form=fm, filed=r['filingDate'][i], period=r['reportDate'][i], items=(r.get('items') or [''] * 999)[i],
                           url=folder(cik, r['accessionNumber'][i]) + r['primaryDocument'][i]))
        if len(fl) >= 10: break
    cur = {u for f in F for u in [f['unit']] if u not in ('shares', 'pure')}
    # no revenue tag (CEVA): fall back to a plain currency code; set order is random, so 'USD/shares' used to win at times
    rc = next((f['unit'] for f in F if f['key'].startswith('revenue')), next((u for u in sorted(cur) if re.fullmatch(r'[A-Z]{3}', u)), next(iter(cur), None)))
    return dict(symbol=sym, cik=cik, name=sub.get('name'), fiscal_year_end=sub.get('fiscalYearEnd'), units=sorted(cur), currency=rc,
                built=dt.datetime.utcnow().strftime('%Y-%m-%dT%H:%MZ'), source_api=api, facts=F, filings=fl)

def fmt(v, unit):
    if v is None: return 'n/a'
    if unit == 'pure': return f'{v:.4f}'
    if unit in ('USD/shares',) or (isinstance(v, float) and abs(v) < 1000): return f'{v:,.2f}'
    if abs(v) >= 1e6: return f'{v/1e6:,.1f}M'
    return f'{v:,.0f}'

def to_md(p):
    L = [f"# {p['symbol']} fact pack ({p['name']}, CIK {p['cik']}), built {p['built']} from SEC XBRL",
         f"Units: {', '.join(p['units'])} (M = millions). Cite a fact by id in `fact_ids` and add its filing URL to your sources.",
         'Reported = as tagged in the filing; derived = arithmetic shown. Tags can miss items (leases, preferred, segment detail):',
         'check the filing itself before relying on a figure the tags may not capture.', '',
         '| id | figure | value | period end | form, filed | basis |', '|---|---|---|---|---|---|']
    for f in p['facts']:
        if f['period'] in ('YTD',): continue  # in facts.json (behind the TTM arithmetic), left out here to keep the pack short
        L.append(f"| {f['id']} | {f['label']} | {fmt(f['value'], f['unit'])} | {f.get('end', '')} | "
                 f"{f.get('form', '')} {f.get('filed', '')} | {f['basis']}{(': ' + f['derivation']) if f.get('derivation') else ''} |")
    L += ['', 'Filings (newest first):'] + [f"- {x['form']} filed {x['filed']} (period {x['period']}{', items ' + x['items'] if x['items'] else ''}): {x['url']}" for x in p['filings']]
    L += ['', 'Filing folders: each fact\'s `url` in facts.json; API source: ' + p['source_api']]
    return '\n'.join(L) + '\n'

PRICE_SOURCE = {}  # sym -> 'yahoo' | 'twelvedata', for callers that label where the price came from
TD_KEY_ENV = 'TWELVEDATA_API_KEY'
_TD_LOCK, _TD_LAST = threading.Lock(), [0.0]

def _td_eod(sym):
    """Twelve Data last daily close (fallback when Yahoo fails, e.g. 429 on the shared egress). Key from env TWELVEDATA_API_KEY, else .secrets/twelvedata_api_key in the project folder.
    Free plan: 8 credits/min shared by every thread, so calls are spaced 8s apart and a rate-limit reply waits 61s once."""
    key = os.environ.get(TD_KEY_ENV)
    kf = os.path.join(HERE, '..', '.secrets', 'twelvedata_api_key')  # project folder, untracked (gitignore allowlist)
    if not key and os.path.exists(kf): key = open(kf).read().strip()
    if not key: raise RuntimeError(f'no {TD_KEY_ENV} set and no .secrets/twelvedata_api_key')
    path = f'{CACHE}/td_{sym}.json'
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < 3600: d = json.load(open(path))
    else:
        for attempt in (0, 1):
            with _TD_LOCK:
                time.sleep(max(0, _TD_LAST[0] + 8 - time.time()))
                r = subprocess.run(['curl', '-sS', '--max-time', '20', '-A', WEB_UA, '--get', 'https://api.twelvedata.com/eod',
                                    '--data-urlencode', f'symbol={sym}', '--data-urlencode', f'apikey={key}'], capture_output=True, text=True)
                _TD_LAST[0] = time.time()
            try: d = json.loads(r.stdout)
            except Exception: raise RuntimeError(f'twelvedata {sym}: {(r.stderr or r.stdout).strip()[:120]}')
            if d.get('status') == 'error' and d.get('code') == 429 and attempt == 0: time.sleep(61); continue
            break
        if d.get('status') == 'error' or 'close' not in d: raise RuntimeError(f"twelvedata {sym}: {d.get('code')} {d.get('message', '')[:120]}")
        json.dump(d, open(path, 'w'))
    return float(d['close']), d['datetime'][:10], d.get('currency')

def price(sym):
    try:
        d = _get(f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=5d&interval=1d', f'{CACHE}/px_{sym}.json', 3600)
        m = d['chart']['result'][0]['meta']
        PRICE_SOURCE[sym] = 'yahoo'
        return m['regularMarketPrice'], dt.datetime.utcfromtimestamp(m['regularMarketTime']).date().isoformat(), m.get('currency')
    except Exception as e:
        try: out = _td_eod(sym)
        except Exception as e2: raise RuntimeError(f'{e}; fallback: {e2}')
        PRICE_SOURCE[sym] = 'twelvedata'
        return out

def peer_rows(syms):
    rows = []
    for s in syms:
        try: p = build(s)
        except Exception as e: rows.append(dict(symbol=s.split(':')[0].upper(), error=str(e))); continue
        g = {f['key']: f for f in p['facts']}
        row = dict(symbol=p['symbol'], name=p['name'])
        if p.get('currency') != 'USD':
            row['error'] = f"reports in {p.get('currency')}: convert currency and ADR ratio yourself (facts: python3 secfacts.py show {p['symbol']})"
            rows.append(row); continue
        try: px, pdate, ccy = price(p['symbol'])
        except Exception as e: row['error'] = f'no price: {e}'; rows.append(row); continue
        row.update(price=px, price_date=pdate)
        so = g.get('shares_outstanding'); nd = g.get('net_debt')
        if so: row['mcap'] = px * so['value']
        if so and nd: row['ev'] = row['mcap'] + nd['value']
        for k, lab in (('revenue_ttm', 'rev'), ('ebitda_ttm', 'ebitda'), ('net_income_ttm', 'ni'), ('fcf_ttm', 'fcf')):
            if k in g: row[lab + '_ttm'] = g[k]['value']
        if 'ev' in row and row.get('ebitda_ttm', 0) > 0: row['ev_ebitda_ttm'] = row['ev'] / row['ebitda_ttm']
        if 'ev' in row and row.get('rev_ttm', 0) > 0: row['ev_sales_ttm'] = row['ev'] / row['rev_ttm']
        if 'mcap' in row and row.get('ni_ttm', 0) > 0: row['pe_ttm'] = row['mcap'] / row['ni_ttm']
        if 'mcap' in row and row.get('fcf_ttm', 0) > 0: row['fcf_yield_ttm'] = row['fcf_ttm'] / row['mcap']
        row['inputs'] = {k: dict(id=g[k]['id'], value=g[k]['value'], end=g[k].get('end'), url=g[k].get('url'),
                                 derivation=g[k].get('derivation')) for k in
                         ('shares_outstanding', 'net_debt', 'debt', 'cash', 'revenue_ttm', 'ebitda_ttm', 'net_income_ttm', 'fcf_ttm') if k in g}
        rows.append(row)
    return rows

def peers_md(rows):
    L = ['Filing-based TRAILING multiples (SEC XBRL + Yahoo last close). EBITDA = GAAP operating income + D&A, not adjusted;',
         'P/E = market cap / GAAP net income TTM. Forward multiples still need NTM consensus; build them as price / consensus',
         'and cite the consensus page. Cite these by id, e.g. VZ.ev_ebitda_ttm.', '',
         '| peer | price (date) | mkt cap $B | EV $B | EV/EBITDA ttm | EV/sales ttm | P/E ttm | FCF yield | inputs |',
         '|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        if 'error' in r: L.append(f"| {r['symbol']} | {r['error']} |  |  |  |  |  |  |  |"); continue
        f = lambda k, d=1, m=1: (f'{r[k]*m:,.{d}f}' if k in r else 'n/a')
        L.append(f"| {r['symbol']} | {r['price']:.2f} ({r['price_date']}) | {f('mcap', 1, 1e-9)} | {f('ev', 1, 1e-9)} | {f('ev_ebitda_ttm')}x | "
                 f"{f('ev_sales_ttm', 2)}x | {f('pe_ttm')}x | {f('fcf_yield_ttm', 1, 100)}% | "
                 + ', '.join(f"{k.replace('_outstanding', '').replace('_ttm', '')} {v['id']}" for k, v in r['inputs'].items()) + ' |')
    return '\n'.join(L) + '\n'

STOP = {'the', 'and', 'for', 'from', 'with', 'per', 'of', 'in', 'on', 'to', 'a', 'an', 'q1', 'q2', 'q3', 'q4', 'fy', 'quarter', 'year',
        'annual', 'total', 'line', 'lines', 'figure', 'figures', 'amount', 'value', 'filing', 'filings', '10-q', '10-k',
        # document words: they say where the text is, not what figure it is ("8-K Item 2.02 Ex 99.1" matched ExtraordinaryItems, AVGO 12-10)
        'item', 'exhibit', 'press', 'release', 'text', 'document', 'section', 'page'}


def _terms(words):
    out = []
    for w in re.split(r'[^A-Za-z]+', ' '.join(words).lower()):
        if len(w) < 3 or w in STOP: continue
        w = w[:-1] if len(w) > 4 and w.endswith('s') else w
        if w not in STOP: out.append(w)
    return out


def _hay(name, label):
    """Concept name (CamelCase split) + label -> lower-case word list."""
    return [t for t in re.split(r'[^a-z]+', (re.sub(r'(?<!^)(?=[A-Z])', ' ', name) + ' ' + (label or '')).lower()) if t]


def _match(terms, hay):
    """Every term starts a word of the concept (whole-word prefix: 'tax' hits Taxes, not Pretax; 'item' never hits ExtraordinaryItems
    by substring)."""
    return all(any(t.startswith(x) for t in hay) for x in terms)


def lookup(sym, words, period=None, limit=40):
    """Tagged concepts whose name or label holds every word -> [dict(concept, label, unit, rows=[entries])]."""
    sym, cik = cik_of(sym); cf = companyfacts(cik); terms = _terms(words)
    if not terms: return sym, cik, terms, []
    hits = []
    for tax, d in (cf.get('facts') or {}).items():
        for n, c in d.items():
            if not _match(terms, _hay(n, c.get('label'))): continue
            for unit, es in (c.get('units') or {}).items():
                es = [e for e in es if e.get('form') in ANNUAL_FORMS + Q_FORMS and (not period or e['end'] == period)]
                if not es: continue
                es = _dedupe(es); newest = max(e['end'] for e in es)
                if newest < STALE_BEFORE: continue
                fy = sorted([e for e in es if not e.get('start') or 330 <= _days(e) <= 400], key=lambda e: e['end'])[-2:]
                q = sorted([e for e in es if e.get('start') and 80 <= _days(e) <= 100], key=lambda e: e['end'])[-4:]
                ytd = sorted([e for e in es if e.get('start') and 100 < _days(e) < 330], key=lambda e: e['end'])[-1:]
                rows = [dict(e, url=folder(cik, e['accn']), kind=('instant' if not e.get('start') else 'FY' if _days(e) >= 330 else 'Q' if _days(e) <= 100 else 'YTD')) for e in fy + ytd + q]
                hits.append(dict(concept=f'{tax}:{n}', label=c.get('label'), unit=unit, newest=newest, rows=rows))
    hits.sort(key=lambda h: h['newest'], reverse=True)
    return sym, cik, terms, hits[:limit]


def lookup_md(sym, cik, terms, hits):
    L = [f"# {sym} (CIK {cik}) XBRL lookup: {' + '.join(terms)}: {len(hits)} tagged concept(s)",
         'Cite: concept, period, value, form/filed and the filing folder URL (and the API URL '
         f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json).', '']
    for h in hits:
        L.append(f"## {h['concept']} ({h['label']}), {h['unit']}")
        for e in h['rows']:
            L.append(f"- {e['kind']} {e.get('start') or ''}..{e['end']}: {fmt(e['val'], h['unit'])} ({e['form']} filed {e['filed']}, {e['url']})")
    return '\n'.join(L)


FETCH_LOG = os.path.join(HERE, 'data', 'sec_text_fetches.jsonl')


def filing_key(url):
    """sec.gov filing document URL -> 'CIK/ACCN' (accession digits only), or None."""
    m = re.search(r'Archives/edgar/data/0*(\d+)/(\d{10}-?\d{2}-?\d{6})', url or '')
    return f"{m.group(1)}/{m.group(2).replace('-', '')}" if m else None


def untagged(sym, url, item, why='', update=''):
    key = filing_key(url)
    if not key: raise SystemExit(f'not a filing document URL (www.sec.gov/Archives/edgar/data/CIK/ACCESSION/...): {url}')
    if not _terms([item]):
        raise SystemExit(f'REFUSED (sec-tagged-fetch): --item "{item}" names no figure (only document words such as item, exhibit, press '
                         'release, or numbers). Name the figure(s) you will read, e.g. --item "AI semiconductor revenue, Q1 guide".')
    s, cik, terms, hits = lookup(sym, [item])
    if hits and not (why or '').strip():
        print(lookup_md(s, cik, terms, hits[:10]))
        raise SystemExit(f'REFUSED (sec-tagged-fetch): "{item}" has {len(hits)} tagged concept(s) above. Use them (cite the concept, period '
                         'and filing). If none of them is the figure you need, re-run with --why "<why the tagged figures are not it>": '
                         'that is a bypass, logged and listed to Kilian at the update\'s finish.')
    row = dict(utc=dt.datetime.utcnow().strftime('%Y-%m-%dT%H:%MZ'), symbol=s, update=update or None, url=url, filing=key, item=item,
               terms=terms, tagged=[h['concept'] for h in hits[:10]], why=why or None, bypass=bool(hits))
    append_jsonl(FETCH_LOG, row)
    if hits:
        sys.path.insert(0, HERE); import guards
        guards.log('sec-tagged-fetch', why, symbol=s, update=update or None, url=url, item=item, tagged=row['tagged'][:5])
    print(f"{s}: filing {key} registered for text: {item}" + (f" (BYPASS, {len(hits)} tagged concept(s); logged for Kilian)" if hits else ' (no tagged concept)'))



def recheck_bypass(rows):
    """guards.clear route for "sec-tagged-fetch": each logged bypass row passes again when the current matcher finds no tagged concept
    for the figures fetched: the row's own --item when it names a figure, else every figure-naming registration of the same filing
    (data/sec_text_fetches.jsonl, symbol and filing equal). Exits REFUSED on any tagged hit or a row with no figure named anywhere."""
    import shared_log
    reg = shared_log.rows(FETCH_LOG)  # base file + shards; a line that does not parse is skipped, not fatal
    how = []
    for r in rows:
        key = filing_key(r.get('url'))
        items = [r.get('item') or ''] if _terms([r.get('item') or '']) else sorted({
            g['item'] for g in reg if g.get('symbol') == r.get('symbol') and g.get('filing') == key and not g.get('bypass') and _terms([g.get('item') or ''])})
        if not items: raise SystemExit(f'REFUSED (bypass-clear): {r.get("symbol")} {key}: item "{r.get("item")}" names no figure and no '
                                       'figure-naming registration of that filing exists; register the figures with secfacts.py untagged')
        for it in items:
            s, cik, terms, hits = lookup(r['symbol'], [it])
            if hits: raise SystemExit(f'REFUSED (bypass-clear): "{it}" ({key}) still has {len(hits)} tagged concept(s): '
                                      + ', '.join(h['concept'] for h in hits[:5]))
            how.append(f'"{it}" ({key}): terms {"+".join(terms)}, 0 tagged')
    return dict(how='; '.join(how))

if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == 'pack':
        import cli_words; cli_words.only('pack D SYM')
        date, sym = a[1], a[2]
        p = build(sym); rd = os.path.join(HERE, 'runs', date, p['symbol']); os.makedirs(rd, exist_ok=True)
        json.dump(p, open(f'{rd}/facts.json', 'w'), indent=1); open(f'{rd}/facts.md', 'w').write(to_md(p))
        print(p['symbol'], len(p['facts']), 'facts ->', f'{rd}/facts.md')
    elif a[0] == 'show':
        print(to_md(build(a[1])))
    elif a[0] == 'lookup':
        per = None
        if '--period' in a: i = a.index('--period'); per = a[i + 1]; del a[i:i + 2]
        r = lookup(a[1], a[2:], per)
        print(lookup_md(*r)); sys.exit(0 if r[3] else 3)
    elif a[0] == 'untagged':
        def opt(k):
            if k in a: i = a.index(k); v = a[i + 1]; del a[i:i + 2]; return v
        it, wy, up = opt('--item'), opt('--why'), opt('--update')
        if not it: raise SystemExit('untagged needs --item "<what figure or text you need>"')
        untagged(a[1], a[2], it, wy or '', up or '')
    elif a[0] == 'peers':
        rows = peer_rows(a[1:])
        if '--json' in a: print(json.dumps(rows, indent=1))
        else: print(peers_md(rows))
    else: print(__doc__); sys.exit(1)
