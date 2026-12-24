#!/usr/bin/env python3
"""PreToolUse hook: no whole-file reads of big files (Kilian 2026-12-07: "start logging all token usage and identify ways you
can be more efficient going forward ... anything you identify should be automatically passed to future claudes").

Every tool result stays in the context and is re-read (as cached input) on every later call of the session, so a 70 KB
METHOD.md read whole costs ~18k tokens on each of the next hundred calls. Refused: a Read with no offset/limit, or a Bash
`cat`/`less`/`more` of one file with no pipe after it, when the file is over BIG_BYTES (60 KB). The message names the cheap
route: grep -n for the section, then Read with offset/limit (or sed -n 'A,Bp'). Reading it in parts with offset/limit is
always allowed, so nothing is out of reach.

0.2.46 (Kilian 2026-12-14, "clearly it's not working"): the lessons were only advice, and 7 days still logged 70 Read,
90 Bash and 33 WebFetch results over 20k chars. Now enforced:
  - Read: refused when the file is over BIG_BYTES (20 KB) and the call has no limit or a limit over MAX_LINES (500).
  0.2.47: the Bash and WebFetch rewrites are OFF (REWRITE = False): the environment refuses updatedInput, which broke every
  WebFetch in subagents. Only the Read refusal is live.
  - Bash (off): every foreground command is rewritten (updatedInput) to run through cap_output.py: output past CAP (12k chars)
    is cut to its head and tail, the full text saved to a file the cut line names. The command runs in the same shell
    (cd persists), keeps its exit code and is never killed by a closed pipe. Left as is: run_in_background, commands
    that background a job (&, nohup, setsid, disown) or can leave the shell early (exit, exec, set -e), non-bash shells.
  - WebFetch: the prompt gets a length cap appended (the fetch model's answer is the result).
  - Bash: a sleep of 20 s or more gets a note to wait for the work itself (2026-12-24: 254 sleeps held threads up 5.0 h in a week).
Tests: python3 plugins/thread-guard/hooks/test_token_check.py
"""
import json, os, re, shlex, sys

BIG_BYTES = int(os.environ.get('TOKEN_CHECK_BIG_BYTES', '20000'))
MAX_LINES = 500
HERE = os.path.dirname(os.path.abspath(__file__))
WRAPPED = '__tg_o='
NO_WRAP = re.compile(r'(?:^|[;&|(\s])(?:(?:exit|exec|nohup|setsid|disown)\b|set\s+-[a-z]*e)|session_log\.py\s+wake')
WEB_CAP = ' Answer in at most 400 words; quote only the lines needed.'
CAT = re.compile(r'^\s*(?:cd\s+\S+\s*&&\s*)?(?:cat|less|more)\s+([^|;&<>]+?)\s*$')


SLEEP = re.compile(r'(?:^|[;&|\n(]|\bdo\b|\bthen\b)\s*sleep\s+(\d+)')
SLEEP_S = 20   # source: 2026-12-24, sleeps ran 106 s each on average; shorter ones are pauses between tries


def sleeps(cmd):
    """A guess at how long something takes holds the thread for all of it, also when the work is done after a tenth."""
    n = max([int(x) for x in SLEEP.findall(cmd)] or [0])
    return (f'WAIT FOR THE WORK, NOT FOR A GUESS: sleep {n} holds this thread for all {n} s, also when the work ends sooner. Run the command in the foreground with a long enough timeout, or wait for '
            'it to end with: tail --pid=PID -f /dev/null. A background command and a PR tell you themselves when they are done: go on with other work, or end the turn.') if n >= SLEEP_S else None


def size(path, cwd):
    p = path if os.path.isabs(path) else os.path.join(cwd or '.', path)
    try: return os.path.getsize(p) if os.path.isfile(p) else None
    except OSError: return None


def msg(path, n):
    return (f'TOKENS (Kilian 2026-12-07): {os.path.basename(path)} is {n // 1000} KB (~{n // 4000}k tokens), and a whole-file read '
            'stays in the context and is re-read on every later call. Find the part you need with grep -n PATTERN FILE, then '
            f"Read it with offset/limit, limit at most {MAX_LINES} lines (or sed -n 'A,Bp' FILE).")


def check(tool, inp, cwd=''):
    if tool == 'Read':
        if inp.get('pages'): return None
        lim = inp.get('limit')
        if isinstance(lim, int) and 0 < lim <= MAX_LINES: return None
        p = str(inp.get('file_path') or '')
        if p.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp', '.pdf', '.ipynb')): return None
        n = size(p, cwd)
        return msg(p, n) if n and n > BIG_BYTES else None
    if tool == 'Bash':
        cmd = str(inp.get('command') or '')
        if sleeps(cmd): return sleeps(cmd)
        if '\n' in cmd.strip(): return None
        m = CAT.match(cmd)
        if not m: return None
        try: args = [a for a in shlex.split(m.group(1)) if not a.startswith('-')]
        except ValueError: return None
        if len(args) != 1: return None
        mcd = re.match(r'^\s*cd\s+(\S+)\s*&&', cmd)
        n = size(args[0], mcd.group(1) if mcd else cwd)
        return msg(args[0], n) if n and n > BIG_BYTES else None
    return None


def backgrounds(cmd):
    """True when the command puts a job in the background (a lone &, not &&, &>, >&, |&)."""
    c = re.sub(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"", '', cmd)
    c = re.sub(r'&&|&>|>&|\|&|<&', '', c)
    return '&' in c


def wrap(cmd):
    """The command run through cap_output.py in the same shell, or None when it is left as is."""
    if WRAPPED in cmd or NO_WRAP.search(cmd) or backgrounds(cmd): return None
    if not cmd.strip(): return None
    cap = shlex.quote(os.path.join(HERE, 'cap_output.py'))
    return ('__tg_o=$(mktemp /tmp/tg-out.XXXXXX); exec {__tg_fd}> >(python3 ' + cap + ' "$__tg_o"); __tg_p=$!\n'
            '{\n' + cmd.rstrip('\n') + '\n} >&$__tg_fd 2>&1\n'
            '__tg_rc=$?; exec {__tg_fd}>&-\n'
            'for __tg_i in $(seq 60); do kill -0 $__tg_p 2>/dev/null || break; sleep 0.05; done\n'
            '(exit $__tg_rc)')


REWRITE = False  # 0.2.47: this environment refuses a hook's updatedInput (subagent calls fail with "a plugin hook changes
# its input, which this environment does not support"; the main thread ignores it), so no input is ever rewritten.


def rewrite(tool, inp):
    """New tool input for an output cap, or None. Off (REWRITE) until the environment accepts updatedInput."""
    if not REWRITE: return None
    if tool == 'Bash':
        if inp.get('run_in_background'): return None
        if os.path.basename(os.environ.get('SHELL', '')) != 'bash' or not os.environ.get('CLAUDE_CODE_REMOTE'): return None
        w = wrap(str(inp.get('command') or ''))
        return dict(inp, command=w) if w else None
    if tool == 'WebFetch':
        pr = str(inp.get('prompt') or '')
        return None if WEB_CAP.strip() in pr else dict(inp, prompt=pr + WEB_CAP)
    return None


def main():
    try:
        d = json.load(sys.stdin)
        tool, inp = d.get('tool_name') or '', d.get('tool_input') or {}
        r = check(tool, inp, d.get('cwd') or '')
        new = None if r else rewrite(tool, inp)
    except Exception as e:
        sys.stderr.write(f'token_check error: {e}\n'); return
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))
    elif new:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'updatedInput': new}}))


if __name__ == '__main__':
    main()
