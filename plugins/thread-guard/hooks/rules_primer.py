#!/usr/bin/env python3
"""SessionStart hook: the script-first steps behind the refusals that cost a rewrite, in one short block at session start,
so a thread takes the right route the first time (Kilian 2026-12-07: fix it "so it never makes the mistake in the first
place", "i don't want to burn extra tokens", "implement similar fixes where possible for the other rules").
Each line names the RULES number whose check refuses the wrong route. Keep it under PRIMER_MAX characters.
TOKEN LESSONS (Kilian 2026-12-07: "anything you identify should be automatically passed to future claudes in this project"):
the nightly routines/usage_report.py writes /mnt/project-files/usage/lessons.md from the token log (usage_log.py); its
bullet lines, up to LESSONS_MAX characters, are added below the primer.
Tests: python3 plugins/thread-guard/hooks/test_rules_primer.py
"""
import glob, json, os, subprocess, sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))   # also when a project script loads this file by its path
import settings_repo

PRIMER_MAX = 3300  # 3000 until 2026-12-25
LESSONS_MAX = 700
LESSONS = '/mnt/project-files/usage/lessons.md'
V = '/mnt/project-files/valuation/'
PRIMER = '\n'.join([
    "Kilian's rules, script first (thread-guard refuses other routes):",
    "- His target ('blended' = research target (12m)), price, stop, profit, position, holdings, stats: stored_answer.py "
    "target NVDA (beside session_log.py), with the wake log; post as is, no audit.",
    f"- Filed or not (SEC form, 8-K item): {V}edgar_filings.py check SYM --form F --since D; state YES/NO/FAILED (42).",
    f"- Page won't open: {V}source_ladder.py exhaust URL before saying so (40).",
    "- Filing figures: XBRL via secfacts.py; text only after secfacts.py untagged SYM URL (18).",
    f"- SYM's history (target by day/at a trade, legs, Street, sizing, trades, 8-Ks): {V}name_history.py SYM --since D (43).",
    "- Ours vs Street vs whisper pre-print (EPS, revenue): preprint_figures.py SYM.",
    "- Project start, first message (or first naming X): hooks/project_facts.py [--first X].",
    "- Figures: only what code printed from source fields; explain ours vs another via reconcile.py (45).",
    "- Book: book.load()/book_sync.trades(); trades from the page's next-share table (32, 24).",
    "- Input changes: linked_inputs.py show D SYM INPUT (67). Dry runs: sizing_dry.py (37). Backtests: no fees, tax per review_settings (36).",
    "- Wording: these words REFUSE a post (name one only in double quotes): fair value/FV, bull/bear,"
    " UTC/Z times (say ET), lint, fees, close enough/immaterial/negligible, 'within X'. Any other wording rule"
    " (upside vs last price, values sourced, plain English, no ids) holds a card for the audit (10,30,52).",
    "- CHAT MESSAGES TO HIM GO UNREVIEWED, whether or not he just wrote: post once, a source seen for each fact; a study's results after approach_gate.py results. Refused: change only what it names.",
    "- No yes/no permission questions, no unenforced promises, no deferring approved work (30, 33). Found work is done now, "
    "never 'next update' or 'not sized yet'; outside the ask: coordinator, new thread (33).",
    "- Say each state-changing step before it runs (31). Stop halts (41).",
    "- Any ask for Kilian to act (merge, approve, click, tell me when) is a card, never text (30). Cards: "
    "card_pair.py pair CONTEXT.md CARD.json (context: brief, one '**Label**: logic' "
    "line per option; valuation: 'Pick if:' + every option's card line: 'research target (12m) would be "
    "$X (+Y%)' (his 'blended') or 'no model change' (65)), then request_decision with question 'N. ...' and a reason "
    "naming its evidence (4, 48, 53). NO CARD STAYS STUCK: tell the gap: --gap ID 'why'; "
    "refused by the app: --gap app '<call> | <what's lacking>'.",
    "- Commits: 'Own choices:' lists every method choice Kilian, a source or a rule didn't settle, even inside "
    "work he asked for, as 'X instead of Y'; never a sourced fact (cite it) or a mechanical step; or 'none'. "
    "Next message: 'On my own:' (61).",
    "- Quoting him: attach that message. His flag: ask the cause across all names.",
    "- LIMITS ARE SETTINGS HE CHANGES AS HE LEARNS: a cap, reserve, floor or penalty never rules an option out, whoever set it. Size it "
    "with the limit changed (sizing_dry.py --set) and show both. Call a limit 'yours' only if limits.py show says so.",
    "- Accuracy study, no trade/weights: once.py analyze_*.py (36).",
    "- Tokens: grep -n, then Read limit <= 500; cap Bash output; "
    "new work, new thread.",
])


def _stable():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import session_log
    return session_log.stable_path()


WAKE = ("- No transcript on disk here, so thread-guard cannot see your wakes: make the FIRST call of every turn (before "
        "any reply, card or no_reply_needed) log the wake. Put it first in the turn's first batch, with the turn's other first calls after it in the same "
        "batch (no extra round trip). A wake with no message from Kilian and no note (status, PR event, task notice) may be "
        "logged as one line, e.g. its reason. A coordinator or thread note is evidence the audit needs: log its <note> text "
        "verbatim. A message of his or a note that arrives in the middle of a turn: log it in your next batch, before any post that answers it:\n"
        "  python3 " + _stable() + " wake <<'WAKE_END'\n"
        "  <the wake's opening <wake ... current-time=...> line, its <message ...>...</message>, <relay ...>, <cited ...>...</cited> lines, verbatim>\n  WAKE_END")


def no_transcript():
    """Cloud project threads run Claude Code as a tool server with no session transcript (2026-12-08)."""
    return os.environ.get('CLAUDE_CODE_PROJECTS_SESSION') == '1' and os.environ.get('CLAUDE_CODE_MCP_SERVE_CHILD') == '1'


def lessons(path=LESSONS):
    """The '- ' lines of the token lessons file, whole lines only, up to LESSONS_MAX characters."""
    try: lines = [l.rstrip() for l in open(path, encoding='utf-8') if l.startswith('- ')]
    except OSError: return ''
    out, n = [], 0
    for l in lines:
        if n + len(l) + 1 > LESSONS_MAX: break
        out.append(l); n += len(l) + 1
    return ('Token log lessons (last 7 days):\n' + '\n'.join(out)) if out else ''


def leave_archive(root='/home/user'):
    """The repo's branch study-archive holds 2.5 GB of locked study files (Kilian's card 2026-12-24, "Move them to GitHub"). A thread's start fetches only main, but its
    copy is set to fetch every branch, so a plain `git fetch` would load them all: that one branch is left out. routines/study_archive.py takes files from it by itself."""
    for c in glob.glob(f'{root}/*/.git/config'):
        with open(c) as f: t = f.read()
        if any(n in t for n in settings_repo.NAMES) and 'refs/heads/study-archive' not in t:
            subprocess.run(['git', 'config', '--file', c, '--add', 'remote.origin.fetch', '^refs/heads/study-archive'], capture_output=True, timeout=5)


def main():
    try: json.load(sys.stdin)
    except ValueError: pass
    try:
        import code_copy; code_copy.begin()   # a local copy of the project's code, for searches
    except Exception as e: sys.stderr.write(f'rules_primer code copy: {e}\n')
    try: leave_archive()
    except Exception as e: sys.stderr.write(f'rules_primer study archive: {e}\n')
    extra = lessons()
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'SessionStart',
                                             'additionalContext': PRIMER + ('\n' + WAKE if no_transcript() else '') +
                                                                  ('\n' + extra if extra else '')}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'rules_primer error: {e}\n')
