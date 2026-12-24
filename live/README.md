# Live refresh for Price Targets

Fills, live quotes and the page's numbers update here, in GitHub Actions, with no Claude session.

- **Inputs.** Branch `live-data` holds the files the review and page build read (`live/slice.py`, pushed by
  `live/nightly.sh push` after each nightly publish). The `fills` tab of the "Price Targets live" Google Sheet holds
  fills entered on the page.
- **Run** (`.github/workflows/live.yml`), started every 30 minutes by an Apps Script time trigger in the Sheet, and within a minute of a
  new fill on the page by a second one-minute trigger (`checkFills`, Kilian 2026-11-30) (`live/apps_script.gs`, which holds a fine-grained token with Actions read and write on this repo). The gate job (`live/gate.py`) runs the full job only while the New York market
  is open or a fill on the Sheet is waiting. `live/run.py` turns waiting Sheet rows into `fills/<id>.json`, folds them
  into the slice's trades, refreshes quotes, re-marks every researched name (held, or in `runs/D` with a driver model; about 24 names) on a fresh
  Cboe option chain every run (`live/remark.py`, Kilian 2026-11-05: market leg, page target, take-profit and stop; the
  research target (12m) does not move). One pull per name feeds the 12-month and 1-month legs, pulls are paced with one
  retry on a 429, and a chain counts only when it is quoted in the live price's session, so pre-market runs and stale
  chains never re-mark on the prior close (the name keeps an earlier leg from this session, if any). Since 2026-11-17 a
  name left without a fresh leg is in the patch's `remark_failed` / `remark_skipped` with a code (`stale_chain`,
  `fetch_http_429`, `fetch_network`, `empty_chain`, `combine`, `no_live_quote`, ...), stale / 429 / 5xx / network / empty
  pulls get one retry at the end of the run (`remark_retried`), and `live/verify.py` prints the reasons. The pulled legs stay
  in `remark/` on `live-out` for the rest of the session; the nightly still writes the official priors on the official
  close. A full run with ~23 chains took about 40 seconds in a test on 2026-11-05 (15-minute job limit), reruns `review.py`, scores swap candidates (`live/swaps.py`, which calls `valuation/swap_test.py`, the same test the nightly runs at the close; the best winner is the trade in the page's next-share table; unheld names with gate-clean research at or below their Entry below, tested with `market_color/beats_check.py`'s whole-book swap; the result is the page's `live_swaps`), and `build_report.py`, then writes the difference from
  the published page's data (`live/patch.py`) to the Sheet's `live` tab and branch `live-out`, and sets each row's status.
- **Page.** Price Targets reads the `live` tab through the Google Sheets connector and applies the patch before it
  renders. A patch whose `base` does not match the page's own data is ignored, so a new publish never shows stale numbers.
- **Research intraday.** `live/nightly.sh research SYM [SYM ...]`, run when a model update finishes during the day
  (`name_update.py finish` prints it), adds that round to the published slice (`live/slice.py --research`: finished,
  gate-clean, model valuing the current set, not pending) and lists it in `slice.json` `research`. The push starts a live run
  at once; `live/remark.py` re-marks the name with `combine.py` research = that round on every run, so the new target and the
  held-name sizing reach the page before the 4:15pm ET close bar. The slice date, `base.json` and the other inputs are
  untouched (the page's patch key holds); a same-day republish keeps the list, the next nightly slice drops it.
- **Checks (2026-11-16).** `live/contract.py VALUATION_DIR` fails when `valuation/` no longer defines a function, or has a
  script, that `live/*.py` calls (the 2026-11-14 `standard_model` -> `model_leg` rename). `live/slice.py` runs it before every
  slice, the live workflow before every run, and `.github/workflows/contract.yml` on every change to `live/`.
  `live/nightly.sh research` and `tape` first compare live-data's base with the published page's key (the one
  `publish_check.py --stamp` records in `valuation/data/published_page.json`; `report.html` only when there is no stamp).
  When the page was republished without a push and `report.html` is that page, they re-slice before adding the research;
  when `report.html` is a newer build that never went up, they leave live-data alone (or stop, if live-data is off the page
  too), so the push cannot land on a key the page ignores (2026-12-10: a re-slice onto an unpublished 10:23am ET build left
  the page ignoring every live patch until 12-11). Each live run ends with `live/verify.py --slice-key`, which turns the run
  red when live-data's base is not the stamped page key.
  Every `push`, `research` and `tape` then runs `live/verify.py`: it waits for the live run the push started and exits 1 unless
  the new patch carries the page's key (the stamp, as above) and re-marks each pushed name on its round. Run `python3 live/verify.py` any time to
  answer "is the page live?".
- **Scorecard (2026-11-29).** Each run `live/scorecard_live.py` reruns the Holdings tab's Scorecard live book (the
  slice's `valuation/scoring/scorecard.py` `live_book()`, unchanged) with Yahoo daily closes and dividend ex-dates for every
  date after the slice's own data, so the box shows today's mark while the market is open ("as of D, live h:mm ET") and
  keeps moving even on days the nightly does not run (Kilian 2026-11-27 "the scorecard should update automatically").
  The forecast rows stay as the nightly wrote them. The patch's `scorecard_live` says what was added or why it was skipped.
- **In-page sizing (2026-11-30).** Kilian "fix" (to "the page can't run our Python"): Price Targets runs the fill steps itself,
  in Pyodide (Python 3.13 with numpy), so a fill re-sizes the page in seconds. `live/inpage.py` runs `fill_intake.py`,
  `review.py` at live quotes, `swap_test.run` and `build_report.py` in the same order as `live/run.py`, unchanged (the only
  shims: a Python subprocess runs in-process and thread pools run in order, since Pyodide has neither), and diffs with
  `live/patch.py`. Its inputs: the slice the page was published with (`live/inpage_bundle.py bundle`, called by
  `live/nightly.sh push`, written to `valuation/inpage/` and published beside the page by `valuation/inpage_stage.py`; its
  manifest goes to live-data) plus each live run's overlay (`inpage_bundle.overlay`: every slice file the run changed, the
  trades as before its fold, its swap candidates and re-mark fields), which `live/run.py` writes to the Sheet's `inpage` tab.
  The page applies its result like a live patch and takes the next live patch newer than it, so this job still has the last word.
  Re-marks, live quotes and the Scorecard's closes stay here (the page cannot reach Cboe, Yahoo or SEC).
- **Tape hold.** Each run `live/remark.py` checks QQQ and SMH against the prior close (`valuation/tape_hold.py`); a fall of
  4% / 7% or more records the day's event in the slice's `data/tape_hold.json`, so `review.py` holds adds in the exposed
  names (AI/data-center names and watchlist semis) and they are not swap candidates. A name stays held until it is cleared
  after its read-through (`tape_hold.py clear`); `live/nightly.sh tape` pushes the clear to `live-data` intraday.
- **AI cap.** AI names (named list, watchlist semis, and any name with a riskcal `semis_ai` loading of 0.3 or more or
  25%+ AI / data-center revenue; `valuation/data/ai_cap.json`) may be at most 50% of the money in stocks (Kilian 2026-11-05).
  It holds back buys only and never trims. The live `review.py` run caps AI targets and clips the 'now' AI adds to the room
  left (`valuation/ai_cap.py`, `runs/D/ai_cap.json`), `valuation/swap_test.py` drops a swap winner that would lift AI
  over the cap, and `rules_check.py` ('ai-cap') refuses a build with a due AI buy that leaves AI above it. Gross: no hedge
  is netted. Both files ride in the slice with the rest of `valuation/`, so `live/remark.py` needs no change.
- **Book (RULES 32, 2026-11-30).** A session folds `fills/` into `valuation/data/trades.json` the first time anything reads
  the book (`valuation/book_sync.py`, called by `book.load()` and every trades.json reader, and by the `book_check.py` hook
  before every command and thread message), so no session works on a book missing a page fill; it refuses with BOOK-STALE
  when it cannot read `fills/`. Rows it folds carry `folded_by: book_sync`; a fill removed on the page after that is taken out.
- **A page not up yet (2026-12-24).** `valuation/publish_pt.py` builds a new page's inputs in its own folder and moves
  `live-data` to them only once the page is up, so a publish that stops halfway leaves the old page with its live prices. The
  stamps the inputs carry come from `SLICE_STAMPS` (`live/slice.py`). In market hours it puts them on branch `live-next`
  first: `live.yml` with `next` prices the new page from there and writes only branch `live-out-next`, never the Sheet,
  `fills/`, `live-data` or `live-out`.
- **Nightly.** `live/nightly.sh fold` adds `fills/` to `valuation/data/trades.json` before the re-mark (fills already folded by book_sync are skipped);
  `live/nightly.sh push` re-slices after the publish and removes fill files that trades.json now holds.

Sheet row status: `live, in trades.json tonight` (in the live numbers, waiting for the nightly fold), `in trades.json`
(folded), `removed` (taken off on the page; the file is deleted), `rejected: why`.
