"""Offline tests: filing pages on www.sec.gov are asked for with $SEC_UA, and a filing that can't be read is reported, never
skipped in silence (2026-12-25: every request was refused and the depreciation comparison ran without construction in progress).
python3 valuation/test_filing_reads.py"""
import contextlib, io, os, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ['SEC_UA'] = 'test contact'
import dep_engine as D, secfacts as S, source_snap as P, xbrl_actuals as X

WWW, DATA = 'https://www.sec.gov/Archives/edgar/data/1/2/a_htm.xml', 'https://data.sec.gov/submissions/CIK0000000001.json'
sent = []
def curl(status):
    def run(cmd, **k):
        sent.append(cmd[cmd.index('-A') + 1]); open(cmd[cmd.index('-o') + 1], 'w').write('{}')
        return types.SimpleNamespace(stdout=status, stderr='')
    return types.SimpleNamespace(run=run)

with tempfile.TemporaryDirectory() as t:
    X.subprocess = S.subprocess = curl('200')
    X._get(WWW, t + '/a'); S._get(WWW, t + '/b'); S._get(DATA, t + '/c')
    assert sent == ['test contact', 'test contact', 'valuation-research script'], sent
    seen = []
    P.urllib.request.urlopen = lambda req, **k: seen.append(req.get_header('User-agent')) or (_ for _ in ()).throw(OSError('stop'))
    P.http_get(WWW); P.http_get('https://example.com/x')
    assert seen == ['test contact', 'valuation-research script'], seen
    X.subprocess = curl('403')
    try: X._get(WWW, t + '/d'); raise SystemExit('a refusal passed as a page')
    except RuntimeError as e: assert '403' in str(e)

fl = [dict(form='10-Q', period='2026-09-30'), dict(form='10-Q', period='2026-06-30')]
def facts(f):
    if f['period'] == '2026-09-30': raise RuntimeError('HTTP 403')
    return [('us-gaap:ConstructionInProgressGross', None, '2026-06-30', (), 5.0, '')]
D._load = lambda n: types.SimpleNamespace(filings=lambda s, n: fl, facts=facts, AT_ONCE=4)
bad, err = [], io.StringIO()
with contextlib.redirect_stderr(err): got = D.cip_history('X', failed=bad)
assert got == {'2026Q2': 5.0} and bad == ['10-Q for 2026-09-30: HTTP 403'] and 'NOT READ' in err.getvalue(), (got, bad)
print('test_filing_reads: ok')
