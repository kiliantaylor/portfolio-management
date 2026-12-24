"""Text checker split into parallel parts (Kilian 2026-11-30, "this is also taking too long make it faster": the one text agent
took ~9.5 min per NVDA round, most of it on 177 judgment alternatives and 39 cards checked one after another).

Same checks, same template (agents/gate_text.md), same rules; only the work is divided so the parts run at the same time:
  - brief_text.md       -> shard_text.json        step 1 (prose, inputs_detail, driver paths) + step 6, and every earlier
                                                  failure no other part owns (unplaced ones included)
  - brief_text_calc.md  -> shard_text_calc.json   steps 2-4 (arithmetic, normalizing rows, uncited claims) + step 6
  - brief_text_alt_N.md -> shard_text_alt_N.json  step 5, judgment_alternatives: a fixed list of items per part + step 6
  - brief_text_cards_N.md -> shard_text_cards_N.json  step 5, cards: a fixed list of judgment_calls_for_kilian entries + step 6
Every item and card goes to exactly one part (split() asserts it). A part with nothing in scope is not written. gate-merge
reads every part listed in checklist.json `text_parts` and tags their rows 'text' exactly as before."""
import re

ALT_PER_PART = 45    # alternatives (+1 per item for the missing-alternative read) per alt part
CARDS_PER_PART = 13  # judgment_calls_for_kilian entries per cards part


def _items(S):
    ja = S.get('judgment_alternatives') or []
    return list(ja.values()) if isinstance(ja, dict) else list(ja)


def _chunks(weights, per):
    """Consecutive index groups whose summed weight stays near `per` (an index heavier than `per` gets its own group)."""
    out, cur, w = [], [], 0
    for i, x in enumerate(weights):
        if cur and w + x > per: out.append(cur); cur, w = [], 0
        cur.append(i); w += x
    if cur: out.append(cur)
    return out


def owner(x, secs, place):
    """Which part re-checks an earlier text failure: 'ja:i' / 'jc:i' when it places only on alternatives / cards, else 'main'."""
    h = place(x, secs) if secs else set(); o = str(x.get('origin') or '').lower()
    ja, jc = sorted(k for k in h if k.startswith('ja:')), sorted(k for k in h if k.startswith('jc:'))
    if ja and (len(ja) == len(h) or 'judgment_alternatives' in o): return ja[0]  # item names are often driver ids too: the origin decides
    if jc and (len(jc) == len(h) or 'judgment_calls_for_kilian' in o or o.startswith('supervisor card')): return jc[0]
    return 'main'


def split(S, changed=None, recheck=(), secs=None, place=None, calc_has_work=True, one_part=False):
    """Parts for this round: [dict(name, out, kind, ja=[idx], jc=[idx], recheck=[rows])].
    changed: None = full scope (round 1, or no earlier merged round); else the set of section keys that changed (gate_rounds.plan)."""
    items, cards = _items(S), S.get('judgment_calls_for_kilian') or []
    rend = rendered(S)  # answered cards rendered from the booked set by code (card_refresh.py): no text agent; their old rows close by script
    def keyidx(pre, n, labf):  # indices in scope
        if changed is None: return [i for i in range(n) if not (pre == 'jc:' and i in rend)]
        return [i for i in range(n) if any(k.startswith(f'{pre}{i}:') for k in changed) and not (pre == 'jc:' and i in rend)]
    rc = {'main': []}; rja, rjc = {}, {}
    recheck = [x for x in recheck or [] if not _on_rendered(x, secs, place, rend)]  # closed_by_render records these
    for x in recheck:
        o = owner(x, secs, place) if place else 'main'
        if o.startswith('ja:'): rja.setdefault(int(o.split(':')[1]), []).append(x)
        elif o.startswith('jc:'): rjc.setdefault(int(o.split(':')[1]), []).append(x)
        else: rc['main'].append(x)
    ja = sorted(set(keyidx('ja:', len(items), None)) | set(rja))
    jc = sorted(set(keyidx('jc:', len(cards), None)) | set(rjc))
    parts = [dict(name='main', brief='brief_text.md', out='shard_text.json', kind='main', ja=[], jc=[], recheck=rc['main'])]
    if calc_has_work: parts.append(dict(name='calc', brief='brief_text_calc.md', out='shard_text_calc.json', kind='calc', ja=[], jc=[], recheck=[]))
    w = [1 + len(items[i].get('alternatives') or []) + len(items[i].get('rejected_alternatives') or []) for i in ja]
    big = 10 ** 9 if one_part else None  # fix check (RULES 56): one agent, so no splitting by size
    for n, g in enumerate(_chunks(w, big or ALT_PER_PART), 1):
        idx = [ja[k] for k in g]
        parts.append(dict(name=f'alt_{n}', brief=f'brief_text_alt_{n}.md', out=f'shard_text_alt_{n}.json', kind='alt', ja=idx, jc=[],
                          recheck=[x for i in idx for x in rja.get(i, [])]))
    for n, g in enumerate(_chunks([1] * len(jc), big or CARDS_PER_PART), 1):
        idx = [jc[k] for k in g]
        parts.append(dict(name=f'cards_{n}', brief=f'brief_text_cards_{n}.md', out=f'shard_text_cards_{n}.json', kind='cards', ja=[], jc=idx,
                          recheck=[x for i in idx for x in rjc.get(i, [])]))
    _checked(parts, ja, jc, recheck)
    return parts


def rendered(S):
    """Indices of answered cards whose text is card_refresh.py's current render of the set."""
    import card_refresh
    return card_refresh.rendered_cards(S)


def _on_rendered(x, secs, place, rend):
    if not rend or not place: return False
    o = owner(x, secs, place)
    return o.startswith('jc:') and int(o.split(':')[1]) in rend


def closed_by_render(S, recheck, secs=None, place=None):
    """Earlier text failures placed on a rendered answered card, closed by script (card_refresh.closed_rows); the rest go to split."""
    import card_refresh
    rend = rendered(S)
    return card_refresh.closed_rows([x for x in recheck or [] if _on_rendered(x, secs, place, rend)])


EXPLAIN_PER_PART = 35


EXPLAIN_DO = ('ONLY the check below (skip steps 1-6: other text parts do them). The pre-gate diff flagged each figure below because '
                     'it equals an OLD value of a number that has since moved; the fix step explained it as correct as written. You decide, '
                     'independently, whether the explanation is TRUE. Print the text at `path` in supervisor.json (python), read the sentence, '
                     'and open the source the explanation names when it claims a source figure (once per source). Record `ok` only when the '
                     'figure as written is current and means what the explanation says. Record `stale_explained` when it is the old value '
                     '(including a figure from an older build or study of the set itself, written as if current or booked), when the named '
                     'source does not show it, or when the explanation is vague ("coincidental") and you cannot confirm the figure. '
                     'A figure the text presents as booked, the set\'s own build or the current value must equal the current booked value; '
                     'a decided card keeps the figures Kilian answered on. Use origin "pregate_diff explanation <id>", item = path, value = figure.')

def explain_part(exps, n=1):
    """Kilian 2026-11-30 ("if none was a real stale figure then the gate is completely wrong"): NVDA's fix agent explained 5 real
    stale figures (old Big-4 capex 733 / 1,080) away as "outside figures" and nothing checked it. Every pre-gate diff explanation
    made since the last merged round goes to an independent checker; a wrong one is a gate failure."""
    return dict(name=f'explain_{n}', brief=f'brief_text_explain_{n}.md', out=f'shard_text_explain_{n}.json', kind='explain', ja=[], jc=[], recheck=[], explains=exps)


def _checked(parts, ja, jc, recheck):
    got_ja = sorted(i for p in parts for i in p['ja']); got_jc = sorted(i for p in parts for i in p['jc'])
    assert got_ja == ja and got_jc == jc, 'text split lost or doubled an item or card'
    assert sum(len(p['recheck']) for p in parts) == len(recheck or []), 'text split lost or doubled an earlier failure'


def _rc_lines(rows):
    return '\n'.join(f"- [{x.get('origin')}] {str(x.get('item'))[:200]} = {str(x.get('value'))[:200]}: was {x.get('result')} "
                     f"({str(x.get('page_shows') or x.get('note') or '')[:200]})" for x in rows)


def header(p, S, n_parts, scope_head=''):
    """The PART block put at the top of a part's brief: which steps it does, which items/cards, its earlier failures."""
    items, cards = _items(S), S.get('judgment_calls_for_kilian') or []
    lab = lambda i: str((items[i] or {}).get('item') if isinstance(items[i], dict) else i)
    clab = lambda i: str(cards[i].get('item') or cards[i].get('id') or i)
    do = {'main': 'steps 1 and 6 only (supervisor prose, inputs_detail and driver paths; speakers of what you check). Skip steps 2-5: '
                  'other text parts check them at the same time.',
          'calc': 'steps 2, 3, 4 and 6 only (the arithmetic, normalizing and uncited-claim lists below; speakers of what you check). '
                  'Skip steps 1 and 5: other text parts check them at the same time.',
          'alt': 'step 5 for the judgment_alternatives items listed here ONLY (each alternative\'s source, and the missing-alternative '
                 'read of each listed item), plus step 6 for them. Skip steps 1-4, the cards and every other item: other text parts check them.',
          'cards': 'step 5 for the judgment_calls_for_kilian entries listed here ONLY (each option\'s sources, and whether `context` '
                   'states what the set books), plus step 6 for them. Skip steps 1-4, judgment_alternatives and every other card.',
          'explain': EXPLAIN_DO}[p['kind']]
    t = [f"TEXT PART {p['name']} ({n_parts} text parts run in parallel this round; gate-merge joins them). Do {do}"]
    if p['ja']: t.append('Your judgment_alternatives items (index in supervisor.json `judgment_alternatives`: item):\n'
                         + '\n'.join(f'- [{i}] {lab(i)}' for i in p['ja']))
    if p['jc']: t.append('Your cards (index in supervisor.json `judgment_calls_for_kilian`: item):\n'
                         + '\n'.join(f'- [{i}] {clab(i)}' for i in p['jc']))
    if p.get('explains') and p['kind'] != 'explain': t.append('ALSO, in this part (RULES 56: no separate checker for explanations): ' + EXPLAIN_DO.split('). ', 1)[1])
    if p.get('explains'): t.append('Explanations to verify:\n' + '\n'.join(
        f"- [{e['id']}] {e['figure']} at {e['path']} (equals old value of {e['old_of']}): \"...{e['snippet']}...\" EXPLANATION: {e['why']}" for e in p['explains']))
    if scope_head and p['kind'] == 'main': t.append(scope_head)
    if p['recheck']: t.append('Also re-check these earlier failures against the set as it stands now (a fix may have cleared them; '
                              'failures never carry by script):\n' + _rc_lines(p['recheck']))
    return '\n\n'.join(t) + '\n\n'


def strip_lists(t, kind, has_calc=True):
    """Parts other than calc get no step 2-4 lists (calc owns them); calc keeps them."""
    if kind == 'calc': return t
    x = '(text part calc checks these)' if has_calc else '(none)'
    return t.replace('{{ARITH}}', x).replace('{{NORM}}', x).replace('{{CLAIMS}}', x)


def out_files(C):
    """Text result files gate-merge needs: checklist `text_parts` (from 2026-11-30), else the single shard_text.json."""
    tp = C.get('text_parts')
    return ['shard_text.json'] if tp is None else [p['out'] for p in tp]


PREV_RE = re.compile(r'shard_(\d+|text(_calc|_explain_\d+|_alt_\d+|_cards_\d+)?)\.json$')
BRIEF_RE = re.compile(r'brief_text(_calc|_explain_\d+|_alt_\d+|_cards_\d+)\.md$')


def explanations(rd, since=None, all_=False):
    """Pre-gate diff hits explained since `since` (utc string; None = all) that are still stale hits of the current set."""
    import os, json
    p = os.path.join(rd, 'gate', 'pregate_diff.json')
    try: d = json.load(open(p))
    except (OSError, ValueError): return []
    out = []
    for h in d.get('stale') or []:
        e = (d.get('explained') or {}).get(h['id']) or h.get('explained')
        if not e or (since and str(e.get('utc') or '') < since): continue
        if (e.get('checked') or {}).get('result') == 'ok' and not all_: continue  # verified before the round (explain_pre.py)
        o = h.get('old_of') or [{}]
        out.append(dict(id=h['id'], path=h['path'], figure=h['figure'], snippet=str(h.get('snippet') or '')[:260], why=str(e.get('why') or '')[:400],
                        old_of=f"{o[0].get('path')} {o[0].get('old')} -> now {o[0].get('new')}"))
    return out
