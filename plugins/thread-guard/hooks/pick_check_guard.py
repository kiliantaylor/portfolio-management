#!/usr/bin/env python3
"""PreToolUse hook: rows changed after the last gate round are re-checked against their sources before finish (RULES 49).

A Bash segment that runs `name_update.py finish U SYM` or `name_update.py fix U SYM ...` is refused while
valuation/pick_check.py check U SYM reports a problem: a card pick (or a later fix or edit) whose quarter path moves against a
dated statement in the row's text, a gated date deleted, a changed row with no checker result for its current values, or a
checker verdict of contradicts / unsupported that no decided card carrying its pick_check id has closed. The same check refuses
inside name_update.py; this hook stops it before the engine runs, in threads where repo hooks do not fire. No override.
A `fix` is checked on the round as the fix will leave it (2026-12-16, INTC 11-24 DCAI seam: checking the round before the build
refused every fix that resolves an open contradiction, the very fix the refusal asks for): the round is copied to a temporary
run root, the fix's build script(s) run on the copy, and pick_check.py check runs there (VAL_RUN_ROOT). A build that fails on the
copy is refused like a failing check. name_update.py's own pick_check.refuse still runs on the real round after the build.
Tests: python3 plugins/thread-guard/hooks/test_pick_check_guard.py
"""
import json, os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from model_work_check import RUN, segments

VAL = os.environ.get('PICK_CHECK_VAL_DIR', os.environ.get('MODEL_FREEZE_VAL_DIR', '/mnt/project-files/valuation'))
FIN = re.compile(RUN + r'name_update\.py\s+(finish|fix)\s+(\d{4}-\d\d-\d\d|\S+)\s+([A-Za-z.]{1,6})\b(?:\s+([^\s;&|]+))?')


def targets(cmd):
    """[(step, U, SYM)] finish / fix runs in a Bash command."""
    out = []
    for seg in segments(cmd or ''):
        m = FIN.match(seg)
        if m: out.append((m.group(1), m.group(2), m.group(3).upper(), m.group(4) if m.group(1) == 'fix' else None))
    return out


def check(tool, inp, run=None):
    if tool != 'Bash': return None
    T = targets(inp.get('command'))
    if not T: return None
    run = run or _run
    for step, U, s, build in T:
        try: r = run(U, s, build)
        except Exception as e: return f'PICK RE-CHECK (RULES 49): pick_check.py check {U} {s} could not run ({type(e).__name__}); fix that before {step}.'
        if r.returncode:
            return (f'PICK RE-CHECK (RULES 49): {s} {U} {step} refused: rows changed after the last gate round are not re-checked '
                    f'against their sources, or contradict them.\n{(r.stdout or r.stderr)[-2500:]}\nRun python3 {VAL}/pick_check.py brief {U} {s}, '
                    'one checker agent on gate/brief_pick_check.md, then pick_check.py record. A hit that is no choice for Kilian (the '
                    'booked fix rebuilt from filed data, or a sized sweep booking its middle, no option over 5%, no method change) you '
                    f'close yourself: python3 {VAL}/pick_check.py close {U} {s} N --basis filed|sweep --pick LABEL --why EVIDENCE, and tell '
                    'him in one plain-English line what was booked and why; no card. Card any other contradiction to Kilian, its '
                    '"pick_check" id recorded in supervisor.json judgment_calls_for_kilian and the card text in plain English with no '
                    'id (RULES 52); never fix it silently. No override.')
    return None


def _run(U, s, build=None):
    """pick_check.py check U s; for a fix, on a temporary copy of the round with the build(s) applied."""
    cmd = [sys.executable, os.path.join(VAL, 'pick_check.py'), 'check', U, s]
    if not build: return subprocess.run(cmd, cwd=VAL, capture_output=True, text=True, timeout=90)
    root = os.environ.get('VAL_RUN_ROOT', os.path.join(VAL, 'runs')); rd = os.path.realpath(os.path.join(root, U, s))
    tmp = tempfile.mkdtemp(prefix='pickguard_')
    try:
        cp = os.path.join(tmp, U, s)
        shutil.copytree(rd, cp, ignore=shutil.ignore_patterns('*.xlsx', 'sources', 'round1'))
        for b in [x for x in build.split(',') if x]:
            rel = os.path.relpath(os.path.realpath(b if os.path.isabs(b) else os.path.join(VAL, b)), rd)
            if rel.startswith('..'): return subprocess.CompletedProcess(cmd, 1, f'build {b} is not inside the round {U} {s}', '')
            r = subprocess.run([sys.executable, os.path.join(cp, rel)], cwd=os.path.dirname(os.path.join(cp, rel)), capture_output=True,
                               text=True, timeout=120, env=dict(os.environ, PYTHONPATH=VAL))
            if r.returncode: return subprocess.CompletedProcess(cmd, 1, f'build {b} failed on a copy of the round:\n{(r.stderr or r.stdout)[-1500:]}', '')
        return subprocess.run(cmd, cwd=VAL, capture_output=True, text=True, timeout=90, env=dict(os.environ, VAL_RUN_ROOT=tmp))
    finally: shutil.rmtree(tmp, ignore_errors=True)  # the temporary copy only


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'pick_check_guard error: {e}\n')
