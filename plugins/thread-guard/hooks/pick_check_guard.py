#!/usr/bin/env python3
"""PreToolUse hook: rows changed after the last gate round are re-checked against their sources before finish (RULES 49).

A Bash segment that runs `name_update.py finish U SYM` is refused while valuation/pick_check.py check U SYM reports a problem: a
card pick (or a later fix or edit) whose quarter path moves against a dated statement in the row's text, a gated date deleted, a
changed row with no checker result for its current values, or a checker verdict of contradicts / unsupported that no decided card
carrying its pick_check id has closed. The same check refuses inside name_update.py; this hook stops it before the engine runs, in
threads where repo hooks do not fire. No override.
`fix` is not checked here (2026-12-22): this looked at the whole round, so a narrow fix was refused over rows it did not change
(10 of 19 live rounds had some). name_update.py fix judges the rows the fix changes, and undoes the build before the engine.
The text of a here-document counts only when a shell runs it: a test file being written that names the command is not a run of it.
Tests: python3 plugins/thread-guard/hooks/test_pick_check_guard.py
"""
import json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shell_writes
from model_work_check import RUN, segments

VAL = os.environ.get('PICK_CHECK_VAL_DIR', os.environ.get('MODEL_FREEZE_VAL_DIR', '/mnt/project-files/valuation'))
FIN = re.compile(RUN + r'name_update\.py\s+finish\s+(\d{4}-\d\d-\d\d|\S+)\s+([A-Za-z.]{1,6})\b')


def targets(cmd):
    """[(U, SYM)] finish runs in a Bash command."""
    out = []
    try: parts = [t for ln, bodies, subs in shell_writes.read_shell(cmd or '')[0]
                  for t in [ln, *map(str, subs)] + ([str(x) for x in bodies] if re.search(r'(?:^|[\s;&|/])(?:ba|z|da)?sh\b', ln) else [])]
    except Exception: parts = [cmd or '']
    parts += [x[1] for x in re.findall(r'\b(?:ba|z|da)?sh\s+(?:-\w+\s+)*-\w*c\s+(["\'])(.*?)\1', cmd or '', re.S)]  # the quoted script of sh -c
    for seg in (s for t in parts for s in segments(t)):
        m = FIN.match(seg)
        if m: out.append((m.group(1), m.group(2).upper()))
    return out


def check(tool, inp, run=None):
    if tool != 'Bash': return None
    T = targets(inp.get('command'))
    if not T: return None
    run = run or _run
    for U, s in T:
        try: r = run(U, s)
        except Exception as e: return f'PICK RE-CHECK (RULES 49): pick_check.py check {U} {s} could not run ({type(e).__name__}); fix that before finish.'
        if r.returncode:
            return (f'PICK RE-CHECK (RULES 49): {s} {U} finish refused: rows changed after the last gate round are not re-checked '
                    f'against their sources, or contradict them.\n{(r.stdout or r.stderr)[-2500:]}\nRun python3 {VAL}/pick_check.py brief {U} {s}, '
                    'one checker agent on gate/brief_pick_check.md, then pick_check.py record. A hit that is no choice for Kilian (the '
                    'booked fix rebuilt from filed data, or a sized sweep booking its middle, no option over 5%, no method change) you '
                    f'close yourself: python3 {VAL}/pick_check.py close {U} {s} N --basis filed|sweep --pick LABEL --why EVIDENCE, and tell '
                    'him in one plain-English line what was booked and why; no card. Card any other contradiction to Kilian, its '
                    '"pick_check" id recorded in supervisor.json judgment_calls_for_kilian and the card text in plain English with no '
                    'id (RULES 52); never fix it silently. No override.')
    return None


def _run(U, s):
    return subprocess.run([sys.executable, os.path.join(VAL, 'pick_check.py'), 'check', U, s], cwd=VAL, capture_output=True, text=True, timeout=90)


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'pick_check_guard error: {e}\n')
