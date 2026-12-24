#!/usr/bin/env python3
"""PostToolUse hook on every call: says once, in the call's result, that a run of this session waits for the lock or has stalled.

Kilian 2026-12-24: "you should be telling me about this at the time/fixing immediately", on 13 minutes lost to a leftover lock that
nobody mentioned while it lasted. A run in the background prints its wait where the session doesn't look; valuation/runlock.py
notice() also keeps it in <temp folder>/run_waits/<process>-<key>.json for as long as it lasts, and this reads it from there.
It adds a line and never refuses. A thread with no calls to make is woken by the run's own command, which ends at the wait
(valuation/nightly.py own_session, publish_pt.py and runlock.py take exit 3). Tests: python3 test_wait_notice.py
"""
import glob, hashlib, json, os, sys, tempfile

WAITS = os.path.join(tempfile.gettempdir(), 'run_waits')
SEEN = os.path.join(os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log'), 'wait_notices')


def going(pid, start):
    """The process that wrote the notice still runs (same number and start time), so what it says still holds."""
    try: f = open(f'/proc/{int(pid)}/stat').read().rsplit(')', 1)[1].split()
    except (OSError, IndexError, ValueError, TypeError): return False
    return f[0] != 'Z' and (start is None or str(start) == f[19])  # source: proc(5): field 3 is the state, field 22 the start time


def new_notices():
    out = []
    for p in sorted(glob.glob(os.path.join(WAITS, '*.json'))):
        try: d = json.load(open(p)); text = str(d['text'])
        except (OSError, ValueError, KeyError, TypeError): continue
        if not going(d.get('pid'), d.get('pid_start')): continue
        mark = os.path.join(SEEN, hashlib.sha1(f"{d.get('pid')} {d.get('pid_start')} {d.get('at')} {text}".encode()).hexdigest())
        if os.path.exists(mark): continue
        os.makedirs(SEEN, exist_ok=True); open(mark, 'w').close()
        out.append(text)
    return out


def main():
    try: ev = json.load(sys.stdin)
    except ValueError: ev = {}
    if ev.get('agent_id'): return  # a helper can't tell Kilian: the notice stays for the thread itself
    new = new_notices()
    if new: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': 'A RUN OF THIS SESSION IS WAITING NOW:\n' + '\n'.join(new)}}))


if __name__ == '__main__':
    try: main()
    except Exception: pass  # a notice is a help, never a reason to disturb the call
