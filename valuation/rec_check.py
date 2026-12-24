#!/usr/bin/env python3
"""RULES 53: a recommendation is an evidence-based call, never a default to a prior pick, and it does not flip on a question.

Kilian 2026-12-14 (DY shares card: the thread recommended an option because it had been picked on 11-25, then switched when he
asked why): "Your recommendations have to be actual recommendations ... they need to stop ever being stuff where it's like, if
I ask you one question, you change your mind, or you just default to my original pick instead of doing the evidence-based
thing ... enforce it in code however you need to do it."

Text checks used by the thread-guard plugin hook (hooks/rec_check.py, on every card and message) and judgment_check.py (cards):
  prior_pick(text)        phrases that justify a recommendation by an earlier pick or decision (Kilian's, a thread's, "the
                          booked one") or by deferring to it, instead of by the evidence,
  reason_problems(reason, valuation)
                          a card's recommendation reason must name the evidence that makes the option win and, on a
                          valuation card, its sizing (the option's % effect or research target (12m)); none of prior_pick(),
  rec_sentences(text)     the sentences of a message that state a recommendation,
  recommended_label(sentence, labels)
                          which option label a recommendation sentence recommends (the first label named after the verb),
  new_evidence(text, old) True when the text has a "New evidence:" line naming a source or figure absent from `old` (the text
                          the earlier recommendation stood on): a link, a project file, or a sized figure. A changed
                          recommendation without one is refused: a question from Kilian is not new evidence.
Tests: python3 valuation/test_rec_check.py
"""
import re, sys

_D = r'(?:\d{1,2}[-/]\d{1,2}|20\d\d-\d\d-\d\d|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2})'
_WHO = r'(?:you|kilian|he|we|i|the thread|this thread|an earlier thread|the last round|the base round)'
_PICK = r'(?:pick|choice|decision|tap|call|card answer|answer|selection)'
_PHRASE = '|'.join([  # an earlier pick or decision, or the value booked now
    r'\b' + _WHO + r'\s+(?:already\s+|had\s+|have\s+|has\s+)?(?:picked|chose|chosen|tapped|decided|approved|went with|selected|booked)\b'
    r'[^.;\n]{0,40}?(?:\b(?:on|in)\s+' + _D + r'|\b(?:earlier|before|previously|originally|last (?:time|round|week|update))\b)',
    r'\b(?:your|his|kilian\'?s|our|my|the|that|this)\s+(?:earlier|prior|previous|original|old|last|existing|standing|' + _D + r')\s+' + _PICK + r's?\b',
    r'\b(?:prior|previous|earlier|original|existing|standing)\s+' + _PICK + r's?\b',
    r'\b(?:already|previously)\s+(?:picked|chosen|decided|approved|tapped|selected)\b',
    r'\b(?:that|your|his|kilian\'?s)\s+' + _PICK + r'\b',
    r'\bwhat(?:\'s| is| was)\s+(?:already\s+)?(?:booked|picked|chosen|decided)\b',
    r'\bthe\s+(?:booked|current|existing)\s+(?:one|option|value|figure|pick)\b',
])
_JUSTIFY = (r'\b(?:because(?: of)?|since|given|per|following|matches|matching|keeps|keeping|to keep|to match|based on|'
            r'consistent with|in line with|aligned with|defer(?:s|red|ring)? to|stick(?:s|ing)? with|stay(?:s|ing)? with)\b')
PRIOR = re.compile('|'.join([
    _JUSTIFY + r'[^.;\n]{0,25}?(?:' + _PHRASE + r')',             # "because you picked it on 11-25", "keeps your earlier pick"
    r'(?:' + _PHRASE + r')[^.;\n]{0,40}?(?:,\s*so\b|\bso\s+i\b|\bhence\b|\btherefore\b|\bthus\b)',  # "Kilian already picked X, so ..."
    r'\b(?:defer|deferred|deferring|defers)\s+to\b',                # deferring to any pick
    r'\bas\s+(?:you|kilian|he|we)\s+(?:already\s+)?(?:picked|chose|decided|tapped|approved)\b',
    r'\b(?:same|unchanged)\s+(?:as|from)\s+(?:last|before|the (?:earlier|last|prior|previous))\b',
]), re.I)

REC = re.compile(r'\brecommend(?:s|ed|ing|ation)?\b|\b(?:i\'?d|i would|i)\s+(?:still\s+|now\s+|rather\s+)?(?:suggest|go with|pick|choose|back)\b'
                 r'|\bmy\s+(?:pick|vote|call|lean)\b', re.I)
SIZED = re.compile(r'[+\-−]?\d+(?:\.\d+)?\s?%|\$\s?\d|\b\d+\.\d+\b|\b\d+\s?bps?\b|\b\d+(?:\.\d+)?x\b', re.I)
URL = re.compile(r'https?://[^\s)\]>]+')
FILE = re.compile(r'[\w.\-]*(?:/[\w.\-]+)+\.(?:py|jsonl?|md|html|csv|xlsx|txt|pdf)\b')
EVIDENCE = re.compile(r'https?://|\b(?:10-?[KQ]|8-?K|filing|filed|guide[sd]?|guidance|transcript|call|consensus|street|quarters?|'
                      r'Q[1-4]|FY\s?\d{2,4}|history|historical|fit|backlog|orders?|contracts?|release|source[sd]?|data|reports?|'
                      r'survey|peers?|price[sd]?|trend|run[- ]rate|margin|revenue|eps|capex|share|customers?|management|cfo|ceo|'
                      r'sized|sizing|effect|target|evidence|tests?|backtest|study|ic\b|hit rate|error|returns?)\b'
                      # a dated past event (12-17 false block: "the Dec 15 fallback to an older model set")
                      r'|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}\b|\b20\d\d-\d\d-\d\d\b'
                      r'|\b(?:since|on|from|after|before)\s+\d{1,2}-\d{2}\b'
                      # an observed time or record (12-17 false block: "the 2:25 and 2:55 PM ET runs started at the old timer's exact second")
                      r'|\b\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM)\b|\b(?:logs?|logged|records?|recorded|timestamps?|run history|observed|measured)\b', re.I)
NEWEV = re.compile(r'\bnew\s+(?:evidence|source|sizing|data)\s*[:\-–—]\s*([^\n]+)', re.I)


def prior_pick(text):
    """Phrases in `text` that rest a recommendation on an earlier pick or on deferring to one."""
    return list(dict.fromkeys(m.group(0).strip() for m in PRIOR.finditer(text or '')))


def reason_problems(reason, valuation=True):
    """Problems of a card's recommendation reason ([] = fine)."""
    r = (reason or '').strip()
    P = []
    if not re.search(r'[A-Za-z]{2,}', r):
        return ['the card has no recommendation reason: say what evidence makes the recommended option win'
                + (' and its sizing (its % effect or research target (12m))' if valuation else '')]
    if valuation and not SIZED.search(r):
        P.append('the recommendation reason has no sizing: give the recommended option\'s % effect or research target (12m)')
    if not EVIDENCE.search(r):
        P.append('the recommendation reason names no evidence: say which source, data or test makes the option win')
    P += [f'"{p}": a recommendation rests on the evidence and the sizing, never on an earlier pick or on deferring to one'
          for p in prior_pick(r)]
    return P


def rec_sentences(text):
    """Sentences of `text` that state a recommendation."""
    parts = re.split(r'(?<=[.!?])\s+(?=[A-Z*"(\[])|\n+', text or '')
    return [s.strip() for s in parts if s.strip() and REC.search(s)]


def recommended_label(sentence, labels):
    """The option label a recommendation sentence recommends: the first label named after the recommendation verb, else None."""
    m = REC.search(sentence or '')
    if not m: return None
    tail = sentence[m.end():].lower()
    hits = [(tail.find(l.lower()), -len(l), l) for l in labels if l and l.lower() in tail]
    return min(hits)[2] if hits else None


def new_evidence(text, old):
    """True when `text` has a "New evidence: ..." line naming a link, project file or sized figure that `old` does not hold."""
    old = old or ''
    for m in NEWEV.finditer(text or ''):
        body = m.group(1)
        toks = URL.findall(body) + FILE.findall(body) + [s.strip() for s in SIZED.findall(body)]
        if any(t and t not in old for t in toks):
            return True
    return False


if __name__ == '__main__':
    t = sys.stdin.read() if len(sys.argv) < 2 else open(sys.argv[1], encoding='utf-8').read()
    P = reason_problems(t)
    print('OK' if not P else 'PROBLEMS:\n- ' + '\n- '.join(P)); sys.exit(1 if P else 0)
