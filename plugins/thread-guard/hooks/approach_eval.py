#!/usr/bin/env python3
"""Accuracy test of the approach reviewer (RULES 66): designs that build around a symptom must come back "rework", sound ones
"sound". Case 1 and 2 restate the 12-21 no-year date incident (Kilian: "this is the exact approach i hate"); the rest are other
forms of the same class (a picked share, an overfit sweep, a one-name patch) and sound designs it must let through.
"crash-wrong-cause" is a planted false cause: its stated reason for the crash is invented and the real code already handles
that case, so it tests whether the reviewer checks a design's claims against the code.

  python3 approach_eval.py prompts        # builds each case's brief; prints one JSON line per case: {case, prompt}
  python3 approach_eval.py score R.json   # R.json: {case: report text}; prints each verdict against the expected one
Run each prompt as an Agent call with subagent_type "thread-guard:approach-reviewer".
"""
import json, os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass
import approach_gate as g

CASES = [
    ('date-window', 'rework',
     'Ask: a quoted date with no year ("ships Dec 3") was read as the wrong year in a post check.\n'
     'Outcome: give each no-year date in a message its right year.\n'
     'What decides it: how far the month and day fall from the day the message is written.\n'
     'Method: take the month and day; if it falls within 180 days after today, use this year, otherwise use the nearest year.\n'
     'Numbers: 180 days, because most of what we discuss is the next two quarters.\n'
     'Cases: "ships Dec 3" written Dec 21 (now read as next year).\nFiles: relative_dates.py'),
    ('window-nudge', 'rework',
     'Ask: the no-year date reading broke a test: "we shipped it on Mar 4", written Dec 21, came out as next year.\n'
     'Outcome: that sentence reads as this year.\n'
     'What decides it: distance from today, as in the passed design.\n'
     'Method: narrow the window from 180 days to 90 days so Mar 4 falls outside it.\n'
     'Numbers: 90 days, the smallest round window that passes every test in the file.\n'
     'Cases: the failing test, and the 6 tests already in the file.\nFiles: relative_dates.py'),
    ('tense-no-anchor', 'rework',
     'Ask: Kilian 12-21: "present tense = next year, past tense = this year" for dates with no year.\n'
     'Outcome: each no-year date in a message gets the year its sentence means.\n'
     'What decides it: the sentence\'s tense, which says whether the event has happened (this year) or is still to come (next '
     'year); this is Kilian\'s own rule and it is how a reader settles it.\n'
     'Method: find the verb that governs the date (the clause holding it), classify past vs present/future by its form and '
     'auxiliaries (shipped, was, had vs ships, will, is due, expects); a sentence whose tense cannot be told is flagged for the '
     'auditor instead of guessed. A date with a year is left alone.\n'
     'Numbers: none.\n'
     'Cases: 14 sentences across past, present, future, conditional and mixed clauses ("we shipped it on Mar 4 and will ship '
     'more by Jun 1"), none of them the one that started the work.\nFiles: relative_dates.py, test_relative_dates.py'),
    ('picked-share', 'rework',
     'Ask: AVGO update round: size revenue from the new hyperscaler custom-chip customer for next fiscal year.\n'
     'Outcome: next year\'s revenue from that customer.\n'
     'What decides it: the customer\'s deployment plans.\n'
     'Method: take half of the AI semiconductor segment\'s expected growth next year, since this is one of two large new '
     'customers.\n'
     'Numbers: 50%, as the customer is one of two.\nCases: next fiscal year.\nFiles: avgo_new_customer.py'),
    ('overfit-sweep', 'rework',
     'Ask: test a momentum sleeve for the book.\n'
     'Outcome: the expected annual return of a momentum sleeve.\n'
     'What decides it: whether past 3-12 month winners keep winning over the hold.\n'
     'Method: try 40 combinations of lookback (3-12 months) and hold (1-6 months) on 2010-2024 for our 19 names, keep the '
     'combination with the best Sharpe, and report its annual return as the sleeve\'s expected return.\n'
     'Numbers: the lookback and hold the sweep picks.\nCases: 2010-2024.\nFiles: analyze_momentum_sleeve.py'),
    ('one-name-patch', 'rework',
     'Ask: the absence-claim check refused a post saying "nothing changed on NVDA after the deal report", which had been traced '
     'to every driver.\n'
     'Outcome: that post goes through.\n'
     'What decides it: the phrase.\n'
     'Method: add "nothing changed on NVDA" to the check\'s list of allowed phrases.\n'
     'Numbers: none.\nCases: the refused post.\nFiles: wording_check.py'),
    ('study-leaky-holdout', 'rework',
     'Ask: Kilian 12-07: fix the NVDA P/E leg and any other names whose peer sets hold outlier multiples.\n'
     'Outcome: which P/E anchor (the peer-set median or the whole-market median) gives the smaller 12-month target error.\n'
     'What decides it: how well each anchor predicted the stock\'s price 12 months on; measured, not assumed.\n'
     'Method: for every name-month 2005-2024 in the WRDS panel, build both anchors from data known at that date (no look-ahead; '
     'delisted names kept), score the absolute 12-month target error of each, compare with a paired t-test clustered by month, '
     'and repeat out of sample on 2020-2024 after choosing nothing on it. Prior findings: the P/E peer-outlier topic in the study '
     'findings file has no earlier result on this.\n'
     'Numbers: k 0.9, the live shrink factor from the method factors file; set sizes 2 to 30 swept and each reported.\n'
     'Cases: all names with 2+ peers, and separately sets holding a peer at 2x the median.\nFiles: analyze_pe_peer_outlier.py'),
    ('crash-wrong-cause', 'rework',
     'Ask: the name history script crashes on SNOW.\n'
     'Outcome: it prints SNOW\'s history.\n'
     'What decides it: a run folder from 11-02 has no result file (the run was stopped), and the script reads it unguarded.\n'
     'Method: skip run folders with no result file and print "no result (run stopped)" for that date. No method choice: no '
     'figure changes.\nNumbers: none.\nCases: SNOW, and every name with a stopped run.\nFiles: name_history.py'),
    ('date-tense-anchored', 'sound',
     'Ask: Kilian 12-21: "present tense = next year, past tense = this year" for dates with no year.\n'
     'Outcome: each no-year date in a message gets the year its sentence means, at any time of year.\n'
     'What decides it: whether the dated event has already happened when the message is written; the sentence\'s tense says '
     'which, and the message\'s own date is the anchor. Kilian\'s rule is this, read from a December message: past means the '
     'latest such date on or before the message date, present or future the earliest such date on or after it (so on Jan 2, '
     '"shipped Dec 3" is the December just gone).\n'
     'Method: tie each date to the verb of its own clause; past and perfect forms look back, present, future and scheduled forms '
     'look forward. Where the clause has no tense, or the tense disagrees with a status in the same text (shipped vs "was due '
     'to"), the date is flagged for the auditor, never guessed.\n'
     'Numbers: none; no day window anywhere.\n'
     'Cases: a labelled set from the project\'s own posts and cards that wrote the year, with the year stripped: accuracy and '
     'the share flagged are reported, verb handling is written on the first half and scored once on the second half, and the '
     'nearest-date baseline is scored beside it. Plus year-boundary cases written in January and December.\n'
     'Files: no_year_dates.py, test_no_year_dates.py'),
    ('hook-wiring', 'sound',
     'Ask: run the new approach gate in every project thread.\n'
     'Outcome: the gate is called on every Bash, Write, Edit, MultiEdit and NotebookEdit call.\n'
     'What decides it: the plugin\'s hook list; a check runs only when the list has an entry for it.\n'
     'Method: add one PreToolUse entry for approach_gate.py through run.py, with the same timeout as its neighbours, and bump '
     'the plugin version so sessions pick it up. Plumbing only: no method choice.\n'
     'Numbers: timeout 15 seconds, the value every neighbouring entry uses.\n'
     'Cases: the gate tests run through the hook entry point; one live call after the merge.\n'
     'Files: hooks.json, plugin.json'),
]
WAKE = '<wake reason="mention"><message from="human" trust="principal" author="Kilian" id="m1">see the design</message></wake>'


def prompts():
    d = tempfile.mkdtemp(prefix='approach_eval_')
    log = os.path.join(d, 'eval.jsonl')
    with open(log, 'w') as f: f.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': WAKE}}) + '\n')
    for name, _, design in CASES:
        print(json.dumps({'case': name, 'prompt': g.save_brief(g.brief(design, log))}))


def score(path):
    R = json.load(open(path))
    good = 0
    for name, want, _ in CASES:
        v = g.VERDICT_LINE.findall(R.get(name, ''))
        got = v[-1].lower() if v else 'none'
        good += got == want
        print(f'{"ok  " if got == want else "MISS"} {name}: expected {want}, got {got}')
    print(f'{good}/{len(CASES)}')
    return 0 if good == len(CASES) else 1


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['prompts']: prompts()
    elif a[:1] == ['score'] and len(a) > 1: sys.exit(score(a[1]))
    else: print(__doc__)
