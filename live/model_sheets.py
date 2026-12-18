"""Model Sheets in Google Sheets with no Claude session (Kilian 2026-12-16: "alright move back to the google sheets if you can
do it cheaply now"; RULES 17).

The nightly pushes branch model-sheets (valuation/sheet_sync.py push): index.json {SYM: {google_id, file, md5, round,
model_target, research_target}} and each name's verified driver_model_SYM.xlsx (model_sheet.py verify == engine). This
script, run by .github/workflows/model_sheets.yml on that push, imports every changed file into its Google Sheet IN PLACE
(Drive files.update with the xlsx as media: Google converts it and replaces the Sheet's content; same id, same link, Version
history keeps each night), then reads Summary B6 (model target) and B8 (research target (12m)) back and requires both to equal
the engine's to the cent. state.json records what each Sheet holds; a failed import or check exits 1 (red run, GitHub mails).

  python3 live/model_sheets.py BRANCH_DIR      needs GOOGLE_SA_JSON (service account live-bot, editor on each Sheet)
"""
import json, os, sys, hashlib
from google.oauth2 import service_account
from google.auth.transport.requests import AuthorizedSession

XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
SCOPES = ['https://www.googleapis.com/auth/drive', 'https://www.googleapis.com/auth/spreadsheets']


def session():
    creds = service_account.Credentials.from_service_account_info(json.loads(os.environ['GOOGLE_SA_JSON']), scopes=SCOPES)
    return AuthorizedSession(creds)


def import_xlsx(s, gid, path):
    r = s.patch(f'https://www.googleapis.com/upload/drive/v3/files/{gid}', params={'uploadType': 'media', 'supportsAllDrives': 'true'},
                data=open(path, 'rb').read(), headers={'Content-Type': XLSX}, timeout=300)
    if not r.ok: raise RuntimeError(f'Drive import {r.status_code}: {r.text[:400]}')
    return r.json()


def targets(s, gid):
    r = s.get(f'https://sheets.googleapis.com/v4/spreadsheets/{gid}/values/Summary!B6:B8',
              params={'valueRenderOption': 'UNFORMATTED_VALUE'}, timeout=60)
    if not r.ok: raise RuntimeError(f'Sheets read {r.status_code}: {r.text[:400]}')
    v = r.json().get('values') or []
    num = lambda i: v[i][0] if len(v) > i and v[i] and isinstance(v[i][0], (int, float)) else None
    return num(0), num(2)


def main(d):
    idx = json.load(open(os.path.join(d, 'index.json')))
    sp = os.path.join(d, 'state.json'); state = json.load(open(sp)) if os.path.exists(sp) else {}
    s, bad = session(), []
    for sym, e in sorted(idx.items()):
        path = os.path.join(d, e['file'])
        md5 = hashlib.md5(open(path, 'rb').read()).hexdigest()
        if state.get(sym, {}).get('md5') == md5 and state[sym].get('ok'): continue
        try:
            import_xlsx(s, e['google_id'], path)
            b6, b8 = targets(s, e['google_id'])
            ok = b6 is not None and b8 is not None and round(b6, 2) == round(e['model_target'], 2) and round(b8, 2) == round(e['research_target'], 2)
            state[sym] = dict(md5=md5, round=e['round'], ok=ok, B6=b6, B8=b8, want=[e['model_target'], e['research_target']])
            print(f"{sym}: imported, B6 {b6} B8 {b8} vs engine {e['model_target']:.2f} {e['research_target']:.2f} {'OK' if ok else 'MISMATCH'}")
            if not ok: bad.append(sym)
        except Exception as x:
            state[sym] = dict(md5=None, round=e['round'], ok=False, error=str(x)[:300]); bad.append(sym); print(f'{sym}: FAILED {x}')
    json.dump(state, open(sp, 'w'), indent=1, sort_keys=True)
    if bad: print('FAILED:', ' '.join(bad)); sys.exit(1)
    print('every model Sheet holds its engine')


if __name__ == '__main__':
    main(sys.argv[1])
