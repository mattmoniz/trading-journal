"""Row 327 audit AFTER the run (described, post hoc, no verdict): (1) the signals of 150 break trades recounted from the raw bars by plain pandas, (2) the day
accounting of Test 1 recounted by a plain loop, (3) what TAKEN is made of (exits, risk, dollars per dollar risked, forecast fifths, cells, sides, years)."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import stacked_score as SS  # noqa: E402

V, Q, OUT, ADR_NOW = SS.V, SS.Q, SS.OUT, SS.ADR_NOW


def plain_signals(day, prev, ns_break, adr):
    """13 signals of one trade from that session's bars (and the prior session's), bars up to and including the break bar. Plain pandas, no shared code."""
    use = day[day.ns <= ns_break]; night = day[(day.clock > 1080) | (day.clock <= 570)]; cash = use[(use.clock > 570) & (use.clock <= 960)]; px = float(use.close.iloc[-1]); o930 = float(cash.open.iloc[0])
    back = use[use.ns <= ns_break - 30 * 60 * 10 ** 9]; mv = cash.close.diff().abs(); mv.iloc[0] = abs(cash.close.iloc[0] - cash.open.iloc[0])
    onh, onl = float(night.high.max()), float(night.low.min()); pc = prev[(prev.clock > 570) & (prev.clock <= 960)]; pdh, pdl, pdc = float(pc.high.max()), float(pc.low.min()), float(pc.close.iloc[-1])
    dh, dl = float(cash.high.max()), float(cash.low.min()); a, b = float(np.nansum(cash.askv)), float(np.nansum(cash.bidv)); vw = float(((cash.high + cash.low + cash.close) / 3 * cash.volume).sum() / cash.volume.sum())
    pos = lambda hi, lo: float(np.clip((px - (hi + lo) / 2) / (hi - lo), -2, 2)); out = lambda hi, lo: 1.0 if px > hi else (-1.0 if px < lo else 0.0)   # noqa: E731
    return dict(night=(float(night.close.iloc[-1]) - float(night.open.iloc[0])) / adr, cash=(px - o930) / adr, last30=(px - float(back.close.iloc[-1])) / adr, flow_cash=(a - b) / (a + b),
                eff_cash=(px - o930) / float(mv.sum()) if mv.sum() > 0 else np.nan, p_on=pos(onh, onl), out_on=out(onh, onl), p_pd=pos(pdh, pdl), out_pd=out(pdh, pdl), p_vwap=(px - vw) / adr,
                p_day=(px - (dh + dl) / 2) / (dh - dl) if dh > dl else np.nan, p_pdc=(px - pdc) / adr, prev_cash=(pdc - float(pc.open.iloc[0])) / adr)


def main():
    lk = SS.look('audit', 0, 'Row 327 audit after the run: signals recounted from raw bars, day accounting recounted, what TAKEN is made of (described, post hoc)', {'post_hoc': True})
    B = V.frame('NQ', 'calib'); by = {k: g for k, g in B.groupby('trade_date', sort=True)}; order = sorted(by); N, E = SS.tables(); Tr0 = pd.read_parquet(SS.TRADES); Tr, X2, y2 = SS.t2_table(N, Tr0)
    rng = np.random.default_rng(327_200); pick = rng.choice(len(Tr), 150, replace=False); bad, n_cmp = [], 0
    for n in pick:
        r = Tr.iloc[n]; td = pd.Timestamp(r.trade_date); k = order.index(td); pl = plain_signals(by[td], by[order[k - 1]], int(r.ns), float(r.adr))
        for c, v in pl.items():
            got = X2[n, SS.FEATS.index(c)] * float(r.side); n_cmp += 1                                                             # the table holds the signal turned to the trade's side
            if not (np.isclose(got, v, rtol=1e-9, atol=1e-9) or (np.isnan(got) and np.isnan(v))):
                bad.append((str(td.date()), c, float(got), float(v)))
    print(f'signals recounted: {n_cmp - len(bad)} of {n_cmp} equal on 150 trades', bad[:8])
    F = pd.read_parquet(os.path.join(OUT, 'forecasts_NQ.parquet')); P = F[[f'p{k}' for k in range(5)]].to_numpy(); R = F[[f'r{k}' for k in range(5)]].to_numpy(); eq = 0
    for i in range(len(F)):
        g, c, last = 0.0, 0.0, 0.0
        for k in range(5):
            g += P[i, k] * R[i, k]; c += abs(P[i, k] - last); last = P[i, k]
        eq += bool(np.isclose(g - 0.5 * (c + abs(last)) / ADR_NOW, F.net.iloc[i]))
    Rq = 0; pk = rng.choice(len(F), 200, replace=False)
    for i in pk:
        d = by[pd.Timestamp(F.trade_date.iloc[i])]; a = d[d.clock == 576].open; b = d[d.clock == 601].open                         # the 09:35 and 10:00 bars (clock = close minute)
        if len(a) and len(b):
            j = N['days'].get_indexer([pd.Timestamp(F.trade_date.iloc[i])])[0]; Rq += bool(np.isclose((float(b.iloc[0]) - float(a.iloc[0])) / N['adr'][j], R[i, 0]))
        else:
            Rq += 1
    print(f'day accounting recounted: {eq} of {len(F)} equal; first segment move recounted from raw bars: {Rq} of 200 equal')
    K = pd.read_parquet(os.path.join(OUT, 'picker_NQ.parquet')); assert np.allclose(K.net.to_numpy(), y2) and (K.ns.to_numpy() == Tr.ns.to_numpy()).all()
    Z = Tr.assign(net=y2, f=K.f.to_numpy(), taken=K.taken.to_numpy(), oos=K.oos.to_numpy()); Z = Z[Z.oos].copy(); Z['usd'] = 2 * ADR_NOW * Z.net; Z['risk_adr'] = Z.risk / Z.adr; Z['R'] = (Z.gross - Q.COST * Z.adr / ADR_NOW) / Z.risk
    Z['yr'] = pd.to_datetime(Z.trade_date).dt.year; res = dict(look=lk, signals_equal=[n_cmp - len(bad), n_cmp], accounting_equal=[int(eq), len(F)], first_move_equal=[int(Rq), 200])

    def block(G):
        return dict(n=int(len(G)), usd=round(float(G.usd.mean()), 2), target=round(float((G.code == 1).mean()), 3), stop=round(float((G.code == -1).mean()), 3), time=round(float((G.code == 0).mean()), 3),
                    risk_usd=round(float(2 * ADR_NOW * G.risk_adr.mean()), 1), usd_per_risk_usd=round(float(G.usd.sum() / (2 * ADR_NOW * G.risk_adr.sum())), 4), mean_R=round(float(G.R.mean()), 4),
                    dist_adr=round(float((G.dist / G.adr).mean()), 3), ib_share=round(float((G.cell == 'IB_BO').mean()), 3), long_share=round(float((G.side == 1).mean()), 3), minute=round(float(G.m.mean()), 0))
    res['taken'], res['skipped'] = block(Z[Z.taken]), block(Z[~Z.taken]); Z['fifth'] = pd.qcut(Z.f.rank(method='first'), 5, labels=False); res['fifths_low_to_high'] = [block(Z[Z.fifth == q]) for q in range(5)]
    for nm, col in (('cell', 'cell'), ('side', 'side'), ('year', 'yr')):
        res['gap_by_' + nm] = {str(k): dict(n=int(len(G)), taken_usd=round(float(G[G.taken].usd.mean()), 2), skipped_usd=round(float(G[~G.taken].usd.mean()), 2), taken_share=round(float(G.taken.mean()), 3)) for k, G in Z.groupby(col)}
    rr = Z.R.to_numpy(); d = pd.to_datetime(Z.trade_date.to_numpy()); t = Z.taken.to_numpy(); g = SS.OBQ.diff_test(rr, t, ~t, d); res['gap_in_R'] = dict(diff=g['diff'], ci90=g['ci90'], p_two=g['p_two'])
    eq_risk = (Z.net / Z.risk_adr * Z.risk_adr.mean()).to_numpy(); g = SS.OBQ.diff_test(eq_risk, t, ~t, d); res['gap_equal_risk_usd'] = dict(diff=2 * ADR_NOW * g['diff'], ci90=[2 * ADR_NOW * v for v in g['ci90']], p_two=g['p_two'])
    for c in ('p_pd', 'p_pdc', 'night', 'flow_cash', 'cash', 'out_on', 'out_ib', 'dist'):
        j = (SS.FEATS + SS.EXTRA).index(c); x = X2[K.oos.to_numpy(), j]; res.setdefault('signal_means_taken_skipped', {})[c] = [round(float(np.nanmean(x[t])), 3), round(float(np.nanmean(x[~t])), 3)]
    open(os.path.join(OUT, 'audit.json'), 'w').write(SS.jd(res)); print(json.dumps(res, indent=1, default=float))


def race():
    """Post hoc, no verdict: the evaluation race (+3,000 before a 2,000 loss limit trailing the best end-of-day balance; opening_half_hour_prop's race, unchanged)
    on the forecast years, for the whole break book against TAKEN only, on the same calendar (a day with no TAKEN trade = 0), at ADR20 910.4."""
    import opening_half_hour_prop as PR
    lk = SS.look('race', 0, 'Row 327 (no verdict, post hoc): the evaluation race on the forecast years, the break book against TAKEN only, 1 to 3 MNQ', {'post_hoc': True})
    K = pd.read_parquet(os.path.join(OUT, 'picker_NQ.parquet')); T0 = pd.read_parquet(SS.TRADES); T0 = T0[np.isfinite(T0.gross)].sort_values(['trade_date', 'ns']).reset_index(drop=True)
    assert (T0.ns.to_numpy() == K.ns.to_numpy()).all() and (T0.cell.to_numpy() == K.cell.to_numpy()).all()
    Z = T0.assign(taken=K.taken.to_numpy(), oos=K.oos.to_numpy()); Z = Z[Z.oos].copy(); Z['usd'] = 2.0 * (Z.gross / Z.adr * ADR_NOW - Q.COST); Z['risk_usd'] = 2.0 * Z.risk / Z.adr * ADR_NOW
    days = pd.DatetimeIndex(sorted(Z.trade_date.unique())); res = dict(look=lk)
    for span, d0 in (('2017-09..2025-05', days[0]), ('2023-25', pd.Timestamp('2023-01-01'))):
        for name, G in (('book', Z), ('taken', Z[Z.taken])):
            D = G.groupby('trade_date').agg(pnl=('usd', 'sum'), risk=('risk_usd', 'sum'), n=('usd', 'size')).reindex(days).fillna(0.0); D = D[D.index >= d0]
            for k in (1, 2, 3):
                pnl = D.pnl.to_numpy(float) * k; stop = float(D.risk[D.n > 0].median() * k); rng = np.random.default_rng(327_300); a, b = PR.bootstrap(pnl, stop, False, rng), PR.bootstrap(pnl, stop, True, rng)
                res[f'{span}|{name}|{k}'] = dict(days=int(len(D)), trade_days=int((D.n > 0).sum()), usd_day=float(pnl.mean()), sd_day=float(pnl.std()), pass_plain=a['passed'], pass_strict=b['passed'], days_to_pass=a['median_trades_to_pass'], stop=stop)
                print(f"{span} {name:5s} {k} MNQ: $ a day {pnl.mean():+7.2f}  spread {pnl.std():6.0f}  pass {100 * a['passed']:.1f}% (strict {100 * b['passed']:.1f}%)  typical days to pass {a['median_trades_to_pass']:.0f}  median daily stop ${stop:.0f}", flush=True)
    open(os.path.join(OUT, 'race.json'), 'w').write(SS.jd(res))


if __name__ == '__main__':
    {'race': race}.get(sys.argv[1] if len(sys.argv) > 1 else '', main)()
