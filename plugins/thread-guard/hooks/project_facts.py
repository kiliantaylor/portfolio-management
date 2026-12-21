#!/usr/bin/env python3
"""Project facts in one call: when the project started, Kilian's first message, and the first stored message that names a word.

Why (Kilian 2026-12-21, on "what day was this project started" taking about 7 minutes and a wrong first answer: "you can't take
7 (?) minutes to answer simple requests incorrectly, fix whatever caused this"): the thread paged the thread list newest first,
took the oldest thread it happened to see as the start (Nov 30), and the pre-send audit had to catch it. The thread list is
ordered by last activity, so its last page is never proof of the first thread. This reads the message store behind Kilian's
message search page (/mnt/project-files/message_search/messages.json, every message there is his, with thread titles) and
prints the answer with its source in about a second.

  python3 project_facts.py                 start date, first message, store size and last refresh
  python3 project_facts.py --first WORD    the first stored message whose text contains WORD (case ignored)

The store does not hold every message (the search page's backfill is partial, e.g. 2 stored for Nov 2026), so it gives no
counts and --first says "first stored"; the start date rests on the project's root message (Sep 26, 2026, the holdings and
dashboard ask), which the store does hold.

Times are printed in ET (Kilian's rule). Tests: python3 plugins/thread-guard/hooks/test_project_facts.py
"""
import datetime, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import glob_args  # noqa: F401  (drops other copies' paths a two-copy glob passes)
except ImportError: pass  # a copy of this one file alone (tests)

STORE = os.environ.get('PROJECT_FACTS_DIR', '/mnt/project-files/message_search')


def _et(iso):
    """An ISO UTC time as ET text, with daylight time (second Sunday of March to first Sunday of November)."""
    t = datetime.datetime.strptime(iso[:19], '%Y-%m-%dT%H:%M:%S')
    y = t.year
    start = datetime.datetime(y, 3, 8 + (6 - datetime.date(y, 3, 8).weekday()) % 7, 7)    # 2 AM EST = 07:00 UTC
    end = datetime.datetime(y, 11, 1 + (6 - datetime.date(y, 11, 1).weekday()) % 7, 6)    # 2 AM EDT = 06:00 UTC
    off = 4 if start <= t < end else 5
    e = t - datetime.timedelta(hours=off)
    return f"{e.strftime('%b')} {e.day}, {e.year} at {e.strftime('%I:%M %p').lstrip('0')} ET"


def load():
    msgs = json.load(open(os.path.join(STORE, 'messages.json'), encoding='utf-8'))
    try: titles = json.load(open(os.path.join(STORE, 'titles.json'), encoding='utf-8'))
    except (OSError, ValueError): titles = {}
    try: meta = json.load(open(os.path.join(STORE, 'meta.json'), encoding='utf-8'))
    except (OSError, ValueError): meta = {}
    msgs = [m for m in msgs if (m.get('at') or m.get('created_at'))]
    msgs.sort(key=lambda m: m.get('at') or m.get('created_at'))
    return msgs, titles, meta


def _line(m, titles):
    body = ' '.join((m.get('body') or '').split())
    title = titles.get(m.get('thread_id'))
    where = f' in the thread "{title}"' if title else ''
    return f'{_et(m.get("at") or m.get("created_at"))}{where}: "{body[:200]}{"..." if len(body) > 200 else ""}"'


def main(argv):
    msgs, titles, meta = load()
    if not msgs:
        print('No messages in the store; the start date cannot be read from it.'); return 1
    if '--first' in argv:
        i = argv.index('--first')
        word = ' '.join(argv[i + 1:]).strip().lower()
        if not word: print('usage: project_facts.py --first WORD'); return 2
        hit = next((m for m in msgs if word in (m.get('body') or '').lower()), None)
        print(f'First stored message naming "{word}": ' + (_line(hit, titles) if hit else 'none in the store.'))
    else:
        first = msgs[0]
        print(f'Project started: {_et(first.get("at") or first.get("created_at")).split(" at ")[0]} '
              f'(Kilian\'s first message, {_et(first.get("at") or first.get("created_at"))}).')
        print('First message: ' + _line(first, titles))
    print(f'Source: Kilian\'s message store ({len(msgs)} of his messages, last refreshed '
          f'{_et(meta["last_scan"]) if meta.get("last_scan") else "unknown"}; not every message is stored). The thread list is ordered by last activity, '
          'so never take its last page as the first thread.')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
