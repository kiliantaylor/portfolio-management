"""live/verify.py --slice-key and live/nightly.sh reslice_if_stale: live data is measured from the published page
(valuation/data/published_page.json), not from whatever report.html was rebuilt to (2026-12-10).
python3 live/test_verify_slice_key.py"""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE, NEWER, OLD = '2026-12-09|2026-12-10T12:23:17Z|None', '2026-12-09|2026-12-10T15:23:47Z|None', '2026-12-08|2026-12-09T01:00:00Z|None'


def html(key):
    as_of, gen, t = key.split('|')
    d = dict(as_of=as_of, generated=gen, live={'time_utc': None if t == 'None' else t})
    return f'<script id="data" type="application/json">{json.dumps(d)}</script>'


def tree(slice_base, stamp, disk):
    w = tempfile.mkdtemp()
    os.makedirs(f'{w}/root/valuation/data'); os.makedirs(f'{w}/W/slice'); os.makedirs(f'{w}/W/main/live')
    open(f'{w}/root/valuation/report.html', 'w').write(html(disk))
    if stamp: json.dump(dict(key=stamp), open(f'{w}/root/valuation/data/published_page.json', 'w'))
    json.dump(dict(base=slice_base), open(f'{w}/W/slice/slice.json', 'w'))
    shutil.copy(f'{HERE}/verify.py', f'{w}/W/main/live/verify.py')
    open(f'{w}/W/main/live/slice.py', 'w').write('import sys; open(sys.argv[1] + "/RESLICED", "w").write("x")\n')
    return w


def reslice(slice_base, stamp, disk):  # runs nightly.sh's reslice_if_stale on its own; (exit code, re-sliced?)
    w = tree(slice_base, stamp, disk)
    src = open(f'{HERE}/nightly.sh').read()
    fn = src[src.index('reslice_if_stale() {'):src.index('\n}\n', src.index('reslice_if_stale() {')) + 3]
    r = subprocess.run(['bash', '-c', f'set -euo pipefail; W={w}/W; ROOT={w}/root\n{fn}\nreslice_if_stale'], capture_output=True, text=True)
    out = r.returncode, os.path.exists(f'{w}/W/slice/RESLICED')
    shutil.rmtree(w); return out


def slice_key(slice_base, stamp):
    w = tree(slice_base, stamp, PAGE)
    os.makedirs(f'{w}/W/slice/valuation/data')
    if stamp: json.dump(dict(key=stamp), open(f'{w}/W/slice/valuation/data/published_page.json', 'w'))
    r = subprocess.run([sys.executable, f'{HERE}/verify.py', '--slice-key', f'{w}/W/slice'], capture_output=True, text=True)
    shutil.rmtree(w)
    return r.returncode, json.loads(r.stdout.strip().splitlines()[-1])


def test():
    # 12-10: live-data on the page, report.html a newer unpublished build -> leave live-data alone (was: re-sliced onto it)
    assert reslice(PAGE, PAGE, NEWER) == (0, False)
    # page republished without a push, report.html is the page -> re-slice (the 11-16 case still works)
    assert reslice(OLD, PAGE, PAGE) == (0, True)
    # live-data off the page and report.html unpublished -> stop loudly, no re-slice onto a build the page ignores
    assert reslice(OLD, PAGE, NEWER) == (1, False)
    # no stamp yet: report.html stands for the page, as before
    assert reslice(OLD, None, PAGE) == (0, True) and reslice(PAGE, None, PAGE) == (0, False)
    # the live workflow's check
    rc, out = slice_key(NEWER, PAGE)
    assert rc == 1 and out['live_verify'] == 'FAIL' and out['page_key'] == PAGE and out['slice_base'] == NEWER, out
    rc, out = slice_key(PAGE, PAGE)
    assert rc == 0 and out['checked'] == 'slice key', out
    rc, out = slice_key(PAGE, None)
    assert rc == 0 and 'not checked' in out['checked'], out
    print('ok')


if __name__ == '__main__':
    test()
