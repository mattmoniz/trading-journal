#!/usr/bin/env python3
"""Row 361 (docs/CLOSE_TEN_MINUTES_PREREG_20261207.md): the last ten minutes on big-move days, NQ (ES beside).
Mechanism: funds that must restore a fixed leverage or a hedge at the close trade WITH the day's move, in size proportional to it, and the closing-auction imbalance is
public in the last ten minutes. Rows 259 / 263 traded 15:30-16:00 on busy days and showed nothing; row 314 found a push at 15:50:00 with the move and a snap AGAINST it at
16:00:00, so this window is 15:50-15:59 and ends a minute before 16:00.
  Reading at 15:50 (bars that start before 15:50): r = log(price now / yesterday's 16:00 price). BIG MOVE = |r| in the top third of the prior 60 usable sessions.
  Trade: in at the open of the 15:50 bar WITH the sign of r, out at the open of the 15:59 bar. Move as a share of ADR20 (cash-hours range, prior 20 sessions).
  Counted: the move minus the cost at TODAY'S range (1.5 NQ points on an ADR20 of 910.4 = 0.165% of the range, the house convention of the roster trades).
Stage 1 `run`: 2016-09-09..2025-05-16. In-sample for the window (row 314 was read on these years): a GATE, not proof.
Stage 2 `vault`: 2010-03-11..2016-09-08, never opened for the close: the ONE counted look, only if the gate opens. Stages: selftest | power | run | vault | audit."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import screen_lib as L  # noqa: E402

V = L.V
FAMILY = CLAIM = 'close_ten_minutes_20261207'; PREREG = 'docs/CLOSE_TEN_MINUTES_PREREG_20261207.md'; SCRIPT = 'scripts/edge_plan/close_ten_minutes.py'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'close_ten_minutes')
LO, HI, HALF, VLO, VHI, VHALF, ALPHA = '2016-09-09', '2025-05-16', '2021-01-01', '2010-03-11', '2016-09-08', '2013-07-01', 0.10
ADR_NOW = 910.4; assert L.OM.OYC.ADR_NOW == ADR_NOW                  # NQ points: the range every recent row quotes "today's dollars" at
COST_PTS, LADDER_PTS = 1.5, (1.0, 1.5, 2.5)                          # NQ round trip: one tick a side + the 2-dollar commission on a micro (row 259's fills), in points
COST_NOW = COST_PTS / ADR_NOW                                        # the counted cost, as a share of the range
SIG, HOLD, PLACEBO, ERAS = 950, 9, (830, 890), (('2016-19', '2016-01-01', '2019-12-31'), ('2020-22', '2020-01-01', '2022-12-31'), ('2023-25', '2023-01-01', '2025-12-31'))
VERAS = (('2010-12', '2010-01-01', '2012-12-31'), ('2013-14', '2013-01-01', '2014-12-31'), ('2015-16', '2015-01-01', '2016-12-31'))          # review J222: the older years get their own eras


def day_table(B, sig=SIG):
    """One row a session. Yesterday's 16:00 price and today's price at `sig` come from bars that START before those times; the entry is the open of the bar that starts at
    `sig`, the exit the open of the bar that starts HOLD minutes later. Sessions with a contract change since yesterday's close, or a missing bar, are not usable."""
    T = L.sessions(B, (B.et >= 570) & (B.et <= 959), min_bars=300)
    for name, lo, hi, what, which in (('p16', 955, 959, 'close', 'last'), ('c16', 955, 959, 'contract', 'last'), ('ps', sig - 5, sig - 1, 'close', 'last'), ('e', sig, sig, 'open', 'first'),
                                      ('cs', sig, sig, 'contract', 'first'), ('e_ns', sig, sig, 'ns', 'first'), ('x', sig + HOLD, sig + HOLD, 'open', 'first')):
        T[name] = L.at_clock(B, 'et', lo, hi, what, which).reindex(T.index)
    T['p16_prev'], T['c16_prev'] = T.p16.shift(1), T.c16.shift(1)
    ok = T.usable & T.adr.notna() & T.ps.notna() & T.e.notna() & T.x.notna() & T.p16_prev.notna() & (T.c16_prev == T.cs)
    T['r'] = np.log(T.ps / T.p16_prev).where(ok)
    return rule(T)


def rule(T):
    """Pure: rank of |r| against the prior 60 sessions with a reading; BIG = top third; side = the sign of r; the move with the side as a share of ADR20."""
    T = T.copy(); T['rank'] = L.prior_rank(T.r.abs().to_numpy()); T['side'] = np.sign(T.r); T['ranked'] = T['rank'].notna() & (T.r != 0); T['event'] = T.ranked & (T['rank'] >= L.TOP)
    T['move'] = (T.side * (T.x - T.e) / T.adr).where(T.ranked)
    return T


def era_cost(root, adr_ticks):
    """The cost at each session's OWN range (older years had a far smaller range, so the same points were a larger share)."""
    return (COST_PTS if root == 'NQ' else 0.9) / (np.asarray(adr_ticks, float) * 0.25)          # ES: half a point of slippage + 0.4 point commission on a micro (row 259)


def stats(T, root, half, eras=ERAS):
    R = T[T.ranked]; ev, non = R[R.event], R[~R.event]; x, d = ev.move.to_numpy(), ev.index.to_numpy(); adr_pts = ev.adr.to_numpy() * 0.25
    cost = np.full(len(ev), COST_NOW) if root == 'NQ' else era_cost(root, ev.adr)
    pdiff, cidiff, dff = L.diff_boot(x, d, non.move.to_numpy(), non.index.to_numpy())
    r = L.summary(x, cost, d, half, (), ev.adr.to_numpy(), dict(cost_label="today's cost" if root == 'NQ' else 'the cost at its own range (ES has no today figure here)',
        excess=float(dff), excess_p=float(pdiff), excess_ci90=cidiff, other_days=[int(len(non)), float(non.move.mean())], with_up=[int((ev.side > 0).sum()), float(x[(ev.side > 0).to_numpy()].mean())],
        with_down=[int((ev.side < 0).sum()), float(x[(ev.side < 0).to_numpy()].mean())], top_tenth=[int((ev['rank'] >= 0.9).sum()), float(ev.move[ev['rank'] >= 0.9].mean())],
        thirds_of_rank=[float(R.move[(R['rank'] >= a) & (R['rank'] < b)].mean()) for a, b in ((0, 1 / 3), (1 / 3, 2 / 3), (2 / 3, 1.01))], net_at_own_range=float((x - era_cost(root, ev.adr)).mean()),
        eras={n: [int(k.sum()), float(x[k].mean())] for n, a, b in eras for k in [((ev.index >= pd.Timestamp(a)) & (ev.index <= pd.Timestamp(b)))]},
        ladder_net_today={f'{p:g} pt': float((x - p / ADR_NOW).mean()) for p in LADDER_PTS} if root == 'NQ' else None, usd_today_per_mnq=float((x.mean() * ADR_NOW - COST_PTS) * 2.0) if root == 'NQ' else None, adr_points_median=float(np.median(adr_pts))))
    return r


def gate(r):
    return bool(r['mean'] > 0 and r['p_one'] <= ALPHA and r['excess'] > 0)


def show(tag, r):
    print(f"{tag}: n {r['n']} | 9 minutes BEFORE costs {r['gross']:+.5f} of ADR20 (p {r['gross_p']:.4f}) | AFTER {r['cost_label']} ({r['cost']:.5f}) {r['mean']:+.5f} (90% {r['ci90'][0]:+.5f} to {r['ci90'][1]:+.5f}), p {r['p_one']:.4f} | finds from {r['found_80pct']:.5f}"
          f" | halves {' / '.join('n/a' if h is None else f'{h:+.5f}' for h in r['halves'])} | above zero {r['above_zero']:.3f}" + (f" | today's dollars a trade, one MNQ {r['usd_today_per_mnq']:+.2f}" if r['usd_today_per_mnq'] is not None else ''))
    print(f"     against the other days {r['excess']:+.5f} (p {r['excess_p']:.4f}); other days {r['other_days']} | with an up day {r['with_up']} | with a down day {r['with_down']} | top tenth {r['top_tenth']} | thirds of the rank {r['thirds_of_rank']}")
    print(f"     eras (n, before costs) {r['eras']} | cost ladder today {r['ladder_net_today']} | after the cost at each session's own range {r['net_at_own_range']:+.5f} (median range {r['adr_points_median']:.0f} points)")


def power():
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in ('NQ', 'ES'):
        B = L.load(root, LO, HI); T = day_table(B); R = T[T.ranked]; sd_all = float(np.nanstd(((T.x - T.e) / T.adr).where(T.r.notna())))          # unsigned 9-minute move, every usable session: no signal is read
        res[root] = dict(sessions=int(len(T)), with_reading=int(T.r.notna().sum()), ranked=int(len(R)), events=int(R.event.sum()), up_days=int((R.side[R.event] > 0).sum()), on_grid=L.on_grid(root, LO, HI),
                         adr_points_median=float(T.adr.median() * 0.25), sd_9m_all_sessions=sd_all, found_80pct=2.80 * sd_all / np.sqrt(max(int(R.event.sum()), 1)), cost_today_share=COST_NOW if root == 'NQ' else None,
                         cost_own_range_median=float(np.nanmedian(era_cost(root, T.adr[T.r.notna()]))))
    L.jd(res, os.path.join(OUT, 'power.json')); print(json.dumps(res, indent=1)); return res


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('refused: stage 1 of row 361 was spent (' + rp + ')')
    assert os.path.exists(os.path.join(OUT, 'power.json')), 'run the power stage first (prereg section 3)'
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(L.log_look(dict(family=FAMILY, dataWindow='NQ 2016-09-09..2025-05-16, 1-minute bars (explore; these years were read for the close by rows 55, 259, 263, 314); ES beside', kind='EXPLORE', tests=1,
                                                label='row 361 stage 1: the last ten minutes with the day on big-move days (15:50 to 15:59), the gate for one look at 2010-2016', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                                                notes='1 gate test on NQ (after the cost at today\'s range); ES, the other clocks, the eras and the dose are described, counted 0'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); res = {}
    for root in ('NQ', 'ES'):
        B = L.load(root, LO, HI); T = day_table(B); res[root] = stats(T, root, HALF); T.to_parquet(os.path.join(OUT, f'days_{root}.parquet')); show(f'{root} 15:50', res[root])
        if root == 'NQ':
            for sg in PLACEBO:
                P = day_table(B, sg); pe = P[P.event]; res[f'NQ_other_clock_{sg // 60}:{sg % 60:02d}'] = [int(len(pe)), float(pe.move.mean())]
            print('     the same rule at other clocks (n, before costs):', {k: v for k, v in res.items() if k.startswith('NQ_other')})
    res['gate_open'] = gate(res['NQ']); res['verdict'] = 'GATE OPEN: the 2010-2016 look may be spent' if res['gate_open'] else 'NOT SHOWN (the gate stays closed; 2010-2016 is not opened)'; res['look'] = open(mk).read().strip()
    L.jd(res, rp); print('VERDICT stage 1:', res['verdict'])


def vault():
    rp, vp, mk = os.path.join(OUT, 'result.json'), os.path.join(OUT, 'vault.json'), os.path.join(OUT, 'look_vault.txt')
    assert os.path.exists(rp) and json.load(open(rp))['gate_open'] is True, 'refused: the stage 1 gate is not open (prereg section 4)'
    if os.path.exists(vp):
        sys.exit('refused: the 2010-2016 look of row 361 was spent (' + vp + ')')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(L.log_look(dict(family=FAMILY, dataWindow=f'VAULT NQ {VLO}..{VHI}, 1-minute bars (never opened for the close); ES beside', kind='VAULT', tests=1,
                                                label='row 361 stage 2: the ONE look at 2010-2016 for the last ten minutes with the day on big-move days', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
                                                notes='user go 2026-12-07 ("Do 1 and 3", told the test needs a 2010-2016 look); 1 counted test on NQ; ES described'))) + '\n')
    print('look', open(mk).read().strip(), flush=True); res = {}
    for root in ('NQ', 'ES'):
        B = L.load(root, VLO, VHI, vault=True); T = day_table(B); res[root] = stats(T, root, VHALF, VERAS); T.to_parquet(os.path.join(OUT, f'vault_days_{root}.parquet')); show(f'{root} 2010-2016', res[root])
    r = res['NQ']; res['verdict'] = 'HELD ON 2010-2016' if (r['mean'] > 0 and r['p_one'] <= ALPHA) else 'NOT CONFIRMED ON 2010-2016'; res['look'] = open(mk).read().strip(); L.jd(res, vp); print('VERDICT stage 2:', res['verdict'])


def audit(n=200, vault_stage=False):
    """Another method on the raw file (float prices, pandas time strings): a sample of sessions rebuilt from scratch: reading, side, move; and the whole event set by a second ranking."""
    out = {}
    for root in ('NQ', 'ES'):
        T = pd.read_parquet(os.path.join(OUT, ('vault_' if vault_stage else '') + f'days_{root}.parquet')); lo, hi = (VLO, VHI) if vault_stage else (LO, HI); tk = L.TICK[root]
        raw = pd.read_parquet(os.path.join(V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(lo)), ('trade_date', '<=', pd.Timestamp(hi))]).sort_index()
        tdr = pd.to_datetime(raw.trade_date); assert tdr.min() >= pd.Timestamp(lo) and tdr.max() <= pd.Timestamp(hi) and tdr.max() <= pd.Timestamp(L.HI) and (vault_stage or tdr.min() >= pd.Timestamp(LO))
        raw['t'] = raw.index.tz_convert('America/New_York').strftime('%H:%M'); by = dict(tuple(raw.groupby('trade_date'))); dates = list(T.index); R = T[T.ranked]; S = R.sample(min(n, len(R)), random_state=11); bad = 0
        for td, r in S.iterrows():
            g, gp = by[td], by[dates[dates.index(td) - 1]]; p16 = gp[(gp.t >= '15:55') & (gp.t <= '15:59')].close.iloc[-1]; ps = g[(g.t >= '15:45') & (g.t <= '15:49')].close.iloc[-1]
            e, x = g[g.t == '15:50'].open.iloc[0], g[g.t == '15:59'].open.iloc[0]; rr = np.log(ps / p16); mv = np.sign(rr) * (x - e) / tk / r.adr
            bad += 0 if (abs(rr - r.r) < 1e-6 and np.sign(rr) == r.side and abs(mv - r.move) * r.adr < 0.02) else 1   # float prices against the run's integer ticks: storage noise is thousandths of a tick, a real disagreement a tick or more (the euro audit, 2026-12-07)
        v = T.r.abs(); fin = v[v.notna()]; rk = pd.Series([np.nan if i < L.MIN_REF else float((fin.iloc[max(0, i - L.REF):i] < fin.iloc[i]).mean()) for i in range(len(fin))], index=fin.index)
        mine = set(rk.index[(rk >= L.TOP) & (T.r.reindex(rk.index) != 0)]); out[root] = dict(sampled=int(len(S)), mismatch=int(bad), events_saved=int(T.event.sum()), events_rebuilt=len(mine), same_set=bool(mine == set(T.index[T.event])))
    L.jd(out, os.path.join(OUT, 'audit_vault.json' if vault_stage else 'audit.json')); print(json.dumps(out)); return out


def selftest():
    ok = []
    def chk(name, cond):
        ok.append(bool(cond)); print(('ok   ' if cond else 'FAIL ') + name)
    def day(date, bars, contract='X'):                     # bars: (HH:MM New York, open, high, low, close) in NQ points
        idx = pd.DatetimeIndex([pd.Timestamp(f'{date} {hm}', tz='America/New_York') for hm, *_ in bars]).tz_convert('UTC')
        return pd.DataFrame({'contract': contract, 'open': [b[1] for b in bars], 'high': [b[2] for b in bars], 'low': [b[3] for b in bars], 'close': [b[4] for b in bars], 'trade_date': pd.Timestamp(date)}, index=idx)
    def flat(a, b, px):
        return [(f'{m // 60:02d}:{m % 60:02d}', px, px, px, px) for m in range(a, b + 1)]
    k = np.arange(16000, 84000); chk('tick arithmetic: every quarter-point price maps to its own integer, a one-tick move is never lost (NQ and ES share the grid)', (L.to_ticks(k * 0.25, 0.25) == k).all())
    days = pd.bdate_range('2024-01-02', periods=24); frames = []
    for i, dte in enumerate(days):                         # 23 quiet sessions of range 100 points, then the test day
        px = 20000.0; b = flat(570, 949, px) + flat(950, 959, px); b[5] = ('09:35', px, px + 50, px - 50, px)
        if i == 23:                                        # the day: up 200 points by 15:49 (range 200), entry 15:50 open 20201, exit 15:59 open 20221, then a snap to 20100 inside the 15:59 bar
            b = flat(570, 600, 20000.0) + flat(601, 949, 20200.0) + [('15:50', 20201.0, 20205.0, 20200.0, 20204.0)] + flat(951, 958, 20210.0) + [('15:59', 20221.0, 20221.0, 20100.0, 20100.0)]
        frames.append(day(dte.strftime('%Y-%m-%d'), b))
    B = L.frame(pd.concat(frames), 'NQ'); T = day_table(B); t = T.iloc[-1]
    chk('hand-worked day: reading log(20200 / 20000) from the 15:49 close against yesterday\'s 15:59 close; side +1; ADR20 = 100 points = 400 ticks', abs(t.r - np.log(20200 / 20000)) < 1e-12 and t.adr == 400 and np.sign(t.r) == 1)
    mv = (t.x - t.e) / t.adr
    chk('hand-worked day: in at the 15:50 open 20201, out at the 15:59 OPEN 20221 = +20 points = +0.20 of a 100-point ADR20; the snap inside the 15:59 bar is not in the trade', abs(mv - 0.20) < 1e-12)
    G = rule(pd.DataFrame({'r': np.r_[np.linspace(0.001, 0.004, 45), 0.02, -0.0001], 'x': 110.0, 'e': 100.0, 'adr': 400.0}))
    chk('rule: 40 prior sessions needed; the biggest move in 60 is an event traded WITH its sign; a tiny down day is ranked, not an event, and its side is down', G['rank'][:40].isna().all() and bool(G.event[45]) and G.side[45] == 1 and abs(G.move[45] - 0.025) < 1e-12 and not bool(G.event[46]) and G.side[46] == -1 and abs(G.move[46] + 0.025) < 1e-12)
    f2 = [f.copy() for f in frames]; f2[23] = f2[23].assign(contract='Y'); T3 = day_table(L.frame(pd.concat(f2), 'NQ'))
    chk('a contract change since yesterday\'s close: no reading that day', np.isnan(T3.r.iloc[-1]) and not np.isnan(T.r.iloc[-1]))
    f3 = [f.copy() for f in frames]; f3[23] = f3[23][f3[23].index.tz_convert('America/New_York').strftime('%H:%M') != '15:59']; T4 = day_table(L.frame(pd.concat(f3), 'NQ'))
    chk('no 15:59 bar (a half day or a gap): no reading that day', np.isnan(T4.r.iloc[-1]))
    f4 = [f.copy() for f in frames]; z = f4[23].copy(); z.loc[z.index.tz_convert('America/New_York').strftime('%H:%M') == '15:50', 'close'] = 99999.0; z.loc[z.index.tz_convert('America/New_York').strftime('%H:%M') == '15:50', 'high'] = 99999.0
    f4[23] = z; T5 = day_table(L.frame(pd.concat(f4), 'NQ'))
    chk('no lookahead: changing the 15:50 bar\'s close leaves the reading as it was (the reading stops at the 15:49 bar)', abs(T5.r.iloc[-1] - T.r.iloc[-1]) < 1e-15)
    chk('cost: 1.5 points on a 910.4-point ADR20 = 0.165% of the range = 3 dollars on one MNQ; on a 60-point range the same points are 2.5%', abs(COST_NOW - 0.0016476) < 1e-6 and abs(era_cost('NQ', [240.0])[0] - 0.025) < 1e-12)
    r = dict(mean=0.001, p_one=0.05, excess=0.0005); chk('gate: after-cost mean above zero, p at or under 0.10 and above the other days; any one missing closes it', gate(r) and not gate({**r, 'p_one': 0.2}) and not gate({**r, 'excess': -0.1}) and not gate({**r, 'mean': -0.001}))
    try:
        L.load('NQ', VLO, VHI); refused = False
    except AssertionError:
        refused = True
    chk('the loader refuses 2010-2016 unless the vault is named, and refuses any window past 2025-05-16', refused and _refuses(lambda: L.load('NQ', '2016-09-09', '2025-06-30')) and _refuses(lambda: L.load('NQ', '2016-01-01', '2025-05-16')))
    print(f'{sum(ok)} of {len(ok)} passed'); sys.exit(0 if all(ok) else 1)


def _refuses(f):
    try:
        f(); return False
    except AssertionError:
        return True


def dryrun():
    """The whole stage 1 and stage 2 path on made-up random-walk bars: no market data, no look. The gate is forced open afterwards only to exercise the vault code."""
    import tempfile
    global OUT
    OUT = tempfile.mkdtemp(prefix='close_dry_', dir=os.environ.get('DRY_DIR')); L.load = lambda root, lo, hi, vault=False: L.synthetic(root, seed=5 + (root == 'ES') + 10 * vault, step=6.0); L.log_look = lambda lk: 0
    open(os.path.join(OUT, 'power.json'), 'w').write('{}'); run(); rp = os.path.join(OUT, 'result.json'); r = json.load(open(rp)); assert isinstance(r['gate_open'], bool) and 'NQ_other_clock_13:50' in r
    r['gate_open'] = True; L.jd(r, rp); vault(); v = json.load(open(os.path.join(OUT, 'vault.json'))); assert v['verdict'] in ('HELD ON 2010-2016', 'NOT CONFIRMED ON 2010-2016')
    print('DRY RUN OK (made-up bars; the numbers above mean nothing):', OUT)


if __name__ == '__main__':
    {'selftest': selftest, 'power': power, 'run': run, 'vault': vault, 'audit': audit, 'audit_vault': lambda: audit(vault_stage=True), 'dryrun': dryrun}[sys.argv[1]]()
