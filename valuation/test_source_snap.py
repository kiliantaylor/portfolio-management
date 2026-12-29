"""RULES 39: every cited source opens and is dated when it is cited. source_snap.snap refuses a page that errors (the 456X
404), one robots.txt disallows (the OECD PDF), one whose text without scripts shows none of its figures (the Treasury
par-yield page), and a forecast source with no date (Singularity); it saves a dated text copy of a good page and points the
checker at it; an SEC filing is dated from the SEC index and registered so the checker's fetch is allowed.
run_digest.gate_prep refuses the round before any checker brief is written while a source is refused.
No network: http_get and the SEC index are stubbed.  python3 test_source_snap.py"""
import shared_log
import inspect, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import source_snap as SS

T = tempfile.mkdtemp(); rd = f'{T}/runs/2026-12-01/ZZZ'; os.makedirs(rd)
SS.SEC_LOG = f'{T}/sec_text_fetches.jsonl'
NAV = '<html><body><nav>' + ' '.join(['Home About Data Services Press Releases Reports'] * 20) + '</nav><script>render()</script></body></html>'
ARTICLE = ('<html><head><meta property="article:published_time" content="2026-11-20T10:00:00Z"></head><body><p>'
           + 'Industry outlook. ' * 20 + 'We forecast the optical transceiver market at $26.4 billion in 2027.</p></body></html>')
UNDATED = '<html><body><p>' + 'Optics supply chain notes. ' * 20 + 'AEC units reach 12.5 million in 2027.</p></body></html>'
PAGES = {
    'https://ex.com/robots.txt': (200, 'text/plain', b'User-agent: *\nDisallow: /content/dam/\n'),
    'https://ex.com/404': (404, 'text/html', b''),
    'https://ex.com/content/dam/faq.pdf': (200, 'application/pdf', b'%PDF-1.4'),
    'https://ex.com/textview': (200, 'text/html', NAV.encode()),
    'https://ex.com/outlook': (200, 'text/html; charset=utf-8', ARTICLE.encode()),
    'https://ex.com/undated': (200, 'text/html', UNDATED.encode()),
    'https://ex.com/botwall': (403, 'text/html', b'blocked'),
    'https://ex.com/paywall': (402, 'text/html', b''),
}
fetched = []
def get(u, timeout=40):
    fetched.append(u); st, ct, b = PAGES.get(u, (404, 'text/html', b'')); return st, ct, b, u
SS._ROBOTS.clear()

r = SS.snap(rd, 'https://ex.com/404', values=['268.0'], get=get)
assert r['status'] == 'refused' and '404' in r['reason'], r                                       # error page refused
r = SS.snap(rd, 'https://ex.com/content/dam/faq.pdf', values=['15%'], get=get)
assert r['status'] == 'refused' and 'robots.txt' in r['reason'], r                                # robots.txt disallow refused
assert 'https://ex.com/content/dam/faq.pdf' not in fetched                                        # and never fetched
r = SS.snap(rd, 'https://ex.com/textview', values=['4.12%'], get=get)
assert r['status'] == 'refused' and 'none of the figures' in r['reason'], r                       # script-only page refused
r = SS.snap(rd, 'https://ex.com/undated', forecast=True, values=['12.5M'], get=get)
assert r['status'] == 'refused' and 'no publication date' in r['reason'], r                       # undated forecast refused
r = SS.snap(rd, 'https://ex.com/undated', forecast=False, values=['12.5M'], get=get)
assert r['status'] == 'ok' and r['published'] is None                                             # undated non-forecast page is fine
r = SS.snap(rd, 'https://ex.com/outlook', forecast=True, values=['$26.4B'], get=get)
assert r['status'] == 'ok' and r['published'] == '2026-11-20' and 'metadata' in r['date_basis'], r
txt = open(r['file']).read(); assert '26.4 billion' in txt and 'PAGE DATE: 2026-11-20' in txt
r = SS.snap(rd, 'https://ex.com/paywall', values=['1.5'], get=get)
assert r['status'] == 'refused' and 'login or payment' in r['reason'], r                         # paywall refused
r = SS.snap(rd, 'https://ex.com/botwall', values=['1.5'], get=get)
assert r['status'] == 'ok' and r['kind'] == 'script_blocked' and 'WebFetch' in SS.brief_line(r)    # anti-bot 403: checker's fetch tool
line = SS.brief_line(SS.load(rd)['https://ex.com/outlook']); assert 'SNAPSHOT' in line and SS.load(rd)['https://ex.com/outlook']['file'] in line

# SEC filing: no fetch (www.sec.gov refuses scripts), dated from the SEC index, registered for the gate
SS.filing_date = lambda u: ('2026-12-01', 'SEC filing index (8-K filed)')
sec = 'https://www.sec.gov/Archives/edgar/data/1807794/000162828026076473/credoq22027ex-991.htm'
r = SS.snap(rd, sec, values=['268.0'], get=get)
assert r['status'] == 'ok' and r['published'] == '2026-12-01' and sec not in fetched, r
reg = [json.loads(l) for l in shared_log.lines(SS.SEC_LOG)]; assert reg[-1]['filing'] == '1807794/000162828026076473' and reg[-1]['purpose'] == 'citation gate'
assert 'registered' in SS.brief_line(r)

# gate(): refused list for the round; a source saved at cite time is reused, not fetched again
groups = {'https://ex.com/outlook': [dict(item='market 2027', value='$26.4B', basis='estimate')],
          'https://ex.com/404': [dict(item='AEC units', value='12.5M', basis='reported')],
          '(no source cited)': [dict(item='x', value='1', basis='reported')]}
n0 = fetched.count('https://ex.com/outlook')
snaps, refused = SS.gate(rd, groups, {'https://ex.com/outlook'}, get=get)
assert len(refused) == 1 and refused[0]['url'] == 'https://ex.com/404' and refused[0]['figures'], refused
assert snaps['https://ex.com/outlook']['status'] == 'ok' and fetched.count('https://ex.com/outlook') == n0

# run_digest.gate_prep refuses (SystemExit) before the first shard brief is written
import run_digest
src = inspect.getsource(run_digest.gate_prep)
assert 'SS.gate(' in src and 'raise SystemExit' in src[src.index('SS.gate('):]
assert src.index('SS.gate(') < src.index("brief_shard_") and src.index('SS.gate(') < src.index('checklist.json')
# 2026-12-03 (AMZN 12-02, a relay page that opened at cite time began answering scripts 404 mid-round)
RELAY = ('<html><head><meta property="article:published_time" content="2026-06-24"></head><body><p>' + 'Commerce media notes. ' * 20
         + 'Commerce media ad spend reaches $83.71 billion in 2026.</p></body></html>')
PAGES['https://ex.com/relay'] = (200, 'text/html', RELAY.encode())
r = SS.snap(rd, 'https://ex.com/relay', forecast=True, values=['$83.71B'], get=get); assert r['status'] == 'ok', r
PAGES['https://ex.com/relay'] = (404, 'text/html', b'')                                          # the page dies mid-round
r = SS.snap(rd, 'https://ex.com/relay', forecast=True, values=['$83.71B'], get=get)
assert r['status'] == 'ok' and r['kind'] == 'html' and os.path.exists(r['file']) and '404' in r['live_check']['result'], r  # saved copy kept
snaps, refused = SS.gate(rd, {'https://ex.com/relay': [dict(item='commerce media 2026', value='$83.71B', basis='estimate')]}, {'https://ex.com/relay'}, get=get)
assert not refused and snaps['https://ex.com/relay']['status'] == 'ok', refused                 # the gate checks the saved copy
# never saved in this round, but archived: the Wayback copy is saved and linked
PAGES['https://ex.com/dead'] = (404, 'text/html', b'')
WB = 'https://web.archive.org/web/20260701000000/https://ex.com/dead'
PAGES['https://archive.org/wayback/available?url=https%3A%2F%2Fex.com%2Fdead'] = (200, 'application/json', json.dumps({'archived_snapshots': {'closest': {'url': WB}}}).encode())
PAGES[WB] = (200, 'text/html', RELAY.encode())
r = SS.snap(rd, 'https://ex.com/dead', forecast=True, values=['$83.71B'], get=get)
assert r['status'] == 'ok' and r['kind'] == 'archived_copy' and r['copy_url'] == WB and r['published'] == '2026-06-24', r
assert 'ARCHIVED COPY' in SS.brief_line(r) and WB in open(r['file']).read()
# an archived copy that does not show the cited figure is no copy: refused
PAGES['https://ex.com/dead2'] = (404, 'text/html', b'')
r = SS.snap(rd, 'https://ex.com/dead2', values=['$99.99B'], get=get)
assert r['status'] == 'refused' and 'no archived copy' in r['reason'], r
# a date the page carries in HTML-escaped structured data (Tiger Brokers news: &quot;pubTime&quot;) is the page's own date
assert SS.page_date('x &quot;pubTime&quot;:&quot;2026-11-16 21:30&quot;,', '') == ('2026-11-16', 'page structured data (pubTime)')
# a $ figure on a page that writes billions (Broadcom calls, 2026-12-23): read in its own unit or its field's, never assumed to be $M
M = 'revenue Q1 FY2027 guide as of 2026-12-09 (GAAP revenue $M)'; G = 'supervisor guidance'
row = lambda v, item=M, origin='supervisor model': dict(value=v, item=item, origin=origin)
for page, cited, on in [
        ('$6.7 billion', row('6700-6700 / 6786'), True), ('$6.8 billion', row('6700'), False), ('67 sites, $67', row('6700'), False), ('$6.7B', row(6700), True),
        ('$1.2 trillion', row('1200000'), True), ('$16.7 billion', row('6700'), False), ('$6.7 billion', row('6700 MW'), False),
        ('$22.683 billion', row('FY26 22,683 actual'), True), ('$6.8 billion', row('6786'), True), ('$7 billion', row('6786'), False),
        ('$20 to $30 billion', row('20000'), True), ('$0.9 billion', row('900'), True), ('$2.0 billion', row('as of 2026-11-19'), False),
        ('10.6 B. Braun', row('10,620'), False), ('revenue rose', row('6700'), False),
        # the unit in the value's own text, or written on the figure
        ('$1.3 billion', 'Big-4 capex $B: 1,316.0', False), ('$1.3 trillion', 'Big-4 capex $B: 1,316.0', True), ('1 billion users', 'Big-4 capex $B: 1,316.0', False),
        ('$0.1 billion', '$99.99B', False), ('$0.1 trillion', '$99.99B', True), ('$100 billion', '$100.0B', True), ('$28.6 billion', '$28,599M', True),
        ('$28.6 trillion', '$28,599M', False), ('$1.2 trillion', '$1,200 billion', True), ('$0.7 trillion', '$650-690B', True), ('$0.65 trillion', '$650-690B', True),
        # the value's own unit wins over the item's; two units in one text say nothing
        ('$1.3 trillion', row('capex $B: 1,316.0'), True), ('$1.3 billion', row('capex $B: 1,316.0'), False), ('$6.7 billion', row('6700', 'revenue $M, capex $B'), False),
        # a page number with its unit on it is judged as dollars, never by its digits; whole zeros are never dropped
        ('$1.3 billion', row('capex $B: 1,300.0'), False), ('$1.3 trillion', row('capex $B: 1,300.0'), True), ('$13 million in 2013', row('capex $B: 1,300.0'), False),
        ('$1.3 billion in 2027', row('capex $B: 1,300.0 (FY2027)'), False), ('$1.3 billion in 2026', row('capex $B: 1,300.0 in 2026'), False),
        ('$6,700 billion', row('6700'), False), ('$6,700 million', row('6700'), True), ('$1,013.4 million', row('1,013'), True), ('$26.4 million', row('$26.4B'), False),
        ('$100 billion', '$99.99B', False), ('268,031 thousand', '$268.0M', True),
        # a bare number: in the table units the page states, else the figure exactly
        ('Revenue 28,599 27,100', row('28,599'), True), ('$ in millions. Revenue 28,599', row('28,599'), True), ('in thousands. Revenue 28,599,123', row('28,599'), True),
        ('in thousands. Revenue 28,599', row('28,599'), False), ('(000s) Revenue 28,599', row('28,599'), False), ('(in billions) Revenue 6.7', row('6700'), True),
        ('In thousands. Revenue 268,031', '$268.0M', True), ('In thousands. Revenue 268,131', '$268.0M', False), ('(millions) Revenue 26,423', row('$26.4B'), True),
        ('December 26', row('$26.4B'), False), ('1,194 sites', row('1,193.6'), False), ('Revenue 128,599', row('28,599'), False), ('grew 6.7 points', row('6700'), False),
        # the field's unit goes to the figures its label introduces, not to a name, a ratio or a count
        ('$4 billion', 'Big-4 capex $B: 410 -> 750.7 / 1,058.4 / 1,316.0', False), ('$4.2 billion', 'Big-4 capex $B: 410 -> 750.7', False),
        ('$1.1 trillion', 'Big-4 capex $B: 410 -> 750.7 / 1,058.4 / 1,316.0', True), ('$750.7 billion', 'Big-4 capex $B: 410 -> 750.7 / 1,058.4', True),
        ('$0.3 billion', 'Big-4 capex $B: 410 -> 750.7; revenue per $ Big-4 capex: 0.3019 -> 0.2923', False),
        ('$0.012 billion', row('28,599 across 12 sites'), False), ('12 sites', row('28,599 across 12 sites'), False), ('$7.1 billion', 'Systems revenue (US$M): 7,123 -> 8,010 (estimate)', True),
        ('$5.5 billion', 'Marvell $M: 5,500', True), ('500 people', 'Marvell 5,500', False), ('5,500 units', 'Marvell 5,500', True), ('41.2%', row('$28,599M. Margin 41.2%'), True),
        # words before the figure do not take its unit away
        ('$1,300 million', 'capex $B: about 1,300', False), ('$1.3 trillion', 'capex $B: about 1,300', True), ('$1.3 trillion', 'capex $B: 410, then about 1,316', True),
        ('$38.7 billion', row('at least $38,700'), True), ('$0.9 billion', 'capex incl. nuclear fuel $M: Q4 FY2026 .. Q4 FY2029 431.00 / 865.13', True),
        ('$1.3 trillion', 'top 5 capex $B: 1,300', True), ('$5 billion', 'top 5 capex $B: 1,300', False), ('$28.6 billion', row('net debt of (28,599) per the 10-K'), True),
        ('$5.2 billion', 'US$5.2B', True), ('$5.2 million', 'US$5.2B', False), ('up to 6,700 people', row('6700 MW'), True),
        ('$6,700 billion', row('6700 includes leases'), False), ('$6.7 billion', row('6700 includes leases'), True), ('28,599 sites, $1 billion', row('28,599 per CFO'), True),
        ('$28.6 billion', row('28,599 per CFO'), True), ('$28,599 billion', row('28,599 per CFO'), False), ('$2.045 billion', 'FCF $M: 2045', True), ('$2,045 billion', 'FCF $M: 2045', False),
        # written out in whole dollars
        ('"USD":[{"val":52853000000}]', '$52,853M', True), ('$52,853,412,000', '$52,853M', True), ('52,853,000', '$52,853M', False), ('{"val":-3871000000}', '-$3,871M (net cash)', True),
        # "per" after an amount: a period or an attribution changes nothing, a price is in whole dollars
        ('$28.6 billion', row('28,599 per Reuters'), True), ('$28,599 billion', row('28,599 per Reuters'), False), ('$0.17 billion a quarter', row('$166M per quarter'), True),
        ('$166 billion', row('$166M per quarter'), False), ('$0.35 billion', '$350M per year', True), ('$350 billion', '$350M per year', False),
        ('a TPU costs $2,500', row('$2,500 per TPU'), True), ('$12.2 a gigabyte', '$12.2/GB', True), ('$12.2 billion', '$12.2/GB', False),
        # percentages, counts, dates
        ('up 26.4%', row('$26.4B'), False), ('margin 41.2 percent', row('$28,599M, 41.2% of sales'), True), ('41.2 sites', row('$28,599M, 41.2% of sales'), False),
        ('66% margin', row('0.66; 66%', 'margin'), True), ('filed 2026-11-19', '2026-11-19', True), ('filed in May', '2026-11-19', False),
        ('shares 4.9 billion', row('4900', 'diluted shares FY2027 guide (GAAP)', G), False), ('4,900 shares', row('4900', 'diluted shares FY2027 guide (GAAP)', G), True),
        # per-unit prices are left out
        ('$2.5 billion', '$2,500 per TPU', False), ('$2.5 billion', row('$2,500 per TPU'), False), ('$2.5 billion', row('$2,500/TPU'), False),
        ('$11.5 billion', row('11,500', 'server cost, $M per GW'), False), ('$2.5 billion', row('$2,500', 'price per TPU'), False),
        # no unit stated: only the digit test; a guide or consensus row on a money line is held in $M
        ('$6.7 billion', '6700', False), ('$6.7 billion', row('6700', 'software revenue'), False),
        ('$2 billion', row('2000-None', 'revenue FY2027 guide as of 2026-12-01 (GAAP)', G), True), ('$2.5 billion', row('2000-None', 'revenue FY2027 guide as of 2026-12-01 (GAAP)', G), False),
        ('$2 billion', row('2000-None'), True), ('$6.7 billion', row('6500-6700 / 6704', 'infrastructure software revenue Q1 FY2025: first guide (2024-12-12) / reported actual', G), True),
        ('$2.1 billion', row(2100, 'consensus EBITDA FY2026 as of 2026-11-19 ()', 'supervisor consensus'), True),
        ('$2.1 billion', row(2100, 'room nights growth FY2026 guide', G), False), ('$20.1 billion', row('20100', 'EPS diluted FY2027 guide as of 2026-12-01 (non-GAAP)', G), False)]:
    assert SS.shows_any(page, [cited]) is on, (page, cited, SS.split_figures(cited))
CASES = [('6700-6800 MW', []), ('8.73x (8.9x)', []), ('FY27 22,683 actual, 2026-11-19', [('22683', 10**6)]), ('$650-690B', [('650', 10**9), ('690', 10**9)]), ('$28,599M', [('28599', 10**6)]),
         ('2000-2100 / 2050', [('2000', 10**6), ('2100', 10**6), ('2050', 10**6)]), ('12.5M', [('12.5', 10**6)]), ('16.5%', [])]
for cited, want in CASES: assert SS.split_figures(row(cited))[0] == want, (cited, SS.split_figures(row(cited)))
r = SS.snap(rd, 'https://ex.com/outlook', forecast=True, values=[row('26400-26400 / 27000')], get=get); assert r['status'] == 'ok', r
r = SS.snap(rd, 'https://ex.com/outlook', forecast=True, values=[row('26500-26500 / 27000')], get=get); assert r['status'] == 'refused', r
# gate() hands the whole row over, so the field's unit arrives with the figure
PAGES['https://ex.com/outlook2'] = PAGES['https://ex.com/outlook3'] = PAGES['https://ex.com/outlook']
for u, item, ok in [('https://ex.com/outlook2', 'market 2027 ($M)', True), ('https://ex.com/outlook3', 'market 2027 ($B)', False)]:
    snaps, refused = SS.gate(rd, {u: [dict(item=item, value='26,400', basis='estimate', origin='supervisor model')]}, get=get)
    assert (snaps[u]['status'] == 'ok') is ok, (item, snaps[u])
print('test_source_snap: ok')
