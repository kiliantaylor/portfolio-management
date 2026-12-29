"""Checks for timeliness.py (RULES.md 14). Run: python3 test_timeliness.py"""
import copy, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import timeliness as t

G = '2026-11-17'
CC = {'title': 'ConstructConnect, U.S. put-in-place construction forecast, Spring 2026: Private Office +14.8% 2027',
      'url': 'https://news.constructconnect.com/spring-2026', 'date': '2026-11-17'}
GS = {'title': "Goldman Sachs (reported 2026-11-07/08): US data center construction spending forecast raised to $80B",
      'url': 'https://www.tokenpost.com/news/business/51961', 'date': '2026-11-08'}
fails = 0
def ok(cond, msg):
    global fails
    print(('ok   ' if cond else 'FAIL ') + msg); fails += not cond

# 1. the DY case: access date 2026-11-17 must not hide a Spring 2026 edition
# Kilian 2026-12-21 ("stuff you made up"): age alone never refuses; the Spring edition gets a note, and refuses once actuals
# for its series came out after it or the checker found a newer edition
ok(t.screen(CC, G) is None, 'Spring 2026 edition, age only -> no refusal')
n = t.window_note(CC, G)
ok(bool(n) and '2026-03-01' in n and 'note only' in n, 'Spring 2026 edition read from the title -> note')
CCa = dict(CC, actuals={'series': 'Census private office VIP', 'through': '2026-09', 'released': '2026-11-03'})
f = t.screen(CCa, G)
ok(f and f['result'] == 'stale_forecast' and f['published'] == '2026-03-01', 'Spring 2026 edition overtaken by actuals -> stale')
ok(t.screen(CC, G, agent={'newer_found': 'Fall 2026 edition'})['result'] == 'stale_forecast', 'checker found a newer edition -> stale')
ok(t.screen(CCa, G, agent={'published': '2026-04-08'})['published_from'] == 'gate checker (page)', 'checker page date wins')
# the Applied case: a 27-day-old consensus-kind page (Treasury par curve) with nothing newer found -> note, not a refusal
TR = {'title': 'US Treasury daily par yield curve rates', 'url': 'https://home.treasury.gov/x', 'kind': 'consensus', 'published': '2026-11-24'}
ok(t.screen(TR, '2026-12-21') is None and t.window_note(TR, '2026-12-21'), 'Treasury curve 27 days old -> note only')
for k, w in t.WINDOW_DAYS.items():  # the whole class: no kind's age guide refuses
    old = dict(GS, kind=k, published='2020-01-01')
    ok(t.screen(old, G) is None and t.window_note(old, G), f'{k}: years past its {w}-day guide -> note only')
# 2. kinds
ok(t.kind_of(GS)[0] == 'sell_side', 'Goldman note = sell_side')
ok(t.kind_of({'title': 'Dycom Q2 FY2027 earnings release (8-K Ex.99.1): FY27 outlook', 'url': 'https://www.sec.gov/x'})[0] == 'not_forecast', 'company release not screened')
ok(t.kind_of({'title': 'Nasdaq.com/Zacks DY earnings forecast', 'url': 'https://api.nasdaq.com/api/analyst/DY/earnings-forecast'})[0] == 'consensus', 'aggregator = consensus')
ok(t.kind_of({'title': 'Yahoo Finance chart feed, NVDA last close', 'url': 'https://query1.finance.yahoo.com/x'})[0] == 'not_forecast', 'price feed not screened')
ok(t.kind_of(dict(CC, kind='not_forecast'))[0] == 'not_forecast', 'explicit kind wins')
# 3. fresh sell-side note passes
ok(t.screen(GS, G) is None, 'Goldman 2026-11-07 fresh at 10 days')
# 4. overtaken by actuals even inside the window
fresh = dict(CC, title='X Research construction forecast', published='2026-10-01',
             actuals={'series': 'Census private data center VIP', 'through': '2026-09', 'released': '2026-11-03'})
ok(t.screen(fresh, G)['result'] == 'stale_forecast', 'inside window but actuals released after publication -> stale')
# 5. clearance: newer forecast cited and fresh
srcs = [CC, GS]
c = dict(CCa, timeliness={'newer_forecast': [2]})
ok(t.screen(c, G, srcs) is None, 'newer fresh forecast cited -> cleared')
c2 = dict(CCa, timeliness={'newer_forecast': [1]})
ok(t.screen(c2, G, [dict(CCa), GS]) is not None, 'newer_forecast pointing at a stale/not newer source -> refused')
# 6. clearance: none newer, search shown
nn = {'searched': '2026-11-17', 'queries': ['ConstructConnect fall 2026 forecast', 'Dodge 2027 data center outlook'],
      'checked': ['ConstructConnect Fall 2026 (not out)', 'Dodge Outlook 2027 (Nov 2026: no data center split)']}
NF = {'newer_found': 'Fall 2026 edition'}
ok(t.screen(dict(CC, timeliness={'none_newer': nn}), G) is None, 'none newer with search shown -> cleared (no actuals to reconcile)')
ok(t.screen(dict(CC, timeliness={'none_newer': dict(nn, queries=['one'])}), G, agent=dict(NF, newer_found='')) is None, 'age only: no search needed')
ok(t.screen(dict(CCa, timeliness={'none_newer': dict(nn, queries=['one'])}), G) is not None, 'one query is not a search')
ok(t.screen(dict(CCa, timeliness={'none_newer': dict(nn, searched='2026-11-01')}), G) is not None, 'old search refused')
ov = dict(fresh, timeliness={'none_newer': nn})
ok(t.screen(ov, G) is not None, 'overtaken + none newer needs a reconciliation')
ok(t.screen(dict(ov, timeliness={'none_newer': nn, 'reconciled': 'Sep 2026 SAAR 41.2B is 8% above its 2027 path; set uses 41.2B x 1.10'}), G) is None,
   'overtaken + none newer + numeric reconciliation -> cleared')
ok(t.screen(dict(CC, timeliness={'none_newer': nn}), G, agent={'newer_found': 'Fall 2026 edition'}) is not None, 'checker found a newer edition -> refused')
# 7. undated
und = {'title': 'Some Research market forecast', 'url': 'https://x.example/y'}
ok(t.screen(und, G)['result'] == 'no_pub_date', 'undated forecast refused')
ok(t.screen(dict(und, date='2026-05-01'), G)['result'] == 'no_pub_date', 'undated, opened long ago -> still refused as undated')
# 8. check_set scope: sources used only in a card are screened; consensus only on rows in scope
S = {'sources': [CCa, {'title': 'StockAnalysis DY forecast', 'url': 'https://stockanalysis.com/stocks/dy/forecast/', 'date': '2026-10-09'}],
     'judgment_calls_for_kilian': [{'options': [{'sources': ['https://news.constructconnect.com/spring-2026']}]}],
     'model': {'reconciled_inputs': {'inputs_detail': [{'source_ids': [2]}]}}}
fl = t.check_set(S, S['sources'], G, scope_urls=set())
ok([x['src'] for x in fl] == [1], 'card-only forecast screened; consensus out of scope skipped')
fl = t.check_set(S, S['sources'], G, scope_urls={'https://stockanalysis.com/stocks/dy/forecast/'})
ok([x['src'] for x in fl] == [1], 'consensus on a row in scope, 39 days old: age only -> not refused')
ok(t.window_note(S['sources'][1], G), 'consensus 39 days old -> note')
# 9. gate-fix log is history (Kilian 11-23, CRDO src 57): a source the newest correction moved off is not used; one it moved to is
H = {'sources': [CCa], 'citation_audit': {'corrections': [
    {'item': 'path', 'from': 'x', 'to': 'src 1 (ConstructConnect)'},
    {'item': 'path', 'from': 'src 1 (ConstructConnect, stale)', 'to': 'src 2', 'source': 'src 2'}]}}
ok(t.check_set(H, H['sources'], G) == [], 'source only in superseded corrections not screened')
H['citation_audit']['corrections'].append({'item': 'path', 'from': 'src 2', 'to': 'back to src 1'})
ok([x['src'] for x in t.check_set(H, H['sources'], G)] == [1], 'source the newest correction moves to is screened')
# Kilian 2026-11-30 "change the timeliness check": a newer forecast the set already cites is not a finding
_src = [dict(url='u1', published='2026-06-01', kind='industry_forecast', title='x forecast'), dict(url='u2', published='2026-11-27', kind='industry_forecast', title='x forecast')]
assert t._newer_is_cited(dict(_src[0], timeliness=dict(newer_forecast=[2])), _src, dict(newer_found='newer at u2'), t._d('2026-06-01')), 'named newer_forecast URL'
assert not t._newer_is_cited(_src[0], _src, dict(newer_found='other at u3'), t._d('2026-06-01')), 'a different newer source still flags'
assert not t._newer_is_cited(_src[1], _src, dict(newer_found='Nov 30 edition (same URL)', published='2026-11-30'), t._d('2026-11-27')), 'set on an older edition still flags'
assert t._newer_is_cited(_src[1], _src, dict(newer_found='Nov 30 edition (same URL)', published='2026-11-30'), t._d('2026-11-30')), 'set on the edition the checker saw'
print('ok   newer forecast already cited is not a finding')
print('all passed' if not fails else f'{fails} failed'); sys.exit(1 if fails else 0)
