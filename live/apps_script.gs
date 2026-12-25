// Price Targets live: starts the GitHub live job every 30 minutes while the New York market is open, and outside
// market hours only when a new fill is waiting on the fills tab. GitHub's own schedule skips most runs, so this
// time trigger replaces it. A second, one-minute trigger (checkFills) starts the job as soon as a fill entered on the page
// appears, so fills reach the page in minutes, not on the next 30-minute tick (Kilian 2026-11-30: "is there a good reason
// fills can't be put on the page straight away"). Page writes go through the Sheets API, which fires no onEdit/onChange
// trigger, hence the one-minute check; it reads the fills tab and calls GitHub only for a fill it has not started a run for.
// Setup: Script property GITHUB_TOKEN = a fine-grained GitHub token for
// kiliantaylor/portfolio-management with "Actions: Read and write"; then run setup() once.
// By the repo's number, not its name: the address stays right whatever the repo is called (renamed to portfolio-management 2026-12-24).
const WORKFLOW = 'https://api.github.com/repositories/1424911418/actions/workflows/live.yml/dispatches';

function marketOpen_(d) {
  const ny = Utilities.formatDate(d, 'America/New_York', 'u HH:mm').split(' ');  // u = day of week, 1 = Monday
  return +ny[0] <= 5 && ny[1] >= '09:25' && ny[1] <= '16:20';
}

function newFillIds_() {  // ids (column B) of rows whose status (column J) is still "new"
  const sh = SpreadsheetApp.getActive().getSheetByName('fills');
  const n = sh.getLastRow();
  if (n < 2) return [];
  return sh.getRange(2, 2, n - 1, 9).getValues().filter(r => String(r[8]) === 'new').map(r => String(r[0]));
}

// 2026-12-17: Google dropped the 30-minute timer's start 4 times in 13 trading days (Dec 3 3:55 PM, Dec 9 1:55 PM,
// Dec 16 1:55 PM, Dec 17 1:25 PM ET; GitHub never got a request), and nothing retried, so prices sat 40-60 minutes.
// Now the one-minute trigger keeps the 30-minute clock too: every minute it starts a run when the last good start is
// INTERVAL_MIN or more ago, so a dropped tick of either timer is made up within a minute; a failed GitHub call is retried
// (TRIES) and, if it still fails, the next minute tries again. Starts are logged (LAST_START, LAST_ERROR properties).
const INTERVAL_MIN = 30;  // source: the 30-minute live cadence (runLive's everyMinutes(30), Kilian 2026-11-30)
const TRIES = 3;          // source: remark.py's Nasdaq empty-answer retry count (3 tries)

function dispatch_() {
  const props = PropertiesService.getScriptProperties();
  const token = props.getProperty('GITHUB_TOKEN');
  let last = '';
  for (let k = 0; k < TRIES; k++) {
    if (k) Utilities.sleep(3000 * k);
    try {
      const res = UrlFetchApp.fetch(WORKFLOW, {
        method: 'post', contentType: 'application/json', muteHttpExceptions: true,
        headers: { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json' },
        payload: JSON.stringify({ ref: 'main' }) });
      if (res.getResponseCode() === 204) { props.setProperty('LAST_START', String(Date.now())); return true; }
      last = 'GitHub ' + res.getResponseCode() + ': ' + res.getContentText().slice(0, 200);
    } catch (e) { last = String(e).slice(0, 200); }
  }
  props.setProperty('LAST_ERROR', new Date().toISOString() + ' ' + last);
  console.error('live start failed after ' + TRIES + ' tries: ' + last);
  return false;
}

// The one-minute fill trigger installs itself from the 30-minute one, so no manual setup() is needed for it.
function ensureFillTrigger_() {
  if (!ScriptApp.getProjectTriggers().some(t => t.getHandlerFunction() === 'checkFills'))
    ScriptApp.newTrigger('checkFills').timeBased().everyMinutes(1).create();
}

// Both timers run this. A lock stops the two from starting the same run twice.
function tick_() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) return;
  try {
    const props = PropertiesService.getScriptProperties();
    const ids = newFillIds_();
    const started = JSON.parse(props.getProperty('STARTED_FOR') || '[]');
    if (ids.some(id => started.indexOf(id) < 0)) {  // a fill not yet started for: start now
      if (dispatch_()) props.setProperty('STARTED_FOR', JSON.stringify(ids));
      return;
    }
    if (!marketOpen_(new Date()) && !ids.length) return;
    const lastStart = +(props.getProperty('LAST_START') || 0);
    if (Date.now() - lastStart >= (INTERVAL_MIN - 1) * 60000) dispatch_();  // one minute early: the timers drift by seconds
  } finally { lock.releaseLock(); }
}

function runLive() {
  ensureFillTrigger_();
  tick_();
}

function checkFills() { tick_(); }

function setup() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('runLive').timeBased().everyMinutes(30).create();
  ScriptApp.newTrigger('checkFills').timeBased().everyMinutes(1).create();
  runLive();
}
