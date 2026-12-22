#!/usr/bin/env python3
"""PreToolUse hook: model freeze and say-it-first (Kilian 2026-11-30, after a math-audit thread reran TT's model engine and
rebuilt its Claude Sheet without asking: "didnt i say nothing until i say it gets a driver", "don't let this happen again",
"all you had to do was block tt and be model work like i asked", "strictly enforce telling me what you are doing as you do
it in chat").

1. FREEZE. A name in valuation/data/driver_model_wait.json `names` (BE, TT) gets no model work: refused are
   model_engine.py run, model_sheet.py builds, name_update.py start/gate/finish/fix/sheet/link, combine.py --research,
   nightly.py --after-targets, sens.py runs and driver_models/SYM scripts naming it, inline Python that imports the model
   code and names it, Edit/Write under runs/*/SYM/ or driver_models/SYM/, and any Artifact call on its driver-model Sheet
   (title, xlsx or its URL in data/model_sheets.json). No override. The same names are refused inside the scripts
   (valuation/model_freeze.py). The nightly's plain re-mark (combine.py D with no --research) still runs.
2. SAY IT FIRST. In a project thread, a state-changing action is refused unless the thread's latest chat line
   (mcp__hearthbot__post_message) names it: a model or engine run, a Sheet rebuild, a target/page publish or nightly step,
   a git commit or push, a GitHub write, a write to project data (data/, runs/, trades.json, logs). The line must carry one
   of the action's words (listed in the refusal) and the ticker when the action is for one name; a data write must name the
   file. One line covers the actions it names until the next line. Sessions with no thread (no wake in the transcript,
   e.g. a scheduled nightly) are not checked by part 2.
   Subagents cannot post, so in a subagent the parent thread's latest line is the one checked (transcript_path is the
   parent's), and a citation-gate checker's own output (runs/D/SYM/gate/shard_*.json, named by its brief from
   run_digest.py) needs no line: the parent's line already named the gate (2026-12-02, CRDO checkers were refused their
   shard write). Part 1 (freeze) applies to subagents with no exception.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_model_work_check.py
"""
import ast, json, os, re, sys
import shell_writes

VAL = os.environ.get('MODEL_FREEZE_VAL_DIR', '/mnt/project-files/valuation')
DEFAULT_FROZEN = ('BE', 'TT')  # fail closed when the file cannot be read
POST = 'mcp__hearthbot__post_message'
PF = r'/mnt/(?:attach/)?project-files/'
DATE = r'\d{4}-\d{2}-\d{2}'


def frozen():
    try: return {str(x).upper() for x in (json.load(open(os.path.join(VAL, 'data', 'driver_model_wait.json'))).get('names') or [])}
    except (OSError, ValueError): return set(DEFAULT_FROZEN)


def sheet_urls(syms):
    out = {}
    try: d = json.load(open(os.path.join(VAL, 'data', 'model_sheets.json')))
    except (OSError, ValueError): return out
    for v in (d or {}).values():
        for s, u in (v or {}).items():
            u = u.get('url') if isinstance(u, dict) else u
            if s in syms and isinstance(u, str): out[u.rstrip('/')] = s
    return out


def tok(s): return re.compile(r'(?<![A-Za-z0-9_])' + re.escape(s) + r'(?![A-Za-z0-9_])')


segments = shell_writes.lines_of  # pick_check_guard splits the one line it is given with it


# ---- action classes: (key, words a chat line must carry, regex on a Bash segment, sym-taking) ----
MODEL_WORDS = ('model', 'engine', 'rerun', 're-run', 'update round', 'round', 'fix', 'gate', 'finish', 'sensitivity', 'driver')
SHEET_WORDS = ('sheet',)
PUBLISH_WORDS = ('publish', 'target', 'page', 'nightly', 'combine', 'republish', 'report')
# A script counts only when the segment RUNS it: `python[3] [flags] [path/]script.py`, or the script (path) as the command
# itself, after optional VAR=x / timeout / nohup / env. A read, grep, sed or test that merely names it is not an action
# (2026-12-01: `python3 test_publish_check.py` and `grep -n x nightly.py` were refused as a page build).
RUN = (r'^[\s(\'"]*(?:[A-Za-z_]\w*=\S*\s+)*(?:(?:sudo|timeout|nohup|env|time|exec)\s+(?:-\S+\s+)*(?:\d\S*\s+)?)*'
       r'(?:\S*/)?(?:python[0-9.]*\s+(?:-[A-Za-z]\S*\s+)*)?'
       r'(?:[^\s|;&<>\'"]*/)?')


def ran(script, rest=''): return re.compile(RUN + r'(?<![A-Za-z0-9_])' + script + rest)


BASH_ACTIONS = [
    ('model engine run', MODEL_WORDS, ran(r'model_engine\.py', r'\s+run\s+' + DATE + r'\s+([A-Za-z.\-]+)')),
    ('Sheet rebuild', SHEET_WORDS, ran(r'model_sheet\.py', r'\s+(?!verify\b)' + DATE + r'\s+([A-Za-z.\-]+)')),
    ('Sheet rebuild', SHEET_WORDS, ran(r'name_update\.py', r'\s+(?:sheet|link)\s+' + DATE + r'\s+([A-Za-z.\-]+)')),
    ('model update round', MODEL_WORDS, ran(r'name_update\.py', r'\s+start\s+([A-Za-z.\-]+)')),
    ('model update round', MODEL_WORDS, ran(r'name_update\.py', r'\s+(?:gate|finish|fix)\s+' + DATE + r'\s+([A-Za-z.\-]+)')),
    ('driver model script', MODEL_WORDS, re.compile(RUN + r'driver_models/([A-Z][A-Z.\-]{0,9})/\S+\.py')),
    ('driver sensitivity run', MODEL_WORDS, ran(r'sens\.py', r'\s+run()')),
    ('target publish (combine)', PUBLISH_WORDS, ran(r'combine\.py', r'\s+' + DATE + r'\s+([A-Za-z.\-]+)?')),
    ('nightly / page build', PUBLISH_WORDS, ran(r'(?:nightly|build_report|publish_pt)\.py', r'\b()')),
    # publish_check.py D only reads (should the page republish?); --stamp writes data/hourly_publish_state.json
    ('nightly / page build', PUBLISH_WORDS, ran(r'publish_check\.py', r'[^|;&\n]*\s--stamp\b()')),
    ('git commit', ('commit',), re.compile(r'\bgit\b[^|;&]*\bcommit\b()')),
    ('git push', ('push',), re.compile(r'\bgit\b[^|;&]*\bpush\b()')),
    ('GitHub write', ('pr', 'pull request', 'merge', 'github', 'comment', 'review'),
     re.compile(r'\bgh\s+api\b[^|;&]*(?:-X\s*|--method\s+)(?:POST|PUT|PATCH|DELETE)\b()')),
]
DATA_PATH = re.compile(PF + r'.*(?:/data/|/runs/|/scoring/|trades\.json$|\.jsonl$|\.csv$)')


def bash_actions(cmd, cwd=None, did=None):
    """The state-changing actions among the commands it runs (did: those commands, already read)."""
    out = []
    for seg in shell_writes.executed(cmd, cwd)[0] if did is None else did:
        for key, words, rx in BASH_ACTIONS:
            m = rx.search(seg)
            if m:
                sym = (m.group(1) or '').upper() if m.groups() else ''
                if key == 'target publish (combine)':  # combine D SYM [SYM...]: every name
                    syms = [x.upper() for x in re.findall(r'(?<=\s)([A-Z][A-Z.\-]{0,9})(?=\s|$)', seg[m.start():])]
                    out.append((key, words, syms))
                else: out.append((key, words, [sym] if sym else []))
    return out


def actions(tool, inp, cwd=None):
    """[(label, words, syms, file)] for a state-changing call."""
    if tool == 'Bash': return [(k, w, s, None) for k, w, s in bash_actions(inp.get('command'), cwd)]
    if tool in ('Edit', 'Write', 'NotebookEdit'):
        p = str(inp.get('file_path') or inp.get('notebook_path') or '')
        if DATA_PATH.search(p):
            m = re.search(r'/runs/[^/]+/([A-Z][A-Z.\-]{0,9})/', p)
            return [('project data write', (), [m.group(1)] if m else [], p)]
        return []
    if tool == 'Artifact':
        a = inp.get('action') or 'publish'
        if a not in ('publish', 'delete'): return []
        blob = json.dumps(inp)
        m = re.search(r'([A-Z][A-Z.\-]{0,9}) driver model|driver_model_([A-Z][A-Z.\-]{0,9})\.xlsx', blob)
        if m: return [('Sheet rebuild', SHEET_WORDS, [m.group(1) or m.group(2)], None)]
        return [('page publish' if a == 'publish' else 'page delete', PUBLISH_WORDS + ('delete', 'artifact'), [], None)]
    if tool == 'ArtifactData' and (inp.get('action') or '') in ('set', 'update', 'delete', 'batch'):
        return [('page data write', ('write', 'data', 'row', 'record', 'update', 'delete'), [], None)]
    return []


# ---- 1. freeze ----
MODEL_IMPORT = re.compile(r'\b(?:import|from)\s+(?:model_engine|model_sheet|name_update|model_drivers|scoped_finish)\b|'
                          r'(?:model_engine|model_sheet|name_update)\.(?:run|build|main|start|gate|finish|fix|sheet|link)\b')


MODEL_MODS = {'model_engine', 'model_sheet', 'name_update', 'model_drivers', 'scoped_finish'}


def runs_model(code, s):
    """Does this Python program load model code and name s? Read from the program, not from text inside its strings (a test of this check holds
    such text). A program that runs or loads code from text, or that cannot be parsed, is judged by its words."""
    folder = re.search(r'driver_models/' + re.escape(s) + r'(?![\w.-])', code)
    if not folder and not (MODEL_IMPORT.search(code) and re.search(r'["\']' + re.escape(s) + r'["\']', code)): return False
    try: N = list(ast.walk(ast.parse(code)))
    except (SyntaxError, ValueError): return True
    if any(isinstance(n, ast.Name) and n.id in ('exec', 'eval', 'compile', '__import__', 'import_module', 'runpy', 'importlib', 'subprocess')
           or isinstance(n, ast.Attribute) and n.attr in ('system', 'popen') or isinstance(n, (ast.Import, ast.ImportFrom)) and re.search(r'\b(?:subprocess|importlib|runpy)\b', ast.unparse(n))
           or folder and (isinstance(n, ast.Attribute) and ast.unparse(n) in ('sys.path', 'os.chdir', 'os.fchdir')
                          or isinstance(n, ast.ImportFrom) and n.module in ('sys', 'os') and {a.name for a in n.names} & {'path', 'chdir'}) for n in N): return True
    mods = {a.name.split('.')[-1] for n in N if isinstance(n, ast.Import) for a in n.names} | {str(n.module).split('.')[-1] for n in N if isinstance(n, ast.ImportFrom)} \
        | {a.name for n in N if isinstance(n, ast.ImportFrom) for a in n.names}
    return bool(mods & MODEL_MODS) and any(isinstance(n, ast.Constant) and n.value == s for n in N)


def freeze_hit(tool, inp, fz, cwd=None):
    if not fz: return None
    if tool == 'Bash':
        did, code, _, _ = shell_writes.executed(inp.get('command'), cwd)
        def given(names):
            """The frozen names among these words. A name left to a substitution, a variable or xargs may be any that a command here gives as a word of its own."""
            opened = not names or any(re.search('[$`\ue011]', w) for w in names)
            texts = names + ([a for d in did for a in d.plain.split()] if opened else [])
            return [s for s in fz if any(tok(s).search(t) for t in texts)]
        for cmd, key, syms in [(c, k, s) for c in did for k, _w, s in bash_actions('', did=[c])]:
            if key.startswith(('git', 'GitHub')): continue
            if key == 'target publish (combine)':
                if '--research' not in cmd: continue  # the nightly's plain re-mark keeps running
                k = next((i for i, a in enumerate(cmd.args) if a.endswith('combine.py')), None)
                syms = syms + given([a for a in cmd.args[k + 2:] if a != '--research'] if k is not None else [cmd])
            elif key == 'nightly / page build':
                if '--after-targets' not in cmd: continue
                syms = given(cmd.args[cmd.args.index('--after-targets') + 1:] if '--after-targets' in cmd.args else [cmd])
            elif key == 'driver sensitivity run':
                syms = given(cmd.args[cmd.args.index('run') + 1:] if 'run' in cmd.args else [cmd])
            for s in syms:
                if s in fz: return s, key
        for s, d in [(s, d) for s in fz for d in did]:
            if re.match(RUN + r'\S*\.py\b|.*\bpython', d.plain) and any(f'driver_models/{s}/' in x + '/' for x in d.near): return s, 'driver model script'
        for s, cmd, py in [(s, c, py) for s in fz for L, py in (([d.plain for d in did], False), (code, True)) for c in L]:
            if not py and re.search(r'driver_models/' + re.escape(s) + r'/', cmd) and re.search(r'\bpython', cmd): return s, 'driver model script'
            if py and runs_model(cmd, s) or not py and MODEL_IMPORT.search(cmd) and re.search(r'["\']' + re.escape(s) + r'["\']', cmd): return s, 'model code run inline'
        for s in fz:
            if 'driver_models/' + s in str(inp.get('command')) and shell_writes.writes_or_will(inp['command'], lambda p: f'driver_models/{s}/' in str(p), needles=(f'driver_models/{s}/',), cwd=cwd): return s, 'model file edit'
        return None
    if tool in ('Edit', 'Write', 'NotebookEdit'):
        p = str(inp.get('file_path') or inp.get('notebook_path') or '')
        for s in fz:
            if re.search(r'/(?:runs/[^/]+|driver_models)/' + re.escape(s) + r'/', p): return s, 'model file edit'
        return None
    if tool in ('Artifact', 'mcp__Claude_Docs__update', 'mcp__Claude_Docs__batch'):
        blob = json.dumps(inp)
        for s in fz:
            if re.search(re.escape(s) + r' driver model|driver_model_' + re.escape(s) + r'\.xlsx', blob): return s, 'Sheet rebuild'
        urls = sheet_urls(fz)
        u = str(inp.get('url') or inp.get('from_url') or '').rstrip('/')
        if u in urls and (inp.get('action') or 'publish') in ('publish', 'delete'): return urls[u], 'Sheet rebuild'
    return None


# ---- 2. say it first ----
def _entries(path):
    try:
        with open(path, encoding='utf-8') as f:
            for l in f:
                try: yield json.loads(l)
                except ValueError: continue
    except OSError: return


def thread_state(path):
    """(is a thread session, text of the latest post_message or None)."""
    wake, last = False, None
    for e in _entries(path):
        if e.get('isSidechain'): continue
        m = e.get('message') or {}
        c = m.get('content')
        if e.get('type') == 'user' and not wake:
            t = c if isinstance(c, str) else ' '.join(str(x.get('text') or '') for x in c or [] if isinstance(x, dict) and x.get('type') == 'text')
            if '<wake' in t: wake = True
        if e.get('type') == 'assistant':
            for x in c or []:
                if isinstance(x, dict) and x.get('type') == 'tool_use' and x.get('name') == POST:
                    last = str((x.get('input') or {}).get('text') or '')
    return wake, last


def names_it(line, label, words, syms, path):
    low = (line or '').lower()
    if not low: return False
    if path:
        stem = os.path.splitext(os.path.basename(path))[0].lower()
        if stem not in low and os.path.basename(path).lower() not in low: return False
    elif words and not any(re.search(r'\b' + re.escape(w) + (r'\b' if len(w) < 3 else ''), low) for w in words): return False
    return all(tok(s).search(line or '') for s in syms if s)


def deny(reason):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                             'permissionDecisionReason': reason}}))


GATE_OUT = re.compile(PF + r'valuation/runs/' + DATE + r'/[A-Z][A-Z.\-]{0,9}/gate/shard_[A-Za-z0-9_\-]+\.json$')


def check(tool, inp, transcript, fz=None, sub=False, cwd=None):
    if tool.startswith('mcp__hearthbot__'): return None
    fz = frozen() if fz is None else fz
    hit = freeze_hit(tool, inp, fz, cwd)
    if hit:
        s, what = hit
        return (f'MODEL FREEZE (Kilian 2026-11-30: "block tt and be model work"; "nothing until i say it gets a driver"). {s} is '
                f'frozen in valuation/data/driver_model_wait.json, so this {what} is refused. No override. Do not touch {s}\'s '
                f'model, Sheet or target; tell Kilian in chat what you wanted to do and why, and wait for him to say it gets a driver model.')
    acts = actions(tool, inp, cwd)
    if sub: acts = [a for a in acts if not (a[3] and GATE_OUT.search(a[3]))]
    if not acts: return None
    wake, last = thread_state(transcript)
    if not wake: return None
    for label, words, syms, path in acts:
        if not names_it(last, label, words, syms, path):
            need = f'the file name "{os.path.basename(path)}"' if path else 'one of: ' + ', '.join(f'"{w}"' for w in words)
            if syms: need += ' and the ticker ' + ', '.join(s for s in syms if s)
            return (f'SAY IT FIRST (Kilian 2026-11-30: "strictly enforce telling me what you are doing as you do it in chat"). '
                    f'This is a {label}. Before it, post one chat line with mcp__hearthbot__post_message saying what you are '
                    f'about to do and why; it must contain {need}. Your latest chat line '
                    + ('does not name it.' if last else 'is missing (nothing posted yet).') + ' Then run it.')
    return None


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    sub = bool(d.get('agent_id')) or '/subagents/' in str(d.get('transcript_path') or '')
    r = check(d.get('tool_name') or '', d.get('tool_input') or {}, d.get('transcript_path') or '', sub=sub, cwd=d.get('cwd'))
    if r: deny(r)


if __name__ == '__main__':
    try: main()
    except Exception as e:  # a broken check must not silently pass a frozen name: refuse only clear freeze hits above
        sys.stderr.write(f'model_work_check error: {e}\n')
