"""Row 484/485 follow-up (DESCRIPTIVE, already-read years only; the 2010-15 vault is NOT read).
The user 2026-12-13 ~12:30: 'is it a certain amount, certain percentage move? Is it a certain amount, usually that week, so we can calibrate to that
sizing and thresholds'.
How big are the expiry moves, in points at today's scale, in % of price, and in ADR20 (the 20-day average daily range, known before the day)?
Which unit is steadier across years? For the expiry-Friday short: how far price usually runs FOR the short (MFE) and AGAINST it (MAE), and how far
winners went against first (what a stop must survive). Expiry-week Mon-Thu and whole-week ranges vs other weeks.
Calibrating a target / stop to these numbers and then backtesting it on the SAME years is a tautology (cv-022): any size picked here is tested
forward (row 485 paper log) or on fresh data with the user's go.
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_size_profile.py
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path[:0] = [os.path.join(REPO, 'scripts', 'statbook'), os.path.join(REPO, 'scripts', 'mining')]
import days as DY  # noqa: E402
import calendar_vault as CV  # noqa: E402
import expiry_week_forward as X  # noqa: E402

WINDOWS = {'2016-25': ('2016-01-01', '2025-05-16'), 'recent': ('2026-06-15', '2026-12-11')}
OUT = os.path.join(REPO, 'scratch', 'calendar_vault', 'expiry_size_profile.txt')
QS = (10, 25, 50, 75, 90)


def log_look():
    lk = dict(family=CV.FAMILY, dataWindow='2016-01-01..2025-05-16 + 2026-06-15..2026-12-11 NQ+ES RTH minutes (explore, already read; vault NOT read)', kind='EXPLORE',
              tests=0, script='scripts/mining/expiry_size_profile.py', prereg=X.PREREG, claimSlug='expiry_size_profile_20261213',
              label="Row 484/485 follow-up, descriptive: size of the expiry moves (pts, % of price, ADR20), Friday-short run for / against, week ranges (user: 'a certain amount ... calibrate sizing and thresholds')")
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def qline(x, adr, px_pct=None):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    q = np.percentile(x, QS)
    s = '  '.join(f'p{k} {v:+.3f}' for k, v in zip(QS, q))
    return f'n {len(x):4d} mean {x.mean():+.3f} | {s} ADR20 | median {q[2] * adr:+.0f} pts, middle half {q[1] * adr:+.0f}..{q[3] * adr:+.0f} pts'


def cv_(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return x.std(ddof=1) / abs(x.mean()) if len(x) > 2 and x.mean() != 0 else np.nan


def main():
    lines = [f'look {log_look()}']
    for root in ('NQ', 'ES'):
        D = DY.load(root); s = D.s.reset_index(drop=True); d = pd.DatetimeIndex(s.trade_date)
        adr_now = CV.TODAY_ADR[root]; last_px = float(D.f_all.c.dropna().iloc[-1]); cost = CV.COST_ADR[root]
        o, h, l, c, a = (s[k].to_numpy(float) for k in ('o', 'h', 'l', 'c', 'adr20'))
        fri = np.array([x.dayofweek == 4 and 15 <= x.day <= 21 for x in d]); ofri = (d.dayofweek == 4) & ~fri
        expw = np.array([X.expiry_friday_of(x) is not None for x in d]) & (d.dayofweek <= 3); othw = (d.dayofweek <= 3) & ~expw
        low_min = np.argmin(D.L, axis=1)                                   # minute of the RTH low (0 = 09:30)
        lines.append(f'\n===== {root}: 2026-06-15..12-11 mean ADR20 {adr_now:.0f} pts = {adr_now / last_px * 100:.2f}% of the last price {last_px:.0f}; '
                     f'1 ADR20 = ${adr_now * CV.USD_PT[root]:.0f} on one {"MNQ" if root == "NQ" else "MES"} =====')
        for wname, (lo, hi) in WINDOWS.items():
            w = (d >= lo) & (d <= hi)
            E, F = w & fri, w & ofri
            lines.append(f'\n [{wname}] EXPIRY FRIDAY, 09:30 open -> 16:00 close (negative = down; the short makes the negative of it, before cost {cost:.4f})')
            lines.append(f'   open->close, ADR20     expiry: {qline((c - o)[E] / a[E], adr_now)}')
            lines.append(f'   open->close, ADR20     other Fri: {qline((c - o)[F] / a[F], adr_now)}')
            pe = (c - o)[E] / o[E] * 100
            lines.append(f'   open->close, % price   expiry: mean {pe.mean():+.2f}%  median {np.median(pe):+.2f}%  middle half {np.percentile(pe, 25):+.2f}..{np.percentile(pe, 75):+.2f}%')
            lines.append(f'   run FOR the short (open - low), ADR20  expiry: {qline((o - l)[E] / a[E], adr_now)}')
            lines.append(f'   run FOR the short (open - low), ADR20  other : {qline((o - l)[F] / a[F], adr_now)}')
            lines.append(f'   run AGAINST (high - open), ADR20       expiry: {qline((h - o)[E] / a[E], adr_now)}')
            lines.append(f'   run AGAINST (high - open), ADR20       other : {qline((h - o)[F] / a[F], adr_now)}')
            lines.append(f'   day range (high - low), ADR20          expiry: {qline((h - l)[E] / a[E], adr_now)}')
            lines.append(f'   day range (high - low), ADR20          other : {qline((h - l)[F] / a[F], adr_now)}')
            win = E & ((o - c) / a > cost)
            if win.sum() > 4:
                mae_w = (h - o)[win] / a[win]
                lines.append(f'   WINNING expiry shorts (n {int(win.sum())}): how far they went AGAINST first: ' +
                             ', '.join(f'{p}% stayed within {np.percentile(mae_w, p):.3f} ADR20 ({np.percentile(mae_w, p) * adr_now:.0f} pts)' for p in (50, 75, 80, 90)))
                lines.append(f'   ... and how far they ran FOR (open - low): median {np.median((o - l)[win] / a[win]):.3f} ADR20 ({np.median((o - l)[win] / a[win]) * adr_now:.0f} pts),'
                             f' close kept {np.median(((o - c) / (o - l))[win]):.0%} of the run (median)')
            for thr in (0.25, 0.5, 1.0):
                lines.append(f'   share of Fridays that dropped at least {thr:.2f} ADR20 ({thr * adr_now:.0f} pts) open->close: expiry {np.mean((o - c)[E] / a[E] >= thr):.0%}'
                             f'  other {np.mean((o - c)[F] / a[F] >= thr):.0%};  ever traded that far below the open: expiry {np.mean((o - l)[E] / a[E] >= thr):.0%}  other {np.mean((o - l)[F] / a[F] >= thr):.0%}')
            lt = low_min[E]
            lines.append(f'   time of the day\'s low, expiry Fridays: before 10:00 {np.mean(lt < 30):.0%}, 10:00-12:00 {np.mean((lt >= 30) & (lt < 150)):.0%}, '
                         f'12:00-14:00 {np.mean((lt >= 150) & (lt < 270)):.0%}, after 14:00 {np.mean(lt >= 270):.0%}')
            if wname == '2016-25':
                yr = pd.DataFrame({'y': d[E].year, 'pct': (c - o)[E] / o[E] * 100, 'adr': (c - o)[E] / a[E], 'adr_pct': a[E] / o[E] * 100})
                g = yr.groupby('y').agg(n=('pct', 'size'), mean_pct=('pct', 'mean'), mean_adr=('adr', 'mean'), adr_is_pct=('adr_pct', 'mean'))
                lines.append('   by year (expiry Fridays): ' + '; '.join(f'{y}: {r.mean_pct:+.2f}% = {r.mean_adr:+.2f} ADR20 (ADR20 was {r.adr_is_pct:.1f}% of price)' for y, r in g.iterrows()))
                lines.append(f'   spread across years (coefficient of variation of the yearly mean |move|): in % {cv_(g.mean_pct.abs()):.2f}, in ADR20 {cv_(g.mean_adr.abs()):.2f};'
                             f' day-to-day |move| CV: % {cv_(np.abs(yr.pct)):.2f}, ADR20 {cv_(np.abs(yr.adr)):.2f}')
            lines.append(f' [{wname}] EXPIRY WEEK Mon-Thu: day range (high - low)  expiry: {qline((h - l)[w & expw] / a[w & expw], adr_now)}')
            lines.append(f' [{wname}] OTHER WEEKS Mon-Thu: day range (high - low)  other : {qline((h - l)[w & othw] / a[w & othw], adr_now)}')
            # whole week, Mon open -> Fri close and the week's high-low, weeks with all 5 sessions
            wk = pd.DataFrame({'d': d, 'o': o, 'h': h, 'l': l, 'c': c, 'a': a, 'fri': fri})[w]
            iso = wk.d.dt.isocalendar(); wk['key'] = iso.year.astype(str) + '-' + iso.week.astype(str)
            g = wk.groupby('key').agg(n=('d', 'size'), o=('o', 'first'), c=('c', 'last'), h=('h', 'max'), l=('l', 'min'), a=('a', 'first'), exp=('fri', 'max'))
            g = g[g.n == 5]
            for lab, m in (('expiry weeks', g.exp), ('other weeks', ~g.exp)):
                gg = g[m]
                lines.append(f' [{wname}] WHOLE WEEK {lab:12s} Mon open -> Fri close: {qline((gg.c - gg.o) / gg.a, adr_now)}')
                lines.append(f' [{wname}] WHOLE WEEK {lab:12s} week range (high - low): {qline((gg.h - gg.l) / gg.a, adr_now)}')
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
