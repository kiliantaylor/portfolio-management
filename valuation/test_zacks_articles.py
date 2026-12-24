"""Offline tests of zacks_articles.py and of how multiple_remark.py reads its figures (2026-12-23)."""
import json, os, shutil, tempfile
import zacks_articles as za, multiple_remark as mr
T = tempfile.mkdtemp(); za.EST = mr.EST = T; za.OUT = T + '/z'; za.NAMES = T + '/names.json'; za.time.sleep = lambda s: None; os.mkdir(T + '/feeds')
Y = [('2026-12-31', 10.22), ('2027-12-31', 12.06), ('2028-12-31', 13.91)]; D = '2026-12-22'
def snap(s, day, ys=Y): json.dump(dict(retrieved_utc=day + 'T23:00:00Z', records=[dict(date=e, horizon='fiscal year', eps_estimate_average=str(v)) for e, v in ys]), open(f'{T}/{s}.json', 'w'))
def feed(s, day, a, b, y=2026): json.dump(dict(fetched_utc=day + 'T11:00:00Z', lines=[f'yearlyForecast Dec {y}: consensus EPS {a}, high 1', f'yearlyForecast Dec {y + 1}: consensus EPS {b}, high 1', 'quarterlyForecast Dec 2026: consensus EPS 2.19']), open(f'{T}/feeds/{s}_nasdaq_{day}.json', 'w'))
P = lambda day, a, b: f'"datePublished":"{day}T13:00:00.000Z"<p>The consensus earnings estimate of ${a} for the current fiscal year indicates a change of +5%.</p><p>For the next fiscal year, the consensus earnings estimate of ${b} indicates a change.</p>'
SM = ''.join(f'<loc>https://www.metatrader.com/en/news/zacks/{x}</loc>' for x in ('9-booking-holdings-inc-bkng-is-attracting-investor', '5-is-trending-stock-booking-holdings-inc-bkng-a-buy-now', '3-booking-holdings-inc-bkng-is-a-trending-stock',
     '7-snowflake-inc-snow-is-a-trending-stock', '6-bkng-gains-as-market-dips', '11-t-mobile-us-inc-tmus-is-attracting-investor', '10-at-t-inc-t-is-attracting-investor', '12-taiwan-semiconductor-is-attracting-investor'))
seen = []
def site(pages):
    def get(u):
        seen.append(u)
        if 'sitemap' in u: return SM if 'sitemap_en_0' in u else '<loc>x</loc>'
        x = pages[int(u.split('/')[-1].split('-')[0])]; return x if isinstance(x, str) else P(*x)
    return get
OLD = lambda s: [('2026-11-01', '')]
def run(pages, day='2026-12-16', rel=OLD, syms=('BKNG',), fresh=True):
    if fresh:
        shutil.rmtree(za.OUT, ignore_errors=True)
        if os.path.exists(za.NAMES): os.remove(za.NAMES)
    snap('BKNG', day); seen.clear(); return za.fill(list(syms), site(pages), rel)
NEW, SAME, FAR = ('2026-12-20', '10.3', '12.2'), ('2026-12-10', '10.22', '12.06'), ('2026-11-10', '9', '9')
# finding articles: newest first; a one-letter ticker is not mistaken for a word; a cut address is found by company words
ix = za.index(site({})); assert [[a[0] for a in za.of(s, ix)] for s in ('BKNG', 'T', 'TSM', 'SNOW', 'COHR')] == [[9, 5, 3], [10], [12], [7], []]
# equal to our reading for both years: matched, and the newest article is used
snap('SNOW', '2026-12-16'); r = run({9: NEW, 5: SAME, 3: FAR, 7: ('2026-12-07', '2.23', '3')}, syms=('BKNG', 'SNOW', 'COHR')); assert r['filled'] == {'BKNG': '2026-12-20'} and set(r['unmatched']) == {'SNOW', 'COHR'} and not r['failed'], r
o, n = (mr.ntm('BKNG', x, 'eps_estimate_average') for x in ('2026-12-16', D)); assert o[1][:10] == '2026-12-16' and n[1] == '2026-12-20' and n[0] > o[0]
assert mr.consensus_date('BKNG', 'pe', D) == '2026-12-20' and mr.consensus_date('BKNG', 'ps', D) == '2026-12-16' and mr.consensus_date('BKNG', 'pe', '2026-12-18') == '2026-12-16'
r = run({9: NEW}, fresh=False); assert r['filled'] and not any('/news/' in u for u in seen)  # nothing new: no article is opened again
# a leg on a fixed window (pe@2027-01-01): the day being marked decides whether the article counts, not the window's start
mr.close = lambda t, d, exact=True: 100.0; px = lambda day: mr.X('BKNG', day, 'pe@2027-01-01')
assert px('2026-12-22')['denom'] > px('2026-12-18')['denom'] and px('2026-12-22')['snapshot'] == '2026-12-20'
z = za.load(za.OUT + '/BKNG.json'); za.save(za.OUT + '/BKNG.json', dict(z, date='2027-01-20')); assert px('2027-01-22')['denom'] > px('2027-01-19')['denom']
# one cent off in one year: not matched
r = run({9: NEW, 5: ('2026-12-10', '10.22', '12.07'), 3: FAR}); assert '12.07' in r['unmatched']['BKNG'] and za.newer('BKNG', '2026-12-16T23:00:00Z', D) == {}, r
# equal to an earlier saved reading of its own time, though the consensus moved before the stored reading: matched; a reading with another first fiscal year is ignored
feed('BKNG', '2026-12-04', 10.24, 12.07); a = {9: NEW, 5: ('2026-12-05', '10.24', '12.07'), 3: FAR}; assert run(a)['filled'] == {'BKNG': '2026-12-20'} and za.load(za.NAMES)['BKNG']['equals_reading_of'] == '2026-12-04'
feed('BKNG', '2026-12-04', 10.24, 12.07, 2025); assert run(a)['unmatched']; os.remove(T + '/feeds/BKNG_nasdaq_2026-12-04.json')
# results between the article and our reading, on our reading's day, between our reading and the new article, or not datable: not used
A = {9: NEW, 5: SAME, 3: FAR}
assert 'last results' in run(A, rel=lambda s: [('2026-12-12', '')])['unmatched']['BKNG']
for x in ('2026-12-16', '2026-12-18', '2026-12-20'):
    assert 'after our reading' in run(A, rel=lambda s: [(x, ''), ('2026-11-01', '')])['unmatched']['BKNG'] and za.newer('BKNG', '2026-12-16T23:00:00Z', D) == {}
assert run(A, rel=lambda s: [('2026-12-21', ''), ('2026-11-01', '')])['filled'] and '8-K' in run(A, rel=lambda s: [])['unmatched']['BKNG']
# the only equal article is the new one itself, after our reading: no proof
assert run({9: ('2026-12-17', '10.22', '12.06'), 5: FAR, 3: FAR})['unmatched']
# Nasdaq answers: its reading wins; a later outage is checked afresh against that reading, the old proof and stored article do not count
run(A); snap('BKNG', '2026-12-21'); assert mr.ntm('BKNG', D, 'eps_estimate_average')[1][:10] == '2026-12-21' and za.matched('BKNG', '2026-12-21') is None
r = run(A, day='2026-12-12', fresh=False); assert r['filled'] and za.load(za.NAMES)['BKNG']['our_reading'] == '2026-12-12' == za.load(za.OUT + '/BKNG.json')['our_reading']
# a changed page or a dead site: nothing written, reported
assert run({9: '<p>new layout</p>', 5: SAME, 3: FAR})['failed'] and not os.path.exists(za.OUT + '/BKNG.json')
def dead(u): raise OSError('down')
assert set(za.fill(['BKNG', 'SNOW'], dead, OLD)['failed']) == {'BKNG', 'SNOW'}
assert za.parse('"datePublished":"2026-12-22T1"<p>For the current fiscal year, the consensus earnings estimate of $19.72 points to a change.</p><p>For the next fiscal year, the consensus earnings estimate of -$14.85 points to a change.</p>') == ('2026-12-22', [19.72, -14.85])
try: za.parse('"datePublished":"2026-12-22T1"<p>For the next fiscal year, the consensus earnings estimate of $14.85 points to a change.</p>'); raise SystemExit('a page with one year was read')
except ValueError: pass
# a peer whose cash flow figure carries a note, on a day with no exchange rate: both notes are kept, no crash (2026-12-23)
def evfcf(t, D, p, inputs=None, struck=None, fx=None): fx('EURUSD=X'); return dict(x=20.0, note='typed figure is older than the newest filing')
mr.PF.ev_fcf = evfcf; mr.close_day = lambda t, d, exact=True: (1.1, '2026-12-21')
assert mr.X('ZZZ', D, 'evfcf')['note'] == 'typed figure is older than the newest filing; EURUSD=X: no 2026-12-22 rate, rate of 2026-12-21'
print('ok')
