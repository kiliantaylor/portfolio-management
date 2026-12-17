"""live/gate.py watchdog: a scheduled start runs only when no other live run started real work within STALE_MIN.
python3 live/test_gate_watchdog.py"""
import datetime as dt, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate

U = lambda s: dt.datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.timezone.utc)
R = lambda i, t, st='completed', c='success': dict(id=i, run_started_at=t, status=st, conclusion=c)


def test():
    now = U('2026-12-17T18:53:00Z')
    # 12-17: last run started 18:10:30, nothing at 18:25 -> 42 min gap: the watchdog runs
    assert gate.stale(now, [R(1, '2026-12-17T18:10:30Z'), R(9, '2026-12-17T18:53:00Z', 'in_progress', None)], 9)
    # the Sheet's timer worked (run started 18:25): nothing added
    assert not gate.stale(now, [R(2, '2026-12-17T18:25:46Z'), R(1, '2026-12-17T18:10:30Z')], 9)
    # a run in progress counts; a cancelled or skipped one does not; this run itself does not
    assert not gate.stale(now, [R(3, '2026-12-17T18:40:00Z', 'in_progress', None)], 9)
    assert gate.stale(now, [R(3, '2026-12-17T18:40:00Z', 'completed', 'cancelled'), R(1, '2026-12-17T18:10:30Z')], 9)
    assert gate.stale(now, [R(9, '2026-12-17T18:52:00Z', 'in_progress', None)], 9)
    assert gate.stale(now, [], 9)
    print('ok')


if __name__ == '__main__':
    test()
