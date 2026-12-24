"""Tests for write_log.py: every file written in this process and in child Python processes is recorded; reads are not."""
import json, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import write_log

d = os.path.realpath(tempfile.mkdtemp(prefix='write_log_test_'))
pre = os.path.join(d, 'pre.json'); open(pre, 'w').write('{}')  # written before start: not recorded
log = write_log.start(os.path.join(d, 'writes.log'))
open(os.path.join(d, 'a.json'), 'w').write('{}')
open(pre).read()  # read only: not recorded
with open(os.path.join(d, 'tmp'), 'w') as f: f.write('x')
os.replace(os.path.join(d, 'tmp'), os.path.join(d, 'b.json'))  # atomic write: the target is recorded
fd = os.open(os.path.join(d, 'c.csv'), os.O_WRONLY | os.O_CREAT); os.close(fd)
child = "import json,subprocess,sys; open(sys.argv[1]+'/child.json','w').write('1'); open(sys.argv[1]+'/pre.json').read(); " \
        "subprocess.run([sys.executable,'-c',\"open('%s/grandchild.json','a').write('1')\" % sys.argv[1]], check=True)"
subprocess.run([sys.executable, '-c', child, d], check=True)
w = write_log.read(log)
for n in ('a.json', 'b.json', 'c.csv', 'child.json', 'grandchild.json'): assert os.path.join(d, n) in w, (n, w)
assert pre not in w, w
assert log not in w
# the image's own sitecustomize still loads in children (system zlib)
r = subprocess.run([sys.executable, '-c', 'import sys; print("sitecustomize" in sys.modules)'], capture_output=True, text=True)
assert r.stdout.strip() == 'True', r
# 2026-12-21: threads writing at once are all recorded (one process-wide flag lost 1,787 of 2,000), in children too
burst = "import sys, concurrent.futures as cf\nd, tag = sys.argv[1:3]\ndef f(i): open(f'{d}/{tag}{i}.json', 'w').write('x')\n" \
        "with cf.ThreadPoolExecutor(16) as ex: list(ex.map(f, range(500)))"
ps = [subprocess.Popen([sys.executable, '-c', burst, d, t]) for t in 'pqrs']
assert all(p.wait() == 0 for p in ps)
import concurrent.futures as cf
with cf.ThreadPoolExecutor(16) as ex: list(ex.map(lambda i: open(f'{d}/m{i}.json', 'w').write('x'), range(500)))
w = write_log.read(log); lost = [t for t in 'pqrsm' for i in range(500) if os.path.join(d, f'{t}{i}.json') not in w]
assert not lost, len(lost)
print('test_write_log: all passed')
