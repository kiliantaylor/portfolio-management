#!/usr/bin/env python3
"""PreToolUse hook: no standing rule without the code that enforces it (Kilian 2026-11-30, after a rule he had stated was
missed again: "don't let this happen again what do i need to do to force you to actually do stuff when i say it").

Refuses, with no override:
  1. an Edit/Write of valuation/RULES.md that adds or changes a numbered rule whose text names no check in [brackets]
     (a .py file or module.name that exists: valuation/, routines/, portfolio/, live/, or this repo's plugins/thread-guard/hooks/), unless
     Kilian's card already exempted that rule (valuation/data/rule_coverage.json no_check, with his card answer);
  2. an Edit/Write of project memory that adds a "## Kilian standing rules" bullet to MEMORY.md, or writes a `type: feedback`
     memory file, that neither cites a RULES.md rule that has a check ("RULES 30") nor names a [check: x.py];
  3. a Bash command that writes RULES.md or a memory file by other means (sed -i, redirect, tee, cp/mv, Python open(...,'w')),
     so 1 and 2 cannot be stepped around. Use Edit or Write.
  4. (2026-12-17, Kilian 12-16 "no why do i need to ask you to put stuff in code") the same for project memory written with the
     memory tools (mcp__memory__memory_write / memory_str_replace / memory_append), which is how every thread and the coordinator
     write memory: checks 1-3 only saw files on disk, so a rule could go into memory as a note with no code behind it. Any bullet
     added to MEMORY.md, in any section, that records a rule of Kilian's (his name with a date or card, plus never / always / must /
     every / before any / don't ...) must cite a checked RULES.md rule or name a [check: x.py]; so must a `type: feedback` file.
     The tools cannot show the old document, so a str_replace checks the bullets its new text adds, an append all it adds, and a
     whole-document write is compared with the document as this session last read or wrote it (PostToolUse keeps a copy of
     each memory_read result and applies each successful write, str_replace and append to it). With no copy (no read in this
     container) a whole-document write of the index is refused until the session reads it, which the write's version token
     needs anyway.
So a new rule lands together with its check: build the check first (or card Kilian when code cannot check it), then write
the rule citing it. The parsing is routines/rule_coverage.py in the project folder (same rules the nightly reports on);
when it cannot be loaded, edits of RULES.md and standing memory are refused (fail closed).
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_rule_check.py
"""
import importlib.util, json, os, re, sys

ROUTINES = os.environ.get('RULE_CHECK_ROUTINES_DIR', '/mnt/project-files/routines')
MEM_RX = re.compile(r'/memory/[^\s\'"]*\.md\b')
RULES_RX = re.compile(r'(?:^|/)valuation/RULES\.md\b')
WRITE_RX = re.compile(r'\bsed\b[^|;&]*\s-i|\bperl\b[^|;&]*\s-[a-z]*i|>>?\s*["\']?\S*(?:RULES\.md|/memory/\S*\.md)|\btee\b[^|;&]*(?:RULES\.md|/memory/)'
                      r'|\b(?:cp|mv|install|dd|truncate)\b[^|;&]*(?:RULES\.md|/memory/\S*\.md)\s*(?:$|[|;&])'
                      r'|open\([^)]*(?:RULES\.md|/memory/|MEMORY\.md|\bp\b|\bf\b)[^)]*,\s*["\'][wa]|\.write_text\(|\.write\(')
TARGET = r'(?:RULES\.md|MEMORY\.md|/memory/[^\s\'"]*\.md)'


def writes_rules(cmd):
    """The command writes RULES.md or a memory file itself: an in-place edit, redirect, tee, copy or move aimed at it, or Python
    that opens it (or a name bound to its path) for writing. A command that only mentions the file while writing something else
    (a test file, a script, /tmp) is not refused (Kilian 2026-12-17 "avoid false positives as much as false negatives")."""
    segs = re.split(r'[;&|\n]', cmd)
    for seg in segs:
        if re.search(r'\b(?:sed\b[^|;&]*\s-i|perl\b[^|;&]*\s-[a-z]*i)', seg) and re.search(TARGET, re.sub(r'\s#[^\'"]*$', '', seg)): return True
        if re.search(r'>>?\s*["\']?\S*' + TARGET, seg) or re.search(r'\btee\b[^|;&]*' + TARGET, seg): return True
        if re.search(r'\b(?:cp|mv|install|dd|truncate)\b.*' + TARGET + r'\S*\s*$', seg.strip()): return True
    names = set(re.findall(r'\b(\w+)\s*=\s*(?:Path\()?["\'][^"\'\n]*' + TARGET, cmd))
    path = r'(?:["\'][^"\'\n]*' + TARGET + r'[^"\'\n]*["\']' + (r'|\b(?:' + '|'.join(map(re.escape, names)) + r')\b' if names else '') + ')'
    if re.search(r'open\(\s*' + path + r'\s*,\s*["\'][wa]', cmd): return True
    if re.search(r'(?:Path\(\s*' + path + r'\s*\)|' + path + r')\.write_(?:text|bytes)\(', cmd): return True
    return False


MEM_TOOLS = ('mcp__memory__memory_write', 'mcp__memory__memory_str_replace', 'mcp__memory__memory_append')
KILIAN_RULE = re.compile(r'\bKilian\s+(?:card\s+)?\d{1,2}[-/]\d{1,2}\b|\(Kilian\b|\bKilian\s+20\d\d-\d\d-\d\d', re.I)
DIRECTIVE = re.compile(r"\b(?:never|always|must|every|don't|do not|no \w+ without|before (?:any|every|each|starting)|only (?:via|through|"
                       r"from|by)|refuse[sd]?|enforce[sd]?)\b", re.I)
DATED = re.compile(r'\b(\d{1,2})[-/](\d{1,2})\b')


def bullets(text):
    return [b.strip() for b in re.findall(r'(?ms)^\s*- (.*?)(?=^\s*- |^#|\Z)', text or '')]


def rule_bullet(b): return bool(KILIAN_RULE.search(b) and DIRECTIVE.search(b))


def recent(b, today=None):
    import datetime as dt
    today = today or dt.date.today()
    for mo, dd in DATED.findall(b):
        for y in (today.year, today.year - 1):
            try:
                if 0 <= (today - dt.date(y, int(mo), int(dd))).days <= 2: return True
            except ValueError: pass
    return False


MEMCACHE = os.environ.get('RULE_CHECK_MEMCACHE') or '/tmp/thread-guard-memcache'


def _cache_path(path): return os.path.join(MEMCACHE, re.sub(r'[^\w.-]', '_', path))


def cached(path):
    try: return open(_cache_path(path), encoding='utf-8').read()
    except OSError: return None


def _store(path, text):
    os.makedirs(MEMCACHE, exist_ok=True)
    open(_cache_path(path), 'w', encoding='utf-8').write(text)


def _resp_text(r):
    if isinstance(r, str): return r
    if isinstance(r, list): return '\n'.join(_resp_text(x) for x in r)
    if isinstance(r, dict):
        for k in ('text', 'content', 'result', 'output'):
            if k in r: return _resp_text(r[k])
    return ''


def remember(tool, inp, resp):
    """PostToolUse: keep this session's copy of each memory document current."""
    path = str(inp.get('path') or '')
    if not path.endswith('.md'): return
    text = _resp_text(resp)
    if tool == 'mcp__memory__memory_read':
        if text.strip() and not re.match(r'\s*(?:error|not found|no such)', text, re.I):
            _store(path, text.split('\n', 1)[1] if text.startswith('[') and '\n' in text else text)
        return
    if re.search(r'\b(?:error|refused|rejected|stale|conflict|not found)\b', text[:300], re.I): return
    if tool == 'mcp__memory__memory_write': _store(path, inp.get('content') or '')
    elif tool == 'mcp__memory__memory_str_replace':
        old, o = cached(path), inp.get('old_str') or ''
        if old is not None and o in old: _store(path, old.replace(o, inp.get('new_str') or '', 1))
    elif tool == 'mcp__memory__memory_append':
        old = cached(path)
        if old is not None: _store(path, old.rstrip('\n') + '\n' + (inp.get('content') or ''))


def memory_tool(tool, inp, m=None, today=None):
    path = str(inp.get('path') or '')
    if not path.endswith('.md'): return None
    prior = None
    if tool == 'mcp__memory__memory_str_replace': old, new = inp.get('old_str') or '', inp.get('new_str') or ''
    elif tool == 'mcp__memory__memory_write': prior = cached(path); old, new = prior or '', inp.get('content') or ''
    else: old, new = '', inp.get('content') or ''
    is_index = os.path.basename(path) == 'MEMORY.md'
    feedback = re.search(r'(?m)^\s*type:\s*feedback\b', new[:600])
    if not is_index and not feedback: return None
    if feedback and prior is not None and prior == new: return None
    if is_index:
        cand = [b for b in bullets(new) if b not in set(bullets(old)) and rule_bullet(b)]
        if tool == 'mcp__memory__memory_write' and prior is None:
            return ('RULE CHECK: read this memory index with memory_read before rewriting it whole, so the check can tell the rule '
                    'notes you add from the ones already there. Then send the same write again.')
        if not cand: return None
    try: m = m or rc()
    except Exception as e:
        return f'RULE CHECK: cannot load routines/rule_coverage.py ({e}); rule notes in project memory are refused until it loads.'
    cov = m.covered_ids()
    if is_index:
        bad = [f'"{b[:90]}": {why[0]}' for b in cand for ok, why in [m.memory_status(b, cov)] if not ok]
        if bad: return deny_text('RULE IN MEMORY WITHOUT A CHECK (Kilian 2026-12-16 "no why do i need to ask you to put stuff in '
                                 'code"): this memory edit records a rule of Kilian\'s that cites no checked RULES.md rule and names no '
                                 '[check: x.py]. A memory note is not enforcement:', bad,
                                 'Build the check now (a hook in the thread-guard plugin or a project check, with a test that shows it '
                                 'refusing), then cite it here as [check: x.py] or "RULES N". ' + TAIL)
        return None
    ok, why = m.memory_status(new, cov)
    if not ok: return deny_text('FEEDBACK MEMORY WITHOUT A CHECK: a feedback memory is a standing rule; this one:', [why[0]],
                                'Cite the checked RULES.md rule it falls under ("RULES 30"), or build the check first. ' + TAIL)
    return None


EXEMPT_CMD = re.compile(r'routines/memory_trim\.py|routines/rule_coverage\.py|project_rules\.py')


def rc():
    spec = importlib.util.spec_from_file_location('rule_coverage', os.path.join(ROUTINES, 'rule_coverage.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def new_text(tool, inp, path):
    try: old = open(path).read()
    except OSError: old = ''
    if tool == 'Write': return old, inp.get('content') or ''
    o, n = inp.get('old_string') or '', inp.get('new_string') or ''
    if not o: return old, old + n
    return old, (old.replace(o, n) if inp.get('replace_all') else old.replace(o, n, 1))


def deny_text(head, items, tail):
    return f'{head}\n' + '\n'.join(f'  - {x}' for x in items) + f'\n{tail}'


TAIL = ('Build the check first (a script, a test or a hook that refuses the breach), then write the rule naming it in [brackets]. '
        'If code cannot check it, post Kilian a decision card and record his answer in valuation/data/rule_coverage.json '
        'no_check {id: {card, option, decided_utc}}. No override (Kilian 2026-11-30: "what do i need to do to force you to '
        'actually do stuff when i say it").')


def check(tool, inp, m=None):
    if tool in MEM_TOOLS: return memory_tool(tool, inp, m)
    if tool in ('Edit', 'Write', 'MultiEdit'):
        path = str(inp.get('file_path') or '')
        is_rules, is_mem = bool(RULES_RX.search(path)), bool(MEM_RX.search(path))
        if not (is_rules or is_mem): return None
        try: m = m or rc()
        except Exception as e:
            return f'RULE CHECK: cannot load routines/rule_coverage.py ({e}); RULES.md and standing memory edits are refused until it loads.'
        old, new = new_text(tool, inp, path)
        if is_rules:
            exc = m.exceptions()
            bad = [f"rule {i}: {st['why']}" for i, t in m.changed_rules(old, new) for st in [m.rule_status(i, t, exc)] if not st['covered']]
            if bad: return deny_text('RULE WITHOUT A CHECK: this edit adds or changes a RULES.md rule that names no working check:', bad, TAIL)
            return None
        cov = m.covered_ids()
        if os.path.basename(path) == 'MEMORY.md':
            bad = [f'"{b[:90]}": {why[0]}' for b in m.new_standing(old, new) for ok, why in [m.memory_status(b, cov)] if not ok]
            if bad: return deny_text('STANDING RULE WITHOUT A CHECK: this edit adds a "Kilian standing rules" bullet that cites no '
                                     'checked RULES.md rule and names no [check: x.py]:', bad,
                                     'Put the rule in valuation/RULES.md with its check, then cite it here ("RULES 33"). ' + TAIL)
            return None
        if re.search(r'(?m)^\s*type:\s*feedback\b', new[:600]) and new != old:
            ok, why = m.memory_status(new, cov)
            if not ok: return deny_text('FEEDBACK MEMORY WITHOUT A CHECK: a feedback memory is a standing rule; this one:', [why[0]],
                                        'Cite the checked RULES.md rule it falls under ("RULES 30"), or add the rule to '
                                        'valuation/RULES.md with its check first. ' + TAIL)
        return None
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        if not (re.search(r'RULES\.md', cmd) or MEM_RX.search(cmd) or 'MEMORY.md' in cmd): return None
        if EXEMPT_CMD.search(cmd): return None
        if writes_rules(cmd):
            return ('RULE CHECK: this command looks like it writes valuation/RULES.md or a memory file outside Edit/Write, '
                    'which would skip the check that every new rule names its enforcing code. Use the Edit or Write tool. '
                    'Reading (cat, grep, git show/diff) is fine.')
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    if d.get('hook_event_name') == 'PostToolUse':
        if (d.get('tool_name') or '') in MEM_TOOLS + ('mcp__memory__memory_read',):
            remember(d.get('tool_name'), d.get('tool_input') or {}, d.get('tool_response'))
        return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e:
        sys.stderr.write(f'rule_check error: {e}\n')
