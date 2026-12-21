#!/usr/bin/env python3
"""A "can't" must have been tried (Kilian 2026-12-17, on "'Can't be designed out' should have meant someone actually tried, and
it didn't": "fix"). A sentence claiming something can't be done, fixed, solved, prevented or designed out, in any post, card,
checklist, doc, hand-off, relay or PR description, passes only when
  1. the same text has a "Tried:" part naming the approaches tried and the evidence each failed, and
  2. an independent reviewer tried and failed in this session on that exact claim: an Agent call whose prompt states the
     problem without the conclusion (no can't claim of its own) and carries the line "Claim key: <key>", the key of the exact
     claim sentence (`python3 cant_check.py key "<sentence>"`), and whose report ends "Reviewer verdict: no way found".
     The key ties the reviewer to the claim exactly without handing it the conclusion; no word matching (Kilian 2026-12-17
     "no" to matching a reviewer to a claim by shared wording).
A reviewer on that claim that reports "Reviewer verdict: way found" refuses it: build what it found instead.
A "can't" is judged on its own clause, and is no such claim when
  - it withholds consent: "can't be closed as withdrawn without his own words", "until Kilian approves". The act is possible;
    someone has to allow it (2026-12-21 false block). A person or reviewer who does the work ("without a reviewer reading every
    command", "unless Kilian answers each case") is a means, so that stays a claim; so do outcomes nobody can permit (prevent,
    automate, enforce, detect ...);
  - it reports a rule ("the rule says a frozen model can't be rebuilt");
  - it is a condition, not a statement ("refuses when it cannot confirm the book").
Kilian's cited words, quoted text and code are skipped; so are sentences that describe this rule. Used by wording_check
(posts, cards, checklists, docs) and weak_spot_check (hand-offs, relays, PR descriptions). No override.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_cant_check.py
"""
import json, os, re
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass  # a copy of this one file alone (tests)

I = re.I
CANT_DO = re.compile(
    r"\b(?:can't|cannot|can not|couldn't|could not|no way to|impossible to|unable to)\b[^.\n]{0,60}?\b(?:be\s+)?"
    r"(?:design(?:ed)? (?:it |this |that )?out|fix|solv|remov|prevent|automat|enforc|close|avoid|work(?:ed)? around|eliminat|"
    r"guarantee|made (?:safe|unforgeable|tamper)|be done|be built|build(?!s?\s+up\b)|confirm|verif|detect|distinguish|catch|tell\b[^.\n]{0,50}\b(?:from|apart))\w*"
    r"|\bunavoidable\b|\binherent(?:ly)?\b|\bnot (?:fixable|solvable|preventable|removable|designable)\b"
    r"|\bno (?:\w+ )?(?:check|code|hook|rule|design|fix) (?:can|could|would) (?:ever )?(?:fix|stop|prevent|catch|tell|close|solve|remove)", I)
RULE_TALK = re.compile(r"\b(?:claims?|reason|why|whether|unless)\b[^.\n]{0,40}?\b(?:can't|cannot|impossible|no way|unavoidable)\b", I)  # "refused unless it says why it can't ..."
CHECK_TALK = re.compile(r"\b(?:refus\w*|rule|check|hook|blocked|unless)\b", I)
TRIED = re.compile(r"\b(?:Tried|Approaches tried|What I tried)\s*:\s*(.{20,})", I | re.S)
EVIDENCE = re.compile(r"\b(?:because|since|fail\w*|broke|refus\w*|showed|found|returned|so |test\w*|ran|probe\w*|denied|allowed)\b", I)
PAST = re.compile(r"\b(?:before this|before (?:the|that|this) (?:fix|change|update)|previously|used to|until now|no longer|"
                  r"was not able|were not able)\b", I)
VERDICT = re.compile(r"Reviewer verdict:\s*(no way found|way found)", I)
REVIEW_REPORT = re.compile(r"^\W*(?:the|an|our|a|each)\s+(?:independent\s+|first\s+|second\s+)?reviewers?\s+(?:found|could not find|"
                           r"couldn't find|did not find|didn't find)\b", I)
KEY_LINE = re.compile(r'Claim key:\s*([0-9a-f]{12})\b', I)


def _strip(raw):
    t = (raw or '').replace('\u2019', "'").replace('\u2018', "'").replace('\u201c', '"').replace('\u201d', '"')
    t = re.sub(r'```.*?```', ' ', t, flags=re.S)
    t = re.sub(r'<cited\b.*?</cited>', ' ', t, flags=re.S)
    t = re.sub(r'`[^`\n]*`', ' ', t)
    t = re.sub(r'"[^"\n]{3,}"', ' ', t)   # quoted words (Kilian's, a check's message) are not the writer's claim
    return t


CAN_VERB = re.compile(r"\b(?:can't|cannot|can not)\s+(?:\w+\s+){0,2}?(confirm|verif|detect|distinguish|catch|tell|see|check)\w*", I)


# 12-17 replay review: "The run history can't tell the old and new scripts apart" says what existing records show, not that a
# fix or design can't be built. Only when a record is the subject and no fix/design word is in the sentence.
RECORD_SUBJ = re.compile(r"^(?![^.]*\b(?:fix|design|built?|automat|prevent|remov|check|hook|rule)\w*)\W*(?:the|its|this|that|our)\s+"
                         r"(?:\w+\s+){0,2}?(?:history|log|logs|records?|data|timestamps?)\s+(?:alone\s+)?(?:can't|cannot|can not)\s+(?:tell|show|distinguish|separate|say)\b", I)


# What withholds an act is consent: someone's yes to that one act. Consent words, a person's own words or pick on it, or a
# person who says yes. "each"/"every" makes it work done per item, not a yes.
WHO = r"(?:Kilian|he|she|they|you|the (?:owner|user|reviewer|auditor)|a reviewer|an auditor)"
WHOSE = r"(?:Kilian's|his|her|their|your|the (?:owner|user|reviewer|auditor)'s)"
CONSENT = re.compile(
    r"\b(?:without|unless|until|before|except (?:with|by|on|after))\s+(?:"
    r"(?:(?:" + WHOSE + r"|an?|the|any|explicit|written|prior|first)\s+){0,3}(?:approval|permission|go[- ]ahead|consent|sign[- ]?off|say[- ]so|okay|ok)\b(?!\s+(?!(?:of|from|on|for|by|in|to|at|and|or|first|yet|here|before|after|as|is|was|when|through|via)\b)\w)"
    r"|" + WHOSE + r"\s+(?:(?:own|explicit|written|clear|recorded)\s+){0,2}(?:words?|yes|pick|tap)\b"
    r"|" + WHO + r"\s+(?:has\s+|have\s+)?(?:first\s+)?(?:approv|agree|consent|okay|ok'?s|sign(?:s|ed)? off|sa(?:ys|y|id) (?:so|yes)|allow|permit|pass(?:es|ed)\b|tap|pick)\w*"
    r"|(?:it|that|this|they)(?:'s| is| has been| are| have been)\s+(?:approved|allowed|permitted|signed off)\b)", I)
PER_ITEM = re.compile(r"\b(?:each|every|all|one by one|per)\b", I)
# acts someone can be allowed to do; nobody can permit an outcome (prevent, automate, guarantee) or a piece of knowledge
ACT = re.compile(r"\b(?:fix|remov|clos|be done|be built|build)\w*\Z", I)
RULE_SAYS = re.compile(r"\b(?:the|his|Kilian's|a|this|that|our)\s+rules?\s+(?:(?:says?|states?)(?:\s+that)?|is\s+that)\s+([^;\n]*)\Z|\bby rule,?\s+([^;\n]*)\Z", I)
# the words from an if / when / whenever / whether to its can't, with no clause end between
CONDITION = re.compile(r"\b(?:if|when|whenever|whether)\s+([^,;:()]*)\Z", I)
OPENS = {'the', 'a', 'an', 'this', 'that', 'these', 'those', 'its', 'his', 'her', 'their', 'our', 'your', 'my', 'any', 'no', 'each', 'every',
         'it', 'they', 'we', 'you', 'he', 'she', 'i', 'there', 'nothing', 'nobody', 'someone', 'something'}  # words a new subject starts with
VERBS = {'is', 'are', 'was', 'were', 'be', 'been', 'has', 'have', 'had', 'do', 'does', 'did', 'will', 'would', 'can', 'could', 'may', 'might', 'must', 'should'}
# inside one noun phrase only the last noun is plural ("the latest broker targets"): an earlier word in -s is a plural subject
# or a verb, so a clause of its own ("posts collide duplicates"). These end in -s and are singular or modify a noun:
NOT_PLURAL = re.compile(r"(?:ss|us|is|'s|\b(?:earnings|sales|news|series|gas))\Z", I)
# "there are times when it can't be prevented": the main clause says such times exist, so its "when" clause is a statement
EXISTS = re.compile(r"\bthere(?:'s|\s+(?:is|are|was|were|will be|comes?|remains?|exists?))\b[^,;:]*\Z", I)
WEAK_SPOT = re.compile(r"\b(?:tell|distinguish|detect|catch)\w*", I)
CLAUSE = re.compile(r"[,;:()]|\s(?:and|but|because|since|so|while|though|although|or)\s", I)


def _condition(sent, m):
    """Is this can't the verb of an if / when clause, so that the sentence does not say it is so? What stands between the opener
    and the can't must be one subject, however long: a second subject, a verb or a conjunction in it means the can't belongs to
    another clause ("if posts collide this can't be prevented"). A clause that opens the sentence must end in a comma after its
    can't, with the main clause behind it."""
    c = CONDITION.search(sent[:m.start()])
    if not c or WEAK_SPOT.search(m.group(0)): return False
    words = [w.strip("()\"'") for w in c.group(1).split()]
    if not words or CLAUSE.search(' ' + ' '.join(words) + ' '): return False
    if any(w.lower() in OPENS for w in words[1:]) or any(w.lower() in VERBS for w in words): return False
    if any(re.search(r's\Z', w, I) and not NOT_PLURAL.search(w) for w in words[:-1] if w.lower() not in OPENS): return False
    if any(re.search(r'\w{2}ed\Z', w) and v[:1].isupper() for v, w in zip(words, words[1:-1])): return False  # "Kilian replied late duplicates"
    if EXISTS.search(sent[:c.start()]): return False
    lead = re.split(r"[,;:]", sent[:c.start()])[-1].strip(' -*\u2713\u2731\u25cb')
    if lead.lower() == 'even': return False
    return bool(lead) or ',' in sent[m.end():]


def _asserted(sent, m):
    """Does this can't say there is no way, rather than who must allow it, what a rule says, or under what condition?"""
    before, act = sent[:m.start()], m.group(0)
    r = RULE_SAYS.search(before)  # only what the rule itself says: no new clause between "says" and the can't
    if r and not CLAUSE.search(' ' + (r.group(1) or r.group(2) or '') + ' '): return False
    if _condition(sent, m): return False
    if not ACT.search(act): return True
    end = CLAUSE.search(sent, m.end())
    clause = sent[m.end():end.start() if end else len(sent)]
    c = CONSENT.search(clause)
    if c and re.search(r'\b(?:that|which|who)\s', clause[:c.start()], I): return True  # "a hook that runs before you tap": when, not who allows it
    if not c:  # the condition first: "Until he approves, the card can't be closed"
        front = before[:-1 - len(re.split(r",", before)[-1])] if ',' in before else ''
        lead = re.split(r"[.;:]|,", front)[-1]
        c = CONSENT.match(lead.strip()); clause = lead.strip()
    return not c or bool(PER_ITEM.search(clause[c.start():]))


def _scope(prev, sent):
    """A can't-sentence that sets the limit of what a check is built to verify, right after saying what it can verify with the
    same verb ("It can confirm a figure came from a computation. It can't confirm arithmetic done in someone's head"), states
    the design's scope, not a defect claimed to be unfixable (12-17 replay review)."""
    m = CAN_VERB.search(sent)
    if not m: return False
    both = prev + ' ' + sent[:m.start()]
    return bool(re.search(r"\bcan\s+(?:\w+\s+){0,2}?" + m.group(1), both, I))


def claims(raw):
    out = []
    sents = re.split(r'(?<=[.!?;])\s+|\n', _strip(raw))
    for k, sent in enumerate(sents):
        ms = list(CANT_DO.finditer(sent))
        if not ms: continue
        if not any(_asserted(sent, m) for m in ms): continue
        if _scope(sents[k - 1] if k else '', sent): continue
        if RECORD_SUBJ.search(sent): continue
        if RULE_TALK.search(sent) and CHECK_TALK.search(sent): continue   # describes this rule
        if VERDICT.search(sent): continue
        if PAST.search(sent): continue   # how things were before a fix, not a claim about now
        out.append(sent.strip())
    return out


def key(sentence):
    """The exact claim's key: sha256 of the sentence, lower-cased, spaces collapsed, end punctuation dropped (12 hex)."""
    import hashlib
    t = re.sub(r'\s+', ' ', _strip(sentence)).strip().lower().rstrip('.!?; ')
    return hashlib.sha256(t.encode()).hexdigest()[:12]


def _lines(path):
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                try: yield json.loads(line)
                except ValueError: continue
    except OSError: return


def reviewers(path):
    """[(prompt, verdict)] for every Agent call in this session whose report carries a reviewer verdict."""
    if not path: return []
    main = path.split('/subagents/')[0]
    main = main if main.endswith('.jsonl') else main + '.jsonl'
    sub = main[:-len('.jsonl')] + '/subagents'
    prompts, ids = {}, {}
    for d in _lines(main):
        for b in (d.get('message') or {}).get('content') or []:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use' and b.get('name') in ('Agent', 'Task'):
                inp = b.get('input') or {}
                prompts[b.get('id')] = f"{inp.get('description') or ''}\n{inp.get('prompt') or ''}"
            elif b.get('type') == 'tool_result' and b.get('tool_use_id') in prompts:
                m = re.search(r'agentId\W+(\w+)', str(b.get('content')))
                if m: ids[m.group(1)] = b.get('tool_use_id')
    out = []
    for aid, uid in ids.items():
        verdict = None
        for d in _lines(os.path.join(sub, f'agent-{aid}.jsonl')):
            if d.get('type') != 'assistant': continue
            for b in (d.get('message') or {}).get('content') or []:
                if not isinstance(b, dict): continue
                txt = b.get('text') if b.get('type') == 'text' else json.dumps(b.get('input') or {}) if b.get('type') == 'tool_use' else ''
                for m in VERDICT.finditer(txt or ''): verdict = m.group(1).lower()
        if verdict: out.append((prompts[uid], verdict))
    return out


def independent(prompt):
    """The prompt gives the problem, not the conclusion: no can't claim outside the line that asks for the verdict."""
    body = '\n'.join(l for l in prompt.split('\n') if 'verdict' not in l.lower())
    return not claims(body)


HOW = ('Before saying it can\'t be done, have someone independent try: start an Agent (run_in_background) whose prompt states '
       'the problem and the goal, without saying or hinting that it can\'t be done, carries the line "Claim key: <the key '
       'above>" for the exact claim sentence, and asks it to end '
       'with "Reviewer verdict: way found: <how>" or "Reviewer verdict: no way found". If it finds a way, build that. If not, '
       'keep the claim and add a "Tried:" part naming each approach tried and the evidence it failed.')


def problems(raw, path=None):
    cs = claims(raw)
    if not cs: return []
    revs = reviewers(path)
    tried = TRIED.search(_strip(raw))
    out = []
    ok_tried = bool(tried and len(tried.group(1).split()) >= 6 and EVIDENCE.search(tried.group(1)))
    for c in cs:
        k = key(c)
        mine = [(p, v) for p, v in revs if k in KEY_LINE.findall(p)]
        if any(v == 'way found' for p, v in mine):
            out.append(f'{c[:140]!r} (claim key {k}): its reviewer found a way; build it instead of reporting it can\'t be done')
        elif REVIEW_REPORT.search(c):
            # relays a reviewer's finding: passes only for the reviewer whose brief carries this exact sentence's claim key
            # (coordinator 12-17: no "any reviewer in the session" pass), and it names what was tried like any other claim
            if not any(v == 'no way found' and independent(p) for p, v in mine):
                out.append(f'{c[:140]!r} (claim key {k}): it relays a reviewer\'s finding, but no independent reviewer briefed '
                           'with this exact sentence\'s claim key found no way in this session')
            elif not ok_tried:   # rule 62: every can't claim names what was tried, a relayed finding too (12-17 review)
                out.append(f'{c[:140]!r} (claim key {k}): no "Tried:" part naming the approaches tried and the evidence each failed')
        elif not ok_tried:
            out.append(f'{c[:140]!r} (claim key {k}): no "Tried:" part naming the approaches tried and the evidence each failed')
        elif not any(v == 'no way found' and independent(p) for p, v in mine):
            out.append(f'{c[:140]!r} (claim key {k}): no independent reviewer briefed with this claim key has tried and failed in this session')
    return out


def message(raw, path=None):
    p = problems(raw, path)
    if not p: return None
    return ('UNTESTED CAN\'T (Kilian 2026-12-17: "\'Can\'t be designed out\' should have meant someone actually tried, and it '
            'didn\'t. fix"; RULES 62: "Any claim that something can\'t be done, fixed or designed out, in any post ... names '
            'what was tried and the evidence each approach failed"): ' + '; '.join(p[:3]) + '. ' + HOW + ' No override.')


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == 'key': print(key(' '.join(sys.argv[2:])))
    else: print(__doc__)
