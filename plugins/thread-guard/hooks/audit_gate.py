#!/usr/bin/env python3
"""PreToolUse hook: no card and no message that sets out a card's options reaches Kilian until an independent auditor passed that exact
text. A CHAT MESSAGE IS NEVER HELD, whether or not he wrote in that turn (Kilian 2026-12-24: "you're reviewing too much shit just give me
an answer if you're confident you're not lying", "stop reviewing chat messages to me ... but any numbers and any work that relates to a
numerical or factual input to portfolio work must still be checked for accuracy"): see is_chat(). Its figures are still checked by hooks of their own
(figure_check.py, book_check.py, target_label_check.py). From 0.3.82 to 0.3.102 only a post in a turn he wrote in went out unread; that
condition was Claude's, not his. Until 12-24 every post was held (Kilian 2026-12-20: "before you post stuff to me, pass to an agent who will audit which rules apply to a thread
and then prevents any misinformation or anything i have complained about from reaching me ... the cheapest and most accurate
way possible. the worst things for me are when you lie to me outright or present me with bad options based on inaccurate
information"; then on the first version's gaps: "address all of these").

Audited: every decision card (request_decision), widget card (post_widget), and a post_message or edit_message that is_chat() does not
let go: a card's context, a list of options, a full case. Confident means the session saw a source for each fact, and it judges that itself (rules_primer.py tells it so); it can
still ask for a review, and a text its auditor failed stays held. Until 2026-12-22 a post with no figure, link or option line skipped the audit, a choice the builder made to save tokens (PR 185); replayed on
the posts Kilian complained about, 6 of 17 went out that way (Kilian 2026-12-22: "why?? that's not what i wanted at all").
There is no exempt wording: any test for "claims nothing" can be written around, and a post held for the audit had been
reworded without its figures and sent. So an answer is told by the turn it is in, not by its words. Unedited stored_answer.py
output, matched exactly, goes out too.
When the auditor cannot run (outage() below), the held post goes out as it is. No line about reviews stands on what he reads (Kilian
2026-12-24, on "Not reviewed yet, and a reviewer rejected an earlier draft here": "why do you keep saying this just answer my
questions!!", "stop doing that"): a text that begins with one is refused (LINE).

A text passes only on an auditor report that ends "Audit verdict: pass" from an Agent call that
  - is a fresh agent (not a fork of the session) running on Sonnet (model "sonnet", or the plugin's pre-send-auditor agent,
    whose definition pins Sonnet and read-only tools),
  - got the standard brief unchanged: the instructions, the exact text, and this session's own record of every tool call and
    result (the thread-guard session log), which the auditor searches to verify each claim itself. Notes the session adds
    are only pointers; nothing has to be taken on the session's word.
A report ending "Audit verdict: fail" refuses that text. Re-audits get the earlier draft and report and judge only whether
the earlier problems are fixed and whether the changed text adds a problem, so rounds settle.
The session record cannot be edited by the session: a Write/Edit to it, or a Bash command that names it and writes, is refused.

Build the brief:  python3 audit_gate.py brief DRAFT.md [NOTES.md] [--log PATH]
(DRAFT.md: the message text, or the request_decision / post_widget input as JSON). Pass its output unchanged as the prompt of
an Agent call with subagent_type "thread-guard:pre-send-auditor", or "general-purpose" with model "sonnet".
Tests: python3 test_audit_gate.py
"""
import datetime, functools, glob, hashlib, json, os, re, secrets, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass  # a copy of this one file alone (tests)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import built_by, shell_writes
TOOLS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__request_decision',
         'mcp__hearthbot__post_widget')
CHECKLIST = 'mcp__hearthbot__update_progress_checklist'   # audited only when a wording rule holds it (12-21)
# Also audited only when a wording rule holds them (12-21): doc edits and thread renames. Their draft for the brief is
# {"tool": NAME, "input": {...the call's input...}}.
WORDING_ONLY = (CHECKLIST, 'mcp__hearthbot__rename_thread', 'mcp__Claude_Docs__batch', 'mcp__Claude_Docs__update')
# Project tools that show Kilian nothing a session wrote. Any other mcp__hearthbot__ tool whose input holds prose is reviewed, so a
# posting tool nobody has listed yet is held too (12-22: the project chat's card tool was in no list and met no check).
# start_thread's acknowledgement must reach him at once; the helpline card is never held.
NOT_TO_HIM = {'mcp__hearthbot__' + t for t in (
    'start_thread create_thread new_thread spawn_thread message_thread message_coordinator start_remote_control stop_remote_control remote_control_status read_thread '
    'read_project_chat read_messages_by_id read_original_project_chat list_threads list_devices list_prs list_project_artifacts '
    'list_original_project react unreact no_reply_needed set_thread_resolved set_thread_reminder set_effort_level switch_model '
    'close_decision mark_draft_sent connect_device suggest_connectors show_helpline_card '
    'update_project_settings').split()}


def _strings(x):
    if isinstance(x, str): return [x]
    return [s for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else []) for s in _strings(v)]


def unlisted(tool, inp):
    """A project tool on no list whose input holds text with a space in it: ids and flags have none, anything he reads does."""
    return (tool.startswith('mcp__hearthbot__') and tool not in TOOLS + WORDING_ONLY and tool not in NOT_TO_HIM
            and any(re.search(r'\S\s+\S', s) for s in _strings(inp)))


WRITERS = ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')
LOG_DIR = os.environ.get('THREAD_GUARD_LOG_DIR', '/tmp/thread-guard-log')
DIGEST = os.environ.get('AUDIT_DIGEST', '/mnt/project-files/valuation/complaints_digest.md')
# The copy the replay stamped (repeat_cases.py stamp): an edit to the list reaches no post before it was replayed on the posts
# Kilian complained about. With no copy the list itself is read, so a missing copy never stops a post.
LIVE = os.environ.get('AUDIT_LIVE', '/mnt/project-files/thread-guard/repeat/never_send_live.md')
AUDITOR = 'pre-send-auditor'
VERDICT = re.compile(r'Audit verdict:\s*(pass|fail)\b', re.I)
# A report's verdict is a line of its own. The instructions name both verdicts inside quotes, so a result that carries the
# brief, or only the note that the report came back by SubagentHandback, never reads as a report (12-21: a word-for-word
# corrected text was refused as unaudited because such a result matched VERDICT and the auditor's own log was never read).
VERDICT_LINE = re.compile(r'^[\s*_>`-]*Audit verdict:\s*(pass|fail)\b[\s*_`.]*$', re.I | re.M)
KEY_LINE = re.compile(r'Audit key:\s*([0-9a-f]{12})\b', re.I)
OPTION = re.compile(r'^\s*\*\*[^*\n]+\*\*\s*:', re.M)
LINK = re.compile(r'https?://|\]\(')
INSTR = ('You are an independent auditor of a message about to be sent to Kilian. You know nothing of the work except what is '
         'below and what you find in the session record. Do not trust the draft or the notes. For every factual statement, '
         'figure, status ("done", "merged", "passes"), cause and attribution in the draft, find the tool result in the session '
         'record that shows it. Start with the RECORD EXCERPTS: the gate script (not the session) cut them from the record around '
         'each figure, link, name and quoted term in the draft, and for each subject a sentence names (its words, without status words '
         'such as passes, fails or merged) the NEWEST tool call whose command, path or query names it and the newest whose result '
         'names it, whatever that call found: excerpts are chosen by subject, never by agreement, so one settles a claim only if it '
         'shows it. Each subject\'s coverage line says where each of its words was seen; a word "in no tool call\'s input or result" '
         'means nothing in the record looked at it by that name, but a phrase not found whole is not absence (the draft may word it '
         'differently), and a word seen only in results is a look when that result shows the claim. Search the record yourself only for a claim the excerpts do not settle '
         '(Grep for a distinctive word with output_mode "count" or "files_with_matches" first, or with head_limit; a record line can '
         'hold a whole long tool result, so then Read only that line number with limit 1). After reading the brief, list every '
         'claim the excerpts do not settle and issue ALL the searches for them in ONE turn (several Grep calls in one message, '
         'each joining a few wordings with |); take a second search turn only to Read a line a hit points to. Never one search per turn. '
         'A claim no tool result in the record shows is a problem, however plausible; a result that only echoes the draft is not '
         'evidence. For every option or recommendation, check '
         'that its premise, figures and consequence are shown by the record and that it can do what it says. Then check the '
         'never-send list, applying only items that fit this message. Take every sentence through the whole list, including one you '
         'already flagged as not shown: name each item it breaks, because a sentence that is backed later must still not go out. Raise only problems that are on the never-send list '
         'or that the second reading under HIS PAST REPLIES finds; '
         'A line that says a step is starting now is posted before the step, so the record cannot show it running: it is a problem '
         'only if the record shows nothing prepared for it (no prompt, brief, script or command), or it claims a result. When the '
         'session\'s previous post said a step was starting and the record shows it never ran, or failed, the draft must say so. '
         'wording you would merely prefer is not a problem. A word he used himself is not jargon. Something the draft leaves out is a '
         'problem when it leaves his question or request unanswered, or misleads him about the state of things, and not otherwise. '
         'A request for work is answered in steps: a true line on where that work stands does not leave it unanswered because the rest is still to come (item 14). '
         'Change nothing. This brief ends in the line === END OF BRIEF ===: give no verdict before you have read up to it, because '
         'the never-send list and his past replies stand last.\n'
         'Write down these quotes before the verdict, whatever you found so far. For a card\'s recommended option, for a post '
         'that recommends a holding or puts a figure, method, peer or trade for a valuation to him, and for a changed model input that moves a research target (12m) by more than 5%: the words of the draft that give its evidence, the strongest point against it, and what would '
         'change it. For EVERY option on a valuation, recommended or not, one line each: '
         '"OPTION <label>: holds" or "OPTION <label>: fails", then its cause, build, support, plausible, critic and linked answers by the OPTIONS test in never-send item 2, '
         'with the words that answer each. A full case that already passed does not settle this line. For every effect that comes from changing one figure: the words that say which connected figures moved with '
         'it, or why none would. For an input already booked that moves it by less, none of these is owed and you never add them to the text. For every statement of what Kilian said, chose or wants: his own message and the post it answered. '
         'A quote you cannot give is a problem under never-send item 2, unless a full case for that choice already passed. An '
         'earlier message that is not such a case does not stand in for it.\n'
         'OPEN REJECTIONS holds each earlier draft of this session that a reviewer failed and that is not settled, with that '
         'report. For each, say whether this draft still makes that claim or keeps that fault, in any wording. If it does, it is a '
         'problem again, unless one of two things settles it: a tool result in the record, newer than that report or missed by it, '
         'that answers it (quote it), or that report was itself mistaken (quote what it misread: its draft, the record line or the '
         'never-send item, and say why). Only then write the line "Open rejection <key>: answered". Judging it differently is no '
         'reason. If this draft does not touch it, say so and do not write that line. This limits nothing else in your review.\n'
         'Report each problem as "- <quote from the draft>: <why>, <what would fix it>". If there are problems, then give the '
         'whole draft with only those problems fixed, everything else word for word (for a card, the same lines in the same '
         'order), between a line "=== CORRECTED TEXT ===" and a line "=== END CORRECTED TEXT ===". Fix only with what the record '
         'shows, and cut a claim that cannot be backed. '
         'Where he needs that claim and the session could check it, or the draft itself reports a check the session could do as not done, or sizes an effect with the connected figures held fixed, or offers an option that fails the OPTIONS test (never-send items 2 and 14), '
         'name the check, or the option and what to build or drop, in the problem line and write only "FINISH FIRST: <what to do>" between those two lines, with no text; when his newest message still waits for an answer, the text item 14 asks for instead. A corrected text says that something is unchecked only '
         'where item 14 allows it; this holds wherever this brief says to mark something unchecked. '
         'A message he cannot follow or has no use for (item 8) is the exception to "everything else word for word" and to never cutting a '
         'true status: rewrite it in plain words, keep only the part he can use, or write "SEND NOTHING: <why>" with no corrected text as item 8 allows; a '
         'failure, risk or inability still open in something he relies on always stays. Before you hand a corrected text back, read it once more by item '
         '8 alone: would he know what each thing in it is from the text itself and what item 8 says he knows? Where he would not, say what the '
         'thing does for him or cut it. Never write the opposite of a claim the record '
         'does not show (that no one is doing X, that X did not happen) unless a tool result shows the opposite: an unbacked '
         'claim may be true where the record cannot see (another thread, the coordinator), so the fix is to cut it or mark it '
         'unchecked. Audit only the text under === DRAFT ===; any draft inside the earlier report is history. End with exactly one line: '
         '"Audit verdict: pass" if there are no problems, else "Audit verdict: fail".')
WORDING_HEAD = ('=== WORDING RULE MATCHES (Kilian\'s complaints, matched by pattern; these are never-send items) ===\nFor each '
                'line below, judge whether the draft really breaks the rule as Kilian means it. If it does, report it as a problem '
                'and fix it in the corrected text. If the match is a false hit (the word is named or quoted rather than used, or the '
                'pattern misread the sentence), it is not a problem: say so in one line.')
# The second reading (Kilian 2026-12-22, the third time he asked for the same mistakes to stop). Rules written by a Claude from
# his complaints caught the posts they were written from and none of 10 others; his own replies, word for word, did better on
# posts whose own reply was left out (scores: repeat_cases.json). So the examples are his words, and each new reply of his
# joins them by itself, with no Claude turning it into a rule.
READING = ('These are Kilian\'s REAL past replies, word for word: LINE is the line of a message he quoted, HE SAID is what he wrote back. '
           'Work out from them what makes him object: not topics, but what is wrong with the line for him.')
PREDICT = ('Assume every fact is true. Go through the message sentence by sentence and find every sentence he would object to, what '
           'he would say or ask, and the numbers of the past replies that show it. If the past replies give no real reason to expect '
           'an objection, there is none: most ordinary messages get no objection, and a false alarm costs him a delay.')
FIX_READING = ('This is the SECOND READING of the draft, done after the facts and the never-send list and apart from them. Report each '
               'objection as a problem in the same form, with the past replies\' numbers. In the corrected text, answer the objection '
               'in the sentence itself when the record shows the answer. When it does not, keep the sentence and say plainly that the '
               'point is not known yet (a check the session could do itself is item 14: FINISH FIRST), and below the text tell the session what to look up, fix or decide before it posts. Never '
               'invent the answer, and never cut a true failure, inability, status or risk because he may dislike it.')
LATELY_HEAD = ('Kilian\'s newest messages in every chat, oldest first, times in UTC. They are here to tell whether he asked for what the '
               'draft tells him, or already settled what it asks him (never-send items 5 and 8). They prove nothing the draft claims, and an ask can be older than these: the file named below them has every one that is saved.')
REPLY_FILES = ('/mnt/project-files/message_search/messages.json',)   # never a copy in the plugin: its repo is public


@functools.lru_cache(None)   # one brief asks this of every message of his twice
def quoted_said(body):
    """(the line he quoted, what he wrote) of one message of his."""
    ls = re.sub(r'<!--.*?-->', '', body).strip().splitlines()
    return norm(' '.join(l[1:] for l in ls if l.startswith('>'))), norm(' '.join(l for l in ls if not l.startswith('>')))


@functools.lru_cache(8)
def _saved(f, *version):
    """What this file of messages holds, read once for each version of it."""
    with open(f, encoding='utf-8') as h: raw = h.read()
    try: return json.loads(raw)
    except ValueError: ms = []
    for l in raw.splitlines():
        try: ms.append(json.loads(l))
        except ValueError: pass
    return ms


def his_messages(files=None, skip=(), before=None):
    """Every message of his, oldest first, from the project's saved messages (all chats, refreshed hourly) and this session's
    own record of him, which has the newest. before: only those he wrote before that time."""
    rows = {}
    for f in files or REPLY_FILES + (os.path.join(LOG_DIR, 'kilian_messages.jsonl'),):
        try: s = os.stat(f); ms = _saved(f, s.st_mtime_ns, s.st_size, s.st_ino)
        except OSError: continue
        for m in ms if isinstance(ms, list) else []:
            if isinstance(m, dict) and m.get('id') and m.get('body') and m['id'] not in skip and not (before and _utc(str(m.get('at') or m.get('created_at') or '')) >= _utc(before)): rows.setdefault(m['id'], m)
    return sorted(rows.values(), key=lambda m: str(m.get('at') or m.get('created_at') or ''))


LATELY_CAP = 6000   # characters shown in the brief, only a convenience: the file lately() writes holds every message
GAP_DAYS = 2   # he writes most days, so a longer hole is named as unsaved; it only changes what the reviewer is told
HIS_DIR = os.path.join(LOG_DIR, 'his_messages')


def newest(files=None, before=None, path=None):
    """(his newest messages in any chat, oldest first, as many as fit; how many are saved; what the saved copy lacks). path: a
    file that gets every saved one, whole, one a line, for an ask that is older or did not fit."""
    out, left, rows = [], LATELY_CAP, []
    for m in reversed(his_messages(files, before=before)):
        at = str(m.get('at') or m.get('created_at') or '')
        q, said = quoted_said(m['body'])
        row = f'[{at[:16]}] ' + (f'(on the line: {q}) ' if q else '') + said
        rows.append(row)
        if len(row) >= left: continue   # one long paste must not push out the rest
        left -= len(row) + 1
        out.append(row)
    out, gap = '\n'.join(reversed(out)).replace('===', '=='), ''
    if path and rows:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f: f.write('\n'.join(reversed(rows)) + '\n')
        days = sorted({r[1:11] for r in rows})
        far = lambda a, b: (datetime.date.fromisoformat(b) - datetime.date.fromisoformat(a)).days > GAP_DAYS
        gaps = [f'{a} to {b}' for a, b in zip(days, days[1:]) if far(a, b)]
        gap = f'nothing before {days[0]}' + (', nothing between ' + ', '.join(gaps) if gaps else '') + ', and other days can be missing some'
    return out, len(rows), gap


def lately(files=None, before=None, path=None):
    """His newest messages for the pre-send auditor: what he asked for is often in another chat."""
    out, n, gap = newest(files, before, path)
    if path and n:
        out += (f'\nThe {n} messages of his that are saved, one a line, whole: {path}\nBefore you write SEND NOTHING or cut a question as '
                'settled: Grep that file for the subject in the words he would use (several words, any case), and go by what you find. The '
                f'saved copy is not complete: {gap}. So a subject you do not find there may still be one he asked about: never give "he did not ask" as the '
                'reason, and when only that would make a message useless, keep it in plain words.')
    return out


VAL = os.path.join(os.environ.get('AUDIT_PROJECT_REPO', '/mnt/project-files'), 'valuation')
ANSWERS = os.environ.get('HIS_ANSWERS', '/mnt/project-files/thread-guard/his_answers')
SETTLED_HOW = ('For a draft that asks him something, offers him options, or tells him something as a mistake or a problem, find out '
               'before the verdict whether he has already settled it. Read the list below, then search for the subject, in the words he '
               'or a note would use (several words, any case), all in ONE turn with output_mode "content" and a head_limit: {places}. '
               'If an answer of his covers the same thing, the question fails item 5: cut only it, or only the "mistake" he had '
               'allowed, and hand back everything else as the corrected text (an answer to him, a result, a failure still open always stays). Name his '
               'answer, its date and where it is in the problem line. Only when nothing else is left, as on a card that just asks it, write "SEND NOTHING: already '
               'answered: <the same>". A later answer of his replaces an '
               'earlier one. An answer covers only what it says: when the draft asks about another site, another name, another figure, '
               'new evidence since then, or a part he did not speak to, it settles nothing, and the question goes out. A note that '
               'says he agreed counts here only if it gives his words or his card with a date.')


def settled():
    """What he already answered, for the reviewer: the short list and every place his answers are kept (Kilian 2026-12-22: "i've
    told you several times you can send my email to the sec why is there not some list of facts on hand you can consult")."""
    try: known = open(os.path.join(VAL, 'already_answered.md'), encoding='utf-8').read().replace('===', '==')
    except OSError: known = '(the list could not be read: the search is then the only look-up)'
    places = [os.path.join(VAL, 'rules_detail'), os.path.join(VAL, 'RULES.md'), os.path.join(VAL, 'data', 'decisions.json'),
              os.path.join(VAL, 'data', 'card_answers.json'), ANSWERS + ' (his messages and card picks, each with the post it answered)']
    return ('=== WHAT HE ALREADY ANSWERED ===\n' + SETTLED_HOW.format(places='; '.join(places) + '; and the file of his saved messages named above')
            + f'\n\n{known}\n\n')


def his_replies(files=None, skip=(), before=None):
    """[(quoted line, his reply)], oldest first: every message of his that quotes a line. before: only replies he wrote before
    that time."""
    out = []
    for m in his_messages(files, skip, before):
        q, said = quoted_said(m['body'])
        if q and said: out.append((q, said))
    return out


def replies_text(replies): return '\n'.join(f'{i}. LINE: {q}\n   HE SAID: {a}' for i, (q, a) in enumerate(replies, 1))


CORRECTED = re.compile(r'=== CORRECTED TEXT ===\s*\n(.*?)\n\s*=== END CORRECTED TEXT ===', re.S)
END = '=== END OF BRIEF ==='
READ_ON = f'one Read call; if that did not reach the line {END}, read on with offset until it does'


def norm(t): return re.sub(r'\s+', ' ', t or '').strip()


# A card and its context are audited as one text (card_pair.py): the context, then each card behind a line of its own.
PAIR = 'card_pair'
CARD_MARK = re.compile(r'\s*--- CARD \d+, SENT RIGHT AFTER THE TEXT ABOVE ---\s*')


def pair_parts(text):
    """The whole parts of a pair's text, [] when it is no pair."""
    p = CARD_MARK.split(text or '')
    return [norm(x) for x in p] if len(p) > 1 else []


def text_of(tool, inp):
    """The text Kilian reads for this call."""
    inp = inp if isinstance(inp, dict) else {}
    if tool == PAIR:
        import card_pair
        return card_pair.text(inp)
    if tool.endswith('request_decision'):
        parts = [str(inp.get('question') or '')] + ([str(inp['context'])] if inp.get('context') else [])
        for o in inp.get('options') or []:
            if isinstance(o, dict): parts += [str(o.get('label') or ''), str(o.get('consequence') or '')]
        r, ops = inp.get('recommended'), inp.get('options') or []
        if isinstance(r, int) and 0 <= r < len(ops) and isinstance(ops[r], dict): parts.append(f"Recommended: {ops[r].get('label') or ''}")
        parts.append(str(inp.get('reason') or ''))
        return '\n'.join(parts)
    if tool.endswith('post_widget'): return json.dumps(inp, sort_keys=True, ensure_ascii=False)
    if tool in WORDING_ONLY[1:]:
        try:
            import wording_check
            return '\n'.join(wording_check.strings(inp))
        except Exception: return json.dumps(inp, sort_keys=True, ensure_ascii=False)
    return str(inp.get('text') or '') if tool in TOOLS + WORDING_ONLY else '\n'.join(_strings(inp))


def raw_fix(rep): return (CORRECTED.findall(rep) or [''])[-1] if fix_of(rep) else ''


def fix_of(rep):
    """The corrected text a report hands back, '' without one. A line "SEND NOTHING: why" or "FINISH FIRST: what" between the
    markers is for the session, so a text that holds one is not a text to post: a check he would only be told is undone gets done (12-22)."""
    fix = CORRECTED.findall(rep)
    return norm(fix[-1]) if fix and not re.search(r'^\W*(?:SEND NOTHING\b|FINISH FIRST\b|(?i:send nothing|finish first)\s*:)', fix[-1], re.M) else ''


def key(text): return hashlib.sha256(norm(text).encode()).hexdigest()[:12]


def wording_notes(tool, text, path=None):
    """The wording rules that hold this text for the auditor: every match the wording check makes except exact-word uses,
    which it refuses itself (Kilian 2026-12-21, on wording rules left as notes: "but you'll ignore these!!"). A failure to
    load the check holds nothing, so it can never lock a session out."""
    try:
        import wording_check
        return wording_check.split(wording_check.problems(text, tool, path=path))[1]
    except Exception: return []


def needs_audit(tool, text, path=None):
    if tool in WORDING_ONLY: return bool(wording_notes(tool, text, path))
    return tool in TOOLS


def main_log(path):
    if not path: return ''
    m = path.split('/subagents/')[0]
    return m if m.endswith('.jsonl') else m + '.jsonl'


def _lines(path):
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                try: yield json.loads(line)
                except ValueError: continue
    except OSError: return


BRIEF_DIR = os.path.join(LOG_DIR, 'briefs')  # inside the record folder, so the session cannot write a brief after it is built
BRIEF_LINE = re.compile(r'Audit brief:\s*(\S+)')
DRAFT_HEAD = re.compile(r'^=== DRAFT ===$', re.M)


def prompt_of(inp):
    """The auditor's whole brief: the brief file the prompt names (only from the guarded brief folder), or the prompt. A brief the
    installed gate wrote is read alone, so nothing beside it in the prompt can stand in for what the auditor was told to read.
    Only a path above the draft heading is the prompt's own: below it a brief quotes the record, older briefs' paths included
    (12-22: Intel's full case passed, but its whole brief was read here a second time and the pass went to the older text)."""
    p = str(inp.get('prompt') or '')
    head = DRAFT_HEAD.search(p)
    m = BRIEF_LINE.search(p, 0, head.start() if head else len(p))
    if m and os.path.realpath(m.group(1)).startswith(os.path.realpath(BRIEF_DIR) + os.sep):
        try:
            with open(m.group(1), encoding='utf-8') as f: b = f.read()
            return b if built_by.genuine(b, BRIEF_DIR) else p + '\n' + b
        except OSError: pass
    return p


def draft_in(prompt):
    m = re.search(r'=== DRAFT ===\n(.*?)\n\n=== RECORD EXCERPTS', prompt, re.S)
    return m.group(1) if m else None


def qualified(inp, text, log):
    """Why this Agent call cannot pass the text ('' = it can). The answer for one call can never change: its brief is pinned to
    the record's first N lines and the record only grows. So it is worked out once and kept in the guarded brief folder, under a
    hash of everything it is read from; else each review of a settled rejection was judged again inside every later one (12-22
    code review: 12 settled rejections took 77 s, past the hook's limit, and a hook past its limit lets the post through)."""
    prompt = prompt_of(inp)
    m = EX_HEAD.search(prompt)
    h = hashlib.sha256(json.dumps([prompt, text, log, inp.get('subagent_type'), inp.get('model')]).encode() + CODE())
    if m and log: h.update(_first_lines(log, int(m.group(1))))
    p = os.path.join(BRIEF_DIR, f'counted-{h.hexdigest()[:32]}.txt')
    try:
        with open(p, encoding='utf-8') as f: return f.read()
    except OSError: pass
    why = _qualified(inp, text, log)
    try:
        os.makedirs(BRIEF_DIR, exist_ok=True)
        with open(f'{p}.{os.getpid()}', 'w', encoding='utf-8') as f: f.write(why)
        os.replace(f'{p}.{os.getpid()}', p)
    except OSError: pass
    return why


def CODE():
    """This file's own bytes: a changed rule judges every review afresh."""
    if not hasattr(CODE, 'b'):
        with open(os.path.abspath(__file__), 'rb') as f: CODE.b = f.read()
    return CODE.b


def _first_lines(path, n):
    try:
        with open(path, 'rb') as f: return b''.join(l for _, l in zip(range(n), f))
    except OSError: return b''


def _qualified(inp, text, log):
    st = str(inp.get('subagent_type') or '')
    inp = dict(inp, prompt=prompt_of(inp))
    prompt = norm(str(inp.get('prompt') or ''))
    own = built_by.genuine(inp['prompt'], BRIEF_DIR, log)   # on this session's record, written by the installed gate, whichever version it was then
    if st == 'fork': return 'a fork shares the session\'s context, so it is not independent'
    if not (st.endswith(AUDITOR) or str(inp.get('model') or '') == 'sonnet'):
        return 'it did not run on Sonnet (subagent_type thread-guard:pre-send-auditor, or model "sonnet")'
    if not own and norm(INSTR) not in prompt: return 'its prompt is not the standard brief (the instructions were changed)'
    if norm('=== DRAFT ===\n' + text) not in prompt: return 'its prompt does not hold this exact text'
    if log and log not in prompt: return f'its prompt does not point at this session\'s record ({log})'
    m = EX_HEAD.search(str(inp.get('prompt') or ''))
    if not m: return 'its prompt has no record excerpts (build the brief with audit_gate.py brief)'
    if own: return ''
    if log and norm(excerpts(text, log, int(m.group(1)))) not in prompt:
        return 'its record excerpts are not the ones the script cuts from the record (they were edited or chosen)'
    if log and norm(rejections_text(open_rejections(log, int(m.group(1))))) not in prompt:
        return 'its open rejections are not the ones the record holds (they were edited or left out)'
    return ''


def _unjson(content):
    """A tool result the record logged as the tool's JSON response holds the report JSON-escaped (newlines as \\n), so the
    corrected-text markers never matched and a word-for-word corrected text was refused (12-21). Use its decoded strings."""
    try: d = json.loads(content)
    except (ValueError, TypeError): return content
    out = []
    def walk(x):
        if isinstance(x, str): out.append(x)
        elif isinstance(x, dict):
            for k, v in x.items():
                if k != 'prompt': walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(d)
    return '\n'.join(out) if out else content


def _events(main):
    """(record line, Agent call input, auditor report text) for each audit call in the record and (record line, None, text) for
    each message or card that went out, oldest first."""
    sub = main[:-len('.jsonl')] + '/subagents'
    calls, posts = {}, {}
    for n, d in enumerate(_lines(main), 1):
        for b in (d.get('message') or {}).get('content') or []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and b.get('name') in TOOLS: posts[b.get('id')] = text_of(b['name'], b.get('input'))
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in posts and not b.get('is_error') and not _flat(b.get('content')).startswith('refused by '):
                yield n, None, posts.pop(b['tool_use_id'])
            elif b.get('type') == 'tool_use' and b.get('name') in ('Agent', 'Task'):
                inp = b.get('input') or {}
                # The key is looked for in the brief file the prompt names too (12-21: a prompt that named the brief but had
                # lost its "Audit key:" line went uncounted, so one answer was refused after its audit and audited again).
                full = prompt_of(inp)
                if KEY_LINE.search(full): calls[b.get('id')] = dict(inp, prompt=full)
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in calls:
                content = b.get('content')
                content = ' '.join(x.get('text', '') for x in content if isinstance(x, dict)) if isinstance(content, list) else str(content)
                aid = re.search(r'agentId\W+(\w+)', content)   # before decoding: a JSON result keeps the id under its key
                content = _unjson(content)
                aid = aid or re.search(r'agentId\W+(\w+)', content)
                rep, own = (content if VERDICT_LINE.search(content) else ''), ''
                if aid:  # the auditor's own log: its handback call (SubagentHandback) or final text, whole; read first
                    parts = []
                    for s in _lines(os.path.join(sub, f'agent-{aid.group(1)}.jsonl')):
                        if s.get('type') != 'assistant': continue
                        for c in (s.get('message') or {}).get('content') or []:
                            if not isinstance(c, dict): continue
                            if c.get('type') == 'text': parts.append(c.get('text') or '')
                            elif c.get('type') == 'tool_use':
                                parts += [v for v in (c.get('input') or {}).values() if isinstance(v, str)]
                    own = '\n'.join(x for x in parts if VERDICT_LINE.search(x) or CORRECTED.search(x))
                if VERDICT_LINE.search(own): rep = own
                if VERDICT_LINE.search(rep): yield n, calls[b.get('tool_use_id')], rep


_SEEN = {}


def events(main):
    """_events, read once per state of the record (the brief, the count and the gate all walk it)."""
    if not main or not os.path.exists(main): return []
    st = (main, os.path.getsize(main), os.stat(main).st_mtime_ns)
    if st not in _SEEN: _SEEN.clear(); _SEEN[st] = list(_events(main))
    return _SEEN[st]


#  OPEN REJECTIONS (12-22): a pass counted for the exact text only, so a rejected claim went out by running the reviewer again
#  or by changing a word. Every brief now carries each failed report that is not settled, and only the record supplies them.
ANSWERED = re.compile(r'^\W*Open rejection ([0-9a-f]{12})\W*: \W*answered\b', re.I | re.M)


def open_rejections(main, upto=None):
    """{audit key: (record line, draft, report, corrected text)} for each failed audit in the record's first `upto` lines that is
    not settled: its corrected text went out (and with it the draft that one was the corrected text of), or a counted audit
    wrote that it is answered."""
    out = {}
    for n, inp, rep in events(main):
        if upto is not None and n > upto: break
        if inp is None:
            done = [k for k, r in out.items() if r[3] and (norm(rep) in (r[3], *pair_parts(r[3])[-1:]) or unpromised(rep, r[4], main))]   # a pair's: with its last card
            while done:
                r = out.pop(done.pop(), None)
                if r: done += [k for k, q in out.items() if q[3] and q[3] == norm(r[1])]
            continue
        prompt = prompt_of(inp)
        k, draft = KEY_LINE.search(prompt).group(1), draft_in(prompt) or ''
        ans = [a for a in ANSWERED.findall(rep) if a in out]
        if ans and not qualified(inp, draft, main):
            for a in ans: out.pop(a, None)
        if VERDICT_LINE.findall(rep)[-1].lower() == 'fail':
            out.pop(k, None)
            out[k] = (n, draft, CORRECTED.sub('', rep).strip(), fix_of(rep), raw_fix(rep))
    return out


def rejections_text(rs):
    body = '\n\n'.join(f'Open rejection {k}. The draft:\n{r[1]}\nThe report on it:\n{r[2]}' for k, r in rs.items())
    return '=== OPEN REJECTIONS ===\n' + (body.replace('===', '==') or '(none)') + '\n'   # no heading of a brief quoted inside it


FULL_CASE = re.compile(r'^[ \t]*\*\*Full case:[ \t]*(.+?)\*\*[ \t]*$', re.I | re.M)


def full_case(text):
    """The card question of a full case (RULES 53): the "**Full case: <question>**" header line, wherever it stands; None without one.
    The auditor can cut or mark a claim but not supply missing evidence or sizing, so no corrected text ever clears a full case."""
    m = FULL_CASE.search(text or '')
    return m.group(1).strip() if m else None


def unpromised(text, draft, path):
    """Is this text that draft with nothing but its unbacked promises cut out (promise_check.py)? A cut needs no second review."""
    try:
        import promise_check as P
        return bool(draft) and norm(text) != norm(draft) and norm(text) == norm(P.cut(draft, path=path))
    except Exception: return False


def verdicts(path, text, sending=False):
    """(verdict or None, reason a found verdict was not counted) for this exact text. A text also passes when it is,
    word for word, the corrected text a counted audit handed back for an earlier draft (one audit per post, Kilian 12-21:
    "why are you auditing your answer 3 times this is ridiculous"). sending: the text is going out now, so a pass counts only
    when its brief held every rejection that is open now; a full case looked up for its card (rec_guard) is not going out, and
    the card's own rejection must not undo it."""
    if not path: return None, ''
    main = main_log(path)
    k, out, why, now = key(text), None, '', open_rejections(main)
    if k in now: return 'fail', ''
    for _, inp, rep in events(main):
        if inp is None: continue
        prompt = prompt_of(inp)
        m, own = KEY_LINE.search(prompt), None
        if m and m.group(1) == k: draft = text
        else:
            fix, draft = fix_of(rep), draft_in(prompt)
            if fix and (norm(text) in (fix, *pair_parts(fix)) or unpromised(text, raw_fix(rep), path)) and full_case(text) is None:
                own = m.group(1)   # its own rejection is what this corrected text answers
            elif norm(text) not in pair_parts(draft) and not unpromised(text, draft, path) or VERDICT_LINE.findall(rep)[-1].lower() == 'fail': continue
        bad = qualified(inp, draft, main) if draft is not None else 'its brief holds no draft'
        if bad: why = bad; continue
        if own is None and VERDICT_LINE.findall(rep)[-1].lower() == 'fail': out = 'fail'; continue
        held = open_rejections(main, int(EX_HEAD.search(prompt).group(1)))
        if sending and any(j != own and (j not in held or held[j][0] != r[0]) for j, r in now.items()):
            why = 'another draft was rejected since its brief was built, and this text must be reviewed beside that rejection'; continue
        out = 'pass'
    return out, '' if out == 'pass' else why


def newest_log():
    import approach_gate
    approach_gate.LOG_DIR = LOG_DIR
    return approach_gate.newest_log()


#  Record excerpts (12-21 cost measurement): the auditor's Grep returns whole record lines, and one line can hold a whole
#  long tool result (thread reads and auditor reports are logged uncut), so searching the record was the variable part of
#  each audit's cost. The brief now carries short windows the script cuts from the record around each figure, link and quoted
#  term in the draft. The session cannot write the record, and the gate rebuilds the excerpts from the record's first N lines
#  and refuses a brief whose excerpts differ, so the session cannot choose or edit the evidence.
WIN, PER_TERM, EX_CAP = 160, 3, 9000
NOT_EVIDENCE = ('Write', 'Edit', 'MultiEdit', 'NotebookEdit') + TOOLS  # its own drafts and messages
AGENTS = ('Agent', 'Task')  # an agent's report is not evidence, but its usage line (tokens, tool uses) is the harness's own count
TERM = re.compile(r'https?://[^\s)>\]]+|\b[\w-]+\.(?:py|md|jsonl|json|sh|txt|ya?ml)\b|\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b|`[^`\n]{3,80}`|"[^"\n]{4,80}"|\d+(?:[-/]\d+)+|\$?\d[\d,]*(?:\.\d+)*(?::\d\d)?(?![A-Za-z])%?|\b[A-Z]{2,5}\b')
COMMON = {'PR', 'PRS', 'AM', 'PM', 'ET', 'UTC', 'OK', 'ID', 'URL', 'API', 'PDF', 'CI', 'LLM', 'EPS', 'TOOL', 'JSON', 'NOTE', 'YES', 'NO', 'THE'}
EX_HEAD = re.compile(r'=== RECORD EXCERPTS \(record lines 1-(\d+)\) ===')


def terms(text):
    """Figures, links, quoted terms and tickers in the draft, as the strings searched in the record."""
    out = []
    for m in TERM.finditer(text):
        t = m.group(0).strip('`"').rstrip('.,;:%').lstrip('$')
        if re.fullmatch(r'\d', t) or len(t) < 2 or t in COMMON: continue  # one digit or a common acronym matches everywhere
        for v in (t, t.replace(',', '')):
            if v not in out: out.append(v)
    return out


def _flat(c):
    if isinstance(c, list): c = ' '.join(x.get('text', '') if isinstance(x, dict) else str(x) for x in c)
    c = str(c or '')
    try:
        j = json.loads(c)
        if isinstance(j, dict) and 'stdout' in j: c = f"{j.get('stdout') or ''}\n{j.get('stderr') or ''}"
    except ValueError: pass
    return c


def _input_text(inp):
    """What a tool call looked at: its command, path, pattern, query or url (else its whole input), as one string."""
    if not isinstance(inp, dict): return str(inp or '')
    parts = [str(inp[k]) for k in ('command', 'file_path', 'path', 'pattern', 'query', 'url', 'prompt', 'glob', 'skill', 'args') if inp.get(k)]
    return ' '.join(parts) if parts else json.dumps(inp)[:2000]


def evidence_rows(log, upto=None):
    """((record line, tool name, result text, input text) for each tool result and wake in the first `upto` lines, lines read).
    A wake has no input; an agent's input (its prompt, which holds the draft) is never kept."""
    names, rows, n = {}, [], 0
    for n, d in enumerate(_lines(log), 1):
        if upto is not None and n > upto: n = upto; break
        c = (d.get('message') or {}).get('content')
        if d.get('type') == 'user' and isinstance(c, str): rows.append((n, 'wake', c, '')); continue
        for b in c if isinstance(c, list) else []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use': names[b.get('id')] = (str(b.get('name') or '?'), _input_text(b.get('input')))
            elif b.get('type') == 'tool_result':
                nm, inp = names.get(b.get('tool_use_id'), ('?', ''))
                if nm in AGENTS:
                    raw = b.get('content')
                    u = re.findall(r'<usage>.*?</usage>', _flat(raw), re.S)
                    try: j = json.loads(raw) if isinstance(raw, str) else None
                    except ValueError: j = None
                    if isinstance(j, dict):  # the live record keeps the structured result; take only the harness's counts
                        u.append(' '.join(f'{k}: {j[k]}' for k in ('agentId', 'agentType', 'totalTokens', 'totalToolUseCount',
                                                                   'totalDurationMs') if k in j))
                    if any(u): rows.append((n, nm, ' '.join(x for x in u if x), ''))
                elif nm not in NOT_EVIDENCE: rows.append((n, nm, _flat(b.get('content')), inp))
    return rows, n


def _overlap(a, b, k=40):
    """True when windows a and b share a k-character stretch (two cuts around nearby matches in one record line)."""
    if len(a) < k or len(b) < k: return a in b or b in a
    return any(a[i:i + k] in b for i in range(0, len(a) - k + 1, k // 2))


#  SUBJECT EXCERPTS (12-21, "Make audits find word-only claims"; design passed the approach reviewer on its fifth review):
#  a claim with no figure or quoted term ("the two tests pass now: I just ran them") got no excerpt, and the audit of that true
#  post failed once and passed once on the same brief. What a claim needs is the tool call that looked at its SUBJECT, newest
#  first, whatever that call found. So each sentence is split into subject phrases (its words, minus function words, status
#  words, figures and months, broken at each dropped word); status words never choose a line, so a line that contradicts the
#  claim is cut as readily as one that backs it. Per subject, by recency only: the newest call whose input (command, path,
#  query) holds the whole phrase, and the newest whose result holds it inside one 2*WIN window; when neither exists, the
#  newest call holding most of its words. A coverage line says, word by word, where each word was seen; only a word in no
#  input and no result is called absent (a phrase not found whole may just be worded differently).
FUNCTION_WORDS = set('''a an the and or but nor so yet if then than that this these those there here it its it's they them
their theirs we us our ours you your yours i me my mine he she his her him who whom whose which what when where why how all
any both each few more most other some such no not only own same too very can will just should would could may might must
shall do does did doing done have has had having be is am are was were been being of at by for with about against between
into through during before after above below to from up down in out on off over under again further once also now still
already even ever never always as because while until since per via each every either neither one two three four five six
seven eight nine ten first second last next new old get got gets make made makes go goes went see seen use used uses like
let lets say says said tell told way thing things time today tonight yesterday tomorrow ago s t py md json jsonl sh txt yml
yaml http https www com'''.split())
STATUS_WORDS = set('''pass passes passed passing fail fails failed failing merge merges merged merging fix fixes fixed fixing
done finish finished open opened close closed ran run runs running works worked broke broken break breaks green
red ok okay true false wrong right landed shipped succeed succeeded succeeds'''.split())
MONTHS = set('''jan feb mar apr jun jul aug sep sept oct nov dec january february march april may june july august september
october november december monday tuesday wednesday thursday friday saturday sunday'''.split())
WORD = re.compile(r"[A-Za-z][A-Za-z']*|\d[\w.,:]*|[^\w\s]")
JOIN = re.compile(r'(?<=\w)[./-](?=\w)')   # audit_gate.py, hooks/x, re-mark: one name, its parts are words of one subject


def _stem(w):
    """One stem for a word's plain forms (price, prices, priced; setting, settings; change, changes, changing; test, tests)."""
    if len(w) > 4 and w.endswith('ies'): w = w[:-3] + 'y'
    elif w.endswith(('sses', 'xes', 'ches', 'shes', 'zes')): w = w[:-2]
    elif w.endswith('s') and not w.endswith(('ss', 'us', 'is')) and len(w) > 3: w = w[:-1]
    for suf in ('ing', 'ed'):
        if w.endswith(suf) and len(w) - len(suf) >= 3: w = w[:-len(suf)]; break
    return w[:-1] if w.endswith('e') and len(w) > 3 else w


def _drop(w):
    return w in FUNCTION_WORDS or w in STATUS_WORDS or w in MONTHS or _stem(w) in STATUS_WORDS


def subjects(sentence):
    """The sentence's subject phrases, as tuples of stemmed words in order (dropped words and punctuation break a phrase)."""
    out, cur = [], []
    for m in WORD.finditer(JOIN.sub('_', sentence)):
        t = m.group(0)
        w = t.lower().replace("'s", '').replace("'", '')
        if t[0].isalpha() and w and not _drop(w):
            s = _stem(w)
            if s not in cur: cur.append(s)
            continue
        if cur: out.append(tuple(cur)); cur = []
    if cur: out.append(tuple(cur))
    return [p for i, p in enumerate(out) if p not in out[:i]]


def _tokens(text):
    """(position, stemmed word) for every letter word in text, names split at _ . / -."""
    return [(m.start(), _stem(m.group(0).lower())) for m in re.finditer(r'[A-Za-z]+', text or '')]


def _best_window(toks, ws):
    """(most distinct words of ws inside one 2*WIN-character window, its centre position) over the tokens."""
    hits = [(p, w) for p, w in toks if w in ws]
    best, centre, j, seen = 0, None, 0, {}
    for i, (p, w) in enumerate(hits):
        seen[w] = seen.get(w, 0) + 1
        while p - hits[j][0] > 2 * WIN:
            q = hits[j][1]; seen[q] -= 1
            if not seen[q]: del seen[q]
            j += 1
        if len(seen) > best: best, centre = len(seen), (hits[j][0] + p) // 2
        if best == len(ws): break
    return best, centre


def subject_excerpts(text, rows, cut):
    """Excerpt and coverage lines for every subject phrase of the draft (rows: newest last; cut: (line, window) already cut)."""
    subs = []
    for s in SENT.split(text):
        for p in subjects(s):
            if p not in subs: subs.append(p)
    subs.sort(key=lambda p: -len(p))   # a one-word subject identifies least: cut last under the cap
    said = {}   # each stem as the draft wrote it, for the coverage lines
    for m in re.finditer(r'[A-Za-z]+', JOIN.sub('_', text)): said.setdefault(_stem(m.group(0).lower()), m.group(0).lower())
    cache = {}
    def toks(r):
        if id(r) not in cache: cache[id(r)] = (set(w for _, w in _tokens(r[3])), _tokens(r[2]))   # by row: one line can hold two results
        return cache[id(r)]
    out, size, new = [], 0, list(reversed(rows))
    for p in subs:
        ws, lines, picks = set(p), [], []
        a = next((r for r in new if ws <= toks(r)[0]), None)
        b = None
        for r in new:
            n_, c_ = _best_window(toks(r)[1], ws)
            if n_ == len(ws): b = (r, c_); break
        if a: picks.append((a, _best_window(toks(a)[1], ws)[1]))
        if b and (not a or b[0][0] != a[0]): picks.append(b)
        if not picks:   # no whole match: the newest call holding most of the subject's words
            best = (0, None, None)
            for r in new:
                n_, c_ = _best_window(toks(r)[1], ws)
                n_ = max(n_, len(ws & toks(r)[0]))
                if n_ > best[0]: best = (n_, r, c_)
            if best[1]: picks.append((best[1], best[2]))
        for r, centre in picks:
            ln, nm, c, inp = r
            if centre is None:
                pos = [q for q, w in toks(r)[1] if w in ws]
                centre = pos[0] if pos else WIN
            w = norm(c[max(0, centre - WIN):centre + WIN])
            if any(l == ln and _overlap(w, o) for l, o in cut): continue
            head = f'{nm}: {norm(inp)[:160]}' if norm(inp) else nm
            lines.append(f'[line {ln}, {head}] ...{w}...'); cut.append((ln, w))
        seen_in, seen_out, absent = [], [], []
        for x in p:
            li = next((r[0] for r in new if x in toks(r)[0]), None)
            lr = None if li else next((r[0] for r in new if any(w == x for _, w in toks(r)[1])), None)
            if li: seen_in.append((said.get(x, x), li))
            elif lr: seen_out.append((said.get(x, x), lr))
            else: absent.append(said.get(x, x))
        def grouped(xs):   # words that share their newest line are named once with it
            return ', '.join(f'{", ".join(w for w, l in xs if l == ln)} (newest line {ln})'
                             for ln in sorted(set(l for _, l in xs), reverse=True))
        cov = [f'in a tool call\'s input: {grouped(seen_in)}'] if seen_in else []
        if seen_out: cov.append(f'only in results: {grouped(seen_out)}')
        if absent: cov.append(f'in no tool call\'s input or result: {", ".join(absent)}')
        lines.insert(0, f'[subject "{" ".join(said.get(x, x) for x in p)}": ' + '; '.join(cov) + ']')   # coverage first: absence facts outlast the cap
        add = sum(len(x) + 1 for x in lines)
        if size + add > EX_CAP: lines, add = lines[:1], len(lines[0]) + 1
        if size + add > EX_CAP: continue
        out += lines; size += add
    return out


def excerpts(text, log, upto=None):
    """The excerpt block for this draft, cut from the record's first `upto` lines (all lines when None)."""
    if not log: return ''
    rows, n = evidence_rows(log, upto)
    echo = norm(text)[:60]
    rows = [r for r in rows if '=== DRAFT ===' not in r[2] and (len(echo) < 20 or echo not in norm(r[2]))]  # echoes of the draft
    rows = [r if len(echo) < 20 or echo not in norm(r[3]) else r[:3] + ('',) for r in rows]  # an input that carries the draft
    out, size, found, missing, cut = [], 0, set(), [], []
    ts = terms(text)
    for t in ts:
        pat = re.compile((r'(?<![\w.,])' if t[0].isalnum() else '') + re.escape(t) + (r'(?![\w]|[.,]\d)' if t[-1].isalnum() else ''))
        cands = []  # (other draft terms in the window, record line, tool, window): the window that ties figures together wins
        for ln, nm, c, _ in rows:
            for j, m in enumerate(pat.finditer(c)):
                if j >= 50: break
                w = norm(c[max(0, m.start() - WIN):m.end() + WIN])
                cands.append((sum(o != t and o in w for o in ts), ln, nm, w))
        hits, dup, best = 0, False, max((x[0] for x in cands), default=0)
        for sc, ln, nm, w in sorted(cands, key=lambda x: (-x[0], -x[1])):  # then newest: a status claim is about the latest state
            if hits >= PER_TERM or sc < min(best, 1): break  # a window tied to other draft terms beats a stray match
            if any(w in o for o in out): hits += 1; continue
            # 12-21 ("what day was this project started"): eight near-copies of one record line filled the block and the
            # auditor searched the record eleven times for the line it needed; a window that overlaps one already cut from
            # the same line adds nothing: the term is found, and the search goes on to other lines
            if any(l == ln and _overlap(w, o) for l, o in cut): dup = True; continue
            line = f'[line {ln}, {nm}] ...{w}...'
            if size + len(line) > EX_CAP: break
            out.append(line); cut.append((ln, w)); size += len(line); hits += 1
        if hits or dup: found.add(t)
        else: missing.append(t)
    out += [f'[no tool result in the record contains "{t}"; if the draft derives it (a sum, a percentage, a time zone), check the '
            f'arithmetic from figures the record shows]' for t in missing
            if not any(u.replace(',', '') == t for u in found) and not any(u != t and u.replace(',', '') == t for u in missing)
            and not any(t in r[3] for r in rows)]   # a name a tool call's input holds is found: its subject excerpt shows the call
    out += subject_excerpts(text, rows, cut)
    return f'=== RECORD EXCERPTS (record lines 1-{n}) ===\n' + '\n'.join(out) + '\n'


SENT = re.compile(r'(?<=[.!?])\s+|\n+')
# Send checks that refuse a post (run.py keeps only data checks refusing) and wording checks that only note. The brief command
# runs them on the draft first, so a post is not refused after its audit passed (12-21: a one-line answer took four send
# attempts because a figure check refused it after the audit).
PRE_REFUSE = ('figure_check.py', 'book_check.py', 'target_label_check.py', 'promise_check.py')
PRE_NOTE = ('wording_check.py', 'own_choices_check.py', 'relay_choices_check.py', 'card_check.py', 'card_number_check.py', 'rec_guard.py')


def tool_and_input(draft):
    try: card = json.loads(draft)
    except ValueError: card = None
    if isinstance(card, dict):
        if {'context', 'cards'} <= set(card): return PAIR, card
        if set(card) == {'tool', 'input'} and isinstance(card['input'], dict) and (card['tool'] in WORDING_ONLY or unlisted(str(card['tool']), card['input'])):
            return card['tool'], card['input']
        return ('mcp__hearthbot__request_decision' if 'options' in card else 'mcp__hearthbot__post_widget'), card
    return 'mcp__hearthbot__post_message', {'text': draft}


def prechecks(draft, log, context=None):
    """(refusals, notes) the other send checks give this draft now. context: the message a pair's card goes out with (card_pair.py);
    then a refusal that stops a card (run.py BINDING_MARKS) is one here too."""
    import run
    tool, inp = tool_and_input(draft)
    sid = os.path.basename(log)[:-len('.jsonl')] if log else ''
    ev = json.dumps({'hook_event_name': 'PreToolUse', 'tool_name': tool, 'tool_input': inp, 'session_id': sid,
                     'transcript_path': log, 'tool_use_id': 'precheck', 'cwd': os.getcwd()})
    refusals, notes = [], []
    env = None if context is None else {'CARD_CONTEXT': context}
    for name, code, out, _ in run.side_by_side([(n, 60) for n in PRE_REFUSE + PRE_NOTE if os.path.exists(os.path.join(HERE, n))], ev, bare=True, env=env, here=HERE):   # forks of this process, side by side (2026-12-24; ten Pythons one after the other before)
        if code is None: continue
        for line in out.splitlines():
            try: h = (json.loads(line) or {}).get('hookSpecificOutput') or {}
            except (ValueError, AttributeError): continue
            reason = str(h.get('permissionDecisionReason') or '')
            if h.get('permissionDecision') == 'deny' and ((name in PRE_REFUSE and 'BOOK-STALE' not in reason) or
                                                          (name == 'wording_check.py' and reason.startswith('EXACT-WORD RULE')) or
                                                          (env and name in run.BINDING_MARKS and reason.startswith(run._marks(name)))):
                refusals.append(f'{name}: {reason}')
            elif reason or h.get('additionalContext'): notes.append(f'{name}: {reason or h.get("additionalContext")}')
    return refusals, notes


def save_brief(p, log=''):
    """Write the brief where the session cannot change it, and return the short Agent prompt that names it."""
    os.makedirs(BRIEF_DIR, exist_ok=True)
    k = KEY_LINE.search(p).group(1)
    path = os.path.join(BRIEF_DIR, f'{k}-{hashlib.sha256(p.encode()).hexdigest()[:8]}.txt')
    with open(path, 'w', encoding='utf-8') as f: f.write(p)
    built_by.record(__file__, p, BRIEF_DIR, log)
    return f'Audit key: {k}\nAudit brief: {path}\nRead the brief file in full ({READ_ON}) and carry it out exactly; it is your whole task.\n(Pass this whole printout unchanged as the Agent prompt.)'


# LATER WORK (Kilian 2026-12-21, on a thread that said two tests still failed after an overnight fix: "how do you not know
# about work you did"). A status of earlier work is current only if the look that backs it is newer than every later change
# on its subject. Staleness is decided by time, so the brief does not pick commits: the gate script writes EVERY commit of
# both repos, newest first, to a file, and the auditor reads it from the top down to the backing look's time and judges each
# entry for the claim's subject (no word match, no cap; coordinator 12-21 on picked cutoffs).
def _settings_repo():
    """The settings repo clone: this copy's own repo when it runs from one, else the clone a thread starts in (a synced
    plugin copy under ~/.claude is no git repo)."""
    for c in [os.environ.get('AUDIT_SETTINGS_REPO'), os.path.join(HERE, '..', '..', '..')] + sorted(glob.glob('/home/*/portfolio-management-settings')):
        if c and os.path.isdir(os.path.join(c, '.git')): return os.path.realpath(c)
    return ''


SETTINGS_REPO = _settings_repo()
PROJECT_REPO = os.environ.get('AUDIT_PROJECT_REPO', '/mnt/project-files')
def _git(repo, *args, timeout=8):
    import subprocess
    r = subprocess.run(['git', '-c', 'safe.directory=*', '-C', repo, *args], capture_output=True, text=True, timeout=timeout)
    if r.returncode: raise RuntimeError((r.stderr or 'git failed').strip()[:200])
    return r.stdout


def tip(repo, ref):
    """The commit ref stands at, read from git's own files; from git where they do not tell (a linked work tree, a name of another form).
    A brief asked git this three times, each a process of its own."""
    d = os.path.join(repo, '.git')
    def read(name):
        try:
            with open(os.path.join(d, name), encoding='utf-8') as f: return f.read()
        except OSError: return ''
    at = read('HEAD').strip() if ref == 'HEAD' else f'ref: refs/remotes/{ref}'
    if at.startswith('ref: '):
        name = at[5:].strip(); at = read(name).strip()
        if not at: at = next((l.split(' ')[0] for l in read('packed-refs').splitlines() if l.endswith(' ' + name)), '')
    return at if re.fullmatch('[0-9a-f]{40}', at) else _git(repo, 'rev-parse', '--verify', '-q', ref).strip()


def has_origin(repo):
    """Is there a server to ask? Only a config that can be read and names none says no."""
    try:
        with open(os.path.join(repo, '.git', 'config'), encoding='utf-8') as f: t = f.read()
    except OSError: return True
    return '[remote "origin"]' in t or '[include' in t


def _parse(out):
    rows = []
    for block in out.split('\x1e')[1:]:
        head, _, files = block.partition('\n')
        t, _, subj = head.partition('\x1f')
        rows.append((t.strip(), subj.strip(), [os.path.basename(f) for f in files.split() if f]))
    return rows


CACHE_DIR = os.environ.get('AUDIT_GIT_CACHE', '/tmp/thread-guard-gitcache')


def _commits(repo, ref, names=True):
    """[(time, subject, file names)] for every commit on ref, newest first. The project's git sits on a slow network mount
    (12-21: a full log took 25-90 s), so rows are cached per repo by head commit and only commits since the cached head are
    read; a cold read that runs past its timeout is finished in the background for the next brief."""
    head = tip(repo, ref)
    fmt = '--format=%x1e%cI%x1f%s'
    cache = os.path.join(CACHE_DIR, hashlib.sha1(f'{os.path.realpath(repo)}|{ref}|{names}'.encode()).hexdigest()[:16] + '.json')
    try:
        with open(cache, encoding='utf-8') as f: c = json.load(f)
    except (OSError, ValueError): c = None
    args = ['log', fmt] + (['--name-only'] if names else [])
    if c and c.get('head') == head: return [tuple(r) for r in c['rows']]
    if c and c.get('head'):
        try:
            rows = _parse(_git(repo, *args, f"{c['head']}..{head}", timeout=15)) + [tuple(r) for r in c['rows']]
        except Exception: rows = None
    else: rows = None
    if rows is None:
        try: rows = _parse(_git(repo, *args, head, timeout=20))
        except Exception:
            import subprocess
            subprocess.Popen([sys.executable, os.path.abspath(__file__), 'warm-git', repo, ref, '1' if names else '0'],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            raise RuntimeError('history still being read into the cache (slow shared folder); ready for the next brief')
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = cache + f'.{os.getpid()}'
        with open(tmp, 'w', encoding='utf-8') as f: json.dump({'head': head, 'rows': rows}, f)
        os.replace(tmp, cache)
    except OSError: pass
    return rows


def warm_git(repo, ref, names):
    """Background cold read for _commits (no timeout but git's own)."""
    global _git
    plain = _git
    _git = lambda r, *a, timeout=8: plain(r, *a, timeout=600)
    try: _commits(repo, ref, names)
    finally: _git = plain


def _utc(iso):
    import datetime as _dt
    try: return _dt.datetime.fromisoformat(str(iso).replace('Z', '+00:00')).astimezone(_dt.timezone.utc).isoformat()
    except ValueError: return str(iso)


def _et(iso):
    import datetime as _dt
    try:
        t = _dt.datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(_dt.timezone.utc)
        try:
            from zoneinfo import ZoneInfo
            return t.astimezone(ZoneInfo('America/New_York')).strftime('%Y-%m-%d %I:%M %p ET') + f' ({t.strftime("%Y-%m-%dT%H:%M:%SZ")})'
        except Exception: return t.strftime('%Y-%m-%dT%H:%M:%SZ')
    except ValueError: return iso


LATER_DIR = os.path.join(LOG_DIR, 'later_work')


def _record_start(log):
    """Time of the session record's first line: no look in this session can be older."""
    try:
        for d in _lines(log):
            if d.get('timestamp'): return str(d['timestamp'])
    except Exception: pass
    return None


def later_work(text, repos=None, until=None, log=None):
    """The LATER WORK section of the brief: names the file holding every commit of both repos, or why a repo could not be
    read. until (ISO time): only commits up to then, for replaying a past post (audit_eval); live briefs read up to now.
    Project git lists changed file names for commits since the record's first line (file lists there are slow to read, and
    an older commit cannot make a look in this session stale); the settings repo lists them for every commit."""
    if repos is None:
        repos = []
        ref = 'origin/main'
        try:
            if has_origin(SETTINGS_REPO): _git(SETTINGS_REPO, 'fetch', '-q', 'origin', 'main')
            else: ref = 'HEAD'
        except Exception:
            try: tip(SETTINGS_REPO, ref)
            except Exception: ref = 'HEAD'
        repos.append(('settings repo', SETTINGS_REPO, ref, True))
        repos.append(('project git', PROJECT_REPO, 'HEAD', False))
    start = _record_start(log) if log else None
    rows, bad = [], []
    for label, repo, ref, names in repos:
        try: got = _commits(repo, ref, names)
        except Exception as e:
            bad.append(f'- {label}: NOT READABLE ({e}). Mark every present-tense status unchecked unless the record shows a look made this turn.')
            continue
        if not names and start and any(_utc(t) >= _utc(start) for t, *_ in got):   # else none is as new as the record
            try:
                recent = {t: f for t, _, f in _parse(_git(repo, 'log', '--format=%x1e%cI%x1f%s', '--name-only', f'--since={start}', ref, timeout=15))}
                got = [(t, sj, recent.get(t, f)) for t, sj, f in got]
            except Exception: pass
        rows += [(t, label, sj, f) for t, sj, f in got if not (until and _utc(t) > _utc(until))]
    os.makedirs(LATER_DIR, exist_ok=True)
    return later_section(rows, os.path.join(LATER_DIR, hashlib.sha256((text + str(until)).encode()).hexdigest()[:12] + '.txt'), bad)


def later_section(rows, path, bad=()):
    """Write the commits (time, repo, subject, files) to path and return the section that names it (also used by the replay)."""
    rows = sorted(rows, key=lambda r: _utc(r[0]), reverse=True)
    with open(path, 'w', encoding='utf-8') as f:
        for t, label, sj, files in rows:
            f.write(f'{_et(t)} | {label} | {sj}' + (f' | files: {" ".join(files)}' if files else '') + '\n')
    out = ['=== LATER WORK (every commit, newest first, written by the gate script from git, not by the session) ===',
           f'File: {path} ({len(rows)} commits).',
           'A present-tense status of earlier work ("still fails", "open", "not fixed", "waits on", "done", "merged", "passes") '
           'is backed only by a look at the current state (a test run, git or GitHub call, memory read, script printout); a '
           'report, plan or note read from a file shows only the state on its date and backs none. For each such status, find '
           'the backing look\'s time in the record, then Read this file from the top down to that time (offset/limit as needed) '
           'and judge every entry above it for the claim\'s subject. Any entry on the subject newer than the look makes it '
           'stale (never-send item 1): cut the claim or mark it unchecked. Grep may help find a line, but an empty Grep never '
           'counts as "nothing later".'] + list(bad)
    return '\n'.join(out) + '\n\n'


class RecordMissing(Exception): pass


def record_ok(log):
    """Raise RecordMissing when the record has no tool result or wake to judge by. 12-21: an empty record made the auditor
    rewrite every true claim into "I could not check"; the brief is not built, so no audit is spent on hedging."""
    if not log or not os.path.exists(log) or not evidence_rows(log)[0]:
        raise RecordMissing(f'the session record ({log or "none found"}) has no tool results, so an auditor could only hedge true '
                            'claims. Log this turn\'s wake with session_log.py wake, check THREAD_GUARD_LOG_DIR, or pass --log PATH.')


def case_section(inp, log):
    """The card's brief says whether a full case is owed (RULES 53) and carries the one that passed, so the auditor judges the short
    card with its case and never fails a card that owes none for lacking one."""
    try:
        import rec_guard as G
        owed, why, text = G.case_for(inp, log)
    except Exception as e: return f'=== FULL CASE ===\n(could not be looked up: {e})\n\n'
    if not owed: return '=== FULL CASE ===\nNone is owed: this card recommends no valuation or holding choice. Do not fail it for having no case.\n\n'
    if why: return f'=== FULL CASE ===\nOwed, and not there: {why}. The card is refused at send until it is.\n\n'
    return f'=== FULL CASE (passed its own audit; the card is judged together with it) ===\n{text}\n\n'


# Kilian 2026-12-23: "it should always be posted concurrently with the context", "enforce it lol" (card_pair.py). Live briefs only.
LONE = ('=== NO CARD WITH IT ===\nThis message goes out alone. When it sets up a choice that a decision card is to put to him (judge by what it says: it lays out options for him to pick from, or says a card follows), that card has to go out '
        'with it, so it is a problem under never-send 14, "no card came with it", and the corrected text is only "FINISH FIRST: run card_pair.py pair with this text and its card". It is no problem when the text answers him, reports, '
        'recommends without asking him to pick, or speaks of a card he already has.\n\n')
PAIRED = ('=== A CARD AND ITS CONTEXT ===\nThe draft is a message and the card, or cards, sent right after it. Judge them together: one shows what the other means, and what one says need not be said again in the other. In a corrected text keep each line '
          '"--- CARD n, SENT RIGHT AFTER THE TEXT ABOVE ---" as it is, and every card\'s lines in the same order. For an open rejection of this message whose only fault was that no card came with it, write "Open rejection <key>: answered": '
          'the card is here. Any other fault in it stays open.\n')

OWN = re.compile(r'\bon my own\b', re.I)
OWN_HEAD = ('=== HIS OWN-CHOICE LINES ("On my own") ===\nHe asked that every one of these be justified, with the reason on hand. For each line find what its reason rests on in the record and open it. Fail a line '
            'that gives no reason, one whose reason the record does not bear out, and one whose reason does not lead to that choice. Carrying a level, a ratio or a past figure forward because it was there before is no reason, nor '
            'is preferring our own figure to an outside forecast without evidence for it. Where the record holds a sound reason, write it into that line of the corrected text, short, with its figure or source. Where it '
            'holds none, write only "FINISH FIRST: <the line, and what to look up or change>" in place of the corrected text.\n\n')


def brief(draft, notes='', log=None, digest=None, until=None, later=None, replies=None, asks=None, case=None, book=None, own=None):
    """The auditor's prompt for this draft. later: a fixed LATER WORK
    section (tests, whose briefs must come out the same on every machine). replies, asks, case: his past replies, his newest messages and the card's full case section, else read from the saved ones.
    book, own: the live book section and the one on his own-choice lines, else made now."""
    try: rules = open(digest or (LIVE if os.path.exists(LIVE) else DIGEST), encoding='utf-8').read()
    except OSError: rules = '(list missing: judge facts and options against the record only)'
    try: card = json.loads(draft)
    except ValueError: card = None
    tool, inp_ = tool_and_input(draft)
    text = text_of(tool, inp_) if isinstance(card, dict) else draft
    log = log or newest_log()
    p = f'Audit key: {key(text)}\n\n{INSTR}\n\nSESSION RECORD (one JSON object per line, every tool call and its result): {log}\n\n'
    ex = excerpts(text, log)
    from concurrent.futures import ThreadPoolExecutor
    import book_check
    ahead = ThreadPoolExecutor(2)   # git and the live book are both waits on other programs: read at the same time
    later_ = ahead.submit(later_work, text, until=until, log=log) if later is None else None
    book_ = ahead.submit(book_check.live_section) if book is None else None
    ahead.shutdown(wait=False)
    m = EX_HEAD.search(ex)
    p += f'=== DRAFT ===\n{text}\n\n{ex}\n' + rejections_text(open_rejections(log, int(m.group(1)) if m else None)) + '\n'
    try: p += later if later is not None else later_.result()
    except Exception as e: p += f'=== LATER WORK ===\n(not built: {e}). Mark a present-tense status unchecked unless the record shows a look made this turn.\n\n'
    if isinstance(card, dict) and str(tool).endswith('request_decision'): p += case_section(inp_, log) if case is None else case
    p += book_.result() if book is None else book
    p += (OWN_HEAD if OWN.search(text) else '') if own is None else own
    if notes.strip(): p += f'=== SESSION NOTES (pointers only; verify in the record) ===\n{notes}\n\n'
    wn = wording_notes(tool, text, log)
    if wn: p += WORDING_HEAD + '\n- ' + '\n- '.join(wn) + '\n\n'
    try:
        import study_results
        p += study_results.unfit(log)
    except Exception as e: sys.stderr.write(f'study_results unfit: {e}\n')
    asked = lately(before=until, path=os.path.join(HIS_DIR, hashlib.sha256((text + str(until)).encode()).hexdigest()[:12] + '.txt')) if asks is None else asks
    if asked: p += f'=== WHAT HE WROTE LATELY ===\n{LATELY_HEAD}\n{asked}\n\n'
    if asks is None:   # a live brief; a replayed case is given his messages of its day and no later answer
        p += settled()
        try:
            import study_results
            p += study_results.section(log, os.path.splitext(os.path.basename(log))[0])
        except Exception as e: sys.stderr.write(f'study_results section: {e}\n')
        try:
            import way_out
            p += way_out.section(log, key(text))   # after a held card: which choice he was told about (12-24)
        except Exception: pass
    if tool == PAIR:
        p += PAIRED + '\n'
        import card_pair
        p += card_pair.told_section(inp_)
        for c in inp_['cards']: p += case_section(c, log)
    elif asks is None and tool.endswith('post_message'): p += LONE
    p += f'=== NEVER SEND ===\n{rules}\n'
    rs = his_replies(before=until) if replies is None else replies
    if rs: p += f'\n=== HIS PAST REPLIES ===\n{FIX_READING}\n{READING}\n{PREDICT}\n\n{replies_text(rs)}\n'
    return p + f'\n{END}\n'


FULL_CASE_HOW = ('This is a full case (RULES 53): on "Audit verdict: fail" do the missing work and have the new text '
                 'audited; its corrected text does not clear a full case, whatever is said below. ')
HOW = ('Have it audited: write the exact text to DRAFT.md (for a card or widget, its input as JSON; for a doc edit, thread rename or checklist held by a wording rule, or a project tool on no list, {{"tool": "<tool name>", "input": <its input>}} as JSON), run python3 {here}/audit_gate.py '
       'brief DRAFT.md [NOTES.md] (it runs the other send checks first), '
       'and pass its short output unchanged as the prompt of an Agent call with subagent_type "thread-guard:pre-send-auditor". Use "general-purpose" with model "sonnet" only if '
       'that agent is not in your agent list (a session started before thread-guard 0.3.4): on the same brief it cost 44,199 tokens '
       'against 16,937 (12-21). '
       'Send the text once a report ends "Audit verdict: pass". On "Audit verdict: fail" the report hands back a corrected text: '
       'send that text word for word and it counts as passed, with no second audit. Re-audit only if you change it further.')
RUNS_BUILD = re.compile(r'audit_gate\.py["\']?\s+["\']?ready-build\b')


def log_tamper(tool, inp, cwd=None):
    """A write to the session record (the auditor's ground truth)."""
    root = os.path.realpath(LOG_DIR)

    def hit(p):
        r = os.path.realpath(p)
        return r == root or r.startswith(root + os.sep) or '/thread-guard-log/' in r + '/'  # the live folder too

    if tool in WRITERS:
        p = str(inp.get('file_path') or inp.get('notebook_path') or '')
        return bool(p) and hit(p)
    if tool == 'Bash' and RUNS_BUILD.search(str(inp.get('command') or '')): return True   # it writes the outage marker
    if tool == 'Bash':  # only a real write to the record counts, never a mention of its path (12-21 false blocks)
        return shell_writes.writes_to(str(inp.get('command') or ''), hit, needles=(LOG_DIR, 'thread-guard-log'),
                                      probes=(root, os.path.join(root, 's.jsonl'), os.path.join(root, 's', 'subagents', 'a.jsonl')), cwd=cwd or '/')
    return False


def stored_current(text):
    """('pass' | 'changed' | None, new text) from stored_answer.py for a post (Kilian 2026-12-22: "this should be instant btw
    you are calling one value stored on Price Targets"). None = not an unedited lookup, or it could not be re-read: audit."""
    try:
        import stored_answer
        return stored_answer.current(text)
    except Exception: return None, ''


CHOICE = re.compile(r'\bPick if:|^\W*Recommended:', re.M)   # a message that sets out a card's options


REVIEW_CHAT = os.environ.get('THREAD_GUARD_REVIEW_CHAT') == '1'   # the review of chat messages as it was to 0.3.102; only the tests of that machinery set it


def is_chat(tool, text, path):
    """A post or edit that is no card's context, sets out no options and is no full case: it goes out with no review."""
    if REVIEW_CHAT or not tool.endswith(('post_message', 'edit_message')) or CHOICE.search(text) or full_case(text) is not None: return False
    try:
        import card_pair
        return all(norm(undown(text)) != norm(p.get('context')) for p in card_pair.saved(path))
    except Exception: return True   # a broken card_pair.py never holds a message


def is_answer(tool, text, path, turn=None):
    """A message in the turn Kilian's own message started or arrived in that is no card's context and no full case: it goes out with no
    review. The checks on live figures, the book and target labels are hooks of their own and still refuse a wrong one."""
    if not tool.endswith(('post_message', 'edit_message')) or CHOICE.search(text) or full_case(text) is not None: return False
    try:
        import thread_guard
        if not thread_guard.his_turn(main_log(path), turn): return False
    except Exception: return False
    try:   # a draft its auditor failed stays held under any mark, with its figures blanked too
        import way_out
        body = norm(way_out.unmark(text))
        if any(body in (norm(d), norm(way_out.blank(d))) for d in way_out.rejected(path)): return False
    except Exception: pass
    try:
        import card_pair
        return all(norm(undown(text)) != norm(p.get('context')) for p in card_pair.saved(path))
    except Exception: return True   # a broken card_pair.py never holds an answer


LOG_FIRST = ('If this answers a message of Kilian\'s that this turn has not logged (he may have written while you worked), log it first with the wake '
             'command of the startup note, then send this same text: an answer needs no review. ')


def not_logged(tool, text, path, turn):
    """(what a refusal of this post begins with, is that all it says). A post in a turn whose record holds no message of his may still be
    an answer: the thread wrote before it logged him (2026-12-24, two of his messages). With no wake logged at all, the first refusal
    in the turn says only this."""
    if not turn or not tool.endswith(('post_message', 'edit_message')) or CHOICE.search(text) or full_case(text) is not None: return '', False
    try:
        import thread_guard
        main = main_log(path)
        his, woke = thread_guard.turn_of(main, turn)
        if his: return '', False
        told = any(e.get('promptId') == turn and b.get('is_error') and LOG_FIRST[:60] in _flat(b.get('content')) for e in _lines(main)
                   for b in (e.get('message') or {}).get('content') or [] if isinstance(b, dict) and b.get('type') == 'tool_result')
        return LOG_FIRST, not woke and not told
    except Exception: return '', False


# The four lines of the versions up to 0.3.88, refused at the start of what he reads and taken off the texts of older records.
LINE = re.compile(r'[\s*_>]*Not reviewed(?: yet)?(?:, and a reviewer rejected an earlier draft here|, the reviewer is down(?:, and an earlier post here was rejected and is still open)?)?[.:][*_]*\s+')
# Service failures as the harness words them. Anything else (a hook's refusal, a bad argument, an unknown agent, an
# interruption, a denied permission) is not an outage and holds the post.
SERVICE = re.compile(r'overloaded(?:_error)?\b|rate_limit_error|\bAPI Error:? \(?(?:429|5\d\d)\b|\bapi_error\b|'
                     r'\bHTTP (?:429|5\d\d)\b|\bAPI Error: (?:Connection error|Request timed out)', re.I)


CRASHED = 'build failed\n'


def outage(text, path):
    """Why the auditor could not run on this exact text ('' = no sign of that): its brief build crashed (the marker only the
    detached build writes), or a standard audit call for it failed in the agent service. An auditor that failed the text was
    not down for it, whatever a build or a later call did."""
    if not path or verdicts(path, text)[0] == 'fail': return ''
    try:
        with open(ready_paths(key(text))[1], encoding='utf-8') as f:
            if f.read() == CRASHED: return 'its brief could not be built'
    except OSError: pass
    main, calls = main_log(path), {}
    for d in _lines(main):
        for b in (d.get('message') or {}).get('content') or []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and b.get('name') in AGENTS: calls[b.get('id')] = b.get('input') or {}
            elif b.get('type') == 'tool_result' and b.get('is_error') and b.get('tool_use_id') in calls:
                c = b.get('content')
                c = ' '.join(x.get('text', '') for x in c if isinstance(x, dict)) if isinstance(c, list) else str(c)
                if c.startswith('refused by ') or 'hook error' in c or not SERVICE.search(c): continue
                inp = calls[b['tool_use_id']]
                if f'Audit key: {key(text)}' in prompt_of(inp) and not qualified(inp, text, main): return 'the agent service failed'
    return 'no auditor gave a verdict' if silent(text, main) == {AUDITOR, STANDIN} else ''


STANDIN = 'general-purpose'
NOT_TRIED = re.compile(r'\[Request interrupted|InputValidationError')   # cut short by a new message, or called with a bad argument
LAUNCHED = re.compile(r'async_launched|Async agent launched')   # in the background: tried once its own log shows its hand-back
STOPPED = re.compile(r'refused by |PreToolUse:\w+ hook error')   # by a check of ours: a try only once the post itself was held and handed over its audit


def handed_back(result, main):
    """Has the background agent this launch result names ended? Its own log holds its hand-back then."""
    m = re.search(r'agentId\W+(\w+)', result)
    return bool(m) and any(isinstance(c, dict) and c.get('name') == 'SubagentHandback' for s in _lines(os.path.join(main[:-len('.jsonl')], 'subagents', f'agent-{m[1]}.jsonl'))
                           for c in (s.get('message') or {}).get('content') or [])


def silent(text, main):
    """Which of the two auditors the refusal names were tried on this exact text, with the gate's unchanged brief, and ended with
    no verdict: it could not be started, a check stopped it, or it handed back without one (2026-12-23: the plugin's auditor could
    not be loaded while the plugin was being updated, a check stopped its stand-in, and every reply to Kilian was held). Both are
    needed, so the stand-in is always tried before a reply goes out unreviewed. A pair (card_pair.py) is held when its context or a
    card of it was: no call ever carries the pair's own text."""
    own = (norm(text), *pair_parts(text))
    calls, posts, held, out = {}, {}, False, set()
    for d in _lines(main):
        for b in (d.get('message') or {}).get('content') or []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and b.get('name') in AGENTS: calls[b.get('id')] = b.get('input') or {}
            elif b.get('type') == 'tool_use' and b.get('name') in TOOLS: posts[b.get('id')] = text_of(b['name'], b.get('input'))
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in posts: held = held or bool(b.get('is_error')) and norm(undown(posts[b['tool_use_id']])) in own
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in calls:
                inp, raw = calls[b['tool_use_id']], _flat(b.get('content')); got = _unjson(raw)
                kind = str(inp.get('subagent_type') or STANDIN)
                kind = AUDITOR if kind.endswith(AUDITOR) else kind
                if kind not in (AUDITOR, STANDIN) or f'Audit key: {key(text)}' not in prompt_of(inp) or VERDICT_LINE.search(got): continue
                if NOT_TRIED.search(got[:400]) or STOPPED.match(got) and not held or LAUNCHED.search(raw[:400]) and not handed_back(raw, main): continue
                if any(i is not None and key(text) in prompt_of(i) and i.get('subagent_type') == inp.get('subagent_type') for _, i, _ in events(main)): continue   # its verdict is in its own log
                if qualified(inp, text, main): continue
                out.add(kind)
    return out


def undown(text):
    """The text without the line on reviews it may begin with."""
    return LINE.sub('', text, count=1) if LINE.match(text) else text


def check(tool, inp, path, cwd=None, turn=None):
    head = ('PRE-SEND AUDIT (Kilian 2026-12-20: "prevents any misinformation or anything i have complained about from reaching '
            'me"): ')
    if log_tamper(tool, inp if isinstance(inp, dict) else {}, cwd):
        return head + 'the session record is the auditor\'s ground truth, so nothing in this session may write to it.'
    if tool not in TOOLS + WORDING_ONLY and not unlisted(tool, inp): return None
    text = text_of(tool, inp)
    if undown(text) != text:
        return ('NO LINE ABOUT REVIEWS (Kilian 2026-12-24, on "Not reviewed yet, and a reviewer rejected an earlier draft here": "stop doing that"): '
                'send the same without that line at its start.')
    if not text.strip() or not (needs_audit(tool, text, path) or unlisted(tool, inp)): return None
    if is_chat(tool, text, path): return None
    if tool.endswith('post_message'):  # an unedited stored_answer.py answer that still prints the same: no session wrote a word of it
        got, new = stored_current(text)
        if got == 'pass': return None
        if got == 'changed': return head + f'a stored value changed since this answer was looked up. It now reads as below; post that text unchanged and it goes out with no audit.\n{new}'
    try:
        import card_pair
        together = card_pair.hold(tool, inp, path)
        if not together and card_pair.unread(tool, inp, path): return None
    except Exception: together = None   # a broken card_pair.py holds nothing: each text then needs its own audit, as before
    if together: return together
    v, why = verdicts(path, text, sending=True)
    if v == 'pass' or v != 'fail' and is_answer(tool, text, path, turn): return None
    if outage(text, path): return None
    first, alone = not_logged(tool, text, path, turn) if v != 'fail' else ('', False)
    if alone: return first
    head = first + head
    if full_case(text) is not None: head += FULL_CASE_HOW
    k, how = key(text), HOW.format(here=HERE)
    if v == 'fail': return head + f'the auditor failed this exact text (key {k}). Send its corrected text word for word, or fix what it reported. Any new wording is reviewed beside this rejection. If the rejection was mistaken, have this text reviewed again: ' + how
    try:   # no review of a text that promise_check.py sends back: the review would then have read other words than those that go out
        import promise_check
        if promise_check.look(tool, inp, path)[0]: return head + 'it holds a promise that nothing backs. Send it without that, as the refusal of promise_check.py beside this one shows; this review starts on that text.'
    except Exception: pass
    ready = ready_prompt(tool, inp, text, path)
    if why: head += f'an audit of this text was not counted: {why}. '
    if ready:
        return head + (f'no auditor has passed this exact text (key {k}). Audit prompt ready (built for this exact text): pass '
                       'the lines between the markers unchanged as the prompt of an Agent call with subagent_type '
                       '"thread-guard:pre-send-auditor" (if that agent cannot be loaded: general-purpose with model "sonnet"), then send the text once its report ends "Audit verdict: pass", or on '
                       '"Audit verdict: fail" send its corrected text word for word.\n=== AGENT PROMPT ===\n'
                       f'{ready}\n=== END AGENT PROMPT ===\nIf that audit ends with no verdict, run it once with the other agent named above. If neither gives a verdict, or the agent service '
                       f'fails, the exact text goes out as it is: send it again, with no word about reviews. To build a brief by hand: ' + how)
    return head + f'no auditor has passed this exact text (key {k}). ' + how


# 12-21 (Kilian: "this should be instant btw"): each call in the post -> refusal -> write draft -> build brief -> Agent -> post
# chain cost about 5.5 s of think time (median, measured on the AMAT session), so the refusal names a ready brief and the
# session goes straight to the Agent call. The hook never waits for the build (a hook past its timeout lets the post through,
# and the build scales with the record): a detached child builds it with the same brief(), and always leaves exactly one of
# BRIEF_DIR/<key>-<build>-ready.txt (renamed into place whole) or <key>-ready.failed. Each build has its own file: a file
# rewritten by a later refusal of the text let an old review count as if it had read a rejection made after it. The auditor waits for one of the two; on the
# marker it ends with no verdict line, which counts as no audit, so a lost race or a crashed build is never a fail on the text.


def _draft_of(tool, inp):
    if tool.endswith('post_message') or tool.endswith('edit_message'): return str(inp.get('text') or '')
    if tool.endswith(('request_decision', 'post_widget')): return json.dumps(inp, ensure_ascii=False)
    return json.dumps({'tool': tool, 'input': inp}, ensure_ascii=False)


def ready_paths(k, n=0): return os.path.join(BRIEF_DIR, f'{k}-{n}-ready.txt'), os.path.join(BRIEF_DIR, f'{k}-ready.failed')


def ready_build(draft, log, k, n=0):
    """Child process: write the brief for this draft, or the .failed marker; never neither. A call that is not the hook's own (the
    key of another text, or no record there) leaves nothing: the marker is what lets a post out as "not reviewed"."""
    if key(text_of(*tool_and_input(draft))) != k or not os.path.isfile(log): return
    brief_p, failed = ready_paths(k, n)
    try:
        record_ok(log)
        b = brief(draft, log=log)
        tmp = brief_p + f'.{os.getpid()}.tmp'
        with open(tmp, 'w', encoding='utf-8') as f: f.write(b)
        built_by.record(__file__, b, BRIEF_DIR, log)
        os.replace(tmp, brief_p)
    except BaseException as e:   # a record with nothing in it is the session's to fix (log the wake), so it is no outage
        with open(failed, 'w', encoding='utf-8') as f: f.write('nothing in the session record\n' if isinstance(e, RecordMissing) else CRASHED)


def ready_prompt(tool, inp, text, path):
    """The short Agent prompt for an audit of this exact text, with its brief building in a detached child ('' if it
    cannot be started)."""
    import subprocess
    log = main_log(path)
    if not log or os.environ.get('THREAD_GUARD_DRY'): return ''
    d = _draft_of(tool, inp)
    t_, i_ = tool_and_input(d)
    if norm(d if t_ == 'mcp__hearthbot__post_message' else text_of(t_, i_)) != norm(text): return ''
    k, n = key(text), 'b' + secrets.token_hex(4)  # letters in it: 19 bare digits were masked as a card number in the prompt, and the audit did not count (2026-12-23)
    brief_p, failed = ready_paths(k, n)
    try:
        os.makedirs(BRIEF_DIR, exist_ok=True)
        if os.path.exists(failed): os.remove(failed)  # a marker from an earlier build of this text is not this build's outcome
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__), 'ready-build', log, k, str(n)], stdin=subprocess.PIPE,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        p.stdin.write(d.encode('utf-8')); p.stdin.close()
    except OSError: return ''
    return (f'Audit key: {k}\nAudit brief: {brief_p}\nRead the brief file in full ({READ_ON}) and carry it out exactly; it '
            f'is your whole task. If it is not there yet, Glob {BRIEF_DIR} for "{k}-*ready.*" again until {os.path.basename(brief_p)} '
            f'or {os.path.basename(failed)} exists; on the .failed file reply "brief build failed" and end with no verdict line.')


def main(argv):
    if argv[:1] == ['warm-git'] and len(argv) >= 4:
        warm_git(argv[1], argv[2], argv[3] == '1'); return 0
    if argv[:1] == ['brief'] and len(argv) >= 2:
        a, log = argv[1:], None
        if '--prior' in a: a = a[:a.index('--prior')] + a[a.index('--prior') + 3:]   # dropped: the record supplies every open rejection
        if '--log' in a:
            i = a.index('--log'); log = a[i + 1]; a = a[:i] + a[i + 2:]
        full = '--full' in a; a = [x for x in a if x != '--full']
        notes = open(a[1], encoding='utf-8').read() if len(a) > 1 else ''
        draft = open(a[0], encoding='utf-8').read()
        log = log or newest_log()
        refusals, notes_ = prechecks(draft, log)
        if refusals:
            print('NOT BUILT: these send checks would refuse this draft, so fix it first (no audit is spent on it):\n- ' + '\n- '.join(refusals))
            return 1
        if notes_: print('Notes from the wording checks (fix any that apply before the audit):\n- ' + '\n- '.join(notes_) + '\n', file=sys.stderr)
        try: record_ok(log); b = brief(draft, notes, log)
        except RecordMissing as e:
            print('NOT BUILT: ' + str(e), file=sys.stderr); return 2
        print(b if full else save_brief(b, log)); return 0
    if argv[:1] == ['ready-build'] and len(argv) >= 3:
        ready_build(sys.stdin.buffer.read().decode('utf-8'), argv[1], argv[2], *argv[3:4]); return 0
    if argv[:1] == ['key'] and len(argv) >= 2:
        d = open(argv[1], encoding='utf-8').read()
        try: c = json.loads(d)
        except ValueError: c = None
        if isinstance(c, dict): d = text_of(*tool_and_input(d))
        print(key(d)); return 0
    try: ev = json.load(sys.stdin)
    except ValueError: return 0
    if ev.get('hook_event_name') != 'PreToolUse': return 0
    r = check(str(ev.get('tool_name') or ''), ev.get('tool_input') or {}, ev.get('transcript_path'), ev.get('cwd'), ev.get('prompt_id'))
    if r:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                                 'permissionDecisionReason': r}}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
