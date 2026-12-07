"""Row 364 follow-up, DESCRIBED, not a counted test (2026-12-07). Prompted by the user's reading of the picture examples ("those images of charts look pretty
good trades"): in both pictures the market went the trade's way by far more than the trade caught, in one of them only AFTER the stop was hit.

Question: on the SAME trades as look 1021 (saved `trades.parquet`; no new events, same window), was the DIRECTION right and the stop too tight?
  1. the same entry with NO stop and NO target, out at the 15:59 open: the average, winners, a winner / a loser, halves, eras, without the best ten;
  2. of the trades the registered rule stopped out: how many finished the day on the right side of the entry, and how many reached the old target later;
  3. how far price went against the entry before the close, in multiples of the registered risk (what a stop would have had to survive).
Controls in the same pass (hr-041): the fresh arm (an edge nothing had tested) and each side on its own (NQ drifts up, so longs held to the close carry drift).
A look is logged first (hr-023). Nothing after 2025-05-16 is read: every walk stays inside its own trade day and the trade table ends at HI."""
import os, sys, json
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tpo_value_edge as TV
FB, GS, L = TV.FB, TV.GS, TV.L
FAR = -10 ** 9
usd = lambda v: round(float(v) * FB.ADR_NOW * 2, 2)


def walk(Z, Tr):
    fr, et, td = FB.frames(Z), Z.et.to_numpy(), Z.trade_date.to_numpy(); rows = []
    for r in Tr.itertuples():
        O, H, Lo, C = fr[r.f]; tg = r.entry + int(FB.RR * r.risk)
        px, why, q = GS._exit(O, H, Lo, C, et, td, r.ie, FAR, None)
        assert why == 'time' and td[q] == td[r.ie]
        day = np.flatnonzero(td == td[r.ie]); day = day[day >= r.ie]; late = day[et[day] >= GS.EXIT_ET]   # second method for the no-stop exit: a direct lookup (a trade date starts the evening before)
        px2 = int(O[late[0]]) if len(late) else int(C[day[-1]]); assert px2 == px, (r.trade_date, px, px2)
        p0, w0, qs = GS._exit(O, H, Lo, C, et, td, r.ie, r.stop, tg)
        assert w0 == r.pnl_why and p0 - r.entry == r.pnl, (r.trade_date, w0, r.pnl_why)                # the saved result is reproduced exactly
        after = H[qs + 1:q + 1] if w0 == 'stop' else np.array([])
        rows.append(dict(ns_gross=(px - r.entry) / r.adr, ns_R=(px - r.entry) / r.risk, mae_R=(r.entry - Lo[r.ie:q + 1].min()) / r.risk,
                         mfe_R=(H[r.ie:q + 1].max() - r.entry) / r.risk, stop_then_target=bool(len(after) and after.max() >= tg), stop_then_right=bool(w0 == 'stop' and px > r.entry)))
    return pd.concat([Tr.reset_index(drop=True), pd.DataFrame(rows)], axis=1)


def desc(X):
    x = X.ns_gross.to_numpy(); net = x - FB.COST_NOW; r = L.summary(x, np.full(len(X), FB.COST_NOW), X.trade_date.to_numpy(), TV.HALF, (), X.adr.to_numpy(), None)
    d = pd.to_datetime(X.trade_date).dt.strftime('%Y-%m-%d').to_numpy(); S = X[X.pnl_why == 'stop']
    return dict(n=len(X), net_adr=round(float(r['mean']), 4), usd=usd(r['mean']), p_one=round(float(r['p_one']), 3), halves=[None if h is None else round(float(h), 4) for h in r['halves']],
                winners=round(float(np.mean(net > 0)), 3), win_usd=usd(net[net > 0].mean()), loss_usd=usd(net[net <= 0].mean()), median_usd=usd(np.median(net)),
                without_best10_usd=usd(np.sort(net)[:-10].mean()) if len(net) > 30 else None,
                eras={e[0]: (usd(net[(d >= e[1]) & (d <= e[2])].mean()), int(((d >= e[1]) & (d <= e[2])).sum())) for e in FB.ERAS},
                registered_usd=usd((X.gross - FB.COST_NOW).mean()), stopped=len(S), stopped_then_right=round(float(S.stop_then_right.mean()), 3) if len(S) else None,
                stopped_then_target=round(float(S.stop_then_target.mean()), 3) if len(S) else None,
                mae_R=[round(float(v), 2) for v in np.quantile(X.mae_R, [0.25, 0.5, 0.75, 0.9])], mfe_R_median=round(float(np.median(X.mfe_R)), 2),
                risk_adr_median=round(float(X.risk_adr.median()), 4))


def main():
    Z = GS.cash(*TV.load_all()); Tr = pd.read_parquet(os.path.join(TV.OUT, 'trades.parquet'))
    assert Tr.trade_date.max() <= pd.Timestamp(TV.HI) and Tr.trade_date.min() >= pd.Timestamp(TV.LO)
    lk = os.path.join(TV.OUT, 'look_nostop.txt')
    look = int(open(lk).read()) if os.path.exists(lk) else L.log_look(dict(family='tpo_value_edge_20261207', dataWindow=f'{TV.LO}..{TV.HI}', kind='EXPLORE', tests=1,
                           label="row 364 follow-up, described: the same trades with no stop and no target, held to the 15:59 open (prompted by the user's reading of the pictures)",
                           script='scripts/edge_plan/tpo_value_edge_nostop.py', prereg='docs/TPO_VALUE_EDGE_PREREG_20261207.md', claimSlug='tpo_value_edge_20261207', ref='register row 364 follow-up: no stop, held to the close',
                           notes='described after look 1021 from its saved trades; no new events; not a counted Holm test'))
    if look is None:
        sys.exit('look not logged (the ledger keeps one row per ref), nothing read')
    open(lk, 'w').write(str(look)); print('look', look); X = walk(Z, Tr); X.to_parquet(os.path.join(TV.OUT, 'trades_nostop.parquet')); out = dict(look=str(look))
    for v in TV.VIEWS:
        for name, m in (('contested', X.arm == 'contested'), ('fresh', X.arm == 'fresh'), ('yesterday', X.arm == 'yesterday')):
            out[f'{v}_{name}'] = desc(X[(X.view == v) & m])
        A, B = X[(X.view == v) & (X.arm == 'contested')], X[(X.view == v) & (X.arm == 'fresh')]
        d = L.diff_boot(A.ns_gross.to_numpy(), A.trade_date.to_numpy(), B.ns_gross.to_numpy(), B.trade_date.to_numpy())
        out[f'{v}_contested_minus_fresh'] = dict(diff_usd=usd(d[2]), p=round(float(d[0]), 3), ci90_usd=[usd(c) for c in d[1]])
    for name, f in (('floor_long', 1), ('ceiling_short', -1)):
        for a in ('contested', 'fresh'):
            out[f'5_{a}_{name}'] = desc(X[(X.view == TV.MAIN) & (X.arm == a) & (X.f == f)])
    json.dump(out, open(os.path.join(TV.OUT, 'nostop.json'), 'w'), indent=1, default=str)
    for k, v in out.items():
        print(k, json.dumps(v, default=str))


if __name__ == '__main__':
    main()
