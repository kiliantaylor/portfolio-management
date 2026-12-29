"""Stage the in-page sizing files beside Price Targets for a publish (Kilian 2026-11-30 "fix": fills sized in the page).

    python3 valuation/inpage_stage.py DEST [--full]

Copies the pinned Pyodide runtime (valuation/inpage/runtime: Pyodide 0.29.5, Python 3.13, numpy 2.2.5, tzdata; the
archives as base64 text, since artifacts serve no archives) and the bundle live/nightly.sh push wrote (valuation/inpage:
the live-data slice plus live/inpage.py, as content-addressed base64 packs) into DEST/py/, and prints the Artifact publish
arguments: publish DEST/price_targets.html with root DEST and these files.

2026-11-30 (Kilian "it takes you too long to publish to pt"): `files` lists only what the artifact does not already hold
(data/published_files.json: the sha256 of every file published beside the page, written by publish_pt.py --done once the
publish went through) and maps every file it no longer needs to null. An Artifact update keeps the files it is not sent,
so the 17 MB runtime and the unchanged bundle packs are not uploaded again. --full sends every file (use it if the
artifact's files were changed some other way). The new record waits in DEST/published_files.pending.json.
Normally run by publish_pt.py, after `publish_check.py D --stamp` (which writes the bundle)."""
import hashlib, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'inpage')
RECORD = os.path.join(HERE, 'data', 'published_files.json')


def sha(p):  # the artifact file listing shows the first 32 hex characters of each file's sha256
    with open(p, 'rb') as f: return hashlib.sha256(f.read()).hexdigest()[:32]


def stage(dest, full=False):
    dest = os.path.abspath(dest); py = os.path.join(dest, 'py'); os.makedirs(py, exist_ok=True)
    meta = json.load(open(os.path.join(SRC, 'bundle.json')))
    src = {f'py/{f}': os.path.join(SRC, 'runtime', f) for f in sorted(os.listdir(os.path.join(SRC, 'runtime')))}
    src.update({f'py/{f}': os.path.join(SRC, f) for f in ['bundle.json', *meta['chunks']]})
    try: have = {} if full else json.load(open(RECORD)).get('files', {})
    except (OSError, ValueError): have = {}
    now = {k: sha(p) for k, p in src.items()}
    for f in os.listdir(py): os.remove(os.path.join(py, f))  # DEST/py holds only this publish's uploads
    files = {}
    for k, p in src.items():
        if have.get(k) == now[k]: continue
        shutil.copyfile(p, os.path.join(dest, k)); files[k] = k
    for k in sorted(set(have) - set(now)): files[k] = None  # an old bundle pack: drop it from the artifact
    json.dump(dict(files=now, bundle=meta['id']), open(os.path.join(dest, 'published_files.pending.json'), 'w'))
    up = sum(os.path.getsize(src[k]) for k, v in files.items() if v)
    return dict(file_path=os.path.join(dest, 'price_targets.html'), root=dest, files=files, bundle=meta['id'],
                upload_mb=round(up / 1e6, 1), kept=len(now) - sum(1 for v in files.values() if v))


if __name__ == '__main__':
    import cli_words; cli_words.only('PATH [--full]')
    print(json.dumps(stage(sys.argv[1], '--full' in sys.argv)))
