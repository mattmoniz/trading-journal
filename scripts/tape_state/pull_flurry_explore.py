"""EXPLORE audit (no test, no verdict) before registering the user's pull-flurry setup (2026-12-16: "Before running the setup and testing it, can you audit it first
yourself and go back further ... to see if the pattern repeats on the buyer side and the seller side at defended levels").
The pattern (the user's charts of 12-09..12-10): a flurry of same-colour TapeLens pull triangles, then the Activity bars drop (quiet), then price leaves in the
triangles' direction; stronger, the user says, at a level defended a few times before.
Window: the EARLIEST replayed book days only, 2026-07-10..2026-08-28 (the order book is recorded from 2026-06-14; Sept..Dec stays unread for the registered test).
Everything here is description. Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/pull_flurry_explore.py"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import states as TL  # noqa: E402  (TapeLens's own rules; hr-022)
import screen_lib as L  # noqa: E402
import gold_level_sweep as G  # noqa: E402  (row 607's swing-level and turn-back rule, which found the user's 12-15 gold ceiling)

OUT = os.path.join(ROOT, 'scratch', 'tape_state', 'flurry_explore'); FAMILY = 'pull_flurry_explore_20261216'
LO, HI = '2026-07-10', '2026-08-28'
FLURRY_N, FLURRY_MIN, RATIO, QUIET_N, QUIET_MIN, QUIET_PCT, HOR = 3, 10, 3, 3, 15, 25, (30, 60, 120)
US_MIN = 60_000_000


def minute_bars(lo, hi):
    import psycopg2
    e = {}
    for line in open(os.path.join(ROOT, '.env')):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1); e[k.strip()] = v.strip().strip('"').strip("'")
    con = psycopg2.connect(host=e['DB_HOST'], port=int(e['DB_PORT']), dbname=e['DB_NAME'], user=e['DB_USER'], password=e['DB_PASSWORD'])
    d = pd.read_sql("SELECT ts, open::float, high::float, low::float, close::float FROM price_bars_primary WHERE ts >= %s AND ts < %s ORDER BY ts", con, params=(lo, hi)); con.close()
    ts = pd.DatetimeIndex(d.ts).tz_localize('America/New_York', ambiguous='NaT', nonexistent='NaT'); d = d[~ts.isna()]; ts = ts[~ts.isna()]
    et = ts.hour * 60 + ts.minute; td = pd.to_datetime(np.where(et >= 18 * 60, (ts + pd.Timedelta(days=1)).date, ts.date))
    d = d.assign(contract='NQ', trade_date=td).set_index(ts.tz_convert('UTC')); d = d[d.trade_date.dt.weekday < 5]
    B = L.frame(d[['contract', 'open', 'high', 'low', 'close', 'trade_date']], 'NQ'); return B, L.sessions(B, min_bars=900)


def flurries(bars):
    """Every flurry: the bar where the 3rd same-direction PULLED bar lands inside 10 minutes, with the other direction at most a third as many in that window.
    One flurry per direction per 15 minutes."""
    out = []; last = {2: -1e18, -2: -1e18}; pulls = [(i, b) for i, b in enumerate(bars) if abs(b.get('st', 0)) == 2]
    for k, (i, b) in enumerate(pulls):
        s = b['st']; t = b['t0']; win = [x for _, x in pulls[max(0, k - 40):k + 1] if t - x['t0'] <= FLURRY_MIN * US_MIN and x['td'] == b['td']]
        same = sum(1 for x in win if x['st'] == s); opp = sum(1 for x in win if x['st'] == -s)
        if same >= FLURRY_N and opp * RATIO <= same and t - last[s] > QUIET_MIN * US_MIN:
            last[s] = t; first_t = min(x['t0'] for x in win if x['st'] == s)
            ext = max(x['h'] for x in bars[i - 60 if i >= 60 else 0:i + 1] if x['t0'] >= first_t) if s == 2 else min(x['l'] for x in bars[max(0, i - 60):i + 1] if x['t0'] >= first_t)
            out.append(dict(i=i, side=1 if s == 2 else -1, t=t, n_same=same, n_opp=opp, ext=ext, large=sum(1 for x in win if x['st'] == s and x.get('pull_tier') == 3)))
    return out


def quiet_after(bars, f):
    """The bar where the 3rd bar with Activity %ile <= 25 lands within 15 minutes after the flurry bar (None if not)."""
    n = 0
    for j in range(f['i'] + 1, len(bars)):
        b = bars[j]
        if b['t0'] - f['t'] > QUIET_MIN * US_MIN or b['td'] != bars[f['i']]['td']:
            return None
        if b.get('ActPct') is not None and b['ActPct'] <= QUIET_PCT:
            n += 1
            if n >= QUIET_N:
                return j
    return None


def defended_levels(B, T):
    """Row 607's SWING levels on NQ 1-minute bars, both sides, with the bar where each was first poked (alive until then)."""
    out = []
    for flip in (False, True):
        A = G.arrays(B, T, flip)
        for fam, lv, cs, ws, end, made in G.levels(A):
            if fam != 'SWING':
                continue
            st, q, k, ext, ntb, ns_ = G._walk(A['o'], A['h'], A['l'], A['c'], A['ns'], A['d'], A['adr'], lv, cs, ws, end, G.BAND, G.POKE_MIN * L.MIN)
            if st == 0:
                continue
            out.append(dict(A=A, flip=flip, lv=lv, cs=cs, ws=ws, alive_to=(q - 1) if q >= 0 else end, made=made))
    return out


def where(p, i1, side, levels, B, adr):
    """AWAY / THROUGH a defended level (3+ turn-backs on 2+ sessions, made in an earlier session, within ADR20/6 of the price), else EDGE / OTHER."""
    best = None; w = adr * G.BAND
    for v in levels:
        A = v['A']
        if not (v['ws'] <= i1 <= v['alive_to']) or v['made'] >= A['d'][i1]:
            continue
        real = -v['lv'] if v['flip'] else v['lv']
        if abs(real - p) > w:
            continue
        st, q, k, ext, ntb, nsess = G._walk(A['o'], A['h'], A['l'], A['c'], A['ns'], A['d'], A['adr'], v['lv'], v['cs'], v['ws'], i1, G.BAND, G.POKE_MIN * L.MIN)
        if st == 3 and ntb >= 3 and nsess >= 2 and (best is None or abs(real - p) < best[0]):
            best = (abs(real - p), real, 'FLOOR' if v['flip'] else 'CEILING', ntb, nsess)
    if best:
        away = (best[2] == 'FLOOR' and side > 0) or (best[2] == 'CEILING' and side < 0)
        return ('AWAY' if away else 'THROUGH'), best
    h, l = B.high.to_numpy(), B.low.to_numpy(); a = max(0, i1 - 119); hi, lo = h[a:i1 + 1].max(), l[a:i1 + 1].min(); pos = (p - lo) / max(1, hi - lo)
    return ('EDGE' if (side < 0 and pos >= 2 / 3) or (side > 0 and pos <= 1 / 3) else 'OTHER'), None


def outcome(B, te_us, p, side, adr):
    ns, td = B.ns.to_numpy(), B.trade_date.to_numpy(); h, l, c = B.high.to_numpy(), B.low.to_numpy(), B.close.to_numpy()
    s0 = int(np.searchsorted(ns, te_us * 1000, 'left'))
    if s0 >= len(ns):
        return None
    day = td[s0]; r = {}
    for hz in HOR:
        k = int(np.searchsorted(ns, te_us * 1000 + (hz - 1) * L.MIN, 'right')) - 1; k = max(s0, k)
        while td[k] != day:
            k -= 1
        r[f'm{hz}'] = side * (c[k] - p) / adr
    e = int(np.searchsorted(ns, te_us * 1000 + 120 * L.MIN, 'left')); e = s0 + int((td[s0:e] == day).sum()); up, dn = 0.25 * adr, 0.25 * adr; res = 0
    for k in range(s0, e):
        fav = (h[k] - p) if side > 0 else (p - l[k]); adv = (p - l[k]) if side > 0 else (h[k] - p)
        if adv >= dn:
            res = -1; break
        if fav >= up:
            res = 1; break
    r['first'] = res
    return r


def main():
    os.makedirs(OUT, exist_ok=True)
    days = sorted(f[5:15] for f in os.listdir(TL.OUT) if f.startswith('bars_') and f.endswith('.json') and LO <= f[5:15] <= HI)
    lk = L.log_look(dict(family=FAMILY, dataWindow=f'{days[0]}..{days[-1]} NQ replayed book days ({len(days)}) + 1-min bars', kind='EXPLORE', tests=0,
                         label='EXPLORE audit (no verdict) of the user pull-flurry + quiet pattern, buyer and seller side, at defended levels; earliest book days only',
                         script='scripts/tape_state/pull_flurry_explore.py', prereg='docs/PULL_FLURRY_EXPLORE_20261216.md', claimSlug=FAMILY, ref='explore before register', notes={}))
    assert lk is not None; print('look', lk, '| days', len(days), days[0], days[-1], flush=True)
    warm = [str(d.date()) for d in pd.bdate_range(end=pd.Timestamp(days[0]) - pd.Timedelta(days=1), periods=12)]
    S = TL.load(days, warm)['v500']; TL.classify(S, 'v500'); bars = [b for b in S if not b.get('warm')]
    print('v500 bars', len(bars), 'pulled', sum(abs(b['st']) == 2 for b in bars), flush=True)
    B, T = minute_bars(str((pd.Timestamp(days[0]) - pd.Timedelta(days=40)).date()), str((pd.Timestamp(days[-1]) + pd.Timedelta(days=1)).date()))
    lev = defended_levels(B, T); ns = B.ns.to_numpy(); tdB = pd.to_datetime(B.trade_date)
    adr_of = T.adr.to_dict(); rows = []
    for f in flurries(bars):
        b = bars[f['i']]; j = quiet_after(bars, f); quiet = j is not None
        if not quiet:
            j = next((q for q in range(f['i'] + 1, len(bars)) if bars[q]['t0'] - f['t'] >= QUIET_MIN * US_MIN), None)
        if j is None or j + 1 >= len(bars) or bars[j + 1]['td'] != b['td']:
            continue
        te, p = bars[j + 1]['t0'], bars[j + 1]['o']; i1 = int(np.searchsorted(ns, f['t'] * 1000 - L.MIN, 'right')) - 1
        adr = adr_of.get(pd.Timestamp(b['td']), np.nan)
        if i1 < 0 or not np.isfinite(adr):
            continue
        loc, lvinfo = where(b['c'], i1, f['side'], lev, B, adr); o = outcome(B, te, p, f['side'], adr)
        if o is None:
            continue
        et = pd.Timestamp(te * 1000, tz='UTC').tz_convert('America/New_York')
        rows.append(dict(td=b['td'], t_flurry=str(pd.Timestamp(f['t'] * 1000, tz='UTC').tz_convert('America/New_York'))[:19], t_entry=str(et)[:19], side='BUYER (blue up)' if f['side'] > 0 else 'SELLER (pink down)',
                         sgn=f['side'], quiet=quiet, loc=loc, level=None if not lvinfo else lvinfo[1] / 4, level_kind=None if not lvinfo else lvinfo[2], turnbacks=None if not lvinfo else lvinfo[3],
                         n_same=f['n_same'], n_opp=f['n_opp'], large=f['large'], rth=(570 <= et.hour * 60 + et.minute < 960), adr_pts=adr / 4, entry=p / 4, i=f['i'], j=j, ext=f['ext'], **o))
    Z = pd.DataFrame(rows); Z.to_parquet(os.path.join(OUT, 'events.parquet')); print('flurries with an entry', len(Z), flush=True)
    rng = np.random.default_rng(1); base = []
    for b in [bars[k] for k in rng.choice(len(bars), size=min(3000, len(bars)), replace=False)]:
        adr = adr_of.get(pd.Timestamp(b['td']), np.nan); o = outcome(B, b['t1'], b['c'], 1, adr) if np.isfinite(adr) else None
        if o:
            base.append(o['m60'])
    summary(Z, float(np.mean(base))); charts(Z, bars, lev); return lk


def summary(Z, drift):
    print(f'\nunconditional drift, 60 min, long, random bars: {drift:+.4f} ADR20 (a short reads the opposite)')
    g = Z.groupby(['side', 'loc', 'quiet'])
    T = g.agg(n=('m60', 'size'), days=('td', 'nunique'), m30=('m30', 'mean'), m60=('m60', 'mean'), m120=('m120', 'mean'), pos60=('m60', lambda x: (x > 0).mean()),
              win_first=('first', lambda x: (x == 1).mean()), lose_first=('first', lambda x: (x == -1).mean()), pts60=('m60', lambda x: np.nan)).reset_index()
    T['pts60'] = [float((Z[(Z.side == r.side) & (Z['loc'] == r['loc']) & (Z.quiet == r.quiet)].m60 * Z.adr_pts).mean()) for _, r in T.iterrows()]
    with pd.option_context('display.width', 220, 'display.max_columns', 20):
        print(T.round(3).to_string(index=False))
        for nm, k in (('RTH', Z.rth), ('Globex', ~Z.rth)):
            print(f'\n{nm}:'); print(Z[k].groupby(['side', 'loc', 'quiet']).m60.agg(['size', 'mean']).round(3).to_string())
    json.dump(dict(drift_m60=drift, table=T.round(4).to_dict('records')), open(os.path.join(OUT, 'summary.json'), 'w'), indent=1, default=str)


def charts(Z, bars, lev, k=6):
    """Example pictures: up to k flurries at defended levels (and range edges if few), half that went the triangles' way at 60 min and half that did not."""
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    pool = Z[Z['loc'].isin(['AWAY', 'THROUGH'])]
    if len(pool) < k:
        pool = pd.concat([pool, Z[Z['loc'] == 'EDGE']])
    pick = pd.concat([pool[pool.m60 > 0].sample(min(k // 2, (pool.m60 > 0).sum()), random_state=3), pool[pool.m60 <= 0].sample(min(k // 2, (pool.m60 <= 0).sum()), random_state=3)])
    paths = []
    for n, r in enumerate(pick.itertuples()):
        a, z = max(0, r.i - 120), min(len(bars) - 1, r.j + 160); seg = [b for b in bars[a:z] if b['td'] == r.td]
        x = np.arange(len(seg)); fig, (ax, ax2) = plt.subplots(2, 1, figsize=(11, 6), sharex=True, gridspec_kw=dict(height_ratios=[3, 1]))
        for q, b in enumerate(seg):
            col = '#22c55e' if b['c'] >= b['o'] else '#ef4444'; ax.plot([q, q], [b['l'] / 4, b['h'] / 4], color=col, lw=0.8); ax.plot([q, q], [b['o'] / 4, b['c'] / 4], color=col, lw=2.5)
            if abs(b.get('st', 0)) == 2:
                up = b['st'] > 0; ax.scatter(q, (b['h'] / 4 + 3) if up else (b['l'] / 4 - 3), marker='^' if up else 'v', color='#3b82f6' if up else '#ec4899', s=28, zorder=3)
        ia = next((q for q, b in enumerate(seg) if b is bars[r.i]), None); ij = next((q for q, b in enumerate(seg) if b is bars[r.j]), None)
        for q, c, lab in ((ia, '#f59e0b', 'flurry'), (ij, '#a78bfa', 'quiet confirmed' if r.quiet else '15 min later (no quiet)')):
            if q is not None:
                ax.axvline(q, color=c, ls='--', lw=1, label=lab); ax2.axvline(q, color=c, ls='--', lw=1)
        if r.level == r.level and r.level is not None:
            ax.axhline(r.level, color='#94a3b8', lw=1.2, label=f'defended {r.level_kind.lower()} ({int(r.turnbacks)} turn-backs)')
        ax2.bar(x, [b.get('ActPct') or 0 for b in seg], color='#64748b', width=0.9); ax2.axhline(QUIET_PCT, color='#f59e0b', lw=0.8); ax2.set_ylabel('Activity %ile', fontsize=11)
        ax.set_title(f"{r.side} flurry {r.t_flurry[5:16]} ET · {r.loc} · 60 min after entry {r.m60 * r.adr_pts:+.0f} pts", fontsize=12); ax.legend(fontsize=10, loc='best'); ax.set_ylabel('NQ', fontsize=11)
        p = os.path.join(OUT, f'example_{n + 1}.png'); fig.tight_layout(); fig.savefig(p, dpi=110); plt.close(fig); paths.append(p)
    print('charts:', *paths, sep='\n  ')


if __name__ == '__main__':
    main()
