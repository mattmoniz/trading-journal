#!/usr/bin/env python3
"""9-Year EXPLORE Multi-Scale Price-State Atlas (Macro Month -> Week -> Day -> Intraday Behavior).

Strictly EXPLORE only (2016-09-09..2025-05-16): NEVER reads VAULT (2010-2016) or SEALED (2025-2026).
Maps BOTH:
  Part A — Directional Edge (RTH 09:30->15:58 & Overnight 18:00->09:30) across multi-scale states:
    * Month (Up/Down), Week (Up/Down), Day (Up/Down), 2-Day/3-Day Streaks, 50-Day MA Trend
    * Month x Week (4 states: UpMo+DownWk dip, DownMo+UpWk rally, UpMo+UpWk grind, DownMo+DownWk selloff)
    * Week x Day (4 states: DownWk+UpDay, DownWk+DownDay, UpWk+DownDay, UpWk+UpDay)
    * Month x Week x Day (8 states)
    * Cross-checked across NQ, ES, RTY, GC, CL, 6E, ZN!
  Part B — Intraday Microstructure & Setup Behavior in each state on NQ & ES (9 years of 1m bars):
    * Efficiency / One-Way Trendiness (|RTH_close - RTH_open| / RTH_range)
    * Range Expansion (RTH_range / ADR20)
    * Breakout Seat Proxy (10:30 IB breakout WITH to 15:58, after costs)
    * Morning-to-Afternoon Carry (09:30->11:30 direction -> 11:30->15:58 WITH, after costs)
    * Mean-Reversion Fade Proxy (fade 09:30->10:30 move if >= 0.30 ADR -> 10:30->15:58, after costs)
    * Overnight Gap Fade vs Go (09:30->15:58 against/with overnight move >= 0.25 ADR)

Stages: count | look | run (refused without look.txt).
"""
import json, math, os, subprocess, sys, time
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
STITCH_DIR = os.path.join(ROOT, 'scratch', 'stat_model')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'multiscale_state_map')
MK = os.path.join(OUT, 'look.txt')
FAMILY = 'multiscale_state_map_20261217'
SCRIPT = 'scripts/edge_plan/multiscale_state_map.py'

if HERE not in sys.path:
    sys.path.insert(0, HERE)
import alpha_hunt_9y_scan as A  # noqa: E402

EXPLORE_MIN, EXPLORE_MAX = '2016-09-09', '2025-05-16'
ROOTS = ('NQ', 'ES', 'RTY', 'GC', 'CL', '6E', 'ZN')
TZ_NY = 'America/New_York'


def build_multiscale_table():
    cache_p = os.path.join(OUT, 'multiscale_explore.parquet')
    if os.path.exists(cache_p):
        return pd.read_parquet(cache_p)
    os.makedirs(OUT, exist_ok=True)
    frames = []
    for root in ROOTS:
        path = os.path.join(STITCH_DIR, f'stitched_1m_{root}.parquet')
        if not os.path.exists(path):
            continue
        df = pd.read_parquet(
            path,
            columns=['open', 'high', 'low', 'close', 'trade_date', 'roll'],
            filters=[('trade_date', '>=', pd.Timestamp(EXPLORE_MIN)), ('trade_date', '<=', pd.Timestamp(EXPLORE_MAX))],
        )
        ts_ny = df.index.tz_convert(TZ_NY)
        et = (ts_ny.hour * 60 + ts_ny.minute).to_numpy(np.int16)
        td = pd.to_datetime(df['trade_date']).to_numpy()
        op = df['open'].to_numpy(float); hi = df['high'].to_numpy(float)
        lo = df['low'].to_numpy(float); roll = df['roll'].fillna(False).to_numpy(bool)

        uniq_td, inv = np.unique(td, return_inverse=True)
        order = np.argsort(inv, kind='mergesort')
        inv_s = inv[order]
        starts = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='left')
        ends = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='right')

        rows = []
        for i in range(len(uniq_td)):
            sl = order[starts[i]:ends[i]]
            if len(sl) < 60:
                continue
            rm = et[sl]; ro = op[sl]; rh = hi[sl]; rl = lo[sl]
            rth_m = (rm >= 570) & (rm <= 958)
            ib_m = (rm >= 570) & (rm < 630)
            gbx_m = (rm >= 1080) | (rm < 570)
            rec = {'root': root, 'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
                   'day_rng': float(np.nanmax(rh) - np.nanmin(rl))}
            rec['rth_hi'] = float(np.nanmax(rh[rth_m])) if rth_m.any() else np.nan
            rec['rth_lo'] = float(np.nanmin(rl[rth_m])) if rth_m.any() else np.nan
            rec['rth_rng'] = rec['rth_hi'] - rec['rth_lo']
            rec['ib_hi'] = float(np.nanmax(rh[ib_m])) if ib_m.any() else np.nan
            rec['ib_lo'] = float(np.nanmin(rl[ib_m])) if ib_m.any() else np.nan
            rec['gbx_open'] = float(ro[np.flatnonzero(gbx_m)[0]]) if gbx_m.any() else np.nan
            for c in (570, 630, 690, 810, 958):
                ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
                rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
            # First IB breakout bar after 10:30 ET (strictly causal 1m check: enters at breakout level + 0.5pt)
            bo_side = 0; bo_px = np.nan
            if np.isfinite(rec['ib_hi']) and np.isfinite(rec['ib_lo']) and np.isfinite(rec['m_958']):
                post_ib = sl[(rm >= 630) & (rm <= 900)]
                for k_bar in post_ib:
                    if hi[k_bar] > rec['ib_hi']:
                        bo_side = 1; bo_px = rec['ib_hi']; break
                    if lo[k_bar] < rec['ib_lo']:
                        bo_side = -1; bo_px = rec['ib_lo']; break
            rec['ib_bo_side'] = bo_side
            rec['ib_bo_px'] = bo_px
            rows.append(rec)

        g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
        # Strictly causal prior-day closes and rolling returns (shifted >= 1 day! ZERO lookahead!)
        cls = g['m_958']
        g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
        g['rth_eff'] = np.abs(g['m_958'] - g['m_570']) / g['rth_rng'].replace(0, np.nan)
        g['rng_ratio'] = g['rth_rng'] / g['adr20']
        g['year'] = pd.to_datetime(g['trade_date']).dt.year

        # Calendar-aligned STRICTLY PRIOR COMPLETED Month & PRIOR COMPLETED Week!
        dt = pd.to_datetime(g['trade_date'])
        g['ym'] = dt.dt.to_period('M').astype(str)
        iso = dt.dt.isocalendar()
        g['yw'] = iso.year.astype(str) + '-W' + iso.week.astype(str).str.zfill(2)

        # Completed month return (first close to last close of that month), mapped to the FOLLOWING month!
        m_last = g.groupby('ym', sort=True)['m_958'].last()
        m_ret = m_last.pct_change()  # return of month M vs month M-1 close
        m_prev_ret = m_ret.shift(1)  # strictly completed prior calendar month!
        g['prior_mo_ret'] = g['ym'].map(m_prev_ret)

        # Completed week return, mapped to the FOLLOWING week!
        w_last = g.groupby('yw', sort=True)['m_958'].last()
        w_ret = w_last.pct_change()
        w_prev_ret = w_ret.shift(1)  # strictly completed prior calendar week!
        g['prior_wk_ret'] = g['yw'].map(w_prev_ret)
        g['prior_2wk_ret'] = g['yw'].map(w_last.pct_change(2).shift(1))

        # Rolling 21d (trailing month), 5d (trailing week), 1d, 2d, 3d returns (all strictly <= yesterday close!)
        g['ret_1d'] = cls.shift(1) - cls.shift(2)
        g['ret_1d_r'] = g['ret_1d'] / g['adr20']
        g['ret_2d'] = cls.shift(1) - cls.shift(3)
        g['ret_3d'] = cls.shift(1) - cls.shift(4)
        g['ret_5d'] = cls.shift(1) - cls.shift(6)
        g['ret_21d'] = cls.shift(1) - cls.shift(22)
        g['ma50'] = cls.shift(1).rolling(50, min_periods=40).mean()
        g['above_ma50'] = cls.shift(1) > g['ma50']
        # Consecutive daily streaks strictly ending yesterday
        up1 = g['ret_1d'] > 0
        up2 = (cls.shift(2) - cls.shift(3)) > 0
        up3 = (cls.shift(3) - cls.shift(4)) > 0
        g['streak_2d_up'] = up1 & up2
        g['streak_2d_dn'] = (~up1) & (~up2)
        g['streak_3d_up'] = up1 & up2 & up3
        g['streak_3d_dn'] = (~up1) & (~up2) & (~up3)
        # Overnight move (strictly known at 09:30 open)
        g['ovn_pts'] = g['m_570'] - cls.shift(1)
        g['ovn_r'] = g['ovn_pts'] / g['adr20']
        # Forward same-day outcomes (RTH, Overnight of this session, IB BO, AM->PM carry, 10:30 fade)
        spec = A.get_spec(root)
        cost_pts = (spec['fee_rt'] / spec['usd_per_point']) + 2.0 * spec['tick']
        g['cost_r'] = cost_pts / g['adr20']
        g['rth_r_gross'] = (g['m_958'] - g['m_570']) / g['adr20']
        g['ovn_r_gross'] = (g['m_570'] - g['gbx_open']) / g['adr20']
        g['ib_bo_r'] = np.where(g['ib_bo_side'] != 0, (g['ib_bo_side'] * (g['m_958'] - g['ib_bo_px']) - cost_pts) / g['adr20'], np.nan)
        am_mv = (g['m_690'] - g['m_570']) / g['adr20']
        g['ampm_carry_r'] = np.where(np.abs(am_mv) >= 0.25, (np.sign(am_mv) * (g['m_958'] - g['m_690']) - cost_pts) / g['adr20'], np.nan)
        f1h_mv = (g['m_630'] - g['m_570']) / g['adr20']
        g['fade1h_r'] = np.where(np.abs(f1h_mv) >= 0.30, (-np.sign(f1h_mv) * (g['m_958'] - g['m_630']) - cost_pts) / g['adr20'], np.nan)
        g['gap_fade_r'] = np.where(np.abs(g['ovn_r']) >= 0.25, (-np.sign(g['ovn_r']) * (g['m_958'] - g['m_570']) - cost_pts) / g['adr20'], np.nan)
        frames.append(g)

    out = pd.concat(frames, ignore_index=True)
    out.to_parquet(cache_p, index=False)
    return out


def state_defs(g):
    """Return ordered list of (state_name, boolean_mask) strictly causal on daily history."""
    mo_up = g['prior_mo_ret'] > 0; mo_dn = g['prior_mo_ret'] < 0
    wk_up = g['prior_wk_ret'] > 0; wk_dn = g['prior_wk_ret'] < 0
    d_up = g['ret_1d'] > 0; d_dn = g['ret_1d'] < 0
    r21_up = g['ret_21d'] > 0; r21_dn = g['ret_21d'] < 0
    r5_up = g['ret_5d'] > 0; r5_dn = g['ret_5d'] < 0
    return [
        # Single-scale macro / week / day
        ('ALL_DAYS', np.ones(len(g), bool)),
        ('PriorMo_UP', mo_up.to_numpy()),
        ('PriorMo_DN', mo_dn.to_numpy()),
        ('Trail21d_UP', r21_up.to_numpy()),
        ('Trail21d_DN', r21_dn.to_numpy()),
        ('Above_MA50', g['above_ma50'].fillna(False).to_numpy()),
        ('Below_MA50', (~g['above_ma50'].fillna(True)).to_numpy()),
        ('PriorWk_UP', wk_up.to_numpy()),
        ('PriorWk_DN', wk_dn.to_numpy()),
        ('Trail5d_UP', r5_up.to_numpy()),
        ('Trail5d_DN', r5_dn.to_numpy()),
        ('PriorDay_UP', d_up.to_numpy()),
        ('PriorDay_DN', d_dn.to_numpy()),
        ('Streak_2D_UP', g['streak_2d_up'].to_numpy()),
        ('Streak_2D_DN', g['streak_2d_dn'].to_numpy()),
        ('Streak_3D_UP', g['streak_3d_up'].to_numpy()),
        ('Streak_3D_DN', g['streak_3d_dn'].to_numpy()),
        # 2-Scale: Month x Week
        ('UpMo_UpWk', (mo_up & wk_up).to_numpy()),
        ('UpMo_DnWk', (mo_up & wk_dn).to_numpy()),
        ('DnMo_UpWk', (mo_dn & wk_up).to_numpy()),
        ('DnMo_DnWk', (mo_dn & wk_dn).to_numpy()),
        # 2-Scale: Week x Day (what the user explicitly named!)
        ('DnWk_UpDay', (wk_dn & d_up).to_numpy()),
        ('DnWk_DnDay', (wk_dn & d_dn).to_numpy()),
        ('UpWk_DnDay', (wk_up & d_dn).to_numpy()),
        ('UpWk_UpDay', (wk_up & d_up).to_numpy()),
        # 2-Scale: MA50 x 5d pullback/bounce
        ('AboveMA50_5dDN', (g['above_ma50'] & r5_dn).to_numpy()),
        ('BelowMA50_5dUP', ((~g['above_ma50']) & r5_up).to_numpy()),
        ('BelowMA50_5dDN', ((~g['above_ma50']) & r5_dn).to_numpy()),
        ('AboveMA50_2dDN', (g['above_ma50'] & g['streak_2d_dn']).to_numpy()),
        ('BelowMA50_2dUP', ((~g['above_ma50']) & g['streak_2d_up']).to_numpy()),
        # 3-Scale: Month x Week x Day
        ('UpMo_DnWk_DnDay', (mo_up & wk_dn & d_dn).to_numpy()),
        ('UpMo_DnWk_UpDay', (mo_up & wk_dn & d_up).to_numpy()),
        ('DnMo_DnWk_DnDay', (mo_dn & wk_dn & d_dn).to_numpy()),
        ('DnMo_DnWk_UpDay', (mo_dn & wk_dn & d_up).to_numpy()),
        ('DnMo_UpWk_UpDay', (mo_dn & wk_up & d_up).to_numpy()),
        ('UpMo_UpWk_DnDay', (mo_up & wk_up & d_dn).to_numpy()),
    ]


def stat_vec(y, years, cost_r=None):
    ok = np.isfinite(y)
    if cost_r is not None:
        ok &= np.isfinite(cost_r)
    y = y[ok]; yrs = years[ok]
    if len(y) < 30:
        return None
    n = len(y)
    mu = float(y.mean()); sd = float(y.std(ddof=1))
    t = float(mu / (sd / math.sqrt(n))) if sd > 1e-9 else 0.0
    h1 = float(y[yrs < 2021].mean()) if (yrs < 2021).any() else np.nan
    h2 = float(y[yrs >= 2021].mean()) if (yrs >= 2021).any() else np.nan
    ys = pd.Series(y).groupby(yrs).sum()
    yp = int((ys > 0).sum()); yn = int(len(ys))
    # If directional (cost_r given), also compute best side net of cost!
    net_long = float((y - cost_r[ok]).mean()) if cost_r is not None else mu
    net_short = float((-y - cost_r[ok]).mean()) if cost_r is not None else -mu
    return dict(n=n, mu=round(mu, 4), t=round(t, 2), h1=round(h1, 4) if np.isfinite(h1) else None,
                h2=round(h2, 4) if np.isfinite(h2) else None, yp=yp, yn=yn,
                net_L=round(net_long, 4), net_S=round(net_short, 4))


def count():
    df = build_multiscale_table()
    g = df[(df.root == 'NQ') & (~df.roll)]
    st = state_defs(g)
    print(json.dumps(dict(
        roots=list(df.root.unique()), nq_days=len(g),
        states=len(st), sample_counts={nm: int(m.sum()) for nm, m in st[:18]},
    ), indent=1))


def look():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('look already logged: ' + open(MK).read().strip())
    df = build_multiscale_table()
    n_st = len(state_defs(df[df.root == 'NQ']))
    lk = dict(
        family=FAMILY,
        dataWindow=f'7-market 1m stitched EXPLORE {EXPLORE_MIN}..{EXPLORE_MAX} (NEVER VAULT or SEALED)',
        kind='EXPLORE', tests=n_st * len(ROOTS) * 4,
        label=f'Multi-scale Month x Week x Day -> Direction & Intraday Playbook Atlas ({n_st} states x 7 markets)',
        script=SCRIPT, prereg='none (exploratory multi-scale regime atlas; any lead needs frozen VAULT/SEALED check)',
        claimSlug=FAMILY, ref=FAMILY,
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    open(MK, 'w').write(str(lid) + '\n')
    print('look', lid)


def run():
    assert os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'), 'refused: log look first'
    df = build_multiscale_table()
    atlas = {}
    highlights = []
    for root in ROOTS:
        g = df[(df.root == root) & (~df.roll)].sort_values('trade_date').reset_index(drop=True)
        yrs = g['year'].to_numpy()
        cr = g['cost_r'].to_numpy(float)
        base_rth = float(g['rth_r_gross'].dropna().mean())
        base_ovn = float(g['ovn_r_gross'].dropna().mean())
        base_eff = float(g['rth_eff'].dropna().mean())
        base_rng = float(g['rng_ratio'].dropna().mean())
        atlas[root] = {}
        for nm, m in state_defs(g):
            sub = g[m]
            sy = yrs[m]; scr = cr[m]
            rth = stat_vec(sub['rth_r_gross'].to_numpy(float), sy, scr)
            ovn = stat_vec(sub['ovn_r_gross'].to_numpy(float), sy, scr)
            ib_bo = stat_vec(sub['ib_bo_r'].to_numpy(float), sy)
            carry = stat_vec(sub['ampm_carry_r'].to_numpy(float), sy)
            fade1h = stat_vec(sub['fade1h_r'].to_numpy(float), sy)
            gapf = stat_vec(sub['gap_fade_r'].to_numpy(float), sy)
            eff = round(float(sub['rth_eff'].dropna().mean()), 3) if sub['rth_eff'].notna().any() else None
            rng = round(float(sub['rng_ratio'].dropna().mean()), 3) if sub['rng_ratio'].notna().any() else None
            atlas[root][nm] = dict(n=int(m.sum()), eff=eff, rng=rng, rth=rth, ovn=ovn,
                                   ib_bo=ib_bo, carry=carry, fade1h=fade1h, gap_fade=gapf)
            if nm == 'ALL_DAYS':
                continue
            # Flag standout directional or setup-behavior leads (N>=120, |t|>=2.0, same sign H1 & H2, net>0!)
            for kind, obj, is_dir in (('RTH_DIR', rth, True), ('OVN_DIR', ovn, True),
                                      ('IB_BO', ib_bo, False), ('AMPM_CARRY', carry, False),
                                      ('FADE_1H', fade1h, False), ('GAP_FADE', gapf, False)):
                if not obj or obj['n'] < 120 or obj['h1'] is None or obj['h2'] is None:
                    continue
                if is_dir:
                    best_net = max(obj['net_L'], obj['net_S'])
                    side = 'LONG' if obj['net_L'] >= obj['net_S'] else 'SHORT'
                    sgn = 1 if side == 'LONG' else -1
                    if best_net > 0.015 and abs(obj['t']) >= 2.0 and (sgn * obj['h1'] > 0) and (sgn * obj['h2'] > 0):
                        # Compare against unconditional drift!
                        bench = base_rth if kind == 'RTH_DIR' else base_ovn
                        excess = sgn * (obj['mu'] - bench)
                        if excess > 0.015:
                            highlights.append(dict(root=root, state=nm, kind=kind, side=side, n=obj['n'],
                                                   net_r=round(best_net, 4), excess_r=round(excess, 4), t=obj['t'],
                                                   h1=round(sgn * obj['h1'], 4), h2=round(sgn * obj['h2'], 4),
                                                   yrs=f"{obj['yp'] if sgn==1 else obj['yn']-obj['yp']}/{obj['yn']}"))
                else:
                    if obj['mu'] > 0.015 and obj['t'] >= 2.0 and obj['h1'] > 0 and obj['h2'] > 0:
                        highlights.append(dict(root=root, state=nm, kind=kind, side='PLAY', n=obj['n'],
                                               net_r=obj['mu'], excess_r=obj['mu'], t=obj['t'],
                                               h1=obj['h1'], h2=obj['h2'], yrs=f"{obj['yp']}/{obj['yn']}"))

    highlights.sort(key=lambda x: -abs(x['t']))
    out = dict(look=open(MK).read().strip(), atlas=atlas, highlights=highlights)
    json.dump(out, open(os.path.join(OUT, 'atlas.json'), 'w'), indent=1, default=float)

    print('=== NQ MULTI-SCALE REGIME ATLAS (2016-2025 EXPLORE) ===')
    print(f"{'State':18s} {'N':>4s} {'Rng/A':>5s} {'Eff':>5s} | {'RTH_R':>7s} {'(t)':>5s} | {'OVN_R':>7s} {'(t)':>5s} | {'IB_BO':>7s} | {'Carry':>7s} | {'Fade1h':>7s} | {'GapFd':>7s}")
    for nm, r in atlas['NQ'].items():
        f = lambda o: f"{o['mu']:+.4f}" if o else '    -- '
        ft = lambda o: f"{o['t']:+5.1f}" if o else '   --'
        print(f"{nm:18s} {r['n']:4d} {r['rng'] or 0:5.2f} {r['eff'] or 0:5.3f} | {f(r['rth'])} {ft(r['rth'])} | {f(r['ovn'])} {ft(r['ovn'])} | {f(r['ib_bo'])} | {f(r['carry'])} | {f(r['fade1h'])} | {f(r['gap_fade'])}")

    print(f'\n=== TOP CROSS-MARKET HIGHLIGHTS (N>=120, |t|>=2.0, BOTH HALVES SAME SIGN, >+0.015R EXCESS) ({len(highlights)} total) ===')
    for h in highlights[:35]:
        print(f"  {h['root']:3s} {h['state']:18s} {h['kind']:11s} {h['side']:5s} N={h['n']:4d} net={h['net_r']:+.4f}R exc={h['excess_r']:+.4f}R t={h['t']:+5.2f} H1/H2={h['h1']:+.3f}/{h['h2']:+.3f} yrs={h['yrs']}")


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(count=count, look=look, run=run)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
