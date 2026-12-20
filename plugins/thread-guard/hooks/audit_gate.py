#!/usr/bin/env python3
"""PreToolUse hook: nothing that states a fact or offers a choice reaches Kilian until an independent auditor passed that
exact text (Kilian 2026-12-20: "before you post stuff to me, pass to an agent who will audit which rules apply to a thread
and then prevents any misinformation or anything i have complained about from reaching me ... the cheapest and most accurate
way possible. the worst things for me are when you lie to me outright or present me with bad options based on inaccurate
information").

Audited: every decision card (request_decision) and widget card (post_widget), and every post_message / edit_message whose text carries a figure (a
digit), a link, or option lines ("**Label**: ..."). A plain-words line with none of these (a status line) is not audited, so
the audit's cost goes to the messages that carry facts and choices.

Passing: an Agent call in this session whose prompt carries "Audit key: <key>" for the exact text (sha256 of the text,
spaces collapsed, 12 hex) and whose report ends "Audit verdict: pass". A report ending "Audit verdict: fail" refuses that
text. Build the auditor's brief with:
  python3 audit_gate.py brief DRAFT.md EVIDENCE.md      (DRAFT.md: the message text, or the request_decision input as JSON)
EVIDENCE.md holds, verbatim, the tool output behind every fact in the draft. The auditor judges the draft only against that
evidence and valuation/complaints_digest.md, so it never trusts the session's own account.
Tests: python3 test_audit_gate.py
"""
import hashlib, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TOOLS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__request_decision',
         'mcp__hearthbot__post_widget')
DIGEST = os.environ.get('AUDIT_DIGEST', '/mnt/project-files/valuation/complaints_digest.md')
VERDICT = re.compile(r'Audit verdict:\s*(pass|fail)\b', re.I)
KEY_LINE = re.compile(r'Audit key:\s*([0-9a-f]{12})\b', re.I)
OPTION = re.compile(r'^\s*\*\*[^*\n]+\*\*\s*:', re.M)
LINK = re.compile(r'https?://|\]\(')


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


def key(text):
    t = re.sub(r'\s+', ' ', text or '').strip()
    return hashlib.sha256(t.encode()).hexdigest()[:12]


def needs_audit(tool, text):
    if tool.endswith(('request_decision', 'post_widget')): return True
    return bool(re.search(r'\d', text) or LINK.search(text) or OPTION.search(text))


def _lines(path):
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                try: yield json.loads(line)
                except ValueError: continue
    except OSError: return


def verdicts(path):
    """{key: 'pass'|'fail'} from this session's Agent calls (the last verdict per key wins)."""
    if not path: return {}
    main = path.split('/subagents/')[0]
    main = main if main.endswith('.jsonl') else main + '.jsonl'
    sub = main[:-len('.jsonl')] + '/subagents'
    keys, out = {}, {}
    for d in _lines(main):
        for b in (d.get('message') or {}).get('content') or []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and b.get('name') in ('Agent', 'Task'):
                m = KEY_LINE.search(str((b.get('input') or {}).get('prompt') or ''))
                if m: keys[b.get('id')] = m.group(1)
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in keys:
                content = b.get('content')
                content = ' '.join(x.get('text', '') for x in content if isinstance(x, dict)) if isinstance(content, list) else str(content)
                found = VERDICT.findall(content)
                aid = re.search(r'agentId\W+(\w+)', content)
                if not found and aid:  # a background agent: its verdict is in its own log
                    for s in _lines(os.path.join(sub, f'agent-{aid.group(1)}.jsonl')):
                        if s.get('type') != 'assistant': continue
                        for c in (s.get('message') or {}).get('content') or []:
                            if not isinstance(c, dict): continue
                            if c.get('type') == 'text': found += VERDICT.findall(c.get('text') or '')
                            elif c.get('type') == 'tool_use':  # the report handed back as a tool call (SubagentHandback)
                                found += VERDICT.findall(json.dumps(c.get('input') or {}))
                if found: out[keys[b.get('tool_use_id')]] = found[-1].lower()
    return out


def brief(draft, evidence, digest=None):
    """The auditor's prompt for this draft."""
    try: rules = open(digest or DIGEST, encoding='utf-8').read()
    except OSError: rules = '(list missing: judge facts and options against the evidence only)'
    try: card = json.loads(draft)
    except ValueError: card = None
    text = text_of('mcp__hearthbot__request_decision', card) if isinstance(card, dict) else draft
    return (f'Audit key: {key(text)}\n\n'
            'You are an independent auditor. Below is a message about to be sent to Kilian, the evidence the sending session '
            'says backs it, and the list of things Kilian must never receive. You have no other knowledge of the work; do not '
            'trust the draft. Check every factual statement, figure, status and cause against the evidence: anything the '
            'evidence does not back is a problem. Check every option and recommendation: its premise, figures and consequence '
            'must be backed by the evidence and it must be able to do what it says. Then check the list, applying only the items '
            'that fit this message. You may read files or run read-only commands to verify a claim; change nothing.\n\n'
            'Report each problem as "- <quote from the draft>: <why>, <what would fix it>". End your report with exactly one '
            'line: "Audit verdict: pass" if there are no problems, else "Audit verdict: fail".\n\n'
            f'=== DRAFT ===\n{text}\n\n=== EVIDENCE ===\n{evidence}\n\n=== NEVER SEND ===\n{rules}\n')


HOW = ('Before this reaches Kilian, have it audited: write the exact text to DRAFT.md (for a card, the request_decision input '
       'as JSON) and the verbatim tool output behind every fact in it to EVIDENCE.md, run python3 {here}/audit_gate.py brief '
       'DRAFT.md EVIDENCE.md, and pass its output unchanged as the prompt of an Agent call (model sonnet). Fix what it reports '
       'and audit again; send the text once a report ends "Audit verdict: pass".')


def check(tool, inp, path):
    if tool not in TOOLS: return None
    text = text_of(tool, inp)
    if not text.strip() or not needs_audit(tool, text): return None
    k, v = key(text), verdicts(path).get(key(text))
    if v == 'pass': return None
    head = ('PRE-SEND AUDIT (Kilian 2026-12-20: "prevents any misinformation or anything i have complained about from reaching '
            'me"): ')
    if v == 'fail': return head + f'the auditor failed this exact text (key {k}). Fix what it reported, then audit the new text. ' + HOW.format(here=HERE)
    return head + f'no auditor has passed this exact text (key {k}). ' + HOW.format(here=HERE)


def main(argv):
    if argv[:1] == ['brief'] and len(argv) >= 3:
        print(brief(open(argv[1], encoding='utf-8').read(), open(argv[2], encoding='utf-8').read())); return 0
    if argv[:1] == ['widget-draft'] and len(argv) >= 2:  # a widget's draft: its input JSON, keyed as the hook keys it
        print(text_of('mcp__hearthbot__post_widget', json.load(open(argv[1], encoding='utf-8')))); return 0
    if argv[:1] == ['key'] and len(argv) >= 2:
        d = open(argv[1], encoding='utf-8').read()
        try: c = json.loads(d)
        except ValueError: c = None
        print(key(text_of('mcp__hearthbot__request_decision', c) if isinstance(c, dict) else d)); return 0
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
