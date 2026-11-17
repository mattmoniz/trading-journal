"""The ONE implementation of the Head 1 live learning policy v1 (docs/MSM_HEAD1_LEARNING_POLICY_V1_20261117.md): monthly refit + drift-triggered extra refit + carried bias correction.
It walks the sessions in order, prequentially (everything for day d uses only rows with date < d), and returns per day: the live model's fit cutoff, whether a drift refit fired, and the bias correction c_d.
Research (forward reads, step 3) and the live sidecar both call this, so they cannot disagree. Parity target: Hydrogen Medium's independent scripts (scratch/hydrogen_msm/refit_forward_r1.py,
bias_correction.py) on the forward R1 period: one drift trigger on 2026-08-17, corrected-track gain vs the frozen FLEX-BASE yardstick +0.0855, mean residual -0.0284.
Usage: scripts/msm/guard.sh 1200 scratch/.venv/bin/python scripts/msm/learning_policy.py --from 2026-06-15 --to 2026-11-16"""
import os, sys, json, pickle, argparse, hashlib
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import store, cv, eval_step2 as E2, eval_head1 as E1
ROOT = store.ROOT; OUT = os.path.join(ROOT, 'scratch', 'msm', 'policy')
WIN, PCT, COOLDOWN, PRE_MONTHLY_BUFFER = 10, 97.5, 10, 5          # drift trigger (frozen)
HALF_LIFE, K_SHRINK = 20, 10                                       # bias correction C3_C2_H20_cry (frozen)
SEED_FROM = '2023-09'                                              # the explore monthly walk-forward that seeds the out-of-sample history
DRIFT_FROM = '2025-05-17'                                          # drift triggers act from the sealed year on (the explore seed is pure monthly, as in Hydrogen's design)


def load_rows(tag='_fwd', to='2026-11-16', kind='CUSUM'):
    """Rows of one population (CUSUM or RANDOM) with inputs and (where available) y60 labels: explore + sealed + forward."""
    f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', f'head1_rth{tag}.parquet')); f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', f'step2_rth{tag}.parquet'))
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet')); mn = mn[mn.date <= to]
    bad, unsafe, roll, thin = E1.exclusions(mn)
    labs = [pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', p)) for p in ('step2/labels.parquet', 'sealed/labels.parquet', 'forward/labels_r1.parquet', 'forward/labels_live.parquet') if os.path.exists(os.path.join(ROOT, 'scratch', 'msm', p))]
    lab = pd.concat([l[['date', 'dec_sec', 'kind', 'y60']] for l in labs], ignore_index=True).drop_duplicates(['date', 'dec_sec', 'kind'])
    df = f1.merge(f2, on=['date', 'dec_sec'], how='inner'); df = df[(df.kind == kind) & (df.date <= to) & ~df.date.isin(bad | unsafe | roll | thin)]
    df = df.merge(lab, on=['date', 'dec_sec', 'kind'], how='left').sort_values(['date', 'dec_sec']).reset_index(drop=True)
    df['w'] = cv.uniqueness(df, 60)
    return df


_TD = None


def sessions_to_next_month_start(d):
    """Number of NYSE sessions from d (exclusive) to the first session of the next month (inclusive)."""
    global _TD
    if _TD is None: _TD = store.trading_days('2023-01-01', '2028-12-31')
    i = _TD.index(d) if d in _TD else next(k for k, x in enumerate(_TD) if x > d) - 1
    j = next(k for k, x in enumerate(_TD) if k > i and x[:7] != d[:7]); return j - i


def first_trading_days(dates):
    s = pd.Series(sorted(set(dates))); return set(s.groupby(s.str[:7]).min())


class Policy:
    def __init__(self, rows, cache_dir=None, tag=''):
        self.rows = rows; self.dates = sorted(rows.date.unique()); self.models = {}; self.cache_dir = cache_dir; self.tag = tag

    def model(self, cutoff):
        """CAND and FLEX-BASE fitted on labelled rows with date < cutoff (cached; deterministic)."""
        if cutoff not in self.models:
            f = os.path.join(self.cache_dir, f'{self.tag}{cutoff}.pkl') if self.cache_dir else None
            T = self.rows[(self.rows.date < cutoff) & self.rows.y60.notna()].reset_index(drop=True)
            digest = hashlib.sha256(pd.util.hash_pandas_object(T[['date', 'dec_sec', 'y60', 'w'] + E2.CAND], index=False).values.tobytes()
                                    + open(cv.__file__, 'rb').read()).hexdigest()       # the cache is valid only for the SAME training frame and the same cv.py (a repaired old day refits)
            hit = None
            if f and os.path.exists(f):
                try:
                    obj = pickle.load(open(f, 'rb')); hit = obj['models'] if isinstance(obj, dict) and obj.get('digest') == digest else None
                except Exception: hit = None
            if hit is None:
                hit = (cv.FittedModel(T, E2.BASE, E2.CAND, 'y60', 'w', 'reg'), cv.FittedModel(T, E2.BASE, E2.BASE, 'y60', 'w', 'reg'))
                if f: os.makedirs(self.cache_dir, exist_ok=True); store.atomic_write(f, lambda t: pickle.dump(dict(digest=digest, models=hit), open(t, 'wb')))
            self.models[cutoff] = hit
        return self.models[cutoff]

    def walk(self, start, end, extra=()):
        """Walks every session from SEED_FROM to end. Before `start` it only builds the out-of-sample history (seed); from `start` on it also records the policy's live outputs."""
        ftd = first_trading_days(list(self.dates) + list(extra)); cutoff = None; last_refit_i = -10 ** 9; ld_hist, cal_hist = [], []; daily_w, daily_ld, daily_res = [], [], []
        ew_num = ew_den = 0.0; n_seen = 0; alpha = 1 - 0.5 ** (1 / HALF_LIFE); out = []
        walk_dates = [d for d in self.dates if d[:7] >= SEED_FROM and d <= end] + list(extra)      # extra = future session(s) with no rows yet (tomorrow's live state)
        for i, d in enumerate(walk_dates):
            drift = False
            if d in ftd or cutoff is None:
                cutoff = d; last_refit_i = i
            elif d >= DRIFT_FROM:
                if len(daily_w) >= WIN and i - last_refit_i >= COOLDOWN:
                    if sessions_to_next_month_start(d) > PRE_MONTHLY_BUFFER:      # exchange calendar (NYSE sessions), identical in research and live (Hydrogen nightly review)
                        w10 = np.array(daily_w[-WIN:]); cur_ld = float(np.sum(np.array(daily_ld[-WIN:]) * w10) / w10.sum()); cur_cal = float(abs(np.sum(np.array(daily_res[-WIN:]) * w10) / w10.sum()))
                        if (len(ld_hist) > 0 and cur_ld > np.percentile(ld_hist, PCT)) or (len(cal_hist) > 0 and cur_cal > np.percentile(cal_hist, PCT)):
                            cutoff = d; last_refit_i = i; drift = True
            cand, flex = self.model(cutoff); g = self.rows[self.rows.date == d]
            pc, pf = (cand.predict(g), flex.predict(g)) if len(g) else (np.array([]), np.array([]))
            c_d = (n_seen / (n_seen + K_SHRINK)) * (ew_num / ew_den) if ew_den > 0 else 0.0
            if d >= start or d in extra: out.append(dict(date=d, cutoff=cutoff, drift=drift, c_d=c_d))
            lab = g.y60.notna().values if len(g) else np.array([], dtype=bool)
            if lab.any():                                              # update the out-of-sample history AFTER scoring day d
                y, w = g.y60.values[lab], g.w.values[lab]; wsum = w.sum()
                if len(daily_w) >= WIN:
                    w10 = np.array(daily_w[-WIN:]); ld_hist.append(float(np.sum(np.array(daily_ld[-WIN:]) * w10) / w10.sum())); cal_hist.append(float(abs(np.sum(np.array(daily_res[-WIN:]) * w10) / w10.sum())))
                daily_w.append(wsum); daily_ld.append(float(np.sum(((pc[lab] - y) ** 2 - (pf[lab] - y) ** 2) * w) / wsum)); daily_res.append(float(np.sum((y - pc[lab]) * w) / wsum))
                r_bar = daily_res[-1]; ew_num = (1 - alpha) * ew_num + alpha * r_bar; ew_den = (1 - alpha) * ew_den + alpha; n_seen += 1
        return pd.DataFrame(out)

    def predict(self, live, rows):
        """Live predictions for arbitrary rows (date, inputs): the day's live model + c_d."""
        m = live.set_index('date'); out = np.full(len(rows), np.nan)
        for d, g in rows.groupby('date'):
            if d not in m.index: continue
            cand, _ = self.model(m.loc[d, 'cutoff']); out[rows.index.get_indexer(g.index)] = cand.predict(g) + m.loc[d, 'c_d']
        return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--from', dest='a', default='2026-06-15'); ap.add_argument('--to', dest='b', default='2026-11-16'); A = ap.parse_args()
    os.makedirs(OUT, exist_ok=True); rows = load_rows(to=A.b); P = Policy(rows); live = P.walk(A.a, A.b)
    print('drift refits:', live[live.drift].date.tolist(), '| monthly cutoffs:', sorted(set(live.cutoff)))
    # parity with Hydrogen's independent scripts on the same period (CUSUM y60, gain vs the FROZEN DEPLOY FLEX-BASE yardstick, mean residual)
    fz = pickle.load(open(os.path.join(ROOT, 'scratch', 'msm', 'forward', 'models', 'CUSUM_y60_flex.pkl'), 'rb'))
    R = rows[(rows.date >= A.a) & rows.y60.notna()].reset_index(drop=True); pl = P.predict(live, R); pf = fz.predict(R)
    y, w = R.y60.values, R.w.values
    g = 1 - np.sum((pl - y) ** 2 * w) / np.sum((pf - y) ** 2 * w); print(f'corrected live track vs frozen FLEX-BASE: gain {g:+.4f}, mean residual {np.sum((y - pl) * w) / w.sum():+.4f} (Hydrogen: +0.0855, -0.0284)')
    live.to_parquet(os.path.join(OUT, f'live_track_{A.a}_{A.b}.parquet')); pickle.dump({k: v for k, v in P.models.items()}, open(os.path.join(OUT, f'models_{A.a}_{A.b}.pkl'), 'wb'))
