"""Row 457 amendment U: ENGAGE AT THE TUSSLE WHEN A MOVE IS COMING (U1, row 449's volume SPIKE at entry) and RE-ENGAGE AFTER A BASE HIT (U2, the previous
same-day trade won in the same direction). S's stage-1 trades (hold_learn.parquet), base hit = X_T1; X_T2 / X_TIME described.
Prereg docs/LEVEL_FIGHT_MODEL_PREREG_20261211.md amendment U.
Usage: scratch/.venv/bin/python -W ignore scripts/tape_state/level_fight_engage.py"""
import os, sys, json
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import level_fight as F, level_fight_models as M, level_fight_hold as H, tug_of_war as TW, volume_fight as VF
V = H.V


def two(D, ma, mb, col, reps=2000):
    """a - b group means with a 5-day moving-block bootstrap over days: (diff, lo, hi, p)."""
    g = D.assign(a=np.where(ma, D[col], 0.0), na=ma.astype(float), b=np.where(mb, D[col], 0.0), nb=mb.astype(float)).groupby('td')[['a', 'na', 'b', 'nb']].sum().sort_index()
    A, NA, B, NB = (g[c].to_numpy() for c in ('a', 'na', 'b', 'nb')); nd = len(g); rng = np.random.default_rng(7); bs = np.empty(reps)
    for k in range(reps):
        st = rng.integers(0, nd - 4, int(np.ceil(nd / 5))); ix = (st[:, None] + np.arange(5)).ravel()[:nd]
        bs[k] = A[ix].sum() / max(NA[ix].sum(), 1) - B[ix].sum() / max(NB[ix].sum(), 1)
    m = A.sum() / NA.sum() - B.sum() / NB.sum(); lo, hi = np.percentile(bs, [2.5, 97.5]); p = float(min(1.0, 2 * min((bs <= 0).mean(), (bs >= 0).mean())))
    return [round(float(m), 3), round(float(lo), 3), round(float(hi), 3), round(p, 4)]


def spike_flags(X):
    """vr / rr at the last closed minute before entry (slot t_res), relative to the same minute of the prior 20 sessions (row 449); hour quantiles from LEARN minutes."""
    days, dl = TW.load_days(); S = {d: VF.slots(days[d]) for d in dl}; pos = {d: i for i, d in enumerate(dl)}
    Vm = np.vstack([S[d]['vol15'] for d in dl]); Rm = np.vstack([S[d]['rng15'] for d in dl]); VR, RR = {}, {}
    for d in set(X.td):
        k = pos.get(d)
        if k is None or k < 20: continue
        VR[d] = S[d]['vol15'] / np.nanmedian(Vm[k - 20:k], axis=0); RR[d] = S[d]['rng15'] / np.nanmedian(Rm[k - 20:k], axis=0)
    hour = ((np.arange(VF.NS) * 60) // 3600 + 18) % 24
    allv = pd.DataFrame({'h': np.tile(hour, len(VR)), 'vr': np.concatenate(list(VR.values())), 'rr': np.concatenate(list(RR.values()))}).dropna()
    q = allv.groupby('h').agg(v80=('vr', lambda x: x.quantile(0.8)), r50=('rr', 'median'))
    sl = X.t_res.astype(int).to_numpy(); vr = np.array([VR[d][s] if d in VR else np.nan for d, s in zip(X.td, sl)]); rr = np.array([RR[d][s] if d in RR else np.nan for d, s in zip(X.td, sl)])
    hh = hour[sl]; v80 = q.v80.reindex(hh).to_numpy(); r50 = q.r50.reindex(hh).to_numpy()
    cl = np.array([days[d]['c'][np.searchsorted(days[d]['sec'], s * 60)] if d in days and np.searchsorted(days[d]['sec'], s * 60) < len(days[d]['sec']) else np.nan for d, s in zip(X.td, sl)])
    return vr, rr, (vr >= v80) & (rr > r50), cl


def prev_flags(X):
    """Most recent same-day trade whose X_T1 exit came before this entry: won (X_T1 > 0) same / opposite direction, or lost."""
    pw_same = np.zeros(len(X), bool); pw_opp = np.zeros(len(X), bool); pl_same = np.zeros(len(X), bool); has = np.zeros(len(X), bool); nth = np.zeros(len(X), int)
    for d, g in X.groupby('td'):
        g = g.sort_values('e_us'); ex = g.X_T1_us.to_numpy(); en = g.e_us.to_numpy(); wd = g.win_dir.to_numpy(); win = g.X_T1.to_numpy() > 0; idx = g.index.to_numpy()
        for j in range(len(g)):
            nth[idx[j]] = j + 1; done = np.flatnonzero(ex[:j] < en[j])
            if not len(done): continue
            p = done[np.argmax(ex[done])]; has[idx[j]] = True
            if win[p] and wd[p] == wd[j]: pw_same[idx[j]] = True
            elif win[p]: pw_opp[idx[j]] = True
            elif wd[p] == wd[j]: pl_same[idx[j]] = True
    return has, pw_same, pw_opp, pl_same, nth


def main():
    print('look', F.log_look('Row 457 amendment U: S trades split by volume SPIKE at entry (U1) and by the previous same-day trade winning the same way (U2); X_T1 primary, Holm 2',
                             'hold_learn (LEARN) + minute bars', 0), flush=True)
    X = pd.read_parquet(H.OUT1); E = pd.read_parquet(os.path.join(M.OUT, 'learn_episodes.parquet'), columns=['td', 't', 't_res'])
    E['eid'] = E.td + '#' + E.t.astype(int).astype(str); X = X.merge(E[['eid', 't_res']], on='eid', how='inner', validate='one_to_one').reset_index(drop=True)
    vr, rr, spk, cl = spike_flags(X); X['spike'] = spk; X['vr'] = vr
    gap = np.abs(cl - (X.entry - X.win_dir * F.TICK)); print('slot check: median |close at slot t_res - entry open| pts', round(float(np.nanmedian(gap)), 2), 'share < 0.1 ADR', round(float(np.nanmean(gap < 0.1 * X.adr)), 3), flush=True)
    has, pws, pwo, pls, nth = prev_flags(X); X['has_prev'] = has; X['pw_same'] = pws
    ok = X.vr.notna(); out = {'n': int(len(X)), 'n_spike': int(spk.sum()), 'n_has_prev': int(has.sum()), 'n_pw_same': int(pws.sum()), 'n_pw_opp': int(pwo.sum()), 'n_pl_same': int(pls.sum())}
    print(json.dumps(out), flush=True)
    for col in ('X_T1', 'X_T2', 'X_TIME'):
        out[f'U1_{col}'] = two(X[ok], X.spike[ok].to_numpy(), (~X.spike[ok]).to_numpy(), col); out[f'U1_{col}_spike_mean'] = round(float(X.loc[X.spike, col].mean()), 3)
        out[f'U2_{col}'] = two(X, pws, has & ~pws, col); out[f'U2_{col}_pw_same_mean'] = round(float(X.loc[pws, col].mean()), 3)
        out[f'U2_{col}_pw_opp_minus_rest'] = two(X, pwo, has & ~pwo, col, 500); out[f'U2_{col}_pl_same_minus_rest'] = two(X, pls, has & ~pls, col, 500)
        out[f'U12_{col}'] = two(X[ok], (X.spike & X.pw_same)[ok].to_numpy(), (~(X.spike & X.pw_same))[ok].to_numpy(), col, 500)
    D = X[X.spike].assign(_v=lambda d: d.X_T1); out['U1_spike_X_T1_vs_0'] = H.boot(D, '_v'); D = X[pws].assign(_v=lambda d: d.X_T1); out['U2_pw_same_X_T1_vs_0'] = H.boot(D, '_v')
    for s in ('RTH', 'GLX'):
        m = (X.sess == s).to_numpy(); out[f'{s}_U1_X_T1'] = two(X[ok & m], X.spike[ok & m].to_numpy(), (~X.spike[ok & m]).to_numpy(), 'X_T1', 500)
        out[f'{s}_U2_X_T1'] = two(X[m], pws[m], (has & ~pws)[m], 'X_T1', 500)
    m2 = nth == 2; out['second_trade_U2_X_T1'] = two(X[m2], pws[m2], (has & ~pws)[m2], 'X_T1', 500)
    out['holm'] = [round(float(x), 4) for x in V.holm([out['U1_X_T1'][3], out['U2_X_T1'][3]])]
    out['U1_pass'] = bool(out['U1_X_T1'][1] > 0 and out['holm'][0] < 0.05); out['U2_pass'] = bool(out['U2_X_T1'][1] > 0 and out['holm'][1] < 0.05)
    json.dump(out, open(os.path.join(M.OUT, 'engage_fit.json'), 'w'), indent=1)
    for k, v in out.items(): print(k, v, flush=True)


if __name__ == '__main__': main()
