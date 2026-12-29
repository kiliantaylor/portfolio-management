"""python3 valuation/test_read_ahead.py: the files a run read are kept and read ahead by the next one, and nothing in it can stop a run."""
import json, os, subprocess, sys, tempfile
import read_ahead as R, write_log

T = os.path.realpath(tempfile.mkdtemp()); V = f'{T}/valuation'; D, N = '2026-01-06', '2026-01-07'
def put(p, s='x'): os.makedirs(os.path.dirname(f'{T}/{p}'), exist_ok=True); open(f'{T}/{p}', 'w').write(s)
for p in ('valuation/a.py', 'valuation/data/x.json', f'valuation/runs/{D}/portfolio.json', f'valuation/runs/{D}/result.json', 'valuation/runs/2026-01-05/portfolio.json',
          'valuation/runs/2026-01-05/old.json', 'usage/u.json'): put(p)
log = f'{T}/log'; open(log, 'w').write('\n'.join(f'{T}/{p}' for p in ('valuation/a.py', 'valuation/data/x.json', f'valuation/runs/{D}/result.json', 'valuation/runs/2026-01-05/old.json',
          'usage/u.json', 'valuation/gone.json')) + '\n/etc/hosts\n')
assert R.paths(D, V) == []  # no list yet
assert R.keep(D, log, V) == 4
assert json.load(open(f'{V}/data/nightly_reads.json')) == dict(made_for=D, files=['valuation/a.py', 'valuation/data/x.json', 'valuation/runs/2026-01-05/old.json', 'valuation/runs/{last}/result.json'])
want = [f'{T}/valuation/a.py', f'{T}/valuation/data/x.json', f'{T}/valuation/runs/2026-01-05/old.json', f'{T}/valuation/runs/{D}/result.json']
assert R.paths(N, V) == want  # the next day's run reads this day's folder
os.makedirs(f'{V}/runs/{N}'); assert R.paths(N, V) == want  # its own folder, no run in it yet, is not the last one
seen = []; keep = R._read; R._read = lambda p: seen.append(p) or keep(p); R.start(N, V).join(); assert sorted(seen) == want, seen
R._read = lambda p: 1 / 0; R.start(N, V).join(); R._read = keep  # a failure is swallowed
assert keep(f'{T}/none') == 0 and keep(f'{V}/a.py') == 1
open(f'{V}/data/nightly_reads.json', 'w').write('{'); assert R.paths(N, V) == []  # a broken list reads nothing
assert R.keep(D, f'{T}/nolog', V) == 0
# a thread reads the list and the whole round folders in it, by its own command
put(f'valuation/runs/{D}/A/supervisor.json'); put(f'valuation/runs/{D}/A/gate/g.json'); put(f'valuation/runs/{D}/A/fixes/f.py'); put(f'valuation/runs/{D}/B/other.json')
json.dump(dict(files=['valuation/a.py', 'valuation/runs/{last}/A/supervisor.json']), open(f'{V}/data/nightly_reads.json', 'w'))
seen.clear(); R._read = lambda p: seen.append(p) or keep(p); assert R.session(V) == 4; R._read = keep
assert sorted(seen) == [f'{T}/valuation/a.py'] + [f'{T}/valuation/runs/{D}/A/{x}' for x in ('fixes/f.py', 'gate/g.json', 'supervisor.json')], seen
# what a step only reads goes into the second list, what it writes into the first alone
r = f'{T}/w.log'
subprocess.run([sys.executable, '-I', '-c', f'''
import sys; sys.path.insert(0, {os.path.dirname(os.path.abspath(R.__file__))!r}); import write_log, os
write_log.ROOTS = ({T + '/'!r},); write_log.install({r!r}); os.chdir({V!r})
open('a.py').read(); open({V + '/data/x.json'!r}).read(); open({V + '/data/x.json'!r}).read(); open('/etc/hosts').read(); open('new.json', 'w').close()'''], check=True)
assert write_log.read(r) == {f'{V}/new.json'} and open(r + write_log.READS).read().split() == [f'{V}/a.py', f'{V}/data/x.json']
print('test_read_ahead: ok')
