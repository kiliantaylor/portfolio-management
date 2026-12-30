"""live/remark.py attempt_all: Cboe first, then every name Cboe failed pulled from Nasdaq at the same time, so a slow
Nasdaq (12-17: 10-95 s a pull, the run past the job's 15-minute limit) costs about one pull's time, not the sum; a Nasdaq
failure goes to Yahoo (12-19: Nasdaq hangs up on every request), one shared crumb session; a name all three sources failed
keeps the Cboe code with Nasdaq's and Yahoo's reasons. python3 live/test_remark_pulls.py"""
import datetime as dt, os, sys, tempfile, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import remark

D = '2026-12-17'
FROZEN = {'ABT', 'AMAT', 'CRDO', 'T', 'APP', 'BKNG', 'COHR', 'DY', 'SNOW', 'TT', 'VST'}
SLOW = 0.5  # seconds a fake Nasdaq pull takes


class FakeNasdaq:
    @staticmethod
    def fetch(d, s):
        time.sleep(SLOW)
        if s in ('DY', 'TT', 'VST'): raise TimeoutError('The read operation timed out')
        return dict(data=dict(symbol=s, last_trade_time=f'{d}T10:30:00', options=[dict(option='x', bid=1, ask=2)]))


class FakeYahoo:
    sessions, pulled, down = 0, [], False

    @classmethod
    def session(cls):
        cls.sessions += 1
        if cls.down: raise ValueError("no Yahoo crumb ('<html>')")
        return 'op', 'crumb'

    @classmethod
    def fetch(cls, d, s, sess=None):
        assert sess == ('op', 'crumb'), sess  # the one session, never a crumb request per name
        cls.pulled.append(s); time.sleep(SLOW)
        if s == 'TT': raise ValueError('no regularMarketPrice in the Yahoo quote')
        if s == 'VST': return dict(data=dict(symbol=s, last_trade_time='2026-12-16T16:00:00', options=[dict(option='x', bid=1, ask=2)]))
        return dict(data=dict(symbol=s, last_trade_time=f'{d}T10:31:00', options=[dict(option='x', bid=1, ask=2)],
                              source='query2.finance.yahoo.com v7 options'))


class FakeDist:
    @staticmethod
    def market_dist(s, chains, days=None):
        return dict(market_date=D, spot=100.0, src=os.path.basename(chains), days=days)


def fake_cboe(s, chains, session_date):
    if s in FROZEN: return None, dict(code='stale_chain', detail=f'chain quoted 2026-11-23, not {session_date}', chain_date='2026-11-23')
    return (dict(market_date=D, spot=1.0), dict(market_date=D, spot=1.0)), None


def test():
    remark.nasdaq_chain, remark.yahoo_chain, remark.market_dist, remark.cboe = FakeNasdaq, FakeYahoo, FakeDist, fake_cboe
    why = remark.yahoo_before_open; remark.yahoo_before_open = lambda d: why(d, dt.datetime(2026, 12, 17, 15, 31, tzinfo=dt.timezone.utc))  # 10:31 AM ET, whenever the test runs
    names = sorted(FROZEN | {'NVDA', 'INTC', 'GOOGL', 'META'})
    chains = tempfile.mkdtemp()
    t = time.time()
    out = remark.attempt_all(names, chains, {s: D for s in names})
    took = time.time() - t
    # 11 Nasdaq pulls of 0.5 s one after another would take 5.5 s; all at once about 0.5 s, then the 3 Yahoo pulls at once
    assert took < 4 * SLOW, took
    assert set(out) == set(names), out.keys()
    for s in ('NVDA', 'INTC'):
        legs, f = out[s]; assert f is None and 'cboe_failed' not in legs[0], out[s]
    legs, f = out['ABT']
    assert f is None and legs[0]['src'] == 'nasdaq' and legs[1]['days'] == 30 and legs[0]['cboe_failed']['code'] == 'stale_chain', out['ABT']
    assert 'nasdaq_failed' not in legs[0], legs[0]
    assert os.path.exists(f'{chains}/nasdaq/ABT.json')
    # Yahoo only for the names Nasdaq failed, on one crumb session
    assert sorted(FakeYahoo.pulled) == ['DY', 'TT', 'VST'] and FakeYahoo.sessions == 1, (FakeYahoo.pulled, FakeYahoo.sessions)
    legs, f = out['DY']  # Nasdaq failed, Yahoo's chain used: both earlier failures kept on the legs
    assert f is None and legs[0]['src'] == 'yahoo' and legs[1]['days'] == 30, out['DY']
    assert legs[0]['cboe_failed']['code'] == 'stale_chain' and legs[0]['nasdaq_failed'].startswith('TimeoutError'), legs[0]
    assert os.path.exists(f'{chains}/yahoo/DY.json') and not os.path.exists(f'{chains}/nasdaq/DY.json')
    legs, f = out['TT']  # all three failed: the Cboe code, Nasdaq's and Yahoo's reasons, the time of the first try
    assert legs is None and f['code'] == 'stale_chain' and f['nasdaq'].startswith('TimeoutError') and f['at'] > 0, f
    assert f['yahoo'].startswith('ValueError: no regularMarketPrice'), f
    legs, f = out['VST']  # a Yahoo chain not quoted in the session is never used
    assert legs is None and f['yahoo'] == 'Yahoo chain last trade 2026-12-16T16:00:00, 1 quotes', f
    assert not os.path.exists(f'{chains}/yahoo/VST.json')

    # a retry must not read the first attempt's cached Yahoo chain; a failed crumb fails every Yahoo name with its reason
    FakeYahoo.down, FakeYahoo.pulled = True, []
    out = remark.attempt_all(['DY', 'NVDA'], chains, {'DY': D, 'NVDA': D})
    assert not os.path.exists(f'{chains}/yahoo/DY.json')
    legs, f = out['DY']
    assert legs is None and f['yahoo'].startswith("session: ValueError: no Yahoo crumb") and FakeYahoo.pulled == [], f
    assert out['NVDA'][1] is None

    remark.yahoo_before_open = why
    # Yahoo's option quotes run 15 min behind: before 9:45 AM ET they are from before the open (12-29, 9:31: Netflix's target $336.82)
    at = lambda h, m, day=29: dt.datetime(2026, 12, day, h + 5, m, tzinfo=dt.timezone.utc)  # New York time, UTC-5 in December
    for h, m, early in ((9, 26, True), (9, 31, True), (9, 44, True), (9, 45, False), (9, 56, False), (16, 20, False), (18, 50, False)):
        assert bool(remark.yahoo_before_open('2026-12-29', at(h, m))) == early, (h, m)
    assert remark.yahoo_before_open('2026-12-29', at(9, 26, 30))  # stamped with the last close, quotes from this morning (DY, 12-30)
    assert remark.yahoo_before_open('2026-12-29', at(9, 45, 30)) is None  # from 9:45 the chain's own stamp decides
    assert remark.yahoo_before_open('2027-01-01', dt.datetime(2027, 1, 2, 14, 31, tzinfo=dt.timezone.utc)) is None  # Saturday: Friday's close quotes
    FakeYahoo.down, FakeYahoo.pulled = False, []
    remark.yahoo_before_open = lambda d: why(d, at(9, 31))
    out = remark.attempt_all(['DY', 'NVDA'], chains, {'DY': '2026-12-29', 'NVDA': '2026-12-29'})
    legs, f = out['DY']
    assert legs is None and 'before the open' in f['yahoo'] and f['code'] == 'stale_chain' and FakeYahoo.pulled == [], f
    assert out['NVDA'][1] is None  # Cboe's own chain is not touched
    remark.yahoo_before_open = why
    print('ok')


if __name__ == '__main__':
    test()
