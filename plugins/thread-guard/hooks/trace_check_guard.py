#!/usr/bin/env python3
"""PreToolUse hook: source-trace reasons are judged by an independent checker, never by the thread that wrote them (RULES 7;
Kilian 2026-12-08 "no i need you to guarantee an actual reason is given").

valuation/source_trace.py refuses gate, finish and fix until every "unchanged" reason has an ok from a checker agent, read from
valuation/data/source_trace_checks/<U>_<SYM>_result*.json. This hook makes sure the thread cannot answer for itself:
  - a result file may be written only by a subagent (hook input has agent_id, or its transcript is under /subagents/);
  - the store (<U>_<SYM>.json) and the brief are written only by source_trace.py, so no Write / Edit of them by anyone;
  - a main-thread Bash command that writes into source_trace_checks (redirect, tee, cp, mv, sed -i, rm, or Python open(..., 'w'),
    json.dump, write_text; see shell_writes.py) is refused; reading passes, and so does a command that only names the folder
    while writing elsewhere (2026-12-21 false-block class);
  - a main-thread Write of any file whose content names source_trace_checks with a result file (a helper script) is refused.
Tests: python3 plugins/thread-guard/hooks/test_trace_check_guard.py
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shell_writes

DIR = 'source_trace_checks'
RESULT = re.compile(r'source_trace_checks/[^\s\'"]*_result[^\s\'"]*\.json|_result_?\d*\.json')
HOME = '/mnt/project-files/valuation/data/' + DIR
PROBES = ('/mnt/project-files/valuation/data/' + DIR + '/2026-01-01_X.json',)
WHY = ('TRACE CHECK (RULES 7, Kilian 12-08 "guarantee an actual reason is given"): source-trace reasons are judged by an '
       'independent checker agent, never by the thread that wrote them. ')


def there(p): return HOME in p or not p.startswith('/') and DIR in p  # a scratch folder of the same name is not the store


def check(tool, ti, sub=False, cwd=None):
    if not isinstance(ti, dict): return None
    if tool == 'Bash':
        c = str(ti.get('command') or '')
        if not sub and shell_writes.writes_to(c, there, needles=(DIR,), probes=PROBES, cwd=cwd):  # a real write, not a mention (12-21)
            return WHY + 'Launch a checker subagent on the brief source_trace.py wrote; it writes the result file. Read the files freely.'
        return None
    if tool not in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'): return None
    p = str(ti.get('file_path') or ti.get('notebook_path') or '')
    if DIR in p:
        if RESULT.search(p) and sub: return None
        if RESULT.search(p): return WHY + 'Only a checker subagent writes a result file. Launch one on the brief.'
        return WHY + 'The store and the brief are written by source_trace.py only.'
    body = str(ti.get('content') or ti.get('new_string') or '') + ''.join(str(e.get('new_string') or '') for e in ti.get('edits') or [] if isinstance(e, dict))
    if not sub and DIR in body and ('_result' in body or 'checked' in body) \
            and shell_writes.code_writes_to(body, there, needles=(DIR,), probes=PROBES):  # writes there, not a mention (12-21)
        return WHY + 'A script that writes checker results or the store is refused; launch a checker subagent on the brief.'
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    sub = bool(d.get('agent_id')) or '/subagents/' in str(d.get('transcript_path') or '')
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, sub, d.get('cwd'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                   'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'trace_check_guard error: {e}\n')
