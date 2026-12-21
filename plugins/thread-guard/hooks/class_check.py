#!/usr/bin/env python3
"""Whole-class fix orders (RULES 64; Kilian 2026-12-15 "fix the whole class"): a hand-off that orders a fix carries an
"Incident:" line (the case that was seen) and a "Class:" line (the general failure it is one case of), and the class is
wider than the incident: not empty, not the incident's own text, and not tied to the incident's one name or date.

Advisory since the check rebuild (Kilian card 2026-12-20: wording and process checks reach the session as a note; run.py
ADVISORY). It reads only hand-offs to the coordinator or another thread (message_coordinator, message_thread, send_message).
Tests: python3 plugins/thread-guard/hooks/test_class_check.py
"""
import json, re, sys

HANDOFF_TOOLS = ('mcp__hearthbot__message_coordinator', 'mcp__hearthbot__message_thread', 'mcp__claude-code-remote__send_message')
FIX_ORDER = re.compile(r'\b(?:please\s+)?(?:fix|fixes|fixing|repair|patch|correct)\b(?!\s+(?:is|was|has been|went)\s+(?:done|merged|in|live))',
                       re.I)
LINE = {k: re.compile(r'^\s*[-*]?\s*\**%s\**\s*:\s*(.*)$' % k, re.I | re.M) for k in ('Incident', 'Class')}
TICKER = re.compile(r'\b[A-Z]{2,5}\b')
DATE = re.compile(r'\b(?:20\d\d-\d\d-\d\d|\d{1,2}-\d{1,2}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2})\b')
GENERAL = re.compile(r'\b(?:any|every|all|each|across|whenever|names?|checks?|rounds?|models?|sessions?|posts?|cards?)\b', re.I)
NOT_TICKERS = {'ET', 'PR', 'PRS', 'OK', 'AND', 'THE', 'FOR', 'NOT', 'EPS', 'RULES', 'FY', 'USD', 'SEC', 'API', 'CSV', 'JSON'}


def _text(inp):
    return str((inp or {}).get('text') or (inp or {}).get('message') or '').replace('\u2019', "'")


def _norm(s): return re.sub(r'\W+', ' ', s).strip().lower()


def check(tool, inp):
    """A note (str) when a fix order lacks a whole-class pair, else None."""
    if tool not in HANDOFF_TOOLS: return None
    text = _text(inp)
    if not FIX_ORDER.search(text): return None
    head = 'FIX THE WHOLE CLASS (RULES 64; Kilian 2026-12-15): '
    inc, cls = (LINE[k].search(text) for k in ('Incident', 'Class'))
    if not inc or not cls:
        miss = ' and '.join(k for k, m in (('"Incident:"', inc), ('"Class:"', cls)) if not m)
        return head + f'this orders a fix but has no {miss} line. Add "Incident: <the case seen>" and "Class: <the general ' \
                      'failure it is one case of, across names, rounds or checks>" so the fix is scoped to the class.'
    i, c = inc.group(1).strip(), cls.group(1).strip()
    if not c: return head + 'the "Class:" line is empty. Name the general failure the incident is one case of.'
    if _norm(c) == _norm(i) or (_norm(i) and _norm(c) in _norm(i)):
        return head + f'the "Class:" line ("{c[:100]}") only repeats the incident. Name the general failure, wider than this one case.'
    tick = {t for t in TICKER.findall(c) if t not in NOT_TICKERS}
    if (tick or DATE.search(c)) and not GENERAL.search(c):
        return head + f'the "Class:" line ("{c[:100]}") is tied to one name or date. Name what it is a case of across names or rounds.'
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                   'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'class_check error: {e}\n')
