"""Answered cards re-rendered from the booked set by code (Kilian 2026-12-02, CRDO post-print update: "it shouldn't take 30-45
minutes and it's a process flaw if it does").

What went wrong: after CRDO's Q2 FY27 print, 20 gate rows failed only because 13 answered cards still showed pre-print figures in
their prose (context, option reasoning, why), written by an agent when each card was posted. The option figures were already
re-sized by code (judgment_check.size / link_cards); the prose was not, so refreshing it meant an agent rewrite plus a gate round.

Now, for every decided card (judgment_check.card_state == 'decided'), `refresh(d)` (called by judgment_check.py size, which runs
before every gate round and in after_fix.py):
  - keeps the card's prose once, as written, under `text_frozen` {utc, context, why, options: [{label, reasoning, sources}]}: the
    record of what he answered on (git keeps every earlier version too);
  - writes `context` from the set: his answer as recorded, the research target (12m) on this set, and the item's current
    `booked` text from judgment_alternatives (the set's own, gated text);
  - writes each option's `reasoning` / `sources`: the booked option = the item's booked text, an option linked to an alternative
    (`alt`) = that alternative's current build and source; any other option says it is not re-built on this set and keeps the
    figures he answered on (judgment_check leaves those figures alone);
  - writes `why` as his answer, and stamps `rendered` {by, set_hash, sha}.
Nothing typed survives in a decided card's live text, so nothing in it can go stale.

Gate: `ok(c, d)` is True when the card's live text equals a fresh render. gate_text_split.split sends such cards to no text agent
(their text is the set's own booked / build text, which the judgment_alternatives parts check) and closes earlier text failures
placed on them by script (`closed_rows`); run_digest leaves their `why` out of the claim lists. judgment_check.check refuses a
decided card whose text is not the render (card-render-stale) on rounds this applies to (`applies`).

Rounds started before RENDER_FROM (update.json created_utc) are left as they are: a thread mid-round keeps its own cards.
"""
import datetime as dt, hashlib, json, os, re

RENDER_FROM = '2026-12-02T03:00Z'   # update rounds created at or after this get rendered cards; earlier rounds keep their text
FIELDS = ('context', 'why')
OPT_FIELDS = ('reasoning', 'sources')
SRC_RUN = re.compile(r'\bsrcs?\.?\s*#?((?:\d+(?:\s*(?:,|/|and)\s*(?=\d))?)+)', re.I)


def applies(D, s, runs):
    """True when cards of runs/D/s are rendered: a full run (no update.json) or an update created at or after RENDER_FROM."""
    p = os.path.join(runs, D, s, 'update.json')
    if not os.path.exists(p): return True
    try: u = json.load(open(p))
    except Exception: return True
    c = str(u.get('created_utc') or '')
    return not c or c >= RENDER_FROM


def _items(d):
    return {str(it.get('item')): it for it in d.get('judgment_alternatives') or [] if isinstance(it, dict) and it.get('item')}


def _decided(c):
    import judgment_check as J
    return isinstance(c, dict) and J.card_state(c) == 'decided'


def answer_text(c):
    """Kilian's answer as the card records it (never inferred)."""
    import judgment_check as J
    for k in J.ANSWER_KEYS:
        v = c.get(k)
        if not v: continue
        if isinstance(v, dict):
            ch = next((v[x] for x in ('chose', 'chosen', 'choice', 'option', 'pick', 'picked') if v.get(x)), '')
            by = str(v.get('by') or 'Kilian')  # 2026-12-15: a card decided on the evidence (not by Kilian) must not read as his pick
            who = 'Kilian' if by.lower().startswith('kilian') else by
            t = (f"{who} chose '{ch}'" if who == 'Kilian' else f"Decided {who}: '{ch}'") if ch else f'{who} answered'
            if who != 'Kilian' and v.get('why'): t += f" ({v['why']})"
            when = v.get('utc') or v.get('at'); card = v.get('card') or v.get('msg')
            return t + (f' ({when})' if when else '') + (f', card {card}' if card else '') + '.'
        if isinstance(v, str): return v.strip()
        if v is True: break
    st = str(c.get('status') or '').strip()
    if st: return st
    r = J.card_answer(c) or {}
    if r.get('chose'): return f"Kilian chose '{r['chose']}'" + (f" ({r['utc']})" if r.get('utc') else '') + (f", card {r['card']}" if r.get('card') else '') + '.'
    return 'Answered by Kilian.'


def src_refs(t):
    """'src N' references in a text, in order, as option `sources` entries."""
    out = []
    for m in SRC_RUN.finditer(str(t or '')):
        for n in re.findall(r'\d+', m.group(1)):
            x = f'src {n}'
            if x not in out: out.append(x)
    return out


def _base(d, c):
    z = c.get('sizing') or {}
    b = z.get('base_target')
    if b is None: b = (d.get('judgment_alternatives_sized') or {}).get('base_target')
    return b


def render(c, d):
    """The live fields of decided card c on set d: {'context', 'why', 'options': [{'reasoning', 'sources'}]} (labels and figures
    are not touched here; judgment_check.link_cards owns the figures)."""
    fr = c.get('text_frozen') or {}
    fro = {str(o.get('label')): o for o in fr.get('options') or [] if isinstance(o, dict)}
    it = _items(d).get(str(c.get('item') or '')) or {}
    A = {str(a.get('aid')): a for a in it.get('alternatives') or [] if isinstance(a, dict) and a.get('aid')}
    booked = str(it.get('booked') or '').strip()
    b = _base(d, c); ans = answer_text(c)
    bt = f'research target (12m) ${b:.2f}' if isinstance(b, (int, float)) else 'research target (12m) not sized yet'
    ctx = (f"Answered: {ans} This card's text is written by code from the booked set (card_refresh.py); the text Kilian answered on is kept "
           f"under text_frozen. Booked on this set ({bt}) for {c.get('item')}: "
           + (booked if booked else f'judgment_alternatives has no booked text for {c.get("item")}: write it there.'))
    ops = []
    for o in c.get('options') or []:
        if not isinstance(o, dict): ops.append(None); continue
        f0 = fro.get(str(o.get('label'))) or {}
        a = A.get(str(o.get('alt'))) if o.get('alt') else None
        if o.get('booked') is True and booked:
            ops.append(dict(reasoning=f'The booked build: {booked}', sources=src_refs(booked) or list(f0.get('sources') or o.get('sources') or [])))
        elif a is not None:
            sr = [x.strip() for x in str(a.get('source') or '').split('|') if x.strip()]
            ops.append(dict(reasoning=f"Re-built on this set: {a.get('build')}", sources=sr or src_refs(a.get('build')) or list(f0.get('sources') or [])))
        else:
            fig = ''
            if isinstance(o.get('research_target'), (int, float)):
                fig = f" (research target (12m) ${o['research_target']:.2f}" + (f", {o['fv_effect_pct']:+.2f}%" if isinstance(o.get('fv_effect_pct'), (int, float)) else '') + ')'
            ops.append(dict(reasoning=f"Not chosen, and no alternative on this set builds it, so it is not re-sized: the figures{fig} are the ones "
                                      f"Kilian answered on; its case as written then is under text_frozen.",
                            sources=list(f0.get('sources') if f0 else o.get('sources') or [])))
    return dict(context=ctx, why=f'Kilian\'s answer stands: {ans}', options=ops)


def _live(c):
    return dict(context=c.get('context'), why=c.get('why'),
                options=[(dict(reasoning=o.get('reasoning'), sources=list(o.get('sources') or [])) if isinstance(o, dict) else None) for o in c.get('options') or []])


def _sha(x): return hashlib.sha1(json.dumps(x, sort_keys=True).encode()).hexdigest()[:16]


def ok(c, d):
    """True when decided card c carries a render stamp and its live text equals a fresh render on d."""
    return _decided(c) and isinstance(c.get('rendered'), dict) and _live(c) == render(c, d)


def refresh(d, set_hash=None, utc=None):
    """Re-render every decided card of d in place. Returns {'rendered': n, 'frozen': n_newly_frozen}."""
    utc = utc or dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'); n = fz = 0
    for c in d.get('judgment_calls_for_kilian') or []:
        if not _decided(c): continue
        if 'text_frozen' not in c:
            c['text_frozen'] = dict(utc=utc, context=c.get('context'), why=c.get('why'),
                                    options=[dict(label=o.get('label'), reasoning=o.get('reasoning'), sources=o.get('sources'))
                                             for o in c.get('options') or [] if isinstance(o, dict)])
            fz += 1
        r = render(c, d)
        c['context'], c['why'] = r['context'], r['why']
        for o, x in zip(c.get('options') or [], r['options']):
            if isinstance(o, dict) and x: o['reasoning'], o['sources'] = x['reasoning'], x['sources']
        c['rendered'] = dict(by='card_refresh.py', set_hash=set_hash, utc=utc, sha=_sha(r)); n += 1
    return dict(rendered=n, frozen=fz)


def problems(d):
    """judgment_check rows: a decided card whose live text is not the render."""
    V = []
    for i, c in enumerate(d.get('judgment_calls_for_kilian') or []):
        if _decided(c) and not ok(c, d):
            V.append(dict(rule='card-render-stale', where=f"card {i}: {str(c.get('question'))[:70]}",
                          why='an answered card\'s text is written by code from the booked set (card_refresh.py): run judgment_check.py size; '
                              'never edit its context, why or option reasoning by hand (the text he answered on is under text_frozen)'))
    return V


def rendered_cards(d):
    """Indices of judgment_calls_for_kilian entries whose text is the current render."""
    return {i for i, c in enumerate(d.get('judgment_calls_for_kilian') or []) if ok(c, d)}


def closed_rows(rows):
    """Earlier text failures placed on a rendered card: closed by script (the text they flagged is no longer the card's live text)."""
    return [dict({k: v for k, v in r.items() if k != '_src'}, result='ok', checked_by='card_refresh.py (script)',
                 note='closed: the answered card is re-rendered from the booked set by code; the flagged text is kept only under text_frozen')
            for r in rows]
