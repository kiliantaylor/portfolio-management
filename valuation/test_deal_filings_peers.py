"""deal_filings: every live peer is scanned for a takeover (Kilian 2026-12-21, Lumentum). python3 test_deal_filings_peers.py. No network."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import deal_filings as DF
P = {'P1': ['ZZZ'], 'P2': ['ZZZ', 'YYY']}; D = '2026-12-21'
h = lambda s, f, k, d='2026-12-20', **x: dict(sym=s, form=f, accession=k, filed=d, url='u', role='peer', **x)
T = lambda *r: dict(deals=list(r)); row = lambda s, c, *k, **x: dict({'symbol': s, 'class': c, 'announced': '2026-12-01', 'keys': list(k)}, **x)
keys = lambda *a: [c['key'] for c in DF.candidates(*a)]
hits = [h('P1', 'DEFM14A', 'a1'), h('P1', '8-K', 'a2', deal_language=False), h('P2', '8-K', 'a3', deal_language=True), h('P2', 'SC 13D', 'a4'), h('AAA', 'S-4', 'a5'), h('P1', '6-K', 'a6', deal_language=True)]
assert keys([], hits, {}, P, T(), D) == ['a1', 'a3', 'a6']                                      # a bond 8-K, a 13D and a non-peer are not leads
assert keys([], hits, {}, P, T(row('P1', 'neither', 'a1')), D) == ['a3', 'a6']                 # classed by lead, not by symbol: P1's other lead stays
assert keys([], hits, {}, P, T(row('P1', 'target')), D) == ['a3']                               # already out of the medians
old = DF.candidates([], hits, {}, P, T(), D); assert keys(old, [], {}, P, T(), D) == ['a1', 'a3', 'a6']  # stays every night until classed
b = [h('P2', '425', 'b1'), h('P2', 'S-4/A', 'b2'), h('P2', 'SC TO-T', 'b3'), h('P2', '425', 'b4', d='2026-11-20')]
assert keys([], b, {}, P, T(row('P2', 'buyer')), D) == ['b3', 'b4']                              # the buyer's own deal papers are that deal; an offer for the buyer is a lead
RSS = lambda *t: ('<rss><channel>' + ''.join(f'<item><title>{x}</title><guid>{i}</guid><link>l</link><pubDate>d</pubDate></item>' for i, x in enumerate(t)) + '</channel></rss>').encode()
TW = dict(find=['Tokyo Widgets', 'Tokyo Widgets KK'], title=['Tokyo Widgets', 'Tokyo Wid'])
DF.curl = lambda u, p, max_age=0: RSS('Bidco agrees to acquire Tokyo Widgets for $5bn', 'Tokyo Widgets to be acquired by Bidco', 'Tokyo Widgets takeover talks end', 'Tokyo Widgets acquires Smallco', 'Bidco to buy Japanese chip-tool maker Tokyo Widgets', 'Tokyo Widgets receives an offer', 'Smallco shares fall')
assert [n['key'] for n in DF.headlines('9.T', TW, 7, D)] == ['0', '1', '2', '3', '4', '5']  # every headline naming the company is read; no phrase decides
def boom(*a, **k): raise RuntimeError('HTTP 500')
DF.curl = boom; import json, shutil, tempfile
t = tempfile.mkdtemp(); DF.HERE = t; os.makedirs(t + '/data'); json.dump({}, open(t + '/data/cik_map.json', 'w')); DF.OUT = t + '/o.json'
def fresh(d):  # a new record: writing over a saved one is a hand edit, which shared_json holds back
    shutil.rmtree(DF.OUT + '.d', ignore_errors=True); json.dump(d, open(DF.OUT, 'w'))
DF.SPEC = t + '/s.json'; DF.TARGETS = t + '/t.json'; json.dump(dict(names=dict(ZZZ=[dict(peers=['9.T', '8.T'])])), open(DF.SPEC, 'w')); json.dump(dict(deals=[], news_names={'9.T': TW}), open(DF.TARGETS, 'w'))
DF.names = lambda extra, watch=None: (['9.T', '8.T'], {'9.T': 'peer', '8.T': 'peer'})
m = {x['sym']: x['error'] for x in DF.scan(D, [], 7, True)['misses']}
assert 'headline search failed' in m['9.T'] and 'no search name' in m['8.T'], m                  # a failed or impossible search is a miss, never "nothing found"
# first look: a deal signed long before the name became a peer is found once, then only the nightly window is read
import datetime as dt_; N = {}
def curl2(u, p, max_age=0):
    N[u.split('/')[2]] = u
    return json.dumps(dict(filings=dict(recent=dict(form=['DEFM14A', '10-Q'], filingDate=['2026-06-01', '2026-11-01'], accessionNumber=['k1', 'k2'], primaryDocument=['a', 'b'], items=['', ''])))).encode() if 'submissions' in u else RSS('Bidco to buy Tokyo Widgets')
DF.curl = curl2; json.dump({'USP': {'cik': 5}}, open(t + '/data/cik_map.json', 'w')); DF.names = lambda extra, watch=None: (['9.T', 'USP'], {'9.T': 'peer', 'USP': 'peer'})
json.dump(dict(names=dict(ZZZ=[dict(peers=['9.T', 'USP'])])), open(DF.SPEC, 'w'))
o = DF.scan(D, [], 7, False); assert {c['key'] for c in o['peer_candidates']} == {'k1', '0'} and set(o['first_look']) == {'9.T', 'USP'} and 'when%3A730d' in N['news.google.com'], (o, N)
fresh(dict(o, peer_candidates=[], seen={})); o = DF.scan(D, [], 7, False); assert [c['key'] for c in o['peer_candidates']] == ['0'] and 'when%3A7d' in N['news.google.com'], o
DF.curl = boom; fresh({}); assert DF.scan(D, [], 7, False)['first_look'] == {}      # a failed look is not a look
fresh(dict(peer_candidates=[dict(symbol='9.T', key='n1'), dict(symbol='8.T', key='n2')]))
assert DF.classify('9.T', 'neither', 'read: earnings news', D, 1) == ['n1'] and DF.targets_file()['deals'][-1]['keys'] == ['n1'] and [c['key'] for c in json.load(open(DF.OUT))['peer_candidates']] == ['n2']
try: DF.classify('8.T', 'neither', 'x', D, 2); raise AssertionError('wrong lead count filed')
except SystemExit as e: assert '1 open leads' in str(e)
nw = {'P1': [dict(key='h1', title='t', date='d', url='u')], 'P2': [dict(key='h2', title='t', date='d', url='u')]}
c = DF.candidates([], [], nw, P, T(), D, ['P1']); assert [(x['key'], x.get('note')) for x in c] == [('h1', True), ('h2', None)]   # an SEC filer's headline is a note, an overseas peer's a lead
assert [x['key'] for x in DF.candidates(c, [], {}, P, T(), D, ['P1'])] == ['h2']                 # notes are tonight's only, leads stay
print('test_deal_filings_peers: ok')
