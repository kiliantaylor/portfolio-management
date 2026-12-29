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
    "target NVDA (beside session_log.py); post as is, no audit.",
    f"- Filed or not (SEC form, 8-K item): {V}edgar_filings.py check SYM --form F --since D; state YES/NO/FAILED (42).",
    f"- Page won't open: {V}source_ladder.py exhaust URL before saying so (40).",
    "- Filing figures: XBRL via secfacts.py; text only after secfacts.py untagged SYM URL (18).",
    f"- SYM's history (target by day/at a trade, legs, Street, sizing, trades, 8-Ks): {V}name_history.py SYM --since D (43).",
    "- Ours vs Street vs whisper pre-print (EPS, revenue): preprint_figures.py SYM.",
    "- Project start, first message (or first naming X): hooks/project_facts.py [--first X].",
    "- Figures: only what code printed from source fields; explain ours vs another via reconcile.py (45).",
    "- Book: book.load()/book_sync.trades(); trades from the page's next-share table (32, 24).",
    "- Input changes: linked_inputs.py show D SYM INPUT (67). Dry runs: sizing_dry.py (37). Backtests: no fees, tax per review_settings (36).",
    "- Wording he asked for: research target (12m), upside/downside, times in ET, plain English with no ids; never fees, 'close enough' or 'within X'. "
    "Cards and docs are checked for it (10, 30, 52).",
    "- Chat messages to him are not reviewed: post once, a source seen for each fact; a study's results after approach_gate.py results. Refused: change only what it names.",
    "- No unenforced promises (30). Approved and found work is done now, "
    "never 'next update'; outside the ask: coordinator, new thread (33).",
    "- Say each state-changing step before it runs (31). Stop halts (41).",
    "- NEVER ASK HIM TO MERGE, FIX A BUG OR DO FOLLOW-UPS: do it, say so (30). Auto mode blocks it: coordinator for his messages, then one line on what it needs.",
    "- A step only he can do (sign in) is a card, never text (30). It goes alone, unless it picks a model input or trade: "
    "card_pair.py pair CONTEXT.md CARD.json (context: brief, one '**Label**: logic' "
    "line per option; valuation: 'Pick if:' + every option's card line: 'research target (12m) would be "
    "$X (+Y%)' or 'no model change' (65)), then request_decision with question 'N. ...' and a reason "
    "naming its evidence (4, 48, 53). NO CARD STAYS STUCK: tell the gap: --gap ID 'why'; "
    "refused by the app: --gap app '<call> | <what's lacking>'.",
    "- Commits: 'Own choices:' lists every method choice Kilian, a source or a rule didn't settle, even inside "
    "work he asked for, as 'X instead of Y'; never a sourced fact (cite it) or a mechanical step; or 'none'. "
    "Next message: 'On my own:' (61).",
    "- Quoting him: attach that message. His flag: ask the cause across all names.",
    "- LIMITS ARE SETTINGS HE CHANGES AS HE LEARNS: a cap, reserve, floor or penalty never rules an option out, whoever set it. Size it "
    "with the limit changed (sizing_dry.py --set) and show both. Call a limit 'yours' only if limits.py show says so.",
    "- Accuracy study, no trade/weights: once.py analyze_*.py (36). Study and scratch scripts: `python3 /mnt/project-files/valuation/once.py python3 SCRIPT`; results are saved and reloaded by label.",
    "- Tokens: grep -n, then Read limit <= 500; cap Bash output.",
])


def _stable(name):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import session_log
    return session_log.stable(name)


# session_log.py printed these under every message of his it was given; since 0.3.130 no session copies his messages.
HIS = (f"- If he plainly orders this thread's work to stop: run `python3 {_stable('stop_check.py')} halt` (he said when it ends: `halt --until \"YYYY-MM-DD HH:MM\"`, his clock, Pacific; "
       "it opens by itself then. No end or an unclear one: plain `halt`), end what runs in the background, say in one line what had "
       "already changed (41). A complaint about a mistake is no such order: undo every step taken on the wrong reading and go on. "
       f"He rejects a test or study: `python3 {_stable('rec_guard.py')} reject --help`. His words as proof for a check: read_messages_by_id first.")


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
    try:
        import room_guard; room_guard.install()   # every Python here stops a script that floods the project folder with files
    except Exception as e: sys.stderr.write(f'rules_primer room guard: {e}\n')
    try: leave_archive()
    except Exception as e: sys.stderr.write(f'rules_primer study archive: {e}\n')
    import his_order
    first = 'FIRST CALL OF A THREAD: ' + his_order.READ + ". From the server's answer the checks see Kilian's order by themselves and refuse no step of it.\n"
    import project_cfg
    own = project_cfg.primer()[:PRIMER_MAX]   # a project laid out differently says its own routes (thread-guard/project.json)
    extra = lessons()
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'SessionStart',
                                             'additionalContext': first + (own or PRIMER) + '\n' + HIS +
                                                                  ('\n' + extra if extra else '')}}))


if __name__ == '__main__':
    try: main()
    except Exception as e: sys.stderr.write(f'rules_primer error: {e}\n')
