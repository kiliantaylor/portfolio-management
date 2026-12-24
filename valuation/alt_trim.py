"""Keep only the alternatives that can still lead to an open card (Kilian 2026-12-16: "there's no way all of those are
necessary" / "cut everything like this that is not necessary for the project").

What went wrong: every judgment item kept every alternative it ever listed. Once Kilian answered the item's card, the
options he did not pick (and every other alternative on that item) stayed in the set and were re-sized by the engine on
every `judgment_check.py size`, although an answered card is never re-asked without new evidence (RULES 53). Items also
kept set-aside lists (dropped / withdrawn / removed alternatives) and superseded copies of patches (patch_before_rule,
rebased_* notes) that nothing reads. NVDA's Dec 4 round alone carried 242 alternatives on 34 items.

Now `trim(d)` (run by judgment_check.py size before anything is sized, so no new round keeps them):
  - an item whose cards in this set are all answered (decided or withdrawn) and that has not been settled before is
    SETTLED: its alternatives are removed and `settled` {cards, dropped, utc} records which answered cards settled it.
    An alternative added to a settled item later is new evidence: it is kept, sized and carded like any other (RULES 53).
  - answered cards on a settled item lose their `alt` links (their figures stay as answered; card_refresh writes their text).
  - set-aside lists (dropped_alternatives, withdrawn_alternatives, removed_alternatives, dropped_YYYY_MM_DD notes) and
    superseded per-alternative copies (patch_before_rule, rebased_*) are removed. Upside/downside cases are not touched.
  - on a settled item, rejected_alternatives become `rejected_notes`: one line each (build, why rejected, source), with no
    patch and no re-screening (Kilian 2026-12-17 "is there another way to do this"). The notes tell a gate checker what was
    already turned down; a repeat that is proposed anyway is still refused by code (plausibility screen, wrong-source rule).
    On an unsettled item rejected_alternatives stay full and are re-screened every run (rule 4).
Git keeps every removed line.

    python3 alt_trim.py show [SYM ...]     what would be removed in each name's latest round (no write)
    python3 alt_trim.py apply [SYM ...]    remove it (then re-size: judgment_check.py size D SYM)
Tests: test_alt_trim.py
"""
import datetime as dt, glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
RUNS = os.environ.get('VAL_RUN_ROOT', os.path.join(HERE, 'runs'))
sys.path.insert(0, HERE)
SET_ASIDE = ('dropped_alternatives', 'withdrawn_alternatives', 'removed_alternatives')
DATED_NOTE = re.compile(r'^dropped_\d{4}_\d{2}_\d{2}$')
ALT_OLD = re.compile(r'^(patch_before_rule|rebased_.*)$')
FROZEN = ('BE', 'TT')  # model_freeze.py: no change to their sets until Kilian says


def _state(c):
    import judgment_check as JC
    return JC.card_state(c)


def _read(it, cs):
    """Options an independent reader judged and Kilian has not answered on stay, failed ones and readings included (RULES 51 i): the item's newest card
    was closed because its options failed, which is no answer of his, or they were read after the item was settled and no card he answered since lists them."""
    import option_read
    if cs and cs[-1].get('status') == option_read.WITHDRAWN: return True
    new = {a.get('aid') for a in option_read._alts(it) if isinstance(a.get('reading'), dict) and str(a['reading'].get('utc')) > str((it.get('settled') or {}).get('utc') or '~')}
    last = {o.get('alt') for o in (cs[-1].get('options') or [] if cs and _state(cs[-1]) == 'decided' else []) if isinstance(o, dict)}
    return bool(new) and not new & last


def trim(d, utc=None):
    """Remove what can no longer lead to an open card. Returns counts {settled, alternatives, set_aside, old_fields, links}."""
    utc = utc or dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    rep = dict(settled=0, alternatives=0, set_aside=0, old_fields=0, links=0, rejected=0)
    cards = [c for c in d.get('judgment_calls_for_kilian') or [] if isinstance(c, dict)]
    by = {}
    for c in cards: by.setdefault(str(c.get('item') or ''), []).append(c)
    for it in d.get('judgment_alternatives') or []:
        if not isinstance(it, dict): continue
        k = str(it.get('item') or ''); cs = by.get(k) or []
        for f in list(it):
            if f in SET_ASIDE or DATED_NOTE.match(f):
                v = it.pop(f); rep['set_aside'] += len(v) if isinstance(v, list) else 1
        kept = _read(it, cs)
        for a in it.get('alternatives') or []:
            for f in [f for f in a if ALT_OLD.match(f)]: a.pop(f); rep['old_fields'] += 1
        if cs and 'settled' not in it and all(_state(c) in ('decided', 'withdrawn') for c in cs) and not kept:
            n = len(it.get('alternatives') or [])
            it['alternatives'] = []
            it['settled'] = dict(cards=[str(c.get('question') or '')[:120] for c in cs], dropped=n, utc=utc,
                                 why='every card on this item is answered; alternatives removed (alt_trim.py)')
            rep['settled'] += 1; rep['alternatives'] += n
        if 'settled' in it and it.get('rejected_alternatives') and not kept:  # Kilian 2026-12-17 "is there another way to do this": a one-line record, not a full build re-screened every run
            notes = it.setdefault('rejected_notes', [])
            for a in it.pop('rejected_alternatives'):
                notes.append(dict(build=str(a.get('build') or '')[:160], why=str(a.get('rejected') or '')[:240], source=str(a.get('source') or '')[:80]))
                rep['rejected'] = rep.get('rejected', 0) + 1
        if 'settled' in it and not kept:
            aids = {str(a.get('aid')) for a in it.get('alternatives') or []}
            for c in cs:
                if _state(c) == 'open': continue
                for o in c.get('options') or []:
                    if isinstance(o, dict) and o.get('alt') and str(o['alt']) not in aids:
                        o.pop('alt'); o.pop('alt_build', None); rep['links'] += 1
    return rep


def dump(d, raw):
    """d as bytes in the file's own form (indent, escaping, line ends, final newline), so only the removed lines change."""
    ind = 1 if raw.startswith(b'{\n "') else 2
    txt = json.dumps(d, indent=ind, ensure_ascii=raw.isascii())
    nl = '\r\n' if b'\r\n' in raw[:400] else '\n'
    tail = nl if raw.endswith(nl.encode()) else ''
    return (txt.replace('\n', nl) + tail).encode()


def _round_date(p): return os.path.basename(os.path.dirname(os.path.dirname(p)))  # runs/D/SYM/supervisor.json -> D


def rerender(d, p, s):
    """Answered cards that lost a link are re-rendered by card_refresh, as judgment_check.py size does."""
    import card_refresh, model_engine as ME
    D = _round_date(p)
    if card_refresh.applies(D, s, RUNS): card_refresh.refresh(d, ME.set_hash(p))


def latest(syms=()):
    out = {}
    for p in sorted(glob.glob(os.path.join(RUNS, '*', '*', 'supervisor.json'))):
        s = os.path.basename(os.path.dirname(p))
        if (not syms or s in syms) and s not in FROZEN: out[s] = p
    return out


def main(a):
    if not a or a[0] not in ('show', 'apply'): print(__doc__); return 2
    tot = dict(settled=0, alternatives=0, set_aside=0, old_fields=0, links=0, rejected=0, kept=0)
    for s, p in sorted(latest(set(a[1:])).items()):
        raw = open(p, 'rb').read(); d = json.loads(raw)
        n0 = sum(len(it.get('alternatives') or []) for it in d.get('judgment_alternatives') or [])
        r = trim(d); kept = sum(len(it.get('alternatives') or []) for it in d.get('judgment_alternatives') or [])
        for k in r: tot[k] += r[k]
        tot['kept'] += kept
        print(f"{s:6} {_round_date(p)}  alternatives {n0:4} -> {kept:4} (answered items {r['settled']}), "
              f"set-aside {r['set_aside']}, old copies {r['old_fields']}")
        if a[0] == 'apply' and any(r.values()):
            rerender(d, p, s)
            open(p, 'wb').write(dump(d, raw))
    print('TOTAL', tot)
    return 0


if __name__ == '__main__':
    import cli_words; cli_words.only('show|apply [SYM ...]')
    sys.exit(main(sys.argv[1:]))
