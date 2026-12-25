#!/usr/bin/env python3
"""PreToolUse hook on Bash: a study or scratch script, or a project test that takes over a minute, is started through valuation/once.py, which saves its
output and result files and hands them back when the same script is asked for again on the same code and inputs (Kilian 2026-12-25, about a job run again
although its results were saved: "c'mon man stop doing this i beg"). once.py also saves the result of every function of the script with a label
(when built, date and random seed, inputs, settings, code) and loads it by itself when the label is the same: valuation/keep.py (Kilian 2026-12-25, about a factor model rebuilt because another setting changed: "I MEAN THE THING THAT STOPS YOU THROWING
STUFF AWAY"; and of a version that let the first run lose it: "doesn't this still allow stuff to be thrown away"; "just clearly label shit").

NOTHING IS REFUSED IN A THREAD ON HIS ORDER (his_order.py; Kilian 2026-12-25 "MAKE MY SHIT AUTOMATIC"): the command goes through as written, and once_start.py
restarts the script through once.py by itself; where that cannot be set up, and for the two cases below, the text comes along as a note.
Sent through once.py: a script in a study folder (study_design_check.DIR: audit, adhoc, risk, wrds, backtests), any analyze_ script, a
script of one's own under /tmp (a copy of the project's own programs or of this plugin is not one), and a test_ script when usage/long_tests.json lists it
(written each night by routines/usage_report.py from the measured times). Python typed into the command itself (-c, or a heredoc) can't be recorded, so a note
asks to put it in a file when the call is meant to run long: in the background, or with more than the usual two minutes. Every other command passes after one look at its words. The plugin's own tests keep their record themselves
(run_tests.py), and the full nightly refuses a repeat itself (valuation/saved_run.py).
Also noted: starting a script with another store or time limit, which leaves the saved results out of sight (Kilian 2026-12-25, about a model deleted and
built again as a test: "I CANT SAVE YOU FROM YOURSELF"). Deleting them is refused by data_delete_check.py.
Judged by what the command runs (shell_writes.executed), never by words in quoted or written text.
Tests: python3 plugins/thread-guard/hooks/test_once_check.py
"""
import json, os, re, sys

ROOT = os.environ.get('ONCE_ROOT', '/mnt/project-files')
ONCE = '/mnt/project-files/valuation/once.py'
QUICK = re.compile(r'\bpython[\d.]*\s[^|;&\n]*\.py\b')
INLINE = re.compile(r'python[\d.]*(?:\s+-[uBEOsSIPX]+)*(?:\s+-c\b|\s+-(?=\s|$)|\s*$)')
USUAL_MS = 120000   # source: the Bash tool's own default time limit
PROGRAM = re.compile(r'/(?:valuation|routines|plugins|thread-guard|hooks|live_build|message_search|live|site-packages)/')   # the project's own programs, also in a copy


def long_tests():
    try: return set(json.load(open(os.path.join(ROOT, 'usage', 'long_tests.json'))))
    except (OSError, ValueError, TypeError): return set()


def mine(path, stem, cwd):
    """A study script or a scratch script: something a thread wrote to work a question out."""
    from study_design_check import DIR
    p = os.path.normpath(os.path.join(cwd or '/', path))
    if 'thread-guard' in p: return False
    return bool(stem.startswith('analyze_') or DIR.search(p) or (p.startswith('/tmp/') and not PROGRAM.search(p)))


def sent(path, stem, cwd=None):
    """Does this script run through once.py?"""
    if stem.startswith('test_'): return 'thread-guard' not in path + (cwd or '') and stem + '.py' in long_tests()
    return stem not in ('once', 'keep') and mine(path, stem, cwd)


ONCE_RUN = re.compile(r'\bpython[\d.]*\s+(?:\S*/)?once\.py\s')
OTHER_STORE = re.compile(r'(?:^|[\s;&(])(?:KEEP_STORE|ONCE_STORE|ONCE_STEP_S|ONCE_LONG_S)=')


def check(tool, inp, cwd=None):
    cmd = str(inp.get('command') or '')
    if tool == 'Bash' and OTHER_STORE.search(cmd) and any(ONCE_RUN.search(str(x)) for x in __import__('shell_writes').executed(cmd, cwd)[0]):
        return ('KEEP TO THE ONE STORE (Kilian 2026-12-25: "THE THING THAT STOPS YOU THROWING STUFF AWAY"): with another store or time limit, results already saved are not found and are built again. '
                'Start it without that setting.')
    long = 'python' in cmd and (inp.get('run_in_background') or (isinstance(inp.get('timeout'), (int, float)) and inp['timeout'] > USUAL_MS))
    if tool != 'Bash' or not (long or QUICK.search(cmd)) or not os.path.exists(os.path.join(ROOT, 'valuation', 'once.py')): return None
    import shell_writes
    from study_design_check import STUDY
    for seg in shell_writes.executed(cmd, cwd)[0]:
        if long and INLINE.match(seg):
            return (f'PUT IT IN A FILE (Kilian 2026-12-25: "THE THING THAT STOPS YOU THROWING STUFF AWAY"): this call may run long, and what Python typed into the command builds is not saved. '
                    f'Write the program to a file and start it with `python3 {ONCE} python3 FILE.py ...`: what it builds is then saved with a label, and loaded by itself next time.')
        m = STUDY.match(seg)
        if not m: continue
        path, stem = m.group(1), m.group(2)
        if not sent(path, stem, getattr(seg, 'cwd', None) or cwd): continue
        return (f'RUN IT THROUGH once.py (Kilian 2026-12-25: "c\'mon man stop doing this i beg", "THE THING THAT STOPS YOU THROWING STUFF AWAY"): put '
                f'`python3 {ONCE}` right before the python3 that starts {os.path.basename(path)}, the rest of the command unchanged: `python3 {ONCE} python3 {path} ...`. The first run is the '
                'same as before and is saved. The same script on the same code and inputs then hands back the saved output at once; anything changed, or a result file missing, runs. '
                'Every result is saved with a label and loaded by itself when its own inputs, settings, code, date and random seed are the same, whatever other setting changed.')
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('cwd') or os.getcwd())
    if r and r.startswith('RUN IT THROUGH'):
        import his_order, once_start
        if his_order.of(d)[0] != 'none' and once_start.install(): return   # it goes through once.py by itself
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'once_check error: {e}\n')
