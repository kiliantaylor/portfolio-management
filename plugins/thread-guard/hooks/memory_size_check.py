#!/usr/bin/env python3
"""PreToolUse hook: project memory stays small at the moment it is written (Kilian 2026-12-17, after asking for a memory
trim again: "you need to trim memory again, i told you do this yourself i do not want to keep telling you to handle it",
"i mean all memory files").

Why here: the nightly trim (routines/memory_trim.py) only sees a listing (names, sizes, one-line previews), so it could
report a note over 4 KB but never stop it growing, and closed lines inside notes ("DONE 12-14: ...") piled up between
hand trims. This check sits at the earliest point a note can grow (RULES 55: earliest catch), on every memory_write,
memory_str_replace and memory_append, in every thread and the coordinator.

Refuses, with the reason and what to do:
  1. SIZE: a write that leaves a note over CAP bytes (4 KB; the index MEMORY.md over INDEX_CAP, 8 KB) AND larger than it was.
     A write that shrinks an oversized note is let through, so a note can be cut down in steps.
  2. CLOSED LINES: a write that adds a line whose first word is a closed marker in capitals (DONE, FINISHED, CLOSED,
     RESOLVED, MERGED, SUPERSEDED, WITHDRAWN), e.g. "- DONE 12-14: ...". Memory holds open state and standing rules only;
     git, reports and the round files keep history. Lines already in the note are not judged (the nightly trim's job), and
     the marker in the middle of a line ("the NVDA round is DONE except ...") is not refused, so ordinary prose passes.
The resulting text comes from the session's copy of each note kept by rule_check.py's PostToolUse (every memory_read and
successful write). A str_replace or append that grows a note this session has no copy of is refused once with "read it
first" (the tools' version token needs a read anyway); one that does not grow it passes.
Tests: python3 plugins/thread-guard/hooks/test_memory_size_check.py
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rule_check import cached, MEM_TOOLS  # same per-container copy of each note

CAP = 4096          # a topic note (Kilian 2026-11-23: notes stay under 4 KB; the loader cuts there)
INDEX_CAP = 8192    # MEMORY.md (memory_trim.INDEX_SOFT)
CLOSED = re.compile(r'^\s*(?:[-*]\s+)?(?:\*\*)?(DONE|FINISHED|CLOSED|RESOLVED|MERGED|SUPERSEDED|WITHDRAWN)\b(?!\s*(?:=|means))')


def size(t): return len((t or '').encode('utf-8'))


def result_text(tool, inp):
    """(old, new): the note before and after this call; old None when this session has no copy."""
    path = str(inp.get('path') or '')
    old = cached(path)
    if tool == 'mcp__memory__memory_write': return old, inp.get('content') or ''
    if old is None: return None, None
    if tool == 'mcp__memory__memory_str_replace':
        o = inp.get('old_str') or ''
        return old, (old.replace(o, inp.get('new_str') or '', 1) if o in old else old)
    return old, old.rstrip('\n') + '\n' + (inp.get('content') or '')


def added_lines(tool, inp, old):
    if tool == 'mcp__memory__memory_str_replace':
        before = set((inp.get('old_str') or '').splitlines())
        return [l for l in (inp.get('new_str') or '').splitlines() if l not in before]
    if tool == 'mcp__memory__memory_append': return (inp.get('content') or '').splitlines()
    have = set((old or '').splitlines())
    return [l for l in (inp.get('content') or '').splitlines() if l not in have]


def check(tool, inp):
    if tool not in MEM_TOOLS: return None
    path = str(inp.get('path') or '')
    if not path.endswith('.md'): return None
    name = os.path.basename(path)
    cap = INDEX_CAP if name == 'MEMORY.md' else CAP
    old, new = result_text(tool, inp)
    if new is None:
        grow = size(inp.get('content') if tool == 'mcp__memory__memory_append' else inp.get('new_str')) \
            - (0 if tool == 'mcp__memory__memory_append' else size(inp.get('old_str')))
        if grow > 0:
            return (f'MEMORY SIZE: this session has no copy of {name}, so the size this {tool.split("__")[-1]} leaves cannot be '
                    'checked. memory_read it first (its version token needs that anyway), then repeat the call.')
        new = None
    P = []
    if new is not None and size(new) > cap and (old is None or size(new) >= size(old)):
        P.append(f'{name} would be {size(new):,} bytes, over the {cap:,}-byte cap'
                 + (f' (it is {size(old):,} now)' if old is not None else '')
                 + '. Cut closed or finished lines first (git and the reports keep history); move long detail to '
                   'valuation/notes/memory_detail/<name>.md with a pointer line, or split off a narrower linked note.')
    bad = [l.strip()[:90] for l in added_lines(tool, inp, old) if CLOSED.match(l)]
    if bad:
        P.append('it adds closed lines, and memory holds open state and standing rules only: '
                 + '; '.join(f'"{b}"' for b in bad[:3])
                 + '. Drop the line (or the finished part of it); keep only what is still open or a rule that still binds.')
    if not P: return None
    return ('MEMORY TRIM AT WRITE (Kilian 2026-12-17 "i do not want to keep telling you to handle it"; RULES 33 housekeeping '
            'is automatic): ' + ' Also: '.join(P))


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    if d.get('hook_event_name') not in (None, 'PreToolUse'): return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e:
        sys.stderr.write(f'memory_size_check error: {e}\n')
