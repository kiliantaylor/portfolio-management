#!/usr/bin/env python3
"""Known weak spots are fixed, not reported, in hand-offs between sessions too (Kilian 2026-12-17: "this btw is literally the
exact same request i just told you i wanted to stop making"). PreToolUse on the coordinator's briefs and relays and on threads'
messages to the coordinator or another session: a sentence that describes a weak spot in a check (a false block, or a gap it
lets through, however it is labelled) with no reason it cannot be designed out is refused, as wording_check refuses it in posts
to Kilian (wording_check.fixable_risks). Kilian's own cited words are skipped. No override.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_weak_spot_check.py
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wording_check as W
import cant_check
import cause_check

TOOLS = ('mcp__hearthbot__message_thread', 'mcp__hearthbot__message_coordinator', 'mcp__claude-code-remote__send_message',
         'mcp__hearthbot__start_thread', 'mcp__hearthbot__create_thread', 'mcp__hearthbot__new_thread', 'mcp__hearthbot__spawn_thread')


import re
PR_CMD = re.compile(r'\bgh\s+api\b[^\n]*?/pulls(?:/\d+)?\b')
BODY_FILE = re.compile(r'(?:-F|--field)\s+[\'"]?body=@([^\s\'"]+)')
BODY_STR = re.compile(r'(?:-f|-F|--raw-field|--field)\s+([\'"])body=(.*?)\1', re.S)


def pr_body(cmd):
    """Text of a pull request description a gh api call writes (body=@file or an inline body), else ''."""
    if not PR_CMD.search(cmd or ''): return ''
    out = []
    for f in BODY_FILE.findall(cmd):
        try: out.append(open(os.path.expanduser(f), encoding='utf-8').read())
        except OSError: pass
    out += [m.group(2) for m in BODY_STR.finditer(cmd)]
    return '\n'.join(out)


def _cause(text, path):
    try: return cause_check.message(text, path)
    except Exception as e:
        sys.stderr.write(f'cause_check error: {e}\n'); return None


def check(tool, inp, path=None):
    if tool == 'Bash': text = pr_body(str(inp.get('command') or ''))
    elif tool in TOOLS: text = '\n'.join(str(inp.get(k) or '') for k in ('text', 'message', 'prompt', 'brief', 'instructions', 'note'))
    else: return None
    # A hand-off is checked sentence by sentence: a weak spot it names passes only where the brief orders the receiver to fix
    # that gap (the gap sentence is the order, or the next sentence orders the fix of it). Exact, per gap (coordinator 12-17).
    hits = W.fixable_risks(text, brief=tool in TOOLS)  # a PR description is a report
    if not hits:
        msgs = [m for m in (cant_check.message(text, path), _cause(text, path)) if m]
        return ' '.join(msgs) or None
    return ('FIX IT, DON\'T LIST IT (Kilian 2026-12-17 "I don\'t want to even ask you to do this type of work i just want it handled", '
            '"this btw is literally the exact same request i just told you i wanted to stop making"): this hand-off describes a weak '
            'spot in a check with no reason it cannot be designed out: ' + '; '.join(repr(h) for h in hits[:3]) + '. Fix it (or brief '
            'the thread to fix it as part of the work), then report it fixed; keep only weak spots that cannot be removed, saying why '
            'in the same sentence. No override.')


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path'))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'weak_spot_check error: {e}\n')
