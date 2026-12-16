"""Second-method audit of the noise-band rule with a resting price stop and a daily stop-out cap (register row 505).

Independent of noise_band_stop.py / noise_band_momentum.py: the stat_model bar store, New York wall-clock minutes, a plain minute-by-minute loop.
Stage 1: the rule with no stop vs the saved no-stop trades (on the CSV's days). Only if that matches one for one does stage 2 run
(stop 0.1124 x ADR20; caps none/1/2/3 vs the saved trades). Bars after 2025-05-16 are never read (filter in the parquet read)."""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
STORE = os.path.join(ROOT, 'scratch', 'stat_model')
SAVED = os.path.join(ROOT, 'scratch', 'edge_plan', 'noise_band_stop')
LO, HI = pd.Timestamp('2016-06-01'), pd.Timestamp('2025-05-16')
COLS = ['contract', 'open', 'high', 'low', 'close', 'volume', 'trade_date']
CHECKS = [h * 60 + m for h in range(10, 16) for m in (0, 30)]    # 600 .. 930
OPEN_M, END_M = 570, 960                                          # bars 09:30 .. 15:59 (minutes since midnight)
OUT = '/tmp/claude-1000/s/101686326370/scratchpad/stop_audit'


def load():
    thin = pd.read_parquet(os.path.join(STORE, 'roll_NQ.parquet'), columns=['trade_date', 'thin_front'])
    thin = set(pd.to_datetime(thin[thin.thin_front.astype(bool)].trade_date))
    d = pd.read_parquet(os.path.join(STORE, 'stitched_1m_NQ.parquet'), columns=COLS, filters=[('trade_date', '>=', LO), ('trade_date', '<=', HI)])
    d = d[~pd.to_datetime(d.trade_date).isin(thin)]
    ny = d.index.tz_convert('America/New_York')
    mod = ny.hour * 60 + ny.minute
    d = d.assign(mod=np.asarray(mod), day=pd.to_datetime(d.trade_date))
    assert d.day.max() <= HI
    return d[(d['mod'] >= OPEN_M) & (d['mod'] < END_M)]


def day_book(g):
    """One session -> dict of bars by minute-of-day plus, at each check, the causal state (close of T-1, VWAP through T-1, move vs the open, fill)."""
    bars = {int(m): (o, h, l, c, v) for m, o, h, l, c, v in zip(g['mod'], g.open, g.high, g.low, g.close, g.volume)}
    o0 = bars[OPEN_M][0]; last_c = None; cv = cvol = 0.0; rec = {}
    for m in range(OPEN_M, END_M):
        if m in CHECKS:
            p = last_c; vw = cv / cvol if cvol > 0 else float('nan')
            rec[m] = dict(p=p, vwap=vw, move=abs(p / o0 - 1), fill=bars[m][0] if m in bars else p, bar_missing=m not in bars)
        if m in bars:
            o, h, l, c, v = bars[m]; last_c = c; cv += (h + l + c) / 3 * v; cvol += v
    return dict(bars=bars, o0=o0, last=g.close.iloc[-1], con=g.contract.iloc[0], rec=rec)


def sessions(d):
    S, books = [], {}
    for day, g in d.groupby('day', sort=True):
        g = g.sort_values('mod')
        if len(g) < 380 or int(g['mod'].iloc[0]) != OPEN_M:
            S.append((day, g.contract.iloc[0], g.close.iloc[-1], False)); continue
        books[day] = day_book(g); S.append((day, g.contract.iloc[0], g.close.iloc[-1], True))
    S = pd.DataFrame(S, columns=['day', 'con', 'last', 'full']).set_index('day')
    full = [x for x in S.index if S.full[x]]
    sig = pd.DataFrame({t: [books[x]['rec'][t]['move'] for x in full] for t in CHECKS}, index=full).rolling(14).mean().shift(1)
    return S, books, sig


def walk(day, S, book, sig, dist, cap):
    """Plain minute loop over one session. dist = stop distance in points (None = no stop); cap = max stop-outs before entries stop (None = no cap)."""
    j = S.index.get_loc(day); bars = book['bars']
    pc = S['last'].iloc[j - 1] if (j > 0 and S.con.iloc[j - 1] == book['con']) else None
    o0 = book['o0']; top, bot = (max(o0, pc), min(o0, pc)) if pc is not None else (o0, o0)
    pos, E, em, stop, nstop, out = 0, None, None, None, 0, []

    def close(m, px, why, gap=0.0):
        out.append(dict(day=day, side=pos, entry_min=em, entry=E, exit_min=m, exit=px, why=why, pts=pos * (px - E), gap=gap, bar_missing=em_missing))
    em_missing = False
    for m in range(OPEN_M, END_M):
        if m in CHECKS:
            r = book['rec'][m]; s = sig.loc[day, m]; ub, lb, p = top * (1 + s), bot * (1 - s), r['p']
            if pos == 0: new = 1 if p > ub else (-1 if p < lb else 0)
            elif pos == 1: new = -1 if p < lb else (0 if p < max(ub, r['vwap']) else 1)
            else: new = 1 if p > ub else (0 if p > min(lb, r['vwap']) else -1)
            if new != pos and new != 0 and cap is not None and nstop >= cap: new = 0
            if new != pos:
                if pos != 0: close(m, r['fill'], 'reverse' if new != 0 else 'stop')
                if new != 0:
                    E, em, em_missing = r['fill'], m, r['bar_missing']
                    stop = None if dist is None else E - new * dist
                pos = new
        if pos != 0 and dist is not None and m in bars:
            o, h, l, c, v = bars[m]
            hit = (l <= stop) if pos == 1 else (h >= stop)
            if hit:
                beyond = (o < stop) if pos == 1 else (o > stop)
                if m > em and beyond: close(m, o, 'hard_stop', gap=abs(o - stop))
                else: close(m, stop, 'hard_stop')
                pos = 0; nstop += 1
    if pos != 0: close(END_M, book['last'], 'close')
    return out


def run(S, books, sig, days, dist_of, cap):
    rows = []
    for day in days:
        if day not in books or sig.loc[day].isna().any(): continue
        rows += walk(day, S, books[day], sig, dist_of(day), cap)
    return pd.DataFrame(rows, columns=['day', 'side', 'entry_min', 'entry', 'exit_min', 'exit', 'why', 'pts', 'gap', 'bar_missing'])


def per_session(T, days):
    t = T.assign(net=T.pts * 2.0 - 2.0)
    return t.groupby('day').net.sum().reindex(days).fillna(0.0)


def compare(mine, saved):
    """Exact matches on (day, side, entry minute, entry, exit minute, exit), prices within 1e-6; returns (n_exact, mine_only, saved_only)."""
    m = mine.reset_index(drop=True).assign(i=lambda x: x.index); s = saved.reset_index(drop=True).assign(k=lambda x: x.index)
    j = m.merge(s, on=['day', 'side', 'entry_min'], how='outer', suffixes=('_m', '_s'), indicator=True)
    both = j[j._merge == 'both']
    ok = both[(both.exit_min_m == both.exit_min_s) & ((both.entry_m - both.entry_s).abs() < 1e-6) & ((both.exit_m - both.exit_s).abs() < 1e-6)]
    bad = j[~j.index.isin(ok.index)].sort_values(['day', 'entry_min'])
    return len(ok), len(mine) - len(ok), len(saved) - len(ok), bad


def show_bars(d, day, mn, w=3):
    g = d[(d.day == day) & (d['mod'] >= mn - w) & (d['mod'] <= mn + w)]
    return '\n'.join(f"      {int(r['mod']) // 60:02d}:{int(r['mod']) % 60:02d} o={r.open} h={r.high} l={r.low} c={r.close}" for _, r in g.iterrows())


def mismatches(bad, d, n=15):
    for _, r in bad.head(n).iterrows():
        print(f"  {r.day.date()} side={r.side} entry_min={r.entry_min}")
        print(f"    mine : {'-' if pd.isna(r.i) else (r.exit_min_m, r.entry_m, r.exit_m, r.why_m)}")
        print(f"    saved: {'-' if pd.isna(r.k) else (r.exit_min_s, r.entry_s, r.exit_s, r.why_s)}")
        pts = [int(x) for x in (r.exit_min_m, r.exit_min_s) if pd.notna(x) and x < END_M and (pd.isna(r.exit_min_m) or pd.isna(r.exit_min_s) or r.exit_min_m != r.exit_min_s)]
        for mn in (pts or [int(r.entry_min)]): print(f"    bars around minute {mn}:\n{show_bars(d, r.day, mn)}")


def main():
    d = load(); S, books, sig = sessions(d)
    arg = lambda k, dflt: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else dflt    # noqa: E731   optional: --share-key K --share-file F --stem S
    share = json.load(open(os.path.join(ROOT, arg('--share-file', os.path.join(SAVED, 'result.json')))))[arg('--share-key', 'share_200')]
    stem = arg('--stem', 'trades_NQ_stop200')
    adr = pd.read_csv(os.path.join(SAVED, 'adr20_by_day.csv'), parse_dates=['day']).set_index('day').adr20
    days = list(adr.index); print(f'sessions in CSV {len(days)}; full sessions in store {len(books)}; share {share}; in CSV but not full here: {[x.date() for x in days if x not in books][:10]}')
    # stage 1: no stop vs the saved no-stop trades
    A = run(S, books, sig, days, lambda x: None, None)
    ref = pd.read_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', 'noise_band_momentum', 'trades_NQ.parquet')); ref = ref[ref.day.isin(days)]
    ne, mo, so, bad = compare(A, ref)
    print(f'STAGE 1 no stop: mine {len(A)} saved {len(ref)} exact {ne} mine-only {mo} saved-only {so}')
    if mo or so:
        mismatches(bad, d); print('no-stop walk does not match: stopping'); return
    dist = lambda x: share * adr.loc[x]    # noqa: E731
    for name, cap, f in (('no cap', None, f'{stem}.parquet'), ('cap 1', 1, f'{stem}_cap1.parquet'), ('cap 2', 2, f'{stem}_cap2.parquet'), ('cap 3', 3, f'{stem}_cap3.parquet')):
        M = run(S, books, sig, days, dist, cap); M.to_parquet(os.path.join(OUT, f'mine_{name.replace(" ", "")}.parquet'))
        sv = pd.read_parquet(os.path.join(SAVED, f))
        ne, mo, so, bad = compare(M, sv)
        a, b = per_session(M, days), per_session(sv, days); extra = sorted(set(sv.day) - set(days))
        ns = M[M.why == 'hard_stop'].groupby('day').size(); ss = sv[sv.why == 'hard_stop'].groupby('day').size()
        print(f'\n== {name} ==\n trades mine {len(M)} saved {len(sv)}; exact {ne}; mine-only {mo}; saved-only {so}; saved days outside CSV {len(extra)}')
        print(f' mean net $/session mine {a.mean():.4f} saved {b.mean():.4f}; max |per-session diff| {(a - b).abs().max():.4f} on {(a - b).abs().idxmax().date()}')
        print(f' price-stop share mine {(M.why == "hard_stop").mean():.4f} saved {(sv.why == "hard_stop").mean():.4f}; max stops/session mine {ns.max()} on {ns.idxmax().date()} saved {ss.max()} on {ss.idxmax().date()}')
        print(f' trades entered on a missing bar (mine): {int(M.bar_missing.sum())}')
        if cap is None:
            g = M[(M.why == 'hard_stop') & (M.gap > 0)]
            print(f' gap fills (stop filled at a later bar open beyond the stop): {len(g)}; mean points beyond {g.gap.mean():.4f}')
        if mo or so:
            print(f' first 15 mismatches ({len(bad)} rows):'); mismatches(bad, d)


if __name__ == '__main__':
    main()
