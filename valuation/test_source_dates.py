"""Known source dates (RULES 39, Kilian 2026-12-09: "if you know the date of a transcript or a source just write it. Install some
guardrails to make sure you never hallucinate an incorrect date though"). An undated transcript (AMD Q3 call on Webull) takes
its call date only when the quarter's results release (8-K Item 2.02, edgar_filings.check and its exhibits stubbed) states the
call on that date (no day slack since Kilian 2026-12-21 "GET RID OF THEM"), or the company's release dated that day backs it and the page names the company and quarter; a wrong, future or unbacked date is refused; the gate checker's
date_check wrong (or none) fails the round; a typed-in `published` for a page that states no date is not taken.
No network.  python3 test_source_dates.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import source_dates as SD, source_snap as SS, timeliness as TL

fails = []
def ok(c, msg): print(('ok   ' if c else 'FAIL ') + msg); c or fails.append(msg)

T = tempfile.mkdtemp(); rd = f'{T}/runs/2026-12-09/INTC'; os.makedirs(rd)
SS.SEC_LOG = f'{T}/sec.jsonl'
TRANSCRIPT = ('<html><body><p>' + 'Earnings call transcript. ' * 20 + 'Advanced Micro Devices (AMD) Q3 2026 earnings call. '
              'Lisa Su: we now see the server CPU TAM reaching $220 billion.</p></body></html>')
OTHER_Q = TRANSCRIPT.replace('Q3 2026', 'Q2 2026')
RELEASE = ('<html><head><meta property="article:published_time" content="2026-11-04T20:05:00Z"></head><body><p>' + 'News. ' * 30 +
           'AMD reports third quarter 2026 financial results.</p></body></html>')
PAGES = {'https://wb.com/t': (200, 'text/html', TRANSCRIPT.encode()), 'https://wb.com/q2': (200, 'text/html', OTHER_Q.encode()),
         'https://ir.amd.com/r': (200, 'text/html', RELEASE.encode()), 'https://wb.com/robots.txt': (404, 'text/plain', b''),
         'https://ir.amd.com/robots.txt': (404, 'text/plain', b'')}
def get(u, timeout=40):
    st, ct, b = PAGES.get(u, (404, 'text/html', b'')); return st, ct, b, u
SS._ROBOTS.clear()

def edgar(answer, date='2026-11-04', extra=()):
    def check(sym, form, since, until, item):
        assert form == '8-K' and item == '2.02' and until is None
        hit = answer == 'YES' and since <= date
        return dict(name='ADVANCED MICRO DEVICES INC', answer='YES' if hit else ('NO' if answer != 'FAILED' else 'FAILED'),
                    filings=([dict(acc='0000002488-26-000101', date=date, report_date=date, url='https://www.sec.gov/x')] + list(extra)) if hit else [])
    return check

EX = {'2026-11-04': [('https://www.sec.gov/x/ex991.htm', 'AMD reports third quarter 2026 financial results. Condensed Consolidated Statements of Operations Three Months Ended September 27, 2026 Net revenue $ 9,200 Net income $ 900. '
                      'AMD will host a conference call today at 5:00 p.m. ET to discuss its third quarter 2026 financial results.')]}
SD.release_exhibits = lambda sym, f: EX.get(f['date'], [])
SD.fiscal_year_end = lambda sym: '1226'

def add(url, **known):
    return SS.snap(rd, url, forecast=True, values=('220',), get=get, known=known or None)

# 1 the AMD case: 8-K Item 2.02 filed the call day -> dated, basis event
r = add('https://wb.com/t', date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('YES'))
ok(r['status'] == 'ok' and r['published'] == '2026-11-04' and r['date_basis'].startswith('event: AMD Q3 2026')
   and r['date_verified']['basis'], 'undated transcript takes the call date backed by an 8-K Item 2.02')
ok('KNOWN DATE 2026-11-04' in SS.brief_line(r) and 'date_check' in SS.brief_line(r), 'checker brief asks to confirm the known date')
# 2 a date other than the one the release states is refused (hallucinated date), also one day off (no slack)
r = add('https://wb.com/t', date='2026-11-10', sym='AMD', quarter='Q3 2026', check=edgar('YES'))
ok(r['status'] == 'refused' and 'gives the call as 2026-11-04, not 2026-11-10' in r['reason'], 'a date the release does not state is refused')
r = add('https://wb.com/t', date='2026-11-05', sym='AMD', quarter='Q3 2026', check=edgar('YES'))
ok(r['status'] == 'refused', 'a date one day off the stated call is refused (no day slack)')
# 2b the call date as the release writes it: weekday with no year, tense, 'tomorrow', and a release before the quarter ended
ok(SD.call_dates('Conference call on Wednesday, November 4 at 5 p.m.', '2026-11-04') == {__import__('datetime').date(2026, 11, 4)}, 'a weekday fixes a yearless date')
ok(SD.call_dates('The company will host a conference call on January 3.', '2026-12-30') == {__import__('datetime').date(2027, 1, 3)}, "'will host' takes the next such date")
ok(SD.call_dates('The conference call hosted on December 30 is archived.', '2027-01-02') == {__import__('datetime').date(2026, 12, 30)}, "'hosted' takes the last such date")
ok(SD.call_dates('A conference call on March 3.', '2026-12-30') == set(), 'no weekday and no tense: no date')
ok(SD.call_dates('SANTA CLARA, Calif., November 3, 2026 -- A conference call will be held tomorrow.', '2026-11-04') == {__import__('datetime').date(2026, 11, 4)}, "'tomorrow' is the day after the release's own dateline")
ok(SD.call_dates('MENLO PARK, Calif., October 21, 2026 \u2013 Acme will host a conference call at 4:30 p.m. ET today.', '2026-10-21', '2026-10-19') == {__import__('datetime').date(2026, 10, 21)}, "'today' is the dateline's day, not an 8-K report date that differs (Meta Q3 2026)")
ok(SD.call_dates('Acme will host a conference call today.', '2026-10-21', '2026-10-19') == set(), 'no dateline and a report date that differs from the filing: no date')
EX['2026-08-05'] = [('https://www.sec.gov/y/ex991.htm', 'AMD reports second quarter 2026 financial results and expects third quarter 2026 '
                     'revenue of $9 billion. Condensed Consolidated Statements of Operations Three Months Ended June 27, 2026 Net revenue $ 7,700 Net income $ 800. AMD will host a conference call on Tuesday, August 5, 2026.')]
r = add('https://wb.com/t', date='2026-08-05', sym='AMD', quarter='Q3 2026',
        check=edgar('YES', extra=[dict(acc='a2', date='2026-08-05', report_date='2026-08-05', url='https://www.sec.gov/y')]))
ok(r['status'] == 'refused', "a release filed before the quarter ended (the Q2 release naming Q3) is not the quarter's release")
SD_saved = SD.release_exhibits
SD.release_exhibits = lambda sym, f: [('https://www.sec.gov/x/ex991.htm', 'AMD reports third quarter 2026 financial results. Condensed Consolidated Statements of Operations Three Months Ended September 27, 2026 Net revenue $ 9,200 Net income $ 900.')]
r = add('https://wb.com/t', date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('YES'))
ok(r['status'] == 'refused', 'a release naming no call date and a page not writing the date: refused')
SD.release_exhibits = SD_saved
# the page's own date backs it only when the quarter's release was found and names no call date (not when EDGAR found none)
ok(not SD.verify_event('AMD', '2026-11-04', 'Q3 2026', 'AMD Q3 2026 earnings call held November 4, 2026.', '2026-12-21', check=edgar('NO'))[0],
   'no release found: a sentence on the page cannot back the event date')
# build review 2026-12-21 (third round): loss-making wordings, and a results filing not recognised as the release
LOSS = ('AMD reports third quarter 2026 financial results. Condensed Consolidated Statements of (Loss) Income Three Months Ended September 27, 2026 '
        'Net revenue $ 9,200 Net (loss) income $ (90). AMD will host a conference call today at 5:00 p.m. ET.')
SD.release_exhibits = lambda sym, f: [('https://www.sec.gov/x/ex991.htm', LOSS)]
r = add('https://wb.com/t', date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('YES'))
ok(r['status'] != 'refused' and 'results release states' in r['date_verified']['basis'], "'Statements of (Loss) Income' and 'Net (loss) income' are the quarter's release")
SD.release_exhibits = lambda sym, f: [('https://www.sec.gov/x/ex991.htm', 'AMD third quarter 2026 update. Selected figures: revenue $9.2 billion.')]
ok(SD.verify_event('AMD', '2026-11-04', 'Q3 2026', 'AMD Q3 2026 earnings call held November 4, 2026.', '2026-12-21', check=edgar('YES'))[0],
   'a results filing not recognised as the release: the saved page writing the date beside the quarter backs it')
k, why, _ = SD.verify_event('AMD', '2026-11-04', 'Q3 2026', 'AMD Q3 2026 earnings call transcript.', '2026-12-21', check=edgar('YES'))
ok(not k and 'not recognised' in why, f'not recognised and no second source: refused, saying the release was not recognised ({why[:80]})')
SD.release_exhibits = SD_saved
# 3 future date refused
r = add('https://wb.com/t', date='2027-02-03', sym='AMD', quarter='Q4 2026', check=edgar('YES', '2027-02-03'))
ok(r['status'] == 'refused' and 'after the page was fetched' in r['reason'], 'a date after the fetch is refused')
# 4 page names another quarter
r = add('https://wb.com/q2', date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('YES'))
ok(r['status'] == 'refused' and 'does not name Q3 2026' in r['reason'], 'a transcript of another quarter is refused')
# 5 wrong company
r = add('https://wb.com/t', date='2026-11-04', sym='NVDA', quarter='Q3 2026', check=lambda *a: dict(name='NVIDIA CORP', answer='YES', filings=[dict(date='2026-11-04', report_date='2026-11-04')]))
ok(r['status'] == 'refused' and 'does not name NVDA' in r['reason'], 'a transcript of another company is refused')
# 6 EDGAR FAILED: release fallback dated that day passes; without it refused
r = add('https://wb.com/t', date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('FAILED'))
ok(r['status'] == 'refused' and 'FAILED' in r['reason'], 'EDGAR failed and no release: refused')
r = add('https://wb.com/t', date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('FAILED'), release='https://ir.amd.com/r')
ok(r['status'] == 'ok' and 'company release dated 2026-11-04' in r['date_basis'], 'EDGAR failed: the company release dated that day backs it')
r = add('https://wb.com/t', date='2026-11-05', sym='AMD', quarter='Q3 2026', check=edgar('FAILED'), release='https://ir.amd.com/r')
ok(r['status'] == 'refused', 'a release dated another day does not back the date')
SD.release_exhibits = lambda sym, f: [('https://www.sec.gov/x/ex991.htm', 'AMD reports third quarter 2026 financial results. Condensed Consolidated Statements of Operations Three Months Ended September 27, 2026 Net revenue $ 9,200 Net income $ 900. '
                                        'AMD will host a conference call on Thursday, November 5, 2026 to discuss the results.')]
r = add('https://wb.com/t', date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('YES'), release='https://ir.amd.com/r')
ok(r['status'] == 'refused' and 'own release states the call date' in r['reason'], "the filed release states the call a day later: the release page's publication day does not override it")
SD.release_exhibits = SD_saved
# 7 no known date: still refused as before
r = SS.snap(rd, 'https://wb.com/q2', forecast=True, values=('220',), get=get)
ok(r['status'] == 'refused' and '--event-date' in r['reason'], 'undated forecast without a known date is refused and names the route')
ok(SD.parse_quarter("Q3'26") == (3, 2026) and SD.parse_quarter('third quarter fiscal 2026') == (3, 2026) and SD.parse_quarter('FY26') is None,
   'quarter labels parse')

# 8 timeliness: known date needs the checker's date_check ok; a typed date on an undated page is not taken
rd2 = f'{T}/runs/2026-12-09/AMDX'; os.makedirs(rd2)
SS.snap(rd2, 'https://wb.com/t', True, ('220',), get, known=dict(date='2026-11-04', sym='AMD', quarter='Q3 2026', check=edgar('YES')))
SS.snap(rd2, 'https://wb.com/q2', False, ('220',), get)  # undated, no known date
row = dict(source_url='https://wb.com/t', result='ok')
ag = {}
out = TL.date_rows(rd2, [row], ag)
ok(len(out) == 1 and out[0]['result'] == 'date_unconfirmed', 'no date_check from the checker fails the round')
ok(ag['https://wb.com/t']['published'] == '2026-11-04', 'verified date fills the checker\'s empty published')
ok(not TL.date_rows(rd2, [dict(row, date_check='ok')], {}), 'date_check ok passes')
out = TL.date_rows(rd2, [dict(row, date_check='wrong', note='this is the Q2 call')], {})
ok(out and out[0]['result'] == 'wrong_date' and 'Q2' in out[0]['page_shows'], 'date_check wrong fails the round')
ag = {}; TL.date_rows(rd2, [], ag)
ok(ag.get('https://wb.com/q2', {}).get('page_undated'), 'undated page with no verified date is marked')
src = dict(title='AMD Q2 call', url='https://wb.com/q2', published='2026-08-05', kind='sell_side')
f = TL.screen(src, '2026-12-09', [src], ag['https://wb.com/q2'])
ok(f and f['result'] == 'no_pub_date', 'a typed-in published on an undated page is not taken')
ok(TL.screen(src, '2026-09-01', [src], {}) is None, 'the same source is dated when the page itself states nothing is known (no snapshot)')

print('all passed' if not fails else f'{len(fails)} FAILED'); sys.exit(1 if fails else 0)
