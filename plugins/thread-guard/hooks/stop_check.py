#!/usr/bin/env python3
"""PreToolUse hook (all tools): an order from Kilian to stop the work holds until he releases it (RULES 41).

Kilian 2026-12-07: "if i say stop i mean stop don't commit anything ever again if i tell you to stop". 2026-12-21, after a word
match froze two threads over a complaint ("why did that happen stop it"): "THERE IS NO STOPPING WORK", then "wait no i want this
check but you cannot ever interpret it incorrectly i hate it", and on separate reader agents: "no. be more efficient".

The session he writes to decides what he means: it has the whole conversation, so nothing is added to any message. session_log.py
prints NOTE under each logged message of his. No word of his is matched here. This file does only what code is sure of:

  python3 stop_check.py halt      he ordered the work to stop: from now every call that changes something is refused, in the
                                  thread and its subagents. Posts, reads and TaskStop go through.
  python3 stop_check.py resume    he released it. Counts only when a message of his was logged after the halt.

Both are read back from the session record. Any error lets the call through. Only this file decides; the project's scripts hold no
copy (two copies are how a "removed" halt stayed live). A new container starts a new record, so a halt does not outlive it.
Tests: python3 plugins/thread-guard/hooks/test_stop_check.py
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glob_args  # noqa: F401  a glob over two plugin copies passes the second path first

CMD = re.compile(r'^\s*python3\s+\S*/stop_check\.py\s+(halt|resume)\s*$')
CHAINED = re.compile(r'\bpython3\s+\S*stop_check\.py\s+(?:halt|resume)\b')  # joined to other commands it would not be read back
READS = {'Read', 'Grep', 'Glob', 'ToolSearch', 'WebSearch', 'WebFetch', 'TaskStop', 'TaskList', 'TaskGet', 'TaskOutput', 'KillShell',
         'ReadNotifications', 'SubagentHandback'}
READ_NAME = re.compile(r'^mcp__.+__(?:memory_)?(?:get|list|read|search|query|fetch|find|describe|guide|download)(?:_|$)', re.I)
START = re.compile(r'__(?:start|create|new|spawn)_')
PLAIN_READ = re.compile(r'^\s*(?:git (?:log|status|diff|show)|ls|cat|head|tail|grep|wc)\b(?!.*--output)[^;&|<>`$\n]*$')  # "what did you change?"

HOW = 'python3 ' + os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stop_check.py')
NOTE = (' STOP ORDER? (RULES 41) Read his message against the post it answers and the work under way. A complaint about a mistake ("stop '
        'it", "stop doing X") or anything unclear: fix it and keep working. An order about one thing (end that agent, hold that run until '
        f'X): do that and keep the rest going. Only if he plainly orders this thread\'s work to stop: run `{HOW} halt`, end what still '
        'runs in the background, and tell him in one line what had already changed.')
STANDS = (' AN ORDER TO STOP STANDS (RULES 41). Does this message release it: go on, a new task that needs the work, or the halt was '
          f'wrong? Then run `{HOW} resume` and work. A question or a complaint about the mistake does not release it.')


def halted(path):
    """True while a halt the session set stands, replayed from the thread's record."""
    import audit_gate as A, session_log as L
    stands = heard = False
    for e in A._lines(A.main_log(path)):
        if e.get('isSidechain'): continue
        c = (e.get('message') or {}).get('content')
        if e.get('type') == 'user':
            t = c if isinstance(c, str) else '\n'.join(str(b.get('text') or '') for b in c or [] if isinstance(b, dict) and b.get('type') == 'text')
            if L.KILIAN_MSG.search(t): heard = True
        for b in c if isinstance(c, list) else []:
            if not (isinstance(b, dict) and b.get('type') == 'tool_use' and b.get('name') == 'Bash'): continue
            m = CMD.match(str((b.get('input') or {}).get('command') or ''))
            if m and m.group(1) == 'halt': stands, heard = True, False
            elif m and heard: stands = False
    return stands


def wake_note(path):
    """What session_log.py prints under a logged message of his."""
    try: return STANDS if halted(path) else NOTE
    except Exception as e: sys.stderr.write(f'stop_check: {e}\n'); return NOTE


def check(tool, inp, path):
    if not tool or tool in READS or READ_NAME.match(tool): return None
    if tool.startswith('mcp__hearthbot__') and not START.search(tool): return None
    cmd = str((inp or {}).get('command') or '') if tool == 'Bash' else ''
    if CHAINED.search(cmd) and not CMD.match(cmd):
        return f'RUN IT ALONE (RULES 41): only a call that is nothing but `{HOW} halt` or `{HOW} resume` counts. Run it as its own Bash call.'
    if CMD.match(cmd) or PLAIN_READ.match(cmd) or not halted(path): return None
    return (f'STOP (RULES 41; Kilian 2026-12-07 "if i say stop i mean stop"): he ordered this work to stop, so no {tool} call. Tell him in one '
            f'line that you stopped and what had already changed, then end the turn. When a new message of his releases it, run `{HOW} resume`.')


def main():
    if sys.argv[1:] in (['halt'], ['resume']):
        print('Halt set: nothing that changes anything runs until he releases it.' if sys.argv[1] == 'halt' else
              'Resumed, if a message of his was logged after the halt. Otherwise the halt stands.'); return
    try:
        d = json.load(sys.stdin)
        r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path') or '')
    except Exception as e:  # a broken check never freezes a thread
        sys.stderr.write(f'stop_check error: {e}\n'); return
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    main()
