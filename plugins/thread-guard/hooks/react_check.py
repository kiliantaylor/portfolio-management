#!/usr/bin/env python3
"""PreToolUse hook: no emoji reactions, in any thread or the project chat (Kilian 2026-12-24: "and stop wasting time ever reacting to my
messages with emojis i hate it"; asked for in code the same day: "put it in code get rid of the note you'll wind up ignoring it").

Refused: the reaction tool of any server (mcp__..__react). Taking one back (unreact) stays allowed. There is no exception.
Tests: python3 plugins/thread-guard/hooks/test_react_check.py
"""
import json, re, sys

MSG = ('No emoji reactions (Kilian 2026-12-24: "stop wasting time ever reacting to my messages with emojis i hate it"): answer in words '
       'if there is something to say, else nothing; post no message in place of the reaction.')


def check(tool): return MSG if re.fullmatch(r'mcp__.+__react', str(tool or '')) else None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    main()
