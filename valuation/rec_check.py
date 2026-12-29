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
  method_changes(text)    the places of a message where Claude recommends changing a method (sizing, valuation, trading), see below,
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


# ---- a recommendation to change a method (Kilian 2026-12-25, on "I'd switch to a fixed split: half of stock money to AI, half to the rest ...
# That is the most your 50% AI cap allows": "and don't suggest shit like this without empirical support please, you just made this up") ----
# These words only find the recommendation. Whether anything supports it is looked up, never read from words (hooks/rec_guard.py support()).
_ADV = r"(?:\s+(?:now|still|also|rather|instead|therefore|only|just|then|simply|really|first))*"
_ACT = (r'(?:switch|move|change|go|shift|replace|swap|raise|lower|increase|reduce|cut|drop|add|use|set|adopt|apply|cap|weight|size|split|tilt|give|put|widen|'
        r'tighten|loosen|remove|scale|start|stop|turn|pick|choose|take|make|base|blend|allow|let|limit|double|halve|suggest|recommend|propose|try|test)')
_ASKS = r"(?:\bI(?:['’]d|\s+would)" + _ADV + r"\s+" + _ACT + r"\b|\bwe\s+should" + _ADV + r"\s+" + _ACT + r"\b|\bI" + _ADV + r"\s+(?:recommend|suggest|propose|advise)\b" \
        r"|\bmy\s+(?:recommendation|suggestion|proposal|advice)(?:\s+(?:is|would\s+be))?\b|^\W*recommended\s*:)"
ASKS = re.compile(_ASKS, re.I)
# what follows the verb when nothing would change, or when the thing proposed is the test itself
STAYS = re.compile(r"^[\s:*_,]*(?:(?:to|that|we|you|is|it|be|simply|just|still|for now)\s+)*(?:keep|leav|stay|hold|stick|wait|not\b|no\s+change|nothing|against|today['’]s|(?:the|my|this|that|it)\s+(?:call|mind|pick|recommendation|view|answer|wording)|[.,;:!?]*$|neither|none|test|run|check|measur|backtest)", re.I)
TESTS = re.compile(r"(?:test|try)\s*$", re.I)
SURE = re.compile(r"\b(?:equal[- ]risk|risk[- ]parity|ERC|position siz\w+|sizing|weights|weighting|stock money|rebalanc\w+|exit multiples?|discount rate|peer (?:set|group|median|yields?)|"
                  r"volatility (?:target|rule|cap)|stop[- ]loss(?:es)?|take[- ]profits?|trading (?:rule|penalty|band)s?|Kelly|conviction|shrinkage|position (?:cap|floor|limit)s?|risk (?:cap|budget)s?|"
                  r"reverse DCF|DCF|EV/EBITDA|P/E|cash flow (?:leg|yield))\b", re.I)
LOOSE = re.compile(r"\b(?:split|caps?|floor|ceiling|bands?|penalt(?:y|ies)|pull|rules?|weight|sizes?|median|threshold|limit|lookback|method|formula|multiples?|cutoff|hedge|half|share of)\b", re.I)
MARKET = re.compile(r"\b(?:stocks?|sectors?|AI names|AI|book|money|multiples?|research targets?|trad(?:e|es|ing)|rall(?:y|ies)|portfolio|returns?|shares|positions?|sales? of|buys?|volatil\w+)\b", re.I)
# work on Claude's own checks and tools is no method of the book
OURS = re.compile(r"\b(?:plugin|threads?|cards?|reviewers?|auditors?|scripts?|pull request|PR|messages?|checklists?|tokens?|commits?|repo\w*|Sheets?|pages?|column|timer|memory|wording|files?|docs?)\b", re.I)
_CAPS = re.compile(r"\b(?:caps?|limits?|allows?|allowed)\b", re.I)
QUOTE = re.compile(r'"[^"\n]*"|“[^”\n]*”|(?m:^\s*>.*$)|`[^`\n]*`')
FIGS = re.compile(r"(?<![\w.,/])[+\-−]?\$?\d[\d,]*(?:\.\d+)?\s?%?(?![\w/])")


def _blank(m): return re.sub(r'[^\n]', ' ', m.group(0))


def _spans(text):
    """(start, end) of each sentence; one line of a list is at least one sentence."""
    at = 0
    for m in re.finditer(r'(?<=[.!?])(?:\*+|_+)?\s+(?=[A-Z*"“(\[$\d])|\n+', text + '\n'):
        if text[at:m.start()].strip(): yield at + len(text[at:m.start()]) - len(text[at:m.start()].lstrip()), m.start()
        at = m.end()


def _block(text, a, b):
    """(start, end) of the paragraph, with its list, that holds text[a:b]."""
    s = [m.end() for m in re.finditer(r'\n[ \t]*\n', text) if m.end() <= a]
    e = re.search(r'\n[ \t]*\n', text[b:])
    return (s[-1] if s else 0), (b + e.start() if e else len(text))


def method_changes(text):
    """[(start, end, block start, block end)] of the sentences that recommend changing a method. Keeping the live one, or proposing to test one, is none."""
    text = text or ''
    p, out = QUOTE.sub(_blank, text), []
    for a, b in _spans(p):
        s = p[a:b]
        A, B = _block(p, a, b)
        for m in ASKS.finditer(s):
            rest = s[m.end():]
            if STAYS.search(rest) or TESTS.search(m.group(0)): continue
            if OURS.search(re.sub(r'\]\([^)]*\)', ']', s)): continue
            # "I still recommend 1%": what is proposed is a bare setting, and the message says of what
            near = p if re.match(r'[\s:*_]*(?:the\s+)?[\d.]+\s?%?[\s.,;*_]*(?:$|because|since|as\b|for\b|,)', rest, re.I) else ''
            if SURE.search(s) or LOOSE.search(s) and MARKET.search(p[A:B]) or near and (SURE.search(near) or LOOSE.search(near) and MARKET.search(near)):
                out.append((a, b, A, B)); break
    return out


def figures(text):
    """The figures of a text as they would stand in a source: signs and thousands commas off. A date, and a bare number under 100, says nothing."""
    out = set()
    for m in FIGS.finditer(re.sub(r'\]\([^)]*\)|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}\b', ']', text or '')):
        t = re.sub(r'[\s,$+\-−]', '', m.group(0))
        if t.endswith('%') or '.' in t or len(t) > 2: out.add(t)
    return out


def claims(text, a, b, A, B):
    """What the recommendation's own paragraph says for it: without the sentence that recommends (its figures are the setting proposed) and
    without a sentence about a cap or limit ("the most your 50% AI cap allows" supports nothing)."""
    return ' '.join(text[x:y] for x, y in _spans(text) if A <= x and y <= B and (y <= a or x >= b) and not _CAPS.search(text[x:y]))


def without(text, spots):
    """The text with those recommendations taken out, and with what only leans on one ("That is the most ...") too."""
    S, gone = list(_spans(text)), set()
    for n, (x, y) in enumerate(S):
        if any(x == a or a <= x < b for a, b, _, _ in spots): gone.add(n)
        elif n - 1 in gone and '\n' not in text[S[n - 1][1]:x] and re.match(r"\W*(?:That|This|It|They|These|Those)\b", text[x:y]): gone.add(n)
    for n in sorted(gone, reverse=True): text = text[:S[n][0]] + text[S[n][1]:]
    text = re.sub(r'(?<=\S)[ \t]{2,}(?=\S)', ' ', text)
    text = re.sub(r'(?m)^[ \t]*(?:[-*•]|\d+[.)])?[ \t]*(?:\*\*[ \t]*\*\*)?[ \t]*$', '', text)
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'(?m)^[ \t]+(?=[A-Z])|[ \t]+$', '', text)).strip()


if __name__ == '__main__':
    t = sys.stdin.read() if len(sys.argv) < 2 else open(sys.argv[1], encoding='utf-8').read()
    P = reason_problems(t)
    print('OK' if not P else 'PROBLEMS:\n- ' + '\n- '.join(P)); sys.exit(1 if P else 0)
