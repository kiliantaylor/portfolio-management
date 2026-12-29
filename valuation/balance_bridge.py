"""Net debt, line by line, against the company's filing, before any reader is asked (Kilian 2026-12-29: "IDENTIFY WHAT THE ISSUES ARE (THERE ARE
CERTAINLY SEVERAL) AND FIX"). Vistra's build of 12-28 carried net debt of 21,793 for an hour of readings: 2.3B of debt was missing, 622 of it a filed
tag, and the set showed no line of what the figure holds (RULES 19, 68).

A round being built, and a change to balance.net_debt of a live set, needs in reconciled_inputs.balance:
  bridge    [{item, amount, tag | source}]  adds up to net_debt; debt positive, cash negative. tag: the filing's XBRL name; code compares the amount.
            source: a link or src number, for what came after the balance date or has no tag
  left_out  [{item, amount, why, tag | source}]  what the company files as debt, or did after the balance date, and the figure leaves out
Code then lists, from the filing and EDGAR, what neither names: each kind of filed debt that moves the research target (12m) by judgment_check.SMALL_FLAG_PCT
or more, and each 8-K since the balance date about a finished purchase or sale (item 2.01), new debt (2.03), or new shares or preferred (3.02, 3.03).
A bridge says what is counted; whether that is right is for the readers, who see it with the input.

  python3 balance_bridge.py draft U SYM     prints a bridge filled from the filing, the gap to the booked figure, and what is still unnamed
  python3 balance_bridge.py check U SYM
Tests: test_balance_bridge.py"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE)
M = 1e6  # source: the unit of every set, USD millions
# Each kind of debt a balance sheet files, with the names it is filed under; the first that adds up to the most stands for the kind. A total is as good as its parts.
KINDS = {
    'borrowings': [('LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities',), ('LongTermDebtAndCapitalLeaseObligations', 'LongTermDebtAndCapitalLeaseObligationsCurrent'), ('LongTermDebtAndCapitalLeaseObligations', 'DebtCurrent'),
                   ('DebtAndCapitalLeaseObligations',), ('LongTermDebt',), ('LongTermDebtNoncurrent', 'LongTermDebtCurrent'), ('LongTermDebtNoncurrent', 'DebtCurrent'), ('ConvertibleDebtNoncurrent', 'ConvertibleDebtCurrent'), ('ConvertibleNotesPayable',), ('NotesPayable',)],
    'short-term borrowings': [('ShortTermBorrowings',), ('CommercialPaper',), ('OtherShortTermBorrowings',)],
    'other long-term debt': [('OtherLongTermDebt',)],
    'an obligation to buy back a stake or shares': [('DebtInstrumentRepurchaseAmount',), ('ForwardContractIndexedToIssuersEquitySettlementAmount',), ('SharesSubjectToMandatoryRedemptionSettlementTermsAmount',)],
    'finance leases': [('FinanceLeaseLiability',), ('FinanceLeaseLiabilityNoncurrent', 'FinanceLeaseLiabilityCurrent')],
    'preferred stock': [('PreferredStockValue',), ('TemporaryEquityCarryingAmountAttributableToParent',)],
}
ITEMS = {'2.01': 'a purchase or sale closed', '2.03': 'new debt', '3.02': 'shares or preferred sold', '3.03': 'rights of holders changed (new preferred)'}  # source: SEC Form 8-K, item numbers


def _j(p, d=None):
    try: return json.load(open(p))
    except (OSError, ValueError): return d


def filed(cf, tag, at):
    """The newest filed figure of a tag at that date, in the set's unit, or None."""
    for tax in ('us-gaap', 'ifrs-full'):
        E = [e for e in ((cf.get('facts') or {}).get(tax) or {}).get(tag, {}).get('units', {}).get('USD', []) if e.get('end') == at and not e.get('start')]
        if E: return max(E, key=lambda e: str(e.get('filed')))['val'] / M


def kinds(cf, at):
    """{kind: (total, [tags])} as filed at that date."""
    out = {}
    for k, ways in KINDS.items():
        W = [(sum(v), [t for t, x in zip(w, v) if x]) for w in ways if (v := [filed(cf, t, at) or 0 for t in w]) and sum(v)]
        if W: out[k] = max(W, key=lambda x: x[0])
    s, b, n = out.get('short-term borrowings'), out.get('borrowings'), filed(cf, 'LongTermDebtNoncurrent', at)
    if s and b and n is not None and round(b[0] - n) == round(s[0]): del out['short-term borrowings']  # source: the same figure to the unit: it is the current part of the total already
    return out


def events(subs, since, until):
    """The 8-Ks after the balance date that can change what is owed: [(date, items, link)]."""
    r = ((subs or {}).get('filings') or {}).get('recent') or {}; cik = int((subs or {}).get('cik') or 0); out = []
    for form, day, items, acc in zip(r.get('form') or [], r.get('filingDate') or [], r.get('items') or [], r.get('accessionNumber') or []):
        hit = [i for i in str(items).split(',') if i.strip() in ITEMS]
        if form.startswith('8-K') and hit and since < day <= until: out.append((day, hit, f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{acc}-index.htm"))
    return out


def _named(rows, link):
    acc = link.split('/')[-2]; return any(acc in str(r.get('source')).replace('-', '') for r in rows)


def _rows(b, k): return [r for r in b.get(k) or [] if isinstance(r, dict)]


def find(b, cf, subs, until, least):
    """What is wrong with a balance's bridge, as sentences. least: the smallest amount that counts."""
    nd = b.get('net_debt'); at = str(b.get('as_of') or '')[:10]; B, L = _rows(b, 'bridge'), _rows(b, 'left_out'); out = []; all_ = B + L
    if not isinstance(nd, (int, float)): return []
    if not B: return [f'net debt {nd:,.0f} stands without its lines: add reconciled_inputs.balance.bridge [{{item, amount, tag or source}}] adding up to it (python3 {HERE}/balance_bridge.py draft U SYM prints one from the filing)']
    for r in all_:
        if not str(r.get('item') or '').strip() or not isinstance(r.get('amount'), (int, float)) or not (r.get('tag') or r.get('source')): out.append(f'a line needs item, amount, and tag or source: {json.dumps(r)[:160]}'); continue
        if r in L and not str(r.get('why') or '').strip(): out.append(f"{r['item']}: left out without a why")
        if r.get('tag'):
            v = filed(cf, r['tag'], at)
            if v is None: out.append(f"{r['item']}: the filings hold no {r['tag']} at {at}; give a source instead")
            elif round(abs(r['amount'])) != round(v): out.append(f"{r['item']}: {abs(r['amount']):,.0f} in the bridge, {v:,.0f} filed as {r['tag']} at {at}")  # both in whole millions
    if out: return out
    s = sum(r['amount'] for r in B)
    if round(s) != round(nd): out.append(f'the bridge adds up to {s:,.0f}, net debt is {nd:,.0f}: {nd - s:+,.0f} has no line')
    tags = {r.get('tag') for r in all_}
    for k, (v, T) in kinds(cf, at).items():
        named = {t for w in KINDS[k] for t in w} & tags; got = sum(filed(cf, t, at) or 0 for t in named)
        if v < least or got >= v - least: continue
        out.append(f"{k}: {v:,.0f} filed at {at} ({', '.join(T)}), " + (f'only {got:,.0f} of it named' if named else 'in no line') + ': count it, or say under left_out why not')
    for day, hit, link in events(subs, at, until):
        if not _named(all_, link): out.append(f"8-K of {day}, {' and '.join(ITEMS[i.strip()] for i in hit)}, {link}: name it as the source of a line, or under left_out with amount and why (0 when nothing is owed on it)")
    return out


def _facts(s):
    import secfacts as F
    c = next(int(x) for x in F.cik_of(s) if str(x).isdigit()); return F.companyfacts(c), F.submissions(c)


def least(U, s, S):
    """The amount of net debt that moves the target by the line under which a change is noted only."""
    import step_check as C
    nd = S['model']['reconciled_inputs']['balance']['net_debt']; more = abs(nd) or 1.0; f = C.sizer(U, s, S); H = C.held(S, s)
    e = max(abs(f(k, H[k] + more) or 0) for k in ('balance net_debt', 'balance net_debt_horizon') if isinstance(H.get(k), (int, float)))  # the target rests on one of the two, and falls in a straight line with it: any trial amount gives the same answer
    return more * C._pct() / e if e else float('inf')  # a set valued on earnings alone: no debt moves its target


def problems(U, s, S1, S0, building):
    """For step_check: what a round, or a change of net debt, has to clear before a reader is asked."""
    b = ((S1.get('model') or {}).get('reconciled_inputs') or {}).get('balance') or {}; b0 = (((S0 or {}).get('model') or {}).get('reconciled_inputs') or {}).get('balance') or {}
    if not isinstance(b.get('net_debt'), (int, float)) or not (building or b.get('net_debt') != b0.get('net_debt')): return []
    lim = least(U, s, S1)
    if lim == float('inf'): return []
    z, z0, d0 = b.get('net_debt_horizon'), b0.get('net_debt_horizon'), b0.get('net_debt')
    w, w0 = ((((x or {}).get('model') or {}).get('reconciled_inputs') or {}).get('driver_build') or {} for x in (S1, S0)); w, w0 = ((x.get('set') or {}).get('balance.net_debt_horizon') for x in (w, w0))  # a formula may hold it
    same = z == z0 if w is None else w == w0 and not re.search(r'\bnet_debt\b', str(w))
    if isinstance(z, (int, float)) and same and isinstance(d0, (int, float)) and b['net_debt'] != d0:
        return [f"net debt went from {d0:,.0f} to {b['net_debt']:,.0f} and net_debt_horizon still says {z:,.0f}, the figure the target rests on: carry the change over to it"]
    if not b.get('bridge'): return find(b, {}, {}, '', 0)
    try: cf, subs = _facts(s)
    except (Exception, SystemExit) as e: return [f'the filed debt could not be read ({type(e).__name__}: {e}); run it again']
    return find(b, cf, subs, str(S1.get('as_of') or U)[:10], lim)


def draft(U, s, S):
    b = S['model']['reconciled_inputs']['balance']; cf, subs = _facts(s); at = str(b['as_of'])[:10]; K = kinds(cf, at); B = []
    for k, (v, T) in K.items(): B += [dict(item=k, amount=round(filed(cf, t, at), 1), tag=t) for t in T]
    for t in ('CashAndCashEquivalentsAtCarryingValue', 'ShortTermInvestments', 'MarketableSecuritiesCurrent', 'AvailableForSaleSecuritiesDebtSecuritiesCurrent', 'MarketableSecuritiesNoncurrent', 'AvailableForSaleSecuritiesDebtSecuritiesNoncurrent'):
        if (v := filed(cf, t, at)) and not any(abs(x['amount'] + v) < 1 for x in B): B.append(dict(item='cash and investments', amount=-round(v, 1), tag=t))  # source: the same figure under two names
    E = events(subs, at, str(S.get('as_of') or U)[:10]); s_ = sum(x['amount'] for x in B)
    print('"bridge": ' + json.dumps(B, indent=1)); print(f"adds up to {s_:,.0f}; booked {b.get('net_debt'):,.0f}; {b.get('net_debt') - s_:+,.0f} still needs its lines (or a line above belongs in left_out)")
    for d, hit, l in E: print(f"after the balance date: {d} {', '.join(ITEMS[i.strip()] for i in hit)} {l}")


def main(a):
    if len(a) != 3 or a[0] not in ('draft', 'check'): print(__doc__); return 2  # source: the usage text, a command, a round and a symbol
    import step_check as C
    S = _j(os.path.join(C._rd(a[1], a[2].upper()), 'supervisor.json'))
    if a[0] == 'draft': draft(a[1], a[2].upper(), S); return 0
    P = problems(a[1], a[2].upper(), S, None, True); print('\n'.join('- ' + p for p in P) or 'every line of net debt is accounted for'); return 1 if P else 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
