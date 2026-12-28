#!/usr/bin/env python3
"""PreToolUse hook: a step that a deny rule in the settings repo's .claude/settings.json refuses is told which rule it was and what to change.

Kilian 2026-12-28: "you should also never write permissions that block without giving claude a reason so it knows what exactly to fix". The app's own words for
such a refusal are only "Permission to use Bash with command ... has been denied". On 2026-12-27 the Intel thread met it three times on a scratch folder of its
own called runs, could not tell why, and was about to ask him for a permission that was not needed.

This check refuses nothing the app lets through: it reads the same rules and, where one matches, answers first, with the reason. The rules stay as they are, and
where this reader misses a match the app still refuses. How the app matches was tried out on 2026-12-28 with paths that do not exist: each command of a line,
a loop or a $( ) by itself; NAME=value and timeout in front are skipped, quotes are taken off; where output is redirected to and the text of a heredoc do not count.
WHY has a reason and a way on for every rule; the test fails on a rule in settings.json that has none.
Tests: python3 plugins/thread-guard/hooks/test_deny_rule_check.py
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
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


def commands(text):
    """Each command the shell would run, as the app compares it: words without quotes, redirects, keywords, settings or timeout in front."""
    R = DD.Deletes(text)
    def read(t):
        for ln, _, subs in SW.read_shell(t)[0]:
            seg = []
            for w in R.tokens(ln) + [';']:
                if w not in SW.SEPS: seg.append(w); continue
                yield from one(seg); seg = []
            for s in subs: yield from read(s)
    def one(seg):
        words, k = [], 0
        while k < len(seg):
            if re.fullmatch(r'\d*(?:>>?|<|>\||&>>?|>&)', seg[k]): k += 2; continue
            words.append(SW.unlit(seg[k]).translate(SW.UNMASK)); k += 1
        while words and (words[0] in SW.KEYWORDS or SKIP.match(words[0]) or words[0] in ('timeout', 'time', 'nice', 'nohup', 'stdbuf')):
            if words.pop(0) == 'timeout':
                while words and (words[0].startswith('-') or re.fullmatch(r'[\d.]+[smhd]?', words[0])): words.pop(0)
        if words: yield re.sub('\ue011\\d+\ue012', '$(...)', ' '.join(words))
    return list(read(text))


def pattern(rule):
    """What the rule's text inside Bash( ) matches; * is any text."""
    body = rule[len('Bash('):-1]
    if body.endswith(':*'): body = body[:-2] + '*'
    return re.compile('.*'.join(map(re.escape, body.split('*'))), re.S)


def check(tool, inp, deny=None):
    deny = rules() if deny is None else deny
    if tool != 'Bash': hit = next(((r, tool) for r in deny if r == tool), None)
    else:
        cmds = commands(str(inp.get('command') or ''))
        hit = next(((r, c) for c in cmds for r in deny if r.startswith('Bash(') and pattern(r).fullmatch(c)), None)
    if not hit: return None
    rule, part = hit
    reason, fix = why(rule) or ('nobody wrote down why it is there, which is a fault in the rule', 'Leave out the part it names, and tell the coordinator that this rule needs a reason in deny_rule_check.py.')
    return (f'SETTINGS RULE: only this part of the call is refused: `{part[:300]}`\nThe rule: {rule} in .claude/settings.json.\nWhy: {reason}.\nWhat to change: {fix}\n'
            'Nothing in the call ran. Changing the command is what gets it through; a permission from Kilian would not.')


def main():
    try: d = json.load(sys.stdin)
    except ValueError: return
    r = check(d.get('tool_name') or '', d.get('tool_input') or {})
    if r: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': r}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'deny_rule_check error: {e}\n')
