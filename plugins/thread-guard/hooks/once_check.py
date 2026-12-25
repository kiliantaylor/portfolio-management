#!/usr/bin/env python3
"""PreToolUse hook on Bash: a study, or a project test that takes over a minute, is started through valuation/once.py, which saves its output and result
files and hands them back when the same script is asked for again on the same code and inputs (Kilian 2026-12-25, about a job run again although its results
were saved: "c'mon man stop doing this i beg").

Refused, with the command to run instead: `python3 .../analyze_*.py`, and `python3 .../test_X.py` when usage/long_tests.json lists it (written each night by
routines/usage_report.py from the measured times). Every other command passes after one look at its words. The plugin's own tests keep their record themselves
(run_tests.py), and the full nightly refuses a repeat itself (valuation/saved_run.py).
Judged by what the command runs (shell_writes.executed), never by words in quoted or written text.
Tests: python3 plugins/thread-guard/hooks/test_once_check.py
"""
import json, os, re, sys

ROOT = os.environ.get('ONCE_ROOT', '/mnt/project-files')
ONCE = '/mnt/project-files/valuation/once.py'
QUICK = re.compile(r'(?:^|[^\w.-])(?:analyze_|test_)[\w-]*\.py\b')


def long_tests():
    try: return set(json.load(open(os.path.join(ROOT, 'usage', 'long_tests.json'))))
    except (OSError, ValueError, TypeError): return set()


def check(tool, inp, cwd=None):
    cmd = str(inp.get('command') or '')
    if tool != 'Bash' or not QUICK.search(cmd) or not os.path.exists(os.path.join(ROOT, 'valuation', 'once.py')): return None
    import shell_writes
    from study_design_check import STUDY
    listed = None
    for seg in shell_writes.executed(cmd, cwd)[0]:
        m = STUDY.match(seg)
        if not m: continue
        path, stem = m.group(1), m.group(2)
        if stem.startswith('test_'):
            if 'thread-guard' in path + (cwd or ''): continue
            listed = long_tests() if listed is None else listed
            if stem + '.py' not in listed: continue
        elif not stem.startswith('analyze_'): continue
        return (f'RUN IT THROUGH once.py (Kilian 2026-12-25, about a job run again although its results were saved: "c\'mon man stop doing this i beg"): put '
                f'`python3 {ONCE}` right before the python3 that starts {os.path.basename(path)}, the rest of the command unchanged: `python3 {ONCE} python3 {path} ...`. The first run is the '
                'same as before and is saved. The same script on the same code and inputs then hands back the saved output at once; anything changed, or a result file missing, runs.')
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('cwd') or os.getcwd())
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'once_check error: {e}\n')
