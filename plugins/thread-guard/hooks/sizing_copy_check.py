#!/usr/bin/env python3
"""PreToolUse hook on Bash: sizing dry runs use valuation/sizing_dry.py, never a copy of the project folder (Kilian 2026-12-01,
after a thread copied the folder to scratch for a slow dry run of the sizing instead of the 5-second sizing_dry.py:
"don't let this happen ever again"; RULES 37).

Refused, no override:
  1. a recursive copy (cp -r/-R/-a/--recursive, rsync, tar c, ditto, git clone, git worktree add, shutil.copytree /
     copy_tree in inline Python) whose source is the project folder itself, a top-level folder of it (valuation/, live/,
     routines/, ...), valuation/runs, a whole day valuation/runs/D, valuation/data, or valuation/inpage;
  2. running a sizing script (allocate.py, review.py, vol_target.py, swap_test.py, fill_intake.py, tax_harvest.py,
     optimize.py, build_report.py) from a path outside the project folder, i.e. from a copy, however the copy was made.
The way to dry-run sizing: python3 /mnt/project-files/valuation/sizing_dry.py D [--set KEY=VALUE] [--x X] [--allocate]
[--live] [--diff]: every write goes to an overlay folder, nothing under the project folder changes, ~5 s for review.py.
Narrow copies (one file, one name's run folder) are not checked.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_sizing_copy_check.py
"""
import json, os, re, shlex, sys
import shell_writes

ROOTS = ('/mnt/project-files', '/mnt/attach/project-files')
SIZING = ('allocate', 'review', 'vol_target', 'swap_test', 'fill_intake', 'tax_harvest', 'optimize', 'build_report')
SIZING_RX = re.compile(r'(?:^|[\s\'"=/])((?:[\w.~-]*/)*(?:%s)\.py)\b' % '|'.join(SIZING))
COPY_CMD = re.compile(r'^(?:sudo\s+)?(?:cp|rsync|tar|ditto|git)\b')
BIG = re.compile(r'^(?:[^/]+|valuation/(?:runs|data|inpage)|valuation/runs/[^/]+)$')
PY_COPY = re.compile(r'(?:copytree|copy_tree)\s*\(\s*(?:[rbf]?["\'])([^"\']+)["\']')

MSG = ('SIZING DRY RUN = sizing_dry.py, NEVER A FOLDER COPY (Kilian 2026-12-01: "don\'t let this happen ever again"; RULES 37). '
       '{what} Use: python3 /mnt/project-files/valuation/sizing_dry.py D [--set KEY=VALUE ...] [--x X] [--allocate] [--live] '
       '[--diff]. It runs allocate.py/review.py on the live files in place, sends every write to an overlay folder and checks '
       'nothing under the project folder changed (~5 s for review.py). If it cannot do what you need, extend sizing_dry.py. No override.')


def rel(path, cwd):
    """Project-relative path ('' = the folder itself) or None when outside the project folder."""
    p = os.path.expanduser(path.rstrip('/') or '/')
    if not p.startswith('/'): p = os.path.join(cwd or '/', p)
    p = os.path.normpath(p)
    for r in ROOTS:
        if p == r: return ''
        if p.startswith(r + '/'): return p[len(r) + 1:]
    return None


def big(r): return r is not None and (r == '' or bool(BIG.match(r)))


def copy_sources(toks):
    """Path arguments of a recursive copy command that are its sources (all but the last), or []."""
    if not toks: return []
    t0 = toks[0] if toks[0] != 'sudo' else (toks[1] if len(toks) > 1 else '')
    args = toks[1:] if toks[0] != 'sudo' else toks[2:]
    flags = [a for a in args if a.startswith('-')]
    paths = [a for a in args if not a.startswith('-')]
    if t0 == 'cp':
        if not any(f in ('--recursive', '--archive') or (not f.startswith('--') and re.search(r'[rRa]', f)) for f in flags): return []
        return paths[:-1]
    if t0 in ('rsync', 'ditto'): return paths[:-1]
    if t0 == 'tar':
        if not (any('c' in f for f in flags if not f.startswith('--')) or (paths and re.fullmatch(r'[a-zA-Z]*c[a-zA-Z]*', paths[0]))): return []
        return paths
    if t0 == 'git' and paths[:1] == ['clone']: return paths[1:2]
    if t0 == 'git' and paths[:2] == ['worktree', 'add']: return ['.']
    return []


def check(tool, inp, cwd=None):
    if tool != 'Bash': return None
    cmd = str(inp.get('command') or '')
    did, code, _, _ = shell_writes.executed(cmd, cwd)
    for part in did:
        toks, here = part.args, part.cwd
        if COPY_CMD.match(part):
            for s in copy_sources(toks):
                if big(rel(s, here)):
                    return MSG.format(what=f'This command copies {s} (a whole project folder) to run on a copy.')
        for m in SIZING_RX.finditer(part):
            p = m.group(1)
            if '/' not in p: r = rel(p, here) if here else 'x'
            else: r = rel(p, here)
            if r is None and re.search(r'\bpython[\d.]*\b|^\./|\bexec\b', part):
                return MSG.format(what=f'This command runs {p} from outside the project folder, i.e. on a copy.')
    for m in PY_COPY.finditer('\n'.join(code)):
        if big(rel(m.group(1), cwd)):
            return MSG.format(what=f'This command copies {m.group(1)} (a whole project folder) with Python.')
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('cwd'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'sizing_copy_check error: {e}\n')
