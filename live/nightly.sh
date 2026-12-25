#!/bin/bash
# Nightly hand-off between the project files and the live workflow (run by the nightly routine, not by Actions).
#   live/nightly.sh fold   before the re-mark: append the page's fills (repo fills/) to valuation/data/trades.json
#   live/nightly.sh push   after Price Targets is published: push the live run's inputs to branch live-data and
#                          remove the folded fill files from main (the workflow then rebuilds the patch on the new page);
#                          also writes the page's in-page sizing bundle to valuation/inpage/ (republish with it after)
#   live/nightly.sh research SYM [SYM ...]
#                          intraday, once a model update is finished (name_update.py finish, gate clean): add its round to
#                          the published slice (live/slice.py --research) so the next live run, started by this push, re-marks
#                          the name on the new research and the page shows it without waiting for the 4:15pm ET close bar
#   live/nightly.sh tape   intraday, after tape_hold.py clear: copy the tape-triggered news hold into the published slice
#                          so the live job stops holding the cleared names' adds before the next nightly
# The push is a plain fast-forward on top of the cloned live-data (no force push, which sessions may be refused);
# the live workflow folds live-data back to one commit so the branch never grows.
set -euo pipefail
# Kilian renamed the repo to portfolio-management (2026-12-24): a thread reaches it only under the name it started with, which is the one this
# copy was cloned under. No copy to ask: the old name, which GitHub sends on to the new.
OWN=$(git -C "$(dirname "${BASH_SOURCE[0]}")" remote get-url origin 2>/dev/null | grep -oE 'portfolio-management(-settings)?|project-management' | tail -1 || true)
REPO=${REPO:-https://github.com/kiliantaylor/${OWN:-portfolio-management-settings}}
ROOT=${ROOT:-/mnt/project-files}
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
git clone -q --depth 1 "$REPO" "$W/main"
# 2026-11-16: a research or tape push onto a slice whose base is not the published build's key is skipped by the page
# (a 7:04am ET republish was never pushed, so the 11:02am ET AVGO research never showed). Re-slice from the published
# build first; the full slice carries research already pushed today (live/slice.py), then the new research is added.
# 2026-12-13: "the published build" is the key publish_check.py --stamp records (valuation/data/published_page.json), not
# report.html. On 12-10 a 10:23am ET rebuild never went up (usage limit), yet the 10:32am ET META research push saw
# report.html differ from live-data and re-sliced onto that unpublished build, so the page ignored every live patch until
# a manual republish on 12-11. Now: live-data already on the page -> no re-slice, whatever report.html holds; live-data off
# the page and report.html is the page -> re-slice; neither -> stop loudly (no slice can match the page from here).
reslice_if_stale() {
  local have page disk
  have=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("base"))' "$W/slice/slice.json" 2>/dev/null || true)
  disk=$(cd "$W/main/live" && python3 -c 'import sys; from verify import page_key; print(page_key(sys.argv[1]))' "$ROOT/valuation/report.html")
  page=$(cd "$W/main/live" && python3 -c 'import sys; from verify import stamped_key; print(stamped_key(sys.argv[1]) or "")' "$ROOT")
  page=${page:-$disk}  # no stamp yet: report.html stands for the page, as before
  [ "$have" = "$page" ] && return 0
  if [ "$disk" = "$page" ]; then
    echo "live-data base $have is not the published build $page: re-slicing first (the page was republished without live/nightly.sh push)" >&2
    python3 "$W/main/live/slice.py" "$W/slice" --root "$ROOT"
  else
    echo "live-data base $have is not the published page $page, and report.html ($disk) is an unpublished build, so a re-slice" \
         "would not match the page either: publish report.html with publish_pt.py (it stamps and pushes), then rerun this step" >&2
    exit 1
  fi
}
# After every push: confirm the page will take the patches (live/verify.py). VERIFY=0 skips; a failure exits 1.
verify() {
  [ "${VERIFY:-1}" = 0 ] && return 0
  local since=$1; shift
  if [ "$since" = base-only ]; then python3 "$W/main/live/verify.py" --root "$ROOT" --base-only; return; fi
  python3 "$W/main/live/verify.py" --root "$ROOT" ${since:+--since "$since"} "$@"
}
# 2026-12-24 (Kilian: "if there are multiple pieces of work outstanding that would change a name's sizing, do not publish to price
# targets early without my explicit okay"): what these pushes change on the page waits for his okay, as a publish does
# (valuation/sizing_gate.py). No gate, no push. publish_pt.py --done moves its own staged inputs without this script.
# A push to a local copy (publish_pt.py building ahead of the upload) changes nothing online.
sizing_gate() {
  case "$REPO" in file://*) return 0 ;; esac
  python3 "$ROOT/valuation/sizing_gate.py" "$@"
}
case "${1:-}" in push|research|tape) sizing_gate route "$@" || exit 1 ;; esac
case "${1:-}" in
  fold)
    python3 "$W/main/live/fold_fills.py" "$W/main/fills" "$ROOT/valuation" ;;
  push)
    git clone -q --depth 1 -b live-data "$REPO" "$W/slice" 2>/dev/null || { git init -q "$W/slice" && git -C "$W/slice" checkout -q -b live-data; }
    python3 "$W/main/live/slice.py" "$W/slice" --root "$ROOT"
    # 2026-11-30 in-page sizing (live/inpage.py): the slice as the page's bundle (valuation/inpage/bundle*, published
    # beside Price Targets by live/inpage_publish.py) and its manifest on live-data, which each live run's overlay is cut against
    python3 "$W/main/live/inpage_bundle.py" bundle "$W/slice" "$ROOT/valuation/inpage" >&2
    # 2026-11-04: each build has its own live-patch key, so the page shows no live prices until a live run patches the
    # new build. This workflow rides in the live-data tree: a push here starts live.yml at once instead of at the next
    # 30-minute tick. (Pushes made with the Actions token, such as live.yml's fold, start no workflow, so no loop.)
    if [ -f "$W/main/live/on_slice.yml" ]; then mkdir -p "$W/slice/.github/workflows" && cp "$W/main/live/on_slice.yml" "$W/slice/.github/workflows/on-slice.yml"; fi
    since=$(date -u +%FT%TZ)
    cd "$W/slice" && git add -A
    git -c user.name=nightly -c user.email=41898282+github-actions[bot]@users.noreply.github.com commit -qm "live inputs $since"
    if ! git push -q "$REPO" HEAD:live-data; then
      # a token without workflow scope refuses .github/workflows: push the slice without the trigger (live prices then
      # wait for the next 30-minute run) rather than not at all
      git rm -q --cached -r .github && rm -rf .github
      git -c user.name=nightly -c user.email=41898282+github-actions[bot]@users.noreply.github.com commit -q --amend -m "live inputs $(date -u +%FT%TZ)"
      git push -q "$REPO" HEAD:live-data || { echo "live-data moved while slicing (another push landed): rerun live/nightly.sh push" >&2; exit 1; }
      echo "pushed without the on-slice trigger (workflow scope refused); live prices return at the next 30-minute run" >&2
      since=base-only  # no live run starts now, so only the slice's key can be checked
    fi
    sizing_gate pushed push
    cd "$W/main"
    # only fills already in the trades.json just pushed; a fill entered during the re-mark stays for tomorrow's fold
    ids=$(python3 -c 'import glob,json,os,sys; have={t.get("fill_id") for t in json.load(open(sys.argv[1]))["trades"]}; print(" ".join(i for i in (os.path.basename(p)[:-5] for p in glob.glob("fills/*.json")) if i in have))' "$W/slice/valuation/data/trades.json")
    for id in $ids; do git rm -q "fills/$id.json"; done
    if [ -n "$ids" ]; then
      git -c user.name=nightly -c user.email=41898282+github-actions[bot]@users.noreply.github.com commit -qm "Fold fills into trades.json: $ids"
      git push -q "$REPO" HEAD:main
    fi
    verify "$since" ;;
  research)
    shift; [ $# -gt 0 ] || { echo "usage: live/nightly.sh research SYM [SYM ...]" >&2; exit 2; }
    git clone -q --depth 1 -b live-data "$REPO" "$W/slice"
    reslice_if_stale
    python3 "$W/main/live/slice.py" "$W/slice" --research "$@" --root "$ROOT"
    since=$(date -u +%FT%TZ)
    cd "$W/slice" && git add -A
    if git diff --cached --quiet; then echo "live-data already holds this research" >&2; since=""; else
      git -c user.name=nightly -c user.email=41898282+github-actions[bot]@users.noreply.github.com commit -qm "live research $* $since"
      git push -q "$REPO" HEAD:live-data || { echo "live-data moved while adding research (another push landed): rerun live/nightly.sh research $*" >&2; exit 1; }
      sizing_gate pushed research "$@"
    fi
    verify "$since" "$@" ;;
  tape)
    git clone -q --depth 1 -b live-data "$REPO" "$W/slice"
    reslice_if_stale
    python3 "$W/main/live/slice.py" "$W/slice" --tape --root "$ROOT"
    cd "$W/slice" && git add -A
    git diff --cached --quiet && { echo "live-data already holds this tape hold" >&2; exit 0; }
    git -c user.name=nightly -c user.email=41898282+github-actions[bot]@users.noreply.github.com commit -qm "live tape hold $(date -u +%FT%TZ)"
    git push -q "$REPO" HEAD:live-data || { echo "live-data moved (another push landed): rerun live/nightly.sh tape" >&2; exit 1; }
    sizing_gate pushed tape ;;
  *) echo "usage: live/nightly.sh fold|push|research SYM...|tape" >&2; exit 2 ;;
esac
