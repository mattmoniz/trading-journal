"""Frozen CONFIRM of register row 441's sub-split lead (register row 531): "Globex lull after a DOWN run continues down" on 10-year NQ 500-volume bars.
Stages: selftest (synthetic only) | counts (real bars, UNSIGNED: counts and spreads, never a mean) | run (WRITTEN, owner only; logs the look first, refuses a second run).
Run: scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/tape_state/globex_lull_confirm.py <selftest|counts|run>

THE LEAD, pinned from scripts/tape_state/lull_turn.py (the saved cells are scratch/tape_state/lull_turn.json, key DIFF|GLOBEX|DOWN|H10|dir and H20|dir):
  - Statistic (lull_turn.py:138-146 + :115-129): per trade day, mean over that day's lull events of the forward move MINUS the mean over that day's baseline bars of the same
    forward move; then the mean of those per-day differences. It is lull-minus-baseline, NOT a raw move. Saved: H10 +6.80 pt (t 2.44, halves +7.09 / +6.52),
    H20 +14.71 pt (t 3.74, halves +14.87 / +14.55), 88 days.
  - Direction: d = +1 if the prior-run move > 0 else -1 (lull_turn.py:92, :99); forward = d * (close[j] - open[e+1]) in points (fwd, :44-52). So for a DOWN run (d = -1)
    a positive number means price kept FALLING (a short wins). tag DOWN = prior move < 0.
  - t is day-blocked (stat(), :55-60): mean of per-day diffs / (sd(ddof=1) / sqrt(days)); the CI is validate.block_ci(per-day diffs). Not HAC, not per event.
  - Baseline (:100-112): every bar that is NOT inside any lull, same trade day, same session, same tag (prior-run sign), same forward measure, entry = the NEXT bar's open.
  - Activity (states.py:76 act = 1/(bar seconds+1) on volume bars; :44-56 rank): ActPct = midrank percentile of the bar's speed against the same 30-minute ET slot over
    the previous D_DAYS=10 trade dates plus today's EARLIER bars in that slot; fewer than MIN_SLOT=30 values -> the last LOOKBACK=300 bars (needs >= 30), else None
    (states.py:31, 42-52). A session's first bar gets no rank and joins no baseline (states.py:72). CAUSAL by construction (nothing after the bar enters its own rank).
  - Lull (lull_turn.py:14, :73-83): 3+ consecutive bars of ONE trade date with ActPct not None and <= 25. Event e = the lull's LAST bar; entry = bar e+1 open;
    one event per lull; skipped if e+1 is another trade date. Prior run (:30-41): close[s0-1] - close[last bar ending at or before t0[s0] - 60 min], in points, s0 = FIRST lull bar,
    same trade date only; zero -> skipped. Globex (:28-32): the event bar's START in 18:00..24:00 or 00:00..09:25 ET (m >= 1080 or m <= 565).
  - Forward (:44-52): j = min(e + H, last bar of the day), H in (10, 20); None if j <= e + 1. No time cut in Globex, so it can run past 09:30. NOTE the close used is bar e+H, i.e.
    H-1 bars after the entry bar e+1 (the brief's "10 / 20 bars after the entry bar" is off by one against the lead; the lead's definition is used, selftest pins it).
  FLAG (lookahead, hr-020): the event bar e is the lull's LAST bar, which is known only when bar e+1 has CLOSED as a fast bar (ActPct > 25); the entry is that bar's OPEN. The lead therefore
  conditions its entry on a bar it could not yet have seen. CLAUDE 2026-12-14 (before the look, hr-020): the COUNTED tests are the CAUSAL variant (event = the lull's 3rd bar,
  entry next open), 2 tests Holm 0.10: (1) lull-minus-baseline H20 down runs, (2) the tradeable short's net $ per day; the LEAD as found is shown beside (how much was hindsight).
Data: scratch/volbars500_10y/<date>.bars.tsv, columns idx, start_sec, end_sec (seconds since 18:00 ET of the day before), o, h, l, c (points), vol, bid, ask, ntrades, complete.
Window: trade dates 2016-09-12..2024-12-31 (2016-09-09 is warm-up only). Nothing from 2025-01-01 is read by selftest / counts / run (read_day asserts)."""
import bisect, glob, hashlib, json, os, subprocess, sys
from collections import deque
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('tape_state', 'msm', 'quant'):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', p))
import states as ST          # noqa: E402  midrank + the constants of the replay's Activity (hr-022)
import store as STORE        # noqa: E402  session_open_utc_us
import validate as QV        # noqa: E402  block_ci / hac_mean_test
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan'))
import zn_auction_concession as ZN  # noqa: E402  iv_close + prior_flag (hr-022): the context flags are that script's, imported

FAMILY = CLAIM = 'globex_lull_confirm_20261214'
PREREG, SCRIPT = 'docs/GLOBEX_LULL_CONFIRM_PREREG_20261214.md', 'scripts/tape_state/globex_lull_confirm.py'
CACHE = os.path.join(ROOT, 'scratch', 'volbars500_10y'); OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'globex_lull_confirm')
WARM_DAY, FIRST, LAST, HALF = '2016-09-09', '2016-09-12', '2024-12-31', '2021-01-01'
RV_LOOK, RV_MIN = 20, 10                                         # rel_volume: previous 20 sessions, at least 10 (the ZN script's RV_LOOK // 2)
HS, LULL_ACT, LULL_N, PRIOR_MIN = (10, 20), 25, 3, 60            # lull_turn.py:14
D_DAYS, MIN_SLOT, LOOKBACK = ST.D_DAYS, ST.MIN_SLOT, ST.LOOKBACK  # 10, 30, 300 (states.py:31)
USD_PT, COST_USD = 2.0, 2.0                                      # MNQ $2/point, $2 round trip (server/config/instruments.js)
ALPHA, POWER_Z = 0.10, 0.8416212335729143                        # one-sided 0.10 -> z 1.2816; 80% power -> z 0.8416
Z_ALPHA = 1.2815515655446004
SESS_GLOBEX = lambda m: m >= 18 * 60 or m <= 9 * 60 + 25         # lull_turn.py:30
ET = 'America/New_York'


def read_day(d, parity_ok=False):
    """The only reader of the cache: one trade date -> dict of arrays (times in UTC microseconds, prices in points). Asserts the confirm window."""
    assert parity_ok or d <= LAST, f'{d}: after {LAST}, the sealed / forward months are never read by this script'
    f = os.path.join(CACHE, d + '.bars.tsv')
    if not os.path.exists(f): return None
    b = np.loadtxt(f, delimiter='\t', ndmin=2)
    if b.size == 0: return None
    a = STORE.session_open_utc_us(d)
    return dict(td=d, t0=a + np.rint(b[:, 1] * 1e6).astype(np.int64), t1=a + np.rint(b[:, 2] * 1e6).astype(np.int64),
                o=b[:, 3], h=b[:, 4], l=b[:, 5], c=b[:, 6], vol=b[:, 7])


def cache_days():
    """Trade dates present in the cache inside [WARM_DAY, LAST], from file names (nothing is opened)."""
    ds = sorted(os.path.basename(f)[:10] for f in glob.glob(os.path.join(CACHE, '*.bars.tsv')))
    ds = [d for d in ds if WARM_DAY <= d <= LAST]; assert ds and ds[-1] <= LAST
    return ds


def et_clock(t0_us):
    """(slot, minute-of-day) in ET for UTC microsecond starts; tz-aware conversion, never a fixed offset."""
    t = pd.to_datetime(np.asarray(t0_us, dtype=np.int64), unit='us', utc=True).tz_convert(ET)
    m = (t.hour * 60 + t.minute).to_numpy()
    return (m // 30).astype(int), m.astype(int)


class ActState:
    """Streaming, CAUSAL ActPct with the replay's rule (states.py Baseline.rank / add / classify) but O(window) per bar: only the previous D_DAYS trade dates are kept per slot.
    Identical ranks to states.Baseline are asserted in the selftest on a multi-day synthetic series."""
    def __init__(self):
        self.days = deque(maxlen=D_DAYS)   # per previous trade date: {slot: [values]}
        self.tail = deque(maxlen=LOOKBACK)
        self.n_days = 0

    def day(self, bars):
        n = len(bars['t0']); slot, _ = et_clock(bars['t0'])
        act = 1e6 / (bars['t1'] - bars['t0'] + 1e6)                    # states.py:76 (1 / (seconds + 1))
        prior = {}                                                     # slot -> sorted previous-days values
        for dd in self.days:
            for s, v in dd.items(): prior.setdefault(s, []).extend(v)
        for s in prior: prior[s].sort()
        today = {}; out = np.full(n, np.nan)
        for i in range(1, n):                                          # bar 0 = session's first bar: no rank, joins nothing (states.py:72)
            s = int(slot[i]); v = float(act[i]); pv = prior.get(s, []); tv = today.get(s, []); tot = len(pv) + len(tv)
            if tot >= MIN_SLOT:
                lo = bisect.bisect_left(pv, v) + sum(1 for x in tv if x < v); hi = bisect.bisect_right(pv, v) + sum(1 for x in tv if x <= v)
                out[i] = 100.0 * (lo + 0.5 * (hi - lo)) / tot
            elif len(self.tail) >= 30:
                out[i] = ST.midrank(list(self.tail), v)
            today.setdefault(s, []).append(v); self.tail.append(v)
        self.days.append(today); self.n_days += 1
        return out


# ------------------------------------------------------------------ events and measures (one trade day at a time)
def lulls(act):
    """Runs of >= LULL_N consecutive bars with ActPct not NaN and <= LULL_ACT (lull_turn.py:73-83). Returns [(first, last)] and the in-lull mask."""
    n = len(act); ok = (~np.isnan(act)) & (act <= LULL_ACT) if n else np.zeros(0, bool); ev = []; i = 0; mask = np.zeros(n, bool)
    while i < n:
        if not ok[i]: i += 1; continue
        j = i
        while j + 1 < n and ok[j + 1]: j += 1
        if j - i + 1 >= LULL_N: ev.append((i, j)); mask[i:j + 1] = True
        i = j + 1
    return ev, mask


def prior_move(B, k):
    """lull_turn.py:34-41: close of bar k-1 minus the close of the last bar that ended at or before t0[k] - 60 min, same day, in points. None if absent."""
    if k - 1 < 0: return None
    cut = B['t0'][k] - PRIOR_MIN * 60 * 1_000_000; j = k - 1
    while j >= 0 and B['t1'][j] > cut: j -= 1
    if j < 0: return None
    return float(B['c'][k - 1] - B['c'][j])


def fwd(B, e, H):
    """lull_turn.py:44-52 (Globex: no time cut): RAW move = close[j] - open[e+1], j = min(e+H, last bar of the day); None if j <= e+1."""
    n = len(B['c']); j = min(e + H, n - 1)
    if j <= e + 1: return None
    return float(B['c'][j] - B['o'][e + 1])


def vol_cum(B):
    """Cumulative volume by session minute (minute 0 = 18:00 ET); bar volume lands in the minute its bar STARTS. Length 1441."""
    _, mins = et_clock(B['t0']); k = (mins - 18 * 60) % 1440; v = np.zeros(1440); np.add.at(v, k, B['vol'])
    return np.concatenate([[0.0], np.cumsum(v)])


def rel_vol(B, s0, cs, hist):
    """Volume in the 60 minutes before the lull began (bars STARTING in [start-60, start), cs = this day's vol_cum) over the median of the same session-clock window on the previous
    sessions in `hist` (vol_cum arrays, current day excluded, at most RV_LOOK, needs >= RV_MIN). All of it ends before the lull's first bar starts: causal. NaN if absent."""
    k = int((et_clock(B['t0'][s0:s0 + 1])[1][0] - 18 * 60) % 1440)
    if hist is None or k < 60 or len(hist) < RV_MIN: return float('nan')
    ref = float(np.median([h[k] - h[k - 60] for h in hist]))
    return float((cs[k] - cs[k - 60]) / ref) if ref > 0 else float('nan')


def day_record(B, act, rv_hist=None):
    """Everything one trade day contributes, Globex only. Events per variant: LEAD (event = lull's last bar, as found) and CAUSAL (event = the lull's 3rd bar).
    Event dict: pm (points, signed prior run), raw{H} = close - entry open (RAW, not direction-signed), e, s0, minute (ET minute of day of the event bar's start).
    Baseline: per (tag, H) sum / count of d * raw over non-lull Globex bars, plus abs."""
    n = len(act); ev, mask = lulls(act); _, mins = et_clock(B['t0']); cs = vol_cum(B); rec = dict(cs=cs, td=B['td'], n_bars=n, n_lulls=len(ev), LEAD=[], CAUSAL=[], base={})
    for variant in ('LEAD', 'CAUSAL'):
        for s0, last in ev:
            e = last if variant == 'LEAD' else s0 + LULL_N - 1
            if not SESS_GLOBEX(int(mins[e])): continue
            pm = prior_move(B, s0)
            if pm is None or pm == 0 or e + 1 >= n: continue
            rec[variant].append(dict(e=int(e), s0=int(s0), minute=int(mins[e]), rv=rel_vol(B, s0, cs, rv_hist), pm=pm, len=int(last - s0 + 1), raw={H: fwd(B, e, H) for H in HS}))
    for i in range(n - 1):
        if mask[i] or not SESS_GLOBEX(int(mins[i])): continue
        pm = prior_move(B, i)
        if pm is None or pm == 0: continue
        d = 1 if pm > 0 else -1
        for H in HS:
            r = fwd(B, i, H)
            if r is None: continue
            for tag in ('ALL', 'UP' if d > 0 else 'DOWN'):
                c = rec['base'].setdefault((tag, H), [0.0, 0.0, 0]); c[0] += d * r; c[1] += abs(r); c[2] += 1
    return rec


def signed(ev, H):
    """Forward move in the prior run's direction (the lead's d * raw); None if the horizon is not available."""
    r = ev['raw'][H]
    return None if r is None else (1 if ev['pm'] > 0 else -1) * r


def per_day_series(recs, variant, tag, H, lo=FIRST, hi=LAST):
    """Per-day lull mean minus per-day baseline mean (lull_turn.py:129-145), over days with both. Returns {date: diff}. tag: 'DOWN' / 'UP' / 'ALL'."""
    out = {}
    for r in recs:
        if not (lo <= r['td'] <= hi): continue
        v = [signed(e, H) for e in r[variant] if (tag == 'ALL' or (e['pm'] < 0) == (tag == 'DOWN'))]
        v = [x for x in v if x is not None]; b = r['base'].get((tag, H))
        if v and b and b[2]: out[r['td']] = float(np.mean(v) - b[0] / b[2])
    return out


def spread(x):
    """Standard deviation ONLY (ddof 1): the counts stage never returns or prints a mean of a forward move."""
    x = np.asarray(x, float); return float(np.std(x, ddof=1)) if len(x) > 1 else None


def scan(days, skip_days=frozenset(), parity_ok=False, keep_first=FIRST):
    """Stream the days in order (warm-up included so Activity and the volume history have a past), yielding one day_record per day in the window; skip_days feed Activity but yield no events
    and stay out of the volume history (their session is partial)."""
    st = ActState(); hist = deque(maxlen=RV_LOOK)
    for d in days:
        B = read_day(d, parity_ok)
        if B is None: continue
        act = st.day(B); rec = day_record(B, act, list(hist))
        if d not in skip_days: hist.append(rec['cs'])
        if d < keep_first: continue
        rec.pop('cs')
        if d in skip_days: rec['LEAD'] = []; rec['CAUSAL'] = []; rec['base'] = {}
        yield rec


def roll_skip_days():
    """Days whose evening session is missing (a roll between the two calendar days drops it; the manifest says which): their Globex session is partial, so they yield no events."""
    m = pd.read_csv(os.path.join(CACHE, 'manifest.csv'))
    return set(m.date[(m.evening_missing.astype(bool)) | (m.evening_other_contract.astype(bool))])


# ------------------------------------------------------------------ selftest (synthetic bars only, no cache file is opened except the manifest-free guard checks)
def synth(td, n=130, step=60, start_min=19 * 60, drift=-2.0, dur=40.0):
    """n bars, one every `step` seconds from start_min ET (clock of the evening before td), bar i: open = previous close, close = open + drift (points); each bar lasts `dur` seconds."""
    a = STORE.session_open_utc_us(td) + (start_min - 18 * 60) * 60 * 1_000_000
    t0 = a + np.arange(n, dtype=np.int64) * step * 1_000_000; c = 20000.0 + drift * np.arange(1, n + 1); o = np.concatenate([[20000.0], c[:-1]])
    return dict(td=td, t0=t0, t1=t0 + int(dur * 1e6), o=o, h=np.maximum(o, c), l=np.minimum(o, c), c=c, vol=np.full(n, 500.0))


def lead_bars(B):
    """The same synthetic day in lull_turn.py's bar format (quarter-tick ints, 'td')."""
    return [dict(t0=int(B['t0'][i]), t1=int(B['t1'][i]), o=int(round(B['o'][i] * 4)), c=int(round(B['c'][i] * 4)), td=B['td']) for i in range(len(B['c']))]


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    import lull_turn as LT            # the lead's own functions (hr-022): the statistic is compared against them, not re-derived
    # 1. lull rule: 3+ consecutive bars <= 25, NaN breaks, 2 bars is not a lull
    a = np.array([50, 10, 10, 10, 50, 10, 10, 50, 5, 5, 5, 5, 5, np.nan, 5, 5, 5], float); ev, m = lulls(a)
    chk('lull = 3+ consecutive bars with Activity <= 25 (a 2-bar run and a NaN-broken run are handled; 25.0 counts)', ev == [(1, 3), (8, 12), (14, 16)] and m.sum() == 3 + 5 + 3 and lulls(np.array([25.0, 25.0, 25.0]))[0] == [(0, 2)] and lulls(np.array([25.1] * 4))[0] == [])
    # 2. event = the lull's last bar, entry = next bar's open, one per lull; prior run, H10 / H20 as the lead defines them (hand-checked numbers)
    B = synth('2024-03-05'); act = np.full(len(B['c']), 60.0); act[80:84] = 10.0; r = day_record(B, act); e = r['LEAD'][0]
    chk('one event per lull, LEAD event = last lull bar (83), CAUSAL event = the 3rd lull bar (82)', len(r['LEAD']) == 1 and e['e'] == 83 and len(r['CAUSAL']) == 1 and r['CAUSAL'][0]['e'] == 82 and e['s0'] == 80)
    chk('prior run = close[s0-1] - close of the last bar that ended <= t0[s0]-60 min (bar 19): -2 x 60 = -120 pt, down', abs(e['pm'] - (-120.0)) < 1e-9 and abs(prior_move(B, 80) - (B['c'][79] - B['c'][19])) < 1e-9)
    chk('H10 / H20 raw move = close[e+H] - open[e+1] (lead: H bars after the EVENT bar), here -20 / -40 pt; signed in the run direction (down run) = +20 / +40 (price kept falling = a short wins)',
        abs(e['raw'][10] - (B['c'][93] - B['o'][84])) < 1e-9 and abs(e['raw'][10] + 20) < 1e-9 and abs(e['raw'][20] + 40) < 1e-9 and abs(signed(e, 10) - 20) < 1e-9 and abs(signed(e, 20) - 40) < 1e-9)
    # 3. identical to the lead's functions on the same synthetic day (prior move, forward, session, the stat())
    LB = lead_bars(B); idx = {B['td']: list(range(len(LB)))}
    chk('prior_move equals lull_turn.prior_move on the same bars', abs(LT.prior_move(LB, 80, idx) - prior_move(B, 80)) < 1e-9)
    lf = LT.fwd(LB, 83, -1, 20, 'GLOBEX'); chk('forward equals lull_turn.fwd (d=-1, H20): signed and abs', lf is not None and abs(lf[0] - signed(e, 20)) < 1e-9 and abs(lf[1] - abs(e['raw'][20])) < 1e-9)
    chk('event at the end of the day: a forward move needs j > e+1, else None (both implementations)', fwd(B, 128, 10) is None and LT.fwd(LB, 128, -1, 10, 'GLOBEX') is None and fwd(B, 126, 10) is not None and LT.fwd(LB, 126, -1, 10, 'GLOBEX') is not None)
    # 4. Globex window = event bar START 18:00..09:25 ET, tz-aware (across a DST change too)
    cl = lambda td, mn: int(et_clock(np.array([STORE.session_open_utc_us(td) + (mn - 18 * 60) * 60 * 1_000_000]))[1][0])
    chk('Globex: 18:00 yes, 17:59 no, 09:25 yes, 09:26 no, 00:00 yes, 12:00 no', all(SESS_GLOBEX(x) == y for x, y in [(1080, True), (1079, False), (565, True), (566, False), (0, True), (720, False)]))
    chk('tz-aware clock: a bar 18:00 ET the day before is minute 1080 both in winter and across the March DST change, and LT.session agrees',
        cl('2024-03-05', 1080) == 1080 and cl('2024-03-12', 1080) == 1080 and cl('2024-03-12', 1080 + 6 * 60) == 0 and cl('2024-03-10', 1080 + 6 * 60) == 0
        and LT.session(dict(t0=int(B['t0'][83]))) == 'GLOBEX')
    Bd = synth('2024-03-05', start_min=8 * 60 + 40, n=130); actd = np.full(130, 60.0); actd[80:84] = 10.0   # 08:40 + 83 min = 10:03 ET: RTH, not an event
    chk('a lull in RTH hours (event bar 10:03 ET) yields no Globex event', day_record(Bd, actd)['LEAD'] == [])
    # 5. up run mirror, and a lull that turns (negative signed)
    Bu = synth('2024-03-05', drift=2.0); ru = day_record(Bu, act)['LEAD'][0]
    chk('an UP run that keeps rising: pm +120, signed +20 / +40 (tag UP); the same prices flipped give signed of the same size', ru['pm'] > 0 and abs(signed(ru, 10) - 20) < 1e-9 and abs(signed(ru, 20) - 40) < 1e-9)
    Bt = synth('2024-03-05'); Bt['c'][84:] = Bt['c'][83] + 2.0 * np.arange(1, 130 - 84 + 1); Bt['o'] = np.concatenate([[20000.0], Bt['c'][:-1]]); rt = day_record(Bt, act)['LEAD'][0]
    chk('a down run that turns up after the lull: signed move negative (turn = negative, the lead sign convention)', signed(rt, 10) < 0 and signed(rt, 20) < 0)
    # 6. one event per lull with two lulls, lulls shorter than 3 give none; baseline excludes lull bars
    act2 = np.full(130, 60.0); act2[80:87] = 10.0; act2[100:103] = 10.0; act2[110:112] = 10.0; r2 = day_record(B, act2)
    chk('7-bar lull + 3-bar lull + 2-bar run: 2 events per variant, n_lulls 2', len(r2['LEAD']) == 2 and len(r2['CAUSAL']) == 2 and r2['n_lulls'] == 2 and r2['LEAD'][0]['e'] == 86 and r2['LEAD'][0]['len'] == 7)
    nb = sum(v[2] for (tg, H), v in r2['base'].items() if tg == 'DOWN' and H == 10)
    chk('baseline = non-lull Globex bars with a prior run and a 10-bar forward move (lull bars 80-86 and 100-102 excluded)', nb == len([i for i in range(129) if not (80 <= i <= 86 or 100 <= i <= 102) and prior_move(B, i) is not None and fwd(B, i, 10) is not None]))
    # 7. causal Activity: a later day cannot change an earlier day's Activity; and identical to states.Baseline / classify
    rng = np.random.default_rng(3); days = [f'2024-02-{d:02d}' for d in (6, 7, 8, 9, 12, 13, 14, 15, 16, 20, 21, 22)]
    def rand_day(td, scale=1.0):
        n = 400; gaps = rng.exponential(30.0 * scale, n); t0 = STORE.session_open_utc_us(td) + np.cumsum(gaps * 1e6).astype(np.int64); dur = rng.exponential(25.0 * scale, n) * 1e6
        c = 20000 + np.cumsum(rng.normal(0, 1, n)); return dict(td=td, t0=t0, t1=t0 + dur.astype(np.int64), o=np.concatenate([[20000.0], c[:-1]]), h=c + 1, l=c - 1, c=c, vol=np.full(n, 500.0))
    D = [rand_day(d) for d in days]; s1 = ActState(); A1 = [s1.day(x) for x in D]
    D2 = D[:-1] + [rand_day(days[-1], scale=9.0)]; s2 = ActState(); A2 = [s2.day(x) for x in D2]
    chk('Activity is causal: replacing the LAST day with a very different one leaves every earlier day identical', all(np.array_equal(A1[i], A2[i], equal_nan=True) for i in range(len(days) - 1)) and not np.array_equal(A1[-1], A2[-1], equal_nan=True))
    series = []
    for x in D:
        for i in range(len(x['c'])): series.append(dict(t0=int(x['t0'][i]), t1=int(x['t1'][i]), o=int(x['o'][i] * 4), h=int(x['h'][i] * 4), l=int(x['l'][i] * 4), c=int(x['c'][i] * 4), vol=500, buy=250, sell=250, ntr=10))
    ST.classify(series, 'v500'); ref = np.array([b['ActPct'] if b.get('ActPct') is not None else np.nan for b in series]); mine = np.concatenate(A1)
    chk(f'ActPct equals states.classify ActPct on a 12-day synthetic series ({len(mine)} bars, {int(np.isnan(mine).sum())} unranked; max abs diff {np.nanmax(np.abs(ref - mine)):.2e})', np.array_equal(np.isnan(ref), np.isnan(mine)) and np.nanmax(np.abs(ref - mine)) < 1e-9)
    # 8. day-blocking: the statistic is the mean of per-DAY (lull minus baseline) differences; many events on one day count once
    mk = lambda td, vals, bs, bn: dict(td=td, LEAD=[dict(pm=-1.0, raw={10: -v, 20: -v}) for v in vals], CAUSAL=[], base={('DOWN', 10): [bs, 0.0, bn], ('DOWN', 20): [bs, 0.0, bn]})
    recs = [mk('2020-01-02', [10, 10, 10, 10], 4 * 1.0, 4)] + [mk(f'2020-02-{k:02d}', [k + 1], 3 * 1.0, 3) for k in range(1, 12)]; sr = per_day_series(recs, 'LEAD', 'DOWN', 10)
    chk('day-blocked: day 1 (4 events of +10, baseline +1) = +9, days 2-12 (one event of +2..+12, baseline +1) = +1..+11; statistic = mean of the 12 days = 6.25 (not the event mean 7.8)',
        len(sr) == 12 and abs(sr['2020-01-02'] - 9) < 1e-9 and abs(np.mean(list(sr.values())) - 6.25) < 1e-9)
    chk('lead stat() on the same per-day series gives the same mean and t (day mean / (sd ddof1 / sqrt(n)))', abs(LT.stat({k: [v] for k, v in sr.items()}, list(sr))['day_mean'] - 6.25) < 1e-9)
    chk('spread() returns the sd only (ddof 1) and the counts stage has no mean-returning helper', abs(spread([1, 2, 3, 4]) - np.std([1, 2, 3, 4], ddof=1)) < 1e-12)
    # 8b. run-stage helpers on synthetic per-day records (never real data): statistic, halves, trade net, placebo, filters
    rs = [dict(td=f'{2019 + k // 8}-{1 + k % 8:02d}-05', LEAD=[dict(pm=-1.0, minute=1200 if k % 2 else 500, raw={10: -3.0, 20: -6.0 - k % 3})] * 2, CAUSAL=[], base={('DOWN', 10): [3.0, 0.0, 3], ('DOWN', 20): [3.0, 0.0, 3]}) for k in range(24)]
    so = stat_of(per_day_series(rs, 'LEAD', 'DOWN', 20)); tn = trade_net(rs, 'LEAD', 'DOWN'); pl = placebo(rs, n=200); fo = series_filtered(rs, 'LEAD', 'DOWN', 20, lambda e: e['minute'] >= 1110)
    chk('stat_of / trade_net / placebo / series_filtered run on synthetic records and agree with hand numbers (day mean 6.0+k%3-1 average 6.0; net = 2 x (6+k%3) - 2 per trade; evening filter keeps 12 of 24 days)',
        so['days'] == 24 and abs(so['day_mean'] - 6.0) < 1e-9 and tn['n'] == 48 and abs(tn['net_usd_per_trade'] - (2 * 7 - 2)) < 1e-9 and len(fo) == 12 and pl['days'] == 24 and abs(pl['real_gross_pt'] - 7.0) < 1e-9)
    mk = lambda p, a, h1, h2: dict(all=dict(p_one=p, day_mean=a), first_half=dict(day_mean=h1), second_half=dict(day_mean=h2))
    j1 = judge(dict(COUNTED_CAUSAL_DOWN_H20=mk(0.05, 1.0, 1.0, -1.0), COUNTED_CAUSAL_SHORT_NET_H20=mk(0.5, 1.0, 1.0, 1.0)))
    j2 = judge(dict(COUNTED_CAUSAL_DOWN_H20=mk(0.04, 1.0, 1.0, 1.0), COUNTED_CAUSAL_SHORT_NET_H20=mk(0.08, 1.0, 1.0, 1.0)))
    j3 = judge(dict(COUNTED_CAUSAL_DOWN_H20=mk(0.08, 1.0, 1.0, 1.0), COUNTED_CAUSAL_SHORT_NET_H20=mk(0.5, 1.0, 1.0, 1.0)))
    chk('judge (2 tests Holm 0.10): one half negative = NOT SHOWN; p .04/.08 both PASS (Holm .08/.08); p .08 + .5 = LEAN (Holm .16) / NOT SHOWN',
        j1['COUNTED_CAUSAL_DOWN_H20']['verdict'] == 'NOT SHOWN' and j2['COUNTED_CAUSAL_DOWN_H20']['verdict'] == 'PASS' and j2['COUNTED_CAUSAL_SHORT_NET_H20']['verdict'] == 'PASS'
        and j3['COUNTED_CAUSAL_DOWN_H20']['verdict'] == 'LEAN' and j3['COUNTED_CAUSAL_SHORT_NET_H20']['verdict'] == 'NOT SHOWN')
    # 8c. context flags: trade-date mapping (an evening event belongs to the NEXT trade date and sees the close of the evening's own calendar day) and rel_volume
    idx_d = pd.bdate_range('2023-01-02', '2024-03-08'); ser = pd.Series(15.0, index=idx_d); ser.loc['2024-03-05'] = 30.0; ser.loc['2024-03-06'] = 5.0   # 03-05 close high, 03-06 close low, rest 15
    tdate = lambda y, mo, dd, hh, mm: ST.trade_date(int(pd.Timestamp(y, mo, dd, hh, mm, tz=ET).timestamp() * 1e6))
    t_eve, t_morn = tdate(2024, 3, 5, 20, 0), tdate(2024, 3, 6, 2, 0)
    f_eve, f_morn = ZN.prior_flag(ser, [t_eve])[0], ZN.prior_flag(ser, [t_morn])[0]; f_next = ZN.prior_flag(ser, [tdate(2024, 3, 6, 20, 0)])[0]
    chk(f'event 20:00 ET on D (trade date {t_eve}) and event 02:00 ET on D+1 (trade date {t_morn}) both see D\'s close (high -> flag 1); an event the next evening sees D+1\'s close (low -> flag 0)',
        t_eve == t_morn == '2024-03-06' and f_eve == 1.0 and f_morn == 1.0 and f_next == 0.0)
    sun = ZN.prior_flag(ser, [tdate(2024, 3, 3, 19, 0)])   # Sunday 19:00 ET -> Monday trade date -> the Friday close (03-01), here the flat 15 series: not above its median
    chk('Sunday-evening event: trade date Monday, prior close = Friday\'s (strictly before the trade date)', tdate(2024, 3, 3, 19, 0) == '2024-03-04' and sun[0] == 0.0)
    Bv = synth('2024-03-05'); cs_ = vol_cum(Bv); chk('vol_cum: one 500-contract bar per minute from 18:00 -> 60 minutes hold 30000', abs((cs_[160] - cs_[100]) - 30000) < 1e-9 and len(cs_) == 1441)
    h12 = [np.arange(1441, dtype=float) for _ in range(12)]; cur = 2.0 * np.arange(1441, dtype=float)
    chk('rel_volume: window / median(same window, previous sessions): 120 / 60 = 2 (>1); under 10 prior sessions or the first hour of the session = NaN; the window ends before the lull bar starts',
        abs(rel_vol(Bv, 40, cur, h12) - 2.0) < 1e-9 and np.isnan(rel_vol(Bv, 40, cur, h12[:9])) and np.isnan(rel_vol(synth('2024-03-05', start_min=18 * 60 + 10), 5, cur, h12)) and abs(rel_vol(Bv, 40, cur, h12) - (cur[100] - cur[40]) / 60.0) < 1e-9)
    # 9. window guards
    try: read_day('2025-01-02'); g = False
    except AssertionError: g = True
    ds = cache_days(); chk(f'read_day refuses 2025-01-02; cache_days = {ds[0]}..{ds[-1]} ({len(ds)} files), none after {LAST}', g and ds[-1] <= LAST and ds[0] == WARM_DAY)
    chk('USD per point 2, round trip cost 2 dollars = 1.0 point', USD_PT == 2.0 and COST_USD / USD_PT == 1.0)
    print(f'selftest {sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


# ------------------------------------------------------------------ parity (replay bars vs cache bars on the lead's own explore days: bar and Activity agreement, event COUNTS only)
def parity():
    """Overlap days 2026-07-10..2026-12-09 exist in both the replay store (scratch/tape_state/bars_*.json) and the cache. Compares bar counts, matched-bar closes, ActPct and Globex event counts. No forward move is computed."""
    a, b = '2026-07-10', '2026-12-09'; ds = [d for d in cache_days_all() if a <= d <= b]; rj = [d for d in ds if os.path.exists(os.path.join(ROOT, 'scratch', 'tape_state', f'bars_{d}.json'))]
    series = []
    for d in rj: series.extend(json.load(open(os.path.join(ROOT, 'scratch', 'tape_state', f'bars_{d}.json')))['v500'])
    series.sort(key=lambda x: x['t0']); ST.classify(series, 'v500'); rp = {x['t0']: x for x in series}
    st = ActState(); nb_c = nb_r = match = closeok = 0; diffs = []; lull_c = {}; lull_r = {}
    for d in ds:
        B = read_day(d, parity_ok=True); act = st.day(B); nb_c += len(act)
        for i in range(len(act)):
            x = rp.get(int(B['t0'][i]))
            if x is not None:
                match += 1; closeok += int(abs(x['c'] / 4 - B['c'][i]) < 1e-9)
                if x.get('ActPct') is not None and not np.isnan(act[i]): diffs.append(abs(x['ActPct'] - act[i]))
        if d >= '2026-07-24':
            rec = day_record(B, act); lull_c[d] = (rec['n_lulls'], sum(1 for e in rec['LEAD'] if e['pm'] < 0 and e['raw'][20] is not None))
    # the replay's own lull counts on the same days, by its own code path (lull_turn.py:73-83): events only
    idx = {}
    for i, x in enumerate(series): idx.setdefault(x['td'], []).append(i)
    import lull_turn as LT
    for td, ix in idx.items():
        if td < '2026-07-24' or td > b: continue
        run = []; ev = []
        for i in ix + [None]:
            ok = i is not None and series[i].get('ActPct') is not None and series[i]['ActPct'] <= LULL_ACT
            if ok: run.append(i); continue
            if len(run) >= LULL_N: ev.append((run[0], run[-1]))
            run = []
        n20 = 0
        for s0, e in ev:
            pm = LT.prior_move(series, s0, idx)
            if LT.session(series[e]) == 'GLOBEX' and pm is not None and pm < 0 and e + 1 < len(series) and series[e + 1]['td'] == td and LT.fwd(series, e, -1, 20, 'GLOBEX') is not None: n20 += 1
        lull_r[td] = (len(ev), n20)
    dd = np.array(diffs); common = sorted(set(lull_c) & set(lull_r))
    res = dict(days=len(ds), replay_days=len(rj), bars_cache=nb_c, bars_replay=len(series), matched_t0=match, matched_close_equal=closeok, act_pairs=len(diffs),
               act_abs_diff_mean=round(float(dd.mean()), 3), act_abs_diff_p90=round(float(np.quantile(dd, 0.9)), 3), act_within_5=round(float((dd <= 5).mean()), 4),
               lulls_cache=sum(lull_c[d][0] for d in common), lulls_replay=sum(lull_r[d][0] for d in common),
               globex_down_events_h20_cache=sum(lull_c[d][1] for d in common), globex_down_events_h20_replay=sum(lull_r[d][1] for d in common), lead_saved_n=378)
    print(json.dumps(res, indent=1)); return res


def cache_days_all():
    return sorted(os.path.basename(f)[:10] for f in glob.glob(os.path.join(CACHE, '*.bars.tsv')))



# ------------------------------------------------------------------ context splits (DESCRIBED ONLY, never counted): stress, iv_level, rel_volume; all known before the event's entry
def attach_ctx(recs):
    """Adds e['stress'] (VIX9D/VIX prior close above its trailing 250-close median), e['iv'] (VXN prior close above its trailing 250 median) and e['rvf'] (rel_volume > 1); 1.0 / 0.0 / NaN.
    'Prior close' = the last daily close STRICTLY before the event's trade date (an evening event belongs to the next trade date, so it sees that evening's own 16:15 close)."""
    vix, v9, vxn = ZN.iv_close('VIX'), ZN.iv_close('VIX9D'), ZN.iv_close('VXN'); r9 = (v9 / vix).dropna(); days = [r['td'] for r in recs]
    st, iv = ZN.prior_flag(r9, days), ZN.prior_flag(vxn, days)
    for r, a, b in zip(recs, st, iv):
        for v in ('LEAD', 'CAUSAL'):
            for e in r[v]: e['stress'], e['iv'], e['rvf'] = float(a), float(b), (float('nan') if np.isnan(e['rv']) else float(e['rv'] > 1.0))
    return recs


CTXS = ('stress', 'iv', 'rvf')


def ctx_counts(recs, variant='LEAD', tag='DOWN'):
    """Unsigned: how many events (with an H20 move) fall in high / low / NaN of each context."""
    ev = [e for r in recs for e in r[variant] if (e['pm'] < 0) == (tag == 'DOWN') and e['raw'][20] is not None]
    return {c: dict(high=sum(1 for e in ev if e[c] == 1.0), low=sum(1 for e in ev if e[c] == 0.0), nan=sum(1 for e in ev if np.isnan(e[c]))) for c in CTXS}


def ctx_split(recs, variant='LEAD', tag='DOWN', H=20):
    """DESCRIBED ONLY, no verdict: per context, high / low: n events, mean H20 points in the run direction (gross, no baseline), and mean net dollars per trade (x $2 - $2), plus n nights."""
    out = {}
    for c in CTXS:
        out[c] = {}
        for nm, val in (('high', 1.0), ('low', 0.0)):
            v = [(r['td'], signed(e, H)) for r in recs for e in r[variant] if (e['pm'] < 0) == (tag == 'DOWN') and e[c] == val and signed(e, H) is not None]; m = float(np.mean([x for _, x in v])) if v else None
            out[c][nm] = dict(n=len(v), nights=len({t for t, _ in v}), mean_pt=None if m is None else round(m, 2), mean_net_usd=None if m is None else round(m * USD_PT - COST_USD, 2))
    return out


# ------------------------------------------------------------------ counts (real bars, UNSIGNED): counts and spreads, never a mean of a forward move
def mde(sd, n):
    """Detectable true mean, one-sided alpha 0.10, 80% power, for a mean of n independent values with sd `sd`."""
    return None if sd is None or n < 2 else round((Z_ALPHA + POWER_Z) * sd / np.sqrt(n), 2)


def counts_for(recs, variant, tag):
    ev = [(r['td'], e) for r in recs for e in r[variant] if (e['pm'] < 0) == (tag == 'DOWN')]; ev20 = [(td, e) for td, e in ev if e['raw'][20] is not None]
    by_year, by_night = {}, {}
    for td, e in ev20: by_year[td[:4]] = by_year.get(td[:4], 0) + 1; by_night[td] = by_night.get(td, 0) + 1
    per_night = np.array(list(by_night.values())); raw20 = [e['raw'][20] for _, e in ev20]
    night_mean_sd = spread([np.mean([x['raw'][20] for t, x in ev20 if t == td]) for td in by_night])      # sd of per-night means (a spread; the means themselves are not kept)
    diff = per_day_series(recs, variant, tag, 20); sd_day = spread(list(diff.values())); n_day = len(diff)
    h = {}
    for nm, lo, hi in (('first', FIRST, '2020-12-31'), ('second', HALF, LAST)):
        dh = per_day_series(recs, variant, tag, 20, lo, hi); h[nm] = dict(days=len(dh), mde=mde(spread(list(dh.values())), len(dh)))
    return dict(events=len(ev), events_with_h20=len(ev20), per_year=dict(sorted(by_year.items())), nights_with_events=len(by_night), events_per_night_median=float(np.median(per_night)) if len(per_night) else None,
                events_per_night_max=int(per_night.max()) if len(per_night) else None, sd_h20_per_event_pt=round(spread(raw20), 2), sd_h20_per_night_mean_pt=round(night_mean_sd, 2),
                sd_per_day_diff_pt=round(sd_day, 2), days_in_statistic=n_day, mde_pt_per_day_diff_design=mde(sd_day, n_day), mde_usd=round(mde(sd_day, n_day) * USD_PT, 2),
                mde_pt_naive_per_event=mde(spread(raw20), len(raw20)), mde_pt_per_night_mean=mde(night_mean_sd, len(by_night)), halves_mde_pt=h)


def counts():
    days = cache_days(); skip = roll_skip_days() & set(days); recs = list(scan(days, skip)); win = attach_ctx([r for r in recs if FIRST <= r['td'] <= LAST])
    assert win and win[-1]['td'] <= LAST and win[0]['td'] >= FIRST
    res = dict(window=f'{FIRST}..{LAST}', warm_day=WARM_DAY, days_read=len(win), days_no_events_roll_or_missing_evening=len([d for d in skip if FIRST <= d <= LAST]),
               lull_days=sum(1 for r in win if r['n_lulls']), lulls_all_sessions=sum(r['n_lulls'] for r in win), cost_pt=COST_USD / USD_PT, cost_usd=COST_USD, lead_h20_pt=14.71, lead_h10_pt=6.8)
    for v in ('LEAD', 'CAUSAL'):
        for tag in ('DOWN', 'UP'): res[f'{v}_{tag}'] = counts_for(win, v, tag); res[f'{v}_{tag}']['context_counts_h20_events'] = ctx_counts(win, v, tag)
    res['mde_vs_lead_h20'] = round(14.71 / res['LEAD_DOWN']['mde_pt_per_day_diff_design'], 2)
    res['mde_basis'] = ('one-sided alpha 0.10 + 80% power: (1.2816 + 0.8416) x sd / sqrt(n_days), where sd = the sd of the PER-DAY (lull mean - baseline mean) differences, the statistic\'s own unit '
                        '(day-blocked by construction: a night with many events counts once); sd_per_event / sd_per_night_mean are shown for contrast')
    os.makedirs(OUT, exist_ok=True); json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1)); return res


# ------------------------------------------------------------------ run (WRITTEN, not executed by the builder: owner only, refuses a second run)
def series_filtered(recs, variant, tag, H, keep=lambda e: True, lo=FIRST, hi=LAST):
    """per_day_series restricted to events passing keep(e) (the baseline stays the whole day's Globex baseline)."""
    sub = [dict(r, **{variant: [e for e in r[variant] if keep(e)]}) for r in recs]
    return per_day_series(sub, variant, tag, H, lo, hi)


def stat_of(ser):
    d = [ser[k] for k in sorted(ser)]
    if len(d) < 12: return dict(days=len(d))
    a = np.array(d); se = a.std(ddof=1) / np.sqrt(len(a)); h = QV.hac_mean_test(a)
    return dict(days=len(a), day_mean=round(float(a.mean()), 2), ci90=[round(v, 2) for v in QV.block_ci(a)], t_dayblocked=round(float(a.mean() / se), 2), hac_t=round(h['t'], 2), p_one=round(h['p_one'], 4))


def trade_net(recs, variant, tag, H=20, ev_ok=lambda e: True):
    """Tradeable version: short (down run) / long (up run) 1 MNQ at the entry open, exit at the close H bars after the event bar, $2 per point, $2 round trip. sum(pnl)/N (hr-062) + day-blocked CI of the per-day mean."""
    pn = {}
    for r in recs:
        for e in r[variant]:
            s = signed(e, H)
            if s is not None and ((e['pm'] < 0) == (tag == 'DOWN')) and ev_ok(e): pn.setdefault(r['td'], []).append(s * USD_PT - COST_USD)
    allv = [x for v in pn.values() for x in v]
    if len(pn) < 12: return dict(n=len(allv))
    dm = np.array([np.mean(pn[k]) for k in sorted(pn)])
    return dict(n=len(allv), days=len(pn), net_usd_per_trade=round(float(np.sum(allv) / len(allv)), 2), ci90_day_mean=[round(v, 2) for v in QV.block_ci(dm)], hit=round(float(np.mean(np.array(allv) > 0)), 3))


def trade_day_series(recs, variant, tag, H=20, lo=FIRST, hi=LAST):
    """Per trade day: mean net $ of the tradeable trade (short a down run / long an up run, 1 MNQ, entry open, close H bars on, $2 a point, $2 round trip)."""
    pn = {}
    for r in recs:
        if not (lo <= r['td'] <= hi): continue
        for e in r[variant]:
            s_ = signed(e, H)
            if s_ is not None and ((e['pm'] < 0) == (tag == 'DOWN')): pn.setdefault(r['td'], []).append(s_ * USD_PT - COST_USD)
    return {k: float(np.mean(v)) for k, v in pn.items()}


def placebo(recs, variant='LEAD', tag='DOWN', H=20, n=2000, seed=7):
    """Random side on the same events: per-day mean of random-signed raw moves, averaged over days, versus the real-direction value (both gross points, no baseline)."""
    rng = np.random.default_rng(seed); days = {}
    for r in recs:
        for e in r[variant]:
            if e['raw'][H] is not None and ((e['pm'] < 0) == (tag == 'DOWN')): days.setdefault(r['td'], []).append(e['raw'][H])
    real = float(np.mean([np.mean([-x for x in v]) for v in days.values()])) if tag == 'DOWN' else float(np.mean([np.mean(v) for v in days.values()]))
    sims = np.array([np.mean([np.mean(np.array(v) * rng.choice([-1, 1], len(v))) for v in days.values()]) for _ in range(n)])
    return dict(days=len(days), real_gross_pt=round(real, 2), placebo_mean=round(float(sims.mean()), 2), placebo_sd=round(float(sims.std()), 2), p_one=round(float((np.sum(sims >= real) + 1) / (n + 1)), 4))


def measure():
    days = cache_days(); skip = roll_skip_days() & set(days); win = attach_ctx([r for r in scan(days, skip) if FIRST <= r['td'] <= LAST]); res = dict(days=len(win))
    halves = lambda ser: dict(all=stat_of(ser), first_half=stat_of({k: v for k, v in ser.items() if k < HALF}), second_half=stat_of({k: v for k, v in ser.items() if k >= HALF}))
    res['COUNTED_CAUSAL_DOWN_H20'] = halves(per_day_series(win, 'CAUSAL', 'DOWN', 20))
    res['COUNTED_CAUSAL_SHORT_NET_H20'] = halves(trade_day_series(win, 'CAUSAL', 'DOWN', 20))
    res['beside_LEAD_DOWN_H20_as_found'] = halves(per_day_series(win, 'LEAD', 'DOWN', 20))
    for v in ('LEAD', 'CAUSAL'):
        for tag in ('DOWN', 'UP'):
            for H in HS:
                if (v, tag, H) != ('CAUSAL', 'DOWN', 20): res[f'beside_{v}_{tag}_H{H}'] = stat_of(per_day_series(win, v, tag, H))
    night = lambda e: e['minute'] >= 18 * 60 + 30 or e['minute'] <= 8 * 60; pre = lambda e: 8 * 60 < e['minute'] <= 9 * 60 + 25
    res['beside_LEAD_DOWN_H20_night_1830_0800'] = stat_of(series_filtered(win, 'LEAD', 'DOWN', 20, night)); res['beside_LEAD_DOWN_H20_preopen_0800_0925'] = stat_of(series_filtered(win, 'LEAD', 'DOWN', 20, pre))
    res['beside_by_year_LEAD_DOWN_H20'] = {y: stat_of(per_day_series(win, 'LEAD', 'DOWN', 20, f'{y}-01-01', f'{y}-12-31')) for y in range(2016, 2025)}
    res['beside_trade_short_H20'] = {v: trade_net(win, v, 'DOWN') for v in ('LEAD', 'CAUSAL')}; res['beside_placebo_LEAD_DOWN_H20'] = placebo(win); res['beside_placebo_CAUSAL_DOWN_H20'] = placebo(win, 'CAUSAL')
    res['described_context_splits_CAUSAL_DOWN_H20'] = ctx_split(win, 'CAUSAL', 'DOWN'); res['described_context_splits_LEAD_DOWN_H20'] = ctx_split(win); res['described_context_splits_LEAD_UP_H20'] = ctx_split(win, 'LEAD', 'UP')   # no verdict, not counted
    return res


def judge(res):
    keys = ('COUNTED_CAUSAL_DOWN_H20', 'COUNTED_CAUSAL_SHORT_NET_H20'); ps = [res[k]['all'].get('p_one') for k in keys]
    hp = [float(x) for x in QV.holm([1.0 if p is None else p for p in ps])]; out = {}
    for k, h in zip(keys, hp):
        c = res[k]; h1, h2 = c['first_half'].get('day_mean'), c['second_half'].get('day_mean'); m = c['all'].get('day_mean')
        same = m is not None and m > 0 and h1 is not None and h2 is not None and h1 > 0 and h2 > 0
        out[k] = dict(verdict='PASS' if (h <= ALPHA and same) else 'LEAN' if (c['all'].get('p_one') is not None and c['all']['p_one'] <= ALPHA and same) else 'NOT SHOWN', holm_p=h, p_one=c['all'].get('p_one'), halves=[h1, h2])
    out['rule'] = 'CAUSAL variant (event = 3rd lull bar). 2 tests Holm 0.10: (1) per-day lull-minus-baseline H20 down runs > 0, (2) per-day mean net $ of the short (1 MNQ, $2 cost) > 0; PASS = Holm <= 0.10, mean > 0, both halves > 0; LEAN = raw p <= 0.10 + same'
    return out


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run: the window is spent once'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'NQ 500-volume bars, trade dates {FIRST}..{LAST} (scratch/volbars500_10y); nothing from 2025-01-01', kind='EXPLORE', tests=2,
                            script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref='globex lull confirm 20261214',
                            label='Row 531: confirm of the row 441 Globex down-run lull lead on 2016-2024, CAUSAL entry (3rd lull bar): H20 lull-minus-baseline + the short net $, 2 tests Holm 0.10; the lead as found beside'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
        lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; assert lid is not None, 'look not logged (the ref exists already): nothing read'; open(mk, 'w').write(str(lid))
    res = dict(look=int(open(mk).read().strip()), script_sha=hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()[:16], **measure())
    json.dump(res, open(rp, 'w'), indent=1, default=str)   # saved BEFORE judging
    res = dict(verdict=judge(res), **res); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    if stage == 'selftest': selftest()
    elif stage == 'parity': parity()
    elif stage == 'counts': counts()
    elif stage == 'run': run()
    else: sys.exit('usage: globex_lull_confirm.py <selftest|parity|counts|run>')
