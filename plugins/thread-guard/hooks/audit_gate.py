#!/usr/bin/env python3
"""PreToolUse hook: nothing that states a fact or offers a choice reaches Kilian until an independent auditor passed that
exact text (Kilian 2026-12-20: "before you post stuff to me, pass to an agent who will audit which rules apply to a thread
and then prevents any misinformation or anything i have complained about from reaching me ... the cheapest and most accurate
way possible. the worst things for me are when you lie to me outright or present me with bad options based on inaccurate
information"; then on the first version's gaps: "address all of these").

Audited: every decision card (request_decision) and widget card (post_widget), and every post_message / edit_message whose
text carries a figure (a digit), a link, or option lines ("**Label**: ..."). A plain-words line with none of these (a status
line) is not audited.

A text passes only on an auditor report that ends "Audit verdict: pass" from an Agent call that
  - is a fresh agent (not a fork of the session) running on Sonnet (model "sonnet", or the plugin's pre-send-auditor agent,
    whose definition pins Sonnet and read-only tools),
  - got the standard brief unchanged: the instructions, the exact text, and this session's own record of every tool call and
    result (the thread-guard session log), which the auditor searches to verify each claim itself. Notes the session adds
    are only pointers; nothing has to be taken on the session's word.
A report ending "Audit verdict: fail" refuses that text. Re-audits get the earlier draft and report and judge only whether
the earlier problems are fixed and whether the changed text adds a problem, so rounds settle.
The session record cannot be edited by the session: a Write/Edit to it, or a Bash command that names it and writes, is refused.

Build the brief:  python3 audit_gate.py brief DRAFT.md [NOTES.md] [--prior PRIOR_DRAFT.md PRIOR_REPORT.md] [--log PATH]
(DRAFT.md: the message text, or the request_decision / post_widget input as JSON). Pass its output unchanged as the prompt of
an Agent call with subagent_type "thread-guard:pre-send-auditor", or "general-purpose" with model "sonnet".
Tests: python3 test_audit_gate.py
"""
import glob, hashlib, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TOOLS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__request_decision',
         'mcp__hearthbot__post_widget')
WRITERS = ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')
LOG_DIR = os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log')
DIGEST = os.environ.get('AUDIT_DIGEST', '/mnt/project-files/valuation/complaints_digest.md')
AUDITOR = 'pre-send-auditor'
VERDICT = re.compile(r'Audit verdict:\s*(pass|fail)\b', re.I)
KEY_LINE = re.compile(r'Audit key:\s*([0-9a-f]{12})\b', re.I)
OPTION = re.compile(r'^\s*\*\*[^*\n]+\*\*\s*:', re.M)
LINK = re.compile(r'https?://|\]\(')
INSTR = ('You are an independent auditor of a message about to be sent to Kilian. You know nothing of the work except what is '
         'below and what you find in the session record. Do not trust the draft or the notes. For every factual statement, '
         'figure, status ("done", "merged", "passes"), cause and attribution in the draft, find the tool result in the session '
         'record that shows it (search the record with Grep for the figure or a distinctive word; read only the lines you need). '
         'A claim no tool result in the record shows is a problem, however plausible. For every option or recommendation, check '
         'that its premise, figures and consequence are shown by the record and that it can do what it says. Then check the '
         'never-send list, applying only items that fit this message. Raise only problems that are on the never-send list; '
         'wording you would merely prefer is not a problem. Change nothing.\n'
         'Report each problem as "- <quote from the draft>: <why>, <what would fix it>". End with exactly one line: '
         '"Audit verdict: pass" if there are no problems, else "Audit verdict: fail".')
REAUDIT = ('RE-AUDIT. The earlier draft and its audit report are below. Check that each earlier problem is fixed. Raise a new '
           'problem only if it is in text that changed since the earlier draft, or it is a false statement or an option built '
           'on wrong information (never-send items 1 and 2). Do not re-raise points the earlier report did not make about '
           'unchanged text.')


def norm(t): return re.sub(r'\s+', ' ', t or '').strip()


def text_of(tool, inp):
    """The text Kilian reads for this call."""
    inp = inp if isinstance(inp, dict) else {}
    if tool.endswith('request_decision'):
        parts = [str(inp.get('question') or '')]
        for o in inp.get('options') or []:
            if isinstance(o, dict): parts += [str(o.get('label') or ''), str(o.get('consequence') or '')]
        parts.append(str(inp.get('reason') or ''))
        return '\n'.join(parts)
    if tool.endswith('post_widget'): return json.dumps(inp, sort_keys=True, ensure_ascii=False)
    return str(inp.get('text') or '')


def key(text): return hashlib.sha256(norm(text).encode()).hexdigest()[:12]


def needs_audit(tool, text):
    if tool.endswith(('request_decision', 'post_widget')): return True
    return bool(re.search(r'\d', text) or LINK.search(text) or OPTION.search(text))


def main_log(path):
    if not path: return ''
    m = path.split('/subagents/')[0]
    return m if m.endswith('.jsonl') else m + '.jsonl'


def _lines(path):
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                try: yield json.loads(line)
                except ValueError: continue
    except OSError: return


def qualified(inp, text, log):
    """Why this Agent call cannot pass the text ('' = it can)."""
    st = str(inp.get('subagent_type') or '')
    prompt = norm(str(inp.get('prompt') or ''))
    if st == 'fork': return 'a fork shares the session\'s context, so it is not independent'
    if not (st.endswith(AUDITOR) or str(inp.get('model') or '') == 'sonnet'):
        return 'it did not run on Sonnet (subagent_type thread-guard:pre-send-auditor, or model "sonnet")'
    if norm(INSTR) not in prompt: return 'its prompt is not the standard brief (the instructions were changed)'
    if norm('=== DRAFT ===\n' + text) not in prompt: return 'its prompt does not hold this exact text'
    if log and log not in prompt: return f'its prompt does not point at this session\'s record ({log})'
    return ''


def verdicts(path, text):
    """(verdict or None, reason a found verdict was not counted) for this exact text."""
    if not path: return None, ''
    main = main_log(path)
    sub = main[:-len('.jsonl')] + '/subagents'
    k, calls, out, why = key(text), {}, None, ''
    for d in _lines(main):
        for b in (d.get('message') or {}).get('content') or []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and b.get('name') in ('Agent', 'Task'):
                inp = b.get('input') or {}
                m = KEY_LINE.search(str(inp.get('prompt') or ''))
                if m and m.group(1) == k: calls[b.get('id')] = inp
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in calls:
                content = b.get('content')
                content = ' '.join(x.get('text', '') for x in content if isinstance(x, dict)) if isinstance(content, list) else str(content)
                found = VERDICT.findall(content)
                aid = re.search(r'agentId\W+(\w+)', content)
                if not found and aid:  # the report handed back as a tool call (SubagentHandback) in the auditor's own log
                    for s in _lines(os.path.join(sub, f'agent-{aid.group(1)}.jsonl')):
                        if s.get('type') != 'assistant': continue
                        for c in (s.get('message') or {}).get('content') or []:
                            if not isinstance(c, dict): continue
                            if c.get('type') == 'text': found += VERDICT.findall(c.get('text') or '')
                            elif c.get('type') == 'tool_use': found += VERDICT.findall(json.dumps(c.get('input') or {}))
                if not found: continue
                bad = qualified(calls[b.get('tool_use_id')], text, main)
                if bad: why = bad; continue
                out = found[-1].lower()
    return out, why


def newest_log():
    L = [p for p in glob.glob(os.path.join(LOG_DIR, '*.jsonl')) if not os.path.basename(p).startswith('test-')]
    return max(L, key=os.path.getmtime) if L else ''


def brief(draft, notes='', prior=None, log=None, digest=None):
    """The auditor's prompt for this draft. prior: (earlier draft, earlier report) for a re-audit."""
    try: rules = open(digest or DIGEST, encoding='utf-8').read()
    except OSError: rules = '(list missing: judge facts and options against the record only)'
    try: card = json.loads(draft)
    except ValueError: card = None
    if isinstance(card, dict):
        tool = 'mcp__hearthbot__request_decision' if 'options' in card else 'mcp__hearthbot__post_widget'
        text = text_of(tool, card)
    else: text = draft
    log = log or newest_log()
    p = f'Audit key: {key(text)}\n\n{INSTR}\n\nSESSION RECORD (one JSON object per line, every tool call and its result): {log}\n\n'
    if prior: p += f'{REAUDIT}\n\n=== EARLIER DRAFT ===\n{prior[0]}\n\n=== EARLIER REPORT ===\n{prior[1]}\n\n'
    p += f'=== DRAFT ===\n{text}\n\n'
    if notes.strip(): p += f'=== SESSION NOTES (pointers only; verify in the record) ===\n{notes}\n\n'
    return p + f'=== NEVER SEND ===\n{rules}\n'


HOW = ('Have it audited: write the exact text to DRAFT.md (for a card or widget, its input as JSON), run python3 {here}/audit_gate.py '
       'brief DRAFT.md [NOTES.md] (after a failed audit add --prior OLD_DRAFT.md OLD_REPORT.md), and pass the output unchanged as '
       'the prompt of an Agent call with subagent_type "thread-guard:pre-send-auditor" (or "general-purpose" with model "sonnet"). '
       'Send the text once a report ends "Audit verdict: pass".')
LOG_WRITE = re.compile(r'>|\btee\b|\bsed\s+-i|\bcp\b|\bmv\b|\brm\b|\btruncate\b|\bdd\b|open\([^)]*[\'"][wa+]|write_text|\.write\(')


def log_tamper(tool, inp):
    """A write to the session record (the auditor's ground truth)."""
    root = os.path.realpath(LOG_DIR)
    if tool in WRITERS:
        p = str(inp.get('file_path') or inp.get('notebook_path') or '')
        return bool(p) and os.path.realpath(p).startswith(root + os.sep)
    if tool == 'Bash':
        c = str(inp.get('command') or '')
        return (LOG_DIR in c or 'thread-guard-log' in c) and bool(LOG_WRITE.search(c))
    return False


def check(tool, inp, path):
    head = ('PRE-SEND AUDIT (Kilian 2026-12-20: "prevents any misinformation or anything i have complained about from reaching '
            'me"): ')
    if log_tamper(tool, inp if isinstance(inp, dict) else {}):
        return head + 'the session record is the auditor\'s ground truth, so nothing in this session may write to it.'
    if tool not in TOOLS: return None
    text = text_of(tool, inp)
    if not text.strip() or not needs_audit(tool, text): return None
    v, why = verdicts(path, text)
    if v == 'pass': return None
    k, how = key(text), HOW.format(here=HERE)
    if v == 'fail': return head + f'the auditor failed this exact text (key {k}). Fix what it reported, then re-audit with --prior. ' + how
    if why: return head + f'an audit of this text (key {k}) was not counted: {why}. ' + how
    return head + f'no auditor has passed this exact text (key {k}). ' + how


def main(argv):
    if argv[:1] == ['brief'] and len(argv) >= 2:
        a, prior, log = argv[1:], None, None
        if '--prior' in a:
            i = a.index('--prior'); prior = (open(a[i + 1], encoding='utf-8').read(), open(a[i + 2], encoding='utf-8').read()); a = a[:i] + a[i + 3:]
        if '--log' in a:
            i = a.index('--log'); log = a[i + 1]; a = a[:i] + a[i + 2:]
        notes = open(a[1], encoding='utf-8').read() if len(a) > 1 else ''
        print(brief(open(a[0], encoding='utf-8').read(), notes, prior, log)); return 0
    if argv[:1] == ['key'] and len(argv) >= 2:
        d = open(argv[1], encoding='utf-8').read()
        try: c = json.loads(d)
        except ValueError: c = None
        if isinstance(c, dict): d = text_of('mcp__hearthbot__request_decision' if 'options' in c else 'mcp__hearthbot__post_widget', c)
        print(key(d)); return 0
    try: ev = json.load(sys.stdin)
    except ValueError: return 0
    if ev.get('hook_event_name') != 'PreToolUse': return 0
    r = check(str(ev.get('tool_name') or ''), ev.get('tool_input') or {}, ev.get('transcript_path'))
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
