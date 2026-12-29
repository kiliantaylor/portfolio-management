#!/usr/bin/env python3
"""PreToolUse hook: a step that a deny rule in the settings repo's .claude/settings.json refuses is told which rule it was and what to change.

Kilian 2026-12-28: "you should also never write permissions that block without giving claude a reason so it knows what exactly to fix". The app's own words for
such a refusal are only "Permission to use Bash with command ... has been denied". On 2026-12-27 the Intel thread met it three times on a scratch folder of its
own called runs, could not tell why, and was about to ask him for a permission that was not needed.

The rules stay as they are; where one matches, this check answers first, with the reason. Where one only may match (loose), the call goes on with a note that names the rule, which arrives with the app's refusal if there is one.
It has to speak in every case the app refuses, or the refusal is silent
again: on 2026-12-29 two of Alphabet's were, because the reader of 12-28 knew only short commands. How the app matches is measured, not assumed: deny_rule_lab.py
runs the installed app against a stub model on this machine, executes nothing, and compares the two. What it showed on 2026-12-29 (app 2.1.358):
  part    each command of a line, a loop or a $( ) by itself; NAME=value, timeout, env, xargs, sudo and the like in front, and a folder in front of the name, are skipped;
          where output is redirected to and the text of a heredoc do not count;
  whole   the line as one piece from its first command to its end, so `rm -f /tmp/a; ls runs/x` meets the rule on runs/ although the delete is elsewhere;
  long    in a command of more than 10,000 characters, the whole text from any word on, heredocs, comments and quoted text included, and without the rule's last *.
WHY has a reason and a way on for every rule; the test fails on a rule in settings.json that has none.
    python3 deny_rule_check.py why FILE   which rule refuses the command kept in FILE
Tests: python3 plugins/thread-guard/hooks/test_deny_rule_check.py; against the app itself: python3 plugins/thread-guard/hooks/deny_rule_lab.py
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glob_args  # noqa: F401  (`why` may be called with a glob that finds two copies)
import data_delete_check as DD
import settings_repo
import shell_writes as SW

DATA = 'forecast, run, scoring and book data is never deleted by hand (RULES 34; Kilian 2026-11-30: "don\'t delete data ever unless it\'s in scope")'
# (rules it is for, why the rule is there, what to do instead)
WHY = (
    (re.compile(r'Bash\((?:rm|unlink|shred|truncate|find|git rm|git -C \* rm) '), DATA,
     'The rule goes by the words of the command, so it also catches a scratch copy whose path holds one of these names. '
     'A scratch copy: leave the delete out and send the rest as it was; for a clean start make a new folder with mktemp -d. '
     'The project\'s own data: it stays. If a file truly must go, ask Kilian on a decision card, naming the file and why.'),
    (re.compile(r'Bash\((?:cp -|rsync |git clone )'), 'the project folder and its big folders are never copied whole (RULES 37)',
     'Copy only the files you need, each by its own path. To try out sizing: python3 /mnt/project-files/valuation/sizing_dry.py D [--set KEY=VALUE], which changes nothing live.'),
    (re.compile(r'Bash\(git \*(?:--no-verify|core\.hooks)'), 'the project\'s check before each commit cannot be skipped (RULES 35)',
     'Commit without it: python3 /mnt/project-files/valuation/safe_commit.py -m "MSG" PATH... If the check refuses the commit, fix what it names. '
     'If the words only stand in the commit message, reword the message.'),
    (re.compile(r'mcp__Google_Sheets__'), 'sessions do not write to Google Sheets (RULES 17)',
     'The nightly run updates the model Sheets from the engine: change the model with model_engine.py run, and the Sheet follows.'),
)
SKIP = re.compile(r'[A-Za-z_]\w*=')
LONG = 10000   # characters up to which the app reads a command part by part
FRONT = {'timeout', 'time', 'nice', 'nohup', 'stdbuf', 'env', 'xargs', 'sudo', 'doas', 'command', 'builtin', 'exec', 'watch', 'setsid', 'ionice', 'noglob', 'strace', 'flock', '\\'}
RUNS_ON = {'timeout', 'time', 'nice', 'nohup', 'stdbuf'}   # after these the app still reads the rest of the line as one piece
VERBS = {'rm', 'unlink', 'shred', 'truncate', 'find', 'git', 'cp', 'rsync'}
HOW = {'whole': 'The app reads a line that begins with this command as one piece to its end, so words of a later command count too. Send this command in a call of its own, or leave it out.',
       'long': f'A command of more than {LONG:,} characters is not read part by part: the rule meets any words in it, also inside a script being written. '
               'Save the script with the Write tool first, then run it and the rest in short calls.'}


def rules():
    """The deny rules this thread's app loaded: those of its own copy of the settings repo."""
    out = []
    for d in settings_repo.folders():
        try:
            with open(os.path.join(d, '.claude', 'settings.json'), encoding='utf-8') as f: out += json.load(f)['permissions']['deny']
        except (OSError, ValueError, KeyError, TypeError): continue
    return list(dict.fromkeys(out))


def why(rule):
    """(why the rule is there, what to do instead); None for a rule nobody gave a reason."""
    return next(((w, fix) for rx, w, fix in WHY if rx.match(rule)), None)


def segments(text):
    """Each command the shell would run, in order: (its words without redirects, whether a keyword such as if or { stood in front). NAME=value in front is gone."""
    R = DD.Deletes(text)
    def read(t):
        for ln, _, subs in SW.read_shell(t)[0]:
            seg = []
            for w in R.tokens(ln) + [';']:
                if w not in SW.SEPS: seg.append(w); continue
                if seg: yield one(seg)
                seg = []
            for s in subs: yield from read(s)
    def one(seg):
        words, k = [], 0
        while k < len(seg):
            if re.fullmatch(r'\d*(?:>>?|<|>\||&>>?|>&)', seg[k]):
                k += 2
                if words and words[-1].isdigit(): words.pop()   # the 2 of 2>/dev/null, read as a word of its own
                continue
            words.append(re.sub('\ue011\\d+\ue012', '$(...)', SW.unlit(seg[k]).translate(SW.UNMASK))); k += 1
        inside = False
        while words and (words[0] in SW.KEYWORDS or SKIP.match(words[0])): inside |= words.pop(0) in SW.KEYWORDS - {'time'}
        return words, inside
    return [s for s in read(text) if s[0]]


def readings(words):
    """The ways the app may read one command: as it stands, and without what stands in front of it (timeout 5, env A=1, xargs -n1) or a folder in its name."""
    words = [words[0].lstrip('\\ ') or words[0]] + words[1:]; out = [words]
    if words[0].rsplit('/', 1)[-1] in FRONT: out += [words[i:] for i in range(1, len(words)) if words[i].rsplit('/', 1)[-1].lstrip('\\') in VERBS]
    out += [[w[0].rsplit('/', 1)[-1].lstrip('\\')] + w[1:] for w in out if w[0] and w[0].rsplit('/', 1)[-1].lstrip('\\') in VERBS and w[0] not in VERBS]
    return [' '.join(w) for w in out]


def commands(text): return [c for w, _ in segments(text) for c in readings(w)]


def pattern(rule, long=False):
    """What the rule's text inside Bash( ) matches; * is any text. For a long command: from any word on, without the last *."""
    body = rule[len('Bash('):-1]
    if body.endswith(':*'): body = body[:-2] + '*'
    if not long: return re.compile('.*'.join(map(re.escape, body.split('*'))), re.S)
    parts = re.split(r'(\*| +)', body.rstrip('*').rstrip())   # a space in the rule is met by the edge of a word too: "rm * runs/*" by rm a; ls /tmp/runs/b
    rx = ''.join('.*?' if x == '*' else r'(?:\s+|(?<!\w)(?=\w)|(?<=\w)(?!\w))' if x.isspace() else re.escape(x) for x in parts if x)
    return re.compile(r'(?<![\w-])' + rx, re.S)


def meets(text, deny):
    """(rule, the words it met, how the app read them: part, whole or long); None."""
    deny = [r for r in deny if r.startswith('Bash(')]
    segs = segments(text)
    whole = []
    if len(segs) > 1 and not segs[0][1] and not re.match(r'(?:\s+|#[^\n]*\n)*(?:\(|\$\(|`)', text):
        line = [w for ws, _ in segs for w in ws + [';']][:-1]
        if line[0] in RUNS_ON: line = line[next((i for i in range(1, len(segs[0][0])) if line[i] in VERBS), 0):]
        whole = [' '.join(line)]
    for how, texts in (('part', [c for w, _ in segs for c in readings(w)]), ('whole', whole)):
        for t in texts:
            for r in deny:
                if pattern(r).fullmatch(t): return r, t, how
    return loose(text, deny) if len(text) > LONG else None


def loose(text, deny):
    """(rule, the words it could meet, 'long') read as the app reads a long command. In a short one the app now and then does the same, after a pipe for one: then this is a may-be."""
    for t in dict.fromkeys((text, re.sub(r'["\']', '', text), re.sub(r'["\'\\]', '', text))):
        for r in deny:
            m = r.startswith('Bash(') and pattern(r, True).search(t)
            if m: return r, m[0], 'long'
    return None


def note(tool, inp, deny=None):
    """For a call this check lets by though a rule may meet it: what to do should the app refuse it. The app hands this over with its refusal."""
    hit = loose(str(inp.get('command') or ''), rules() if deny is None else deny) if tool == 'Bash' else None
    if not hit: return None
    reason, fix = why(hit[0]) or ('nobody wrote down why it is there', 'Tell the coordinator that it needs a reason in deny_rule_check.py.')
    return (f'ONLY IF the app refuses this call with "Permission to use Bash with command ...": the rule is {hit[0]} in .claude/settings.json, met by `{short(hit[1], 160)}`. Why: {reason}. '
            f'What to change: send each command in a call of its own. {fix} A permission from Kilian would not help, so never ask him for one. If the call ran, there is nothing to do.')


def short(s, n=300):
    """The start and the end of what a rule met: the words it goes by stand there."""
    return s if len(s) <= n else f'{s[:n // 2]} [...] {s[-(n // 2):]}'


def check(tool, inp, deny=None):
    deny = rules() if deny is None else deny
    hit = meets(str(inp.get('command') or ''), deny) if tool == 'Bash' else next(((r, tool, 'part') for r in deny if r == tool), None)
    if not hit: return None
    rule, part, how = hit
    reason, fix = why(rule) or ('nobody wrote down why it is there, which is a fault in the rule', 'Leave out the part it names, and tell the coordinator that this rule needs a reason in deny_rule_check.py.')
    if how != 'part': fix = f'{HOW[how]} If that command alone is refused too: {fix}'
    return (f'SETTINGS RULE: only this part of the call is refused: `{short(part)}`\nThe rule: {rule} in .claude/settings.json.\nWhy: {reason}.\nWhat to change: {fix}\n'
            'Nothing in the call ran. Changing the command is what gets it through; a permission from Kilian would not, so never ask him for one.')


def main():
    if sys.argv[1:2] == ['why']:   # why FILE: what refuses the command kept in FILE; it is read, not run
        with open(sys.argv[2], encoding='utf-8') as f: inp = {'command': f.read()}
        print(check('Bash', inp) or note('Bash', inp) or 'No deny rule meets this command. Auto mode names itself in its refusals and gives a reason.'); return
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    n = None if r else note(d.get('tool_name') or '', d.get('tool_input') or {})
    if n: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': n}}))
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'deny_rule_check error: {e}\n')
