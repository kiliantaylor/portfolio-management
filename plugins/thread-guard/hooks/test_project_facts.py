#!/usr/bin/env python3
"""project_facts.py answers "when did the project start" from the message store in one call, in ET, with its source
(Kilian 2026-12-21: "you can't take 7 (?) minutes to answer simple requests incorrectly, fix whatever caused this").
Run: python3 plugins/thread-guard/hooks/test_project_facts.py
"""
import testrun  # noqa: F401  (first: the result of a run by hand is kept)
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
d = tempfile.mkdtemp()
json.dump([{'id': 'b', 'thread_id': 't2', 'at': '2026-12-01T15:00:00Z', 'body': 'Add AVGO to coverage'},
           {'id': 'a', 'thread_id': 't1', 'at': '2026-09-26T16:26:04Z', 'body': 'these are the holdings at the moment'},
           {'id': 'c', 'thread_id': 't2', 'at': '2026-12-02T03:30:00Z', 'body': 'and avgo sizing'}], open(os.path.join(d, 'messages.json'), 'w'))
json.dump({'t1': 'Build holdings dashboard'}, open(os.path.join(d, 'titles.json'), 'w'))
json.dump({'last_scan': '2026-12-21T04:35:03Z'}, open(os.path.join(d, 'meta.json'), 'w'))


def run(*a):
    r = subprocess.run([sys.executable, os.path.join(HERE, 'project_facts.py'), *a], capture_output=True, text=True,
                       env=dict(os.environ, PROJECT_FACTS_DIR=d), timeout=30)
    return r.returncode, r.stdout


rc, out = run()
assert rc == 0 and out.startswith('Project started: Sep 26, 2026 '), out             # earliest, not first in file order
assert 'Sep 26, 2026 at 12:26 PM ET' in out and 'Build holdings dashboard' in out, out   # EDT: UTC-4
assert 'Dec 20, 2026 at 11:35 PM ET' in out and 'not every message is stored' in out, out   # EST: UTC-5
rc, out = run('--first', 'AVGO')
assert 'First stored message naming "avgo": Dec 1, 2026 at 10:00 AM ET' in out, out
rc, out = run('--first', 'nothing-here')
assert 'none in the store' in out, out
json.dump([], open(os.path.join(d, 'messages.json'), 'w'))
rc, out = run()
assert rc == 1 and 'cannot be read' in out, out
for line in out.splitlines(): assert 'UTC' not in line or 'never' in line
print('project_facts tests passed')
