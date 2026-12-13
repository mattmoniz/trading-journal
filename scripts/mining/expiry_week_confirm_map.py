"""Row 485 follow-up (DESCRIPTIVE, already-read years only; the 2010-15 vault is NOT read).
The user 2026-12-13 ~12:10: 'You can check ES as well ... I'm not looking to buy blindly at the open, but wait for the market to sort of show that it
wants to go long ... Also, don't forget to check overnight for both ES and NQ.'

Three maps, NQ and ES each on its own:
  1. CONFIRMED ENTRIES for the expiry-week Mon-Thu morning long (exit unchanged: the 11:29 close), pre-declared before reading:
       K1 half-hour vote : the 09:30-10:00 half hour closed above the open -> long at the 09:59 close
       K2 range break    : first 1-min close above the 09:30-09:44 high, 09:45-10:59 -> long at that close
       K3 dip bought     : price traded below the open, then a 1-min close back above it, by 10:29 -> long at that close
     each beside: the blind 09:30 entry on ALL days and on the SAME days (selection vs entry price), the unconditional 10:00 entry (hr-042 entry-price
     control for K1), and the same rule in OTHER weeks (is it expiry week or just a generic opening-drive effect?).
     Mirror rules for the expiry-Friday short (exit the 15:59 close), described.
  2. OVERNIGHT (Globex) in expiry week: the session leading into each Mon..Fri, three same-session pieces (in and out inside the night, nothing carried
     into RTH): 18:00-02:00, 02:00-09:29, 18:00-09:29; long side, net of cost; vs other weeks.
Bars only score (hr-020): an entry uses bar closes up to and including its own bar (cv-118: the 09:59 bar's close is known at 10:00:00).
Anything picked here is a selection from read data: it gets a frozen test (vault, the user's go) or the forward log, never a verdict from this map.
  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_week_confirm_map.py
"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
from scipy.stats import norm

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path[:0] = [os.path.join(REPO, 'scripts', 'statbook'), os.path.join(REPO, 'scripts', 'mining')]
import days as DY  # noqa: E402
import calendar_vault as CV  # noqa: E402
import expiry_week_forward as X  # noqa: E402  (the frozen calendar rule)

WINDOWS = {'2016-25': ('2016-01-01', '2025-05-16'), 'recent': ('2026-06-15', '2026-12-11')}
OUT = os.path.join(REPO, 'scratch', 'calendar_vault', 'expiry_week_confirm_overnight.txt')
I_0944, I_0959, I_1029, I_1059, I_1129 = 14, 29, 59, 89, 119
ON_0159, ON_0929 = 479, 929                   # overnight clock: 18:00 = 0 (days.on_clock)
DOW = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri']


def log_look():
    lk = dict(family=CV.FAMILY, dataWindow='2016-01-01..2025-05-16 + 2026-06-15..2026-12-11 NQ+ES RTH minutes + overnight session (explore, already read; vault NOT read)',
              kind='EXPLORE', tests=0, script='scripts/mining/expiry_week_confirm_map.py', prereg=X.PREREG, claimSlug='expiry_week_confirm_overnight_map_20261213',
              label="Row 485 follow-up, descriptive: confirmed entries ('wait for the market to show it wants to go long') + expiry-week overnight pieces, NQ and ES")
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def entry_long(rule, o, C, H, L):
    if rule == 'K1':
        return I_0959 if C[I_0959] > o else -1
    if rule == 'K2':
        j = np.flatnonzero(C[I_0944 + 1:I_1059 + 1] > H[:I_0944 + 1].max()); return I_0944 + 1 + j[0] if len(j) else -1
    if rule == 'K3':
        lo = np.minimum.accumulate(L[:I_1029 + 1]); j = np.flatnonzero((lo < o) & (C[:I_1029 + 1] > o)); return j[0] if len(j) else -1
    if rule == 'AT10':
        return I_0959
    raise ValueError(rule)


def entry_short(rule, o, C, H, L):      # the mirror of each rule, for the Friday short
    return entry_long(rule, -o, -C, -L, -H)


def tstat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 2 else np.nan


def frame(root, lo, hi):
    D = DY.load(root); s = D.s.reset_index(drop=True)
    d = pd.DatetimeIndex(s.trade_date); keep = np.flatnonzero((d >= lo) & (d <= hi))
    fri = [X.expiry_friday_of(x) for x in d[keep]]
    f = pd.DataFrame({'date': d[keep], 'dow': d[keep].dayofweek, 'adr': s.adr20.to_numpy()[keep], 'o': s.o.to_numpy()[keep],
                      'exp': [x is not None for x in fri]})
    return D, keep, f


def rth_trades(root, D, keep, f, side, exit_i, rules):
    out = {}                                      # gross points / that day's ADR20, minus TODAY's cost ratio (row 484 prereg section 4, the house convention)
    for r in rules + ['BLIND']:
        pts = np.full(len(f), np.nan)
        for n, k in enumerate(keep):
            o, C, H, L = f.o.iat[n], D.C[k], D.H[k], D.L[k]
            if r == 'BLIND':
                pts[n] = side * (C[exit_i] - o); continue
            j = entry_long(r, o, C, H, L) if side > 0 else entry_short(r, o, C, H, L)
            if j >= 0 and j < exit_i:
                pts[n] = side * (C[exit_i] - C[j])
        out[r] = pts / f.adr.to_numpy() - CV.COST_ADR[root]
    return out


def describe(lines, name, x, adr, n_days):
    x = x[np.isfinite(x)]
    if len(x) < 3:
        lines.append(f'    {name:34s} n {len(x)}'); return
    lines.append(f'    {name:34s} n {len(x):4d} ({len(x) / n_days:4.0%} of days)  per trade {x.mean():+.4f} ADR20 (t {tstat(x):+.2f}, win {np.mean(x > 0):.0%})'
                 f' = {x.mean() * adr:+.1f} pts;  per day {x.sum() / n_days:+.4f} = {x.sum() / n_days * adr:+.1f} pts')


def main():
    lines = [f'look {log_look()}']
    for root in ('NQ', 'ES'):
        adr = CV.TODAY_ADR[root]
        for wname, (lo, hi) in WINDOWS.items():
            D, keep, f = frame(root, pd.Timestamp(lo), pd.Timestamp(hi))
            lines.append(f'\n===== {root} {wname} {lo}..{hi} (ADR20 units; pts at today\'s ADR20 {adr:.0f}; net of today\'s cost ratio {CV.COST_PTS[root]} pts / {adr:.0f}) =====')
            # ---- 1. confirmed entries, Mon-Thu morning long
            T = rth_trades(root, D, keep, f, +1, I_1129, ['K1', 'K2', 'K3', 'AT10'])
            for grp, m in [('EXPIRY-WEEK Mon-Thu', f.exp & (f.dow <= 3)), ('other weeks Mon-Thu (control)', ~f.exp & (f.dow <= 3))]:
                m = m.to_numpy(); nd = int(m.sum()); lines.append(f'  [{grp}] morning long, exit 11:29 close; {nd} days')
                describe(lines, 'BLIND 09:30 open, all days', T['BLIND'][m], adr, nd)
                describe(lines, 'AT10 10:00 entry, all days (hr-042)', T['AT10'][m], adr, nd)
                for r, lab in [('K1', 'K1 half-hour vote'), ('K2', 'K2 15-min range break'), ('K3', 'K3 dip bought')]:
                    fired = m & np.isfinite(T[r])
                    describe(lines, lab, T[r][m], adr, nd)
                    describe(lines, f'   blind 09:30 on the same {r} days', T['BLIND'][fired], adr, int(fired.sum()))
                    describe(lines, f'   blind 09:30 on the days {r} skipped', T['BLIND'][m & ~np.isfinite(T[r])], adr, int((m & ~np.isfinite(T[r])).sum()))
            # ---- mirror: expiry-Friday short, exit 15:59 close (described)
            S = rth_trades(root, D, keep, f, -1, 389, ['K1', 'K2', 'K3', 'AT10'])
            m = (f.exp & (f.dow == 4)).to_numpy(); nd = int(m.sum()); lines.append(f'  [EXPIRY FRIDAY] short, exit 15:59 close; {nd} days (mirror rules)')
            for r, lab in [('BLIND', 'BLIND 09:30 open'), ('AT10', 'AT10 10:00 entry'), ('K1', 'K1 half hour closed DOWN'), ('K2', 'K2 break of the 15-min low'), ('K3', 'K3 pop above the open sold')]:
                describe(lines, lab, S[r][m], adr, nd)
            # ---- 2. overnight pieces, long side, the night leading INTO each day
            ok = np.isfinite(D.OC[keep][:, [0, ON_0159, ON_0929]]).all(axis=1)
            pieces = {'18:00-02:00': (0, ON_0159), '02:00-09:29': (ON_0159, ON_0929), '18:00-09:29': (0, ON_0929)}
            lines.append(f'  [OVERNIGHT] long, the Globex session INTO each day (in and out inside the night), net; entry = the 18:00 bar close')
            for dw in range(5):
                for grp, gm in [('expiry', f.exp), ('other', ~f.exp)]:
                    mm = (gm & (f.dow == dw)).to_numpy() & ok
                    cells = []
                    for pn, (a, b) in pieces.items():
                        x = (D.OC[keep[mm], b] - D.OC[keep[mm], a]) / f.adr.to_numpy()[mm] - CV.COST_ADR[root]
                        cells.append(f'{pn} {x.mean():+.4f} (t {tstat(x):+.2f})' if len(x) > 2 else f'{pn} n<3')
                    lines.append(f'    into {DOW[dw]} {grp:6s} n {int(mm.sum()):3d}: ' + '   '.join(cells))
            if wname == '2016-25':     # vault power for the confirmed entries at their mined size (68 expiry weeks x 4 mornings x fill rate)
                m = (f.exp & (f.dow <= 3)).to_numpy()
                for r in ('BLIND', 'K1', 'K2', 'K3'):
                    x = T[r][m]; x = x[np.isfinite(x)]; nv = 68 * 4 * len(x) / m.sum()
                    lines.append(f'  vault power {r}: n ~{nv:.0f}, at mined size {norm.cdf(x.mean() / (x.std(ddof=1) / np.sqrt(nv)) - 1.645):.2f},'
                                 f' at half {norm.cdf(x.mean() / 2 / (x.std(ddof=1) / np.sqrt(nv)) - 1.645):.2f}')
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


def selftest():
    o = 100.0; C = np.full(390, 100.0); H = C + 0.25; L = C - 0.25
    C[29] = 101; assert entry_long('K1', o, C, H, L) == 29 and entry_short('K1', o, C, H, L) == -1
    H[:15] = 102; C[40] = 102.5; assert entry_long('K2', o, C, H, L) == 40
    L2 = L.copy(); L2[5] = 99; C2 = C.copy(); C2[:8] = 99.5; C2[8] = 100.5
    assert entry_long('K3', o, C2, H, L2) == 8
    Cs = np.full(390, 100.0); Hs = Cs + 0.25; Ls = Cs - 0.25; Cs[29] = 99; assert entry_short('K1', o, Cs, Hs, Ls) == 29
    Ls[:15] = 98; Cs[50] = 97.5; assert entry_short('K2', o, Cs, Hs, Ls) == 50
    print('selftest OK')


if __name__ == '__main__':
    selftest() if sys.argv[1:] == ['selftest'] else main()
