"""Register row 370 (docs/SINGLE_PRINT_ANATOMY_PREREG_20261207.md): WHAT A SINGLE PRINT LOOKS LIKE AT THE TRADE LEVEL. Describe only: no counted test, no trade.
The user, 2026-12-07: "the moment a single print happens, what do you see on the bid side and the ask size and the tick level that like represents that
precipitous drop with no overlap or retracement? It just goes down until it doesn't. Like, what is the actual smallest level of data show you and is that
something we can target or put a signature to or something?"

The smallest data held for 2016-2025 is every trade: time to the millisecond, price, size, and whether it hit the bid or lifted the ask. Resting bid / ask sizes
(the book) exist only since 2026-06-15 and are not read here.
For every strip-making half-hour of row 369 and, as the yardstick, the same clock half-hour on the nearest earlier day that made no strip (its own biggest
one-way leg, in its own direction):
  leg     from the LAST time price stood at its extreme against the move to the FIRST time it reached its extreme with the move, inside the half-hour.
  read    its size, time, worst pullback, who was hitting (the share of contracts whose aggressor was with the move), contracts a second, points per 1,000
          contracts, big prints; the minute BEFORE it starts; its first 10 and 30 seconds; its three thirds; the 30 seconds before and after its end; and the
          next 5 minutes (bounce, or a new extreme).
Stages: selftest | run (logs ONE describe-only look first, hr-023) | pictures [n]
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/single_print_anatomy.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import single_print as SP  # noqa: E402

ER, TV, FB, L = SP.ER, SP.TV, SP.FB, SP.L
OUT = os.path.join(SP.OUT, 'anatomy')
S_, MIN_, BIG_PRINT = 1_000_000, 60_000_000, 10


def leg(ts, y, sz, wd):
    """Pure. One window's trades in time order: ts microseconds, y the price in the move's own frame (with the move = up), sz contracts, wd True when the
    aggressor was with the move. The leg runs from the LAST trade at the lowest price before the high to the FIRST trade at the high. Returns None when flat."""
    i1 = int(np.argmax(y)); seg = y[:i1 + 1]; i0 = len(seg) - 1 - int(np.argmin(seg[::-1]))
    if i1 <= i0 or y[i1] <= y[i0]:
        return None
    yy, zz, ww, tt = y[i0:i1 + 1], sz[i0:i1 + 1], wd[i0:i1 + 1], ts[i0:i1 + 1]; vol = int(zz.sum()); dur = (tt[-1] - tt[0]) / S_; out = dict(i0=i0, i1=i1, size=float(yy[-1] - yy[0]), dur_s=float(dur), vol=vol)
    out['pull'] = float((np.maximum.accumulate(yy) - yy).max()); out['with_share'] = float(zz[ww].sum() / vol); out['rate'] = float(vol / max(dur, 1.0)); out['ease'] = float(out['size'] / (vol / 1000.0))
    out['big_share'] = float(zz[zz >= BIG_PRINT].sum() / vol); out['max_print'] = int(zz.max())
    for sec in (10, 30):
        b = int(np.searchsorted(tt, tt[0] + sec * S_, side='right')); out[f'on{sec}_move'] = float(yy[b - 1] - yy[0]); out[f'on{sec}_vol'] = int(zz[:b].sum()); out[f'on{sec}_with'] = float(zz[:b][ww[:b]].sum() / max(1, zz[:b].sum()))
    cuts = np.searchsorted(tt, tt[0] + (tt[-1] - tt[0]) * np.array([1 / 3, 2 / 3]), side='right'); parts = np.split(np.arange(len(tt)), cuts)
    for k, ix in enumerate(parts, 1):
        out[f't{k}_move'] = float(yy[ix[-1]] - yy[ix[0]]) / out['size'] if len(ix) else np.nan; out[f't{k}_vol'] = float(zz[ix].sum() / vol) if len(ix) else np.nan
        out[f't{k}_with'] = float(zz[ix][ww[ix]].sum() / max(1, zz[ix].sum())) if len(ix) else np.nan
    return out


def around(ts, y, sz, wd, t_start, t_end, y_end):
    """Pure. The whole day's trades. Reads the minute before the leg starts, the 30 seconds before and after its end, and the next 5 minutes."""
    def win(a, b):                                                                 # noqa: E306
        i, j = np.searchsorted(ts, [a, b]); z = sz[i:j]; v = int(z.sum()); return i, j, v, (float(z[wd[i:j]].sum() / v) if v else np.nan)
    out = {}; i, j, v, w = win(t_start - 60 * S_, t_start); out['pre60_rate'], out['pre60_with'] = v / 60.0, w; out['pre60_move'] = float(y[j - 1] - y[i]) if j > i else np.nan
    i, j, v, w = win(t_end - 30 * S_, t_end); out['end_b_rate'], out['end_b_with'] = v / 30.0, w
    i, j, v, w = win(t_end + 1, t_end + 30 * S_ + 1); out['end_a_rate'], out['end_a_with'] = v / 30.0, w
    i, j, v, w = win(t_end + 1, t_end + 300 * S_ + 1)
    if j > i:
        seg = y[i:j]; out['bounce5'] = float(y_end - seg.min()); out['more5'] = float(max(0.0, seg.max() - y_end)); out['new_extreme5'] = bool(seg.max() > y_end)
        k = int(np.argmax(seg > y_end)) if out['new_extreme5'] else len(seg); out['bounce_before_more'] = float(y_end - seg[:k].min()) if k else 0.0
    return out


def _ticks(day):
    p = os.path.join(ER.TICKS, day + '.parquet')
    if not os.path.exists(p):
        return None
    T = pd.read_parquet(p, columns=['ts_us', 'price', 'size', 'side']).sort_values('ts_us', kind='stable'); return tuple(T[c].to_numpy() for c in ('ts_us', 'price', 'size', 'side'))


def read_one(d, p, g, hl_ticks, cache):
    """One half-hour letter p of trade date d, direction g (+1 up, -1 down; 0 = take the letter's own net direction). Returns the row or None."""
    assert pd.Timestamp(d) <= pd.Timestamp(TV.HI), d; t0 = ER.us_of(d, p * 30 - 360); t1 = t0 + 30 * MIN_; day = str(pd.Timestamp(t0 * 1000, tz='UTC').tz_convert('America/New_York').date())
    et_day = lambda us: str(pd.Timestamp(us * 1000, tz='UTC').tz_convert('America/New_York').date())   # noqa: E731
    if et_day(t0 - 60 * S_) != day or et_day(t1 + 300 * S_) != day:
        return None                                                                # the window straddles midnight: skipped (rare), counted by the caller
    if day not in cache:
        cache.clear(); cache[day] = _ticks(day)
    A = cache[day]
    if A is None:
        return None
    ts, px, sz, sd = A; a, b = np.searchsorted(ts, [t0, t1])
    if b - a < 50:
        return None
    if g == 0:
        g = int(np.sign(px[b - 1] - px[a]))
        if g == 0:
            return None
    y = g * px; r = leg(ts[a:b], y[a:b], sz[a:b], sd[a:b] == g)
    if r is None:
        return None
    aligned = hl_ticks is None or int(round((px[a:b].max() - px[a:b].min()) * 4)) == int(hl_ticks); i0, i1 = a + r.pop('i0'), a + r.pop('i1')
    r.update(around(ts, y, sz, sd == g, int(ts[i0]), int(ts[i1]), float(y[i1]))); r.update(g=g, aligned=bool(aligned), t_start=int(ts[i0]), t_end=int(ts[i1]), start_in_letter_s=float((ts[i0] - t0) / S_), day=day)
    return r


def build():
    B, T = SP._load(); S = pd.read_parquet(os.path.join(SP.OUT, 'strips.parquet')); m = SP.rel_min(B.et.to_numpy()); let = (m + 360) // 30
    G = pd.DataFrame({'td': B.trade_date.to_numpy(), 'p': let, 'h': B.high.to_numpy(), 'l': B.low.to_numpy()}).groupby(['td', 'p']).agg(h=('h', 'max'), l=('l', 'min'), n=('h', 'size'))
    days = list(T.index[T.usable & T.adr.notna()]); pos = {d: i for i, d in enumerate(days)}; made = set(zip(S.trade_date, S.p)); rows, skipped, cache = [], 0, {}
    jobs = []
    for s in S.itertuples():
        jobs.append(('strip', s.sid, s.trade_date, int(s.p), int(s.strip_f), float(s.adr), float(s.height_adr))); i = pos.get(s.trade_date, 0) - 1; n = 0
        while i >= 0 and n < 10:                                                   # the yardstick: the same clock half-hour on the nearest earlier day that made no strip there
            d2 = days[i]
            if (d2, s.p) not in made and (d2, s.p) in G.index and G.n[(d2, s.p)] >= SP.MIN_BARS:
                jobs.append(('ordinary', s.sid, d2, int(s.p), 0, float(T.adr[d2]), np.nan)); break
            i -= 1; n += 1
    jobs.sort(key=lambda j: (ER.us_of(j[2], j[3] * 30 - 360)))                       # in time order, so each tick file is read once
    for kind, sid, d, p, g, adr, height in jobs:
        hl = int(G.h[(d, p)] - G.l[(d, p)]) if (d, p) in G.index else None; r = read_one(d, p, g, hl, cache)
        if r is None:
            skipped += 1; continue
        r.update(kind=kind, sid=sid, trade_date=d, p=p, adr_pts=adr * 0.25, height_adr=height); rows.append(r)
    return pd.DataFrame(rows), skipped


COLS = (('size_adr', 'the leg, share of a day\'s range'), ('size', 'the leg, points'), ('dur_s', 'seconds from start to end'), ('pull_share', 'worst pullback inside it, share of the leg'), ('with_share', 'contracts hitting WITH the move'),
        ('rate', 'contracts a second'), ('ease', 'points per 1,000 contracts'), ('big_share', 'share of contracts in prints of 10+'), ('pre60_with', 'the minute BEFORE: hitting with the move'), ('pre60_rate', 'the minute BEFORE: contracts a second'),
        ('on10_share', 'first 10 seconds: share of the leg done'), ('on10_with', 'first 10 seconds: hitting with'), ('on30_share', 'first 30 seconds: share of the leg done'), ('t1_move', 'first third of its time: share of the leg'),
        ('t2_move', 'middle third: share of the leg'), ('t3_move', 'last third: share of the leg'), ('t1_with', 'first third: hitting with'), ('t3_with', 'last third: hitting with'), ('end_b_with', 'last 30 s before the end: hitting with'),
        ('end_a_with', 'first 30 s after the end: hitting with'), ('end_b_rate', 'last 30 s before the end: contracts a second'), ('end_a_rate', 'first 30 s after: contracts a second'), ('bounce5_share', 'bounce in the next 5 min, share of the leg'),
        ('new_extreme5', 'made a new extreme within 5 min'), ('bounce_before_more_share', 'pullback before that new extreme, share of the leg'))


def summarise(X):
    X = X[X.aligned].copy(); X['size_adr'] = X['size'] / X.adr_pts; X['pull_share'] = X.pull / X['size']; X['on10_share'] = X.on10_move / X['size']; X['on30_share'] = X.on30_move / X['size']
    X['bounce5_share'] = X.bounce5 / X['size']; X['bounce_before_more_share'] = np.where(X.new_extreme5 == True, X.bounce_before_more / X['size'], np.nan); cash = (X.p >= 31) & (X.p <= 43); out = {}  # noqa: E712
    for lab, q in (('strip-making half-hours', X.kind == 'strip'), ('ordinary half-hours, same clock', X.kind == 'ordinary'), ('strip: drops', (X.kind == 'strip') & (X.g == -1)), ('strip: pops', (X.kind == 'strip') & (X.g == 1)),
                   ('strip: cash hours', (X.kind == 'strip') & cash), ('strip: Globex', (X.kind == 'strip') & ~cash), ('ordinary: cash hours', (X.kind == 'ordinary') & cash), ('ordinary: Globex', (X.kind == 'ordinary') & ~cash)):
        Gq = X[q]; out[lab] = dict(n=int(len(Gq)), **{c: (round(float(Gq[c].astype(float).mean()), 3) if c == 'new_extreme5' else round(float(Gq[c].median()), 3)) for c, _ in COLS})
    G = X[X.kind == 'strip']; out['strip: by how the minute before looked'] = {}
    for lab, q in (('minute before already one-sided (60%+ hitting with)', G.pre60_with >= 0.60), ('minute before balanced or against', G.pre60_with < 0.60)):
        out['strip: by how the minute before looked'][lab] = dict(n=int(q.sum()), size_adr=round(float(G[q].size_adr.median()), 3))
    out['one_second_start'] = dict(strip_first10_points=round(float(G.on10_move.median()), 2), ordinary_first10_points=round(float(X[X.kind == 'ordinary'].on10_move.median()), 2))
    return out


def show(res):
    a, b = res['strip-making half-hours'], res['ordinary half-hours, same clock']; print(f"{'':58s} {'strip':>9s} {'ordinary':>9s}   (n {a['n']} / {b['n']})")
    for c, lab in COLS:
        print(f"{lab:58s} {a[c]:9.3f} {b[c]:9.3f}")
    for k in ('strip: drops', 'strip: pops', 'strip: cash hours', 'strip: Globex', 'ordinary: cash hours', 'ordinary: Globex'):
        v = res[k]; print(f"{k:22s} n {v['n']:5d} leg {v['size_adr']:.3f} ADR in {v['dur_s']:6.0f} s | pullback {v['pull_share']:.2f} | with {v['with_share']:.3f} | rate {v['rate']:6.1f}/s | ease {v['ease']:6.2f} | bounce5 {v['bounce5_share']:.2f} | new extreme {v['new_extreme5']:.2f}")
    print(json.dumps(res['strip: by how the minute before looked'])); print(json.dumps(res['one_second_start']))


def run():
    os.makedirs(OUT, exist_ok=True); lk = os.path.join(OUT, 'look.txt'); assert os.path.exists(os.path.join(SP.OUT, 'strips.parquet')), 'run single_print.py count first'
    look = int(open(lk).read()) if os.path.exists(lk) else L.log_look(dict(family='single_print_20261207', dataWindow=f'{TV.LO}..{TV.HI}', kind='EXPLORE', tests=0,
                           label="row 370: what a single print looks like at the trade level (describe only: the one-way leg of every strip-making half-hour against the same clock half-hour on an ordinary day)",
                           script='scripts/edge_plan/single_print_anatomy.py', prereg='docs/SINGLE_PRINT_ANATOMY_PREREG_20261207.md', claimSlug='single_print_anatomy_20261207', ref='register row 370',
                           notes="describe only, no counted test and no trade; trades with aggressor side, 2016-09-09..2025-05-16; the book (resting sizes) is not read"))
    if look is None:
        sys.exit('look not logged (the ledger keeps one row per ref), nothing read')
    open(lk, 'w').write(str(look)); print('look', look); X, skipped = build(); X.to_parquet(os.path.join(OUT, 'legs.parquet')); res = summarise(X); res['look'] = str(look); res['skipped'] = int(skipped)
    res['aligned'] = dict(strip=int((X.aligned & (X.kind == 'strip')).sum()), strip_all=int((X.kind == 'strip').sum()), ordinary=int((X.aligned & (X.kind == 'ordinary')).sum()), ordinary_all=int((X.kind == 'ordinary').sum()))
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str); show(res); print('skipped (no ticks / flat / straddles midnight):', skipped, '| aligned with the minute bars:', res['aligned'])


def pictures(n=3):
    """n strip-making half-hours drawn by a fixed seed from the measured list: price second by second, who was hitting, and how busy it was."""
    import edge_retest_examples as EX
    SC, plt = EX.SC, EX.plt; X = pd.read_parquet(os.path.join(OUT, 'legs.parquet')); G = X[(X.kind == 'strip') & X.aligned].sort_values(['t_start']).reset_index(drop=True)
    pick = np.sort(np.random.default_rng(370).choice(len(G), size=n, replace=False)); out = []
    for num, i in enumerate(pick, 1):
        r = G.iloc[int(i)]; ts, px, sz, sd = _ticks(r.day); a, b = np.searchsorted(ts, [r.t_start - 120 * S_, r.t_end + 300 * S_]); t = (ts[a:b] - r.t_start) / S_; sec = np.floor(t).astype(int); g = int(r.g)
        P = pd.DataFrame({'sec': sec, 'px': px[a:b], 'w': np.where(sd[a:b] == g, sz[a:b], 0), 'x': np.where(sd[a:b] == g, 0, sz[a:b])}).groupby('sec').agg(px=('px', 'last'), w=('w', 'sum'), x=('x', 'sum')); x = P.index.to_numpy(float)
        fig = plt.figure(figsize=(SC.FIG_W, SC.FIG_H), dpi=SC.DPI, facecolor=SC.BG); gs = fig.add_gridspec(3, 1, height_ratios=[5, 2.4, 2.4], left=0.16, right=0.95, top=0.80, bottom=0.075, hspace=0.28); axs = [fig.add_subplot(gs[k]) for k in range(3)]
        for ax in axs:
            ax.set_facecolor(SC.BG); ax.tick_params(colors=SC.TXT2, labelsize=SC.FS_TICK); ax.grid(color=SC.GRID, lw=0.5, alpha=0.6); ax.axvspan(0, r.dur_s, facecolor=SC.C_BAND, alpha=0.13, edgecolor='none')
            for sp in ax.spines.values():
                sp.set_color(SC.GRID)
        axs[0].plot(x, P.px, color=SC.C_PRICE, lw=1.2); axs[0].set_title('price, second by second (shaded: the one-way leg)', color=SC.TXT2, fontsize=SC.FS_TICK + 1, loc='left')
        cum = (P.w - P.x).cumsum(); axs[1].plot(x, cum, color=SC.C_VWAP, lw=1.2); axs[1].set_title('running total: contracts hitting WITH the move minus against', color=SC.TXT2, fontsize=SC.FS_TICK + 1, loc='left')
        axs[2].bar(x, P.w + P.x, width=1.0, color=SC.C_ES, lw=0); axs[2].set_title('contracts traded each second', color=SC.TXT2, fontsize=SC.FS_TICK + 1, loc='left'); axs[2].set_xlabel('seconds from the start of the leg', color=SC.TXT2, fontsize=SC.FS_TICK + 1)
        hh = pd.Timestamp(int(r.t_start) * 1000, tz='UTC').tz_convert('America/New_York'); word = 'drop' if g == -1 else 'pop'
        fig.text(0.04, 0.975, f"{str(hh.date())} {hh.strftime('%H:%M:%S')}: a single-print {word}", color=SC.TXT, fontsize=SC.FS_TITLE, fontweight='bold', ha='left', va='top')
        fig.text(0.04, 0.940, f"{r['size']:.0f} pts in {r.dur_s:.0f} s; worst pullback inside it {r.pull:.0f} pts", color=SC.TXT, fontsize=SC.FS_BODY, ha='left', va='top')
        fig.text(0.04, 0.912, f"{100 * r.with_share:.0f} in 100 contracts were hitting with the move", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
        fig.text(0.04, 0.884, f"{r.rate:.0f} contracts a second (the minute before: {r.pre60_rate:.0f})", color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
        fig.text(0.04, 0.856, f"next 5 min: bounced {r.bounce5:.0f} pts" + (f", then went {r.more5:.0f} pts further" if bool(r.new_extreme5) else ", no new extreme"), color=SC.TXT2, fontsize=SC.FS_BODY, ha='left', va='top')
        name = f"anatomy_{num:02d}_{hh.date()}.png"; os.makedirs(os.path.join(OUT, 'pictures'), exist_ok=True); fig.savefig(os.path.join(OUT, 'pictures', name), dpi=SC.DPI, facecolor=SC.BG); plt.close(fig); out.append(name); print(name, flush=True)
    json.dump(dict(seed=370, drawn_from=len(G), files=out), open(os.path.join(OUT, 'pictures', 'cases.json'), 'w'), indent=1)


def selftest():
    n = 0; ts = np.arange(10, dtype=np.int64) * S_; y = np.array([5., 3., 3., 4., 6., 5., 8., 9., 9., 7.]); sz = np.array([1, 2, 1, 1, 4, 1, 10, 2, 1, 1]); wd = np.array([0, 0, 0, 1, 1, 0, 1, 1, 1, 0], bool)
    r = leg(ts, y, sz, wd); assert (r['i0'], r['i1']) == (2, 7), r; n += 1            # the LAST trade at the low (3, index 2) to the FIRST trade at the high (9, index 7)
    assert r['size'] == 6.0 and r['dur_s'] == 5.0 and r['vol'] == 19 and r['pull'] == 1.0; n += 1   # contracts 1+1+4+1+10+2; the one pullback is 6 -> 5
    assert abs(r['with_share'] - 17 / 19) < 1e-12 and abs(r['big_share'] - 10 / 19) < 1e-12 and r['max_print'] == 10; n += 1
    assert r['on10_move'] == 6.0 and abs(r['ease'] - 6.0 / 0.019) < 1e-9; n += 1   # the whole leg lies inside its first 10 seconds
    assert leg(ts, np.full(10, 4.0), sz, wd) is None and leg(ts, -np.arange(10.0), sz, wd) is None; n += 1   # flat, or the high comes first: no leg
    a = around(ts, y, sz, wd, int(ts[2]), int(ts[7]), 9.0); assert a['bounce5'] == 2.0 and a['new_extreme5'] is False and a['end_a_with'] == 0.5; n += 1   # after the high: 9 (with), 7 (against)
    print('selftest:', n, 'cases pass')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'pictures':
        pictures(int(sys.argv[2]) if len(sys.argv) > 2 else 3)
    else:
        {'selftest': selftest, 'run': run}.get(st, lambda: sys.exit(__doc__))()
