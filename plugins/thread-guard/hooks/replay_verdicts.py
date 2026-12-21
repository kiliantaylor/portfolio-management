#!/usr/bin/env python3
"""Every refusal the merge gate's replay finds gets an independent verdict, rightful or wrongful (Kilian 2026-12-17, on
counting only new refusals of items that went out: "does this not structurally undercount false positives").

The gate replays every attempt it can see through the pull request's checks (items that went out, attempts refused at the
time, and project-wide traffic) and counts every refusal the new checks make, not only those the old checks did not make.
Each (check, attempt, check code version) triple has a key, so a changed check is reviewed again. A verdict comes from:
  - the ledger (LEDGER, one JSON line per verdict, written only by the gate) when the same pair was judged before;
  - an independent reviewer: an Agent call in the merging session's record whose brief carries "Replay review key: <batch>"
    for a batch the gate wrote (PENDING/<batch>.json, the refused attempts and the refusal texts, not anyone's view of them).
    The reviewer writes its verdicts with a tool call (for example the Write tool, to PENDING/<batch>.verdicts.txt), one line
    per item "<item key>: rightful" or "<item key>: wrongful"; the gate reads them from the reviewer's own record (the
    subagent record the Agent call's agentId names), not from any file, and only keys of that batch count. An Agent's final
    report does not reach the session record, so it is not read.
The gate refuses the merge while any refusal has no verdict (it writes the batch and names it) or is judged wrongful and
still refused (the check must be fixed so the attempt passes).
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_replay_verdicts.py
"""
import hashlib, json, os, re

ROOT = os.environ.get('THREAD_GUARD_SHARED', '/mnt/project-files/thread-guard')
LEDGER = os.path.join(ROOT, 'replay_verdicts.jsonl')
PENDING = os.path.join(ROOT, 'replay_review')
BATCH = re.compile(r'Replay review key:\s*([0-9a-f]{12})')
VERDICT = re.compile(r'\b([0-9a-f]{12})\b\W{1,6}(rightful|wrongful)\b', re.I)


HERE = os.path.dirname(os.path.abspath(__file__))
MODULES = {'wording': 'wording_check', 'weak-spot': 'weak_spot_check', 'rule': 'rule_check', 'kilian-log': 'kilian_log',
           'check-change': 'check_change_gate', 'relay-choices': 'relay_choices_check', 'found-work': 'found_work_check',
           'figure': 'figure_check', 'target-label': 'target_label_check'}
IMPORT = re.compile(r"^\s*(?:from\s+(\w+)\s+import|import\s+([\w ,]+))|__import__\(\s*['\"](\w+)['\"]", re.M)


def reach(modules, hooks_dir=None, stop=()):
    """{module: source bytes} for the given modules of the hooks folder and every hooks module they import, directly or not
    (a module in stop is kept but not followed into)."""
    d = hooks_dir or HERE
    todo, out = list(modules), {}
    while todo:
        m = todo.pop()
        if m in out: continue
        try: src = open(os.path.join(d, m + '.py'), 'rb').read()
        except OSError: continue
        out[m] = src
        if m in stop: continue
        for a, b, c in IMPORT.findall(src.decode('utf-8', 'replace')):
            for n in [a, c] + [x.strip().split(' ')[0] for x in b.split(',')]:
                if n and n not in out: todo.append(n)
    return out


def check_version(check, hooks_dir=None):
    """Hash of the check's module and every module of the hooks folder it imports, directly or not (coordinator 12-17:
    a changed check gets its refusals reviewed again, so a verdict holds only for the code that made the refusal)."""
    h = hashlib.sha256()
    mod = MODULES.get(check) or (check if os.path.exists(os.path.join(hooks_dir or HERE, check + '.py'))   # a module named
                                 else check.replace('-', '_') + '_check')                                # as it refused
    for m, src in reach([mod], hooks_dir).items():   # visit order, as before
        h.update(m.encode() + b'\0' + src + b'\0')
    return h.hexdigest()[:12]


def item_key(check, tool, inp, version=''):
    return hashlib.sha256(json.dumps([check, tool, inp, version], sort_keys=True).encode()).hexdigest()[:12]


def refusals(rows, hooks_dir=None):
    """[(key, check, row)] for every refusal in replay rows (a check that crashed is an error, not a refusal). The key
    includes the version of the check's code, so a verdict is reused only while that code is unchanged."""
    vers = {}
    out = []
    for r in rows:
        for c in r['refused']:
            if c.endswith('-error'): continue
            if c not in vers: vers[c] = check_version(c, hooks_dir)
            out.append((item_key(c, r['tool'], r.get('input') or r['text'], vers[c]), c, r))
    return out


def ledger(path=None):
    out = {}
    try:
        with open(path or LEDGER, encoding='utf-8') as f:
            for l in f:
                try: d = json.loads(l)
                except ValueError: continue
                if d.get('key') and d.get('verdict') in ('rightful', 'wrongful'): out[d['key']] = d['verdict']
    except OSError: pass
    return out


def write_batch(items, pending=None):
    """Write the unjudged refusals as a batch for a reviewer; returns (batch key, path)."""
    keys = sorted(k for k, _, _ in items)
    b = hashlib.sha256('\n'.join(keys).encode()).hexdigest()[:12]
    d = pending or PENDING
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, f'{b}.json')
    json.dump({'batch': b, 'ask': 'For each item, say whether the check was right to refuse this attempt: one line per item, '
                                  '"<key>: rightful" or "<key>: wrongful", with the reason.',
               'items': [{'key': k, 'check': c, 'tool': r['tool'], 'attempt': r.get('input') or r['text'],
                          'refusal': str(r['why'].get(c))[:1500]} for k, c, r in sorted(items, key=lambda x: x[0])]},
              open(p, 'w'), indent=1)
    return b, p


def _calls_text(path):
    """Everything a (sub)agent wrote in its tool calls, from its record."""
    parts = []
    try:
        with open(path, encoding='utf-8') as f:
            for l in f:
                try: d = json.loads(l)
                except ValueError: continue
                for b in (d.get('message') or {}).get('content') or []:
                    if isinstance(b, dict) and b.get('type') == 'tool_use': parts.append(json.dumps(b.get('input') or {}))
    except OSError: pass
    return '\n'.join(parts).replace('\\n', '\n')


def reviewed(logs, pending=None):
    """{item key: verdict} from reviewer Agent calls in the session records, each limited to its own batch's keys. The
    verdict lines are read from the reviewer's own record (subagents/agent-<agentId>.jsonl beside the session record)."""
    out = {}
    for p in logs:
        if '/subagents/' in p: continue
        uses, res = {}, {}
        try:
            with open(p, encoding='utf-8') as f:
                for l in f:
                    try: d = json.loads(l)
                    except ValueError: continue
                    for b in (d.get('message') or {}).get('content') or []:
                        if not isinstance(b, dict): continue
                        if b.get('type') == 'tool_use' and b.get('name') in ('Agent', 'Task'): uses[b.get('id')] = b
                        elif b.get('type') == 'tool_result' and not b.get('is_error'): res[b.get('tool_use_id')] = b
        except OSError: continue
        for uid, u in uses.items():
            m = BATCH.search(json.dumps(u.get('input') or {}))
            r = res.get(uid)
            if not m or not r: continue
            try: batch = {i['key'] for i in json.load(open(os.path.join(pending or PENDING, m.group(1) + '.json')))['items']}
            except (OSError, ValueError, KeyError): continue
            rtext = r.get('content') if isinstance(r.get('content'), str) else json.dumps(r.get('content'))
            aid = re.search(r'agentId\W+(\w+)', rtext or '')
            if not aid: continue
            text = _calls_text(os.path.join(p[:-len('.jsonl')], 'subagents', f'agent-{aid.group(1)}.jsonl'))
            for k, v in VERDICT.findall(text):
                if k in batch: out[k] = v.lower()
    return out


def record(verdicts, path=None):
    if not verdicts: return
    os.makedirs(os.path.dirname(path or LEDGER), exist_ok=True)
    with open(path or LEDGER, 'a', encoding='utf-8') as f:
        for k, v in sorted(verdicts.items()): f.write(json.dumps({'key': k, 'verdict': v}) + '\n')
