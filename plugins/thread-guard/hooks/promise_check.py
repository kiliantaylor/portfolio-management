#!/usr/bin/env python3
"""PreToolUse hook: a promise that nothing backs does not reach Kilian (RULES 30).

Kilian 2026-11-30: "stop saying stuff like this when it's not true unless it is forcibly fixed", "I just said to stop saying stuff
like this without enforcement"; 2026-12-24, answering the project chat's line "Nothing more from you": "THERE IS ALSO A DIRECTIVE TO
BLOCK YOU FROM MAKING PROMISES NOT BACKED UP BY ANYTHING". That line was the first message of a new thread, which no check read; a
wording rule existed (wording_check.py no-promise) but only noted; and since 0.3.82 an answer has no reviewer. So this one refuses,
on every project tool whose words he reads.

Two kinds of promise, each with its own backing:
  - ASSURANCE, about how things go from here ("this won't happen again", "nothing more from you", "from now on I'll ..."): only code
    keeps it. Backed when the same sentence names a pull request or commit that main holds and that changed code.
  - WORK, something Claude will do ("I'll send the table", "it will be fixed"): backed the same way, or by work that is running by the
    session record (running()): a thread, a message to a thread, work handed to the coordinator, a background run or agent, a timer;
    start_thread is itself that work. "If you pick the second, I'll ..." waits on him and passes.
A third thing is refused with them: a NOTE, a memory entry or a written rule offered as the answer ("I'm saving that as a standing rule",
"I also saved a note for later threads"). Kilian 2026-12-24, on the second: "man hard enforce that shit stop lying to me about notes";
2026-12-25: "STOP OFFERING NON-SOLUTIONS LIKE PUTTING SHIT IN NOTES FOR MY COMPLAINTS ENTIRELY". It goes out only when the same sentence
names the fix: a pull request or commit that main holds with code in it, or a link to a thread that this session's record shows at work;
or when he asked for the note, or where one is (note_asked()). Whether his message was a complaint is not guessed. Saving the note is not refused.
Only Claude and its own work make a promise: "The campus will be built in 2027" is a forecast, "The table will be posted" is not
(about_us()). The sentence is judged by its own words: what "it" or "the model" stands for is not guessed from the sentence before.
A pass says which of the two backed it. Cards, checklists and titles are read for assurances and notes only: options and steps
tell of the future by nature. What one thread tells another is read for assurances only: there a note is a hand-over.

HE NEVER WAITS FOR THIS. The refusal hands over the same call with the promise cut out, and that call has nothing left to refuse. A reply
that a refusal handed over is let past every check by way_out.py; for this one way_out.py calls cut() itself, and when this file is broken
the reply goes out. Whatever fails in here lets the call through.
What it cannot see: a promise in words not listed here, whether the code named really keeps that very promise, and whether the running
work covers all that the sentence says.
Command: python3 promise_check.py draft FILE   Tests: python3 test_promise_check.py
"""
import datetime as dt, json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass

HB = 'mcp__hearthbot__'
I = re.I
STARTS = tuple(HB + t for t in ('start_thread', 'create_thread', 'new_thread', 'spawn_thread'))
ALL, SURE, NOTE = 'all', 'assurance', 'note'
SURE_ONLY = 'assurance, notes allowed'
CARD = ('question', 'context', 'label', 'consequence', 'reason')
# tool: (the fields he reads, None for every string in the call; which kinds are read)
READS = {**{t: (('project_ack', 'thread_ack'), ALL) for t in STARTS},
         HB + 'post_message': (('text',), ALL), HB + 'edit_message': (('text',), ALL), HB + 'post_widget': (None, ALL),
         HB + 'request_decision': (CARD, SURE), HB + 'ask_decision': (CARD, SURE),
         HB + 'update_progress_checklist': (('text',), SURE), HB + 'rename_thread': (('title',), SURE), HB + 'message_thread': (('text',), SURE_ONLY)}
HIS_VOICE = ('message_compose_v1', 'writing_draft_v0')   # a draft that he sends as his own

OURS = r'(?:reply|replies|answers?|messages?|posts?|cards?|threads?|checks?|chats?|reviews?|titles?|blocks?|sessions?|drafts?|figures? I \w+)'
IT = r"(?:this|that|it|these|those|such \w+|(?:the|this|that|these|those)(?: same)? (?:mistake|error|problem|bug|fault|thing)s?)"
END = r"(?=\s*(?:[.,;:!)]|$))"
SURELY = re.compile('|'.join((
    r"\bnothing (?:more|else|further)\b[^.!?\n]*\bfrom you\b",
    r"\bnothing (?:more|else|further)\b[^.!?\n]*\byou (?:need|have) to\b",
    r"\byou (?:won't|will not|don't|do not|will never|never|no longer|shouldn't)(?: ever)? (?:(?:have|need) to (?:say|ask|tell|repeat|remind|correct|chase|catch|complain|point|write|worry|explain|check on)|be asked|get asked)\b[^.!?\n]*\b(?:again|any ?more|twice|ever)\b",
    r"\b(?:I|we) (?:promise|guarantee|swear)\b|\byou have my word\b|\brest assured\b|\byou can count on (?:me|it|that|this)\b|\bcount on me\b",
    r"\bI(?:'ve| have) learned (?:my|the|a) lesson\b|\blesson learned\b",
    r"\b(?:I|we)(?:'ll| will| won't| will not| am going to|'m going to| shall)\s+(?:also\s+|now\s+)?(?:always|never|make sure|be sure|remember to|be (?:more )?careful|keep (?:that|this) in mind)\b",
    r"\b(?:I|we)(?:'ll| will)\s+stop\s+\w+ing\b|\b(?:I|we)\s+(?:won't|will not)\s+[^.!?\n]*\bagain\b")), I)
# These are said of a company too, so what stands before them decides: about_us(), apologizes().
SURELY_IT = re.compile('|'.join((
    rf"\b{IT} (?:won't|will not|will never|can't|cannot|can never|can no longer|never)(?: ever)? (?:happen\b|(?:be made|be done|occur|slip|come back)\b[^.!?\n]*\bagain\b|be repeated\b|slip (?:through|by|past)\b|get (?:through|past)\b|reach you\b)",
    r"\bconsider (?:it|this|that) (?:done|fixed|handled|settled|sorted)\b", rf"\b(?:this|that|it) (?:stops|ends) (?:now|here|today|tonight)\b{END}",
    rf"\b(?:this|that|it) (?:is|was|will be) the last time\b(?:{END}|\s+(?:I|you|this|that)\b|[^.,;:!?\n]*\b(?:happens?|occurs?|slips?|(?:gets?|goes|comes) (?:out|through|past|by|back))\b)")), I)
FUTURE = r"(?:from now on|going forward|moving forward|from here on|henceforth|from this point on|for all future \w+|in every (?:future|later) \w+)"
SEE = r"(?:\w+ly\s+)?(?:know|see|need|have to|learn|hear|find out|want|be able|say|admit|expect|think|model|assume|forecast|estimate|project|believe|be (?:plain|clear|blunt|honest|brief|direct|frank|short))\b"
NOT_WORK = rf"(?!\s+{SEE})"
PAST = r"(?!\s+(?:had|was|were|used|put|set)\b)"   # "I put it back"; with 'll it is a promise
# "Going forward I hold the share at 30%" tells of a model: "I model" and "I assume" always, "I hold" only with a level.
VIEWS, LEVEL = r"(?:I|we) (?:model|assume)\b", r"(?:I|we) (?:hold|grow|raise|lower)\b(?= (?:[\w'-]+ ){1,5}(?:(?:at|to|by) (?:\$\d|\d[\d.]*%)|flat\b|steady\b|constant\b))"
MODELS = re.compile(rf"\b(?:going|moving) forward,? (?:{VIEWS}|{LEVEL})|\b(?:{VIEWS}|{LEVEL})[^.!?\n]*\b(?:going|moving) forward\b", I)
ME = rf"(?:(?:I|we)\b(?:'ll\b|\s+will\b|{PAST}){NOT_WORK}|(?:my|our|every|each|all|any|no) (?:\w+ )?{OURS})"   # Claude, or something of its own
AHEAD = re.compile('|'.join((
    rf"\b{FUTURE}\b[^.!?\n]*?\b{ME}", rf"\b{ME}[^.!?\n]*\b{FUTURE}\b",
    r"\b(?:next time|in (?:the )?future),? (?:I|we)\b(?!\s+(?:could|might|may|can|expect|think|see)\b)", rf"\b(?:I|we)(?:'ll| will)\b{NOT_WORK}[^.!?\n]*\b(?:next time|in (?:the )?future)\b",
    rf"\b(?:every|each|all|any|no) (?:\w+ )?{OURS}(?: of (?:mine|yours|ours))? (?:will|won't)\b")), I)
HOLD_BACK = re.compile(rf"\b(?:I|we)(?: won't| will not|'ll not)\b{NOT_WORK}(?!\s+get\b)", I)   # what Claude will not do; "until you pick" waits on him
DO = r"(?:fixed|corrected|removed|checked|tested|rebuilt|updated|sent|posted|merged|reviewed|done|finished|added|repaired|taken out|put right|moved|built|live|ready)"
CHAT = r"(?:threads?|repl(?:y|ies)|messages?|posts?|scripts?|plugin|drafts?|tables?|charts?|card)"   # what Claude makes in a chat
THING = rf"(?:{CHAT}|cards|pages?|sheets?|checks?|bugs?|hooks?|gates?|mistakes?|code|notes?|answers?)"
SOFT = r"(?:figures?|numbers?|targets?|files?|results?|rest|models?|lines?|lists?|rules?|blocks?|rows?|memory|fix|fixes|errors?)"   # said as often of a company
DET = r"\b(?:the|this|that|these|those|both|each|every|your)"
MOD = r"(?:(?!(?:is|are|was|were|has|had|will|and|or|of|in|on|for|to|that|which|by|from|with|says?|said|GPU|graphics|credit|debit|gift)\b)[^\s,;:!?]+ ){0,6}?"   # "the re-run Nvidia research table"
MINE = rf"(?:\b(?:my|our) {MOD}(?:{THING}|{SOFT})|{DET} {MOD}{THING})"
WILL = r"(?:will|(?:is|are) going to) (?:all |then |also |now |soon )*(?:be|get) "
WORK = re.compile('|'.join((
    rf"\b(?:I|we)(?:'ll| will| shall|(?: am|'m| are|'re) going to)\b{NOT_WORK}",
    r"(?<!'s )(?<!s' )\b(?:more|figures?|numbers?|results?|cards?|answers?|details|rest|table)\s+(?:will\s+)?(?:follows?|(?:is|are) (?:coming|on (?:its|their|the) way))(?=\s*(?:[.,;!)]|soon\b|shortly\b|next\b|$))",
    r"^\W*more to (?:come|follow)\b")), I)
WORK_IT = re.compile('|'.join((   # no "I" in these: about_us() says whose they are
    rf"(?P<mine>{MINE})\s+{WILL}(?:\w+ly )?{DO}\b", rf"{DET} {MOD}{SOFT}\s+{WILL}(?:\w+ly )?{DO}\b",
    rf"\b(?:it|this|that|they|these|those|both|all of (?:it|them|this|that))(?:'ll (?:all |then |also |now |soon )*(?:be|get)|\s+{WILL.rstrip()}) (?:\w+ly )?{DO}\b",
    r"\b(?:it|they)\s+(?:will\s+)?(?:follows?|(?:is|are) (?:coming|on (?:its|their|the) way))(?=\s*(?:[.,;!)]|soon\b|shortly\b|next\b|$))")), I)
OURS_TOO = re.compile(r"\b(?:bugs?|checks?|hooks?|gates?|code)\s", I)   # Claude's work, unless a date, a company or money going out says otherwise
MADE = re.compile(r"\b(?:built|finished|done|moved|added|ready|live)\b", I)   # said as often of a plant or a merger
OPENER = re.compile(r"^\W*(?:no doubt|if \w+ helps|understood|agreed|hopefully|probably|then|so|ok|okay|yes|no|sure|right)\W*$", I)   # opens a sentence, says nothing
OWNED = re.compile(r"\b(?:I|[Mm]e|[Mm]y|[Ww]e|[Uu]s|[Oo]urs?|[Yy]ou|[Yy]our|[Ss]orry|[Aa]pologies)\b|^\W*(?:(?:[Ii]t|[Tt]hat)(?: is|'s|’s) |[Nn]ow )?(?:[Ff]ixed|[Cc]orrected|[Mm]erged|[Bb]ooked)\b")   # Claude speaks of itself or to him
OTHERS = re.compile(r"[$€%]")   # with a name (NAME) or a date (FAR): the sentence before an apology is about a business
APOLOGY = re.compile(rf"(?:consider\b|(?:this|that|it) (?:stops|ends)\b|(?:this|that|it) (?:is|was|will be) the last time\b(?:{END}|\s+(?:I|you)\b|[^.,;:!?\n]*\b(?:happens?|occurs?|slips?|(?:gets?|goes|comes) (?:out|through|past|by|back))\b)|[^.,;:!?\n]*\b(?:again|twice|any ?more)\b(?=\s*(?:[^\w\s]|$|(?:on|in|from|by|with|for) (?:my|our|me|us|you|your)\b|here\b)))", I)   # "so it can't happen before Q3" is none
SOON = re.compile(r"\b(?:tonight|today|soon|shortly|now|next(?! (?:week|month|quarter|year))|this (?:morning|afternoon|evening)|(?:in|within) (?:a|an|\w+) (?:minutes?|hours?))\b", I)
# What marks a sentence as one about companies: a later date, or a name in the middle of it.
FAR = re.compile(r"\b(?:20\d\d|January|February|March|April|June|July|August|September|October|November|December|[Qq][1-4]|10-[KQ]|quarter|earnings|the print)\b|\bin May\b")
NAME = re.compile(r"(?<=[\w,;:$%)'] )(?!(?:I|PR|RULES|ET|AM|PM|Kilian|Claude|GitHub|Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)(?:day)?\b)[A-Z][\w&]+|^\W*[A-Z]\w+'s\b")
# He decides: his act or choice. A clock ("before you wake up"), an event ("if the run fails") or a politeness ("if that helps") is no such thing.
DECIDE = r"(?:pick|choose|say|approve|ask|decide|confirm|agree|tell|give|send|allow|answer|reply|name|click|tap|press|merge|connect|reconnect|sign|upload|attach|paste|share|enable|grant|install)"
ACT = rf"(?:{DECIDE}|want|prefer|object|would|'d|don't|do not|like|need|rather)"
WAITS = re.compile(rf"\b(?:if|unless|once|when|until|after|as soon as) you(?:\s+(?:\w+ly|also|still|ever)\b)?\s*{ACT}(?:s|ed)?\b|\bif (?:so|not),"
                   r"|\bwhichever you\b|\bwhat(?:ever)? you (?:pick|choose|say)\b|\bsay so\b|\b(?:until|after|once|with|on|without) your (?:\w+ )?(?:pick|choice|OK|yes|go-ahead|call|answer|word)\b", I)
# "Say the word and I'll build it": an order to him opens the clause, and what follows is its result. "Give me ten minutes" asks for time.
TELLS = re.compile(rf"(?:^|[.;:!?\u2013\u2014,]\s|\s-\s)\W*(?:(?:just|please|so|or|then) )*(?P<verb>{DECIDE}|let me know)\b(?!\s+(?:is|was|are|were|has|had|will)\b)(?P<what>(?:(?![.!?]\s|[;\n]).)*?)(?:,| and|, and)\s+(?:then )?(?:I|we|it|this|that|they|the (?:\w+ ){{1,3}}?)\s?(?:'ll|will)\b", I)
# "Give me ...": his to give when it is his word or a thing of his, by the head of what is asked for; whatever else is granted is time.
SPAN = re.compile(r"\b(?:until|till|secs?|seconds?|min(?:ute)?s?|hours?|days?|(?:to|over)?nights?|today|tomorrow|week\w*|months?|years?|quarters?|moments?|mornings?|afternoon|evening|while|bit|time|chance|rest)\b", I)
GRANTED = re.compile(r"\s*(?:me|us|it|them)\b\s*(?P<head>.*?)(?:\s+(?P<of>that|which|you|when|for|to|from|in|on|of)\b.*)?$", I)
HIS = re.compile(r"'s\b|\b(?:go-ahead|OK|okay|yes|no|nod|word|green light|call|pick|choice|answer|name|ticker|link|file|number|figure|password|access|key|permission|approval|list|date|price|target|example|screenshot|rights|note)s?$", I)
ADV = r"(?: (?:still|just|also|now|only|first|then|do|\w+ly))*"
PLAN = re.compile(rf"\b(?:let's|let (?:me|us)(?! know)|(?:I|we)(?:'ll|(?:'ve|'m|'re)?{ADV}(?: (?:am|are|have))?{ADV} (?:will|must|(?:have|need|want|plan|got|going|about) to)))\b", I)   # Claude's own plan before the order: then it is no order to him
# A note offered as the answer. The words alone show nothing: a note is also a debt or a footnote, memory a chip, a rule a trade's, a session
# a trading day (Kilian 2026-12-25, of convertible notes: "I JUST GAVE CONVERTIBLE NOTES AS AN EXAMPLE"). So a sentence is refused only when
# it shows what is kept (KEPT: something said in this chat) and where or for whom (Claude's own memory, rules or later threads). NOTED needs
# nothing more. NOTED_BARE could still be about a business, and passes when its sentence or the one before names one, a sum or a date.
LATER = r"for (?:(?:the )?(?:later|future|next|new) (?:\w+ )?(?:threads?|chats?|Claudes?|sessions)|(?:every|any) (?:\w+ )?(?:thread|session|chat)|(?:other|all)(?: the)? (?:\w+ )?(?:threads|sessions|chats|Claudes))\b"
SAYING = r"(?:notes?|rules?|lessons?|instructions?|corrections?|complaints?|preferences?|feedback|mistakes?|words?|sentences?|reminders?|objections?)"
KEPT = rf"(?:it|this|that|these|those|them|(?:all|both|each) of (?:it|them|this|that)|your (?:\w+ ){{0,2}}?\w+|(?:a|the|this|that|each|every|my|another|one) (?:\w+ )?{SAYING})(?: (?:down|too|also|now|all|both))*"
OURS_ADJ = r"(?:project(?:'s)?|long-term|permanent|shared|standing)"
MEMORY_END = r"(?=\s*(?:[^\w\s$]|$|(?:so|as|for|that|now|too|where|which)\b))"
CLAIMED = (rf"(?:to|in|into|inside) (?:(?:the|my|our|your|this) )?(?:{OURS_ADJ} (?:\w+ )?(?:memory|notes|rules|instructions)\b|(?:project )?memory (?:file|notes?|entry|index)\b|RULES(?:\.md\b| \d)|rulebook\b|rules? (?:file|list)\b)"
           r"|(?:to|in|into) (?:my|our) (?:own )?(?:memory|notes|rules)\b")
SHARED = rf"(?:to|in|into|inside) (?:(?:the|your) )?(?:memory{MEMORY_END}|(?:rules|notes){MEMORY_END})"   # said of chips, filings and trading too
AS_RULE = (r"(?:as )?(?:a|an|one|your) (?:\w+ )?(?:(?:standing|permanent|house) (?:rule|instruction|order|note)|(?:memory|project) (?:note|rule)|memory entry|written rule)s?\b"
           r"(?! (?:from|by|at|on|of|with)\b(?! (?:it|this|that|these|those|your|what you|how you)\b)| in (?!your\b|my\b|memory\b|the project\b)| (?:in|for) (?:the|a|this|that|each) (?:\w+ )?(?:backtest|model|study|strategy|sizing|test)\b)")
WRITES = r"(?:sav(?:e|ed|ing)|writ(?:e|ing|ten)|wrote|record(?:ed|ing)?|not(?:e|ed|ing)|logg?(?:ed|ing)?|stor(?:e|ed|ing)|jott?(?:ed|ing)?|pinn?(?:ed|ing)?)"
PUTS = rf"(?:{WRITES}|put(?:ting)?|add(?:ed|ing)?|keep(?:ing)?|kept|mak(?:e|ing)|made|turn(?:ed|ing)?|left|leav(?:e|ing)|tak(?:e|en|ing)|took)"
NOT_DONE = r"(?!(?:\s+[\w']+){0,3}?(?:\s+(?:not|never|no longer|cannot|had)|\s+\w+n't|n't)\b)"
WE = rf"\b(?:I|we)\b{NOT_DONE}(?:'\w+)?(?:\s+[\w']+){{0,4}}?\s+"
DOES = rf"(?:{WE}|^\W*(?:(?:also|and|then|now) )?)"   # said by Claude, or a line that opens with the verb ("Saved to memory.")
NOTE_OF = r"(?:myself )?(?:a|another|one) (?:(?:short|quick|new|clear|brief|small) )?note"
CONDUCT = r"(?:you|your|yours|I|me|my|myself|Claude|threads?|sessions|chats?|repl(?:y|ies)|always|never|next time|again)"
NOTED = re.compile('|'.join((
    rf"{DOES}{PUTS} (?:(?:a|the|another|one|your) (?:\w+ )?(?:note|rule|lesson|reminder|instruction)s? (?:down )?{LATER}|[^.!?\n]*?\b{AS_RULE})",
    rf"{DOES}{WRITES} (?:{KEPT} )?{LATER}",
    rf"{DOES}{PUTS} [^.,!?\n]*?\b(?:{CLAIMED})",
    rf"{DOES}{WRITES} (?:{KEPT} )?(?:to|in|into) memory{MEMORY_END}",
    rf"{DOES}{PUTS} {KEPT} as (?:a|your|one) (?:\w+ )?rule{MEMORY_END}",
    rf"{DOES}{PUTS} {NOTE_OF} (?:(?:of|about|on) (?:it|this|that|these|those|your|what you|how you)\b|to (?:self|myself)\b|(?:that|saying|to|so|about)\b[^.!?\n]*\b{CONDUCT}\b)",
    r"\b(?:I|we)(?:'ve|'m|'ll| have| will| am)?(?: also| now| just)* (?:noted|noting|note|remember) (?:(?:that|this|it)(?=\s*(?:[^\w\s]|$|(?:down|now)\b|for (?:next time|the future|later)\b))|your (?:words?|point|complaint|order|correction)\b)",
    rf"\b{KEPT}\s*(?:'s|is|are|has been|have been|gets?|goes|will be|now)\b{NOT_DONE}(?:\s+[\w']+){{0,3}}?\s+(?:saved|written|recorded|noted|added|stored|kept|logged)\b[^.,!?\n]*?\b(?:{LATER}|{CLAIMED}|{AS_RULE}|(?:to|in|into) memory{MEMORY_END})",
    rf"\b{KEPT}(?:'s| is| are| goes) (?:now )?(?:{CLAIMED})(?: now\b|(?=\W*$))|\b(?:it|this|that)(?:'s| is) now {AS_RULE}",
    rf"{DOES}(?:updat|chang|edit|extend|expand|amend)\w* (?:(?:the|my|our|your|a) )?(?:{OURS_ADJ} )?(?:(?:project|standing)(?:'s)? (?:notes?|rules?|instructions?|memory)|memory (?:notes?|file|index)|rulebook|RULES\.md|rule (?:file|list)|memory (?:so|with) (?:that\b|this\b|it\b|your\b|later\b|every\b|the (?:rule|lesson|correction)\b))",
    r"\bso(?: that)? (?:later|future|every|other|all|the next|new|any) (?:\w+ )?(?:threads?|sessions?|chats?) (?:will |can )?(?:knows?|remembers?|reads?)\b")), I)
NOTED_BARE = re.compile('|'.join((
    rf"{DOES}{PUTS} (?:{KEPT} )?{SHARED}", rf"\b(?:it|this|that|your words?)(?:'s| is| are| goes) (?:{SHARED} now\b|now {SHARED})",
    rf"{DOES}(?:updat|chang|edit)\w* (?:(?:the|my) )?memory(?=\s*(?:[^\w\s$]|$|now\b))",
    rf"{DOES}(?:sav|wr|add|mak|made|left|leav|tak|took|put)\w* {NOTE_OF}(?=\s*(?:[^\w\s$]|$|(?:too|now|as well)\b))")), I)
ADMITS = re.compile(r"\b(?:instead of|rather than)\b|\b(?:is|was|are|were)(?:n't| not| no) (?:a |an |the )?(?:real )?(?:fix|solution|answer)\b|\b(?:fix(?:es|ed)?|solve[sd]?|stop(?:s|ped)?|change[sd]?) nothing\b|\b(?:doesn't|didn't|does not|did not|won't) (?:fix|solve|stop)\b|\bnothing\b[^.!?\n]*\b(?:enforce[sd]?|checks?|checked|refused|read it)\b|\bnever (?:read|opened|checked|followed|used)\b|\bonly (?:saved|written|wrote|noted|recorded|a note|in (?:a|the|my) (?:notes?|memory|rules?))\b", I)   # owns up to a note
CANNED = re.compile(r"^(?:It follows|They follow)\.$|^The card follows, so there is nothing to pick yet\.$")   # way_out.py's own lines, not a session's
CITES = re.compile(r"\bPR\s*#?\s*(\d+)\b|\bpull request\s*#?\s*(\d+)\b|/pull/(\d+)\b|(?:/|\b)commit[/ ]([0-9a-f]{7,40})\b|(?<![\w/-])(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])([0-9a-f]{7,40})(?![\w-])", I)
CODE = re.compile(r'\.(?:py|sh|js|ts|yml|yaml)$|(?:^|/)hooks\.json$')
LEFT = 'I had a line here that nothing backs up, so I took it out.'
EMPTY = {'project_ack': "I've started a thread for this.", 'thread_ack': "I've started on this.", 'title': 'Work on this request'}
ABBREV = re.compile(r'(?:\b(?:vs|e\.g|i\.e|Inc|Corp|Co|Ltd|No|approx|U\.S|a\.m|p\.m|Dr|Mr|Ms|St)\.|\b[A-Z]\.)$')


# ---- the text ----
def plain(t):
    """The text at the same length with straight quote marks, and what is no word of Claude's blanked: code, quotes, his quoted lines."""
    t = t.translate({0x2019: "'", 0x2018: "'", 0x201c: '"', 0x201d: '"', 0xa0: ' '})
    gone = lambda m: re.sub(r'[^\n]', '\x00', m[0])
    t = re.sub(r'```.*?```|`[^`\n]*`', gone, t, flags=re.S)
    t = re.sub(r'^[ \t]*>[^\n]*', gone, t, flags=re.M)
    return re.sub(r'"[^"\n]+"', gone, t)


def sentences(t, tags=False):
    """(start, end) of each sentence of plain(text): a line, cut after . ! or ?; in a widget's code a tag ends one too."""
    out = []
    for m in re.finditer(r'[^\n<>]+' if tags else r'[^\n]+', t):
        at, end = m.span()
        at += re.match(r'\s*(?:[-*\u2022\u2713\u2731\u25cb]\s+|\d+[.)]\s+|#+\s+)?', t[at:end]).end()
        body = at
        for c in re.finditer(r'[.!?]+[)"*_\x00]*(?=\s)', t[body:end]):
            stop = body + c.end()
            if ABBREV.search(t[at:stop]): continue
            out.append((at, stop)); at = stop + len(re.match(r'\s*', t[stop:end])[0])
        if at < end: out.append((at, end))
    return out


def grants(what):
    """After give, allow or grant: does he give Claude something of his, and not time."""
    m = GRANTED.match(what)
    if not m: return True
    if re.match(r'(?:in|on)\b', what[m.start('head'):], I) or not m['head'].strip(): return m['of'] is None or m['of'].lower() in ('in', 'on')
    if SPAN.search(m['head']): return bool(re.match(r'an?\s+(?:day|time|date)$', m['head'], I) and (m['of'] or '').lower() in ('that', 'you', 'when', 'which'))
    return bool(HIS.search(m['head']))


def apologizes(m, s, b):
    """An apology is Claude's unless what stands right before it shows a business: said in a chat after "That was sloppy", it can be nothing else."""
    if not APOLOGY.match(s, m.start()): return False
    if not b or OWNED.search(s[m.end():]) or OWNED.search(b[-1]) or re.search(rf"\b{CHAT}\b", b[-1], I) or OURS_TOO.search(b[-1]): return True
    if re.search(r"\b(?:here|today|tonight)$", m[0], I): return False   # "The strike hit output. It ends today."
    if m[0][:4].lower() == 'that' and re.search(r"(?<!\band)(?<!\bbut)(?<!\bso)(?<!\bthen)(?<!\bbecause)\s$", s[:m.start()]) and re.search(r"\w\s$", s[:m.start()]): return False   # "a charge that won't happen again"
    return not (NAME.search(b[-1]) or FAR.search(b[-1]) or OTHERS.search(b[-1]))


def about_us(m, s, before):
    """Is this "it" or "the table" Claude's own? By the sentence itself. Of what stands before it only a few words count (apologizes()
    for an apology; my, our for work to come): a pattern cannot tell what "it" stands for."""
    b = [x for x in re.split(r"[.!?]+[\s*_)]+|\n", (before + s[:m.start()]).strip(' \t*_-\x00')) if re.search(r'\w', x)]
    b = [x for x in b if not OPENER.match(x)]
    own, rest = bool(b and re.search(r'\b(?:my|our)\b', b[-1], I)), s[:m.start()] + s[m.end():]   # "The 2028 model": that year is no later date
    soon, far, named, made = bool(SOON.search(s)), bool(FAR.search(rest)), bool(NAME.search(s)), bool(MADE.search(m[0]))
    if m.re is SURELY_IT: return own or not b and not far or apologizes(m, s, b)
    noun = re.match(DET + r'\b', m[0], I) and not re.match(r'(?:this|that|these|those|both)\s+(?:will|is|are)\b', m[0], I)
    if re.match(r'\W*(?:my|our)\b', m[0], I): return True
    if re.search(r'\bcards?\s+(?:will|is|are)\b', m[0], I) and named and not soon: return False   # a company has cards too
    if re.search(rf'\b{CHAT}\s+(?:will|is|are)\b', m[0], I): return True
    if own: return not (made and far)
    if soon: return not b or bool(noun)
    if b or made or far or named: return False
    return not noun or bool(OURS_TOO.search(m[0])) and not re.search(r'\b(?:sent|posted)\b', m[0], I)


def noted(s, before):
    """Where the sentence tells of a note kept for Claude: in clear words, or in words a business shares and with no business in sight."""
    m = NOTED.search(s)
    if m: return m
    m = NOTED_BARE.search(s)
    s = re.sub(r"\b(It|That|This|There|Here)'s\b", 'it is', s)   # no name
    last = [x for x in re.split(r"[.!?]+[\s*_)]+", before.strip()) if re.search(r'\w', x)][-1:]
    return None if m and any(rx.search(x) for x in (s, *last) for rx in (OTHERS, FAR, NAME)) else m


def waits(s):
    """Does the sentence wait on an act or a choice of his."""
    if WAITS.search(s): return True
    for m in TELLS.finditer(s):
        if (not re.match(r'(?:give|allow|grant)$', m['verb'], I) or grants(m['what'])) and not PLAN.search(s[:m.start() + 1]): return True
    return False


def kind(s, which, before='', notes=True):
    """The promise in this sentence: (note, assurance or work, where it starts), None when there is none. before: its line up to there."""
    m = noted(s, before) if notes and which != SURE_ONLY and not ADMITS.search(s) else None
    if m: return NOTE, m.start()
    def it(rx): return next((m for m in rx.finditer(s) if about_us(m, s, before)), None)
    m = SURELY.search(s) or it(SURELY_IT)
    if m: return SURE, m.start()
    if which != ALL: return None
    m = AHEAD.search(s) or (None if waits(s) else HOLD_BACK.search(s))
    if m and not MODELS.search(s): return SURE, m.start()
    m = None if waits(s) or CANNED.match(s.strip()) else WORK.search(s) or it(WORK_IT)
    return ('work', m.start()) if m else None


# ---- what backs it ----
def _git(repo, *a, t=8):
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', repo, *a], capture_output=True, text=True, timeout=t)
    return r.stdout.strip() if r.returncode == 0 else None


def in_main(n, h):
    """(does main hold this pull request or commit, with code in it; the words for it). When that cannot be asked: yes, and it says so."""
    import audit_gate as A
    what, asked = f'PR {n}' if n else f'commit {h[:9]}', False
    for repo, ref in ((A.SETTINGS_REPO, 'origin/main'), (A.PROJECT_REPO, 'HEAD')):
        if not repo or n and ref == 'HEAD' or not os.path.isdir(os.path.join(repo, '.git')): continue
        for again in (False, True):
            try:
                if again and (ref == 'HEAD' or _git(repo, 'fetch', '-q', 'origin', '+refs/heads/main:refs/remotes/origin/main') is None): break
                if _git(repo, 'rev-parse', '-q', '--verify', ref) is None: continue
                asked = True
                c = _git(repo, 'log', ref, '-1', '--format=%H', '-E', f'--grep=\\(#{n}\\)$', f'--grep=^Merge pull request #{n} ') if n else _git(repo, 'rev-parse', '-q', '--verify', h + '^{commit}')
                if c and (n or _git(repo, 'merge-base', '--is-ancestor', c, ref) is not None):
                    files = (_git(repo, 'show', '-m', '--first-parent', '--format=', '--name-only', c) or '').split('\n')
                    return any(CODE.search(f) for f in files), f'{what}, which main holds'
            except (OSError, subprocess.SubprocessError): break
    return (False, what) if asked else (True, f'{what} (it could not be looked up here)')


LONGEST_S = 7200   # the longest a background run may last here (the Bash tool); PLAIN_S when it names no limit
PLAIN_S = 1800
OVER = re.compile(r'\b(?:completed?|done|finished|resolved|failed|stopped|killed|exited|has ended|review_ready|merged)\b', I)


def _at(e):
    try: return dt.datetime.fromisoformat(str(e.get('timestamp')).replace('Z', '+00:00')).timestamp()
    except ValueError: return None


def running(path, tool='', now=None, named=None):
    """named: only work whose id is one of these counts. What the session started that still goes on by itself, in words; '' when nothing. It is over when a later note or tool result
    names it (its id) as ended, when it was stopped, or when its time is up: its own limit, at most LONGEST_S."""
    if tool in STARTS and named is None: return 'the thread this call starts'
    if not path: return ''
    import audit_gate as A
    now, open_, on = now or time.time(), {}, {}
    for e in A._lines(A.main_log(path)):
        if e.get('isSidechain'): continue
        c, at = (e.get('message') or {}).get('content'), _at(e)
        for b in c if isinstance(c, list) else [{'type': 'text', 'text': c}]:
            if not isinstance(b, dict): continue
            n, i = str(b.get('name') or ''), b.get('input') if isinstance(b.get('input'), dict) else {}
            if b.get('type') == 'tool_use':
                w, last = '', LONGEST_S
                if n in STARTS: w = 'a thread it started'
                elif n == HB + 'message_thread': w = 'a thread it sent work to'
                elif n == HB + 'message_coordinator' and not i.get('update_type'): w = 'work it handed to the coordinator'   # with a type it is a report
                elif n in ('Agent', 'Task', 'Bash') and i.get('run_in_background'):
                    w = 'a background run'
                    if n == 'Bash': last = min(LONGEST_S, i['timeout'] / 1000 if isinstance(i.get('timeout'), (int, float)) else PLAIN_S)
                elif re.search(r'__(?:start_remote_control|send_later|create_trigger|fire_trigger)$', n): w = 'a run or timer it set'
                elif n in ('TaskStop', 'KillShell'): on = {k: v for k, v in on.items() if not v[2] & {str(x) for x in i.values()}}
                if w: open_[b.get('id')] = (w, last, i.get('thread_id'))
            else:
                t, k = A._flat(b.get('content')) if b.get('type') == 'tool_result' else str(b.get('text') or ''), b.get('tool_use_id')
                if k in open_:
                    w, last, th = open_.pop(k)
                    ids = {k, *([th] if th else []), *re.findall(r'\bcmsg_\w+|\bbash_\w+|(?:ID: |agentId: |backgroundTaskId\W+)(\w+)', t), *re.findall(r'\bcmsg_\w+|\bbash_\w+', t)} - {''}
                    if not b.get('is_error') and not t.startswith('refused by '): on[k] = (w, at, ids, last)
                elif b.get('type') != 'tool_result' and OVER.search(t):
                    on = {x: v for x, v in on.items() if not any(d in t for d in v[2])}
    live = [w for w, at, ids, last in on.values() if (at is None or now - at < last) and (named is None or ids & named)]
    return live[-1] if live else ''


STOPS = re.compile(r"\b(?:stop|quit|enough|never|not|no|dont|cant|instead|lying|lies?)\b|n't\b", I)
ASKS_NOTE = re.compile('|'.join((
    r"^\W*(?:(?:and|so|also|ok|okay|please|pls|just|can you|could you) )*(?:remember (?:that|this|it|to|my|I)\b|(?:save|write|put|add|note|record|keep|make|jot|log)\b.*\b(?:notes?|memory|rules?|down)\b|note (?:that|this|it)\b)",
    r"^\W*(?:(?:and|so|ok|okay) )*(?:where|what|which|did|do|does|is|are|have|has)\b.*\b(?:notes?|memory|rules?|saved?)\b")), I)


def note_asked(path):
    """Did one of his last messages here ask for a note or a written rule, or where or what one is."""
    if not path: return False
    import kilian_log   # the server's copy of what this session read
    for body in [m.get('body') or '' for m in sorted(kilian_log.load().values(), key=lambda m: str(m.get('at') or ''))][-LAST:]:
        said = '\n'.join(l for l in body.replace('\u2019', "'").split('\n') if not l.lstrip().startswith('>'))
        if any(ASKS_NOTE.search(x) and not STOPS.search(x) for x in re.split(r'(?<=[.!?;,])\s+|\n', said)): return True
    return False


LAST = 1   # his newest message only: an older ask for a note was answered already


def backing(s, k, path, tool):
    """(what backs the promise in this sentence, '' when nothing does; why not)."""
    no = ''
    for m in CITES.finditer(s):
        yes, words = in_main(m[1] or m[2] or m[3], m[4] or m[5])
        if yes: return 'code: ' + words, ''
        no = f'main holds no code change under {words}'
    if k == NOTE:
        if note_asked(path): return 'his own ask for a note', ''
        named = set(re.findall(r'\bcmsg_\w+', s))
        on = running(path, tool, named=named) if named else ''
        return ('running work: ' + on, '') if on else ('', no or 'a note fixes nothing, and the sentence names no merged code change and no thread at work on one (if he asked for the note: read his message with read_messages_by_id, then send this again)')
    on = running(path, tool) if k == 'work' else ''
    if on: return 'running work: ' + on, ''
    return '', no or ('no code is named that keeps it' if k == SURE else 'nothing that runs now does it, and no code is named that does')


def findings(text, which=ALL, path=None, tool='', tags=False):
    """[(start, end, where the promise starts, kind, what backs it, why nothing does)] for each promise in the text."""
    p, out = plain(text), []
    for a, b in sentences(p, tags):
        k = kind(p[a:b], which, p[p.rfind('\n', 0, a) + 1:a])
        if not k: continue
        by = backing(text[a:b], k[0], path, tool)
        if k[0] == NOTE and by[0]:   # what backs the note may not back a promise beside it
            k2 = kind(p[a:b], which, p[p.rfind('\n', 0, a) + 1:a], notes=False)
            by2 = backing(text[a:b], k2[0], path, tool) if k2 else by
            if not by2[0]: k, by = k2, by2
        out.append((a, b, a + k[1], k[0], *by))
    return out


JOINT = re.compile(r"(?:,\s+(?:and|so|but|because)\s+|;\s+(?:and\s+|but\s+)?|:\s+|\s+[-\u2013\u2014]\s+|\s+(?:and|but|so)\s+(?=(?:I|we|it|this|that|they|you|nothing)\b)|,\s+which\s+(?=(?:I|we|will)\b)|,\s+(?=(?:I|we)(?:'ll| will| won't)\b))(?=\S)")
LEANS = re.compile(r"^\W*(?:when|once|after|before|if|while|until|as|because|since|although|though|to|for|from|in|on|at|by|with|then|next|going|moving|give (?:me|us|it|them)|let (?:me|us)(?! know))\b", I)
# A half after the cut stands by itself when it has its own subject and verb.
SUBJECT = re.compile(r"^[\W_]*(?:(?:the|an?|my|our|your|his|her|its|their|it|this|that|these|those|there|he|she|they|you|we|I|nothing|no|each|every|both|all)\b|[$\d]|[A-Z]\w)", 0)
VERB = re.compile(r"\b(?:is|are|was|were|has|have|had|does|did|do|can|could|needs?|shows?|says?|said|stays?|stands?|holds?|runs?|go|goes|went|works?|fell|rose|sits?|trades?|pays?|sells?|earns?|grows?|falls?|rises?|looks?|costs?|gets?|gives?|makes?|means?|wins?|leaves?|expects?|owns?|adds?|takes?|includes?|uses?|cut|hit|beat|kept|made|gave|took|lost|won|sold|bought|paid|led|left|came|saw|grew|refuses?|\w{3,}ed)\b|\b(?:it|that|there|he|she)'s\b|n't\b|\b(?:they|we|you)'re\b|\bI'm\b", I)


def halves(p, a, b, which, before):
    """[(start, end, does it stay)] of a sentence's halves: one stays when it is whole by itself and holds no promise."""
    cuts = list(JOINT.finditer(p, a, b))
    at = [a] + [j.end() for j in cuts]; to = [j.start() for j in cuts] + [b]
    out, fell = [], False   # fell: a promise stands right before
    for n, (x, y) in enumerate(zip(at, to)):
        t, joint = p[x:y], p[cuts[n - 1].start():x] if n else ''
        whole = ' ' in t.strip() and not LEANS.search(t) and VERB.search(t) and (not n or SUBJECT.search(t))
        k = kind(t.rstrip('.!?') + '.', which, before if not n else before + p[a:x])
        # what follows from a promise, or points at it, falls with it: "I'll rebuild it and nothing will change"
        fell = bool(k) or fell and bool(re.match(r',?\s+so\b|\s+and\b', joint, I) or re.match(r'\W*(?:it|this|that|they)\b', t, I))
        out.append((x, y, bool(whole and not fell)))
    return out


def cut_one(text, which, path, tool, tags):
    p = plain(text)
    for a, b, _, _, by, _ in reversed(findings(text, which, path, tool, tags)):
        if by: continue
        keep = []
        H = halves(p, a, b, which, p[p.rfind('\n', 0, a) + 1:a])
        for n, (x, y, stays) in enumerate(H):
            if not stays: continue
            if keep and H[n - 1][2]: keep[-1] = text[keep_at:y]; continue   # neighbours that both stay keep the words between them
            keep_at = x; keep.append(text[x:y])
        keep = ' '.join(k[0].upper() + k[1:].rstrip('.!?;,: ') + '.' for k in keep)
        text = text[:a] + keep + text[b:]
    text = re.sub(r'(?m)^[ \t]*(?:[-*\u2022\u2713\u2731\u25cb]|\d+[.)])[ \t]*(?:\*\*[ \t]*\*\*)?[ \t]*$\n?', '', text)
    if not tags: text = re.sub(r'(?<=\S)[ \t]{2,}(?=\S)', ' ', text)
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'(?m)[ \t]+$', '', text)).strip()


FILLER = re.compile(r"\b(?:and|but|so|then|next|now|also|got it|I|we)\b", I)


def lost(s, new, which=ALL):
    """What went with the promise that is no promise itself: a figure, a clause that could not stand by itself, words before the promise."""
    num, p = (lambda x: set(re.findall(r'\d[\d.,]*\d|\d', x))), plain(s)
    if num(s) - num(new): return True
    for x, y, stays in halves(p, 0, len(p), which, ''):
        k = kind(p[x:y], which)
        if not stays and re.search(r'\w', FILLER.sub('', p[x:x + k[1]] + (' because' if re.search(r'\bbecause\b', p[x:y], I) else '') if k else p[x:y])): return True
    return False


def cut(text, which=ALL, path=None, tool=HB + 'post_message', tags=False, empty=LEFT):
    """The text without its unbacked promises, unchanged when there is none. What it returns has none left."""
    bare = lambda t: not any(not f[4] for f in findings(t, which, path, tool, tags))
    if bare(text): return text
    out = cut_one(text, which, path, tool, tags)
    if not bare(out): out = cut_one(out, which, path, tool, tags)
    return out if re.search(r'\w', out) and bare(out) else empty


# ---- the call ----
def spec(tool, inp):
    if tool == HB + 'post_widget' and str(inp.get('widget') or '') in HIS_VOICE: return None
    if tool in READS: return READS[tool]
    import audit_gate as A
    return (None, ALL) if A.unlisted(tool, inp) else None   # a posting tool nobody has listed yet


def walk(x, fields, f, key=None):
    if isinstance(x, str): return f(x, key) if (fields is None or key in fields) and re.search(r'\S\s+\S', x) else x
    if isinstance(x, dict): return {k: walk(v, fields, f, k) for k, v in x.items()}
    return [walk(v, fields, f, key) for v in x] if isinstance(x, list) else x


def look(tool, inp, path):
    """(the unbacked promises, the backed ones, the call without the unbacked ones)."""
    sp = spec(tool, inp)
    if not sp: return [], [], inp
    (fields, which), bad, good = sp, [], []
    def f(s, key):
        if re.match(r'\W*Not reviewed', s):   # the line audit_gate.py refuses: what goes back has none
            import audit_gate; s = audit_gate.undown(s)
        tags = tool == HB + 'post_widget' and '<' in s
        for a, b, _, k, by, no in findings(s, which, path, tool, tags): (good if by else bad).append((' '.join(s[a:b].split()), k, by or no))
        return cut(s, which, path, tool, tags, EMPTY.get(key, LEFT))
    new = walk(inp, fields, f)
    if tool in STARTS and isinstance(inp.get('title'), str):   # a title is no work under way: assurances only
        t = inp['title']
        bad += [(t[a:b], k, no) for a, b, _, k, by, no in findings(t, SURE, path, tool) if not by]
        new['title'] = cut(t, SURE, path, tool, empty=EMPTY['title'])
    return bad, good, new


HEAD = 'PROMISE WITH NOTHING BEHIND IT (RULES 30; Kilian 2026-12-24: "THERE IS ALSO A DIRECTIVE TO BLOCK YOU FROM MAKING PROMISES NOT BACKED UP BY ANYTHING"):\n'


NOTE_HEAD = ('A NOTE IS NO FIX (Kilian 2026-12-25: "STOP OFFERING NON-SOLUTIONS LIKE PUTTING SHIT IN NOTES FOR MY COMPLAINTS ENTIRELY"; 2026-12-24: "man hard enforce that shit stop lying to me about notes"). '
             'Do not tell him of a note, a memory entry or a written rule. Fix the thing in code, or have a thread at work on it, and name that:\n')


def refusal(tool, inp, bad, new):
    note, says = [x for x in bad if x[1] == NOTE], {SURE: 'how things go from here', NOTE: 'a note offered as the answer'}
    head = (NOTE_HEAD if note else '') + (HEAD if len(note) < len(bad) else '')
    gone = [s for s, _, _ in bad if lost(s, json.dumps(new, ensure_ascii=False))]
    ready = '\n\n'.join(f'{k}:\n' + (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)) for k, v in new.items() if v != inp.get(k))
    return (head + '\n'.join(f'- "{s}" ({says.get(k, "work to come")}): {no}.' for s, k, no in bad) +
            f'\nSend the {tool.replace(HB, "")} call again now with this in place of what it had and every other field as it was. The {'note' if note else 'promise'} is cut out, so this check has nothing left to refuse; '
            'add no new promise.' + (' If the note was all it said, send what is being fixed instead.' if note else '') + (' MORE WENT WITH IT (' + '; '.join(f'"{x[:120]}"' for x in gone) + '): if it told him a fact, put that back, as a sentence of its own without the promise.' if gone else '') + ' Of a company\'s one-off, say that it will not recur. To say the promise after all, first do it or start it, or name in the same sentence the merged pull request whose code keeps it.\n'
            f'=== WITHOUT THE PROMISE ===\n{ready}\n=== END ===')


def hook():
    ev = json.load(sys.stdin)
    tool, inp = str(ev.get('tool_name') or ''), ev.get('tool_input')
    if not tool.startswith(HB) or not isinstance(inp, dict) or ev.get('agent_id'): return
    bad, good, new = look(tool, inp, ev.get('transcript_path'))
    if bad: out = {'permissionDecision': 'deny', 'permissionDecisionReason': refusal(tool, inp, bad, new)}
    elif good: out = {'additionalContext': 'Promise check: ' + '; '.join(f'"{s}" counts as backed by {by}' for s, _, by in good) + '. If that does not do all the sentence says, correct the sentence.'}
    else: return
    print(json.dumps({'hookSpecificOutput': dict(hookEventName='PreToolUse', **out)}))


if __name__ == '__main__':
    if sys.argv[1:2] == ['draft'] and len(sys.argv) > 2:
        t = open(sys.argv[2], encoding='utf-8').read(); F = findings(t)
        print('\n'.join(f'{k}: {t[a:b]!r}: {by or "NOTHING BEHIND IT: " + no}' for a, b, _, k, by, no in F) or 'No promise found.'); sys.exit(any(not x[4] for x in F))
    try: hook()
    except Exception as e: sys.stderr.write(f'promise_check.py: {e}\n')   # a check that failed holds no message
