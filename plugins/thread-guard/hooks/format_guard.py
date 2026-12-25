#!/usr/bin/env python3
"""Format-preserving edits, caught as early as code can see them (RULES 58; Kilian card 2026-12-15 'Every file, enforced at
commit', then "if it's possible to enforce it even before commit do that instead" and "i always want to catch and stop your
mistakes as early as possible"). Cause: an XEL purge script loaded whole data files and wrote them back out, turning CRLF into LF
and re-indenting JSON (~97,000 changed lines in git for 296 real ones).

PreToolUse on Bash: a command that writes a project file in bulk (json.dump, .write(, write_text, to_csv, sed -i, a > redirect)
gets a reminder before it runs: keep line endings, indent and key order; read and write bytes; replace rows in place.
PostToolUse on Bash / Write / Edit / NotebookEdit: every project file the call named (a Write/Edit file_path; paths in the command;
paths quoted inside a script the command runs) is compared with HEAD by /mnt/project-files/valuation/format_check.py, and any
formatting-only change is reported back at once (decision block) so it is undone before anything else. The commit layer
(routines/precommit.py via safe_commit.py) refuses what slips past.
Tests: python3 plugins/thread-guard/hooks/test_format_guard.py
"""
import json, os, re, sys

ROOTS = ('/mnt/project-files', '/mnt/attach/project-files')
VAL = '/mnt/project-files/valuation'
QUOTED = re.compile(r'''['"]((?:[\w.-]+/)*[\w.-]+\.(?:json|jsonl|csv|md|py|txt|yml|yaml|html|tsv))['"]''')
SCRIPT = re.compile(r'\bpython3?\s+(?:-\w+\s+)*([\w./~-]+\.py)\b')
WRITES = re.compile(r'json\.dump\(|\.write\(|write_text\(|write_bytes\(|to_csv\(|\bsed\s+-i\b|open\([^)]*[\'"][wa]b?\+?[\'"]|(?<![<>&\d])>\s*[\w/.~$"]')
MAX_FILES = 25


def _norm(p):
    p = os.path.normpath(p)
    for r in ROOTS[1:]:
        if p.startswith(r): p = ROOTS[0] + p[len(r):]
    return p


def _in_project(p): return _norm(p).startswith(ROOTS[0] + '/') and '/.git/' not in p


def candidates(tool, inp, cwd=''):
    """Project files a tool call named (absolute, normalised, existing), at most MAX_FILES."""
    out = []
    def add(p):
        p = _norm(p)
        if _in_project(p) and os.path.isfile(p) and p not in out: out.append(p)
    if tool in ('Write', 'Edit', 'NotebookEdit', 'MultiEdit'):
        fp = inp.get('file_path') or inp.get('notebook_path') or ''
        if fp: add(fp if os.path.isabs(fp) else os.path.join(cwd, fp))
        return out[:MAX_FILES]
    if tool != 'Bash': return out
    cmd = str(inp.get('command') or '')
    texts = [cmd]
    bases = [cwd] if cwd else []
    for m in re.finditer(r'\bcd\s+([^\s;&|]+)', cmd): bases.append(m.group(1))
    for m in SCRIPT.finditer(cmd):
        s = m.group(1)
        for b in [''] + bases:
            sp = s if os.path.isabs(s) else os.path.join(b, s)
            try: texts.append(open(os.path.expanduser(sp)).read()[:400_000]); break
            except OSError: continue
    absrx = re.compile('(?:' + '|'.join(re.escape(r) for r in ROOTS) + r')/[\w./~+-]+')
    for t in texts:
        for m in absrx.finditer(t): add(m.group(0).rstrip('.,);:\'"'))
        if any(_in_project(b) for b in bases) or any(r in t for r in ROOTS) or 'project-files' in t:
            for m in QUOTED.finditer(t):
                rel = m.group(1)
                for b in [x for x in bases if _in_project(x)] + [VAL, ROOTS[0]]:
                    add(os.path.join(b, rel))
    return out[:MAX_FILES]


def _fc():
    if VAL not in sys.path: sys.path.insert(0, VAL)
    import format_check
    return format_check


def post_problems(tool, inp, cwd='', fc=None):
    fc = fc or _fc()
    P, ps = [], candidates(tool, inp, cwd)
    old = fc.heads(ps) if ps and hasattr(fc, 'heads') else {p: fc.head_bytes(p) for p in ps}   # an older project copy has no heads
    for p in ps:
        try: new = open(p, 'rb').read()
        except OSError: continue
        P += fc.problems(os.path.relpath(p, ROOTS[0]), old[p], new)
    return P


def pre_note(tool, inp):
    if tool != 'Bash': return None
    cmd = str(inp.get('command') or '')
    if not ('project-files' in cmd or any(_in_project(m.group(1)) for m in re.finditer(r'\bcd\s+([^\s;&|]+)', cmd))): return None
    if not WRITES.search(cmd) and not SCRIPT.search(cmd): return None
    return ('FORMAT (RULES 58): if this writes a project file, change only the lines you mean to: keep its line endings (CRLF '
            'stays CRLF), final newline, indent and JSON key order. Read and write bytes and replace rows in place; never load '
            'a whole file and dump it back with default settings. The file is re-checked against HEAD right after this runs.')


def main():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    tool, inp = ev.get('tool_name') or '', ev.get('tool_input') or {}
    name = ev.get('hook_event_name')
    if name == 'PreToolUse':
        n = pre_note(tool, inp)
        if n: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': n}}))
        return
    if name == 'PostToolUse':
        try: P = post_problems(tool, inp, ev.get('cwd') or '')
        except ImportError: return
        if P:
            msg = ('FORMAT-ONLY CHANGES (RULES 58, Kilian card 2026-12-15): undo them now, before anything else, so only the lines '
                   'you meant to change differ from HEAD:\n- ' + '\n- '.join(P[:12]))
            print(json.dumps({'decision': 'block', 'reason': msg,
                              'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': msg}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'format_guard error: {e}\n')
