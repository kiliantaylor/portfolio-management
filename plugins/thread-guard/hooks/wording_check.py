#!/usr/bin/env python3
"""PreToolUse hook: Kilian's wording rules on cards, widgets and Claude Docs. A chat message, checklist or title is not checked for wording
(Kilian 2026-12-24 "stop reviewing chat messages to me ... but any numbers ... must still be checked for accuracy", 2026-12-25 "but i told you to
get rid of message checks"): in a message only a share count of a trade is compared with the page (trade-quote).

Moved from project memory into code (Kilian 2026-11-16: "put this and anything else in memory in code if you can to save
space"). Each rule below was a standing memory rule; the hook refuses the call and says what to write instead.
Since 2026-12-21 (see BINDING): an exact-word use refuses the post (research-target, upside-downside, times-et, no-lint,
no-fees, close-enough, tolerance-match); every other match holds a post, card or checklist until the pre-send auditor passes
it (audit_gate.needs_audit). Tests for that split and the no-lockout guarantee: test_binding_wording.py.

  research-target  "fair value" / "FV"            -> "research target (12m)"            (Kilian 10-22, 10-23)
  upside-downside  "bull"/"bear" (case, scenario)  -> "upside"/"downside"; the verb "bear on/the/out" is fine (10-30)
  times-et         a time in UTC / GMT / "Z"       -> ET, e.g. "2:25pm ET" (UTC-5 since Nov 1)             (10-29)
  no-lint          "lint"                          -> "the guide-anchor check" / "the forecast checks"      (11-09)
  no-fees          trading fees / commissions      -> never mention fees (fees are zero for sizing)
  agent-views      offering ~0x research weight, market-only sizing or dropping the agent forecasts      (11-09)
  obvious-question a yes/no permission question ("Should I fix it?", "Want me to ...?") in a message: do it and say so
                   (Kilian 2026-11-30 "if you ask me a question you should always consider what the most likely answer is
                   first stop wasting my time with this stuff" / "I need you to enforce this strictly"; RULES 30).
                   Decision cards (request_decision) are not checked for it: a card is for a real choice.
  no-promise       "from now on I'll ...", "going forward I will ...", "won't happen again", "I'll make sure": a promise
                   about future behavior is allowed only when code enforces it (Kilian 2026-11-30 "stop saying stuff like
                   this when it's not true unless it is forcibly fixed"); override with --why naming the enforcing hook or
                   check and its commit.
  no-promise (2)   since 2026-11-30 22:17Z (Kilian "I just said to stop saying stuff like this without enforcement"): curly
                   apostrophes count; any sentence with a future marker (from now on, going forward, next time, in future...)
                   or "I'll always / never / make sure / remember" is refused unless the same sentence names the enforcing
                   check file and its commit or PR.
  value-source     a sentence stating a method value (floor, cap, weight, factor, band, lambda ... set to a number) names what
                   sets it: the file or data, a link, a filing, Kilian's card or words, or a RULES number (Kilian 2026-11-30).
  tolerance-match  "matches / ties / agrees within X", "to within", "within X of each other": two figures that should agree are
                   computed the same way and are identical, never a tolerance (RULES 54, Kilian 2026-12-14).
  close-enough     "close enough", "immaterial", "negligible", "rounding error" about a model gap: name the gap
                   with its size and fix it (Kilian 2026-11-30 "THERE IS NO 'CLOSE ENOUGH', THAT IS NOT ACCEPTABLE").
  upside-label     a % called upside/downside with no "vs last price" (last close, spot, current or live price) in the same
                   sentence: a % next to a target change is only that change; upside vs the last price is labelled as such
                   (Kilian 2026-11-30, REPORTING %; RULES 10).
  trade-quote      "buy|sell|trim|add N SYM" in a message or card where N is not on the page's next-share table (live-out
                   sizing_breakdown.json add/trim rungs, patch.json, the page's swap test) or a logged fill in trades.json:
                   trades are quoted from the page only (RULES 24). Fails closed when the table cannot be read.
  ai-name          an idea, pick or research suggestion of an AI name (ai_cap.py's definition, the same why_ai call as
                   ideas/pregate.py out_of_bounds) that is neither held nor on coverage, or a pitch of an unnamed new AI /
                   data-center name (RULES 1). Held/covered names, peer and read-through mentions and statements of the ban
                   pass. Tests inject names through WORDING_AI_FIXTURE.

  plain-english    internal ids and raw keys in anything Kilian reads: a hex check/hit id or hash ("pick_check 61b5c35b92",
                   "eca89c849c") or a snake_case row key or tool name ("xpu_share", "hs_self_funded"), inline code included.
                   Say what the thing is in words; link a commit or PR instead of pasting its hash. File names, paths and
                   step codes ("multiple_remark.json", "step 2h3", "nightly 6a") are refused in the text too (Kilian 2026-12-16 "i have
                   no clue what this means i told you to stop writing stuff to me like this"); URLs, link targets, the text of a
                   link to a file, and ``` blocks pass. A readability review (hooks.json prompt hook) then judges every sentence;
                   only posts, edits, cards, widgets, checklists and thread titles are checked,
                   never Claude Docs or Artifact payloads (asset ids in a Sheet importFile, workbook keys) (Kilian 2026-12-10 "don't say this stuff i have no context for what it is.
                   everything must come to me in plain English"; RULES 52).

  own-view         dismissing or discounting our own view because it is not substantiated yet: "11 prints with near-zero
                   correlation, so it doesn't tell us much", "unconfirmed, so we ignore it", "too few prints to act on". Unconfirmed is
                   not wrong: act on a view in proportion to its evidence and say how much (Kilian 2026-12-01 "just because our view
                   is not substantiated yet should not mean we ignore it"; RULES 2).

  no-defer         scheduling or deferring our own approved work to a later time: "the round starts at 4:25pm ET", "after
                   the close", "at the nightly", "tonight", "tomorrow", "has to be dated on today's close", "wait for the close".
                   Work goes ahead immediately (Kilian 2026-12-02 "work goes ahead immediately, I never said or asked for these
                   delays" / "Don't let this happen again"; RULES 33). Passes: past tense, waiting on outside data (after the
                   print, once the 10-Q files), schedules of automated jobs, and any timing Kilian himself asked for in this
                   thread (his message names the time).

  no-park          leaving work we found for later instead of doing it: "logged for T's next update", "at the next run",
                   "for a later pass", "as a follow-up", "I haven't sized that yet", "one open point". Found work is done in the
                   same turn, or handed to the coordinator for a new thread when it is outside this thread's ask (Kilian
                   2026-12-08 "this falls under pushing work back for no reason never say this and do it now"; RULES 33).
                   Passes: work under way now ("sizing it now"), a handoff to a new thread or the coordinator, waiting on
                   outside data (the next print, once the 10-Q files), quoted text, and a later time Kilian named himself.

  no-offer         offering a study, test, backtest or test plan on condition of Kilian's wish instead of starting it: "Test
                   plan, if you want it run", "the doc has a test plan if you want it", "say the word and I'll test it",
                   "ready to run on your go". A study the thread designed or found is started in the same turn, or handed to
                   the coordinator for a new thread (Kilian 2026-12-09 "this should have gone ahead automatically" / "why
                   didn't this fall under the automatic study case"; RULES 33). Applies to thread replies and the
                   coordinator's posts alike; decision cards (request_decision) are not checked. Passes: work under way now,
                   a handoff to a new thread or the coordinator, past tense, quoted text.

  absence          saying we never had a target, model, forecast or runs on a name, or that no bid, deal value or price was
                   reported, unless valuation/absence_search.py logged a search in this session covering valuation/data/*.json,
                   runs/*/*.json and git history, with no hits or its hits read and cleared; a deal or price claim also needs a
                   logged press search naming the figure and one in a language other than English, each in this thread's own
                   WebSearch calls (Kilian 2026-12-09 on the Modine recap: "flatly not correct like concerningly so"; RULES 43).
                   Applies to thread replies and the coordinator's posts alike. Passes: conditional or future sentences, quoted
                   text, the rule itself.

  unopenable       saying a page, link or source would not open, failed to load, is paywalled, 404s or timed out, unless
                   valuation/source_ladder.py logged every route for that linked page and each logged search and fetch is in
                   this thread's own tool calls (RULES 40). A route that opened a copy must be linked in the same sentence.

  filing-claim     saying a company filed, did not file, or "couldn't confirm / verify whether" it filed an SEC form (8-K, an 8-K
                   item, 10-Q, NT 10-Q ...) or that EDGAR refused or blocked the lookup, unless valuation/edgar_filings.py check
                   logged an answer for that form (and item, and company when the sentence names one): NO for "no ... filed"
                   (24 h), YES for "filed" (30 days, or the sentence links the filing on sec.gov/Archives), FAILED (every route
                   failed, 24 h) for anything unsure. "Couldn't confirm" itself is refused whenever the script answered (RULES 42).

Not checked (plain-english aside, which checks inline code): URLs, Markdown link targets and `inline code` / ``` blocks (file and key names keep fair_value, bull/bear
aliases, forecast_lint.py). Quoting Kilian's own words or an outside title verbatim is the only reason for an override:
    python3 /root/.claude/plugins/synced/*/thread-guard*/hooks/wording_check.py allow-next --why "<what is quoted and why it must stay verbatim>"
logs to valuation/data/rule_overrides.jsonl (rule wording) and lets exactly the next checked call through.
Check a draft: python3 /root/.claude/plugins/synced/*/thread-guard*/hooks/wording_check.py draft FILE      Tests: python3 plugins/thread-guard/hooks/test_wording_check.py
"""
import datetime as dt, json, os, re, sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))   # also when a project script loads this file by its path
import settings_repo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass  # a copy of this one file alone (tests)

TOOLS = re.compile(r'^mcp__hearthbot__(post_message|edit_message|request_decision|post_widget|update_progress_checklist|'
                   r'rename_thread)$|^mcp__Claude_Docs__(batch|update)$')
CHAT = re.compile(r'^mcp__hearthbot__(?:post_message|edit_message)$')   # a checklist and a title are not checked at all (checks.json)
SKIP_KEYS = {'id', 'opId', 'ref', 'url', 'container', 'kind', 'message_id', 'thread_id', 'engine', 'version', 'object',
             'answering', 'attached_outputs', 'emoji', 'user', 'type',
             # routing fields Kilian never reads (12-17 replay: ids in these were refused as if they were in the text)
             'in_reply_to', 'referenced_thread_ids', 'decision_ids', 'context_message_ids', 'message_ids', 'thread_ts',
             'session_id', 'thread_root_id', 'update_type', 'last_message'}
LOG = os.environ.get('CARD_CHECK_LOG', '/mnt/project-files/valuation/data/rule_overrides.jsonl')
# the command itself, not the words inside a heredoc or a script's text (12-18)
ALLOW_CMD = re.compile(r'(?:\A|[;&|]\s*|\n)\s*python3\s+\S*wording_check\.py\s+allow-next\b')
I = re.I
RULES = [
    ('research-target', re.compile(r'\bfair[ -]values?\b', I), 'say "research target (12m)", never "fair value"'),
    ('research-target', re.compile(r'\bFVs?\b'), 'say "research target (12m)" (or RT), never "FV"'),
    ('upside-downside', re.compile(r'\bbull(?:ish|s)?\b|\bbearish\b|\bbears?\b(?!\s+(?:on|in mind|the|out|with|down|fruit)\b)', I),
     'say "upside"/"downside" (or "upside case"/"downside case"), never "bull"/"bear"'),
    ('times-et', re.compile(r'\b\d{1,2}:\d{2}(?::\d{2})?\s?(?:UTC|GMT|Z)\b|\b\d{1,2}(?::\d{2})?\s?(?:am|pm)?\s?(?:UTC|GMT)\b'
                            r'|\bT\d{2}:\d{2}(?::\d{2})?Z\b|\bUTC\b', I),
     'give times in ET, e.g. "2:25pm ET" (ET is "UTC-5" since Nov 1)'),
    ('no-lint', re.compile(r'\blint(?:s|ed|ing|er)?\b', I), 'never say "lint": say "the guide-anchor check", "the forecast '
     'checks", "flag", "logged exception"'),
    ('no-fees', re.compile(r'\b(?:trading|transaction|broker(?:age)?|per[- ]trade|round[- ]trip|execution)\s+(?:fees?|costs?|commissions?)\b'
                           r'|\bfees?\b(?=[^.\n]{0,40}\b(?:trade|trades|trading|sizing|order|orders|fill|fills|broker)\b)'
                           r'|\b(?:trade|trades|trading|sizing|order|orders|fill|fills|broker)\b[^.\n]{0,40}\bfees?\b'
                           r'|\bcommissions?\b(?=[^.\n]{0,40}\b(?:trade|trades|trading|broker|order|fill)\b)', I),
     'never mention "fees" (they are zero for sizing)'),
    ('agent-views', re.compile(r'\b0(?:\.0+)?\s?x\s+(?:research|alpha|conviction)\b|\bresearch weight\s+(?:of\s+)?(?:~\s?)?0(?:\.0+)?\b(?!\.\d)'
                               r'|\b(?:pure|market)[- ]only\s+(?:sizing|market|weights?)\b|\bpure[- ]market\s+(?:sizing|option|weights?)\b'
                               r'|\b(?:drop|cut|remove|strip|without|zero)\s+(?:out\s+)?(?:the\s+)?agents?(?:\'s|s\')?\s+'
                               r'(?:forecasts?|views?|legs?|research)\b', I),
     'never suggest cutting out the agent forecasts (no ~0x research weight / market-only sizing options); keep research '
     'weight inside 0.5-1x'),
    ('obvious-question', re.compile(r'(?:^|[.!:\n]\s*|\bor\s+|\b(?:so|ok|okay),?\s+)(?:should|shall|can|could|may)\s+I\b[^?\n]{0,240}\?'
                                    r'|\b(?:do|would)\s+you\s+(?:want|like)\s+me\s+to\b[^?\n]{0,240}\?'
                                    r'|(?:^|[.!:\n]\s*)(?:want|ok|okay)\s+(?:me\s+to|to|if\s+I)\b[^?\n]{0,240}\?'
                                    r'|\b(?:go\s+ahead|proceed)\s*(?:with\s+[^?\n]{0,120})?\?'
                                    r'|\bshould\s+(?:this|that|it)\s+be\s+(?:fixed|done|added|changed)\b[^?\n]{0,120}\?', I | re.M),
     'do not ask Kilian a yes/no question whose likely answer is yes (RULES 30): do it, say in one line that you did, and '
     'let him stop you. A genuine either/or choice goes on a decision card with a recommendation'),
]
RULES.append(('obvious-question', re.compile(  # offers of follow-up work (Kilian 2026-11-30 22:22 ET: "this falls under an obvious yes/no question")
    r"\bif you(?:'d| would)? (?:want|like|prefer|wish)\b[^.\n]{0,40}\b(?:I(?:'ll| will| can| could)|we(?:'ll| can))\b"
    r"|\b(?:I(?:'ll| will| can| could)|we(?:'ll| can))\b[^.\n]{0,160}\bif you(?:'d| would)? (?:want|like|prefer|wish)\b"
    r"|\b(?:let me know|tell me|just say|say the word)\b[^.\n]{0,40}\b(?:if|whether|and) (?:you(?:'d)? (?:want|like)|I should)\b"
    r"|\b(?:happy|glad) to\b[^.\n]{0,120}\b(?:if|when) you\b|\bshall I\b|\bshould I\b|\bwant me to\b|\bwould you like me to\b", I),
    'do not offer follow-up work ("if you want, I\'ll...", "let me know if...", "want me to"): when the likely answer is yes, do it '
    'now and say so in one line; a genuine either/or goes on a decision card (RULES 30, Kilian 2026-11-30)'))
RULES.append(('obvious-question', re.compile(  # asks for Kilian to DO something go on a card too (Kilian 2026-12-16 "that's supposed to be a card btw", after text asks to merge PR 133 / turn on the Drive API got through: the patterns above only matched questions and offers)
    r"\bplease\s+(?:\w+\s+){0,2}?(?:merge|approve|enable|turn on|switch on|click|tap|sign in|log in|connect|reconnect|install|delete|remove|confirm|pick|choose|grant|allow|authori[sz]e|accept|decide)\b"
    r"|\b(?:still\s+)?(?:needs?|waiting on|waits on|blocked on)\s+your\s+(?:\w+\s+)?(?:merge|approval|click|ok|okay|yes|go-?ahead|sign-?in|answer|reply|decision|pick|tap)\b"
    r"|\*\*\s*needs you\b|^\s*needs you\s*:|\b(?:can|could|would) you\s+(?:please\s+)?(?:merge|approve|enable|turn on|click|sign in|connect|install|confirm)\b"
    r"|\btell me (?:when|once) (?:it'?s|you'?ve|you have|that'?s|this is|it is)\b|\b(?:one|a single) click from you\b|\blet me know (?:when|once)\b", I | re.M),
    'a merge is never asked for: do it (settled_check.py); if auto mode blocks it and the coordinator has no message of his that covers it, this line telling him what is blocked and what it needs is right as it is. '
    'Any other ask for Kilian to do something (approve, turn on, click, sign in, tell me when) goes on a decision card '
    '(request_decision: the action as the question, options such as Done / Not now); keep the message to context and results '
    '(RULES 30, Kilian 2026-12-16)'))
RULES.append(('close-enough', re.compile(r"\bclose enough\b|\bimmaterial\b|\bnegligible\b|\brounding error\b|\bwithin (?:rounding|tolerance)\b", I),
              'never call a model gap "close enough" / "immaterial": name it with its size and fix it (Kilian 2026-11-30 "THERE IS '
              'NO \'CLOSE ENOUGH\', THAT IS NOT ACCEPTABLE")'))
RULES.append(('good-enough', re.compile(r'\bgood enough\b', I),  # what it calls good enough decides, a test result or a model gap: the auditor reads it (2026-12-22)
              'never call a model gap "good enough": name it with its size and fix it (Kilian 2026-11-30)'))
RULES.append(('tolerance-match', re.compile(  # RULES 54 (Kilian 2026-12-14 T thread: "stop doing this like matches to within X stuff ever. Just compute them the same.")
    r"\b(?:match(?:es|ed|ing)?|agree(?:s|d|ing)?|ties?(?: out)?|tied(?: out)?|reconcil(?:es|ed|ing)|equals?|lines? up|same numbers?|the same)\b[^.\n]{0,40}?"
    r"\bwithin\s+(?!the\b|a\b|an\b|this\b|that\b|its\b|each\b|one\b|our\b|their\b|\d+\s*(?:days?|weeks?|months?|quarters?|years?|hours?|minutes?)\b)"
    r"|\bto within\b|\bwithin\s+[$~]?\d[\d.,]*\s*(?:%|pts?|points?|bps?|[MBK]\b|cents?)?\s*of each other\b|\bwithin (?:a |the )?tolerance\b", I),
    'never say two figures match, tie or agree "within" an amount: compute both sides the same way and state that they are '
    'identical (==), or name the gap with its size and fix it (RULES 54, Kilian 2026-12-14)'))
# EXACT-WORD RULES REFUSE (Kilian 2026-12-21, on the 12-20 rebuild that made every wording rule a note: "why are you allowed
# to ignore the notes, that defeats the exercise!!!", "what happened to all that stuff about just not committing these errors
# in the first place???", "i don't care how you solve it but this has to stop", and "i don't want false blocks or the crazy
# shit where you blocked yourself entirely last week!!"). These rules match exact words, so a use refuses the post. Each was
# replayed against the shared refusal history, the replay review batches and project traffic read from the server (1,152
# posts, 12-21) before it moved here. A word named rather than used (in double quotes, or in a sentence about the rules
# themselves) is "<rule>-named": it does not refuse here; it holds the post for the pre-send auditor, who judges it.
# Every other wording rule (fuzzy, judged in context) also holds the post for the auditor (audit_gate.needs_audit), so no
# rule ends as a note a session can ignore. run.py keeps only refusals marked BINDING_MARK.
BINDING = {'research-target', 'upside-downside', 'times-et', 'no-lint', 'no-fees', 'close-enough', 'tolerance-match'}
# agent-views stays with the auditor: it bans suggesting a cut, and a report that names a market-only baseline is no suggestion.
BINDING_MARK = 'EXACT-WORD RULE'
RULE_TALK = re.compile(r'\b(?:wording|rules?|notes?|flag(?:s|ged)?|labels?|words?|phrases?|banned|refus\w*|wrote|calling|called|named|says)\b', I)
QUOTE_SPAN = re.compile(r'"[^"\n]{1,120}"|\u201c[^\u201d\n]{1,120}\u201d')


def mentioned(t, m, rule=''):
    """True when a binding rule's match is a word named, not used: inside double quotes, or in a sentence that talks about
    wording or rules (12-21 replay: "the wording check flagged ... in my message", "Calling them ... breaks your wording
    rule", "the ... note fired")."""
    if any(q.start() <= m.start() and m.end() <= q.end() for q in QUOTE_SPAN.finditer(t)): return True
    a, b = m.start(), m.end()   # a rule's own name ("no-fees", "close-enough-named") is a mention (12-21 test: a refusal repeated)
    while a > 0 and (t[a - 1].isalnum() or t[a - 1] == '-'): a -= 1
    while b < len(t) and (t[b].isalnum() or t[b] == '-'): b += 1
    if any(t[a:b].lower() in (r, r + '-named') for r, _, _ in RULES): return True
    if rule == 'times-et':   # a clock time is used, never named (12-21 replay: "01:42 UTC" beside a rule mention); one given
        # beside its ET time ("10:42 AM ET (15:42Z)") is left to the auditor (12-21 replay)
        # bare "UTC" with no clock time is not a time either: the auditor judges it (12-21 test: "UTC-5 since Nov 1")
        if not re.search(r'\d', m.group(0)) or re.search(r'\bET\s*[(/,]\s*~?$', t[max(0, m.start() - 12):m.start()]): return True
        # 12-21 ("what day was this project started"): "Nov 30 UTC" is a calendar day, not a clock time, and a UTC time given
        # in the same sentence as its ET time ("16:26 UTC (12:26 PM ET)") converts it; both go to the auditor, never refused
        if not re.search(r':|am|pm', m.group(0), I) and re.search(rf"\b{MONTHS}\s+$", t[max(0, m.start() - 12):m.start()], I):
            return True
        return bool(ET_CLOCK.search(_sentence(t, m)))
    return bool(RULE_TALK.search(_sentence(t, m)))


ET_CLOCK = re.compile(r'\b\d{1,2}(?::\d{2})?\s?(?:am|pm|a\.m\.|p\.m\.)\s?(?:ET|EST|EDT)\b|\b\d{1,2}:\d{2}\s?(?:ET|EST|EDT)\b', I)


def _sentence(t, m):
    """The sentence around match m (split on '. ', '? ', '! ' and newlines)."""
    a = max(t.rfind('. ', 0, m.start()), t.rfind('\n', 0, m.start()), t.rfind('? ', 0, m.start()), t.rfind('! ', 0, m.start()))
    ends = [i for i in (t.find('. ', m.end()), t.find('\n', m.end()), t.find('? ', m.end()), t.find('! ', m.end())) if i >= 0]
    return t[a + 1:min(ends) if ends else len(t)]


def tag(line): return line.split(':', 1)[0]


def split(P):
    """(binding lines that refuse the post, the rest: lines that hold it for the pre-send audit)."""
    return [x for x in P if tag(x) in BINDING], [x for x in P if tag(x) not in BINDING]


NOT_ON = {'obvious-question': re.compile(r'^mcp__hearthbot__request_decision$')}
MSG_TOOLS = re.compile(r'^mcp__hearthbot__(post_message|edit_message|request_decision|post_widget)$')
UPSIDE = re.compile(r'[+\-\u2212]?\d+(?:\.\d+)?\s?%\s+(?:of\s+)?(?:up|down)side\b|\b(?:up|down)side\s+(?:of\s+)?[+\-\u2212]?\d+(?:\.\d+)?\s?%', I)
ANCHOR = re.compile(r'\b(?:last|current|live|latest)\s+(?:price|close|quote|trade)\b|\bspot\b|\blast close\b', I)
TRADE = re.compile(r'\b(?i:buy|sell|trim|add)\s+(\d+)\s+(?:(?i:sh(?:ares?)?)\.?\s+(?:(?i:of)\s+)?)?([A-Z]{1,5})\b')
LIVE_OUT = f'https://raw.githubusercontent.com/{settings_repo.repo()}/live-out/'
VAL = os.environ.get('WORDING_VAL_DIR', '/mnt/project-files/valuation')


FUTURE = re.compile(r"\b(?:from now on|going forward|moving forward|in (?:the )?future|next time|from here on|henceforth|"
                    r"from this point|in every (?:future|later) (?:message|reply|thread)|for all future)\b", I)
IWILL = re.compile(r"\b(?:I|we)(?:'ll| will| won't| will not| am going to| are going to| shall)\s+(?:also\s+)?(?:always|never|"
                   r"make sure|be sure|remember|be careful|keep (?:that|this) in mind|not (?:do|say|let) (?:that|this|it) again)\b"
                   r"|\b(?:won't|will not|never) happen again\b|\bI(?:'ve| have) learned\b|\blesson learned\b|\bnoted for (?:the )?future\b", I)
ENFORCED = re.compile(r"\b[0-9a-f]{7,40}\b|\bPR\s*#?\d+|\b[\w/.-]+\.py\b|\bRULES?\s*\d+\b|\brule\s+\d+\b", re.I)  # a numbered project rule names its check (rule_check)
# A behaviour change answered with a memory note or a "standing rule" instead of code (Kilian 2026-12-16 "no why do i need to ask
# you to put stuff in code"): saved/added/noted as a rule, lesson or reminder; memory paired with a behaviour word; "I'll check first
# before any ..."; "I'll stop ..."; "won't ... again". Same bar as other promises: name the check (link, commit or PR) or say nothing.
COMMITS = re.compile(r"\b(?:saved|added|recorded|logged|stored|wrote|written|put|noted|filed|made|turned)\b[^.\n]{0,40}?\b(?:as|to|into|in)\s+"
                     r"(?:a\s+|an\s+|my\s+|the\s+|our\s+|project\s+)*(?:new\s+)?(?:standing\s+|hard\s+|project\s+)?(?:rule|lesson|reminder|"
                     r"feedback|note to self|standing instruction)s?\b"
                     r"|\b(?:saved|added|recorded|logged|stored|wrote|noted|put)\b[^.\n]{0,60}\b(?:memory|memories|my notes)\b[^.\n]{0,80}\b(?:never|always|"
                     r"before (?:any|every|each|starting)|from now|next time|again|in future|every time)\b"
                     r"|\b(?:never|always|from now|next time|before (?:any|every|each|starting))\b[^.\n]{0,80}\b(?:saved|added|recorded|noted)\b[^.\n]{0,30}"
                     r"\b(?:memory|my notes)\b"
                     r"|\b(?:I|we)(?:'ll| will)\s+(?:now\s+)?(?:first\s+)?(?:check|ask|confirm|verify|reason|think|look)\b[^.\n]{0,40}\bbefore\s+"
                     r"(?:any|every|each|starting|I start|we start|opening|handing|I hand|posting any)\b"
                     r"|\b(?:I|we)(?:'ll| will)\s+stop\s+\w+ing\b|\b(?:I|we)\s+(?:won't|will not)\s+[^.\n]{0,50}\bagain\b", I)


PE_TOOLS = re.compile(r'^mcp__hearthbot__(post_message|edit_message|request_decision|post_widget|update_progress_checklist|rename_thread)$')  # posts, cards, checklists only: Claude Docs / Artifact payloads carry asset ids and sheet keys
PE_HEX = re.compile(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b|(?<![\w-])(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}(?![\w-])')
PE_KEY = re.compile(r'(?<![\w./-])[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+(?![\w/-]|\.[A-Za-z]\w*)')


# a path starts at a word boundary: "50/30/20" or "60/40" is a split of numbers, not a path (12-17 false block)
PE_FILE = re.compile(r'(?:~|\.{1,2}|(?<![\w.~]))/[\w.~-]+(?:/[\w.~-]*)+|\b[\w-]+(?:/[\w.-]+)*\.(?:py|json|md|csv|html|jsonl|xlsx|sh|txt|yml|yaml)\b'
                     r'|\b[a-z][\w-]*(?:/[\w.-]+){2,}')
PE_STEP = re.compile(r'\b(?:step|steps|nightly|hourly)\s+\d+[a-z]\d*\b|\b\d+[a-z]\d+\b', re.I)  # "step 2h3", "nightly 6a", "2h3"


def plain_english(raw):
    """Internal ids, raw keys, file names and step codes Kilian has no context for: hex check/hit ids and hashes ("pick_check
    61b5c35b92"), snake_case row keys or tool names ("xpu_share"), file names and paths ("multiple_remark.json", "data/x.json")
    and step codes ("step 2h3", "nightly 6a"). Code blocks, URLs, link targets and the text of a link to a file pass; inline code
    is checked (Kilian 2026-12-10 "everything must come to me in plain English"; 2026-12-16 "i have no clue what this means";
    RULES 52, whose text said file names may stay until 12-17, when it was brought in line with this check)."""
    t = _norm(raw or '')
    t = re.sub(r'```.*?```', ' ', t, flags=re.S)
    t = re.sub(r'\[[^\]\n]*\]\((?:/|https?://|#)[^)\s]*\)', ' ', t)  # a link to a file, page or thread: its text names the deliverable
    t = re.sub(r'\]\([^)\s]*\)', ']', t)
    t = re.sub(r'https?://\S+', ' ', t)
    hits = [m.group(0) for m in PE_FILE.finditer(t)]
    t = PE_FILE.sub(' ', t)
    hits += [m.group(0) for m in PE_STEP.finditer(t)]
    hits += [m.group(0) for m in PE_HEX.finditer(t)] + [m.group(0) for m in PE_KEY.finditer(t)]
    return list(dict.fromkeys(hits))


def _norm(t): return (t or '').replace('\u2019', "'").replace('\u2018', "'").replace('\u201c', '"').replace('\u201d', '"')


# Known false blocks are fixed, not reported as risks (Kilian 2026-12-17: a check shipped with "it could wrongly block a routine
# check-in" listed as a risk; "don't let this happen then", "I don't want to even ask you to do this type of work i just want
# it handled"). A sentence that says a check could wrongly block or refuse something must say why it cannot be designed out.
FALSE_BLOCK = re.compile(r"\b(?:could|might|may|would|can|will)\s+(?:also\s+|still\s+)?(?:wrongly|falsely|mistakenly|incorrectly|wrongfully)\s+"
                         r"(?:block|refuse|stop|flag|catch|reject)|\bfalse(?:ly)?[- ](?:block|refus|alarm|positive|stop)\w*|\bcould\s+(?:block|refuse)\s+"
                         r"(?:a |an |the )?(?:legitimate|real|routine|valid|genuine)\b|\b(?:block|refuse)s?\s+(?:a |an )?(?:legitimate|routine|valid|genuine)\b", I)
CANT_FIX = re.compile(r"\b(?:can't|cannot|can not|couldn't|could not|no way to|impossible to)\b[^.\n]{0,80}\b(?:remov|design|fix|avoid|tell|"
                      r"distinguish|separat|detect|know|see|read|reach)\w*|\bunavoidable\b|\binherent\w*\b|\bnot (?:removable|fixable)\b|"
                      r"\bonly (?:a person|Kilian|you|he) (?:can|could)\b|\bno (?:\w+ )?(?:check|way|code|rule|hook) (?:can|could)\b|\bwithout (?:the check )?(?:also )?(?:letting|opening)\b", I)
DONE_FB = re.compile(r"^\s*(?:[✓✱○•*>-]\s*)?(?:let|allow|make|fix|add|close|refuse|tie|build|extend|stop|remove)\b|\b(?:fixing|closing|closed|removing|fixed|removed|no longer|now pass\w*|passes now|is gone|are gone|stopped|was refused|were refused|got refused|"
                     r"designed out|cleared|removes|fixes|closes|stops (?:refusing|blocking|flagging)|was being|were being|used to)\b", I)


# The part of DONE_FB that reports something already done (not a sentence-leading order like "Build it."): only that
# exempts the sentence after it.
DONE_PAST = re.compile(DONE_FB.pattern[DONE_FB.pattern.index(r'|\b(?:fixing') + 1:], I)


# Any known weak spot, however it is labelled (risk, caveat, limitation, "what it still needs", "On my own", a note in a brief),
# is fixed before the report, not reported (Kilian 2026-12-17: a loose pass shipped and told under "On my own" was "literally
# the exact same request i just told you i wanted to stop making"). Present-tense descriptions of a gap in what was built.
PASS_GAP = re.compile(r"\b(?:passes|pass|gets through|get through|slips? through|lets? [^.\n]{0,40}\bthrough)\b[^.\n]{0,40}\b(?:in any|any session|"
                      r"without (?:a|any|his|the)|unchecked|regardless)\b|\bloophole\b", I)
WEAK_SPOT = re.compile(r"\bloophole\b|\bweak (?:spot|point)s?\b|\bknown gap\b|"
                       r"\b(?:limitation|caveat|known issue|what it still needs|still needs|not covered|isn't covered|is not covered|"
                       r"aren't covered|are not covered)\b|(?<!\bthe )(?<!\ba )\b(?:doesn't|does not|don't|do not|won't|will not|can't|cannot)\s+(?:yet\s+)?"
                       r"(?:cover|check|catch|see|handle|apply to|reach)\b|\bfails? open\b|\bfalls? back to\b|\bonly checks\b|"
                       r"\b(?:is|are) left out of\b|\bleaves? out\b|\bcan (?:still\s+)?(?:slip|sneak|evade|bypass|dodge)\b", I)
OWN_CHOICE = re.compile(r"\binstead of\b[^.\n]*\b(?:since|because)\b", I)
LABELS = re.compile(r"\b(risks?|caveats?|limitations?|still needs|on my own|own choices?)\b")  # a sentence listing these describes the rule
META = re.compile(r"\b(?:catch|catches|caught|refuse|refuses|flag|flags|detect|detects|looks? for|stops?)\b[^.\n]{0,30}?\b(?:any |every |a |the )?"
                  r"(?:weak spots?|false blocks?|gaps?)\b", re.I)  # describes what a weak-spot check does
META_PASSIVE = re.compile(r"\b(?:weak spots?|false blocks?|gaps?)\b[^.\n]{0,30}?\b(?:is|are)\s+(?:still\s+|now\s+|also\s+)?"
                          r"(?:refused|caught|flagged|blocked|stopped)\b", I)
ASKED = re.compile(r"^\W*(?:Kilian|you|he|she|they)\s+(?:asked|wondered|questioned|raised|pointed out)\b", I)
CHECK_TALK = re.compile(r"\b(?:check|checks|checker|hook|hooks|rule|rules|guard|gate)\b", I)
RULE_DESC = re.compile(r"\bas long as\b|\bprovided (?:that )?\b|\bonly (?:if|when|with|once|after)\b|\bcounts? (?:as|when)\b|\bdescribed as\b|\b(?:is|are) refused (?:when|if|unless)\b", I)  # states the rule, not a gap
# A finding the session is working on or just made, not a leftover: a checklist step ("○ Decide real problem or false alarm"),
# a question ("same false alarm or real"), a find ("I found a second false alarm"). Replayed on real posts 2026-12-17.
FINDING = re.compile(r"^\s*[✓✱○]|\bor (?:a )?(?:real|false alarm|genuine)\b|\bfalse alarm or\b|\b(?:found|traced|caught|spotted)\b[^.\n]{0,30}\bfalse (?:alarm|positive|block)", I)


# In a brief (a hand-off to another session), naming a weak spot is how the fix is asked for: a sentence that asks for the
# work, or is followed by one that does, is the brief, not a leftover (coordinator 2026-12-17: two briefs to build this very
# rule were refused; Kilian 2026-12-17 "avoid false positives as much as false negatives").
FIX_VERB = r"(?:fix|build|stop|make|add|write|close|remove|tighten|change|rework|rewrite|catch|handle|cover|block|refuse|allow|let|test|replay|check|verify)"
# A brief asks for the fix when the gap sentence is itself an order to fix it ("Fix the hook so it also checks cards.",
# "Please make the check cover cards: today it only checks posts.") or the very next sentence orders the fix of that gap
# ("The hook only checks posts. Fix that."; "... Make it cover cards too."). An order is a sentence that starts with the verb.
ASK_LEAD = re.compile(r"^\W*(?:(?:please|also|then|now|and)\W+)*" + FIX_VERB + r"\b", I)
# an order that covers every gap the brief lists ("Please fix each cause", "fix them all", "fix all of these")
ASK_ALL = re.compile(r"^\W*(?:(?:please|also|then|now|and)\W+)*" + FIX_VERB + r"\b[^.\n]{0,20}?\b(?:each|every|all|them|these|those|"
                     r"both|the above)\b", I)
ASK_THAT = re.compile(r"^\W*(?:(?:please|also|then|now|and)\W+)*" + FIX_VERB + r"\b.*\b(?:it|this|that|these|those|them|the gap|this gap|that gap)\b", I)


# a brief addressed to a fix thread hands its gaps over as that thread's work (12-17 replay: "False block for the check-fix
# thread: the plain-English wording check refused ..." was refused as a listed weak spot)
FIX_ADDRESS = re.compile(r"^\W*(?:[\w-]+\s+){0,4}(?:for|to)\s+(?:the\s+)?(?:check[- ])?fix(?:ing)?[- ]thread\b|^\W*fix request\b"
                         # a brief that hands its items to a fix thread, or orders each one fixed, anywhere in it (12-17 replay:
                         # "Please have the fix thread ... fix all of the 19", "Please pass them to the fix thread")
                         r"|\b(?:have|ask|pass|hand|send|give|route)\b[^.\n]{0,40}?\bfix(?:ing)?[- ]thread\b"
                         r"|\b(?:should|must|to|please)\s+(?:then\s+)?(?:fix|make|change|handle)\s+(?:each|every|all)\b", I | re.M)


NAME_LIST = re.compile(r"(?:(?<=, )|(?<=: ))(?:weak spot|loophole|known gap|limitation|caveat)(?=,)", I)


def fixable_risks(raw, brief=False):
    """Sentences reporting a weak spot in a check (a false block, or a gap it lets through) with no reason it cannot be removed.
    brief=True (a hand-off): a gap sentence that is itself an order to fix it, or is followed by an order to fix that gap, is the
    request, not a report; any other gap a brief names is refused like a report."""
    out = []
    t = re.sub(r'```.*?```', ' ', _norm(raw), flags=re.S)
    t = re.sub(r'<cited\b.*?</cited>', ' ', t, flags=re.S)
    t = re.sub(r'"[^"\n]{3,}"', '"..."', t)  # a quote (Kilian's words, a check's refusal) reports no weak spot of ours
    sents = re.split(r'(?<=[.!?;])\s+|\n', t)
    # a brief that orders the fix (anywhere in it: "Please fix each cause") names its gaps as the work it hands over
    # (12-17 replay: the coordinator's list of wrongful refusals ending in a fix order was refused)
    if brief and (any(ASK_ALL.search(x) for x in sents) or FIX_ADDRESS.search(t)): return out
    for k, sent in enumerate(sents):
        if CANT_FIX.search(sent) or DONE_FB.search(sent) or len(set(LABELS.findall(sent.lower()))) >= 2 or META.search(sent): continue
        if RULE_DESC.search(sent) or FINDING.search(sent) or CARD_REF.search(sent): continue   # a card awaiting him is no weak spot
        if META_PASSIVE.search(sent) or ASKED.search(sent): continue
        # 12-17 replay review: an "X instead of Y, since Z" own-choice line reports a design choice made, with its reason
        if OWN_CHOICE.search(sent) and not FALSE_BLOCK.search(sent) and not re.search(r'\b(?:still|yet|remains?|left|gap)\b', sent, I): continue   # 12-17 replay: a check's refusal, Kilian's question
        if k and DONE_PAST.search(sents[k - 1]) and not re.search(r'\b(?:still|yet|remains?|left)\b', sent, I): continue  # follows "fixed ..."
        # 12-17 review: a count of false blocks followed by the fix under way ("21 were false blocks. I'm fixing ...")
        if k + 1 < len(sents) and re.search(r"\b(?:fixing|being fixed|fix thread)\b", sents[k + 1], I) \
                and not re.search(r'\b(?:still|yet|remains?|left)\b', sent, I): continue
        sent = NAME_LIST.sub(' ', sent)   # 12-17 review: "weak spot" as one item in a list of check names
        if brief and (ASK_LEAD.search(sent) or (k + 1 < len(sents) and ASK_THAT.search(sents[k + 1]))
                      or (k and sents[k - 1].rstrip().endswith((';', ':')) and ASK_LEAD.search(sents[k - 1]))): continue  # "Fix X; today ..." 
        talk = {x.lower() for x in CHECK_TALK.findall(sent)}
        if talk == {'gate'} and re.search(r'\bround\b', sent, I): talk = set()   # a valuation round's gate is a step, not a check
        if FALSE_BLOCK.search(sent) or PASS_GAP.search(sent) or (WEAK_SPOT.search(sent) and talk):
            out.append(sent.strip()[:120])
    return out


def promises(raw):
    """Sentences that promise future behavior (a future marker, or 'I'll always / make sure / say ...') with no enforcing
    commit, PR or check file named in the same sentence (Kilian 2026-11-30 "stop saying stuff like this when it's not true
    unless it is forcibly fixed"; 22:17Z "I just said to stop saying stuff like this without enforcement")."""
    out = []
    t = re.sub(r'```.*?```', ' ', _norm(raw), flags=re.S)
    t = re.sub(r'"[^"\n]{3,}"', ' ', t)  # quoted phrases (the words a check refuses, Kilian's words) are not a promise
    for sent in re.split(r'(?<=[.!?;])\s+|\n', t):
        if COMMITS.search(sent) and not ENFORCED.search(sent):
            out.append(sent.strip()[:120]); continue
        if (FUTURE.search(sent) or IWILL.search(sent)) and not ENFORCED.search(sent):
            if FUTURE.search(sent) and not IWILL.search(sent) and not re.search(r"\b(?:I|we|my|our|every|each|all|always|never)\b", sent, I): continue
            out.append(sent.strip()[:120])
    return out


VALUE = re.compile(r"\b(?:floor|cap|threshold|weight|factor|lambda|band|window|haircut|discount|premium|beta|width|sigma|"
                   r"vol(?:atility)? target|target vol|multiple|rate|centre|center|tilt|scale|cutoff|hurdle|bar|limit)s?\b"
                   r"[^.\n]{0,40}?\b(?:is|=|at|of|to|sets?|uses?|stays?|becomes?|moves? to)\s+[~$]?[+\-\u2212]?\d+(?:\.\d+)?\s?(?:%|x|bp|bps)?"
                   r"|[~$]?[+\-\u2212]?\d+(?:\.\d+)?\s?(?:%|x|bp|bps)?\s+(?:floor|cap|threshold|weight|haircut|discount|premium|beta|band|window|hurdle|cutoff|lambda|tilt)\b", I)
SOURCE = re.compile(r"https?://|\]\(|\b[\w/.-]+\.(?:py|json|md|csv|jsonl|xlsx)\b|\bdata/|\bcard\b|\bKilian\b|\bRULES\s*\d|"
                    r"\b10-[KQ]\b|\b8-K\b|\bXBRL\b|\bfil(?:ed|ing)\b|\bmeasured\b|\bestimated (?:on|from)\b|\bsource[ds]?\b|\bfrom (?:the )?\w+", I)


# a day of a month ("the Dec 9 window", "since 9 Dec") is a date, not a method value (12-17 replay)
MONTHS = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"


def _date_number(sent, m):
    """The value match's number is a day of a month: "Dec 9 window" (month before it) or "9 Dec" (month after it)."""
    n = re.search(r'\d+(?:\.\d+)?', m.group(0))
    if not n: return False
    i, j = m.start() + n.start(), m.start() + n.end()
    return bool(re.search(rf"\b{MONTHS}\s+$", sent[:i], I) or re.match(rf"\s+{MONTHS}\b", sent[j:], I))


def unsourced_values(raw):
    """A sentence that states a method value (a floor, cap, weight, factor ... set to a number) must name what sets it: a file,
    link, filing, Kilian's card or words, a RULES number, or the data it was measured from (Kilian 2026-11-30)."""
    out = []
    t = re.sub(r'```.*?```', ' ', _norm(raw), flags=re.S)
    for sent in re.split(r'(?<=[.!?;])\s+(?=[A-Z(*-])|\n', t):
        m = next((x for x in VALUE.finditer(sent) if not _date_number(sent, x)), None)
        if m and not SOURCE.search(sent): out.append(m.group(0).strip()[:80])
    return out


VIEW_DIRECT = re.compile(
    r"\b(?:does(?:n't| not)|do(?:n't| not)|won't|will not|can't|cannot|wouldn't)\s+(?:really\s+)?(?:tell|show|give)\s+us\s+"
    r"(?:much|anything|a lot|a great deal|enough)\b|\btells?\s+us\s+(?:very\s+)?(?:little|nothing)\b"
    r"|\b(?:just|only|mostly|probably|likely)\s+noise\b|\bcan(?:'t| ?not)\s+(?:read|draw|take)\s+(?:much|anything)\s+(?:into|from)\b"
    r"|\b(?:ignore|discount|dismiss|disregard|set aside|put aside|shelve|park)\s+(?:our|the|this|that|my)\s+(?:own\s+)?"
    r"(?:view|call|forecast|estimate|read|whisper|signal|thesis|edge|projection)s?\b", I)
VIEW_WEAK = re.compile(
    r"\b(?:un(?:substantiated|proven|confirmed|validated|tested)|anecdotal|speculative)\b"
    r"|\bnot\s+(?:yet\s+|been\s+)?(?:substantiated|proven|confirmed|validated|established|backed|(?:statistically\s+)?significant)\b"
    r"|\b(?:too|very)\s+(?:few|small|thin|noisy|early|weak)\b|\bsmall\s+sample\b|\bonly\s+\d+\s+(?:prints|quarters|observations|"
    r"data points|events|samples|years)\b|\b\d+\s+prints\b|\bnear[- ]zero\b|\b(?:low|weak|no)\s+(?:correlation|evidence|signal|"
    r"track record)\b|\bnot enough\s+(?:evidence|data|history|prints|proof)\b|\binsufficient\s+(?:evidence|data|history)\b", I)
VIEW_DISMISS = re.compile(
    r"\b(?:ignor\w*|discount\w*|dismiss\w*|disregard\w*|set (?:it |this |that )?aside|put (?:it |this |that )?aside|shelv\w*)\b"
    r"|\b(?:no|zero|little|less|low)\s+weight\b|\b(?:not|don't|do not|won't|will not|can't|cannot|shouldn't|should not|wouldn't)\s+"
    r"(?:yet\s+)?(?:act|lean|rely|trust|use|weigh|weight|size|bet|count)\b|\bhold(?:ing)? off\b|\bleave (?:it|that|this) out\b"
    r"|\bdrop(?:ping)? (?:it|that|this|the view|the call)\b|\b(?:fall(?:ing)? back|default(?:ing)?|stick(?:ing)?)\s+(?:to|with)\s+"
    r"(?:the\s+)?(?:street|consensus|market|guide|guidance)\b|\bnot (?:much|meaningful|useful|actionable|informative|worth)\b"
    r"|\bwait(?:ing)? for (?:more|confirmation|proof|validation)\b|\bnot (?:something|enough) to (?:act|go|lean) on\b"
    r"|\bto act on\b", I)
VIEW_AFFIRM = re.compile(
    r"\bin proportion\b|\bnot (?:the same as )?wrong\b|\b(?:never|don't|do not|not|won't|shouldn't)\s+(?:mean\s+(?:we\s+)?)?"
    r"(?:ignore|discount|dismiss|disregard|set aside)\b|\bstill\s+(?:act|count|use|weigh|lean|size|carr)\w*\b|\brather than\s+"
    r"(?:ignor|discount|dismiss|disregard)\w*\b|\bact(?:ing)? on it\b", I)


def dismissed_views(raw):
    """Sentences that dismiss or discount our own view because it is not substantiated yet (Kilian 2026-12-01 "just because
    our view is not substantiated yet should not mean we ignore it"). Refused: a direct dismissal ("doesn't tell us much",
    "just noise", "ignore our view"), or weak-evidence wording (unconfirmed, too few prints, near-zero correlation) in the
    same sentence as a dismissal (ignore, no weight, won't act, wait for confirmation, stick with the Street). Passes when the
    sentence acts on the view in proportion to its evidence or states the rule (in proportion, still counts, not wrong)."""
    out = []
    t = re.sub(r'```.*?```', ' ', _norm(raw), flags=re.S)
    t = re.sub(r'`[^`\n]*`', ' ', t)
    for sent in re.split(r'(?<=[.!?])\s+|\n', t):
        if VIEW_AFFIRM.search(sent): continue
        if VIEW_DIRECT.search(sent) or (VIEW_WEAK.search(sent) and VIEW_DISMISS.search(sent)): out.append(sent.strip()[:120])
    return out


# no-defer (Kilian 2026-12-02 "NO NO NO how many times do i have to say that work goes ahead immediately, I never said or
# asked for these delays" / "Don't let this happen again"; RULES 33): our own work is never put off to a later time.
DEFER = re.compile(
    r"\b(?:after|on|at|by|until|till|before|for|once|when)\s+(?:the\s+|today's\s+|tonight's\s+|this\s+evening's\s+)?(?:market\s+)?close\b"
    r"|\b(?:once|when|after)\s+(?:the\s+)?markets?\s+(?:close|closes|shut|shuts|are\s+closed|is\s+closed)\b"
    r"|\bafter[- ]hours\b|\bafter\s+(?:market|trading)\s+hours\b|\bclose\s+bar\b"
    r"|\b(?:at|with|in|after|until|till|for|by)\s+(?:the\s+|tonight's\s+|the\s+next\s+|next\s+|today's\s+)?nightly\b"
    r"|\btonight\b|\btomorrow\b|\blater\s+(?:today|tonight|this\s+(?:afternoon|evening|week))\b|\bthis\s+(?:evening|afternoon)\b"
    r"|\bovernight\b|\bnext\s+(?:session|trading\s+day|morning|week|business\s+day)\b|\bin\s+the\s+morning\b"
    r"|\bwait(?:s|ing)?\s+(?:for|until|till)\s+(?:the\s+|today's\s+|tonight's\s+)?(?:close|evening|nightly|tomorrow|morning|weekend)\b"
    r"|\b(?:at|after|from|around|by|until|till|before|starting)\s+~?\d{1,2}(?::\d{2})?\s?(?:am|pm)\b", I)
_V = (r"(?:start|starts|starting|begin|begins|beginning|run|runs|running|re-?run|re-?runs|build|builds|building|re-?build|"
      r"re-?builds|do|does|doing|update|updates|publish|publishes|push|pushes|finish|finishes|launch|launches|resume|resumes|"
      r"pick\s+(?:it|this|that)?\s*up|queue|queues|schedule|schedules|defer|defers|hold\s+off|wait|waits|take\s+(?:it|this|that)?\s*live|"
      r"go\s+live|goes\s+live|ship|ships|apply|applies|kick\s+off|kicks\s+off|re-?mark|re-?size|size|post|redo|land|lands|happen|happens)")
SELF_WORK = re.compile(
    r"\b(?:I|we)(?:'ll|'d|'m|'re| will| would| am| are| can| shall| plan to| intend to| need to| have to| must| should)?\s+"
    r"(?:\w+\s+){0,3}?" + _V + r"\b"
    r"|\b(?:round|update|build|rebuild|re-?run|publish|fix|change|work|target|sheet|step|it|this|that|model|line"
    r")\s+(?:\w+\s+){0,3}?(?:will\s+|can\s+|would\s+|is\s+going\s+to\s+|has\s+to\s+|must\s+|needs?\s+to\s+|should\s+)?"
    r"(?:starts?|begins?|kicks?\s+off|go(?:es)?\s+live|lands?|happens?|runs?|waits?|be\s+dated|(?:is|are|be|being|get|gets)\s+"
    r"(?:scheduled|queued|deferred|dated|started|run|built|done|pushed|published|held))\b"
    r"|(?:^|\n)\s*(?:[○✱✓•*>-]\s*)?(?:start|run|re-?run|build|rebuild|publish|push|update|take|do|finish|apply|"
    r"resume|schedule|queue|launch|kick\s+off)\b", I)
EVENT_WAIT = re.compile(
    r"\b(?:after|once|when|until|till)\s+(?:\w+(?:'s)?\s+){0,4}?(?:reports?|reporting|prints?|releases?|results|earnings|files|"
    r"filing|10-[QK]|8-K|call|transcript|guides?|announces?)\b", I)
# 12-18 (nightly stale-quote report): "keep their targets ... until the next session's quotes come in" says when outside
# market data arrives, not work of ours put off. Only with no I/we and no deferral word (left, parked, not sized...) in the
# sentence, so "I'll size it once quotes come in" and "The sizing is left for the next update until quotes come in" are
# still caught.
DATA_WAIT = re.compile(r"^(?![^.]*\b(?:I|we|I'll|we'll|I'd|we'd|I'm|we're)\b)"
                       r"(?![^.]*\b(?:left|leave|leaving|parked|park|deferred|defer|logged|queued|tabled|pushed|for\s+later|"
                       r"follow[- ]?up|not\s+(?:yet\s+)?(?:done|sized|built|run|checked|fixed|updated|started)|haven't|hasn't)\b)[^.]*\b(?:after|once|when|until|till)\s+"
                       r"(?:\w+(?:'s)?\s+){0,4}?(?:quotes?|prices?|pricing|option\s+chains?|chains|market\s+data|data|feeds?|"
                       r"fills?|(?:the\s+)?(?:market\s+)?(?:opens?|open)|markets?\s+(?:re)?opens?)\b", I)
# A rule's data threshold: "once 40 clean prints are in", "until 40 prints are scored", "after at least 20 quarters".
THRESHOLD = re.compile(r"\b(?:once|until|till|when|after|unless)\s+(?:at\s+least\s+|there\s+are\s+)?(?:\{[^}]*\}|\d[\d,]*)\s+"
                       r"(?:\w+\s+){0,3}?(?:prints?|quarters?|observations?|samples?|data\s+points?|names?|trades?|days?|weeks?|months?|"
                       r"years?|runs?|events?|results?)\b(?:\s+(?:are|is|have|has)\s+(?:in|been\s+\w+|scored|collected|available|reached))?", I)
# 12-17 replay review: "That will only show the next time Google drops a timer start" says when an outside event will give
# evidence, not work of ours put off. Only with no I/we doing the waiting work in the sentence.
EVIDENCE_WAIT = re.compile(r"^(?![^.]*\b(?:I|we|I'll|we'll)\b)[^.]*\b(?:will|would|can)\s+only\s+(?:show|be\s+(?:seen|visible|known|proven|"
                           r"confirmed)|prove|tell)\b[^.]{0,30}\b(?:the\s+next\s+time|when|once)\s+(?!I\b|we\b)\w+", I)
PAST = re.compile(r"\b(?:started|ran|built|rebuilt|published|pushed|finished|launched|resumed|applied|shipped|landed|happened|"
                  r"was\s+(?:started|run|built|done|pushed|published)|has\s+(?:started|run|been)|already)\b", I)
NEGATED = re.compile(r"\b(?:no|not|never|don't|do not|stop|without|instead of|rather than|isn't|aren't|won't)\b", I)


def deferrals(raw):
    """Sentences that put our own approved work off to a later time (after the close, at the nightly, tonight, tomorrow, a
    clock time). Waiting on outside data (after the print, once the 10-Q files), past tense and sentences with no work of
    ours pass."""
    out = []
    t = re.sub(r'```.*?```', ' ', _norm(raw), flags=re.S)
    t = re.sub(r'`[^`\n]*`', ' ', t); t = re.sub(r'\]\([^)\s]*\)', ']', t); t = re.sub(r'https?://\S+', ' ', t)
    for sent in re.split(r'(?<=[.!?;])\s+|\n', t):
        if not sent.strip() or not DEFER.search(sent) or EVENT_WAIT.search(sent): continue
        w = SELF_WORK.search(sent)
        if not w: continue
        if PAST.search(sent) and not re.search(r"\b(?:will|'ll|has to|have to|must|needs? to|going to)\b", sent, I): continue
        # a date before today dates a past event (Kilian 12-21: a no-year date is this year in a past-tense sentence, next
        # year in a present-tense one)
        if _past_date(sent) and not re.search(r"\b(?:will|'ll|going to|next)\b", sent, I): continue
        out.append(sent.strip())
    return out


_MON = {k: i + 1 for i, k in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'))}
DATE_MD = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(\d{4}))?", I)


PAST_TENSE = re.compile(r"\b(?:was|were|did|had|began|came|went|ran|got|gave|took|made|sent|said|told|wrote|began|"
                        r"[a-z]{3,}ed)\b", I)
PRESENT_TENSE = re.compile(r"\b(?:is|are|am|will|'ll|shall|going\s+to|starts|runs|begins|lands|happens|goes|gets|comes|"
                           r"opens|closes|kicks\s+off|finishes|publishes|updates)\b", I)


def _past_date(sent, today=None):
    """True when the sentence names a calendar date before today (ET): the clock words in it then date a past event, not work
    of ours put off. A date with no year goes by the sentence's tense (Kilian 2026-12-21: "IF IT'S PRESENT TENSE IT'S NEXT
    YEAR AND IF IT'S PAST TENSE IT'S THIS YEAR"): past tense, this year; present or future tense, next year, so never past."""
    import datetime
    today = today or (datetime.datetime.utcnow() - datetime.timedelta(hours=5)).date()
    past_tense = bool(PAST_TENSE.search(sent)) and not PRESENT_TENSE.search(sent)
    for m in DATE_MD.finditer(sent):
        if not m.group(3) and not past_tense: continue
        try: d = datetime.date(int(m.group(3) or today.year), _MON[m.group(1).lower()[:3]], int(m.group(2)))
        except ValueError: continue
        if d < today: return True
    return False


# no-park (Kilian 2026-12-08, on "I haven't sized that yet; it's logged for T's next update": "this falls under pushing work
# back for no reason never say this and do it now"; RULES 33). no-defer knows only clock and calendar words; this catches work
# parked on a later round of our own ("next update / run / pass"), a follow-up, or admitted as not done yet.
LATER = re.compile(
    r"\b(?:the\s+|a\s+|its\s+|their\s+|each\s+(?:name's\s+)?|every\s+|[A-Z]{1,5}'s\s+|this\s+name's\s+)?"
    r"(?:next|following|later|future|subsequent|another)\s+(?:model\s+|update\s+|driver\s+)?(?:update|run|round|refresh|rebuild|"
    r"pass|review|revisit|iteration|cycle|version|session|time|look|step|go|build|cut)s?\b"
    r"|\bfor\s+later\b|\b(?:in|as|for)\s+(?:a\s+)?follow[- ]?ups?\b|\bfollow[- ]?up\s+(?:item|pass|round|update|work|task)s?\b"
    r"|\bdown\s+the\s+road\b|\bcome\s+back\s+to\b|\brevisit(?:ed|ing)?\b(?:\s+\w+){0,3}\s+later\b|\blater\s+on\b", I)
PARK = re.compile(
    r"\b(?:log|logs|logged|logging|note|notes|noted|park|parks|parked|flag|flags|flagged|track|tracks|tracked|leave|leaves|left|"
    r"save|saved|keep|kept|hold|holds|held|carry|carries|carried|add|added|put|queue|queued|defer|deferred|revisit|revisits|"
    r"leaving|noting|parking|flagging|tracking|saving|keeping|holding|carrying|adding|putting|queuing|deferring|revisiting|"
    r"handling|tabling|pushing|moving|bumping|logging|addressing|"
    r"revisited|address|addressed|handle|handled|size|sized|sizing|look|looks|fold|folded|pick|picked|table|tabled|push|pushed|"
    r"move|moved|bump|bumped|consider|considered|check|checked|test|tested|model|modeled|modelled|fix|fixed|"
    r"is|it's|that's|this's|goes|go|will|'ll|can|should|would|could|may|might)\b", I)
_DONE_V = (r"(?:sized|quantified|checked|tested|modeled|modelled|run|ran|estimated|measured|looked\s+(?:at|into)|worked\s+(?:out|"
           r"through)|done|built|priced|scored|computed|valued|calculated|verified|confirmed|traced|reconciled|fixed|applied|"
           r"folded|booked|studied|backtested|explored|dug\s+into|gotten\s+to|got\s+to)")
UNDONE = re.compile(
    r"\b(?:haven't|have\s+not|hasn't|has\s+not|didn't|did\s+not|not|isn't|is\s+not|aren't|are\s+not|wasn't|weren't)\s+(?:been\s+|yet\s+)?"
    + _DONE_V + r"\b(?:\s+\w+){0,5}?\s+yet\b"
    r"|\b(?:not|un)\s*-?\s*(?:yet\s+)?" + _DONE_V + r"\s+yet\b"
    r"|\b(?:still|yet)\s+(?:to\s+be|needs?\s+to\s+be|has\s+to\s+be)\s+" + _DONE_V + r"\b"
    r"|\b(?:one|an|the|other|remaining)\s+open\s+(?:point|item|question|thread)s?\b|\bunsized\b|\bTBD\b|\bleft\s+open\b"
    r"|\b(?:I|we)\s+(?:haven't|have\s+not|didn't|did\s+not)\s+(?:yet\s+)?" + _DONE_V + r"\b"
    r"|\b(?:I|we)\s+(?:didn't|did\s+not)\s+(?:yet\s+)?(?:size|check|test|model|run|estimate|measure|look\s+(?:at|into)|price|"
    r"compute|value|calculate|verify|confirm|trace|reconcile|quantify|backtest)\b", I)
UNDER_WAY = re.compile(
    r"\b\w+ing\b(?:\s+[\w'.%$-]+){0,5}?\s+(?:it\s+)?now\b|\b(?:I'm|I\s+am|we're|we\s+are)\b[^.;]*\bnow\b|^\s*now\b"
    r"|\b(?:I'm|I\s+am|we're|we\s+are)\s+(?!(?:leaving|parking|saving|holding|deferring|keeping|logging|noting|waiting|"
    r"postponing|pausing|tabling|queuing|queueing|tracking|flagging|adding|putting|moving|pushing|carrying)\b)\w+ing\b"
    r"|\b(?:right\s+away|at\s+once|in\s+this\s+turn|under\s*way|in\s+progress|already\s+(?:started|running)|"
    r"starting\s+(?:it|this|that|on)|doing\s+(?:it|this|that))\b"
    # 12-21 (coordinator): "not checked yet, while work is still going" reports the state of running work, not work put off
    r"|\bstill\s+(?:running|going|going\s+on|in\s+progress|under\s*way|being\s+\w+ed)\b"
    r"|\b(?:new\s+thread|own\s+thread|separate\s+thread|the\s+coordinator|message_coordinator|handed?\s+(?:it|this|that)?\s*(?:off|over)?\s*to)\b", I)


RULE_OBJECT = re.compile(r"\b(?:stops?|stopping|catch(?:es)?|catching|blocks?|refuses?|forbids?|bans?)\s+(?:me\s+|us\s+|you\s+|a\s+thread\s+)?"
                         r"(?:from\s+)?(?:putting|pushing|leaving|parking|deferring|delaying|logging)\b", I)
SELF_CORRECTION = re.compile(
    r"\b(?:earlier|before|above|previously)\b[^.;]{0,40}\b(?:I|we)\s+(?:said|told|wrote|gave|claimed|answered|stated)\b"
    r"|\b(?:I|we)\s+(?:said|told\s+you|wrote|gave\s+you|claimed|answered|stated)\b[^.;]{0,60}\b(?:but|and)\b"
    r"|\bmy\s+(?:first|earlier|last|previous|old)\s+(?:answer|reply|message|post|figure|number|claim)\b"
    r"|\b(?:that|it|this)\s+was\s+(?:wrong|incorrect|a\s+guess|my\s+(?:guess|mistake|error))\b"
    r"|\btreat\s+(?:it|that|this|them)\s+as\s+(?:unchecked|unverified|a\s+guess)\b|\bI\s+(?:stated|said)\s+\w+\s+as\s+fact\b", I)


def parked(raw):
    """Sentences that leave work we found for a later round of our own (next update, a follow-up, for later) or admit it is not
    done yet. A sentence passes when it or the next one says the work is under way now or handed to a new thread / the
    coordinator, when it waits on outside data, or when the words are quoted."""
    out = []
    t = re.sub(r'```.*?```', ' ', _norm(raw), flags=re.S)
    t = re.sub(r'`[^`\n]*`', ' ', t); t = re.sub(r'\]\([^)\s]*\)', ']', t); t = re.sub(r'https?://\S+', ' ', t)
    t = re.sub(r'"[^"\n]{0,300}"', ' ', t)
    sents = [x for x in re.split(r'(?<=[.!?;:])\s+|\n', t)]
    for i, sent in enumerate(sents):
        if not sent.strip(): continue
        hit = (LATER.search(sent) and PARK.search(sent)) or UNDONE.search(sent)
        if not hit: continue
        nxt = sents[i + 1] if i + 1 < len(sents) else ''
        if UNDER_WAY.search(sent) or UNDER_WAY.search(nxt): continue
        if EVENT_WAIT.search(sent) or EVIDENCE_WAIT.search(sent) or DATA_WAIT.search(sent): continue
        # 12-18 (scoring doc): "applies once 40 clean prints are in; measured so far +4.5% on 14 prints, not applied yet"
        # states a rule's data threshold not met, not work of ours put off
        if THRESHOLD.search(sent) or (i and THRESHOLD.search(sents[i - 1]) and UNDONE.search(sent)
                                      and not re.search(r"\b(?:I|we)\b", sent)): continue
        if re.search(r"\b(?:never|don't|do\s+not|no)\b[^.]{0,40}\b(?:log|logged|park|parked|leave|left|defer|push)", sent, I): continue
        # 12-21: "the check that stops me from putting work off to a later time" names the rule, it parks nothing
        if RULE_OBJECT.search(sent): continue
        # 12-21 ("what day was this project started"): "Earlier I said Nov 30, but I didn't verify it" owns up to an unchecked
        # claim already made; it parks no work. Only an UNDONE hit with no later-round word, beside a correction marker.
        if not LATER.search(sent) and (SELF_CORRECTION.search(sent) or (i and SELF_CORRECTION.search(sents[i - 1]))): continue
        out.append(sent.strip())
    return out



# no-offer (Kilian 2026-12-09, on the Itô design thread's "Test plan, if you want it run" and the coordinator's relay of it:
# "this should have gone ahead automatically" / "why didn't this fall under the automatic study case"; RULES 33). obvious-question
# needs an "I'll / we can" beside the "if you want"; this catches the bare conditional offer of a study, test or run.
OFFER_COND = re.compile(
    r"\bif (?:you(?:'d| would| do)? (?:want|like|prefer|wish)|(?:it's |that's |this is )?(?:wanted|desired|useful|helpful|"
    r"of interest)|you(?:'re| are) interested)\b(?!\s+to\b)"
    r"|\bshould you (?:want|wish|like)\b|\bon (?:request|your (?:go|ok|okay|word|say|signal|approval|green light))\b"
    r"|\bsay the word\b|\bjust say (?:so|go|the word)\b|\bgive me the (?:go|word|nod|green light)\b|\bawaiting your (?:go|ok|okay|"
    r"approval|sign-?off|call|word)\b|\bwhen(?:ever)? you(?:'re| are) ready\b|\b(?:your call|up to you)\b"
    r"|\bready to (?:run|go|start|kick off|launch)\b[^.\n]{0,40}\bwhen(?:ever)? you\b", I)
OFFER_WORK = re.compile(
    r"\b(?:stud(?:y|ies)|tests?|test[- ]plans?|backtests?|back-tests?|experiments?|analys[ie]s|trials?|sweeps?|grid|deep[- ]dives?|"
    r"investigations?|validations?|out[- ]of[- ]sample|OOS|probes?|run|runs|rerun|re-run|ran|running|tested|testing|"
    r"study|studied|measure|measured|dig into|look into|try|tried|explore|kick off|start|build|built)\b", I)
OFFER_DONE = re.compile(r"\b(?:I|we)\s+(?:ran|tested|studied|backtested|measured|built|finished|started)\b|\bresults?\s+(?:are|is)\s+in\b", I)


def offers(raw):
    """Sentences that offer a study, test or run on condition of Kilian's wish ("Test plan, if you want it run") instead of
    starting it. Passes when the sentence or the next one says it is under way now or handed to a new thread / the coordinator,
    when it reports work already done, or when the words are quoted."""
    out = []
    t = re.sub(r'```.*?```', ' ', _norm(raw), flags=re.S)
    t = re.sub(r'`[^`\n]*`', ' ', t); t = re.sub(r'\]\([^)\s]*\)', ']', t); t = re.sub(r'https?://\S+', ' ', t)
    t = re.sub(r'"[^"\n]{0,300}"', ' ', t)
    sents = re.split(r'(?<=[.!?;])\s+|\n', t)
    for i, sent in enumerate(sents):
        if not sent.strip() or not OFFER_COND.search(sent) or not OFFER_WORK.search(sent): continue
        nxt = sents[i + 1] if i + 1 < len(sents) else ''
        if UNDER_WAY.search(sent) or UNDER_WAY.search(nxt) or OFFER_DONE.search(sent): continue
        if re.search(r"\b(?:never|don't|do\s+not|no)\b[^.]{0,40}\b(?:offer|ask)", sent, I): continue
        out.append(sent.strip()[:140])
    return out

# unopenable (RULES 40): never say a page, link or source would not open (failed to load, paywalled, 404s, blocked ...) unless
# valuation/source_ladder.py shows every route tried and failed for that page, and the thread's own tool calls show the
# searches and fetches it logged.
UNOPEN = re.compile(
    r"\b(?:could(?:n't| not)|can(?:'t|not| not)|would(?:n't| not)|won't|will not|did(?:n't| not)|does(?:n't| not)|do(?:n't| not)|"
    r"unable to|fail(?:ed|s|ing)? to|refus(?:ed|es) to)\s+(?:be\s+|get\s+|even\s+)?(?:open|load|fetch|access|reach|retrieve|"
    r"render|resolve|opened|loaded|fetched|accessed|reached|retrieved|rendered|resolved)\b"
    r"|\b(?:is|was|are|were|be|been|got|gets?|seems?|looks?|stays?|remained|remains?)\s+(?!(?:what|who|which|that|where)\b)(?:\w+\s+)?(?:paywalled|blocked|inaccessible|"
    r"unreachable|unavailable|unopenable|dead|gone|walled|gated|broken|offline|taken down)\b"
    r"|\bbehind (?:a |the |its )?(?:pay|login|log-in|sign-?in|registration|subscriber|subscription)[- ]?wall\b|\bpaywall(?:ed)?\b"
    r"|\b(?:unopenable|inaccessible|unreachable|unretrievable)\b|\bnot (?:openable|accessible|reachable|retrievable|loadable)\b"
    r"|\b(?:returns?|returned|returning|gives?|gave|throws?|threw|hits?|got|answers?|answered)\s+(?:a\s+|an\s+|only\s+)?(?:real\s+|hard\s+)?"
    r"(?:HTTP\s+)?(?:4\d\d|5\d\d|error|timeout|captcha|cloudflare)\b|\btimed out\b|\btimes out\b(?!\s+of\b)|\b(?:404|403|410)s?\b"
    r"|\b(?:blocks?|blocked|refus(?:es|ed)|rejects?|rejected|denie[sd]|den(?:y|ying))\s+(?:the\s+|our\s+|my\s+|a\s+|an\s+|its\s+|every\s+)?"
    r"(?:\w+\s+)?(?:fetch(?:es)?|requests?|access|downloads?|crawl|loads?|scrap\w*|bots?|scripts?)\b", I)
UN_PAGE = re.compile(r"(?<!-)\b(?:pages?|links?|url|urls|sites?|websites?|articles?|sources?|pdfs?|reports?|posts?|notes?|blogs?|stor(?:y|ies)|"
                     r"documents?|papers?|substack|medium|feeds?|transcripts?|releases?|pieces?|web|address(?:es)?|copy|copies|"
                     r"columns?|interviews?|decks?)\b|https?://|\b[\w-]+\.(?:com|org|net|io|co)\b", I)
UN_OK = re.compile(r"\b(?:none of (?:the|them|these)|no (?:page|source|link)s? (?:was|were|is|are)|nothing (?:was|is)|every (?:page|source|link)s? "
                   r"(?:opened|loaded)|all (?:pages|sources|links) (?:opened|loaded))\b"
                   r"|\b(?:source_ladder|RULES(?:\.md)?\s*40)\b[^.\n]*\b(?:never|unless|until|only (?:when|after)|refus\w*|not permitted)\b"
                   r"|\b(?:never|unless|until|only (?:when|after)|refus\w*|not permitted)\b[^.\n]*\b(?:source_ladder|RULES(?:\.md)?\s*40)\b", I)
URL_RX = re.compile(r"https?://[^\s)\]>\"'`]+")
FETCH_TOOLS = re.compile(r"^(?:WebFetch|Agent|Task|mcp__.*navigate.*|mcp__claude-in-chrome__browser_batch|mcp__.*get_page_text.*)$")


def _tool_calls(path):
    """(fetch texts, search queries) of this thread's own tool calls, lower-cased."""
    F, Q = [], []
    for e in _entries(path) if path else []:
        c = (e.get('message') or {}).get('content')
        for b in c if isinstance(c, list) else []:
            if b.get('type') != 'tool_use': continue
            n, inp = b.get('name') or '', b.get('input') or {}
            if n == 'WebSearch': Q.append(re.sub(r'\s+', ' ', str(inp.get('query') or '')).strip().lower())
            elif FETCH_TOOLS.match(n): F.append(json.dumps(inp).lower().replace('\\/', '/'))
    return F, Q


# describing what a check misread something as ("a sentence ... read as a page that wouldn't open") is not the claim itself
MISREAD = re.compile(r"\b(?:read|reads|reading|refus(?:e|es|ed|ing)|flag(?:s|ged|ging)?|taken|takes|treat(?:s|ed|ing)?|mistak(?:e|es|en|ing)|"
                     r"misread\w*|count(?:s|ed|ing)?|blocked|judg(?:e|es|ed|ing)|catch(?:es)?|caught)\b[^.;\n]{0,80}?\bas\b", I)
# talking about the check or the kind of claim it looks for ("the check for pages that won't open", "only fires on claims that a
# page failed to open") is not itself a claim that a page did not open (12-17 coordinator relay)
META = re.compile(r"\b(?:claims?|claiming|checks?\s+for|rules?\s+(?:about|on|for)|matcher\s+for|wording\s+about|fix(?:es)?\s+for|"
                  r"refusals?\s+(?:of|for)|blocks?\s+(?:of|for)|misjudg\w*)\s+(?:that\s+)?"
                  r"(?:a\s+|an\s+|the\s+|any\s+|every\s+)?(?:web\s+)?(?:pages?|links?|sources?|sites?|urls?)\b", I)


def _meta(prose, i):
    """The clause before the unopenable words names the check or the kind of claim, or says what something was taken as."""
    a = max(prose.rfind(c, 0, i) for c in (',', ';', ':', '(', ')', ' because ', ' while ', ' but '))
    return bool(META.search(prose[a + 1:i]) or MISREAD.search(prose[a + 1:i]))


def _clause(t, i, j):
    """The clause around t[i:j]: from the last clause break before it to the next one after it."""
    a = max(t.rfind(c, 0, i) for c in (',', ';', ':', '(', ')', ' because ', ' so ', ' while ', ' but '))
    ends = [k for k in (t.find(c, j) for c in (',', ';', ':', '(', ')', ' because ', ' so ', ' while ', ' but ')) if k >= 0]
    return t[a + 1:min(ends) if ends else len(t)]


UN_STATE = re.compile(r"^(?:is|was|are|were|be|been|got|gets?|seems?|looks?|stays?|remained|remains?)\b", I)
UN_PRONOUN = re.compile(r"^(?:it|they|this|that|these|those|which|one)$", I)


def _state_subject_ok(prose, m):
    """For "X is gone / dead / unavailable ...", X itself must be the page (12-17 review: "the engine re-run refusal is gone",
    "the hour of leeway on the page check is gone" are about a rule that was removed, not a page). A pronoun subject keeps the
    clause test."""
    if not UN_STATE.match(m.group(0)): return True
    w = re.findall(r"[\w.-]+", prose[:m.start()])
    if not w: return False
    head = w[-1]
    return bool(UN_PRONOUN.match(head) or UN_PAGE.fullmatch(head) or re.fullmatch(r"[\w-]+\.(?:com|org|net|io|co)", head, I))


def unopenable_claims(raw, path=None):
    """Sentences that say a page did not open with no complete proof from valuation/source_ladder.py (RULES 40)."""
    t = re.sub(r'```.*?```', ' ', _norm(raw or ''), flags=re.S)
    sents = [s for s in re.split(r'(?<=[.!?;])\s+(?=[A-Z(*\[`-])|\n', t) if s.strip()]
    hits = []
    for sent in sents:
        # a bare URL stands as the word "link" so the clause test can see it; a Markdown link keeps only its text (12-17 replay:
        # "The fix is merged ([PR 166](url)), but ... I can't reach that Sheet's script editor" is not about the PR page)
        prose = URL_RX.sub(' link ', re.sub(r'\]\([^)\s]*\)', ']', sent)).replace('`', ' ')
        if not UNOPEN.search(prose) or UN_OK.search(prose): continue
        urls = list(dict.fromkeys(u.rstrip('.,;:') for u in URL_RX.findall(sent)))
        # the page it is about sits in the same clause as the unopenable words (12-17 replay: "repeats are still blocked,
        # because the checks throw out a wrong-source alternative" is about checks, not a page)
        near = any(UN_PAGE.search(_clause(prose, m.start(), m.end())) and not _meta(prose, m.start())
                   and _state_subject_ok(prose, m) for m in UNOPEN.finditer(prose))
        bare = URL_RX.findall(re.sub(r'\]\([^)\s]*\)', ']', sent))  # a URL written out, not a Markdown link's target
        if not (near or bare): continue
        hits.append((sent, urls))
    if not hits: return []
    try:
        sys.path.insert(0, VAL); import source_ladder as L
    except Exception as e:
        return [f'"{s.strip()[:100]}": cannot read the proof (valuation/source_ladder.py: {type(e).__name__})' for s, _ in hits]
    F, Q = _tool_calls(path)
    def seen(r):
        u = L.norm(r.get('url'))
        if r.get('rung') == 'fetch_tool': return any(u in f for f in F)
        if r.get('rung') == 'wayback_fetch': return any(u in f and 'archive.org' in f for f in F)
        if r.get('query'): return re.sub(r'\s+', ' ', r['query']).strip().lower() in Q
        return bool(r.get('tried'))
    out = []
    for sent, urls in hits:
        short = sent.strip()[:100]
        claimed = [u for u in urls if L.rows(u)]
        if not claimed:
            out.append(f'"{short}": ' + ('no route was tried for ' + ', '.join(urls[:3]) if urls else 'name the page: link the URL that did not open')
                       + '; run source_ladder.py exhaust URL, then log fetch_tool, syndicated and author_original')
            continue
        for u in claimed:
            st = L.status(u, seen=seen)
            why = L.refusal(u, st)
            copies = [c for c in st['opened'].values() if c]
            if not why and copies and not any(L.norm(c) in ' '.join(L.norm(x) for x in urls) for c in copies):
                why = f'{u}: a copy opened ({", ".join(copies[:2])}); use it and link it in the same sentence'
            if why: out.append(f'"{short}": {why}')
            else:
                try: L.mark_verified(u)
                except OSError: pass
    return out


# absence (RULES 43): "we never had a target", "it has no runs", "there was no bid level", "no price was reported" only on
# valuation/absence_search.py's logged search of every store (data/*.json, runs/*/*.json, git history), clean or with its hits
# read and cleared; a deal or price claim also needs a press search naming the figure and one in a non-English language, each
# in this thread's own WebSearch calls (Kilian 2026-12-09, the Modine recap: "flatly not correct like concerningly so").
AB_TGT = (r"(?:(?:research |price |our own |own |model )?targets?|(?:driver )?models?|forecasts?|runs?|research rounds?|estimates?|"
          r"valuations? of our own|coverage|pre-?print (?:logs?|EPS)|predictions?)")
AB_DEAL = (r"(?:bids?|offers?|deal (?:values?|prices?|terms|sizes?)|takeover (?:prices?|values?)|purchase prices?|prices?|valuations?|"
           r"(?:dollar |reported )?(?:figures?|numbers?|amounts?)|terms|premiums?|per[- ]share (?:prices?|values?|offers?)|price tags?)")
AB_HAVE = (r"(?:never\s+(?:had|have|has|built|set|made|ran|run|published|modell?ed|covered|forecast|priced)|not\s+ever\s+had|"
           r"(?:have|had|has|there(?:'s| is| was| were| are| has been| have been))\s+(?:never\s+(?:been\s+)?)?(?:no|not\s+(?:been\s+)?(?:a|an|any))|"
           r"(?:didn't|did not|don't|do not|doesn't|does not|hasn't|has not|haven't|have not)\s+(?:ever\s+)?(?:have|had|hold|carry|carried)\s+(?:a|an|any|our own)?|"
           r"no\s+(?:record|trace|sign)\s+of|none\s+(?:exists?|on (?:file|record))|nothing\s+on\s+(?:file|record))")
AB_REPORTED = (r"(?:was(?:n't| not)|were(?:n't| not)|has(?:n't| not) been|had(?:n't| not) been|is(?:n't| not)|are(?:n't| not)|never\s+(?:been\s+)?|not)\s*"
               r"(?:reported|disclosed|made public|published|given|named|leaked|mentioned|public|out)|\bundisclosed\b|\bno\s+(?:one|outlet|report|press)\s+"
               r"(?:reported|named|gave|put)")
AB_TGT_RX = re.compile(rf"\b{AB_HAVE}\b[^.\n]{{0,60}}?\b{AB_TGT}\b|\bno\s+(?:own\s+|prior\s+|earlier\s+|previous\s+|existing\s+|past\s+)?"
                       rf"{AB_TGT}\s+(?:of (?:our|its) own|on (?:this|the|that) name|for (?:this|that|the) name|on (?:file|record)|exists?|ever|"
                       rf"before|at all|to compare)\b", I)
AB_DEAL_RX = re.compile(rf"\b{AB_HAVE}\b[^.\n]{{0,60}}?\b{AB_DEAL}\b|\bno\s+(?:reported\s+|disclosed\s+|public\s+)?{AB_DEAL}\s*"
                        rf"(?:levels?\s+|values?\s+)?(?:was\s+|were\s+|has been\s+|had been\s+)?(?:reported|disclosed|public|given|named|"
                        rf"to (?:measure|compare|check|test))\b|\b{AB_DEAL}\b[^.\n]{{0,50}}?{AB_REPORTED}", I)
AB_SKIP = re.compile(r"\b(?:until|unless|will|won't|would|should|could|if|once|when)\b|\babsence_search\b|\bRULES(?:\.md)?\s*43\b"
                     r"|\b(?:the search|absence_search|it|the log) (?:found|shows?)\b", I)
# RULES 43 is about a name or a reported figure; a clause whose subject is an item inside a model ("the interest-expense swap
# still has no reasoned estimate", 12-17 replay) reports an audit finding about that item, not that a name was never covered.
AB_ITEM = re.compile(r"(?:^|[,;:(]\s*)[Tt]he\s+(?!name\b|company\b|stock\b|ticker\b|firm\b|business\b|coverage\b)[a-z][\w-]*"
                     r"(?:\s+(?!we\b|it\b)[a-z][\w-]*){0,4}\s+(?:(?:still|also|yet|now|currently)\s+)?$")
AB_TICKER = re.compile(r'(?<![\w$/.-])\$?([A-Z]{2,5})(?![\w/-])')


def absence_claims(raw, path=None):
    """Sentences that say a target/model never existed or a bid/price was never reported, with no complete
    valuation/absence_search.py proof for the name in this session (RULES 43)."""
    hits = absence_hits(raw)
    if not hits: return []
    return _absence_unproved(hits, path)


def absence_hits(raw):
    """(sentence, prose, deal) for each sentence that makes an absence claim RULES 43 covers, before any proof is looked up."""
    t = re.sub(r'```.*?```', ' ', _norm(raw or ''), flags=re.S)
    t = re.sub(r'`[^`\n]*`', ' ', t); t = re.sub(r'"[^"\n]{0,300}"', ' ', t)
    sents = [s for s in re.split(r'(?<=[.!?;])\s+(?=[A-Z(*\[`-])|\n', t) if s.strip()]
    hits = []
    for sent in sents:
        prose = re.sub(r'\]\([^)\s]*\)', ']', URL_RX.sub(' ', sent))
        if AB_SKIP.search(prose): continue
        deal = bool(AB_DEAL_RX.search(prose))
        m = AB_TGT_RX.search(prose)
        if m and not deal and AB_ITEM.search(prose[:m.start()]): m = None   # a value inside a model, not a name's coverage
        if deal or m: hits.append((sent, prose, deal))
    return hits


def _absence_unproved(hits, path):
    try:
        sys.path.insert(0, VAL); import absence_search as A
    except Exception as e:
        return [f'"{s.strip()[:100]}": cannot read the proof (valuation/absence_search.py: {type(e).__name__})' for s, *_ in hits]
    _, Q = _tool_calls(path)
    seen = lambda q: re.sub(r'\s+', ' ', q).strip().lower() in Q
    R = A.all_rows()
    known = {r['sym']: (r.get('name') or '') for r in R if r.get('sym')}
    out = []
    for sent, prose, deal in hits:
        short = sent.strip()[:100]
        syms = [s for s in dict.fromkeys(AB_TICKER.findall(prose)) if s not in AI_STOP and s not in F_STOP]
        syms += [s for s, n in known.items() if n and s not in syms and re.search(rf"\b{re.escape(n.split()[0])}\b", prose, I)]
        if not syms:  # "this name": the name this session searched last
            st = [r for r in R if r.get('kind') == 'store']
            if not st:
                out.append(f'"{short}": no search logged in this session; run python3 /mnt/project-files/valuation/absence_search.py '
                           'search SYM --name "Company" and name the ticker'); continue
            syms = [st[-1]['sym']]
        for s in syms:
            why = A.refusal(s, deal=deal, seen=seen)
            if why: out.append(f'"{short}": {why}')
    return out


# filing-claim (RULES 42): a filing exists / does not exist / could not be confirmed only on valuation/edgar_filings.py's logged answer.
FORM_RX = (r"(?:NT\s?10-[QK]|8-K(?:/A)?|10-[QK](?:/A)?|10-KT|6-K|20-F|40-F|S-[1348](?:/A)?|F-[13]|DEF\s?14A|PRE\s?14A|"
           r"SC\s?13[DG](?:/A)?|13[DG]|Form\s+[345]|424B\d|S-8|11-K|SD|8-A12B)")
FORM_FIND = re.compile(rf"(?<![\w-]){FORM_RX}(?![\w-])", I)
ITEM_FIND = re.compile(r"\bItem\s+(\d\.\d\d)\b", I)
FILE_VERB = r"(?:fil(?:e|es|ed|ing)|submitted|furnished|lodged|put out|issued)"
F_UNSURE = re.compile(
    r"\b(?:could(?:n't| not)|can(?:'t|not| not)|did(?:n't| not)|was(?:n't| not)(?: able)?|were(?:n't| not)(?: able)?|unable|not able|"
    r"have(?:n't| not)(?: been able)?|failed)\s+(?:yet\s+)?(?:to\s+)?(?:confirm|verify|check|determine|establish|tell|see|find out|rule out|"
    r"pin down|be sure|confirmed|verified|checked|determined|established)\b[^.\n]{0,200}\b(?:whether|if|that|any|an?|the)\b"
    r"|\b(?:unclear|unknown|uncertain|not clear|unconfirmed|unverified|not sure|no way to (?:tell|know|confirm))\b"
    r"|\bmay (?:or may not )?(?:have|not have)\s+" + FILE_VERB +
    r"|\bEDGAR(?:'s)?\b[^.\n]{0,60}\b(?:refus\w*|block\w*|fail\w*|wouldn't|would not|did(?:n't| not)|could(?:n't| not)|denied|"
    r"timed out|errored|403|429|unavailable|down)\b", I)
F_NEG = re.compile(
    rf"\b(?:no|never|not|n't|without|zero|none)\b[^.\n]{{0,80}}{FILE_VERB}|\b{FILE_VERB}\b[^.\n]{{0,40}}\b(?:no|none|nothing)\b"
    rf"|\bthere (?:was|is|were|are|has been|have been)\s+no\b|\bno\s+(?:new\s+|separate\s+|such\s+|later\s+)?{FORM_RX}", I)
F_POS = re.compile(rf"\b{FILE_VERB}\b", I)
F_FUTURE = re.compile(r"\b(?:will|would|could|should|must|once|when|until|if|unless|expected|expects?|due|plans?|deadline|"
                      r"by (?:the|its)|going to|has to|have to|need(?:s)? to|grace)\b", I)
F_STOP = {'NT', 'SEC', 'EDGAR', 'ITEM', 'NO', 'YES', 'FAILED', 'DEF', 'PRE', 'SC', 'SD', 'FORM', 'NOT', 'II', 'III', 'IV', 'Q', 'K'}
F_RULE = re.compile(r"\b(?:edgar_filings|RULES(?:\.md)?\s*42)\b", I)
F_ARCHIVE = re.compile(r"https?://(?:www\.)?sec\.gov/Archives/edgar/data/\d+/\d{18}", I)


def _filing_rows():
    try:
        sys.path.insert(0, VAL); import edgar_filings as E
    except Exception as e:
        raise RuntimeError(f'valuation/edgar_filings.py: {type(e).__name__}')
    return list(E.rows()), E.form_ok


def filing_claims(raw):
    """Sentences that say a filing exists, does not exist or could not be confirmed with no edgar_filings.py answer (RULES 42)."""
    t = re.sub(r'```.*?```', ' ', _norm(raw or ''), flags=re.S)
    sents = [s for s in re.split(r'(?<=[.!?;])\s+(?=[A-Z(*\[`-])|\n', t) if s.strip()]
    hits = []
    for sent in sents:
        # a bare URL stands as the word "link" so the clause test can see it; a Markdown link keeps only its text (12-17 replay:
        # "The fix is merged ([PR 166](url)), but ... I can't reach that Sheet's script editor" is not about the PR page)
        prose = URL_RX.sub(' link ', re.sub(r'\]\([^)\s]*\)', ']', sent)).replace('`', ' ')
        if F_RULE.search(prose) and re.search(r"\b(?:never|unless|until|only|refus\w*|run|check)\b", prose, I): continue
        forms = list(dict.fromkeys(re.sub(r'\s+', ' ', f).upper() for f in FORM_FIND.findall(prose)))
        items = ITEM_FIND.findall(prose)
        if items and not forms: forms = ['8-K']
        edgar = bool(re.search(r"\bEDGAR\b|\bSEC filings?\b", prose, I))
        if not forms and not edgar: continue
        if F_UNSURE.search(prose) and (forms or re.search(FILE_VERB, prose, I) or edgar): kind = 'FAILED'
        elif not forms: continue
        elif F_NEG.search(prose) and re.search(FILE_VERB + r"|\bthere (?:was|is|were) no\b|\bno\s+(?:new\s+|separate\s+|such\s+|later\s+)?" + FORM_RX, prose, I): kind = 'NO'
        elif F_POS.search(prose) and not F_FUTURE.search(prose):
            if F_ARCHIVE.search(sent): continue
            kind = 'YES'
        else: continue
        hits.append((sent, kind, forms or ['?'], items))
    if not hits: return []
    try: R, form_ok = _filing_rows()
    except RuntimeError as e: return [f'"{s.strip()[:100]}": cannot read the answers ({e})' for s, *_ in hits]
    when = dt.datetime.now(dt.timezone.utc)
    out = []
    for sent, kind, forms, items in hits:
        short, up = sent.strip()[:110], sent
        named = [r for r in R if (r.get('sym') and re.search(rf"(?<![\w$]){re.escape(r['sym'])}(?!\w)", up))
                 or (r.get('name') and re.search(rf"\b{re.escape(r['name'].split()[0])}\b", up, I))]
        caps = {m for m in re.findall(r'(?<![\w$/.-])\$?([A-Z]{2,5})(?![\w/-])', URL_RX.sub(' ', sent))
                if m not in AI_STOP and m not in F_STOP}
        pool = named if (named or caps) else R  # a company the log has no row for gets no answer from another company's rows
        def fits(r, f):
            if not (form_ok(r.get('form', ''), f) or form_ok(f, r.get('form', ''))) and f != '?': return False
            if items and r.get('item') not in items: return False
            age = (when - dt.datetime.fromisoformat(r['utc'].replace('Z', '+00:00'))).total_seconds() / 3600
            return age <= (24 * 30 if r.get('answer') == 'YES' else 24)
        need = forms if forms != ['?'] else ['?']
        cmd = ('python3 /mnt/project-files/valuation/edgar_filings.py check SYM --form "' + (forms[0] if forms[0] != '?' else '8-K')
               + '"' + (f' --item {items[0]}' if items else '') + ' --since YYYY-MM-DD')
        rel = [r for r in pool if any(fits(r, f) for f in need)]
        if not rel:
            out.append(f'"{short}": no edgar_filings.py answer logged for {", ".join(forms)}{" Item " + ", ".join(items) if items else ""}'
                       f'{" for " + ", ".join(sorted({r["sym"] for r in named})) if named else ""}; run {cmd} and state its answer')
            continue
        newest = max(rel, key=lambda r: r['utc'])
        if kind == 'FAILED' and newest.get('answer') != 'FAILED':
            out.append(f'"{short}": edgar_filings.py answered {newest["answer"]} for {newest["sym"]} {newest["form"]}'
                       f'{" Item " + newest["item"] if newest.get("item") else ""} at {newest["utc"]}; say that answer, never "could not confirm"')
        elif kind == 'NO' and newest.get('answer') != 'NO':
            out.append(f'"{short}": the newest edgar_filings.py answer for {newest["sym"]} {newest["form"]} is {newest["answer"]}, not NO')
        elif kind == 'YES' and newest.get('answer') != 'YES':
            out.append(f'"{short}": the newest edgar_filings.py answer for {newest["sym"]} {newest["form"]} is {newest["answer"]}, not YES')
    return out


AI_STOP = {'AI', 'ET', 'EPS', 'PR', 'PRS', 'OK', 'UTC', 'GMT', 'GAAP', 'FCF', 'EV', 'EBIT', 'ETF', 'ETFS', 'SPY', 'IPO', 'CEO', 'CFO',
           'USD', 'YOY', 'QOQ', 'TTM', 'NTM', 'LLM', 'LLMS', 'GPU', 'GPUS', 'US', 'USA', 'SEC', 'XBRL', 'RULES', 'RULE', 'FY', 'QTD',
           'YTD', 'ATM', 'IV', 'PE', 'DCF', 'NAV', 'ROE', 'ROIC', 'SBC', 'MW', 'GW', 'TB', 'HBM', 'DRAM', 'NAND', 'ASIC', 'ASICS',
           'CPU', 'CPUS', 'TPU', 'OEM', 'OEMS', 'ID', 'NO', 'NOT', 'AND', 'OR', 'THE', 'IT', 'IS', 'TO', 'IN', 'ON', 'AT', 'OF', 'BY',
           'WE', 'I', 'A', 'AN', 'IF', 'SO', 'BE', 'DO', 'MY', 'OUR', 'ANY', 'NEW', 'BUY', 'SELL', 'ADD', 'TRIM', 'HOLD', 'REFUSED',
           'FAIL', 'PASS', 'TBD', 'NA', 'FAQ', 'API', 'URL', 'PDF', 'CSV', 'JSON', 'MD', 'RT', 'PT', 'TP', 'SL', 'Q', 'K', 'M', 'B'}
# units and size or time abbreviations (12-17 replay: "6.5 KB" read as a ticker); a capitalised token right after a number is
# also a unit wherever it appears
UNITS = {'KB', 'MB', 'GB', 'PB', 'EB', 'KIB', 'MIB', 'GIB', 'TIB', 'KBPS', 'MBPS', 'GBPS', 'MS', 'KHZ', 'MHZ', 'GHZ', 'KW', 'KWH',
         'MWH', 'GWH', 'TWH', 'AM', 'PM', 'EST', 'EDT', 'KM', 'KG', 'LB', 'LBS', 'BPS'}
AI_TICKER = re.compile(r'(?<![\w$/.-])\$?([A-Z]{1,5})(?![\w/-])')
AI_SUGGEST = re.compile(
    r"\b(?:ideas?|pitch(?:es|ed|ing)?|picks?|candidates?|consider(?:s|ed|ing)?|suggest(?:s|ed|ing|ion)?|recommend(?:s|ed|ing)?|"
    r"propos(?:e|es|ed|ing)|worth (?:a )?(?:look|watching|researching|adding|owning|buying|a position)|look(?:s|ing)? (?:at|into)|"
    r"dig(?:ging)? into|research(?:ing)? (?:it|them|this|that|next)|screen(?:ed|ing)? (?:in|for)|watch ?list|"
    r"add(?:s|ed|ing)? [^.\n]{0,30}?\bto (?:the |our )?(?:watch ?list|coverage|universe|bench|book|portfolio)|"
    r"swap(?:ping|ped)?[- ]?ins?(?:to)?\b|swap(?:ping)? [^.\n]{0,20}?\b(?:for|into)|initiat(?:e|ing) (?:coverage|a position)|"
    r"start(?:ing)? (?:coverage|a position)|new (?:names?|positions?|ideas?|picks?)|buy(?:s|ing)?|own(?:ing)?|"
    r"(?:open|take|build)(?:ing)? a position|exposure to|plays?|beneficiar(?:y|ies)|bets? on|go(?:ing)? long|"
    r"(?:we|you) (?:could|might|should) (?:add|buy|own|look)|attractive (?:entry|setup)|on (?:my|our) radar)\b", I)
AI_STRONG = re.compile(r"\b(?:ideas?|pitch\w*|picks?|candidates?|watch ?list|swap\w*|new (?:names?|positions?|ideas?)|buy\w*|"
                       r"coverage|suggest\w*|recommend\w*|consider\w*|worth)\b", I)
AI_PEER = re.compile(r"\b(?:peers?|peer set|comps?|comparables?|read[- ]?throughs?|suppliers?|customers?|competitors?|rivals?|"
                     r"versus|vs\.?)\b", I)
AI_NEG = re.compile(r"\bREFUSED\b|\bout of bounds\b|\bRULES?\s*1\b(?![\d.])|\bai-name\b|"
                    r"\b(?:no|never|not|nor|without|zero)\s+(?:new\s+|more\s+|any\s+|further\s+)*AI\b", I)
AI_THEME = re.compile(r"\b(?:new|another|more|other|additional|next|fresh|an?)\s+(?:AI|A\.I\.|artificial[- ]intelligence|"
                      r"gen(?:erative)?[- ]AI|data[- ]cent(?:er|re)|GPU|hyperscaler|accelerator|LLM|inference|AI[- ]infra\w*)"
                      r"(?:[- ]\w+){0,2}?[- ](?:names?|plays?|picks?|ideas?|stocks?|beneficiar(?:y|ies)|winners?|exposure|semis?|"
                      r"compan(?:y|ies)|candidates?|bets?|trades?|tickers?)\b"
                      r"|\b(?:AI|data[- ]cent(?:er|re)|GPU|hyperscaler)[- ](?:plays?|beneficiar(?:y|ies)|winners?|bets?)\b", I)
AI_PITCH = re.compile(r"\b(?:ideas?|pitch\w*|candidates?|consider\w*|suggest\w*|recommend\w*|propos\w*|worth|look(?:s|ing)? (?:at|into)|"
                      r"screen\w* (?:in|for)|watch ?list|add\w* [^.\n]{0,30}?\bto (?:the |our )?(?:watch ?list|coverage|universe|bench)|"
                      r"initiat\w*|start\w* coverage|(?:we|you) (?:could|might|should)|research\w* (?:a|an|one|another|more))\b", I)
AI_FIXTURE = os.environ.get('WORDING_AI_FIXTURE', '')  # tests: {"ai": {SYM: reason}, "covered": [SYM, ...]}


def _cache_json(name, ttl, build):
    p = os.path.join(os.environ.get('TMPDIR', '/tmp'), name); now = __import__('time').time()
    try:
        c = json.load(open(p))
        if c.get('t', 0) > now - ttl: return c['v']
    except (OSError, ValueError): pass
    v = build()
    try: json.dump(dict(t=now, v=v), open(p, 'w'))
    except OSError: pass
    return v


def ai_covered():
    """Held names (book.load(), RULES 32) plus the coverage list (name folders in the newest runs/<date>): talking about
    these is not a new-name suggestion."""
    if AI_FIXTURE: return set(json.load(open(AI_FIXTURE)).get('covered') or [])
    def build():
        out = set()
        try:
            runs = sorted(d for d in os.listdir(os.path.join(VAL, 'runs')) if d[:2] == '20')
            out |= {s for s in os.listdir(os.path.join(VAL, 'runs', runs[-1])) if re.fullmatch(r'[A-Z]{1,5}', s)}
        except OSError: pass
        try:
            sys.path.insert(0, VAL); import book
            out |= {str(p['symbol']).upper() for p in book.load()['positions'] if p.get('shares')}
        except BaseException: pass
        return sorted(out)
    return set(_cache_json('wording_ai_covered.json', 600, build))


def ai_reasons(syms):
    """{SYM: reason} for the AI names among syms, by ai_cap.py's definition (named list, watchlist semis, AI/data-center
    revenue, riskcal semis_ai loading, AI-basket correlation) -- the same call ideas/pregate.py out_of_bounds makes."""
    if not syms: return {}
    if AI_FIXTURE: return {s: r for s, r in (json.load(open(AI_FIXTURE)).get('ai') or {}).items() if s in syms}
    cp = os.path.join(os.environ.get('TMPDIR', '/tmp'), 'wording_ai_names.json'); now = __import__('time').time()
    try: cache = {k: v for k, v in json.load(open(cp)).items() if v.get('t', 0) > now - 86400}
    except (OSError, ValueError): cache = {}
    need = [s for s in syms if s not in cache]
    if need:
        sys.path.insert(0, VAL); import ai_cap
        c = ai_cap.load()
        try:
            import riskcal
            D = sorted(d for d in os.listdir(os.path.join(VAL, 'runs')) if d[:2] == '20')[-1]
            RM = riskcal.load(D, need + list(c.get('corr_basket') or []))
        except Exception: RM = None
        for s in need:
            try: r = ai_cap.why_ai(s, RM, c)
            except Exception: r = ai_cap.why_ai(s, None, c)
            cache[s] = dict(t=now, r=r)
        try: json.dump(cache, open(cp, 'w'))
        except OSError: pass
    return {s: cache[s]['r'] for s in syms if cache.get(s, {}).get('r')}


def ai_suggestions(raw):
    """RULES 1: no new AI names (ai_cap.py's definition) -- no AI idea, pick or research suggestion. A sentence is refused when
    it pairs suggestion wording (idea, pick, candidate, consider, worth a look, watchlist, swap-in, buy ...) with an AI-by-
    definition ticker that is neither held nor on coverage, or pitches an unnamed new AI / data-center name. Not refused:
    held and covered names, peer / read-through / supplier / customer mentions without pitch wording, and sentences that
    state the ban itself (REFUSED, out of bounds, RULES 1, "no new AI names")."""
    t = re.sub(r'```.*?```', ' ', _norm(raw), flags=re.S)
    t = re.sub(r'\]\([^)\s]*\)', ']', t); t = re.sub(r'https?://\S+|/mnt/\S+', ' ', t).replace('`', ' ')
    sents = [s for s in re.split(r'(?<=[.!?;])\s+|\n', t) if s.strip()]
    out, todo = [], []
    for sent in sents:
        if AI_NEG.search(sent): continue
        if AI_THEME.search(sent) and AI_PITCH.search(sent): out.append(sent.strip()[:120]); continue
        if not AI_SUGGEST.search(sent): continue
        if AI_PEER.search(sent) and not AI_STRONG.search(AI_PEER.sub(' ', sent)): continue
        toks = [m.group(1) for m in AI_TICKER.finditer(sent) if m.group(1) not in AI_STOP and m.group(1) not in UNITS
                and not re.search(r'\d[\d.,]*\s*$', sent[:m.start()])]   # "6.5 KB", "3:02 AM": a unit after a number, not a ticker
        if toks: todo.append((sent, toks))
    if todo:
        cov = ai_covered()
        cand = sorted({s for _, ts in todo for s in ts if s not in cov})[:20]
        why = ai_reasons(cand)
        for sent, ts in todo:
            hit = [f'{s} ({why[s]})' for s in dict.fromkeys(ts) if s in why]
            if hit: out.append(', '.join(hit) + ' in "' + sent.strip()[:100] + '"')
    return out


def upside_unlabelled(t):
    out = []
    for sent in re.split(r'(?<=[.!?;])\s+|\n', t):
        for m in UPSIDE.finditer(sent):
            if not ANCHOR.search(sent): out.append(m.group(0).strip())
    return out


def _get(url):
    import urllib.request
    with urllib.request.urlopen(url, timeout=10) as r: return json.loads(r.read().decode())


def table_shares():
    """{SYM: set(shares)} quotable today: next-share rungs, the live patch, the page's swap test and logged fills. None = unreadable."""
    cache = os.path.join(os.environ.get('TMPDIR', '/tmp'), 'wording_trade_table.json')
    try:
        c = json.load(open(cache))
        if c.get('t', 0) > __import__('time').time() - 120: return {k: set(v) for k, v in c['q'].items()}
    except (OSError, ValueError): pass
    q = {}
    add = lambda s, n: q.setdefault(str(s).upper(), set()).add(int(round(float(n)))) if isinstance(n, (int, float)) and n else None
    try:
        sb = _get(LIVE_OUT + 'sizing_breakdown.json')
        for s, v in (sb.get('names') or {}).items():
            for k in ('add', 'trim'):
                for r in v.get(k) or []: add(s, r.get('shares'))
        pt = _get(LIVE_OUT + 'patch.json')
    except Exception: return None
    def walk(x, path):
        if isinstance(x, dict):
            for k, v in x.items(): walk(v, path + [k])
        elif isinstance(x, list):
            if len(x) == 2 and isinstance(x[0], list) and all(isinstance(p, (str, int)) for p in x[0]): walk(x[1], path + list(x[0]))
            else:
                for v in x: walk(v, path)
        elif (isinstance(x, (int, float)) and str(path[-1] if path else '') in ('shares', 'buy_shares', 'sell_shares', 'swap_shares')
              and any(str(p) in ('marginal', 'swap', 'live_swaps', 'due', 'tranches', 'fills', 'add', 'trim') for p in path)):
            for p in path:
                if isinstance(p, str) and re.fullmatch(r'@?[A-Z]{1,5}', p): add(p.lstrip('@'), x)
    walk(pt, [])
    try:
        runs = sorted(d for d in os.listdir(os.path.join(VAL, 'runs')) if d[:2] == '20')
        st = json.load(open(os.path.join(VAL, 'runs', runs[-1], 'swap_test.json'))).get('swap') or {}
        for side in ('buy', 'sell'):
            if st.get(side): add(st[side], st.get(side + '_shares') or st.get('shares_' + side) or st.get('shares'))
    except Exception: pass
    try:  # logged fills, read through book_sync (RULES 32: no reader of trades.json goes around it)
        sys.path.insert(0, VAL); import book_sync
        for t in book_sync.trades(): add(t.get('symbol'), t.get('shares'))
    except BaseException: pass
    try: json.dump(dict(t=__import__('time').time(), q={k: sorted(v) for k, v in q.items()}), open(cache, 'w'))
    except OSError: pass
    return q


def trade_problems(t, table=None):
    hits = [(int(n), s) for n, s in TRADE.findall(t)]
    if not hits: return []
    q = table_shares() if table is None else table
    if q is None:
        return ['trade-quote: cannot read the page\'s next-share table (live-out sizing_breakdown.json / patch.json); quote no '
                'trade until it loads (RULES 24)']
    bad = [f'{n} {s}' for n, s in hits if n not in q.get(s, set())]
    return [f"trade-quote: {', '.join(bad)} is not on the page's next-share table or due list (it shows "
            + '; '.join(f"{s}: {sorted(q.get(s, set())) or 'nothing'}" for s in sorted({s for _, s in hits})) +
            '); quote the page only (RULES 24)'] if bad else []


def clean(t):
    t = _norm(t)
    t = re.sub(r'```.*?```', ' ', t, flags=re.S)
    t = re.sub(r'`[^`\n]*`', ' ', t)
    t = re.sub(r'\]\([^)\s]*\)', ']', t)
    t = re.sub(r'https?://\S+|/mnt/\S+|\b[\w.-]+\.(?:py|json|md|csv|html|jsonl|xlsx)\b', ' ', t)
    t = re.sub(r'\b\w*_\w*\b', ' ', t)  # identifiers such as fair_value, STD_MODEL_MEAN_CENTRE
    return t


def strings(x, key=None):
    if key in SKIP_KEYS: return
    if isinstance(x, str): yield x
    elif isinstance(x, dict):
        for k, v in x.items(): yield from strings(v, k)
    elif isinstance(x, list):
        for v in x: yield from strings(v, key)


# A sentence that points to a decision card already posted ("Card 1 still needs your answer", "it's on the card") is the
# card's context, not a new ask outside a card (12-17 replay)
CARD_REF = re.compile(r"\bcards?\s*#?\d+\b|\b(?:on|in|via)\s+(?:the|a|that|this|its|my|your)\s+(?:decision\s+)?cards?\b"
                      r"|\bthe\s+(?:decision\s+)?card\b", I)


def _no_card_refs(t):
    return '\n'.join(' ' if CARD_REF.search(x) else x for x in re.split(r'(?<=[.!?])\s+|\n', t))


# 12-18: a short quoted phrase that names a rule or a phrase ("no close enough", the word "immaterial") is a mention, not a
# claim. A quote counts as a mention when it starts with no/never/not/don't, or a naming word comes just before it (rule,
# note, title, phrase, word, wording, called, named, says, said, Kilian). Scare quotes around a claim ('the gap is "close
# enough"') are still read.
QUOTED_MENTION = re.compile(
    r'(?:\b(?:rules?|notes?|titled?|titles|phrases?|words?|wording|called|named|labell?ed|says|said|wrote|Kilian(?:\'s)?|'
    r'standing\s+rule|the\s+rule)\s*(?:\(|:|,)?\s*)"[^"\n]{1,80}"'
    r'|"(?:no|never|not|don\'t|do\s+not)\b[^"\n]{1,80}"'
    # 12-18 replay: an example of what a check does, "like "X"" or ""X" is still refused", is a mention too
    r'|\b(?:like|such\s+as|e\.g\.,?|for\s+example,?|for\s+instance,?|example:?)\s+"[^"\n]{1,80}"'
    r'|"[^"\n]{1,80}"(?=(?:\s+in\s+quotes)?\s+(?:(?:is|are|gets?|would\s+be|was)\s+(?:still\s+|now\s+|also\s+)?'
    r'(?:refused|caught|flagged|blocked|rejected|allowed|passed|let\s+through)|(?:still\s+|now\s+)?(?:fails|passes)\b))'
    # 12-18: the same in single quotes, and a rule named without quotes ("the no close enough rule", "no-close-enough note")
    r'|(?:\b(?:rules?|notes?|titled?|titles|phrases?|words?|wording|called|named|labell?ed|says|said|wrote|Kilian(?:\'s)?|'
    r'standing\s+rule|the\s+rule)\s*(?:\(|:|,)?\s*|(?<![\w\'])(?=\'(?:no|never|not)\b))\'[^\'\n]{1,80}\'(?!\w)'
    r'|\b(?:no|never)(?:[- ]+[a-z]+){1,4}[- ]+(?:rule|note|principle)s?\b'
    # 12-18: a list of rule names after a naming word, in parentheses or after a colon: "rule notes (stop means stop, no
    # close enough, say what binds)". A list needs 2+ comma items of up to 5 words each (or, in parentheses, one name
    # starting with no, never or not), so "Rule: the gap is close enough." stays a claim.
    r'|\b(?:rules?|rule\s+notes?|notes?|titles|principles)\s*\((?:[\w\'-]+(?:\s+[\w\'-]+){0,4}'
    r'(?:\s*,\s*(?:and\s+|or\s+)?[\w\'-]+(?:\s+[\w\'-]+){0,4})+|(?:no|never|not)\b[^()\n]{1,60})\)'
    r'|\b(?:rules?|rule\s+notes?|notes?|titles|principles)\s*:\s*[\w\'-]+(?:\s+[\w\'-]+){0,4}'
    r'(?:\s*,\s*(?:and\s+|or\s+)?[\w\'-]+(?:\s+[\w\'-]+){0,4})+(?=\s*(?:[.;)\n]|\Z))', I)


def problems(text, tool='', table=None, path=None):
    t = clean(text or '')
    P, seen = [], set()
    tm = QUOTED_MENTION.sub(' ', t)
    for rule, rx, fix in RULES:
        if rule in NOT_ON and NOT_ON[rule].match(tool or ''): continue
        tt = _no_card_refs(tm) if rule == 'obvious-question' else tm
        if rule in BINDING:
            used, named = set(), set()
            for m in rx.finditer(tt):
                (named if mentioned(tt, m, rule) else used).add(m.group(0).strip())
            if used and (rule, fix) not in seen:
                seen.add((rule, fix)); P.append(f'{rule}: found {", ".join(chr(34) + h + chr(34) for h in sorted(used)[:5])}; {fix}')
            elif named and (rule + '-named', fix) not in seen:  # named, not used: the pre-send auditor judges it
                seen.add((rule + '-named', fix)); P.append(f'{rule}-named: found {", ".join(chr(34) + h + chr(34) for h in sorted(named)[:5])} '
                                                           f'where it seems named rather than used; {fix}')
            continue
        hits = sorted({m.group(0).strip() for m in rx.finditer(tt)})
        if hits and (rule, fix) not in seen:
            seen.add((rule, fix)); P.append(f'{rule}: found {", ".join(repr(h) for h in hits[:5])}; {fix}')
    pr = promises(text)
    if pr: P.append(f'no-promise: found {", ".join(repr(h) for h in pr[:3])}; no promise about future behavior unless code enforces '
                    'it: name the check in words and link its commit or give its PR number in the same sentence, or say nothing (Kilian 2026-11-30 '
                    '"I just said to stop saying stuff like this without enforcement")')
    fr = fixable_risks(text) if (not tool or PE_TOOLS.match(tool) or tool.startswith('mcp__Claude_Docs')) else []
    if fr: P.append(f'fix-known-false-blocks: found {", ".join(repr(h) for h in fr[:3])}; a weak spot you can see (a false block, or a gap a check '
                    'lets through, however you label it: risk, caveat, limitation, still needs, On my own) is a defect: fix it '
                    'before the check ships and report it fixed. List a risk only if it cannot be designed out, and say why in the same '
                    'sentence ("can\'t tell X from Y because ..."), after an independent reviewer tried and failed (untested-cant). (Kilian 2026-12-17 "don\'t let this happen then", "I don\'t want to even '
                    'ask you to do this type of work i just want it handled")')
    if not tool or PE_TOOLS.match(tool) or tool.startswith('mcp__Claude_Docs'):
        try:
            import cant_check
            cm = cant_check.message(text, path)
        except Exception: cm = None
        if cm: P.append('untested-cant: ' + cm)
    if not tool or MSG_TOOLS.match(tool) or tool.startswith('mcp__Claude_Docs'):
        uv = unsourced_values(text)
        if uv: P.append(f'value-source: found {", ".join(repr(h) for h in uv[:4])}; a stated value names what sets it in the same '
                        'sentence (the file or data it comes from, the filing, Kilian\'s card, or the RULES number) (Kilian 2026-11-30)')
    up = upside_unlabelled(t)
    if up: P.append(f'upside-label: found {", ".join(repr(h) for h in up[:5])}; label upside vs the last price explicitly '
                    '("+12% vs the last price"); a % beside a target change is only that change (Kilian 2026-11-30)')
    if MSG_TOOLS.match(tool or ''): P += trade_problems(t, table)
    dv = dismissed_views(text)
    if dv: P.append(f'own-view: found {", ".join(repr(h) for h in dv[:3])}; never dismiss or discount our own view because it is '
                    'not substantiated yet: unconfirmed is not wrong. Act on it in proportion to its evidence and say how much '
                    '(RULES 2, Kilian 2026-12-01)')
    # No "Kilian named that time" pass (removed 2026-12-17): nothing a session holds can prove he did, and a session could
    # forge anything it holds (Kilian "fix"). A time he set goes in a scheduled task, stated as a fact about that task.
    df = deferrals(text)
    if df: P.append(f'no-defer: found {", ".join(repr(h[:140]) for h in df[:3])}; approved work goes ahead now, never scheduled for later '
                    '(after the close, at the nightly, tonight, tomorrow, a clock time). Start it in this turn and say so. If '
                    'Kilian set the time himself, set up a scheduled task for it and state it as a fact about that task ("The '
                    'scheduled task starts the update on Sunday at 6 PM ET") (RULES 33, Kilian 2026-12-02 "work goes ahead immediately"; '
                    'RULES 62: no deferral passes as his ask, "a time he set goes in a scheduled task, stated as a fact '
                    'about it")')
    pk = parked(text)
    if pk: P.append(f'no-park: found {", ".join(repr(h[:140]) for h in pk[:3])}; work you found is done now, never logged for a next '
                    'update, a later pass or a follow-up, and never left as "not sized yet" or an open point (Kilian 2026-12-08 '
                    '"this falls under pushing work back for no reason never say this and do it now"). Do it in this turn and '
                    'report the result. If it is new work outside this thread\'s ask, hand it to the coordinator with '
                    'message_coordinator for a new thread and say that you did (RULES 33)')
    of = offers(text) if tool != 'mcp__hearthbot__request_decision' else []
    if of: P.append(f'no-offer: found {", ".join(repr(h) for h in of[:3])}; never offer a study, test or test plan "if you want it '
                    'run": start it in this turn and say so, or hand it to the coordinator with message_coordinator for a new '
                    'thread and say that you did (coordinator: start the thread). Kilian 2026-12-09 "this should have gone ahead '
                    'automatically" (RULES 33)')
    un = unopenable_claims(text, path)
    if un: P.append(f'unopenable: found {"; ".join(un[:3])}. Never say a page would not open unless every route was tried and '
                    'failed: python3 /mnt/project-files/valuation/source_ladder.py exhaust URL (direct, browser, canonical/node URL, '
                    'Wayback, archive.today), then log the fetch tool, a search for syndicated copies and the author\'s original or '
                    'companion post (RULES 40)')
    ab = absence_claims(text, path)
    if ab: P.append(f'absence: found {"; ".join(ab[:3])}. Never say we never had a target, model or forecast on a name, or that no '
                    'bid, deal value or price was reported, from a narrow search: python3 /mnt/project-files/valuation/absence_search.py '
                    'search SYM --name "Company" covers valuation/data, runs and git history; read every hit. For a deal or price, '
                    'also WebSearch the figure and the home-market press in its language and log each with absence_search.py press '
                    '(RULES 43; Kilian 2026-12-09 "flatly not correct like concerningly so")')
    fc = filing_claims(text)
    if fc: P.append(f'filing-claim: found {"; ".join(fc[:3])}. Whether a company filed an SEC form is answered only by '
                    'python3 /mnt/project-files/valuation/edgar_filings.py check SYM --form FORM [--item N.NN] --since DATE (SEC '
                    'filing index, full-text search, company feed, daily indexes, Wayback): state its YES or NO with the source, '
                    'or that every route failed (RULES 42)')
    pe = plain_english(text) if not tool or PE_TOOLS.match(tool) else []
    if pe: P.append(f'plain-english: found {", ".join(repr(h) for h in pe[:5])}; Kilian has no context for internal ids, hashes or raw '
                    'keys, file names or step codes: say what the thing is in plain English ("the check that re-reads changed rows against their sources '
                    'flagged the XPU share row", not "pick_check 61b5c35b92 on xpu_share"). Link a commit or PR instead of pasting '
                    'its hash (Kilian 2026-12-10 "everything must come to me in plain English"; RULES 52)')
    ai = ai_suggestions(text)
    if ai: P.append(f'ai-name: found {"; ".join(ai[:3])}; no new AI names by ai_cap.py\'s definition: no AI idea, pick or '
                    'research suggestion (RULES 1). Held and covered names and peer mentions are fine; drop the suggestion')
    return P


def _entries(path):
    try:
        for line in open(path, encoding='utf-8'):
            try: yield json.loads(line)
            except ValueError: continue
    except OSError: return


def allowed(path):
    """True when an allow-next ran (and succeeded) after the last call it let through: the last checked call that went
    through although this check finds a problem in it. 12-18: a status checklist or clean reply sent between the
    override and the refused message used up the override, so the message the override was for was refused again."""
    uses, results = [], {}
    for e in _entries(path):
        c = (e.get('message') or {}).get('content')
        for b in c if isinstance(c, list) else []:
            if b.get('type') == 'tool_use': uses.append(b)
            elif b.get('type') == 'tool_result': results[b.get('tool_use_id')] = b
    ok = lambda u: u.get('id') in results and not results[u['id']].get('is_error')
    def flagged(u):
        try: return bool(problems('\n'.join(strings(u.get('input') or {})), u.get('name') or '', path=path))
        except Exception: return True   # fail toward using the override up
    last = max((k for k, u in enumerate(uses) if TOOLS.match(u.get('name') or '') and ok(u) and flagged(u)), default=-1)
    return any(u.get('name') == 'Bash' and ALLOW_CMD.search((u.get('input') or {}).get('command', '')) and ok(u)
               for u in uses[last + 1:])


def _version():
    """The running copy's plugin version, so a refusal shows which code refused (12-18: a session was thought to run an old
    copy when the cause was elsewhere)."""
    try:
        import session_log
        return '.'.join(map(str, session_log.code_version(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))) or '?'
    except Exception: return '?'


def hook():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    if not TOOLS.match(ev.get('tool_name') or ''): return
    import session_log
    tp = session_log.transcript(ev)   # 12-18: cloud sessions keep no transcript on disk, so allow-next was never seen
    text = '\n'.join(strings(ev.get('tool_input') or {}))
    if CHAT.match(ev['tool_name']):   # his words on chat messages: "any numbers ... must still be checked for accuracy", nothing else
        P = trade_problems(clean(text))
        if P: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': '\n'.join(P)}}))
        return
    P = problems(text, ev['tool_name'], path=tp)
    if not P or allowed(tp): return
    B, F = split(P)
    if B:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason':
            BINDING_MARK + ' REFUSED (Kilian 2026-12-21 "why are you allowed to ignore the notes"; thread-guard ' + _version() +
            '):\n- ' + '\n- '.join(B) + '\nReplace the word as each line says and send again. To name a word rather than use it, '
            'put it in double quotes.' + ('\nAlso found (fix any that apply; an audit judges them where there is one):\n- ' + '\n- '.join(F) if F else '') +
            '\nOnly to quote Kilian or an outside title verbatim: python3 ' + session_log.stable('wording_check.py') +
            ' allow-next --why "<reason>"'}}))
        return
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                             'permissionDecisionReason':
        'REFUSED (Kilian\'s wording rules, moved from project memory into code 11-16; thread-guard ' + _version() + '):\n- ' + '\n- '.join(P) +
        '\nA card, or a post that is no answer to him, is held until the pre-send auditor passes it (Kilian 2026-12-21 "but you\'ll ignore '
        'these!!"): fix any that apply before the audit. An answer is not held for them: keep to them yourself, and never send it a second time.' +
        '\nTo use such words anyway: Only to quote Kilian or an outside title verbatim (or, for obvious-question, when both '
        'answers are genuinely likely: name them in --why): python3 ' + session_log.stable('wording_check.py') + ' allow-next --why "<reason>"'}}))


def main(a):
    if not a: return hook()
    if a[0] == 'allow-next':
        why = a[a.index('--why') + 1] if '--why' in a and a.index('--why') + 1 < len(a) else ''
        if len(why.strip()) < 20: sys.exit('REFUSED: --why must say what is quoted verbatim and why (20+ chars).')
        row = dict(utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), rule='wording', why=why,
                   session=os.environ.get('CLAUDE_CODE_REMOTE_SESSION_ID', ''))
        try:
            import override_log; override_log.append(LOG, row)
        except OSError as e: sys.exit(f'REFUSED: could not log the override to {LOG} ({e}).')
        return print('Logged. The next checked message, card or doc edit goes through without the wording check.')
    if a[0] == 'draft' and len(a) > 1:
        P = problems(open(a[1], encoding='utf-8').read())
        print('OK' if not P else 'PROBLEMS:\n- ' + '\n- '.join(P)); sys.exit(1 if P else 0)
    sys.exit(__doc__)


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import session_log   # 12-18: a glob matching two synced copies passes the other copy's path first
    main(session_log.cli_args(sys.argv[1:], 'wording_check.py'))
