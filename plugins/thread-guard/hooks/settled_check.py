#!/usr/bin/env python3
"""A card that asks what Kilian has already settled never reaches him, no reviewer reads it, and he is not told that a choice is coming.

Kilian 2026-12-29, on the card "Merge PR 346, so option readers can work side by side?" (two reviews, about 197,000 tokens): "why the fuck are
you asking me" (cmsg_01HdhANNPxz1f5xqDwR22cfLLgFUzvXQEDjp98MEUTFuk9), "don't let this happen again to the best of your ability"
(cmsg_01HdhANNPxz1f5xqDwR22cfL5GV3sEBhbwCZWaXoTaMHKw), and on a written rule alone: "nope not sufficient". His project instructions: "Never ask
Kilian a question whose likely answer is obvious (fix a bug you found, start the follow-up work, merge a passing PR you were asked to make, apply
a fix he asked for). Do it and say in one line what you did. Ask only when the choice changes method, live numbers in a way he hasn't chosen, or
deletes data." It replaces "that's supposed to be a card btw" (2026-12-16), on a text that asked him to merge.

settled(card) reads the card alone and gives:
  merge     its question, or the option it leads with, is to merge a pull request;
  fix       its question is whether to fix a fault or apply a fix, with one way to do it on offer;
  followup  its question is whether to do follow-up work, or work the card itself says he asked for or approved, with one way on offer.
'' for everything else, and for each of these when his() finds what stays his: a method or live number it changes, data it deletes, what
leaves the project or costs money, the permission rules of auto mode, and work he stopped or paused.
  blocked   it asks him to allow a step that was refused, without naming auto mode. A deny rule in settings.json is not lifted by his tap, so the command is
            what changes; on 2026-12-29 Alphabet, the last of his twelve picks, stood still for four hours on such a card ("how the fuck was my request
            unclear in any way", cmsg_01HdhANNPxz1f5xqDwR22cfLJxQgjNXqbCAHEqAyRdHQBQ). Only auto mode takes his word for a yes: a card on its block, which gives
            its reason, goes out once the coordinator has been asked.
A refusal here is never a way past a block by auto mode: it says to ask the coordinator for his messages, then to tell him in one line.
run.py runs this check before the others and starts none of them when it refuses. card_pair.py asks it before it builds a review.
Tests: python3 plugins/thread-guard/hooks/test_settled_check.py
"""
import json, re, sys

I = re.I
CARDS = ('mcp__hearthbot__request_decision', 'mcp__hearthbot__ask_decision')
POSTS = ('mcp__hearthbot__post_message', 'mcp__hearthbot__edit_message', 'mcp__hearthbot__post_widget')
LEAD = r"^\W*(?:(?:card\s*)?\w{1,2}\s*[.:)]\s+)?(?:(?:let me|may i|can i|could i|should (?:i|we)|shall (?:i|we)|do i|ok(?:ay)? (?:to|if i)|want me to|yes|go ahead(?: and)?|now|i'?ll|(?:can|could|will|would) you|please)\b[\s,:]*)*"
MERGE = re.compile(LEAD + r'(?:squash[- ]and[- ])?merge\b', I)
PULL = re.compile(r'\bPRs?\b|\bpull requests?\b|#\d+|\b(?:into|to) (?:the )?main\b|\bGitHub\b|\bbranch\b|\bCI\b|\bmerge[- ]gate\b|\btests? (?:run )?pass|\bchecks? pass', I)
FIX = re.compile(LEAD + r'(?:fix|repair|correct|patch|apply (?:the|this|that|a|my|your) (?:\w+[- ]){0,3}fix(?:es)?)\b', I)
FOLLOW = re.compile(LEAD + r'(?:start|do|begin|run|build|make|add|finish|continue|carry on with|go on with|take on|open)\b.{0,40}?\b(?:follow[- ]?ups?(?: work| steps?)?|next steps?|remaining steps?|rest of the (?:work|fix|steps?))\b', I)
STEP = re.compile(LEAD + r'(?:start|do|begin|run|build|make|add|finish|continue|carry on|go on|apply|ship|turn on|commit|save|push|open|update|write|put)\b', I)
ASKED = re.compile(r"\b(?:it'?s|this is|that'?s)? ?what you asked for\b|\byou(?:'ve| have)? (?:already )?(?:asked (?:for|me)|approved|ordered|told me to|said to)\b|\byour standing (?:rule|instruction|order)\b|\balready approved\b", I)
ALLOW = re.compile(LEAD + r'(?:allow|approve|permit|authori[sz]e|unblock|grant|let|retry)\b', I)
AUTO = re.compile(r'\bauto[- ]mode\b', I)
BLOCKED = re.compile(r'\bauto[- ]mode\b|\bpermission (?:check|settings?|system|rules?)\b|\b(?:blocked|refused|denied)\b', I)
NOT_DO = re.compile(r"^\W*(?:leave|don'?t|do not|no|not|stop|end|pause|wait|later|skip|cancel|drop|hold|keep|close|decline|never|nothing|i'?ll review)\b", I)
EITHER = re.compile(r"\b(?:how|which|what)\b|\bor\b(?! (?:not|no|leave|wait|later|hold|skip|don't|after|at the next)\b)", I)

# What stays his (his instructions: "changes method, live numbers in a way he hasn't chosen, or deletes data"; CLAUDE.md: outside the project, real money)
NOT = r"\b(?:no|not|never|nothing|none|neither|without|unchanged|isn't|doesn't|don't|won't|didn't|cannot|can't)\b"
LIVE = (r'(?:(?:research |price |live )?targets?|live numbers?|live models?|weights?|sizing|trades?|positions?|forecasts?|methods?|multiples?|penalt(?:y|ies)|caps?|reserves?|floors?|limits?|stop[- ]loss(?:es)?|'
        r'take[- ]profits?|valuations?|growth|margins?|revenues?|eps|discount|yields?|volatility)\b(?!\s+(?:pages?|checks?|scripts?|tools?|code|tests?|files?|readers?|labels?))')
MOVES = re.compile(r'\b(?:chang(?:e|es|ing)|mov(?:e|es|ing)|rais(?:e|es|ing)|lower(?:s|ing)?|cuts?|cutting|increas(?:e|es|ing)|reduc(?:e|es|ing)|switch(?:es|ing)?|replac(?:e|es|ing)|sets?|re-?weights?|doubl(?:e|es)|halv(?:e|es))\s+'
                   r'(?!time\b)(?:(?!time\b|speed\b|page\b|checks?\b|script\b|tokens?\b|how\b)[\w\'’-]+\s+){0,3}?' + LIVE + r'|\b' + LIVE + r'\s+(?:\w+\s+)?(?:chang|mov|ris|fall|drop|go)(?:e?s)?\b(?=\s|[.,;:])', I)
MODEL = re.compile(r'\b' + LIVE, I)
MOVE = re.compile(r'(?<![\d.])(?!0(?:\.0+)?\s?%)[+\-−]?\d[\d.,]*\s?%|\$\s?\d')
DELETES = re.compile(r'\b(?:delet(?:e|es|ing)|eras(?:e|es|ing)|purg(?:e|es|ing)|wip(?:e|es|ing)|discards?|overwrit(?:e|es|ing)|remov(?:e|es|ing)|drops?)\s+(?:[\w\'’-]+\s+){0,4}?'
                     r'(?:data|forecasts?|scor(?:es?|ing)|history|records?|logs?|runs?|trades?|results?|alternatives|backups?|snapshots?)\b(?!\s+(?:check|test|page|script|code))', I)
OUTSIDE = re.compile(r'\boutside (?:of )?(?:the|this) project\b|\breal money\b|\bmake\w* (?:it |this |the \w+ )?public\b|\be-?mails? (?:to|him|her|them)\b|\b(?:costs?|pay|spend)\s+\$', I)
RULES = re.compile(r"\bCLAUDE\.md\b|\bsettings\.json\b|\b(?:deny|allow|permission|auto[- ]mode) (?:rules?|lists?|settings)\b", I)
STOPPED = re.compile(r"\byou(?:'ve| have)? (?:\w+ )?(?:stopped|paused|put on hold)\b|\b(?:your|the) (?:\w+ \d+ )?(?:pause|stop|hold)\b|\bfull (?:research|run)\b|\bforecaster", I)


def his(card):
    """What in this card is his to decide, in the words of his instructions; '' when nothing is."""
    parts = [str(card.get(k) or '') for k in ('question', 'reason')] + [f'{o.get("label") or ""}. {o.get("consequence") or ""}' for o in options(card)]
    for s in (s for p in parts for s in re.split(r'(?<=[.!?;])\s+|\n', p.replace('’', "'"))):
        if STOPPED.search(s): return 'work he stopped'
        if RULES.search(s) and not BLOCKED.search(RULES.sub(' ', s)): return 'the permission rules'
        if OUTSIDE.search(s) and not re.search(NOT, s, I): return 'what leaves the project or costs money'
        if DELETES.search(s) and not re.search(NOT, s, I): return 'data'
        if (MOVES.search(s) or MODEL.search(s) and MOVE.search(s)) and not re.search(NOT, s, I): return 'a method or a live number'
    return ''


def options(card): return [o for o in (card or {}).get('options') or [] if isinstance(o, dict)]


def settled(card):
    """'merge', 'fix', 'followup' or 'blocked' when he has settled what this card asks; ''."""
    if not isinstance(card, dict): return ''
    ask, labels = str(card.get('question') or '').replace('’', "'"), [str(o.get('label') or '').replace('’', "'") for o in options(card)]
    words = '\n'.join([ask, str(card.get('reason') or '')] + [f'{o.get("label")}: {o.get("consequence") or ""}' for o in options(card)]).replace('’', "'")
    if ALLOW.search(ask) and BLOCKED.search(words) and not AUTO.search(words) and not RULES.search(ask) and his(card) not in ('data', 'what leaves the project or costs money'): return 'blocked'
    ways = [l for l in labels if not NOT_DO.search(l)]
    kind = ''
    if (MERGE.search(ask) or any(MERGE.search(l) and PULL.search(l) for l in ways[:1])) and PULL.search(words): kind = 'merge'
    elif len(ways) > 1 or len(labels) < 2 or EITHER.search(ask): return ''   # two ways to do it: a choice of how
    elif FIX.search(ask): kind = 'fix'
    elif FOLLOW.search(ask) or STEP.search(ask) and ASKED.search(f'{ask} {card.get("reason") or ""}'.replace('’', "'")): kind = 'followup'
    if not kind or kind != 'merge' and BLOCKED.search(words): return ''
    return '' if his(card) else kind


def cards_in(tool, inp):
    """The cards this call puts to him: itself, a widget with buttons, or a message that sets out a card's options ('**Label**: ...' with "Pick if:" or "Recommended:")."""
    if tool in CARDS: return [inp]
    if tool.endswith('post_widget'):
        found = {'head': [], 'button': []}
        def walk(x):
            for v in x.values() if isinstance(x, dict) else x if isinstance(x, list) else (): walk(v)
            if isinstance(x, dict) and x.get('type') in ('header', 'section'): found['head'].append(str(x.get('text') or ''))
            if isinstance(x, dict) and x.get('type') == 'button': found['button'].append(str(x.get('label') or ''))
        walk(inp)
        return [{'question': found['head'][0], 'reason': ' '.join(found['head'][1:]), 'options': [{'label': b} for b in found['button']]}] if found['head'] and found['button'] else []
    text = str(inp.get('text') or '')
    opts = re.findall(r'^\W*\*\*([^*\n]+?):?\*\*:?\s*(.*)$', text, re.M)
    if not re.search(r'\bPick if:|^\W*Recommended:', text, re.M) or len(opts) < 2: return []
    return [{'question': '', 'reason': re.sub(r'^\W*\*\*.*$', '', text, flags=re.M), 'options': [{'label': a, 'consequence': b} for a, b in opts]}]


DO = {'merge': ('to merge a pull request', 'Merge it now, once its checks are green (gh api -X PUT repos/OWNER/NAME/pulls/N/merge). A red check is yours to fix first, not his to weigh.'),
      'fix': ('to fix a fault', 'Fix it now.'),
      'followup': ('to go on with work he asked for', 'Do it now; work outside this thread\'s ask goes to the coordinator for a new thread.')}
HEAD = 'SETTLED: '
REFUSED = (f'{HEAD}this asks Kilian to allow a step that was refused. Work he ordered needs no second yes, so it does not go to him. On such a card, 2026-12-29: "how the fuck was my request unclear in any way".\n'
           'DO THIS INSTEAD: find what refused it. "Permission to use Bash with command ..." is a deny rule in .claude/settings.json: no yes from him lifts it, the command has to change. This names the rule and the way on, and runs nothing: '
           'python3 /root/.claude/plugins/synced/*/thread-guard*/hooks/deny_rule_check.py why FILE_WITH_THE_COMMAND\n'
           'A long command that writes a script: save the script with the Write tool, then run it in a short call.\n'
           'A refusal by the auto mode classifier says so and gives its reason. Then ask the coordinator (message_coordinator) for his messages on this work and try the same step once more. If it is still blocked and the work can\'t go on '
           'without it, the card may go: it names auto mode, the reason it gave, and the exact step.')


def words(kind):
    if kind == 'blocked': return REFUSED
    what, do = DO[kind]
    return (f'{HEAD}this asks Kilian whether {what}, which he has settled, so it does not go to him, and nothing about it is reviewed. His project instructions: "Never ask Kilian a question whose likely answer is '
            'obvious (fix a bug you found, start the follow-up work, merge a passing PR you were asked to make, apply a fix he asked for). Do it and say in one line what you did." On such a card, 2026-12-29: '
            f'"why the fuck are you asking me".\nDO THIS INSTEAD: {do} Then say in one line what you did. Don\'t ask it in other words, and don\'t tell him that a choice is coming.\n'
            'IF AUTO MODE BLOCKED THE STEP: the block stands, so never look for another way to do it. Ask the coordinator (message_coordinator) for his earlier messages about this work, naming the step and its target. If it attaches '
            'them, try the same step once more. If it is still blocked, tell him in one line of a plain message what is blocked and what it needs, with no options, and go on with the rest.\n'
            'STILL A CARD: a choice that changes a method, changes live numbers in a way he hasn\'t chosen, or deletes data. If that is true here, say on the card what changes and by how much; never write it to get past this.')


def refusal(tool, inp):
    """What to say to this call, or ''."""
    if tool not in CARDS + POSTS or not isinstance(inp, dict): return ''
    kind = next((k for k in map(settled, cards_in(tool, inp)) if k), '')
    return words(kind) if kind else ''


def main():
    try: ev = json.load(sys.stdin)
    except ValueError: return
    if ev.get('hook_event_name') not in (None, 'PreToolUse') or ev.get('agent_id'): return
    why = refusal(str(ev.get('tool_name') or ''), ev.get('tool_input'))
    if why: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': why}}))


if __name__ == '__main__': main()
