// live/apps_script.gs tick_: a dropped 30-minute tick is made up by the one-minute trigger; a failed GitHub call is
// retried; a new fill starts a run at once. node live/test_apps_script.js
const fs = require('fs'), path = require('path');
function load(state) {
  const props = { ...state.props };
  const g = {
    PropertiesService: { getScriptProperties: () => ({ getProperty: k => (k in props ? props[k] : null), setProperty: (k, v) => { props[k] = v; } }) },
    LockService: { getScriptLock: () => ({ tryLock: () => true, releaseLock: () => {} }) },
    Utilities: { sleep: () => {}, formatDate: () => state.ny },
    UrlFetchApp: { fetch: () => { state.calls++; const c = state.codes.shift(); if (c === 'throw') throw new Error('timeout'); return { getResponseCode: () => c, getContentText: () => 'x' }; } },
    SpreadsheetApp: { getActive: () => ({ getSheetByName: () => ({ getLastRow: () => state.fills.length + 1, getRange: () => ({ getValues: () => state.fills }) }) }) },
    ScriptApp: { getProjectTriggers: () => [{ getHandlerFunction: () => 'checkFills' }] },
    console: { error: () => {} }, Date: Object.assign(function () { return new globalThis.Date(0); }, { now: () => state.now }), JSON,
  };
  const src = fs.readFileSync(path.join(__dirname, 'apps_script.gs'), 'utf8');
  const f = new Function(...Object.keys(g), src + '; return { tick_, checkFills, runLive };');
  return { api: f(...Object.values(g)), props };
}
const MIN = 60000, assert = require('assert');
const fill = (id, st) => [id, 0, 0, 0, 0, 0, 0, 0, st];  // columns B..J
// market open, last start 31 min ago (the 30-minute tick was dropped): the minute trigger starts a run
let s = { props: { LAST_START: String(100 * MIN) }, now: 131 * MIN, ny: '4 13:26', codes: [204], fills: [], calls: 0 };
let r = load(s); r.api.checkFills(); assert.strictEqual(s.calls, 1); assert.strictEqual(r.props.LAST_START, String(131 * MIN));
// last start 10 min ago: nothing
s = { props: { LAST_START: String(121 * MIN) }, now: 131 * MIN, ny: '4 13:26', codes: [204], fills: [], calls: 0 };
load(s).api.checkFills(); assert.strictEqual(s.calls, 0);
// GitHub fails twice then answers: one start, LAST_START set
s = { props: {}, now: 131 * MIN, ny: '4 13:26', codes: ['throw', 502, 204], fills: [], calls: 0 };
r = load(s); r.api.runLive(); assert.strictEqual(s.calls, 3); assert.ok(r.props.LAST_START);
// all tries fail: LAST_ERROR kept, LAST_START not moved, so the next minute tries again
s = { props: { LAST_START: String(100 * MIN) }, now: 131 * MIN, ny: '4 13:26', codes: [500, 500, 500], fills: [], calls: 0 };
r = load(s); r.api.checkFills(); assert.strictEqual(s.calls, 3); assert.ok(r.props.LAST_ERROR); assert.strictEqual(r.props.LAST_START, String(100 * MIN));
// market closed, no fill: nothing; a new fill: started at once and remembered
s = { props: { LAST_START: '0' }, now: 131 * MIN, ny: '6 13:26', codes: [204], fills: [], calls: 0 };
load(s).api.checkFills(); assert.strictEqual(s.calls, 0);
s = { props: { LAST_START: String(130 * MIN) }, now: 131 * MIN, ny: '6 13:26', codes: [204], fills: [fill('F1', 'new')], calls: 0 };
r = load(s); r.api.checkFills(); assert.strictEqual(s.calls, 1); assert.strictEqual(r.props.STARTED_FOR, '["F1"]');
console.log('ok');
