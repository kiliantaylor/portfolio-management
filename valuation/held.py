"""Facts that stay the same while every option of one round is judged: read once, then held.

  @held.one_round()                  on the function that loops over the options (scoped_finish.would_fail)
      held.get(key, read)            read() the first time, the same object after that; outside it, read() every time

Hold only what no option can change: the base round and earlier gate rounds, another company's own model. Whoever gets a held object
does not change it. Nothing outlives the call, so a file saved later is read again (2026-12-22: these were read anew for each option,
most of a sizing's time)."""
import contextlib
_NOW = []


@contextlib.contextmanager
def one_round():
    _NOW.append({})
    try: yield
    finally: _NOW.pop()


def get(key, read):
    if not _NOW: return read()
    if key not in _NOW[-1]: _NOW[-1][key] = read()
    return _NOW[-1][key]
