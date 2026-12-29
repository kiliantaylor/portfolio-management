"""yahoo_day: the newest close Yahoo blanks in the evening, and what every reader does with it. python3 test_yahoo_day.py"""
import copy, datetime as dt, io, json, os, sys, tempfile, zoneinfo
V = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [V, os.path.join(V, 'scoring'), os.path.join(V, '..', 'routines'), os.path.join(V, '..', 'portfolio')]
import yahoo_day as Y
Z = zoneinfo.ZoneInfo; n = 0
def ok(c, what):
    global n; n += 1; assert c, what
def at(tz, d, h, m=0): return dt.datetime(2026, 12, d, h, m, tzinfo=Z(tz))
def ans(tz, days, closes, trade, price, end, start=None, kind='EQUITY'):
    ts = [int(at(tz, d, 9, 30).timestamp()) for d in days]; q = {k: [1.0] * len(days) for k in ('open', 'high', 'low', 'volume')}
    return dict(meta=dict(gmtoffset=int(at(tz, 22, 12).utcoffset().total_seconds()), regularMarketTime=int(trade.timestamp()), regularMarketPrice=price, instrumentType=kind,
                          currentTradingPeriod=dict(regular=dict(start=int((start or end.replace(hour=9, minute=0)).timestamp()), end=int(end.timestamp())))),
                timestamp=ts, indicators=dict(quote=[dict(q, close=list(closes))], adjclose=[dict(adjclose=list(closes))]))
NY, AM, TK, LN = 'America/New_York', 'Europe/Amsterdam', 'Asia/Tokyo', 'Europe/London'
# META as Yahoo answered on 2026-12-22 at 10:41 PM ET
meta = lambda: ans(NY, (18, 21, 22), (712.46, 722.49, None), at(NY, 22, 16), 732.04, at(NY, 22, 16))
night = at(NY, 22, 22, 41)
ok(Y.closes(meta(), night)[0]['2026-12-22'] == 732.04, 'the blanked close is filled'); r = Y.fill(meta(), night)
ok(r['indicators']['adjclose'][0]['adjclose'][-1] == 732.04 and r['indicators']['quote'][0]['open'] == [1.0] * 3, 'adjusted too, nothing else changed')
x = ans(NY, (18, 21, 22), (712.46, 722.49, None), at(NY, 22, 14), 730.0, at(NY, 22, 16)); ok(Y.closes(x, at(NY, 22, 14))[:2] == ({'2026-12-18': 712.46, '2026-12-21': 722.49}, {'2026-12-22'}), 'before the close it is not a close')
x = ans(NY, (18, 21, 22), (712.46, 722.49, 730.0), at(NY, 22, 14), 730.0, at(NY, 22, 16)); ok('2026-12-22' not in Y.closes(x, at(NY, 22, 14))[0], 'nor is the running price in the bar')
x = ans(NY, (18, 21, 22), (712.46, 722.49, None), at(NY, 21, 16), 722.49, at(NY, 22, 16)); ok(Y.closes(x, night)[1] == {'2026-12-22'}, 'last trade on another day fills nothing')
x = ans(NY, (22, 23, 24), (1.0, 2.0, None), at(NY, 24, 13), 3.0, at(NY, 24, 13)); ok(Y.closes(x, at(NY, 24, 13, 30))[0]['2026-12-24'] == 3.0, 'half day')
x = ans(NY, (18, 21), (712.46, 722.49), at(NY, 22, 16), 732.04, at(NY, 22, 16)); ok(Y.closes(x, night)[0]['2026-12-22'] == 732.04, 'the row left out altogether')
x = ans(NY, (18, 21, 22), (712.46, None, 732.04), at(NY, 22, 16), 732.04, at(NY, 22, 16)); ok(Y.closes(x, night)[1] == {'2026-12-21'}, 'an older blank stays blank')
full = ans(NY, (18, 21, 22), (712.46, 722.49, 732.04), at(NY, 22, 16), 732.0, at(NY, 22, 16)); ok(Y.fill(copy.deepcopy(full), night) == full, 'a full answer is left as it was')
asm = lambda: ans(AM, (18, 21, 22), (651.2, 642.0, None), at(AM, 22, 17, 37), 620.0, at(AM, 23, 17, 30)); ok(Y.closes(asm(), night)[0]['2026-12-22'] == 620.0, "Amsterdam's own close, not the day before")
x = ans(TK, (21, 22, 23), (40300.0, 39250.0, 37870.0), at(TK, 23, 12, 31), 37870.0, at(TK, 23, 15, 30)); c = Y.closes(x, night); ok(c[0] == {'2026-12-21': 40300.0, '2026-12-22': 39250.0} and c[1] == {'2026-12-23'}, 'Tokyo: the 22nd stays the 22nd, the open session is left out')
fx = ans(LN, (21, 22), (1342.4, 1331.5), at(LN, 22, 22, 30), 1331.5, at(LN, 22, 23, 59), kind='CURRENCY'); ok(Y.closes(fx, at(LN, 22, 22, 30))[0]['2026-12-22'] == 1331.5, 'a currency pair keeps its running rate')

# ---- the re-mark
import multiple_remark as M
real = dt.datetime
class Clock(dt.datetime):
    @classmethod
    def now(cls, tz=None): return night.astimezone(tz) if tz else night.replace(tzinfo=None)
Y.dt.datetime = Clock
A = {}
class R(io.BytesIO): pass
def uo(req, timeout=0):
    s = req.full_url.split('/chart/')[1].split('?')[0]
    if s not in A: raise OSError('down')
    return R(json.dumps(dict(chart=dict(result=[A[s]]))).encode())
import urllib.request; urllib.request.urlopen = uo; here = M.HERE; M.HERE = tempfile.mkdtemp(); os.mkdir(os.path.join(M.HERE, 'data'))
def raises(f, *words):
    try: f()
    except Exception as e: return all(w in str(e) for w in words)
    return False
late = lambda tk, tz, **k: ans(tz, (18, 21), (100.0, 101.0), at(tz, 21, 17), 101.0, at(tz, 23, 17), **k)
A.update({'META': meta(), 'ASM.AS': asm(), 'OLD.AS': late('', AM), '^AEX': asm(), 'HOL.DE': late('', AM), '^GDAXI': late('', AM), 'ZZ.L': late('', LN), 'GAP': ans(NY, (18, 21, 22), (1.0, None, 3.0), at(NY, 22, 16), 3.0, at(NY, 22, 16))})
D = '2026-12-22'
ok(M.close('META', D) == 732.04 and M.close('ASM.AS', D, False) == 620.0, 'the re-mark reads the official closes')
ok(raises(lambda: M.close('OLD.AS', D, False), 'OLD.AS', D, 'Twelve Data'), 'its exchange traded that day: named as missing, never the day before')
ok(M.close_day('HOL.DE', D, False) == (101.0, '2026-12-21'), 'exchange shut that day, on the evidence of its index: the last session')
ok(raises(lambda: M.close('ZZ.L', D, False), 'ZZ.L'), 'an exchange with no index listed: missing')
ok(raises(lambda: M.close('GAP', '2026-12-21', False), 'GAP'), 'an older blank is missing even when not exact')
ok(raises(lambda: M.close('NONE', D, False), 'NONE', 'down'), 'a failed feed says so')
ok(M.close('META', '2026-12-20', False) == 712.46, 'a Sunday struck date takes Friday')
del A['^GDAXI']; M._px.pop('^GDAXI'); M._why.pop('^GDAXI'); ok(raises(lambda: M.close('HOL.DE', D, False), 'HOL.DE'), 'index not read: no evidence, so missing')

A['KRW=X'] = ans(LN, (18, 21), (1338.8, 1342.4), at(LN, 21, 23, 59), 1342.4, at(LN, 23, 23, 59), kind='CURRENCY'); keep = M.PF.ev_fcf
M.PF.ev_fcf = lambda t, D, p, inputs=None, struck=None, fx=None: dict(x=p / fx('KRW=X')); ok(M.X('META', D, 'evfcf')['note'] == 'KRW=X: no 2026-12-22 rate, rate of 2026-12-21', 'an older currency rate is named'); M.PF.ev_fcf = keep

# ---- the other readers on the same blanked answer
import stake_marks, rec_log, preprint_log as PL, nightly, tape_hold, backfill_days
stake_marks.HERE = M.HERE; ok(stake_marks.close_on('META', D)[0] == 732.04, 'stake marks')
ok(rec_log.yahoo('META', D)[D][3] == 732.04, 'recommendation record')
ok(nightly.yahoo_bars('META', '2026-12-21') == [(D, [1.0, 1.0, 1.0, 732.04, 1.0])], 'daily price files')
ok(nightly.yahoo_bars('GAP', '2026-12-18')[0] == ('2026-12-21', None), 'an older blank is handed on, so the append can stop there')
ok(tape_hold.day_move('META', D)['last'] == 732.04, 'tape hold')
px = PL.yahoo_closes('META', '2026-12-15', D); ok(px[D] == 732.04 and PL.last_close(px, D, 'META') == 732.04, 'pre-print log')
ok(raises(lambda: PL.last_close({'2026-12-21': 1.0}, D, 'META'), 'META', D) and PL.before('2026-12-21') == '2026-12-18', 'and it never takes the day before')
night = at(NY, 23, 1); A['META'] = meta(); ok(backfill_days.yahoo('META', '2026-12-15').get(D, [0] * 4)[3] == 732.04, 'gap filler after midnight')
print(f'{n} checks passed')
