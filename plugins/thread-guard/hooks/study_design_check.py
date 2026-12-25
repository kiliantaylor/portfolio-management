#!/usr/bin/env python3
"""PreToolUse hook: a study's design is stated in chat before the study runs (RULES 44, with RULES 31 say it first).

A Bash segment that RUNS a study script (python on a .py under audit/, adhoc/, risk/, wrds/ or a *backtest*/ folder, or any
analyze_*.py; not test_*.py) is refused in a project thread unless an earlier chat line (mcp__hearthbot__post_message) in this
session names the script (file name or stem) and carries the word "design", stating what the study tests, the prior findings it
builds on, its thresholds and their sources, and (for a book replay) how the book is sized. One such line covers later runs of
the same script. The design written into the script itself is checked at commit by the project's routines/study_design.py.
Sessions with no thread (no wake in the transcript) are not checked. Subagents read the parent's lines.
Tests: python3 plugins/thread-guard/hooks/test_study_design_check.py
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shell_writes
from model_work_check import RUN, _entries, POST

TAIL = r'(?:[^\s|;&<>\'"]*/)?'
STUDY = re.compile((RUN[:-len(TAIL)] if RUN.endswith(TAIL) else RUN) + r'((?:[^\s|;&<>\'"]*/)?([\w.-]+)\.py)(?![\w.])')
ONCE = re.compile(r'\bpython[\d.]*\s+\S*\bonce\.py\s+(?=python)')  # valuation/once.py runs the script named after it (once_check.py)
DIR = re.compile(r'(?:^|/)(?:audit|adhoc|risk|wrds|[\w-]*backtest[\w-]*)/')


def scripts(cmd, cwd=None):
    """Study scripts a Bash command runs: [(path, stem)]."""
    out = []
    for seg in shell_writes.executed(cmd, cwd)[0]:
        m = STUDY.match(ONCE.sub('', seg))
        if not m: continue
        path, stem = m.group(1), m.group(2)
        if stem.startswith('test_') or not (DIR.search(path) or stem.startswith('analyze_')): continue
        out.append((path, stem))
    return out


def posts(transcript):
    """(is a thread session, [text of every post_message so far])."""
    wake, out = False, []
    for e in _entries(transcript):
        m = e.get('message') or {}
        c = m.get('content')
        if e.get('type') == 'user' and not wake:
            t = c if isinstance(c, str) else ' '.join(str(x.get('text') or '') for x in c or [] if isinstance(x, dict) and x.get('type') == 'text')
            if '<wake' in t: wake = True
        if e.get('type') == 'assistant':
            out += [str((x.get('input') or {}).get('text') or '') for x in c or []
                    if isinstance(x, dict) and x.get('type') == 'tool_use' and x.get('name') == POST]
    return wake, out


def check(tool, inp, transcript, cwd=None):
    if tool != 'Bash': return None
    S = scripts(inp.get('command'), cwd)
    if not S: return None
    wake, lines = posts(transcript)
    if not wake: return None
    for path, stem in S:
        if not any(stem.lower() in l.lower() and re.search(r'\bdesign', l, re.I) for l in lines):
            return (f'STUDY DESIGN FIRST (RULES 44, 31): {os.path.basename(path)} is a study. Before it runs, post the design in chat '
                    f'with mcp__hearthbot__post_message, naming "{stem}" and the word "design": the question, the prior findings it '
                    'builds on (audit/*/report.md, memory notes, valuation/data/study_findings.json), every threshold with its '
                    'source or the sweep, and for a book replay how it sizes like live (allocate.py / sizing_dry.py) or Kilian\'s '
                    'card choosing the stand-in. Then run it.')
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path') or '', d.get('cwd'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'study_design_check error: {e}\n')
