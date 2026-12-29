"""Tests for edgar_filings.py (RULES 42), offline: every route is fed canned SEC answers through the get() hook.
Run: python3 valuation/test_edgar_filings.py"""
import json, os, sys, tempfile
os.environ['EDGAR_LOG'] = os.path.join(tempfile.mkdtemp(), 'edgar.jsonl')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import edgar_filings as E

CIK = 1045810
SUB = {'name': 'NVIDIA CORP', 'tickers': ['NVDA'], 'filings': {'files': [], 'recent': {
    'accessionNumber': ['0001045810-26-000095', '0001045810-26-000090', '0001045810-26-000082', '0001045810-25-000001'],
    'filingDate': ['2026-12-04', '2026-11-23', '2026-11-12', '2025-01-02'],
    'form': ['NT 10-Q', '8-K', '8-K', '8-K'], 'items': ['', '5.02,9.01', '5.02,9.01', '4.02']}}}
EFTS = {'_shards': {'failed': 0}, 'hits': {'total': {'value': 2}, 'hits': [
    {'_id': '0001045810-26-000090:a.htm', '_source': {'adsh': '0001045810-26-000090', 'form': '8-K', 'file_date': '2026-11-23', 'items': ['5.02', '9.01']}},
    {'_id': '0001045810-26-000082:b.htm', '_source': {'adsh': '0001045810-26-000082', 'form': '8-K', 'file_date': '2026-11-12', 'items': ['5.02', '9.01']}}]}}
ATOM = '<feed>' + ''.join(f'<entry><accession-number>{a}</accession-number><filing-date>{d}</filing-date><filing-type>8-K</filing-type>'
                          f'<items-desc>items 5.02 and 9.01</items-desc><filing-href>x</filing-href></entry>'
                          for a, d in (('0001045810-26-000090', '2026-11-23'), ('0001045810-26-000082', '2026-11-12'))) + '</feed>'


def sec(extra=None, down=()):
    """A fake SEC: URL substring -> (status, body); any route named in down answers 403."""
    table = {'data.sec.gov/submissions/CIK0001045810.json': (200, json.dumps(SUB)), 'efts.sec.gov': (200, json.dumps(EFTS)),
             'browse-edgar': (200, ATOM), 'archive.org/wayback/available': (200, json.dumps({'archived_snapshots': {}})),
             }
    table.update(extra or {})
    def get(url, timeout=40):
        for k, v in table.items():
            if k in url and not any(d in url for d in down): return v
        return (403, '')
    return get


def main():
    n = 0
    o = E.check(str(CIK), '8-K', '2026-11-01', '2026-12-07', item='4.02', get=sec())
    assert o['answer'] == 'NO', o; assert set(o['agreeing']) >= {'submissions', 'efts', 'atom'}, o; n += 1
    assert any(not r['ok'] and 'HTTP 403' in r['error'] for r in o['routes'] if r['route'] == 'daily_index'), o; n += 1
    assert '0001045810-25-000001' not in json.dumps(o['filings']), o; n += 1  # the 2025 Item 4.02 is outside the window
    o = E.check(str(CIK), '8-K', '2026-11-01', '2026-12-07', item='5.02', get=sec())
    assert o['answer'] == 'YES' and [f['date'] for f in o['filings']] == ['2026-11-12', '2026-11-23'], o; n += 1
    assert 'YES' in E.report(o) and 'found by submissions, efts, atom' in E.report(o); n += 1
    o = E.check(str(CIK), 'NT 10-Q', '2026-11-01', '2026-12-07', get=sec())
    assert o['answer'] == 'YES', o; n += 1
    # every route down: FAILED, each error logged, never a NO
    rows = []
    def only_resolve(url, timeout=40):
        rows.append(url)
        return (200, json.dumps(SUB)) if len(rows) == 1 else (403, '')  # the CIK lookup answers, every route after it is refused
    o = E.check(str(CIK), '8-K', '2026-11-01', '2026-12-07', item='4.02', get=only_resolve)
    assert o['answer'] == 'FAILED' and all(not r['ok'] for r in o['routes']), o; n += 1
    assert 'Every route failed' in E.report(o); n += 1
    # a route that answers but covers only part of the window cannot give a NO on its own
    part = {'submissions': lambda c, q, g: dict(filings=[], covered=('2026-11-20', q['asof']), url='u')}
    o = E.check(str(CIK), '8-K', '2026-11-01', '2026-12-07', item='4.02', get=sec(), routes=part)
    assert o['answer'] == 'FAILED', o; n += 1
    # a full-window route that misses a filing another route lists is a printed conflict, answer YES
    miss = dict(E.ROUTE_FN, efts=lambda c, q, g: dict(filings=[], covered=(q['since'], q['until']), url='u'))
    o = E.check(str(CIK), '8-K', '2026-11-01', '2026-12-07', item='5.02', get=sec(), routes=miss)
    assert o['answer'] == 'YES' and o['conflicts'] == ['efts'] and 'CONFLICT' in E.report(o), o; n += 1
    # amendments count, other forms do not
    assert E.form_ok('8-K/A', '8-K') and not E.form_ok('8-K12B', '8-K') and not E.form_ok('10-Q', 'NT 10-Q'); n += 1
    # bad item and missing arguments refuse
    try: E.check(str(CIK), '8-K', '2026-11-01', item='4.2', get=sec()); raise AssertionError('item 4.2 accepted')
    except SystemExit as e: assert 'REFUSED' in str(e); n += 1
    try: E.main(['check', 'NVDA', '--form', '8-K']); raise AssertionError('no --since accepted')
    except SystemExit as e: assert 'REFUSED' in str(e); n += 1
    # the log holds every run and status reads the newest
    assert len(list(E.rows())) >= 6 and E.latest('NVDA', '8-K', '5.02')['answer'] == 'YES'; n += 1
    # daily index route: lists the quarter, reads each day's form.idx, items from the filing header
    idx = {'directory': {'item': [{'name': 'form.20261123.idx'}, {'name': 'form.20261020.idx'}]}}
    form_idx = ('8-K              NVIDIA CORP                                                   1045810     20261123    '
                'edgar/data/1045810/0001045810-26-000090.txt\n')
    hdr = 'ITEM INFORMATION:\t\tNon-Reliance on Previously Issued Financial Statements or a Related Audit Report\n'
    g = sec({'daily-index/2026/QTR4/index.json': (200, json.dumps(idx)), 'form.20261123.idx': (200, form_idx),
             'index-headers.html': (200, hdr)})
    o = E.check(str(CIK), '8-K', '2026-11-01', '2026-11-30', item='4.02', get=g, routes={'daily_index': E.r_daily_index})
    assert o['answer'] == 'YES' and o['filings'][0]['acc'] == '0001045810-26-000090', o; n += 1
    print(f'OK {n} checks')


if __name__ == '__main__':
    main()
