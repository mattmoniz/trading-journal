"""Row 428: do Neon's six level-touch measures predict a rejection? FROZEN plan: docs/LEVEL_TOUCH_MEASURES_PREREG_20261209.md (family level_touch_measures_20261209). Explore only (NQ 2016-10-03..2020-12-31).

WHAT EACH MEASURE IS FOR (written before the code; the code below is checked against these blocks).
Conventions. side = +1: the level is SUPPORT, price touched it from ABOVE (fell into it), the rejection is a bounce UP (a fade LONG). side = -1: RESISTANCE, touched from BELOW, rejection = bounce DOWN (fade SHORT).
CORRECTION (review 2026-12-09): that is the INTENDED reading, not what the population guarantees. side is set by the stats script from the two-bar low (side +1) / high (side -1) landing in the touch band, not from where price
came from: in the build rows only ~46% are clean approaches (nothing traded beyond the level in the six bars before the touch bar) and ~49% had traded more than 0.5 ATR through it. approach_flag() below marks the clean ones (not used by run yet).
'Into' = the way price travelled to reach the level (down for side +1, up for side -1); 'away' / 'bounce' = back the way it came. The touch bar i = first touch bar of an approach episode that passes the stats script's gates
(09:35-15:40, no blackout, >= 50 RTH bars, finite features); 'now' = the END of that 500V bar. Causal rule for all six: only 500V bars <= i, 1-minute bars CLOSED by now (start + 60 s <= end, cv-118), ticks <= now, and
references from the 20 PRIOR sessions only (a measure that needs a reference is missing, never partial, when fewer than 20 prior sessions exist). Sign convention: every measure is stored with the sign applied so that
'+' = favours a rejection WHERE THAT IS KNOWN A PRIORI (1, 2, 3, 4, 6); measure 5 has no known direction (below), so it keeps '+ = pushing into the level'. The model test is two-sided for all six, so a sign is only a reading aid.

(1) ABSORPTION RATIO  m_absorb = + ln(lambda_away / lambda_into)            [level_absorb_blind_stats.absorb]
 (a) Captures: price impact per contract of net aggressive volume. lambda_into = |price change| / |net aggressor volume| over the 5 bars before the touch bar (the approach); lambda_away = the same for the touch bar.
     At a level that really absorbs, the flow pushing into it moves price little (small lambda_into) while the touch bar moves price a lot per contract (large lambda_away): large ratio = absorption.
 (b) Measured: touch bar i (away) and bars i-5..i-1 (into); both at their own ends, nothing after bar i; floors of 1 tick and 1 contract. Unsigned magnitudes, so it is the same formula for both sides.
 (c) Sign: + = absorption = favours rejection, for support and for resistance alike (the formula is side-free). Used as is.
     CODE-VS-INTENT NOTE: the function takes |close - open| of bar i whichever way that bar moved. At a FIRST touch bar the 'away' bar is often the bar that is itself pressing into the level, so the ratio reads
     'how much did this bar move per contract compared with the approach', not strictly 'how much did price move AWAY'. It is Neon's formula as the stats script has it (prereg: reuse, hr-022); flagged in the report.

(2) ACCEPTANCE  m_accept = - (share of episode tick VOLUME traded beyond the level)       [level_absorb_blind_stats.acceptance, share_volume_beyond]
 (a) Captures: whether the market has already accepted prices on the far side of the level (traded through it in size) rather than just poking it.
 (b) Measured: all ticks from the END of the bar before the episode's first touch bar to the END of bar i (CORRECTED 2026-12-09: every row here is a FIRST touch bar, so the window is the touch bar ONLY, one 500-contract bar; the bar before it is not read), against the level's value at
     the bar each tick falls in (capped at bar i). 'Beyond' = through the level on the far side from where price came (below for side +1, above for side -1). No tick after the end of bar i is read.
 (c) Sign: a HIGH share = level accepted = AGAINST rejection, so the stored measure is the NEGATIVE of the share (+ = nothing traded through = favours rejection). Same for both sides (beyond is side-aware).

(3) VARIANCE RATIO  m_vr = - VR(5)                                                      [level_absorb_blind_stats.variance_ratio]
 (a) Captures: whether recent 1-minute price action is persistent (trending) or self-reversing (mean-reverting): var(5-minute returns) / (5 x var(1-minute returns)).
 (b) Measured: the last 61 closed 1-minute closes (60 returns) as of now; a minute still forming is excluded. Needs >= 61 closed minutes (the session starts 18:00 ET, so always available in cash hours).
 (c) Sign: VR > 1 = trending = the push is likely to continue = against rejection; VR < 1 = mean-reverting = favours rejection. Stored = -VR, so + = mean-reverting. Direction-free, same for both sides.

(4) LARGE-PRINT SKEW  m_skew = (bounce-side large volume - push-side large volume) / their sum      [level_absorb_blind_stats.large_print, large_bounce_minus_push]
 (a) Captures: who the BIG prints belong to at the level: aggressors moving price away from the level (the bounce) versus aggressors pushing into it.
 (b) Measured: ticks of the same episode window as (2); 'large' = size >= the 90th percentile of trade sizes in the same clock hour of the 20 prior sessions. Missing when the reference has < 1000 prints, there are no large
     prints in the window, or fewer than 20 prior sessions exist.
 (c) Sign: + = large prints on the bounce side (buyers at a support, sellers at a resistance) = favours rejection. The function already signs by side; used as is.

(5) DELTA-INTO z  m_delta_into = - side x z( D~(20) at bar i )                           [z from level_absorb_blind_stats.zsc / delta_ref, via TouchRef.d20_z]
 (a) Captures: how hard the 20-bar aggressive flow is pushing INTO the level, relative to what is normal for that clock hour.
 (b) Measured: D~(20) = sum of (buy - sell) over the last 20 bars / their volume, at bar i (bars <= i), z-scored against D~(20) of every 500V bar in the same clock hour (RTH part) of the 20 prior sessions.
 (c) Sign: D~ < 0 is selling, which pushes INTO a support; D~ > 0 is buying, which pushes INTO a resistance; so stored = -side x z and + = pushing into the level (both sides). Whether + FAVOURS rejection is NOT known a priori:
     Neon's checklist item 4 reads a strong push into the level as the exhaustion precondition (+ favours rejection); the momentum reading says the opposite (+ = the level is about to break). The test is two-sided; the
     sign convention here is '+ = into', and the report says which way the coefficient points.

(6) PRIOR EPISODES  m_prior = - (earlier approach episodes of this level today, either side)             [level_absorb_blind_stats.touch_stats, episodes_before_this_one]
 (a) Captures: how many times this level has already been tested today; the usual read is that each test uses the level up.
 (b) Measured: episodes of the same level whose first touch bar is before this episode's first touch bar (an episode = a run of touch bars; a new one starts only after a close >= 1 ATR away). Only past bars.
 (c) Sign: more earlier tests = weaker level = against rejection, so stored = -count (+ = fresh level). Same for both sides.

POPULATION. One row per approach episode (the stats script's base-rate sample: the episode's FIRST touch bar must itself pass the gates), 17 round-3 entry levels (spec + ON high / low + PD VAH / VAL + IB extensions).
CONTROLS (outcome-free, known at bar i): level group, side, time bucket (open / mid / late), speed = side x (close[i-6] - close[i-1]) / ATR (+ = fast approach INTO the level), cdist = side x (close[i] - level) / ATR
(+ = the touch bar closed on the bounce side of the level). OUTCOME (run stage only): price reaches level + side x 1 ATR before level - side x 1 ATR, same session, by 15:50 (ATR = 1-minute ATR14 at bar i).
Stages (argv[1]):  selftest   synthetic checks only.   dry   population + measures, NO outcome (episodes.parquet).   run   outcome + model + report (logs the EXPLORE look first; NOT RUN BY ITS AUTHOR).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/level_touch_measures.py <stage>"""
import json
import os
import subprocess
import sys
import time
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_absorb as LA  # noqa: E402
import level_absorb_blind_sheet as BS  # noqa: E402
import level_absorb_blind_sheet3 as BL  # noqa: E402
import level_absorb_blind_stats as ST  # noqa: E402
import level_absorb_scan as SC  # noqa: E402

V = LA.V
FAMILY, PREREG = 'level_touch_measures_20261209', 'docs/LEVEL_TOUCH_MEASURES_PREREG_20261209.md'
OUTD = os.path.join(LA.REPO, 'scratch', 'edge_plan', 'level_touch_measures'); EPIS = os.path.join(OUTD, 'episodes.parquet'); RESULT = os.path.join(OUTD, 'result.json')
GROUP = {'ib_h': 'IB', 'ib_l': 'IB', 'ibx15_h': 'IBX', 'ibx15_l': 'IBX', 'ibx2_h': 'IBX', 'ibx2_l': 'IBX', 'pd_h': 'PD_HL', 'pd_l': 'PD_HL', 'pd_vah': 'PD_VAL', 'pd_val': 'PD_VAL', 'pd_mid': 'PD_VAL',
         'pw_vah': 'WEEK_VA', 'pw_val': 'WEEK_VA', 'onh': 'ON', 'onl': 'ON', 'vwap_rth': 'VWAP', 'vwap_day': 'VWAP'}
# (short name, raw column, signed column, sign applied to the raw value, 'known' = the direction of 'favours rejection' is fixed a priori)
MEAS = [('absorb', 'absorb', 'm_absorb', 1.0, True), ('accept', 'acc_vol', 'm_accept', -1.0, True), ('vr5', 'vr', 'm_vr', -1.0, True), ('skew', 'skew', 'm_skew', 1.0, True),
        ('delta_into', 'into_z', 'm_delta_into', 1.0, False), ('prior', 'prior', 'm_prior', -1.0, True)]
SIGNED = [m[2] for m in MEAS]; NREF = ST.REF_N; ALPHA, SEED = 0.10, 20261209
CTX = None


class TouchRef(SC.Ref):
    """The scan's Ref (prior-20-session ticks, trade sizes, memoised per clock hour) plus the 20-bar-delta z-score pool (same memo key as Ref.delta_z, which fills the bar-delta pool of the same tuple)."""
    def d20_z(s, end, d20):
        k = ('dz', end // 3600)
        if k not in s.memo:
            s.memo[k] = ST.delta_ref(s.CTX, s.p20, end)
        return ST.zsc(s.memo[k][0], d20)


def nan_or(x):
    return np.nan if x is None else float(x)


def log_look(label, tests):
    """EXPLORE look (kind EXPLORE) logged BEFORE any outcome label is read (hr-023); same bridge as the sibling scripts."""
    payload = dict(family=FAMILY, dataWindow='2016-10..2020-12 NQ build window', kind='EXPLORE', tests=tests, script='scripts/edge_plan/level_touch_measures.py', prereg=PREREG, label=label,
                   commit=subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=LA.REPO, capture_output=True, text=True).stdout.strip())
    r = subprocess.run(['node', os.path.join(LA.REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=LA.REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


# ------------------------------------------------------------------ the population and the six measures (every row uses bars <= its own touch bar; arrays may be the whole session)
def qualifying_episodes(D, E, sig, bl):
    """(all episodes, the ones whose FIRST touch bar passes the stats script's gates and has 6 bars behind it): the population of one session. Shared by episode_rows and episode_keys."""
    ok, m = ST.gates(D, sig, bl); eps = ST.episodes(D, E, sig, m)
    return eps, [e for e in eps if ok[e['start']] and e['start'] >= 6]


def episode_keys(d, D, E, sig, bl):
    """Row 431: the outcome-free identity of each qualifying episode of session d (date, bar, level, side, end_sec) = the columns of episodes.parquet that squeeze_flip_cvd.episodes_on_bars reads.
    No measure and no tick reference is computed; built from the same population filter as episode_rows."""
    return [dict(date=d, bar=int(e['start']), level=e['level'], side=int(e['side']), end_sec=float(D['sec'][e['start']])) for e in qualifying_episodes(D, E, sig, bl)[1]]


def episode_rows(d, D, M, E, sig, bl, ref, n_ref):
    """One row per approach episode whose FIRST touch bar passes the stats script's gates (exactly day_hist's population), with the six measures and the controls; NO outcome. `ref` has ticks / sizes / d20_z
    (TouchRef, or a stub in the selftest); n_ref = prior sessions available (the z and large-print references need all 20, else missing)."""
    eps, sel = qualifying_episodes(D, E, sig, bl); dt = LA.roll_delta(D['buy'], LA.N0); c, rows = D['c'], []
    for e in sel:
        i, s, lv = e['start'], e['side'], e['level']
        end, sg, L = float(D['sec'][i]), float(sig[i]), float(E[lv][i]); t0, tk = ref.ticks(D, i, end); have = tk is not None and len(tk[0]) > 0
        acc = ST.acceptance(tk, t0, D, E[lv], s, sg, i, end) if have else None
        lp = ST.large_print(tk, ref.sizes(end), s) if (have and n_ref >= NREF) else None
        z = ref.d20_z(end, float(dt[i])) if n_ref >= NREF else None
        vr = ST.variance_ratio(M['mc'][(M['msec'] + 60.0) <= end + 1e-6], 6)
        rows.append(dict(date=d, bar=int(i), level=lv, group=GROUP[lv], side=int(s), end_sec=end, clock=BS.clock(end), tb=ST.tbucket(end), lvl=L, close=float(c[i]), sigma=sg,
                         speed=s * (c[i - 6] - c[i - 1]) / sg, cdist=s * (c[i] - L) / sg, cdist_abs=abs(c[i] - L) / sg, n_ref=n_ref,
                         absorb=ST.absorb(D, i), acc_vol=nan_or(None if acc is None else acc['share_volume_beyond']), vr=nan_or(vr), skew=nan_or(None if lp is None else lp['large_bounce_minus_push']),
                         d20_z=nan_or(z), into_z=np.nan if z is None else -s * float(z), prior=int(ST.touch_stats(eps, e, D, i)['episodes_before_this_one'])))
    return rows


def sign_measures(F):
    """Add the six signed measure columns (see the docstring blocks): m_* = sign x raw."""
    for _, raw, sg_col, sgn, _k in MEAS:
        F[sg_col] = sgn * F[raw].astype(float)
    return F


def day_worker(d):
    D, M, LV, sig, bl, _ = LA.prep_day(CTX, d); E = BL.all_levels(D, M, LV, BL.pd_profile(BL.prior_rth(CTX, d))); ref = TouchRef(CTX, d, {})
    return episode_rows(d, D, M, E, sig, bl, ref, len(ref.p20))


def build_population(days):
    with Pool(2) as pool:
        rows = [r for rs in pool.imap(day_worker, days, chunksize=8) for r in rs]
    return sign_measures(pd.DataFrame(rows))


def causal_recheck(F, k=10):
    """Real-data lookahead check: rebuild a sample of rows from arrays CUT at their touch bar (levels, sigma, minutes and every reference recomputed from the cut data): the same row must come out, measure by measure."""
    cols = ['lvl', 'sigma', 'speed', 'cdist', 'absorb', 'acc_vol', 'vr', 'skew', 'd20_z', 'into_z', 'prior']; n = 0
    for r in F.sample(min(k, len(F)), random_state=1).itertuples():
        D, M = BS.causal_view(CTX, r.date, int(r.bar), float(r.end_sec)); LV = LA.day_levels(D, M, *CTX['pd'][r.date], *CTX['va'][r.date]); sig = LA.day_sigma(D, M)
        E = BL.all_levels(D, M, LV, BL.pd_profile(BL.prior_rth(CTX, r.date))); bl = LA.prep_day(CTX, r.date)[4]; ref = TouchRef(CTX, r.date, {})
        out = [x for x in episode_rows(r.date, D, M, E, sig, bl, ref, len(ref.p20)) if x['bar'] == r.bar and x['level'] == r.level and x['side'] == r.side]
        assert len(out) == 1, (r.date, r.bar); a = np.array([out[0][c] for c in cols], float); b = np.array([getattr(r, c) for c in cols], float)
        assert np.allclose(a, b, equal_nan=True, rtol=0, atol=1e-9), (r.date, r.bar, dict(zip(cols, zip(a, b)))); n += 1
    return n


# ------------------------------------------------------------------ stage dry (outcome-free)
def describe(F):
    print(f'episodes {len(F)} on {F.date.nunique()} sessions ({F.date.min()}..{F.date.max()}); per year {F.groupby(F.date.str[:4]).size().to_dict()}')
    print('by level group', F.groupby('group').size().to_dict()); print('by level', F.groupby('level').size().to_dict()); print('by side', F.groupby('side').size().to_dict(), '| by time bucket', F.groupby('tb').size().to_dict())
    print('side x group:\n' + F.groupby(['group', 'side']).size().unstack(fill_value=0).to_string())
    print('missing values (NaN) per column:', {c: int(F[c].isna().sum()) for c in ['speed', 'cdist'] + [m[1] for m in MEAS]}, '| rows with all six present:', int(F[SIGNED].notna().all(axis=1).sum()))
    print('missing by n_ref < 20 (first sessions):', int((F.n_ref < NREF).sum()), 'rows')
    qs = [0, .01, .05, .25, .5, .75, .95, .99, 1]; T_ = pd.DataFrame({c: F[c].quantile(qs).to_numpy() for c in SIGNED + ['speed', 'cdist']}, index=[f'q{q:g}' for q in qs])
    print('quantiles of the six SIGNED measures (+ = the favourable direction, or + = into for delta_into) and the two numeric controls:\n' + T_.round(3).to_string())
    print('raw (unsigned) quantiles:\n' + pd.DataFrame({m[1]: F[m[1]].quantile(qs).to_numpy() for m in MEAS}, index=T_.index).round(3).to_string())
    print('Spearman correlations of the signed measures (pairwise complete):\n' + F[SIGNED].corr(method='spearman').round(3).to_string())
    print('Pearson correlations:\n' + F[SIGNED].corr(method='pearson').round(3).to_string())


def examples(F, k=5):
    """k touches with NO outcome (distinct level groups, fixed seed, all six measures present): the 8 bars up to and including the touch bar; nothing after it is shown."""
    S = F[F[SIGNED].notna().all(axis=1)].sample(frac=1.0, random_state=7).drop_duplicates('group').head(k)
    for r in S.itertuples():
        D = CTX['bars'][r.date]; a = int(r.bar) - 7; ix = np.arange(a, int(r.bar) + 1)
        print(f'\nEXAMPLE {r.date} {r.clock} level {r.level} ({r.group}) at {r.lvl:.2f}, side {r.side:+d} ({"support, touched from above" if r.side == 1 else "resistance, touched from below"}), ATR {r.sigma:.2f}, close {r.close:.2f} (cdist {r.cdist:+.2f}), speed {r.speed:+.2f}, {r.tb}')
        print(f'  measures: absorb {r.absorb:+.2f} | acceptance share beyond {r.acc_vol:.3f} | VR5 {r.vr:.2f} | large-print skew {r.skew:+.2f} | delta-into z {r.into_z:+.2f} (d20 z {r.d20_z:+.2f}) | prior episodes {r.prior}')
        print('  bars (500V, ending at):  end    open      high      low       close     delta  secs')
        for j in ix:
            print(f'   {BS.clock(D["sec"][j])[:8]:>9s} {D["o"][j]:9.2f} {D["h"][j]:9.2f} {D["l"][j]:9.2f} {D["c"][j]:9.2f} {2 * D["buy"][j] - LA.VB:+7.0f} {D["dur"][j]:5.0f}' + ('   <- touch bar' if j == r.bar else ''))


def dry():
    global CTX
    t0 = time.time(); CTX = LA.build_ctx(LA.BUILD); days = CTX['days']; assert days[-1] <= LA.BUILD[1]; os.makedirs(OUTD, exist_ok=True); print(f'ctx {time.time() - t0:.0f}s, {len(days)} sessions {days[0]}..{days[-1]}', flush=True)
    F = build_population(days); assert not {'rej', 'outcome', 'net', 'gross'} & set(F.columns); assert not F.duplicated(['date', 'level', 'side', 'bar']).any()
    F.to_parquet(EPIS, index=False); print(f'built {time.time() - t0:.0f}s -> {EPIS} (no outcome column)'); describe(F); print(f'causal re-check on cut arrays: {causal_recheck(F)} rows reproduced exactly'); examples(F); print(f'\ndone {time.time() - t0:.0f}s')


# ------------------------------------------------------------------ stage run: outcome, model, report (reads outcome labels: logs the EXPLORE look first; NOT RUN BY ITS AUTHOR)
def fade_trade(D, i, lvl, sg, side):
    """1-MNQ fade at the touch close: entry close[i], stop = level - side x 1 ATR, target = level + side x 1 ATR, bars after i until 15:50 (stop first when one bar holds both, as the outcome rule: a tie is no rejection),
    a bar that OPENS beyond the stop fills at its open (cv-030), no target gap bonus, else a time exit at the close of the last bar ending by 15:50. None = no trade (entry already beyond stop or target, or no later bar).
    Returns (gross points, exit kind)."""
    entry = float(D['c'][i]); stop, tgt = lvl - side * sg, lvl + side * sg
    if side * (entry - stop) <= 0 or side * (tgt - entry) <= 0:
        return None
    j1 = int(np.searchsorted(D['sec'], LA.FLAT_EOD, 'right'))
    if j1 <= i + 1:
        return None
    o, h, l = D['o'][i + 1:j1], D['h'][i + 1:j1], D['l'][i + 1:j1]; adv, fav = (l, h) if side == 1 else (h, l); sb, tb = side * (adv - stop) <= 0, side * (fav - tgt) >= 0; big = 10 ** 9
    a = int(np.argmax(sb)) if sb.any() else big; b = int(np.argmax(tb)) if tb.any() else big
    if a <= b and a < big:
        return side * (side * min(side * float(o[a]), side * stop) - entry), 'STOP'
    if b < a:
        return side * (tgt - entry), 'TARGET'
    return side * (float(D['c'][j1 - 1]) - entry), 'TIME'


def add_outcomes(F, bars):
    """Rejection label (the stats script's outcome) and the fade trade's net $ (LA.net_usd, 1 contract, baseline slippage = $4.00) per episode; `bars` = date -> session arrays."""
    rej, net, why = [], [], []
    for r in F.itertuples():
        D = bars[r.date]; rej.append(bool(ST.outcome(D, int(r.bar), r.lvl, r.sigma, int(r.side)))); t = fade_trade(D, int(r.bar), r.lvl, r.sigma, int(r.side))
        net.append(np.nan if t is None else LA.net_usd(t[0], 1, LA.SLIP_BASE)); why.append('NO_TRADE' if t is None else t[1])
    return F.assign(rej=np.array(rej, int), net=net, exit=why)


def fit_one(F, col, cluster=True):
    """Logistic regression of rejection on the standardised measure + controls (level group, side, time bucket, approach speed, touch-bar close distance, the last two standardised); rows missing the measure are dropped.
    Day-clustered SEs (statsmodels). Returns one dict; a failed fit gives p = NaN and the reason."""
    import statsmodels.formula.api as smf
    d = F.dropna(subset=[col, 'speed', 'cdist']).copy(); out = dict(measure=col, n=int(len(d)), n_days=int(d.date.nunique()), n_rej=int(d.rej.sum()))
    if len(d) < 100 or d[col].std(ddof=0) == 0 or d.rej.nunique() < 2:
        return dict(out, p=np.nan, error='too few rows / constant measure / constant outcome')
    for c in (col, 'speed', 'cdist'):
        d['z_' + c] = (d[c] - d[c].mean()) / d[c].std(ddof=0)
    # KNOWN ARTEFACT (review 2026-12-09; the acceptance pass of look 428 is WITHDRAWN because of it). The label is anchored on the LEVEL (level +/- 1 ATR) but the walk starts at the touch CLOSE, so for a driftless random
    # walk P(rejection) = clip((1 + cdist) / 2, 0, 1): linear in cdist, hard-capped at cdist >= 1. One linear LOGIT term for cdist cannot fit that shape, and any measure tied to the close position (acceptance: Spearman 0.62
    # with cdist) soaks up the misfit. A pure random walk run through this code reproduces the acceptance coefficient (about -0.03 to -0.06, z -3 to -6; reported -0.034, z -3.34). The selftest null asserts this failure.
    # A corrected model: cdist as quantile-bin dummies with the cdist >= 1 rows dropped (fit_one_binned below, which the null passes), or a label measured from the entry close +/- 1 ATR. NOT switched here: the model is
    # pre-registered; a change needs a prereg addendum and a new ledger look.
    f = f'rej ~ z_{col} + C(group) + C(side) + C(tb) + z_speed + z_cdist'
    try:
        mod = smf.logit(f, d)
        r = mod.fit(disp=0, maxiter=200, cov_type='cluster', cov_kwds={'groups': pd.factorize(d.date)[0]}) if cluster else mod.fit(disp=0, maxiter=200)
    except Exception as ex:   # separation / singular: reported, counted as p = 1 in Holm
        return dict(out, p=np.nan, error=repr(ex)[:200])
    k = f'z_{col}'; return dict(out, coef=float(r.params[k]), se=float(r.bse[k]), z=float(r.tvalues[k]), p=float(r.pvalues[k]), odds_ratio_per_sd=float(np.exp(r.params[k])), converged=bool(r.mle_retvals['converged']))


def fit_one_binned(F, col, bins=20, cluster=True):
    """CANDIDATE corrected model (review 2026-12-09), NOT called by run / analyze: as fit_one, but the touch-bar close distance enters as `bins` equal-count dummies and rows with cdist >= 1 (label fixed by geometry: the
    close is already at the target) are dropped. Using it on real outcomes needs a prereg addendum and a new look. Returns the same dict shape plus n_dropped_cdist_ge_1."""
    import statsmodels.formula.api as smf
    d = F.dropna(subset=[col, 'speed', 'cdist']); n0 = len(d); d = d[d.cdist < 1].copy(); out = dict(measure=col, model='binned_cdist', n=int(len(d)), n_days=int(d.date.nunique()), n_rej=int(d.rej.sum()), n_dropped_cdist_ge_1=int(n0 - len(d)))
    if len(d) < 100 or d[col].std(ddof=0) == 0 or d.rej.nunique() < 2:
        return dict(out, p=np.nan, error='too few rows / constant measure / constant outcome')
    for c in (col, 'speed'):
        d['z_' + c] = (d[c] - d[c].mean()) / d[c].std(ddof=0)
    d['cbin'] = pd.qcut(d.cdist, bins, labels=False, duplicates='drop')
    try:
        mod = smf.logit(f'rej ~ z_{col} + C(group) + C(side) + C(tb) + z_speed + C(cbin)', d)
        r = mod.fit(disp=0, maxiter=200, cov_type='cluster', cov_kwds={'groups': pd.factorize(d.date)[0]}) if cluster else mod.fit(disp=0, maxiter=200)
    except Exception as ex:
        return dict(out, p=np.nan, error=repr(ex)[:200])
    k = f'z_{col}'; return dict(out, coef=float(r.params[k]), se=float(r.bse[k]), z=float(r.tvalues[k]), p=float(r.pvalues[k]), odds_ratio_per_sd=float(np.exp(r.params[k])), converged=bool(r.mle_retvals['converged']))


def approach_flag(D, i, lvl, side, n=6):
    """Outcome-free: True when the touch at bar i is a CLEAN approach = nothing traded beyond the level (below a support, above a resistance) in the n bars before the touch bar (bars i-n..i-1; a trade exactly AT the
    level is clean). None when fewer than n earlier bars exist. Reads only bars < i; lvl = the level's value at the touch bar. Not used by run yet (review 2026-12-09)."""
    if i < n:
        return None
    return bool(side * ((D['l'][i - n:i].min() if side == 1 else D['h'][i - n:i].max()) - lvl) >= 0)


def quintiles(F, col):
    """Rejection rate by measure quintile (equal-count bins on the signed measure; ties can merge bins). No test."""
    d = F.dropna(subset=[col]).copy(); d['q'] = pd.qcut(d[col], 5, labels=False, duplicates='drop'); rows = []
    for q, g in d.groupby('q'):
        w = ST.wilson(int(g.rej.sum()), len(g)); rows.append(dict(bin=int(q), n=int(len(g)), lo=float(g[col].min()), hi=float(g[col].max()), rejection_rate=w['rate'], lo90=w['lo90'], hi90=w['hi90']))
    return rows


def trade_relevance(F, col):
    """Top vs bottom quintile bin of the signed measure: fade at the touch close, $ per trade = sum / N (hr-062), win rate, exit mix; N counts trades actually taken."""
    d = F.dropna(subset=[col]).copy(); d['q'] = pd.qcut(d[col], 5, labels=False, duplicates='drop'); res = {}
    for name, q in (('bottom', d.q.min()), ('top', d.q.max())):
        g = d[(d.q == q) & d.net.notna()]; res[name] = dict(n=int(len(g)), net_usd_per_trade=float(g.net.sum() / len(g)) if len(g) else None, win_rate=float((g.net > 0).mean()) if len(g) else None, exits=g.exit.value_counts().to_dict())
    g = d[d.net.notna()]; res['all'] = dict(n=int(len(g)), net_usd_per_trade=float(g.net.sum() / len(g)) if len(g) else None, win_rate=float((g.net > 0).mean()) if len(g) else None)
    return res


def analyze(F):
    """The six counted tests (one per measure: its coefficient != 0, two-sided), Holm at 0.10 over the six (a failed fit counts p = 1), quintile tables for all, trade relevance for the passing ones."""
    fits = [fit_one(F, m[2]) for m in MEAS]; ps = np.array([1.0 if not np.isfinite(f['p']) else f['p'] for f in fits]); adj = V.holm(ps); out = {}
    for m, f, a in zip(MEAS, fits, adj):
        f.update(holm_p=float(a), passes=bool(a < ALPHA), direction_known_a_priori=m[4], sign_applied=m[3], raw_column=m[1])
        if np.isfinite(f['p']) and 'coef' in f:
            f['coef_sign_vs_favours_rejection'] = ('favours rejection' if f['coef'] > 0 else 'against rejection') if m[4] else ('+ (pushing into) goes with MORE rejection' if f['coef'] > 0 else '+ (pushing into) goes with LESS rejection')
        out[m[0]] = dict(test=f, quintiles=quintiles(F, m[2]), trade_relevance=trade_relevance(F, m[2]) if f['passes'] else 'not reported (measure did not pass)')
    return out


def verdict(res):
    p = [k for k, v in res.items() if v['test']['passes']]
    return (f'Holm pass on the build window: {p}. Explore only; see the 2026-12-09 review note before any further look (this model lets a measure tied to the touch-bar close pass on a random walk; no sealed look is earned by this pass).'
            if p else 'NOT SHOWN: no measure passes Holm 0.10; the measures stay chart context only.')


def run():
    global CTX
    look = sys.argv[2] if len(sys.argv) > 2 else log_look('Row 428: six level-touch measures vs a 1-ATR rejection, logistic + controls, day-clustered, Holm 0.10 (explore, 2016-10..2020-12)', 6)
    t0 = time.time(); print('look', look, flush=True); CTX = LA.build_ctx(LA.BUILD); F = pd.read_parquet(EPIS); assert 'rej' not in F.columns and F.date.max() <= LA.BUILD[1]
    F = add_outcomes(F, CTX['bars']); print(f'{len(F)} episodes, rejection rate {F.rej.mean():.4f}, trades taken {int(F.net.notna().sum())}, {time.time() - t0:.0f}s', flush=True)
    res = analyze(F); R_ = dict(look=look, family=FAMILY, n_episodes=int(len(F)), n_days=int(F.date.nunique()), rejection_rate=float(F.rej.mean()), trades_taken=int(F.net.notna().sum()), exit_mix=F.exit.value_counts().to_dict(),
                                measures=res, verdict=verdict(res), note='explore only (the build years were read by row 427); a PASS is not a validated edge')
    json.dump(R_, open(RESULT, 'w'), indent=1, default=float); print(json.dumps({k: v['test'] for k, v in res.items()}, indent=1, default=float)); print(R_['verdict']); print(f'done {time.time() - t0:.0f}s -> {RESULT}')


# ------------------------------------------------------------------ stage selftest: synthetic only (LA.scen's planted touch of PD low 14990 on bar 108, sigma 20); no market data, no outcomes
K_ = 30000.0


class SStub:
    """TouchRef's three methods without data: 40 prints of size 20 at price `px` with aggressor sign `sd`, a 1..20 size pool (every print of 20 is 'large'), z = 10 x D~(20)."""
    def __init__(s, px=14995.0, sd=1.0):
        s.px, s.sd = px, sd

    def ticks(s, D, s0, end):
        t0 = float(D['sec'][s0 - 1]); return t0, (np.linspace(t0 + 0.5, end, 40), np.full(40, s.px), np.full(40, 20.0), np.full(40, s.sd))

    def sizes(s, end):
        return np.arange(2000) % 20 + 1.0

    def d20_z(s, end, d20):
        return 10.0 * d20


def mk_M(kind='rev', n=1100, seed=3):
    """Synthetic 1-minute closes from the 18:00 open: 'rev' = anti-persistent returns (VR < 1), 'trend' = persistent (VR > 1). The 09:30 bar-108 'now' is about minute 976; minutes after it are the FUTURE."""
    r = np.random.default_rng(seed).normal(size=n); phi = -0.7 if kind == 'rev' else 0.7; x = np.zeros(n)
    for k in range(1, n):
        x[k] = phi * x[k - 1] + r[k]
    return dict(msec=60.0 * np.arange(n), mc=15000.0 + np.cumsum(x))


def one(edit=None, lvl='pd_l', flip=False, M=None, cut=None, **stub):
    """Rows of the planted session (optionally price-flipped to a resistance, cut at bar `cut` and its minutes)."""
    D, _, sig = LA.scen(); D = {k: v.copy() for k, v in D.items()}; n = len(sig); M = mk_M() if M is None else M
    if edit:
        edit(D)
    E = {k: np.full(n, np.nan) for k in BL.ALL}; E[lvl][:] = 14990.0
    if flip:
        D = dict(sec=D['sec'], dur=D['dur'], o=K_ - D['o'], h=K_ - D['l'], l=K_ - D['h'], c=K_ - D['c'], buy=LA.VB - D['buy']); E2 = {k: np.full(n, np.nan) for k in BL.ALL}; E2['pd_h'] = K_ - E['pd_l']; E = E2; M = dict(M, mc=K_ - M['mc'])
    if cut is not None:
        end = D['sec'][cut]; D = {k: v[:cut + 1] for k, v in D.items()}; E = {k: v[:cut + 1] for k, v in E.items()}; sig = sig[:cut + 1]; k_ = (M['msec'] + 60.0) <= end + 1e-6; M = {k: v[k_] for k, v in M.items()}
    return episode_rows('2016-10-03', D, M, E, sig, [LA.BL_10], SStub(**stub), 20)


def selftest():
    res = []

    def chk(name, ok):
        res.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name)
    sets = lambda **kv: (lambda D: [D[k].__setitem__(sl, v) for k, (sl, v) in kv.items()])  # noqa: E731
    r0 = one(); chk('planted touch: exactly one episode row (bar 108, PD low, support side +1, group PD_HL, open bucket, no earlier episode)', len(r0) == 1 and r0[0]['bar'] == 108 and r0[0]['side'] == 1 and r0[0]['group'] == 'PD_HL' and r0[0]['tb'] == 'open' and r0[0]['prior'] == 0)
    r0 = r0[0]; D0, _, _ = LA.scen(); into = max(abs(D0['c'][107] - D0['o'][103]), 0.25) / max(abs((2.0 * D0['buy'][103:108] - LA.VB).sum()), 1.0); away = max(abs(D0['c'][108] - D0['o'][108]), 0.25) / max(abs(2.0 * D0['buy'][108] - LA.VB), 1.0)
    chk('1 absorption: equals ln(lambda_away / lambda_into) worked out by hand from the definition', abs(r0['absorb'] - np.log(away / into)) < 1e-9)
    small = one(edit=sets(o=(108, 14995.5)))[0]; chk('1 absorption direction: a touch bar that moves LESS per contract has a smaller ratio (+ = absorbing, the move per contract is large)', small['absorb'] < r0['absorb'])
    steep = one(edit=sets(o=(103, 15040.0)))[0]; chk('1 absorption direction: an approach that moved price MORE per contract (big lambda_into) lowers the ratio', steep['absorb'] < r0['absorb'])
    a_in, a_out = one(px=14985.0)[0], one(px=14995.0)[0]; chk('2 acceptance: all volume traded below the support = share 1 (m_accept -1); none beyond = share 0 (m_accept 0, higher = favours rejection)', a_in['acc_vol'] == 1.0 and a_out['acc_vol'] == 0.0)
    F = sign_measures(pd.DataFrame([a_in, a_out])); chk('2 acceptance sign: stored measure = -share, so the accepted case is LOWER', F.m_accept.tolist() == [-1.0, -0.0] and F.m_accept[0] < F.m_accept[1])
    rev, trend = one(M=mk_M('rev'))[0], one(M=mk_M('trend'))[0]; chk('3 variance ratio: anti-persistent minutes give VR < 1, persistent give VR > 1', rev['vr'] < 1.0 < trend['vr'])
    Fv = sign_measures(pd.DataFrame([rev, trend])); chk('3 variance ratio sign: stored = -VR, so mean-reverting (favours rejection) is HIGHER', Fv.m_vr[0] > Fv.m_vr[1])
    chk('3 variance ratio is None with 60 closes (needs 61)', ST.variance_ratio(np.arange(60.0) + np.random.default_rng(0).normal(size=60)) is None and ST.variance_ratio(np.arange(61.0) + np.random.default_rng(0).normal(size=61)) is not None)
    chk('4 large-print skew: bounce-side prints (buyers at a support) = +1, push-side prints = -1', one(sd=1.0)[0]['skew'] == 1.0 and one(sd=-1.0)[0]['skew'] == -1.0)
    sell = one(edit=sets(buy=(slice(89, 109), 100.0)))[0]; chk('5 delta-into: 20-bar SELLING into a support gives a POSITIVE stored z (+ = pushing into), the default buying run gives a negative one', sell['into_z'] > 0 > r0['into_z'])
    chk('5 delta-into: stored = -side x z (default: D~(20) = (8 x +400 - 6 x 300) / 10,000 = 0.14, z = 1.4, side +1 -> -1.4)', abs(r0['d20_z'] - 1.4) < 1e-9 and abs(r0['into_z'] + 1.4) < 1e-9)

    def e_touch(bars):   # earlier approach episodes: the low touches 14985 on bar x, a close >= 1 sigma away follows on bar x + 2 (so the next touch is a new episode)
        def f(D):
            for x in bars:
                D['l'][x] = 14985.0; D['c'][x + 2] = 15015.0; D['h'][x + 2] = 15016.0
        return f
    p1, p3 = one(edit=e_touch([40])), one(edit=e_touch([30, 50, 70]))
    chk('6 prior episodes: 1 / 3 earlier tests counted for the bar-108 episode (earlier episodes are rows too); stored = -count', [x['prior'] for x in p1 if x['bar'] == 108] == [1] and [x['prior'] for x in p3 if x['bar'] == 108] == [3])
    fm = sign_measures(pd.DataFrame([x for x in p3 if x['bar'] == 108])); chk('6 prior episodes sign: m_prior = -3 for three earlier tests', fm.m_prior.iloc[0] == -3.0)
    mi = one(flip=True, lvl='pd_l', sd=-1.0, px=K_ - 14995.0)[0]; ks = ['absorb', 'acc_vol', 'vr', 'skew', 'into_z', 'prior', 'speed', 'cdist']
    chk('MIRROR: the price-flipped session is a resistance touched from below (side -1, PD high) and every measure (delta-into in its signed form; the raw z flips by design) and control equals the support case', mi['side'] == -1 and mi['level'] == 'pd_h' and all(abs(mi[k] - r0[k]) < 1e-9 for k in ks))

    def late(D):
        for kk, sh in (('o', 7), ('h', 60), ('l', -60), ('c', -33)):
            D[kk][109:] += sh
        D['buy'][109:] = 0.0; D['dur'][109:] *= 3
    Mf = mk_M('rev'); Mm = {k: v.copy() for k, v in Mf.items()}; Mm['mc'][980:] += np.random.default_rng(5).normal(size=len(Mm['mc']) - 980) * 80
    ca = ['lvl', 'sigma', 'speed', 'cdist', 'absorb', 'acc_vol', 'vr', 'skew', 'd20_z', 'into_z', 'prior']; ra, rb, rc = one(M=Mf)[0], one(edit=late, M=Mm)[0], one(cut=108, M=Mf)[0]
    chk('NO LOOKAHEAD: mutating every later 500V bar and every later minute leaves all six measures and the controls at bar 108 identical', all(ra[k] == rb[k] or (np.isnan(ra[k]) and np.isnan(rb[k])) for k in ca))
    chk('NO LOOKAHEAD: arrays CUT at bar 108 (and its closed minutes) give the same row', all(abs(ra[k] - rc[k]) < 1e-9 or (np.isnan(ra[k]) and np.isnan(rc[k])) for k in ca))
    chk('level groups cover every entry level of the build', set(GROUP) == set(BL.ENTRY))
    # ---- outcome and fade trade on the planted long (level 14990, ATR 20: target 15010, stop 14970, entry = close of bar 108 = 14996)
    D, _, _ = LA.scen(); out = lambda **kv: (lambda X: (lambda f: (f(X), X)[1])(sets(**kv)))({k: v.copy() for k, v in D.items()})  # noqa: E731
    rj = lambda X, side=1, lv=14990.0: ST.outcome(X, 108, lv, 20.0, side)  # noqa: E731
    chk('outcome: target reached first = rejection; stop side first / same bar / neither = not', rj(out(h=(112, 15012.0))) is True and rj(out(h=(112, 15012.0), l=(110, 14969.0))) is False and rj(out(h=(110, 15012.0), l=(110, 14969.0))) is False and rj(out()) is False)
    sh = (LA.T(15, 50) - 5.0) - D['sec'][108]; Xe = out(h=(109, 15012.0)); chk('outcome: a target reached only after 15:50 is no rejection', rj(out(h=(109, 15012.0))) is True and rj(dict(Xe, sec=Xe['sec'] + sh)) is False)
    Xm = {k: K_ - v for k, v in dict(o=D['o'], h=D['l'], l=D['h'], c=D['c']).items()}; Xm = dict(Xm, sec=D['sec'], dur=D['dur'], buy=D['buy']); Xm['l'][112] = K_ - 15012.0
    chk('outcome mirror: the resistance case rejects when price falls 1 ATR before it rises 1 ATR', ST.outcome(Xm, 108, K_ - 14990.0, 20.0, -1) is True)
    ft = lambda X, side=1, lv=14990.0: fade_trade(X, 108, lv, 20.0, side)  # noqa: E731
    t = ft(out(h=(112, 15011.0))); chk('fade trade: target = +14 points (entry 14996, target 15010), kind TARGET, net $24 after $4.00', t == (14.0, 'TARGET') and abs(LA.net_usd(t[0], 1, LA.SLIP_BASE) - 24.0) < 1e-9)
    chk('fade trade: stop = -26 points; an open beyond the stop fills at the open (-36); a bar holding both stop and target = STOP', ft(out(l=(110, 14969.0))) == (-26.0, 'STOP') and ft(out(o=(110, 14960.0), l=(110, 14960.0))) == (-36.0, 'STOP') and ft(out(h=(110, 15012.0), l=(110, 14969.0))) == (-26.0, 'STOP'))
    chk('fade trade: neither level reached = TIME exit at the last close (+4); entry beyond the stop = no trade', ft(out()) == (4.0, 'TIME') and ft(out(c=(108, 14960.0))) is None)
    chk('fade trade agrees with the outcome label (TARGET <=> rejection) on 5 hand cases', all((ft(X) is not None and ft(X)[1] == 'TARGET') == rj(X) for X in (out(h=(112, 15012.0)), out(l=(110, 14969.0)), out(h=(110, 15012.0), l=(110, 14969.0)), out(), out(h=(112, 15012.0), l=(113, 14969.0)))))
    # ---- model on synthetic data: one planted measure, the rest noise, day effects
    rg = np.random.default_rng(11); nd, per = 300, 20; N = nd * per; day = np.repeat(np.arange(nd), per); ud = rg.normal(0, 0.5, nd)[day]; G = pd.DataFrame({'date': [f'd{k:03d}' for k in day], 'group': rg.choice(['A', 'B', 'C'], N), 'side': rg.choice([1, -1], N),
                                                                                                                'tb': rg.choice(['open', 'mid', 'late'], N), 'speed': rg.normal(size=N), 'cdist': rg.normal(size=N)})
    for c in SIGNED:
        G[c] = rg.normal(size=N)
    G['m_vr'] = rg.normal(0, 1, nd)[day] + 0.3 * rg.normal(size=N); G.loc[rg.random(N) < 0.05, 'm_skew'] = np.nan; G['rej'] = (rg.random(N) < 1 / (1 + np.exp(-(-0.2 + ud + 0.35 * G.m_absorb)))).astype(int)
    G['net'] = np.where(G.rej == 1, 24.0, -26.0); G['exit'] = np.where(G.rej == 1, 'TARGET', 'STOP'); an = analyze(G); t0_, t1_ = an['absorb']['test'], an['skew']['test']
    chk(f'model: the planted absorb effect is found (coef {t0_["coef"]:+.3f}, Holm p {t0_["holm_p"]:.4f}, passes) and carries the right sign / quintile order', t0_['passes'] and t0_['coef'] > 0 and an['absorb']['quintiles'][-1]['rejection_rate'] > an['absorb']['quintiles'][0]['rejection_rate'])
    chk('model: the five noise measures do not pass; trade relevance is reported only for the passing one', [k for k, v in an.items() if v['test']['passes']] == ['absorb'] and isinstance(an['absorb']['trade_relevance'], dict) and isinstance(an['prior']['trade_relevance'], str))
    chk(f'model: rows missing a measure are dropped for that test only (skew n {t1_["n"]} < {N})', t1_['n'] < N and an['accept']['test']['n'] == N)
    nc, cl = fit_one(G, 'm_vr', cluster=False), fit_one(G, 'm_vr', cluster=True); chk(f'model: day-clustered SE ({cl["se"]:.3f}) exceeds the naive SE ({nc["se"]:.3f}) when the measure is shared within a day', cl['se'] > 1.2 * nc['se'])
    chk('Holm 0.10 over six: p = 0.01 alone among five 0.9s adjusts to 0.06 (pass), 0.03 among the same does not (0.18)', abs(V.holm([0.01, .9, .9, .9, .9, .9])[0] - 0.06) < 1e-9 and V.holm([0.03, .9, .9, .9, .9, .9])[0] > ALPHA)
    chk('verdict text: a Holm pass says explore only + points at the 2026-12-09 review note and promises no sealed look; no pass = NOT SHOWN', 'see the 2026-12-09 review note' in verdict(an) and 'Earns' not in verdict(an) and verdict({'x': {'test': {'passes': False}}}).startswith('NOT SHOWN'))
    # ---- KNOWN ARTEFACT null (review 2026-12-09): the label is drawn from the random-walk geometry P = clip((1 + cdist) / 2, 0, .993) alone; the measure is acceptance-like (tied to cdist, 60% zeros) and carries NO information
    from scipy.stats import binom
    KN = 10; bound = int(binom.ppf(0.99, KN, 0.05)); lin = bnd = 0; cs = []   # cv-120: a 0.05 test may reject by chance; the bound is the binomial 99% point, not '0 of N'
    for k in range(KN):
        rk = np.random.default_rng([20261209, k]); nd, per = 1000, 20; N = nd * per; day = np.repeat(np.arange(nd), per); cd = -0.5 + rk.gamma(3.0, 0.27, N)
        Z = pd.DataFrame({'date': [f'd{x:04d}' for x in day], 'group': rk.choice(['A', 'B', 'C'], N), 'side': rk.choice([1, -1], N), 'tb': rk.choice(['open', 'mid', 'late'], N), 'speed': rk.normal(size=N), 'cdist': cd})
        Z['m_null'] = -np.clip(0.12 - 1.0 * cd + 0.25 * rk.normal(size=N), 0, 1); Z['rej'] = (rk.random(N) < np.clip((1 + cd) / 2, 0, 0.993)).astype(int)
        a, b = fit_one(Z, 'm_null'), fit_one_binned(Z, 'm_null'); cs.append(a['coef']); lin += bool(a['p'] < 0.05 and a['coef'] < 0); bnd += bool(b['p'] < 0.05)
    chk(f'KNOWN ARTEFACT documented: on a pure random-walk label the CURRENT linear-control model "finds" the no-information measure in {lin}/{KN} draws (mean coef {np.mean(cs):+.3f}, same sign as look 428; chance bound {bound})', lin > bound)
    chk(f'the binned-control variant (fit_one_binned, not used by run) holds its size on the same null: {bnd}/{KN} rejections at 0.05 (chance bound {bound})', bnd <= bound)
    # ---- approach_flag on the planted touch (bar 108, support 14990; mirror = resistance K_ - 14990)
    Da, _, _ = LA.scen(); af = lambda side=1, lv=14990.0, i=108, **kv: approach_flag((lambda X: (sets(**kv)(X), X)[1])({k: v.copy() for k, v in Da.items()}), i, lv, side)  # noqa: E731
    base_ok = float(Da['l'][102:108].min()) >= 14990.0; chk('approach_flag setup: the planted session has nothing below 14990 in bars 102..107', base_ok)
    chk('approach_flag: clean approach = True; a low below the level inside the six bars (bar 105) = False; the same low at bar 101 (outside the window) = True; a low exactly AT the level = True',
        af() is True and af(l=(105, 14985.0)) is False and af(l=(101, 14985.0)) is True and af(l=(105, 14990.0)) is True)
    Dm = dict(Da, h=K_ - Da['l'], l=K_ - Da['h']); hm = Dm['h'].copy(); hm[105] = K_ - 14985.0
    chk('approach_flag mirror: resistance (side -1) clean = True, a high above it at bar 105 = False', approach_flag(Dm, 108, K_ - 14990.0, -1) is True and approach_flag(dict(Dm, h=hm), 108, K_ - 14990.0, -1) is False)
    chk('approach_flag is outcome-free: changing the touch bar and every later bar changes nothing; fewer than six earlier bars = None', af(l=(slice(108, None), 14000.0)) is True and af(l=(105, 14985.0), h=(slice(108, None), 16000.0)) is False and af(i=5) is None)
    print(f'{sum(res)}/{len(res)} checks passed'); sys.exit(0 if all(res) else 1)


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    {'selftest': selftest, 'dry': dry, 'run': run}.get(stage, lambda: sys.exit('usage: level_touch_measures.py selftest | dry | run [look_id]'))()
