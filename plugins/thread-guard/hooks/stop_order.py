#!/usr/bin/env python3
"""A stop order is never held up (RULES 41, "stop means stop"; coordinator 2026-12-18 after a stop order relaying Kilian's
"i did not ask for this oh my god you have to stop" was refused as a fix brief). A hand-off whose only order is to stop, pause,
cancel or withdraw something, and that orders no new work, passes every hand-off check (own_choices_check, weak_spot_check,
found_work_check). An order to stop a check from refusing something is a fix brief, not a stop order.
Tests: python3 /home/user/portfolio-management-settings/plugins/thread-guard/hooks/test_stop_order.py
"""
import re

I = re.I
STOP = re.compile(r"(?:^|[.!?;:]\s+|\n)\W*(?:(?:please|now|so|just|and)\W+)*(?:stop|halt|pause|cancel|abort|withdraw|retract|take\s+down|"
                  r"hold\s+off|stand\s+down|do\s+(?:nothing|no\s+more))\b(?![^.\n]{0,40}\b(?:checks?|hooks?|gates?|guard|rules?|refus\w*|block\w*)\b)", I)
# an imperative that starts new work (base form only: "I posted" or "it was sent" describe, they do not order)
WORK = re.compile(r"\b(?:fix|build|make|add|write|change|rewrite|implement|merge|create|open|start|run|publish|post|repost|update|"
                  r"finish|resume|send|research|investigate|tighten|loosen|edit|commit|push)\b", I)
QUOTED = re.compile(r'["\u201c][^"\u201d\n]*["\u201d]')


def is_stop_order(text):
    t = QUOTED.sub(' ', text or '')
    return bool(STOP.search(t)) and not WORK.search(t)
