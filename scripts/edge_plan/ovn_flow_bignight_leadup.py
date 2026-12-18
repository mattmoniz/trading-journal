"""Register row 642 (described): what the lead-up looked like before the overnight order-flow trade's biggest winning nights vs its biggest
losing nights vs ordinary nights. Every feature is known by the 00:00 ET entry. Uses row 638 nights.parquet + the 500V cache; sealed never loaded.
Usage: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/ovn_flow_bignight_leadup.py"""
import os, json
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, 'scratch', 'volbars500_10y'); OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'ovn_flow_side_10y')
COLS = ['idx', 's', 'e', 'o', 'h', 'l', 'c', 'v', 'bid', 'ask', 'n', 'done']
H = 3600

def share(w): a, b = w.ask.sum(), w.bid.sum(); return a / (a + b) if a + b else np.nan

def per_night(d):
    b = pd.read_csv(os.path.join(CACHE, f'{d}.bars.tsv'), sep='\t', header=None, names=COLS)
    pre = b[b.s < 6 * H]; e1 = b[b.s < 3 * H]; e2 = b[(b.s >= 3 * H) & (b.s < 6 * H)]; l30 = b[(b.s >= 5.5 * H) & (b.s < 6 * H)]
    rth = b[(b.s >= 15.5 * H) & (b.s < 22 * H)]
    return dict(open18=float(b.o.iloc[0]), p00=float(pre.c.iloc[-1]), p2330=float(l30.o.iloc[0]) if len(l30) else np.nan,
                sh_18_21=share(e1), sh_21_24=share(e2), sh_18_24=share(pre), sh_last30=share(l30), vol_18_24=float(pre.v.sum()),
                close16=float(rth.c.iloc[-1]) if len(rth) else np.nan, rth_rng=float(rth.h.max() - rth.l.min()) if len(rth) else np.nan,
                on_hi=float(pre.h.max()), on_lo=float(pre.l.min()))

def main():
    N = pd.read_parquet(os.path.join(OUT, 'nights.parquet')).sort_values('d').reset_index(drop=True)
    F = pd.DataFrame([per_night(str(d.date())) for d in N.d]); T = pd.concat([N, F], axis=1)
    T['usd'] = T.y * 872.1 * 2 - 2; s = T.side
    g = T.groupby('era')
    pc = g.close16.shift(1)                                                     # prior session's 16:00 close
    T['gap'] = (T.open18 - pc) / T.adr * s                                       # with the trade's side (+ = moved its way)
    T['on_move'] = (T.p00 - T.open18) / T.adr * s
    T['last30'] = (T.p00 - T.p2330) / T.adr * s
    T['on_rng'] = (T.on_hi - T.on_lo) / T.adr
    T['prev_day'] = (pc - g.close16.shift(2)) / T.adr * s
    T['prev_rng'] = g.rth_rng.shift(1) / T.adr
    T['ret5'] = (pc - g.close16.shift(6)) / T.adr * s
    T['ret20'] = (pc - g.close16.shift(21)) / T.adr * s
    T['off_high20'] = (pc - g.close16.transform(lambda x: x.shift(1).rolling(20).max())) / T.adr
    T['vol_rel'] = T.vol_18_24 / g.vol_18_24.transform(lambda x: x.shift(1).rolling(20, min_periods=15).median())
    T['agree_21_24'] = (np.sign(T.sh_21_24 - 0.5) == s).astype(float)
    T['agree_last30'] = (np.sign(T.sh_last30 - 0.5) == s).astype(float)
    T['imb'] = (T.share - 0.5).abs()
    T['vxn_chg5'] = T.VXN / g.VXN.shift(5) - 1
    T['adr_vs_60'] = T.adr / g.adr.transform(lambda x: x.rolling(60, min_periods=40).median())
    E1 = pd.read_csv(os.path.join(ROOT, 'scripts', 'stat_model', 'data', 'event_calendar_2016_2022.csv'))[['event_date', 'event_type']]
    E2 = pd.read_json('/tmp/claude-1000/s/878808773731/scratchpad/ev2023.json').rename(columns={'d': 'event_date', 't': 'event_type'})
    E = pd.concat([E1, E2]); E['event_date'] = pd.to_datetime(E.event_date); ev = set(E.event_date)
    T['event'] = T.d.isin(ev).astype(float); T['monday'] = (T.d.dt.dayofweek == 0).astype(float); T['short'] = (s == -1).astype(float)
    T = T.dropna(subset=['ret20', 'prev_rng']).copy()
    q = T.groupby(T.d.dt.year).usd.transform(lambda u: u.rank(pct=True))
    T['grp'] = np.where(q >= 0.9, 'WIN', np.where(q <= 0.1, 'LOSS', 'MID'))
    T.to_parquet(os.path.join(OUT, 'leadup.parquet'))
    feats = ['short', 'gap', 'on_move', 'last30', 'on_rng', 'prev_day', 'prev_rng', 'ret5', 'ret20', 'off_high20', 'vol_rel', 'imb', 'agree_21_24',
             'agree_last30', 'VXN', 'vxn_chg5', 'term', 'adr_vs_60', 'event', 'monday']
    h1 = T.d < '2021-01-01'
    rows = []
    for f in feats:
        m = T.groupby('grp')[f].mean()
        def wl(mask):
            x = T[mask]; return x[x.grp == 'WIN'][f].mean() - x[x.grp == 'LOSS'][f].mean()
        def bm(mask):
            x = T[mask]; return x[x.grp != 'MID'][f].mean() - x[x.grp == 'MID'][f].mean()
        sd = T[f].std()
        rows.append(dict(feature=f, WIN=m.WIN, LOSS=m.LOSS, MID=m.MID, win_minus_loss_sd=(m.WIN - m.LOSS) / sd,
                         wl_h1=wl(h1) / sd, wl_h2=wl(~h1) / sd, big_minus_mid_sd=(m[['WIN', 'LOSS']].mean() - m.MID) / sd, bm_h1=bm(h1) / sd, bm_h2=bm(~h1) / sd))
    R = pd.DataFrame(rows).round(3); R.to_csv(os.path.join(OUT, 'leadup_profile.csv'), index=False)
    print('groups', T.grp.value_counts().to_dict())
    pd.set_option('display.width', 250); print(R.to_string(index=False))

if __name__ == '__main__':
    main()
