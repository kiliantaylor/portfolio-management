#!/usr/bin/env python3
"""PreToolUse hook: RULES 21, never rerun a forecaster without Kilian's yes, or edit a forecaster's figures.

The rounds and the approval file are defined by the project's valuation/forecaster_guard.py (imported from the project
folder; if it cannot load, every forecaster write is refused). This hook refuses, before it happens:
  1. Edit/Write of a forecaster file runs/D/SYM/(round1/)agent_N.json that already exists, or a new one in an update round
     or for a name with earlier research (a rerun). A name's first full run, revision round included, is allowed.
  2. Bash that writes a forecaster file (redirect, tee, sed -i, cp/mv/rsync onto it, json.dump/open(.., 'w')/write_text in
     inline Python), or that runs prep_briefs.py / revise_briefs.py for a rerun.
  3. An Agent/Task launch whose prompt points a forecaster at a rerun (brief_agent_N / brief_revise_agent_N under
     runs/D/SYM, agents/forecaster.md or agents/revise.md, or an agent_N.json output path).
  4. A write to valuation/data/forecaster_rerun_ok.json (the approvals) unless each new or changed entry
     {"D/SYM": {card, option, decided_utc}} names a card this thread posted with request_decision whose question names
     SYM and a forecaster rerun, and a later message in the thread carries that card id with the recorded option
     (Kilian's tap). Bash writes to that file are refused: use Edit or Write so this check runs.
All of 1-3 pass for a round already approved in that file. No override.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_forecaster_check.py
"""
import json, os, re, sys
import shell_writes

VAL = os.environ.get('MODEL_FREEZE_VAL_DIR', '/mnt/project-files/valuation')
PF = r'/mnt/(?:attach/)?project-files/valuation/'
AGENT_PATH = re.compile(r'(?:' + PF + r'|(?<![\w/])valuation/|(?<![\w/]))runs/(\d{4}-\d{2}-\d{2})/([A-Z][A-Z.\-]{0,9})/(?:round1/)?agent_\d+\.json')
OK_FILE = 'forecaster_rerun_ok.json'
CMSG = re.compile(r'cmsg_[A-Za-z0-9]{10,}')
CARD = 'mcp__hearthbot__request_decision'
RULE = 'RULES 21 (never rerun a forecaster without Kilian\'s yes, or edit a forecaster\'s figures)'


def guard():
    if VAL not in sys.path: sys.path.insert(0, VAL)
    import forecaster_guard
    return forecaster_guard


def tok(s): return re.compile(r'(?<![A-Za-z0-9_])' + re.escape(s) + r'(?![A-Za-z0-9_])')


def how(d, s):
    return (f' Card Kilian on rerunning {s}\'s forecasters for round {d} (question naming {s} and the forecaster rerun); once he '
            f'taps yes, record it with Edit/Write in valuation/data/{OK_FILE} as "{d}/{s}": {{"card": "<card id>", "option": '
            '"<label he tapped>", "decided_utc": "..."}. No override.')


# ---------- 1-3: forecaster writes, briefs, launches ----------
def path_refusal(p, exists, fg):
    m = AGENT_PATH.search(p)
    if not m: return None
    d, s = m.group(1), m.group(2)
    if fg.approved(d, s): return None
    if exists:
        return f'{RULE}: {m.group(0)} already exists; changing it edits a forecaster\'s figures (sources included).' + how(d, s)
    r = fg.brief_refusal(d, s)
    return (f'Writing {m.group(0)}: ' + r) if r else None


def bash_refusal(cmd, fg, cwd=None):
    for seg in (d.plain for d in shell_writes.executed(cmd, cwd)[0]):
        for script in ('prep_briefs.py', 'revise_briefs.py'):
            if re.search(r'\b' + re.escape(script) + r'\b', seg) and re.search(r'\bpython', seg):
                a = seg.split(script, 1)[1].split()
                a = [x for x in a if not x.startswith('-') and not x.isdigit()]
                if a and re.match(r'\d{4}-\d{2}-\d{2}$', a[0]):
                    for s in (x.upper() for x in a[1:] if re.match(r'[A-Za-z][A-Za-z.\-]{0,9}$', x)):
                        r = fg.brief_refusal(a[0], s)
                        if r: return f'{RULE}: {script} {a[0]} {s} would start a forecaster rerun. {r}'
    got = shell_writes.writes_or_will(cmd, lambda p: bool(AGENT_PATH.search(p)), needles=('/agent_',), cwd=cwd)
    for m in [m for t in (got if got and got is not True else [cmd] if got else []) for m in AGENT_PATH.finditer(t)]:
        if not fg.approved(m.group(1), m.group(2)):
            return (f'{RULE}: this command writes {m.group(0)}; a shell write to a forecaster file is an edit of its '
                    'figures.' + how(m.group(1), m.group(2)))
    return None


BRIEF = re.compile(r'runs/(\d{4}-\d{2}-\d{2})/([A-Z][A-Z.\-]{0,9})/(?:brief_(?:revise_)?agent_\d+\.md|(?:round1/)?agent_\d+\.json)')


def agent_refusal(inp, fg):
    blob = ' '.join(str(inp.get(k) or '') for k in ('prompt', 'description'))
    for m in BRIEF.finditer(blob):
        d, s = m.group(1), m.group(2)
        if fg.approved(d, s): continue
        r = fg.brief_refusal(d, s)
        if r: return f'{RULE}: this agent launch runs a forecaster for {d}/{s} ({m.group(0)}), a rerun. {r}'
    if re.search(r'agents/(?:forecaster|revise)\.md', blob) and not BRIEF.search(blob):
        return (f'{RULE}: this agent launch runs a forecaster brief without naming its round folder (runs/D/SYM/brief_agent_N.md), '
                'so the rerun check cannot run. Launch it from the brief prep_briefs.py wrote. No override.')
    return None


# ---------- 4: the approvals file ----------
def _entries(path):
    try:
        with open(path, encoding='utf-8') as f:
            for l in f:
                try: yield json.loads(l)
                except ValueError: continue
    except (OSError, TypeError): return


def _text(x):
    if isinstance(x, str): return x
    if isinstance(x, list): return ' '.join(_text(b.get('text', '') if isinstance(b, dict) else b) for b in x)
    if isinstance(x, dict): return _text(x.get('text', '') or x.get('content', ''))
    return ''


def cards_and_taps(path):
    """({card id: (question, [labels])}, {card id: [texts of later messages carrying the id]})."""
    uses, cards, taps = {}, {}, {}
    for e in _entries(path):
        if e.get('isSidechain'): continue
        m = e.get('message') if isinstance(e.get('message'), dict) else {}
        c = m.get('content')
        if e.get('type') == 'assistant' and isinstance(c, list):
            for b in c:
                if isinstance(b, dict) and b.get('type') == 'tool_use' and b.get('name') == CARD: uses[b.get('id')] = b.get('input') or {}
        elif e.get('type') == 'user':
            if isinstance(c, list) and any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in c):
                for b in c:
                    if isinstance(b, dict) and b.get('type') == 'tool_result' and b.get('tool_use_id') in uses and not b.get('is_error'):
                        ids = CMSG.findall(_text(b.get('content')))
                        if ids:
                            inp = uses[b.get('tool_use_id')]
                            cards[ids[0]] = (str(inp.get('question') or ''), [str(o.get('label') or '') for o in inp.get('options') or [] if isinstance(o, dict)])
            elif not e.get('isMeta'):
                t = _text(c)
                if RULE in t: continue  # our own refusal text names the ids
                for cid in CMSG.findall(t):
                    if cid in cards: taps.setdefault(cid, []).append(t)
    return cards, taps


def entry_problem(key, v, cards, taps):
    m = re.match(r'^(\d{4}-\d{2}-\d{2})/([A-Z][A-Z.\-]{0,9})$', str(key))
    if not m: return f'key {key!r} is not "D/SYM"'
    s = m.group(2)
    if not isinstance(v, dict) or not all(str(v.get(x) or '').strip() for x in ('card', 'option', 'decided_utc')):
        return f'{key}: needs card, option and decided_utc'
    cid, opt = str(v['card']), str(v['option'])
    if cid not in cards: return f'{key}: card {cid} was not posted in this thread with request_decision'
    q, labels = cards[cid]
    if not tok(s).search(q) or not re.search(r'forecaster', q, re.I) or not re.search(r'\bre-?run', q, re.I):
        return f'{key}: card {cid} question does not name {s} and a forecaster rerun ({q[:80]!r})'
    if opt not in labels: return f'{key}: option {opt!r} is not one of the card\'s options {labels}'
    if re.search(r'\b(?:no|don\'?t|keep|skip|wait|hold)\b', opt, re.I) and not re.search(r'\b(?:yes|rerun|re-run)\b', opt, re.I):
        return f'{key}: option {opt!r} is not a yes to the rerun'
    i = labels.index(opt)
    for t in taps.get(cid, []):
        if opt in t or re.search(r'\b(?:chose|option|index|choice)\D{0,4}' + str(i) + r'\b', t, re.I): return None
    return f'{key}: Kilian has not tapped {opt!r} on card {cid} in this thread'


def approvals_refusal(tool, inp, transcript):
    p = str(inp.get('file_path') or '')
    try: cur = open(p).read()
    except OSError: cur = ''
    if tool == 'Write': new = str(inp.get('content') or '')
    else:
        edits = inp.get('edits') or [inp]
        new = cur
        for e in edits:
            o, n = str(e.get('old_string') or ''), str(e.get('new_string') or '')
            new = new.replace(o, n) if e.get('replace_all') else new.replace(o, n, 1)
    try: N = json.loads(new or '{}'); O = json.loads(cur or '{}')
    except ValueError: return f'{RULE}: valuation/data/{OK_FILE} must stay valid JSON. No override.'
    if not isinstance(N, dict): return f'{RULE}: valuation/data/{OK_FILE} must be a JSON object. No override.'
    changed = {k: v for k, v in N.items() if not isinstance(O, dict) or O.get(k) != v}
    if not changed: return None
    cards, taps = cards_and_taps(transcript)
    P = [x for x in (entry_problem(k, v, cards, taps) for k, v in changed.items()) if x]
    if P: return f'{RULE}: an approval needs Kilian\'s own tap on a rerun card in this thread. ' + '; '.join(P) + '. No override.'
    return None


def check(tool, inp, transcript=None, cwd=None):
    if tool.startswith('mcp__hearthbot__'): return None
    p = str(inp.get('file_path') or inp.get('notebook_path') or '')
    if tool in ('Edit', 'Write', 'MultiEdit', 'NotebookEdit') and p.endswith('/' + OK_FILE):
        return approvals_refusal(tool, inp, transcript)
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        if OK_FILE in cmd and shell_writes.writes_or_will(cmd, lambda p: os.path.basename(p) == OK_FILE, needles=(OK_FILE,), cwd=cwd):
            return f'{RULE}: write valuation/data/{OK_FILE} with Edit or Write, so the card check runs. No override.'
    relevant = (tool in ('Edit', 'Write', 'MultiEdit', 'NotebookEdit') and AGENT_PATH.search(p)) or \
               (tool == 'Bash' and (AGENT_PATH.search(str(inp.get('command') or '')) or re.search(r'(?:prep|revise)_briefs\.py', str(inp.get('command') or '')))) or \
               (tool in ('Agent', 'Task') and (BRIEF.search(str(inp.get('prompt') or '')) or re.search(r'agents/(?:forecaster|revise)\.md', str(inp.get('prompt') or ''))))
    if not relevant: return None
    try: fg = guard()
    except Exception as e:
        return f'{RULE}: the project check valuation/forecaster_guard.py could not load ({type(e).__name__}), so forecaster work is refused. Fix it first. No override.'
    if tool in ('Edit', 'Write', 'MultiEdit', 'NotebookEdit'):
        return path_refusal(p, tool != 'Write' or os.path.exists(p), fg)
    if tool == 'Bash': return bash_refusal(str(inp.get('command') or ''), fg, cwd)
    return agent_refusal(inp, fg)


def main():
    try: ev = json.load(sys.stdin)
    except ValueError: return 0
    r = check(str(ev.get('tool_name') or ''), ev.get('tool_input') or {}, ev.get('transcript_path'), ev.get('cwd'))
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
