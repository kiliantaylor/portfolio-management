#!/usr/bin/env python3
"""What a study's design must pin down before its code exists (RULES 66; Kilian 2026-12-24: "I started the study's code before it
measured a sector rally on the right peers, so it went back for fixes and several rounds of review and test runs. I TOLD YOU TO
STOP LETTING THIS HAPPEN ALREADY!!!!", and "A saved note doesn't block anything by itself").

The incident (valuation/adhoc/sector_rally_1224): the rule read a stock's 10 closest peers, the test counted a sector rally on the
whole industry group, so a rally of device makers alone, Abbott's on 2026-11-04, counted as the stock's own. The design named the
rule's peers and not the test's, its review passed it, and the code was written and run before anyone saw it.

`approach_gate.py scope DESIGN.md` checks the design with no reviewer and records it. Until a recorded design names a study's file,
that file cannot be written or run, a scratch copy or a trial run included (gate); `fix` checks the design again before its one
review, and shows the reviewer the lines as they were first recorded when they changed since. The design holds these lines (HELP):
  Rule / Measure   one for each rule tested and each thing measured: the companies, dates and peers it is taken over, spelled out;
  Difference       for every one of the three where a measure is taken over something else than its rule: why that is right;
  Case             each case Kilian raised, in his words, put through a named measure on real numbers. It must come out as what he
                   calls it, and its figures must stand in the data file named or in what a run of the script named printed.
Whether the lines are true, complete and well explained is the reviewer's to judge (ASK).
Tests: python3 test_study_scope.py
"""
import json, os, re, time

FIELDS = ('companies', 'dates', 'peers')
LINE = re.compile(r'^[\s*_>#-]*(Rule|Measure|Difference|Case)[*_]*\s*:[*_]*\s*(.+)$', re.M)
SAYS = r'^[\s*_>#-]*{}[*_]*\s*:[*_]*[ \t]*(\S.*)$'
NONE = re.compile(SAYS.format('Measures nothing'), re.M)
SAME = re.compile(SAYS.format('Measurement unchanged'), re.M)
NO_CASE = re.compile(SAYS.format('No case raised'), re.M)
NO_RULE = re.compile(SAYS.format('No rule tested'), re.M)

HELP = '''Lines the design needs, each on one line:
Rule: NAME | companies: ... | dates: ... | peers: ...
Measure: NAME | companies: ... | dates: ... | peers: ...      (one for each thing measured; with several rules add "| of: RULE NAME")
Difference: MEASURE NAME | peers: why it is right that they differ from the rule's      (for each of the three that is not word for word the rule's)
Case: "Kilian's words" | measure: MEASURE NAME | he calls it: ... | comes out as: ... | figures: ... | from: SCRIPT OR DATA FILE
Spell out what each is taken over, also when it is taken from an earlier study; write "none" with the reason where there are no peers. Work a case with a scratch script outside the study folders, which needs no review.
In place of a line that does not apply: "No rule tested: why", "No case raised: where you looked", or, for code that measures nothing (a data pull), "Measures nothing: why" alone.'''

ASK = '''WHAT IS EACH THING TAKEN OVER? Kilian, 2026-12-24, on a study whose code was written before its design measured a sector rally on the right peers: "I TOLD YOU TO STOP LETTING THIS HAPPEN ALREADY!!!!". The rule read a stock's 10 closest peers and the test counted a rally on the whole industry group, so a rally of device makers alone counted as the stock's own; the design named only the rule's peers, and its review passed it. Code has checked that the lines Rule, Measure, Difference and Case are there. You check that they are right, and write one line for each measure, "Taken over <measure>: ...", before your problems:
- Is every quantity the study computes and reads a result from there, each with its own line? One that is missing, or whose companies, dates or peers cannot be told from its line, is rework: name it.
- Is each measure taken over what the rule it judges reads? Where it differs, does the reason hold: would a move the rule sees also be seen by the measure, and the other way round? Work out one move that only one of them would see. If such a move plausibly occurs, it is rework: say what to measure over instead. The same words on two lines for things the Method computes differently are rework too.
- Is every case Kilian raised about this subject there? Look for them in his words below. One that is missing is rework, and so is "No case raised" when he raised one.
- Is each case worked through that very measure, with the same formula and peers, on the real date and the real numbers? Open the script or data it names. A case worked another way than the study will measure it shows nothing.
- "Measures nothing" or "Measurement unchanged" is rework when the code computes a figure somebody reads as a result, or the change touches what a figure is taken over.'''


def norm(t): return re.sub(r'\s+', ' ', str(t or '')).strip(' .;*_`').lower()


def rows(design):
    """[(kind, name, {field: text})] of the design's lines; a line with no | is prose."""
    out = []
    for k, rest in LINE.findall(design or ''):
        if '|' not in rest: continue
        name, *cells = [c.strip() for c in rest.strip().strip('|').split('|')]
        out.append((k, name, {norm(a): b.strip() for a, _, b in (c.partition(':') for c in cells)}))
    return out


def missing(design, small=False):
    """What the design does not pin down, by its text alone. small: a fix of code that exists, which may leave the measurement as it is."""
    if NONE.search(design or '') or small and SAME.search(design or ''): return []
    R, out = rows(design), []
    of = lambda kind: [(n, c) for k, n, c in R if k == kind]
    rules, measures, cases = of('Rule'), of('Measure'), of('Case')
    if not rules and not NO_RULE.search(design): out.append('no Rule line: which companies, dates and peers does the rule being tested read?')
    if not measures: out.append('no Measure line: which companies, dates and peers is each thing measured taken over?')
    for kind, group in (('Rule', rules), ('Measure', measures)):
        for n, c in group:
            for f in FIELDS:
                if not norm(c.get(f)): out.append(f'{kind} "{n}": its {f} are not given')
    why = {}
    for n, c in of('Difference'): why.setdefault(norm(n), {}).update({k: v for k, v in c.items() if norm(v)})
    names = {norm(n): c for n, c in rules}
    for n, c in measures if rules else []:
        rule = names.get(norm(c.get('of'))) if len(rules) > 1 else rules[0][1]
        if rule is None: out.append(f'Measure "{n}": with several rules, "of:" has to name the one it judges'); continue
        for f in FIELDS:
            if norm(c.get(f)) and norm(rule.get(f)) and norm(c[f]) != norm(rule[f]) and f not in why.get(norm(n), {}):
                out.append(f'Measure "{n}": its {f} are "{c[f]}" and the rule\'s are "{rule[f]}". Measure over the same, or say on a Difference line why this is right')
    if not cases and not NO_CASE.search(design): out.append('no Case line: which case did Kilian raise, and what does the measure say of it?')
    for n, c in cases:
        for f in ('measure', 'he calls it', 'comes out as', 'figures', 'from'):
            if not norm(c.get(f)): out.append(f'Case {n}: "{f}:" is not given')
        if norm(c.get('measure')) and norm(c['measure']) not in [norm(m) for m, _ in measures]: out.append(f'Case {n}: "{c["measure"]}" is not one of the Measure lines')
        a, b = c.get('he calls it'), c.get('comes out as')
        if norm(a) and norm(b) and norm(a) != norm(b): out.append(f'Case {n}: he calls it "{a}" and the measure makes it "{b}", so the measure is wrong: change what it is taken over')
    return out


def figures(text):
    """The numbers in a text, dates left out."""
    text = re.sub(r'\b\d{4}-\d\d(?:-\d\d)?\b', ' ', str(text or ''))
    return [x.replace(',', '').rstrip('.') for x in re.findall(r'(?<![\w.])\d[\d,]*(?:\.\d+)?', text)]


def runs_it(cmd, p):
    """Does this command execute script p, for real (no trial)?"""
    import approach_gate as g, shell_writes
    if g.tries(cmd): return False
    rx = re.compile(r'(?:^|[\s/])(?:python[0-9.]*|bash|sh)\s+(?:-(?![mc]\b)\S+\s+)*["\']?(?:\S*/)?' + re.escape(os.path.basename(p)) + r'(?![\w.-])')
    return any(rx.search(x.plain) for x in shell_writes.executed(cmd)[0])


def unproven(design, his, outputs, where=''):
    """Cases whose words are not his, or whose figures no source shows. his: the texts he wrote; outputs: [(command, what it printed)]."""
    out, said = [], [norm(t) for t in his]
    if NONE.search(design or ''): return out
    for k, n, c in rows(design):
        if k != 'Case': continue
        quote = norm(n.strip('"\u201c\u201d '))
        if not any(quote in t for t in said): out.append(f'Case {n}: these are not his words as this session read them from the server. Read the message with mcp__hearthbot__read_messages_by_id and quote it')
        src = (c.get('from', '').strip('` ').split() or [''])[0].rstrip('`,;')
        if not src: continue
        p = at(src, where)
        if not os.path.isfile(p) or p == os.path.normpath(where or '/'): out.append(f'Case {n}: "from:" names no script or data file that is there ({src})'); continue
        if p.endswith(('.py', '.sh')): shown = [o for cmd, o in outputs if runs_it(cmd, p)]   # a number typed into a script, or shown by reading it, did not come out of it
        else:
            with open(p, encoding='utf-8', errors='replace') as f: shown = [f.read()]
        want, have = figures(c.get('figures')), {x for o in shown for x in figures(o)}
        lack = [x for x in want if x not in have]
        if not want: out.append(f'Case {n}: "figures:" has no number')
        if lack: out.append(f'Case {n}: {", ".join(lack)} is neither in {src} nor in what a run of it printed in this session (a trial is no source). Print the figures as the design writes them')
    return out


WHY = ('WHAT IS IT MEASURED OVER (Kilian 2026-12-24: "I TOLD YOU TO STOP LETTING THIS HAPPEN ALREADY!!!!"): a study\'s code is written and run only once its design says '
       'what each measurement is taken over and works the cases he raised. ')


def refusal(L):
    return (WHY + '\n- ' + '\n- '.join(L) + '\n' + HELP)


# ---- what approach_gate.py calls ----
def _file(log): return os.path.splitext(log)[0] + '.scopes'


def recorded(log):
    try:
        with open(_file(log), encoding='utf-8') as f: return [json.loads(l) for l in f if l.strip()]
    except OSError: return []


def is_code(f):
    import study_results
    return study_results.is_study(f) and not study_results.routine(f)


def at(name, where):
    """The file a design means: beside the design, else from the project's folders, as names are often written there."""
    import approach_gate as g
    P = [g._abs(name, d) for d in (os.path.dirname(where), '/mnt/project-files', '/mnt/project-files/valuation')]
    return next((p for p in P if os.path.isfile(p)), P[0])


def files(design, where):
    """The study code a design names."""
    import approach_gate as g
    return [f for f in (at(n, where) for n in g.code_names(design)) if is_code(f)]


def gaps(design, log, where, small=False):
    """'' when the design pins everything down, else the refusal."""
    import approach_gate as g
    L = missing(design, small) or unproven(design, [m['body'] for m in g.his_ids(log)[1].values()], printed(log), where)
    return refusal(L) if L else ''


def printed(log):
    """[(command, output)] of every command this session ran without a refusal or an error."""
    import approach_gate as g
    out, cmds = [], {}
    for d in g._lines(log):
        c = (d.get('message') or {}).get('content')
        for b in c if isinstance(c, list) else []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and b.get('name') == 'Bash': cmds[b.get('id')] = str((b.get('input') or {}).get('command') or '')
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in cmds and not b.get('is_error'): out.append((cmds[b['tool_use_id']], g._flat(b.get('content'))))
    return out


def lines(design): return '\n'.join(l.strip() for l in design.split('\n') if LINE.match(l) and '|' in l or any(x.match(l) for x in (NONE, SAME, NO_CASE, NO_RULE)))


def scope(path, log):
    """approach_gate.py scope DESIGN.md: check a study's design and open its files."""
    import approach_gate as g
    where = g._abs(path, os.getcwd()); design = (g.disk(where) or b'').decode('utf-8', 'replace')
    names = g.code_names(design)
    if not names: print('NOT RECORDED: the design names no code under "Files:".'); return 1
    no = gaps(design, log, where, small=all(g.saved_text(at(n, where)) is not None for n in names))
    if no: print('NOT RECORDED. ' + no); return 1
    with open(_file(log), 'a', encoding='utf-8') as f: f.write(json.dumps(dict(t=time.time(), design=where, files=names, paths=[at(n, where) for n in names], lines=lines(design)), ensure_ascii=False) + '\n')
    print('Recorded. These can be written and run now: ' + ', '.join(names) + '. A scratch copy keeps the file name.'); return 0


def planned(log):
    """File names of the study code in every design this session wrote."""
    import approach_gate as g
    docs = {}
    for d in g._lines(log):
        c = (d.get('message') or {}).get('content')
        for b in c if isinstance(c, list) else []:
            if not isinstance(b, dict) or b.get('type') != 'tool_use': continue
            i = b.get('input') or {}
            if b.get('name') in g.WRITERS: docs[str(i.get('file_path') or '')] = 1
            elif b.get('name') == 'Bash' and '.md' in str(i.get('command')):
                cd = re.search(r'(?:^|[;&|(\n]\s*)cd\s+([^\s;&|)]+)', i['command'])
                for w in re.findall(r'(?:>|\btee\s)\s*["\']?([\w./~-]+\.md)\b', i['command']): docs[g._abs(w, cd[1].strip('"\'') if cd else '')] = 1
    return {os.path.basename(f) for p in docs if p.endswith('.md') for f in files((g.disk(p) or b'').decode('utf-8', 'replace'), p)}


def copies(tool, inp, log, cwd):
    """Files this call writes or runs that carry the name of planned study code, wherever they stand."""
    import approach_gate as g, shell_writes, study_results
    if tool in g.WRITERS:
        p = str(inp.get('file_path') or '')
        return [g._abs(p, cwd)] if p.endswith('.py') and os.path.basename(p) in planned(log) else []
    cmd = str(inp.get('command') or '')
    names = tuple(n for n in planned(log) if n in cmd) if tool == 'Bash' and '.py' in cmd else ()
    if not names: return []
    hit = lambda p: os.path.basename(str(p)) in names
    got = [] if g.trial_call(cmd) else shell_writes.writes_to(cmd, hit, needles=names, cwd=cwd or None, by_name=True)
    out = list(names) if got is True else [str(p) for p in got or []]
    for x in shell_writes.executed(g.tried(cmd) or cmd, cwd or None)[0]:
        for m, n in study_results.PY.findall(x.plain):
            n = n.strip('"\'')
            if not m and hit(n) and g.unsaved(g._abs(n, x.cwd or cwd)): out.append(g._abs(n, x.cwd or cwd))
    return out


def covered(f, rows):
    """Does a recorded design name this file? One of the project by its folder too, a scratch copy by its name."""
    import approach_gate as g
    home = lambda p: bool(g.PROJECT.match(p))
    return any(f == p or os.path.basename(f) == os.path.basename(p) and (not home(f) or not home(p) and g.same_file(f, n)) for r in rows for n, p in zip(r['files'], r['paths']))


def gate(tool, inp, writes, runs, log, cwd=''):
    """Why a call may not write or run a study's code now ('' = it may). runs: only code that is not in its repository's last commit."""
    import approach_gate as g
    rows = recorded(log)
    f = next((f for f in [*writes, *[r for r in runs if g.unsaved(r)]] if is_code(f) and not covered(f, rows)), '') or next((f for f in copies(tool, inp, log, cwd) if not covered(f, rows)), '')
    return f and (WHY + f'No recorded design names {os.path.basename(f)}. Put these lines in DESIGN.md with the file under "Files:", then run python3 {g.HERE}/approach_gate.py scope DESIGN.md (no reviewer).\n' + HELP)


def for_reviewer(log, files, design):
    """What the one review of a study is told."""
    names = {os.path.basename(f) for f in files}
    first = next((r for r in recorded(log) if names & {os.path.basename(n) for n in r['files']}), None)
    if not first or first['lines'] == lines(design): return ASK
    return ASK + '\nThese lines changed after the code was begun. Ask of each change whether a result led to it. As first recorded:\n' + first['lines']
