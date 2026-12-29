"""The only way to write data/zacks_basis.json (2026-12-09: whole-file writes from concurrent threads dropped INTC's conversion item
between two threads' read and write; the coordinator asked that writes merge per name or lock).

update(sym, fn) reads the record, calls fn(entry) on that one name's entry (a dict; fn changes it in place or returns a new one) and
saves that entry through shared_json.py, so every other name stays as other threads left it. Until 2026-12-22 it used an O_EXCL lock
file, which two machines can both win on this mount (thread-guard/overlap_saves_1222: 15 of 30 saves lost under it).

CLI: python3 zacks_basis_io.py show SYM"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)).replace('/mnt/attach/project-files', '/mnt/project-files')
sys.path.insert(0, HERE); import shared_json
FILE = os.path.join(HERE, 'data', 'zacks_basis.json')


def update(sym, fn, path=None):
    """Applies fn to sym's entry; returns the new entry. Other names are untouched. Runs fn again on the newer entry when another
    thread saved this name in between."""
    while True:
        D = shared_json.load(path or FILE, depth=1)
        e = D.get(sym) or {}
        r = fn(e)
        D[sym] = e if r is None else r
        if not shared_json.save(D): return D[sym]


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'show': print(json.dumps(shared_json.load(FILE).get(sys.argv[2]), indent=1))
