"""Does a card choose how a model is built or what is traded? Only such a card needs reviewed context, targets and a full case.

Kilian 2026-12-28 (cmsg_01HdhANNPxz1f5xqDwR22cfL6dmrHD6xM5TNnXV31c3Sd2), on a card that asked only whether to finish Intel, refused three times:
"IT'S NOT AN OPTION FOR HOW TO BUILD THE MODEL IT SHOULDN'T HAVE BEEN SUBJECT TO THE CARD CHECK OR THE CONTEXT REQUIREMENT IN THE FIRST PLACE".
The checks took every card that names a company or a target for a model choice, and the audit took every card there is.

model_choice(card) reads the card alone, never the messages around it:
  no   go_ahead(): one step to do or not to do (allow an edit, finish a draft, resume, stop), whatever company or target it names;
  yes  else, when it names a covered company, a model input, a sizing or trading setting, or a figure of one;
  no   anything else (a file, a thread, a page, a tool).
A step stops being a go-ahead when the card itself sets a value or picks between ways: a figure in the question or a label, two things to do,
"instead of", a change or trade verb, or a consequence that puts a figure on a model input.
A go-ahead goes out with no review; another card of the "no" kind needs no context either, but audit_gate.py still has it read by itself.
Used by card_check.py, rec_guard.py, audit_gate.py and card_pair.py. A wrong figure, a refused word and a rejected test still stop every card.
Tests: python3 test_card_kind.py
"""
import os, re

I = re.I
ALL = 'THREAD_GUARD_ALL_CARDS'   # set by tests that drive the pair and the review with plain cards: every card is then held to the rules
# A model input, or a sizing or trading setting
MODEL = re.compile(r'\b(?:growth|margins?|revenues?|sales|eps|earnings|ebitda?|capex|cash flow|multiples?|p/e|yields?|weights?|sizing|penalt(?:y|ies)|'
                   r'volatility|peers?|rally|caps?|reserves?|floors?|discount|targets?|stocks?|shares|positions?|trades?|trading|portfolio|holdings?|'
                   r'forecasts?|valuations?|backtests?|methods?|assumptions?|drivers?|consensus|stop[- ]loss|take[- ]profit)\b', I)
FIGURE = re.compile(r'\$\s?\d|\d\s?(?:%|percent\b|bps?\b|x\b)|\b\d+\.\d+\b', I)
# Verbs and turns that set or pick something, so that a yes is a choice of how
SETS = re.compile(r'\b(?:raise|lower|cut|increase|reduce|set|switch|replace|change|adopt|use|book|move|higher|instead of|rather than|versus|vs|'
                  r'buy|sell|trim|short|exit|hedge)\b', I)
TRADES = re.compile(r'\b(?:buy|sell|trim)\b', I)
# What a step works on: with one of these named, a model word in the question only says which work it is
THING = re.compile(r'\b(?:edits?|drafts?|scripts?|builds?|runs?|files?|commits?|PR|pull request|threads?|work|jobs?|commands?|updates?|tests?|checks?|'
                   r'helpers?|sessions?|cop(?:y|ies)|code|plugin|steps?|rounds?)\b|\w\.py\b', I)
LEAD = r'^\W*(?:(?:card\s*)?\d+\s*[.:)]\s*)?(?:(?:let me|may i|can i|should i|shall i|do i|ok(?:ay)? to|yes|go ahead(?: and)?)\b[\s,:]*)?'
DO = r'(?:allow|approve|permit|finish|complete|resume|continue|carry on|proceed|restart|start|begin|run|re-?run|retry|edit|save|commit|merge|restore|go ahead|yes|open|send)'
DONT = r"(?:leave|don'?t|do not|no|not|stop|end|pause|wait|later|skip|cancel|drop it)"
ASKS = re.compile(LEAD + f'(?:{DO}|{DONT})' + r'\b', I)
DOES, DECLINES = re.compile(LEAD + DO + r'\b|^\W*(?:yes|go ahead)\b', I), re.compile(r'^\W*' + DONT + r'\b', I)
RESEARCH_TARGET = re.compile(r'(?:round\s+)?research target(?:\s*\(12m\))?[^.;]*?\$\s?[\d,.]*\d(?:\s*\([^)]*\))?(?:,\s*[+\-−]?[\d.]+\s?%)?', I)   # where the step leads: told, not chosen
PAGE = re.compile(r'\bPrice Targets\b')   # the page's name


def _options(inp): return [o for o in (inp or {}).get('options') or [] if isinstance(o, dict)]


def go_ahead(inp):
    """One step, to be done or not."""
    ask, opts = PAGE.sub('', str((inp or {}).get('question') or '')).replace('’', "'"), _options(inp)
    labels = [str(o.get('label') or '').replace('’', "'") for o in opts]
    if len(labels) < 2 or not ASKS.search(ask): return False
    if FIGURE.search(ask) or SETS.search(ask) or MODEL.search(ask) and not THING.search(ask): return False
    if not all(DECLINES.search(l) or DOES.search(l) for l in labels) or sum(not DECLINES.search(l) for l in labels) > 1: return False
    if any(MODEL.search(l) or FIGURE.search(l) or SETS.search(l) for l in labels): return False
    for o in opts:
        for s in re.split(r'(?<=[.!?;])\s+|\n', RESEARCH_TARGET.sub(' ', PAGE.sub('', str(o.get('consequence') or '')))):
            if TRADES.search(s) or MODEL.search(s) and FIGURE.search(s): return False
    return True


def model_choice(inp):
    """Is this card held to the rules for choosing how a model is built or what is traded?"""
    if os.environ.get(ALL): return True
    if go_ahead(inp): return False
    import card_check as C, target_label_check as TL
    text = '\n'.join([str((inp or {}).get(k) or '') for k in ('question', 'reason')] + [f'{o.get("label", "")}: {o.get("consequence", "")}' for o in _options(inp)])
    text = TL.NO_MODEL_CHANGE.sub(' ', PAGE.sub(' ', text))
    return bool(MODEL.search(text) or C.is_valuation(text) or TL.names_in(text, TL.NAMES))
