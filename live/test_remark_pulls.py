"""live/remark.py attempt_all: Cboe first, then every name Cboe failed pulled from Nasdaq at the same time, so a slow
Nasdaq (12-17: 10-95 s a pull, the run past the job's 15-minute limit) costs about one pull's time, not the sum; a Nasdaq
failure keeps the Cboe code with Nasdaq's reason. python3 live/test_remark_pulls.py"""
import os, sys, tempfile, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import remark

D = '2026-12-17'
FROZEN = {'ABT', 'AMAT', 'CRDO', 'T', 'APP', 'BKNG', 'COHR', 'DY', 'SNOW', 'TT', 'VST'}
SLOW = 0.5  # seconds a fake Nasdaq pull takes


class FakeNasdaq:
    @staticmethod
    def fetch(d, s):
        time.sleep(SLOW)
        if s == 'DY': raise TimeoutError('The read operation timed out')
        return dict(data=dict(symbol=s, last_trade_time=f'{d}T10:30:00', options=[dict(option='x', bid=1, ask=2)]))


class FakeDist:
    @staticmethod
    def market_dist(s, chains, days=None):
        return dict(market_date=D, spot=100.0, src=os.path.basename(chains), days=days)


def fake_cboe(s, chains, session_date):
    if s in FROZEN: return None, dict(code='stale_chain', detail=f'chain quoted 2026-11-23, not {session_date}', chain_date='2026-11-23')
    return (dict(market_date=D, spot=1.0), dict(market_date=D, spot=1.0)), None


def test():
    remark.nasdaq_chain, remark.market_dist, remark.cboe = FakeNasdaq, FakeDist, fake_cboe
    names = sorted(FROZEN | {'NVDA', 'INTC', 'GOOGL', 'META'})
    chains = tempfile.mkdtemp()
    t = time.time()
    out = remark.attempt_all(names, chains, {s: D for s in names})
    took = time.time() - t
    # 11 Nasdaq pulls of 0.5 s one after another would take 5.5 s; at 6 at once, two rounds: about 1 s
    assert took < 3 * SLOW * 2, took
    assert set(out) == set(names), out.keys()
    for s in ('NVDA', 'INTC'):
        legs, f = out[s]; assert f is None and 'cboe_failed' not in legs[0], out[s]
    legs, f = out['ABT']
    assert f is None and legs[0]['src'] == 'nasdaq' and legs[1]['days'] == 30 and legs[0]['cboe_failed']['code'] == 'stale_chain', out['ABT']
    assert os.path.exists(f'{chains}/nasdaq/ABT.json')
    legs, f = out['DY']  # both sources failed: the Cboe code, Nasdaq's reason, the time of the first try
    assert legs is None and f['code'] == 'stale_chain' and f['nasdaq'].startswith('TimeoutError') and f['at'] > 0, f
    print('ok')


if __name__ == '__main__':
    test()
