"""Row 599: do the Sim1 roster seats (trend, strong open, close rule, opening-range break, gap reversal) behave differently on report days?
Prereg docs/SEATS_REPORT_DAYS_PREREG_20261215.md. Seat results = the row 579 book (one_position_rule_book: build / cands_of / walk 'one' / seat_sums), unchanged (hr-022).
Report dates = release_grid.build_calendar() (dates only). For each seat x report (CPI, NFP, FOMC, PPI, RETAIL, ANY of them): $ a session on report days that the seat traded
vs ordinary same-weekday days it traded, Welch t; null = 1,000 draws of the same number of dates a year from the ordinary pool (max |t| over all cells).
Run: RELEASE_SEATS_LOOK_ID=<id> scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/seats_on_report_days.py"""
import json, os, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan'))
import one_position_rule_book as OP  # noqa: E402
import release_grid as RG  # noqa: E402

SEATS = ('nb', 'so', 'vcc', 'oob', 'gap'); NAME = dict(nb='trend', so='strong open', vcc='close rule', oob='opening-range break', gap='gap reversal')
REPS = ('CPI', 'NFP', 'FOMC', 'PPI', 'RETAIL'); K = 1000


def welch(a, b):
    if len(a) < 3 or len(b) < 3: return np.nan
    return (a.mean() - b.mean()) / np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))


def main():
    look = os.environ.get('RELEASE_SEATS_LOOK_ID') or sys.exit('refused: RELEASE_SEATS_LOOK_ID not set')
    days, sess, gap, now = OP.build(); D = pd.DatetimeIndex(days); n = len(D)
    ser = {k: np.full(n, np.nan) for k in SEATS}
    for i, S_ in enumerate(sess):
        c = OP.cands_of(S_, gap.get(days[i])); kf = OP.walk(c, 'one', ()); sums = OP.seat_sums(c, kf, SEATS)
        for k in SEATS:
            if any(f and cc[0] == k for cc, f in zip(c, kf)): ser[k][i] = sums[k]
    RG.CUT = max(RG.CUT, D.max()); cal = RG.build_calendar()       # dates only (no prices): extend the date reach to the book's end
    rep_days = {r: D.isin(set(cal.date[cal.report == r])) for r in REPS}; rep_days['ANY'] = np.any([rep_days[r] for r in REPS], axis=0)
    ordinary = ~D.isin(set(cal.date)); years = D.year.to_numpy(); rng = np.random.default_rng([RG.SEED, 599])
    res, nullmax = {}, np.zeros(K)
    for r, m in rep_days.items():
        wd = pd.Series(D[m].dayofweek).value_counts(normalize=True); pool = ordinary & np.isin(D.dayofweek, list(wd[wd >= 0.10].index))
        nby = pd.Series(years[m]).value_counts().to_dict(); idx_by_y = {y: np.where(pool & (years == y))[0] for y in nby}
        draws = []
        for _ in range(K):
            mk = np.zeros(n, bool)
            for y, c in nby.items():
                if len(idx_by_y[y]): mk[rng.choice(idx_by_y[y], size=min(c, len(idx_by_y[y])), replace=False)] = True
            draws.append(mk)
        for k in SEATS:
            v = ser[k]; tr = np.isfinite(v); a, b = v[m & tr], v[pool & tr]; t = welch(a, b)
            res[f'{k}/{r}'] = dict(seat=NAME[k], report=r, n_report=int(len(a)), usd_report=round(float(a.mean()), 2) if len(a) else None, win_report=round(float(np.mean(a > 0)), 3) if len(a) else None,
                                   n_ord=int(len(b)), usd_ord=round(float(b.mean()), 2), t=round(float(t), 3) if np.isfinite(t) else None)
            for j, mk in enumerate(draws):
                tn = welch(v[mk & tr], v[pool & ~mk & tr]); nullmax[j] = max(nullmax[j], abs(tn) if np.isfinite(tn) else 0)
    q90 = float(np.quantile(nullmax, 0.9)); live = [x for x in res.values() if x['t'] is not None]; tmax = max(abs(x['t']) for x in live)
    passing = sorted([k for k, x in res.items() if x['t'] is not None and abs(x['t']) > q90 and x['n_report'] >= 20], key=lambda k: -abs(res[k]['t']))
    verdict = 'PASS' if passing else 'NOT SHOWN'   # the prereg defines PASS only
    out = dict(look_id=look, book_days=[str(D.min().date()), str(D.max().date())], null_q90_max_abs_t=q90, max_abs_t=tmax, verdict=verdict, passing=passing, cells=res)
    os.makedirs(os.path.join(ROOT, 'scratch', 'edge_plan', 'seats_report_days'), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, 'scratch', 'edge_plan', 'seats_report_days', 'result.json'), 'w'), indent=1)
    print(f'book {D.min().date()}..{D.max().date()}  max |t| {tmax:.2f} vs null q90 {q90:.2f}  VERDICT {verdict}  passing {passing}')
    print(f"{'seat':20s}" + ''.join(f'{r:>22s}' for r in rep_days))
    for k in SEATS:
        print(f'{NAME[k]:20s}' + ''.join(f"{(str(res[f'{k}/{r}']['usd_report']) + ' vs ' + str(res[f'{k}/{r}']['usd_ord']) + ' n' + str(res[f'{k}/{r}']['n_report']) + ' t' + str(res[f'{k}/{r}']['t'])):>22s}" for r in rep_days))


if __name__ == '__main__':
    main()
