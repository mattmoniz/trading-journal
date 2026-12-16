"""Row 593: the report-day trial book. Every row 592 cell that made money after cost on CHECK with both CHECK halves positive and CHECK t >= 1
(rule written 2026-12-15 ~19:20 ET after the row 592 result, on the user's "build something for everything that shows"). These are TRIAL candidates,
not passes (row 592 verdict NOT SHOWN): each is judged forward on its own paper log / Sim1 trial read.

For each cell, on the cell's frozen direction and exit (row 592 PICK) and the same days and prices as row 592 (functions reused, hr-022):
  - the plain trade as tested (no stop) and with the house stop 0.25 ADR20 from entry (filled at the stop, or at the bar's open if it gaps past, cv-030);
  - by year; the three context splits the user asks for on every test (VIX9D / VIX stress, VXN level, release-minute relative volume), described;
  - the bundle: dollars a year if every cell is traded on one micro.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_grid_book.py run   (needs RELEASE_GRID_BOOK_LOOK_ID)"""
import json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
for p in ('scripts/edge_plan',): sys.path.insert(0, os.path.join(ROOT, p))
import release_grid as RG  # noqa: E402
import zn_auction_concession as ZN  # noqa: E402  (iv_close, prior_flag: the house context-split readers)

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'release_grid_book'); os.makedirs(OUT, exist_ok=True)
STOP = 0.25


def selected(res):
    out = []
    for k, v in res['cells'].items():
        if v.get('none'): continue
        if v['usd_trade'] > 0 and v['halves_ok'] and v['check_t'] >= 1.0: out.append((k, v))
    return sorted(out, key=lambda kv: -kv[1]['check_t'])


def trades(root, rep, d, h, clk):
    """One row per kept report date with a valid trade: side, entry, exit (as row 592), stop result, dollars both ways."""
    df = RG.load_bars(root, ['open', 'high', 'low', 'close']); A = RG.adr20(df); B = RG.Bars(df); c = RG.CLOCK[rep]
    days = pd.DatetimeIndex(sorted(pd.Timestamp(x['date']) for x in clk['reports'][rep]['kept']))
    days = days[days >= RG.market_start(root)]
    px = RG.px_table(df, A, c, days); del df
    o5, o1, o2 = RG.offsets(c); oe = o1 if h == 'H1' else o2; ex = px.e1 if h == 'H1' else px.e2
    side = np.sign(px.p5 - px.p0) * (1.0 if d == 'WITH' else -1.0)
    sp, cost = RG.SPECS[root]['usd'], RG.SPECS[root]['cost']
    rows = []
    t0s = RG.ns(RG.to_utc(days, c))
    for i, day in enumerate(days):
        s, en, x, a = side.iloc[i], px.entry.iloc[i], ex.iloc[i], px.adr.iloc[i]
        if not (np.isfinite(s) and s != 0 and np.isfinite(en) and np.isfinite(x) and np.isfinite(a)): continue
        lo_i = np.searchsorted(B.st, t0s[i] + o5 * RG.MIN); hi_i = np.searchsorted(B.st, t0s[i] + oe * RG.MIN)   # bars from the entry bar to the last bar before the exit
        stop_px = en - s * STOP * a; out_px = x
        for j in range(lo_i, hi_i):
            adverse = (B.low[j] <= stop_px) if s > 0 else (B.high[j] >= stop_px)
            if adverse:
                gap = (B.open[j] <= stop_px) if s > 0 else (B.open[j] >= stop_px)
                out_px = B.open[j] if (gap and j > lo_i) else stop_px; break
        rows.append(dict(day=day, side=s, entry=en, exit=x, adr=a, usd=s * (x - en) * sp - cost, usd_stop=s * (out_px - en) * sp - cost, stopped=out_px != x))
    return pd.DataFrame(rows)


def summ(T, col):
    if len(T) == 0: return dict(n=0)
    x = T[col]; return dict(n=int(len(x)), mean=round(float(x.mean()), 2), median=round(float(x.median()), 2), win=round(float((x > 0).mean()), 2), total=round(float(x.sum()), 0))


def context(T, root, rep):
    vix, v9, vxn = ZN.iv_close('VIX'), ZN.iv_close('VIX9D'), ZN.iv_close('VXN')
    F = pd.DataFrame(index=T.index)
    F['stress_VIX9D_over_VIX'] = ZN.prior_flag((v9 / vix).dropna(), T.day); F['VXN_level'] = ZN.prior_flag(vxn, T.day)
    vt = pd.read_parquet(os.path.join(RG.OUT, f'vol_{root}.parquet')); vt = vt[vt.clock == RG.CLOCK[rep]].set_index('date').ratio
    r = vt.reindex(pd.DatetimeIndex(T.day)).to_numpy(); F['rel_volume_release_minute'] = np.where(np.isfinite(r), (r > np.nanmedian(r)).astype(float), np.nan)
    return {c: {lab: summ(T[(F[c] == v).to_numpy()], 'usd') for lab, v in (('high', 1.0), ('low', 0.0))} for c in F.columns}


def run():
    look = os.environ.get('RELEASE_GRID_BOOK_LOOK_ID') or sys.exit('refused: RELEASE_GRID_BOOK_LOOK_ID not set')
    res = json.load(open(os.path.join(RG.OUT, 'result.json'))); clk = json.load(open(os.path.join(RG.OUT, 'clock.json')))
    out, yearly = dict(look_id=look, rule='CHECK $ > 0 after cost, both CHECK halves > 0, CHECK t >= 1 (row 592 result.json)', cells={}), {}
    for k, v in selected(res):
        rep, root = k.split('/'); T = trades(root, rep, v['dir'], v['horizon'], clk)
        C = T[T.day > RG.PICK_END]; P = T[T.day <= RG.PICK_END]
        assert abs(C.usd.mean() - v['usd_trade']) < 0.01, f'{k}: rebuild {C.usd.mean():.2f} != row 592 {v["usd_trade"]:.2f}'
        out['cells'][k] = dict(dir=v['dir'], horizon=v['horizon'], check_t=v['check_t'], contract=RG.SPECS[root]['c'], cost=RG.SPECS[root]['cost'],
                               check_plain=summ(C, 'usd'), check_stop=summ(C, 'usd_stop'), stopped_share_check=round(float(C.stopped.mean()), 2),
                               pick_plain=summ(P, 'usd'), all_plain=summ(T, 'usd'),
                               by_year={int(y): summ(g, 'usd') for y, g in T.groupby(T.day.dt.year)}, context_check=context(C.reset_index(drop=True), root, rep))
        for y, g in T.groupby(T.day.dt.year): yearly.setdefault(int(y), {})[k] = round(float(g.usd.sum()), 0)
        print(f'{k:11s} {v["dir"]:7s} {v["horizon"]}  CHECK plain {out["cells"][k]["check_plain"]}  stop {out["cells"][k]["check_stop"]}  PICK {out["cells"][k]["pick_plain"]}')
    out['bundle_by_year'] = {y: dict(cells=d, total=round(sum(d.values()), 0)) for y, d in sorted(yearly.items())}
    json.dump(RG.clean(out), open(os.path.join(OUT, 'result.json'), 'w'), indent=1)
    print('\nbundle, dollars a year, every cell on one micro (ZN full size):'); [print(y, v['total'], v['cells']) for y, v in out['bundle_by_year'].items()]
    print('\ncontext (CHECK, mean $ a trade high / low):')
    for k, c in out['cells'].items():
        print(k, {s: (c['context_check'][s]['high'].get('mean'), c['context_check'][s]['high'].get('n'), c['context_check'][s]['low'].get('mean'), c['context_check'][s]['low'].get('n')) for s in c['context_check']})


if __name__ == '__main__':
    {'run': run}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
