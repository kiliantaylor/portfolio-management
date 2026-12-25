#!/usr/bin/env python3
"""NO REFUSAL THROWS CODE AWAY (Kilian 2026-12-25: "IT THREW AWAY CODE BECAUSE OF WHAT YOU WROTE TO STOP DOING THAT???????"). A refused call is
never carried out, so the file text in it was lost: that night 48 KB of code was written out three times. This is no check and refuses nothing.
  keep(ev)          run.py calls it for each refused call. It saves the file text of a Write, an Edit, a NotebookEdit or a Bash command (each
                    heredoc; a command of several lines without one is saved whole) and returns the words that tell where it is and how to use it.
  saves_file(...)   is this call nothing but saving a file? The status checks (answer_first.py, helper_watch.py) let those through.
The copies lie beside the session record, not in it: the record is closed to edits, and a copy is there to be edited.
Tests: python3 plugins/thread-guard/hooks/test_kept_call.py
"""
import hashlib, os, re, shlex
import session_log, shell_writes

FILE_TOOLS = ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')
WRITERS = ('cat', 'tee', 'mkdir', 'cd')   # a command made of these alone, with a heredoc, only saves files
SPLIT = re.compile(r'&&|\|\||[;|&\n]')
TARGET = re.compile(r'(?:>>?\|?|\btee(?:\s+-a)?)\s*([^\s;&|<>()]+)')
SWAP = "import sys; p, o, n = sys.argv[1:]; s, o, n = (open(x, newline='').read() for x in (p, o, n)); assert {test}, 'the old text is not there once'; open(p, 'w', newline='').write(s.replace(o, n))"


def folder(ev): return os.path.join(os.path.dirname(os.path.abspath(session_log.LOG_DIR)), 'thread-guard-kept', session_log._sid(ev))


def save(ev, text, name):
    """The path of a file with exactly this text; the same text and name always give the same file."""
    d = folder(ev); os.makedirs(d, exist_ok=True)
    p = os.path.join(d, hashlib.sha256(text.encode('utf-8', 'surrogatepass')).hexdigest()[:8] + '_' + (session_log._clean(os.path.basename(name)) or 'text'))
    with open(p, 'w', encoding='utf-8', errors='surrogatepass', newline='') as f: f.write(text)
    return p


def heredocs(cmd):
    """[(the shell line, text)] of each heredoc in a command, the text as a file would hold it."""
    return [(line, b + '\n' if b else '') for line, bodies, _ in shell_writes.read_shell(cmd)[0] for b in bodies]


def saves_file(tool, inp):
    if tool in FILE_TOOLS: return True
    cmd = str((inp or {}).get('command') or '') if tool == 'Bash' else ''
    if '<<' not in cmd: return False
    lines = shell_writes.read_shell(cmd)[0]
    if not any(b for _, b, _ in lines) or any(subs for _, _, subs in lines): return False
    return all(p.split()[0] in WRITERS for line, _, _ in lines for p in SPLIT.split(line) if p.strip())


def _bash(ev, cmd):
    docs, out = heredocs(cmd), []
    for line, text in docs:
        t = [x for x in TARGET.findall(line) if x != '/dev/null'] if sum(l == line for l, _ in docs) == 1 else []
        p = save(ev, text, t[0] if t else 'heredoc')
        out.append(f'{p} (the text for {t[0]})' if t else f'{p} (the text given to: {" ".join(line.split())[:80]})')
    if docs:
        fills = any(not (m.group(2) or m.group(0).lstrip('<- \t').startswith('\\')) for m in shell_writes.HEREDOC.finditer(cmd)) and any(re.search(r'[$`\\]', t) for _, t in docs)
        return out, 'copy it with cp, or run it from there' + ('. A heredoc whose end word has no quotes is saved before the shell fills in its $ and ` parts' if fills else '')
    if '\n' in cmd.strip(): return [save(ev, cmd, 'command.sh') + ' (the whole command)'], 'take the text from there'
    return [], ''


def keep(ev):
    """What to add to the refusal of this call; '' when the call holds no file text."""
    tool, inp = str(ev.get('tool_name') or ''), ev.get('tool_input') or {}
    q = lambda *a: ' '.join(shlex.quote(str(x)) for x in a)
    if tool == 'Bash': files, how = _bash(ev, str(inp.get('command') or ''))
    elif tool == 'Write':
        to = str(inp.get('file_path') or '')
        files = [save(ev, str(inp.get('content') or ''), to)]; how = q('cp', files[0], to)
    elif tool == 'NotebookEdit':
        files, how = [save(ev, str(inp.get('new_source') or ''), 'cell')], 'take the cell from there'
    elif tool in ('Edit', 'MultiEdit'):
        to, files, cmds = str(inp.get('file_path') or ''), [], []
        for e in inp.get('edits') or [inp]:
            old, new = (save(ev, str(e.get(k) or ''), k[:3] + '_' + os.path.basename(to)) for k in ('old_string', 'new_string'))
            files.append(f'{new} (the text it replaces: {old})')
            cmds.append(q('python3', '-c', SWAP.format(test='o in s' if e.get('replace_all') else 's.count(o) == 1'), to, old, new))
        how = ' && '.join(cmds)
    else: return ''
    if not files: return ''
    return ('\n\nNOTHING IS LOST: what this call was to save is on disk. DO NOT WRITE IT OUT AGAIN. First do what the refusal asks; if the text itself is '
            'at fault, change only that part, in the saved copy. Then use the copy.\nSaved: ' + '\n       '.join(files) + '\nUse it: ' + how)
