#!/usr/bin/env python3
"""PreToolUse hook (all tools): an order from Kilian to stop the work holds until he releases it (RULES 41).

Kilian 2026-12-07: "if i say stop i mean stop don't commit anything ever again if i tell you to stop". 2026-12-21, after a word
match froze two threads over a complaint ("why did that happen stop it"): "THERE IS NO STOPPING WORK", then "wait no i want this
check but you cannot ever interpret it incorrectly i hate it", and on separate reader agents: "no. be more efficient".

The session he writes to decides what he means: it has the whole conversation. rules_primer.py tells it how; no word of his is matched or kept here. This file does only what code is sure of:

  python3 stop_check.py halt      he ordered the work to stop: from now every call that changes something is refused, in the
                                  thread and its subagents. Posts, reads and TaskStop go through, and so does the review of the
                                  reply that tells him (2026-12-24: a halt held that reply back for minutes).
  python3 stop_check.py halt --until "2026-12-28 11:00"
                                  the same, and he said when it ends: the lock opens by itself at that time on his clock (HIS_ZONE). Kilian
                                  2026-12-28 9:31 AM: "pause until 11am", and at 11:00 every step was still refused. A time that isn't a full
                                  date and time still to come sets a halt with no end. The last halt counts: a later one replaces the end time.
  python3 stop_check.py resume    he released it. Counts only when a message he wrote after the halt was read from the server.

Both are read back from the session record. That record ends with the thread's machine, so a halt also leaves a file named for the
thread in the shared project folder, and the replay starts from it; releasing it removes the file. Any error lets the call through.
Only this file decides; the project's scripts hold no copy (two copies are how a "removed" halt stayed live).
Tests: python3 plugins/thread-guard/hooks/test_stop_check.py
"""
import datetime as dt, json, os, re, sys, time
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glob_args  # noqa: F401  a glob over two plugin copies passes the second path first

CMD = re.compile(r'^\s*python3\s+\S*/stop_check\.py\s+(?:(halt)(?:\s+--until[\s=]*([^;&|<>`$\n]*?))?|(resume))\s*$')
CHAINED = re.compile(r'\bpython3\s+\S*stop_check\.py\s+(?:halt|resume)\b')  # joined to other commands it would not be read back
READS = {'Read', 'Grep', 'Glob', 'ToolSearch', 'WebSearch', 'WebFetch', 'TaskStop', 'TaskList', 'TaskGet', 'TaskOutput', 'KillShell',
         'ReadNotifications', 'SubagentHandback'}
READ_NAME = re.compile(r'^mcp__.+__(?:memory_)?(?:get|list|read|search|query|fetch|find|describe|guide|download)(?:_|$)', re.I)
START = re.compile(r'__(?:start|create|new|spawn)_')
PLAIN_READ = re.compile(r'^\s*(?:git (?:log|status|diff|show)|ls|cat|head|tail|grep|wc)\b(?!.*--output)[^;&|<>`$\n]*$')  # "what did you change?"

HIS_ZONE = 'America/Los_Angeles'  # the clock his times are on
HOW = 'python3 ' + os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stop_check.py')


def held_file():
    """The halt's file in the shared folder, named for the thread (the same id on every machine it runs on); None outside a thread."""
    import session_log as L
    me = re.sub(r'\W', '', os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID', ''))
    return os.path.join(L.SHARED, 'halts', me) if me else None


def heard_since(at, until='~'):
    """Has this session read from the server a message he wrote after this time (and before that one)?"""
    import kilian_log
    return any(str(m.get('at') or '')[:19] > at and str(m['at'])[:19] <= until for m in kilian_log.load().values())


def now(): return dt.datetime.now(dt.timezone.utc)


def end_of(until, at):
    """When a halt set at this UTC time opens by itself; None when no end was given, or it is no full date and time after the halt."""
    t = str(until or '').strip().strip('\'"')
    if not re.fullmatch(r'\d{4}-\d\d-\d\d[ T]\d\d:\d\d', t): return None
    try:  # fold=1: a time the clock shows twice (the hour set back in November) is the later one, so the halt never opens early
        end = dt.datetime.fromisoformat(t).replace(tzinfo=ZoneInfo(HIS_ZONE), fold=1).astimezone(dt.timezone.utc)
        return end if end > dt.datetime.fromisoformat(at).replace(tzinfo=dt.timezone.utc) else None
    except (ValueError, KeyError, OSError): return None  # no zone data on the machine: hold, never open on an error


def clock(end): return end.astimezone(ZoneInfo(HIS_ZONE)).strftime('%a %b %d, %I:%M %p %Z')


def replay(path):
    """(a halt stands, a message of his from after it was read, when it opens by itself or None), from the thread's record, starting from its halt file."""
    import audit_gate as A
    f = held_file()
    stands = bool(f and os.path.exists(f))
    at = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(os.path.getmtime(f))) if stands else ''
    end = None
    if stands:
        with open(f) as h: end = end_of(h.read(), at)
    for e in A._lines(A.main_log(path)):
        if e.get('isSidechain'): continue
        c = (e.get('message') or {}).get('content')
        for b in c if isinstance(c, list) else []:
            if not (isinstance(b, dict) and b.get('type') == 'tool_use' and b.get('name') == 'Bash'): continue
            m = CMD.match(str((b.get('input') or {}).get('command') or ''))
            if m and m.group(1): stands, at = True, str(e.get('timestamp') or '')[:19]; end = end_of(m.group(2), at)
            elif m and heard_since(at, str(e.get('timestamp') or '~')[:19]): stands = False
    if stands and end and now() >= end: stands = False  # his end time has come
    return stands, stands and heard_since(at), end if stands else None


def check(tool, inp, path):
    if not tool or tool in READS or READ_NAME.match(tool): return None
    if tool.startswith('mcp__hearthbot__') and not START.search(tool): return None
    if tool in ('Agent', 'Task') and str((inp or {}).get('subagent_type') or '').endswith('pre-send-auditor'): return None  # it only reads, and the reply waits on it
    cmd = str((inp or {}).get('command') or '') if tool == 'Bash' else ''
    if CHAINED.search(cmd) and not CMD.match(cmd):
        return f'RUN IT ALONE (RULES 41): only a call that is nothing but `{HOW} halt` (with --until "YYYY-MM-DD HH:MM" when he gave an end time) or `{HOW} resume` counts. Run it as its own Bash call.'
    if CMD.match(cmd) or PLAIN_READ.match(cmd): return None
    stands, _, end = replay(path)
    if not stands: return None
    return (f'STOP (RULES 41; Kilian 2026-12-07 "if i say stop i mean stop"): he ordered this work to stop, so no {tool} call. Tell him in one '
            f'line that you stopped and what had already changed, then end the turn. '
            + (f'It opens by itself at {clock(end)}, the end he gave. If a new message of his releases it sooner' if end else 'When a new message of his releases it')
            + f', run `{HOW} resume`.')


def main():
    if sys.argv[1:] in (['halt'], ['resume']) or sys.argv[1:2] == ['halt'] and sys.argv[2].startswith('--until'):
        import session_log as L
        f = held_file()
        if sys.argv[1] == 'halt':
            until = ' '.join(sys.argv[2:])[len('--until'):].lstrip('= ')
            end = end_of(until, now().strftime('%Y-%m-%dT%H:%M:%S'))
            if f:
                os.makedirs(os.path.dirname(f), exist_ok=True)
                with open(f, 'w') as h: h.write(until if end else '')
            if end: print(f'Halt set: nothing that changes anything runs until {clock(end)}, when it opens by itself, or until he releases it sooner.'); return
            print('Halt set: nothing that changes anything runs until he releases it.' + (
                f' NO END TIME SET: "{until}" is not a full date and time still to come. If his is clear, run it again with --until "YYYY-MM-DD HH:MM" on his clock ({HIS_ZONE}).'
                if sys.argv[2:] else '')); return
        stands, heard, _ = replay(L.main_log({}))
        if stands and not heard: print('The halt stands: no message he wrote after it was read here. Read the one that releases it (mcp__hearthbot__read_messages_by_id), then run this again.'); return
        if f and os.path.exists(f): os.remove(f)
        print('Resumed.'); return
    try:
        d = json.load(sys.stdin)
        r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path') or '')
    except Exception as e:  # a broken check never freezes a thread
        sys.stderr.write(f'stop_check error: {e}\n'); return
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    main()
