"""tape_hold.py clear: the read-through must say which event it traces ("event"/"events"); its file time plays no part,
and the clear records the file's sha256. Scratch files; the read-through form check is stubbed. python3 test_tape_hold_clear.py"""
import hashlib, json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tape_hold as th

T = tempfile.mkdtemp(); P = f'{T}/tape_hold.json'; RT = f'{T}/rt.json'
json.dump(dict(events={'2026-12-10': dict(names=['AAA', 'BBB'])}), open(P, 'w'))
th.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, 0, '', '')   # form check passes
names = dict(AAA=dict(verdict='no_move', rows=['r1'], why='x' * 30), BBB=dict(verdict='no_move', rows=['r1'], why='x' * 30))


def refused(R):
    json.dump(R, open(RT, 'w'))
    try: th.clear('2026-12-10', ['AAA'], RT, P)
    except SystemExit as e: return str(e)
    return None


assert 'does not say it traces' in refused(dict(names=names))                              # no event named: refused
assert 'does not say it traces' in refused(dict(event='2026-11-24', names=names))          # an older event's read-through
os.utime(RT, (2e9, 2e9)); assert 'does not say it traces' in refused(dict(event='2026-11-24', names=names))  # file time irrelevant
os.utime(RT, (1e9, 1e9))                                                                    # written "2001": still passes
assert refused(dict(events=['2026-11-24', '2026-12-10'], names=names)) is None
c = json.load(open(P))['events']['2026-12-10']['cleared']['AAA']
assert c['readthrough_sha256'] == hashlib.sha256(open(RT, 'rb').read()).hexdigest(), c
print('test_tape_hold_clear: ok')
