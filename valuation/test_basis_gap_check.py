"""Tests for basis_gap_check.py (RULES 19: no Zacks basis gap left open)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import basis_gap_check as bg

ROWS = [dict(end='2026-08-02', zacks=3.03, residual=0.040), dict(end='2026-05-03', zacks=2.17, residual=0.004)]


def _bridge(rows, flags=(), logged='2026-12-08T23:15Z'):
    return {'XYZ': dict(logged_utc=logged, quarters={'2026-11-01': dict(flags=list(flags), quarters=rows)})}


def test_unnamed_residual_fails():
    r = bg.check('2026-12-09', _bridge(ROWS), {'XYZ': dict(zacks='m', quarters=[])}, covered={'XYZ'}, frozen=set())
    assert not r['ok'] and len(r['problems']) == 1 and 'XYZ 2026-08' in r['problems'][0] and '+0.040' in r['problems'][0]


def test_named_piece_clears_it():
    B = {'XYZ': dict(zacks='m', quarters=[dict(end='2026-08-02', named=[dict(item='one_off', per_share=0.038, src='u')])])}
    assert bg.check('2026-12-09', _bridge(ROWS), B, covered={'XYZ'}, frozen=set())['ok']


def test_open_note_fails():
    r = bg.check('2026-12-09', _bridge([]), {'XYZ': dict(zacks='m', open='cause not found')}, covered={'XYZ'}, frozen=set())
    assert not r['ok'] and 'open item' in r['problems'][0]


def test_stale_and_unchecked_fail_frozen_skipped():
    r = bg.check('2026-12-09', _bridge([], logged='2026-11-25T05:37Z'), {'XYZ': dict(zacks='m')}, covered={'XYZ', 'FRZ'}, frozen={'FRZ'})
    assert not any('bridge' in p and 'logged' in p for p in r['problems']), r  # an old bridge counts: no age limit (Kilian 2026-12-21)
    r = bg.check('2026-12-09', {}, {'XYZ': dict(zacks='m')}, covered={'XYZ', 'FRZ'}, frozen={'FRZ'})
    assert not r['ok'] and len(r['problems']) == 1 and 'no Zacks bridge ever logged' in r['problems'][0], r
    r = bg.check('2026-12-09', _bridge([], flags=['basis_unchecked']), {}, covered={'XYZ'}, frozen=set())
    assert 'never checked' in r['problems'][0]


def test_perimeter_skipped():
    assert bg.check('2026-12-09', _bridge(ROWS, flags=['perimeter']), {'XYZ': dict(zacks='m')}, covered={'XYZ'}, frozen=set())['ok']


def test_unchecked_quarters_are_reported():  # 2026-12-21: AVGO Q4 FY26 had no basis row; BKNG's log ran on unread filed shares
    for fl, words in (('no_basis_row', 'has no data/zacks_basis.json row'), ('shares_unread', 'could not be read from SEC')):
        rows = [dict(end='2026-11-01', zacks=None if fl == 'no_basis_row' else 3.91, residual=None if fl == 'no_basis_row' else 0.5, flag=fl)]
        r = bg.check('2026-12-09', _bridge(rows), {'XYZ': dict(zacks='m', quarters=[])}, covered={'XYZ'}, frozen=set())
        assert not r['ok'] and len(r['problems']) == 1 and words in r['problems'][0], r


def test_yahoo_row_never_sits_beside_a_zacks_row():  # 2026-12-21 VST: Yahoo 0.76 three days after Zacks 1.80 for Jun 2026
    import earnings_miss as em
    h = {'2026-08-07': dict(fiscal_quarter='Jun 2026', eps=1.8, source='Nasdaq.com earnings surprise table')}
    y = dict(fiscal_quarter='Jun 2026', date_reported='2026-08-10', eps=0.76, source=em.YSRC)
    assert not em.fills(h, y)
    assert not em.fills(h, dict(y, date_reported='2026-08-07'))  # same date never revises the Zacks row
    assert em.fills(h, dict(y, fiscal_quarter='Sep 2026', date_reported='2026-11-09'))  # a report Zacks lacks is filled
    assert em.fills(h, dict(fiscal_quarter='Jun 2026', date_reported='2026-08-07', eps=1.81, source='Nasdaq'))  # Zacks rows pass

if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f()
    print('ok')
