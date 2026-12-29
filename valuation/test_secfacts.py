"""RULES 18: secfacts.untagged refuses a filing-text fetch when XBRL tags the figure (no reason given) and a non-filing URL;
an untagged figure is registered; a given reason is logged as a bypass for Kilian. No network: lookup is stubbed.
python3 test_secfacts.py"""
import shared_log
import contextlib, io, json, os, sys, tempfile, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import secfacts as S
T = tempfile.mkdtemp(); S.FETCH_LOG = f'{T}/fetches.jsonl'; logged = []
sys.modules['guards'] = types.SimpleNamespace(log=lambda rule, why, **k: logged.append((rule, why)))
HITS = [dict(concept='us-gaap:InterestExpense', label='Interest expense', unit='USD', newest='2026-09-30',
             rows=[dict(kind='Q', start='2026-07-01', end='2026-09-30', val=358e6, form='10-Q', filed='2026-11-01', url='u')])]
tagged = {'v': True}
S.lookup = lambda sym, words, period=None, limit=40: ('ZZZ', 1, ['interest'], HITS if tagged['v'] else [])
URL = 'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000123/q3.htm'


def refused(*a, **k):
    try:
        with contextlib.redirect_stdout(io.StringIO()): S.untagged(*a, **k)
    except SystemExit as e: return str(e)


assert 'not a filing document URL' in refused('ZZZ', 'https://example.com/x', 'interest')
r = refused('ZZZ', URL, 'interest expense'); assert r and 'REFUSED (sec-tagged-fetch)' in r, r          # tagged: refused
assert not os.path.exists(S.FETCH_LOG)
assert refused('ZZZ', URL, 'interest expense', why='tagged value excludes capitalized interest') is None  # reason: logged bypass
row = json.loads(shared_log.lines(S.FETCH_LOG)[-1]); assert row['bypass'] and logged == [('sec-tagged-fetch', 'tagged value excludes capitalized interest')]
tagged['v'] = False
assert refused('ZZZ', URL, 'backlog narrative') is None                                                 # untagged: registered
assert not json.loads(shared_log.lines(S.FETCH_LOG)[-1])['bypass'] and len(logged) == 1
# matcher: whole-word prefix, document words dropped (AVGO 12-10: "8-K Item 2.02 Ex 99.1" hit ExtraordinaryItems / ReconcilingItems)
assert S._terms(['8-K Item 2.02 Ex 99.1']) == [] and S._terms(['Q4 press release: AI semiconductor revenue']) == ['semiconductor', 'revenue']
H1 = S._hay('IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest', 'Income before taxes')
H2 = S._hay('EffectiveIncomeTaxRateReconciliationOtherReconcilingItemsPercent', None)
assert not S._match(['tem'], H1) and not S._match(['rate'], H1) and S._match(['tax'], H1) and S._match(['income', 'tax'], H2)
assert not S._match(['tax'], S._hay('PretaxIncome', None)) and S._match(['interest', 'expense'], S._hay('InterestExpense', 'Interest expense'))
assert not S._match(['semiconductor', 'revenue'], H1 + H2)
r = refused('ZZZ', URL, '8-K Item 2.02 Ex 99.1'); assert r and 'names no figure' in r, r                 # no figure named: refused
# recheck_bypass: own item when it names a figure, else the same filing's figure-naming registrations
n0 = len(shared_log.lines(S.FETCH_LOG))
assert refused('ZZZ', URL, 'AI semiconductor revenue') is None                                          # registration of the same filing
row = dict(symbol='ZZZ', url=URL, item='8-K Item 2.02 Ex 99.1')
assert 'AI semiconductor revenue' in S.recheck_bypass([row])['how']
tagged['v'] = True
try: S.recheck_bypass([row]); assert False, 'tagged figure must refuse'
except SystemExit as e: assert 'still has' in str(e)
tagged['v'] = False
try: S.recheck_bypass([dict(row, url=URL.replace('000104581026000123', '000104581026000999'))]); assert False
except SystemExit as e: assert 'names no figure' in str(e)
print('test_secfacts: ok')
