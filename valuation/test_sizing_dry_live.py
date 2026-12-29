"""Tests for sizing_dry.py --live (2026-12-09, thread 'Fix stale quotes in sizing dry runs'): quotes come from the live-out
patch, the re-mark rule matches live/remark.py, and a held name with no quote after the close REFUSES the run instead of
sizing it at the close. No network: live-out is stubbed.
python3 test_sizing_dry_live.py"""
import json, os, sys, tempfile, types

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import sizing_dry as sd

PATCH = {'base': '2026-12-08|2026-12-09T18:50:52Z|None', 'version': '2026-12-09T19:34:03Z', 'quotes_as_of': '2026-12-09T19:34Z',
         'set': [[['results', '@NVDA', 'spot'], 130.92], [['results', '@NVDA', 'spot_time_utc'], 1796844844],
                 [['results', '@NVDA', 'close_price'], 130.98], [['results', '@T', 'spot'], 22.055],
                 [['results', '@T', 'spot_time_utc'], 1796844842], [['review_summary', 'x'], 1]]}


def test_quotes_from_patch():
    lq = sd.quotes_from_patch(PATCH)
    assert lq['run_date'] == '2026-12-08' and lq['as_of'] == '2026-12-09T19:34Z' and 'live-out' in lq['source']
    assert lq['quotes']['NVDA'] == {'price': 130.92, 'time_utc': 1796844844, 'date': '2026-12-09'}, lq['quotes']['NVDA']
    assert set(lq['quotes']) == {'NVDA', 'T'}


def test_stale_held():
    lq = sd.quotes_from_patch(PATCH)
    assert sd.stale_held(lq, '2026-12-08', {'NVDA', 'T'}) == {}
    # the 10-28 file on disk: every quote dated on or before D is the close, so each held name is stale
    old = {'quotes': {'NVDA': {'price': 180.0, 'date': '2026-10-28'}}}
    assert sd.stale_held(old, '2026-12-08', {'NVDA', 'T'}) == {'NVDA': '2026-10-28', 'T': None}


def test_legs_to_apply():
    d = tempfile.mkdtemp(); r, p = os.path.join(d, 'r'), os.path.join(d, 'p'); os.makedirs(r); os.makedirs(p)
    for s, rm, pm, one_m in (('NEW', '2026-12-09', '2026-12-08', True), ('OLD', '2026-12-08', '2026-12-08', True),
                             ('NO1M', '2026-12-09', '2026-12-08', False), ('NOPRIOR', '2026-12-09', None, True)):
        json.dump({'market_date': rm}, open(f'{r}/{s}.json', 'w'))
        if one_m: json.dump({'atm_iv_1y': 0.4}, open(f'{r}/{s}_1m.json', 'w'))
        if pm: json.dump({'market_date': pm}, open(f'{p}/{s}.json', 'w'))
    assert sd.legs_to_apply('2026-12-08', r, p) == ['NEW']


def test_refuses_stale():
    """main(--live) exits 2 when a held name has no quote after D, and writes nothing live."""
    D = '2026-12-08'
    saved = sys.modules.get('book'), sd.live_inputs, os.getcwd()
    sys.modules['book'] = types.SimpleNamespace(load=lambda: {'positions': [{'symbol': 'NVDA', 'shares': 16}, {'symbol': 'T', 'shares': 98}]})
    sd.live_inputs = lambda D_, fetch=False: ({'source': 'stub', 'as_of': '2026-10-28T22:37Z',
                                              'quotes': {'NVDA': {'price': 180.0, 'date': '2026-10-28'}}}, [])
    try:
        sd.main([D, '--live', '--out', tempfile.mkdtemp()])
    except SystemExit as e:
        assert e.code == 2, e.code
    else:
        raise AssertionError('no refusal on stale quotes')
    finally:
        if saved[0] is None: sys.modules.pop('book', None)
        else: sys.modules['book'] = saved[0]
        sd.live_inputs = saved[1]; os.chdir(saved[2]); os.environ.pop('LIVE_QUOTES', None)


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f(); print('ok', n)
