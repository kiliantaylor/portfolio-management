#!/usr/bin/env python3
"""PreToolUse hook: a fix isn't reported as done while the live output its script writes is still the old one (RULES 33).

Kilian 2026-12-29, on a score fix that was saved while the live scores waited for the December 31 run: "why are you running avgo on dec 31 just do it now".
The save (valuation/safe_commit.py, with live_outputs.py) names each live output that is now older than its code and records it with the session that saved.
This refuses that session's `result` and `ready` messages to him or the coordinator, and resolving the thread, until the output is made again
(live_outputs.py rebuild) or a time Kilian named is recorded with his own words (live_outputs.py later). Anything marked progress or needs_you goes out,
so an answer never waits for this. Other sessions' entries are for go_live_check.py, which every hourly and the nightly audit run.
Whatever fails in here lets the call through. Tests: python3 plugins/thread-guard/hooks/test_done_check.py"""
import json, os, sys

VAL = os.environ.get('THREAD_GUARD_VALUATION') or '/mnt/project-files/valuation'   # a test's own folder


def says_done(tool, inp):
    name = tool.rsplit('__', 1)[-1]
    if name == 'set_thread_resolved': return inp.get('resolved') is True
    return name in ('post_message', 'message_coordinator') and inp.get('update_type') in ('result', 'ready')


def waiting():
    """The lines of what this session left on the old code."""
    folder = os.path.join(os.path.dirname(VAL), 'thread-guard', 'owed_outputs')
    try:
        if not any(f.endswith('.json') for f in os.listdir(folder)): return []
    except OSError: return []
    sys.path.insert(0, VAL)
    import live_outputs as lo
    me = lo.session()
    return [lo.line(e) for e in lo.owed(mine=me)] + [lo.NEXT] if me and lo.owed(mine=me) else []


def main():
    d = json.load(sys.stdin)
    L = waiting() if says_done(str(d.get('tool_name') or ''), d.get('tool_input') or {}) else []
    if not L: return
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason':
        'NOT DONE YET (RULES 33): this thread saved a fix, but the live output is still the one the old code wrote.\n- ' + '\n- '.join(L) +
        '\nTo tell him something meanwhile, send it with update_type progress and say that the output is still the old one.'}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'done_check error: {e}\n')
