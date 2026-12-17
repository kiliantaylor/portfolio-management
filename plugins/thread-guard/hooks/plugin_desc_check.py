#!/usr/bin/env python3
"""PreToolUse hook: thread-guard's plugin.json description never grows (Kilian 2026-12-07: "you made the description longer
again don't do that for subsequent versions").

Refused: a Write or Edit of thread-guard/.claude-plugin/plugin.json whose new description is longer than the one on disk
(or the file no longer parses), and any Bash command that writes that file (redirect, tee, sed -i, json.dump, write_text,
open(..., 'w')), since its result cannot be checked before it runs: bump the version with Edit instead. Only a write that
targets the file counts: reads (cat, grep, git show), git add/commit and merges pass (false blocks 12-17).
Tests: python3 plugins/thread-guard/hooks/test_plugin_desc_check.py
"""
import json, re, sys

PATH = re.compile(r'thread-guard/\.claude-plugin/plugin\.json')
TARGET = r'[\'"]?[^\s;&|\'"]*thread-guard/\.claude-plugin/plugin\.json'
# a shell write aimed at the file: redirect into it, tee it, or sed -i it (checked per command segment)
SHELL_WRITE = re.compile(r'(?<![0-9&<>-])>>?\s*' + TARGET + r'|\btee\b[^;&|\n]*' + TARGET + r'|\bsed\s+(-\w*\s+)*-i[^;&|\n]*' + TARGET)
# a script write in the same segment as the file's path (python -c / heredoc)
SCRIPT_WRITE = re.compile(r'json\.dump\(|write_text\(|\.write\(|open\([^)]*,\s*[\'"][wa]')


# a quoted string inside a heredoc script that itself holds a command or code ("sed -i ... plugin.json" as a test case in a
# Python list) is data the script passes around, not a write (12-17 replay: a script feeding sample commands to this check)
CMDISH = re.compile(r'\bsed\s+(?:-\w+\s+)*-i|\btee\b|>\s*[\'"]?\S*plugin\.json|\bpython3?\s+-|<<|\bjq\b|open\(|json\.dump|write_text\(|\.write\(')
QUOTED = re.compile(r"""(['"])((?:\\.|(?!\1).)*?)\1""", re.S)
HEREDOC = re.compile(r"(<<-?\s*['\"]?(\w+)['\"]?\n)(.*?)(\n\2\b)", re.S)


def _data_out(c):
    """The command with quoted command/code strings inside heredoc bodies blanked."""
    return HEREDOC.sub(lambda m: m.group(1) + QUOTED.sub(lambda q: '""' if CMDISH.search(q.group(2)) else q.group(0), m.group(3))
                       + m.group(4), c)


def bash_writes(c):
    c = _data_out(c)
    if SHELL_WRITE.search(c): return True
    for seg in re.split(r';|&&|\|\||\|', c):
        if PATH.search(seg) and SCRIPT_WRITE.search(seg): return True
    # a heredoc script (python3 - <<EOF ... EOF) that names the file and writes
    for body in re.findall(r"<<-?\s*['\"]?(\w+)['\"]?\n(.*?)\n\1\b", c, re.S):
        if PATH.search(body[1]) and SCRIPT_WRITE.search(body[1]): return True
    return False


def desc(text):
    try: return str((json.loads(text) or {}).get('description') or '')
    except (ValueError, AttributeError): return None


def check(tool, ti, read=lambda p: open(p).read()):
    if not isinstance(ti, dict): return None
    if tool == 'Bash':
        c = str(ti.get('command') or '')
        if PATH.search(c) and bash_writes(c):
            return 'plugin.json: change it with Edit, not Bash, so the description length is checked.'
        return None
    p = str(ti.get('file_path') or '')
    if tool not in ('Write', 'Edit', 'MultiEdit') or not PATH.search(p): return None
    try: old = read(p)
    except OSError: old = ''
    if tool == 'Write': new = str(ti.get('content') or '')
    else:
        new = old
        for e in ([ti] if tool == 'Edit' else ti.get('edits') or []):
            new = new.replace(str(e.get('old_string') or ''), str(e.get('new_string') or ''), 1)
    d_old, d_new = desc(old), desc(new)
    if d_new is None: return 'plugin.json: the edit leaves it unparseable.'
    if d_old is not None and len(d_new) > len(d_old):
        return f'plugin.json description would grow {len(d_old)} -> {len(d_new)} chars. Keep it at or under {len(d_old)} (Kilian 12-07).'
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                   'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'plugin_desc_check error: {e}\n')
