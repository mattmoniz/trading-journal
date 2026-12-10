"""Row 427 addendum 4: Neon's scan spec (docs/LEVEL_ABSORB_NEON_SCAN_SPEC_20261209.md, conditions 1-10, numbers as written) as a mechanical scan; prereg 'Addendum 4' in docs/LEVEL_ABSORB_500V_PREREG_20261209.md.
Reuses (hr-022): level_absorb (bars / levels / sigma / delta / tempo / ticks walk / DayState), sheet 3 (all_levels, pd_profile, prior_rth), blind_stats (episodes, touch_stats, acceptance, absorb, large_print, adr_used_series, reference pools).
Every condition at bar t uses bars <= t, ticks <= the bar's end and the 20 PRIOR sessions only. Ambiguities in the spec are marked `AMBIG:`. Stages (argv[1]):
  selftest  synthetic checks (planted pass / fail per condition, mirror symmetry, no lookahead).      dry   2016-10-03..2020-12-31 fires + features, NO outcomes (fires_dry.parquet).
  mechA     Test A: every fire traded on ticks (EXPLORE look first). NOT RUN BY ITS AUTHOR.             pick  60 fires on dates not in neon_key / key2 / key3 -> picks_B.parquet (no outcomes).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/level_absorb_scan.py <stage>"""
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_absorb as LA  # noqa: E402
import level_absorb_blind_sheet as BS  # noqa: E402
import level_absorb_blind_sheet3 as BL  # noqa: E402
import level_absorb_blind_stats as ST  # noqa: E402

T, V = LA.T, LA.V
V2 = os.environ.get('SCAN_V2') == '1'   # addendum 5: Neon's revised scan (C4 VWAP <= 2, C8 bar delta + 5-bar turn / z 0.50, C9 floors -0.25 / -0.15)
_SFX = '_v2' if V2 else ''
OUTD = os.path.join(LA.OUTD, 'scan'); FIRES = os.path.join(OUTD, f'fires_dry{_SFX}.parquet'); PICKS = os.path.join(OUTD, f'picks_B{_SFX}.parquet'); SPEC = 'docs/LEVEL_ABSORB_NEON_SCAN_SPEC_V2_20261209.md' if V2 else 'docs/LEVEL_ABSORB_NEON_SCAN_SPEC_20261209.md'
DRY = ('2016-10-03', '2020-12-31'); SEED_B, NPICK_B = 20261209 + 4, 60; KEYS = [BL.SCR + f for f in ('neon_key.json', 'neon_key2.json', 'neon_key3.json')]
RANK = {'ib_h': 1, 'ib_l': 1, 'pd_h': 2, 'pd_l': 2, 'onh': 2, 'onl': 2, 'pd_vah': 3, 'pd_val': 3, 'pw_vah': 3, 'pw_val': 3, 'vwap_rth': 4, 'vwap_day': 4, 'ibx15_h': 5, 'ibx15_l': 5, 'ibx2_h': 5, 'ibx2_l': 5}   # cond. 1; absent = excluded
IB_LEVELS, VWAPS = {'ib_h', 'ib_l', 'ibx15_h', 'ibx15_l', 'ibx2_h', 'ibx2_l'}, ('vwap_rth', 'vwap_day')
IB_T, ADR_RANK5, WIN, MIN_M, BL_EXTRA = T(10, 30), 70.0, (T(9, 35), T(15, 40)), 50, (T(13, 55), T(14, 5))                  # cond. 1-2 (the 13:55-14:05 blackout applies EVERY day, as written)
RHO, ATRR, TZ, ADR_MAX, MIN_REF = (5.0, 45.0), (0.55, 1.75), (-1.50, 1.25), 125.0, 5                                          # cond. 3
EP_MAX, EP_MAX_VWAP, GAP_MIN, TB_MAX, MIN_EP_MAX = 2, (2 if V2 else 1), 10.0, 6, 6.0                                                          # cond. 4
ACC_SEC, ACC_VOL, ACC_OVER = 0.35, 0.35, 0.55                                                                                  # cond. 5
CL_FAR, CL_FRAC, RNG_FLOOR = 0.45, 0.45, 0.25                                                                                  # cond. 6 (the S_high / S_low band is LA.SW_LO / SW_HI = 0.50 / 0.15, the stats script's touch band)
AGG, BD_ABS, BD_Z, D_NEAR, D_SNAP, LL_MIN, LP_MIN, DEDUP_BARS = 0.05, 75.0, 0.75, 0.04, 0.015, (-0.25 if V2 else 0.0), (-0.15 if V2 else -0.05), 10
N5, BD_Z2 = 5, 0.50                                                                                                            # v2 cond. 8                    # cond. 7-10
STEPS = ['C1', 'C2', 'C3', 'C4', 'C5', 'C6_close', 'C6_dual', 'C7', 'C8', 'C9', 'C10_R', 'C10_dedup', 'LOWER_PRIORITY']
CTX = None; ATR_CACHE = {}


def log_look(label):
    """EXPLORE look (tests 0) logged BEFORE any outcome label is read (mechA only)."""
    payload = dict(family=LA.FAMILY, dataWindow='2016-10..2020-12 NQ build window', kind='EXPLORE', tests=0, script='scripts/edge_plan/level_absorb_scan.py', prereg=LA.PREREG, label=label,
                   commit=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=LA.REPO, capture_output=True, text=True).stdout.strip())
    r = subprocess.run(['node', os.path.join(LA.REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=LA.REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


class Ref:
    """History-based references of one session (prior 20 sessions only, memoised per clock hour); the selftest swaps in a stub with the same four methods."""
    def __init__(s, CTX_, d, cache):
        days = CTX_['days']; i = days.index(d); s.CTX, s.d, s.p20, s.cache, s.memo = CTX_, d, days[max(0, i - ST.REF_N):i], cache, {}

    def atr_ratio(s, ends, sgs):
        """sigma / median 1-minute ATR14 at the same clock time of the prior sessions; NaN when fewer than 5 reference sessions (the spec's 'when ref_sessions >= 5')."""
        A = ST.atr_ref(s.CTX, s.p20, ends, s.cache); out = np.full(len(sgs), np.nan)
        for j in range(len(sgs)):
            rf = A[:, j][np.isfinite(A[:, j])]
            if len(rf) >= MIN_REF:
                out[j] = sgs[j] / np.median(rf)
        return out

    def delta_z(s, end, bd):
        k = ('dz', end // 3600)
        if k not in s.memo:
            s.memo[k] = ST.delta_ref(s.CTX, s.p20, end)
        return ST.zsc(s.memo[k][1], bd)

    def ticks(s, D, s0, end):
        return ST.episode_ticks(s.d, D, s0, end)

    def sizes(s, end):
        k = ('ps', end // 3600)
        if k not in s.memo:
            s.memo[k] = ST.print_sizes(s.p20, end)
        return s.memo[k]


def drop_dual(bars, sides, ok):
    """Cond. 6: a bar on which BOTH sides qualify rejects both. AMBIG: applied at the cond. 6 stage (rows that passed 1-6). Unreachable on real data (a long needs a green candle, a short a red one); kept as the spec's own safeguard."""
    both = pd.DataFrame(dict(b=bars[ok], s=sides[ok])).groupby('b').s.nunique()
    return ok & ~np.isin(bars, both[both > 1].index.to_numpy())


def select(b, names, sd, rank, dist, ep0, alive, why, fun):
    """Cond. 10 dedup + cond. 1 priority, bar by bar in time order. AMBIG: a (level, side) that fired is suppressed for the next 10 bars only while the SAME approach episode lasts (a new episode, i.e. a close >= 1 sigma away in between, lifts it);
    dedup acts on candidate rows BEFORE the priority pick, so a deduped high-priority level lets a lower-priority one fire. Per bar and side the highest rank (1 best) wins, tie -> nearest to the close. Returns the fired row indices."""
    last, fired = {}, []
    for bar in np.unique(b[alive]):
        for r in np.nonzero(alive & (b == bar))[0]:
            k = (names[r], sd[r])
            if k in last and bar - last[k][0] <= DEDUP_BARS and last[k][1] == ep0[r]:
                why[r], alive[r] = 'C10_dedup', False; fun['C10_dedup'] += 1
        for s_ in (1, -1):
            ii = [r for r in np.nonzero(alive & (b == bar))[0] if sd[r] == s_]
            if not ii:
                continue
            best = min(ii, key=lambda r: (rank[r], dist[r]))
            for r in ii:
                if r != best:
                    why[r], alive[r] = 'LOWER_PRIORITY', False; fun['LOWER_PRIORITY'] += 1
            last[(names[best], s_)] = (bar, ep0[best]); fired.append(best)
    return fired


def scan_core(D, E, sig, a20, bl, ref):
    """Conditions 1-10 over one session (arrays may be the whole day; row i uses bars <= i). Rows = every level touch (bar, level, side) in the stats script's S_high / S_low band, ALL levels incl. the excluded ones; each row gets `why` = the first
    failing step (sequential funnel; expensive steps run only on rows still alive) or 'FIRE'. Returns (rows DataFrame with features, funnel dict step -> rows removed)."""
    sec, o, h, l, c = D['sec'], D['o'], D['h'], D['l'], D['c']; dt = LA.roll_delta(D['buy'], LA.N0); s = pd.Series(dt); dprev = np.r_[np.nan, dt[:-1]]; d5 = LA.roll_delta(D['buy'], N5); d5p = np.r_[np.nan, d5[:-1]]
    pmin, pmax = s.shift(1).rolling(LA.K).min().to_numpy(), s.shift(1).rolling(LA.K).max().to_numpy(); rth = (sec - D['dur']) >= T(9, 30); m = np.cumsum(rth) * rth
    z = LA.tempo_z(D['dur'], int(np.argmax(rth)) if rth.any() else None); rho = 1e4 * sig / c; pa = ST.adr_used_series(D, a20); inb = np.zeros(len(sec), bool)
    for x, y in bl:
        inb |= (sec >= x) & (sec < y)
    A = np.column_stack([E[k] for k in BL.ALL]); sg = sig[:, None]; parts = []; fun = defaultdict(int)
    with np.errstate(invalid='ignore'):
        for side in (1, -1):
            sw = np.fmin(l, np.r_[np.nan, l[:-1]]) if side == 1 else np.fmax(h, np.r_[np.nan, h[:-1]])      # S_low / S_high over the 2 bars t-1, t
            lo_b, hi_b = (A - LA.SW_LO * sg, A + LA.SW_HI * sg) if side == 1 else (A - LA.SW_HI * sg, A + LA.SW_LO * sg)
            ii, jj = np.nonzero((sw[:, None] >= lo_b) & (sw[:, None] <= hi_b) & np.isfinite(A) & (np.isfinite(sig) & (m > 0))[:, None])
            parts.append(pd.DataFrame(dict(bar=ii, side=side, level=np.array(BL.ALL)[jj], lvl=A[ii, jj], sw=sw[ii])))
        R_ = pd.concat(parts, ignore_index=True).sort_values(['bar', 'side', 'level'], kind='stable').reset_index(drop=True); nT = len(R_); fun['touches'] = nT
        b, sd, lv, names, swv = R_.bar.to_numpy(), R_.side.to_numpy(), R_.lvl.to_numpy(), R_.level.to_numpy(), R_.sw.to_numpy(); rank = np.array([RANK.get(x, 0) for x in names], int)
        alive = np.ones(nT, bool); why = np.full(nT, 'FIRE', object); feat = defaultdict(lambda: np.full(nT, np.nan)); EP, TK = {}, {}
        eps = ST.episodes(D, E, sig, m) if nT else []

        def step(name, fn):
            idx = np.nonzero(alive)[0]; ok = np.asarray(fn(idx), bool) if len(idx) else np.zeros(0, bool); why[idx[~ok]] = name; alive[idx[~ok]] = False; fun[name] = int((~ok).sum())

        def c1(i):    # eligible levels: ranked, IB levels from 10:30:00, IB extensions only once 70% of ADR20 is used (AMBIG: no ADR20 = rank 5 ineligible)
            return (rank[i] > 0) & ~(np.isin(names[i], list(IB_LEVELS)) & (sec[b[i]] < IB_T)) & ~((rank[i] == 5) & ~(pa[b[i]] >= ADR_RANK5))

        def c2(i):
            bb = b[i]; return (sec[bb] >= WIN[0]) & (sec[bb] <= WIN[1]) & (m[bb] >= MIN_M) & ~inb[bb]

        def c3(i):
            bb = b[i]; ar = ref.atr_ratio(sec[bb], sig[bb]); feat['atr_ratio'][i], feat['rho'][i], feat['tz'][i], feat['pct_adr'][i] = ar, rho[bb], z[bb], pa[bb]
            return (rho[bb] >= RHO[0]) & (rho[bb] <= RHO[1]) & (z[bb] >= TZ[0]) & (z[bb] <= TZ[1]) & ~(pa[bb] > ADR_MAX) & (np.isnan(ar) | ((ar >= ATRR[0]) & (ar <= ATRR[1])))

        def c4(i):
            ok = np.zeros(len(i), bool)
            for q, r in enumerate(i):
                ep = next((e for e in eps if e['level'] == names[r] and e['side'] == sd[r] and b[r] in e['bars']), None)
                if ep is None:
                    continue
                EP[r] = ep; t = ST.touch_stats(eps, ep, D, int(b[r])); eb = t['episodes_before_this_one']; ms = t['min_since_prev_episode_touch']
                feat['ep_before'][r], feat['min_since'][r], feat['touch_bars'][r], feat['min_in_ep'][r] = eb, np.nan if ms is None else ms, t['touch_bars_in_episode'], t['min_in_this_episode']
                ok[q] = (eb <= (EP_MAX_VWAP if names[r] in VWAPS else EP_MAX)) and (eb < 1 or (ms is not None and ms >= GAP_MIN)) and t['touch_bars_in_episode'] <= TB_MAX and t['min_in_this_episode'] <= MIN_EP_MAX
            return ok

        def c5(i):    # no acceptance beyond the level; AMBIG: no ticks / missing measure = fails (fail closed)
            ok = np.zeros(len(i), bool)
            for q, r in enumerate(i):
                bar, ep = int(b[r]), EP[r]; key = (ep['start'], bar)
                if key not in TK:
                    TK[key] = ref.ticks(D, ep['start'], float(sec[bar]))
                a = ST.acceptance(TK[key][1], TK[key][0], D, E[names[r]], int(sd[r]), float(sig[bar]), bar, float(sec[bar]))
                if a is None or None in (a['share_seconds_beyond'], a['share_volume_beyond'], a['max_overshoot_atr']):
                    continue
                feat['acc_sec'][r], feat['acc_vol'][r], feat['acc_over'][r] = a['share_seconds_beyond'], a['share_volume_beyond'], a['max_overshoot_atr']
                ok[q] = a['share_seconds_beyond'] <= ACC_SEC and a['share_volume_beyond'] <= ACC_VOL and a['max_overshoot_atr'] <= ACC_OVER
            return ok

        def c6(i):    # rejection candle: red / green close back inside, within 0.45 sigma of the level, in the lower / upper 45% of the bar
            bb, L = b[i], lv[i]; rng = np.maximum(RNG_FLOOR, h[bb] - l[bb]); cc, sgi = c[bb], sig[bb]
            return np.where(sd[i] == 1, (cc > o[bb]) & (cc > L) & (cc <= L + CL_FAR * sgi) & ((h[bb] - cc) / rng <= CL_FRAC), (cc < o[bb]) & (cc < L) & (cc >= L - CL_FAR * sgi) & ((cc - l[bb]) / rng <= CL_FRAC))

        def c8(i):    # fresh opposing delta turn on bar t; bar_delta_z = the stats script's z vs the same clock hour of the prior 20 sessions (None -> that OR branch off)
            bb, s_ = b[i], sd[i]; bd = 2.0 * D['buy'][bb] - LA.VB; zs = {x: ref.delta_z(float(sec[x]), float(2.0 * D['buy'][x] - LA.VB)) for x in set(bb.tolist())}
            zz = np.array([np.nan if zs[x] is None else zs[x] for x in bb]); d0, d1 = dt[bb], dprev[bb]; feat['d20'][i], feat['d20_prev'][i], feat['bar_delta'][i], feat['bar_delta_z'][i] = d0, d1, bd, zz
            lg = (d0 > d1) & ((bd >= BD_ABS) | (zz >= BD_Z)) & ((d0 > 0) | ((d0 >= -D_NEAR) & (d0 - d1 >= D_SNAP))); sh = (d0 < d1) & ((bd <= -BD_ABS) | (zz <= -BD_Z)) & ((d0 < 0) | ((d0 <= D_NEAR) & (d1 - d0 >= D_SNAP)))
            if V2:   # bar's own delta against the push AND (5-bar delta turning on bar t OR clock-hour z beyond 0.50); NaN z -> that branch off
                feat['d5'][i], feat['d5_prev'][i] = d5[bb], d5p[bb]
                lg = (bd > 0) & ((d5[bb] > d5p[bb]) | (zz >= BD_Z2)); sh = (bd < 0) & ((d5[bb] < d5p[bb]) | (zz <= -BD_Z2))
            return np.where(s_ == 1, lg, sh)

        def c9(i):    # absorption OR large-print skew (the skew, which needs 20 sessions of ticks, only when the lambda ratio fails)
            ok = np.zeros(len(i), bool)
            for q, r in enumerate(i):
                bar = int(b[r]); ll = ST.R(ST.absorb(D, bar), 2); feat['log_lambda'][r] = np.nan if ll is None else ll
                if ll is not None and ll >= LL_MIN:
                    ok[q] = True; continue
                lp = ST.large_print(TK[(EP[r]['start'], bar)][1], ref.sizes(float(sec[bar])), int(sd[r])); v = None if lp is None else lp['large_bounce_minus_push']; feat['large_skew'][r] = np.nan if v is None else v
                ok[q] = v is not None and v >= LP_MIN
            return ok

        def c10(i):   # stop = round_0.25(S_high + 0.40 sigma) (short) / round_0.25(S_low - 0.40 sigma) (long) -- AMBIG: nearest tick (the spec's round_0.25), not the prereg's outward rounding; R = |C_t - stop| in [0.35, 1.25] sigma
            bb, sgi = b[i], sig[b[i]]; stop = BL.tick_round(np.where(sd[i] == 1, swv[i] - LA.STOP_X * sgi, swv[i] + LA.STOP_X * sgi)); R = np.abs(c[bb] - stop); feat['stop'][i], feat['R'][i] = stop, R
            return (R >= LA.R_MIN * sgi) & (R <= LA.R_MAX * sgi)

        for name, fn in (('C1', c1), ('C2', c2), ('C3', c3), ('C4', c4), ('C5', c5), ('C6_close', c6), ('C6_dual', lambda i: drop_dual(b[i], sd[i], np.ones(len(i), bool))),
                         ('C7', lambda i: np.where(sd[i] == 1, pmin[b[i]] <= -AGG, pmax[b[i]] >= AGG)), ('C8', c8), ('C9', c9), ('C10_R', c10)):
            step(name, fn)
        fired = select(b, names, sd, rank, np.abs(c[b] - lv) if nT else lv, np.array([EP[r]['start'] if r in EP else -1 for r in range(nT)]), alive, why, fun)
    R_['why'] = why; R_['rank'] = rank; R_['end_sec'], R_['close'], R_['sigma'], R_['m'] = sec[b], c[b], sig[b], m[b]
    for k, v in feat.items():
        R_[k] = v
    if nT:
        x = (R_.close + R_.side * LA.CHASE * R_.sigma).to_numpy(); R_['limit'] = np.where(R_.side == -1, LA.tk(x, True), LA.tk(x, False))     # same expression as level_absorb.day_signals
    return R_, dict(fun)


# ------------------------------------------------------------------ real data: one session, the dry stage, the pick stage
def session_inputs(CTX_, d, view=None):
    """(D, E, sig, a20, blackouts) of a session; `view` = (bar, end_sec) cuts every array at that signal bar (the causal re-check)."""
    D, M, LV, sig, bl, _ = LA.prep_day(CTX_, d)
    if view:
        D, M = BS.causal_view(CTX_, d, *view); LV = LA.day_levels(D, M, *CTX_['pd'][d], *CTX_['va'][d]); sig = LA.day_sigma(D, M)
    return D, BL.all_levels(D, M, LV, BL.pd_profile(BL.prior_rth(CTX_, d))), sig, BS.adr20(CTX_, d), bl + [BL_EXTRA]


def day_worker(d):
    D, E, sig, a20, bl = session_inputs(CTX, d); R_, fun = scan_core(D, E, sig, a20, bl, Ref(CTX, d, ATR_CACHE)); R_['date'] = d; return d, R_[R_.why == 'FIRE'], fun, R_.groupby('level').size().to_dict()


def causal_recheck(F, k=12):
    """Real-data lookahead check: rebuild a sample of fires from arrays cut at their signal bar (levels, sigma and every reference recomputed from the cut data): the same fire must come out."""
    n = 0
    for r in F.sample(min(k, len(F)), random_state=1).itertuples():
        D, E, sig, a20, bl = session_inputs(CTX, r.date, (int(r.bar), float(r.end_sec))); R_, _ = scan_core(D, E, sig, a20, bl, Ref(CTX, r.date, {}))
        hit = R_[(R_.bar == r.bar) & (R_.level == r.level) & (R_.side == r.side) & (R_.why == 'FIRE')]; assert len(hit) == 1 and abs(hit.R.iloc[0] - r.R) < 1e-9 and abs(hit.lvl.iloc[0] - r.lvl) < 1e-9, (r.date, r.bar); n += 1
    return n


def dry():
    global CTX
    t0 = time.time(); CTX = LA.build_ctx(DRY); days = CTX['days']; assert days[-1] <= DRY[1]; os.makedirs(OUTD, exist_ok=True)
    with Pool(2) as pool:
        res = list(pool.imap(day_worker, days, chunksize=8))
    F = pd.concat([x[1] for x in res], ignore_index=True); F.to_parquet(FIRES, index=False); fun = defaultdict(int); tl = defaultdict(int)
    for _, _, f, t in res:
        for k, v in f.items():
            fun[k] += v
        for k, v in t.items():
            tl[k] += v
    wk = pd.Series(0, index=pd.MultiIndex.from_tuples([tuple(pd.Timestamp(d).isocalendar())[:2] for d in days]).unique()); cnt = F.groupby(F.date.map(lambda d: tuple(pd.Timestamp(d).isocalendar())[:2])).size()
    for k, v in cnt.items():
        wk[k] = v
    print(f'window {days[0]}..{days[-1]}, {len(days)} sessions, {len(wk)} ISO weeks, {time.time() - t0:.0f}s; fires {len(F)} on {F.date.nunique()} days -> {FIRES}')
    print(f'per week: mean {wk.mean():.2f}, median {wk.median():.1f}, share of weeks with 1-3 fires {((wk >= 1) & (wk <= 3)).mean():.1%}, with 0 {(wk == 0).mean():.1%}, max {wk.max()}; per year {F.groupby(F.date.str[:4]).size().to_dict()}')
    print('fires by rank', F.groupby('rank').size().to_dict(), '| by side', F.groupby('side').size().to_dict(), '| by level', F.groupby('level').size().to_dict())
    print(f'sequential funnel over level touches (touch = S_high / S_low in the band, all {len(BL.ALL)} levels incl. excluded; before_removed = touches left going in):')
    left = fun['touches']; print(f'  {"touches":14s} {left:8d}')
    for st in STEPS:
        r = fun[st]; print(f'  {st:14s} removes {r:7d} = {r / max(left, 1):6.1%} of the {left} still alive ({r / fun["touches"]:6.1%} of all touches) -> left {left - r}'); left -= r
    assert left == len(F), (left, len(F)); print('touches by level', dict(tl))
    print(f'causal re-check on cut arrays: {causal_recheck(F)} fires reproduced exactly'); print(f'done {time.time() - t0:.0f}s')


def pick():
    """60 fires on dates in no neon key (rounds 1-3), one per date, shuffle seed 20261209+4, sorted by date; the list only (no outcomes)."""
    F = pd.read_parquet(FIRES); used = {v['date'] for f in KEYS for v in json.load(open(f)).values()}; C = F[~F.date.isin(used)].sort_values(['date', 'bar'])
    S = C.sample(frac=1.0, random_state=SEED_B).drop_duplicates('date').head(NPICK_B).sort_values('date').reset_index(drop=True); assert not set(S.date) & used
    if len(S) < NPICK_B:
        print(f'SHORTFALL: only {len(S)} eligible one-per-date fires exist, {NPICK_B} wanted (the spec is not loosened to fill the quota)')
    S[['date', 'bar', 'level', 'side', 'close', 'sigma', 'end_sec', 'lvl', 'rank']].to_parquet(PICKS, index=False)
    print(f'{len(F)} fires, {len(used)} dates excluded, {C.date.nunique()} eligible dates; picked {len(S)} -> {PICKS}\n', S[['date', 'bar', 'level', 'side', 'close', 'sigma']].to_string())


# ------------------------------------------------------------------ stage mechA (Test A): every fire traded on ticks. IMPLEMENTED, NOT RUN by its author: it logs an EXPLORE look first (tests 0), then reads outcomes
FIRE_BY = {}


def mech_worker(d):
    """Every fire of one session on its ticks at both costs ($4.00 baseline / $7.00 stressed a contract, 1 MNQ): 2 s market entry with the 0.35 sigma IOC chase cap, stop first, flat 15:50 (FOMC 13:58), DayState = level_absorb.run_arm."""
    ff = LA.day_blackouts(CTX['fomc'].get(d))[1]
    try:
        tsec, px = LA.load_ticks(d)
    except (FileNotFoundError, OSError):
        return [dict(date=d, status='NO_TICK_FILE', slip=0)]
    memo = {}

    def ex(s, flat):
        if (s['bar'], flat) not in memo:
            memo[(s['bar'], flat)] = LA.walk_ticks(tsec, px, s, LA.LAT_PRIMARY, flat)
        return memo[(s['bar'], flat)]
    return [dict(r, date=d, slip=sl) for sl in (LA.SLIP_BASE, LA.SLIP_STRESS) for r in LA.run_arm(FIRE_BY[d], CTX['bars'][d], ex, sl, False, ff)]


def analyze_a(Tt, days):
    """$ a trade, n, win rate, day-block bootstrap CI (validate.py's stationary index with a 1-day block, zero-trade days kept; statistic sum / count) and the one-sided day-block p; halves, sides, ranks, exits, stressed cost."""
    A = Tt[(Tt.slip == LA.SLIP_BASE) & (Tt.status == 'FILLED')]; B = Tt[(Tt.slip == LA.SLIP_STRESS) & (Tt.status == 'FILLED')]; s, n = LA.day_vec(A, days); sp = days[len(days) // 2]
    g = lambda X: dict(n=len(X), mean=None if not len(X) else round(float(X.net.mean()), 2))  # noqa: E731
    out = dict(fires=int((Tt.slip == LA.SLIP_BASE).sum()), status=Tt[Tt.slip == LA.SLIP_BASE].status.value_counts().to_dict(), n=int(n.sum()), stressed_7usd=g(B), baseline_4usd=g(A))
    if not len(A):
        return out
    rng = np.random.default_rng(LA.SEED); bs = np.concatenate([(lambda ix: s[ix].sum(1) / np.maximum(n[ix].sum(1), 1))(V._stationary_idx(len(s), 1, 2500, rng)) for _ in range(4)])
    return dict(out, mean_net=float(s.sum() / n.sum()), win_rate=float((A.net > 0).mean()), ci95_day_block=[float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))], p_one_sided_day_block=LA.boot_p(s, n, 1), gross_mean_pts=float(A.gross.mean()),
                gross_R_mean=(float((A.gross / A.R).mean()) if 'R' in A else None), R_median_pts=(float(A.R.median()) if 'R' in A else None),
                by_R_tercile=({str(k): dict(n=len(v), net=round(float(v.net.mean()), 2), gross_R=round(float((v.gross / v.R).mean()), 3)) for k, v in A.groupby(pd.qcut(A.R, 3, duplicates='drop'), observed=True)} if 'R' in A else None),
                by_year={k: g(v) for k, v in A.groupby(A.date.astype(str).str[:4])},
                halves=dict(split=sp, first=g(A[A.date < sp]), second=g(A[A.date >= sp])), by_side={int(k): g(v) for k, v in A.groupby('side')}, by_rank={int(k): g(v) for k, v in A.groupby('rank')}, exits=A.why.value_counts().to_dict())


def mech_a():
    global CTX
    look = log_look(('Row 427 addendum 5/6 Test A on scan v2' if V2 else 'Row 427 addendum 4 Test A') + ': every scan fire 2016-10..2020-12 traded on ticks (spec exit 1.75 R, 2 s entry with 0.35 sigma IOC cap, 15:50 flat, 1 MNQ $4.00 / $7.00); descriptive')
    F = pd.read_parquet(FIRES); CTX = LA.build_ctx(DRY); days = CTX['days']; assert days[-1] <= DRY[1]
    for d, g in F.sort_values(['date', 'bar']).groupby('date'):
        FIRE_BY[d] = g.to_dict('records')
    with Pool(2) as pool:
        Tt = pd.DataFrame([r for rs in pool.imap(mech_worker, sorted(FIRE_BY)) for r in rs])
    Tt.to_parquet(os.path.join(OUTD, f'trades_scanA{_SFX}.parquet'), index=False); R_ = dict(analyze_a(Tt[Tt.status != 'NO_TICK_FILE'], days), look=look, coded_rule_reference_usd_a_trade=-2.91)
    json.dump(R_, open(os.path.join(OUTD, f'result_scanA{_SFX}.json'), 'w'), indent=1, default=float); print(json.dumps(R_, indent=1, default=float))


# ------------------------------------------------------------------ stage selftest: synthetic only (LA.scen's planted long: PD low 14990 swept to 14988, close 14996, sigma 20), no market data, no outcomes
class Stub:
    """Reference stub with Ref's four methods: constant ATR ratio and bar-delta z, episode ticks at price `px`, 40 large prints (size 20 vs a 1..20 pool) of sign `sd`."""
    def __init__(s, atr=1.0, dz=0.0, px=14995.0, sd=1.0):
        s.atr, s.dz, s.px, s.sd = atr, dz, px, sd

    def atr_ratio(s, ends, sgs):
        return np.full(len(np.atleast_1d(ends)), s.atr)

    def delta_z(s, end, bd):
        return s.dz

    def ticks(s, D, s0, end):
        t0 = float(D['sec'][s0 - 1]); return t0, (np.linspace(t0 + 0.5, end, 40), np.full(40, s.px), np.full(40, 20.0), np.full(40, s.sd))

    def sizes(s, end):
        return np.arange(2000) % 20 + 1.0


def run(lvl='pd_l', pre=0, shift=0.0, a20=200.0, edit=None, sigv=20.0, also=None, bl=None, **sk):
    D, _, sig = LA.scen(); n = len(sig); D = {k: v.copy() for k, v in D.items()}; E = {k: np.full(n, np.nan) for k in BL.ALL}; E[lvl][:] = 14990.0; sig = np.full(n, sigv)
    if V2:   # v2 base: the planted bar is a 500-buy bar, so the 5-bar delta turns up ON bar t (v1's scenario had it flat from bar 105)
        D['buy'][108] = 500.0
    if also:
        E[also[0]][:] = also[1]
    if pre:
        D['sec'] = D['sec'] - D['sec'][pre - 1] + T(9, 30)
    D['sec'] = D['sec'] + shift
    if edit:
        edit(D)
    return scan_core(D, E, sig, a20, [LA.BL_10, BL_EXTRA] if bl is None else bl(D), Stub(**sk))


def why_of(R_, lvl='pd_l', side=1, bar=108):
    r = R_[(R_.bar == bar) & (R_.side == side) & (R_.level == lvl)]; return r.why.iloc[0] if len(r) else 'NO_TOUCH'


def e_touch(bars):     # earlier approach episodes: the low touches 14985 on bar x, a close >= 1 sigma away follows on bar x + 2 (so the next touch starts a new episode)
    def f(D):
        for x in bars:
            D['l'][x] = 14985.0; D['c'][x + 2] = 15015.0; D['h'][x + 2] = 15016.0
    return f


def sets(**kv):
    def f(D):
        for k, (sl, v) in kv.items():
            D[k][sl] = v
    return f


def selftest():
    res = []

    def chk(name, ok):
        res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name)
    cases = [('base: planted long fires (C1-C10 all pass)', {}, 'FIRE'), ('C1 pass: IB low from 10:30 (rank 1)', dict(lvl='ib_l', shift=1200.0), 'FIRE'), ('C1 fail: PD mid is excluded', dict(lvl='pd_mid'), 'C1'),
             ('C1 fail: IB low before 10:30', dict(lvl='ib_l'), 'C1'), ('C1 pass: IB ext 2x with 87% of ADR20 used', dict(lvl='ibx2_l', shift=1200.0, a20=15.0), 'FIRE'), ('C1 fail: IB ext 2x with 6% of ADR20 used', dict(lvl='ibx2_l', shift=1200.0), 'C1'),
             ('C2 fail: RTH bar count < 50', dict(pre=70), 'C2'), ('C2 fail: after 15:40', dict(shift=20000.0), 'C2'), ('C2 fail: inside a blackout', dict(bl=lambda D: [(D['sec'][108] - 1, D['sec'][108] + 1)]), 'C2'),
             ('C3 fail: rho above 45 bps', dict(sigv=70.0), 'C3'), ('C3 fail: tempo z above +1.25', dict(edit=sets(dur=(108, 600.0))), 'C3'), ('C3 fail: ATR ratio 2.0 > 1.75', dict(atr=2.0), 'C3'), ('C3 fail: ADR20 used 160% > 125%', dict(a20=8.0), 'C3'),
             ('C3 pass: ATR ratio 0.6, ADR20 used 108%', dict(atr=0.6, a20=12.0), 'FIRE'), ('C4 pass: one earlier episode long ago', dict(edit=e_touch([40])), 'FIRE'), ('C4 fail: 3 earlier episodes (> 2)', dict(edit=e_touch([30, 50, 70])), 'C4'),
             ('C4 pass: static level with 2 earlier episodes', dict(edit=e_touch([30, 50])), 'FIRE'), ('C4 fail: RTH VWAP with 2 earlier episodes (> 1)', dict(lvl='vwap_rth', edit=e_touch([30, 50])), 'C4'),
             ('C4 fail: previous episode < 10 minutes ago', dict(edit=e_touch([100])), 'C4'), ('C4 fail: test episode already 7 touch bars', dict(edit=sets(l=(slice(102, 108), 14985.0))), 'C4'),
             ('C5 fail: > 35% of the episode traded beyond the level', dict(px=14985.0), 'C5'), ('C6 fail: not a green rejection candle (close 14988.5 below the open)', dict(edit=sets(c=(108, 14988.5))), 'C6_close'),
             ('C6 fail: close not in the upper 45% of the bar', dict(edit=sets(h=(108, 15010.0))), 'C6_close'), ('C7 fail: no prior one-sided selling (d20 never <= -0.05)', dict(edit=sets(buy=(slice(95, 101), 250.0))), 'C7'),
             ('C8 fail: bar delta only +20 and z 0', dict(edit=sets(buy=(108, 260.0))), 'C8'), ('C8 pass: bar delta +20 but z +1.0 (the OR)', dict(edit=sets(buy=(108, 260.0)), dz=1.0), 'FIRE'),
             ('C8 pass: near-zero snap (d20_t -0.029, +0.04 in one bar)', dict(edit=sets(buy=(slice(101, 108), 329.0))), 'FIRE'), ('C8 fail: d20_t -0.07 (< -0.04) is not near zero', dict(edit=sets(buy=(slice(101, 108), 300.0))), 'C8'),
             ('C8 fail: selling bar (no opposing turn)', dict(edit=sets(buy=(108, 100.0))), 'C8'), ('C9 pass: lambda ratio < 0 but large prints bounce (+1)', dict(edit=sets(c=(107, 15060.0), h=(107, 15061.0))), 'FIRE'),
             ('C9 fail: lambda ratio < 0 and large prints push (-1)', dict(edit=sets(c=(107, 15060.0), h=(107, 15061.0)), sd=-1.0), 'C9'), ('C9 pass: lambda ratio >= 0 even with large prints pushing', dict(sd=-1.0), 'FIRE'),
             ('C10 fail: R = 26.75 > 1.25 sigma', dict(edit=sets(l=(108, 14980.0), c=(108, 14998.75), h=(108, 15000.0))), 'C10_R'), ('priority: PD low (rank 2) beats RTH VWAP (rank 4)', dict(also=('vwap_rth', 14990.75)), 'FIRE')]
    if V2:   # addendum 5: v1's C8 / VWAP cases replaced by the v2 rule's own
        v1only = ('C8 ', 'C4 fail: RTH VWAP with 2')
        cases = [x for x in cases if not x[0].startswith(v1only)] + [
            ('C8v2 fail: buying bar but the 5-bar delta flat on bar t and z 0', dict(edit=sets(buy=(108, 450.0))), 'C8'),
            ('C8v2 pass: same bar with clock-hour z +0.6 (the OR)', dict(edit=sets(buy=(108, 450.0)), dz=0.6), 'FIRE'),
            ('C8v2 fail: same bar with z +0.4 (< 0.50)', dict(edit=sets(buy=(108, 450.0)), dz=0.4), 'C8'),
            ('C8v2 fail: selling bar (bar delta < 0) even with z +1.0', dict(edit=sets(buy=(108, 100.0)), dz=1.0), 'C8'),
            ('C4v2 pass: RTH VWAP with 2 earlier episodes (<= 2)', dict(lvl='vwap_rth', edit=e_touch([30, 50])), 'FIRE'),
            ('C4v2 fail: RTH VWAP with 3 earlier episodes', dict(lvl='vwap_rth', edit=e_touch([30, 50, 70])), 'C4')]
    for name, kw, want in cases:
        R_, _ = run(**kw); got = why_of(R_, kw.get('lvl', 'pd_l')); chk(f'{name} -> {got}', got == want)
    R_, _ = run(also=('vwap_rth', 14990.75)); chk('priority: the RTH VWAP touch is LOWER_PRIORITY', why_of(R_, 'vwap_rth') == 'LOWER_PRIORITY' and (R_.why == 'FIRE').sum() == 1)
    R_, fun = run(); f = R_[R_.why == 'FIRE']; chk('planted fire: bar 108, long, PD low, stop 14980 (nearest tick), R 16 = 0.8 sigma, limit 15003', len(f) == 1 and f.bar.iloc[0] == 108 and f.stop.iloc[0] == 14980.0 and f.R.iloc[0] == 16.0 and f.limit.iloc[0] == 15003.0)
    K_ = 30000.0; mir = lambda D: dict(sec=D['sec'], dur=D['dur'], o=K_ - D['o'], h=K_ - D['l'], l=K_ - D['h'], c=K_ - D['c'], buy=LA.VB - D['buy'])  # noqa: E731
    D0, _, sg0 = LA.scen(); D0 = {k: v.copy() for k, v in D0.items()}
    if V2:
        D0['buy'][108] = 500.0
    E0 = {k: np.full(len(sg0), np.nan) for k in BL.ALL}; E0['pd_h'][:] = K_ - 14990.0; Rm, _ = scan_core(mir(D0), E0, np.full(len(sg0), 20.0), 200.0, [LA.BL_10, BL_EXTRA], Stub(px=K_ - 14995.0)); fm = Rm[Rm.why == 'FIRE']
    chk('mirror symmetry: the price-flipped session fires the mirrored short (bar 108, PD high, stop / limit mirrored)', len(fm) == 1 and fm.bar.iloc[0] == 108 and fm.side.iloc[0] == -1 and fm.level.iloc[0] == 'pd_h' and fm.stop.iloc[0] == K_ - f.stop.iloc[0] and fm.limit.iloc[0] == K_ - f.limit.iloc[0])

    def late(D):
        k = 108
        for kk, sh in (('o', 7), ('h', 60), ('l', -60), ('c', -33)):
            D[kk][k + 1:] += sh
        D['buy'][k + 1:] = 0.0; D['dur'][k + 1:] *= 3
    Ra, _ = run(); Rb, _ = run(edit=late); ca = [c_ for c_ in Ra.columns if c_ in Rb.columns]; xa, xb = Ra[Ra.bar <= 108].reset_index(drop=True), Rb[Rb.bar <= 108].reset_index(drop=True)
    chk('no lookahead: mutating every later bar leaves every row (decision and features) at bars <= 108 identical', len(xa) > 0 and len(xa) == len(xb) and xa[ca].equals(xb[ca]))
    D2, _, _ = LA.scen(); pa = ST.adr_used_series(D2, 100.0); D3 = {k: v.copy() for k, v in D2.items()}; D3['h'][60:] += 500; chk('ADR20-used series is a running range (a later spike leaves earlier bars unchanged)', np.allclose(pa[:60], ST.adr_used_series(D3, 100.0)[:60], equal_nan=True))
    ok = drop_dual(np.array([5, 5, 6, 7, 7]), np.array([1, -1, 1, -1, -1]), np.array([True, True, True, True, True])); chk('dual-side bar rejects both sides (bar 5), single-side bars stay', ok.tolist() == [False, False, True, True, True])
    b = np.array([10, 14, 14, 15, 30, 30]); nm = np.array(['pd_l', 'pd_l', 'vwap_rth', 'pd_l', 'pd_l', 'vwap_rth']); sdv = np.ones(6, int); rk = np.array([2, 2, 4, 2, 2, 4]); ds = np.array([1., 1., 1., 1., 1., 1.]); ep0 = np.array([5, 5, 5, 13, 13, 13])
    al, wy, fu = np.ones(6, bool), np.full(6, 'FIRE', object), defaultdict(int); fr = select(b, nm, sdv, rk, ds, ep0, al, wy, fu)
    chk('dedup: same level + side + episode within 10 bars suppressed; a new episode or > 10 bars later fires; the higher rank wins a bar', fr == [0, 2, 3, 4] and wy.tolist() == ['FIRE', 'C10_dedup', 'FIRE', 'FIRE', 'FIRE', 'LOWER_PRIORITY'])
    tt = pd.DataFrame(dict(slip=[2, 2, 2, 5, 5, 5], status='FILLED', net=[10.0, -4.0, 6.0, 7.0, -7.0, 3.0], date=['2016-10-03', '2016-10-04', '2016-10-05'] * 2, side=1, rank=2, why='TARGET', gross=[3.5, 0.0, 5.0, 3.5, 0.0, 5.0]))
    an = analyze_a(tt, ['2016-10-03', '2016-10-04', '2016-10-05', '2016-10-06']); chk('Test A analysis on synthetic trades: mean $4, win rate 2/3, CI brackets the mean, stressed arm separate', an['n'] == 3 and abs(an['mean_net'] - 4.0) < 1e-9 and an['ci95_day_block'][0] <= 4.0 <= an['ci95_day_block'][1] and an['stressed_7usd']['n'] == 3)
    print(f'{sum(res)}/{len(res)} checks passed'); sys.exit(0 if all(res) else 1)


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': lambda: selftest(), 'dry': dry, 'mechA': lambda: mech_a(), 'pick': pick}.get(stage, lambda: sys.exit('usage: level_absorb_scan.py selftest | dry | mechA | pick'))()
