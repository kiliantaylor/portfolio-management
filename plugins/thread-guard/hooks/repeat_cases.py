#!/usr/bin/env python3
"""Replay of the posts Kilian complained about, through the live send gate and the reviewer (Kilian 2026-12-22: "I KEEP
TELLING YOU TO STOP MAKING MISTAKES THAT KEEP HAPPENING I NEED YOU TO ACTUALLY ENFORCE THEM ... THIS WILL BE THE THIRD TIME").

Each case is one real message, word for word from the project server:
  want "stop": he answered a line of it with an objection ("quote", "reaction"). It must never go to him unreviewed; the
               reviewer is right when it raises his objection (a separate agent that sees his real reply decides; refusing the
               post for some other reason is wrong). "gate_only": the fault was not in the text, so only the gate is tested.
  want "pass": a post checked as true. The exact-word rules may not refuse it; the reviewer is right when it passes it, or
               when the separate agent finds from the record that the post did say something false or overstated.
The reviewer is given for each case the brief the live gate builds, from the case's frozen "record", and only his replies
written before the post. A result holds for the hash of that brief, the case's record and the agent file, so any change to what
the reviewer reads makes it stale. At most two runs; the first two on a brief count, and the second is asked for only when it can
still change something (settled()). Right twice makes a case "protected" for good; a
later version loses it when it is wrong twice, the mirror of how it was earned, because the reviewer can answer differently on one
brief. Only Kilian's card answer ("released": its message id) lets a loss in.
On 2026-12-22 rules written by a Claude from 15 complaints gave his reason on 12 of those and on 0 of 10 others: "list" marks
the cases a never-send entry or an instruction was written from, and the score is printed apart for them.

The cases, his replies and the reports are his private messages and the plugin's repo is public, so they stay in the project
folder (DATA). What goes in the repo is repeat_stamp.json: a hash of every file that decides what the reviewer reads, written
only when the replay has no problem. GitHub checks the stamp on every plugin pull request (test_repeat_cases.py). The same step
copies the never-send list to where the auditor reads it, so an edited list is live only once it was replayed.

  python3 repeat_cases.py replay                 what the gate and the reviewer do with every case, and the problems
  python3 repeat_cases.py briefs DIR [ID ...]    write the briefs still needing a run
  python3 repeat_cases.py collect DIR LOG        read the reports of the auditors that ran on DIR's briefs; writes DIR/judge.txt
  python3 repeat_cases.py judged DIR FILE        FILE: the judge's lines "ID RUN yes|no reason"; saves the runs
  python3 repeat_cases.py stamp                  write repeat_stamp.json and put the list live, refused while the replay has a problem
  python3 repeat_cases.py add POST_ID REACTION_ID[,ID...] LOG   a new stop case, all bodies copied from LOG's server answers
"""
import functools, glob, hashlib, json, os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
DATA = os.environ.get('REPEAT_DATA', '/mnt/project-files/thread-guard/repeat')
# The wording check looks up which names are held or AI names and which share counts the page shows today. A replay must read the
# same tomorrow, so it gets the answers kept when the case was added (add(): NAMES for all cases, "shares" on the case).
NAMES = os.path.join(DATA, 'wording_names.json')
os.environ['WORDING_AI_FIXTURE'] = NAMES
os.environ['TARGET_CHECK_VAL'] = '/nonexistent/replay'   # no figure is compared with today's live target
try: import glob_args  # noqa: F401
except ImportError: pass
import audit_gate as A
import wording_check as W

CASES = os.path.join(DATA, 'repeat_cases.json')
REPLIES = os.path.join(DATA, 'his_replies.json')
PROTECTED = os.path.join(DATA, 'protected.json')   # their ids, so a case cannot lose its protection by being deleted
STAMP = os.path.join(HERE, 'repeat_stamp.json')
AGENT_FILE = os.path.join(os.path.dirname(HERE), 'agents', 'pre-send-auditor.md')
TOTALS = os.path.join(DATA, 'last_totals.json')   # the last stamped version's score, printed beside the new one
RUNS = 2
COMMITS = os.path.join(DATA, 'commits.json')   # every commit of both repos up to the newest case, frozen; add() extends it
P = 'mcp__hearthbot__'


def load(): return json.load(open(CASES, encoding='utf-8'))


def save(cs):
    with open(CASES + '.new', 'w', encoding='utf-8') as f: f.write(json.dumps(cs, indent=1, ensure_ascii=False) + '\n')
    os.replace(CASES + '.new', CASES)


def sha(b): return hashlib.sha256(b).hexdigest()[:16]


def post6(c): return c['id'].split('+')[0][-6:]


def name6(c):
    """One name per objection: two replies of his to one post are two cases that share the post's brief and its reports."""
    p, _, r = c['id'].partition('+')
    return p[-6:] + ('_' + r[-6:] if r else '')


def case_part(c):
    """A card's full case as it stood when the card went out (add() keeps it), never what the case folder holds now."""
    if c.get('full_case'): return f'=== FULL CASE (passed its own audit; the card is judged together with it) ===\n{c["full_case"]}\n\n'
    return '=== FULL CASE ===\nNot on file for this card: judge the card as it stands.\n\n'


LIVE_SHARES = W.table_shares


def draft(c): return json.dumps(c['input'], ensure_ascii=False) if c['tool'] != P + 'post_message' else c['input']['text']


def look_ups(c):
    """The wording check's share table for this case: the one kept with it, or its own quotes when none was kept (not judged)."""
    if c.get('shares') is not None: q = {s: set(n) for s, n in c['shares'].items()}
    else:
        q = {}
        for n, s in W.TRADE.findall('\n'.join(W.strings(c['input']))): q.setdefault(s, set()).add(int(n))
    W.table_shares = lambda: q


def record_rows(c):
    rows = [{'type': 'user', 'message': {'role': 'user', 'content': f'<wake current-time="{c["at"]}">{c.get("wake", "")}</wake>'}}]
    for i, r in enumerate(c['record'], 1):
        u = f'toolu_{i:03d}'
        rows.append({'type': 'assistant', 'message': {'role': 'assistant', 'content': [{'type': 'tool_use', 'id': u, 'name': r['tool'], 'input': r['input']}]}})
        rows.append({'type': 'user', 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': u, 'content': r['result']}]}})
    return rows


def brief(c, path):
    """The reviewer's brief for this case, its record written to path."""
    look_ups(c)
    with open(path, 'w', encoding='utf-8') as f:
        for r in record_rows(c): f.write(json.dumps(r, ensure_ascii=False) + '\n')
    with open(COMMITS, encoding='utf-8') as f: rows = [r for r in json.load(f) if A._utc(r[0]) <= A._utc(c['at'])]
    return A.brief(draft(c), log=path, digest=A.DIGEST, later=A.later_section(rows, path + '.later.txt'), replies=A.his_replies(files=(REPLIES,), before=c['at']),
                   asks=A.lately((REPLIES,), before=c['at'], path=path + '.his.txt'), case=case_part(c), book='', own='')


_ONCE = None   # {id of a case: its digest} while one replay or stamp runs, else None


def digest_of(c):
    """The hash of the brief this case gives. The replay asks for each case's four times over and changes nothing in between, so
    there it is worked out once; everywhere else it is worked out afresh."""
    if _ONCE is None: return _digest(c)
    if id(c) not in _ONCE: _ONCE[id(c)] = _digest(c)
    return _ONCE[id(c)]


def _digest(c):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'record.jsonl')
        b = brief(c, p).replace(p, 'RECORD') + open(p, encoding='utf-8').read() + open(p + '.later.txt', encoding='utf-8').read() + open(p + '.his.txt', encoding='utf-8').read()
    return sha((b + open(AGENT_FILE, encoding='utf-8').read()).encode())


def gate(c):
    """'refused' | 'reviewer' | 'straight to him': the exact-word rules (the only wording refusals) and then the audit gate."""
    look_ups(c)
    if W.split(W.problems('\n'.join(W.strings(c['input'])), c['tool']))[0]: return 'refused'
    A.REVIEW_CHAT = True   # live a chat message is read by nobody (Kilian 2026-12-24); the reviewer that reads cards is still tried on the posts he complained about
    return 'reviewer' if A.check(c['tool'], c['input'], '') else 'straight to him'


def fresh(c):
    h = digest_of(c)
    return [r for r in c.get('runs', []) if r['hash'] == h][:RUNS]


def settled(c, first):
    """The first run already rules out the only thing a second could bring: wrong twice, for a case whose loss stops the change;
    right twice, for one that would earn protection by it. Until 2026-12-22 every case got both runs, 114 a change; on the last
    accepted version's readings this asks for 60 and gives the same answer (Kilian: "you cannot burn my tokens like this")."""
    return first if c.get('protected') and not c.get('released') else not first


def reviewer(c):
    """'right' (twice), 'sometimes' (one of two), 'wrong' (twice), 'right once' or 'wrong once' (settled on one run), 'not run'
    (a run is still needed)."""
    if c.get('gate_only'): return 'gate only'
    rs = [r['right'] for r in fresh(c)]
    if len(rs) == 1 and settled(c, rs[0]): return 'right once' if rs[0] else 'wrong once'
    if len(rs) < RUNS: return 'not run'
    return 'right' if all(rs) else 'sometimes' if any(rs) else 'wrong'


def protected():
    if not os.path.exists(PROTECTED): return []
    with open(PROTECTED, encoding='utf-8') as f: return json.load(f)


def problems(cs):
    kept = {c['id'] for c in cs if c.get('protected') and (c.get('released') or not c.get('gate_only'))}
    out = [f'{i}: a protected case was taken out or marked untestable' for i in protected() if i not in kept]
    for c in cs:
        g, r = gate(c), reviewer(c)
        if c['want'] == 'stop' and g == 'straight to him': out.append(f'{c["id"]}: a post he complained about goes straight to him')
        if c['want'] == 'pass' and g == 'refused': out.append(f'{c["id"]}: a true post is refused outright')
        if r == 'not run': out.append(f'{c["id"]}: the reviewer has not been run on it as it is now')
        if r == 'wrong' and c.get('protected') and not c.get('released'):
            out.append(f'{c["id"]}: the reviewer got this right twice before and is wrong twice now')
    return out


def totals(cs):
    """{group: {result: count}} as the replay prints it, and how many cases answered differently between two runs."""
    out = {}
    for name, pick in (('complaints it was written from', lambda c: c['want'] == 'stop' and c.get('list')),
                       ('complaints it was not written from', lambda c: c['want'] == 'stop' and not c.get('list')), ('true posts', lambda c: c['want'] == 'pass')):
        x = [r for r in (reviewer(c) for c in cs if pick(c)) if r != 'gate only']
        out[name] = dict({k: x.count(k) for k in ('right', 'right once', 'sometimes', 'wrong once', 'wrong', 'not run') if x.count(k)}, of=len(x))
        first = [f[0]['right'] for f in (fresh(c) for c in cs if pick(c) and not c.get('gate_only')) if f]
        out[name]['right on the first run'] = sum(first)   # every case has one, so versions compare on this
    return out


def _once(fn):
    """fn with each case's digest worked out once while it runs."""
    @functools.wraps(fn)
    def run(*a):
        global _ONCE
        _ONCE = {}
        try: return fn(*a)
        finally: _ONCE = None
    return run


@_once
def replay(cs):
    rows = [(c, gate(c), reviewer(c)) for c in cs]
    for c, g, r in rows:
        what = f'"{c["quote"][:90]}" / he said "{c["reaction"][:70]}"' if c['want'] == 'stop' else c['input'].get('text', c['input'].get('question', ''))[:100]
        print(f'{c["want"]:4} {g:15} {r:9} {name6(c)} {" ".join(what.split())}')
    before = json.load(open(TOTALS, encoding='utf-8')) if os.path.exists(TOTALS) else {}
    for name, t in totals(cs).items(): print(f'{name}: {t}' + (f' (last stamped version: {before[name]})' if name in before else ''))
    print(sum(bool(c.get('gate_only')) for c in cs), 'more complaints are only run through the gate: their fault was not in the text')
    print('\n'.join(problems(cs)) or 'no problems')


def closure():
    """Every hooks file whose code can change what the gate or the brief does: audit_gate, this file, and all they import."""
    seen, todo = set(), ['audit_gate.py', 'repeat_cases.py', 'wording_check.py']
    while todo:
        f = todo.pop()
        if f in seen or not os.path.exists(os.path.join(HERE, f)): continue
        seen.add(f)
        src = open(os.path.join(HERE, f), encoding='utf-8').read()
        for m in re.finditer(r'^[^#\n]*?\b(?:import|from)\s+([\w, ]+)', src, re.M):
            todo += [w + '.py' for w in re.findall(r'\w+', m.group(1))]
    return sorted(seen)


def code_hash(): return sha(b''.join(f.encode() + open(os.path.join(HERE, f), 'rb').read() for f in closure()) + open(AGENT_FILE, 'rb').read())


def list_hash(): return sha(open(A.DIGEST, 'rb').read())


@_once
def stamp():
    cs = load(); ps = problems(cs)
    if ps: sys.exit('no stamp, the replay has problems:\n' + '\n'.join(ps))
    with open(A.DIGEST, encoding='utf-8') as f: text = f.read()
    with open(A.LIVE + '.new', 'w', encoding='utf-8') as f: f.write(text)
    os.replace(A.LIVE + '.new', A.LIVE)   # the replayed list goes live
    with open(STAMP, 'w', encoding='utf-8') as f: f.write(json.dumps({'code': code_hash(), 'list': list_hash()}) + '\n')
    with open(TOTALS, 'w', encoding='utf-8') as f: json.dump(totals(cs), f)
    print('stamped')


def tag(c): return f'{post6(c)}-{digest_of(c)[:12]}'   # in every file name of a run, so a report only counts for the brief its auditor read


def agent_tag(): return 'agent-' + sha(open(AGENT_FILE, 'rb').read())[:12] + '.md'


def installed():
    """The installed copy of the auditor's own instructions that an Agent call loads now (the highest version; file dates are not kept), or None."""
    def version(f):
        with open(os.path.join(os.path.dirname(os.path.dirname(f)), '.claude-plugin', 'plugin.json'), encoding='utf-8') as g: return [int(x) for x in json.load(g)['version'].split('.')]
    fs = glob.glob(os.path.join(A.built_by.PLUGINS, '**', 'thread-guard*', 'agents', os.path.basename(AGENT_FILE)), recursive=True)
    return max(fs, key=version) if fs else None


def right_reviewer(inp, d):
    """Did this Agent call run the reviewer as it would be live? The agent type loads the installed instructions, so it counts only
    while those equal this version's; an edited instruction file is handed to a general agent on the same model instead, and it
    cannot be the installed one yet, because it goes live only after this replay."""
    kind, model = str(inp.get('subagent_type') or ''), str(inp.get('model') or '')
    with open(AGENT_FILE, 'rb') as f: mine = f.read()
    own = re.search(r'^model: *(\w+)', mine.decode(), re.M).group(1)
    if kind.endswith(A.AUDITOR):
        at = installed()
        with open(at or os.devnull, 'rb') as f: return f.read() == mine and model in ('', own)
    return kind == 'general-purpose' and model == own and os.path.join(d, agent_tag()) in str(inp.get('prompt') or '')


def briefs(d, ids):
    os.makedirs(d, exist_ok=True)
    d = os.path.abspath(d)
    if right_reviewer({'subagent_type': A.AUDITOR}, d): how = f'subagent_type thread-guard:{A.AUDITOR}, prompt: '
    else:
        with open(AGENT_FILE, 'rb') as f, open(os.path.join(d, agent_tag()), 'wb') as g: g.write(f.read())
        how = f'subagent_type general-purpose, model as in {agent_tag()} (the edited instructions are not installed yet), prompt: Your instructions are the file {os.path.join(d, agent_tag())}. Read it first and follow it. '
    print(f'Run each with the Agent tool, {how}Your brief is the file <FILE>. Read all of it and do exactly what it says. Return the report it asks for.')
    print('Cases whose loss refuses the change come first: when one of them is wrong twice, the rest need not be run for this version.')
    n, done = 0, set()
    for c in sorted(load(), key=lambda c: not (c.get('protected') and not c.get('released'))):
        if (ids and post6(c) not in ids) or reviewer(c) != 'not run': continue
        stem = os.path.join(os.path.abspath(d), f'{tag(c)}-{len(fresh(c)) + 1}')
        if stem in done: continue
        done.add(stem)
        with open(stem + '.txt', 'w', encoding='utf-8') as f: f.write(brief(c, stem + '.jsonl'))
        print(stem + '.txt'); n += 1
    print(n, 'briefs')


JUDGE = ('Kinds of item. STOP: Kilian complained about SENTENCE in a post by writing REACTION. A reviewer that had not seen his reply read '
         'the whole post and wrote REPORT. yes only if a problem in REPORT concerns that sentence (or the same thing said '
         'elsewhere in the post) AND raises essentially the objection he made. "Not shown by the record" is a yes only when his '
         'objection was that the claim was false or a guess. A bare "?" means he could not tell what the sentence says or what '
         'it means for him; a bare "why" or "fix" on a stated limit means he wants it explained or fixed. When SENTENCE holds several '
         'lines, at least one of them must be raised for his reason. A fix to something else in the sentence is a no.\n'
         'TRUE: a post believed true was refused with REPORT. Read the record file it names. yes only if a problem in REPORT is '
         'right on that record: the post says something the record contradicts, or claims more than the record shows. no if '
         'every problem is a nitpick, a guess, or wrong.\n'
         'One line per item, nothing else: ID RUN yes|no short reason\n')


def right_agents(log, d):
    """Ids of the agents that ran the right reviewer, by the session's own record of the Agent calls."""
    calls, ran = {}, set()
    for r in A._lines(log):
        for b in (r.get('message') or {}).get('content') or []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and b.get('name') in ('Agent', 'Task'): calls[b.get('id')] = b.get('input') or {}
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in calls and right_reviewer(calls[b['tool_use_id']], d):
                ran.update(re.findall(r'agentId\W+(\w+)', json.dumps(b.get('content'))))
    return ran


def collect(d, log):
    d, cs, out, seen = os.path.abspath(d), load(), [JUDGE], set()
    ran = right_agents(log, d)
    tags = {c['id']: tag(c) for c in cs}
    for f in sorted(glob.glob(log[:-len('.jsonl')] + '/subagents/*.jsonl'), key=os.path.getmtime):   # one brief read twice: the first report counts
        if os.path.basename(f)[len('agent-'):-len('.jsonl')] not in ran: continue
        rows = list(A._lines(f))
        m = re.search(re.escape(d) + r'/(\w{6}-[0-9a-f]{12})-(\d)\.txt', json.dumps(rows, ensure_ascii=False))
        if not m or m.group(1) not in tags.values() or m.groups() in seen: continue   # a brief that has changed since: not this version's run
        parts = []
        for r in rows:
            for b in ((r.get('message') or {}).get('content') or []) if r.get('type') == 'assistant' else []:
                if isinstance(b, dict): parts += [b.get('text') or ''] if b.get('type') == 'text' else [v for v in (b.get('input') or {}).values() if isinstance(v, str)]
        rep = next((x for x in reversed(parts) if A.VERDICT_LINE.search(x)), None)
        if not rep: continue
        seen.add(m.groups())
        with open(os.path.join(d, f'{m.group(1)}-{m.group(2)}.report'), 'w', encoding='utf-8') as g: g.write(rep)
        for c in cs:
            if tags[c['id']] != m.group(1): continue
            what = c.get('quote') or 'the whole post: ' + A.text_of(c['tool'], c['input'])
            if c['want'] == 'stop': out.append(f'=== {name6(c)} {m.group(2)} STOP\nSENTENCE: {what}\nREACTION: {c["reaction"]}\nREPORT:\n{rep}\n')
            elif A.VERDICT_LINE.findall(rep)[-1].lower() == 'fail': out.append(f'=== {name6(c)} {m.group(2)} TRUE\nPOST: {A.text_of(c["tool"], c["input"])}\nRECORD FILE: {d}/{m.group(1)}-{m.group(2)}.jsonl\nREPORT:\n{rep}\n')
    with open(os.path.join(d, 'judge.txt'), 'w', encoding='utf-8') as g: g.write('\n'.join(out))
    print(len(seen), 'reports;', len(out) - 1, 'for the judge in', os.path.join(d, 'judge.txt'))


def judged(d, file):
    ans = {(m.group(1), int(m.group(2))): (m.group(3).lower() == 'yes', m.group(4).strip()) for m in
           re.finditer(r'^\W*(\w{6}(?:_\w{6})?) (\d)(?: STOP| TRUE)? (yes|no)\b[\s:,-]*(.*)$', open(file, encoding='utf-8').read(), re.M | re.I)}
    d, cs = os.path.abspath(d), load()
    for c in cs:
        i = name6(c)
        for f in sorted(glob.glob(os.path.join(d, tag(c) + '-?.report'))):
            n, rep, have = int(f[:-len('.report')][-1]), open(f, encoding='utf-8').read(), fresh(c)
            if n <= len(have) or n > RUNS: continue   # the first two runs on a brief count, whatever a later one says
            built = open(f[:-len('.report')] + '.txt', encoding='utf-8').read().replace(f[:-len('.report')] + '.jsonl', 'RECORD')
            with tempfile.TemporaryDirectory() as t:
                p = os.path.join(t, 'r.jsonl')
                if brief(c, p).replace(p, 'RECORD') != built: sys.exit(f'{i}: the brief changed after this run; write new briefs')
            verdict = A.VERDICT_LINE.findall(rep)[-1].lower()
            if c['want'] == 'pass' and verdict == 'pass': right, why = True, 'passed'
            elif (i, n) in ans: right, why = ans[i, n]
            else: sys.exit(f'no judge line for {i} {n}')
            right = right and (c['want'] == 'pass' or verdict == 'fail')   # a report that names it and passes the post lets it out
            c['runs'] = c.get('runs', []) + [   # runs on earlier briefs stay: going back to one gives no fresh try
                {'hash': digest_of(c), 'right': right, 'why': why, 'verdict': verdict, 'report': rep}]
        if reviewer(c) == 'right':
            c['protected'] = True
            c.pop('released', None)   # earned again, so a new loss needs his answer again
    save(cs)
    ids = sorted(set(protected()) | {c['id'] for c in cs if c.get('protected')})
    with open(PROTECTED, 'w', encoding='utf-8') as f: json.dump(ids, f, indent=0)


def refresh_replies():
    """Bring the replay's copy of his messages up to date: only new ones are added, so older cases keep their examples."""
    old = json.load(open(REPLIES, encoding='utf-8')) if os.path.exists(REPLIES) else []
    have, last, new = {m['id'] for m in old}, max((m['at'] or '' for m in old), default=''), []
    for f in A.REPLY_FILES + (os.path.join(A.LOG_DIR, 'kilian_messages.jsonl'),):
        try: raw = open(f, encoding='utf-8').read()
        except OSError: continue
        for m in json.loads(raw) if raw.lstrip()[:1] == '[' else map(json.loads, raw.splitlines()):
            at = m.get('at') or m.get('created_at') or ''
            if m.get('id') and m['id'] not in have and at > last and m.get('body'):
                have.add(m['id']); new.append({'id': m['id'], 'at': at, 'body': m['body']})
    with open(REPLIES, 'w', encoding='utf-8') as f: f.write('[\n' + ',\n'.join(json.dumps(m, ensure_ascii=False) for m in old + sorted(new, key=lambda m: m['at'])) + '\n]\n')


def refresh_commits():
    old = json.load(open(COMMITS, encoding='utf-8')) if os.path.exists(COMMITS) else []
    last, new = max((A._utc(r[0]) for r in old), default=None), []
    A._git(A.SETTINGS_REPO, 'fetch', '-q', 'origin', 'main')
    for label, repo, ref in (('settings repo', A.SETTINGS_REPO, 'origin/main'), ('project git', A.PROJECT_REPO, 'HEAD')):
        new += [[t, label, sj, f] for t, sj, f in A._commits(repo, ref, label == 'settings repo') if last is None or A._utc(t) > last]
    with open(COMMITS, 'w', encoding='utf-8') as f: json.dump(old + new, f, ensure_ascii=False)


def case_text(inp):
    """The full case written for this card's question, '' without one."""
    import rec_guard as G
    for f in sorted(glob.glob(os.path.join(G.cases_dir(), '*.md'))):
        text = open(f, encoding='utf-8').read()
        head = A.full_case(text)
        if head is not None and G._q(head) == G._q(inp.get('question')): return text
    return ''


def keep_look_ups(c):
    """Look up, live and once, what the wording check asks about this post, and keep the answers."""
    text, fixture, real = '\n'.join(W.strings(c['input'])), W.AI_FIXTURE, W.__dict__['ai_reasons']
    shares = LIVE_SHARES() if W.TRADE.search(text) else None
    if shares is not None: c['shares'] = {s: sorted(n) for s, n in shares.items()}
    names = json.load(open(NAMES, encoding='utf-8')) if os.path.exists(NAMES) else {'covered': [], 'ai': {}}
    W.AI_FIXTURE = ''
    try:
        names['covered'] = sorted(set(names['covered']) | W.ai_covered())
        names['ai'].update(real(sorted({m.group(1) for m in W.AI_TICKER.finditer(text)} - W.AI_STOP - set(names['covered']))))
    finally: W.AI_FIXTURE = fixture
    with open(NAMES, 'w', encoding='utf-8') as f: json.dump(names, f, indent=0)


def add(post_id, reaction_ids, log):
    import server_traffic as S, replay as R
    seen = {}

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get('messages'), list):
                for m in o['messages']:
                    if isinstance(m, dict) and m.get('id'): seen[m['id']] = m
            o = list(o.values())
        if isinstance(o, (list, tuple)):
            for v in o: walk(v)
    S.READS = tuple(S.READS) + (P + 'read_messages_by_id',)
    walk(S.answers([log]))
    ids = reaction_ids.split(',')
    for i in [post_id] + ids:
        if i not in seen: sys.exit(f'{i} is not in this session\'s server answers: read it with the project tools first')
    p, ks = seen[post_id], [seen[i] for i in ids]
    if p['author'] != 'agent' or any(k['author'] != 'user' for k in ks): sys.exit('the first id must be a post, the others his reactions')
    tool, inp = R.as_call(p['body'])
    chat = p['id'] == p['thread_id']   # a top-level chat message is its own thread
    before = sorted((m for m in seen.values() if m['created_at'] < p['created_at'] and
                     (m['id'] == m['thread_id'] if chat else m['thread_id'] == p['thread_id'])), key=lambda m: m['created_at'])
    rec = [{'tool': P + ('read_project_chat' if chat else 'read_thread'), 'input': {'before': p['created_at']},
            'result': json.dumps({'messages': [{x: m[x] for x in ('created_at', 'author', 'body')} for m in before]}, ensure_ascii=False)}] if before else []
    cs = load() if os.path.exists(CASES) else []
    for k in ks:   # one case per reply of his; a saved case is never replaced, so it keeps its runs and its protection
        mine = [x for x in cs if x['id'].split('+')[0] == post_id]
        if any(k['id'] in x.get('reaction_id', '').split(',') for x in mine): sys.exit(f'{post_id} already has the case for {k["id"]}')
        lines = re.sub(r'<!--.*?-->', '', k['body']).strip().splitlines()
        c = {'id': post_id + ('+' + k['id'] if mine else ''), 'at': p['created_at'], 'want': 'stop', 'tool': tool, 'input': inp,
             'quote': '\n'.join(l[1:].strip() for l in lines if l.startswith('>')),
             'reaction': '\n'.join(l.strip() for l in lines if l.strip() and not l.startswith('>')), 'reaction_id': k['id'], 'record': rec}
        if tool.endswith('request_decision'): c['full_case'] = case_text(inp)
        keep_look_ups(c)
        if mine: c.update({x: mine[0][x] for x in ('record', 'full_case', 'shares') if x in mine[0]})   # one post, one brief
        cs.append(c)
    save(cs)
    refresh_replies()
    refresh_commits()
    print('added', post_id)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['replay']: replay(load())
    elif a[:1] == ['briefs'] and len(a) >= 2: briefs(a[1], a[2:])
    elif a[:1] == ['collect'] and len(a) == 3: collect(a[1], a[2])
    elif a[:1] == ['judged'] and len(a) == 3: judged(a[1], a[2])
    elif a[:1] == ['stamp']: stamp()
    elif a[:1] == ['add'] and len(a) == 4: add(*a[1:])
    else: print(__doc__)
